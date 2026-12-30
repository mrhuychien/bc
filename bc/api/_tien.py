# -*- coding: utf-8 -*-
"""bc.api._tien — Tiền vào từ đâu, ra cho việc gì. Không có method nào gọi được từ ngoài; bc.api.dt và sổ của tài khoản tiền dùng chung.

Mỗi chứng từ thu chi được chia theo các dòng đối ứng của nó trên sổ cái; bút toán gồm mấy việc thì tách từng việc rồi mới chia (_so_cai.matters, _split). Chuyển
giữa các tài khoản tiền của công ty là khoản "transfer", không phải tiền vào hay tiền ra.
Chứng từ có dòng của nhân viên (_so_cai.staff) không bao giờ hiện riêng: gộp theo ngày, không tên, không số chứng từ, không đếm số chứng từ.
"""

from __future__ import annotations

import collections
import itertools

import frappe
from frappe.utils import flt

from bc.api import _so_cai as sc
from bc.api._so_cai import INVOICES, TINY, money

FLOW_IN = {"customer": "Khách hàng trả", "supplier": "Nhà cung cấp trả lại", "advance": "Nhân viên hoàn lại", "tax": "Thuế, bảo hiểm hoàn lại",
	"deposit": "Nhận lại tiền cọc, nhận ký quỹ",
	"finance": "Lãi tiền gửi, thu tài chính", "loan": "Tiền vay", "capital": "Chủ sở hữu góp vốn", "invest": "Rút tiền gửi có kỳ hạn, thu hồi đầu tư",
	"asset": "Bán tài sản", "fx": "Chênh lệch tỷ giá",
	"opening": "Số dư ban đầu nhập vào sổ", "other": "Thu khác", "transfer": "Chuyển từ tài khoản khác của công ty"}
FLOW_OUT = {"supplier": "Trả nhà cung cấp, mua hàng", "wages": "Lương, thưởng", "insurance": "Bảo hiểm, công đoàn", "tax": "Nộp thuế",
	"advance": "Tạm ứng, hoàn chi cho nhân viên",
	"selling": "Chi phí bán hàng", "admin": "Chi phí quản lý", "making": "Chi phí sản xuất", "prepaid": "Chi phí trả trước",
	"finance": "Lãi vay, phí ngân hàng",
	"customer": "Trả lại khách hàng", "deposit": "Đặt cọc, trả ký quỹ", "asset": "Mua tài sản, xây dựng", "invest": "Gửi có kỳ hạn, đầu tư",
	"loan": "Trả nợ vay", "fx": "Chênh lệch tỷ giá",
	"profit": "Chia lợi nhuận, trả vốn", "opening": "Số dư ban đầu nhập vào sổ", "other": "Chi khác", "transfer": "Chuyển sang tài khoản khác của công ty"}
_IN_AS = {"wages": "advance", "insurance": "tax"}
_OUT_AS = {"capital": "profit"}
_BY_PARTY = {"Customer": "customer", "Supplier": "supplier", "Employee": "advance", "Shareholder": "capital"}
_CARRIES_VAT = ("supplier", "selling", "admin", "making", "asset", "prepaid", "finance", "other")
VAT_RATES, VAT_MAX = (.1, .08, .05), .11  # cao nhất là 10%, thêm chút cho số làm tròn
# Hai dòng của một việc không dính tiền, bên nào ghi nợ bên nào ghi có cũng được: hàng, chi phí với khoản phải trả, phân bổ, khấu hao, xuất kho; phải thu với
# doanh thu, chiết khấu; khấu trừ thuế GTGT; trừ bảo hiểm, thuế, tạm ứng vào lương; chi phí hoàn ứng, phí siêu thị trừ vào nợ. Cột cuối: tiền hiếm khi vào hay
# ra thẳng từ loại dòng thứ hai (xem _split).
_COSTS = frozenset("stock fixed building property prepaid cost selling admin making fin_cost other_cost unsorted income_tax".split())
_BOOKS = ((_COSTS, frozenset("payable unbilled wages accrued tax prepaid fixed stock".split()), True),
	(frozenset(["receivable"]), frozenset("revenue deduction other_income fin_income".split()), True), (frozenset(["tax"]), frozenset(["vat"]), True),
	(frozenset(["wages"]), frozenset(["other_payable", "tax"]), False), (_COSTS, frozenset(["other_payable", "loan", "receivable"]), False))
_DEBTS = frozenset(["receivable", "payable"])   # đối trừ công nợ: khách với nhà cung cấp, chuyển nợ từ khách này sang khách kia
_EXPENSES = frozenset("cost selling admin making".split())


def flow_of(a, party_type: str, coming: bool) -> str:
	"""Khoản của một dòng đối ứng: theo tài khoản, tài khoản chung chung (phải thu, phải trả khác) thì theo loại đối tượng."""
	k = a.dong[2] or "transfer"
	if k in ("other", "customer", "supplier", "advance") and party_type:
		k = _BY_PARTY.get(party_type, k)
	k = (_IN_AS if coming else _OUT_AS).get(k, k)
	return k if k in (FLOW_IN if coming else FLOW_OUT) else "other"


def vouchers(comp: str, accs: sc.Accounts, cash: list, start, end, only=None) -> list:
	"""Chứng từ có ghi vào các tài khoản only (mặc định: mọi tài khoản tiền) trong kỳ, cũ trước, không kể số dư đầu kỳ (is_opening). cash: tên mọi tài khoản
	tiền. Bỏ chứng từ ghi vào rồi ghi ra hết, vd huỷ ngay trong ngày khi site bật sổ cái bất biến.

	[{type, voucher, date, private: có dòng của nhân viên, cash: {tài khoản tiền: vào − ra}, lines: [(tài khoản, loại đối tượng, đối tượng, nợ − có)] các dòng
	khác, flows: [(tài khoản tiền, vào?, khoản, tài khoản đối ứng | None, loại đối tượng, đối tượng, số tiền)] xem _flows}].
	Ở mỗi tài khoản tiền, Σ flows vào − Σ flows ra = Σ (nợ − có) trên sổ cái."""
	if not cash:
		return []
	p, la_tien, out = {"start": start, "end": end, "cash": only or cash}, set(cash), {}
	for loai, so, ngay, _luc, tk, ben, ai, no, co, kieu in frappe.db.sql(
		f"""SELECT g.voucher_type, g.voucher_no, g.posting_date, x.luc, g.account, IFNULL(g.party_type, ''), IFNULL(g.party, ''), SUM(g.debit), SUM(g.credit),
			MAX(g.voucher_subtype)
		FROM (SELECT voucher_type, voucher_no, posting_date, MIN(creation) AS luc FROM `tabGL Entry`
			WHERE {sc.scope(comp, p)} AND account IN %(cash)s AND posting_date BETWEEN %(start)s AND %(end)s AND IFNULL(is_opening, 'No') != 'Yes'
			GROUP BY voucher_type, voucher_no, posting_date) x
		STRAIGHT_JOIN `tabGL Entry` g ON g.voucher_type = x.voucher_type AND g.voucher_no = x.voucher_no AND g.posting_date = x.posting_date
		WHERE {sc.scope(comp, p, "g.")}
		GROUP BY g.voucher_type, g.voucher_no, g.posting_date, x.luc, g.account, IFNULL(g.party_type, ''), IFNULL(g.party, ''),
			IF(g.voucher_type = 'Journal Entry', g.name, '')
		ORDER BY g.posting_date, x.luc, g.voucher_no, MIN(g.creation), g.account""", p):
		v = out.setdefault((loai, so, ngay), frappe._dict(type=loai, voucher=so, date=ngay, rows=[], private=False))
		v.private = v.private or sc.staff(accs[tk], ben)
		v.revalued = kieu == "Exchange Rate Revaluation"
		v.rows.append((accs[tk], ben, ai, flt(no), flt(co)))
	for v in out.values():
		v.cash, lines = collections.defaultdict(float), collections.defaultdict(float)
		for a, ben, ai, no, co in v.rows:
			if a.name in la_tien:
				v.cash[a.name] += no - co
			else:
				lines[(a.name, ben, ai)] += no - co
		v.lines = [(accs[tk], ben, ai, x) for (tk, ben, ai), x in lines.items()]
		v.flows = _flows(v, la_tien, accs) if max(map(abs, (*v.cash.values(), *lines.values()))) > TINY else []
	return [v for v in out.values() if v.flows]


def _flows(v, la_tien: set, accs: sc.Accounts) -> list:
	"""Các khoản của một chứng từ. Phiếu thu chi, hoá đơn là một lần thu hay chi: ghi hai chiều trên cùng tài khoản (thuế khấu trừ khi trả nhà cung cấp, tiền
	thối lại cho khách) thì lấy số chênh; hoá đơn trả tiền ngay thì cả tờ là tiền của khách, của nhà cung cấp ghi trên hoá đơn. Bút toán thì xét từng dòng.
	Tờ đánh giá lại số dư ngoại tệ (revalued) ghi có cả số cũ, ghi nợ cả số mới: mỗi tài khoản tiền chỉ lấy số chênh, là của tài khoản chênh lệch tỷ giá."""
	khac = v.lines
	if v.revalued:
		d = max(khac, key=lambda d: (d[0].dong[2] in ("fx", "finance"), abs(d[3])), default=(None, "", ""))
		return [(tk, x > 0, "fx", *d[:3], round(abs(x), 2)) for tk, x in v.cash.items() if abs(x) > TINY]
	if v.type == "Journal Entry":
		viec = [[[*d[:3], x] for d in ds for x in (d[4], -d[5]) if x] for ds in sc.matters([(a, ben, ai, no - co, no, co) for a, ben, ai, no, co in v.rows])]
	else:
		if v.type in INVOICES and khac:
			d = next((d for d in khac if d[2]), None) or max(khac, key=lambda d: abs(d[3]))
			khac = [(*d[:3], sum(d[3] for d in khac))]
		viec = [[[accs[tk], "", "", x] for tk, x in v.cash.items()] + [list(d) for d in khac]]
	out = collections.defaultdict(float)
	for dong in _with_vat(viec, la_tien):
		for coming, ds in _split(dong, la_tien, accs, INVOICES.get(v.type)).items():
			for tk, khoa, x in _rounded(ds):
				out[(tk, coming, *khoa)] += x
	return [(tk, coming, k, accs[kia] if kia else None, ben, ai, round(x, 2)) for (tk, coming, k, kia, ben, ai), x in out.items()]


def _with_vat(viec: list, la_tien: set) -> list:
	"""Các việc (xem _so_cai.matters) của một chứng từ, mỗi việc là các dòng [tài khoản, loại đối tượng, đối tượng, nợ − có] theo thứ tự gõ, thuế GTGT cộng vào số
	tiền nó tính trên đó: mua văn phòng phẩm 11 triệu gồm 1 triệu thuế là 11 triệu chi phí quản lý. Số tiền ấy là của một dòng cùng bên với dòng thuế, hay của mấy
	dòng gần nhất cộng lại (chia thuế theo tỷ lệ). Tìm trong cùng một việc trước, rồi mới cả tờ; đúng một thuế suất thì hơn, không thì chỉ cần đủ lớn để sinh ra
	thuế ấy; gần dòng thuế thì hơn, nhất là đứng trước. Không có dòng nào như thế thì đó là nộp thuế, hoàn thuế: để riêng.
	Tìm cả tờ thì chỉ giữa các việc có dính tiền ("nợ 6427, có 1121; nợ 1331, có 1121"), hai việc ấy nhập làm một: khấu trừ thuế, mua chịu, bán chịu không liên quan
	gì tới thuế trả bằng tiền ở việc khác. Nộp thuế (nợ 3331), được hoàn thuế (có 133) thì phải đúng thuế suất mới là thuế của món ở việc khác.
	- Thuế đầu vào theo hàng, chi phí mua kèm (không theo thu nhập khác), rồi tới công nợ nhà cung cấp.
	- Thuế đầu ra theo doanh thu, hàng trả lại, rồi món khác thu được, vd thanh lý tài sản (ghi nợ thì chỉ thu nhập khác trả lại), rồi tới công nợ của khách."""
	dong, so = [z for ds in viec for z in ds], [n for n, ds in enumerate(viec) for _z in ds]
	if not any(_vat(z[0]) for z in dong):
		return viec
	them, xong, tien = [0.0] * len(dong), set(), {n for n, z in zip(so, dong) if z[0].name in la_tien}
	for rieng, dung in itertools.product((True, False), repeat=2):
		for i, (a, _ben, _ai, thue) in enumerate(dong):
			loai = _vat(a)
			if not loai or i in xong or (not rieng and (so[i] not in tien or (not dung and (loai == "in") != (thue > 0)))):
				continue
			gan = sorted((j for j, z in enumerate(dong) if z[3] * thue > 0 and not _vat(z[0]) and (so[j] == so[i] if rieng else so[j] in tien)),
				key=lambda j: (j > i, abs(j - i)))
			mua = [j for j in gan if not dong[j][1] and dong[j][0].dong[2] in _CARRIES_VAT
				and ((dong[j][0].dong[0] in sc.INCOME_LINES) == (loai == "out") or loai == "out" and thue < 0)]
			ban = [j for j in gan if dong[j][0].dong[0] in ("revenue", "deduction")]
			no = [j for j in gan if dong[j][0].dong[2] == ("supplier" if loai == "in" else "customer")]
			for nhom, tu, den in (y for nhom in ((mua, no) if loai == "in" else (ban, mua, no)) for y in
				(*((nhom, n, n + 1) for n in range(len(nhom))), *((nhom, 0, n) for n in range(2, len(nhom) + 1)))):
				if den - tu <= 2:   # từng dòng, rồi hai dòng, ba dòng… gần nhất: cộng dồn, không cộng lại từ đầu
					gia, da = abs(sum(dong[j][3] for j in nhom[tu:den])), abs(sum(them[j] for j in nhom[tu:den]))
				else:
					gia, da = gia + abs(dong[nhom[den - 1]][3]), da + abs(them[nhom[den - 1]])
				if not da and any(abs(abs(thue) - gia * r) < 5 for r in VAT_RATES) if dung else abs(thue) + da <= gia * VAT_MAX:
					nhap = {so[i], *(so[j] for j in nhom[tu:den])}
					so = [min(nhap) if n in nhap else n for n in so]
					for j in nhom[tu:den]:
						them[j] += thue * abs(dong[j][3]) / gia
					xong.add(i)
					break
	return [[[*z[:3], z[3] + x] for j, (z, x) in enumerate(zip(dong, them)) if so[j] == n and j not in xong] for n in dict.fromkeys(so)]


def _vat(a) -> str:
	"""Tài khoản thuế GTGT: "in" đầu vào (133), "out" đầu ra (3331; hệ thống tài khoản không có số hiệu Việt Nam thì mọi tài khoản thuế phải nộp)."""
	return "in" if a.dong[0] == "vat" else "out" if a.dong[1] == "tax" and a.lop[:4] in ("3331", "") else ""


def _split(dong: list, la_tien: set, accs: sc.Accounts, khoan=None) -> dict:
	"""{vào?: [(tài khoản tiền, (khoản, tài khoản đối ứng, loại đối tượng, đối tượng), số tiền)]} của một việc. khoan: khoản của mọi dòng, nếu đã biết.

	Tiền vào ứng với các dòng ghi có, tiền ra ứng với các dòng ghi nợ. Gõ mỗi việc một lượt thì các dòng ấy cộng lại vừa đúng số tiền; gõ hết các dòng nợ rồi
	mới tới các dòng có của mấy việc, hay sổ cái gộp các dòng cùng tài khoản, thì phải đoán:
	1. số nào bằng nhau thì của nhau: vào 1121 đúng 20 triệu mà chỉ một dòng ghi có 20 triệu thì tiền ấy từ dòng đó (_pair). Tiền vào tài khoản này bằng tiền ra
	   tài khoản kia thì là chuyển, miễn là các dòng thừa ra khi ấy bù trừ được với nhau; bù trừ vừa khớp từng đôi (_even) thì xét trước cả các dòng đối ứng: rút
	   60 triệu về quỹ, ghi nhận lương 60 triệu, trả lương 60 triệu trong một tờ;
	2. các dòng nhiều hơn tiền thì phần hơn không dính tiền: bớt trước ở hàng, chi phí mua chịu, doanh thu bán chịu, chi phí phân bổ… (_BOOKS, _DEBTS). Hai bên của
	   việc như thế mà bằng nhau thì bỏ cả, miễn là tiền vào, tiền ra khi ấy vẫn là chuyển qua lại được: "nợ 1122, nợ 6427, có 1121, có 331" là chuyển tiền
	   và mua chịu, không phải nhà cung cấp trả lại tiền. Bảo hiểm phải nộp thì trừ vào lương; tờ có cả ghi nhận lương thì là của chi phí trước;
	3. tiền nhiều hơn các dòng thì phần hơn là chuyển giữa các tài khoản tiền của công ty (_moves);
	4. còn lại chia theo tỷ lệ các dòng. Không có dòng nào (chứng từ không cân) thì là khoản khác."""
	ben = [collections.defaultdict(float), collections.defaultdict(float)]
	for a, loai, ai, x in dong:
		ben[x < 0][(a.name, "", "") if a.name in la_tien else (a.name, loai, ai)] += abs(x)
	vao, ra = ([[k[0], x] for k, x in ds.items() if k[0] in la_tien] for ds in ben)
	no, co = ([[k, x] for k, x in ds.items() if k[0] not in la_tien] for ds in ben)
	la = lambda y, nhom: not nhom.isdisjoint(accs[y[0][0]].dong[:2])  # noqa: E731
	du = lambda: min(_total(co) - _total(vao), _total(no) - _total(ra))  # noqa: E731  phần các dòng nhiều hơn tiền
	vao_bang_ra = lambda: sum(x[-1] for x in _pair([[*y] for y in vao], [[*y] for y in ra]))  # noqa: E731  tiền vào chỗ này bằng tiền ra chỗ kia
	out = {True: [], False: []}

	def la_chuyen():
		for den, tu, x in _pair(vao, ra):
			out[True].append((den, ("transfer", tu, "", ""), x))
			out[False].append((tu, ("transfer", den, "", ""), x))
	bang = vao_bang_ra() if vao and ra and no and co else 0.0
	if bang and du() + bang > TINY and abs(_even(no, co, la) - du() - bang) < TINY:
		la_chuyen()
	out[True] += _pair(vao, co)
	out[False] += _pair(ra, no)
	thua, chuyen, doi = du(), _movable(vao, ra), []
	if thua + chuyen > TINY:   # phần lớn chứng từ chỉ có một dòng tiền, một dòng đối ứng: không có gì để bớt
		co_dong = lambda ds, nhom: any(la(y, nhom) for y in ds)  # noqa: E731
		ghi_luong = co_dong(co, {"wages"}) and co_dong(no, _COSTS) or co_dong(no, {"wages"}) and co_dong(co, _EXPENSES)   # hay tờ đảo lại nó
		so = sorted(_BOOKS, key=lambda d: d[0] == {"wages"} and ghi_luong)
		doi = [([y for y in no if la(y, x)], [y for y in co if la(y, z)], hiem) for a, b, hiem in so for x, z in ((a, b), (b, a))]
		co_ban = [[y for y in ds if any(y in z[i] and _total(z[1 - i]) > TINY for z in doi)] for i, ds in enumerate((no, co))]   # các dòng có chỗ để bù trừ
		doi += [([y for y in no if la(y, _DEBTS)], [y for y in co if la(y, _DEBTS)], False), *(([y], [z], False) for y in no for z in co if y[0] == z[0])]
		bang = vao_bang_ra() if abs(thua) > TINY else 0.0
		if bang and -TINY < thua + bang <= min(map(_total, co_ban)) + TINY:
			la_chuyen()
			thua, chuyen = thua + bang, _movable(vao, ra)
	for bang_nhau in (True, False):
		for a, b, hiem in doi:
			toi_da = thua + chuyen if hiem else thua
			if bang_nhau:
				thua -= sum(x[-1] for x in _pair(a, b, toi_da))
				continue
			x = min(_total(a), _total(b))
			if abs(_total(a) - _total(b)) > TINY or x > toi_da + TINY:
				x = min(x, thua)
			if x > TINY:
				_less(a, x)
				_less(b, x)
				thua -= x
	for den, tu, x in _moves(vao, ra, round(-thua, 2)) if thua < -TINY else ():
		out[True].append((den, ("transfer", tu, "", ""), x))
		out[False].append((tu, ("transfer", den, "", ""), x))
	for coming, tien, ds in ((True, vao, co), (False, ra, no)):
		tong = _total(ds)
		for tk, x in tien:
			if x > TINY:
				out[coming] += [(tk, k, x * y / tong) for k, y in ds if y > TINY] or [(tk, ("", "", ""), x)]
	return {coming: [(tk, k if k[0] == "transfer" else (khoan or flow_of(accs[k[0]], k[1], coming), *k) if k[0] else ("other", *k), x) for tk, k, x in ds]
		for coming, ds in out.items()}


def _total(ds: list) -> float:
	return sum(y[1] for y in ds)


def _pair(a: list, b: list, most=None) -> list:
	"""[(khoá bên a, khoá bên b, số tiền)] các đôi số bằng nhau, hai khoá khác nhau, giữa hai bên [[khoá, số tiền]], khi số ấy chỉ ghép được một cách; ghép rồi thì
	thành 0 ở cả hai bên. most: cộng lại không quá chừng này."""
	theo = [collections.defaultdict(list) for _i in (0, 1)]
	for ds, x in zip(theo, (a, b)):
		for y in x:
			ds[round(y[1], 2)].append(y)
	out = []
	for so, ds in theo[0].items():
		kia = theo[1].get(so, ())
		cap = [(y, z) for y in ds for z in kia if y[0] != z[0]] if len(ds) + len(kia) <= 3 else ()   # hơn ba số thì chắc chắn có hơn một cách
		if so and len(cap) == 1 and (most is None or so <= most + TINY):
			(y, z), = cap
			out.append((y[0], z[0], y[1]))
			y[1] = z[1] = 0.0
			most = None if most is None else most - so
	return out


def _even(no: list, co: list, la) -> float:
	"""Cộng những việc không dính tiền (_BOOKS, cột cuối) mà hai bên vừa bằng nhau trong các dòng ghi nợ no, ghi có co: mua chịu, bán chịu, ghi nhận lương…"""
	no, co, tong = [[*y] for y in no], [[*y] for y in co], 0.0
	for a, b, hiem in _BOOKS:
		for x, z in ((a, b), (b, a)) if hiem else ():
			p, q = [y for y in no if la(y, x)], [y for y in co if la(y, z)]
			if _total(p) > TINY and abs(_total(p) - _total(q)) < TINY:
				tong += _total(p)
				for y in (*p, *q):
					y[1] = 0.0
	return tong


def _less(ds: list, x: float) -> None:
	"""Bớt x ở các dòng ds theo tỷ lệ."""
	tong = _total(ds)
	for y in ds:
		y[1] -= y[1] * x / tong


def _movable(vao: list, ra: list) -> float:
	"""Nhiều nhất bao nhiêu trong tiền vào, tiền ra là chuyển giữa hai tài khoản khác nhau."""
	theo = collections.defaultdict(float)
	for tk, x in (*vao, *ra):
		theo[tk] += x
	return min(_total(vao), _total(ra), *(sum(theo.values()) - x for x in theo.values())) if theo else 0.0


def _moves(vao: list, ra: list, tong: float) -> list:
	"""[(tài khoản nhận, tài khoản chuyển, số tiền)]: tiền chuyển giữa các tài khoản tiền trong một việc, cộng lại là `tong`; vao, ra trừ đi phần ấy. Số bằng
	nhau là của nhau, rồi số lớn trước, chừa lại đủ để tài khoản khác cũng có chỗ chuyển.
	Phần vào rồi lại ra cùng một tài khoản mà mọi tài khoản khác cộng lại cũng không đủ để chuyển với nó (vd kế toán gõ tay tờ đánh giá lại số dư ngoại tệ: ghi
	có cả số dư cũ, ghi nợ cả số dư mới) thì không phải chuyển, bỏ khỏi cả hai chiều."""
	tong = min(tong, _total(vao), _total(ra))   # chứng từ có khi lệch vài đồng
	out = _pair(vao, ra, tong) if tong > TINY else []
	tong -= sum(x[-1] for x in out)
	thua = tong - _movable(vao, ra)
	if thua > TINY:   # một tài khoản có nhiều tiền vào, ra hơn mọi tài khoản khác cộng lại
		y, z = max(((y, z) for y in vao for z in ra if y[0] == z[0]), key=lambda d: d[0][1] + d[1][1])
		y[1], z[1], tong = y[1] - thua, z[1] - thua, tong - thua
	while tong > TINY:
		theo = collections.defaultdict(float)
		for tk, x in (*vao, *ra):
			theo[tk] += x
		het = sum(theo.values()) - tong
		x, y, z = max(((min(tong, y[1], z[1], *(het - x for tk, x in theo.items() if tk not in (y[0], z[0]))), y, z) for y in vao for z in ra if y[0] != z[0]),
			key=lambda d: d[0], default=(0.0, None, None))
		if x < TINY:
			break
		out.append((y[0], z[0], x))
		y[1], z[1], tong = y[1] - x, z[1] - x, tong - x
	return out


def _rounded(ds: list) -> list:
	"""[(tài khoản tiền, dòng, số tiền)] làm tròn tới xu, phần lẻ vào khoản lớn nhất của tài khoản ấy, trừ tiền chuyển: chuyển đi bao nhiêu thì đến bấy nhiêu."""
	theo = collections.defaultdict(list)
	for tk, d, x in ds:
		theo[tk].append([d, x])
	for dong in theo.values():
		tong = round(_total(dong), 2)
		for y in dong:
			y[1] = round(y[1], 2)
		lon = max(dong, key=lambda y: (y[0][0] != "transfer", y[1]))
		lon[1] = round(lon[1] + tong - _total(dong), 2)
	return [(tk, d, x) for tk, dong in theo.items() for d, x in dong if x]


def groups(now: dict, before: dict | None, labels: dict) -> list:
	"""[{key, label, amount, prev}] khoản lớn trước. before = None: không có kỳ để so."""
	khoa = {k for k in now if abs(now[k]) > 0.5} | {k for k in before or {} if abs(before[k]) > 0.5}
	return [{"key": k, "label": labels[k], "amount": money(now.get(k)), "prev": money(before.get(k)) if before is not None else None}
		for k in sorted(khoa, key=lambda k: (-now.get(k, 0.0), -(before or {}).get(k, 0.0), k))]


def account_page(comp: str, accs: sc.Accounts, a, per, largest=False, only="") -> dict:
	"""Sổ của một tài khoản tiền trong kỳ (xem bc.api.dt.get_account)."""
	dau, no, co = sc.movements(comp, accs, [a.name], per.start, per.to).get(a.name, (0.0, 0.0, 0.0))
	khoan, phieu = {True: collections.defaultdict(float), False: collections.defaultdict(float)}, []
	for v in vouchers(comp, accs, [x.name for x in sc.cash_accounts(accs)], per.start, per.to, [a.name]):
		tat = [f[1:] for f in v.flows if f[0] == a.name]
		for coming, k, *_x, tien in tat:
			khoan[coming][k] += tien
		v.phan = [f for f in tat if not only or only == ("transfer" if f[1] == "transfer" else "in" if f[0] else "out")]
		v.chia = len(v.phan) < len(tat) or len({f[0] for f in tat}) > 1
		phieu.append((v, _in_out(tat), _in_out(v.phan)))
	chuyen_vao, chuyen_ra = khoan[True].pop("transfer", 0.0), khoan[False].pop("transfer", 0.0)
	dong, hien = [], []   # hien: phần đang lọc của từng dòng; số dư sau mỗi dòng thì vẫn tính cả chứng từ
	for ngay, ds in itertools.groupby(reversed(phieu), key=lambda x: x[0].date):
		kin, kin_hien = (0.0, 0.0), (0.0, 0.0)
		for v, ca, loc in ds:
			if v.private:
				kin, kin_hien = (kin[0] + ca[0], kin[1] + ca[1]), (kin_hien[0] + loc[0], kin_hien[1] + loc[1])
			elif any(ca):
				dong.append((ngay, v, *ca))
				hien.append(loc)
		if any(kin):
			dong.append((ngay, None, *kin))
			hien.append(kin_hien)
	rows, listed, cut = sc.page_rows(dong, 1, dau + no - co, largest, hien if only else None)
	sc.fill_rows(a, rows, [v and _doc(a, v, accs) for v in listed])
	for r, v in zip(rows, listed):
		if v and v.noi_bo:
			r["transfer"] = True
	return {"opening": money(dau), "in": money(sum(khoan[True].values())), "out": money(sum(khoan[False].values())), "transfer_in": money(chuyen_vao),
		"transfer_out": money(chuyen_ra), "closing": money(dau + no - co),
		"in_groups": groups(khoan[True], None, FLOW_IN), "out_groups": groups(khoan[False], None, FLOW_OUT), "rows": rows, "cut": cut}


def _in_out(phan: list) -> tuple:
	"""(tiền vào, tiền ra) của các khoản phan."""
	return tuple(sum(f[-1] for f in phan if f[0] == coming) for coming in (True, False))


def _doc(a, v, accs: sc.Accounts) -> tuple:
	"""Chứng từ v cho _so_cai.fill_rows, trên sổ của tài khoản tiền a. v.phan: các khoản của a, theo bộ lọc. Tờ chỉ có một việc thì đối ứng là các dòng ghi trên
	tờ. Phần ấy chỉ là chuyển nội bộ (v.noi_bo), chỉ là một phần của tờ, vừa có vào vừa có ra (v.chia), hay tờ còn việc khác nên các dòng đối ứng không khớp
	với các khoản, thì đối ứng là đúng các khoản ấy; có cả hai chiều thì tiền ra mang dấu trừ. Chuyển nội bộ đứng sau thu chi."""
	dong = v.lines + [(accs[tk], "", "", x) for tk, x in v.cash.items()]
	v.noi_bo = all(k == "transfer" for _coming, k, *_x in v.phan)
	if not v.noi_bo and not v.revalued and not v.chia:
		tho = sc._counters(a, dong)
		if v.type in INVOICES or ({d[0].name for d in tho if not _vat(d[0])} == {f[2].name for f in v.phan if f[2]}
			and abs(sum(abs(d[3]) for d in tho) - sum(f[-1] for f in v.phan)) < 1):
			return v.type, v.voucher, dong, None
	hai, tong = len({f[0] for f in v.phan}) > 1, collections.defaultdict(float)
	for _coming, _k, kia, _ben, _ai, x in v.phan:
		tong[kia and kia.name] += x
	xep = sorted((f for f in v.phan if f[2]), key=lambda f: (f[1] == "transfer", -tong[f[2].name], f[2].name, -f[-1]))
	return v.type, v.voucher, dong, [(kia, ben, ai, x if coming or not hai else -x) for coming, _k, kia, ben, ai, x in xep]

# -*- coding: utf-8 -*-
"""bc.api.tc — Báo cáo tài chính: bảng cân đối, kết quả kinh doanh, số dư và phát sinh của từng tài khoản, sổ chi tiết của một tài khoản.

Mọi số tính từ sổ cái (bc.api._so_cai), cùng các dòng mà báo cáo chuẩn của ERPNext đọc. Khác ERPNext ở hai chỗ, đều cố ý: kết quả kinh doanh bỏ mọi bút toán
kết chuyển, không chỉ Period Closing Voucher; bảng cân đối để người nợ mình ở tài sản và mình nợ người ta ở nợ phải trả, không bù trừ với nhau trong một tài
khoản."""

from __future__ import annotations

import collections
import datetime

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from bc.api import _so_cai as sc
from bc.api import cn, dt
from bc.api._common import _guard, fy_range, iso
from bc.api._so_cai import TINY, money

# (dòng, tên, giải nghĩa). Tài khoản nào vào dòng nào: _so_cai.PLACE.
ASSETS = (
	("cash", "Tiền mặt, tiền gửi ngân hàng", ""),
	("invest", "Tiền gửi có kỳ hạn, đầu tư ngắn hạn", ""),
	("receivable", "Khách hàng còn nợ", ""),
	("supplier_advance", "Trả trước cho nhà cung cấp", "tiền đã trả, chưa nhận hàng hoặc hoá đơn"),
	("other_receivable", "Tạm ứng, phải thu khác", ""),
	("bad_debt", "Dự phòng nợ khó đòi", ""),
	("stock", "Hàng tồn kho", "nguyên liệu, bao bì, hàng làm dở, thành phẩm"),
	("vat", "Thuế GTGT được khấu trừ", "trừ vào thuế phải nộp kỳ sau"),
	("tax_paid", "Thuế nộp thừa", ""),
	("prepaid", "Chi phí trả trước", "đã trả, tính dần vào chi phí các tháng sau"),
	("fixed", "Tài sản cố định", "giá mua trừ phần đã hao mòn"),
	("building", "Xây dựng, mua sắm dở dang", ""),
	("property", "Bất động sản đầu tư", ""),
	("long_invest", "Đầu tư dài hạn", ""),
	("other_asset", "Tài sản khác", ""),
)
LIABILITIES = (
	("payable", "Nợ nhà cung cấp", ""),
	("unbilled", "Hàng đã nhận, chưa có hoá đơn", ""),
	("customer_advance", "Khách hàng trả trước", "khách đưa trước, trả thừa hoặc đã trả hàng lại"),
	("tax", "Thuế phải nộp", ""),
	("wages", "Nợ lương, thưởng người lao động", ""),
	("accrued", "Chi phí phải trả", "đã tính vào chi phí, chưa trả tiền"),
	("other_payable", "Phải trả khác", "bảo hiểm, công đoàn, ký quỹ và các khoản khác"),
	("loan", "Vay", ""),
	("provision", "Dự phòng phải trả", ""),
	("welfare", "Quỹ khen thưởng, phúc lợi", ""),
)
EQUITY = (
	("capital", "Vốn góp của chủ sở hữu", ""),
	("retained", "Lãi để lại, chưa chia", "gồm cả lãi lỗ của kỳ chưa kết chuyển"),
	("other_equity", "Các quỹ, vốn khác", ""),
	("temporary", "Số dư đầu kỳ chưa cân", "kế toán chưa nhập đủ số dư ban đầu"),
)
SIDES = (("assets", ASSETS), ("liabilities", LIABILITIES), ("equity", EQUITY))
UNCLOSED = "Lãi, lỗ chưa kết chuyển sang tài khoản lợi nhuận"

# (dòng, tên, dấu trước dòng, các dòng cộng lại). "=" là dòng tổng.
PROFIT = (
	("revenue", "Doanh thu bán hàng", "", ()),
	("deduction", "Chiết khấu, hàng trả lại", "-", ()),
	("net_revenue", "Doanh thu thuần", "=", ("revenue", "deduction")),
	("cost", "Giá vốn hàng bán", "-", ()),
	("making", "Chi phí sản xuất chưa vào giá thành", "-", ()),
	("gross", "Lãi gộp", "=", ("net_revenue", "cost", "making")),
	("selling", "Chi phí bán hàng", "-", ()),
	("admin", "Chi phí quản lý", "-", ()),
	("unsorted", "Chi phí chưa xếp loại", "-", ()),
	("fin_income", "Thu tài chính", "+", ()),
	("fin_cost", "Chi phí tài chính, lãi vay", "-", ()),
	("operating", "Lãi từ kinh doanh", "=", ("gross", "selling", "admin", "unsorted", "fin_income", "fin_cost")),
	("other_income", "Thu nhập khác", "+", ()),
	("other_cost", "Chi phí khác", "-", ()),
	("before_tax", "Lãi trước thuế", "=", ("operating", "other_income", "other_cost")),
	("income_tax", "Thuế thu nhập doanh nghiệp", "-", ()),
	("net", "Lãi sau thuế", "=", ("before_tax", "income_tax")),
)


@frappe.whitelist()
def get_statements(ky=None, so="prev", refresh=0):
	"""Ba báo cáo của một kỳ, tính một lượt nên luôn khớp nhau. ky: tháng, quý hoặc năm tài chính (_so_cai.period); so = prev: so với kỳ trước, year: cùng kỳ
	năm trước.

	{meta: {today, first_day, later: số chứng từ ghi ngày sau hôm nay, không tính, cached, generated_at: sổ cái đọc lúc nào}, period, compare: {key, from, to,
	has_data},
	 balance: {compare: {date, has_data, opening}, sides: [{key: assets | liabilities | equity, amount, prev, lines: [{key, label, hint, amount, prev, accounts:
	 [{key | null, no, name, amount, prev}]}]}], no_opening: sổ chưa nhập số dư đầu kỳ bao giờ,
	   diff: tài sản − nguồn vốn, khác 0 là sổ cái có chứng từ ghi lệch, year: {from, profit}: lãi sau thuế từ đầu năm tài chính đến cuối kỳ, đã nằm trong
	   dòng retained};
	   compare.date: prev là số dư hết ngày ấy: so = prev thì là ngày trước kỳ, year thì là ngày cuối đem so; opening: "2025-05" khi sổ mới bắt đầu trong kỳ,
	   prev là số dư ban đầu kế toán nhập, phần lớn nhập trong tháng ấy | null,
	 income: {lines: [{key, label, op, amount, prev, accounts}], full: {from, to, before_tax} | null: cả kỳ để so, khi kỳ này chưa hết, why (_why) | null,
	 missing (_missing) | null,
	   months: [{key, revenue, before_tax, has_data}] 12 tháng đến cuối kỳ, closed: số bút toán kết chuyển đã bỏ ra, books (_books)},
	 accounts: [{key, no, name, group: assets | liabilities | equity | income | expense, opening | null, inc, dec, closing, hint: chỉ có ở tài khoản trừ vào
	 doanh thu}]}.
	amount của dòng có dấu "-" là số dương của chi phí. Không có kỳ để so thì prev = null. Tài khoản tiền có thêm cash: true, sổ của nó thuộc mảng Dòng tiền.
	Chỉ nhớ tạm khối tháng (_so_cai.cube), mọi số ở đây tính từ đó: đổi kỳ, sang màn khác rồi quay lại không phải đọc lại cả sổ cái."""
	_guard("bao-cao-tai-chinh")
	comp, today = cn.company(), getdate(nowdate())
	per, so = sc.period(ky, today), "year" if so == "year" else "prev"
	if per.kind == "range":
		frappe.throw(_("Báo cáo tài chính xem theo tháng, quý hoặc năm."))
	sc.forget(refresh)
	accs = sc.accounts(comp)
	cub = sc.cube(comp, accs, today)
	dau, het = sc.month_of(per.start), sc.month_of(per.to)
	ss = sc.compare(per, so, getdate(cub["first"]) if cub["first"] else None)
	den_nay = [r for r in cub["rows"] if r[3] <= het]
	dau_ky = [r for r in den_nay if r[3] < dau or r[4]]
	trong_ky, ket = [r for r in den_nay if r[3] >= dau], [c for c in cub["closed"] if dau <= c[1] <= het]
	# Cột để so là số dư ngày trước kỳ, đúng như màn của tháng ấy. Sổ mới bắt đầu trong kỳ, tức là trước đó chưa có gì hay chỉ có hoá đơn cũ nhập giữ ngày cũ, vài
	# tờ lẻ, thì là số dư ban đầu, kể cả phần ghi trong kỳ
	truoc = [r for r in den_nay if r[3] < dau]
	moi = so == "prev" and sum(r[5] for r in dau_ky if r[3] >= dau) > 10 * sum(r[5] for r in truoc if not r[4])
	truoc, ban_dau = dau_ky if moi else truoc if so == "prev" else sc.part(cub, 0, ss["to"])[0], collections.Counter()
	for r in dau_ky if moi else ():
		ban_dau[r[3]] += r[5] * r[4]
	mo = max(sorted(ban_dau), key=lambda d: ban_dau[d], default=None)
	k_truoc = _income(accs, *sc.part(cub, sc.month_of(ss["from"]), ss["to"])) if ss["has_data"] else None
	nam, thang = fy_range(per.to)["fy_start"], _by_month(accs, cub, per.to)
	tu_nam = _income(accs, [r for r in den_nay if r[3] >= sc.month_of(nam)], [c for c in cub["closed"] if sc.month_of(nam) <= c[1] <= het])
	can_doi, ds = _balance(accs, den_nay, truoc if truoc else None), _accounts(accs, dau_ky, trong_ky, ket)
	tien = {a.ma for a in accs.values() if sc.is_cash(a)}
	for r in ds + [x for ben in can_doi["sides"] for dong in ben["lines"] for x in dong["accounts"]]:
		if r["key"] in tien:
			r["cash"] = True
	return {
		"meta": {**cub["meta"], "today": iso(today), "first_day": cub["first"], "later": cub["later"]}, "period": sc.period_out(per),
		"compare": {**ss, "from": iso(ss["from"]), "to": iso(ss["to"])},
		"balance": {"compare": {"date": iso(per.start - datetime.timedelta(days=1) if so == "prev" else ss["to"]), "has_data": bool(truoc),
			"opening": f"{mo // 100}-{mo % 100:02d}" if mo else None}, **can_doi,
			"no_opening": not any(r[4] or accs[r[0]].dong[0] == "temporary" for r in cub["rows"]),
			"year": {"from": iso(nam), "profit": money(sum(tu_nam.values()))}},
		"income": {**_income_lines(accs, _income(accs, trong_ky, ket), k_truoc),
			"full": _full(accs, cub, per, so, ss["to"]) if ss["has_data"] else None,
			"months": _months(accs, cub, thang), "missing": _missing(accs, thang), "closed": len({c[4] for c in ket}),
			"books": _books(accs, cub, per, thang)},
		"accounts": ds,
	}


# ─── Bảng cân đối ────────────────────────────────────────────────────────────
def _balance(accs, now: list, before: list | None) -> dict:
	dong = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0]))  # {dòng: {tài khoản, "" = lãi lỗ chưa kết chuyển: [nay, trước]}}
	for i, rows in enumerate((now, before or [])):
		for (line, tk), v in sc.place(accs, rows).items():
			if line in sc.PROFIT_LINES:
				line, tk = "retained", ""
			elif line == "closing":
				line = "retained"
			dong[line][tk][i] += v if line in sc.ASSET_LINES else -v
	sides = []
	for ben, ds in SIDES:
		lines = []
		for key, ten, nghia in ds:
			tk = [(accs[x].so or "~", accs[x].ten, x, v) if x else ("~~", "", x, v)
				for x, v in dong.get(key, {}).items() if abs(v[0]) > 0.5 or abs(v[1]) > 0.5]
			if tk:
				lines.append({"key": key, "label": ten, "hint": nghia, **_pair([sum(x[3][i] for x in tk) for i in (0, 1)], before is not None),
					"accounts": [{**(sc.public(accs[x]) if x else {"key": None, "no": "", "name": UNCLOSED}), **_pair(v, before is not None)}
						for _so, _ten, x, v in sorted(tk)]})
		tong = [sum(v[i] for key, *_x in ds for v in dong.get(key, {}).values()) for i in (0, 1)]
		sides.append({"key": ben, **_pair(tong, before is not None), "lines": lines, "exact": tong[0]})
	return {"diff": money(sides[0].pop("exact") - sides[1].pop("exact") - sides[2].pop("exact")), "sides": sides}


def _pair(v, co_truoc: bool, dau: int = 1) -> dict:
	return {"amount": money(dau * v[0]), "prev": money(dau * v[1]) if co_truoc else None}


# ─── Kết quả kinh doanh ──────────────────────────────────────────────────────
def _income(accs, rows: list, closed: list) -> dict:
	"""{tài khoản doanh thu, chi phí: có − nợ}, không kể kết chuyển. Doanh thu dương, chi phí âm, cộng hết lại là lãi."""
	out = collections.defaultdict(float)
	for tk, _loai, _ai, _thang, _mo, no, co in rows:
		if sc.is_profit(accs[tk]):
			out[tk] += co - no
	for tk, _thang, no, co, _so in closed:
		out[tk] -= co - no
	return out


def _totals(accs, tk: dict) -> dict:
	"""{dòng: số có dấu} của PROFIT."""
	s = collections.defaultdict(float)
	for x, v in tk.items():
		s[accs[x].dong[0]] += v
	for key, _ten, op, cong in PROFIT:
		if op == "=":
			s[key] = sum(s[k] for k in cong)
	return s


def _income_lines(accs, now: dict, before: dict | None) -> dict:
	a, b = _totals(accs, now), _totals(accs, before or {})
	theo = collections.defaultdict(list)
	for x in {*now, *(before or {})}:
		v = (now.get(x, 0.0), (before or {}).get(x, 0.0))
		if abs(v[0]) > 0.5 or abs(v[1]) > 0.5:
			theo[accs[x].dong[0]].append((accs[x].so or "~", accs[x].ten, x, v))
	lines = []
	for key, ten, op, _cong in PROFIT:
		dau, tk = -1 if op == "-" else 1, sorted(theo[key])
		if op != "=" and not tk and key not in ("revenue", "cost", "selling", "admin"):
			continue
		lines.append({"key": key, "label": ten, "op": op, **_pair((a[key], b[key]), before is not None, dau),
			**({} if op == "=" else {"accounts": [{**sc.public(accs[x]), **_pair(v, before is not None, dau)} for _so, _ten, x, v in tk]})})
	return {"lines": lines, "why": _why(a, b) if before is not None else None}


def _why(a: dict, b: dict) -> list:
	"""Vì sao lãi khác kỳ để so: [{key: volume | margin | gross | selling | admin | unsorted | finance | other, effect: làm lãi thêm / bớt bao nhiêu, from, to}],
	cộng effect lại đúng bằng phần chênh của lãi trước thuế. Lấy trước thuế vì thuế thu nhập doanh nghiệp thường ghi theo quý, tháng ghi thuế không phải là tháng
	làm ăn kém đi.
	Lãi gộp chênh vì hai lẽ: doanh thu (tính ở tỷ lệ lãi gộp của kỳ để so) và tỷ lệ lãi gộp (tính trên doanh thu kỳ này). Một trong hai kỳ lỗ gộp thì không
	tách:
	bán nhiều hơn mà nhân với tỷ lệ âm lại thành bớt lãi."""
	r1, r0, g1, g0 = a["net_revenue"], b["net_revenue"], a["gross"], b["gross"]
	if min(r0, r1, g0, g1) > 0:
		out = [{"key": "volume", "effect": (r1 - r0) * g0 / r0, "from": r0, "to": r1},
			{"key": "margin", "effect": (g1 / r1 - g0 / r0) * r1, "from": g0 / r0 * 100, "to": g1 / r1 * 100}]
	else:
		out = [{"key": "gross", "effect": g1 - g0, "from": g0, "to": g1}]
	for key, dong in (("selling", ("selling",)), ("admin", ("admin",)), ("unsorted", ("unsorted",)), ("finance", ("fin_income", "fin_cost")),
		("other", ("other_income", "other_cost"))):
		x, y = sum(a[k] for k in dong), sum(b[k] for k in dong)
		out.append({"key": key, "effect": x - y, "from": -y, "to": -x})
	return [{"key": x["key"], "effect": money(x["effect"]), "from": money(x["from"]), "to": money(x["to"])} for x in out if abs(x["effect"]) > 0.5]


def _full(accs, cub: dict, per, so: str, to) -> dict | None:
	"""Cả kỳ để so, không dừng ở cùng ngày: kỳ này chưa hết thì người xem cần biết kỳ trước rồi kết thúc ra sao. to: ngày cuối đã lấy để so; đã lấy trọn
	(kỳ này đã hết, hay ngày 30/12 so với tháng 11 chỉ có 30 ngày) thì không còn gì để nói thêm."""
	tu = per.last_year[0] if so == "year" else per.prev[0]
	den = sc.shift(per.end, -12) if so == "year" else per.start - datetime.timedelta(days=1)
	if to == den:
		return None
	a, b = sc.month_of(tu), sc.month_of(den)
	s = _totals(accs, _income(accs, [r for r in cub["rows"] if a <= r[3] <= b], [c for c in cub["closed"] if a <= c[1] <= b]))
	return {"from": iso(tu), "to": iso(den), "before_tax": money(s["before_tax"])}


def _books(accs, cub: dict, per, thang: list) -> str | None:
	"""Kế toán đã khoá sổ tháng cuối của kỳ chưa, tức là quá nửa doanh thu, chi phí của tháng đã kết chuyển sang 911, 421: một tờ sửa chi phí năm trước ghi thẳng
	với 421 thì chưa phải. "closed" | "open" | None: kỳ chưa hết, hay ba tháng trước đó cũng không khoá quá một tháng, nên có lẽ công ty không khoá sổ hằng
	tháng."""
	if per.running:
		return None
	da = dict(cub["books"])   # 521 kết chuyển sang 511 thì cộng lại bằng 0
	xong = [da.get(sc.month_of(d), 0.0) > max(sc.volume(accs, tk) / 2, 1) for d, tk in thang[:-5:-1]]
	return "closed" if xong[0] else "open" if sum(xong[1:]) > 1 else None


def _by_month(accs, cub: dict, den: datetime.date) -> list:
	"""[(ngày đầu tháng, _income của tháng)] của 12 tháng đến tháng của ngày den, cũ trước."""
	thang = [sc.shift(den.replace(day=1), -i) for i in range(11, -1, -1)]
	theo = {sc.month_of(d): ([], []) for d in thang}
	for i, ds in enumerate((cub["rows"], cub["closed"])):
		for r in ds:
			t = r[1] if i else r[3]
			if t in theo:
				theo[t][i].append(r)
	return [(d, _income(accs, *theo[sc.month_of(d)])) for d in thang]


def _months(accs, cub: dict, thang: list) -> list:
	out = []
	for d, tk in thang:
		s = _totals(accs, tk)
		out.append({"key": f"{d:%Y-%m}", "revenue": money(s["net_revenue"]), "before_tax": money(s["before_tax"]),
			"has_data": bool(cub["first"]) and f"{d:%Y-%m}" >= cub["first"][:7]})
	return out


def _missing(accs, thang: list) -> dict | None:
	"""Chi phí mà cả ba tháng trước đều có, tháng cuối của kỳ chưa ghi đồng nào: lương, khấu hao, tiền thuê thường ghi sau cùng, chưa ghi thì lãi đang cao hơn
	thật.
	{month, amount: các khoản đó ở tháng liền trước, accounts: [{key, no, name, amount}] lớn trước} | null. Thiếu giá vốn thì cả dòng Giá vốn bằng 0, màn hình
	đã nói riêng."""
	(_a, a), (_b, b), (_c, c), (d, nay) = thang[-4:]
	thieu = lambda tk: all(x.get(tk, 0.0) < -0.5 for x in (a, b, c)) and abs(nay.get(tk, 0.0)) < 0.5  # noqa: E731
	ds = sorted(((-v, tk) for tk, v in c.items() if accs[tk].dong[0] in ("selling", "admin", "unsorted", "fin_cost") and thieu(tk)),
		key=lambda x: (-x[0], x[1]))
	return {"month": f"{d:%Y-%m}", "amount": money(sum(x[0] for x in ds)),
		"accounts": [{**sc.public(accs[tk]), "amount": money(v)} for v, tk in ds]} if ds else None


# ─── Từng tài khoản ──────────────────────────────────────────────────────────
def group_of(a) -> str:
	line = a.dong[0]
	if sc.is_profit(a):
		return "income" if line in sc.INCOME_LINES or line == "deduction" else "expense"
	if sc.two_sided(a):
		return "assets" if sc.debit_side(a) else "liabilities"
	return next((ben for ben, ds in SIDES if line in {x[0] for x in ds}), "equity")  # 911: cùng nhóm với lợi nhuận


def _accounts(accs, dau_ky: list, trong_ky: list, ket: list) -> list:
	x = collections.defaultdict(lambda: [0.0, 0.0, 0.0])  # {tài khoản: [dư đầu, nợ, có]}
	for tk, *_x, no, co in dau_ky:
		if not sc.is_profit(accs[tk]):
			x[accs[tk].name][0] += no - co
	for tk, _loai, _ai, _thang, mo, no, co in trong_ky:
		if not mo or sc.is_profit(accs[tk]):
			x[accs[tk].name][1] += no
			x[accs[tk].name][2] += co
	for tk, _thang, no, co, _so in ket:
		x[tk][1] -= no
		x[tk][2] -= co
	out = []
	for tk, (dau, no, co) in x.items():
		a = accs[tk]
		if max(abs(dau), abs(no), abs(co)) < 0.5:
			continue
		tang, giam = (no, co) if sc.debit_side(a) else (co, no)
		dau = dau if sc.debit_side(a) else -dau
		out.append({**sc.public(a), "group": group_of(a), "opening": None if sc.is_profit(a) else money(dau), "inc": money(tang), "dec": money(giam),
			"closing": money(dau + tang - giam),
			**({"hint": "trừ vào doanh thu"} if a.dong[0] == "deduction" else {})})
	return sorted(out, key=lambda r: (r["no"] or "~", r["name"]))


@frappe.whitelist()
def get_account(tk="", ky=None, xep=None, chieu=None, refresh=0):
	"""Sổ chi tiết của một tài khoản trong kỳ; tk: khoá của tài khoản (accounts[].key), xep = big: số lớn trước. Tài khoản tiền: như bc.api.dt.get_account
	(chieu chỉ dùng ở đó). Tài khoản khác:

	{meta, period, account: {key, no, name, kind: balance | profit, side: debit | credit: bên ghi tăng}, sort, opening | null, inc, dec, closing,
	 split: null | {receivable, payable, party: customer | supplier | "", receivable_count, payable_count: số khách, nhà cung cấp | null, later: số chứng từ của
	   tài khoản ghi ngày sau hôm nay, không tính ở đây | null}: số dư cuối kỳ tách người còn nợ mình và mình còn nợ người ta, như trên bảng cân đối; người
	   khác, nhất là nhân viên, thì không đếm người, không đếm chứng từ,
	 closed: null | {count, amount}: bút toán kết chuyển không kể ở đây (tài khoản doanh thu, chi phí),
	 rows, cut: như bc.api.dt.get_account}. Tài khoản doanh thu, chi phí không có số dư đầu kỳ: balance là số cộng dồn trong kỳ."""
	_guard("bao-cao-tai-chinh")
	comp, today = cn.company(), getdate(nowdate())
	per, accs = sc.period(ky, today), sc.accounts(comp)
	a = sc.find(accs, tk)
	sc.forget(refresh)
	if sc.is_cash(a):
		_guard("dong-tien")   # sổ của tài khoản tiền là của mảng Dòng tiền: ẩn mảng đó thì mở từ đây cũng không được
	if a.name in {x.name for x in sc.cash_accounts(accs)}:
		return dt.cash_page(comp, accs, a, per, today, xep, chieu)
	return {"meta": {"today": iso(today), "first_day": iso(sc.first_day(comp))}, "period": sc.period_out(per),
		"account": {**sc.public(a), "kind": "profit" if sc.is_profit(a) else "balance", "side": "debit" if sc.debit_side(a) else "credit"},
		"sort": "big" if xep == "big" else "new", **_page(comp, accs, a, per, today, xep == "big")}


def _page(comp: str, accs, a, per, today, lon: bool) -> dict:
	lai_lo, dau = sc.is_profit(a), 1 if sc.debit_side(a) else -1
	ket = {k: x[a.name] for k, x in sc.closings(comp, accs, per.start, per.to).items() if a.name in x} if lai_lo else {}
	kin = sc.staff_vouchers(comp, accs, a, per.start, per.to)
	so = sc.ledger(comp, a, per.start, per.to, sc.MAX_ROWS + len(kin) + len(ket), lon)
	no, co = (so[k] - sum(x[i] for x in ket.values()) for i, k in enumerate(("debit", "credit")))
	mo = 0.0 if lai_lo else dau * so["opening"]
	tang, giam = (no, co) if dau > 0 else (co, no)
	tru = lambda k, x: tuple(x[i] - ket.get(k, (0.0, 0.0))[i] for i in (0, 1))  # noqa: E731
	co_so = lambda x: max(abs(x[0]), abs(x[1])) > TINY  # noqa: E731
	dong = [(k[2], k, *tru(k, x)) for k, *x in so["vouchers"] if k not in kin and co_so(tru(k, x))]
	ngay = collections.defaultdict(lambda: [0.0, 0.0])
	for k, x in kin.items():
		for i, v in enumerate(tru(k, x)):
			ngay[k[2]][i] += v
	dong += [(d, None, *x) for d, x in ngay.items() if co_so(x)]
	dong.sort(key=lambda x: (-x[0].toordinal(), x[1] is None))
	rows, listed, cut = sc.page_rows(dong, dau, mo + tang - giam, lon)
	lines = sc.voucher_lines(comp, accs, [k for k in listed if k], a)
	sc.fill_rows(a, rows, [k and (k[0], k[1], lines[k], None) for k in listed])
	return {"opening": None if lai_lo else money(mo), "inc": money(tang), "dec": money(giam), "closing": money(mo + tang - giam),
		"split": _split(comp, accs, a, per.to, today),
		"closed": {"count": len({k[:2] for k in ket}), "amount": money(abs(sum(x[0] - x[1] for x in ket.values())))} if ket else None, "rows": rows, "cut": cut or so["cut"]}


def _split(comp: str, accs, a, end, today) -> dict | None:
	"""Số dư của tài khoản a đến hết ngày end, tách như bảng cân đối: người còn nợ mình, mình còn nợ người ta."""
	if not sc.two_sided(a):
		return None
	cap = collections.defaultdict(list)  # {(dòng khi dư nợ, dòng khi dư có): [tên tài khoản]}
	for ten, x in accs.items():
		if not x.is_group:
			cap[x.dong[:2]].append(ten)
	rows, khac = _balances(comp, cap[a.dong[:2]], end), ("other_receivable", "other_payable")
	# Người ghi trên 141, 138, hay nhân viên ghi trên 131: bảng cân đối cộng số của người đó ở mọi tài khoản như vậy rồi mới xếp bên, nên phải đọc cả các tài
	# khoản kia.
	rieng = {r[1:3] for r in rows if accs[r[0]] is a and r[1] and r[2] and sc.OWNER.get(a.dong[0]) != r[1]}
	lien = [ds for k, ds in cap.items() if k[0] in sc.OWNER and k != a.dong[:2]]
	if rieng and (a.dong[0] in sc.OWNER or a.dong[:2] == khac):
		rows += _balances(comp, cap[khac], end) if a.dong[:2] != khac else []
		rows += _balances(comp, sum(lien, []), end, rieng)
	out, loai_dt = {"receivable": 0.0, "receivable_count": 0, "payable": 0.0, "payable_count": 0}, set()
	for line, tk, loai, _ai, v in sc.sides(accs, rows):
		if tk == a.name and abs(v) > 0.5:
			ben = "receivable" if line in sc.ASSET_LINES else "payable"
			out[ben] += v if ben == "receivable" else -v
			out[f"{ben}_count"] += 1
			loai_dt.add(loai)
	party = {"Customer": "customer", "Supplier": "supplier"}.get(loai_dt.pop(), "") if len(loai_dt) == 1 else ""
	p = {"tk": a.names, "today": today}
	sau = cint(frappe.db.sql(f"""SELECT COUNT(DISTINCT voucher_type, voucher_no) FROM `tabGL Entry` WHERE {sc.scope(comp, p)} AND account IN %(tk)s
		AND posting_date > %(today)s""", p)[0][0]) if party else None
	return {"receivable": money(out["receivable"]), "payable": money(out["payable"]), "party": party,
		**{k: v if party else None for k, v in out.items() if k.endswith("_count")}, "later": sau}


def _balances(comp: str, names: list, end, only=None) -> list:
	"""Số dư đến hết ngày end theo tài khoản và đối tượng, dạng dòng mà _so_cai.sides đọc; only: chỉ các (loại, đối tượng) này."""
	if not names:
		return []
	p, dk = {"end": end, "names": names}, ""
	if only:
		p["loai"], p["ai"], dk = [x[0] for x in only], [x[1] for x in only], "AND party_type IN %(loai)s AND party IN %(ai)s"
	return [(tk, loai, sc.who(ai), 0, 0, flt(no), flt(co)) for tk, loai, ai, no, co in frappe.db.sql(
		f"""SELECT account, IFNULL(party_type, ''), IFNULL(party, ''), SUM(debit), SUM(credit) FROM `tabGL Entry`
		WHERE {sc.scope(comp, p)} AND account IN %(names)s AND posting_date <= %(end)s {dk} GROUP BY account, IFNULL(party_type, ''), IFNULL(party, '')""",
		p)]

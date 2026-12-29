# -*- coding: utf-8 -*-
"""bc.api._tien — Tiền vào từ đâu, ra cho việc gì. Không có method nào gọi được từ ngoài; bc.api.dt và sổ của tài khoản tiền dùng chung.

Mỗi chứng từ thu chi được chia theo các dòng đối ứng của nó trên sổ cái. Chuyển giữa các tài khoản tiền của công ty là khoản "transfer", không phải tiền vào
hay tiền ra.
Chứng từ có dòng của nhân viên (_so_cai.staff) không bao giờ hiện riêng: gộp theo ngày, không tên, không số chứng từ, không đếm số chứng từ.
"""

from __future__ import annotations

import collections
import itertools

import frappe
from frappe.utils import flt

from bc.api import _so_cai as sc
from bc.api._common import iso
from bc.api._so_cai import TINY, money

FLOW_IN = {"customer": "Khách hàng trả", "supplier": "Nhà cung cấp trả lại", "advance": "Nhân viên hoàn lại", "tax": "Thuế, bảo hiểm hoàn lại",
	"deposit": "Nhận lại tiền cọc, nhận ký quỹ",
	"finance": "Lãi tiền gửi, thu tài chính", "loan": "Tiền vay", "capital": "Chủ sở hữu góp vốn", "invest": "Rút tiền gửi có kỳ hạn, thu hồi đầu tư",
	"asset": "Bán tài sản",
	"opening": "Số dư ban đầu nhập vào sổ", "other": "Thu khác", "transfer": "Chuyển từ tài khoản khác của công ty"}
FLOW_OUT = {"supplier": "Trả nhà cung cấp, mua hàng", "wages": "Lương, thưởng", "insurance": "Bảo hiểm, công đoàn", "tax": "Nộp thuế",
	"advance": "Tạm ứng, hoàn chi cho nhân viên",
	"selling": "Chi phí bán hàng", "admin": "Chi phí quản lý", "making": "Chi phí sản xuất", "prepaid": "Chi phí trả trước",
	"finance": "Lãi vay, phí ngân hàng",
	"customer": "Trả lại khách hàng", "deposit": "Đặt cọc, trả ký quỹ", "asset": "Mua tài sản, xây dựng", "invest": "Gửi có kỳ hạn, đầu tư",
	"loan": "Trả nợ vay",
	"profit": "Chia lợi nhuận, trả vốn", "opening": "Số dư ban đầu nhập vào sổ", "other": "Chi khác", "transfer": "Chuyển sang tài khoản khác của công ty"}
_IN_AS = {"wages": "advance", "insurance": "tax"}
_OUT_AS = {"capital": "profit"}
_BY_PARTY = {"Customer": "customer", "Supplier": "supplier", "Employee": "advance", "Shareholder": "capital"}
_INVOICE = {"Sales Invoice": "customer", "POS Invoice": "customer", "Purchase Invoice": "supplier"}
_CARRIES_VAT = ("supplier", "selling", "admin", "making", "asset", "prepaid", "other")


def flow_of(a, party_type: str, coming: bool) -> str:
	"""Khoản của một dòng đối ứng: theo tài khoản, tài khoản chung chung (phải thu, phải trả khác) thì theo loại đối tượng."""
	k = a.dong[2] or "transfer"
	if k in ("other", "customer", "supplier", "advance") and party_type:
		k = _BY_PARTY.get(party_type, k)
	k = (_IN_AS if coming else _OUT_AS).get(k, k)
	return k if k in (FLOW_IN if coming else FLOW_OUT) else "other"


def vouchers(comp: str, accs: sc.Accounts, cash: list, start, end, only=None) -> list:
	"""Chứng từ có ghi vào các tài khoản only (mặc định: mọi tài khoản tiền) trong kỳ, cũ trước, không kể số dư đầu kỳ (is_opening). cash: tên mọi tài khoản
	tiền.

	[{type, voucher, date, cash: {tài khoản tiền: (vào, ra)}, lines: [(tài khoản, loại đối tượng, đối tượng, nợ − có)] các dòng đối ứng, private: có dòng của
	nhân viên,
	flows: [(vào?, khoản, tài khoản đối ứng, loại đối tượng, đối tượng, số tiền)]}]. Σ flows vào = Σ vào, Σ flows ra = Σ ra.
	Tiền vào ứng với các dòng đối ứng ghi có, tiền ra ứng với các dòng ghi nợ, nhiều dòng thì chia theo tỷ lệ. Phần không có dòng đối ứng là chuyển giữa các
	tài khoản tiền của mình (khoản "transfer"): ra khỏi tài khoản này bao nhiêu là vào tài khoản kia bấy nhiêu. Tiền đang chuyển (113) cũng là "transfer"."""
	if not cash:
		return []
	p, la_tien, out = {"start": start, "end": end, "cash": only or cash}, set(cash), {}
	for loai, so, ngay, _luc, tk, ben, ai, no, co in frappe.db.sql(
		f"""SELECT g.voucher_type, g.voucher_no, g.posting_date, x.luc, g.account, IFNULL(g.party_type, ''), IFNULL(g.party, ''), SUM(g.debit), SUM(g.credit)
		FROM (SELECT voucher_type, voucher_no, posting_date, MIN(creation) AS luc FROM `tabGL Entry`
			WHERE {sc.scope(comp, p)} AND account IN %(cash)s AND posting_date BETWEEN %(start)s AND %(end)s AND IFNULL(is_opening, 'No') != 'Yes'
			GROUP BY voucher_type, voucher_no, posting_date) x
		STRAIGHT_JOIN `tabGL Entry` g ON g.voucher_type = x.voucher_type AND g.voucher_no = x.voucher_no AND g.posting_date = x.posting_date
		WHERE {sc.scope(comp, p, "g.")}
		GROUP BY g.voucher_type, g.voucher_no, g.posting_date, x.luc, g.account, IFNULL(g.party_type, ''), IFNULL(g.party, '')
		ORDER BY g.posting_date, x.luc, g.voucher_no, g.account""", p):
		v = out.setdefault((loai, so, ngay), frappe._dict(type=loai, voucher=so, date=ngay, cash={}, lines=collections.defaultdict(float), private=False))
		a = accs[tk]
		v.private = v.private or sc.staff(a, ben)
		if a.name in la_tien:
			truoc = v.cash.get(a.name, (0.0, 0.0))
			v.cash[a.name] = (truoc[0] + flt(no), truoc[1] + flt(co))
		else:
			v.lines[(a.name, ben, ai)] += flt(no) - flt(co)
	for v in out.values():
		v.lines = sc.split_stock([(accs[tk], ben, ai, x) for (tk, ben, ai), x in v.lines.items()])[0]
		vao, ra = (sum(x[i] for x in v.cash.values()) for i in (0, 1))
		co, no = [(d, -d[3]) for d in v.lines if d[3] < -TINY], [(d, d[3]) for d in v.lines if d[3] > TINY]
		chuyen = max(0.0, min(vao - min(vao, sum(x for _d, x in co)), ra - min(ra, sum(x for _d, x in no))))
		v.flows = _share(v, co, vao, chuyen, True) + _share(v, no, ra, chuyen, False)
	return list(out.values())


def _share(v, dong: list, tong: float, chuyen: float, coming: bool) -> list:
	"""Chia `tong` (đã gồm `chuyen` là tiền chuyển nội bộ) cho các dòng đối ứng theo tỷ lệ; phần lẻ do làm tròn vào khoản lớn nhất. Thuế GTGT đi theo khoản
	của hàng, chi phí mua kèm:
	mua văn phòng phẩm 11 triệu gồm 1 triệu thuế là 11 triệu chi phí quản lý. Hoá đơn trả tiền ngay thì cả tờ là tiền của khách, của nhà cung cấp ghi trên hoá
	đơn."""
	out = [[coming, "transfer", None, "", "", round(chuyen, 2)]] if chuyen > TINY else []
	that = tong - chuyen
	if abs(that) > TINY and not dong:  # chứng từ không cân
		out.append([coming, "other", None, "", "", round(that, 2)])
	elif abs(that) > TINY and v.type in _INVOICE:
		d = next((d for d in v.lines if d[2]), None) or max(dong, key=lambda y: y[1])[0]
		out.append([coming, _INVOICE[v.type], d[0], d[1], d[2], round(that, 2)])
	elif abs(that) > TINY:
		vat = [d for d, _x in dong if d[0].dong[0] == "vat" or d[0].lop[:4] == "3331"]
		chinh = [(d, x) for d, x in dong if d not in vat]
		kem = [(d, x) for d, x in chinh if not d[2] and d[0].dong[2] in _CARRIES_VAT] or chinh
		goc, mau = max(kem, key=lambda y: y[1])[0] if kem else None, sum(x for _d, x in dong)
		for d, x in dong:
			d = goc if goc and d in vat else d
			out.append([coming, flow_of(d[0], d[1], coming), d[0], d[1], d[2], round(x * that / mau, 2)])
	if out:
		lon = max(out, key=lambda y: abs(y[5]))
		lon[5] = round(lon[5] + tong - sum(y[5] for y in out), 2)
	return [tuple(y) for y in out]


def flows_of(v, tk: str, accs: sc.Accounts) -> list:
	"""Phần của một tài khoản tiền trong v.flows: tiền vào, ra tài khoản đó chia theo cùng tỷ lệ với cả chứng từ."""
	out = []
	for i, coming in enumerate((True, False)):
		phan = v.cash[tk][i]
		ds, tong = [list(y) for y in v.flows if y[0] == coming], sum(x[i] for x in v.cash.values())
		if abs(phan) < TINY or not ds:
			continue
		for y in ds:
			y[5] = round(y[5] * phan / tong, 2)
			if y[1] == "transfer" and not y[2]:  # tài khoản tiền ở đầu bên kia
				kia = max(((x[1 - i], k) for k, x in v.cash.items() if k != tk), default=None)
				y[2] = accs[kia[1]] if kia else accs[tk]
		lon = max(ds, key=lambda y: abs(y[5]))
		lon[5] = round(lon[5] + phan - sum(y[5] for y in ds), 2)
		out += [tuple(y) for y in ds]
	return out


def groups(now: dict, before: dict | None, labels: dict) -> list:
	"""[{key, label, amount, prev}] khoản lớn trước. before = None: không có kỳ để so."""
	khoa = {k for k in now if abs(now[k]) > 0.5} | {k for k in before or {} if abs(before[k]) > 0.5}
	return [{"key": k, "label": labels[k], "amount": money(now.get(k)), "prev": money(before.get(k)) if before is not None else None}
		for k in sorted(khoa, key=lambda k: (-now.get(k, 0.0), -(before or {}).get(k, 0.0), k))]


def account_page(comp: str, accs: sc.Accounts, a, per, largest=False, only="") -> dict:
	"""Sổ của một tài khoản tiền trong kỳ (xem bc.api.dt.get_account)."""
	cash = [x.name for x in sc.cash_accounts(accs)]
	dau, no, co = sc.movements(comp, accs, [a.name], per.start, per.to).get(a.name, (0.0, 0.0, 0.0))
	vs = vouchers(comp, accs, cash, per.start, per.to, [a.name])
	khoan = {True: collections.defaultdict(float), False: collections.defaultdict(float)}
	for v in vs:
		phan = flows_of(v, a.name, accs)
		v.noi_bo = bool(phan) and all(y[1] == "transfer" for y in phan)  # phần của tài khoản này trong phiếu chỉ là chuyển nội bộ
		for coming, k, *_x, tien in phan:
			khoan[coming][k] += tien
	chuyen_vao, chuyen_ra = khoan[True].pop("transfer", 0.0), khoan[False].pop("transfer", 0.0)
	dong = []
	for ngay, ds in itertools.groupby(reversed(vs), key=lambda v: v.date):
		kin = [0.0, 0.0]
		for v in ds:
			vao, ra = v.cash[a.name]
			if v.private:
				kin = [kin[0] + vao, kin[1] + ra]
			else:
				dong.append((ngay, v, vao, ra))
		if any(kin):
			dong.append((ngay, None, *kin))
	rows, listed, cut = sc.page_rows(dong, 1, dau + no - co, largest, only)
	sc.fill_rows(a, rows, [v and (v.type, v.voucher, v.lines + [(accs[tk], "", "", x[0] - x[1]) for tk, x in v.cash.items()]) for v in listed])
	for r, v in zip(rows, listed):
		if v and v.noi_bo:
			r["transfer"] = True
	return {"opening": money(dau), "in": money(no - chuyen_vao), "out": money(co - chuyen_ra), "transfer_in": money(chuyen_vao),
		"transfer_out": money(chuyen_ra), "closing": money(dau + no - co),
		"in_groups": groups(khoan[True], None, FLOW_IN), "out_groups": groups(khoan[False], None, FLOW_OUT), "rows": rows, "cut": cut}

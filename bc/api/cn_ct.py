# -*- coding: utf-8 -*-
"""bc.api.cn_ct — Công nợ của MỘT khách, MỘT nhà cung cấp: các số tổng, hoá đơn (chứng từ) còn nợ, sổ chi tiết công nợ.

Tính bằng chính các hàm làm nên danh sách ở bc.api.cn, nên số ở trang của một người là số trên dòng của người đó. Khách siêu thị tính
theo bảng kê của chuỗi (basis = statement) như Kế toán; riêng sổ chi tiết thì luôn là sổ cái.
Chỉ trả số chứng từ, ngày, số tiền: không diễn giải, không số hoá đơn của bên bán, không tên người lập.

Không nhớ tạm như danh sách: trang gọi hai method, đổi kỳ của sổ lại gọi thêm. Mỗi lượt một bản nhớ thì vừa ghi thêm chứng từ là phần trên và
sổ cùng một trang ra hai số nợ. Tính cho một người thì nhanh.
"""

from __future__ import annotations

import datetime
import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate, nowdate

from bc.api import cn
from bc.api._common import CHANNEL_LABELS, _guard, channel_of, forget_cached, iso

MAX_ROWS = 1000  # số chứng từ mới nhất liệt kê trong một kỳ của sổ


def _money(v) -> float:
	return round(flt(v), 2) + 0.0  # + 0.0: không trả về -0.0


def _forget_list(method: str, comp: str, today) -> None:
	"""Vừa bấm Làm mới ở trang một người: quay về danh sách cũng thấy số mới, không phải bản nhớ tạm từ trước đó."""
	for detail in ({}, {"detail": 1}):
		forget_cached(method, {"c": comp, "d": iso(today), **detail})


# ─── Khách hàng ──────────────────────────────────────────────────────────────
def _customer(customer) -> dict:
	"""Khách mang mã này. Từ đây dùng mã trong dữ liệu (name): chữ hoa thường, dấu cách cuối của mã gửi lên không phân biệt."""
	who = frappe.db.get_value("Customer", {"name": cstr(customer)}, ["name", "customer_name", "customer_group", "disabled"], as_dict=True)
	if not who:
		frappe.throw(_("Không tìm thấy khách này."))
	return who


def _later(comp: str, today, customer: str) -> float:
	"""Phần của số dư sổ cái một khách do chứng từ ghi ngày sau hôm nay."""
	p = {"company": comp, "customer": customer, "today": today}
	racc = cn._racc(p)
	return flt(frappe.db.sql(
		f"""SELECT SUM(gle.debit - gle.credit) FROM `tabGL Entry` gle STRAIGHT_JOIN `tabAccount` acc ON acc.name = gle.account
		    WHERE gle.is_cancelled = 0 AND gle.company = %(company)s AND gle.party_type = 'Customer' AND gle.party = %(customer)s
		      AND gle.posting_date > %(today)s AND {racc}""", p)[0][0])


def _statement(comp: str, today, customer: str):
	"""Hoá đơn còn nợ theo bảng kê của chuỗi; None: khách này tính theo sổ cái, cùng điều kiện với get_receivables."""
	md = cn._mt_debt()
	if not md or not frappe.db.exists("Customer", {"name": customer, "customer_group": cn.mt_group()}):
		return None
	try:
		rows = cn.mt_rows(md, comp, today, customer)
		cn._mt_block(md, comp, today, rows, *cn.buckets())  # danh sách cần cả bước này: hỏng thì trang cũng về sổ cái như danh sách
		return rows
	except Exception:
		frappe.log_error(frappe.get_traceback(), "bc.cn_ct MT theo bảng kê")
		return None


@frappe.whitelist()
def get_customer(customer, refresh=0):
	"""Công nợ của một khách: nợ gồm những hoá đơn nào, quá hạn bao lâu.

	{meta: {as_of, due_days, buckets[{key,label}], basis: gl | statement},
	 profile: {customer_id, customer, channel_label, chain, closed},
	 receivable, advance (khách trả trước), overdue, unknown, unallocated: tiền đã trả mà chưa gắn hoá đơn, gl_balance: số dư sổ cái,
	 gl_later: phần của gl_balance ghi ngày sau hôm nay, chỉ có khi tính theo bảng kê (bảng kê không lấy hoá đơn ghi sau hôm nay),
	 max_days, credit_limit | null, over_limit, buckets{...},
	 bills: [{name, posting_date, due_date | null, days: số ngày quá hạn (≤ 0 = còn hạn, null = chưa khai hạn), total, owed,
	   paid, returned: chỉ có khi tính theo bảng kê}]}
	receivable = Σ bills.owed; theo sổ cái thì cộng thêm unknown (phần nợ không có hoá đơn nào ứng với).
	"""
	_guard("cong-no")
	comp, today, who = cn.company(), getdate(nowdate()), _customer(customer)
	c = who["name"]
	if cint(refresh):
		_forget_list("cn.get_receivables", comp, today)
	limits, due_days = cn.buckets(), cint(cn.kt("invoice_due_days")) or 30
	found = cn._gl_balances(comp, exclude_mt=False, customer=c)
	balance = flt(found[0].bal) if found else 0.0
	statement = _statement(comp, today, c)
	if statement is None:
		invoices = cn._fifo_rows(comp, [c], due_days).get(c, []) if balance > 0.5 else []
		debt = cn.spread(invoices, balance, today, limits)
		receivable, advance = balance if balance > 0.5 else 0.0, -balance if balance < -0.5 else 0.0
		channel, chain = channel_of(who["customer_group"]), None
		bills = [{"name": r.name, "posting_date": iso(r.posting_date), "due_date": iso(r.due), "days": days,
			"total": _money(r.grand_total), "owed": _money(owed)} for r, (owed, days) in zip(invoices, debt["parts"])]
	else:
		debt = cn.mt_spread(statement, limits)
		receivable, advance = sum(flt(r["remaining"]) for r in statement), 0.0
		channel, chain = "mt", statement[0].get("chain") if statement else None
		bills = [{"name": r["name"], "posting_date": iso(r["posting_date"]), "due_date": r["due_date"], "days": r["days_overdue"],
			"total": _money(r["grand_total"]), "owed": _money(r["remaining"]), "paid": _money(flt(r["paid"]) - flt(r["clawed_back"])),
			"returned": _money(r["returned"])} for r in statement]
	return {
		"meta": {"as_of": iso(today), "due_days": due_days, "buckets": cn.bucket_labels(*limits), "basis": "gl" if statement is None else "statement"},
		"profile": {"customer_id": c, "customer": who["customer_name"] or c, "channel_label": CHANNEL_LABELS[channel], "chain": chain or None,
			"closed": bool(cint(who["disabled"]))},
		"receivable": _money(receivable), "advance": _money(advance), "overdue": _money(debt["overdue"]),
		"unknown": _money(debt["buckets"]["unknown"]), "unallocated": _money(cn._unallocated(comp, c)), "gl_balance": _money(balance),
		**({} if statement is None else {"gl_later": _money(_later(comp, today, c))}),
		"max_days": debt["max_days"], "credit_limit": cn.credit_limits(comp, c).get(c), "over_limit": bool(cn._over_limit(comp, c)),
		"buckets": cn._round(debt["buckets"]), "bills": bills,
	}


@frappe.whitelist()
def get_customer_ledger(customer, from_date=None, to_date=None, refresh=0):
	"""Sổ chi tiết công nợ của một khách trong kỳ (xem _ledger); debit: tăng nợ, credit: giảm nợ."""
	_guard("cong-no")
	return _ledger("Customer", _customer(customer)["name"], from_date, to_date)


# ─── Nhà cung cấp ────────────────────────────────────────────────────────────
def _supplier(supplier) -> dict:
	"""Nhà cung cấp mang mã này; bản ghi đã xoá mà sổ cái còn thì vẫn xem được, như trong danh sách."""
	code = cstr(supplier)
	who = frappe.db.get_value("Supplier", {"name": code}, ["name", "supplier_name", "disabled"], as_dict=True)
	if who:
		return who
	left = frappe.db.get_value("GL Entry", {"party_type": "Supplier", "party": code}, "party") if code else None
	if not left:
		frappe.throw(_("Không tìm thấy nhà cung cấp này."))
	return {"name": left, "supplier_name": left, "disabled": 0}


@frappe.whitelist()
def get_supplier(supplier, refresh=0):
	"""Công nợ của một nhà cung cấp: những chứng từ chưa tất toán.

	{meta: {as_of, buckets[{key,label}]}, profile: {supplier_id, supplier, closed}, outstanding (âm = mình trả trước), overdue, max_days, buckets{...},
	 docs: [{voucher, kind: invoice | advance (tiền mình trả trước) | refund (tiền họ trả lại) | entry, date, due_date | null, days: số ngày quá
	   hạn, không có hạn thì đếm từ ngày chứng từ, total: tổng hoá đơn (âm = trả hàng) | null, owed (âm = trả trước, hàng trả lại chưa trừ)}]};
	outstanding = Σ docs.owed. Mỗi dòng là một chứng từ của cn.open_vouchers.
	"""
	_guard("phai-tra")
	comp, today, who = cn.company(), getdate(nowdate()), _supplier(supplier)
	if cint(refresh):
		_forget_list("cn.get_payables", comp, today)
	limits = cn.buckets()
	rows = cn.open_vouchers(comp, today, who["name"])
	return {
		"meta": {"as_of": iso(today), "buckets": cn.bucket_labels(*limits)[:5]},
		"profile": {"supplier_id": who["name"], "supplier": who["supplier_name"] or who["name"], "closed": bool(cint(who["disabled"]))},
		**cn.supplier_debt(rows, limits),
		"docs": [{"voucher": r.ref, "kind": _open_kind(r), "date": iso(r.bill_date or r.first_date), "due_date": iso(r.due),
			"days": cint(r.age), "total": None if r.total is None else _money(r.total), "owed": _money(r.owed)} for r in rows],
	}


def _open_kind(r) -> str:
	if r.ref_type == "Payment Entry":
		return "advance" if r.owed < 0 else "refund"
	return "invoice" if r.ref_type == "Purchase Invoice" else "entry"


@frappe.whitelist()
def get_supplier_ledger(supplier, from_date=None, to_date=None, refresh=0):
	"""Sổ chi tiết công nợ của một nhà cung cấp trong kỳ (xem _ledger); credit: tăng nợ, debit: giảm nợ."""
	_guard("phai-tra")
	return _ledger("Supplier", _supplier(supplier)["name"], from_date, to_date)


# ─── Sổ chi tiết ─────────────────────────────────────────────────────────────
def _day(value):
	"""Ngày từ ô ngày của trình duyệt (YYYY-MM-DD); trống = không giới hạn."""
	if not value:
		return None
	try:
		if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", cstr(value)):  # getdate() đoán cả "1", "5/2026" thành một ngày nào đó
			raise ValueError
		return datetime.date.fromisoformat(value)
	except ValueError:
		frappe.throw(_("Ngày không hợp lệ."))


def _ledger(party_type: str, party: str, from_date, to_date) -> dict:
	"""Mỗi chứng từ một dòng, mới nhất trước. Trống from_date = từ đầu, trống to_date = đến hết.

	{from_date, to_date, opening: dư đầu kỳ, debit, credit, closing: dư cuối kỳ,
	 rows: [{date, kind: opening | invoice | return | payment | refund | entry, voucher, debit, credit, balance: số dư sau chứng từ đó}],
	 more: null | {count, balance}: chỉ liệt kê MAX_ROWS chứng từ mới nhất, còn count chứng từ cũ hơn, số dư trước dòng cũ nhất đang hiện}

	Số dư của khách = debit − credit, của nhà cung cấp = credit − debit. Hoá đơn ghi đủ hai bên (hoá đơn trả tiền ngay vừa tăng vừa giảm). Chứng từ
	khác chỉ lấy phần chênh: phiếu thu chi, bút toán chuyển tiền giữa các hoá đơn của chính người này ghi cả hai bên mà nợ không đổi, chênh
	bằng 0 thì bỏ qua — như "Show Net Values in Party Account" ở sổ cái ERPNext.
	"""
	comp, start, end = cn.company(), _day(from_date), _day(to_date)
	if start and end and start > end:
		frappe.throw(_("Từ ngày phải trước đến ngày."))
	customer = party_type == "Customer"
	invoice, sign = ("Sales Invoice", 1) if customer else ("Purchase Invoice", -1)
	p = {"company": comp, "party_type": party_type, "party": party, "start": start, "end": end}
	# STRAIGHT_JOIN: MariaDB 10.11 đọc bảng tài khoản trước thì câu này báo lỗi 1032 "Can't find record in 'tabGL Entry'".
	mine = f"""FROM `tabGL Entry` gle STRAIGHT_JOIN `tabAccount` acc ON acc.name = gle.account
		WHERE gle.is_cancelled = 0 AND gle.company = %(company)s AND gle.party_type = %(party_type)s AND gle.party = %(party)s
		  AND {cn._racc(p) if customer else "acc.account_type = 'Payable'"}"""
	opening = sign * flt(frappe.db.sql(f"SELECT SUM(gle.debit - gle.credit) {mine} AND gle.posting_date < %(start)s", p)[0][0]) if start else 0.0
	found = []
	for r in frappe.db.sql(
		f"""SELECT gle.voucher_type, gle.voucher_no, gle.posting_date, SUM(gle.debit) AS debit, SUM(gle.credit) AS credit,
				MAX(IFNULL(gle.is_opening, 'No')) AS opening
			{mine} {"AND gle.posting_date >= %(start)s" if start else ""} {"AND gle.posting_date <= %(end)s" if end else ""}
			GROUP BY gle.voucher_type, gle.voucher_no, gle.posting_date
			ORDER BY gle.posting_date DESC, MAX(gle.creation) DESC, gle.voucher_no DESC""", p, as_dict=True):
		debit, credit = flt(r.debit), flt(r.credit)
		if r.voucher_type != invoice:
			debit, credit = max(0.0, debit - credit), max(0.0, credit - debit)
		if round(debit, 2) or round(credit, 2):
			found.append({**r, "debit": debit, "credit": credit})
	debit, credit = sum(r["debit"] for r in found), sum(r["credit"] for r in found)
	closing = balance = opening + sign * (debit - credit)
	listed, rows = found[:MAX_ROWS], []
	bills = [r["voucher_no"] for r in listed if r["voucher_type"] == invoice]
	returns = set(frappe.get_all(invoice, pluck="name", filters={"is_return": 1, "name": ["in", bills]})) if bills else set()
	for r in listed:
		change = sign * (r["debit"] - r["credit"])
		rows.append({"date": iso(r["posting_date"]), "kind": _kind(r, invoice, returns, change), "voucher": r["voucher_no"],
			"debit": _money(r["debit"]), "credit": _money(r["credit"]), "balance": _money(balance)})
		balance -= change
	return {"from_date": iso(start), "to_date": iso(end), "opening": _money(opening), "debit": _money(debit), "credit": _money(credit),
		"closing": _money(closing), "rows": rows,
		"more": {"count": len(found) - len(rows), "balance": _money(balance)} if len(found) > len(rows) else None}


def _kind(r: dict, invoice: str, returns: set, change: float) -> str:
	if r["opening"] == "Yes":
		return "opening"
	if r["voucher_type"] == invoice:
		return "return" if r["voucher_no"] in returns else "invoice"
	if r["voucher_type"] == "Payment Entry":
		return "payment" if change < 0 else "refund"
	return "entry"

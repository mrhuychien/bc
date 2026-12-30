# -*- coding: utf-8 -*-
"""bc.api.cn — Công nợ cho Ban lãnh đạo: mọi khách, cả siêu thị, nợ theo số dư SỔ CÁI như app ketoan.

Phải thu (get_receivables):
- Nợ của một khách = số dư GL trên TK phải thu (Ketoan Portal Settings.receivable_account, trống thì mọi TK
  loại Receivable) — y như ketoan.api.receivables. Quá hạn phân bổ FIFO như danh sách công nợ của Kế toán
  (_allocate_open): số dư còn lại thuộc các hoá đơn MỚI nhất, hoá đơn cũ coi như đã trả; hạn = due_date,
  trống thì ngày HĐ + invoice_due_days. Phần dư không gắn được hoá đơn (vd nợ đầu kỳ ghi bằng bút toán) →
  cột "Chưa rõ hạn".
- Siêu thị (Customer.customer_group = Ketoan Portal Settings.mt_customer_group): bút toán tiền chuỗi trả chỉ
  có một dòng tổng nên sổ cái không cho biết trả hoá đơn nào, bảng kê thanh toán của chuỗi thì cho biết. Vì
  vậy số dư chỉ rải lên các hoá đơn chuỗi CÒN NỢ theo bảng kê (mt_statement, allocate); hạn như mục Kênh MT của
  Kế toán: ngày HĐ + số ngày khai cho khách, chưa khai thì hạn trên HĐ, không có cả hai → "Chưa rõ hạn".
  Phần sổ cái cao hơn bảng kê → "Chưa rõ hạn", không phải quá hạn: có thể chuỗi đã trả mà bút toán chưa
  duyệt. Site chưa có bảng kê, hay đọc hỏng (meta.mt.error) → rải như khách khác.
- Kênh: theo nhóm khách HIỆN TẠI (công nợ không có snapshot trên hoá đơn) qua channel_of() của bc.
- DSO: công thức ketoan.get_dso — nợ GL toàn công ty / doanh thu gồm VAT (base_grand_total) cửa sổ
  dso_window_days ngày × số ngày.
Phải trả + quỹ (get_payables): GL TK loại Payable (credit − debit), tuổi nợ theo chứng từ như báo cáo Accounts Payable
của ERPNext (open_vouchers; Kế toán còn gộp theo sổ cái nên khác khi tiền chi trước rồi mới đối trừ vào hoá đơn);
số dư TK Cash/Bank như ketoan.api.cash.get_balances.
Hai method trên nhận detail=1: thêm danh sách TỪNG khách / từng nhà cung cấp; không có detail thì không có danh sách
(Trợ lý AI đọc bản đó). Trang của một người và sổ chi tiết: bc.api.cn_ct.

Mọi số tiền ở đây GỒM VAT (khác doanh số trước VAT ở nhóm Kinh doanh). Công ty do server chọn
(Ketoan Portal Settings.default_company → Global Defaults), KHÔNG nhận từ client — bc không lặp lại
User Permission Company của ketoan. Không dùng frappe.defaults.get_user_default (phụ thuộc phiên,
còn cache dùng chung mọi người xem).
"""

from __future__ import annotations

import re
import unicodedata

import frappe
from frappe.utils import cint, flt, getdate, nowdate

from bc.api._common import CHANNEL_LABELS, _guard, channel_of, forget_cached, iso, pct, run_cached

KT = "Ketoan Portal Settings"
CHUNK = 300  # số khách mỗi lượt quét hoá đơn FIFO
BUCKET_KEYS = ("current", "b1", "b2", "b3", "over", "unknown")
# Số tiền một hoá đơn như ERPNext ghi sổ cái: tổng đã làm tròn, không làm tròn thì tổng hoá đơn. {0}: alias của bảng hoá đơn.
BOOKED = "IF({0}.base_rounding_adjustment != 0 AND {0}.base_rounded_total != 0, {0}.base_rounded_total, {0}.base_grand_total)"
# Phần còn nợ của một hoá đơn mua, bằng đồng: outstanding_amount ghi theo loại tiền của tài khoản phải trả.
UNPAID = "outstanding_amount * IF(party_account_currency = currency, COALESCE(NULLIF(conversion_rate, 0), 1), 1)"
MT_BASIS = ("Khách MT cũng nợ theo số dư sổ cái như mọi khách. Riêng hoá đơn nào còn nợ thì lấy theo bảng kê thanh toán của chuỗi, hạn trả "
	"theo số ngày Kế toán khai cho khách, chưa khai thì theo hạn trên hoá đơn; "
	"above là phần sổ cái ghi cao hơn bảng kê, đã nằm trong unknown (chưa rõ hạn), không phải nợ quá hạn.")
NO_CHAIN = "Chưa gán chuỗi"
ODD = 1000  # dưới ngần này đồng là số lẻ: sổ cái ghi tổng hoá đơn đã làm tròn, bảng kê và tiền khách chuyển thì không


# ─── Cấu hình ketoan (đọc mềm) ───────────────────────────────────────────────
def kt(field: str, default=None):
	"""Giá trị Ketoan Portal Settings như ketoan (`x or default`); site không có ketoan → default."""
	if not frappe.db.exists("DocType", KT):
		return default
	try:
		v = frappe.db.get_single_value(KT, field)
	except Exception:  # field chưa có trên site (ketoan cũ) → frappe.throw đã ghi message_log
		frappe.clear_last_message()
		return default
	return v or default


def company() -> str:
	c = kt("default_company")
	if not c:
		try:
			c = frappe.db.get_single_value("Global Defaults", "default_company")
		except Exception:
			frappe.clear_last_message()
			c = None
	if not c:
		frappe.throw("Chưa xác định được công ty: khai Default Company trong Ketoan Portal Settings hoặc Global Defaults")
	return c


def buckets() -> tuple[int, int, int]:
	return cint(kt("aging_bucket_1")) or 30, cint(kt("aging_bucket_2")) or 60, cint(kt("aging_bucket_3")) or 90


def bucket_labels(b1, b2, b3) -> list[dict]:
	return [{"key": "current", "label": "Trong hạn"}, {"key": "b1", "label": f"1–{b1} ngày"},
		{"key": "b2", "label": f"{b1 + 1}–{b2} ngày"}, {"key": "b3", "label": f"{b2 + 1}–{b3} ngày"},
		{"key": "over", "label": f">{b3} ngày"}, {"key": "unknown", "label": "Chưa rõ hạn"}]


def bucket_of(days, b1, b2, b3) -> str:
	if days is None:
		return "unknown"
	if days <= 0:
		return "current"
	if days <= b1:
		return "b1"
	if days <= b2:
		return "b2"
	return "b3" if days <= b3 else "over"


def _racc(p: dict) -> str:
	"""Như ketoan.receivables._racc_clause — alias gle/acc."""
	acc = kt("receivable_account")
	if acc:
		p["racc"] = acc
		return "gle.account = %(racc)s"
	return "acc.account_type = 'Receivable'"


def mt_group() -> str:
	return kt("mt_customer_group") or "MT"


def _mt_debt():
	"""Module ketoan.api.mt_debt nếu dùng được trên site này, không thì None (đọc mềm)."""
	if "ketoan" not in frappe.get_installed_apps():
		return None
	try:
		from ketoan.api import mt_debt
	except ImportError:
		return None
	if not all(frappe.db.table_exists(t) for t in ("MT Payment Advice", "MT Payment Advice Line")):
		return None
	if not frappe.db.has_column("Customer", "custom_mt_chain"):
		return None
	if not all(hasattr(mt_debt, f) for f in ("_fetch", "_enrich", "_rollup", "_orphan_returns", "_customer_chain_map", "einv_available")):
		return None  # API riêng của ketoan đổi — báo "chưa có" thay vì số sai
	return mt_debt


def _empty_buckets() -> dict:
	return {k: 0.0 for k in BUCKET_KEYS}


def _round(d: dict) -> dict:
	return {k: round(flt(v), 2) + 0.0 for k, v in d.items()}  # + 0.0: không trả về -0.0


# ─── Số dư nằm ở hoá đơn nào ──────────────────────────────────────────────────
# Một hoá đơn: name, posting_date, due (None = chưa rõ hạn), days = số ngày quá hạn (None như trên), total, open = nhiều nhất còn nợ ngần này.
def _fifo_rows(comp: str, customers: list, due_days: int, today) -> dict:
	"""{customer: [hoá đơn mới → cũ]} — cùng SQL ketoan (_fifo_invoice_rows), chia lượt thay cho LIMIT 20000 toàn cục
	(ketoan cắt theo tên khách: khách cuối bảng chữ cái mất hoá đơn → phần dư thành "quá hạn")."""
	out: dict = {}
	due = "COALESCE(si.due_date, DATE_ADD(si.posting_date, INTERVAL %(due_days)s DAY))"
	for i in range(0, len(customers), CHUNK):
		for r in frappe.db.sql(
			f"""
			SELECT si.customer, si.name, si.posting_date, {BOOKED.format("si")} AS total, {BOOKED.format("si")} AS open, {due} AS due,
				DATEDIFF(%(today)s, {due}) AS days
			FROM `tabSales Invoice` si
			WHERE si.docstatus = 1 AND si.company = %(company)s
			  AND si.customer IN %(customers)s
			  AND IFNULL(si.is_return, 0) = 0
			  AND si.base_grand_total > 0
			ORDER BY si.customer ASC, {due} DESC, si.posting_date DESC, si.creation DESC, si.name DESC
			""",
			{"company": comp, "customers": tuple(customers[i:i + CHUNK]), "due_days": due_days, "today": today},
			as_dict=True,
		):
			out.setdefault(r.customer, []).append(r)
	return out


def mt_statement(comp: str, today, customer: str | None = None) -> tuple:
	"""Bảng kê thanh toán của các chuỗi, đọc bằng code ketoan (không guard, không phụ thuộc phiên): (dict | None, lỗi | None).
	Site chưa có bảng kê → (None, None), đọc hỏng → (None, "error").

	{open: {khách: [hoá đơn chuỗi còn nợ, mới → cũ; thêm paid, returned, review = tiền chuỗi báo đã trả mà Kế toán chưa xác nhận]}, cả hoá
	   đơn ghi ngày sau hôm nay vì sổ cái cũng có,
	 total, overdue, chains {chuỗi: {statement, statement_overdue, einv_pending}}, pending_review: tổng hợp của ketoan trên các hoá đơn đến
	   hôm nay — đúng số ở mục Kênh MT của app Kế toán,
	 orphan_return_count, orphan_return_amount, einv_known,
	 chain: {khách: chuỗi}}. customer: chỉ của một khách, không có hàng trả chưa gắn hoá đơn gốc và einv_known."""
	md = _mt_debt()
	if not md:
		return None, None
	try:
		rows = md._enrich(md._fetch(comp, "9999-12-31", **({"customer": customer} if customer else {})), today)
		roll = md._rollup([r for r in rows if getdate(r["posting_date"]) <= today])
		st = {"total": flt(roll["total"]), "overdue": flt(roll["overdue"]), "pending_review": flt(roll["pending_review"]),
			"chains": {c["chain"] or NO_CHAIN: {"statement": flt(c["amount"]), "statement_overdue": flt(c["overdue"]), "einv_pending": flt(c["einv_pending"])}
				for c in roll["chains"]}}
		if not customer:
			loose = md._orphan_returns(comp, today)
			st.update(orphan_return_count=cint(loose["orphan_return_count"]), orphan_return_amount=flt(loose["orphan_return_amount"]),
				einv_known=bool(md.einv_available()))
		chain = md._customer_chain_map()[0]
		open_: dict = {}
		for r in reversed(rows):
			open_.setdefault(r["customer"], []).append(frappe._dict(name=r["name"], posting_date=r["posting_date"], due=r["due_date"],
				days=r["days_overdue"], total=r["grand_total"], open=r["remaining"], review=r["paid_review"],
				paid=flt(r["paid"]) - flt(r["clawed_back"]), returned=flt(r["returned"])))
		return {**st, "open": open_, "chain": chain}, None
	except Exception:
		# Fail closed: báo lỗi và rải như khách khác, không dùng nửa bảng kê.
		frappe.log_error(frappe.get_traceback(), "bc.cn MT theo bảng kê")
		return None, "error"


def allocate(rows: list, balance: float, statement: bool = False) -> tuple[list, float]:
	"""Phân số dư vào hoá đơn mới nhất trước (ketoan _allocate_open). Trả ([(hoá đơn, còn nợ)], phần dư).

	statement: rows là hoá đơn chuỗi còn nợ theo bảng kê (mt_statement). Sổ cái thấp hơn bảng kê thì bớt trước ở hoá đơn chuỗi đã báo trả mà Kế
	toán chưa xác nhận, rồi mới tới hoá đơn cũ nhất. Phần dư dưới ODD là số lẻ: dồn vào hoá đơn cũ nhất."""
	rest, out, owed = flt(balance), [], [flt(r.open) for r in rows]
	if statement:
		short = sum(owed) - rest
		for i in reversed(range(len(rows))):
			cut = max(0.0, min(short, owed[i], flt(rows[i].review)))
			owed[i] -= cut
			short -= cut
	for r, most in zip(rows, owed):
		if rest <= 0.5:
			break
		if most > 0.005:
			out.append((r, min(rest, most)))
			rest -= out[-1][1]
	if statement and out and 0 < rest < ODD:
		out[-1] = (out[-1][0], out[-1][1] + rest)
		rest = 0.0
	return out, (rest if rest > 0.5 else 0.0)


def spread(rows: list, balance: float, limits, statement: bool = False) -> dict:
	"""Số dư của một khách chia vào hoá đơn (allocate) rồi vào các ô tuổi nợ. limits = buckets().
	max_days: quá hạn xa nhất; hoá đơn chỉ còn số lẻ (ODD) thì không kể, trừ khi mọi hoá đơn quá hạn đều vậy."""
	parts, rest = allocate(rows, balance, statement)
	bk = _empty_buckets()
	for r, amt in parts:
		bk[bucket_of(r.days, *limits)] += amt
	bk["unknown"] += rest
	late = [(r.days, amt) for r, amt in parts if (r.days or 0) > 0]
	return {"parts": parts, "rest": rest, "buckets": bk, "overdue": _overdue(bk),
		"max_days": max([days for days, amt in late if amt >= ODD] or [days for days, _ in late], default=0)}


def _overdue(bk: dict) -> float:
	return sum(v for k, v in bk.items() if k not in ("current", "unknown"))


# ─── Phải thu ────────────────────────────────────────────────────────────────
def debt_channel(group: str | None, mt) -> str:
	"""Kênh của một khách ở các màn công nợ. mt: khách thuộc nhóm Kế toán coi là siêu thị (mt_group) → luôn là kênh MT."""
	return "mt" if mt else channel_of(group)


def _gl_balances(comp: str, today, customer: str | None = None) -> list:
	"""Số dư của từng khách trên sổ cái: bal mọi ngày, later phần ghi ngày sau hôm nay; mt: thuộc nhóm siêu thị, so bằng SQL như Kế toán.
	Cả hai số bằng 0 thì bỏ. customer: chỉ của một khách."""
	p = {"company": comp, "today": today, "customer": customer, "mt_group": mt_group()}
	racc = _racc(p)
	join, who = ("STRAIGHT_JOIN", "AND gle.party = %(customer)s") if customer else ("JOIN", "")  # một khách: đọc sổ của khách đó trước
	return frappe.db.sql(
		f"""
		SELECT MAX(c.name) AS customer, MAX(COALESCE(c.customer_name, gle.party)) AS customer_name,
			MAX(c.customer_group) AS customer_group, MAX(c.customer_group = %(mt_group)s) AS mt, SUM(gle.debit - gle.credit) AS bal,
			SUM(IF(gle.posting_date > %(today)s, gle.debit - gle.credit, 0)) AS later
		FROM `tabGL Entry` gle
		{join} `tabAccount` acc ON acc.name = gle.account
		{join} `tabCustomer` c ON c.name = gle.party
		WHERE gle.is_cancelled = 0 AND gle.company = %(company)s
		  AND gle.party_type = 'Customer' AND {racc} {who}
		GROUP BY gle.party
		HAVING ROUND(SUM(gle.debit - gle.credit), 2) != 0 OR ROUND(later, 2) != 0
		""",
		p,
		as_dict=True,
	)


def _ledger(comp: str, today) -> dict:
	"""Vì sao Phải thu khác sổ cái: phải thu − khách trả trước − later + no_customer = balance.
	Nợ ở ô DSO = balance + later − no_customer (khách đã xoá hồ sơ thì ô DSO vẫn tính).

	{balance: số dư các tài khoản phải thu ĐẾN HÔM NAY, later: chứng từ ghi ngày sau hôm nay đang nằm trong phải thu / trả trước,
	 no_customer: phần không gắn khách nào,
	 accounts: [{account, balance, counted}] counted = False: tài khoản phải thu khác, còn số dư mà ở đây không tính vì Kế toán khai một tài khoản}
	"""
	rows = frappe.db.sql(
		"""
		SELECT gle.account, %(chosen)s = '' OR gle.account = %(chosen)s AS counted, gle.posting_date > %(today)s AS later,
			SUM(gle.debit - gle.credit) AS bal, c.name IS NULL AS stray
		FROM `tabAccount` acc
		JOIN `tabGL Entry` gle ON gle.account = acc.name
		LEFT JOIN `tabCustomer` c ON c.name = gle.party AND gle.party_type = 'Customer'
		WHERE gle.is_cancelled = 0 AND gle.company = %(company)s AND (acc.account_type = 'Receivable' OR acc.name = %(chosen)s)
		GROUP BY gle.account, counted, later, stray
		""",
		{"company": comp, "today": today, "chosen": kt("receivable_account") or ""}, as_dict=True)
	accounts: dict = {}
	for r in rows:
		if not r.later:
			key = (r.account, bool(r.counted))
			accounts[key] = accounts.get(key, 0.0) + flt(r.bal)

	def total(later: int, *stray) -> float:
		return round(sum(flt(r.bal) for r in rows if r.counted and cint(r.later) == later and cint(r.stray) in stray), 2) + 0.0

	return {
		"balance": total(0, 0, 1),
		"later": total(1, 0),
		"no_customer": total(0, 1),
		"accounts": [{"account": a, "balance": round(b, 2) + 0.0, "counted": counted}
			for (a, counted), b in sorted(accounts.items(), key=lambda x: (-abs(x[1]), x[0]))],
	}


def _dso(comp: str, today) -> dict:
	"""ketoan.receivables.get_dso: nợ GL toàn công ty (gồm MT) / doanh thu gồm VAT trong cửa sổ."""
	window = cint(kt("dso_window_days")) or 365
	p = {"company": comp, "today": today, "window": window}
	racc = _racc(p)
	debt = flt(frappe.db.sql(
		f"""SELECT SUM(gle.debit - gle.credit) FROM `tabGL Entry` gle JOIN `tabAccount` acc ON acc.name = gle.account
		    WHERE gle.is_cancelled = 0 AND gle.company = %(company)s AND gle.party_type = 'Customer' AND {racc}""",
		p)[0][0])
	rev = flt(frappe.db.sql(
		"""SELECT SUM(base_grand_total) FROM `tabSales Invoice`
		   WHERE docstatus = 1 AND company = %(company)s AND IFNULL(is_opening, 'No') != 'Yes'
		     AND IFNULL(is_return, 0) = 0 AND posting_date >= DATE_SUB(%(today)s, INTERVAL %(window)s DAY)""",
		p)[0][0])
	return {"debt": debt, "revenue": rev, "window_days": window, "dso": round(debt / rev * window, 1) if rev else None}


def _unallocated(comp: str, customer: str | None = None) -> float:
	"""Tiền khách trả chưa gắn vào chứng từ nào, đã trừ tiền mình trả lại khách mà cũng chưa gắn (phiếu chi). Âm: trả lại nhiều hơn thu.

	ERPNext ghi unallocated_amount dương ở cả phiếu thu lẫn phiếu chi. Đối trừ phiếu thu với phiếu chi trả lại thì chỉ phiếu thu hạ số chưa gắn,
	phiếu chi giữ nguyên; phần đã đối trừ nằm ở dòng của phiếu thu, hay của bút toán, trỏ tới phiếu chi. Không kể phần đó thì thu 10, trả lại 10,
	đối trừ xong lại ra âm 10. Cùng cách tính với Kế toán (ketoan.api.receivables.unallocated_total) để hai app ra một số.
	"""
	who = "AND pe.party = %(customer)s" if customer else ""
	return flt(frappe.db.sql(
		f"""
		SELECT SUM(IF(pe.payment_type = 'Pay', -1, 1) * (pe.unallocated_amount - IFNULL((
				SELECT SUM(r.allocated_amount) FROM `tabPayment Entry Reference` r
				WHERE r.reference_doctype = 'Payment Entry' AND r.reference_name = pe.name AND r.docstatus = 1), 0))
			+ IFNULL((
				SELECT SUM(a.credit_in_account_currency - a.debit_in_account_currency) FROM `tabJournal Entry Account` a
				WHERE a.reference_type = 'Payment Entry' AND a.reference_name = pe.name AND a.party_type = pe.party_type AND a.docstatus = 1), 0))
		FROM `tabPayment Entry` pe
		WHERE pe.docstatus = 1 AND pe.party_type = 'Customer' AND pe.company = %(company)s AND pe.unallocated_amount > 0 {who}
		""", {"company": comp, "customer": customer})[0][0])


def limit_alert() -> bool:
	"""Kế toán có bật cảnh báo vượt hạn mức không (enable_credit_limit_alert)."""
	if frappe.db.exists("DocType", KT):
		try:
			return bool(cint(frappe.db.get_single_value(KT, "enable_credit_limit_alert")))
		except Exception:
			frappe.clear_last_message()
	return True


def _over_limit(comp: str, customer: str | None = None) -> list:
	"""Mã các khách nợ vượt hạn mức tín dụng (ketoan alert A1; tắt khi enable_credit_limit_alert = 0)."""
	if not limit_alert():
		return []
	p = {"company": comp, "customer": customer}
	racc = _racc(p)
	join, who = ("STRAIGHT_JOIN", "AND gle.party = %(customer)s") if customer else ("JOIN", "")
	return [r[0] for r in frappe.db.sql(
		f"""
		SELECT MAX(ccl.parent)
		FROM `tabGL Entry` gle
		{join} `tabAccount` acc ON acc.name = gle.account
		{join} `tabCustomer Credit Limit` ccl ON ccl.parent = gle.party AND ccl.parenttype = 'Customer'
			AND ccl.company = %(company)s
		WHERE gle.is_cancelled = 0 AND gle.company = %(company)s AND gle.party_type = 'Customer' AND {racc}
		  AND ccl.credit_limit > 0 {who}
		GROUP BY gle.party, ccl.credit_limit
		HAVING SUM(gle.debit - gle.credit) > ccl.credit_limit
		""", p)]


def credit_limits(comp: str, customer: str | None = None) -> dict:
	"""{khách: hạn mức tín dụng đặt cho công ty này}, chỉ khách có đặt."""
	who = "AND parent = %(customer)s" if customer else ""
	return {r[0]: flt(r[1]) for r in frappe.db.sql(
		f"""SELECT parent, MAX(credit_limit) FROM `tabCustomer Credit Limit`
		    WHERE parenttype = 'Customer' AND company = %(company)s AND credit_limit > 0 {who} GROUP BY parent""",
		{"company": comp, "customer": customer})}


def _add(rows: dict, key: str, **parts) -> None:
	row = rows.setdefault(key, {})
	for k, v in parts.items():
		row[k] = row.get(k, 0.0) + v


def _chain_block(chains: dict, st: dict, detail) -> dict:
	"""Siêu thị theo chuỗi, xem get_receivables. chains: {chuỗi: các số đã cộng}, st: mt_statement()."""
	keys = ["receivable", "overdue", "unknown", "above"]
	if detail:
		keys += ["advance", "balance", "statement", "statement_overdue"] + (["einv_pending"] if st["einv_known"] else [])
	rows = [{"chain": name, **_round({k: c.get(k) for k in keys})} for name, c in chains.items()]
	rows = sorted((r for r in rows if any(r[k] for k in keys)), key=lambda r: (-r["overdue"], -r["receivable"], r["chain"]))
	return {"rows": rows, **({"pending_review": round(st["pending_review"], 2), "orphan_return_count": st["orphan_return_count"],
		"orphan_return_amount": round(st["orphan_return_amount"], 2), "einv_known": st["einv_known"]} if detail else {})}


def _customer_row(customer: str, channel: str, chain: str | None, receivable: float, debt: dict) -> dict:
	"""Một dòng của danh sách từng khách. debt: spread(). basis: trang mở từ trước lần cập nhật còn lọc theo khoá này."""
	return {"customer_id": customer, "channel": channel, "chain": chain, "receivable": round(receivable, 2), "overdue": round(debt["overdue"], 2),
		"max_days": debt["max_days"], "buckets": _round(debt["buckets"]), "basis": "gl"}


def _name_people(comp: str, customers: list, advances: list, over: list) -> None:
	"""Ghi thêm tên hiện tại, đã ngừng, hạn mức vào các dòng; xếp nợ nhiều, trả trước nhiều lên đầu."""
	ids = [r["customer_id"] for r in (*customers, *advances)]
	info = {c.name: c for c in frappe.get_all("Customer", filters={"name": ["in", ids]}, fields=["name", "customer_name", "disabled"])} if ids else {}
	limits, over = credit_limits(comp), set(over)
	for r in (*customers, *advances):
		c = info.get(r["customer_id"]) or {}
		r["customer"], r["closed"] = c.get("customer_name") or r["customer_id"], bool(cint(c.get("disabled")))
	for r in customers:
		r["credit_limit"], r["over_limit"] = limits.get(r["customer_id"]), r["customer_id"] in over
	customers.sort(key=lambda r: (-r["receivable"], r["customer_id"]))
	advances.sort(key=lambda r: (-r["amount"], r["customer_id"]))


def list_key(comp: str, today, detail=0) -> dict:
	"""Tham số khoá cache của hai danh sách. v tăng khi cách tính đổi: vừa cập nhật xong không ai còn nhận bản tính theo cách cũ."""
	return {"c": comp, "d": iso(today), "v": 3, **({"detail": 1} if detail else {})}


def forget_list(method: str, comp: str, today) -> None:
	"""Bấm Làm mới: bỏ cả hai bản nhớ tạm của danh sách. Màn hình đọc bản detail=1, ô hỏi của Trợ lý AI đọc bản kia; trang của một người
	thì quay về danh sách cũng thấy số mới."""
	for detail in (0, 1):
		forget_cached(method, list_key(comp, today, detail))


def _top_overdue(people: list) -> list:
	"""30 khách quá hạn nhiều nhất (prompt.MAX_LIST), rồi mọi khách khác có hoá đơn quá hạn hơn 90 ngày: quy tắc cn.qua_han_lon của Trợ lý AI
	đếm khách nợ lâu ở danh sách này, mà các siêu thị nợ lớn có thể chiếm hết 30 chỗ đầu."""
	owing = sorted((x for x in people if x["overdue"] > 0.5), key=lambda x: (-x["overdue"], -x["receivable"]))
	return owing[:30] + [x for x in owing[30:] if x["max_days"] > 90]


@frappe.whitelist()
def get_receivables(refresh=0, detail=0):
	"""Phải thu khách hàng: KPI, tuổi nợ theo kênh, top khách quá hạn, siêu thị theo chuỗi. Mọi số nợ là số dư sổ cái.

	{meta: {company, as_of, buckets[{key,label}], due_days, mt: {error: đọc bảng kê của chuỗi bị lỗi, group, basis}},
	 kpis: {receivable, advances, net, overdue, overdue_pct, unknown, overdue_customers, dso{...},
	        unallocated: tiền khách trả chưa gắn hoá đơn, đã trừ tiền trả lại khách; âm = trả lại nhiều hơn (_unallocated), over_limit},
	 channels: [{key, label, receivable, overdue, customers, overdue_customers, buckets{...}}],
	 top_overdue: [{customer, channel, receivable, overdue, unknown, max_days}] (xem _top_overdue),
	 chains: {rows: [{chain, receivable, overdue, unknown, above: phần của unknown không ở hoá đơn nào, tức sổ cái cao hơn bảng kê}]}, cộng = kênh MT;
	   null: site chưa có bảng kê, hoặc meta.mt.error}
	detail=1 thêm:
	 customers: [{customer_id, customer, channel (khoá), chain, closed, receivable, overdue, max_days, buckets{...}, credit_limit | null,
	              over_limit, basis}] mọi khách đang nợ, nợ nhiều trước; cộng theo kênh = channels,
	 advances: [{customer_id, customer, channel, chain, closed, amount}] khách trả trước; cộng = kpis.advances (bỏ các khoản dưới 0,5đ),
	 chains.rows[]: advance: khách trong chuỗi đang trả trước, balance: số dư sổ cái ĐẾN HÔM NAY (receivable − advance − phần ghi ngày sau),
	   statement, statement_overdue: còn nợ, quá hạn theo bảng kê đến hôm nay, einv_pending: phần của statement trên hoá đơn chưa có số hoá
	   đơn điện tử, chỉ khi einv_known,
	 chains: pending_review: tiền chuỗi báo đã trả mà Kế toán chưa xác nhận, orphan_return_count, orphan_return_amount: hàng trả chưa gắn hoá
	   đơn gốc — cả hai bảng kê chưa trừ, einv_known,
	 ledger: {balance, later, no_customer, accounts[...]} để nói vì sao Phải thu khác sổ cái (_ledger).
	"""
	_guard("cong-no")
	comp = company()
	today = getdate(nowdate())
	detail = cint(detail)

	def build():
		limits, due_days = buckets(), cint(kt("invoice_due_days")) or 30
		st, mt_error = mt_statement(comp, today)
		balances = _gl_balances(comp, today)
		by_statement = {r.customer for r in balances if st and r.mt}
		fifo = _fifo_rows(comp, [r.customer for r in balances if flt(r.bal) > 0.5 and r.customer not in by_statement], due_days, today)

		ch = {k: {"key": k, "label": CHANNEL_LABELS[k], "receivable": 0.0, "overdue": 0.0, "customers": 0,
			"overdue_customers": 0, "buckets": _empty_buckets()} for k in CHANNEL_LABELS}
		chains: dict = {}
		advances = 0.0
		people, customers, prepaid = [], [], []
		for r in balances:
			bal, key, stated = flt(r.bal), debt_channel(r.customer_group, r.mt), r.customer in by_statement
			in_chain = bool(st) and key == "mt"
			chain = st["chain"].get(r.customer) if in_chain else None
			if in_chain:
				_add(chains, chain or NO_CHAIN, balance=bal - flt(r.later), advance=max(-bal, 0.0))
			if bal <= 0.5:
				advances += max(-bal, 0.0)
				if bal < -0.5:
					prepaid.append({"customer_id": r.customer, "channel": key, "chain": chain, "amount": round(-bal, 2)})
				continue
			debt = spread((st["open"] if stated else fifo).get(r.customer, []), bal, limits, stated)
			bk, overdue = debt["buckets"], debt["overdue"]
			if in_chain:
				_add(chains, chain or NO_CHAIN, receivable=bal, overdue=overdue, unknown=bk["unknown"], above=debt["rest"])
			customers.append(_customer_row(r.customer, key, chain, bal, debt))
			c = ch[key]
			c["receivable"] += bal
			c["overdue"] += overdue
			c["customers"] += 1
			c["overdue_customers"] += 1 if overdue > 0.5 else 0
			for k, v in bk.items():
				c["buckets"][k] += v
			people.append({"customer": r.customer_name, "channel": CHANNEL_LABELS[key], "receivable": round(bal, 2),
				"overdue": round(overdue, 2), "unknown": round(bk["unknown"], 2), "max_days": debt["max_days"]})
		for name, c in (st["chains"] if st else {}).items():
			_add(chains, name, **c)

		channels = []
		for c in ch.values():
			if c["receivable"] <= 0.5 and c["key"] in ("showroom", "khac"):
				continue  # kênh phụ không nợ thì ẩn
			c["buckets"] = _round(c["buckets"])
			c["receivable"], c["overdue"] = round(c["receivable"], 2), round(c["overdue"], 2)
			channels.append(c)
		receivable = sum(c["receivable"] for c in channels)
		overdue = sum(c["overdue"] for c in channels)
		unknown = sum(c["buckets"]["unknown"] for c in channels)
		over = _over_limit(comp)
		out = {
			"meta": {"company": comp, "as_of": iso(today), "buckets": bucket_labels(*limits), "due_days": due_days,
				"mt": {"error": mt_error, "group": mt_group(), "basis": MT_BASIS if st else None}},
			"kpis": {
				"receivable": round(receivable, 2),
				"advances": round(advances, 2),
				"net": round(receivable - advances, 2),
				"overdue": round(overdue, 2),
				"overdue_pct": pct(overdue, receivable),
				"unknown": round(unknown, 2),
				"overdue_customers": sum(c["overdue_customers"] for c in channels),
				"dso": _dso(comp, today),
				"unallocated": round(_unallocated(comp), 2) + 0.0,
				"over_limit": len(over),
			},
			"channels": channels,
			"top_overdue": _top_overdue(people),
			"chains": _chain_block(chains, st, detail) if st else None,
		}
		if detail:
			_name_people(comp, customers, prepaid, over)
			out.update(customers=customers, advances=prepaid, ledger=_ledger(comp, today))
		return out

	if cint(refresh):
		forget_list("cn.get_receivables", comp, today)
	return run_cached("cn.get_receivables", list_key(comp, today, detail), build, refresh)


# ─── Phải trả + quỹ ──────────────────────────────────────────────────────────
# ≥ 6 chữ số, giữa hai chữ số có thể có đến 3 dấu cách / chấm / gạch đủ kiểu / ngoặc (số TK hay viết theo nhóm: "1903 5678 9012", "0011 - 0045 - 678"). Dấu phẩy,
# hai chấm, gạch chéo thì không: "TK 111, 112, 113".
# Không phải số tài khoản, để nguyên (giu): ngày tháng "05/2026", "01/05/26"; các năm liền nhau "2025 - 2026"; hai số ngắn "TK 112 - 2024", "641 - 642".
# Số tài khoản dừng ở trước ngày tháng, trước ngoặc có chữ "(12 tháng)", trước phần trăm "10%", trước năm hay số thứ tự trong ngoặc ở cuối, "(2024)", "(2)"; viết
# liền từ 8 chữ số thì dừng cả trước " - 2026", " - 2".
_GAP = r"[\s.·\-\u2010-\u2015\u2212_()]"
_LONG_DIGITS = re.compile(rf"""
	(?P<giu>(?<!\d)\d{{1,2}}/(?:\d{{1,2}}/)?(?:20[0-4]\d|\d\d?)(?!\d)
		|(?<!\d)(?<!\d[ .\-])(?:(?:20[0-4]\d\s?[-–]\s?)+20[0-4]\d|\d{{1,4}}\s[-–]\s(?:20[0-4]\d|\d{{1,3}})|\d{{1,3}}\s[-–]\s\d{{4}})
			(?!{_GAP}{{0,3}}\d))
	|\d{{8,}}(?={_GAP}{{2,3}}(?:20[0-4]\d|\d{{1,2}})(?!\d))
	|\d(?:(?:(?!{_GAP}{{0,3}}\([^)]*[^\W\d_])(?!{_GAP}{{1,3}}\d+\)?\s?%)
		{_GAP}{{1,3}}(?!\d{{1,2}}/\d|(?<=\()(?:20[0-4]\d|\d{{1,2}})\)(?!{_GAP}{{0,3}}\d)))?\d){{5,}}""", re.X)


def mask_account(name: str | None) -> str:
	"""Che số tài khoản ngân hàng trong tên TK, giữ 4 số cuối: 'TGNH VCB 0011 0045 67890' → 'TGNH VCB •••7890'. Ký tự không nhìn thấy, dính theo khi chép từ
	trang ngân hàng, thì bỏ trước."""
	ten = "".join(c for c in name or "" if unicodedata.category(c) != "Cf")
	return _LONG_DIGITS.sub(lambda m: m.group(0) if m["giu"] else "•••" + re.sub(r"\D", "", m.group(0))[-4:], " ".join(ten.split()))


def cash_types() -> tuple:
	f = kt("cash_bank_account_filter") or "Cash and Bank"
	return {"Cash": ("Cash",), "Bank": ("Bank",)}.get(f, ("Cash", "Bank"))


def open_vouchers(comp: str, today, supplier: str | None = None) -> list:
	"""Chứng từ phải trả chưa tất toán của từng nhà cung cấp; cộng lại đúng bằng số dư sổ cái của người đó.

	[{supplier, ref, ref_type, owed (âm = mình trả trước, hàng trả lại chưa trừ), first_date, bill_date, due, total, age}]. ref: hoá đơn mua được
	trả, không có thì chính chứng từ đó (trả trước theo đơn mua hàng: phiếu chi, không phải đơn). bill_date, due, total: chỉ hoá đơn mua có.
	age: số ngày quá hạn, chứng từ không có hạn thì đếm từ ngày chứng từ.

	Đọc Payment Ledger Entry như báo cáo Accounts Payable của ERPNext: tiền chi trước rồi mới đối trừ vào hoá đơn thì ERPNext chỉ ghi lại bảng
	này, dòng sổ cái giữ nguyên. Nhà cung cấp nào bảng này cộng lại khác số dư sổ cái thì lấy cách gộp theo sổ cái.
	"""
	p = {"company": comp, "today": today, "supplier": supplier}
	mine = "t.company = %(company)s AND t.party_type = 'Supplier'" + (" AND t.party = %(supplier)s" if supplier else "")
	ledger = f"""FROM `tabGL Entry` t STRAIGHT_JOIN `tabAccount` acc ON acc.name = t.account
		WHERE t.is_cancelled = 0 AND acc.account_type = 'Payable' AND {mine}"""
	payments = f"FROM `tabPayment Ledger Entry` t WHERE t.delinked = 0 AND t.account_type = 'Payable' AND {mine}"

	def grouped(source, amount, against):
		own = f"(IFNULL({against}, '') = '' OR t.against_voucher_type = 'Purchase Order')"
		ref = f"IF({own}, t.voucher_no, {against})"
		return frappe.db.sql(
			f"""
			SELECT y.*, pi.posting_date AS bill_date, pi.due_date AS due, {BOOKED.format("pi")} AS total,
				DATEDIFF(%(today)s, COALESCE(pi.due_date, pi.posting_date, y.first_date)) AS age
			FROM (
				SELECT t.party AS supplier, {ref} AS ref, SUM({amount}) AS owed, MIN(t.posting_date) AS first_date,
					MAX(IF({own}, t.voucher_type, COALESCE(NULLIF(t.against_voucher_type, ''), t.voucher_type))) AS ref_type
				{source}
				GROUP BY supplier, ref
				HAVING ROUND(SUM({amount}), 2) != 0
			) y
			LEFT JOIN `tabPurchase Invoice` pi ON pi.name = y.ref
			ORDER BY y.supplier, age DESC, y.ref
			""", p, as_dict=True)

	off = {r[0]: flt(r[1]) for r in frappe.db.sql(f"SELECT t.party, SUM(t.credit - t.debit) {ledger} GROUP BY t.party", p)}
	rows = grouped(payments, "t.amount", "t.against_voucher_no")
	for r in rows:
		off[r.supplier] = off.get(r.supplier, 0.0) - flt(r.owed)
	off = {s for s, gap in off.items() if abs(gap) >= 1}
	if off:
		rows = [r for r in rows if r.supplier not in off] + [r for r in grouped(ledger, "t.credit - t.debit", "t.against_voucher") if r.supplier in off]
	return rows


def supplier_debt(rows: list, limits) -> dict:
	"""Công nợ của một nhà cung cấp từ các dòng của open_vouchers(). max_days không kể tiền họ trả lại: đó không phải khoản mình trả trễ."""
	bk = _empty_buckets()
	for r in rows:
		bk[bucket_of(cint(r.age), *limits)] += flt(r.owed)
	return {**_round({"outstanding": sum(flt(r.owed) for r in rows), "overdue": _overdue(bk)}), "buckets": _round(bk),
		"max_days": max([0, *(cint(r.age) for r in rows if flt(r.owed) > 0 and r.ref_type != "Payment Entry")])}


def _suppliers(vouchers: list, limits) -> list:
	by: dict = {}
	for r in vouchers:
		by.setdefault(r.supplier or "", []).append(r)
	info = {s.name: s for s in frappe.get_all("Supplier", filters={"name": ["in", list(by)]}, fields=["name", "supplier_name", "disabled"])} if by else {}
	out = []
	for s, rows in by.items():
		who = info.get(s) or {}
		out.append({"supplier_id": s, "supplier": who.get("supplier_name") or s, "closed": bool(cint(who.get("disabled"))), **supplier_debt(rows, limits)})
	return sorted(out, key=lambda r: (-r["outstanding"], r["supplier_id"]))


@frappe.whitelist()
def get_payables(refresh=0, detail=0):
	"""Phải trả nhà cung cấp + số dư quỹ tiền mặt / ngân hàng.

	{meta: {company, as_of, buckets[...], due_ahead},
	 ap: {total, overdue, buckets{...}, top[{supplier, outstanding, days_overdue}],
	      due: {overdue_total, overdue_count, upcoming_total, upcoming_count, rows[{supplier, due_date, days_to_due, amount}]}},
	 cash: {rows[{account, type, balance}], total, cash, bank}}
	detail=1 thêm suppliers: [{supplier_id, supplier, closed, outstanding (âm = mình trả trước), overdue, max_days, buckets{...}}], mọi nhà
	 cung cấp còn chứng từ chưa tất toán; cộng = ap.total, ap.buckets. overdue đã trừ tiền trả trước, hàng trả lại cùng tuổi nợ.
	"""
	_guard("phai-tra")
	comp = company()
	today = getdate(nowdate())
	detail = cint(detail)
	ahead = 14

	def build():
		limits = buckets()
		p = {"company": comp, "today": today, "ahead": ahead}
		vouchers = open_vouchers(comp, today)
		debt = supplier_debt(vouchers, limits)
		top = frappe.db.sql(
			"""
			SELECT MAX(COALESCE(s.supplier_name, gle.party)) AS supplier, SUM(gle.credit - gle.debit) AS outstanding,
				MAX(pi.earliest_due) AS earliest_due
			FROM `tabGL Entry` gle
			JOIN `tabAccount` acc ON acc.name = gle.account
			LEFT JOIN `tabSupplier` s ON s.name = gle.party
			LEFT JOIN (SELECT supplier, MIN(COALESCE(due_date, posting_date)) AS earliest_due FROM `tabPurchase Invoice`
				WHERE docstatus = 1 AND company = %(company)s AND outstanding_amount > 0 GROUP BY supplier) pi
				ON pi.supplier = gle.party
			WHERE gle.is_cancelled = 0 AND gle.company = %(company)s
			  AND gle.party_type = 'Supplier' AND acc.account_type = 'Payable'
			GROUP BY gle.party
			HAVING ROUND(SUM(gle.credit - gle.debit), 2) > 0
			ORDER BY SUM(gle.credit - gle.debit) DESC, gle.party
			LIMIT 10
			""", p, as_dict=True)
		due_tot = frappe.db.sql(
			f"""
			SELECT SUM(CASE WHEN COALESCE(due_date, posting_date) < %(today)s THEN {UNPAID} ELSE 0 END) AS od,
				SUM(CASE WHEN COALESCE(due_date, posting_date) < %(today)s THEN 1 ELSE 0 END) AS od_n,
				SUM(CASE WHEN COALESCE(due_date, posting_date) >= %(today)s THEN {UNPAID} ELSE 0 END) AS up,
				SUM(CASE WHEN COALESCE(due_date, posting_date) >= %(today)s THEN 1 ELSE 0 END) AS up_n
			FROM `tabPurchase Invoice`
			WHERE docstatus = 1 AND company = %(company)s AND outstanding_amount > 0
			  AND COALESCE(due_date, posting_date) <= DATE_ADD(%(today)s, INTERVAL %(ahead)s DAY)
			""", p, as_dict=True)[0]
		upcoming = frappe.db.sql(
			f"""
			SELECT supplier_name AS supplier, COALESCE(due_date, posting_date) AS due_date,
				DATEDIFF(COALESCE(due_date, posting_date), %(today)s) AS days_to_due, {UNPAID} AS amount
			FROM `tabPurchase Invoice`
			WHERE docstatus = 1 AND company = %(company)s AND outstanding_amount > 0
			  AND COALESCE(due_date, posting_date) BETWEEN %(today)s AND DATE_ADD(%(today)s, INTERVAL %(ahead)s DAY)
			ORDER BY COALESCE(due_date, posting_date) ASC, {UNPAID} DESC, name
			LIMIT 10
			""", p, as_dict=True)
		cash_rows = frappe.db.sql(
			"""
			SELECT gle.account, acc.account_name, acc.account_type, SUM(gle.debit - gle.credit) AS balance
			FROM `tabGL Entry` gle
			JOIN `tabAccount` acc ON acc.name = gle.account
			WHERE gle.is_cancelled = 0 AND gle.company = %(company)s AND gle.posting_date <= %(today)s
			  AND acc.account_type IN %(types)s AND acc.is_group = 0
			GROUP BY gle.account, acc.account_name, acc.account_type
			HAVING ROUND(SUM(gle.debit - gle.credit), 2) != 0
			ORDER BY acc.account_type, SUM(gle.debit - gle.credit) DESC, gle.account
			""", {**p, "types": cash_types()}, as_dict=True)
		out = {
			"meta": {"company": comp, "as_of": iso(today), "buckets": bucket_labels(*limits)[:5], "due_ahead": ahead},
			"ap": {
				"total": debt["outstanding"],
				"overdue": debt["overdue"],
				"buckets": debt["buckets"],
				"top": [{"supplier": r.supplier, "outstanding": round(flt(r.outstanding), 2),
					"days_overdue": max((today - getdate(r.earliest_due)).days, 0) if r.earliest_due else 0} for r in top],
				"due": {
					"overdue_total": round(flt(due_tot.od), 2), "overdue_count": cint(due_tot.od_n),
					"upcoming_total": round(flt(due_tot.up), 2), "upcoming_count": cint(due_tot.up_n),
					"rows": [{"supplier": r.supplier, "due_date": iso(r.due_date), "days_to_due": cint(r.days_to_due),
						"amount": round(flt(r.amount), 2)} for r in upcoming],
				},
			},
			"cash": {
				"rows": [{"account": mask_account(r.account_name or r.account), "type": r.account_type,
					"balance": round(flt(r.balance), 2)} for r in cash_rows],
				"total": round(sum(flt(r.balance) for r in cash_rows), 2),
				"cash": round(sum(flt(r.balance) for r in cash_rows if r.account_type == "Cash"), 2),
				"bank": round(sum(flt(r.balance) for r in cash_rows if r.account_type == "Bank"), 2),
			},
		}
		if detail:
			out["suppliers"] = _suppliers(vouchers, limits)
		return out

	if cint(refresh):
		forget_list("cn.get_payables", comp, today)
	return run_cached("cn.get_payables", list_key(comp, today, detail), build, refresh)

"""Công nợ bc (bc.api.cn) trên MariaDB + code ketoan THẬT cho MT. Số kỳ vọng tính tay (triệu đồng).

Hôm nay 27/10/2026. Hạn mặc định = ngày HĐ + 30 (invoice_due_days); tuổi nợ 30/60/90.
"""
import sys



from seed import Check, bc_settings, drop_doctype, insert, reset, single

import frappe

M = 1_000_000
C = "HGC"


def gl(posting, account, party_type=None, party=None, debit=0, credit=0, voucher_type="Journal Entry", voucher_no=None,
		against=None, against_type=None):
	insert("GL Entry", posting_date=posting, account=account, party_type=party_type, party=party, debit=debit * M,
		credit=credit * M, voucher_type=voucher_type, voucher_no=voucher_no or f"JV-{posting}", against_voucher=against,
		against_voucher_type=against_type, is_cancelled=0, company=C)


def si(name, customer, group, posting, amount, due=None, is_return=0, return_against=None):
	insert("Sales Invoice", name=name, docstatus=1, company=C, customer=customer, customer_name=customer, customer_group=group,
		posting_date=posting, due_date=due, grand_total=amount * M, base_grand_total=amount * M, net_total=amount * M / 1.08,
		is_return=is_return, return_against=return_against, is_opening="No")
	if amount > 0:
		gl(posting, "131 - HGC", "Customer", customer, debit=amount, voucher_type="Sales Invoice", voucher_no=name,
			against=name, against_type="Sales Invoice")
	else:
		gl(posting, "131 - HGC", "Customer", customer, credit=-amount, voucher_type="Sales Invoice", voucher_no=name,
			against=return_against or name, against_type="Sales Invoice")


def seed():
	bc_settings()
	single("Global Defaults", default_company=C)
	single("Ketoan Portal Settings", default_company=C, mt_customer_group="MT", npp_customer_group="NPP", invoice_due_days=30,
		aging_bucket_1=30, aging_bucket_2=60, aging_bucket_3=90, dso_window_days=365, enable_credit_limit_alert=1,
		cash_bank_account_filter="Cash and Bank")
	for name, typ, an in [("131 - HGC", "Receivable", "Phải thu KH"), ("331 - HGC", "Payable", "Phải trả NCC"),
			("1111 - HGC", "Cash", "Tiền mặt"), ("1121 - HGC", "Bank", "TGNH VCB 0011004567890"), ("511 - HGC", "Income Account", "DT")]:
		insert("Account", name=name, account_name=an, account_type=typ, company=C, is_group=0)
	for i, (g, p) in enumerate([("All Customer Groups", None), ("NPP", "All Customer Groups"), ("MT", "All Customer Groups"),
			("Du lịch", "All Customer Groups"), ("Khách lẻ", "All Customer Groups")]):
		insert("Customer Group", name=g, customer_group_name=g, parent_customer_group=p, lft=2 * i + 1, rgt=2 * i + 2)
	for c, g, chain, days in [("NPP-A", "NPP", None, 0), ("NPP-B", "NPP", None, 0), ("DL-1", "Du lịch", None, 0),
			("KH-ADV", "Khách lẻ", None, 0), ("COOP-1", "MT", "Saigon Co.op", 30)]:
		insert("Customer", name=c, customer_name=c, customer_group=g, custom_mt_chain=chain, custom_mt_credit_days=days)
	# NPP-A: 3 HĐ 200tr, đã trả 120 → còn 80: INV3 40 (chưa hạn) + INV2 40/60 (quá 26 ngày)
	si("INV1", "NPP-A", "NPP", "2026-06-01", 100, due="2026-07-01")
	si("INV2", "NPP-A", "NPP", "2026-09-01", 60, due="2026-10-01")
	si("INV3", "NPP-A", "NPP", "2026-10-20", 40, due="2026-11-19")
	gl("2026-10-05", "131 - HGC", "Customer", "NPP-A", credit=120, voucher_type="Payment Entry", voucher_no="PE-1")
	insert("Customer Credit Limit", parent="NPP-A", parenttype="Customer", parentfield="credit_limits", company=C, credit_limit=50 * M)
	# NPP-B: nợ đầu kỳ bút toán 50 (không HĐ) + INV4 30 không có due_date → hạn 31/08 → quá 57 ngày
	gl("2026-05-01", "131 - HGC", "Customer", "NPP-B", debit=50, voucher_no="JV-OPEN")
	si("INV4", "NPP-B", "NPP", "2026-08-01", 30)
	# DL-1: INV5 20 hạn 15/07 → quá 104 ngày (>90)
	si("INV5", "DL-1", "Du lịch", "2026-07-01", 20, due="2026-07-15")
	# KH-ADV: trả trước 10 (chưa gắn HĐ)
	gl("2026-10-01", "131 - HGC", "Customer", "KH-ADV", credit=10, voucher_type="Payment Entry", voucher_no="PE-2")
	insert("Payment Entry", name="PE-2", docstatus=1, party_type="Customer", party="KH-ADV", company=C, unallocated_amount=10 * M)
	# MT COOP-1: INV6 50 (15/08, hạn khai 30 ngày → 14/09 → quá 43 ngày), INV7 10 (10/10 → hạn 09/11)
	si("INV6", "COOP-1", "MT", "2026-08-15", 50)
	si("INV7", "COOP-1", "MT", "2026-10-10", 10)
	gl("2026-09-20", "131 - HGC", "Customer", "COOP-1", credit=20, voucher_no="JV-MT-1")  # JE MT: 1 dòng tổng, không reference
	si("RET1", "COOP-1", "MT", "2026-10-12", -2, is_return=1)  # trả hàng MT không gắn HĐ gốc
	adv = insert("MT Payment Advice", company=C, chain="Saigon Co.op", customer="COOP-1", payment_date="2026-09-20", status="Nháp")
	insert("MT Payment Advice Line", parent=adv, parenttype="MT Payment Advice", parentfield="lines", sales_invoice="INV6",
		row_kind="Thanh toán", match_confidence="Chắc chắn", total_amount=20 * M)
	insert("MT Payment Advice Line", parent=adv, parenttype="MT Payment Advice", parentfield="lines", sales_invoice="INV7",
		row_kind="Thanh toán", match_confidence="Cần review", total_amount=5 * M)
	# Phải trả: PI1 30 hạn 01/10 (quá 26), PI2 15 hạn 05/11 (còn 9 ngày)
	for name, sup, post, due, amt in [("PI1", "NCC Đường", "2026-09-01", "2026-10-01", 30), ("PI2", "NCC Bao bì", "2026-10-25", "2026-11-05", 15)]:
		insert("Supplier", name=sup, supplier_name=sup)
		insert("Purchase Invoice", name=name, docstatus=1, company=C, supplier=sup, supplier_name=sup, posting_date=post, due_date=due,
			grand_total=amt * M, outstanding_amount=amt * M)
		gl(post, "331 - HGC", "Supplier", sup, credit=amt, voucher_type="Purchase Invoice", voucher_no=name, against=name,
			against_type="Purchase Invoice")
	# Quỹ: tiền mặt 100 − 20; ngân hàng 500
	gl("2026-10-01", "1111 - HGC", debit=100)
	gl("2026-10-02", "1111 - HGC", credit=20)
	gl("2026-10-03", "1121 - HGC", debit=500)


def approx(a, b):
	return abs(a - b) < 1


# ─── Tiền khách trả chưa gắn vào chứng từ nào ────────────────────────────────
def phieu(name, party, payment_type, chua_gan, **khac):
	"""Một phiếu thu (Receive), phiếu chi (Pay) với khách, đã duyệt. chua_gan: unallocated_amount, ERPNext ghi dương ở cả hai loại phiếu."""
	insert("Payment Entry", name=name, **{"docstatus": 1, "payment_type": payment_type, "party_type": "Customer", "party": party, "company": C,
		"unallocated_amount": chua_gan * M, **khac})


def dong_gan(phieu_thu, chung_tu, tien, loai="Payment Entry", docstatus=1):
	"""Một dòng tham chiếu của phiếu thu, phiếu chi."""
	insert("Payment Entry Reference", parent=phieu_thu, parenttype="Payment Entry", parentfield="references", docstatus=docstatus,
		reference_doctype=loai, reference_name=chung_tu, allocated_amount=tien * M)


def doi_tru(phieu_thu, phieu_chi, tien):
	"""Kế toán đối trừ phiếu thu với phiếu chi trả lại (Payment Reconciliation). ERPNext v16 chỉ sửa phiếu thu: thêm dòng tham chiếu trỏ tới phiếu chi
	và hạ số chưa gắn (update_reference_in_payment_entry); phiếu chi giữ nguyên unallocated_amount."""
	dong_gan(phieu_thu, phieu_chi, tien)
	frappe.db.sql("UPDATE `tabPayment Entry` SET unallocated_amount = unallocated_amount - %s WHERE name = %s", (tien * M, phieu_thu))


def but_toan(phieu_chi, no=0, co=0, party_type="Customer", party="NPP-A", docstatus=1):
	"""Một dòng bút toán trỏ vào phiếu: hoá đơn trả hàng, bút toán thu tiền đối trừ với phiếu chi thì ERPNext ghi kiểu này."""
	insert("Journal Entry Account", parent=f"JV-{phieu_chi}", parenttype="Journal Entry", parentfield="accounts", docstatus=docstatus, party_type=party_type,
		party=party if party_type else None, reference_type="Payment Entry", reference_name=phieu_chi, debit_in_account_currency=no * M,
		credit_in_account_currency=co * M)


def bo_phieu():
	for bang in ("Payment Entry", "Payment Entry Reference", "Journal Entry Account"):
		frappe.db.sql(f"DELETE FROM `tab{bang}`")


if __name__ == "__main__":
	c = Check()
	from bc.api import cn
	from bc.api.cn_ct import get_customer

	print("A. Có ketoan + bảng kê MT")
	reset(); seed()
	d = cn.get_receivables(refresh=1)
	ch = {x["key"]: x for x in d["channels"]}
	k = d["kpis"]
	c("meta: đọc được bảng kê của chuỗi, nhóm siêu thị là MT", d["meta"]["mt"]["error"] is None and d["meta"]["mt"]["group"] == "MT" and d["meta"]["mt"]["basis"],
		d["meta"]["mt"])
	c("NPP: phải thu 160, quá hạn 70", approx(ch["npp"]["receivable"], 160 * M) and approx(ch["npp"]["overdue"], 70 * M), ch["npp"])
	b = ch["npp"]["buckets"]
	c("NPP: trong hạn 40 · 1–30: 40 · 31–60: 30 · chưa rõ hạn 50",
		approx(b["current"], 40 * M) and approx(b["b1"], 40 * M) and approx(b["b2"], 30 * M) and approx(b["unknown"], 50 * M), b)
	c("Du lịch: 20 ở cột >90", approx(ch["dulich"]["buckets"]["over"], 20 * M), ch["dulich"])
	# Bảng kê còn 40 = INV6 30 + INV7 10. Sổ cái 38: 2 thiếu bớt ở INV7, tờ chuỗi báo đã trả mà Kế toán chưa xác nhận, không phải ở INV6 cũ hơn
	c("MT nợ theo sổ cái 38 (50 + 10 − 20 − 2), quá hạn 30 ở 31–60, trong hạn 8",
		approx(ch["mt"]["receivable"], 38 * M) and approx(ch["mt"]["buckets"]["b2"], 30 * M) and approx(ch["mt"]["overdue"], 30 * M)
		and approx(ch["mt"]["buckets"]["current"], 8 * M), ch["mt"])
	c("Kênh không nợ (Khác, Showroom) ẩn", "khac" not in ch and "showroom" not in ch, list(ch))
	c("KPI: phải thu 218, trả trước 10, ròng 208, quá hạn 120 (55,0%), chưa rõ hạn 50",
		approx(k["receivable"], 218 * M) and approx(k["advances"], 10 * M) and approx(k["net"], 208 * M)
		and approx(k["overdue"], 120 * M) and k["overdue_pct"] == 55.0 and approx(k["unknown"], 50 * M), k)
	c("DSO = nợ GL 208 / doanh thu 310 × 365 = 244,9; nợ ở đây đúng bằng phải thu ròng", k["dso"]["dso"] == 244.9 and approx(k["dso"]["debt"], k["net"]), k["dso"])
	c("Vượt hạn mức: 1 khách (NPP-A 80 > 50)", k["over_limit"] == 1, k["over_limit"])
	c("Tiền khách trả chưa gắn HĐ: 10", approx(k["unallocated"], 10 * M), k["unallocated"])
	top = [x["customer"] for x in d["top_overdue"]]
	c("Top quá hạn có cả siêu thị: NPP-A 40, NPP-B 30 (nợ 80), COOP-1 30 (nợ 38), DL-1 20", top == ["NPP-A", "NPP-B", "COOP-1", "DL-1"], top)
	c("NPP-A quá hạn xa nhất 26 ngày", d["top_overdue"][0]["max_days"] == 26, d["top_overdue"][0])
	c("MT theo chuỗi: Saigon Co.op phải thu 38, quá hạn 30; không có detail thì chỉ bốn số", d["chains"] == {"rows": [
		{"chain": "Saigon Co.op", "receivable": 38.0 * M, "overdue": 30.0 * M, "unknown": 0.0, "above": 0.0}]}, d["chains"])
	m = cn.get_receivables(refresh=1, detail=1)["chains"]
	c("… có detail: sổ cái 38, bảng kê 40 (chênh −2 = phiếu trả mồ côi), quá hạn theo bảng kê 30",
		[m["rows"][0][x] for x in ("balance", "advance", "statement", "statement_overdue")] == [38 * M, 0, 40 * M, 30 * M], m)
	c("MT: trả hàng mồ côi 1 phiếu 2tr; chờ xác nhận 5tr", m["orphan_return_count"] == 1
		and approx(m["orphan_return_amount"], 2 * M) and approx(m["pending_review"], 5 * M), m)

	p = cn.get_payables(refresh=1)
	ap = p["ap"]
	c("Phải trả 45, quá hạn 30 (1–30 ngày)", approx(ap["total"], 45 * M) and approx(ap["overdue"], 30 * M)
		and approx(ap["buckets"]["b1"], 30 * M), ap)
	c("Đến hạn 14 ngày: 15 (1 HĐ, còn 9 ngày); quá hạn chưa trả 30", approx(ap["due"]["upcoming_total"], 15 * M)
		and ap["due"]["rows"][0]["days_to_due"] == 9 and approx(ap["due"]["overdue_total"], 30 * M), ap["due"])
	cash = p["cash"]
	c("Quỹ: tiền mặt 80, ngân hàng 500", approx(cash["cash"], 80 * M) and approx(cash["bank"], 500 * M), cash)
	c("Che số tài khoản ngân hàng", any(r["account"] == "TGNH VCB •••7890" for r in cash["rows"]), cash["rows"])
	c("Không trả số TK đầy đủ ra ngoài", "0011004567890" not in str(p), "")

	for raw, want in [("TGNH Techcombank 1903 5678 9012 34", "TGNH Techcombank •••1234"), ("BIDV 1234.5678.9012", "BIDV •••9012"),
			("VCB 0071-000-123456", "VCB •••3456"), ("TK 112 - 2024", "TK 112 - 2024"), ("Tiền mặt", "Tiền mặt"),
			("VCB 0011  0045  67890", "VCB •••7890"), ("VCB 0011\u00a00045\u00a067890", "VCB •••7890"), ("BIDV 1234 - 5678 - 9012", "BIDV •••9012"), ("ACB 123–456–789", "ACB •••6789"),
			("ACB (0011) 0045 (67890)", "ACB (•••7890)"), ("Vay 2025 - 2026", "Vay 2025 - 2026"), ("Vay 2025–2026 Bank 1234567", "Vay 2025–2026 Bank •••4567"),
			("VCB 0011 2025 2026", "VCB •••2026"), ("Vay 2025 - 2026 - 1234", "Vay •••1234"), ("VCB 0011 - 2025 - 678", "VCB •••5678"), ("Vay đến 31/12/2026", "Vay đến 31/12/2026"),
			("VCB  0011    0045     67890", "VCB •••7890"), ("VCB 0011\u20110045\u201167890", "VCB •••7890"), ("VCB 0011\u20100045\u221267890", "VCB •••7890"), ("VCB 0011·0045·67890", "VCB •••7890"),
			("VCB 0011\u200b0045\u200b67890", "VCB •••7890"), ("Lãi vay TK 111, 112, 113", "Lãi vay TK 111, 112, 113"), ("Vay  2025  -  2026", "Vay 2025 - 2026"),
			# Ngày tháng, năm, số thứ tự đứng cạnh thì để nguyên, bốn số cuối vẫn là của số tài khoản
			("Thuê kho 01/2026 - 12/2026", "Thuê kho 01/2026 - 12/2026"), ("Bảo hiểm xe 01/05/2026 - 30/04/2027", "Bảo hiểm xe 01/05/2026 - 30/04/2027"), ("Vay 05/10/26 - 05/04/27", "Vay 05/10/26 - 05/04/27"),
			("VCB 0011004567890 - 12/2026", "VCB •••7890 - 12/2026"), ("VCB 0011004567890 (05/2026)", "VCB •••7890 (05/2026)"), ("VCB 0011 0045 67890 5/2026", "VCB •••7890 5/2026"), ("31/12/2026 0011004567890", "31/12/2026 •••7890"),
			("VCB 0011004567890 - 2026", "VCB •••7890 - 2026"), ("VCB 0011004567890 (2)", "VCB •••7890 (2)"), ("VCB 0011 0045 67890 (2)", "VCB •••7890 (2)"), ("VCB 0011004567890 - 2", "VCB •••7890 - 2"),
			("Vay 31/12/2026 - 500 triệu", "Vay 31/12/2026 - 500 triệu"), ("Vay 2026 - 500 triệu", "Vay 2026 - 500 triệu"), ("Phần mềm 2024 - 2025 - 2026", "Phần mềm 2024 - 2025 - 2026"), ("Chi phí 641 - 642", "Chi phí 641 - 642"), ("Đối chiếu 331 - 3311", "Đối chiếu 331 - 3311"), ("Vay 31/12/2026 1234 - 567", "Vay 31/12/2026 •••4567"),
			("BIDV 0011 - 0045 - 6789 - 0", "BIDV •••7890"), ("VCB 1903 - 56 - 78 - 9012", "VCB •••9012"), ("ACB 1234 - 5678", "ACB •••5678"), ("HĐ 01/2026/123456", "HĐ 01/2026/•••3456"), ("VCB (123 456 78)", "VCB (•••5678)"),
			# Ngoặc, gạch dưới, dấu nối ẩn chen giữa số tài khoản; trong ngoặc có chữ, có phần trăm, có năm thì là lời ghi chú
			("VCB 640 93 (28) 424", "VCB •••8424"), ("VCB 384 (4)_4783", "VCB •••4783"), ("Techcombank 19035678 - 9012 VND", "Techcombank •••9012 VND"), ("VCB 0011\u00ad0045\u00ad67890", "VCB •••7890"),
			("VCB 0011_0045_67890", "VCB •••7890"), ("Vay VCB 0011 0045 678 (12 tháng)", "Vay VCB •••5678 (12 tháng)"), ("Tiền gửi VCB 2026 (12 tháng)", "Tiền gửi VCB 2026 (12 tháng)"),
			("Thuế GTGT đầu vào 1331 (10%)", "Thuế GTGT đầu vào 1331 (10%)"), ("TK 1121 (2024)", "TK 1121 (2024)"), ("VCB 0011 0045 67890 (2024)", "VCB •••7890 (2024)")]:
		c(f"Che số TK viết theo nhóm: {raw!r}", cn.mask_account(raw) == want, cn.mask_account(raw))

	print("\nA2. DSO như ketoan.get_dso: hoá đơn ghi ngày tương lai vẫn vào doanh thu (chỉ có cận dưới)")
	si("INV-FUT", "NPP-A", "NPP", "2026-10-28", 10, due="2026-11-27")
	k = cn.get_receivables(refresh=1)["kpis"]
	c("DSO = 218 / 320 × 365 = 248,7", k["dso"]["dso"] == 248.7 and approx(k["dso"]["revenue"], 320 * M), k["dso"])
	d = cn.get_receivables(refresh=1, detail=1)
	k, s = d["kpis"], d["ledger"]
	c("Đối chiếu với sổ cái: 228 − 10 trả trước − 10 hoá đơn ngày mai (28/10) = 208 đến 27/10", [k["receivable"], k["advances"], s["later"],
		s["no_customer"], s["balance"]] == [228 * M, 10 * M, 10 * M, 0, 208 * M], (k, s))

	print("\nA3. Tiền khách trả chưa gắn HĐ: phiếu chi trả lại tiền khách thì trừ, không cộng")
	from ketoan.api import receivables
	ke_toan = getattr(receivables, "unallocated_total", None)     # app Kế toán nằm cạnh bc phải ra cùng số, cả công ty lẫn từng khách
	if not ke_toan:
		print("  (bản ketoan nằm cạnh chưa có unallocated_total: không so được với Kế toán)")

	def chua_gan(thay, *dung, **phan):
		"""dung: số cả công ty (ô Cần lưu ý, quy tắc cn.chua_phan_bo) rồi số của từng khách trong phan (triệu đồng)."""
		khach, dung = [k.replace("_", "-") for k in phan], (*dung, *phan.values())
		co = {"bc": (cn.get_receivables(refresh=1)["kpis"]["unallocated"] / M, *(cn._unallocated(C, k) / M for k in khach))}
		if ke_toan:
			co["Kế toán"] = tuple(ke_toan(C, k) / M for k in (None, *khach))
		c(f"{thay}: {', '.join(f'{v:g}' for v in dung)}", all(v == dung for v in co.values()), co)

	A, B = "NPP-A", "NPP-B"
	bo_phieu(); phieu("PT-1", A, "Receive", 10)
	chua_gan("thu trước 10", 10, NPP_A=10)
	phieu("PC-1", A, "Pay", 10)
	chua_gan("… trả lại khách đủ 10, chưa phiếu nào gắn hoá đơn", 0, NPP_A=0)
	bo_phieu(); phieu("PT-1", A, "Receive", 10); phieu("PC-1", B, "Pay", 4)
	chua_gan("thu trước 10 của khách này, trả lại 4 cho khách kia", 6, NPP_A=10, NPP_B=-4)
	bo_phieu()
	phieu("PT-1", A, "Receive", 12); dong_gan("PT-1", "INV2", 18, "Sales Invoice")      # thu 30, gắn hoá đơn 18, còn 12
	phieu("PC-1", A, "Pay", 5); dong_gan("PC-1", "RET-A", 4, "Sales Invoice")            # trả lại 9, gắn hoá đơn trả hàng 4, còn 5
	phieu("PT-2", B, "Receive", 0); dong_gan("PT-2", "INV4", 20, "Sales Invoice")        # gắn hết
	chua_gan("phiếu đã gắn một phần thì chỉ tính phần còn lại (thu 30 gắn 18, trả lại 9 gắn 4)", 7, NPP_A=7, NPP_B=0)
	bo_phieu(); phieu("PT-1", A, "Receive", 3); phieu("PC-1", A, "Pay", 10)
	chua_gan("trả lại nhiều hơn thu", -7, NPP_A=-7)

	bo_phieu(); phieu("PT-1", A, "Receive", 10); phieu("PC-1", A, "Pay", 10); doi_tru("PT-1", "PC-1", 10)
	chua_gan("Kế toán đã đối trừ phiếu thu 10 với phiếu chi 10 (phiếu chi vẫn ghi chưa gắn 10)", 0, NPP_A=0)
	bo_phieu(); phieu("PT-1", A, "Receive", 10); phieu("PC-1", A, "Pay", 10); doi_tru("PT-1", "PC-1", 6)
	chua_gan("… mới đối trừ 6", 0, NPP_A=0)
	bo_phieu(); phieu("PT-1", A, "Receive", 25); phieu("PT-2", A, "Receive", 8); phieu("PC-1", A, "Pay", 10)
	doi_tru("PT-1", "PC-1", 7); doi_tru("PT-2", "PC-1", 3)
	chua_gan("… một phiếu chi 10 đối trừ vào hai phiếu thu 25 và 8", 23, NPP_A=23)
	bo_phieu(); phieu("PC-1", A, "Pay", 10); but_toan("PC-1", co=6)
	chua_gan("phiếu chi 10 đối trừ 6 với hoá đơn trả hàng, ERPNext ghi bằng bút toán", -4, NPP_A=-4)
	but_toan("PC-1", co=4); but_toan("PC-1", co=1, party_type=None)
	chua_gan("… thêm 4 là hết; dòng lãi lỗ tỷ giá của bút toán (không ghi khách) không tính", 0, NPP_A=0)

	bo_phieu(); phieu("PT-1", A, "Receive", 10); phieu("PC-1", A, "Pay", 4)
	dong_gan("PT-X", "PC-1", 4, docstatus=2); but_toan("PC-1", co=4, docstatus=2); but_toan("PC-1", co=4, docstatus=0)
	phieu("PC-NHAP", A, "Pay", 50, docstatus=0); phieu("PC-HUY", A, "Pay", 50, docstatus=2)
	phieu("PC-C2", A, "Pay", 50, company="HGC2"); phieu("PC-NCC", A, "Pay", 50, party_type="Supplier")
	chua_gan("không tính phiếu nháp, phiếu huỷ, công ty khác, phiếu với nhà cung cấp; dòng gắn đã huỷ thì phần đó lại chưa gắn", 6, NPP_A=6)
	bo_phieu(); phieu("PT-1", A, "Receive", 10); phieu("PC-1", A, "Pay", 10, unallocated_amount=10 * M + 0.004)
	co = (str(cn.get_receivables(refresh=1)["kpis"]["unallocated"]), str(get_customer(A)["unallocated"]))
	c("lệch vài phần nghìn đồng thì ra 0, không ra -0", co == ("0.0", "0.0"), co)

	print("\nB. Site chưa có bảng kê MT → vẫn số dư đó, rải vào hoá đơn như khách khác")
	reset(); seed(); drop_doctype("MT Payment Advice Line"); drop_doctype("MT Payment Advice")
	d = cn.get_receivables(refresh=1)
	ch = {x["key"]: x for x in d["channels"]}
	c("không phải lỗi, không có phần theo chuỗi", d["meta"]["mt"] == {"error": None, "group": "MT", "basis": None} and d["chains"] is None, d["meta"]["mt"])
	c("MT: 38, quá hạn 28 (INV6 phần còn lại)", approx(ch["mt"]["receivable"], 38 * M)
		and approx(ch["mt"]["overdue"], 28 * M), ch["mt"])

	print("\nC. Helper ketoan lỗi → không trả nửa số, MT rải như khách khác")
	reset(); seed()
	from ketoan.api import mt_debt
	orig = mt_debt._fetch
	mt_debt._fetch = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
	try:
		d = cn.get_receivables(refresh=1)
	finally:
		mt_debt._fetch = orig
	ch = {x["key"]: x for x in d["channels"]}
	c("error được báo, MT vẫn 38, quá hạn 28", d["meta"]["mt"]["error"] == "error" and d["chains"] is None and approx(ch["mt"]["receivable"], 38 * M)
		and approx(ch["mt"]["overdue"], 28 * M), (d["meta"]["mt"], ch["mt"]))

	print("\nD. Site không có ketoan (không Ketoan Portal Settings) → công ty từ Global Defaults, MT rải như khách khác")
	reset(); seed(); frappe.db.sql("DELETE FROM tabDocType WHERE name='Ketoan Portal Settings'")
	frappe.INSTALLED_APPS.remove("ketoan")
	try:
		d = cn.get_receivables(refresh=1)
	finally:
		frappe.INSTALLED_APPS.append("ketoan")
	c("Công ty = HGC từ Global Defaults; không có bảng kê", d["meta"]["company"] == C and d["meta"]["mt"]["error"] is None and d["chains"] is None, d["meta"])
	c.done()

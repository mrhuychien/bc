"""Seed cho kiểm giao diện công nợ từng khách, từng nhà cung cấp (ui_cn.mjs): #/cong-no, #/phai-tra và trang ?khach= / ?ncc=. Số trên màn được so
với chính API nên ở đây chỉ cần đủ TÌNH HUỐNG, mọi tên đều bịa. Hôm nay giả 27/10/2026; công ty HGC; đơn vị của các hàm dưới: triệu đồng.

BC_TEST_DB=bc_test_cn_ui python3 -B seed_ui_cn.py [khong_mt]

- NPP: 24 khách đang nợ (3 trang). KH-N01 có sổ dài (hơn 20 chứng từ trong 90 ngày, cả sáu loại chứng từ, hoá đơn trả tiền ngay hai bên, bút toán
  chuyển qua chuyển lại không đổi nợ); KH-N02 vượt hạn mức; KH-N03 chỉ có nợ đầu kỳ, không hoá đơn; KH-N04 và KH-N05 trùng tên; KH-N06 tên rất dài;
  KH-N07 đã ngừng; KH-N08 đặt hạn mức chưa vượt; KH-N09 hoá đơn không ghi hạn; KH-N10 nợ đúng đến hôm nay, hôm qua, ngày mai;
  KH-N11 nợ hàng tỷ, lẻ đến từng đồng.
- MT, nợ theo sổ cái như mọi khách: ST-1, ST-2 của Chuỗi thử A có dòng đã trả, trả hàng trên bảng kê, sổ cái cao hơn bảng kê; ST-3 của Chuỗi thử B chưa
  khai hạn; ST-4 đã trả hết theo bảng kê mà sổ cái còn nợ; ST-1 và ST-4 vượt hạn mức; ST-5 thuộc nhóm con của MT, bảng kê không có khách này.
- Du lịch 3 khách (một khách mã có dấu cách, &, %, +, #, /, '; một khách tên có HTML), Showroom 1, Khác 1.
- Trả trước: ba khách (một đã ngừng, một khoản dưới 1 đồng không được hiện). Khách không nợ: KH-0.
- Nhà cung cấp: 12 nơi đang nợ (hơn một trang), NCC-01 có tiền trả trước và hàng trả lại chưa trừ (ô tuổi nợ âm), NCC-02 mình chỉ trả trước, NCC-03 bản ghi
  đã xoá, NCC-04 đã ngừng, NCC-05 tên rất dài, NCC-06 nợ bằng bút toán, NCC-13 chi trước rồi mới đối trừ vào hoá đơn (chỉ còn HM-13-2),
  NCC-14 trả trước theo đơn mua hàng và nhận lại tiền thừa, NCC-0 không còn nợ.
khong_mt: bỏ bảng kê chuỗi, tuổi nợ của siêu thị tính như các kênh khác.
"""
import sys
from datetime import date, timedelta

from seed import bc_settings, drop_doctype, insert, reset, single

import frappe

M, C, HOM_NAY = 1_000_000, "HGC", date(2026, 10, 27)
TEN_DAI = "Công ty thử nghiệm có tên rất dài ở tận cuối huyện xa nhất"
MA_LA, TEN_HTML = "KH A&B 100% +1/2 #3 'x'", "Lữ hành thử <img src=x onerror=window.__xss=1>"
_n = {"i": 0}


def ngay(lui: int) -> str:
	"""Ngày cách hôm nay `lui` ngày về trước (âm = ngày sau hôm nay)."""
	return str(HOM_NAY - timedelta(days=lui))


def gl(posting, account, party_type=None, party=None, debit=0, credit=0, loai="Journal Entry", so=None, tro=None, tro_loai=None, mo="No", huy=0, gan=None):
	"""Một dòng sổ cái, kèm dòng Payment Ledger Entry như ERPNext ghi. gan: hoá đơn được đối trừ SAU khi ghi sổ (chỉ bảng sau trỏ sang)."""
	_n["i"] += 1
	so = so or f"JV-{_n['i']:05d}"
	insert("GL Entry", posting_date=posting, account=account, party_type=party_type, party=party, debit=debit * M, credit=credit * M, voucher_type=loai,
		voucher_no=so, against_voucher=tro, against_voucher_type=tro_loai, is_opening=mo, is_cancelled=huy, company=C,
		creation=f"{posting} 08:{_n['i'] // 60 % 60:02d}:{_n['i'] % 60:02d}")
	if party:
		cua_khach = party_type == "Customer"
		insert("Payment Ledger Entry", posting_date=posting, account=account, account_type="Receivable" if cua_khach else "Payable", party_type=party_type,
			party=party, voucher_type=loai, voucher_no=so, against_voucher_type="Purchase Invoice" if gan else tro_loai or loai, delinked=huy,
			against_voucher_no=gan or tro or so, amount=(debit - credit) * M * (1 if cua_khach else -1), company=C)


def ban(so, khach, nhom, posting, tien, han=None, tra=0, goc=None, thu_ngay=0):
	"""Hoá đơn bán đã ghi sổ; tra=1: hàng trả lại (tien âm); thu_ngay: khách trả ngay trên hoá đơn."""
	insert("Sales Invoice", name=so, docstatus=1, company=C, customer=khach, customer_name=khach, customer_group=nhom, posting_date=posting, due_date=han,
		grand_total=tien * M, base_grand_total=tien * M, net_total=tien * M / 1.08, is_return=tra, return_against=goc, is_opening="No",
		creation=f"{posting} 08:00:00")
	gl(posting, "131 - HGC", "Customer", khach, debit=max(tien, 0), credit=max(-tien, 0), loai="Sales Invoice", so=so, tro=goc or so, tro_loai="Sales Invoice")
	if thu_ngay:
		gl(posting, "131 - HGC", "Customer", khach, credit=thu_ngay, loai="Sales Invoice", so=so, tro=so, tro_loai="Sales Invoice")


def thu(so, khach, posting, tien, chua_gan=0):
	"""Phiếu thu; tien âm: trả lại tiền khách. chua_gan: phần chưa gắn hoá đơn."""
	insert("Payment Entry", name=so, docstatus=1, party_type="Customer", party=khach, company=C, posting_date=posting, unallocated_amount=chua_gan * M)
	gl(posting, "131 - HGC", "Customer", khach, debit=max(-tien, 0), credit=max(tien, 0), loai="Payment Entry", so=so, tro=so, tro_loai="Payment Entry")


def mua(so, ncc, posting, tien, han=None, tra=0):
	insert("Purchase Invoice", name=so, docstatus=1, company=C, supplier=ncc, supplier_name=ncc, posting_date=posting, due_date=han,
		grand_total=tien * M, base_grand_total=tien * M, outstanding_amount=tien * M, is_return=tra)
	gl(posting, "331 - HGC", "Supplier", ncc, credit=max(tien, 0), debit=max(-tien, 0), loai="Purchase Invoice", so=so, tro=so, tro_loai="Purchase Invoice")


def chi(so, ncc, posting, tien, tro=None, sau=None, don=None):
	"""Phiếu chi (tien âm: họ trả lại tiền): trừ vào hoá đơn `tro` ngay, vào hoá đơn `sau` khi đối trừ về sau, theo đơn mua hàng `don`; không có
	cả ba thì là tiền trả trước."""
	gl(posting, "331 - HGC", "Supplier", ncc, debit=max(tien, 0), credit=max(-tien, 0), loai="Payment Entry", so=so, tro=tro or don or so,
		tro_loai="Purchase Invoice" if tro else "Purchase Order" if don else "Payment Entry", gan=sau)
	if tro or sau:
		frappe.db.sql("UPDATE `tabPurchase Invoice` SET outstanding_amount = outstanding_amount - %s WHERE name = %s", (tien * M, tro or sau))


def khach(ma, ten, nhom, chuoi=None, han=0, ngung=0, han_muc=0):
	insert("Customer", name=ma, customer_name=ten, customer_group=nhom, custom_mt_chain=chuoi, custom_mt_credit_days=han, disabled=ngung)
	if han_muc:
		insert("Customer Credit Limit", parent=ma, parenttype="Customer", parentfield="credit_limits", company=C, credit_limit=han_muc * M)


def seed(mt=True):
	reset()
	bc_settings()
	single("Global Defaults", default_company=C)
	single("Ketoan Portal Settings", default_company=C, mt_customer_group="MT", npp_customer_group="NPP", invoice_due_days=30, aging_bucket_1=30,
		aging_bucket_2=60, aging_bucket_3=90, dso_window_days=365, enable_credit_limit_alert=1, cash_bank_account_filter="Cash and Bank")
	for name, typ, an in [("131 - HGC", "Receivable", "Phải thu KH"), ("331 - HGC", "Payable", "Phải trả NCC"), ("1111 - HGC", "Cash", "Tiền mặt"),
			("1121 - HGC", "Bank", "TGNH thử 0099887766554")]:
		insert("Account", name=name, account_name=an, account_type=typ, company=C, is_group=0)
	for g, p, lft, rgt in [("All Customer Groups", None, 1, 14), ("NPP", "All Customer Groups", 2, 3), ("MT", "All Customer Groups", 4, 7), ("MT con", "MT", 5, 6),
			("Du lịch", "All Customer Groups", 8, 9), ("Showroom", "All Customer Groups", 10, 11), ("Khách lẻ", "All Customer Groups", 12, 13)]:
		insert("Customer Group", name=g, customer_group_name=g, parent_customer_group=p, lft=lft, rgt=rgt, is_group=int(rgt - lft > 1))

	# ── NPP ──
	ten = {4: "NPP Thử trùng tên", 5: "NPP Thử trùng tên", 6: TEN_DAI}
	for i in range(1, 25):
		ma = f"KH-N{i:02d}"
		khach(ma, ten.get(i, f"NPP Thử {i:02d}"), "NPP", ngung=int(i == 7), han_muc={2: 60, 8: 900}.get(i, 0))
		if i > 10:   # nợ thường: mỗi khách hai hoá đơn, một phiếu thu
			ban(f"HD-{i:02d}-1", ma, "NPP", ngay(20 + i * 5), 40 + i * 3.25, han=ngay(i * 5 - 10))
			ban(f"HD-{i:02d}-2", ma, "NPP", ngay(i), 25 + i * 1.5, han=ngay(i - 30))
			thu(f"PT-{i:02d}", ma, ngay(i + 2), 12 + i)
	for k in range(26):   # KH-N01: sổ dài
		ban(f"HD-01-{k:02d}", "KH-N01", "NPP", ngay(3 * k + 1), 10 + k * 0.75, han=ngay(3 * k - 29))
		if k % 3 == 0:
			thu(f"PT-01-{k:02d}", "KH-N01", ngay(3 * k), 18 + k)
	ban("HD-01-NGAY", "KH-N01", "NPP", ngay(5), 7.5, han=ngay(5), thu_ngay=7.5)
	ban("HD-01-TRA", "KH-N01", "NPP", ngay(8), -2.25, tra=1, goc="HD-01-03")
	thu("PC-01", "KH-N01", ngay(9), -1.5)
	gl(ngay(6), "131 - HGC", "Customer", "KH-N01", debit=5, so="JV-01-QUA-LAI")
	gl(ngay(6), "131 - HGC", "Customer", "KH-N01", credit=5, so="JV-01-QUA-LAI")
	gl(ngay(7), "131 - HGC", "Customer", "KH-N01", debit=3, so="JV-01-CHENH")
	gl(ngay(7), "131 - HGC", "Customer", "KH-N01", credit=1, so="JV-01-CHENH")
	gl(ngay(400), "131 - HGC", "Customer", "KH-N01", debit=33, so="JV-01-DAU", mo="Yes")
	gl(ngay(300), "131 - HGC", "Customer", "KH-N01", debit=999, so="JV-01-HUY", huy=1)
	ban("HD-02", "KH-N02", "NPP", ngay(45), 95.5, han=ngay(15))
	gl(ngay(200), "131 - HGC", "Customer", "KH-N03", debit=48, so="JV-03-DAU", mo="Yes")
	ban("HD-04", "KH-N04", "NPP", ngay(100), 31, han=ngay(70))
	ban("HD-05", "KH-N05", "NPP", ngay(12), 22, han=ngay(-18))
	ban("HD-06", "KH-N06", "NPP", ngay(160), 64.25, han=ngay(130))
	gl(ngay(300), "131 - HGC", "Customer", "KH-N06", debit=20, so="JV-06-DAU", mo="Yes")   # vừa có hoá đơn vừa có phần không gắn được
	ban("HD-07", "KH-N07", "NPP", ngay(220), 18, han=ngay(190))
	ban("HD-08", "KH-N08", "NPP", ngay(25), 410, han=ngay(-5))
	thu("PT-08", "KH-N08", ngay(4), 60, chua_gan=60)
	ban("HD-09", "KH-N09", "NPP", ngay(50), 27)
	ban("HD-10-A", "KH-N10", "NPP", ngay(30), 9, han=ngay(0))
	ban("HD-10-B", "KH-N10", "NPP", ngay(31), 8, han=ngay(1))
	ban("HD-10-C", "KH-N10", "NPP", ngay(29), 7, han=ngay(-1))
	ban("HD-11-LON", "KH-N11", "NPP", ngay(66), 9876.543219, han=ngay(36))   # số hàng tỷ, lẻ đến từng đồng
	ban("HD-11-VUA", "KH-N11", "NPP", ngay(21), 2468.135797, han=ngay(-9))
	thu("PT-11-LON", "KH-N11", ngay(16), 1234.567898)

	# ── MT ──
	for ma, t, nhom, chuoi, han in [("ST-1", "Siêu thị thử 01", "MT", "Chuỗi thử A", 30), ("ST-2", "Siêu thị thử 02", "MT", "Chuỗi thử A", 30),
			("ST-3", "Siêu thị thử 03", "MT", "Chuỗi thử B", 0), ("ST-4", "Siêu thị thử 04", "MT", "Chuỗi thử A", 30), ("ST-5", "Siêu thị thử 05", "MT con", None, 0)]:
		khach(ma, t, nhom, chuoi, han, han_muc={"ST-1": 205, "ST-4": 5}.get(ma, 0))
	for k in range(12):
		ban(f"HD-S1-{k:02d}", "ST-1", "MT", ngay(9 * k + 2), 15 + k * 1.1)
	ban("HD-S1-TRA", "ST-1", "MT", ngay(20), -3, tra=1, goc="HD-S1-03")
	ban("HD-S2-1", "ST-2", "MT", ngay(80), 55)
	ban("HD-S2-2", "ST-2", "MT", ngay(10), 21)
	ban("HD-S3-1", "ST-3", "MT", ngay(35), 38)
	ban("HD-S4-1", "ST-4", "MT", ngay(60), 12)
	ban("HD-S5-1", "ST-5", "MT con", ngay(75), 29, han=ngay(45))
	gl(ngay(15), "131 - HGC", "Customer", "ST-1", credit=40, so="JV-S1")
	if mt:
		phieu = insert("MT Payment Advice", company=C, chain="Chuỗi thử A", customer="ST-1", payment_date=ngay(15), status="Nháp")
		for hd, tien in (("HD-S1-11", 20), ("HD-S1-10", 26), ("HD-S2-1", 25), ("HD-S4-1", 12)):
			insert("MT Payment Advice Line", parent=phieu, parenttype="MT Payment Advice", parentfield="lines", sales_invoice=hd, row_kind="Thanh toán",
				match_confidence="Chắc chắn", total_amount=tien * M)
	else:
		drop_doctype("MT Payment Advice Line")

	# ── Du lịch, Showroom, Khác, trả trước, không nợ ──
	khach("LH-1", "Lữ hành thử 01", "Du lịch")
	khach(MA_LA, "Lữ hành thử 02", "Du lịch")
	khach("LH-3", TEN_HTML, "Du lịch")
	khach("SR-1", "Showroom thử 01", "Showroom")
	khach("KL-1", "Khách bịa 1", "Khách lẻ")
	khach("TT-1", "Khách bịa 2", "Khách lẻ")
	khach("TT-2", "Khách bịa 3", "NPP", ngung=1)
	khach("TT-3", "Khách bịa 4", "Du lịch")
	khach("TT-4", "Khách bịa 5", "Khách lẻ")
	khach("KH-0", "Khách bịa 6", "NPP")
	ban("HD-LH1", "LH-1", "Du lịch", ngay(70), 16.5, han=ngay(40))
	ban("HD-LH2", MA_LA, "Du lịch", ngay(5), 14, han=ngay(-10))
	ban("HD-LH3", "LH-3", "Du lịch", ngay(130), 11, han=ngay(100))
	ban("HD-SR1", "SR-1", "Showroom", ngay(3), 6, han=ngay(-27))
	ban("HD-KL1", "KL-1", "Khách lẻ", ngay(33), 4.5, han=ngay(3))
	for so, ma, tien in (("PT-TT1", "TT-1", 21), ("PT-TT2", "TT-2", 8.4), ("PT-TT3", "TT-3", 3.3)):
		thu(so, ma, ngay(14), tien, chua_gan=tien)
	gl(ngay(14), "131 - HGC", "Customer", "TT-4", credit=0.4 / M, so="JV-LE")   # lệch 0,4 đồng
	ban("HD-0", "KH-0", "NPP", ngay(90), 13, han=ngay(60))
	thu("PT-0", "KH-0", ngay(50), 13)

	# ── Nhà cung cấp ──
	for i in range(13):
		ma = f"NCC-{i:02d}" if i else "NCC-0"
		if i != 3:
			insert("Supplier", name=ma, supplier_name={5: f"{TEN_DAI} (nhà cung cấp)"}.get(i, f"Nhà cung cấp thử {i:02d}"), disabled=int(i == 4))
		if i in (0, 2, 6):
			continue
		mua(f"HM-{i:02d}-1", ma, ngay(15 + i * 9), 30 + i * 4.5, han=ngay(i * 9 - 15))
		mua(f"HM-{i:02d}-2", ma, ngay(i), 12 + i, han=ngay(i - 30))
		chi(f"PC-{i:02d}", ma, ngay(i), 5 + i, tro=f"HM-{i:02d}-1")
	chi("PC-01-TRUOC", "NCC-01", ngay(50), 90)
	mua("HM-01-TRA", "NCC-01", ngay(18), -6.5, tra=1)
	mua("HM-01-3", "NCC-01", ngay(2), 77)
	chi("PC-02-TRUOC", "NCC-02", ngay(22), 34)
	gl(ngay(65), "331 - HGC", "Supplier", "NCC-06", credit=19, so="JV-NCC6")
	for ma in ("NCC-13", "NCC-14"):
		insert("Supplier", name=ma, supplier_name=f"Nhà cung cấp thử {ma[-2:]}")
	mua("HM-13-1", "NCC-13", ngay(40), 60, han=ngay(10))
	chi("PC-13-TRUOC", "NCC-13", ngay(75), 60, sau="HM-13-1")
	mua("HM-13-2", "NCC-13", ngay(37), 25, han=ngay(7))
	chi("PC-14-DON", "NCC-14", ngay(12), 15, don="DM-14")
	mua("HM-14", "NCC-14", ngay(9), 32, han=ngay(-21))
	chi("PT-14-HOAN", "NCC-14", ngay(3), -8)
	mua("HM-0", "NCC-0", ngay(66), 10, han=ngay(36))
	chi("PC-0", "NCC-0", ngay(30), 10, tro="HM-0")
	for hoa_don, nguoi in (("Sales Invoice", "customer"), ("Purchase Invoice", "supplier")):   # tên trên hoá đơn là tên của khách, của nhà cung cấp
		frappe.db.sql(f"UPDATE `tab{hoa_don}` h JOIN `tab{nguoi.title()}` n ON n.name = h.{nguoi} SET h.{nguoi}_name = n.{nguoi}_name")
	# ── Quỹ ──
	gl(ngay(26), "1111 - HGC", debit=100)
	gl(ngay(24), "1121 - HGC", debit=500)


if __name__ == "__main__":
	seed(mt=sys.argv[1:] != ["khong_mt"])
	from bc.api import cn
	d, p = cn.get_receivables(refresh=1, detail=1), cn.get_payables(refresh=1, detail=1)
	frappe.db.commit()
	print(len(d["customers"]), "khách đang nợ;", len(d["advances"]), "trả trước;", len(p["suppliers"]), "nhà cung cấp;",
		{c["key"]: c["customers"] for c in d["channels"]}, len(d["chains"]["rows"]) if d["chains"] else "không", "chuỗi")

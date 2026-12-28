"""Công nợ của TỪNG khách, TỪNG nhà cung cấp ở máy chủ: bốn method của bc.api.cn_ct và detail=1 của bc.api.cn, trên MariaDB + code ketoan THẬT
cho khách siêu thị.

Số kỳ vọng TÍNH TAY, ghi thẳng ở đây, đơn vị triệu đồng. Hôm nay 27/10/2026; hoá đơn trống hạn thì hạn = ngày hoá đơn + 20 (invoice_due_days);
tuổi nợ 30 / 60 / 90. Mọi tên đều bịa. Dựng bảng một lần, cả bộ dùng chung một thế giới (the_gioi); phần nào đổi dữ liệu, cài đặt thì tự trả lại.

A danh sách từng khách; B trang một khách; C nhà cung cấp: danh sách và trang, tiền chi trước rồi mới đối trừ, ngoại tệ, làm tròn; D hai sổ chi tiết; E mã và ngày gửi lên; F cài đặt khác của Kế
toán; G bảng kê chuỗi hỏng hoặc không có; H quyền; I cache; K tiền lẻ; L bằng nhau thì xếp theo mã; O siêu thị: sổ cái và bảng kê lệch nhau;
M thế giới thứ hai (seed_ui_cn.py): trang, sổ, danh sách khớp nhau ở mọi người; N siêu thị chuyển sang sổ cái mà mọi phần khác như bản cũ, hợp đồng
của mọi bản trả về đã gọi trong cả bộ.
"""
import contextlib
import functools
import hashlib
import json
import random
import re
import subprocess
import types
from datetime import date

from paths import HERE
from seed import Check, bc_settings, insert, reset, single

import frappe
from frappe import utils


def flt(v, precision=None):
	"""flt của Frappe v16. Bản của bộ giả là float(v or 0): đổi -0.0 thành 0 nên che mất chỗ app trả -0.0."""
	try:
		so = float(v.replace(",", "") if isinstance(v, str) else v)
	except (TypeError, ValueError):
		return 0.0
	return so if precision is None else round(so, precision)


utils.flt = flt  # trước khi nạp code của app

import seed_ui_cn  # noqa: E402
from bc.api import cn, cn_ct  # noqa: E402
from ketoan.api import mt_debt  # noqa: E402

M, C, C2 = 1_000_000, "HGC", "KHAC"
THU, THU2, TRA, TRA2, TK_KHAC = "131 - HGC", "1312 - HGC", "331 - HGC", "3312 - HGC", "1388 - HGC"
HDB, HDM, PHIEU = "Sales Invoice", "Purchase Invoice", "Payment Entry"
O = ("current", "b1", "b2", "b3", "over", "unknown")
NHAN = {"npp": "NPP", "mt": "MT", "dulich": "Du lịch", "showroom": "Showroom", "khac": "Khác"}
MA_LA = "KH-'\"%/\\&+#"
CAM = "CHỮ KHÔNG ĐƯỢC TRẢ RA"  # nằm sẵn ở mọi ô diễn giải, người lập, số hoá đơn của bên bán, tên khách ghi trên hoá đơn
XEM, LA = "viewer@example.com", "nguoi-la@example.com"
HOM_NAY = date(2026, 10, 27)
KHONG_KHACH, KHONG_NCC = ("ValidationError", "Không tìm thấy khách này."), ("ValidationError", "Không tìm thấy nhà cung cấp này.")
BANG = ("GL Entry", "Account", "Customer", "Customer Group", "Customer Credit Limit", "Supplier", HDB, HDM, PHIEU, "MT Payment Advice",
	"MT Payment Advice Line", "BC Tet Date", "Payment Ledger Entry", "Payment Entry Reference", "Journal Entry Account")

# cn.py khi nợ siêu thị còn tính theo bảng kê của chuỗi (git rev-parse bd4233d:bc/api/cn.py), đọc thẳng từ git. Bản sao nông không còn lịch sử tới đó
# thì chỉ còn get_payables so được, với mã ghi sẵn: sha1 của chữ JSON mà bản cũ trả ở the_gioi().
BLOB_CU = "7ac9e7544b51da5ecd1915ad30827e54119164af"
MA_CU = "e786617ea42789761cd204caa825962be11d2007"


# ═══════════════════════════════════════════════════════════════════════════
# Dựng dữ liệu
# ═══════════════════════════════════════════════════════════════════════════
def ghi(phieu, ngay, ai, *dong, loai="Journal Entry", gio="08:00", sau=None, **o):
	"""Một chứng từ trên sổ cái. dong: (nợ, có[, chứng từ được trả, loại của nó]), mỗi bộ một dòng; o: ô khác của GL Entry.

	Kèm dòng Payment Ledger Entry như ERPNext ghi. sau: {hoá đơn mua: tiền} được đối trừ SAU khi ghi sổ, chỉ có ở bảng này, sổ cái giữ nguyên."""
	for no, co, *cho in dong:
		d = {"voucher_type": loai, "voucher_no": phieu, "posting_date": ngay, "creation": f"{ngay} {gio}", "company": C,
			"account": THU, "party_type": "Customer", "party": ai, "debit": no * M, "credit": co * M, "is_opening": "No",
			"against_voucher": cho[0] if cho else None, "against_voucher_type": cho[1] if cho else None, **o}
		insert("GL Entry", **d)
		if d["account"] == TK_KHAC:
			continue
		phai_tra, tien = d["account"].startswith("331"), no - co
		da = [(gan if tien > 0 else -gan, hd, HDM) for hd, gan in (sau or {}).items()]   # phần đã đối trừ, rồi phần còn lại của chứng từ
		for gan, hd, loai_hd in (*da, (tien - sum(x[0] for x in da), d["against_voucher"] or phieu, d["against_voucher_type"] or loai)):
			insert("Payment Ledger Entry", **{k: d[k] for k in ("voucher_type", "voucher_no", "posting_date", "company", "account", "party_type", "party")},
				account_type="Payable" if phai_tra else "Receivable", amount=(-gan if phai_tra else gan) * M, delinked=d.get("is_cancelled", 0),
				against_voucher_no=hd, against_voucher_type=loai_hd)


ghi_ncc = functools.partial(ghi, party_type="Supplier", account=TRA)


def ban(hd, ngay, ai, tien, han=None, thu_ngay=0, gio="08:00", **o):
	"""Hoá đơn bán đã ghi sổ; tien âm: hàng trả lại; thu_ngay: khách trả ngay trên hoá đơn."""
	insert(HDB, **{"name": hd, "docstatus": 1, "company": C, "customer": ai, "customer_name": CAM, "posting_date": ngay, "due_date": han,
		"grand_total": tien * M, "base_grand_total": tien * M, "is_return": int(tien < 0), "is_opening": "No", "creation": f"{ngay} {gio}", **o})
	ghi(hd, ngay, ai, (max(tien, 0), max(-tien, 0)), *([(0, thu_ngay)] if thu_ngay else []), loai=HDB, gio=gio, is_opening=o.get("is_opening", "No"))


def mua(hd, ngay, ai, tien, han=None, cho=None, tra_ngay=0, tk=TRA, **o):
	"""Hoá đơn mua đã ghi sổ; tien âm: hàng trả lại, cho: trừ vào hoá đơn nào; tra_ngay: mình trả ngay trên hoá đơn."""
	insert(HDM, **{"name": hd, "docstatus": 1, "company": C, "supplier": ai, "supplier_name": ai, "posting_date": ngay, "due_date": han,
		"grand_total": tien * M, "base_grand_total": tien * M, "outstanding_amount": tien * M, "is_return": int(tien < 0), **o})
	ghi_ncc(hd, ngay, ai, (max(-tien, 0), max(tien, 0), cho or hd, HDM), *([(tra_ngay, 0, hd, HDM)] if tra_ngay else []), loai=HDM, account=tk)


def ke(phieu, ai, *dong):
	"""Bảng kê thanh toán của chuỗi. dong: (hoá đơn, loại dòng, tiền[, độ chắc])."""
	insert("MT Payment Advice", name=phieu, company=C, chain="Chuỗi thử A", customer=ai, payment_date="2026-10-15", status="Nháp")
	for hd, loai, tien, *chac in dong:
		insert("MT Payment Advice Line", parent=phieu, parenttype="MT Payment Advice", parentfield="lines", sales_invoice=hd, row_kind=loai,
			match_confidence=chac[0] if chac else "Chắc chắn", total_amount=tien * M)


def cai_dat(**o):
	"""Ketoan Portal Settings; gọi không tham số là trả về cài đặt của the_gioi()."""
	single("Ketoan Portal Settings", **{"default_company": C, "mt_customer_group": "MT", "npp_customer_group": "NPP", "invoice_due_days": 20,
		"aging_bucket_1": 30, "aging_bucket_2": 60, "aging_bucket_3": 90, "dso_window_days": 365, "enable_credit_limit_alert": 1,
		"cash_bank_account_filter": "Cash and Bank", "receivable_account": None, **o})


def don_sach():
	"""Về DB trống mà không dựng lại bảng (mỗi lượt dựng mất mấy giây)."""
	for b in BANG:
		frappe.db.sql(f"DELETE FROM `tab{b}`")
	frappe.db.sql("DELETE FROM `tabSingles`")
	frappe.cache().store.clear()


@contextlib.contextmanager
def mot_lan():
	"""Gộp mọi câu ghi vào một giao dịch cho nhanh."""
	frappe.db.sql("START TRANSACTION")
	yield
	frappe.db.sql("COMMIT")


@contextlib.contextmanager
def tam():
	"""Dữ liệu thêm cho một phép thử: ra khỏi khối là mất sạch."""
	frappe.db.sql("START TRANSACTION")
	try:
		yield
	finally:
		frappe.db.sql("ROLLBACK")
		frappe.cache().store.clear()


KHACH = [  # mã, tên, nhóm, ô khác
	("KH-N1", "NPP Thử 01", "NPP", {}), ("KH-N2", "NPP Thử 02", "NPP", {}), ("KH-N3", "NPP Thử 03", "NPP", {}), ("KH-N4", "NPP Thử 04", "NPP", {}),
	("KH-N5", "NPP Thử 05", "NPP", {}), ("KH-N6", "NPP Thử 05", "NPP", {}), ("KH-N7", "NPP Thử 07", "NPP", {"disabled": 1}),
	("KH-N8", "NPP Thử 08", "NPP", {}), ("KH-N9", "NPP Thử 09", "NPP", {}), ("KH-ADV2", "Khách bịa 4", "NPP", {"disabled": 1}),
	("DL-1", "Lữ hành thử 01", "Du lịch", {}), ("KH-SR", "Khách bịa 5", "Showroom", {}), ("KH-ADV", "Khách bịa 3", "Khách lẻ", {}),
	("KH-2V", "Khách bịa 6", "Khách lẻ", {}), (MA_LA, "Khách bịa 2", "Khách lẻ", {}), ("KH-VO", None, None, {}),
	*((f"KH-LE{i}", f"Khách bịa 1{i}", "Khách lẻ", {}) for i in range(1, 8)),
	("COOP-1", "Siêu thị thử 01", "MT", {"custom_mt_chain": "Chuỗi thử A", "custom_mt_credit_days": 30}),
	("KH-S2", "Siêu thị thử 02", "MT", {"custom_mt_chain": "Chuỗi thử B"}), ("KH-S3", "Siêu thị thử 03", "MT", {}),
	("KH-S4", "Siêu thị thử 04", "MT", {"custom_mt_chain": "Chuỗi thử A"}), ("KH-S5", "Siêu thị thử 05", "MT con", {})]
NCC = [  # mã, tên, đã ngừng
	("NCC-1", "Nhà cung cấp thử 01", 0), ("NCC-2", "Nhà cung cấp thử 02", 0), ("NCC-3", "Nhà cung cấp thử 03", 0),
	("NCC-4", "Nhà cung cấp thử 04", 0), ("NCC-5", "Nhà cung cấp thử 05", 0), ("NCC-6", "Nhà cung cấp thử 06", 0), ("NCC-0", "Nhà cung cấp thử 07", 0),
	("KH-2V", "Nhà cung cấp thử 08", 0), ("NCC Đường", None, 0), ("NCC Bao bì", "NCC Bao bì", 1)]
CHO_TEN = {ten: khoa for khoa, bang in (("customer", KHACH), ("supplier", NCC)) for ma, ten, *_o in bang if ten not in (None, ma)}  # tên → khoá được mang nó


def the_gioi():
	"""Thế giới thử. Số dư ghi ở chú thích = cộng các dòng ngay dưới nó."""
	bc_settings()
	single("Global Defaults", default_company=C)
	cai_dat()
	for tk, loai, cty in ((THU, "Receivable", C), (THU2, "Receivable", C), (TRA, "Payable", C), (TRA2, "Payable", C), (TK_KHAC, "", C),
			("131 - KHAC", "Receivable", C2), ("331 - KHAC", "Payable", C2)):
		insert("Account", name=tk, account_name=tk, account_type=loai, company=cty)
	for nhom, cha in (("NPP", None), ("MT", None), ("MT con", "MT"), ("Du lịch", None), ("Showroom", None), ("Khách lẻ", None)):
		insert("Customer Group", name=nhom, customer_group_name=nhom, parent_customer_group=cha)
	for ma, ten, nhom, o in KHACH:
		insert("Customer", name=ma, customer_name=ten, customer_group=nhom, **o)
	for ma, ten, ngung in NCC:
		insert("Supplier", name=ma, supplier_name=ten, disabled=ngung)
	khach_thuong()
	sieu_thi()
	nha_cung_cap()
	for bang, o in {"GL Entry": "remarks against owner modified_by", HDB: "remarks owner po_no contact_display", HDM: "remarks owner bill_no",
			PHIEU: "remarks owner reference_no", "Customer": "owner modified_by", "Supplier": "owner modified_by"}.items():
		frappe.db.sql(f"UPDATE `tab{bang}` SET " + ", ".join(f"`{x}` = %(x)s" for x in o.split()), {"x": CAM})


def khach_thuong():
	# KH-N1 = 100: đủ sáu loại chứng từ
	ghi("JV-N1-DAU", "2026-03-01", "KH-N1", (30, 0), is_opening="Yes")
	ban("HD-N1-1", "2026-05-10", "KH-N1", 100, "2026-06-09")
	ghi("PT-N1-1", "2026-06-15", "KH-N1", (0, 40), (0, 20), loai=PHIEU)                   # một phiếu hai dòng (gắn hai hoá đơn) vẫn là một chứng từ
	ban("HD-N1-2", "2026-07-20", "KH-N1", 50, "2026-07-20", thu_ngay=50)
	ban("TH-N1-1", "2026-08-05", "KH-N1", -8, return_against="HD-N1-1", gio="09:00")
	ghi("PC-N1-1", "2026-08-05", "KH-N1", (5, 0), loai=PHIEU, gio="15:00")                # trả lại tiền khách, cùng ngày mà nhập sau phiếu trả hàng
	ghi("JV-N1-QUA", "2026-09-01", "KH-N1", (12, 0), (0, 12))                             # chuyển qua chuyển lại: nợ không đổi
	ghi("JV-N1-CHENH", "2026-09-02", "KH-N1", (9, 0), (0, 4))
	ghi("JV-N1-GIAM", "2026-09-03", "KH-N1", (1, 0), (0, 3))
	ghi("PT-N1-2", "2026-09-10", "KH-N1", (20, 0), (0, 35), loai=PHIEU)
	ban("HD-N1-3", "2026-10-01", "KH-N1", 40, "2026-10-31")
	ghi("PT-N1-3", "2026-10-20", "KH-N1", (7, 0), (0, 7), loai=PHIEU)
	ban("HD-N1-4", "2026-10-27", "KH-N1", 11)
	ghi("PT-N1-4", "2026-11-05", "KH-N1", (0, 6), loai=PHIEU)                             # ghi ngày sau hôm nay cũng nằm trong số dư
	# … và những thứ không được tính cho KH-N1
	ghi("JV-N1-HUY", "2026-09-05", "KH-N1", (999, 0), is_cancelled=1)
	ghi("JV-N1-CTY", "2026-09-05", "KH-N1", (888, 0), account="131 - KHAC", company=C2)
	ghi("JV-N1-TK", "2026-09-05", "KH-N1", (777, 0), account=TK_KHAC)
	ghi("JV-N1-NV", "2026-09-05", "KH-N1", (666, 0), party_type="Employee")
	for hd, tien, o in (("HD-N1-NHAP", 500, {"docstatus": 0}), ("HD-N1-HUY", 500, {"docstatus": 2}), ("HD-N1-CTY", 500, {"company": C2}),
			("HD-N1-0", 0, {}), ("HD-N1-TRA", 500, {"is_return": 1})):
		insert(HDB, **{"name": hd, "docstatus": 1, "company": C, "customer": "KH-N1", "posting_date": "2026-10-26", "due_date": "2026-12-31",
			"grand_total": tien * M, "base_grand_total": tien * M, **o})
	# KH-N2 = 1023: mười hoá đơn 1, 2, 4 … 512 chưa trả đồng nào, nhìn số ở một ô là biết hoá đơn nào rơi vào đó. Quá hạn −1, 0, 1, 6 (trống hạn:
	# 01/10 + 20 = 21/10), 30, 31, 60, 61, 90, 91 ngày
	for i, (ngay, han) in enumerate((("2026-07-01", "2026-10-28"), ("2026-07-02", "2026-10-27"), ("2026-07-03", "2026-10-26"), ("2026-10-01", None),
			("2026-07-05", "2026-09-27"), ("2026-07-06", "2026-09-26"), ("2026-07-07", "2026-08-28"), ("2026-07-08", "2026-08-27"),
			("2026-07-09", "2026-07-29"), ("2026-07-10", "2026-07-28"))):
		ban(f"HD-N2-{i}", ngay, "KH-N2", 2 ** i, han)
	ghi("JV-N3-DAU", "2026-01-15", "KH-N3", (41, 0), is_opening="Yes")
	ghi("JV-N3-DAU", "2026-01-15", "KH-N3", (7, 0), is_opening=None)                      # dòng nhập từ hệ thống cũ bỏ trống ô này
	# KH-N4 = 25 + 40 + 30 + 10 + 6 − 12 − 45 = 54
	ghi("JV-N4-DAU", "2026-02-01", "KH-N4", (25, 0), is_opening="Yes")
	ban("HD-N4-1", "2026-04-01", "KH-N4", 40, "2026-05-01")
	ban("HD-N4-2", "2026-08-20", "KH-N4", 30, "2026-09-19", creation="2026-08-31 07:00")  # ghi lùi ngày: nhập sau cùng
	ban("HD-N4-3", "2026-08-30", "KH-N4", 10, "2026-09-19", gio="08:00")
	ban("HD-N4-4", "2026-08-30", "KH-N4", 6, "2026-09-19", gio="10:00")
	ban("TH-N4-1", "2026-09-10", "KH-N4", -12, return_against="HD-N4-1")
	ghi("PT-N4-1", "2026-09-20", "KH-N4", (0, 45), loai=PHIEU)
	ban("HD-N5-1", "2026-10-11", "KH-N5", 61, "2026-11-10")
	ghi("JV-N5-HUY", "2026-09-05", "KH-N5", (999, 0), is_cancelled=1)                     # tính nhầm thì vượt hạn mức 500
	ban("HD-N6-1", "2026-09-01", "KH-N6", 61, "2026-10-01")
	ban("HD-N7-1", "2026-09-20", "KH-N7", 7, "2026-10-20")
	ban("HD-N8-1", "2026-08-01", "KH-N8", 9, "2026-08-31")
	ghi("PT-N8-1", "2026-09-01", "KH-N8", (0, 9), loai=PHIEU)
	# KH-N9 = 50 + 30 + 2 − 2 − 4 + 4 − 20 = 60
	ghi("JV-N9-DAU", "2026-01-01", "KH-N9", (50, 0), is_opening="Yes")
	ban("HD-N9-1", "2026-08-02", "KH-N9", 30, "2026-09-01")
	ghi("JV-N9-A", "2026-09-15", "KH-N9", (2, 0))                                         # A và B cùng ngày, cùng giờ nhập
	ghi("JV-N9-B", "2026-09-15", "KH-N9", (0, 2))
	ghi("JV-N9-C", "2026-09-16", "KH-N9", (3, 0), gio="07:00")                            # C có dòng nhập trước và dòng nhập sau D: tính theo dòng sau
	ghi("JV-N9-D", "2026-09-16", "KH-N9", (0, 4), gio="09:00")
	ghi("JV-N9-C", "2026-09-16", "KH-N9", (1, 0), gio="11:00")
	ghi("PT-N9-1", "2026-09-30", "KH-N9", (0, 20), loai=PHIEU)
	ban("HD-DL1-1", "2026-06-15", "DL-1", 20, "2026-07-15", grand_total=1 * M)            # hoá đơn ngoại tệ: 20 triệu đồng là base_grand_total
	ghi("JV-DL1-1", "2026-07-01", "DL-1", (5, 0), account=THU2)                           # nợ nằm trên hai tài khoản phải thu
	ban("HD-2V-DAU", "2026-01-10", "KH-2V", 4, "2026-10-27", is_opening="Yes")            # nợ đầu kỳ nhập bằng hoá đơn
	ban("HD-VO-1", "2026-10-06", "KH-VO", 3)
	ban("HD-LA-1", "2026-10-12", MA_LA, 2, "2026-11-01")
	ghi("JV-XOA-1", "2026-09-01", "KH-XOA", (17, 0))                                      # khách đã xoá, sổ cái còn
	for ai, tien in (("KH-ADV", 10), ("KH-ADV2", 10), ("KH-SR", 2)):
		ghi(f"PT-{ai}", "2026-10-01", ai, (0, tien), loai=PHIEU)
	for i, le in ((1, 0.4), (2, -0.4), (3, 0.5), (5, -0.5), (6, -0.514)):                 # số dư dưới, đúng, trên nửa ĐỒNG
		ghi(f"JV-LE{i}", "2026-10-02", f"KH-LE{i}", (max(le, 0) / M, max(-le, 0) / M))
	ban("HD-LE4-1", "2026-10-02", "KH-LE4", 100, "2026-11-01")                            # khách trả thiếu 0,514 đồng
	ghi("PT-LE4-1", "2026-10-05", "KH-LE4", (0, 100 - 0.514 / M), loai=PHIEU)
	for i, (no, co) in enumerate(((0.3, 0), (0, 0.1), (0, 0.2))):                         # hết nợ; cộng bằng số thực thì còn −0,00…05 đồng
		ghi(f"JV-LE7-{i}", "2026-10-02", "KH-LE7", (no / M, co / M))
	for ten, ai, tien, o in (("PT-N1-4", "KH-N1", 4, {}), ("PT-N1-2", "KH-N1", 3, {}), ("PT-KH-ADV", "KH-ADV", 10, {}), ("PT-LE", "KH-LE6", 0.514 / M, {}),
			("PT-NHAP", "KH-N1", 100, {"docstatus": 0}), ("PT-HUY", "KH-N1", 200, {"docstatus": 2}), ("PT-CTY", "KH-N1", 400, {"company": C2}),
			("PT-AM", "KH-N1", -1, {}), ("PC-2V", "KH-2V", 800, {"party_type": "Supplier", "payment_type": "Pay"})):
		insert(PHIEU, **{"name": ten, "docstatus": 1, "company": C, "payment_type": "Receive", "party_type": "Customer", "party": ai,
			"unallocated_amount": tien * M, **o})
	for ai, han_muc, o in (("KH-N1", 99, {}), ("KH-N1", 1, {"company": C2}), ("KH-N2", 1023, {}), ("KH-N3", 0, {}), ("KH-N4", 1, {"company": C2}),
			("KH-N5", 500, {}), ("KH-N6", 1, {"parenttype": "Customer Group"}), ("COOP-1", 62, {}), ("KH-S4", 10, {})):
		insert("Customer Credit Limit", **{"parent": ai, "parenttype": "Customer", "parentfield": "credit_limits", "company": C, "credit_limit": han_muc * M, **o})


def sieu_thi():
	# COOP-1, hạn khai 30 ngày. Bảng kê: 30 + 15 + 6 + 10 = 61; sổ cái: 50 + 18 − 3 + 9 + 10 + 22 + 4 − 45 = 65
	ban("HD-S1-1", "2026-08-15", "COOP-1", 50)
	ban("HD-S1-2", "2026-09-27", "COOP-1", 18)
	ban("TH-S1-2", "2026-10-02", "COOP-1", -3, return_against="HD-S1-2")
	ban("HD-S1-3", "2026-09-26", "COOP-1", 9)
	ban("HD-S1-4", "2026-10-10", "COOP-1", 10)
	ban("HD-S1-5", "2026-07-01", "COOP-1", 22)
	ban("HD-S1-7", "2026-10-30", "COOP-1", 4)                                             # ghi ngày sau hôm nay: bảng kê chưa tính, sổ cái có
	ghi("JV-S1", "2026-10-15", "COOP-1", (0, 45))                                         # chuỗi trả gộp một dòng, không gắn hoá đơn
	# KH-S2, chưa khai số ngày hạn: hạn trên hoá đơn, trống hoặc bằng ngày hoá đơn là chưa rõ
	ban("HD-S2-1", "2026-09-01", "KH-S2", 21, "2026-10-01")
	ban("HD-S2-2", "2026-09-05", "KH-S2", 13, "2026-09-05")
	ban("HD-S2-3", "2026-09-06", "KH-S2", 17)
	ban("HD-S3-1", "2026-10-03", "KH-S3", 7)                                              # bảng kê còn nợ 7, sổ cái đang trả trước 3
	ghi("JV-S3", "2026-10-15", "KH-S3", (0, 10))
	ban("HD-S4-1", "2026-09-20", "KH-S4", 12)                                             # bảng kê đã trả hết, sổ cái còn 12
	ban("HD-S5-1", "2026-08-13", "KH-S5", 29, "2026-09-12")
	ke("BK-1", "COOP-1", ("HD-S1-1", "Thanh toán", 20), ("HD-S1-3", "Thanh toán", 5), ("HD-S1-3", "Ghi giảm", 2), ("HD-S1-4", "Thanh toán", 5, "Cần review"),
		("HD-S1-5", "Thanh toán", 22))
	ke("BK-2", "KH-S4", ("HD-S4-1", "Thanh toán", 12))


def nha_cung_cap():
	# NCC-1 = 103: đủ sáu loại chứng từ
	ghi_ncc("JV-C1-DAU", "2026-02-01", "NCC-1", (0, 20), is_opening="Yes")
	mua("HM-C1-1", "2026-06-01", "NCC-1", 80, "2026-07-01")
	ghi_ncc("PC-C1-1", "2026-07-05", "NCC-1", (50, 0, "HM-C1-1", HDM), loai=PHIEU)
	mua("HM-C1-2", "2026-09-15", "NCC-1", 40, "2026-10-26")
	mua("HT-C1-1", "2026-10-01", "NCC-1", -6, cho="HM-C1-2")
	mua("HM-C1-3", "2026-10-05", "NCC-1", 25, grand_total=1 * M)                          # hoá đơn ngoại tệ, trống hạn
	mua("HT-C1-2", "2026-10-10", "NCC-1", -9)
	ghi_ncc("PC-C1-2", "2026-10-12", "NCC-1", (15, 0), loai=PHIEU)                        # trả trước, chưa gắn hoá đơn nào …
	ghi_ncc("PT-C1-1", "2026-10-13", "NCC-1", (0, 4, "PC-C1-2", PHIEU), loai=PHIEU)       # … rồi nhận lại 4
	ghi_ncc("JV-C1-1", "2026-10-14", "NCC-1", (3, 0), (0, 5))
	ghi_ncc("JV-C1-2", "2026-10-15", "NCC-1", (7, 0, "HM-C1-3", HDM), (0, 7, "HM-C1-1", HDM))   # chuyển 7 từ hoá đơn này sang hoá đơn kia
	mua("HM-C1-4", "2026-10-16", "NCC-1", 33, "2026-11-15", tra_ngay=33)
	mua("HM-C1-5", "2026-11-03", "NCC-1", 12, "2026-11-05")
	ghi_ncc("JV-C1-HUY", "2026-09-05", "NCC-1", (0, 999), is_cancelled=1)
	ghi_ncc("JV-C1-CTY", "2026-09-05", "NCC-1", (0, 888), account="331 - KHAC", company=C2)
	ghi_ncc("JV-C1-TK", "2026-09-05", "NCC-1", (0, 777), account=TK_KHAC)
	ghi_ncc("JV-C1-NV", "2026-09-05", "NCC-1", (0, 666), party_type="Employee")
	ghi_ncc("PC-C2-1", "2026-10-05", "NCC-2", (34, 0), loai=PHIEU)
	ghi_ncc("PC-C3-1", "2026-05-01", "NCC-3", (5, 0), loai=PHIEU)
	mua("HM-C3-1", "2026-09-20", "NCC-3", 8, "2026-10-20")
	ghi_ncc("PC-C3-2", "2026-09-20", "NCC-3", (3, 0, "HM-C3-2", HDM), loai=PHIEU)         # trả trước cả ngày hoá đơn, sau mới gắn vào hoá đơn
	mua("HM-C3-2", "2026-10-10", "NCC-3", 7)
	mua("HM-C4-2", "2026-08-18", "NCC-4", 5, "2026-09-17", tk=TRA2)                       # hai tài khoản phải trả; hai hoá đơn cùng tuổi nợ
	mua("HM-C4-1", "2026-08-18", "NCC-4", 6, "2026-09-17")
	ghi_ncc("JV-CHUNG", "2026-10-02", "NCC-4", (0, 3))                                    # một bút toán của hai nhà cung cấp
	ghi_ncc("JV-CHUNG", "2026-10-02", "NCC-5", (3, 0))
	mua("HM-C0-1", "2026-08-01", "NCC-0", 6, "2026-08-31")
	ghi_ncc("PC-C0-1", "2026-09-01", "NCC-0", (6, 0, "HM-C0-1", HDM), loai=PHIEU)
	mua("HM-DUONG", "2026-09-01", "NCC Đường", 30, "2026-10-01")
	mua("HM-BAOBI", "2026-10-06", "NCC Bao bì", 29, "2026-11-05")
	# NCC-6 = −3, bằng NCC-5. Đừng để hai số DƯƠNG bằng nhau: ap.top của bản cũ không nói rõ thứ tự, mỗi lượt chạy một khác
	ghi_ncc("PC-C6-1", "2026-10-20", "NCC-6", (3, 0), loai=PHIEU)
	ghi_ncc("JV-2V-C", "2026-10-27", "KH-2V", (0, 9))                                     # cùng mã với một khách
	ghi_ncc("JV-XOA-C", "2026-08-23", "NCC-XOA", (0, 19))                                 # nhà cung cấp đã xoá, sổ cái còn
	ghi_ncc("PC-XOA-1", "2026-09-01", "NCC-XOA", (2, 0, "JV-XOA-C", "Journal Entry"), loai=PHIEU)
	# Từ đây chỉ phần có từ trước của get_payables đọc tới (ap.due, ap.top, quỹ): để so từng byte với bản cũ còn có cái mà so
	for hd, ghi_so, han, con in (("HM-NHAP", 0, "2026-05-02", 500), ("HM-HUY", 2, "2026-11-04", 500), ("HM-XONG-1", 1, "2026-05-02", 0),
			("HM-XONG-2", 1, "2026-11-04", 0)):
		insert(HDM, name=hd, docstatus=ghi_so, company=C, supplier="NCC-1", supplier_name="NCC-1", posting_date="2026-05-01", due_date=han,
			outstanding_amount=con * M)
	for tk, ten, loai, so in (("1111 - HGC", "Tiền mặt 1", "Cash", 5_000_000.101), ("1112 - HGC", "Tiền mặt 2", "Cash", 200_000.202),
			("1121 - HGC", "Tiền gửi 1", "Bank", 7_000_000.301), ("1122 - HGC", "Tiền gửi 2", "Bank", -3_000_000.1), ("1123 - HGC", None, "Bank", 0.4)):
		insert("Account", name=tk, account_name=ten, account_type=loai, company=C)
		ghi("JV-QUY", "2026-10-01", None, (max(so, 0) / M, max(-so, 0) / M), account=tk, party_type=None)
	ghi("JV-QUY-HUY", "2026-10-01", None, (999, 0), account="1111 - HGC", party_type=None, is_cancelled=1)
	ghi("JV-QUY-SAU", "2026-10-28", None, (999, 0), account="1111 - HGC", party_type=None)


# ═══════════════════════════════════════════════════════════════════════════
# Gọi method, soát mọi bản trả về
# ═══════════════════════════════════════════════════════════════════════════
TUOI = dict.fromkeys(O, float)
META = {"as_of": str, "buckets": [{"key": str, "label": str}]}
HO_SO = {"customer_id": str, "customer": str, "channel_label": str, "chain": (str, None), "closed": bool}
HOA_DON = {"name": str, "posting_date": str, "due_date": (str, None), "days": (int, None), "total": float, "owed": float}
CAO_HON = "Sổ cái cao hơn bảng kê"
DONG_CAO = {"name": CAO_HON, "posting_date": None, "due_date": None, "days": None, "total": None, "owed": float, "paid": float, "returned": float,
	"ledger_only": bool}   # dòng cuối ở trang của siêu thị: phần nợ không nằm ở hoá đơn nào chuỗi còn nợ
CHUOI = {"chain": str, "receivable": float, "overdue": float, "unknown": float, "above": float, "advance": float, "balance": float, "statement": float,
	"statement_overdue": float}
THEO_CHUOI = {"rows": [CHUOI], "pending_review": float, "orphan_return_count": int, "orphan_return_amount": float, "einv_known": bool}
TRANG_KHACH = {"profile": HO_SO, "receivable": float, "advance": float, "overdue": float, "unknown": float, "unallocated": float, "gl_balance": float,
	"max_days": int, "credit_limit": (float, None), "over_limit": bool, "buckets": TUOI}
DANG = {  # hợp đồng (docstring của từng method): dict = đủ và chỉ những khoá này, bộ = một trong các dạng, chữ = đúng chữ đó
	"get_receivables": {"meta": dict, "kpis": dict, "channels": list, "top_overdue": list,
		"chains": (None, THEO_CHUOI, {**THEO_CHUOI, "rows": [{**CHUOI, "einv_pending": float}]}),
		"customers": [{"customer_id": str, "customer": str, "channel": str, "chain": (str, None), "closed": bool, "receivable": float, "overdue": float,
			"max_days": int, "buckets": TUOI, "credit_limit": (float, None), "over_limit": bool, "basis": "gl"}],
		"advances": [{"customer_id": str, "customer": str, "channel": str, "chain": (str, None), "closed": bool, "amount": float}],
		"ledger": {"balance": float, "later": float, "no_customer": float, "accounts": [{"account": str, "balance": float, "counted": bool}]}},
	"get_payables": {"meta": dict, "ap": dict, "cash": dict,
		"suppliers": [{"supplier_id": str, "supplier": str, "closed": bool, "outstanding": float, "overdue": float, "max_days": int, "buckets": TUOI}]},
	"get_customer": ({**TRANG_KHACH, "meta": {**META, "due_days": int, "basis": "gl", "mt_error": bool}, "bills": [HOA_DON]},
		{**TRANG_KHACH, "gl_later": float, "statement": float, "statement_overdue": float, "statement_open": float, "above": float,
			"meta": {**META, "due_days": int, "basis": "statement", "mt_error": bool}, "bills": [({**HOA_DON, "paid": float, "returned": float}, DONG_CAO)]}),
	"get_supplier": {"meta": META, "profile": {"supplier_id": str, "supplier": str, "closed": bool}, "outstanding": float, "overdue": float, "max_days": int,
		"buckets": TUOI, "docs": [{"voucher": str, "kind": ("invoice", "advance", "refund", "entry"), "date": str, "due_date": (str, None), "days": int,
			"total": (float, None), "owed": float}]},
	"so": {"from_date": (str, None), "to_date": (str, None), "opening": float, "debit": float, "credit": float, "closing": float,
		"rows": [{"date": str, "kind": ("opening", "invoice", "return", "payment", "refund", "entry"), "voucher": str, "debit": float, "credit": float,
			"balance": float}], "more": (None, {"count": int, "balance": float})},
}
DANG["get_customer_ledger"] = DANG["get_supplier_ledger"] = DANG.pop("so")
XAU, LUOT = [], dict.fromkeys(DANG, 0)


def sai_dang(v, d, o=""):
	"""Chỗ đầu tiên v không đúng dạng d; '' nếu đúng."""
	if isinstance(d, dict):
		if not isinstance(v, dict) or set(v) != set(d):
			return f"{o}: khoá {sorted(set(v) ^ set(d)) if isinstance(v, dict) else v!r}"
		return next((s for k in d if (s := sai_dang(v[k], d[k], f"{o}.{k}"))), "")
	if isinstance(d, list):
		return next((s for i, x in enumerate(v) if (s := sai_dang(x, d[0], f"{o}[{i}]"))), "") if isinstance(v, list) else f"{o}: {v!r}"
	if isinstance(d, tuple):
		return min((sai_dang(v, x, o) for x in d), key=len)
	if d is float and type(v) is float and v != round(v, 2):
		return f"{o}: {v!r} chưa làm tròn tới xu"
	return "" if (v == d if d is None or isinstance(d, str) else type(v) is d or (d is float and type(v) is int)) else f"{o}: {v!r}"


def moi_chu(v, khoa=""):
	"""Mọi (khoá, chữ) nằm trong một bản trả về."""
	if isinstance(v, (dict, list)):
		for k, x in v.items() if isinstance(v, dict) else ((khoa, x) for x in v):
			yield from moi_chu(x, k)
	elif isinstance(v, str):
		yield khoa, v


def goi(ham, *a, **k):
	"""Gọi một method (mặc định refresh=1) rồi soát bản trả về; chỗ hỏng gom vào XAU, xét một lần ở cuối bộ thử."""
	d, ten = ham(*a, **{"refresh": 1, **k}), ham.__name__
	LUOT[ten] += 1
	loi = sai_dang(d, DANG[ten])
	try:
		chu = json.dumps(d, ensure_ascii=False, allow_nan=False)
		loi = loi or ("-0.0" if re.search(r"-0\.0(?![0-9])", chu) else CAM if CAM in chu else "")
	except (TypeError, ValueError) as e:
		loi = loi or repr(e)
	loi = loi or "".join(f"tên {s!r} ở khoá {o!r}" for o, s in moi_chu(d) if CHO_TEN.get(s, o) != o)
	if loi:
		XAU.append((ten, a, loi[:200]))
	return d


ds_khach, ds_ncc = functools.partial(goi, cn.get_receivables, detail=1), functools.partial(goi, cn.get_payables, detail=1)
trang, trang_ncc = functools.partial(goi, cn_ct.get_customer, v=2), functools.partial(goi, cn_ct.get_supplier)
so_khach, so_ncc = functools.partial(goi, cn_ct.get_customer_ledger), functools.partial(goi, cn_ct.get_supplier_ledger)


def loi_cua(ham, *a, **k):
	"""(lớp lỗi, câu báo) của một lời gọi phải lỗi; None nếu nó chạy trót lọt."""
	try:
		ham(*a, **k)
	except Exception as e:  # noqa: BLE001
		return type(e).__name__, str(e)


# ═══════════════════════════════════════════════════════════════════════════
# So sánh
# ═══════════════════════════════════════════════════════════════════════════
def dong(v):
	"""Triệu đồng → đồng; giữ None."""
	return None if v is None else round(v * M, 2)


def lech(a, b, o=""):
	"""Chỗ lệch đầu tiên giữa số nhận được (a) và số tính tay (b)."""
	if isinstance(a, dict) and isinstance(b, dict):
		o_, a, b = f"{o}.", {k: a.get(k, "∅") for k in {**a, **b}}, {k: b.get(k, "∅") for k in {**a, **b}}
		return next((lech(a[k], b[k], o_ + str(k)) for k in a if a[k] != b[k]), "")
	if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
		return next((lech(x, y, f"{o}[{i}]") for i, (x, y) in enumerate(zip(a, b)) if x != y), "")
	return f"{o}: nhận {str(a)[:300]} ≠ đúng ra {str(b)[:300]}" if a != b else ""


def o_tuoi(ngay):
	"""Ô tuổi nợ của một số ngày quá hạn, mốc 30 / 60 / 90."""
	return "unknown" if ngay is None else next((k for k, moc in zip(O, (0, 30, 60, 90)) if ngay <= moc), "over")


def cong_o(cac_dong):
	"""{ô tuổi nợ: tổng} của [(số ngày, tiền)]."""
	ra = dict.fromkeys(O, 0.0)
	for ngay, tien in cac_dong:
		ra[o_tuoi(ngay)] += tien
	return {k: round(v, 2) for k, v in ra.items()}


def ngay_qua(han):
	return None if han is None else (utils.FAKE_TODAY - date.fromisoformat(han)).days


def xa_nhat(hd):
	"""Quá hạn xa nhất của các hoá đơn còn nợ: bỏ tờ chỉ còn dưới 1.000 đồng, trừ khi tờ quá hạn nào cũng vậy."""
	qua = [(b["days"], b["owed"] >= 1000) for b in hd if (b["days"] or 0) > 0]
	return max((n for n, lon in qua if lon or not any(x[1] for x in qua)), default=0)


def khop_khach(d):
	"""Danh sách (detail=1) so với trang và sổ của MỌI khách có trong tabCustomer, mỗi trang tự cộng lại từ các hoá đơn của nó. Ai cũng nợ đúng số dư
	sổ cái của mình; siêu thị thì từng hoá đơn không vượt phần bảng kê ghi còn nợ, phần cao hơn nằm ở một dòng riêng."""
	sai, co, truoc = [], {r["customer_id"]: r for r in d["customers"]}, {r["customer_id"]: r for r in d["advances"]}
	for ma in frappe.get_all("Customer", pluck="name"):
		t, s, r, tt = trang(ma), so_khach(ma), co.get(ma), truoc.get(ma)
		ho_so, gl, cao = t["profile"], t["meta"]["basis"] == "gl", [b for b in t["bills"] if b["name"] == CAO_HON]
		hd = [b for b in t["bills"] if b["name"] != CAO_HON]
		no = [*((b["days"], b["owed"]) for b in t["bills"]), *([(None, t["unknown"])] if gl else [])]
		den_nay = so_khach(ma, None, str(utils.FAKE_TODAY))["closing"]
		nguoi = {"customer_id": ma, "customer": ho_so["customer"], "closed": ho_so["closed"],
			"channel": next(k for k, v in NHAN.items() if v == ho_so["channel_label"])}
		trong = dict.fromkeys(O, 0.0)
		for cho, a, b in (
				("dòng của khách ≠ trang", r, r and {**nguoi, "chain": ho_so["chain"], "basis": "gl",
					**{k: t[k] for k in ("receivable", "overdue", "max_days", "buckets", "credit_limit", "over_limit")}}),
				("dòng trả trước ≠ trang", tt, tt and {**nguoi, "chain": ho_so["chain"], "amount": t["advance"]}),
				("không có dòng mà trang còn nợ", r is None, not (t["receivable"] or t["overdue"] or t["max_days"] or t["bills"] or t["buckets"] != trong)),
				("không có dòng trả trước mà trang có", tt is None, not t["advance"]),
				("receivable ≠ Σ owed (+ unknown khi không theo bảng kê)", t["receivable"], round(sum(x[1] for x in no), 2)),
				("buckets ≠ cộng lại từ hoá đơn", t["buckets"], cong_o(no)),
				("unknown ≠ ô chưa rõ hạn", t["unknown"], t["buckets"]["unknown"]),
				("overdue ≠ bốn ô quá hạn", t["overdue"], round(sum(t["buckets"][k] for k in O[1:5]), 2)),
				("max_days ≠ hoá đơn quá hạn lâu nhất (tờ chỉ còn dưới 1.000 đồng thì không kể)", t["max_days"], xa_nhat(hd) if t["overdue"] else 0),
				("days ≠ hôm nay − hạn", [b["days"] for b in hd], [ngay_qua(b["due_date"]) for b in hd]),
				("owed ngoài (0, total]", [], [b["name"] for b in hd if not 0 < b["owed"] <= b["total"] + (0 if gl else 999.99)]),
				("dòng Sổ cái cao hơn bảng kê: một dòng, ở cuối, đúng bằng above", (cao, t["bills"][-1:]) if cao else t.get("above", 0.0),
					([{"name": CAO_HON, "posting_date": None, "due_date": None, "days": None, "total": None, "owed": t.get("above"), "paid": 0.0, "returned": 0.0,
						"ledger_only": True}], cao) if cao else 0.0),
				("dư cuối của sổ ≠ gl_balance", s["closing"], t["gl_balance"]),
				("gl_balance ≠ receivable − advance", t["gl_balance"], round(t["receivable"] - t["advance"], 2) if abs(t["gl_balance"]) > 0.5 else t["gl_balance"]),
				("gl_later ≠ dư cuối của sổ − dư đến hôm nay", t.get("gl_later"), None if gl else round(s["closing"] - den_nay, 2)),
				("siêu thị so với bảng kê", "", "" if gl else sai_bang_ke(ma, t, hd)),
				("sổ", "", so_dung(s, 1))):
			if a != b:
				sai.append((ma, cho, lech(a, b)))
	return sai


def bang_ke_cua(ma=None):
	"""Các hoá đơn chuỗi còn nợ, hỏi thẳng code ketoan: mọi ngày, cũ trước. ma: chỉ của một khách."""
	return [r for r in mt_debt._enrich(mt_debt._fetch(cn.company(), "9999-12-31"), utils.FAKE_TODAY) if ma in (None, r["customer"])]


def den_hom_nay(hd):
	return [r for r in hd if str(r["posting_date"]) <= str(utils.FAKE_TODAY)]


def tra_dan(so_du, hd):
	"""Hoá đơn nào còn nợ bao nhiêu khi sổ cái thấp hơn bảng kê: trả dần TỪNG ĐỒNG phần thiếu, lần nào cũng vào tờ cũ nhất còn khoản chuỗi báo đã trả mà
	Kế toán chưa xác nhận, hết khoản đó thì vào tờ cũ nhất còn nợ. hd: [(còn nợ, chờ xác nhận)], cũ trước, số nguyên."""
	con, cho = [x[0] for x in hd], [x[1] for x in hd]
	for _i in range(sum(con) - so_du):
		to = next((i for i, x in enumerate(cho) if x and con[i]), None)
		if to is None:
			to = next(i for i, x in enumerate(con) if x)
		else:
			cho[to] -= 1
		con[to] -= 1
	return con


def sai_bang_ke(ma, t, hd):
	"""Trang của một siêu thị so với bảng kê của chuỗi: chỗ sai đầu tiên, '' nếu đúng."""
	moi = bang_ke_cua(ma)
	nay, tong = den_hom_nay(moi), round(sum(r["remaining"] for r in moi), 2)
	con = {r["name"]: round(r["remaining"], 2) for r in moi}
	le = 0 if t["above"] else max(0.0, round(t["gl_balance"] - tong, 2))   # số lẻ dưới 1.000 đồng dồn vào tờ cũ nhất
	return next((cho for cho, dung in (
		("statement", t["statement"] == round(sum(r["remaining"] for r in nay), 2)),
		("statement_overdue", t["statement_overdue"] == round(sum(r["remaining"] for r in nay if (r["days_overdue"] or 0) > 0), 2)),
		("statement_open ≠ Σ còn nợ của mọi hoá đơn, cả hoá đơn ghi ngày sau", t["statement_open"] == tong),
		("above ≠ phần sổ cái cao hơn", abs(t["above"] - max(0.0, t["gl_balance"] - tong)) < 0.02 if t["above"] else le < 1000),
		("hoá đơn không có ở bảng kê", all(b["name"] in con for b in hd)),
		("nợ hơn bảng kê", all(b["owed"] <= con[b["name"]] + 0.01 for b in hd[:-1]) and all(b["owed"] <= con[b["name"]] + le + 0.01 for b in hd[-1:])),
		("total ≠ paid + returned + còn nợ theo bảng kê", all(round(b["total"] - b["paid"] - b["returned"], 2) == con[b["name"]] for b in hd)),
		("sổ cái đủ mà có hoá đơn không đủ nợ", t["gl_balance"] < tong or [b["name"] for b in hd] == [r["name"] for r in reversed(moi)]),
		("thứ tự hoá đơn", [b["name"] for b in hd] == [r["name"] for r in reversed(moi) if r["name"] in {b["name"] for b in hd}])) if not dung), "")


def khop_so_cai(d):
	"""Khối ledger: số dư từng tài khoản phải thu cộng lại từ từng dòng sổ cái; đi từ Phải thu qua các khoản thì về đúng số dư đó, từ số dư thì ra nợ ở ô
	DSO. Phải thu, trả trước của từng khách và phần theo chuỗi cũng cộng lại từ từng dòng."""
	k, s, khai, du, ngoai, khach = d["kpis"], d["ledger"], cn.kt("receivable_account"), {}, 0.0, {}
	loai = {r.name: r.account_type for r in frappe.get_all("Account", fields=["name", "account_type"])}
	ma_chuan = {r.name.casefold(): r.name for r in frappe.get_all("Customer", fields=["name"])}
	for r in frappe.get_all("GL Entry", filters={"is_cancelled": 0, "company": cn.company()}, fields=["account", "posting_date", "debit", "credit", "party_type", "party"]):
		no, tinh = flt(r.debit) - flt(r.credit), r.account == khai if khai else loai[r.account] == "Receivable"
		nay, ma = str(r.posting_date) <= str(utils.FAKE_TODAY), ma_chuan.get(str(r.party).casefold())
		if tinh and r.party_type == "Customer" and ma:
			x = khach.setdefault(ma, [0.0, 0.0])
			x[0] += no
			x[1] += no if nay else 0
		if nay and (loai[r.account] == "Receivable" or r.account == khai):
			du[r.account] = du.get(r.account, 0.0) + no
			ngoai += no if tinh and r.party_type != "Customer" else 0
	dung = {tk: (round(v, 2), not khai or tk == khai) for tk, v in du.items()}
	di = k["receivable"] - k["advances"] - s["later"] + s["no_customer"]
	return [x for x in (("tài khoản", lech({a["account"]: (a["balance"], a["counted"]) for a in s["accounts"]}, dung)),
		("số dư ≠ Σ tài khoản được tính", lech(s["balance"], round(sum(v for v, tinh in dung.values() if tinh), 2))),
		("phải thu của từng khách ≠ số dư sổ cái", lech({r["customer_id"]: r["receivable"] for r in d["customers"]},
			{ma: round(x[0], 2) for ma, x in khach.items() if x[0] > 0.5 + 1e-6})),
		("trả trước của từng khách ≠ số dư sổ cái", lech({r["customer_id"]: r["amount"] for r in d["advances"]},
			{ma: round(-x[0], 2) for ma, x in khach.items() if -x[0] > 0.5 + 1e-6})),
		("theo chuỗi", sai_chuoi(d, khach)),
		("ô DSO không ra từ số dư", "" if abs(s["balance"] + s["later"] - ngoai - k["dso"]["debt"]) < 1 else str(k["dso"]["debt"])),
		("Phải thu không về được số dư sổ cái", "" if abs(di - s["balance"]) < 1 else f"{di} ≠ {s['balance']}")) if x[1]]   # < 1 đồng: khoản lẻ bị bỏ


def sai_chuoi(d, khach):
	"""Khối chains so với các dòng khách của kênh MT, với sổ cái (khach: {mã: [số dư, đến hôm nay]}), với bảng kê; '' nếu đúng."""
	if not d["chains"]:
		return "" if not any(r["chain"] for r in (*d["customers"], *d["advances"])) else "không có chains mà dòng khách có chuỗi"
	ban_do, dung = mt_debt._customer_chain_map()[0], {}

	def them(chuoi, **so):
		x = dung.setdefault(chuoi or "Chưa gán chuỗi", dict.fromkeys(set(CHUOI) - {"chain"}, 0.0))
		for k, v in so.items():
			x[k] += v
	for r in d["customers"]:
		if r["channel"] == "mt":
			them(r["chain"], receivable=r["receivable"], overdue=r["overdue"], unknown=r["buckets"]["unknown"])
	co = {r["customer_id"] for r in d["customers"] if r["channel"] == "mt"}
	for ma, nhom in frappe.db.sql("SELECT name, customer_group FROM `tabCustomer`"):
		if ma in khach and (nhom == cn.mt_group() or cn.channel_of(nhom) == "mt"):
			them(ban_do.get(ma), balance=khach[ma][1], advance=max(-khach[ma][0], 0.0))
			them(ban_do.get(ma), above=(t := trang(ma)).get("above", t["unknown"]) if ma in co else 0.0)
	for r in den_hom_nay(bang_ke_cua()):
		them(r["chain"], statement=r["remaining"], statement_overdue=r["remaining"] if (r["days_overdue"] or 0) > 0 else 0.0)
	dung = {c: x for c, v in dung.items() if any((x := {k: round(so, 2) + 0.0 for k, so in v.items()}).values())}
	nhan = {r["chain"]: {k: r[k] for k in set(CHUOI) - {"chain"}} for r in d["chains"]["rows"]}
	mt = next((c for c in d["channels"] if c["key"] == "mt"), None)
	for c in set(nhan) & set(dung):   # hai đường cộng số lẻ khác nhau: chênh nhau không quá một xu mỗi khách
		if all(abs(nhan[c][k] - dung[c][k]) < 0.05 for k in dung[c]):
			nhan[c] = dung[c]
	tong = [round(sum(r[k] for r in d["chains"]["rows"]), 2) for k in ("receivable", "overdue", "unknown")]
	xep = [(-r["overdue"], -r["receivable"], r["chain"]) for r in d["chains"]["rows"]]
	return lech(nhan, dung) or ("" if max(abs(a - b) for a, b in zip(tong, (mt["receivable"], mt["overdue"], mt["buckets"]["unknown"]))) < 0.05 else f"Σ ≠ kênh MT: {tong}") \
		or ("" if xep == sorted(xep) else "sai thứ tự")


def khop_ncc(p):
	"""Như khop_khach, cho mọi nhà cung cấp có hồ sơ hoặc còn trên sổ cái."""
	sai, co = [], {r["supplier_id"]: r for r in p["suppliers"]}
	con_so = {r[0] for r in frappe.db.sql("SELECT DISTINCT party FROM `tabGL Entry` WHERE party_type = 'Supplier' AND is_cancelled = 0 AND company = %s", (C,))}
	for ma in sorted({*frappe.get_all("Supplier", pluck="name"), *con_so}):
		t, s, r = trang_ncc(ma), so_ncc(ma), co.get(ma)
		so = {k: t[k] for k in ("outstanding", "overdue", "max_days", "buckets")}
		for cho, a, b in (
				("dòng của nhà cung cấp ≠ trang", r, r and {**t["profile"], **so}),
				("không có dòng mà trang còn chứng từ", r is None, not (t["docs"] or t["outstanding"] or t["buckets"] != dict.fromkeys(O, 0.0))),
				("outstanding ≠ Σ owed", t["outstanding"], round(sum(x["owed"] for x in t["docs"]), 2)),
				("buckets ≠ cộng lại từ chứng từ", t["buckets"], cong_o([(x["days"], x["owed"]) for x in t["docs"]])),
				("overdue ≠ bốn ô quá hạn", t["overdue"], round(sum(t["buckets"][k] for k in O[1:5]), 2)),
				("max_days", t["max_days"], max((x["days"] for x in t["docs"] if x["owed"] > 0 and x["days"] > 0 and x["kind"] != "refund"), default=0)),
				("days ≠ hôm nay − (hạn, không có thì ngày chứng từ)", [x["days"] for x in t["docs"]], [ngay_qua(x["due_date"] or x["date"]) for x in t["docs"]]),
				("dư cuối của sổ ≠ outstanding", s["closing"], t["outstanding"]),
				("sổ", "", so_dung(s, -1))):
			if a != b:
				sai.append((ma, cho, lech(a, b)))
	return sai


def so_dung(s, dau):
	"""Một bản sổ tự khớp: dư đầu ± các dòng = dư cuối, số dư từng dòng nối nhau, tổng kỳ = Σ dòng (khi liệt kê đủ), mới nhất trước. '' nếu đúng."""
	if round(s["opening"] + dau * (s["debit"] - s["credit"]), 2) != s["closing"]:
		return "dư đầu + tăng − giảm ≠ dư cuối"
	du = s["closing"]
	for r in s["rows"]:
		if r["balance"] != du:
			return f"số dư ở {r['voucher']}: {r['balance']} ≠ {du}"
		du = round(du - dau * (r["debit"] - r["credit"]), 2)
	if du != (s["more"]["balance"] if s["more"] else s["opening"]):
		return "trừ hết các dòng không về dư đầu"
	if not s["more"] and [round(sum(r[k] for r in s["rows"]), 2) for k in ("debit", "credit")] != [s["debit"], s["credit"]]:
		return "tổng kỳ ≠ Σ dòng"
	ngay = [r["date"] for r in s["rows"]]
	return "" if ngay == sorted(ngay, reverse=True) and all(r["debit"] or r["credit"] for r in s["rows"]) else "sai thứ tự ngày, hoặc có dòng hai bên bằng 0"


def ban_cu():
	"""Module cn.py khi siêu thị còn theo bảng kê, chạy trên _common hiện tại; None khi kho git không còn blob đó."""
	raw = subprocess.run(["git", "-C", HERE, "cat-file", "blob", BLOB_CU], capture_output=True, check=False).stdout
	if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != BLOB_CU:
		return None
	mod = types.ModuleType("cn_cu")
	exec(compile(raw.decode(), "cn_cu.py", "exec"), mod.__dict__)  # noqa: S102
	return mod


CU, SAI_CU, LUOT_CU = ban_cu(), [], []


def nhu_cu(o_dau):
	"""Đổi cách tính siêu thị không được đụng tới phần khác; gom vào SAI_CU, xét ở phần N. get_payables: chữ JSON y như bản cũ, kể cả thứ tự khoá.
	get_receivables: như bản cũ lúc nó không có bảng kê, tức mọi khách theo sổ cái; đang có bảng kê thì trừ tuổi nợ của siêu thị."""
	LUOT_CU.append(o_dau)
	if not CU:
		return
	for k in (0, 1):
		moi, cu = (json.dumps(m.get_payables(refresh=1, detail=k), ensure_ascii=False) for m in (cn, CU))
		if moi != cu:
			SAI_CU.append((o_dau, "get_payables", lech(json.loads(moi), json.loads(cu)) or "chỉ khác thứ tự khoá"))
	giu, CU._mt_debt = CU._mt_debt, lambda: None
	try:
		cu = CU.get_receivables(refresh=1, detail=1)
	finally:
		CU._mt_debt = giu
	moi = cn.get_receivables(refresh=1, detail=1)
	co_bang_ke = moi["chains"] is not None
	moi, cu = khong_sieu_thi(moi, co_bang_ke), khong_sieu_thi(cu, co_bang_ke)
	moi["top_overdue"] = moi["top_overdue"][:len(cu["top_overdue"])]   # bản cũ liệt kê 10 khách, bản mới 30
	if moi != cu:
		SAI_CU.append((o_dau, "get_receivables", lech(moi, cu)))


def khong_sieu_thi(d, co_bang_ke):
	"""Phần của get_receivables(detail=1) mà bản cũ theo sổ cái và bản mới phải trả y như nhau."""
	d = json.loads(json.dumps(d))
	bo = lambda x, *khoa: [x.pop(k, None) for k in khoa]
	bo(d, "mt", "chains"), bo(d["meta"], "mt"), bo(d["ledger"], "mt", "mt_later")
	for r in d["advances"]:
		bo(r, "chain")
	if co_bang_ke:
		bo(d["kpis"], "overdue", "overdue_pct", "unknown", "overdue_customers")
		for r in (*d["customers"], *d["channels"]):
			if "mt" in (r.get("channel"), r.get("key")):
				bo(r, "overdue", "overdue_customers", "max_days", "buckets", "chain")
		d["top_overdue"] = [x for x in d["top_overdue"] if x["channel"] != "MT"]
	return d


def moi_nguoi(c, o_dau):
	"""Ở trạng thái dữ liệu hiện tại: danh sách = trang = sổ với mọi khách, mọi nhà cung cấp; phần không phải siêu thị như bản cũ.
	Trả về (phải thu, phải trả)."""
	d, p = ds_khach(), ds_ncc()
	sai = khop_khach(d) + khop_ncc(p)
	c(f"{o_dau}: mọi khách, mọi nhà cung cấp có dòng trong danh sách = trang = sổ chi tiết", not sai, sai[:4])
	sai = khop_so_cai(d)
	c(f"{o_dau}: từ Phải thu cộng trừ các khoản ra đúng số dư sổ cái đến hôm nay", not sai, sai)
	nhu_cu(o_dau)
	return d, p


# ═══════════════════════════════════════════════════════════════════════════
# A. Danh sách từng khách
# ═══════════════════════════════════════════════════════════════════════════
DS_KHACH = [  # mã, tên, kênh, chuỗi, ngừng, phải thu, quá hạn, số ngày xa nhất, (trong hạn, 1–30, 31–60, 61–90, >90, chưa rõ), hạn mức, vượt
	("KH-N2", "NPP Thử 02", "npp", None, False, 1023, 1020, 91, (3, 28, 96, 384, 512, 0), 1023, False),
	("KH-N1", "NPP Thử 01", "npp", None, False, 100, 49, 99, (51, 0, 0, 0, 49, 0), 99, True),
	("COOP-1", "Siêu thị thử 01", "mt", "Chuỗi thử A", False, 65, 36, 43, (29, 6, 30, 0, 0, 0), 62, True),
	("KH-N5", "NPP Thử 05", "npp", None, False, 61, 0, 0, (61, 0, 0, 0, 0, 0), 500, False),
	("KH-N6", "NPP Thử 05", "npp", None, False, 61, 61, 26, (0, 61, 0, 0, 0, 0), None, False),
	("KH-N9", "NPP Thử 09", "npp", None, False, 60, 30, 56, (0, 0, 30, 0, 0, 30), None, False),
	("KH-N4", "NPP Thử 04", "npp", None, False, 54, 54, 179, (0, 0, 46, 0, 8, 0), None, False),
	("KH-S2", "Siêu thị thử 02", "mt", "Chuỗi thử B", False, 51, 21, 26, (0, 21, 0, 0, 0, 30), None, False),
	("KH-N3", "NPP Thử 03", "npp", None, False, 48, 0, 0, (0, 0, 0, 0, 0, 48), None, False),
	("KH-S5", "Siêu thị thử 05", "mt", None, False, 29, 29, 45, (0, 0, 29, 0, 0, 0), None, False),
	("DL-1", "Lữ hành thử 01", "dulich", None, False, 25, 20, 104, (0, 0, 0, 0, 20, 5), None, False),
	("KH-S4", "Siêu thị thử 04", "mt", "Chuỗi thử A", False, 12, 0, 0, (0, 0, 0, 0, 0, 12), 10, True),
	("KH-N7", "NPP Thử 07", "npp", None, True, 7, 7, 7, (0, 7, 0, 0, 0, 0), None, False),
	("KH-2V", "Khách bịa 6", "khac", None, False, 4, 0, 0, (4, 0, 0, 0, 0, 0), None, False),
	("KH-VO", "KH-VO", "khac", None, False, 3, 3, 1, (0, 3, 0, 0, 0, 0), None, False),
	(MA_LA, "Khách bịa 2", "khac", None, False, 2, 0, 0, (2, 0, 0, 0, 0, 0), None, False),
	("KH-LE4", "Khách bịa 14", "khac", None, False, 0.51 / M, 0, 0, (0.51 / M, 0, 0, 0, 0, 0), None, False)]
KENH = {  # kênh: phải thu, quá hạn, số khách, số khách quá hạn, các ô tuổi nợ — cộng tay từ bảng trên
	"npp": (1414, 1221, 8, 6, (115, 96, 172, 384, 569, 78)), "mt": (157, 86, 4, 3, (29, 27, 59, 0, 0, 42)),
	"dulich": (25, 20, 1, 1, (0, 0, 0, 0, 20, 5)), "khac": (9 + 0.51 / M, 3, 4, 1, (6 + 0.51 / M, 3, 0, 0, 0, 0))}
O_CHUOI = ("receivable", "overdue", "unknown", "above", "advance", "balance", "statement", "statement_overdue")
CAC_CHUOI = [  # chuỗi: phải thu, quá hạn, chưa rõ hạn, phần sổ cái cao hơn, trả trước, dư sổ cái đến 27/10, bảng kê, quá hạn theo bảng kê
	("Chuỗi thử A", 77, 36, 12, 12, 0, 73, 61, 36),      # COOP-1 65 + KH-S4 12; hoá đơn 4 của COOP-1 ghi 30/10
	("Chưa gán chuỗi", 29, 29, 0, 0, 3, 26, 7, 0),       # KH-S5 29; KH-S3 trả trước 3 mà bảng kê ghi còn nợ 7
	("Chuỗi thử B", 51, 21, 30, 0, 0, 51, 51, 21)]       # KH-S2


def bang_khach(d):
	return [(r["customer_id"], r["customer"], r["channel"], r["chain"], r["closed"], r["receivable"], r["overdue"], r["max_days"],
		tuple(r["buckets"][k] for k in O), r["credit_limit"], r["over_limit"]) for r in d["customers"]]


def ra_dong(bang):
	"""Bảng tính tay kiểu DS_KHACH, triệu đồng → đồng."""
	return [(*x[:5], dong(x[5]), dong(x[6]), x[7], tuple(map(dong, x[8])), dong(x[9]), *x[10:]) for x in bang]


def bang_chuoi(d):
	return [(r["chain"], *(r[k] for k in O_CHUOI)) for r in d["chains"]["rows"]]


def chuoi_dong(bang):
	return [(x[0], *map(dong, x[1:])) for x in bang]


def danh_sach_khach(c, d):
	print("A. Danh sách từng khách (get_receivables detail=1)")
	co = bang_khach(d)
	c("17 khách đang nợ, đúng từng số, nợ nhiều trước, bằng nhau thì theo mã: hai khách cùng nợ 61 (KH-N5, KH-N6) trùng cả tên là hai dòng; siêu thị nợ đúng "
		"số dư sổ cái, kể cả siêu thị đã trả hết theo bảng kê (KH-S4)", co == ra_dong(DS_KHACH), lech(co, ra_dong(DS_KHACH)))
	truoc = [(r["customer_id"], r["customer"], r["channel"], r["chain"], r["closed"], r["amount"]) for r in d["advances"]]
	c("khách trả trước: nhiều trước, bằng nhau thì theo mã, có khách đã ngừng, có kênh Showroom không nằm trong channels, có siêu thị mà bảng kê còn ghi nợ",
		truoc == [("KH-ADV", "Khách bịa 3", "khac", None, False, 10.0 * M), ("KH-ADV2", "Khách bịa 4", "npp", None, True, 10.0 * M),
			("KH-S3", "Siêu thị thử 03", "mt", None, False, 3.0 * M), ("KH-SR", "Khách bịa 5", "showroom", None, False, 2.0 * M),
			("KH-LE6", "Khách bịa 16", "khac", None, False, 0.51)], truoc)
	ma = {r["customer_id"] for r in (*d["customers"], *d["advances"])}
	c("lệch ±0,4 và ±0,5 đồng thì không phải khách nợ, cũng không phải khách trả trước; khách hết nợ, khách đã xoá cũng không có dòng",
		not ma & {"KH-LE1", "KH-LE2", "KH-LE3", "KH-LE5", "KH-LE7", "KH-N8", "KH-XOA"}, ma)
	co, dung = bang_chuoi(d), chuoi_dong(CAC_CHUOI)
	c("siêu thị theo chuỗi: phải thu, quá hạn, chưa rõ hạn, phần sổ cái cao hơn, trả trước, dư sổ cái đến hôm nay, bảng kê; quá hạn nhiều trước", co == dung,
		lech(co, dung))
	c("… chờ Kế toán xác nhận 5, không có hàng trả nào chưa gắn hoá đơn", {k: d["chains"][k] for k in ("pending_review", "orphan_return_count",
		"orphan_return_amount")} == {"pending_review": 5.0 * M, "orphan_return_count": 0, "orphan_return_amount": 0.0}, d["chains"])
	with tam():
		ban("TH-LE-1", "2026-10-27", "COOP-1", -2)
		ban("TH-LE-2", "2026-10-28", "COOP-1", -4)
		x = ds_khach()["chains"]
		c("… phiếu trả hàng chưa gắn hoá đơn gốc: đếm tới hôm nay, phiếu ghi ngày mai thì chưa", (x["orphan_return_count"], x["orphan_return_amount"]) == (1, 2.0 * M), x)

	kenh = {x["key"]: (x["receivable"], x["overdue"], x["customers"], x["overdue_customers"], tuple(x["buckets"][k] for k in O)) for x in d["channels"]}
	dung = {k: (dong(v[0]), dong(v[1]), v[2], v[3], tuple(map(dong, v[4]))) for k, v in KENH.items()}
	c("channels[]: NPP 1.414, MT 157, Du lịch 25, Khác 9 — đúng số tính tay", kenh == dung, lech(kenh, dung))
	gom = {}
	for r in d["customers"]:
		x = gom.setdefault(r["channel"], [0.0, 0.0, 0, 0, dict.fromkeys(O, 0.0)])
		x[0] += r["receivable"]
		x[1] += r["overdue"]
		x[2] += 1
		x[3] += r["overdue"] > 0.5
		for k in O:
			x[4][k] += r["buckets"][k]
	gom = {k: (round(x[0], 2), round(x[1], 2), x[2], x[3], tuple(round(x[4][o], 2) for o in O)) for k, x in gom.items()}
	c("cộng các dòng theo kênh = channels[] ở mọi số (phải thu, quá hạn, số khách, số khách quá hạn, từng ô tuổi nợ)",
		gom == kenh, lech(gom, kenh))
	k = d["kpis"]
	c("KPI: phải thu 1.605, quá hạn 1.330, chưa rõ hạn 125, tiền chưa gắn 17 = cộng từ các dòng",
		(k["receivable"], k["overdue"], k["unknown"], k["unallocated"]) == (1_605_000_000.51, 1330.0 * M, 125.0 * M, 17_000_000.51)
		and k["receivable"] == round(sum(r["receivable"] for r in d["customers"]), 2) and k["overdue_customers"] == 11, k)
	c("Σ advances = 25 triệu + 0,51 đồng; kpis.advances hơn đúng 0,9 đồng của hai khoản dưới nửa đồng",
		(k["advances"], round(sum(r["amount"] for r in d["advances"]), 2)) == (25_000_001.41, 25_000_000.51), k["advances"])
	c("ba khách vượt hạn mức trong KPI, cả ba có dòng: hạn mức và số nợ cùng xét trên sổ cái",
		k["over_limit"] == 3 and [r["customer_id"] for r in d["customers"] if r["over_limit"]] == ["KH-N1", "COOP-1", "KH-S4"], k["over_limit"])
	# Sổ cái đến 27/10: 1.605 − 25 trả trước + 2 (phiếu thu 6 ghi 05/11, hoá đơn 4 ghi 30/10) + 683 (khách đã xoá 17, nhân viên 666) = 2.265
	c("đối chiếu với sổ cái: số dư 2.265, chứng từ ghi ngày sau −6 + 4 = −2, không gắn khách 683, hai tài khoản 2.260 và 5",
		d["ledger"] == {"balance": 2265.0 * M, "later": -2.0 * M, "no_customer": 683.0 * M, "accounts": [
			{"account": THU, "balance": 2260.0 * M, "counted": True}, {"account": THU2, "balance": 5.0 * M, "counted": True}]}, d["ledger"])
	gl = sorted((r for r in d["customers"] if r["overdue"] > 0.5), key=lambda r: (-r["overdue"], -r["receivable"]))
	gl = [{"customer": r["customer"], "channel": NHAN[r["channel"]], "receivable": r["receivable"], "overdue": r["overdue"], "unknown": r["buckets"]["unknown"],
		"max_days": r["max_days"]} for r in gl]
	c("top_overdue: mọi khách quá hạn, có cả ba siêu thị, dựng lại được từ các dòng", d["top_overdue"] == gl and len(gl) == 11
		and sum(x["channel"] == "MT" for x in gl) == 3, lech(d["top_overdue"], gl))
	c("nhãn ô tuổi nợ và ngày", [x["label"] for x in d["meta"]["buckets"]] == ["Trong hạn", "1–30 ngày", "31–60 ngày", "61–90 ngày", ">90 ngày", "Chưa rõ hạn"]
		and [x["key"] for x in d["meta"]["buckets"]] == list(O) and d["meta"]["as_of"] == "2026-10-27", d["meta"])
	c("meta.mt: đọc được bảng kê, tên nhóm, câu nói cách tính cho Trợ lý AI", d["meta"]["mt"] == {"error": None, "group": "MT",
		"basis": "Khách MT cũng nợ theo số dư sổ cái như mọi khách. Riêng hoá đơn nào còn nợ thì lấy theo bảng kê thanh toán của chuỗi, hạn trả theo số ngày "
			"Kế toán khai cho khách, chưa khai thì theo hạn trên hoá đơn; above là phần sổ cái ghi cao hơn bảng kê, đã nằm trong unknown (chưa rõ hạn), "
			"không phải nợ quá hạn."}, d["meta"]["mt"])

	thuong = {t: getattr(cn, t)(refresh=1) for t in ("get_receivables", "get_payables")}
	c("không có detail: không có danh sách từng người, theo chuỗi chỉ bốn số", set(thuong["get_receivables"]) == {"meta", "kpis", "channels", "top_overdue", "chains"}
		and set(thuong["get_payables"]) == {"meta", "ap", "cash"} and thuong["get_receivables"]["chains"] == {"rows": [
			{k: r[k] for k in ("chain", *O_CHUOI[:4])} for r in d["chains"]["rows"]]}, {t: sorted(v) for t, v in thuong.items()})
	c("có detail: phần còn lại y như không có detail", {k: d[k] for k in ("meta", "kpis", "channels", "top_overdue")}
		== {k: v for k, v in thuong["get_receivables"].items() if k != "chains"})
	co = [("customers" in cn.get_receivables(1, x), "suppliers" in cn.get_payables(1, x)) for x in (1, "1", 0, "0", "", None, "rác")]
	c("detail nhận 1 và chữ \"1\" như trình duyệt gửi; 0, \"0\", trống, chữ lạ = không có", co == [(True, True)] * 2 + [(False, False)] * 5, co)
	ghi_nho = cn._gl_balances
	cn._gl_balances = lambda *a, **k: list(reversed(ghi_nho(*a, **k)))
	try:
		nguoc = ds_khach()
	finally:
		cn._gl_balances = ghi_nho
	c("thứ tự dòng không phụ thuộc thứ tự MariaDB trả về", (nguoc["customers"], nguoc["advances"]) == (d["customers"], d["advances"]))
	giu, cn.CHUNK = cn.CHUNK, 3
	try:
		nhieu_luot = ds_khach()
	finally:
		cn.CHUNK = giu
	c("đọc hoá đơn mỗi lượt 3 khách cũng ra đúng danh sách đó", nhieu_luot == d, lech(nhieu_luot, d))


# ═══════════════════════════════════════════════════════════════════════════
# B. Trang của một khách
# ═══════════════════════════════════════════════════════════════════════════
TRANG = [  # mã, điều cần thấy, (còn nợ, trả trước, quá hạn, chưa rõ hạn, tiền chưa gắn, dư sổ cái, số ngày xa nhất),
	# hoá đơn còn nợ: số, ngày, hạn, số ngày quá hạn, tổng, còn nợ[, đã trả, trả hàng]
	("KH-N1", "tiền trả trừ vào hoá đơn cũ trước nên hoá đơn mới còn nguyên nợ, hoá đơn 50 còn 49; trống hạn thì 27/10 + 20 = 16/11",
		(100, 0, 49, 0, 7, 100, 99), [("HD-N1-4", "2026-10-27", "2026-11-16", -20, 11, 11), ("HD-N1-3", "2026-10-01", "2026-10-31", -4, 40, 40),
			("HD-N1-2", "2026-07-20", "2026-07-20", 99, 50, 49)]),
	("KH-N2", "số ngày quá hạn: hạn ngày mai −1, hôm nay 0, hôm qua 1, rồi hai bên các mốc 30 / 60 / 90", (1023, 0, 1020, 0, 0, 1023, 91), [
		("HD-N2-0", "2026-07-01", "2026-10-28", -1, 1, 1), ("HD-N2-1", "2026-07-02", "2026-10-27", 0, 2, 2), ("HD-N2-2", "2026-07-03", "2026-10-26", 1, 4, 4),
		("HD-N2-3", "2026-10-01", "2026-10-21", 6, 8, 8), ("HD-N2-4", "2026-07-05", "2026-09-27", 30, 16, 16), ("HD-N2-5", "2026-07-06", "2026-09-26", 31, 32, 32),
		("HD-N2-6", "2026-07-07", "2026-08-28", 60, 64, 64), ("HD-N2-7", "2026-07-08", "2026-08-27", 61, 128, 128),
		("HD-N2-8", "2026-07-09", "2026-07-29", 90, 256, 256), ("HD-N2-9", "2026-07-10", "2026-07-28", 91, 512, 512)]),
	("KH-N3", "chỉ nợ bằng bút toán đầu kỳ: không hoá đơn nào, cả số nợ là chưa rõ hạn", (48, 0, 0, 48, 0, 48, 0), []),
	("KH-N4", "hàng trả lại, tiền trả một phần trừ vào hoá đơn cũ nhất (40 còn 8); ba hoá đơn cùng hạn: ngày mới trước, cùng ngày thì nhập sau trước",
		(54, 0, 54, 0, 0, 54, 179), [("HD-N4-4", "2026-08-30", "2026-09-19", 38, 6, 6), ("HD-N4-3", "2026-08-30", "2026-09-19", 38, 10, 10),
			("HD-N4-2", "2026-08-20", "2026-09-19", 38, 30, 30), ("HD-N4-1", "2026-04-01", "2026-05-01", 179, 40, 8)]),
	("KH-N9", "nợ 60 mà hoá đơn chỉ có 30: 30 còn lại chưa rõ hạn, không tính là quá hạn", (60, 0, 30, 30, 0, 60, 56),
		[("HD-N9-1", "2026-08-02", "2026-09-01", 56, 30, 30)]),
	("KH-N8", "đã trả hết", (0, 0, 0, 0, 0, 0, 0), []),
	("KH-ADV", "trả trước 10, chưa gắn hoá đơn nào", (0, 10, 0, 0, 10, -10, 0), []),
	("KH-LE1", "lệch 0,4 đồng: không nợ, không trả trước, số dư sổ cái vẫn nói thật", (0, 0, 0, 0, 0, 0.4 / M, 0), []),
	("KH-LE5", "lệch −0,5 đồng: cũng vậy", (0, 0, 0, 0, 0, -0.5 / M, 0), []),
	("KH-LE4", "trả thiếu 0,514 đồng: có nợ, làm tròn tới xu", (0.51 / M, 0, 0, 0, 0, 0.51 / M, 0),
		[("HD-LE4-1", "2026-10-02", "2026-11-01", -5, 100, 0.51 / M)]),
	("KH-LE6", "trả thừa 0,514 đồng", (0, 0.51 / M, 0, 0, 0.51 / M, -0.51 / M, 0), []),
	("DL-1", "nợ trên hai tài khoản phải thu; hoá đơn ngoại tệ lấy số tiền đồng", (25, 0, 20, 5, 0, 25, 104),
		[("HD-DL1-1", "2026-06-15", "2026-07-15", 104, 20, 20)]),
	(MA_LA, "mã có dấu nháy, %, gạch chéo", (2, 0, 0, 0, 0, 2, 0), [("HD-LA-1", "2026-10-12", "2026-11-01", -5, 2, 2)]),
	("COOP-1", "siêu thị nợ theo sổ cái, nằm ở hoá đơn nào theo bảng kê: trả 20 / 50, trả hàng 3, trả 5 rồi bị đòi lại 2, khoản cần review chưa tính là đã trả; "
		"không có hoá đơn đã trả đủ, có hoá đơn ghi ngày sau hôm nay vì sổ cái cũng có", (65, 0, 36, 0, 0, 65, 43), [
			("HD-S1-7", "2026-10-30", "2026-11-29", -33, 4, 4, 0, 0), ("HD-S1-4", "2026-10-10", "2026-11-09", -13, 10, 10, 0, 0),
			("HD-S1-2", "2026-09-27", "2026-10-27", 0, 18, 15, 0, 3), ("HD-S1-3", "2026-09-26", "2026-10-26", 1, 9, 6, 3, 0),
			("HD-S1-1", "2026-08-15", "2026-09-14", 43, 50, 30, 20, 0)]),
	("KH-S2", "siêu thị chưa khai số ngày hạn: hạn trên hoá đơn; trống, hoặc bằng ngày hoá đơn, là chưa rõ (days = null)", (51, 0, 21, 30, 0, 51, 26),
		[("HD-S2-3", "2026-09-06", None, None, 17, 17, 0, 0), ("HD-S2-2", "2026-09-05", None, None, 13, 13, 0, 0),
			("HD-S2-1", "2026-09-01", "2026-10-01", 26, 21, 21, 0, 0)]),
	("KH-S3", "bảng kê còn nợ 7 mà sổ cái đang trả trước 3: là khách trả trước, không liệt kê hoá đơn nào", (0, 3, 0, 0, 0, -3, 0), []),
	("KH-S4", "bảng kê đã trả hết mà sổ cái còn 12: vẫn nợ 12, nằm ở một dòng riêng, chưa rõ hạn", (12, 0, 0, 12, 0, 12, 0),
		[(CAO_HON, None, None, None, None, 12, 0, 0)]),
	("KH-S5", "khách ở nhóm con của MT: rải vào hoá đơn như khách khác", (29, 0, 29, 0, 0, 29, 45), [("HD-S5-1", "2026-08-13", "2026-09-12", 45, 29, 29)])]
O_TRANG = ("receivable", "advance", "overdue", "unknown", "unallocated", "gl_balance", "max_days")


def doc_trang(t):
	return tuple(t[k] for k in O_TRANG), [(b["name"], b["posting_date"], b["due_date"], b["days"], b["total"], b["owed"],
		*((b["paid"], b["returned"]) if "paid" in b else ())) for b in t["bills"]]


def dung_trang(so, hd):
	return (*map(dong, so[:6]), so[6]), [(*x[:4], *map(dong, x[4:])) for x in hd]


SO_BANG_KE = ("statement", "statement_overdue", "statement_open", "gl_later", "above")


def trang_khach(c):
	print("B. Trang của một khách (get_customer)")
	for ma, thay, so, hd in TRANG:
		co = doc_trang(trang(ma))
		c(f"{ma}: {thay}", co == dung_trang(so, hd), lech(co, dung_trang(so, hd)))
	t = trang("COOP-1")
	c("COOP-1: hồ sơ, hoá đơn theo bảng kê (basis = statement), hạn mức 62 so với dư sổ cái 65 là vượt dù bảng kê chỉ còn 61",
		(tuple(t["profile"].values()), t["meta"]["basis"], t["credit_limit"], t["over_limit"])
		== (("COOP-1", "Siêu thị thử 01", "MT", "Chuỗi thử A", False), "statement", 62.0 * M, True), t["profile"])
	co = {ma: tuple(x.get(k) for k in SO_BANG_KE) for ma in ("COOP-1", "KH-S2", "KH-S3", "KH-S4", "KH-S5", "KH-N1") for x in (trang(ma),)}
	c("để so với bảng kê đến hôm nay: COOP-1 61 (thêm hoá đơn 4 ghi 30/10 là 65), KH-S3 7, KH-S4 hết nợ; khách không theo bảng kê thì không có các ô này", co == {
		"COOP-1": (61.0 * M, 36.0 * M, 65.0 * M, 4.0 * M, 0.0), "KH-S2": (51.0 * M, 21.0 * M, 51.0 * M, 0.0, 0.0), "KH-S3": (7.0 * M, 0.0, 7.0 * M, 0.0, 0.0),
		"KH-S4": (0.0, 0.0, 0.0, 0.0, 12.0 * M), "KH-S5": (None,) * 5, "KH-N1": (None,) * 5}, co)
	hm = {ma: (x["credit_limit"], x["over_limit"]) for ma in ("KH-N1", "KH-N2", "KH-N3", "KH-N4", "KH-N5", "KH-N6", "KH-S4") for x in (trang(ma),)}
	c("hạn mức: nợ 100 / 99 vượt; đúng ngưỡng 1.023 chưa vượt; đặt 0 hay chỉ đặt cho công ty khác, cho nhóm khách là chưa đặt; siêu thị hết nợ theo bảng kê "
		"vẫn xét theo sổ cái", hm == {"KH-N1": (99.0 * M, True), "KH-N2": (1023.0 * M, False), "KH-N3": (None, False), "KH-N4": (None, False),
			"KH-N5": (500.0 * M, False), "KH-N6": (None, False), "KH-S4": (10.0 * M, True)}, hm)
	hs = {ma: tuple(trang(ma)["profile"].values()) for ma in ("KH-N7", "KH-VO", "KH-SR", "KH-S5", "KH-S4")}
	c("hồ sơ: khách đã ngừng; khách không tên, không nhóm (lấy mã làm tên, kênh Khác); Showroom; nhóm con của MT không có chuỗi", hs == {
		"KH-N7": ("KH-N7", "NPP Thử 07", "NPP", None, True), "KH-VO": ("KH-VO", "KH-VO", "Khác", None, False),
		"KH-SR": ("KH-SR", "Khách bịa 5", "Showroom", None, False), "KH-S5": ("KH-S5", "Siêu thị thử 05", "MT", None, False),
		"KH-S4": ("KH-S4", "Siêu thị thử 04", "MT", "Chuỗi thử A", False)}, hs)
	with tam():
		# ERPNext ghi sổ số ĐÃ LÀM TRÒN: hai hoá đơn lệch +400 và −700 đồng so với tổng hoá đơn, chưa trả đồng nào
		insert("Customer", name="KH-LT", customer_name="KH-LT", customer_group="NPP")
		for hd, ngay, tien, lam_tron, han in (("HD-LT-1", "2026-08-01", 30, 400, "2026-08-31"), ("HD-LT-2", "2026-10-01", 50, -700, "2026-10-31")):
			ban(hd, ngay, "KH-LT", tien, han, base_grand_total=tien * M - lam_tron, base_rounding_adjustment=lam_tron, base_rounded_total=tien * M)
		co = doc_trang(trang("KH-LT"))
		dung = dung_trang((80, 0, 30, 0, 0, 80, 57), [("HD-LT-2", "2026-10-01", "2026-10-31", -4, 50, 50), ("HD-LT-1", "2026-08-01", "2026-08-31", 57, 30, 30)])
		c("hoá đơn làm tròn: lấy số đã làm tròn như sổ cái, không thừa vài trăm đồng thành chưa rõ hạn, không lấn sang hoá đơn cũ", co == dung, lech(co, dung))
		truoc = ds_khach()["kpis"]["unallocated"]
		for ten, chieu, tien in (("PT-LT", "Receive", 10), ("PC-LT", "Pay", 4)):
			insert(PHIEU, name=ten, docstatus=1, company=C, payment_type=chieu, party_type="Customer", party="KH-LT", unallocated_amount=tien * M)
		co = trang("KH-LT")["unallocated"], round(ds_khach()["kpis"]["unallocated"] - truoc, 2)
		c("tiền chưa gắn vào hoá đơn: thu 10, trả lại 4 thì trang của khách còn 6, số cả công ty cũng chỉ thêm 6", co == (6.0 * M, 6.0 * M), co)
		insert("Customer", name="KH-HOA", customer_name="KH-HOA", customer_group="NPP")
		insert("Customer Credit Limit", parent="KH-HOA", parenttype="Customer", parentfield="credit_limits", company=C, credit_limit=4 * M)
		ghi("JV-HOA", "2026-10-02", "kh-hoa", (5, 0))                                     # dòng sổ cái ghi mã khác kiểu chữ
		d, t = ds_khach(), trang("KH-HOA")
		co = ([(r["receivable"], r["over_limit"]) for r in d["customers"] if r["customer_id"] == "KH-HOA"], (t["receivable"], t["over_limit"]))
		c("sổ cái ghi mã khác kiểu chữ hoa thường: danh sách vẫn mang mã chuẩn, hạn mức vẫn xét", co == ([(5.0 * M, True)], (5.0 * M, True)), co)
		ban("HD-S4-2", "2026-10-20", "KH-S4", 8, "2026-11-19")
		co, dung = doc_trang(trang("KH-S4")), dung_trang((20, 0, 0, 12, 0, 20, 0), [("HD-S4-2", "2026-10-20", "2026-11-19", -23, 8, 8, 0, 0),
			(CAO_HON, None, None, None, None, 12, 0, 0)])
		c("siêu thị chỉ còn hoá đơn chưa tới hạn: số ngày quá hạn là 0, không âm", co == dung and not (sai := khop_khach(ds_khach())), lech(co, dung) or sai[:3])
	with tam():
		ghi("PT-S4-NAY", "2026-10-27", "KH-S4", (5, 0), loai=PHIEU)
		ghi("PT-S4-MAI", "2026-10-28", "KH-S4", (0, 17), loai=PHIEU)
		ghi("PT-S4-HUY", "2026-10-28", "KH-S4", (0, 99), loai=PHIEU, is_cancelled=1)
		ghi("PT-S4-C2", "2026-10-28", "KH-S4", (0, 99), loai=PHIEU, company=C2)
		ghi("BT-NCC-MAI", "2026-10-28", "COOP-1", (99, 0), party_type="Supplier")   # nhà cung cấp trùng mã, treo trên tài khoản phải thu
		co = {ma: (t["gl_balance"], t["gl_later"]) for ma in ("KH-S4", "COOP-1", "KH-S2") for t in (trang(ma),)}
		c("siêu thị: phần dư sổ cái ghi từ ngày mai trở đi kể riêng, kể cả khi mọi ngày cộng lại bằng 0; hôm nay thì chưa phải ngày sau",
			co == {"KH-S4": (0.0, -17.0 * M), "COOP-1": (65.0 * M, 4.0 * M), "KH-S2": (51.0 * M, 0.0)}, co)
		d = ds_khach()
		co = (next(x for x in bang_chuoi(d) if x[0] == "Chuỗi thử A"), "KH-S4" in {r["customer_id"] for r in (*d["customers"], *d["advances"])}, khop_so_cai(d))
		dung = (*chuoi_dong([("Chuỗi thử A", 65, 36, 0, 0, 0, 78, 61, 36)]), False, [])
		c("… khách đó hết nợ nên không có dòng, nhưng dư đến hôm nay của chuỗi vẫn kể 17 của họ (61 + 17 = 78)", co == dung, lech(co, dung))
	c("meta: ngày, số ngày hạn mặc định, nhãn các ô", {k: t["meta"][k] for k in ("as_of", "due_days")} == {"as_of": "2026-10-27", "due_days": 20}
		and [x["label"] for x in t["meta"]["buckets"]] == ["Trong hạn", "1–30 ngày", "31–60 ngày", "61–90 ngày", ">90 ngày", "Chưa rõ hạn"], t["meta"])


# ═══════════════════════════════════════════════════════════════════════════
# C. Nhà cung cấp
# ═══════════════════════════════════════════════════════════════════════════
DS_NCC = [  # mã, tên, ngừng, còn nợ, quá hạn, số ngày xa nhất, các ô tuổi nợ
	("NCC-1", "Nhà cung cấp thử 01", False, 103, 91, 268, (12, 34, 0, 0, 57, 0)), ("NCC Đường", "NCC Đường", False, 30, 30, 26, (0, 30, 0, 0, 0, 0)),
	("NCC Bao bì", "NCC Bao bì", True, 29, 0, 0, (29, 0, 0, 0, 0, 0)), ("NCC-XOA", "NCC-XOA", False, 17, 17, 65, (0, 0, 0, 17, 0, 0)),
	("NCC-4", "Nhà cung cấp thử 04", False, 14, 14, 40, (0, 3, 11, 0, 0, 0)), ("KH-2V", "Nhà cung cấp thử 08", False, 9, 0, 0, (9, 0, 0, 0, 0, 0)),
	("NCC-3", "Nhà cung cấp thử 03", False, 7, 7, 17, (0, 12, 0, 0, -5, 0)), ("NCC-5", "Nhà cung cấp thử 05", False, -3, -3, 0, (0, -3, 0, 0, 0, 0)),
	("NCC-6", "Nhà cung cấp thử 06", False, -3, -3, 0, (0, -3, 0, 0, 0, 0)),
	("NCC-2", "Nhà cung cấp thử 02", False, -34, -34, 0, (0, -34, 0, 0, 0, 0))]
TRANG_NCC = [  # mã, điều cần thấy, chứng từ: số, loại, ngày, hạn, số ngày, tổng hoá đơn, còn nợ
	("NCC-1", "nợ lâu trước; hoá đơn trả một phần, trả hàng gắn và không gắn hoá đơn, tiền trả trước đã nhận lại 4, bút toán; hoá đơn trả ngay không còn; "
		"trống hạn thì đếm từ ngày chứng từ", [
			("JV-C1-DAU", "entry", "2026-02-01", None, 268, None, 20), ("HM-C1-1", "invoice", "2026-06-01", "2026-07-01", 118, 80, 37),
			("HM-C1-3", "invoice", "2026-10-05", None, 22, 25, 18), ("HT-C1-2", "invoice", "2026-10-10", None, 17, -9, -9),
			("PC-C1-2", "advance", "2026-10-12", None, 15, None, -11), ("JV-C1-1", "entry", "2026-10-14", None, 13, None, 2),
			("HM-C1-2", "invoice", "2026-09-15", "2026-10-26", 1, 40, 34), ("HM-C1-5", "invoice", "2026-11-03", "2026-11-05", -9, 12, 12)]),
	("NCC-2", "mình chỉ trả trước: còn nợ âm, quá hạn âm, không có ngày quá hạn", [("PC-C2-1", "advance", "2026-10-05", None, 22, None, -34)]),
	("NCC-3", "tiền trả trước để lâu 179 ngày không tính là quá hạn lâu nhất (17 ngày); hoá đơn trống hạn được trả trước ngày hoá đơn vẫn đếm từ ngày "
		"hoá đơn", [("PC-C3-1", "advance", "2026-05-01", None, 179, None, -5), ("HM-C3-2", "invoice", "2026-10-10", None, 17, 7, 4),
			("HM-C3-1", "invoice", "2026-09-20", "2026-10-20", 7, 8, 8)]),
	("NCC-4", "hai hoá đơn cùng tuổi nợ xếp theo số chứng từ; cộng cả hai tài khoản phải trả; bút toán chung với NCC-5 chỉ lấy phần của mình",
		[("HM-C4-1", "invoice", "2026-08-18", "2026-09-17", 40, 6, 6), ("HM-C4-2", "invoice", "2026-08-18", "2026-09-17", 40, 5, 5),
			("JV-CHUNG", "entry", "2026-10-02", None, 25, None, 3)]),
	("NCC-5", "nửa kia của bút toán chung", [("JV-CHUNG", "entry", "2026-10-02", None, 25, None, -3)]),
	("NCC-XOA", "nhà cung cấp đã xoá, sổ cái còn: vẫn xem được, tên = mã; bút toán đã trả một phần vẫn là bút toán",
		[("JV-XOA-C", "entry", "2026-08-23", None, 65, None, 17)]),
	("NCC-0", "đã trả hết", []),
	("NCC Bao bì", "còn 9 ngày mới tới hạn", [("HM-BAOBI", "invoice", "2026-10-06", "2026-11-05", -9, 29, 29)])]


def nha_cc(c, p):
	print("C. Nhà cung cấp: danh sách (get_payables detail=1) và trang (get_supplier)")
	co = [(r["supplier_id"], r["supplier"], r["closed"], r["outstanding"], r["overdue"], r["max_days"], tuple(r["buckets"][k] for k in O)) for r in p["suppliers"]]
	dung = [(*x[:3], dong(x[3]), dong(x[4]), x[5], tuple(map(dong, x[6]))) for x in DS_NCC]
	c("10 nhà cung cấp còn chứng từ chưa tất toán, đúng từng số: nợ nhiều trước, bằng nhau (−3) thì theo mã, mình trả trước xuống cuối; có nơi đã xoá, đã ngừng",
		co == dung, lech(co, dung))
	ap = p["ap"]
	tong = (round(sum(r["outstanding"] for r in p["suppliers"]), 2), round(sum(r["overdue"] for r in p["suppliers"]), 2),
		{k: round(sum(r["buckets"][k] for r in p["suppliers"]), 2) for k in O})
	c("cộng mọi nhà cung cấp = ap.total 169, ap.overdue 119, ap.buckets (50 · 39 · 11 · 17 · 52)", tong == (ap["total"], ap["overdue"], ap["buckets"])
		and tong == (169.0 * M, 119.0 * M, dict(zip(O, (50.0 * M, 39.0 * M, 11.0 * M, 17.0 * M, 52.0 * M, 0.0)))), (tong, ap["total"], ap["buckets"]))
	c("có detail: phần còn lại y như không có detail", {k: v for k, v in p.items() if k != "suppliers"} == cn.get_payables(refresh=1))
	co = (*(ap["due"][k] for k in ("overdue_total", "overdue_count", "upcoming_total", "upcoming_count")),
		[(r["supplier"], r["due_date"], r["days_to_due"], r["amount"]) for r in ap["due"]["rows"]])
	dung = (207.0 * M, 9, 41.0 * M, 2, [("NCC Bao bì", "2026-11-05", 9, 29.0 * M), ("NCC-1", "2026-11-05", 9, 12.0 * M)])
	c("ap.due: chín hoá đơn quá hạn 207, hai hoá đơn tới hạn trong 14 ngày (cùng ngày thì số lớn trước); không tính bản nháp, đã huỷ, đã trả xong",
		co == dung, lech(co, dung))
	co = ([(r["account"], r["type"], r["balance"]) for r in p["cash"]["rows"]], *(p["cash"][k] for k in ("total", "cash", "bank")))
	dung = ([("Tiền gửi 1", "Bank", 7_000_000.3), ("1123 - HGC", "Bank", 0.4), ("Tiền gửi 2", "Bank", -3_000_000.1), ("Tiền mặt 1", "Cash", 5_000_000.1),
		("Tiền mặt 2", "Cash", 200_000.2)], 9_200_000.9, 5_200_000.3, 4_000_000.6)
	c("quỹ tính tới hết hôm nay, không tính bút toán huỷ, tài khoản âm vẫn có dòng", co == dung, lech(co, dung))
	so = {x[0]: x for x in DS_NCC}
	for ma, thay, ct in TRANG_NCC:
		t = trang_ncc(ma)
		co = [tuple(x[k] for k in ("voucher", "kind", "date", "due_date", "days", "total", "owed")) for x in t["docs"]]
		co = ((t["outstanding"], t["overdue"], t["max_days"], tuple(t["buckets"][k] for k in O)), co)
		x = so.get(ma, (None, None, False, 0, 0, 0, (0,) * 6))
		dung = ((dong(x[3]), dong(x[4]), x[5], tuple(map(dong, x[6]))), [(*y[:5], *map(dong, y[5:])) for y in ct])
		c(f"{ma}: {thay}", co == dung, lech(co, dung))
	hs = [tuple(trang_ncc(ma)["profile"].values()) for ma in ("NCC-1", "NCC Đường", "NCC Bao bì", "NCC-XOA")]
	c("hồ sơ: tên; không tên thì lấy mã; đã ngừng; đã xoá", hs == [("NCC-1", "Nhà cung cấp thử 01", False), ("NCC Đường", "NCC Đường", False),
		("NCC Bao bì", "NCC Bao bì", True), ("NCC-XOA", "NCC-XOA", False)], hs)
	co = [[x["key"] for x in d["meta"]["buckets"]] for d in (trang_ncc("NCC-1"), p)]
	c("năm ô tuổi nợ, không có ô Chưa rõ hạn", co == [list(O[:5])] * 2, co)
	goc = cn.open_vouchers
	cn.open_vouchers = lambda *a, **k: list(reversed(goc(*a, **k)))
	try:
		nguoc = [r["supplier_id"] for r in ds_ncc()["suppliers"]]
	finally:
		cn.open_vouchers = goc
	c("thứ tự nhà cung cấp không phụ thuộc thứ tự MariaDB trả về", nguoc == [x[0] for x in DS_NCC], nguoc)


DOI_TRU = [  # mã, điều cần thấy, (còn nợ, quá hạn, số ngày xa nhất), chứng từ như TRANG_NCC
	("NCC-D1", "chi 60 ngày 1/8, sau đối trừ 45 vào hoá đơn: hoá đơn đó hết nợ, phiếu chi còn trả trước 15; quá hạn chỉ tính hoá đơn chưa trả",
		(10, 10, 2), [("PC-D1", "advance", "2026-08-01", None, 87, None, -15), ("HM-D1-2", "invoice", "2026-10-02", "2026-10-25", 2, 25, 25)]),
	("NCC-D2", "trả trước theo đơn mua hàng: mỗi phiếu chi một dòng, không phải số đơn; sau có hoá đơn thì đối trừ như thường", (5, 5, 7), [
		("PC-D2-2", "advance", "2026-10-15", None, 12, None, -5), ("HM-D2", "invoice", "2026-09-20", "2026-10-20", 7, 40, 10)]),
	("NCC-D3", "họ trả lại tiền: còn nợ dương, loại là nhận lại tiền; không phải khoản mình trả trễ nên không tính vào số ngày quá hạn xa nhất", (13, 13, 4), [
		("PT-D3", "refund", "2026-10-14", None, 13, None, 8), ("HM-D3", "invoice", "2026-09-23", "2026-10-23", 4, 5, 5)]),
	("NCC-D4", "không có dòng nào ở Payment Ledger Entry: gộp theo sổ cái", (20, 20, 17), [("HM-D4", "invoice", "2026-09-10", "2026-10-10", 17, 30, 20)]),
	("NCC-D5", "Payment Ledger Entry thiếu dòng phiếu chi, lệch sổ cái đúng 1 đồng: cũng gộp theo sổ cái",
		(20, 20, 17), [("HM-D5", "invoice", "2026-09-10", "2026-10-10", 17, 20 + 1 / M, 20)]),
	("NCC-D6", "lệch sổ cái dưới 1 đồng: vẫn theo Payment Ledger Entry", (4, 4, 17), [("HM-D6-2", "invoice", "2026-09-10", "2026-10-10", 17, 4, 4)]),
	("NCC-D7", "chỉ có ở Payment Ledger Entry, sổ cái không có: không nợ gì", (0, 0, 0), []),
	("NCC-D8", "gộp theo sổ cái mà ô chứng từ được trả là chuỗi rỗng: chính chứng từ đó", (6, 6, 5), [("JV-D8", "entry", "2026-10-22", None, 5, None, 6)]),
	("NCC-D9", "ba bút toán lẻ xu cộng lại bằng 0: ra 0, không ra −0.0", (0, 0, 26), [
		(f"JV-D9-{i}", "entry", "2026-10-01", None, 26, None, xu / M) for i, xu in enumerate((0.3, -0.1, -0.2))]),
	("NCC-DA", "gộp theo sổ cái, phiếu tiền ghi chính số của nó ở ô chứng từ được trả mà trống loại: vẫn là trả trước, nhận lại tiền", (-4, -4, 0), [
		("PC-DA", "advance", "2026-10-20", None, 7, None, -7), ("PT-DA", "refund", "2026-10-21", None, 6, None, 3)])]


def doi_tru_sau(c):
	"""Đối trừ về sau (Payment Reconciliation, Get Advances) và trả trước theo đơn mua hàng: chỉ Payment Ledger Entry biết, sổ cái giữ nguyên."""
	print("C. … tiền chi trước rồi mới đối trừ, bảng Payment Ledger Entry thiếu dòng, ngoại tệ, làm tròn")
	goc = ds_ncc()
	with tam():
		for ma, *_x in DOI_TRU:
			insert("Supplier", name=ma, supplier_name=ma)
		ghi_ncc("PC-D1", "2026-08-01", "NCC-D1", (60, 0), loai=PHIEU, sau={"HM-D1-1": 45})
		mua("HM-D1-1", "2026-09-05", "NCC-D1", 45, "2026-10-05")
		mua("HM-D1-2", "2026-10-02", "NCC-D1", 25, "2026-10-25")
		# … không được tính cho NCC-D1; tính nhầm thì lệch sổ cái, và quay về cách gộp theo sổ cái là thấy ngay
		ghi_ncc("PC-D1-HUY", "2026-09-05", "NCC-D1", (999, 0), loai=PHIEU, is_cancelled=1)
		ghi_ncc("JV-D1-CTY", "2026-09-05", "NCC-D1", (0, 888), account="331 - KHAC", company=C2)
		ghi_ncc("JV-D1-131", "2026-09-05", "NCC-D1", (0, 777), account=THU)
		ghi_ncc("JV-D1-NV", "2026-09-05", "NCC-D1", (0, 666), party_type="Employee")
		ghi_ncc("PC-D2-1", "2026-09-01", "NCC-D2", (30, 0, "DM-1", "Purchase Order"), loai=PHIEU, sau={"HM-D2": 30})
		ghi_ncc("PC-D2-2", "2026-10-15", "NCC-D2", (5, 0, "DM-1", "Purchase Order"), loai=PHIEU)
		mua("HM-D2", "2026-09-20", "NCC-D2", 40, "2026-10-20")
		ghi_ncc("PT-D3", "2026-10-14", "NCC-D3", (0, 8), loai=PHIEU)
		mua("HM-D3", "2026-09-23", "NCC-D3", 5, "2026-10-23")
		for ma, tien, tra in (("D4", 30, 10), ("D5", 20 + 1 / M, 1 / M)):
			mua(f"HM-{ma}", "2026-09-10", f"NCC-{ma}", tien, "2026-10-10")
			ghi_ncc(f"PC-{ma}", "2026-09-20", f"NCC-{ma}", (tra, 0, f"HM-{ma}", HDM), loai=PHIEU)
		mua("HM-D6-1", "2026-08-10", "NCC-D6", 9, "2026-09-10")
		mua("HM-D6-2", "2026-09-10", "NCC-D6", 4, "2026-10-10")
		ghi_ncc("PC-D6", "2026-08-01", "NCC-D6", (9, 0), loai=PHIEU, sau={"HM-D6-1": 9})
		ghi_ncc("JV-D6", "2026-10-20", "NCC-D6", (0, 0.4 / M))
		ghi_ncc("JV-D7", "2026-10-20", "NCC-D7", (0, 50))
		ghi_ncc("JV-D8", "2026-10-22", "NCC-D8", (0, 6, "", ""))
		for i, xu in enumerate((0.3, -0.1, -0.2)):
			ghi_ncc(f"JV-D9-{i}", "2026-10-01", "NCC-D9", (max(-xu, 0) / M, max(xu, 0) / M))
		ghi_ncc("PC-DA", "2026-10-20", "NCC-DA", (7, 0, "PC-DA", ""), loai=PHIEU)
		ghi_ncc("PT-DA", "2026-10-21", "NCC-DA", (0, 3, "PT-DA", None), loai=PHIEU)
		frappe.db.sql("DELETE FROM `tabPayment Ledger Entry` WHERE party IN ('NCC-D4', 'NCC-D8', 'NCC-DA') OR voucher_no IN ('PC-D5', 'JV-D6')")
		frappe.db.sql("DELETE FROM `tabGL Entry` WHERE party = 'NCC-D7'")
		for ma, thay, so, ct in DOI_TRU:
			t = trang_ncc(ma)
			co = ((t["outstanding"], t["overdue"], t["max_days"]), [tuple(x[k] for k in ("voucher", "kind", "date", "due_date", "days", "total", "owed")) for x in t["docs"]])
			dung = ((dong(so[0]), dong(so[1]), so[2]), [(*y[:5], *map(dong, y[5:])) for y in ct])
			c(f"{ma}: {thay}", co == dung, lech(co, dung))
		p = ds_ncc()
		frappe.db.sql("DELETE FROM `tabGL Entry` WHERE voucher_no = 'JV-D6'")   # hai nơi cố ý lệch sổ cái: cho khớp lại rồi mới so với sổ chi tiết
		frappe.db.sql("DELETE FROM `tabPayment Ledger Entry` WHERE party = 'NCC-D7'")
		sai = khop_ncc(ds_ncc())
		them = {k: round(p["ap"][k] - goc["ap"][k], 2) for k in ("total", "overdue")}
		c("danh sách và số tổng cũng tính như vậy: thêm 74 triệu còn nợ, 74 triệu quá hạn; nơi không nợ gì không có dòng", not sai and them == {
			"total": 74.0 * M, "overdue": 74.0 * M} and "NCC-D7" not in {r["supplier_id"] for r in p["suppliers"]}, sai[:3] or them)
	with tam():
		ghi_ncc("JV-LAC", "2026-10-01", None, (0, 2))
		p = ds_ncc()
		c("sổ cái có dòng nhà cung cấp không ghi mã: vẫn ra danh sách, tổng vẫn đủ", p["ap"]["total"] == 171.0 * M
			and [r["outstanding"] for r in p["suppliers"] if r["supplier_id"] == ""] == [2.0 * M], p["ap"]["total"])
	with tam():
		insert("Supplier", name="NCC-U", supplier_name="NCC-U")
		usd, vnd = {"currency": "USD", "party_account_currency": "USD"}, {"currency": "USD", "party_account_currency": "VND"}
		mua("HM-U1", "2026-10-10", "NCC-U", 50, "2026-11-04", grand_total=2000, outstanding_amount=2000, conversion_rate=25000, **usd)
		mua("HM-U2", "2026-10-10", "NCC-U", 3, "2026-11-04", currency="VND", party_account_currency="VND", conversion_rate=1)
		mua("HM-U3", "2026-09-01", "NCC-U", 26, "2026-10-01", grand_total=1000, conversion_rate=26000, **vnd)
		mua("HM-U4", "2026-09-01", "NCC-U", 52, "2026-10-01", grand_total=2000, outstanding_amount=2000, conversion_rate=26000, **usd)
		mua("HM-U5", "2026-09-01", "NCC-U", 1, "2026-10-01", conversion_rate=0, **usd)
		p = ds_ncc()
		cu, moi = goc["ap"]["due"], p["ap"]["due"]
		them = {k: round(moi[k] - cu[k], 2) for k in ("overdue_total", "overdue_count", "upcoming_total", "upcoming_count")}
		c("lịch trả: hoá đơn mà tài khoản phải trả ghi bằng USD thì đổi ra đồng theo tỷ giá trên hoá đơn; tài khoản bằng đồng, hay thiếu tỷ giá, thì để "
			"nguyên", them == {"overdue_total": 79.0 * M, "overdue_count": 3, "upcoming_total": 53.0 * M, "upcoming_count": 2}, them)
		co = [(r["due_date"], r["amount"]) for r in moi["rows"] if r["supplier"] == "NCC-U"]
		c("… cùng ngày hạn thì khoản nhiều tiền trước, so bằng đồng", co == [("2026-11-04", 50.0 * M), ("2026-11-04", 3.0 * M)], co)
	with tam():
		insert("Supplier", name="NCC-LT", supplier_name="NCC-LT")
		mua("HM-LT", "2026-09-01", "NCC-LT", 30, "2026-10-01", base_grand_total=30 * M - 400, base_rounding_adjustment=400, base_rounded_total=30 * M)
		co = [(x["total"], x["owed"]) for x in trang_ncc("NCC-LT")["docs"]]
		c("hoá đơn mua làm tròn: tổng hoá đơn là số đã làm tròn như sổ cái", co == [(30.0 * M, 30.0 * M)], co)


# ═══════════════════════════════════════════════════════════════════════════
# D. Sổ chi tiết
# ═══════════════════════════════════════════════════════════════════════════
SO_N1 = [  # ngày, loại, chứng từ, tăng nợ (debit), giảm nợ (credit), dư sau chứng từ
	("2026-11-05", "payment", "PT-N1-4", 0, 6, 100), ("2026-10-27", "invoice", "HD-N1-4", 11, 0, 106), ("2026-10-01", "invoice", "HD-N1-3", 40, 0, 95),
	("2026-09-10", "payment", "PT-N1-2", 0, 15, 55), ("2026-09-03", "entry", "JV-N1-GIAM", 0, 2, 70), ("2026-09-02", "entry", "JV-N1-CHENH", 5, 0, 72),
	("2026-08-05", "refund", "PC-N1-1", 5, 0, 67), ("2026-08-05", "return", "TH-N1-1", 0, 8, 62), ("2026-07-20", "invoice", "HD-N1-2", 50, 50, 70),
	("2026-06-15", "payment", "PT-N1-1", 0, 60, 70), ("2026-05-10", "invoice", "HD-N1-1", 100, 0, 130), ("2026-03-01", "opening", "JV-N1-DAU", 30, 0, 30)]
SO_C1 = [  # như trên, của nhà cung cấp: debit giảm nợ, credit tăng nợ
	("2026-11-03", "invoice", "HM-C1-5", 0, 12, 103), ("2026-10-16", "invoice", "HM-C1-4", 33, 33, 91), ("2026-10-14", "entry", "JV-C1-1", 0, 2, 91),
	("2026-10-13", "refund", "PT-C1-1", 0, 4, 89), ("2026-10-12", "payment", "PC-C1-2", 15, 0, 85), ("2026-10-10", "return", "HT-C1-2", 9, 0, 100),
	("2026-10-05", "invoice", "HM-C1-3", 0, 25, 109), ("2026-10-01", "return", "HT-C1-1", 6, 0, 84), ("2026-09-15", "invoice", "HM-C1-2", 0, 40, 90),
	("2026-07-05", "payment", "PC-C1-1", 50, 0, 50), ("2026-06-01", "invoice", "HM-C1-1", 0, 80, 100), ("2026-02-01", "opening", "JV-C1-DAU", 0, 20, 20)]
KY = [  # sổ của ai, từ, đến, điều cần thấy, (dư đầu, debit, credit, dư cuối), các dòng [a:b] của bảng trên
	("KH-N1", None, None, "không giới hạn: đủ sáu loại, chứng từ ghi ngày sau hôm nay cũng có", (0, 241, 141, 100), (0, 12)),
	("KH-N1", "2026-03-01", "2026-11-05", "đúng ngày của chứng từ đầu và cuối", (0, 241, 141, 100), (0, 12)),
	("KH-N1", "2026-03-02", None, "từ ngày sau chứng từ đầu", (30, 211, 141, 100), (0, 11)),
	("KH-N1", None, "2026-11-04", "đến trước chứng từ cuối một ngày", (0, 241, 135, 106), (1, 12)),
	("KH-N1", "2026-08-05", "2026-09-10", "một kỳ ở giữa, cả hai ngày biên", (70, 10, 25, 55), (3, 8)),
	("KH-N1", "2026-10-01", None, "từ ngày có hoá đơn", (55, 51, 6, 100), (0, 3)),
	("KH-N1", None, "2026-06-15", "đến ngày có phiếu thu", (0, 130, 60, 70), (9, 12)),
	("KH-N1", "2026-08-05", "2026-08-05", "một ngày hai chứng từ: nhập sau đứng trên", (70, 5, 8, 67), (6, 8)),
	("KH-N1", "2026-09-01", "2026-09-01", "ngày chỉ có bút toán chuyển qua chuyển lại: không dòng nào", (67, 0, 0, 67), (0, 0)),
	("KH-N1", "2026-09-20", "2026-09-21", "kỳ không có gì", (55, 0, 0, 55), (0, 0)),
	("KH-N1", None, "2026-02-28", "trước mọi chứng từ", (0, 0, 0, 0), (0, 0)),
	("KH-N1", "2027-01-01", None, "sau mọi chứng từ", (100, 0, 0, 100), (0, 0)),
	("NCC-1", None, None, "không giới hạn: đủ sáu loại", (0, 113, 216, 103), (0, 12)),
	("NCC-1", "2026-10-01", "2026-10-14", "một kỳ ở giữa, cả hai ngày biên", (90, 30, 31, 91), (2, 8)),
	("NCC-1", "2026-10-15", None, "từ ngày có bút toán chuyển qua chuyển lại", (91, 33, 45, 103), (0, 2)),
	("NCC-1", None, "2026-06-30", "đến 30/6", (0, 0, 100, 100), (10, 12)),
	("NCC-1", "2026-01-01", "2026-01-31", "trước mọi chứng từ: mọi số bằng 0", (0, 0, 0, 0), (0, 0))]


def doc_so(s):
	return tuple(s[k] for k in ("opening", "debit", "credit", "closing")), [tuple(r[k] for k in ("date", "kind", "voucher", "debit", "credit", "balance"))
		for r in s["rows"]], s["more"]


def dung_so(tong, dong_so, more=None):
	return tuple(map(dong, tong)), [(*x[:3], *map(dong, x[3:])) for x in dong_so], more and {"count": more[0], "balance": dong(more[1])}


def hai_so(c):
	print("D. Sổ chi tiết (get_customer_ledger, get_supplier_ledger)")
	bang = {"KH-N1": (so_khach, SO_N1), "NCC-1": (so_ncc, SO_C1)}
	for ma, tu, den, thay, tong, (a, b) in KY:
		s = bang[ma][0](ma, tu, den)
		co, dung = doc_so(s), dung_so(tong, bang[ma][1][a:b])
		c(f"{ma}, {tu or '…'} → {den or '…'}: {thay}", co == dung and (s["from_date"], s["to_date"]) == (tu, den), lech(co, dung) or (s["from_date"], s["to_date"]))
	co = [(r["voucher"], r["balance"]) for r in so_khach("KH-N9")["rows"]]
	dung = [(v, dong(n)) for v, n in (("PT-N9-1", 60), ("JV-N9-C", 80), ("JV-N9-D", 76), ("JV-N9-B", 80), ("JV-N9-A", 82), ("HD-N9-1", 80), ("JV-N9-DAU", 50))]
	c("trong một ngày: theo giờ nhập dòng sau cùng của chứng từ (C trên D), cùng giờ thì theo số chứng từ (B trên A)", co == dung, lech(co, dung))
	co = doc_so(so_khach("KH-N3"))
	c("bút toán đầu kỳ hai dòng, một dòng trống ô is_opening: vẫn một chứng từ, loại đầu kỳ",
		co == dung_so((0, 48, 0, 48), [("2026-01-15", "opening", "JV-N3-DAU", 48, 0, 48)]), co)
	co = doc_so(so_khach("KH-2V"))
	c("hoá đơn nhập nợ đầu kỳ: loại là đầu kỳ, không phải hoá đơn", co == dung_so((0, 4, 0, 4), [("2026-01-10", "opening", "HD-2V-DAU", 4, 0, 4)]), co)
	co, dung = doc_so(so_khach("COOP-1"))[0], (0.0, 113.0 * M, 48.0 * M, 65.0 * M)
	c("siêu thị: sổ là sổ cái (dư cuối 65), không phải số bảng kê (61)", co == dung, co)
	co = [doc_so(so_khach("KH-ADV"))[1][0][5], doc_so(so_ncc("NCC-2"))[1][0], doc_so(so_ncc("NCC-XOA"))[0][3], doc_so(so_khach(MA_LA))[0][3]]
	c("số dư âm khi trả trước (khách, nhà cung cấp); nhà cung cấp đã xoá và mã có ký tự lạ vẫn xem được sổ", co == [-10.0 * M,
		("2026-10-05", "payment", "PC-C2-1", 34.0 * M, 0.0, -34.0 * M), 17.0 * M, 2.0 * M], co)

	with tam():
		ghi("SO-1", "2026-10-20", "KH-N8", (3, 0), gio="08:00")
		ghi("SO-1", "2026-10-20", "KH-N8", (0, 3), loai=PHIEU, gio="09:00")
		ghi("JV-NGUOC", "2026-09-10", "KH-N8", (7, 0))
		ghi("JV-NGUOC", "2026-10-10", "KH-N8", (0, 7))
		ghi("JV-VUN1", "2026-10-21", "KH-N8", (0.004 / M, 0))
		ghi("JV-VUN2", "2026-10-21", "KH-N8", (0, 0.004 / M))
		co = doc_so(so_khach("KH-N8", "2026-09-02"))
	dung = dung_so((0, 10, 10, 0), [("2026-10-20", "payment", "SO-1", 0, 3, 0), ("2026-10-20", "entry", "SO-1", 3, 0, 3),
		("2026-10-10", "entry", "JV-NGUOC", 0, 7, 0), ("2026-09-10", "entry", "JV-NGUOC", 7, 0, 7)])
	c("hai chứng từ khác loại trùng số là hai dòng; huỷ bằng dòng ghi ngược ở ngày huỷ (Immutable Ledger của ERPNext) thì hiện ở cả hai ngày; chênh dưới "
		"nửa xu thì bỏ",
		co == dung, lech(co, dung))

	giu = cn_ct.MAX_ROWS
	try:
		for ma, tran, ky, tong, (a, b), more in (
				("KH-N1", 5, (None, None), (0, 241, 141, 100), (0, 5), (7, 72)), ("KH-N1", 11, (None, None), (0, 241, 141, 100), (0, 11), (1, 30)),
				("KH-N1", 12, (None, None), (0, 241, 141, 100), (0, 12), None), ("KH-N1", 2, ("2026-08-05", "2026-09-10"), (70, 10, 25, 55), (3, 5), (3, 72)),
				("NCC-1", 4, (None, None), (0, 113, 216, 103), (0, 4), (8, 85))):
			cn_ct.MAX_ROWS = tran
			co, dung = doc_so(bang[ma][0](ma, *ky)), dung_so(tong, bang[ma][1][a:b], more)
			c(f"{ma}, chỉ liệt kê {tran} chứng từ mới nhất{' của kỳ' if ky[0] else ''}: tổng vẫn đủ, "
				+ (f"còn {more[0]} chứng từ cũ hơn, dư trước dòng cuối {more[1]}" if more else "vừa đủ thì không còn gì"), co == dung, lech(co, dung))
	finally:
		cn_ct.MAX_ROWS = giu
	c("mặc định liệt kê 1.000 chứng từ", giu == 1000, giu)

	sai = []
	for ham, dau, ai in ((so_khach, 1, [x[0] for x in KHACH]), (so_ncc, -1, [*(x[0] for x in NCC), "NCC-XOA"])):
		for ma in ai:
			ca = ham(ma)["closing"]
			for ngay, sau in (("2026-08-04", "2026-08-05"), ("2026-09-15", "2026-09-16"), ("2026-10-27", "2026-10-28")):
				truoc, tiep = ham(ma, None, ngay), ham(ma, sau)
				if truoc["closing"] != tiep["opening"] or tiep["closing"] != ca or truoc["opening"] or so_dung(truoc, dau) or so_dung(tiep, dau):
					sai.append((ma, ngay, truoc["closing"], tiep["opening"], so_dung(truoc, dau), so_dung(tiep, dau)))
	c("cắt sổ của mọi người ở ba ngày: dư cuối kỳ trước = dư đầu kỳ sau, mỗi kỳ tự khớp, kỳ sau kết thúc ở số dư của cả sổ", not sai, sai[:3])
	c("bảy câu đọc sổ cái của một người buộc MariaDB đọc tabGL Entry trước, tabAccount sau (đọc ngược lại, bản 10.11 có lúc báo lỗi 1032)",
		(co := thu_tu_doc()) == [(True, "tabGL Entry")] * 7, co)
	with tam():
		frappe.db.sql("DELETE FROM `tabPayment Ledger Entry` WHERE party = 'NCC-1'")   # một nhà gộp theo sổ cái, những nhà khác theo Payment Ledger Entry

		def het():
			return [ds_khach(), ds_ncc(), trang("KH-N1"), trang("COOP-1"), so_khach("KH-N1"), trang_ncc("NCC-1"), trang_ncc("NCC-2"), so_ncc("NCC-1")]
		che, thuong = frappe.db.sql("SELECT @@SESSION.sql_mode")[0][0], het()
		frappe.db.sql("SET SESSION sql_mode = %s", (f"{che},ONLY_FULL_GROUP_BY",))
		try:
			chat = het()
		except Exception as e:  # noqa: BLE001
			chat = repr(e)
		finally:
			frappe.db.sql("SET SESSION sql_mode = %s", (che,))
	c("cơ sở dữ liệu bật ONLY_FULL_GROUP_BY: mọi câu vẫn chạy, cùng kết quả", chat == thuong, lech(chat, thuong))


def thu_tu_doc():
	"""(có STRAIGHT_JOIN, bảng được đọc trước theo EXPLAIN) ở mỗi câu của hai trang, hai sổ có đọc tabGL Entry kèm tabAccount."""
	goc, cau = frappe.db.sql, []
	with tam():
		goc("DELETE FROM `tabPayment Ledger Entry`")   # để trang nhà cung cấp phải gộp theo sổ cái
		frappe.db.sql = lambda q, v=(), **k: (cau.append((q, v)), goc(q, v, **k))[1]
		try:
			cn_ct.get_customer("KH-N1", refresh=1)
			cn_ct.get_customer_ledger("KH-N1", "2026-08-05", refresh=1)
			cn_ct.get_supplier("NCC-1", refresh=1)
			cn_ct.get_supplier_ledger("NCC-1", refresh=1)
		finally:
			frappe.db.sql = goc
	bang = {"gle": "tabGL Entry", "t": "tabGL Entry", "acc": "tabAccount"}
	return [(bool(re.search(r"`tabGL Entry` \w+ STRAIGHT_JOIN `tabAccount` acc", " ".join(q.split()))),
		next(bang[r.table] for r in goc("EXPLAIN " + q, v, as_dict=True) if r.table in bang)) for q, v in cau if "tabGL Entry" in q and "tabAccount" in q]


# ═══════════════════════════════════════════════════════════════════════════
# E. Mã và ngày gửi lên
# ═══════════════════════════════════════════════════════════════════════════
def ma_va_ngay(c):
	print("E. Mã và ngày gửi lên")
	khach2, ncc2 = (cn_ct.get_customer, cn_ct.get_customer_ledger), (cn_ct.get_supplier, cn_ct.get_supplier_ledger)
	c("mã viết hoa thường khác, dư dấu cách cuối: vẫn là khách đó, trả về mã chuẩn", all(trang(x) == trang("KH-N1") and so_khach(x) == so_khach("KH-N1")
		for x in ("kh-n1", "KH-N1  ", "Kh-n1 ")), trang("kh-n1 ")["profile"])
	c("nhà cung cấp cũng vậy, kể cả nơi đã xoá hồ sơ", all(trang_ncc(x) == trang_ncc(y) and so_ncc(x) == so_ncc(y)
		for x, y in (("ncc-1 ", "NCC-1"), ("ncc-xoa ", "NCC-XOA"))), trang_ncc("ncc-xoa ")["profile"])
	la = ("KH-KHONG-CO", "", " ", None, 0, 1, 12.5, "KH-N%", "KH-N_", "%", "KH-N1' OR '1'='1", "KH-N1\\", "' \" % / \\", '{"name": "KH-N1"}', {"name": "KH-N1"},
		["like", "%"], ["!=", ""], ("in", ("KH-N1", "KH-N2")))
	sai = [(f.__name__, x, e) for f in khach2 for x in la if (e := loi_cua(f, x)) != KHONG_KHACH]
	c("mã không có, trống, số, dấu nháy, ký tự đại diện, dict hay danh sách điều kiện: \"Không tìm thấy khách này.\", không lỗi lạ, không ra khách khác",
		not sai, sai[:4])
	doi = ("ValidationError", "Cách tính nợ siêu thị vừa đổi. Tải lại trang để xem.")
	co = [loi_cua(cn_ct.get_customer, ma, **k) for ma in ("COOP-1", "KH-S3") for k in ({}, {"v": 1}, {"v": "1"}, {"v": "rác"}, {"v": 2}, {"v": "2"})]
	co += [loi_cua(cn_ct.get_customer, ma) for ma in ("KH-N1", "KH-ADV")]
	c("tab mở từ trước lần cập nhật (không gửi v) xem một siêu thị: bảo tải lại trang, vì tab đó còn ghi nợ theo bảng kê; khách khác vẫn xem được",
		co == [doi, doi, doi, doi, None, None] * 2 + [None, None], co)
	c("khách đã xoá, và mã của nhà cung cấp, không phải mã khách", all(loi_cua(f, x) == KHONG_KHACH for f in khach2 for x in ("KH-XOA", "NCC-1")))
	with tam():
		ghi_ncc("JV-TRONG", "2026-09-01", "", (0, 44))
		sai = [(f.__name__, x, e) for f in ncc2 for x in (*la, "KH-N1") if (e := loi_cua(f, x)) != KHONG_NCC]
	c("nhà cung cấp cũng vậy: \"Không tìm thấy nhà cung cấp này.\", kể cả khi sổ cái có dòng không ghi mã; mã của khách không phải mã nhà cung cấp",
		not sai, sai[:4])

	hai = ((cn_ct.get_customer_ledger, "KH-N1"), (cn_ct.get_supplier_ledger, "NCC-1"))
	xau = ("1", "5/2026", "2026-02-30", "2026-1-5", 20261027, 5, "20261027", "27/10/2026", "2026-13-01", "0000-00-00", "2026-10-27 08:00:00",
		" 2026-10-27", "2026-10-27\n", "２０２６-10-27", "hôm nay", ["2026-10-27"], {"a": 1}, True)
	sai = [(f.__name__, o, x, e) for f, ma in hai for o in ("from_date", "to_date") for x in xau
		if (e := loi_cua(f, ma, **{o: x})) != ("ValidationError", "Ngày không hợp lệ.")]
	c("ngày sai dạng ở ô nào cũng báo \"Ngày không hợp lệ.\", không tự đoán ra một ngày khác", not sai, sai[:4])
	nguoc = [loi_cua(f, ma, "2026-10-02", "2026-10-01") for f, ma in hai]
	c("từ ngày sau đến ngày: \"Từ ngày phải trước đến ngày.\"", nguoc == [("ValidationError", "Từ ngày phải trước đến ngày.")] * 2, nguoc)
	c("ô ngày để trống (chuỗi rỗng, None) là không giới hạn; trả về null",
		so_khach("KH-N1", "", "") == so_khach("KH-N1") and so_ncc("NCC-1", None, "")["to_date"] is None)


# ═══════════════════════════════════════════════════════════════════════════
# F. Cài đặt khác của Kế toán
# ═══════════════════════════════════════════════════════════════════════════
def cai_dat_khac(c):
	print("F. Cài đặt khác của Kế toán (Ketoan Portal Settings)")
	cai_dat(receivable_account=THU2)
	d, _p = moi_nguoi(c, "chỉ một tài khoản phải thu (1312)")
	co = (bang_khach(d), d["advances"], d["kpis"]["over_limit"], doc_trang(trang("DL-1")), doc_so(so_khach("DL-1")), so_khach("KH-N1")["rows"])
	dung = (ra_dong([("DL-1", "Lữ hành thử 01", "dulich", None, False, 5, 5, 104, (0, 0, 0, 0, 5, 0), None, False)]), [], 0,
		dung_trang((5, 0, 5, 0, 0, 5, 104), [("HD-DL1-1", "2026-06-15", "2026-07-15", 104, 20, 5)]),
		dung_so((0, 5, 0, 5), [("2026-07-01", "entry", "JV-DL1-1", 5, 0, 5)]), [])
	c("tài khoản phải thu khai ở cài đặt: danh sách, trang, sổ, hạn mức đều chỉ đọc tài khoản đó, siêu thị cũng vậy", co == dung, lech(co, dung))
	co, dung = bang_chuoi(d), chuoi_dong([("Chuỗi thử A", 0, 0, 0, 0, 0, 0, 61, 36), ("Chuỗi thử B", 0, 0, 0, 0, 0, 0, 51, 21),
		("Chưa gán chuỗi", 0, 0, 0, 0, 0, 0, 7, 0)])
	c("… chuỗi chỉ còn nợ ở bảng kê vẫn có dòng để đối chiếu; bản không có detail thì không", co == dung and cn.get_receivables(1)["chains"] == {"rows": []},
		lech(co, dung))
	c("… đối chiếu với sổ cái cũng chỉ tính tài khoản đó, tài khoản kia vẫn kể ra kèm số dư", d["ledger"] == {"balance": 5.0 * M, "later": 0.0,
		"no_customer": 0.0, "accounts": [{"account": THU, "balance": 2260.0 * M, "counted": False}, {"account": THU2, "balance": 5.0 * M, "counted": True}]},
		d["ledger"])
	with tam():
		cai_dat(receivable_account=TK_KHAC)
		d = ds_khach()
		co = (khop_so_cai(d), d["kpis"]["receivable"], d["ledger"]["no_customer"], [(a["account"], a["balance"], a["counted"]) for a in d["ledger"]["accounts"]])
		c("… tài khoản khai không mang loại phải thu: vẫn đối chiếu được (khách 777, một nhà cung cấp −777)", co == ([], 777.0 * M, -777.0 * M,
			[(THU, 2260.0 * M, False), (THU2, 5.0 * M, False), (TK_KHAC, 0.0, True)]), co)
	cai_dat()
	with tam():
		insert("Account", name="1313 - HGC", account_name="1313", account_type="Receivable", company=C)
		ghi("JV-LE-1", "2026-10-05", "KH-ADV", (0, 3000), account="1313 - HGC")
		ghi("JV-LE-2", "2026-11-05", None, (9, 0), party_type=None)   # không gắn khách nào, ghi ngày sau
		d = ds_khach()
		co = (khop_so_cai(d), d["ledger"]["no_customer"], d["ledger"]["later"], [a["account"] for a in d["ledger"]["accounts"]])
		c("đối chiếu với sổ cái: bút toán không gắn khách mà ghi ngày sau thì không vào khoản nào; tài khoản dư nhiều xếp trước, kể cả dư có",
			co == ([], 683.0 * M, -2.0 * M, ["1313 - HGC", THU, THU2]), co)
	with tam():
		frappe.db.sql("UPDATE `tabCustomer` SET customer_group = 'Khách hàng lớn' WHERE customer_group = 'MT'")
		insert("Customer Group", name="Khách hàng lớn", customer_group_name="Khách hàng lớn")
		cai_dat(mt_customer_group="Khách hàng lớn")
		d, t = ds_khach(), trang("COOP-1")
		co = (cn.channel_of("Khách hàng lớn"), khop_khach(d), khop_so_cai(d), [c["receivable"] for c in d["channels"] if c["key"] == "mt"],
			sum(r["statement"] for r in d["chains"]["rows"]), t["meta"]["basis"], t["profile"]["channel_label"])
		c("nhóm siêu thị theo cài đặt của Kế toán, tên gì cũng được, kể cả nhóm không nằm trong kênh MT", co == ("khac", [], [], [157.0 * M], 119.0 * M, "statement", "MT"), co)
	cai_dat(mt_customer_group="mt")
	d, t = ds_khach(), trang("COOP-1")
	c("tên nhóm siêu thị ở cài đặt gõ khác chữ hoa, chữ thường: vẫn là nhóm đó, như Kế toán, ở danh sách, ở bảng theo chuỗi và ở trang",
		bang_khach(d) == ra_dong(DS_KHACH) and bang_chuoi(d) == chuoi_dong(CAC_CHUOI) and t["meta"]["basis"] == "statement", (bang_chuoi(d), t["meta"]))
	cai_dat(aging_bucket_1=15, aging_bucket_2=45, aging_bucket_3=75, invoice_due_days=30)
	t, r = trang("KH-N2"), next(r for r in ds_khach()["customers"] if r["customer_id"] == "KH-N2")
	c("tuổi nợ 15 / 45 / 75, hạn mặc định 30 ngày: hoá đơn trống hạn 01/10 thành còn hạn 4 ngày và đứng đầu; trang và danh sách cùng chia lại",
		(t["buckets"], t["overdue"], t["meta"]["due_days"]) == (dict(zip(O, map(dong, (11, 4, 48, 192, 768, 0)))), 1012.0 * M, 30) and t["buckets"] == r["buckets"]
		and t["bills"][0] == {"name": "HD-N2-3", "posting_date": "2026-10-01", "due_date": "2026-10-31", "days": -4, "total": 8.0 * M, "owed": 8.0 * M}
		and [x["label"] for x in t["meta"]["buckets"]] == ["Trong hạn", "1–15 ngày", "16–45 ngày", "46–75 ngày", ">75 ngày", "Chưa rõ hạn"],
		(t["buckets"], t["meta"]))
	t = trang_ncc("NCC-1")
	c("… nhà cung cấp cũng vậy: 22, 17 ngày sang ô 16–45", t["buckets"] == dict(zip(O, map(dong, (12, 25, 9, 0, 57, 0)))), t["buckets"])
	cai_dat(aging_bucket_1=0, aging_bucket_2=None, aging_bucket_3=0, invoice_due_days=0)
	t = trang("KH-N2")
	c("cài đặt trống hoặc 0: 30 / 60 / 90 và 30 ngày",
		(t["buckets"], t["meta"]["due_days"]) == (dict(zip(O, map(dong, (11, 20, 96, 384, 512, 0)))), 30), t["buckets"])
	cai_dat(enable_credit_limit_alert=0)
	d, t = ds_khach(), trang("KH-N1")
	c("tắt cảnh báo hạn mức: không ai bị coi là vượt, hạn mức vẫn hiện", not any(r["over_limit"] for r in d["customers"]) and d["kpis"]["over_limit"] == 0
		and [r["credit_limit"] for r in d["customers"]] == [dong(x[9]) for x in DS_KHACH] and (t["credit_limit"], t["over_limit"]) == (99.0 * M, False), d["kpis"])
	goc, xoa, loi_nhan = frappe.db.get_single_value, frappe.clear_last_message, []

	def ketoan_cu(dt, o, **k):
		if o == "enable_credit_limit_alert":
			loi_nhan.append(o)  # như frappe.throw thật: để lại một lời báo, trình duyệt sẽ bật nó lên
			frappe.throw("Field không có")
		return goc(dt, o, **k)
	frappe.db.get_single_value, frappe.clear_last_message = ketoan_cu, lambda: loi_nhan and loi_nhan.pop()
	try:
		co = (trang("KH-N1")["over_limit"], loi_nhan)
	finally:
		frappe.db.get_single_value, frappe.clear_last_message = goc, xoa
	c("ketoan bản cũ chưa có ô bật tắt cảnh báo: coi như bật, không để lại lời báo lỗi nào", co == (True, []), co)
	cai_dat(default_company=C2)
	d, p, t, s = ds_khach(), ds_ncc(), trang("KH-N1"), so_khach("KH-N1")
	co = (bang_khach(d), d["advances"], [(r["supplier_id"], r["outstanding"]) for r in p["suppliers"]], doc_trang(t), (t["credit_limit"], t["over_limit"]),
		doc_so(s)[0], doc_so(so_ncc("NCC-1"))[0], trang_ncc("NCC-1")["outstanding"], trang("KH-N4")["credit_limit"], trang("COOP-1")["bills"])
	hang = ("KH-N1", "NPP Thử 01", "npp", None, False, 888, 0, 0, (500, 0, 0, 0, 0, 388), 1, True)   # hoá đơn 500 hạn 31/12, còn lại chưa rõ
	dung = (ra_dong([hang]), [], [("NCC-1", 888.0 * M)],
		dung_trang((888, 0, 0, 388, 400, 888, 0), [("HD-N1-CTY", "2026-10-26", "2026-12-31", -65, 500, 500)]), (1.0 * M, True),
		(0.0, 888.0 * M, 0.0, 888.0 * M), (0.0, 0.0, 888.0 * M, 888.0 * M), 888.0 * M, 1.0 * M, [])
	c("công ty mặc định là công ty khác: mọi số (nợ, hoá đơn, tiền chưa gắn, hạn mức, bảng kê, hai sổ) là của công ty đó", co == dung, lech(co, dung))
	nhu_cu("công ty khác")
	cai_dat()


# ═══════════════════════════════════════════════════════════════════════════
# G. Bảng kê chuỗi hỏng hoặc không có
# ═══════════════════════════════════════════════════════════════════════════
KHONG_BANG_KE = [  # bốn siêu thị khi không dùng được bảng kê: số nợ không đổi, rải vào hoá đơn như khách khác, hạn trống = ngày hoá đơn + 20
	("COOP-1", "Siêu thị thử 01", "mt", None, False, 65, 51, 53, (14, 27, 24, 0, 0, 0), 62, True),
	("KH-S2", "Siêu thị thử 02", "mt", None, False, 51, 51, 52, (0, 21, 30, 0, 0, 0), None, False),
	("KH-S5", "Siêu thị thử 05", "mt", None, False, 29, 29, 45, (0, 0, 29, 0, 0, 0), None, False),
	("KH-S4", "Siêu thị thử 04", "mt", None, False, 12, 12, 17, (0, 12, 0, 0, 0, 0), 10, True)]
COOP_FIFO = ((65, 0, 51, 0, 0, 65, 53), [("HD-S1-7", "2026-10-30", "2026-11-19", -23, 4, 4), ("HD-S1-4", "2026-10-10", "2026-10-30", -3, 10, 10),
	("HD-S1-2", "2026-09-27", "2026-10-17", 10, 18, 18), ("HD-S1-3", "2026-09-26", "2026-10-16", 11, 9, 9), ("HD-S1-1", "2026-08-15", "2026-09-04", 53, 50, 24)])


def khong_bang_ke(c, o_dau, loi=None):
	"""Không dùng được bảng kê: phải thu, trả trước vẫn là số dư sổ cái, chỉ tuổi nợ của siêu thị đổi, đúng như KHONG_BANG_KE; không có phần theo chuỗi."""
	d, _p = moi_nguoi(c, o_dau)
	co = ([r for r in bang_khach(d) if r[2] == "mt"], d["chains"], d["meta"]["mt"], doc_trang(trang("COOP-1")), trang("COOP-1")["meta"]["basis"],
		[r["amount"] for r in d["advances"] if r["customer_id"] == "KH-S3"], trang("KH-S3")["advance"])
	dung = (ra_dong(KHONG_BANG_KE), None, {"error": loi, "group": "MT", "basis": None}, dung_trang(*COOP_FIFO), "gl", [3.0 * M], 3.0 * M)
	c(f"{o_dau}: siêu thị rải vào hoá đơn như khách khác, ở danh sách và ở trang", co == dung, lech(co, dung))
	co = {ma: trang(ma)["meta"]["mt_error"] for ma in ("COOP-1", "KH-S3", "KH-S5", "KH-N1")}
	c(f"{o_dau}: trang của siêu thị {'báo' if loi else 'không báo'} là không đọc được bảng kê; siêu thị ở nhóm con và khách khác thì không liên quan",
		co == {"COOP-1": bool(loi), "KH-S3": bool(loi), "KH-S5": False, "KH-N1": False}, co)
	co = [d["kpis"][k] for k in ("receivable", "advances", "overdue", "unknown")] + [d["ledger"]["balance"]]
	c(f"{o_dau}: phải thu 1.605, trả trước 25 không đổi; quá hạn 1.221 + 143 + 20 + 3 = 1.387, chưa rõ hạn 83",
		co == [1_605_000_000.51, 25_000_001.41, 1387.0 * M, 83.0 * M, 2265.0 * M], co)


def bang_ke(c):
	print("G. Bảng kê chuỗi hỏng hoặc không có")

	def hong(*a, **k):
		raise RuntimeError("hỏng")
	for ten in ("_fetch", "_enrich", "_rollup", "_customer_chain_map"):   # _rollup trở đi: hỏng khi đã đọc xong hoá đơn, vẫn bỏ cả phần đã đọc
		goc = getattr(mt_debt, ten)
		setattr(mt_debt, ten, hong)
		try:
			frappe.LOGGED.clear()
			trang("COOP-1"), ds_khach()
			nhat_ky = [a[1] for a, k in frappe.LOGGED]
			c(f"hàm {ten} của ketoan ném lỗi: trang và danh sách ghi mỗi nơi một dòng nhật ký, không ném ra ngoài",
				nhat_ky == ["bc.cn MT theo bảng kê"] * 2, nhat_ky)
			if ten in ("_fetch", "_rollup"):
				khong_bang_ke(c, f"bảng kê hỏng ở {ten}", "error")
		finally:
			setattr(mt_debt, ten, goc)
	frappe.LOGGED.clear()
	thieu = []
	for ten in ("_fetch", "_enrich", "_rollup", "_orphan_returns", "_customer_chain_map", "einv_available"):
		goc = getattr(mt_debt, ten)
		delattr(mt_debt, ten)
		try:
			d, t = ds_khach(), trang("COOP-1")
			thieu.append((ten, d["chains"], d["meta"]["mt"], d["kpis"]["receivable"], [r for r in bang_khach(d) if r[2] == "mt"] == ra_dong(KHONG_BANG_KE), t["meta"]["basis"]))
		finally:
			setattr(mt_debt, ten, goc)
	c("ketoan bản khác thiếu một hàm bất kỳ: như chưa có bảng kê, không ném lỗi, không ghi nhật ký", not frappe.LOGGED and all(x[1:] == (None,
		{"error": None, "group": "MT", "basis": None}, 1_605_000_000.51, True, "gl") for x in thieu), (thieu, frappe.LOGGED[:1]))
	that = mt_debt._rollup
	mt_debt._rollup = lambda rows: {k: v for k, v in that(rows).items() if k != "pending_review"}
	try:
		khong_bang_ke(c, "ketoan đổi hình dạng số trả về, tổng hợp thiếu một số", "error")
		mt_debt._rollup = lambda rows: {**that(rows), "chains": [{"chain": "Chuỗi thử A", "amount": 1.0}]}
		d = ds_khach()
		c("dòng của chuỗi thiếu một số: cũng là đọc hỏng, màn vẫn ra số", d["meta"]["mt"]["error"] == "error" and d["chains"] is None and d["kpis"]["receivable"] == 1_605_000_000.51,
			(d["meta"]["mt"], d["kpis"]["receivable"]))
	finally:
		mt_debt._rollup = that
	frappe.LOGGED.clear()
	frappe.db.sql("RENAME TABLE `tabMT Payment Advice Line` TO `tabMT Payment Advice Line_cat`")
	try:
		khong_bang_ke(c, "chưa có bảng của bảng kê")
	finally:
		frappe.db.sql("RENAME TABLE `tabMT Payment Advice Line_cat` TO `tabMT Payment Advice Line`")
	loai = frappe.db.sql("SELECT * FROM `tabDocType` WHERE name = 'Ketoan Portal Settings'", as_dict=True)[0]
	frappe.db.sql("DELETE FROM `tabDocType` WHERE name = 'Ketoan Portal Settings'")
	frappe.INSTALLED_APPS.remove("ketoan")
	try:
		d, _p = moi_nguoi(c, "không cài app ketoan")
		co = [r for r in bang_khach(d) if r[0] == "COOP-1"]
		dung = ra_dong([("COOP-1", "Siêu thị thử 01", "mt", None, False, 65, 33, 43, (32, 9, 24, 0, 0, 0), 62, True)])
		c("không cài app ketoan: công ty lấy ở Global Defaults, hạn mặc định 30 ngày, siêu thị như khách khác (trong hạn 32, 1–30 ngày 9, 31–60 ngày 24)",
			co == dung and d["meta"]["company"] == C and trang("COOP-1")["meta"]["due_days"] == 30, lech(co, dung))
	finally:
		frappe.INSTALLED_APPS.append("ketoan")
		insert("DocType", **loai)
	c("không có bảng kê, không có ketoan: không phải lỗi nên không ghi nhật ký", frappe.LOGGED == [], frappe.LOGGED[:2])
	t = trang("COOP-1")
	c("trả lại như cũ: hoá đơn của siêu thị theo bảng kê", bang_khach(ds_khach()) == ra_dong(DS_KHACH) and (t["meta"]["basis"], t["meta"]["mt_error"]) == ("statement", False),
		t["meta"])


# ═══════════════════════════════════════════════════════════════════════════
# H. Quyền, I. Cache
# ═══════════════════════════════════════════════════════════════════════════
MOI_HAM = {  # tên: (cách gọi, mảng báo cáo)
	"danh sách khách": (functools.partial(cn.get_receivables, detail=1), "cong-no"), "trang khách": (functools.partial(cn_ct.get_customer, "KH-N1"), "cong-no"),
	"sổ khách": (functools.partial(cn_ct.get_customer_ledger, "KH-N1"), "cong-no"),
	"danh sách nhà cung cấp": (functools.partial(cn.get_payables, detail=1), "phai-tra"),
	"trang nhà cung cấp": (functools.partial(cn_ct.get_supplier, "NCC-1"), "phai-tra"),
	"sổ nhà cung cấp": (functools.partial(cn_ct.get_supplier_ledger, "NCC-1"), "phai-tra")}
NHO_TAM = {"danh sách khách", "danh sách nhà cung cấp"}   # chỉ hai method này nhớ tạm; trang và sổ của một người luôn tính mới


def quyen(c):
	print("H. Quyền")
	single("BC Settings", cache_ttl=300)
	frappe.cache().store.clear()
	try:
		for t in NHO_TAM:   # bản của người xem nằm sẵn trong cache: người không có quyền cũng không được lấy
			MOI_HAM[t][0]()
		nong = {t: MOI_HAM[t][0]()["meta"]["cached"] for t in NHO_TAM}
		frappe.session.user = LA
		chan = {t: loi_cua(f) for t, (f, _m) in MOI_HAM.items()}
		c("người không có vai BC bị chặn ở mọi method, kể cả khi đã có bản trong cache",
			all(nong.values()) and set(chan.values()) == {("PermissionError", "Không có quyền")}, (nong, chan))
		do = {loi_cua(f, *a) for f, a in ((cn_ct.get_customer, ("KH-KHONG-CO",)), (cn_ct.get_customer_ledger, ("KH-KHONG-CO",)),
			(cn_ct.get_customer_ledger, ("KH-N1", "rác")), (cn_ct.get_supplier, ("KH-KHONG-CO",)), (cn_ct.get_supplier_ledger, ("KH-KHONG-CO",)),
			(cn_ct.get_supplier_ledger, ("NCC-1", "2026-10-02", "2026-10-01")))}
		c("… chặn trước khi tra mã, xét ngày: người lạ không dò được mã nào có thật", do == {("PermissionError", "Không có quyền")}, do)
		for mang in ("cong-no", "phai-tra"):
			single("BC Settings", hidden_sections=mang)
			frappe.session.user = XEM
			an = {t: loi_cua(f) for t, (f, _m) in MOI_HAM.items()}
			frappe.session.user = "Administrator"
			qt = {t: loi_cua(f) for t, (f, _m) in MOI_HAM.items()}
			bi_an = ("PermissionError", "Mảng báo cáo này đang được quản trị ẩn.")
			c(f"ẩn mảng {mang}: người xem bị chặn đúng ba method của mảng đó (kể cả khi còn cache), quản trị vẫn xem",
				an == {t: bi_an if m == mang else None for t, (_f, m) in MOI_HAM.items()} and not any(qt.values()), (an, qt))
	finally:
		frappe.session.user = XEM
		single("BC Settings", hidden_sections="", cache_ttl=0)
		frappe.cache().store.clear()


def cache(c):
	print("I. Cache")
	single("BC Settings", cache_ttl=300)
	frappe.cache().store.clear()
	so_cua = {"danh sách khách": lambda d: d["kpis"]["receivable"], "trang khách": lambda d: d["receivable"], "sổ khách": lambda d: d["closing"],
		"danh sách nhà cung cấp": lambda d: d["ap"]["total"], "trang nhà cung cấp": lambda d: d["outstanding"], "sổ nhà cung cấp": lambda d: d["closing"]}
	dung = {"danh sách khách": 1_605_000_000.51, "trang khách": 100.0 * M, "sổ khách": 100.0 * M, "danh sách nhà cung cấp": 169.0 * M,
		"trang nhà cung cấp": 103.0 * M, "sổ nhà cung cấp": 103.0 * M}
	with tam():
		moi, lai = {t: f() for t, (f, _m) in MOI_HAM.items()}, {t: f() for t, (f, _m) in MOI_HAM.items()}
		co = [(moi[t]["meta"].pop("cached"), lai[t]["meta"].pop("cached")) for t in sorted(NHO_TAM)]
		nho = [k for k in frappe.cache().store if k.startswith("bc:cn")]
		c("danh sách: lần đầu tính, lần sau lấy bản cache, như bản vừa tính; trang và sổ của một người không nằm trong cache",
			co == [(False, True)] * 2 and moi == lai and len(nho) == 2, (co, [t for t in moi if moi[t] != lai[t]], nho))
		if CU:   # vừa cập nhật app: bản nhớ tạm tính theo cách cũ còn nằm trong cache, không được trả ra cho người xem
			frappe.cache().store.clear()
			CU.get_receivables(detail=1), CU.get_receivables(), CU.get_payables(detail=1)
			co = [cn.get_receivables(detail=1)["meta"]["cached"], cn.get_receivables()["meta"]["cached"], cn.get_payables(detail=1)["meta"]["cached"]]
			c("bản nhớ tạm của cách tính cũ không được dùng lại", co == [False] * 3, co)
			for t in NHO_TAM:
				MOI_HAM[t][0]()
		ghi("JV-THEM", "2026-10-26", "KH-N1", (1, 0))
		ghi_ncc("JV-THEM", "2026-10-26", "NCC-1", (0, 1))
		ngay = {t: so_cua[t](f()) for t, (f, _m) in MOI_HAM.items()}
		c("sổ cái thêm 1 triệu: danh sách còn số cũ, trang và sổ của một người cùng thấy ngay, không có hai số nợ trên một trang",
			ngay == {t: v + (0 if t in NHO_TAM else M) for t, v in dung.items()}, ngay)
		tinh = {t: [(d["meta"]["cached"], so_cua[t](d)) for r in ("1", 0) for d in (MOI_HAM[t][0](refresh=r),)] for t in NHO_TAM}
		c("refresh=1 (chữ \"1\" như trình duyệt gửi): danh sách tính lại, lần sau thấy số mới",
			tinh == {t: [(False, dung[t] + M), (True, dung[t] + M)] for t in NHO_TAM}, tinh)
	def con():
		"""Bốn bản danh sách (phải thu, phải trả; không và có detail) còn nằm trong cache không."""
		return [[f(**k)["meta"]["cached"] for k in ({}, {"detail": 1})] for f in (cn.get_receivables, cn.get_payables)]

	con()
	mot_ben = []
	for f, k in ((cn.get_receivables, {"detail": 1}), (cn.get_receivables, {}), (cn.get_payables, {"detail": 1}), (cn.get_payables, {})):
		con()
		f(refresh="1", **k)
		mot_ben.append(con())
	c("Làm mới ở danh sách (bản màn hình đọc) thì bản ô hỏi của Trợ lý AI đọc cũng tính lại, và ngược lại; bên phải trả, phải thu kia giữ nguyên",
		mot_ben == [[[False, True], [True, True]], [[True, False], [True, True]], [[True, True], [False, True]], [[True, True], [True, False]]], mot_ben)
	with tam():
		con()
		nguyen = con()
		for t in set(MOI_HAM) - NHO_TAM:
			MOI_HAM[t][0]()
		so_refresh = [MOI_HAM[t][0](refresh="1") and con() for t in ("sổ khách", "sổ nhà cung cấp", "trang khách", "trang nhà cung cấp")]
		c("Làm mới ở trang một người: danh sách của bên đó (có và không có detail) tính lại, danh sách bên kia giữ nguyên; xem thường, xem sổ thì không bỏ gì",
			nguyen == [[True] * 2] * 2 and so_refresh == [[[True] * 2] * 2] * 2 + [[[False] * 2, [True] * 2], [[True] * 2, [False] * 2]], (nguyen, so_refresh))
	try:
		co = [("customers" in d, d["meta"]["cached"]) for k in ({}, {"detail": 1}, {}, {"detail": 1}) for d in (cn.get_receivables(**k),)]
		co += [("suppliers" in d, d["meta"]["cached"]) for k in ({"detail": 1}, {}, {"detail": 1}, {}) for d in (cn.get_payables(**k),)]
		c("có detail và không có detail là hai bản cache riêng, gọi kiểu nào trước cũng vậy", co == [(False, False), (True, False), (False, True), (True, True),
			(True, False), (False, False), (True, True), (False, True)], co)
		utils.FAKE_TODAY = date(2026, 10, 28)
		co = [(d["meta"].get("cached", False), d["meta"]["as_of"])
			for d in (cn.get_receivables(detail=1), cn.get_payables(detail=1), cn_ct.get_customer("KH-N1"), cn_ct.get_supplier("NCC-1"))]
		c("sang ngày mới: không lấy bản của hôm qua, vì tuổi nợ đã khác", co == [(False, "2026-10-28")] * 4 and cn_ct.get_customer("KH-N1")["max_days"] == 100, co)
		utils.FAKE_TODAY = HOM_NAY
		cai_dat(default_company=C2)
		co = [MOI_HAM[t][0]()["meta"]["cached"] for t in NHO_TAM]
		c("đổi công ty mặc định: không lấy bản của công ty trước", co == [False] * 2 and cn_ct.get_customer("KH-N1")["gl_balance"] == 888.0 * M
			and cn_ct.get_supplier_ledger("NCC-1")["closing"] == 888.0 * M, co)
	finally:
		utils.FAKE_TODAY = HOM_NAY
		cai_dat()
		single("BC Settings", cache_ttl=0)
		frappe.cache().store.clear()


# ═══════════════════════════════════════════════════════════════════════════
# K. Tiền lẻ
# ═══════════════════════════════════════════════════════════════════════════
def tien_le(c):
	"""Số ở mục này tính bằng ĐỒNG, chọn sao cho mọi phép cộng trừ bằng số thực đều dư ra vài phần tỉ đồng; năm chứng từ có ba chữ số lẻ (đổi từ
	ngoại tệ). Bản trả về vẫn phải tròn tới xu."""
	print("K. Tiền lẻ tới xu")
	with tam():
		insert("Customer", name="KH-X1", customer_name="Khách bịa 21", customer_group="NPP")
		insert("Customer", name="KH-X2", customer_name="Siêu thị thử 06", customer_group="MT", custom_mt_chain="Chuỗi thử A", custom_mt_credit_days=30)
		insert("Supplier", name="NCC-X1", supplier_name="Nhà cung cấp thử 09")
		insert("Supplier", name="NCC-X2", supplier_name="Nhà cung cấp thử 10")
		ghi("JV-X1", "2026-01-05", "KH-X1", (60_000.472 / M, 0), (0, 10_000.38 / M), is_opening="Yes")
		for hd, ngay, ai, tien, han in (
				("HD-X1-1", "2026-08-01", "KH-X1", 100_000.682, "2026-08-31"), ("HD-X1-2", "2026-09-20", "KH-X1", 200_000.28, "2026-10-20"),
				("HD-X1-3", "2026-10-20", "KH-X1", 300_000.98, "2026-11-19"), ("HD-X2-1", "2026-08-15", "KH-X2", 100_000.874, None),
				("HD-X2-2", "2026-08-20", "KH-X2", 30_000.90, None), ("HD-X2-3", "2026-09-27", "KH-X2", 200_000.18, None),
				("HD-X2-4", "2026-10-10", "KH-X2", 300_000.15, None)):
			ban(hd, ngay, ai, tien / M, han)
		ghi("PT-X1", "2026-10-21", "KH-X1", (10_000.29 / M, 0), (0, 50_000.45 / M), loai=PHIEU)
		ghi("PC-X1", "2026-10-22", "KH-X1", (0.40 / M, 0), loai=PHIEU)
		ban("TH-X2-3", "2026-10-02", "KH-X2", -50_000.79 / M, return_against="HD-X2-3")
		ke("BK-X", "KH-X2", ("HD-X2-1", "Thanh toán", 40_000.63 / M), ("HD-X2-1", "Ghi giảm", 10_000.90 / M))
		mua("HM-X1-1", "2026-09-01", "NCC-X1", 100_000.10 / M, "2026-10-01")
		ghi_ncc("PC-X1-1", "2026-09-10", "NCC-X1", (30_000.03 / M, 0, "HM-X1-1", HDM), loai=PHIEU)
		mua("HM-X1-2", "2026-09-05", "NCC-X1", 200_000.202 / M, "2026-10-05")
		mua("HM-X1-3", "2026-10-10", "NCC-X1", 300_000.302 / M, "2026-11-09")
		ghi_ncc("PC-X1-2", "2026-10-12", "NCC-X1", (50_000.03 / M, 0), loai=PHIEU)
		ghi_ncc("JV-X1-LE", "2026-09-28", "NCC-X1", (0, 0.4 / M))
		mua("HM-X2-1", "2026-10-01", "NCC-X2", 100 / M, "2026-10-26")

		# 50.000,09 + 600.001,94 (ba hoá đơn) − 40.000,16 + 0,40 = 610.002,27; ngoài ba hoá đơn còn 10.000,33 chưa rõ hạn
		co, dung = doc_trang(trang("KH-X1")), ((610_002.27, 0.0, 300_000.96, 10_000.33, 0.0, 610_002.27, 57), [
			("HD-X1-3", "2026-10-20", "2026-11-19", -23, 300_000.98, 300_000.98), ("HD-X1-2", "2026-09-20", "2026-10-20", 7, 200_000.28, 200_000.28),
			("HD-X1-1", "2026-08-01", "2026-08-31", 57, 100_000.68, 100_000.68)])
		c("KH-X1: chia vào ba hoá đơn, còn 10.000,33 chưa rõ hạn", co == dung, lech(co, dung))
		dong_so = [("2026-10-22", "refund", "PC-X1", 0.4, 0.0, 610_002.27), ("2026-10-21", "payment", "PT-X1", 0.0, 40_000.16, 610_001.87),
			("2026-10-20", "invoice", "HD-X1-3", 300_000.98, 0.0, 650_002.03), ("2026-09-20", "invoice", "HD-X1-2", 200_000.28, 0.0, 350_001.05),
			("2026-08-01", "invoice", "HD-X1-1", 100_000.68, 0.0, 150_000.77), ("2026-01-05", "opening", "JV-X1", 50_000.09, 0.0, 50_000.09)]
		co, dung = [doc_so(so_khach("KH-X1"))], [((0.0, 650_002.43, 40_000.16, 610_002.27), dong_so, None)]
		giu, cn_ct.MAX_ROWS = cn_ct.MAX_ROWS, 3
		try:
			co.append(doc_so(so_khach("KH-X1", "2026-02-01")))
		finally:
			cn_ct.MAX_ROWS = giu
		dung.append(((50_000.09, 600_002.34, 40_000.16, 610_002.27), dong_so[:3], {"count": 2, "balance": 350_001.05}))
		c("KH-X1: sổ chi tiết, cả khi có dư đầu kỳ và chỉ liệt kê ba chứng từ", co == dung, lech(co, dung))
		# HD-X2-1: 100.000,87 − (40.000,63 − 10.000,90) = 70.001,14; HD-X2-3: 200.000,18 − 50.000,79 = 149.999,39
		co, dung = doc_trang(trang("KH-X2")), ((580_001.31, 0.0, 100_002.04, 29_999.73, 0.0, 580_001.31, 43), [
			("HD-X2-4", "2026-10-10", "2026-11-09", -13, 300_000.15, 300_000.15, 0.0, 0.0),
			("HD-X2-3", "2026-09-27", "2026-10-27", 0, 200_000.18, 149_999.39, 0.0, 50_000.79),
			("HD-X2-2", "2026-08-20", "2026-09-19", 38, 30_000.90, 30_000.90, 0.0, 0.0),
			("HD-X2-1", "2026-08-15", "2026-09-14", 43, 100_000.87, 70_001.14, 29_999.73, 0.0), (CAO_HON, None, None, None, None, 29_999.73, 0.0, 0.0)])
		c("KH-X2: siêu thị, đã trả theo bảng kê = 40.000,63 − bị đòi lại 10.000,90 = 29.999,73, sổ cái chưa ghi nên cao hơn đúng ngần ấy", co == dung,
			lech(co, dung))
		co = [(t["outstanding"], t["overdue"], t["max_days"], *t["buckets"].values()) for t in map(trang_ncc, ("NCC-X1", "NCC-X2"))]
		dung = [(520_000.94, 220_000.64, 29, 300_000.30, 220_000.64, 0.0, 0.0, 0.0, 0.0), (100.0, 100.0, 1, 0.0, 100.0, 0.0, 0.0, 0.0, 0.0)]
		c("NCC-X1: 70.000,07 + 200.000,20 + 300.000,30 − 50.000,03 + 0,40 (cũ nhất, 29 ngày) = 520.000,94; NCC-X2: quá hạn từ hôm qua là 1 ngày",
			co == dung, lech(co, dung))
		moi_nguoi(c, "có thêm bốn người này")

		# Số lẻ tới nửa đồng (Kế toán cũng bỏ qua): không kéo hoá đơn cũ thành còn nợ, không thành khoản chưa rõ hạn; từ trên nửa đồng thì có
		for ma, le in (("KH-X3", 0.5), ("KH-X4", 1)):
			insert("Customer", name=ma, customer_name=ma, customer_group="NPP")
			ban(f"HD-{ma}-1", "2026-08-01", ma, 100 / M, "2026-08-31")
			ban(f"HD-{ma}-2", "2026-10-01", ma, 200 / M, "2026-10-31")
			ghi(f"PT-{ma}", "2026-10-05", ma, (0, (100 - le) / M), loai=PHIEU)
		insert("Customer", name="KH-X5", customer_name="KH-X5", customer_group="Showroom")
		ban("HD-KH-X5-1", "2026-08-01", "KH-X5", 0.5 / M, "2026-08-31")
		ghi("JV-X5", "2026-10-05", "KH-X5", (1 / M, 0))
		co = [doc_trang(trang(ma)) for ma in ("KH-X3", "KH-X4", "KH-X5")]
		dung = [((200.5, 0.0, 0.0, 0.0, 0.0, 200.5, 0), [("HD-KH-X3-2", "2026-10-01", "2026-10-31", -4, 200.0, 200.0)]),
			((201.0, 0.0, 1.0, 0.0, 0.0, 201.0, 57), [("HD-KH-X4-2", "2026-10-01", "2026-10-31", -4, 200.0, 200.0),
				("HD-KH-X4-1", "2026-08-01", "2026-08-31", 57, 100.0, 1.0)]),
			((1.5, 0.0, 0.5, 1.0, 0.0, 1.5, 57), [("HD-KH-X5-1", "2026-08-01", "2026-08-31", 57, 0.5, 0.5)])]
		c("dư nửa đồng thì bỏ qua; dư một đồng thì là nợ của hoá đơn cũ, hoặc chưa rõ hạn khi không còn hoá đơn nào", co == dung, lech(co, dung))
		ban("HD-DL1-X", "2026-08-01", "DL-1", 700.84 / M, "2026-08-31")
		ghi("JV-DL1-X", "2026-09-01", "DL-1", (500.93 / M, 0))
		d = ds_khach()
		co = tuple(d["kpis"][k] for k in ("receivable", "overdue", "unknown"))
		c("KPI cộng từ năm kênh có tiền lẻ vẫn tròn tới xu", co == (1_606_191_608.86, 1_330_400_705.34, 125_040_501.99), co)
		co = {x["key"]: (x["customers"], x["overdue_customers"]) for x in d["channels"]}
		c("kênh chỉ có một khách nợ 1,5 đồng vẫn hiện (Showroom), quá hạn đúng nửa đồng thì không đếm là khách quá hạn; KH-X4 quá hạn một đồng thì đếm",
			co == {"npp": (11, 8), "mt": (5, 4), "dulich": (1, 1), "khac": (4, 1), "showroom": (1, 0)}, co)
		nhu_cu("lẻ nửa đồng")
		# Trên tài khoản 1312 chỉ còn vài khách nên thấy được đuôi của top_overdue
		ghi("JV-X4-2", "2026-10-05", "KH-X4", (201 / M, 0), account=THU2)
		ghi("JV-X5-2", "2026-10-05", "KH-X5", (1.5 / M, 0), account=THU2)
		cai_dat(receivable_account=THU2)
		co = [(x["customer"], x["overdue"]) for x in ds_khach()["top_overdue"]]
		c("top_overdue: quá hạn một đồng thì có, đúng nửa đồng thì không", co == [("Lữ hành thử 01", 5.0 * M), ("KH-X4", 1.0)], co)
		nhu_cu("lẻ nửa đồng, một tài khoản")


	with tam():
		insert("Customer", name="KH-Y1", customer_name="KH-Y1", customer_group="MT", custom_mt_chain="Chuỗi thử H", custom_mt_credit_days=30)
		ban("HD-Y1-1", "2025-06-01", "KH-Y1", 10_000_003 / M)
		ban("HD-Y1-2", "2026-09-01", "KH-Y1", 60)
		ghi("JV-Y1", "2026-10-15", "KH-Y1", (0, 10))
		ke("BK-Y1", "KH-Y1", ("HD-Y1-1", "Thanh toán", 10))
		for ma, tra in (("KH-Y2", 99_001), ("KH-Y3", 99_000)):
			insert("Customer", name=ma, customer_name=ma, customer_group="NPP")
			ban(f"HD-{ma[3:]}-1", "2026-08-01", ma, 100_000 / M, "2026-08-31")
			ban(f"HD-{ma[3:]}-2", "2026-09-01", ma, 200_000 / M, "2026-10-01")
			ghi(f"PT-{ma[3:]}", "2026-10-05", ma, (0, tra / M), loai=PHIEU)
		insert("Customer", name="KH-Y4", customer_name="KH-Y4", customer_group="MT", custom_mt_chain="Chuỗi thử H", custom_mt_credit_days=30)
		ghi("JV-Y4", "2026-10-05", "KH-Y4", (0, 0.4 / M))
		co, dung = doc_trang(trang("KH-Y1")), ((60_000_003.0, 0.0, 60_000_003.0, 0.0, 0.0, 60_000_003.0, 26), [
			("HD-Y1-2", "2026-09-01", "2026-10-01", 26, 60.0 * M, 60.0 * M, 0.0, 0.0), ("HD-Y1-1", "2025-06-01", "2025-07-01", 483, 10_000_003.0, 3.0, 10.0 * M, 0.0)])
		c("KH-Y1: hoá đơn cũ 483 ngày chỉ còn 3 đồng vẫn nằm trong nợ, trong quá hạn; \"xa nhất\" là 26 ngày của hoá đơn 60 triệu", co == dung, lech(co, dung))
		d = ds_khach()   # không so với bản cũ: bản cũ kể cả tờ chỉ còn vài đồng
		sai = khop_khach(d) + khop_so_cai(d)
		c("có hoá đơn chỉ còn tiền lẻ: mọi khách có dòng trong danh sách = trang = sổ chi tiết, cộng trừ các khoản vẫn ra số dư sổ cái", not sai, sai[:4])
		co = {r["customer_id"]: r["max_days"] for r in d["customers"] if r["customer_id"].startswith("KH-Y")}
		c("danh sách cũng vậy: tờ cũ 57 ngày còn 999 đồng thì không kể, còn đúng 1.000 đồng thì kể", co == {"KH-Y1": 26, "KH-Y2": 26, "KH-Y3": 57}
			and {x["customer"]: x["max_days"] for x in d["top_overdue"] if x["customer"] in co} == co, co)
		co = [(r["chain"], r["receivable"], r["advance"], r["balance"], r["statement"]) for r in d["chains"]["rows"] if r["chain"] == "Chuỗi thử H"]
		c("chuỗi có khách trả trước 0,4 đồng: phải thu − trả trước = số dư sổ cái, tới từng xu", co == [("Chuỗi thử H", 60_000_003.0, 0.4, 60_000_002.6, 60_000_003.0)], co)
	so, sai = random.Random(28), []
	for _i in range(300):
		nguoi = [{"customer": i, "overdue": float(so.choice((0, 0.5, 1, 2, 3, 40, 50, 60, 70))), "receivable": float(so.randint(1, 5)), "max_days": so.choice((0, 5, 90, 91, 200))}
			for i in range(so.choice((5, 30, 31, 45, 90)))]
		ra = cn._top_overdue(list(nguoi))
		xep = sorted((x for x in nguoi if x["overdue"] > 0.5), key=lambda x: (-x["overdue"], -x["receivable"]))
		dung = [x for i, x in enumerate(xep) if i < 30 or x["max_days"] > 90]
		if ra != dung:
			sai.append((len(xep), lech(ra, dung)))
	c("300 danh sách ngẫu nhiên: 30 khách quá hạn nhiều nhất, rồi mọi khách khác quá hạn hơn 90 ngày, xếp theo số tiền", not sai, sai[:2])


# ═══════════════════════════════════════════════════════════════════════════
# L. Những dòng bằng nhau
# ═══════════════════════════════════════════════════════════════════════════
def bang_nhau(c):
	"""Bằng nhau ở mọi cột đem xếp thì mã quyết định. Không thì mỗi lần tải một thứ tự khác, và ở chỗ chỉ lấy mười dòng thì ra người khác."""
	print("L. Bằng nhau thì xếp theo mã")
	with tam():
		for i in range(12, 0, -1):   # ghi ngược thứ tự mã
			ai = f"NCC-H{i:02}"
			insert("Supplier", name=ai, supplier_name=ai)
			mua(f"HM-H{i:02}", "2026-10-20", ai, 5000, "2026-10-30")
			insert("Account", name=f"112{i:02} - HGC", account_name=f"Tiền gửi H{i:02}", account_type="Bank", company=C)
			ghi("JV-QUY-H", "2026-10-02", None, (7000, 0), account=f"112{i:02} - HGC", party_type=None)
		insert("Customer", name="KH-H", customer_name="KH-H", customer_group="NPP")
		for i in (2, 3, 1):   # ba tờ cùng ngày, cùng hạn, ghi cùng lúc (nhập từ tệp); khách còn nợ một tờ rưỡi
			ban(f"HD-H{i}", "2026-10-01", "KH-H", 10, "2026-10-31")
		ghi("PT-H", "2026-10-20", "KH-H", (0, 15), loai=PHIEU)
		p, muoi = cn.get_payables(refresh=1, detail=1), [f"NCC-H{i:02}" for i in range(1, 11)]
		co = ([r["supplier"] for r in p["ap"]["top"]], [r["supplier_id"] for r in p["suppliers"]][:10],
			[r["supplier"] for r in p["ap"]["due"]["rows"] if r["amount"] == 5000 * M],
			[r["account"] for r in p["cash"]["rows"] if r["balance"] == 7000 * M][:10], [(b["name"], b["owed"]) for b in trang("KH-H")["bills"]])
		dung = (muoi, muoi, co[2] and muoi[:len(co[2])], [f"Tiền gửi H{i:02}" for i in range(1, 11)], [("HD-H3", 10.0 * M), ("HD-H2", 5.0 * M)])
		c("mười hai nhà cung cấp, mười hai tài khoản bằng nhau: theo mã; ba hoá đơn cùng ngày: số lớn hơn là tờ mới hơn", co == dung and len(co[2]) > 5,
			lech(co, dung))


# ═══════════════════════════════════════════════════════════════════════════
# O. Siêu thị: sổ cái và bảng kê lệch nhau
# ═══════════════════════════════════════════════════════════════════════════
LECH_NHAU = [  # như TRANG; mọi khách thuộc nhóm MT, hạn khai 30 ngày. Số còn nợ theo bảng kê ghi ở so_cai_khac_bang_ke()
	("KH-T1", "sổ cái thấp hơn 20: bớt trước ở hoá đơn chuỗi đã báo trả mà Kế toán chưa xác nhận (6 ở tờ 2, 9 ở tờ 4), 5 còn lại bớt ở tờ cũ nhất",
		(80, 0, 49, 0, 0, 80, 57), [("HD-T1-4", "2026-10-20", "2026-11-19", -23, 40, 31, 0, 0), ("HD-T1-3", "2026-09-10", "2026-10-10", 17, 30, 30, 0, 0),
			("HD-T1-2", "2026-09-01", "2026-10-01", 26, 20, 14, 0, 0), ("HD-T1-1", "2026-08-01", "2026-08-31", 57, 10, 5, 0, 0)]),
	("KH-T2", "phần thấp hơn 7 nhỏ hơn khoản chờ xác nhận: bớt đủ 4 ở tờ cũ, 3 ở tờ sau, không bớt gì thêm", (13, 0, 13, 0, 0, 13, 53), [
		("HD-T2-2", "2026-09-05", "2026-10-05", 22, 10, 7, 0, 0), ("HD-T2-1", "2026-08-05", "2026-09-04", 53, 10, 6, 0, 0)]),
	("KH-T3", "bảng kê còn nợ 10 mà sổ cái đã hết: không còn nợ", (0, 0, 0, 0, 0, 0, 0), []),
	("KH-T4", "bảng kê còn nợ 10 mà sổ cái đang trả trước 15: khách trả trước", (0, 15, 0, 0, 0, -15, 0), []),
	("KH-T5", "chuỗi trả 120 cho hai khách mà bút toán ghi cả vào khách này: khách này thành trả trước 50", (0, 50, 0, 0, 0, -50, 0), []),
	("KH-T6", "… khách kia còn nguyên 70 trên sổ cái mà bảng kê đã trả: chưa rõ hạn, không phải quá hạn; hoá đơn 30 còn nợ thật vẫn quá hạn",
		(100, 0, 30, 70, 0, 100, 1), [("HD-T6-2", "2026-09-26", "2026-10-26", 1, 30, 30, 0, 0), (CAO_HON, None, None, None, None, 70, 0, 0)]),
	("KH-T7", "có khai chuỗi mà không ở nhóm siêu thị của Kế toán: khách thường", (8, 0, 8, 0, 0, 8, 27), [("HD-T7-1", "2026-08-31", "2026-09-30", 27, 8, 8)]),
	("KH-T8", "sổ cái ghi tổng đã làm tròn, hơn bảng kê 600 đồng: số lẻ, dồn vào hoá đơn cũ nhất", (10.001, 0, 10.001, 0, 0, 10.001, 27),
		[("HD-T8-1", "2026-08-31", "2026-09-30", 27, 10.0004, 10.001, 0, 0)]),
	("KH-T9", "hơn đúng 1.000 đồng thì không còn là số lẻ", (10.001, 0, 10, 0.001, 0, 10.001, 27),
		[("HD-T9-1", "2026-08-31", "2026-09-30", 27, 10, 10, 0, 0), (CAO_HON, None, None, None, None, 0.001, 0, 0)]),
	("KH-T10", "có hoá đơn 5 và tiền 3 cùng ghi ngày sau: sổ cái mọi ngày 12, bảng kê mọi ngày 15, thấp hơn 3 bớt ở tờ cũ", (12, 0, 0, 0, 0, 12, 0), [
		("HD-T10-2", "2026-11-10", "2026-12-10", -44, 5, 5, 0, 0), ("HD-T10-1", "2026-10-01", "2026-10-31", -4, 10, 7, 0, 0)]),
	("KH-T11", "khoản chờ xác nhận lớn hơn cả tờ hoá đơn: không bớt quá tờ đó", (4, 0, 0, 0, 0, 4, 0), [("HD-T11-2", "2026-10-12", "2026-11-11", -15, 6, 4, 0, 0)]),
	("KH-T12", "hoá đơn cùng ngày: số lớn hơn là tờ mới hơn, còn đủ nợ", (15, 0, 15, 0, 0, 15, 26), [
		("HD-T12-2", "2026-09-01", "2026-10-01", 26, 10, 10, 0, 0), ("HD-T12-1", "2026-09-01", "2026-10-01", 26, 10, 5, 0, 0)])]


def so_cai_khac_bang_ke(c):
	print("O. Siêu thị: sổ cái và bảng kê lệch nhau")
	with tam():
		chuoi = {"KH-T5": "Chuỗi thử C", "KH-T6": "Chuỗi thử C", "KH-T7": "Chuỗi thử C", "KH-T4": "Chuỗi thử D"}
		for i in range(1, 13):
			ma = f"KH-T{i}"
			insert("Customer", name=ma, customer_name=ma, customer_group="Khách lẻ" if i == 7 else "MT", custom_mt_chain=chuoi.get(ma, "Chuỗi thử E"),
				custom_mt_credit_days=30)
		for ma, *to in (("KH-T1", ("2026-08-01", 10), ("2026-09-01", 20), ("2026-09-10", 30), ("2026-10-20", 40)), ("KH-T2", ("2026-08-05", 10), ("2026-09-05", 10)),
				("KH-T3", ("2026-08-05", 10)), ("KH-T4", ("2026-08-05", 10)), ("KH-T5", ("2026-08-05", 50), ("2026-09-26", 20)),
				("KH-T6", ("2026-08-05", 70), ("2026-09-26", 30)), ("KH-T10", ("2026-10-01", 10), ("2026-11-10", 5)), ("KH-T11", ("2026-08-01", 5), ("2026-10-12", 6)),
				("KH-T12", ("2026-09-01", 10), ("2026-09-01", 10))):
			for k, (ngay, tien) in enumerate(to, 1):
				ban(f"HD-{ma[3:]}-{k}", ngay, ma, tien)
		ban("HD-T7-1", "2026-08-31", "KH-T7", 8, "2026-09-30")
		ban("HD-T8-1", "2026-08-31", "KH-T8", 10.001, grand_total=10.0004 * M, base_grand_total=10.0004 * M, base_rounding_adjustment=600, base_rounded_total=10.001 * M)
		ban("HD-T9-1", "2026-08-31", "KH-T9", 10)
		ghi("JV-T9", "2026-09-15", "KH-T9", (0.001, 0))
		for ma, ngay, tien in (("KH-T1", "2026-10-15", 20), ("KH-T2", "2026-10-15", 7), ("KH-T3", "2026-10-15", 10), ("KH-T4", "2026-10-15", 25),
				("KH-T5", "2026-10-15", 120), ("KH-T10", "2026-11-05", 3), ("KH-T11", "2026-10-15", 7), ("KH-T12", "2026-10-15", 5)):
			ghi(f"JV-{ma[3:]}", ngay, ma, (0, tien))
		cho = "Cần review"
		ke("BK-T1", "KH-T1", ("HD-T1-2", "Thanh toán", 6, cho), ("HD-T1-4", "Thanh toán", 9, cho))
		ke("BK-T2", "KH-T2", ("HD-T2-1", "Thanh toán", 4, cho), ("HD-T2-2", "Thanh toán", 8, cho))
		ke("BK-T5", "KH-T5", ("HD-T5-1", "Thanh toán", 50), ("HD-T6-1", "Thanh toán", 70))
		ke("BK-T11", "KH-T11", ("HD-T11-1", "Thanh toán", 9, cho))
		for ma, thay, so, hd in LECH_NHAU:
			co = doc_trang(trang(ma))
			c(f"{ma}: {thay}", co == dung_trang(so, hd), lech(co, dung_trang(so, hd)))
		co = {ma: tuple(t.get(k) for k in SO_BANG_KE) for ma in ("KH-T1", "KH-T4", "KH-T6", "KH-T8", "KH-T10") for t in (trang(ma),)}
		dung = {"KH-T1": (100, 60, 100, 0, 0), "KH-T4": (10, 10, 10, 0, 0), "KH-T6": (30, 30, 30, 0, 70), "KH-T8": (10.0004, 10.0004, 10.0004, 0, 0),
			"KH-T10": (10, 0, 15, 2, 0)}
		dung = {ma: tuple(map(dong, x)) for ma, x in dung.items()}
		c("… để đối chiếu: còn nợ, quá hạn theo bảng kê đến hôm nay, còn nợ kể cả hoá đơn ghi ngày sau, phần sổ cái ghi ngày sau, phần sổ cái cao hơn", co == dung,
			lech(co, dung))
		d, _p = moi_nguoi(c, "có thêm mười hai người này")
		co = {x[0]: x for x in bang_chuoi(d)}
		dung = {x[0]: x for x in chuoi_dong([*(x for x in CAC_CHUOI), ("Chuỗi thử C", 100, 30, 70, 70, 50, 50, 50, 50),
			("Chuỗi thử D", 0, 0, 0, 0, 15, -15, 10, 10), ("Chuỗi thử E", 144.002, 97.001, 0.001, 0.001, 0, 142.002, 191.0004, 135.0004)])}
		c("theo chuỗi: C trả gộp cho hai khách thì phải thu 100, trả trước 50, dư sổ cái 50 đúng bằng bảng kê; D chỉ có trả trước; KH-T7 không nằm ở chuỗi nào",
			co == dung, lech(co, dung))
	with tam():   # chuỗi của khách chưa khai ở hồ sơ: suy từ bảng kê như Kế toán, hai bảng kê nói hai chuỗi thì coi như chưa gán
		for ma in ("KH-U1", "KH-U2"):
			insert("Customer", name=ma, customer_name=ma, customer_group="MT", custom_mt_credit_days=30)
			ban(f"HD-{ma[3:]}-1", "2026-09-26", ma, 10)
			ke(f"BK-{ma}", ma, (f"HD-{ma[3:]}-1", "Thanh toán", 1))
		insert("MT Payment Advice", name="BK-KHAC", company=C, chain="Chuỗi thử B", customer="KH-U2", payment_date="2026-10-15", status="Nháp")
		d = ds_khach()
		co = ({r["customer_id"]: r["chain"] for r in d["customers"] if r["customer_id"].startswith("KH-U")}, [trang(ma)["profile"]["chain"] for ma in ("KH-U1", "KH-U2")],
			khop_khach(d), khop_so_cai(d))
		c("khách chưa khai chuỗi ở hồ sơ: chuỗi suy từ bảng kê, bị gán hai chuỗi thì là chưa gán", co == ({"KH-U1": "Chuỗi thử A", "KH-U2": None},
			["Chuỗi thử A", None], [], []), co)
	with tam():
		for ma, nhom, chuoi in (("KH-V1", "MT con", "Chuỗi thử F"), ("KH-V2", "MT", "Chuỗi thử G")):
			insert("Customer", name=ma, customer_name=ma, customer_group=nhom, custom_mt_chain=chuoi, custom_mt_credit_days=30)
		ban("HD-V1-1", "2026-09-26", "KH-V1", 10, "2026-10-26")
		ghi("JV-V1", "2026-08-01", "KH-V1", (20, 0))
		ghi("JV-V2", "2026-08-01", "KH-V2", (0.0006, 0))
		d = ds_khach()
		co = ({x[0]: x[1:] for x in bang_chuoi(d) if x[0] in ("Chuỗi thử F", "Chuỗi thử G")}, khop_khach(d), khop_so_cai(d),
			[(b["name"], b["owed"], b.get("ledger_only")) for b in trang("KH-V2")["bills"]])
		dung = {x[0]: x[1:] for x in chuoi_dong([("Chuỗi thử F", 30, 10, 20, 20, 0, 30, 0, 0), ("Chuỗi thử G", 0.0006, 0, 0.0006, 0.0006, 0, 0.0006, 0, 0)])}
		c("siêu thị ở nhóm con không có bảng kê: phần không gắn được hoá đơn là chưa rõ hạn, vào phần sổ cái cao hơn bảng kê; siêu thị không còn hoá đơn nào mà sổ "
			"cái dư lẻ 600 đồng: vẫn là nợ, chưa rõ hạn", co == (dung, [], [], [(CAO_HON, 600.0, True)]), co)
	goc = mt_debt.einv_available
	mt_debt.einv_available = lambda: False
	try:
		x = ds_khach()["chains"]
	finally:
		mt_debt.einv_available = goc
	c("site không có ô số hoá đơn điện tử: không có cột \"chưa có số\"", (x["einv_known"], [r for r in x["rows"] if "einv_pending" in r], len(x["rows"])) == (False, [], 3), x)
	so, sai = random.Random(131), []
	for _i in range(400):
		hd = [(so.randint(1, 9), so.choice((0, 0, 1, 3, 12))) for _j in range(so.randint(0, 6))]
		so_du = so.randint(1, sum(x[0] for x in hd) + 6)
		to = [frappe._dict(name=i, open=n * M, review=r * M, days=0) for i, (n, r) in enumerate(hd)]
		ra, du = cn.allocate(to[::-1], so_du * M, True)
		no = {r.name: v / M for r, v in ra}
		thua = max(0, so_du - sum(x[0] for x in hd))
		dung = {i: x for i, x in enumerate(tra_dan(so_du, hd)) if x} if not thua else {i: x[0] for i, x in enumerate(hd)}
		if no != dung or du != thua * M or [r.name for r, _v in ra] != sorted(no, reverse=True):
			sai.append((so_du, hd, no, dung, du))
	c("400 tình huống ngẫu nhiên: từng hoá đơn còn nợ đúng như trả dần từng triệu một, cộng lại đúng số dư", not sai, sai[:2])


# ═══════════════════════════════════════════════════════════════════════════
# M. Thế giới thứ hai, N. Như bản cũ + hợp đồng
# ═══════════════════════════════════════════════════════════════════════════
def the_gioi_hai(c):
	print("M. Thế giới thứ hai: dữ liệu của bộ kiểm giao diện (seed_ui_cn.py)")
	seed_ui_cn.reset = don_sach
	with mot_lan():
		seed_ui_cn.seed()
	CHO_TEN.clear()
	d, p = moi_nguoi(c, "có bảng kê")
	c("… đủ khách để tin phép so: 34 khách nợ, 3 khách trả trước, 14 nhà cung cấp", (len(d["customers"]), len(d["advances"]), len(p["suppliers"])) == (34, 3, 14),
		(len(d["customers"]), len(d["advances"]), len(p["suppliers"])))
	co, dung = bang_chuoi(d), chuoi_dong([("Chuỗi thử A", 297.6, 170, 43, 43, 0, 297.6, 254.6, 170), ("Chưa gán chuỗi", 29, 29, 0, 0, 0, 29, 0, 0),
		("Chuỗi thử B", 38, 0, 38, 0, 0, 38, 38, 0)])
	c("… theo chuỗi: A = 209,6 + 76 + 12, bảng kê 203,6 + 51, cao hơn 6 + 25 + 12", co == dung, lech(co, dung))
	for dau_vao, cong, tong in ((d["customers"], "receivable", d["kpis"]["receivable"]), (p["suppliers"], "outstanding", p["ap"]["total"])):
		c(f"… Σ {cong} của các dòng = tổng", round(sum(r[cong] for r in dau_vao), 2) == tong, tong)
	frappe.db.sql("RENAME TABLE `tabMT Payment Advice Line` TO `tabMT Payment Advice Line_cat`")
	try:
		moi_nguoi(c, "không có bảng kê")
	finally:
		frappe.db.sql("RENAME TABLE `tabMT Payment Advice Line_cat` TO `tabMT Payment Advice Line`")
	frappe.db.sql("DELETE FROM `tabPayment Ledger Entry`")
	moi_nguoi(c, "Payment Ledger Entry trống: gộp theo sổ cái như bản cũ")
	with mot_lan():
		don_sach()
		bc_settings()
		single("Global Defaults", default_company=C)
	d, p = moi_nguoi(c, "site trống, chưa khai cài đặt Kế toán")
	c("… danh sách rỗng, không lỗi", (d["customers"], d["advances"], p["suppliers"], d["kpis"]["receivable"], p["ap"]["total"]) == ([], [], [], 0.0, 0.0))


def nhu_ban_cu(c):
	print("N. Siêu thị chuyển sang sổ cái, mọi phần khác như bản cũ; hợp đồng")
	c(f"phải trả trùng từng byte với bản cũ, phải thu của mọi khách không phải siêu thị như bản cũ, ở {len(LUOT_CU)} trạng thái dữ liệu"
		+ ("" if CU else " — KHÔNG đọc được bản cũ từ git, chỉ so được phải trả với mã ghi sẵn"), not SAI_CU and len(LUOT_CU) >= 14, (len(LUOT_CU), SAI_CU[:3]))
	c(f"mọi bản trả về ({sum(LUOT.values())} lượt gọi): đủ và chỉ những khoá trong hợp đồng, đúng kiểu, tròn tới xu, ghi được thành JSON, không -0.0, "
		"không diễn giải, số hoá đơn bên bán, người lập; tên người chỉ ở khoá tên", not XAU and all(LUOT.values()), XAU[:5])


if __name__ == "__main__":
	c = Check()
	frappe.session.user = XEM
	reset(only={*BANG, "BC Settings", "Ketoan Portal Settings", "Global Defaults", "PKD Settings"})
	with mot_lan():
		the_gioi()
	ma = hashlib.sha1(json.dumps(cn.get_payables(refresh=1), ensure_ascii=False).encode()).hexdigest()
	c("the_gioi(): get_payables không có detail ra đúng mã ghi sẵn của bản cũ", ma == MA_CU, ma)
	d, p = moi_nguoi(c, "thế giới thử")
	danh_sach_khach(c, d)
	trang_khach(c)
	nha_cc(c, p)
	doi_tru_sau(c)
	hai_so(c)
	ma_va_ngay(c)
	cai_dat_khac(c)
	bang_ke(c)
	quyen(c)
	cache(c)
	tien_le(c)
	bang_nhau(c)
	so_cai_khac_bang_ke(c)
	the_gioi_hai(c)
	nhu_ban_cu(c)
	c.done()

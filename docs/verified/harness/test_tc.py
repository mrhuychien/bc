"""Báo cáo tài chính ở máy chủ: hai method của bc.api.tc và phần đọc sổ cái dùng chung (bc.api._so_cai), trên MariaDB.

Số kỳ vọng TÍNH TAY, ghi thẳng ở đây, đơn vị triệu đồng; sổ cái ngẫu nhiên thì so với SoCham, bản tính lại từng dòng viết riêng trong so_cai_fixture.py. Hôm nay
27/10/2026, năm tài chính từ 01/05. Mọi tên đều bịa.

A số hiệu tài khoản, tài khoản nào vào dòng nào; B kỳ báo cáo, kỳ để so; C bút toán kết chuyển; D bảng cân đối; E kết quả kinh doanh; F từng tài khoản và sổ chi tiết;
G tiền của nhân viên không hiện riêng ở đâu; H quyền, nhớ tạm, Làm mới; I sổ cái ngẫu nhiên; K hợp đồng của mọi bản trả về đã gọi trong cả bộ.
"""
import datetime
import glob
import os
import re
import unicodedata

import paths
import so_cai_fixture as fx  # trước code của app
from so_cai_fixture import (AN, BANG, C, C2, CHAN, CO_THU, DA_GOI, H_CHU, H_CHU0, H_CO, H_DEM, H_DEM0, H_DONG, H_KY, H_NGAY, H_NGAY0, H_SO, H_SO0, H_SO_KY, H_SO_TIEN, H_TK, HOM_NAY, KHOA, RIENG,
	LA_MAT, LAI_LO, M, TAI_SAN, TEN, TK, XEM, SoCham, bt, danh_muc, dong_so, ds, ghi, goi, kh, khop, lech, loi_cua, mot_lan, mot_trong, nc, nv, soat_chu, tam, the_gioi_la, trieu)
from seed import Check, insert, reset, single

import frappe
from frappe import utils

from bc.api import _so_cai as sc, dt, tc

HDB, HDM, PHIEU, PCV = "Sales Invoice", "Purchase Invoice", "Payment Entry", "Period Closing Voucher"
D = datetime.date


# ═══════════════════════════════════════════════════════════════════════════
# Dựng dữ liệu
# ═══════════════════════════════════════════════════════════════════════════
def the_gioi():
	"""Sổ cái thử. Lãi: tháng 7 = 15, tháng 8 = −5, tháng 9 = 48 trước thuế, 38 sau thuế. Ba tháng khoá sổ ba kiểu: qua 911, Period Closing Voucher, một tờ thẳng sang 4212."""
	danh_muc()
	bt("JV-DAU", "2026-06-30", ("1111", 50, 0), ("1121", 300, 0), ("131", 80, 0, *kh(1)), ("131", 0, 20, *kh(2)), ("331", 0, 60, *nc(1)), ("331", 10, 0, *nc(2)), ("156", 400, 0),
		("211", 200, 0), ("2141", 0, 40), ("334", 0, 30), ("341", 0, 150), ("411", 0, 700), ("4211", 0, 40), mo="Yes")
	ghi(HDB, "HD-1", "2026-07-05", ("131", 108, 0, *kh(1)), ("511", 0, 100), ("3331", 0, 8), ("632", 60, 0), ("156", 0, 60))
	ghi(HDB, "HD-2", "2026-08-10", ("1121", 50, 0), ("511", 0, 50), ("632", 30, 0), ("156", 0, 30))
	ghi(HDB, "HD-3", "2026-09-03", ("131", 216, 0, *kh(2)), ("511", 0, 200), ("3331", 0, 16), ("632", 110, 0), ("156", 0, 110))
	insert(HDB, name="TH-3", docstatus=1, company=C, is_return=1, customer="KH-2")
	ghi(HDB, "TH-3", "2026-09-20", ("5213", 10, 0), ("3331", .8, 0), ("131", 0, 10.8, *kh(2)))
	bt("JV-CK", "2026-09-25", ("5211", 4, 0), ("131", 0, 4, *kh(2)))
	for thang, het in ((7, "2026-07-31"), (8, "2026-08-31"), (9, "2026-09-30")):
		bt(f"JV-LUONG-{thang}", het, ("6421", 20, 0), ("334", 0, 20))
		bt(f"JV-DIEN-{thang}", het, ("6427", 5, 0), ("1121", 0, 5))
	bt("JV-VAY", "2026-09-30", ("635", 3, 0), ("1121", 0, 3))
	bt("JV-THUE", "2026-09-30", ("8211", 10, 0), ("3334", 0, 10))
	for tk, no, co in (("511", 100, 0), ("632", 0, 60), ("6421", 0, 20), ("6427", 0, 5)):
		bt(f"KC-7-{tk}", "2026-07-31", (tk, no, co), ("911", co, no))
	bt("KC-7-LAI", "2026-07-31", ("911", 15, 0), ("4212", 0, 15))
	ghi(PCV, "PCV-8", "2026-08-31", ("511", 50, 0), ("632", 0, 30), ("6421", 0, 20), ("6427", 0, 5), ("4212", 5, 0))
	bt("KC-9-521", "2026-09-30", ("511", 14, 0), ("5211", 0, 4), ("5213", 0, 10))
	bt("KC-9", "2026-09-30", ("511", 186, 0), ("632", 0, 110), ("6421", 0, 20), ("6427", 0, 5), ("635", 0, 3), ("8211", 0, 10), ("4212", 0, 38))
	# Tháng 10, chưa khoá sổ
	ghi(HDB, "HD-4", "2026-10-02", ("131", 162, 0, *kh(3)), ("511", 0, 150), ("3331", 0, 12), ("632", 80, 0), ("156", 0, 80))
	ghi(PHIEU, "PT-4", "2026-10-05", ("1121", 100, 0), ("131", 0, 100, *kh(1)))
	bt("JV-TRA-LUONG", "2026-10-10", ("334", 30, 0), ("1121", 0, 30))
	ghi(PHIEU, "PC-2", "2026-10-12", ("331", 75, 0, *nc(1)), ("1121", 0, 75))              # trả quá số đang nợ: thành trả trước 15
	ghi(HDM, "HM-1", "2026-10-13", ("156", 40, 0), ("1331", 4, 0), ("331", 0, 44, *nc(3)))
	bt("JV-TAM-UNG", "2026-10-14", ("141", 3, 0, *nv(1)), ("1111", 0, 3))
	bt("JV-QC", "2026-10-15", ("6411", 12, 0), ("1331", 1.2, 0), ("1121", 0, 13.2))
	bt("JV-THU", "2026-10-16", ("1111", 2, 0), ("711", 0, 2))
	bt("JV-PHAT", "2026-10-17", ("811", 1, 0), ("1111", 0, 1))
	bt("JV-VAT", "2026-10-18", ("LA", .5, 0), ("1111", 0, .5))
	# Không được tính vào đâu
	ghi(HDB, "HD-MAI", "2026-10-30", ("131", 999, 0, *kh(3)), ("511", 0, 999))
	bt("JV-HUY", "2026-10-10", ("1121", 500, 0), ("511", 0, 500), huy=1)
	bt("JV-CTY", "2026-10-10", ("1111 - KHAC", 700, 0), cty=C2)


# ═══════════════════════════════════════════════════════════════════════════
# So sánh
# ═══════════════════════════════════════════════════════════════════════════
def bao_cao(ky="", so="prev", **k):
	return goi(tc.get_statements, ky, so, **k)


def so_tk(tk, ky="", **k):
	return goi(tc.get_account, tk, ky, **k)


def can_doi(d):
	"""{bên: (kỳ này, kỳ để so)}, {dòng: (kỳ này, kỳ để so, {số tài khoản: (kỳ này, kỳ để so)})}, theo đúng thứ tự trên màn."""
	return ({s["key"]: (trieu(s["amount"]), trieu(s["prev"])) for s in d["balance"]["sides"]}, {x["key"]: (trieu(x["amount"]), trieu(x["prev"]),
		{(a["no"] or a["name"]): (trieu(a["amount"]), trieu(a["prev"])) for a in x["accounts"]}) for s in d["balance"]["sides"] for x in s["lines"]})


def ket_qua(d):
	return {x["key"]: (trieu(x["amount"]), trieu(x["prev"])) for x in d["income"]["lines"]}


def tung_tk(d):
	return {(a["no"] or a["name"]): (a["group"], trieu(a["opening"]), trieu(a["inc"]), trieu(a["dec"]), trieu(a["closing"])) for a in d["accounts"]}


# ═══════════════════════════════════════════════════════════════════════════
# A. Tài khoản nào vào dòng nào
# ═══════════════════════════════════════════════════════════════════════════
def bang_tk(*ds):
	"""Nạp một hệ thống tài khoản riêng cho công ty CTY-X rồi đọc lại: {tên tài khoản: tài khoản}. ds: (tên, Account Number, cha, gốc, loại[, account_category])."""
	frappe.db.sql("DELETE FROM `tabAccount` WHERE company = 'CTY-X'")
	for i, (ten, so, cha, goc, loai, *cat) in enumerate(ds, 1):
		insert("Account", name=f"{ten} - X", account_name=ten, account_number=so, company="CTY-X", is_group=int(loai is None), root_type=goc, account_type=loai or "",
			parent_account=cha and f"{cha} - X", lft=i, rgt=i, account_category=cat[0] if cat else None)
	return {k[:-4]: a for k, a in sc.accounts("CTY-X").items()}


def tai_khoan(c):
	print("A. Số hiệu tài khoản, tài khoản nào vào dòng nào")
	doc = {"1121 - Ngân hàng A": ("1121", "Ngân hàng A"), "1121.01 - Ngân hàng A": ("1121.01", "Ngân hàng A"), "TK 131: Phải thu": ("131", "Phải thu"), "131": ("131", ""),
		"  1388 – Phải thu khác": ("1388", "Phải thu khác"), "1121 Ngân hàng": ("1121", "Ngân hàng"), "642.1.2 - Văn phòng": ("642.1.2", "Văn phòng"), None: ("", "")}
	doc.update({x: ("", x) for x in ("Tiền mặt 1111", "19035544332211", "711A0123456", "0011223344556", "2024 - Chi phí năm", "112233445566 - Ngân hàng", "999 - Lạ")})
	co = {x: sc.split_number(x) for x in doc}
	c("đọc số hiệu ở đầu tên; số tài khoản ngân hàng, năm, số không có trong hệ thống tài khoản thì không phải số hiệu", co == doc, lech(co, doc))
	accs = sc.accounts(C)
	co = {k: (a.so, a.dong) for k, a in ((KHOA[a.name], a) for a in accs.values()) if not a.is_group}
	dung = {k: (fx.SO[k], (*TK[k][5:7], TK[k][7] or None)) for k in fx.LA}
	c("bảng tài khoản thử: 44 tài khoản đều vào đúng dòng khi dư nợ, đúng dòng khi dư có, đúng khoản của dòng tiền", co == dung and len(co) == 44, (len(co), lech(co, dung)))
	co = {k: (accs[TEN[k]].ten, accs[TEN[k]].ma) for k in ("1111", "1121", "1122", "NHC", "SRB")}
	c("tên bỏ số hiệu, số tài khoản ngân hàng chỉ còn bốn số cuối, khoá là số hiệu, không có số hiệu thì là mã băm chứ không phải tên trên ERPNext",
		co == {"1111": ("Tiền mặt văn phòng", "1111"), "1121": ("Ngân hàng Thử A •••4556", "1121"), "1122": ("Ngân hàng Thử B •••5443", "1122"),
			"NHC": ("Ngân hàng Thử C •••2211", "6904a0a038"), "SRB": ("Hàng về chưa có hoá đơn", "4eceda94c8")}, co)
	with tam():
		x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("6421 - Chi phí bán hàng", None, None, "Expense", ""), ("6422 - Chi phí quản lý doanh nghiệp", None, None, "Expense", ""),
			("642 - Chi phí", None, None, "Expense", ""))
		c("Thông tư 133: 6421 là chi phí bán hàng, 6422 là chi phí quản lý", [a.dong[0] for a in x.values()] == ["revenue", "selling", "admin", "admin"], [a.dong for a in x.values()])
		x = bang_tk(("Sales", "4110", None, "Income", "Income Account"), ("Cost of Goods Sold", "5111", None, "Expense", "Cost of Goods Sold"), ("Administrative", "6421", None, "Expense", ""),
			("Cash", "1110", None, "Asset", "Cash"), ("Debtors", "1310", None, "Asset", "Receivable"), ("Creditors", "2110", None, "Liability", "Payable"),
			("Stock In Hand", "1410", None, "Asset", "Stock"), ("Employee Advances", "1610", None, "Asset", "Payable"), ("Duties and Taxes", "2300", None, "Liability", "Tax"),
			("Temporary Opening", "1910", None, "Asset", "Temporary"), ("Suspense", "3310", None, "Equity", ""))
		dung = {"Sales": "revenue", "Cost of Goods Sold": "cost", "Administrative": "unsorted", "Cash": "cash", "Debtors": "receivable", "Creditors": "supplier_advance", "Stock In Hand": "stock",
			"Employee Advances": "other_receivable", "Duties and Taxes": "tax_paid", "Temporary Opening": "temporary", "Suspense": "other_equity"}
		co = {k: a.dong[0] for k, a in x.items()}
		c("bảng mẫu tiếng Anh của ERPNext (511x là giá vốn): bỏ qua số, xếp theo loại tài khoản; số vẫn hiện, kể cả số không có trong hệ thống tài khoản Việt Nam", co == dung
			and [(x[k].so, x[k].ten) for k in ("Sales", "Temporary Opening")] == [("4110", "Sales"), ("1910", "Temporary Opening")], (lech(co, dung), x["Temporary Opening"]))
		x = bang_tk(("Doanh thu bán bánh", None, None, "Income", "Income Account"), ("Tiền lãi", None, None, "Income", "", "Investment Income"), ("Lãi vay", None, None, "Expense", "", "Finance Costs"),
			("Thuế", None, None, "Expense", "", "Tax Expense"), ("Máy móc", None, None, "Asset", "", "Tangible Assets"), ("Thu lặt vặt", None, None, "Income", ""), ("Khác", None, None, "Liability", ""))
		co = [a.dong[0] for a in x.values()]
		c("không có số: theo Account Type, rồi Account Category, rồi gốc", co == ["revenue", "fin_income", "fin_cost", "income_tax", "fixed", "other_income", "other_payable"], co)
		x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("Tiền gửi", "112", None, "Asset", None), ("Kho", "156", None, "Asset", None), ("Kho Hà Nội", None, "Kho", "Asset", ""),
			("Tài khoản chính", "71101234", "Tiền gửi", "Asset", "Bank"), ("Tài khoản phụ", "19035544332211", "Tiền gửi", "Asset", "Bank"), ("1388 - Phải thu A", None, None, "Asset", ""),
			("1388 - Phải thu B", None, None, "Asset", ""), ("1121 - Chi nhánh", "112101", "Tiền gửi", "Asset", "Bank"), ("632 - Hàng về", None, None, "Liability", "Stock Received But Not Billed"),
			("911 - Tạm", None, None, "Equity", "Temporary"))
		co = {k: (a.so, a.ten, a.dong[0]) for k, a in x.items() if not a.is_group}
		dung = {"511 - Doanh thu": ("511", "Doanh thu", "revenue"), "Kho Hà Nội": ("", "Kho Hà Nội", "stock"), "Tài khoản chính": ("71101234", "Tài khoản chính", "cash"),
			"Tài khoản phụ": ("", "Tài khoản phụ •••2211", "cash"), "1388 - Phải thu A": ("1388", "Phải thu A", "other_receivable"), "1388 - Phải thu B": ("1388", "Phải thu B", "other_receivable"),
			"1121 - Chi nhánh": ("112101", "1121 - Chi nhánh", "cash"), "632 - Hàng về": ("632", "Hàng về", "unbilled"), "911 - Tạm": ("911", "Tạm", "temporary")}
		c("tài khoản con không số theo số của cha; số tài khoản ngân hàng ở ô Account Number (71101234 không phải thu nhập khác); hai ô ghi hai số; loại tài khoản xét trước số", co == dung, lech(co, dung))
		co = [x[f"1388 - Phải thu {k}"].ma for k in "AB"]
		c("hai tài khoản trùng số thì khoá là hai mã băm khác nhau", len(set(co)) == 2 and all(len(k) == 10 for k in co), co)
		co = {k: sc.staff(sc.Accounts()[k], "") for k in ("334 - Phải trả người lao động", "6421 - Chi phí nhân viên", "Chi phí tiền công", "Chi phí nhân công trực tiếp", "Thưởng, LƯƠNG tháng 13",
			"6427 - Chi phí dịch vụ", "Phương tiện vận tải")}
		c("tài khoản lương nhận ra theo tên: lương, tiền công, nhân công, nhân viên, người lao động", list(co.values()) == [True] * 5 + [False] * 2, co)
		x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("3531 - Quỹ khen thưởng, phúc lợi", None, None, "Liability", ""), ("1121 - Tài khoản trả lương", None, None, "Asset", "Bank"))
		co = [sc.staff(a, "") for a in x.values()]
		c("quỹ khen thưởng 353 cũng là tiền của nhân viên dù tên không nói; tài khoản ngân hàng dùng để trả lương thì không", co == [False, True, False], co)
		mo_rieng(c)


def mo_rieng(c):
	"""Tài khoản mở riêng cho từng người, họ tên nhân viên nằm trong tên tài khoản."""
	thu, tu, luong = ("511 - Doanh thu", None, None, "Income", ""), "141 - Tạm ứng", "334 - Phải trả người lao động"
	doc = lambda x: {k: (a.so, a.ten, a.ma) for k, a in x.items() if not a.is_group}  # noqa: E731
	x = bang_tk(thu, (tu, None, None, "Asset", None), ("1411 - Tạm ứng Nguyễn Văn Bịa", None, tu, "Asset", ""), ("Tạm ứng Trần Thị Bịa", None, tu, "Asset", ""),
		(luong, None, None, "Liability", None), ("3341 - Phải trả công nhân viên", None, luong, "Liability", None), ("33411 - Lương Lê Bịa", None, "3341 - Phải trả công nhân viên", "Liability", ""),
		("33412 - Lương Phạm Bịa Bịa", None, "3341 - Phải trả công nhân viên", "Liability", ""), ("3348 - Phải trả người lao động khác", None, luong, "Liability", ""),
		("353 - Quỹ khen thưởng, phúc lợi", None, None, "Liability", None), ("3531 - Quỹ khen thưởng", None, "353 - Quỹ khen thưởng, phúc lợi", "Liability", ""))
	mot, hai = ("141", "Tạm ứng", "141"), ("3341", "Phải trả công nhân viên", "3341")
	dung = {"511 - Doanh thu": ("511", "Doanh thu", "511"), tu: mot, "1411 - Tạm ứng Nguyễn Văn Bịa": mot, "Tạm ứng Trần Thị Bịa": mot, hai[0] + " - " + hai[1]: hai, "33411 - Lương Lê Bịa": hai,
		"33412 - Lương Phạm Bịa Bịa": hai, "3348 - Phải trả người lao động khác": ("3348", "Phải trả người lao động khác", "3348"), "3531 - Quỹ khen thưởng": ("3531", "Quỹ khen thưởng", "3531")}
	c("tài khoản tạm ứng, lương mở riêng cho từng người: cộng vào tài khoản mẹ; 3341, 3348, 3531 của hệ thống tài khoản thì để nguyên", doc(x) == dung, lech(doc(x), dung))
	c("… mở bằng số hiệu cũ thì không có", loi_cua(sc.find, x, "1411") == ("ValidationError", "Không tìm thấy tài khoản này."), loi_cua(sc.find, x, "1411"))
	x = bang_tk(thu, (luong, None, None, "Liability", None), ("3341 - Lương văn phòng", None, luong, "Liability", ""), ("3342 - Lương tổ nướng", None, luong, "Liability", None),
		("3342.1 - Lương ca sáng", None, "3342 - Lương tổ nướng", "Liability", ""), ("3343 - Lương lái xe", None, luong, "Liability", ""))
	co = doc(x)
	c("334 chia theo bộ phận: cả 3341 cũng cộng vào 334, không để một phần ở ngoài", len(co) == 6 and all(v == ("334", "Phải trả người lao động", "334") for k, v in co.items() if k != "511 - Doanh thu"), co)
	for i, ten in enumerate(("Bán Hàng", "Lan", "nguyễn văn bị", "Vũ  Thị-Bịa", "Văn Bịa", "Đỗ Đình Bịa")):
		insert("Employee", name=f"HR-EMP-9000{i}", employee_name=ten)
	bang = {"1388 - NGUYEN VAN BIA": ("Nhân viên", True), "3388 - Phải trả Nguyễn  Văn  Bịa (tiền nhà)": ("Phải trả nhân viên (tiền nhà)", True), "3411 - Vay Lê Bịa, Trần Thị Bịa": ("Vay nhân viên, nhân viên", True),
		"3417 - Vay Trần Thị Bịa, Lê Bịa": ("Vay nhân viên, nhân viên", True),
		"3415 - Vay do dinh bia (dài hạn)": ("Vay nhân viên (dài hạn)", True),
		"3412 - Vay Vũ Thị Bịa": ("Vay nhân viên", True), "6411 - Chi phí bán hàng": ("Chi phí bán hàng", False), "1386 - Phải thu Lan": ("Phải thu Lan", False),
		"3413 - Vay Nguyễn Văn Bịt": ("Vay Nguyễn Văn Bịt", False), "3414 - Vay le bia": ("Vay le bia", False), "1111 - Quỹ Phạm Bịa Bịa giữ": ("Quỹ nhân viên giữ", False),
		**{unicodedata.normalize("NFD", k): v for k, v in {"3416 - Vay ngắn hạn Nguyễn Văn Bịa": ("Vay ngắn hạn nhân viên", True), "6412 - Tiền công bốc xếp": ("Tiền công bốc xếp", True)}.items()}}   # gõ dấu rời
	x = bang_tk(thu, *((ten, None, None, {"1": "Asset", "3": "Liability", "6": "Expense"}[ten[0]], "Cash" if ten[:3] == "111" else "") for ten in bang))
	co = {k: (x[k].ten, sc.staff(x[k], "")) for k in bang}
	c("họ tên nhân viên trong tên tài khoản được thay, có dấu hay không, viết hoa hay không, đứng ở đâu; tên một chữ, tên trùng với tên việc, tên chỉ giống phần đầu thì để nguyên", co == bang, lech(co, bang))


# ═══════════════════════════════════════════════════════════════════════════
# B. Kỳ báo cáo
# ═══════════════════════════════════════════════════════════════════════════
def ky_bao_cao(c):
	print("B. Kỳ báo cáo và kỳ để so")
	nay = {"": ("month", "2026-10-01", "2026-10-31", "2026-10-27", "2026-09-01", "2026-09-27", "2025-10-01", "2025-10-27"),
		"2026-09": ("month", "2026-09-01", "2026-09-30", "2026-09-30", "2026-08-01", "2026-08-31", "2025-09-01", "2025-09-30"),
		"2026-03": ("month", "2026-03-01", "2026-03-31", "2026-03-31", "2026-02-01", "2026-02-28", "2025-03-01", "2025-03-31"),
		"2025-02": ("month", "2025-02-01", "2025-02-28", "2025-02-28", "2025-01-01", "2025-01-31", "2024-02-01", "2024-02-29"),   # cùng kỳ là tháng 2 có 29 ngày: lấy hết tháng
		"2026-q3": ("quarter", "2026-07-01", "2026-09-30", "2026-09-30", "2026-04-01", "2026-06-30", "2025-07-01", "2025-09-30"),
		"2026-q4": ("quarter", "2026-10-01", "2026-12-31", "2026-10-27", "2026-07-01", "2026-07-27", "2025-10-01", "2025-10-27"),
		"2026-q1": ("quarter", "2026-01-01", "2026-03-31", "2026-03-31", "2025-10-01", "2025-12-31", "2025-01-01", "2025-03-31"),
		"nam-2026": ("year", "2026-05-01", "2027-04-30", "2026-10-27", "2025-05-01", "2025-10-27", "2025-05-01", "2025-10-27"),
		"nam-2025": ("year", "2025-05-01", "2026-04-30", "2026-04-30", "2024-05-01", "2025-04-30", "2024-05-01", "2025-04-30"),
		"2026-10-05_2026-10-14": ("range", "2026-10-05", "2026-10-14", "2026-10-14", "2026-09-25", "2026-10-04", "2025-10-05", "2025-10-14"),
		"2026-10-20_2026-11-10": ("range", "2026-10-20", "2026-11-10", "2026-10-27", "2026-09-28", "2026-10-05", "2025-10-20", "2025-10-27")}

	def doc(ky, hom=HOM_NAY):
		p = sc.period(ky, hom)
		return p.kind, *map(str, (p.start, p.end, p.to, *p.prev, *p.last_year))
	co = {k: doc(k) for k in nay}
	c("tháng, quý, năm tài chính, từ ngày đến ngày; kỳ chưa hết thì kỳ trước và cùng kỳ cũng chỉ lấy ngần ấy ngày", co == nay, lech(co, nay))
	co = (doc("2026-03", D(2026, 3, 30))[3:], doc("2028-02", D(2028, 2, 29))[3:], doc("2026-05", D(2026, 5, 31))[4:6])
	c("30/03 so với tháng 2 chỉ có 28 ngày; 29/02 so với năm không nhuận; 31/05 so với hết tháng 4", co == (("2026-03-30", "2026-02-01", "2026-02-28", "2025-03-01", "2025-03-30"),
		("2028-02-29", "2028-01-01", "2028-01-31", "2027-02-01", "2027-02-28"), ("2026-04-01", "2026-04-30")), co)
	single("BC Settings", fy_start_month=1)
	c("năm tài chính trùng năm dương lịch", doc("nam-2025")[1:3] == ("2025-01-01", "2025-12-31"), doc("nam-2025"))
	single("BC Settings", fy_start_month=5)
	sai = {k: loi_cua(sc.period, k, HOM_NAY) for k in ("2026-13", "2026-1", "rác", "2026-q5", "nam-26", "2026-02-30_2026-03-01", "0000-05", "9999-12", "2026-10-14_2026-10-05", "2026-11", "nam-2027",
		"2026-10-28_2026-10-30", "2026-10\n", "2026-10'", "２０２６-10")}
	dung = {k: ("ValidationError", {"2026-10-14_2026-10-05": "Từ ngày phải trước đến ngày.", "2026-11": "Kỳ này chưa tới.", "nam-2027": "Kỳ này chưa tới.",
		"2026-10-28_2026-10-30": "Kỳ này chưa tới."}.get(k, "Kỳ báo cáo không hợp lệ.")) for k in sai}
	dung["2026-10\n"] = None   # khoảng trắng thừa ở hai đầu thì bỏ
	c("kỳ viết sai, ngày không có thật, kỳ chưa tới: báo bằng câu tiếng Việt", sai == dung, lech(sai, dung))
	c("báo cáo tài chính không xem theo khoảng ngày", loi_cua(tc.get_statements, "2026-10-01_2026-10-15") == ("ValidationError", "Báo cáo tài chính xem theo tháng, quý hoặc năm."))
	co = [sc.compare(sc.period("2026-10", HOM_NAY), so, dau)["has_data"] for so, dau in (("prev", D(2026, 9, 20)), ("prev", D(2026, 10, 1)), ("year", D(2026, 9, 1)), ("prev", None), ("year", D(2025, 10, 31)))]
	c("sổ bắt đầu giữa tháng 9 thì tháng 9 vẫn so được; kỳ để so nằm trước ngày có sổ thì không so", co == [True, False, False, False, True], co)


# ═══════════════════════════════════════════════════════════════════════════
# C. Kết chuyển
# ═══════════════════════════════════════════════════════════════════════════
def ket_chuyen(c):
	print("C. Bút toán nào là kết chuyển cuối kỳ")
	truong_hop = {   # tên: (các dòng, phần kết chuyển phải nhận ra)
		"doanh thu sang 911": ([("511", 100, 0), ("911", 0, 100)], {"511": (100, 0)}),
		"giá vốn, chi phí sang 911": ([("911", 85, 0), ("632", 0, 60), ("6427", 0, 25)], {"632": (0, 60), "6427": (0, 25)}),
		"911 sang lợi nhuận": ([("911", 15, 0), ("4212", 0, 15)], {}),
		"giá vốn dư có (hàng trả lại nhiều hơn hàng bán) sang 911": ([("632", 5, 0), ("911", 0, 5)], {"632": (5, 0)}),
		"một tờ thẳng sang 4212": ([("511", 100, 0), ("632", 0, 60), ("4212", 0, 40)], {"511": (100, 0), "632": (0, 60)}),
		"chi phí năm trước ghi vào chi phí năm nay": ([("6427", 9, 0), ("4211", 0, 9)], {}),
		"doanh thu năm trước ghi vào doanh thu năm nay": ([("4211", 9, 0), ("511", 0, 9)], {}),
		"đưa một khoản ra khỏi chi phí, trừ vào lợi nhuận": ([("4211", 8, 0), ("6427", 0, 8)], {"6427": (0, 8)}),
		"tờ lẫn hàng tồn kho: chỉ phần chi phí ghi có": ([("911", 10, 0), ("6411", 0, 7), ("156", 0, 3)], {"6411": (0, 7)}),
		"tờ lẫn chi phí thật: chỉ phần doanh thu ghi nợ": ([("511", 100, 0), ("6411", 5, 0), ("911", 0, 100), ("331", 0, 5, *nc(1))], {"511": (100, 0)}),
		"ghi thuế rồi kết chuyển ngay trong một tờ": ([("8211", 10, 0), ("3334", 0, 10), ("911", 10, 0), ("8211", 0, 10)], {"8211": (0, 10)}),
		"chiết khấu, hàng trả lại sang doanh thu": ([("511", 14, 0), ("5211", 0, 4), ("5213", 0, 10)], {"511": (14, 0), "5211": (0, 4), "5213": (0, 10)}),
		"tách chiết khấu ra khỏi doanh thu": ([("5211", 4, 0), ("511", 0, 4)], {}),
		"chi phí trả bằng tiền": ([("6427", 6, 0), ("1121", 0, 6)], {}),
		"bớt chi phí đã ghi thừa": ([("331", 6, 0, *nc(1)), ("6427", 0, 6)], {}),
	}

	def doc(tu, den):
		return {(so, str(ngay)): {KHOA[tk]: (trieu(no), trieu(co)) for tk, (no, co) in x.items()} for (_l, so, ngay), x in sc.closings(C, sc.accounts(C), tu, den).items()}
	with tam(sach=True):
		for ten, (dong, _d) in truong_hop.items():
			bt(ten, "2026-09-30", *dong)
		co, dung = {so: x for (so, _n), x in doc("2026-09-01", "2026-09-30").items()}, {ten: d for ten, (_x, d) in truong_hop.items() if d}
		c(f"{len(truong_hop)} kiểu bút toán viết tay", co == dung, lech(co, dung))
	with tam(sach=True):   # huỷ khi bật sổ cái bất biến: dòng gốc giữ nguyên, thêm dòng ghi ngược ở ngày huỷ
		for ten, (dong, _d) in truong_hop.items():
			bt(ten, "2026-09-30", *dong)
			bt(ten, "2026-10-08", *[(tk, x, no, *ai) for tk, no, x, *ai in dong])
		dung = {(ten, ngay): {tk: (x if ngay == "2026-09-30" else x[::-1]) for tk, x in d.items()} for ten, (_x, d) in truong_hop.items() if d for ngay in ("2026-09-30", "2026-10-08")}
		co = doc("2026-09-01", "2026-10-27")
		c("bút toán đã huỷ mà site giữ nguyên sổ cũ: dòng ghi ngược cũng là kết chuyển", co == dung, lech(co, dung))
		co = doc("2026-10-01", "2026-10-27")
		c("… kể cả khi dòng gốc nằm ở tháng trước", co == {k: v for k, v in dung.items() if k[1] > "2026-10"}, lech(co, {k: v for k, v in dung.items() if k[1] > "2026-10"}))
		d = ket_qua(bao_cao("2026-10"))
		c("… nên tháng huỷ chỉ còn phần huỷ của bút toán thật: chi phí giảm 9 + 6 − 6 + 5, doanh thu giảm 9 + 4, chiết khấu giảm 4, thuế giảm 10", (d["admin"][0], d["selling"][0], d["revenue"][0], d["deduction"][0],
			d["income_tax"][0]) == (-9, -5, -13, -4, -10), d)
	with tam(sach=True):
		ghi(PCV, "PCV-1", "2026-09-30", ("511", 100, 0), ("6427", 0, 30), ("4212", 0, 70))
		bt("KC-HUY", "2026-09-30", ("511", 100, 0), ("911", 0, 100), huy=1)
		insert("GL Entry", posting_date="2026-09-30", account=TEN["511"], debit=100 * M, credit=0, voucher_type="Journal Entry", voucher_no="KC-CTY", company=C2, is_cancelled=0, is_opening="No")
		insert("GL Entry", posting_date="2026-09-30", account=TEN["911"], debit=0, credit=100 * M, voucher_type="Journal Entry", voucher_no="KC-CTY", company=C2, is_cancelled=0, is_opening="No")
		ghi(HDB, "HD-911", "2026-09-30", ("131", 7, 0, *kh(1)), ("511", 0, 7), ("911", 0, 0))
		co = doc("2026-09-01", "2026-09-30")
		c("Period Closing Voucher là kết chuyển; tờ đã huỷ, tờ của công ty khác, chứng từ không phải bút toán thì không", co == {("PCV-1", "2026-09-30"): {"511": (100, 0), "6427": (0, 30)}}, co)


# ═══════════════════════════════════════════════════════════════════════════
# D. Bảng cân đối
# ═══════════════════════════════════════════════════════════════════════════
CHUA = tc.UNCLOSED


def bang_can_doi(c):
	print("D. Bảng cân đối")
	d = bao_cao("2026-10")
	ben, dong = can_doi(d)
	c("tháng 10: tài sản 1.145,7 = nợ phải trả 299,2 + vốn 846,5; đầu tháng 1.121,2 = 333,2 + 788",
		ben == {"assets": (1145.7, 1121.2), "liabilities": (299.2, 333.2), "equity": (846.5, 788)} and d["balance"]["diff"] == 0, (ben, d["balance"]["diff"]))
	dung = {
		"cash": (361.3, 382, {"1111": (47.5, 50), "1121": (313.8, 332)}), "receivable": (431.2, 369.2, {"131": (431.2, 369.2)}),
		"supplier_advance": (25, 10, {"331": (25, 10)}), "other_receivable": (3, 0, {"141": (3, 0)}), "stock": (160, 200, {"156": (160, 200)}), "vat": (5.2, 0, {"1331": (5.2, 0)}),
		"fixed": (160, 160, {"211": (200, 200), "2141": (-40, -40)}), "payable": (44, 60, {"331": (44, 60)}), "tax": (45.2, 33.2, {"33311": (35.2, 23.2), "3334": (10, 10)}),
		"wages": (60, 90, {"334": (60, 90)}), "loan": (150, 150, {"341": (150, 150)}), "capital": (700, 700, {"411": (700, 700)}),
		"retained": (146.5, 88, {"4211": (40, 40), "4212": (48, 48), CHUA: (58.5, 0)})}
	c("từng dòng, từng tài khoản: nhà cung cấp 1 được trả quá 15 thì sang trả trước, không trừ vào nợ nhà cung cấp 3", dong == dung and list(dong) == list(dung), lech(dong, dung) or list(dong))
	c("lãi từ đầu năm tài chính 15 − 5 + 38 + 58,5 = 106,5, đã nằm trong dòng lãi để lại", d["balance"]["year"] == {"from": "2026-05-01", "profit": 106.5 * M}, d["balance"]["year"])
	c("so với đầu ngày 01/10, có số; một chứng từ ghi ngày sau hôm nay không tính", (d["balance"]["compare"], d["meta"]["later"]) == ({"date": "2026-10-01", "has_data": True}, 1),
		(d["balance"]["compare"], d["meta"]))
	with tam():
		bt("JV-NAY", "2026-10-27", ("1111", 7, 0), ("711", 0, 7))
		bt("JV-NAM-TRUOC", "2026-04-20", ("1111", 9, 0), ("711", 0, 9))
		d = bao_cao("2026-10")
		c("chứng từ ghi hôm nay tính đủ, không phải chứng từ ghi ngày sau; thu nhập trước 01/05 không thuộc lãi năm tài chính này", (can_doi(d)[0]["assets"][0], d["meta"]["later"], trieu(d["balance"]["year"]["profit"]))
			== (1161.7, 1, 113.5), (can_doi(d)[0], d["meta"], d["balance"]["year"]))
	d = bao_cao("2026-08")
	ben, dong = can_doi(d)
	c("tháng 8 đã khoá sổ: 1.058 = 308 + 750; khách 2 trả trước 20 nằm ở nợ phải trả", ben == {"assets": (1058, 1043), "liabilities": (308, 288), "equity": (750, 755)}
		and dong["customer_advance"] == (20, 20, {"131": (20, 20)}) and dong["receivable"] == (188, 188, {"131": (188, 188)}) and dong["retained"] == (50, 55, {"4211": (40, 40), "4212": (10, 15)}),
		(ben, dong))
	d = bao_cao("2026-q3")
	c("quý 3: cột đầu kỳ là số dư ban đầu nhập ngày 30/06, tài sản 1.000", can_doi(d)[0]["assets"] == (1121.2, 1000) and d["balance"]["compare"] == {"date": "2026-07-01", "has_data": True}, can_doi(d)[0])
	d = bao_cao("nam-2026")
	c("năm tài chính: số dư ban đầu nhập giữa năm vẫn là số dư đầu kỳ", can_doi(d)[0] == {"assets": (1145.7, 1000), "liabilities": (299.2, 260), "equity": (846.5, 740)}, can_doi(d)[0])
	d = bao_cao("2026-10", "year")
	c("so với cùng kỳ năm trước mà ngày đó chưa có sổ: không có cột để so", d["balance"]["compare"] == {"date": "2025-10-27", "has_data": False}
		and all(x["prev"] is None and all(a["prev"] is None for y in x["lines"] for a in y["accounts"]) for x in d["balance"]["sides"]), d["balance"]["compare"])
	with tam():   # năm trước có sổ: số dư hết ngày 27/10/2025, tháng dở dang phải đọc riêng
		bt("JV-NT-1", "2025-10-27", ("1111", 9, 0), ("411", 0, 9))
		bt("JV-NT-2", "2025-10-28", ("1111", 4, 0), ("411", 0, 4))
		d = bao_cao("2026-10", "year")
		c("cùng kỳ năm trước: đúng hết ngày 27/10/2025, chưa kể ngày 28", can_doi(d)[0] == {"assets": (1158.7, 9), "liabilities": (299.2, 0), "equity": (859.5, 9)}, can_doi(d)[0])
	hai_ben(c)


def hai_ben(c):
	"""Tài khoản có thể dư hai bên: ai nợ mình thì ở tài sản, mình nợ ai thì ở nợ phải trả."""
	def dong_cua(*dong, ky="2026-10"):
		with tam(sach=True):
			if any(x[0] in RIENG for x in dong):
				fx.tam_ung_rieng()
			bt("JV-1", "2026-10-05", *dong)
			d = bao_cao(ky)
			return {k: x[0] for k, x in can_doi(d)[1].items()}, d["balance"]["diff"]
	bang = {
		"khách nợ ở tài khoản này, trả trước ở tài khoản kia: cộng lại một số": ([("131", 30, 0, *kh(1)), ("1312", 0, 12, *kh(1)), ("1312", 0, 5, *kh(2)), ("411", 0, 13)],
			{"receivable": 18, "customer_advance": 5, "capital": 13}),
		"nhân viên, nhà cung cấp ghi trên 131: phải thu khác, phải trả khác": ([("131", 7, 0, *nv(1)), ("131", 0, 4, *nc(1)), ("411", 0, 3)], {"other_receivable": 7, "other_payable": 4, "capital": 3}),
		"dòng 131 không ghi khách: cả tài khoản một số dư": ([("131", 9, 0), ("131", 0, 2), ("131", 0, 3, *kh(1)), ("411", 0, 4)], {"receivable": 7, "customer_advance": 3, "capital": 4}),
		"tính lương ghi một số chung, trả lương ghi tên từng người: còn nợ lương 12, không ai nợ lại": ([("6411", 30, 0), ("334", 0, 30), ("334", 10, 0, *nv(1)), ("334", 8, 0, *nv(2)), ("1111", 0, 18)],
			{"cash": -18, "wages": 12, "retained": -30}),
		"tạm ứng dòng nào cũng có tên: người còn giữ tiền, người chi quá": ([("141", 20, 0, *nv(1)), ("141", 0, 6, *nv(2)), ("411", 0, 14)], {"other_receivable": 20, "other_payable": 6, "capital": 14}),
		"mới kết chuyển sang 911, chưa sang 421: vẫn là lãi chưa chia": ([("131", 100, 0, *kh(1)), ("511", 0, 100), ("511", 100, 0), ("911", 0, 100)], {"receivable": 100, "retained": 100}),
		"tạm ứng mở riêng cho từng người, dòng có tên dòng không: mỗi tài khoản một người": ([(RIENG[0], 20, 0), (RIENG[0], 0, 2, *nv(1)), (RIENG[1], 0, 6), (RIENG[2], 1, 0, *nv(2)), ("411", 0, 13)],
			{"other_receivable": 19, "other_payable": 6, "capital": 13}),
		"thuế nộp thừa sang tài sản": ([("3334", 5, 0), ("3331", 0, 9), ("411", 4, 0)], {"tax_paid": 5, "tax": 9, "capital": -4}),
		"tài khoản số dư ban đầu tạm": ([("1111", 6, 0), ("TAM", 0, 6)], {"cash": 6, "temporary": 6}),
		"hàng về chưa có hoá đơn": ([("156", 8, 0), ("SRB", 0, 8)], {"stock": 8, "unbilled": 8}),
		"chứng từ chỉ ghi một bên": ([("156", 12.5, 0)], {"stock": 12.5}),
	}
	for ten, (dong, dung) in bang.items():
		co, le = dong_cua(*dong)
		c(ten, co == dung and le == (12.5 * M if "một bên" in ten else 0), (co, le))
	with tam(sach=True):
		bt("JV-1", "2026-10-05", ("1111", 5, 0), ("411", 0, 5))
		frappe.db.sql("UPDATE `tabGL Entry` SET account = %s WHERE account = %s", (TEN["1111"].upper(), TEN["1111"]))
		bt("JV-2", "2026-10-06", ("1111", 4, 0), ("411", 0, 4))
		bt("JV-3", "2026-10-07", ("998 - Đã xoá", 3, 0), ("411", 0, 3))
		d = bao_cao("2026-10")
		c("sổ cái ghi tên tài khoản khác chữ hoa thường vẫn là một tài khoản; tài khoản không còn trong danh mục vẫn hiện, hai bên vẫn cân",
			(can_doi(d)[1], d["balance"]["diff"]) == ({"cash": (9, None, {"1111": (9, None)}), "other_asset": (3, None, {"998 - Đã xoá": (3, None)}), "capital": (12, None, {"411": (12, None)})}, 0), can_doi(d)[1])
	with tam(sach=True):
		insert("Finance Book", name="SO-CHINH", finance_book_name="SO-CHINH")
		insert("Finance Book", name="SO-PHU", finance_book_name="SO-PHU")
		frappe.db.sql("UPDATE `tabCompany` SET default_finance_book = 'SO-CHINH' WHERE name = %s", C)
		for i, so in enumerate((None, "", "SO-CHINH", "SO-PHU")):
			bt(f"JV-{i}", "2026-10-05", ("1111", 10 ** i / 100, 0), ("411", 0, 10 ** i / 100), finance_book=so)
		c("công ty có nhiều sổ (Finance Book): sổ mặc định và các dòng không ghi sổ, như báo cáo của ERPNext", can_doi(bao_cao("2026-10"))[1]["cash"][0] == 1.11, can_doi(bao_cao("2026-10"))[1])


# ═══════════════════════════════════════════════════════════════════════════
# E. Kết quả kinh doanh
# ═══════════════════════════════════════════════════════════════════════════
def kinh_doanh(c):
	print("E. Kết quả kinh doanh")
	d = bao_cao("2026-10")
	x = d["income"]
	dung = {"revenue": (150, 200), "deduction": (0, 14), "net_revenue": (150, 186), "cost": (80, 110), "gross": (70, 76), "selling": (12, 0), "admin": (0, 0), "unsorted": (.5, 0), "operating": (57.5, 76),
		"other_income": (2, 0), "other_cost": (1, 0), "before_tax": (58.5, 76), "net": (58.5, 76)}
	c("tháng 10 đến ngày 27, so với tháng 9 cũng đến ngày 27: chưa kể lương, điện, lãi vay, thuế ghi ngày 30/09", ket_qua(d) == dung, lech(ket_qua(d), dung))
	c("cả tháng 9 lãi trước thuế 48, để người xem biết cuối tháng còn chi phí", x["full"] == {"from": "2026-09-01", "to": "2026-09-30", "before_tax": 48 * M}, x["full"])
	dung = [("volume", round(-36 * 76 / 186, 4)), ("margin", round(70 - 150 * 76 / 186, 4)), ("selling", -12), ("admin", -.5), ("other", 1)]
	co = [(w["key"], round(w["effect"] / M, 4)) for w in x["why"]]
	c("vì sao kém 17,5: bán ít hơn 14,71, lãi gộp mỗi đồng cao hơn 8,71, bán hàng 12, chưa xếp loại 0,5, khác 1", co == dung and round(sum(w["effect"] for w in x["why"])) == -17.5 * M, co)
	c("… kèm số từ đâu tới đâu: doanh thu thuần 186 → 150, tỷ lệ lãi gộp 40,86% → 46,67%, chi phí 0 → 12", [(w["from"], w["to"]) for w in x["why"][:3]] == [(186 * M, 150 * M), (40.86, 46.67), (0, 12 * M)],
		x["why"][:3])
	c("còn thiếu so với ba tháng trước: nhân viên quản lý 20, dịch vụ 5; lãi vay chỉ có ở tháng 9 thì không nhắc", x["missing"] == {"month": "2026-10", "amount": 25 * M, "accounts": [
		{"key": "6421", "no": "6421", "name": "Chi phí nhân viên quản lý", "amount": 20 * M}, {"key": "6427", "no": "6427", "name": "Chi phí dịch vụ mua ngoài", "amount": 5 * M}]}, x["missing"])
	co = [(m["key"], trieu(m["revenue"]), trieu(m["before_tax"])) for m in x["months"] if m["has_data"]]
	c("12 tháng, bốn tháng có sổ; tháng đã khoá sổ vẫn ra lãi lỗ thật", len(x["months"]) == 12 and x["months"][0]["key"] == "2025-11" and co == [("2026-07", 100, 15), ("2026-08", 50, -5), ("2026-09", 186, 48),
		("2026-10", 150, 58.5)], co)
	d = bao_cao("2026-09")
	dung = {"revenue": (200, 50), "deduction": (14, 0), "net_revenue": (186, 50), "cost": (110, 30), "gross": (76, 20), "selling": (0, 0), "admin": (25, 25), "fin_cost": (3, 0), "operating": (48, -5),
		"before_tax": (48, -5), "income_tax": (10, 0), "net": (38, -5)}
	c("tháng 9 trọn vẹn so với tháng 8", ket_qua(d) == dung, lech(ket_qua(d), dung))
	c("… hết tháng rồi thì không có câu nhắc của tháng dở dang; hai tờ kết chuyển đã bỏ ra; không thiếu chi phí nào", (d["income"]["full"], d["income"]["closed"], d["income"]["missing"]) == (None, 2, None),
		(d["income"]["full"], d["income"]["closed"], d["income"]["missing"]))
	c("số tờ kết chuyển: tháng 7 qua 911 có 4, tháng 8 có 1, tháng 10 chưa có", [bao_cao(ky)["income"]["closed"] for ky in ("2026-07", "2026-08", "2026-10", "2026-q3")] == [4, 1, 0, 7])
	d = bao_cao("2026-07")
	c("tháng đầu có sổ: không có kỳ để so, không có phần vì sao", ket_qua(d)["before_tax"] == (15, None) and d["income"]["why"] is None and not d["compare"]["has_data"], ket_qua(d))
	d = bao_cao("2026-08")
	co = [(w["key"], trieu(w["effect"])) for w in d["income"]["why"]]
	c("từ lãi 15 xuống lỗ 5: cả 20 là do bán ít đi, tỷ lệ lãi gộp vẫn 40%", co == [("volume", -20)], co)
	d = bao_cao("nam-2026")
	dung = {"revenue": 500, "deduction": 14, "net_revenue": 486, "cost": 280, "gross": 206, "selling": 12, "admin": 75, "unsorted": .5, "fin_cost": 3, "operating": 115.5, "other_income": 2, "other_cost": 1,
		"before_tax": 116.5, "income_tax": 10, "net": 106.5}
	c("năm tài chính cộng đủ bốn tháng", {k: v[0] for k, v in ket_qua(d).items()} == dung, lech({k: v[0] for k, v in ket_qua(d).items()}, dung))
	co = [(x["key"], x["op"], [(a["no"], trieu(a["amount"])) for a in x["accounts"]]) for x in d["income"]["lines"] if x["op"] != "="]
	c("mở từng dòng ra các tài khoản, số chi phí là số dương", co == [("revenue", "", [("511", 500)]), ("deduction", "-", [("5211", 4), ("5213", 10)]), ("cost", "-", [("632", 280)]), ("selling", "-", [("6411", 12)]),
		("admin", "-", [("6421", 60), ("6427", 15)]), ("unsorted", "-", [("", .5)]), ("fin_cost", "-", [("635", 3)]), ("other_income", "+", [("711", 2)]), ("other_cost", "-", [("811", 1)]),
		("income_tax", "-", [("8211", 10)])], co)
	with tam(sach=True):
		ghi(HDB, "HD-A", "2025-10-05", ("131", 10, 0, *kh(1)), ("511", 0, 10))
		ghi(HDB, "HD-B", "2025-10-27", ("131", 20, 0, *kh(1)), ("511", 0, 20))
		ghi(HDB, "HD-C", "2025-10-28", ("131", 40, 0, *kh(1)), ("511", 0, 40))
		bt("KC", "2025-10-31", ("511", 70, 0), ("911", 0, 70))
		bt("JV-GIA-VON", "2026-10-05", ("632", 6, 0), ("156", 0, 6))
		ghi(HDB, "TH", "2026-10-06", ("511", 5, 0), ("131", 0, 5, *kh(1)))
		d = bao_cao("2026-10", "year")
		c("so cùng kỳ năm trước: chỉ đến 27/10/2025 = 30, cả tháng 70; kỳ này doanh thu âm nên không tách lượng bán với tỷ lệ lãi", ket_qua(d)["revenue"] == (-5, 30)
			and d["income"]["full"] == {"from": "2025-10-01", "to": "2025-10-31", "before_tax": 70 * M}
			and [(w["key"], trieu(w["effect"]), trieu(w["from"]), trieu(w["to"])) for w in d["income"]["why"]] == [("gross", -41, 30, -11)], (ket_qua(d), d["income"]["full"], d["income"]["why"]))
	with tam(sach=True):   # ba tháng trước phải tháng nào cũng có; khoản hoàn lại không phải chi phí
		for i, ngay in enumerate(("2026-07-31", "2026-08-31", "2026-09-30")):
			bt(f"JV-A{i}", ngay, ("6411", 7, 0), ("1111", 0, 7))
			bt(f"JV-B{i}", ngay, ("6427", 5 + i, 0), ("1111", 0, 5 + i))
			bt(f"JV-C{i}", ngay, ("811", 5, 0), ("632", 5, 0), ("1111", 0, 10))
			if i:
				bt(f"JV-D{i}", ngay, ("635", 5, 0), ("1111", 0, 5))
		bt("JV-N", "2026-10-05", ("6411", 1, 0), ("1111", 0, 1))
		co = [(x and (x["month"], trieu(x["amount"]), [a["no"] for a in x["accounts"]])) for x in (bao_cao(ky)["income"]["missing"] for ky in ("2026-10", "2026-09", "nam-2026", "2026-q4"))]
		c("chỉ nhắc 6427 (tháng 9 ghi 7): 6411 đã có, 635 mới có hai tháng, chi phí khác và giá vốn không phải khoản tháng nào cũng ghi", co == [("2026-10", 7, ["6427"]), None, ("2026-10", 7, ["6427"]),
			("2026-10", 7, ["6427"])], co)


# ═══════════════════════════════════════════════════════════════════════════
# F. Từng tài khoản
# ═══════════════════════════════════════════════════════════════════════════
def chi_tiet(c):
	print("F. Từng tài khoản và sổ chi tiết")
	co = tung_tk(bao_cao("2026-10"))
	dung = {"1111": ("assets", 50, 2, 4.5, 47.5), "1121": ("assets", 332, 100, 118.2, 313.8), "131": ("assets", 369.2, 162, 100, 431.2), "1331": ("assets", 0, 5.2, 0, 5.2), "141": ("assets", 0, 3, 0, 3),
		"156": ("assets", 200, 40, 80, 160), "211": ("assets", 200, 0, 0, 200), "2141": ("assets", -40, 0, 0, -40), "331": ("liabilities", 50, 44, 75, 19), "33311": ("liabilities", 23.2, 12, 0, 35.2),
		"3334": ("liabilities", 10, 0, 0, 10), "334": ("liabilities", 90, 0, 30, 60), "341": ("liabilities", 150, 0, 0, 150), "411": ("equity", 700, 0, 0, 700), "4211": ("equity", 40, 0, 0, 40),
		"4212": ("equity", 48, 0, 0, 48), "511": ("income", None, 150, 0, 150), "632": ("expense", None, 80, 0, 80), "6411": ("expense", None, 12, 0, 12), "711": ("income", None, 2, 0, 2),
		"811": ("expense", None, 1, 0, 1), "Chi phí lặt vặt": ("expense", None, .5, 0, .5)}
	c("mọi tài khoản có số, theo thứ tự số hiệu; tăng, giảm theo chiều của từng loại", co == dung and list(co) == list(dung), lech(co, dung) or list(co))
	co = {k: tung_tk(bao_cao("nam-2026")).get(k) for k in ("1111", "411")}
	c("năm tài chính: số dư ban đầu nhập giữa năm là đầu kỳ, không phải tăng trong kỳ", co == {"1111": ("assets", 50, 2, 4.5, 47.5), "411": ("equity", 700, 0, 0, 700)}, co)
	d = bao_cao("2026-09")
	co = {k: x for k, x in tung_tk(d).items() if x[0] in ("income", "expense") or k == "4212"}
	dung = {"4212": ("equity", 10, 38, 0, 48), "511": ("income", None, 200, 0, 200), "5211": ("income", None, 4, 0, 4), "5213": ("income", None, 10, 0, 10), "632": ("expense", None, 110, 0, 110),
		"635": ("expense", None, 3, 0, 3), "6421": ("expense", None, 20, 0, 20), "6427": ("expense", None, 5, 0, 5), "8211": ("expense", None, 10, 0, 10)}
	c("tháng đã khoá sổ: doanh thu, chi phí không kể bút toán kết chuyển, lợi nhuận thì có", co == dung, lech(co, dung))
	c("chiết khấu, hàng trả lại nằm cạnh doanh thu, ghi rõ là số trừ", {a["no"]: a.get("hint") for a in d["accounts"] if a["group"] == "income"} == {"511": None, "5211": "trừ vào doanh thu", "5213": "trừ vào doanh thu"})
	c("911 cùng nhóm với lợi nhuận, vào 100 ra 100", tung_tk(bao_cao("2026-07"))["911"] == ("equity", 0, 100, 100, 0), tung_tk(bao_cao("2026-07")).get("911"))

	d = so_tk("131", "2026-10")
	c("sổ 131: mới nhất trước, số dư sau từng dòng", (trieu(d["opening"]), trieu(d["inc"]), trieu(d["dec"]), trieu(d["closing"]), dong_so(d)) == (369.2, 162, 100, 431.2,
		[("5/10", "PT-4", 0, 100, 431.2), ("2/10", "HD-4", 162, 0, 531.2)]), dong_so(d))
	c("… phiếu thu của ai, đối ứng tài khoản nào; giá vốn, hàng xuất kho trên hoá đơn không phải đối ứng của tiền hàng", [(r["kind"], r["customer"], [(x["no"], trieu(x["amount"]), x.get("cash")) for x in r["counter"]])
		for r in d["rows"]] == [("Phiếu thu", "Khách thử 01", [("1121", 100, True)]), ("Hoá đơn bán hàng", "Khách thử 03", [("511", 150, None), ("33311", 12, None)])], d["rows"])
	co = [(r["voucher"], r["kind"]) for r in so_tk("131", "2026-09")["rows"]]
	c("… hoá đơn trả hàng gọi đúng tên", co == [("JV-CK", "Bút toán"), ("TH-3", "Hoá đơn trả hàng"), ("HD-3", "Hoá đơn bán hàng")], co)
	c("… ba khách còn nợ 431,2, không ai trả trước", d["split"] == {"receivable": 431.2 * M, "receivable_count": 3, "payable": 0, "payable_count": 0, "party": "customer"}, d["split"])
	c("… tháng 8: một khách còn nợ 188, một khách trả trước 20, số dư tài khoản 168", (lambda x: (x["split"], x["closing"], x["rows"]))(so_tk("131", "2026-08")) == ({"receivable": 188 * M, "receivable_count": 1, "payable": 20 * M,
		"payable_count": 1, "party": "customer"}, 168 * M, []))
	with tam():
		bt("JV-LECH", "2026-10-08", ("131", 5, 0, *kh(1)))
		r = so_tk("131", "2026-10")["rows"][0]
		c("… chứng từ chỉ ghi một bên thì không có đối ứng, không lấy chính tài khoản đó làm đối ứng", (r["voucher"], r["counter"], r["customer"]) == ("JV-LECH", [], "Khách thử 01"), r)
	d = so_tk("331", "2026-10")
	c("sổ 331: tăng là ghi có; trả trước hai nhà cung cấp 25, còn nợ một nhà 44", (trieu(d["opening"]), trieu(d["inc"]), trieu(d["dec"]), trieu(d["closing"]), d["account"]["side"], d["split"]) == (50, 44, 75, 19, "credit",
		{"receivable": 25 * M, "receivable_count": 2, "payable": 44 * M, "payable_count": 1, "party": "supplier"}), (d["split"], d["account"]))
	with tam(sach=True):   # nhân viên 1 cầm 20 tạm ứng, 131 lại ghi nợ công ty 26 (chi hộ); nhân viên 2 chi quá 4; khách 1 còn nợ 9
		bt("JV-1", "2026-10-05", ("141", 20, 0, *nv(1)), ("131", 0, 26, *nv(1)), ("141", 0, 4, *nv(2)), ("131", 9, 0, *kh(1)), ("331", 3, 0, *nv(3)), ("331", 0, 5, *nc(1)), ("411", 3, 0))
		x = {k: v[2] for k, v in can_doi(bao_cao("2026-10"))[1].items()}
		co = {k: so_tk(k, "2026-10")["split"] for k in ("131", "141", "331")}
		tach = lambda thu, tra: {"receivable": thu * M, "payable": tra * M, "party": "", "receivable_count": None, "payable_count": None}  # noqa: E731
		c("người ghi ở hai tài khoản: bảng cân đối cộng lại một số rồi mới xếp bên (nhân viên 1: 20 − 26 = nợ người đó 6), sổ từng tài khoản tách đúng như vậy, không đếm nhân viên",
			x == {"receivable": {"131": (9, None)}, "other_receivable": {"331": (3, None)}, "payable": {"331": (5, None)}, "other_payable": {"131": (26, None), "141": (-16, None)}, "capital": {"411": (-3, None)}}
			and co == {"131": tach(9, 26), "141": tach(0, -16), "331": tach(3, 5)}, (x, co))
	d = so_tk("511", "2026-09")
	c("sổ 511 của tháng đã khoá: chỉ hoá đơn, số dư là số cộng dồn trong kỳ; hai tờ kết chuyển 200 nói riêng", (d["opening"], trieu(d["closing"]), dong_so(d), d["closed"], d["split"], d["account"]["kind"]) == (None, 200,
		[("3/9", "HD-3", 200, 0, 200)], {"count": 2, "amount": 200 * M}, None, "profit"), (dong_so(d), d["closed"]))
	d = so_tk("156", "2026-10")
	c("sổ 156: hàng xuất bán đối ứng giá vốn, hàng nhập đối ứng nhà cung cấp", [(r["voucher"], [(x["no"], trieu(x["amount"])) for x in r["counter"]], r.get("supplier")) for r in d["rows"]] == [("HM-1", [("331", 44)], "Nhà cung cấp thử 03"),
		("HD-4", [("632", 80)], None)], d["rows"])
	d = so_tk("4212", "2026-q3")
	c("sổ 4212: ba lần kết chuyển lãi, lỗ, tờ nào có chi phí nhân viên cũng không bị coi là tiền của nhân viên", dong_so(d) == [("30/9", "KC-9", 38, 0, 48), ("31/8", "PCV-8", 0, 5, 10), ("31/7", "KC-7-LAI", 15, 0, 15)], dong_so(d))
	c("… tên loại chứng từ bằng tiếng Việt", [r["kind"] for r in d["rows"]] == ["Bút toán", "Phiếu khoá sổ kỳ", "Bút toán"], [r["kind"] for r in d["rows"]])
	d = so_tk(sc.accounts(C)[TEN["LA"]].ma, "2026-10")
	c("tài khoản không có số hiệu mở bằng mã băm", (d["account"]["no"], d["account"]["name"], trieu(d["closing"])) == ("", "Chi phí lặt vặt", .5), d["account"])
	co = {k: loi_cua(tc.get_account, k) for k in ("", "999", TEN["131"], "1111 - KHAC", None)}
	c("khoá lạ, tên trên ERPNext, tài khoản của công ty khác: không tìm thấy", set(co.values()) == {("ValidationError", "Không tìm thấy tài khoản này.")}, co)
	a, b = (goi(ham, "1121", "2026-10", "big", "out") for ham in (tc.get_account, dt.get_account))
	c("tài khoản tiền: sổ mở từ đây và từ Dòng tiền là một, cả khi xếp số lớn trước và chỉ xem tiền ra", a == b and a["account"]["kind"] == "cash" and [x["dec"] for x in a["rows"]] == [75 * M, 30 * M, 13.2 * M], a["rows"])
	cat_bot(c)


def cat_bot(c):
	"""Nhiều chứng từ quá thì chỉ liệt kê phần mới nhất, số cộng vẫn đủ."""
	with tam(sach=True):
		for i in range(1, 10):
			bt(f"JV-{i}", f"2026-10-0{i}", ("6427", i, 0), ("331", 0, i, *nc(1)))
			bt(f"NV-{i}", f"2026-10-0{i}", ("6427", .1, 0), ("141", 0, .1, *nv(1)))
		goc, sc.MAX_ROWS = sc.MAX_ROWS, 6
		try:
			d, lon = so_tk("6427", "2026-10"), so_tk("6427", "2026-10", xep="big")
			vua = so_tk("6427", "2026-10-07_2026-10-09")
		finally:
			sc.MAX_ROWS = goc
		c("chỉ hiện 6 dòng mới nhất, số cộng vẫn đủ 45,9; dòng của nhân viên đứng dưới các chứng từ khác của ngày đó", d["cut"] and trieu(d["closing"]) == 45.9
			and dong_so(d) == [("9/10", "JV-9", 9, 0, 45.9), ("9/10", "nhân viên", .1, 0, 36.9), ("8/10", "JV-8", 8, 0, 36.8), ("8/10", "nhân viên", .1, 0, 28.8), ("7/10", "JV-7", 7, 0, 28.7),
				("7/10", "nhân viên", .1, 0, 21.7)], (d["cut"], dong_so(d)))
		c("… số lớn trước: 9, 8, 7, 6, 5, 4, không có số dư chạy", lon["cut"] and [(r["voucher"], r["balance"]) for r in lon["rows"]] == [(f"JV-{i}", None) for i in (9, 8, 7, 6, 5, 4)], dong_so(lon))
		c("… vừa đủ 6 dòng thì không báo còn nữa", not vua["cut"] and len(vua["rows"]) == 6, (vua["cut"], len(vua["rows"])))
	with tam(sach=True):   # số lớn nằm ở ngày cũ; mỗi tờ ba dòng trên cùng tài khoản
		for i in range(1, 10):
			bt(f"JV-{i}", f"2026-10-0{i}", *[("6427", 10 - i, 0)] * 3, ("331", 0, 30 - 3 * i, *nc(1)))
		bt("JV-0", "2026-10-09", ("6427", 0, 0), ("331", 0, 0, *nc(1)))   # ERPNext ghi dòng 0 đồng ở bút toán chênh lệch tỷ giá: không chiếm chỗ
		goc, sc.MAX_ROWS = sc.MAX_ROWS, 4
		try:
			d, lon = so_tk("6427", "2026-10"), so_tk("6427", "2026-10", xep="big")
		finally:
			sc.MAX_ROWS = goc
		c("mỗi tờ ba dòng thì vẫn đủ bốn tờ mới nhất; số lớn trước thì tìm trong cả kỳ, không chỉ mấy ngày cuối", d["cut"] and lon["cut"] and [r["voucher"] for r in d["rows"]] == ["JV-9", "JV-8", "JV-7", "JV-6"]
			and [(r["voucher"], trieu(r["inc"])) for r in lon["rows"]] == [("JV-1", 27), ("JV-2", 24), ("JV-3", 21), ("JV-4", 18)], (dong_so(d), dong_so(lon)))
	with tam(sach=True):
		insert(HDM, name="HM-TRA", docstatus=1, company=C, is_return=1, supplier="NCC-1")
		ghi(HDM, "HM-TRA", "2026-10-05", ("331", 6, 0, *nc(1)), ("156", 0, 6))
		for so in ("JV-B", "JV-C", "JV-A"):
			bt(so, "2026-10-05", ("331", 1, 0, *nc(1)), ("711", 0, 1))
		co = [(r["voucher"], r["kind"]) for r in so_tk("331", "2026-10")["rows"]]
		c("trong một ngày: tờ ghi sau đứng trước, không theo số chứng từ; trả hàng cho nhà cung cấp gọi đúng tên", co == [("JV-A", "Bút toán"), ("JV-C", "Bút toán"), ("JV-B", "Bút toán"),
			("HM-TRA", "Hoá đơn trả hàng cho nhà cung cấp")], co)
	with tam(sach=True):   # các tờ kết chuyển bị bỏ ra không được làm hụt số dòng hiện
		for i in range(1, 9):
			ghi(HDB, f"HD-{i}", f"2026-10-0{i}", ("131", i, 0, *kh(1)), ("511", 0, i))
			bt(f"KC-{i}", f"2026-10-1{i}", ("511", i, 0), ("911", 0, i))
		goc, sc.MAX_ROWS = sc.MAX_ROWS, 5
		try:
			d = so_tk("511", "2026-10")
		finally:
			sc.MAX_ROWS = goc
		c("tám tờ kết chuyển mới hơn không chiếm chỗ của năm hoá đơn", d["cut"] and [r["voucher"] for r in d["rows"]] == [f"HD-{i}" for i in (8, 7, 6, 5, 4)] and d["closed"] == {"count": 8, "amount": 36 * M}, dong_so(d))
	with tam(sach=True):
		bt("JV-10", "2026-10-05", ("6427", 55, 0), *[("131", 0, i, *kh(1 + i % 3)) for i in range(1, 11)])
		bt("JV-QUA", "2026-10-06", ("131", 9, 0, *kh(1)), ("131", 0, 9, *kh(2)))
		bt("JV-TU", "2026-10-07", ("131", 4, 0, *kh(1)), ("131", 0, 4, *kh(1)))
		bt("JV-HAI", "2026-10-08", *[("131", i, 0, *kh(i)) for i in range(1, 6)], *[("331", 0, i, *nc(i)) for i in range(1, 6)], ("811", 0, 0))
		d = so_tk("6427", "2026-10")
		c("bút toán của ba khách: nói số khách thay cho tên; ai bao nhiêu nằm ở từng dòng đối ứng", [(r.get("customer"), r.get("customers"), [(x["customer"], trieu(x["amount"])) for x in r["counter"]]) for r in d["rows"]]
			== [(None, 3, [("Khách thử 02", 22), ("Khách thử 01", 18), ("Khách thử 03", 15)])], d["rows"])
		d = {r["voucher"]: r for r in so_tk("131", "2026-10")["rows"]}
		c("chuyển nợ giữa hai khách: đối ứng là chính hai khách đó, khách 1 tăng 9, khách 2 giảm 9; ghi qua lại đúng một khách thì không có đối ứng", (trieu(d["JV-QUA"]["inc"]), trieu(d["JV-QUA"]["dec"]), sorted((x["customer"], trieu(x["amount"])) for x in d["JV-QUA"]["counter"]),
			d["JV-TU"]["counter"], d["JV-TU"]["customer"]) == (9, 9, [("Khách thử 01", 9), ("Khách thử 02", -9)], [], "Khách thử 01"), (d["JV-QUA"], d["JV-TU"]))
		c("tờ vừa có khách vừa có nhà cung cấp: không đếm chung hai loại", not {"customers", "suppliers", "customer", "supplier"} & set(d["JV-HAI"]) and len(d["JV-HAI"]["counter"]) == 5, d["JV-HAI"])
	with tam(sach=True):
		bt("JV-12", "2026-10-05", ("6427", 78, 0), *[("131", 0, i, "Customer", f"KH-{i}") for i in range(1, 13)])
		r = so_tk("6427", "2026-10")["rows"][0]
		c("mười hai dòng đối ứng: liệt kê tám dòng lớn nhất, còn bốn; khách không còn hồ sơ thì hiện mã", ([trieu(x["amount"]) for x in r["counter"]], r["counter_more"], r["counter"][0]["customer"]) == ([12, 11, 10, 9, 8, 7, 6, 5], 4, "KH-12"), r)


# ═══════════════════════════════════════════════════════════════════════════
# G. Tiền của nhân viên
# ═══════════════════════════════════════════════════════════════════════════
def rieng_tu(c):
	print("G. Tiền của nhân viên không hiện riêng ở đâu")
	c("sổ 334: chỉ có tổng của ngày, không số phiếu, không đếm số phiếu", so_tk("334", "2026-10")["rows"] == [{"date": "2026-10-10", "inc": 0, "dec": 30 * M, "balance": 60 * M, "staff": True}], so_tk("334", "2026-10")["rows"])
	d = so_tk("334", "nam-2026")
	c("… số dư lương ban đầu là đầu kỳ, không phải một dòng của nhân viên", (trieu(d["opening"]), dong_so(d)) == (30, [("10/10", "nhân viên", 0, 30, 60), ("30/9", "nhân viên", 20, 0, 90), ("31/8", "nhân viên", 20, 0, 70),
		("31/7", "nhân viên", 20, 0, 50)]), (d["opening"], dong_so(d)))
	d = so_tk("6421", "2026-q3")
	c("sổ chi phí nhân viên: mỗi ngày một dòng, ba tờ kết chuyển nói riêng", dong_so(d) == [("30/9", "nhân viên", 20, 0, 60), ("31/8", "nhân viên", 20, 0, 40), ("31/7", "nhân viên", 20, 0, 20)]
		and d["closed"] == {"count": 3, "amount": 60 * M}, (dong_so(d), d["closed"]))
	with tam(sach=True):
		bt("JV-MAT", "2026-10-05", ("6427", 7, 0), ("6411", 2, 0), ("141", 0, 9, *nv(2)))      # nhân viên hoàn chi: chi phí ghi trên tài khoản thường cũng gộp
		bt("JV-MAT-2", "2026-10-05", ("6427", 1.5, 0), ("331", 0, 1.5, *nv(3)))
		bt("JV-THUONG", "2026-10-05", ("6427", 3, 0), ("331", 0, 3, *nc(1)))
		bt("JV-LAI", "2026-10-06", ("4212", 5, 0), ("141", 0, 5, *nv(2)))
		co = {k: dong_so(so_tk(k, "2026-10")) for k in ("6427", "6411", "331", "141", "4212")}
		dung = {"6427": [("5/10", "JV-THUONG", 3, 0, 11.5), ("5/10", "nhân viên", 8.5, 0, 8.5)], "6411": [("5/10", "nhân viên", 2, 0, 2)], "331": [("5/10", "JV-THUONG", 3, 0, 4.5), ("5/10", "nhân viên", 1.5, 0, 1.5)],
			"141": [("6/10", "nhân viên", 0, 5, -14), ("5/10", "nhân viên", 0, 9, -9)], "4212": [("6/10", "nhân viên", 0, 5, -5)]}
		c("chứng từ có một dòng của nhân viên thì ở sổ của tài khoản nào cũng chỉ là phần cộng trong ngày", co == dung, lech(co, dung))
	with tam(sach=True):
		fx.tam_ung_rieng()
		bt("JV-1", "2026-10-05", (RIENG[0], 9, 0), (RIENG[1], 4, 0), ("1111", 0, 13))
		bt("JV-2", "2026-10-06", (RIENG[1], 0, 4), ("6427", 6, 0), (RIENG[0], 0, 2))
		bt("JV-3", "2026-10-07", (RIENG[0], 0, 1), (RIENG[1], 1, 0))
		d, khac, quy = so_tk("141", "2026-10"), so_tk("6427", "2026-10"), so_tk("1111", "2026-10")
		c("sổ 141 cộng các tài khoản mở riêng cho từng người; đối ứng chỉ là 141; người này trả hộ người kia thì không có đối ứng", (dong_so(d), [x["counter"] for x in d["rows"]], d["split"], khac["rows"][0]["counter"])
			== ([("7/10", "JV-3", 1, 1, 7), ("6/10", "JV-2", 0, 6, 7), ("5/10", "JV-1", 13, 0, 13)], [[], [{"no": "6427", "name": "Chi phí dịch vụ mua ngoài", "amount": 6 * M}], [{"no": "1111", "name": "Tiền mặt văn phòng", "amount": 13 * M, "cash": True}]],
				{"receivable": 7 * M, "receivable_count": None, "payable": 0, "payable_count": None, "party": ""}, [{"no": "141", "name": "Tạm ứng", "amount": 6 * M}]), (dong_so(d), d["split"], khac["rows"]))
		c("… sổ quỹ tiền mặt cũng một dòng đối ứng 141, cộng cả hai người", ([x["counter"] for x in quy["rows"]], [(x["key"], x["amount"]) for x in quy["out_groups"]])
			== ([[{"no": "141", "name": "Tạm ứng", "amount": 13 * M}]], [("advance", 13 * M)]), quy)
		bt("JV-4", "2026-10-08", (RIENG[1], 0, 3), ("6427", 3, 0))
		d = bao_cao("2026-10")
		c("… danh sách tài khoản và bảng cân đối cũng chỉ có 141, người còn giữ tiền và người chi quá vẫn ở hai bên", (tung_tk(d)["141"], can_doi(d)[1]["other_receivable"], can_doi(d)[1]["other_payable"],
			[a["no"] for a in d["accounts"]]) == (("assets", 0, 14, 10, 4), (6, None, {"141": (6, None)}), (2, None, {"141": (2, None)}), ["1111", "141", "6427"]), (tung_tk(d), can_doi(d)[1]))
		c("… không mở được sổ của riêng một người", loi_cua(tc.get_account, sc._key(RIENG[0])) == ("ValidationError", "Không tìm thấy tài khoản này."))


# ═══════════════════════════════════════════════════════════════════════════
# H. Quyền, nhớ tạm
# ═══════════════════════════════════════════════════════════════════════════
def quyen(c):
	print("H. Quyền, nhớ tạm, Làm mới")
	single("BC Settings", cache_ttl=300)
	frappe.cache().store.clear()
	ham = {"báo cáo": lambda: tc.get_statements("2026-10"), "sổ": lambda: tc.get_account("131", "2026-10")}
	try:
		for f in ham.values():
			f()
		frappe.session.user = LA_MAT
		chan = {loi_cua(f) for f in ham.values()} | {loi_cua(tc.get_account, "không có"), loi_cua(tc.get_statements, "rác")}
		c("người không có vai BC bị chặn trước khi tra tài khoản, xét kỳ, kể cả khi số đã nằm trong bộ nhớ tạm", chan == {CHAN}, chan)
		single("BC Settings", hidden_sections="bao-cao-tai-chinh")
		frappe.session.user = XEM
		an = {loi_cua(f) for f in ham.values()}
		frappe.session.user = "Administrator"
		c("ẩn mảng Báo cáo tài chính: người xem bị chặn cả hai method, quản trị vẫn xem", an == {AN} and not any(loi_cua(f) for f in ham.values()), an)
		single("BC Settings", hidden_sections="dong-tien")
		frappe.session.user = XEM
		co = [loi_cua(tc.get_statements), loi_cua(tc.get_account, "131"), loi_cua(tc.get_account, "1121")]
		frappe.session.user = "Administrator"
		c("ẩn riêng mảng Dòng tiền: Báo cáo tài chính vẫn mở được, trừ sổ của tài khoản tiền; quản trị thì mở được cả", (co, loi_cua(tc.get_account, "1121")) == ([None, None, AN], None), co)
	finally:
		frappe.session.user = XEM
		single("BC Settings", hidden_sections="")
		frappe.cache().store.clear()
	with tam():
		mot, hai, khac = bao_cao("2026-10"), bao_cao("2026-10"), bao_cao("2026-09", "year")
		c("lần đầu đọc sổ cái, lần sau và kỳ khác lấy lại khối đã đọc", [x["meta"]["cached"] for x in (mot, hai, khac)] == [False, True, True] and {**mot, "meta": 0} == {**hai, "meta": 0})
		bt("JV-THEM", "2026-10-26", ("1111", 1, 0), ("711", 0, 1))
		tien = lambda d: can_doi(d)[0]["assets"][0]  # noqa: E731
		cu = tien(bao_cao("2026-10")), trieu(so_tk("711", "2026-10")["closing"])
		moi = tien(bao_cao("2026-10", refresh="1")), tien(bao_cao("2026-10"))
		c("sổ cái thêm 1: báo cáo còn số cũ cho tới khi bấm Làm mới, sổ chi tiết thấy ngay", (cu, moi) == ((1145.7, 3), (1146.7, 1146.7)), (cu, moi))
		bt("JV-THEM-2", "2026-10-26", ("1111", 1, 0), ("711", 0, 1))
		so_tk("711", "2026-10")
		giua = tien(bao_cao("2026-10"))
		so_tk("711", "2026-10", refresh=1)
		c("bấm Làm mới ở sổ chi tiết rồi quay ra: báo cáo cũng là số mới, hai nơi không ra hai số", (giua, tien(bao_cao("2026-10"))) == (1146.7, 1147.7), giua)
		utils.FAKE_TODAY = D(2026, 10, 30)
		try:
			c("sang ngày khác thì đọc lại sổ: hoá đơn ghi ngày 30/10 đã tới", ket_qua(bao_cao("2026-10"))["revenue"][0] == 1149, ket_qua(bao_cao("2026-10"))["revenue"])
		finally:
			utils.FAKE_TODAY = HOM_NAY
	ai = [(os.path.basename(f), d.strip()) for f in glob.glob(os.path.join(paths.BC_ROOT, "bc", "ai", "**", "*.py"), recursive=True) for d in open(f, encoding="utf-8")
		if re.search(r"dong[-_]tien|bao[-_]cao[-_]tai[-_]chinh|_so_cai|\b(dt|tc)\.get_|api import .*\b(dt|tc|_tien)\b", d)]
	c("Trợ lý AI không đọc hai mảng: dưới bc/ai chỉ có tên mảng ở registry.SECTION_LABELS", [f for f, _d in ai] == ["registry.py"] and '"dong-tien": "Dòng tiền", "bao-cao-tai-chinh": "Báo cáo tài chính"' in ai[0][1], ai)
	single("BC Settings", cache_ttl=0)
	with tam(sach=True):
		d = bao_cao()
		c("sổ cái trống: không lỗi, không có dòng nào", (d["meta"]["first_day"], [s["lines"] for s in d["balance"]["sides"]], d["accounts"], ket_qua(d)["net"], d["income"]["missing"], d["balance"]["compare"]["has_data"])
			== (None, [[], [], []], [], (0, None), None, False), d["balance"])


# ═══════════════════════════════════════════════════════════════════════════
# I. Sổ cái ngẫu nhiên
# ═══════════════════════════════════════════════════════════════════════════
KY_LA = ("2026-10", "2026-09", "2026-02", "2025-12", "2025-03", "2026-q3", "2026-q4", "nam-2025", "nam-2026", "nam-2024")


def so_bao_cao(s, khoa, ky, so, sai):
	"""Một kỳ của get_statements so với bản tính chậm s."""
	d = bao_cao(ky, so)
	tu, den, a, b = (D.fromisoformat(x) for x in (d["period"]["from"], d["period"]["to"], d["compare"]["from"], d["compare"]["to"]))
	for cot, dong in (("amount", s.den(den)), ("prev", s.dau_ky(tu, den) if so == "prev" else s.den(b))):
		co = {(x["key"], khoa.get(y["key"], "")): y[cot] for ben in d["balance"]["sides"] for x in ben["lines"] for y in x["accounts"] if y[cot]}
		sai(co == s.can_doi(dong), "bảng cân đối", ky, so, cot, lech(co, s.can_doi(dong)))
		sai(all(ben[cot] is None or round(ben[cot] - sum(x[cot] for x in ben["lines"]), 2) == 0 for ben in d["balance"]["sides"]), "cộng từng bên", ky, so, cot)
	sai(d["balance"]["diff"] == 0, "hai bên lệch", ky, d["balance"]["diff"])
	for cot, x, y in (("amount", tu, den), ("prev", a, b)):
		if cot == "amount" or d["compare"]["has_data"]:
			co = {khoa[z["key"]]: z[cot] * (-1 if x_["op"] == "-" else 1) for x_ in d["income"]["lines"] for z in x_.get("accounts", []) if z[cot]}
			sai(co == s.lai_lo(x, y), "lãi lỗ", ky, so, cot, lech(co, s.lai_lo(x, y)))
	kq = {x["key"]: x["amount"] for x in d["income"]["lines"]}
	sai(kq["before_tax"] == sum(v for tk, v in s.lai_lo(tu, den).items() if TK[tk][5] != "income_tax") and kq["net"] == sum(s.lai_lo(tu, den).values()), "lãi trước thuế, sau thuế", ky, kq)
	sai(not d["income"]["why"] or abs(sum(w["effect"] for w in d["income"]["why"]) - (kq["before_tax"] - next(x["prev"] for x in d["income"]["lines"] if x["key"] == "before_tax"))) < 1, "vì sao không cộng đủ", ky, so)
	co = {}
	for x in d["accounts"]:
		tk = khoa[x["key"]]
		no = tang_ben_no(tk)
		co[tk] = [(x["opening"] or 0) * (1 if no else -1), *((x["inc"], x["dec"]) if no else (x["dec"], x["inc"]))]
	sai(co == s.tai_khoan(tu, den), "từng tài khoản", ky, lech(co, s.tai_khoan(tu, den)))
	nam = D(tu.year, 5, 1) if den >= D(tu.year, 5, 1) and den < D(tu.year + 1, 5, 1) else None
	if nam and d["period"]["kind"] != "year":
		nam = nam if den >= nam else D(nam.year - 1, 5, 1)
		sai(d["balance"]["year"]["profit"] == sum(s.lai_lo(nam, den).values()), "lãi từ đầu năm", ky, d["balance"]["year"])
	return d


def tang_ben_no(tk):
	return TK[tk][5] in (TAI_SAN | LAI_LO) - CO_THU if TK[tk][5] == TK[tk][6] else TK[tk][3] != "Liability"


def so_so_tk(s, ma, tk, ky, sai):
	"""Sổ của một tài khoản so với bản tính chậm: từng dòng, thứ tự, số dư chạy."""
	d = so_tk(ma[tk], ky)
	tu, den = D.fromisoformat(d["period"]["from"]), D.fromisoformat(d["period"]["to"])
	dung, no, cash = s.so_chi_tiet(tk, tu, den), tang_ben_no(tk), d["account"]["kind"] == "cash"
	co = [(r["date"], None if r.get("staff") else r["voucher"], *((r["inc"], r["dec"]) if no else (r["dec"], r["inc"]))) for r in reversed(d["rows"])]
	sai(co == [(str(n), v, float(x), float(y)) for n, v, x, y in dung], "sổ", ky, tk, lech(co, [(str(n), v, float(x), float(y)) for n, v, x, y in dung]))
	du = d["opening"] or 0
	for r in reversed(d["rows"]):
		du = round(du + r["inc"] - r["dec"], 2)
		if du != r["balance"]:
			sai(False, "số dư chạy", ky, tk, r)
			break
	dau, ps_no, ps_co = s.tai_khoan(tu, den).get(tk, [0, 0, 0])
	sai(d["closing"] == (dau + ps_no - ps_co) * (1 if no else -1) and round(du - d["closing"], 2) == 0, "số cuối", ky, tk, d["closing"])
	if d.get("split") and not cash:
		x = {ben: sum(v for (dong, t), v in s.can_doi(s.den(den)).items() if t == tk and (dong in TAI_SAN) == (ben == "receivable")) for ben in ("receivable", "payable")}
		sai({k: d["split"][k] for k in x} == x, "tách hai bên", ky, tk, d["split"], x)


def ngau_nhien(c):
	print("I. Sổ cái ngẫu nhiên so với bản tính từng dòng")
	kieu = ("qua 911", "một tờ thẳng sang 4212", "Period Closing Voucher", "một tờ có 911 cả hai bên")
	for hat in range(4):
		the_gioi_la(hat)
		s, loi, dem = SoCham(), [], [0]

		def sai(dung, *x):
			dem[0] += 1
			if not dung:
				loi.append(x)
		accs = sc.accounts(C)
		khoa, ma = {a.ma: KHOA[a.name] for a in accs.values()}, {k: accs[TEN[k]].ma for k in fx.LA}
		single("BC Settings", cache_ttl=300)   # khối cả sổ chỉ đọc một lần, như lúc người dùng xem
		for ky in KY_LA:
			for so in ("prev", "year"):
				so_bao_cao(s, khoa, ky, so, sai)
		for ky in ("2026-10", "2026-q3", "nam-2025"):
			for tk in fx.LA:
				so_so_tk(s, ma, tk, ky, sai)
		c(f"hạt {hat}, khoá sổ {kieu[hat]}: {len(s.dong)} dòng sổ cái, {len(s.ket)} tờ kết chuyển, {dem[0]} phép so", not loi and len(s.ket) > 5, loi[:3])


# ═══════════════════════════════════════════════════════════════════════════
# K. Hợp đồng
# ═══════════════════════════════════════════════════════════════════════════
HOP_DONG = {
	"tc.get_statements": {"meta": {"cached": H_CO, "generated_at": H_CHU, "today": H_NGAY, "first_day": H_NGAY0, "later": H_DEM}, "period": H_KY, "compare": H_SO_KY,
		"balance": {"compare": {"date": H_NGAY, "has_data": H_CO}, "diff": H_SO, "year": {"from": H_NGAY, "profit": H_SO}, "sides": ds({"key": H_CHU, "amount": H_SO, "prev": H_SO0, "lines": ds({"key": H_CHU,
			"label": H_CHU, "hint": H_CHU, "amount": H_SO, "prev": H_SO0, "accounts": ds({"key": H_CHU0, "no": H_CHU, "name": H_CHU, "amount": H_SO, "prev": H_SO0, "?cash": H_CO})})})},
		"income": {"lines": ds({"key": H_CHU, "label": H_CHU, "op": H_CHU, "amount": H_SO, "prev": H_SO0, "?accounts": ds({**H_TK, "amount": H_SO, "prev": H_SO0})}),
			"full": mot_trong({"from": H_NGAY, "to": H_NGAY, "before_tax": H_SO}, None), "why": mot_trong(ds({"key": H_CHU, "effect": H_SO, "from": H_SO, "to": H_SO}), None),
			"missing": mot_trong({"month": H_CHU, "amount": H_SO, "accounts": ds({**H_TK, "amount": H_SO})}, None), "months": ds({"key": H_CHU, "revenue": H_SO, "before_tax": H_SO, "has_data": H_CO}), "closed": H_DEM},
		"accounts": ds({**H_TK, "group": H_CHU, "opening": H_SO0, "inc": H_SO, "dec": H_SO, "closing": H_SO, "?hint": H_CHU, "?cash": H_CO})},
	"tc.get_account": mot_trong(H_SO_TIEN, {"meta": {"today": H_NGAY, "first_day": H_NGAY0}, "period": H_KY, "account": {**H_TK, "kind": H_CHU, "side": H_CHU}, "sort": H_CHU, "opening": H_SO0, "inc": H_SO, "dec": H_SO,
		"closing": H_SO, "split": mot_trong({"receivable": H_SO, "receivable_count": H_DEM0, "payable": H_SO, "payable_count": H_DEM0, "party": H_CHU}, None), "closed": mot_trong({"count": H_DEM, "amount": H_SO}, None),
		"rows": H_DONG, "cut": H_CO}),
}


def hop_dong(c):
	print("K. Hợp đồng của mọi bản trả về")
	xau, dem = [ten for ten, d in DA_GOI if ten in HOP_DONG and not khop(HOP_DONG[ten], d)], {ten: sum(1 for t, _d in DA_GOI if t == ten) for ten in HOP_DONG}
	c(f"{dem}: đủ và chỉ những khoá đã hẹn, đúng kiểu, tròn tới xu, không -0.0", not xau and all(dem.values()), xau[:5])
	lo = soat_chu(("JV-LUONG", "JV-TRA-LUONG", "JV-TAM-UNG", "JV-MAT", "NV-"))
	c("không có diễn giải, người lập, tên tài khoản trên ERPNext, số tài khoản ngân hàng, họ tên và mã nhân viên, phiếu lương; tên khách, nhà cung cấp chỉ ở khoá customer, supplier", not lo, lo)
	sai = [x for ten, d in DA_GOI if ten == "tc.get_statements" for x in (*d["accounts"], *(y for s in d["balance"]["sides"] for z in s["lines"] for y in z["accounts"]))
		if x["name"] in ("Tiền mặt văn phòng", "Ngân hàng Thử C •••2211", "Tiền đang chuyển", "Phải thu của khách hàng") and x.get("cash", False) != (x["name"][:2] in ("Ti", "Ng") and x["no"] != "113")]
	c("tài khoản nào là của mảng Dòng tiền thì có cash: true, 113 và tài khoản khác thì không", not sai, sai[:3])


if __name__ == "__main__":
	c = Check()
	frappe.session.user = XEM
	reset(only={*BANG, "BC Settings", "Ketoan Portal Settings", "Global Defaults"})
	with mot_lan():
		the_gioi()
	tai_khoan(c)
	ky_bao_cao(c)
	ket_chuyen(c)
	bang_can_doi(c)
	kinh_doanh(c)
	chi_tiet(c)
	rieng_tu(c)
	quyen(c)
	ngau_nhien(c)
	hop_dong(c)
	c.done()

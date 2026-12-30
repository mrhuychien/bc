"""Báo cáo tài chính ở máy chủ: hai method của bc.api.tc và phần đọc sổ cái dùng chung (bc.api._so_cai), trên MariaDB.

Số kỳ vọng TÍNH TAY, ghi thẳng ở đây, đơn vị triệu đồng; sổ cái ngẫu nhiên thì so với SoCham, bản tính lại từng dòng viết riêng trong so_cai_fixture.py. Hôm nay
27/10/2026, năm tài chính từ 01/05. Mọi tên đều bịa.

A số hiệu tài khoản, tài khoản nào vào dòng nào; B kỳ báo cáo, kỳ để so; C bút toán kết chuyển; D bảng cân đối; E kết quả kinh doanh; F từng tài khoản và sổ chi tiết;
G tiền của nhân viên không hiện riêng ở đâu; H quyền, nhớ tạm, Làm mới; I sổ cái ngẫu nhiên; K hợp đồng của mọi bản trả về đã gọi trong cả bộ.
"""
import collections
import datetime
import glob
import hashlib
import os
import random
import re
import unicodedata

import paths
import so_cai_fixture as fx  # trước code của app
from so_cai_fixture import (AN, BANG, C, C2, CHAN, CO_THU, DA_GOI, H_CHU, H_CHU0, H_CO, H_DEM, H_DEM0, H_DONG, H_KY, H_NGAY, H_NGAY0, H_SO, H_SO0, H_SO_KY, H_SO_TIEN, H_TK, HOM_NAY, KHOA, LUONG, RIENG,
	LA_MAT, LAI_LO, M, TAI_SAN, TEN, TK, XEM, SoCham, bt, danh_muc, dao, dong_so, ds, ghi, goi, huy_to, kh, khop, lech, loi_cua, mot_lan, mot_trong, nc, nv, soat_chu, tam, the_gioi_la, trieu)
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
	c("bảng tài khoản thử: 47 tài khoản đều vào đúng dòng khi dư nợ, đúng dòng khi dư có, đúng khoản của dòng tiền", co == dung and len(co) == 47, (len(co), lech(co, dung)))
	co = {k: (accs[TEN[k]].ten, accs[TEN[k]].ma) for k in ("1111", "1121", "1122", "NHC", "SRB")}
	bam = {k: accs[TEN[k]].ma for k in ("NHC", "SRB")}
	c("tên bỏ số hiệu, số tài khoản ngân hàng chỉ còn bốn số cuối, khoá là số hiệu; không có số hiệu thì là mã băm",
		co == {"1111": ("Tiền mặt văn phòng", "1111"), "1121": ("Ngân hàng Thử A •••4556", "1121"), "1122": ("Ngân hàng Thử B •••5443", "1122"),
			"NHC": ("Ngân hàng Thử C •••2211", bam["NHC"]), "SRB": ("Hàng về chưa có hoá đơn", bam["SRB"])} and all(re.fullmatch("[0-9a-f]{10}", x) for x in bam.values()) and bam["NHC"] != bam["SRB"], co)
	c("… lần đọc nào cũng ra mã băm ấy, và không phải mã băm của tên: biết ngân hàng với bốn số cuối thì thử hết các số tài khoản là ra", {k: sc.accounts(C)[TEN[k]].ma for k in bam} == bam
		and not {hashlib.md5(x.encode()).hexdigest()[:10] for k in bam for x in (TEN[k], TEN[k][:-6])} & set(bam.values()), bam)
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
			("911 - Tạm", None, None, "Equity", "Temporary"), ("341 - Vay", None, None, "Liability", None), ("Thấu chi ngân hàng A", None, "341 - Vay", "Liability", "Bank"))
		co = {k: (a.so, a.ten, a.dong[0]) for k, a in x.items() if not a.is_group}
		dung = {"511 - Doanh thu": ("511", "Doanh thu", "revenue"), "Kho Hà Nội": ("", "Kho Hà Nội", "stock"), "Tài khoản chính": ("", "Tài khoản chính •••1234", "cash"),
			"Tài khoản phụ": ("", "Tài khoản phụ •••2211", "cash"), "1388 - Phải thu A": ("1388", "Phải thu A", "other_receivable"), "1388 - Phải thu B": ("1388", "Phải thu B", "other_receivable"),
			"1121 - Chi nhánh": ("112101", "1121 - Chi nhánh", "cash"), "632 - Hàng về": ("632", "Hàng về", "unbilled"), "911 - Tạm": ("911", "Tạm", "temporary"),
			"Thấu chi ngân hàng A": ("", "Thấu chi ngân hàng A", "cash")}
		c("tài khoản con không số theo số của cha; số tài khoản ngân hàng ở ô Account Number (71101234 không phải thu nhập khác) thì che; hai ô ghi hai số; loại tài khoản xét trước số; đặt loại Bank thì là tiền dù nằm dưới 341", co == dung, lech(co, dung))
		co = [x[f"1388 - Phải thu {k}"].ma for k in "AB"]
		c("hai tài khoản trùng số thì khoá là hai mã băm khác nhau", len(set(co)) == 2 and all(len(k) == 10 for k in co), co)
		la_luong = ("334 - Phải trả người lao động", "6421 - Chi phí nhân viên", "Chi phí tiền công", "Chi phí nhân công trực tiếp", "Thưởng, LƯƠNG tháng 13", "Chi phi luong", "Tien thuong Tet", "Phụ cấp xăng xe",
			"Thù lao HĐQT", "Trợ cấp thôi việc", "Tiền ăn ca", "Tiền ăn giữa ca", "Salaries and Wages", "Khen thưởng, phúc lợi", "6278 - Chi phí  nhân  viên phân xưởng", "Chi phí công nhân", "Lương khoán", "Luong khoan",
			"Chi phí NV quản lý", "Chi phi nv ban hang", "Ăn trưa CBCNV", "Phải trả CNV", "Chi phí nhân sự", "CP NVQL", "Chi phí NVBH", "CP NCTT", "Chi phí NC trực tiếp", "Phải trả NLĐ", "Chi phí lao động",
			"Thưởng tháng 13", "Thưởng cuối năm", "Thưởng năng suất", "Thưởng KPI", "Tiền làm thêm giờ", "Tang ca", "Bonus", "Directors Remuneration", "Direct Labour", "Lương nhân viên giao hàng siêu thị",
			"Phụ cấp vận chuyển", "Thưởng Tết đại lý, nhân viên", "Lương thực lĩnh", "Chi phí lương thực nhận tháng", "Lương thực tế khối văn phòng", "Luong thuc tra", "Chi phí khối nhân viên", "Thưởng khối công nhân",
			"Tiền ăn khối CNV", "Chi phí khối cán bộ quản lý", "Chi cho số nhân viên thời vụ", "Tien an khoi CNV", "Lao động thời vụ", "Thuê lao động phổ thông")
		khong = ("6427 - Chi phí dịch vụ", "Phương tiện vận tải", "Kiểm tra chất lượng", "Kiem tra chat luong", "Phí đo số lượng", "Vượt sản lượng", "Năng lượng, điện", "Định lượng bao bì", "Dung lượng mạng",
			"Thưởng doanh số cho đại lý", "Lương thực, thực phẩm", "Lương thực thực phẩm", "Chi phí lương thực", "Lương thực (gạo)", "Lương khô phát khách", "Luong thuc", "Luong thuc va thuc pham", "Packages", "Cước theo khối lượng", "Trọng lượng", "Biếu tặng khách",
			"Chi phí NVL phụ", "Tiền thưởng doanh số đại lý", "Khen thưởng khách hàng", "Thù lao đại lý", "Tien thuong NPP", "Tiền công gia công", "Tiền công vận chuyển", "Bảo hộ lao động", "Công cụ lao động", "An toàn lao động",
			"Chất lượng phục vụ khách hàng", "Thưởng quý cho siêu thị", "Cuoc theo khoi luong", "Phi do so luong", "Vuot san luong", "Nang luong, dien", "Dinh luong bao bi", "Dung luong mang", "Trong luong")
		co = {k: sc.staff(sc.Accounts()[k], "") for k in la_luong + khong}
		c("tài khoản lương, thưởng, tiền cho nhân viên nhận ra theo tên, có dấu hay không, tiếng Việt hay tiếng Anh; chất lượng, sản lượng, lương thực, thưởng doanh số của khách thì không",
			co == {**dict.fromkeys(la_luong, True), **dict.fromkeys(khong, False)}, [k for k, v in co.items() if v != (k in la_luong)])
		x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("6424 - Lư\u00adơng khoán\u200b", None, None, "Expense", ""))
		co = [(a.so, a.ten, sc.staff(a, "")) for a in x.values()]
		c("tên dán từ Word có gạch nối mềm, ký tự vô hình: vẫn nhận ra, và không hiện ra", co == [("511", "Doanh thu", False), ("6424", "Lương khoán", True)], co)
		x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("3531 - Quỹ khen thưởng, phúc lợi", None, None, "Liability", ""), ("1121 - Tài khoản trả lương", None, None, "Asset", "Bank"))
		co = [sc.staff(a, "") for a in x.values()]
		c("quỹ khen thưởng 353 cũng là tiền của nhân viên; tài khoản ngân hàng dùng để trả lương thì không", co == [False, True, False], co)
		x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("1361 - Vốn cấp cho chi nhánh", None, None, "Asset", ""), ("1386 - Cầm cố, ký quỹ", None, None, "Asset", ""), ("3386 - Bảo hiểm thất nghiệp", None, None, "Liability", ""),
			("413 - Chênh lệch tỷ giá", None, None, "Equity", ""))
		co = [a.dong[2] for a in x.values()]
		c("tiền cọc 1386, chênh lệch tỷ giá 413 là khoản riêng của dòng tiền; 3386 của Thông tư 200 là bảo hiểm thất nghiệp", co == ["customer", "other", "deposit", "insurance", "fx"], co)
		x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("6421 - Chi phí bán hàng", None, None, "Expense", ""), ("3386 - Nhận ký quỹ, ký cược", None, None, "Liability", ""))
		c("… của Thông tư 133 thì 3386 là nhận ký quỹ", x["3386 - Nhận ký quỹ, ký cược"].dong == ("other_receivable", "other_payable", "deposit"), x["3386 - Nhận ký quỹ, ký cược"].dong)
		so_ngan_hang(c)
		mo_rieng(c)


def so_ngan_hang(c):
	"""Số tài khoản ở ngân hàng gõ vào chỗ của số hiệu, có khi bắt đầu y như một số hiệu."""
	x = bang_tk(("511 - Doanh thu", None, None, "Income", ""), ("Tiền gửi", "112", None, "Asset", None), ("Ngân hàng A", "11223344", "Tiền gửi", "Asset", "Bank"), ("Ngân hàng B", "686868", "Tiền gửi", "Asset", "Bank"),
		("Ngân hàng C", "1129988", "Tiền gửi", "Asset", ""), ("Ngân hàng D 131313", None, "Tiền gửi", "Asset", ""), ("112233 - Ngân hàng E", None, "Tiền gửi", "Asset", "Bank"), ("1121.05 - Ngân hàng F", None, "Tiền gửi", "Asset", "Bank"),
		("Tiền gửi tiết kiệm", "12811", None, "Asset", "Bank"), ("6427 - Phí", None, None, "Expense", ""))
	co = {k: (a.so, a.ten, a.dong[0]) for k, a in x.items() if not a.is_group}
	dung = {"511 - Doanh thu": ("511", "Doanh thu", "revenue"), "Ngân hàng A": ("", "Ngân hàng A •••3344", "cash"), "Ngân hàng B": ("", "Ngân hàng B •••6868", "cash"), "Ngân hàng C": ("", "Ngân hàng C •••9988", "cash"),
		"Ngân hàng D 131313": ("", "Ngân hàng D •••1313", "cash"), "112233 - Ngân hàng E": ("112233", "Ngân hàng E", "cash"), "1121.05 - Ngân hàng F": ("1121.05", "Ngân hàng F", "cash"),
		"Tiền gửi tiết kiệm": ("12811", "Tiền gửi tiết kiệm", "invest"), "6427 - Phí": ("6427", "Phí", "admin")}
	c("số tài khoản ngân hàng gõ vào ô Account Number không thành số hiệu, kể cả 11223344, 686868, kể cả khi chưa đặt loại Bank: chỉ còn bốn số cuối trong tên", co == dung, lech(co, dung))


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
	x = bang_tk(thu, ("1 - Tài sản", None, None, "Asset", None), (tu, None, "1 - Tài sản", "Asset", ""), ("Tài sản thiếu chờ xử lý", None, "1 - Tài sản", "Asset", ""), ("Vật tư cho mượn", None, "1 - Tài sản", "Asset", ""),
		("3 - Nợ phải trả", None, None, "Liability", None), (luong, None, "3 - Nợ phải trả", "Liability", ""), ("Tiền giữ hộ", None, "3 - Nợ phải trả", "Liability", ""))
	co = {k: v[:2] for k, v in doc(x).items()}
	c("tài khoản không có số đứng cạnh 141, 334 trong cây: vẫn là tài khoản riêng, đúng tên", co == {"511 - Doanh thu": ("511", "Doanh thu"), tu: mot[:2], luong: ("334", "Phải trả người lao động"),
		**{k: ("", k) for k in ("Tài sản thiếu chờ xử lý", "Vật tư cho mượn", "Tiền giữ hộ")}}, co)
	x = bang_tk(("Sales", "4110", None, "Income", "Income Account"), ("Current Assets", "1100-1600", None, "Asset", None), ("Employee Advances", "1610", "Current Assets", "Asset", "Payable"),
		("Prepaid Expenses", "1660", "Current Assets", "Asset", ""), ("Securities and Deposits", "1650", "Current Assets", "Asset", ""))
	co = [v[:2] for v in doc(x).values()]
	c("… bảng mẫu tiếng Anh của ERPNext cũng vậy", co == [("4110", "Sales"), ("1610", "Employee Advances"), ("1660", "Prepaid Expenses"), ("1650", "Securities and Deposits")], co)
	x = bang_tk(("Sales", None, None, "Income", "Income Account"), ("Employee Advances", None, None, "Asset", "Payable"), ("Advances to Suppliers", None, None, "Asset", "Payable"), ("Trả trước nhà cung cấp", None, None, "Asset", "Payable"),
		("Tạm ứng", None, None, "Asset", ""), ("Tạm ứng cho người bán", None, None, "Asset", ""), ("Tiền tạm giữ", None, None, "Asset", ""), ("Tạm ứng thuế TNDN", None, None, "Asset", ""), ("Tạm ứng cổ tức", None, None, "Asset", ""),
		("Tạm ứng quỹ cửa hàng", None, None, "Asset", "Cash"), ("Tạm ứng - Ngân hàng A", None, None, "Asset", "Bank"))
	co = {k: (a.dong[0], sc.staff(a, "")) for k, a in x.items()}
	c("bảng tài khoản không có số: tạm ứng là tiền của nhân viên; trả trước cho nhà cung cấp thì không, và đứng ở dòng Trả trước cho nhà cung cấp; thuế, cổ tức, quỹ tiền mặt, tài khoản ngân hàng cũng không", co == {
		"Sales": ("revenue", False), "Employee Advances": ("other_receivable", True), "Advances to Suppliers": ("supplier_advance", False), "Trả trước nhà cung cấp": ("supplier_advance", False),
		"Tạm ứng": ("other_receivable", True), "Tạm ứng cho người bán": ("supplier_advance", False), "Tiền tạm giữ": ("other_asset", False), "Tạm ứng thuế TNDN": ("other_asset", False),
		"Tạm ứng cổ tức": ("other_asset", False), "Tạm ứng quỹ cửa hàng": ("cash", False), "Tạm ứng - Ngân hàng A": ("cash", False)}, co)
	luong_rieng(c, thu, doc)
	for i, ten in enumerate(("Bán Hàng", "Lan", "nguyễn văn bị", "Vũ  Thị-Bịa", "Văn Bịa", "Đỗ Đình Bịa", "Ngô Văn Bịa (LX)", "Hồ Thị Bịa - Kho")):
		insert("Employee", name=f"HR-EMP-9000{i}", employee_name=ten)
	# ERPNext tự ghép employee_name = Tên + Tên đệm + Họ mỗi lần lưu: điền đúng từng ô, ghi cả họ tên vào ô Tên, hay để cả họ lẫn đệm vào ô Họ
	for i, (ten, dem, ho) in enumerate((("Bịa", "Đình", "Phan"), ("Tạ Đình Bịa", None, "Tạ"), ("Bịa", None, "Kiều Đình"), ("Lương Đình", None, "Bịa"), ("Cao Đình Bịa, KT", None, None), ("Hà Đình Bịa/Kho", None, None), ("Lý Đình Bịa_TP", None, None),
			("Mã Đình Bịa; TP", None, None), ("Hưng Yên", None, "Bịa"))):
		insert("Employee", name=f"HR-EMP-9100{i}", employee_name=" ".join(x for x in (ten, dem, ho) if x), first_name=ten, middle_name=dem, last_name=ho)
	bang = {**{f"{3430 + i} - Vay {ten}": ("Vay nhân viên", True) for i, ten in enumerate(("Phan Đình Bịa", "tạ đình bịa", "Kiều Đình Bịa", "LƯƠNG ĐÌNH BỊA", "Cao Đình Bịa", "Hà Đình Bịa", "Lý Đình Bịa", "Mã Đình Bịa"))},
		"3439 - Vay chi nhánh Hưng Yên": ("Vay chi nhánh Hưng Yên", False), "1388 - NGUYEN VAN BIA": ("Nhân viên", True), "3388 - Phải trả Nguyễn  Văn  Bịa (tiền nhà)": ("Phải trả nhân viên (tiền nhà)", True), "3411 - Vay Lê Bịa, Trần Thị Bịa": ("Vay nhân viên, nhân viên", True),
		"3417 - Vay Trần Thị Bịa, Lê Bịa": ("Vay nhân viên, nhân viên", True),
		"3415 - Vay do dinh bia (dài hạn)": ("Vay nhân viên (dài hạn)", True),
		"1389 - Ngô Văn Bịa, Hồ Thị Bịa": ("Nhân viên, nhân viên", True), "3418 - Lê Bịa vay hộ Lê Bịa": ("Nhân viên vay hộ nhân viên", True),
		"3412 - Vay Vũ Thị Bịa": ("Vay nhân viên", True), "6411 - Chi phí bán hàng": ("Chi phí bán hàng", False), "1386 - Phải thu Lan": ("Phải thu Lan", False),
		"3413 - Vay Nguyễn Văn Bịt": ("Vay Nguyễn Văn Bịt", False), "3414 - Vay le bia": ("Vay le bia", False), "1111 - Quỹ Phạm Bịa Bịa giữ": ("Quỹ nhân viên giữ", False),
		**{unicodedata.normalize("NFD", k): v for k, v in {"3416 - Vay ngắn hạn Nguyễn Văn Bịa": ("Vay ngắn hạn nhân viên", True), "6412 - Tiền công bốc xếp": ("Tiền công bốc xếp", True)}.items()}}   # gõ dấu rời
	x = bang_tk(thu, *(y for i, ten in enumerate(bang) for goc in ({"1": "Asset", "3": "Liability", "6": "Expense"}[ten[0]],)
		for y in ((f"Nhóm {i}", None, None, goc, None), (ten, None, f"Nhóm {i}", goc, "Cash" if ten[:3] == "111" else ""))))
	co = {k: (x[k].ten, sc.staff(x[k], "")) for k in bang}
	c("họ tên nhân viên trong tên tài khoản được thay, dù các ô Họ, Tên của hồ sơ nhân viên điền kiểu nào, có dấu hay không, viết hoa hay không, đứng ở đâu, nhắc mấy lần; tên một chữ, tên trùng với tên việc, tên chỉ giống phần đầu thì để nguyên", co == bang, lech(co, bang))
	for i, (ten, ho) in enumerate((("Giang", "Hà"), ("Long", "Hoàng"))):
		insert("Employee", name=f"HR-EMP-9200{i}", employee_name=f"{ten} {ho}", first_name=ten, last_name=ho)
	ts, no_, dt_, gv, bh = "1 - Tài sản", "3 - Nợ phải trả", "5 - Doanh thu", "632 - Giá vốn Hà Giang", "641 - Chi phí bán hàng"
	x = bang_tk(*((ten, None, None, goc, None) for ten, goc in ((ts, "Asset"), (no_, "Liability"), (dt_, "Income"), (gv, "Expense"), (bh, "Expense"))), ("5111 - Doanh thu Hà Giang", None, dt_, "Income", ""), ("5112 - Doanh thu Nam Định", None, dt_, "Income", ""),
		("5113 - Bán cho nhân viên Hà Giang", None, dt_, "Income", ""), ("1311 - Siêu thị Hoàng Long", None, ts, "Asset", "Receivable"), ("1312 - Khách lẻ", None, ts, "Asset", "Receivable"), ("156 - Kho Hà Giang", None, ts, "Asset", ""),
		("1111 - Quỹ Hà Giang", None, ts, "Asset", "Cash"), ("1388 - Hoàng Long", None, ts, "Asset", ""), ("3311 - Bao bì Hoàng Long", None, no_, "Liability", "Payable"), ("3388 - Giữ hộ Hà Giang", None, no_, "Liability", ""),
		("6321 - Hàng bán", None, gv, "Expense", ""), ("63222 - Lương thợ", None, gv, "Expense", ""), ("6411 - Chi phí nhân viên bán hàng", None, bh, "Expense", ""), ("6417 - Điện, nước", None, bh, "Expense", ""))
	dung = {"5111 - Doanh thu Hà Giang": ("5111", "Doanh thu nhân viên", False), "5112 - Doanh thu Nam Định": ("5112", "Doanh thu Nam Định", False), "1311 - Siêu thị Hoàng Long": ("1311", "Siêu thị nhân viên", False), "1312 - Khách lẻ": ("1312", "Khách lẻ", False),
		"3311 - Bao bì Hoàng Long": ("3311", "Bao bì nhân viên", False), "156 - Kho Hà Giang": ("156", "Kho nhân viên", False), "1111 - Quỹ Hà Giang": ("1111", "Quỹ nhân viên", False), "5113 - Bán cho nhân viên Hà Giang": ("", "5 - Doanh thu, phần của nhân viên", True),
		"1388 - Hoàng Long": ("1388", "Nhân viên", True), "3388 - Giữ hộ Hà Giang": ("3388", "Giữ hộ nhân viên", True), "6321 - Hàng bán": ("6321", "Hàng bán", False), "63222 - Lương thợ": ("632", "Giá vốn nhân viên, phần chi cho nhân viên", True),
		"6411 - Chi phí nhân viên bán hàng": ("6411", "Chi phí nhân viên bán hàng", True), "6417 - Điện, nước": ("6417", "Điện, nước", False)}
	co = {k: (x[k].so, x[k].ten, sc.staff(x[k], "")) for k in dung}
	c("nhân viên trùng tên với một tỉnh, một siêu thị: doanh thu, phải thu, phải trả, kho, giá vốn mang tên ấy vẫn là tài khoản bán hàng, chỉ thay tên; phải thu khác, phải trả khác thì là tiền của người ấy", co == dung, lech(co, dung))
	x = sc.accounts(C)
	a = x["1388 - Trần Thị Bịa 0011223344556 - HGC"]
	c("tài khoản không còn trong danh mục: tên cũng che, và không có khoá để mở", (a.so, a.ten, a.ma) == ("1388", "Nhân viên •••4556", "") and loi_cua(sc.find, x, "") == ("ValidationError", "Không tìm thấy tài khoản này."), dict(a))


def luong_rieng(c, thu, doc):
	"""Lương của một người, một nhóm nhỏ nằm ở một tài khoản chi phí riêng."""
	ql, bh = "642 - Chi phí quản lý doanh nghiệp", "641 - Chi phí bán hàng"
	x = bang_tk(thu, (ql, None, None, "Expense", None), ("6421 - Chi phí nhân viên quản lý", None, ql, "Expense", None), ("64211 - Văn phòng", None, "6421 - Chi phí nhân viên quản lý", "Expense", None),
		("642111 - Tầng hai", None, "64211 - Văn phòng", "Expense", ""), ("64212 - Ban quản lý", None, "6421 - Chi phí nhân viên quản lý", "Expense", ""), ("6427 - Dịch vụ mua ngoài", None, ql, "Expense", ""), ("6428 - Chi phí bằng tiền khác", None, ql, "Expense", None),
		("64281 - Lương thời vụ", None, "6428 - Chi phí bằng tiền khác", "Expense", ""), ("64282 - Tiếp khách", None, "6428 - Chi phí bằng tiền khác", "Expense", ""))
	co, mot, hai = doc(x), ("6421", "Chi phí nhân viên quản lý", "6421"), ("6428", "Chi phí bằng tiền khác, phần chi cho nhân viên", "6428")
	dung = {"511 - Doanh thu": ("511", "Doanh thu", "511"), "6421 - Chi phí nhân viên quản lý": mot, "64211 - Văn phòng": mot, "642111 - Tầng hai": mot, "64212 - Ban quản lý": mot, "6427 - Dịch vụ mua ngoài": ("6427", "Dịch vụ mua ngoài", "6427"),
		"6428 - Chi phí bằng tiền khác": hai, "64281 - Lương thời vụ": hai, "64282 - Tiếp khách": ("64282", "Tiếp khách", "64282")}
	c("tài khoản con, cháu của chi phí nhân viên cộng vào tài khoản mẹ; lương để ở tài khoản năm chữ số thì cộng vào mẹ, tên mẹ nói rõ là phần chi cho nhân viên", co == dung, lech(co, dung))
	c("… và vẫn nhận ra là tiền của nhân viên", (sc.staff(x["64281 - Lương thời vụ"], ""), sc.staff(x["64212 - Ban quản lý"], ""), sc.staff(x["64282 - Tiếp khách"], "")) == (True, True, False))
	for ten in ("6424 - Lương Giám đốc", "6424 - Thù lao Hội đồng quản trị", "6424 - Lương Trần Thị Bịa", "6424 - Lương Ban lãnh đạo", "6424 - Luong Giam doc", "6424 - Lương BTGĐ", "6424 - Lương Kế toán trưởng", "6424 - Directors salary",
			"6424 - Chairman remuneration", "6424 - Lương anh Bịa", "6424 - Lương chị Bịa kế toán", "6424 - THÙ LAO ÔNG BỊA", "6424 - Luong co Bia", "6424 - Lương cô Bịa bếp ăn", "6424 - Phụ cấp bác Bịa", "6424 - Lương thủ quỹ", "6424 - Lương thư ký",
			"6424 - LUONG ANH KHIEM", "6424 - LUONG CHI HOA", "6424 - LUONG CO LAN", "6424 - LUONG BA HUONG", "6424 - Lương Mr Kim", "6424 - Lương Mr. Kim", "6424 - Luong Ms.Hoa"):
		x = bang_tk(thu, (ql, None, None, "Expense", None), ("6421 - Chi phí nhân viên quản lý", None, ql, "Expense", ""), (ten, None, ql, "Expense", ""), ("6427 - Dịch vụ mua ngoài", None, ql, "Expense", ""),
			(bh, None, None, "Expense", None), ("6411 - Chi phí nhân viên bán hàng", None, bh, "Expense", ""))
		co = {v[0]: v[1] for v in doc(x).values()}
		c(f"“{ten[7:]}” không đứng riêng: gộp với chi phí nhân viên cùng mẹ; lương bên bán hàng thì vẫn là tài khoản riêng của nó", co == {"511": "Doanh thu", "642": "Chi phí quản lý doanh nghiệp, phần chi cho nhân viên",
			"6427": "Dịch vụ mua ngoài", "6411": "Chi phí nhân viên bán hàng"}, co)
	x = bang_tk(thu, (ql, None, None, "Expense", None), ("6421 - Chi phí nhân viên quản lý", None, ql, "Expense", ""), ("6422 - Phụ cấp", None, ql, "Expense", ""), ("6427 - Dịch vụ mua ngoài", None, ql, "Expense", ""))
	for ten in ("Lương nhân viên Bà Rịa", "LƯƠNG ĐỘI BÀ RỊA", "Lương cô nuôi trẻ", "Lương ông bà", "Lương Chi Nhánh Bịa", "Lương cửa hàng Hai Bà Trưng", "Lương thử việc", "Thù lao cô giáo", "Phụ cấp bác đầu bếp", "Lương anh em bốc xếp",
			"LUONG CO BAN", "LUONG CHI NHANH BIA", "CHI PHI TIEN LUONG", "LUONG TO CO KHI", "LUONG DOI BAC NINH", "LUONG CHI TRA THEO THANG", "LUONG CUA HANG BA DINH", "Luong Co Dien"):
		y = bang_tk(thu, (ql, None, None, "Expense", None), ("6421 - Chi phí nhân viên quản lý", None, ql, "Expense", ""), (f"6424 - {ten}", None, ql, "Expense", ""))
		c(f"“{ten}” không phải lương của một người: để nguyên", {v[0]: v[1] for v in doc(y).values()} == {"511": "Doanh thu", "6421": "Chi phí nhân viên quản lý", "6424": ten}, doc(y))
	y = bang_tk(thu, (ql, None, None, "Expense", None), ("6421 - Chi phí khối nhân viên", None, ql, "Expense", None), ("64211 - Giám đốc kinh doanh", None, "6421 - Chi phí khối nhân viên", "Expense", ""),
		("64212 - Đội bán hàng", None, "6421 - Chi phí khối nhân viên", "Expense", ""), ("5118 - Doanh thu bán hàng", None, None, "Income", None), ("51181 - Bán lẻ", None, "5118 - Doanh thu bán hàng", "Income", ""),
		("51182 - Bán cho CBCNV", None, "5118 - Doanh thu bán hàng", "Income", ""))
	co = {v[0]: v[1] for v in doc(y).values()}
	c("“khối nhân viên” cũng là tiền của nhân viên, con cộng vào mẹ; doanh thu bán cho nhân viên cộng vào mẹ thì gọi là phần của nhân viên, không phải phần chi", co == {"511": "Doanh thu", "6421": "Chi phí khối nhân viên",
		"5118": "Doanh thu bán hàng, phần của nhân viên", "51181": "Bán lẻ"}, co)
	c("lương chia theo khoản ở bậc bốn chữ số, không nêu ai: để nguyên", {v[0] for v in doc(x).values()} == {"511", "6421", "6422", "6427"}, doc(x))
	hoa = ("6421 - CHI PHI NHAN VIEN QUAN LY", "6422 - CHI PHI VAT LIEU QUAN LY", "6427 - CHI PHI DICH VU MUA NGOAI", "6428 - CHI PHI BANG TIEN KHAC")
	x = bang_tk(thu, ("642 - CHI PHI QUAN LY DOANH NGHIEP", None, None, "Expense", None), *((ten, None, "642 - CHI PHI QUAN LY DOANH NGHIEP", "Expense", "") for ten in hoa))
	co = [v[:2] for v in doc(x).values()]
	c("bảng tài khoản gõ chữ hoa không dấu: “CHI PHI” không phải chị Phi, tài khoản nào vẫn là tài khoản ấy", co == [("511", "Doanh thu"), *(tuple(x.split(" - ")) for x in hoa)], co)
	nhom = (("Chi phí quản lý doanh nghiệp", "Expense"), ("Phải trả người lao động", "Liability"), ("Tạm ứng", "Asset"))
	x = bang_tk(thu, *((ten, None, None, goc, None) for ten, goc in nhom), *((ten, None, me[0], me[1], "") for me, ten in ((nhom[0], "6421 - Chi phí nhân viên quản lý"), (nhom[0], "6424 - Lương Giám đốc"), (nhom[0], "6427 - Dịch vụ mua ngoài"),
		(nhom[1], "3341 - Lương văn phòng"), (nhom[1], "3342 - Lương Giám đốc"), (nhom[2], "1411 - Tạm ứng anh Bịa"), (nhom[2], "1412 - Tạm ứng chị Bịa"))))
	co = sorted(v[:2] for v in doc(x).values())
	c("nhóm không ghi số, chỉ các tài khoản con có số: vẫn cộng vào nhóm như trên", co == sorted([("511", "Doanh thu"), *[("", f"{nhom[0][0]}, phần chi cho nhân viên")] * 3, ("6427", "Dịch vụ mua ngoài"), *[("", nhom[1][0])] * 3, *[("", nhom[2][0])] * 3]), co)
	ts, no_, cp = "1 - Tài sản", "3 - Nợ phải trả", "6 - Chi phí"
	x = bang_tk(thu, *((ten, None, None, goc, None) for ten, goc in ((ts, "Asset"), (no_, "Liability"), (cp, "Expense"))), ("156 - Hàng", None, ts, "Asset", ""), ("1411 - Tạm ứng Trần Thị Bịa", None, ts, "Asset", ""), ("1412 - Tạm ứng Lê Bịa", None, ts, "Asset", ""),
		("3342 - Lương Giám đốc", None, no_, "Liability", ""), ("3341 - Phải trả công nhân viên", None, no_, "Liability", ""), ("3388 - Phải trả khác", None, no_, "Liability", ""), ("6424 - Lương Giám đốc", None, cp, "Expense", ""),
		("6421 - Chi phí nhân viên quản lý", None, cp, "Expense", ""), ("6422 - Phụ cấp", None, cp, "Expense", ""), ("6427 - Dịch vụ mua ngoài", None, cp, "Expense", ""), ("6411 - Chi phí nhân viên bán hàng", None, cp, "Expense", ""),
		("8111 - Lương Hội đồng quản trị", None, cp, "Expense", ""))
	co, tu, ql, le = {k: v[:2] for k, v in doc(x).items()}, ("1411", "Tạm ứng nhân viên"), ("6421", "Chi phí nhân viên quản lý"), ("8111", "Các khoản cho nhân viên")
	dung = {"511 - Doanh thu": ("511", "Doanh thu"), "156 - Hàng": ("156", "Hàng"), "1411 - Tạm ứng Trần Thị Bịa": tu, "1412 - Tạm ứng Lê Bịa": tu, "3342 - Lương Giám đốc": ("3341", "Phải trả công nhân viên"), "3341 - Phải trả công nhân viên": ("3341", "Phải trả công nhân viên"),
		"3388 - Phải trả khác": ("3388", "Phải trả khác"), "6424 - Lương Giám đốc": ql, "6421 - Chi phí nhân viên quản lý": ql, "6422 - Phụ cấp": ql, "6427 - Dịch vụ mua ngoài": ("6427", "Dịch vụ mua ngoài"),
		"6411 - Chi phí nhân viên bán hàng": ("6411", "Chi phí nhân viên bán hàng"), "8111 - Lương Hội đồng quản trị": le}
	c("các tài khoản ấy nằm thẳng dưới nhóm lớn, không có 141, 334, 642 làm mẹ: cộng vào nhau, lấy tên của tài khoản không nói về một người; chỉ có một thì bỏ chức danh khỏi tên", co == dung, lech(co, dung))
	x = bang_tk(thu, (ts, None, None, "Asset", None), (cp, None, None, "Expense", None), ("1411 - Tạm ứng anh Bịa", None, ts, "Asset", ""), ("6424 - Lương chị Bịa", None, cp, "Expense", ""), ("6427 - Dịch vụ mua ngoài", None, cp, "Expense", ""),
		("6411 - Chi phí bán hàng", None, cp, "Expense", ""))
	co = sorted(v[:2] for v in doc(x).values())
	c("chỉ có đúng một tài khoản như thế, gọi tên một người: cũng bỏ tên", co == [("1411", "Các khoản cho nhân viên"), ("511", "Doanh thu"), ("6411", "Chi phí bán hàng"), ("6424", "Các khoản cho nhân viên"), ("6427", "Dịch vụ mua ngoài")], co)
	x = bang_tk(thu, ("154 - Chi phí dở dang", None, None, "Asset", None), ("1542 - Nhân công trực tiếp", None, "154 - Chi phí dở dang", "Asset", None), ("15421 - Tổ trưởng", None, "1542 - Nhân công trực tiếp", "Asset", ""),
		("15422 - Tổ nướng", None, "1542 - Nhân công trực tiếp", "Asset", ""), ("1541 - Nguyên liệu", None, "154 - Chi phí dở dang", "Asset", ""), ("335 - Chi phí phải trả", None, None, "Liability", None),
		("3351 - Trích trước lương", None, "335 - Chi phí phải trả", "Liability", ""), ("3352 - Trích trước thưởng Tết Giám đốc", None, "335 - Chi phí phải trả", "Liability", ""), ("3353 - Tiền điện", None, "335 - Chi phí phải trả", "Liability", ""))
	co, nc_, tr = {k: v[:2] for k, v in doc(x).items()}, ("1542", "Nhân công trực tiếp"), ("335", "Chi phí phải trả, phần của nhân viên")
	dung = {"511 - Doanh thu": ("511", "Doanh thu"), "1542 - Nhân công trực tiếp": nc_, "15421 - Tổ trưởng": nc_, "15422 - Tổ nướng": nc_, "1541 - Nguyên liệu": ("1541", "Nguyên liệu"), "335 - Chi phí phải trả": tr,
		"3351 - Trích trước lương": tr, "3352 - Trích trước thưởng Tết Giám đốc": tr, "3353 - Tiền điện": ("3353", "Tiền điện")}
	c("lương nằm ở tài khoản khác của bảng cân đối (154, 335) cũng theo luật ấy", co == dung, lech(co, dung))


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
	sai = {k: loi_cua(sc.period, k, HOM_NAY) for k in ("2026-13", "2026-1", "rác", "2026-q5", "nam-26", "2026-02-30_2026-03-01", "0000-05", "0002-01", "0026-08-01_2026-08-31", "nam-0026", "9999-12", "2026-10-14_2026-10-05", "2026-11", "nam-2027",
		"2026-10-28_2026-10-30", "2026-10\n", "2026-10'", "２０２６-10")}
	dung = {k: ("ValidationError", {"2026-10-14_2026-10-05": "Ngày bắt đầu đang ở sau ngày kết thúc.", "2026-11": "Kỳ này chưa tới.", "nam-2027": "Kỳ này chưa tới.",
		"2026-10-28_2026-10-30": "Kỳ này chưa tới."}.get(k, "Kỳ báo cáo không hợp lệ.")) for k in sai}
	dung["2026-10\n"] = None   # khoảng trắng thừa ở hai đầu thì bỏ
	c("kỳ viết sai, ngày không có thật, kỳ chưa tới: báo bằng câu tiếng Việt", sai == dung, lech(sai, dung))
	c("báo cáo tài chính không xem theo khoảng ngày", loi_cua(tc.get_statements, "2026-10-01_2026-10-15") == ("ValidationError", "Báo cáo tài chính xem theo tháng, quý hoặc năm."))
	co = [sc.compare(sc.period("2026-10", HOM_NAY), so, dau)["has_data"] for so, dau in (("prev", D(2026, 9, 20)), ("prev", D(2026, 10, 1)), ("year", D(2026, 9, 1)), ("prev", None), ("year", D(2025, 10, 27)), ("year", D(2025, 10, 28)))]
	c("sổ bắt đầu giữa tháng 9 thì tháng 9 vẫn so được; kỳ để so nằm trước ngày có sổ, hay hết trước ngày ấy (1–27/10 mà sổ có từ 28/10), thì không so", co == [True, False, False, False, True, False], co)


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
		"giá vốn dư có sang 911 rồi sang 4211, chung một tờ": ([("632", 5, 0), ("911", 0, 5), ("911", 5, 0), ("4211", 0, 5)], {"632": (5, 0)}),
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
		"đưa cả doanh thu lẫn giá vốn của năm trước sang năm nay": ([("4211", 3, 0), ("511", 0, 8), ("632", 5, 0)], {}),
		"kết chuyển bổ sung sang 4212 sau khi giá vốn được bớt": ([("632", 5, 0), ("4212", 0, 5)], {"632": (5, 0)}),
		"một tờ cả tính giá thành cả khoá sổ": ([("154", 70, 0), ("627", 0, 70), ("511", 100, 0), ("911", 0, 100), ("911", 60, 0), ("632", 0, 60)], {"511": (100, 0), "632": (0, 60)}),
		"một tờ cả tính giá thành cả khoá sổ, gõ hết nợ rồi mới tới có": ([("154", 70, 0), ("511", 100, 0), ("911", 60, 0), ("627", 0, 70), ("911", 0, 100), ("632", 0, 60)], {"511": (100, 0), "632": (0, 60)}),
		"đưa chi phí sản xuất thẳng vào giá vốn rồi khoá sổ": ([("632", 8, 0), ("627", 0, 8), ("911", 8, 0), ("632", 0, 8)], {"632": (0, 8)}),
		"khoá sổ kiêm thuế, một tài khoản chi phí dư có": ([("511", 100, 0), ("911", 0, 100), ("911", 66, 0), ("632", 0, 60), ("8211", 6, 0), ("3334", 0, 6), ("8211", 0, 6), ("6427", 3, 0), ("911", 0, 3), ("911", 37, 0), ("4212", 0, 37)],
			{"511": (100, 0), "632": (0, 60), "8211": (0, 6), "6427": (3, 0)}),
		"khoá sổ kiêm tính giá thành, chi phí bán hàng dư có": ([("154", 70, 0), ("627", 0, 70), ("511", 50, 0), ("911", 0, 50), ("6411", 2, 0), ("911", 0, 2), ("911", 52, 0), ("4212", 0, 52)], {"511": (50, 0), "6411": (2, 0)}),
		"khoá sổ thẳng sang 4212 rồi trích quỹ ngay trong tờ": ([("511", 90, 0), ("632", 0, 50), ("4212", 0, 40), ("4212", 12, 0), ("3388", 0, 12)], {"511": (90, 0), "632": (0, 50)}),
		"khoá sổ qua 911 rồi chia hết lãi ngay trong tờ": ([("511", 80, 0), ("632", 0, 55), ("911", 0, 25), ("911", 25, 0), ("4212", 0, 25), ("4212", 25, 0), ("3388", 0, 25)], {"511": (80, 0), "632": (0, 55)}),
		"khoá sổ thẳng sang 4211 kiêm thuế": ([("511", 95, 0), ("632", 0, 50), ("8211", 9, 0), ("3334", 0, 9), ("8211", 0, 9), ("4211", 0, 36)], {"511": (95, 0), "632": (0, 50), "8211": (0, 9)}),
		"nhà cung cấp bớt tiền, một phần là của năm trước": ([("331", 8.5, 0, *nc(1)), ("6427", 0, 3.5), ("4211", 0, 5)], {}),
		"chi phí năm trước ghi vào năm nay, chung tờ với phải thu khác": ([("6427", 5.5, 0), ("1388", 2, 0), ("4211", 0, 5.5), ("3388", 0, 2)], {}),
		"bớt chi phí, một phần trừ vào lợi nhuận": ([("4212", 4, 0), ("331", 3, 0, *nc(1)), ("6427", 0, 7)], {}),
		"doanh thu sang lợi nhuận, kèm một khoản phải thu khác cũng vào lợi nhuận": ([("511", 30, 0), ("1388", 6, 0), ("4212", 0, 36)], {"511": (30, 0)}),
		"khoá sổ thẳng sang 4212 rồi chuyển sang 4211, chia lãi": ([("511", 70, 0), ("632", 0, 40), ("4212", 0, 30), ("4212", 30, 0), ("4211", 0, 30), ("4211", 7, 0), ("3388", 0, 7)], {"511": (70, 0), "632": (0, 40)}),
		"khoá sổ qua 911 lẫn hoàn nhập dự phòng, giảm giá cho khách, chi phí sản xuất vào giá vốn": ([("1388", 3, 0), ("6427", 0, 3), ("511", 5, 0), ("131", 0, 5, *kh(1)), ("511", 75, 0), ("911", 0, 75), ("632", 4, 0), ("627", 0, 4),
			("911", 50, 0), ("632", 0, 44), ("6427", 0, 6), ("911", 25, 0), ("4212", 0, 25)], {"511": (75, 0), "632": (0, 44), "6427": (0, 6)}),
		"khoá sổ thẳng sang 4212 sau khi giảm giá cho khách": ([("511", 5, 0), ("131", 0, 5, *kh(1)), ("511", 65, 0), ("632", 0, 40), ("4212", 0, 25)], {"511": (65, 0), "632": (0, 40)}),
		"gõ hết nợ rồi mới tới có thì không cắt ra được: vẫn là khoá sổ, khoản giảm giá 5 lẫn vào": ([("511", 70, 0), ("131", 0, 5, *kh(1)), ("632", 0, 40), ("4212", 0, 25)], {"511": (70, 0), "632": (0, 40)}),
		"giảm giá cho khách, bớt chi phí trừ vào lãi năm trước, gõ hết nợ rồi mới tới có": ([("511", 5, 0), ("4211", 3, 0), ("131", 0, 5, *kh(1)), ("6427", 0, 3)], {}),
		"chi phí năm trước ghi vào năm nay, chung tờ với khoá sổ qua 911": ([("6427", 2.5, 0), ("4211", 0, 2.5), ("511", 31, 0), ("911", 0, 31), ("911", 31, 0), ("4212", 0, 31)], {"511": (31, 0)}),
		"tách chiết khấu ra khỏi doanh thu, chung tờ với khoá sổ": ([("5211", 6, 0), ("511", 0, 6), ("511", 42, 0), ("911", 0, 42)], {"511": (42, 0)}),
		"khoá sổ kiêm thuế, ERPNext gộp các dòng cùng tài khoản": ([("8211", 12, 12), ("3334", 0, 12), ("511", 88, 0), ("911", 88, 88), ("632", 0, 41), ("4212", 0, 35)], {"8211": (0, 12), "511": (88, 0), "632": (0, 41)}),
		"khoá sổ thẳng sang 4212, giữa tờ doanh thu với giá vốn vừa bằng nhau": ([("511", 60, 0), ("632", 0, 60), ("515", 10, 0), ("6427", 0, 4), ("4212", 0, 6)], {"511": (60, 0), "632": (0, 60), "515": (10, 0), "6427": (0, 4)}),
		"khoá sổ thẳng sang 4212, cuối tờ doanh thu với giá vốn vừa bằng nhau": ([("515", 9, 0), ("6427", 0, 3), ("4212", 0, 6), ("511", 47, 0), ("5211", 0, 2), ("632", 0, 45)], {"515": (9, 0), "6427": (0, 3), "511": (47, 0), "5211": (0, 2), "632": (0, 45)}),
		"khoá sổ qua 911, khấu trừ thuế ngay đầu tờ": ([("3331", 6, 0), ("1331", 0, 6), ("511", 33, 0), ("911", 0, 33), ("911", 20, 0), ("632", 0, 20), ("911", 13, 0), ("4212", 0, 13)], {"511": (33, 0), "632": (0, 20)}),
		"hàng trả lại cuối tháng đưa vào doanh thu, rồi trừ thẳng vào 4211": ([("511", 45, 0), ("5213", 0, 45), ("4211", 45, 0), ("511", 0, 45)], {"511": (45, 45), "5213": (0, 45)}),
		"trừ thẳng vào 4211 trước, đưa hàng trả lại vào doanh thu sau": ([("4211", 45, 0), ("511", 0, 45), ("511", 45, 0), ("5213", 0, 45)], {"511": (45, 45), "5213": (0, 45)}),
		"bán thêm 30, hàng trả lại 45: phần chênh 15 trừ vào 4211": ([("511", 45, 0), ("5213", 0, 45), ("4211", 15, 0), ("511", 0, 15)], {"511": (45, 15), "5213": (0, 45)}),
		"đưa hàng trả lại vào doanh thu, chung tờ với chi phí năm trước ghi vào năm nay": ([("511", 45, 0), ("5213", 0, 45), ("6411", 20, 0), ("4211", 0, 20)], {"511": (45, 0), "5213": (0, 45)}),
		"khoá sổ kiêm lãi vay phải trả, 635 dư có, ERPNext gộp dòng: 635 thì không rõ, còn lại vẫn là khoá sổ": ([("635", 6, 0), ("3388", 0, 4), ("511", 97, 0), ("632", 0, 58), ("4211", 0, 41)], {"511": (97, 0), "632": (0, 58)}),
	}
	that = collections.Counter()   # phần là số thật của mọi tờ trên: {tài khoản: nợ − có}
	for dong, d in truong_hop.values():
		for tk, no, co_, *_ai in (*dong, *((tk, x[1], x[0]) for tk, x in d.items())):
			that[tk] += no - co_
	r = random.Random(1)
	xau = lambda d: {tk: x[::-1] for tk, x in d.items()}  # noqa: E731

	def doc(tu, den):
		return {(so, str(ngay)): {KHOA[tk]: (trieu(no), trieu(co)) for tk, (no, co) in x.items()} for (_l, so, ngay), x in sc.closings(C, sc.accounts(C), tu, den).items()}
	with tam(sach=True):
		for ten, (dong, _d) in truong_hop.items():
			bt(ten, "2026-09-30", *dong)
		co, dung = {so: x for (so, _n), x in doc("2026-09-01", "2026-09-30").items()}, {ten: d for ten, (_x, d) in truong_hop.items() if d}
		c(f"{len(truong_hop)} kiểu bút toán viết tay", co == dung, lech(co, dung))
	for ten, (ket, ghi_) in {"qua 911": (("911", 0, 28), bt), "thẳng sang 4211": (("4211", 0, 28), bt), "Period Closing Voucher": (("4212", 0, 28), lambda *x: ghi(PCV, *x))}.items():
		with tam(sach=True):   # 64211, 64212 cộng vào 6421: tờ khoá sổ có dòng của cả hai
			fx.luong_chia_nho()
			ghi(HDB, "HD-1", "2026-09-05", ("131", 100, 0, *kh(1)), ("511", 0, 100), ("632", 60, 0), ("156", 0, 60))
			bt("JV-1", "2026-09-28", (LUONG[0], 10, 0), (LUONG[1], 2, 0), ("334", 0, 12))
			ghi_("KC", "2026-09-30", ("511", 100, 0), ("632", 0, 60), (LUONG[0], 0, 10), (LUONG[1], 0, 2), ket)
			d, s = bao_cao("2026-09"), so_tk("6421", "2026-09")
			co = {k: ket_qua(d)[k][0] for k in ("revenue", "cost", "admin", "before_tax")}, tung_tk(d)["6421"], (trieu(s["inc"]), trieu(s["dec"]), trieu(s["closing"]), s["closed"]["count"], trieu(s["closed"]["amount"]))
			c(f"khoá sổ {ten} khi 6421 chia làm hai tài khoản con: bỏ cả hai dòng, chi phí tháng vẫn 12, lãi 28", co == ({"revenue": 100, "cost": 60, "admin": 12, "before_tax": 28}, ("expense", None, 12, 0, 12), (12, 0, 12, 1, 12)), co)
	with tam(sach=True):   # huỷ khi bật sổ cái bất biến: dòng gốc giữ nguyên, thêm dòng ghi ngược ở ngày huỷ
		for ten, (dong, _d) in truong_hop.items():
			bt(ten, "2026-09-30", *dong)
			bt(ten, "2026-10-08", *[(tk, x, no, *ai) for tk, no, x, *ai in r.sample(dong, len(dong))])   # ERPNext ghi các dòng này không theo thứ tự nào
		dung = {(ten, ngay): {tk: (x if ngay == "2026-09-30" else x[::-1]) for tk, x in d.items()} for ten, (_x, d) in truong_hop.items() if d for ngay in ("2026-09-30", "2026-10-08")}
		co = doc("2026-09-01", "2026-10-27")
		c("bút toán đã huỷ mà site giữ nguyên sổ cũ: dòng ghi ngược cũng là kết chuyển", co == dung, lech(co, dung))
		co = doc("2026-10-01", "2026-10-27")
		c("… kể cả khi dòng gốc nằm ở tháng trước", co == {k: v for k, v in dung.items() if k[1] > "2026-10"}, lech(co, {k: v for k, v in dung.items() if k[1] > "2026-10"}))
		d = ket_qua(bao_cao("2026-10"))
		co, dung = {k: d[k][0] for k in ("admin", "selling", "revenue", "cost", "deduction", "income_tax", "making")}, {k: sum(that[tk] for tk in ds) for k, *ds in (("revenue", "511"), ("admin", "6427"), ("selling", "6411"), ("cost", "632"),
			("deduction", "5211", "5213"), ("income_tax", "8211"), ("making", "627"))}
		c("… nên tháng huỷ chỉ còn phần huỷ của bút toán thật: chi phí 6427 giảm 9 + 6 − 6 − 3,5 + 5,5 − 7 − 3 − 3 + 2,5, chi phí sản xuất trở lại 222", co == {k: v if k == "revenue" else -v for k, v in dung.items()}
			and (co["admin"], co["making"]) == (-0.5, 222), (co, dung))
	with tam(sach=True):   # tờ đề ngày sau, huỷ sớm hơn ngày ấy: dòng ghi ngược đứng trước dòng gốc trên lịch, nhưng vào sổ sau
		for ten, (dong, _d) in truong_hop.items():
			bt(ten, "2026-10-08", *dong)
			bt(ten, "2026-09-30", *[(tk, x, no, *ai) for tk, no, x, *ai in r.sample(dong, len(dong))])
		dung = {(ten, ngay): {tk: (x if ngay == "2026-10-08" else x[::-1]) for tk, x in d.items()} for ten, (_x, d) in truong_hop.items() if d for ngay in ("2026-09-30", "2026-10-08")}
		co = doc("2026-09-01", "2026-10-27")
		c("… huỷ trước cả ngày đề trên tờ thì tờ vào sổ trước vẫn là tờ gốc", co == dung, lech(co, dung))
	with tam(sach=True):   # khoá sổ kiêm thuế TNDN; đảo lại bằng tờ gõ tay, không có reversal_of
		thue = [("511", 100, 0), ("911", 0, 100), ("911", 70, 0), ("632", 0, 60), ("6427", 0, 10), ("8211", 6, 0), ("3334", 0, 6), ("911", 6, 0), ("8211", 0, 6), ("911", 24, 0), ("4212", 0, 24)]
		bt("KC", "2026-09-30", *thue)
		dao("DAO", "KC", "2026-10-08", tay=True)
		co, dung = doc("2026-09-01", "2026-10-27"), {"511": (100, 0), "632": (0, 60), "6427": (0, 10), "8211": (0, 6)}
		c("tờ khoá sổ kiêm thuế TNDN được gõ tay ghi ngược lại: cũng là kết chuyển, chỉ còn phần thuế", co == {("KC", "2026-09-30"): dung, ("DAO", "2026-10-08"): xau(dung)}
			and {k: v[0] for k, v in ket_qua(bao_cao("2026-10")).items() if v[0]} == {"income_tax": -6, "net": 6}, (co, ket_qua(bao_cao("2026-10"))))
	lan = [ten for ten in truong_hop if ten.startswith(("khoá sổ ", "ghi thuế", "tờ lẫn chi phí thật", "một tờ cả tính"))]
	with tam(sach=True):   # tờ khoá sổ lẫn tài khoản khác, đảo lại bằng tờ gõ tay
		for ten in lan:
			bt(ten, "2026-09-30", *truong_hop[ten][0])
			dao(f"DAO {ten}", ten, "2026-10-08", tay=True)
		co, dung = doc("2026-09-01", "2026-10-27"), {(f"{dau}{ten}", ngay): lat(truong_hop[ten][1]) for ten in lan for dau, ngay, lat in (("", "2026-09-30", dict), ("DAO ", "2026-10-08", xau))}
		c(f"{len(lan)} kiểu tờ khoá sổ lẫn thuế, quỹ, giá thành, gõ tay ghi ngược lại: cũng là kết chuyển, đúng những dòng ấy", len(lan) == 17 and co == dung, lech(co, dung))
	with tam(sach=True):   # tờ gốc cắt ra được từng việc, tờ gõ tay đảo lại thì gõ hết các dòng nợ trước nên không cắt được; 911, 421 ở đó ghi hai bên bằng nhau
		dong, dung = truong_hop["khoá sổ qua 911 rồi chia hết lãi ngay trong tờ"]
		bt("KC", "2026-09-30", *dong)
		bt("DAO", "2026-10-08", *sorted(((tk, co_, no) for tk, no, co_ in dong), key=lambda d: not d[1]))
		co = doc("2026-09-01", "2026-10-27")
		c("tờ khoá sổ rồi chia hết lãi, gõ tay đảo lại mà gõ hết nợ rồi mới tới có: cũng là kết chuyển", co == {("KC", "2026-09-30"): dung, ("DAO", "2026-10-08"): xau(dung)}, co)
	with tam(sach=True):   # tờ vừa chuyển chi phí sản xuất vào giá thành vừa khoá sổ, đảo lại bằng tờ gõ tay
		dong, dung = truong_hop["một tờ cả tính giá thành cả khoá sổ"]
		bt("KC", "2026-09-30", *dong)
		dao("DAO", "KC", "2026-10-08", tay=True)
		co = doc("2026-09-01", "2026-10-27")
		c("tờ vừa tính giá thành vừa khoá sổ được gõ tay ghi ngược lại: cũng là kết chuyển, chi phí sản xuất thì trở lại 70", co == {("KC", "2026-09-30"): dung, ("DAO", "2026-10-08"): xau(dung)}
			and {k: v[0] for k, v in ket_qua(bao_cao("2026-10")).items() if v[0]} == {k: -70 if k != "making" else 70 for k in ("making", "gross", "operating", "before_tax", "net")}, (co, ket_qua(bao_cao("2026-10"))))
	with tam(sach=True):   # hai tờ khoá sổ, một tờ kèm tính giá thành; một tờ gõ tay gỡ cả hai: số không trùng tờ nào, lại gõ hết nợ rồi mới tới có nên không cắt được
		bt("KC 1", "2026-09-30", ("511", 100, 0), ("911", 0, 100))
		bt("KC 2", "2026-09-30", ("154", 70, 0), ("627", 0, 70), ("911", 60, 0), ("632", 0, 60))
		bt("DAO", "2026-10-08", ("911", 100, 0), ("627", 70, 0), ("632", 60, 0), ("511", 0, 100), ("154", 0, 70), ("911", 0, 60))
		co = doc("2026-09-01", "2026-10-27")
		c("một tờ gõ tay gỡ hai tờ khoá sổ, kèm rút chi phí sản xuất khỏi giá thành: gỡ kết chuyển là 511, 632, còn chi phí sản xuất 70 là thật",
			co == {("KC 1", "2026-09-30"): {"511": (100, 0)}, ("KC 2", "2026-09-30"): {"632": (0, 60)}, ("DAO", "2026-10-08"): {"511": (0, 100), "632": (60, 0)}}, co)
	for ngay, khi in (("2026-10-08", "tháng sau"), ("2026-09-30", "ngay ngày đó")):
		with tam(sach=True):   # nút Reverse Journal Entry: một tờ khác, ghi ngược, có reversal_of
			for ten, (dong, _d) in truong_hop.items():
				bt(ten, "2026-09-30", *dong)
				dao(f"DAO {ten}", ten, ngay)
			dung = {**{(ten, "2026-09-30"): d for ten, (_x, d) in truong_hop.items() if d}, **{(f"DAO {ten}", ngay): xau(d) for ten, (_x, d) in truong_hop.items() if d}}
			co = doc("2026-09-01", "2026-10-27")
			c(f"tờ kết chuyển được đảo bằng một tờ mới, {khi}: tờ đảo cũng là kết chuyển", co == dung, lech(co, dung))
	with tam(sach=True):   # huỷ ngay trong ngày: cùng số, cùng ngày, mọi tài khoản ghi vào rồi ghi ra hết
		for ten, (dong, d) in truong_hop.items():
			if d:
				bt(ten, "2026-09-30", *dong)
				bt(ten, "2026-09-30", *[(tk, x, no, *ai) for tk, no, x, *ai in r.sample(dong, len(dong))])
		d, dung = bao_cao("2026-09"), collections.Counter()
		for dong, ket in truong_hop.values():
			for tk, no, co_, *_ai in (*dong, *((tk, -x[0], -x[1]) for tk, x in ket.items())) if ket else ():
				dung[tk] += (no + co_) * (tk[0] in "5678" and tk != "911")
		co = {tk: x[2:] for tk, x in tung_tk(d).items() if x[0] in ("income", "expense")}
		c("tờ kết chuyển huỷ ngay trong ngày: tháng đó không còn doanh thu, chi phí nào; việc thật gõ chung tờ thì ghi vào bao nhiêu ghi ra bấy nhiêu", {k: v[0] for k, v in ket_qua(d).items() if v[0]} == {}
			and co == {tk: (v, v, 0) for tk, v in dung.items() if v} and len(co) == 8, (ket_qua(d), co, dung))
	with tam(sach=True):   # tờ với 4211 gõ tay ghi ngược lại, rồi ghi lại y như cũ: cả ba tờ xét như tờ đầu, đọc riêng từng tháng cũng vậy
		bt("KC", "2026-08-31", ("511", 100, 0), ("632", 0, 60), ("4211", 0, 40))
		bt("THAT", "2026-08-31", ("6427", 7, 0), ("4211", 0, 7))
		for goc in ("KC", "THAT"):
			dao(f"DAO {goc}", goc, "2026-09-30", tay=True)
			dao(f"LAI {goc}", f"DAO {goc}", "2026-10-08", tay=True)
		dung = {"511": (100, 0), "632": (0, 60)}
		co = [doc(f"2026-{m}-01", f"2026-{m}-28" if m == "10" else f"2026-{m}-31" if m == "08" else "2026-09-30") for m in ("08", "09", "10")]
		c("tờ khoá sổ thẳng sang 4211 gõ tay đảo lại rồi ghi lại: đều là kết chuyển; chi phí năm trước ghi vào rồi gõ tay rút ra: đều là chi phí thật",
			co == [{("KC", "2026-08-31"): dung}, {("DAO KC", "2026-09-30"): xau(dung)}, {("LAI KC", "2026-10-08"): dung}]
			and [ket_qua(bao_cao(f"2026-{m}"))["before_tax"][0] for m in ("08", "09", "10")] == [-7, 7, -7], co)
	with tam(sach=True):   # chiết khấu đưa vào doanh thu, gõ tay gỡ ra; và chiết khấu tách khỏi doanh thu thật
		ghi(HDB, "HD-1", "2026-09-05", ("131", 100, 0, *kh(1)), ("511", 0, 100))
		bt("THAT", "2026-09-10", ("5211", 7, 0), ("511", 0, 7))
		bt("CK", "2026-09-12", ("5211", 4, 0), ("131", 0, 4, *kh(1)))
		bt("KC", "2026-09-30", ("511", 11, 0), ("5211", 0, 11))
		dao("GO", "KC", "2026-10-08", tay=True)
		co = doc("2026-09-01", "2026-10-27"), doc("2026-10-01", "2026-10-27"), [{k: v[0] for k, v in ket_qua(bao_cao(ky)).items() if v[0]} for ky in ("2026-09", "2026-10")]
		dung = {("KC", "2026-09-30"): {"511": (11, 0), "5211": (0, 11)}, ("GO", "2026-10-08"): {"511": (0, 11), "5211": (11, 0)}}
		c("tờ đưa chiết khấu vào doanh thu được gõ tay gỡ ra tháng sau: cũng là kết chuyển; tách chiết khấu ra khỏi doanh thu mà trước đó không có tờ nào như thế thì là số thật", co == (dung,
			{k: v for k, v in dung.items() if k[0] == "GO"}, [{"revenue": 107, "deduction": 11, "net_revenue": 96, "gross": 96, "operating": 96, "before_tax": 96, "net": 96}, {}]), co)
	with tam(sach=True):   # khoá sổ thẳng sang 421, đảo lại, ghi thêm chi phí 5, khoá sổ lần nữa
		ghi(HDB, "HD-1", "2026-09-05", ("131", 100, 0, *kh(1)), ("511", 0, 100), ("632", 60, 0), ("156", 0, 60))
		bt("JV-1", "2026-09-20", ("6427", 10, 0), ("331", 0, 10, *nc(1)))
		bt("KC-1", "2026-09-30", ("511", 100, 0), ("632", 0, 60), ("6427", 0, 10), ("4211", 0, 30))
		dao("DAO-1", "KC-1", "2026-09-30")
		bt("JV-2", "2026-09-30", ("6427", 5, 0), ("331", 0, 5, *nc(1)))
		bt("KC-2", "2026-09-30", ("511", 100, 0), ("632", 0, 60), ("6427", 0, 15), ("4211", 0, 25))
		dao("DAO-2", "KC-2", "2026-10-02")
		co = [{k: ket_qua(bao_cao(ky))[k][0] for k in ("revenue", "cost", "admin", "before_tax")} for ky in ("2026-09", "2026-10")]
		c("khoá sổ, đảo, ghi thêm chi phí, khoá lại, tháng sau lại đảo: tháng 9 vẫn doanh thu 100, lãi 25, tháng 10 không có gì", co == [{"revenue": 100, "cost": 60, "admin": 15, "before_tax": 25},
			{"revenue": 0, "cost": 0, "admin": 0, "before_tax": 0}], co)
	for muon in (0, 30):   # khoá sổ thẳng sang 4211 rồi mới ghi hàng trả lại 45, có khi cả một hoá đơn bán 30: khoá thêm bằng một tờ, sang tháng 10 gỡ tờ ấy
		with tam(sach=True):
			ghi(HDB, "HD-1", "2026-09-05", ("131", 100, 0, *kh(1)), ("511", 0, 100), ("632", 60, 0), ("156", 0, 60))
			bt("KC", "2026-09-30", ("511", 100, 0), ("632", 0, 60), ("4211", 0, 40))
			ghi(HDB, "TH-1", "2026-09-30", ("5213", 45, 0), ("131", 0, 45, *kh(1)))
			if muon:
				ghi(HDB, "HD-2", "2026-09-30", ("131", muon, 0, *kh(1)), ("511", 0, muon))
			nay = lambda ky: {k: v[0] for k, v in ket_qua(bao_cao(ky)).items() if v[0]}  # noqa: E731
			co = [nay("2026-09")]
			bt("KC-THEM", "2026-09-30", ("511", 45, 0), ("5213", 0, 45), ("4211", 45 - muon, 0), ("511", 0, 45 - muon))
			co += [nay("2026-09"), (so_tk("511", "2026-09")["closed"]["count"], len(so_tk("511", "2026-09")["rows"]))]
			dao("GO", "KC-THEM", "2026-10-12", tay=bool(muon))
			co += [nay("2026-09"), nay("2026-10")]
			dung = {"revenue": 100 + muon, "deduction": 45, "net_revenue": 55 + muon, "cost": 60, **dict.fromkeys(("gross", "operating", "before_tax", "net"), muon - 5)}
			c(f"khoá sổ rồi còn hàng trả lại 45{', bán thêm 30' if muon else ''}, khoá thêm bằng một tờ thẳng sang 4211: doanh thu vẫn {100 + muon}, lãi vẫn {muon - 5}; gỡ tờ ấy ở tháng 10 cũng thế",
				co == [dung, dung, (2, 2 if muon else 1), dung, {}], co)
	for ngay, bo in (("2026-09-30", 0), ("2026-10-08", 0), ("2026-10-08", 1)):   # mỗi tài khoản một tờ thẳng sang 4211, rồi một tờ gõ tay gỡ hết, hay gỡ mấy tờ trong số đó
		with tam(sach=True):
			ghi(HDB, "HD-1", "2026-09-05", ("131", 100, 0, *kh(1)), ("511", 0, 100), ("632", 60, 0), ("156", 0, 60))
			bt("JV-1", "2026-09-20", ("6427", 10, 0), ("331", 0, 10, *nc(1)))
			kc = [[("511", 100, 0), ("4211", 0, 100)], [("4211", 60, 0), ("632", 0, 60)], [("4211", 10, 0), ("6427", 0, 10)]]
			for i, to in enumerate(kc):
				bt(f"KC-{i}", "2026-09-30", *to)
			go = [(tk, y, x) for to in kc[bo:] for tk, x, y in to]
			bt("GO", ngay, *([d for d in go if d[0] != "4211"] + [("4211", 30, 0)] if not bo else go))
			bt("THAT", "2026-10-09", ("6427", 4, 0), ("632", 5, 0), ("4211", 0, 9))   # số khác thì là số thật
			co = [{k: ket_qua(bao_cao(ky))[k][0] for k in ("revenue", "cost", "admin", "before_tax")} for ky in ("2026-09", "2026-10")]
			c(f"ba tờ khoá sổ thẳng sang 4211, một tờ gõ tay gỡ {'hai' if bo else 'cả ba'}, ngày {ngay}: tháng 9 vẫn lãi 30, tháng 10 chỉ có tờ ghi thêm chi phí năm trước",
				co == [{"revenue": 100, "cost": 60, "admin": 10, "before_tax": 30}, {"revenue": 0, "cost": 5, "admin": 4, "before_tax": -9}], co)
	luy_ke = [("632", 500, 0), ("6427", 100, 0), ("5211", 8, 0), ("511", 0, 708)]
	for ten, to in {"với 4212": [[("4212", 100, 0), *luy_ke]], "với 911": [[("911", 100, 0), *luy_ke]], "với 4211": [[("4211", 100, 0), *luy_ke]], "với tài khoản tạm": [[("TAM", 100, 0), *luy_ke]],
		"mỗi tài khoản một tờ với 4212": [[(tk, no, co_), ("4212", co_, no)] for tk, no, co_ in luy_ke], "với 4212, chung tờ với việc khác, gõ hết nợ rồi mới tới có": [[("4212", 100, 0), ("1388", 9, 0), *luy_ke, ("3388", 0, 9)]]}.items():
		with tam(sach=True):   # bắt đầu dùng sổ giữa năm: đưa số luỹ kế từ đầu năm vào
			bt("JV-DAU", "2026-08-31", ("1121", 400, 0), ("411", 0, 300), ("4212", 0, 100), mo="Yes")
			for i, dong in enumerate(to):
				bt(f"LUY-KE-{i}", "2026-08-31", *dong)
			ghi(HDB, "HD-1", "2026-09-05", ("131", 200, 0, *kh(1)), ("511", 0, 200), ("632", 90, 0), ("156", 0, 90))
			nay = lambda: {k: ket_qua(bao_cao("nam-2026")).get(k, (0,))[0] for k in ("revenue", "deduction", "cost", "admin", "before_tax")}  # noqa: E731
			mot = nay()
			bt("KC", "2026-09-30", ("511", 200, 0), ("632", 0, 90), ("4212", 0, 110))
			bt("GO", "2026-10-02", ("632", 90, 0), ("4212", 110, 0), ("511", 0, 200))
			co = mot, nay(), bao_cao("nam-2026")["income"]["closed"]
			dung = {"revenue": 908, "deduction": 8, "cost": 590, "admin": 100, "before_tax": 210}
			c(f"số luỹ kế từ đầu năm đưa vào {ten}: trước đó chưa có tờ khoá sổ nào thì là số thật; sau đó khoá sổ rồi gỡ thì vẫn nhận ra", co == (dung, dung, 2), co)
	with tam(sach=True):   # tờ đưa chiết khấu vào doanh thu, Period Closing Voucher đề ngày sau: đều chưa phải khoá sổ trước lúc đưa số luỹ kế vào
		bt("CK", "2026-08-30", ("511", 8, 0), ("5211", 0, 8))
		bt("LUY-KE", "2026-08-31", ("4212", 100, 0), *luy_ke)
		ghi(PCV, "PCV-9", "2026-09-30", ("511", 700, 0), ("632", 0, 500), ("6427", 0, 100), ("4212", 0, 100))
		dung = {("CK", "2026-08-30"): {"511": (8, 0), "5211": (0, 8)}, ("PCV-9", "2026-09-30"): {"511": (700, 0), "632": (0, 500), "6427": (0, 100)}}
		co = doc("2026-08-01", "2026-09-30")
		c("… trước đó chỉ có tờ đưa chiết khấu vào doanh thu, sau đó mới có Period Closing Voucher: vẫn là số thật", co == dung, lech(co, dung))
		bt("GO", "2026-10-02", ("4212", 100, 0), ("632", 500, 0), ("6427", 100, 0), ("511", 0, 700))
		co = doc("2026-10-01", "2026-10-27")
		c("gõ tay gỡ Period Closing Voucher của tháng trước: cũng là kết chuyển", co == {("GO", "2026-10-02"): xau(dung[("PCV-9", "2026-09-30")])}, co)
	with tam(sach=True):   # tờ đầu tiên là tài khoản dư ngược: riêng nó thì chỉ là ghi thêm chi phí, phải xét cùng các tờ khoá sổ trong ngày
		for i, dong in enumerate(([("6427", 3, 0), ("911", 0, 3)], [("511", 100, 0), ("911", 0, 100)], [("911", 60, 0), ("632", 0, 60)], [("911", 43, 0), ("4212", 0, 43)])):
			bt(f"KC-{i}", "2026-09-30", *dong)
		co = doc("2026-09-01", "2026-09-30")
		c("mỗi tài khoản một tờ khoá sổ, tờ đầu tiên là tài khoản dư ngược, trước đó chưa khoá sổ lần nào: cũng là kết chuyển",
			co == {("KC-0", "2026-09-30"): {"6427": (3, 0)}, ("KC-1", "2026-09-30"): {"511": (100, 0)}, ("KC-2", "2026-09-30"): {"632": (0, 60)}}, co)
	with tam(sach=True):   # huỷ một tờ khoá sổ khi bật sổ cái bất biến: hai ngày, cùng một số chứng từ
		ghi(HDB, "HD-1", "2026-10-02", ("131", 100, 0, *kh(1)), ("511", 0, 100))
		for ngay, xuoi in (("2026-10-05", True), ("2026-10-08", False)):
			bt("KC", ngay, *([("511", 90, 0), ("911", 0, 90)] if xuoi else [("511", 0, 90), ("911", 90, 0)]))
		co = so_tk("511", "2026-10")["closed"], bao_cao("2026-10")["income"]["closed"]
		c("tờ khoá sổ đã huỷ mà site giữ nguyên sổ cũ: là một chứng từ, số tiền kết chuyển bằng 0", co == ({"count": 1, "amount": 0}, 1), co)
	with tam(sach=True):   # chi phí sản xuất 70 ghi trong tháng, cuối tháng chuyển vào giá thành: một tờ chung với khoá sổ hay hai tờ thì lãi như nhau
		ghi(HDB, "HD-1", "2026-09-05", ("131", 200, 0, *kh(1)), ("511", 0, 200), ("632", 90, 0), ("156", 0, 90))
		bt("JV-1", "2026-09-20", ("627", 70, 0), ("331", 0, 70, *nc(1)))
		giua = ket_qua(bao_cao("2026-09"))
		bt("KC", "2026-09-30", ("154", 70, 0), ("627", 0, 70), ("511", 200, 0), ("911", 0, 200), ("911", 90, 0), ("632", 0, 90), ("911", 110, 0), ("4212", 0, 110))
		sau = ket_qua(bao_cao("2026-09"))
		c("chi phí sản xuất chưa vào giá thành thì trừ vào lãi; chuyển rồi, dù chung một tờ với khoá sổ, thì không trừ nữa", (giua["making"][0], giua["before_tax"][0], "making" in sau, sau["cost"][0], sau["before_tax"][0]) == (70, 40, False, 90, 110),
			(giua, sau))
	with tam(sach=True):
		ghi(PCV, "PCV-1", "2026-09-30", ("511", 100, 0), ("6427", 0, 30), ("4212", 0, 70))
		bt("KC-HUY", "2026-09-30", ("511", 100, 0), ("911", 0, 100), huy=1)
		insert("GL Entry", posting_date="2026-09-30", account=TEN["511"], debit=100 * M, credit=0, voucher_type="Journal Entry", voucher_no="KC-CTY", company=C2, is_cancelled=0, is_opening="No")
		insert("GL Entry", posting_date="2026-09-30", account=TEN["911"], debit=0, credit=100 * M, voucher_type="Journal Entry", voucher_no="KC-CTY", company=C2, is_cancelled=0, is_opening="No")
		ghi(HDB, "HD-911", "2026-09-30", ("131", 7, 0, *kh(1)), ("511", 0, 7), ("911", 0, 0))
		co = doc("2026-09-01", "2026-09-30")
		c("Period Closing Voucher là kết chuyển; tờ đã huỷ, tờ của công ty khác, chứng từ không phải bút toán thì không", co == {("PCV-1", "2026-09-30"): {"511": (100, 0), "6427": (0, 30)}}, co)


def khoa_roi_go(c, cac_hat=range(3)):
	"""Khoá sổ kiểu nào thì kết quả kinh doanh của tháng cũng y như trước khi khoá; gỡ ra kiểu nào cũng thế, tháng có tờ gỡ thì không có số nào. Phép thử này không dựa vào luật nhận ra bút toán kết chuyển."""
	CUOI, SAU, THUE = "2026-09-30", "2026-10-03", 7
	ket = lambda ky: {k: v[0] for k, v in ket_qua(bao_cao(ky)).items() if v[0]}  # noqa: E731
	co = lambda tk, x: (tk, max(-x, 0), max(x, 0))  # noqa: E731  ghi có x, âm thì ghi nợ

	def cac_kieu(so):   # {tên: (các tờ [[dòng]], có thuế ghi ngay trong tờ không)}; so {tài khoản: nợ − có}
		het, lai = [co(tk, x) for tk, x in so.items()], -sum(so.values())
		qua, sang = [co("911", lai), co("911", -lai)], lambda tk: co(tk, lai)
		thu = [d for d in het if d[0][:1] in "57"]
		phi, tru, rong = [d for d in het if d not in thu], {tk: x for tk, x in so.items() if tk[:3] == "521"}, dict(so)
		lai_thue, thue = lai - THUE, [("8211", THUE, 0), ("3334", 0, THUE), *(co(tk, x + THUE * (tk == "8211")) for tk, x in {"8211": 0, **so}.items())]
		chia = [("4212", lai, 0), ("3388", 0, lai)]
		for tk in tru:
			rong["511"] += rong.pop(tk)
		ra = {"mỗi tài khoản một tờ sang 911": [*([d, co("911", d[1] - d[2])] for d in het), [co("911", -lai), sang("4212")]], "mỗi tài khoản một tờ sang 4212": [[d, co("4212", d[1] - d[2])] for d in het],
			"thu một tờ, chi một tờ": [*([*ds, co("911", sum(d[1] - d[2] for d in ds))] for ds in (thu, phi) if ds), [co("911", -lai), sang("4212")]], "chung một tờ qua 911": [[*het, *qua, sang("4212")]],
			"chung một tờ qua 911 sang 4211": [[*het, *qua, sang("4211")]], "thẳng sang 4212": [[*het, sang("4212")]], "thẳng sang 4211": [[*het, sang("4211")]]}
		if tru:
			ra["chiết khấu, hàng trả lại vào doanh thu trước"] = [[co("511", -sum(tru.values())), *(co(tk, x) for tk, x in tru.items())], [*(co(tk, x) for tk, x in rong.items()), *qua, sang("4212")]]
		if lai > 1:
			ra.update({"qua 911 rồi chia hết lãi": [[*het, *qua, sang("4212"), *chia]], "thẳng sang 4212 rồi chia hết lãi": [[*het, sang("4212"), *chia]]})
		ra = {ten: (to, 0) for ten, to in ra.items()}
		return {**ra, "kiêm thuế, qua 911": ([[*thue, co("911", lai_thue), co("911", -lai_thue), co("4212", lai_thue)]], 1), "kiêm thuế, thẳng sang 4212": ([[*thue, co("4212", lai_thue)]], 1)}
	sai, dem = [], 0
	for hat in cac_hat:
		r = random.Random(hat)
		with tam(sach=True):
			phi = [*r.sample(["632", "635", "6411", "6427", "811"], 4), "8211", *(LUONG if hat % 2 else ["6421"])]
			if hat % 2:
				fx.luong_chia_nho()
			so = {"511": -r.randint(300, 900), "515": -r.randint(1, 30), "711": -r.randint(1, 30), "5211": r.randint(1, 20), "5213": r.randint(1, 20), **{tk: r.randint(1, 60) for tk in phi}}
			if hat % 3 == 1:   # tài khoản dư ngược: hoàn nhập dự phòng, hàng trả lại nhiều hơn hàng bán
				for tk in ("515", "632" if "632" in so else "635"):
					so[tk] = -so[tk]
			for tk, x in so.items():   # ghi thừa 2 rồi ghi bớt 2: mỗi tài khoản có cả bên nợ lẫn bên có
				bt(f"PS-{tk}", f"2026-09-{r.randint(1, 28):02d}", co(tk, -x), co("1388", x))
				bt(f"THUA-{tk}", "2026-09-29", (tk, 2, 0), ("1388", 0, 2))
				bt(f"BOT-{tk}", "2026-09-29", (tk, 0, 2), ("1388", 2, 0))
			truoc = ket("2026-09")
			for ten, (cac_to, thue) in cac_kieu(so).items():
				mong = {k: v for k, v in ({**truoc, "income_tax": truoc.get("income_tax", 0) + THUE, "net": truoc["net"] - THUE} if thue else truoc).items() if v}
				frappe.db.sql("SAVEPOINT khoa")
				for i, to in enumerate(cac_to):
					bt(f"KC-{i}", CUOI, *to)
				ra = {"khoá": (ket("2026-09"), {}, bao_cao("2026-09")["income"]["books"])}
				for go in ("nút, cùng ngày", "nút, tháng sau", "gõ tay, cùng ngày", "gõ tay, tháng sau", "sổ cái bất biến") if not thue else ():
					frappe.db.sql("SAVEPOINT go")
					for i, to in enumerate(cac_to):
						if go == "sổ cái bất biến":
							bt(f"KC-{i}", SAU, *[(tk, y, x) for tk, x, y in to])
						else:
							dao(f"GO-{i}", f"KC-{i}", CUOI if "cùng" in go else SAU, tay="tay" in go)
					ra[go] = ket("2026-09"), ket("2026-10"), None
					frappe.db.sql("ROLLBACK TO SAVEPOINT go")
				frappe.db.sql("ROLLBACK TO SAVEPOINT khoa")
				dem += len(ra)
				sai += [(hat, ten, luc, lech(x[0], mong), x[1:]) for luc, x in ra.items() if x != (mong, {}, "closed" if luc == "khoá" else None)]
	c(f"khoá sổ {dem} kiểu, khoá rồi gỡ: kết quả kinh doanh tháng 9 không đổi, tháng 10 không có số nào, khoá rồi thì báo là đã khoá", not sai and dem > 100, sai[:4])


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
	c("so với số dư hết ngày 30/09, có số; một chứng từ ghi ngày sau hôm nay không tính", (d["balance"]["compare"], d["meta"]["later"], d["balance"]["no_opening"]) == ({"date": "2026-09-30", "has_data": True, "opening": None}, 1, False),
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
	c("quý 3: cột đầu kỳ là số dư ban đầu nhập ngày 30/06, tài sản 1.000", can_doi(d)[0]["assets"] == (1121.2, 1000) and d["balance"]["compare"] == {"date": "2026-06-30", "has_data": True, "opening": None}, can_doi(d)[0])
	d = bao_cao("nam-2026")
	c("năm tài chính: số dư ban đầu nhập giữa năm vẫn là số dư đầu kỳ, nói rõ là số nhập tháng 6/2026", can_doi(d)[0] == {"assets": (1145.7, 1000), "liabilities": (299.2, 260), "equity": (846.5, 740)}
		and d["balance"]["compare"] == {"date": "2026-04-30", "has_data": True, "opening": "2026-06"}, (can_doi(d)[0], d["balance"]["compare"]))
	with tam():
		bt("JV-DAU-MUON", "2026-07-10", ("1111", 3, 0), ("411", 0, 3), mo="Yes")
		co = [(lambda x: (x["compare"]["opening"], x["compare"]["date"], trieu(x["sides"][0]["prev"])))(bao_cao(ky)["balance"]) for ky in ("nam-2026", "2026-07", "2026-q3")]
		bt("JV-CU", "2026-02-10", ("1111", 2, 0), ("411", 0, 2))
		co.append((lambda x: (x["compare"]["opening"], x["compare"]["date"], trieu(x["sides"][0]["prev"])))(bao_cao("nam-2026")["balance"]))
		c("… nhập làm hai lần thì nói tháng nhập nhiều nhất; trước đó sổ mới có một tờ lẻ thì vẫn là số dư ban đầu, thêm tờ ấy", co == [("2026-06", "2026-04-30", 1003), ("2026-06", "2026-06-30", 1003), ("2026-06", "2026-06-30", 1003),
			("2026-06", "2026-04-30", 1005)] and bao_cao("2026-06")["balance"]["sides"][0]["amount"] == 1002 * M, co)
	so_bat_dau(c)
	d = bao_cao("2026-10", "year")
	c("so với cùng kỳ năm trước mà ngày đó chưa có sổ: không có cột để so", d["balance"]["compare"] == {"date": "2025-10-27", "has_data": False, "opening": None}
		and all(x["prev"] is None and all(a["prev"] is None for y in x["lines"] for a in y["accounts"]) for x in d["balance"]["sides"]), d["balance"]["compare"])
	with tam():   # năm trước có sổ: số dư hết ngày 27/10/2025, tháng dở dang phải đọc riêng
		bt("JV-NT-1", "2025-10-27", ("1111", 9, 0), ("411", 0, 9))
		bt("JV-NT-2", "2025-10-28", ("1111", 4, 0), ("411", 0, 4))
		d = bao_cao("2026-10", "year")
		c("cùng kỳ năm trước: đúng hết ngày 27/10/2025, chưa kể ngày 28", can_doi(d)[0] == {"assets": (1158.7, 9), "liabilities": (299.2, 0), "equity": (859.5, 9)}, can_doi(d)[0])
	co = []
	for dong, mo in (([("1111", 5, 0), ("511", 0, 5)], "No"), ([("1111", 6, 0), ("411", 0, 6)], "Yes"), ([("1111", 6, 0), ("TAM", 0, 6)], "No")):
		with tam(sach=True):
			bt("JV-1", "2026-10-05", *dong, mo=mo)
			co.append(bao_cao("2026-10")["balance"]["no_opening"])
	c("sổ chưa có số dư ban đầu thì nói; nhập bằng bút toán mở sổ hay qua tài khoản tạm đều là đã nhập", co == [True, False, False], co)
	hai_ben(c)


def so_bat_dau(c):
	"""Cột trước của kỳ sổ mới bắt đầu chạy là số dư ban đầu; của mọi kỳ khác là đúng số dư cuối kỳ trước."""
	def cot(ky):
		b = bao_cao(ky)["balance"]
		return [trieu(s["prev"]) for s in b["sides"]] if b["compare"]["has_data"] else None, b["compare"]["opening"], [trieu(s["amount"]) for s in b["sides"]]
	so_du = lambda ngay, x=300: bt("SO-DU", ngay, ("1121", 500, 0), ("156", x, 0), ("411", 0, 500 + x), mo="Yes")  # noqa: E731
	with tam(sach=True):   # bắt đầu dùng ngày 1/9; hoá đơn cũ còn nợ nhập làm số dư ban đầu, giữ ngày cũ
		bt("CU-1", "2026-07-20", ("131", 200, 0, *kh(1)), ("411", 0, 200), mo="Yes")
		bt("CU-2", "2026-08-15", ("411", 90, 0), ("331", 0, 90, *nc(1)), mo="Yes")
		so_du("2026-09-01")
		ghi(HDB, "HD-1", "2026-09-10", ("131", 100, 0, *kh(1)), ("511", 0, 100), ("632", 60, 0), ("156", 0, 60))
		co = [cot(ky) for ky in ("2026-09", "nam-2026", "2026-q3", "2026-10")]
		dung = [1000, 90, 910], "2026-09", [1040, 90, 950]
		c("sổ bắt đầu 1/9, hoá đơn cũ nhập giữ ngày tháng 7, 8: cột trước của tháng 9, quý 3, năm nay đều là cả số dư ban đầu 1.000; tháng 10 thì là cuối tháng 9", co == [dung, dung, dung, ([1040, 90, 950], None, [1040, 90, 950])], co)
		co = [bao_cao(ky, "year")["balance"]["compare"] for ky in ("2026-09", "nam-2026")]
		c("… so với cùng kỳ năm trước thì không có gì để so, không lấy số dư ban đầu thay vào", co == [{"date": d, "has_data": False, "opening": None} for d in ("2025-09-30", "2025-10-27")], co)
	with tam(sach=True):   # sổ đang chạy, nhập thêm tồn kho ban đầu 40
		so_du("2026-08-01", 400)
		for t in ("08", "09"):
			ghi(HDB, f"HD-{t}", f"2026-{t}-10", ("131", 100, 0, *kh(1)), ("511", 0, 100), ("632", 60, 0), ("156", 0, 60))
		bt("THEM", "2026-09-15", ("156", 40, 0), ("411", 0, 40), mo="Yes")
		co = [cot(ky) for ky in ("2026-08", "2026-09")]
		c("sổ đang chạy mà nhập thêm số dư ban đầu 40 giữa tháng 9: cột trước vẫn là đúng số cuối tháng 8", co == [([900, 0, 900], "2026-08", [940, 0, 940]), ([940, 0, 940], None, [1020, 0, 1020])], co)
	with tam(sach=True):   # hoá đơn cũ còn nợ nằm rải các tháng, trước năm tài chính còn một tờ lẻ
		for i, (thang, no) in enumerate((("04", 15), ("05", 20), ("06", 19), ("07", 19), ("08", 19), ("09", 19))):
			bt(f"CU-{i}", f"2026-{thang}-10", ("131", no, 0, *kh(1)), ("411", 0, no), mo="Yes")
		bt("LE", "2026-04-20", ("1111", 9, 0), ("411", 0, 9))
		co = cot("nam-2026")[:2]
		c("số dư ban đầu rải sáu tháng: nói tháng nhập nhiều nhất là tháng 5, không cộng tờ lẻ phát sinh trong tháng 4 vào", co == ([120, 0, 120], "2026-05"), co)
	for le, dung in ((2, ([802, 0, 802], "2026-09")), (79, ([879, 0, 879], "2026-09")), (81, ([81, 0, 81], None))):
		with tam(sach=True):   # tờ lẻ ghi lùi ngày trước khi sổ bắt đầu
			bt("LE", "2026-02-10", ("1111", le, 0), ("411", 0, le))
			so_du("2026-09-01")
			co = [cot(ky)[:2] for ky in ("2026-09", "nam-2026")]
			c(f"trước ngày bắt đầu có phát sinh {le}, số dư ban đầu 800: {'vẫn là sổ mới bắt đầu' if le < 80 else 'sổ đã chạy từ trước'}", co == [dung, dung], co)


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
def da_khoa_so(c):
	"""Kế toán đã khoá sổ tháng cuối của kỳ chưa: nhìn việc kết chuyển lãi lỗ, chỉ nhắc khi mấy tháng trước vẫn khoá đều."""
	def doc(*ky):
		return [bao_cao(k)["income"]["books"] for k in ky]
	co = doc("2026-10", "2026-q4", "nam-2026", "2026-09", "2026-08", "2026-07", "2026-q3")
	c("đã khoá sổ tháng 7, 8, 9; tháng 10 chưa hết thì không nói gì", co == [None] * 3 + ["closed"] * 4, co)
	with tam():
		frappe.db.sql("DELETE FROM `tabGL Entry` WHERE voucher_no = 'KC-9'")
		co = doc("2026-09", "2026-q3", "2026-08"), [bao_cao("2026-09")["income"]["closed"]]
		c("tháng 9 mới kết chuyển chiết khấu, hàng trả lại vào doanh thu, chưa sang lợi nhuận: chưa khoá, dù đã có một tờ kết chuyển", co == (["open", "open", "closed"], [1]), co)
		bt("KC-9-SAI", "2026-09-30", ("511", 186, 0), ("911", 0, 186))
		dao("KC-9-HUY", "KC-9-SAI", "2026-09-30")
		co = doc("2026-09")
		c("… kết chuyển rồi đảo lại ngay trong tháng: vẫn chưa khoá", co == ["open"], co)
	with tam():   # tháng 9: doanh thu thuần 186, chi phí cả thuế 148, tổng 334
		frappe.db.sql("DELETE FROM `tabGL Entry` WHERE voucher_no = 'KC-9'")
		co = []
		for so, *dong in (("SUA-1", ("4211", 5, 0), ("6427", 0, 5)), ("SUA-2", ("511", 3, 0), ("4211", 0, 3)), ("NUA", ("511", 158, 0), ("911", 0, 158)), ("THEM", ("911", 2, 0), ("635", 0, 2))):
			bt(so, "2026-09-30", *dong)
			co += doc("2026-09")
		c("một hai tờ sửa số năm trước ghi thẳng với 4211 thì chưa phải đã khoá sổ; kết chuyển đúng một nửa của tháng cũng chưa, quá nửa thì rồi", co == ["open"] * 3 + ["closed"], co)
	with tam():   # khoá tháng 9 ngày 5/10; tháng 8 khoá ngày 5/9
		frappe.db.sql("UPDATE `tabGL Entry` SET posting_date = '2026-10-05' WHERE voucher_no = 'KC-9'")
		co = doc("2026-09")
		frappe.db.sql("DELETE FROM `tabGL Entry` WHERE voucher_no = 'KC-9'")
		frappe.db.sql("UPDATE `tabGL Entry` SET posting_date = '2026-09-10' WHERE voucher_no = 'KC-8'")
		co += doc("2026-09", "2026-08")
		c("tờ khoá sổ đề mười ngày đầu tháng là khoá tháng trước: tháng 9 khoá ngày 5/10 thì đã khoá; chưa có tờ nào từ 11/9 thì chưa khoá, dù tháng 9 có tờ khoá tháng 8", co == ["closed", "open", "closed"], co)
	with tam(sach=True):   # tháng 6 đến 9, mỗi tháng doanh thu 10, khoá cuối tháng; tháng 8 mở lại ngày 15/9 để ghi thêm rồi khoá lại; tháng 9 mở lại sau ngày 10/10
		for i in range(6, 10):
			ghi(HDB, f"HD-{i}", f"2026-0{i}-05", ("131", 10, 0, *kh(1)), ("511", 0, 10))
			if i < 9:
				bt(f"KC-{i}", f"2026-0{i}-28", ("511", 10, 0), ("911", 0, 10))
		co = [doc("2026-08", "2026-09")]
		dao("GO-8", "KC-8", "2026-09-15")
		co.append(doc("2026-08", "2026-09"))
		ghi(HDB, "HD-8B", "2026-08-20", ("131", 2, 0, *kh(1)), ("511", 0, 2))
		bt("KC-8B", "2026-08-31", ("511", 12, 0), ("911", 0, 12))
		bt("KC-9", "2026-09-28", ("511", 10, 0), ("911", 0, 10))
		co.append(doc("2026-08", "2026-09"))
		dao("GO-9", "KC-9", "2026-10-20", tay=True)
		co.append(doc("2026-08", "2026-09"))
		c("mở khoá một tháng sau ngày 10 tháng sau: tháng ấy thành chưa khoá, không phải tháng có ngày gỡ; khoá lại thì lại là đã khoá", co == [["closed", "open"], ["open"] * 2, ["closed"] * 2, ["closed", "open"]], co)
	with tam(sach=True):   # tháng 9 khoá rồi gỡ ngay trong ngày; khoá lại, rồi gỡ ngày 20/10, khi tháng 10 cũng đã có một tờ khoá sổ nhỏ
		for i in range(6, 10):
			ghi(HDB, f"HD-{i}", f"2026-0{i}-05", ("131", 10, 0, *kh(1)), ("511", 0, 10))
			bt(f"KC-{i}", f"2026-0{i}-28", ("511", 10, 0), ("911", 0, 10))
		dao("GO-9", "KC-9", "2026-09-28")
		co = [doc("2026-08", "2026-09")]
		bt("KC-9B", "2026-09-30", ("511", 10, 0), ("911", 0, 10))
		bt("KC-10", "2026-10-15", ("511", 3, 0), ("911", 0, 3))
		dao("GO-9B", "KC-9B", "2026-10-20")
		co.append(doc("2026-08", "2026-09"))
		c("gỡ ngay trong ngày khoá, hay gỡ sau khi tháng này đã khoá một phần: vẫn là mở lại tháng 9, tháng 8 không sao", co == [["closed", "open"]] * 2, co)
	with tam(sach=True):   # tháng 6 doanh thu 6, … tháng 9 doanh thu 9, tháng nào cũng khoá; ngày 20/10 gỡ tờ khoá tháng 8
		for i in range(6, 10):
			ghi(HDB, f"HD-{i}", f"2026-0{i}-05", ("131", i, 0, *kh(1)), ("511", 0, i))
			bt(f"KC-{i}", f"2026-0{i}-28", ("511", i, 0), ("911", 0, i))
		dao("GO-8", "KC-8", "2026-10-20", tay=True)
		co = doc("2026-08", "2026-09")
		c("gỡ tờ khoá của một tháng cũ khi tháng sau nó đã khoá: đúng tháng ấy thành chưa khoá", co == ["open", "closed"], co)
	go_roi_khoa_lai(c, doc)
	with tam(sach=True):
		for i in range(1, 10):
			ghi(HDB, f"HD-{i}", f"2026-0{i}-05", ("131", 10, 0, *kh(1)), ("511", 0, 10))
		truoc = doc("2026-09", "2026-04")
		ghi("Period Closing Voucher", "PCV-NAM", "2026-04-30", ("511", 40, 0), ("4212", 0, 40))
		co = truoc, doc("2026-04", "2026-05", "2026-06", "2026-09", "nam-2025")
		c("công ty không khoá sổ, hay chỉ khoá cuối năm tài chính: các tháng khác không nhắc", co == ([None, None], ["closed", None, None, None, "closed"]), co)
	with tam(sach=True):   # sau Tết hàng về nhiều hơn hàng bán
		ghi(HDB, "HD-1", "2026-01-05", ("131", 100, 0, *kh(1)), ("511", 0, 100))
		ghi(HDB, "TL-1", "2026-03-10", ("5213", 30, 0), ("131", 0, 30, *kh(1)))
		co = doc("2026-03", "2026-04")
		c("tháng chỉ có hàng trả lại, hay không có gì: không phải đã khoá sổ", co == [None, None], co)


def go_roi_khoa_lai(c, doc):
	"""Gỡ tờ khoá sổ của một tháng, sửa số rồi khoá lại đề ngày cuối tháng ấy, trong khi tháng sau cũng đã khoá."""
	def khoa(so, ngay, so_tien, kieu="tờ bút toán"):
		if kieu == "Period Closing Voucher":
			ghi(PCV, so, ngay, ("511", so_tien, 0), ("4212", 0, so_tien))
		else:
			bt(so, ngay, ("511", so_tien, 0), ("911", 0, so_tien))

	def go(so, ngay, kieu):
		if kieu in ("nút Reverse", "gõ tay"):
			return dao(f"GO-{so}", so, ngay, tay=kieu == "gõ tay")
		huy_to(so, ngay)

	def thang(i, them=0):
		ghi(HDB, f"HD-{i}-{them}", f"2026-0{i}-{31 if i in (7, 8) and them else 5:02d}", ("131", them or 10 * i, 0, *kh(1)), ("511", 0, them or 10 * i))
	sai = []
	for kieu in ("nút Reverse", "gõ tay", "sổ cái bất biến", "Period Closing Voucher"):
		for ngay in ("2026-10-05", "2026-10-12", "2026-10-20"):
			for ca_hai in (False, True):
				with tam(sach=True):   # tháng 6 bán 60, … tháng 9 bán 90
					for i in range(6, 10):
						thang(i)
						khoa(f"KC-{i}", f"2026-0{i}-{31 if i in (7, 8) else 30}", 10 * i, kieu)
					co = [doc("2026-08", "2026-09")]
					for i in (9, 8) if ca_hai else (8,):
						go(f"KC-{i}", ngay, kieu)
					co.append(doc("2026-08", "2026-09"))
					for i in (8, 9) if ca_hai else (8,):
						thang(i, 2)
						khoa(f"KCL-{i}", f"2026-0{i}-{31 if i == 8 else 30}", 10 * i + 2, kieu)
						co.append(doc("2026-08", "2026-09"))
				dung = [["closed"] * 2, ["open"] * 2, ["closed", "open"], ["closed"] * 2] if ca_hai else [["closed"] * 2, ["open", "closed"], ["closed"] * 2]
				if co != dung:
					sai.append((kieu, ngay, ca_hai, co))
	c("gỡ tờ khoá sổ của tháng 8 rồi khoá lại, bằng bốn cách, đề ngày nào của tháng 10, tháng 9 để nguyên hay cũng gỡ: lúc nào cũng đúng tháng nào đang khoá, tháng nào đang mở", not sai, sai[:4])
	for kieu in ("nút Reverse", "gõ tay", "sổ cái bất biến"):
		with tam(sach=True):   # tháng 9 khoá hai tờ, tờ thứ hai cho hàng trả lại 4 ghi muộn; ngày 12/10 gỡ cả hai
			for i in range(6, 10):
				thang(i)
				khoa(f"KC-{i}", f"2026-0{i}-28", 10 * i)
			ghi(HDB, "TH-9", "2026-09-30", ("5213", 4, 0), ("131", 0, 4, *kh(1)))
			bt("KC-9T", "2026-09-30", ("911", 4, 0), ("5213", 0, 4))
			co = [doc("2026-08", "2026-09")]
			go("KC-9", "2026-10-12", kieu)
			co.append(doc("2026-08", "2026-09"))
			go("KC-9T", "2026-10-12", kieu)
			co.append(doc("2026-08", "2026-09"))
		c(f"tháng 9 khoá bằng hai tờ, một tờ cho hàng trả lại; gỡ cả hai ngày 12/10 ({kieu}): tháng 9 thành chưa khoá, tháng 8 vẫn đã khoá", co == [["closed"] * 2, ["closed", "open"], ["closed", "open"]], co)
	for kieu in ("nút Reverse", "gõ tay"):
		with tam(sach=True):   # hai tháng bán bằng nhau, gỡ tháng 9 rồi tới tháng 8, xong khoá lại tháng 8
			for i in range(6, 10):
				ghi(HDB, f"HD-{i}", f"2026-0{i}-05", ("131", 70, 0, *kh(1)), ("511", 0, 70))
				khoa(f"KC-{i}", f"2026-0{i}-30", 70)
			co = [doc("2026-08", "2026-09")]
			for i in (9, 8):
				go(f"KC-{i}", "2026-10-12", kieu)
				co.append(doc("2026-08", "2026-09"))
			khoa("KCL-8", "2026-08-31", 70)
			co.append(doc("2026-08", "2026-09"))
		c(f"hai tháng cùng số, gỡ lần lượt từng tháng ({kieu}): mỗi tờ gỡ trừ vào một tháng", co == [["closed"] * 2, ["closed", "open"], ["open"] * 2, ["closed", "open"]], co)
	co = []
	for ngay in ("2026-09-28", "2026-09-30", "2026-10-02"):
		with tam(sach=True):   # tờ khoá đề 30/9 làm sớm, huỷ ngay ngày 28/9 khi site bật sổ cái bất biến: dòng huỷ đứng trước dòng gốc trên lịch
			for i in range(6, 10):
				thang(i)
				khoa(f"KC-{i}", f"2026-0{i}-30", 80)
			go("KC-9", ngay, "sổ cái bất biến")
			co.append(doc("2026-08", "2026-09"))
	c("tờ khoá đề ngày cuối tháng huỷ trước, đúng hay sau ngày ấy: tháng ấy chưa khoá, tháng trước vẫn đã khoá", co == [["closed", "open"]] * 3, co)
	with tam(sach=True):   # tháng 8 khoá hai tờ, một tờ gõ tay gỡ cả hai: không trùng tờ nào, chỉ trùng số cộng của tháng; tháng 9 lớn hơn, để nguyên
		for i in range(6, 10):
			thang(i)
			if i != 8:
				khoa(f"KC-{i}", f"2026-0{i}-30", 10 * i)
		for i, (tk, no, co_) in enumerate((("511", 80, 0), ("632", 0, 30))):
			if tk == "632":
				ghi(HDB, "GV-8", "2026-08-06", ("632", 30, 0), ("156", 0, 30))
			bt(f"KC-8-{i}", "2026-08-31", (tk, no, co_), ("911", co_, no))
		co = [doc("2026-08", "2026-09")]
		bt("GO", "2026-10-12", ("511", 0, 80), ("632", 30, 0), ("911", 50, 0))
		co.append(doc("2026-08", "2026-09"))
		bt("KCL-8", "2026-08-31", ("511", 80, 0), ("632", 0, 30), ("911", 0, 50))
		co.append(doc("2026-08", "2026-09"))
		bt("GO-1", "2026-10-13", ("511", 0, 55), ("911", 55, 0))   # gỡ một phần, không trùng số tháng nào: tháng khoá sau cùng còn đủ số ấy
		co.append(doc("2026-08", "2026-09"))
	c("một tờ gõ tay gỡ hai tờ khoá sổ của tháng 8: tháng 8 thành chưa khoá, tháng 9 vẫn đã khoá; gỡ một phần thì là của tháng khoá sau cùng", co == [["closed"] * 2, ["open", "closed"], ["closed"] * 2, ["closed", "open"]], co)
	with tam(sach=True):   # ngày 5/10 gỡ hai tờ của tháng 8 bằng một tờ rồi khoá lại, sau đó mới khoá tháng 9, đúng bằng số của tháng 8: lúc gỡ thì tháng 9 chưa khoá
		for i in (6, 7):
			thang(i)
			khoa(f"KC-{i}", f"2026-0{i}-30", 10 * i)
		thang(8)
		ghi(HDB, "GV-8", "2026-08-06", ("632", 30, 0), ("156", 0, 30))
		ghi(HDB, "HD-9", "2026-09-05", ("131", 110, 0, *kh(1)), ("511", 0, 110))
		bt("KC-8-0", "2026-08-31", ("511", 80, 0), ("911", 0, 80))
		bt("KC-8-1", "2026-08-31", ("911", 30, 0), ("632", 0, 30))
		bt("GO", "2026-10-05", ("511", 0, 80), ("632", 30, 0), ("911", 50, 0))
		co = [doc("2026-08", "2026-09")]
		bt("KCL-8-0", "2026-08-31", ("511", 80, 0), ("911", 0, 80))   # khoá lại cũng bằng hai tờ: không tờ nào trùng tờ gỡ
		bt("KCL-8-1", "2026-08-31", ("911", 30, 0), ("632", 0, 30))
		khoa("KC-9", "2026-09-30", 110)
		co.append(doc("2026-08", "2026-09"))
	c("khoá tháng 9 sau khi đã gỡ và khoá lại tháng 8, hai tháng cùng số: tờ gỡ vẫn là của tháng 8", co == [["open"] * 2, ["closed"] * 2], co)


def kinh_doanh(c):
	print("E. Kết quả kinh doanh")
	d = bao_cao("2026-10")
	x = d["income"]
	dung = {"revenue": (150, 200), "deduction": (0, 14), "net_revenue": (150, 186), "cost": (80, 110), "gross": (70, 76), "selling": (12, 0), "admin": (0, 0), "unsorted": (.5, 0), "operating": (57.5, 76),
		"other_income": (2, 0), "other_cost": (1, 0), "before_tax": (58.5, 76), "net": (58.5, 76)}
	c("tháng 10 đến ngày 27, so với tháng 9 cũng đến ngày 27: chưa kể lương, điện, lãi vay, thuế ghi ngày 30/09", ket_qua(d) == dung, lech(ket_qua(d), dung))
	c("cả tháng 9 lãi trước thuế 48, để người xem biết cuối tháng còn chi phí", x["full"] == {"from": "2026-09-01", "to": "2026-09-30", "before_tax": 48 * M}, x["full"])
	utils.FAKE_TODAY = D(2026, 10, 30)
	try:
		x30 = bao_cao("2026-10")
	finally:
		utils.FAKE_TODAY = HOM_NAY
	c("ngày 30/10 đã so với trọn 30 ngày của tháng 9: không nhắc lại cả tháng 9 nữa", (x30["compare"]["to"], x30["income"]["full"], ket_qua(x30)["before_tax"][1]) == ("2026-09-30", None, 48), x30["income"]["full"])
	dung = [("volume", round(-36 * 76 / 186, 4)), ("margin", round(70 - 150 * 76 / 186, 4)), ("selling", -12), ("unsorted", -.5), ("other", 1)]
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
	with tam():
		truoc = ket_qua(bao_cao("2026-10"))
		bt("KC-SOM", "2026-09-20", ("511", 30, 0), ("911", 0, 30))
		co = ket_qua(bao_cao("2026-10"))
		c("kết chuyển đề ngày 20/9: phần tháng 9 đem so với tháng 10 đang chạy (đến ngày 27) cũng bỏ tờ ấy ra", co == truoc, lech(co, truoc))
	c("số tờ kết chuyển: tháng 7 qua 911 có 4, tháng 8 có 1, tháng 10 chưa có", [bao_cao(ky)["income"]["closed"] for ky in ("2026-07", "2026-08", "2026-10", "2026-q3")] == [4, 1, 0, 7])
	da_khoa_so(c)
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
	with tam(sach=True):   # tháng ít việc bán không đủ bù giá vốn, tháng sau bán gấp ba
		ghi(HDB, "HD-A", "2026-08-05", ("131", 10, 0, *kh(1)), ("511", 0, 10), ("632", 30, 0), ("156", 0, 30))
		ghi(HDB, "HD-B", "2026-09-05", ("131", 30, 0, *kh(1)), ("511", 0, 30), ("632", 12, 0), ("156", 0, 12))
		co = [[(w["key"], trieu(w["effect"]), trieu(w["from"]), trieu(w["to"])) for w in bao_cao("2026-09")["income"]["why"]]]
		ghi(HDB, "HD-C", "2026-10-05", ("131", 20, 0, *kh(1)), ("511", 0, 20), ("632", 24, 0), ("156", 0, 24))
		co.append([(w["key"], trieu(w["effect"])) for w in bao_cao("2026-10")["income"]["why"]])
		c("một trong hai kỳ lỗ gộp: không nói bán được ít hơn khi doanh thu tăng, chỉ một dòng lãi gộp", co == [[("gross", 38, -20, 18)], [("gross", -22)]], co)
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
	c("… ba khách còn nợ 431,2, không ai trả trước; một hoá đơn ghi ngày sau hôm nay chưa tính", d["split"] == {"receivable": 431.2 * M, "receivable_count": 3, "payable": 0, "payable_count": 0, "party": "customer", "later": 1}, d["split"])
	c("… tháng 8: một khách còn nợ 188, một khách trả trước 20, số dư tài khoản 168", (lambda x: (x["split"], x["closing"], x["rows"]))(so_tk("131", "2026-08")) == ({"receivable": 188 * M, "receivable_count": 1, "payable": 20 * M,
		"payable_count": 1, "party": "customer", "later": 1}, 168 * M, []))
	with tam():
		bt("JV-LECH", "2026-10-08", ("131", 5, 0, *kh(1)))
		r = so_tk("131", "2026-10")["rows"][0]
		c("… chứng từ chỉ ghi một bên thì không có đối ứng, không lấy chính tài khoản đó làm đối ứng", (r["voucher"], r["counter"], r["customer"]) == ("JV-LECH", [], "Khách thử 01"), r)
	with tam():   # ba việc trong một bút toán: mua chịu 20, chuyển 50 giữa hai ngân hàng, trả nhà cung cấp khác 30
		bt("JV-VIEC", "2026-10-08", ("6427", 20, 0), ("331", 0, 20, *nc(2)), ("1122", 50, 0), ("1121", 0, 50), ("331", 30, 0, *nc(1)), ("1121", 0, 30))
		doi = lambda tk: [(r.get("supplier"), r.get("suppliers"), [(x["no"], trieu(x["amount"])) for x in r["counter"]]) for r in so_tk(tk, "2026-10")["rows"] if r.get("voucher") == "JV-VIEC"]  # noqa: E731
		co = {tk: doi(tk) for tk in ("6427", "331", "1121", "1122")}
		c("… bút toán gõ lần lượt mấy việc: đối ứng chỉ là các dòng của việc có tài khoản đang xem", co == {"6427": [("Nhà cung cấp thử 02", None, [("331", 20)])], "331": [(None, 2, [("1121", 30)])],
			"1121": [("Nhà cung cấp thử 01", None, [("331", 30), ("1122", 50)])], "1122": [(None, None, [("1121", 50)])]}, co)
	d = so_tk("331", "2026-10")
	c("sổ 331: tăng là ghi có; trả trước hai nhà cung cấp 25, còn nợ một nhà 44", (trieu(d["opening"]), trieu(d["inc"]), trieu(d["dec"]), trieu(d["closing"]), d["account"]["side"], d["split"]) == (50, 44, 75, 19, "credit",
		{"receivable": 25 * M, "receivable_count": 2, "payable": 44 * M, "payable_count": 1, "party": "supplier", "later": 0}), (d["split"], d["account"]))
	with tam(sach=True):   # nhân viên 1 cầm 20 tạm ứng, 131 lại ghi nợ công ty 26 (chi hộ); nhân viên 2 chi quá 4; khách 1 còn nợ 9
		bt("JV-1", "2026-10-05", ("141", 20, 0, *nv(1)), ("131", 0, 26, *nv(1)), ("141", 0, 4, *nv(2)), ("131", 9, 0, *kh(1)), ("331", 3, 0, *nv(3)), ("331", 0, 5, *nc(1)), ("411", 3, 0))
		x = {k: v[2] for k, v in can_doi(bao_cao("2026-10"))[1].items()}
		co = {k: so_tk(k, "2026-10")["split"] for k in ("131", "141", "331")}
		bt("JV-MAI", "2026-10-30", ("141", 7, 0, *nv(1)), ("1111", 0, 7))
		co = {k: so_tk(k, "2026-10")["split"] for k in ("131", "141", "331")}
		tach = lambda thu, tra: {"receivable": thu * M, "payable": tra * M, "party": "", "receivable_count": None, "payable_count": None, "later": None}  # noqa: E731
		c("người ghi ở hai tài khoản: bảng cân đối cộng lại một số rồi mới xếp bên (nhân viên 1: 20 − 26 = nợ người đó 6), sổ từng tài khoản tách đúng như vậy, không đếm nhân viên, không đếm phiếu của họ",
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
	with tam(sach=True):   # tên khách, đối ứng, hoá đơn trả hàng đều đọc từng 500 chứng từ một
		for i in range(1, 511):
			insert("Customer", name=f"KH-D{i:03d}", customer_name=f"Khách dài {i:03d}")
			insert(HDB, name=f"HD-D{i:03d}", docstatus=1, company=C, is_return=int(i > 505), customer=f"KH-D{i:03d}")
			ghi(HDB, f"HD-D{i:03d}", "2026-10-05", ("131", i, 0, "Customer", f"KH-D{i:03d}"), ("511" if i % 2 else "711", 0, i))
		d = so_tk("131", "2026-10")
		co = {(r.get("customer"), r["kind"], trieu(r["inc"]), *(x["no"] for x in r["counter"])) for r in d["rows"]}
		dung = {(f"Khách dài {i:03d}", "Hoá đơn trả hàng" if i > 505 else "Hoá đơn bán hàng", i, "511" if i % 2 else "711") for i in range(1, 511)}
		c("sổ 510 hoá đơn của 510 khách: dòng nào cũng đủ tên khách, loại chứng từ, tài khoản đối ứng", len(d["rows"]) == 510 and co == dung, sorted(co ^ dung, key=str)[:4])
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
	with tam(sach=True):
		frappe.db.sql("UPDATE `tabAccount` SET is_group = 1 WHERE name = %s", TEN["6421"])
		con = [f"6421{i} - Bộ phận {i} - HGC" for i in (1, 2)]
		for i, ten in enumerate(con):
			insert("Account", name=ten, account_name=ten[:-6], company=C, is_group=0, root_type="Expense", account_type="", parent_account=TEN["6421"], lft=950 + i, rgt=950 + i)
		bt("KC", "2026-09-30", ("911", 35, 0), (con[0], 0, 20), (con[1], 0, 10), ("6427", 0, 5))
		d = so_tk("911", "2026-09")
		c("sổ 911 vẫn hiện từng tờ khoá sổ; hai tài khoản con của chi phí nhân viên cộng thành một dòng đối ứng 30", [(r["voucher"], [(x["no"], trieu(x["amount"])) for x in r["counter"]]) for r in d["rows"]]
			== [("KC", [("6421", 30), ("6427", 5)])], d["rows"])
		for tk, moc in (("911", "2026-08"), ("4212", "2026-07")):
			for i, so in enumerate((20, 10)):
				bt(f"KC-{tk}-{i}", f"{moc}-30", (tk, so, 0), (con[i], 0, so))
			bt(f"KC-{tk}-9", f"{moc}-30", (tk, 5, 0), ("6427", 0, 5))
			d = so_tk(tk, moc)
			c(f"khoá riêng từng tài khoản con sang {tk}: sổ {tk} chỉ có phần cộng trong ngày của chúng, không lộ tài khoản nào bao nhiêu; tờ của 6427 vẫn hiện",
				[x[1:] for x in dong_so(d)] == [(f"KC-{tk}-9", 0, 5, -35), ("nhân viên", 0, 30, -30)], dong_so(d))
		bt("KC-A", "2026-06-29", ("911", 25, 0), (con[0], 0, 20), ("6427", 0, 5))
		bt("KC-B", "2026-06-30", ("4212", 14, 0), (con[1], 0, 10), ("6411", 0, 4))
		co = [[(r.get("voucher") or "nhân viên", trieu(r["dec"]), r.get("counter")) for r in so_tk(tk, ky)["rows"]] for tk, ky in (("911", "2026-06"), ("911", "2026-06-29_2026-06-29"), ("4212", "2026-06"))]
		c("hai tờ khoá sổ trong tháng, mỗi tờ một tài khoản con kèm tài khoản khác, một tờ sang 911 một tờ sang 4212: cả hai chỉ hiện phần cộng trong ngày, mở riêng một ngày cũng vậy",
			co == [[("nhân viên", 25, None)], [("nhân viên", 25, None)], [("nhân viên", 14, None)]], co)
		bt("JV-NAM-TRUOC", "2026-05-20", (con[0], 3, 0), ("4211", 0, 3))
		co = dong_so(so_tk("4211", "2026-05"))
		c("lương năm trước ghi thẳng vào năm nay (nợ 6421, có 4211) không phải khoá sổ: sổ 4211 không hiện riêng tờ ấy", [x[1:4] for x in co] == [("nhân viên", 3, 0)], co)
	for them in ([], [("6421", 3, 0), ("4211", 0, 3)]):
		with tam(sach=True):
			bt("KC", "2026-09-30", *them, ("511", 50, 0), ("911", 0, 50), ("911", 20, 0), ("6421", 0, 20), ("911", 30, 0), ("4211", 0, 30))
			co = [(r.get("voucher") or "nhân viên", trieu(r["inc"])) for r in so_tk("4211", "2026-09")["rows"]]
			c("tờ khoá sổ gõ lẫn lương năm trước ghi vào năm nay: sổ 4211 không hiện riêng tờ ấy; không lẫn thì hiện", co == [("nhân viên", 33) if them else ("KC", 30)], co)
	khau_tru, khoa = [("3331", 8, 0), ("1331", 0, 8)], [("511", 50, 0), ("911", 0, 50), ("911", 20, 0), ("6421", 0, 20), ("911", 30, 0), ("4212", 0, 30)]
	for cach, dong in {"gõ lần lượt từng việc": [*khau_tru, *khoa], "khấu trừ thuế ở cuối tờ": [*khoa, *khau_tru], "gõ hết nợ rồi mới tới có": sorted([*khau_tru, *khoa], key=lambda d: not d[1])}.items():
		with tam(sach=True):
			bt("KC", "2026-09-30", *dong)
			co = {tk: [(r.get("voucher") or "nhân viên", trieu(r["inc"]), trieu(r["dec"]), len(r.get("counter") or ())) for r in so_tk(tk, "2026-09")["rows"]] for tk in ("911", "4212", "1331", "33311")}
		dung = {"911": [("KC", 50, 50, 3)], "4212": [("KC", 30, 0, 1)], "1331": [("nhân viên", 0, 8, 0)], "33311": [("nhân viên", 0, 8, 0)]}
		if cach[:6] == "gõ hết":
			dung.update({"911": [("nhân viên", 50, 50, 0)], "4212": [("nhân viên", 30, 0, 0)]})
		c(f"tờ khoá sổ kiêm khấu trừ thuế GTGT, {cach}: sổ 911, 4212 " + ("không cắt ra được nên chỉ hiện phần cộng trong ngày" if cach[:6] == "gõ hết" else "vẫn hiện tờ ấy; sổ thuế thì chỉ hiện phần cộng trong ngày"), co == dung, lech(co, dung))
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
		bt("JV-3", "2026-10-07", ("811", 2, 0), ("711", 0, 2))
		d, khac, quy = so_tk("141", "2026-10"), so_tk("6427", "2026-10"), so_tk("1111", "2026-10")
		c("sổ 141 cộng các tài khoản mở riêng cho từng người, mỗi ngày một dòng, không số phiếu, không đối ứng, dù dòng nào cũng không ghi tên ai", (dong_so(d), {k for x in d["rows"] for k in x}, d["split"])
			== ([("7/10", "nhân viên", 1, 1, 7), ("6/10", "nhân viên", 0, 6, 7), ("5/10", "nhân viên", 13, 0, 13)], {"date", "inc", "dec", "balance", "staff"},
				{"receivable": 7 * M, "receivable_count": None, "payable": 0, "payable_count": None, "party": "", "later": None}), (dong_so(d), d["split"]))
		c("… sổ chi phí, sổ quỹ tiền mặt cũng chỉ có phần cộng trong ngày", (dong_so(khac), dong_so(quy), [(x["key"], x["amount"]) for x in quy["out_groups"]])
			== ([("6/10", "nhân viên", 6, 0, 6)], [("5/10", "nhân viên", 0, 13, -13)], [("advance", 13 * M)]), (khac["rows"], quy["rows"]))
		bt("JV-4", "2026-10-08", (RIENG[1], 0, 3), ("6427", 3, 0))
		d = bao_cao("2026-10")
		c("… danh sách tài khoản và bảng cân đối cũng chỉ có 141, người còn giữ tiền và người chi quá vẫn ở hai bên", (tung_tk(d)["141"], can_doi(d)[1]["other_receivable"], can_doi(d)[1]["other_payable"],
			[a["no"] for a in d["accounts"]]) == (("assets", 0, 14, 10, 4), (6, None, {"141": (6, None)}), (2, None, {"141": (2, None)}), ["1111", "141", "6427", "711", "811"]), (tung_tk(d), can_doi(d)[1]))
		s = so_tk("141", "2026-10")["split"]
		c("… sổ 141 cũng nói còn phải thu 6, còn phải trả 2 như bảng cân đối", (trieu(s["receivable"]), trieu(s["payable"])) == (6, 2), s)
		c("… không mở được sổ của riêng một người", [loi_cua(tc.get_account, sc._key(a)) for a in frappe.db.sql("SELECT name, creation FROM `tabAccount` WHERE name IN %s", (RIENG,), as_dict=True)]
			== [("ValidationError", "Không tìm thấy tài khoản này.")] * 4)
	with tam(sach=True):   # tài khoản con của 141 mà dòng nào cũng ghi tên: hai người thì vẫn là hai số dư
		fx.tam_ung_rieng()
		bt("JV-1", "2026-10-05", (RIENG[0], 9, 0, *nv(1)), (RIENG[0], 0, 4, *nv(2)), ("1111", 0, 5))
		bt("JV-2", "2026-10-06", (RIENG[1], 6, 0, *nv(3)), (RIENG[1], 0, 2), ("1111", 0, 4))
		s, d = so_tk("141", "2026-10")["split"], can_doi(bao_cao("2026-10"))[1]
		c("tài khoản con của 141 dùng chung cho mấy người, dòng nào cũng ghi tên: tách theo người (9 và −4); có dòng không ghi tên thì cả tài khoản ấy một số dư (6 − 2)",
			(trieu(s["receivable"]), trieu(s["payable"]), d["other_receivable"][0], d["other_payable"][0]) == (13, 4, 13, 4), (s, d))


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
		with tam():
			insert("Account", name="1125 - Ngân hàng D - HGC", account_name="1125 - Ngân hàng D", company=C, is_group=0, root_type="Asset", account_type="", parent_account=TEN["112"], lft=998, rgt=998)
			bt("JV-CHUA-LOAI", "2026-10-21", ("1125 - Ngân hàng D - HGC", 42, 0), ("1121", 0, 42))
			co = [loi_cua(tc.get_statements), loi_cua(tc.get_account, "131"), *(loi_cua(tc.get_account, tk) for tk in ("1121", "113", "1125"))]
			frappe.session.user = "Administrator"
			c("ẩn riêng mảng Dòng tiền: Báo cáo tài chính vẫn mở được, trừ sổ của tài khoản tiền, kể cả tiền đang chuyển và tài khoản ngân hàng chưa đặt loại; quản trị thì mở được cả",
				(co, [loi_cua(tc.get_account, tk) for tk in ("1121", "113", "1125")]) == ([None, None, AN, AN, AN], [None] * 3), co)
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
		bt("JV-THEM-9", "2026-09-10", ("1111", 0, 0), ("811", 8, 0), ("711", 0, 8))
		khac = lambda ky, i, **k: ket_qua(bao_cao(ky, **k)).get("other_income", (0, 0))[i]  # noqa: E731
		co = [khac("2026-10", 1), khac("2026-09", 0), khac("2026-10", 1, refresh=1), khac("2026-09", 0)]
		c("cột 1–27/9 để so cũng lấy từ khối đã nhớ, không đọc sổ cái riêng: có chứng từ mới thì đổi cùng lúc với cả tháng 9", co == [0, 0, 8, 8], co)
		bt("JV-THEM-2", "2026-10-26", ("1111", 1, 0), ("711", 0, 1))
		so_tk("711", "2026-10")
		giua = tien(bao_cao("2026-10"))
		so_tk("711", "2026-10", refresh=1)
		c("bấm Làm mới ở sổ chi tiết rồi quay ra: báo cáo cũng là số mới, hai nơi không ra hai số", (giua, tien(bao_cao("2026-10"))) == (1146.7, 1147.7), giua)
		cu, ten = bao_cao("2026-10"), "511 - Doanh thu bán bánh - HGC"
		frappe.db.sql("UPDATE `tabAccount` SET name = %s, account_name = %s WHERE name = %s", (ten, ten[:-6], TEN["511"]))
		frappe.db.sql("UPDATE `tabGL Entry` SET account = %s WHERE account = %s", (ten, TEN["511"]))
		moi = bao_cao("2026-10")
		c("kế toán đổi tên một tài khoản: báo cáo đúng ngay, không đợi hết hạn nhớ tạm", ket_qua(moi) == ket_qua(cu) and can_doi(moi) == can_doi(cu) and "Doanh thu bán bánh" in {a["name"] for a in moi["accounts"]},
			lech(ket_qua(moi), ket_qua(cu)))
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
	truoc, mo = s.truoc_ky(tu, den) if so == "prev" else (s.den(b), None)
	sai(d["balance"]["compare"]["opening"] == mo and d["income"]["books"] == (None if d["period"]["running"] else s.khoa_so(den)), "số ban đầu, đã khoá sổ chưa", ky, so, d["balance"]["compare"], mo, d["income"]["books"])
	for cot, dong in (("amount", s.den(den)), ("prev", truoc)):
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
	kieu = ("mỗi tài khoản một tờ sang 911", "một tờ thẳng sang 4212", "Period Closing Voucher", "một tờ có 911 cả hai bên", "mỗi tài khoản một tờ sang 4211")
	for hat in range(5):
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
		"balance": {"compare": {"date": H_NGAY, "has_data": H_CO, "opening": mot_trong(H_CHU, None)}, "no_opening": H_CO, "diff": H_SO, "year": {"from": H_NGAY, "profit": H_SO}, "sides": ds({"key": H_CHU, "amount": H_SO, "prev": H_SO0, "lines": ds({"key": H_CHU,
			"label": H_CHU, "hint": H_CHU, "amount": H_SO, "prev": H_SO0, "accounts": ds({"key": H_CHU0, "no": H_CHU, "name": H_CHU, "amount": H_SO, "prev": H_SO0, "?cash": H_CO})})})},
		"income": {"lines": ds({"key": H_CHU, "label": H_CHU, "op": H_CHU, "amount": H_SO, "prev": H_SO0, "?accounts": ds({**H_TK, "amount": H_SO, "prev": H_SO0})}),
			"full": mot_trong({"from": H_NGAY, "to": H_NGAY, "before_tax": H_SO}, None), "why": mot_trong(ds({"key": H_CHU, "effect": H_SO, "from": H_SO, "to": H_SO}), None),
			"missing": mot_trong({"month": H_CHU, "amount": H_SO, "accounts": ds({**H_TK, "amount": H_SO})}, None), "months": ds({"key": H_CHU, "revenue": H_SO, "before_tax": H_SO, "has_data": H_CO}), "closed": H_DEM, "books": mot_trong(H_CHU, None)},
		"accounts": ds({**H_TK, "group": H_CHU, "opening": H_SO0, "inc": H_SO, "dec": H_SO, "closing": H_SO, "?hint": H_CHU, "?cash": H_CO})},
	"tc.get_account": mot_trong(H_SO_TIEN, {"meta": {"today": H_NGAY, "first_day": H_NGAY0}, "period": H_KY, "account": {**H_TK, "kind": H_CHU, "side": H_CHU}, "sort": H_CHU, "opening": H_SO0, "inc": H_SO, "dec": H_SO,
		"closing": H_SO, "split": mot_trong({"receivable": H_SO, "receivable_count": H_DEM0, "payable": H_SO, "payable_count": H_DEM0, "party": H_CHU, "later": H_DEM0}, None), "closed": mot_trong({"count": H_DEM, "amount": H_SO}, None),
		"rows": H_DONG, "cut": H_CO}),
}


def hop_dong(c):
	print("K. Hợp đồng của mọi bản trả về")
	xau, dem = [ten for ten, d in DA_GOI if ten in HOP_DONG and not khop(HOP_DONG[ten], d)], {ten: sum(1 for t, _d in DA_GOI if t == ten) for ten in HOP_DONG}
	c(f"{dem}: đủ và chỉ những khoá đã hẹn, đúng kiểu, tròn tới xu, không -0.0", not xau and all(dem.values()), xau[:5])
	lo = soat_chu(("JV-LUONG", "JV-TRA-LUONG", "JV-TAM-UNG", "JV-MAT", "NV-"))
	c("không có diễn giải, người lập, tên tài khoản trên ERPNext, số tài khoản ngân hàng, họ tên và mã nhân viên, phiếu lương; tên khách, nhà cung cấp chỉ ở khoá customer, supplier", not lo, lo)
	sai = [x for ten, d in DA_GOI if ten == "tc.get_statements" for x in (*d["accounts"], *(y for s in d["balance"]["sides"] for z in s["lines"] for y in z["accounts"]))
		if x["name"] in ("Tiền mặt văn phòng", "Ngân hàng Thử C •••2211", "Tiền đang chuyển", "Phải thu của khách hàng") and x.get("cash", False) != (x["name"][:2] in ("Ti", "Ng"))]
	c("tài khoản nào là của mảng Dòng tiền thì có cash: true, kể cả tiền đang chuyển; tài khoản khác thì không", not sai, sai[:3])


if __name__ == "__main__":
	c = Check()
	frappe.session.user = XEM
	reset(only={*BANG, "BC Settings", "Ketoan Portal Settings", "Global Defaults"})
	with mot_lan():
		the_gioi()
	tai_khoan(c)
	ky_bao_cao(c)
	ket_chuyen(c)
	khoa_roi_go(c)
	bang_can_doi(c)
	kinh_doanh(c)
	chi_tiet(c)
	rieng_tu(c)
	quyen(c)
	ngau_nhien(c)
	hop_dong(c)
	c.done()

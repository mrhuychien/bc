"""Dòng tiền ở máy chủ: ba method của bc.api.dt và phần chia phiếu thu chi vào từng khoản (bc.api._tien), trên MariaDB.

Số kỳ vọng TÍNH TAY, ghi thẳng ở đây, đơn vị triệu đồng; sổ cái ngẫu nhiên thì so với SoCham, bản tính lại từng dòng viết riêng trong so_cai_fixture.py. Hôm nay
27/10/2026. Mọi tên đều bịa. Đọc sổ cái, kỳ báo cáo, tài khoản nào vào dòng nào: test_tc.py.

A chia một phiếu vào các khoản; B màn Dòng tiền; C trang của một khoản; D sổ thu chi của một tài khoản; E tiền của nhân viên không hiện riêng ở đâu; F khớp với Phải trả & quỹ;
G quyền, nhớ tạm, Làm mới; H sổ cái ngẫu nhiên; K hợp đồng của mọi bản trả về đã gọi trong cả bộ.
"""
import collections
import datetime
from fractions import Fraction

import so_cai_fixture as fx  # trước code của app
from so_cai_fixture import (AN, BANG, C, C2, CHAN, DA_GOI, H_CHU, H_CO, H_DEM, H_DONG, H_KHOAN, H_KY, H_NGAY, H_NGAY0, H_SO, H_SO0, H_SO_KY, H_SO_TIEN, H_TK, HOM_NAY, KHOA, LA, LA_MAT, M, TEN, TIEN, TK, XEM,
	SoCham, bt, danh_muc, dong_so, ds, ghi, goi, kh, khop, lech, loi_cua, mot_lan, mot_trong, nc, nv, soat_chu, tam, the_gioi_la, trieu)
from seed import Check, insert, reset, single

import frappe
from frappe import utils

from bc.api import _so_cai as sc, _tien, cn, dt

HDB, HDM, PHIEU = "Sales Invoice", "Purchase Invoice", "Payment Entry"
D = datetime.date
SO_TK = ("opening", "in", "out", "transfer", "closing")


# ═══════════════════════════════════════════════════════════════════════════
# Dựng dữ liệu
# ═══════════════════════════════════════════════════════════════════════════
def the_gioi():
	"""Sổ cái thử. Đầu tháng 10 còn 437 (tiền mặt 57, ngân hàng 380), vào 177, ra 161,5, 30 đang chuyển, hôm nay còn 422,5."""
	danh_muc()
	bt("JV-DAU", "2026-06-30", ("1111", 50, 0), ("1121", 300, 0), ("NHC", 10, 0), ("411", 0, 360), mo="Yes")
	ghi(PHIEU, "PT-1", "2026-09-05", ("1121", 80, 0), ("131", 0, 80, *kh(1)))
	ghi(PHIEU, "PC-1", "2026-09-10", ("331", 30, 0, *nc(1)), ("1121", 0, 30))
	bt("JV-GUI", "2026-09-20", ("1122", 60, 0), ("1121", 0, 60))
	bt("JV-LUONG-9", "2026-09-25", ("334", 20, 0), ("1121", 0, 20))
	ghi(PHIEU, "PT-2", "2026-09-28", ("1121", 40, 0), ("131", 0, 40, *kh(2)))
	ghi(PHIEU, "PC-3", "2026-10-01", ("331", 100, 0, *nc(1)), ("1121", 0, 100))
	bt("JV-NOP", "2026-10-02", ("1121", 45, 0), ("1111", 0, 45))
	ghi(PHIEU, "PT-4", "2026-10-05", ("1121", 120, 0), ("131", 0, 70, *kh(1)), ("131", 0, 50, *kh(2)))
	ghi(PHIEU, "PT-5", "2026-10-05", ("1111", 15, 0), ("131", 0, 15, *kh(1)))
	bt("JV-DAU-2", "2026-10-05", ("1112", 7, 0), ("411", 0, 7), mo="Yes")                      # số dư ban đầu nhập giữa kỳ: là số dư đầu kỳ, không phải tiền vào
	bt("JV-QC", "2026-10-06", ("6411", 20, 0), ("1331", 2, 0), ("1121", 0, 22))
	bt("JV-LUONG-10", "2026-10-08", ("334", 25, 0), ("1121", 0, 25))
	bt("JV-TAM-UNG", "2026-10-08", ("141", 4, 0, *nv(1)), ("1111", 0, 4))
	bt("JV-DANG", "2026-10-10", ("113", 30, 0), ("1122", 0, 30))                                # đã rời ngân hàng B, chưa tới nơi nhận
	ghi(PHIEU, "PC-6", "2026-10-12", ("331", 10, 0, *nc(2)), ("1111", 0, 10))
	bt("JV-LAI", "2026-10-15", ("1122", 9, 0), ("515", 0, 9))
	bt("JV-PHI", "2026-10-20", ("635", .5, 0), ("1121", 0, .5))
	ghi(PHIEU, "PT-8", "2026-10-27", ("1121", 33, 0), ("131", 0, 33, *kh(1)))
	# Không được tính vào đâu
	ghi(PHIEU, "PT-MAI", "2026-10-30", ("1121", 999, 0), ("131", 0, 999, *kh(1)))
	bt("JV-HUY", "2026-10-10", ("1121", 500, 0), ("511", 0, 500), huy=1)
	bt("JV-CTY", "2026-10-10", ("1111 - KHAC", 700, 0), cty=C2)
	bt("JV-KHO", "2026-10-11", ("632", 60, 0), ("156", 0, 60))


# ═══════════════════════════════════════════════════════════════════════════
# So sánh
# ═══════════════════════════════════════════════════════════════════════════
def man(ky="2026-10", so="prev", **k):
	return goi(dt.get_overview, ky, so, **k)


def khoan(k, chieu, ky="2026-10", tk=None, **o):
	return goi(dt.get_group, k, chieu, ky, tk, **o)


def so_tien(tk, ky="2026-10", **o):
	return goi(dt.get_account, tk, ky, **o)


def nhom(ds_):
	return {g["key"]: (trieu(g["amount"]), trieu(g["prev"])) for g in ds_}


def tung_tk(d):
	return {(a["no"] or a["name"]): tuple(trieu(a[k]) for k in SO_TK) for a in d["accounts"]}


def cot(d):
	return {(b["from"][5:], b["to"][5:]): (trieu(b["in"]), trieu(b["out"]), trieu(b["closing"])) for b in d["buckets"]["rows"]}


# ═══════════════════════════════════════════════════════════════════════════
# A. Chia một phiếu
# ═══════════════════════════════════════════════════════════════════════════
def chia(c):
	print("A. Chia một phiếu vào các khoản")
	cd = ("Shareholder", "CD-1")
	bang = {   # tên: (loại chứng từ, các dòng, {khoản tiền vào}, {khoản tiền ra})
		"khách trả": (PHIEU, [("1121", 100, 0), ("131", 0, 100, *kh(1))], {"customer": 100}, {}),
		"khách trả, ngân hàng giữ lại 1 tiền phí": (PHIEU, [("1121", 99, 0), ("635", 1, 0), ("131", 0, 100, *kh(1))], {"customer": 99}, {}),
		"trả nhà cung cấp, thêm phí chuyển": (PHIEU, [("331", 50, 0, *nc(1)), ("635", 1, 0), ("1121", 0, 51)], {}, {"supplier": 50, "finance": 1}),
		"văn phòng phẩm có thuế: thuế đi theo chi phí": ("", [("6427", 10, 0), ("1331", 1, 0), ("1111", 0, 11)], {}, {"admin": 11}),
		"trả nợ nhà cung cấp và quảng cáo có thuế trong một tờ: thuế là của quảng cáo": ("", [("331", 30, 0, *nc(1)), ("6411", 20, 0), ("1331", 2, 0), ("1121", 0, 52)], {}, {"supplier": 30, "selling": 22}),
		"hai chi phí một dòng thuế: thuế vào khoản lớn hơn": ("", [("6411", 20, 0), ("6427", 30, 0), ("1331", 5, 0), ("1121", 0, 55)], {}, {"selling": 20, "admin": 35}),
		"nộp thuế GTGT": ("", [("3331", 23, 0), ("1121", 0, 23)], {}, {"tax": 23}),
		"thuế GTGT được hoàn": ("", [("1121", 4, 0), ("1331", 0, 4)], {"tax": 4}, {}),
		"hoá đơn bán thu tiền ngay, kiêm xuất kho": (HDB, [("1111", 108, 0), ("511", 0, 100), ("3331", 0, 8), ("632", 60, 0), ("156", 0, 60)], {"customer": 108}, {}),
		"bán hàng thu tiền ngay ghi bằng bút toán, kiêm xuất kho: cả thuế đầu ra là của khách": ("", [("1111", 11, 0), ("511", 0, 10), ("3331", 0, 1), ("632", 6, 0), ("156", 0, 6)], {"customer": 11}, {}),
		"hoá đơn bán mới thu 40": (HDB, [("1111", 40, 0), ("131", 68, 0, *kh(1)), ("511", 0, 100), ("3331", 0, 8)], {"customer": 40}, {}),
		"hoá đơn trả hàng, trả lại tiền mặt": (HDB, [("5213", 10, 0), ("3331", .8, 0), ("1111", 0, 10.8)], {}, {"customer": 10.8}),
		"hoá đơn mua trả ngay": (HDM, [("156", 50, 0), ("1331", 5, 0), ("1121", 0, 55)], {}, {"supplier": 55}),
		"hoá đơn mua chi phí vận chuyển trả ngay: cả tờ là trả nhà cung cấp": (HDM, [("6411", 5, 0), ("1121", 0, 5)], {}, {"supplier": 5}),
		"trả lại tiền cho khách": (PHIEU, [("131", 7, 0, *kh(1)), ("1111", 0, 7)], {}, {"customer": 7}),
		"nhà cung cấp trả lại": (PHIEU, [("1121", 6, 0), ("331", 0, 6, *nc(1))], {"supplier": 6}, {}),
		"nộp tiền mặt vào ngân hàng": ("", [("1121", 30, 0), ("1111", 0, 30)], {"transfer": 30}, {"transfer": 30}),
		"tiền rời ngân hàng, đang chuyển": ("", [("113", 25, 0), ("1121", 0, 25)], {}, {"transfer": 25}),
		"tiền đang chuyển đã tới": ("", [("1122", 25, 0), ("113", 0, 25)], {"transfer": 25}, {}),
		"chuyển 40 mất phí 0,5": ("", [("1122", 40, 0), ("635", .5, 0), ("1121", 0, 40.5)], {"transfer": 40}, {"transfer": 40, "finance": .5}),
		"một tờ vừa thu của khách 20 vừa chuyển 10": ("", [("1111", 10, 0), ("1121", 20, 0), ("1122", 0, 10), ("131", 0, 20, *kh(1))], {"customer": 20, "transfer": 10}, {"transfer": 10}),
		"gửi có kỳ hạn": ("", [("1281", 200, 0), ("1121", 0, 200)], {}, {"invest": 200}),
		"rút tiền gửi kèm lãi": ("", [("1121", 205, 0), ("1281", 0, 200), ("515", 0, 5)], {"invest": 200, "finance": 5}, {}),
		"vay": ("", [("1121", 100, 0), ("341", 0, 100)], {"loan": 100}, {}),
		"trả gốc và lãi vay": ("", [("341", 10, 0), ("635", 2, 0), ("1121", 0, 12)], {}, {"loan": 10, "finance": 2}),
		"góp vốn": ("", [("1121", 60, 0), ("411", 0, 60)], {"capital": 60}, {}),
		"trả lại vốn góp": ("", [("411", 5, 0), ("1121", 0, 5)], {}, {"profit": 5}),
		"chia lãi": ("", [("4211", 9, 0), ("1121", 0, 9)], {}, {"profit": 9}),
		"cổ đông cho mượn, ghi trên phải trả khác": ("", [("1121", 15, 0), ("3388", 0, 15, *cd)], {"capital": 15}, {}),
		"nộp bảo hiểm": ("", [("3383", 8, 0), ("1121", 0, 8)], {}, {"insurance": 8}),
		"bảo hiểm trả lại": ("", [("1121", 3, 0), ("3383", 0, 3)], {"tax": 3}, {}),
		"đặt cọc": ("", [("244", 6, 0), ("1111", 0, 6)], {}, {"deposit": 6}),
		"nhận lại tiền cọc": ("", [("1111", 6, 0), ("244", 0, 6)], {"deposit": 6}, {}),
		"mua xe có thuế": ("", [("211", 70, 0), ("1331", 7, 0), ("1121", 0, 77)], {}, {"asset": 77}),
		"bán xe cũ": ("", [("1121", 12, 0), ("211", 0, 12)], {"asset": 12}, {}),
		"trả trước tiền thuê nhà": ("", [("242", 12, 0), ("1121", 0, 12)], {}, {"prepaid": 12}),
		"mua hàng không qua công nợ": ("", [("156", 8, 0), ("1111", 0, 8)], {}, {"supplier": 8}),
		"tiền phạt, chi lặt vặt": ("", [("811", 2, 0), ("LA", 1, 0), ("1111", 0, 3)], {}, {"other": 3}),
		"thu nhập khác, chi phí được hoàn lại": ("", [("1111", 5, 0), ("711", 0, 3), ("6427", 0, 2)], {"other": 5}, {}),
		"thu trên phải thu khác: có tên khách thì là của khách": ("", [("1121", 9, 0), ("1388", 0, 5, *kh(1)), ("1388", 0, 4)], {"customer": 5, "other": 4}, {}),
		"trả lương": ("", [("334", 30, 0), ("1121", 0, 30)], {}, {"wages": 30}),
		"lương trả thẳng vào chi phí nhân viên": ("", [("6421", 7, 0), ("1111", 0, 7)], {}, {"admin": 7}),
		"tạm ứng": ("", [("141", 3, 0, *nv(1)), ("1111", 0, 3)], {}, {"advance": 3}),
		"trả nhân viên tiền chi hộ, ghi trên 331": ("", [("331", 2, 0, *nv(1)), ("1111", 0, 2)], {}, {"advance": 2}),
		"nhân viên nộp lại tạm ứng, trả lại lương": ("", [("1111", 3, 0), ("141", 0, 1, *nv(1)), ("334", 0, 2, *nv(1))], {"advance": 3}, {}),
		"số dư ban đầu nhập bằng bút toán thường": ("", [("1111", 6, 0), ("TAM", 0, 6)], {"opening": 6}, {}),
		"chứng từ chỉ có dòng tiền": ("", [("1121", 9, 0)], {"other": 9}, {}),
		"ghi vào rồi ghi ra cùng một tài khoản": ("", [("1121", 4, 0), ("1121", 0, 4), ("6427", 1, 0), ("6427", 0, 1)], {"transfer": 4}, {"transfer": 4}),
	}
	rieng = {"trả lương", "lương trả thẳng vào chi phí nhân viên", "tạm ứng", "trả nhân viên tiền chi hộ, ghi trên 331", "nhân viên nộp lại tạm ứng, trả lại lương"}
	with tam(sach=True):
		for ten, (loai, dong, *_x) in bang.items():
			ghi(loai or "Journal Entry", ten, "2026-10-05", *dong)
		bt("số dư ban đầu", "2026-10-05", ("1121", 88, 0), ("411", 0, 88), mo="Yes")
		bt("không có dòng tiền", "2026-10-05", ("331", 5, 0, *nc(1)), ("711", 0, 5))
		accs = sc.accounts(C)
		vs = {v.voucher: v for v in _tien.vouchers(C, accs, [a.name for a in sc.cash_accounts(accs)], D(2026, 10, 1), HOM_NAY)}

		def gop(v, coming):
			ra = collections.defaultdict(float)
			for huong, k, *_y, tien in v.flows:
				if huong == coming:
					ra[k] += trieu(tien)
			return {k: round(x, 6) for k, x in ra.items()}
		co, dung = {ten: (gop(v, True), gop(v, False)) for ten, v in vs.items()}, {ten: x[2:] for ten, x in bang.items()}
		c(f"{len(bang)} kiểu phiếu viết tay: tiền vào, tiền ra từng khoản; số dư ban đầu và tờ không có dòng tiền thì không tính", co == dung, lech(co, dung))
		c("phiếu có dòng của nhân viên được đánh dấu, chỉ những phiếu đó", {ten for ten, v in vs.items() if v.private} == rieng, {ten for ten, v in vs.items() if v.private} ^ rieng)
		co = [(KHOA[a.name], ai, trieu(tien)) for _h, _k, a, _b, ai, tien in vs["trả nợ nhà cung cấp và quảng cáo có thuế trong một tờ: thuế là của quảng cáo"].flows]
		c("… phần thuế ghi vào tài khoản quảng cáo, của nhà cung cấp thì có tên", sorted(co) == [("331", "NCC-1", 30), ("6411", "", 2), ("6411", "", 20)], co)
	with tam(sach=True):   # lẻ một đồng: ba phần bằng nhau của 29.999.999 đồng
		bt("JV-LE", "2026-10-05", *[("331", 10, 0, *nc(i)) for i in (1, 2, 3)], ("1121", 0, 29.999999))
		bt("JV-HAI", "2026-10-06", ("1111", 0, 10), ("1121", 0, 20), ("331", 7, 0, *nc(1)), ("6411", 23, 0))
		x = [r["amount"] for r in khoan("supplier", "out", "2026-10-05_2026-10-05")["rows"]]
		c("chia lẻ thì phần dư do làm tròn vào khoản lớn nhất, cộng lại đúng từng xu", round(sum(x), 2) == 29_999_999 and sorted(x) == [9_999_999.66, 9_999_999.67, 9_999_999.67], x)
		co = {tk: {g["key"]: g["amount"] for g in so_tien(tk, "2026-10-06_2026-10-06")["out_groups"]} for tk in ("1111", "1121")}
		c("phiếu chi từ hai tài khoản: mỗi tài khoản nhận cùng tỷ lệ các khoản", co == {"1111": {"selling": 7_666_666.67, "supplier": 2_333_333.33}, "1121": {"selling": 15_333_333.33, "supplier": 4_666_666.67}}, co)
		bt("JV-BA", "2026-10-07", ("1111", 0, 10), ("1121", 0, 20), ("331", 10, 0, *nc(1)), ("6411", 10, 0), ("811", 10, 0))
		co = [round(sum(g["amount"] for g in so_tien(tk, "2026-10-07_2026-10-07")["out_groups"]), 2) for tk in ("1111", "1121")]
		c("… phần của một tài khoản chia ba cũng cộng lại đúng từng xu", co == [10 * M, 20 * M], co)


# ═══════════════════════════════════════════════════════════════════════════
# B. Màn Dòng tiền
# ═══════════════════════════════════════════════════════════════════════════
def tong_quan(c):
	print("B. Màn Dòng tiền")
	d = man()
	t = {k: trieu(v) for k, v in d["totals"].items() if k != "low"}
	c("đầu kỳ 437 + vào 177 − ra 161,5 − đang chuyển 30 = còn 422,5; tiền mặt 13, ngân hàng 409,5; đã chuyển qua lại 75", t == {"opening": 437, "in": 177, "out": 161.5, "transfer": -30, "moved": 75, "closing": 422.5,
		"cash": 13, "bank": 409.5, "prev_in": 80, "prev_out": 50}, t)
	dung = {"1121": (310, 153, 147.5, 45, 360.5), "1122": (60, 9, 0, -30, 39), "Ngân hàng Thử C •••2211": (10, 0, 0, 0, 10), "1112": (7, 0, 0, 0, 7), "1111": (50, 15, 14, -45, 6)}
	c("từng tài khoản, nhiều tiền đứng trước; một tài khoản không có số nào thì chỉ đếm", tung_tk(d) == dung and list(tung_tk(d)) == list(dung) and d["hidden_accounts"] == 1 and d["untyped"] == [], (tung_tk(d), d["hidden_accounts"]))
	c("… loại tài khoản", {a["no"]: a["kind"] for a in d["accounts"]} == {"1121": "bank", "1122": "bank", "": "bank", "1112": "cash", "1111": "cash"}, d["accounts"])
	vao, ra = nhom(d["in_groups"]), nhom(d["out_groups"])
	c("tiền vào: khách 168, lãi ngân hàng 9; so với 1–27/9 khách trả 80", vao == {"customer": (168, 80), "finance": (9, 0)} and list(vao) == ["customer", "finance"], vao)
	c("tiền ra lớn trước: nhà cung cấp 110, lương 25, quảng cáo gồm thuế 22, tạm ứng 4, phí 0,5", ra == {"supplier": (110, 30), "wages": (25, 20), "selling": (22, 0), "advance": (4, 0), "finance": (.5, 0)}
		and list(ra) == ["supplier", "wages", "selling", "advance", "finance"], ra)
	c("ngày ít tiền nhất: hết 01/10 còn 337", d["totals"]["low"] == {"date": "2026-10-01", "balance": 337 * M}, d["totals"]["low"])
	x = cot(d)
	dung = {("10-01", "10-01"): (0, 100, 337), ("10-02", "10-02"): (0, 0, 337), ("10-04", "10-04"): (0, 0, 337), ("10-05", "10-05"): (135, 0, 472), ("10-06", "10-06"): (0, 22, 450), ("10-08", "10-08"): (0, 29, 421),
		("10-10", "10-10"): (0, 0, 391), ("10-12", "10-12"): (0, 10, 381), ("10-15", "10-15"): (9, 0, 390), ("10-20", "10-20"): (0, .5, 389.5), ("10-27", "10-27"): (33, 0, 422.5)}
	c("27 cột từng ngày, ngày không có gì vẫn có cột", d["buckets"]["unit"] == "day" and len(x) == 27 and {k: x[k] for k in dung} == dung, lech({k: x.get(k) for k in dung}, dung))
	x, dung = cot(man("2026-q3")), {("07-01", "07-05"): (0, 0, 360), ("08-24", "08-30"): (0, 0, 360), ("08-31", "09-06"): (80, 0, 440), ("09-07", "09-13"): (0, 30, 410), ("09-14", "09-20"): (0, 0, 410),
		("09-21", "09-27"): (0, 20, 390), ("09-28", "09-30"): (40, 0, 430)}
	c("quý 3 dài 92 ngày: 14 cột theo tuần, từ thứ Hai, tuần đầu và tuần cuối cắt theo kỳ", len(x) == 14 and {k: x.get(k) for k in dung} == dung, lech({k: x.get(k) for k in dung}, dung))
	c("quý đang chạy mới 27 ngày: vẫn từng ngày", (man("2026-q4")["buckets"]["unit"], len(man("2026-q4")["buckets"]["rows"])) == ("day", 27))
	x = man("nam-2026")
	c("năm tài chính: cột theo tháng; số dư ban đầu nhập giữa năm nằm sẵn ở đầu kỳ", x["buckets"]["unit"] == "month" and trieu(x["totals"]["opening"]) == 367 and cot(x) == {("05-01", "05-31"): (0, 0, 367),
		("06-01", "06-30"): (0, 0, 367), ("07-01", "07-31"): (0, 0, 367), ("08-01", "08-31"): (0, 0, 367), ("09-01", "09-30"): (120, 50, 437), ("10-01", "10-27"): (177, 161.5, 422.5)}, (x["totals"], cot(x)))
	x = man("2026-09")
	c("tháng 9 là tháng đầu có phiếu, tháng 8 mới chỉ có số dư ban đầu: không so", (nhom(x["in_groups"]), nhom(x["out_groups"]), x["totals"]["prev_in"], trieu(x["totals"]["moved"])) == ({"customer": (120, None)},
		{"supplier": (30, None), "wages": (20, None)}, None, 60), x["totals"])
	x = man("2026-10-12_2026-10-20", "prev")
	c("từ ngày đến ngày: so với chín ngày liền trước; khoản kỳ này không có, kỳ trước có thì vẫn trả ra", nhom(x["out_groups"]) == {"supplier": (10, 0), "finance": (.5, 0), "wages": (0, 25), "selling": (0, 22), "advance": (0, 4)}
		and (x["compare"]["from"], x["compare"]["to"]) == ("2026-10-03", "2026-10-11"), nhom(x["out_groups"]))
	x = man(so="year")
	c("cùng kỳ năm trước chưa có sổ: không có số để so", (x["compare"]["has_data"], x["totals"]["prev_in"], x["totals"]["prev_out"], {g["prev"] for g in x["in_groups"] + x["out_groups"]}) == (False, None, None, {None}), x["compare"])
	with tam():
		insert("Account", name="1125 - Ngân hàng D - HGC", account_name="1125 - Ngân hàng D 0011223344556", company=C, is_group=0, root_type="Asset", account_type="", parent_account=TEN["112"], lft=998, rgt=998)
		insert("Account", name="1126 - Ngân hàng E - HGC", account_name="1126 - Ngân hàng E", company=C, is_group=0, root_type="Asset", account_type="", parent_account=TEN["112"], lft=999, rgt=999)
		bt("JV-CHUA-LOAI", "2026-10-21", ("1125 - Ngân hàng D - HGC", 42, 0), ("1121", 0, 42))
		bt("JV-CU", "2026-08-21", ("1126 - Ngân hàng E - HGC", 5, 0), ("1126 - Ngân hàng E - HGC", 0, 5))
		x = man()
		c("tài khoản 1125 chưa đặt loại Bank: không cộng vào đâu, nêu tên và số dư; 1126 cũng chưa đặt loại nhưng trống thì không nêu", ([(a["no"], a["name"], trieu(a["closing"])) for a in x["untyped"]], trieu(x["totals"]["closing"]),
			trieu(x["totals"]["transfer"])) == ([("1125", "Ngân hàng D •••4556", 42)], 380.5, -72), (x["untyped"], x["totals"]))
	with tam(sach=True):
		x = man()
		c("sổ cái trống: không lỗi, sáu tài khoản đều ẩn", (x["accounts"], x["hidden_accounts"], x["in_groups"], x["totals"]["low"], x["totals"]["closing"], x["meta"]["first_day"]) == ([], 6, [], None, 0, None), x["totals"])
		frappe.db.sql("DELETE FROM `tabAccount` WHERE account_type IN ('Cash', 'Bank')")
		x = man()
		c("chưa có tài khoản tiền nào: không lỗi", (x["accounts"], x["hidden_accounts"], x["totals"]["closing"]) == ([], 0, 0), x["totals"])


# ═══════════════════════════════════════════════════════════════════════════
# C. Trang của một khoản
# ═══════════════════════════════════════════════════════════════════════════
def trang_khoan(c):
	print("C. Trang của một khoản")
	def doc(d):
		return [(r.get("customer") or r.get("supplier") or r.get("name") or "nhân viên", trieu(r["amount"]), [(f"{int(t['date'][8:])}/{int(t['date'][5:7])}", t.get("voucher"), trieu(t["amount"])) for t in r["times"]], r["more"])
			for r in d["rows"]]
	d = khoan("customer", "in")
	c("khách trả: khách 1 ba lần 118, khách 2 một lần 50, lần mới trước", trieu(d["total"]) == 168 and doc(d) == [("Khách thử 01", 118, [("27/10", "PT-8", 33), ("5/10", "PT-5", 15), ("5/10", "PT-4", 70)], 0),
		("Khách thử 02", 50, [("5/10", "PT-4", 50)], 0)], doc(d))
	c("… mỗi lần có loại phiếu, vào tài khoản nào, và mã khách để mở trang công nợ", (d["rows"][0]["customer_id"], d["rows"][0]["times"][1]) == ("KH-1", {"date": "2026-10-05", "amount": 15 * M, "kind": "Phiếu thu",
		"voucher": "PT-5", "accounts": ["Tiền mặt văn phòng"]}) and d["group"] == {"key": "customer", "label": "Khách hàng trả", "dir": "in"} and d["account"] is None and d["more"] is None, d["rows"][0])
	d = khoan("supplier", "out")
	c("trả nhà cung cấp", doc(d) == [("Nhà cung cấp thử 01", 100, [("1/10", "PC-3", 100)], 0), ("Nhà cung cấp thử 02", 10, [("12/10", "PC-6", 10)], 0)] and d["rows"][0]["times"][0]["kind"] == "Phiếu chi", doc(d))
	d = khoan("selling", "out")
	c("chi phí thì gộp theo tài khoản đối ứng, gồm cả thuế", doc(d) == [("Chi phí bán hàng MT", 22, [("6/10", "JV-QC", 22)], 0)] and d["rows"][0]["no"] == "6411", doc(d))
	with tam(sach=True):
		ghi(HDB, "HD-NGAY", "2026-10-05", ("131", 108, 0, *kh(1)), ("131", 0, 108, *kh(1)), ("1111", 108, 0), ("511", 0, 100), ("3331", 0, 8), ("632", 60, 0), ("156", 0, 60))
		ghi(HDB, "HD-LE", "2026-10-06", ("1111", 54, 0), ("511", 0, 50), ("3331", 0, 4), ("632", 30, 0), ("156", 0, 30))
		ghi(HDM, "HM-NGAY", "2026-10-07", ("6411", 5, 0), ("1331", .5, 0), ("331", 5.5, 0, *nc(1)), ("331", 0, 5.5, *nc(1)), ("1121", 0, 5.5))
		co = doc(khoan("customer", "in")), doc(khoan("supplier", "out"))
		c("hoá đơn trả tiền ngay: tiền của người ghi trên hoá đơn, không ghi ai thì gộp vào tài khoản doanh thu", co == ([("Khách thử 01", 108, [("5/10", "HD-NGAY", 108)], 0), ("Doanh thu bán hàng", 54, [("6/10", "HD-LE", 54)], 0)],
			[("Nhà cung cấp thử 01", 5.5, [("7/10", "HM-NGAY", 5.5)], 0)]), co)
		bt("JV-CD", "2026-10-08", ("1121", 15, 0), ("3388", 0, 15, "Shareholder", "CD-1"))
		bt("JV-QUA", "2026-10-09", ("1111", 10, 0), ("1121", 20, 0), ("1122", 0, 10), ("131", 0, 20, *kh(2)))
		co = doc(khoan("capital", "in")), next(r["times"][0]["accounts"] for r in khoan("customer", "in")["rows"] if r.get("customer") == "Khách thử 02")
		c("cổ đông thì gộp theo tài khoản, không nêu ai; tờ vừa thu vừa chuyển thì chỉ nêu các tài khoản nhận tiền", co == ([("Phải trả khác", 15, [("8/10", "JV-CD", 15)], 0)], ["Tiền mặt văn phòng", "Ngân hàng Thử A •••4556"]), co)
	c("chỉ phần qua tiền mặt: khách 1 trả 15", (lambda x: (doc(x), x["account"]["no"]))(khoan("customer", "in", tk="1111")) == ([("Khách thử 01", 15, [("5/10", "PT-5", 15)], 0)], "1111"))
	with tam(sach=True):
		bt("JV-1", "2026-10-05", ("1121", 9, 0))
		for i in range(1, 9):
			ghi(PHIEU, f"PT-{i}", f"2026-10-0{i}", ("1121", i, 0), ("131", 0, i, *kh(1)))
			ghi(PHIEU, f"PK-{i}", f"2026-10-0{i}", ("1121", 10 + i, 0), ("131", 0, 10 + i, "Customer", f"KH-{i + 1}"))
		c("chứng từ không có dòng đối ứng: nói rõ là không rõ tài khoản đối ứng", doc(khoan("other", "in")) == [("Không rõ tài khoản đối ứng", 9, [("5/10", "JV-1", 9)], 0)], doc(khoan("other", "in")))
		goc = dt.MAX_PARTIES, dt.MAX_TIMES
		dt.MAX_PARTIES, dt.MAX_TIMES = 3, 2
		try:
			d = khoan("customer", "in")
		finally:
			dt.MAX_PARTIES, dt.MAX_TIMES = goc
		c("nhiều quá thì liệt kê ba khách lớn nhất, mỗi khách hai lần mới nhất, nói còn bao nhiêu, tổng vẫn đủ 152", [(x[0], x[1], len(x[2]), x[3]) for x in doc(d)] == [("Khách thử 01", 36, 2, 6), ("KH-9", 18, 1, 0),
			("Khách thử 08", 17, 1, 0)] and d["more"] == {"count": 6, "amount": 81 * M} and trieu(d["total"]) == 152, (doc(d), d["more"], d["total"]))
	sai = {(k, chieu): loi_cua(dt.get_group, k, chieu, "2026-10") for k, chieu in (("transfer", "in"), ("wages", "in"), ("customer", ""), ("customer", None), ("lạ", "out"), ("", "in"), (None, "out"))}
	sai.update({str(k): loi_cua(dt.get_group, k, "in", "2026-10") for k in (["customer"], {"customer": 1}, 5, True)})   # thân JSON gửi thẳng vào API
	c("khoản lạ, khoản không có ở chiều đó, chuyển nội bộ: không tìm thấy khoản này", set(sai.values()) == {("ValidationError", "Không tìm thấy khoản này.")}, sai)
	sai = [loi_cua(dt.get_group, "customer", "in", "2026-10", tk) for tk in ("131", "999")]
	c("tài khoản không phải tài khoản tiền, tài khoản không có", sai == [("ValidationError", "Đây không phải tài khoản tiền."), ("ValidationError", "Không tìm thấy tài khoản này.")], sai)


# ═══════════════════════════════════════════════════════════════════════════
# D. Sổ thu chi của một tài khoản
# ═══════════════════════════════════════════════════════════════════════════
def so_thu_chi(c):
	print("D. Sổ thu chi của một tài khoản")
	d = so_tien("1121")
	co = {k: trieu(d[k]) for k in ("opening", "in", "out", "transfer_in", "transfer_out", "closing")}
	c("ngân hàng A: đầu kỳ 310, vào 153, ra 147,5, nhận tiền mặt nộp vào 45, còn 360,5", co == {"opening": 310, "in": 153, "out": 147.5, "transfer_in": 45, "transfer_out": 0, "closing": 360.5}, co)
	c("… vào ra theo khoản, không kể tiền chuyển nội bộ", (nhom(d["in_groups"]), nhom(d["out_groups"])) == ({"customer": (153, None)}, {"supplier": (100, None), "wages": (25, None), "selling": (22, None), "finance": (.5, None)}),
		(d["in_groups"], d["out_groups"]))
	dung = [("27/10", "PT-8", 33, 0, 360.5), ("20/10", "JV-PHI", 0, .5, 327.5), ("8/10", "nhân viên", 0, 25, 328), ("6/10", "JV-QC", 0, 22, 353), ("5/10", "PT-4", 120, 0, 375), ("2/10", "JV-NOP", 45, 0, 255), ("1/10", "PC-3", 0, 100, 210)]
	c("từng dòng mới nhất trước, còn lại sau mỗi dòng", dong_so(d) == dung and not d["cut"], lech(dong_so(d), dung))
	r = {x["voucher"]: x for x in d["rows"] if "voucher" in x}
	c("… của ai, đối ứng gì; nộp tiền mặt đánh dấu là chuyển nội bộ", (r["PT-8"]["customer"], r["PT-4"]["customers"], [(x["customer"], trieu(x["amount"])) for x in r["PT-4"]["counter"]], r["PC-3"]["supplier"],
		[(x["no"], trieu(x["amount"])) for x in r["JV-QC"]["counter"]], r["JV-NOP"]["transfer"], r["JV-NOP"]["counter"], "transfer" in r["PT-8"]) == ("Khách thử 01", 2, [("Khách thử 01", 70), ("Khách thử 02", 50)],
		"Nhà cung cấp thử 01", [("6411", 20), ("1331", 2)], True, [{"no": "1111", "name": "Tiền mặt văn phòng", "amount": 45 * M, "cash": True}], False), r)
	c("… phiếu của một khách: tên đã ở đầu dòng, không nhắc lại ở dòng đối ứng", r["PT-8"]["counter"] == [{"no": "131", "name": "Phải thu của khách hàng", "amount": 33 * M}], r["PT-8"])
	vao, ra, lon = so_tien("1121", chieu="in"), so_tien("1121", chieu="out"), so_tien("1121", xep="big")
	c("chỉ tiền vào, chỉ tiền ra: số dư từng dòng vẫn là số dư thật lúc đó, các số tổng không đổi", dong_so(vao) == [x for x in dung if x[2]] and dong_so(ra) == [x for x in dung if x[3]]
		and all(x[k] == d[k] for x in (vao, ra) for k in ("in", "out", "closing")) and (vao["only"], ra["only"], d["only"]) == ("in", "out", ""), (dong_so(vao), dong_so(ra)))
	c("số lớn trước: không có số dư chạy", [(x[1], x[2] or x[3], x[4]) for x in dong_so(lon)] == [("PT-4", 120, None), ("PC-3", 100, None), ("JV-NOP", 45, None), ("PT-8", 33, None), ("nhân viên", 25, None), ("JV-QC", 22, None),
		("JV-PHI", .5, None)] and lon["sort"] == "big", dong_so(lon))
	d = so_tien("1112")
	c("quỹ mới nhập số dư ban đầu trong tháng: đầu kỳ 7, không có dòng nào", (trieu(d["opening"]), trieu(d["closing"]), d["rows"], d["account"]) == (7, 7, [], {"key": "1112", "no": "1112", "name": "Quỹ showroom", "kind": "cash",
		"side": "debit"}), d)
	d = so_tien(sc.accounts(C)[TEN["NHC"]].ma)
	c("tài khoản ngân hàng không có số hiệu: mở bằng mã băm, số tài khoản đã che", d["account"]["name"] == "Ngân hàng Thử C •••2211" and trieu(d["closing"]) == 10, d["account"])
	with tam():   # rút ra rồi nộp lại, phí đi kèm; phiếu chạm hai lần cùng một tài khoản
		bt("JV-CP", "2026-10-22", ("1122", 40, 0), ("635", .5, 0), ("1121", 0, 40.5))
		d, e = so_tien("1121", "2026-10-22_2026-10-22"), so_tien("1122", "2026-10-22_2026-10-22")
		c("chuyển khoản có phí: tài khoản đi mất 0,5 phí và chuyển 40, tài khoản đến nhận 40", (trieu(d["out"]), trieu(d["transfer_out"]), "transfer" in d["rows"][0], trieu(e["in"]), trieu(e["transfer_in"]), e["rows"][0]["transfer"])
			== (.5, 40, False, 0, 40, True), (d, e))
		ghi(PHIEU, "CT-1", "2026-10-23", ("1122", 40, 0), ("1121", 0, 40))
		co = [so_tien(tk, "2026-10-23_2026-10-23")["rows"][0]["kind"] for tk in ("1121", "1122")]
		c("Payment Entry chuyển giữa hai tài khoản: phiếu chuyển tiền", co == ["Phiếu chuyển tiền"] * 2, co)
	goc, sc.MAX_ROWS = sc.MAX_ROWS, 3
	try:
		it, ra = so_tien("1121"), so_tien("1121", chieu="out")
	finally:
		sc.MAX_ROWS = goc
	c("quá nhiều phiếu: ba dòng mới nhất, số cộng vẫn đủ; lọc tiền ra thì là ba dòng tiền ra mới nhất", it["cut"] and dong_so(it) == dung[:3] and trieu(it["out"]) == 147.5 and ra["cut"] and dong_so(ra) == [x for x in dung if x[3]][:3],
		(dong_so(it), dong_so(ra)))
	sai = [loi_cua(dt.get_account, tk) for tk in ("131", "113", "999", "1111 - KHAC", TEN["1121"], "", None)]
	lac, la = ("ValidationError", "Đây không phải tài khoản tiền."), ("ValidationError", "Không tìm thấy tài khoản này.")
	c("131 và tiền đang chuyển không phải tài khoản tiền; khoá lạ, tên trên ERPNext, tài khoản của công ty khác thì không tìm thấy", sai == [lac, lac, la, la, la, la, la], sai)


# ═══════════════════════════════════════════════════════════════════════════
# E. Tiền của nhân viên
# ═══════════════════════════════════════════════════════════════════════════
def rieng_tu(c):
	print("E. Tiền của nhân viên không hiện riêng ở đâu")
	d = khoan("wages", "out")
	c("trang Lương: chỉ có tổng của ngày, không số phiếu, không đếm số phiếu", d["rows"] == [{"staff": True, "amount": 25 * M, "times": [{"date": "2026-10-08", "amount": 25 * M}], "more": 0}], d["rows"])
	with tam(sach=True):
		insert("Account", name="3531 - Quỹ phúc lợi - HGC", account_name="3531 - Quỹ phúc lợi", company=C, is_group=0, root_type="Liability", account_type="", parent_account=TEN["NO"], lft=998, rgt=998)
		bt("JV-MAT-1", "2026-10-05", ("6427", 3, 0), ("141", 5, 0, *nv(1)), ("1121", 0, 8))
		bt("JV-MAT-2", "2026-10-05", ("334", 2, 0, *nv(2)), ("1121", 0, 2))
		bt("JV-THUONG", "2026-10-05", ("6427", 4, 0), ("1121", 0, 4))
		bt("JV-MAT-3", "2026-10-06", ("1121", 1, 0), ("141", 0, 1, *nv(1)), ("331", 0, 0, *nc(1)))
		d = khoan("admin", "out")
		c("phiếu lẫn chi phí thường với tạm ứng: phần chi phí của nó cũng chỉ hiện gộp theo ngày", [(r.get("name"), r.get("staff"), trieu(r["amount"]), [(t.get("voucher"), trieu(t["amount"])) for t in r["times"]]) for r in d["rows"]]
			== [("Chi phí dịch vụ mua ngoài", None, 4, [("JV-THUONG", 4)]), (None, True, 3, [(None, 3)])], d["rows"])
		bt("JV-MAT-4", "2026-10-04", ("6427", 6, 0), ("141", 1, 0, *nv(1)), ("1111", 0, 7))
		co = [(bool(r.get("staff")), trieu(r["amount"])) for r in khoan("admin", "out")["rows"]]
		c("… phần gộp ấy lớn nhất thì đứng đầu", co == [(True, 9), (False, 4)], co)
		bt("JV-MAT-353", "2026-10-04", ("3531 - Quỹ phúc lợi - HGC", 2, 0), ("1112", 0, 2))
		co = khoan("wages", "out", tk="1112")["rows"], so_tien("1112")["rows"]
		c("chi quỹ khen thưởng, phúc lợi: cũng chỉ gộp theo ngày", co == ([{"staff": True, "amount": 2 * M, "times": [{"date": "2026-10-04", "amount": 2 * M}], "more": 0}],
			[{"date": "2026-10-04", "inc": 0, "dec": 2 * M, "balance": -2 * M, "staff": True}]), co)
		co = dong_so(so_tien("1121"))
		c("sổ ngân hàng: mỗi ngày một dòng cộng, đứng dưới các phiếu khác của ngày đó", co == [("6/10", "nhân viên", 1, 0, -13), ("5/10", "JV-THUONG", 0, 4, -14), ("5/10", "nhân viên", 0, 10, -10)], co)
		c("màn chính: lương 4, tạm ứng 6, quản lý 13 là số của cả công ty", nhom(man()["out_groups"]) == {"admin": (13, None), "advance": (6, None), "wages": (4, None)}, man()["out_groups"])


# ═══════════════════════════════════════════════════════════════════════════
# F. Khớp với Phải trả & quỹ
# ═══════════════════════════════════════════════════════════════════════════
def khop_quy(c):
	print("F. Khớp với số dư quỹ ở màn Phải trả & quỹ")
	def hai_noi():
		a, b = cn.get_payables()["cash"], man()
		return sorted((r["account"], r["balance"]) for r in a["rows"]), sorted((x["name"], x["closing"]) for x in b["accounts"]), (a["total"], a["cash"], a["bank"]), tuple(b["totals"][k] for k in ("closing", "cash", "bank"))
	ten = {TK[k][0]: sc.accounts(C)[TEN[k]].ten for k in TIEN}  # Phải trả & quỹ giữ cả số hiệu trong tên
	a, b, ta, tb = hai_noi()
	c("cùng các tài khoản, cùng số dư, cùng tổng tiền mặt, ngân hàng", sorted((next(v for k, v in ten.items() if cn.mask_account(k) == x), y) for x, y in a) == b and ta == tb == (422.5 * M, 13 * M, 409.5 * M), (a, b, ta, tb))
	for loc, so_tk_tien, tong in (("Cash", 2, 13), ("Bank", 3, 409.5)):
		single("Ketoan Portal Settings", default_company=C, cash_bank_account_filter=loc)
		a, b, ta, tb = hai_noi()
		c(f"Kế toán chỉ tính tài khoản loại {loc}: hai màn cùng còn {so_tk_tien} tài khoản", len(a) == len(b) == so_tk_tien and ta == tb and tb[0] == tong * M, (a, b, ta, tb))
	single("Ketoan Portal Settings", default_company=C, cash_bank_account_filter="Cash and Bank")


# ═══════════════════════════════════════════════════════════════════════════
# G. Quyền, nhớ tạm
# ═══════════════════════════════════════════════════════════════════════════
def quyen(c):
	print("G. Quyền, nhớ tạm, Làm mới")
	single("BC Settings", cache_ttl=300)
	frappe.cache().store.clear()
	ham = {"màn": lambda: dt.get_overview("2026-10"), "khoản": lambda: dt.get_group("customer", "in", "2026-10"), "sổ": lambda: dt.get_account("1121", "2026-10")}
	try:
		for f in ham.values():
			f()
		frappe.session.user = LA_MAT
		chan = {loi_cua(f) for f in ham.values()} | {loi_cua(dt.get_account, "không có"), loi_cua(dt.get_group, "lạ", "in"), loi_cua(dt.get_overview, "rác")}
		c("người không có vai BC bị chặn trước khi tra tài khoản, xét kỳ, kể cả khi số đã nằm trong bộ nhớ tạm", chan == {CHAN}, chan)
		single("BC Settings", hidden_sections="dong-tien")
		frappe.session.user = XEM
		an = {loi_cua(f) for f in ham.values()}
		frappe.session.user = "Administrator"
		c("ẩn mảng Dòng tiền: người xem bị chặn cả ba method, quản trị vẫn xem", an == {AN} and not any(loi_cua(f) for f in ham.values()), an)
		single("BC Settings", hidden_sections="bao-cao-tai-chinh")
		frappe.session.user = XEM
		c("ẩn riêng Báo cáo tài chính: Dòng tiền vẫn mở được", not any(loi_cua(f) for f in ham.values()))
	finally:
		frappe.session.user = XEM
		single("BC Settings", hidden_sections="")
		frappe.cache().store.clear()
	with tam():
		mot, hai, khac = man(), man(), man(so="year")
		c("lần đầu đọc sổ cái, lần sau lấy bản đã nhớ; so kiểu khác thì đọc lại", [x["meta"]["cached"] for x in (mot, hai, khac)] == [False, True, False] and {**mot, "meta": 0} == {**hai, "meta": 0})
		ghi(PHIEU, "PT-THEM", "2026-10-26", ("1121", 1, 0), ("131", 0, 1, *kh(1)))
		so = lambda: (trieu(man()["totals"]["in"]), trieu(khoan("customer", "in")["total"]), trieu(so_tien("1121")["in"]))  # noqa: E731
		cu = so()
		moi = trieu(man(refresh="1")["totals"]["in"]), so()
		c("sổ cái thêm 1: màn chính còn số cũ cho tới khi bấm Làm mới, trang trong thấy ngay", (cu, moi) == ((177, 169, 154), (178, (178, 169, 154))), (cu, moi))
		for ten, lam in (("sổ của tài khoản", lambda: so_tien("1121", refresh="1")), ("trang của khoản", lambda: khoan("customer", "in", refresh=1))):
			frappe.cache().store.clear()
			for kieu in ("prev", "year"):
				man(so=kieu)
			ghi(PHIEU, f"PT-{ten}", "2026-10-26", ("1121", 1, 0), ("131", 0, 1, *kh(1)))
			truoc = [trieu(man(so=kieu)["totals"]["in"]) for kieu in ("prev", "year")]
			lam()
			sau = [trieu(man(so=kieu)["totals"]["in"]) for kieu in ("prev", "year")]
			c(f"bấm Làm mới ở {ten} rồi quay ra: màn chính cũng là số mới, cả hai kiểu so", sau == [x + 1 for x in truoc], (truoc, sau))
		utils.FAKE_TODAY = D(2026, 10, 30)
		try:
			c("sang ngày khác thì đọc lại sổ: phiếu ghi ngày 30/10 đã tới", trieu(man()["totals"]["in"]) == 177 + 3 + 999, man()["totals"])
		finally:
			utils.FAKE_TODAY = HOM_NAY
	single("BC Settings", cache_ttl=0)


# ═══════════════════════════════════════════════════════════════════════════
# H. Sổ cái ngẫu nhiên
# ═══════════════════════════════════════════════════════════════════════════
def gan(a, b):
	"""Máy chủ làm tròn từng xu, bản tính chậm giữ phân số: cộng nhiều phiếu thì lệch nhau vài xu."""
	return abs(a - b) <= .6


def phan(p, tk, chieu):
	"""Tỷ lệ của tài khoản tiền tk trong tiền vào (0), ra (1) của phiếu p; tk = None: cả phiếu."""
	tong = sum((p["vao"], p["ra"])[chieu].values())
	return 1 if tk is None else Fraction(p["tk"].get(tk, [0, 0])[chieu], tong) if tong else 0


def so_man(s, khoa, ky, so, sai):
	"""Màn Dòng tiền của một kỳ so với bản tính chậm; trả về (bản của app, các phiếu tính chậm)."""
	d = man(ky, so)
	tu, den, a, b = (D.fromisoformat(x) for x in (d["period"]["from"], d["period"]["to"], d["compare"]["from"], d["compare"]["to"]))
	phieu, sd, co = s.tien(tu, den), s.tai_khoan(tu, den), {khoa[x["key"]]: x for x in d["accounts"]}
	for k in TIEN:
		dau, no, co_ = sd.get(k, [0, 0, 0])
		dung = [dau, 0, 0, 0, dau + no - co_]
		for p in phieu.values():
			for i, dau_ in ((0, 1), (1, -1)):
				for (loai, *_x), v in (p["vao"], p["ra"])[i].items():
					dung[3 if loai == "transfer" else 1 + i] += v * phan(p, k, i) * (dau_ if loai == "transfer" else 1)
		x = [co[k][z] for z in SO_TK] if k in co else [0] * 5
		sai(all(gan(u, v) for u, v in zip(x, dung)), "từng tài khoản", ky, k, x, [float(v) for v in dung])
	for ten, i in (("in_groups", 0), ("out_groups", 1)):
		dung = collections.defaultdict(Fraction)
		for p in phieu.values():
			for (loai, *_x), v in (p["vao"], p["ra"])[i].items():
				if loai != "transfer":
					dung[loai] += v
		x = {g["key"]: g["amount"] for g in d[ten] if g["amount"]}
		sai(set(x) == {k for k, v in dung.items() if v} and all(gan(x[k], dung[k]) for k in x), "từng khoản", ky, ten, x, {k: float(v) for k, v in dung.items()})
		if d["compare"]["has_data"]:
			truoc = sum(v for p in s.tien(a, b).values() for (loai, *_x), v in (p["vao"], p["ra"])[i].items() if loai != "transfer")
			sai(gan(d["totals"][("prev_in", "prev_out")[i]], truoc) and gan(sum(g["prev"] for g in d[ten]), truoc), "kỳ để so", ky, so, ten, float(truoc))
	ngay, chay = collections.defaultdict(int), sum(sd.get(k, [0])[0] for k in TIEN)
	for (_l, _s, n), p in phieu.items():
		ngay[n] += sum(x[0] - x[1] for x in p["tk"].values())
	theo, du = {}, chay
	for n in sorted(ngay):
		du += ngay[n]
		theo[n] = du
	thap = min(theo.items(), key=lambda x: (x[1], x[0]), default=None)
	sai((d["totals"]["low"] and (d["totals"]["low"]["date"], round(d["totals"]["low"]["balance"]))) == (thap and (str(thap[0]), thap[1])), "ngày ít tiền nhất", ky, d["totals"]["low"], thap)
	sai(all(gan(x["closing"], chay + sum(v for n, v in ngay.items() if str(n) <= x["to"])) for x in d["buckets"]["rows"]), "các cột", ky)
	sai(gan(sum(x["in"] for x in d["buckets"]["rows"]), d["totals"]["in"]) and gan(sum(x["out"] for x in d["buckets"]["rows"]), d["totals"]["out"]), "cộng các cột", ky)
	return d, phieu


def so_khoan(phieu, accs, ma, g, i, ky, tk, sai):
	"""Trang của một khoản so với bản tính chậm."""
	x = khoan(g, ("in", "out")[i], ky, tk and ma[tk])
	dung, kin, lan = collections.defaultdict(Fraction), Fraction(0), collections.defaultdict(set)
	for kp, p in phieu.items():
		for (loai, doi, ai), v in (p["vao"], p["ra"])[i].items():
			v = v * phan(p, tk, i)
			if loai == g and v:
				if p["kin"]:
					kin += v
				else:
					o = ai or (accs[TEN[doi]].so + "|" + accs[TEN[doi]].ten if doi else "|Không rõ tài khoản đối ứng")
					dung[o] += v
					lan[o].add(kp)
	co = {r.get("customer_id") or r.get("supplier_id") or f"{r['no']}|{r['name']}": r for r in x["rows"] if not r.get("staff")}
	sai(set(co) == set(dung) and all(gan(co[o]["amount"], v) and len(co[o]["times"]) + co[o]["more"] == len(lan[o]) and gan(sum(t["amount"] for t in co[o]["times"]), v) for o, v in dung.items())
		and gan(sum(r["amount"] for r in x["rows"] if r.get("staff")), kin) and gan(x["total"], sum(dung.values()) + kin), "trang của khoản", ky, g, tk, {k: r["amount"] for k, r in co.items()}, {k: float(v) for k, v in dung.items()})


def so_so_tien(s, phieu, ma, tk, ky, sai):
	"""Sổ thu chi của một tài khoản tiền so với bản tính chậm: từng dòng, và các dòng đánh dấu chuyển nội bộ."""
	d = so_tien(ma[tk], ky)
	tu, den = D.fromisoformat(d["period"]["from"]), D.fromisoformat(d["period"]["to"])
	dung = s.so_chi_tiet(tk, tu, den)
	co = [(D.fromisoformat(r["date"]), None if r.get("staff") else r["voucher"], r["inc"], r["dec"]) for r in reversed(d["rows"])]
	sai(co == dung, "sổ", ky, tk, lech(co, dung))
	noi_bo = {(so, str(n)) for (_l, so, n), p in phieu.items() if any(p["tk"].get(tk, [0, 0])) and not p["kin"]
		and {k[0] for i in (0, 1) if p["tk"][tk][i] for k in (p["vao"], p["ra"])[i]} == {"transfer"}}
	sai({(r["voucher"], r["date"]) for r in d["rows"] if r.get("transfer")} == noi_bo, "đánh dấu chuyển nội bộ", ky, tk)
	vao = sum(v * phan(p, tk, 0) for p in phieu.values() for (loai, *_x), v in p["vao"].items() if loai != "transfer")
	sai(gan(d["in"], vao) and gan(sum(g["amount"] for g in d["in_groups"]), vao) and round(d["opening"] + d["in"] - d["out"] + d["transfer_in"] - d["transfer_out"] - d["closing"], 2) == 0, "các số tổng", ky, tk)


def ngau_nhien(c):
	print("H. Sổ cái ngẫu nhiên so với bản tính từng dòng")
	for hat in range(4, 8):
		the_gioi_la(hat)
		s, loi, dem = SoCham(), [], [0]

		def sai(dung, *x):
			dem[0] += 1
			if not dung:
				loi.append(x)
		accs = sc.accounts(C)
		khoa, ma = {a.ma: KHOA[a.name] for a in accs.values()}, {k: accs[TEN[k]].ma for k in LA}
		for ky, so in (("2026-10", "prev"), ("2025-12", "prev"), ("2026-q3", "year"), ("nam-2025", "prev"), ("2026-07-05_2026-09-11", "year")):
			d, phieu = so_man(s, khoa, ky, so, sai)
			for i, ten in enumerate(("in_groups", "out_groups")):
				for g in d[ten]:
					for tk in (None, *(TIEN[:3] if ky == "nam-2025" else ())):
						so_khoan(phieu, accs, ma, g["key"], i, ky, tk, sai)
			for tk in TIEN:
				so_so_tien(s, phieu, ma, tk, ky, sai)
		c(f"hạt {hat}: {len(s.dong)} dòng sổ cái, {dem[0]} phép so", not loi, loi[:3])


# ═══════════════════════════════════════════════════════════════════════════
# K. Hợp đồng
# ═══════════════════════════════════════════════════════════════════════════
H_LAN = {"date": H_NGAY, "amount": H_SO, "kind": H_CHU, "voucher": H_CHU, "accounts": ds(H_CHU)}
H_DAU = {"amount": H_SO, "times": ds(H_LAN), "more": H_DEM}
HOP_DONG = {
	"dt.get_overview": {"meta": {"cached": H_CO, "generated_at": H_CHU, "today": H_NGAY, "first_day": H_NGAY0}, "period": H_KY, "compare": H_SO_KY,
		"totals": {**{k: H_SO for k in ("opening", "in", "out", "transfer", "moved", "closing", "cash", "bank")}, "prev_in": H_SO0, "prev_out": H_SO0, "low": mot_trong({"date": H_NGAY, "balance": H_SO}, None)},
		"accounts": ds({**H_TK, "kind": H_CHU, **{k: H_SO for k in SO_TK}}), "hidden_accounts": H_DEM, "untyped": ds({**H_TK, "closing": H_SO}), "in_groups": H_KHOAN, "out_groups": H_KHOAN,
		"buckets": {"unit": H_CHU, "rows": ds({"from": H_NGAY, "to": H_NGAY, "in": H_SO, "out": H_SO, "closing": H_SO})}},
	"dt.get_group": {"meta": {"today": H_NGAY, "first_day": H_NGAY0}, "period": H_KY, "group": {"key": H_CHU, "label": H_CHU, "dir": H_CHU}, "account": mot_trong(H_TK, None), "total": H_SO,
		"rows": ds(mot_trong({"customer_id": H_CHU, "customer": H_CHU, **H_DAU}, {"supplier_id": H_CHU, "supplier": H_CHU, **H_DAU}, {"no": H_CHU, "name": H_CHU, **H_DAU},
			{"staff": H_CO, **H_DAU, "times": ds({"date": H_NGAY, "amount": H_SO})})), "more": mot_trong({"count": H_DEM, "amount": H_SO}, None)},
	"dt.get_account": H_SO_TIEN,
}


def hop_dong(c):
	print("K. Hợp đồng của mọi bản trả về")
	xau, dem = [ten for ten, d in DA_GOI if not khop(HOP_DONG[ten], d)], {ten: sum(1 for t, _d in DA_GOI if t == ten) for ten in HOP_DONG}
	c(f"{dem}: đủ và chỉ những khoá đã hẹn, đúng kiểu, tròn tới xu, không -0.0", not xau and all(dem.values()), xau[:5])
	c("cột lớn: đầu kỳ + vào − ra + chuyển = cuối kỳ ở mọi màn, từng tài khoản và tổng", all(round(x["opening"] + x["in"] - x["out"] + x["transfer"] - x["closing"], 2) == 0 for ten, d in DA_GOI if ten == "dt.get_overview"
		for x in (d["totals"], *d["accounts"])))
	lo = soat_chu(("JV-LUONG", "JV-TAM-UNG", "JV-MAT"))
	c("không có diễn giải, người lập, tên tài khoản trên ERPNext, số tài khoản ngân hàng, họ tên và mã nhân viên, phiếu lương; tên khách, nhà cung cấp chỉ ở khoá customer, supplier", not lo, lo)


if __name__ == "__main__":
	c = Check()
	frappe.session.user = XEM
	reset(only={*BANG, "BC Settings", "Ketoan Portal Settings", "Global Defaults", "Payment Ledger Entry"})  # bảng cuối: màn Phải trả & quỹ
	with mot_lan():
		the_gioi()
	chia(c)
	tong_quan(c)
	trang_khoan(c)
	so_thu_chi(c)
	rieng_tu(c)
	khop_quy(c)
	quyen(c)
	ngau_nhien(c)
	hop_dong(c)
	c.done()

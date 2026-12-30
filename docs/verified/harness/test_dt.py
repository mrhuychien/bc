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
from so_cai_fixture import (AN, BANG, C, C2, CHAN, DA_GOI, H_CHU, H_CO, H_DEM, H_KHOAN, H_KY, H_NGAY, H_NGAY0, H_SO, H_SO0, H_SO_KY, H_SO_TIEN, H_TK, HOM_NAY, KHOA, LA, LA_MAT, M, QUY, TEN, TIEN, TK, XEM,
	SoCham, bt, danh_muc, dong_so, ds, ghi, goi, kh, khop, lech, loi_cua, mot_lan, mot_trong, nc, nv, soat_chu, tam, the_gioi_la, trieu)
from seed import Check, insert, reset, single

import frappe
from frappe import utils

from bc.api import _so_cai as sc, _tien, cn, dt, tc

HDB, HDM, PHIEU = "Sales Invoice", "Purchase Invoice", "Payment Entry"
TY_GIA = "Exchange Rate Revaluation"   # loại bút toán ERPNext tự ghi khi đánh giá lại số dư ngoại tệ
D = datetime.date
SO_TK = ("opening", "in", "out", "transfer", "closing")


# ═══════════════════════════════════════════════════════════════════════════
# Dựng dữ liệu
# ═══════════════════════════════════════════════════════════════════════════
def the_gioi():
	"""Sổ cái thử. Đầu tháng 10 còn 437 (tiền mặt 57, ngân hàng 380), vào 177, ra 161,5, hôm nay còn 452,5, trong đó 30 đang chuyển."""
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
	bang = {   # tên: (loại chứng từ, các dòng, {khoản tiền vào}, {khoản tiền ra}); không có hai cột cuối: ghi vào rồi ghi ra hết, không phải tiền vào hay ra
		"khách trả": (PHIEU, [("1121", 100, 0), ("131", 0, 100, *kh(1))], {"customer": 100}, {}),
		"khách trả, ngân hàng giữ lại 1 tiền phí": (PHIEU, [("1121", 99, 0), ("635", 1, 0), ("131", 0, 100, *kh(1))], {"customer": 99}, {}),
		"trả nhà cung cấp, thêm phí chuyển": (PHIEU, [("331", 50, 0, *nc(1)), ("635", 1, 0), ("1121", 0, 51)], {}, {"supplier": 50, "finance": 1}),
		"văn phòng phẩm có thuế: thuế đi theo chi phí": ("", [("6427", 10, 0), ("1331", 1, 0), ("1111", 0, 11)], {}, {"admin": 11}),
		"trả nợ nhà cung cấp và quảng cáo có thuế trong một tờ: thuế là của quảng cáo": ("", [("331", 30, 0, *nc(1)), ("6411", 20, 0), ("1331", 2, 0), ("1121", 0, 52)], {}, {"supplier": 30, "selling": 22}),
		"hai chi phí, một dòng thuế 10% của cả hai: chia theo tỷ lệ": ("", [("6411", 20, 0), ("6427", 30, 0), ("1331", 5, 0), ("1121", 0, 55)], {}, {"selling": 22, "admin": 33}),
		"hai chi phí, dòng thuế đúng 10% của khoản đứng trước: khoản sau tuy gần hơn vẫn không gánh": ("", [("6427", 100, 0), ("6411", 95, 0), ("1331", 10, 0), ("1121", 0, 205)], {}, {"admin": 110, "selling": 95}),
		"… thuế suất 8% cũng thế": ("", [("6427", 100, 0), ("6411", 95, 0), ("1331", 8, 0), ("1121", 0, 203)], {}, {"admin": 108, "selling": 95}),
		"hai chi phí bằng nhau, một dòng thuế: của khoản gõ ngay trước nó": ("", [("6427", 10, 0), ("6411", 10, 0), ("1331", 1, 0), ("1121", 0, 21)], {}, {"admin": 10, "selling": 11}),
		"… khoản gõ trước nó thì hơn khoản gõ sau, dù khoản sau gần hơn": ("", [("6427", 10, 0), ("635", .02, 0), ("1331", 1, 0), ("6411", 10, 0), ("1121", 0, 21.02)], {}, {"admin": 11, "selling": 10, "finance": .02}),
		"chi phí 10 đã có thuế 1, thêm một dòng thuế 0,9: là của nợ nhà cung cấp": ("", [("6427", 10, 0), ("1331", 1, 0), ("1331", .9, 0), ("331", 50, 0, *nc(1)), ("1121", 0, 61.9)], {}, {"admin": 11, "supplier": 50.9}),
		"trả nợ nhà cung cấp 100, mua chi phí 125 thuế 8%: thuế cũng bằng 10% của khoản nợ mà vẫn là của chi phí": ("", [("6427", 125, 0), ("331", 100, 0, *nc(1)), ("1331", 10, 0), ("1121", 0, 235)], {}, {"admin": 135, "supplier": 100}),
		"hai chi phí hai thuế suất 8% và 10%, thuế gộp một dòng: chia theo tỷ lệ": ("", [("6411", 100, 0), ("6427", 50, 0), ("1331", 13, 0), ("1121", 0, 163)], {}, {"selling": 108.666667, "admin": 54.333333}),
		"hai chi phí cùng số tiền, mỗi khoản một dòng thuế gõ ở cuối": ("", [("6411", 10, 0), ("6427", 10, 0), ("1331", 1, 0), ("1331", 1, 0), ("1121", 0, 22)], {}, {"selling": 11, "admin": 11}),
		"gõ từng cặp nợ có: phần tiền hàng, rồi phần thuế": ("", [("6427", 50, 0), ("1121", 0, 50), ("1331", 5, 0), ("1121", 0, 5)], {}, {"admin": 55}),
		"ba tài khoản tiền, tờ lệch một đồng": ("", [("1122", 5.738145, 0), ("1111", 3.607375, 0), ("1111", 0, 4.239967), ("1121", 0, 5.105554)], {"transfer": 9.34552}, {"transfer": 9.34552, "other": .000001}),
		"hai tài khoản tiền đều vừa vào vừa ra: chuyển được 53, phần 32 còn lại vào rồi ra cùng một tài khoản": ("", [("1111", 3, 0), ("1121", 82, 0), ("1111", 0, 50), ("1121", 0, 35)], {"transfer": 53}, {"transfer": 53}),
		"nộp thuế GTGT": ("", [("3331", 23, 0), ("1121", 0, 23)], {}, {"tax": 23}),
		"nộp thuế GTGT, phí chuyển 22 nghìn: không phải phí ngân hàng 23 triệu": ("", [("3331", 23, 0), ("635", .022, 0), ("1121", 0, 23.022)], {}, {"tax": 23, "finance": .022}),
		"nộp thuế GTGT 3 và trả tiền quảng cáo 100: đủ lớn để gánh thuế ấy, nhưng thuế đầu ra không phải của chi phí": ("", [("3331", 3, 0), ("6411", 100, 0), ("1121", 0, 103)], {}, {"tax": 3, "selling": 100}),
		"thu tiền bán hàng 100 vào quỹ, nộp thuế 10 và trả quảng cáo 50 qua ngân hàng: thuế ấy không phải của doanh thu ghi bên có": ("", [("1121", 0, 60), ("1111", 100, 0), ("511", 0, 100), ("3331", 10, 0), ("6411", 50, 0)],
			{"customer": 100}, {"tax": 10, "selling": 50}),
		"khấu trừ thuế đầu vào 10, nộp nốt 23 và trả phí 1, từ hai tài khoản": ("", [("3331", 33, 0), ("635", 1, 0), ("1331", 0, 10), ("1121", 0, 20), ("1111", 0, 4)], {}, {"tax": 23, "finance": 1}),
		"nộp thuế GTGT và trả nhà cung cấp trong một tờ": ("", [("3331", 23, 0), ("331", 50, 0, *nc(1)), ("1121", 0, 73)], {}, {"tax": 23, "supplier": 50}),
		"nộp hai loại thuế": ("", [("3331", 23, 0), ("3334", 10, 0), ("1121", 0, 33)], {}, {"tax": 33}),
		"nộp thuế TNDN và trả lại tiền hàng cho khách trong một tờ: chỉ thuế GTGT mới đi theo tiền hàng": ("", [("3334", .5, 0), ("5213", 5, 0), ("1121", 0, 5.5)], {}, {"tax": .5, "customer": 5}),
		"trả nhà cung cấp, thuế đầu vào ghi riêng, phí chuyển nhỏ: phí không gánh nổi thuế ấy": ("", [("331", 50, 0, *nc(1)), ("1331", 5, 0), ("635", .022, 0), ("1121", 0, 55.022)], {}, {"supplier": 55, "finance": .022}),
		"phí ngân hàng có thuế": ("", [("635", .02, 0), ("1331", .002, 0), ("1121", 0, .022)], {}, {"finance": .022}),
		"bán lẻ có thuế, tiền lẻ vào thu nhập khác": ("", [("1111", 10.802, 0), ("511", 0, 10), ("3331", 0, .8), ("711", 0, .002)], {"customer": 10.8, "other": .002}, {}),
		"trả lại hàng có thuế, thêm phí nhỏ": ("", [("5213", 10, 0), ("3331", .8, 0), ("6427", .011, 0), ("1121", 0, 10.811)], {}, {"customer": 10.8, "admin": .011}),
		"thanh lý có thuế, không qua doanh thu": ("", [("1121", 11, 0), ("711", 0, 10), ("3331", 0, 1)], {"other": 11}, {}),
		"trả lại tiền khách đặt trước, có thuế": ("", [("131", 10, 0, *kh(1)), ("3331", .8, 0), ("1121", 0, 10.8)], {}, {"customer": 10.8}),
		"bán hàng 100 có thuế 10, thu khác 100 không thuế: thuế đầu ra của doanh thu trước": ("", [("1111", 210, 0), ("511", 0, 100), ("711", 0, 100), ("3331", 0, 10)], {"customer": 110, "other": 100}, {}),
		"bán hàng và thanh lý trong một tờ: thuế của món nào theo món ấy": ("", [("1121", 108, 0), ("511", 0, 100), ("3331", 0, 8), ("1121", 22, 0), ("711", 0, 20), ("3331", 0, 2)], {"customer": 108, "other": 22}, {}),
		"trả lại hàng 5 và nộp thuế GTGT 23: hàng 5 không sinh ra 23 tiền thuế": ("", [("5213", 5, 0), ("3331", 23, 0), ("1121", 0, 28)], {}, {"customer": 5, "tax": 23}),
		"thuế GTGT được hoàn": ("", [("1121", 4, 0), ("1331", 0, 4)], {"tax": 4}, {}),
		"được hoàn thuế GTGT 10 cùng lần với khoản thu khác 100: đúng 10% nhưng thuế đầu vào không phải của thu nhập": ("", [("1121", 110, 0), ("711", 0, 100), ("1331", 0, 10)], {"other": 100, "tax": 10}, {}),
		"hoá đơn bán thu tiền ngay, kiêm xuất kho": (HDB, [("1111", 108, 0), ("511", 0, 100), ("3331", 0, 8), ("632", 60, 0), ("156", 0, 60)], {"customer": 108}, {}),
		"bán hàng thu tiền ngay ghi bằng bút toán, kiêm xuất kho: cả thuế đầu ra là của khách": ("", [("1111", 11, 0), ("511", 0, 10), ("3331", 0, 1), ("632", 6, 0), ("156", 0, 6)], {"customer": 11}, {}),
		"bán hàng ghi bằng bút toán, mới thu 5, kiêm xuất kho: hàng xuất kho không phải đối ứng của tiền": ("", [("1111", 5, 0), ("131", 6, 0, *kh(1)), ("511", 0, 10), ("3331", 0, 1), ("632", 6, 0), ("156", 0, 6)],
			{"customer": 5}, {}),
		"hoá đơn bán mới thu 40": (HDB, [("1111", 40, 0), ("131", 68, 0, *kh(1)), ("511", 0, 100), ("3331", 0, 8)], {"customer": 40}, {}),
		"hoá đơn trả hàng, trả lại tiền mặt": (HDB, [("5213", 10, 0), ("3331", .8, 0), ("1111", 0, 10.8)], {}, {"customer": 10.8}),
		"hoá đơn mua trả ngay": (HDM, [("156", 50, 0), ("1331", 5, 0), ("1121", 0, 55)], {}, {"supplier": 55}),
		"hoá đơn mua chi phí vận chuyển trả ngay: cả tờ là trả nhà cung cấp": (HDM, [("6411", 5, 0), ("1121", 0, 5)], {}, {"supplier": 5}),
		"bán lẻ, khách đưa 500, thối lại 68": (HDB, [("1111", 500, 0), ("1111", 0, 68), ("511", 0, 400), ("3331", 0, 32)], {"customer": 432}, {}),
		"trả nhà cung cấp, giữ lại thuế 5": (PHIEU, [("331", 100, 0, *nc(1)), ("1121", 0, 100), ("1121", 5, 0), ("3334", 0, 5)], {}, {"supplier": 95}),
		"trả lại tiền cho khách": (PHIEU, [("131", 7, 0, *kh(1)), ("1111", 0, 7)], {}, {"customer": 7}),
		"nhà cung cấp trả lại": (PHIEU, [("1121", 6, 0), ("331", 0, 6, *nc(1))], {"supplier": 6}, {}),
		"nộp tiền mặt vào ngân hàng": ("", [("1121", 30, 0), ("1111", 0, 30)], {"transfer": 30}, {"transfer": 30}),
		"tiền rời ngân hàng, đang chuyển": ("", [("113", 25, 0), ("1121", 0, 25)], {"transfer": 25}, {"transfer": 25}),
		"tiền đang chuyển đã tới": ("", [("1122", 25, 0), ("113", 0, 25)], {"transfer": 25}, {"transfer": 25}),
		"khách trả, tiền còn đang chuyển": ("", [("113", 60, 0), ("131", 0, 60, *kh(1))], {"customer": 60}, {}),
		"chuyển 40 mất phí 0,5": ("", [("1122", 40, 0), ("635", .5, 0), ("1121", 0, 40.5)], {"transfer": 40}, {"transfer": 40, "finance": .5}),
		"một tờ vừa thu của khách 20 vừa chuyển 10": ("", [("1111", 10, 0), ("1121", 20, 0), ("1122", 0, 10), ("131", 0, 20, *kh(1))], {"customer": 20, "transfer": 10}, {"transfer": 10}),
		"thu của hai khách vào quỹ, nộp ngay 80 vào ngân hàng": ("", [("1111", 100, 0), ("131", 0, 60, *kh(1)), ("131", 0, 40, *kh(2)), ("1121", 80, 0), ("1111", 0, 80)], {"customer": 100, "transfer": 80}, {"transfer": 80}),
		"nhận của khách rồi trả nhà cung cấp, cùng một ngân hàng": ("", [("1121", 100, 0), ("131", 0, 100, *kh(1)), ("331", 100, 0, *nc(1)), ("1121", 0, 100)], {"customer": 100}, {"supplier": 100}),
		"thu của khách 60, trả nhà cung cấp 60, chuyển 40, một tờ: quỹ vào 100, ngân hàng ra 100": ("", [("1111", 100, 0), ("331", 60, 0, *nc(1)), ("131", 0, 60, *kh(1)), ("1121", 0, 100)],
			{"customer": 60, "transfer": 40}, {"supplier": 60, "transfer": 40}),
		"… cùng những dòng ấy mà gõ chuyển 100 trước, trừ nợ qua lại 60 sau": ("", [("1111", 100, 0), ("1121", 0, 100), ("331", 60, 0, *nc(1)), ("131", 0, 60, *kh(1))], {"transfer": 100}, {"transfer": 100}),
		"ngân hàng ghi vào rồi ghi ra 50, chung tờ với một khoản thu khác 10 vào quỹ": ("", [("1121", 50, 0), ("1121", 0, 50), ("1111", 10, 0), ("711", 0, 10)], {"other": 10}, {}),
		"khách trả 20 tiền mặt, thu khác 30 chuyển khoản": ("", [("1111", 20, 0), ("1121", 30, 0), ("131", 0, 20, *kh(1)), ("711", 0, 30)], {"customer": 20, "other": 30}, {}),
		"hai lượt chuyển trong một tờ": ("", [("1121", 30, 0), ("1122", 10, 0), ("1111", 0, 30), ("NHC", 0, 10)], {"transfer": 40}, {"transfer": 40}),
		"mua chịu rồi trả ngay trong một tờ: là trả nhà cung cấp": ("", [("6427", 50, 0), ("1331", 5, 0), ("331", 0, 55, *nc(1)), ("331", 55, 0, *nc(1)), ("1121", 0, 55)], {}, {"supplier": 55}),
		"mua chịu rồi trả ngay, gõ hết các dòng nợ rồi mới tới các dòng có": ("", [("6427", 50, 0), ("1331", 5, 0), ("331", 55, 0, *nc(1)), ("331", 0, 55, *nc(1)), ("1121", 0, 55)], {}, {"supplier": 55}),
		"mua chịu 20 của một nhà cung cấp, trả 30 cho nhà cung cấp khác": ("", [("6427", 20, 0), ("331", 30, 0, *nc(1)), ("331", 0, 20, *nc(2)), ("1121", 0, 30)], {}, {"supplier": 30}),
		"mua chịu 40, phân bổ 5, trả quảng cáo 12 từ hai tài khoản, gõ hết các dòng nợ rồi mới tới các dòng có": ("", [("156", 40, 0), ("6427", 5, 0), ("6411", 12, 0), ("331", 0, 40, *nc(1)), ("242", 0, 5), ("1121", 0, 8), ("1111", 0, 4)],
			{}, {"selling": 12}),
		"bán thanh lý chịu 50, thu của khách khác 30 vào hai tài khoản": ("", [("131", 50, 0, *kh(1)), ("1121", 20, 0), ("1111", 10, 0), ("711", 0, 50), ("131", 0, 30, *kh(2))], {"customer": 30}, {}),
		"chi phí 100 trả ngay 40, còn nợ 60": ("", [("6427", 100, 0), ("331", 0, 60, *nc(1)), ("1121", 0, 40)], {}, {"admin": 40}),
		"tính lương, trừ bảo hiểm, trả lương": ("", [("6421", 100, 0), ("334", 0, 100), ("334", 10.5, 0), ("3383", 0, 10.5), ("334", 89.5, 0), ("1121", 0, 89.5)], {}, {"wages": 89.5}),
		"tính lương, trừ bảo hiểm, trả lương, gõ hết các dòng nợ rồi mới tới các dòng có": ("", [("6421", 100, 0), ("334", 100, 0), ("334", 0, 100), ("3383", 0, 10.5), ("1121", 0, 89.5)], {}, {"wages": 89.5}),
		"trả lương 50 trừ tạm ứng 5, kèm chi phí 10": ("", [("334", 50, 0), ("6427", 10, 0), ("141", 0, 5, *nv(1)), ("1121", 0, 55)], {}, {"wages": 45, "admin": 10}),
		"siêu thị trả, trừ 5 tiền phí; chung tờ có khoản thu khác 2": ("", [("1121", 97, 0), ("6411", 5, 0), ("131", 0, 100, *kh(1)), ("711", 0, 2)], {"customer": 95, "other": 2}, {}),
		"vay mới 500, trả nợ cũ 300": ("", [("1121", 500, 0), ("341", 0, 500), ("341", 300, 0), ("1121", 0, 300)], {"loan": 500}, {"loan": 300}),
		"đảo nợ: vay 500, ngân hàng thu ngay nợ cũ 300, còn 200 về tài khoản, chung tờ với lãi tiền gửi 1": ("", [("1121", 201, 0), ("341", 300, 0), ("341", 0, 500), ("515", 0, 1)], {"loan": 200, "finance": 1}, {}),
		"chuyển 50 giữa hai ngân hàng, chung tờ với 20 mua chịu": ("", [("1122", 50, 0), ("6427", 20, 0), ("1121", 0, 50), ("331", 0, 20, *nc(1))], {"transfer": 50}, {"transfer": 50}),
		"chuyển 50 giữa hai ngân hàng, chung tờ với hai chi phí mua chịu của một nhà cung cấp": ("", [("1122", 50, 0), ("6427", 20, 0), ("6411", 4, 0), ("1121", 0, 50), ("331", 0, 24, *nc(1))], {"transfer": 50}, {"transfer": 50}),
		"rút 150 từ một ngân hàng về quỹ 50 và sang ngân hàng khác 100, chung tờ với 30 mua chịu": ("", [("1122", 100, 0), ("1111", 50, 0), ("6427", 30, 0), ("1121", 0, 150), ("331", 0, 30, *nc(1))],
			{"transfer": 150}, {"transfer": 150}),
		"nhà cung cấp trả lại 30 và 20, trả ba chi phí 60, 35 và 5": ("", [("1122", 50, 0), ("6427", 60, 0), ("6411", 35, 0), ("811", 5, 0), ("331", 0, 30, *nc(1)), ("331", 0, 20, *nc(2)), ("1121", 0, 100)],
			{"supplier": 50}, {"admin": 60, "selling": 35, "other": 5}),
		"khách trả 40 và 20, trả nhà cung cấp 40 và chi phí 5, cùng một ngân hàng": ("", [("1121", 60, 0), ("331", 40, 0, *nc(1)), ("6427", 5, 0), ("131", 0, 40, *kh(1)), ("131", 0, 20, *kh(2)), ("1121", 0, 45)],
			{"customer": 60}, {"supplier": 40, "admin": 5}),
		"chuyển 10 và 9, chi 21, ra từ hai tài khoản 30 và 10": ("", [("1121", 10, 0), ("1122", 9, 0), ("1111", 0, 30), ("NHC", 0, 10), ("6427", 21, 0)], {"transfer": 19}, {"transfer": 19, "admin": 21}),
		"bốn tài khoản tiền, không rõ cái nào sang cái nào": ("", [("1111", 10, 0), ("1121", 20, 0), ("1122", 0, 12), ("NHC", 0, 18)], {"transfer": 30}, {"transfer": 30}),
		"đánh giá lại số dư ngoại tệ, tăng 5": ("", [("1122", 255, 0), ("1122", 0, 250), ("515", 0, 5)], {"finance": 5}, {}),
		"đánh giá lại số dư ngoại tệ, giảm 5": ("", [("1122", 245, 0), ("1122", 0, 250), ("635", 5, 0)], {}, {"finance": 5}),
		"ERPNext đánh giá lại hai tài khoản ngân hàng và nợ của một khách, chênh để ở 413": (TY_GIA, [("1122", 255, 0), ("1122", 0, 250), ("1121", 28, 0), ("1121", 0, 30), ("131", 11, 0, *kh(1)), ("131", 0, 10, *kh(1)), ("413", 0, 4)],
			{"fx": 5}, {"fx": 2}),
		"ERPNext đánh giá lại, lỗ tỷ giá: chưa có đồng nào ra, không phải lãi vay, phí ngân hàng": (TY_GIA, [("1122", 248, 0), ("1122", 0, 250), ("635", 2, 0)], {}, {"fx": 2}),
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
		"tạm ứng, không ghi tên ai": ("", [("141", 4, 0), ("1121", 0, 4)], {}, {"advance": 4}),
		"trả nhân viên tiền chi hộ, ghi trên 331": ("", [("331", 2, 0, *nv(1)), ("1111", 0, 2)], {}, {"advance": 2}),
		"nhân viên nộp lại tạm ứng, trả lại lương": ("", [("1111", 3, 0), ("141", 0, 1, *nv(1)), ("334", 0, 2, *nv(1))], {"advance": 3}, {}),
		"số dư ban đầu nhập bằng bút toán thường": ("", [("1111", 6, 0), ("TAM", 0, 6)], {"opening": 6}, {}),
		"chứng từ chỉ có dòng tiền": ("", [("1121", 9, 0)], {"other": 9}, {}),
		"tờ tổng hợp cả tháng, gõ xong việc này mới tới việc khác: bán chịu, khách trả, mua chịu, trả nợ, khấu trừ rồi nộp thuế, chi phí có thuế": ("", [("131", 5000, 0, *kh(1)), ("511", 0, 4629.63), ("3331", 0, 370.37),
			("1121", 4000, 0), ("131", 0, 4000, *kh(1)), ("156", 3000, 0), ("1331", 300, 0), ("331", 0, 3300, *nc(1)), ("331", 2500, 0, *nc(1)), ("1121", 0, 2500), ("3331", 300, 0), ("1331", 0, 300),
			("3331", 70.37, 0), ("1121", 0, 70.37), ("6427", 50, 0), ("1331", 5, 0), ("1121", 0, 55)], {"customer": 4000}, {"supplier": 2500, "tax": 70.37, "admin": 55}),
		"trả lại khách 300 rồi nộp thuế GTGT 23, mỗi việc một cặp dòng: 23 không đúng thuế suất nào của 300": ("", [("131", 300, 0, *kh(2)), ("1121", 0, 300), ("3331", 23, 0), ("1121", 0, 23)], {}, {"customer": 300, "tax": 23}),
		"trả lại khách 300 rồi trả nốt 10% thuế, mỗi phần một cặp dòng: thuế ấy là của khách": ("", [("131", 300, 0, *kh(2)), ("1121", 0, 300), ("3331", 30, 0), ("1121", 0, 30)], {}, {"customer": 330}),
		"khấu trừ thuế 10, không dính tiền, chung tờ với trả lại khách 100 và chi phí 100: thuế ấy không phải của khách": ("", [("3331", 10, 0), ("1331", 0, 10), ("131", 100, 0, *kh(1)), ("6427", 100, 0), ("1121", 0, 200)],
			{}, {"customer": 100, "admin": 100}),
		"thu của hai khách 25 và 15 vào quỹ, trả hai chi phí 30 và 10 từ ngân hàng, gõ hết nợ rồi mới tới có: đồng nào cũng có dòng của nó": ("", [("1111", 40, 0), ("6427", 30, 0), ("811", 10, 0), ("131", 0, 25, *kh(1)), ("131", 0, 15, *kh(2)),
			("1121", 0, 40)], {"customer": 40}, {"admin": 30, "other": 10}),
		"được hoàn thuế 34, chung tờ với xuất kho": ("", [("1121", 34, 0), ("1331", 0, 34), ("632", 383.9, 0), ("156", 0, 383.9)], {"tax": 34}, {}),
		"mua chịu, hai lượt tiền đang chuyển về, khấu trừ thuế (không dính tiền), nộp bảo hiểm": ("", [("156", 362.275, 0), ("1331", 36.2275, 0), ("331", 0, 398.5025, *nc(1)), ("1121", 24, 0), ("113", 0, 24),
			("1121", 225.717771, 0), ("113", 0, 225.717771), ("3331", 43.102677, 0), ("1331", 0, 43.102677), ("3383", 41.778, 0), ("1121", 0, 41.778)], {"transfer": 249.717771}, {"transfer": 249.717771, "insurance": 41.778}),
		"nhập khẩu: ghi nhận thuế, nộp thuế, mua chịu, trả nhà cung cấp": ("", [("156", 100, 0), ("3334", 0, 100), ("1331", 110, 0), ("3331", 0, 110), ("3334", 100, 0), ("3331", 110, 0), ("1121", 0, 210),
			("156", 1000, 0), ("331", 0, 1000, *nc(1)), ("331", 1000, 0, *nc(1)), ("1122", 0, 1000)], {}, {"tax": 210, "supplier": 1000}),
		"rút 600 về quỹ, ghi nhận lương, trừ bảo hiểm và thuế, trả lương 576,75, gõ hết nợ rồi mới tới có": ("", [("1111", 600, 0), ("6421", 200, 0), ("6411", 150, 0), ("627", 300, 0), ("6421", 47, 0), ("6411", 35.25, 0),
			("627", 70.5, 0), ("334", 73.25, 0), ("334", 576.75, 0), ("1121", 0, 600), ("334", 0, 650), ("3383", 0, 221), ("3334", 0, 5), ("1111", 0, 576.75)], {"transfer": 600}, {"transfer": 600, "wages": 576.75}),
		"rút đúng 90 về quỹ rồi trả lương 90, ghi nhận lương, bảo hiểm cả hai phần, gõ hết nợ rồi mới tới có": ("", [("1111", 90, 0), ("6421", 100, 0), ("6421", 21.5, 0), ("334", 10, 0), ("334", 90, 0), ("1121", 0, 90),
			("334", 0, 100), ("3383", 0, 31.5), ("1111", 0, 90)], {"transfer": 90}, {"transfer": 90, "wages": 90}),
		"trả lương 80, trừ bảo hiểm 8,4, thêm chi phí 10, gõ hết nợ rồi mới tới có: chưa ghi nhận lương nên bảo hiểm trừ vào lương": ("", [("334", 88.4, 0), ("6427", 10, 0), ("1111", 0, 90), ("3383", 0, 8.4)], {}, {"wages": 80, "admin": 10}),
		"rút 100 về quỹ, trả lương 80, trừ bảo hiểm 8,4, gõ hết nợ rồi mới tới có": ("", [("1111", 100, 0), ("334", 80, 0), ("334", 8.4, 0), ("1121", 0, 100), ("1111", 0, 80), ("3383", 0, 8.4)],
			{"transfer": 100}, {"transfer": 100, "wages": 80}),
		"chuyển tiền, chung tờ với chi phí 1 còn nợ, gõ hết nợ rồi mới tới có": ("", [("1121", 232.6, 0), ("6427", 1, 0), ("1111", 0, 232.6), ("3388", 0, 1)], {"transfer": 232.6}, {"transfer": 232.6}),
		"chuyển 40 giữa hai ngân hàng, thu của khách cũng 40 vào quỹ": ("", [("1121", 40, 0), ("1111", 40, 0), ("1122", 0, 40), ("131", 0, 40, *kh(1))], {"transfer": 40, "customer": 40}, {"transfer": 40}),
		"rút tiền về quỹ rồi trả lương hết, ERPNext gộp hai dòng của quỹ làm một": ("", [("1111", 100, 100), ("1121", 0, 100), ("334", 100, 0)], {"transfer": 100}, {"transfer": 100, "wages": 100}),
		"mua chịu rồi trả ngay, ERPNext gộp hai dòng của nhà cung cấp làm một": ("", [("6427", 50, 0), ("1331", 5, 0), ("331", 55, 55, *nc(1)), ("1121", 0, 55)], {}, {"supplier": 55}),
		"thu của khách 20 rồi trả lại khách 20, mua chi phí 5, ERPNext gộp dòng": ("", [("1121", 20, 25), ("131", 20, 20, *kh(1)), ("6427", 5, 0)], {"customer": 20}, {"customer": 20, "admin": 5}),
		"mua hàng nhập khẩu chịu 1000, trả thẳng 100 thuế GTGT: đúng 10% nhưng tiền hàng chưa trả đồng nào": ("", [("156", 1000, 0), ("331", 0, 1000, *nc(1)), ("1331", 100, 0), ("1121", 0, 100)], {}, {"tax": 100}),
		"bán chịu 1000, thuế 80 một cặp dòng riêng, rồi nộp 80 tiền thuế: không phải trả lại cho khách": ("", [("131", 1000, 0, *kh(1)), ("511", 0, 1000), ("131", 80, 0, *kh(1)), ("3331", 0, 80), ("3331", 80, 0), ("1121", 0, 80)],
			{}, {"tax": 80}),
		"chuyển 50 giữa hai ngân hàng, chung tờ với 50 mua chịu, gõ hết nợ rồi mới tới có": ("", [("1122", 50, 0), ("6427", 50, 0), ("1121", 0, 50), ("331", 0, 50, *nc(1))], {"transfer": 50}, {"transfer": 50}),
		"khách trả 40 vào ngân hàng, rút 40 ở ngân hàng khác về hai chỗ 30 và 10, chi 5, gõ hết nợ rồi mới tới có": ("", [("1121", 40, 0), ("1111", 30, 0), ("NHC", 10, 0), ("6427", 5, 0), ("131", 0, 40, *kh(1)), ("1122", 0, 40), ("113", 0, 5)],
			{"customer": 40, "transfer": 40}, {"transfer": 40, "admin": 5}),
		"đối trừ 10 với khách cũng là nhà cung cấp, chung tờ với hai chi phí 5 và 3, gõ hết nợ rồi mới tới có": ("", [("331", 10, 0, *nc(1)), ("6427", 5, 0), ("6411", 3, 0), ("131", 0, 10, *kh(1)), ("1121", 0, 8)], {}, {"admin": 5, "selling": 3}),
		"chuyển nợ 12 từ khách này sang khách kia, chung tờ với hai chi phí 5 và 3, gõ hết nợ rồi mới tới có": ("", [("131", 12, 0, *kh(1)), ("6427", 5, 0), ("6411", 3, 0), ("131", 0, 12, *kh(2)), ("1121", 0, 8)], {}, {"admin": 5, "selling": 3}),
		"chi khác 20, đặt cọc 138, trừ bảo hiểm 22,5 vào lương, gõ hết nợ rồi mới tới có": ("", [("811", 20, 0), ("244", 138, 0), ("334", 22.5, 0), ("1111", 0, 20), ("1111", 0, 138), ("3383", 0, 22.5)], {}, {"other": 20, "deposit": 138}),
		"ghi vào rồi ghi ra cùng một tài khoản": ("", [("1121", 4, 0), ("1121", 0, 4), ("6427", 1, 0), ("6427", 0, 1)]),
		"nộp tiền vào ngân hàng rồi huỷ ngay trong ngày, sổ cái giữ cả hai lượt ghi": ("", [("1121", 30, 0), ("1111", 0, 30), ("1121", 0, 30), ("1111", 30, 0)]),
		"phiếu thu huỷ ngay trong ngày, sổ cái giữ cả hai lượt ghi": (PHIEU, [("1121", 30, 0), ("131", 0, 30, *kh(1)), ("1121", 0, 30), ("131", 30, 0, *kh(1))]),
	}
	# Một tờ ghi cả chuỗi việc nối nhau, số tiền bằng nhau vì là một món: gõ lần lượt từng việc, gõ hết nợ rồi mới tới có, hay để ERPNext gộp các dòng cùng tài khoản thì cũng một kết quả
	chuoi = {"bán chịu 110, khách trả tiền mặt, nộp ngân hàng": ([("131", 110, 0, *kh(1)), ("511", 0, 100), ("3331", 0, 10), ("1111", 110, 0), ("131", 0, 110, *kh(1)), ("1121", 110, 0), ("1111", 0, 110)], {"customer": 110, "transfer": 110}, {"transfer": 110}),
		"mua chịu 110, rút tiền mặt, trả nhà cung cấp": ([("156", 100, 0), ("1331", 10, 0), ("331", 0, 110, *nc(1)), ("1111", 110, 0), ("1121", 0, 110), ("331", 110, 0, *nc(1)), ("1111", 0, 110)], {"transfer": 110}, {"transfer": 110, "supplier": 110}),
		"xuất công cụ 60 ra dùng dần, rút tiền mặt, đặt cọc": ([("242", 60, 0), ("156", 0, 60), ("1111", 60, 0), ("1121", 0, 60), ("244", 60, 0), ("1111", 0, 60)], {"transfer": 60}, {"transfer": 60, "deposit": 60}),
		"ghi nhận lương thời vụ 60, rút tiền mặt, trả lương": ([("627", 60, 0), ("334", 0, 60), ("1111", 60, 0), ("1121", 0, 60), ("334", 60, 0), ("1111", 0, 60)], {"transfer": 60}, {"transfer": 60, "wages": 60})}
	for ten, (dong, *kq) in chuoi.items():
		gop_dong = {}
		for tk, no, co_, *ai in dong:
			x = gop_dong.setdefault((tk, *ai), [0, 0])
			x[0], x[1] = x[0] + no, x[1] + co_
		bang.update({f"{ten}, gõ lần lượt": ("", dong, *kq), f"{ten}, gõ hết nợ rồi mới tới có": ("", sorted(dong, key=lambda d: not d[1]), *kq), f"{ten}, ERPNext gộp dòng": ("", [(k[0], *x, *k[1:]) for k, x in gop_dong.items()], *kq)})
	rieng = {x for x in bang if x.startswith(("ghi nhận lương thời vụ 60", "chi khác 20, đặt cọc 138"))} | {"tính lương, trừ bảo hiểm, trả lương", "tính lương, trừ bảo hiểm, trả lương, gõ hết các dòng nợ rồi mới tới các dòng có", "trả lương 50 trừ tạm ứng 5, kèm chi phí 10", "trả lương", "lương trả thẳng vào chi phí nhân viên", "tạm ứng", "tạm ứng, không ghi tên ai", "trả nhân viên tiền chi hộ, ghi trên 331", "nhân viên nộp lại tạm ứng, trả lại lương",
		"rút 600 về quỹ, ghi nhận lương, trừ bảo hiểm và thuế, trả lương 576,75, gõ hết nợ rồi mới tới có", "rút 100 về quỹ, trả lương 80, trừ bảo hiểm 8,4, gõ hết nợ rồi mới tới có",
		"rút đúng 90 về quỹ rồi trả lương 90, ghi nhận lương, bảo hiểm cả hai phần, gõ hết nợ rồi mới tới có", "trả lương 80, trừ bảo hiểm 8,4, thêm chi phí 10, gõ hết nợ rồi mới tới có: chưa ghi nhận lương nên bảo hiểm trừ vào lương",
		"rút tiền về quỹ rồi trả lương hết, ERPNext gộp hai dòng của quỹ làm một"}
	with tam(sach=True):
		for ten, (loai, dong, *_x) in bang.items():
			ghi("Journal Entry" if loai in ("", TY_GIA) else loai, ten, "2026-10-05", *dong, voucher_subtype=loai)
		bt("số dư ban đầu", "2026-10-05", ("1121", 88, 0), ("411", 0, 88), mo="Yes")
		bt("không có dòng tiền", "2026-10-05", ("331", 5, 0, *nc(1)), ("711", 0, 5))
		accs = sc.accounts(C)
		vs = {v.voucher: v for v in _tien.vouchers(C, accs, [a.name for a in sc.cash_accounts(accs)], D(2026, 10, 1), HOM_NAY)}

		def gop(v, coming, cua=None):
			ra = collections.defaultdict(float)
			for tk, huong, k, *_y, tien in v.flows:
				if huong == coming and cua in (None, KHOA[tk]):
					ra[k] += trieu(tien)
			return {k: round(x, 6) for k, x in ra.items()}
		co, dung = {ten: (gop(v, True), gop(v, False)) for ten, v in vs.items()}, {ten: x[2:] for ten, x in bang.items() if x[2:]}
		c(f"{len(bang)} kiểu phiếu viết tay: tiền vào, tiền ra từng khoản; số dư ban đầu và tờ không có dòng tiền thì không tính", co == dung, lech(co, dung))
		c("phiếu có dòng của nhân viên được đánh dấu, chỉ những phiếu đó", {ten for ten, v in vs.items() if v.private} == rieng, {ten for ten, v in vs.items() if v.private} ^ rieng)
		doi = lambda ten: sorted((KHOA[tk], KHOA[a.name], ai, trieu(tien)) for tk, _h, _k, a, _b, ai, tien in vs[ten].flows)  # noqa: E731  (tài khoản tiền, đối ứng, của ai, số tiền)
		co = doi("trả nợ nhà cung cấp và quảng cáo có thuế trong một tờ: thuế là của quảng cáo")
		c("… phần thuế ghi vào tài khoản quảng cáo, của nhà cung cấp thì có tên", co == [("1121", "331", "NCC-1", 30), ("1121", "6411", "", 22)], co)
		co = {ten: {tk: (gop(vs[ten], True, tk), gop(vs[ten], False, tk)) for tk in ("1111", "1121", "1122", "NHC") if gop(vs[ten], True, tk) or gop(vs[ten], False, tk)} for ten in (
			"thu của hai khách vào quỹ, nộp ngay 80 vào ngân hàng", "nhận của khách rồi trả nhà cung cấp, cùng một ngân hàng", "khách trả 20 tiền mặt, thu khác 30 chuyển khoản", "một tờ vừa thu của khách 20 vừa chuyển 10")}
		c("… từng tài khoản tiền: tiền của ai vào đâu thì ghi ở đó, số trùng nhau thì là của nhau", list(co.values()) == [{"1111": ({"customer": 100}, {"transfer": 80}), "1121": ({"transfer": 80}, {})},
			{"1121": ({"customer": 100}, {"supplier": 100})}, {"1111": ({"customer": 20}, {}), "1121": ({"other": 30}, {})}, {"1111": ({"transfer": 10}, {}), "1121": ({"customer": 20}, {}), "1122": ({}, {"transfer": 10})}], co)
		co = doi("hai lượt chuyển trong một tờ")
		c("… chuyển từ đâu tới đâu", co == [("1111", "1121", "", 30), ("1121", "1111", "", 30), ("1122", "NHC", "", 10), ("NHC", "1122", "", 10)], co)
		co = doi("chuyển 10 và 9, chi 21, ra từ hai tài khoản 30 và 10")
		c("… số nào bằng nhau thì ghép trước: 10 vào ngân hàng là 10 ra ở tài khoản kia", co == [("1111", "1122", "", 9), ("1111", "6427", "", 21), ("1121", "NHC", "", 10), ("1122", "1111", "", 9), ("NHC", "1121", "", 10)], co)
		co = doi("bốn tài khoản tiền, không rõ cái nào sang cái nào")
		c("… không rõ thì số lớn trước, và hai đầu của mỗi lượt chuyển khớp nhau", co == [("1111", "1122", "", 10), ("1121", "1122", "", 2), ("1121", "NHC", "", 18), ("1122", "1111", "", 10), ("1122", "1121", "", 2), ("NHC", "1121", "", 18)], co)
		co = doi("khách trả 40 vào ngân hàng, rút 40 ở ngân hàng khác về hai chỗ 30 và 10, chi 5, gõ hết nợ rồi mới tới có")
		c("… chỉ một dòng ghi có 40 thì 40 vào ngân hàng là của khách, hai phần kia là tiền rút về", co == [("1111", "1122", "", 30), ("1121", "131", "KH-1", 40), ("1122", "1111", "", 30), ("1122", "NHC", "", 10), ("113", "6427", "", 5), ("NHC", "1122", "", 10)], co)
		co = doi("mua chịu rồi trả ngay trong một tờ: là trả nhà cung cấp")
		c("… ghi nợ rồi trả ngay: đối ứng là khoản nợ vừa trả, có tên nhà cung cấp", co == [("1121", "331", "NCC-1", 55)], co)
		co = doi("ERPNext đánh giá lại hai tài khoản ngân hàng và nợ của một khách, chênh để ở 413")
		c("… đánh giá lại số dư: mỗi tài khoản chỉ phần chênh của nó, tăng 5 và giảm 2, đối ứng tài khoản chênh lệch tỷ giá", co == [("1121", "413", "", 2), ("1122", "413", "", 5)], co)
	don = [(ten, x) for ten, x in bang.items() if not x[0] and x[2:] and abs(sum(d[1] - d[2] for d in x[1])) < 1e-9]
	con = lambda dong: any(abs(sum(d[1] - d[2] for d in dong if (d[0], *d[3:]) == k)) > 1e-9 for k in {(d[0], *d[3:]) for d in dong})  # noqa: E731  hai việc ngược nhau thì cả tờ không còn gì
	cap = [(a, b) for i, a in enumerate(don) for b in (don * 2)[i + 1:i + 9] if con([*a[1][1], *b[1][1]])]
	with tam(sach=True):   # hai việc gõ lần lượt trong một tờ thì bằng hai tờ; huỷ tờ ấy ở ngày khác (sổ cái bất biến) thì ngược lại đúng từng khoản
		for i, (a, b) in enumerate(cap):
			bt(f"JV-{i}", "2026-10-05", *a[1][1], *b[1][1])
		vs = {v.voucher: v for v in _tien.vouchers(C, accs, [a.name for a in sc.cash_accounts(accs)], D(2026, 10, 1), HOM_NAY)}
		cong = lambda i, j: {k: round(cap[i][0][1][j].get(k, 0) + cap[i][1][1][j].get(k, 0), 4) for k in {**cap[i][0][1][j], **cap[i][1][1][j]}}  # noqa: E731
		sai = [(cap[i][0][0], cap[i][1][0], co, dung) for i in range(len(cap)) for co, dung in [([{k: round(x, 4) for k, x in gop(vs[f"JV-{i}"], h).items()} for h in (True, False)], [cong(i, 2), cong(i, 3)])] if co != dung]
		c(f"{len(don)} việc, ghép {len(cap)} cặp, mỗi cặp gõ lần lượt vào một bút toán: từng khoản bằng hai việc cộng lại", len(cap) > 500 and not sai, sai[:3])
	with tam(sach=True):   # nút Reverse Journal Entry, hay huỷ ở ngày khác khi site bật sổ cái bất biến: đúng các khoản ấy, chiều ngược lại
		nguoc = [ten for ten, x in bang.items() if not x[0] and x[2:]]
		for i, ten in enumerate(nguoc):
			bt(f"JV-{i}", "2026-10-05", *bang[ten][1])
			bt(f"NGUOC-{i}", "2026-10-06", *[(tk, co_, no, *ai) for tk, no, co_, *ai in bang[ten][1]])
		vs = {v.voucher: v for v in _tien.vouchers(C, accs, [a.name for a in sc.cash_accounts(accs)], D(2026, 10, 1), HOM_NAY)}
		xem = lambda so, dao_: sorted((KHOA[tk], coming != dao_, KHOA[a.name] if a else "", *ai, trieu(tien)) for tk, coming, _k, a, *ai, tien in vs[so].flows)  # noqa: E731
		khac = {ten: gop(vs[f"NGUOC-{i}"], True) for i, ten in enumerate(nguoc) if xem(f"JV-{i}", False) != xem(f"NGUOC-{i}", True)}
		dung = {"nộp thuế GTGT 3 và trả tiền quảng cáo 100: đủ lớn để gánh thuế ấy, nhưng thuế đầu ra không phải của chi phí": {"other": 103},
			"trả lại khách 300 rồi nộp thuế GTGT 23, mỗi việc một cặp dòng: 23 không đúng thuế suất nào của 300": {"customer": 323}}
		c(f"{len(nguoc)} bút toán ấy ghi ngược lại: đúng các dòng đối ứng ấy, vào thành ra, ra thành vào; chỉ khác thuế đầu ra, thu được thì luôn là của món bán", khac == dung, lech(khac, dung))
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
		bt("JV-CHUYEN", "2026-10-08", ("1111", 90, 0), ("6427", 1, 0), ("6411", 1, 0), ("811", 1, 0), ("1331", .25, 0), ("1121", 0, 93.25))   # thuế chia ba thì lẻ
		d = man("2026-10-08_2026-10-08")
		co = d["totals"]["transfer"], d["totals"]["moved"], d["totals"]["out"], sorted(g["amount"] for g in d["out_groups"] if g["amount"])
		c("… chung tờ với tiền chuyển thì phần lẻ vào chi phí: chuyển đi bao nhiêu thì đến bấy nhiêu", co == (0, 90 * M, 3_250_000, [1_083_333.33, 1_083_333.33, 1_083_333.34]), co)


# ═══════════════════════════════════════════════════════════════════════════
# B. Màn Dòng tiền
# ═══════════════════════════════════════════════════════════════════════════
def tong_quan(c):
	print("B. Màn Dòng tiền")
	d = man()
	t = {k: trieu(v) for k, v in d["totals"].items() if k != "low"}
	c("đầu kỳ 437 + vào 177 − ra 161,5 = còn 452,5: tiền mặt 13, ngân hàng 409,5, đang chuyển 30; đã chuyển qua lại 75", t == {"opening": 437, "in": 177, "out": 161.5, "transfer": 0, "moved": 75, "closing": 452.5,
		"cash": 13, "bank": 409.5, "transit": 30, "term": 0, "uncounted_in": 0, "uncounted_out": 0, "invested": 0, "prev_in": 80, "prev_out": 50}, t)
	dung = {"1121": (310, 153, 147.5, 45, 360.5), "1122": (60, 9, 0, -30, 39), "113": (0, 0, 0, 30, 30), "Ngân hàng Thử C •••2211": (10, 0, 0, 0, 10), "1112": (7, 0, 0, 0, 7), "1111": (50, 15, 14, -45, 6)}
	c("từng tài khoản, nhiều tiền đứng trước; một tài khoản không có số nào thì chỉ đếm", tung_tk(d) == dung and list(tung_tk(d)) == list(dung) and d["hidden_accounts"] == 1 and d["untyped"] == [], (tung_tk(d), d["hidden_accounts"]))
	c("… loại tài khoản", {a["no"]: a["kind"] for a in d["accounts"]} == {"1121": "bank", "1122": "bank", "113": "transit", "": "bank", "1112": "cash", "1111": "cash"}, d["accounts"])
	vao, ra = nhom(d["in_groups"]), nhom(d["out_groups"])
	c("tiền vào: khách 168, lãi ngân hàng 9; so với 1–27/9 khách trả 80", vao == {"customer": (168, 80), "finance": (9, 0)} and list(vao) == ["customer", "finance"], vao)
	c("tiền ra lớn trước: nhà cung cấp 110, lương 25, quảng cáo gồm thuế 22, tạm ứng 4, phí 0,5", ra == {"supplier": (110, 30), "wages": (25, 20), "selling": (22, 0), "advance": (4, 0), "finance": (.5, 0)}
		and list(ra) == ["supplier", "wages", "selling", "advance", "finance"], ra)
	c("ngày ít tiền nhất: hết 01/10 còn 337", d["totals"]["low"] == {"date": "2026-10-01", "balance": 337 * M}, d["totals"]["low"])
	co = [man(ky)["totals"]["low"] for ky in ("2026-10-03_2026-10-09", "2026-10-05_2026-10-09", "2026-10-21_2026-10-26", "2026-09")]
	c("… mấy ngày đầu kỳ chưa thu chi gì thì số đầu kỳ cũng là một ngày; cả kỳ không thu chi gì thì không nêu; tháng đầu có sổ thì từ ngày có phiếu đầu tiên", co == [{"date": "2026-10-03", "balance": 337 * M},
		{"date": "2026-10-08", "balance": 421 * M}, None, {"date": "2026-09-25", "balance": 390 * M}], co)
	x = cot(d)
	dung = {("10-01", "10-01"): (0, 100, 337), ("10-02", "10-02"): (0, 0, 337), ("10-04", "10-04"): (0, 0, 337), ("10-05", "10-05"): (135, 0, 472), ("10-06", "10-06"): (0, 22, 450), ("10-08", "10-08"): (0, 29, 421),
		("10-10", "10-10"): (0, 0, 421), ("10-12", "10-12"): (0, 10, 411), ("10-15", "10-15"): (9, 0, 420), ("10-20", "10-20"): (0, .5, 419.5), ("10-27", "10-27"): (33, 0, 452.5)}
	c("27 cột từng ngày, ngày không có gì vẫn có cột", d["buckets"]["unit"] == "day" and len(x) == 27 and {k: x[k] for k in dung} == dung, lech({k: x.get(k) for k in dung}, dung))
	c("quý đang chạy mới 27 ngày: vẫn từng ngày", (man("2026-q4")["buckets"]["unit"], len(man("2026-q4")["buckets"]["rows"])) == ("day", 27))
	# Phiếu đầu tiên ngày 5/9: biểu đồ không vẽ mấy tháng trước đó, và chia ngày, tuần, tháng theo phần có sổ
	x = cot(man("2026-q3"))
	dung = {("09-05", "09-05"): (80, 0, 440), ("09-10", "09-10"): (0, 30, 410), ("09-24", "09-24"): (0, 0, 410), ("09-25", "09-25"): (0, 20, 390), ("09-28", "09-28"): (40, 0, 430), ("09-30", "09-30"): (0, 0, 430)}
	c("quý 3 có sổ từ 5/9: 26 cột từng ngày, bắt đầu từ ngày đó", len(x) == 26 and next(iter(x)) == ("09-05", "09-05") and {k: x.get(k) for k in dung} == dung, x)
	x = man("nam-2026")
	c("năm tài chính có sổ từ 5/9: cột theo tuần; số dư ban đầu nhập giữa năm nằm sẵn ở đầu kỳ", x["buckets"]["unit"] == "week" and trieu(x["totals"]["opening"]) == 367 and cot(x) == {
		("09-05", "09-06"): (80, 0, 447), ("09-07", "09-13"): (0, 30, 417), ("09-14", "09-20"): (0, 0, 417), ("09-21", "09-27"): (0, 20, 397), ("09-28", "10-04"): (40, 100, 337), ("10-05", "10-11"): (135, 51, 421),
		("10-12", "10-18"): (9, 10, 420), ("10-19", "10-25"): (0, .5, 419.5), ("10-26", "10-27"): (33, 0, 452.5)}, (x["totals"], cot(x)))
	with tam():
		bt("JV-SOM", "2026-05-04", ("632", 1, 0), ("156", 0, 1))   # không đụng tới tiền, chỉ để sổ có từ đầu tháng 5
		x, dung = cot(man("2026-q3")), {("07-01", "07-05"): (0, 0, 360), ("08-24", "08-30"): (0, 0, 360), ("08-31", "09-06"): (80, 0, 440), ("09-07", "09-13"): (0, 30, 410), ("09-14", "09-20"): (0, 0, 410),
			("09-21", "09-27"): (0, 20, 390), ("09-28", "09-30"): (40, 0, 430)}
		c("quý 3 đủ 92 ngày: 14 cột theo tuần, từ thứ Hai, tuần đầu và tuần cuối cắt theo kỳ", len(x) == 14 and {k: x.get(k) for k in dung} == dung, lech({k: x.get(k) for k in dung}, dung))
		co = {ky: (lambda x: (x["unit"], len(x["rows"])))(man(ky)["buckets"]) for ky in ("2026-08", "2026-08-01_2026-09-01", "2026-07-15_2026-10-14", "2026-07-15_2026-10-15")}
		c("đủ 31 ngày thì từng ngày, 32 đến 92 ngày thì theo tuần, 93 ngày thì theo tháng", co == {"2026-08": ("day", 31), "2026-08-01_2026-09-01": ("week", 6), "2026-07-15_2026-10-14": ("week", 14),
			"2026-07-15_2026-10-15": ("month", 4)}, co)
		x = man("nam-2026")
		c("cả năm: cột theo tháng, tháng đầu từ ngày đầu có sổ, tháng cuối đến hôm nay", x["buckets"]["unit"] == "month" and cot(x) == {("05-04", "05-31"): (0, 0, 367), ("06-01", "06-30"): (0, 0, 367),
			("07-01", "07-31"): (0, 0, 367), ("08-01", "08-31"): (0, 0, 367), ("09-01", "09-30"): (120, 50, 437), ("10-01", "10-27"): (177, 161.5, 452.5)}, cot(x))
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
			trieu(x["totals"]["transfer"]), trieu(x["totals"]["moved"])) == ([("1125", "Ngân hàng D •••4556", 42)], 410.5, -42, 117), (x["untyped"], x["totals"]))
		bt("JV-VE", "2026-10-22", ("1121", 10, 0), ("1125 - Ngân hàng D - HGC", 0, 10))
		co = {k: trieu(man()["totals"][k]) for k in ("uncounted_in", "uncounted_out", "transfer", "moved")}
		c("… chuyển sang đó 42 rồi chuyển về 10: nói riêng từng chiều, tiền nội bộ khác không lẫn vào", co == {"uncounted_in": 10, "uncounted_out": 42, "transfer": -32, "moved": 127}, co)
	with tam():
		insert("Account", name="1282 - HGC", account_name="1282 - Tiền gửi 6 tháng", company=C, is_group=0, root_type="Asset", account_type="Bank", parent_account=TEN["TS"], lft=998, rgt=998)
		bt("JV-KY-HAN", "2026-10-21", ("1282 - HGC", 42, 0), ("1121", 0, 42))
		x = man()
		c("tiền gửi có kỳ hạn mà công ty đặt loại Bank: vẫn tính là tiền như ở Phải trả & quỹ, nhưng nói riêng, không lẫn vào tiền ngân hàng", ({k: trieu(x["totals"][k]) for k in ("closing", "bank", "term", "transfer", "out")},
			next(a["kind"] for a in x["accounts"] if a["no"] == "1282")) == ({"closing": 452.5, "bank": 367.5, "term": 42, "transfer": 0, "out": 161.5}, "term"), x["totals"])
		bt("JV-KY-HAN-9", "2026-09-21", ("1281", 200, 0), ("411", 0, 200))
		bt("JV-KY-HAN-10", "2026-10-21", ("1281", 25, 0), ("1121", 0, 25))
		bt("JV-KY-HAN-MAI", "2026-10-30", ("1281", 1, 0), ("1121", 0, 1))
		co = [(trieu(x["totals"]["closing"]), trieu(x["totals"]["invested"])) for x in (man(), man("2026-09"), man("2026-08"))]
		c("… tài khoản gửi có kỳ hạn không đặt loại Bank thì không phải tiền: nói số đang gửi ở cuối kỳ, không kể 1282 đã tính ở trên", co == [(427.5, 225), (430, 200), (360, 0)], co)
	with tam(sach=True):
		x = man()
		c("sổ cái trống: không lỗi, bảy tài khoản đều ẩn", (x["accounts"], x["hidden_accounts"], x["in_groups"], x["totals"]["low"], x["totals"]["closing"], x["meta"]["first_day"]) == ([], 7, [], None, 0, None), x["totals"])
		frappe.db.sql("DELETE FROM `tabAccount` WHERE account_type IN ('Cash', 'Bank') OR account_number = '113'")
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
		bt("JV-CP", "2026-10-07", ("6411", 5, 0), ("1121", 0, 5))
		co = [r.get("sale") for r in khoan("customer", "in")["rows"]], [r.get("sale") for r in khoan("selling", "out")["rows"]]
		c("… dòng ấy ghi rõ là bán hàng không ghi tên khách; khách có tên, tài khoản chi phí thì không", co == ([None, True], [None]), co)
		bt("JV-CD", "2026-10-08", ("1121", 15, 0), ("3388", 0, 15, "Shareholder", "CD-1"))
		bt("JV-QUA", "2026-10-09", ("1111", 10, 0), ("1121", 20, 0), ("1122", 0, 10), ("131", 0, 20, *kh(2)))
		co = doc(khoan("capital", "in")), next(r["times"][0]["accounts"] for r in khoan("customer", "in")["rows"] if r.get("customer") == "Khách thử 02")
		c("cổ đông thì gộp theo tài khoản, không nêu ai; tờ vừa thu vừa chuyển thì chỉ nêu tài khoản nhận tiền của khách", co == ([("Phải trả khác", 15, [("8/10", "JV-CD", 15)], 0)], ["Ngân hàng Thử A •••4556"]), co)
	with tam(sach=True):
		insert(HDB, name="TH-1", docstatus=1, company=C, is_return=1, customer="KH-1")
		ghi(HDB, "TH-1", "2026-10-05", ("131", 10.8, 0, *kh(1)), ("131", 0, 10.8, *kh(1)), ("5213", 10, 0), ("3331", .8, 0), ("1111", 0, 10.8))
		bt("JV-2", "2026-10-06", ("131", 7, 0, *kh(1)), ("1111", 0, 3), ("1121", 0, 4))
		bt("JV-THUE", "2026-10-07", ("3331", 23, 0), ("3334", 10, 0), ("1121", 0, 33))
		co = [[(t["kind"], t["accounts"], trieu(t["amount"])) for t in khoan("customer", "out", tk=tk)["rows"][0]["times"]] for tk in (None, "1111")]
		c("hoá đơn trả hàng gọi đúng tên; phiếu chi từ hai tài khoản nêu cả hai, xem riêng một tài khoản thì chỉ nêu nó và phần của nó", co == [[("Bút toán", ["Tiền mặt văn phòng", "Ngân hàng Thử A •••4556"], 7), ("Hoá đơn trả hàng",
			["Tiền mặt văn phòng"], 10.8)], [("Bút toán", ["Tiền mặt văn phòng"], 3), ("Hoá đơn trả hàng", ["Tiền mặt văn phòng"], 10.8)]], co)
		c("nộp hai loại thuế trong một tờ: mỗi loại một dòng", doc(khoan("tax", "out")) == [("Thuế GTGT đầu ra", 23, [("7/10", "JV-THUE", 23)], 0), ("Thuế TNDN", 10, [("7/10", "JV-THUE", 10)], 0)], doc(khoan("tax", "out")))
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
	vao, ra, chuyen, la, lon = *(so_tien("1121", chieu=x) for x in ("in", "out", "transfer", "lạ")), so_tien("1121", xep="big")
	c("chỉ tiền vào, chỉ tiền ra, chỉ chuyển nội bộ: tiền nộp vào không nằm trong tiền vào; số dư từng dòng vẫn là số dư thật lúc đó, các số tổng không đổi", dong_so(vao) == [x for x in dung if x[2] and x[1] != "JV-NOP"]
		and dong_so(ra) == [x for x in dung if x[3]] and dong_so(chuyen) == [x for x in dung if x[1] == "JV-NOP"] and all(x[k] == d[k] for x in (vao, ra, chuyen) for k in ("in", "out", "transfer_in", "closing"))
		and [x["only"] for x in (vao, ra, chuyen, d, la)] == ["in", "out", "transfer", "", ""] and la["rows"] == d["rows"], (dong_so(vao), dong_so(ra), dong_so(chuyen)))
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
	d = so_tien("113")
	c("tiền đang chuyển cũng có sổ: 30 rời ngân hàng B, chưa tới đâu", ({k: trieu(d[k]) for k in ("opening", "transfer_in", "transfer_out", "closing")}, dong_so(d), d["rows"][0]["transfer"], d["rows"][0]["counter"])
		== ({"opening": 0, "transfer_in": 30, "transfer_out": 0, "closing": 30}, [("10/10", "JV-DANG", 30, 0, 30)], True, [{"no": "1122", "name": "Ngân hàng Thử B •••5443", "amount": 30 * M, "cash": True}]), d)
	with tam(sach=True):
		doi = lambda r: [(x["no"], x.get("customer") or x.get("supplier"), trieu(x["amount"])) for x in r["counter"]]  # noqa: E731
		ten = lambda r: {k: r[k] for k in ("customer", "supplier", "customers", "suppliers") if k in r}  # noqa: E731
		bt("JV-1", "2026-10-05", ("1111", 100, 0), ("131", 0, 60, *kh(1)), ("131", 0, 40, *kh(2)), ("1121", 80, 0), ("1111", 0, 80))
		quy, nh = so_tien("1111"), so_tien("1121")
		c("thu của hai khách rồi nộp ngân hàng, một tờ: quỹ vào 100, chuyển đi 80, dòng đối ứng có dấu", (trieu(quy["in"]), trieu(quy["transfer_out"]), dong_so(quy), doi(quy["rows"][0]), ten(quy["rows"][0]), "transfer" in quy["rows"][0])
			== (100, 80, [("5/10", "JV-1", 100, 80, 20)], [("131", "Khách thử 01", 60), ("131", "Khách thử 02", 40), ("1121", None, -80)], {"customers": 2}, False), quy["rows"])
		c("… sổ ngân hàng chỉ là chuyển nội bộ từ quỹ, không nêu khách nào", (trieu(nh["in"]), trieu(nh["transfer_in"]), doi(nh["rows"][0]), ten(nh["rows"][0]), nh["rows"][0].get("transfer")) == (0, 80, [("1111", None, 80)], {}, True), nh["rows"])
		loc = lambda tk, chieu: [(*x, doi(r), ten(r), r.get("transfer")) for d in [so_tien(tk, chieu=chieu)] for x, r in zip(dong_so(d), d["rows"])]  # noqa: E731
		co = [loc("1111", x) for x in ("in", "transfer", "out")]
		c("… lọc từng chiều ở sổ quỹ: tiền vào 100 của hai khách, chuyển nội bộ 80 sang ngân hàng, không có tiền ra; còn lại vẫn là 20 sau cả tờ", co == [
			[("5/10", "JV-1", 100, 0, 20, [("131", "Khách thử 01", 60), ("131", "Khách thử 02", 40)], {"customers": 2}, None)], [("5/10", "JV-1", 0, 80, 20, [("1121", None, 80)], {}, True)], []], co)
		bt("JV-2", "2026-10-06", ("1122", 100, 0), ("131", 0, 100, *kh(1)), ("331", 90, 0, *nc(1)), ("6427", 10, 0), ("1122", 0, 100))
		d = so_tien("1122")
		c("nhận của khách rồi trả nhà cung cấp trong một tờ: vào 100, ra 100, đối ứng có dấu, đầu dòng không nêu riêng ai", (trieu(d["in"]), trieu(d["out"]), dong_so(d), doi(d["rows"][0]), ten(d["rows"][0]))
			== (100, 100, [("6/10", "JV-2", 100, 100, 0)], [("131", "Khách thử 01", 100), ("331", "Nhà cung cấp thử 01", -90), ("6427", None, -10)], {}), d["rows"])
		co = [loc("1122", x) for x in ("in", "out")]
		c("… lọc từng chiều: phần vào là của khách, phần ra là của nhà cung cấp, không còn dấu trừ", co == [[("6/10", "JV-2", 100, 0, 0, [("131", None, 100)], {"customer": "Khách thử 01"}, None)],
			[("6/10", "JV-2", 0, 100, 0, [("331", None, 90), ("6427", None, 10)], {"supplier": "Nhà cung cấp thử 01"}, None)]], co)
		bt("JV-3", "2026-10-07", ("6411", 50, 0), ("331", 2, 0, *nc(1)), ("NHC", 0, 52))
		ghi(PHIEU, "PC-4", "2026-10-08", ("331", 50, 0, *nc(1)), ("635", 1, 0), ("NHC", 0, 51))
		r = so_tien(sc.accounts(C)[TEN["NHC"]].ma)["rows"]
		c("phần lớn số tiền không phải của người có tên trên phiếu: tên chỉ nằm ở dòng của họ; phần lớn là của họ thì tên lên đầu dòng", [(x["voucher"], ten(x), doi(x)) for x in r]
			== [("PC-4", {"supplier": "Nhà cung cấp thử 01"}, [("331", None, 50), ("635", None, 1)]), ("JV-3", {}, [("6411", None, 50), ("331", "Nhà cung cấp thử 01", 2)])], r)
		bt("JV-4", "2026-10-08", ("1112", 20, 0), ("131", 0, 20, *kh(1)), ("NHC", 80, 0), ("1112", 0, 80))
		co = [(doi(r), ten(r)) for r in so_tien("1112")["rows"]]
		c("thu của khách 20, chuyển đi 80: khoản thu đứng trước dù nhỏ hơn, chuyển nội bộ đứng sau", co == [([("131", "Khách thử 01", 20), ("NHC", None, -80)], {})] or co == [([("131", None, 20), ("", None, -80)], {"customer": "Khách thử 01"})], co)
		bt("JV-6", "2026-10-11", ("6427", 20, 0), ("331", 0, 20, *nc(2)), ("331", 30, 0, *nc(1)), ("635", .5, 0), ("1112", 0, 30.5))
		co = [(doi(r), ten(r)) for r in so_tien("1112", "2026-10-11_2026-10-11")["rows"]]
		c("mua chịu của một nhà rồi trả nợ nhà khác trong một tờ: sổ quỹ chỉ nêu nhà được trả và phí, không nêu khoản mua chịu", co == [([("331", None, 30), ("635", None, .5)], {"supplier": "Nhà cung cấp thử 01"})], co)
		bt("JV-7", "2026-10-12", ("6411", 10, 0), ("331", 0, 10, *nc(2)), ("6411", 5, 0), ("1112", 0, 5))
		co = [(doi(r), ten(r)) for r in so_tien("1112", "2026-10-12_2026-10-12")["rows"]]
		c("quảng cáo 10 mua chịu, quảng cáo 5 trả ngay, trong một tờ: sổ quỹ nêu 5, không nêu 15", co == [([("6411", None, 5)], {})], co)
		bt("JV-8", "2026-10-13", ("6427", 5, 0), ("6427", 5, 0), ("1331", 1, 0), ("1112", 0, 11))
		co = [(doi(r), ten(r)) for r in so_tien("1112", "2026-10-13_2026-10-13")["rows"]]
		c("một tài khoản gõ hai dòng, kèm thuế: sổ quỹ cộng hai dòng làm một, thuế vẫn để riêng như trên tờ", co == [([("6427", None, 10), ("1331", None, 1)], {})], co)
		bt("JV-5", "2026-10-09", ("QCU", 55, 0), ("QCU", 0, 50), ("413", 0, 5))
		d = so_tien("1113")
		c("đánh giá lại số dư: sổ chỉ ghi phần chênh 5, không phải vào 55 ra 50", (trieu(d["in"]), trieu(d["out"]), trieu(d["transfer_in"]), dong_so(d), [(g["key"], g["label"], trieu(g["amount"])) for g in d["in_groups"]])
			== (5, 0, 0, [("9/10", "JV-5", 5, 0, 5)], [("fx", "Chênh lệch tỷ giá", 5)]), d)
	goc, sc.MAX_ROWS = sc.MAX_ROWS, 3
	try:
		it, ra = so_tien("1121"), so_tien("1121", chieu="out")
	finally:
		sc.MAX_ROWS = goc
	c("quá nhiều phiếu: ba dòng mới nhất, số cộng vẫn đủ; lọc tiền ra thì là ba dòng tiền ra mới nhất", it["cut"] and dong_so(it) == dung[:3] and trieu(it["out"]) == 147.5 and ra["cut"] and dong_so(ra) == [x for x in dung if x[3]][:3],
		(dong_so(it), dong_so(ra)))
	sai = [loi_cua(dt.get_account, tk) for tk in ("131", "1281", "999", "1111 - KHAC", TEN["1121"], "", None)]
	lac, la = ("ValidationError", "Đây không phải tài khoản tiền."), ("ValidationError", "Không tìm thấy tài khoản này.")
	c("131, tiền gửi có kỳ hạn không đặt loại Bank không phải tài khoản tiền; khoá lạ, tên trên ERPNext, tài khoản của công ty khác thì không tìm thấy", sai == [lac, lac, la, la, la, la, la], sai)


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
		co = [dong_so(so_tien("1121", chieu=x)) for x in ("in", "out", "transfer")]
		c("… lọc từng chiều thì vẫn vậy", co == [[("6/10", "nhân viên", 1, 0, -13)], [("5/10", "JV-THUONG", 0, 4, -14), ("5/10", "nhân viên", 0, 10, -10)], []], co)
		fx.tam_ung_rieng()
		bt("JV-MAT-5", "2026-10-03", (fx.RIENG[0], 9, 0), (fx.RIENG[1], 4, 0), ("6427", 7, 0), ("1111", 0, 20))
		co = [(g["key"], trieu(g["amount"])) for g in so_tien("1111", "2026-10-03_2026-10-03")["out_groups"]]
		c("tạm ứng ghi trên tài khoản riêng của hai người, chung tờ với chi phí 7: tạm ứng 13 là của cả hai", co == [("advance", 13), ("admin", 7)], co)
		frappe.db.sql("DELETE FROM `tabGL Entry` WHERE voucher_no = 'JV-MAT-5'")
		c("màn chính: lương 4, tạm ứng 6, quản lý 13 là số của cả công ty", nhom(man()["out_groups"]) == {"admin": (13, None), "advance": (6, None), "wages": (4, None)}, man()["out_groups"])


# ═══════════════════════════════════════════════════════════════════════════
# F. Khớp với Phải trả & quỹ
# ═══════════════════════════════════════════════════════════════════════════
def khop_quy(c):
	print("F. Khớp với số dư quỹ ở màn Phải trả & quỹ")
	def hai_noi():
		a, b = cn.get_payables()["cash"], man()
		t = b["totals"]
		return (sorted((r["account"], r["balance"]) for r in a["rows"]), sorted((x["name"], x["closing"]) for x in b["accounts"] if x["kind"] != "transit"), (a["total"], a["cash"], a["bank"]),
			(t["closing"] - t["transit"], t["cash"], t["bank"]))
	ten = {TK[k][0]: sc.accounts(C)[TEN[k]].ten for k in QUY}  # Phải trả & quỹ giữ cả số hiệu trong tên
	a, b, ta, tb = hai_noi()
	c("cùng các tài khoản, cùng số dư, cùng tổng tiền mặt, ngân hàng; ở đây thêm tiền đang chuyển", sorted((next(v for k, v in ten.items() if cn.mask_account(k) == x), y) for x, y in a) == b and ta == tb == (422.5 * M, 13 * M, 409.5 * M),
		(a, b, ta, tb))
	for loc, so_tk_tien, tong in (("Cash", 2, 13), ("Bank", 3, 409.5)):
		single("Ketoan Portal Settings", default_company=C, cash_bank_account_filter=loc)
		a, b, ta, tb = hai_noi()
		c(f"Kế toán chỉ tính tài khoản loại {loc}: hai màn cùng còn {so_tk_tien} tài khoản, không kể tiền đang chuyển", len(a) == len(b) == so_tk_tien and ta == tb and tb[0] == tong * M and man()["totals"]["transit"] == 0, (a, b, ta, tb))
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
		# Tiền còn lại ở mọi nơi có nhớ tạm: Dòng tiền so hai kiểu, xem theo tháng, quý; bảng cân đối
		con = lambda: [trieu(man(ky, so=kieu)["totals"]["closing"]) for ky in ("2026-10", "2026-q4") for kieu in ("prev", "year")] + [  # noqa: E731
			trieu(tc.get_statements("2026-10")["balance"]["sides"][0]["lines"][0]["amount"])]
		for ten, lam in (("Dòng tiền", lambda: man(refresh=1)), ("sổ của tài khoản", lambda: so_tien("1121", refresh="1")), ("trang của khoản", lambda: khoan("customer", "in", refresh=1)),
			("Báo cáo tài chính", lambda: tc.get_statements("2026-09", refresh=1)), ("sổ mở từ Báo cáo tài chính", lambda: tc.get_account("711", refresh="1")), ("sổ ngân hàng mở từ Báo cáo tài chính", lambda: tc.get_account("1121", refresh="1"))):
			truoc = con()
			ghi(PHIEU, f"PT-{ten}", "2026-10-26", ("1121", 1, 0), ("131", 0, 1, *kh(1)))
			giua = con()
			lam()
			sau = con()
			c(f"bấm Làm mới ở {ten}: mọi kỳ, mọi kiểu so của Dòng tiền và bảng cân đối đều là số mới", giua == truoc and len(set(truoc)) == 1 and sau == [x + 1 for x in truoc], (truoc, giua, sau))
		utils.FAKE_TODAY = D(2026, 10, 30)
		try:
			c("sang ngày khác thì đọc lại sổ: phiếu ghi ngày 30/10 đã tới", trieu(man()["totals"]["in"]) == 177 + 7 + 999, man()["totals"])
		finally:
			utils.FAKE_TODAY = HOM_NAY
	single("BC Settings", cache_ttl=0)


# ═══════════════════════════════════════════════════════════════════════════
# H. Sổ cái ngẫu nhiên
# ═══════════════════════════════════════════════════════════════════════════
def gan(a, b):
	"""Máy chủ làm tròn từng xu, bản tính chậm giữ phân số: cộng nhiều phiếu thì lệch nhau vài xu."""
	return abs(a - b) <= .6


def cong(phieu, i=None, tk=None):
	"""{khoản: số tiền} của tiền vào (i = 0), ra (1) trong các phiếu, ở tài khoản tk hay mọi tài khoản."""
	ra = collections.defaultdict(Fraction)
	for p in phieu.values():
		for (t, chieu, loai, *_x), v in p["dong"].items():
			if chieu == i and tk in (None, t):
				ra[loai] += v
	return {k: v for k, v in ra.items() if v}


def so_man(s, khoa, ky, so, sai):
	"""Màn Dòng tiền của một kỳ so với bản tính chậm; trả về (bản của app, các phiếu tính chậm)."""
	d = man(ky, so)
	tu, den, a, b = (D.fromisoformat(x) for x in (d["period"]["from"], d["period"]["to"], d["compare"]["from"], d["compare"]["to"]))
	phieu, sd, co = s.tien(tu, den), s.tai_khoan(tu, den), {khoa[x["key"]]: x for x in d["accounts"]}
	for k in TIEN:
		dau, no, co_ = sd.get(k, [0, 0, 0])
		vao, ra = cong(phieu, 0, k), cong(phieu, 1, k)
		chuyen = vao.pop("transfer", 0) - ra.pop("transfer", 0)
		dung = [dau, sum(vao.values()), sum(ra.values()), chuyen, dau + no - co_]
		sai(dau + dung[1] - dung[2] + chuyen == dung[4], "bản tính chậm tự cộng", ky, k, [float(v) for v in dung])
		x = [co[k][z] for z in SO_TK] if k in co else [0] * 5
		sai(all(gan(u, v) for u, v in zip(x, dung)), "từng tài khoản", ky, k, x, [float(v) for v in dung])
	sai(d["totals"]["transfer"] == 0 and gan(d["totals"]["moved"], cong(phieu, 0).get("transfer", 0)), "chuyển nội bộ thì đi bao nhiêu đến bấy nhiêu", ky, d["totals"])
	for ten, i in (("in_groups", 0), ("out_groups", 1)):
		dung = {k: v for k, v in cong(phieu, i).items() if k != "transfer"}
		x = {g["key"]: g["amount"] for g in d[ten] if g["amount"]}
		sai(set(x) == set(dung) and all(gan(x[k], dung[k]) for k in x), "từng khoản", ky, ten, x, {k: float(v) for k, v in dung.items()})
		if d["compare"]["has_data"]:
			truoc = sum(v for k, v in cong(s.tien(a, b), i).items() if k != "transfer")
			sai(gan(d["totals"][("prev_in", "prev_out")[i]], truoc) and gan(sum(g["prev"] for g in d[ten]), truoc), "kỳ để so", ky, so, ten, float(truoc))
	ngay, chay = collections.defaultdict(int), sum(sd.get(k, [0])[0] for k in TIEN)
	for (_l, _s, n), p in phieu.items():
		if p["dong"]:
			ngay[n] += sum(v * (1, -1)[x[1]] for x, v in p["dong"].items())
	dau_so = max(tu, min(x.ngay for x in s.moi if not x.mo))
	theo, du = {dau_so: chay} if ngay and min(ngay) > dau_so else {}, chay
	for n in sorted(ngay):
		du += ngay[n]
		theo[n] = du
	thap = min(theo.items(), key=lambda x: (x[1], x[0]), default=None)
	sai((d["totals"]["low"] and (d["totals"]["low"]["date"], round(d["totals"]["low"]["balance"]))) == (thap and (str(thap[0]), thap[1])), "ngày ít tiền nhất", ky, d["totals"]["low"], thap)
	sai(all(gan(x["closing"], chay + sum(v for n, v in ngay.items() if str(n) <= x["to"])) for x in d["buckets"]["rows"]), "các cột", ky)
	dau_cot = dau_so if dau_so <= den else tu   # cột đầu là ngày đầu có sổ trong kỳ
	het, theo_cot = [dau_cot + datetime.timedelta(i) for i in range((den - dau_cot).days + 1)], {}
	for n in het:
		theo_cot.setdefault(n if len(het) < 32 else n - datetime.timedelta(n.weekday()) if len(het) < 93 else n.replace(day=1), [n, n])[1] = n
	sai([(x["from"], x["to"]) for x in d["buckets"]["rows"]] == [(str(a), str(b)) for a, b in theo_cot.values()], "các cột nối nhau, đủ kỳ", ky, d["buckets"]["rows"][:2])
	sai(gan(sum(x["in"] for x in d["buckets"]["rows"]), d["totals"]["in"]) and gan(sum(x["out"] for x in d["buckets"]["rows"]), d["totals"]["out"]), "cộng các cột", ky)
	return d, phieu


def so_khoan(phieu, accs, ma, g, i, ky, tk, sai):
	"""Trang của một khoản so với bản tính chậm."""
	x = khoan(g, ("in", "out")[i], ky, tk and ma[tk])
	dung, kin, lan = collections.defaultdict(Fraction), Fraction(0), collections.defaultdict(lambda: collections.defaultdict(set))
	for (_l, so, n), p in phieu.items():
		for (t, chieu, loai, doi, ai), v in p["dong"].items():
			if (loai, chieu) == (g, i) and tk in (None, t):
				if p["kin"]:
					kin += v
				else:
					o = ai or (accs[TEN[doi]].so + "|" + accs[TEN[doi]].ten if doi else "|Không rõ tài khoản đối ứng")
					dung[o] += v
					lan[o][(so, str(n))].add(accs[TEN[t]].ten)
	co = {r.get("customer_id") or r.get("supplier_id") or f"{r['no']}|{r['name']}": r for r in x["rows"] if not r.get("staff")}
	sai(set(co) == set(dung) and all(gan(co[o]["amount"], v) and {(t["voucher"], t["date"]): set(t["accounts"]) for t in co[o]["times"]} == lan[o] and not co[o]["more"] and gan(sum(t["amount"] for t in co[o]["times"]), v)
		for o, v in dung.items()) and gan(sum(r["amount"] for r in x["rows"] if r.get("staff")), kin) and gan(x["total"], sum(dung.values()) + kin), "trang của khoản", ky, g, tk, {k: r["amount"] for k, r in co.items()}, {k: float(v) for k, v in dung.items()})


def so_so_tien(s, phieu, ma, tk, ky, sai):
	"""Sổ thu chi của một tài khoản tiền so với bản tính chậm: từng dòng, và các dòng đánh dấu chuyển nội bộ."""
	d = so_tien(ma[tk], ky)
	tu, den = D.fromisoformat(d["period"]["from"]), D.fromisoformat(d["period"]["to"])
	dung = s.so_chi_tiet(tk, tu, den)
	co = [(D.fromisoformat(r["date"]), None if r.get("staff") else r["voucher"], r["inc"], r["dec"]) for r in reversed(d["rows"])]
	sai(co == dung, "sổ", ky, tk, lech(co, dung))
	noi_bo = {}   # {(số chứng từ, ngày): {tài khoản ở đầu bên kia: số tiền}} của các phiếu mà ở tài khoản này chỉ là chuyển nội bộ
	for (_l, so, n), p in phieu.items():
		cua = {x: v for x, v in p["dong"].items() if x[0] == tk}
		if cua and not p["kin"] and {x[2] for x in cua} == {"transfer"}:
			noi_bo[(so, str(n))] = {k: sum(v for x, v in cua.items() if x[3] == k) for k in {x[3] for x in cua}}
	co = {(r["voucher"], r["date"]): r["counter"] for r in d["rows"] if r.get("transfer")}
	ten = {(fx.SO[k], sc.accounts(C)[TEN[k]].ten): k for k in TIEN}
	sai(set(co) == set(noi_bo) and all({ten[(x["no"], x["name"])] for x in co[k]} == set(noi_bo[k]) and gan(sum(abs(x["amount"]) for x in co[k]), sum(noi_bo[k].values())) for k in co), "chuyển nội bộ, với tài khoản nào", ky, tk)
	vao, ra = cong(phieu, 0, tk), cong(phieu, 1, tk)
	sai(gan(d["transfer_in"], vao.pop("transfer", 0)) and gan(d["transfer_out"], ra.pop("transfer", 0)) and gan(d["in"], sum(vao.values())) and gan(d["out"], sum(ra.values()))
		and round(d["opening"] + d["in"] - d["out"] + d["transfer_in"] - d["transfer_out"] - d["closing"], 2) == 0, "các số tổng", ky, tk)
	for nhom_, dung_ in ((d["in_groups"], vao), (d["out_groups"], ra)):
		sai({g["key"] for g in nhom_} == set(dung_) and all(gan(g["amount"], dung_[g["key"]]) for g in nhom_), "từng khoản của tài khoản", ky, tk)
	la = lambda r: (r["date"], r.get("voucher"))  # noqa: E731
	du = {la(r): r["balance"] for r in d["rows"]}
	for chieu, (tang, giam) in {"in": (d["in"], 0), "out": (0, d["out"]), "transfer": (d["transfer_in"], d["transfer_out"])}.items():
		x = so_tien(ma[tk], ky, chieu=chieu)["rows"]
		sai(gan(sum(r["inc"] for r in x), tang) and gan(sum(r["dec"] for r in x), giam) and all(r["inc"] or r["dec"] for r in x) and all(r["balance"] == du[la(r)] for r in x), "lọc theo chiều", ky, tk, chieu)
		sai({la(r) for r in x if r.get("transfer")} == ({la(r) for r in x if "staff" not in r} if chieu == "transfer" else set()), "lọc theo chiều: dòng chuyển nội bộ", ky, tk, chieu)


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
		"totals": {**{k: H_SO for k in ("opening", "in", "out", "transfer", "moved", "uncounted_in", "uncounted_out", "closing", "cash", "bank", "transit", "term", "invested")}, "prev_in": H_SO0, "prev_out": H_SO0,
			"low": mot_trong({"date": H_NGAY, "balance": H_SO}, None)},
		"accounts": ds({**H_TK, "kind": H_CHU, **{k: H_SO for k in SO_TK}}), "hidden_accounts": H_DEM, "untyped": ds({**H_TK, "closing": H_SO}), "in_groups": H_KHOAN, "out_groups": H_KHOAN,
		"buckets": {"unit": H_CHU, "rows": ds({"from": H_NGAY, "to": H_NGAY, "in": H_SO, "out": H_SO, "closing": H_SO})}},
	"dt.get_group": {"meta": {"today": H_NGAY, "first_day": H_NGAY0}, "period": H_KY, "group": {"key": H_CHU, "label": H_CHU, "dir": H_CHU}, "account": mot_trong(H_TK, None), "total": H_SO,
		"rows": ds(mot_trong({"customer_id": H_CHU, "customer": H_CHU, **H_DAU}, {"supplier_id": H_CHU, "supplier": H_CHU, **H_DAU}, {"no": H_CHU, "name": H_CHU, "?sale": H_CO, **H_DAU},
			{"staff": H_CO, **H_DAU, "times": ds({"date": H_NGAY, "amount": H_SO})})), "more": mot_trong({"count": H_DEM, "amount": H_SO}, None)},
	"dt.get_account": H_SO_TIEN,
}


def hop_dong(c):
	print("K. Hợp đồng của mọi bản trả về")
	xau, dem = [ten for ten, d in DA_GOI if not khop(HOP_DONG[ten], d)], {ten: sum(1 for t, _d in DA_GOI if t == ten) for ten in HOP_DONG}
	c(f"{dem}: đủ và chỉ những khoá đã hẹn, đúng kiểu, tròn tới xu, không -0.0", not xau and all(dem.values()), xau[:5])
	c("cột lớn: đầu kỳ + vào − ra + chuyển = cuối kỳ ở mọi màn, từng tài khoản và tổng", all(round(x["opening"] + x["in"] - x["out"] + x["transfer"] - x["closing"], 2) == 0 for ten, d in DA_GOI if ten == "dt.get_overview"
		for x in (d["totals"], *d["accounts"])))
	c("chênh chuyển nội bộ = nhận về từ, trừ chuyển sang tài khoản tiền không tính ở đây", all(round(d["totals"]["uncounted_in"] - d["totals"]["uncounted_out"] - d["totals"]["transfer"], 2) == 0 for ten, d in DA_GOI if ten == "dt.get_overview"))
	c("tiền còn = tiền mặt + ngân hàng + đang chuyển + gửi có kỳ hạn", all(round(sum(d["totals"][k] for k in ("cash", "bank", "transit", "term")) - d["totals"]["closing"], 2) == 0 for ten, d in DA_GOI if ten == "dt.get_overview"))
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

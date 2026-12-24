"""Seed cho kiểm giao diện "số hệ thống cũ làm kỳ so sánh trong các báo cáo" (ui_ls_kd.mjs): thế giới thử chung của ls_seed
(số cũ giả nạp qua lõi nạp thật, kèm ba dòng lẻ ghi sai ngày ls_fixture.LE; hoá đơn hệ thống mới từ 01/05/2026).

	python3 -B seed_ui_ls_kd.py seed <tệp.json>    số cũ đã nạp, công tắc "Dùng trong báo cáo" BẬT, mốc 2026-04; ghi ra tệp các con
	                                               số TÍNH TAY từ dòng trần (KY × ls_seed.naive_*) để bộ thử đối chiếu với máy chủ
	python3 -B seed_ui_ls_kd.py seed-tat           cùng dữ liệu, công tắc TẮT
	python3 -B seed_ui_ls_kd.py xoa-so-cu          chưa nạp gì: xoá số cũ của DB đang có qua ls_nap.clear()
	python3 -B seed_ui_ls_kd.py dat <ô>=<giá trị>… đổi BC Settings của DB đang có (các ô ở DAT; tet_2027 = mùng 1 Tết 2027). Máy chủ
	                                               đang chạy thấy ngay: Frappe giả đọc BC Settings lại ở mỗi lời gọi
	python3 -B seed_ui_ls_kd.py serve <cổng> [YYYY-MM-DD]   server.py trên DB này với "hôm nay" = ngày đó.
	        BC_UI_USER=Administrator → vai quản trị;  BC_OLD_PUBLIC=<public/bc cũ> → tab mở trước deploy: lib/ và components/ cũ,
	        màn mới;  BC_UI_GOC=<thư mục có bc/www + bc/public của bản cũ> → CẢ giao diện là bản cũ, máy chủ vẫn là bản đang thử.

DB riêng <BC_TEST_DB>, mặc định bc_test_ls_kd_ui (seed xoá trắng DB này). Không mạng. Tên và số đều bịa.

Thêm vào thế giới chung (chỉ hệ thống mới): khách, mã hàng, nhóm hàng có HTML trong tên, tên pháp nhân rất dài; vài hoá đơn
lớn để có chỗ tăng chỗ giảm (Showroom, một NPP, một siêu thị, MH05) và để khách có tên HTML, tên dài lọt vào 8 khách đầu; một
hoá đơn không ghi tỉnh (dòng "Khác" của màn Tỉnh thành); một hoá đơn 0 đồng ở tỉnh không còn ai mua (không thành dòng nào); hoá
đơn tháng 3 – 6/2027 (thế giới chung dừng ở 28/02/2027). Hai bản ghi CŨ chưa khớp cũng được đổi sang tên (mã hàng: cả mã) có
HTML; hai mã cũ chưa khớp đổi nhóm: một nhóm có HTML không còn dùng, một nhóm chỉ khác hoa thường với nhóm đang dùng. Ngày Tết
2028 khai thêm để xem được các ngày sau Tết 2027.
"""
from __future__ import annotations

import datetime
import json
import os
import sys

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_kd_ui")

XSS_KHACH = "Đại lý <img src=x onerror=window.__xss=1> thử"
XSS_HANG = "Bánh <b onclick=window.__xss=2>thử</b> & \"mứt\" Tết"
XSS_KHACH_CU = "NPP cũ <img src=x onerror=window.__xss=3> E"
XSS_MA_CU = "Giỏ quà <b onclick=window.__xss=4>cũ</b> & \"thử\" Tết"
SO_MA_CU = "MH03<img src=x onerror=window.__xss=5>"  # chính mã của mã hàng cũ đó
XSS_NHOM = "Quà <b onclick=window.__xss=6>biếu</b> & \"thử\""
XSS_NHOM_CU = "Vỏ <img src=x onerror=window.__xss=7> hộp"
NHOM_CU = {"MH13": XSS_NHOM_CU, "MH15": XSS_NHOM.upper()}  # nhóm cũ đổi lại của hai mã cũ chưa khớp
TEN_DAI = "CÔNG TY TNHH MỘT THÀNH VIÊN THƯƠNG MẠI DỊCH VỤ VÀ PHÂN PHỐI HÀNG TIÊU DÙNG GIẢ ĐỊNH THỬ NGHIỆM — CHI NHÁNH THỬ"
KHACH_THEM = [("KH-KD-HTML", XSS_KHACH, "NPP"), ("KH-KD-DAI", TEN_DAI, "Co.op")]
HANG_THEM = [("MK-KD-HTML", XSS_HANG, "Hàng Tết"), ("MK-KD-NHOM", "Quà thử 1 hộp", XSS_NHOM)]
# (ngày, khách, là trả hàng, mã hàng, số hộp, đồng / hộp[, tỉnh ghi trên hoá đơn — không nêu: Hà Nội])
THEM = [
	("2026-07-15", "Showroom thử 01", 0, "MH05", 40_000, 60_000),
	("2026-08-20", "Khách mới thử 2026", 0, "MH05", 8_000, 60_000, ""),
	("2026-09-10", "KH-KD-DAI", 0, "MH06", 5_000, 90_000),
	("2026-09-12", "KH-KD-HTML", 0, "MH05", 9_000, 60_000),
	("2026-11-15", "NPP Thử Nghiệm G", 0, "MH01", 20_000, 150_000),
	("2026-11-20", "KH-KD-HTML", 0, "MK-KD-HTML", 300, 200_000),
	("2026-11-25", "Siêu thị thử 03", 0, "MH02", 9_000, 250_000),
	("2026-12-05", "KH-KD-DAI", 0, "MH01", 500, 150_000),
	("2026-12-10", "KH-KD-HTML", 1, "MK-KD-HTML", 10, 200_000),
	("2027-02-03", "KH-KD-DAI", 0, "MK-KD-NHOM", 10, 0, "Cà Mau"),  # hàng tặng
	("2027-03-08", "NPP Thử Nghiệm A", 0, "MH05", 9_000, 60_000),
	("2027-03-09", "KH-THU-0101", 0, "MH06", 5_000, 90_000),
	("2027-03-11", "Lữ hành thử 01", 0, "MH11", 7_000, 25_000),
	("2027-03-12", "Showroom thử 03", 0, "MH08-DAC", 1_000, 80_000),
	("2027-03-20", "Khách thử 001", 0, "MH05", 800, 60_000),
	("2027-03-25", "NPP Thử Nghiệm A", 1, "MH05", 60, 60_000),
	("2027-04-05", "NPP Thử Nghiệm B", 0, "MH06", 4_000, 90_000),
	("2027-04-12", "Siêu thị thử 02", 0, "MH05", 3_000, 60_000),
	("2027-04-15", "Khách thử 003", 0, "MH11", 900, 25_000),
	("2027-04-15", "Siêu thị thử 02", 1, "MH05", 25, 60_000),
	("2027-05-10", "NPP Thử Nghiệm A", 0, "MH05", 1_900, 60_000),
	("2027-05-18", "KH-THU-0101", 0, "MH06", 300, 90_000),
	("2027-05-28", "Khách thử 001", 1, "MH05", 5, 60_000),
	("2027-06-02", "KH-KD-HTML", 0, "MK-KD-NHOM", 700, 100_000),
	("2027-06-07", "Showroom thử 03", 0, "MH08-DAC", 250, 80_000),
	("2027-06-14", "Lữ hành thử 01", 0, "MH11", 1_200, 25_000),
]
# Nhóm hàng ĐANG DÙNG mà số của từng mã cũ chưa khớp được tính vào (đặc tả r3 §1), viết tay: theo loại hàng của nhóm cũ, không
# thì theo tên nhóm cũ (MH15: bỏ qua hoa thường) — hai nhóm cuối không ứng với nhóm nào đang dùng nên là dòng riêng "Nhóm của hệ
# thống cũ". Mã đã khớp: nhóm của Item đang dùng.
NHOM_MA_CU = {"MH03": "Hàng Tết", "MH10": "Hàng truyền thống", "MH14": "Hàng truyền thống", "MH15": XSS_NHOM,
	"MH13": XSS_NHOM_CU, "(không rõ)": "Sản phẩm"}
THANG_CU = ["2023-12", *[f"{y}-{m:02d}" for y in (2025, 2026) for m in range(1, 13)][:16]]  # 12/2023, 01/2025 – 04/2026
DAT = ("ls_cutover", "ls_in_reports", "tet_compare_mode", "hidden_sections", "tet_2027")

# Các kỳ của từng lần xem, VIẾT TAY theo đặc tả §3.3 – §3.4 (năm TC từ tháng 5; mùa Tết từ 01/11 đến mùng 1 — 29/01/2025, 17/02/2026,
# 06/02/2027; so theo lịch dương). kd: năm nay, cùng kỳ, cả năm trước. dong: cặp các tháng đã trọn của Tổng quan. tet: mùa này đến
# hôm nay, cả mùa trước, mùa trước đến cùng ngày (dừng ở mùng 1). dongtet: cặp tháng trọn của Hàng Tết. None = không có cặp nào.
NTC_26 = ("2025-05-01", "2026-04-30")
MUA_26, MUA_25 = ("2025-11-01", "2026-02-17"), ("2024-11-01", "2025-01-29")
KY = {
	"2026-12-15 mốc 2026-04": {"kd": [("2026-05-01", "2026-12-15"), ("2025-05-01", "2025-12-15"), NTC_26],
		"dong": [("2026-05-01", "2026-11-30"), ("2025-05-01", "2025-11-30")],
		"tet": [("2026-11-01", "2026-12-15"), MUA_26, ("2025-11-01", "2025-12-15")],
		"dongtet": [("2026-11-01", "2026-11-30"), ("2025-11-01", "2025-11-30")]},
	"2026-11-12 mốc 2026-04": {"kd": [("2026-05-01", "2026-11-12"), ("2025-05-01", "2025-11-12"), NTC_26],
		"dong": [("2026-05-01", "2026-10-31"), ("2025-05-01", "2025-10-31")],
		"tet": [("2026-11-01", "2026-11-12"), MUA_26, ("2025-11-01", "2025-11-12")], "dongtet": None},
	"2026-10-31 mốc 2026-04": {"kd": [("2026-05-01", "2026-10-31"), ("2025-05-01", "2025-10-31"), NTC_26], "dong": None,
		"tet": [MUA_26, MUA_25, MUA_25], "dongtet": None},
	"2026-05-20 mốc 2026-04": {"kd": [("2026-05-01", "2026-05-20"), ("2025-05-01", "2025-05-20"), NTC_26], "dong": None,
		"tet": [MUA_26, MUA_25, MUA_25], "dongtet": None},
	"2026-04-20 mốc 2026-04": {"kd": [("2025-05-01", "2026-04-20"), ("2024-05-01", "2025-04-20"), ("2024-05-01", "2025-04-30")],
		"dong": [("2025-05-01", "2026-03-31"), ("2024-05-01", "2025-03-31")], "tet": [MUA_26, MUA_25, MUA_25], "dongtet": None},
	# Mùa ĐANG chạy cũng nằm ở hệ thống cũ
	"2026-01-10 mốc 2026-04": {"kd": [("2025-05-01", "2026-01-10"), ("2024-05-01", "2025-01-10"), ("2024-05-01", "2025-04-30")],
		"dong": [("2025-05-01", "2025-12-31"), ("2024-05-01", "2024-12-31")],
		"tet": [("2025-11-01", "2026-01-10"), MUA_25, ("2024-11-01", "2025-01-10")],
		"dongtet": [("2025-11-01", "2025-12-31"), ("2024-11-01", "2024-12-31")]},
	"2027-02-10 mốc 2026-04": {"kd": [("2026-05-01", "2027-02-10"), ("2025-05-01", "2026-02-10"), NTC_26],
		"dong": [("2026-05-01", "2027-01-31"), ("2025-05-01", "2026-01-31")],
		"tet": [("2026-11-01", "2027-02-06"), MUA_26, ("2025-11-01", "2026-02-06")],
		"dongtet": [("2026-11-01", "2027-01-31"), ("2025-11-01", "2026-01-31")]},
	"2027-04-15 mốc 2026-03": {"kd": [("2026-05-01", "2027-04-15"), ("2025-05-01", "2026-04-15"), NTC_26],
		"dong": [("2026-05-01", "2027-03-31"), ("2025-05-01", "2026-03-31")],
		"tet": [("2026-11-01", "2027-02-06"), MUA_26, ("2025-11-01", "2026-02-06")],
		"dongtet": [("2026-11-01", "2027-01-31"), ("2025-11-01", "2026-01-31")]},
	"2027-04-15 mốc 2026-02": {"kd": [("2026-05-01", "2027-04-15"), ("2025-05-01", "2026-04-15"), NTC_26], "dong": None,
		"tet": [("2026-11-01", "2027-02-06"), MUA_26, ("2025-11-01", "2026-02-06")],
		"dongtet": [("2026-11-01", "2027-01-31"), ("2025-11-01", "2026-01-31")]},
	"2027-01-15 mốc 2025-12": {"kd": [("2026-05-01", "2027-01-15"), ("2025-05-01", "2026-01-15"), NTC_26],
		"dong": [("2026-05-01", "2026-12-31"), ("2025-05-01", "2025-12-31")],
		"tet": [("2026-11-01", "2027-01-15"), MUA_26, ("2025-11-01", "2026-01-15")],
		"dongtet": [("2026-11-01", "2026-12-31"), ("2025-11-01", "2025-12-31")]},
}
KY.update({
	"2026-10-31 mốc 2026-03": KY["2026-10-31 mốc 2026-04"],
	"2026-12-15 mốc 2026-03": KY["2026-12-15 mốc 2026-04"],
	"2026-05-20 mốc 2026-03": KY["2026-05-20 mốc 2026-04"],
	"2026-12-15 mốc 2026-06": KY["2026-12-15 mốc 2026-04"],  # 05 và 06/2026 có số ở cả hai hệ thống
	"2026-04-20 mốc 2026-02": {**KY["2026-04-20 mốc 2026-04"], "dong": None},
	"2027-01-15 mốc 2025-06": {**KY["2027-01-15 mốc 2025-12"], "dong": None, "dongtet": None},  # cả mùa Tết 2026 không hệ thống nào có
	"2027-04-30 mốc 2026-04": {**KY["2027-02-10 mốc 2026-04"], "kd": [("2026-05-01", "2027-04-30"), NTC_26, NTC_26], "dong": None},
	# Căn theo Tết: cả hai mùa dừng ở mùng 1. Mùng 1 Tết 2027 là 20/02 (ô tet_2027): cùng ngày 20/02/2026 đã sau mùng 1 → trọn mùa trước.
	"2027-02-10 mốc 2026-04, căn theo Tết": {**KY["2027-02-10 mốc 2026-04"], "tet": [("2026-11-01", "2027-02-06"), MUA_26, MUA_26],
		"dongtet": None},
	"2027-04-15 mốc 2026-04, mùng 1 Tết 20/02": {**KY["2027-04-15 mốc 2026-03"],
		"tet": [("2026-11-01", "2027-02-20"), MUA_26, MUA_26], "dongtet": None},
	# Vừa sang năm tài chính mới: năm nay chưa bán đồng nào, hai kỳ trước đều nằm trên ERPNext — không chạm số cũ dù đang bật
	"2027-05-03 mốc 2026-04": {**KY["2027-04-15 mốc 2026-03"], "dong": None,
		"kd": [("2027-05-01", "2027-05-03"), ("2026-05-01", "2026-05-03"), ("2026-05-01", "2027-04-30")]},
	"2027-06-15, đang tắt": {**KY["2027-04-15 mốc 2026-03"], "dong": None, "dongtet": None,  # không số cũ → so thẳng
		"kd": [("2027-05-01", "2027-06-15"), ("2026-05-01", "2026-06-15"), ("2026-05-01", "2027-04-30")]},
})


def _them(w) -> None:
	"""Khách, mã, hoá đơn của KHACH_THEM / HANG_THEM / THEM: ghi vào DB và vào w.live (kỳ vọng); trả hàng: số âm như ERPNext."""
	import ls_fixture as F
	from seed import insert
	import frappe
	ten = {k["name"]: (k["customer_name"], k["customer_group"]) for k in F.SONG_KHACH}
	hang = {h["name"]: (h["item_name"], h["item_group"]) for h in F.SONG_HANG}
	for ma, ten_kh, nhom in KHACH_THEM:
		insert("Customer", name=ma, customer_name=ten_kh, customer_group=nhom, territory="Việt Nam")
		ten[ma] = (ten_kh, nhom)
	insert("Item Group", name=XSS_NHOM, item_group_name=XSS_NHOM)
	for ma, ten_mh, nhom in HANG_THEM:
		insert("Item", name=ma, item_code=ma, item_name=ten_mh, item_group=nhom, stock_uom="Hộp")
		hang[ma] = (ten_mh, nhom)
	for i, (ngay, kh, tra, ma, hop, gia, *tinh) in enumerate(THEM, 1):
		(ten_kh, nhom), (ten_mh, nhom_mh), dau = ten[kh], hang[ma], -1 if tra else 1
		tien, tinh = dau * hop * gia, tinh[0] if tinh else "Hà Nội"
		hd = insert("Sales Invoice", name=f"SI-KD-{i:03d}", docstatus=1, posting_date=ngay, posting_time="09:00:00", customer=kh,
			customer_name=ten_kh, customer_group=nhom, territory="Việt Nam", company="HGC", currency="VND", net_total=tien,
			base_net_total=tien, grand_total=tien, base_grand_total=tien, is_return=tra, is_opening="No", **{"custom_tỉnh": tinh})
		insert("Sales Invoice Item", name=f"SII-KD-{i:03d}", parent=hd, parenttype="Sales Invoice", parentfield="items", idx=1,
			docstatus=1, item_code=ma, item_name=ten_mh, item_group=nhom_mh, qty=dau * hop, stock_qty=dau * hop, conversion_factor=1,
			uom="Hộp", stock_uom="Hộp", rate=gia, net_rate=gia, amount=tien, net_amount=tien, base_net_amount=tien)
		w.live.append({"date": datetime.date.fromisoformat(ngay), "invoice": hd, "customer": kh, "customer_name": ten_kh,
			"customer_group": nhom, "item_code": ma, "item_name": ten_mh, "item_group": nhom_mh, "amount": tien, "qty": dau * hop,
			"is_return": tra, "province": tinh or "Khác"})
	w.customer_group.update({ma: nhom for ma, _t, nhom in KHACH_THEM})
	w.item_group.update({ma: nhom for ma, _t, nhom in HANG_THEM})
	w.old_item_group.update(NHOM_CU)
	w.derive()
	frappe.db.sql("UPDATE `tabBC Sales History Customer` SET customer_name = %s WHERE name = %s",
		(XSS_KHACH_CU, w.docnames["customers"]["NPP Thử Nghiệm E"]))
	frappe.db.sql("UPDATE `tabBC Sales History Item` SET item_name = %s, item_code = %s WHERE name = %s",
		(XSS_MA_CU, SO_MA_CU, w.docnames["items"]["MH03"]))
	for ma, nhom in NHOM_CU.items():
		frappe.db.sql("UPDATE `tabBC Sales History Item` SET old_group = %s WHERE name = %s", (nhom, w.docnames["items"][ma]))


# ─── Số tính tay từ dòng trần ─────────────────────────────────────────────────
def _so(w, ky, **loc) -> dict:
	"""{khoá: (bán ra, trả về, hộp)} của kỳ: số cũ + số mới, mỗi bên làm tròn như số công bố. Khoá None = tổng."""
	import ls_seed as S
	cu_loc = dict(loc)
	song_loc = {k: v for k, v in loc.items() if k != "mode"}
	cu, moi = S.naive_hist(w, *ky, **cu_loc), S.naive_live(w, *ky, **song_loc)
	ra = {}
	for ben in (cu, moi):
		for khoa, so in [(None, ben["total"]), *ben["rows"].items()]:
			p, x = S.published(so), ra.setdefault(khoa, [0, 0, 0])
			x[0] += p["sales"]
			x[1] += p["returns"]
			x[2] = round(x[2] + p["qty"], 3)
	return ra


def _nhom(w, ky) -> dict:
	"""{nhóm hàng: bán ra} của kỳ. Như _so nhưng cộng số CHƯA làm tròn của các mã cùng nhóm rồi mới làm tròn từng bên."""
	import ls_seed as S
	cu = {f"ls:{dn}": NHOM_MA_CU[ma] for ma, dn in w.docnames["items"].items() if ma in NHOM_MA_CU}
	ra = {}
	for ben in (S.naive_hist(w, *ky, by="item"), S.naive_live(w, *ky, by="item")):
		gom = {}
		for ma, so in ben["rows"].items():
			nhom = cu[ma] if ma in cu else w.item_group[ma]
			gom[nhom] = gom.get(nhom, 0) + so["sales"]
		for nhom, ban in gom.items():
			ra[nhom] = ra.get(nhom, 0) + S.round_half(ban)
	return {nhom: ban for nhom, ban in ra.items() if ban}


def ky_vong(w) -> dict:
	"""Mỗi lần xem của KY: tổng ba kỳ + cặp tháng trọn (kd, kênh), từng tháng, từng khách của hai bảng Hàng Tết, từng mã hàng (mã cũ
	chưa khớp: "cũ:<mã cũ>"), số hộp cả mùa Tết trước của từng mã đang dùng; bán ra từng tỉnh, nhóm hàng, khách ở ba kỳ rồi cặp tháng
	trọn. Khoá "tháng", cho màn Theo ngày: số cũ cả tháng, {YYYY-MM: {kênh ("" = mọi kênh): [bán ra, trả về]}}. Khoá "khách":
	{mã: tên}."""
	from ls_fixture import so_ngay
	moc, ra = w.cutover, {}
	ma_cu = {f"ls:{v}": f"cũ:{SO_MA_CU if k == 'MH03' else k}" for k, v in w.docnames["items"].items()}
	for ten, k in KY.items():
		w.cutover = ten.split(" mốc ")[1][:7] if " mốc " in ten else ""  # đang tắt: không số cũ nào được cộng
		nay, truoc, ky_ban = k["kd"][0], k["kd"][2], [*k["kd"], *(k["dong"] or [])]
		tong = lambda ds, **loc: [_so(w, x, **loc)[None] for x in ds] if ds else None  # noqa: E731
		khach = lambda ds, c: [{ma: x[0] - x[1] for ma, x in _so(w, y, kind="tet", by="customer", channels=c, mode="current").items()
			if ma} for y in ds] if ds else None  # noqa: E731
		ma = lambda ds, **loc: [{ma_cu.get(m, m): x[2] for m, x in _so(w, y, by="item", **loc).items() if m} for y in ds]  # noqa: E731
		ban = lambda ds, by: [{m: x[0] for m, x in _so(w, y, by=by).items() if m and x[0]} for y in ds]  # noqa: E731
		ra[ten] = {
			"tong": tong(k["kd"]), "dong": tong(k["dong"]),
			"kenh": [{c: x[:2] for c, x in _so(w, y, by="channel").items() if c} for y in k["kd"]],
			"dongkenh": [{c: x[:2] for c, x in _so(w, y, by="channel").items() if c} for y in k["dong"]] if k["dong"] else None,
			"thang": [{t: x[:2] for t, x in _so(w, y, by="period").items() if t} for y in (nay, truoc)],
			"npp": khach(k["tet"], "npp"), "mt": khach(k["tet"], "mt"),
			"dongnpp": khach(k["dongtet"], "npp"), "dongmt": khach(k["dongtet"], "mt"),
			"ma": ma(k["kd"][:2]),
			"hang": {m: x[2] for m, x in _so(w, k["tet"][1], kind="tet", by="item").items() if m and not m.startswith("ls:")},
			"tinh": ban(ky_ban, "province"), "nhom": [_nhom(w, y) for y in ky_ban], "khach": ban(ky_ban, "customer"),
		}
	w.cutover = moc
	cu = {f"ls:{dn}": XSS_KHACH_CU if ten == "NPP Thử Nghiệm E" else ten for ten, dn in w.docnames["customers"].items()}
	ra["khách"] = {**cu, **w.customer_name, **{ma: ten for ma, ten, _n in KHACH_THEM}}
	ra["tháng"] = {t: {c or "": x[:2] for c, x in _so(w, (f"{t}-01", f"{t}-{so_ngay(t)}"), by="channel").items()} for t in THANG_CU}
	return ra


def seed(bat: bool, tep: str | None) -> None:
	import ls_fixture as F
	import ls_seed as S
	import frappe
	w = S.world(live=True, publish=bat, cutover="2026-04", them=F.LE, tet_dates={**S.TET_SEED, 2028: "2028-01-26"})
	_them(w)
	frappe.db.commit()
	frappe.cache().store.clear()
	if tep:
		with open(tep, "w", encoding="utf-8") as f:
			json.dump(ky_vong(w), f, ensure_ascii=False)
	so = frappe.db.sql("SELECT COUNT(*) FROM `tabBC Sales History`")[0][0]
	print(f"công tắc {'BẬT' if bat else 'TẮT'}: {so} dòng số cũ · "
		f"{frappe.db.sql('SELECT COUNT(*) FROM `tabSales Invoice`')[0][0]} hoá đơn")


def xoa_so_cu() -> None:
	import seed  # noqa: F401  (đường dẫn các app)
	import frappe
	from bc.api import ls_nap
	frappe.session.user = "Administrator"
	frappe.db.sql("DELETE FROM `tabVersion`")  # Frappe giả đánh số bản ghi mới lại từ 1 ở mỗi tiến trình: tránh trùng bản của lượt seed
	ls_nap.clear()
	frappe.db.commit()
	print(f"số cũ còn {frappe.db.sql('SELECT COUNT(*) FROM `tabBC Sales History`')[0][0]} dòng")


def dat(cap: list) -> None:
	import seed  # noqa: F401
	import frappe
	for x in cap:
		o, _, v = x.partition("=")
		if o not in DAT:
			sys.exit(f"ô lạ: {o} (có: {', '.join(DAT)})")
		if o == "tet_2027":
			frappe.db.sql("UPDATE `tabBC Tet Date` SET tet_date = %s WHERE year = 2027", (v,))
		else:
			frappe.db.set_single_value("BC Settings", o, v)
	frappe.db.commit()
	print("đã đặt " + " ".join(cap))


def serve(cong: int, ngay: str | None) -> None:
	import server
	import frappe
	import frappe.utils
	if ngay:
		frappe.utils.FAKE_TODAY = datetime.date.fromisoformat(ngay)
	frappe.session.user = os.environ.get("BC_UI_USER") or frappe.session.user
	goc = os.environ.get("BC_UI_GOC")
	if goc:  # trang www/bc.html và mọi tệp giao diện của bản cũ; mã Python đã nạp ở trên vẫn là bản đang thử
		server.ROOT, server.PUBLIC = goc, os.path.join(goc, "bc", "public", "bc")
	server.H.timeout = 2  # một luồng: kết nối Chrome mở sẵn rồi để không chẳng được giữ cả máy chủ (như seed_ui_ls.py)
	srv = server.serve(cong)
	print(f"http://127.0.0.1:{srv.server_address[1]}/bc hôm nay={frappe.utils.nowdate()} vai={frappe.session.user}", flush=True)
	srv.serve_forever()


if __name__ == "__main__":
	lenh, con = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
	if lenh == "seed" and len(con) < 2:
		seed(True, con[0] if con else None)
	elif lenh == "seed-tat" and not con:
		seed(False, None)
	elif lenh == "xoa-so-cu" and not con:
		xoa_so_cu()
	elif lenh == "dat" and con:
		dat(con)
	elif lenh == "serve" and len(con) in (1, 2):
		serve(int(con[0]), con[1] if len(con) == 2 else None)
	else:
		sys.exit("dùng: seed_ui_ls_kd.py seed [tệp.json] | seed-tat | xoa-so-cu | dat <ô>=<giá trị>… | serve <cổng> [YYYY-MM-DD]")

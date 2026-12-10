"""Seed cho kiểm giao diện màn Kinh doanh › Theo ngày (ui_ngay.mjs): hoá đơn bán THẬT (`tabSales Invoice`) — màn đọc qua
bc.api.kd.get_daily_report + get_orders thật. Hôm nay giả 27/10/2026 (frappe.utils.FAKE_TODAY của bộ thử).

BC_TEST_DB=bc_test_kd_ngay_ui python3 -B seed_ui_ngay.py

- Tháng 10/2026 (tháng hiện tại, đã qua 27/31 ngày → bảng ngày 3 trang): đủ 5 kênh, hoá đơn trả, Chủ nhật có bán (04, 11),
  Chủ nhật không hoá đơn (18), Chủ nhật CHỈ có hoá đơn trả (25), ngày không hoá đơn (06, 13), hoá đơn ghi ngày sau hôm nay
  (29, 30 — có trong tổng tháng, không có trong bảng ngày), 15 khách (bảng khách 2 trang), ngày 27/10 có 16 hoá đơn (thẻ
  đơn hàng 2 trang, có hoá đơn 08:05 — máy chủ trả giờ "8:05:"), hoá đơn opening / nháp / đã huỷ (không được hiện); ngày
  26/10 có một hoá đơn ghi tên pháp nhân RẤT DÀI (thẻ đơn hàng phải xuống dòng tên, không đẩy cột Giá trị / Loại / Giờ ra
  ngoài thẻ).
- Khách: tên có HTML (`<img onerror>` — phải hiện thành chữ), tên hồ sơ khác tên ghi trên hoá đơn (bảng khách theo hồ sơ,
  thẻ đơn hàng theo hoá đơn), khách không còn hồ sơ (hiện mã), khách chỉ có hoá đơn trả, nhóm khách ngoài mọi cây (→ Khác).
- Tháng 9/2026 đủ tháng (kỳ so của tháng 10, luỹ kế tháng trước; có ngày 28–30 nằm ngoài kỳ so 27 ngày); tháng 8 chỉ có
  NPP (tháng 9 lọc MT → tăng trưởng "—"); tháng 7 KHÔNG có hoá đơn; tháng 11 chưa bắt đầu (có một hoá đơn ghi trước ngày);
  tháng 1/2025 nằm ngoài 18 tháng của ô chọn.
"""
from seed import bc_settings, insert, reset, single

import test_channel

XSS = "Đại lý <img src=x onerror=window.__xss=1> Bắc Ninh"
TEN_MOI, TEN_CU = "Siêu thị Đông Anh (tên mới)", "Siêu thị ĐA tên cũ"
# Tên pháp nhân ghi trên hoá đơn ngày 26/10 của KH-M03 (hồ sơ khách vẫn là "BigC Thăng Long")
TEN_DAI = ("CÔNG TY TNHH MỘT THÀNH VIÊN THƯƠNG MẠI DỊCH VỤ VÀ PHÂN PHỐI HÀNG TIÊU DÙNG BIGC THĂNG LONG — CHI NHÁNH "
	"HÀ NỘI")
NHOM_LA = "Nhóm ngoài cây"
# (mã khách, tên trên hồ sơ khách | None = không còn hồ sơ, nhóm khách ghi trên hoá đơn)
KHACH = [
	("KH-N01", "NPP Phố Hiến", "NPP"), ("KH-N02", "NPP Đông Đô", "NPP"), ("KH-N03", "NPP Hải Phòng", "NPP"),
	("KH-N04", "NPP Thanh Hoá", "NPP"), ("KH-N05", XSS, "NPP"),
	("KH-M01", "Co.op Mart Hà Đông", "Co.op"), ("KH-M02", TEN_MOI, "Co.op"), ("KH-M03", "BigC Thăng Long", "Co.op"),
	("KH-D01", "Lữ hành Sao Việt", "Du lịch"), ("KH-D02", "Du lịch Phố Cổ", "Du lịch"),
	("KH-S01", "Showroom Hàng Bông", "Showroom HN"), ("KH-S02", "Showroom Tràng Tiền", "Showroom HN"),
	("KH-L01", "Khách lẻ quầy", "Khách lẻ"), ("KH-L02", None, "Khách lẻ"),
	("KH-L03", "Đối tác nhóm lạ", NHOM_LA),  # chỉ có hoá đơn trả
]
_n = {"i": 0}


def tien(i, day):
	"""Tiền hàng của khách thứ i ngày `day` (có phần lẻ để soi làm tròn)."""
	return (3 + (i * 7 + day * 5) % 19) * 1_250_000 + (i * 37 + day) * 1_111 + 0.5 * (i % 2)


def gio(i, day):
	return f"{8 + (i * 3 + day) % 9:02d}:{(i * 17 + day * 7) % 60:02d}:00"


def don(ngay, i, so_tien, tra=0, gio_="10:00:00", ds=1, mo="No", name=None):
	"""Một Sales Invoice của khách thứ i; hoá đơn trả ghi ÂM như ERPNext."""
	ma, ten, nhom = KHACH[i]
	_n["i"] += 1
	ten_hd = TEN_CU if ma == "KH-M02" else TEN_DAI if (ma, ngay) == ("KH-M03", "2026-10-26") else (ten or ma)
	return insert("Sales Invoice", name=name or f"{'TR' if tra else 'HD'}-{ngay[2:4]}{ngay[5:7]}{ngay[8:10]}-{_n['i']:04d}",
		docstatus=ds, posting_date=ngay, posting_time=gio_, customer=ma, customer_name=ten_hd, customer_group=nhom,
		net_total=-so_tien if tra else so_tien, grand_total=(-so_tien if tra else so_tien) * 1.08, is_return=tra,
		is_opening=mo, company="HGC", territory="Hà Nội")


def seed():
	reset()
	bc_settings()
	for n, p, lft, rgt in test_channel.GROUPS:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lft, rgt=rgt,
			is_group=int(rgt - lft > 1))
	single("PKD Settings", kenh_npp="Nhà phân phối", kenh_mt="Siêu thị", kenh_dulich="Du lịch", kenh_showroom="Showroom")
	for ma, ten, nhom in KHACH:
		if ten:
			insert("Customer", name=ma, customer_name=ten, customer_group=nhom if nhom != NHOM_LA else "Khách lẻ")

	# ── Tháng 10/2026 (hôm nay giả 27/10) ──
	for day in range(1, 27):
		if day in (6, 13, 18, 25):  # không bán: 06, 13 ngày thường; 18 + 25 Chủ nhật (25 chỉ có hoá đơn trả ở dưới)
			continue
		for i in range(14):  # khách thứ 15 (KH-L03) chỉ có hoá đơn trả
			if (day + i) % (2 + i % 3) == 0:
				don(f"2026-10-{day:02d}", i, tien(i, day), gio_=gio(i, day))
	for day, i, t in ((3, 0, 4_500_000), (9, 5, 2_200_000), (10, 14, 1_350_000), (14, 10, 1_100_000), (20, 1, 6_600_000),
			(25, 12, 900_000)):
		don(f"2026-10-{day:02d}", i, t, tra=1, gio_=gio(i, day + 3))
	# Hôm nay 27/10: 14 hoá đơn bán đủ 5 kênh + 2 hoá đơn trả → thẻ đơn hàng 2 trang; hoá đơn đầu ngày 08:05
	for i in range(14):
		don("2026-10-27", i, tien(i, 27), gio_="08:05:00" if i == 0 else f"{8 + i // 2:02d}:{(i * 23) % 60:02d}:00")
	don("2026-10-27", 0, 3_300_000, tra=1, gio_="15:20:00")
	don("2026-10-27", 8, 1_700_000, tra=1, gio_="09:05:00")
	# Không được tính / hiện: opening, nháp, đã huỷ
	don("2026-10-27", 1, 999_000_000, mo="Yes", name="HD-OPENING")
	don("2026-10-27", 2, 888_000_000, ds=0, name="HD-NHAP")
	don("2026-10-27", 3, 777_000_000, ds=2, name="HD-HUY")
	# Hoá đơn ghi ngày sau hôm nay: có trong tổng tháng và bảng khách cả tháng, không có trong bảng ngày
	don("2026-10-29", 0, 40_000_000)
	don("2026-10-30", 5, 5_000_000, tra=1)

	# ── Tháng 9/2026 đủ tháng (13 khách; có ngày 28–30 ngoài kỳ so 27 ngày) ──
	for day in range(1, 31):
		for i in range(13):
			if (day + 2 * i) % 5 == 0:
				don(f"2026-09-{day:02d}", i, round(tien(i, day) * 0.9), gio_=gio(i, day))
	don("2026-09-05", 2, 3_000_000, tra=1)
	don("2026-09-22", 6, 1_500_000, tra=1)
	# ── Tháng 8/2026: chỉ NPP (tháng 9 lọc kênh khác → kỳ trước 0 → tăng trưởng "—") ──
	for day, i in ((3, 0), (12, 1), (20, 0)):
		don(f"2026-08-{day:02d}", i, tien(i, day) * 4)
	# ── Tháng 7/2026: không hoá đơn. Tháng 11/2026 chưa bắt đầu (một hoá đơn ghi trước ngày). Tháng 1/2025: ngoài 18 tháng ──
	don("2026-11-03", 0, 12_000_000)
	don("2025-01-15", 0, 12_000_000)
	don("2025-01-15", 5, 8_000_000)
	print("seeded ngay")


if __name__ == "__main__":
	seed()

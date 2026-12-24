"""Bộ thử "Lịch sử bán hàng": file bảng phân tích cũ GIẢ — tên và số đều bịa, cách mã hoá đúng như file thật
(khối RAW, dãy số hệ 36, khoá tháng × khách × mã ghi theo độ lệch). Không DB, không mạng, không đồng hồ: gọi bao
nhiêu lần cũng ra đúng một bộ (nhiễu lấy từ crc32 với hạt giống cố định HAT).

API (ổn định — các bộ thử ls khác dựa vào)
───────────────────────────────────────────
  du_lieu() → {"raw":       RAW (dict) đã mã hoá — đưa cho bc.api._ls_doc.giai_ma, hoặc ghi ra file rồi nạp,
               "rows":      dòng TRẦN đúng thứ tự file: [{month, customer, item, sales, returns, net, qty, cartons}]
                            — month "YYYY-MM", customer = tên cũ, item = mã cũ, tiền tính bằng ĐỒNG (số nguyên),
                            net = sales − returns, qty = hộp ròng, cartons = thùng,
               "months":    ["2023-01" … "2026-06"],
               "customers": [{name, group, province}]              (thứ tự file = vị trí),
               "items":     [{code, name, group, per_carton}],
               "grps", "tinhs", "nhoms": nhãn cũ theo thứ tự file}
      Mỗi lần gọi trả một bản MỚI (sửa thoải mái). Số kỳ vọng: tự tính từ "rows" bằng hàm riêng của bộ thử.
  dong(month, customer, item, sales, returns=0, qty=0, cartons=0) → một dòng trần (tự tính net).
  them_dong(bo, them) → bộ như du_lieu() có thêm các dòng trần `them` (khách, mã đã có trong bộ; tháng nào cũng được,
      kể cả trước / sau bộ — file có thể nhảy cách tháng), RAW mã hoá lại. Để dựng "dòng ghi sai ngày".
  theo_thang(rows) → ({tháng: bán ra}, {tháng: số dòng});  trung_vi(ds) (phân số);  thang_deu(ban, so_dong=None);
  bat_dau_deu(ban, so_dong=None, moi=False): luật "bán đều" của §3.1 viết lại NGÂY THƠ từ câu chữ, để đối chiếu với
      bc.api._ls_doc.thang_ban_deu / thang_dau_deu và tính kỳ vọng cho các bộ thử có DB — không dùng chung code với app.
  ma_hoa(rows, months, customers, items, grps=None, tinhs=None, nhoms=None, sap_xep=True, ic=True) → RAW
      Mã hoá một bộ bất kỳ (biến thể của bộ mặc định, hay bộ tự viết). sales / returns phải chia hết cho 1000 và
      net (nếu có) phải bằng sales − returns — sai thì ValueError.
      sap_xep=False giữ nguyên thứ tự dòng đưa vào (để dựng file xếp lùi / lặp dòng); per_carton None → null.
      File hỏng kiểu khác: sửa thẳng RAW trả về (dict thường: raw["custs"][3] = …, del raw["F"]["rev"] …).
  trang_html(raw) → str: trang HTML nhỏ dáng như file thật (khối `<script>const RAW={…};</script>` nằm giữa các
      thẻ script và chữ khác).
  ghi_html(raw, thu_muc, ten="bang_cu_thu.html") → đường dẫn      } thu_muc do bộ thử cấp (tempfile) — KHÔNG được
  ghi_json(raw, thu_muc, ten="bang_cu_thu.json", bom=False) → đường dẫn } nằm trong repo (hàm từ chối).
  lon(so_dong=150_000, so_khach=1_800, so_ma=240, so_thang=101) → {"raw", "totals"}: RAW lớn cỡ file thật cho phép
      thử tốc độ; totals = {rows, sales, returns, net, qty, cartons} tính lúc sinh (không qua bộ giải mã).
  b36(n) → chuỗi hệ 36 (chữ thường, số âm có dấu trừ);  so_ngay("YYYY-MM") → số ngày của tháng.

Hằng: THANG, TET, MOC, NHOM_KHACH, NHOM_HANG, TINH, TEN_NFD, MUC_NGAY, BAN_RA, NAM_TC, THANG_TRON, THANG_CAT,
      DONG_TRA_AM, TINH_MOI, NHOM_KHACH_SONG, SONG_KHACH, SONG_HANG, KHOP_KHACH, KHOP_HANG, LE (xem từng hằng bên dưới).

Nội dung bộ mặc định (3.249 dòng; bộ nạp ghi từng mẻ 500)
───────────────────────────────────────────────────────────
- 42 tháng 2023-01 → 2026-06. Năm tài chính bc bắt đầu tháng 5: NTC 2022–23 chỉ có 4 tháng cuối (không trọn), ba
  NTC trọn 2023–24, 2024–25, 2025–26, rồi "đuôi" 2026-05 và 2026-06 chỉ có vài dòng nhỏ (bán ra 62 triệu và 15
  triệu, có trả về) → mốc gợi ý (suggested cutover) = MOC = "2026-04".
- Bán ra cả tháng = số ngày của tháng × MUC_NGAY[tháng] triệu đồng (BAN_RA) — số tròn, cộng tay được; bán ra từng
  nhóm khách cũ = tỷ lệ cố định của NTC (_TY_LE: NPP / MT / Du lịch / Showroom / Khác) × bán ra tháng. Hai tháng
  ghi sẵn: cả tháng ở THANG_TRON, phần đầu tháng ở THANG_CAT — 2025-10 (27/31 tháng = 2.700 triệu) và 2025-12
  (15/31 tháng = 3.000 triệu).
- MỌI dòng: bán ra, trả về (nghìn đồng) và số hộp đều chia hết cho SỐ NGÀY của tháng → cắt tháng theo tỷ lệ ngày
  (d/N) ra số nguyên ở mọi cách gom (kênh, khách, mã, loại hàng), không dính làm tròn. Riêng 2026-02 (tháng Tết,
  mùng 1 = ngày 17, tháng 28 ngày): bán ra và hộp còn chia hết cho 17, trả về chia hết cho 11 → quy ước tháng Tết
  (bán: phần ngày ≤ 17 chia 17; trả: phần ngày > 17 chia 11) cũng ra số nguyên.
- 30 khách cũ, đủ 5 nhóm (mỗi nhóm ≥ 4 khách); phần lớn có dòng ở mọi tháng 2023-01 → 2026-04; có khách nghỉ sớm
  (hết 2024-03, 2025-08, 2025-10) và khách mới (từ 2024-07, từ 2025-11). Tên: cặp chỉ khác dấu (Lan / Lân,
  Tam / Tâm), cặp chỉ khác hoa thường + dấu cách (Showroom thử 02), tên viết HOA, tên không dấu, một tên lưu dạng
  NFD (không chuẩn NFC). Tỉnh: tên 63 tỉnh cũ (có tỉnh đã sáp nhập) và "(không rõ)".
- 16 mã hàng: nhóm "Hàng TTết" (gõ sai, như hệ thống cũ), "Hàng truyền thống", "Sản phẩm", "Hộp" (bao bì); mã có
  dấu cách + chữ thường + chữ Việt ("mh 07 thử"), mã có dấu ("MH08-ĐẶC"), hai mã trùng tên hàng (MH14, MH15), mã
  giả "(không rõ)"; hộp/thùng có số 0; mã dừng bán (MH10 hết 2024-12, MH15 hết 2025-08) và mã mới (MH12 từ 2025-01).
- Hàng Tết (4 mã nhóm "Hàng TTết") chỉ có dòng trong mùa: tháng 11 → tháng có Tết (TET: 22/01/2023, 10/02/2024,
  29/01/2025, 17/02/2026); trả về hàng Tết ghi một ít ngay trong tháng Tết, phần lớn ở THÁNG SAU tháng Tết thành
  dòng chỉ có trả về (bán ra 0, thực bán âm, hộp âm).
- Đúng một dòng có trả về ÂM (ret > 0 trong file): DONG_TRA_AM.

Bản ghi "đang dùng" khuyến nghị cho các bộ thử có DB: SONG_KHACH, SONG_HANG; kết quả khớp phải ra: KHOP_KHACH,
KHOP_HANG (viết tay theo đặc tả §4.1; từng bản ghi đặc biệt để làm gì ghi ngay cạnh nó).
"""
from __future__ import annotations

import calendar
import json
import os
import unicodedata
import zlib
from fractions import Fraction

from paths import BC_ROOT, HERE

HAT = 20260  # hạt giống cố định của phần nhiễu


def so_ngay(thang: str) -> int:
	return calendar.monthrange(int(thang[:4]), int(thang[5:7]))[1]


def _nfd(s: str) -> str:
	return unicodedata.normalize("NFD", s)


# ═══ Danh mục cũ ═════════════════════════════════════════════════════════════
THANG = [f"{y}-{m:02d}" for y in range(2023, 2027) for m in range(1, 13) if (y, m) <= (2026, 6)]
TET = {2023: "2023-01-22", 2024: "2024-02-10", 2025: "2025-01-29", 2026: "2026-02-17"}  # mùng 1 Tết
MOC = "2026-04"  # mốc gợi ý phải ra từ bộ mặc định (tháng cuối còn bán ra ≥ 10 % trung vị)
NHOM_KHACH = ["NPP", "MT", "Du lịch", "Showroom", "Khác"]
NHOM_HANG = ["Hàng TTết", "Hàng truyền thống", "Sản phẩm", "Hộp"]
# Tên 63 tỉnh CŨ (một phần) + chỗ trống của hệ thống cũ. "Sóc Trăng" không khách nào dùng.
TINH = ["Hà Nội", "Hải Dương", "Hải Phòng", "Bắc Giang", "Bắc Ninh", "TP. Hồ Chí Minh", "Bình Dương", "Đà Nẵng",
	"Quảng Nam", "Nghệ An", "Thanh Hóa", "Quảng Ninh", "Thừa Thiên Huế", "Khánh Hòa", "Lào Cai", "Yên Bái", "Hà Nam",
	"Hà Giang", "Cần Thơ", "Sóc Trăng", "(không rõ)"]

TEN_NFD = _nfd("Lữ hành thử 02")  # tên lưu KHÔNG chuẩn NFC (file thật có một tên như vậy)

# (tên cũ, nhóm cũ, tỉnh cũ, trọng số, có dòng từ tháng, đến hết tháng)
_KHACH = [
	("NPP Thử Nghiệm A", "NPP", "Hà Nội", 10, None, None),
	("NPP THỬ NGHIỆM  B", "NPP", "Hải Dương", 8, None, None),  # viết HOA, hai dấu cách
	("NPP Thu Nghiem C", "NPP", "Bắc Giang", 6, None, None),  # không dấu
	("NPP Thử Nghiệm D", "NPP", "TP. Hồ Chí Minh", 6, None, None),
	("NPP Thử Nghiệm E", "NPP", "Đà Nẵng", 5, None, "2025-08"),  # nghỉ giữa NTC 2025–26
	("NPP Thử Nghiệm F", "NPP", "Quảng Nam", 5, "2024-07", None),  # khách mới từ 07/2024
	("NPP Thử Nghiệm G", "NPP", "Nghệ An", 4, None, None),
	("NPP Thử Nghiệm H", "NPP", "Thanh Hóa", 4, None, "2024-03"),  # nghỉ hẳn: không có gì ở 2 NTC gần nhất
	("Siêu thị thử 01", "MT", "Hà Nội", 8, None, None),
	("Siêu thị thử 02", "MT", "TP. Hồ Chí Minh", 7, None, None),
	("Siêu thị thử 03", "MT", "Bình Dương", 5, None, None),
	("Siêu thị thử 04", "MT", "Hải Phòng", 4, None, "2025-10"),
	("Siêu thị thử Tam", "MT", "Hà Nội", 3, None, None),  # cặp chỉ khác dấu …
	("Siêu thị thử Tâm", "MT", "Bắc Ninh", 3, None, None),  # … với dòng trên
	("Lữ hành thử 01", "Du lịch", "Quảng Ninh", 6, None, None),
	(TEN_NFD, "Du lịch", "Thừa Thiên Huế", 5, None, None),
	("Lữ hành thử 03", "Du lịch", "Khánh Hòa", 4, "2025-11", None),  # khách mới từ 11/2025
	("Lữ hành thử 04", "Du lịch", "Lào Cai", 3, None, None),
	("Lữ hành thử 05", "Du lịch", "Yên Bái", 3, None, None),
	("Showroom thử 01", "Showroom", "Hà Nội", 6, None, None),
	("Showroom thử 02", "Showroom", "Hà Nội", 4, None, None),  # cặp chỉ khác hoa thường + dấu cách …
	("SHOWROOM  THỬ 02", "Showroom", "Hà Nội", 3, None, None),  # … với dòng trên
	("Showroom thử 03", "Showroom", "Hải Phòng", 4, None, None),
	("Showroom thử 04", "Showroom", "Hà Nam", 3, None, None),
	("Khách thử 001", "Khác", "(không rõ)", 5, None, None),
	("Khách thử 002", "Khác", "Hà Giang", 4, None, None),
	("Khách thử Lan", "Khác", "Hà Nội", 3, None, None),  # cặp chỉ khác dấu …
	("Khách thử Lân", "Khác", "Hà Nội", 4, None, None),  # … với dòng trên (ví dụ của đặc tả)
	("Khách thử Đà Nẵng 01", "Khác", "(không rõ)", 3, None, None),  # tỉnh trống, tên có tên tỉnh
	("Khách thử 003", "Khác", "Cần Thơ", 3, None, None),
]

# (mã cũ, tên hàng cũ, nhóm cũ, hộp/thùng, trọng số, giá nghìn đồng/hộp — chỉ để chia số hộp, có dòng từ, đến hết)
_HANG = [
	("MH01", "Bánh thử Tết hộp 250g", "Hàng TTết", 20, 6, 150, None, None),
	("MH02", "Bánh thử Tết hộp 500g", "Hàng TTết", 10, 4, 250, None, None),
	("MH03", "Giỏ quà thử Tết", "Hàng TTết", 4, 3, 400, None, None),
	("MH04", "Bánh thử Tết hộp thiếc", "Hàng TTết", 0, 2, 300, None, None),
	("MH05", "Bánh thử truyền thống 200g", "Hàng truyền thống", 30, 5, 60, None, None),
	("MH06", "Bánh thử truyền thống 400g", "Hàng truyền thống", 15, 4, 90, None, None),
	("mh 07 thử", "Bánh thử khay 300g", "Hàng truyền thống", 12, 3, 75, None, None),  # dấu cách, chữ thường, chữ Việt
	("MH08-ĐẶC", "Bánh thử đặc biệt 350g", "Hàng truyền thống", 0, 2, 80, None, None),  # mã có dấu
	("MH09", "Bánh thử dừa 300g", "Hàng truyền thống", 12, 2, 70, None, None),
	("MH10", "Bánh thử cũ 150g", "Hàng truyền thống", 40, 2, 40, None, "2024-12"),  # dừng bán
	("MH11", "Kẹo thử 100g", "Sản phẩm", 50, 2, 25, None, None),
	("MH12", "Trà thử 50g", "Sản phẩm", 0, 2, 45, "2025-01", None),  # mã mới
	("MH13", "Hộp thử rỗng 250g", "Hộp", 100, 1, 5, None, None),  # bao bì
	("MH14", "Bánh thử gấc 200g", "Hàng truyền thống", 24, 1, 55, None, None),  # trùng tên hàng …
	("MH15", "Bánh thử gấc 200g", "Hàng truyền thống", 24, 1, 55, None, "2025-08"),  # … với dòng trên; dừng bán
	("(không rõ)", "Hàng thử không rõ mã", "Sản phẩm", 0, 1, 50, None, None),  # mã giả
]
_VT_KHACH = {k[0]: i for i, k in enumerate(_KHACH)}
_VT_HANG = {h[0]: i for i, h in enumerate(_HANG)}
_MA_TET = [0, 1, 2, 3]  # 4 mã nhóm "Hàng TTết": chỉ có dòng trong mùa Tết
_MA_QUAY = [4, 5, 6, 7, 8, 10, 12, 13]  # mã thường bán quanh năm, chia vòng cho các khách
_MA_THEM = {  # mã có thời hạn / mã giả: khách mua ghi rõ
	"MH10": ("NPP Thử Nghiệm A", "NPP Thử Nghiệm H", "Siêu thị thử 02", "Khách thử 002"),
	"MH12": ("NPP Thử Nghiệm A", "NPP THỬ NGHIỆM  B", "Siêu thị thử 01", "Lữ hành thử 01", "Showroom thử 01"),
	"MH15": ("NPP Thu Nghiem C", "Siêu thị thử 03"),
	"(không rõ)": ("Khách thử 001", "NPP Thử Nghiệm D"),
}
_SO_MA_THUONG = {"NPP": 3, "MT": 3, "Du lịch": 2, "Showroom": 2, "Khác": 2}
_SO_MA_TET = {"NPP": 3, "MT": 2, "Du lịch": 2, "Showroom": 1, "Khác": 1}

# ═══ Chỉ tiêu từng tháng (số TRÒN — cộng tay được) ═══════════════════════════
# Bán ra bình quân MỖI NGÀY (triệu đồng): bán ra cả tháng = số ngày × mức này. Hai tháng đuôi ghi tay ở _DUOI.
MUC_NGAY = {
	"2023-01": 150, "2023-02": 40, "2023-03": 50, "2023-04": 50,
	"2023-05": 60, "2023-06": 60, "2023-07": 60, "2023-08": 70, "2023-09": 80, "2023-10": 80,
	"2023-11": 120, "2023-12": 180, "2024-01": 220, "2024-02": 100, "2024-03": 50, "2024-04": 60,
	"2024-05": 70, "2024-06": 70, "2024-07": 70, "2024-08": 80, "2024-09": 90, "2024-10": 90,
	"2024-11": 140, "2024-12": 200, "2025-01": 250, "2025-02": 60, "2025-03": 70, "2025-04": 70,
	"2025-05": 80, "2025-06": 80, "2025-07": 80, "2025-08": 90, "2025-09": 100, "2025-10": 100,
	"2025-11": 150, "2025-12": 200, "2026-01": 260, "2026-02": 153, "2026-03": 70, "2026-04": 80,
}
# Tỷ lệ bán ra theo nhóm khách cũ (%), theo năm tài chính bắt đầu tháng 5 (thứ tự NHOM_KHACH)
_TY_LE = {2022: (50, 30, 10, 6, 4), 2023: (52, 28, 10, 6, 4), 2024: (50, 30, 10, 6, 4), 2025: (48, 31, 11, 6, 4)}
# Trả về hàng thường mỗi ngày (nghìn đồng) = 2 % bán ra; riêng 2026-02 đặt tay cho chia hết 11
_TRA_THUONG = {t: x * 20 for t, x in MUC_NGAY.items()}
_TRA_THUONG["2026-02"] = 3_300
# Trả về hàng Tết mỗi ngày (nghìn đồng): trong tháng Tết (sau mùng 1) và tháng sau tháng Tết
_TRA_TET = {"2023-01": 1_000, "2023-02": 6_000, "2024-02": 3_000, "2024-03": 8_000, "2025-01": 200, "2025-02": 12_000,
	"2026-02": 2_200, "2026-03": 14_000}
_HOP_TRA = {"2026-02": 102}  # hộp trả về mỗi ngày đặt tay (mặc định = trả về / 50 nghìn đồng)
_BUOC = {"2026-02": (17, 11)}  # (bước bán ra + hộp, bước trả về) của số "mỗi ngày" — xem docstring
_HE_SO_TET = {"11": 15, "12": 40, "01": 60, "02": 30}  # sức mua hàng Tết theo tháng của mùa (hàng thường = 10)
_MUA = {t: nam for nam, ngay in TET.items() for t in THANG if f"{nam - 1}-11" <= t <= ngay[:7]}  # tháng bán hàng Tết
_SAU_TET = {THANG[THANG.index(ngay[:7]) + 1]: nam for nam, ngay in TET.items()}  # tháng sau tháng Tết → năm Tết
# Hai tháng sau mốc: ghi tay (đồng). (tháng, khách, mã, bán ra, trả về, hộp)
_DUOI = [
	("2026-05", "NPP Thử Nghiệm A", "MH01", 0, 15_500_000, -93),  # hàng Tết trả muộn
	("2026-05", "NPP Thử Nghiệm A", "MH05", 31_000_000, 0, 527),
	("2026-05", "Siêu thị thử 02", "MH06", 18_600_000, 3_100_000, 186),
	("2026-05", "Khách thử 001", "MH11", 12_400_000, 0, 496),
	("2026-06", "NPP Thử Nghiệm A", "MH05", 9_000_000, 0, 150),
	("2026-06", "Siêu thị thử 02", "MH02", 0, 6_000_000, -30),
	("2026-06", "Lữ hành thử 01", "MH06", 6_000_000, 0, 60),
]
DONG_TRA_AM = ("2024-08", "Khách thử 003", "MH14")  # dòng duy nhất có trả về âm (−310.000 đ)

# Bán ra từng tháng (đồng) theo thiết kế — bộ thử ls_doc kiểm Σ dòng trần đúng bằng bảng này
BAN_RA = {t: so_ngay(t) * x * 1_000_000 for t, x in MUC_NGAY.items()}
BAN_RA.update({"2026-05": 62_000_000, "2026-06": 15_000_000})
# Bán ra theo năm tài chính (khoá = năm bắt đầu, tháng 5 → tháng 4 năm sau) — cộng tay từ BAN_RA:
# 2023–24: 1.860 + 1.800 + 1.860 + 2.170 + 2.400 + 2.480 + 3.600 + 5.580 + 6.820 + 2.900 + 1.550 + 1.800 = 34.820 triệu
# 2024–25: 2.170 + 2.100 + 2.170 + 2.480 + 2.700 + 2.790 + 4.200 + 6.200 + 7.750 + 1.680 + 2.170 + 2.100 = 38.510 triệu
# 2025–26: 2.480 + 2.400 + 2.480 + 2.790 + 3.000 + 3.100 + 4.500 + 6.200 + 8.060 + 4.284 + 2.170 + 2.400 = 43.864 triệu
# 2022–23 (chỉ 01 → 04/2023): 4.650 + 1.120 + 1.550 + 1.500 = 8.820 triệu;  2026–27 (đuôi): 62 + 15 = 77 triệu
NAM_TC = {2022: 8_820_000_000, 2023: 34_820_000_000, 2024: 38_510_000_000, 2025: 43_864_000_000, 2026: 77_000_000}
# Hai tháng 31 ngày nên xem bằng tay — CẢ tháng. "kenh" = bán ra theo nhóm khách CŨ (cách gom "old"; với SONG_KHACH,
# cách gom "current" chuyển phần của "NPP Thử Nghiệm D" từ npp sang mt).
THANG_TRON = {
	"2025-10": {"sales": 3_100_000_000, "returns": 62_000_000, "net": 3_038_000_000, "qty": 60_760,
		"kenh": {"NPP": 1_488_000_000, "MT": 961_000_000, "Du lịch": 341_000_000, "Showroom": 186_000_000,
			"Khác": 124_000_000}},
	"2025-12": {"sales": 6_200_000_000, "returns": 124_000_000, "net": 6_076_000_000, "qty": 121_520,
		"kenh": {"NPP": 2_976_000_000, "MT": 1_922_000_000, "Du lịch": 682_000_000, "Showroom": 372_000_000,
			"Khác": 248_000_000}},
}
# PHẦN ĐẦU của hai tháng đó (ngày 1 → "ngay") cắt theo tỷ lệ ngày — số ước tính (est) mà báo cáo phải ra khi "hôm
# nay" là 27/10/2026 (cùng kỳ 01–27/10/2025 = 27/31 tháng) và 15/12/2026 (01–15/12/2025 = 15/31 tháng). Viết tay.
THANG_CAT = {
	"2025-10": {"ngay": 27, "sales": 2_700_000_000, "returns": 54_000_000, "net": 2_646_000_000, "qty": 52_920,
		"kenh": {"NPP": 1_296_000_000, "MT": 837_000_000, "Du lịch": 297_000_000, "Showroom": 162_000_000,
			"Khác": 108_000_000}},
	"2025-12": {"ngay": 15, "sales": 3_000_000_000, "returns": 60_000_000, "net": 2_940_000_000, "qty": 58_800,
		"kenh": {"NPP": 1_440_000_000, "MT": 930_000_000, "Du lịch": 330_000_000, "Showroom": 180_000_000,
			"Khác": 120_000_000}},
}
# Tỉnh sau sáp nhập (34 tỉnh) mà bc.api._provinces.resolve(tỉnh cũ, None, tên khách) phải ra — viết tay
TINH_MOI = {
	"NPP Thử Nghiệm A": "Hà Nội", "NPP THỬ NGHIỆM  B": "Hải Phòng", "NPP Thu Nghiem C": "Bắc Ninh",
	"NPP Thử Nghiệm D": "TP. Hồ Chí Minh", "NPP Thử Nghiệm E": "Đà Nẵng", "NPP Thử Nghiệm F": "Đà Nẵng",
	"NPP Thử Nghiệm G": "Nghệ An", "NPP Thử Nghiệm H": "Thanh Hóa", "Siêu thị thử 01": "Hà Nội",
	"Siêu thị thử 02": "TP. Hồ Chí Minh", "Siêu thị thử 03": "TP. Hồ Chí Minh", "Siêu thị thử 04": "Hải Phòng",
	"Siêu thị thử Tam": "Hà Nội", "Siêu thị thử Tâm": "Bắc Ninh", "Lữ hành thử 01": "Quảng Ninh", TEN_NFD: "Huế",
	"Lữ hành thử 03": "Khánh Hòa", "Lữ hành thử 04": "Lào Cai", "Lữ hành thử 05": "Lào Cai",
	"Showroom thử 01": "Hà Nội", "Showroom thử 02": "Hà Nội", "SHOWROOM  THỬ 02": "Hà Nội",
	"Showroom thử 03": "Hải Phòng", "Showroom thử 04": "Ninh Bình",
	"Khách thử 001": "Khác",  # tỉnh "(không rõ)", tên không có tên tỉnh
	"Khách thử 002": "Tuyên Quang", "Khách thử Lan": "Hà Nội", "Khách thử Lân": "Hà Nội",
	"Khách thử Đà Nẵng 01": "Đà Nẵng",  # tỉnh "(không rõ)" → dò ra từ tên khách
	"Khách thử 003": "Cần Thơ",
}

# ═══ Bản ghi "đang dùng" khuyến nghị cho bộ thử có DB ═══════════════════════
# customer_group = nhóm LÁ của test_channel.GROUPS (NPP → npp, Co.op → mt, Du lịch → dulich, Showroom HN →
# showroom, Khách lẻ → khac). Nhóm hàng: "Hàng Tết" / "Hàng truyền thống" = mặc định của seed.bc_settings().
NHOM_KHACH_SONG = ("NPP", "Co.op", "Du lịch", "Showroom HN", "Khách lẻ")
SONG_KHACH = [
	{"name": "NPP Thử Nghiệm A", "customer_name": "NPP Thử Nghiệm A", "customer_group": "NPP"},  # khớp y nguyên
	# cũ viết HOA + 2 dấu cách → bước 1
	{"name": "NPP Thử Nghiệm B", "customer_name": "NPP Thử Nghiệm B", "customer_group": "NPP"},
	{"name": "NPP Thử Nghiệm C", "customer_name": "NPP Thử Nghiệm C", "customer_group": "NPP"},  # cũ không dấu → bước 2
	# Khách cũ nhóm NPP, nay thuộc nhóm MT: kênh "current" = mt, kênh "old" = npp
	{"name": "NPP Thử Nghiệm D", "customer_name": "NPP Thử Nghiệm D", "customer_group": "Co.op"},
	{"name": "NPP Thử Nghiệm F", "customer_name": "NPP Thử Nghiệm F", "customer_group": "NPP"},
	{"name": "NPP Thử Nghiệm G", "customer_name": "NPP Thử Nghiệm G", "customer_group": "NPP"},
	{"name": "KH-THU-0101", "customer_name": "Siêu thị thử 01", "customer_group": "Co.op"},  # khớp qua customer_name
	{"name": "Siêu thị thử 02", "customer_name": "Siêu thị thử 02", "customer_group": "Co.op"},
	{"name": "Siêu thị thử 03", "customer_name": "Siêu thị thử 03", "customer_group": "Co.op"},
	# Cũ có "Tam" và "Tâm", đang dùng chỉ có "Tấm": không tên nào khớp y nguyên, khoá không dấu có HAI bản ghi cũ
	# → không ai được nối; bản ghi này không có khách cũ
	{"name": "Siêu thị thử Tấm", "customer_name": "Siêu thị thử Tấm", "customer_group": "Co.op"},
	{"name": "Lữ hành thử 01", "customer_name": "Lữ hành thử 01", "customer_group": "Du lịch"},
	{"name": "Lữ hành thử 02", "customer_name": "Lữ hành thử 02", "customer_group": "Du lịch"},  # cũ lưu NFD
	{"name": "Lữ hành thử 03", "customer_name": "Lữ hành thử 03", "customer_group": "Du lịch"},
	{"name": "Lữ hành thử 05", "customer_name": "Lữ hành thử 05", "customer_group": "Du lịch"},
	{"name": "Showroom thử 01", "customer_name": "Showroom thử 01", "customer_group": "Showroom HN"},
	# Cũ có "Showroom thử 02" và "SHOWROOM  THỬ 02" (cùng khoá n1) → không ai được nối; bản ghi này không có khách cũ
	{"name": "Showroom thử 02", "customer_name": "Showroom thử 02", "customer_group": "Showroom HN"},
	{"name": "Showroom thử 03", "customer_name": "Showroom thử 03", "customer_group": "Showroom HN"},
	{"name": "Khách thử 001", "customer_name": "Khách thử 001", "customer_group": "Khách lẻ"},
	{"name": "KH-THU-0602", "customer_name": "Khách thử 002", "customer_group": "Khách lẻ"},  # khớp qua customer_name
	# Cũ có "Lan" và "Lân": "Lân" khớp y nguyên, "Lan" KHÔNG được gộp vào đây
	{"name": "Khách thử Lân", "customer_name": "Khách thử Lân", "customer_group": "Khách lẻ"},
	{"name": "Khách thử 003", "customer_name": "Khách thử 003", "customer_group": "Khách lẻ"},
	{"name": "Khách mới thử 2026", "customer_name": "Khách mới thử 2026", "customer_group": "NPP"},  # không có khách cũ
]
# Tên cũ (đúng từng ký tự như trong file) → Customer.name phải nối, None = phải để trống
KHOP_KHACH = {
	"NPP Thử Nghiệm A": "NPP Thử Nghiệm A", "NPP THỬ NGHIỆM  B": "NPP Thử Nghiệm B",
	"NPP Thu Nghiem C": "NPP Thử Nghiệm C", "NPP Thử Nghiệm D": "NPP Thử Nghiệm D",
	"NPP Thử Nghiệm E": None,  # không có bản ghi đang dùng
	"NPP Thử Nghiệm F": "NPP Thử Nghiệm F", "NPP Thử Nghiệm G": "NPP Thử Nghiệm G", "NPP Thử Nghiệm H": None,
	"Siêu thị thử 01": "KH-THU-0101", "Siêu thị thử 02": "Siêu thị thử 02", "Siêu thị thử 03": "Siêu thị thử 03",
	"Siêu thị thử 04": None, "Siêu thị thử Tam": None, "Siêu thị thử Tâm": None,
	"Lữ hành thử 01": "Lữ hành thử 01", TEN_NFD: "Lữ hành thử 02", "Lữ hành thử 03": "Lữ hành thử 03",
	"Lữ hành thử 04": None, "Lữ hành thử 05": "Lữ hành thử 05",
	"Showroom thử 01": "Showroom thử 01", "Showroom thử 02": None, "SHOWROOM  THỬ 02": None,
	"Showroom thử 03": "Showroom thử 03", "Showroom thử 04": None,
	"Khách thử 001": "Khách thử 001", "Khách thử 002": "KH-THU-0602", "Khách thử Lan": None,
	"Khách thử Lân": "Khách thử Lân", "Khách thử Đà Nẵng 01": None, "Khách thử 003": "Khách thử 003",
}
# Loại hàng (đặc tả §4.2) với SONG_HANG + nhóm mặc định: đã nối → theo nhóm của Item ĐANG DÙNG; chưa nối → theo
# tên nhóm cũ. tet: MH01, MH02, MH03 (chưa nối, "Hàng TTết" ≈ "Hàng Tết"), MH12 (nhóm cũ "Sản phẩm" nhưng Item đang
# dùng thuộc Hàng Tết). traditional: MH04 (nhóm cũ Tết nhưng Item đang dùng thuộc truyền thống), MH05, MH06,
# "mh 07 thử", MH08-ĐẶC, MH09, MH10, MH14, MH15. other: MH11, MH13, "(không rõ)".
SONG_HANG = [
	{"name": "MH01", "item_name": "Bánh thử Tết hộp 250g", "item_group": "Hàng Tết"},  # khớp theo mã
	{"name": "MH02", "item_name": "Bánh thử Tết hộp 500g (mẫu mới)", "item_group": "Hàng Tết"},  # mã khớp, tên đã đổi
	{"name": "MH04", "item_name": "Bánh thử Tết hộp thiếc", "item_group": "Hàng truyền thống"},  # nhóm đang dùng thắng
	{"name": "MH05", "item_name": "Bánh thử truyền thống 200g", "item_group": "Hàng truyền thống"},
	{"name": "MH06", "item_name": "Bánh thử truyền thống 400g", "item_group": "Hàng truyền thống"},
	{"name": "MH 07 THỬ", "item_name": "Bánh thử khay 300g", "item_group": "Hàng truyền thống"},  # mã khác hoa thường
	# mã không dấu → bước 2
	{"name": "MH08-DAC", "item_name": "Bánh thử đặc biệt 350g", "item_group": "Hàng truyền thống"},
	# chỉ khớp TÊN hàng → bước 3
	{"name": "SP-THU-0009", "item_name": "Bánh thử dừa 300g", "item_group": "Hàng truyền thống"},
	{"name": "MH11", "item_name": "Kẹo thử 100g", "item_group": "Sản phẩm khác"},
	{"name": "MH12", "item_name": "Trà thử 50g", "item_group": "Hàng Tết"},
	# Trùng tên hàng với mã giả "(không rõ)" — mã giả không bao giờ được nối
	{"name": "MH-KHAC", "item_name": "Hàng thử không rõ mã", "item_group": "Sản phẩm khác"},
	# Hai mã cũ MH14 và MH15 cùng tên hàng này → bước 3 không nối ai
	{"name": "SP-THU-0014", "item_name": "Bánh thử gấc 200g", "item_group": "Hàng truyền thống"},
	{"name": "MH99", "item_name": "Bánh thử mới 2026", "item_group": "Hàng Tết"},  # không có mã cũ
]
# Mã cũ → Item.name phải nối, None = phải để trống (MH03, MH10, MH13: không có Item đang dùng)
KHOP_HANG = {
	"MH01": "MH01", "MH02": "MH02", "MH03": None, "MH04": "MH04", "MH05": "MH05", "MH06": "MH06",
	"mh 07 thử": "MH 07 THỬ", "MH08-ĐẶC": "MH08-DAC", "MH09": "SP-THU-0009", "MH10": None, "MH11": "MH11",
	"MH12": "MH12", "MH13": None, "MH14": None, "MH15": None, "(không rõ)": None,
}


# ═══ Sinh dòng ═══════════════════════════════════════════════════════════════
def _h(*phan) -> int:
	"""Số giả ngẫu nhiên CỐ ĐỊNH từ các phần của khoá (crc32 — giống nhau trên mọi máy, mọi bản Python)."""
	return zlib.crc32("|".join(str(p) for p in (HAT, *phan)).encode("utf-8"))


def _chia(tong: int, trong_so: list, it_nhat: int = 0) -> list:
	"""Chia số nguyên `tong` cho các phần theo trọng số (phần dư lớn nhất trước), mỗi phần ≥ it_nhat, cộng lại ĐÚNG
	bằng `tong`."""
	con = tong - it_nhat * len(trong_so)
	assert trong_so and con >= 0, (tong, len(trong_so))
	w = sum(trong_so)
	phan = [con * x // w for x in trong_so]
	du = con - sum(phan)
	for k in sorted(range(len(trong_so)), key=lambda k: (-(con * trong_so[k] % w), k))[:du]:
		phan[k] += 1
	return [p + it_nhat for p in phan]


def _trong_khoang(t: str, tu, den) -> bool:
	return (tu is None or t >= tu) and (den is None or t <= den)


def _ma_thuong(c: int) -> list:
	"""Mã hàng thường của khách thứ c: [(vị trí mã, luôn có dòng?)] — mã đầu của vòng tháng nào cũng có dòng."""
	ten, nhom = _KHACH[c][0], _KHACH[c][1]
	ra = [(_MA_QUAY[(c * 3 + lech) % len(_MA_QUAY)], lech == 0) for lech in (0, 3, 6)[:_SO_MA_THUONG[nhom]]]
	ra += [(_VT_HANG[ma], False) for ma, khach in _MA_THEM.items() if ten in khach]
	return ra


def _ma_tet(c: int) -> list:
	return [_MA_TET[(c + lech) % len(_MA_TET)] for lech in range(_SO_MA_TET[_KHACH[c][1]])]


def dong(month, customer, item, sales, returns=0, qty=0, cartons=0) -> dict:
	"""Một dòng trần (tiền tính bằng đồng); net tự tính."""
	return {"month": month, "customer": customer, "item": item, "sales": sales, "returns": returns,
		"net": sales - returns, "qty": qty, "cartons": cartons}


def _thung(hop: int, moi_thung) -> int:
	if not moi_thung:
		return 0
	return (abs(hop) // moi_thung) * (1 if hop >= 0 else -1)


def _sinh() -> list:
	rows = []
	mua_ban: dict = {}  # (năm Tết, khách, mã) → bán ra cả mùa (nghìn đồng)
	for t in THANG:
		if t not in MUC_NGAY:  # hai tháng đuôi
			continue
		so = so_ngay(t)
		x = MUC_NGAY[t]
		buoc_ban, buoc_tra = _BUOC.get(t, (1, 1))
		nam_tc = int(t[:4]) - (int(t[5:7]) < 5)
		# 1. Các cặp (khách, mã) có BÁN trong tháng: (khách, mã, trọng số, là hàng Tết)
		cap = []
		for c, (_ten, _nhom, _tinh, w_khach, tu, den) in enumerate(_KHACH):
			if not _trong_khoang(t, tu, den):
				continue
			for i, luon in _ma_thuong(c):
				if not _trong_khoang(t, _HANG[i][6], _HANG[i][7]):
					continue
				if not luon and _h("bo", t, c, i) % 3 == 0:  # mã phụ: khoảng 1/3 số tháng không lấy
					continue
				cap.append((c, i, w_khach * _HANG[i][4] * 10 * (80 + _h("w", t, c, i) % 41), False))
			if t in _MUA:
				for i in _ma_tet(c):
					cap.append((c, i, w_khach * _HANG[i][4] * _HE_SO_TET[t[5:7]] * (80 + _h("w", t, c, i) % 41), True))
		cap.sort(key=lambda p: (p[0], p[1]))
		ban = [0] * len(cap)  # nghìn đồng MỖI NGÀY
		tra = [0] * len(cap)
		# 2. Bán ra: chỉ tiêu từng nhóm khách = tỷ lệ của NTC × mức ngày, chia cho các dòng của nhóm (mỗi dòng ≥ 1 bước)
		for g, ty_le in enumerate(_TY_LE[nam_tc]):
			ds = [k for k, p in enumerate(cap) if _KHACH[p[0]][1] == NHOM_KHACH[g]]
			chi_tieu = x * 10 * ty_le
			assert chi_tieu % buoc_ban == 0, (t, g)
			for k, phan in zip(ds, _chia(chi_tieu // buoc_ban, [cap[k][2] for k in ds], 1)):
				ban[k] = phan * buoc_ban
		# 3. Trả về hàng thường: chia cho khoảng 1/5 số dòng hàng thường
		thuong = [k for k, p in enumerate(cap) if not p[3]]
		chon = [k for k in thuong if _h("tra", t, cap[k][0], cap[k][1]) % 5 == 0] or thuong[:1]
		assert _TRA_THUONG[t] % buoc_tra == 0, t
		for k, phan in zip(chon, _chia(_TRA_THUONG[t] // buoc_tra, [ban[k] for k in chon])):
			tra[k] = phan * buoc_tra
		# 4. Trả về hàng Tết: trong tháng Tết → trên chính các dòng bán hàng Tết; tháng sau → dòng chỉ có trả về
		tra_tet = _TRA_TET.get(t, 0)
		assert tra_tet % buoc_tra == 0, t
		if t in _MUA:
			nam = _MUA[t]
			tet = [k for k, p in enumerate(cap) if p[3]]
			for k in tet:
				khoa = (nam, cap[k][0], cap[k][1])
				mua_ban[khoa] = mua_ban.get(khoa, 0) + ban[k] * so
			if tra_tet:
				for k, phan in zip(tet, _chia(tra_tet // buoc_tra, [ban[k] for k in tet])):
					tra[k] += phan * buoc_tra
		elif tra_tet:
			nam = _SAU_TET[t]
			them = sorted((c, i, w) for (nam_mua, c, i), w in mua_ban.items()
				if nam_mua == nam and _trong_khoang(t, _KHACH[c][4], _KHACH[c][5]))
			for (c, i, _w), phan in zip(them, _chia(tra_tet // buoc_tra, [w for _c, _i, w in them], 1)):
				cap.append((c, i, 0, True))
				ban.append(0)
				tra.append(phan * buoc_tra)
		# 5. Hộp: hộp bán chia theo tiền / giá, hộp trả chia theo tiền trả / giá
		co_ban = [k for k in range(len(cap)) if ban[k]]
		co_tra = [k for k in range(len(cap)) if tra[k]]
		hop_ban, hop_tra = [0] * len(cap), [0] * len(cap)
		tong_hop_tra = _HOP_TRA.get(t, (_TRA_THUONG[t] + tra_tet) // 50)
		assert (x * 20) % buoc_ban == 0 and tong_hop_tra % buoc_ban == 0, t
		w_ban = [max(1, ban[k] * 1000 // _HANG[cap[k][1]][5]) for k in co_ban]
		for k, phan in zip(co_ban, _chia(x * 20 // buoc_ban, w_ban)):
			hop_ban[k] = phan * buoc_ban
		w_tra = [max(1, tra[k] * 1000 // _HANG[cap[k][1]][5]) for k in co_tra]
		for k, phan in zip(co_tra, _chia(tong_hop_tra // buoc_ban, w_tra)):
			hop_tra[k] = phan * buoc_ban
		for k, (c, i, _w, _tet) in enumerate(cap):
			hop = so * (hop_ban[k] - hop_tra[k])
			rows.append(dong(t, _KHACH[c][0], _HANG[i][0], so * ban[k] * 1000, so * tra[k] * 1000, hop,
				_thung(hop, _HANG[i][3])))
	for t, khach, ma, s, r, hop in _DUOI:
		rows.append(dong(t, khach, ma, s, r, hop, _thung(hop, _HANG[_VT_HANG[ma]][3])))
	# Dòng duy nhất có trả về ÂM (file thật có vài dòng ret > 0): giữ bán ra, đổi trả về
	for r in rows:
		if (r["month"], r["customer"], r["item"]) == DONG_TRA_AM:
			r["returns"] = -310_000
			r["net"] = r["sales"] - r["returns"]
	vt_thang = {t: k for k, t in enumerate(THANG)}
	rows.sort(key=lambda r: (vt_thang[r["month"]], _VT_KHACH[r["customer"]], _VT_HANG[r["item"]]))
	return rows


def du_lieu() -> dict:
	"""Bộ mặc định — xem docstring của module."""
	rows = _sinh()
	customers = [{"name": k[0], "group": k[1], "province": k[2]} for k in _KHACH]
	items = [{"code": h[0], "name": h[1], "group": h[2], "per_carton": h[3]} for h in _HANG]
	return {"raw": ma_hoa(rows, THANG, customers, items, NHOM_KHACH, TINH, NHOM_HANG), "rows": rows,
		"months": list(THANG), "customers": customers, "items": items, "grps": list(NHOM_KHACH), "tinhs": list(TINH),
		"nhoms": list(NHOM_HANG)}


def them_dong(bo: dict, them: list) -> dict:
	"""Bộ `bo` + các dòng trần `them` — xem docstring của module."""
	months = sorted({*bo["months"], *(r["month"] for r in them)})
	vt_khach = {k["name"]: i for i, k in enumerate(bo["customers"])}
	vt_ma = {h["code"]: i for i, h in enumerate(bo["items"])}
	rows = sorted([*bo["rows"], *them], key=lambda r: (r["month"], vt_khach[r["customer"]], vt_ma[r["item"]]))
	khoa = [(r["month"], r["customer"], r["item"]) for r in rows]
	if len(set(khoa)) != len(khoa):
		raise ValueError("ls_fixture.them_dong: lặp tháng × khách × mã hàng")
	return {**bo, "rows": rows, "months": months, "raw": ma_hoa(rows, months, bo["customers"], bo["items"], bo["grps"],
		bo["tinhs"], bo["nhoms"])}


# Dòng lẻ "ghi sai ngày" cho them_dong / ls_seed.world(them=LE): KHÔNG có trong bộ mặc định, đều trước 01/2023, mỗi tháng
# một dòng — mười mấy năm trước; giữa chừng (có trả về); và ngay tháng trước, một dòng 9 tỷ, to hơn mọi tháng của bộ.
LE = [
	dong("2009-11", "NPP Thử Nghiệm A", "MH05", 3_000_000, 0, 50, 2),
	dong("2021-06", "Lữ hành thử 01", "MH06", 2_000_000, 500_000, 20, 1),
	dong("2022-12", "Siêu thị thử 01", "MH05", 9_000_000_000, 0, 150_000, 0),
]


# ═══ Luật "bán đều" viết lại ngây thơ (kỳ vọng, không phải code của app) ══════
def theo_thang(rows) -> tuple:
	"""Dòng trần → ({tháng: bán ra}, {tháng: số dòng}); tháng không có dòng thì không có mặt."""
	ban, dem = {}, {}
	for r in rows:
		ban[r["month"]] = ban.get(r["month"], 0) + r["sales"]
		dem[r["month"]] = dem.get(r["month"], 0) + 1
	return ban, dem


def trung_vi(ds) -> Fraction:
	"""Trung vị (danh sách không rỗng), bằng phân số."""
	ds, h = sorted(ds), len(ds)
	return Fraction(ds[h // 2]) if h % 2 else (Fraction(ds[h // 2 - 1]) + Fraction(ds[h // 2])) / 2


def thang_deu(ban: dict, so_dong: dict | None = None) -> list:
	"""Các tháng bán đều, tăng dần: bán ra ≥ 10 % trung vị, và (khi có so_dong) số dòng ≥ 10 % trung vị số dòng — trung vị
	chỉ của các tháng có bán ra > 0."""
	co = [t for t in ban if ban[t] > 0]
	if not co:
		return []
	ra = [t for t in sorted(ban) if ban[t] >= trung_vi([ban[x] for x in co]) / 10]
	return ra if so_dong is None else [t for t in ra if so_dong[t] >= trung_vi([so_dong[x] for x in co]) / 10]


def bat_dau_deu(ban: dict, so_dong: dict | None = None, moi: bool = False):
	"""Tháng một hệ thống bắt đầu bán đều: tháng bán đều sớm nhất mà tháng ngay sau nó trên lịch cũng bán đều; không có →
	tháng bán đều đầu tiên (moi: cuối cùng); không tháng nào bán đều → None."""
	deu = thang_deu(ban, so_dong)
	for t in deu:
		y, m = int(t[:4]), int(t[5:])
		if (f"{y:04d}-{m + 1:02d}" if m < 12 else f"{y + 1:04d}-01") in deu:
			return t
	return (deu[-1] if moi else deu[0]) if deu else None


# ═══ Mã hoá ══════════════════════════════════════════════════════════════════
_CHU = "0123456789abcdefghijklmnopqrstuvwxyz"


def b36(n: int) -> str:
	"""Số nguyên → chuỗi hệ 36 chữ thường; số âm có dấu trừ ở đầu (như Number.toString(36))."""
	if n < 0:
		return "-" + b36(-n)
	s = ""
	while True:
		n, du = divmod(n, 36)
		s = _CHU[du] + s
		if not n:
			return s


def _nhan(ds) -> list:
	ra = []
	for x in ds:
		if x not in ra:
			ra.append(x)
	return ra


def _ma_hoa_bo(bo: list) -> dict:
	"""[(vị trí tháng, vị trí khách, vị trí mã, rev, ret, hop, thung)] theo ĐÚNG thứ tự đưa vào → F của RAW."""
	mi, ci, ii = [], [], []
	pm = pc = pi = 0
	for k, r in enumerate(bo):
		m, c, i = r[0], r[1], r[2]
		if k == 0 or m != pm:
			mi.append(m if k == 0 else m - pm)
			ci.append(c)
			ii.append(i)
		elif c != pc:
			mi.append(0)
			ci.append(c - pc)
			ii.append(i)
		else:
			mi.append(0)
			ci.append(0)
			ii.append(i - pi)
		pm, pc, pi = m, c, i

	def day(ds):
		return ",".join(map(b36, ds))

	return {"mi": day(mi), "ci": day(ci), "ii": day(ii), "rev": day([r[3] for r in bo]), "hop": day([r[5] for r in bo]),
		"thung": day([r[6] for r in bo]), "ret": day([r[4] for r in bo])}


def _so_hoa_don(bo: list) -> dict:
	"""Khối IC (số hoá đơn theo tháng × khách) — bịa cho giống file thật; bộ đọc KHÔNG được dùng tới."""
	dem: dict = {}
	for r in bo:
		dem[(r[0], r[1])] = dem.get((r[0], r[1]), 0) + 1
	mi, ci, so = [], [], []
	pm = pc = 0
	for k, (m, c) in enumerate(sorted(dem)):
		mi.append(m if k == 0 else m - pm)
		ci.append(c if (k == 0 or m != pm) else c - pc)
		so.append(dem[(m, c)] * 2 + (m + c) % 3)
		pm, pc = m, c
	return {"mi": ",".join(map(b36, mi)), "ci": ",".join(map(b36, ci)), "n": ",".join(map(b36, so))}


def ma_hoa(rows, months, customers, items, grps=None, tinhs=None, nhoms=None, sap_xep=True, ic=True) -> dict:
	"""Dòng trần + danh mục → RAW (dict) đúng cách mã hoá của file thật. Xem docstring của module."""
	months = list(months)
	grps = list(grps) if grps is not None else _nhan(c["group"] for c in customers)
	tinhs = list(tinhs) if tinhs is not None else _nhan(c["province"] for c in customers)
	nhoms = list(nhoms) if nhoms is not None else _nhan(h["group"] for h in items)
	vt_thang = {t: k for k, t in enumerate(months)}
	vt_khach = {c["name"]: k for k, c in enumerate(customers)}
	vt_ma = {h["code"]: k for k, h in enumerate(items)}
	bo = []
	for r in rows:
		s, t = r["sales"], r["returns"]
		if s % 1000 or t % 1000:
			raise ValueError("ls_fixture.ma_hoa: sales / returns phải chia hết cho 1000 (file ghi nghìn đồng)")
		if r.get("net", s - t) != s - t:
			raise ValueError("ls_fixture.ma_hoa: net phải bằng sales − returns")
		bo.append((vt_thang[r["month"]], vt_khach[r["customer"]], vt_ma[r["item"]], (s - t) // 1000, -t // 1000,
			r["qty"], r["cartons"]))
	if sap_xep:
		bo.sort(key=lambda r: r[:3])
	raw = {
		"months": months,
		"custs": [c["name"] for c in customers],
		"cust_g": [grps.index(c["group"]) for c in customers],
		"cust_t": [tinhs.index(c["province"]) for c in customers],
		"items": [h["code"] for h in items],
		"item_n": [h["name"] for h in items],
		"item_g": [nhoms.index(h["group"]) for h in items],
		"item_ht": [h["per_carton"] for h in items],
		"grps": grps, "tinhs": tinhs, "nhoms": nhoms,
		"n": len(bo),
		"F": _ma_hoa_bo(bo),
	}
	if ic:
		raw["IC"] = _so_hoa_don(bo)
	return raw


# ═══ Ghi file ════════════════════════════════════════════════════════════════
_DAU_TRANG = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>Bảng phân tích bán hàng (bản THỬ — số bịa)</title>
<style>body{font-family:sans-serif;margin:16px}.the{border:1px solid #ccc;padding:8px}</style>
<script>const CAU_HINH={"nam_tc":4,"ban":"thử"};const RAW_PHIEN_BAN="thu-1";</script>
</head>
<body>
<h1>Bảng phân tích bán hàng — bản thử</h1>
<p class="the">Trang giả cho bộ kiểm thử của bc: mọi tên và con số đều bịa. Dữ liệu gốc nằm ở biến RAW bên dưới.</p>
<div id="app"></div>
<script type="application/json" id="ghi-chu">{"ghi_chu":"khối này không phải RAW"}</script>
"""
_CUOI_TRANG = """<script>
// RAW: dữ liệu gốc, các dãy số ghi hệ 36 (hàm bên dưới chỉ để trang giống thật, bộ kiểm thử không chạy)
function doc(s){return s.split(',').map(function(t){return parseInt(t,36);});}
function veRAW(){document.getElementById('app').textContent=RAW.months.length+' tháng, '+RAW.n+' dòng';}
const SO_THANG=RAW.months.length;
veRAW();
</script>
<p>Hết trang thử.</p>
</body>
</html>
"""


def trang_html(raw: dict) -> str:
	"""Trang HTML dáng như file thật: khối RAW là JSON gọn trên MỘT dòng, trước và sau là thẻ script / chữ khác."""
	return (_DAU_TRANG + "<script>const RAW=" + json.dumps(raw, ensure_ascii=False, separators=(",", ":"))
		+ ";</script>\n" + _CUOI_TRANG)


def _ngoai_repo(thu_muc: str):
	"""Từ chối thư mục nằm trong repo — cả bản bc đang thử (BC_ROOT, đổi được bằng BC_APP_ROOT) lẫn repo chứa chính
	bộ thử này; đường dẫn qua symlink cũng tính theo chỗ thật."""
	thuc = os.path.realpath(thu_muc)
	for goc in {os.path.realpath(BC_ROOT), os.path.realpath(os.path.join(HERE, "..", "..", ".."))}:
		if thuc == goc or thuc.startswith(goc + os.sep):
			raise ValueError("ls_fixture: không ghi file thử vào repo — dùng thư mục tạm (tempfile.mkdtemp())")


def ghi_html(raw: dict, thu_muc: str, ten: str = "bang_cu_thu.html") -> str:
	_ngoai_repo(thu_muc)
	duong = os.path.join(thu_muc, ten)
	with open(duong, "w", encoding="utf-8", newline="\n") as f:
		f.write(trang_html(raw))
	return duong


def ghi_json(raw: dict, thu_muc: str, ten: str = "bang_cu_thu.json", bom: bool = False) -> str:
	_ngoai_repo(thu_muc)
	duong = os.path.join(thu_muc, ten)
	with open(duong, "w", encoding="utf-8-sig" if bom else "utf-8", newline="\n") as f:
		json.dump(raw, f, ensure_ascii=False, separators=(",", ":"))
	return duong


# ═══ Bộ lớn cho phép thử tốc độ ══════════════════════════════════════════════
def lon(so_dong: int = 150_000, so_khach: int = 1_800, so_ma: int = 240, so_thang: int = 101) -> dict:
	"""RAW lớn (mặc định cỡ file thật: 150 nghìn dòng, 1.800 khách, 240 mã, 101 tháng từ 2018-01) → {"raw", "totals"}.

	Mỗi tháng đúng so_dong / so_thang dòng, rải đều trên các khách (khoảng 2 mã mỗi khách); khoá tăng chặt. Khoảng
	1/9 số dòng có trả về, vài dòng có trả về âm. totals tính lúc sinh, tiền tính bằng đồng."""
	if not (1 <= so_thang <= 600 and so_khach >= 1 and so_ma >= 1
			and so_thang <= so_dong <= so_thang * so_khach * so_ma):
		raise ValueError("ls_fixture.lon: cần 1 ≤ so_thang ≤ 600 và so_thang ≤ so_dong ≤ so_thang × so_khach × so_ma")
	months = [f"{2018 + q // 12}-{q % 12 + 1:02d}" for q in range(so_thang)]
	bo = []
	x = HAT
	tong = {"rows": 0, "sales": 0, "returns": 0, "net": 0, "qty": 0, "cartons": 0}
	for q in range(so_thang):
		han = so_dong // so_thang + (1 if q < so_dong % so_thang else 0)
		so_k = min(so_khach, -(-han // min(2, so_ma)))  # số khách có dòng trong tháng: khoảng 2 mã mỗi khách
		lech_k = q % max(1, so_khach // so_k)
		for j in range(so_k):
			c = j * so_khach // so_k + lech_k
			so_m = han // so_k + (1 if j < han % so_k else 0)
			lech_m = (c + q) % max(1, so_ma // max(1, so_m))
			for u in range(so_m):
				i = u * so_ma // so_m + lech_m
				x = (x * 1103515245 + 12345) & 0x7FFFFFFF
				rev = 50 + x % 90_000
				ret = -((x >> 7) % 400) if x % 9 == 0 else (7 if x % 4999 == 0 else 0)
				hop = (x >> 5) % 4_000 - 20
				thung = hop // 24
				bo.append((q, c, i, rev, ret, hop, thung))
				tong["sales"] += (rev - ret) * 1000
				tong["returns"] += -ret * 1000
				tong["qty"] += hop
				tong["cartons"] += thung
	tong["rows"] = len(bo)
	tong["net"] = tong["sales"] - tong["returns"]
	raw = {
		"months": months,
		"custs": [f"Khách thử lớn {k + 1:05d}" for k in range(so_khach)],
		"cust_g": [k % len(NHOM_KHACH) for k in range(so_khach)],
		"cust_t": [k % len(TINH) for k in range(so_khach)],
		"items": [f"ML{k + 1:04d}" for k in range(so_ma)],
		"item_n": [f"Hàng thử lớn {k + 1:04d}" for k in range(so_ma)],
		"item_g": [k % len(NHOM_HANG) for k in range(so_ma)],
		"item_ht": [(0, 10, 12, 20, 24)[k % 5] for k in range(so_ma)],
		"grps": list(NHOM_KHACH), "tinhs": list(TINH), "nhoms": list(NHOM_HANG),
		"n": len(bo),
		"F": _ma_hoa_bo(bo),
		"IC": _so_hoa_don(bo),
	}
	return {"raw": raw, "totals": tong}

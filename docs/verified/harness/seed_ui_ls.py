"""Seed cho kiểm giao diện màn Kinh doanh › Lịch sử bán hàng (ui_ls.mjs): thế giới thử chung của ls_seed (số cũ giả nạp qua
lõi nạp thật, mốc 2026-04, hoá đơn bán hệ thống mới từ 01/05/2026) — màn đọc qua bc.api.ls thật. File số cũ kèm ba dòng
lẻ ghi sai ngày (ls_fixture.LE: 11/2009, 06/2021, 12/2022): số cũ vẫn bắt đầu từ 01/2023, chân màn nói tới chúng.

	python3 -B seed_ui_ls.py seed          số cũ đã nạp; công tắc "Dùng trong báo cáo" TẮT — màn này phải chạy cả khi tắt
	python3 -B seed_ui_ls.py seed-empty    chưa nạp gì (ba bảng số cũ rỗng, bốn ô ls_* của BC Settings về mặc định)
	python3 -B seed_ui_ls.py seed-hidden   như seed, mảng lich-su đang ẩn với người xem
	python3 -B seed_ui_ls.py serve <cổng> [YYYY-MM-DD]   chạy server.py trên DB này với "hôm nay" = ngày đó (không ghi thì
	                                       27/10/2026); BC_UI_USER=Administrator → vai quản trị. Chạy cùng env -u BC_OLD_PUBLIC.

DB riêng <BC_TEST_DB>, mặc định bc_test_ls_ui (seed xoá trắng DB này). Không mạng. Tên và số đều bịa.

Thêm vào thế giới chung (chỉ hoá đơn hệ thống mới, tháng 6/2026) vài ca giao diện hay vỡ: tên khách và tên hàng có HTML
(phải hiện thành chữ), tên pháp nhân rất dài (phải xuống dòng, không đẩy cột số ra ngoài), hoá đơn không ghi tỉnh, khách
chỉ có hàng trả (thực bán âm). Thêm hai hoá đơn lùi ngày: 08/2024 của khách ngừng mua sau NTC 2024–25 (phải còn trong dòng
Tổng của bảng khách — năm gốc của Δ %) và 08/2023 của một khách, một mã hàng không bán nữa từ NTC 2024–25 (bị công tắc "có
phát sinh từ …" ẩn); cả hai không được kéo "hệ thống mới từ …" ở chân màn về trước mốc.
"""
from __future__ import annotations

import datetime
import os
import sys

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_ui")

XSS_KHACH = "Đại lý <img src=x onerror=window.__xss=1> thử"
XSS_HANG = "Bánh <b onclick=window.__xss=2>thử</b> & \"mứt\""
TEN_DAI = "CÔNG TY TNHH MỘT THÀNH VIÊN THƯƠNG MẠI DỊCH VỤ VÀ PHÂN PHỐI HÀNG TIÊU DÙNG GIẢ ĐỊNH THỬ NGHIỆM — CHI NHÁNH THỬ"
HANG_THEM = {"MH-UI-HTML": XSS_HANG, "MH-UI-CU": "Bánh thử đã ngừng bán"}
# (mã khách, tên, nhóm khách, tỉnh ghi trên hoá đơn, ngày, là trả hàng, mã hàng, số hộp)
THEM = [
	("KH-UI-HTML", XSS_KHACH, "NPP", "Hà Nội", "2026-06-10", 0, "MH-UI-HTML", 1200),
	("KH-UI-DAI", TEN_DAI, "Co.op", "", "2026-06-11", 0, "MH-UI-HTML", 900),
	("KH-UI-TRA", "Khách thử chỉ trả hàng", "Khách lẻ", "Hà Nội", "2026-06-12", 1, "MH-UI-HTML", 4),
	("KH-UI-NGHI", "Khách thử ngừng mua", "NPP", "Hà Nội", "2024-08-15", 0, "MH-UI-HTML", 9000),
	("KH-UI-CU", "Khách thử nghỉ đã lâu", "NPP", "Hà Nội", "2023-08-15", 0, "MH-UI-CU", 700),
]
GIA_THEM = 50_000


def _them_canh() -> None:
	"""Vài hoá đơn cho các ca giao diện (xem docstring); trả hàng: số lượng và tiền ÂM như ERPNext."""
	from seed import insert
	for ma, ten in HANG_THEM.items():
		insert("Item", name=ma, item_code=ma, item_name=ten, item_group="Hàng truyền thống", stock_uom="Hộp")
	for i, (ma, ten, nhom, tinh, ngay, tra, hang, hop) in enumerate(THEM, 1):
		insert("Customer", name=ma, customer_name=ten, customer_group=nhom, territory="Việt Nam")
		dau = -1 if tra else 1
		tien = dau * hop * GIA_THEM
		hd = insert("Sales Invoice", name=f"SI-UI-{i:03d}", docstatus=1, posting_date=ngay, posting_time="09:00:00",
			customer=ma, customer_name=ten, customer_group=nhom, territory="Việt Nam", company="HGC", currency="VND",
			net_total=tien, base_net_total=tien, grand_total=tien, base_grand_total=tien, is_return=tra, is_opening="No",
			**{"custom_tỉnh": tinh})
		insert("Sales Invoice Item", name=f"SII-UI-{i:03d}", parent=hd, parenttype="Sales Invoice", parentfield="items",
			idx=1, docstatus=1, item_code=hang, item_name=HANG_THEM[hang], item_group="Hàng truyền thống", qty=dau * hop,
			stock_qty=dau * hop, conversion_factor=1, uom="Hộp", stock_uom="Hộp", rate=GIA_THEM, net_rate=GIA_THEM,
			amount=tien, net_amount=tien, base_net_amount=tien)


def seed(kieu: str) -> None:
	import ls_fixture as F
	import ls_seed as S
	import frappe
	S.world(live=True, publish=False, cutover="2026-04", them=F.LE,
		**({"hidden_sections": "lich-su"} if kieu == "seed-hidden" else {}))
	_them_canh()
	if kieu == "seed-empty":
		from bc.api import ls_nap
		cu, frappe.session.user = frappe.session.user, "Administrator"
		try:
			ls_nap.clear()
		finally:
			frappe.session.user = cu
	frappe.db.commit()
	frappe.cache().store.clear()
	so = frappe.db.sql("SELECT COUNT(*) FROM `tabBC Sales History`")[0][0]
	print(f"{kieu}: {so} dòng số cũ · {frappe.db.sql('SELECT COUNT(*) FROM `tabSales Invoice`')[0][0]} hoá đơn")


def serve(cong: int, ngay: str | None) -> None:
	import server
	import frappe
	import frappe.utils
	if ngay:
		frappe.utils.FAKE_TODAY = datetime.date.fromisoformat(ngay)
	frappe.session.user = os.environ.get("BC_UI_USER") or frappe.session.user
	# Máy chủ thử chỉ có một luồng, mà Chrome hay mở sẵn kết nối rồi để không: không chặn giờ thì kết nối đó giữ cả máy
	# chủ tới 10 giây, các trang khác của bộ thử (bốn trang một lúc) phải chờ.
	server.H.timeout = 2
	srv = server.serve(cong)
	print(f"http://127.0.0.1:{srv.server_address[1]}/bc hôm nay={frappe.utils.nowdate()} vai={frappe.session.user}",
		flush=True)
	srv.serve_forever()


if __name__ == "__main__":
	lenh = sys.argv[1] if len(sys.argv) > 1 else ""
	if lenh in ("seed", "seed-empty", "seed-hidden") and len(sys.argv) == 2:
		seed(lenh)
	elif lenh == "serve" and len(sys.argv) in (3, 4):
		serve(int(sys.argv[2]), sys.argv[3] if len(sys.argv) == 4 else None)
	else:
		sys.exit("dùng: seed_ui_ls.py seed | seed-empty | seed-hidden | serve <cổng> [YYYY-MM-DD]")

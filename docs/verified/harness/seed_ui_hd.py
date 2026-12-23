"""Seed cho kiểm giao diện "Hoạt động nhân viên" (ui_hd.mjs): #/hoat-dong + khối "Nhân viên trên ERPNext" của
#/thoi-gian-thuc đọc bc.api.hoat_dong.get_day / get_live THẬT trên MariaDB. Hôm nay giả 27/10/2026, máy chủ 10:30
(frappe.utils.FAKE_TODAY / FAKE_NOW_TIME của bộ thử). Dữ liệu TỔNG HỢP: tên giả, @example.com.

BC_TEST_DB=bc_test_hd_ui python3 -B seed_ui_hd.py

Dùng lại hàm gieo của test_hoat_dong.py (import bộ đó = dựng chỉ mục như Frappe v16 lúc CREATE TABLE: index
creation(creation), thêm modified khi sort_field = modified — chỉ trong DB này) + bảng khung tabSessions.

- Hôm nay (27/10, 10:30): 12 tài khoản System User + Administrator ở 8 bộ phận — đủ ba trạng thái (trực tuyến theo phiên /
  thao tác / trang xem / đăng nhập; vừa rời; ngoại tuyến), một người chỉ có phiên (không thao tác), một người không có hồ
  sơ nhân viên (bộ phận null), một người có hồ sơ không bộ phận, một tài khoản đã tắt có thao tác, tên có HTML
  (`<img onerror>` — phải hiện thành chữ), khách hàng tên có HTML / "&". Thao tác đủ loại: tạo, sửa (gộp liên tiếp),
  duyệt, huỷ, sửa đổi, xoá, bình luận, đính kèm, giao việc, chuyển bước, chia sẻ, đăng nhập thay (sửa + lượt đăng nhập);
  đăng nhập / đăng xuất / đăng nhập sai (id gõ sai chỉ đếm); đăng xuất do job dọn phiên (không hiện); trang xem (route
  hợp lệ + rác); việc đang giao; Báo giá (loại có duyệt chưa bật Theo dõi thay đổi → ghi chú meta.untracked). Hơn 50
  sự kiện → dòng sự kiện có "Xem thêm". Một người Kho tạo 40 phiếu kho liền (bảng người 2 trang khi lọc rỗng? không —
  bảng 25 dòng / trang).
- Bộ phận khớp khu trên sơ đồ 3D: Kế toán ↔ "Phòng kế toán", Kinh doanh ↔ "Phòng kinh doanh", Ban giám đốc ↔ "Phòng giám
  đốc", Bảo vệ ↔ "Phòng bảo vệ", Đóng gói ↔ "Phòng đóng gói chính"; Bán hàng KHÔNG được khớp "Kho hàng".
- 26/10: vài thao tác (ngày đã qua: mọi người ngoại tuyến). 25/10: không có gì (ngày trống). 20/10: một thao tác.
"""
import datetime

import frappe  # noqa: F401  (fake — test_hoat_dong nạp)

import test_hoat_dong as T
from seed import bc_settings, insert, reset

ADMIN = T.ADMIN
D = T.D                                # 27/10/2026
XSS_NAME = "Nhân viên <img src=x onerror=window.__xss=1> Sáu"
XSS_CUST = "Công ty <b>Khách</b> & Bạn"
U = {k: f"hd{k}@example.com" for k in range(1, 13)}
WEB = "web.hd@example.com"
# (khoá, họ tên User, Employee: (tên, bộ phận, chức danh) | None, bật?)
PEOPLE = [
	(1, "Tài khoản Một", ("Nhân viên Một", "Kế toán - HGC", "Kế toán viên"), 1),
	(2, "Nhân viên Hai", ("Nhân viên Hai", "Kinh doanh - HGC", "Nhân viên kinh doanh"), 1),
	(3, "Nhân viên Ba", ("Nhân viên Ba", "Kinh doanh - HGC", "Trưởng nhóm kinh doanh"), 1),
	(4, "Nhân viên Bốn", ("Nhân viên Bốn", "Kho - HGC", "Thủ kho"), 1),
	(5, "Nhân viên Năm", ("Nhân viên Năm", "Ban giám đốc - HGC", "Phó giám đốc"), 1),
	(6, "Sáu", (XSS_NAME, "Bán hàng - HGC", "Nhân viên bán hàng"), 1),
	(7, "Nhân viên Bảy", None, 1),                                         # không hồ sơ nhân viên → bộ phận null
	(8, "Nhân viên Tám", ("Nhân viên Tám", None, None), 1),                 # có hồ sơ, không bộ phận
	(9, "Nhân viên Chín", ("Nhân viên Chín", "Kế toán - HGC", "Kế toán viên"), 0),   # đã tắt, có thao tác hôm nay
	(10, "Nhân viên Mười", ("Nhân viên Mười", "Bảo vệ - HGC", "Bảo vệ"), 1),
	(11, "Nhân viên Mười Một", ("Nhân viên Mười Một", "Đóng gói - HGC", "Công nhân đóng gói"), 1),
	(12, "Nhân viên Mười Hai", ("Nhân viên Mười Hai", "Kinh doanh - HGC", "Nhân viên kinh doanh"), 1),  # cả ngày không làm gì
]


def at(h, m=0, s=0, day=0):
	return T.at(h, m, s, day=day)


def sinv(name, owner, t, cust="CUST-0001", cust_name="Công ty Khách Một", **kw):
	return T.doc("Sales Invoice", name, owner, t, customer=cust, customer_name=cust_name, **kw)


def edit(dt, dn, owner, t, *changed, **extra):
	T.ver(dt, dn, owner, t, T.v16(T.diff(changed or [("remarks", "", "ghi chú")], **extra)))


def seed():
	reset()
	bc_settings()
	frappe.db.sql(T.SESSIONS_DDL)
	for k, full, emp, on in PEOPLE:
		T.user(U[k], full, enabled=on, last_login=f"2026-10-{26 if k == 4 else 27} 07:{k:02d}:00.000000")
		if emp:
			insert("Employee", f"HR-EMP-{k:05d}", user_id=U[k], employee_name=emp[0], department=emp[1], designation=emp[2],
				status="Active" if on else "Left", bank_ac_no=f"BANKSECRET-{k}", cell_number=f"PHONESECRET-{k}",
				owner=ADMIN, creation=at(8, day=-300), modified=at(8, day=-300))
	T.user(WEB, "Khách Web", user_type="Website User")
	T.user(ADMIN, "Administrator")
	for dt, name, extra in (("Report", "General Ledger", {"report_name": "General Ledger", "ref_doctype": "GL Entry",
			"is_standard": "Yes", "module": "Accounts", "report_type": "Script Report"}),
			("Workspace", "Selling", {"label": "Selling", "title": "Selling", "public": 1})):
		insert(dt, name, owner=ADMIN, creation=at(1, day=-300), modified=at(1, day=-300), **extra)
	for cid, cname in (("CUST-0001", "Công ty Khách Một"), ("CUST-0002", XSS_CUST)):
		T.doc("Customer", cid, ADMIN, at(9, day=-200), customer_name=cname)

	# ── nv1 (Kế toán) — trực tuyến theo phiên; đủ loại thao tác trên hoá đơn / phiếu thu ──
	T.alog(U[1], at(7, 58), "Login", "Failed", owner="Guest")
	T.alog(U[1], at(8, 0), "Login", "Success")
	sinv("ACC-SINV-2026-00011", U[1], at(8, 5))
	for t in (at(8, 10), at(8, 14), at(8, 19)):                     # 3 lần sửa liên tiếp → 1 dòng "×3"
		edit("Sales Invoice", "ACC-SINV-2026-00011", U[1], t)
	edit("Sales Invoice", "ACC-SINV-2026-00011", U[1], at(8, 30), ("docstatus", 0, 1))
	sinv("ACC-SINV-2026-00012", U[1], at(8, 40), cust="CUST-0002", cust_name=XSS_CUST)
	edit("Sales Invoice", "ACC-SINV-2026-00012", U[1], at(8, 45), ("docstatus", 0, 1))
	edit("Sales Invoice", "ACC-SINV-2026-00012", U[1], at(9, 5), ("docstatus", 1, 2))
	sinv("ACC-SINV-2026-00012-1", U[1], at(9, 10), cust="CUST-0002", cust_name=XSS_CUST, amended_from="ACC-SINV-2026-00012")
	edit("Sales Invoice", "ACC-SINV-2026-00012-1", U[1], at(9, 10), ("amended_from", None, "ACC-SINV-2026-00012"),
		("docstatus", 2, 0))
	T.doc("Payment Entry", "ACC-PAY-2026-00021", U[1], at(9, 30), party_type="Customer", party="CUST-0001",
		party_name="Công ty Khách Một")
	edit("Payment Entry", "ACC-PAY-2026-00021", U[1], at(9, 32), ("docstatus", 0, 1))
	T.comment(U[1], at(9, 40), "Comment", "Sales Invoice", "ACC-SINV-2026-00011")
	T.comment(U[1], at(9, 41), "Attachment", "Payment Entry", "ACC-PAY-2026-00021")
	T.comment(U[1], at(9, 42), "Shared", "Sales Invoice", "ACC-SINV-2026-00012-1")
	edit("Employee", "HR-EMP-00002", U[1], at(9, 50), ("cell_number", "PHONESECRET-1", "PHONESECRET-2"))  # nhạy cảm
	T.route(U[1], at(10, 0), "query-report/General Ledger")
	edit("Sales Invoice", "ACC-SINV-2026-00012-1", U[1], at(10, 24), ("remarks", "", "đối chiếu"))
	T.session(U[1], at(10, 22))
	T.todo(U[1], "Open", "Sales Invoice", "ACC-SINV-2026-00011", date="2026-10-28", t=at(7, 0, day=-2))
	T.todo(U[1], "Open", "Customer", "CUST-0002", date="2026-10-30", t=at(7, 5, day=-2))
	T.todo(U[1], "Open", None, None, date=None, t=at(7, 6, day=-2))
	T.todo(U[1], "Closed", "Sales Invoice", "ACC-SINV-2026-00012")

	# ── nv2 (Kinh doanh) — trực tuyến theo trang xem 10:20 ──
	T.alog(U[2], at(8, 2), "Login", "Success")
	T.doc("Sales Order", "SAL-ORD-2026-00031", U[2], at(8, 20), customer="CUST-0001", customer_name="Công ty Khách Một")
	T.doc("Quotation", "SAL-QTN-2026-00041", U[2], at(8, 50), quotation_to="Customer", party_name="CUST-0002",
		customer_name=XSS_CUST)
	edit("Sales Order", "SAL-ORD-2026-00031", U[2], at(9, 15), ("docstatus", 0, 1))
	T.comment(U[2], at(9, 20), "Assigned", "Sales Order", "SAL-ORD-2026-00031")
	T.comment(U[2], at(9, 21), "Workflow", "Quotation", "SAL-QTN-2026-00041")
	T.route(U[2], at(9, 58), "List/Sales Order/List")
	T.route(U[2], at(10, 20), "List/Sales Order/Report")
	T.route(U[2], at(10, 21), "<img src=x onerror=window.__xss=2>/ROUTESECRET")   # rác → "Trang khác trên ERPNext"

	# ── nv3 (Kinh doanh) — vừa rời (thao tác cuối 09:50), có một lần sửa do quản trị đăng nhập thay (dòng Impersonate +
	#    Login của nv3 ngay sau: lượt đăng nhập mang nhãn "quản trị đăng nhập thay", không tính là đăng nhập của nv3) ──
	T.alog(U[3], at(8, 30), "Login", "Success")
	T.alog(U[3], at(9, 44), "Impersonate", "Success", owner=ADMIN)
	T.alog(U[3], at(9, 44, 2), "Login", "Success")
	T.doc("Customer", "CUST-0003", U[3], at(8, 35), customer_name="Khách Hàng Ba")
	edit("Sales Order", "SAL-ORD-2026-00031", U[3], at(9, 45), ("delivery_date", "1", "2"), impersonated_by=ADMIN)
	T.comment(U[3], at(9, 50), "Assignment Completed", "Sales Order", "SAL-ORD-2026-00031")
	T.todo(U[3], "Open", "Sales Order", "SAL-ORD-2026-00031", date="2026-10-27", t=at(9, 20))

	# ── nv4 (Kho) — ngoại tuyến: 40 phiếu kho từ 06:30 tới 08:10, đăng xuất 08:15 ──
	for i in range(40):
		T.doc("Stock Entry", f"MAT-STE-2026-{i + 1:05d}", U[4], at(6, 30) + datetime.timedelta(minutes=i * 2.5))
	T.alog(U[4], at(8, 15), "Logout", "Success")

	# ── nv5 (Ban giám đốc) — trực tuyến chỉ theo phiên (không thao tác nào hôm nay) ──
	T.session(U[5], at(10, 26))

	# ── nv6 (Bán hàng, tên có HTML) — ngoại tuyến: xoá một phiếu thu nháp ──
	T.deleted(U[6], at(7, 40), "Payment Entry", "ACC-PAY-2026-00009")
	T.deleted(U[6], at(7, 41), "Customer", "Khách Đã Xoá")

	# ── nv7 (không hồ sơ nhân viên) — vừa rời: đăng nhập sai rồi đúng 09:40, xem trang workspace ──
	T.alog(U[7], at(9, 39), "Login", "Failed", owner="Guest")
	T.alog(U[7], at(9, 40), "Login", "Success")
	T.route(U[7], at(9, 44), "Workspaces/Selling")

	# ── nv8 (hồ sơ không bộ phận) — không làm gì hôm nay (ngoại tuyến, 0 thao tác) ──
	# ── nv12 — không làm gì; job nền dọn phiên hết hạn lúc 00:20 ghi "Đăng xuất" (không phải của nhân viên → không hiện) ──
	T.alog(U[12], at(0, 20), "Logout", "Success")
	# ── nv9 (tài khoản đã tắt) — một bình luận lúc 07:30 ──
	T.comment(U[9], at(7, 30), "Comment", "Sales Invoice", "ACC-SINV-2026-00011")

	# ── nv10 (Bảo vệ) — trực tuyến theo đăng nhập 10:18 ──
	T.alog(U[10], at(10, 18), "Login", "Success")

	# ── nv11 (Đóng gói) — vừa rời: tạo phiếu kho 09:45 ──
	T.doc("Stock Entry", "MAT-STE-2026-00101", U[11], at(9, 45))

	# ── Administrator (job nền) — sửa phiếu kho lúc 03:00 ──
	edit("Stock Entry", "MAT-STE-2026-00001", ADMIN, at(3, 0), ("posting_time", "1", "2"))
	# ── id gõ sai / website user (chỉ đếm, không hiện) ──
	for typed in ("ai.do@example.com", "Unknown User"):
		T.alog(typed, at(6, 0), "Login", "Failed", owner="Guest")
	T.alog(WEB, at(9, 0), "Login", "Success")
	T.route(WEB, at(9, 1), "List/Sales Invoice/List")

	# ── 26/10 (ngày đã qua) ──
	T.alog(U[1], at(8, 0, day=-1), "Login", "Success")
	sinv("ACC-SINV-2026-00001", U[1], at(8, 10, day=-1))
	sinv("ACC-SINV-2026-00002", U[1], at(9, 0, day=-1))
	edit("Sales Invoice", "ACC-SINV-2026-00001", U[1], at(9, 5, day=-1), ("docstatus", 0, 1))
	T.doc("Stock Entry", "MAT-STE-2026-00090", U[4], at(14, 0, day=-1))
	T.route(U[2], at(15, 30, day=-1), "List/Customer/List")
	# ── 20/10: một thao tác ──
	T.doc("Stock Entry", "MAT-STE-2026-00080", U[4], at(10, 0, day=-7))
	print("seeded hoat_dong ui")


if __name__ == "__main__":
	seed()

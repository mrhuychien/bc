# -*- coding: utf-8 -*-
"""bc.api.hoat_dong — "Hoạt động nhân viên": tài khoản nhân viên đang làm gì trên ERPNext, làm việc gì trong ngày.

Hai method, cả hai _guard("hoat-dong") ở DÒNG ĐẦU (trước cache — cache dùng chung mọi người xem, payload không phụ
thuộc người xem):
- get_live(refresh=0): hôm nay, gọn cho khối "Nhân viên trên ERPNext" của #/thoi-gian-thuc (ai đang trực tuyến, đang
  làm gì, thao tác mới nhất). Khoá cache theo phút ("YYYY-MM-DD HH:MM"), TTL 30 giây như live.get_snapshot.
- get_day(date=None, refresh=0): đủ chi tiết một ngày (hôm nay → 89 ngày trước) cho #/hoat-dong. Hôm nay: khoá theo
  phút, TTL 30 giây; ngày đã qua: TTL 600 giây. Ngày tương lai / cũ hơn 89 ngày / sai dạng → ValidationError.

Người được xét: tabUser có user_type = "System User" (bật hay tắt) + Administrator; không bao giờ Guest / người dùng
website. Tài khoản đã tắt chỉ hiện khi có hoạt động trong ngày. Tên = Employee.employee_name (Employee.user_id), không có
thì User.full_name, Administrator = "Quản trị hệ thống" (job nền của hệ thống chạy dưới tài khoản này).
Trạng thái (hôm nay): "online" nếu phiên (tabSessions.lastupdate, User.last_active — Frappe ghi cùng lúc) hoặc thao tác /
trang xem / đăng nhập cuối ≥ now − 15 phút (đăng xuất sau mốc đó → hết trực tuyến, trừ khi phiên vẫn được ghi trong 15
phút); "recent" nếu ≥ now − 60 phút; còn lại "offline". Ngày đã qua: luôn "offline". Đăng nhập sai không tính là có mặt.
Frappe ghi dòng "Logout" cả khi không ai bấm đăng xuất: job nền dọn phiên hết hạn (daily clear_expired_sessions, mở lại
cookie hết hạn), đóng phiên cũ khi mở phiên mới (deny_multiple_sessions). Dòng đăng xuất bị bỏ hẳn (không đếm, không vào
dòng sự kiện / lần cuối / đang làm / vừa rời) khi (a) TRƯỚC nó trong ngày chưa có dấu hiệu nào của chính người đó (thao
tác, trang xem, đăng nhập, phiên ghi), hoặc (b) ≤ IMP_SEC giây SAU nó là một lượt đăng nhập của chính người đó (không
phải đăng nhập thay) — Frappe đóng phiên cũ ngay trong lượt đăng nhập đó. Đăng xuất khác (nhân viên bấm, quản trị buộc
đăng xuất giữa ngày, phiên hết hạn sau khi đã làm việc) vẫn tính và cắt trạng thái trực tuyến.
"Đăng nhập thay" (quản trị impersonate): dòng Activity Log "Impersonate" (user = nhân viên) + dòng "Login" của nhân viên
≤ IMP_SEC giây sau đó → sự kiện đăng nhập mang impersonated = True, không tính là đăng nhập / có mặt của nhân viên.
Thứ tự người: online → recent → offline, rồi lần cuối thấy giảm dần, rồi tên.

Nguồn trong cửa sổ ngày [00:00, 00:00 hôm sau) — mốc tính ở Python, mọi giá trị là tham số SQL; định danh nội suy chỉ
lấy từ danh mục DocType / danh sách cố định, luôn trong backtick; SQL chỉ so khoá / liên kết / mã trạng thái, so chuỗi
chính xác làm ở Python; chỉ SELECT. Mỗi nguồn bọc riêng: hỏng thì meta.sources.<nguồn> = False, Error Log chỉ ghi tên
loại lỗi + dòng code (không lời lỗi, không biến), các nguồn khác vẫn có số.
0. Danh mục (cache 1 giờ): tabDocType + Property Setter của Customize Form (track_changes / autoname của DocType, options
   của field naming_series) phủ lên; MỘT truy vấn information_schema.STATISTICS cho bản đồ chỉ mục.
1. tabSessions (chỉ hôm nay): lần ghi phiên mới nhất từng tài khoản — Frappe chỉ ghi mỗi ~10 phút khi còn thao tác.
2. Tạo chứng từ = chính dòng chứng từ (owner + creation; Version không có dòng lúc tạo). DocType ứng viên: không phải
   bảng con / single / ảo, có track_changes hoặc is_submittable, module không thuộc SYSTEM_MODULES, tên không thuộc
   SKIP (bản ghi máy tự sinh). Chỉ quét bảng có chỉ mục mở đầu bằng `creation` (hoặc `modified`: modified ≥ creation
   luôn đúng) — bảng không chỉ mục nào bị bỏ (meta.skipped_doctypes), không bao giờ quét cả bảng. Gộp UNION ALL theo
   lô, mỗi bảng tối đa TABLE_LIMIT dòng.
3. tabVersion: sửa / duyệt (docstatus 0→1) / huỷ (1→2) / sửa đổi (amend, 2→0 trên chứng từ mới — bỏ sự kiện "tạo" trùng
   của chính chứng từ đó). Chỉ lấy `data` của dòng có mục "docstatus" hoặc khoá impersonated_by rồi json.loads (đọc
   được cả JSON gọn của v16 lẫn JSON thụt dòng của bản cũ); từ `data` chỉ lấy chuyển docstatus + cờ "đăng nhập thay".
   Sửa liên tiếp cùng người + cùng chứng từ cách nhau ≤ 10 phút gộp một dòng (repeat = số lần, giờ = lần cuối).
   Frappe chỉ ghi Version cho DocType bật Theo dõi thay đổi: DocType có duyệt đang dùng mà chưa bật → meta.untracked.
4. tabDeleted Document: xoá (không đọc `data`). 5. tabComment: bình luận / đính kèm / giao việc / hoàn thành việc /
   workflow / chia sẻ (không đọc nội dung). Nguồn 3–5 bỏ DocType thuộc SKIP hoặc module hệ thống (_counted: tệp đính
   kèm, chia sẻ, bình luận, ToDo… Frappe xoá / ghi kèm khi xoá / sửa chứng từ khác). 6. tabActivity Log: đăng nhập /
   đăng xuất / đăng nhập sai / đăng nhập thay — sai của tài khoản CÓ THẬT trong số người được xét (khớp chính xác tên
   tabUser) mới gắn người; id gõ sai và tài khoản ngoài (Website User…) chỉ được đếm (summary.failed_unknown).
7. tabRoute History: trang đang xem — trình duyệt gửi theo lô, máy chủ ghi mỗi 15 phút (trễ tới ~15 phút), mở form
   chứng từ không được ghi. Chuỗi route + `creation` do TRÌNH DUYỆT gửi: chỉ hiện phần khớp CHÍNH XÁC tên DocType /
   Report / Workspace công khai / Dashboard có thật, còn lại "Trang khác trên ERPNext"; giờ trình duyệt ngoài [modified −
   20 phút, modified] (modified = giờ máy chủ lúc ghi) → dùng modified; bỏ dòng ngoài ngày hoặc sau giờ máy chủ + 5
   phút. 8. tabToDo: việc đang
   giao (đang mở) của từng người — tình trạng hiện tại, không theo ngày; đếm đủ + 5 việc đầu, cache TODO_TTL giây.

Riêng tư: payload không có user id / email (không ký tự "@" nào), IP, dữ liệu phiên, giá trị field trong Version, nội
dung bình luận / ToDo / Activity Log, dữ liệu chứng từ đã xoá, chuỗi route thô, field lương / ngân hàng / điện thoại /
CCCD. Mỗi người có `uid` mờ (sha1("bc-hd:" + user)[:12]). Tên chứng từ chỉ hiện khi DocType đặt tên theo dãy số
(naming_series: mà mọi mẫu dãy trong options không ghép giá trị field / mẫu có # mà không có {field} ngoài mốc ngày /
autoincrement) hoặc là Item (mã hàng); Customer / Supplier hiện dưới khoá customer / supplier; DocType nhạy cảm
(SENSITIVE_*) chỉ hiện nhãn. Tên khách / NCC chỉ cho PARTY (Payment Entry chỉ khi party_type là Customer / Supplier,
Quotation chỉ khi quotation_to = Customer). Nhãn: LABELS / REPORT_LABELS / WORKSPACE_LABELS, rồi bản dịch tiếng Việt
của Frappe, rồi tên gốc.

Payload (khoá = hợp đồng với frontend):
{meta: {date, is_today, time "HH:MM", server_now, ttl, online_minutes 15, recent_minutes 60, min_date,
        delay_minutes {online, views}, notes [..], kinds {kind: nhãn}, sources {sessions (None = ngày đã qua), versions,
        creations, deleted, comments, auth, routes, todo, employees}, scanned_doctypes, skipped_doctypes, skipped_names,
        untracked [{doctype, label}], truncated, truncated_parts, people_cap / people_more (get_live), cached,
        generated_at},
 summary: {people_total, online, recent, active, actions, creates, edits, submits, cancels, amends, deletes, comments,
           logins, failed_logins, failed_unknown, views},
 people: [{uid, employee_name, department, designation, enabled, status online|recent|offline, last_seen, first, last
           ("HH:MM" | None), last_login (iso | None), actions, counts {create, edit, submit, cancel, amend, delete,
           comment, attach, assign, assign_done, workflow, share, view, login, logout, login_failed}, top [{doctype,
           label, n}] ≤ 3, current {kind, label, doctype, doc, customer, supplier, time} | None, open_todos,
           todos [{label, doctype, doc, customer, supplier, date}] (get_day)}],
 events: [{time "HH:MM:SS", uid, kind, doctype, label, doc, customer, supplier, repeat, impersonated}] mới nhất trước,
 views: [{time, uid, label, doctype}] mới nhất trước (get_day), hourly [24], hourly_people [24],
 by_department: [{department, people, online, active, actions}], by_doctype: [{doctype, label, n, people}]}
actions = create + edit (tính repeat) + submit + cancel + amend + delete + comment + attach + assign + assign_done +
workflow + share (đăng nhập / xem trang không phải thao tác); summary.comments = 6 loại ghi ở tabComment;
summary.logins / counts.login không gồm lượt quản trị đăng nhập thay.
Không gửi AI: không nằm trong bc.ai.collect.CALLS, không thuộc nhóm AI nào.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import traceback

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from bc.api._common import CACHE_PREFIX, _guard, _plain, cache_key, cached, iso
from bc.api.ns import ten_bo_phan

LIVE_TTL = 30
PAST_TTL = 600
CATALOG_TTL = 3600
TODO_TTL = 300             # việc đang giao: tình trạng hiện tại, quét tabToDo tối đa mỗi 5 phút
ONLINE_MIN = 15            # trực tuyến: có dấu hiệu trong 15 phút
RECENT_MIN = 60            # vừa rời: trong 60 phút
COLLAPSE_SEC = 600         # gộp các lần sửa liên tiếp cách nhau ≤ 10 phút
FUTURE_MIN = 5             # route có giờ (trình duyệt) sau giờ máy chủ + 5 phút → bỏ
VIEW_LAG_MIN = 20          # route: giờ thật ∈ [modified − 20′, modified] (trình duyệt gom ~10 giây + cron ghi 15 phút)
IMP_SEC = 10               # Login ≤ 10 giây sau Impersonate = quản trị đăng nhập thay; Logout ≤ 10 giây trước Login = đóng phiên cũ
DAYS_BACK = 89             # tabActivity Log / Route History được Frappe dọn sau 90 ngày
TABLE_LIMIT = 2000         # dòng tạo mới tối đa / bảng / ngày
SOURCE_LIMIT = 20000       # dòng tối đa / nguồn nhật ký / ngày
BATCH = 40                 # số bảng mỗi câu UNION ALL
EVENTS_DAY, VIEWS_DAY = 2000, 2000
EVENTS_LIVE, PEOPLE_LIVE, DOCTYPES_LIVE = 20, 40, 8
TODOS_PER = 5
ADMIN = "Administrator"
ADMIN_LABEL = "Quản trị hệ thống"
NO_NAME = "Tài khoản chưa đặt tên"
NO_EMPLOYEE = "Chưa gắn hồ sơ nhân viên"
NO_DEPT = "Chưa có bộ phận"
OTHER_VIEW = "Trang khác trên ERPNext"
SYSTEM_USER = "System User"

# Module hệ thống / tích hợp / chính app bc: bản ghi ở đây không phải "công việc" trên chứng từ.
SYSTEM_MODULES = frozenset({"Core", "Desk", "Email", "Integrations", "Website", "Custom", "Printing", "Social", "Workflow",
	"Automation", "Geo", "Portal", "Telephony", "Data Migration", "BC", "MISA Integration"})
# Bản ghi máy tự sinh khi duyệt chứng từ / chạy job (sổ phụ, lô, bản ghi chạy lại…) — đặc tả + soát DocType JSON v16
# của bộ thử (ERPNext 16, sx): sổ khấu hao, điểm tích luỹ, xử lý khoá sổ / thuê bao, gộp POS, nhật ký bulk / BOM,
# "nợ" BOM / đơn giá / vào hộp của sx (sx tự ghi khi duyệt phiếu nhập TP / đồng bộ).
SKIP = frozenset({"Serial No", "Batch", "Serial and Batch Bundle", "Repost Item Valuation", "Repost Payment Ledger",
	"Repost Accounting Ledger", "Stock Reservation Entry", "Stock Closing Entry", "Process Deferred Accounting",
	"Transaction Deletion Record",
	"Asset Depreciation Schedule", "Loyalty Point Entry", "Process Period Closing Voucher", "Process Subscription",
	"POS Invoice Merge Log", "Bulk Transaction Log Detail", "BOM Update Log", "SX No BOM", "SX No Don Gia", "SX No Vao Hop"})

# Nhạy cảm: chỉ hiện nhãn loại chứng từ, không bao giờ tên / tiêu đề.
SENSITIVE_MODULES = frozenset({"HR", "Payroll", "NS", "Core", "Contacts"})
SENSITIVE_DOCTYPES = frozenset({"Employee", "User", "Bank Account", "Sales Staff Profile", "SalaryDay", "SalaryProduct"})
SENSITIVE_PREFIXES = ("Employee", "Salary", "Payroll", "SX Phieu Luong")
_SENSITIVE_RE = re.compile(r"salary|payroll|luong|cham ?cong")  # so trên chuỗi đã bỏ dấu, chữ thường (_plain)

# Tên khách / NCC của chứng từ: DocType → (khoá, cột tên, cột điều kiện).
PARTY = {
	"Sales Invoice": ("customer", "customer_name", None), "POS Invoice": ("customer", "customer_name", None),
	"Sales Order": ("customer", "customer_name", None), "Delivery Note": ("customer", "customer_name", None),
	"Quotation": ("customer", "customer_name", "quotation_to"),
	"Purchase Invoice": ("supplier", "supplier_name", None), "Purchase Order": ("supplier", "supplier_name", None),
	"Purchase Receipt": ("supplier", "supplier_name", None), "Supplier Quotation": ("supplier", "supplier_name", None),
	"Payment Entry": (None, "party_name", "party_type"),
	"Customer": ("customer", "customer_name", None), "Supplier": ("supplier", "supplier_name", None),
}
PARTY_TYPE_KEY = {"Customer": "customer", "Supplier": "supplier"}

LABELS = {
	"Sales Invoice": "Hoá đơn bán hàng", "Sales Order": "Đơn bán hàng", "Delivery Note": "Phiếu giao hàng",
	"Quotation": "Báo giá", "Payment Entry": "Phiếu thu / chi", "Journal Entry": "Bút toán",
	"Purchase Invoice": "Hoá đơn mua hàng", "Purchase Order": "Đơn mua hàng", "Purchase Receipt": "Phiếu nhập mua",
	"Stock Entry": "Phiếu kho", "Stock Reconciliation": "Phiếu kiểm kê kho", "Material Request": "Yêu cầu vật tư",
	"Work Order": "Lệnh sản xuất", "BOM": "Định mức (BOM)", "Customer": "Khách hàng", "Supplier": "Nhà cung cấp",
	"Item": "Mặt hàng", "Item Price": "Giá hàng", "Employee": "Hồ sơ nhân viên", "User": "Tài khoản người dùng",
	"Contact": "Người liên hệ", "Address": "Địa chỉ", "ToDo": "Việc được giao", "Chuyen Xe": "Chuyến xe",
	"SX Phieu Nhap TP": "Phiếu nhập thành phẩm (SX)", "SX Ngay San Xuat": "Ngày sản xuất", "SX Bang Vao Hop": "Bảng vào hộp",
	"SX Phieu Luong": "Phiếu lương khoán",
	"POS Invoice": "Hoá đơn POS", "Supplier Quotation": "Báo giá nhà cung cấp", "Request for Quotation": "Yêu cầu báo giá",
	"Pick List": "Phiếu soạn hàng", "Packing Slip": "Phiếu đóng gói", "Delivery Trip": "Chuyến giao hàng",
	"Landed Cost Voucher": "Phân bổ chi phí mua", "Quality Inspection": "Phiếu kiểm tra chất lượng",
	"Job Card": "Phiếu công đoạn", "Production Plan": "Kế hoạch sản xuất", "Warehouse": "Kho",
	"Bank Account": "Tài khoản ngân hàng", "Bank Transaction": "Giao dịch ngân hàng",
	"Payment Request": "Yêu cầu thanh toán", "Dunning": "Thư nhắc nợ", "Budget": "Ngân sách", "Asset": "Tài sản",
	"Asset Movement": "Điều chuyển tài sản", "Asset Repair": "Sửa chữa tài sản", "Timesheet": "Bảng giờ công",
	"Lead": "Khách tiềm năng", "Opportunity": "Cơ hội bán hàng", "Issue": "Phiếu hỗ trợ", "Company": "Công ty",
	"Vehicle": "Xe", "Driver": "Tài xế", "Subscription": "Thuê bao", "Shipment": "Lô hàng gửi",
	"SalaryDay": "Phiếu lương công nhật", "NS Su Kien": "Sự kiện nhân sự", "Sales Staff Profile": "Hồ sơ nhân viên bán hàng",
	"Lo Thu Hoi": "Lô thu hồi", "Nhat Ky Xe": "Nhật ký xe", "Su Co Van Chuyen": "Sự cố vận chuyển",
	"Kiem Hang Thu Hoi": "Kiểm hàng thu hồi", "SX Kiem Ke": "Phiếu kiểm kê (SX)", "SX Xuat Dau": "Phiếu xuất dầu (SX)",
	"SX Nhap Bot": "Phiếu nhập bột (SX)", "SX QC Round": "Lượt kiểm QC", "SX Su Co": "Sự cố sản xuất",
	"SX So Xem": "Ký xem sổ (SX)", "SX Tai Lieu Doc": "Xác nhận đọc tài liệu (SX)",
	"Display Point": "Điểm trưng bày", "Display Participation": "Đăng ký trưng bày",
	"Display Reward Payout": "Chi thưởng trưng bày", "Promotion Program": "Chương trình khuyến mại",
	"Channel Sales Target": "Chỉ tiêu bán theo kênh", "MT Payment Advice": "Báo có siêu thị (MT)",
	"MT Discount Sheet": "Bảng chiết khấu siêu thị (MT)", "MT Store": "Cửa hàng siêu thị (MT)",
	"Comment": "Bình luận", "File": "Tệp đính kèm", "Workspace": "Trang làm việc", "Report": "Báo cáo",
	"DocType": "Loại chứng từ", "Data Import": "Nhập dữ liệu", "BC Settings": "Cấu hình BC", "Event": "Sự kiện",
	"Task": "Công việc", "Project": "Dự án", "Note": "Ghi chú", "Account": "Tài khoản kế toán",
	"Serial and Batch Bundle": "Gói số lô / sê-ri", "Serial No": "Số sê-ri", "Batch": "Lô hàng",
	"Item Group": "Nhóm hàng", "Customer Group": "Nhóm khách hàng", "Supplier Group": "Nhóm nhà cung cấp",
	"Territory": "Khu vực", "Price List": "Bảng giá", "Pricing Rule": "Quy tắc giá", "Sales Person": "Nhân viên bán hàng",
	"Sales Partner": "Đại lý / đối tác bán hàng", "Cost Center": "Trung tâm chi phí", "Mode of Payment": "Hình thức thanh toán",
	"UOM": "Đơn vị tính", "Brand": "Thương hiệu", "Product Bundle": "Gói sản phẩm", "Shipping Rule": "Quy tắc vận chuyển",
	"Installation Note": "Phiếu lắp đặt", "Maintenance Schedule": "Lịch bảo trì", "Maintenance Visit": "Phiếu bảo trì",
	"Period Closing Voucher": "Phiếu khoá sổ kỳ", "Process Payment Reconciliation": "Đối chiếu thanh toán",
	"Supplier Scorecard Period": "Kỳ chấm điểm nhà cung cấp", "Bank Guarantee": "Bảo lãnh ngân hàng",
	"Asset Shift Allocation": "Phân ca tài sản", "Cost Center Allocation": "Phân bổ trung tâm chi phí",
	"Sales Forecast": "Dự báo bán hàng", "Proforma Invoice": "Hoá đơn chiếu lệ", "Warranty Claim": "Yêu cầu bảo hành",
	"Department": "Bộ phận", "Designation": "Chức danh", "Branch": "Chi nhánh", "Holiday List": "Lịch nghỉ",
	"Fiscal Year": "Năm tài chính", "Campaign": "Chiến dịch", "Terms and Conditions": "Điều khoản",
	"Activity Type": "Loại hoạt động", "Activity Cost": "Chi phí hoạt động", "Bank Reconciliation Tool": "Đối chiếu ngân hàng",
}
# Tên Report / Workspace chuẩn hay gặp (route query-report/… và Workspaces/…) — ngoài bảng thì thử bản dịch của Frappe.
REPORT_LABELS = {
	"General Ledger": "Sổ cái", "Accounts Receivable": "Công nợ phải thu",
	"Accounts Receivable Summary": "Tổng hợp công nợ phải thu", "Accounts Payable": "Công nợ phải trả",
	"Accounts Payable Summary": "Tổng hợp công nợ phải trả", "Trial Balance": "Bảng cân đối số phát sinh",
	"Balance Sheet": "Bảng cân đối kế toán", "Profit and Loss Statement": "Báo cáo kết quả kinh doanh",
	"Cash Flow": "Lưu chuyển tiền tệ", "Gross Profit": "Lợi nhuận gộp", "Sales Analytics": "Phân tích bán hàng",
	"Sales Register": "Sổ bán hàng", "Purchase Register": "Sổ mua hàng", "Stock Balance": "Tồn kho",
	"Stock Ledger": "Sổ kho", "Stock Projected Qty": "Tồn kho dự kiến", "Stock Ageing": "Tuổi tồn kho",
	"Item-wise Sales History": "Lịch sử bán theo mặt hàng", "Customer Ledger Summary": "Tổng hợp công nợ khách hàng",
	"Supplier Ledger Summary": "Tổng hợp công nợ nhà cung cấp", "Sales Order Analysis": "Phân tích đơn bán hàng",
	"Purchase Order Analysis": "Phân tích đơn mua hàng", "Delivery Note Trends": "Xu hướng giao hàng",
	"Sales Invoice Trends": "Xu hướng hoá đơn bán hàng", "Payment Ledger": "Sổ thanh toán",
}
WORKSPACE_LABELS = {
	"Home": "Trang chủ", "Selling": "Bán hàng", "Buying": "Mua hàng", "Stock": "Kho", "Accounting": "Kế toán",
	"Accounts": "Kế toán", "Manufacturing": "Sản xuất", "Projects": "Dự án", "CRM": "Khách hàng (CRM)",
	"Assets": "Tài sản", "Support": "Hỗ trợ", "Quality": "Chất lượng", "HR": "Nhân sự", "Payables": "Phải trả",
	"Receivables": "Phải thu", "Financial Reports": "Báo cáo tài chính", "Tools": "Công cụ", "Settings": "Cài đặt",
	"ERPNext Settings": "Cài đặt ERPNext", "Users": "Người dùng", "Integrations": "Tích hợp", "Website": "Trang web",
	"Build": "Xây dựng", "Subcontracting": "Gia công ngoài",
}
KIND_LABELS = {
	"create": "Tạo", "edit": "Sửa", "submit": "Duyệt", "cancel": "Huỷ", "amend": "Sửa đổi (amend)", "delete": "Xoá",
	"comment": "Bình luận", "attach": "Đính kèm", "assign": "Giao việc", "assign_done": "Hoàn thành việc được giao",
	"workflow": "Chuyển bước duyệt", "share": "Chia sẻ", "login": "Đăng nhập", "logout": "Đăng xuất",
	"login_failed": "Đăng nhập sai", "view": "Xem trang",
}
ACTION_KINDS = ("create", "edit", "submit", "cancel", "amend", "delete", "comment", "attach", "assign", "assign_done",
	"workflow", "share")
COMMENT_KINDS = {"Comment": "comment", "Attachment": "attach", "Assigned": "assign",
	"Assignment Completed": "assign_done", "Workflow": "workflow", "Shared": "share"}
DOCSTATUS_KIND = {(0, 1): "submit", (1, 2): "cancel", (2, 0): "amend"}
COUNT_KEYS = ACTION_KINDS + ("view", "login", "logout", "login_failed")
STATUS_RANK = {"online": 0, "recent": 1, "offline": 2}
SOURCES = ("sessions", "versions", "creations", "deleted", "comments", "auth", "routes", "todo", "employees")
NOTES = (
	"Thao tác hiện ngay khi nhân viên lưu. Tạo: loại chứng từ có duyệt hoặc bật “Theo dõi thay đổi” (Track Changes); sửa / "
	"duyệt / huỷ: chỉ loại bật “Theo dõi thay đổi”; xoá, bình luận, đính kèm, giao việc: mọi chứng từ nghiệp vụ. Bản ghi "
	"máy tự sinh và bản ghi hệ thống (tệp đính kèm, chia sẻ, việc được giao…) không tính.",
	"Trạng thái trực tuyến cập nhật khoảng mỗi 10 phút (ERPNext chỉ ghi phiên định kỳ).",
	"Trang đang xem có thể trễ tới khoảng 15 phút; mở form một chứng từ để xem không được ERPNext ghi lại.",
	"Đăng xuất do hệ thống tự ghi không tính: phiên hết hạn / bị đóng khi trong ngày chưa có hoạt động nào trước đó, phiên "
	"cũ bị đóng ngay lúc nhân viên đăng nhập máy khác.",
	"Quản trị “đăng nhập thay” nhân viên: lượt đăng nhập và lượt sửa / duyệt mang dấu “quản trị đăng nhập thay”; chứng từ "
	"tạo, bình luận, trang xem và trạng thái trực tuyến lúc đó vẫn ghi cho nhân viên.",
	"Việc chạy tự động của hệ thống (job nền) ghi dưới tài khoản Administrator, hiện là \"Quản trị hệ thống\".",
)
LIST_VIEWS = {"List": "Danh sách {}", "Report": "Báo cáo dạng bảng {}", "Kanban": "Kanban {}", "Calendar": "Lịch {}",
	"Tree": "Cây {}"}

_CATALOG_KEY = CACHE_PREFIX + "hoat_dong:catalog"
_TODO_KEY = CACHE_PREFIX + "hoat_dong:todo"
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SAFE_DT = re.compile(r"^\w[\w \-]*$")          # tên DocType được nội suy vào SQL (trong backtick)
_BRACE = re.compile(r"\{([^{}]*)\}")
_FIELDLIKE = re.compile(r"^[a-z_][a-z0-9_]*$")
_DATE_TOKENS = frozenset({"YYYY", "YY", "MM", "DD", "WW", "FY", "MON", "timestamp"})
_DS_RE = re.compile(r'"docstatus"\s*,\s*(\d+)\s*,\s*(\d+)')
_WS = re.compile(r"\s+")
# Mẫu LIKE lọc trước (giá trị field không tạo được đúng chuỗi có dấu nháy này — JSON thoát nháy bên trong giá trị):
# mục ["docstatus", a, b] của "changed" (khoá "docstatus": của dòng bảng con có dấu ':' nên không khớp), khoá
# impersonated_by, và khoá "changed" (dòng Version lúc tạo bằng nhập dữ liệu không có — bỏ, đã có sự kiện tạo).
_LIKE_DS, _LIKE_IMP, _LIKE_CHANGED = '%"docstatus",%', '%"impersonated_by":%', '%"changed"%'


# ─── Tiện ích ────────────────────────────────────────────────────────────────
def _uid(user: str) -> str:
	return hashlib.sha1(f"bc-hd:{user}".encode()).hexdigest()[:12]


def _hm(t):
	return t.strftime("%H:%M") if t else None


def _hms(t):
	return t.strftime("%H:%M:%S") if t else None


def _dt(v):
	"""Giá trị DB → datetime (cột Datetime trả datetime; User.last_login là cột chuỗi)."""
	if isinstance(v, datetime.datetime):
		return v
	if isinstance(v, datetime.date):
		return datetime.datetime.combine(v, datetime.time())
	if not v:
		return None
	try:
		return datetime.datetime.fromisoformat(str(v).strip()[:26])
	except ValueError:
		return None


def _clean(v, limit: int = 80, cut: bool = False):
	"""Chuỗi hiển thị: None nếu rỗng hoặc có "@"; dài quá `limit` → None (tên chứng từ) hoặc cắt "…" (tên người / đối tác)."""
	if v is None:
		return None
	s = _WS.sub(" ", str(v)).strip()
	if not s or "@" in s:
		return None
	if len(s) > limit:
		return s[: limit - 1] + "…" if cut else None
	return s


def _int(v):
	return v if isinstance(v, int) and not isinstance(v, bool) else None


def _log(part: str, e: BaseException) -> None:
	"""Error Log không dữ liệu (như bc.ai.collect): tên loại lỗi + mã lỗi số + các dòng code. KHÔNG str(e), không biến
	cục bộ — lời lỗi SQL có thể chứa giá trị (tài khoản, tên chứng từ)."""
	try:
		noi = " <- ".join(f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} {f.name}"
			for f in reversed(traceback.extract_tb(e.__traceback__)[-6:]))
		args = getattr(e, "args", None) or ()
		ma = f" {args[0]}" if args and _int(args[0]) is not None else ""
		frappe.log_error(title=f"bc.hoat_dong {part}", message=f"{type(e).__name__}{ma} tại {noi or '?'}")
	except Exception:  # noqa: BLE001 — ghi nhật ký hỏng không được làm hỏng payload
		pass


# ─── Danh mục DocType + chỉ mục (cache 1 giờ) ───────────────────────────────
def _catalog() -> dict:
	"""{dt: {DocType: [module, autoname, istable, issingle, is_virtual, track_changes, is_submittable]} (track_changes /
	autoname đã phủ Property Setter của Customize Form), ix: {DocType: [có chỉ mục creation, có chỉ mục modified]} (chỉ
	bảng đang có), col: cột tên đối tác có thật, nso: {DocType: options của field naming_series} (DocField / Custom Field,
	Property Setter đè), untracked: [DocType có duyệt, đang dùng, chưa bật Theo dõi thay đổi], rep / ws / dash: tên Report
	/ Workspace công khai / Dashboard (đối chiếu route)}."""
	hit = frappe.cache().get_value(_CATALOG_KEY)
	if hit is not None:
		return hit
	dts = {}
	for r in frappe.db.sql("""SELECT `name`, `module`, `autoname`, `istable`, `issingle`, `is_virtual`, `track_changes`,
			`is_submittable` FROM `tabDocType`""", as_dict=True):
		if r.name:
			dts[r.name] = [r.module or "", r.autoname or "", cint(r.istable), cint(r.issingle), cint(r.is_virtual),
				cint(r.track_changes), cint(r.is_submittable)]
	ix: dict = {}
	# MỘT truy vấn: bảng có mặt (khoá chính `name`) + chỉ mục mở đầu bằng creation / modified.
	for tbl, col in frappe.db.sql("""SELECT `TABLE_NAME`, `COLUMN_NAME` FROM information_schema.STATISTICS
			WHERE TABLE_SCHEMA = DATABASE() AND SEQ_IN_INDEX = 1 AND COLUMN_NAME IN %(c)s""",
			{"c": ("name", "creation", "modified")}):
		if not str(tbl).startswith("tab"):
			continue
		x = ix.setdefault(str(tbl)[3:], [False, False])
		if col == "creation":
			x[0] = True
		elif col == "modified":
			x[1] = True
	nso = _customized(dts, ix)
	cols: dict = {}
	want = sorted({c for _k, c1, c2 in PARTY.values() for c in (c1, c2) if c})
	for tbl, col in frappe.db.sql("""SELECT `TABLE_NAME`, `COLUMN_NAME` FROM information_schema.COLUMNS
			WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN %(t)s AND COLUMN_NAME IN %(c)s""",
			{"t": tuple(f"tab{d}" for d in PARTY), "c": tuple(want)}):
		cols.setdefault(str(tbl)[3:], []).append(col)

	def names(dt, sql, params=None):
		if dt not in ix:
			return []
		try:
			return [r[0] for r in frappe.db.sql(sql, params or {}) if r[0]]  # {} chứ không None: Frappe ghép (None,)
		except Exception as ex:  # noqa: BLE001 — thiếu cột (bản Frappe cũ): route loại này thành "Trang khác"
			_log(f"catalog {dt}", ex)
			return []

	out = {"dt": dts, "ix": ix, "col": cols, "nso": nso, "untracked": _untracked(dts, ix),
		"rep": names("Report", "SELECT `name` FROM `tabReport`"),
		"ws": names("Workspace", "SELECT `name` FROM `tabWorkspace` WHERE `public` = %(p)s", {"p": 1}),
		"dash": names("Dashboard", "SELECT `name` FROM `tabDashboard`")}
	frappe.cache().set_value(_CATALOG_KEY, out, expires_in_sec=CATALOG_TTL)
	return out


def _customized(dts: dict, ix: dict) -> dict:
	"""Phủ Customize Form lên danh mục (sửa dts tại chỗ): Property Setter track_changes / autoname của DocType; trả {DocType:
	options của field naming_series} (DocField của DocType chuẩn / Custom Field của app, Property Setter đè). Chỉ đọc bảng
	có mặt (ix); bảng / cột lệch → ghi Error Log, giữ tabDocType như cũ."""
	nso: dict = {}
	parts = [sql for dt, sql in (("DocField", "SELECT `parent`, `options` FROM `tabDocField` WHERE `fieldname` = %(f)s"),
		("Custom Field", "SELECT `dt`, `options` FROM `tabCustom Field` WHERE `fieldname` = %(f)s")) if dt in ix]
	if parts:
		try:
			for dt, opts in frappe.db.sql(" UNION ALL ".join(parts), {"f": "naming_series"}):
				if dt in dts:
					nso[dt] = str(opts or "")
		except Exception as ex:  # noqa: BLE001 — không đọc được: coi như không biết options (giữ luật theo autoname)
			_log("catalog naming_series", ex)
	if "Property Setter" not in ix:
		return nso
	try:  # bật / tắt Theo dõi thay đổi, đổi cách đặt tên, sửa mẫu dãy số (Document Naming Settings cũng ghi ở đây)
		for dt, kind, prop, val in frappe.db.sql("""SELECT `doc_type`, `doctype_or_field`, `property`, `value`
				FROM `tabProperty Setter` WHERE (`doctype_or_field` = %(d)s AND `property` IN %(p)s)
				OR (`doctype_or_field` = %(df)s AND `field_name` = %(f)s AND `property` = %(o)s)""",
				{"d": "DocType", "p": ("track_changes", "autoname"), "df": "DocField", "f": "naming_series",
				"o": "options"}):
			if dt not in dts:
				continue
			if kind == "DocField":
				nso[dt] = str(val or "")
			elif prop == "track_changes":
				dts[dt][5] = cint(val)
			elif prop == "autoname":
				dts[dt][1] = str(val or "")
	except Exception as ex:  # noqa: BLE001
		_log("catalog property setter", ex)
	return nso


def _untracked(dts: dict, ix: dict) -> list:
	"""DocType có duyệt (is_submittable) đang dùng (bảng có ít nhất một dòng) mà chưa bật Theo dõi thay đổi — Frappe không
	ghi Version cho chúng nên KHÔNG thấy được sửa / duyệt / huỷ (vd. Báo giá, Yêu cầu vật tư, Phiếu kiểm kê kho của
	ERPNext gốc). MỘT câu UNION ALL (mỗi bảng LIMIT 1); lỗi thì báo cả danh sách ứng viên (thà báo thừa)."""
	gap = sorted(dt for dt, (mod, _a, istable, issingle, virtual, tc, sub) in dts.items()
		if sub and not tc and not (istable or issingle or virtual) and mod not in SYSTEM_MODULES and dt not in SKIP
		and dt in ix and _SAFE_DT.match(dt))
	if not gap:
		return []
	try:
		sel = [f"(SELECT %(i{j})s AS i FROM `tab{dt}` LIMIT 1)" for j, dt in enumerate(gap)]
		used = {gap[r[0]] for r in frappe.db.sql(" UNION ALL ".join(sel), {f"i{j}": j for j in range(len(gap))})}
	except Exception as ex:  # noqa: BLE001
		_log("catalog untracked", ex)
		return gap
	return [dt for dt in gap if dt in used]


def _candidates(cat: dict) -> tuple[list, list]:
	"""([(DocType, "creation" | "modified")], [DocType có bảng nhưng không chỉ mục]) — xem docstring module, mục 2."""
	scan, skipped = [], []
	for dt, (mod, _auto, istable, issingle, virtual, tc, sub) in cat["dt"].items():
		if istable or issingle or virtual or not (tc or sub) or mod in SYSTEM_MODULES or dt in SKIP:
			continue
		x = cat["ix"].get(dt)
		if x is None or not _SAFE_DT.match(dt):
			continue
		if x[0]:
			scan.append((dt, "creation"))
		elif x[1]:
			scan.append((dt, "modified"))
		else:
			skipped.append(dt)
	return sorted(scan), sorted(skipped)


def _window(mode: str) -> str:
	"""Điều kiện cửa sổ ngày dùng đúng chỉ mục của bảng (modified ≥ creation luôn đúng)."""
	if mode == "creation":
		return "`creation` >= %(s)s AND `creation` < %(e)s"
	return "`modified` >= %(s)s AND `creation` >= %(s)s AND `creation` < %(e)s"


def _mode_of(cat: dict, dt: str):
	x = cat["ix"].get(dt)
	if not x:
		return None
	return "creation" if x[0] else "modified" if x[1] else None


# ─── Chính sách tên / nhãn ──────────────────────────────────────────────────
def _plain_series(pattern: str) -> bool:
	"""Mẫu dãy chấm của Frappe ("ACC-SINV-.YYYY.-.####") không ghép giá trị field: parse_naming_series thay đoạn
	".tên_field." / "{field}" bằng giá trị của chứng từ (vd. "BH-.customer_name.-.####") — đoạn nào trông như tên field
	(chữ thường, số, gạch dưới) hoặc {…} không phải mốc ngày thì coi là có."""
	for tok in _BRACE.findall(pattern):
		t = tok.strip()
		if t not in _DATE_TOKENS and not (t and set(t) == {"#"}):
			return False
	for part in pattern.split("."):
		p = part.strip()
		if p and "#" not in p and p not in _DATE_TOKENS and _FIELDLIKE.match(p):
			return False
	return True


def is_series(autoname, options=None) -> bool:
	"""Tên chứng từ là dãy số máy cấp (không mang giá trị field): autoincrement / mẫu có # mà không có {field} ngoài mốc
	ngày (và không có đoạn ".tên_field." trong dãy chấm) / naming_series: khi mọi mẫu trong options của field
	naming_series cũng vậy (options = None: không biết options → coi là dãy số như mẫu chuẩn của ERPNext)."""
	a = str(autoname or "").strip()
	low = a.lower()
	if low == "autoincrement":
		return True
	if low.startswith("naming_series:"):
		return options is None or all(_plain_series(o.strip()) for o in str(options).split("\n") if o.strip())
	if not a or low in ("hash", "prompt", "uuid") or low.startswith("field:"):
		return False
	fmt = low.startswith("format:")
	body = a[len("format:"):] if fmt else a
	if "#" not in body:
		return False
	if fmt:
		return all(t.strip() in _DATE_TOKENS or (t.strip() and set(t.strip()) == {"#"}) for t in _BRACE.findall(body))
	return _plain_series(body)


def is_sensitive(dt: str, module: str | None) -> bool:
	if not dt or dt in SENSITIVE_DOCTYPES or (module or "") in SENSITIVE_MODULES or dt.startswith(SENSITIVE_PREFIXES):
		return True
	return bool(_SENSITIVE_RE.search(_plain(dt)) or _SENSITIVE_RE.search(_plain(module or "")))


OTHER_DOC = "Chứng từ khác"
_VI: dict = {}   # bản dịch đã tra trong lượt dựng đang chạy (_build xoá đầu mỗi lượt)


def _vi(name) -> str | None:
	"""Bản dịch tiếng Việt của Frappe / ERPNext cho tên DocType / Report / Workspace (chuỗi dịch được) — cố định lang="vi"
	vì payload dùng chung mọi người xem. Không có bản dịch / lỗi → None."""
	if name in _VI:
		return _VI[name]
	try:
		t = _(name, lang="vi")
	except Exception:  # noqa: BLE001 — bản Frappe không nhận lang / chưa nạp bản dịch: dùng tên gốc
		t = None
	t = _clean(t) if isinstance(t, str) and t.strip() != str(name).strip() else None
	_VI[name] = t
	return t


def _label(dt) -> str | None:
	if not dt:
		return None
	return LABELS.get(dt) or _vi(dt) or _clean(dt) or OTHER_DOC


def _counted(cat: dict, dt) -> bool:
	"""Bản ghi Version / Deleted Document / Comment trên DocType này có là thao tác của nhân viên không: không thuộc SKIP
	(máy tự sinh) và không thuộc module hệ thống — tệp đính kèm, chia sẻ (DocShare), bình luận, Version, ToDo… mà Frappe
	xoá / ghi kèm khi xoá hay sửa chứng từ khác (như luật ứng viên của nguồn tạo). DocType lạ (không còn trong danh mục)
	vẫn tính, nhãn "Chứng từ khác"."""
	if dt in SKIP:
		return False
	info = cat["dt"].get(dt)
	return info is None or info[0] not in SYSTEM_MODULES


def _shown(cat: dict, dt: str, dn, title=None, cond=None) -> tuple:
	"""(doc, customer, supplier) hiển thị được của chứng từ (dt, dn) — title / cond: tên đối tác + cột điều kiện."""
	info = cat["dt"].get(dt)
	if info is None or is_sensitive(dt, info[0]):  # DocType lạ (đã xoá / chuỗi rác) cũng coi như nhạy cảm
		return None, None, None
	doc = cust = supp = None
	cfg = PARTY.get(dt)
	if dt in ("Customer", "Supplier"):
		name = _clean(title, cut=True) or _clean(dn)
		return (None, name, None) if dt == "Customer" else (None, None, name)
	if dt == "Item" or is_series(info[1], (cat.get("nso") or {}).get(dt)):
		doc = _clean(dn)
	if cfg:
		key = cfg[0]
		if dt == "Quotation" and cond != "Customer":
			key = None
		elif dt == "Payment Entry":
			key = PARTY_TYPE_KEY.get(cond) if isinstance(cond, str) else None
		t = _clean(title, cut=True) if key else None
		if key == "customer":
			cust = t
		elif key == "supplier":
			supp = t
	return doc, cust, supp


def view_label(route, cat: dict) -> tuple:
	"""(nhãn, DocType | None) của một route lưu ở Route History — chỉ phần khớp CHÍNH XÁC tên có thật."""
	parts = str(route or "").split("/")
	if len(parts) < 2:
		return OTHER_VIEW, None
	head, name = parts[0], parts[1]
	dts = cat["dt"]
	if head == "List" and len(parts) >= 3 and name in dts and parts[2] in LIST_VIEWS:
		return LIST_VIEWS[parts[2]].format(_label(name)), name
	if head == "Tree" and name in dts:
		return LIST_VIEWS["Tree"].format(_label(name)), name
	if head == "print" and name in dts:
		return f"In {_label(name)}", name
	for h, pool, tpl, names in (("query-report", "rep", "Báo cáo {}", REPORT_LABELS),
			("Workspaces", "ws", "Trang {}", WORKSPACE_LABELS), ("dashboard-view", "dash", "Bảng điều khiển {}", {})):
		if head == h and name in cat[pool]:  # cat[pool]: set (dựng trong _build) hoặc list (gọi lẻ)
			n = _clean(name) and (names.get(name) or _vi(name) or _clean(name))
			if n:
				return tpl.format(n), None
	return OTHER_VIEW, None


def _view_time(c, m):
	"""Giờ của một lượt xem trang: `creation` do TRÌNH DUYỆT gửi (Frappe giữ nguyên khi ghi từ hàng đợi), `modified` = giờ
	MÁY CHỦ lúc ghi (cron 15 phút) → giờ thật nằm trong [modified − VIEW_LAG_MIN, modified]. Giờ trình duyệt nằm ngoài
	khoảng đó (đồng hồ máy lệch, gọi API tự gửi giờ để lùi giờ bắt đầu / giữ mình "trực tuyến") → dùng giờ máy chủ ghi."""
	if c is None or m is None:
		return c
	return c if m - datetime.timedelta(minutes=VIEW_LAG_MIN) <= c <= m else m


# ─── Nguồn ──────────────────────────────────────────────────────────────────
def _people(day_start, day_end) -> dict:
	"""{user: người} — System User (bật / tắt) + Administrator. Gắn Employee qua user_id (ưu tiên đang làm)."""
	ppl = {}
	for r in frappe.db.sql("""SELECT `name`, `full_name`, `enabled`, `user_type`, `last_login`, `last_active`
			FROM `tabUser` WHERE `user_type` = %(su)s OR `name` = %(adm)s""", {"su": SYSTEM_USER, "adm": ADMIN},
			as_dict=True):
		if r.name == "Guest" or not (r.user_type == SYSTEM_USER or r.name == ADMIN):
			continue
		la = _dt(r.last_active)
		ppl[r.name] = {"user": r.name, "uid": _uid(r.name), "full_name": r.full_name, "enabled": bool(cint(r.enabled)),
			"emp": None, "last_login": _dt(r.last_login),
			"last_active": la if la and day_start <= la < day_end else None,
			"sess": None, "acts": [], "auth": [], "views": [], "todos": [], "open_todos": 0}
	return ppl


def _employees(ppl: dict) -> bool:
	if not frappe.db.table_exists("Employee"):
		return False
	rows = frappe.db.sql("""SELECT `user_id` AS u, `employee_name` AS nm, `department` AS dep, `designation` AS des,
			`status` AS st FROM `tabEmployee` WHERE `user_id` IN %(u)s ORDER BY `creation` DESC""",
		{"u": tuple(ppl) or ("\x00",)}, as_dict=True)
	for r in rows:
		p = ppl.get(r.u)
		if p is None:
			continue
		if p["emp"] is None or (r.st == "Active" and p["emp"].st != "Active"):
			p["emp"] = r
	return True


def _sessions(ppl: dict) -> bool:
	if not frappe.db.table_exists("Sessions"):
		return False
	for u, t in frappe.db.sql("""SELECT `user`, MAX(`lastupdate`) FROM `tabSessions` WHERE `status` = %(st)s
			GROUP BY `user`""", {"st": "Active"}):
		p = ppl.get(u)
		if p is not None:
			p["sess"] = _dt(t)
	return True


def _creation_batch(part: list, cat: dict, s, e) -> list:
	sel, params = [], {"s": s, "e": e, "lim": TABLE_LIMIT + 1}
	for j, (dt, mode) in enumerate(part):
		cfg = PARTY.get(dt)
		have = set(cat["col"].get(dt) or ())
		c1 = f"`{cfg[1]}`" if cfg and cfg[1] in have else "NULL"
		c2 = f"`{cfg[2]}`" if cfg and cfg[2] and cfg[2] in have else "NULL"
		params[f"i{j}"] = j
		sel.append(f"(SELECT %(i{j})s AS i, `name` AS n, `owner` AS o, `creation` AS c, {c1} AS p1, {c2} AS p2 "
			f"FROM `tab{dt}` WHERE {_window(mode)} ORDER BY `creation` DESC LIMIT %(lim)s)")
	return [(part[r[0]][0],) + tuple(r[1:]) for r in frappe.db.sql(" UNION ALL ".join(sel), params)]


def _creations(scan: list, cat: dict, s, e, info: dict) -> list:
	"""Dòng tạo mới [(DocType, name, owner, creation, tên đối tác, điều kiện)] — gộp UNION ALL theo lô; lô lỗi thì chạy từng
	bảng, bảng lỗi bị bỏ (đếm vào skipped)."""
	rows = []
	for i in range(0, len(scan), BATCH):
		part = scan[i:i + BATCH]
		try:
			rows += _creation_batch(part, cat, s, e)
			info["scanned"] += len(part)
		except Exception:  # noqa: BLE001 — vd. bảng lệch collation không UNION được: chạy từng bảng, không ghi log
			for one in part:
				try:
					rows += _creation_batch([one], cat, s, e)
					info["scanned"] += 1
				except Exception as ex2:  # noqa: BLE001
					_log("creations", ex2)
					info["failed"].append(one[0])
	per: dict = {}
	for r in rows:
		per[r[0]] = per.get(r[0], 0) + 1
	over = {dt for dt, n in per.items() if n > TABLE_LIMIT}
	if over:
		info["truncated"] += [f"creations:{dt}" for dt in sorted(over)]
		keep: dict = {}
		out = []
		for r in sorted(rows, key=lambda x: x[3] or datetime.datetime.min, reverse=True):
			if r[0] in over:
				keep[r[0]] = keep.get(r[0], 0) + 1
				if keep[r[0]] > TABLE_LIMIT:
					continue
			out.append(r)
		rows = out
	return rows


def _versions(cat: dict, s, e, info: dict):
	mode = _mode_of(cat, "Version")
	if not mode:
		return None
	rows = frappe.db.sql(f"""SELECT `ref_doctype` AS dt, `docname` AS dn, `owner` AS o, `creation` AS c,
			(`data` LIKE %(p_ch)s) AS ch,
			CASE WHEN `data` LIKE %(p_ds)s OR `data` LIKE %(p_imp)s THEN `data` END AS d
		FROM `tabVersion` WHERE {_window(mode)} ORDER BY `creation` DESC LIMIT %(lim)s""",
		{"s": s, "e": e, "lim": SOURCE_LIMIT + 1, "p_ch": _LIKE_CHANGED, "p_ds": _LIKE_DS, "p_imp": _LIKE_IMP},
		as_dict=True)
	if len(rows) > SOURCE_LIMIT:
		info["truncated"].append("versions")
		rows = rows[:SOURCE_LIMIT]
	return rows


def version_kind(raw) -> tuple:
	"""(loại, đăng nhập thay?) từ Version.data — chỉ đọc chuyển docstatus và khoá impersonated_by."""
	if not raw:
		return "edit", False
	try:
		d = json.loads(raw)
	except (TypeError, ValueError):
		d = None
	if isinstance(d, dict):
		kind = "edit"
		for ch in d.get("changed") or ():
			if isinstance(ch, (list, tuple)) and len(ch) == 3 and ch[0] == "docstatus":
				kind = DOCSTATUS_KIND.get((_int(ch[1]), _int(ch[2])), "edit")
		return kind, "impersonated_by" in d
	m = None
	for m in _DS_RE.finditer(str(raw)):  # JSON hỏng / bị cắt: mục docstatus cuối cùng
		pass
	kind = DOCSTATUS_KIND.get((int(m.group(1)), int(m.group(2))), "edit") if m else "edit"
	return kind, '"impersonated_by":' in str(raw)


def _simple(cat: dict, dt: str, sql: str, s, e, extra: dict | None = None, info: dict | None = None, part: str = ""):
	"""Một nguồn nhật ký đọc theo cửa sổ ngày (None = nguồn tắt: không bảng / không chỉ mục)."""
	mode = _mode_of(cat, dt)
	if not mode:
		return None
	rows = frappe.db.sql(sql.format(w=_window(mode)), {"s": s, "e": e, "lim": SOURCE_LIMIT + 1, **(extra or {})},
		as_dict=True)
	if len(rows) > SOURCE_LIMIT and info is not None:
		info["truncated"].append(part)
		rows = rows[:SOURCE_LIMIT]
	return rows


def _todos(ppl: dict, fresh: bool = False) -> bool:
	"""Việc đang mở của từng người (tình trạng hiện tại, không theo ngày): số việc ĐỦ (COUNT … OVER) + TODOS_PER việc đầu
	(hạn sớm trước, không hạn cuối, giao sau trước) — MỘT câu, cache TODO_TTL giây dùng chung get_live / get_day
	(tabToDo không có chỉ mục theo người nhận / trạng thái: câu này quét bảng, khối thời gian thực gọi mỗi phút không quét
	lại); fresh (refresh=1) đọc lại."""
	if not frappe.db.table_exists("ToDo"):
		return False
	hit = None if fresh else frappe.cache().get_value(_TODO_KEY)
	if not isinstance(hit, dict):
		hit = {}
		for u, rt, rn, d, n in frappe.db.sql("""SELECT `u`, `rt`, `rn`, `d`, `n` FROM (SELECT `allocated_to` AS u,
				`reference_type` AS rt, `reference_name` AS rn, `date` AS d, COUNT(*) OVER (PARTITION BY `allocated_to`) AS n,
				ROW_NUMBER() OVER (PARTITION BY `allocated_to` ORDER BY `date` IS NULL, `date`, `creation` DESC) AS k
				FROM `tabToDo` WHERE `status` = %(st)s AND `allocated_to` IN %(u)s) AS x WHERE `k` <= %(per)s
				ORDER BY `u`, `k`""", {"st": "Open", "u": tuple(sorted(ppl)) or ("\x00",), "per": TODOS_PER}):
			if isinstance(u, str):
				h = hit.setdefault(u, {"n": cint(n), "todos": []})
				h["todos"].append([rt if isinstance(rt, str) else None, rn if isinstance(rn, str) else None,
					iso(d) if d else None])
		frappe.cache().set_value(_TODO_KEY, hit, expires_in_sec=TODO_TTL)
	for u, h in hit.items():
		p = ppl.get(u)
		if p is not None:
			p["open_todos"] = cint(h.get("n"))
			p["todos"] = [{"rt": rt, "rn": rn, "d": d} for rt, rn, d in (h.get("todos") or ())[:TODOS_PER]]
	return True


def _titles(cat: dict, need: dict) -> dict:
	"""{(DocType, name): (tên đối tác, điều kiện)} cho chứng từ có đối tác mà sự kiện không mang sẵn tên (sửa / duyệt /
	bình luận / việc giao) — một câu UNION ALL cho mọi DocType đối tác; lỗi thì từng DocType (DocType lỗi bỏ qua)."""
	try:
		return _titles_q(cat, need)
	except Exception:  # noqa: BLE001
		out = {}
		for dt in sorted(need):
			try:
				out.update(_titles_q(cat, {dt: need[dt]}))
			except Exception as ex:  # noqa: BLE001
				_log("titles", ex)
		return out


def _titles_q(cat: dict, need: dict) -> dict:
	sel, params, order = [], {}, []
	for dt in sorted(need):
		cfg = PARTY.get(dt)
		have = set(cat["col"].get(dt) or ())
		if not cfg or dt not in cat["ix"] or cfg[1] not in have:
			continue
		names = tuple(sorted(need[dt]))[:SOURCE_LIMIT]
		j = len(order)
		order.append(dt)
		c2 = f"`{cfg[2]}`" if cfg[2] and cfg[2] in have else "NULL"
		params[f"i{j}"], params[f"n{j}"] = j, names
		sel.append(f"(SELECT %(i{j})s AS i, `name` AS n, `{cfg[1]}` AS p1, {c2} AS p2 FROM `tab{dt}` "
			f"WHERE `name` IN %(n{j})s)")
	if not sel:
		return {}
	return {(order[r[0]], r[1]): (r[2], r[3]) for r in frappe.db.sql(" UNION ALL ".join(sel), params)}


# ─── Dựng payload ───────────────────────────────────────────────────────────
def _person_name(p: dict) -> str:
	emp = p["emp"]
	if emp is not None and _clean(emp.nm, cut=True):
		return _clean(emp.nm, cut=True)
	if p["user"] == ADMIN:
		return ADMIN_LABEL
	return _clean(p["full_name"], cut=True) or NO_NAME


def _status(p: dict, now, is_today: bool) -> str:
	"""Hôm nay: trực tuyến nếu phiên / thao tác / trang xem / đăng nhập ≥ now − 15 phút (và không đăng xuất sau đó, trừ khi
	phiên vẫn được ghi trong 15 phút); vừa rời nếu ≥ now − 60 phút; còn lại ngoại tuyến. Ngày đã qua: luôn ngoại tuyến."""
	if not is_today:
		return "offline"
	on = now - datetime.timedelta(minutes=ONLINE_MIN)
	recent = now - datetime.timedelta(minutes=RECENT_MIN)
	if p["sess"] and p["sess"] >= on:
		return "online"
	pres = p["presence"]
	out = p["t_logout"]
	if pres and pres >= on and not (out and out >= pres):
		return "online"
	last = max([t for t in (pres, out) if t], default=None)
	return "recent" if last and last >= recent else "offline"


def _build(day: datetime.date, now: datetime.datetime, live: bool, fresh: bool = False) -> dict:
	s = datetime.datetime.combine(day, datetime.time())
	e = s + datetime.timedelta(days=1)
	is_today = day == now.date()
	src = {k: False for k in SOURCES}
	info = {"scanned": 0, "failed": [], "truncated": []}
	_VI.clear()
	try:
		cat = _catalog()
	except Exception as ex:  # noqa: BLE001 — không đọc được danh mục: mọi nguồn theo bảng tắt, người vẫn hiện
		_log("catalog", ex)
		cat = {"dt": {}, "ix": {}, "col": {}, "nso": {}, "untracked": [], "rep": [], "ws": [], "dash": []}
	cat = dict(cat, rep=set(cat["rep"]), ws=set(cat["ws"]), dash=set(cat["dash"]))

	try:
		ppl = _people(s, e)
	except Exception as ex:  # noqa: BLE001
		_log("people", ex)
		ppl = {}
	try:
		src["employees"] = _employees(ppl)
	except Exception as ex:  # noqa: BLE001
		_log("employees", ex)
	if is_today:
		try:
			src["sessions"] = _sessions(ppl)
		except Exception as ex:  # noqa: BLE001
			_log("sessions", ex)
	else:
		src["sessions"] = None

	raw = []          # sự kiện thô: {t, u, kind, dt, dn, imp, p1, p2, has_title}
	auth = []
	failed_unknown = 0
	scan, skipped = _candidates(cat)
	try:
		for dt, dn, o, c, p1, p2 in _creations(scan, cat, s, e, info):
			raw.append({"t": _dt(c), "u": o, "kind": "create", "dt": dt, "dn": dn, "imp": False, "p1": p1, "p2": p2,
				"has_title": dt in PARTY})
		src["creations"] = info["scanned"] > 0  # mọi bảng ứng viên đều thiếu chỉ mục / lỗi → nguồn coi như tắt
	except Exception as ex:  # noqa: BLE001
		_log("creations", ex)

	try:
		rows = _versions(cat, s, e, info)
		if rows is not None:
			for r in rows:
				if not _counted(cat, r.dt) or (r.ch is not None and not cint(r.ch)):
					continue  # bản ghi máy sinh / hệ thống / dòng Version lúc tạo (nhập dữ liệu) — đã có sự kiện tạo
				kind, imp = version_kind(r.d)
				raw.append({"t": _dt(r.c), "u": r.o, "kind": kind, "dt": r.dt, "dn": r.dn, "imp": imp})
			src["versions"] = True
	except Exception as ex:  # noqa: BLE001
		_log("versions", ex)

	try:
		rows = _simple(cat, "Deleted Document", """SELECT `deleted_doctype` AS dt, `deleted_name` AS dn, `owner` AS o,
				`creation` AS c FROM `tabDeleted Document` WHERE {w} ORDER BY `creation` DESC LIMIT %(lim)s""", s, e,
			info=info, part="deleted")
		if rows is not None:
			# Xoá một chứng từ kéo theo xoá tệp đính kèm / chia sẻ / sổ phụ (mỗi cái một dòng Deleted Document): chỉ giữ
			# DocType được tính (_counted).
			raw += [{"t": _dt(r.c), "u": r.o, "kind": "delete", "dt": r.dt, "dn": r.dn, "imp": False, "gone": True}
				for r in rows if _counted(cat, r.dt)]
			src["deleted"] = True
	except Exception as ex:  # noqa: BLE001
		_log("deleted", ex)

	try:
		rows = _simple(cat, "Comment", """SELECT `comment_type` AS ct, `reference_doctype` AS dt, `reference_name` AS dn,
				`owner` AS o, `creation` AS c FROM `tabComment` WHERE {w} AND `comment_type` IN %(ct)s
				ORDER BY `creation` DESC LIMIT %(lim)s""", s, e, {"ct": tuple(COMMENT_KINDS)}, info=info, part="comments")
		if rows is not None:
			for r in rows:
				kind = COMMENT_KINDS.get(r.ct) if isinstance(r.ct, str) else None
				if kind and _counted(cat, r.dt):
					raw.append({"t": _dt(r.c), "u": r.o, "kind": kind, "dt": r.dt, "dn": r.dn, "imp": False})
			src["comments"] = True
	except Exception as ex:  # noqa: BLE001
		_log("comments", ex)

	try:
		rows = _simple(cat, "Activity Log", """SELECT `user` AS u, `operation` AS op, `status` AS st, `creation` AS c
				FROM `tabActivity Log` WHERE {w} AND (`operation` IN %(ops)s OR `status` = %(failed)s)
				ORDER BY `creation` DESC LIMIT %(lim)s""", s, e, {"ops": ("Login", "Logout", "Impersonate"),
				"failed": "Failed"}, info=info, part="auth")
		if rows is not None:
			imp_at: dict = {}   # user → giờ các dòng "Impersonate" (user = nhân viên bị đăng nhập thay)
			for r in rows:
				if r.st == "Failed":
					kind = "login_failed"
				elif r.op == "Login" and r.st == "Success":
					kind = "login"
				elif r.op == "Logout":
					kind = "logout"
				elif r.op == "Impersonate":
					if r.u in ppl and isinstance(r.u, str) and _dt(r.c):
						imp_at.setdefault(r.u, []).append(_dt(r.c))
					continue
				else:
					continue
				if r.u in ppl and isinstance(r.u, str):
					auth.append({"t": _dt(r.c), "u": r.u, "kind": kind, "imp": False})
				elif kind == "login_failed":
					failed_unknown += 1  # id gõ sai / tài khoản ngoài (Website User…): chỉ đếm, không bao giờ trả ra
			# Frappe ghi "Impersonate" rồi (cùng request) "Login" của nhân viên: lượt đăng nhập đó là của quản trị.
			win = datetime.timedelta(seconds=IMP_SEC)
			for a in auth:
				if a["kind"] == "login" and a["t"] and any(t0 <= a["t"] <= t0 + win for t0 in imp_at.get(a["u"], ())):
					a["imp"] = True
			src["auth"] = True
	except Exception as ex:  # noqa: BLE001
		_log("auth", ex)

	views = []
	try:
		rows = _simple(cat, "Route History", """SELECT `user` AS u, `route` AS r, `creation` AS c, `modified` AS m
				FROM `tabRoute History` WHERE {w} ORDER BY `creation` DESC LIMIT %(lim)s""", s, e, info=info, part="routes")
		if rows is not None:
			future = now + datetime.timedelta(minutes=FUTURE_MIN)
			for r in rows:
				t = _view_time(_dt(r.c), _dt(r.m))
				if not t or not (s <= t < e) or t > future or r.u not in ppl:
					continue
				label, vdt = view_label(r.r, cat)
				views.append({"t": t, "u": r.u, "label": label, "dt": vdt})
			src["routes"] = True
	except Exception as ex:  # noqa: BLE001
		_log("routes", ex)

	try:
		src["todo"] = _todos(ppl, fresh)
	except Exception as ex:  # noqa: BLE001
		_log("todo", ex)

	# Chỉ người được xét; bỏ dòng thiếu giờ.
	raw = [x for x in raw if x["t"] and isinstance(x["u"], str) and x["u"] in ppl and isinstance(x["dt"], str)]
	# Sửa đổi (amend) = chứng từ mới chèn + Version 2→0: bỏ sự kiện "tạo" trùng của đúng chứng từ đó.
	amended = {(x["u"], x["dt"], x["dn"]) for x in raw if x["kind"] == "amend"}
	if amended:
		raw = [x for x in raw if not (x["kind"] == "create" and (x["u"], x["dt"], x["dn"]) in amended)]
	raw.sort(key=lambda x: (x["t"], ACTION_KINDS.index(x["kind"])))

	# Gộp sửa liên tiếp (cùng người, cùng chứng từ, cách nhau ≤ 10 phút).
	events, last_of = [], {}
	for x in raw:
		key = (x["u"], x["dt"], x["dn"])
		prev = last_of.get(key)
		if x["kind"] == "edit" and prev is not None and prev["kind"] == "edit" \
				and (x["t"] - prev["t"]).total_seconds() <= COLLAPSE_SEC:
			prev["repeat"] += 1
			prev["t"] = x["t"]
			prev["imp"] = prev["imp"] or x["imp"]
			continue
		ev = dict(x, repeat=1)
		events.append(ev)
		last_of[key] = ev

	# Tên đối tác cho sự kiện không mang sẵn (Version / Comment / ToDo của chứng từ còn tồn tại).
	need: dict = {}
	for x in events:
		if x["dt"] in PARTY and not x.get("has_title") and not x.get("gone") and isinstance(x["dn"], str):
			need.setdefault(x["dt"], set()).add(x["dn"])
	for p in ppl.values():
		for t in p["todos"]:
			if t["rt"] in PARTY and isinstance(t["rn"], str):
				need.setdefault(t["rt"], set()).add(t["rn"])
	titles = _titles(cat, need) if need else {}

	def shown(dt, dn, ev=None):
		if ev is not None and ev.get("has_title"):
			return _shown(cat, dt, dn, ev.get("p1"), ev.get("p2"))
		if ev is not None and ev.get("gone"):
			return _shown(cat, dt, dn)
		t = titles.get((dt, dn)) or (None, None)
		return _shown(cat, dt, dn, t[0], t[1])

	# ── Gắn vào từng người ──
	hourly, hourly_people = [0] * 24, [set() for _h in range(24)]
	for x in raw:
		hourly[x["t"].hour] += 1
		hourly_people[x["t"].hour].add(x["u"])
	out_events = []
	for x in events:
		doc, cust, supp = shown(x["dt"], x["dn"], x)
		known = x["dt"] in cat["dt"]  # DocType lạ (đã xoá / chuỗi rác trong nhật ký): không trả nguyên chuỗi
		ev = {"t": x["t"], "time": _hms(x["t"]), "uid": ppl[x["u"]]["uid"], "kind": x["kind"],
			"doctype": x["dt"] if known else None, "label": _label(x["dt"]) if known else OTHER_DOC, "doc": doc,
			"customer": cust, "supplier": supp, "repeat": x["repeat"], "impersonated": bool(x["imp"])}
		ppl[x["u"]]["acts"].append(ev)
		out_events.append(ev)
	for a in auth:
		if not a["t"]:
			continue
		ev = {"t": a["t"], "time": _hms(a["t"]), "uid": ppl[a["u"]]["uid"], "kind": a["kind"], "doctype": None,
			"label": KIND_LABELS[a["kind"]], "doc": None, "customer": None, "supplier": None, "repeat": 1,
			"impersonated": bool(a["imp"])}
		ppl[a["u"]]["auth"].append(ev)
		out_events.append(ev)
	for v in views:
		ppl[v["u"]]["views"].append(v)

	people = []
	dropped = set()   # id() của sự kiện đăng xuất không phải của nhân viên (bỏ khỏi dòng sự kiện)
	close = datetime.timedelta(seconds=IMP_SEC)   # Logout phiên cũ → Login phiên mới: cùng một lượt đăng nhập
	for p in ppl.values():
		acts, vw = p["acts"], p["views"]
		act_t = [ev["t"] for ev in acts]
		view_t = [v["t"] for v in vw]
		pings = [t for t in (p["sess"], p["last_active"]) if t and s <= t < e]  # phiên còn mở từ hôm trước: không tính
		logins = [ev["t"] for ev in p["auth"] if ev["kind"] == "login" and not ev["impersonated"]]
		# Đăng xuất chỉ là của nhân viên khi trước nó (cùng ngày) đã có dấu hiệu của chính người đó và ngay sau nó không có
		# lượt đăng nhập của chính người đó; không thì là dòng Frappe tự ghi (dọn phiên hết hạn / đóng phiên cũ) → bỏ.
		marks = act_t + view_t + logins + pings
		au = []
		for ev in p["auth"]:
			if ev["kind"] == "logout" and (not any(t <= ev["t"] for t in marks)
					or any(ev["t"] <= t <= ev["t"] + close for t in logins)):
				dropped.add(id(ev))
			else:
				au.append(ev)
		if not p["enabled"] and not (acts or au or vw):
			continue  # tài khoản đã tắt: chỉ hiện khi có hoạt động trong ngày
		counts = {k: 0 for k in COUNT_KEYS}
		by_dt: dict = {}
		for ev in acts:
			counts[ev["kind"]] += ev["repeat"]
			k2 = (ev["doctype"], ev["label"])
			by_dt[k2] = by_dt.get(k2, 0) + ev["repeat"]
		for ev in au:
			if not ev["impersonated"]:  # lượt quản trị đăng nhập thay: chỉ hiện ở dòng sự kiện (có nhãn), không đếm
				counts[ev["kind"]] += 1
		counts["view"] = len(vw)
		logouts = [ev["t"] for ev in au if ev["kind"] == "logout"]
		p["presence"] = max(act_t + view_t + logins + pings, default=None)
		p["t_logout"] = max(logouts, default=None)
		first = min(act_t + view_t + logins, default=None)
		last = max(act_t + view_t + logins + logouts, default=None)
		seen = max([t for t in (last, p["presence"]) if t], default=None)
		status = _status(p, now, is_today)
		# Đang làm: hoạt động mới nhất (thao tác / trang xem / đăng nhập / đăng xuất), cùng giờ thì thao tác trước.
		cands = [(ev["t"], 2, ev) for ev in acts] + [(v["t"], 1, v) for v in vw] + [(ev["t"], 0, ev) for ev in au
			if ev["kind"] != "login_failed" and not ev["impersonated"]]
		current = None
		if cands:
			t, _r, c = max(cands, key=lambda z: (z[0], z[1]))
			if "kind" in c:
				current = {"kind": c["kind"], "label": c["label"], "doctype": c["doctype"], "doc": c["doc"],
					"customer": c["customer"], "supplier": c["supplier"], "time": _hm(t)}
			else:
				current = {"kind": "view", "label": c["label"], "doctype": c["dt"], "doc": None, "customer": None,
					"supplier": None, "time": _hm(t)}
		emp = p["emp"]
		dept = None
		if emp is not None:
			dept = _clean(ten_bo_phan(emp.dep), cut=True) if emp.dep else NO_DEPT
		person = {"uid": p["uid"], "employee_name": _person_name(p), "department": dept,
			"designation": _clean(emp.des, cut=True) if emp is not None else None, "enabled": p["enabled"],
			"status": status, "last_seen": _hm(seen), "first": _hm(first), "last": _hm(last),
			"last_login": p["last_login"].isoformat(timespec="seconds") if p["last_login"] else None,
			"actions": sum(counts[k] for k in ACTION_KINDS), "counts": counts,
			"top": [{"doctype": dt, "label": lb, "n": n} for (dt, lb), n in sorted(by_dt.items(),
				key=lambda z: (-z[1], _plain(z[0][1] or "")))[:3]],
			"current": current, "open_todos": p["open_todos"], "_sort": seen,
			"_active": bool(acts or vw or logins or logouts)}
		if not live:
			person["todos"] = []
			for r in p["todos"][:TODOS_PER]:   # đã theo thứ tự: hạn sớm trước, không hạn cuối, giao sau trước
				dt = r["rt"] or None
				doc, cust, supp = shown(dt, r["rn"]) if dt else (None, None, None)
				known = dt in cat["dt"]
				person["todos"].append({"label": (_label(dt) if known else OTHER_DOC) if dt else "Việc không gắn chứng từ",
					"doctype": dt if known else None, "doc": doc, "customer": cust, "supplier": supp,
					"date": iso(r["d"]) if r["d"] else None})
		people.append(person)
	if dropped:
		out_events = [ev for ev in out_events if id(ev) not in dropped]
	people.sort(key=lambda x: (STATUS_RANK[x["status"]], -(x["_sort"].timestamp() if x["_sort"] else 0),
		_plain(x["employee_name"]), x["uid"]))

	# ── Tổng hợp ──
	action_events = [ev for ev in out_events if ev["kind"] in ACTION_KINDS]
	auth_events = [ev for ev in out_events if ev["kind"] not in ACTION_KINDS]
	k = {kd: sum(ev["repeat"] for ev in action_events if ev["kind"] == kd) for kd in ACTION_KINDS}
	summary = {
		"people_total": sum(1 for p in ppl.values() if p["enabled"] or p["user"] == ADMIN),
		"online": sum(1 for x in people if x["status"] == "online"),
		"recent": sum(1 for x in people if x["status"] == "recent"),
		"active": sum(1 for x in people if x["actions"] > 0),
		"actions": sum(k.values()), "creates": k["create"], "edits": k["edit"], "submits": k["submit"],
		"cancels": k["cancel"], "amends": k["amend"], "deletes": k["delete"],
		"comments": sum(k[x] for x in ("comment", "attach", "assign", "assign_done", "workflow", "share")),
		"logins": sum(1 for ev in auth_events if ev["kind"] == "login" and not ev["impersonated"]),
		"failed_logins": sum(1 for ev in auth_events if ev["kind"] == "login_failed"),
		"failed_unknown": failed_unknown, "views": len(views),
	}
	depts: dict = {}
	for x in people:
		d = depts.setdefault(x["department"] or NO_EMPLOYEE, {"department": x["department"] or NO_EMPLOYEE, "people": 0,
			"online": 0, "active": 0, "actions": 0})
		d["people"] += 1
		d["online"] += x["status"] == "online"
		d["active"] += x["actions"] > 0
		d["actions"] += x["actions"]
	by_department = sorted(depts.values(), key=lambda d: (-d["actions"], -d["people"], _plain(d["department"])))
	dts: dict = {}
	for ev in action_events:
		d = dts.setdefault((ev["doctype"], ev["label"]), {"doctype": ev["doctype"], "label": ev["label"], "n": 0,
			"people": set()})
		d["n"] += ev["repeat"]
		d["people"].add(ev["uid"])
	by_doctype = sorted(({**d, "people": len(d["people"])} for d in dts.values()),
		key=lambda d: (-d["n"], _plain(d["label"] or "")))

	out_events.sort(key=lambda ev: (ev["t"], ev["kind"] in ACTION_KINDS), reverse=True)
	views.sort(key=lambda v: v["t"], reverse=True)
	meta = {
		"date": iso(day), "is_today": is_today, "time": now.strftime("%H:%M"),
		"server_now": now.isoformat(timespec="seconds"), "ttl": LIVE_TTL if (live or is_today) else PAST_TTL,
		"online_minutes": ONLINE_MIN, "recent_minutes": RECENT_MIN,
		"min_date": iso(now.date() - datetime.timedelta(days=DAYS_BACK)),
		"delay_minutes": {"online": 10, "views": 15}, "notes": list(NOTES), "kinds": dict(KIND_LABELS),
		"sources": src, "scanned_doctypes": info["scanned"],
		"skipped_doctypes": len(skipped) + len(info["failed"]),
		"skipped_names": sorted(skipped + info["failed"])[:30],
		"untracked": sorted(({"doctype": dt, "label": _label(dt)} for dt in cat.get("untracked") or () if dt in cat["dt"]),
			key=lambda x: (_plain(x["label"] or ""), x["doctype"])),
	}
	trunc = list(info["truncated"])
	if live:
		shown_people = [x for x in people if x["status"] != "offline" or x["_active"]]
		meta["people_cap"] = PEOPLE_LIVE
		meta["people_more"] = max(0, len(shown_people) - PEOPLE_LIVE)
		people_out, events_out = shown_people[:PEOPLE_LIVE], out_events[:EVENTS_LIVE]
		by_doctype = by_doctype[:DOCTYPES_LIVE]
		if meta["people_more"]:
			trunc.append("people")
	else:
		people_out, events_out = people, out_events[:EVENTS_DAY]
		if len(out_events) > EVENTS_DAY:
			trunc.append("events")
		if len(views) > VIEWS_DAY:
			trunc.append("views")
	for x in people_out:
		x.pop("_sort", None)
		x.pop("_active", None)
	meta["truncated"] = bool(trunc)
	meta["truncated_parts"] = trunc
	payload = {
		"meta": meta, "summary": summary, "people": people_out,
		"events": [{kk: vv for kk, vv in ev.items() if kk != "t"} for ev in events_out],
		"hourly": hourly, "hourly_people": [len(x) for x in hourly_people],
		"by_department": by_department, "by_doctype": by_doctype,
	}
	if not live:
		payload["views"] = [{"time": _hms(v["t"]), "uid": ppl[v["u"]]["uid"], "label": v["label"], "doctype": v["dt"]}
			for v in views[:VIEWS_DAY]]
	return payload


def _day_of(date, today: datetime.date) -> datetime.date:
	"""Ngày hợp lệ: hôm nay → DAYS_BACK ngày trước; None / "" = hôm nay. Sai dạng / tương lai / quá cũ → ValidationError."""
	if date in (None, ""):
		return today
	if isinstance(date, datetime.datetime):
		day = date.date()
	elif isinstance(date, datetime.date):
		day = date
	else:
		txt = str(date).strip()
		if not _DATE_RE.match(txt):
			frappe.throw(_("Ngày không hợp lệ — dùng dạng YYYY-MM-DD."))
		try:
			day = datetime.date.fromisoformat(txt)
		except ValueError:
			frappe.throw(_("Ngày không hợp lệ — dùng dạng YYYY-MM-DD."))
	if day > today:
		frappe.throw(_("Chưa có hoạt động của ngày trong tương lai."))
	if day < today - datetime.timedelta(days=DAYS_BACK):
		frappe.throw(_("Chỉ xem được {0} ngày gần nhất (ERPNext tự dọn nhật ký đăng nhập / trang xem sau 90 ngày).")
			.format(DAYS_BACK + 1))
	return day


@frappe.whitelist()
def get_live(refresh=0):
	"""Hoạt động nhân viên HÔM NAY cho khối trên #/thoi-gian-thuc: người trực tuyến / vừa rời / có hoạt động hôm nay (≤ 40),
	20 sự kiện mới nhất, top 8 loại chứng từ; không có danh sách trang xem / việc giao."""
	_guard("hoat-dong")
	now = now_datetime()
	today = now.date()
	minute = now.strftime("%H:%M")
	return cached(cache_key("hoat_dong.get_live", {"m": f"{iso(today)} {minute}"}),
		lambda: _build(today, now, live=True, fresh=bool(cint(refresh))), ttl=LIVE_TTL, refresh=refresh)


@frappe.whitelist()
def get_day(date=None, refresh=0):
	"""Hoạt động nhân viên của một ngày (mặc định hôm nay) cho #/hoat-dong — xem docstring module."""
	_guard("hoat-dong")
	now = now_datetime()
	today = now.date()
	day = _day_of(date, today)
	if day == today:
		key = cache_key("hoat_dong.get_day", {"d": iso(day), "m": now.strftime("%H:%M")})
		ttl = LIVE_TTL
	else:
		key, ttl = cache_key("hoat_dong.get_day", {"d": iso(day)}), PAST_TTL
	return cached(key, lambda: _build(day, now, live=False, fresh=bool(cint(refresh))), ttl=ttl, refresh=refresh)

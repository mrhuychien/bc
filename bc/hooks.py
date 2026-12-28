# -*- coding: utf-8 -*-
"""Frappe hooks for bc — Báo cáo điều hành cho Ban lãnh đạo RVHG."""

from . import __version__ as app_version  # noqa: F401

app_name = "bc"
app_title = "BC Ban lãnh đạo"
app_publisher = "Hoang Giang JSC"
app_description = "Báo cáo điều hành cho Ban lãnh đạo RVHG (chỉ đọc)"
app_email = "chien@1nguoi.com"
app_license = "MIT"

# Assets của SPA nạp riêng trong www/bc.html — không nhồi vào desk/web.
app_include_css = []
app_include_js = []
web_include_css = []
web_include_js = []

# Tệp giao diện của /bc và /bc_xuong theo đường dẫn mang phiên bản /bc-assets/<phiên bản>/… (bc/asset_renderer.py)
page_renderer = ["bc.asset_renderer.BCAssetRenderer"]

# Fixtures: chỉ Role "BC Viewer". Quyền BC Settings nằm trong DocPerm chuẩn của
# DocType JSON (System Manager đọc/ghi, BC Viewer đọc) — không Custom DocPerm.
fixtures = [
	{"doctype": "Role", "filters": [["name", "in", ["BC Viewer"]]]},
]

# Trước khi xoá một bản ghi (frappe.delete_doc, không force), Frappe dò mọi trường Link trỏ tới nó và chặn
# (LinkExistsError) nếu còn dòng nào trỏ vào — frappe/model/delete_doc.py: check_if_doc_is_linked → get_linked_docs.
# Danh sách này gồm các DocType CHỨA trường Link mà lượt dò khi xoá bỏ qua. Liên kết của số hệ thống cũ
# (BC Sales History Customer.customer → Customer, BC Sales History Item.item → Item) thuộc app báo cáo chỉ đọc: không
# được cản việc xoá Customer / Item thật. Liên kết trỏ tới bản ghi đã xoá được tính như chưa khớp ở mọi nơi (LEFT JOIN
# bảng thật), "Khớp lại" dọn nó. Bảng số BC Sales History KHÔNG nằm đây: dòng khách / mã hàng cũ còn số liệu trỏ tới thì
# vẫn không xoá lẻ được.
ignore_links_on_delete = ["BC Sales History Customer", "BC Sales History Item"]

# Seed mặc định BC Settings (ngày Tết, nhóm hàng) — idempotent, không làm chết install.
after_install = "bc.install.after_install"
after_migrate = "bc.install.after_migrate"  # điền mặc định cho ô cấu hình mới (Single không tự nhận default khi migrate)

# Trợ lý AI: 05:30 mỗi sáng; bản tin tuần thứ Hai 06:00; bản tin tháng 07:00 ngày 2 — theo múi giờ của site (System
# Settings › Time Zone). Chỉ xếp hàng job nền.
scheduler_events = {
	"cron": {
		"30 5 * * *": ["bc.ai.jobs.daily"],
		"0 6 * * 1": ["bc.ai.jobs.weekly"],
		"0 7 2 * *": ["bc.ai.jobs.monthly"],
	},
}

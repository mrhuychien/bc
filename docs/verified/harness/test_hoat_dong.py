"""test_hoat_dong.py — bc.api.hoat_dong: "Hoạt động nhân viên" (ai đang làm gì trên ERPNext, làm việc gì trong ngày).

MariaDB thật, schema ĐỦ (mọi bảng từ DocType JSON v16 + app tuỳ biến của bộ thử), dữ liệu TỔNG HỢP (tên giả,
@example.com). Trong DB riêng của bộ này (BC_TEST_DB, mặc định bc_test_hd) bộ thử dựng chỉ mục như Frappe v16 lúc CREATE
TABLE (index creation(creation); thêm index modified(modified) khi sort_field = modified) và tự tạo tabSessions (bảng
khung của Frappe, không có DocType) — schema.py dùng chung KHÔNG đổi chỉ mục của bộ khác.

Kiểm: kiểm tĩnh (SQL chỉ SELECT, không cột cấm, không mạng, bc/ai không dùng); guard (không quyền / mảng ẩn / guard
trước cache); gắn người (Employee.user_id, full_name, Administrator, tài khoản tắt, Guest / Website User bị loại); từng
nguồn + loại sự kiện; Version JSON gọn (v16) + thụt dòng (bản cũ) + đăng nhập thay + dòng lúc nhập dữ liệu; gộp sửa liên
tiếp; chính sách tên chứng từ; route; DocType ứng viên + bảng chỉ có chỉ mục modified + bảng không chỉ mục bị bỏ; trạng
thái ở biên 14:59 / 15:00 / 15:01 / 60 phút; ngày đã qua; kiểm ngày; bất biến số; cache theo phút + refresh + TTL; quét
riêng tư (bí mật gieo vào mọi cột cấm); nguồn hỏng không làm hỏng payload; hiệu năng trên schema đủ (≥ 500 thao tác,
30 người làm + 15 người chỉ trực tuyến). Ca sửa sau rà soát (HD-RV-01 … 11): đăng xuất Frappe tự ghi (phiên hết hạn /
bị đóng, phiên cũ đóng ngay trong lượt đăng nhập máy khác) không phải của nhân viên; quản trị đăng nhập thay
(Impersonate + Login); giờ trang xem theo giờ máy chủ ghi; xoá / bình luận / sửa bản ghi hệ thống; Customize Form
(Property Setter track_changes / autoname / options) + bảng meta.untracked; mẫu dãy số ghép field; ToDo đếm đủ + cache
5′; nhãn tiếng Việt (bảng nhãn, bản dịch Frappe); TABLE_LIMIT → truncated_parts; Tree / print với tên DocType lạ. Bảng
Property Setter / Custom Field tự tạo (bộ JSON của bộ thử không có frappe/custom).

Chạy: cd docs/verified/harness && APPS_ROOT=/home/user ERPNEXT_SRC_ROOT=<.src> BC_APP_ROOT=<bc> BC_TEST_DB=bc_test_hd \\
	python3 -B test_hoat_dong.py
"""
from __future__ import annotations

import ast
import datetime
import glob
import hashlib
import itertools
import json
import os
import re
import time

import schema
from seed import Check, bc_settings, insert, reset
from paths import BC_ROOT

import frappe  # noqa: E402  (fake)
import frappe.utils as fu  # noqa: E402

# ─── Chỉ mục như Frappe v16 lúc CREATE TABLE — chỉ trong DB của bộ này ────────
_ddl_goc = schema.ddl


def _ddl_v16(name, d, extra):
	sql = _ddl_goc(name, d, extra)
	if d.get("istable"):
		return sql
	keys = ["KEY `creation` (`creation`)"]
	if d.get("sort_field") == "modified":
		keys.append("KEY `modified` (`modified`)")
	return sql.replace("PRIMARY KEY (`name`)", ",\n  ".join(keys + ["PRIMARY KEY (`name`)"]))


schema.ddl = _ddl_v16

from bc.api import hoat_dong as hd  # noqa: E402

c = Check()
D = fu.FAKE_TODAY                      # 27/10/2026
NOW0 = fu.FAKE_NOW_TIME                # 10:30:00
VIEWER, ADMIN, NOROLE = "viewer@example.com", "Administrator", "khach@example.com"
NV = {i: f"nv{i}@example.com" for i in range(1, 9)}
WEB = "web@example.com"
_n = itertools.count(1)
SESSIONS_DDL = """CREATE TABLE `tabSessions` (`user` varchar(255) DEFAULT NULL, `sid` varchar(255) DEFAULT NULL,
	`sessiondata` longtext, `ipaddress` varchar(16) DEFAULT NULL, `lastupdate` datetime(6) DEFAULT NULL,
	`status` varchar(20) DEFAULT NULL, KEY `sid` (`sid`)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
# Bảng của Customize Form (bộ JSON của bộ thử không có frappe/custom): chỉ các cột module đọc + cột thường gặp.
PS_DDL = """CREATE TABLE `tabProperty Setter` (`name` varchar(140) NOT NULL, `owner` varchar(140) DEFAULT NULL,
	`creation` datetime(6) DEFAULT NULL, `modified` datetime(6) DEFAULT NULL, `doctype_or_field` varchar(140) DEFAULT NULL,
	`doc_type` varchar(140) DEFAULT NULL, `field_name` varchar(140) DEFAULT NULL, `row_name` varchar(140) DEFAULT NULL,
	`property` varchar(140) DEFAULT NULL, `property_type` varchar(140) DEFAULT NULL, `value` text, `default_value`
	varchar(140) DEFAULT NULL, PRIMARY KEY (`name`), KEY `doc_type` (`doc_type`))
	ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
CF_DDL = """CREATE TABLE `tabCustom Field` (`name` varchar(140) NOT NULL, `owner` varchar(140) DEFAULT NULL,
	`creation` datetime(6) DEFAULT NULL, `modified` datetime(6) DEFAULT NULL, `dt` varchar(140) DEFAULT NULL,
	`module` varchar(140) DEFAULT NULL, `label` varchar(140) DEFAULT NULL, `fieldname` varchar(140) DEFAULT NULL,
	`fieldtype` varchar(140) DEFAULT NULL, `options` text, PRIMARY KEY (`name`), KEY `dt` (`dt`))
	ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
# Bí mật gieo vào cột cấm — không được xuất hiện trong payload (json.dumps) của get_live / get_day.
SECRETS = ("SESSIONSECRET", "SIDSECRET", "10.1.2.3", "SUBJECTSECRET", "10.9.8.7", "ALNAMESECRET", "typedsecret",
	"VERSIONSECRET", "COMMENTSECRET", "TODOSECRET", "DELETEDSECRET", "ROUTESECRET", "BANKSECRET", "PHONESECRET",
	"CCCDSECRET", "ZALOSECRET", "IBANSECRET", "PASSPORTSECRET", "personal-secret", "example.com", "<script", "<img",
	"onerror", "LEADSECRET", "EMPADVANCESECRET", "HASHSECRET", "PROMPTSECRET", "FIELDSECRET", "WHSECRET", "HR-EMP-",
	"SALARYSECRET", "NSSECRET", "CONTACTSECRET", "ADFSECRET", "NV-00001", "10.20.30.40", "RIVSECRET",
	"9999999999", "LUONGSECRET", "Khách @ Lạ", "Unknown User", "NV1@EXAMPLE")


def at(h, m=0, s=0, day=0, us=0):
	return datetime.datetime.combine(D + datetime.timedelta(days=day), datetime.time(h, m, s, us))


def set_now(h, m=0, s=0):
	fu.FAKE_NOW_TIME = datetime.time(h, m, s)


def uid(u):
	return hashlib.sha1(f"bc-hd:{u}".encode()).hexdigest()[:12]


def nm(prefix):
	return f"{prefix}-{next(_n):06d}"


# ─── Gieo dữ liệu ───────────────────────────────────────────────────────────
def user(u, full_name, enabled=1, user_type="System User", **kw):
	insert("User", u, full_name=full_name, enabled=enabled, user_type=user_type, owner=ADMIN,
		creation=at(8, day=-60), modified=at(8, day=-60), last_ip="10.20.30.40", **kw)


def doc(dt, name, owner, t, modified=None, **kw):
	insert(dt, name, owner=owner, modified_by=owner, creation=t, modified=modified or t, **kw)
	return name


def diff(changed=(), **extra):
	d = {"added": [], "changed": [list(x) for x in changed], "data_import": None, "removed": [], "row_changed": [],
		"updater_reference": None}
	d.update(extra)
	return d


def v16(d):        # frappe.as_json(diff, indent=None, separators=(",", ":")) của v16 (sort_keys, ensure_ascii)
	return json.dumps(d, sort_keys=True, separators=(",", ":"))


def legacy(d):     # bản cũ: as_json mặc định indent=1, nhiều dòng
	return json.dumps(d, sort_keys=True, indent=1)


def ver(dt, dn, owner, t, data):
	insert("Version", nm("VER"), ref_doctype=dt, docname=dn, owner=owner, modified_by=owner, creation=t, modified=t,
		data=data)


def alog(u, t, operation, status, owner=None):
	insert("Activity Log", nm("AL"), user=u, operation=operation, status=status, subject="SUBJECTSECRET Nhân viên Một",
		content="SUBJECTSECRET nội dung", ip_address="10.9.8.7", full_name="ALNAMESECRET", owner=owner or u,
		creation=t, modified=t)


def route(u, t, r):
	insert("Route History", nm("RH"), user=u, route=r, owner=ADMIN, creation=t, modified=t + datetime.timedelta(minutes=14))


def route_at(u, c, m, r):
	"""Dòng Route History: c = `creation` trình duyệt gửi, m = `modified` (giờ máy chủ lúc ghi từ hàng đợi)."""
	insert("Route History", nm("RH"), user=u, route=r, owner=ADMIN, creation=c, modified=m)


def prop(dt, prop_, value, field=None):
	"""Property Setter của Customize Form (DocType hoặc field) — xoá cache danh mục để lần dựng sau đọc lại."""
	insert("Property Setter", nm("PS"), doctype_or_field="DocField" if field else "DocType", doc_type=dt,
		field_name=field, property=prop_, property_type="Text" if field else "Check", value=value, owner=ADMIN,
		creation=at(1, day=-5), modified=at(1, day=-5))
	frappe.cache().delete_value(hd._CATALOG_KEY)


def series_field(dt, options, custom=False):
	"""Field naming_series của DocType: DocField (DocType chuẩn) hoặc Custom Field (app / người dùng thêm)."""
	if custom:
		insert("Custom Field", nm("CF"), dt=dt, module="Selling", label="Series", fieldname="naming_series",
			fieldtype="Select", options=options, owner=ADMIN, creation=at(1, day=-5), modified=at(1, day=-5))
	else:
		insert("DocField", nm("DF"), parent=dt, parenttype="DocType", parentfield="fields", idx=1, label="Series",
			fieldname="naming_series", fieldtype="Select", options=options, owner=ADMIN, creation=at(1, day=-5),
			modified=at(1, day=-5))
	frappe.cache().delete_value(hd._CATALOG_KEY)


def comment(u, t, ct, dt, dn):
	insert("Comment", nm("CMT"), comment_type=ct, reference_doctype=dt, reference_name=dn,
		content="COMMENTSECRET nội dung bình luận", comment_email=u, comment_by="ALNAMESECRET", ip_address="10.9.8.7",
		owner=u, creation=t, modified=t)


def todo(u, status, rt=None, rn=None, date=None, t=None):
	t = t or at(7, day=-3)
	insert("ToDo", nm("TD"), status=status, allocated_to=u, reference_type=rt, reference_name=rn, date=date,
		description="TODOSECRET mô tả việc", assigned_by=ADMIN, owner=ADMIN, creation=t, modified=t)


def deleted(u, t, dt, dn):
	insert("Deleted Document", nm("DEL"), deleted_doctype=dt, deleted_name=dn,
		data=json.dumps({"bank_ac_no": "DELETEDSECRET", "owner": u}), owner=u, creation=t, modified=t)


def session(u, t, status="Active"):
	frappe.db.sql("""INSERT INTO `tabSessions` (`user`, `sid`, `sessiondata`, `ipaddress`, `lastupdate`, `status`)
		VALUES (%s, %s, %s, %s, %s, %s)""", (u, f"SIDSECRET{next(_n)}",
		json.dumps({"csrf_token": "SESSIONSECRET", "session_ip": "10.1.2.3", "user": u}), "10.1.2.3", t, status))


def synthetic_doctype(name, module, autoname=None, **flags):
	"""DocType tổng hợp (khi bộ JSON của bộ thử không có) + bảng có chỉ mục creation như v16."""
	f = {"istable": 0, "issingle": 0, "is_virtual": 0, "track_changes": 1, "is_submittable": 0}
	f.update(flags)
	frappe.db.sql("""INSERT INTO `tabDocType` (`name`, `module`, `istable`, `issingle`, `is_virtual`, `track_changes`,
		`is_submittable`, `autoname`, `custom`) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)""",
		(name, module, f["istable"], f["issingle"], f["is_virtual"], f["track_changes"], f["is_submittable"], autoname))
	frappe.db.sql(f"""CREATE TABLE `tab{name}` (`name` varchar(140) NOT NULL, `owner` varchar(140) DEFAULT NULL,
		`modified_by` varchar(140) DEFAULT NULL, `creation` datetime(6) DEFAULT NULL, `modified` datetime(6) DEFAULT NULL,
		`docstatus` int(1) NOT NULL DEFAULT 0, KEY `creation` (`creation`), PRIMARY KEY (`name`))
		ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")


def indexes(dt):
	return {r[0] for r in frappe.db.sql("""SELECT DISTINCT `INDEX_NAME` FROM information_schema.STATISTICS
		WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s""", (f"tab{dt}",))}


def set_index(dt, creation, modified):
	have = indexes(dt)
	if "creation" in have and not creation:
		frappe.db.sql(f"ALTER TABLE `tab{dt}` DROP INDEX `creation`")
	if "creation" not in have and creation:
		frappe.db.sql(f"ALTER TABLE `tab{dt}` ADD INDEX `creation` (`creation`)")
	if "modified" in have and not modified:
		frappe.db.sql(f"ALTER TABLE `tab{dt}` DROP INDEX `modified`")
	if "modified" not in have and modified:
		frappe.db.sql(f"ALTER TABLE `tab{dt}` ADD INDEX `modified` (`modified`)")
	frappe.cache().delete_value(hd._CATALOG_KEY)


LONG_CUST = " ".join(["Công ty TNHH"] + ["Thương Mại Dịch Vụ"] * 6)
LONG_SINV = "ACC-SINV-2026-" + "9" * 80
# Bảng chính sách tên: (DocType, tên, field thêm, doc mong đợi, customer, supplier) — tạo bởi nv2 lúc 07:00 + i phút.
POLICY = [
	("Item", "ITEM-CODE-01", {"item_code": "ITEM-CODE-01", "item_name": "Mặt hàng Một"}, "ITEM-CODE-01", None, None),
	("Item Price", "HASHSECRET01", {"item_code": "ITEM-CODE-01"}, None, None, None),                 # hash
	("Asset Movement", "ACC-ASM-2026-00001", {}, "ACC-ASM-2026-00001", None, None),                  # format:…{YYYY}-{#####}
	("Appointment", "APMT-FIELDSECRET-0001", {}, None, None, None),                                  # format:APMT-{customer_name}-…
	("Accounting Dimension Filter", "ADFSECRET-00001", {}, None, None, None),                        # format:{field}-{#####}
	("Operation", "PROMPTSECRET Cắt", {}, None, None, None),                                         # Prompt
	("Quality Meeting", "QA-MEET-26-10-27-001", {}, "QA-MEET-26-10-27-001", None, None),             # .YY.-.MM.-.DD.-.###
	("Party Link", "ACC-PT-LNK-001", {}, "ACC-PT-LNK-001", None, None),                              # ACC-PT-LNK-.###.
	("Warehouse", "WHSECRET - HGC", {}, None, None, None),                                           # autoname trống
	("Employee", "HR-EMP-00009", {"employee_name": "Nhân viên Chín"}, None, None, None),             # nhạy cảm (DocType)
	("Sales Staff Profile", "NV-00001", {}, None, None, None),                                       # nhạy cảm dù là dãy số
	("SalaryDay", "SALARYSECRET-1", {}, None, None, None),                                           # nhạy cảm
	("SX Phieu Luong", "PL-2026-10-HR-EMP-00001", {}, None, None, None),                             # nhạy cảm + {field}
	("NS Su Kien", "NSSECRET-0001", {}, None, None, None),                                           # module NS (naming_series:)
	("Contact", "CONTACTSECRET", {}, None, None, None),                                              # module Contacts
	("Thu Luong Thang", "LUONGSECRET-00001", {}, None, None, None),                                  # tên khớp "luong"
	("Thu Duyet", "THU-DUYET-01", {}, None, None, None),                                             # chỉ is_submittable, autoname trống
	("Sales Invoice", "ACC-SINV-2026-x@example.com", {"customer": "CUST-X", "customer_name": "Khách @ Lạ"}, None, None, None),
	("Sales Invoice", LONG_SINV, {"customer": "CUST-0003", "customer_name": "Khách Ba"}, None, "Khách Ba", None),
	("Sales Invoice", "ACC-SINV-2026-00003", {"customer": "CUST-0004", "customer_name": LONG_CUST}, "ACC-SINV-2026-00003",
		LONG_CUST[:79] + "…", None),
	("Customer", "CUST-0003", {"customer_name": "Khách Ba"}, None, "Khách Ba", None),
	("Supplier", "SUP-0001", {"supplier_name": "Nhà Cung Cấp Một"}, None, None, "Nhà Cung Cấp Một"),
	("Quotation", "SAL-QTN-2026-00001", {"quotation_to": "Lead", "party_name": "CRM-LEAD-2026-00001",
		"customer_name": "LEADSECRET Người Lead"}, "SAL-QTN-2026-00001", None, None),
	("Quotation", "SAL-QTN-2026-00002", {"quotation_to": "Customer", "party_name": "CUST-0003",
		"customer_name": "Khách Báo Giá"}, "SAL-QTN-2026-00002", "Khách Báo Giá", None),
	("Payment Entry", "ACC-PAY-2026-00001", {"party_type": "Employee", "party": "HR-EMP-00001",
		"party_name": "EMPADVANCESECRET"}, "ACC-PAY-2026-00001", None, None),
	("Payment Entry", "ACC-PAY-2026-00002", {"party_type": "Customer", "party": "CUST-0003",
		"party_name": "Khách Thanh Toán"}, "ACC-PAY-2026-00002", "Khách Thanh Toán", None),
	("Payment Entry", "ACC-PAY-2026-00003", {"party_type": "Supplier", "party": "SUP-0001",
		"party_name": "NCC Nhận Tiền"}, "ACC-PAY-2026-00003", None, "NCC Nhận Tiền"),
	("Purchase Invoice", "ACC-PINV-2026-00001", {"supplier": "SUP-0001", "supplier_name": "NCC Hoá Đơn"},
		"ACC-PINV-2026-00001", None, "NCC Hoá Đơn"),
	("Purchase Order", "PUR-ORD-2026-00001", {"supplier": "SUP-0001", "supplier_name": "NCC Đơn Mua"},
		"PUR-ORD-2026-00001", None, "NCC Đơn Mua"),
	("Purchase Receipt", "MAT-PRE-2026-00001", {"supplier": "SUP-0001", "supplier_name": "NCC Nhập Mua"},
		"MAT-PRE-2026-00001", None, "NCC Nhập Mua"),
	("Supplier Quotation", "PUR-SQTN-2026-00001", {"supplier": "SUP-0001", "supplier_name": "NCC Báo Giá"},
		"PUR-SQTN-2026-00001", None, "NCC Báo Giá"),
	("POS Invoice", "ACC-PSINV-2026-00001", {"customer": "CUST-0003", "customer_name": "Khách POS"},
		"ACC-PSINV-2026-00001", "Khách POS", None),
	("Delivery Note", "MAT-DN-2026-00001", {"customer": "CUST-0003", "customer_name": "Khách Giao"},
		"MAT-DN-2026-00001", "Khách Giao", None),
	("Sales Order", "SAL-ORD-2026-00001", {"customer": "CUST-0003", "customer_name": "Khách Đơn"},
		"SAL-ORD-2026-00001", "Khách Đơn", None),
	("Journal Entry", "ACC-JV-2026-00001", {}, "ACC-JV-2026-00001", None, None),
	("Stock Entry", "MAT-STE-2026-00001", {}, "MAT-STE-2026-00001", None, None),                     # bảng chỉ có index modified
]
POLICY_T = {p[1]: at(7, i) for i, p in enumerate(POLICY)}
# Không được sinh sự kiện "tạo": không theo dõi / bảng con / single / ảo / module hệ thống / danh sách bỏ / không chỉ mục.
EXCLUDED = ("GL Entry", "Stock Ledger Entry", "Sales Invoice Item", "Serial No", "Batch", "Repost Item Valuation", "Note",
	"Event", "Lead", "Thu Bang Con", "Thu Ao", "Thu Don", "Thu He Thong", "Thu Khong Theo Doi", "Chuyen Xe", "ToDo")
ROUTES = [  # (phút sau 10:00, route, nhãn mong đợi, doctype mong đợi)
	(0, "List/Sales Invoice/List", "Danh sách Hoá đơn bán hàng", "Sales Invoice"),
	(1, "List/Customer/Report", "Báo cáo dạng bảng Khách hàng", "Customer"),
	(2, "List/Sales Order/Kanban/Bảng Một", "Kanban Đơn bán hàng", "Sales Order"),
	(3, "List/Event/Calendar/default", "Lịch Sự kiện", "Event"),
	(4, "Tree/Account", "Cây Tài khoản kế toán", "Account"),
	(5, "List/Account/Tree", "Cây Tài khoản kế toán", "Account"),
	(6, "query-report/General Ledger", "Báo cáo Sổ cái", None),                # tên Report chuẩn → nhãn tiếng Việt
	(7, "query-report/<script>alert(1)</script>", hd.OTHER_VIEW, None),
	(8, "Workspaces/Selling", "Trang Bán hàng", None),
	(9, "Workspaces/private/Riêng-nv1@example.com", hd.OTHER_VIEW, None),
	(10, "Workspaces/Riêng Tư", hd.OTHER_VIEW, None),                       # workspace có thật nhưng không công khai
	(11, "print/Sales Invoice/ACC-SINV-2026-00001", "In Hoá đơn bán hàng", "Sales Invoice"),
	(12, "dashboard-view/Bán Hàng", "Bảng điều khiển Bán Hàng", None),
	(13, "List/Không Có/List", hd.OTHER_VIEW, None),
	(14, "<img src=x onerror=alert(1)>/ROUTESECRET", hd.OTHER_VIEW, None),
	(15, "List/Sales Invoice/List?customer=ROUTESECRET", hd.OTHER_VIEW, None),
	(16, "Form/Sales Invoice/ACC-SINV-2026-00001", hd.OTHER_VIEW, None),
	(17, "List/Sales Invoice", hd.OTHER_VIEW, None),
	(18, "ROUTESECRET", hd.OTHER_VIEW, None),
	(19, "query-report/Báo cáo x@example.com", hd.OTHER_VIEW, None),          # report có thật nhưng tên có "@"
	(20, "Tree/<img src=x onerror=1>", hd.OTHER_VIEW, None),                  # Tree / print: tên DocType phải có thật
	(21, "Tree/Không Có", hd.OTHER_VIEW, None),
	(22, "print/Không Có/ROUTESECRET", hd.OTHER_VIEW, None),
	(23, "print/<script>/x", hd.OTHER_VIEW, None),
]


def seed_main():
	reset()
	bc_settings()
	frappe.db.sql(SESSIONS_DDL)
	frappe.db.sql(PS_DDL)
	frappe.db.sql(CF_DDL)
	if not frappe.db.sql("SELECT 1 FROM `tabDocType` WHERE `name` = 'Contact'"):
		synthetic_doctype("Contact", "Contacts", autoname="naming_series:")   # bộ JSON không có module Contacts
	synthetic_doctype("Thu Luong Thang", "Selling", autoname="naming_series:")
	synthetic_doctype("Thu Duyet", "Selling", track_changes=0, is_submittable=1)
	synthetic_doctype("Thu Bang Con", "Selling", istable=1)
	synthetic_doctype("Thu Ao", "Selling", is_virtual=1)
	synthetic_doctype("Thu Don", "Selling", issingle=1)
	synthetic_doctype("Thu He Thong", "Desk")
	synthetic_doctype("Thu Khong Theo Doi", "Selling", track_changes=0)
	set_index("Stock Entry", creation=False, modified=True)      # bảng tạo từ bản Frappe cũ: chỉ index modified
	set_index("Chuyen Xe", creation=False, modified=False)       # không chỉ mục nào → bỏ, không quét cả bảng
	series_field("Sales Invoice", "ACC-SINV-.YYYY.-\nACC-SINV-RET-.YYYY.-")   # mẫu dãy chuẩn của ERPNext → tên vẫn hiện

	# Người
	user(NV[1], "Tài khoản Một", last_login="2026-10-27 08:00:00.123456", last_active=at(10, 20))
	user(NV[2], "Nhân viên Hai", last_login="2026-10-27 06:59:00.000000")
	user(NV[3], "Nhân viên Ba", enabled=0)
	user(NV[4], "Nhân viên Bốn", enabled=0)
	user(NV[5], "Nhân viên Năm")
	user(NV[6], "nv6@example.com")
	user(NV[7], "Nhân viên Bảy", last_active=at(10, 25))
	user(NV[8], "Nhân viên Tám")
	user(WEB, "Khách Web", user_type="Website User")
	user("Guest", "Guest", user_type="System User")               # Guest không bao giờ được xét (kể cả khi gắn nhầm loại)
	user(ADMIN, "Administrator")
	insert("Employee", "HR-EMP-00001", user_id=NV[1], employee_name="Nhân viên Một", department="Kế toán - HGC",
		designation="Kế toán viên", status="Active", bank_ac_no="BANKSECRET-1111", cell_number="PHONESECRET-0900",
		personal_email="personal-secret@example.com", custom_cccd="CCCDSECRET-001", custom_zalo="ZALOSECRET",
		iban="IBANSECRET", passport_number="PASSPORTSECRET", ctc=9999999999, owner=ADMIN, creation=at(8, day=-400),
		modified=at(8, day=-400))
	insert("Employee", "HR-EMP-00002", user_id=NV[1], employee_name="Nhân viên Một (hồ sơ cũ)", department="Kho - HGC",
		status="Left", owner=ADMIN, creation=at(8, day=-10), modified=at(8, day=-10))    # mới hơn nhưng đã nghỉ
	insert("Employee", "HR-EMP-00005", user_id=NV[5], employee_name="Nhân viên Năm", status="Active", owner=ADMIN,
		creation=at(8, day=-100), modified=at(8, day=-100))
	insert("Employee", "HR-EMP-00007", user_id=NV[7], employee_name="Nhân viên Bảy", department="Kho - HGC",
		designation="Thủ kho", status="Active", owner=ADMIN, creation=at(8, day=-100), modified=at(8, day=-100))
	insert("Report", "General Ledger", report_name="General Ledger", ref_doctype="GL Entry", is_standard="Yes",
		module="Accounts", report_type="Script Report", owner=ADMIN, creation=at(1, day=-300), modified=at(1, day=-300))
	insert("Report", "Báo cáo x@example.com", report_name="Báo cáo x@example.com", ref_doctype="Sales Invoice",
		is_standard="No", report_type="Report Builder", owner=ADMIN, creation=at(1, day=-3), modified=at(1, day=-3))
	insert("Workspace", "Selling", label="Selling", title="Selling", public=1, owner=ADMIN, creation=at(1, day=-300),
		modified=at(1, day=-300))
	insert("Workspace", "Riêng Tư", label="Riêng Tư", title="Riêng Tư", public=0, for_user=NV[1], owner=NV[1],
		creation=at(1, day=-30), modified=at(1, day=-30))
	insert("Dashboard", "Bán Hàng", dashboard_name="Bán Hàng", owner=ADMIN, creation=at(1, day=-30), modified=at(1, day=-30))

	# nv1 — đủ mọi nguồn / loại
	alog(NV[1], at(7, 59), "Login", "Failed", owner="Guest")
	alog(NV[1], at(8, 0), "Login", "Success")
	alog(NV[1], at(8, 1), None, "Linked")                           # dòng Activity Log khác loại → bỏ
	alog(NV[1], at(8, 59), "Impersonate", "Success", owner=ADMIN)   # quản trị đăng nhập thay nv1 (user = nhân viên) …
	alog(NV[1], at(8, 59, 1), "Login", "Success")                   # … Frappe ghi ngay "Login" của nv1 → impersonated
	for typed in ("typedsecret@example.com", "Unknown User", "NV1@EXAMPLE.COM", WEB):
		alog(typed, at(7, 30), "Login", "Failed", owner="Guest")
	doc("Sales Invoice", "ACC-SINV-2026-00001", NV[1], at(8, 5), customer="CUST-0001", customer_name="Công ty Khách Một")
	doc("Sales Invoice", "ACC-SINV-2026-00002", NV[1], at(15, day=-1), docstatus=1, customer="CUST-0001",
		customer_name="Công ty Khách Một")
	secret_edit = diff([("remarks", "", "VERSIONSECRET-123"), ("bank_account", "BANKSECRET-1", "BANKSECRET-2")])
	for t in (at(8, 10), at(8, 15), at(8, 25), at(8, 35, 1)):        # 5 phút, đúng 10:00 → gộp; 10:01 → dòng mới
		ver("Sales Invoice", "ACC-SINV-2026-00001", NV[1], t, v16(secret_edit))
	ver("Sales Invoice", "ACC-SINV-2026-00001", NV[1], at(8, 40),
		v16(diff([("remarks", "VERSIONSECRET-123", "đã duyệt"), ("docstatus", 0, 1)])))
	ver("Sales Invoice", "ACC-SINV-2026-00001", NV[1], at(8, 41), v16(diff([("remarks", "a", "VERSIONSECRET-b")])))
	ver("Sales Invoice", "ACC-SINV-2026-00002", NV[1], at(8, 50), legacy(diff([("docstatus", 1, 2)])))   # JSON thụt dòng
	doc("Sales Invoice", "ACC-SINV-2026-00002-1", NV[1], at(8, 55), customer="CUST-0001", customer_name="Công ty Khách Một",
		amended_from="ACC-SINV-2026-00002")
	ver("Sales Invoice", "ACC-SINV-2026-00002-1", NV[1], at(8, 55), v16(diff([("amended_from", None,
		"ACC-SINV-2026-00002"), ("name", "ACC-SINV-2026-00002", "ACC-SINV-2026-00002-1"), ("docstatus", 2, 0)])))
	ver("Sales Order", "SAL-ORD-2026-00001", NV[1], at(9, 0), v16(diff([("delivery_date", "1", "2")],
		impersonated_by=ADMIN, audit_user=ADMIN)))
	doc("Sales Invoice", "ACC-SINV-2026-00004", NV[1], at(9, 1), customer="CUST-0001", customer_name="Công ty Khách Một")
	ver("Sales Invoice", "ACC-SINV-2026-00004", NV[1], at(9, 1), v16({"created_by": NV[1], "creation": "2026-10-27",
		"updater_reference": {"doctype": "Data Import", "docname": "IMP-1"}}))                     # dòng lúc nhập → bỏ
	ver("Serial No", "SN-0001", NV[1], at(9, 2), v16(diff([("status", "Active", "Delivered")])))   # danh sách bỏ
	ver("Delivery Note", "MAT-DN-2026-00001", NV[1], at(9, 3), v16(diff(added=[["items", {"docstatus": 0,
		"item_code": "ITEM-CODE-01", "name": "row1"}]])))                                         # khoá "docstatus": của dòng con
	ver("Purchase Order", "PUR-ORD-2026-00001", NV[1], at(9, 4), v16(diff([("remarks", "",
		'ghi chú "docstatus", 0, 1 VERSIONSECRET')])))                                             # chữ trong giá trị
	for i, ct in enumerate(("Comment", "Attachment", "Assigned", "Assignment Completed", "Workflow", "Shared", "Like",
			"Info", "Edit")):
		comment(NV[1], at(9, 20 + i), ct, "Sales Invoice", "ACC-SINV-2026-00001")
	doc("Customer", "CUST-0002", NV[1], at(10, 25), customer_name="Khách Hàng Hai")
	deleted(NV[1], at(10, 26), "Sales Invoice", "ACC-SINV-2026-00009")
	deleted(NV[1], at(10, 27), "Customer", "Khách Đã Xoá")
	deleted(NV[1], at(10, 28), "Employee", "HR-EMP-00077")
	for dt, dn in (("File", "FILEHASH01"), ("DocShare", "SHAREHASH01"), ("Serial and Batch Bundle", "SABB-00001"),
			("Repost Item Valuation", "RIVSECRET-2"), ("Version", "VERHASH01"), ("ToDo", "TDHASH01")):
		deleted(NV[1], at(10, 26), dt, dn)      # Frappe xoá kèm khi xoá hoá đơn (đính kèm, chia sẻ, lô…) → không phải thao tác
	comment(NV[1], at(9, 29), "Attachment", "User", NV[1])                 # ảnh đại diện: module hệ thống
	comment(NV[1], at(9, 29, 30), "Comment", "ToDo", "TDHASH01")
	comment(NV[1], at(9, 29, 40), "Attachment", "Serial No", "SN-0001")    # danh sách bỏ
	ver("ToDo", "TDHASH01", NV[1], at(9, 5), v16(diff([("status", "Open", "Closed")])))
	ver("File", "FILEHASH02", NV[1], at(9, 6), v16(diff([("is_private", 0, 1)])))
	ver("DocShare", "SHAREHASH02", NV[1], at(9, 7), v16(diff([("read", 0, 1)])))
	for m, r, _l, _d in ROUTES:
		route(NV[1], at(10, m), r)
	route(NV[1], at(10, 34, 59), "List/Item/List")                 # giờ trình duyệt ≤ giờ máy chủ + 5 phút → giữ
	route(NV[1], at(10, 35, 1), "List/Item/Report")                # > + 5 phút → bỏ
	route(NV[1], at(23, 59, 59, day=-1, us=999999), "List/Item/Report")   # ngoài ngày
	route(NV[1], at(0, 0, 0, day=1), "List/Item/Report")
	session(NV[1], at(10, 20))
	session(NV[3], at(10, 29), status="Inactive")                  # không phải phiên đang mở → không tính
	session(NV[2], at(18, 0, day=-1))                              # phiên còn từ hôm qua → không trực tuyến
	session(NV[7], at(10, 25))
	for i in range(6):                                             # 6 việc mở (danh sách tối đa 5)
		todo(NV[1], "Open", "Sales Invoice", "ACC-SINV-2026-00003", date=f"2026-10-{20 + i}", t=at(7, i, day=-2))
	todo(NV[1], "Open", "Employee", "HR-EMP-00001", date=None, t=at(7, 30, day=-2))
	todo(NV[1], "Closed", "Sales Invoice", "ACC-SINV-2026-00001")
	todo(NV[1], "Cancelled", "Sales Invoice", "ACC-SINV-2026-00001")

	# nv2 — bảng chính sách tên + DocType không phải ứng viên
	for dt, name, fields, _doc, _cu, _su in POLICY:
		doc(dt, name, NV[2], POLICY_T[name], **fields)
	doc("Stock Entry", "MAT-STE-2026-00000", NV[2], at(15, day=-1), modified=at(6, 31))   # tạo hôm qua, sửa hôm nay
	doc("Chuyen Xe", "CX-2026-00001", NV[2], at(7, 40))
	doc("GL Entry", "ACC-GLE-2026-00001", NV[2], at(7, 41))
	doc("Stock Ledger Entry", "MAT-SLE-2026-00001", NV[2], at(7, 41))
	insert("Sales Invoice Item", "SIITEM-0001", parent="ACC-SINV-2026-00003", parenttype="Sales Invoice",
		parentfield="items", owner=NV[2], creation=at(7, 41), modified=at(7, 41))
	for dt, name in (("Serial No", "SN-0001"), ("Batch", "BATCH-0001"), ("Repost Item Valuation", "RIVSECRET"),
			("Note", "NOTEHASH01"), ("Event", "EV00001"), ("Lead", "CRM-LEAD-2026-00001"), ("Thu Bang Con", "TBC-1"),
			("Thu Ao", "TAO-1"), ("Thu Don", "TDON-1"), ("Thu He Thong", "THT-1"), ("Thu Khong Theo Doi", "TKTD-1")):
		doc(dt, name, NV[2], at(7, 42))
	ver("Quotation", "SAL-QTN-2026-00002", NV[2], at(7, 50), v16(diff([("terms", "", "x")])))
	ver("Payment Entry", "ACC-PAY-2026-00001", NV[2], at(7, 51), v16(diff([("remarks", "", "EMPADVANCESECRET")])))
	ver("Customer", "CUST-0003", NV[2], at(7, 52), v16(diff([("customer_group", "A", "B")])))
	ver("Loai Da Xoa", "LDX-0001", NV[2], at(7, 53), v16(diff([("x", 1, 2)])))
	ver("Employee", "HR-EMP-00001", NV[2], at(7, 54), v16(diff([("ctc", 1, 9999999999), ("bank_ac_no", "BANKSECRET-1",
		"BANKSECRET-2"), ("cell_number", "PHONESECRET-1", "PHONESECRET-2")])))
	comment(NV[2], at(7, 54, 30), "Comment", "Sales Invoice", "ACC-SINV-2026-00003")
	alog(NV[2], at(7, 55), "Logout", "Success")

	# người khác
	doc("Journal Entry", "ACC-JV-2026-00002", NV[3], at(6, 0))                  # tài khoản đã tắt, có hoạt động
	route(NV[5], at(9, 50), "Workspaces/Selling")
	comment(NV[6], at(7, 0), "Comment", "Sales Invoice", "ACC-SINV-2026-00001")
	ver("Stock Entry", "MAT-STE-2026-00000", ADMIN, at(3, 0), v16(diff([("posting_time", "1", "2")])))
	ver("Stock Entry", "MAT-STE-2026-00000", ADMIN, at(3, 5), v16(diff([("posting_time", "2", "3")])))
	doc("Sales Invoice", "ACC-SINV-2026-00005", WEB, at(9, 30), customer="CUST-0009", customer_name="Khách Web")
	route(WEB, at(9, 31), "List/Sales Invoice/List")
	route("Guest", at(9, 32), "List/Sales Invoice/List")
	alog(WEB, at(9, 29), "Login", "Success")
	ver("Sales Invoice", "ACC-SINV-2026-00001", "Guest", at(9, 33), v16(diff([("remarks", "", "x")])))
	todo(NV[4], "Open", "Sales Invoice", "ACC-SINV-2026-00001")


def call(fn, user=ADMIN, **kw):
	frappe.session.user = user
	try:
		return fn(**kw)
	finally:
		frappe.session.user = ADMIN


def denied(fn, user, **kw):
	"""Lời báo PermissionError; None nếu không bị chặn — kể cả khi nổ lỗi khác (kiểm đỏ, bộ thử chạy tiếp)."""
	try:
		call(fn, user, **kw)
		return None
	except frappe.PermissionError as e:
		return str(e)
	except Exception:  # noqa: BLE001
		return None


def throws(fn, **kw):
	"""Lời báo ValidationError; None nếu không nổ — kể cả khi nổ lỗi khác (kiểm đỏ, bộ thử chạy tiếp)."""
	try:
		call(fn, **kw)
		return None
	except frappe.ValidationError as e:
		return str(e)
	except Exception:  # noqa: BLE001
		return None


def evs(p, **f):
	return [e for e in p["events"] if all(e.get(k) == v for k, v in f.items())]


def person(p, u):
	return next((x for x in p["people"] if x["uid"] == uid(u)), None)


def dumps(p):
	return json.dumps(p, ensure_ascii=False, default=str)


def queries_during(runner, **kw):
	q0 = len(frappe.db.queries)
	out = runner(**kw)
	return out, frappe.db.queries[q0:]


# ─── 1. Kiểm tĩnh ───────────────────────────────────────────────────────────
def static_checks():
	path = os.path.join(BC_ROOT, "bc", "api", "hoat_dong.py")
	src = open(path, encoding="utf-8").read()
	tree = ast.parse(src)
	doc_ids = set()
	for node in ast.walk(tree):
		if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
			first = node.body[0]
			if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
				doc_ids.add(id(first.value))
	consts = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
		and id(n) not in doc_ids]
	sqls = [s for s in consts if re.search(r"\bSELECT\b|\bFROM\b|\bWHERE\b", s)]
	c("tĩnh: tìm thấy các câu SQL của module", len(sqls) >= 10, len(sqls))
	cam = re.compile(r"\b(sessiondata|ipaddress|ip_address|last_ip|subject|content|description|sid|comment_email|"
		r"comment_by|assigned_by_full_name)\b", re.I)
	c("tĩnh: SQL không nhắc cột cấm (sessiondata, ipaddress, ip_address, last_ip, subject, content, description, sid…)"
		" — quét mọi chuỗi, kể cả mảnh điều kiện / phần f-string", not [s for s in consts if cam.search(s)],
		[s[:80] for s in consts if cam.search(s)])
	c("tĩnh: `data` chỉ đọc ở tabVersion (không đọc Deleted Document.data)",
		all("`tabVersion`" in s for s in sqls if re.search(r"`data`", s)) and any("`tabVersion`" in s for s in sqls))
	c("tĩnh: câu Activity Log không đọc full_name", all("full_name" not in s for s in sqls if "Activity Log" in s))
	c("tĩnh: chỉ SELECT — không INSERT / UPDATE / DELETE / DDL trong mọi chuỗi",
		not [s for s in consts if re.search(r"\b(INSERT|UPDATE|DELETE|REPLACE|DROP|ALTER|TRUNCATE|CREATE|GRANT|RENAME)\b", s)])
	c("tĩnh: không CURDATE / NOW() / SYSDATE trong mọi chuỗi (mốc giờ tính ở Python)",
		not [s for s in consts if re.search(r"CURDATE|NOW\s*\(|SYSDATE|CURRENT_(DATE|TIME)|UTC_", s, re.I)])
	alias = re.compile(r"\bAS\s+`?(items|keys|values|get|copy|pop|popitem|update|clear|setdefault|fromkeys)`?(?![\w(])", re.I)
	c("tĩnh: không alias SQL trùng tên method của dict", not [s for s in consts if alias.search(s)])
	mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
	mods |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
	c("tĩnh: không import thư viện mạng / tiến trình", not mods & {"requests", "urllib", "http", "socket", "subprocess",
		"httpx", "aiohttp", "urllib3"}, mods)
	c("tĩnh: không đọc frappe.conf, không ghi DB (commit / set_value / delete)",
		not re.search(r"frappe\.conf\b|db\.commit|db\.set_value|db\.delete|\.insert\(|\.save\(", src))
	c("tĩnh: không có chuỗi s-k-gạch (bộ quét khoá API)", "s" "k-" not in src)
	wl = {}
	for node in tree.body:
		if isinstance(node, ast.FunctionDef) and any("whitelist" in ast.unparse(d) for d in node.decorator_list):
			body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
			wl[node.name] = (ast.unparse(body[0]) if body else "", [a.arg for a in node.args.args],
				[ast.unparse(x) for x in node.args.defaults])
	c("tĩnh: đúng 2 method whitelist, câu đầu là _guard('hoat-dong')",
		wl == {"get_live": ("_guard('hoat-dong')", ["refresh"], ["0"]),
			"get_day": ("_guard('hoat-dong')", ["date", "refresh"], ["None", "0"])}, wl)
	hits = []
	for f in sorted(glob.glob(os.path.join(BC_ROOT, "bc", "ai", "**", "*"), recursive=True)):
		if os.path.isfile(f) and f.endswith((".py", ".js", ".json", ".md", ".txt", ".html", ".css")):
			for i, line in enumerate(open(f, encoding="utf-8", errors="ignore"), 1):
				if re.search(r"hoat[_-]dong", line):
					hits.append((os.path.relpath(f, BC_ROOT), line.strip()))
	c("tĩnh: dưới bc/ai chỉ registry.SECTION_LABELS nhắc 'hoat-dong'",
		len(hits) == 1 and hits[0][0] == os.path.join("bc", "ai", "registry.py")
		and '"hoat-dong": "Hoạt động nhân viên"' in hits[0][1], hits)
	from bc.ai import collect, registry
	c("tĩnh: không thuộc nhóm AI nào, không có trong collect.CALLS",
		all("hoat-dong" not in g["sections"] for g in registry.GROUPS.values())
		and not [x for x in collect.CALLS if "hoat" in x[0] or "hoat" in x[2]]
		and registry.SECTION_LABELS.get("hoat-dong") == "Hoạt động nhân viên")
	from bc.api import _common
	c("tĩnh: SECTIONS có 'hoat-dong' ngay sau 'thoi-gian-thuc'", _common.SECTIONS[:3] == ("thoi-gian-thuc", "hoat-dong", "tro-ly"))
	nav = open(os.path.join(BC_ROOT, "bc", "public", "bc", "lib", "nav.js"), encoding="utf-8").read()
	shell = open(os.path.join(BC_ROOT, "bc", "public", "bc", "shell.js"), encoding="utf-8").read()
	c("tĩnh: menu + route SPA có #/hoat-dong",
		"{ route: '/hoat-dong', label: 'Hoạt động nhân viên', icon: 'fa-user-clock' }" in nav
		and nav.index("'/thoi-gian-thuc'") < nav.index("'/hoat-dong'") < nav.index("'/tro-ly'")
		and "'/hoat-dong': () => import(withV('./views/hoat-dong.js'))," in shell)
	# Bảng chính sách tên — thuần
	c("tên: is_series", all(hd.is_series(a) for a in ("naming_series:", "autoincrement", "ACC-GLE-.YYYY.-.#####",
		"DP-.YYYY.-.#####", "format:ACC-ASM-{YYYY}-{#####}", "QA-MEET-.YY.-.MM.-.DD.-.###", "TDL.####", "EV.#####")))
	c("tên: không phải dãy số → ẩn", not any(hd.is_series(a) for a in ("field:item_code", "prompt", "Prompt", "hash",
		"UUID", "", None, "format:APMT-{customer_name}-{####}", "format:{accounting_dimension}-{#####}",
		"format:DG-{hieu_luc_tu}", "PRE-.customer.-.#####", "format:PL-{nam}-{thang}-{employee}", "Batch")))
	c("tên: DocType nhạy cảm", all(hd.is_sensitive(d, m) for d, m in (("Employee", "Setup"), ("User", "Core"),
		("Bank Account", "Accounts"), ("Sales Staff Profile", "Display Point"), ("SalaryDay", "Projects"),
		("Salary Slip", "Payroll"), ("Payroll Entry", "Payroll"), ("SX Phieu Luong", "SX"), ("NS Su Kien", "NS"),
		("Contact", "Contacts"), ("Bảng Chấm Công", "Selling"), ("Thu Cham Cong", "Selling"), ("ChamCong Ngay", "Selling"),
		("Employee Advance", "Accounts"), ("Phieu Luong Thang", "Selling"), ("X", "HR"))))
	c("tên: DocType thường không nhạy cảm", not any(hd.is_sensitive(d, m) for d, m in (("Sales Invoice", "Accounts"),
		("Customer", "Selling"), ("Item", "Stock"), ("Chuyen Xe", "Van Chuyen"), ("SX Bang Vao Hop", "SX"))))


# ─── 2. Dữ liệu chính, hôm nay ───────────────────────────────────────────────
def main_checks():
	seed_main()
	set_now(10, 30, 0)
	p, qs = queries_during(call, fn=hd.get_day, refresh=1)
	P = p
	s = json.dumps(P, ensure_ascii=False, default=str)
	m = P["meta"]
	c("meta: ngày / giờ / ttl / mốc", (m["date"], m["is_today"], m["time"], m["server_now"], m["ttl"], m["online_minutes"],
		m["recent_minutes"], m["min_date"]) == ("2026-10-27", True, "10:30", "2026-10-27T10:30:00", 30, 15, 60,
		"2026-07-30"), m)
	c("meta: mọi nguồn bật", m["sources"] == {k: True for k in ("sessions", "versions", "creations", "deleted", "comments",
		"auth", "routes", "todo", "employees")}, m["sources"])
	c("meta: ghi chú độ trễ + nhãn loại", m["delay_minutes"] == {"online": 10, "views": 15} and len(m["notes"]) >= 3
		and m["kinds"]["submit"] == "Duyệt" and m["truncated"] is False and m["cached"] is False, m.get("truncated_parts"))
	c("khoá payload", set(P) == {"meta", "summary", "people", "events", "views", "hourly", "hourly_people", "by_department",
		"by_doctype"}, sorted(P))
	c("không lỗi nào bị ghi", frappe.LOGGED == [], frappe.LOGGED)

	# ── Chỉ SELECT khi chạy thật ──
	bad = [q for q in qs if not re.match(r"\s*\(?\s*SELECT\b", q, re.I)]
	c("chạy thật: mọi câu SQL là SELECT", not bad, bad[:2])
	c("chạy thật: không câu nào đụng bảng không chỉ mục (tabChuyen Xe)", not [q for q in qs if "tabChuyen Xe" in q])
	se_q = [q for q in qs if "FROM `tabStock Entry` WHERE" in q]
	c("chạy thật: bảng chỉ có index modified dùng điều kiện modified ≥ đầu ngày",
		len(se_q) == 1 and "`modified` >= %(s)s AND `creation` >= %(s)s AND `creation` < %(e)s" in se_q[0], se_q)
	c("chạy thật: không đọc sessiondata / ipaddress / data của Deleted Document",
		not [q for q in qs if re.search(r"sessiondata|ipaddress|ip_address|last_ip|`subject`|`content`|`description`", q)]
		and not [q for q in qs if "Deleted Document" in q and "`data`" in q])
	cat_q = [q for q in qs if "information_schema.STATISTICS" in q]
	c("danh mục: MỘT truy vấn information_schema.STATISTICS", len(cat_q) == 1, len(cat_q))
	c("meta: bảng không chỉ mục bị bỏ + đếm", "Chuyen Xe" in m["skipped_names"] and m["skipped_doctypes"] >= 1
		and m["scanned_doctypes"] >= 150, (m["skipped_doctypes"], m["scanned_doctypes"]))

	# ── Người ──
	order = [x["uid"] for x in P["people"]]
	c("người: đúng tập (System User + Administrator; tắt mà có hoạt động; không Guest / Website / tắt không hoạt động)",
		set(order) == {uid(u) for u in (NV[1], NV[2], NV[3], NV[5], NV[6], NV[7], NV[8], ADMIN)}, order)
	c("người: thứ tự trực tuyến → vừa rời → ngoại tuyến, rồi lần cuối giảm dần",
		order == [uid(u) for u in (NV[1], NV[7], NV[5], NV[2], NV[6], NV[3], ADMIN, NV[8])],
		[(x["employee_name"], x["status"], x["last_seen"]) for x in P["people"]])
	p1, p2, p3, p5, p6, p7, p8, pa = (person(P, u) for u in (NV[1], NV[2], NV[3], NV[5], NV[6], NV[7], NV[8], ADMIN))
	c("người: uid = sha1('bc-hd:' + user)[:12]", p1["uid"] == hashlib.sha1(b"bc-hd:nv1@example.com").hexdigest()[:12])
	c("người: gắn Employee qua user_id (ưu tiên hồ sơ đang làm), bỏ đuôi công ty",
		(p1["employee_name"], p1["department"], p1["designation"]) == ("Nhân viên Một", "Kế toán", "Kế toán viên"), p1)
	c("người: không hồ sơ → User.full_name, bộ phận None",
		(p2["employee_name"], p2["department"], p2["designation"]) == ("Nhân viên Hai", None, None), p2)
	c("người: hồ sơ không bộ phận → 'Chưa có bộ phận'", p5["department"] == "Chưa có bộ phận")
	c("người: Administrator → 'Quản trị hệ thống'", pa["employee_name"] == "Quản trị hệ thống")
	c("người: tên có '@' → không hiện", p6["employee_name"] == "Tài khoản chưa đặt tên")
	c("người: tài khoản tắt có hoạt động vẫn hiện, enabled False", p3["enabled"] is False and p3["actions"] == 1
		and p1["enabled"] is True)
	c("người: last_login iso", p1["last_login"] == "2026-10-27T08:00:00" and p8["last_login"] is None, p1["last_login"])

	# ── Trạng thái (10:30) ──
	c("trạng thái: nv1 trực tuyến (phiên 10:20 + trang xem), nv7 trực tuyến chỉ nhờ phiên, nv5 vừa rời (09:50)",
		(p1["status"], p7["status"], p5["status"]) == ("online", "online", "recent"))
	c("trạng thái: còn lại ngoại tuyến (phiên 'Inactive' / phiên hôm qua không tính)",
		all(x["status"] == "offline" for x in (p2, p3, p6, pa, p8)))
	c("thời điểm nv1: đầu / cuối / lần cuối thấy", (p1["first"], p1["last"], p1["last_seen"]) == ("08:00", "10:34", "10:34"),
		(p1["first"], p1["last"], p1["last_seen"]))
	c("thời điểm nv7: chỉ phiên → last_seen 10:25, không đầu/cuối", (p7["first"], p7["last"], p7["last_seen"],
		p7["current"], p7["actions"]) == (None, None, "10:25", None, 0))

	# ── Đếm theo loại ──
	want1 = {"create": 3, "edit": 8, "submit": 1, "cancel": 1, "amend": 1, "delete": 3, "comment": 1, "attach": 1,
		"assign": 1, "assign_done": 1, "workflow": 1, "share": 1, "view": 25, "login": 1, "logout": 0, "login_failed": 1}
	c("đếm nv1 đủ mọi loại (sửa tính repeat; amend bỏ 'tạo' trùng; Version lúc nhập / danh sách bỏ / bản ghi hệ thống "
		"(tệp, chia sẻ, ToDo, lô xoá kèm) không tính; lượt quản trị đăng nhập thay không là đăng nhập)",
		p1["counts"] == want1, {k: (p1["counts"].get(k), v) for k, v in want1.items() if p1["counts"].get(k) != v})
	c("đếm nv1: actions = 23", p1["actions"] == 23, p1["actions"])
	c("top nv1 ≤ 3, giảm dần", p1["top"] == [{"doctype": "Sales Invoice", "label": "Hoá đơn bán hàng", "n": 17},
		{"doctype": "Customer", "label": "Khách hàng", "n": 2}, {"doctype": "Sales Order", "label": "Đơn bán hàng", "n": 1}],
		p1["top"])
	c("đang làm nv1 = trang xem mới nhất", p1["current"] == {"kind": "view", "label": "Danh sách Mặt hàng", "doctype": "Item",
		"doc": None, "customer": None, "supplier": None, "time": "10:34"}, p1["current"])
	c("việc đang giao nv1: 7 mở, liệt kê 5 (hạn sớm trước), nhạy cảm không tên",
		p1["open_todos"] == 7 and len(p1["todos"]) == 5 and [t["date"] for t in p1["todos"]] ==
		["2026-10-20", "2026-10-21", "2026-10-22", "2026-10-23", "2026-10-24"]
		and p1["todos"][0] == {"label": "Hoá đơn bán hàng", "doctype": "Sales Invoice", "doc": "ACC-SINV-2026-00003",
			"customer": LONG_CUST[:79] + "…", "supplier": None, "date": "2026-10-20"}, p1["todos"][:1])
	c("việc đang giao: tài khoản tắt không hoạt động không hiện, đóng / huỷ không đếm",
		person(P, NV[4]) is None and p2["open_todos"] == 0)

	# ── Sự kiện nv1 ──
	e1 = evs(P, uid=uid(NV[1]))
	edits = [(e["time"], e["repeat"], e["impersonated"]) for e in e1 if e["kind"] == "edit"]
	c("gộp sửa: 3 lần ≤ 10 phút (5′, đúng 10′) → 1 dòng repeat 3 giờ lần cuối; 10′01″ → dòng mới; sau duyệt → dòng mới",
		sorted(edits) == [("08:25:00", 3, False), ("08:35:01", 1, False), ("08:41:00", 1, False), ("09:00:00", 1, True),
		("09:03:00", 1, False), ("09:04:00", 1, False)], sorted(edits))
	sub = evs(P, uid=uid(NV[1]), kind="submit")
	can = evs(P, uid=uid(NV[1]), kind="cancel")
	ame = evs(P, uid=uid(NV[1]), kind="amend")
	c("Version JSON gọn v16: docstatus 0→1 = duyệt", [(e["time"], e["doc"], e["customer"]) for e in sub] ==
		[("08:40:00", "ACC-SINV-2026-00001", "Công ty Khách Một")], sub)
	c("Version JSON thụt dòng (bản cũ): 1→2 = huỷ", [(e["time"], e["doc"]) for e in can] == [("08:50:00",
		"ACC-SINV-2026-00002")], can)
	c("amend: 2→0 trên chứng từ mới = sửa đổi, không kèm 'tạo' trùng", [(e["time"], e["doc"]) for e in ame] ==
		[("08:55:00", "ACC-SINV-2026-00002-1")] and not evs(P, kind="create", doc="ACC-SINV-2026-00002-1"), ame)
	c("đăng nhập thay: impersonated True chỉ trên đúng dòng (sửa trong Version + lượt Login ngay sau dòng Impersonate)",
		[(e["time"], e["kind"]) for e in P["events"] if e["impersonated"]] == [("09:00:00", "edit"), ("08:59:01", "login")],
		[(e["time"], e["kind"]) for e in P["events"] if e["impersonated"]])
	c("Version lúc nhập dữ liệu (không 'changed') bỏ; chứng từ vẫn có 1 sự kiện tạo",
		[e["kind"] for e in evs(P, doc="ACC-SINV-2026-00004")] == ["create"])
	c("Version của DocType danh sách bỏ (Serial No) không tính", not evs(P, doctype="Serial No"))
	c("khoá 'docstatus': của dòng bảng con / chữ trong giá trị không thành duyệt",
		[e["kind"] for e in evs(P, doctype="Delivery Note", uid=uid(NV[1]))] == ["edit"]
		and [e["kind"] for e in evs(P, doctype="Purchase Order", uid=uid(NV[1]))] == ["edit"])
	kinds_cm = [(e["kind"], e["time"]) for e in e1 if e["kind"] in ("comment", "attach", "assign", "assign_done",
		"workflow", "share")]
	c("tabComment: 6 loại đúng, Like / Info / Edit bỏ", sorted(kinds_cm) == sorted([("comment", "09:20:00"),
		("attach", "09:21:00"), ("assign", "09:22:00"), ("assign_done", "09:23:00"), ("workflow", "09:24:00"),
		("share", "09:25:00")]), kinds_cm)
	dels = [(e["doctype"], e["doc"], e["customer"]) for e in e1 if e["kind"] == "delete"]
	c("xoá: tên theo chính sách (dãy số hiện, Customer → customer, Employee ẩn)", sorted(dels, key=str) == sorted([
		("Sales Invoice", "ACC-SINV-2026-00009", None), ("Customer", None, "Khách Đã Xoá"), ("Employee", None, None)],
		key=str), dels)
	auth = [(e["kind"], e["time"], e["doctype"], e["label"]) for e in e1 if e["kind"] in ("login", "logout", "login_failed")]
	c("đăng nhập / sai của tài khoản có thật", sorted(auth) == [("login", "08:00:00", None, "Đăng nhập"),
		("login", "08:59:01", None, "Đăng nhập"), ("login_failed", "07:59:00", None, "Đăng nhập sai")], auth)
	c("đăng xuất nv2", [e["time"] for e in evs(P, uid=uid(NV[2]), kind="logout")] == ["07:55:00"])
	c("sai mật khẩu id lạ / 'Unknown User' / khác hoa thường / Website User: chỉ đếm",
		P["summary"]["failed_unknown"] == 4 and P["summary"]["failed_logins"] == 1, P["summary"])
	c("Impersonate / dòng Activity Log khác loại không thành sự kiện; lượt đăng nhập thay không tính đăng nhập / có mặt",
		[(e["time"], e["impersonated"]) for e in P["events"] if e["kind"] == "login"] == [("08:59:01", True),
		("08:00:00", False)] and not [e for e in P["events"] if e["time"] in ("08:59:00", "08:01:00")]
		and P["summary"]["logins"] == 1 and p1["counts"]["login"] == 1,
		[(e["time"], e["kind"], e["impersonated"]) for e in P["events"] if e["kind"] in ("login", "logout")])
	c("xoá / bình luận / sửa trên bản ghi hệ thống (tệp, chia sẻ, ToDo, Version, Người dùng) hoặc danh sách bỏ: không sự kiện",
		not [e for e in P["events"] if e["doctype"] in ("File", "DocShare", "ToDo", "Version", "User", "Serial and Batch Bundle",
		"Repost Item Valuation", "Serial No")] and [e["doc"] for e in P["events"] if e["kind"] == "delete"
		and e["time"] == "10:26:00"] == ["ACC-SINV-2026-00009"],
		[(e["kind"], e["doctype"], e["time"]) for e in P["events"] if e["doctype"] in ("File", "DocShare", "ToDo", "Version",
		"User", "Serial and Batch Bundle", "Repost Item Valuation", "Serial No")])

	# ── Chính sách tên ──
	got = {}
	for e in evs(P, uid=uid(NV[2]), kind="create"):
		got.setdefault(e["doctype"], []).append((e["time"], e["doc"], e["customer"], e["supplier"]))
	bad = []
	for dt, name, _f, want_doc, want_cu, want_su in POLICY:
		t = POLICY_T[name].strftime("%H:%M:%S")
		row = [x for x in got.get(dt, []) if x[0] == t]
		if row != [(t, want_doc, want_cu, want_su)]:
			bad.append((dt, name[:30], row, (want_doc, want_cu, want_su)))
	c(f"tên: bảng {len(POLICY)} trường hợp (dãy số hiện; field:/prompt/hash/trống ẩn; nhạy cảm ẩn; '@' / > 80 ký tự ẩn; "
		"Customer/Supplier → khoá riêng; tiêu đề đối tác đúng loại; cắt 80 ký tự)", not bad, bad)
	c("tên: nhãn DocType nhạy cảm vẫn hiện", {e["label"] for e in evs(P, doctype="Employee")} == {"Hồ sơ nhân viên"}
		and {e["label"] for e in evs(P, doctype="SalaryDay")} == {"Phiếu lương công nhật"})
	ed2 = {e["time"]: e for e in evs(P, uid=uid(NV[2]), kind="edit")}
	c("tiêu đề đối tác cho sự kiện sửa (tra theo tên chứng từ)", (ed2["07:50:00"]["customer"], ed2["07:51:00"]["customer"],
		ed2["07:51:00"]["supplier"], ed2["07:52:00"]["customer"]) == ("Khách Báo Giá", None, None, "Khách Ba"),
		{k: (v["customer"], v["supplier"]) for k, v in ed2.items()})
	c("DocType không còn trong danh mục → nhãn chung, không trả chuỗi gốc", (ed2["07:53:00"]["doctype"],
		ed2["07:53:00"]["label"], ed2["07:53:00"]["doc"]) == (None, "Chứng từ khác", None))
	c("sửa hồ sơ nhân viên: chỉ nhãn", (ed2["07:54:00"]["doctype"], ed2["07:54:00"]["label"], ed2["07:54:00"]["doc"]) ==
		("Employee", "Hồ sơ nhân viên", None))
	cm2 = evs(P, uid=uid(NV[2]), kind="comment")
	c("bình luận chứng từ có đối tác → tiêu đề (cắt 80)", [e["customer"] for e in cm2] == [LONG_CUST[:79] + "…"]
		and len(LONG_CUST[:79] + "…") == 80)

	# ── Ứng viên ──
	c("ứng viên: GL Entry / SLE / bảng con / single / ảo / module hệ thống / không theo dõi / danh sách bỏ / không chỉ mục "
		"→ không sự kiện tạo", not [e for e in P["events"] if e["kind"] == "create" and (e["doctype"] in EXCLUDED)],
		[e["doctype"] for e in P["events"] if e["kind"] == "create" and e["doctype"] in EXCLUDED])
	c("ứng viên: chỉ is_submittable (track_changes 0) vẫn là ứng viên", len(evs(P, doctype="Thu Duyet", kind="create")) == 1)
	c("ứng viên: bảng chỉ index modified vẫn quét; tạo hôm qua sửa hôm nay → không phải tạo hôm nay",
		[e["doc"] for e in evs(P, doctype="Stock Entry", kind="create")] == ["MAT-STE-2026-00001"])
	c("Website User / Guest: không sự kiện, không trang xem", not evs(P, doc="ACC-SINV-2026-00005")
		and all(v["uid"] in {uid(NV[1]), uid(NV[5])} for v in P["views"]))

	# ── Route ──
	vw = {v["time"]: v for v in P["views"] if v["uid"] == uid(NV[1])}
	want_v = {at(10, mm).strftime("%H:%M:%S"): (lb, dt) for mm, _r, lb, dt in ROUTES}
	want_v["10:34:59"] = ("Danh sách Mặt hàng", "Item")
	c("route: mỗi dạng đúng nhãn; DocType / report / workspace lạ, HTML, chữ tự do → nhãn chung",
		{k: (v["label"], v["doctype"]) for k, v in vw.items()} == want_v,
		{k: ((v["label"], v["doctype"]), want_v.get(k)) for k, v in vw.items() if (v["label"], v["doctype"]) != want_v.get(k)})
	c("route: giờ trình duyệt > máy chủ + 5′ hoặc ngoài ngày → bỏ", "10:35:01" not in vw and len(vw) == 25
		and P["summary"]["views"] == 26, (len(vw), P["summary"]["views"]))
	c("route: views mới nhất trước, khoá {time, uid, label, doctype}",
		[v["time"] for v in P["views"]] == sorted((v["time"] for v in P["views"]), reverse=True)
		and all(set(v) == {"time", "uid", "label", "doctype"} for v in P["views"]))

	# ── Tổng & bất biến ──
	S = P["summary"]
	act_ev = [e for e in P["events"] if e["kind"] in hd.ACTION_KINDS]
	c("bất biến: summary.actions = Σ people.actions = Σ hourly = Σ repeat sự kiện thao tác",
		S["actions"] == sum(x["actions"] for x in P["people"]) == sum(P["hourly"]) == sum(e["repeat"] or 1 for e in act_ev),
		(S["actions"], sum(x["actions"] for x in P["people"]), sum(P["hourly"]), sum(e["repeat"] for e in act_ev)))
	c("bất biến: views / logins theo người khớp tổng", S["views"] == sum(x["counts"]["view"] for x in P["people"])
		and S["logins"] == sum(x["counts"]["login"] for x in P["people"]))
	n2 = len(POLICY)
	c("tổng: số người / trực tuyến / vừa rời / có thao tác", (S["people_total"], S["online"], S["recent"], S["active"]) ==
		(7, 2, 1, 5), S)
	c("tổng theo loại", (S["creates"], S["edits"], S["submits"], S["cancels"], S["amends"], S["deletes"], S["comments"]) ==
		(3 + n2 + 1, 8 + 5 + 2, 1, 1, 1, 3, 6 + 1 + 1), S)
	c("hourly: thao tác thô theo giờ (trước khi gộp)", P["hourly"][3] == 2 and P["hourly"][6] == 1 and P["hourly"][8] == 9
		and P["hourly"][9] == 10 and P["hourly"][10] == 4 and P["hourly"][7] == n2 + 5 + 1 + 1, P["hourly"])
	c("hourly_people: số người khác nhau theo giờ", P["hourly_people"][7] == 2 and P["hourly_people"][8] == 1
		and P["hourly_people"][3] == 1 and sum(P["hourly_people"]) == 7, P["hourly_people"])
	bd = {d["department"]: d for d in P["by_department"]}
	c("by_department: bộ phận / chưa có bộ phận / chưa gắn hồ sơ", bd.get("Kế toán") == {"department": "Kế toán",
		"people": 1, "online": 1, "active": 1, "actions": 23} and bd.get("Kho") == {"department": "Kho", "people": 1,
		"online": 1, "active": 0, "actions": 0} and bd.get("Chưa có bộ phận", {}).get("people") == 1
		and bd.get("Chưa gắn hồ sơ nhân viên", {}).get("people") == 5, P["by_department"])
	c("by_department: thao tác giảm dần", [d["actions"] for d in P["by_department"]] ==
		sorted((d["actions"] for d in P["by_department"]), reverse=True))
	bdt = P["by_doctype"]
	c("by_doctype: n giảm dần, Σ n = actions, người khác nhau", [d["n"] for d in bdt] == sorted((d["n"] for d in bdt),
		reverse=True) and sum(d["n"] for d in bdt) == S["actions"] and bdt[0] == {"doctype": "Sales Invoice",
		"label": "Hoá đơn bán hàng", "n": 22, "people": 3}, bdt[:2])
	c("events: mới nhất trước", [e["time"] for e in P["events"]] == sorted((e["time"] for e in P["events"]), reverse=True))
	c("events: khoá hợp đồng", all(set(e) == {"time", "uid", "kind", "doctype", "label", "doc", "customer", "supplier",
		"repeat", "impersonated"} for e in P["events"]))
	c("people: khoá hợp đồng", all({"uid", "employee_name", "department", "designation", "status", "last_seen", "first",
		"last", "last_login", "actions", "counts", "top", "current", "open_todos", "todos"} <= set(x) for x in P["people"]))

	# ── Riêng tư ──
	leak = [x for x in SECRETS if x in s]
	c("riêng tư get_day: không bí mật nào lọt (phiên, IP, Activity Log, id gõ sai, Version, Comment, ToDo, Deleted, "
		"route, Employee, tên chứng từ ẩn)", not leak, leak)
	c("riêng tư get_day: không ký tự '@' nào", "@" not in s, s[max(0, s.find("@") - 60):s.find("@") + 20])
	L = call(hd.get_live, refresh=1)
	sl = json.dumps(L, ensure_ascii=False, default=str)
	c("riêng tư get_live: không bí mật, không '@'", not [x for x in SECRETS if x in sl] and "@" not in sl,
		[x for x in SECRETS if x in sl])

	# ── get_live ──
	c("get_live: không có views / todos", "views" not in L and all("todos" not in x for x in L["people"]))
	c("get_live: người trực tuyến / vừa rời / có hoạt động hôm nay (nv8 không hoạt động → không)",
		[x["uid"] for x in L["people"]] == [u for u in order if u != uid(NV[8])], [x["employee_name"] for x in L["people"]])
	c("get_live: 20 sự kiện mới nhất = đầu luồng get_day", L["events"] == P["events"][:20] and len(L["events"]) == 20)
	c("get_live: top 8 loại chứng từ", L["by_doctype"] == P["by_doctype"][:8] and len(L["by_doctype"]) == 8)
	c("get_live: meta cap người", (L["meta"]["people_cap"], L["meta"]["people_more"], L["meta"]["ttl"]) == (40, 0, 30)
		and L["summary"] == P["summary"])
	c("get_live: con người giống get_day (trừ todos)", all({k: v for k, v in x.items() if k != "todos"} == x2
		for x in P["people"] for x2 in L["people"] if x2["uid"] == x["uid"]))
	return P


# ─── 3. Trạng thái ở biên ────────────────────────────────────────────────────
def status_checks():
	user("b1@example.com", "Biên Thao Tác")
	user("b2@example.com", "Biên Phiên")
	user("b3@example.com", "Biên Trang Xem")
	user("b4@example.com", "Biên Đăng Xuất")
	user("b5@example.com", "Biên Hoạt Động", last_active=at(10, 0))
	doc("Sales Order", "SAL-ORD-2026-00777", "b1@example.com", at(10, 0))
	session("b2@example.com", at(10, 0))
	route("b3@example.com", at(10, 0), "List/Item/List")
	alog("b4@example.com", at(9, 50), "Login", "Success")
	alog("b4@example.com", at(10, 0), "Logout", "Success")
	frappe.cache().delete_value(hd._CATALOG_KEY)
	want = [((10, 14, 59), "online"), ((10, 15, 0), "online"), ((10, 15, 1), "recent"), ((11, 0, 0), "recent"),
		((11, 0, 1), "offline")]
	for who in ("b1", "b2", "b3", "b5"):
		got = []
		for hms, _w in want:
			set_now(*hms)
			got.append(person(call(hd.get_day, refresh=1), f"{who}@example.com")["status"])
		c(f"biên trạng thái ({who}: {'thao tác' if who == 'b1' else 'phiên' if who == 'b2' else 'trang xem' if who == 'b3' else 'User.last_active'}"
			" 10:00): 14′59″ / 15′00″ trực tuyến, 15′01″ / 60′00″ vừa rời, 60′01″ ngoại tuyến", got == [w for _h, w in want], got)
	got = []
	for hms in ((10, 5, 0), (10, 59, 59), (11, 0, 1)):
		set_now(*hms)
		got.append(person(call(hd.get_day, refresh=1), "b4@example.com")["status"])
	c("đăng xuất 10:00 sau thao tác cuối → không còn trực tuyến (vừa rời ≤ 60′)", got == ["recent", "recent", "offline"], got)
	user("b7@example.com", "Biên Hai Máy")
	session("b7@example.com", at(10, 0))                          # máy thứ hai vẫn mở, ghi phiên lúc 10:00
	alog("b7@example.com", at(10, 0), "Logout", "Success")          # máy thứ nhất đăng xuất cùng lúc
	got = []
	for hms in ((10, 15, 0), (10, 15, 1)):
		set_now(*hms)
		got.append(person(call(hd.get_day, refresh=1), "b7@example.com")["status"])
	c("phiên còn ghi (máy khác) dù đăng xuất cùng giờ 10:00: 15′00″ trực tuyến, 15′01″ vừa rời", got == ["online", "recent"],
		got)
	user("b8@example.com", "Biên Phiên Hôm Qua")
	session("b8@example.com", at(18, 0, day=-1))                  # phiên Active còn từ hôm qua, hôm nay chưa làm gì
	user("b6@example.com", "Biên Sai Mật Khẩu")
	alog("b6@example.com", at(10, 20), "Login", "Failed", owner="Guest")
	set_now(10, 30, 0)
	P = call(hd.get_day, refresh=1)
	b8 = person(P, "b8@example.com")
	c("phiên từ hôm qua: không thành 'lần cuối thấy' / đầu / cuối của hôm nay, ngoại tuyến",
		(b8["status"], b8["last_seen"], b8["first"], b8["last"], b8["current"]) == ("offline", None, None, None, None), b8)
	b6 = person(P, "b6@example.com")
	c("chỉ đăng nhập sai (10:20, 10′ trước): ngoại tuyến, không 'đang làm', không mốc giờ — sai mật khẩu không phải có mặt",
		(b6["status"], b6["current"], b6["actions"], b6["counts"]["login_failed"], b6["first"], b6["last"], b6["last_seen"])
		== ("offline", None, 0, 1, None, None, None), b6)
	L = call(hd.get_live, refresh=1)
	c("get_live: người ngoại tuyến không hoạt động hôm nay không hiện; có hoạt động thì hiện; chỉ đăng nhập sai → không hiện",
		person(L, NV[8]) is None and person(L, "b4@example.com") is not None and person(L, "b6@example.com") is None)


# ─── 3b. Sửa sau rà soát (HD-RV-01 … 11) ─────────────────────────────────────
R = {i: f"r{i}@example.com" for i in range(1, 17)}


def review_checks():
	set_now(10, 30, 0)
	frappe.LOGGED.clear()
	# HD-RV-01 — đăng xuất do Frappe tự ghi (dọn phiên hết hạn, đóng phiên cũ, buộc đăng xuất) không phải của nhân viên
	user(R[1], "Nhân viên Phiên Hết Hạn")
	alog(R[1], at(0, 20), "Logout", "Success")                      # job nền dọn phiên hết hạn lúc 00:20
	user(R[2], "Nhân viên Phiên Bị Đóng")
	alog(R[2], at(10, 5), "Logout", "Success")                      # phiên bị đóng 25′ trước, hôm nay chưa làm gì
	user(R[3], "Nhân viên Đăng Xuất Thật")
	session(R[3], at(8, 0))                                         # phiên ghi 08:00 → đăng xuất 08:05 là của nhân viên
	alog(R[3], at(8, 5), "Logout", "Success")
	route(R[3], at(9, 0), "List/Item/List")
	user(R[4], "Nhân viên Mở Lại Phiên")
	alog(R[4], at(8, 0), "Logout", "Success")                       # mở lại cookie hết hạn: Logout (phiên cũ) rồi Login
	alog(R[4], at(8, 0, 30), "Login", "Success")
	user(R[15], "Nhân viên Đóng Phiên Cũ", last_active=at(9, 0))   # Session.start ghi last_active trước khi đóng phiên cũ
	route(R[15], at(7, 0), "List/Item/List")                        # đã làm việc từ 07:00 trên máy A
	alog(R[15], at(9, 0, us=200000), "Logout", "Success")           # đăng nhập máy B: Frappe đóng phiên máy A (deny_multiple_sessions)
	alog(R[15], at(9, 0, us=400000), "Login", "Success")            # … rồi ghi Login, cùng một request
	user(R[16], "Nhân viên Đăng Xuất Rồi Vào Lại")
	route(R[16], at(7, 0), "List/Item/List")
	alog(R[16], at(9, 0), "Logout", "Success")                      # tự bấm đăng xuất, 11″ sau đăng nhập lại → vẫn tính
	alog(R[16], at(9, 0, 11), "Login", "Success")
	# HD-RV-05 — quản trị đăng nhập thay: dòng Login ≤ 10″ sau dòng Impersonate của cùng người
	user(R[5], "Nhân viên Được Đăng Nhập Thay")
	alog(R[5], at(10, 25), "Impersonate", "Success", owner=ADMIN)
	alog(R[5], at(10, 25, 10), "Login", "Success")                  # đúng 10″ → của quản trị
	user(R[6], "Nhân viên Tự Đăng Nhập")
	alog(R[6], at(9, 20), "Impersonate", "Success", owner=ADMIN)
	alog(R[6], at(9, 19, 59), "Login", "Success")                   # trước dòng Impersonate → của nhân viên
	alog(R[6], at(9, 20, 11), "Login", "Success")                   # 11″ sau → của nhân viên
	# HD-RV-04 — giờ trang xem: trình duyệt gửi `creation`, máy chủ ghi `modified`
	user(R[7], "Nhân viên Giờ Lùi")
	route_at(R[7], at(7, 0), at(10, 16), "List/Item/List")          # gửi giờ 07:00 cho dòng ghi lúc 10:16 → 10:16
	user(R[8], "Nhân viên Đồng Hồ Nhanh")
	route_at(R[8], at(10, 40), at(10, 20), "List/Item/List")        # giờ trình duyệt sau giờ ghi → 10:20 (không bỏ)
	user(R[9], "Nhân viên Giữ Trực Tuyến")
	route_at(R[9], at(10, 34), at(9, 0), "List/Item/List")          # ghi lúc 09:00 mà gửi 10:34 → 09:00
	user(R[10], "Nhân viên Trễ Hàng Đợi")
	route_at(R[10], at(9, 41), at(10, 0), "List/Item/List")         # trễ 19′ (gom + cron 15′) → giữ giờ trình duyệt
	# HD-RV-06 — thao tác và trang xem cùng giây → "đang làm" là thao tác
	user(R[11], "Nhân viên Cùng Giây")
	doc("Sales Order", "SAL-ORD-2026-00811", R[11], at(10, 10))
	route(R[11], at(10, 10), "List/Sales Order/List")
	P = call(hd.get_day, refresh=1)
	q = {i: person(P, R[i]) for i in R if person(P, R[i]) is not None}
	ev = {i: [(e["kind"], e["time"], e["impersonated"]) for e in evs(P, uid=uid(R[i]))] for i in q}
	facts = {i: (q[i]["status"], q[i]["first"], q[i]["last"], q[i]["last_seen"], q[i]["current"] and q[i]["current"]["kind"])
		for i in q}
	c("đăng xuất lúc job dọn phiên (00:20), chưa làm gì: ngoại tuyến, không 'thấy lúc' / 'đang làm', không đếm, không sự kiện",
		facts[1] == ("offline", None, None, None, None) and q[1]["counts"]["logout"] == 0 and ev[1] == [], (facts[1], ev[1]))
	c("phiên bị đóng 25′ trước khi chưa làm gì: không thành 'vừa rời'", facts[2] == ("offline", None, None, None, None)
		and ev[2] == [], (facts[2], ev[2]))
	c("đăng xuất sau phiên ghi / trước trang xem: vẫn là của nhân viên (đếm, sự kiện); 'đầu' không tính đăng xuất",
		facts[3] == ("offline", "09:00", "09:00", "09:00", "view") and q[3]["counts"]["logout"] == 1
		and ev[3] == [("logout", "08:05:00", False)], (facts[3], q[3]["counts"]["logout"], ev[3]))
	c("Logout của phiên cũ ngay trước Login: bỏ; Login vẫn tính", facts[4] == ("offline", "08:00", "08:00", "08:00", "login")
		and q[4]["counts"]["logout"] == 0 and q[4]["counts"]["login"] == 1 and ev[4] == [("login", "08:00:30", False)],
		(facts[4], ev[4]))
	c("đăng nhập máy khác: Logout phiên cũ ≤ 10″ trước Login của chính người đó → bỏ (dù đã làm việc từ trước); cách 11″ → tính",
		q[15]["counts"]["logout"] == 0 and q[15]["counts"]["login"] == 1 and ev[15] == [("login", "09:00:00", False)]
		and q[16]["counts"]["logout"] == 1 and ev[16] == [("login", "09:00:11", False), ("logout", "09:00:00", False)],
		(q[15]["counts"], ev[15], q[16]["counts"], ev[16]))
	c("đăng nhập thay (Login 10″ sau Impersonate): sự kiện có nhãn, không là đăng nhập / có mặt của nhân viên",
		facts[5] == ("offline", None, None, None, None) and q[5]["counts"]["login"] == 0
		and ev[5] == [("login", "10:25:10", True)], (facts[5], ev[5]))
	c("Login trước Impersonate / 11″ sau: của nhân viên", q[6]["counts"]["login"] == 2
		and ev[6] == [("login", "09:20:11", False), ("login", "09:19:59", False)], ev[6])
	c("trang xem: giờ trình duyệt ngoài [giờ ghi − 20′, giờ ghi] → giờ ghi (không lùi được 'đầu', không giữ được 'trực tuyến')",
		(facts[7][:2], facts[8][:2], facts[9][:2], facts[10][:2]) == (("online", "10:16"), ("online", "10:20"),
		("offline", "09:00"), ("recent", "09:41")), (facts[7], facts[8], facts[9], facts[10]))
	c("thao tác và trang xem cùng giây: 'đang làm' là thao tác", q[11]["current"] == {"kind": "create",
		"label": "Đơn bán hàng", "doctype": "Sales Order", "doc": "SAL-ORD-2026-00811", "customer": None, "supplier": None,
		"time": "10:10"}, q[11]["current"])
	S = P["summary"]
	c("bất biến sau các ca đăng nhập / đăng xuất: logins = Σ counts.login, không lỗi", S["logins"] == sum(
		x["counts"]["login"] for x in P["people"]) and S["views"] == sum(x["counts"]["view"] for x in P["people"])
		and frappe.LOGGED == [], frappe.LOGGED[:1])
	L = call(hd.get_live, refresh=1)
	c("get_live: chỉ đăng xuất không phải của nhân viên / chỉ lượt đăng nhập thay → không hiện; có đăng nhập / trang xem → hiện",
		[person(L, R[i]) is None for i in (1, 2, 5)] == [True, True, True]
		and [person(L, R[i]) is not None for i in (3, 4, 7, 8, 9, 11)] == [True] * 6,
		[(i, person(L, R[i]) is not None) for i in R])
	c("get_live: dòng sự kiện không có đăng xuất bị bỏ", not [e for e in L["events"] if e["uid"] in (uid(R[1]), uid(R[2]))])

	# HD-RV-06 — cắt bảng tạo mới (TABLE_LIMIT) báo trong truncated_parts
	old = hd.TABLE_LIMIT
	hd.TABLE_LIMIT = 2
	try:
		T = call(hd.get_day, refresh=1)
	finally:
		hd.TABLE_LIMIT = old
	c("cắt bảng tạo mới: truncated + 'creations:Sales Invoice', mỗi bảng giữ ≤ TABLE_LIMIT dòng mới nhất",
		T["meta"]["truncated"] is True and "creations:Sales Invoice" in T["meta"]["truncated_parts"]
		and len(evs(T, kind="create", doctype="Sales Invoice")) <= 2
		and len(evs(T, kind="create", doctype="Sales Order")) == min(2, len(evs(P, kind="create", doctype="Sales Order"))),
		(T["meta"]["truncated_parts"], len(evs(T, kind="create", doctype="Sales Invoice"))))

	# HD-RV-03 — Customize Form bật / tắt Theo dõi thay đổi; DocType có duyệt chưa theo dõi → meta.untracked
	synthetic_doctype("Thu Bat Theo Doi", "Selling", track_changes=0)
	synthetic_doctype("Thu Tat Theo Doi", "Selling", track_changes=1)
	user(R[12], "Nhân viên Tuỳ Chỉnh")
	doc("Thu Bat Theo Doi", "TBTD-0001", R[12], at(9, 40))
	doc("Thu Tat Theo Doi", "TTTD-0001", R[12], at(9, 41))
	frappe.cache().delete_value(hd._CATALOG_KEY)
	P0 = call(hd.get_day, refresh=1)
	un0 = [(x["doctype"], x["label"]) for x in P0["meta"]["untracked"]]
	prop("Thu Bat Theo Doi", "track_changes", "1")
	prop("Thu Tat Theo Doi", "track_changes", "0")
	prop("Quotation", "track_changes", "1")
	P1 = call(hd.get_day, refresh=1)
	un1 = [x["doctype"] for x in P1["meta"]["untracked"]]
	got = [sorted(e["doctype"] for e in evs(x, uid=uid(R[12]), kind="create")) for x in (P0, P1)]
	c("Customize Form: Property Setter track_changes bật → đếm tạo; tắt → không còn là ứng viên",
		got == [["Thu Tat Theo Doi"], ["Thu Bat Theo Doi"]], got)
	c("meta.untracked: DocType có duyệt, đang dùng, chưa theo dõi (nhãn tiếng Việt, theo nhãn); không gồm loại chưa dùng / "
		"danh sách bỏ / hệ thống", ("Quotation", "Báo giá") in un0 and ("Thu Duyet", "Thu Duyet") in un0
		and not {d for d, _l in un0} & {"Material Request", "Repost Item Valuation", "Serial and Batch Bundle", "Thu He Thong",
		"Thu Khong Theo Doi", "Sales Invoice"} and [_l for _d, _l in un0] == sorted((_l for _d, _l in un0), key=hd._plain), un0)
	c("meta.untracked: bật Theo dõi thay đổi qua Customize Form → hết trong danh sách", "Quotation" not in un1
		and "Thu Duyet" in un1, un1)

	# HD-RV-09 — tên chứng từ theo mẫu dãy số thật (options của field naming_series, Customize Form)
	user(R[13], "Nhân viên Đặt Tên")
	for i, (dt, name, setup) in enumerate((
			("Thu Dat Ten", "TDT-FIELDSECRET-0001", lambda d: series_field(d, "TDT-.customer_name.-.####")),
			("Thu Dat Ten Chuan", "TDC-2026-0001", lambda d: series_field(d, "TDC-.YYYY.-.####\nTDC-RET-.YYYY.-.####")),
			("Thu Dat Ten Sua", "TDS-FIELDSECRET-0001", lambda d: (series_field(d, "TDS-.YYYY.-.####"),
				prop(d, "options", "TDS-.{customer}.-.####", field="naming_series"))),
			("Thu Dat Ten Them", "TDM-0001", lambda d: series_field(d, "TDM-.####\nTDM-.department.-.####", custom=True)),
			("Thu Doi Cach Dat", "HASHSECRET02", lambda d: prop(d, "autoname", "hash")),
			("Thu Dat Ten Khong Ro", "TDK-0001", lambda d: None))):
		synthetic_doctype(dt, "Selling", autoname="naming_series:")
		setup(dt)
		doc(dt, name, R[13], at(9, 50 + i))
	frappe.cache().delete_value(hd._CATALOG_KEY)
	P2 = call(hd.get_day, refresh=1)
	names = {e["doctype"]: e["doc"] for e in evs(P2, uid=uid(R[13]), kind="create")}
	c("tên: naming_series có mẫu ghép field (DocField / Property Setter / Custom Field) hoặc Customize Form đổi cách đặt "
		"tên → ẩn; mẫu dãy chuẩn / không rõ mẫu → hiện", names == {"Thu Dat Ten": None, "Thu Dat Ten Chuan": "TDC-2026-0001",
		"Thu Dat Ten Sua": None, "Thu Dat Ten Them": None, "Thu Doi Cach Dat": None, "Thu Dat Ten Khong Ro": "TDK-0001"}, names)
	c("tên: is_series theo options", hd.is_series("naming_series:", "ACC-SINV-.YYYY.-\nACC-SINV-RET-.YYYY.-")
		and hd.is_series("naming_series:", None) and hd.is_series("naming_series:", "")
		and not hd.is_series("naming_series:", "PRE-.YYYY.-\nPRE-.customer.-.####")
		and not hd.is_series("naming_series:", "PRE-.{customer_name}.-.####")
		and hd.is_series("naming_series:", "SO-.{YYYY}.-.####"))

	# HD-RV-10 — việc đang giao: số đủ + 5 việc đầu, cache 5′ (khối thời gian thực gọi mỗi phút không quét lại tabToDo)
	user(R[14], "Nhân viên Nhiều Việc")
	for i in range(25):
		todo(R[14], "Open", "Sales Invoice", "ACC-SINV-2026-00003", date=f"2026-11-{1 + i:02d}", t=at(7, i, day=-2))
	rec = []
	cache = frappe.cache()
	orig = cache.set_value

	def spy(key, value, expires_in_sec=None, **k):
		rec.append((key, expires_in_sec))
		return orig(key, value, expires_in_sec=expires_in_sec, **k)
	cache.set_value = spy
	try:
		D1, qs = queries_during(call, fn=hd.get_day, refresh=1)
		todo(R[14], "Open", "Sales Invoice", "ACC-SINV-2026-00003", date="2026-10-30", t=at(7, 59, day=-1))
		set_now(10, 31, 0)
		D2, qs2 = queries_during(call, fn=hd.get_day)                      # phút mới, không refresh → dựng lại, ToDo từ cache
		L2, qs3 = queries_during(call, fn=hd.get_live)
		D3 = call(hd.get_day, refresh=1)                                 # refresh=1 → đọc lại
	finally:
		cache.set_value = orig
		set_now(10, 30, 0)
	tq = [x for x in qs if "`tabToDo`" in x]
	r14 = [person(x, R[14]) for x in (D1, D2, D3)]
	c("việc đang giao: đếm đủ (25 > 5), liệt kê 5 hạn sớm nhất; MỘT câu cửa sổ, không LIMIT cắt ngầm",
		r14[0]["open_todos"] == 25 and [t["date"] for t in r14[0]["todos"]] == [f"2026-11-{d:02d}" for d in range(1, 6)]
		and len(tq) == 1 and "COUNT(*) OVER" in tq[0] and "LIMIT" not in tq[0], (r14[0]["open_todos"], tq))
	c("việc đang giao: cache TODO_TTL 300 dùng chung get_live / get_day; refresh=1 đọc lại",
		D2["meta"]["cached"] is False and L2["meta"]["cached"] is False and r14[1]["open_todos"] == 25
		and not [x for x in qs2 + qs3 if "`tabToDo`" in x] and person(L2, NV[1])["open_todos"] == 7
		and r14[2]["open_todos"] == 26 and r14[2]["todos"][0]["date"] == "2026-10-30" and (hd._TODO_KEY, 300) in rec,
		([x["open_todos"] for x in r14], [x for x in rec if "todo" in x[0]]))

	# HD-RV-11 — nhãn: LABELS / REPORT_LABELS / WORKSPACE_LABELS, rồi bản dịch tiếng Việt của Frappe, rồi tên gốc
	synthetic_doctype("Thu Dich", "Selling")
	doc("Thu Dich", "TDI-0001", R[13], at(9, 58))
	insert("Report", "Doanh Thu Ngay", report_name="Doanh Thu Ngay", ref_doctype="Sales Invoice", is_standard="No",
		report_type="Report Builder", owner=ADMIN, creation=at(1, day=-3), modified=at(1, day=-3))
	insert("Report", "Stock Balance", report_name="Stock Balance", ref_doctype="Stock Ledger Entry", is_standard="Yes",
		module="Stock", report_type="Script Report", owner=ADMIN, creation=at(1, day=-300), modified=at(1, day=-300))
	route(R[13], at(9, 59), "query-report/Doanh Thu Ngay")
	route(R[13], at(9, 59, 30), "query-report/Stock Balance")
	frappe.cache().delete_value(hd._CATALOG_KEY)
	vi = {"Thu Dich": "Loại thử đã dịch", "Doanh Thu Ngay": "Doanh thu theo ngày", "Sales Invoice": "SAI DỊCH",
		"Thu Dat Ten Chuan": "x@example.com"}
	orig_ = hd._
	hd._ = lambda m, lang=None, context=None: vi.get(m, m) if lang == "vi" else m
	try:
		P3 = call(hd.get_day, refresh=1)
	finally:
		hd._ = orig_

	def lab(x, dt):
		return {e["label"] for e in evs(x, doctype=dt)}

	vw3 = {v["time"]: v["label"] for v in P3["views"] if v["uid"] == uid(R[13])}
	c("nhãn: ngoài bảng → bản dịch tiếng Việt (lang='vi'); bảng LABELS ưu tiên; bản dịch có '@' bị bỏ",
		lab(P3, "Thu Dich") == {"Loại thử đã dịch"} and lab(P3, "Sales Invoice") == {"Hoá đơn bán hàng"}
		and lab(P3, "Thu Dat Ten Chuan") == {"Thu Dat Ten Chuan"},
		(lab(P3, "Thu Dich"), lab(P3, "Sales Invoice"), lab(P3, "Thu Dat Ten Chuan")))
	c("nhãn: Report chuẩn → REPORT_LABELS; Report riêng → bản dịch", vw3 == {"09:59:00": "Báo cáo Doanh thu theo ngày",
		"09:59:30": "Báo cáo Tồn kho"}, vw3)
	hd._ = lambda m: m                                               # bản Frappe không nhận lang → dùng tên gốc, không lỗi
	try:
		P4 = call(hd.get_day, refresh=1)
	finally:
		hd._ = orig_
	c("nhãn: hàm dịch không nhận lang → tên gốc, không ghi lỗi", lab(P4, "Thu Dich") == {"Thu Dich"} and frappe.LOGGED == [],
		(lab(P4, "Thu Dich"), frappe.LOGGED[:1]))
	for x in (P, P0, P1, P2, P3, L, T, D1, D2, L2):
		sx = dumps(x)
		bad = [y for y in SECRETS if y in sx]
		if bad or "@" in sx:
			c("riêng tư (ca sửa sau rà soát): không bí mật, không '@'", False, (bad, sx[max(0, sx.find("@") - 60):sx.find("@") + 20]))
			break
	else:
		c("riêng tư (ca sửa sau rà soát): không bí mật, không '@'", True)


# ─── 4. Ngày đã qua + kiểm ngày ──────────────────────────────────────────────
def past_checks():
	set_now(10, 30, 0)
	doc("Sales Order", "SAL-ORD-2026-00500", NV[1], at(15, 0, day=-1), customer="CUST-0003", customer_name="Khách Đơn")
	doc("Sales Order", "SAL-ORD-2026-00501", NV[1], at(0, 0), customer="CUST-0003", customer_name="Khách Nửa Đêm")
	route(NV[1], at(16, 0, day=-1), "List/Sales Order/List")
	ver("Sales Order", "SAL-ORD-2026-00500", NV[1], at(23, 59, 59, day=-1, us=999999), v16(diff([("docstatus", 0, 1)])))
	Y = call(hd.get_day, date="2026-10-26", refresh=1)
	m = Y["meta"]
	c("ngày qua: meta", (m["date"], m["is_today"], m["ttl"], m["sources"]["sessions"]) == ("2026-10-26", False, 600, None), m)
	y1 = person(Y, NV[1])
	c("ngày qua: luôn ngoại tuyến, last_seen = hoạt động cuối của ngày đó", all(x["status"] == "offline" for x in Y["people"])
		and (y1["first"], y1["last"], y1["last_seen"]) == ("15:00", "23:59", "23:59"), (y1["first"], y1["last_seen"]))
	set_now(0, 5, 0)
	Y2 = call(hd.get_day, date="2026-10-26", refresh=1)
	c("ngày qua xem lúc 00:05: vẫn ngoại tuyến hết (duyệt 23:59:59 hôm qua không thành 'trực tuyến' / 'vừa rời')",
		Y2["summary"]["online"] == Y2["summary"]["recent"] == 0 and all(x["status"] == "offline" for x in Y2["people"])
		and person(Y2, NV[1])["last_seen"] == "23:59", [(x["employee_name"], x["status"]) for x in Y2["people"]])
	set_now(10, 30, 0)
	y_ev = sorted(((e["kind"], e["doc"], e["time"]) for e in Y["events"] if e["uid"] == uid(NV[1])),
		key=lambda z: tuple("" if v is None else v for v in z))
	c("ngày qua: chỉ sự kiện của ngày đó (23:59:59.999999 thuộc hôm qua; hôm nay không lọt)", y_ev ==
		[("create", "ACC-SINV-2026-00002", "15:00:00"), ("create", "SAL-ORD-2026-00500", "15:00:00"),
		("submit", "SAL-ORD-2026-00500", "23:59:59")], y_ev)
	c("ngày qua: trang xem hôm qua (và route 23:59:59 bị bỏ vì ngoài cửa sổ hôm nay)",
		[(v["time"], v["label"]) for v in Y["views"] if v["uid"] == uid(NV[1])] ==
		[("23:59:59", "Báo cáo dạng bảng Mặt hàng"), ("16:00:00", "Danh sách Đơn bán hàng")],
		[(v["time"], v["label"]) for v in Y["views"] if v["uid"] == uid(NV[1])])
	T = call(hd.get_day, refresh=1)
	c("hôm nay không lẫn sự kiện hôm qua", not evs(T, doc="SAL-ORD-2026-00500"))
	c("biên nửa đêm: tạo đúng 00:00:00 hôm nay thuộc hôm nay (cửa sổ [00:00, 00:00 hôm sau))",
		[(e["kind"], e["time"]) for e in evs(T, doc="SAL-ORD-2026-00501")] == [("create", "00:00:00")]
		and not [e for e in Y["events"] if e["doc"] == "SAL-ORD-2026-00501"], evs(T, doc="SAL-ORD-2026-00501"))
	c("ngày: date dạng date / ' YYYY-MM-DD ' / '' / None đều nhận", call(hd.get_day, date=D)["meta"]["date"] == "2026-10-27"
		and call(hd.get_day, date=" 2026-10-27 ")["meta"]["date"] == "2026-10-27"
		and call(hd.get_day, date="")["meta"]["date"] == "2026-10-27" and call(hd.get_day)["meta"]["date"] == "2026-10-27")
	c("ngày: hôm nay − 89 được, − 90 bị chặn", call(hd.get_day, date="2026-07-30")["meta"]["date"] == "2026-07-30"
		and "90 ngày" in (throws(hd.get_day, date="2026-07-29") or ""), throws(hd.get_day, date="2026-07-29"))
	errs = {x: throws(hd.get_day, date=x) for x in ("2026-10-28", "27/10/2026", "2026-13-01", "abc", "2026-10-27' OR 1=1",
		"2026-02-30", "20261027", "2026-10-27T00:00:00")}
	c("ngày: tương lai / sai dạng / không có thật → ValidationError tiếng Việt",
		all(errs.values()) and "tương lai" in errs["2026-10-28"] and "YYYY-MM-DD" in errs["abc"], errs)


# ─── 5. Guard + cache ────────────────────────────────────────────────────────
def cache_checks():
	rec = []
	cache = frappe.cache()
	orig = cache.set_value

	def spy(key, value, expires_in_sec=None, **k):
		rec.append((key, expires_in_sec))
		return orig(key, value, expires_in_sec=expires_in_sec, **k)
	cache.set_value = spy
	try:
		cache.store.clear()
		set_now(10, 30, 0)
		a = call(hd.get_day, VIEWER)
		b = call(hd.get_day, VIEWER)
		set_now(10, 30, 59)
		b2 = call(hd.get_day, VIEWER, date="2026-10-27")
		set_now(10, 31, 0)
		d = call(hd.get_day, VIEWER)
		e = call(hd.get_day, VIEWER, refresh=1)
		c("cache hôm nay: cùng phút → cache (kể cả date = hôm nay); phút mới → tính lại; refresh=1 → tính lại",
			(a["meta"]["cached"], b["meta"]["cached"], b2["meta"]["cached"], d["meta"]["cached"], e["meta"]["cached"]) ==
			(False, True, True, False, False))
		ttl = {k: v for k, v in rec}
		c("TTL: danh mục 3600, hôm nay 30", ttl.get(hd._CATALOG_KEY) == 3600 and
			sorted({v for k, v in rec if "hoat_dong.get_day" in k}) == [30], rec)
		c("danh mục đọc một lần rồi dùng cache", sum(1 for k, _v in rec if k == hd._CATALOG_KEY) == 1)
		rec.clear()
		y1 = call(hd.get_day, VIEWER, date="2026-10-26")
		set_now(10, 45, 0)
		y2 = call(hd.get_day, VIEWER, date="2026-10-26")
		c("cache ngày qua: TTL 600, không đổi theo phút", [v for k, v in rec if "get_day" in k] == [600]
			and (y1["meta"]["cached"], y2["meta"]["cached"]) == (False, True), rec)
		rec.clear()
		l1 = call(hd.get_live, VIEWER)
		l2 = call(hd.get_live, VIEWER)
		set_now(10, 46, 0)
		l3 = call(hd.get_live, VIEWER)
		c("cache get_live: theo phút, TTL 30", (l1["meta"]["cached"], l2["meta"]["cached"], l3["meta"]["cached"]) ==
			(False, True, False) and [v for k, v in rec if "get_live" in k] == [30, 30], rec)
		# guard trước cache: cache đang ấm vẫn bị chặn
		frappe.db.set_single_value("BC Settings", "hidden_sections", "hoat-dong")
		c("mảng ẩn: người xem bị chặn cả get_live lẫn get_day (cache đang ấm)",
			"quản trị ẩn" in (denied(hd.get_live, VIEWER) or "") and "quản trị ẩn" in (denied(hd.get_day, VIEWER) or ""))
		c("mảng ẩn: quản trị vẫn xem (bản cache)", call(hd.get_live, ADMIN)["meta"]["cached"] is True)
		frappe.db.set_single_value("BC Settings", "hidden_sections", "tong-quan\nton-kho")
		c("mảng khác ẩn không ảnh hưởng", denied(hd.get_day, VIEWER) is None)
		frappe.db.set_single_value("BC Settings", "hidden_sections", "")
		c("không vai trò BC → 'Không có quyền' (cả khi cache ấm)", "Không có quyền" in (denied(hd.get_day, NOROLE) or "")
			and "Không có quyền" in (denied(hd.get_live, NOROLE) or "")
			and "Không có quyền" in (denied(hd.get_day, NOROLE, date="2026-10-26") or ""))
		c("guard trước kiểm ngày (ngày sai không lộ lời báo cho người không quyền)",
			"Không có quyền" in (denied(hd.get_day, NOROLE, date="abc") or ""))
	finally:
		cache.set_value = orig
		set_now(10, 30, 0)


# ─── 6. Nguồn hỏng / tắt ─────────────────────────────────────────────────────
def day_or_none():
	"""get_day(refresh=1) — None nếu nổ (một nguồn hỏng làm hỏng cả payload): kiểm đỏ, bộ thử vẫn chạy tiếp."""
	try:
		return call(hd.get_day, refresh=1)
	except Exception:  # noqa: BLE001
		return None


def failure_checks():
	set_now(10, 30, 0)
	base = call(hd.get_day, refresh=1)
	frappe.LOGGED.clear()
	frappe.db.sql("ALTER TABLE `tabActivity Log` DROP COLUMN `operation`")
	p = day_or_none()
	logs = list(frappe.LOGGED)
	c("Activity Log hỏng: sources.auth False, nguồn khác vẫn có số (payload không nổ)", p is not None
		and p["meta"]["sources"]["auth"] is False and p["summary"]["logins"] == 0
		and p["summary"]["edits"] == base["summary"]["edits"] and p["summary"]["views"] == base["summary"]["views"],
		p and p["meta"]["sources"])
	msg = [k.get("message", "") for _a, k in logs]
	c("Error Log: chỉ tiêu đề + loại lỗi + dòng code (không lời lỗi, không dữ liệu)",
		[k.get("title") for _a, k in logs] == ["bc.hoat_dong auth"]
		and all(re.match(r"^\w+( \d+)? tại [\w.]+:\d+ ", m_) for m_ in msg)
		and not [m_ for m_ in msg if re.search(r"operation|Unknown column|@|SELECT|SECRET", m_)], logs)
	frappe.db.sql("ALTER TABLE `tabActivity Log` ADD COLUMN `operation` varchar(140) DEFAULT NULL")
	frappe.LOGGED.clear()
	frappe.db.sql("ALTER TABLE `tabPacking Slip` DROP COLUMN `owner`")
	frappe.cache().delete_value(hd._CATALOG_KEY)
	p = day_or_none()
	c("một bảng ứng viên hỏng: lô chạy lại từng bảng, chỉ bảng đó bị bỏ", p is not None
		and "Packing Slip" in p["meta"]["skipped_names"]
		and p["meta"]["scanned_doctypes"] == base["meta"]["scanned_doctypes"] - 1
		and p["summary"]["creates"] == base["summary"]["creates"] and p["meta"]["sources"]["creations"] is True,
		(p and p["meta"]["scanned_doctypes"], base["meta"]["scanned_doctypes"]))
	c("một bảng hỏng: ghi đúng 1 Error Log 'bc.hoat_dong creations'",
		[k.get("title") for _a, k in frappe.LOGGED] == ["bc.hoat_dong creations"], frappe.LOGGED)
	frappe.db.sql("ALTER TABLE `tabPacking Slip` ADD COLUMN `owner` varchar(140) DEFAULT NULL")
	frappe.LOGGED.clear()
	# Version chỉ index modified → vẫn đọc; không chỉ mục → nguồn tắt (không quét cả bảng, không log)
	set_index("Version", creation=False, modified=True)
	p, qs = queries_during(day_or_none)
	vq = [q for q in qs if "FROM `tabVersion` WHERE" in q]
	c("Version chỉ index modified: vẫn đủ sửa / duyệt", p is not None and p["meta"]["sources"]["versions"] is True
		and p["summary"]["edits"] == base["summary"]["edits"] and p["summary"]["submits"] == base["summary"]["submits"]
		and len(vq) == 1 and "`modified` >= %(s)s" in vq[0])
	set_index("Version", creation=False, modified=False)
	p, qs = queries_during(day_or_none)
	# không thấy Version amend 2→0 → chứng từ sửa đổi ACC-SINV-2026-00002-1 trở lại là một lần "tạo"
	c("Version không chỉ mục: nguồn tắt, không quét, không log", p is not None
		and p["meta"]["sources"]["versions"] is False and p["summary"]["edits"] == 0
		and not [q for q in qs if "tabVersion" in q] and frappe.LOGGED == []
		and p["summary"]["creates"] == base["summary"]["creates"] + 1 and p["summary"]["amends"] == 0,
		(p and p["meta"]["sources"], p and p["summary"]["edits"], [q[:120] for q in qs if "tabVersion" in q],
		frappe.LOGGED[:2], p and p["summary"]["creates"], base["summary"]["creates"]))
	set_index("Version", creation=True, modified=False)
	frappe.db.sql("DROP TABLE `tabSessions`")
	p = day_or_none()
	c("không có tabSessions: nguồn tắt không lỗi; User.last_active vẫn cho biết trực tuyến", p is not None
		and p["meta"]["sources"]["sessions"] is False and frappe.LOGGED == [] and person(p, NV[7])["status"] == "online")
	frappe.db.sql(SESSIONS_DDL)


# ─── 7. Hiệu năng trên schema đủ ─────────────────────────────────────────────
PERF_DT = [("Sales Invoice", "ACC-SINV-2026-P", {"customer_name": "Khách Hiệu Năng"}),
	("Sales Order", "SAL-ORD-2026-P", {"customer_name": "Khách Hiệu Năng"}),
	("Delivery Note", "MAT-DN-2026-P", {"customer_name": "Khách Hiệu Năng"}),
	("Payment Entry", "ACC-PAY-2026-P", {"party_type": "Customer", "party_name": "Khách Hiệu Năng"}),
	("Stock Entry", "MAT-STE-2026-P", {}), ("Purchase Invoice", "ACC-PINV-2026-P", {"supplier_name": "NCC Hiệu Năng"}),
	("Journal Entry", "ACC-JV-2026-P", {}), ("Quotation", "SAL-QTN-2026-P", {"quotation_to": "Customer",
		"customer_name": "Khách Hiệu Năng"}), ("Material Request", "MAT-MR-2026-P", {}),
	("Customer", "CUST-P", {"customer_name": "Khách Hiệu Năng"})]


def bulk(dt, rows):
	cols = list(rows[0])
	for i in range(0, len(rows), 500):
		part = rows[i:i + 500]
		frappe.db.sql(f"INSERT INTO `tab{dt}` ({', '.join(f'`{k}`' for k in cols)}) VALUES "
			+ ", ".join("(" + ", ".join(["%s"] * len(cols)) + ")" for _r in part), [r[k] for r in part for k in cols])


def perf_checks():
	reset()
	bc_settings()
	frappe.db.sql(SESSIONS_DDL)
	frappe.db.sql(PS_DDL)                                          # site thật luôn có 2 bảng này: số câu lạnh tính cả chúng
	frappe.db.sql(CF_DDL)
	prop("Quotation", "track_changes", "1")
	series_field("Sales Invoice", "ACC-SINV-.YYYY.-\nACC-SINV-RET-.YYYY.-")
	set_now(10, 30, 0)
	depts = ["Kế toán - HGC", "Kho - HGC", "Kinh doanh - HGC", "Sản xuất - HGC", "Vận chuyển - HGC", "Mua hàng - HGC"]
	users = [f"nvp{i:02d}@example.com" for i in range(1, 46)]
	bulk("User", [{"name": u, "full_name": f"Nhân viên P{i:02d}", "enabled": 1, "user_type": "System User",
		"creation": at(8, day=-60), "modified": at(8, day=-60)} for i, u in enumerate(users, 1)])
	bulk("Employee", [{"name": f"HR-EMP-P{i:03d}", "user_id": u, "employee_name": f"Nhân viên P{i:02d}",
		"department": depts[i % 6], "status": "Active", "creation": at(8, day=-90), "modified": at(8, day=-90)}
		for i, u in enumerate(users[:30], 1)])
	expected = 0
	docs: dict = {}
	vers, comments, dels, routes, alogs, todos = [], [], [], [], [], []
	for i, u in enumerate(users[:30], 1):
		mine = []
		for k in range(4):
			dt, pre, extra = PERF_DT[(i + k) % len(PERF_DT)]
			name = f"{pre}{i:02d}{k}"
			t = at(6, 0) + datetime.timedelta(minutes=(i * 7 + k * 53) % 120)
			docs.setdefault(dt, []).append({"name": name, "owner": u, "modified_by": u, "creation": t, "modified": t,
				**extra})
			mine.append((dt, name, t))
			expected += 1
		for k in range(10):
			dt, name, t0 = mine[k % 4]
			t = t0 + datetime.timedelta(minutes=11 * (k // 4 + 1) + k)        # cách nhau > 10′ → không gộp
			vers.append({"name": f"VERP{i:02d}{k:02d}", "ref_doctype": dt, "docname": name, "owner": u, "creation": t,
				"modified": t, "data": v16(diff([("remarks", "", f"ghi chú {k}")]))})
			expected += 1
		for k, (a_, b_) in enumerate(((0, 1), (0, 1), (1, 2))):
			dt, name, t0 = mine[k]
			t = t0 + datetime.timedelta(minutes=100 + k)
			vers.append({"name": f"VERS{i:02d}{k}", "ref_doctype": dt, "docname": name, "owner": u, "creation": t,
				"modified": t, "data": v16(diff([("docstatus", a_, b_)]))})
			expected += 1
		for k, ct in enumerate(("Comment", "Assigned", "Attachment")):
			dt, name, t0 = mine[k]
			t = t0 + datetime.timedelta(minutes=120 + k)
			comments.append({"name": f"CMTP{i:02d}{k}", "comment_type": ct, "reference_doctype": dt,
				"reference_name": name, "content": "nội dung", "owner": u, "creation": t, "modified": t})
			expected += 1
		dels.append({"name": f"DELP{i:02d}", "deleted_doctype": "Sales Invoice", "deleted_name": f"ACC-SINV-2026-X{i:02d}",
			"data": "{}", "owner": u, "creation": at(9, i), "modified": at(9, i)})
		expected += 1
		for k in range(12):
			t = at(7, 0) + datetime.timedelta(minutes=i * 2 + k * 9)
			routes.append({"name": f"RHP{i:02d}{k:02d}", "user": u, "route": f"List/{PERF_DT[k % len(PERF_DT)][0]}/List",
				"creation": t, "modified": t})
		alogs.append({"name": f"ALP{i:02d}", "user": u, "operation": "Login", "status": "Success", "creation": at(5, 50),
			"modified": at(5, 50)})
		for k in range(2):
			todos.append({"name": f"TDP{i:02d}{k}", "status": "Open", "allocated_to": u, "reference_type": mine[k][0],
				"reference_name": mine[k][1], "creation": at(7, day=-1), "modified": at(7, day=-1)})
	# nhiễu ngày khác (bảng lớn hơn, chỉ mục phải lọc)
	for k in range(3000):
		t = at(8, 0, day=-1 - k % 20) + datetime.timedelta(seconds=k)
		vers.append({"name": f"VERN{k:05d}", "ref_doctype": "Sales Invoice", "docname": "ACC-SINV-2026-N", "owner": users[k % 30],
			"creation": t, "modified": t, "data": v16(diff([("remarks", "", "cũ")]))})
	for k in range(1500):
		t = at(9, 0, day=-1 - k % 30) + datetime.timedelta(seconds=k)
		docs.setdefault("Sales Invoice", []).append({"name": f"ACC-SINV-2026-N{k:05d}", "owner": users[k % 30], "modified_by": users[k % 30],
			"creation": t, "modified": t, "customer_name": "Khách Cũ"})
	for k in range(1000):
		t = at(10, 0, day=-1 - k % 10) + datetime.timedelta(seconds=k)
		routes.append({"name": f"RHN{k:05d}", "user": users[k % 30], "route": "List/Item/List", "creation": t, "modified": t})
	for dt, rows in docs.items():
		bulk(dt, rows)
	bulk("Version", vers)
	bulk("Comment", comments)
	bulk("Deleted Document", dels)
	bulk("Route History", routes)
	bulk("Activity Log", alogs)
	bulk("ToDo", todos)
	for k, u in enumerate(users[30:]):
		session(u, at(10, 20 + k % 10))
	for k, u in enumerate(users[:30]):
		session(u, at(9, 0) + datetime.timedelta(minutes=k * 3))
	frappe.cache().store.clear()
	q0 = len(frappe.db.queries)
	t0 = time.perf_counter()
	P = call(hd.get_day, refresh=1)
	cold_ms, cold_q = (time.perf_counter() - t0) * 1000, len(frappe.db.queries) - q0
	q0 = len(frappe.db.queries)
	t0 = time.perf_counter()
	P2 = call(hd.get_day, refresh=1)
	warm_ms, warm_q = (time.perf_counter() - t0) * 1000, len(frappe.db.queries) - q0
	q0 = len(frappe.db.queries)
	t0 = time.perf_counter()
	L = call(hd.get_live, refresh=1)
	live_ms, live_q = (time.perf_counter() - t0) * 1000, len(frappe.db.queries) - q0
	n_scan = P["meta"]["scanned_doctypes"]
	print(f"    ⏱ get_day schema đủ: lạnh {cold_ms:.0f} ms / {cold_q} câu SQL, ấm {warm_ms:.0f} ms / {warm_q} câu; "
		f"get_live ấm {live_ms:.0f} ms / {live_q} câu; quét {n_scan} bảng, bỏ {P['meta']['skipped_doctypes']}; "
		f"{P['summary']['actions']} thao tác, {len(P['people'])} người")
	c("hiệu năng: dữ liệu ngày thật (≥ 500 thao tác, 30 người làm)", P["summary"]["actions"] == expected >= 500
		and P["summary"]["active"] == 30 and P2["summary"] == P["summary"], (P["summary"]["actions"], expected))
	c("hiệu năng: số câu SQL có chặn (lạnh ≤ 30, ấm ≤ 24; tạo mới gộp UNION ALL ≤ ⌈bảng/40⌉ câu)",
		cold_q <= 30 and warm_q <= 24 and n_scan >= 200, (cold_q, warm_q, n_scan))
	c("hiệu năng: thời gian dựng có chặn (lạnh ≤ 1,5 s, ấm ≤ 1 s)", cold_ms <= 1500 and warm_ms <= 1000, (cold_ms, warm_ms))
	c("hiệu năng: get_live giới hạn 40 người (45 trực tuyến / có hoạt động), báo phần dư",
		len(L["people"]) == 40 and L["meta"]["people_more"] == 5 and L["meta"]["truncated"] is True
		and "people" in L["meta"]["truncated_parts"] and len(L["events"]) == 20)
	c("hiệu năng: get_day không cắt, bất biến vẫn đúng", P["meta"]["truncated"] is False
		and P["summary"]["actions"] == sum(x["actions"] for x in P["people"]) == sum(P["hourly"])
		and len(P["people"]) == 45 and P["summary"]["online"] >= 15 and frappe.LOGGED == [],
		(P["summary"]["online"], frappe.LOGGED[:1]))
	return cold_ms, cold_q, warm_ms, warm_q


if __name__ == "__main__":
	print("— Kiểm tĩnh —")
	static_checks()
	print("— Dữ liệu chính (27/10/2026 10:30) —")
	main_checks()
	print("— Trạng thái ở biên —")
	status_checks()
	print("— Sửa sau rà soát (HD-RV-01 … 11) —")
	review_checks()
	print("— Ngày đã qua + kiểm ngày —")
	past_checks()
	print("— Guard + cache —")
	cache_checks()
	print("— Nguồn hỏng / tắt —")
	failure_checks()
	print("— Hiệu năng (schema đủ) —")
	perf_checks()
	fu.FAKE_NOW_TIME = NOW0
	c.done()

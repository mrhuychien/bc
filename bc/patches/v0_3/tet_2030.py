# -*- coding: utf-8 -*-
"""Mùng 1 Tết 2030 = 02/02/2030 theo âm lịch Việt Nam (UTC+7). Bản seed cũ (install.SEED_TET_DATES) ghi 03/02/2030 —
ngày của lịch Trung Quốc (UTC+8): điểm sóc rơi vào 23:07 ngày 02/02 giờ Việt Nam. Site cài trước bản sửa mang dòng
2030 = 03/02 trong BC Settings › Ngày Tết → đổi sang 02/02.

Chỉ đổi dòng năm 2030 còn mang ĐÚNG giá trị seed cũ; dòng quản trị đã tự sửa sang ngày khác giữ nguyên. Patch chạy một
lần (Patch Log) nên về sau quản trị có cố ý đặt lại 03/02 cũng không bị đè. Site cài mới không chạy patch (Frappe đánh
dấu mọi patch là đã chạy khi cài app) và nhận ngày đúng từ install.SEED_TET_DATES ngay lúc after_install."""

import frappe

CU = "2030-02-03"   # giá trị seed cũ
MOI = "2030-02-02"  # = install.SEED_TET_DATES[2030] (docs/verified/harness/test_patches.py kiểm hai chỗ khớp nhau)


def execute():
	frappe.db.sql(
		"""UPDATE `tabBC Tet Date` SET tet_date = %s
		WHERE parent = 'BC Settings' AND parenttype = 'BC Settings' AND parentfield = 'tet_dates'
		  AND `year` = 2030 AND tet_date = %s""",
		(MOI, CU),
	)
	# Mùa Tết / lịch tính từ bảng ngày Tết: bỏ doc BC Settings đã cache và mọi số liệu bc đã cache.
	frappe.clear_document_cache("BC Settings", "BC Settings")
	frappe.cache().delete_keys("bc:")

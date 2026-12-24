# -*- coding: utf-8 -*-
"""BC Settings — cấu hình trung tâm (năm TC, nhóm hàng, ngày Tết, cache). Single."""

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.model.document import Document

# Mốc dùng số hệ thống cũ (ls_cutover): "YYYY-MM", chỉ chữ số ASCII. Dùng fullmatch: "$" của re còn khớp trước
# một "\n" ở cuối chuỗi.
LS_CUTOVER = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")


class BCSettings(Document):
	def validate(self):
		for field in ("fy_start_month", "tet_season_start_month", "sx_season_start_month", "sx_season_end_month"):
			v = self.get(field)
			if v and not 1 <= int(v) <= 12:
				frappe.throw(_("{0} phải trong khoảng 1–12.").format(self.meta.get_label(field)))
		if self.cache_ttl is not None and int(self.cache_ttl) < 0:
			frappe.throw(_("Thời gian cache không được âm."))
		years = [int(r.year) for r in self.tet_dates]
		if len(years) != len(set(years)):
			frappe.throw(_("Mỗi năm chỉ khai báo một ngày Tết."))
		for r in self.tet_dates:
			if frappe.utils.getdate(r.tet_date).year != int(r.year):
				frappe.throw(_("Ngày Tết {0} không thuộc năm {1}.").format(r.tet_date, r.year))
		if self.sx_default_from and self.sx_default_to and self.sx_default_from > self.sx_default_to:
			frappe.throw(_("Khoảng SX mặc định: 'từ ngày' phải trước 'đến ngày'."))
		if self.get("hidden_sections"):
			from bc.api._common import SECTIONS, parse_sections

			nhap = [x.strip() for x in str(self.hidden_sections).replace(",", "\n").splitlines() if x.strip()]
			sai = [x for x in nhap if x not in SECTIONS]
			if sai:
				frappe.throw(_("Mảng báo cáo không hợp lệ: {0}. Mã hợp lệ: {1}").format(", ".join(sai), ", ".join(SECTIONS)))
			self.hidden_sections = "\n".join(parse_sections(self.hidden_sections))
		# Chỉ bc.api.ls_nap ghi ô này (trên Desk là ô chỉ đọc); sai mẫu thì báo cáo coi như chưa có số hệ thống cũ.
		cutover = self.get("ls_cutover")
		if cutover not in (None, "") and not LS_CUTOVER.fullmatch(str(cutover)):
			frappe.throw(_("Mốc dùng số hệ thống cũ phải có dạng YYYY-MM (vd 2026-04)."))

	def on_update(self):
		# Cấu hình đổi → số liệu cache cũ có thể sai mốc: xoá toàn bộ cache bc.
		from bc.api._common import clear_cache

		clear_cache()

# -*- coding: utf-8 -*-
"""Số hệ thống cũ đã nạp từ bản bc-p12-r1 → bật "Dùng trong báo cáo". Bản đó nạp được số cũ nhưng chưa báo cáo nào lấy số
cũ làm kỳ so sánh và trang nạp chưa có nút bật, nên công tắc còn ở 0 không phải là quản trị đã chọn tắt.

Site chưa nạp số cũ, hay nạp rồi mà chưa có mốc: không đổi gì — có mốc lần đầu thì tự bật (ls_nap._bat_lan_dau). Patch
chạy một lần (Patch Log) nên về sau quản trị tắt thì không bị bật lại."""

from bc.api import _ls, ls_nap


def execute():
	if _ls.available() and not _ls.in_reports():
		ls_nap._dat_dung(1)  # khoá BC Settings, ghi một dòng Version, xoá cache bc — như khi quản trị bấm nút

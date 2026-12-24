# -*- coding: utf-8 -*-
"""BC Sales History Customer — khách hàng của hệ thống cũ (một dòng / tên khách trong file đã nạp) và khách hàng
đang dùng tương ứng (`customer`). Bộ nạp và "Khớp lại" ghi thẳng bằng SQL, không qua controller này: nó chỉ chạy
khi quản trị sửa liên kết trên form Desk.

Lưu trên Desk trong lúc một lượt nạp / "Khớp lại" / "Xoá" đang chạy (bc.api.ls_nap) — KHÔNG bao giờ ghi lặng lẽ:
- Lưu đi trước lượt nạp (đã commit): lượt nạp đọc liên kết đang có bằng đọc KHOÁ (LOCK IN SHARE MODE) nên thấy bản vừa
  lưu, áp lại theo đúng tên / mã cũ.
- Lượt kia đi trước: Document.save → _save → check_if_latest() → load_doc_before_save(raise_exception=True) →
  frappe.get_doc(…, for_update=True) = SELECT … WHERE name = %s FOR UPDATE (frappe/model/document.py, v16) — câu này
  CHỜ khoá mà lượt kia giữ trên dòng (DELETE / UPDATE / đọc khoá) tới khi nó commit. Sau đó: dòng không còn (Xoá,
  file mới ít dòng hơn) → DoesNotExistError; dòng bị ghi lại (nạp chèn lại cùng tên, "Khớp lại" sửa liên kết) mang
  `modified` mới → TimestampMismatchError ("đã bị sửa sau khi bạn mở"); dòng lượt kia chỉ đọc → lưu bình thường SAU
  nó. Hai bên chờ vòng nhau → MariaDB huỷ một bên (deadlock), bên bị huỷ báo lỗi, không ghi gì.
Ở đây KHÔNG khoá BC Settings: lượt nạp khoá BC Settings rồi mới tới các dòng này; form khoá dòng trước rồi khoá BC
Settings sau là đảo thứ tự khoá → deadlock thường xuyên giữa hai bên.

Các cột chép từ file cũ (customer_name, old_group, old_province, province) đặt "ignore_xss_filter": 1
trong JSON. Lưu form (đổi liên kết) chạy Document._validate → self._sanitize_content()
(frappe/model/document.py v16, dòng ~1083); hàm này (dòng ~3441) bỏ qua trường có df.get("ignore_xss_filter")
(dòng ~3469), còn không thì chữ trông như thẻ HTML (vd. "Bánh <b>Thử</b>") bị sanitize_html cắt bớt → tên khách
cũ trên dòng đổi lặng lẽ → lần nạp sau không còn giữ được liên kết sửa tay theo đúng tên khách cũ."""

import frappe
from frappe.model.document import Document
from frappe.utils import cint, now


class BCSalesHistoryCustomer(Document):
	def validate(self):
		# Đổi liên kết — kể cả xoá trống (= đã xem, không có khách tương ứng) — thì dòng thành sửa tay: "Khớp lại" và
		# lần nạp sau không đụng tới nữa. Chỉ bỏ dấu `manual` (liên kết giữ nguyên) = trả dòng về cho máy: xoá trống luôn
		# liên kết, vì "Khớp lại" GIỮ mọi liên kết đang có (_ls_khop) — để lại thì việc bỏ dấu không làm gì cả.
		truoc = self.get_doc_before_save()
		if truoc is None:
			return
		if (truoc.get("customer") or "") != (self.get("customer") or ""):
			self.manual = 1
		elif cint(truoc.get("manual")) and not cint(self.get("manual")):
			self.customer = None

	def on_update(self):
		# Cache báo cáo tính theo liên kết cũ → xoá ngay, và xoá lần nữa sau commit: request khác chạy chen giữa
		# lúc xoá và lúc commit vẫn đọc liên kết cũ rồi ghi lại vào cache.
		from bc.api._common import clear_cache

		self._bo_tu_khop_trung()
		clear_cache()
		frappe.db.after_commit.add(clear_cache)

	def _bo_tu_khop_trung(self):
		# Một-một (đặc tả §4.1, như bộ nạp và "Khớp lại"): khách đang dùng đã được gán tay vào dòng này thì dòng cũ
		# khác đang TỰ KHỚP (manual 0) vào cùng khách đó bị gỡ liên kết — máy không tự gộp hai dòng cũ vào một bản ghi;
		# muốn gộp thì gán tay từng dòng (các liên kết tay trùng đích đều giữ). So trên cột Link + khoá chính.
		dich = self.get("customer")
		if not (self.get("manual") and dich):
			return
		frappe.db.sql(
			"""UPDATE `tabBC Sales History Customer` SET `customer` = NULL, modified = %s, modified_by = %s
			WHERE `customer` = %s AND manual = 0 AND name != %s""",
			(now(), frappe.session.user, dich, self.name),
		)

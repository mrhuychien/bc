# -*- coding: utf-8 -*-
"""BC Sales History — số bán hàng của hệ thống cũ: một dòng = tháng × khách cũ × mã hàng cũ (Bán ra, Trả về trước VAT;
hộp thực bán, thùng). Chỉ bc.api.ls_nap ghi (INSERT nhiều dòng một lượt, không qua ORM); Desk chỉ xem."""

from frappe.model.document import Document


class BCSalesHistory(Document):
	pass

"""frappe.website.page_renderers.base_renderer giả: như bản v16, renderer nhận đường dẫn đã bỏ dấu / và khoảng trắng ở hai đầu."""


class BaseRenderer:
	def __init__(self, path=None, http_status_code=None):
		self.path = path.strip("/ ")
		self.http_status_code = http_status_code or 200

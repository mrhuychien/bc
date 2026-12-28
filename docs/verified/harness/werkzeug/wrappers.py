"""werkzeug.wrappers giả: bộ thử không cần cài werkzeug (các lớp giả ở frappe/_werkzeug.py)."""
from frappe._werkzeug import Request, Response  # noqa: F401

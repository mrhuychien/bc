"""frappe.utils giả — chỉ các hàm bc dùng, cùng ngữ nghĩa v16. FAKE_TODAY điều khiển 'hôm nay'."""
from __future__ import annotations

import calendar
import collections
import datetime
from decimal import Decimal

FAKE_TODAY = datetime.date(2026, 10, 27)
FAKE_NOW_TIME = datetime.time(10, 30, 0)


# GETDATE_THAT = True: getdate cư xử như frappe.utils.data.getdate THẬT (v15/v16) với chuỗi lạ — '0000-00-00' /
# '0001-01-01…' → None (is_invalid_date_string, KHÔNG ném); chuỗi không đọc được thành ngày → frappe.throw: msgprint
# ghi lời "… is not a valid date string." vào frappe.local.message_log + response["exc_type"] RỒI mới ném
# ValidationError (bắt lỗi rồi, lời nhắn vẫn theo phản hồi 200 ra `_server_messages`). Mặc định False: fromisoformat
# ném ValueError ngay (như các bộ thử cũ). Bộ thử bật để soi đường đó (test_kho_nhap: D230 ngày rác kiểu Frappe thật).
GETDATE_THAT = False


def _getdate_that(v):
	s = str(v)
	if s.startswith(("0001-01-01", "0000-00-00")):
		return None
	try:
		return datetime.date.fromisoformat(s[:10]) if len(s) >= 10 else datetime.date.fromisoformat(s)
	except ValueError:
		import frappe
		log = getattr(frappe.local, "message_log", None)
		if log is None:
			log = frappe.local.message_log = []
		log.append({"message": f"<strong>{s}</strong> is not a valid date string.", "title": "Invalid Date",
			"raise_exception": 1})
		frappe.local.response["exc_type"] = "ValidationError"
		raise frappe.ValidationError(f"{s} is not a valid date string.")


def getdate(v=None):
	if v is None or v == "":
		return FAKE_TODAY
	if isinstance(v, datetime.datetime):
		return v.date()
	if isinstance(v, datetime.date):
		return v
	if GETDATE_THAT:
		return _getdate_that(v)
	return datetime.date.fromisoformat(str(v)[:10])


def get_datetime(v=None):
	if v is None:
		return now_datetime()
	if isinstance(v, datetime.datetime):
		return v
	if isinstance(v, datetime.date):
		return datetime.datetime.combine(v, datetime.time())
	return datetime.datetime.fromisoformat(str(v))


def nowdate():
	return FAKE_TODAY.isoformat()


def today():
	return nowdate()


FAKE_SYSTEM_TZ = "Asia/Ho_Chi_Minh"   # System Settings › Time Zone của site giả


def get_system_timezone():
	"""v16 utils/data.py: múi giờ của SITE (now_datetime trả giờ ngây thơ theo múi này, không theo múi của máy)."""
	return FAKE_SYSTEM_TZ


def now_datetime():
	return datetime.datetime.combine(FAKE_TODAY, FAKE_NOW_TIME)


def now():
	return now_datetime().strftime("%Y-%m-%d %H:%M:%S.%f")


def nowtime():
	return FAKE_NOW_TIME.strftime("%H:%M:%S")


def flt(v, precision=None):
	try:
		if isinstance(v, str):
			v = v.replace(",", "")
		r = float(v or 0)
	except (TypeError, ValueError):
		r = 0.0
	return round(r, precision) if precision is not None else r


def cint(v, default=0):
	try:
		return int(float(v))
	except (TypeError, ValueError):
		return default


def cstr(v, encoding="utf-8"):
	return "" if v is None else str(v)


def add_days(d, n):
	return getdate(d) + datetime.timedelta(days=n)


def add_months(d, n):
	d = getdate(d)
	m = d.month - 1 + n
	y = d.year + m // 12
	m = m % 12 + 1
	return datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def add_years(d, n):
	return add_months(d, 12 * n)


def get_first_day(d, d_years=0, d_months=0):
	d = add_months(getdate(d), d_months + 12 * d_years)
	return datetime.date(d.year, d.month, 1)


def get_last_day(d):
	d = getdate(d)
	return datetime.date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def date_diff(a, b):
	return (getdate(a) - getdate(b)).days


def formatdate(d, fmt=None):
	return getdate(d).strftime("%d-%m-%Y")


def fmt_money(v, *a, **k):
	return f"{flt(v):,.0f}"


def escape_html(s):
	import html
	return html.escape(str(s or ""))


def add_to_date(date=None, years=0, months=0, weeks=0, days=0, hours=0, minutes=0, seconds=0, as_string=False,
		as_datetime=False):
	"""Như v16 utils.data.add_to_date: None = bây giờ; chuỗi vào → chuỗi ra (có giờ nếu chuỗi có giờ hoặc cộng giờ);
	date / datetime vào → trả CÙNG kiểu (date + relativedelta), cộng tháng kẹp ngày cuối tháng."""
	import datetime as _dt
	if date is None:
		date = now_datetime()
	if hours:
		as_datetime = True
	if isinstance(date, str):
		as_string = True
		if " " in date:
			as_datetime = True
		date = get_datetime(date)
	if years or months:
		t = add_months(date, months + 12 * years)  # add_months trả date; giữ giờ nếu là datetime
		date = date.replace(year=t.year, month=t.month, day=t.day)
	date = date + _dt.timedelta(weeks=weeks, days=days, hours=hours, minutes=minutes, seconds=seconds)
	if as_string:
		return date.strftime("%Y-%m-%d %H:%M:%S.%f" if as_datetime else "%Y-%m-%d")
	return date


def get_site_path(*path):
	import frappe
	return frappe.get_site_path(*path)


def get_backups_path():
	return get_site_path("private", "backups")


class CallbackManager:
	"""Như frappe.utils.CallbackManager của v16 (frappe.db.after_commit …): hàng đợi hàm, chạy theo thứ tự thêm vào;
	hàm nào đã lấy ra chạy thì không còn trong hàng — một hàm ném lỗi thì các hàm sau vẫn nằm lại."""

	__slots__ = ("_functions",)

	def __init__(self):
		self._functions = collections.deque()

	def add(self, func):
		self._functions.append(func)

	def __call__(self, func):
		self.add(func)

	def run(self):
		while self._functions:
			self._functions.popleft()()

	def reset(self):
		self._functions.clear()

	def __len__(self):
		return len(self._functions)

	def __bool__(self):  # rỗng vẫn "có": code gọi `if callbacks:` như phép thử khác None
		return True

	def cut(self, count):
		"""Tách và trả về các hàm xếp SAU `count` hàm đầu (giữ thứ tự), như v16."""
		tach = []
		while len(self._functions) > count:
			tach.append(self._functions.pop())
		tach.reverse()
		return tach

	def truncate(self, count):
		"""Bỏ các hàm xếp sau `count` hàm đầu."""
		self.cut(count)

"""Frappe giả TỐI GIẢN cho test bc.api.* — SQL chạy THẬT trên MariaDB (schema sinh từ DocType JSON v16).

Chỉ giả những gì bc dùng: db.sql/sql_list/escape/has_column/table_exists/exists/get_value/
get_single_value/set_value, get_all, get_cached_doc/get_single (BC Settings + bảng con), cache(),
session/get_roles, throw/whitelist/_dict. Hôm nay điều khiển bằng frappe.utils.FAKE_TODAY.

Request và giao dịch — mặc định không đổi gì (frappe.request = None, kết nối autocommit):
- frappe.fake_request(files=…, form=…) / frappe.clear_request(): giả một request có tệp tải lên — tệp nằm ở
  frappe.request.files, frappe.form_dict chỉ có ô thường (các lớp giả: frappe/_werkzeug.py).
- frappe.db.after_commit.add(fn) (cùng before_commit, before_rollback, after_rollback) như v16: commit() chạy,
  rollback() bỏ.
- frappe.db.transactional = True (hoặc `with frappe.db.transactional_mode():`): kết nối KHÔNG autocommit, commit() /
  rollback() thật như site thật — xem _DB.
"""
from __future__ import annotations

import contextlib
import datetime
import fnmatch
import functools
import json
import os
import re
import types

import pymysql
import pymysql.converters

from frappe import utils  # noqa: E402  (frappe.utils.*)


class _dict(dict):
	def __getattr__(self, k):
		try:
			return self[k]
		except KeyError:
			return None

	def __setattr__(self, k, v):
		self[k] = v

	def copy(self):
		return _dict(self)


class ValidationError(Exception):
	pass


class PermissionError(Exception):  # noqa: A001
	pass


class DoesNotExistError(ValidationError):
	pass


class Redirect(Exception):
	pass


class TooManyWritesError(Exception):  # v16 frappe.exceptions: KHÔNG phải ValidationError → request thật trả 500
	pass


class ImplicitCommitError(ValidationError):  # v16 frappe.exceptions: DDL / TRUNCATE sau khi đã ghi trong giao dịch → 417
	pass


def _(s, *a, **k):
	return s


def throw(msg, exc=ValidationError, title=None, **kw):
	raise exc(msg)


def whitelist(*a, **k):
	if a and callable(a[0]) and not k:
		return a[0]
	return lambda fn: fn


def format(value, df=None, doc=None, *a, **k):  # noqa: A001  (frappe.format: chỉ dùng cho chuỗi hiển thị)
	return "" if value is None else str(value)


DOC_CACHE_CLEARED: list = []


def clear_document_cache(doctype, name=None):  # v16: xoá cache get_cached_doc — bộ thử chỉ ghi lại lời gọi
	DOC_CACHE_CLEARED.append((doctype, name))


def log_error(*a, **k):
	muc = (a, k)
	LOGGED.append(muc)
	LOG_META.append({"form_dict": dict(form_dict)})
	db._ghi_log(muc, k.get("defer_insert"))


LOGGED: list = []
LOG_META: list = []      # v16 tự chép tham số của request đang chạy vào Error Log.metadata (utils/error.py)


def clear_last_message():
	pass


def get_traceback(*a, **k):
	return ""


def generate_hash(*a, length=10, **k):
	import secrets
	return secrets.token_hex(length)[:length]


session = _dict(user="viewer@example.com")
ROLES = {"viewer@example.com": ["BC Viewer"], "Administrator": ["System Manager"]}
INSTALLED_APPS = ["frappe", "erpnext", "bc", "sx", "ketoan", "pkd", "npp", "salep", "vanchuyen", "ns"]
conf = _dict()
local = types.SimpleNamespace(flags=_dict(), response=_dict(), conf=conf)
form_dict = _dict()
request = None


def set_request(req, cmd=None):
	"""Vào một request (server.py và fake_request dùng chung), như frappe.app.init_request + make_form_dict của v16:
	frappe.request = req; frappe.form_dict = tham số query + ô thường của thân (bỏ khoá "_"), thêm cmd khi là lời gọi
	/api/method/<cmd>. Tệp tải lên KHÔNG vào form_dict — chỉ có ở frappe.request.files."""
	global request, form_dict
	d = _dict(req.args.to_dict())
	d.update(req.form.to_dict())
	d.pop("_", None)
	if cmd:
		d["cmd"] = cmd
	request = local.request = req
	form_dict = local.form_dict = d
	return req


def clear_request():
	"""Hết request: frappe.request về None, frappe.form_dict về rỗng — như ngoài request."""
	global request, form_dict
	request, form_dict = None, _dict()
	local.__dict__.pop("request", None)
	local.__dict__.pop("form_dict", None)


class fake_request:
	"""Giả một request đang chạy — có hiệu lực NGAY khi gọi; bỏ bằng frappe.clear_request() hoặc dùng `with`:

		with frappe.fake_request(files={"file": ("so-cu.html", noi_dung)}, form={"sha256": ma}) as req:
			ket_qua = ham_can_thu()       # đọc frappe.request.files["file"], frappe.form_dict.sha256 …

	files: {tên ô: (tên tệp, nội dung bytes / str / file-like[, content_type])}, list các bộ = nhiều tệp một ô. Có
	`files` (kể cả {}) thì thân là multipart/form-data như trình duyệt gửi FormData; không có thì urlencoded như
	lib/api.js. form: {tên: giá trị} (None bỏ qua, list = lặp ô). method GET / HEAD: ô đi vào query. cmd="bc.api.x.y" →
	path /api/method/<cmd> và frappe.form_dict.cmd như một lời gọi API thật. KHÔNG tự commit / rollback cuối
	request — việc đó của server.py."""

	def __init__(self, files=None, form=None, method="POST", path=None, headers=None, cookies=None, cmd=None):
		from frappe import _werkzeug
		self.request = set_request(_werkzeug.build_request(method, path or (f"/api/method/{cmd}" if cmd else "/"),
			form, files, headers, cookies), cmd)

	def __enter__(self):
		return self.request

	def __exit__(self, *exc):
		clear_request()
		return False


def get_request_header(key, default=None):
	return request.headers.get(key, default)


def get_roles(user=None):
	return list(ROLES.get(user or session.user, []))


def get_installed_apps(*a, **k):
	return list(INSTALLED_APPS)


def get_hooks(hook, default=None, app_name=None):
	"""Chỉ hook của bc, đọc từ bc/hooks.py thật."""
	import importlib
	return getattr(importlib.import_module("bc.hooks"), hook, [] if default is None else default)


# ─── DB ────────────────────────────────────────────────────────────────────
_KHONG_TRUYEN = object()  # như EmptyQueryValues của Frappe


class _DB:
	"""Hai chế độ:

	- MẶC ĐỊNH (mọi bộ thử có từ trước): kết nối autocommit; commit() chỉ đếm (self.commits), rollback() không hoàn
	  tác gì.
	- GIAO DỊCH — `frappe.db.transactional = True`, hoặc `with frappe.db.transactional_mode():` (server.py: biến môi
	  trường BC_TEST_TX=1): kết nối KHÔNG autocommit, commit() / rollback() là COMMIT / ROLLBACK thật. MariaDB cư xử
	  như trên site thật: DDL và TRUNCATE tự commit (cả giao dịch dở lẫn khoá FOR UPDATE đang giữ), rollback không lấy
	  lại được. Dữ liệu nạp trong chế độ này phải commit() mới bền. Đổi chế độ = đóng kết nối (việc chưa commit mất);
	  chế độ giữ nguyên qua `frappe.db.conn = None` (seed.reset()) — lượt truy vấn sau nối lại đúng chế độ đang bật.

	  Như v16 Database.check_transaction_status (chạy TRƯỚC mỗi câu lệnh của frappe.db.sql):
	  · câu lệnh START / BEGIN / CREATE / ALTER / DROP / TRUNCATE khi giao dịch đang mở ĐÃ ghi gì đó → ImplicitCommitError
	    (một ValidationError: request thật trả 417), câu lệnh không chạy. Chưa ghi gì thì nó chạy và MariaDB tự commit.
	    Muốn DDL giữa chừng (bộ thử seed lại / xoá cột): frappe.db.commit() trước, hoặc frappe.db.sql_ddl(câu lệnh)
	    — như v16, sql_ddl commit rồi mới chạy. Đi thẳng frappe.db.conn.cursor() thì không có lớp chặn này (MariaDB
	    tự commit phần đã ghi);
	  · một giao dịch chỉ được MAX_WRITES_PER_TRANSACTION CÂU LỆNH ghi (INSERT / UPDATE / DELETE — một INSERT nhiều
	    dòng tính là một): quá thì TooManyWritesError. Bộ thử hạ frappe.db.MAX_WRITES_PER_TRANSACTION để soát code
	    nạp có gom lệnh hay không.

	Cả hai chế độ: commit() chạy các hàm chờ (before_commit trước, after_commit sau) và rollback() bỏ chúng, theo
	đúng thứ tự của v16 Database.commit / rollback. Bỏ kết nối (conn = None, close(), đổi chế độ) cũng bỏ hàm chờ."""

	MAX_WRITES_PER_TRANSACTION = 200_000

	def __init__(self):
		self._conn = None
		self._tx = False
		self.queries: list[str] = []
		self.commits = self.rollbacks = 0
		self.transaction_writes = 0          # (chế độ giao dịch) số câu lệnh ghi của giao dịch đang mở
		self.auto_commit_on_many_writes = 0  # như v16: bật thì quá hạn mức là tự commit giữa chừng thay vì báo lỗi
		self.before_commit, self.after_commit = utils.CallbackManager(), utils.CallbackManager()
		self.before_rollback, self.after_rollback = utils.CallbackManager(), utils.CallbackManager()
		self._log_cho: list = []   # (chế độ giao dịch) Error Log ghi thường, còn nằm trong giao dịch dở

	@property
	def conn(self):
		return self._conn

	@conn.setter
	def conn(self, moi):
		cu, self._conn = self._conn, moi
		if cu is not None and cu is not moi:
			self._bo_ket_noi(cu, dong=self._tx)

	@property
	def transactional(self):
		return self._tx

	@transactional.setter
	def transactional(self, on):
		if bool(on) != self._tx:
			self.close()
			self._tx = bool(on)
			if self._tx:
				_giu_schema_build()

	@contextlib.contextmanager
	def transactional_mode(self, on=True):
		"""with frappe.db.transactional_mode(): … — bật trong khối, ra khỏi khối trả về chế độ cũ."""
		cu = self._tx
		self.transactional = on
		try:
			yield self
		finally:
			self.transactional = cu

	def connect(self, db=None):
		from paths import DB, SOCK
		self.conn = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=db or DB,
			autocommit=not self._tx)

	def close(self):
		"""Như v16 Database.close(): đóng kết nối — giao dịch dở bị MariaDB rollback. Lượt truy vấn sau tự nối lại."""
		cu, self._conn = self._conn, None
		if cu is not None:
			self._bo_ket_noi(cu, dong=True)

	def _bo_ket_noi(self, cu, dong):
		"""Kết nối cũ không còn dùng: thứ gì đang chờ commit thì không bao giờ commit được nữa. Chế độ mặc định chỉ thả
		kết nối như trước giờ (dong=False); chế độ giao dịch đóng hẳn để MariaDB rollback và nhả khoá ngay."""
		for hang in (self.before_commit, self.after_commit, self.before_rollback, self.after_rollback):
			hang.reset()
		self._bo_log_cho()
		self.transaction_writes = 0
		if dong:
			try:
				cu.close()
			except Exception:  # noqa: BLE001  (đã đóng rồi, hoặc máy chủ đã cắt)
				pass

	def _cur(self):
		if not self.conn:
			self.connect()
		return self.conn.cursor()

	def sql(self, query, values=_KHONG_TRUYEN, as_dict=False, as_list=False, pluck=False, debug=False, **kw):
		cur = self._cur()
		self.queries.append(query)
		if self._tx:
			self._dem_ghi(query)
		# Như Frappe v16 (database.py, đã thử trên site thật): KHÔNG truyền values → chạy nguyên câu; có truyền → ghép
		# tham số, kể cả () / {} (ký tự % trong câu phải viết %%); giá trị lẻ → (values,). Hệ quả: truyền thẳng None với
		# câu không có chỗ điền là LỖI trên site thật — bộ giả phải lỗi y như vậy.
		if values is _KHONG_TRUYEN:
			cur.execute(query)
		else:
			if not isinstance(values, (tuple, list, dict)):
				values = (values,)
			try:
				cur.execute(query, values)
			except TypeError as e:  # mysqlclient báo ProgrammingError cho lỗi ghép tham số
				raise pymysql.err.ProgrammingError(str(e)) from e
		rows = cur.fetchall() if cur.description else ()
		if pluck:
			return [r[0] for r in rows]
		if as_dict:
			cols = [d[0] for d in cur.description]
			return [_dict(zip(cols, r)) for r in rows]
		if as_list:
			return [list(r) for r in rows]
		return tuple(rows)

	def sql_list(self, query, values=(), **kw):
		return [r[0] for r in self.sql(query, values)]

	def escape(self, s, percent=True):
		s = pymysql.converters.escape_string(str(s))
		if percent:
			s = s.replace("%", "%%")
		return "'" + s + "'"

	def table_exists(self, doctype, cached=True):
		return bool(self.sql("SELECT 1 FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = %s",
			(f"tab{doctype}",)))

	def has_column(self, doctype, column):  # như v16: so tên cột ở Python — "custom_tinh" không phải "custom_tỉnh"
		return column in self.get_table_columns(doctype)

	def get_table_columns(self, doctype):
		return [r[0] for r in self.sql("""SELECT column_name FROM information_schema.columns WHERE table_schema = DATABASE()
			AND table_name = %s ORDER BY ordinal_position""", (f"tab{doctype}",))]

	def _where(self, filters):
		conds, vals = [], []
		if isinstance(filters, str):
			return "`name` = %s", [filters]
		items = filters.items() if isinstance(filters, dict) else [(f[0], tuple(f[1:])) if len(f) == 3 else (f[1], tuple(f[2:])) for f in (filters or [])]
		for k, v in items:
			if isinstance(v, (list, tuple)) and len(v) == 2 and isinstance(v[0], str) and v[0].lower() in (
					"=", "!=", "in", "not in", "like", "not like", ">", "<", ">=", "<=", "is", "between"):
				op, val = v[0].lower(), v[1]
				if op in ("in", "not in"):
					val = tuple(val) or ("\x00",)
					conds.append(f"`{k}` {op} %s"); vals.append(val)
				elif op == "is":
					conds.append(f"IFNULL(`{k}`, '') {'!=' if val == 'set' else '='} ''")
				elif op == "between":
					conds.append(f"`{k}` BETWEEN %s AND %s"); vals += list(val)
				else:
					conds.append(f"`{k}` {op} %s"); vals.append(val)
			else:
				conds.append(f"`{k}` = %s"); vals.append(v)
		return (" AND ".join(conds) or "1=1"), vals

	def exists(self, doctype, filters=None, cache=False):
		if filters is None and isinstance(doctype, dict):
			filters = dict(doctype); doctype = filters.pop("doctype")
		if doctype == "DocType" and isinstance(filters, str):
			r = self.sql("SELECT name FROM `tabDocType` WHERE name = %s", (filters,))
			return r[0][0] if r else None
		if not self.table_exists(doctype):
			return None
		where, vals = self._where(filters if filters is not None else {})
		r = self.sql(f"SELECT name FROM `tab{doctype}` WHERE {where} LIMIT 1", vals)
		return r[0][0] if r else None

	def get_value(self, doctype, filters=None, fieldname="name", as_dict=False, **kw):
		if self._is_single(doctype):
			if isinstance(fieldname, (list, tuple)):
				d = _dict({f: self.get_single_value(doctype, f) for f in fieldname})
				return d if as_dict else tuple(d.values())
			return self.get_single_value(doctype, fieldname)
		where, vals = self._where(filters if filters is not None else {})
		fields = fieldname if isinstance(fieldname, (list, tuple)) else [fieldname]
		sel = ", ".join(f if "(" in f or " " in f else f"`{f}`" for f in fields)
		r = self.sql(f"SELECT {sel} FROM `tab{doctype}` WHERE {where} LIMIT 1", vals, as_dict=as_dict)
		if not r:
			return None
		if as_dict:
			return r[0]
		return r[0] if isinstance(fieldname, (list, tuple)) else r[0][0]

	def _is_single(self, doctype):
		r = self.sql("SELECT issingle FROM `tabDocType` WHERE name = %s", (doctype,))
		return bool(r and r[0][0])

	def get_single_value(self, doctype, field, cache=True):
		if not self._is_single(doctype):
			raise ValidationError(f"{doctype} is not a single")
		# Như v16 database.get_single_value: field không có trong meta → frappe.throw.
		from schema import doctype_files
		meta = doctype_files()[doctype][1]
		if field not in {f.get("fieldname") for f in meta.get("fields") or []} | {"name", "modified", "creation", "owner"}:
			throw(f"Field {field} does not exist on {doctype}")
		r = self.sql("SELECT value FROM `tabSingles` WHERE doctype = %s AND field = %s", (doctype, field))
		return r[0][0] if r else None

	def set_single_value(self, doctype, field, value):
		self.sql("DELETE FROM `tabSingles` WHERE doctype = %s AND field = %s", (doctype, field))
		self.sql("INSERT INTO `tabSingles` (doctype, field, value) VALUES (%s, %s, %s)", (doctype, field, value))
		clear_document_cache(doctype, doctype)  # như v16 Database.set_single_value

	def get_singles_dict(self, doctype, debug=False, *, for_update=False, cast=False):
		self.last_for_update = for_update  # bộ thử kiểm có đọc khoá hay không
		rows = self.sql("SELECT field, value FROM `tabSingles` WHERE doctype = %s" + (" FOR UPDATE" if for_update else ""),
			(doctype,))
		return _dict(rows)

	def set_value(self, doctype, name, field, value=None, update_modified=True):
		# name: khoá chính, hoặc bộ lọc {ô: giá trị} như v16 (rename_doc sửa mọi ô Link bằng dạng này)
		where, vals = self._where(name) if isinstance(name, dict) else ("name = %s", [name])
		for k, v in (field if isinstance(field, dict) else {field: value}).items():
			self.sql(f"UPDATE `tab{doctype}` SET `{k}` = %s WHERE {where}", (v, *vals))

	def delete(self, doctype, filters=None):
		where, vals = self._where(filters or {})
		self.sql(f"DELETE FROM `tab{doctype}` WHERE {where}", vals)

	def count(self, doctype, filters=None):
		where, vals = self._where(filters or {})
		return self.sql(f"SELECT COUNT(*) FROM `tab{doctype}` WHERE {where}", vals)[0][0]

	def commit(self, *, chain=False):
		"""Chế độ mặc định (autocommit): chỉ đếm như trước giờ. Chế độ giao dịch: COMMIT thật. Hàm chờ chạy theo thứ
		tự của v16 Database.commit: before_commit → commit → after_commit."""
		self.before_rollback.reset()
		self.after_rollback.reset()
		self.before_commit.run()
		if self._tx and self._conn:
			self._conn.commit()
		self._log_cho.clear()
		self.transaction_writes = 0
		self.commits += 1
		self._chay_sau(self.after_commit)

	def rollback(self, *, save_point=None, chain=False):
		"""Chế độ mặc định: không hoàn tác gì (autocommit). Chế độ giao dịch: ROLLBACK thật (save_point: chỉ lùi về
		điểm đó, hàm chờ giữ nguyên). Trừ khi lùi về save_point, hàm chờ commit bị bỏ như v16 Database.rollback."""
		if save_point:
			if self._tx:
				self.sql(f"rollback to savepoint {save_point}")
			return
		self.before_commit.reset()
		self.after_commit.reset()
		self.before_rollback.run()
		if self._tx and self._conn:
			self._conn.rollback()
		self._bo_log_cho()
		self.transaction_writes = 0
		self.rollbacks += 1
		self._chay_sau(self.after_rollback)

	def savepoint(self, save_point):
		if self._tx:
			self.sql(f"savepoint {save_point}")

	def release_savepoint(self, save_point):
		if self._tx:
			self.sql(f"release savepoint {save_point}")

	def sql_ddl(self, query, debug=False):
		"""Như v16: commit giao dịch đang mở (hàm chờ after_commit chạy) rồi mới chạy câu lệnh DDL."""
		self.commit()
		self.sql(query, debug=debug)

	def _dem_ghi(self, query):
		"""(chế độ giao dịch) v16 Database.check_transaction_status, chạy TRƯỚC câu lệnh: câu lệnh tự commit (DDL,
		TRUNCATE, START / BEGIN) khi giao dịch đã ghi → ImplicitCommitError; đếm câu lệnh ghi của giao dịch đang mở,
		quá MAX_WRITES_PER_TRANSACTION thì ném TooManyWritesError (request thật: 500 + rollback)."""
		loai = _LOAI_LENH.match(str(query))[1].lower()
		if loai in _TU_COMMIT and self.transaction_writes:
			raise ImplicitCommitError("This statement can cause implicit commit", query)
		if loai in ("commit", "rollback"):  # kể cả "rollback to savepoint …", y như v16
			self.transaction_writes = 0
		elif loai in ("update", "insert", "delete"):
			self.transaction_writes += 1
			if self.transaction_writes > self.MAX_WRITES_PER_TRANSACTION:
				if self.auto_commit_on_many_writes:
					self.commit()
				else:
					raise TooManyWritesError("<br><br>Too many changes to database in single action.<br>"
						"The changes have been reverted.<br>")

	def _chay_sau(self, hang):
		"""v16 run_after_transaction_callbacks: giao dịch đã xong — hàm chờ nào lỗi thì ghi Error Log rồi chạy tiếp
		các hàm sau, không ném ra ngoài."""
		while len(hang):
			try:
				hang.run()
			except Exception:  # noqa: BLE001
				log_error("Failed to run after transaction callback", defer_insert=True)

	def _ghi_log(self, muc, hoan):
		"""frappe.log_error của v16 INSERT Error Log ngay trong giao dịch đang mở — rollback là mất; chỉ
		defer_insert=True (đẩy qua Redis, ghi sau) mới còn. Chế độ mặc định không theo dõi gì."""
		if self._tx and not hoan:
			self._log_cho.append(muc)

	def _bo_log_cho(self):
		for muc in self._log_cho:
			for i, x in enumerate(LOGGED):
				if x is muc:
					del LOGGED[i]
					break
		self._log_cho.clear()


_LOAI_LENH = re.compile(r"\s*([A-Za-z]*)")  # như frappe.database.utils.QUERY_TYPE_PATTERN: chữ đầu của câu lệnh
_TU_COMMIT = frozenset(("start", "alter", "drop", "create", "begin", "truncate"))  # v16 IMPLICIT_COMMIT_QUERY_TYPES
db = _DB()


def _giu_schema_build():
	"""(chế độ giao dịch) seed.reset() gọi schema.build() TRƯỚC khi bỏ kết nối giả; build DROP DATABASE bằng kết nối
	riêng nên phải chờ khoá metadata của giao dịch còn mở bên này — MariaDB cho chờ tới 1 ngày (lock_wait_timeout),
	bộ thử đứng im. Bọc build một lần: đang ở chế độ giao dịch thì đóng kết nối giả trước (giao dịch dở bị bỏ, như rớt
	nối); ở chế độ mặc định lớp bọc không làm gì."""
	try:
		import schema
	except ImportError:  # tiến trình không dùng schema.py (không bao giờ dựng lại DB) thì không cần giữ
		return
	goc = schema.build
	if getattr(goc, "_bc_da_boc", False):
		return

	@functools.wraps(goc)
	def build(*a, **k):
		if db.transactional:
			db.close()
		return goc(*a, **k)
	build._bc_da_boc = True
	schema.build = build


def get_all(doctype, filters=None, fields=None, pluck=None, order_by=None, limit=None, limit_page_length=None,
		or_filters=None, group_by=None, **kw):
	where, vals = db._where(filters or {})
	if or_filters:  # như v16: các điều kiện or_filters nối OR, cả cụm AND với filters
		ow, ov = db._where(or_filters)
		where, vals = f"({where}) AND ({ow.replace(' AND ', ' OR ')})", vals + ov
	if pluck:
		fields = [pluck]
	fields = fields or ["name"]
	sel = ", ".join(f if ("(" in f or " " in f or "`" in f or f == "*") else f"`{f}`" for f in fields)
	q = f"SELECT {sel} FROM `tab{doctype}` WHERE {where}"
	if group_by:
		q += f" GROUP BY {group_by}"
	if order_by:
		q += f" ORDER BY {order_by}"
	lim = limit or limit_page_length
	if lim:
		q += f" LIMIT {int(lim)}"
	rows = db.sql(q, vals, as_dict=True)
	if pluck:
		return [r[pluck] for r in rows]
	return rows


get_list = get_all


def _child_rows(parent_dt, parent_name, child_dt, parentfield=None):
	if not db.table_exists(child_dt):
		return []
	q = f"SELECT * FROM `tab{child_dt}` WHERE parent = %s AND parenttype = %s"
	vals = [parent_name, parent_dt]
	if parentfield:
		q += " AND parentfield = %s"; vals.append(parentfield)
	return db.sql(q + " ORDER BY idx", vals, as_dict=True)


def get_single(doctype):
	"""Single doc: giá trị từ tabSingles (ép kiểu theo meta JSON) + bảng con."""
	from schema import doctype_files  # harness
	f, meta = doctype_files()[doctype]
	d = _dict(doctype=doctype, name=doctype)
	for fld in meta.get("fields") or []:
		fn, ft = fld.get("fieldname"), fld.get("fieldtype")
		if not fn:
			continue
		if ft in ("Table", "Table MultiSelect"):
			d[fn] = _child_rows(doctype, doctype, fld["options"], fn)
			continue
		v = db.get_single_value(doctype, fn)
		if ft in ("Int", "Check"):
			v = int(float(v)) if v not in (None, "") else 0
		elif ft in ("Float", "Currency", "Percent"):
			v = float(v) if v not in (None, "") else 0.0
		d[fn] = v
	d.get = lambda k, default=None: dict.get(d, k, default)  # type: ignore
	return d


class _Meta:
	def __init__(self, doctype):
		from schema import doctype_files
		self.doctype = doctype
		self._cols = set(db.get_table_columns(doctype)) if not db._is_single(doctype) else set()
		f = doctype_files().get(doctype)
		self.fields = [_dict(x) for x in (f[1].get("fields") or [])] if f else []

	def has_field(self, fieldname):
		return fieldname in self._cols or any(x.fieldname == fieldname for x in self.fields)

	def get_field(self, fieldname):
		return next((x for x in self.fields if x.fieldname == fieldname), None)


def get_meta(doctype, cached=True):
	return _Meta(doctype)


def get_cached_doc(doctype, name=None):
	if name is None or name == doctype:
		return get_single(doctype)
	raise NotImplementedError


class _NewDoc(_dict):
	"""frappe.get_doc({...}).insert() tối giản: ghi thẳng một dòng vào tab<doctype> (cột có trong bảng)."""
	seq = 0

	def insert(self, ignore_permissions=False, **k):
		cols = set(db.get_table_columns(self["doctype"]))
		_NewDoc.seq += 1  # tên tăng dần: bộ thử sắp theo thứ tự ghi được (giờ giả cố định)
		row = {"name": self.get("name") or f"NEW-{_NewDoc.seq:08d}", "owner": session.user, "modified_by": session.user,
			**{f: v for f, v in self.items() if f in cols and f != "doctype"}}
		row["creation"] = row["modified"] = str(utils.now())
		db.sql(f"INSERT INTO `tab{self['doctype']}` ({', '.join(f'`{c}`' for c in row)}) VALUES ({', '.join(['%s'] * len(row))})",
			list(row.values()))
		self["name"] = row["name"]
		return self


def get_doc(doctype, name=None, **kw):
	if isinstance(doctype, dict):
		return _NewDoc(doctype)
	return get_cached_doc(doctype, name)


# ─── Job nền, phiên, tiện ích (cho bc.ai) ──────────────────────────────────
ENQUEUED: list = []          # mọi lời gọi enqueue: (method, kwargs của enqueue, kwargs của hàm)
ENQUEUE_RUN = True           # True: chạy thẳng hàm (như spec bộ thử); False: chỉ ghi lại
FAKE_SITE_PATH = None        # thư mục site giả (get_site_path / get_backups_path); bộ thử tự đặt


def get_attr(method_string):
	import importlib
	mod, fn = method_string.rsplit(".", 1)
	return getattr(importlib.import_module(mod), fn)


def enqueue(method, queue="default", timeout=None, event=None, is_async=True, job_name=None, now=False,
		enqueue_after_commit=False, *, on_success=None, on_failure=None, at_front=False, job_id=None,
		deduplicate=False, at_front_when_starved=False, **kwargs):
	"""Như v16 frappe.utils.background_jobs.enqueue (cùng chữ ký): deduplicate cần job_id; kwargs còn lại vào hàm.
	Bộ thử: ghi lại rồi chạy thẳng (ENQUEUE_RUN) dưới đúng user đang gọi."""
	if deduplicate and not job_id:
		throw("`job_id` paramater is required for deduplication.")
	from frappe.utils import background_jobs
	if deduplicate and background_jobs.is_job_enqueued(job_id):
		return None
	ENQUEUED.append((method, {"queue": queue, "timeout": timeout, "job_id": job_id, "deduplicate": deduplicate}, kwargs))
	if ENQUEUE_RUN:
		fn = get_attr(method) if isinstance(method, str) else method
		return fn(**kwargs)
	return None


def set_user(username):
	session.user = username


def get_site_path(*joins):
	import os
	if not FAKE_SITE_PATH:
		raise RuntimeError("bộ thử chưa đặt frappe.FAKE_SITE_PATH")
	return os.path.join(FAKE_SITE_PATH, *joins)


def parse_json(v):
	return json.loads(v) if isinstance(v, (str, bytes)) else v


def as_json(obj, indent=1, separators=None, ensure_ascii=True):
	return json.dumps(obj, indent=indent, separators=separators, ensure_ascii=ensure_ascii, default=str)


# ─── Cache ─────────────────────────────────────────────────────────────────
class _Cache:
	def __init__(self):
		self.store = {}

	def get_value(self, key, *a, **k):
		return json.loads(self.store[key]) if key in self.store else None

	def set_value(self, key, value, expires_in_sec=None, **k):
		self.store[key] = json.dumps(value, default=str)

	def delete_keys(self, prefix):
		for k in list(self.store):
			if k.startswith(prefix):
				del self.store[k]

	def delete_value(self, keys):  # như v16: một khoá hoặc danh sách khoá
		for k in keys if isinstance(keys, (list, tuple)) else (keys,):
			self.store.pop(k, None)

	# Lệnh Redis thô (RedisWrapper v16 kế thừa redis.Redis): make_key như v16 chỉ thêm tiền tố site — bộ thử để nguyên khoá
	def make_key(self, key, user=None, shared=False):
		return key

	def set(self, name, value, ex=None, px=None, nx=False, xx=False, **k):
		if (nx and name in self.store) or (xx and name not in self.store):
			return None
		self.store[name] = value if isinstance(value, str) else json.dumps(value, default=str)
		return True

	def get(self, name):
		return self.store.get(name)

	def delete(self, *names):
		return sum(1 for n in names if self.store.pop(n, None) is not None)

	def hget(self, *a, **k):
		return None

	def hset(self, *a, **k):
		pass


_cache = _Cache()


def cache():
	return _cache

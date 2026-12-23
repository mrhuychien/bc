"""Frappe giả TỐI GIẢN cho test bc.api.* — SQL chạy THẬT trên MariaDB (schema sinh từ DocType JSON v16).

Chỉ giả những gì bc dùng: db.sql/sql_list/escape/has_column/table_exists/exists/get_value/
get_single_value/set_value, get_all, get_cached_doc/get_single (BC Settings + bảng con), cache(),
session/get_roles, throw/whitelist/_dict. Hôm nay điều khiển bằng frappe.utils.FAKE_TODAY.
"""
from __future__ import annotations

import datetime
import fnmatch
import json
import os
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
	LOGGED.append((a, k))


LOGGED: list = []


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


def get_roles(user=None):
	return list(ROLES.get(user or session.user, []))


def get_installed_apps(*a, **k):
	return list(INSTALLED_APPS)


# ─── DB ────────────────────────────────────────────────────────────────────
_KHONG_TRUYEN = object()  # như EmptyQueryValues của Frappe


class _DB:
	def __init__(self):
		self.conn = None
		self.queries: list[str] = []

	def connect(self, db=None):
		from paths import DB, SOCK
		self.conn = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=db or DB, autocommit=True)

	def _cur(self):
		if not self.conn:
			self.connect()
		return self.conn.cursor()

	def sql(self, query, values=_KHONG_TRUYEN, as_dict=False, as_list=False, pluck=False, debug=False, **kw):
		cur = self._cur()
		self.queries.append(query)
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

	def has_column(self, doctype, column):
		return bool(self.sql("""SELECT 1 FROM information_schema.columns WHERE table_schema = DATABASE()
			AND table_name = %s AND column_name = %s""", (f"tab{doctype}", column)))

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
		if isinstance(field, dict):
			for k, v in field.items():
				self.sql(f"UPDATE `tab{doctype}` SET `{k}` = %s WHERE name = %s", (v, name))
		else:
			self.sql(f"UPDATE `tab{doctype}` SET `{field}` = %s WHERE name = %s", (value, name))

	def delete(self, doctype, filters=None):
		where, vals = self._where(filters or {})
		self.sql(f"DELETE FROM `tab{doctype}` WHERE {where}", vals)

	def count(self, doctype, filters=None):
		where, vals = self._where(filters or {})
		return self.sql(f"SELECT COUNT(*) FROM `tab{doctype}` WHERE {where}", vals)[0][0]

	def commit(self):  # bộ thử chạy autocommit — có để code job nền gọi được như site thật
		self.commits = getattr(self, "commits", 0) + 1

	def rollback(self):
		pass


db = _DB()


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

	def delete_value(self, key):
		self.store.pop(key, None)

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

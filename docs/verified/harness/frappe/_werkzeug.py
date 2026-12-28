"""Bản giả TỐI GIẢN của các lớp werkzeug đứng sau frappe.request của Frappe thật — chỉ phần bc và bộ thử cần.

Frappe v16 (frappe/app.py: init_request, make_form_dict; frappe/handler.py: upload_file): frappe.request là
werkzeug Request; frappe.form_dict = request.args + request.form, tức tệp tải lên KHÔNG BAO GIỜ nằm trong form_dict —
chỉ đọc được ở frappe.request.files (MultiDict tên ô → FileStorage).

- Request      .method .path .args (query) .form (ô thường) .files (tệp) .headers .cookies .get_data()
- FileStorage  .filename .name .content_type .stream (file-like, đọc MỘT lượt — đọc lại phải seek(0)); .read() và
               mọi thuộc tính lạ chuyển sang .stream
- MultiDict    [] và .get lấy giá trị ĐẦU, .getlist lấy hết, `in`, len; [] thiếu khoá → BadRequestKeyError (một
               KeyError: Frappe thật trả trang lỗi HTML 400, server.py của bộ thử cũng vậy)
- Response     .status_code .data .headers, set_etag, make_conditional (If-None-Match → 304): đủ cho bc.asset_renderer
- encode_multipart / parse_multipart: thân multipart/form-data đúng dạng trình duyệt gửi FormData (Python 3.13 không
  còn module cgi); encode_body: multipart khi có tệp, không thì urlencoded. server.py và frappe.fake_request dựng
  Request qua CÙNG một đường nên hai lối thử cho một kết quả.

Như werkzeug: .form chỉ có khi Content-Type là application/x-www-form-urlencoded hoặc multipart/form-data — thân
kiểu khác (text/plain, JSON, thiếu Content-Type) để nguyên trong get_data(), .form rỗng. Bộ thử không hỗ trợ thân JSON
(Frappe thật đọc JSON vào form_dict): lib/api.js và FormData không gửi kiểu đó.
"""
from __future__ import annotations

import io
import mimetypes
import re
import secrets
import urllib.parse
from collections.abc import Mapping


# ─── Lỗi HTTP ──────────────────────────────────────────────────────────────
class HTTPException(Exception):
	"""werkzeug.exceptions.HTTPException: Frappe thật trả thẳng trang lỗi HTML mã `code` (app.py: e.get_response)."""
	code = 500
	name = "Internal Server Error"
	description = "The server encountered an internal error and was unable to complete your request."

	def get_body(self):
		return (f"<!doctype html>\n<html lang=en>\n<title>{self.code} {self.name}</title>\n"
			f"<h1>{self.name}</h1>\n<p>{self.description}</p>\n")

	def __str__(self):
		return f"{self.code} {self.name}: {self.description}"


class BadRequest(HTTPException):
	code = 400
	name = "Bad Request"
	description = "The browser (or proxy) sent a request that this server could not understand."


class BadRequestKeyError(BadRequest, KeyError):
	"""frappe.request.files["thiếu"] / .form[...] / .headers[...] — vừa là KeyError vừa là lỗi HTTP 400."""

	def __init__(self, key=None):
		Exception.__init__(self, key)


class RequestEntityTooLarge(HTTPException):
	code = 413
	name = "Request Entity Too Large"
	description = "The data value transmitted exceeds the capacity limit."


# ─── Cấu trúc dữ liệu ──────────────────────────────────────────────────────
def _pairs(d):
	"""dict (giá trị là list = nhiều giá trị cùng tên) hoặc dãy cặp → danh sách cặp."""
	if d is None:
		return []
	if isinstance(d, MultiDict):
		return list(d.items(multi=True))
	out = []
	for k, v in (d.items() if isinstance(d, Mapping) else d):
		out += [(k, x) for x in v] if isinstance(v, list) else [(k, v)]
	return out


class MultiDict(Mapping):
	"""Chỉ đọc, như werkzeug ImmutableMultiDict: một tên có thể mang nhiều giá trị; [] / get trả giá trị đầu."""

	def __init__(self, pairs=None):
		self._lists: dict = {}
		for k, v in _pairs(pairs):
			self._lists.setdefault(k, []).append(v)

	def __getitem__(self, key):
		try:
			return self._lists[key][0]
		except (KeyError, TypeError):
			raise BadRequestKeyError(key) from None

	def __iter__(self):
		return iter(self._lists)

	def __len__(self):
		return len(self._lists)

	def get(self, key, default=None, type=None):  # noqa: A002  (cùng chữ ký với werkzeug)
		try:
			rv = self[key]
		except KeyError:
			return default
		if type is not None:
			try:
				rv = type(rv)
			except (ValueError, TypeError):
				rv = default
		return rv

	def getlist(self, key, type=None):  # noqa: A002
		try:
			rv = list(self._lists.get(key, ()))
		except TypeError:
			return []
		if type is None:
			return rv
		out = []
		for x in rv:
			try:
				out.append(type(x))
			except (ValueError, TypeError):
				pass
		return out

	def items(self, multi=False):  # như werkzeug: items / values / lists trả bộ lặp, không phải list
		for k, vs in self._lists.items():
			if multi:
				yield from ((k, v) for v in vs)
			else:
				yield k, vs[0]

	def values(self):
		return (vs[0] for vs in self._lists.values())

	def lists(self):
		return ((k, list(vs)) for k, vs in self._lists.items())

	def to_dict(self, flat=True):
		return {k: (vs[0] if flat else list(vs)) for k, vs in self._lists.items()}

	def __repr__(self):
		return f"{type(self).__name__}({list(self.items(multi=True))!r})"


_THIEU = object()


class Headers:
	"""Header của request: tên KHÔNG phân biệt hoa thường (werkzeug EnvironHeaders)."""

	def __init__(self, pairs=None):
		self._list = [(str(k), str(v)) for k, v in _pairs(pairs)]

	def get(self, key, default=None, type=None):  # noqa: A002
		k = str(key).lower()
		for n, v in self._list:
			if n.lower() == k:
				if type is not None:
					try:
						return type(v)
					except (ValueError, TypeError):
						return default
				return v
		return default

	def getlist(self, key):
		k = str(key).lower()
		return [v for n, v in self._list if n.lower() == k]

	def __getitem__(self, key):
		v = self.get(key, _THIEU)
		if v is _THIEU:
			raise BadRequestKeyError(key)
		return v

	def __contains__(self, key):
		return self.get(key, _THIEU) is not _THIEU

	def __iter__(self):
		return iter(self._list)

	def __len__(self):
		return len(self._list)

	def keys(self):
		return (n for n, _v in self._list)

	def values(self):
		return (v for _n, v in self._list)

	def items(self):
		return iter(self._list)

	def __repr__(self):
		return f"Headers({self._list!r})"


class FileStorage:
	"""Một tệp tải lên (werkzeug.datastructures.FileStorage). `stream` đứng ở đầu tệp; đọc xong là hết — lượt
	.read() thứ hai trả b"" cho tới khi seek(0), y như trên site thật."""

	def __init__(self, stream=None, filename=None, name=None, content_type=None, content_length=None, headers=None):
		self.name = name
		self.stream = stream if stream is not None else io.BytesIO()
		self.filename = filename
		self.headers = headers if headers is not None else Headers()
		if content_type is not None and "Content-Type" not in self.headers:
			self.headers._list.append(("Content-Type", content_type))
		if content_length is not None and "Content-Length" not in self.headers:
			self.headers._list.append(("Content-Length", str(content_length)))

	@property
	def content_type(self):
		return self.headers.get("Content-Type")

	@property
	def content_length(self):
		"""Như werkzeug: lấy từ header Content-Length CỦA PHẦN — trình duyệt không gửi, nên thường là 0
		(đừng dùng để đo cỡ tệp: đo len(stream.read()))."""
		try:
			return max(0, int(self.headers.get("Content-Length") or 0))
		except ValueError:
			return 0

	@property
	def mimetype(self):
		return parse_options_header(self.content_type)[0].lower()

	@property
	def mimetype_params(self):
		return parse_options_header(self.content_type)[1]

	def close(self):
		try:
			self.stream.close()
		except Exception:  # noqa: BLE001
			pass

	def __bool__(self):
		return bool(self.filename)

	def __getattr__(self, name):
		if name == "stream":  # chưa dựng xong (copy / pickle): đừng tự gọi lại chính mình
			raise AttributeError(name)
		return getattr(self.stream, name)

	def __iter__(self):
		return iter(self.stream)

	def __repr__(self):
		return f"<FileStorage: {self.filename!r} ({self.content_type!r})>"


# ─── Header có tham số, cookie ─────────────────────────────────────────────
_THAM_SO = re.compile(r""";\s*([\w!#$%&'*+\-.^`|~]+)\s*=\s*("(?:[^"\\]|\\.)*"|[^;]*)""")


def parse_options_header(value):
	"""'multipart/form-data; boundary=x' → ("multipart/form-data", {"boundary": "x"}) như werkzeug.http.

	Giá trị trong ngoặc kép: bỏ ngoặc, gỡ \\\\ và \\" (kiểu header HTTP) và %22 (kiểu FormData của trình duyệt).
	key*=utf-8''%C3%A1 (RFC 5987) → key, giải phần trăm theo bảng mã ghi kèm."""
	if not value:
		return "", {}
	main, _sep, rest = str(value).partition(";")
	opts = {}
	for m in _THAM_SO.finditer(";" + rest):
		k, v = m.group(1).lower(), m.group(2).strip()
		if k.endswith("*"):
			k = k[:-1]
			cs, sep, enc = v.partition("''")
			if sep and cs.lower() in ("ascii", "us-ascii", "utf-8", "iso-8859-1"):
				v = urllib.parse.unquote(enc, encoding=cs, errors="replace")
		if len(v) >= 2 and v[0] == v[-1] == '"':
			v = v[1:-1].replace("\\\\", "\\").replace('\\"', '"').replace("%22", '"')
		opts[k] = v
	return main.strip(), opts


def _parse_cookie(header):
	out = []
	for item in (header or "").split(";"):
		k, sep, v = item.strip().partition("=")
		k, v = k.strip(), v.strip()
		if not sep or not k:
			continue
		if len(v) >= 2 and v[0] == v[-1] == '"':
			v = v[1:-1]
		out.append((k, v))
	return out


# ─── multipart/form-data ───────────────────────────────────────────────────
def _trong_ngoac(s):
	"""Tên ô / tên tệp trong Content-Disposition theo chuẩn HTML (FormData): giữ UTF-8, chỉ mã hoá " CR LF."""
	return str(s).replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")


def _noi_dung(content):
	if isinstance(content, str):
		return content.encode("utf-8")
	if isinstance(content, (bytes, bytearray, memoryview)):
		return bytes(content)
	if hasattr(content, "read"):
		data = content.read()
		return data.encode("utf-8") if isinstance(data, str) else bytes(data)
	raise TypeError(f"nội dung tệp phải là bytes / str / file-like, không phải {type(content).__name__}")


def encode_multipart(fields=None, files=None, boundary=None):
	"""Thân multipart/form-data như trình duyệt gửi FormData → (content_type, body: bytes).

	fields: {tên: giá trị} — giá trị None bỏ qua (như lib/api.js), list = lặp lại ô, còn lại str().
	files:  {tên ô: (tên tệp, nội dung[, content_type])} — nội dung bytes / str / file-like; list các bộ = nhiều tệp
	        cùng một ô. Thiếu content_type → đoán theo đuôi tệp, không đoán được thì application/octet-stream."""
	ds_o = [(k, str(v).encode("utf-8")) for k, v in _pairs(fields) if v is not None]
	ds_tep = []
	for k, spec in _pairs(files):
		if not isinstance(spec, tuple) or len(spec) not in (2, 3):
			raise TypeError(f"files[{k!r}] phải là (tên tệp, nội dung[, content_type])")
		ten, data = spec[0], _noi_dung(spec[1])
		ctype = (spec[2] if len(spec) == 3 else None) or mimetypes.guess_type(str(ten))[0] or "application/octet-stream"
		ds_tep.append((k, ten, data, ctype))
	noi_dung = [x[1] for x in ds_o] + [x[2] for x in ds_tep]

	def trung(bd):   # ranh giới không được xuất hiện trong nội dung
		return any(b"--" + bd.encode("ascii") in d for d in noi_dung)
	if boundary and trung(boundary):
		raise ValueError("boundary trùng với nội dung")
	while not boundary:
		thu = "----bcThuBoundary" + secrets.token_hex(12)
		boundary = None if trung(thu) else thu
	b = b"--" + boundary.encode("ascii")
	out = []
	for k, v in ds_o:
		out += [b, b'\r\nContent-Disposition: form-data; name="', _trong_ngoac(k).encode("utf-8"), b'"\r\n\r\n', v, b"\r\n"]
	for k, ten, data, ctype in ds_tep:
		out += [b, b'\r\nContent-Disposition: form-data; name="', _trong_ngoac(k).encode("utf-8"), b'"; filename="',
			_trong_ngoac(ten).encode("utf-8"), b'"\r\nContent-Type: ', str(ctype).encode("latin-1"), b"\r\n\r\n",
			data, b"\r\n"]
	out += [b, b"--\r\n"]
	return f"multipart/form-data; boundary={boundary}", b"".join(out)


def parse_multipart(body, boundary):
	"""Thân multipart/form-data → (ô thường [(tên, str)], tệp [(tên, FileStorage)]). Từng byte của tệp giữ nguyên.

	Phần có tham số filename (kể cả rỗng) là tệp, còn lại là ô thường (giải UTF-8). Sai dạng (thiếu ranh giới, thiếu
	dấu kết `--ranh-giới--`, phần không có dòng trống sau header) → ValueError."""
	if not boundary:
		raise ValueError("thiếu boundary")
	parts = (b"\r\n" + bytes(body)).split(b"\r\n--" + boundary.encode("latin-1"))
	fields, files, ket = [], [], False
	for part in parts[1:]:
		if part[:2] == b"--":
			ket = True
			break
		part = part.lstrip(b" \t")
		head, sep, content = part.partition(b"\r\n\r\n")
		if part[:2] != b"\r\n" or not sep:
			raise ValueError("phần multipart sai dạng")
		headers = Headers([(n.strip(), v.strip()) for n, _c, v in
			(line.partition(":") for line in head.decode("utf-8", "replace").split("\r\n") if line.strip())])
		_main, opts = parse_options_header(headers.get("Content-Disposition"))
		name = opts.get("name")
		if name is None:
			continue
		if "filename" in opts:
			files.append((name, FileStorage(io.BytesIO(content), filename=opts["filename"], name=name, headers=headers)))
		else:
			fields.append((name, content.decode("utf-8", "replace")))
	if not ket:
		raise ValueError("thân multipart bị cắt (thiếu dấu kết)")
	return fields, files


# ─── Request ───────────────────────────────────────────────────────────────
class Request:
	"""Request giả dựng từ đúng bốn thứ một request HTTP có: method, URL, header, thân."""

	scheme = "http"
	remote_addr = "127.0.0.1"

	def __init__(self, method="GET", url="/", headers=None, body=b""):
		self.method = str(method or "GET").upper()
		u = urllib.parse.urlsplit(url or "/")
		self.path = urllib.parse.unquote(u.path) or "/"
		self.query_string = u.query.encode("utf-8")
		self.full_path = f"{self.path}?{u.query}"   # werkzeug: luôn có dấu ?
		self.args = MultiDict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
		self.headers = headers if isinstance(headers, Headers) else Headers(headers)
		self._data = bytes(body or b"")
		self.content_type = self.headers.get("Content-Type")
		self.mimetype, self.mimetype_params = parse_options_header(self.content_type)
		self.mimetype = self.mimetype.lower()
		self.content_length = self.headers.get("Content-Length", type=int)
		self.cookies = MultiDict(_parse_cookie(self.headers.get("Cookie")))
		self.host = self.headers.get("Host", "localhost")
		self.referrer = self.headers.get("Referer")
		fields, files = [], []
		if self.mimetype == "multipart/form-data":
			try:
				fields, files = parse_multipart(self._data, self.mimetype_params.get("boundary"))
			except ValueError:   # werkzeug đọc form ở chế độ im lặng: thân sai dạng → form và files RỖNG, không báo lỗi
				fields, files = [], []
		elif self.mimetype in ("application/x-www-form-urlencoded", "application/x-url-encoded"):
			fields = urllib.parse.parse_qsl(self._data.decode("utf-8", "replace"), keep_blank_values=True)
		self.form, self.files = MultiDict(fields), MultiDict(files)

	@property
	def is_json(self):
		return self.mimetype == "application/json" or self.mimetype.endswith("+json")

	@property
	def data(self):
		return self._data

	def get_data(self, cache=True, as_text=False, parse_form_data=False):
		"""Thân thô. Frappe thật gọi get_data() TRƯỚC khi tách form (make_form_dict) nên thân multipart — kể cả tệp —
		vẫn đọc lại được ở đây."""
		return self._data.decode("utf-8", "replace") if as_text else self._data

	def __repr__(self):
		return f"<Request {self.method} {self.path!r}>"


class Response:
	"""werkzeug.wrappers.Response: thân là bytes / str; mimetype chữ thì kèm charset utf-8."""

	def __init__(self, response=b"", status=200, headers=None, mimetype=None):
		self.data, self.status_code, self.headers = _noi_dung(response), status, dict(headers or {})
		if mimetype and "Content-Type" not in self.headers:
			self.headers["Content-Type"] = f"{mimetype}; charset=utf-8" if mimetype.startswith("text/") else mimetype

	def set_etag(self, etag, weak=False):
		self.headers["ETag"] = f'{"W/" if weak else ""}"{etag}"'

	def make_conditional(self, request):
		"""Máy khách đang giữ đúng bản này (so yếu: nginx nén gzip thì đổi ETag thành W/"…") → 304, bỏ thân, cỡ và kiểu."""
		giu = [x.strip().removeprefix("W/") for x in (request.headers.get("If-None-Match") or "").split(",")]
		if request.method in ("GET", "HEAD") and self.headers.get("ETag", "-").removeprefix("W/") in giu:
			self.status_code, self.data = 304, b""
			self.headers.pop("Content-Type", None)
		return self


def encode_body(fields=None, files=None):
	"""Thân POST như trình duyệt gửi → (content_type, body: bytes): có `files` (kể cả {}) → multipart như FormData,
	không thì urlencoded như URLSearchParams của lib/api.js (giá trị None bỏ qua, list = lặp lại ô)."""
	if files is not None:
		return encode_multipart(fields, files)
	qs = urllib.parse.urlencode([(k, v) for k, v in _pairs(fields) if v is not None])
	return "application/x-www-form-urlencoded", qs.encode("utf-8")


def build_request(method="POST", path="/", fields=None, files=None, headers=None, cookies=None):
	"""Request như trình duyệt gửi: GET / HEAD → ô vào query (không có thân); còn lại → thân của encode_body."""
	method = str(method or "POST").upper()
	hs = list(_pairs(headers))
	url, body = path or "/", b""
	if method in ("GET", "HEAD"):
		if files:
			raise ValueError(f"request {method} không mang tệp")
		qs = urllib.parse.urlencode([(k, v) for k, v in _pairs(fields) if v is not None])
		url += (("&" if "?" in url else "?") + qs) if qs else ""
	else:
		ctype, body = encode_body(fields, files)
		hs.append(("Content-Type", ctype))
	if cookies:
		hs.append(("Cookie", "; ".join(f"{k}={v}" for k, v in _pairs(cookies))))
	if method not in ("GET", "HEAD"):
		hs.append(("Content-Length", str(len(body))))
	return Request(method, url, hs, body)

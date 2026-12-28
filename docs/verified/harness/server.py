"""Server thử SPA /bc: trang dựng từ CHÍNH www/bc.html, /bc-assets/<phiên bản>/* → renderer thật của app khai ở hooks.py
(bc.asset_renderer), /assets/bc/bc/* → public/ như nginx, POST /api/method/<dotted> → gọi hàm Python thật của bc trên
Frappe giả + MariaDB.

python3 server.py <port>   (BC_APP_ROOT đổi được gốc app để thử phá; BC_UI_USER=Administrator → vai quản trị;
                            BC_TEST_TX=1 → chế độ giao dịch thật của frappe.db, xem serve();
                            BC_OLD_APP=<gốc bản cũ> → tab mở TRƯỚC lần cập nhật: trang, shell, lib/, components/ là bản cũ,
                            tệp của các màn là bản mới; BC_OLD_PUBLIC=<bc/public/bc bản cũ> → chỉ lib/ và components/ là
                            bản cũ, trang và shell vẫn mới. Xem _tep_cu();
                            BC_UI_3D=1 → /bc_xuong là trang xưởng 3D thật, không đặt thì là một trang rỗng cho nhẹ;
                            BC_UI_KHONG_MAP=1 → trình duyệt không hiểu import map, như Safari dưới 16.4)

Mỗi lời gọi API là một request như trên site thật (frappe/app.py: application, sync_database):
- thân urlencoded (lib/api.js) → tham số của hàm, như trước giờ; thân multipart/form-data (FormData) → ô thường là
  tham số, tệp nằm ở frappe.request.files. Trong lúc hàm chạy frappe.request / frappe.form_dict có thật, xong thì xoá;
- hết request: hàm chạy xong → frappe.db.commit(), lỗi bất kỳ → frappe.db.rollback(). Chế độ mặc định (autocommit) thì
  hai lời gọi đó không đổi dữ liệu, chỉ khiến hàm chờ của frappe.db.after_commit chạy / bị bỏ đúng lúc;
- chế độ giao dịch: đầu mỗi request đóng kết nối (_ket_noi_moi) — site thật mở kết nối mới cho từng request;
- thân lớn hơn MAX_BODY → 413, không đọc thân.

Bộ thử chạy cùng tiến trình: srv = server.start() (luồng nền, cổng tự chọn) → server.post(srv.url + "/api/method/…",
fields, files) → srv.stop(). Server và bộ thử dùng CHUNG frappe.db: mỗi request kết thúc bằng commit / rollback trên
chính kết nối đó; ở chế độ giao dịch, việc bộ thử ghi mà chưa commit() bị bỏ khi request kế tiếp bắt đầu.
"""
from __future__ import annotations

import importlib
import inspect
import json
import os
import re
import sys
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from paths import BC_ROOT as ROOT, app  # noqa: E402

sys.path.insert(0, ROOT)
sys.path.insert(1, app("sx"))      # bc.api.attp gọi helper sx thật
sys.path.insert(1, app("ketoan"))  # bc.api.cn gọi mt_debt của ketoan thật
sys.path.insert(1, app("vanchuyen"))  # bc.api.vc gọi lịch xe (nhat_ky_xe) của vanchuyen thật
sys.path.insert(1, app("ns"))  # bc.api.ns gọi cảnh báo (canh_bao.tinh) của ns thật
PUBLIC = os.path.join(ROOT, "bc", "public", "bc")

import frappe  # noqa: E402  (fake)
from frappe._werkzeug import HTTPException, Request, RequestEntityTooLarge, encode_body  # noqa: E402

# Thân request lớn hơn mức này → 413. Frappe thật: werkzeug chặn theo max_content_length = conf max_file_size, mặc định
# 25 MB với mọi đường dẫn khác /api/method/upload_file (frappe/app.py: init_request).
MAX_BODY = 40 * 1024 * 1024
XA_TOI_DA = 15  # giây: sau khi trả 413, chờ client gửi nốt thân lâu nhất chừng này


# Luật ô checkbox của Frappe v16 (frappe/public/scss/element/checkbox.scss), biến đã thay bằng giá trị trên trang www. Dấu tích ở đây là một ô vuông trắng.
O_CHECKBOX = """
input[type=checkbox] { position: relative; width: 14px !important; height: 14px; margin-right: 5px !important; background-repeat: no-repeat;
	background-position: center; border: 1px solid #999; box-sizing: border-box; border-radius: 4px; -webkit-appearance: none; appearance: none; }
@media (max-width: 991.98px) { input[type=checkbox] { width: 18px !important; height: 18px; } }
input[type=checkbox]:checked { background-color: #171717; background-image: linear-gradient(#fff, #fff), linear-gradient(#171717, #171717);
	background-size: 57%, 100%; box-shadow: none; border: none; }
input[type=checkbox]:focus { outline: none; box-shadow: 0 0 0 2px #c7c7c7; }
input[type=checkbox]:disabled { background-color: #f3f3f3; box-shadow: inset 0 1px 7px rgba(0, 0, 0, .1); border: .5px solid #ededed; pointer-events: none; }
input[type=checkbox]:disabled:checked { background-color: #7c7c7c; background-image: linear-gradient(#fff, #fff); background-size: 57%;
	box-shadow: inset 0 1px 3px rgba(0, 0, 0, .1); border: none; pointer-events: none; }
"""


def _doc(*phan) -> str:
	with open(os.path.join(*phan), encoding="utf-8") as f:
		return f.read()


def _tep_cu(rel):
	"""Tab mở TRƯỚC lần cập nhật đã nạp shell, lib/ và components/ nên giữ bản cũ của chúng mãi; chỉ tệp của màn nào chưa từng mở mới tải về, nên
	là bản MỚI. Trả nội dung cũ của tệp mà tab đó đang giữ, tệp khác thì None."""
	goc_app, public = os.environ.get("BC_OLD_APP"), os.environ.get("BC_OLD_PUBLIC")
	for goc, giu in ((goc_app and os.path.join(goc_app, "bc", "public", "bc"), ("shell.js", "shell.css", "lib/", "components/")), (public, ("lib/", "components/"))):
		if goc and rel.startswith(giu) and os.path.isfile(os.path.join(goc, rel)):
			with open(os.path.join(goc, rel), "rb") as f:
				return f.read()
	return None


def _gio() -> str:
	"""?v= của trang bản cũ, còn dùng import map: giờ mở trang."""
	return f"{time.strftime('%Y-%m-%dT%H-%M-%S')}.{time.time_ns() % 10 ** 9 // 1000:06d}"


def phien_ban() -> tuple:
	"""(asset_base, assetVersion) mà get_context của www/bc.py đưa cho trang. Trang của bản cũ thì mang phiên bản cũ."""
	if os.environ.get("BC_OLD_APP"):
		return "/bc-assets/ban-cu", _gio()
	try:
		from bc.asset_renderer import asset_base, asset_version
	except ImportError:  # BC_APP_ROOT trỏ bản còn dùng import map (chạy để thấy phép kiểm đỏ)
		return "/assets/bc/bc", _gio()
	return asset_base(), asset_version()


def jinja(s, **bien) -> str:
	"""Đủ cho hai trang của app: lời ghi, if … else … endif của một cờ quyền, vài biến. Còn sót gì của Jinja thì báo lỗi."""
	s = re.sub(r"{#.*?#}", "", s, flags=re.S)
	s = re.sub(r"{%\s*set bc_v[^%]*%}", "", s)
	s = re.sub(r"{%\s*if not no_access\s*%}(.*?){%\s*endif\s*%}", r"\1", s, flags=re.S)
	s = re.sub(r"{%\s*if (?:no_access|not authorized)\s*%}.*?{%\s*else\s*%}(.*?){%\s*endif\s*%}", r"\1", s, flags=re.S)
	s = re.sub(r"{{\s*(?:bc_v|v|frappe\.utils\.now\(\)[^}]*)\s*}}", _gio(), s)
	s = re.sub(r"{{\s*asset_base or '/assets/bc/bc'\s*}}", phien_ban()[0], s)
	con = [x for x in re.findall(r"{{.*?}}|{%.*?%}", s) if x not in bien]
	if con:
		raise ValueError(f"máy chủ thử chưa biết dựng {con}")
	for ten, gia_tri in bien.items():
		s = s.replace(ten, gia_tri)
	return s.replace('type="importmap"', 'type="importmap-khong-hieu"') if os.environ.get("BC_UI_KHONG_MAP") == "1" else s


def page_html() -> str:
	goc_app = os.environ.get("BC_OLD_APP") or ROOT
	src = _doc(goc_app, "bc", "www", "bc.html")
	head = re.search(r"{% block head_include %}(.*?){% endblock %}", src, re.S).group(1)
	body = re.search(r"{% block page_content %}(.*?){% endblock %}", src, re.S).group(1)
	bien = {"{{ bc_context | tojson }}": json.dumps(context(goc_app)), "{{ shell_build | tojson }}": json.dumps(shell_build(goc_app))}

	# Trang thật kế thừa templates/web.html của Frappe: website.bundle.css (dựng từ Bootstrap 4.6.2) đứng trước CSS của bc, nội dung nằm trong
	# các lớp bọc dưới đây. Các luật của nó đổi được cách trang chạy: [hidden] thắng mọi CSS thiếu !important (phần tử mang thuộc tính hidden
	# không hiện lên được); body cao đúng màn hình và là khung flex (khung nào là con trực tiếp của body thì tự cuộn thay cho trang); chữ giãn
	# thêm 2% nên bề rộng chữ đo ở đây mới đúng bằng trang thật; ô checkbox có hình riêng, mà công tắc của bc cũng là một ô checkbox
	goc = ("<style>[hidden] { display: none !important; } html, body { height: 100%; } body { margin: 0; display: flex; flex-direction: column; letter-spacing: .02em; }"
		f"{O_CHECKBOX}</style>")
	khung = '<div><div class="page-content-wrapper"><main class=""><div class="page_content">{}</div></main></div></div>'
	head, body = jinja(head, **bien), khung.replace("{}", jinja(body, **bien))
	return f"<!doctype html><html><head><meta charset='utf-8'>{goc}{head}</head><body>{body}</body></html>"


def shell_build(goc_app=None):
	return re.search(r'SHELL_BUILD = "([^"]+)"', _doc(goc_app or ROOT, "bc", "www", "bc.py")).group(1)


def context(goc_app=None):
	from bc.api.common import build_context_meta
	c = build_context_meta()
	c.update({"user": frappe.session.user, "fullName": "Lãnh đạo thử", "isSysManager": "System Manager" in frappe.get_roles(),
		"assetVersion": phien_ban()[1], "csrfToken": "x", "shellBuild": shell_build(goc_app)})
	return c


CALLS: list = []


def _ket_noi_moi():
	"""Đầu request, chế độ giao dịch: site thật mở kết nối MỚI cho từng request (init_request → frappe.connect;
	frappe.destroy đóng khi xong) nên request không thấy việc chưa commit của kết nối nào khác, không kẹt ảnh chụp
	của giao dịch cũ. Bộ giả dùng chung một kết nối với bộ thử cùng tiến trình → đóng nó: việc bộ thử ghi mà chưa
	commit() bị bỏ (như rớt kết nối), hàm chờ của nó cũng vậy. Chế độ mặc định: không làm gì."""
	if frappe.db.transactional:
		frappe.db.close()


class H(BaseHTTPRequestHandler):
	timeout = 2  # một luồng: kết nối trình duyệt mở sẵn rồi để không chẳng được giữ máy chủ mãi

	def log_message(self, *a):
		pass

	def _send(self, code, body, ctype="application/json", headers=None):
		b = body.encode() if isinstance(body, str) else body
		self.send_response(code)
		if ctype:
			self.send_header("Content-Type", ctype)
		self.send_header("Content-Length", str(len(b)))
		for k, v in (headers or {}).items():
			self.send_header(k, v)
		self.end_headers()
		self.wfile.write(b)

	def _tep_co_phien_ban(self, path):
		"""/bc-assets/<phiên bản>/<tệp>: như website/path_resolver.py của Frappe v16, hỏi lần lượt các renderer khai ở hooks.py."""
		frappe.set_request(Request(self.command, self.path, self.headers.items()))
		try:
			for ten in frappe.get_hooks("page_renderer"):
				r = frappe.get_attr(ten)(path)
				if r.can_render():
					tl = r.render()
					cu = _tep_cu(path.split("/", 3)[-1]) if tl.status_code == 200 else None
					ctype = tl.headers.pop("Content-Type", None)
					return self._send(tl.status_code, tl.data if cu is None else cu, ctype, tl.headers)
		finally:
			frappe.clear_request()
		return self._send(404, "not found", "text/plain")

	def _trang(self, dung):
		"""Một trang www: request riêng, xong thì rollback (sync_database() của app.py: trang chỉ đọc)."""
		_ket_noi_moi()
		frappe.set_request(Request("GET", self.path, self.headers.items()))
		try:
			out = 200, dung(), "text/html; charset=utf-8"
		except Exception:
			out = 500, traceback.format_exc(), "text/plain"
		finally:
			try:
				frappe.db.rollback()
			finally:
				frappe.clear_request()
		return self._send(*out)

	def do_GET(self):
		path = urllib.parse.urlparse(self.path).path
		if path in ("/bc", "/"):
			return self._trang(page_html)
		if path.startswith("/bc-assets/"):
			return self._tep_co_phien_ban(path)
		if path.startswith("/assets/bc/bc/"):
			rel = path[len("/assets/bc/bc/"):]
			full = os.path.normpath(os.path.join(PUBLIC, rel))
			if not full.startswith(PUBLIC) or not os.path.isfile(full):
				return self._send(404, "not found", "text/plain")
			ctype = {"js": "text/javascript", "css": "text/css", "html": "text/html", "png": "image/png",
				"svg": "image/svg+xml"}.get(full.rsplit(".", 1)[-1], "application/octet-stream")
			with open(full, "rb") as f:
				tep = f.read()
			# nginx của bench cho trình duyệt giữ mọi thứ ở /assets một năm
			return self._send(200, _tep_cu(rel) or tep, ctype, {"Cache-Control": "max-age=31536000"})
		if path.startswith("/files/"):  # ảnh Item của Frappe — bộ thử trả PNG 1x1
			import base64
			return self._send(200, base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="), "image/png")
		if path == "/bc_xuong":
			if os.environ.get("BC_UI_3D") == "1":
				return self._trang(lambda: jinja(_doc(ROOT, "bc", "www", "bc_xuong.html")))
			return self._send(200, "<html><body>3d</body></html>", "text/html")
		return self._send(404, "not found", "text/plain")

	def _qua_lon(self, n):
		"""Thân vượt MAX_BODY: trả 413 NGAY theo Content-Length (trang lỗi HTML như werkzeug), không đọc thân vào bộ nhớ.
		Sau đó xả phần thân client còn đang gửi, có chặn giờ — đóng cổng lúc dữ liệu còn dở thì client nhận RST và mất
		luôn câu trả lời."""
		e = RequestEntityTooLarge()
		self.close_connection = True
		self._send(e.code, e.get_body(), "text/html; charset=utf-8")
		self.wfile.flush()
		han = time.monotonic() + XA_TOI_DA
		try:
			self.connection.settimeout(0.5)
			while n > 0 and time.monotonic() < han:
				d = self.rfile.read1(min(n, 1 << 16))
				if not d:
					break
				n -= len(d)
		except OSError:  # hết giờ chờ (client không gửi gì nữa) hoặc client đã cắt
			pass

	def do_POST(self):
		path = urllib.parse.urlparse(self.path).path
		if not path.startswith("/api/method/"):
			return self._send(404, "{}")
		dotted = path[len("/api/method/"):]
		n = int(self.headers.get("Content-Length") or 0)
		if n > MAX_BODY:
			return self._qua_lon(n)
		body = self.rfile.read(n)
		req = Request("POST", self.path, self.headers.items(), body)
		if req.mimetype == "multipart/form-data":  # FormData: ô thường → tham số; tệp CHỈ có ở frappe.request.files
			args = req.form.to_dict()
		else:
			raw = body.decode()
			args = {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
		CALLS.append((dotted, args))
		mod, fn = dotted.rsplit(".", 1)
		frappe.local.__dict__.pop("sx_nho", None)  # nhớ-theo-request của sx: mỗi request một bộ mới như site thật
		frappe.local.__dict__.pop("bc_nhap_lai", None)  # nhớ-theo-request của bc (phiếu nhập lại sau kiểm kê)
		_ket_noi_moi()
		frappe.set_request(req, cmd=dotted)
		try:
			try:
				if not dotted.startswith("bc.api."):
					raise frappe.PermissionError("Not allowed")
				ham = getattr(importlib.import_module(mod), fn)
				# Làm mới gửi refresh=1 cho mọi lời gọi: hàm không nhận thì Frappe thật tự bỏ (get_newargs). Tham số thừa khác vẫn hỏng, để lộ tên gõ sai.
				if "refresh" in args and "refresh" not in inspect.signature(ham).parameters:
					args = {k: v for k, v in args.items() if k != "refresh"}
				res = ham(**args)
				out = 200, json.dumps({"message": res}, default=str)
				frappe.db.commit()  # hết request, không lỗi: sync_database() của app.py commit lời gọi POST
			except Exception:
				frappe.db.rollback()  # lỗi bất kỳ (kể cả lúc dựng câu trả lời / lúc commit): application() rollback
				raise
		except frappe.PermissionError as e:
			out = 403, json.dumps({"exc_type": "PermissionError",
				"_server_messages": json.dumps([json.dumps({"message": str(e)})])})
		except frappe.ValidationError as e:
			out = 417, json.dumps({"exc_type": "ValidationError",
				"_server_messages": json.dumps([json.dumps({"message": str(e)})])})
		except HTTPException as e:  # vd frappe.request.files["thiếu"]: Frappe thật trả thẳng trang lỗi HTML của werkzeug
			out = e.code, e.get_body(), "text/html; charset=utf-8"
		except Exception as e:
			traceback.print_exc()
			out = 500, json.dumps({"exc_type": type(e).__name__, "exception": f"{type(e).__name__}: {e}"})
		finally:
			frappe.clear_request()
		return self._send(*out)


def serve(port=0):
	"""BC_TEST_TX=1 → bật chế độ giao dịch của frappe.db cho tiến trình server (kết nối không autocommit): mỗi request
	một giao dịch thật, xong thì COMMIT, lỗi thì ROLLBACK như site thật. Không đặt biến thì giữ chế độ đang có."""
	if os.environ.get("BC_TEST_TX") == "1":
		frappe.db.transactional = True
	srv = HTTPServer(("127.0.0.1", port), H)  # 1 luồng: pymysql conn không thread-safe
	return srv


def start(port=0):
	"""serve() chạy ở luồng nền, cho bộ thử gọi HTTP ngay trong tiến trình của mình → srv; srv.url là địa chỉ gốc
	("http://127.0.0.1:<cổng>"), srv.stop() dừng hẳn. Đừng đụng frappe.db ở luồng chính khi một request còn đang chạy."""
	import threading
	srv = serve(port)
	srv.url = f"http://127.0.0.1:{srv.server_address[1]}"
	luong = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)

	def stop():
		srv.shutdown()
		srv.server_close()
		luong.join(5)
	srv.stop = stop
	luong.start()
	return srv


def post(url, fields=None, files=None, headers=None, timeout=60):
	"""POST như trình duyệt, cho bộ thử → (mã HTTP, thân): thân là JSON thì đã json.loads, không thì để nguyên chuỗi.
	Không có `files` → urlencoded như lib/api.js; có `files` (kể cả {}) → multipart như FormData, với
	files = {tên ô: (tên tệp, nội dung bytes / str[, content_type])}. Mã 4xx / 5xx không ném lỗi. Nối thẳng, không qua
	proxy nào."""
	import http.client
	u = urllib.parse.urlsplit(url)
	ctype, body = encode_body(fields, files)
	con = http.client.HTTPConnection(u.hostname, u.port, timeout=timeout)
	try:
		con.request("POST", (u.path or "/") + (f"?{u.query}" if u.query else ""), body,
			{"Content-Type": ctype, **(headers or {})})
		r = con.getresponse()
		text = r.read().decode("utf-8", "replace")
	finally:
		con.close()
	try:
		return r.status, json.loads(text)
	except ValueError:
		return r.status, text


if __name__ == "__main__":
	port = int(sys.argv[1]) if len(sys.argv) > 1 else 8124
	frappe.session.user = os.environ.get("BC_UI_USER") or frappe.session.user  # BC_UI_USER=Administrator: chạy vai quản trị
	srv = serve(port)
	print(f"http://127.0.0.1:{srv.server_address[1]}/bc", flush=True)
	srv.serve_forever()

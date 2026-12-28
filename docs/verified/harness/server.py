"""Server thử SPA /bc: trang dựng từ CHÍNH www/bc.html (import map thật), /assets/bc/bc/* → public/,
POST /api/method/<dotted> → gọi hàm Python thật của bc trên Frappe giả + MariaDB.

python3 server.py <port>   (BC_APP_ROOT đổi được gốc app để thử phá; BC_UI_USER=Administrator → vai quản trị;
                            BC_TEST_TX=1 → chế độ giao dịch thật của frappe.db, xem serve())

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

V = "test-v1"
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


def page_html() -> str:
	src = open(os.path.join(ROOT, "bc", "www", "bc.html"), encoding="utf-8").read()
	head = re.search(r"{% block head_include %}(.*?){% endblock %}", src, re.S).group(1)
	body = re.search(r"{% block page_content %}(.*?){% endblock %}", src, re.S).group(1)

	def jinja(s):
		s = re.sub(r"{%\s*set bc_v[^%]*%}", "", s)
		s = re.sub(r"{%\s*if not no_access\s*%}(.*?){%\s*endif\s*%}", r"\1", s, flags=re.S)
		s = re.sub(r"{%\s*if no_access\s*%}.*?{%\s*else\s*%}(.*?){%\s*endif\s*%}", r"\1", s, flags=re.S)
		s = s.replace("{{ bc_v }}", V)
		s = re.sub(r"{{\s*frappe\.utils\.now\(\)[^}]*}}", V, s)
		ctx = json.dumps(context())
		s = s.replace("{{ bc_context | tojson }}", ctx)
		s = s.replace("{{ shell_build | tojson }}", json.dumps(shell_build()))
		return s

	# Trang thật kế thừa templates/web.html của Frappe: website.bundle.css (dựng từ Bootstrap 4.6.2) đứng trước CSS của bc, nội dung nằm trong
	# các lớp bọc dưới đây. Các luật của nó đổi được cách trang chạy: [hidden] thắng mọi CSS thiếu !important (phần tử mang thuộc tính hidden
	# không hiện lên được); body cao đúng màn hình và là khung flex (khung nào là con trực tiếp của body thì tự cuộn thay cho trang); chữ giãn
	# thêm 2% nên bề rộng chữ đo ở đây mới đúng bằng trang thật; ô checkbox có hình riêng, mà công tắc của bc cũng là một ô checkbox
	goc = ("<style>[hidden] { display: none !important; } html, body { height: 100%; } body { margin: 0; display: flex; flex-direction: column; letter-spacing: .02em; }"
		f"{O_CHECKBOX}</style>")
	khung = '<div><div class="page-content-wrapper"><main class=""><div class="page_content">{}</div></main></div></div>'
	return f"<!doctype html><html><head><meta charset='utf-8'>{goc}{jinja(head)}</head><body>{khung.format(jinja(body))}</body></html>"


def shell_build():
	src = open(os.path.join(ROOT, "bc", "www", "bc.py"), encoding="utf-8").read()
	return re.search(r'SHELL_BUILD = "([^"]+)"', src).group(1)


def context():
	from bc.api.common import build_context_meta
	c = build_context_meta()
	c.update({"user": frappe.session.user, "fullName": "Lãnh đạo thử", "isSysManager": "System Manager" in frappe.get_roles(),
		"assetVersion": V, "csrfToken": "x", "shellBuild": shell_build()})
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
	def log_message(self, *a):
		pass

	def _send(self, code, body, ctype="application/json"):
		b = body.encode() if isinstance(body, str) else body
		self.send_response(code)
		self.send_header("Content-Type", ctype)
		self.send_header("Content-Length", str(len(b)))
		self.end_headers()
		self.wfile.write(b)

	def do_GET(self):
		path = urllib.parse.urlparse(self.path).path
		if path in ("/bc", "/"):
			_ket_noi_moi()
			frappe.set_request(Request("GET", self.path, self.headers.items()))
			try:
				out = 200, page_html(), "text/html; charset=utf-8"
			except Exception:
				out = 500, traceback.format_exc(), "text/plain"
			finally:
				try:
					frappe.db.rollback()  # hết request GET: sync_database() của app.py rollback (trang chỉ đọc)
				finally:
					frappe.clear_request()
			return self._send(*out)
		if path.startswith("/assets/bc/bc/"):
			rel = path[len("/assets/bc/bc/"):]
			full = os.path.normpath(os.path.join(PUBLIC, rel))
			if not full.startswith(PUBLIC) or not os.path.isfile(full):
				return self._send(404, "not found", "text/plain")
			# Mô phỏng tab mở TRƯỚC deploy: lib/ và components/ (import map ?v= cũ) vẫn là bản cũ trong module map của tab.
			old = os.environ.get("BC_OLD_PUBLIC")
			if old and rel.startswith(("lib/", "components/")) and os.path.isfile(os.path.join(old, rel)):
				full = os.path.join(old, rel)
			ctype = {"js": "text/javascript", "css": "text/css", "html": "text/html", "png": "image/png",
				"svg": "image/svg+xml"}.get(full.rsplit(".", 1)[-1], "application/octet-stream")
			return self._send(200, open(full, "rb").read(), ctype)
		if path.startswith("/files/"):  # ảnh Item của Frappe — bộ thử trả PNG 1x1
			import base64
			return self._send(200, base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="), "image/png")
		if path.startswith("/bc_xuong"):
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

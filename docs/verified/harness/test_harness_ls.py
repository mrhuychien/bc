"""Bộ thử giả tự soát — phần phục vụ nạp tệp lịch sử bán hàng: frappe.request có tệp tải lên, giao dịch thật,
frappe.db.after_commit, server.py đọc multipart và kết thúc request như site thật.

Soát CHÍNH bộ giả (frappe/ + server.py), không soát code của app. Lời gọi HTTP đi vào một module dùng-xong-bỏ gắn thẳng
vào sys.modules dưới tên bc.api._thu_harness_ls (không thêm gì vào app); server chạy ngay trong tiến trình này
(server.start()), riêng mục J chạy một tiến trình server riêng với BC_TEST_TX=1 (`… test_harness_ls.py serve`). Bảng
thử tự tạo (InnoDB), mọi tên và số đều bịa. Không lượt nào ra mạng: chỉ nối 127.0.0.1 tới server của chính bộ thử.

Chạy: BC_TEST_DB=bc_test_harness_ls python3 -B test_harness_ls.py
"""
import contextlib
import hashlib
import http.client
import io
import json
import os
import random
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import types

os.environ.setdefault("BC_TEST_DB", "bc_test_harness_ls")  # DB riêng: bộ này bật chế độ giao dịch, tự tạo bảng

from seed import Check, bc_settings, reset, single  # noqa: E402

import pymysql  # noqa: E402

import frappe  # noqa: E402  (giả)
import server  # noqa: E402
from frappe import _werkzeug  # noqa: E402
from paths import DB, SOCK  # noqa: E402

TEN_MOD = "bc.api._thu_harness_ls"
BANG = "tabThu Harness LS"             # bảng riêng của bộ thử — không phải DocType nào
NHO = ["BC Settings", "BC Tet Date"]   # schema tối thiểu, đủ cho trang /bc
MB = 1024 * 1024
SAU: list = []                         # hàm after_commit của các lời gọi HTTP ghi tên dòng vào đây
c = Check()
KHAC = None                            # kết nối THỨ HAI (autocommit): chỉ thấy thứ đã commit, như một tiến trình khác
CONG = 0                               # cổng của server chạy cùng tiến trình


# ─── Module dùng-xong-bỏ: bc.api._thu_harness_ls ───────────────────────────
def echo(a=None, b=None):
	r = frappe.request
	return {"a": a, "b": b, "method": r.method, "path": r.path, "mimetype": r.mimetype, "args": r.args.to_dict(),
		"form": r.form.to_dict(), "form_dict": dict(frappe.form_dict), "tep": sorted(r.files),
		"cookie": r.cookies.get("bc_key"), "csrf": frappe.get_request_header("X-Frappe-CSRF-Token"),
		"local": frappe.local.request is r and frappe.local.form_dict is frappe.form_dict}


def nhan_tep(ghi_chu=None):
	"""Đọc tệp như code nạp thật sẽ đọc: frappe.request.files["file"]."""
	f = frappe.request.files["file"]
	data = f.stream.read()
	return {"ten": f.filename, "co": len(data), "sha256": sha(data), "ghi_chu": ghi_chu, "doc_lai": len(f.read()),
		"ctype": f.content_type, "co_ten": bool(f), "form_dict": dict(frappe.form_dict),
		"form": frappe.request.form.to_dict(),
		"cac_tep": [[k, x.filename] for k, x in frappe.request.files.items(multi=True)],
		"than_tho": len(frappe.request.get_data())}


def ghi(ten, loi=None, log=None):
	"""Ghi một dòng + đăng ký một hàm after_commit, rồi (tuỳ `loi`) hỏng theo từng kiểu."""
	frappe.db.sql(f"INSERT INTO `{BANG}` (name) VALUES (%s)", (ten,))
	frappe.db.after_commit.add(lambda: SAU.append(ten))
	if log:
		frappe.log_error("Lỗi thử (bịa)", f"chi tiết {ten}", defer_insert=(log == "hoan"))
	if loi == "validation":
		frappe.throw("Tệp thử không hợp lệ")
	if loi == "quyen":
		raise frappe.PermissionError("Không có quyền (thử)")
	if loi == "loi":
		raise RuntimeError("hỏng giữa chừng (thử)")
	if loi == "thieu_tep":
		frappe.request.files["file"]  # request không có tệp
	if loi == "truncate":
		frappe.db.sql(f"TRUNCATE TABLE `{BANG}`")  # đã ghi rồi mới TRUNCATE: chế độ giao dịch chặn (ImplicitCommitError)
	if loi == "json":
		vong = []
		vong.append(vong)
		return vong  # hàm chạy xong, tới lúc dựng câu trả lời JSON mới hỏng
	return {"da_ghi": ten}


def ghi_nhieu(so):
	"""Ghi `so` dòng, mỗi dòng một câu INSERT — kiểu nạp KHÔNG gom lệnh."""
	for i in range(int(so)):
		frappe.db.sql(f"INSERT INTO `{BANG}` (name) VALUES (%s)", (f"nhieu-{so}-{i}",))
	return int(so)


def dem():
	return frappe.db.sql(f"SELECT COUNT(*) FROM `{BANG}`")[0][0]


def che_do():
	frappe.db.sql("SELECT 1")
	return {"transactional": frappe.db.transactional, "autocommit": bool(frappe.db.conn.get_autocommit()),
		"sau": list(SAU)}


def cai_mod():
	m = types.ModuleType(TEN_MOD)
	m.echo, m.nhan_tep, m.ghi, m.ghi_nhieu, m.dem, m.che_do = echo, nhan_tep, ghi, ghi_nhieu, dem, che_do
	sys.modules[TEN_MOD] = m


def phuc_vu():
	"""`python3 -B test_harness_ls.py serve`: server.py thật + module dùng-xong-bỏ, cổng tự chọn; in địa chỉ rồi chạy
	tới khi bị dừng. Có BC_TEST_TX=1 trong môi trường thì server.serve() bật chế độ giao dịch."""
	cai_mod()
	srv = server.serve(0)
	print(f"http://127.0.0.1:{srv.server_address[1]}", flush=True)
	srv.serve_forever()


# ─── Trợ giúp ──────────────────────────────────────────────────────────────
def sha(b):
	return hashlib.sha256(b).hexdigest()


def ksql(q, args=None):
	cur = KHAC.cursor()
	cur.execute(q, args)
	return cur.fetchall()


def ten_khac():
	"""Tên các dòng của bảng thử mà kết nối thứ hai thấy (tức đã commit)."""
	return {r[0] for r in ksql(f"SELECT name FROM `{DB}`.`{BANG}`")}


def ten_minh():
	"""… mà chính frappe.db thấy (cả thứ còn nằm trong giao dịch dở)."""
	return {r[0] for r in frappe.db.sql(f"SELECT name FROM `{BANG}`")}


def them(ten):
	frappe.db.sql(f"INSERT INTO `{BANG}` (name) VALUES (%s)", (ten,))


def tao_bang():
	frappe.db.sql(f"CREATE TABLE IF NOT EXISTS `{BANG}` (name VARCHAR(140) PRIMARY KEY) ENGINE=InnoDB "
		"DEFAULT CHARSET=utf8mb4")


def khoa_duoc(q):
	"""Kết nối thứ hai có lấy được khoá / sửa được cấu trúc không (False = đang bị một giao dịch khác giữ)."""
	try:
		ksql(q)
		return True
	except pymysql.err.OperationalError as e:
		if e.args[0] in (1205, 3572):  # Lock wait timeout / NOWAIT
			return False
		raise


def voi_han(giay, fn):
	"""Chạy fn có đồng hồ canh → None nếu xong, lỗi nếu hỏng / quá hạn (thay vì đứng chờ khoá metadata cả ngày)."""
	def het(*a):
		raise TimeoutError(f"quá {giay} giây")
	cu = signal.signal(signal.SIGALRM, het)
	signal.alarm(giay)
	try:
		fn()
		return None
	except Exception as e:  # noqa: BLE001
		return e
	finally:
		signal.alarm(0)
		signal.signal(signal.SIGALRM, cu)


def goi(method, path, body=None, headers=None):
	"""Request thô tới server cùng tiến trình → (mã, Content-Type, thân bytes)."""
	con = http.client.HTTPConnection("127.0.0.1", CONG, timeout=60)
	try:
		con.request(method, path, body, headers or {})
		r = con.getresponse()
		return r.status, r.getheader("Content-Type"), r.read()
	finally:
		con.close()


def khai_lon(n):
	"""Khai Content-Length = n nhưng KHÔNG gửi byte thân nào → (mã, thân); (None, lỗi) nếu server ngồi chờ thân."""
	s = socket.create_connection(("127.0.0.1", CONG), timeout=10)
	try:
		s.sendall((f"POST /api/method/{TEN_MOD}.echo HTTP/1.1\r\nHost: 127.0.0.1\r\n"
			f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {n}\r\n\r\n").encode())
		r = http.client.HTTPResponse(s, method="POST")
		r.begin()
		return r.status, r.read().decode("utf-8", "replace")
	except OSError as e:
		return None, repr(e)
	finally:
		s.close()


def nem(fn, loai=Exception):
	try:
		fn()
	except loai as e:
		return e
	return None


def loi_json(exc_type, message):
	"""Thân lỗi 403 / 417 đúng dạng server.py trả từ trước tới giờ (lib/api.js đọc _server_messages)."""
	return {"exc_type": exc_type, "_server_messages": json.dumps([json.dumps({"message": message})])}


# ─── A ─────────────────────────────────────────────────────────────────────
def muc_a():
	print("A. Chế độ mặc định: y như trước")
	reset(only=NHO)
	c("frappe.request mặc định None, frappe.form_dict là _dict rỗng",
		frappe.request is None and frappe.form_dict == {} and isinstance(frappe.form_dict, frappe._dict))
	c("frappe.db.transactional mặc định False; reset() để frappe.db.conn = None",
		frappe.db.transactional is False and frappe.db.conn is None)
	tao_bang()
	c("truy vấn đầu tự mở kết nối autocommit", frappe.db.conn is not None and frappe.db.conn.get_autocommit() is True)
	them("a-1")
	c("ghi xong là bền ngay: kết nối thứ hai thấy khi chưa commit gì", ten_khac() == {"a-1"}, ten_khac())
	n0, r0 = frappe.db.commits, frappe.db.rollbacks
	frappe.db.commit()
	c("commit() chỉ đếm: commits tăng đúng 1", frappe.db.commits == n0 + 1, frappe.db.commits - n0)
	them("a-2")
	frappe.db.rollback()
	c("rollback() không hoàn tác gì, không đụng commits", ten_khac() == {"a-1", "a-2"} and ten_minh() == {"a-1", "a-2"}
		and frappe.db.commits == n0 + 1 and frappe.db.rollbacks == r0 + 1, (ten_khac(), frappe.db.commits - n0))
	frappe.db.savepoint("sp_thu")
	frappe.db.rollback(save_point="sp_thu")
	frappe.db.release_savepoint("sp_thu")
	c("savepoint / rollback(save_point=…) / release_savepoint: không làm gì, không lỗi", ten_khac() == {"a-1", "a-2"}
		and frappe.db.rollbacks == r0 + 1)

	# Hai cách các bộ thử có sẵn tự làm giao dịch thật vẫn phải chạy.
	dem_goi = []
	frappe.db.commit = lambda *a, **k: dem_goi.append("commit")
	frappe.db.rollback = lambda *a, **k: dem_goi.append("rollback")
	frappe.db.commit()
	frappe.db.rollback()
	del frappe.db.commit, frappe.db.rollback
	c("gán đè frappe.db.commit / rollback trên thể hiện (test_ai_pipeline, test_ai_review) vẫn được; xoá là về hàm gốc",
		dem_goi == ["commit", "rollback"] and frappe.db.commit.__func__ is type(frappe.db).commit, dem_goi)
	frappe.db.conn.autocommit(False)
	them("a-3")
	frappe.db.conn.rollback()
	con = ten_minh()
	frappe.db.conn.autocommit(True)
	c("tự tắt autocommit trên frappe.db.conn (test_ai_pipeline): rollback của kết nối là thật", con == {"a-1", "a-2"}, con)
	giu = frappe.db.conn
	frappe.db.conn = None
	c("frappe.db.conn = None chỉ thả kết nối như trước giờ (không tự đóng: ai còn giữ tham chiếu vẫn dùng được)",
		frappe.db.conn is None and giu.open and giu.cursor().execute("SELECT 1") == 1)
	giu.close()
	c("… truy vấn tiếp: tự nối lại, vẫn autocommit",
		ten_minh() == {"a-1", "a-2"} and frappe.db.conn.get_autocommit() is True and frappe.db.transactional is False)

	del frappe.LOGGED[:]
	frappe.log_error("Tiêu đề thử", "nội dung thử")
	frappe.db.rollback()
	c("log_error ghi vào frappe.LOGGED như cũ; rollback() ở chế độ mặc định không gỡ dòng nào",
		frappe.LOGGED == [(("Tiêu đề thử", "nội dung thử"), {})], frappe.LOGGED)
	frappe.db.MAX_WRITES_PER_TRANSACTION = 1
	try:
		e = nem(lambda: (them("a-4"), them("a-5")))
	finally:
		del frappe.db.MAX_WRITES_PER_TRANSACTION
	c("hạn mức câu lệnh ghi của v16 KHÔNG áp ở chế độ mặc định (không có giao dịch): không đếm, không chặn",
		e is None and frappe.db.transaction_writes == 0 and {"a-4", "a-5"} <= ten_khac(), e)
	e = nem(lambda: (them("a-6"), frappe.db.sql(f"ALTER TABLE `{BANG}` COMMENT = 'a'"), them("a-7"),
		frappe.db.sql(f"DROP TABLE IF EXISTS `{BANG} Phu`")))
	c("… lớp chặn DDL sau khi ghi (ImplicitCommitError) cũng không áp: seed kiểu drop_column / drop_doctype chạy như cũ",
		e is None and {"a-6", "a-7"} <= ten_khac(), e)
	n0 = frappe.db.commits
	frappe.db.sql_ddl(f"ALTER TABLE `{BANG}` COMMENT = 'b'")
	c("frappe.db.sql_ddl ở chế độ mặc định: commit() (đếm) rồi chạy câu lệnh", frappe.db.commits == n0 + 1)

	single("BC Settings", cache_ttl=0)
	frappe.db.get_singles_dict("BC Settings", for_update=True)
	c("khoá FOR UPDATE nhả ngay sau câu lệnh (autocommit) — muốn thử khoá phải bật chế độ giao dịch",
		khoa_duoc(f"SELECT field FROM `{DB}`.`tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE NOWAIT"))


# ─── B ─────────────────────────────────────────────────────────────────────
def muc_b():
	print("\nB. Hàm chờ frappe.db.after_commit … (chế độ mặc định)")
	ds = []
	frappe.db.after_commit.add(lambda: ds.append("sau-1"))
	frappe.db.before_commit.add(lambda: ds.append("truoc"))
	frappe.db.after_commit.add(lambda: ds.append("sau-2"))
	c("add() chưa chạy gì", ds == [] and len(frappe.db.after_commit) == 2 and bool(frappe.db.after_commit))
	frappe.db.commit()
	c("commit(): before_commit trước, rồi after_commit theo thứ tự thêm", ds == ["truoc", "sau-1", "sau-2"], ds)
	frappe.db.commit()
	c("commit() lần nữa không chạy lại: mỗi hàm đúng một lần", ds == ["truoc", "sau-1", "sau-2"]
		and len(frappe.db.after_commit) == 0, ds)

	ds.clear()
	frappe.db.after_commit.add(lambda: ds.append("sau"))
	frappe.db.before_commit.add(lambda: ds.append("truoc"))
	frappe.db.rollback()
	frappe.db.commit()
	c("rollback() bỏ hàm chờ commit: lần commit sau đó không chạy chúng", ds == [], ds)

	frappe.db.after_rollback.add(lambda: ds.append("sau-rb"))
	frappe.db.before_rollback.add(lambda: ds.append("truoc-rb"))
	frappe.db.rollback()
	frappe.db.rollback()
	c("rollback(): before_rollback rồi after_rollback, mỗi hàm một lần", ds == ["truoc-rb", "sau-rb"], ds)
	ds.clear()
	frappe.db.after_rollback.add(lambda: ds.append("sau-rb"))
	frappe.db.commit()
	frappe.db.rollback()
	c("commit() bỏ hàm chờ rollback", ds == [], ds)

	def hong():
		raise RuntimeError("hàm chờ hỏng (thử)")
	del frappe.LOGGED[:]
	frappe.db.after_commit.add(lambda: ds.append("a"))
	frappe.db.after_commit.add(hong)
	frappe.db.after_commit.add(lambda: ds.append("b"))
	n0 = frappe.db.commits
	e = nem(frappe.db.commit)
	c("một hàm after_commit ném lỗi: commit() không ném, các hàm sau vẫn chạy", e is None and ds == ["a", "b"]
		and frappe.db.commits == n0 + 1, (e, ds))
	c("… lỗi đó vào Error Log kiểu defer_insert=True như v16 (run_after_transaction_callbacks)",
		frappe.LOGGED == [(("Failed to run after transaction callback",), {"defer_insert": True})], frappe.LOGGED)

	ds.clear()
	frappe.db.after_commit.add(lambda: frappe.db.after_commit.add(lambda: ds.append("lồng")))
	frappe.db.commit()
	c("hàm chờ thêm hàm chờ khác: chạy luôn trong lượt commit đó", ds == ["lồng"], ds)

	ds.clear()
	frappe.db.after_commit.add(lambda: ds.append("mất"))
	frappe.db.conn = None
	frappe.db.commit()
	c("bỏ kết nối (frappe.db.conn = None, như seed.reset()) cũng bỏ hàm chờ", ds == [], ds)
	frappe.db.after_commit(lambda: ds.append("gọi thẳng"))
	frappe.db.commit()
	c("frappe.db.after_commit(fn) = add(fn)", ds == ["gọi thẳng"], ds)

	ds.clear()
	for x in ("a", "b", "c"):
		frappe.db.after_commit.add(lambda x=x: ds.append(x))
	tach = frappe.db.after_commit.cut(1)
	for f in tach:
		f()
	frappe.db.after_commit.add(lambda: ds.append("d"))
	frappe.db.after_commit.add(lambda: ds.append("e"))
	frappe.db.after_commit.truncate(2)
	frappe.db.commit()
	c("cut(n) / truncate(n) như v16: tách / bỏ các hàm xếp sau n hàm đầu, giữ thứ tự",
		len(tach) == 2 and ds == ["b", "c", "a", "d"], ds)


# ─── C ─────────────────────────────────────────────────────────────────────
def muc_c():
	print("\nC. Chế độ giao dịch: frappe.db.transactional = True")
	ksql(f"DELETE FROM `{DB}`.`{BANG}`")
	frappe.db.transactional = True
	c("bật: transactional True, kết nối autocommit cũ đã bỏ", frappe.db.transactional is True and frappe.db.conn is None)
	them("c-rollback")
	c("kết nối mới KHÔNG autocommit", frappe.db.conn.get_autocommit() is False)
	c("ghi chưa commit: mình thấy, kết nối thứ hai chưa thấy", ten_minh() == {"c-rollback"} and ten_khac() == set(),
		ten_khac())
	n0, r0 = frappe.db.commits, frappe.db.rollbacks
	frappe.db.rollback()
	c("insert + rollback → mất", ten_minh() == set() and ten_khac() == set(), ten_minh())
	frappe.db.rollback()
	them("c-commit")
	truoc = ten_khac()
	frappe.db.commit()
	c("insert + commit → còn: kết nối thứ hai chỉ thấy SAU commit", truoc == set() and ten_khac() == {"c-commit"},
		(truoc, ten_khac()))
	c("commit() / rollback() vẫn đếm", frappe.db.commits == n0 + 1 and frappe.db.rollbacks == r0 + 2)

	them("c-commit-2")
	frappe.db.commit()
	frappe.db.sql(f"DELETE FROM `{BANG}`")
	c("DELETE hết (chưa commit): mình thấy rỗng, kết nối thứ hai vẫn thấy đủ",
		ten_minh() == set() and ten_khac() == {"c-commit", "c-commit-2"}, ten_khac())
	frappe.db.rollback()
	c("DELETE hết + rollback → các dòng trở lại", ten_minh() == {"c-commit", "c-commit-2"}, ten_minh())
	frappe.db.rollback()

	khoa = f"SELECT field FROM `{DB}`.`tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE NOWAIT"
	frappe.db.get_singles_dict("BC Settings", for_update=True)  # khoá như code nạp, chưa ghi gì
	giu = not khoa_duoc(khoa)
	frappe.db.sql(f"TRUNCATE TABLE `{BANG}`")
	nha = khoa_duoc(khoa)
	frappe.db.rollback()
	c("TRUNCATE khi giao dịch chưa ghi gì: chạy, MariaDB tự commit — khoá FOR UPDATE lấy trước đó nhả ngay, rollback "
		"KHÔNG lấy lại được dòng nào (code nạp phải DELETE)", giu and nha and ten_minh() == set() and ten_khac() == set(),
		(giu, nha, ten_khac()))

	def co_bang(ten):
		return bool(ksql("SELECT 1 FROM information_schema.tables WHERE table_schema = %s AND table_name = %s", (DB, ten)))
	them("c-ghi-truoc")
	loi = [nem(lambda: frappe.db.sql(q), frappe.ImplicitCommitError) for q in (
		f"TRUNCATE TABLE `{BANG}`", f"CREATE TABLE `{BANG} Phu` (id INT PRIMARY KEY) ENGINE=InnoDB",
		f"  alter TABLE `{BANG}` COMMENT = 'c'", f"DROP TABLE `{BANG}`", "START TRANSACTION", "begin")]
	c("đã ghi trong giao dịch rồi mới TRUNCATE / CREATE / ALTER / DROP / START / BEGIN → ImplicitCommitError (một "
		"ValidationError: 417) như v16, câu lệnh KHÔNG chạy", all(isinstance(e, frappe.ImplicitCommitError)
		and isinstance(e, frappe.ValidationError) for e in loi) and ten_minh() == {"c-ghi-truoc"} and ten_khac() == set()
		and not co_bang(f"{BANG} Phu"), (loi, ten_khac()))
	frappe.db.rollback()
	c("… rollback như cuối request lỗi: dòng đã ghi mất, bảng còn nguyên", ten_minh() == set() and ten_khac() == set())
	them("c-truoc-ddl")
	frappe.db.conn.cursor().execute(f"CREATE TABLE `{BANG} Phu` (id INT PRIMARY KEY) ENGINE=InnoDB")
	frappe.db.rollback()
	c("DDL đi thẳng kết nối (không qua lớp chặn của frappe.db.sql): MariaDB tự commit giao dịch dở — dòng ghi TRƯỚC đó "
		"không rollback được nữa", ten_khac() == {"c-truoc-ddl"} and co_bang(f"{BANG} Phu"), ten_khac())
	ds = []
	them("c-sql-ddl")
	frappe.db.after_commit.add(lambda: ds.append(sorted(ten_khac())))
	frappe.db.sql_ddl(f"DROP TABLE `{BANG} Phu`")
	c("frappe.db.sql_ddl như v16: commit trước (after_commit chạy khi dòng đã bền) rồi mới chạy DDL",
		ds == [["c-sql-ddl", "c-truoc-ddl"]] and not co_bang(f"{BANG} Phu") and frappe.db.transaction_writes == 0, ds)

	ds = []
	them("c-cb-rollback")
	frappe.db.after_commit.add(lambda: ds.append(("sau", sorted(ten_khac()))))
	frappe.db.rollback()
	frappe.db.commit()
	c("after_commit không bao giờ chạy sau rollback, kể cả khi lần commit kế tiếp tới", ds == [], ds)
	them("c-cb-commit")
	frappe.db.after_commit.add(lambda: ds.append(("sau", sorted(ten_khac()))))
	truoc = list(ds)
	frappe.db.commit()
	frappe.db.commit()
	c("after_commit chạy đúng một lần, SAU khi dữ liệu đã bền (lúc chạy, kết nối thứ hai đã thấy dòng mới)",
		truoc == [] and ds == [("sau", ["c-cb-commit", "c-sql-ddl", "c-truoc-ddl"])], ds)

	def hong():
		raise RuntimeError("before_commit hỏng (thử)")
	them("c-before-hong")
	frappe.db.before_commit.add(hong)
	e = nem(frappe.db.commit, RuntimeError)
	c("before_commit ném lỗi: commit() ném theo và dữ liệu CHƯA commit (v16 chạy nó trước COMMIT)",
		e is not None and "c-before-hong" not in ten_khac(), (e, ten_khac()))
	frappe.db.rollback()

	them("c-mat-ket-noi")
	giu = frappe.db.conn  # còn một tham chiếu khác tới kết nối cũ
	frappe.db.conn = None
	c("frappe.db.conn = None giữa giao dịch: chế độ vẫn bật, việc dở mất như rớt kết nối",
		frappe.db.transactional is True and "c-mat-ket-noi" not in ten_khac())
	c("… kết nối cũ bị ĐÓNG hẳn (dù còn tham chiếu khác) nên khoá của giao dịch dở nhả ngay",
		not giu.open and khoa_duoc(f"ALTER TABLE `{DB}`.`{BANG}` COMMENT = 'thu'"))
	them("c-noi-lai")
	c("truy vấn kế tiếp nối lại đúng chế độ: không autocommit, ghi chưa bền",
		frappe.db.conn.get_autocommit() is False and "c-noi-lai" not in ten_khac())
	frappe.db.commit()
	c("… commit thật trên kết nối mới", "c-noi-lai" in ten_khac() and "c-mat-ket-noi" not in ten_khac(), ten_khac())

	them("c-truoc-reset")  # giao dịch dở, đang giữ khoá metadata của bảng
	t0 = time.time()
	e = voi_han(60, lambda: reset(only=NHO))
	c("seed.reset() giữa một giao dịch dở: không đứng chờ khoá", e is None and time.time() - t0 < 30,
		(e, round(time.time() - t0, 1)))
	c("… chế độ còn nguyên sau reset()", frappe.db.transactional is True and frappe.db.conn is None)
	tao_bang()
	them("c-sau-reset")
	c("… kết nối sau reset() vẫn không autocommit", frappe.db.conn.get_autocommit() is False and ten_khac() == set())
	frappe.db.rollback()

	single("BC Settings", cache_ttl=0)
	dem_khac = lambda: ksql(f"SELECT COUNT(*) FROM `{DB}`.`tabSingles`")[0][0]  # noqa: E731
	truoc = dem_khac()
	frappe.db.commit()
	c("nạp dữ liệu ở chế độ giao dịch phải commit(): trước đó tiến trình khác (vd server) chưa thấy gì",
		truoc == 0 and dem_khac() == 1, (truoc, dem_khac()))
	khoa = f"SELECT field FROM `{DB}`.`tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE NOWAIT"
	frappe.db.get_singles_dict("BC Settings", for_update=True)
	bi_giu = not khoa_duoc(khoa)
	frappe.db.rollback()
	c("get_singles_dict(for_update=True) GIỮ khoá tới hết giao dịch; rollback / commit mới nhả",
		bi_giu and khoa_duoc(khoa), bi_giu)

	del frappe.LOGGED[:]
	tieu_de = lambda: [x[0][0] for x in frappe.LOGGED]  # noqa: E731
	frappe.log_error("Lỗi A (thử)", "ghi thường")
	frappe.log_error("Lỗi B (thử)", "ghi hoãn", defer_insert=True)
	truoc = tieu_de()
	frappe.db.rollback()
	c("rollback gỡ Error Log ghi thường khỏi LOGGED (v16 INSERT nó trong giao dịch); defer_insert=True thì còn",
		truoc == ["Lỗi A (thử)", "Lỗi B (thử)"] and tieu_de() == ["Lỗi B (thử)"], (truoc, tieu_de()))
	frappe.log_error("Lỗi C (thử)")
	frappe.db.commit()
	frappe.db.rollback()
	c("log_error rồi commit: còn hẳn, rollback về sau không gỡ", tieu_de() == ["Lỗi B (thử)", "Lỗi C (thử)"], tieu_de())
	frappe.log_error("Lỗi D (thử)")
	frappe.db.conn = None
	c("bỏ kết nối: Error Log ghi thường của giao dịch dở cũng mất", tieu_de() == ["Lỗi B (thử)", "Lỗi C (thử)"], tieu_de())

	ds = []
	them("c-sp-truoc")
	frappe.db.savepoint("sp_thu")
	them("c-sp-sau")
	frappe.db.after_commit.add(lambda: ds.append("sau"))
	frappe.db.rollback(save_point="sp_thu")
	frappe.db.release_savepoint("sp_thu")
	con = ten_minh()
	frappe.db.commit()
	c("rollback(save_point=…): chỉ lùi về điểm lưu, hàm chờ commit giữ nguyên",
		con == {"c-sp-truoc"} and ten_khac() == {"c-sp-truoc"} and ds == ["sau"], (con, ten_khac(), ds))

	c("hạn mức mặc định 200.000 câu lệnh ghi một giao dịch như v16; bộ đếm về 0 sau commit",
		type(frappe.db).MAX_WRITES_PER_TRANSACTION == 200_000 and frappe.db.transaction_writes == 0)
	frappe.db.MAX_WRITES_PER_TRANSACTION = 3
	try:
		them("c-w-1")
		them("c-w-2")
		frappe.db.sql(f"SELECT COUNT(*) FROM `{BANG}`")
		frappe.db.sql(f"INSERT INTO `{BANG}` (name) VALUES ('c-w-3a'), ('c-w-3b'), ('c-w-3c')")
		dem_3 = frappe.db.transaction_writes
		e = nem(lambda: them("c-w-4"), frappe.TooManyWritesError)
		c("hạ hạn mức còn 3: câu lệnh ghi thứ 4 của giao dịch → TooManyWritesError TRƯỚC khi chạy (SELECT không tính, "
			"một INSERT nhiều dòng tính 1)", dem_3 == 3 and isinstance(e, frappe.TooManyWritesError)
			and not isinstance(e, frappe.ValidationError) and "c-w-4" not in ten_minh(), (dem_3, e))
		frappe.db.rollback()
		c("… rollback như cuối một request lỗi: không dòng nào còn, bộ đếm về 0",
			frappe.db.transaction_writes == 0 and not {x for x in ten_khac() if x.startswith("c-w-")}, ten_khac())
		them("c-w-5")
		frappe.db.commit()
		e = nem(lambda: (them("c-w-6"), them("c-w-7"), them("c-w-8")))
		c("commit đặt lại bộ đếm: mỗi giao dịch một hạn mức", e is None and frappe.db.transaction_writes == 3, e)
		frappe.db.rollback()
		frappe.db.auto_commit_on_many_writes = 1
		for i in range(5):
			them(f"c-auto-{i}")
		frappe.db.rollback()
		c("auto_commit_on_many_writes = 1 như v16: quá hạn mức thì TỰ COMMIT giữa chừng (mất tính tất-cả-hoặc-không) — "
			"code nạp không được bật", {x for x in ten_khac() if x.startswith("c-auto-")}
			== {"c-auto-0", "c-auto-1", "c-auto-2"}, ten_khac())
	finally:
		del frappe.db.MAX_WRITES_PER_TRANSACTION
		frappe.db.auto_commit_on_many_writes = 0

	frappe.db.transactional = False
	them("c-tat")
	c("tắt: về autocommit, ghi là bền ngay", frappe.db.transactional is False
		and frappe.db.conn.get_autocommit() is True and "c-tat" in ten_khac())
	with frappe.db.transactional_mode() as db:
		trong = frappe.db.transactional is True and db is frappe.db
		them("c-trong-khoi")
	c("with frappe.db.transactional_mode(): bật trong khối, ra khỏi khối về chế độ cũ; việc chưa commit mất",
		trong and frappe.db.transactional is False and "c-trong-khoi" not in ten_khac())
	with frappe.db.transactional_mode():
		with frappe.db.transactional_mode(False):
			trong = frappe.db.transactional is False
		long_nhau = frappe.db.transactional is True
	c("transactional_mode lồng nhau trả đúng chế độ từng tầng", trong and long_nhau and frappe.db.transactional is False)
	frappe.db.transactional = True
	them("c-close")
	frappe.db.close()
	c("frappe.db.close(): đóng kết nối, giao dịch dở mất, chế độ giữ nguyên",
		frappe.db.conn is None and frappe.db.transactional is True and "c-close" not in ten_khac())
	frappe.db.transactional = False


# ─── D ─────────────────────────────────────────────────────────────────────
def muc_d():
	print("\nD. Giả request có tệp tải lên: frappe.fake_request / frappe.clear_request")
	nhi = bytes(range(256)) * 3 + b"\r\n--\r\n------bcThuBoundary\r\n\r\n" + "sổ cũ có dấu".encode() + b"\x00\r\n"
	ten = 'sổ bán hàng cũ – bản "thử" (1).html'
	req = frappe.fake_request(files={"file": (ten, nhi)}, form={"sha256": "ab12", "cutover": "2026-01-01", "bo": None},
		cmd="bc.api.ls_nap.preview")
	r = frappe.request
	c("có hiệu lực ngay: frappe.request là request POST, frappe.local.request cũng vậy",
		r is req.request and r is frappe.local.request and r.method == "POST"
		and r.path == "/api/method/bc.api.ls_nap.preview" and bool(r), r)
	f = r.files.get("file")
	c('tệp ở frappe.request.files: .get("file"), ["file"], "file" in files', f is not None and r.files["file"] is f
		and "file" in r.files and "khac" not in r.files and len(r.files) == 1 and bool(r.files))
	c("tên tệp UTF-8 (có dấu, ngoặc kép, gạch dài) giữ nguyên", f.filename == ten and f.name == "file", f.filename)
	lan1, lan2 = f.stream.read(), f.stream.read()
	f.stream.seek(0)
	c("stream trả đúng từng byte; đọc lần hai ra rỗng tới khi seek(0); .read() của tệp = đọc stream",
		lan1 == nhi and lan2 == b"" and f.read() == nhi, (len(lan1), len(lan2)))
	c("Content-Type của tệp đoán theo đuôi; content_length của phần = 0 như trình duyệt gửi",
		f.content_type == "text/html" and f.mimetype == "text/html" and f.content_length == 0,
		(f.content_type, f.content_length))
	c("frappe.form_dict chỉ có ô thường + cmd (ô None bị bỏ), KHÔNG có tệp", dict(frappe.form_dict)
		== {"sha256": "ab12", "cutover": "2026-01-01", "cmd": "bc.api.ls_nap.preview"} and frappe.form_dict.sha256 == "ab12"
		and isinstance(frappe.form_dict, frappe._dict) and frappe.local.form_dict is frappe.form_dict,
		dict(frappe.form_dict))
	c("frappe.request.form cũng chỉ có ô thường", r.form.to_dict() == {"sha256": "ab12", "cutover": "2026-01-01"}
		and r.form.get("sha256") == "ab12" and r.form.get("file") is None)
	e = nem(lambda: r.files["thieu"], KeyError)
	c('files["thiếu"] → BadRequestKeyError (một KeyError, mã HTTP 400); .get("thiếu") → None',
		isinstance(e, _werkzeug.BadRequestKeyError) and e.code == 400 and r.files.get("thieu") is None, e)
	c("thân là multipart/form-data, đọc lại được nguyên qua get_data()", r.mimetype == "multipart/form-data"
		and nhi in r.get_data() and r.content_length == len(r.get_data()))
	frappe.clear_request()
	c("frappe.clear_request(): request về None, form_dict về _dict rỗng", frappe.request is None and frappe.form_dict == {}
		and isinstance(frappe.form_dict, frappe._dict) and not hasattr(frappe.local, "request"))

	with frappe.fake_request(form={"a": "1", "b": ["x", "y"]}, cookies={"bc_key": "khoa-thu"},
			headers={"X-Frappe-CSRF-Token": "csrf-thu"}) as r:
		trong = (frappe.request is r and r.mimetype == "application/x-www-form-urlencoded" and not r.files
			and r.files.get("file") is None and dict(frappe.form_dict) == {"a": "1", "b": "x"}
			and r.form.getlist("b") == ["x", "y"] and r.cookies.get("bc_key") == "khoa-thu"
			and r.cookies.get("khac", "") == ""
			and r.headers.get("x-frappe-csrf-token") == "csrf-thu"
			and frappe.get_request_header("X-Frappe-CSRF-Token") == "csrf-thu"
			and frappe.get_request_header("Khong-Co", "mặc định") == "mặc định")
	c("dạng with, không có tệp: thân urlencoded như lib/api.js, files rỗng, cookie và header đọc được; ra khỏi khối là hết",
		trong and frappe.request is None and frappe.form_dict == {})

	with frappe.fake_request(form={"k": "mã thử"}, method="GET", path="/bc?x=1") as r:
		trong = (r.method == "GET" and r.path == "/bc" and r.args.to_dict() == {"x": "1", "k": "mã thử"} and not r.form
			and dict(frappe.form_dict) == {"x": "1", "k": "mã thử"} and r.get_data() == b""
			and r.full_path.startswith("/bc?x=1&k="))
	c("GET: ô đi vào query, frappe.form_dict lấy từ query", trong)
	c("GET kèm tệp → ValueError, không đặt request", isinstance(nem(lambda: frappe.fake_request(
		files={"file": ("a.html", b"x")}, method="GET"), ValueError), ValueError) and frappe.request is None)
	with frappe.fake_request(form={"_": "1700000000000", "a": "1"}) as r:
		trong = dict(frappe.form_dict) == {"a": "1"} and r.form.get("_") == "1700000000000"
	c('khoá "_" (chống cache của $.ajax) bị bỏ khỏi frappe.form_dict như make_form_dict của v16', trong)

	tep = {"file": [("a.html", b"A"), ("b.html", "chữ có dấu")], "anh": ("c.png", io.BytesIO(b"\x89PNG"), "image/x-thu")}
	with frappe.fake_request(files=tep, form=[("ghi_chu", "một"), ("ghi_chu", "hai")]) as r:
		trong = ([x.filename for x in r.files.getlist("file")] == ["a.html", "b.html"] and r.files["file"].read() == b"A"
			and r.files.getlist("file")[1].read() == "chữ có dấu".encode() and r.files["anh"].read() == b"\x89PNG"
			and r.files["anh"].content_type == "image/x-thu" and r.files.getlist("khong") == []
			and r.form.getlist("ghi_chu") == ["một", "hai"] and dict(frappe.form_dict) == {"ghi_chu": "một"})
	c("nhiều tệp một ô (getlist), nội dung bytes / str / file-like, content_type tự đặt; ô lặp: [] lấy giá trị đầu", trong)

	with frappe.fake_request(files={"file": ("", b"")}) as r:
		trong = "file" in r.files and not r.files["file"] and r.files["file"].filename == ""
	c("ô tệp để trống (trình duyệt gửi filename rỗng): có khoá nhưng bool(tệp) là False", trong)

	trung = nem(lambda: _werkzeug.encode_multipart({"a": "x--bien-thu"}, {}, boundary="bien-thu"), ValueError)
	c("encode_multipart: đúng dạng thân của FormData; ranh giới chỉ định mà trùng nội dung → ValueError",
		isinstance(trung, ValueError) and _werkzeug.encode_multipart({"a": "1"}, {}, boundary="bien-thu")
		== ("multipart/form-data; boundary=bien-thu",
			b'--bien-thu\r\nContent-Disposition: form-data; name="a"\r\n\r\n1\r\n--bien-thu--\r\n'))
	tho = _werkzeug.Request("POST", "/x", {"Content-Type": "text/plain"}, b"a=1")
	ctype, than = _werkzeug.encode_multipart({"a": "1"}, {"file": ("a.html", b"noi dung")})
	cut = _werkzeug.Request("POST", "/x", {"Content-Type": ctype}, than[:-10])
	c("như werkzeug: thân không phải form (text/plain) → .form rỗng, get_data() còn nguyên; multipart bị cắt → form và "
		"files rỗng", not tho.form and tho.get_data() == b"a=1" and not cut.form and not cut.files)

	# Code thật của app đọc frappe.request / frappe.form_dict phải chạy đúng với request giả.
	import bc.www.bc as www

	def chuyen_huong(**kw):
		frappe.local.flags.pop("redirect_location", None)
		try:
			if kw:
				with frappe.fake_request(method="GET", path="/bc", **kw):
					www.get_context(frappe._dict())
			else:
				www.get_context(frappe._dict())
		except frappe.Redirect:
			return frappe.local.flags.redirect_location
		return None
	goc = frappe.session.user
	try:
		c("code thật www/bc.py: /bc?k=<mã> đọc mã từ frappe.form_dict",
			chuyen_huong(form={"k": "ma thu/1"}) == "/api/method/bc.api.share.login?token=ma%20thu/1")
		frappe.session.user = "Guest"
		c("… khách có cookie bc_key → tự đăng nhập lại; không có cookie → trang đăng nhập; ngoài request (None) như cũ",
			chuyen_huong(cookies={"bc_key": "khoa-thu"}) == "/api/method/bc.api.share.login"
			and chuyen_huong(cookies={"khac": "1"}) == "/login?redirect-to=/bc"
			and chuyen_huong() == "/login?redirect-to=/bc")
	finally:
		frappe.session.user = goc
		frappe.local.flags.pop("redirect_location", None)
	c("xong mục: không còn request nào", frappe.request is None and frappe.form_dict == {})


# ─── E ─────────────────────────────────────────────────────────────────────
def muc_e(M, U):
	print("\nE. HTTP qua server.py (cùng tiến trình) — chế độ mặc định")
	ksql(f"DELETE FROM `{DB}`.`{BANG}`")
	frappe.db.sql("SELECT 1")
	giu = frappe.db.conn
	st, r = server.post(M + "echo", {"a": "1", "b": "xin chào & tạm biệt = 100%", "bo": None},
		headers={"Cookie": "bc_key=khoa-thu; khac=1", "X-Frappe-CSRF-Token": "csrf-thu"})
	c("chế độ mặc định: request dùng tiếp kết nối đang có như trước giờ (không đóng, không thay)",
		frappe.db.conn is giu and giu.open)
	m = r["message"] if st == 200 else {}
	c("lời gọi urlencoded vẫn chạy: 200, tham số là chuỗi, ô None không gửi",
		st == 200 and m["a"] == "1" and m["b"] == "xin chào & tạm biệt = 100%", (st, r))
	c("trong lúc gọi: frappe.request là POST tới đúng đường dẫn (frappe.local.request / form_dict cùng một thứ), đọc được "
		"cookie và header", m.get("method") == "POST" and m.get("path") == f"/api/method/{TEN_MOD}.echo"
		and m.get("local") is True and m.get("mimetype") == "application/x-www-form-urlencoded"
		and m.get("cookie") == "khoa-thu" and m.get("csrf") == "csrf-thu", m)
	c("… frappe.form_dict = tham số + cmd", m.get("form_dict") == {"a": "1", "b": "xin chào & tạm biệt = 100%",
		"cmd": f"{TEN_MOD}.echo"}, m.get("form_dict"))
	c("xong lời gọi: frappe.request về None, frappe.form_dict rỗng", frappe.request is None and frappe.form_dict == {})
	c("server.CALLS ghi lời gọi như cũ",
		server.CALLS[-1] == (f"{TEN_MOD}.echo", {"a": "1", "b": "xin chào & tạm biệt = 100%"}), server.CALLS[-1])

	st, r = server.post(M + "echo?t=1&a=tren-url", {"b": "2"})
	m = r["message"] if st == 200 else {}
	c("tham số trên URL (?t=1, như ui_ai.mjs) KHÔNG thành tham số của hàm — như cũ; có trong request.args và form_dict",
		st == 200 and m["a"] is None and m["b"] == "2" and m["args"] == {"t": "1", "a": "tren-url"}
		and m["form_dict"] == {"t": "1", "a": "tren-url", "b": "2", "cmd": f"{TEN_MOD}.echo"}, (st, r))
	st, _ct, than = goi("POST", f"/api/method/{TEN_MOD}.echo")
	c("POST không thân, không Content-Type (fetch(url, {method: 'POST'})): 200", st == 200
		and json.loads(than)["message"]["a"] is None, (st, than[:200]))
	st, _ct, than = goi("POST", f"/api/method/{TEN_MOD}.echo", b"a=kh%C3%B4ng+header&b=")
	m = json.loads(than)["message"] if st == 200 else {}
	c("thân urlencoded thiếu Content-Type: tham số vẫn tới hàm như cũ (b rỗng giữ nguyên); request.form rỗng như werkzeug",
		st == 200 and m["a"] == "không header" and m["b"] == "" and m["form"] == {}, (st, m))

	with contextlib.redirect_stderr(io.StringIO()) as err:
		st, r = server.post(M + "echo", {"a": "1", "la": "x"})
	c("tham số lạ vẫn bị từ chối (fn(**args) chặt): 500, thân {exc_type, exception}, traceback ra stderr",
		st == 500 and set(r) == {"exc_type", "exception"} and r["exc_type"] == "TypeError"
		and r["exception"].startswith("TypeError: ") and "TypeError" in err.getvalue(), (st, r))
	st, r = server.post(U + "frappe.client.get_list", {"doctype": "User"})
	c("đường dẫn ngoài bc.api.* → 403, đúng thân cũ", st == 403 and r == loi_json("PermissionError", "Not allowed"),
		(st, r))

	SAU.clear()
	n0, r0 = frappe.db.commits, frappe.db.rollbacks
	st, r = server.post(M + "ghi", {"ten": "e-ok"})
	c("lời gọi chạy xong: 200 {message}; server gọi frappe.db.commit() cuối request → after_commit chạy đúng một lần",
		st == 200 and r == {"message": {"da_ghi": "e-ok"}} and SAU == ["e-ok"] and frappe.db.commits == n0 + 1
		and frappe.db.rollbacks == r0, (st, r, SAU))
	st, r = server.post(M + "ghi", {"ten": "e-417", "loi": "validation"})
	c("frappe.throw → 417, đúng thân cũ (lib/api.js đọc được thông báo)",
		st == 417 and r == loi_json("ValidationError", "Tệp thử không hợp lệ"), (st, r))
	st, r = server.post(M + "ghi", {"ten": "e-403", "loi": "quyen"})
	c("frappe.PermissionError → 403, đúng thân cũ", st == 403 and r == loi_json("PermissionError", "Không có quyền (thử)"),
		(st, r))
	with contextlib.redirect_stderr(io.StringIO()) as err:
		st, r = server.post(M + "ghi", {"ten": "e-500", "loi": "loi"})
	c("lỗi khác → 500, đúng thân cũ", st == 500 and r == {"exc_type": "RuntimeError",
		"exception": "RuntimeError: hỏng giữa chừng (thử)"} and "RuntimeError" in err.getvalue(), (st, r))
	c("lỗi → server gọi frappe.db.rollback(): hàm after_commit của ba lời gọi hỏng bị bỏ",
		SAU == ["e-ok"] and frappe.db.rollbacks == r0 + 3 and frappe.db.commits == n0 + 1, (SAU, frappe.db.rollbacks - r0))
	st, r = server.post(M + "ghi", {"ten": "e-ok-2"})
	c("… và không chạy bù ở lời gọi thành công kế tiếp", st == 200 and SAU == ["e-ok", "e-ok-2"], SAU)
	c("chế độ mặc định KHÔNG hoàn tác dòng đã ghi khi lỗi (autocommit) — muốn thử rollback phải bật chế độ giao dịch",
		ten_khac() == {"e-ok", "e-417", "e-403", "e-500", "e-ok-2"}, ten_khac())
	c("sau lời gọi lỗi: frappe.request cũng về None", frappe.request is None and frappe.form_dict == {})


# ─── F ─────────────────────────────────────────────────────────────────────
def muc_f(M):
	print("\nF. HTTP — multipart/form-data (FormData của trình duyệt)")
	nhi = bytes(range(256)) * 4 + b"\r\n--\r\n------bcThuBoundary\r\n\r\n" + b"\x00" * 9 + "dòng có dấu".encode() + b"\r\n"
	ten = 'sổ bán hàng cũ – bản "thử" (1).html'
	n_goi = len(server.CALLS)
	st, r = server.post(M + "nhan_tep", {"ghi_chu": "kèm ô thường"}, {"file": (ten, nhi)})
	m = r["message"] if st == 200 else {}
	c("một ô thường VÀ một tệp trong cùng request: 200, ô thường thành tham số của hàm",
		st == 200 and m["ghi_chu"] == "kèm ô thường", (st, r))
	c("tệp tới nguyên từng byte (đủ 256 giá trị byte, CRLF, dòng giống ranh giới)",
		m.get("co") == len(nhi) and m.get("sha256") == sha(nhi), (m.get("co"), len(nhi)))
	c("tên tệp UTF-8 giữ nguyên", m.get("ten") == ten and m.get("co_ten") is True and m.get("ctype") == "text/html",
		m.get("ten"))
	c("frappe.form_dict KHÔNG chứa tệp: chỉ ô thường + cmd; request.form cũng vậy",
		m.get("form_dict") == {"ghi_chu": "kèm ô thường", "cmd": f"{TEN_MOD}.nhan_tep"}
		and m.get("form") == {"ghi_chu": "kèm ô thường"}, m.get("form_dict"))
	c("tệp không thành tham số của hàm (server.CALLS chỉ ghi ô thường)",
		server.CALLS[n_goi:] == [(f"{TEN_MOD}.nhan_tep", {"ghi_chu": "kèm ô thường"})], server.CALLS[n_goi:])
	c("stream đọc một lượt (đọc lại ra rỗng); thân thô còn đọc được qua get_data()",
		m.get("doc_lai") == 0 and m.get("than_tho", 0) > len(nhi), (m.get("doc_lai"), m.get("than_tho")))
	c("xong lời gọi: frappe.request về None, frappe.form_dict rỗng", frappe.request is None and frappe.form_dict == {})

	lon = random.Random(20260101).randbytes(3 * MB)
	st, r = server.post(M + "nhan_tep", {"ghi_chu": "3 MB"}, {"file": ("so-cu-3mb.bin", lon)})
	m = r["message"] if st == 200 else {}
	c("tệp 3 MB tới đủ, đúng sha256", st == 200 and m["co"] == 3 * MB and m["sha256"] == sha(lon)
		and m["ctype"] == "application/octet-stream", (st, m.get("co")))

	st, r = server.post(M + "nhan_tep", [("ghi_chu", "một"), ("ghi_chu", "hai")],
		{"file": [("a.html", b"A"), ("b.html", b"B")], "anh": ("c.txt", "chữ")})
	m = r["message"] if st == 200 else {}
	c("nhiều tệp một ô + ô lặp: hàm và files[...] nhận cái ĐẦU, files.items(multi=True) đủ cả",
		st == 200 and m["ten"] == "a.html" and m["co"] == 1 and m["ghi_chu"] == "một"
		and m["cac_tep"] == [["file", "a.html"], ["file", "b.html"], ["anh", "c.txt"]], (st, m))
	st, r = server.post(M + "echo", {"a": "chỉ ô thường"}, {})
	m = r["message"] if st == 200 else {}
	c("multipart không có tệp nào: ô thường vẫn thành tham số", st == 200 and m["a"] == "chỉ ô thường"
		and m["mimetype"] == "multipart/form-data" and m["tep"] == [], (st, m))
	st, r = server.post(M + "nhan_tep", {"ghi_chu": "x"}, {"file": ("", b"")})
	m = r["message"] if st == 200 else {}
	c("ô tệp để trống: có trong files nhưng bool(tệp) False, tên rỗng", st == 200 and m["co_ten"] is False
		and m["ten"] == "" and m["co"] == 0, (st, m))

	r0 = frappe.db.rollbacks
	st, r = server.post(M + "nhan_tep", {"ghi_chu": "không gửi tệp"})
	c('frappe.request.files["file"] khi request không có tệp → 400 trang lỗi HTML như werkzeug trên site thật (không phải '
		"JSON), có rollback", st == 400 and isinstance(r, str) and "<title>400 Bad Request</title>" in r
		and frappe.db.rollbacks == r0 + 1, (st, r))
	with contextlib.redirect_stderr(io.StringIO()):
		st, r = server.post(M + "echo", {"a": "1"}, {"file": ("a.html", b"x"), "la": ("b.html", b"y")})
	c("tệp gửi thừa không làm hỏng lời gọi (không thành tham số)", st == 200 and r["message"]["tep"] == ["file", "la"],
		(st, r))
	ctype, than = _werkzeug.encode_multipart({"a": "1"}, {"file": ("a.html", b"noi dung")})
	with contextlib.redirect_stderr(io.StringIO()):
		st, _ct, tra = goi("POST", f"/api/method/{TEN_MOD}.nhan_tep", than[:-12], {"Content-Type": ctype})
	c("thân multipart bị cắt: form và files rỗng như werkzeug → hàm không thấy tệp (400)", st == 400, (st, tra[:120]))


# ─── G ─────────────────────────────────────────────────────────────────────
def muc_g(M):
	print("\nG. HTTP — chế độ giao dịch: hết request thì commit, lỗi thì rollback")
	ksql(f"DELETE FROM `{DB}`.`{BANG}`")
	frappe.db.transactional = True
	SAU.clear()
	del frappe.LOGGED[:]
	n0, r0 = frappe.db.commits, frappe.db.rollbacks
	st, r = server.post(M + "ghi", {"ten": "g-ok"})
	c("lời gọi chạy xong → đã COMMIT thật: kết nối thứ hai thấy dòng", st == 200 and ten_khac() == {"g-ok"},
		(st, ten_khac()))
	c("… after_commit chạy đúng một lần", SAU == ["g-ok"] and frappe.db.commits == n0 + 1, SAU)
	with contextlib.redirect_stderr(io.StringIO()):
		for loi, ma, than in (
				("validation", 417, loi_json("ValidationError", "Tệp thử không hợp lệ")),
				("quyen", 403, loi_json("PermissionError", "Không có quyền (thử)")),
				("loi", 500, {"exc_type": "RuntimeError", "exception": "RuntimeError: hỏng giữa chừng (thử)"}),
				("thieu_tep", 400, None),
				("truncate", 417, loi_json("ValidationError", str(frappe.ImplicitCommitError(
					"This statement can cause implicit commit", f"TRUNCATE TABLE `{BANG}`")))),
				("json", 500, {"exc_type": "ValueError", "exception": "ValueError: Circular reference detected"})):
			st, r = server.post(M + "ghi", {"ten": f"g-{loi}", "loi": loi})
			c(f"lỗi kiểu {loi}: {ma}{'' if than is None else ', đúng thân'} VÀ dòng đã ghi bị ROLLBACK",
				st == ma and (than is None or r == than) and ten_khac() == {"g-ok"}, (st, r, ten_khac()))
	c("… mỗi lời gọi lỗi một lần rollback, không commit nào; không hàm after_commit nào của chúng chạy",
		frappe.db.rollbacks == r0 + 6 and frappe.db.commits == n0 + 1 and SAU == ["g-ok"], (frappe.db.rollbacks - r0, SAU))
	st, r = server.post(M + "ghi", {"ten": "g-ok-2"})
	c("lời gọi thành công kế tiếp: commit riêng nó, không kéo theo gì của các lời gọi hỏng",
		st == 200 and ten_khac() == {"g-ok", "g-ok-2"} and SAU == ["g-ok", "g-ok-2"], (ten_khac(), SAU))

	del frappe.LOGGED[:]
	st1, _r = server.post(M + "ghi", {"ten": "g-log-thuong", "loi": "validation", "log": "thuong"})
	con_1 = list(frappe.LOGGED)
	st2, _r = server.post(M + "ghi", {"ten": "g-log-hoan", "loi": "validation", "log": "hoan"})
	c("Error Log ghi ngay trước frappe.throw: ghi thường mất theo rollback của request, defer_insert=True thì còn",
		(st1, st2) == (417, 417) and con_1 == [] and frappe.LOGGED == [(("Lỗi thử (bịa)", "chi tiết g-log-hoan"),
		{"defer_insert": True})] and ten_khac() == {"g-ok", "g-ok-2"}, (con_1, frappe.LOGGED))
	st, _r = server.post(M + "ghi", {"ten": "g-log-ok", "log": "thuong"})
	c("… còn lời gọi thành công thì Error Log ghi thường được giữ", st == 200 and len(frappe.LOGGED) == 2
		and frappe.LOGGED[-1][0] == ("Lỗi thử (bịa)", "chi tiết g-log-ok"), frappe.LOGGED)

	frappe.db.MAX_WRITES_PER_TRANSACTION = 3
	try:
		with contextlib.redirect_stderr(io.StringIO()):
			st, r = server.post(M + "ghi_nhieu", {"so": "5"})
		st2, r2 = server.post(M + "ghi_nhieu", {"so": "3"})
	finally:
		del frappe.db.MAX_WRITES_PER_TRANSACTION
	nhieu = {x for x in ten_khac() if x.startswith("nhieu-")}
	c("hạn mức câu lệnh ghi qua HTTP (hạ còn 3): lời gọi ghi 5 câu → 500 TooManyWritesError, không dòng nào còn; "
		"lời gọi ghi 3 câu → commit đủ", st == 500 and r.get("exc_type") == "TooManyWritesError"
		and (st2, r2) == (200, {"message": 3}) and nhieu == {"nhieu-3-0", "nhieu-3-1", "nhieu-3-2"}, (st, r, st2, r2, nhieu))

	c("sau request (kể cả request lỗi) không còn giao dịch mở: tiến trình khác sửa được cấu trúc bảng ngay",
		khoa_duoc(f"ALTER TABLE `{DB}`.`{BANG}` COMMENT = 'thu'"))
	st, r = server.post(M + "dem")
	n1 = r["message"] if st == 200 else None
	ksql(f"INSERT INTO `{DB}`.`{BANG}` (name) VALUES ('g-tu-ngoai')")
	st, r = server.post(M + "dem")
	c("mỗi request một giao dịch mới: thấy ngay dòng tiến trình khác vừa commit (không kẹt ảnh chụp của request trước)",
		st == 200 and n1 == 6 and r["message"] == 7, (n1, r))

	# Site thật: mỗi request một kết nối MỚI. Bộ thử cùng tiến trình dùng chung kết nối với server → server đóng nó đầu request.
	frappe.db.commit()
	them("g-chua-commit")
	frappe.db.after_commit.add(lambda: SAU.append("g-chua-commit"))
	n_sau = len(SAU)
	st, r = server.post(M + "dem")
	c("đầu request là kết nối mới như site thật: request KHÔNG thấy dòng bộ thử (cùng tiến trình) ghi mà chưa commit",
		st == 200 and r["message"] == len(ten_khac()) == 7, (st, r))
	c("… việc chưa commit đó bị bỏ như rớt kết nối, hàm chờ của nó không bao giờ chạy",
		"g-chua-commit" not in ten_minh() | ten_khac() and len(SAU) == n_sau and len(frappe.db.after_commit) == 0, (SAU, ten_khac()))
	frappe.db.rollback()
	anh = len(ten_minh())  # bộ thử đọc qua frappe.db: giao dịch mở, ảnh chụp REPEATABLE READ nằm trên kết nối dùng chung
	ksql(f"INSERT INTO `{DB}`.`{BANG}` (name) VALUES ('g-tu-ngoai-2')")
	st, r = server.post(M + "dem")
	c("… request cũng không kẹt ảnh chụp bộ thử đang giữ: thấy ngay dòng tiến trình khác vừa commit",
		anh == 7 and st == 200 and r["message"] == 8, (anh, st, r))
	c("xong: frappe.request None, chế độ giao dịch còn bật", frappe.request is None and frappe.db.transactional is True)


# ─── H ─────────────────────────────────────────────────────────────────────
def muc_h(M):
	print("\nH. Thân quá lớn → 413, không đọc thân")
	goc = server.MAX_BODY
	c("server.MAX_BODY = 40 MB", goc == 40 * MB, goc)
	n_goi, r0, n0 = len(server.CALLS), frappe.db.rollbacks, frappe.db.commits
	t0 = time.time()
	st, than = khai_lon(goc + 1)
	c("khai Content-Length 40 MB + 1 mà chưa gửi byte nào: 413 ngay — server không ngồi đọc thân",
		st == 413 and "<title>413 Request Entity Too Large</title>" in than and time.time() - t0 < 5, (st, than[:120]))
	c("… hàm không được gọi, không có request / giao dịch nào mở ra", len(server.CALLS) == n_goi and frappe.request is None
		and (frappe.db.rollbacks, frappe.db.commits) == (r0, n0))
	try:
		st, r = server.post(M + "nhan_tep", {"ghi_chu": "quá cỡ"}, {"file": ("qua-co.bin", bytes(goc + 1))})
	except OSError as e:  # server đóng cổng khi client còn đang gửi
		st, r = None, repr(e)
	c("gửi thật một tệp 40 MB + 1: 413, client nhận được câu trả lời (không bị cắt kết nối)",
		st == 413 and isinstance(r, str) and "413" in r and len(server.CALLS) == n_goi, (st, str(r)[:120]))
	st, r = server.post(M + "echo", {"a": "sau 413"})
	c("server vẫn phục vụ tiếp sau 413", st == 200 and r["message"]["a"] == "sau 413", (st, r))
	try:
		server.MAX_BODY = 2000
		kq = []
		for co in (2000, 2001):
			st, _ct, _than = goi("POST", f"/api/method/{TEN_MOD}.echo", b"a=" + b"x" * (co - 2),
				{"Content-Type": "application/x-www-form-urlencoded"})
			kq.append(st)
	finally:
		server.MAX_BODY = goc
	c("ranh giới đúng từng byte (hạ MAX_BODY = 2000 cho nhẹ): thân 2000 byte qua, 2001 byte → 413", kq == [200, 413], kq)


# ─── I ─────────────────────────────────────────────────────────────────────
def muc_i(M):
	print("\nI. GET /bc, tệp tĩnh, BC_OLD_PUBLIC, BC_OLD_APP")
	goc_old = os.environ.pop("BC_OLD_PUBLIC", None)
	cu = tempfile.mkdtemp(prefix="bc-old-public-")
	try:
		reset(only=NHO)
		tao_bang()  # DDL TRƯỚC khi ghi: chế độ giao dịch đang bật (mục G)
		bc_settings()
		frappe.db.commit()
		r0 = frappe.db.rollbacks
		frappe.db.sql("SELECT 1")
		giu = frappe.db.conn
		st, ct, than = goi("GET", "/bc?x=1")
		goc_tep = server.phien_ban()[0]
		c("GET /bc vẫn 200: trang dựng từ www/bc.html, tệp giao diện ở địa chỉ mang phiên bản", st == 200 and ct.startswith("text/html")
			and re.fullmatch(r"/bc-assets/[0-9a-f]{12}", goc_tep) and f'src="{goc_tep}/shell.js"'.encode() in than and b"{{" not in than, (st, goc_tep, than[:300]))
		c("… chế độ giao dịch: request GET mở kết nối mới (kết nối cũ của bộ thử đã đóng), kết thúc bằng rollback, "
			"frappe.request về None", not giu.open and frappe.db.rollbacks == r0 + 1 and frappe.request is None
			and frappe.form_dict == {})
		c("… không để lại giao dịch mở: seed lại (đổi cấu trúc bảng) khi server đang chạy không bị treo",
			khoa_duoc(f"ALTER TABLE `{DB}`.`tabSingles` COMMENT = 'thu'"))
		st, _r = server.post(M + "echo", {"a": "1"})
		c("… và lời gọi API sau trang vẫn chạy", st == 200)

		def moi(rel):
			return open(os.path.join(server.PUBLIC, rel), "rb").read()

		def lay(rel):
			return goi("GET", f"/assets/bc/bc/{rel}?v=thu")
		view = "views/" + sorted(x for x in os.listdir(os.path.join(server.PUBLIC, "views")) if x.endswith(".js"))[0]
		st, ct, than = lay("lib/api.js")
		c("tệp tĩnh: /assets/bc/bc/lib/api.js đúng nội dung, đúng kiểu", st == 200 and ct == "text/javascript"
			and than == moi("lib/api.js"), (st, ct))
		st, ct, than = goi("GET", f"{goc_tep}/lib/api.js")
		c("… {asset_base}/lib/api.js: cùng tệp đó, qua renderer thật khai ở hooks.py", st == 200 and "javascript" in ct
			and than == moi("lib/api.js"), (st, ct))
		c("tệp không có / thoát khỏi thư mục public → 404", lay("lib/khong-co.js")[0] == 404
			and goi("GET", "/assets/bc/bc/../../hooks.py")[0] == 404)
		for rel in ("lib/api.js", "components/calendar.js", view, "shell.js"):
			os.makedirs(os.path.dirname(os.path.join(cu, rel)), exist_ok=True)
			with open(os.path.join(cu, rel), "w", encoding="utf-8") as f:
				f.write(f"// BẢN CŨ (thử) {rel}\n")
		os.environ["BC_OLD_PUBLIC"] = cu
		dau = lambda rel: f"// BẢN CŨ (thử) {rel}\n".encode()  # noqa: E731
		c("BC_OLD_PUBLIC: lib/* lấy bản CŨ, ở cả hai địa chỉ", lay("lib/api.js")[2] == dau("lib/api.js")
			and goi("GET", f"{goc_tep}/lib/api.js")[2] == dau("lib/api.js"))
		c("… components/* cũng lấy bản CŨ (tab cũ giữ cả hai trong module map)",
			lay("components/calendar.js")[2] == dau("components/calendar.js"))
		c("… views/* và shell.js vẫn là bản MỚI dù bản cũ có tệp cùng tên",
			lay(view)[2] == moi(view) and lay("shell.js")[2] == moi("shell.js"), view)
		c("… tệp lib/ + components/ mà bản cũ không có → bản mới",
			lay("lib/format.js")[2] == moi("lib/format.js") and lay("components/modal.js")[2] == moi("components/modal.js"))
		del os.environ["BC_OLD_PUBLIC"]
		c("bỏ BC_OLD_PUBLIC: mọi thứ lại là bản mới", lay("lib/api.js")[2] == moi("lib/api.js")
			and lay("components/calendar.js")[2] == moi("components/calendar.js"))

		# Cả trang là bản cũ, như tab thật mở từ trước lần cập nhật
		app_cu = os.path.join(cu, "app")
		for rel in ("lib/api.js", "components/calendar.js", view, "shell.js"):
			tep = os.path.join(app_cu, "bc", "public", "bc", rel)
			os.makedirs(os.path.dirname(tep), exist_ok=True)
			with open(tep, "w", encoding="utf-8") as f:
				f.write(dau(rel).decode())
		os.makedirs(os.path.join(app_cu, "bc", "www"))
		with open(os.path.join(app_cu, "bc", "www", "bc.html"), "w", encoding="utf-8") as f:
			f.write("{% block head_include %}{% set bc_v = 1 %}<i>TRANG CŨ</i>{% endblock %}{% block page_content %}{% if no_access %}cấm{% else %}"
				'<script src="/assets/bc/bc/shell.js?v={{ frappe.utils.now() }}"></script>{{ shell_build | tojson }}{% endif %}{% endblock %}')
		with open(os.path.join(app_cu, "bc", "www", "bc.py"), "w", encoding="utf-8") as f:
			f.write('SHELL_BUILD = "bc-cu"\n')
		os.environ["BC_OLD_APP"] = app_cu
		st, _ct, than = goi("GET", "/bc")
		c("BC_OLD_APP: trang, dấu bản lấy ở bản CŨ", st == 200 and "TRANG CŨ".encode() in than and re.search(rb'/assets/bc/bc/shell.js\?v=\d', than)
			and b'"bc-cu"' in than and "cấm".encode() not in than, (st, than[-300:]))
		c("… shell, lib/, components/ là bản CŨ, tệp của màn là bản MỚI", all(lay(x)[2] == dau(x) for x in ("shell.js", "lib/api.js", "components/calendar.js"))
			and lay(view)[2] == moi(view))
	finally:
		os.environ.pop("BC_OLD_PUBLIC", None)
		os.environ.pop("BC_OLD_APP", None)
		if goc_old is not None:
			os.environ["BC_OLD_PUBLIC"] = goc_old
		shutil.rmtree(cu, ignore_errors=True)


# ─── J ─────────────────────────────────────────────────────────────────────
def muc_j():
	print("\nJ. BC_TEST_TX=1: server.serve() và một tiến trình server riêng")
	goc = os.environ.pop("BC_TEST_TX", None)
	try:
		kq = []
		for gia_tri in (None, "0", "", "1"):
			frappe.db.transactional = False
			os.environ.pop("BC_TEST_TX", None)
			if gia_tri is not None:
				os.environ["BC_TEST_TX"] = gia_tri
			server.serve(0).server_close()
			kq.append(frappe.db.transactional)
		c("server.serve(): chỉ BC_TEST_TX=1 mới bật chế độ giao dịch (không đặt / 0 / rỗng: giữ mặc định)",
			kq == [False, False, False, True], kq)
		os.environ.pop("BC_TEST_TX", None)
		server.serve(0).server_close()
		c("… không đặt biến thì serve() giữ chế độ đang có (bộ thử tự bật trước đó)", frappe.db.transactional is True)
	finally:
		os.environ.pop("BC_TEST_TX", None)
		if goc is not None:
			os.environ["BC_TEST_TX"] = goc
		frappe.db.transactional = False

	reset(only=NHO)
	tao_bang()
	nhat_ky = tempfile.TemporaryFile()
	p = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), "serve"],
		cwd=os.path.dirname(os.path.abspath(__file__)), env=dict(os.environ, BC_TEST_TX="1"),
		stdout=subprocess.PIPE, stderr=nhat_ky, text=True)
	try:
		url = p.stdout.readline().strip() if select.select([p.stdout], [], [], 60)[0] else ""
		if not url.startswith("http://127.0.0.1:"):
			nhat_ky.seek(0)
			c("tiến trình server (BC_TEST_TX=1) khởi động và in địa chỉ", False, (url, nhat_ky.read()[-2000:]))
			return
		M = f"{url}/api/method/{TEN_MOD}."
		st, r = server.post(M + "che_do")
		c("tiến trình server với BC_TEST_TX=1: frappe.db.transactional True, kết nối không autocommit",
			st == 200 and r["message"]["transactional"] is True and r["message"]["autocommit"] is False, (st, r))
		st1, _r = server.post(M + "ghi", {"ten": "j-ok"})
		st2, r2 = server.post(M + "ghi", {"ten": "j-417", "loi": "validation"})
		st3, _r = server.post(M + "ghi", {"ten": "j-500", "loi": "loi"})
		c("… lời gọi xong → commit; lỗi 417 / 500 → rollback (soát từ tiến trình này, qua kết nối khác)",
			(st1, st2, st3) == (200, 417, 500) and r2 == loi_json("ValidationError", "Tệp thử không hợp lệ")
			and ten_khac() == {"j-ok"}, (st1, st2, st3, ten_khac()))
		st, r = server.post(M + "che_do")
		c("… after_commit chỉ chạy cho lời gọi đã commit", st == 200 and r["message"]["sau"] == ["j-ok"], (st, r))
		ranh = khoa_duoc(f"ALTER TABLE `{DB}`.`{BANG}` COMMENT = 'thu'")
		c("… giữa hai request server không giữ giao dịch nào", ranh)
		if ranh:
			e = voi_han(60, lambda: (reset(only=NHO), tao_bang()))
			st, r = server.post(M + "ghi", {"ten": "j-sau-seed"})
			c("… nên seed lại DB khi server đang chạy không treo, và server dùng tiếp được DB mới",
				e is None and st == 200 and ten_khac() == {"j-sau-seed"}, (e, st, r))
	finally:
		p.terminate()
		try:
			p.wait(10)
		except subprocess.TimeoutExpired:
			p.kill()
			p.wait(10)
		nhat_ky.close()
	c("tiến trình server đã dừng", p.poll() is not None)


def chay():
	global KHAC, CONG
	KHAC = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", autocommit=True)
	ksql("SET SESSION lock_wait_timeout = 5, innodb_lock_wait_timeout = 5")
	muc_a()
	muc_b()
	muc_c()
	muc_d()
	cai_mod()
	srv = server.start()
	CONG = srv.server_address[1]
	U = srv.url + "/api/method/"
	M = U + TEN_MOD + "."
	try:
		muc_e(M, U)
		muc_f(M)
		muc_g(M)
		muc_h(M)
		muc_i(M)
	finally:
		srv.stop()
		frappe.db.transactional = False
		sys.modules.pop(TEN_MOD, None)
	c("server cùng tiến trình đã dừng: cổng không còn nhận kết nối",
		isinstance(nem(lambda: socket.create_connection(("127.0.0.1", CONG), timeout=2).close(), OSError), OSError))
	muc_j()
	KHAC.close()
	c.done()


if __name__ == "__main__":
	if sys.argv[1:2] == ["serve"]:
		phuc_vu()
	else:
		chay()

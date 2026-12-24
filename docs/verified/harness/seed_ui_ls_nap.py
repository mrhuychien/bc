"""Seed cho kiểm giao diện màn quản trị "Nạp số hệ thống cũ" (#/nap-lich-su, ui_ls_nap.mjs): thế giới thử chung của ls_seed
(khách, mã hàng, hoá đơn hệ thống mới từ 01/05/2026) — màn gọi bc.api.ls_nap thật.

	python3 -B seed_ui_ls_nap.py seed <thư mục>          CHƯA nạp số cũ; ghi các file thử vào <thư mục> (tạm, ngoài repo)
	python3 -B seed_ui_ls_nap.py seed-loaded [<thư mục>]  số cũ đã nạp (mốc 2026-04 do gợi ý), chưa bật cho báo cáo nào
	python3 -B seed_ui_ls_nap.py serve <cổng> [YYYY-MM-DD]   chạy server.py trên DB này với "hôm nay" = ngày đó (không ghi
	                                                      thì 27/10/2026); BC_UI_USER=Administrator → vai quản trị.
	                                                      Chạy cùng env -u BC_OLD_PUBLIC.

Lệnh phụ cho bộ thử, chạy trong lúc máy chủ đang chạy:

	python3 -B seed_ui_ls_nap.py noi-tay khach|hang <tên khách cũ | mã cũ> <mã bản ghi đang dùng | ""> [tu-dong]
	                                                      gán tay một liên kết như người sửa trên form Desk (manual = 1);
	                                                      thêm tu-dong → manual = 0, như dòng máy tự khớp
	python3 -B seed_ui_ls_nap.py giu-khoa                 kết nối thứ hai giữ khoá BC Settings (SELECT … FOR UPDATE) như một
	                                                      lượt nạp khác đang chạy; in "đã khoá", nhả khi stdin đóng

File thử (số bịa của ls_fixture):

	ls.html, ls.json       bộ mặc định, dạng trang HTML và dạng JSON trần (cùng dữ liệu)
	ls_hong.html           có `const RAW=` nhưng JSON bị cắt giữa chừng, trong đó có TEN_KIN
	ls_ten_dai.html        một tên khách dài 230 ký tự (quá mức 200), bắt đầu bằng TEN_KIN
	ls_bo_hop.html         bộ mặc định bỏ nhóm hàng "Hộp" (mã MH13) và khách "Siêu thị thử 04"
	ls_html.html           bộ mặc định, đổi vài tên thành chữ trông như thẻ HTML (phải hiện thành chữ)
	ls_le.json             bộ mặc định thêm ba dòng lẻ ghi sai ngày trước 01/2023 (ls_fixture.LE)
	khop.json              liên kết đúng viết tay của ls_fixture (tên / mã cũ → bản ghi đang dùng | null), để bộ thử tự tính tỷ lệ

DB riêng <BC_TEST_DB>, mặc định bc_test_ls_nap_ui (seed xoá trắng DB này). Không mạng. Tên và số đều bịa.
"""
from __future__ import annotations

import datetime
import json
import os
import sys

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_nap_ui")

TEN_KIN = "Khách kín thử nghiệm 9f3a"  # không được hiện ra màn / console / lời báo lỗi
KHACH_BO, NHOM_BO = "Siêu thị thử 04", "Hộp"
XSS_KHACH = "Khách <img src=x onerror=window.__xss=1> thử"
XSS_HANG = "Hộp <b onclick=window.__xss=2>thử</b> & \"rỗng\""
XSS_NHOM = "Nhóm <i>thử</i> & 'cũ'"
CHO_KHOA = 1  # giây máy chủ thử chờ khoá (site thật: innodb_lock_wait_timeout, mặc định 50)


# ─── File thử ────────────────────────────────────────────────────────────────
def _file_thu(thu_muc: str) -> None:
	import ls_fixture as F
	os.makedirs(thu_muc, exist_ok=True)
	d = F.du_lieu()
	F.ghi_html(d["raw"], thu_muc, "ls.html")
	F.ghi_json(d["raw"], thu_muc, "ls.json")
	F.ghi_json(F.them_dong(d, F.LE)["raw"], thu_muc, "ls_le.json")

	def khach(ten_moi: dict) -> list:
		return [dict(c, name=ten_moi.get(c["name"], c["name"])) for c in d["customers"]]

	def ma_hoa(khach_moi=None, hang_moi=None, dong=None) -> dict:
		return F.ma_hoa(dong or d["rows"], d["months"], khach_moi or d["customers"], hang_moi or d["items"], tinhs=d["tinhs"])

	# Tên quá dài: chỉ đổi danh mục, số liệu giữ nguyên vị trí
	dai = (TEN_KIN + " " + "x" * 230)[:230]
	raw = json.loads(json.dumps(d["raw"]))
	raw["custs"][raw["custs"].index("Khách thử 003")] = dai
	F.ghi_html(raw, thu_muc, "ls_ten_dai.html")

	# JSON bị cắt: khối RAW có tên khách rồi đứt giữa mảng
	raw["custs"][0] = TEN_KIN
	chu = F.trang_html(raw)
	dau = chu.index("const RAW=")
	with open(os.path.join(thu_muc, "ls_hong.html"), "w", encoding="utf-8", newline="\n") as f:
		f.write(chu[:chu.index(TEN_KIN, dau) + len(TEN_KIN) + 200] + "\n</script></body></html>\n")

	bo = {h["code"] for h in d["items"] if h["group"] == NHOM_BO}
	F.ghi_html(ma_hoa([c for c in d["customers"] if c["name"] != KHACH_BO], [h for h in d["items"] if h["code"] not in bo],
		[r for r in d["rows"] if r["customer"] != KHACH_BO and r["item"] not in bo]), thu_muc, "ls_bo_hop.html")

	doi_khach = {"Khách thử Lan": XSS_KHACH}
	F.ghi_html(ma_hoa(khach(doi_khach), [dict(h, name=XSS_HANG if h["group"] == NHOM_BO else h["name"],
		group=XSS_NHOM if h["group"] == NHOM_BO else h["group"]) for h in d["items"]],
		[dict(r, customer=doi_khach.get(r["customer"], r["customer"])) for r in d["rows"]]), thu_muc, "ls_html.html")

	with open(os.path.join(thu_muc, "khop.json"), "w", encoding="utf-8") as f:
		json.dump({"khach": F.KHOP_KHACH, "hang": F.KHOP_HANG}, f, ensure_ascii=False)


# ─── DB ──────────────────────────────────────────────────────────────────────
def seed(da_nap: bool, thu_muc: str | None) -> None:
	import ls_seed as S
	import frappe
	S.world(live=True, publish=False, cutover="2026-04")
	if not da_nap:
		from bc.api import ls_nap
		cu, frappe.session.user = frappe.session.user, "Administrator"
		try:
			ls_nap.clear()
		finally:
			frappe.session.user = cu
	frappe.db.commit()
	frappe.cache().store.clear()
	if thu_muc:
		_file_thu(thu_muc)
	dem = lambda bang: frappe.db.sql(f"SELECT COUNT(*) FROM `tab{bang}`")[0][0]  # noqa: E731
	print(f"{'seed-loaded' if da_nap else 'seed'}: {dem('BC Sales History')} dòng số cũ · {dem('Sales Invoice')} hoá đơn"
		+ (f" · file thử: {', '.join(sorted(os.listdir(thu_muc)))}" if thu_muc else ""))


def noi_tay(loai: str, cu: str, moi: str, tay: int = 1) -> None:
	import frappe
	bang, khoa, cot = {"khach": ("BC Sales History Customer", "customer_name", "customer"),
		"hang": ("BC Sales History Item", "item_code", "item")}[loai]
	ten = [n for n, k in frappe.db.sql(f"SELECT name, `{khoa}` FROM `tab{bang}`") if k == cu]  # so từng ký tự
	assert len(ten) == 1, f"có {len(ten)} dòng mang tên / mã này"
	frappe.db.sql(f"UPDATE `tab{bang}` SET `{cot}` = %s, manual = %s WHERE name = %s", (moi or None, tay, ten[0]))
	print(ten[0])


def giu_khoa() -> None:
	import pymysql
	from paths import DB, SOCK
	con = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=DB, autocommit=False)
	con.cursor().execute("SELECT field, value FROM `tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE")
	print("đã khoá", flush=True)
	sys.stdin.read()
	con.rollback()
	con.close()


# ─── Máy chủ ─────────────────────────────────────────────────────────────────
def _nhu_v16() -> None:
	"""Ba điều bộ giả chưa làm: chờ khoá quá lâu (1205) / deadlock (1213, 1020) thành frappe.QueryTimeoutError /
	QueryDeadlockError như frappe/database/database.py v16 (xem đầu test_ls_nap.py); mỗi kết nối chỉ chờ khoá CHO_KHOA giây
	(SET SESSION — không đụng cấu hình chung của MariaDB), để bộ thử không phải đợi 50 giây; và tên bản ghi mới (dòng
	Version) không trùng với tiến trình khác trên cùng DB — bộ giả đếm lại từ 1 trong mỗi tiến trình, site thật đặt tên
	ngẫu nhiên."""
	import time
	import frappe
	import pymysql
	frappe._NewDoc.seq = 10_000_000 + int(time.time()) % 80_000_000
	for ten in ("QueryTimeoutError", "QueryDeadlockError"):
		if not hasattr(frappe, ten):
			setattr(frappe, ten, type(ten, (Exception,), {"__module__": "frappe.exceptions"}))
	lop = type(frappe.db)
	sql_goc, noi_goc = lop.sql, lop.connect

	def sql(self, query, *a, **k):   # chuyển nguyên tham số: không truyền values và truyền None là hai chuyện khác nhau
		try:
			return sql_goc(self, query, *a, **k)
		except pymysql.err.MySQLError as e:
			so = e.args[0] if e.args else None
			if so in (1213, 1020):
				raise frappe.QueryDeadlockError(e) from e
			if so == 1205:
				raise frappe.QueryTimeoutError(e) from e
			raise

	def connect(self, *a, **k):
		noi_goc(self, *a, **k)
		self.conn.cursor().execute(f"SET SESSION innodb_lock_wait_timeout = {CHO_KHOA}")

	lop.sql, lop.connect = sql, connect


def _dong_ho() -> None:
	"""Giờ của máy chủ thử (frappe.utils.now) chạy từ 10:30 theo giờ thật: hai lượt nạp cùng một file phải khác giờ nạp,
	dòng vừa sửa phải có `modified` mới hơn — như site thật. Ngày vẫn là FAKE_TODAY."""
	import time
	import frappe.utils as u
	goc = time.monotonic()
	u.now_datetime = lambda: (datetime.datetime.combine(u.FAKE_TODAY, u.FAKE_NOW_TIME)
		+ datetime.timedelta(seconds=time.monotonic() - goc))


def serve(cong: int, ngay: str | None) -> None:
	import server
	import frappe
	import frappe.utils
	_nhu_v16()
	_dong_ho()
	if ngay:
		frappe.utils.FAKE_TODAY = datetime.date.fromisoformat(ngay)
	frappe.session.user = os.environ.get("BC_UI_USER") or frappe.session.user
	server.H.timeout = 2  # kết nối Chrome mở sẵn rồi để không: đừng giữ máy chủ một luồng (như seed_ui_ls.py)
	srv = server.serve(cong)
	print(f"http://127.0.0.1:{srv.server_address[1]}/bc hôm nay={frappe.utils.nowdate()} vai={frappe.session.user}",
		flush=True)
	srv.serve_forever()


if __name__ == "__main__":
	lenh, ts = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
	if lenh == "seed" and len(ts) == 1:
		seed(False, ts[0])
	elif lenh == "seed-loaded" and len(ts) <= 1:
		seed(True, ts[0] if ts else None)
	elif lenh == "noi-tay" and ts[0:1] in (["khach"], ["hang"]) and (len(ts) == 3 or ts[3:] == ["tu-dong"]):
		noi_tay(*ts[:3], tay=int(len(ts) == 3))
	elif lenh == "giu-khoa" and not ts:
		giu_khoa()
	elif lenh == "serve" and len(ts) in (1, 2):
		serve(int(ts[0]), ts[1] if len(ts) == 2 else None)
	else:
		sys.exit("dùng: seed_ui_ls_nap.py seed <thư mục> | seed-loaded [<thư mục>] | serve <cổng> [YYYY-MM-DD]"
			" | noi-tay khach|hang <cũ> <mới> [tu-dong] | giu-khoa")

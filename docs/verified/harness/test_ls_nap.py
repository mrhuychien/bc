"""Bộ thử bc.api.ls_nap (nạp số hệ thống cũ, các nút quản trị) + phần 1 của bc.api._ls (cấu hình, có dùng được hay
không, kênh / loại hàng của nhãn cũ) — đặc tả §3.1–§3.2, §4, §5.2, §5.3.

Hai DB riêng: <BC_TEST_DB> (mặc định bc_test_ls_nap; chế độ autocommit của bộ giả) và <BC_TEST_DB_TX> (mặc định
<BC_TEST_DB>_tx; chế độ giao dịch THẬT, chạy trong tiến trình con `test_ls_nap.py tx`: rollback, khoá FOR UPDATE, kết
nối thứ hai, ảnh chụp REPEATABLE READ cũ). Số kỳ vọng viết tay, hoặc tính lại từ dòng TRẦN của ls_fixture bằng các hàm
nhỏ trong file này — không gọi code đang thử để ra kỳ vọng. HTTP: server.py chạy ngay trong tiến trình (cổng trống bất
kỳ, cả ở tiến trình con). File thử ghi vào thư mục tạm, không vào repo. Không lượt nào ra mạng.

Như Frappe v16 thật, lỗi khoá của MariaDB (1205 / 1213 / 1020) thành frappe.QueryTimeoutError / QueryDeadlockError:
bộ giả để nguyên lỗi pymysql nên file này bọc _DB.sql (xem _sql_nhu_v16).

Chạy: BC_TEST_DB=bc_test_ls_nap [BC_TEST_DB_TX=bc_test_ls_nap_tx] python3 -B test_ls_nap.py
"""
import ast
import contextlib
import copy
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import unicodedata

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_nap")  # DB riêng; tiến trình con dùng <DB>_tx

from seed import Check, bc_settings, drop_doctype, insert, reset, single  # noqa: E402

import pymysql  # noqa: E402

import frappe  # noqa: E402  (giả)
import ls_fixture as F  # noqa: E402
import schema  # noqa: E402
import server  # noqa: E402
from paths import BC_ROOT, DB, SOCK  # noqa: E402

from bc.api import _ls, ls_nap  # noqa: E402
from bc.api._ls_doc import KHONG_THAY  # noqa: E402
from bc.bc.doctype.bc_sales_history_customer.bc_sales_history_customer import BCSalesHistoryCustomer  # noqa: E402
from bc.bc.doctype.bc_sales_history_item.bc_sales_history_item import BCSalesHistoryItem  # noqa: E402

# ─── Như Frappe v16: lỗi khoá của MariaDB → frappe.QueryTimeoutError / QueryDeadlockError ───────────────────────
# frappe/database/database.py Database.sql: `elif self.is_deadlocked(e): raise frappe.QueryDeadlockError(e) from e`,
# `elif self.is_timedout(e): raise frappe.QueryTimeoutError(e) from e`; frappe/database/mariadb/database.py:
# is_deadlocked = mã 1213 (ER.LOCK_DEADLOCK) hoặc 1020 (ER.CHECKREAD — "Snapshot isolation is also treated as deadlock
# from User POV"), is_timedout = 1205 (ER.LOCK_WAIT_TIMEOUT); hai lớp lỗi ở frappe/exceptions.py. Bộ giả
# (frappe/__init__.py, ngoài phần việc này) để nguyên lỗi pymysql → bọc _DB.sql tại đây cho giống bản thật.
for _ten in ("QueryTimeoutError", "QueryDeadlockError"):
	if not hasattr(frappe, _ten):
		setattr(frappe, _ten, type(_ten, (Exception,), {"__module__": "frappe.exceptions"}))
_SQL_GIA = type(frappe.db).sql


def _sql_nhu_v16(self, query, *a, **k):  # chuyển nguyên tham số: "không truyền values" khác "values=None" (như v16)
	try:
		return _SQL_GIA(self, query, *a, **k)
	except pymysql.err.MySQLError as e:
		so = e.args[0] if e.args else None
		if so in (1213, 1020):
			raise frappe.QueryDeadlockError(e) from e
		if so == 1205:
			raise frappe.QueryTimeoutError(e) from e
		raise


if not getattr(_SQL_GIA, "nhu_v16", False):
	_sql_nhu_v16.nhu_v16 = True
	type(frappe.db).sql = _sql_nhu_v16

DB_TX = os.environ.get("BC_TEST_DB_TX") or DB + "_tx"  # DB của tiến trình con (chế độ giao dịch)
CONG, CONG_TX = 0, 0  # 0 = cổng trống bất kỳ (nhiều bộ thử chạy cùng lúc không giành cổng)
BANG = ["BC Tet Date", "BC Sales History", "BC Sales History Customer", "BC Sales History Item", "Customer",
	"Customer Group", "Item", "Item Group", "Sales Invoice", "Version"]
FACT, KH, MH = "BC Sales History", "BC Sales History Customer", "BC Sales History Item"
ADMIN, VIEWER, SM = "Administrator", "viewer@example.com", "sm@example.com"
POISON = "ZQXPOISON"
LUC = "2026-10-27 10:30:00.000000"  # frappe.utils.now() của bộ giả
TMP = tempfile.mkdtemp(prefix="bc_ls_nap_")
# Cây Customer Group của test_channel (chép tay): name, parent, lft, rgt — không có giá trị PKD Settings → dò từ khoá
CAY_NHOM = [("All Customer Groups", None, 1, 20), ("Nhà phân phối", "All Customer Groups", 2, 5),
	("NPP", "Nhà phân phối", 3, 4), ("Siêu thị", "All Customer Groups", 6, 9), ("Co.op", "Siêu thị", 7, 8),
	("Du lịch", "All Customer Groups", 10, 11), ("Showroom", "All Customer Groups", 12, 15),
	("Showroom HN", "Showroom", 13, 14), ("Khách lẻ", "All Customer Groups", 16, 17)]
KENH_CU = {"NPP": "npp", "MT": "mt", "Du lịch": "dulich", "Showroom": "showroom", "Khác": "khac"}  # viết tay
NHAN_KENH = {"npp": "NPP", "mt": "MT", "dulich": "Du lịch", "showroom": "Showroom", "khac": "Khác"}
LOAI_CU = {"Hàng TTết": "tet", "Hàng truyền thống": "traditional", "Sản phẩm": "other", "Hộp": "other"}  # viết tay
TAM, TAM2, TAM_SONG = "Siêu thị thử Tam", "Siêu thị thử Tâm", "Siêu thị thử Tấm"
LAN, A = "Khách thử Lan", "NPP Thử Nghiệm A"
RONG = {"ready": False, "busy": False, "state": None, "available": False, "in_reports": False, "cutover": None,
	"cutover_by": None, "info": None, "months": [],
	"totals": {"sales": 0, "returns": 0, "net": 0, "qty": 0}, "years": [], "regular_from": None, "early": None,
	"late": None, "live_first": None, "overlap": [],
	"match": {"customers": {"total": 0, "linked": 0, "manual": 0, "share": None},
		"items": {"total": 0, "linked": 0, "manual": 0, "share": None}, "unlinked_customers": [], "unlinked_items": []},
	"groups": [], "kinds": []}
PP = ("preview", "commit", "get_status", "set_cutover", "set_in_reports", "set_kind", "rematch", "clear")
c = Check()
KHAC = None  # (tiến trình con) kết nối thứ hai, autocommit: chỉ thấy thứ đã commit


# ─── Tiện ích ────────────────────────────────────────────────────────────────
def trang(raw) -> bytes:
	return F.trang_html(raw).encode("utf-8")


def sha(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def goi(fn, *a, tep=None, ten="bang_cu.html", **k):
	"""fn(*a, **k) trong một request giả (tep = bytes của ô "file"; None = request không có file) → (kết quả, lỗi)."""
	files = None if tep is None else {"file": (ten, tep)}
	with frappe.fake_request(files=files, cmd=f"bc.api.ls_nap.{fn.__name__}"):
		try:
			return fn(*a, **k), None
		except Exception as e:  # noqa: BLE001
			return None, e


def nap(b: bytes, cutover=None):
	"""Như màn quản trị: preview rồi commit cùng file, kèm state của lần kiểm → (kết quả commit, lỗi)."""
	pv, loi = goi(ls_nap.preview, tep=b)
	if loi is not None:
		return None, loi
	return goi(ls_nap.commit, pv["sha256"], cutover, pv["state"], tep=b)


def gio(h, m, s=0) -> None:
	"""Chỉnh đồng hồ của bộ giả (frappe.utils.now): giờ nạp, `modified` của dòng vừa sửa. Mặc định 10:30."""
	frappe.utils.FAKE_NOW_TIME = datetime.time(h, m, s)


def la_loi(loi, *chua) -> bool:
	"""Lỗi ValidationError (417) có đủ các đoạn chữ."""
	return isinstance(loi, frappe.ValidationError) and all(x in str(loi) for x in chua)


def q(sql, values=None, cur=None) -> list:
	if cur is None:
		return [tuple(r) for r in (frappe.db.sql(sql) if values is None else frappe.db.sql(sql, values))]
	cur.execute(sql, values)
	return [tuple(r) for r in cur.fetchall()]


def anh(cur=None) -> dict:
	"""Ảnh mọi thứ bộ nạp có thể đổi: ba bảng (mọi cột), bốn ô ls_*, số dòng Version. cur: đọc qua kết nối khác."""
	out = {b: q(f"SELECT * FROM `tab{b}` ORDER BY name", cur=cur) for b in (FACT, KH, MH)}
	out["ls"] = q("SELECT field, value FROM `tabSingles` WHERE doctype = 'BC Settings' AND field IN "
		"('ls_cutover', 'ls_in_reports', 'ls_kind_map', 'ls_info') ORDER BY field", cur=cur)
	out["version"] = q("SELECT COUNT(*) FROM `tabVersion`", cur=cur)
	return out


GHI = {"insert", "update", "delete", "replace", "create", "alter", "drop", "truncate", "rename"}
TU_COMMIT = {"create", "alter", "drop", "truncate", "rename", "commit", "rollback", "start", "begin", "savepoint",
	"release", "lock", "unlock"}


def dau(sql) -> str:
	return (str(sql).split(None, 1) or [""])[0].lower()


def lenh_ghi(tu: int) -> list:
	return [x for x in frappe.db.queries[tu:] if dau(x) in GHI]


def ls_luu() -> dict:
	return dict(q("SELECT field, value FROM `tabSingles` WHERE doctype = 'BC Settings' AND field IN "
		"('ls_cutover', 'ls_in_reports', 'ls_kind_map', 'ls_info')"))


def versions() -> list:
	return [(r, d, json.loads(x)["changed"]) for r, d, x in q("SELECT ref_doctype, docname, data FROM `tabVersion` "
		"ORDER BY name")]


def dong_so() -> list:
	return [(n, str(p), k, m, int(s), int(r), int(h), int(t)) for n, p, k, m, s, r, h, t in q(
		f"SELECT name, period, customer, item, sales, returns, qty, cartons FROM `tab{FACT}` ORDER BY name")]


def dong_khach() -> list:
	return [(n, a, g, p, t, lk or None, int(m)) for n, a, g, p, t, lk, m in q(
		f"SELECT name, customer_name, old_group, old_province, province, customer, manual FROM `tab{KH}` ORDER BY name")]


def dong_hang() -> list:
	return [(n, a, b, g, float(h), lk or None, int(m)) for n, a, b, g, h, lk, m in q(
		f"SELECT name, item_code, item_name, old_group, boxes_per_carton, item, manual FROM `tab{MH}` ORDER BY name")]


def lien_ket_khach() -> dict:
	return {a: (lk or None, int(m)) for a, lk, m in q(f"SELECT customer_name, customer, manual FROM `tab{KH}`")}


def lien_ket_hang() -> dict:
	return {a: (lk or None, int(m)) for a, lk, m in q(f"SELECT item_code, item, manual FROM `tab{MH}`")}


def dem(bang) -> int:
	return q(f"SELECT COUNT(*) FROM `tab{bang}`")[0][0]


def ten_dong(bang, cot, khoa) -> str:
	"""name của dòng có cột `cot` Y HỆT `khoa` — so bằng Python: collation của MariaDB coi "Tam" = "Tâm"."""
	ds = [n for n, k in q(f"SELECT name, `{cot}` FROM `tab{bang}`") if k == khoa]
	assert len(ds) == 1, (bang, khoa, ds)
	return ds[0]


def sua_tay(bang, khoa, lk) -> str:
	"""Như quản trị sửa liên kết trên form Desk (controller đặt manual = 1), ghi theo khoá chính."""
	cot_khoa, cot_lk = ("customer_name", "customer") if bang == KH else ("item_code", "item")
	n = ten_dong(bang, cot_khoa, khoa)
	frappe.db.sql(f"UPDATE `tab{bang}` SET `{cot_lk}` = %s, manual = 1, modified = %s WHERE name = %s",
		(lk, frappe.utils.now(), n))
	return n


def bo_dau_tay() -> None:
	"""Như quản trị bỏ dấu "Sửa tay" của mọi dòng trên form Desk (controller xoá trống luôn liên kết), ghi bằng SQL."""
	frappe.db.sql(f"UPDATE `tab{KH}` SET manual = 0, customer = NULL WHERE manual = 1")
	frappe.db.sql(f"UPDATE `tab{MH}` SET manual = 0, item = NULL WHERE manual = 1")


O_LINK = {"Customer": (KH, "customer"), "Item": (MH, "item")}


def _sua_o_link(dt, cu, moi) -> None:
	"""Đúng câu lệnh frappe/model/rename_doc.py (v16, update_link_field_values) chạy cho mỗi ô Link trỏ tới bản ghi bị đổi
	tên / gộp: thẳng vào DB, không qua controller, không đụng `manual`."""
	parent, docfield = O_LINK[dt]
	frappe.db.set_value(parent, {docfield: cu}, docfield, moi, update_modified=False)


def doi_ten(dt, cu, moi, **doi) -> None:
	"""Đổi tên một Customer / Item trên ERPNext: đổi khoá chính, sửa mọi ô Link; doi = các ô ERPNext đổi theo
	(customer_name khi đặt mã theo tên khách; item_code)."""
	frappe.db.sql(f"UPDATE `tab{dt}` SET name = %s WHERE name = %s", (moi, cu))
	_sua_o_link(dt, cu, moi)
	if doi:
		frappe.db.set_value(dt, moi, doi)


def gop(dt, cu, vao) -> None:
	"""Gộp bản ghi `cu` vào `vao` (rename_doc merge=True): sửa mọi ô Link rồi xoá bản ghi cũ."""
	_sua_o_link(dt, cu, vao)
	frappe.db.sql(f"DELETE FROM `tab{dt}` WHERE name = %s", (cu,))


def luu_desk(bang, khoa, **doi) -> None:
	"""Lưu form Desk của một dòng cũ với các ô `doi` đổi: validate() thật của controller → UPDATE → on_update()."""
	cls, cot_khoa, cot_lk = ((BCSalesHistoryCustomer, "customer_name", "customer") if bang == KH
		else (BCSalesHistoryItem, "item_code", "item"))
	n = ten_dong(bang, cot_khoa, khoa)
	lk, tay = q(f"SELECT `{cot_lk}`, manual FROM `tab{bang}` WHERE name = %s", (n,))[0]
	truoc = {"doctype": bang, "name": n, cot_khoa: khoa, cot_lk: lk, "manual": tay}
	x = cls({**truoc, **doi})
	x.get_doc_before_save = lambda: truoc
	x.validate()
	frappe.db.sql(f"UPDATE `tab{bang}` SET `{cot_lk}` = %s, manual = %s, modified = %s WHERE name = %s",
		(x.get(cot_lk), x.manual, frappe.utils.now(), n))
	x.on_update()


# ─── Kỳ vọng tính ĐỘC LẬP từ dòng trần ──────────────────────────────────────
def xep_file(d) -> list:
	"""Dòng trần theo thứ tự trong file: vị trí tháng, khách, mã (ls_fixture.ma_hoa xếp như vậy)."""
	vt_t = {t: i for i, t in enumerate(d["months"])}
	vt_k = {x["name"]: i for i, x in enumerate(d["customers"])}
	vt_h = {x["code"]: i for i, x in enumerate(d["items"])}
	return sorted(d["rows"], key=lambda r: (vt_t[r["month"]], vt_k[r["customer"]], vt_h[r["item"]]))


def ky_vong_so(d) -> list:
	vt_k = {x["name"]: i for i, x in enumerate(d["customers"], 1)}
	vt_h = {x["code"]: i for i, x in enumerate(d["items"], 1)}
	return [(f"LS-{k:07d}", r["month"] + "-01", f"LSK-{vt_k[r['customer']]:05d}", f"LSM-{vt_h[r['item']]:05d}",
		r["sales"], r["returns"], r["qty"], r["cartons"]) for k, r in enumerate(xep_file(d), 1)]


def ky_vong_khach(d, lk=None, tay=()) -> list:
	lk = F.KHOP_KHACH if lk is None else lk
	return [(f"LSK-{i:05d}", x["name"], x["group"], x["province"], F.TINH_MOI[x["name"]], lk[x["name"]],
		1 if x["name"] in tay else 0) for i, x in enumerate(d["customers"], 1)]


def ky_vong_hang(d, lk=None, tay=()) -> list:
	lk = F.KHOP_HANG if lk is None else lk
	return [(f"LSM-{i:05d}", x["code"], x["name"], x["group"], float(x["per_carton"] or 0), lk[x["code"]],
		1 if x["code"] in tay else 0) for i, x in enumerate(d["items"], 1)]


def cong(rows) -> dict:
	s, t = sum(r["sales"] for r in rows), sum(r["returns"] for r in rows)
	return {"sales": s, "returns": t, "net": s - t, "qty": sum(r["qty"] for r in rows),
		"cartons": sum(r["cartons"] for r in rows)}


def theo_thang(rows) -> list:
	g = {}
	for r in rows:
		x = g.setdefault(r["month"], [0, 0, 0])
		x[0] += r["sales"]
		x[1] += r["returns"]
		x[2] += r["qty"]
	return [(t, *v) for t, v in sorted(g.items())]


def nam_tc(rows) -> list:
	"""Năm TC bắt đầu tháng 5 (seed.bc_settings): khoá = năm dương lịch của tháng 5."""
	g = {}
	for r in rows:
		y, m = int(r["month"][:4]), int(r["month"][5:7])
		x = g.setdefault(y if m >= 5 else y - 1, [0, 0, 0])
		x[0] += r["sales"]
		x[1] += r["returns"]
		x[2] += r["qty"]
	return [{"fy": fy, "label": f"{fy}–{(fy + 1) % 100:02d}", "start": f"{fy}-05-01", "end": f"{fy + 1}-04-30",
		"sales": s, "returns": t, "net": s - t, "qty": h} for fy, (s, t, h) in sorted(g.items())]


def pct(a, b):
	return round(a / b * 100, 1) if b else None


def sau(rows, moc):
	x = [r for r in rows if r["month"] > moc]
	if not x:
		return None
	s, t = sum(r["sales"] for r in x), sum(r["returns"] for r in x)
	return {"first": min(r["month"] for r in x), "last": max(r["month"] for r in x), "sales": s, "returns": t,
		"net": s - t}


def ky_vong_khop(d, lk_k, lk_h, tay_k=(), tay_h=(), trong_k=(), trong_h=(), a="2024-05", b="2026-04") -> dict:
	"""match của get_status: tỷ lệ theo Thực bán (khách) / hộp (mã) của các tháng a..b; danh sách chưa khớp bỏ dòng
	sửa tay để trống (trong_*) và mã giả."""
	vt_k = {x["name"]: i for i, x in enumerate(d["customers"], 1)}
	vt_h = {x["code"]: i for i, x in enumerate(d["items"], 1)}
	ten_h = {x["code"]: x["name"] for x in d["items"]}
	net = {x["name"]: 0 for x in d["customers"]}
	hop = {x["code"]: 0 for x in d["items"]}
	for r in d["rows"]:
		if a <= r["month"] <= b:
			net[r["customer"]] += r["net"]
			hop[r["item"]] += r["qty"]
	chua_k = sorted(({"name": f"LSK-{vt_k[n]:05d}", "customer": n, "net": v} for n, v in net.items()
		if not lk_k[n] and n not in trong_k), key=lambda x: (-x["net"], x["name"]))
	chua_h = sorted(({"name": f"LSM-{vt_h[m]:05d}", "item_code": m, "item_name": ten_h[m], "qty": v}
		for m, v in hop.items() if not lk_h[m] and m not in trong_h and m != "(không rõ)"),
		key=lambda x: (-x["qty"], x["name"]))
	return {
		"customers": {"total": len(net), "linked": sum(1 for n in net if lk_k[n]), "manual": len(tay_k),
			"share": pct(sum(v for n, v in net.items() if lk_k[n]), sum(net.values()))},
		"items": {"total": len(hop), "linked": sum(1 for m in hop if lk_h[m]), "manual": len(tay_h),
			"share": pct(sum(v for m, v in hop.items() if lk_h[m]), sum(hop.values()))},
		"unlinked_customers": chua_k[:30], "unlinked_items": chua_h[:30],
	}


def ky_vong_nhom(d, b="2026-04", kenh=None, a="") -> list:
	"""groups của get_status: Thực bán các tháng a..b (a "" = từ đầu)."""
	kenh = KENH_CU if kenh is None else kenh
	nhom_cua = {x["name"]: x["group"] for x in d["customers"]}
	g = {}
	for x in d["customers"]:
		g.setdefault(x["group"], [0, 0])[0] += 1
	for r in d["rows"]:
		if a <= r["month"] <= b:
			g[nhom_cua[r["customer"]]][1] += r["net"]
	tong = sum(v[1] for v in g.values())
	return [{"old_group": k, "channel": kenh[k], "channel_label": NHAN_KENH[kenh[k]], "customers": v[0],
		"share": pct(v[1], tong)} for k, v in sorted(g.items(), key=lambda x: (-x[1][1], x[0]))]


def ky_vong_loai(d, lk_h, b="2026-04", ghi_de=None, a="") -> list:
	"""kinds của get_status: Bán ra các tháng a..b (a "" = từ đầu)."""
	ghi_de = ghi_de or {}
	nhom_cua = {x["code"]: x["group"] for x in d["items"]}
	g = {}
	for x in d["items"]:
		v = g.setdefault(x["group"], [0, 0, 0])
		v[0] += 1
		v[1] += 0 if lk_h[x["code"]] else 1
	for r in d["rows"]:
		if a <= r["month"] <= b:
			g[nhom_cua[r["item"]]][2] += r["sales"]
	tong = sum(v[2] for v in g.values())
	return [{"old_group": k, "kind": ghi_de.get(k, LOAI_CU[k]), "default_kind": LOAI_CU[k], "overridden": k in ghi_de,
		"items": v[0], "unlinked": v[1], "share": pct(v[2], tong)}
		for k, v in sorted(g.items(), key=lambda x: (-x[1][2], x[0]))]


# ─── Thế giới thử ────────────────────────────────────────────────────────────
def the_gioi():
	"""DB mới: BC Settings (năm TC từ tháng 5, nhóm Tết / truyền thống mặc định) + bản ghi đang dùng của ls_fixture."""
	reset(only=BANG)
	bc_settings()
	for n, p, l, r in CAY_NHOM:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=l, rgt=r,
			is_group=int(r - l > 1))
	for k in F.SONG_KHACH:
		insert("Customer", **k)
	for g in ("Hàng Tết", "Hàng truyền thống", "Sản phẩm khác"):
		insert("Item Group", name=g, item_group_name=g)
	for h in F.SONG_HANG:
		insert("Item", item_code=h["name"], **h)
	frappe.cache().store.clear()


def bien_the(d, rows=None, customers=None, items=None) -> dict:
	"""Một bộ khác dựng từ bộ `d` (dòng / danh mục thay được) → {raw, rows, months, customers, items}."""
	rows = d["rows"] if rows is None else rows
	customers = d["customers"] if customers is None else customers
	items = d["items"] if items is None else items
	co = {r["month"] for r in rows}
	months = [t for t in d["months"] if t in co]
	return {"raw": F.ma_hoa(rows, months, customers, items), "rows": rows, "months": months, "customers": customers,
		"items": items}


def bo_lo(so_dong, so_khach, so_ma) -> dict:
	"""Bộ tự dựng có ĐÚNG so_dong dòng trong một tháng (so_khach × so_ma, đủ thì dừng) — thử ranh giới mẻ 500."""
	customers = [{"name": f"Khách lô {i:04d}", "group": "NPP", "province": "Hà Nội"} for i in range(so_khach)]
	items = [{"code": f"LO-{i:02d}", "name": f"Hàng lô {i:02d}", "group": "Sản phẩm", "per_carton": 10}
		for i in range(so_ma)]
	rows = []
	for kh in customers:
		for mh in items:
			if len(rows) < so_dong:
				k = len(rows)
				rows.append(F.dong("2025-01", kh["name"], mh["code"], (k + 1) * 1000, (k % 3) * 1000, k + 1, k % 2))
	assert len(rows) == so_dong
	return bien_the({"months": ["2025-01"]}, rows, customers, items)


def ten_cua(d) -> list:
	return [x["name"] for x in d["customers"]] + [x["code"] for x in d["items"]] + [x["name"] for x in d["items"]]


def lo_ra(text, ten_ds) -> list:
	"""Tên (so dạng NFC) hoặc POISON xuất hiện trong text."""
	t = unicodedata.normalize("NFC", str(text))
	return [x for x in [*ten_ds, POISON] if x and unicodedata.normalize("NFC", x) in t]


def thong_bao(body) -> str:
	"""Thân trả về của server.py → chữ đã giải mã (_server_messages là JSON lồng JSON, chữ Việt bị \\u-escape)."""
	if not isinstance(body, dict):
		return str(body)
	ra = [json.dumps(body, ensure_ascii=False)]
	try:
		ra += [json.loads(m).get("message", "") for m in json.loads(body.get("_server_messages") or "[]")]
	except (TypeError, ValueError, AttributeError):
		pass
	return "\n".join(ra)


def no(fn, *a):
	"""Chạy fn(*a) → None, hoặc exception nó ném."""
	try:
		fn(*a)
	except BaseException as e:  # noqa: BLE001  (SystemExit cũng bắt)
		return e
	return None


# ═══ A. Kiểm tĩnh ════════════════════════════════════════════════════════════
def cay(rel):
	p = os.path.join(BC_ROOT, rel)
	with open(p, encoding="utf-8") as f:
		return ast.parse(f.read(), p)


def la_whitelist(dec) -> bool:
	f = dec.func if isinstance(dec, ast.Call) else dec
	return (isinstance(f, ast.Attribute) and f.attr == "whitelist") or (isinstance(f, ast.Name) and f.id == "whitelist")


def chi_post(dec) -> bool:
	return (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "whitelist"
		and isinstance(dec.func.value, ast.Name) and dec.func.value.id == "frappe" and not dec.args
		and len(dec.keywords) == 1 and dec.keywords[0].arg == "methods"
		and isinstance(dec.keywords[0].value, (ast.List, ast.Tuple))
		and [getattr(e, "value", None) for e in dec.keywords[0].value.elts] == ["POST"])


def than(fn) -> list:
	b = fn.body
	if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) and isinstance(b[0].value.value, str):
		return b[1:]
	return b


def goi_ten(node):
	if isinstance(node, ast.Call):
		f = node.func
		return f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
	return None


def docstrings(tree) -> set:
	ra = set()
	for n in ast.walk(tree):
		if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
			b = n.body[0]
			if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str):
				ra.add(id(b.value))
	return ra


GOI_SQL = {"sql", "sql_list", "sql_ddl", "multisql"}
SQL_CAM = re.compile(r"(?i)\b(truncate|create|alter|drop|rename|commit|rollback|savepoint|begin)\b"
	r"|\bstart\s+transaction\b|\block\s+tables?\b|\bset\s+(session\s+)?autocommit\b")


def chuoi_sql(tree) -> list:
	"""Chữ của đối số đầu mọi lời gọi .sql(…) / .sql_list(…) …: hằng chuỗi, f-string (chỉ phần hằng, phần {…} thành
	một dấu cách), phép + giữa các phần đó — câu SQL thật, không phải mọi chuỗi trong file."""
	def chu(n) -> str:
		if isinstance(n, ast.Constant) and isinstance(n.value, str):
			return n.value
		if isinstance(n, ast.JoinedStr):
			return "".join(chu(v) if isinstance(v, ast.Constant) else " " for v in n.values)
		if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
			return chu(n.left) + " " + chu(n.right)
		return " "
	return [chu(n.args[0]) for n in ast.walk(tree) if isinstance(n, ast.Call) and n.args
		and isinstance(n.func, ast.Attribute) and n.func.attr in GOI_SQL]


def phan_a():
	print("A. Kiểm tĩnh (AST): POST + guard quản trị, không commit / DDL trên đường request, module thuần")
	t = cay("bc/api/ls_nap.py")
	fns = {n.name: n for n in t.body if isinstance(n, ast.FunctionDef)}
	wl = {k: v for k, v in fns.items() if any(la_whitelist(d) for d in v.decorator_list)}
	c("ls_nap: đúng tám method whitelisted", set(wl) == set(PP), sorted(wl))
	sai = [k for k, f in wl.items() if not (len(f.decorator_list) == 1 and chi_post(f.decorator_list[0]))]
	c("… mỗi method đúng MỘT decorator @frappe.whitelist(methods=[\"POST\"])", not sai, sai)
	sai = [k for k, f in wl.items() if not (than(f) and isinstance(than(f)[0], ast.Expr)
		and isinstance(than(f)[0].value, ast.Call) and isinstance(than(f)[0].value.func, ast.Name)
		and than(f)[0].value.func.id == "_admin_guard" and not than(f)[0].value.args
		and not than(f)[0].value.keywords)]
	c("… lệnh đầu tiên (sau docstring) của mỗi method là _admin_guard()", not sai, sai)
	c("load_file có, KHÔNG whitelisted, không decorator", "load_file" in fns and not fns["load_file"].decorator_list)
	g = next((n for n in ast.walk(fns["_admin_guard"]) if goi_ten(n) == "throw"), None)
	c("_admin_guard ném frappe.PermissionError", g is not None and any(isinstance(x, ast.Attribute)
		and x.attr == "PermissionError" for x in g.args))
	for rel in ("bc/api/_ls.py", "bc/api/_ls_doc.py", "bc/api/_ls_khop.py"):
		co = [n.name for n in ast.walk(cay(rel)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
			and any(la_whitelist(d) for d in n.decorator_list)]
		c(f"{rel}: không có hàm whitelisted", not co, co)
	for rel in ("bc/api/_ls_doc.py", "bc/api/_ls_khop.py"):
		tt = cay(rel)
		nhap = [x.name for n in ast.walk(tt) if isinstance(n, ast.Import) for x in n.names] + [
			n.module or "" for n in ast.walk(tt) if isinstance(n, ast.ImportFrom)]
		c(f"{rel}: không import frappe", not [m for m in nhap if m == "frappe" or m.startswith("frappe.")], nhap)
	cam = {"commit", "rollback", "sql_ddl", "truncate", "savepoint", "release_savepoint"}
	for rel in ("bc/api/ls_nap.py", "bc/api/_ls.py"):
		tt = cay(rel)
		goi_cam = sorted({(n.name if isinstance(n, ast.FunctionDef) else "<module>", goi_ten(x))
			for n in tt.body for x in ast.walk(n) if goi_ten(x) in cam})
		if rel.endswith("ls_nap.py"):
			ky, nhan = [("load_file", "commit"), ("load_file", "rollback")], "chỉ load_file gọi commit / rollback"
		else:
			ky, nhan = [], "không gọi commit / rollback"
		c(f"{rel}: {nhan} (không sql_ddl / truncate / savepoint)", goi_cam == ky, goi_cam)
		sql = chuoi_sql(tt)
		ddl = [s for s in sql if SQL_CAM.search(s)]
		c(f"{rel}: không câu SQL nào là DDL / TRUNCATE / COMMIT / khoá bảng ({len(sql)} câu)", sql and not ddl, ddl)
		ds = docstrings(tt)
		chuoi = [n.value for n in ast.walk(tt) if isinstance(n, ast.Constant) and isinstance(n.value, str)
			and id(n) not in ds]
		gio = [s for s in chuoi if re.search(r"(?i)\b(curdate|now|sysdate|current_date|current_timestamp)\s*\(", s)]
		c(f"{rel}: không CURDATE() / NOW() trong SQL", not gio, gio)
	mau = {  # bộ quét tự kiểm: câu cấm phải bị bắt, chuỗi thường / khoá dict trùng chữ thì không
		'frappe.db.sql("TRUNCATE `tabX`")': True,
		'frappe.db.sql(f"CREATE TEMPORARY TABLE t{x} (a int)")': True,
		'frappe.db.sql("SELECT 1") or frappe.db.sql("COMMIT")': True,
		'frappe.db.sql(f"DELETE FROM `tab{b}`; " + "DROP TABLE `tabY`")': True,
		'frappe.db.sql_ddl("ALTER TABLE `tabX` ADD c int")': True,
		'frappe.db.sql("LOCK TABLES `tabX` WRITE")': True,
		'frappe.db.sql(f"SELECT name FROM `tab{b}` WHERE x = %s", (1,))': False,
		'x = {"begin": 1, "commit": "drop"}\nfrappe.db.sql("SELECT creation, modified FROM `tabX`")': False,
	}
	got = {s: bool([x for x in chuoi_sql(ast.parse(s)) if SQL_CAM.search(x)]) for s in mau}
	c("… bộ quét SQL bắt đúng mẫu cấm, không bắt nhầm khoá dict / tên cột", got == mau,
		{s: g for s, g in got.items() if g != mau[s]})
	c("ls_nap._buoc (điểm móc của bộ thử) chạy thật không làm gì", not than(fns["_buoc"]))
	ds = {"module": ast.get_docstring(t) or "", "load_file": ast.get_docstring(fns["load_file"]) or ""}
	c("docstring module và load_file nêu \"logging\": 2 và developer_mode (log truy vấn kèm giá trị)",
		all("\"logging\": 2" in v and "developer_mode" in v for v in ds.values()), {k: len(v) for k, v in ds.items()})


# ═══ B. Trước migrate / cấu hình hỏng ═══════════════════════════════════════
def phan_b(d, B0):
	print("\nB. Trước bench migrate, bảng bị xoá, field thiếu trong meta, giá trị lưu hỏng: không gì ném lỗi")
	the_gioi()
	_, loi = nap(B0)
	single("BC Settings", ls_in_reports=1)
	c("(chuẩn bị) nạp file mặc định, bật công tắc: ready, available, in_reports",
		loi is None and _ls.ready() and _ls.available() and _ls.in_reports(), loi)

	def kiem_chua_migrate(nhan):
		c(f"{nhan}: ready / available / in_reports đều False", not _ls.ready() and not _ls.available()
			and not _ls.in_reports())
		e = no(lambda: (_ls.cfg(), _ls.stamp(), _ls.cutover_end(), _ls.cutover_end("2026-04")))
		c(f"{nhan}: cfg(), stamp(), cutover_end() vẫn chạy, không ném lỗi", e is None, e)
		st, loi = goi(ls_nap.get_status)
		c(f"{nhan}: get_status → ready false, mọi thứ trống (không exception)", loi is None and st == RONG, loi or st)
		tu = len(frappe.db.queries)
		sai = []
		for ten, a, tep in (("preview", (), B0), ("commit", (sha(B0),), B0), ("set_cutover", ("2026-04",), None),
				("set_in_reports", (0,), None), ("set_kind", ("Hộp", "tet"), None), ("rematch", (), None),
				("clear", (), None)):
			_, loi = goi(getattr(ls_nap, ten), *a, tep=tep)
			if not la_loi(loi, "bench migrate"):
				sai.append((ten, loi))
		c(f"{nhan}: bảy method ghi / đọc file → \"Chưa chạy bench migrate…\"", not sai, sai)
		c(f"{nhan}: … và không ghi gì", not lenh_ghi(tu), lenh_ghi(tu))
		e = no(ls_nap.load_file, F.ghi_html(d["raw"], TMP))
		c(f"{nhan}: load_file → SystemExit \"bench migrate\"",
			isinstance(e, SystemExit) and "bench migrate" in str(e), e)

	meta = schema.doctype_files()["BC Settings"][1]
	goc = meta["fields"]
	for thieu in (_ls.FIELDS, ("ls_info",), ("ls_cutover",)):
		meta["fields"] = [x for x in goc if x.get("fieldname") not in thieu]
		try:
			kiem_chua_migrate(f"thiếu {' / '.join(thieu)} trong meta BC Settings")
		finally:
			meta["fields"] = goc
	c("(trả lại meta) lại dùng được", _ls.ready() and _ls.available() and _ls.in_reports())

	drop_doctype(FACT)
	kiem_chua_migrate("mất bảng BC Sales History")
	drop_doctype(KH)
	drop_doctype(MH)
	kiem_chua_migrate("mất cả ba bảng")

	the_gioi()
	_, loi = nap(B0)
	single("BC Settings", ls_in_reports=1)
	sai = []
	for v in ("2026-13", "2026-4", "26-04", "2026-04 ", " 2026-04", "2026-04\n", "２０２６-04", "0000-01", "abcd", "",
			"2026/04", "2026-00", "2026-04-01"):
		single("BC Settings", ls_cutover=v)
		cf = _ls.cfg()
		st, loi = goi(ls_nap.get_status)
		if (cf["cutover"] is not None or _ls.available() or _ls.in_reports() or _ls.cutover_end() is not None or loi
				or st["cutover"] is not None or st["available"] or st["in_reports"] or st["late"] is not None
				or st["overlap"] != [] or not st["ready"] or st["totals"]["sales"] != 126_091_000_000):
			sai.append(v)
	c("mốc sai mẫu (tháng 13, thiếu số 0, khoảng trắng, xuống dòng, chữ số Unicode, năm 0000 …) → coi như chưa có mốc",
		not sai, sai)
	single("BC Settings", ls_cutover="2026-04")
	c("mốc đúng mẫu → available, in_reports; cutover_end = ngày cuối tháng", _ls.available() and _ls.in_reports()
		and str(_ls.cutover_end()) == "2026-04-30" and str(_ls.cutover_end("2024-02")) == "2024-02-29"
		and _ls.cutover_end("2024-13") is None)
	sai = []
	for v, kq in (("yes", False), ("2", False), ("", False), ("true", False), ("0", False), ("1", True)):
		single("BC Settings", ls_in_reports=v)
		if _ls.cfg()["in_reports"] is not kq or _ls.in_reports() is not kq:
			sai.append(v)
	c("công tắc ls_in_reports đọc thẳng tabSingles: chỉ giá trị bằng 1 là bật", not sai, sai)
	sai = []
	for v in ("{", "[1, 2]", "null", "123", "\"x\"", "[" * 50_000, "{\"a\":", "\x00"):
		single("BC Settings", ls_info=v, ls_kind_map=v)
		try:
			cf = _ls.cfg()
			st, loi = goi(ls_nap.get_status)
			ok = (cf["info"] is None and cf["kind_map"] == {} and loi is None and st["info"] is None
				and _ls.available() and isinstance(_ls.stamp(), str)) or (cf, loi)
		except Exception as e:  # noqa: BLE001
			ok = e
		if ok is not True:
			sai.append((v[:10], ok))
	c("ls_info / ls_kind_map là JSON hỏng / không phải object / lồng quá sâu → None / {} (không ném lỗi)", not sai, sai)
	single("BC Settings", ls_kind_map=json.dumps({"Hộp": "tet", "Sản phẩm": "tết", "X": 1, "Y": None, "Z": "other"}),
		ls_info=json.dumps({"rows": "3", "customers": True, "items": 16, "first": "2023-1", "last": "2026-06",
			"sha": 5, "at": "x", "suggested": "2026-13", "regular_from": 202301, "khac": "bỏ"}))
	cf = _ls.cfg()
	c("ls_kind_map: chỉ giữ cặp có loại hợp lệ", cf["kind_map"] == {"Hộp": "tet", "Z": "other"}, cf["kind_map"])
	c("ls_info: đủ chín khoá, khoá sai kiểu → None, khoá lạ bỏ", cf["info"] == {"rows": None, "customers": None,
		"items": 16, "first": None, "last": "2026-06", "sha": None, "at": "x", "suggested": None, "regular_from": None},
		cf["info"])


# ═══ C, D, F, G. Xem trước, nạp, khớp, trạng thái ═══════════════════════════
def phan_cd(d, B0):
	print("\nC. preview() trên hệ thống chưa có số cũ: KHÔNG ghi gì, số khớp kỳ vọng tự tính")
	the_gioi()
	truoc, tu, n_commit = anh(), len(frappe.db.queries), frappe.db.commits
	pv, loi = goi(ls_nap.preview, tep=B0)
	c("preview chạy được", loi is None, loi)
	c("… không một lệnh ghi nào, không commit, DB y nguyên", not lenh_ghi(tu) and frappe.db.commits == n_commit
		and anh() == truoc, lenh_ghi(tu))
	t = cong(d["rows"])
	c("… sha256 = SHA-256 của đúng bytes gửi lên", pv["sha256"] == sha(B0))
	c("… state: 16 ký tự hex, bằng state của get_status", bool(re.fullmatch(r"[0-9a-f]{16}", pv["state"]))
		and goi(ls_nap.get_status)[0]["state"] == pv["state"], pv["state"])
	c("… số đếm, khoảng tháng", pv["file"] == {"rows": 3249, "customers": 30, "items": 16, "months": 42,
		"first": "2023-01", "last": "2026-06"}, pv["file"])
	c("… tổng cả file = cộng tay dòng trần (Bán ra 126.091 triệu)", pv["totals"] == t and t["sales"] == 126_091_000_000,
		pv["totals"])
	c("… bảng năm TC = cộng dòng trần theo năm TC từ tháng 5, khớp NAM_TC viết tay", pv["years"] == nam_tc(d["rows"])
		and {x["fy"]: x["sales"] for x in pv["years"]} == F.NAM_TC, pv["years"])
	c("… mốc gợi ý = MOC 2026-04 (chưa có số hệ thống mới); commit sẽ dùng mốc gợi ý, ghi cutover_by = auto",
		pv["suggested"] == F.MOC and pv["suggested_file"] == F.MOC and pv["cutover"]["value"] == F.MOC
		and pv["cutover"]["why"] == "goi_y" and pv["cutover"]["note"] and pv["cutover"]["by"] == "auto", pv["cutover"])
	c("… đuôi sau mốc = 2026-05 → 2026-06 (77 triệu)", pv["late"] == sau(d["rows"], F.MOC)
		and pv["late"]["sales"] == 77_000_000, pv["late"])
	c("… hệ thống cũ bán đều ngay từ tháng đầu: regular_from 2023-01, không có số lẻ trước đó",
		pv["regular_from"] == "2023-01" and pv["early"] is None, (pv["regular_from"], pv["early"]))
	c("… chưa có số mới, không tháng trùng, chưa có gì đã nạp, không liên kết tay", pv["live_first"] is None
		and pv["overlap"] == [] and pv["loaded"] is None and pv["same_file"] is False
		and pv["manual"] == {"customers": {"kept": 0, "lost": 0}, "items": {"kept": 0, "lost": 0},
			"kinds": {"kept": [], "lost": []}}, pv)

	print("\nD. commit(): nạp đủ, đúng tên dòng, đúng liên kết, đúng cài đặt")
	frappe.cache().store["bc:thu"] = "1"
	cho = len(frappe.db.after_commit)
	tu, n_commit = len(frappe.db.queries), frappe.db.commits
	kq, loi = goi(ls_nap.commit, pv["sha256"], state=pv["state"], tep=B0)
	c("commit chạy được, không tự commit", loi is None and frappe.db.commits == n_commit, loi)
	c("… kết quả: số đếm, mốc gợi ý, số liên kết", kq == {"ok": True, "sha256": sha(B0), "rows": 3249, "customers": 30,
		"items": 16, "months": 42, "first": "2023-01", "last": "2026-06", "cutover": F.MOC, "cutover_why": "goi_y",
		"cutover_by": "auto", "suggested": F.MOC, "linked": {"customers": 19, "items": 10},
		"manual": {"customers": 0, "items": 0}, "in_reports": True, "at": LUC}, kq)
	c("… bảng số: 3.249 dòng LS-0000001…, thứ tự file, tháng / khách / mã / tiền / hộp / thùng đúng từng dòng",
		dong_so() == ky_vong_so(d))
	c("… khách: LSK-00001… theo vị trí, nhóm / tỉnh cũ, tỉnh mới = TINH_MOI, liên kết = KHOP_KHACH, manual 0",
		dong_khach() == ky_vong_khach(d), [x for x, y in zip(dong_khach(), ky_vong_khach(d)) if x != y])
	c("… mã hàng: LSM-00001…, tên / nhóm cũ, hộp/thùng, liên kết = KHOP_HANG, manual 0",
		dong_hang() == ky_vong_hang(d), [x for x, y in zip(dong_hang(), ky_vong_hang(d)) if x != y])
	chuan = [q(f"SELECT COUNT(*) FROM `tab{b}` WHERE docstatus = 0 AND idx = 0 AND owner = %s AND modified_by = %s "
		"AND creation = %s AND modified = %s", (ADMIN, ADMIN, LUC, LUC))[0][0] for b in (FACT, KH, MH)]
	c("… cột chuẩn mọi dòng: docstatus 0, idx 0, owner / modified_by = người nạp, creation = modified = lúc nạp",
		chuan == [3249, 30, 16], chuan)
	moi = lenh_ghi(tu)
	c("… mẻ INSERT: bảng số 7 câu (≤ 500 dòng / câu), khách 1, mã 1; DELETE đủ ba bảng",
		sum(1 for x in moi if x.startswith(f"INSERT INTO `tab{FACT}` (")) == 7
		and sum(1 for x in moi if x.startswith(f"INSERT INTO `tab{KH}` (")) == 1
		and sum(1 for x in moi if x.startswith(f"INSERT INTO `tab{MH}` (")) == 1
		and [x for x in moi if dau(x) == "delete" and "tabSingles" not in x] == [
			f"DELETE FROM `tab{FACT}`", f"DELETE FROM `tab{KH}`", f"DELETE FROM `tab{MH}`"],
		[x[:60] for x in moi])
	c("… không UPDATE nào (liên kết, tỉnh tính trước khi ghi)", not [x for x in moi if dau(x) == "update"])
	ls = ls_luu()
	info = json.loads(ls.get("ls_info") or "{}")
	c("… ls_cutover = mốc gợi ý; ls_info không có tên: chín khoá + cutover_by = auto", ls.get("ls_cutover") == F.MOC
		and info == {"at": LUC, "rows": 3249, "customers": 30, "items": 16, "first": "2023-01", "last": "2026-06",
		"sha": sha(B0)[:16], "suggested": F.MOC, "regular_from": "2023-01", "cutover_by": "auto"}, (ls, info))
	c("… lần nạp đầu tự bật ls_in_reports (các báo cáo dùng số cũ luôn), ls_kind_map không đụng",
		_ls.in_reports() and _ls.available() and not ls.get("ls_kind_map") and ls.get("ls_in_reports") == "1", ls)
	c("… một dòng Version ghi cả hai: ls_cutover (\"\" → 2026-04), ls_in_reports (0 → 1)", versions() == [("BC Settings",
		"BC Settings", [["ls_cutover", "", F.MOC], ["ls_in_reports", 0, 1]])], versions())
	c("… cache bc xoá ngay + hẹn xoá lần nữa sau commit", "bc:thu" not in frappe.cache().store
		and len(frappe.db.after_commit) > cho)
	frappe.cache().store["bc:thu2"] = "1"
	frappe.db.commit()
	c("… hết request (commit) → cache bc xoá lần nữa", "bc:thu2" not in frappe.cache().store)
	c("… tổng và từng tháng trong DB = cộng tay dòng trần", [(str(p)[:7], int(s), int(r), int(h)) for p, s, r, h in q(
		f"SELECT period, SUM(sales), SUM(returns), SUM(qty) FROM `tab{FACT}` GROUP BY period ORDER BY period")]
		== theo_thang(d["rows"]) and len(theo_thang(d["rows"])) == 42)

	print("\nF. Khớp với bản ghi đang dùng (§4.1, kỳ vọng viết tay trong ls_fixture)")
	k, h = lien_ket_khach(), lien_ket_hang()
	c("khách: đúng KHOP_KHACH (19 nối, 11 trống)", {n: v[0] for n, v in k.items()} == F.KHOP_KHACH)
	c("… cặp chỉ khác dấu Tam / Tâm, đang dùng chỉ có Tấm → không ai được nối", k[TAM][0] is None and k[TAM2][0] is None)
	c("… Lan / Lân, đang dùng có \"Lân\" → Lân nối, Lan KHÔNG gộp vào", k[LAN][0] is None
		and k["Khách thử Lân"][0] == "Khách thử Lân")
	c("… nối qua customer_name (Customer.name khác tên)", k["Siêu thị thử 01"][0] == "KH-THU-0101"
		and k["Khách thử 002"][0] == "KH-THU-0602")
	c("… tên lưu NFD, tên viết HOA hai dấu cách, tên không dấu đều nối đúng", k[F.TEN_NFD][0] == "Lữ hành thử 02"
		and k["NPP THỬ NGHIỆM  B"][0] == "NPP Thử Nghiệm B" and k["NPP Thu Nghiem C"][0] == "NPP Thử Nghiệm C")
	c("… hai tên cũ cùng khoá (Showroom thử 02 / SHOWROOM  THỬ 02) → không ai nối",
		k["Showroom thử 02"][0] is None and k["SHOWROOM  THỬ 02"][0] is None)
	c("mã hàng: đúng KHOP_HANG (10 nối)", {n: v[0] for n, v in h.items()} == F.KHOP_HANG)
	c("… theo mã, mã khác hoa thường / dấu cách, mã không dấu, theo tên hàng", h["MH01"][0] == "MH01"
		and h["mh 07 thử"][0] == "MH 07 THỬ" and h["MH08-ĐẶC"][0] == "MH08-DAC" and h["MH09"][0] == "SP-THU-0009")
	c("… hai mã cũ cùng tên hàng (MH14 / MH15) → không nối; mã giả \"(không rõ)\" không bao giờ nối (dù trùng tên)",
		h["MH14"][0] is None and h["MH15"][0] is None and h["(không rõ)"][0] is None)

	print("\nD2. Từ chối: không ghi gì, số cũ còn nguyên")
	truoc = anh()

	def tu_choi(nhan, fn, *a, chua=(), tep=None, ten="bang_cu.html"):
		tu = len(frappe.db.queries)
		_, loi = goi(fn, *a, tep=tep, ten=ten)
		c(nhan, la_loi(loi, *chua) and not lenh_ghi(tu) and anh() == truoc, (loi, lenh_ghi(tu)[:3]))

	B2 = trang(bien_the(d, rows=[r for r in d["rows"] if r["month"] <= "2025-12"])["raw"])
	tu_choi("commit: file gửi lên khác file đã kiểm (SHA-256) → từ chối", ls_nap.commit, sha(B0), tep=B2,
		chua=("SHA-256",))
	tu_choi("commit: sha256 trống → từ chối", ls_nap.commit, "", tep=B0, chua=("sha256",))
	tu_choi("commit: sha256 64 ký tự nhưng không phải hex → từ chối", ls_nap.commit, "g" * 64, tep=B0, chua=("sha256",))
	tu_choi("commit: request không có file", ls_nap.commit, sha(B0), chua=("Chưa có file",))
	tu_choi("preview: request không có file", ls_nap.preview, chua=("Chưa có file",))
	tu = len(frappe.db.queries)
	with frappe.fake_request(files={}):
		e = no(ls_nap.preview)
	c("preview: multipart không có ô \"file\" → từ chối", la_loi(e, "Chưa có file") and not lenh_ghi(tu), e)
	tu_choi("preview: ô file để trống (không tên file)", ls_nap.preview, tep=b"", ten="", chua=("Chưa có file",))
	to = b" " * (24 * 1024 * 1024 + 1)
	tu_choi("preview: file lớn hơn 24 MB → từ chối trước khi đọc nội dung", ls_nap.preview, tep=to, chua=("24 MB",))
	tu_choi("commit: file lớn hơn 24 MB → từ chối", ls_nap.commit, sha(to), tep=to, chua=("24 MB",))
	vua = b" " * (24 * 1024 * 1024)
	tu_choi("preview: đúng 24 MB (khoảng trắng) qua được cửa cỡ, rồi \"không thấy khối RAW\"", ls_nap.preview, tep=vua,
		chua=(KHONG_THAY,))
	del to, vua
	tu_choi("preview: không phải UTF-8 (UTF-16) → từ chối", ls_nap.preview, tep=B0.decode("utf-8").encode("utf-16"),
		chua=("UTF-8",))
	tu_choi("preview: ảnh PNG → từ chối", ls_nap.preview, tep=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe",
		ten="anh.png", chua=("UTF-8",))
	tu_choi("preview: trang HTML khác (không có const RAW) → \"không thấy khối RAW\"", ls_nap.preview,
		tep="<html><body><script>const X = {\"a\": 1};</script></body></html>".encode(), chua=(KHONG_THAY,))
	tu_choi("preview: JSON của việc khác → \"không thấy khối RAW\"", ls_nap.preview, tep=b"{\"x\": [1, 2]}",
		ten="khac.json", chua=(KHONG_THAY,))
	tu_choi("preview: file rỗng (chỉ BOM) → \"không thấy khối RAW\"", ls_nap.preview, tep=b"\xef\xbb\xbf",
		ten="rong.json", chua=(KHONG_THAY,))
	hong = copy.deepcopy(d["raw"])
	hong["n"] += 1
	tu_choi("preview: file hỏng (n lệch số dòng) → lỗi của bộ đọc", ls_nap.preview, tep=trang(hong),
		chua=("File không đúng",))
	tu_choi("commit: cùng file hỏng, đúng sha → vẫn từ chối", ls_nap.commit, sha(trang(hong)), tep=trang(hong),
		chua=("File không đúng",))
	for moc in ("2026-07", "2022-12", "2026-4", "abc", "2026-13"):
		tu_choi(f"commit: mốc chọn {moc!r} không phải tháng có số trong file → từ chối", ls_nap.commit, sha(B0), moc,
			tep=B0, chua=("Mốc",))

	print("\nG. get_status(): mọi số đọc lại từ DB = kỳ vọng tự tính")
	st, loi = goi(ls_nap.get_status)
	c("get_status chạy được", loi is None, loi)
	c("… ready, available, in_reports, mốc, info", st["ready"] is True and st["available"] is True
		and st["in_reports"] is True and st["cutover"] == F.MOC and st["info"] == {"at": LUC, "rows": 3249,
		"customers": 30, "items": 16, "first": "2023-01", "last": "2026-06", "sha": sha(B0)[:16],
		"suggested": F.MOC, "regular_from": "2023-01"}, st["info"])
	c("… cutover_by = auto (mốc do lần nạp tự đặt theo gợi ý)", st["cutover_by"] == "auto", st["cutover_by"])
	c("… months = 42 tháng đã nạp; bán đều từ 2023-01, không có số lẻ trước đó", st["months"] == F.THANG
		and st["regular_from"] == "2023-01" and st["early"] is None, (st["regular_from"], st["early"]))
	c("… totals", st["totals"] == {x: t[x] for x in ("sales", "returns", "net", "qty")}, st["totals"])
	c("… years (năm TC từ tháng 5, mọi tháng đã nạp)", st["years"] == nam_tc(d["rows"]), st["years"])
	c("… late = đuôi sau mốc", st["late"] == sau(d["rows"], F.MOC), st["late"])
	c("… chưa có số mới: live_first null, overlap rỗng", st["live_first"] is None and st["overlap"] == [])
	kv = ky_vong_khop(d, F.KHOP_KHACH, F.KHOP_HANG)
	c("… match: khách 30 / 19 nối / tỷ lệ Thực bán 24 tháng đến mốc; mã 16 / 10 / tỷ lệ hộp",
		st["match"]["customers"] == kv["customers"] and st["match"]["items"] == kv["items"]
		and kv["customers"]["linked"] == 19 and kv["items"]["linked"] == 10,
		(st["match"]["customers"], kv["customers"], st["match"]["items"], kv["items"]))
	c("… khách chưa khớp: đủ 11, xếp theo Thực bán 24 tháng giảm dần", st["match"]["unlinked_customers"]
		== kv["unlinked_customers"] and len(kv["unlinked_customers"]) == 11, st["match"]["unlinked_customers"])
	c("… mã chưa khớp: 5 (bỏ mã giả), xếp theo hộp 24 tháng", st["match"]["unlinked_items"] == kv["unlinked_items"]
		and len(kv["unlinked_items"]) == 5, st["match"]["unlinked_items"])
	c("… groups: nhóm khách cũ → kênh (viết tay), số khách, tỷ lệ Thực bán đến mốc", st["groups"] == ky_vong_nhom(d),
		st["groups"])
	c("… kinds: nhóm hàng cũ → loại mặc định (\"Hàng TTết\" ≈ Hàng Tết), số mã, số mã chưa nối, tỷ lệ Bán ra",
		st["kinds"] == ky_vong_loai(d, F.KHOP_HANG), st["kinds"])


# ═══ E. Ranh giới mẻ 500 ═════════════════════════════════════════════════════
def phan_e(d, B0):
	print("\nE. Mẻ INSERT 500 dòng: đúng 500 / 501 / 1.000 dòng")
	for so_dong, so_khach, so_ma, me_so, me_khach in ((500, 250, 2, [500], [250]), (501, 501, 1, [500, 1], [500, 1]),
			(1000, 500, 2, [500, 500], [500])):
		bo = bo_lo(so_dong, so_khach, so_ma)
		tu = len(frappe.db.queries)
		kq, loi = nap(trang(bo["raw"]))
		moi = lenh_ghi(tu)
		me = [x.count("), (") + 1 for x in moi if x.startswith(f"INSERT INTO `tab{FACT}` (")]
		mk = [x.count("), (") + 1 for x in moi if x.startswith(f"INSERT INTO `tab{KH}` (")]
		c(f"{so_dong} dòng: mẻ bảng số {me_so}, mẻ khách {me_khach}; đủ dòng, đúng tên, đúng số",
			loi is None and me == me_so and mk == me_khach and kq["rows"] == so_dong and dong_so() == ky_vong_so(bo)
			and dem(KH) == so_khach and dem(MH) == so_ma, (loi, me, mk))
	_, loi = nap(B0, F.MOC)
	c("nạp lại file mặc định, mốc 2026-04", loi is None and dem(FACT) == 3249 and _ls.cfg()["cutover"] == F.MOC, loi)


# ═══ H. Liên kết sửa tay, Khớp lại, nạp lại, liên kết treo ════════════════
def phan_h(d, B0):
	print("\nH. Liên kết sửa tay sống qua \"Khớp lại\" và nạp lại; liên kết treo bị gỡ")
	sua_tay(KH, TAM, TAM_SONG)        # nối tay vào bản ghi mà tự khớp không dám nối
	sua_tay(KH, LAN, None)            # "đã xem, không có khách tương ứng"
	sua_tay(KH, A, A)                 # xác nhận liên kết tự khớp
	sua_tay(MH, "MH14", "SP-THU-0014")
	sua_tay(MH, "MH01", "")           # bỏ liên kết tự khớp, để trống
	frappe.db.sql(f"UPDATE `tab{KH}` SET customer = NULL WHERE name = %s",
		(ten_dong(KH, "customer_name", "Lữ hành thử 01"),))  # đang trống, manual 0 → Khớp lại tìm thấy
	frappe.db.sql(f"UPDATE `tab{KH}` SET province = 'Sai' WHERE name = %s", (ten_dong(KH, "customer_name",
		"Khách thử 002"),))
	lk_k = {**F.KHOP_KHACH, TAM: TAM_SONG, LAN: None, A: A}
	lk_h = {**F.KHOP_HANG, "MH14": "SP-THU-0014", "MH01": None}
	tay_k, tay_h = {TAM, LAN, A}, {"MH14", "MH01"}
	frappe.cache().store["bc:thu"] = "1"
	kq, loi = goi(ls_nap.rematch)
	c("rematch: chỉ trả số đếm", loi is None and kq == {
		"customers": {"total": 30, "linked": 20, "manual": 3, "changed": 2, "dangling": 0},
		"items": {"total": 16, "linked": 10, "manual": 2, "changed": 0, "dangling": 0}}, (loi, kq))
	c("… dòng sửa tay giữ nguyên (cả liên kết trống); dòng manual 0 đang trống được tự khớp; tỉnh tính lại",
		dong_khach() == ky_vong_khach(d, lk_k, tay_k),
		[x for x, y in zip(dong_khach(), ky_vong_khach(d, lk_k, tay_k)) if x != y])
	c("… cặp song sinh Tâm vẫn trống (không bị kéo theo Tam)", lien_ket_khach()[TAM2] == (None, 0))
	c("… mã hàng: MH14 tay, MH01 tay để trống, MH15 (song sinh) vẫn trống", dong_hang() == ky_vong_hang(d, lk_h, tay_h))
	c("… xoá cache bc", "bc:thu" not in frappe.cache().store)
	st, _ = goi(ls_nap.get_status)
	kv = ky_vong_khop(d, lk_k, lk_h, tay_k, tay_h, trong_k={LAN}, trong_h={"MH01"})
	c("get_status sau sửa tay: số nối / sửa tay / tỷ lệ; dòng sửa tay để trống không nằm trong danh sách chưa khớp",
		st["match"] == kv, (st["match"]["customers"], kv["customers"]))

	pv, loi = goi(ls_nap.preview, tep=B0)
	c("preview cùng file: giữ được 3 liên kết tay khách, 2 mã; cùng file đang nạp; giữ mốc đang dùng",
		loi is None and pv["manual"] == {"customers": {"kept": 3, "lost": 0}, "items": {"kept": 2, "lost": 0},
		"kinds": {"kept": [], "lost": []}} and pv["same_file"] is True and pv["cutover"]["why"] == "giu"
		and pv["cutover"]["by"] == "admin" and pv["loaded"] == {"rows": 3249, "customers": 30, "items": 16,
		"first": "2023-01", "last": "2026-06", "at": LUC, "sha": sha(B0)[:16], "cutover": F.MOC, "cutover_by": "admin"},
		pv and (pv["manual"], pv["loaded"], pv["cutover"]))
	nv = len(versions())
	kq, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	c("nạp lại cùng file: liên kết tay áp lại theo đúng tên / mã cũ (kể cả trống), còn lại tự khớp",
		loi is None and dong_khach() == ky_vong_khach(d, lk_k, tay_k) and dong_hang() == ky_vong_hang(d, lk_h, tay_h)
		and kq["manual"] == {"customers": 3, "items": 2} and kq["linked"] == {"customers": 20, "items": 10}, loi or kq)
	c("… mốc giữ nguyên (\"giu\") → không thêm Version", kq["cutover_why"] == "giu" and len(versions()) == nv)

	dao = bien_the(d, customers=list(reversed(d["customers"])), items=list(reversed(d["items"])))
	_, loi = nap(trang(dao["raw"]))
	k, h = lien_ket_khach(), lien_ket_hang()
	c("nạp file xếp ngược (vị trí, tên LSK / LSM đổi hết): liên kết tay vẫn theo tên / mã cũ",
		loi is None and dong_so() == ky_vong_so(dao) and k[TAM] == (TAM_SONG, 1) and k[LAN] == (None, 1)
		and k[A] == (A, 1) and k[TAM2] == (None, 0) and h["MH14"] == ("SP-THU-0014", 1) and h["MH01"] == (None, 1)
		and {n: v[0] for n, v in k.items()} == lk_k and {n: v[0] for n, v in h.items()} == lk_h, loi)
	thieu = bien_the(d, rows=[r for r in d["rows"] if r["customer"] != LAN],
		customers=[x for x in d["customers"] if x["name"] != LAN])
	pv, loi = goi(ls_nap.preview, tep=trang(thieu["raw"]))
	c("preview file không còn khách \"Lan\": báo mất 1 liên kết tay", loi is None
		and pv["manual"]["customers"] == {"kept": 2, "lost": 1}, pv and pv["manual"])

	# Liên kết treo: bản ghi đích bị xoá (hooks.ignore_links_on_delete cho phép)
	_, loi = nap(B0)
	insert("Customer", name="KH-XOA-01", customer_name="Khách thử sẽ xoá", customer_group="NPP")
	sua_tay(KH, TAM2, "KH-XOA-01")
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name IN ('KH-XOA-01', 'Lữ hành thử 05')")
	kq, loi = goi(ls_nap.rematch)
	k = lien_ket_khach()
	c("rematch: liên kết treo (tay và tự động) bị gỡ, manual về 0, đếm dangling", loi is None
		and kq["customers"]["dangling"] == 2 and k[TAM2] == (None, 0) and k["Lữ hành thử 05"] == (None, 0)
		and k[TAM] == (TAM_SONG, 1), (loi, kq))
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = %s", (TAM_SONG,))
	pv, _ = goi(ls_nap.preview, tep=B0)
	c("preview: liên kết tay tới bản ghi đã xoá tính là mất", pv["manual"]["customers"] == {"kept": 2, "lost": 1},
		pv["manual"])
	_, loi = nap(B0)
	k = lien_ket_khach()
	c("nạp lại: liên kết tay treo không áp lại — dòng về tự khớp (manual 0)", loi is None and k[TAM] == (None, 0)
		and k[LAN] == (None, 1) and k[A] == (A, 1), loi)

	# Treo mà câu JOIN của MariaDB vẫn nối được: bản ghi đích bị xoá, rồi có bản ghi KHÁC tên chỉ khác hoa thường
	insert("Customer", name="KH-XOA-01", customer_name="Khách thử sẽ xoá", customer_group="NPP")
	insert("Item", name="SP-XOA-01", item_code="SP-XOA-01", item_name="Mã thử sẽ xoá", item_group="Hàng Tết",
		stock_uom="Hộp")
	sua_tay(KH, TAM2, "KH-XOA-01")
	sua_tay(MH, "MH15", "SP-XOA-01")
	st0, _ = goi(ls_nap.get_status)
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = 'KH-XOA-01'")
	frappe.db.sql("DELETE FROM `tabItem` WHERE name = 'SP-XOA-01'")
	insert("Customer", name="kh-xoa-01", customer_name="Khách thử khác hẳn", customer_group="NPP")
	insert("Item", name="sp-xoa-01", item_code="sp-xoa-01", item_name="Mã thử khác hẳn", item_group="Hàng Tết",
		stock_uom="Hộp")
	noi = frappe.db.sql(f"SELECT c.name FROM `tab{KH}` k JOIN `tabCustomer` c ON c.name = k.customer "
		"WHERE k.customer_name = %s", (TAM2,))
	c("(điều kiện thử) JOIN của MariaDB nối 'KH-XOA-01' sang khách mới 'kh-xoa-01'",
		[r[0] for r in noi] == ["kh-xoa-01"], noi)
	st, loi = goi(ls_nap.get_status, refresh=1)
	c("get_status: hai dòng đó tính là CHƯA nối (số nối giảm 1, vào danh sách chưa khớp)", loi is None
		and [st0["match"][x]["linked"] - st["match"][x]["linked"] for x in ("customers", "items")] == [1, 1]
		and TAM2 in [x["customer"] for x in st["match"]["unlinked_customers"]]
		and "MH15" in [x["item_code"] for x in st["match"]["unlinked_items"]]
		and TAM2 not in [x["customer"] for x in st0["match"]["unlinked_customers"]],
		(st0["match"]["customers"], st["match"]["customers"], st0["match"]["items"], st["match"]["items"]))
	pv, _ = goi(ls_nap.preview, tep=B0)
	c("preview: hai liên kết tay đó tính là mất", (pv["manual"]["customers"]["lost"], pv["manual"]["items"]["lost"])
		== (1, 1), pv["manual"])
	kq, loi = goi(ls_nap.rematch)
	k, h = lien_ket_khach(), lien_ket_hang()
	c("rematch: gỡ cả hai, đếm dangling; không ghi tên bản ghi mới vào", loi is None
		and (kq["customers"]["dangling"], kq["items"]["dangling"]) == (1, 1) and k[TAM2] == (None, 0)
		and h["MH15"] == (None, 0), (loi, kq, k[TAM2], h["MH15"]))
	insert("Customer", name="KH-XOA-02", customer_name="Khách thử sẽ xoá", customer_group="NPP")
	sua_tay(KH, TAM2, "KH-XOA-02")
	frappe.db.sql("UPDATE `tabCustomer` SET name = 'kh-xoa-02' WHERE name = 'KH-XOA-02'")
	kq, loi = nap(B0)
	k = lien_ket_khach()
	c("nạp lại: liên kết tay kiểu đó không được áp lại", loi is None and k[TAM2] == (None, 0)
		and not {"kh-xoa-02", "KH-XOA-02"} & {v[0] for v in k.values()}, (loi, k[TAM2]))
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name IN ('kh-xoa-01', 'kh-xoa-02')")
	frappe.db.sql("DELETE FROM `tabItem` WHERE name = 'sp-xoa-01'")
	insert("Customer", **next(x for x in F.SONG_KHACH if x["name"] == TAM_SONG))
	insert("Customer", **next(x for x in F.SONG_KHACH if x["name"] == "Lữ hành thử 05"))
	bo_dau_tay()
	kq, loi = goi(ls_nap.rematch)
	c("bỏ hết dấu sửa tay + Khớp lại → về đúng KHOP_KHACH / KHOP_HANG", loi is None
		and dong_khach() == ky_vong_khach(d) and dong_hang() == ky_vong_hang(d), loi)


# ═══ H2. Một-một: đích đã gán tay thì không tự khớp thêm ═══════════════════
def phan_h2(d, B0):
	print("\nH2. Một-một (§4.1): bản ghi đang dùng đã có dòng cũ gán tay vào thì không tự khớp thêm dòng cũ nào vào")
	LAN2 = "Khách thử Lân"  # tự khớp (bước 1) vào khách đang dùng cùng tên; "Khách thử Lan" để trống (song sinh)
	_, loi = nap(B0)
	k, h = lien_ket_khach(), lien_ket_hang()
	c("đầu: Lân tự khớp vào \"Khách thử Lân\", Lan trống; MH11 tự khớp vào Item MH11, MH13 trống", loi is None
		and k[LAN2] == (LAN2, 0) and k[LAN] == (None, 0) and h["MH11"] == ("MH11", 0) and h["MH13"] == (None, 0),
		(loi, k.get(LAN2), k.get(LAN), h.get("MH11"), h.get("MH13")))
	so_k = sum(1 for v in F.KHOP_KHACH.values() if v)
	so_h = sum(1 for v in F.KHOP_HANG.values() if v)
	lk_k = {**F.KHOP_KHACH, LAN: LAN2, LAN2: None}
	lk_h = {**F.KHOP_HANG, "MH13": "MH11", "MH11": None}

	sua_tay(KH, LAN, LAN2)  # quản trị: dòng cũ "Lan" chính là khách đang dùng "Lân"
	sua_tay(MH, "MH13", "MH11")
	kq, loi = goi(ls_nap.rematch)
	k, h = lien_ket_khach(), lien_ket_hang()
	c("Khớp lại: dòng tự khớp vào đích đã gán tay bị gỡ (Lân, MH11 → trống, manual 0); dòng gán tay giữ", loi is None
		and k[LAN] == (LAN2, 1) and k[LAN2] == (None, 0) and h["MH13"] == ("MH11", 1) and h["MH11"] == (None, 0),
		(loi, k[LAN], k[LAN2], h["MH13"], h["MH11"]))
	c("… các dòng khác giữ đúng KHOP_*; số đếm: nối = trước (Lan +1, Lân −1), sửa tay 1 + 1, đổi 1 + 1", loi is None
		and {n: v[0] for n, v in k.items()} == lk_k and {m: v[0] for m, v in h.items()} == lk_h
		and kq == {"customers": {"total": 30, "linked": so_k, "manual": 1, "changed": 1, "dangling": 0},
			"items": {"total": 16, "linked": so_h, "manual": 1, "changed": 1, "dangling": 0}}, kq)
	st, _ = goi(ls_nap.get_status)
	kv = ky_vong_khop(d, lk_k, lk_h, {LAN}, {"MH13"})
	c("get_status: Lân và MH11 vào danh sách chưa khớp, tỷ lệ tính lại", st["match"] == kv,
		(st["match"]["customers"], kv["customers"], st["match"]["items"], kv["items"]))
	kq, loi = goi(ls_nap.rematch)
	c("Khớp lại lần nữa: không đổi gì (ổn định)", loi is None and kq["customers"]["changed"] == 0
		and kq["items"]["changed"] == 0, (loi, kq))

	kq, loi = nap(B0)
	k, h = lien_ket_khach(), lien_ket_hang()
	c("nạp lại cùng file: liên kết tay áp lại, tự khớp trùng đích tay vẫn bị bỏ; số nối báo đúng", loi is None
		and {n: v[0] for n, v in k.items()} == lk_k and {m: v[0] for m, v in h.items()} == lk_h
		and k[LAN] == (LAN2, 1) and k[LAN2] == (None, 0) and h["MH13"] == ("MH11", 1) and h["MH11"] == (None, 0)
		and kq["linked"] == {"customers": so_k, "items": so_h} and kq["manual"] == {"customers": 1, "items": 1},
		loi or kq)

	# Gộp tay: hai dòng cũ cùng gán tay vào một bản ghi → cả hai giữ (máy chỉ không TỰ gộp)
	sua_tay(KH, LAN2, LAN2)
	sua_tay(MH, "MH11", "MH11")
	kq, loi = goi(ls_nap.rematch)
	k, h = lien_ket_khach(), lien_ket_hang()
	c("gộp tay (Lan + Lân → \"Khách thử Lân\"; MH13 + MH11 → MH11): Khớp lại giữ cả hai", loi is None
		and k[LAN] == (LAN2, 1) and k[LAN2] == (LAN2, 1) and h["MH13"] == ("MH11", 1) and h["MH11"] == ("MH11", 1),
		(loi, k[LAN], k[LAN2], h["MH13"], h["MH11"]))
	_, loi = nap(B0)
	k, h = lien_ket_khach(), lien_ket_hang()
	c("… nạp lại cũng giữ cả hai", loi is None and k[LAN] == (LAN2, 1) and k[LAN2] == (LAN2, 1)
		and h["MH13"] == ("MH11", 1) and h["MH11"] == ("MH11", 1), loi)

	# Desk: lưu một liên kết tay (controller) gỡ NGAY liên kết tự khớp trùng đích, không đụng dòng gán tay
	bo_dau_tay()
	_, loi = goi(ls_nap.rematch)
	c("trả hết về tự khớp → đúng KHOP_*", loi is None and dong_khach() == ky_vong_khach(d)
		and dong_hang() == ky_vong_hang(d), loi)
	sua_tay(KH, A, A)  # dòng gán tay khác (đích khác) — không bị đụng
	for cls, bang, cot, khoa, dich, bi_go in ((BCSalesHistoryCustomer, KH, "customer_name", LAN, LAN2, LAN2),
			(BCSalesHistoryItem, MH, "item_code", "MH13", "MH11", "MH11")):
		n = sua_tay(bang, khoa, dich)  # như Desk: validate() đặt manual = 1, rồi ghi; on_update chạy sau khi ghi
		frappe.db.sql(f"UPDATE `tab{bang}` SET modified = '2001-02-03 04:05:06', modified_by = 'ai@example.com' "
			"WHERE name = %s", (ten_dong(bang, cot, bi_go),))
		tu = len(frappe.db.queries)
		cls({"doctype": bang, "name": n, cot: khoa, ("customer" if bang == KH else "item"): dich, "manual": 1}).on_update()
		lk = lien_ket_khach() if bang == KH else lien_ket_hang()
		sua = q(f"SELECT modified, modified_by FROM `tab{bang}` WHERE name = %s", (ten_dong(bang, cot, bi_go),))[0]
		c(f"Desk ({bang}): lưu liên kết tay → dòng tự khớp trùng đích bị gỡ ngay (modified / modified_by cập nhật)",
			lk[khoa] == (dich, 1) and lk[bi_go] == (None, 0)
			and (sua[0].strftime("%Y-%m-%d %H:%M:%S.%f"), sua[1]) == (LUC, frappe.session.user), (lk[khoa], lk[bi_go], sua))
		cau = [x for x in frappe.db.queries[tu:] if "UPDATE" in str(x).upper()]
		c(f"… ({bang}) một lệnh UPDATE, theo cột Link + manual = 0 + khác khoá chính", len(cau) == 1, cau)
	k = lien_ket_khach()
	c("… dòng gán tay khác (A) và các dòng tự khớp khác không đổi", k[A] == (A, 1)
		and all(k[n] == (v, 0) for n, v in F.KHOP_KHACH.items() if n not in (A, LAN, LAN2)), k)
	n = ten_dong(KH, "customer_name", LAN2)
	frappe.db.sql(f"UPDATE `tab{KH}` SET customer = %s, manual = 1 WHERE name = %s", (LAN2, n))
	BCSalesHistoryCustomer({"doctype": KH, "name": ten_dong(KH, "customer_name", LAN), "customer_name": LAN,
		"customer": LAN2, "manual": 1}).on_update()
	k = lien_ket_khach()
	c("Desk: dòng GÁN TAY trùng đích không bị gỡ (gộp tay)", k[LAN] == (LAN2, 1) and k[LAN2] == (LAN2, 1), k)
	for cls, bang, row in ((BCSalesHistoryCustomer, KH, {"customer": None, "manual": 1}),
			(BCSalesHistoryCustomer, KH, {"customer": LAN2, "manual": 0}),
			(BCSalesHistoryItem, MH, {"item": "", "manual": 1})):
		tu = len(frappe.db.queries)
		cls({"doctype": bang, "name": "LS-THU", **row}).on_update()
		c(f"Desk ({bang} {row}): liên kết trống hoặc manual 0 → không UPDATE gì",
			not [x for x in frappe.db.queries[tu:] if "UPDATE" in str(x).upper()])
	bo_dau_tay()
	_, loi = goi(ls_nap.rematch)
	c("dọn: trả hết về tự khớp → đúng KHOP_*", loi is None and dong_khach() == ky_vong_khach(d)
		and dong_hang() == ky_vong_hang(d), loi)


# ═══ U. Khách / mã hàng đổi trên hệ thống mới: liên kết đang có được giữ ══
def phan_u(d, B0):
	print("\nU. Khách / mã hàng đổi tên, gộp, trùng tên trên hệ thống mới: \"Khớp lại\" và nạp lại giữ liên kết đang có")
	the_gioi()
	_, loi = nap(B0)
	c("(chuẩn bị) nạp file mặc định: tự khớp đúng KHOP_*", loi is None and dong_khach() == ky_vong_khach(d)
		and dong_hang() == ky_vong_hang(d), loi)
	E_, F_, LONG, HAI, MOT, NAM = ("NPP Thử Nghiệm E", "NPP Thử Nghiệm F", "NPP Thu Nghiem C", "Lữ hành thử 03",
		"Lữ hành thử 01", "Lữ hành thử 05")
	doi_ten("Customer", A, "Khách thử đã đổi tên", customer_name="Khách thử đã đổi tên")
	frappe.db.set_value("Customer", "KH-THU-0101", "customer_name", "Siêu thị thử tên khác")  # mã khách là mã số
	gop("Customer", HAI, MOT)
	insert("Customer", name="KH-THU-9001", customer_name="Showroom thử 01", customer_group="Showroom HN")  # trùng tên
	insert("Customer", name="KH-THU-9002", customer_name=LONG, customer_group="NPP")  # đúng tên hơn khách đang khớp lỏng
	doi_ten("Customer", F_, E_, customer_name=E_)  # thành đúng tên của dòng cũ E, vốn chưa khớp
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = %s", (NAM,))  # đích bị xoá, có khách khác cùng tên
	insert("Customer", name="KH-THU-9005", customer_name=NAM, customer_group="Du lịch")
	doi_ten("Item", "MH05", "SP-THU-0005", item_code="SP-THU-0005")  # đổi mã, tên hàng còn nguyên
	doi_ten("Item", "MH06", "SP-THU-0006", item_code="SP-THU-0006", item_name="Bánh thử tên khác")
	gop("Item", "MH02", "MH01")
	insert("Item", name="MH09", item_code="MH09", item_name="Tên thử khác", item_group="Hàng truyền thống",
		stock_uom="Hộp")  # MH09 đang nối SP-THU-0009 theo TÊN HÀNG; nay có Item đúng mã
	c("(điều kiện thử) Frappe đã sửa ô Link của dòng cũ theo tên mới, manual vẫn 0",
		[lien_ket_khach()[x] for x in (A, HAI, F_)] == [("Khách thử đã đổi tên", 0), (MOT, 0), (E_, 0)]
		and [lien_ket_hang()[x] for x in ("MH05", "MH06", "MH02")] == [("SP-THU-0005", 0), ("SP-THU-0006", 0),
			("MH01", 0)], (lien_ket_khach(), lien_ket_hang()))
	lk_k = {**F.KHOP_KHACH, A: "Khách thử đã đổi tên", HAI: MOT, F_: E_, LONG: "KH-THU-9002", NAM: "KH-THU-9005"}
	lk_h = {**F.KHOP_HANG, "MH05": "SP-THU-0005", "MH06": "SP-THU-0006", "MH02": "MH01", "MH09": "MH09"}
	so = {"customers": sum(1 for v in lk_k.values() if v), "items": sum(1 for v in lk_h.values() if v)}

	def dung(lk_k=lk_k, lk_h=lk_h) -> bool:
		return (lien_ket_khach() == {t: (v, 0) for t, v in lk_k.items()}
			and lien_ket_hang() == {m: (v, 0) for m, v in lk_h.items()})

	def lech(lk_k=lk_k, lk_h=lk_h) -> list:
		return ([(t, v, lk_k[t]) for t, v in lien_ket_khach().items() if v != (lk_k[t], 0)]
			+ [(m, v, lk_h[m]) for m, v in lien_ket_hang().items() if v != (lk_h[m], 0)])

	truoc = anh()
	pv, loi = goi(ls_nap.preview, tep=B0)
	c("preview chỉ đếm liên kết sửa tay (không có) — không đếm liên kết tự khớp; không ghi gì", loi is None
		and pv["manual"] == {"customers": {"kept": 0, "lost": 0}, "items": {"kept": 0, "lost": 0},
			"kinds": {"kept": [], "lost": []}} and anh() == truoc, loi or pv["manual"])
	kq, loi = goi(ls_nap.rematch)
	c("Khớp lại: đổi tên (cả mã lẫn tên, chỉ tên), gộp, trùng tên, đổi thành tên dòng cũ khác → liên kết giữ nguyên;"
		" khớp lỏng → chuyển sang khách đúng tên, mã đúng; đích bị xoá → khớp lại từ đầu", loi is None and dung(),
		(loi, lech()))
	c("… số đếm: chỉ hai khách và một mã đổi, một liên kết treo", loi is None and kq == {
		"customers": {"total": 30, "linked": so["customers"], "manual": 0, "changed": 2, "dangling": 1},
		"items": {"total": 16, "linked": so["items"], "manual": 0, "changed": 1, "dangling": 0}}, kq)
	kq, loi = goi(ls_nap.rematch)
	c("… bấm lần nữa: không đổi gì", loi is None and kq["customers"]["changed"] == kq["items"]["changed"] == 0
		and dung(), (loi, kq))
	kq, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	c("nạp lại chính file cũ: mọi liên kết giữ nguyên, số nối báo đúng", loi is None and dung()
		and kq["linked"] == so and kq["manual"] == {"customers": 0, "items": 0}, (loi, lech(), kq and kq["linked"]))
	dao = bien_the(d, customers=list(reversed(d["customers"])), items=list(reversed(d["items"])))
	_, loi = nap(trang(dao["raw"]))
	c("nạp file xếp ngược (mã LSK / LSM đổi hết): liên kết theo đúng tên / mã cũ", loi is None and dung(), (loi, lech()))
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name IN ('KH-THU-9005', 'KH-THU-9002')")
	_, loi = nap(B0)
	lk_k2 = {**lk_k, NAM: None, LONG: "NPP Thử Nghiệm C"}
	c("đích bị xoá rồi nạp lại: hai dòng đó khớp lại từ đầu (một về khách khớp lỏng, một trống), dòng khác giữ",
		loi is None and dung(lk_k2), (loi, lech(lk_k2)))

	# Bỏ dấu "Sửa tay" trên Desk: dòng về cho máy tìm TỪ ĐẦU, không giữ liên kết quản trị vừa bỏ
	luu_desk(KH, "NPP Thử Nghiệm H", customer="KH-THU-9001")
	luu_desk(MH, "MH03", item="MH99")
	_, loi = goi(ls_nap.rematch)
	c("Desk gán tay (H → khách không cùng tên, MH03 → MH99): Khớp lại giữ", loi is None
		and lien_ket_khach()["NPP Thử Nghiệm H"] == ("KH-THU-9001", 1) and lien_ket_hang()["MH03"] == ("MH99", 1), loi)
	luu_desk(KH, "NPP Thử Nghiệm H", manual=0)
	luu_desk(MH, "MH03", manual=0)
	c("Desk bỏ dấu \"Sửa tay\": liên kết trống ngay, manual 0", lien_ket_khach()["NPP Thử Nghiệm H"] == (None, 0)
		and lien_ket_hang()["MH03"] == (None, 0), (lien_ket_khach()["NPP Thử Nghiệm H"], lien_ket_hang()["MH03"]))
	luu_desk(KH, "Khách thử 003", customer=None)  # quản trị xoá trống dòng vốn khớp đúng tên, rồi trả lại cho máy
	luu_desk(KH, "Khách thử 003", manual=0)
	_, loi = goi(ls_nap.rematch)
	k = lien_ket_khach()
	c("… Khớp lại: H không có khách cùng tên → vẫn trống; dòng khớp đúng tên → nối lại", loi is None
		and k["NPP Thử Nghiệm H"] == (None, 0) and k["Khách thử 003"] == ("Khách thử 003", 0), loi)

	# File mới có thêm một dòng cũ ĐÚNG tên hơn dòng đang khớp lỏng
	the_gioi()
	LAN2 = "Khách thử Lân"
	thieu = bien_the(d, rows=[r for r in d["rows"] if r["customer"] != LAN2],
		customers=[x for x in d["customers"] if x["name"] != LAN2])
	_, loi = nap(trang(thieu["raw"]))
	c("file không có dòng \"Lân\": dòng \"Lan\" khớp lỏng vào khách \"Lân\"", loi is None
		and lien_ket_khach()[LAN] == (LAN2, 0), (loi, lien_ket_khach().get(LAN)))
	_, loi = nap(B0, F.MOC)
	c("nạp file có cả \"Lân\": dòng đúng tên lấy khách, dòng khớp lỏng để trống", loi is None
		and dong_khach() == ky_vong_khach(d), (loi, lien_ket_khach()[LAN], lien_ket_khach()[LAN2]))


# ═══ I. Controller hai bảng chiều ═══════════════════════════════════════════
def phan_i():
	print("\nI. Controller BC Sales History Customer / Item (chỉ chạy khi lưu trên Desk)")
	for cls, lk in ((BCSalesHistoryCustomer, "customer"), (BCSalesHistoryItem, "item")):
		ten = cls.__name__

		def con_lai(truoc, moi, cls=cls, lk=lk):
			"""(liên kết, manual) sau validate(); truoc = bản đang lưu, moi = bản trên form."""
			x = cls({"doctype": "x", "name": "LS-THU", **moi})
			x.get_doc_before_save = lambda: truoc
			x.validate()
			return x.get(lk) or None, x.manual

		def luu(truoc, moi, con_lai=con_lai):
			return con_lai(truoc, moi)[1]

		c(f"{ten}: đổi liên kết → manual = 1", luu({lk: "A", "manual": 0}, {lk: "B", "manual": 0}) == 1)
		c(f"{ten}: xoá trống liên kết (\"\" hay None) → manual = 1", luu({lk: "A", "manual": 0}, {lk: "", "manual": 0})
			== 1 and luu({lk: "A", "manual": 0}, {lk: None, "manual": 0}) == 1)
		c(f"{ten}: gán liên kết cho dòng đang trống → manual = 1", luu({lk: None, "manual": 0}, {lk: "B", "manual": 0})
			== 1)
		c(f"{ten}: không đổi liên kết → manual giữ nguyên (0 vẫn 0, 1 vẫn 1; None ≡ \"\")",
			luu({lk: "A", "manual": 0}, {lk: "A", "manual": 0}) == 0
			and luu({lk: "A", "manual": 1}, {lk: "A", "manual": 1}) == 1
			and luu({lk: None, "manual": 0}, {lk: "", "manual": 0}) == 0)
		c(f"{ten}: bỏ dấu manual mà không đổi liên kết → liên kết bị xoá trống, manual 0 (\"Khớp lại\" tìm từ đầu)",
			con_lai({lk: "A", "manual": 1}, {lk: "A", "manual": 0}) == (None, 0)
			and con_lai({lk: None, "manual": 1}, {lk: "", "manual": 0}) == (None, 0))
		c(f"{ten}: … bỏ dấu và đổi sang bản ghi khác cùng lúc → vẫn là sửa tay, liên kết mới",
			con_lai({lk: "A", "manual": 1}, {lk: "B", "manual": 0}) == ("B", 1))
		c(f"{ten}: … dòng tự khớp (manual 0 từ trước) lưu lại, hoặc đánh dấu xác nhận → liên kết còn nguyên",
			con_lai({lk: "A", "manual": 0}, {lk: "A", "manual": 0}) == ("A", 0)
			and con_lai({lk: "A", "manual": 0}, {lk: "A", "manual": 1}) == ("A", 1)
			and con_lai(None, {lk: "B", "manual": 0}) == ("B", 0))
		c(f"{ten}: bản ghi mới (chưa có bản trước) → không đụng manual", luu(None, {lk: "B", "manual": 0}) == 0)
		frappe.cache().store["bc:thu"] = "1"
		cho = len(frappe.db.after_commit)
		cls({"doctype": "x", "name": "LS-THU", lk: "A"}).on_update()
		c(f"{ten}: on_update xoá cache bc ngay + hẹn xoá sau commit", "bc:thu" not in frappe.cache().store
			and len(frappe.db.after_commit) == cho + 1)
		frappe.cache().store["bc:thu"] = "1"
		frappe.db.commit()
		c(f"{ten}: … commit → xoá lần nữa", "bc:thu" not in frappe.cache().store)


# ═══ J. Cài đặt ═════════════════════════════════════════════════════════════
def phan_j(d, B0):
	print("\nJ. set_cutover / set_in_reports / set_kind / clear: kiểm giá trị, Version chỉ khi đổi, xoá cache")

	def thu(nhan, fn, *a, chua=()):
		tu, nv, truoc = len(frappe.db.queries), len(versions()), ls_luu()
		_, loi = goi(fn, *a)
		c(nhan, la_loi(loi, *chua) and not lenh_ghi(tu) and len(versions()) == nv and ls_luu() == truoc, loi)

	for v in ("2026-4", "2026-13", "", None, "abcd", "2026-04 ", 202604, "２０２６-04"):
		thu(f"set_cutover({v!r}) sai dạng → từ chối, không ghi", ls_nap.set_cutover, v, chua=("YYYY-MM",))
	for v in ("2022-12", "2026-07", "2030-01"):
		thu(f"set_cutover({v!r}) không phải tháng đã nạp → từ chối", ls_nap.set_cutover, v, chua=("tháng đã nạp",))
	nv, stamp = len(versions()), _ls.stamp()
	frappe.cache().store["bc:thu"] = "1"
	frappe.db.last_for_update = None
	kq, loi = goi(ls_nap.set_cutover, "2025-12")
	c("set_cutover(2025-12): đổi, Version [ls_cutover 2026-04 → 2025-12], xoá cache, stamp đổi", loi is None
		and kq == {"cutover": "2025-12", "changed": True, "cutover_by": "admin"} and ls_luu()["ls_cutover"] == "2025-12"
		and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_cutover", F.MOC, "2025-12"]])]
		and "bc:thu" not in frappe.cache().store and _ls.stamp() != stamp, (loi, kq))
	c("… khoá BC Settings (FOR UPDATE) trước khi ghi", frappe.db.last_for_update is True)
	st, _ = goi(ls_nap.get_status)
	c("… get_status: mốc mới, đuôi sau mốc tính lại", st["cutover"] == "2025-12"
		and st["late"] == sau(d["rows"], "2025-12"))
	frappe.cache().store["bc:thu"] = "1"
	kq, loi = goi(ls_nap.set_cutover, "2025-12")
	c("set_cutover cùng giá trị: changed False, không Version, không xoá cache", loi is None and kq["changed"] is False
		and len(versions()) == nv + 1 and "bc:thu" in frappe.cache().store)
	goi(ls_nap.set_cutover, F.MOC)

	for v in ("yes", "2", "", None, "on", "1.0", "tru"):
		thu(f"set_in_reports({v!r}) → từ chối (chỉ 0 / 1 / true / false)", ls_nap.set_in_reports, v,
			chua=("0 hoặc 1",))
	nv = len(versions())
	kq, loi = goi(ls_nap.set_in_reports, "0")
	c("set_in_reports(\"0\") khi đang bật (lần nạp đầu tự bật): tắt, Version [ls_in_reports 1 → 0]", loi is None
		and kq == {"in_reports": False, "changed": True} and not _ls.in_reports() and ls_luu()["ls_in_reports"] == "0"
		and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_in_reports", 1, 0]])], (loi, kq))
	nv = len(versions())
	kq, loi = goi(ls_nap.set_in_reports, "1")
	c("set_in_reports(\"1\"): bật, Version [ls_in_reports 0 → 1]", loi is None and kq == {"in_reports": True,
		"changed": True} and _ls.in_reports() and versions()[nv:] == [("BC Settings", "BC Settings",
		[["ls_in_reports", 0, 1]])], (loi, kq))
	for v in (True, "true", " TRUE ", 1):
		kq, loi = goi(ls_nap.set_in_reports, v)
		c(f"set_in_reports({v!r}) khi đang bật: changed False, không Version", loi is None and kq["changed"] is False
			and len(versions()) == nv + 1, loi)
	kq, loi = goi(ls_nap.set_in_reports, "false")
	c("set_in_reports(\"false\"): tắt, Version [1 → 0]", loi is None and kq == {"in_reports": False, "changed": True}
		and not _ls.in_reports() and versions()[-1][2] == [["ls_in_reports", 1, 0]], (loi, kq))

	for g in ("Hàng Tết", "hàng ttết", "Hàng TTết ", "", None):
		thu(f"set_kind({g!r}, tet): không phải nhóm hàng cũ đã nạp (so y hệt) → từ chối", ls_nap.set_kind, g, "tet",
			chua=("Nhóm hàng cũ",))
	for k in ("tết", "TET", "x", 1):
		thu(f"set_kind(\"Sản phẩm\", {k!r}): loại sai → từ chối", ls_nap.set_kind, "Sản phẩm", k, chua=("Loại hàng",))
	nv, stamp = len(versions()), _ls.stamp()
	kq, loi = goi(ls_nap.set_kind, "Sản phẩm", "tet")
	c("set_kind(\"Sản phẩm\", tet): lưu ghi đè, Version, stamp đổi", loi is None and kq == {"old_group": "Sản phẩm",
		"kind": "tet", "default_kind": "other", "overridden": True, "changed": True}
		and _ls.cfg()["kind_map"] == {"Sản phẩm": "tet"} and versions()[nv:] == [("BC Settings", "BC Settings",
		[["ls_kind_map", "", "{\"Sản phẩm\": \"tet\"}"]])] and _ls.stamp() != stamp, (loi, kq))
	goi(ls_nap.set_kind, "Hàng TTết", "traditional")
	st, _ = goi(ls_nap.get_status)
	c("… get_status kinds: hai nhóm ghi đè, phần còn lại mặc định", st["kinds"] == ky_vong_loai(d, F.KHOP_HANG,
		ghi_de={"Sản phẩm": "tet", "Hàng TTết": "traditional"}), st["kinds"])
	c("… _ls.group_kinds khớp", _ls.group_kinds(["Sản phẩm", "Hộp", "Hàng TTết"]) == {
		"Sản phẩm": {"kind": "tet", "default_kind": "other", "overridden": True},
		"Hộp": {"kind": "other", "default_kind": "other", "overridden": False},
		"Hàng TTết": {"kind": "traditional", "default_kind": "tet", "overridden": True}})
	nv = len(versions())
	kq, loi = goi(ls_nap.set_kind, "Sản phẩm", "tet")
	c("set_kind cùng giá trị: changed False, không Version", loi is None and kq["changed"] is False
		and len(versions()) == nv)
	kq, loi = goi(ls_nap.set_kind, "Sản phẩm", "")
	_, loi2 = goi(ls_nap.set_kind, "Hàng TTết", "")
	c("set_kind(…, \"\"): trở về mặc định; bản đồ rỗng → ô trống", loi is None and loi2 is None
		and kq == {"old_group": "Sản phẩm", "kind": "other", "default_kind": "other", "overridden": False,
		"changed": True} and _ls.cfg()["kind_map"] == {} and not ls_luu().get("ls_kind_map")
		and len(versions()) == nv + 2, (loi, loi2, kq))

	goi(ls_nap.set_in_reports, 1)
	goi(ls_nap.set_kind, "Hộp", "tet")
	nv = len(versions())
	frappe.cache().store["bc:thu"] = "1"
	kq, loi = goi(ls_nap.clear)
	c("clear(): trả số dòng đã xoá; ba bảng trống; bốn ô ls_* về trống / 0", loi is None
		and kq == {"rows": 3249, "customers": 30, "items": 16} and dem(FACT) == dem(KH) == dem(MH) == 0
		and ls_luu() == {"ls_cutover": "", "ls_in_reports": "0", "ls_kind_map": "", "ls_info": ""}, (loi, kq, ls_luu()))
	c("… một Version ghi đủ ba thay đổi; xoá cache", versions()[nv:] == [("BC Settings", "BC Settings", [
		["ls_cutover", F.MOC, ""], ["ls_in_reports", 1, 0], ["ls_kind_map", "{\"Hộp\": \"tet\"}", ""]])]
		and "bc:thu" not in frappe.cache().store, versions()[nv:])
	st = goi(ls_nap.get_status)[0]
	c("… available / in_reports False; get_status ready nhưng trống (chỉ có state để so)", not _ls.available()
		and not _ls.in_reports() and len(st["state"] or "") == 16 and st == {**RONG, "ready": True, "state": st["state"]},
		st)
	kq, loi = goi(ls_nap.clear)
	c("clear() lần nữa: không Version mới", loi is None and kq == {"rows": 0, "customers": 0, "items": 0}
		and len(versions()) == nv + 1)
	thu("set_in_reports(1) khi chưa có số cũ → từ chối rõ ràng", ls_nap.set_in_reports, 1, chua=("chưa bật được",))
	thu("set_cutover khi chưa nạp → từ chối", ls_nap.set_cutover, F.MOC, chua=("tháng đã nạp",))
	thu("set_kind khi chưa nạp → từ chối", ls_nap.set_kind, "Hộp", "tet", chua=("Nhóm hàng cũ",))
	kq, loi = goi(ls_nap.rematch)
	c("rematch khi chưa nạp: số đếm 0", loi is None and kq["customers"]["total"] == 0 and kq["items"]["total"] == 0)
	_, loi = nap(B0)
	c("nạp lại file mặc định sau clear: mốc gợi ý, công tắc bật như lần nạp đầu", loi is None
		and _ls.cfg()["cutover"] == F.MOC and _ls.in_reports(), (loi, ls_luu()))


# ═══ K. Mốc gợi ý chặn theo số hệ thống mới; tháng trùng ═════════════════════
def hoa_don(ten, ngay, tien, docstatus=1, is_return=0, is_opening="No"):
	insert("Sales Invoice", name=ten, docstatus=docstatus, posting_date=ngay, net_total=tien, is_return=is_return,
		is_opening=is_opening, customer="Khách thử 001", customer_name="Khách thử 001", customer_group="Khách lẻ")


def phan_k(d, B0):
	print("\nK. Mốc gợi ý chặn ở tháng trước tháng đầu hệ thống mới có bán; tháng trùng hai nguồn")
	hoa_don("SI-THU-B", "2025-12-01", 1_000_000, docstatus=0)            # nháp
	hoa_don("SI-THU-C", "2025-11-01", 1_000_000, docstatus=2)            # đã huỷ
	hoa_don("SI-THU-D", "2025-10-05", -2_000_000, is_return=1)           # trả hàng
	hoa_don("SI-THU-E", "2025-09-01", 3_000_000, is_opening="Yes")       # opening
	hoa_don("SI-THU-F", "2025-08-01", 0)                                 # 0 đồng
	hoa_don("SI-THU-A", "2026-03-10", 5_000_000)
	hoa_don("SI-THU-G", "2026-04-20", 7_000_000)
	hoa_don("SI-THU-H", "2026-04-21", -1_000_000, is_return=1)           # trả hàng trong tháng trùng: không tính
	goi(ls_nap.clear)
	pv, loi = goi(ls_nap.preview, tep=B0)
	c("preview: tháng đầu hệ thống mới = 2026-03 (bỏ nháp, huỷ, trả hàng, opening, 0 đồng)",
		loi is None and pv["live_first"] == "2026-03", loi or pv["live_first"])
	c("… mốc gợi ý chặn về 2026-02 (file gợi ý 2026-04); commit sẽ dùng 2026-02", pv["suggested"] == "2026-02"
		and pv["suggested_file"] == F.MOC and pv["cutover"]["value"] == "2026-02" and pv["cutover"]["why"] == "goi_y",
		pv["cutover"])
	c("… không tháng trùng; đuôi sau mốc = 2026-03 → 2026-06", pv["overlap"] == []
		and pv["late"] == sau(d["rows"], "2026-02"), pv["late"])
	# Bán ra từng tháng: 03/2024 499.999 · 12/2025 200.000 · 03/2026 5 triệu · 04/2026 7 triệu · 05/2026 6 triệu
	# → trung vị 5 triệu, ngưỡng "bán đều" 500.000
	hoa_don("SI-THU-S1", "2024-03-15", 499_999)
	hoa_don("SI-THU-S2", "2025-12-31", 200_000)
	hoa_don("SI-THU-S3", "2026-05-04", 6_000_000)
	pv, loi = goi(ls_nap.preview, tep=B0)
	c("hai hoá đơn lẻ lùi ngày (03/2024, 12/2025) không kéo mốc gợi ý lùi theo: vẫn 2026-02, nhưng báo hai tháng đó trùng",
		loi is None and pv["live_first"] == "2026-03" and pv["cutover"]["value"] == pv["suggested"] == "2026-02"
		and pv["overlap"] == [{"month": "2024-03", "live_sales": 499_999}, {"month": "2025-12", "live_sales": 200_000}],
		loi or (pv["live_first"], pv["cutover"], pv["overlap"]))
	frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name = 'SI-THU-S2'")
	hoa_don("SI-THU-S4", "2024-03-20", 1)                                # 03/2024 thành đúng 500.000 = 10 % trung vị

	def goi_y_moi(nhan, dau, goi_y):
		pv, loi = goi(ls_nap.preview, tep=B0)
		c(f"… {nhan}: hệ thống mới bắt đầu từ {dau}, mốc gợi ý {goi_y}", loi is None and pv["live_first"] == dau
			and pv["suggested"] == pv["cutover"]["value"] == goi_y, loi or (pv["live_first"], pv["suggested"]))
		return pv

	goi_y_moi("03/2024 bán ra đúng 10 % trung vị nhưng đứng riêng → không mở đầu gì", "2026-03", "2026-02")
	hoa_don("SI-THU-S5", "2024-04-02", 499_999)
	goi_y_moi("04/2024 thiếu một đồng để tới 10 % → vẫn đứng riêng", "2026-03", "2026-02")
	hoa_don("SI-THU-S6", "2024-04-02", 1)
	goi_y_moi("03 và 04/2024 đều đúng 10 % trung vị → hai tháng liền nhau", "2024-03", "2024-02")
	frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name LIKE 'SI-THU-S%'")
	# Hai tháng liền nhau mỗi tháng MỘT hoá đơn rất to (kèm ba hoá đơn trả), trước khi hệ thống mới chạy đều 21 hoá đơn
	# một tháng: trung vị số hoá đơn (1, 1, 21, 21) là 11 → một hoá đơn chưa tới 10 %; tính cả hoá đơn trả thì qua
	for t in ("2025-06", "2025-07"):
		hoa_don(f"SI-THU-N{t}", f"{t}-10", 90_000_000)
		for i in range(3):
			hoa_don(f"SI-THU-N{t}-{i}", f"{t}-1{i}", -1_000, is_return=1)
	for t in ("2026-03", "2026-04"):
		for i in range(20):
			hoa_don(f"SI-THU-M{t}-{i:02d}", f"{t}-11", 1_000)
	pv = goi_y_moi("06 và 07/2025 mỗi tháng một hoá đơn 90 triệu trước khi chạy thật", "2026-03", "2026-02")
	c("… hai tháng đó vẫn hiện ở overlap (cộng cả hai nguồn)", pv["overlap"] == [
		{"month": "2025-06", "live_sales": 90_000_000}, {"month": "2025-07", "live_sales": 90_000_000}], pv["overlap"])
	frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name LIKE 'SI-THU-M%' OR name LIKE 'SI-THU-N%'")
	# Hệ thống mới vừa chạy một tháng (05/2026), trước đó có một tháng chạy thử (08/2025): chưa có hai tháng liền nhau
	# → lấy tháng bán đều CUỐI, không phải tháng chạy thử
	frappe.db.sql("UPDATE `tabSales Invoice` SET posting_date = '2025-08-20' WHERE name = 'SI-THU-A'")
	frappe.db.sql("UPDATE `tabSales Invoice` SET posting_date = '2026-05-20' WHERE name = 'SI-THU-G'")
	goi_y_moi("hệ thống mới vừa chạy một tháng, trước đó chạy thử 08/2025", "2026-05", F.MOC)
	frappe.db.sql("UPDATE `tabSales Invoice` SET posting_date = '2026-03-10' WHERE name = 'SI-THU-A'")
	frappe.db.sql("UPDATE `tabSales Invoice` SET posting_date = '2026-04-20' WHERE name = 'SI-THU-G'")
	kq, loi = goi(ls_nap.commit, sha(B0), F.MOC, tep=B0)
	c("commit chọn mốc 2026-04: cutover_why \"chon\", ls_info.suggested = 2026-02", loi is None
		and kq["cutover"] == F.MOC and kq["cutover_why"] == "chon" and kq["suggested"] == "2026-02"
		and _ls.cfg()["info"]["suggested"] == "2026-02", (loi, kq))
	st, _ = goi(ls_nap.get_status)
	c("get_status: live_first 2026-03; overlap = 2026-03 (5 triệu), 2026-04 (7 triệu, trả hàng không trừ)",
		st["live_first"] == "2026-03" and st["overlap"] == [{"month": "2026-03", "live_sales": 5_000_000},
		{"month": "2026-04", "live_sales": 7_000_000}], st["overlap"])
	pv, _ = goi(ls_nap.preview, tep=B0)
	c("preview lại cùng file: giữ mốc đang dùng 2026-04 (\"giu\"), báo hai tháng trùng", pv["cutover"]["value"] == F.MOC
		and pv["cutover"]["why"] == "giu" and [x["month"] for x in pv["overlap"]] == ["2026-03", F.MOC], pv["cutover"])
	kq, loi = goi(ls_nap.commit, sha(B0), "", tep=B0)
	c("commit không chọn mốc (\"\"): giữ 2026-04", loi is None and kq["cutover"] == F.MOC and kq["cutover_why"] == "giu")
	hoa_don("SI-THU-I", "2022-06-10", 4_000_000)
	hoa_don("SI-THU-J", "2022-07-10", 4_000_000)
	goi(ls_nap.clear)
	pv, _ = goi(ls_nap.preview, tep=B0)
	c("hệ thống mới có bán TỪ TRƯỚC tháng đầu của file → không có mốc gợi ý (\"khong_co\"), không đuôi",
		pv["live_first"] == "2022-06" and pv["suggested"] is None and pv["cutover"]["value"] is None
		and pv["cutover"]["why"] == "khong_co" and pv["late"] is None and pv["overlap"] == [], pv["cutover"])
	nv = len(versions())
	kq, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	c("… commit vẫn nạp, mốc để trống (không Version vì vẫn trống); chưa dùng được", loi is None
		and kq["cutover"] is None and kq["cutover_why"] == "khong_co" and ls_luu()["ls_cutover"] == ""
		and len(versions()) == nv and not _ls.available(), (loi, kq))
	_, loi = goi(ls_nap.set_in_reports, 1)
	c("… set_in_reports(1) bị từ chối khi chưa có mốc", la_loi(loi, "chưa bật được"), loi)
	_, loi = goi(ls_nap.set_cutover, "2026-01")
	c("… đặt mốc bằng tay → dùng được", loi is None and _ls.available(), loi)
	frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name LIKE 'SI-THU-%'")
	c("_goi_y: chặn rơi vào tháng không có số → lùi về tháng có số gần nhất; không còn gì → None",
		ls_nap._goi_y(["2023-01", "2023-03"], "2023-03", "2023-03") == "2023-01"
		and ls_nap._goi_y(["2023-01"], None, None) is None and ls_nap._goi_y(["2024-05"], "2024-05", "2024-05") is None
		and ls_nap._goi_y(["2024-05", "2024-06"], "2024-06", None) == "2024-06"
		and ls_nap._goi_y(["2024-05", "2024-06"], "2024-06", "2030-01") == "2024-06")
	_, loi = nap(B0, F.MOC)
	c("nạp lại file mặc định, mốc 2026-04", loi is None and _ls.cfg()["cutover"] == F.MOC, loi)


# ═══ L. Kênh / loại hàng của nhãn cũ ════════════════════════════════════════
def phan_l(d):
	print("\nL. Nhóm khách cũ → kênh (gộp về \"khac\" khi không nhóm đang dùng nào thuộc kênh); loại hàng")
	frappe.cache().store.clear()
	kq = _ls.old_channels(["NPP", "MT", "Du lịch", "Showroom", "Khác", "Co.op", "co.op", "Chuỗi thử", "Đại lý thử",
		"Tour thử", "", None, "SIÊU THỊ thử"])
	# "co.op" chỉ khác hoa thường với nhóm đang dùng DUY NHẤT "Co.op" → kênh của nhóm đó (bước n1 của §4.2, V1-10)
	c("old_channels: trùng tên nhóm đang dùng (y hệt / n1) / từ khoá trên tên không dấu", kq == {"NPP": "npp",
		"MT": "mt", "Du lịch": "dulich", "Showroom": "showroom", "Khác": "khac", "Co.op": "mt", "co.op": "mt",
		"Chuỗi thử": "mt", "Đại lý thử": "npp", "Tour thử": "dulich", "": "khac", "SIÊU THỊ thử": "mt"}, kq)
	frappe.db.sql("DELETE FROM `tabCustomer Group` WHERE name IN ('Showroom', 'Showroom HN')")
	frappe.cache().store.clear()
	c("không còn Customer Group nào thuộc kênh showroom → nhóm cũ \"Showroom\" gộp về khac",
		_ls.old_channels(["Showroom", "NPP"]) == {"Showroom": "khac", "NPP": "npp"})
	st, _ = goi(ls_nap.get_status)
	c("… get_status groups: Showroom → khac / \"Khác\"", st["groups"] == ky_vong_nhom(d, kenh={**KENH_CU,
		"Showroom": "khac"}), st["groups"])
	for n, p, l, r in CAY_NHOM:
		if n in ("Showroom", "Showroom HN"):
			insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=l, rgt=r,
				is_group=int(r - l > 1))
	frappe.cache().store.clear()
	kq = [_ls.default_kind(x) for x in ("Hàng TTết", "hàng tết", "HANG TET", "Hàng Tết ", "Hàng truyền thống",
		"Hang truyen thong", "Sản phẩm", "", None, "Hàng Tết 2")]
	c("default_kind: so z() với nhóm Tết / truyền thống của BC Settings", kq == ["tet", "tet", "tet", "tet",
		"traditional", "traditional", "other", "other", "other", "other"], kq)
	kq = [_ls.live_kind(x) for x in ("Hàng Tết", "Hàng truyền thống", "Sản phẩm khác", "hàng tết", "Hàng TTết", None)]
	c("live_kind: so y hệt tên nhóm của Item đang dùng", kq == ["tet", "traditional", "other", "other", "other",
		"other"], kq)
	single("BC Settings", tet_item_group="Bánh Tết", traditional_item_group="Bánh thường")
	c("… theo đúng nhóm khai trong BC Settings", _ls.default_kind("Banh Tet") == "tet"
		and _ls.default_kind("Hàng TTết") == "other" and _ls.live_kind("Bánh thường") == "traditional")
	single("BC Settings", tet_item_group="Hàng Tết", traditional_item_group="Hàng truyền thống")
	c("tháng / năm TC", _ls.add_month("2026-01", -1) == "2025-12" and _ls.add_month("2025-12", 13) == "2027-01"
		and _ls.month_of("2026-04-30") == "2026-04" and _ls.fy_of("2026-04", 5) == 2025 and _ls.fy_of("2026-05", 5)
		== 2026 and [str(x) for x in _ls.fy_bounds(2025, 5)] == ["2025-05-01", "2026-04-30"]
		and _ls.fy_name(2025, 5) == "2025–26" and _ls.fy_name(2099, 5) == "2099–00" and _ls.fy_name(2025, 1) == "2025"
		and [str(x) for x in _ls.fy_bounds(2025, 1)] == ["2025-01-01", "2025-12-31"] and _ls.fy_start_month() == 5)


# ═══ M. Quyền ═══════════════════════════════════════════════════════════════
class Gian:
	"""frappe.request giả: đếm mỗi lần ai đó chạm vào .files (đọc file tải lên)."""

	def __init__(self):
		self.cham = 0

	@property
	def files(self):
		self.cham += 1
		return {}


def phan_m(B0):
	print("\nM. Quyền: chỉ System Manager; người không phải quản trị bị chặn TRƯỚC khi đọc file tải lên")
	args = {"preview": (), "commit": (sha(B0),), "get_status": (), "set_cutover": (F.MOC,), "set_in_reports": (1,),
		"set_kind": ("Hộp", "tet"), "rematch": (), "clear": ()}
	for user in (VIEWER, "Guest", "nguoi-la@example.com"):
		frappe.session.user = user
		sai = []
		for ten in PP:
			g = Gian()
			frappe.request = frappe.local.request = g
			tu = len(frappe.db.queries)
			try:
				getattr(ls_nap, ten)(*args[ten])
				sai.append((ten, "không bị chặn"))
			except frappe.PermissionError:
				if g.cham or len(frappe.db.queries) != tu:
					sai.append((ten, "chạm file / DB trước khi chặn"))
			except Exception as e:  # noqa: BLE001
				sai.append((ten, type(e).__name__))
			finally:
				frappe.clear_request()
		c(f"{user}: cả tám method → PermissionError, không chạm file tải lên, không một truy vấn", not sai, sai)
	frappe.session.user = ADMIN
	truoc = anh()
	frappe.ROLES[SM] = ["System Manager"]
	frappe.session.user = SM
	try:
		st, loi = goi(ls_nap.get_status)
		kq, loi2 = nap(B0)
		chu = q(f"SELECT DISTINCT owner FROM `tab{FACT}`")
	finally:
		frappe.session.user = ADMIN
	c("System Manager không phải Administrator: được xem và nạp; owner các dòng = người nạp", loi is None
		and loi2 is None and st["ready"] and kq["rows"] == 3249 and chu == [(SM,)], (loi, loi2, chu))
	_, loi = nap(B0)
	c("(nạp lại bằng Administrator) như trước", loi is None and anh()[FACT] == truoc[FACT], loi)


# ═══ N. Riêng tư khi lỗi ════════════════════════════════════════════════════
def phan_n(d, B0):
	print("\nN. Riêng tư: lỗi ở đâu cũng không lộ tên khách / mã / tên hàng (thông báo, Error Log, HTTP)")
	ten_p = {x["name"]: f"{POISON} {x['name']}" for x in d["customers"]}
	ma_p = {x["code"]: f"{POISON}-{x['code']}" for x in d["items"]}
	dp = bien_the(d, rows=[{**r, "customer": ten_p[r["customer"]], "item": ma_p[r["item"]]} for r in d["rows"]],
		customers=[{**x, "name": ten_p[x["name"]]} for x in d["customers"]],
		items=[{**x, "code": ma_p[x["code"]], "name": f"{POISON} {x['name']}"} for x in d["items"]])
	TEN = ten_cua(d) + ten_cua(dp)

	def sua(f):
		raw = copy.deepcopy(dp["raw"])
		f(raw)
		return trang(raw)

	def trung_ten(raw):
		raw["custs"][1] = raw["custs"][0]

	def ten_dai(raw):
		raw["custs"][0] = POISON * 30

	def thang_sai(raw):
		raw["months"][3] = POISON

	def so_sai(raw):
		raw["F"]["rev"] = POISON + "," + raw["F"]["rev"].split(",", 1)[1]

	def trung_ma(raw):
		raw["items"][2] = raw["items"][0]

	def mat_khoa(raw):
		del raw["custs"]

	hong = {"tên khách trùng": sua(trung_ten), "tên khách quá dài": sua(ten_dai), "tháng sai dạng": sua(thang_sai),
		"số hệ 36 sai": sua(so_sai), "mã hàng trùng": sua(trung_ma), "thiếu khoá": sua(mat_khoa),
		"HTML không có RAW": f"<html><p>{TEN[0]} {POISON} {TEN[-1]}</p></html>".encode(),
		"JSON việc khác": json.dumps({"khach": TEN[:5], "x": POISON}, ensure_ascii=False).encode(),
		"UTF-16": (POISON + " ".join(TEN)).encode("utf-16")}
	frappe.LOGGED.clear()
	sai = []
	for nhan, b in hong.items():
		for fn, a in ((ls_nap.preview, ()), (ls_nap.commit, (sha(b),))):
			_, loi = goi(fn, *a, tep=b)
			if not isinstance(loi, frappe.ValidationError) or lo_ra(loi, TEN):
				sai.append((nhan, fn.__name__, lo_ra(loi, TEN) or loi))
	c("file hỏng chứa tên / POISON (chín kiểu) → preview và commit từ chối, thông báo sạch", not sai, sai)
	c("… lỗi của file không ghi Error Log", frappe.LOGGED == [], frappe.LOGGED)

	goc = ls_nap._buoc

	def gay(o_buoc):
		def f(ten, *a):
			if ten == o_buoc:
				raise RuntimeError("lỗi giả: " + " | ".join(TEN) + " " + POISON)
		return f

	truoc = anh()
	for fn, a in ((ls_nap.preview, ()), (ls_nap.commit, (sha(B0),))):
		frappe.LOGGED.clear()
		ls_nap._buoc = gay("doc")
		try:
			_, loi = goi(fn, *a, tep=B0)
		finally:
			ls_nap._buoc = goc
		log = frappe.LOGGED[:]
		c(f"{fn.__name__}: lỗi ngoài dự kiến mang tên + POISON → thông báo chung (tên loại lỗi), không tên",
			la_loi(loi, "RuntimeError", "Error Log") and not lo_ra(loi, TEN), loi)
		dong = log[0][1].get("message", "").split("\n") if len(log) == 1 else [""]
		c(f"… Error Log: một dòng, tiêu đề \"bc ls_nap: RuntimeError\", defer_insert, chỉ loại lỗi + khung file:dòng",
			len(log) == 1 and log[0][1].get("title") == "bc ls_nap: RuntimeError"
			and log[0][1].get("defer_insert") is True and dong[0] == "RuntimeError"
			and all(re.fullmatch(r"[\w.]+\.py:\d+ [\w<>]+", x) for x in dong[1:])
			and any(x.startswith("ls_nap.py:") for x in dong) and not lo_ra(log, TEN), log)
	c("… không ghi gì vào DB (lỗi trước mọi lệnh ghi)", anh() == truoc)

	frappe.LOGGED.clear()
	goc_resolve = ls_nap.resolve
	ls_nap.resolve = lambda tinh, tt, ten: (_ for _ in ()).throw(KeyError(ten))
	try:
		_, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	finally:
		ls_nap.resolve = goc_resolve
	c("lỗi sâu bên trong (KeyError mang tên khách) → thông báo chung, log sạch, DB y nguyên",
		la_loi(loi, "KeyError") and not lo_ra(loi, TEN) and not lo_ra(frappe.LOGGED, TEN) and len(frappe.LOGGED) == 1
		and anh() == truoc, (loi, frappe.LOGGED))

	frappe.local.message_log = [{"message": "có sẵn"}]

	def throw_ben_trong(ten, *a):
		if ten == "doc":
			frappe.local.message_log.append({"message": POISON + TEN[0]})
			raise frappe.ValidationError(POISON + TEN[0])

	ls_nap._buoc = throw_ben_trong
	try:
		_, loi = goi(ls_nap.preview, tep=B0)
	finally:
		ls_nap._buoc = goc
	c("frappe.throw bên trong (đã ghi message_log kèm tên) → message_log cắt về như trước, thông báo sạch",
		frappe.local.message_log == [{"message": "có sẵn"}] and la_loi(loi, "ValidationError") and not lo_ra(loi, TEN),
		(frappe.local.message_log, loi))
	del frappe.local.message_log

	goc_log = frappe.log_error
	frappe.log_error = lambda *a, **k: (_ for _ in ()).throw(OSError("redis hỏng"))
	ls_nap._buoc = gay("doc")
	try:
		_, loi = goi(ls_nap.preview, tep=B0)
	finally:
		ls_nap._buoc, frappe.log_error = goc, goc_log
	c("ghi Error Log cũng hỏng → vẫn là thông báo chung, không lộ tên", la_loi(loi, "RuntimeError")
		and not lo_ra(loi, TEN), loi)

	class QueryTimeoutError(Exception):
		pass

	frappe.db.get_singles_dict = lambda *a, **k: (_ for _ in ()).throw(QueryTimeoutError("Lock wait " + TEN[0]))
	frappe.LOGGED.clear()
	try:
		_, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	finally:
		del frappe.db.get_singles_dict
	c("chờ khoá quá lâu (QueryTimeoutError) → \"đang có lượt khác chạy\", không Error Log, DB y nguyên",
		la_loi(loi, "lượt nạp / chỉnh") and not lo_ra(loi, TEN) and frappe.LOGGED == [] and anh() == truoc, loi)

	print("   … qua HTTP thật (server.py trong tiến trình)")
	srv = server.start(CONG)
	try:
		url = srv.url + "/api/method/bc.api.ls_nap."
		frappe.LOGGED.clear()
		sai = []
		for nhan in ("tên khách trùng", "HTML không có RAW", "UTF-16"):
			st, body = server.post(url + "preview", files={"file": ("hong.html", hong[nhan])})
			if st != 417 or lo_ra(thong_bao(body), TEN) or "File" not in thong_bao(body):
				sai.append((nhan, st, lo_ra(thong_bao(body), TEN)))
		st, body = server.post(url + "commit", fields={"sha256": sha(hong["tên khách trùng"])},
			files={"file": ("hong.html", hong["tên khách trùng"])})
		if st != 417 or lo_ra(thong_bao(body), TEN):
			sai.append(("commit", st))
		c("HTTP: file hỏng → 417, thân trả về không có tên / POISON", not sai, sai)
		ls_nap._buoc = gay("doc")
		try:
			st, body = server.post(url + "commit", fields={"sha256": sha(B0)}, files={"file": ("a.html", B0)})
		finally:
			ls_nap._buoc = goc
		c("HTTP: lỗi bên trong mang tên → 417 thông báo chung, thân và Error Log sạch", st == 417
			and "RuntimeError" in thong_bao(body) and not lo_ra(thong_bao(body), TEN) and len(frappe.LOGGED) == 1
			and not lo_ra(frappe.LOGGED, TEN), (st, body))
		st, body = server.post(url + "preview", files={"file": ("a.html", B0)})
		ok = st == 200 and body["message"]["sha256"] == sha(B0)
		st, body = server.post(url + "commit", fields={"sha256": sha(B0)}, files={"file": ("a.html", B0)})
		c("HTTP: preview rồi commit file tốt → 200, đủ dòng", ok and st == 200 and body["message"]["rows"] == 3249
			and dem(FACT) == 3249, (st, body if st != 200 else ""))
		st, body = server.post(url + "get_status", fields={})
		c("HTTP: get_status (POST, không tham số) → 200", st == 200 and body["message"]["ready"] is True, st)
		frappe.session.user = VIEWER
		st, _ = server.post(url + "preview", files={"file": ("a.html", B0)})
		st2, _ = server.post(url + "get_status", fields={})
		c("HTTP: người xem → 403", st == 403 and st2 == 403, (st, st2))
	finally:
		frappe.session.user = ADMIN
		ls_nap._buoc = goc
		srv.stop()


# ═══ O. load_file (bench execute) ═══════════════════════════════════════════
def phan_o(d):
	print("\nO. load_file(path): HTML, JSON, JSON có BOM — cùng lõi, tự commit, chỉ trả số đếm")
	for ten, p in (("HTML", F.ghi_html(d["raw"], TMP)), ("JSON", F.ghi_json(d["raw"], TMP)),
			("JSON có BOM", F.ghi_json(d["raw"], TMP, ten="bom.json", bom=True))):
		with open(p, "rb") as fh:
			goc_b = fh.read()
		n0 = frappe.db.commits
		frappe.db.sql(f"DELETE FROM `tab{FACT}`")
		kq = ls_nap.load_file(p)
		c(f"load_file {ten}: đủ dòng, commit đúng một lần, sha của file vào ls_info", frappe.db.commits == n0 + 1
			and dong_so() == ky_vong_so(d) and _ls.cfg()["info"]["sha"] == sha(goc_b)[:16]
			and (ten != "JSON có BOM" or goc_b[:3] == b"\xef\xbb\xbf"))
		c("… chỉ trả số đếm (không tên)", set(kq) == {"rows", "customers", "items", "months", "cutover", "linked",
			"manual"} and kq["rows"] == 3249 and kq["linked"] == {"customers": 19, "items": 10}
			and not lo_ra(kq, ten_cua(d)), kq)
	kq = ls_nap.load_file(F.ghi_html(d["raw"], TMP), cutover="2025-12")
	c("load_file(cutover=2025-12): mốc theo tham số", kq["cutover"] == "2025-12" and _ls.cfg()["cutover"] == "2025-12")

	def that_bai(nhan, *a, chua=""):
		n0, r0 = frappe.db.commits, frappe.db.rollbacks
		e = no(ls_nap.load_file, *a)
		c(nhan, isinstance(e, SystemExit) and str(e).startswith("bc ls_nap: ") and chua in str(e)
			and not lo_ra(e, ten_cua(d)) and frappe.db.commits == n0 and frappe.db.rollbacks == r0 + 1, e)

	that_bai("load_file: không có file → SystemExit, không kèm đường dẫn, rollback, không commit",
		os.path.join(TMP, f"{POISON}-khong-co.html"), chua="Không mở được")
	that_bai("load_file: đường dẫn là thư mục → SystemExit", TMP, chua="Không mở được")
	raw = copy.deepcopy(d["raw"])
	raw["custs"][1] = raw["custs"][0]
	that_bai("load_file: file hỏng (tên trùng) → SystemExit, thông báo không tên", F.ghi_html(raw, TMP, ten="hong.html"),
		chua="File không đúng")
	that_bai("load_file: mốc không có trong file → SystemExit", F.ghi_html(d["raw"], TMP), "2030-01", chua="Mốc")
	frappe.LOGGED.clear()
	goc = ls_nap._buoc

	def gay(ten, *a):
		if ten == "chen":
			raise RuntimeError(POISON + A)

	ls_nap._buoc = gay
	try:
		that_bai("load_file: lỗi giữa chừng → SystemExit thông báo chung", F.ghi_html(d["raw"], TMP),
			chua="RuntimeError")
	finally:
		ls_nap._buoc = goc
	c("… Error Log một dòng, sạch", len(frappe.LOGGED) == 1 and not lo_ra(frappe.LOGGED, ten_cua(d)), frappe.LOGGED)
	kq = ls_nap.load_file(F.ghi_html(d["raw"], TMP))
	c("load_file lại → đủ dòng", kq["rows"] == 3249 and dong_so() == ky_vong_so(d))


# ═══ Q. Ai đặt mốc (cutover_by) ═════════════════════════════════════════════
def info_luu() -> dict:
	"""ls_info đang lưu → dict (JSON thô, cả khoá cutover_by); trống → {}."""
	v = ls_luu().get("ls_info") or ""
	return json.loads(v) if v else {}


def ba_moc(pv=None, kq=None) -> tuple:
	"""(mốc, vì sao, ai đặt): preview báo (pv) / commit làm (kq)."""
	if pv is not None:
		return pv["cutover"]["value"], pv["cutover"]["why"], pv["cutover"]["by"]
	return kq["cutover"], kq["cutover_why"], kq["cutover_by"]


def cat_den(d, thang) -> bytes:
	"""File chỉ còn các tháng ≤ `thang` (đủ danh mục khách / mã)."""
	return trang(bien_the(d, rows=[r for r in d["rows"] if r["month"] <= thang])["raw"])


def doi_nhom_hang(d, doi: dict, rows=None) -> bytes:
	"""File có nhóm hàng cũ đổi tên theo `doi` ({tên cũ: tên mới})."""
	return trang(bien_the(d, rows=rows, items=[{**x, "group": doi.get(x["group"], x["group"])}
		for x in d["items"]])["raw"])


def phan_q(d, B0):
	print("\nQ. Ai đặt mốc (ls_info.cutover_by): mốc quản trị được giữ khi nạp lại, mốc tự đặt theo gợi ý theo file"
		" mới")
	the_gioi()
	B_CAT = cat_den(d, "2025-12")

	def nap_xem(b, nhan, ky, dang=None):
		"""preview rồi commit cùng file, không chọn mốc: preview BÁO và commit LÀM đều đúng bộ ba `ky`; dang: (mốc,
		cutover_by) của số đang có mà preview báo."""
		pv, loi = goi(ls_nap.preview, tep=b)
		kq, loi2 = goi(ls_nap.commit, pv["sha256"], tep=b) if loi is None else (None, loi)
		bao = pv and pv["loaded"] and (pv["loaded"]["cutover"], pv["loaded"]["cutover_by"])
		c(nhan, loi is None and loi2 is None and ba_moc(pv=pv) == ky and ba_moc(kq=kq) == ky and pv["cutover"]["note"]
			and (dang is None or bao == dang), (loi or loi2, pv and ba_moc(pv=pv), kq and ba_moc(kq=kq), bao))
		return kq

	nv = len(versions())
	nap_xem(B_CAT, "file cắt ở 2025-12, chưa có số cũ, không chọn mốc: preview báo = commit làm ="
		" (2025-12, goi_y, auto)", ("2025-12", "goi_y", "auto"))
	st, _ = goi(ls_nap.get_status)
	c("… ls_cutover 2025-12, ls_info.cutover_by auto, get_status cutover_by auto; Version \"\" → 2025-12 (và công tắc)",
		ls_luu()["ls_cutover"] == "2025-12" and info_luu().get("cutover_by") == "auto" and st["cutover_by"] == "auto"
		and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_cutover", "", "2025-12"], ["ls_in_reports", 0, 1]])],
		(info_luu(), st["cutover_by"], versions()[nv:]))
	nv = len(versions())
	nap_xem(B0, "nạp file đủ (đến 2026-06), không chọn mốc: mốc tự đặt KHÔNG được giữ → gợi ý mới"
		" (2026-04, goi_y, auto); preview báo trước đúng như vậy", (F.MOC, "goi_y", "auto"), dang=("2025-12", "auto"))
	c("… Version 2025-12 → 2026-04; ls_info.cutover_by auto", versions()[nv:] == [("BC Settings", "BC Settings",
		[["ls_cutover", "2025-12", F.MOC]])] and info_luu().get("cutover_by") == "auto", (versions()[nv:], info_luu()))

	nv, truoc = len(versions()), info_luu()
	kq, loi = goi(ls_nap.set_cutover, F.MOC)
	st, _ = goi(ls_nap.get_status)
	c("set_cutover(2026-04) = mốc đang dùng: changed False, cutover_by admin; ls_info chỉ đổi cutover_by, không"
		" Version", loi is None and kq == {"cutover": F.MOC, "changed": False, "cutover_by": "admin"}
		and info_luu() == {**truoc, "cutover_by": "admin"} and len(versions()) == nv and st["cutover_by"] == "admin",
		(loi, kq, info_luu()))
	nap_xem(B0, "… nạp lại cùng file: giữ (2026-04, giu, admin)", (F.MOC, "giu", "admin"), dang=(F.MOC, "admin"))

	nv = len(versions())
	kq, loi = goi(ls_nap.set_cutover, "2026-01")
	c("set_cutover(2026-01) → {cutover 2026-01, changed True, cutover_by admin}; Version 2026-04 → 2026-01", loi is None
		and kq == {"cutover": "2026-01", "changed": True, "cutover_by": "admin"}
		and info_luu().get("cutover_by") == "admin"
		and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_cutover", F.MOC, "2026-01"]])], (loi, kq))
	nv = len(versions())
	nap_xem(B0, "nạp lại file đủ, không chọn mốc: giữ mốc quản trị (2026-01, giu, admin); preview báo trước",
		("2026-01", "giu", "admin"), dang=("2026-01", "admin"))
	c("… ls_cutover vẫn 2026-01, không Version, ls_info.cutover_by admin", ls_luu()["ls_cutover"] == "2026-01"
		and len(versions()) == nv and info_luu().get("cutover_by") == "admin", info_luu())
	nap_xem(B_CAT, "file mới KHÔNG có tháng của mốc quản trị (2026-01): theo gợi ý mới (2025-12, goi_y, auto)",
		("2025-12", "goi_y", "auto"), dang=("2026-01", "admin"))
	c("… ls_info.cutover_by auto", info_luu().get("cutover_by") == "auto", info_luu())

	nv = len(versions())
	pv, _ = goi(ls_nap.preview, tep=B0)
	kq, loi = goi(ls_nap.commit, pv["sha256"], "2025-06", tep=B0)
	c("commit chọn mốc 2025-06 → (2025-06, chon, admin); ls_info.cutover_by admin; Version 2025-12 → 2025-06",
		loi is None and ba_moc(kq=kq) == ("2025-06", "chon", "admin") and info_luu().get("cutover_by") == "admin"
		and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_cutover", "2025-12", "2025-06"]])], (loi, kq))
	pv, _ = goi(ls_nap.preview, tep=B0)
	c("… preview sau đó: giữ (2025-06, giu, admin)", ba_moc(pv=pv) == ("2025-06", "giu", "admin"), pv["cutover"])
	_, loi = goi(ls_nap.clear)
	st, _ = goi(ls_nap.get_status)
	c("clear(): hết mốc, hết cutover_by (ls_info trống)", loi is None and ls_luu()["ls_info"] == ""
		and st["cutover"] is None and st["cutover_by"] is None, (loi, st["cutover_by"]))

	print("   … ls_info của bản trước (chưa có khoá cutover_by)")
	nap_xem(B0, "(chuẩn bị) nạp file đủ: (2026-04, goi_y, auto)", (F.MOC, "goi_y", "auto"))
	single("BC Settings", ls_info=json.dumps({k: v for k, v in info_luu().items() if k != "cutover_by"}))
	st, _ = goi(ls_nap.get_status)
	pv, _ = goi(ls_nap.preview, tep=B_CAT)
	c("không có cutover_by, mốc = mốc gợi ý ls_info đã ghi → auto: get_status auto; preview file cắt"
		" (2025-12, goi_y, auto)", st["cutover_by"] == "auto" and pv["loaded"]["cutover_by"] == "auto"
		and ba_moc(pv=pv) == ("2025-12", "goi_y", "auto"), (st["cutover_by"], pv["cutover"]))
	single("BC Settings", ls_cutover="2026-01")
	st, _ = goi(ls_nap.get_status)
	c("không có cutover_by, mốc KHÁC mốc gợi ý đã ghi (đã đổi ngoài lượt nạp) → admin", st["cutover_by"] == "admin",
		st["cutover_by"])
	nap_xem(B0, "… nạp lại file đủ: giữ (2026-01, giu, admin)", ("2026-01", "giu", "admin"), dang=("2026-01", "admin"))
	c("… từ đây ls_info ghi rõ cutover_by admin", info_luu().get("cutover_by") == "admin", info_luu())
	single("BC Settings", ls_info=json.dumps({**info_luu(), "cutover_by": "auto"}))
	st, _ = goi(ls_nap.get_status)
	c("ls_info ghi auto nhưng mốc (2026-01) khác mốc gợi ý đã ghi (2026-04) → admin", st["cutover_by"] == "admin",
		st["cutover_by"])
	sai = []
	for v in ("", "{", "[1]", "null"):
		single("BC Settings", ls_info=v)
		st, loi = goi(ls_nap.get_status)
		if loi is not None or st["cutover_by"] != "admin":
			sai.append((v, loi or st["cutover_by"]))
	c("ls_info trống / hỏng / không phải object mà vẫn có mốc → admin (không có mốc gợi ý nào để so)", not sai, sai)

	print("   … nạp lại khi không còn mốc dùng được; bảng số trống mà mốc còn")
	goi(ls_nap.clear)
	nap_xem(B0, "(chuẩn bị) nạp file đủ: (2026-04, goi_y, auto)", (F.MOC, "goi_y", "auto"))
	_, loi = goi(ls_nap.set_in_reports, 1)
	c("(chuẩn bị) bật công tắc → in_reports", loi is None and _ls.in_reports(), loi)
	hoa_don("SI-THU-Q", "2022-06-10", 1_000_000)  # hệ thống mới có bán TỪ TRƯỚC tháng đầu của file → không có gợi ý
	try:
		nv = len(versions())
		nap_xem(B0, "đang có mốc tự đặt 2026-04, file mới không có mốc gợi ý (hệ thống mới có bán từ 2022-06): "
			"(None, khong_co, None)", (None, "khong_co", None), dang=(F.MOC, "auto"))
		st, _ = goi(ls_nap.get_status)
		c("… ls_cutover \"\", Version 2026-04 → \"\", ls_info không còn cutover_by; available / in_reports /"
			" get_status đều False dù công tắc vẫn bật", ls_luu()["ls_cutover"] == ""
			and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_cutover", F.MOC, ""]])]
			and "cutover_by" not in info_luu() and not _ls.available() and not _ls.in_reports()
			and st["available"] is False and st["in_reports"] is False and st["cutover"] is None
			and st["cutover_by"] is None and _ls.cfg()["in_reports"] is True,
			(ls_luu(), versions()[nv:], st["available"]))
	finally:
		frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name = 'SI-THU-Q'")
	_, loi = nap(B0, F.MOC)
	goi(ls_nap.set_in_reports, 1)
	c("(chuẩn bị) mốc 2026-04, công tắc bật → available, in_reports", loi is None and _ls.available()
		and _ls.in_reports(), loi)
	frappe.db.sql(f"DELETE FROM `tab{FACT}`")
	st, _ = goi(ls_nap.get_status)
	c("bảng số trống mà ls_cutover vẫn 2026-04: available(), in_reports(), get_status available / in_reports đều False",
		ls_luu()["ls_cutover"] == F.MOC and not _ls.available() and not _ls.in_reports() and st["available"] is False
		and st["in_reports"] is False, (st["available"], st["in_reports"]))
	_, loi = goi(ls_nap.set_in_reports, 1)
	c("… set_in_reports(1) bị từ chối", la_loi(loi, "chưa bật được"), loi)
	_, loi = nap(B0, F.MOC)
	c("nạp lại file mặc định, mốc 2026-04", loi is None and _ls.available(), loi)


# ═══ R. Loại hàng đặt tay của nhóm hàng cũ không còn trong file ═════════════
def phan_r(d, B0):
	print("\nR. Loại hàng đặt tay (ls_kind_map) của nhóm hàng cũ không còn trong file mới: preview báo mất, commit bỏ")
	the_gioi()
	_, loi = nap(B0)
	pv, _ = goi(ls_nap.preview, tep=B0)
	c("chưa đặt tay loại nào → manual.kinds {kept: [], lost: []}", loi is None
		and pv["manual"]["kinds"] == {"kept": [], "lost": []}, pv["manual"])
	goi(ls_nap.set_kind, "Sản phẩm", "traditional")
	_, loi = goi(ls_nap.set_kind, "Hộp", "tet")
	km = ls_luu()["ls_kind_map"]
	c("(chuẩn bị) đặt tay Hộp → tet, Sản phẩm → traditional", loi is None
		and km == "{\"Hộp\": \"tet\", \"Sản phẩm\": \"traditional\"}", km)
	B_DOI = doi_nhom_hang(d, {"Hộp": "Hộp quà thử"})
	pv, loi = goi(ls_nap.preview, tep=B_DOI)
	pv0, _ = goi(ls_nap.preview, tep=B0)
	c("preview file đổi tên nhóm \"Hộp\" → \"Hộp quà thử\": kinds {kept: [Sản phẩm], lost: [Hộp]}; file cũ: giữ cả hai"
		" (xếp theo chữ)", loi is None and pv["manual"]["kinds"] == {"kept": ["Sản phẩm"], "lost": ["Hộp"]}
		and pv0["manual"]["kinds"] == {"kept": ["Hộp", "Sản phẩm"], "lost": []}, (pv and pv["manual"], pv0["manual"]))
	nv, stamp = len(versions()), _ls.stamp()
	kq, loi = goi(ls_nap.commit, pv["sha256"], tep=B_DOI)
	moi = "{\"Sản phẩm\": \"traditional\"}"
	c("commit file đó: ls_kind_map bỏ \"Hộp\", giữ \"Sản phẩm\"; MỘT Version [ls_kind_map cũ → mới]; stamp đổi",
		loi is None and ls_luu()["ls_kind_map"] == moi and _ls.cfg()["kind_map"] == {"Sản phẩm": "traditional"}
		and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_kind_map", km, moi]])] and _ls.stamp() != stamp,
		(loi, ls_luu()["ls_kind_map"], versions()[nv:]))
	st, _ = goi(ls_nap.get_status)
	loai = {x["old_group"]: (x["kind"], x["default_kind"], x["overridden"]) for x in st["kinds"]}
	c("… get_status kinds: \"Hộp quà thử\" theo mặc định (other), \"Sản phẩm\" vẫn đặt tay, không còn \"Hộp\"",
		loai.get("Hộp quà thử") == ("other", "other", False) and loai.get("Sản phẩm") == ("traditional", "other", True)
		and "Hộp" not in loai, loai)
	nv = len(versions())
	_, loi = nap(B_DOI)
	c("nạp lại cùng file (không mất gì): ls_kind_map giữ nguyên, không Version", loi is None
		and ls_luu()["ls_kind_map"] == moi and len(versions()) == nv, loi)
	B_CAT_DOI = doi_nhom_hang(d, {"Hộp": "Hộp quà thử", "Sản phẩm": "Sản phẩm thử"},
		rows=[r for r in d["rows"] if r["month"] <= "2025-12"])
	nv = len(versions())
	_, loi = nap(B_CAT_DOI)
	c("file cắt ở 2025-12 và đổi tên \"Sản phẩm\": MỘT Version ghi cả ls_cutover (2026-04 → 2025-12) lẫn ls_kind_map"
		" (→ trống)", loi is None and ls_luu()["ls_kind_map"] == "" and versions()[nv:] == [
		("BC Settings", "BC Settings", [["ls_cutover", F.MOC, "2025-12"], ["ls_kind_map", moi, ""]])],
		(loi, versions()[nv:]))

	_, loi = nap(B0)
	cu = json.dumps({"Nhóm cũ thử": "tet", "Hộp": "other"})  # khoá sót từ trước (bản cũ không dọn khi nạp lại)
	single("BC Settings", ls_kind_map=cu)
	tu = len(frappe.db.queries)
	_, loi = goi(ls_nap.set_kind, "Nhóm cũ thử", "tet")
	c("set_kind(nhóm KHÔNG còn trong số đã nạp, tet) → từ chối, không ghi (nhóm đó chỉ được gỡ)", la_loi(loi,
		"Nhóm hàng cũ") and not lenh_ghi(tu) and ls_luu()["ls_kind_map"] == cu, loi)
	nv = len(versions())
	kq, loi = goi(ls_nap.set_kind, "Nhóm cũ thử", "")
	c("set_kind(nhóm không còn, \"\"): gỡ khoá sót khỏi ls_kind_map, Version, trả về mặc định", loi is None
		and kq == {"old_group": "Nhóm cũ thử", "kind": "other", "default_kind": "other", "overridden": False,
		"changed": True} and ls_luu()["ls_kind_map"] == "{\"Hộp\": \"other\"}"
		and versions()[nv:] == [("BC Settings", "BC Settings", [["ls_kind_map", cu, "{\"Hộp\": \"other\"}"]])],
		(loi, kq))
	for g in ("Nhóm cũ thử", "Nhóm không có"):
		tu = len(frappe.db.queries)
		_, loi = goi(ls_nap.set_kind, g, "")
		c(f"set_kind({g!r}, \"\"): không có trong ls_kind_map lẫn số đã nạp → từ chối, không ghi", la_loi(loi,
			"Nhóm hàng cũ") and not lenh_ghi(tu), loi)
	goi(ls_nap.set_kind, "Hộp", "")


# ═══ S. Khoá trước, đọc khoá sau ════════════════════════════════════════════
BANG_LS = re.compile(r"`tabBC Sales History(?: Customer| Item)?`")
DOC_KHOA = re.compile(r"(LOCK IN SHARE MODE|FOR UPDATE)\s*$")


def phan_s(d, B0):
	print("\nS. Sáu lệnh ghi: khoá BC Settings (FOR UPDATE) TRƯỚC mọi câu chạm ba bảng số cũ / Sales Invoice và mọi"
		" lệnh ghi; mọi câu đọc ba bảng sau đó là đọc khoá")
	the_gioi()
	_, loi = nap(B0)
	sua_tay(KH, TAM, TAM_SONG)
	goi(ls_nap.set_in_reports, 0)  # để set_in_reports(1) ở dưới có việc để ghi
	c("(chuẩn bị) nạp file mặc định, một liên kết tay, công tắc tắt", loi is None and not _ls.in_reports(), loi)
	p = F.ghi_html(d["raw"], TMP, ten="s.html")
	goc = type(frappe.db).get_singles_dict
	vet = goi(ls_nap.get_status)[0]["state"]
	viec = (("commit kèm state", lambda: goi(ls_nap.commit, sha(B0), None, vet, tep=B0)[1]),
		("commit", lambda: goi(ls_nap.commit, sha(B0), tep=B0)[1]), ("load_file", lambda: no(ls_nap.load_file, p)),
		("rematch", lambda: goi(ls_nap.rematch)[1]), ("set_cutover", lambda: goi(ls_nap.set_cutover, "2026-01")[1]),
		("set_in_reports", lambda: goi(ls_nap.set_in_reports, 1)[1]),
		("set_kind", lambda: goi(ls_nap.set_kind, "Hộp", "tet")[1]), ("clear", lambda: goi(ls_nap.clear)[1]))
	for ten, lam in viec:
		goi_sd = []  # (vị trí câu lệnh trong frappe.db.queries, doctype, for_update) của mọi lần get_singles_dict

		def ghi_lai(dt, *a, **k):
			goi_sd.append((len(frappe.db.queries), dt, k.get("for_update", False)))
			return goc(frappe.db, dt, *a, **k)

		frappe.db.get_singles_dict = ghi_lai
		frappe.db.last_for_update = None
		tu = len(frappe.db.queries)
		try:
			loi = lam()
		finally:
			del frappe.db.get_singles_dict
		cau = [str(x) for x in frappe.db.queries[tu:]]
		khoa = [i - tu for i, dt, fu in goi_sd if fu]
		dau_khoa = khoa[0] if khoa else None
		cham = [i for i, x in enumerate(cau) if BANG_LS.search(x) or "`tabSales Invoice`" in x or dau(x) in GHI]
		doc_ls = [x for i, x in enumerate(cau) if dau_khoa is not None and i > dau_khoa and dau(x) == "select"
			and BANG_LS.search(x)]
		c(f"{ten}: chạy được; khoá BC Settings đúng một lần bằng FOR UPDATE (last_for_update True)", loi is None
			and frappe.db.last_for_update is True and [(dt, fu) for _i, dt, fu in goi_sd if fu] == [(ls_nap.DT, True)],
			(loi, goi_sd))
		c(f"… {ten}: câu khoá đứng TRƯỚC câu đầu tiên chạm ba bảng số cũ / Sales Invoice / lệnh ghi",
			dau_khoa is not None and bool(cham) and dau_khoa < cham[0], (dau_khoa, cham[:1], cau[:4]))
		c(f"… {ten}: {len(doc_ls)} câu đọc ba bảng số cũ sau khoá, đều là đọc khoá (LOCK IN SHARE MODE / FOR UPDATE)",
			bool(doc_ls) and all(DOC_KHOA.search(x) for x in doc_ls), [x for x in doc_ls if not DOC_KHOA.search(x)])
		if ten == "commit kèm state":
			vet_doc = [x for x in doc_ls if "MAX(modified)" in x]
			c("… commit kèm state: hai câu so trạng thái (khách, mã) đứng trước mọi câu khác, là đọc khoá",
				len(vet_doc) == 2 and doc_ls[:2] == vet_doc and all(DOC_KHOA.search(x) for x in vet_doc), doc_ls[:3])
		if ten in ("commit kèm state", "commit", "load_file"):
			lk = [i for i, x in enumerate(cau) if "LEFT JOIN" in x and BANG_LS.search(x) and i > dau_khoa]
			xoa = next(i for i, x in enumerate(cau) if dau(x) == "delete" and BANG_LS.search(x))
			c(f"… {ten}: đọc liên kết đang có (khách, mã; tay và tự khớp) là đọc khoá, trước câu DELETE đầu tiên",
				len(lk) == 2 and all(DOC_KHOA.search(cau[i]) and "manual = 1" not in cau[i] for i in lk) and lk[1] < xoa,
				[cau[i] for i in lk])
		if ten == "rematch":
			c("… rematch: hai câu SELECT (khách, mã) là đọc khoá", len([x for x in doc_ls if "LEFT JOIN" in x]) == 2,
				doc_ls)
	_, loi = nap(B0)
	khoa_o = lambda cau: [i for i, x in enumerate(cau) if re.search(r"FOR UPDATE|LOCK IN SHARE", x)]  # noqa: E731
	tu = len(frappe.db.queries)
	_, loi = goi(ls_nap.preview, tep=B0)
	cau = [str(x) for x in frappe.db.queries[tu:]]
	c("preview: không khoá gì, không ghi gì", loi is None and not khoa_o(cau) and not [x for x in cau if dau(x) in GHI],
		loi)
	tu = len(frappe.db.queries)
	st, loi = goi(ls_nap.get_status)
	cau = [str(x) for x in frappe.db.queries[tu:]]
	hoi = khoa_o(cau)
	doc_so = [i for i, x in enumerate(cau) if BANG_LS.search(x) or "`tabSales Invoice`" in x
		or ("`tabSingles`" in x and i not in hoi)]
	c("get_status: chỉ HỎI khoá BC Settings, đúng một lần, chia sẻ và không chờ, trước mọi câu đọc số; không ghi gì",
		loi is None and st["busy"] is False and len(hoi) == 1 and bool(doc_so) and hoi[0] < doc_so[0] and re.search(
			r"FROM `tabSingles` WHERE doctype = %s LOCK IN SHARE MODE NOWAIT$", cau[hoi[0]].strip())
		and not [x for x in cau if dau(x) in GHI], (loi, [cau[i] for i in hoi], cau[:3]))

	sql_that = frappe.db.sql
	sai = []
	for ten_loi, busy in (("ProgrammingError", False), ("RuntimeError", False), ("QueryTimeoutError", True),
			("QueryDeadlockError", True)):
		def hong(cau_sql, *a, _ten=ten_loi, **k):
			if "NOWAIT" in str(cau_sql):
				raise type(_ten, (Exception,), {})(f"giả lập {POISON}")
			return sql_that(cau_sql, *a, **k)

		frappe.db.sql = hong
		frappe.LOGGED.clear()
		try:
			st2, loi = goi(ls_nap.get_status)
		finally:
			frappe.db.sql = sql_that
		if loi is not None or st2 != {**st, "busy": busy} or frappe.LOGGED:
			sai.append((ten_loi, loi, st2 and st2["busy"], frappe.LOGGED[:1]))
	c("hỏi khoá mà gặp lỗi: lỗi khoá → busy; lỗi khác (vd MariaDB cũ không hiểu NOWAIT) → không; số vẫn trả đủ, không"
		" Error Log", not sai, sai)


# ═══ T. site_config "logging": 2 ═════════════════════════════════════════════
def phan_t(d, B0):
	print("\nT. site_config \"logging\": 2 (Frappe ghi MỌI câu truy vấn kèm giá trị) → preview / commit / load_file"
		" từ chối")
	the_gioi()
	_, loi = nap(B0)
	p = F.ghi_html(d["raw"], TMP, ten="t.html")
	truoc, n0 = anh(), frappe.db.commits
	sai = []
	frappe.conf["logging"] = 2
	try:
		for ten, lam in (("preview", lambda: goi(ls_nap.preview, tep=B0)[1]),
				("commit", lambda: goi(ls_nap.commit, sha(B0), tep=B0)[1]),
				("load_file", lambda: no(ls_nap.load_file, p))):
			tu = len(frappe.db.queries)
			loi = lam()
			if ten == "load_file":
				ok = (isinstance(loi, SystemExit) and str(loi).startswith("bc ls_nap: ")
					and "\"logging\": 2" in str(loi) and "Chưa thay đổi gì" in str(loi))
			else:
				ok = la_loi(loi, "\"logging\": 2", "Chưa thay đổi gì")
			if not ok or len(frappe.db.queries) != tu:
				sai.append((ten, loi, frappe.db.queries[tu:][:2]))
		st, loi_st = goi(ls_nap.get_status)
	finally:
		frappe.conf.pop("logging", None)
	c("logging = 2: preview, commit, load_file từ chối (nêu \"logging\": 2), không chạy một truy vấn nào", not sai, sai)
	c("… không ghi, không commit; get_status (không đọc file) vẫn chạy", anh() == truoc and frappe.db.commits == n0
		and loi_st is None and st["ready"], loi_st)
	sai = []
	for v in (1, 0, "2", None):
		frappe.conf["logging"] = v
		try:
			_, loi = goi(ls_nap.preview, tep=B0)
		finally:
			frappe.conf.pop("logging", None)
		if loi is not None:
			sai.append((v, loi))
	c("logging = 1 / 0 / \"2\" (chữ — Frappe so `== 2`, không ghi log) / None → preview chạy bình thường", not sai, sai)


# ═══ V. Số lẻ trước tháng hệ thống cũ bắt đầu bán đều ═══════════════════════
def phan_v(d, B0):
	print("\nV. File có dòng ghi sai ngày (11/2009, 06/2021, một dòng 9 tỷ ở 12/2022): nạp đủ để đối chiếu, chỉ dùng từ"
		" 01/2023")
	the_gioi()
	bo = F.them_dong(d, F.LE)
	B, le = trang(bo["raw"]), {"first": "2009-11", "last": "2022-12", "sales": 9_005_000_000, "returns": 500_000,
		"net": 9_004_500_000}
	hoa_don("SI-THU-V1", "2022-12-05", 5_000_000)  # hệ thống mới: một hoá đơn lùi ngày rơi đúng tháng lẻ …
	hoa_don("SI-THU-V2", "2026-04-03", 5_000_000)  # … và chạy đều từ 04/2026
	hoa_don("SI-THU-V3", "2026-05-03", 6_000_000)
	pv, loi = goi(ls_nap.preview, tep=B)
	c("preview: file / tổng / năm TC vẫn là CẢ file (đối chiếu với bảng cũ)", loi is None and pv["file"] == {"rows": 3252,
		"customers": 30, "items": 16, "months": 45, "first": "2009-11", "last": "2026-06"}
		and pv["totals"] == cong(bo["rows"]) and pv["years"] == nam_tc(bo["rows"])
		and [x["fy"] for x in pv["years"]] == [2009, 2021, 2022, 2023, 2024, 2025, 2026], loi or pv["file"])
	c("… regular_from 2023-01; early = ba dòng lẻ", pv["regular_from"] == "2023-01" and pv["early"] == le,
		(pv["regular_from"], pv["early"]))
	c("… mốc gợi ý 2026-03 (trước tháng hệ thống mới bắt đầu), đuôi sau mốc như file không có dòng lẻ; tháng trùng không"
		" tính 12/2022", pv["cutover"]["value"] == "2026-03" and pv["live_first"] == "2026-04"
		and pv["late"] == sau(d["rows"], "2026-03") and pv["overlap"] == [], (pv["cutover"], pv["overlap"]))

	def tu_choi(nhan, fn, *a, chua, tep=None):
		tu, truoc = len(frappe.db.queries), anh()
		_, loi = goi(fn, *a, tep=tep)
		c(nhan, la_loi(loi, *chua) and not lenh_ghi(tu) and anh() == truoc, loi)

	for m in ("2022-12", "2009-11"):
		tu_choi(f"commit chọn mốc {m} (có số trong file nhưng trước tháng bán đều) → từ chối, không ghi", ls_nap.commit,
			sha(B), m, tep=B, chua=("bán đều",))
	tu_choi("commit chọn mốc 2022-11 (không có số) → câu từ chối cũ", ls_nap.commit, sha(B), "2022-11", tep=B,
		chua=("có số liệu trong file",))
	kq, loi = goi(ls_nap.commit, sha(B), F.MOC, tep=B)
	c("commit mốc 2026-04: nạp đủ 3.252 dòng (cả dòng lẻ), ls_info.regular_from = 2023-01", loi is None
		and kq["rows"] == dem(FACT) == 3252 and kq["first"] == "2009-11" and dong_so() == ky_vong_so(bo)
		and info_luu().get("regular_from") == "2023-01" == F.bat_dau_deu(*F.theo_thang(bo["rows"])), (loi, info_luu()))
	st, loi = goi(ls_nap.get_status)
	c("get_status: như preview — months đủ 45 tháng, regular_from, early, tháng trùng chỉ 2026-04", loi is None
		and len(st["months"]) == 45 and st["months"][0] == "2009-11" and st["regular_from"] == "2023-01"
		and st["early"] == le and st["overlap"] == [{"month": F.MOC, "live_sales": 5_000_000}]
		and st["totals"]["sales"] == cong(bo["rows"])["sales"] and st["years"] == nam_tc(bo["rows"]), loi or st)
	c("… nhóm khách, nhóm hàng: tỷ lệ chỉ tính từ 01/2023 (9 tỷ ghi sai không vào)", st["groups"] == ky_vong_nhom(bo,
		a="2023-01") == ky_vong_nhom(d) and st["kinds"] == ky_vong_loai(bo, F.KHOP_HANG, a="2023-01")
		== ky_vong_loai(d, F.KHOP_HANG), (st["groups"], st["kinds"]))
	for m in ("2022-12", "2009-11"):
		tu_choi(f"set_cutover({m}) → từ chối, không ghi", ls_nap.set_cutover, m, chua=("bán đều",))
	tu_choi("set_cutover(2022-11) → câu từ chối cũ", ls_nap.set_cutover, "2022-11", chua=("tháng đã nạp",))
	kq, loi = goi(ls_nap.set_cutover, "2023-01")
	st, _ = goi(ls_nap.get_status)
	c("set_cutover(2023-01) = tháng bán đều đầu tiên → được; tỷ lệ khớp tính trên đúng tháng đó, không kéo 12/2022 vào",
		loi is None and kq["cutover"] == "2023-01" and st["match"] == ky_vong_khop(bo, F.KHOP_KHACH, F.KHOP_HANG,
		a="2023-01", b="2023-01") and st["groups"] == ky_vong_nhom(d, b="2023-01"), (loi, st["match"]["customers"]))

	# Mốc quản trị đã đặt mà file mới chỉ có dòng lẻ ở tháng đó → không giữ
	single("BC Settings", ls_cutover="2022-12", ls_info=json.dumps({**info_luu(), "cutover_by": "admin"}))
	pv, _ = goi(ls_nap.preview, tep=B)
	kq, loi = goi(ls_nap.commit, sha(B), tep=B)
	c("mốc quản trị 2022-12 không được giữ (trước tháng bán đều): preview báo = commit làm = (2026-03, goi_y, auto)",
		loi is None and ba_moc(pv=pv) == ba_moc(kq=kq) == ("2026-03", "goi_y", "auto"), (loi, pv["cutover"]))

	# Số nạp từ trước khi có luật này: ls_info không có regular_from → dùng từ tháng đầu có dòng, như cũ
	single("BC Settings", ls_info=json.dumps({k: v for k, v in info_luu().items() if k != "regular_from"}))
	st, _ = goi(ls_nap.get_status)
	kq, loi = goi(ls_nap.set_cutover, "2022-12")
	c("ls_info chưa có regular_from (nạp từ bản trước): get_status báo 2009-11, early None; set_cutover(2022-12) được",
		st["regular_from"] == "2009-11" and st["early"] is None and loi is None and kq["cutover"] == "2022-12",
		(st["regular_from"], st["early"], loi))
	_, loi = nap(B)
	st, _ = goi(ls_nap.get_status)
	c("… nạp lại cùng file → regular_from 2023-01, có early", loi is None and st["regular_from"] == "2023-01"
		and st["early"] == le, (loi, st["regular_from"]))
	frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name LIKE 'SI-THU-V%'")

	# File không có tháng bán đều nào (chỉ có trả về)
	kh, mh = d["customers"][0], d["items"][4]
	tra = bien_the({"months": ["2025-01", "2025-02"]}, [F.dong(t, kh["name"], mh["code"], 0, 5_000, -1) for t in
		("2025-01", "2025-02")], [kh], [mh])
	pv, loi = goi(ls_nap.preview, tep=trang(tra["raw"]))
	kq, loi2 = goi(ls_nap.commit, sha(trang(tra["raw"])), tep=trang(tra["raw"]))
	c("file chỉ có dòng trả về: không tháng nào bán đều → regular_from = tháng đầu có dòng, không mốc gợi ý",
		loi is None and loi2 is None and pv["regular_from"] == "2025-01" == info_luu()["regular_from"]
		and pv["early"] is None and pv["cutover"]["why"] == "khong_co", (loi, loi2, pv and pv["regular_from"]))
	_, loi = nap(B0, F.MOC)
	c("nạp lại file mặc định, mốc 2026-04", loi is None and _ls.cfg()["cutover"] == F.MOC, loi)


# ═══ W. Trạng thái đổi giữa "Kiểm tra file" và "Nạp" ═══════════════════════
DA_DOI = ("Số cũ, mốc hoặc liên kết đã thay đổi sau lần kiểm tra — bấm \"Kiểm tra file\" lại rồi hãy nạp. Chưa nạp gì.")


def phan_w(d, B0):
	print("\nW. state: số cũ, mốc, loại hàng hay liên kết đổi sau lần kiểm tra file → commit từ chối, không ghi gì")
	the_gioi()
	TEN = ten_cua(d)
	B2 = trang(bien_the(d, rows=[r for r in d["rows"] if r["month"] <= "2025-12"])["raw"])
	vet = lambda: goi(ls_nap.get_status)[0]["state"]  # noqa: E731
	phut = 30

	def doi(nhan, lam, tep=B2):
		"""Kiểm tra file → `lam` (việc của người khác) → nạp với state của lần kiểm."""
		nonlocal phut
		pv, loi_pv = goi(ls_nap.preview, tep=tep)
		phut += 1
		gio(10, phut)
		loi_lam = lam()
		truoc, tu = anh(), len(frappe.db.queries)
		_, loi = goi(ls_nap.commit, pv["sha256"], None, pv["state"], tep=tep)
		c(f"{nhan} sau lần kiểm tra → commit từ chối, không ghi gì, không lộ tên", loi_pv is None and loi_lam is None
			and la_loi(loi) and str(loi) == DA_DOI and not lenh_ghi(tu) and anh() == truoc and not lo_ra(loi, TEN),
			(loi_pv, loi_lam, loi, lenh_ghi(tu)[:2]))
		moi, _ = goi(ls_nap.preview, tep=tep)
		c("… state của preview và get_status cùng đổi", moi["state"] == vet() != pv["state"], (pv["state"], moi["state"]))

	def lam(fn, *a, tep=None):
		return lambda: goi(fn, *a, tep=tep)[1]

	def desk(bang, khoa, **o):
		return lambda: no(lambda: luu_desk(bang, khoa, **o))

	try:
		doi("chưa có số cũ nào, người khác nạp trước", lam(ls_nap.commit, sha(B0), tep=B0))
		doi("người khác nạp lại chính file đang dùng", lam(ls_nap.commit, sha(B0), tep=B0))
		doi("người khác giữ cố định đúng mốc đang dùng (gợi ý → quản trị chọn)", lam(ls_nap.set_cutover, F.MOC))
		doi("đổi mốc", lam(ls_nap.set_cutover, "2026-03"))
		doi("đổi loại hàng của một nhóm", lam(ls_nap.set_kind, "Hộp", "tet"))
		doi("sửa liên kết của một khách trên Desk", desk(KH, TAM, customer=TAM_SONG))
		doi("sửa liên kết của một mã hàng trên Desk", desk(MH, "MH14", item="SP-THU-0014"))
		doi("bỏ dấu sửa tay của một khách trên Desk", desk(KH, TAM, manual=0))
		insert("Customer", name="KH-THU-W1", customer_name=LAN, customer_group="Khách lẻ")
		doi("\"Khớp lại\" nối thêm một khách", lam(ls_nap.rematch))
		doi("nạp file khác", lam(ls_nap.commit, sha(B2), tep=B2), tep=B0)
		doi("xoá số cũ", lam(ls_nap.clear))

		_, loi = nap(B0)
		v0 = vet()
		frappe.db.sql(f"DELETE FROM `tab{KH}` WHERE name = 'LSK-00030'")
		frappe.db.sql(f"DELETE FROM `tab{MH}` WHERE name = 'LSM-00016'")
		c("mất một dòng khách, một dòng mã hàng (lần sửa cuối của hai bảng không đổi) → state đổi", loi is None
			and vet() != v0, loi)
		_, loi = nap(B0)
		v0 = vet()
		phut += 1
		gio(10, phut)
		_, loi2 = goi(ls_nap.rematch)
		giu = [("Khớp lại không có gì đổi", vet())]
		cong_tac = [ls_luu()["ls_in_reports"]]
		for nhan, fn, a in (("tắt dùng trong báo cáo", ls_nap.set_in_reports, (0,)),
				("bật dùng trong báo cáo", ls_nap.set_in_reports, (1,)),
				("đặt lại đúng loại hàng mặc định", ls_nap.set_kind, ("Hộp", ""))):
			loi2 = loi2 or goi(fn, *a)[1]
			giu.append((nhan, vet()))
			cong_tac.append(ls_luu()["ls_in_reports"])
		c("việc không đổi số cũ, mốc, loại hàng, liên kết (Khớp lại không có gì mới, công tắc báo cáo) → state y nguyên",
			loi is None and loi2 is None and {v for _n, v in giu} == {v0} and cong_tac == ["1", "0", "1", "1"],
			(loi, loi2, v0, giu, cong_tac))
		_, loi = goi(ls_nap.commit, sha(B2), None, v0, tep=B2)
		c("… commit với state đó chạy được", loi is None and dem(FACT) < 3249, loi)

		truoc = anh()
		sai = []
		for v in (v0, "x", "0" * 16, 123, vet()[:15], vet().upper() + " ."):
			_, loi = goi(ls_nap.commit, sha(B0), None, v, tep=B0)
			if not la_loi(loi) or str(loi) != DA_DOI or anh() != truoc:
				sai.append((v, loi))
		c("state cũ / rác / thiếu ký tự → từ chối như nhau, không ghi gì", not sai, sai)
		sai = []
		for k in ({}, {"state": None}, {"state": ""}):
			_, loi = goi(ls_nap.commit, sha(B0), tep=B0, **k)
			if loi is not None or dem(FACT) != 3249:
				sai.append((k, loi))
		c("không gửi state / để trống (gọi từ script, tab mở trước bản này) → không so", not sai, sai)
	finally:
		gio(10, 30)
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = 'KH-THU-W1'")


# ═══ X. Công tắc "Dùng trong báo cáo" tự bật lần đầu ═════════════════════════
def phan_x(d, B0):
	print("\nX. Số cũ có mốc lần đầu → các báo cáo dùng luôn; từ đó công tắc chỉ đổi khi quản trị bấm")
	the_gioi()
	B_CAT = cat_den(d, "2025-12")

	def lam(nhan, viec, moc, bat, *ghi):
		"""Một lệnh ghi: chạy được, (ls_cutover, ls_in_reports) = (moc, bat), các dòng Version mới = `ghi`; công tắc, trạng
		thái trang nạp đọc và khoá in_reports của kết quả nạp cùng nói một điều."""
		nv = len(versions())
		kq, loi = viec()
		o, dung = ls_luu(), bool(moc) and bat == "1"
		st, _ = goi(ls_nap.get_status)
		c(nhan, loi is None and (o.get("ls_cutover") or "", o.get("ls_in_reports") or "0") == (moc, bat)
			and [x[2] for x in versions()[nv:]] == list(ghi) and _ls.in_reports() is dung and st["in_reports"] is dung
			and ("sha256" not in kq or kq["in_reports"] is dung), (loi, kq, o, versions()[nv:], st and st["in_reports"]))

	tat, bat = lambda: goi(ls_nap.set_in_reports, 0), lambda: goi(ls_nap.set_in_reports, 1)
	xoa, moc = lambda: goi(ls_nap.clear), lambda t: lambda: goi(ls_nap.set_cutover, t)
	TU_BAT = ["ls_in_reports", 0, 1]
	lam("nạp lần đầu, quản trị chọn mốc 2025-10: bật, một dòng Version ghi cả hai", lambda: nap(B0, "2025-10"), "2025-10", "1",
		[["ls_cutover", "", "2025-10"], TU_BAT])
	lam("quản trị tắt", tat, "2025-10", "0", [["ls_in_reports", 1, 0]])
	lam("… nạp lại cùng file: vẫn tắt, không Version, kết quả nói đang tắt", lambda: nap(B0), "2025-10", "0")
	lam("… nạp file khác, mốc khác: vẫn tắt", lambda: nap(B_CAT, "2025-12"), "2025-12", "0",
		[["ls_cutover", "2025-10", "2025-12"]])
	lam("… đổi mốc: vẫn tắt", moc("2025-11"), "2025-11", "0", [["ls_cutover", "2025-12", "2025-11"]])
	lam("… load_file (bench execute): vẫn tắt", lambda: (ls_nap.load_file(F.ghi_html(d["raw"], TMP, ten="x.html"),
		F.MOC), None), F.MOC, "0", [["ls_cutover", "2025-11", F.MOC]])
	lam("quản trị bật lại", bat, F.MOC, "1", [TU_BAT])
	lam("… nạp lại, đổi mốc theo file: vẫn bật, Version chỉ ghi mốc", lambda: nap(B_CAT, "2025-12"), "2025-12", "1",
		[["ls_cutover", F.MOC, "2025-12"]])
	lam("xoá hết: mốc và công tắc về trống / tắt", xoa, "", "0", [["ls_cutover", "2025-12", ""], ["ls_in_reports", 1, 0]])
	lam("… nạp lại sau khi xoá: như lần đầu, bật", lambda: nap(B0), F.MOC, "1", [["ls_cutover", "", F.MOC], TU_BAT])
	tat()
	lam("quản trị tắt rồi xoá hết", xoa, "", "0", [["ls_cutover", F.MOC, ""]])
	lam("… load_file sau khi xoá: như lần đầu, bật (trang nạp báo trước điều này ở câu hỏi xoá)", lambda: (ls_nap.load_file(
		F.ghi_html(d["raw"], TMP, ten="x.html")), None), F.MOC, "1", [["ls_cutover", "", F.MOC], TU_BAT])
	xoa()
	hoa_don("SI-THU-X", "2022-06-10", 1_000_000)  # hệ thống mới có bán TỪ TRƯỚC tháng đầu của file → không có mốc gợi ý
	try:
		lam("nạp mà không có mốc nào: công tắc còn tắt, không Version", lambda: nap(B0), "", "0")
		_, loi = goi(ls_nap.set_cutover, "2030-01")
		c("… chọn một tháng không có trong file: từ chối, công tắc còn tắt", la_loi(loi, "tháng đã nạp")
			and ls_luu().get("ls_in_reports") in (None, "0"), loi)
		lam("… chọn mốc: lần đầu có mốc → bật, một dòng Version ghi cả hai", moc("2026-01"), "2026-01", "1",
			[["ls_cutover", "", "2026-01"], TU_BAT])
		lam("… nạp file không còn tháng đó: mất mốc, công tắc vẫn bật mà kết quả nói các báo cáo không dùng số cũ",
			lambda: nap(B_CAT), "", "1", [["ls_cutover", "2026-01", ""]])
		lam("… chọn mốc khác: các báo cáo dùng lại, Version không ghi công tắc (đã bật sẵn)", moc("2025-11"), "2025-11", "1",
			[["ls_cutover", "", "2025-11"]])
	finally:
		frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name = 'SI-THU-X'")
	for v in (None, "", "0"):
		single("BC Settings", ls_cutover="2026-13", ls_in_reports=v)
		lam(f"mốc đang lưu sai mẫu (không báo cáo nào dùng được), công tắc {v!r} → chọn mốc đúng: bật", moc("2025-11"),
			"2025-11", "1", [["ls_cutover", "2026-13", "2025-11"], TU_BAT])


# ═══ P. Chế độ giao dịch thật (tiến trình con) ══════════════════════════════
def anh_khac() -> dict:
	return anh(KHAC.cursor())


def dem_khac(bang) -> int:
	return q(f"SELECT COUNT(*) FROM `tab{bang}`", cur=KHAC.cursor())[0][0]


def chay_tx():
	global KHAC
	print(f"P. Chế độ giao dịch thật (DB {DB}): một request = một giao dịch, lỗi ở bước nào cũng hoàn tác trọn vẹn")
	frappe.db.transactional = True
	the_gioi()
	frappe.db.commit()
	frappe.session.user = ADMIN
	KHAC = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=DB, autocommit=True)
	d = F.du_lieu()
	B0 = trang(d["raw"])
	TEN = ten_cua(d)
	_, loi = nap(B0)
	frappe.db.commit()
	c("nạp file mặc định rồi commit: kết nối khác thấy 3.249 dòng", loi is None and dem_khac(FACT) == 3249, loi)
	sua_tay(KH, TAM, TAM_SONG)
	sua_tay(KH, LAN, None)
	sua_tay(MH, "MH14", "SP-THU-0014")
	single("BC Settings", ls_in_reports=1, ls_kind_map=json.dumps({"Hộp": "tet"}))
	frappe.db.commit()
	d2 = bien_the(d, rows=[r for r in d["rows"] if r["month"] <= "2025-12" and r["customer"] != A],
		customers=[x for x in d["customers"] if x["name"] != A])
	B2 = trang(d2["raw"])
	goc = ls_nap._buoc
	for buoc, k in (("doc", None), ("khoa", None), ("xoa", None), ("chen", 0), ("chen", 3), ("doi_chieu", None),
			("cai_dat", None)):
		truoc = anh_khac()
		frappe.LOGGED.clear()
		n_c, n_r = frappe.db.commits, frappe.db.rollbacks

		def gay(ten, *a, buoc=buoc, k=k):
			if ten == buoc and (k is None or a[0] == k):
				raise RuntimeError(f"giả lỗi {POISON} {A}")

		ls_nap._buoc = gay
		try:
			_, loi = goi(ls_nap.commit, sha(B2), tep=B2)
		finally:
			ls_nap._buoc = goc
		khong_tu_commit = frappe.db.commits == n_c and frappe.db.rollbacks == n_r
		frappe.db.rollback()  # như app.py: request kết thúc bằng exception → rollback
		nhan = buoc if k is None else f"{buoc} (sau mẻ {k})"
		c(f"lỗi ở bước {nhan}: không tự commit; sau rollback ba bảng, liên kết tay, cài đặt, Version y nguyên "
			"(kết nối khác và chính kết nối)", la_loi(loi, "RuntimeError") and khong_tu_commit
			and anh_khac() == truoc and anh() == truoc and not lo_ra(loi, TEN), loi)
		c("… Error Log (defer_insert) còn sau rollback, không tên", len(frappe.LOGGED) == 1
			and frappe.LOGGED[0][1].get("defer_insert") is True and not lo_ra(frappe.LOGGED, TEN), frappe.LOGGED)

	truoc = anh_khac()
	for nhan, sql in (("một dòng bị sửa giữa chừng", f"UPDATE `tab{FACT}` SET sales = sales + 1000 WHERE name = "
			"'LS-0000001'"), ("thiếu một khách", f"DELETE FROM `tab{KH}` WHERE name = 'LSK-00002'")):
		frappe.LOGGED.clear()

		def sua_giua(ten, *a, sql=sql):
			if ten == "doi_chieu":
				frappe.db.sql(sql)

		ls_nap._buoc = sua_giua
		try:
			_, loi = goi(ls_nap.commit, sha(B2), tep=B2)
		finally:
			ls_nap._buoc = goc
		frappe.db.rollback()
		c(f"đọc lại lệch thật ({nhan}) → từ chối, rollback, y nguyên; Error Log không số liệu",
			la_loi(loi, "không khớp") and anh_khac() == truoc and anh() == truoc and len(frappe.LOGGED) == 1
			and frappe.LOGGED[0][1]["title"] == "bc ls_nap: doc lai lech" and not lo_ra(frappe.LOGGED, TEN),
			(loi, frappe.LOGGED))
	frappe.db.MAX_WRITES_PER_TRANSACTION = 5
	try:
		_, loi = goi(ls_nap.commit, sha(B2), tep=B2)
	finally:
		del frappe.db.MAX_WRITES_PER_TRANSACTION
	frappe.db.rollback()
	c("quá hạn mức câu lệnh ghi của giao dịch → thông báo chung, y nguyên", la_loi(loi, "TooManyWritesError")
		and anh_khac() == truoc, loi)

	n_c, n_r = frappe.db.commits, frappe.db.rollbacks
	tu = len(frappe.db.queries)
	kq, loi = goi(ls_nap.commit, sha(B2), tep=B2)
	so_ghi = frappe.db.transaction_writes
	c("commit thành công: không tự commit, không câu lệnh tự commit nào", loi is None and frappe.db.commits == n_c
		and frappe.db.rollbacks == n_r and not [x for x in frappe.db.queries[tu:] if dau(x) in TU_COMMIT], loi)
	c(f"… gom lệnh: {so_ghi} câu lệnh ghi cho {len(d2['rows'])} dòng (≤ 25)", so_ghi <= 25, so_ghi)
	c("… trước khi request commit, kết nối khác vẫn thấy số cũ", anh_khac() == truoc)
	k2 = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=DB, autocommit=False)
	cur2 = k2.cursor()
	cur2.execute("SET SESSION innodb_lock_wait_timeout = 1")
	try:
		cur2.execute("SELECT field FROM `tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE")
		bi_chan = False
	except pymysql.err.OperationalError as e:
		bi_chan = e.args[0] == 1205
	k2.rollback()
	c("… lượt nạp giữ khoá FOR UPDATE trên BC Settings tới hết request (lượt khác phải chờ)", bi_chan)
	frappe.db.commit()
	cur2.execute("SELECT COUNT(*) FROM `tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE")
	k2.rollback()
	k2.close()
	k = lien_ket_khach()
	cf = _ls.cfg()
	c("… sau commit: kết nối khác thấy số mới; liên kết tay còn; công tắc và bản đồ loại hàng không đụng",
		dem_khac(FACT) == len(d2["rows"]) and k[TAM] == (TAM_SONG, 1) and k[LAN] == (None, 1)
		and cf["in_reports"] is True and cf["kind_map"] == {"Hộp": "tet"} and kq["cutover"] == "2025-12"
		and kq["cutover_why"] == "goi_y", (kq, cf))

	sai = []
	for ten, a, tep in (("preview", (), B0), ("get_status", (), None), ("set_cutover", ("2025-11",), None),
			("set_in_reports", (0,), None), ("set_kind", ("Hộp", "other"), None), ("rematch", (), None),
			("commit", (sha(B0),), B0), ("clear", (), None), ("commit", (sha(B0),), B0)):
		n_c, n_r, tu = frappe.db.commits, frappe.db.rollbacks, len(frappe.db.queries)
		_, loi = goi(getattr(ls_nap, ten), *a, tep=tep)
		tc = [x for x in frappe.db.queries[tu:] if dau(x) in TU_COMMIT]
		if loi is not None or frappe.db.commits != n_c or frappe.db.rollbacks != n_r or tc:
			sai.append((ten, loi, tc))
		frappe.db.commit()
	c("mọi method (cả clear): không tự commit / rollback, không câu lệnh DDL / TRUNCATE / COMMIT", not sai, sai)
	c("… dữ liệu cuối cùng = file mặc định", dem_khac(FACT) == 3249)

	goi(ls_nap.clear)
	frappe.db.commit()
	truoc, da_bat = anh_khac(), []

	def gay_cuoi(ten, *a):
		if ten == "cai_dat":
			da_bat.append(ls_luu())
			raise RuntimeError(f"giả lỗi {POISON}")

	ls_nap._buoc = gay_cuoi
	try:
		_, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	finally:
		ls_nap._buoc = goc
	frappe.db.rollback()
	c("lần nạp đầu hỏng SAU khi đã ghi mốc và tự bật công tắc → rollback: mốc trống, công tắc tắt, không Version",
		la_loi(loi, "RuntimeError") and [(x["ls_cutover"], x["ls_in_reports"]) for x in da_bat] == [(F.MOC, "1")]
		and anh_khac() == truoc == anh() and ls_luu()["ls_in_reports"] == "0" and not _ls.in_reports(), (loi, da_bat))
	_, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	frappe.db.commit()
	c("… nạp lại thành công: dữ liệu = file mặc định, công tắc bật", loi is None and dem_khac(FACT) == 3249
		and _ls.in_reports(), loi)

	print("   … HTTP, chế độ giao dịch")
	srv = server.start(CONG_TX)
	try:
		url = srv.url + "/api/method/bc.api.ls_nap."
		st, _ = server.post(url + "preview", files={"file": ("b.html", B2)})
		st2, body2 = server.post(url + "commit", fields={"sha256": sha(B2)}, files={"file": ("b.html", B2)})
		c("HTTP commit → 200; request commit: kết nối khác thấy ngay", st == 200 and st2 == 200
			and dem_khac(FACT) == len(d2["rows"]), (st, st2, body2))
		truoc = anh_khac()

		def gay_chen(ten, *a):
			if ten == "chen":
				raise RuntimeError(POISON + A)

		ls_nap._buoc = gay_chen
		try:
			st, body = server.post(url + "commit", fields={"sha256": sha(B0)}, files={"file": ("a.html", B0)})
		finally:
			ls_nap._buoc = goc
		c("HTTP commit lỗi giữa chừng → 417 thông báo chung; request rollback, số cũ nguyên", st == 417
			and not lo_ra(thong_bao(body), TEN) and anh_khac() == truoc, (st, body))
		st, _ = server.post(url + "commit", fields={"sha256": sha(B0)}, files={"file": ("a.html", B0)})
		c("HTTP commit file mặc định → 200", st == 200 and dem_khac(FACT) == 3249, st)

		def kiem_http():
			return server.post(url + "preview", files={"file": ("b.html", B2)})[1]["message"]["state"]

		vet = kiem_http()
		server.post(url + "set_cutover", fields={"cutover": "2026-02"})
		truoc = anh_khac()
		o = lambda v: dict(fields={"sha256": sha(B2), "state": v}, files={"file": ("b.html", B2)})  # noqa: E731
		st, body = server.post(url + "commit", **o(vet))
		giua = anh_khac()
		st2, body2 = server.post(url + "commit", **o(kiem_http()))
		c("HTTP: mốc đổi giữa hai lượt → commit kèm state cũ 417 đúng câu, không ghi gì; kiểm tra lại → 200", st == 417
			and DA_DOI in thong_bao(body) and giua == truoc and st2 == 200 and dem_khac(FACT) == len(d2["rows"]),
			(st, body, st2, body2))
		st, _ = server.post(url + "commit", fields={"sha256": sha(B0)}, files={"file": ("a.html", B0)})
		c("(trả lại) nạp file mặc định", st == 200 and dem_khac(FACT) == 3249, st)
	finally:
		ls_nap._buoc = goc
		srv.stop()

	p = F.ghi_html(d2["raw"], TMP, ten="d2.html")
	truoc = anh_khac()

	def gay_cuoi(ten, *a):
		if ten == "cai_dat":
			raise RuntimeError(POISON)

	ls_nap._buoc = gay_cuoi
	try:
		e = no(ls_nap.load_file, p)
	finally:
		ls_nap._buoc = goc
	c("load_file lỗi ở bước cuối → SystemExit, tự rollback: y nguyên", isinstance(e, SystemExit)
		and anh_khac() == truoc and anh() == truoc, e)
	kq = ls_nap.load_file(p)
	c("load_file → tự commit: kết nối khác thấy ngay", kq["rows"] == len(d2["rows"])
		and dem_khac(FACT) == len(d2["rows"]))
	KHAC.close()
	frappe.db.transactional = False


@contextlib.contextmanager
def luot_khac():
	"""Một request KHÁC chạy trong khối: kết nối riêng, giao dịch riêng, commit khi ra khỏi khối. Xong trả lại kết nối
	của request đang dở — giao dịch và ảnh chụp REPEATABLE READ của nó còn nguyên."""
	giu = frappe.db._conn
	frappe.db._conn = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=DB, autocommit=False)
	try:
		yield
		frappe.db.commit()
	finally:
		try:
			frappe.db._conn.close()
		except Exception:  # noqa: BLE001
			pass
		frappe.db._conn = giu


def anh_chup(bang=FACT):
	"""Câu đọc THƯỜNG đầu tiên của giao dịch = ảnh chụp REPEATABLE READ (site thật: request đọc phiên đăng nhập)."""
	frappe.db.sql(f"SELECT COUNT(*) FROM `tab{bang}`")


def la_ban(loi) -> bool:
	"""Thông báo "đang có lượt khác" (lỗi khoá 1205 / 1213 / 1020) — load_file: SystemExit cùng thông báo."""
	chu = "Đang có một lượt nạp / chỉnh số hệ thống cũ khác chạy"
	if isinstance(loi, SystemExit):
		return str(loi).startswith("bc ls_nap: ") and chu in str(loi)
	return la_loi(loi, chu, "Chưa thay đổi gì")


def hoi_lai_khi_vua_ghi(nhan, B0, phut) -> None:
	"""Trang nạp hỏi get_status đúng lúc một lượt nạp (lúc 10:`phut`) commit: ảnh chụp của request có trước, khoá thì đã
	nhả."""
	cu = info_luu()
	frappe.db.commit()
	anh_chup()
	gio(10, phut)
	try:
		with luot_khac():
			_, loi_k = goi(ls_nap.commit, sha(B0), tep=B0)
	finally:
		gio(10, 30)
	frappe.LOGGED.clear()
	st, loi = goi(ls_nap.get_status)
	frappe.db.rollback()
	st2, loi2 = goi(ls_nap.get_status)
	frappe.db.rollback()
	c(f"{nhan}: get_status mà ảnh chụp có trước lúc lượt nạp khác commit → busy (không nói \"chưa nạp\" theo số cũ),"
		" không lỗi; request sau thấy lượt đó, hết busy", (loi_k, loi, loi2) == (None, None, None)
		and frappe.LOGGED == [] and st["busy"] is True and st2["busy"] is False
		and st2["info"]["at"] == f"2026-10-27 10:{phut}:00.000000" != cu["at"],
		(loi_k, loi, loi2, st and st["busy"], st2 and st2["busy"], st2 and st2["info"]))


def chay_tx_khoa():
	global KHAC
	print(f"\nP2. Khoá trước, đọc tươi (DB {DB}, giao dịch thật, hai kết nối)")
	frappe.db.transactional = True
	the_gioi()
	frappe.db.commit()
	frappe.session.user = ADMIN
	KHAC = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=DB, autocommit=True)
	d = F.du_lieu()
	B0 = trang(d["raw"])
	TEN = ten_cua(d)
	d2 = bien_the(d, rows=[r for r in d["rows"] if r["month"] <= "2025-12"])
	B2 = trang(d2["raw"])
	p2 = F.ghi_html(d2["raw"], TMP, ten="k2.html")
	goc = ls_nap._buoc
	_, loi = nap(B0)
	sua_tay(KH, TAM, TAM_SONG)
	goi(ls_nap.set_in_reports, 0)  # để set_in_reports(1) ở dưới có việc để ghi
	frappe.db.commit()
	c("(chuẩn bị) nạp file mặc định + một liên kết tay, công tắc tắt, commit", loi is None and dem_khac(FACT) == 3249
		and not _ls.in_reports(), loi)

	print("   … lượt khác đang giữ khoá BC Settings; lệnh ghi chờ quá innodb_lock_wait_timeout (1 giây) → 1205")
	viec = (("commit", lambda: goi(ls_nap.commit, sha(B2), tep=B2)[1]), ("load_file", lambda: no(ls_nap.load_file, p2)),
		("rematch", lambda: goi(ls_nap.rematch)[1]), ("clear", lambda: goi(ls_nap.clear)[1]),
		("set_cutover", lambda: goi(ls_nap.set_cutover, "2025-11")[1]),
		("set_in_reports", lambda: goi(ls_nap.set_in_reports, 1)[1]),
		("set_kind", lambda: goi(ls_nap.set_kind, "Hộp", "tet")[1]))
	k2 = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", database=DB, autocommit=False)
	frappe.db.sql("SET SESSION innodb_lock_wait_timeout = 1")
	try:
		for ten, lam in viec:
			k2.cursor().execute("SELECT field FROM `tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE")
			truoc = anh_khac()
			frappe.LOGGED.clear()
			loi = lam()
			frappe.db.rollback()  # như app.py: request kết thúc bằng exception → rollback
			sau = (anh(), anh_khac())
			k2.rollback()
			c(f"{ten}: \"Đang có một lượt nạp / chỉnh … khác chạy\", không Error Log, không ghi gì", la_ban(loi)
				and frappe.LOGGED == [] and sau == (truoc, truoc) and not lo_ra(loi, TEN), (loi, frappe.LOGGED))
		k2.cursor().execute("SELECT field FROM `tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE")
		frappe.db.sql("SET SESSION innodb_lock_wait_timeout = 6")
		luc = time.monotonic()
		pv, loi = goi(ls_nap.preview, tep=B0)
		st, loi2 = goi(ls_nap.get_status)
		mat = time.monotonic() - luc
		frappe.db.rollback()
		k2.rollback()
		st2, loi3 = goi(ls_nap.get_status)
		c("preview / get_status không chờ khoá → vẫn chạy trong lúc lượt khác giữ khoá; get_status nói busy, đủ số như"
			" lúc không ai ghi", loi is None and loi2 is None and loi3 is None and mat < 5 and st["ready"]
			and pv["sha256"] == sha(B0) and st["busy"] is True and st2 == {**st, "busy": False}, (loi, loi2, loi3, mat))
		thu = lambda: no(k2.cursor().execute,  # noqa: E731
			"SELECT field FROM `tabSingles` WHERE doctype = 'BC Settings' FOR UPDATE NOWAIT")
		loi = thu()
		k2.rollback()
		frappe.db.rollback()
		loi2 = thu()
		k2.rollback()
		c("get_status hỏi được khoá thì giữ tới hết request: không lượt ghi nào chen vào giữa lúc hỏi và lúc đọc số",
			loi is not None and loi.args[0] == 1205 and loi2 is None, (loi, loi2))
	finally:
		k2.close()
		frappe.db.sql("SET SESSION innodb_lock_wait_timeout = DEFAULT")

	print("   … MariaDB ném 1213 (deadlock) / 1020 / 1205 giữa chừng (SIGNAL) → cùng thông báo, rollback trọn vẹn")
	for ten, buoc, so, lam in (("commit", "xoa", 1213, lambda: goi(ls_nap.commit, sha(B2), tep=B2)[1]),
			("load_file", "chen", 1213, lambda: no(ls_nap.load_file, p2)),
			("rematch", "khoa", 1020, lambda: goi(ls_nap.rematch)[1]),
			("clear", "khoa", 1205, lambda: goi(ls_nap.clear)[1])):
		truoc = anh_khac()
		frappe.LOGGED.clear()

		def gay(t, *a, buoc=buoc, so=so):
			if t == buoc:
				frappe.db.sql(f"SIGNAL SQLSTATE 'HY000' SET MYSQL_ERRNO = {so}, MESSAGE_TEXT = 'gia lap {POISON}'")

		ls_nap._buoc = gay
		try:
			loi = lam()
		finally:
			ls_nap._buoc = goc
		frappe.db.rollback()
		c(f"{ten}: lỗi {so} ở bước {buoc} → \"Đang có một lượt…\", không Error Log; rollback: y nguyên", la_ban(loi)
			and frappe.LOGGED == [] and anh_khac() == truoc and anh() == truoc and POISON not in str(loi), loi)

	print("   … innodb_snapshot_isolation = ON (mặc định từ MariaDB 11.6.2): dòng đổi sau ảnh chụp → 1020")
	frappe.db.sql("SET SESSION innodb_snapshot_isolation = ON")
	try:
		anh_chup(KH)
		with luot_khac():
			sua_tay(KH, LAN, None)  # Desk: "đã xem, không có khách tương ứng"
		truoc = anh_khac()
		frappe.LOGGED.clear()
		_, loi = goi(ls_nap.rematch)
		frappe.db.rollback()
		c("rematch: đọc khoá gặp dòng đổi sau ảnh chụp → 1020 → \"Đang có một lượt…\", không Error Log, không ghi",
			la_ban(loi) and frappe.LOGGED == [] and anh_khac() == truoc, loi)
		_, loi = goi(ls_nap.rematch)
		frappe.db.commit()
		c("… bấm lại (giao dịch mới, ảnh chụp mới) → chạy được; liên kết tay vừa lưu còn nguyên", loi is None
			and lien_ket_khach()[LAN] == (None, 1), loi)
		hoi_lai_khi_vua_ghi("innodb_snapshot_isolation ON", B0, 45)
		anh_chup()
		with luot_khac():
			_, loi_k = goi(ls_nap.set_cutover, "2026-03")
		truoc = anh_khac()
		frappe.LOGGED.clear()
		_, loi = goi(ls_nap.commit, sha(B0), tep=B0)
		frappe.db.rollback()
		c("lượt khác đổi mốc xong trong lúc request nạp chờ khoá → 1020 → \"Đang có một lượt…\", không Error Log, không ghi",
			loi_k is None and la_ban(loi) and frappe.LOGGED == [] and anh_khac() == truoc, (loi_k, loi))
		kq, loi = goi(ls_nap.commit, sha(B0), tep=B0)
		frappe.db.commit()
		c("… bấm nạp lại → chạy được, thấy mốc lượt kia vừa chọn", loi is None and kq["cutover"] == "2026-03"
			and kq["cutover_why"] == "giu", (loi, kq))
		_, loi = goi(ls_nap.set_cutover, "2026-04")
		frappe.db.commit()
		c("(trả lại mốc)", loi is None, loi)
	finally:
		frappe.db.sql("SET SESSION innodb_snapshot_isolation = OFF")  # tới hết phần này: đọc khoá ra bản mới nhất, như 10.11

	print("   … ảnh chụp cũ: lượt khác commit SAU câu đọc thường đầu tiên của request (request chờ khoá trong lúc đó)")
	hoi_lai_khi_vua_ghi("ảnh chụp cũ", B0, 46)
	k = lien_ket_khach()
	c("(chuẩn bị) đang có liên kết tay Tam → Tấm", k[TAM] == (TAM_SONG, 1), k[TAM])
	frappe.db.commit()
	anh_chup()
	with luot_khac():
		_, loi_k = goi(ls_nap.clear)
	frappe.LOGGED.clear()
	kq, loi = goi(ls_nap.commit, sha(B2), tep=B2)
	frappe.db.commit()
	k = lien_ket_khach()
	c("lượt khác clear() xong trước: nạp vẫn đúng — không dòng \"ma\" của số đã xoá, không \"Đọc lại … không"
		" khớp\", không Error Log; liên kết tay đã bị clear() xoá không sống lại", loi_k is None and loi is None
		and frappe.LOGGED == []
		and kq["rows"] == len(d2["rows"]) and dem_khac(FACT) == len(d2["rows"]) and dem_khac(KH) == len(d2["customers"])
		and kq["manual"] == {"customers": 0, "items": 0} and k[TAM] == (None, 0)
		and (kq["cutover"], kq["cutover_why"]) == ("2025-12", "goi_y"), (loi_k, loi, frappe.LOGGED, kq))

	anh_chup(KH)
	with luot_khac():
		n = sua_tay(KH, TAM, TAM_SONG)
		BCSalesHistoryCustomer({"doctype": KH, "name": n, "customer_name": TAM, "customer": TAM_SONG,
			"manual": 1}).on_update()
	kq, loi = goi(ls_nap.commit, sha(B0), tep=B0)
	frappe.db.commit()
	k = lien_ket_khach()
	c("Desk lưu liên kết tay xong trước (sau ảnh chụp): lượt nạp đọc khoá nên thấy và áp lại", loi is None
		and kq["manual"]["customers"] == 1 and k[TAM] == (TAM_SONG, 1), (loi, kq and kq["manual"], k[TAM]))

	pv, _loi = goi(ls_nap.preview, tep=B2)
	frappe.db.commit()
	anh_chup(KH)
	anh_chup(MH)
	gio(10, 31)
	try:
		with luot_khac():
			luu_desk(KH, LAN, manual=1)  # Desk: "đã xem, không có khách tương ứng"; BC Settings y nguyên
		truoc = anh_khac()
		frappe.LOGGED.clear()
		_, loi = goi(ls_nap.commit, pv["sha256"], None, pv["state"], tep=B2)
		sau_loi = (anh(), anh_khac())
	finally:
		gio(10, 30)
	frappe.db.rollback()
	c("Desk lưu một liên kết SAU ảnh chụp của request nạp: so state bằng đọc khoá nên thấy → từ chối, không ghi gì",
		str(loi) == DA_DOI and sau_loi[1] == truoc and anh() == truoc and frappe.LOGGED == [], loi)
	_, loi = goi(ls_nap.commit, pv["sha256"], tep=B2)
	loi2 = goi(ls_nap.commit, sha(B0), tep=B0)[1]
	luu_desk(KH, LAN, manual=0)  # trả lại như trước
	frappe.db.commit()
	c("… không gửi state thì nạp được; nạp lại file mặc định", loi is None and loi2 is None and dem_khac(FACT) == 3249
		and lien_ket_khach()[LAN] == (None, 0), (loi, loi2))
	frappe.db.commit()

	for nhan, lam in (("nạp lại", lambda: goi(ls_nap.commit, sha(B0), tep=B0)),
			("Khớp lại", lambda: goi(ls_nap.rematch))):
		cu = lien_ket_khach()[A][0]
		frappe.db.commit()
		anh_chup(KH)
		with luot_khac():
			doi_ten("Customer", cu, f"Khách thử đổi tên ({nhan})", customer_name=f"Khách thử đổi tên ({nhan})")
		_, loi = lam()
		frappe.db.commit()
		k = lien_ket_khach()
		c(f"khách bị đổi tên trên ERPNext sau ảnh chụp của request: {nhan} đọc khoá nên giữ đúng liên kết tới tên mới",
			loi is None and k[A] == (f"Khách thử đổi tên ({nhan})", 0), (loi, k[A]))
	doi_ten("Customer", lien_ket_khach()[A][0], A, customer_name=A)
	frappe.db.commit()

	sai_lk = "Khách thử 001"
	n_sai = ten_dong(KH, "customer_name", "Lữ hành thử 01")
	frappe.db.sql(f"UPDATE `tab{KH}` SET customer = %s WHERE name = %s", (sai_lk, n_sai))  # tự khớp SAI, manual 0
	frappe.db.commit()
	anh_chup(KH)
	with luot_khac():
		sua_tay(KH, "Lữ hành thử 01", None)  # Desk: quản trị xoá trống = "không có khách tương ứng" (manual 1)
	kq, loi = goi(ls_nap.rematch)
	frappe.db.commit()
	k = lien_ket_khach()
	c("Desk lưu liên kết tay (trống) cho dòng đang tự khớp sai, xong trước: \"Khớp lại\" đọc khoá nên giữ, không"
		" ghi đè",
		F.KHOP_KHACH["Lữ hành thử 01"] not in (None, sai_lk) and loi is None and k["Lữ hành thử 01"] == (None, 1)
		and kq["customers"]["manual"] == 2, (loi, k["Lữ hành thử 01"], kq))

	anh_chup()
	with luot_khac():
		_, loi_k = goi(ls_nap.commit, sha(B2), tep=B2)
	truoc = anh_khac()
	_, loi = goi(ls_nap.set_cutover, "2026-03")
	frappe.db.rollback()
	c("lượt khác nạp file chỉ đến 2025-12 xong trước: set_cutover(2026-03) đọc khoá bảng tháng mới → từ chối,"
		" không ghi",
		loi_k is None and la_loi(loi, "tháng đã nạp") and anh_khac() == truoc, (loi_k, loi))

	B_DOI = doi_nhom_hang(d, {"Hộp": "Hộp quà thử"})
	anh_chup(MH)
	with luot_khac():
		_, loi_k = goi(ls_nap.commit, sha(B_DOI), tep=B_DOI)
	truoc = anh_khac()
	_, loi = goi(ls_nap.set_kind, "Hộp", "tet")
	frappe.db.rollback()
	c("lượt khác nạp file đổi tên nhóm \"Hộp\" xong trước: set_kind(\"Hộp\", tet) đọc khoá nhóm mới → từ chối,"
		" không ghi",
		loi_k is None and la_loi(loi, "Nhóm hàng cũ") and anh_khac() == truoc, (loi_k, loi))

	anh_chup()
	with luot_khac():
		_, loi_k = goi(ls_nap.commit, sha(B2), tep=B2)
	kq, loi = goi(ls_nap.clear)
	frappe.db.commit()
	c("lượt khác nạp file ngắn hơn xong trước: clear() trả số dòng đã xoá theo bản mới nhất, ba bảng trống",
		loi_k is None and loi is None and kq == {"rows": len(d2["rows"]), "customers": len(d2["customers"]),
		"items": len(d2["items"])} and dem_khac(FACT) == dem_khac(KH) == dem_khac(MH) == 0, (loi_k, loi, kq))

	print("   … đọc lại theo từng tháng")
	_, loi = nap(B0)
	frappe.db.commit()
	truoc = anh_khac()
	frappe.LOGGED.clear()
	dau_thang, cuoi = d2["months"][0], d2["months"][-1]

	def doi_thang(ten, *a):
		if ten == "doi_chieu":  # dòng đầu file (tháng đầu) sang tháng cuối: tổng, số dòng, số khách / mã KHÔNG đổi
			frappe.db.sql(f"UPDATE `tab{FACT}` SET period = %s WHERE name = 'LS-0000001'", (cuoi + "-01",))

	ls_nap._buoc = doi_thang
	try:
		_, loi = goi(ls_nap.commit, sha(B2), tep=B2)
	finally:
		ls_nap._buoc = goc
	frappe.db.rollback()
	log = frappe.LOGGED[:]
	c("một dòng số chuyển sang tháng khác ngay trước đọc lại (tổng, số dòng, số khách / mã không đổi) → lệch theo"
		" tháng → từ chối; rollback: kết nối khác thấy số cũ y nguyên",
		sum(1 for r in d2["rows"] if r["month"] == dau_thang) > 1
		and la_loi(loi, "không khớp") and anh_khac() == truoc and anh() == truoc, loi)
	c("… Error Log một dòng \"bc ls_nap: doc lai lech\", không số, không tên", len(log) == 1
		and log[0][1].get("title") == "bc ls_nap: doc lai lech"
		and not re.search(r"\d", log[0][1].get("title", "") + log[0][1].get("message", ""))
		and not lo_ra(log, TEN), log)
	KHAC.close()
	frappe.db.transactional = False


def chay_con() -> None:
	"""Phần giao dịch chạy trong tiến trình con (DB riêng <DB>_tx); gộp số đạt / trượt vào bộ đếm của tiến trình này."""
	print(f"\nP. (tiến trình con, DB {DB_TX})")
	p = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "tx"], env={**os.environ, "BC_TEST_DB": DB_TX},
		capture_output=True, text=True, timeout=900, cwd=os.path.dirname(os.path.abspath(__file__)))
	dong = p.stdout.rstrip("\n").split("\n")
	m = re.fullmatch(r"(\d+) đạt, (\d+) trượt", dong[-1]) if dong else None
	for x in dong[:-1] if m else dong:
		if x.strip():
			print("  " + x)
	if m:
		c.ok += int(m.group(1))
		c.bad += int(m.group(2))
	if p.returncode != 0 and not (m and int(m.group(2))):
		c("tiến trình con chạy hết", False, (p.returncode, p.stderr[-3000:]))


def chay(fn, *a):
	"""Một phần ném exception ngoài dự kiến → ghi một dòng trượt kèm traceback, chạy tiếp phần sau."""
	try:
		fn(*a)
	except Exception:  # noqa: BLE001
		c(f"{fn.__name__} chạy hết", False, traceback.format_exc())
	finally:
		frappe.session.user = ADMIN
		frappe.clear_request()


def chay_chinh():
	d = F.du_lieu()
	B0 = trang(d["raw"])
	frappe.session.user = ADMIN
	chay(phan_a)
	chay(phan_b, d, B0)
	chay(phan_cd, d, B0)
	chay(phan_e, d, B0)
	chay(phan_h, d, B0)
	chay(phan_h2, d, B0)
	chay(phan_u, d, B0)
	chay(phan_i)
	chay(phan_j, d, B0)
	chay(phan_k, d, B0)
	chay(phan_l, d)
	chay(phan_m, B0)
	chay(phan_n, d, B0)
	chay(phan_o, d)
	chay(phan_q, d, B0)
	chay(phan_r, d, B0)
	chay(phan_s, d, B0)
	chay(phan_t, d, B0)
	chay(phan_v, d, B0)
	chay(phan_w, d, B0)
	chay(phan_x, d, B0)
	chay_con()


if __name__ == "__main__":
	try:
		if sys.argv[1:] == ["tx"]:
			chay(chay_tx)
			chay(chay_tx_khoa)
		else:
			chay_chinh()
	finally:
		shutil.rmtree(TMP, ignore_errors=True)
	c.done()

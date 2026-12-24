"""Bộ thử phần 2 của bc.api._ls — bước đọc số hệ thống cũ: tet_date, parts, window, series, late, early, dims, labels,
closed (đặc tả §3.1–§3.4, §4.2, §5.2; r3 §1: window(by="group") — từng luật quy nhóm hàng thử ở test_ls_kd.py, phần O).

DB riêng: <BC_TEST_DB> (mặc định bc_test_ls), dựng bằng ls_seed.world() (thế giới thử chung). Phép thử cỡ thật (150
nghìn dòng) chạy trong tiến trình con trên <BC_TEST_DB_BIG> (mặc định <BC_TEST_DB>_big). Số kỳ vọng viết tay (hằng
của ls_fixture: THANG_TRON, THANG_CAT, BAN_RA, NAM_TC …, bảng trọng số tính tay), hoặc tính lại từ dòng TRẦN bằng
ls_seed.naive_hist / các hàm nhỏ trong file này (đếm từng ngày) — không gọi code đang thử để ra kỳ vọng. Không mạng.

Chạy: BC_TEST_DB=bc_test_ls python3 -B test_ls.py
"""
import ast
import datetime
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from fractions import Fraction as Fr

os.environ.setdefault("BC_TEST_DB", "bc_test_ls")  # DB riêng; phần cỡ thật dùng <DB>_big

import ls_seed as S  # noqa: E402  (nạp seed: sys.path, bỏ qua khi không có MariaDB)
from seed import Check, bc_settings, drop_doctype, insert, reset  # noqa: E402

import frappe  # noqa: E402  (giả)
import ls_fixture as F  # noqa: E402
from paths import BC_ROOT, DB  # noqa: E402

import bc.install  # noqa: E402
from bc.api import _ls, ls_nap  # noqa: E402

DB_BIG = os.environ.get("BC_TEST_DB_BIG") or DB + "_big"
FACT, KH, MH = "BC Sales History", "BC Sales History Customer", "BC Sales History Item"
SO = ("sales", "returns", "net", "qty", "cartons")
RONG = {"total": {"sales": 0, "returns": 0, "net": 0, "qty": 0, "cartons": 0}, "rows": {}, "used": False, "q": "exact",
	"est": []}
D = datetime.date
NGAY = datetime.timedelta(days=1)
c = Check()


# ─── Tiện ích (độc lập với bc.api._ls) ───────────────────────────────────────
cong_bo = S.published  # số chưa làm tròn của naive_hist → số công bố (tiền tròn đồng, hộp / thùng 3 chữ số)


def chi_so(row: dict) -> dict:
	return {m: row[m] for m in SO}


def dau(sql) -> str:
	return (str(sql).lstrip(" \t\n(").split(None, 1) or [""])[0].lower()


def chi_select(fn, *a, **k):
	"""(kết quả, [câu KHÔNG phải SELECT]) của fn(*a, **k) — soi frappe.db.queries."""
	tu = len(frappe.db.queries)
	kq = fn(*a, **k)
	return kq, [q for q in frappe.db.queries[tu:] if dau(q) != "select"]


def thang(d: D) -> str:
	return f"{d.year:04d}-{d.month:02d}"


def so_ngay(t: str) -> int:
	return F.so_ngay(t)


def chat_luong(w, a: D, b: D, tet: bool) -> tuple:
	"""(used, q, est) tính tay: duyệt từng tháng số cũ, đếm từng ngày nằm trong [a, b]."""
	if not w.history_ok() or b < a:
		return False, "exact", []
	ngay_tet = S.tet_days(w)
	used, xau, est = False, 0, []
	t = w.first
	while t <= w.cutover:
		n = so_ngay(t)
		ngay = [x for x in range(1, n + 1) if a <= D(int(t[:4]), int(t[5:7]), x) <= b]
		if ngay:
			used = True
			tt = ngay_tet.get(t) if tet else None
			if len(ngay) == n:
				q = 0
			elif tt and ngay[0] == 1 and ngay[-1] == tt:
				q = 1
			else:
				q = 2
				est.append({"month": t, "days": len(ngay), "of": n, **({"tet_day": tt} if tt else {})})
			xau = max(xau, q)
		t = S._thang_sau(t)
	return used, ("exact", "conv", "est")[xau], est


def dat_moc(w, m) -> None:
	frappe.db.set_single_value("BC Settings", "ls_cutover", m)
	w.cutover = m


def dat_deu(m) -> None:
	"""ls_info.regular_from (tháng hệ thống cũ bắt đầu bán đều): ghi NGUYÊN giá trị đưa vào, kể cả sai kiểu; None → bỏ
	khoá, như ls_info của lần nạp trước khi có luật này."""
	r = frappe.db.sql("SELECT value FROM `tabSingles` WHERE doctype = 'BC Settings' AND field = 'ls_info'")
	d = json.loads(r[0][0])
	d.pop("regular_from", None)
	frappe.db.set_single_value("BC Settings", "ls_info", json.dumps(d if m is None else {**d, "regular_from": m}))


def dat_tet(nam: int, ngay) -> None:
	"""BC Settings › Ngày Tết: đặt (ngay = "YYYY-MM-DD") hoặc xoá (None) dòng của năm."""
	frappe.db.sql("DELETE FROM `tabBC Tet Date` WHERE year = %s", (nam,))
	if ngay:
		insert("BC Tet Date", parent="BC Settings", parenttype="BC Settings", parentfield="tet_dates", idx=nam,
			year=nam, tet_date=ngay)


# Nhóm hàng ĐANG DÙNG mà số của từng mã cũ được tính vào, viết tay: mã đã nối → nhóm của Item; chưa nối thì mã Tết (MH03), truyền
# thống (MH10, 14, 15) → nhóm của BC Settings; "Hộp", "Sản phẩm" không ứng với Item Group nào → giữ tên cũ, linked False
NHOM_MA = {"Hàng Tết": ("MH01", "MH02", "MH03", "MH12"), "Hàng truyền thống": ("MH04", "MH05", "MH06", "mh 07 thử", "MH08-ĐẶC",
	"MH09", "MH10", "MH14", "MH15"), "Sản phẩm khác": ("MH11",), "Hộp": ("MH13",), "Sản phẩm": ("(không rõ)",)}
NHOM_CHI_CU = {"Hộp", "Sản phẩm"}


def tran(w, a, b, by=None, chuyen=None, **k) -> dict:
	"""S.naive_hist, thêm by="group": cộng dòng by="item" theo NHOM_MA; chuyen: {mã cũ: nhóm} khác với bảng đó."""
	if by != "group":
		return S.naive_hist(w, a, b, by=by, **k)
	nhom = {w.keys["items"][ma]: g for g, cac in NHOM_MA.items() for ma in cac}
	nhom.update({w.keys["items"][ma]: g for ma, g in (chuyen or {}).items()})
	n, rows = S.naive_hist(w, a, b, by="item", **k), {}
	for khoa, v in n["rows"].items():
		x = rows.setdefault(nhom[khoa], dict.fromkeys(v, 0))
		for m in v:
			x[m] += v[m]
	return {"total": n["total"], "rows": {g: x for g, x in rows.items() if any(x.values())}}


def ten_cu(w):
	"""{khoá: (tên cũ, tên LSK)} và {khoá: [mã cũ …]} — ngược của w.keys."""
	kh = {}
	for ten, k in w.keys["customers"].items():
		kh.setdefault(k, []).append(ten)
	mh = {}
	for ma, k in w.keys["items"].items():
		mh.setdefault(k, []).append(ma)
	return kh, mh


# ═══ A. Tĩnh ══════════════════════════════════════════════════════════════════
def phan_a():
	print("\nA. Tĩnh: bảng Tết dựng sẵn, nhập SEED_TET_DATES, không method whitelisted")
	src = open(os.path.join(BC_ROOT, "bc", "api", "_ls.py"), encoding="utf-8").read()
	tree = ast.parse(src)
	gan = [n for n in tree.body if isinstance(n, ast.Assign)
		and any(isinstance(t, ast.Name) and t.id == "TET_CU" for t in n.targets)]
	c("TET_CU: đúng MỘT phép gán mức module, là một dict literal", len(gan) == 1 and isinstance(gan[0].value, ast.Dict))
	c("TET_CU: các năm 2000 → 2022 liền nhau", sorted(_ls.TET_CU) == list(range(2000, 2023)), sorted(_ls.TET_CU))
	c("TET_CU: vài năm viết tay — 2007 = 17/02 (âm lịch Việt Nam), 2014 = 31/01, 2018 = 16/02, 2022 = 01/02",
		(_ls.TET_CU[2007], _ls.TET_CU[2014], _ls.TET_CU[2018], _ls.TET_CU[2022]) == ((2, 17), (1, 31), (2, 16), (2, 1)))
	c("SEED_TET_DATES của _ls là ĐÚNG đối tượng bc.install.SEED_TET_DATES (nhập, không chép)",
		_ls.SEED_TET_DATES is bc.install.SEED_TET_DATES)
	c("_ls.py không chép năm ≥ 2023 của bảng Tết", not re.search(r"\b20(2[3-9]|[3-9][0-9])\s*:\s*\(", src))
	wl = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and any(
		"whitelist" in ast.unparse(d) for d in n.decorator_list)]
	c("_ls.py không có hàm whitelisted", wl == [], wl)
	ham = ("tet_date", "parts", "window", "series", "late", "early", "dau_dung", "dims", "labels", "closed")
	c("đủ hàm bước đọc: " + ", ".join(ham), all(callable(getattr(_ls, f, None)) for f in ham))
	c("ls_seed.round_half / round_boxes / published: nửa xa số 0, hộp 3 chữ số (viết tay)",
		[S.round_half(x) for x in (Fr(5, 2), Fr(-5, 2), Fr(7, 3), Fr(-7, 2), Fr(249_999, 100_000))] == [3, -3, 2, -4, 2]
		and [S.round_boxes(x) for x in (Fr(2), Fr(1, 3), Fr(2, 3), Fr(-12_345, 1000), Fr(1, 2000))]
		== [2, 0.333, 0.667, -12.345, 0.001] and type(S.round_boxes(Fr(4000, 1000))) is int
		and S.published({"sales": Fr(7, 5), "returns": Fr(3, 5), "net": Fr(4, 5), "qty": Fr(1, 3)})
		== {"sales": 1, "returns": 1, "net": 1, "qty": 0.333})  # net tròn từ 0,8 — không phải 1 − 1


# ═══ B. tet_date ══════════════════════════════════════════════════════════════
def phan_b(w):
	print("\nB. tet_date(): BC Settings › Ngày Tết → TET_CU (≤ 2022) → SEED_TET_DATES (≥ 2023) → None")
	c("2026 (BC Settings) = 17/02/2026", _ls.tet_date(2026) == D(2026, 2, 17))
	c("2007 (không có trong BC Settings → TET_CU) = 17/02/2007", _ls.tet_date(2007) == D(2007, 2, 17))
	c("2022 → TET_CU = 01/02/2022", _ls.tet_date(2022) == D(2022, 2, 1))
	c("2030 (không có trong BC Settings → SEED_TET_DATES) = 02/02/2030", _ls.tet_date(2030) == D(2030, 2, 2))
	c("1999, 2046: không có ở đâu → None", _ls.tet_date(1999) is None and _ls.tet_date(2046) is None)
	c("dates truyền sẵn: năm có trong đó thắng bảng dựng sẵn", _ls.tet_date(2022, {2022: D(2022, 2, 3)}) == D(2022, 2, 3)
		and _ls.tet_date(2026, {2026: D(2026, 2, 18)}) == D(2026, 2, 18) and _ls.tet_date(2026, {}) == D(2026, 2, 17))
	dat_tet(2022, "2022-02-03")
	c("BC Settings khai 2022 = 03/02 → thắng TET_CU", _ls.tet_date(2022) == D(2022, 2, 3))
	dat_tet(2022, None)
	dat_tet(2025, None)
	c("BC Settings bỏ 2025 → SEED_TET_DATES 29/01/2025", _ls.tet_date(2025) == D(2025, 1, 29))
	dat_tet(2025, "2025-01-29")


# ═══ C. parts — bảng viết tay ════════════════════════════════════════════════
def W(a, b) -> tuple:
	return Fr(a, b), Fr(a, b)


# (nhãn, a, b, tet, [(tháng, d0, d1, w_sales, w_returns, q, tet_day)])
P = [
	("cả tháng 10/2025", "2025-10-01", "2025-10-31", False, [("2025-10", 1, 31, 1, 1, "exact", None)]),
	("đầu tháng 01 → 27/10/2025", "2025-10-01", "2025-10-27", False, [("2025-10", 1, 27, *W(27, 31), "est", None)]),
	("cuối tháng 05 → 31/10/2025", "2025-10-05", "2025-10-31", False, [("2025-10", 5, 31, *W(27, 31), "est", None)]),
	("giữa tháng 10 → 20/10/2025", "2025-10-10", "2025-10-20", False, [("2025-10", 10, 20, *W(11, 31), "est", None)]),
	("một ngày 15/12/2025", "2025-12-15", "2025-12-15", False, [("2025-12", 15, 15, *W(1, 31), "est", None)]),
	("b < a → rỗng", "2025-10-20", "2025-10-10", False, []),
	("qua mốc: 10/04 → 20/05/2026 chỉ còn tháng 4", "2026-04-10", "2026-05-20", False,
		[("2026-04", 10, 30, *W(21, 30), "est", None)]),
	("hẳn sau mốc: 05 → 06/2026 → rỗng", "2026-05-01", "2026-06-30", False, []),
	("ba tháng, đầu + cuối lẻ: 20/10 → 05/12/2025", "2025-10-20", "2025-12-05", False,
		[("2025-10", 20, 31, *W(12, 31), "est", None), ("2025-11", 1, 30, 1, 1, "exact", None),
		("2025-12", 1, 5, *W(5, 31), "est", None)]),
	("trước tháng đầu có số (1999-02) → rỗng", "1998-12-01", "1999-01-31", False, []),
	("2024-02 (nhuận) cả tháng", "2024-02-01", "2024-02-29", False, [("2024-02", 1, 29, 1, 1, "exact", None)]),
	("2024-02 (nhuận) thiếu ngày 29 → 28/29", "2024-02-01", "2024-02-28", False,
		[("2024-02", 1, 28, *W(28, 29), "est", None)]),
	("2024-02 Tết mùng 10: 01 → 10 = quy ước (bán đủ, không trả)", "2024-02-01", "2024-02-10", True,
		[("2024-02", 1, 10, 1, 0, "conv", 10)]),
	("2024-02 Tết: cả tháng vẫn exact, trọng số 1", "2024-02-01", "2024-02-29", True,
		[("2024-02", 1, 29, 1, 1, "exact", 10)]),
	("2024-02 Tết: 11 → 29 chỉ có trả về (19/19)", "2024-02-11", "2024-02-29", True,
		[("2024-02", 11, 29, 0, 1, "est", 10)]),
	("2022-02 Tết mùng 1 (TET_CU): chỉ ngày 01 = quy ước", "2022-02-01", "2022-02-01", True,
		[("2022-02", 1, 1, 1, 0, "conv", 1)]),
	("2022-02 Tết mùng 1: 01 → 15 → bán 1/1, trả 14/27", "2022-02-01", "2022-02-15", True,
		[("2022-02", 1, 15, 1, Fr(14, 27), "est", 1)]),
	("2022-02 Tết mùng 1: 02 → 28 → bán 0, trả 27/27", "2022-02-02", "2022-02-28", True,
		[("2022-02", 2, 28, 0, 1, "est", 1)]),
	("2026-02 Tết 17: kết thúc ĐÚNG mùng 1", "2026-02-01", "2026-02-17", True, [("2026-02", 1, 17, 1, 0, "conv", 17)]),
	("2026-02 Tết 17: kết thúc trước Tết (10/17)", "2026-02-01", "2026-02-10", True,
		[("2026-02", 1, 10, Fr(10, 17), 0, "est", 17)]),
	("2026-02 Tết 17: kết thúc sau Tết (bán 17/17, trả 3/11)", "2026-02-01", "2026-02-20", True,
		[("2026-02", 1, 20, 1, Fr(3, 11), "est", 17)]),
	("2026-02 Tết 17: bắt đầu sau ngày 1, hết mùng 1 (13/17)", "2026-02-05", "2026-02-17", True,
		[("2026-02", 5, 17, Fr(13, 17), 0, "est", 17)]),
	("2026-02 Tết 17: bắt đầu sau Tết (trả 11/11)", "2026-02-18", "2026-02-28", True,
		[("2026-02", 18, 28, 0, 1, "est", 17)]),
	("2026-02 Tết 17: 18 → 20 (trả 3/11)", "2026-02-18", "2026-02-20", True,
		[("2026-02", 18, 20, 0, Fr(3, 11), "est", 17)]),
	("2026-02 tet=False: tuyến tính 17/28", "2026-02-01", "2026-02-17", False,
		[("2026-02", 1, 17, *W(17, 28), "est", None)]),
	("mùa Tết 01/12/2025 → 17/02/2026: hai tháng trọn + tháng Tết quy ước", "2025-12-01", "2026-02-17", True,
		[("2025-12", 1, 31, 1, 1, "exact", None), ("2026-01", 1, 31, 1, 1, "exact", None),
		("2026-02", 1, 17, 1, 0, "conv", 17)]),
	("tet=True ở tháng không có Tết (10/2025): tuyến tính", "2025-10-01", "2025-10-27", True,
		[("2025-10", 1, 27, *W(27, 31), "est", None)]),
	("1999-02: năm không có ở đâu → tet=True vẫn tuyến tính 16/28", "1999-02-01", "1999-02-16", True,
		[("1999-02", 1, 16, *W(16, 28), "est", None)]),
	("ngày kiểu date / datetime", D(2025, 10, 1), datetime.datetime(2025, 10, 27, 15, 30), False,
		[("2025-10", 1, 27, *W(27, 31), "est", None)]),
]


def so_phan(ps: list) -> list:
	return [(p["month"], p["d0"], p["d1"], p["w_sales"], p["w_returns"], p["q"], p["tet_day"]) for p in ps]


def phan_c(w):
	print("\nC. parts(): trọng số và chất lượng từng tháng — bảng viết tay")
	# Hai dòng số thêm tạm (1999-02, 2022-02) để có tháng số cũ ở năm không có ngày Tết nào và năm của TET_CU
	for ten, ky in (("LS-THU-1999", "1999-02-01"), ("LS-THU-2022", "2022-02-01")):
		insert(FACT, name=ten, period=ky, customer="LSK-00001", item="LSM-00001", sales=28_000, returns=0, qty=28,
			cartons=0)
	c("hai dòng thêm trước tháng bắt đầu bán đều (2023-01): không thành tháng số cũ", not _ls.parts("1999-02-01",
		"2022-12-31") and so_phan(_ls.parts("2022-12-01", "2023-01-31")) == [("2023-01", 1, 31, 1, 1, "exact", None)])
	dat_deu("1999-02")  # như một file mà hệ thống cũ bán đều từ 02/1999
	try:
		for nhan, a, b, tet, can in P:
			ps, lech = chi_select(_ls.parts, a, b, tet)
			can = [(m, d0, d1, Fr(ws), Fr(wr), q, t) for m, d0, d1, ws, wr, q, t in can]
			c(f"{nhan}", so_phan(ps) == can and not lech, (so_phan(ps), lech))
		ps = _ls.parts("2023-01-01", "2026-04-30", True) + _ls.parts("2025-01-03", "2026-02-20", False)
		c("mọi phần: w_qty = w_sales, days = d1 − d0 + 1, of = số ngày của tháng",
			all(p["w_qty"] == p["w_sales"] and p["days"] == p["d1"] - p["d0"] + 1 and p["of"] == so_ngay(p["month"])
				for p in ps))
		c("tháng 2023-01 → 2026-04 (cả mùa, tet=True): 40 tháng trọn exact", len(ps) >= 40
			and all(p["q"] == "exact" for p in ps[:40]))
		# Ngày Tết: BC Settings → TET_CU → SEED_TET_DATES
		dat_tet(2025, None)
		c("BC Settings bỏ năm 2025 → SEED_TET_DATES (29/01): 01 → 29/01/2025 = quy ước",
			so_phan(_ls.parts("2025-01-01", "2025-01-29", True)) == [("2025-01", 1, 29, 1, 0, "conv", 29)])
		dat_tet(2025, "2025-01-20")
		c("BC Settings đặt 2025 = 20/01 → thắng SEED: 01 → 20/01 = quy ước, mùng 1 = 20",
			so_phan(_ls.parts("2025-01-01", "2025-01-20", True)) == [("2025-01", 1, 20, 1, 0, "conv", 20)])
		c("… 01 → 29/01: bán 20/20, trả 9/11, est",
			so_phan(_ls.parts("2025-01-01", "2025-01-29", True)) == [("2025-01", 1, 29, 1, Fr(9, 11), "est", 20)])
		dat_tet(2025, "2025-01-29")
		dat_tet(2022, "2022-02-03")
		c("BC Settings khai 2022 = 03/02 → thắng TET_CU: 01 → 03/02/2022 = quy ước, mùng 1 = 3",
			so_phan(_ls.parts("2022-02-01", "2022-02-03", True)) == [("2022-02", 1, 3, 1, 0, "conv", 3)])
		dat_tet(2022, None)
		c("không khai 2022 nữa → lại TET_CU (mùng 1 = 1)",
			so_phan(_ls.parts("2022-02-01", "2022-02-01", True)) == [("2022-02", 1, 1, 1, 0, "conv", 1)])
		# Tết đúng ngày CUỐI tháng (T = N): không ngày nào sau Tết → trả về 0 ở mọi cửa sổ cắt, 1 khi trọn tháng
		dat_tet(2025, "2025-01-31")
		for a, b, can in (("2025-01-15", "2025-01-31", [("2025-01", 15, 31, Fr(17, 31), 0, "est", 31)]),
				("2025-01-01", "2025-01-30", [("2025-01", 1, 30, Fr(30, 31), 0, "est", 31)]),
				("2025-01-01", "2025-01-31", [("2025-01", 1, 31, 1, 1, "exact", 31)])):
			c(f"Tết = 31/01/2025 (ngày cuối tháng): {a[8:]} → {b[8:]}/01 = {can[0][3]} bán, {can[0][4]} trả, {can[0][5]}",
				so_phan(_ls.parts(a, b, True)) == can, so_phan(_ls.parts(a, b, True)))
		dat_tet(2025, "2025-01-29")
		c("tháng giữa năm đầu và tháng 2023-01 (không có dòng) vẫn là tháng số cũ: 2010-06 cả tháng",
			so_phan(_ls.parts("2010-06-01", "2010-06-30")) == [("2010-06", 1, 30, 1, 1, "exact", None)])
	finally:
		frappe.db.sql(f"DELETE FROM `tab{FACT}` WHERE name IN ('LS-THU-1999', 'LS-THU-2022')")
		dat_deu(w.first)
	c("bỏ hai dòng tạm → tháng đầu lại là 2023-01", _ls.parts("2022-12-01", "2023-01-31") != []
		and so_phan(_ls.parts("2022-12-01", "2023-01-31"))[0][0] == "2023-01")


# ═══ D. window — mốc viết tay ════════════════════════════════════════════════
def phan_d(w):
	print("\nD. window(): số viết tay ở các tháng tròn, chất lượng, danh sách ước tính, dòng theo khách / mã")
	for t in ("2025-10", "2025-12"):
		tr, cat = F.THANG_TRON[t], F.THANG_CAT[t]
		n = so_ngay(t)
		r = _ls.window(f"{t}-01", f"{t}-{n}")
		c(f"{t} cả tháng: bán ra / trả về / thực bán / hộp = THANG_TRON, exact, used, est []",
			{m: r["total"][m] for m in ("sales", "returns", "net", "qty")} == {m: tr[m] for m in
				("sales", "returns", "net", "qty")} and r["q"] == "exact" and r["used"] and r["est"] == []
			and r["rows"] == {}, r)
		r = _ls.window(f"{t}-01", f"{t}-{n}", by="channel")
		c(f"{t} cả tháng theo kênh (cũ): bán ra = THANG_TRON.kenh",
			{k: v["sales"] for k, v in r["rows"].items()} == {S.KENH_CU[g]: x for g, x in tr["kenh"].items()},
			r["rows"])
		r = _ls.window(f"{t}-01", f"{t}-{cat['ngay']:02d}")
		c(f"{t} ngày 1 → {cat['ngay']}: = THANG_CAT, est, est = [{t}: {cat['ngay']}/{n}]",
			{m: r["total"][m] for m in ("sales", "returns", "net", "qty")} == {m: cat[m] for m in
				("sales", "returns", "net", "qty")} and r["q"] == "est" and r["used"]
			and r["est"] == [{"month": t, "days": cat["ngay"], "of": n}], r)
		r = _ls.window(f"{t}-01", f"{t}-{cat['ngay']:02d}", by="channel")
		c(f"{t} ngày 1 → {cat['ngay']} theo kênh: = THANG_CAT.kenh",
			{k: v["sales"] for k, v in r["rows"].items()} == {S.KENH_CU[g]: x for g, x in cat["kenh"].items()})
	# Kênh hiện tại: "NPP Thử Nghiệm D" (nhóm cũ NPP, nay Co.op) chuyển từ npp sang mt
	d_ban = sum(x["sales"] for x in w.rows if x["month"] == "2025-10" and x["customer"] == "NPP Thử Nghiệm D")
	r = _ls.window("2025-10-01", "2025-10-31", by="channel", channel_mode="current")
	kenh = F.THANG_TRON["2025-10"]["kenh"]
	c(f"2025-10 theo kênh HIỆN TẠI: npp − D, mt + D (D = {d_ban:,} đ, cộng tay từ dòng trần)", d_ban > 0
		and r["rows"]["npp"]["sales"] == kenh["NPP"] - d_ban and r["rows"]["mt"]["sales"] == kenh["MT"] + d_ban
		and r["rows"]["dulich"]["sales"] == kenh["Du lịch"], {k: v["sales"] for k, v in r["rows"].items()})
	# Qua ba tháng: 01/10 → 15/12/2025 = cả 10 + cả 11 + 15/31 của 12
	r = _ls.window("2025-10-01", "2025-12-15")
	c("01/10 → 15/12/2025: bán ra = 3.100 + 4.500 + 3.000 triệu, est = [2025-12: 15/31]",
		r["total"]["sales"] == 3_100_000_000 + F.BAN_RA["2025-11"] + 3_000_000_000 == 10_600_000_000
		and r["q"] == "est" and r["est"] == [{"month": "2025-12", "days": 15, "of": 31}], r)
	r = _ls.window("2025-10-05", "2025-12-15")
	c("05/10 → 15/12/2025: est = [2025-10: 27/31, 2025-12: 15/31]", r["est"] == [
		{"month": "2025-10", "days": 27, "of": 31}, {"month": "2025-12", "days": 15, "of": 31}] and r["q"] == "est")
	# Quy ước tháng Tết (2026-02, mùng 1 = 17, 28 ngày) — cộng tay từ dòng trần của hàng loại tet
	tet_ma = {ma for ma, k in w.kind.items() if k == "tet"}
	thang_tet = [x for x in w.rows if x["month"] == "2026-02" and x["item"] in tet_ma]
	ban, tra = sum(x["sales"] for x in thang_tet), sum(x["returns"] for x in thang_tet)
	hop_ban = sum(x["qty"] for x in thang_tet)
	r = _ls.window("2026-02-01", "2026-02-17", kind="tet")
	c(f"hàng Tết 01 → 17/02/2026 (quy ước): bán ra cả tháng ({ban:,}), trả về 0, hộp cả tháng, conv, est []",
		ban > 0 and tra > 0 and r["total"]["sales"] == ban and r["total"]["returns"] == 0
		and r["total"]["qty"] == hop_ban and r["q"] == "conv" and r["est"] == [], (r, ban, tra))
	r = _ls.window("2026-02-01", "2026-02-20", kind="tet")
	c("hàng Tết 01 → 20/02/2026: bán ra cả tháng, trả về 3/11 (chia hết — số nguyên), est",
		tra % 11 == 0 and r["total"]["sales"] == ban and r["total"]["returns"] == tra * 3 // 11 and r["q"] == "est"
		and r["est"] == [{"month": "2026-02", "days": 20, "of": 28, "tet_day": 17}], (r, tra))
	r = _ls.window("2026-02-01", "2026-02-17", kind="tet", tet=False)
	c("hàng Tết 01 → 17/02/2026 với tet=False: tuyến tính 17/28 (= naive), est, không mang ngày Tết",
		r["est"] == [{"month": "2026-02", "days": 17, "of": 28}] and
		r["q"] == "est" and r["total"] == cong_bo(S.naive_hist(w, "2026-02-01", "2026-02-17", kind="tet",
			tet=False)["total"]) and r["total"]["returns"] > 0, r)
	r = _ls.window("2025-12-01", "2026-02-17", kind="tet")
	c("mùa Tết 01/12/2025 → 17/02/2026, hàng Tết: conv (hai tháng exact + tháng Tết quy ước)", r["q"] == "conv"
		and r["est"] == [] and r["used"])
	r = _ls.window("2025-12-01", "2026-02-17", tet=True)
	c("cùng cửa sổ, mọi hàng nhưng tet=True: conv", r["q"] == "conv")
	r = _ls.window("2025-12-01", "2026-02-17")
	c("cùng cửa sổ, mọi hàng (tet mặc định False): est, est = [2026-02: 17/28]", r["q"] == "est"
		and r["est"] == [{"month": "2026-02", "days": 17, "of": 28}])
	c("b < a → rỗng, exact, không dùng", _ls.window("2025-10-20", "2025-10-10", by="customer") == RONG)
	c("cửa sổ trước tháng đầu có số → rỗng", _ls.window("2020-01-01", "2022-12-31", by="channel") == RONG)
	# Dòng theo khách / mã: khoá, tên hiển thị, nối / chưa nối
	r = _ls.window("2025-10-01", "2025-10-31", by="customer")
	kh, mh = ten_cu(w)
	ok = True
	for k, row in r["rows"].items():
		if set(row) != set(SO) | {"customer_name", "linked"}:
			ok = False
		ten = kh[k][0]
		ten_hien = w.customer_name[k] if not k.startswith("ls:") else ten
		if row["customer_name"] != ten_hien or row["linked"] != (not k.startswith("ls:")):
			ok = False
	c("by=customer: mỗi dòng có đúng năm số + customer_name + linked; tên = tên đang dùng (đã nối) / tên cũ", ok)
	c("… tên chỉ khác dấu là HAI khoá riêng: ls:LSK-00013 (Tam) ≠ ls:LSK-00014 (Tâm); Lan (ls:LSK-00027) ≠ Lân",
		{"ls:LSK-00013", "ls:LSK-00014", "ls:LSK-00027", "Khách thử Lân", "ls:LSK-00021", "ls:LSK-00022"}
		<= set(r["rows"]) and r["rows"]["ls:LSK-00014"]["customer_name"] == "Siêu thị thử Tâm"
		and r["rows"]["ls:LSK-00027"]["customer_name"] == "Khách thử Lan"
		and r["rows"]["Khách thử Lân"]["linked"] is True and r["rows"]["ls:LSK-00013"]["linked"] is False)
	c("… nối qua customer_name: khoá KH-THU-0101, tên 'Siêu thị thử 01'",
		r["rows"]["KH-THU-0101"]["customer_name"] == "Siêu thị thử 01")
	# tháng ≤ mốc gần nhất mà mã giả '(không rõ)' và 'mh 07 thử' đều có dòng (đếm trên dòng thô của file)
	co = [{x["month"] for x in w.rows if x["item"] == ma} for ma in ("(không rõ)", "mh 07 thử")]
	tg = max(m for m in co[0] & co[1] if m <= w.cutover)
	r = _ls.window(f"{tg}-01", _ls.month_end(tg), by="item")
	ok = bool(r["rows"])
	for k, row in r["rows"].items():
		ma = mh[k][0]
		if set(row) != set(SO) | {"item_code", "item_name", "kind", "linked", "placeholder"}:
			ok = False
		if k.startswith("ls:"):
			ten_hang = next(x["name"] for x in w.fixture["items"] if x["code"] == ma)
			can = (ma, ten_hang, w.kind[ma], False, ma == "(không rõ)")
		else:
			can = (k, w.item_name[k], w.kind[ma], True, False)
		if (row["item_code"], row["item_name"], row["kind"], row["linked"], row["placeholder"]) != can:
			ok = False
	c("by=item: item_code / item_name đang dùng (đã nối) hoặc cũ, kind, linked, placeholder", ok)
	c(f"… {tg}: mã giả '(không rõ)': khoá ls:LSM-00016, placeholder; 'mh 07 thử' gộp vào 'MH 07 THỬ'",
		r["rows"]["ls:LSM-00016"]["placeholder"] is True and r["rows"]["ls:LSM-00016"]["item_code"] == "(không rõ)"
		and r["rows"]["MH 07 THỬ"]["item_name"] == "Bánh thử khay 300g" and "ls:LSM-00007" not in r["rows"])
	r = _ls.window("2025-10-01", "2025-10-31", by="period")
	c("by=period: khoá 'YYYY-MM'", set(r["rows"]) == {"2025-10"} and r["rows"]["2025-10"] == r["total"])
	r = _ls.window("2025-10-01", "2025-10-31", by="kind")
	c("by=kind: tet / traditional / other cộng lại = total", set(r["rows"]) <= {"tet", "traditional", "other"}
		and sum(x["sales"] for x in r["rows"].values()) == r["total"]["sales"])
	r = _ls.window("2025-10-01", "2025-10-31", channels=())
	c("channels rỗng → không dòng nào (vẫn used)", r["total"] == RONG["total"] and r["used"])
	r1 = _ls.window("2025-10-01", "2025-10-31", channels="npp")
	r2 = _ls.window("2025-10-01", "2025-10-31", channels=["npp"])
	c("channels: một chuỗi = tập một phần tử", r1 == r2 and r1["total"]["sales"] == kenh["NPP"])
	# Làm tròn: total từ tổng chưa tròn
	r = _ls.window("2025-10-01", "2025-10-15", by="customer")
	n = S.naive_hist(w, "2025-10-01", "2025-10-15", by="customer")
	c("01 → 15/10/2025 (15/31 — không chia hết): total làm tròn từ tổng chưa tròn (như naive), dòng làm tròn riêng",
		r["total"] == cong_bo(n["total"]) and {k: chi_so(v) for k, v in r["rows"].items()}
		== {k: cong_bo(v) for k, v in n["rows"].items()}, r["total"])
	c("… tiền là int (đồng), hộp có phần lẻ là float 3 chữ số", all(type(r["total"][m]) is int
		for m in ("sales", "returns", "net")) and isinstance(r["total"]["qty"], (int, float)))


# ═══ D2. Làm tròn; dòng toàn 0; bản ghi cũ không có trong bảng chiều ═══════════
def phan_d2(w):
	print("\nD2. Làm tròn nửa xa số 0, net từ số chưa tròn, bỏ dòng toàn 0; dòng số trỏ ra ngoài bảng chiều (viết tay)")
	# 04/2021 có 30 ngày: cửa sổ 01 → 15 là đúng 1/2 → số lẻ ra x,5. Khách 1, 2: 'NPP …' (kênh npp); mã 1: MH01 (Tết).
	them = [
		# tên, tháng, khách, mã, bán ra, trả về, hộp, thùng
		("LS-TRON-1", "2021-04-01", "LSK-00001", "LSM-00001", 5, 0, "0.001", "0.003"),
		("LS-TRON-2", "2021-04-01", "LSK-00002", "LSM-00001", -5, 0, "-0.001", "0"),
		("LS-TRON-3", "2021-04-01", "LSK-00003", "LSM-00001", 4, 1, "2", "1"),
		# 02/2022, mùng 1 Tết = 01/02 (TET_CU): cửa sổ một ngày 01/02 của hàng Tết → bán ra × 1, trả về × 0
		("LS-TRON-4", "2022-02-01", "LSK-00001", "LSM-00001", 7, 2, "3", "0"),
		("LS-TRON-5", "2022-02-01", "LSK-00002", "LSM-00001", 0, 9, "0", "0"),
		# 06/2021: khách và mã KHÔNG có trong bảng chiều (bộ nạp không bao giờ ghi vậy) + khách trống
		("LS-TRON-6", "2021-06-01", "LSK-KHONG-CO", "LSM-KHONG-CO", 100, 10, "1", "0"),
		("LS-TRON-7", "2021-06-01", None, None, 1000, 0, "2", "0"),
		("LS-TRON-8", "2021-06-01", "LSK-00001", "LSM-00001", 10_000, 0, "3", "0"),
	]
	for ten, ky, kh, mh, ban, tra, hop, thung in them:
		insert(FACT, name=ten, period=ky, customer=kh, item=mh, sales=ban, returns=tra, qty=hop, cartons=thung)
	dat_deu("2021-04")  # để các tháng thêm là tháng số cũ, không phải số lẻ
	try:
		r = _ls.window("2021-04-01", "2021-04-15", by="customer")
		kh = w.keys["customers"]
		ten = {ma: k for k, ma in w.docnames["customers"].items()}
		k1, k2, k3 = (kh[ten[x]] for x in ("LSK-00001", "LSK-00002", "LSK-00003"))
		c("5 đ × 1/2 = 2,5 → 3 đ; −5 đ × 1/2 = −2,5 → −3 đ (nửa xa số 0, không phải làm tròn chẵn / cắt)",
			(r["rows"][k1]["sales"], r["rows"][k2]["sales"]) == (3, -3), r["rows"])
		c("hộp 0,001 × 1/2 = 0,0005 → 0,001; −0,001 → −0,001; thùng 0,003 × 1/2 = 0,0015 → 0,002",
			(r["rows"][k1]["qty"], r["rows"][k2]["qty"], r["rows"][k1]["cartons"]) == (0.001, -0.001, 0.002), r["rows"])
		c("bán 4 / trả 1 × 1/2 → bán 2, trả 1 (0,5), net 2 (tròn từ 1,5 — KHÔNG phải 2 − 1)",
			(r["rows"][k3]["sales"], r["rows"][k3]["returns"], r["rows"][k3]["net"]) == (2, 1, 2), r["rows"][k3])
		c("total tròn từ tổng CHƯA tròn: (5 − 5 + 4) / 2 = 2 bán, 0,5 → 1 trả, net 1,5 → 2; hộp 1",
			r["total"] == {"sales": 2, "returns": 1, "net": 2, "qty": 1, "cartons": 0.502} and r["q"] == "est",
			r["total"])
		r = _ls.window("2022-02-01", "2022-02-01", by="customer", kind="tet")
		c("hàng Tết, một ngày mùng 1: khách chỉ có trả về → cả bốn số 0 → KHÔNG có dòng; total trả về 0",
			set(r["rows"]) == {k1} and r["rows"][k1]["sales"] == 7 and r["rows"][k1]["returns"] == 0
			and r["total"]["sales"] == 7 and r["total"]["returns"] == 0 and r["q"] == "conv", r)
		r = _ls.window("2022-02-01", "2022-02-28", by="customer", kind="tet")
		c("… cả tháng: khách đó có dòng (trả về 9)", r["rows"][k2]["returns"] == 9 and r["rows"][k2]["sales"] == 0)

		# Ngoài bảng chiều: kênh 'khac', loại 'other', khoá riêng — có mặt đúng khi bộ lọc nhận 'khac' / 'other'
		def ban(**k):
			return _ls.window("2021-06-01", "2021-06-30", **k)["total"]["sales"]

		ks, ls_ = ("npp", "mt", "dulich", "showroom"), ("tet", "traditional")
		c("dòng trỏ ra ngoài bảng chiều: không lọc → có mặt; kênh khac → có mặt; bốn kênh kia → không (hai kiểu kênh)",
			[ban(), ban(channels="khac"), ban(channels=ks), ban(channels=("khac", "npp")), ban(channels=()),
				ban(channels="khac", channel_mode="current"), ban(channels=ks, channel_mode="current")]
			== [11_100, 1_100, 10_000, 11_100, 0, 1_100, 10_000], [ban(), ban(channels="khac"), ban(channels=ks)])
		c("… loại other → có mặt; tet / traditional → không",
			[ban(kind="other"), *(ban(kind=x) for x in ls_)] == [1_100, 10_000, 0])
		c("… lọc cả kênh lẫn loại", [ban(channels="khac", kind="other"), ban(channels="npp", kind="other"),
			ban(channels="khac", kind="tet"), ban(channels="npp", kind="tet")] == [1_100, 0, 0, 10_000])
		c("… by=customer / item / channel / kind / group: khoá 'ls:…', kênh khac, loại other, nhóm Khác",
			_ls.window("2021-06-01", "2021-06-30", by="customer")["rows"]["ls:LSK-KHONG-CO"]["sales"] == 100
			and _ls.window("2021-06-01", "2021-06-30", by="item")["rows"]["ls:LSM-KHONG-CO"]["sales"] == 100
			and {k: v["sales"] for k, v in _ls.window("2021-06-01", "2021-06-30", by="channel")["rows"].items()}
			== {"npp": 10_000, "khac": 1_100}
			and {k: v["sales"] for k, v in _ls.window("2021-06-01", "2021-06-30", by="kind")["rows"].items()}
			== {"tet": 10_000, "other": 1_100}
			and {k: v["sales"] for k, v in _ls.window("2021-06-01", "2021-06-30", by="group")["rows"].items()}
			== {"Hàng Tết": 10_000, "Khác": 1_100})
	finally:
		frappe.db.sql(f"DELETE FROM `tab{FACT}` WHERE name LIKE 'LS-TRON-%'")
		dat_deu(w.first)
	c("bỏ các dòng tạm → tháng đầu lại là 2023-01", min(k[0] for k in _ls.series()) == "2023-01")


# ═══ E. window vs naive_hist — cửa sổ ngẫu nhiên ═════════════════════════════
BYS = (None, "channel", "customer", "item", "kind", "group", "province", "period")
LOAI = (None, "tet", "traditional", "other")
KENH = (None, "npp", ("mt", "khac"), ())
CACH = ("old", "current")


def phan_e(w):
	print("\nE. window() = naive_hist (đếm từng ngày) trên cửa sổ ngẫu nhiên, mọi tổ hợp by × kind × channels × mode")
	rng = random.Random(20261027)
	goc = D(2022, 11, 1)
	span = (D(2026, 8, 31) - goc).days
	dai = (0, 1, 6, 13, 16, 27, 28, 30, 31, 45, 59, 90, 120, 200, 365, 400)
	sai = {b: [] for b in BYS}
	dem = {b: 0 for b in BYS}
	sai_q, sai_noi, so_cs = [], [], 0
	tu = len(frappe.db.queries)
	t0 = time.perf_counter()
	for by in BYS:
		for kind in LOAI:
			for kenh in KENH:
				for mode in CACH:
					for _lan in range(2):
						a = goc + rng.randrange(span) * NGAY
						b = a + (rng.choice(dai) if rng.random() < 0.8 else rng.randrange(500)) * NGAY
						if rng.random() < 0.04:
							b = a - 3 * NGAY
						tet = rng.choice((None, None, True, False))
						r = _ls.window(a, b, by=by, kind=kind, channels=kenh, channel_mode=mode, tet=tet)
						n = tran(w, a, b, kind=kind, by=by, channels=kenh, mode=mode, tet=tet)
						so_cs += 1
						dem[by] += 1
						goi = (str(a), str(b), by, kind, kenh, mode, tet)
						if r["total"] != cong_bo(n["total"]) or {k: chi_so(v) for k, v in r["rows"].items()} != {
								k: cong_bo(v) for k, v in n["rows"].items()}:
							sai[by].append((goi, r["total"], cong_bo(n["total"])))
						if by == "group" and [g for g, v in r["rows"].items() if v["linked"] is not (g not in NHOM_CHI_CU)]:
							sai_noi.append((goi, {g: v["linked"] for g, v in r["rows"].items()}))
						tet_that = (kind == "tet") if tet is None else tet
						if (r["used"], r["q"], r["est"]) != chat_luong(w, a, b, tet_that):
							sai_q.append((goi, (r["used"], r["q"], r["est"])))
	for by in BYS:
		c(f"by={by}: {dem[by]} cửa sổ — total và từng dòng = naive_hist (làm tròn nửa xa 0)", not sai[by],
			sai[by][:2])
	c(f"by=group: linked False đúng ở nhóm chỉ có ở hệ thống cũ ({', '.join(sorted(NHOM_CHI_CU))})", not sai_noi, sai_noi[:2])
	c(f"used / q / est = đếm tay trên cả {so_cs} cửa sổ", not sai_q, sai_q[:3])
	lech = [q for q in frappe.db.queries[tu:] if dau(q) != "select"]
	c(f"{so_cs} lần window(): chỉ câu SELECT ({len(frappe.db.queries) - tu} câu, "
		f"{time.perf_counter() - t0:.1f} s cả naive)", not lech, lech[:3])


# ═══ F. Mốc dời sớm / muộn; late ═══════════════════════════════════════════
def phan_f(w):
	print("\nF. Mốc dời sớm / muộn; tháng sau mốc chỉ ở late()")
	# Mốc 2026-04 (mặc định): đuôi 2026-05, 2026-06 (ls_fixture._DUOI, cộng tay)
	late = {"first": "2026-05", "last": "2026-06", "sales": 77_000_000, "returns": 24_600_000, "net": 52_400_000}
	c("late() = đuôi sau mốc 2026-04: bán ra 62 + 15 triệu, trả về 15,5 + 3,1 + 6 triệu", _ls.late() == late,
		_ls.late())
	c("late(channels='npp') = chỉ 'NPP Thử Nghiệm A': 31 + 9 triệu, trả 15,5 triệu", _ls.late(channels="npp") == {
		"first": "2026-05", "last": "2026-06", "sales": 40_000_000, "returns": 15_500_000, "net": 24_500_000})
	c("late(channels='dulich') = 'Lữ hành thử 01' 06/2026: 6 triệu", _ls.late(channels="dulich") == {
		"first": "2026-06", "last": "2026-06", "sales": 6_000_000, "returns": 0, "net": 6_000_000})
	c("late(channels='showroom') → None", _ls.late(channels="showroom") is None)
	c("cửa sổ 05 → 06/2026 (sau mốc) → rỗng: số sau mốc không vào window", _ls.window(
		"2026-05-01", "2026-06-30", by="customer") == RONG)
	s = _ls.series()
	c("series(): không tháng nào sau mốc", s and max(k[0] for k in s) == "2026-04", max(k[0] for k in s) if s else s)
	# Dời sớm: mốc 2025-12
	dat_moc(w, "2025-12")
	r = _ls.window("2025-10-01", "2026-03-31")
	c("mốc 2025-12: 01/10/2025 → 31/03/2026 chỉ còn 10, 11, 12/2025 = 13.800 triệu, exact (tháng sau mốc không ước "
		"tính)", r["total"]["sales"] == 3_100_000_000 + 4_500_000_000 + 6_200_000_000 and r["q"] == "exact"
		and r["est"] == [] and r["total"] == cong_bo(S.naive_hist(w, "2025-10-01", "2026-03-31")["total"]), r)
	c("… late() = 01 → 06/2026: 8.060 + 4.284 + 2.170 + 2.400 + 62 + 15 triệu", _ls.late() is not None
		and _ls.late()["first"] == "2026-01" and _ls.late()["last"] == "2026-06"
		and _ls.late()["sales"] == 16_991_000_000)
	s = _ls.series()
	c("… series(): tháng cuối 2025-12", max(k[0] for k in s) == "2025-12")
	r = _ls.window("2025-12-10", "2026-01-31", by="channel")
	n = S.naive_hist(w, "2025-12-10", "2026-01-31", by="channel")
	c("… 10/12/2025 → 31/01/2026 theo kênh = naive (chỉ phần 22/31 của tháng 12)",
		{k: chi_so(v) for k, v in r["rows"].items()} == {k: cong_bo(v) for k, v in n["rows"].items()}
		and r["est"] == [{"month": "2025-12", "days": 22, "of": 31}])
	# Dời muộn: mốc 2026-06 — đuôi vào số, late() hết
	dat_moc(w, "2026-06")
	r = _ls.window("2026-05-01", "2026-06-30")
	c("mốc 2026-06: 05 → 06/2026 = 77 triệu bán ra, 24,6 triệu trả về, exact; late() None",
		{m: r["total"][m] for m in ("sales", "returns", "net")} == {"sales": 77_000_000, "returns": 24_600_000,
			"net": 52_400_000} and r["q"] == "exact" and _ls.late() is None, r)
	r = _ls.window("2026-04-15", "2026-06-10", by="customer")
	n = S.naive_hist(w, "2026-04-15", "2026-06-10", by="customer")
	c("… 15/04 → 10/06/2026 theo khách = naive", {k: chi_so(v) for k, v in r["rows"].items()}
		== {k: cong_bo(v) for k, v in n["rows"].items()} and r["total"] == cong_bo(n["total"]))
	dat_moc(w, "2026-04")
	c("mốc về 2026-04: late() như cũ", _ls.late() == late)


# ═══ G. dims / labels ═══════════════════════════════════════════════════════
def kiem_dims(w, d, nhan) -> None:
	kh_sai, mh_sai = [], []
	ten_hang = {x["code"]: x["name"] for x in w.fixture["items"]}
	for ten, dn in w.docnames["customers"].items():
		x = d["customers"].get(dn)
		k = w.keys["customers"][ten]
		lk = not k.startswith("ls:")
		can = {"name": dn, "key": k, "customer_name": w.customer_name[k] if lk else ten, "linked": lk,
			"customer": k if lk else None, "old_group": w.old_group[ten], "old_channel": w.old_channel[ten],
			"channel": w.channel[ten], "province": w.province[ten]}
		if x != can:
			kh_sai.append((ten, x, can))
	for ma, dn in w.docnames["items"].items():
		x = d["items"].get(dn)
		k = w.keys["items"][ma]
		lk = not k.startswith("ls:")
		can = {"name": dn, "key": k, "item_code": k if lk else ma, "item_name": w.item_name[k] if lk else ten_hang[ma],
			"linked": lk, "item": k if lk else None, "kind": w.kind[ma], "placeholder": (not lk) and ma == "(không rõ)",
			"old_code": ma, "old_group": w.old_item_group[ma], "item_group": w.item_group[k] if lk else None,
			"boxes_per_carton": next(x["per_carton"] for x in w.fixture["items"] if x["code"] == ma)}
		if x != can:
			mh_sai.append((ma, x, can))
	c(f"{nhan}: {len(d['customers'])} khách cũ — khoá, tên, nối, kênh cũ / hiện tại, tỉnh = kỳ vọng viết tay",
		not kh_sai and len(d["customers"]) == 30, kh_sai[:2])
	c(f"{nhan}: {len(d['items'])} mã cũ — khoá, mã / tên hiển thị, loại, mã giả, nhóm = kỳ vọng viết tay",
		not mh_sai and len(d["items"]) == 16, mh_sai[:2])


def so_naive(w, a, b, **k) -> dict:
	n = tran(w, a, b, **k)
	return {"total": cong_bo(n["total"]), "rows": {x: cong_bo(v) for x, v in n["rows"].items()}}


def so_window(a, b, **k) -> dict:
	r = _ls.window(a, b, **k)
	return {"total": r["total"], "rows": {x: chi_so(v) for x, v in r["rows"].items()}}


def phan_g(w):
	print("\nG. dims() / labels(): nối / chưa nối / liên kết treo, kênh cũ / hiện tại, loại hàng, mã giả, tên song sinh")
	tu = len(frappe.db.queries)
	d = _ls.dims()
	cau = frappe.db.queries[tu:]
	cham = [q for q in cau if "tabBC Sales History" in q]
	c("dims(): đúng HAI câu đọc bảng chiều (một câu mỗi bảng, LEFT JOIN) + một câu MIN(period); chỉ SELECT",
		sum(f"`tab{KH}`" in q for q in cau) == 1 and sum(f"`tab{MH}`" in q for q in cau) == 1 and len(cham) == 3
		and all(dau(q) == "select" for q in cau), cham)
	kiem_dims(w, d, "dims()")
	c("viết tay: 'NPP Thử Nghiệm D' nhóm cũ NPP → old_channel npp, nay Co.op → channel mt",
		(d["customers"]["LSK-00004"]["old_channel"], d["customers"]["LSK-00004"]["channel"]) == ("npp", "mt"))
	c("viết tay: MH04 (nhóm cũ Tết, Item đang dùng thuộc truyền thống) → traditional; MH12 (cũ 'Sản phẩm', Item Tết) → "
		"tet; MH03 (chưa nối, 'Hàng TTết') → tet; MH13 ('Hộp') → other",
		[d["items"][f"LSM-000{i}"]["kind"] for i in ("04", "12", "03", "13")] == ["traditional", "tet", "tet", "other"])
	c("viết tay: mã giả '(không rõ)' = LSM-00016 → placeholder, khoá riêng",
		d["items"]["LSM-00016"]["placeholder"] is True and d["items"]["LSM-00016"]["key"] == "ls:LSM-00016")
	lab = _ls.labels("customer")
	c("labels('customer'): khoá → tên hiển thị, nối, kênh hiện tại", lab["NPP Thử Nghiệm D"] == {
		"customer_name": "NPP Thử Nghiệm D", "linked": True, "channel": "mt"} and lab["ls:LSK-00014"] == {
		"customer_name": "Siêu thị thử Tâm", "linked": False, "channel": "mt"} and len(lab) == 30)
	lab = _ls.labels("item")
	c("labels('item'): khoá → mã / tên hiển thị, loại, nối, mã giả", lab["MH08-DAC"] == {"item_code": "MH08-DAC",
		"item_name": "Bánh thử đặc biệt 350g", "kind": "traditional", "linked": True, "placeholder": False}
		and lab["ls:LSM-00016"]["placeholder"] is True and len(lab) == 16)

	# Liên kết treo: Customer / Item đích bị xoá → chưa nối (kênh cũ, loại theo nhóm cũ, khoá riêng)
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = 'NPP Thử Nghiệm D'")
	frappe.db.sql("DELETE FROM `tabItem` WHERE name = 'MH12'")
	cg, ig = w.customer_group.pop("NPP Thử Nghiệm D"), w.item_group.pop("MH12")
	w.derive()
	try:
		d = _ls.dims()
		kiem_dims(w, d, "liên kết treo (xoá Customer 'NPP Thử Nghiệm D', Item 'MH12')")
		c("… LSK-00004: khoá ls:LSK-00004, chưa nối, kênh = kênh cũ npp; LSM-00012: ls:LSM-00012, loại theo nhóm cũ "
			"'Sản phẩm' = other", (d["customers"]["LSK-00004"]["key"], d["customers"]["LSK-00004"]["linked"],
				d["customers"]["LSK-00004"]["channel"], d["items"]["LSM-00012"]["key"], d["items"]["LSM-00012"]["kind"])
			== ("ls:LSK-00004", False, "npp", "ls:LSM-00012", "other"))
		for by, mode in (("customer", "old"), ("channel", "current"), ("item", "old")):
			c(f"… window(by={by}, {mode}) 11/2025 → 02/2026 = naive", so_window("2025-11-01", "2026-02-10", by=by,
				channel_mode=mode) == so_naive(w, "2025-11-01", "2026-02-10", by=by, mode=mode))
		c("… window(kind=tet) không còn MH12", so_window("2025-11-01", "2026-02-10", kind="tet", by="item")
			== so_naive(w, "2025-11-01", "2026-02-10", kind="tet", by="item"))
		c("… window(by=group) năm TC 2025–26: số của MH12 về nhóm cũ 'Sản phẩm'", so_window("2025-05-01", "2026-04-30",
			by="group") == so_naive(w, "2025-05-01", "2026-04-30", by="group", chuyen={"MH12": "Sản phẩm"}))
	finally:
		insert("Customer", name="NPP Thử Nghiệm D", customer_name="NPP Thử Nghiệm D", customer_group=cg,
			territory="Việt Nam")
		insert("Item", name="MH12", item_code="MH12", item_name="Trà thử 50g", item_group=ig, stock_uom="Hộp")
		w.customer_group["NPP Thử Nghiệm D"], w.item_group["MH12"] = cg, ig
		w.derive()
	kiem_dims(w, _ls.dims(), "khôi phục")

	# Liên kết treo mà MariaDB vẫn JOIN được: xoá bản ghi đích rồi tạo bản ghi KHÁC chỉ khác dấu / hoa thường
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = 'Khách thử Lân'")
	frappe.db.sql("DELETE FROM `tabItem` WHERE name = 'MH05'")
	insert("Customer", name="Khách thử Lan", customer_name="Khách thử Lan", customer_group="NPP", territory="Việt Nam")
	insert("Item", name="mh05", item_code="mh05", item_name="Bánh thử khác", item_group="Hàng Tết", stock_uom="Hộp")
	cg, ig = w.customer_group.pop("Khách thử Lân"), w.item_group.pop("MH05")
	w.derive()
	try:
		noi = frappe.db.sql(f"SELECT c.name FROM `tab{KH}` k JOIN `tabCustomer` c ON c.name = k.customer "
			"WHERE k.name = 'LSK-00028'")
		c("(điều kiện thử) câu JOIN của MariaDB nối 'Khách thử Lân' sang khách mới 'Khách thử Lan'",
			[r[0] for r in noi] == ["Khách thử Lan"], noi)
		d = _ls.dims()
		kiem_dims(w, d, "xoá 'Khách thử Lân' / 'MH05' rồi tạo 'Khách thử Lan' / 'mh05'")
		c("… LSK-00028 vẫn là khách cũ CHƯA nối (khoá riêng, kênh cũ), LSM-00005 cũng vậy (loại theo nhóm cũ)",
			(d["customers"]["LSK-00028"]["key"], d["customers"]["LSK-00028"]["customer"],
				d["customers"]["LSK-00028"]["customer_name"], d["items"]["LSM-00005"]["key"],
				d["items"]["LSM-00005"]["kind"]) == ("ls:LSK-00028", None, "Khách thử Lân", "ls:LSM-00005",
				"traditional"), (d["customers"]["LSK-00028"], d["items"]["LSM-00005"]))
		for by in ("customer", "item", "channel", "group"):
			c(f"… window(by={by}, current) 10 → 12/2025 = naive; khách / mã mới không nhận số cũ", so_window(
				"2025-10-01", "2025-12-20", by=by, channel_mode="current") == so_naive(w, "2025-10-01", "2025-12-20",
				by=by, mode="current") and not {"Khách thử Lan", "mh05"} & set(_ls.window("2025-10-01", "2025-12-20",
				by=by)["rows"]))
		c("… labels() không có khoá của bản ghi mới", "Khách thử Lan" not in _ls.labels("customer")
			and "mh05" not in _ls.labels("item"))
	finally:
		frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = 'Khách thử Lan'")
		frappe.db.sql("DELETE FROM `tabItem` WHERE name = 'mh05'")
		k28 = next(k for k in F.SONG_KHACH if k["name"] == "Khách thử Lân")
		h05 = next(h for h in F.SONG_HANG if h["name"] == "MH05")
		insert("Customer", territory="Việt Nam", **k28)
		insert("Item", item_code="MH05", stock_uom="Hộp", **h05)
		w.customer_group["Khách thử Lân"], w.item_group["MH05"] = cg, ig
		w.derive()
	kiem_dims(w, _ls.dims(), "khôi phục (Lân, MH05)")

	# Mã giả '(không rõ)' được quản trị nối tay vào một Item: hết là mã giả, số gộp vào Item đó
	frappe.db.sql(f"UPDATE `tab{MH}` SET item = 'MH11', manual = 1 WHERE name = 'LSM-00016'")
	w.links["items"]["(không rõ)"] = "MH11"
	w.derive()
	try:
		x = _ls.dims()["items"]["LSM-00016"]
		c("'(không rõ)' nối tay vào MH11: khoá MH11, linked, KHÔNG còn placeholder (dims và labels)",
			(x["key"], x["linked"], x["placeholder"], x["old_code"]) == ("MH11", True, False, "(không rõ)")
			and _ls.labels("item")["MH11"]["placeholder"] is False and "ls:LSM-00016" not in _ls.labels("item"), x)
		c("… window(by=item) = naive (hộp của mã giả cộng vào MH11)", so_window("2025-01-01", "2026-04-30", by="item")
			== so_naive(w, "2025-01-01", "2026-04-30", by="item"))
	finally:
		frappe.db.sql(f"UPDATE `tab{MH}` SET item = NULL, manual = 0 WHERE name = 'LSM-00016'")
		w.links["items"]["(không rõ)"] = None
		w.derive()

	# Khách đang dùng đổi nhóm: kênh hiện tại đổi theo, kênh cũ giữ nguyên
	frappe.db.sql("UPDATE `tabCustomer` SET customer_group = 'Du lịch' WHERE name = 'NPP Thử Nghiệm A'")
	w.customer_group["NPP Thử Nghiệm A"] = "Du lịch"
	w.derive()
	try:
		d = _ls.dims()
		c("'NPP Thử Nghiệm A' chuyển sang nhóm 'Du lịch': channel dulich, old_channel vẫn npp",
			(d["customers"]["LSK-00001"]["channel"], d["customers"]["LSK-00001"]["old_channel"]) == ("dulich", "npp"))
		for mode in CACH:
			c(f"… window(by=channel, {mode}) 01/09/2025 → 20/01/2026 = naive", so_window(
				"2025-09-01", "2026-01-20", by="channel", channel_mode=mode) == so_naive(
				w, "2025-09-01", "2026-01-20", by="channel", mode=mode))
		r_cu = _ls.window("2025-10-01", "2025-10-31", channels="dulich")
		r_moi = _ls.window("2025-10-01", "2025-10-31", channels="dulich", channel_mode="current")
		a_ban = sum(x["sales"] for x in w.rows if x["month"] == "2025-10" and x["customer"] == "NPP Thử Nghiệm A")
		c("… lọc kênh dulich: 'current' = 'old' + phần của A (cộng tay)", a_ban > 0
			and r_moi["total"]["sales"] == r_cu["total"]["sales"] + a_ban)
	finally:
		frappe.db.sql("UPDATE `tabCustomer` SET customer_group = 'NPP' WHERE name = 'NPP Thử Nghiệm A'")
		w.customer_group["NPP Thử Nghiệm A"] = "NPP"
		w.derive()

	# Bản đồ loại hàng do quản trị đặt (ls_kind_map): chỉ áp cho mã CHƯA nối
	frappe.db.set_single_value("BC Settings", "ls_kind_map", '{"Hộp": "tet", "Hàng truyền thống": "other"}')
	w.kind_map = {"Hộp": "tet", "Hàng truyền thống": "other"}
	w.derive()
	try:
		d = _ls.dims()
		kiem_dims(w, d, "ls_kind_map {Hộp: tet, Hàng truyền thống: other}")
		c("… MH13 (chưa nối, 'Hộp') → tet; MH14 (chưa nối, truyền thống) → other; MH05 (đã nối) vẫn traditional",
			[d["items"][x]["kind"] for x in ("LSM-00013", "LSM-00014", "LSM-00005")] == ["tet", "other", "traditional"])
		for kind in ("tet", "traditional", "other"):
			c(f"… window(kind={kind}, by=item) 10/2025 → 03/2026 = naive", so_window(
				"2025-10-01", "2026-03-15", kind=kind, by="item") == so_naive(w, "2025-10-01", "2026-03-15", kind=kind,
				by="item"))
		c("… window(by=group): 'Hộp' giờ là loại Tết → nhóm Tết; 'Hàng truyền thống' đặt là loại khác → Khác, không về lại nhóm "
			"truyền thống theo tên", so_window("2025-10-01", "2026-03-15", by="group") == so_naive(w, "2025-10-01", "2026-03-15",
			by="group", chuyen={"MH13": "Hàng Tết", **dict.fromkeys(("MH10", "MH14", "MH15"), "Khác")}))
	finally:
		frappe.db.set_single_value("BC Settings", "ls_kind_map", "")
		w.kind_map = {}
		w.derive()

	# Nhóm cũ tên "KHÁC" mà ERPNext không có, hay có nhóm "Khác" chưa mã hàng nào: vẫn là "Khác" đang dùng, không phải nhóm cũ
	frappe.db.sql(f"UPDATE `tab{MH}` SET old_group = 'KHÁC' WHERE item_code = 'MH13'")
	try:
		ra = [_ls.window("2025-10-01", "2025-10-31", by="group")["rows"].get("Khác", {}).get("linked")]
		insert("Item Group", name="Khác", item_group_name="Khác")
		ra.append(_ls.window("2025-10-01", "2025-10-31", by="group")["rows"].get("Khác", {}).get("linked"))
		c("window(by=group): nhóm cũ 'KHÁC' → Khác, linked, dù ERPNext chưa có nhóm đó hay nhóm đó chưa có mã nào", ra == [True, True], ra)
	finally:
		frappe.db.sql("DELETE FROM `tabItem Group` WHERE name = 'Khác'")
		frappe.db.sql(f"UPDATE `tab{MH}` SET old_group = %s WHERE item_code = 'MH13'", (w.old_item_group["MH13"],))

	# Item đang dùng mang ĐÚNG mã của một mã cũ chưa nối (thêm sau khi nạp, không khớp lại): vẫn hai khoá riêng
	insert("Item", name="MH13", item_code="MH13", item_name="Hộp thử mới", item_group="Sản phẩm khác", stock_uom="Hộp")
	try:
		d = _ls.dims()
		r = _ls.window("2025-10-01", "2025-10-31", by="item")
		c("Item mới 'MH13' trùng mã cũ chưa nối MH13: LSM-00013 vẫn ls:LSM-00013, chưa nối; window không có khoá "
			"'MH13'", d["items"]["LSM-00013"]["key"] == "ls:LSM-00013" and not d["items"]["LSM-00013"]["linked"]
			and "ls:LSM-00013" in r["rows"] and "MH13" not in r["rows"]
			and r["rows"]["ls:LSM-00013"]["item_code"] == "MH13")
	finally:
		frappe.db.sql("DELETE FROM `tabItem` WHERE name = 'MH13'")
	# Hai khách cũ nối tay vào CÙNG một Customer → một khoá, gộp số
	frappe.db.sql(f"UPDATE `tab{KH}` SET customer = 'Khách thử Lân', manual = 1 WHERE name = 'LSK-00027'")
	w.links["customers"]["Khách thử Lan"] = "Khách thử Lân"
	w.derive()
	try:
		r = so_window("2025-10-01", "2025-11-20", by="customer")
		c("'Khách thử Lan' nối tay vào 'Khách thử Lân' → khoá chung, số cộng dồn = naive", "ls:LSK-00027" not in r["rows"]
			and r == so_naive(w, "2025-10-01", "2025-11-20", by="customer"))
		c("… labels('customer') có một khoá 'Khách thử Lân'", _ls.labels("customer")["Khách thử Lân"]["linked"] is True
			and "ls:LSK-00027" not in _ls.labels("customer"))
	finally:
		frappe.db.sql(f"UPDATE `tab{KH}` SET customer = NULL, manual = 0 WHERE name = 'LSK-00027'")
		w.links["customers"]["Khách thử Lan"] = None
		w.derive()


# ═══ G2. Nhóm khách cũ → kênh: tên gần đúng ═════════════════════════════════
def nhom_song(*nhom) -> None:
	"""Thêm Customer Group đang dùng (tên, nhóm cha) rồi xoá cache channel_map. Tên các nhóm này KHÔNG chứa từ khoá
	kênh nào: kênh của chúng lấy từ nhóm cha (channel_map dò lên cây)."""
	for i, (ten, cha) in enumerate(nhom):
		insert("Customer Group", name=ten, customer_group_name=ten, parent_customer_group=cha, lft=100 + 2 * i,
			rgt=101 + 2 * i, is_group=0)
	frappe.cache().store.clear()


def phan_g2(w):
	print("\nG2. Nhóm khách cũ → kênh: tên y hệt → n1 duy nhất → n2 duy nhất → từ khoá → gộp 'khac' (§4.2)")
	# Ba nhóm đang dùng, MariaDB coi là khác nhau (khác số dấu cách ở GIỮA tên — utf8mb4_unicode_ci bỏ qua hoa
	# thường / dấu nhưng không bỏ qua dấu cách giữa), Python thì: n1 / n2 như ghi bên cạnh.
	G1, G2, G3 = "Khách sỉ thử", "Khach  si thu", "Khách sỉ  thử"  # n1: G1 = G3 ≠ G2;  n2: cả ba bằng nhau
	them = []
	try:
		nhom_song((G1, "Nhà phân phối"))
		them.append(G1)
		kq = _ls.old_channels([G1, "KHÁCH SỈ THỬ", "  khách   sỉ\u00a0thử ", "Khach si thu", "KHACH SI THU",
			"Khách sỉ thứ", "Khách sỉ thử bắc", ""])
		c("một nhóm đang dùng 'Khách sỉ thử' (kênh npp nhờ nhóm cha): bản chỉ khác hoa thường / khoảng trắng (n1) và"
			" bản chỉ khác dấu (n2) đều ra npp; tên khác hẳn / rỗng → từ khoá → khac", kq == {G1: "npp",
			"KHÁCH SỈ THỬ": "npp", "  khách   sỉ\u00a0thử ": "npp", "Khach si thu": "npp", "KHACH SI THU": "npp",
			"Khách sỉ thứ": "npp", "Khách sỉ thử bắc": "khac", "": "khac"}, kq)
		# dims(): một khách cũ mang nhóm cũ chỉ khác hoa thường → kênh cũ theo nhóm đang dùng
		dn = w.docnames["customers"]["Khách thử Lan"]
		frappe.db.sql(f"UPDATE `tab{KH}` SET old_group = %s WHERE name = %s", ("KHÁCH SỈ THỬ", dn))
		try:
			x = _ls.dims()["customers"][dn]
			c("… dims(): khách cũ có nhóm cũ 'KHÁCH SỈ THỬ' → old_channel npp", (x["old_group"], x["old_channel"])
				== ("KHÁCH SỈ THỬ", "npp"), x)
		finally:
			frappe.db.sql(f"UPDATE `tab{KH}` SET old_group = %s WHERE name = %s", (w.old_group["Khách thử Lan"], dn))

		nhom_song((G2, "Showroom"))
		them.append(G2)
		kq = _ls.old_channels([G1, G2, "Khach si thu", "KHÁCH SỈ THỬ", "Khách si thử", "Khách sỉ thứ"])
		c("thêm 'Khach  si thu' (kênh showroom): tên y hệt thắng; 'Khach si thu' → n1 chỉ trùng nhóm mới → showroom;"
			" 'KHÁCH SỈ THỬ' → n1 chỉ trùng 'Khách sỉ thử' → npp; 'Khách si thử' / 'Khách sỉ thứ' → n1 không trùng ai,"
			" n2 trùng HAI nhóm → dò từ khoá (không có) → khac", kq == {G1: "npp", G2: "showroom", "Khach si thu":
			"showroom", "KHÁCH SỈ THỬ": "npp", "Khách si thử": "khac", "Khách sỉ thứ": "khac"}, kq)

		nhom_song((G3, "Du lịch"))
		them.append(G3)
		kq = _ls.old_channels([G1, G2, G3, "KHÁCH SỈ THỬ", "Khach si thu", "Khach si thu tour"])
		c("thêm 'Khách sỉ  thử' (kênh dulich): ba tên y hệt mỗi tên một kênh; 'KHÁCH SỈ THỬ' → n1 trùng HAI nhóm, n2"
			" trùng ba → từ khoá → khac; 'Khach si thu' vẫn n1 trùng đúng một nhóm → showroom; có từ khoá 'tour'"
			" → dulich",
			kq == {G1: "npp", G2: "showroom", G3: "dulich", "KHÁCH SỈ THỬ": "khac", "Khach si thu": "showroom",
				"Khach si thu tour": "dulich"}, kq)
	finally:
		for ten in them:
			frappe.db.sql("DELETE FROM `tabCustomer Group` WHERE name = %s", (ten,))
		frappe.cache().store.clear()
	kiem_dims(w, _ls.dims(), "sau khi xoá ba nhóm thêm")


# ═══ H. series ════════════════════════════════════════════════════════════════
def series_tay(w, by, kind, kenh, mode, group) -> dict:
	"""{(kỳ, khoá): số công bố} cộng tay từ dòng trần (cả tháng, không trọng số), tháng w.first → w.cutover."""
	bat_dau = int(w.settings.get("fy_start_month") or 5)
	kenh = None if kenh is None else ({kenh} if isinstance(kenh, str) else set(kenh))
	acc = {}
	for x in w.rows:
		t = x["month"]
		if not w.first <= t <= w.cutover:
			continue
		ten, ma = x["customer"], x["item"]
		if kind is not None and w.kind[ma] != kind:
			continue
		k_dong = w.old_channel[ten] if mode == "old" else w.channel[ten]
		if kenh is not None and k_dong not in kenh:
			continue
		khoa = {None: None, "channel": k_dong, "customer": w.keys["customers"][ten], "item": w.keys["items"][ma],
			"kind": w.kind[ma], "province": w.province[ten]}[by]
		ky = t if group == "month" else (int(t[:4]) if int(t[5:7]) >= bat_dau else int(t[:4]) - 1)
		v = acc.setdefault((ky, khoa), [0, 0, 0, 0])
		v[0] += x["sales"]
		v[1] += x["returns"]
		v[2] += x["qty"]
		v[3] += x["cartons"]
	return {k: {"sales": s, "returns": r, "net": s - r, "qty": q, "cartons": t} for k, (s, r, q, t) in acc.items()
		if any((s, r, q, t))}


def phan_h(w):
	print("\nH. series(): cả tháng, không trọng số, theo tháng / năm TC × một chiều")
	s, lech = chi_select(_ls.series, group="fy")
	c("series(group='fy') theo năm TC (từ tháng 5) = NAM_TC viết tay; năm 2026–27 (đuôi sau mốc) không có",
		{k[0]: v["sales"] for k, v in s.items()} == {y: x for y, x in F.NAM_TC.items() if y != 2026}
		and all(k[1] is None for k in s) and not lech, {k: v["sales"] for k, v in s.items()})
	tu = len(frappe.db.queries)
	_ls.series(by="customer", group="fy")
	cau = [str(q) for q in frappe.db.queries[tu:] if f"`tab{FACT}`" in str(q) and "SUM(" in str(q)]
	c("series(group='fy'): MỘT câu mỗi năm TC (2022 → 2025: 4 câu), không gom theo period", len(cau) == 4
		and not any(re.search(r"GROUP BY\s+period", q) for q in cau), cau[:1])
	c("… mọi câu gom đều kèm USE INDEX FOR GROUP BY () (không đọc cả chỉ mục customer rồi tra từng dòng)",
		all("USE INDEX FOR GROUP BY ()" in q for q in cau), cau[:1])
	tu = len(frappe.db.queries)
	_ls.series(by="kind", channels="npp")
	cau = [re.sub(r"\s+", " ", str(q)) for q in frappe.db.queries[tu:] if f"`tab{FACT}`" in str(q) and "SUM(" in str(q)]
	c("series(by=kind, channels=npp): MỘT câu, lọc khách trong WHERE bằng khoá chính, chỉ gom period + item",
		len(cau) == 1 and " AND customer IN " in cau[0] and cau[0].endswith("GROUP BY period, item"), cau)
	s = _ls.series()
	c("series() theo tháng: 2025-10 = THANG_TRON, tháng đầu 2023-01, tháng cuối 2026-04, bán ra = BAN_RA",
		chi_so(s[("2025-10", None)])["sales"] == 3_100_000_000 and min(k[0] for k in s) == "2023-01"
		and max(k[0] for k in s) == "2026-04" and all(v["sales"] == F.BAN_RA[k[0]] for k, v in s.items()))
	sai, so = [], 0
	for by in (None, "channel", "customer", "item", "kind", "province"):
		for group in ("month", "fy"):
			for kind in (None, "tet"):
				for kenh in (None, ("mt", "khac")):
					for mode in CACH:
						so += 1
						got = _ls.series(by=by, kind=kind, channels=kenh, channel_mode=mode, group=group)
						can = series_tay(w, by, kind, kenh, mode, group)
						if {k: chi_so(v) for k, v in got.items()} != can:
							sai.append((by, group, kind, kenh, mode))
	c(f"{so} tổ hợp by × group × kind × channels × mode = cộng tay từ dòng trần", not sai, sai[:3])
	dat_moc(w, "2025-12")
	try:
		got = _ls.series(by="customer", group="fy")
		c("mốc 2025-12: series(by=customer, fy) = cộng tay", got == series_tay(w, "customer", None, None, "old", "fy"))
	finally:
		dat_moc(w, "2026-04")


# ═══ I. closed ═══════════════════════════════════════════════════════════════
def phan_i():
	print("\nI. closed(): cặp các tháng đã trọn (§3.4)")

	def k(to, ref, nhan, n):
		return {"to": D(*to), "ref_to": D(*ref), "label": nhan, "months": n}

	CA = [
		("b trong tháng đầu của kỳ → không có cặp", ("2026-05-01", "2026-05-20", "2025-05-01"), None, None),
		("b là ngày cuối tháng 11 → hết T10", ("2026-05-01", "2026-11-30", "2025-05-01"), None,
			k((2026, 10, 31), (2025, 10, 31), "hết T10", 6)),
		("15/12/2026 → hết T11, 7 tháng", ("2026-05-01", "2026-12-15", "2025-05-01"), None,
			k((2026, 11, 30), (2025, 11, 30), "hết T11", 7)),
		("31/01/2027 (mùa Tết) → hết T12", ("2026-11-01", "2027-01-31", "2025-11-01"), None,
			k((2026, 12, 31), (2025, 12, 31), "hết T12", 2)),
		("01/02/2027 → hết T1", ("2026-11-01", "2027-02-01", "2025-11-01"), None,
			k((2027, 1, 31), (2026, 1, 31), "hết T1", 3)),
		("tháng 2 nhuận ở kỳ này: hết 29/02/2028, kỳ so 28/02/2027", ("2028-01-01", "2028-03-10", "2027-01-01"), None,
			k((2028, 2, 29), (2027, 2, 28), "hết T2", 2)),
		("tháng 2 nhuận ở kỳ so: hết 28/02/2025, kỳ so 29/02/2024", ("2024-11-01", "2025-03-05", "2023-11-01"), None,
			k((2025, 2, 28), (2024, 2, 29), "hết T2", 4)),
		("cap trước ngày cuối tháng (bảng Tết): ref_to = cap", ("2026-11-01", "2027-02-10", "2025-11-01"),
			"2026-01-15", k((2027, 1, 31), (2026, 1, 15), "hết T1", 3)),
		("cap sau ngày cuối tháng: không đổi", ("2026-11-01", "2027-02-10", "2025-11-01"), D(2026, 2, 17),
			k((2027, 1, 31), (2026, 1, 31), "hết T1", 3)),
		("a không phải ngày 1, chưa trọn tháng nào → None", ("2026-05-15", "2026-06-10", "2025-05-15"), None, None),
		("a ngày 15: chỉ đếm tháng trọn (06/2026)", ("2026-05-15", "2026-07-10", "2025-05-15"), None,
			k((2026, 6, 30), (2025, 6, 30), "hết T6", 1)),
		("ref_to < pa → None", ("2026-05-01", "2026-07-10", "2025-07-01"), None, None),
		("ngày kiểu date", (D(2026, 5, 1), D(2026, 12, 15), D(2025, 5, 1)), None,
			k((2026, 11, 30), (2025, 11, 30), "hết T11", 7)),
	]
	for nhan, (a, b, pa), cap, can in CA:
		got, lech = chi_select(_ls.closed, a, b, pa, cap)
		c(nhan, got == can and not lech and (got is None or all(type(got[x]) is D for x in ("to", "ref_to"))), got)


# ═══ I2. Số lẻ trước tháng hệ thống cũ bắt đầu bán đều ═══════════════════════
def phan_i2(w):
	"""w = thế giới có thêm ls_fixture.LE: 11/2009, 06/2021 (có trả về) và một dòng 9 tỷ ở 12/2022."""
	print("\nI2. Dòng ghi sai ngày trước 01/2023: không mở rộng khoảng số cũ, chỉ early() nói tới")
	tho = frappe.db.sql(f"SELECT MIN(period), MAX(period), COUNT(*) FROM `tab{FACT}`")[0]
	info = _ls.cfg()["info"]
	c("bảng số có dòng từ 11/2009, bộ nạp ghi regular_from = 2023-01 (= tính ngây thơ từ dòng trần)",
		(str(tho[0]), str(tho[1]), tho[2]) == ("2009-11-01", "2026-06-01", len(w.rows))
		and info["first"] == "2009-11" and info["regular_from"] == "2023-01" == w.first, (tho, info))
	c("dau_dung: số lớn hơn giữa tháng đầu có dòng và regular_from; thiếu → tháng đầu có dòng", [
		_ls.dau_dung("2009-11", x) for x in ({"regular_from": "2023-01"}, {"regular_from": "2008-01"},
			{"regular_from": None}, {}, None)] == ["2023-01", "2009-11", "2009-11", "2009-11", "2009-11"])
	c("parts(01/2009 → 31/01/2023) chỉ còn tháng 2023-01; cửa sổ hẳn trước đó → rỗng, không 'used'",
		so_phan(_ls.parts("2009-01-01", "2023-01-31")) == [("2023-01", 1, 31, 1, 1, "exact", None)]
		and all(_ls.window(a, b, by="customer") == RONG for a, b in (("2009-11-01", "2009-11-30"),
			("2022-12-01", "2022-12-31"), ("2009-01-01", "2022-12-31"))))
	r = _ls.window("2022-12-15", "2023-01-31")
	c("window(15/12/2022 → 31/01/2023) = đúng bán ra 01/2023, exact (không có tháng 12 ước tính)",
		r["total"]["sales"] == F.BAN_RA["2023-01"] and r["q"] == "exact" and r["est"] == [], r)
	s = _ls.series(group="fy")
	c("series(fy) = NAM_TC viết tay: năm 2022–23 không cộng 9 tỷ ghi sai, không có năm 2009, 2021",
		{k[0]: v["sales"] for k, v in s.items()} == {y: x for y, x in F.NAM_TC.items() if y != 2026},
		{k[0]: v["sales"] for k, v in s.items()})
	tong = {"first": "2009-11", "last": "2022-12", "sales": 9_005_000_000, "returns": 500_000, "net": 9_004_500_000}
	got, lech = chi_select(_ls.early)
	c("early() = cả ba dòng lẻ: 3 + 2 + 9.000 triệu bán ra, 0,5 triệu trả về", got == tong and not lech, (got, lech))
	c("early(channels='dulich') chỉ dòng 06/2021", _ls.early(channels="dulich") == {"first": "2021-06",
		"last": "2021-06", "sales": 2_000_000, "returns": 500_000, "net": 1_500_000}, _ls.early(channels="dulich"))
	c("early(channels=('npp', 'dulich')): 11/2009 → 06/2021", _ls.early(channels=("npp", "dulich")) == {
		"first": "2009-11", "last": "2021-06", "sales": 5_000_000, "returns": 500_000, "net": 4_500_000})
	c("early(channels='showroom'), early(channels=()) → None", _ls.early(channels="showroom") is None
		and _ls.early(channels=()) is None)
	c("late() không đổi", _ls.late() == {"first": "2026-05", "last": "2026-06", "sales": 77_000_000,
		"returns": 24_600_000, "net": 52_400_000}, _ls.late())
	rng = random.Random(20261223)
	goc, sai = D(2009, 10, 1), []
	for _lan in range(220):
		a = (goc if rng.random() < 0.4 else D(2022, 11, 1)) + rng.randrange(1_300) * NGAY
		b = a + rng.choice((0, 14, 30, 45, 200, 400, 5_000)) * NGAY
		by, kind, kenh = rng.choice(BYS), rng.choice(LOAI), rng.choice(KENH)
		r = _ls.window(a, b, by=by, kind=kind, channels=kenh)
		n = tran(w, a, b, kind=kind, by=by, channels=kenh)
		if (r["total"], {k: chi_so(v) for k, v in r["rows"].items()}, (r["used"], r["q"], r["est"])) != (
				cong_bo(n["total"]), {k: cong_bo(v) for k, v in n["rows"].items()}, chat_luong(w, a, b, kind == "tet")):
			sai.append((str(a), str(b), by, kind, kenh))
	c("220 cửa sổ ngẫu nhiên từ 10/2009: window() = naive_hist đếm từ 01/2023, kèm used / q / est", not sai, sai[:3])
	sai = [(by, g) for by in (None, "channel", "customer", "kind") for g in ("month", "fy")
		if _ls.series(by=by, group=g) != series_tay(w, by, None, None, "old", g)]
	c("series() mọi cách gom = cộng tay từ 01/2023", not sai, sai)

	# regular_from khác đi
	dau_cu = {}
	for m, dau, le in (("2023-01", "2023-01", True), ("2023-03", "2023-03", True), ("2008-01", "2009-11", False),
			(None, "2009-11", False), ("", "2009-11", False), ("2023-13", "2009-11", False), (202301, "2009-11", False),
			(["2023-01"], "2009-11", False)):
		dat_deu(m)
		dau_cu[repr(m)] = _ls.stamp()
		p, t, e = _ls.parts("2009-01-01", "2023-12-31"), sorted(k[0] for k in _ls.series()), _ls.early()
		c(f"regular_from {m!r} → số cũ từ {dau}, early() {'có' if le else 'None'}", p[0]["month"] == dau == t[0]
			and (e is not None) == le, (p[:1], t[:1], e))
	dat_deu("2023-03")
	c("… regular_from 2023-03: early() gồm cả 01, 02/2023", _ls.early() == {"first": "2009-11", "last": "2023-02",
		"sales": 9_005_000_000 + F.BAN_RA["2023-01"] + F.BAN_RA["2023-02"], **{m: 500_000 * (m == "returns") + sum(
			x[m] for x in w.rows if x["month"] in ("2023-01", "2023-02")) + 9_004_500_000 * (m == "net")
			for m in ("returns", "net")}}, _ls.early())
	c("stamp() đổi theo regular_from (cache không giữ số tính theo khoảng cũ)",
		len({dau_cu[k] for k in ("'2023-01'", "'2023-03'", "None")}) == 3, dau_cu)
	frappe.db.set_single_value("BC Settings", "ls_info", "")
	c("ls_info trống (số nạp từ trước khi có ô này) → như không có regular_from: từ 11/2009, early() None",
		_ls.parts("2009-01-01", "2023-12-31")[0]["month"] == "2009-11" and _ls.early() is None)


# ═══ J. Chưa dùng được → rỗng; tham số sai ═════════════════════════════════
def rong_het(nhan) -> None:
	"""Mọi hàm đọc trả kết quả rỗng, không ném lỗi, chỉ câu SELECT."""
	goi = [
		("window", lambda: _ls.window("2025-10-01", "2025-10-31", by="customer", kind="tet", channels="npp",
			channel_mode="current"), RONG),
		("window by=item", lambda: _ls.window("2023-01-01", "2026-12-31", by="item"), RONG),
		("window by=group", lambda: _ls.window("2023-01-01", "2026-12-31", by="group"), RONG),
		("parts", lambda: _ls.parts("2025-10-01", "2025-10-27", True), []),
		("series", lambda: _ls.series(by="customer", group="fy"), {}),
		("late", lambda: _ls.late(channels="npp"), None),
		("early", lambda: _ls.early(), None),
		("dims", _ls.dims, {"customers": {}, "items": {}}),
		("labels", lambda: _ls.labels("item"), {}),
	]
	sai = []
	for ten, fn, can in goi:
		try:
			kq, lech = chi_select(fn)
		except Exception as e:  # noqa: BLE001
			sai.append((ten, repr(e)))
			continue
		if kq != can or lech:
			sai.append((ten, kq, lech))
	c(f"{nhan}: window / parts / series / late / early / dims / labels đều rỗng, không lỗi, chỉ SELECT", not sai, sai[:2])


def phan_j(w):
	print("\nJ. Chưa có số cũ dùng được → kết quả rỗng; tham số sai → ValueError")
	c("norm_cutover: năm 0001 → 9998 (tháng sau mốc còn đọc được); 0000, 9999 → None", [_ls.norm_cutover(x) for x in (
		"0001-01", "2026-04", "9998-12", "9999-01", "9999-12", "0000-12")] == ["0001-01", "2026-04", "9998-12", None, None,
		None])
	dat_moc(w, "9998-12")
	c("mốc 9998-12 (hợp lệ, vô lý): late() None, series(fy) có số — không ném lỗi", _ls.late() is None
		and sum(v["sales"] for v in _ls.series(group="fy").values()) == sum(x["sales"] for x in w.rows))
	for x in ("2026-13", "2026-4", " 2026-04", "2026-04\n", "0000-04", "9999-12", "abcd-ef", ""):
		dat_moc(w, x)
		rong_het(f"mốc {x!r}")
	dat_moc(w, "2026-04")
	c("closed() không phụ thuộc số cũ (chỉ tính ngày)", _ls.closed("2026-05-01", "2026-12-15", "2025-05-01")["months"]
		== 7)
	thu = [
		("window(by='x')", lambda: _ls.window("2025-10-01", "2025-10-31", by="x")),
		("window(kind='x')", lambda: _ls.window("2025-10-01", "2025-10-31", kind="x")),
		("window(channel_mode='x')", lambda: _ls.window("2025-10-01", "2025-10-31", channel_mode="x")),
		("window(a=None)", lambda: _ls.window(None, "2025-10-31")),
		("parts('2025-13-01', …)", lambda: _ls.parts("2025-13-01", "2025-12-31")),
		("series(by='period')", lambda: _ls.series(by="period")),
		("series(by='group')", lambda: _ls.series(by="group")),
		("series(group='x')", lambda: _ls.series(group="x")),
		("labels('channel')", lambda: _ls.labels("channel")),
		("closed(a='x')", lambda: _ls.closed("x", "2025-12-31", "2024-01-01")),
	]
	for moc in ("2026-04", "bad"):
		dat_moc(w, moc)
		sai = []
		for ten, fn in thu:
			try:
				fn()
				sai.append(ten)
			except ValueError:
				pass
		c(f"tham số sai → ValueError (mốc {moc!r}): " + ", ".join(t for t, _f in thu), not sai, sai)
	dat_moc(w, "2026-04")
	# Thiếu field ls_* trong meta (chưa bench migrate) → ready() sai
	goc = frappe.get_meta

	class Meta:
		def __init__(self, m):
			self.m = m

		def has_field(self, f):
			return f != "ls_cutover" and self.m.has_field(f)

	frappe.get_meta = lambda dt, cached=True: Meta(goc(dt))
	try:
		rong_het("thiếu field ls_cutover trong meta")
	finally:
		frappe.get_meta = goc
	c("meta đủ lại → có số", _ls.window("2025-10-01", "2025-10-31")["total"]["sales"] == 3_100_000_000)
	# Chưa nạp gì: bảng số rỗng
	frappe.db.sql(f"DELETE FROM `tab{FACT}`")
	rong_het("bảng số rỗng (chưa nạp)")
	# Bảng bị xoá (trước bench migrate / sau khi gỡ)
	for dt in (FACT, KH, MH):
		drop_doctype(dt)
	rong_het("ba bảng BC Sales History* bị xoá")


# ═══ K. Cỡ thật (tiến trình con) ════════════════════════════════════════════
def phan_lon():
	print(f"K. Cỡ thật (DB {DB}): file giả 150 nghìn dòng, 1.800 khách, 240 mã, 101 tháng (01/2018 → 05/2026)")
	reset()
	bc_settings()
	for n, p, lo, hi in S.CAY_NHOM:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lo, rgt=hi,
			is_group=int(hi - lo > 1))
	big = F.lon()
	thu_muc = tempfile.mkdtemp(prefix="bc_ls_lon_")
	try:
		t0 = time.perf_counter()
		kq = ls_nap.load_file(F.ghi_html(big["raw"], thu_muc), cutover="2026-04")
		t_nap = time.perf_counter() - t0
	finally:
		shutil.rmtree(thu_muc, ignore_errors=True)
	c(f"nạp {kq['rows']:,} dòng qua lõi nạp ({t_nap:.1f} s), mốc 2026-04", kq["rows"] == big["totals"]["rows"]
		and kq["cutover"] == "2026-04")
	frappe.cache().store.clear()
	chi_muc = {r[2] for r in frappe.db.sql(f"SHOW INDEX FROM `tab{FACT}`")}
	c("bảng số có đúng chỉ mục như Frappe tạo: PRIMARY, creation, modified, period, customer, item", chi_muc == {
		"PRIMARY", "creation", "modified", "period", "customer", "item"}, chi_muc)
	t0 = time.perf_counter()
	r = _ls.window("2025-05-01", "2026-04-30", by="customer", kind="tet")
	t_w = time.perf_counter() - t0
	c(f"window(12 tháng, by=customer, kind=tet) < 2 s ({t_w:.3f} s, {len(r['rows'])} khách)", t_w < 2
		and r["used"] and r["q"] == "exact" and len(r["rows"]) > 100)
	t0 = time.perf_counter()
	d = _ls.dims()
	t_d = time.perf_counter() - t0
	c(f"dims() < 1 s ({t_d:.3f} s)", t_d < 1 and len(d["customers"]) == 1800 and len(d["items"]) == 240)
	t0 = time.perf_counter()
	s = _ls.series(by="customer", group="fy")
	t_s = time.perf_counter() - t0
	c(f"series(group=fy, by=customer) < 4 s ({t_s:.3f} s, {len(s):,} cặp)", t_s < 4 and len(s) > 1000)
	t0 = time.perf_counter()
	theo_kenh = {k: _ls.series(by="kind", channels=k) for k in ("npp", "mt", "dulich", "showroom", "khac")}
	t_k = (time.perf_counter() - t0) / 5
	c(f"series(by=kind) lọc một kênh < 1,5 s ({t_k:.3f} s mỗi kênh); cộng năm kênh = không lọc", t_k < 1.5
		and sum(v["sales"] for x in theo_kenh.values() for v in x.values()) == sum(v["sales"] for v in s.values()))
	sau = _ls.late() or {"sales": 0, "returns": 0}
	c("Σ series (tháng ≤ mốc) + late() = tổng bán ra / trả về lúc sinh file",
		sum(v["sales"] for v in s.values()) + sau["sales"] == big["totals"]["sales"]
		and sum(v["returns"] for v in s.values()) + sau["returns"] == big["totals"]["returns"])
	r = _ls.window("2018-01-01", "2026-04-30")
	c("window(01/2018 → 04/2026) + late() = tổng lúc sinh file", r["total"]["sales"] + sau["sales"]
		== big["totals"]["sales"] and r["q"] == "exact")


def chay_con() -> None:
	print(f"\nK. (tiến trình con, DB {DB_BIG})")
	p = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "lon"], env={**os.environ, "BC_TEST_DB": DB_BIG},
		capture_output=True, text=True, timeout=1800, cwd=os.path.dirname(os.path.abspath(__file__)))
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


# ═══ Chạy ═════════════════════════════════════════════════════════════════════
def chay(fn, *a):
	"""Một phần ném exception ngoài dự kiến → một dòng trượt kèm traceback, chạy tiếp phần sau."""
	try:
		fn(*a)
	except Exception:  # noqa: BLE001
		c(f"{fn.__name__} chạy hết", False, traceback.format_exc())


def chay_chinh():
	print(f"Dựng thế giới thử (ls_seed.world) trên DB {DB}")
	w = S.world()
	chay(phan_a)
	chay(phan_b, w)
	chay(phan_c, w)
	chay(phan_d, w)
	chay(phan_d2, w)
	chay(phan_e, w)
	chay(phan_f, w)
	chay(phan_g, w)
	chay(phan_g2, w)
	chay(phan_h, w)
	chay(phan_i)
	chay(phan_i2, S.world(live=False, them=F.LE))
	chay(phan_j, S.world())  # phá dữ liệu (xoá bảng) — để cuối
	chay_con()


if __name__ == "__main__":
	if sys.argv[1:] == ["lon"]:
		chay(phan_lon)
	else:
		chay_chinh()
	c.done()

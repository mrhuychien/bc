"""Bộ thử bc.api.ls — API tab "Lịch sử bán hàng" (get_overview, get_matrix) và số tham chiếu của màn Theo ngày
(get_month_ref) — đặc tả §5.4 (mọi số = số mới + số cũ, tháng theo tháng — §3.1).

DB riêng: <BC_TEST_DB> (mặc định bc_test_ls_bc), dựng bằng ls_seed.world() (thế giới thử chung). Phép đo tốc độ cỡ
thật (150 nghìn dòng số cũ + hoá đơn mới) chạy trong tiến trình con trên <BC_TEST_DB_BIG> (mặc định <BC_TEST_DB>_big).

Số kỳ vọng: tính lại từ dòng TRẦN bằng ls_seed.naive_hist / naive_live và các hàm nhỏ trong file này (khung tháng,
năm TC, mùa Tết, bảng theo khách / mã / tỉnh viết lại từ đặc tả), cộng các mốc viết tay của ls_fixture (NAM_TC,
THANG_TRON, BAN_RA, _TY_LE, đuôi sau mốc …) — KHÔNG gọi bc.api._ls hay hàm riêng của bc.api.ls để ra kỳ vọng. Luật "bán
đều" (tháng số cũ, tháng hệ thống mới bắt đầu) lấy từ bản viết lại ngây thơ ở ls_fixture (bat_dau_deu).
Không mạng.

Phần: A tĩnh (_guard dòng đầu, chữ ký, chỉ đọc) · B get_overview sáu ngày × sáu cách lọc kênh + mốc tay · C bất biến
(complete / running / partial / growth) · D get_matrix ba bảng · E get_month_ref · F tham số sai · G quyền + mảng ẩn ·
H hàng ẩn, hoá đơn 0 đồng · I cache (tham số / mốc / nạp lại / công tắc / ngày) · J site không có cột tỉnh · K thế giới
biến thể: K1 mốc 2026-05 ghép; K2 mốc 2026-02 có tháng hở; K3 chưa bật số cũ + Ngày Tết riêng; K4 không có hoá đơn mới;
K5 hoá đơn lùi ngày trước tháng số cũ đầu tiên; K6 năm TC từ tháng 1; K7 hoá đơn lẻ lùi ngày không lấp tháng hở, không
mở mùa Tết; K8 hoá đơn lẻ TRONG tháng hở và nhiều năm trước số cũ; K9 hở hai năm, mùa Tết từ tháng 10; K10 hoá đơn kiểu
lạ (khách chỉ có trả hàng, nửa đồng, không nhóm khách, nửa hộp); K11 khách, mã đổi tên trên hệ thống mới; K12 dòng số cũ
ghi sai ngày trước tháng hệ thống cũ bán đều; K13 hoá đơn to, tháng chạy thử của hệ thống mới trước mốc; K14 hệ thống mới
vừa chạy một tháng · L chưa có số cũ dùng được (mốc sai, thiếu field, bảng rỗng, bảng bị xoá) · M soát mọi payload (JSON
thuần, tên khoá, tên khách) · N cỡ thật (tiến trình con).

Chạy: BC_TEST_DB=bc_test_ls_bc BC_TEST_DB_BIG=bc_test_ls_q_big python3 -B test_ls_bc.py
"""
import ast
import copy
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from decimal import Decimal
from fractions import Fraction

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_bc")  # DB riêng; phần cỡ thật dùng <DB>_big

import ls_seed as S  # noqa: E402  (nạp seed: sys.path, bỏ qua khi không có MariaDB)
from seed import Check, bc_settings, drop_column, drop_doctype, insert, reset  # noqa: E402

import frappe  # noqa: E402  (giả)
import frappe.utils  # noqa: E402
import ls_fixture as F  # noqa: E402
from paths import BC_ROOT, DB  # noqa: E402

from bc.api import kd, ls, ls_nap, sections  # noqa: E402

DB_BIG = os.environ.get("BC_TEST_DB_BIG") or DB + "_big"
D = datetime.date
KENH = ("npp", "mt", "dulich", "showroom", "khac")
LOAI = ("tet", "traditional", "other")
NHAN_LOAI = {"tet": "Hàng Tết", "traditional": "Truyền thống", "other": "Khác"}
VIEWER, ADMIN, LA = "viewer@example.com", "Administrator", "nguoi-la@example.com"
XA_XUA, XA_SAU = D(2000, 1, 1), D(2100, 12, 31)
TC_TU, MUA_TU = 5, 11  # tháng đầu năm TC, tháng đầu mùa Tết (seed.bc_settings)
# Mùng 1 Tết (âm lịch Việt Nam, lịch công khai) cho năm BC Settings không khai — viết tay
TET_TAY = {2022: D(2022, 2, 1), 2023: D(2023, 1, 22), 2024: D(2024, 2, 10), 2025: D(2025, 1, 29),
	2026: D(2026, 2, 17), 2027: D(2027, 2, 6), 2028: D(2028, 1, 26)}
NGAY_THU = (D(2026, 10, 27), D(2026, 10, 31), D(2026, 12, 15), D(2027, 2, 10), D(2027, 3, 5), D(2027, 5, 10))
R, HOP = S.round_half, S.round_boxes
c = Check()


# ═══ Tiện ích (độc lập với bc.api.ls / bc.api._ls) ═══════════════════════════
def thang(d) -> str:
	return f"{d.year:04d}-{d.month:02d}"


def sau(m: str, n: int = 1) -> str:
	k = int(m[:4]) * 12 + int(m[5:7]) - 1 + n
	return f"{k // 12:04d}-{k % 12 + 1:02d}"


def thang_ds(a: str, b: str) -> list:
	ra = []
	while a <= b:
		ra.append(a)
		a = sau(a)
	return ra


def dau_thang(m: str) -> D:
	return D(int(m[:4]), int(m[5:7]), 1)


def cuoi_thang(m: str) -> D:
	return dau_thang(sau(m)) - datetime.timedelta(days=1)


def nam_tc(m: str) -> int:
	return int(m[:4]) if int(m[5:7]) >= TC_TU else int(m[:4]) - 1


def bien_nam(fy: int) -> tuple:
	dau = f"{fy:04d}-{TC_TU:02d}"
	return dau_thang(dau), cuoi_thang(sau(dau, 11))


def nhan_nam(fy: int) -> str:
	return str(fy) if TC_TU == 1 else f"{fy}–{(fy + 1) % 100:02d}"


def ty_le(a, b):
	"""Trả về / Bán ra (%) một chữ số — None khi Bán ra = 0 (như mọi báo cáo bc)."""
	return round(float(a) / float(b) * 100, 1) if b else None


def tang(cur, prev):
	"""Tăng trưởng (%) một chữ số — None khi kỳ trước = 0."""
	return round((float(cur) - float(prev)) / float(prev) * 100, 1) if prev else None


def ngay_tet(w, nam: int):
	"""Thứ tự tra của đặc tả: BC Settings › Ngày Tết (w.tet) → bảng dựng sẵn (ở đây: lịch viết tay)."""
	return w.tet.get(nam) or TET_TAY.get(nam)


def luc_nap():
	"""ls_info.at đang lưu (BC Settings) — giờ nạp số cũ."""
	r = frappe.db.sql("SELECT value FROM `tabSingles` WHERE doctype = 'BC Settings' AND field = 'ls_info'")
	return json.loads(r[0][0]).get("at") if r and r[0][0] else None


def dau(sql) -> str:
	return (str(sql).lstrip(" \t\n(").split(None, 1) or [""])[0].lower()


_GOI = []  # mọi payload đã nhận — soát JSON / tên khoá / tên khách ở phần M
_LA = []  # câu SQL không phải SELECT, hay có đọc đồng hồ của DB
_DONG_HO = re.compile(r"\b(CURDATE|CURRENT_DATE|CURRENT_TIMESTAMP|NOW|SYSDATE|UTC_DATE|UTC_TIMESTAMP)\b", re.I)


def goi(fn, *a, **k):
	"""fn(*a, **k) của bc.api.ls; ghi lại payload và mọi câu SQL lạ (không phải SELECT / đọc đồng hồ DB)."""
	tu = len(frappe.db.queries)
	p = fn(*a, **k)
	for q in frappe.db.queries[tu:]:
		if dau(q) != "select" or _DONG_HO.search(str(q)):
			_LA.append((fn.__name__, str(q)[:300]))
	_GOI.append(p)
	return p


def bo(p) -> dict:
	"""Payload bỏ hai khoá run_cached thêm vào meta (cached, generated_at) — để so với kỳ vọng."""
	q = dict(p)
	q["meta"] = {k: v for k, v in p["meta"].items() if k not in ("cached", "generated_at")}
	return q


def lech(a, b, duong="$"):
	"""Chỗ khác đầu tiên giữa hai cây (kiểu phải y hệt: int ≠ float ≠ Decimal ≠ bool); None khi bằng nhau."""
	if isinstance(a, dict) and isinstance(b, dict):
		for k in sorted(set(a) | set(b), key=str):
			if k not in a:
				return f"{duong}.{k}: thiếu (kỳ vọng {b[k]!r})"
			if k not in b:
				return f"{duong}.{k}: thừa ({a[k]!r})"
			x = lech(a[k], b[k], f"{duong}.{k}")
			if x:
				return x
		return None
	if isinstance(a, list) and isinstance(b, list):
		if len(a) != len(b):
			return f"{duong}: dài {len(a)}, kỳ vọng {len(b)} — {a!r:.300} / {b!r:.300}"
		for i, (x, y) in enumerate(zip(a, b)):
			z = lech(x, y, f"{duong}[{i}]")
			if z:
				return z
		return None
	if type(a) is not type(b) or a != b:
		return f"{duong}: {a!r} ({type(a).__name__}), kỳ vọng {b!r} ({type(b).__name__})"
	return None


def so(nhan, thuc, kv) -> None:
	x = lech(bo(thuc), kv)
	c(nhan, x is None, x)


def so_nhieu(nhan, cap) -> None:
	"""Một dòng kiểm cho nhiều cặp (nhãn con, payload, kỳ vọng): báo cặp lệch đầu tiên."""
	sai = []
	for ten, thuc, kv in cap:
		x = lech(bo(thuc), kv)
		if x:
			sai.append(f"{ten}: {x}")
	c(nhan, not sai, sai[:2])


def loi(fn, *a, **k):
	"""Exception fn ném ra (None nếu không ném)."""
	try:
		fn(*a, **k)
	except Exception as e:  # noqa: BLE001
		return e
	return None


# ─── Nhớ kết quả ngây thơ (số cũ không đổi theo "hôm nay"; quen() khi thế giới đổi) ─────────────────────────────
_NHO = {}


def quen() -> None:
	_NHO.clear()


def nh(w, a, b, **k):
	khoa = ("h", a, b, tuple(sorted(k.items())))
	if khoa not in _NHO:
		_NHO[khoa] = S.naive_hist(w, a, b, **k)
	return _NHO[khoa]


def nl(w, a, b, **k):
	khoa = ("l", a, b, tuple(sorted(k.items())))
	if khoa not in _NHO:
		_NHO[khoa] = S.naive_live(w, a, b, **k)
	return _NHO[khoa]


# ═══ Kỳ vọng — viết lại từ đặc tả §5.4 ═══════════════════════════════════════
def khung(w, hom_nay: D) -> dict:
	"""Khung tháng / năm TC (không phụ thuộc kênh):
	- tháng số cũ: w.first (tháng hệ thống cũ bắt đầu bán đều) → w.cutover (mọi tháng, kể cả tháng không có dòng);
	- tháng hệ thống mới đủ số: từ max(tháng nó bắt đầu bán đều, tháng sau mốc) đến tháng đang chạy; bán đều xét bán ra và
	  số hoá đơn bán (không tính hoá đơn trả) của từng tháng ≤ hôm nay;
	- tháng hở (gap): sau mốc mà chưa đủ số; tháng liệt kê = tháng đủ số + tháng có hoá đơn lẻ thuộc năm TC đã có tháng
	  đủ số;
	- năm TC complete: đã hết, cả 12 tháng đủ số; running: chứa hôm nay."""
	cu = thang_ds(w.first, w.cutover)
	song = {thang(x["date"]) for x in w.live if x["date"] <= hom_nay}
	ban = nl(w, XA_XUA, hom_nay, by="period")["rows"]
	hd = {m: {x["invoice"] for x in w.live if thang(x["date"]) == m and x["date"] <= hom_nay and not x["is_return"]}
		for m in song}
	moi_dau = F.bat_dau_deu({m: ban[m]["sales"] for m in song}, {m: len(hd[m]) for m in song}, moi=True)
	chay_t = thang(hom_nay)
	phu = set(cu) | set(thang_ds(max(moi_dau, sau(w.cutover)), chay_t) if moi_dau else [])
	co_nam = sorted({nam_tc(m) for m in phu})
	nam = []
	for fy in co_nam:
		a, b = bien_nam(fy)
		nam.append({"fy": fy, "label": nhan_nam(fy), "start": a.isoformat(), "end": b.isoformat(),
			"complete": b < hom_nay and set(thang_ds(thang(a), thang(b))) <= phu, "running": a <= hom_nay <= b})
	return {"cu": cu, "song": song, "phu": phu, "gap": sorted(set(thang_ds(sau(w.cutover), chay_t)) - phu),
		"months": sorted(phu | {m for m in song if nam_tc(m) in co_nam}), "running": chay_t, "years": nam}


def duoi(w, kenh):
	"""meta.late: số cũ SAU mốc."""
	return _ngoai(w, kenh, lambda t: t > w.cutover)


def som(w, kenh):
	"""meta.early: số cũ TRƯỚC tháng hệ thống cũ bắt đầu bán đều."""
	return _ngoai(w, kenh, lambda t: t < w.first)


def _ngoai(w, kenh, dk):
	"""Tổng các dòng trần có tháng thoả dk, lọc kênh của nhóm khách cũ; không dòng nào → None."""
	th, s, r = [], 0, 0
	for x in w.rows:
		if dk(x["month"]) and (kenh is None or w.old_channel[x["customer"]] == kenh):
			th.append(x["month"])
			s += x["sales"]
			r += x["returns"]
	if not th:
		return None
	return {"first": min(th), "last": max(th), "sales": s, "returns": r, "net": s - r}


def rong_tq(kenh, hom_nay: D) -> dict:
	return {"meta": {"available": False, "cutover": None, "gap": [], "first": None, "last": None,
		"fy_start_month": TC_TU, "season_start_month": MUA_TU, "channel": kenh, "today": hom_nay.isoformat(),
		"imported_at": None, "early": None, "late": None}, "years": [], "months": [], "kinds": [], "seasons": []}


def rong_mt(dim, kenh) -> dict:
	return {"meta": {"available": False, "cutover": None, "dim": dim, "channel": kenh, "years": []}, "rows": []}


def rong_ref(nam, th, kenh) -> dict:
	return {"meta": {"available": False, "year": nam, "month": th, "channel": kenh, "cutover": None},
		"ly": None, "this": None}


def _hai(a, b, f) -> int:
	"""Tiền tròn đồng của số cũ a + số mới b (mỗi phần làm tròn riêng — như số công bố của từng hệ thống)."""
	return (R(a[f]) if a else 0) + (R(b[f]) if b else 0)


def kv_tq(w, hom_nay: D, kenh=None) -> dict:
	"""Payload get_overview kỳ vọng (không có meta.cached / generated_at)."""
	if not w.history_ok():
		return rong_tq(kenh, hom_nay)
	k = khung(w, hom_nay)
	cu = set(k["cu"])
	h_t = nh(w, XA_XUA, XA_SAU, by="period", channels=kenh)["rows"]  # tháng → số cũ (cả tháng)
	l_t = nl(w, XA_XUA, hom_nay, by="period", channels=kenh)["rows"]  # tháng → số mới đến hôm nay
	months = []
	for m in k["months"]:
		s, r = _hai(h_t.get(m), l_t.get(m), "sales"), _hai(h_t.get(m), l_t.get(m), "returns")
		months.append({"period": m, "fy": nam_tc(m), "fy_month": (int(m[5:7]) - TC_TU) % 12 + 1, "sales": s,
			"returns": r, "net": s - r, "source": "moi" if m not in cu else ("ghep" if m in k["song"] else "cu"),
			"partial": m == k["running"]})
	years, truoc = [], None
	for y in k["years"]:
		fy = y["fy"]
		s = sum(x["sales"] for x in months if x["fy"] == fy)
		r = sum(x["returns"] for x in months if x["fy"] == fy)
		row = dict(y, sales=s, returns=r, net=s - r, return_rate=ty_le(r, s), growth_pct=None, by_channel=None)
		if truoc and truoc["fy"] == fy - 1 and truoc["complete"] and row["complete"]:
			row["growth_pct"] = tang(s, truoc["sales"])
		if kenh is None:
			a, b = bien_nam(fy)
			hk = nh(w, a, b, by="channel")["rows"]
			lk = nl(w, a, min(b, hom_nay), by="channel")["rows"]
			row["by_channel"] = {ch: _hai(hk.get(ch), lk.get(ch), "sales") for ch in KENH}
		years.append(row)
		truoc = row
	kinds, theo_loai = [], {}
	for loai in LOAI:
		hk = nh(w, XA_XUA, XA_SAU, by="period", kind=loai, channels=kenh)["rows"]
		lk = nl(w, XA_XUA, hom_nay, by="period", kind=loai, channels=kenh)["rows"]
		theo_loai[loai] = (hk, lk)
		row = {"key": loai, "label": NHAN_LOAI[loai], "sales": [], "returns": [], "net": [], "qty": []}
		for y in k["years"]:
			hm = [v for m, v in hk.items() if nam_tc(m) == y["fy"]]
			lm = [v for m, v in lk.items() if nam_tc(m) == y["fy"]]
			# số cũ: từng tháng đã tròn; số mới: tròn một lần cho cả năm
			s = sum(R(v["sales"]) for v in hm) + R(sum((v["sales"] for v in lm), Fraction(0)))
			r = sum(R(v["returns"]) for v in hm) + R(sum((v["returns"] for v in lm), Fraction(0)))
			row["sales"].append(s)
			row["returns"].append(r)
			row["net"].append(s - r)
			row["qty"].append(HOP(sum((v["qty"] for v in hm + lm), Fraction(0))))
		kinds.append(row)
	return {"meta": {"available": True, "cutover": w.cutover, "gap": k["gap"], "first": min(k["phu"]),
		"last": max(k["phu"]), "fy_start_month": TC_TU, "season_start_month": MUA_TU, "channel": kenh,
		"today": hom_nay.isoformat(), "imported_at": luc_nap(), "early": som(w, kenh), "late": duoi(w, kenh)},
		"years": years, "months": months, "kinds": kinds, "seasons": kv_mua(w, k, theo_loai["tet"], hom_nay)}


def kv_mua(w, k: dict, tet: tuple, hom_nay: D) -> list:
	"""seasons kỳ vọng: mùa Tết năm Y = tháng MUA_TU năm Y−1 → tháng có mùng 1 Tết năm Y (chỉ hàng Tết), chỉ mùa có tháng
	đủ số; months = các tháng của mùa có trong khung; returns = Trả về hàng Tết 12 tháng từ tháng đầu mùa, tháng nào
	trong đó đã tới mà không đủ số thì nằm trong returns_gap (có thì không có tỷ lệ trả); complete = tháng Tết đã hết
	và mọi tháng của mùa đều đủ số; growth chỉ giữa hai mùa complete liền nhau."""
	hk, lk = tet

	def mot(m: str) -> tuple:
		return _hai(hk.get(m), lk.get(m), "sales"), _hai(hk.get(m), lk.get(m), "returns")

	liet_ke = set(k["months"])
	ra, truoc = [], None
	for nam in range(int(k["months"][0][:4]), int(k["months"][-1][:4]) + 2):
		td = ngay_tet(w, nam)
		if td is None:
			continue
		dau_m, cuoi_m = f"{nam - 1:04d}-{MUA_TU:02d}", thang(td)
		trong = thang_ds(dau_m, cuoi_m)
		if not set(trong) & k["phu"]:
			continue
		cum, ds = 0, []
		for m in (x for x in trong if x in liet_ke):
			cum += mot(m)[0]
			ds.append({"period": m, "sales": mot(m)[0], "cum": cum})
		tra = sum(mot(m)[1] for m in thang_ds(dau_m, sau(dau_m, 11)))
		thieu = sorted(set(thang_ds(dau_m, min(sau(dau_m, 11), k["running"]))) - k["phu"])
		xong = cuoi_thang(cuoi_m) < hom_nay and set(trong) <= k["phu"]
		row = {"tet_year": nam, "tet_date": td.isoformat(), "months": ds, "sales": cum, "returns": tra,
			"return_rate": None if thieu else ty_le(tra, cum), "returns_gap": thieu, "growth_pct": None,
			"complete": xong, "running": dau_m <= k["running"] <= cuoi_m}
		if truoc and truoc["tet_year"] == nam - 1 and truoc["complete"] and xong:
			row["growth_pct"] = tang(cum, truoc["sales"])
		ra.append(row)
		truoc = row
	return ra


def kv_mt(w, dim: str, hom_nay: D, kenh=None, an=frozenset()) -> dict:
	"""Payload get_matrix kỳ vọng. an = mã hàng đang ẩn (BC Settings › hàng ẩn)."""
	if not w.history_ok():
		return rong_mt(dim, kenh)
	k = khung(w, hom_nay)
	nam = [y["fy"] for y in k["years"]]
	by = {"khach": "customer", "hang": "item", "tinh": "province"}[dim]
	loc = None if dim == "khach" else kenh  # bảng khách: lọc theo kênh HIỆN TẠI, giữ cả dòng (lọc ở dưới)
	cu, moi = {}, {}
	for fy in nam:
		a, b = bien_nam(fy)
		for khoa, v in nh(w, a, b, by=by, channels=loc)["rows"].items():
			cu.setdefault(khoa, {})[fy] = v
		if a <= hom_nay:
			for khoa, v in nl(w, a, min(b, hom_nay), by=by, channels=loc)["rows"].items():
				moi.setdefault(khoa, {})[fy] = v

	def mang(khoa, f) -> list:
		return [_hai(cu.get(khoa, {}).get(fy), moi.get(khoa, {}).get(fy), f) for fy in nam]

	def hop(khoa) -> list:
		return [HOP(sum((x[fy]["qty"] for x in (cu.get(khoa, {}), moi.get(khoa, {})) if fy in x), Fraction(0)))
			for fy in nam]

	ten_kh = {kk: ten for ten, kk in w.keys["customers"].items() if kk.startswith("ls:")}
	ma_cu = {kk: ma for ma, kk in w.keys["items"].items() if kk.startswith("ls:")}
	ten_hang_cu = {x["code"]: x["name"] for x in w.fixture["items"]}
	rows = []
	for khoa in set(cu) | set(moi):
		ban, tra = mang(khoa, "sales"), mang(khoa, "returns")
		thuc = [s - r for s, r in zip(ban, tra)]
		if dim == "khach":
			if khoa in ten_kh:
				row = {"customer_id": khoa, "customer": ten_kh[khoa], "channel": w.channel[ten_kh[khoa]],
					"old_only": True}
			else:
				row = {"customer_id": khoa, "customer": w.customer_name[khoa],
					"channel": S.KENH_NHOM.get(w.customer_group[khoa], "khac"), "old_only": False}
			if (kenh is not None and row["channel"] != kenh) or not (any(ban) or any(thuc)):
				continue
			row.update(sales=ban, net=thuc)
		elif dim == "hang":
			if khoa in ma_cu:
				ma = ma_cu[khoa]
				if ma == "(không rõ)":  # mã giả: không bao giờ có dòng
					continue
				row = {"item_code": ma, "item_name": ten_hang_cu[ma], "kind": w.kind[ma], "old_only": True}
			else:
				if khoa in an:
					continue
				row = {"item_code": khoa, "item_name": w.item_name[khoa], "kind": w.live_kind(w.item_group[khoa]),
					"old_only": False}
			q = hop(khoa)
			if not (any(ban) or any(thuc) or any(q)):
				continue
			row.update(qty=q, sales=ban, net=thuc)
		else:
			if not (any(ban) or any(thuc)):
				continue
			row = {"province": khoa, "sales": ban, "net": thuc}
		rows.append(row)
	if dim == "khach":
		rows.sort(key=lambda x: (-sum(x["sales"]), x["customer_id"]))
	elif dim == "hang":
		rows.sort(key=lambda x: (-sum(x["sales"]), x["old_only"], x["item_code"]))
	else:
		rows.sort(key=lambda x: (-sum(x["sales"]), x["province"]))
	return {"meta": {"available": True, "cutover": w.cutover, "dim": dim, "channel": kenh,
		"years": [{"fy": y["fy"], "label": y["label"], "complete": y["complete"], "running": y["running"]}
			for y in k["years"]]}, "rows": rows}


def kv_ref(w, nam: int, th: int, kenh, hom_nay: D) -> dict:
	"""Payload get_month_ref kỳ vọng: số của CẢ tháng (số cũ + số mới đến hôm nay) khi tháng ≤ mốc và số cũ phủ; có ly mà
	tháng đang xem là tháng hở (khung()["gap"]) → meta.gap = True; số nào gồm cả hoá đơn mới → mixed = True."""
	co = bool(w.published and w.history_ok())
	if not co:
		return rong_ref(nam, th, kenh)

	def mot(t: str):
		if t > w.cutover or t < w.first:
			return None
		a, b = dau_thang(t), cuoi_thang(t)
		h = nh(w, a, b, channels=kenh)["total"]
		l_ = nl(w, a, min(b, hom_nay), channels=kenh)["total"] if a <= hom_nay else None
		s, r = _hai(h, l_, "sales"), _hai(h, l_, "returns")
		return {"sales": s, "returns": r, "net": s - r,
			**({"mixed": True} if l_ and (l_["sales"] or l_["returns"]) else {})}

	t = f"{nam:04d}-{th:02d}"
	this, ly = mot(t), mot(f"{nam - 1:04d}-{th:02d}")
	ho = {"gap": True} if ly is not None and t in khung(w, hom_nay)["gap"] else {}
	return {"meta": {"available": True, "year": nam, "month": th, "channel": kenh, "cutover": w.cutover, **ho},
		"ly": None if ly is None else {"year": nam - 1, "month": th, **ly}, "this": this}


# ═══ Hoá đơn hệ thống mới chèn thêm ══════════════════════════════════════════
_HANG = {x["name"]: x for x in F.SONG_HANG}
_KHACH = {x["name"]: x for x in F.SONG_KHACH}


def chen_hd(w, so_hd: str, ngay: D, dong, khach="NPP Thử Nghiệm A", tra=False, nhom=False) -> None:
	"""Một hoá đơn đã duyệt của `khach` + ghi vào w.live (nguồn của kỳ vọng). dong = [(mã, số hộp, tiền)] — int / Decimal
	dương, trả hàng thì hàm tự đổi dấu; nhom: nhóm khách ghi trên hoá đơn (False = nhóm của khách)."""
	kh, dau_, tinh = _KHACH[khach], -1 if tra else 1, S.TINH_SONG.get(khach, "Hà Nội")
	nhom = kh["customer_group"] if nhom is False else nhom
	tong = dau_ * sum(tien for _ma, _sl, tien in dong)
	insert("Sales Invoice", name=so_hd, docstatus=1, posting_date=ngay, posting_time="10:00:00", customer=khach,
		customer_name=kh["customer_name"], customer_group=nhom, territory="Việt Nam", **{"custom_tỉnh": tinh},
		company="HGC", net_total=tong, base_net_total=tong, grand_total=tong, is_return=int(tra), is_opening="No",
		status="Return" if tra else "Paid")
	for i, (ma, sl, tien) in enumerate(dong, 1):
		h, sl, tien = _HANG[ma], dau_ * sl, dau_ * tien
		insert("Sales Invoice Item", name=f"{so_hd}-{i}", parent=so_hd, parenttype="Sales Invoice", parentfield="items",
			idx=i, docstatus=1, item_code=ma, item_name=h["item_name"], item_group=h["item_group"], qty=sl, stock_qty=sl,
			rate=tien / sl, amount=tien, net_amount=tien, base_net_amount=tien)
		w.live.append({"date": ngay, "invoice": so_hd, "customer": khach, "customer_name": kh["customer_name"],
			"customer_group": nhom, "item_code": ma, "item_name": h["item_name"], "item_group": h["item_group"],
			"amount": Fraction(tien), "qty": Fraction(sl), "is_return": int(tra), "province": tinh})
	quen()


# ═══ A. Tĩnh ══════════════════════════════════════════════════════════════════
def chuoi_code(cay) -> list:
	"""Mọi hằng chuỗi KHÔNG phải docstring (module / hàm / lớp) — kể cả mảnh của f-string."""
	doc = set()
	for n in ast.walk(cay):
		if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
			x = n.body[0]
			if isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant) and isinstance(x.value.value, str):
				doc.add(id(x.value))
	return [n.value for n in ast.walk(cay) if isinstance(n, ast.Constant) and isinstance(n.value, str)
		and id(n) not in doc]


def phan_a():
	print("\nA. Tĩnh: ba method whitelisted, _guard dòng đầu, chữ ký, chỉ đọc")
	nguon = open(os.path.join(BC_ROOT, "bc", "api", "ls.py"), encoding="utf-8").read()
	cay = ast.parse(nguon)
	ham = {n.name: n for n in cay.body if isinstance(n, ast.FunctionDef)}
	cong_khai = sorted(t for t in ham if not t.startswith("_"))
	c("hàm công khai đúng ba method (mọi helper đều bắt đầu bằng '_')",
		cong_khai == ["get_matrix", "get_month_ref", "get_overview"], cong_khai)
	can = {"get_overview": ("lich-su", ["channel", "refresh"], 2),
		"get_matrix": ("lich-su", ["dim", "channel", "refresh"], 2),
		"get_month_ref": ("ngay", ["year", "month", "channel", "refresh"], 2)}
	for ten, (mang, thams, so_mac_dinh) in can.items():
		f = ham.get(ten)
		if f is None:
			c(f"{ten} có trong ls.py", False)
			continue
		wl = any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "whitelist"
			and isinstance(d.func.value, ast.Name) and d.func.value.id == "frappe" and not d.args and not d.keywords
			for d in f.decorator_list)
		md = [ast.literal_eval(x) for x in f.args.defaults]
		c(f"{ten}: @frappe.whitelist(), tham số {thams}, mặc định channel=None refresh=0", wl
			and [a.arg for a in f.args.args] == thams and len(md) == so_mac_dinh and md == [None, 0]
			and not f.args.kwonlyargs and f.args.vararg is None and f.args.kwarg is None, (thams, md))
		than = f.body[1:] if (f.body and isinstance(f.body[0], ast.Expr) and isinstance(f.body[0].value, ast.Constant)
			and isinstance(f.body[0].value.value, str)) else f.body
		dau_tien = than[0] if than else None
		ok = (isinstance(dau_tien, ast.Expr) and isinstance(dau_tien.value, ast.Call)
			and isinstance(dau_tien.value.func, ast.Name) and dau_tien.value.func.id == "_guard"
			and [ast.literal_eval(x) for x in dau_tien.value.args] == [mang] and not dau_tien.value.keywords)
		c(f"{ten}: câu đầu tiên (sau docstring) là _guard({mang!r})", ok, ast.dump(dau_tien)[:200] if dau_tien else None)
	chuoi = chuoi_code(cay)
	ghi = re.compile(r"\b(INSERT|UPDATE|DELETE|REPLACE|ALTER|DROP|TRUNCATE|CREATE|RENAME)\b", re.I)
	c("SQL trong ls.py chỉ có SELECT (không INSERT / UPDATE / DELETE / DDL)", not [s for s in chuoi if ghi.search(s)],
		[s[:80] for s in chuoi if ghi.search(s)][:3])
	c("không đọc đồng hồ của DB (CURDATE / NOW …) — ngày luôn truyền tham số", not [s for s in chuoi
		if _DONG_HO.search(s)])
	c("số cũ chỉ đọc qua bc.api._ls: ls.py không nhắc tới bảng BC Sales History*",
		not [s for s in chuoi if "Sales History" in s])
	goi_ghi = sorted({n.func.attr for n in ast.walk(cay) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
		and n.func.attr in ("set_value", "set_single_value", "insert", "delete", "commit", "rollback", "save",
			"db_insert", "db_set", "new_doc", "get_doc", "delete_doc", "set_value")})
	c("không gọi hàm ghi của Frappe (set_value, insert, delete, commit, save, get_doc …)", not goi_ghi, goi_ghi)
	c("không có chuỗi 's' 'k' '-' liền nhau (bộ soát khoá API)", "sk" + "-" not in nguon)
	c("tiền tròn đồng, nửa đồng xa số 0; hộp tròn 3 số lẻ, tròn chẵn thì là số nguyên (viết tay)",
		[ls._dong(Decimal(x)) for x in ("2.5", "-2.5", "0.5", "3.5", "1.4999", "-0.4")] == [3, -3, 1, 4, 1, 0]
		and [ls._hop(Decimal(x)) for x in ("2.0005", "-2.0005", "7.000", "0.125")] == [2.001, -2.001, 7, 0.125])


# ═══ B. get_overview ═════════════════════════════════════════════════════════
def phan_b(w):
	print("\nB. get_overview — thế giới mặc định: sáu ngày × (mọi kênh + 5 kênh), từng số khớp kỳ vọng tính lại")
	for d in NGAY_THU:
		with S.on_day(d):
			cap = [(f"kênh {k or 'mọi'}", goi(ls.get_overview, k), kv_tq(w, d, k)) for k in (None, *KENH)]
		so_nhieu(f"{d}: payload (mọi kênh + npp / mt / dulich / showroom / khac) = kỳ vọng", cap)
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
		so("channel '' = không lọc", goi(ls.get_overview, ""), kv_tq(w, D(2026, 10, 27)))
	nam = {y["fy"]: y for y in p["years"]}
	c("năm TC 2022–23 … 2026–27, nhãn '2025–26'", [(y["fy"], y["label"]) for y in p["years"]] == [(2022, "2022–23"),
		(2023, "2023–24"), (2024, "2024–25"), (2025, "2025–26"), (2026, "2026–27")])
	c("Bán ra 4 NTC có số cũ = NAM_TC (cộng tay từ BAN_RA)", all(nam[fy]["sales"] == F.NAM_TC[fy]
		for fy in (2022, 2023, 2024, 2025)), [nam[fy]["sales"] for fy in (2022, 2023, 2024, 2025)])
	c("complete: 2022–23 (chỉ 01→04/2023) sai, 3 NTC giữa đúng, 2026–27 (đang chạy) sai; running chỉ 2026–27",
		[(y["complete"], y["running"]) for y in p["years"]] == [(False, False), (True, False), (True, False),
			(True, False), (False, True)])
	c("growth_pct (tính tay): 2024–25 = 10,6 %, 2025–26 = 13,9 %; năm kề năm chưa trọn = null",
		[y["growth_pct"] for y in p["years"]] == [None, None, 10.6, 13.9, None], [y["growth_pct"] for y in p["years"]])
	c("by_channel 2023–24 = _TY_LE (52/28/10/6/4 %) × 34.820 triệu — kênh của nhóm khách cũ",
		nam[2023]["by_channel"] == {"npp": 18_106_400_000, "mt": 9_749_600_000, "dulich": 3_482_000_000,
			"showroom": 2_089_200_000, "khac": 1_392_800_000}, nam[2023]["by_channel"])
	c("Σ by_channel = Bán ra của từng năm", all(sum(y["by_channel"].values()) == y["sales"] for y in p["years"]))
	m = {x["period"]: x for x in p["months"]}
	c("tháng trọn 2025-10 / 2025-12 = THANG_TRON (bán ra / trả về / thực bán)", all(
		(m[t]["sales"], m[t]["returns"], m[t]["net"]) == (x["sales"], x["returns"], x["net"])
		for t, x in F.THANG_TRON.items()))
	c("months: 2023-01 → 2026-10 liền mạch; cu đến 2026-04, moi từ 2026-05; chỉ 2026-10 partial", list(m) ==
		thang_ds("2023-01", "2026-10") and all(x["source"] == ("cu" if t <= "2026-04" else "moi") for t, x in m.items())
		and [t for t, x in m.items() if x["partial"]] == ["2026-10"])
	c("fy / fy_month: 2025-05 → (2025, 1), 2026-04 → (2025, 12), 2026-01 → (2025, 9)",
		[(m[t]["fy"], m[t]["fy_month"]) for t in ("2025-05", "2026-04", "2026-01")] == [(2025, 1), (2025, 12), (2025, 9)])
	c("meta: mốc 2026-04, first 2023-01, last 2026-10, fy_start_month 5, today, channel null, imported_at = ls_info.at",
		{k: p["meta"][k] for k in ("available", "cutover", "first", "last", "fy_start_month", "channel", "today",
			"imported_at")} == {"available": True, "cutover": "2026-04", "first": "2023-01", "last": "2026-10",
			"fy_start_month": 5, "channel": None, "today": "2026-10-27", "imported_at": luc_nap()}
		and isinstance(p["meta"]["imported_at"], str))
	duoi_tay = {None: ("2026-05", "2026-06", 77_000_000, 24_600_000), "npp": ("2026-05", "2026-06", 40_000_000,
		15_500_000), "mt": ("2026-05", "2026-06", 18_600_000, 9_100_000), "dulich": ("2026-06", "2026-06", 6_000_000, 0),
		"showroom": None, "khac": ("2026-05", "2026-05", 12_400_000, 0)}
	sai = []
	with S.on_day(D(2026, 10, 27)):
		for k, x in duoi_tay.items():
			kv = None if x is None else {"first": x[0], "last": x[1], "sales": x[2], "returns": x[3], "net": x[2] - x[3]}
			if goi(ls.get_overview, k)["meta"]["late"] != kv:
				sai.append(k)
		npp = goi(ls.get_overview, "npp")
	c("meta.late (đuôi sau mốc, cộng tay từ ls_fixture._DUOI) theo từng kênh cũ; kênh không có → null", not sai, sai)
	c("lọc npp: tháng 2025-10 = 1.488 triệu (THANG_TRON, nhóm cũ NPP); by_channel null khi lọc",
		{x["period"]: x for x in npp["months"]}["2025-10"]["sales"] == 1_488_000_000
		and all(y["by_channel"] is None for y in npp["years"]) and npp["meta"]["channel"] == "npp")
	k = {x["key"]: x for x in p["kinds"]}
	c("kinds: ba loại tet / traditional / other, nhãn, mảng thẳng hàng với years", [x["key"] for x in p["kinds"]]
		== list(LOAI) and all(x["label"] == NHAN_LOAI[x["key"]] and len(x["sales"]) == len(x["returns"])
			== len(x["net"]) == len(x["qty"]) == len(p["years"]) for x in p["kinds"]))
	c("Σ ba loại = Bán ra / Trả về của năm", all(sum(k[t]["sales"][i] for t in LOAI) == y["sales"] and sum(
		k[t]["returns"][i] for t in LOAI) == y["returns"] for i, y in enumerate(p["years"])))
	c("hàng Tết 2026–27 đến 27/10/2026 = 0 (mùa bán từ 01/11)", k["tet"]["sales"][-1] == 0 and k["tet"]["sales"][3] > 0)
	mua = {x["tet_year"]: x for x in p["seasons"]}
	c("seasons 2023 → 2026 (mùa 2027 chưa có tháng nào trong khung)", list(mua) == [2023, 2024, 2025, 2026])
	c("mùa: tháng 11 năm trước → tháng có mùng 1 Tết (2024: 11/2023 → 02/2024; 2025: 11/2024 → 01/2025)",
		[x["period"] for x in mua[2024]["months"]] == ["2023-11", "2023-12", "2024-01", "2024-02"]
		and [x["period"] for x in mua[2025]["months"]] == ["2024-11", "2024-12", "2025-01"]
		and mua[2026]["tet_date"] == "2026-02-17")
	c("mùa 2023 chỉ có 01/2023 trong khung (bắt đầu trước tháng số cũ đầu tiên) → không complete; 2024–2026 complete",
		[x["period"] for x in mua[2023]["months"]] == ["2023-01"] and [mua[n]["complete"] for n in (2023, 2024, 2025, 2026)]
		== [False, True, True, True])
	c("cum luỹ kế, sales = cum cuối; growth: 2024 null (mùa trước không trọn), 2025 / 2026 có số", all(
		x["sales"] == (x["months"][-1]["cum"] if x["months"] else 0) and all(
			b["cum"] == a["cum"] + b["sales"] for a, b in zip(x["months"], x["months"][1:])) for x in p["seasons"])
		and mua[2024]["growth_pct"] is None and mua[2025]["growth_pct"] is not None
		and mua[2026]["growth_pct"] == tang(mua[2026]["sales"], mua[2025]["sales"]))
	c("trả về 12 tháng: mùa 2023 thiếu 11, 12/2022 (trước số cũ) → không có tỷ lệ trả; 2024–2026 đủ tháng, có tỷ lệ",
		[mua[n]["returns_gap"] for n in (2023, 2024, 2025, 2026)] == [["2022-11", "2022-12"], [], [], []]
		and mua[2023]["return_rate"] is None and all(mua[n]["returns"] > 0 and mua[n]["return_rate"]
			== ty_le(mua[n]["returns"], mua[n]["sales"]) for n in (2024, 2025, 2026)), mua)


def phan_c(w):
	print("\nC. complete / running / partial / growth theo ngày (viết tay) + bất biến trên mọi payload đã nhận")
	with S.on_day(D(2026, 12, 15)):
		p = goi(ls.get_overview)
	mua = {x["tet_year"]: x for x in p["seasons"]}
	c("15/12/2026: mùa 2027 đang chạy (11, 12/2026), chưa complete, growth null; 12/2026 partial; tháng chưa tới"
		" không phải tháng thiếu của tổng trả về",
		[x["period"] for x in mua[2027]["months"]] == ["2026-11", "2026-12"] and mua[2027]["running"]
		and mua[2027]["returns_gap"] == mua[2026]["returns_gap"] == []
		and not mua[2027]["complete"] and mua[2027]["growth_pct"] is None
		and [x["period"] for x in p["months"] if x["partial"]] == ["2026-12"])
	with S.on_day(D(2027, 2, 10)):
		p = goi(ls.get_overview)
	mua = {x["tet_year"]: x for x in p["seasons"]}
	c("10/02/2027 (trong tháng Tết): mùa 2027 = 11/2026 → 02/2027, running, chưa complete",
		[x["period"] for x in mua[2027]["months"]] == ["2026-11", "2026-12", "2027-01", "2027-02"]
		and mua[2027]["running"] and not mua[2027]["complete"] and mua[2027]["tet_date"] == "2027-02-06")
	with S.on_day(D(2027, 3, 5)):
		p = goi(ls.get_overview)
	mua = {x["tet_year"]: x for x in p["seasons"]}
	c("05/03/2027: mùa 2027 complete (tháng Tết đã hết), không running, growth so mùa 2026",
		mua[2027]["complete"] and not mua[2027]["running"]
		and mua[2027]["growth_pct"] == tang(mua[2027]["sales"], mua[2026]["sales"]))
	with S.on_day(D(2027, 4, 30)):
		p = goi(ls.get_overview)
	nam = {y["fy"]: y for y in p["years"]}
	c("30/04/2027 (ngày cuối của năm, ngày chưa hết): NTC 2026–27 vẫn running, chưa complete, growth null",
		nam[2026]["running"] and not nam[2026]["complete"] and nam[2026]["growth_pct"] is None)
	with S.on_day(D(2027, 5, 10)):
		p = goi(ls.get_overview)
	nam = {y["fy"]: y for y in p["years"]}
	c("10/05/2027: NTC 2026–27 complete (05/2026 → 04/2027 đều có số mới) + growth so 2025–26; 2027–28 running",
		nam[2026]["complete"] and nam[2026]["growth_pct"] == tang(nam[2026]["sales"], nam[2025]["sales"])
		and nam[2027]["running"] and not nam[2027]["complete"] and p["months"][-1]["period"] == "2027-05"
		and p["months"][-1]["partial"])
	sai = []
	for x in _GOI:
		if "years" not in x or not x["meta"].get("available"):
			continue
		ys = x["years"]
		for a, b in zip([None] + ys, ys):
			if b["growth_pct"] is not None and not (a and a["fy"] == b["fy"] - 1 and a["complete"] and b["complete"]):
				sai.append(("năm", b["fy"]))
		ss = x["seasons"]
		for a, b in zip([None] + ss, ss):
			if b["growth_pct"] is not None and not (a and a["tet_year"] == b["tet_year"] - 1 and a["complete"]
					and b["complete"]):
				sai.append(("mùa", b["tet_year"]))
		if sum(1 for y in ys if y["running"]) > 1 or sum(1 for m in x["months"] if m["partial"]) > 1:
			sai.append("running / partial")
	c("mọi payload get_overview: growth chỉ giữa hai kỳ complete liền nhau; ≤ 1 năm running, ≤ 1 tháng partial",
		not sai, sai[:3])


# ═══ D. get_matrix ═══════════════════════════════════════════════════════════
def phan_d(w):
	print("\nD. get_matrix — khach / hang / tinh: từng dòng khớp kỳ vọng tính lại")
	for d in (D(2026, 10, 27), D(2026, 12, 15)):
		with S.on_day(d):
			for dim in ("khach", "hang", "tinh"):
				cap = [(f"kênh {k or 'mọi'}", goi(ls.get_matrix, dim, k), kv_mt(w, dim, d, k)) for k in (None, *KENH)]
				so_nhieu(f"{d} {dim}: mọi kênh + 5 kênh = kỳ vọng", cap)
	for d in (D(2026, 10, 31), D(2027, 2, 10), D(2027, 5, 10)):
		with S.on_day(d):
			so_nhieu(f"{d}: khach / hang / tinh (không lọc) = kỳ vọng",
				[(dim, goi(ls.get_matrix, dim), kv_mt(w, dim, d)) for dim in ("khach", "hang", "tinh")])
	with S.on_day(D(2026, 10, 27)):
		kh = goi(ls.get_matrix, "khach")
		hg = goi(ls.get_matrix, "hang")
		tn = goi(ls.get_matrix, "tinh")
		mt = goi(ls.get_matrix, "khach", "mt")
		kd_t = kd.get_provinces(refresh=1)
	n = len(kh["meta"]["years"])
	c("meta.years = các năm của get_overview ({fy, label, complete, running})", kh["meta"]["years"] == [
		{"fy": 2022, "label": "2022–23", "complete": False, "running": False},
		{"fy": 2023, "label": "2023–24", "complete": True, "running": False},
		{"fy": 2024, "label": "2024–25", "complete": True, "running": False},
		{"fy": 2025, "label": "2025–26", "complete": True, "running": False},
		{"fy": 2026, "label": "2026–27", "complete": False, "running": True}])
	r = {x["customer_id"]: x for x in kh["rows"]}
	dn = {t: "ls:" + v for t, v in w.docnames["customers"].items()}
	c("khach: mảng sales / net thẳng hàng với meta.years; xếp giảm dần theo Σ bán ra",
		all(len(x["sales"]) == len(x["net"]) == n for x in kh["rows"])
		and [sum(x["sales"]) for x in kh["rows"]] == sorted((sum(x["sales"]) for x in kh["rows"]), reverse=True))
	x = r.get(dn["NPP Thử Nghiệm E"], {})
	c("khách cũ chưa nối: dòng riêng 'ls:LSK-…', old_only, tên cũ, kênh của nhóm cũ, năm 2026–27 = 0",
		(x.get("customer"), x.get("channel"), x.get("old_only")) == ("NPP Thử Nghiệm E", "npp", True)
		and x["sales"][-1] == 0 and x["sales"][3] > 0)
	b = r.get("NPP Thử Nghiệm B", {})
	c("khách cũ 'NPP THỬ NGHIỆM  B' đã nối gộp vào 'NPP Thử Nghiệm B': số cũ + số mới cùng một dòng",
		b.get("old_only") is False and all(v > 0 for v in b.get("sales", [0])) and dn["NPP THỬ NGHIỆM  B"] not in r)
	c("kênh HIỆN TẠI: NPP Thử Nghiệm D (nhóm cũ NPP, nay Co.op) → mt, cả dòng (số cũ lẫn số mới) nằm trong lọc mt",
		r["NPP Thử Nghiệm D"]["channel"] == "mt" and "NPP Thử Nghiệm D" in {y["customer_id"] for y in mt["rows"]})
	c("lọc kênh giữ nguyên dòng: get_matrix('khach', 'mt') = các dòng channel mt của bảng không lọc",
		mt["rows"] == [y for y in kh["rows"] if y["channel"] == "mt"] and mt["meta"]["channel"] == "mt")
	c("KH-THU-0101 (khớp qua customer_name): customer = 'Siêu thị thử 01'", r["KH-THU-0101"]["customer"]
		== "Siêu thị thử 01" and dn["Siêu thị thử 01"] not in r)
	c("cặp chỉ khác dấu Tam / Tâm (đều chưa nối): hai dòng riêng, đúng tên", r[dn["Siêu thị thử Tam"]]["customer"]
		== "Siêu thị thử Tam" and r[dn["Siêu thị thử Tâm"]]["customer"] == "Siêu thị thử Tâm")
	c("Lan (chưa nối, old_only) tách khỏi Lân (đã nối, có số mới)", r[dn["Khách thử Lan"]]["old_only"]
		and r["Khách thử Lân"]["old_only"] is False and r["Khách thử Lân"]["sales"][-1] > 0)
	c("'Showroom thử 02' / 'SHOWROOM  THỬ 02' (chưa nối) + khách đang dùng 'Showroom thử 02' (chỉ số mới): ba dòng",
		r[dn["Showroom thử 02"]]["customer"] == "Showroom thử 02" and r[dn["SHOWROOM  THỬ 02"]]["customer"]
		== "SHOWROOM  THỬ 02" and r["Showroom thử 02"]["sales"][:4] == [0, 0, 0, 0] and r["Showroom thử 02"]["sales"][4] > 0)
	c("Lữ hành thử 05: đã nối, không có hoá đơn mới → 2026–27 = 0, năm cũ > 0", r["Lữ hành thử 05"]["sales"][-1] == 0
		and r["Lữ hành thử 05"]["sales"][3] > 0 and r["Lữ hành thử 05"]["old_only"] is False)
	c("Siêu thị thử Tấm, Khách mới thử 2026: chỉ có số mới", all(r[t]["sales"][:4] == [0, 0, 0, 0]
		and r[t]["sales"][4] > 0 for t in ("Siêu thị thử Tấm", "Khách mới thử 2026")))
	h = {}
	for x in hg["rows"]:
		h.setdefault(x["item_code"], []).append(x)
	c("hang: mảng qty / sales / net thẳng hàng; mã giả '(không rõ)' không có dòng", all(len(x["qty"]) == len(x["sales"])
		== len(x["net"]) == n for x in hg["rows"]) and "(không rõ)" not in h)
	c("MH05 đã nối: một dòng có số cũ + số mới, hộp > 0", len(h["MH05"]) == 1
		and all(v > 0 for v in h["MH05"][0]["sales"]) and all(v > 0 for v in h["MH05"][0]["qty"]))
	c("MH02: tên hàng đang dùng ('… (mẫu mới)'); MH04: nhóm Item đang dùng (truyền thống) thắng nhóm cũ Tết; MH12: tet",
		h["MH02"][0]["item_name"] == "Bánh thử Tết hộp 500g (mẫu mới)" and h["MH04"][0]["kind"] == "traditional"
		and h["MH12"][0]["kind"] == "tet")
	c("MH03 (chưa nối): dòng old_only, loại tet theo nhóm cũ 'Hàng TTết', tên cũ", (h["MH03"][0]["old_only"],
		h["MH03"][0]["kind"], h["MH03"][0]["item_name"]) == (True, "tet", "Giỏ quà thử Tết"))
	c("MH14 / MH15 (trùng tên hàng, chưa nối): hai dòng riêng; SP-THU-0014 (cùng tên, đang dùng) dòng thứ ba",
		h["MH14"][0]["item_name"] == h["MH15"][0]["item_name"] == "Bánh thử gấc 200g" and "SP-THU-0014" in h)
	c("mã cũ đã nối mang mã đang dùng: MH09 → SP-THU-0009, 'mh 07 thử' → 'MH 07 THỬ', MH08-ĐẶC → MH08-DAC",
		all(t in h for t in ("SP-THU-0009", "MH 07 THỬ", "MH08-DAC")) and not any(t in h for t in ("MH09", "mh 07 thử",
			"MH08-ĐẶC")))
	c("MH99 (hàng Tết mới, chưa bán trước 27/10/2026) chưa có dòng (mọi mảng 0)", "MH99" not in h)
	t = {x["province"]: x for x in tn["rows"]}
	c("tinh: tỉnh cũ đã quy về 34 tỉnh (Thừa Thiên Huế → Huế, Hà Nam → Ninh Bình, Hà Giang → Tuyên Quang, "
		"'(không rõ)' → Khác), không còn tên tỉnh cũ", all(p in t for p in ("Huế", "Ninh Bình", "Tuyên Quang", "Khác"))
		and not any(p in t for p in ("Thừa Thiên Huế", "Hà Nam", "Hà Giang", "Hải Dương", "Bắc Giang", "Quảng Nam",
			"Bình Dương", "Yên Bái", "(không rõ)")))
	kd_ban = {x["province"]: x["sales"] for x in kd_t["rows"] if x["sales"]}
	c("tinh cột 2026–27 (chỉ số mới) = kd.get_provinces (cùng cách quy tỉnh)", kd_ban == {x["province"]: x["sales"][-1]
		for x in tn["rows"] if x["sales"][-1]}, (kd_ban, {x["province"]: x["sales"][-1] for x in tn["rows"]}))


# ═══ E. get_month_ref ════════════════════════════════════════════════════════
def phan_e(w):
	print("\nE. get_month_ref — cùng tháng năm trước (ly) / chính tháng đang xem (this) khi thuộc số cũ")
	ca = [(2026, 3), (2026, 4), (2026, 5), (2026, 10), (2026, 12), (2027, 4), (2027, 5), (2023, 1), (2023, 6), (2024, 2),
		(2022, 12), (2025, 1)]
	for d in (D(2026, 10, 27), D(2027, 2, 10)):
		with S.on_day(d):
			for y, m in ca:
				so_nhieu(f"{d} — {m:02d}/{y}: mọi kênh + 5 kênh = kỳ vọng", [(f"kênh {k or 'mọi'}", goi(ls.get_month_ref,
					y, m, k), kv_ref(w, y, m, k, d)) for k in (None, *KENH)])
	with S.on_day(D(2026, 10, 27)):
		a = goi(ls.get_month_ref, 2026, 10)
		b = goi(ls.get_month_ref, 2026, 3)
		e = goi(ls.get_month_ref, 2023, 1)
		g = goi(ls.get_month_ref, 2027, 5)
		h = goi(ls.get_month_ref, 2026, 10, "npp")
		s = goi(ls.get_month_ref, "2026", "03", "")
	x = F.THANG_TRON["2025-10"]
	c("10/2026 (sau mốc): this null; ly = cả tháng 10/2025 = THANG_TRON", a["this"] is None and a["ly"] == {"year": 2025,
		"month": 10, "sales": x["sales"], "returns": x["returns"], "net": x["net"]} and bo(a)["meta"] == {
			"available": True, "year": 2026, "month": 10, "channel": None, "cutover": "2026-04"})
	c("03/2026 (≤ mốc): this = cả tháng 03/2026, ly = cả tháng 03/2025 (bán ra = BAN_RA)",
		b["this"]["sales"] == F.BAN_RA["2026-03"] and b["ly"]["sales"] == F.BAN_RA["2025-03"] and b["ly"]["year"] == 2025)
	c("01/2023 (tháng số cũ đầu tiên): this có số, ly null (trước tháng số cũ đầu tiên)", e["this"]["sales"]
		== F.BAN_RA["2023-01"] and e["ly"] is None)
	c("05/2027: cả hai null (05/2026 sau mốc)", g["this"] is None and g["ly"] is None and g["meta"]["available"])
	c("lọc npp: ly 10/2025 = 1.488 triệu (nhóm cũ NPP)", h["ly"]["sales"] == 1_488_000_000)
	c("tham số chuỗi ('2026', '03', '') như số (cint), channel '' = mọi kênh", bo(s) == bo(b))


# ═══ F. Tham số sai ══════════════════════════════════════════════════════════
def phan_f(w):
	print("\nF. Tham số sai → frappe.ValidationError, thông báo tiếng Việt")
	sai = []
	for k in ("abc", "NPP", "npp ", 1, ["npp"], "Du lịch"):
		for ten, fn in (("get_overview", lambda k=k: ls.get_overview(k)), ("get_matrix", lambda k=k: ls.get_matrix(
				"khach", k)), ("get_month_ref", lambda k=k: ls.get_month_ref(2026, 3, k))):
			e = loi(fn)
			if not (isinstance(e, frappe.ValidationError) and "Kênh không hợp lệ" in str(e)):
				sai.append((ten, k, repr(e)))
	c("kênh lạ ('abc', 'NPP', 'npp ', 1, ['npp'], 'Du lịch') → 'Kênh không hợp lệ' ở cả ba method", not sai, sai[:3])
	sai = []
	for dim in ("x", "", None, "KHACH", ["khach"], "customer"):
		e = loi(ls.get_matrix, dim)
		if not (isinstance(e, frappe.ValidationError) and "Bảng không hợp lệ" in str(e)):
			sai.append((dim, repr(e)))
	c("dim lạ ('x', '', None, 'KHACH', ['khach'], 'customer') → 'Bảng không hợp lệ'", not sai, sai[:3])
	sai = []
	for y, m in ((2026, 0), (2026, 13), (1999, 5), (2101, 5), ("abc", 5), (2026, "x"), ("", ""), (None, None),
			(2026, -1)):
		e = loi(ls.get_month_ref, y, m)
		if not (isinstance(e, frappe.ValidationError) and "Tháng/năm không hợp lệ" in str(e)):
			sai.append((y, m, repr(e)))
	c("tháng / năm ngoài 1–12 / 2000–2100 (như kd.get_daily_report) → 'Tháng/năm không hợp lệ'", not sai, sai[:3])
	with S.on_day(D(2026, 10, 27)):
		c("biên hợp lệ: 01/2000 và 12/2100 → không lỗi, ly / this null", all(
			goi(ls.get_month_ref, y, m)["this"] is None for y, m in ((2000, 1), (2100, 12))))


# ═══ G. Quyền + mảng ẩn ══════════════════════════════════════════════════════
def phan_g(w):
	print("\nG. _guard trước mọi thứ: người lạ bị chặn, mảng 'lich-su' / 'ngay' ẩn → người xem bị chặn, quản trị vẫn xem")
	ba = (("get_overview", lambda: ls.get_overview()), ("get_matrix", lambda: ls.get_matrix("khach")),
		("get_month_ref", lambda: ls.get_month_ref(2026, 3)))
	sai_ts = (("get_overview", lambda: ls.get_overview("x")), ("get_matrix", lambda: ls.get_matrix("x")),
		("get_month_ref", lambda: ls.get_month_ref(2026, 13)))
	try:
		for u in (LA, "Guest"):
			frappe.session.user = u
			e = [loi(fn) for _t, fn in ba + sai_ts]
			c(f"{u}: cả ba method → PermissionError 'Không có quyền' (kể cả khi tham số sai — guard trước)", all(
				isinstance(x, frappe.PermissionError) and "Không có quyền" in str(x) for x in e), [repr(x) for x in e][:2])
		frappe.session.user = ADMIN
		sections.set_hidden("lich-su", 1)
		frappe.session.user = VIEWER
		e = [loi(fn) for _t, fn in ba[:2] + sai_ts[:2]]
		c("ẩn 'lich-su': người xem gọi get_overview / get_matrix → PermissionError (tham số sai cũng vậy)", all(
			isinstance(x, frappe.PermissionError) and "ẩn" in str(x) for x in e), [repr(x) for x in e][:2])
		c("ẩn 'lich-su': get_month_ref (mảng 'ngay') vẫn chạy", loi(ba[2][1]) is None)
		frappe.session.user = ADMIN
		with S.on_day(D(2026, 10, 27)):
			so("ẩn 'lich-su': quản trị vẫn xem (số y hệt)", goi(ls.get_overview), kv_tq(w, D(2026, 10, 27)))
			c("ẩn 'lich-su': quản trị gọi get_matrix vẫn có dòng", bool(goi(ls.get_matrix, "tinh")["rows"]))
		sections.set_hidden("lich-su", 0)
		sections.set_hidden("ngay", 1)
		frappe.session.user = VIEWER
		e = [loi(ba[2][1]), loi(sai_ts[2][1])]
		c("ẩn 'ngay': người xem gọi get_month_ref → PermissionError (tháng sai cũng vậy)", all(
			isinstance(x, frappe.PermissionError) for x in e), [repr(x) for x in e])
		c("ẩn 'ngay': get_overview / get_matrix vẫn chạy", loi(ba[0][1]) is None and loi(ba[1][1]) is None)
		frappe.session.user = ADMIN
		c("ẩn 'ngay': quản trị vẫn gọi get_month_ref", loi(ba[2][1]) is None)
	finally:
		frappe.session.user = ADMIN
		sections.set_hidden(["lich-su", "ngay"], 0)
		frappe.session.user = VIEWER


# ═══ H. Hàng ẩn, hoá đơn 0 đồng ══════════════════════════════════════════════
def an_hang(*ma) -> None:
	frappe.db.sql("DELETE FROM `tabBC Hidden Item`")
	for i, x in enumerate(ma, 1):
		insert("BC Hidden Item", parent="BC Settings", parenttype="BC Settings", parentfield="hidden_items", idx=i,
			item_code=x)
	frappe.cache().store.clear()


def phan_h(w):
	print("\nH. Hàng ẩn (drop_hidden theo mã đang dùng), hoá đơn 0 đồng / hàng tặng")
	an_hang("MH05", "MH10")
	try:
		with S.on_day(D(2026, 10, 27)):
			p = goi(ls.get_matrix, "hang")
			so("ẩn MH05 (mã đang dùng) + MH10 (chỉ còn là mã cũ chưa nối): bảng hang = kỳ vọng", p,
				kv_mt(w, "hang", D(2026, 10, 27), an={"MH05", "MH10"}))
			ma = [x["item_code"] for x in p["rows"]]
			c("MH05 không có dòng; MH10 (old_only — ẩn mã cũ ngoài phạm vi §8) vẫn còn", "MH05" not in ma and "MH10" in ma)
			so("ẩn hàng không đổi Tổng quan", goi(ls.get_overview), kv_tq(w, D(2026, 10, 27)))
	finally:
		an_hang()
	# Hoá đơn 0 đồng của một khách mới + dòng hàng tặng (0 đồng, 5 hộp)
	insert("Customer", name="Khách thử số không", customer_name="Khách thử số không", customer_group="Khách lẻ",
		territory="Việt Nam")
	for ma, ten in (("MH-ZERO", "Hàng thử không đồng"), ("MH-TANG", "Hàng thử tặng")):
		insert("Item", name=ma, item_code=ma, item_name=ten, item_group="Sản phẩm khác", stock_uom="Hộp")
		w.item_group[ma], w.item_name[ma] = "Sản phẩm khác", ten
	w.customer_group["Khách thử số không"] = "Khách lẻ"
	w.customer_name["Khách thử số không"] = "Khách thử số không"
	ngay = D(2026, 10, 20)
	insert("Sales Invoice", name="SI-LSBC-00001", docstatus=1, posting_date=ngay, posting_time="10:00:00",
		customer="Khách thử số không", customer_name="Khách thử số không", customer_group="Khách lẻ",
		territory="Việt Nam", **{"custom_tỉnh": "Hà Nội"}, company="HGC", net_total=0, base_net_total=0, grand_total=0,
		is_return=0, is_opening="No", status="Paid")
	for i, (ma, sl) in enumerate((("MH-ZERO", 0), ("MH-TANG", 5)), 1):
		insert("Sales Invoice Item", name=f"SII-LSBC-{i:05d}", parent="SI-LSBC-00001", parenttype="Sales Invoice",
			parentfield="items", idx=i, docstatus=1, item_code=ma, item_name=w.item_name[ma], item_group="Sản phẩm khác",
			qty=sl, stock_qty=sl, rate=0, amount=0, net_amount=0, base_net_amount=0)
		w.live.append({"date": ngay, "invoice": "SI-LSBC-00001", "customer": "Khách thử số không",
			"customer_name": "Khách thử số không", "customer_group": "Khách lẻ", "item_code": ma,
			"item_name": w.item_name[ma], "item_group": "Sản phẩm khác", "amount": 0, "qty": sl, "is_return": 0,
			"province": "Hà Nội"})
	quen()
	with S.on_day(D(2026, 10, 27)):
		kh, hg = goi(ls.get_matrix, "khach"), goi(ls.get_matrix, "hang")
		so_nhieu("sau hoá đơn 0 đồng: khach / hang / tinh / Tổng quan = kỳ vọng", [
			("khach", kh, kv_mt(w, "khach", D(2026, 10, 27))), ("hang", hg, kv_mt(w, "hang", D(2026, 10, 27))),
			("tinh", goi(ls.get_matrix, "tinh"), kv_mt(w, "tinh", D(2026, 10, 27))),
			("tong quan", goi(ls.get_overview), kv_tq(w, D(2026, 10, 27)))])
	tang_ = [x for x in hg["rows"] if x["item_code"] == "MH-TANG"]
	c("khách chỉ có hoá đơn 0 đồng và mã 0 đồng / 0 hộp: không có dòng (mọi mảng 0)", "Khách thử số không" not in
		{x["customer_id"] for x in kh["rows"]} and "MH-ZERO" not in {x["item_code"] for x in hg["rows"]})
	c("hàng tặng (0 đồng, 5 hộp) vẫn có dòng vì qty ≠ 0", len(tang_) == 1 and tang_[0]["qty"][-1] == 5
		and tang_[0]["sales"] == [0] * len(hg["meta"]["years"]))


# ═══ I. Cache ════════════════════════════════════════════════════════════════
def phan_i(w):
	print("\nI. Cache: khoá = tham số + _ls.stamp() + hôm nay — đổi tham số / mốc / nạp lại / tắt số cũ / sang ngày "
		"không bao giờ trả bản khác")
	frappe.db.set_single_value("BC Settings", "cache_ttl", 300)
	frappe.cache().store.clear()
	d0 = D(2026, 10, 27)
	try:
		with S.on_day(d0):
			# Gọi liền nhau với tham số khác nhau (khoá thiếu một tham số là lấy nhầm bản của lượt vừa rồi): mọi bản, kể
			# cả bản lấy từ cache, y như tính lại ngay sau đó
			kenh, thang = (None, "npp", "mt"), ((2026, 3), (2026, 2), (2025, 3))
			for ten, fn, ds in (("get_overview", ls.get_overview, [(k,) for k in kenh]),
					("get_matrix", ls.get_matrix, [(dim, k) for dim in ("khach", "hang", "tinh") for k in kenh]),
					("get_month_ref", ls.get_month_ref, [(*ym, k) for ym in thang for k in kenh])):
				frappe.cache().store.clear()
				mot = [goi(fn, *a) for a in ds]
				hai = [goi(fn, *a) for a in ds]
				sai, rieng = [], set()
				for a, x, y in zip(ds, mot, hai):
					z = goi(fn, *a, refresh=1)
					rieng.add(json.dumps({t: v for t, v in z.items() if t != "meta"}, sort_keys=True))
					lech_o = lech(bo(x), bo(z)) or lech(bo(y), bo(z))
					if lech_o or x["meta"]["cached"] or not y["meta"]["cached"] or z["meta"]["cached"]:
						sai.append((a, lech_o, x["meta"]["cached"], y["meta"]["cached"]))
				c(f"{ten}: {len(ds)} bộ tham số khác nhau gọi liền nhau, hai lượt → mỗi bộ một bản riêng, y như tính lại",
					not sai, sai[:2])
				c("… (các bản có số khác nhau thật nên lấy nhầm là thấy)", len(rieng) == len(ds), (len(rieng), len(ds)))
			frappe.cache().store.clear()
			ba = (lambda: ls.get_overview(), lambda: ls.get_matrix("khach"), lambda: ls.get_month_ref(2026, 3))
			mot = [goi(f) for f in ba]
			hai = [goi(f) for f in ba]
			c("lần 2 lấy từ cache (meta.cached), cùng generated_at, số y hệt", all(not a["meta"]["cached"]
				and b["meta"]["cached"] and b["meta"]["generated_at"] == a["meta"]["generated_at"] and bo(a) == bo(b)
				for a, b in zip(mot, hai)))
			# Đổi mốc thẳng trong DB (không qua trang nạp — cache KHÔNG bị xoá): khoá mới
			frappe.db.set_single_value("BC Settings", "ls_cutover", "2026-03")
			w.cutover = "2026-03"
			quen()
			p = goi(ls.get_overview)
			so("đổi mốc 2026-04 → 2026-03 (cache không xoá): bản tính mới, đúng mốc mới", p, kv_tq(w, d0))
			c("… và không phải bản cache (meta.cached sai)", p["meta"]["cached"] is False and p["meta"]["cutover"] == "2026-03")
			r = goi(ls.get_month_ref, 2026, 4)
			c("get_month_ref 04/2026 sau khi mốc lùi về 03/2026: this null", r["this"] is None and not r["meta"]["cached"])
			frappe.db.set_single_value("BC Settings", "ls_cutover", "2026-04")
			w.cutover = "2026-04"
			quen()
			# Tắt số cũ trong báo cáo: get_month_ref → available false ngay (khoá có công tắc)
			frappe.db.set_single_value("BC Settings", "ls_in_reports", 0)
			w.published = False
			r = goi(ls.get_month_ref, 2026, 3)
			so("tắt ls_in_reports (cache không xoá): get_month_ref → available false, ly / this null", r,
				kv_ref(w, 2026, 3, None, d0))
			frappe.db.set_single_value("BC Settings", "ls_in_reports", 1)
			w.published = True
			c("bật lại: bản cache cũ dùng được (cùng khoá)", goi(ls.get_month_ref, 2026, 3)["meta"]["cached"])
			c("… Tổng quan của ngày 27/10, mốc 04/2026 còn trong cache", goi(ls.get_overview)["meta"]["cached"])
		with S.on_day(D(2026, 10, 28)):
			p = goi(ls.get_overview)
			so("sang ngày 28/10 (cache không xoá): bản tính mới theo ngày mới", p, kv_tq(w, D(2026, 10, 28)))
			c("… meta.cached sai, today 2026-10-28", p["meta"]["cached"] is False and p["meta"]["today"] == "2026-10-28")
		# Nạp lại file đã sửa một dòng; khôi phục bản cache TRƯỚC khi nạp (như worker khác còn giữ) → vẫn phải ra số mới
		with S.on_day(d0):
			goi(ls.get_overview)
			goi(ls.get_matrix, "khach")
		giu = dict(frappe.cache().store)
		bo_moi = F.du_lieu()
		dong = next(x for x in bo_moi["rows"] if x["month"] == "2025-10" and x["sales"] > 1_000_000)
		dong["sales"] += 1_000_000
		dong["net"] = dong["sales"] - dong["returns"]
		raw = F.ma_hoa(bo_moi["rows"], bo_moi["months"], bo_moi["customers"], bo_moi["items"], bo_moi["grps"],
			bo_moi["tinhs"], bo_moi["nhoms"])
		thu_muc = tempfile.mkdtemp(prefix="bc_ls_bc_")
		try:
			ls_nap.load_file(F.ghi_html(raw, thu_muc), cutover="2026-04")
		finally:
			shutil.rmtree(thu_muc, ignore_errors=True)
		frappe.db.set_single_value("BC Settings", "ls_in_reports", 1)
		frappe.cache().store.clear()
		frappe.cache().store.update(giu)
		w.rows = bo_moi["rows"]
		quen()
		with S.on_day(d0):
			p = goi(ls.get_overview)
			k = goi(ls.get_matrix, "khach")
			so("nạp lại (file khác: SHA khác) dù cache cũ còn nguyên: Tổng quan tính mới = kỳ vọng", p, kv_tq(w, d0))
			so("… bảng theo khách tính mới = kỳ vọng", k, kv_mt(w, "khach", d0))
		c("… 10/2025 tăng đúng 1 triệu so THANG_TRON, meta.cached sai", p["meta"]["cached"] is False and {
			x["period"]: x for x in p["months"]}["2025-10"]["sales"] == F.THANG_TRON["2025-10"]["sales"] + 1_000_000)
		# Sửa liên kết trên Desk ĐÚNG LÚC một lượt khác đang tính dở: form xoá cache xong thì lượt kia mới ghi bản tính theo
		# liên kết cũ. Khoá mang lúc sửa cuối của hai bảng khách / mã hàng nên bản ghi muộn đó không được lấy ra.
		for dim, dt, cot, loai, ten, dich in (
				("khach", "BC Sales History Customer", "customer", "customers", "NPP Thử Nghiệm H", "Khách mới thử 2026"),
				("hang", "BC Sales History Item", "item", "items", "MH14", "SP-THU-0014")):
			with S.on_day(d0):
				goi(ls.get_matrix, dim)
			giu = dict(frappe.cache().store)
			frappe.db.sql(f"""UPDATE `tab{dt}` SET `{cot}` = %s, manual = 1, modified = modified + INTERVAL 1 SECOND
				WHERE name = %s""", (dich, w.docnames[loai][ten]))
			w.links[loai][ten] = dich
			w.derive()
			quen()
			frappe.cache().store.clear()
			frappe.cache().store.update(giu)
			with S.on_day(d0):
				k = goi(ls.get_matrix, dim)
				so(f"nối {ten} → {dich} trong lúc một lượt khác tính dở: bảng theo {dim} đúng liên kết mới", k, kv_mt(w, dim, d0))
				c("… và không phải bản cache", k["meta"]["cached"] is False)
	finally:
		frappe.db.set_single_value("BC Settings", "cache_ttl", 0)
		frappe.cache().store.clear()


# ═══ J. Site không có cột tỉnh trên hoá đơn ══════════════════════════════════
def phan_j(w):
	print("\nJ. Không có cột tỉnh (custom_tỉnh) trên Sales Invoice → tỉnh theo địa bàn / tên khách, như kd.get_provinces")
	drop_column("Sales Invoice", "custom_tỉnh")
	frappe.cache().store.clear()
	goc = [x["province"] for x in w.live]
	for x in w.live:
		x["province"] = "Khác"  # địa bàn 'Việt Nam' (chung chung) và không tên khách nào chứa tên tỉnh
	quen()
	try:
		with S.on_day(D(2026, 10, 27)):
			tn = goi(ls.get_matrix, "tinh")
			so("bảng tinh = kỳ vọng (mọi số mới về 'Khác')", tn, kv_mt(w, "tinh", D(2026, 10, 27)))
			kd_t = kd.get_provinces(refresh=1)
		kd_ban = {x["province"]: x["sales"] for x in kd_t["rows"] if x["sales"]}
		c("cột 2026–27 = kd.get_provinces (nhánh không cột tỉnh)", kd_t["meta"]["source"] == "customer.territory"
			and kd_ban == {x["province"]: x["sales"][-1] for x in tn["rows"] if x["sales"][-1]}, kd_ban)
	finally:
		for x, p in zip(w.live, goc):
			x["province"] = p
		quen()


# ═══ K. Thế giới biến thể ════════════════════════════════════════════════════
def tron_bo(w, nhan, ngay=(D(2026, 10, 27),), ref=((2026, 3), (2026, 5), (2027, 5), (2026, 4), (2027, 3))) -> None:
	"""Cả ba method, mọi kênh, so kỳ vọng."""
	for d in ngay:
		with S.on_day(d):
			cap = [(f"tổng quan {k or 'mọi'}", goi(ls.get_overview, k), kv_tq(w, d, k)) for k in (None, *KENH)]
			cap += [(f"{dim} {k or 'mọi'}", goi(ls.get_matrix, dim, k), kv_mt(w, dim, d, k)) for dim in ("khach", "hang",
				"tinh") for k in (None, *KENH)]
			cap += [(f"tham chiếu {m:02d}/{y} {k or 'mọi'}", goi(ls.get_month_ref, y, m, k), kv_ref(w, y, m, k, d))
				for y, m in ref for k in (None, *KENH)]
		so_nhieu(f"{nhan} — {d}: get_overview / get_matrix ×3 / get_month_ref, mọi kênh = kỳ vọng", cap)


def phan_k1():
	print("\nK1. Mốc 2026-05: tháng 05/2026 có cả số cũ lẫn hoá đơn mới → source 'ghep'")
	w = S.world(cutover="2026-05")
	quen()
	tron_bo(w, "mốc 2026-05", (D(2026, 10, 27), D(2026, 12, 15)))
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
		r = goi(ls.get_month_ref, 2026, 5)
		r2, r3 = goi(ls.get_month_ref, 2027, 5), goi(ls.get_month_ref, 2026, 4)
	m = {x["period"]: x for x in p["months"]}
	ban_moi = R(nl(w, D(2026, 5, 1), D(2026, 5, 31))["total"]["sales"])
	c("05/2026: source ghep, bán ra = 62 triệu (số cũ, BAN_RA) + số mới của tháng", m["2026-05"]["source"] == "ghep"
		and m["2026-05"]["sales"] == F.BAN_RA["2026-05"] + ban_moi and ban_moi > 0)
	c("06/2026 trở đi: moi; trước 05/2026: cu", m["2026-06"]["source"] == "moi" and m["2026-04"]["source"] == "cu")
	c("meta.late chỉ còn 06/2026 (15 triệu bán ra, 6 triệu trả về)", p["meta"]["late"] == {"first": "2026-06",
		"last": "2026-06", "sales": 15_000_000, "returns": 6_000_000, "net": 9_000_000})
	c("get_month_ref 05/2026: this = cả tháng (số cũ + số mới), ly = 05/2025", r["this"]["sales"] == m["2026-05"]["sales"]
		and r["ly"]["sales"] == F.BAN_RA["2025-05"])
	c("… có cả hoá đơn mới → mixed = true: this của 05/2026, ly của 05/2027; tháng chỉ có số cũ (04/2026, 05/2025) không có khoá",
		r["this"].get("mixed") is True and r2["ly"].get("mixed") is True and not any("mixed" in x for x in (r["ly"], r3["this"],
			r3["ly"])), (r, r2, r3))
	# Tháng của hệ thống cũ mà trên ERPNext chỉ có một hoá đơn trả hàng, không bán gì: cũng là số cộng của hai hệ thống
	d = D(2026, 10, 27)
	with S.on_day(d):
		truoc = goi(ls.get_month_ref, 2026, 2)["this"]
	chen_hd(w, "SI-LSBC-TRA", D(2026, 2, 10), [("MH05", 10, 600_000)], tra=True)
	with S.on_day(d):
		r = goi(ls.get_month_ref, 2026, 2)
	so("02/2026 thêm một hoá đơn trả hàng trên ERPNext = kỳ vọng", r, kv_ref(w, 2026, 2, None, d))
	c("… bán ra giữ nguyên, trả về thêm 600.000, mixed = true (trước đó không có khoá)", "mixed" not in truoc
		and r["this"] == {**truoc, "returns": truoc["returns"] + 600_000, "net": truoc["net"] - 600_000, "mixed": True}, (truoc, r))


def phan_k2():
	print("\nK2. Mốc 2026-02: 03, 04/2026 là tháng hở (sau mốc, trước tháng hệ thống mới bán đều) — không liệt kê")
	w = S.world(cutover="2026-02")
	quen()
	tron_bo(w, "mốc 2026-02")
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
	m = [x["period"] for x in p["months"]]
	nam = {y["fy"]: y for y in p["years"]}
	c("không có 2026-03, 2026-04; 2026-02 (cu) rồi 2026-05 (moi); meta.gap = hai tháng đó", "2026-03" not in m
		and "2026-04" not in m and m[m.index("2026-02") + 1] == "2026-05" and p["meta"]["gap"] == ["2026-03", "2026-04"])
	c("NTC 2025–26 có tháng hở → không complete, growth null; 2024–25 vẫn complete + growth",
		not nam[2025]["complete"] and nam[2025]["growth_pct"] is None and nam[2024]["complete"]
		and nam[2024]["growth_pct"] == 10.6)
	c("meta.late = 03 → 06/2026", (p["meta"]["late"] or {}).get("first") == "2026-03"
		and p["meta"]["late"]["last"] == "2026-06")
	mua = {x["tet_year"]: x for x in p["seasons"]}
	c("mùa 2026 (11/2025 → 02/2026) vẫn complete, có tăng trưởng; tổng trả về (11/2025 → 10/2026) thiếu 03, 04/2026 →"
		" không có tỷ lệ trả; mùa 2025 (→ 10/2025) có", mua[2026]["complete"] and mua[2026]["growth_pct"] is not None
		and mua[2026]["returns_gap"] == ["2026-03", "2026-04"] and mua[2026]["return_rate"] is None
		and mua[2025]["returns_gap"] == [] and mua[2025]["return_rate"] is not None, mua)
	with S.on_day(D(2026, 10, 27)):
		r = {t: goi(ls.get_month_ref, int(t[:4]), int(t[5:])) for t in ("2026-02", "2026-03", "2026-04", "2026-05", "2027-03")}
	c("get_month_ref 03, 04/2026 (tháng hở, năm trước có số cũ): meta.gap = true, this null; 02, 05/2026 và 03/2027 (năm trước"
		" chính là tháng hở → ly null): không có khoá gap", [(t, x["meta"].get("gap"), x["this"] is None, x["ly"] is None)
		for t, x in r.items()] == [("2026-02", None, False, False), ("2026-03", True, True, False), ("2026-04", True, True,
		False), ("2026-05", None, True, False), ("2027-03", None, True, True)] and "gap" not in r["2026-05"]["meta"], r)


def phan_k3():
	print("\nK3. Số cũ chưa bật trong báo cáo (ls_in_reports = 0) + BC Settings khai riêng Tết 2026 = 29/01")
	w = S.world(publish=False, tet_dates={2026: "2026-01-29"})
	quen()
	tron_bo(w, "chưa bật + Ngày Tết riêng", (D(2026, 10, 27), D(2027, 3, 5)))
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
		r = goi(ls.get_month_ref, 2026, 3)
	mua = {x["tet_year"]: x for x in p["seasons"]}
	c("tab Lịch sử vẫn có số (available() không phụ thuộc công tắc); get_month_ref available false, ly / this null",
		p["meta"]["available"] and bo(r) == rong_ref(2026, 3, None))
	c("mùa 2026 theo BC Settings: 11/2025 → 01/2026 (Tết 29/01); năm không khai → bảng dựng sẵn (2025: 29/01/2025)",
		[x["period"] for x in mua[2026]["months"]] == ["2025-11", "2025-12", "2026-01"] and mua[2026]["tet_date"]
		== "2026-01-29" and mua[2025]["tet_date"] == "2025-01-29" and mua[2024]["tet_date"] == "2024-02-10")
	return w


def phan_l(w):
	print("\nL. Chưa có số cũ dùng được → payload rỗng đúng mẫu, không lỗi, chỉ câu SELECT")
	d0 = D(2026, 10, 27)

	def rong_het(nhan) -> None:
		with S.on_day(d0):
			cap = [(f"tổng quan {k or 'mọi'}", goi(ls.get_overview, k), rong_tq(k, d0)) for k in (None, "npp")]
			cap += [(dim, goi(ls.get_matrix, dim, "mt"), rong_mt(dim, "mt")) for dim in ("khach", "hang", "tinh")]
			cap += [("tham chiếu", goi(ls.get_month_ref, 2026, 3, "dulich"), rong_ref(2026, 3, "dulich"))]
		so_nhieu(f"{nhan}: get_overview / get_matrix / get_month_ref = payload rỗng", cap)

	frappe.db.set_single_value("BC Settings", "ls_in_reports", 1)
	for x in ("2026-13", "2026-4", " 2026-04", "2026-04\n", "0000-04", "abcd-ef", ""):
		frappe.db.set_single_value("BC Settings", "ls_cutover", x)
		rong_het(f"mốc {x!r}")
	frappe.db.set_single_value("BC Settings", "ls_cutover", "2026-04")
	goc = frappe.get_meta

	class Meta:
		def __init__(self, m):
			self.m = m

		def has_field(self, f):
			return f != "ls_cutover" and self.m.has_field(f)

		def __getattr__(self, ten):
			return getattr(self.m, ten)

	frappe.get_meta = lambda dt, cached=True: Meta(goc(dt))
	try:
		rong_het("thiếu field ls_cutover trong meta BC Settings (chưa bench migrate)")
	finally:
		frappe.get_meta = goc
	with S.on_day(d0):
		c("meta đủ lại → có số", goi(ls.get_overview)["meta"]["available"])
	frappe.db.sql("DELETE FROM `tabBC Sales History`")
	rong_het("bảng số cũ rỗng (chưa nạp)")
	for dt in ("BC Sales History", "BC Sales History Customer", "BC Sales History Item"):
		drop_doctype(dt)
	rong_het("ba bảng BC Sales History* bị xoá")


def phan_k4():
	print("\nK4. Không có hoá đơn mới nào: chỉ số cũ")
	w = S.world(live=False)
	quen()
	tron_bo(w, "không hoá đơn mới")
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
	c("months 2023-01 → 2026-04 (cu); năm 2026–27 không có (không tháng nào có số); late vẫn có; gap = 05 → 10/2026",
		[x["period"] for x in p["months"]] == thang_ds("2023-01", "2026-04") and [y["fy"] for y in p["years"]]
		== [2022, 2023, 2024, 2025] and p["meta"]["late"]["sales"] == 77_000_000
		and p["meta"]["gap"] == thang_ds("2026-05", "2026-10") and p["meta"]["last"] == "2026-04")
	mua = {x["tet_year"]: x for x in p["seasons"]}
	c("mùa 2026: trả về thiếu 05 → 10/2026 (kể cả tháng đang chạy), không có tỷ lệ trả",
		mua[2026]["returns_gap"] == thang_ds("2026-05", "2026-10") and mua[2026]["return_rate"] is None, mua[2026])
	with S.on_day(D(2026, 10, 27)):
		r = {t: goi(ls.get_month_ref, int(t[:4]), int(t[5:]))["meta"].get("gap") for t in ("2026-05", "2026-10", "2026-11")}
	c("get_month_ref 05, 10/2026: meta.gap = true (hệ thống mới chưa bán gì); 11/2026 là tháng chưa tới → không ghi",
		r == {"2026-05": True, "2026-10": True, "2026-11": None}, r)


def phan_k5():
	print("\nK5. Hoá đơn hệ thống mới ghi lùi ngày TRƯỚC tháng số cũ đầu tiên (05 → 12/2022): NTC 2022–23 liệt kê đủ 12 "
		"tháng nhưng không complete, mùa Tết 2023 cũng vậy")
	w = S.world()
	for i, m in enumerate(thang_ds("2022-05", "2022-12"), 1):
		chen_hd(w, f"SI-LSBC-L{i:02d}", D(int(m[:4]), int(m[5:7]), 15), [("MH05", 10 * i, 600_000 * i)]
			+ ([("MH01", 4, 600_000)] if m >= "2022-11" else []))
	tron_bo(w, "hoá đơn lùi ngày 05 → 12/2022")
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
	m = {x["period"]: x["source"] for x in p["months"]}
	nam, mua = {y["fy"]: y for y in p["years"]}, {x["tet_year"]: x for x in p["seasons"]}
	c("05 → 12/2022 có số (moi), 01/2023 là số cũ: NTC 2022–23 đủ 12 tháng trong bảng; meta.first vẫn 2023-01, gap rỗng",
		list(m)[:9] == thang_ds("2022-05", "2023-01") and [m[x] for x in list(m)[:9]] == ["moi"] * 8 + ["cu"]
		and p["meta"]["first"] == "2023-01" and p["meta"]["gap"] == [])
	c("… nhưng NTC 2022–23 không complete; 2023–24 complete, growth null (không so với năm thiếu số cũ)",
		not nam[2022]["complete"] and nam[2023]["complete"] and nam[2023]["growth_pct"] is None)
	c("… mùa Tết 2023 có 11, 12/2022, 01/2023 trong khung nhưng không complete; mùa 2024 complete, growth null",
		[x["period"] for x in mua[2023]["months"]] == ["2022-11", "2022-12", "2023-01"] and not mua[2023]["complete"]
		and mua[2024]["complete"] and mua[2024]["growth_pct"] is None)
	c("… và tổng trả về mùa 2023 vẫn thiếu 11, 12/2022: vài hoá đơn mới không làm tháng đó đủ số",
		mua[2023]["returns_gap"] == ["2022-11", "2022-12"] and mua[2023]["return_rate"] is None, mua[2023])


def phan_k6():
	print("\nK6. Năm TC trùng năm dương lịch (BC Settings: tháng đầu năm TC = 1) + hàng Tết trả ở đúng tháng thứ 12 và 13 "
		"kể từ đầu mùa")
	global TC_TU
	w = S.world(fy_start_month=1)
	for i, (ngay, sl) in enumerate(((D(2026, 10, 20), 7), (D(2026, 11, 3), 5)), 1):
		chen_hd(w, f"SI-LSBC-T{i}", ngay, [("MH01", sl, sl * S.GIA["MH01"])], tra=True)
	goc, TC_TU = TC_TU, 1
	try:
		tron_bo(w, "năm TC từ tháng 1", (D(2026, 10, 27), D(2026, 12, 31), D(2027, 1, 1)))
		with S.on_day(D(2026, 10, 27)):
			truoc = {x["tet_year"]: x["returns"] for x in goi(ls.get_overview)["seasons"]}
		with S.on_day(D(2026, 12, 31)):
			p = goi(ls.get_overview)
		nam, mua = {y["fy"]: y for y in p["years"]}, {x["tet_year"]: x for x in p["seasons"]}
		c("nhãn năm là một số năm; năm 2023 bắt đầu ĐÚNG tháng số cũ đầu tiên → complete; 31/12/2026: năm 2026 chưa complete",
			[(y["label"], y["complete"]) for y in p["years"]] == [("2023", True), ("2024", True), ("2025", True),
			("2026", False)] and nam[2026]["running"] and nam[2024]["growth_pct"] is not None)
		c("trả về mùa 2026 = 12 tháng 11/2025 → 10/2026: có hàng trả 20/10/2026, không có hàng trả 03/11/2026 (của mùa 2027)",
			mua[2026]["returns"] == truoc[2026] and mua[2027]["returns"] - truoc.get(2027, 0) >= 5 * S.GIA["MH01"]
			and any(x["date"] == D(2026, 10, 20) for x in w.live), (mua[2026]["returns"], truoc))
		with S.on_day(D(2027, 1, 1)):
			nam = {y["fy"]: y for y in goi(ls.get_overview)["years"]}
		c("01/01/2027: năm 2026 complete, growth so 2025; năm 2027 đang chạy", nam[2026]["complete"]
			and nam[2026]["growth_pct"] == tang(nam[2026]["sales"], nam[2025]["sales"]) and nam[2027]["running"])
	finally:
		TC_TU = goc


def phan_k7():
	print("\nK7. Mốc 2026-03 + MỘT hoá đơn lẻ lùi ngày 15/08/2025: tháng hở 04/2026 không được tính là 'bán 0 đồng'")
	w = S.world(cutover="2026-03")
	chen_hd(w, "SI-LSBC-R1", D(2025, 8, 15), [("MH05", 3, 180_000)])
	tron_bo(w, "mốc 2026-03 + hoá đơn lẻ 08/2025", (D(2026, 10, 27), D(2027, 5, 10)))
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
		mt = goi(ls.get_matrix, "khach")
	m = {x["period"]: x for x in p["months"]}
	nam = {y["fy"]: y for y in p["years"]}
	c("meta.gap = [2026-04], tháng đó không liệt kê; 08/2025 = số cũ + hoá đơn lẻ (ghep)", p["meta"]["gap"]
		== ["2026-04"] and "2026-04" not in m and m["2025-08"]["source"] == "ghep"
		and m["2025-08"]["sales"] == F.BAN_RA["2025-08"] + 180_000 and m["2025-07"]["source"] == "cu")
	c("NTC 2025–26 thiếu một tháng → không complete, growth null (không so 11 tháng với 12 tháng); bảng khách cũng vậy",
		not nam[2025]["complete"] and nam[2025]["growth_pct"] is None and nam[2024]["growth_pct"] == 10.6
		and [y["complete"] for y in mt["meta"]["years"]] == [False, True, True, False, False])
	frappe.db.set_single_value("BC Settings", "ls_cutover", "2025-09")
	w.cutover = "2025-09"
	chen_hd(w, "SI-LSBC-R2", D(2025, 12, 15), [("MH01", 2, 300_000)])
	chen_hd(w, "SI-LSBC-R3", D(2026, 1, 20), [("MH05", 900, 54_000_000)], tra=True)
	tron_bo(w, "mốc 2025-09 + hoá đơn lẻ hàng Tết 12/2025, trả hàng 01/2026")
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
	c("cả mùa Tết 2026 nằm trong tháng hở: một hoá đơn lẻ hàng Tết 12/2025 có trong bảng tháng, nhưng không mở ra mùa 2026",
		[x["tet_year"] for x in p["seasons"]] == [2023, 2024, 2025]
		and {x["period"]: x["sales"] for x in p["months"]}["2025-12"] == 300_000)
	c("tháng chỉ có hàng trả (54 triệu, 01/2026) vẫn là tháng hở: bán đều xét theo bán ra, không theo trả hàng",
		p["meta"]["gap"] == thang_ds("2025-10", "2026-04"), p["meta"]["gap"])


def phan_k8():
	print("\nK8. Mốc 2026-01 + hoá đơn lẻ TRONG tháng hở (15/03/2026) và nhiều năm trước số cũ (15/06/2019)")
	w = S.world(cutover="2026-01")
	truoc = {}
	with S.on_day(D(2026, 10, 27)):
		truoc = {dim: goi(ls.get_matrix, dim)["rows"] for dim in ("khach", "hang", "tinh")}
	chen_hd(w, "SI-LSBC-X1", D(2019, 6, 15), [("MH05", 2, 120_000), ("MH01", 1, 150_000)])
	with S.on_day(D(2026, 10, 27)):
		sau_ = {dim: goi(ls.get_matrix, dim)["rows"] for dim in ("khach", "hang", "tinh")}
	c("hoá đơn lẻ 2019 không mở năm nào: ba bảng y như khi chưa có nó", sau_ == truoc)
	chen_hd(w, "SI-LSBC-X2", D(2026, 3, 15), [("MH05", 2, 120_000)])
	tron_bo(w, "mốc 2026-01 + hoá đơn lẻ 06/2019, 03/2026")
	with S.on_day(D(2026, 10, 27)):
		p = goi(ls.get_overview)
	m = {x["period"]: x for x in p["months"]}
	nam, mua = {y["fy"]: y for y in p["years"]}, {x["tet_year"]: x for x in p["seasons"]}
	c("gap = 02 → 04/2026; 03/2026 vẫn hiện số lẻ của nó (moi, 120.000 đ) nhưng không tính là đủ số", p["meta"]["gap"]
		== ["2026-02", "2026-03", "2026-04"] and m["2026-03"]["sales"] == 120_000 and m["2026-03"]["source"] == "moi"
		and "2026-02" not in m and "2026-04" not in m)
	c("năm đầu là 2022–23, meta.first 2023-01; NTC 2025–26 không complete nhưng có cộng 120.000 đ của tháng hở",
		min(nam) == 2022 and p["meta"]["first"] == "2023-01" and not nam[2025]["complete"] and nam[2025]["sales"]
		== sum(F.BAN_RA[t] for t in thang_ds("2025-05", "2026-01")) + 120_000)
	c("mùa Tết 2026 (11/2025 → 02/2026) có tháng hở → không complete, growth null; mùa 2025 complete",
		not mua[2026]["complete"] and mua[2026]["growth_pct"] is None and mua[2025]["complete"]
		and [x["period"] for x in mua[2026]["months"]] == ["2025-11", "2025-12", "2026-01"])


def phan_k9():
	print("\nK9. Mốc 2024-04, hệ thống mới từ 05/2026: hai năm không có số; mùa Tết tính từ tháng 10")
	global MUA_TU
	w = S.world(cutover="2024-04", tet_season_start_month=10)
	quen()
	goc, MUA_TU = MUA_TU, 10
	try:
		tron_bo(w, "mốc 2024-04, mùa Tết từ tháng 10", (D(2026, 10, 27), D(2027, 5, 10)))
		with S.on_day(D(2027, 5, 10)):
			p = goi(ls.get_overview)
	finally:
		MUA_TU = goc
	nam, mua = {y["fy"]: y for y in p["years"]}, {x["tet_year"]: x for x in p["seasons"]}
	c("chỉ liệt kê năm có tháng đủ số: 2022–23, 2023–24, 2026–27, 2027–28; gap = 24 tháng 05/2024 → 04/2026",
		list(nam) == [2022, 2023, 2026, 2027] and p["meta"]["gap"] == thang_ds("2024-05", "2026-04"))
	c("NTC 2026–27 và 2023–24 đều complete nhưng không liền nhau → growth null", nam[2026]["complete"]
		and nam[2023]["complete"] and nam[2026]["growth_pct"] is None)
	c("meta.season_start_month = 10; mùa 2024 = 10/2023 → 02/2024, mùa 2027 = 10/2026 → 02/2027, đều complete, growth null",
		p["meta"]["season_start_month"] == 10 and list(mua) == [2023, 2024, 2027]
		and [x["period"] for x in mua[2024]["months"]] == thang_ds("2023-10", "2024-02")
		and [x["period"] for x in mua[2027]["months"]] == thang_ds("2026-10", "2027-02")
		and mua[2024]["complete"] and mua[2027]["complete"] and mua[2027]["growth_pct"] is None)
	frappe.db.set_single_value("BC Settings", "ls_cutover", "2022-12")
	w.cutover = "2022-12"
	quen()
	MUA_TU = 10
	try:
		tron_bo(w, "mốc 2022-12, trước cả tháng số cũ đầu tiên: không lỗi, chỉ còn số mới")
	finally:
		MUA_TU = goc


def phan_k10():
	print("\nK10. Hoá đơn kiểu lạ: khách chỉ có trả hàng, nửa đồng, hoá đơn không ghi nhóm khách, nửa hộp")
	w = S.world()
	with S.on_day(D(2026, 10, 27)):
		truoc = goi(ls.get_overview)
	ten = "Khách thử chỉ trả"
	_KHACH[ten] = {"name": ten, "customer_name": ten, "customer_group": "Khách lẻ"}
	insert("Customer", territory="Việt Nam", **_KHACH[ten])
	w.customer_group[ten], w.customer_name[ten] = "Khách lẻ", ten
	chen_hd(w, "SI-LSBC-Y1", D(2026, 10, 5), [("SP-THU-0009", 1, 70_000)], khach=ten, tra=True)
	chen_hd(w, "SI-LSBC-Y2", D(2026, 10, 6), [("MH05", 1, Decimal("250000.5"))], nhom=None)
	chen_hd(w, "SI-LSBC-Y3", D(2026, 10, 7), [("MH06", Decimal("2.5"), 225_000)], nhom=None)
	tron_bo(w, "hoá đơn kiểu lạ")
	with S.on_day(D(2026, 10, 27)):
		p, kh, hg = goi(ls.get_overview), goi(ls.get_matrix, "khach"), goi(ls.get_matrix, "hang")
	x = {y["customer_id"]: y for y in kh["rows"]}.get(ten) or {}
	c("khách chỉ có một hoá đơn trả 70.000 đ: có dòng, bán ra 0, thực bán −70.000", x.get("sales") == [0] * 5
		and x.get("net") == [0, 0, 0, 0, -70_000], x)
	a, b = truoc["years"][-1], p["years"][-1]
	c("hoá đơn 250.000,5 đ + 225.000 đ: Bán ra tăng 475.001 (nửa đồng tròn lên), trả về tăng 70.000", b["sales"]
		- a["sales"] == 475_001 and b["returns"] - a["returns"] == 70_000, (b["sales"] - a["sales"], b["returns"]))
	c("hoá đơn không ghi nhóm khách vào kênh 'khac', bốn kênh kia không đổi", b["by_channel"]["khac"]
		- a["by_channel"]["khac"] == 475_001 and all(b["by_channel"][k] == a["by_channel"][k] for k in KENH[:4]))
	hop = {y["item_code"]: y["qty"][-1] for y in hg["rows"]}["MH06"]
	c("bán 2,5 hộp MH06: số hộp giữ phần lẻ .5", hop % 1 == 0.5, hop)


def phan_k11():
	print("\nK11. Khách, mã hàng đổi tên trên hệ thống mới rồi \"Khớp lại\": số cũ và số mới vẫn chung một dòng")
	w = S.world()
	quen()
	cu, moi, ma_cu, ma_moi = "NPP Thử Nghiệm A", "Khách thử đã đổi tên", "MH05", "SP-THU-0005"
	# Như frappe.rename_doc: đổi khoá chính, sửa mọi ô Link bằng set_value; ERPNext đổi theo customer_name / item_code
	frappe.db.sql("UPDATE `tabCustomer` SET name = %s, customer_name = %s WHERE name = %s", (moi, moi, cu))
	frappe.db.sql("UPDATE `tabItem` SET name = %s, item_code = %s WHERE name = %s", (ma_moi, ma_moi, ma_cu))
	for dt, o, a, b in (("Sales Invoice", "customer", cu, moi), ("BC Sales History Customer", "customer", cu, moi),
			("Sales Invoice Item", "item_code", ma_cu, ma_moi), ("BC Sales History Item", "item", ma_cu, ma_moi)):
		frappe.db.set_value(dt, {o: a}, o, b, update_modified=False)
	frappe.session.user = ADMIN
	with frappe.fake_request(cmd="bc.api.ls_nap.rematch"):
		kq = ls_nap.rematch()
	frappe.session.user = VIEWER
	w.links["customers"][cu], w.links["items"][ma_cu] = moi, ma_moi
	w.customer_group[moi], w.customer_name[moi] = w.customer_group.pop(cu), moi
	w.item_group[ma_moi], w.item_name[ma_moi] = w.item_group.pop(ma_cu), w.item_name.pop(ma_cu)
	w.live = [dict(x, customer=moi if x["customer"] == cu else x["customer"],
		item_code=ma_moi if x["item_code"] == ma_cu else x["item_code"]) for x in w.live]
	w.derive()
	c("Khớp lại: không đổi liên kết nào", kq["customers"]["changed"] == kq["items"]["changed"] == 0, kq)
	tron_bo(w, "khách và mã hàng đã đổi tên")
	with S.on_day(D(2026, 10, 27)):
		kh, hg = goi(ls.get_matrix, "khach")["rows"], goi(ls.get_matrix, "hang")["rows"]
	x = [y for y in kh if cu in (y["customer"], y["customer_id"]) or y["customer_id"] == moi]
	z = [y for y in hg if ma_cu == y["item_code"] or y["item_code"] == ma_moi]
	c("… khách đó, mã đó: đúng một dòng, có cả năm cũ lẫn năm đang chạy", [len(x), len(z)] == [1, 1]
		and all(x[0]["sales"]) and all(z[0]["sales"]) and not (x[0]["old_only"] or z[0]["old_only"]), (x, z))


def phan_k12():
	print("\nK12. Dòng số cũ ghi sai ngày: 11/2009, 06/2021 và một dòng 9 tỷ ở 12/2022 — số cũ vẫn bắt đầu từ 01/2023")
	w = S.world(them=F.LE)
	quen()
	tron_bo(w, "dòng lẻ trước 01/2023", (D(2026, 10, 27), D(2027, 5, 10)), ref=((2022, 12), (2023, 1), (2023, 12),
		(2021, 6), (2022, 6), (2009, 11), (2010, 11), (2026, 4)))
	with S.on_day(D(2026, 10, 27)):
		p, r, r2 = goi(ls.get_overview), goi(ls.get_month_ref, 2022, 12), goi(ls.get_month_ref, 2023, 12)
	nam, mua = {y["fy"]: y for y in p["years"]}, {x["tet_year"]: x for x in p["seasons"]}
	c("không có năm 2009 → 2021; NTC 2022–23 chỉ 4 tháng (8.820 triệu, không cộng 9 tỷ), không complete → growth"
		" 2023–24 null; 2024–25 vẫn 10,6 %", list(nam) == [2022, 2023, 2024, 2025, 2026]
		and nam[2022]["sales"] == F.NAM_TC[2022] and not nam[2022]["complete"] and nam[2023]["growth_pct"] is None
		and nam[2024]["growth_pct"] == 10.6,
		[(y["fy"], y["sales"], y["complete"], y["growth_pct"]) for y in p["years"]])
	c("months bắt đầu 2023-01, meta.first 2023-01, gap rỗng; mùa Tết 2023 chỉ có 01/2023, không complete",
		p["months"][0]["period"] == p["meta"]["first"] == "2023-01" and p["meta"]["gap"] == [] and min(mua) == 2023
		and [x["period"] for x in mua[2023]["months"]] == ["2023-01"] and not mua[2023]["complete"])
	c("meta.early = ba dòng lẻ: 11/2009 → 12/2022, 9.005 triệu bán ra, 0,5 triệu trả về", p["meta"]["early"] == {
		"first": "2009-11", "last": "2022-12", "sales": 9_005_000_000, "returns": 500_000, "net": 9_004_500_000},
		p["meta"]["early"])
	c("get_month_ref 12/2022 (tháng của dòng lẻ): this và ly đều null; 12/2023: ly (12/2022) null, this có số",
		r["meta"]["available"] and r["this"] is None and r["ly"] is None and r2["ly"] is None
		and r2["this"]["sales"] == F.BAN_RA["2023-12"], (r, r2))


def phan_k13():
	print("\nK13. Hệ thống mới có hoá đơn TO, có tháng chạy thử trước mốc 2026-02: khoảng trống 03, 04/2026 vẫn là tháng"
		" hở")
	w = S.world(cutover="2026-02")
	quen()
	with S.on_day(D(2026, 10, 27)):
		thuong = [x["sales"] for x in goi(ls.get_overview)["months"] if x["source"] == "moi"]
	to = max(thuong)
	hop = ["2026-03", "2026-04"]

	def kiem(nhan):
		tron_bo(w, nhan)
		with S.on_day(D(2026, 10, 27)):
			p = goi(ls.get_overview)
		nam = {y["fy"]: y for y in p["years"]}
		c(f"… gap vẫn {hop}, không liệt kê hai tháng đó; NTC 2025–26 không complete, growth null",
			p["meta"]["gap"] == hop and not nam[2025]["complete"] and nam[2025]["growth_pct"] is None
			and not {x["period"] for x in p["months"]} & set(hop), p["meta"]["gap"])
		return {x["period"]: x["sales"] for x in p["months"]}

	chen_hd(w, "SI-LSBC-Z1", D(2025, 8, 5), [("MH05", 1_000, to)])
	th = kiem("một hoá đơn to hơn cả tháng thường, 08/2025")
	c("… 08/2025 = số cũ + hoá đơn đó", th["2025-08"] == F.BAN_RA["2025-08"] + to, th["2025-08"])
	chen_hd(w, "SI-LSBC-Z2", D(2025, 9, 5), [("MH05", 1_000, to)])
	kiem("hai tháng liền nhau, mỗi tháng một hoá đơn to (08, 09/2025): không đủ số hoá đơn")
	for i in range(1, 15):  # 14 hoá đơn trả hàng mỗi tháng: không phải hoá đơn bán, không làm tháng đó thành bán đều
		for t in (8, 9):
			chen_hd(w, f"SI-LSBC-ZT{t}-{i:02d}", D(2025, t, 10 + i), [("MH05", 1, 60_000)], tra=True)
	kiem("… thêm 14 hoá đơn trả hàng mỗi tháng: vẫn chỉ có một hoá đơn bán")
	for i in range(1, 13):  # đủ bán ra, đủ số hoá đơn (≥ 10 % tháng thường) — nhưng đứng riêng
		chen_hd(w, f"SI-LSBC-Z3-{i:02d}", D(2025, 11, i), [("MH06", 100, to // 10)])
	kiem("thêm một tháng chạy thử 11/2025 với 12 hoá đơn")


def phan_k14():
	print("\nK14. Hệ thống mới vừa chạy một tháng (05/2026), trước đó một tháng chạy thử (08/2025); mốc 2026-03")
	w = S.world(live=False, cutover="2026-03")
	quen()
	for t, n in (("2025-08", 3), ("2026-05", 4), ("2026-06", 4)):
		for i in range(1, n + 1):
			chen_hd(w, f"SI-LSBC-V{t}-{i}", D(int(t[:4]), int(t[5:7]), 3 * i), [("MH05", 10 * i, 600_000 * i)])
	for ngay, nhan in ((D(2026, 5, 20), "20/05/2026: chưa có hai tháng liền nhau → tính từ tháng bán đều CUỐI"),
			(D(2026, 6, 20), "20/06/2026: 05, 06/2026 liền nhau")):
		tron_bo(w, nhan, (ngay,))
		with S.on_day(ngay):
			p = goi(ls.get_overview)
		co = {x["period"]: x["source"] for x in p["months"]}
		c("… 04/2026 là tháng hở, từ 05/2026 đủ số; 08/2025 (chạy thử) = ghep", p["meta"]["gap"] == ["2026-04"]
			and co.get("2026-05") == "moi" and "2026-04" not in co and co["2025-08"] == "ghep"
			and p["meta"]["last"] == thang(ngay), (p["meta"]["gap"], p["meta"]["last"]))


# ═══ M. Soát mọi payload ═════════════════════════════════════════════════════
def phan_m():
	print(f"\nM. Soát {len(_GOI)} payload đã nhận: JSON thuần, kiểu số, tên khoá, tên khách, chỉ SELECT")
	hong = []
	for p in _GOI:
		try:
			if json.loads(json.dumps(p, ensure_ascii=False)) != p:
				hong.append("dump/load khác")
		except (TypeError, ValueError) as e:
			hong.append(repr(e))
	c("mọi payload JSON thuần: json.dumps không cần default=, dump → load ra y nguyên (khoá chuỗi, không tuple)",
		not hong, hong[:2])
	tien = ("sales", "returns", "net", "cum")
	sai = []

	def duyet(x, cha=None):
		if isinstance(x, dict):
			for k, v in x.items():
				yield from duyet(v, k)
				yield ("khoa", k, None)
		elif isinstance(x, list):
			for v in x:
				yield from duyet(v, cha)
		else:
			yield ("gia_tri", cha, x)

	cam = re.compile(r"employee|nhan_vien|salary|luong|lương|wage|payroll|commission|hoa_hong|sales_person|"
		r"owner|modified_by|phone|email|address|tax_id|mobile", re.I)
	khoa_cam = set()
	ten_khach = {x["name"] for x in F.du_lieu()["customers"]} | {k["name"] for k in F.SONG_KHACH} | {
		k["customer_name"] for k in F.SONG_KHACH} | {"Khách thử số không", "Khách thử chỉ trả"}
	lo_ten = []
	for p in _GOI:
		for loai, k, v in duyet(p):
			if loai == "khoa":
				if not isinstance(k, str) or cam.search(k):
					khoa_cam.add(k)
				continue
			if k in tien and not (type(v) is int):
				sai.append((k, v))
			if k in ("qty",) and not (type(v) in (int, float)):
				sai.append((k, v))
			if isinstance(v, str) and v in ten_khach and k not in ("customer", "customer_id", "customer_name"):
				lo_ten.append((k, v))
	c("tiền (sales / returns / net / cum) luôn là int (đồng); qty int hoặc float", not sai, sai[:3])
	c("không khoá nào mang tên kiểu nhân viên / lương / liên hệ", not khoa_cam, sorted(map(str, khoa_cam))[:5])
	c("tên khách CHỈ nằm dưới customer / customer_id (khoá mà lớp AI che)", not lo_ten, lo_ten[:3])
	c("mọi câu SQL các method chạy đều là SELECT, không đọc đồng hồ của DB", not _LA, _LA[:3])


# ═══ N. Cỡ thật (tiến trình con) ═════════════════════════════════════════════
NHOM_SONG_LON = {"NPP": "NPP", "MT": "Co.op", "Du lịch": "Du lịch", "Showroom": "Showroom HN", "Khác": "Khách lẻ"}
NHOM_HANG_LON = {"Hàng TTết": "Hàng Tết", "Hàng truyền thống": "Hàng truyền thống", "Sản phẩm": "Sản phẩm khác",
	"Hộp": "Sản phẩm khác"}
TINH_LON = ("Hà Nội", "Hải Phòng", "Bắc Ninh", "TP. Hồ Chí Minh", "Đà Nẵng", "Nghệ An", "Huế", "Cần Thơ", "Lào Cai")


def _chen_lon(bang: str, cot: tuple, rows: list, lo: int = 500) -> None:
	cot_sql = ", ".join(f"`{x}`" for x in cot)
	mot = "(" + ", ".join(["%s"] * len(cot)) + ")"
	for a in range(0, len(rows), lo):
		me = rows[a:a + lo]
		frappe.db.sql(f"INSERT INTO `tab{bang}` ({cot_sql}) VALUES " + ", ".join([mot] * len(me)),
			[v for r in me for v in r])


def phan_lon():
	print(f"N. Cỡ thật (DB {DB}): 150 nghìn dòng số cũ (1.800 khách, 240 mã, 01/2018 → 05/2026, mốc 2026-04) + "
		"12 nghìn hoá đơn mới (05 → 12/2026, 36 nghìn dòng hàng)")
	reset()
	bc_settings()
	for n, p, lo, hi in S.CAY_NHOM:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lo, rgt=hi,
			is_group=int(hi - lo > 1))
	for g in S.NHOM_HANG_SONG:
		insert("Item Group", name=g, item_group_name=g)
	big = F.lon()
	raw = big["raw"]
	# 1.200 khách cũ có bản ghi đang dùng cùng tên (nối được) + 300 khách chỉ có ở hệ thống mới
	khach = [(raw["custs"][i], raw["custs"][i], NHOM_SONG_LON[raw["grps"][raw["cust_g"][i]]], "Việt Nam")
		for i in range(1200)]
	khach += [(f"Khách mới thử lớn {i + 1:04d}", f"Khách mới thử lớn {i + 1:04d}", list(NHOM_SONG_LON.values())[i % 5],
		"Việt Nam") for i in range(300)]
	_chen_lon("Customer", ("name", "customer_name", "customer_group", "territory"), khach)
	hang = [(raw["items"][i], raw["items"][i], raw["item_n"][i], NHOM_HANG_LON[raw["nhoms"][raw["item_g"][i]]], "Hộp")
		for i in range(200)]
	hang += [(f"MLM{i + 1:03d}", f"MLM{i + 1:03d}", f"Hàng mới thử lớn {i + 1:03d}", ("Hàng Tết",
		"Hàng truyền thống")[i % 2], "Hộp") for i in range(20)]
	_chen_lon("Item", ("name", "item_code", "item_name", "item_group", "stock_uom"), hang)
	thu_muc = tempfile.mkdtemp(prefix="bc_ls_bc_lon_")
	try:
		t0 = time.perf_counter()
		kq = ls_nap.load_file(F.ghi_html(raw, thu_muc), cutover="2026-04")
		t_nap = time.perf_counter() - t0
	finally:
		shutil.rmtree(thu_muc, ignore_errors=True)
	c(f"nạp {kq['rows']:,} dòng ({t_nap:.1f} s): 1.200 khách + 200 mã nối được", kq["rows"] == big["totals"]["rows"]
		and kq["linked"] == {"customers": 1200, "items": 200}, kq)
	hom_nay = D(2026, 12, 15)
	hd, dong, x, so_dong = [], [], 12345, 0
	ban = tra = 0
	for q in range(8):  # mỗi khách đang dùng một hoá đơn / tháng, 3 dòng hàng; ~1/10 là trả hàng
		for j, kh in enumerate(khach):
			x = (x * 1103515245 + 12345) & 0x7FFFFFFF
			ngay = D(2026, 5 + q, 1 + x % 28)
			la_tra = 1 if x % 10 == 0 else 0
			ten = f"SI-LON-{len(hd) + 1:06d}"
			tong = 0
			for i in range(3):
				x = (x * 1103515245 + 12345) & 0x7FFFFFFF
				h = hang[x % len(hang)]
				sl = (1 + x % 40) * (-1 if la_tra else 1)
				gia = 20_000 + (x >> 8) % 50 * 1_000
				tong += sl * gia
				so_dong += 1
				dong.append((f"SII-LON-{so_dong:07d}", ten, "Sales Invoice", "items", i + 1, 1, h[0], h[2], h[3], sl, sl,
					gia, sl * gia, sl * gia, sl * gia))
			hd.append((ten, 1, ngay, kh[0], kh[1], kh[2], TINH_LON[j % len(TINH_LON)], tong, tong, la_tra, "No", "HGC"))
			if ngay <= hom_nay:
				if la_tra:
					tra -= tong
				else:
					ban += tong
	_chen_lon("Sales Invoice", ("name", "docstatus", "posting_date", "customer", "customer_name", "customer_group",
		"custom_tỉnh", "net_total", "base_net_total", "is_return", "is_opening", "company"), hd)
	_chen_lon("Sales Invoice Item", ("name", "parent", "parenttype", "parentfield", "idx", "docstatus", "item_code",
		"item_name", "item_group", "qty", "stock_qty", "rate", "amount", "net_amount", "base_net_amount"), dong)
	frappe.db.commit()
	S.set_today(hom_nay)

	def do(fn, lan=3):
		"""(payload, giây CPU của Python, giây đồng hồ — tốt nhất của `lan` lần); mỗi lần xoá sạch cache trước (kể cả
		channel_map). Ngưỡng chặt đặt ở giây CPU, giây đồng hồ chỉ chặn chậm bất thường: máy đang chạy nhiều bộ kiểm cùng
		lúc thì giây đồng hồ dài gấp ba mà code không chậm đi."""
		cpu, dong_ho, p = [], [], None
		for _i in range(lan):
			frappe.cache().store.clear()
			t0, t1 = time.process_time(), time.perf_counter()
			p = fn()
			cpu.append(time.process_time() - t0)
			dong_ho.append(time.perf_counter() - t1)
		return p, min(cpu), min(dong_ho)

	p, t, t_ = do(lambda: ls.get_overview(refresh=1))
	c(f"get_overview(): CPU < 1 s, đồng hồ < 8 s (tốt nhất 3 lần: {t:.3f} / {t_:.3f} s; {len(p['months'])} tháng, "
		f"{len(p['years'])} năm TC)", t < 1 and t_ < 8 and p["meta"]["available"] and len(p["months"]) == 108)
	m, t, t_ = do(lambda: ls.get_matrix("khach", refresh=1))
	c(f"get_matrix('khach'): CPU < 1 s, đồng hồ < 8 s (tốt nhất 3 lần: {t:.3f} / {t_:.3f} s; {len(m['rows']):,} dòng)",
		t < 1 and t_ < 8 and len(m["rows"]) > 1500)
	for nhan, fn in (("get_overview('npp')", lambda: ls.get_overview("npp", refresh=1)),
			("get_matrix('hang')", lambda: ls.get_matrix("hang", refresh=1)),
			("get_matrix('tinh')", lambda: ls.get_matrix("tinh", refresh=1)),
			("get_matrix('khach', 'npp')", lambda: ls.get_matrix("khach", "npp", refresh=1)),
			("get_month_ref(2026, 3)", lambda: ls.get_month_ref(2026, 3, refresh=1))):
		_p, t, t_ = do(fn, 1)
		print(f"  · {nhan}: CPU {t:.3f} s, đồng hồ {t_:.3f} s (đo một lần, chỉ để biết)")
	cu = [x for x in p["months"] if x["source"] == "cu"]
	moi = [x for x in p["months"] if x["source"] == "moi"]
	sau_moc = p["meta"]["late"]
	c("Σ tháng số cũ + đuôi sau mốc = tổng bán ra / trả về lúc sinh file", sum(x["sales"] for x in cu) + sau_moc["sales"]
		== big["totals"]["sales"] and sum(x["returns"] for x in cu) + sau_moc["returns"] == big["totals"]["returns"])
	c("Σ tháng số mới = tổng hoá đơn đã chèn (đến 15/12/2026)", sum(x["sales"] for x in moi) == ban
		and sum(x["returns"] for x in moi) == tra and not [x for x in p["months"] if x["source"] == "ghep"])
	c("Σ bảng khách (cả mảng) = Σ Bán ra các năm", sum(sum(x["sales"]) for x in m["rows"]) == sum(y["sales"]
		for y in p["years"]))


def chay_con() -> None:
	print(f"\nN. (tiến trình con, DB {DB_BIG})")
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
		return fn(*a)
	except Exception:  # noqa: BLE001
		c(f"{fn.__name__} chạy hết", False, traceback.format_exc())
	finally:
		frappe.session.user = VIEWER
		S.reset_today()


def chay_chinh():
	chay(phan_a)
	print(f"\nDựng thế giới thử (ls_seed.world) trên DB {DB}")
	w = S.world()
	quen()
	chay(phan_b, w)
	chay(phan_c, w)
	chay(phan_d, w)
	chay(phan_e, w)
	chay(phan_f, w)
	chay(phan_g, w)
	chay(phan_h, w)
	chay(phan_i, w)
	chay(phan_j, w)
	chay(phan_k1)
	chay(phan_k2)
	w3 = chay(phan_k3)
	if w3 is not None:
		chay(phan_l, w3)  # phá dữ liệu (xoá bảng) — sau K3
	chay(phan_k4)
	chay(phan_k5)
	for phan in (phan_k6, phan_k7, phan_k8, phan_k9, phan_k10, phan_k11, phan_k12, phan_k13, phan_k14):
		chay(phan)
	chay(phan_m)
	chay_con()


if __name__ == "__main__":
	if sys.argv[1:] == ["lon"]:
		chay(phan_lon)
	else:
		chay_chinh()
	c.done()

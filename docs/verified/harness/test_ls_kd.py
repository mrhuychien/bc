"""Bộ thử số hệ thống cũ làm KỲ SO SÁNH trong các báo cáo đang có (đặc tả §3, §5.5; r3 §1): tham số hist = 1 của bc.api.kd
(get_summary, get_channels, get_monthly, get_top_products và ba bảng bán ra get_provinces, get_item_groups, get_top_customers),
bc.api.tet (get_npp_growth, get_npp_detail, get_mt_detail, get_items), bc.api.live (get_snapshot: luỹ kế năm tài chính); phần
ghép nằm ở bc.api._ls_kd.

DB riêng: <BC_TEST_DB> (mặc định bc_test_ls_kd), dựng bằng ls_seed.world() trên lược đồ rút gọn (chỉ các bảng những method
này và bộ nạp đọc / ghi), thêm các ca khó của bo_sung(). Phép đo cỡ thật (150 nghìn dòng số cũ, bảng sản phẩm quá 300 mã)
chạy trong tiến trình con trên <BC_TEST_DB_BIG> (mặc định <BC_TEST_DB>_big).

Số kỳ vọng: viết tay (TAY_TC, TAY_TET, phần E, O – R) hoặc tính lại từ dòng TRẦN bằng ls_seed.naive_hist / naive_live và các
hàm mong_* trong file này (cửa sổ, chất lượng, cặp đủ tháng, tập dòng, thứ tự viết lại từ đặc tả) — KHÔNG gọi bc.api._ls hay
_ls_kd. "Như hôm nay" = kd.py, tet.py, live.py của commit 1705a32 (git show) nạp thành ba module riêng, chạy trên cùng DB: máy
chạy bộ thử phải có lịch sử git, không có thì trượt một dòng nói rõ. Không mạng.

Phần: A tĩnh (chữ y hệt 1705a32, _guard, chữ ký) · B năm tài chính viết tay · C hist = 0 khi số cũ đang công bố = bản
1705a32 (payload, câu SQL, khoá cache) · D mọi số của mọi dòng, chín ngày xem × hai cách so Tết · E Hàng Tết viết tay, tập
dòng, mã ẩn · F cấu hình khác (mốc, tháng chồng, năm TC, mục tiêu, loại hàng, hôm nay còn trong số cũ …; F4 ép một cặp cắt giữa
tháng) · O ngành hàng (số cũ tính vào nhóm nào), P top khách, Q tỉnh thành, R năm trước đã nằm trên ERPNext: thế giới nhỏ, số viết
tay · G cache (G2: số cũ đổi đúng lúc một request đang dở) · H quyền, dạng của hist · I bộ thu thập của Trợ lý AI · N Thời gian
thực (thẻ Phòng Chủ tịch) · K hist = 1 mà số cũ không dùng được = bản 1705a32 (ba bảng bán ra: kỳ so chỉ từ hoá đơn) · L cỡ thật +
cắt 300 dòng (tiến trình con) · M soát chung mọi payload đã nhận.

Chạy: BC_TEST_DB=bc_test_ls_kd python3 -B test_ls_kd.py       (thêm "nho": bỏ phần L; "lon": chỉ phần L, ngay trên BC_TEST_DB;
BC_TEST_GIO=1: in số giây của từng phần)
"""
import ast
import datetime
import functools
import importlib.util
import itertools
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
from fractions import Fraction

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_kd")  # DB riêng; phần cỡ thật dùng <DB>_big

import ls_seed as S  # noqa: E402  (nạp seed: sys.path, bỏ qua khi không có MariaDB)
import seed  # noqa: E402
from seed import Check, bc_settings, drop_column, drop_doctype, insert  # noqa: E402

import frappe  # noqa: E402  (giả)
import ls_fixture as F  # noqa: E402
from paths import BC_ROOT, DB  # noqa: E402

from bc.ai import collect, qa  # noqa: E402
from bc.api import kd, live, ls, ls_nap, sections, tet  # noqa: E402
from bc.bc.doctype.bc_sales_history_customer.bc_sales_history_customer import BCSalesHistoryCustomer  # noqa: E402
from bc.bc.doctype.bc_sales_history_item.bc_sales_history_item import BCSalesHistoryItem  # noqa: E402

DB_BIG = os.environ.get("BC_TEST_DB_BIG") or DB + "_big"
GOC = "1705a32"  # commit ngay trước khi có số cũ: kd.py / tet.py / live.py "như hôm nay"
D = datetime.date
MOT = datetime.timedelta(days=1)
KENH = {"npp": "NPP", "mt": "MT", "dulich": "Du lịch", "showroom": "Showroom", "khac": "Khác"}
VIEWER, ADMIN, LA = "viewer@example.com", "Administrator", "nguoi-la@example.com"
SO, KHACH_CU, HANG_CU = "BC Sales History", "BC Sales History Customer", "BC Sales History Item"
# Bảng thật các method này (và bộ nạp) đọc / ghi: dựng ngần này thay vì cả nghìn DocType → mỗi lần dựng lại DB dưới một giây
BANG = {"Customer", "Customer Group", "Item", "Item Group", "Sales Invoice", "Sales Invoice Item", "UOM Conversion Detail",
	"Version", "BC Tet Date", "BC Hidden Item", "BC Share Link", "BC AI Model Price", "BC AI Rule", SO, KHACH_CU, HANG_CU,
	"Stock Entry", "Stock Entry Detail", "Bin", "Warehouse", "Sales Order", "Purchase Receipt"}  # hàng cuối: live.get_snapshot
reset = functools.partial(seed.reset, only=BANG)
S.reset = reset  # ls_seed.world() dựng DB bằng tên này
TET = {**S.TET_SEED, 2028: "2028-01-26"}  # ngày 10/05/2027 đã cần ngày Tết 2028
c = Check()

# Mười lời gọi của tám method có sẵn cột năm trước: nhãn → (module, hàm, tham số, mảng của _guard)
CAC = {
	"tổng quan": ("kd", "get_summary", {}, "tong-quan"),
	"kênh": ("kd", "get_channels", {}, "tong-quan"),
	"theo tháng": ("kd", "get_monthly", {}, "thang"),
	"sản phẩm": ("kd", "get_top_products", {"group": "all"}, "san-pham"),
	"sản phẩm truyền thống": ("kd", "get_top_products", {"group": "traditional"}, "san-pham"),
	"sản phẩm Tết": ("kd", "get_top_products", {"group": "tet"}, "san-pham"),
	"NPP tăng trưởng": ("tet", "get_npp_growth", {}, "tet"),
	"NPP chi tiết": ("tet", "get_npp_detail", {}, "tet"),
	"siêu thị": ("tet", "get_mt_detail", {}, "tet"),
	"mã hàng Tết": ("tet", "get_items", {}, "tet"),
}
CAC_TET = tuple(CAC)[5:]  # lời gọi theo mùa Tết — cách so (lịch dương / căn theo Tết) chỉ đụng tới các lời gọi này
SAN_PHAM = tuple(CAC)[3:6]
THEO_KHACH = tuple(CAC)[6:9]
# Ba bảng bán ra (r3): bản GOC không có cột năm trước nào nên hist = 1 LUÔN thêm kỳ so, cả khi không kỳ nào chạm số cũ (lúc đó
# mọi lời gọi của CAC trả payload y như hist = 0)
BA = {
	"tỉnh": ("kd", "get_provinces", {}, "tinh-thanh"),
	"ngành hàng": ("kd", "get_item_groups", {}, "tong-quan"),
	"top khách": ("kd", "get_top_customers", {}, "tong-quan"),
	"top khách 50": ("kd", "get_top_customers", {"limit": 50}, "tong-quan"),
}
BANG_KY = {**CAC, **BA}  # mọi lời gọi có dòng số theo kỳ
# Ảnh chụp vận hành của Thời gian thực: chỉ khối fy (năm nay / cùng kỳ) có số cũ, payload dạng khác nên đứng riêng
TT = "thời gian thực"
LOI_GOI = {**BANG_KY, TT: ("live", "get_snapshot", {}, "thoi-gian-thuc")}


# ═══ Tiện ích ═════════════════════════════════════════════════════════════════
_doc_that, _doc = frappe.get_cached_doc, {}


def _doc_nho(doctype, name=None):
	"""Site thật giữ get_cached_doc trong cache tới khi doc được lưu; bộ giả đọc lại hơn trăm câu mỗi lần → nhớ giúp. Ghi một
	ô (frappe.db.set_single_value → clear_document_cache, như v16) là quên; sửa bảng con thì gọi quen()."""
	if doctype not in _doc:
		_doc[doctype] = _doc_that(doctype, name)
	return _doc[doctype]


frappe.get_cached_doc = _doc_nho
frappe.clear_document_cache = lambda doctype, name=None: _doc.pop(doctype, None)


def quen() -> None:
	"""Xoá mọi thứ nhớ giữa hai request: cache bc (payload, bảng kênh, mã ẩn) và bản BC Settings đã đọc."""
	frappe.cache().store.clear()
	_doc.clear()


def dat(**o) -> None:
	"""Đặt thẳng ô BC Settings trong DB, KHÔNG xoá cache bc (None = xoá hẳn dòng của ô: site chưa từng ghi)."""
	for k, v in o.items():
		if v is None:
			frappe.db.sql("DELETE FROM `tabSingles` WHERE doctype = 'BC Settings' AND field = %s", (k,))
			_doc.clear()
		else:
			frappe.db.set_single_value("BC Settings", k, v)


def dat_moc(w, m) -> None:
	dat(ls_cutover=m)
	w.cutover = m


class Ghi:
	"""with Ghi() as g: … → g.cau = [(câu đã gọn khoảng trắng, tham số)] của mọi frappe.db.sql trong khối."""

	def __enter__(self):
		self.cau, self.goc = [], frappe.db.sql

		def sql(*a, **k):
			self.cau.append((" ".join(str(a[0]).split()), repr((a[1:], k))))
			return self.goc(*a, **k)

		frappe.db.sql = sql
		return self

	def __exit__(self, *e):
		frappe.db.sql = self.goc
		return False


_DA_NHAN = []  # mọi payload hist = 1 đã nhận: (lời gọi, payload) — soát chung ở phần M
_CAU_LA = []  # khi hist = 1: câu SQL không phải SELECT, hay có đọc đồng hồ của DB
_DONG_HO = re.compile(r"\b(CURDATE|CURRENT_DATE|CURRENT_TIMESTAMP|NOW|SYSDATE|UTC_DATE|UTC_TIMESTAMP)\b", re.I)


def goi_tho(nhan, ban=None, **them) -> dict:
	"""Payload nguyên của một lời gọi. ban: {"kd": module, "tet": …, "live": …} khác bản đang thử; them: hist, refresh …"""
	m, ten, ts, _mang = LOI_GOI[nhan]
	tu = len(frappe.db.queries)
	p = getattr((ban or {"kd": kd, "tet": tet, "live": live})[m], ten)(**ts, **them)
	if frappe.utils.cint(them.get("hist")):
		if nhan in BANG_KY:
			_DA_NHAN.append((nhan, p))
		_CAU_LA.extend(f"{nhan}: {q}" for q in map(str, frappe.db.queries[tu:])
			if not q.lstrip().upper().startswith("SELECT") or _DONG_HO.search(q))
	return p


def bo(p) -> dict:
	"""Bỏ hai khoá run_cached thêm vào meta."""
	return {**p, "meta": {k: v for k, v in p["meta"].items() if k not in ("cached", "generated_at")}}


def goi(nhan, ban=None, **them) -> dict:
	return bo(goi_tho(nhan, ban, **them))


def mot_lan(nhan, ban=None, **them) -> tuple:
	"""Một lời gọi khi cache trống (BC Settings đã đọc sẵn, như site thật) → (payload, các câu SQL, các khoá cache đã ghi)."""
	frappe.cache().store.clear()
	frappe.get_cached_doc("BC Settings")
	with Ghi() as g:
		p = goi(nhan, ban, **them)
	return p, g.cau, sorted(frappe.cache().store)


def lech(a, b, duong="$"):
	"""Chỗ khác đầu tiên giữa payload a và kỳ vọng b (True ≠ 1, None ≠ 0; 5 = 5.0); None khi bằng nhau."""
	if isinstance(a, dict) and isinstance(b, dict):
		for k in [*b, *(k for k in a if k not in b)]:
			if k not in a or k not in b:
				return f"{duong}.{k}: " + (f"thiếu (kỳ vọng {b[k]!r:.200})" if k in b else f"thừa ({a[k]!r:.200})")
			x = lech(a[k], b[k], f"{duong}.{k}")
			if x:
				return x
		return None
	if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
		for i, (x, y) in enumerate(zip(a, b)):
			z = lech(x, y, f"{duong}[{i}]")
			if z:
				return z
		if len(a) != len(b):
			return f"{duong}: {len(a)} dòng, kỳ vọng {len(b)} — thừa / thiếu {(a if len(a) > len(b) else b)[-1]!r:.300}"
		return None
	if a is None or b is None or isinstance(a, bool) or isinstance(b, bool):
		return None if a is b else f"{duong}: {a!r}, kỳ vọng {b!r}"
	return None if a == b else f"{duong}: {a!r:.300}, kỳ vọng {b!r:.300}"


def so(nhan, thuc, kv) -> None:
	x = lech(thuc, kv)
	c(nhan, x is None, x or "")


def so_nhieu(nhan, cap) -> None:
	"""cap: [(tên, thực, kỳ vọng)] — một phép kiểm, ghi mọi chỗ lệch (không có cặp nào là trượt)."""
	sai = [f"{ten}: {x}" for ten, a, b in cap for x in [lech(a, b)] if x]
	c(nhan, not sai and bool(cap), " ‖ ".join(sai[:4]) + (f" ‖ … {len(sai)} chỗ" if len(sai) > 4 else ""))


def dong(p, khoa, gia_tri) -> dict:
	"""Dòng duy nhất của payload có khoa = gia_tri ({} khi không có, AssertionError khi nhiều hơn một)."""
	ds = [r for r in p["rows"] if r[khoa] == gia_tri]
	assert len(ds) < 2, (khoa, gia_tri, ds)
	return ds[0] if ds else {}


def lay(o, duong: str):
	"""Giá trị ở đường dẫn "meta.closed.label" của payload; None khi thiếu một khoá trên đường đi."""
	for k in duong.split("."):
		o = o.get(k) if isinstance(o, dict) else None
	return o


# ═══ Bản gốc 1705a32 ══════════════════════════════════════════════════════════
def ban_goc(tep: str):
	"""Nội dung một tệp của repo ở commit GOC; None khi không có git hay thiếu lịch sử."""
	try:
		r = subprocess.run(["git", "-C", BC_ROOT, "show", f"{GOC}:{tep}"], capture_output=True, check=False)
	except OSError:
		return None
	return r.stdout.decode("utf-8") if r.returncode == 0 else None


def nap_goc():
	"""{"kd", "tet", "live": module} dựng từ chữ của commit GOC, đứng trên _common.py của chính commit đó; None nếu thiếu git."""
	ra, dang_dung = {}, sys.modules["bc.api._common"]
	thu_muc = tempfile.mkdtemp(prefix="bc_ls_kd_goc_")
	try:
		for m in ("_common", "kd", "tet", "live"):
			chu = ban_goc(f"bc/api/{m}.py")
			if chu is None:
				return None
			tep = os.path.join(thu_muc, f"{m}_goc.py")
			with open(tep, "w", encoding="utf-8") as f:
				f.write(chu)
			spec = importlib.util.spec_from_file_location(f"{m}_goc", tep)
			ra[m] = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(ra[m])
			if m == "_common":
				sys.modules["bc.api._common"] = ra[m]  # "from bc.api._common import …" của ba module gốc lấy ở đây
	finally:
		sys.modules["bc.api._common"] = dang_dung
		shutil.rmtree(thu_muc, ignore_errors=True)
	return ra


# ═══ Kỳ vọng — viết lại từ đặc tả ═════════════════════════════════════════════
class Ca:
	"""Một lần xem: thế giới w ở ngày `ngay`; can_tet = cùng kỳ Tết căn theo Tết; tu = tháng đầu năm TC; muc_tieu = % mục
	tiêu Tết — phải đúng với BC Settings đang đặt."""

	def __init__(self, w, ngay, can_tet=False, tu=5, muc_tieu=20):
		self.w, self.d = w, D.fromisoformat(str(ngay))
		self.can_tet, self.tu, self.muc_tieu = can_tet, tu, muc_tieu


def thang(d) -> str:
	return f"{d.year:04d}-{d.month:02d}"


def cuoi_thang(nam, th) -> D:
	return D(nam, th, F.so_ngay(f"{nam}-{th:02d}"))


def lui_nam(d) -> D:
	"""Cùng ngày của năm trước (29/02 → 28/02)."""
	return D(d.year - 1, 2, 28) if (d.month, d.day) == (2, 29) else d.replace(year=d.year - 1)


def ky_tc(ca) -> dict:
	"""Ba kỳ của kd.py: năm TC đến hôm nay, cùng kỳ, cả năm TC trước."""
	dau = D(ca.d.year if ca.d.month >= ca.tu else ca.d.year - 1, ca.tu, 1)
	return {"current": (dau, ca.d), "same_period": (lui_nam(dau), lui_nam(ca.d)), "last_year": (lui_nam(dau), dau - MOT)}


def mua_tet(ca) -> dict:
	"""Mùa Tết màn đang xem: nay (đầu mùa → hôm nay, chặn ở mùng 1), truoc (cả mùa trước, đến mùng 1), cung (cùng kỳ mùa
	trước — CHƯA chặn ở mùng 1)."""
	ngay_tet = ca.w.tet
	nam = min(y for y, t in ngay_tet.items() if t >= ca.d - datetime.timedelta(days=60))
	if ca.d < D(nam - 1, 11, 1):  # giữa hai mùa: mùa vừa qua
		nam -= 1
	t, tt = ngay_tet[nam], ngay_tet[nam - 1]
	den = min(ca.d, t)
	return {"nay": (D(nam - 1, 11, 1), den), "truoc": (D(nam - 2, 11, 1), tt),
		"cung": (D(nam - 2, 11, 1), tt - (t - den) if ca.can_tet else lui_nam(den))}


def song_dau(w, nay) -> str | None:
	"""Tháng hệ thống mới BẮT ĐẦU bán đều, nhìn từ ngày `nay` (§3.1): luật viết lại ở ls_fixture, trên bán ra và số hoá
	đơn bán của từng tháng."""
	ban, hd = {}, {}
	for x in w.live:
		if x["date"] <= nay and not x["is_return"]:
			ban[thang(x["date"])] = ban.get(thang(x["date"]), 0) + x["amount"]
			hd.setdefault(thang(x["date"]), set()).add(x["invoice"])
	return F.bat_dau_deu(ban, {t: len(v) for t, v in hd.items()}, moi=True)


def chat(w, a, b, tet=False) -> dict:
	"""{used, q, est} của số cũ trong cửa sổ [a, b] — đếm từng ngày (§3.3); tet: áp quy ước tháng Tết. Có tháng mà không hệ
	thống nào có đủ số (ngoài số cũ, và hệ thống mới chưa bán đều — w.moi, đặt ở xem()) → thêm gap: các tháng đó; mốc trước
	tháng đầu của số cũ (không tháng nào được dùng) thì như chưa có số cũ, không xét."""
	ngay, ho, x = {}, [], a
	while x <= b:
		if w.first <= thang(x) <= w.cutover:
			ngay.setdefault(thang(x), []).append(x.day)
		elif w.first <= w.cutover and thang(x) not in ho and not (w.moi and thang(x) >= w.moi):
			ho.append(thang(x))
		x += MOT
	q, est = "exact", []
	for t, ds in ngay.items():
		n, mung1 = F.so_ngay(t), S.tet_days(w).get(t) if tet else None
		if len(ds) == n:
			continue
		if mung1 and ds == list(range(1, mung1 + 1)):
			q = "conv"
			continue
		est.append({"month": t, "days": len(ds), "of": n, **({"tet_day": mung1} if mung1 else {})})
	return {"used": bool(ngay), "q": "est" if est else q, "est": est, **({"gap": ho} if ho else {})}


def cap_tron(w, a, b, pa, chan=None, tet=False):
	"""Cặp đủ tháng (§3.4): ((a, c), (pa, ref), meta); None khi chưa có tháng trọn nào, hay một phía vẫn không so được."""
	den = D(b.year, b.month, 1) - MOT
	if den < a:
		return None
	ref = cuoi_thang(den.year - 1, den.month)
	ref = min(ref, chan) if chan else ref
	if ref < pa or khong_so(chat(w, a, den, tet), chat(w, pa, ref, tet)):
		return None
	so_thang = (den.year - a.year) * 12 + den.month - a.month + 1  # mọi kỳ của các báo cáo này bắt đầu từ ngày 1
	return (a, den), (pa, ref), {"to": str(den), "ref_to": str(ref), "label": f"hết T{den.month}", "months": so_thang}


def tang(nay, truoc):
	"""Kỳ trước bằng 0 hay âm (file cũ có dòng ghi ngược dấu) → không có tăng trưởng."""
	return round((nay - truoc) / truoc * 100, 1) if truoc > 0 else None


def ty_le(tu, mau):
	return round(tu / mau * 100, 1) if mau else None


_KHONG = {"sales": 0, "returns": 0, "net": 0, "qty": 0}


def gop(w, a, b, by=None, mode="old", **loc) -> dict:
	"""{khoá: {sales, returns, net, qty}} = số cũ LÀM TRÒN như khi công bố (từng dòng của bảng) + số mới; khoá None khi by=None.
	Khoá nào có dòng ở một trong hai nguồn là có mặt."""
	cu, moi = S.naive_hist(w, a, b, by=by, mode=mode, **loc), S.naive_live(w, a, b, by=by, **loc)
	cu, moi = ({None: cu["total"]}, {None: moi["total"]}) if by is None else (cu["rows"], moi["rows"])
	ra = {}
	for k in [*cu, *(k for k in moi if k not in cu)]:
		x, y = S.published(cu[k]) if k in cu else _KHONG, moi.get(k, _KHONG)
		ra[k] = {m: float(x[m] + y[m]) for m in ("sales", "returns", "net")}
		ra[k]["qty"] = S.round_boxes(Fraction(str(x["qty"])) + y["qty"])
	return ra


def tien(x) -> dict:
	"""Bốn số của một dòng doanh số; thực bán = bán ra − trả về của chính dòng đó."""
	b, t = x["sales"], x["returns"]
	return {"sales": b, "returns": t, "net": b - t, "return_rate": ty_le(t, b)}


def co_dung(cl) -> bool:
	"""Báo cáo có dính tới số cũ: một kỳ chạm số cũ, hay có tháng thiếu số giữa hai hệ thống."""
	return any(x["used"] or "gap" in x for x in cl.values())


def khong_so(*cl) -> bool:
	"""Có kỳ không đem so thẳng được: phải ước tính, hay thiếu hẳn số của tháng nào đó."""
	return any(x["q"] == "est" or "gap" in x for x in cl)


def them_meta(ca, nen, cl, cap=None, **o) -> dict:
	"""meta hôm nay + history (chất lượng từng cửa sổ) + closed khi có cặp đủ tháng."""
	return {**nen["meta"], "history": {"cutover": ca.w.cutover, "ref": cl}, **({"closed": {**cap[2], **o}} if cap else {})}


def mong_tong_quan(ca, nen):
	w, ky, muc = ca.w, ky_tc(ca), ("sales", "returns", "net")
	cl = {k: chat(w, *v) for k, v in ky.items()}
	if not co_dung(cl):
		return nen
	x = {k: tien(gop(w, *v)[None]) for k, v in ky.items()}
	uoc = khong_so(cl["current"], cl["same_period"])
	cap, o = cap_tron(w, *ky["current"], ky["same_period"][0]) if uoc else None, {}
	if cap:
		nay, truoc = (tien(gop(w, *k)[None]) for k in cap[:2])
		o = {"current": nay, "same_period": truoc, "growth": {k: tang(nay[k], truoc[k]) for k in muc}}
	meta = them_meta(ca, nen, cl, cap, **o)
	meta["growth"] = {k: None if uoc else tang(x["current"][k], x["same_period"][k]) for k in muc}
	return {"rows": [{"period": k, **x[k]} for k in ky], "meta": meta}


def mong_fy(ca, nen):
	"""Khối fy của live.get_snapshot: bán ra năm nay / cùng kỳ của Tổng quan; history, closed nằm ngay trong khối."""
	w, ky = ca.w, ky_tc(ca)
	cl = {k: chat(w, *v) for k, v in ky.items()}
	if not co_dung(cl):  # xét cả "cả năm ngoái" như Tổng quan, dù thẻ không hiện kỳ đó
		return nen
	del ky["last_year"], cl["last_year"]
	nay, truoc = (gop(w, *v)[None]["sales"] for v in ky.values())
	uoc = khong_so(*cl.values())
	cap = cap_tron(w, *ky["current"], ky["same_period"][0]) if uoc else None
	return {**nen, "sales": nay, "prev": truoc, "growth": None if uoc else tang(nay, truoc),
		"history": {"cutover": w.cutover, "ref": cl},
		**({"closed": {**cap[2], "growth": tang(*(gop(w, *k)[None]["sales"] for k in cap[:2]))}} if cap else {})}


def mong_kenh(ca, nen):
	w, ky = ca.w, ky_tc(ca)
	cl = {k: chat(w, *v) for k, v in ky.items()}
	if not co_dung(cl):
		return nen
	bang = {k: gop(w, *v, by="channel") for k, v in ky.items()}  # số cũ theo nhóm khách CŨ
	rows = [{"period": k, "channel": ten, "channel_key": x, **tien(bang[k].get(x, _KHONG))}
		for k in ky for x, ten in KENH.items()]
	cap = cap_tron(w, *ky["current"], ky["same_period"][0]) if khong_so(cl["current"], cl["same_period"]) else None
	o = {}
	if cap:
		hai = [{x: b.get(x, _KHONG) for x in KENH} for b in (gop(w, *k, by="channel") for k in cap[:2])]
		o["rows"] = [{"channel_key": x, "current": tien(hai[0][x]), "same_period": tien(hai[1][x]),
			"growth": tang(hai[0][x]["sales"], hai[1][x]["sales"])} for x in KENH]
	return {"rows": rows, "meta": them_meta(ca, nen, cl, cap, **o)}


def mong_thang(ca, nen):
	w, ky = ca.w, ky_tc(ca)
	del ky["same_period"]
	cl = {k: chat(w, *v) for k, v in ky.items()}
	if not co_dung(cl):
		return nen
	rows = []
	for k, (a, b) in ky.items():
		bang = gop(w, a, b, by="period")
		for i in range(12):
			vt = ca.tu - 1 + i
			x = bang.get(f"{a.year + vt // 12}-{vt % 12 + 1:02d}", _KHONG)
			rows.append({"period": k, "month": vt % 12 + 1, "fy_month": i + 1, "sales": x["sales"], "returns": x["returns"]})
	return {"rows": rows, "meta": them_meta(ca, nen, cl)}


def mong_san_pham(ca, nen, nhom, cat=300):
	w, la_tet, loai = ca.w, nhom == "tet", None if nhom == "all" else nhom
	if la_tet:  # đúng hai cửa sổ của câu hôm nay: cùng kỳ KHÔNG chặn thêm ở mùng 1
		m = mua_tet(ca)
		nay, truoc = m["nay"], m["cung"]
	else:
		nay, truoc = ky_tc(ca)["current"], ky_tc(ca)["same_period"]
	cl = {"current": chat(w, *nay, la_tet), "same_period": chat(w, *truoc, la_tet)}
	if not co_dung(cl):
		return nen
	uoc = khong_so(*cl.values())
	cap = cap_tron(w, *nay, truoc[0], tet=la_tet) if uoc else None
	bang = [gop(w, *k, by="item", kind=loai) for k in (nay, truoc, *(cap[:2] if cap else ()))]
	ma_cu = {k: ma for ma, k in w.keys["items"].items() if k.startswith("ls:")}  # khoá của mã cũ chưa khớp → mã cũ
	ten_cu = {x["code"]: x["name"] for x in w.fixture["items"]}
	rows = []
	for k in {k for b in bang for k in b}:
		ma = ma_cu.get(k)
		if (ma or "").startswith("(") or (ma is None and k in w.an):  # mã giả; mã đang ẩn khỏi báo cáo
			continue
		q = [b[k]["qty"] if k in b else 0 for b in bang]
		if q[0] <= 0 and q[1] <= 0:
			continue
		ten = w.item_name[k] if ma is None else ten_cu[ma]
		x = {"item_code": ma or k, "item_name": ten, "item_group": w.item_group[k] if ma is None else None,
			"old_only": ma is not None, "short_name": ten.removeprefix("Bánh đậu xanh "), "qty": q[0], "qty_sp": q[1],
			"growth_pct": None if uoc or ma else tang(q[0], q[1])}
		if cap:
			x.update(qty_closed=q[2], qty_sp_closed=q[3], growth_closed=None if ma else tang(q[2], q[3]))
		rows.append(x)
	rows.sort(key=lambda r: (r["old_only"], -r["qty"], -r["qty_sp"], r["item_code"]))
	return {"rows": rows[:cat], "meta": them_meta(ca, nen, cl, cap)}


def mong_khach(ca, nen, kenh, chi_tiet):
	"""chi_tiet: get_npp_detail / get_mt_detail; không thì get_npp_growth (last_year là CÙNG KỲ)."""
	w, m = ca.w, mua_tet(ca)
	het = m["truoc"][1]
	ky = {"this_year": m["nay"], "last_year": m["truoc"], "last_year_out": (m["cung"][0], min(m["cung"][1], het))}
	cl = {k: chat(w, *v, True) for k, v in ky.items()}
	if not co_dung(cl):
		return nen
	uoc = khong_so(cl["this_year"], cl["last_year_out"])
	cap = cap_tron(w, *m["nay"], m["truoc"][0], chan=het, tet=True) if uoc else None

	def bang(a, b):  # số cũ theo kênh HIỆN TẠI của khách, số mới theo nhóm ghi trên hoá đơn
		return gop(w, a, b, by="customer", mode="current", kind="tet", channels=kenh)

	b = {k: bang(*v) for k, v in ky.items()}
	tron = [bang(*x) for x in cap[:2]] if cap else []
	ten_cu = {k: ten for ten, k in w.keys["customers"].items() if k.startswith("ls:")}
	rows = []
	for k in {k for x in (*b.values(), *tron) for k in x}:
		nay, ca_mua, cung = (b[y].get(k, _KHONG) for y in ky)
		khac_0 = (ca_mua["net"], nay["net"], nay["sales"], nay["returns"]) if chi_tiet else (nay["net"], cung["net"])
		if not any(khac_0):
			continue
		cu = k in ten_cu
		x = {"customer": ten_cu[k] if cu else w.customer_name[k], "customer_id": k, "old_only": cu, "this_year": nay["net"]}
		if chi_tiet:
			x.update(last_year=ca_mua["net"], last_year_target=S.round_half(Fraction(ca_mua["net"]) * (100 + ca.muc_tieu) / 100),
				last_year_out=cung["net"], total_in=nay["sales"], total_return=nay["returns"],
				return_pct=ty_le(nay["returns"], nay["sales"]))
		else:
			x["last_year"] = cung["net"]
		x["growth_pct"] = None if uoc or cu else tang(nay["net"], cung["net"])
		if cap:
			p, q = (t.get(k, _KHONG)["net"] for t in tron)
			x.update(ty_closed=p, ly_closed=q, growth_closed=None if cu else tang(p, q))
		rows.append(x)
	rows.sort(key=lambda r: (r["old_only"], -r["this_year"], -r["last_year_out" if chi_tiet else "last_year"], r["customer_id"]))
	return {"rows": rows, "meta": them_meta(ca, nen, cl, cap)}


def mong_ma_tet(ca, nen):
	w, m = ca.w, mua_tet(ca)
	cl = {"this_year": chat(w, *m["nay"], True), "last_year": chat(w, *m["truoc"], True)}
	if not co_dung(cl):
		return nen
	if not cl["last_year"]["used"]:  # chỉ mùa đang xem thuộc số cũ: bảng như hôm nay, màn ghi rõ thiếu phần ở hệ thống cũ
		meta = them_meta(ca, nen, cl)
		meta["history"]["ly_boxes_all"] = None
		return {"rows": nen["rows"], "meta": meta}
	b = gop(w, *m["truoc"], by="item", kind="tet")
	noi = {x for x in w.links["items"].values() if x}  # mã đang dùng có mã cũ khớp vào, dù mã cũ đó mùa trước không bán
	rows = [{**r, "ly_net_boxes": b[r["item_code"]]["qty"] if r["item_code"] in b else 0 if r["item_code"] in noi else None}
		for r in nen["rows"]]
	meta = them_meta(ca, nen, cl)
	meta["history"]["ly_boxes_all"] = S.round_boxes(sum(Fraction(str(x["qty"])) for k, x in b.items() if k not in w.an))
	return {"rows": rows, "meta": meta}


def gon(s, bo_dau=False) -> str:
	"""Tên nhóm hàng để so: không kể hoa thường, khoảng trắng thừa; bo_dau: không kể cả dấu (đ như d)."""
	s = " ".join(unicodedata.normalize("NFC", s).split()).casefold()
	if bo_dau:
		s = "".join(x for x in unicodedata.normalize("NFD", s) if not unicodedata.combining(x)).replace("đ", "d")
	return s


def nhom_dung(w) -> dict:
	"""{khoá mã cũ: (nhóm hàng đang dùng mà số của nó tính vào, nhóm chỉ có ở hệ thống cũ không)} — r3 §1, Ngành hàng."""
	co, ra = [r[0] for r in frappe.db.sql("SELECT name FROM `tabItem Group`")], {}
	co_ma = {r[0] for r in frappe.db.sql("SELECT item_group FROM `tabItem`")}
	# "Khác" (dòng không ghi nhóm) và hai nhóm của BC Settings là nhóm đang dùng cả khi ERPNext không có nhóm tên đó
	rieng = {k: w.settings[f"{x}_item_group"] for k, x in (("tet", "tet"), ("traditional", "traditional"))}
	co += [x for x in ("Khác", *rieng.values()) if gon(x) not in {gon(y) for y in co}]

	def ung(ten):
		"""Tên y hệt; không có thì MỘT nhóm duy nhất trùng khi gọn chữ; rồi MỘT nhóm duy nhất trùng khi bỏ cả dấu."""
		cac = [[x for x in co if x == ten], *([x for x in co if gon(x, d) == gon(ten, d)] for d in (False, True))]
		return next((x[0] for x in cac if len(x) == 1), None)

	for ma, khoa in w.keys["items"].items():
		cu, loai = w.old_item_group[ma], w.kind[ma]
		if not khoa.startswith("ls:"):  # đã khớp: nhóm của Item đang dùng, nhóm cũ ghi gì cũng vậy
			ra[khoa] = w.item_group[khoa] or "Khác", False
		elif loai != "other":
			ra[khoa] = ung(rieng[loai]) or rieng[loai], False
		elif not cu or ung(cu) in {ung(x) or x for x in rieng.values()}:  # tên là nhóm Tết mà quản trị đặt "khác": không về lại Tết
			ra[khoa] = "Khác", False
		else:  # nhóm trống trên ERPNext không phải nhóm đang bán
			ten = ung(cu) or cu
			ra[khoa] = ten, ten not in co_ma and gon(ten) != gon("Khác")
	return ra


def ban_ra(w, a, b, by=None) -> dict:
	"""{khoá: đồng} BÁN RA của [a, b], số cũ + hoá đơn; by = "group": nhóm hàng đang dùng (các mã cũ của nhóm cộng xong mới tròn)."""
	if by != "group":
		return {k: x["sales"] for k, x in gop(w, a, b, by=by).items()}
	nhom, cu, ra = nhom_dung(w), {}, {}
	for k, x in S.naive_hist(w, a, b, by="item")["rows"].items():
		cu.setdefault(nhom[k][0], []).append(x["sales"])
	for x in w.live:
		if a <= x["date"] <= b and not x["is_return"]:
			ra[nhom_dong(w, x)] = ra.get(nhom_dong(w, x), 0) + x["amount"]
	return {k: S.round_half(sum(cu.get(k, ()))) + ra.get(k, 0) for k in {*cu, *ra}}


def nhom_dong(w, x) -> str:
	"""Nhóm hàng của một dòng hoá đơn: nhóm hiện tại của mã; mã không còn (hay để trống nhóm) thì nhóm ghi trên hoá đơn."""
	return w.item_group.get(x["item_code"]) or x["item_group"] or "Khác"


def mong_ba(ca, nen, by, limit=None):
	"""Ba bảng bán ra (r3 §1): ba kỳ của Tổng quan; không kỳ nào chạm số cũ thì chỉ từ hoá đơn — tăng trưởng tính thẳng, không
	history, không closed."""
	w, ky = ca.w, ky_tc(ca)
	cl = {k: chat(w, *v) for k, v in ky.items()}
	uoc = co_dung(cl) and khong_so(cl["current"], cl["same_period"])
	cap = cap_tron(w, *ky["current"], ky["same_period"][0]) if uoc else None
	khoang = [*ky.values(), *(cap[:2] if cap else ())]
	tong, bang = [ban_ra(w, *k)[None] for k in khoang], [ban_ra(w, *k, by) for k in khoang]
	cot, khoa = {"province": ("sales", "province"), "group": ("amount", "item_group"), "customer": ("amount", "customer_id")}[by]
	if by == "group":  # nhóm của hệ thống cũ mà hoá đơn của các kỳ này có đúng tên đó thì là nhóm đang dùng
		nhom = nhom_dung(w).values()
		chi_cu = {t for t, cu in nhom if cu} - {t for t, cu in nhom if not cu} - {nhom_dong(w, x) for x in w.live
			if not x["is_return"] and any(a <= x["date"] <= b for a, b in khoang)}
	ten_cu = {k: ten for ten, k in w.keys["customers"].items() if k.startswith("ls:")}
	rows = []
	for k in {k for x in bang for k in x}:
		s = [x.get(k, 0) for x in bang]
		if not any(s[:3]):
			continue
		cu = k in (chi_cu if by == "group" else ten_cu)
		x = {khoa: k, cot: s[0], "same_period": s[1], "last_year": s[2], "growth": None if uoc or cu else tang(s[0], s[1])}
		if cap:
			x.update(cur_closed=s[3], sp_closed=s[4], growth_closed=None if cu else tang(s[3], s[4]))
		if by == "province":
			x["pct"] = ty_le(s[0], tong[0])  # cả nước chưa bán đồng nào → None
		else:
			x["old_only"] = cu
		if by == "customer":
			x["customer"] = ten_cu[k] if cu else w.customer_name[k]
		rows.append(x)
	rows.sort(key=lambda r: (by == "group" and r["old_only"], -r[cot], -r["same_period"], r[khoa]))
	ra = {"rows": rows, "meta": {**nen["meta"], "compare": {**dict(zip(ky, tong)), "growth": None if uoc else tang(*tong[:2])}}}
	if by == "province":
		ra["meta"]["total"] = tong[0]
	if by == "customer":
		truoc = sorted((r for r in rows if r["same_period"] > 0), key=lambda r: (-r["same_period"], -r["last_year"], r[khoa]))
		ra["rows"] = [r for r in rows if r[cot] > 0][:limit]
		ra["ref_rows"] = [r for r in truoc[:limit] if r not in ra["rows"]]
	if co_dung(cl):
		ra["meta"]["history"] = {"cutover": w.cutover, "ref": cl}
	if cap:
		ra["meta"]["closed"] = {**cap[2], "current": tong[3], "same_period": tong[4], "growth": tang(*tong[3:])}
	return ra


MONG = {
	"tổng quan": mong_tong_quan,
	"kênh": mong_kenh,
	"theo tháng": mong_thang,
	"sản phẩm": functools.partial(mong_san_pham, nhom="all"),
	"sản phẩm truyền thống": functools.partial(mong_san_pham, nhom="traditional"),
	"sản phẩm Tết": functools.partial(mong_san_pham, nhom="tet"),
	"NPP tăng trưởng": functools.partial(mong_khach, kenh="npp", chi_tiet=False),
	"NPP chi tiết": functools.partial(mong_khach, kenh="npp", chi_tiet=True),
	"siêu thị": functools.partial(mong_khach, kenh="mt", chi_tiet=True),
	"mã hàng Tết": mong_ma_tet,
	"tỉnh": functools.partial(mong_ba, by="province"),
	"ngành hàng": functools.partial(mong_ba, by="group"),
	"top khách": functools.partial(mong_ba, by="customer", limit=8),
	"top khách 50": functools.partial(mong_ba, by="customer", limit=50),
}


def xem(w, ngay, cac=None, **cau_hinh) -> list:
	"""[(tên, payload hist = 1, kỳ vọng)] của các lời gọi ở một ngày xem; cau_hinh: như Ca. Phần không phải số của kỳ vọng
	(nhãn năm TC, mùa, cột kế hoạch …) lấy từ payload hist = 0 — phần C đã so nó với bản 1705a32."""
	ca, ra = Ca(w, ngay, **cau_hinh), []
	w.moi = song_dau(w, ca.d)
	with S.on_day(ngay):
		for nhan in cac or BANG_KY:
			ra.append((f"{nhan} {ngay}", goi(nhan, hist=1), MONG[nhan](ca, goi(nhan))))
	return ra


# ═══ Thế giới thử ═════════════════════════════════════════════════════════════
NGAY = ("2026-05-01", "2026-10-27", "2026-10-31", "2026-11-10", "2026-12-15", "2027-01-31", "2027-02-06", "2027-02-10",
	"2027-05-10")  # ngày đầu hệ thống mới · giữa hai mùa Tết · đủ tháng · mùa Tết chưa tròn tháng nào · … · sang năm TC mới


def the_gioi(**k) -> S.W:
	w = S.world(tet_dates=TET, **k)
	w.an = set()  # mã đang ẩn khỏi báo cáo (BC Hidden Item)
	quen()
	return w


def lien_ket_db() -> dict:
	return {"customers": {r[0]: r[1] or None for r in frappe.db.sql(f"SELECT customer_name, customer FROM `tab{KHACH_CU}`")},
		"items": {r[0]: r[1] or None for r in frappe.db.sql(f"SELECT item_code, item FROM `tab{HANG_CU}`")}}


def nap(w, rows=None, moc="2026-04") -> None:
	"""Nạp lại file của w.fixture (dòng `rows` nếu có) qua lõi nạp thật, đang công bố; liên kết máy tự khớp phải đúng w.links."""
	fx = w.fixture
	fx["rows"] = w.rows = fx["rows"] if rows is None else rows
	raw = F.ma_hoa(w.rows, fx["months"], fx["customers"], fx["items"], fx["grps"], fx["tinhs"], fx["nhoms"])
	thu_muc = tempfile.mkdtemp(prefix="bc_ls_kd_")
	try:
		ls_nap.load_file(F.ghi_html(raw, thu_muc), cutover=moc)
	finally:
		shutil.rmtree(thu_muc, ignore_errors=True)
	dat(ls_in_reports=1)
	assert lien_ket_db() == w.links, "liên kết sau khi nạp khác kỳ vọng viết tay"
	w.cutover, w.first = moc, F.bat_dau_deu(*F.theo_thang(w.rows))
	w.docnames = {"customers": {x["name"]: f"LSK-{i:05d}" for i, x in enumerate(fx["customers"], 1)},
		"items": {x["code"]: f"LSM-{i:05d}" for i, x in enumerate(fx["items"], 1)}}
	quen()
	w.derive()


_so_hd = itertools.count(1)


def hoa_don(w, ngay, khach, dong_hang, tra=0, nhom="", duyet=1, dau_ky="No", tinh="Hà Nội", tinh_34=None) -> str:
	"""Một hoá đơn của hệ thống mới, vào DB; vào w.live chỉ khi đã duyệt và không phải số dư đầu kỳ. dong_hang: [(mã, số hộp —
	"0.1" được —, đồng[, nhóm hàng ghi trên dòng])], âm khi trả hàng; nhom: nhóm khách ghi trên hoá đơn (mặc định: nhóm hiện
	tại của khách); tinh: tỉnh ghi trên hoá đơn, tinh_34: tên phải quy ra khi khác. Các báo cáo đọc net_total, net_amount: hai
	cột base_* ghi gấp ba để đọc nhầm là lộ."""
	ten, nhom = f"SI-KD-{next(_so_hd):04d}", w.customer_group[khach] if nhom == "" else nhom
	ngay, tong = D.fromisoformat(ngay), sum(x[2] for x in dong_hang)
	insert("Sales Invoice", name=ten, docstatus=duyet, posting_date=ngay, customer=khach, customer_name=w.customer_name[khach],
		customer_group=nhom, net_total=tong, base_net_total=3 * tong, is_return=tra, is_opening=dau_ky, company="HGC",
		**{"custom_tỉnh": tinh})
	for i, (ma, sl, tien_dong, *khac) in enumerate(dong_hang, 1):
		nhom_hang = khac[0] if khac else w.item_group[ma]
		insert("Sales Invoice Item", name=f"{ten}-{i}", parent=ten, parenttype="Sales Invoice", parentfield="items", idx=i,
			docstatus=duyet, item_code=ma, item_name=w.item_name[ma], item_group=nhom_hang, qty=sl, stock_qty=sl,
			net_amount=tien_dong, base_net_amount=3 * tien_dong)
		if duyet != 1 or dau_ky != "No":
			continue
		w.live.append({"date": ngay, "invoice": ten, "customer": khach, "customer_name": w.customer_name[khach],
			"customer_group": nhom, "item_code": ma, "item_name": w.item_name[ma], "item_group": nhom_hang,
			"amount": tien_dong, "qty": Fraction(str(sl)), "is_return": tra, "province": tinh_34 or tinh})
	return ten


def bo_hoa_don(w, *ten) -> None:
	for x in ten:
		frappe.db.sql("DELETE FROM `tabSales Invoice Item` WHERE parent = %s", (x,))
		frappe.db.sql("DELETE FROM `tabSales Invoice` WHERE name = %s", (x,))
	w.live[:] = [x for x in w.live if x["invoice"] not in ten]


# Thêm vào bộ mặc định của ls_fixture — khách cũ: (tên, nhóm cũ, nhóm của Customer đang dùng cùng tên | None = không có)
KHACH_THEM = (
	("NPP thử 51", "NPP", None),            # chỉ mua MH97, số tròn: tính tay được (TAY_TET)
	("NPP thử 52", "NPP", None),            # mùa Tết 2026: bán 20 triệu rồi trả đủ 20 triệu
	("NPP thử 53", "NPP", None),            # mùa Tết 2026: chỉ có trả về
	("NPP thử 54", "NPP", "NPP"),           # đã khớp nhưng chưa có hoá đơn nào ở hệ thống mới
	("Khách thử đổi kênh", "Khác", "NPP"),  # nhóm cũ Khác, nay thuộc NPP (NPP Thử Nghiệm D thì ngược lại: NPP → siêu thị)
	("NPP thử 55", "NPP", None),            # hai khách số y hệt nhau
	("NPP thử 56", "NPP", None),
)
# Mã cũ: (mã, tên hàng, nhóm cũ, nhóm của Item đang dùng cùng mã | None)
HANG_THEM = (
	("MH97", "Giỏ quà thử 97", "Hàng TTết", None),
	("MH96", "Bánh thử Tết mẫu 96", "Hàng TTết", "Hàng Tết"),        # đã khớp; mùa trước không bán, mùa này bán
	("(mã thử)", "Hàng thử mã giả", "Hàng TTết", None),               # mã giả thuộc hàng Tết
	("MH98", "Bánh thử 98", "Hàng truyền thống", "Hàng truyền thống"),  # đã khớp; hệ thống mới chỉ có trả về
	("MH90", "Bánh đậu xanh thử cũ 90", "Hàng truyền thống", None),   # tên có cụm phải rút ngắn
	# hai mã cũ chỉ khác hoa thường → không nối ai, dù Item SP-THU-0014 đang có
	("SP-THU-0014", "Bánh thử trùng mã một", "Hàng truyền thống", None),
	("sp-thu-0014", "Bánh thử trùng mã hai", "Hàng truyền thống", None),
	("MH93", "Kẹo thử 93", "Sản phẩm", None),                          # hai mã số y hệt nhau, mã lớn đứng trước trong file
	("MH92", "Kẹo thử 92", "Sản phẩm", None),
	("MH94", "Kẹo thử 94", "Sản phẩm", None),                          # chỉ có trả về: số hộp luôn âm
)
_TR = 1_000_000
DONG_THEM = [F.dong(t, kh, ma, round(ban * _TR), round(tra * _TR), hop) for t, kh, ma, ban, tra, hop in (
	("2024-12", "NPP thử 51", "MH97", 12, 0, 120), ("2025-01", "NPP thử 51", "MH97", 29, 2, 290),
	("2025-02", "NPP thử 51", "MH97", 0, 2.8, -28), ("2025-11", "NPP thử 51", "MH97", 30, 0, 200),
	("2025-12", "NPP thử 51", "MH97", 31, 0, 310), ("2026-01", "NPP thử 51", "MH97", 10, 0, 100),
	("2026-02", "NPP thử 51", "MH97", 17, 11, 170), ("2026-03", "NPP thử 51", "MH97", 0, 5, -50),
	("2025-11", "NPP thử 52", "MH03", 20, 0, 100), ("2026-01", "NPP thử 52", "MH03", 0, 20, -100),
	("2025-12", "NPP thử 53", "MH03", 0, 7.001, -35),
	("2024-12", "NPP thử 54", "MH96", 3, 0, 20), ("2025-11", "NPP thử 54", "MH01", 12, 0, 80),
	("2025-12", "NPP thử 54", "MH01", 10.007, 1.003, 61),
	("2025-12", "Khách thử đổi kênh", "MH02", 9.001, 0, 36), ("2026-02", "Khách thử đổi kênh", "MH02", 5, 1.001, 20),
	("2025-12", "NPP thử 55", "MH01", 4, 0, 24), ("2025-12", "NPP thử 56", "MH01", 4, 0, 24),
	("2025-11", "NPP thử 53", "(mã thử)", 1, 0, 10), ("2025-12", "NPP thử 53", "(mã thử)", 3, 0, 31),
	("2025-06", "Khách thử 001", "MH98", 50, 0, 500), ("2025-12", "Khách thử 001", "MH98", 3.1, 0, 31),
	("2025-06", "Khách thử 001", "MH90", 90, 0, 9_000), ("2025-10", "Khách thử 001", "MH90", 3.1, 0, 310),
	("2025-07", "Khách thử 001", "SP-THU-0014", 6, 0, 120), ("2025-12", "Khách thử 001", "SP-THU-0014", 1.001, 0, 7),
	("2025-07", "Khách thử 001", "sp-thu-0014", 3, 0, 60),
	("2025-08", "Khách thử 001", "MH93", 1, 0, 50), ("2025-12", "Khách thử 001", "MH93", 1, 0, 20),
	("2025-08", "Khách thử 001", "MH92", 1, 0, 50), ("2025-12", "Khách thử 001", "MH92", 1, 0, 20),
	("2025-08", "Khách thử 001", "MH94", 0, 0.5, -25),
)]


def bo_sung(w) -> None:
	"""Thêm khách, mã, dòng ở trên vào số cũ (nạp lại qua lõi nạp) và vài hoá đơn mới."""
	fx = w.fixture
	for ten, nhom, nhom_moi in KHACH_THEM:
		fx["customers"].append({"name": ten, "group": nhom, "province": "Hà Nội"})
		w.old_group[ten], F.TINH_MOI[ten], w.links["customers"][ten] = nhom, "Hà Nội", ten if nhom_moi else None
	for ma, ten, nhom, nhom_moi in HANG_THEM:
		fx["items"].append({"code": ma, "name": ten, "group": nhom, "per_carton": 10})
		w.old_item_group[ma], w.links["items"][ma] = nhom, ma if nhom_moi else None
	for ten, nhom in [(x[0], x[2]) for x in KHACH_THEM if x[2]] + [("NPP thử bán trả", "NPP")]:  # khách sau: chỉ hệ thống mới
		insert("Customer", name=ten, customer_name=ten, customer_group=nhom, territory="Việt Nam")
		w.customer_group[ten], w.customer_name[ten] = nhom, ten
	for ma, ten, _nhom, nhom in HANG_THEM:
		if nhom:
			insert("Item", name=ma, item_code=ma, item_name=ten, item_group=nhom, stock_uom="Hộp")
			w.item_group[ma], w.item_name[ma] = nhom, ten
	nap(w, [*w.rows, *DONG_THEM])
	hoa_don(w, "2026-06-10", "NPP Thử Nghiệm A", [("MH98", -4, -400_000)], tra=1)
	hoa_don(w, "2026-11-05", "NPP Thử Nghiệm A", [("MH96", 20, 4_000_000)])
	hoa_don(w, "2026-11-05", "NPP thử bán trả", [("MH01", 10, 1_500_000)])
	hoa_don(w, "2026-11-09", "NPP thử bán trả", [("MH01", -10, -1_500_000)], tra=1)
	hoa_don(w, "2026-05-20", "Khách thử 001", [("MH05", "0.1", 6_000), ("MH11", "0.7", 17_500)])  # số hộp lẻ
	hoa_don(w, "2026-11-08", "KH-THU-0101", [("MH01", "0.3", 45_000)])
	hoa_don(w, "2026-07-07", "Khách thử 003", [("MH06", 3, 270_000)], nhom=None)  # hoá đơn không ghi nhóm khách → kênh Khác
	hoa_don(w, "2026-11-06", "NPP Thử Nghiệm D", [("MH01", 6, 900_000)], nhom="NPP")  # ghi NPP dù khách nay thuộc Co.op


# ═══ A. Tĩnh ══════════════════════════════════════════════════════════════════
def cac_khoi(chu: str) -> dict:
	"""{tên hàm | chữ của câu lệnh cấp cao nhất: chữ nguyên văn (kèm decorator)}, bỏ docstring của module."""
	dong_chu, ra = chu.split("\n"), {}
	for n in ast.parse(chu).body:
		if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
			continue
		dau = min([n.lineno, *(x.lineno for x in getattr(n, "decorator_list", []))])
		van = "\n".join(dong_chu[dau - 1:n.end_lineno])
		ra[getattr(n, "name", van)] = van
	return ra


def bo_hist(chu: str) -> tuple:
	"""Chữ của một method → (cây cú pháp sau khi bỏ docstring, tham số cuối hist = 0 và khối `if cint(hist): … return …` ngay
	trước câu return cuối; bỏ được đúng các thứ đó không)."""
	f = ast.parse(chu).body[0]
	f.body = f.body[1:] if ast.get_docstring(f) else f.body
	khoi, ts = f.body[-2], f.args
	dung = (ts.args[-1].arg == "hist" and ast.unparse(ts.defaults[-1]) == "0" and isinstance(khoi, ast.If) and not khoi.orelse
		and ast.unparse(khoi.test) == "cint(hist)" and isinstance(khoi.body[-1], ast.Return))
	if dung:
		del f.body[-2], ts.args[-1], ts.defaults[-1]
	return ast.dump(f), dung


def phan_a():
	print(f"\nA. Tĩnh: ngoài mười hai method (và _fy_sales) thì kd.py, tet.py, live.py, bộ thu thập của Trợ lý AI y hệt bản {GOC}")
	def doc(tep):
		with open(os.path.join(BC_ROOT, tep), encoding="utf-8") as f:
			return f.read()

	cu = {t: ban_goc(t) for t in ("bc/api/kd.py", "bc/api/tet.py", "bc/api/live.py", "bc/ai/collect.py")}
	c(f"đọc được bản {GOC} bằng git show (KHÔNG đọc được thì phần C, I, K không so được với bản trước khi có số cũ)",
		all(cu.values()), f"git -C {BC_ROOT} show {GOC}:… lỗi — cần bản sao có lịch sử git (không phải bản nông)")
	if all(cu.values()):
		ba_ham, hai_cu = {x[1] for x in BA.values()}, ("get_daily", "get_orders")
		a, b = cac_khoi(cu["bc/api/kd.py"]), cac_khoi(doc("bc/api/kd.py"))
		c("kd: " + ", ".join(hai_cu) + " — chữ y nguyên", all(a[h] == b.get(h) for h in hai_cu),
			[h for h in hai_cu if a[h] != b.get(h)])
		f, g = (ast.parse(x["get_daily_report"]).body[0] for x in (a, b))
		del f.body[0], g.body[0]  # docstring
		chan = ast.unparse(f).replace("'end': end}", "'end': min(end, today)}").replace("'end': prev_end}", "'end': min(prev_end, today)}")
		c("kd.get_daily_report: chỉ thêm việc chưa đọc hoá đơn ghi ngày sau hôm nay (kỳ này, tháng trước), còn lại y nguyên mã cũ",
			chan == ast.unparse(g) != ast.unparse(f))
		for h in sorted(ba_ham):
			f = ast.parse(a[h]).body[0]
			f.body = f.body[1:]  # docstring được đổi
			moi, dung = bo_hist(b[h])
			c(f"kd.{h}: bỏ tham số hist và một khối `if cint(hist)` đứng ngay trước câu cuối thì còn y nguyên mã cũ", dung
				and moi == ast.dump(f), dung)
		for tep, ham, them in (("bc/api/kd.py", {"get_summary", "get_channels", "get_monthly", "get_top_products", "get_daily_report", *ba_ham}, set()),
				("bc/api/tet.py", {"get_npp_growth", "get_npp_detail", "get_mt_detail", "get_items"}, {"_co_so_cu"}),
				("bc/api/live.py", {"_fy_sales", "get_snapshot"}, set())):
			a, b = cac_khoi(cu[tep]), cac_khoi(doc(tep))
			c(f"{tep}: chỉ {', '.join(sorted(ham))} đổi, chỉ thêm import _ls_kd" + "".join(f" + {x}" for x in them),
				{k for k in a if a[k] != b.get(k)} == ham and set(b) - set(a) == {"from bc.api import _ls_kd", *them},
				({k for k in a if a[k] != b.get(k)}, set(b) - set(a)))
		c("bc/ai/collect.py: cả tệp y nguyên (bộ thu thập không biết tới hist)", cu["bc/ai/collect.py"] == doc("bc/ai/collect.py"))
	for m, tham_so in (("kd", {"get_summary": "refresh=0, hist=0", "get_channels": "refresh=0, hist=0",
			"get_monthly": "refresh=0, hist=0", "get_top_products": "group='all', refresh=0, hist=0", "get_provinces":
			"refresh=0, hist=0", "get_item_groups": "refresh=0, hist=0", "get_top_customers": "limit=8, refresh=0, hist=0"}),
			("tet", dict.fromkeys(("get_npp_growth", "get_npp_detail", "get_mt_detail", "get_items"), "refresh=0, hist=0")),
			("live", {"get_snapshot": "refresh=0, hist=0"})):
		mang = {ten: x for _m, ten, _t, x in LOI_GOI.values() if _m == m}
		for n in ast.parse(doc(f"bc/api/{m}.py")).body:
			if getattr(n, "name", None) not in tham_so:
				continue
			than = n.body[1:] if ast.get_docstring(n) else n.body
			c(f"{m}.{n.name}({tham_so[n.name]}): @frappe.whitelist() như cũ, câu đầu tiên là _guard({mang[n.name]!r})",
				ast.unparse(n.args) == tham_so[n.name] and [ast.unparse(x) for x in n.decorator_list] == ["frappe.whitelist()"]
				and ast.unparse(than[0]) == f"_guard({mang[n.name]!r})", (ast.unparse(n.args), ast.unparse(than[0])))
	cay = ast.parse(doc("bc/api/_ls_kd.py"))
	c("_ls_kd.py: không method whitelisted; chỉ luy_ke giữ cache riêng (các hàm khác nằm trong cache của chính method gọi chúng)",
		not {x.attr for x in ast.walk(cay) if isinstance(x, ast.Attribute)} & {"whitelist"} and {n.name for n in cay.body
		if isinstance(n, ast.FunctionDef) and {x.id for x in ast.walk(n) if isinstance(x, ast.Name)} & {"run_cached", "cached"}}
		== {"luy_ke"})
	return nap_goc()


# ═══ B. Năm tài chính — viết tay ══════════════════════════════════════════════
def cua(used, q="exact", *est, gap=()) -> dict:
	"""{used, q, est[, gap]} viết gọn; est: (tháng, số ngày, số ngày của tháng[, ngày mùng 1 Tết]); gap: các tháng thiếu số."""
	return {"used": used, "q": q, "est": [{"month": e[0], "days": e[1], "of": e[2], **({"tet_day": e[3]} if len(e) > 3 else {})}
		for e in est], **({"gap": list(gap)} if gap else {})}


# Bộ mặc định của ls_fixture, mốc 04/2026 — cộng tay từ bảng BAN_RA (triệu đồng; trả về = 2 % bán ra, riêng 02/2026 = 154 và
# 03/2026 = 477,4). Ngày xem → cùng kỳ (bán ra, trả về) · tháng phải chia theo ngày · cặp đủ tháng (đến, kỳ so đến, nhãn, số
# tháng, bán ra, trả về cùng kỳ). Từ 10/05/2027 kỳ so nằm trọn ở hệ thống mới: payload như hôm nay.
TAY_TC = {
	"2026-05-01": ((80, 1.6), ("2025-05", 1, 31), None),
	"2026-10-27": ((15_850, 317), ("2025-10", 27, 31), ("2026-09-30", "2025-09-30", "hết T9", 5, 13_150, 263)),
	"2026-10-31": ((16_250, 325), None, None),
	"2026-11-10": ((17_750, 355), ("2025-11", 10, 30), ("2026-10-31", "2025-10-31", "hết T10", 6, 16_250, 325)),
	"2026-12-15": ((23_750, 475), ("2025-12", 15, 31), ("2026-11-30", "2025-11-30", "hết T11", 7, 20_750, 415)),
	"2027-01-31": ((35_010, 700.2), None, None),
	"2027-02-06": ((35_928, 733.2), ("2026-02", 6, 28), ("2027-01-31", "2026-01-31", "hết T1", 9, 35_010, 700.2)),
	"2027-02-10": ((36_540, 755.2), ("2026-02", 10, 28), ("2027-01-31", "2026-01-31", "hết T1", 9, 35_010, 700.2)),
}
CA_NAM_2025 = (43_864, 1_379.6)
TY_LE_KENH = {"npp": 48, "mt": 31, "dulich": 11, "showroom": 6, "khac": 4}  # % bán ra năm TC 2025–26 theo nhóm khách CŨ
THANG_2025 = ((2_480, 49.6), (2_400, 48), (2_480, 49.6), (2_790, 55.8), (3_000, 60), (3_100, 62), (4_500, 90),
	(6_200, 124), (8_060, 161.2), (4_284, 154), (2_170, 477.4), (2_400, 48))  # T5/2025 → T4/2026


def bon_so(ban, tra) -> dict:
	"""Bốn số của một dòng từ triệu đồng viết tay."""
	return tien({"sales": round(ban * _TR), "returns": round(tra * _TR)})


def phan_b(w):
	print("\nB. Năm tài chính, số viết tay (bộ mặc định, mốc 04/2026)")
	KHONG, CA_NAM = cua(False), cua(True)
	for ngay, (cung, est, cap) in TAY_TC.items():
		ref = {"current": KHONG, "same_period": cua(True, "est", est) if est else cua(True), "last_year": CA_NAM}
		tron = dict(zip(("to", "ref_to", "label", "months"), cap)) if cap else None
		with S.on_day(ngay):
			tq, kn, th = (goi(n, hist=1) for n in ("tổng quan", "kênh", "theo tháng"))
			sp = [goi(n, hist=1) for n in ("sản phẩm", "sản phẩm truyền thống")]
			ba = {n: goi(n, hist=1)["meta"] for n in BA}
			fy = goi(TT, hist=1)["fy"]
		ky = {r["period"]: r for r in tq["rows"]}
		nay = {k: ky["current"][k] for k in ("sales", "returns", "net")}
		dung = [("tổng quan · cùng kỳ", ky["same_period"], {"period": "same_period", **bon_so(*cung)}),
			("tổng quan · cả năm trước", ky["last_year"], {"period": "last_year", **bon_so(*CA_NAM_2025)}),
			("tổng quan · năm nay", ky["current"], {"period": "current",
				**tien(gop(w, D(2026, 5, 1), D.fromisoformat(ngay))[None])}),
			("tổng quan · tăng trưởng", tq["meta"]["growth"], {k: None if est else tang(nay[k], bon_so(*cung)[k]) for k in nay}),
			("tổng quan · số cũ", lay(tq, "meta.history"), {"cutover": "2026-04", "ref": ref}),
			("kênh · số cũ", lay(kn, "meta.history"), {"cutover": "2026-04", "ref": ref}),
			("theo tháng · số cũ", lay(th, "meta.history"), {"cutover": "2026-04",
				"ref": {"current": KHONG, "last_year": CA_NAM}}),
			("theo tháng không có cặp đủ tháng", "closed" in th["meta"], False),
			("kênh · cùng kỳ", {r["channel_key"]: r["sales"] for r in kn["rows"] if r["period"] == "same_period"},
				{k: cung[0] * p * 10_000 for k, p in TY_LE_KENH.items()}),
			("theo tháng · năm trước", [(r["month"], r["fy_month"], r["sales"], r["returns"]) for r in th["rows"]
				if r["period"] == "last_year"], [((i + 4) % 12 + 1, i + 1, round(b * _TR), round(t * _TR))
				for i, (b, t) in enumerate(THANG_2025)])]
		for p in sp:
			dung.append((f"sản phẩm {p['meta']['group']} · số cũ", lay(p, "meta.history"), {"cutover": "2026-04",
				"ref": {k: ref[k] for k in ("current", "same_period")}}))
			dung.append((f"sản phẩm {p['meta']['group']} · cặp đủ tháng", p["meta"].get("closed"), tron))
			dung.append((f"sản phẩm {p['meta']['group']} · không tăng trưởng khi ước tính", est is not None
				and any(r["growth_pct"] is not None for r in p["rows"]), False))
		nay_tron = gop(w, D(2026, 5, 1), D.fromisoformat(cap[0]))[None]["sales"] if cap else 0
		dung += [("thời gian thực · năm nay, cùng kỳ", (fy["sales"], fy["prev"]), (nay["sales"], bon_so(*cung)["sales"])),
			("thời gian thực · tăng trưởng", fy["growth"], None if est else tang(nay["sales"], bon_so(*cung)["sales"])),
			("thời gian thực · số cũ", fy.get("history"), {"cutover": "2026-04", "ref": {k: ref[k] for k in ("current",
				"same_period")}}),
			("thời gian thực · cặp đủ tháng", fy.get("closed"), {**tron, "growth": tang(nay_tron, bon_so(*cap[4:])["sales"])}
				if cap else None)]
		for n, m in ba.items():
			dung += [(f"{n} · tổng ba kỳ", m["compare"], {"current": nay["sales"], "same_period": cung[0] * _TR,
					"last_year": CA_NAM_2025[0] * _TR, "growth": None if est else tang(nay["sales"], cung[0] * _TR)}),
				(f"{n} · số cũ", m.get("history"), {"cutover": "2026-04", "ref": ref}),
				(f"{n} · cặp đủ tháng", m.get("closed"), {**tron, "current": nay_tron, "same_period": cap[4] * _TR,
					"growth": tang(nay_tron, cap[4] * _TR)} if cap else None)]
		cap_tq, cap_kn = tq["meta"].get("closed") or {}, kn["meta"].get("closed") or {}
		if cap:
			dung += [("tổng quan · cặp đủ tháng", {k: v for k, v in cap_tq.items() if k in tron}, tron),
				("tổng quan · cùng kỳ của cặp", cap_tq.get("same_period"), bon_so(*cap[4:])),
				("kênh · cặp đủ tháng", {k: v for k, v in cap_kn.items() if k != "rows"}, tron),
				("kênh · cùng kỳ của cặp", {r["channel_key"]: r["same_period"]["sales"] for r in cap_kn.get("rows", ())},
					{k: cap[4] * p * 10_000 for k, p in TY_LE_KENH.items()})]
		else:
			dung.append(("tổng quan, kênh: không có cặp đủ tháng", ["closed" in p["meta"] for p in (tq, kn)], [False, False]))
		so_nhieu(f"{ngay}: cùng kỳ {cung[0]:,} triệu" + (f" (≈ {est[0]}: {est[1]}/{est[2]} ngày)" if est else " (đủ tháng)")
			+ (f", cặp {cap[2]} — {cap[3]} tháng" if cap else ", không cặp"), dung)
	with S.on_day("2027-05-10"):
		so_nhieu("2027-05-10: cả ba kỳ thuộc hệ thống mới → payload y như hist = 0, không meta.history",
			[(n, goi(n, hist=1), goi(n)) for n in (*tuple(CAC)[:5], TT)])


# ═══ C. hist = 0 ══════════════════════════════════════════════════════════════
def phan_c(goc):
	print(f"\nC. hist = 0 khi số cũ ĐANG công bố: payload, câu SQL (đúng thứ tự, đúng tham số), khoá cache = bản {GOC}")
	if not goc:
		c("cần bản gốc để so", False)
		return

	def cap(nhan, **them) -> list:
		return [(" · ".join((nhan, *map(repr, them.values()), ten)), a, b) for ten, a, b in zip(("payload", "câu SQL", "khoá cache"),
			mot_lan(nhan, **them), mot_lan(nhan, goc))]

	dat(cache_ttl=300)
	for che_do, cac in (("calendar", LOI_GOI), ("tet_aligned", CAC_TET)):
		dat(tet_compare_mode=che_do)
		for ngay in NGAY:
			with S.on_day(ngay):
				so_nhieu(f"{ngay}, so Tết {che_do}: {len(cac)} lời gọi", [x for nhan in cac for x in cap(nhan)])
	for ngay in ("2026-12-15", "2027-05-10"):
		with S.on_day(ngay):
			so_nhieu(f"{ngay}: ba bảng bán ra, hist gửi lên là 0, \"0\", rỗng, None, chữ lạ (đọc bằng cint) — cũng y như bản cũ",
				[x for nhan in BA for h in (0, "0", "", None, "abc") for x in cap(nhan, hist=h)])
	dat(cache_ttl=0, tet_compare_mode="calendar")


# ═══ D. Mọi số ════════════════════════════════════════════════════════════════
def khop_tong_quan(ngay) -> list:
	"""r3 §1: tổng của ba bảng bán ra (compare, closed) = "Doanh số bán ra" của Tổng quan cùng lúc, ± 1 đ; các dòng của tỉnh,
	ngành hàng cộng lại = tổng đó (mỗi dòng tròn riêng: lệch không quá nửa đồng một dòng)."""
	def gan(a, b, sai=1):
		"""b khi hai số lệch nhau không quá `sai` (cả khi nằm trong dict cùng khoá), không thì a."""
		if isinstance(a, dict) and isinstance(b, dict):
			return {k: gan(v, b.get(k)) if k in ("current", "same_period", "last_year") else v for k, v in a.items()}
		return b if a is not None and b is not None and abs(a - b) <= sai else a

	with S.on_day(ngay):
		tq, ds, ra = goi("tổng quan", hist=1), {n: goi(n, hist=1) for n in BA}, []
	kv, cap = {**{r["period"]: r["sales"] for r in tq["rows"]}, "growth": lay(tq, "meta.growth.sales")}, tq["meta"].get("closed")
	cap = cap and {**cap, **{k: cap[k]["sales"] for k in ("current", "same_period", "growth")}}
	for n, p in ds.items():
		cp, cl, rows = p["meta"]["compare"], p["meta"].get("closed"), p["rows"]
		ra += [(f"{ngay} {n} · compare", gan(cp, kv), kv), (f"{ngay} {n} · closed", gan(cl, cap), cap)]
		if n in ("tỉnh", "ngành hàng"):
			ra += [(f"{ngay} {n} · cộng cột {cot}", gan(sum(r[cot] for r in rows), tong, len(rows) / 2), tong) for cot, tong in (
				("sales" if n == "tỉnh" else "amount", cp["current"]), ("same_period", cp["same_period"]), ("last_year",
				cp["last_year"]), *((("cur_closed", cl["current"]), ("sp_closed", cl["same_period"])) if cl else ()))]
	return ra


def nhu_lich_su(ngay) -> tuple:
	"""Cả năm ngoái và năm nay của từng tỉnh = hai cột cuối của Lịch sử bán hàng › Tỉnh thành (số cũ lẫn hoá đơn) cùng lúc —
	khi hôm nay đã qua hết tháng mốc: màn đó không chia tháng của hệ thống cũ theo ngày."""
	with S.on_day(ngay):
		p, mt = goi("tỉnh", hist=1), ls.get_matrix("tinh")["rows"]
	kv = {r["province"]: r["sales"][-2:] for r in mt if any(r["sales"][-2:])}
	return f"{ngay} · Lịch sử bán hàng", {r["province"]: [r["last_year"], r["sales"]] for r in p["rows"]}, kv


def phan_d(w):
	print("\nD. hist = 1: mọi số của mọi dòng, chất lượng từng kỳ, tăng trưởng, cặp đủ tháng, thứ tự dòng = kỳ vọng tính lại")
	for che_do, cac in (("calendar", BANG_KY), ("tet_aligned", CAC_TET)):
		dat(tet_compare_mode=che_do)
		for ngay in NGAY:
			for ten, p, kv in xem(w, ngay, cac, can_tet=che_do == "tet_aligned"):
				so(f"{ten}{' (căn theo Tết)' if che_do == 'tet_aligned' else ''}: {len(kv['rows'])} dòng", p, kv)
	dat(tet_compare_mode="calendar")
	so_nhieu("chín ngày xem: tổng ba kỳ và cặp đủ tháng của tỉnh, ngành hàng, top khách = bán ra của Tổng quan; các dòng tỉnh, "
		"ngành hàng cộng lại = tổng", [x for ngay in NGAY for x in khop_tong_quan(ngay)])
	so_nhieu("cả năm ngoái, năm nay của từng tỉnh = Lịch sử bán hàng › Tỉnh thành", [nhu_lich_su(x) for x in ("2026-04-30", *NGAY,
		"2027-03-31") if x >= "2026-04-30"])


# ═══ E. Hàng Tết viết tay, tập dòng ═══════════════════════════════════════════
GIUA_MUA, SAU_TET = ("2026-05-01", "2026-10-27", "2026-10-31"), ("2027-02-06", "2027-02-10", "2027-05-10")
# "NPP thử 51" (chưa khớp) chỉ mua MH97 (chưa khớp) — tính tay từ DONG_THEM. (căn theo Tết?, các ngày xem,
#   khách: (năm nay, cả mùa trước, cùng kỳ) triệu đồng, chất lượng cùng kỳ, cặp (đến, kỳ so đến, nhãn, tháng, năm nay, cùng kỳ),
#   mã hàng: (hộp mùa này, hộp cùng kỳ), chất lượng cùng kỳ, cặp (…, hộp mùa này, hộp cùng kỳ))
_T10, _T15 = ("2025-11", 10, 30), ("2025-12", 15, 31)
TAY_TET = (
	# Lịch dương. Giữa hai mùa: mùa 2026 (30 + 31 + 10 + 17; 11 triệu trả sau Tết không tính) so mùa 2025 (12 + 29). Bảng sản
	# phẩm không chặn ở mùng 1 (29/01/2025): cùng kỳ đến 17/02/2025 = 120 + 290 − 28 × 17/28 = 393 hộp
	(False, GIUA_MUA, (88, 41, 41), cua(True, "conv"), None, (780, 393), cua(True, "est", ("2025-02", 17, 28)),
		("2026-01-31", "2025-01-31", "hết T1", 3, 610, 410)),
	(False, ("2026-11-10",), (0, 88, 10), cua(True, "est", _T10), None, (0, 66.667), cua(True, "est", _T10), None),
	(False, ("2026-12-15",), (0, 88, 45), cua(True, "est", _T15), ("2026-11-30", "2025-11-30", "hết T11", 1, 0, 30),
		(0, 350), cua(True, "est", _T15), ("2026-11-30", "2025-11-30", "hết T11", 1, 0, 200)),
	(False, ("2027-01-31",), (0, 88, 71), cua(True), None, (0, 610), cua(True), None),
	# Tháng Tết chia theo mùng 1 (17/02/2026): bán ra 6/17, hàng trả sau Tết không tính → 71 + 6 triệu, 610 + 60 hộp
	(False, SAU_TET, (0, 88, 77), cua(True, "est", ("2026-02", 6, 28, 17)), ("2027-01-31", "2026-01-31", "hết T1", 3, 0, 71),
		(0, 670), cua(True, "est", ("2026-02", 6, 28, 17)), ("2027-01-31", "2026-01-31", "hết T1", 3, 0, 610)),
	# Căn theo Tết: cùng số ngày tới mùng 1 (21/11, 26/12/2025, 11/02/2026); đúng mùng 1 thì đủ cả mùa
	(True, GIUA_MUA, (88, 41, 41), cua(True, "conv"), None, (780, 410), cua(True, "conv"), None),
	(True, ("2026-11-10",), (0, 88, 21), cua(True, "est", ("2025-11", 21, 30)), None,
		(0, 140), cua(True, "est", ("2025-11", 21, 30)), None),
	(True, ("2026-12-15",), (0, 88, 56), cua(True, "est", ("2025-12", 26, 31)), ("2026-11-30", "2025-11-30", "hết T11", 1, 0, 30),
		(0, 460), cua(True, "est", ("2025-12", 26, 31)), ("2026-11-30", "2025-11-30", "hết T11", 1, 0, 200)),
	(True, ("2027-01-31",), (0, 88, 82), cua(True, "est", ("2026-02", 11, 28, 17)),
		("2026-12-31", "2025-12-31", "hết T12", 2, 0, 61), (0, 720), cua(True, "est", ("2026-02", 11, 28, 17)),
		("2026-12-31", "2025-12-31", "hết T12", 2, 0, 510)),
	(True, SAU_TET, (0, 88, 88), cua(True, "conv"), None, (0, 780), cua(True, "conv"), None),
)


def phan_e1(w):
	print("\nE1. Hàng Tết, số viết tay: khách cũ chưa khớp \"NPP thử 51\", mã cũ chưa khớp MH97")
	ma_khach = "ls:" + w.docnames["customers"]["NPP thử 51"]
	for can_tet, cac_ngay, kh, q_kh, cap_kh, hang, q_hang, cap_hang in TAY_TET:
		dat(tet_compare_mode="tet_aligned" if can_tet else "calendar")
		nay_ca_mua = cua(True, "conv") if kh[0] else cua(False)
		dung = []
		for ngay in cac_ngay:
			with S.on_day(ngay):
				tt, ct, sp, mh = (goi(n, hist=1) for n in ("NPP tăng trưởng", "NPP chi tiết", "sản phẩm Tết", "mã hàng Tết"))
			nay, ca_mua, cung = (x * _TR for x in kh)
			chung = {"customer": "NPP thử 51", "customer_id": ma_khach, "old_only": True, "this_year": nay, "growth_pct": None}
			cap = {"ty_closed": cap_kh[4] * _TR, "ly_closed": cap_kh[5] * _TR, "growth_closed": None} if cap_kh else {}
			ref = {"this_year": nay_ca_mua, "last_year": cua(True, "conv"), "last_year_out": q_kh}
			dau = ("to", "ref_to", "label", "months")
			dung += [
				(f"{ngay} NPP tăng trưởng", dong(tt, "customer_id", ma_khach), {**chung, "last_year": cung, **cap}),
				(f"{ngay} NPP chi tiết", dong(ct, "customer_id", ma_khach), {**chung, "last_year": ca_mua,
					"last_year_target": ca_mua * 1.2, "last_year_out": cung, "total_in": nay, "total_return": 0,
					"return_pct": 0 if nay else None, **cap}),
				(f"{ngay} MH97", dong(sp, "item_code", "MH97"), {"item_code": "MH97", "item_name": "Giỏ quà thử 97",
					"short_name": "Giỏ quà thử 97", "item_group": None, "old_only": True, "qty": hang[0], "qty_sp": hang[1],
					"growth_pct": None, **({"qty_closed": cap_hang[4], "qty_sp_closed": cap_hang[5], "growth_closed": None}
					if cap_hang else {})}),
				(f"{ngay} sản phẩm · số cũ", lay(sp, "meta.history.ref"), {"current": nay_ca_mua, "same_period": q_hang}),
				(f"{ngay} sản phẩm · cặp", sp["meta"].get("closed"), dict(zip(dau, cap_hang)) if cap_hang else None),
				(f"{ngay} mã hàng · số cũ", lay(mh, "meta.history.ref"), {k: ref[k] for k in ("this_year", "last_year")})]
			for ten, p in (("tăng trưởng", tt), ("chi tiết", ct)):
				dung += [(f"{ngay} {ten} · số cũ", lay(p, "meta.history.ref"), ref),
					(f"{ngay} {ten} · cặp", p["meta"].get("closed"), dict(zip(dau, cap_kh)) if cap_kh else None)]
		so_nhieu(f"{' · '.join(cac_ngay)} ({'căn theo Tết' if can_tet else 'lịch dương'}): cùng kỳ {kh[2]} triệu, {hang[1]} hộp"
			+ (f", {cap_kh[2]} {cap_kh[5]} triệu" if cap_kh else ""), dung)
	dat(tet_compare_mode="calendar")


def phan_e2(w):
	print("\nE2. Tập dòng, viết tay")
	A = "NPP Thử Nghiệm "
	with S.on_day("2026-12-15"):
		tt, ct, mt, mh = (goi(n, hist=1) for n in ("NPP tăng trưởng", "NPP chi tiết", "siêu thị", "mã hàng Tết"))
	hai = lambda p: ({r["customer"] for r in p["rows"] if not r["old_only"]},  # noqa: E731
		{r["customer"] for r in p["rows"] if r["old_only"]})
	npp = {A + x for x in "ABCDFG"} | {"Khách mới thử 2026", "NPP thử 54", "Khách thử đổi kênh"}
	so("NPP chi tiết = khách có số mới ∪ khách có số cũ (khách cũ nhóm Khác nay thuộc NPP có mặt)", hai(ct),
		(npp | {"NPP thử bán trả"}, {"NPP thử 51", "NPP thử 53", "NPP thử 55", "NPP thử 56"}))
	so("NPP tăng trưởng: khách bán rồi trả đủ mùa này không có dòng; khách mùa trước bán = trả vẫn có (cùng kỳ khác 0)", hai(tt),
		(npp, {"NPP thử 51", "NPP thử 52", "NPP thử 53", "NPP thử 55", "NPP thử 56"}))
	so("siêu thị: NPP Thử Nghiệm D nay thuộc Co.op; Tam / Tâm chưa khớp; siêu thị nghỉ từ trước mùa không có dòng", hai(mt),
		({A + "D", *(f"Siêu thị thử {x}" for x in ("01", "02", "03", "Tấm"))}, {"Siêu thị thử Tam", "Siêu thị thử Tâm"}))
	so("NPP Thử Nghiệm D nay thuộc Co.op: số cũ nằm trọn ở bảng siêu thị; hoá đơn mới theo nhóm GHI TRÊN hoá đơn (0,9 triệu: NPP)",
		[[dong(t, "customer", A + "D")[k] for k in ("this_year", "last_year")] for t in (ct, mt)],
		[[900_000, 0], [S.naive_live(w, D(2026, 11, 1), D(2026, 12, 15), by="customer", channels="mt", kind="tet")["rows"].get(
			A + "D", {"net": 0})["net"], S.published(S.naive_hist(w, D(2025, 11, 1), D(2026, 2, 17), by="customer", kind="tet")[
			"rows"][A + "D"])["net"]]])
	so("khách đã khớp chưa có hoá đơn mới: mã + tên đang dùng, năm nay 0, tăng trưởng đến hết T11 = −100 %",
		{k: dong(ct, "customer", "NPP thử 54")[k] for k in ("customer_id", "old_only", "this_year", "total_in", "ty_closed",
			"ly_closed", "growth_closed", "growth_pct")}, {"customer_id": "NPP thử 54", "old_only": False, "this_year": 0,
			"total_in": 0, "ty_closed": 0, "ly_closed": 12 * _TR, "growth_closed": -100.0, "growth_pct": None})
	so("khách mùa này bán 1,5 triệu rồi trả đủ: năm nay 0, tổng nhập = tổng về = 1,5 triệu, 100 % về",
		{k: v for k, v in dong(ct, "customer", "NPP thử bán trả").items() if k in ("this_year", "total_in", "total_return",
			"return_pct", "last_year", "last_year_out")}, {"last_year": 0, "last_year_out": 0, "this_year": 0,
			"total_in": 1_500_000, "total_return": 1_500_000, "return_pct": 100.0})
	so("khách mùa trước chỉ có trả về: số âm, chia 15/31 rồi làm tròn đồng (−7.001.000 × 15/31 + 1.000.000 + 3.000.000 × 15/31)",
		[dong(ct, "customer", "NPP thử 53")[k] for k in ("last_year", "last_year_out")], [-3_001_000, -935_968])
	so("mã hàng Tết: mã đã khớp mà mùa trước không bán → 0; mã không có mã cũ nào → null; mã khớp có bán → số hộp",
		[(m, dong(mh, "item_code", m)["ly_net_boxes"] == kv if kv is not True else dong(mh, "item_code", m)["ly_net_boxes"] > 0)
			for m, kv in (("MH96", 0), ("MH99", None), ("MH01", True), ("MH02", True))],
		[("MH96", True), ("MH99", True), ("MH01", True), ("MH02", True)])

	with S.on_day("2026-10-31"):  # cùng kỳ đủ tháng (05 → 10/2025)
		sp, tr = goi("sản phẩm", hist=1), goi("sản phẩm truyền thống", hist=1)
	ba_ma = [(r["item_code"], r["old_only"], r["qty_sp"]) for r in sp["rows"] if r["item_code"].lower() == "sp-thu-0014"]
	so("mã cũ chưa khớp trùng chữ với mã đang dùng: ba dòng riêng, không cộng lẫn", ba_ma,
		[("SP-THU-0014", False, 0), ("SP-THU-0014", True, 120), ("sp-thu-0014", True, 60)])
	ma = [r["item_code"] for r in sp["rows"]]
	c("mã giả \"(…)\", mã chỉ có trả về (hộp ≤ 0 cả hai kỳ), mã cũ đã khớp (viết khác) không có dòng riêng",
		not {"(không rõ)", "(mã thử)", "MH94", "mh 07 thử", "MH08-ĐẶC", "MH09"} & set(ma)
		and {"MH 07 THỬ", "MH08-DAC", "SP-THU-0009"} <= set(ma), ma)
	c("hai mã cũ số y hệt nhau: theo mã tăng dần (MH92 ngay trước MH93), dù file xếp ngược",
		ma.index("MH93") == ma.index("MH92") + 1)
	so("mã đang dùng chỉ có hàng trả (−4 hộp): vẫn có dòng vì cùng kỳ bán 500, tăng trưởng −100,8 %",
		{k: v for k, v in dong(sp, "item_code", "MH98").items() if k in ("qty", "qty_sp", "growth_pct", "old_only")},
		{"qty": -4, "qty_sp": 500, "growth_pct": -100.8, "old_only": False})
	so("mã cũ chưa khớp: tên cũ rút gọn, không nhóm hàng, không tăng trưởng", dong(sp, "item_code", "MH90"), {"item_code": "MH90",
		"item_name": "Bánh đậu xanh thử cũ 90", "short_name": "thử cũ 90", "item_group": None, "old_only": True, "qty": 0,
		"qty_sp": 9_310, "growth_pct": None})
	cu = [r["old_only"] for r in sp["rows"]]
	c("mọi mã cũ chưa khớp xếp sau mọi mã đang dùng (kể cả mã đang dùng có 0 hộp năm nay)", cu == sorted(cu) and True in cu
		and min(r["qty"] for r in sp["rows"] if not r["old_only"]) < 0)
	loai = {r["item_code"] for r in tr["rows"]}
	c("nhóm truyền thống: mã đã khớp theo nhóm ĐANG DÙNG (MH04 có, MH12 không), mã chưa khớp theo nhóm cũ (MH90 có, MH92 không)",
		{"MH04", "MH90", "SP-THU-0014"} <= loai and not {"MH12", "MH92", "MH03", "MH11"} & loai
		and all(r["item_group"] == "Hàng truyền thống" for r in tr["rows"] if not r["old_only"]), sorted(loai))


def phan_e3(w):
	print("\nE3. Mã đang ẩn khỏi báo cáo")
	w.an = {"MH01", "MH05", "MH12", "SP-THU-0014"}
	for i, m in enumerate(sorted(w.an), 1):
		insert("BC Hidden Item", parent="BC Settings", parenttype="BC Settings", parentfield="hidden_items", idx=i, item_code=m)
	quen()
	cac = (*SAN_PHAM, "mã hàng Tết", *BA)
	for ngay in ("2026-10-27", "2026-12-15"):
		so_nhieu(f"{ngay}: ẩn MH01, MH05, MH12, SP-THU-0014 → ba bảng sản phẩm, bảng mã hàng Tết = kỳ vọng; ngành hàng, tỉnh, top "
			"khách vẫn tính cả mã ẩn", xem(w, ngay, cac))
	with S.on_day("2026-10-31"):
		sp = goi("sản phẩm", hist=1)
	so("ẩn mã đang dùng SP-THU-0014 không ẩn mã cũ chưa khớp cùng chữ; mã ẩn đã khớp mất cả phần số cũ",
		[(r["item_code"], r["old_only"]) for r in sp["rows"] if r["item_code"].lower() in ("sp-thu-0014", "mh05", "mh01", "mh12")],
		[("SP-THU-0014", True), ("sp-thu-0014", True)])
	frappe.db.sql("DELETE FROM `tabBC Hidden Item`")
	w.an = set()
	quen()


# ═══ F. Cấu hình khác ═════════════════════════════════════════════════════════
def phan_f1(w):
	print("\nF1. Dời mốc")
	dat_moc(w, "2026-02")
	for ngay in ("2026-10-27", "2026-12-15", "2027-02-10"):
		so_nhieu(f"mốc 02/2026, {ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay))
	with S.on_day("2026-12-15"):
		th = [r for r in goi("theo tháng", hist=1)["rows"] if r["period"] == "last_year"]
	so("… tháng 3, 4/2026 (sau mốc) không cộng số cũ: 0; tháng 2/2026 vẫn đủ", [(r["month"], r["sales"] > 0) for r in th[-4:]],
		[(1, True), (2, True), (3, False), (4, False)])

	# Mốc sớm hơn tháng liền trước hệ thống mới bán đều (05/2026): các tháng ở giữa không hệ thống nào có số
	le = hoa_don(w, "2026-02-03", "NPP Thử Nghiệm A", [("MH01", 1, 150_000)])  # hoá đơn lẻ lùi ngày: không làm tháng 2 đủ số
	for moc, cac_ngay in (("2026-03", ("2027-04-15", "2027-04-30")), ("2026-02", ("2027-03-31", "2027-04-15")),
			("2025-12", ("2027-01-15", "2027-02-10", "2027-02-25"))):
		dat_moc(w, moc)
		for ngay in cac_ngay:
			so_nhieu(f"mốc {moc[5:]}/{moc[:4]}, {ngay} (kỳ so thiếu số): mọi lời gọi = kỳ vọng", xem(w, ngay))
	TT = ("sales", "returns", "net")
	dat_moc(w, "2026-03")
	with S.on_day("2027-04-15"):
		tq, th = goi("tổng quan", hist=1), goi("theo tháng", hist=1)
	so("mốc 03/2026, 15/04/2027: cùng kỳ (đến 15/04/2026) thiếu số tháng 4 → không tăng trưởng, cặp hết T3 (11 tháng)",
		(lay(tq, "meta.history.ref"), lay(tq, "meta.growth"), [lay(tq, f"meta.closed.{k}") for k in ("to", "ref_to", "label",
			"months")]), ({"current": cua(False), "same_period": cua(True, gap=["2026-04"]), "last_year": cua(True, gap=["2026-04"])},
			dict.fromkeys(TT), ["2027-03-31", "2026-03-31", "hết T3", 11]))
	so("… theo tháng cũng ghi tháng 04/2026 thiếu số", lay(th, "meta.history.ref.last_year"), cua(True, gap=["2026-04"]))
	dat_moc(w, "2026-02")
	with S.on_day("2027-04-15"):
		tq, kn = goi("tổng quan", hist=1), goi("kênh", hist=1)
	so("mốc 02/2026, 15/04/2027: cả cặp hết T3 cũng thiếu tháng 3 → không cặp, không tăng trưởng ở thẻ nào",
		(lay(tq, "meta.history.ref.same_period"), lay(tq, "meta.growth"), "closed" in tq["meta"], "closed" in kn["meta"]),
		(cua(True, gap=["2026-03", "2026-04"]), dict.fromkeys(TT), False, False))
	dat_moc(w, "2025-12")
	with S.on_day("2027-01-15"):
		kh, sp = goi("NPP chi tiết", hist=1), goi("sản phẩm Tết", hist=1)
	so("mốc 12/2025, 15/01/2027: mùa trước thiếu số tháng 1, 2 → không dòng nào có tăng trưởng thẳng, cặp hết T12",
		(lay(kh, "meta.history.ref"), lay(sp, "meta.history.ref"), lay(kh, "meta.closed.label"), lay(sp, "meta.closed.label"),
			{r["growth_pct"] for p in (kh, sp) for r in p["rows"]}, [r for r in kh["rows"] if r["growth_closed"] is not None] != []),
		({"this_year": cua(False), "last_year": cua(True, gap=["2026-01", "2026-02"]), "last_year_out": cua(True, gap=["2026-01"])},
			{"current": cua(False), "same_period": cua(True, gap=["2026-01"])}, "hết T12", "hết T12", {None}, True))
	bo_hoa_don(w, le)

	# Cái gì KHÔNG làm một tháng của hệ thống mới thành đủ số, và cái gì không làm nó mất đi
	dat_moc(w, "2026-02")
	la = [hoa_don(w, "2026-03-20", "NPP Thử Nghiệm A", [("MH01", 9, 900 * _TR)], duyet=0),
		hoa_don(w, "2026-03-21", "NPP Thử Nghiệm A", [("MH01", 9, 900 * _TR)], duyet=2),
		hoa_don(w, "2026-04-02", "NPP Thử Nghiệm A", [("MH01", 9, 900 * _TR)], dau_ky="Yes")]
	so_nhieu("mốc 02/2026, tháng 3, 4 chỉ có hoá đơn nháp, đã huỷ, số dư đầu kỳ → vẫn thiếu số: mọi lời gọi = kỳ vọng",
		xem(w, "2027-04-15"))
	bo_hoa_don(w, *la)
	dat_moc(w, "2026-03")
	som = hoa_don(w, "2026-04-10", "NPP Thử Nghiệm A", [("MH01", 5, 5 * _TR)])
	with S.on_day("2026-04-20"):
		tq = goi("tổng quan", hist=1)
	so("mốc 03/2026, nhìn từ 20/04/2026 (tháng 4 là tháng duy nhất có hoá đơn mới): hoá đơn của các tháng sau không tính",
		(w.live[0]["date"] > D(2026, 4, 20), "gap" in lay(tq, "meta.history.ref.current")), (True, False))
	bo_hoa_don(w, som)
	dat_moc(w, "2026-04")
	tra = hoa_don(w, "2026-05-28", "NPP Thử Nghiệm A", [("MH01", -9, -149 * _TR)], tra=1)
	so_nhieu("tháng 05/2026 bán đều nhưng bị trả gần hết (bán đều xét trên BÁN RA) → không phải tháng thiếu số: mọi lời gọi "
		"= kỳ vọng", xem(w, "2026-10-27"))
	bo_hoa_don(w, tra)

	dat_moc(w, "2026-06")  # số cũ 05, 06/2026 (62 và 15 triệu) chồng lên hoá đơn mới: cộng cả hai
	for ngay in ("2026-06-10", "2026-10-27", "2027-05-10", "2027-06-30"):
		so_nhieu(f"mốc 06/2026 (05, 06/2026 có cả hai nguồn), {ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay))
	with S.on_day("2026-10-27"):
		th = {(r["period"], r["month"]): r["sales"] for r in goi("theo tháng", hist=1)["rows"]}
		nen = {(r["period"], r["month"]): r["sales"] for r in goi("theo tháng")["rows"]}
	so("… bán ra 05, 06, 07/2026 = hoá đơn mới + 62, + 15, + 0 triệu", [th["current", m] - nen["current", m] for m in (5, 6, 7)],
		[62 * _TR, 15 * _TR, 0])
	with S.on_day("2026-06-10"):
		tq = goi("tổng quan", hist=1)
	so("… 10/06/2026: NĂM NAY cũng ước tính (10/30 tháng 6) → tăng trưởng null, cặp hết T5", (lay(tq, "meta.history.ref.current"),
		lay(tq, "meta.growth"), [lay(tq, f"meta.closed.{k}") for k in ("to", "ref_to", "label", "months")]),
		(cua(True, "est", ("2026-06", 10, 30)), dict.fromkeys(("sales", "returns", "net")),
			["2026-05-31", "2025-05-31", "hết T5", 1]))
	with S.on_day("2027-05-10"):
		tq = goi("tổng quan", hist=1)
	so("… 10/05/2027: năm TC mới chưa tròn tháng nào, cùng kỳ ước tính 10/31 → không tăng trưởng, không cặp",
		(lay(tq, "meta.history.ref.same_period"), lay(tq, "meta.growth"), "closed" in tq["meta"]),
		(cua(True, "est", ("2026-05", 10, 31)), dict.fromkeys(("sales", "returns", "net")), False))

	dat_moc(w, "2022-12")  # trước tháng đầu có số cũ: không kỳ nào chạm
	so_nhieu("mốc trước tháng đầu có số cũ → payload y như hist = 0, không meta.history", [(f"{n} {ngay}", goi(n, hist=1), goi(n))
		for ngay in ("2026-10-27", "2026-12-15") if S.set_today(ngay) for n in CAC])
	S.reset_today()
	so_nhieu("… tỉnh, ngành hàng, top khách: vẫn có kỳ so (chỉ từ hoá đơn), không history, không closed", xem(w, "2026-12-15", BA))
	dat_moc(w, "2026-04")


def phan_f2(w):
	print("\nF2. Hôm nay còn nằm trong số cũ (cả hai phía đều có thể ước tính)")
	for ngay in ("2026-02-10", "2026-04-15", "2025-02-28", "2024-02-29"):
		so_nhieu(f"{ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay))
	with S.on_day("2026-02-10"):
		ct, sp, tq = (goi(n, hist=1) for n in ("NPP chi tiết", "sản phẩm Tết", "tổng quan"))
	so("10/02/2026, bảng theo khách: mùa này 10/17 trước Tết; kỳ so chặn ở mùng 1 Tết 29/01/2025, cặp cũng chặn ở đó",
		(lay(ct, "meta.history.ref"), lay(ct, "meta.closed")), ({"this_year": cua(True, "est", ("2026-02", 10, 28, 17)),
			"last_year": cua(True, "conv"), "last_year_out": cua(True, "conv")},
			{"to": "2026-01-31", "ref_to": "2025-01-29", "label": "hết T1", "months": 3}))
	so("… bảng sản phẩm Tết: kỳ so không chặn (đến 10/02/2025), cặp đến hết 31/01/2025", (lay(sp, "meta.history.ref"),
		lay(sp, "meta.closed")),
		({"current": cua(True, "est", ("2026-02", 10, 28, 17)), "same_period": cua(True, "est", ("2025-02", 10, 28))},
			{"to": "2026-01-31", "ref_to": "2025-01-31", "label": "hết T1", "months": 3}))
	so("… Tổng quan (mọi loại hàng) chia tháng Tết theo ngày thường, không theo mùng 1", lay(tq, "meta.history.ref.current"),
		cua(True, "est", ("2026-02", 10, 28)))
	with S.on_day("2025-02-28"):
		tq = goi("tổng quan", hist=1)
	so("28/02/2025: cùng kỳ đến 28/02/2024 (năm nhuận) = 28/29 tháng → ước tính, cặp hết T1",
		[lay(tq, f"meta.{x}") for x in ("history.ref.current", "history.ref.same_period", "closed.label", "closed.months")],
		(cua(True), cua(True, "est", ("2024-02", 28, 29)), "hết T1", 9))
	dat(tet_compare_mode="tet_aligned")
	so_nhieu("2026-02-10, 2026-04-15 căn theo Tết: năm lời gọi mùa Tết = kỳ vọng", [x for ngay in ("2026-02-10", "2026-04-15")
		for x in xem(w, ngay, CAC_TET, can_tet=True)])
	dat(tet_compare_mode="calendar")


def phan_f3(w):
	print("\nF3. Năm tài chính, mục tiêu, loại hàng, hoá đơn lùi ngày, số cũ bắt đầu muộn")
	dat(fy_start_month=1)
	for ngay in ("2026-10-27", "2026-12-31", "2027-01-15"):
		so_nhieu(f"năm TC từ tháng 1, {ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay, tu=1))
	dat(fy_start_month=5)
	for muc in (0, 35):
		dat(tet_target_pct=muc)
		so_nhieu(f"mục tiêu Tết {muc} %: bảng chi tiết NPP, siêu thị = kỳ vọng", xem(w, "2026-12-15", THEO_KHACH, muc_tieu=muc))
	dat(tet_target_pct=20)
	w.kind_map = {"Sản phẩm": "tet", "Hàng TTết": "other"}
	dat(ls_kind_map=json.dumps(w.kind_map, ensure_ascii=False))
	w.derive()
	for ngay in ("2026-10-27", "2026-12-15"):
		so_nhieu(f"quản trị đặt loại \"Sản phẩm\" = Tết, \"Hàng TTết\" = khác, {ngay}: chỉ mã CHƯA khớp đổi loại", xem(w, ngay))
	w.kind_map = {}
	dat(ls_kind_map="")
	w.derive()
	lui = [hoa_don(w, "2026-01-20", "Siêu thị thử Tấm", [("MH99", "12.1", 3_872_000)]),
		hoa_don(w, "2026-01-15", "NPP Thử Nghiệm A", [("MH99", "3.2", 1_024_000), *((ma, sl, 750_000) for ma, sl in (
			("MH01", "5.3"), ("MH02", "0.6"), ("MH12", "1.1"), ("MH04", "2.6"), ("MH05", "7.2"), ("MH06", "0.9"),
			("MH08-DAC", "8.6"), ("MH 07 THỬ", "4.4"), ("SP-THU-0009", "0.1"), ("MH11", "3.7")))]),
		hoa_don(w, "2026-02-20", "NPP Thử Nghiệm A", [("MH99", -1, -320_000)], tra=1),
		hoa_don(w, "2026-01-16", "NPP Thử Nghiệm A", [("MH99", 1_000, 320_000_000)], duyet=0),  # nháp
		hoa_don(w, "2026-01-16", "NPP Thử Nghiệm A", [("MH99", 2_000, 640_000_000)], duyet=2),  # đã huỷ
		hoa_don(w, "2026-01-16", "NPP Thử Nghiệm A", [("MH99", 4_000, 990_000_000)], dau_ky="Yes")]  # số dư đầu kỳ
	for ngay in ("2026-10-27", "2026-12-15", "2027-02-10"):
		so_nhieu(f"hoá đơn lùi ngày về 01, 02/2026 (cộng cùng số cũ của tháng), {ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay))
	with S.on_day("2026-12-15"):
		mh = goi("mã hàng Tết", hist=1)
	so("… MH99 không có mã cũ, mùa trước có hoá đơn mới (12,1 + 3,2 hộp; không tính nháp, huỷ, đầu kỳ, hàng trả sau Tết) → 15,3",
		dong(mh, "item_code", "MH99")["ly_net_boxes"], 15.3)
	bo_hoa_don(w, *lui)
	# Bảng ngày Tết của BC Settings (giả định): mùng 1 năm 2025 là 05/02 → cùng kỳ 17/02/2025 qua mùng 1 ngay trong tháng Tết
	that, w.tet = w.tet, {**w.tet, 2025: D(2025, 2, 5)}
	frappe.db.sql("UPDATE `tabBC Tet Date` SET tet_date = '2025-02-05' WHERE year = 2025")
	quen()
	so_nhieu("mùng 1 Tết năm trước sớm hơn trong CÙNG tháng (05/02/2025, đặt ở BC Settings), 27/10/2026: năm lời gọi = kỳ vọng",
		xem(w, "2026-10-27", CAC_TET))
	with S.on_day("2026-10-27"):
		sp = goi("sản phẩm Tết", hist=1)
	so("… cùng kỳ đến 17/02/2025 = 17/28 ngày, qua mùng 1 → ước tính (không phải đủ đến Tết); MH97 = 120 + 290 − 28 hộp (tháng "
		"2: đủ 5/5 ngày bán trước Tết)", (lay(sp, "meta.history.ref.same_period"), dong(sp, "item_code", "MH97")["qty_sp"]),
		(cua(True, "est", ("2025-02", 17, 28, 5)), 382))
	w.tet = that
	frappe.db.sql("UPDATE `tabBC Tet Date` SET tet_date = %s WHERE year = 2025", (that[2025],))
	quen()
	frappe.db.sql(f"DELETE FROM `tab{SO}` WHERE period < '2025-03-01'")
	giu, w.rows, w.first = w.rows, [r for r in w.rows if r["month"] >= "2025-03"], "2025-03"
	for ngay in ("2026-10-31", "2026-12-15", "2026-02-10"):
		so_nhieu(f"số cũ chỉ có từ 03/2025, {ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay))
	with S.on_day("2026-10-31"):
		mh = goi("mã hàng Tết", hist=1)
	so("số cũ chỉ có từ 03/2025, giữa hai mùa: mùa đang xem (11/2025 → 02/2026) thuộc số cũ, mùa trước thì không → bảng mã hàng "
		"Tết vẫn có meta.history (màn ghi \"Bảng này chỉ tính hoá đơn trên ERPNext …\"), không có cột mùa trước",
		(lay(mh, "meta.history.ref"), lay(mh, "meta.history.ly_boxes_all"), [r for r in mh["rows"] if "ly_net_boxes" in r]),
		({"this_year": cua(True, "conv"), "last_year": cua(False, gap=["2024-11", "2024-12", "2025-01"])}, None, []))
	mt = {k for k, v in w.channel.items() if v == "mt"}
	frappe.db.sql(f"DELETE FROM `tab{SO}` WHERE customer IN %s", (tuple(w.docnames["customers"][k] for k in mt),))
	w.rows = [r for r in w.rows if r["customer"] not in mt]
	rong = xem(w, "2026-10-31", ("siêu thị",))
	so_nhieu("không siêu thị nào có số cũ lẫn hoá đơn trong mùa: bảng rỗng nhưng vẫn có meta.history (kỳ so thuộc số cũ)",
		[*rong, ("số dòng", rong[0][1]["rows"], [])])
	nap(w, giu)


def phan_f4(w):
	print("\nF4. Cặp \"đủ tháng\" mà chính nó còn phải ước tính thì không được đưa ra (§3.4)")
	from bc.api import _ls  # chỉ để ép một cặp cắt giữa tháng — với cấu hình thật, cặp luôn dừng ở cuối tháng hay mùng 1 Tết
	that = _ls.closed
	_ls.closed = lambda a, b, pa, cap=None: {"to": D(2026, 11, 20), "ref_to": D(2025, 11, 20), "label": "hết T11", "months": 7}
	try:
		with S.on_day("2026-12-15"):
			ds = [(n, goi(n, hist=1)) for n in BANG_KY]
	finally:
		_ls.closed = that
	c("không payload nào có closed; tăng trưởng vẫn null", not [n for n, p in ds if "closed" in p["meta"]]
		and not [n for n, p in ds for r in p["rows"] if r.get("growth_pct", r.get("growth")) is not None or "growth_closed" in r],
		[n for n, p in ds if "closed" in p["meta"]])
	del _DA_NHAN[-len(ds):]  # cặp ép, không soát chung


def phan_f5():
	print("\nF5. Tháng đủ số: dòng số cũ ghi sai ngày; hoá đơn to, tháng chạy thử của hệ thống mới trước mốc")
	KY, TT, TT_THUC = ("sales", "returns", "net"), lambda t, n: [f"{t[:5]}{int(t[5:]) + i:02d}" for i in range(n)], "thời gian thực"
	w = the_gioi(them=F.LE)  # số cũ bán đều từ 01/2023; dòng lẻ ở 11/2009, 06/2021 và một dòng 9 tỷ ở 12/2022
	so_nhieu("số cũ có dòng lẻ trước 01/2023, 15/10/2023: năm lời gọi = kỳ vọng", xem(w, "2023-10-15", tuple(CAC)[:5]))
	for ngay in ("2023-12-15", "2024-02-20", "2026-12-15"):
		so_nhieu(f"… {ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay))
	with S.on_day("2023-12-15"):
		tq, ct = goi("tổng quan", hist=1), goi("siêu thị", hist=1)
	so("… 15/12/2023: cùng kỳ (05 → 15/12/2022) không có số, dòng 9 tỷ không được cộng, không tăng trưởng, không cặp",
		(lay(tq, "meta.history.ref.same_period"), dong(tq, "period", "same_period")["sales"], lay(tq, "meta.growth"),
			"closed" in tq["meta"]), (cua(False, gap=TT("2022-05", 8)), 0, dict.fromkeys(KY), False))
	so("… năm TC trước chỉ có 01 → 04/2023: số của bốn tháng đó, ghi rõ tám tháng thiếu", (lay(tq, "meta.history.ref.last_year"),
		dong(tq, "period", "last_year")["sales"]), (cua(True, gap=TT("2022-05", 8)), F.NAM_TC[2022]))
	so("… mùa Tết trước (11/2022 → 22/01/2023) thiếu 11, 12/2022", lay(ct, "meta.history.ref.last_year.gap"), TT("2022-11", 2))

	w = the_gioi(cutover="2026-01")
	thuong = {}
	for x in w.live:
		if not x["is_return"]:
			thuong[thang(x["date"])] = thuong.get(thang(x["date"]), 0) + x["amount"]
	to = max(thuong.values())
	hoa_don(w, "2026-02-05", "NPP Thử Nghiệm A", [("MH05", 1_000, to)])
	hoa_don(w, "2026-03-05", "NPP Thử Nghiệm A", [("MH05", 1_000, to)])
	so_nhieu("mốc 01/2026; tháng 2, 3 mỗi tháng một hoá đơn to hơn cả tháng thường, 31/03/2027: mọi lời gọi = kỳ vọng",
		xem(w, "2027-03-31"))
	with S.on_day("2027-03-31"):
		tq = goi("tổng quan", hist=1)
	so("… hai tháng đó vẫn là tháng thiếu số", lay(tq, "meta.history.ref"), {"current": cua(False),
		"same_period": cua(True, gap=TT("2026-02", 2)), "last_year": cua(True, gap=TT("2026-02", 3))})
	for i in range(1, 13):  # đủ tiền, đủ số hoá đơn — nhưng 04/2026 lại không có gì
		hoa_don(w, f"2026-03-{i:02d}", "NPP Thử Nghiệm A", [("MH06", 100, to // 10)])
	so_nhieu("… thêm 12 hoá đơn ở tháng 3 (chạy thử, đứng riêng): mọi lời gọi = kỳ vọng", xem(w, "2027-03-31"))
	with S.on_day("2027-03-31"):
		so("… vẫn thiếu số từ tháng 2 tới tháng 4", lay(goi("tổng quan", hist=1), "meta.history.ref.last_year.gap"), TT("2026-02", 3))

	w = the_gioi(live=False, cutover="2026-03")
	for t, n in (("2025-08", 3), ("2026-05", 4), ("2026-06", 4)):
		for i in range(1, n + 1):
			hoa_don(w, f"{t}-{3 * i:02d}", "NPP Thử Nghiệm A", [("MH05", 10 * i, 600_000 * i)])
	for ngay in ("2026-05-20", "2026-06-20"):
		so_nhieu(f"hệ thống mới vừa chạy từ 05/2026, chạy thử 08/2025, mốc 03/2026, {ngay}: mọi lời gọi = kỳ vọng", xem(w, ngay))
		with S.on_day(ngay):
			tq = goi("tổng quan", hist=1)
		so("… chỉ 04/2026 thiếu số; năm nay đủ số", [lay(tq, f"meta.history.ref.{k}.gap") for k in ("current", "last_year")],
			[None, ["2026-04"]])

	w = the_gioi(live=False)  # mốc 04/2026; hệ thống mới chạy thử 05/2026 rồi mới bán đều từ 06/2026
	for t, n in (("2026-05", 2), *((f"{2026 + (5 + i) // 12}-{(5 + i) % 12 + 1:02d}", 4) for i in range(14))):
		for i in range(1, n + 1):
			hoa_don(w, f"{t}-{3 * i:02d}", "NPP Thử Nghiệm A", [("MH05", 10 * i, (600_000 if n == 4 else 9_000) * i)])
	thieu, CO_KY = cua(False, gap=["2026-05"]), (*tuple(CAC)[:5], *BA)
	for ngay in ("2027-05-31", "2027-07-15"):
		so_nhieu(f"05/2026 chỉ có hai hoá đơn chạy thử, {ngay} (mọi kỳ đã ở hệ thống mới): mọi lời gọi = kỳ vọng", xem(w, ngay))
		with S.on_day(ngay):
			ds, fy = {n: goi(n, hist=1)["meta"] for n in CO_KY}, goi(TT_THUC, hist=1)["fy"]
		so_nhieu("… cùng kỳ có tháng thiếu số: không tăng trưởng, không cặp, vẫn ghi thiếu tháng nào", [(n, (lay(m,
			"history.ref"), [v for x in (m.get("growth"), m.get("compare")) for v in [lay({"x": x}, "x.sales"), lay({"x": x},
			"x.growth")] if v is not None], "closed" in m), ({k: cua(False) if k == "current" else thieu for k in (
			"current", "same_period", "last_year") if not (k == "same_period" and n == "theo tháng" or k == "last_year"
			and n in SAN_PHAM)}, [], False)) for n, m in ds.items()] + [("thời gian thực", (fy["growth"], lay(fy, "history.ref"),
			"closed" in fy), (None, {"current": cua(False), "same_period": thieu}, False))])
	with S.on_day("2028-05-31"):
		so_nhieu("… 31/05/2028, tháng thiếu đã ra khỏi mọi kỳ: payload như hist = 0, không meta.history", [(n, goi(n, hist=1),
			goi(n)) for n in CO_KY[:5]] + [(n, "history" in goi(n, hist=1)["meta"], False) for n in BA])


# ═══ G. Cache ═════════════════════════════════════════════════════════════════
def noi_khach(w, ten, dich) -> None:
	"""Quản trị lưu form Desk của khách cũ `ten` với khách đang dùng `dich`: ghi dòng, on_update của controller, commit."""
	_noi(w, KHACH_CU, BCSalesHistoryCustomer, "customer", "customers", ten, dich)


def noi_hang(w, ma, dich) -> None:
	_noi(w, HANG_CU, BCSalesHistoryItem, "item", "items", ma, dich)


def _noi(w, bang, lop, cot, loai, ten, dich) -> None:
	ten_dong = w.docnames[loai][ten]
	frappe.db.sql(f"""UPDATE `tab{bang}` t, (SELECT MAX(modified) AS luc FROM `tab{bang}`) x
		SET t.`{cot}` = %s, t.manual = 1, t.modified = x.luc + INTERVAL 1 SECOND WHERE t.name = %s""", (dich, ten_dong))
	lop({"doctype": bang, "name": ten_dong, cot: dich, "manual": 1}).on_update()
	frappe.db.commit()
	w.links[loai][ten] = dich
	w.derive()


def phan_g(w):
	print("\nG. Cache (cache_ttl 300 s): đổi số cũ là ra số mới ngay, kể cả khi worker khác còn giữ bản cũ")
	dat(cache_ttl=300)
	quen()
	ngay, bon = "2026-12-15", ("tổng quan", "sản phẩm", "NPP chi tiết", "mã hàng Tết", *BA)

	def kiem(nhan, cac=bon):
		"""hist = 1 với cache đang có = kỳ vọng của w lúc này, và không lời gọi nào lấy bản cũ."""
		with S.on_day(ngay):
			ds = [(n, goi_tho(n, hist=1)) for n in cac]
			giu = dict(frappe.cache().store)
			frappe.cache().store.clear()
			nen = {n: goi(n) for n in cac}
			frappe.cache().store.clear()
			frappe.cache().store.update(giu)
		so_nhieu(nhan, [(n, bo(p), MONG[n](Ca(w, ngay), nen[n])) for n, p in ds]
			+ [(f"{n} · không phải bản cache", p["meta"]["cached"], False) for n, p in ds])

	with S.on_day(ngay):
		moi = {n: goi_tho(n, hist=1) for n in BANG_KY}
		lai = {n: goi_tho(n, hist=1) for n in BANG_KY}
		khong = {n: goi_tho(n) for n in BANG_KY}
		ba = {n: goi_tho(n, hist=1) for n in BANG_KY}
		dem = [kd.get_top_customers(limit=k, hist=1) for k in (8, "8", "abc", 0, 50, 1000, 1, -3, 1)]
	so_nhieu("hist = 1 lần hai lấy từ cache, số y hệt", [(n, (moi[n]["meta"]["cached"], lai[n]["meta"]["cached"], bo(lai[n])),
		(False, True, bo(moi[n]))) for n in BANG_KY])
	so_nhieu("hist = 0 không dính bản cache của hist = 1 (khoá riêng), và ngược lại", [(n, [x for m in (khong[n]["meta"],
		ba[n]["meta"]) for x in (m["cached"], "history" in m)], [False, False, True, True]) for n in BANG_KY])
	so_nhieu("ba nhóm của bảng sản phẩm: ba khoá riêng", [(n, lai[n]["meta"]["group"], CAC[n][2]["group"]) for n in SAN_PHAM])
	so("top khách: mỗi số dòng một khoá, số dòng đã chặn (1 → 50) mới là khoá", [(p["meta"]["limit"], p["meta"]["cached"],
		len(p["rows"])) for p in dem], [(8, True, 8)] * 4 + [(50, True, len(moi["top khách 50"]["rows"]))] * 2
		+ [(1, False, 1), (1, True, 1), (1, True, 1)])

	tam = hoa_don(w, "2026-12-14", "NPP Thử Nghiệm A", [("MH01", 9, 1_350_000), ("MH04", 2, 600_000)])
	tam2 = hoa_don(w, "2026-12-14", "Siêu thị thử 02", [("MH02", 4, 1_000_000)])
	with S.on_day(ngay):
		cu = {n: goi_tho(n, hist=1) for n in BANG_KY}
		tuoi = {n: goi_tho(n, hist=1, refresh=1) for n in BANG_KY}
		sau = {n: goi_tho(n, hist=1) for n in BANG_KY}
		frappe.cache().store.clear()
		nen = {n: goi(n) for n in BANG_KY}
	so_nhieu("thêm hoá đơn mới: hist = 1 còn bản cache cho tới khi bấm ↻ (refresh = 1) → tính lại, ghi đè cache như hôm nay",
		[(n, (cu[n]["meta"]["cached"], bo(cu[n]) == bo(moi[n]), tuoi[n]["meta"]["cached"], sau[n]["meta"]["cached"], bo(tuoi[n]),
			bo(sau[n])), (True, True, False, True, *[MONG[n](Ca(w, ngay), nen[n])] * 2)) for n in BANG_KY])
	bo_hoa_don(w, tam, tam2)
	quen()

	with S.on_day(ngay):
		for n in bon:
			goi(n, hist=1)
	dat_moc(w, "2025-12")
	kiem("mốc đổi thẳng trong DB (04/2026 → 12/2025, cache KHÔNG bị xoá): số theo mốc mới")
	dat(ls_in_reports=0)
	with S.on_day(ngay):
		so_nhieu("tắt \"Dùng trong báo cáo\" (cache không bị xoá): payload hôm nay, không số cũ nào", [(n, goi(n, hist=1), goi(n))
			for n in CAC])
	w.cutover = ""  # kỳ vọng: không có số cũ nào
	kiem("… tỉnh, ngành hàng, top khách: kỳ so chỉ còn hoá đơn, tính lại chứ không lấy bản cache có số cũ", BA)
	dat(ls_in_reports=1)
	dat_moc(w, "2026-04")
	with S.on_day(ngay):
		c("bật lại, trả mốc về 04/2026: bản cache của đúng mốc đó dùng tiếp được", all(goi_tho(n, hist=1)["meta"]["cached"]
			for n in bon))
	w.kind_map = {"Sản phẩm": "tet"}
	dat(ls_kind_map=json.dumps(w.kind_map, ensure_ascii=False))
	w.derive()
	kiem("loại hàng đặt lại thẳng trong DB (cache không bị xoá): số theo loại mới", ("sản phẩm Tết", "NPP chi tiết",
		"mã hàng Tết", "ngành hàng"))
	w.kind_map = {}
	dat(ls_kind_map="")
	w.derive()

	with S.on_day(ngay):
		for n in bon:
			goi(n, hist=1)
	giu_cache, giu_dong = dict(frappe.cache().store), w.rows
	nap(w, [{**r, "sales": r["sales"] + _TR, "net": r["net"] + _TR, "qty": r["qty"] + 3}
		if (r["month"], r["customer"], r["item"]) == ("2025-11", "NPP thử 54", "MH01") else r for r in w.rows])
	frappe.cache().store.clear()
	frappe.cache().store.update(giu_cache)
	kiem("nạp file khác (một dòng + 1 triệu, + 3 hộp) mà cache còn nguyên bản cũ: số của lần nạp mới")

	frappe.session.user = ADMIN
	with S.on_day(ngay):
		for n in bon:
			goi(n, hist=1)
	with S.on_day(ngay):
		truoc, mh = goi("NPP chi tiết", hist=1), goi("mã hàng Tết", hist=1)
	for ten in ("NPP Thử Nghiệm A", "NPP thử 51"):  # muốn gộp hai khách cũ thì gán tay cả hai (gán tay gỡ liên kết máy tự khớp)
		noi_khach(w, ten, "NPP Thử Nghiệm A")
	kiem("nối tay hai khách cũ \"NPP Thử Nghiệm A\", \"NPP thử 51\" vào một khách đang dùng trên Desk: cộng dồn vào một dòng",
		("NPP tăng trưởng", "NPP chi tiết", "top khách", "top khách 50"))
	with S.on_day(ngay):
		sau = goi("NPP chi tiết", hist=1)
	A, cot = "NPP Thử Nghiệm A", ("this_year", "last_year", "last_year_out", "ly_closed")
	so("… dòng \"NPP thử 51\" biến mất, khách đang dùng thêm đúng 0 / 88 / 45 / 30 triệu", (dong(sau, "customer", "NPP thử 51"),
		[dong(sau, "customer", A)[k] - dong(truoc, "customer", A)[k] for k in cot]), ({}, [0, 88 * _TR, 45 * _TR, 30 * _TR]))
	noi_hang(w, "MH97", "MH99")
	kiem("nối tay mã cũ MH97 → MH99 trên Desk: số hộp cũ sang mã đang dùng", ("sản phẩm", "sản phẩm Tết", "mã hàng Tết",
		"ngành hàng"))
	hop_03 = S.naive_hist(w, D(2025, 11, 1), D(2026, 2, 17), by="item", kind="tet")["rows"][w.keys["items"]["MH03"]]["qty"]
	w.links["items"]["MH01"] = None  # một - một (§4.1): gán tay MH03 → MH01 thì liên kết máy tự khớp của mã cũ MH01 bị gỡ
	noi_hang(w, "MH03", "MH01")
	kiem("nối tay MH03 → MH01 khi mã cũ MH01 đang tự khớp vào đó: mã cũ MH01 thành dòng riêng, cùng chữ với mã đang dùng",
		("sản phẩm", "sản phẩm Tết", "mã hàng Tết"))
	with S.on_day(ngay):
		mh2 = goi("mã hàng Tết", hist=1)
	so(f"… mùa trước: MH99 780 hộp thay cho null, MH01 chỉ còn {int(hop_03):,} hộp của MH03; tổng mọi mã Tết không đổi",
		(dong(mh, "item_code", "MH99")["ly_net_boxes"], dong(mh2, "item_code", "MH99")["ly_net_boxes"],
			dong(mh2, "item_code", "MH01")["ly_net_boxes"], mh2["meta"]["history"]["ly_boxes_all"]),
		(None, 780, hop_03, mh["meta"]["history"]["ly_boxes_all"]))
	noi_khach(w, "NPP thử 55", "Khách không còn trên ERPNext")
	kiem("liên kết trỏ tới khách không còn tồn tại: vẫn là dòng khách cũ chưa khớp, không lỗi, không mất số", ("NPP tăng trưởng",
		"NPP chi tiết", "top khách 50"))
	insert("Customer", name="NPP thử 53", customer_name="NPP thử 53", customer_group="NPP", territory="Việt Nam")
	w.customer_group["NPP thử 53"] = "NPP"
	w.customer_name["NPP thử 53"] = w.links["customers"]["NPP thử 53"] = "NPP thử 53"
	ls_nap.rematch()
	w.derive()
	kiem("tạo khách \"NPP thử 53\" rồi bấm \"Khớp lại\": dòng khách cũ thành khách đang dùng", ("NPP tăng trưởng", "NPP chi tiết",
		"top khách 50"))
	ls_nap.set_kind("Hàng TTết", "other")
	w.kind_map = {"Hàng TTết": "other"}
	w.derive()
	kiem("đổi loại hàng bằng trang nạp", ("sản phẩm Tết", "NPP chi tiết", "mã hàng Tết", "ngành hàng"))
	ls_nap.set_kind("Hàng TTết", "")
	w.kind_map = {}
	w.derive()
	ls_nap.set_cutover("2026-01")
	w.cutover = "2026-01"
	kiem("đổi mốc bằng trang nạp (01/2026)")
	ls_nap.set_cutover("2026-04")
	w.cutover = "2026-04"
	ls_nap.set_in_reports(0)
	with S.on_day(ngay):
		tat = [(n, goi(n, hist=1), goi(n)) for n in CAC]
	so_nhieu("tắt bằng trang nạp: payload hôm nay ở mười lời gọi", tat)
	w.cutover = ""
	kiem("… tỉnh, ngành hàng, top khách: kỳ so chỉ còn hoá đơn", BA)
	w.cutover = "2026-04"
	ls_nap.set_in_reports(1)
	kiem("bật lại bằng trang nạp: có số cũ ngay", ("tổng quan", "NPP chi tiết", *BA))
	frappe.session.user = VIEWER
	dat(cache_ttl=0)
	# Trả thế giới về như cũ: bỏ các liên kết tay, khách vừa tạo
	frappe.db.sql(f"""UPDATE `tab{KHACH_CU}` SET manual = 0, customer = NULL
		WHERE customer_name IN ('NPP Thử Nghiệm A', 'NPP thử 51', 'NPP thử 53', 'NPP thử 55')""")
	frappe.db.sql(f"UPDATE `tab{HANG_CU}` SET manual = 0, item = NULL WHERE item_code IN ('MH97', 'MH03')")
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = 'NPP thử 53'")
	del w.customer_group["NPP thử 53"], w.customer_name["NPP thử 53"]
	w.links["customers"].update({"NPP thử 51": None, "NPP thử 53": None, "NPP thử 55": None})
	w.links["items"].update({"MH97": None, "MH03": None, "MH01": "MH01"})  # lần nạp dưới đây tự khớp lại A, MH01
	nap(w, giu_dong)


def phan_g2(w):
	print("\nG2. Số cũ đổi ĐÚNG LÚC một request khác đang dở (đã tính xong theo số trước khi đổi, chưa ghi cache)")
	dat(cache_ttl=300)
	quen()
	kho, that = frappe.cache(), frappe.cache().set_value

	def xen(nhan, doi, cac):
		"""Mỗi lời gọi: request A tính xong → quản trị đổi + commit (cache bị xoá) → A ghi cache → request B phải ra số mới."""
		ds = []
		for n, tra_lai in cac:
			frappe.cache().store.clear()
			cho = [doi]

			def ghi(khoa, *a, **k):
				if cho and khoa.startswith(("bc:kd.", "bc:tet.")):
					frappe.session.user = ADMIN
					cho.pop()()
					frappe.session.user = VIEWER
				return that(khoa, *a, **k)

			kho.set_value, dau = ghi, len(_CAU_LA)
			try:
				with S.on_day("2026-12-15"):
					goi(n, hist=1)
			finally:
				del kho.set_value, _CAU_LA[dau:]  # câu ghi của quản trị xen vào, không phải của báo cáo
			with S.on_day("2026-12-15"):
				p = goi(n, hist=1)
				frappe.cache().store.clear()
				ds.append((n, p, MONG[n](Ca(w, "2026-12-15"), goi(n))))
			frappe.session.user = ADMIN
			tra_lai()
			frappe.session.user = VIEWER
		so_nhieu(nhan, ds)

	def moc(m):
		ls_nap.set_cutover(m)
		w.cutover = m

	def loai(k):
		ls_nap.set_kind("Hàng TTết", k)
		w.kind_map = {"Hàng TTết": k} if k else {}
		w.derive()

	def tra_mac_dinh():
		moc("2026-04")
		loai("")

	xen("đổi mốc: bản tính theo mốc trước nằm ở khoá khác → không bao giờ được lấy ra", lambda: moc("2025-12"),
		[(n, tra_mac_dinh) for n in ("tổng quan", "sản phẩm", "NPP chi tiết", "mã hàng Tết", *BA)])
	xen("đổi loại hàng: như trên", lambda: loai("other"), [(n, tra_mac_dinh) for n in ("sản phẩm Tết", "NPP chi tiết",
		"ngành hàng")])

	def go_noi():
		frappe.db.sql(f"UPDATE `tab{KHACH_CU}` SET manual = 0, customer = NULL WHERE customer_name = 'NPP thử 51'")
		frappe.db.sql(f"UPDATE `tab{HANG_CU}` SET manual = 0, item = NULL WHERE item_code = 'MH97'")
		w.links["customers"]["NPP thử 51"] = w.links["items"]["MH97"] = None
		w.derive()

	def noi_ca_hai():
		noi_khach(w, "NPP thử 51", "NPP thử bán trả")
		noi_hang(w, "MH97", "MH99")

	xen("đổi liên kết trên Desk: bản tính theo liên kết trước cũng không được lấy ra (dấu trong khoá cache phải đổi theo liên "
		"kết — chỉ xoá cache thì request đang dở ghi lại bản cũ, sống tới hết cache_ttl)", noi_ca_hai,
		[(n, go_noi) for n in ("sản phẩm Tết", "NPP chi tiết", "mã hàng Tết", "top khách 50", "ngành hàng")])
	dat(cache_ttl=0)
	quen()


# ═══ H. Quyền, dạng của hist ══════════════════════════════════════════════════
def bi_chan(nhan, loi, **them) -> str:
	""""" khi lời gọi bị từ chối bằng đúng loại lỗi `loi` và chưa đọc tới số cũ; không thì chữ mô tả."""
	with Ghi() as g:
		try:
			goi_tho(nhan, **them)
			return "không bị chặn"
		except loi:
			pass
		except Exception as e:  # noqa: BLE001
			return f"{type(e).__name__}: {e}"
	return next((q for q, p in g.cau if SO in q or "ls_cutover" in p), "")


def phan_h(w):
	print("\nH. Quyền và dạng của hist")
	with S.on_day("2026-12-15"):
		cu = {n: goi(n, hist=1) for n in BANG_KY}
		nen = {n: goi(n) for n in BANG_KY}
		for mang in ("tong-quan", "thang", "san-pham", "tet", "tinh-thanh"):
			frappe.session.user = ADMIN
			sections.set_hidden(mang, 1)
			cac = [n for n in BANG_KY if BANG_KY[n][3] == mang]
			frappe.session.user = VIEWER
			sai = {n: x for n in cac for x in [bi_chan(n, frappe.PermissionError, hist=1)] if x}
			con_lai = [n for n in BANG_KY if n not in cac and lech(goi(n, hist=1), cu[n])]
			frappe.session.user = ADMIN
			ad = [n for n in cac if lech(goi(n, hist=1), cu[n])]
			sections.set_hidden(mang, 0)
			frappe.session.user = VIEWER
			c(f"ẩn mảng {mang}: người xem bị từ chối {len(cac)} lời gọi hist = 1 trước khi đọc số cũ, mảng khác như cũ; quản trị "
				"vẫn xem được", not sai and not con_lai and not ad and bool(cac), (sai, con_lai, ad))
		frappe.session.user = LA
		sai = {(n, h): x for n in BANG_KY for h in (0, 1) for x in [bi_chan(n, frappe.PermissionError, hist=h)] if x}
		frappe.session.user = VIEWER
		c("tài khoản không có quyền: mọi lời gọi bị từ chối, hist = 1 cũng không đọc tới số cũ", not sai, sai)
		c("nhóm hàng lạ + hist = 1: từ chối như hôm nay", _nhom_la() == "")
		cu[TT], nen[TT] = goi(TT, hist=1), goi(TT)
		so_nhieu("hist = 1, \"1\", True, 2 → có số cũ", [(f"{n} hist={h!r}", goi(n, hist=h), cu[n]) for h in ("1", True, 2)
			for n in LOI_GOI] + [("thời gian thực có số cũ thật", "history" in cu[TT]["fy"], True)])
		dem, hai = [], []
		for h in (0, "0", "", None, False, "abc", "true"):
			for n in LOI_GOI:
				with Ghi() as g:
					hai.append((f"{n} hist={h!r}", goi(n, hist=h), nen[n]))
				dem += [f"{n} hist={h!r}: {q}" for q, p in g.cau if SO in q or "ls_cutover" in p]
		so_nhieu("hist = 0, \"0\", rỗng, None, False, chữ lạ (đọc như refresh: cint) → payload hôm nay", hai)
		c("… và không một câu nào đọc số cũ hay cấu hình số cũ", not dem, dem[:3])


def _nhom_la() -> str:
	try:
		kd.get_top_products(group="khong-co", hist=1)
		return "không bị từ chối"
	except frappe.ValidationError as e:
		return "" if "Nhóm không hợp lệ" in str(e) else str(e)


# ═══ I. Trợ lý AI ═════════════════════════════════════════════════════════════
def phan_i(w, goc):
	print("\nI. Bộ thu thập số của Trợ lý AI: không bao giờ xin số cũ, dù số cũ đang công bố")
	that, da_goi = collect._goi, []

	def _goi(dotted, ts):
		da_goi.append((dotted, ts))
		return that(dotted, ts) if dotted.startswith(("kd.", "tet.")) else {"meta": {}}  # mảng khác: không dựng dữ liệu ở đây

	collect._goi = _goi
	frappe.session.user = ADMIN
	try:
		with S.on_day("2026-12-15"):
			goi_ai = collect.build()
			c("26 lời gọi, không lời gọi nào có hist", len(da_goi) == 26 and not [x for x in da_goi if "hist" in x[1]], da_goi)
			kd_tet = [x for x in collect.CALLS if x[2].startswith(("kd.", "tet."))]
			if goc:
				so_nhieu(f"mười khối kinh doanh / Hàng Tết của gói số = bản {GOC}", [(dotted, bo(goi_ai[mang][ten]),
					bo(getattr(goc[dotted.split(".")[0]], dotted.split(".")[1])(refresh=1, **ts(D(2026, 12, 15)))))
					for mang, ten, dotted, ts in kd_tet])
			else:
				c(f"cần bản {GOC} để so gói số", False)
			c("số cũ đang công bố thật (cùng lúc đó hist = 1 có meta.history)", "history" in goi("tổng quan", hist=1)["meta"]
				and not [x for x in kd_tet if "history" in goi_ai[x[0]][x[1]]["meta"]] and len(kd_tet) == 10)
			ba = {f"{mang}.{ten}": goi_ai[mang][ten] for mang, ten, dotted, _ts in kd_tet if dotted.split(".")[1] in {x[1]
				for x in BA.values()}}
			c("ba khối tỉnh, ngành hàng, top khách của gói số: không kỳ so, không ref_rows, không khoá nào của hist = 1", len(ba) == 3
				and not [k for k, p in ba.items() if set(p) != {"rows", "meta"} or "compare" in p["meta"] or not p["rows"]
				or {x for r in p["rows"] for x in r} & {"same_period", "last_year", "growth", "old_only"}], list(ba))
		c("hỏi đáp: mô hình đưa hist thì bị từ chối ở mọi khối", not [k for k in qa.catalog()
			if qa.check_params(k, {"hist": 1})[0] is not None])
	finally:
		collect._goi = that
		frappe.session.user = VIEWER


# ═══ N. Thời gian thực ═══════════════════════════════════════════════════════
def phan_n(w):
	print("\nN. Thời gian thực (live.get_snapshot): luỹ kế năm tài chính và cùng kỳ của thẻ Phòng Chủ tịch")

	def mot_ngay(ngay, **cau_hinh) -> list:
		"""hist = 1: khối fy = kỳ vọng, mọi khối khác = hist = 0; ba số bán ra và tăng trưởng = Tổng quan của cùng lúc đó."""
		ca = Ca(w, ngay, **cau_hinh)
		w.moi = song_dau(w, ca.d)
		with S.on_day(ngay):
			co, nen, tq = goi(TT, hist=1), goi(TT), goi("tổng quan", hist=1)
		json.dumps(co, allow_nan=False)
		fy, ky = co["fy"], {r["period"]: r["sales"] for r in tq["rows"]}
		return [(f"{ngay} · cả ảnh chụp", co, {**nen, "fy": mong_fy(ca, nen["fy"])}),
			(f"{ngay} · như Tổng quan", [fy["sales"], fy["prev"], fy["growth"], lay(fy, "closed.label"), lay(fy, "closed.growth")],
				[ky["current"], ky["same_period"], lay(tq, "meta.growth.sales"), lay(tq, "meta.closed.label"),
				lay(tq, "meta.closed.growth.sales")])]

	so_nhieu(f"{len(NGAY)} ngày xem, mốc 04/2026: khối fy = kỳ vọng tính lại = Tổng quan; mọi khối khác y nguyên",
		[x for ngay in NGAY for x in mot_ngay(ngay)])
	for moc, ngay in (("2026-03", "2027-04-15"), ("2026-02", "2026-04-20"), ("2025-12", "2027-01-15"), ("2026-06", "2026-12-15"),
			("2026-04", "2026-01-10"), ("2022-12", "2026-12-15")):
		dat_moc(w, moc)
		so_nhieu(f"mốc {moc}, xem ngày {ngay} (thiếu tháng / năm nay còn trong số cũ / tháng chồng / mốc trước mọi số cũ)",
			mot_ngay(ngay))
	dat_moc(w, "2026-04")
	dat(fy_start_month=2)
	quen()  # như lưu BC Settings trên site (on_update xoá cache bc): ảnh chụp có hạn 30 giây riêng, không theo cache_ttl
	so_nhieu("năm tài chính từ tháng 2: cùng kỳ và cặp đủ tháng theo năm đó", [x for ngay in ("2026-12-15", "2027-01-31",
		"2027-02-10") for x in mot_ngay(ngay, tu=2)])
	dat(fy_start_month=5)
	quen()
	with S.on_day("2027-04-15"):
		dat_moc(w, "2026-03")
		fy = goi(TT, hist=1)["fy"]
		dat_moc(w, "2026-04")
	so("mốc 03/2026 xem ngày 15/04/2027: thiếu số tháng 04/2026 → không tăng trưởng chính, có cặp hết T3", (fy["growth"],
		lay(fy, "history.ref.same_period.gap"), lay(fy, "closed.label"), lay(fy, "closed.growth") is None),
		(None, ["2026-04"], "hết T3", False))

	ten = hoa_don(w, "2025-05-12", "NPP Thử Nghiệm A", [("MH01", 9, 1_350_000)])
	frappe.db.sql(f"DELETE FROM `tab{SO}` WHERE period < '2025-09-01'")
	giu, w.rows, w.first = w.rows, [r for r in w.rows if r["month"] >= "2025-09"], "2025-09"
	quen()
	try:
		so_nhieu("số cũ chỉ từ 09/2025, cùng kỳ chỉ có một hoá đơn lẻ của hệ thống mới: thiếu tháng như Tổng quan",
			[x for ngay in ("2026-06-10", "2026-08-31", "2026-10-27") for x in mot_ngay(ngay)])
		with S.on_day("2026-06-10"):
			fy = goi(TT, hist=1)["fy"]
		so("… xem ngày 10/06/2026 (tính tay): cùng kỳ 1,35 triệu, không tăng trưởng, thiếu 05 – 06/2025, không có cặp đủ tháng",
			(fy["prev"], fy["growth"], fy["history"]["ref"]["same_period"], "closed" in fy),
			(1_350_000, None, cua(False, gap=("2025-05", "2025-06")), False))
	finally:
		bo_hoa_don(w, ten)
		nap(w, giu)

	print("   … cache: phần số cũ sống theo cache chung, phần hệ thống mới tính lại theo phút")
	dat(cache_ttl=300)
	quen()
	gio = frappe.utils.FAKE_NOW_TIME
	doc_so = lambda g: [q for q, _p in g.cau if f"`tab{SO}`" in q and "SUM(" in q]  # noqa: E731

	def lan(phut, **them):
		frappe.utils.FAKE_NOW_TIME = datetime.time(10, phut)
		with Ghi() as g:
			p = goi_tho(TT, hist=1, **them)
		return p, doc_so(g)

	ten = None
	try:
		with S.on_day("2026-12-15"):
			(a, sql_a), (b, sql_b) = lan(30), lan(30)
			so("cùng phút: lần hai lấy từ cache, số y hệt", (a["meta"]["cached"], b["meta"]["cached"], bo(b), bool(sql_a), sql_b),
				(False, True, bo(a), True, []))
			ten = hoa_don(w, "2026-12-15", "NPP Thử Nghiệm A", [("MH01", 9, 1_350_000)])
			p, sql = lan(31)
			so("phút sau, có hoá đơn mới: tính lại, năm nay thêm đúng số tiền đó, không cộng lại bảng số cũ", (p["meta"]["cached"],
				p["fy"]["sales"], p["fy"]["prev"], p["fy"]["history"], p["fy"]["closed"], sql), (False, a["fy"]["sales"] + 1_350_000,
				a["fy"]["prev"], a["fy"]["history"], a["fy"]["closed"], []))
			p, sql = lan(31, refresh=1)
			c("refresh = 1: cộng lại cả bảng số cũ", p["meta"]["cached"] is False and bool(sql), (p["meta"], len(sql)))
			nen = goi(TT)
			c("hist = 0 cùng phút: bản cache riêng, không số cũ", "history" not in nen["fy"] and nen["fy"]["prev"] == 0
				and "history" in goi(TT, hist=1)["fy"], nen["fy"])
			dat_moc(w, "2025-12")
			p, _sql = lan(31)
			so("mốc đổi thẳng trong DB (cache không bị xoá), cùng phút: số theo mốc mới", p["fy"], mong_fy(Ca(w, "2026-12-15"),
				nen["fy"]))
			dat_moc(w, "2026-04")
			dat(ls_in_reports=0)
			p, _sql = lan(31)
			so("tắt công tắc (cache không bị xoá), cùng phút: y như hist = 0", bo(p), goi(TT))
			dat(ls_in_reports=1)
		with S.on_day("2026-12-16"):
			p, sql = lan(31)
			so("sang ngày: kỳ khác, cộng lại bảng số cũ", (p["fy"]["history"]["ref"]["same_period"]["est"], bool(sql)),
				([{"month": "2025-12", "days": 16, "of": 31}], True))
	finally:
		frappe.utils.FAKE_NOW_TIME = gio
		if ten:
			bo_hoa_don(w, ten)
		dat(cache_ttl=0)
		quen()

	print("   … quyền")
	with S.on_day("2026-12-15"):
		cu = goi(TT, hist=1)
		frappe.session.user = ADMIN
		sections.set_hidden("thoi-gian-thuc", 1)
		frappe.session.user = VIEWER
		chan = [bi_chan(TT, frappe.PermissionError, hist=h) for h in (1, 0)]
		frappe.session.user = ADMIN
		ad = lech(goi(TT, hist=1), cu)
		sections.set_hidden("thoi-gian-thuc", 0)
		frappe.session.user = LA
		la = [bi_chan(TT, frappe.PermissionError, hist=h) for h in (1, 0)]
		frappe.session.user = VIEWER
	c("ẩn mảng Thời gian thực, hay tài khoản không có quyền: bị từ chối trước khi đọc số cũ; quản trị vẫn xem được",
		not any(chan) and not any(la) and not ad, (chan, la, ad))


# ═══ K. Số cũ không dùng được ═════════════════════════════════════════════════
def cau_them(moi, goc):
	"""Các câu của `moi` ngoài `goc`, khi mọi câu của `goc` còn nguyên và đúng thứ tự; None nếu không."""
	them, i = [], 0
	for x in moi:
		if i < len(goc) and x == goc[i]:
			i += 1
		else:
			them.append(x[0])
	return them if i == len(goc) else None


# Câu kiểm "có số cũ dùng được không": một lần đọc bốn ô cài đặt, bảng có thật không, meta BC Settings, bảng số có dòng nào không
_SAN_SANG = re.compile(r"SELECT field, value FROM `tabSingles` WHERE doctype = %s AND field IN %s"
	r"|SELECT 1 FROM information_schema\.tables WHERE .*|SELECT issingle FROM `tabDocType` WHERE name = %s"
	r"|SELECT \w+ FROM `tabBC Sales History` LIMIT 1")


def phan_k(w, goc):
	print(f"\nK. hist = 1 mà số cũ không dùng được: payload, khoá cache = bản {GOC}, chỉ thêm vài câu SELECT rẻ; tỉnh, ngành hàng, "
		"top khách: kỳ so chỉ từ hoá đơn")
	if not goc:
		c("cần bản gốc để so", False)
		return
	dat(cache_ttl=300)
	chuan, khoa_ba = {}, {}
	for ngay in ("2026-10-27", "2026-12-15"):
		with S.on_day(ngay):
			chuan[ngay] = {n: mot_lan(n, goc) for n in LOI_GOI}
			khoa_ba.update({n: mot_lan(n, hist=1)[2] for n in BA})  # khoá lúc CÒN số cũ
	w.cutover = ""  # từ đây kỳ vọng của ba bảng bán ra không có số cũ nào

	def nhu_goc(nhan, cac_ngay=("2026-12-15",)):
		cap, la, nhieu, ba, khoa_la = [], [], 0, [], []
		for ngay in cac_ngay:
			with S.on_day(ngay):
				for n in LOI_GOI:
					for h in (1, 0):
						p, cau, khoa = mot_lan(n, hist=h)
						if h and n in BA:
							doc = [q for q, _p in cau if not _SAN_SANG.fullmatch(q)]
							ba += [(f"{n} {ngay} · payload", p, MONG[n](Ca(w, ngay), chuan[ngay][n][0])),
								(f"{n} {ngay} · câu đọc bảng số cũ", [q for q in doc if "BC Sales History" in q], [])]
							khoa_la += [n for x in (chuan[ngay][n][2], khoa_ba[n]) if set(x) & set(khoa)]
							nhieu = max(nhieu, len(cau) - len(doc))
							continue
						cap += [(f"{n} {ngay} hist={h} · payload", p, chuan[ngay][n][0]),
							(f"{n} {ngay} hist={h} · khoá cache", khoa, chuan[ngay][n][2])]
						them = cau_them(cau, chuan[ngay][n][1])
						if them is None or (them and not h) or [x for x in them if not _SAN_SANG.fullmatch(x)]:
							la.append((n, ngay, h, them))
						nhieu = max(nhieu, len(them or ()))
		so_nhieu(nhan, cap)
		c(f"… câu SQL hôm nay còn nguyên, thêm nhiều nhất {nhieu} câu kiểm (≤ 8) và chỉ khi hist = 1",
			not la and 0 < nhieu <= 8, la[:2])
		so_nhieu("… tỉnh, ngành hàng, top khách: kỳ so chỉ từ hoá đơn, không đọc bảng số cũ; khoá cache riêng, khác khoá của hist = 0 "
			"và của lúc còn số cũ", [*ba, ("khoá cache trùng", khoa_la, [])])

	def lap(nhan, **o):
		giu = dict(frappe.db.sql("SELECT field, value FROM `tabSingles` WHERE doctype = 'BC Settings' AND field IN %s",
			(tuple(o),)))
		dat(**o)
		nhu_goc(nhan)
		dat(**{k: giu.get(k) for k in o})

	lap("đã nạp, chưa bật \"Dùng trong báo cáo\" (0)", ls_in_reports=0)
	lap("đã nạp, công tắc chưa từng ghi", ls_in_reports=None)
	lap("mốc trống", ls_cutover="")
	lap("mốc chưa từng ghi", ls_cutover=None)
	for x in ("2026-4", "2026-13", "04/2026", " 2026-04", "2026-04\n", "0000-04", "abcd-ef"):
		lap(f"mốc sai mẫu {x!r}", ls_cutover=x)

	that = frappe.get_meta

	class Meta:
		"""Site chưa `bench migrate`: BC Settings chưa có bốn field ls_*."""

		def __init__(self, m):
			self.m = m

		def has_field(self, f):
			return not f.startswith("ls_") and self.m.has_field(f)

		def __getattr__(self, ten):
			return getattr(self.m, ten)

	frappe.get_meta = lambda dt, cached=True: Meta(that(dt))
	try:
		nhu_goc("BC Settings chưa có field ls_* (chưa migrate) dù bảng và ô cài đặt còn", ("2026-10-27", "2026-12-15"))
		lap("… và cũng chưa có ô nào trong tabSingles", **dict.fromkeys(O_LS))
	finally:
		frappe.get_meta = that
	with S.on_day("2026-12-15"):
		c("meta đủ lại → có số cũ (các trường hợp trên khác nhau đúng ở điều đang thử)", all("history" in goi(n, hist=1)["meta"]
			for n in BANG_KY) and "history" in goi(TT, hist=1)["fy"])
	frappe.db.sql(f"DELETE FROM `tab{SO}`")
	nhu_goc("bảng số cũ rỗng (chưa nạp file nào)", ("2026-10-27", "2026-12-15"))
	lap("… và chưa ô ls_* nào từng được ghi (site vừa migrate)", **dict.fromkeys(O_LS))
	for dt in (SO, KHACH_CU, HANG_CU):
		drop_doctype(dt)
	nhu_goc("ba bảng số cũ không có trong DB", ("2026-10-27", "2026-12-15"))
	dat(cache_ttl=0)


O_LS = ("ls_cutover", "ls_in_reports", "ls_kind_map", "ls_info")


# ═══ L. Cỡ thật ═══════════════════════════════════════════════════════════════
NHOM_SONG_LON = {"NPP": "NPP", "MT": "Co.op", "Du lịch": "Du lịch", "Showroom": "Showroom HN", "Khác": "Khách lẻ"}
NHOM_HANG_LON = {"Hàng TTết": "Hàng Tết", "Hàng truyền thống": "Hàng truyền thống", "Sản phẩm": "Sản phẩm khác",
	"Hộp": "Sản phẩm khác"}
GIOI_HAN = 1.5  # giây / lời gọi


def _chen(bang: str, cot: tuple, rows: list, lo: int = 500) -> None:
	mot = "(" + ", ".join(["%s"] * len(cot)) + ")"
	for a in range(0, len(rows), lo):
		me = rows[a:a + lo]
		frappe.db.sql(f"INSERT INTO `tab{bang}` ({', '.join(f'`{x}`' for x in cot)}) VALUES " + ", ".join([mot] * len(me)),
			[v for r in me for v in r])


def _dem_cau(ngay) -> dict:
	"""{lời gọi: số câu SQL khi cache trống} — BC Settings đã đọc sẵn (site thật giữ trong cache)."""
	with S.on_day(ngay):
		return {n: len(mot_lan(n, hist=1)[1]) for n in BANG_KY}


def phan_l():
	print(f"L. Cỡ thật (DB {DB}): 150 nghìn dòng số cũ (1.800 khách, 420 mã, 01/2018 → 05/2026, mốc 05/2026) + 12 nghìn hoá đơn")
	the_gioi(cutover="2026-05")
	it = _dem_cau("2026-12-15")
	reset()
	bc_settings()
	for n, p, lo, hi in S.CAY_NHOM:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lo, rgt=hi,
			is_group=int(hi - lo > 1))
	for g in S.NHOM_HANG_SONG:
		insert("Item Group", name=g, item_group_name=g)
	big = F.lon(so_ma=420)
	raw = big["raw"]
	# 1.200 khách cũ + 320 mã cũ có bản ghi đang dùng cùng tên; 300 khách, 60 mã chỉ có ở hệ thống mới
	khach = [(raw["custs"][i], NHOM_SONG_LON[raw["grps"][raw["cust_g"][i]]]) for i in range(1200)]
	khach += [(f"Khách mới thử lớn {i + 1:04d}", list(NHOM_SONG_LON.values())[i % 5]) for i in range(300)]
	_chen("Customer", ("name", "customer_name", "customer_group"), [(k, k, g) for k, g in khach])
	hang = [(raw["items"][i], raw["item_n"][i], NHOM_HANG_LON[raw["nhoms"][raw["item_g"][i]]]) for i in range(320)]
	hang += [(f"MLM{i + 1:03d}", f"Hàng mới thử lớn {i + 1:03d}", ("Hàng Tết", "Hàng truyền thống")[i % 2]) for i in range(60)]
	_chen("Item", ("name", "item_code", "item_name", "item_group"), [(m, m, t, g) for m, t, g in hang])
	thu_muc = tempfile.mkdtemp(prefix="bc_ls_kd_lon_")
	try:
		kq = ls_nap.load_file(F.ghi_html(raw, thu_muc), cutover="2026-05")
	finally:
		shutil.rmtree(thu_muc, ignore_errors=True)
	dat(ls_in_reports=1)
	tinh = (*raw["tinhs"], None)  # tên 63 tỉnh cũ, "(không rõ)" và trống
	hd, dh, x = [], [], 12345
	for q in range(8):  # mỗi khách đang dùng một hoá đơn / tháng (05 → 12/2026), 3 dòng hàng; khoảng 1/10 là trả hàng
		for k, g in khach:
			x = (x * 1103515245 + 12345) & 0x7FFFFFFF
			ngay, tra, ten, tong = D(2026, 5 + q, 1 + x % 28), int(x % 10 == 0), f"SI-LON-{len(hd) + 1:06d}", 0
			for i in range(3):
				x = (x * 1103515245 + 12345) & 0x7FFFFFFF
				m, t, nhom = hang[(x >> 4) % len(hang)]
				sl = (1 + (x >> 13) % 40) * (-1 if tra else 1)
				dong_tien = sl * (20_000 + (x >> 8) % 50 * 1_000)
				tong += dong_tien
				dh.append((f"{ten}-{i}", ten, "Sales Invoice", "items", i + 1, 1, m, t, nhom, sl, sl, dong_tien, dong_tien))
			hd.append((ten, 1, ngay, k, k, g, tinh[(x >> 5) % len(tinh)], tong, tong, tra, "No", "HGC"))
	_chen("Sales Invoice", ("name", "docstatus", "posting_date", "customer", "customer_name", "customer_group", "custom_tỉnh",
		"net_total", "base_net_total", "is_return", "is_opening", "company"), hd)
	_chen("Sales Invoice Item", ("name", "parent", "parenttype", "parentfield", "idx", "docstatus", "item_code", "item_name",
		"item_group", "qty", "stock_qty", "net_amount", "base_net_amount"), dh)
	c(f"đã nạp {kq['rows']:,} dòng số cũ, nối 1.200 khách + 320 mã; {len(hd):,} hoá đơn mới, {len(dh):,} dòng hàng",
		(kq["rows"], kq["linked"], len(hd), len(dh)) == (150_000, {"customers": 1200, "items": 320}, 12_000, 36_000), kq)
	quen()

	with S.on_day("2026-12-15"):
		for n in BANG_KY:
			tot = None
			for _i in range(3):
				frappe.cache().store.clear()
				t0 = time.perf_counter()
				p = goi(n, hist=1)
				tot = min(tot or 99, time.perf_counter() - t0)
			c(f"{n} (có số cũ, tháng 12 ước tính): {tot:.3f} s, tốt nhất ba lần (< {GIOI_HAN} s), {len(p['rows']):,} dòng",
				tot < GIOI_HAN and "closed" in p["meta"] or n in ("theo tháng", "mã hàng Tết") and tot < GIOI_HAN, tot)
		frappe.cache().store.clear()
		t0 = time.perf_counter()
		fy = goi(TT, hist=1)["fy"]
		tot = time.perf_counter() - t0
		c(f"thời gian thực (có số cũ, tháng 12 ước tính): {tot:.3f} s (< {GIOI_HAN} s)", tot < GIOI_HAN and "closed" in fy, fy)
	so("số câu SQL của từng lời gọi không đổi theo số dòng (3 nghìn ↔ 150 nghìn dòng số cũ)", _dem_cau("2026-12-15"), it)
	so_nhieu("tỉnh, ngành hàng, top khách: tổng ba kỳ và cặp đủ tháng = Tổng quan, các dòng tỉnh / ngành hàng cộng lại = tổng",
		khop_tong_quan("2026-12-15"))

	# Bảng sản phẩm quá 300 mã: kỳ vọng từ câu SELECT trần. 31/10/2026: năm nay = hoá đơn 05 → 10/2026 + số cũ 05/2026; cùng
	# kỳ = số cũ 05 → 10/2025, đủ tháng
	cu = {r[0]: (r[1], r[2], r[3] or None) for r in frappe.db.sql(f"SELECT name, item_code, item_name, item FROM `tab{HANG_CU}`")}
	so_ma = {}
	for m, sl in frappe.db.sql("""SELECT i.item_code, SUM(i.stock_qty) FROM `tabSales Invoice Item` i JOIN `tabSales Invoice` s
			ON s.name = i.parent WHERE s.posting_date BETWEEN '2026-05-01' AND '2026-10-31' GROUP BY i.item_code"""):
		so_ma[(False, m)] = [int(sl), 0]
	chi_moi = {k: v[0] for k, v in so_ma.items()}
	for cot, a, b in ((0, "2026-05-01", "2026-05-31"), (1, "2025-05-01", "2025-10-31")):
		for m, sl in frappe.db.sql(f"SELECT item, SUM(qty) FROM `tab{SO}` WHERE period BETWEEN %s AND %s GROUP BY item", (a, b)):
			ma, _ten, noi = cu[m]
			so_ma.setdefault((noi is None, noi or ma), [0, 0])[cot] += int(sl)
	xep = sorted(((k[0], -v[0], -v[1], k[1]) for k, v in so_ma.items() if v[0] > 0 or v[1] > 0))
	kv = [(ma, cu_rieng, -a, -b, None if cu_rieng else tang(-a, -b)) for cu_rieng, a, b, ma in xep[:300]]
	dau_moi = set(sorted(chi_moi, key=lambda k: -chi_moi[k])[:300])
	lot = [x for x in kv if (False, x[0]) not in dau_moi]
	with S.on_day("2026-10-31"):
		sp = goi("sản phẩm", hist=1)["rows"]
		tr = goi("sản phẩm truyền thống", hist=1)["rows"]
		tk = kd.get_top_customers(limit=1000, hist=1)
	so(f"bảng sản phẩm: cộng hai nguồn rồi mới xếp và cắt 300 trong {len(xep)} mã ({len(lot)} mã chỉ lọt vào nhờ số cũ)",
		[(r["item_code"], r["old_only"], r["qty"], r["qty_sp"], r["growth_pct"]) for r in sp], kv)
	c("dữ liệu đủ khó: hơn 300 mã, có mã ngoài 300 dòng đầu của riêng hoá đơn mới", len(xep) > 300 and len(lot) > 0,
		(len(xep), len(lot)))
	cu_sau = [r["old_only"] for r in tr]
	c(f"nhóm truyền thống ({len(tr)} mã, dưới 300): đủ mã đang dùng rồi tới mã cũ chưa khớp",
		0 < cu_sau.count(True) < len(tr) < 300 and cu_sau == sorted(cu_sau))

	# Top khách, cùng ngày: [năm nay, cùng kỳ, cả năm ngoái] của từng khách, bán ra
	khoa = {r[0]: r[1] or "ls:" + r[0] for r in frappe.db.sql(f"SELECT name, customer FROM `tab{KHACH_CU}`")}
	so_kh = {k: [int(s), 0, 0] for k, s in frappe.db.sql("""SELECT customer, SUM(net_total) FROM `tabSales Invoice`
		WHERE is_return = 0 AND posting_date <= '2026-10-31' GROUP BY customer""")}
	for cot, a, b in ((0, "2026-05-01", "2026-05-31"), (1, "2025-05-01", "2025-10-31"), (2, "2025-05-01", "2026-04-30")):
		for k, s in frappe.db.sql(f"SELECT customer, SUM(sales) FROM `tab{SO}` WHERE period BETWEEN %s AND %s GROUP BY customer",
				(a, b)):
			so_kh.setdefault(khoa[k], [0, 0, 0])[cot] += int(s)
	nay = sorted((-v[0], -v[1], k) for k, v in so_kh.items() if v[0] > 0)[:50]
	truoc = [x for x in sorted((-v[1], -v[2], k) for k, v in so_kh.items() if v[1] > 0)[:50] if x[2] not in {k for _a, _b, k in nay}]
	so(f"top khách, xin 1000 dòng: cộng hai nguồn rồi mới xếp và cắt 50 trong {len(so_kh):,} khách; {len(truoc)} khách đầu cùng kỳ "
		"ngoài bảng", [[(-r[a], -r[b], r["customer_id"]) for r in tk[bang]] for bang, a, b in (("rows", "amount", "same_period"),
		("ref_rows", "same_period", "last_year"))], [nay, truoc])


def chay_con() -> None:
	print(f"\nL. (tiến trình con, DB {DB_BIG})")
	p = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "lon"], env={**os.environ, "BC_TEST_DB": DB_BIG},
		capture_output=True, text=True, timeout=1800, cwd=os.path.dirname(os.path.abspath(__file__)))
	dong_ra = p.stdout.rstrip("\n").split("\n")
	m = re.fullmatch(r"(\d+) đạt, (\d+) trượt", dong_ra[-1]) if dong_ra else None
	for x in dong_ra[:-1] if m else dong_ra:
		if x.strip():
			print("  " + x)
	if m:
		c.ok += int(m.group(1))
		c.bad += int(m.group(2))
	if p.returncode != 0 and not (m and int(m.group(2))):
		c("tiến trình con chạy hết", False, (p.returncode, p.stderr[-3000:]))


# ═══ O – R. Ba bảng bán ra, số viết tay ═══════════════════════════════════════
def the_gioi_nho(khach, hang, cu, nhom=()) -> S.W:
	"""Thế giới tính tay được: số cũ CHỈ có `cu` = [(tháng, tên khách cũ, mã cũ, nghìn đồng bán ra)], mốc 04/2026; chưa có hoá
	đơn nào. khach: {tên cũ: (tỉnh trong file, tên ở 34 tỉnh, ERPNext có khách cùng tên không)}; hang: {mã cũ: (nhóm cũ, nhóm
	của Item cùng mã — False khi không có Item đó)}; nhom: Item Group thêm vào ba nhóm của ls_seed, mỗi nhóm có sẵn một mã."""
	w = the_gioi(live=False)
	for ten, (_tinh, tinh_34, co) in khach.items():
		F.TINH_MOI[ten] = tinh_34
		if co:
			khach_moi(w, ten)
	for ma, (_nhom_cu, nhom_song) in hang.items():
		if nhom_song is not False:
			insert("Item", name=ma, item_code=ma, item_name=f"Hàng thử {ma}", item_group=nhom_song, stock_uom="Hộp")
			w.item_group[ma], w.item_name[ma] = nhom_song, f"Hàng thử {ma}"
	for i, g in enumerate(nhom):
		insert("Item Group", name=g, item_group_name=g)
		insert("Item", name=f"HTN{i}", item_code=f"HTN{i}", item_name=f"Hàng thử nhóm {i}", item_group=g, stock_uom="Hộp")
	w.fixture.update(customers=[{"name": k, "group": "Khác", "province": x[0]} for k, x in khach.items()],
		items=[{"code": k, "name": f"Hàng thử {k}", "group": x[0], "per_carton": 10} for k, x in hang.items()],
		months=sorted({x[0] for x in cu}), grps=None, tinhs=None, nhoms=None)
	w.old_group, w.old_item_group = dict.fromkeys(khach, "Khác"), {k: x[0] for k, x in hang.items()}
	w.links = {"customers": {k: k if x[2] else None for k, x in khach.items()},
		"items": {k: None if x[1] is False else k for k, x in hang.items()}}
	nap(w, [F.dong(t, kh, ma, nghin * 1000) for t, kh, ma, nghin in cu])
	return w


def khach_moi(w, ten, dia_ban="Việt Nam") -> None:
	insert("Customer", name=ten, customer_name=ten, customer_group="Khách lẻ", territory=dia_ban)
	w.customer_group[ten], w.customer_name[ten] = "Khách lẻ", ten


def nhu_mong(w, cac_ngay, cac=BA) -> list:
	"""Kỳ vọng viết tay của các phần O – R và mong_ba phải nói cùng một điều."""
	return [x for ngay in cac_ngay for x in xem(w, ngay, cac)]


# Luật quy nhóm hàng của số cũ: [(luật, [(mã cũ, nhóm cũ, nhóm của Item cùng mã | False, nhóm phải tính vào, chỉ có ở hệ thống
# cũ)])]. Mã thứ i (đếm từ 0) bán 1, 2, 5 lần 2^i nghìn đồng ở tháng 5, 6/2025, 4/2026: từ số của một dòng đọc ngược ra được các
# mã nằm trong nó
LUAT_NHOM = (
	("đã khớp: nhóm của Item đang dùng, dù nhóm cũ là gì; Item để trống nhóm → Khác", (
		("NT01", "Nhóm thử gọn", "Hàng truyền thống", "Hàng truyền thống", False), ("NT02", "Hàng TTết", None, "Khác", False))),
	("chưa khớp, loại Tết / truyền thống: nhóm Tết / truyền thống của BC Settings", (
		("NT03", "Hàng TTết", False, "Hàng Tết", False), ("NT04", "Hàng truyền thống", False, "Hàng truyền thống", False))),
	("loại khác, tên y hệt một nhóm đang dùng (dù có thêm nhóm chỉ khác khoảng trắng)", (
		("NT05", "Nhóm thử y hệt", False, "Nhóm thử y hệt", False),)),
	("… trùng khi bỏ qua hoa thường / khoảng trắng; xét trước cách bỏ dấu (bỏ dấu thì thành hai nhóm)", (
		("NT06", "NHÓM  THỬ GỌN", False, "Nhóm thử gọn", False), ("NT07", "NHÓM THỬ ĐẬU", False, "Nhóm thử đậu", False))),
	("… trùng khi bỏ thêm dấu", (("NT08", "Nhom thu bo dau", False, "Nhóm thử bỏ dấu", False),)),
	("… hai nhóm đang dùng cùng trùng: không gộp vào nhóm nào", (
		("NT09", "NHÓM THỬ ĐÔI", False, "NHÓM THỬ ĐÔI", True), ("NT10", "Nhom thu dau", False, "Nhom thu dau", True))),
	("… không nhóm nào trùng: dòng riêng mang tên cũ; mã giả \"(…)\" cũng tính", (
		("NT11", "Nhóm thử không có", False, "Nhóm thử không có", True),
		("(mã thử)", "Nhóm thử không có", False, "Nhóm thử không có", True))),
	("nhóm cũ tên là Khác (ERPNext không có nhóm tên đó, viết kiểu nào cũng vậy), nhóm cũ để trống → Khác, không phải dòng cũ", (
		("NT16", "Khác", False, "Khác", False), ("NT17", "KHÁC", False, "Khác", False), ("NT12", "", False, "Khác", False))),
	("nhóm cũ không có Item Group nhưng hoá đơn ghi đúng tên đó: chung một dòng, không phải dòng cũ", (
		("NT13", "Nhóm thử trên hoá đơn", False, "Nhóm thử trên hoá đơn", False),)),
	("trùng tên (kể cả khác hoa thường) một Item Group trống, không mã hàng nào: nhóm của hệ thống cũ, một dòng, mang tên trên "
		"ERPNext", (("NT18", "Nhóm thử trống", False, "Nhóm thử trống", True), ("NT19", "NHÓM THỬ  TRỐNG", False, "Nhóm thử trống", True))),
	("nhóm cũ trùng tên nhóm Tết", (("NT20", "Hàng Tết", False, "Hàng Tết", False),)),
)
NHOM_THEM = ("Nhóm thử y hệt", "Nhóm  thử y hệt", "Nhóm thử gọn", "Nhóm thử đậu", "Nhóm thử dậu", "Nhóm thử bỏ dấu",
	"Nhóm thử đôi", "Nhóm  thử đôi")
# Hai nhóm chỉ có ở hệ thống cũ, số y hệt nhau, B đứng trước trong file
HAI_NHOM_CU = (("NT14", "Nhóm thử cũ B"), ("NT15", "Nhóm thử cũ A"))


def phan_o():
	print("\nO. Ngành hàng, viết tay: số cũ tính vào nhóm nào, thứ tự dòng")
	KHAC = ("NT12", "NT16", "NT17")
	ma_o, KH = [x for _luat, ds in LUAT_NHOM for x in ds], "Khách thử O"
	co_ma = {**{x[0]: 2 ** i for i, x in enumerate(ma_o)}, **{ma: 2 ** len(ma_o) for ma, _g in HAI_NHOM_CU}}
	w = the_gioi_nho({KH: ("Hà Nội", "Hà Nội", False)}, {**{x[0]: x[1:3] for x in ma_o}, **{ma: (g, False) for ma, g in
		HAI_NHOM_CU}}, [(t, KH, ma, he * k) for t, he in (("2025-05", 1), ("2025-06", 2), ("2026-04", 5)) for ma, k in co_ma.items()],
		NHOM_THEM)
	w.old_kind["Hàng Tết"] = "tet"  # nhóm cũ tên y hệt nhóm Tết của BC Settings
	w.derive()
	insert("Item Group", name="Nhóm thử trống", item_group_name="Nhóm thử trống")
	w.item_name["NTX"] = "Hàng thử đã xoá"  # mã không còn trên ERPNext: dòng hoá đơn của nó giữ nhóm ghi trên hoá đơn
	# Hoá đơn (nghìn đồng) theo nhóm HIỆN TẠI của mã, dù dòng ghi nhóm nào: tháng 5, 01 – 15/6, 16 – 30/6/2026. "Khác" = mã để
	# trống nhóm (NT02), mã đã xoá có dòng không ghi nhóm
	moi = {"Hàng truyền thống": (1_000, 2_000, 5_000), "Nhóm thử trên hoá đơn": (3_000, 0, 0), "Nhóm thử gọn": (0, 700, 0),
		"Khác": (600, 0, 0), "Nhóm thử mới B": (250, 0, 0), "Nhóm thử mới A": (250, 0, 0)}
	hoa_don(w, "2026-05-10", "Khách thử 001", [("NT01", 1, 500_000), ("NT01", 1, 300_000, "Nhóm thử mới B"), ("NT01", 1, 200_000, ""),
		("NT02", 1, 400_000), ("NTX", 1, 200_000, ""), ("NTX", 1, 3_000_000, "Nhóm thử trên hoá đơn"),
		("NTX", 1, 250_000, "Nhóm thử mới B"), ("NTX", 1, 250_000, "Nhóm thử mới A")])
	hoa_don(w, "2026-06-15", "Khách thử 001", [("NT01", 1, 1_000_000), ("NT01", 1, 1_000_000, "Nhóm thử gọn"),
		("NTX", 1, 700_000, "Nhóm thử gọn")])
	hoa_don(w, "2026-06-16", "Khách thử 001", [("NT01", 1, 5_000_000)])
	for them in ({"tra": 1}, {"duyet": 0}, {"duyet": 2}, {"dau_ky": "Yes"}):  # trả hàng, nháp, đã huỷ, số dư đầu kỳ: không tính
		dau = -1 if "tra" in them else 1
		hoa_don(w, "2026-06-10", "Khách thử 001", [("NT01", dau, dau * 9_000_000), ("NTX", dau, dau * 9_000_000, "Nhóm thử nháp")],
			**them)

	def nam_o(p) -> dict:
		"""{mã cũ: (nhóm, old_only) của dòng đang chứa số của nó}."""
		return {x[0]: (r["item_group"], r["old_only"]) for r in p["rows"] for i, x in enumerate(ma_o)
			if int(r["same_period"]) // 3000 >> i & 1}

	with S.on_day("2026-06-30"):
		nam = nam_o(goi("ngành hàng", hist=1))
	for luat, ds in LUAT_NHOM:
		so(luat, {x[0]: nam.get(x[0]) for x in ds}, {x[0]: x[3:] for x in ds})
	co = {g: co_ma[ma] for ma, g in HAI_NHOM_CU}
	for x in ma_o:
		co[x[3]] = co.get(x[3], 0) + co_ma[x[0]]
	cuoi = ("Hàng Tết", "Nhóm thử bỏ dấu", "Nhóm thử đậu", "Nhóm thử y hệt", "Nhóm thử cũ A", "Nhóm thử cũ B", "Nhóm thử trống",
		"Nhóm thử không có", "Nhom thu dau", "NHÓM THỬ ĐÔI")
	rieng = cuoi[-6:]  # xếp sau mọi nhóm đang dùng, dù cùng kỳ lớn hơn

	def dong_o(g, n, he, tron) -> dict:
		"""Dòng của nhóm g: năm nay = n phần đầu của `moi`, cùng kỳ = he × cỡ, cả năm ngoái = 8 × cỡ, cặp hết T5 = 1 × cỡ."""
		nay, k = moi.get(g, (0, 0, 0)), co.get(g, 0) * 1000
		return {"item_group": g, "old_only": g in rieng, "amount": sum(nay[:n]) * 1000, "same_period": he * k, "last_year": 8 * k,
			"growth": None if tron or g in rieng else tang(sum(nay[:n]) * 1000, he * k), **({"cur_closed": nay[0] * 1000,
			"sp_closed": k, "growth_closed": None if g in rieng else tang(nay[0] * 1000, k)} if tron else {})}

	hd, htt, dau = "Nhóm thử trên hoá đơn", "Hàng truyền thống", ("Nhóm thử gọn", "Khác", "Nhóm thử mới A", "Nhóm thử mới B")
	for ngay, n, he, thu_tu in (("2026-06-30", 3, 3, (htt, hd, *dau, *cuoi)), ("2026-06-15", 2, 2, (hd, htt, *dau, *cuoi))):
		with S.on_day(ngay):
			p = goi("ngành hàng", hist=1)
		so(f"{ngay}: mọi số của {len(thu_tu)} dòng, đúng thứ tự (năm nay, rồi cùng kỳ, rồi tên; nhóm chỉ có ở hệ thống cũ xếp sau)"
			+ ("; nửa tháng 6 ước tính → cặp hết T5" if he == 2 else ""), p["rows"], [dong_o(g, n, he, he == 2) for g in thu_tu])
	so_nhieu("… = kỳ vọng tính lại", nhu_mong(w, ("2026-06-15", "2026-06-30"), ("ngành hàng",)))

	def doi(nhan, nhom):
		"""Sau một thay đổi: {nhóm: (năm nay nghìn đồng, các mã cũ, old_only)} của ngày 30/06."""
		with S.on_day("2026-06-30"):
			p = goi("ngành hàng", hist=1)
		so_nhieu(nhan, [(g, [dong(p, "item_group", g).get(x) for x in ("amount", "same_period", "old_only")], [nay * 1000, 3000 * sum(
			co_ma[x] for x in cac_ma), cu]) for g, (nay, cac_ma, cu) in nhom.items()] + nhu_mong(w, ("2026-06-30",), ("ngành hàng",)))

	w.settings.update(tet_item_group="Nhóm thử quà", traditional_item_group="Nhóm thử y hệt")
	w.kind_map = {"Hàng TTết": "tet", "Hàng truyền thống": "traditional", "Nhóm thử y hệt": "other"}
	w.old_kind["Hàng Tết"] = "other"
	dat(tet_item_group="Nhóm thử quà", traditional_item_group="Nhóm thử y hệt", ls_kind_map=json.dumps(w.kind_map))
	w.derive()
	doi("BC Settings đặt nhóm Tết, nhóm truyền thống khác (chưa có mã hàng, dòng hoá đơn nào): mã chưa khớp sang nhóm mới, mã đã "
		"khớp ở lại; nhóm cũ trùng tên nhóm truyền thống mà quản trị đặt là loại khác → Khác; trùng tên nhóm Tết trước đây → nhóm đó",
		{"Nhóm thử quà": (0, ("NT03",), False), "Nhóm thử y hệt": (0, ("NT04",), False),
		"Hàng truyền thống": (8_000, ("NT01",), False), "Khác": (600, ("NT02", "NT05", *KHAC), False), "Hàng Tết": (0, ("NT20",),
		False)})
	insert("Item Group", name="Nhóm thử không có", item_group_name="Nhóm thử không có")
	frappe.db.sql("DELETE FROM `tabItem Group` WHERE name = 'Nhóm thử dậu'")
	doi("ERPNext thêm nhóm trùng tên nhóm cũ nhưng chưa có mã nào: vẫn là nhóm của hệ thống cũ; bớt một trong hai nhóm trùng khi bỏ "
		"dấu: dòng cũ vào nhóm còn lại", {"Nhóm thử không có": (0, ("NT11", "(mã thử)"), True), "Nhóm thử đậu": (0, ("NT07",
		"NT10"), False)})
	for ma, g in (("HTM1", "Nhóm thử không có"), ("HTM2", "Nhóm thử trống")):
		insert("Item", name=ma, item_code=ma, item_name=f"Hàng thử {ma}", item_group=g, stock_uom="Hộp")
	doi("… nhóm có mã hàng đầu tiên: thành nhóm đang dùng", {"Nhóm thử không có": (0, ("NT11", "(mã thử)"), False),
		"Nhóm thử trống": (0, ("NT18", "NT19"), False)})
	noi_hang(w, "NT01", "Mã thử đã xoá")
	noi_hang(w, "NT02", "Mã thử đã xoá")
	doi("liên kết của mã cũ trỏ tới Item không còn trên ERPNext: mã cũ quay về nhóm cũ, loại cũ của nó", {"Hàng truyền thống": (8_000,
		(), False), "Nhóm thử gọn": (700, ("NT01", "NT06"), False), "Nhóm thử quà": (0, ("NT02", "NT03"), False), "Khác": (600,
		("NT05", *KHAC), False)})
	insert("Item Group", name="Nhóm thử mới A", item_group_name="Nhóm thử mới A")
	w.settings["tet_item_group"] = "nhóm  thử MỚI A"
	dat(tet_item_group="nhóm  thử MỚI A")
	w.derive()
	doi("tên nhóm ở BC Settings khác tên trên ERPNext về hoa thường, khoảng trắng: vẫn vào đúng dòng của nhóm trên ERPNext", {
		"Nhóm thử mới A": (250, ("NT02", "NT03"), False)})
	w.settings["tet_item_group"] = "Nhóm thử quà"
	dat(tet_item_group="Nhóm thử quà")
	w.derive()
	with S.on_day("2026-05-05"):
		p = goi("ngành hàng", hist=1)
	so("05/05/2026, chưa có hoá đơn nào: nhóm về sau mới có trên hoá đơn là nhóm của hệ thống cũ, nhóm cũ trống (Khác) thì không",
		{r["item_group"]: r["old_only"] for r in p["rows"]}, {**dict.fromkeys(("Khác", "Nhóm thử gọn", "Nhóm thử quà", "Nhóm thử đậu",
		"Nhóm thử y hệt", "Nhóm thử bỏ dấu", "Nhóm thử không có", "Nhóm thử trống", "Hàng Tết"), False), **dict.fromkeys((
		"Nhóm thử trên hoá đơn", "Nhóm thử cũ A", "Nhóm thử cũ B", "NHÓM THỬ ĐÔI"), True)})
	w.settings.update(tet_item_group="Hàng Tết", traditional_item_group="Hàng truyền thống")
	w.kind_map = {"Hàng Tết": "other"}
	dat(tet_item_group="Hàng Tết", traditional_item_group="Hàng truyền thống", ls_kind_map=json.dumps(w.kind_map))
	w.derive()
	doi("quản trị đặt nhóm cũ trùng tên nhóm Tết là loại khác: không về lại nhóm Tết theo tên mà vào Khác", {
		"Hàng Tết": (0, ("NT02", "NT03"), False), "Khác": (600, ("NT20", *KHAC), False)})


# Khách (số sau "Khách thử P"), ERPNext có khách đó không, nghìn đồng: năm nay · cùng kỳ (tháng 5, 6) · phần sau của năm ngoái
KHACH_P = ((1, True, 900, 100, 0), (2, True, 500, 300, 0), (3, True, 500, 800, 0), (5, True, 400, 200, 0), (4, True, 400, 200, 0),
	(6, True, 300, 0, 0), (7, True, 0, 2_000, 0), (8, False, 0, 1_000, 500), (10, False, 0, 1_000, 500), (9, False, 0, 1_000, 900),
	(11, True, 0, 0, 700), (12, True, 0, 600, 0), (13, True, 100, -200, 0))  # P13: file cũ ghi ngược dấu, bán ra âm
# Số dòng xin → số dòng được, rows, ref_rows
TAY_P = ((1, 1, (1,), (7,)), (-3, 1, (1,), (7,)), (4, 4, (1, 3, 2, 4), (7, 9, 8, 10)), ("5", 5, (1, 3, 2, 4, 5), (7, 9, 8, 10)),
	(6, 6, (1, 3, 2, 4, 5, 6), (7, 9, 8, 10, 12)), *((x, n, (1, 3, 2, 4, 5, 6, 13), (7, 9, 8, 10, 12)) for x, n in (
	(8, 8), (0, 8), ("abc", 8), (None, 8), ("", 8), (50, 50), (1000, 50))))


def phan_p():
	print("\nP. Top khách hàng, viết tay: số dòng, thứ tự, khách lớn của cùng kỳ (ref_rows), khách đổi tên / gộp")
	ten = "Khách thử P{}".format
	w = the_gioi_nho({ten(i): ("Hà Nội", "Hà Nội", co) for i, co, _nay, *cu in KHACH_P if any(cu)},
		{"NP01": ("Hàng truyền thống", "Hàng truyền thống")}, [(t, ten(i), "NP01", so) for i, _co, _nay, cung, sau in KHACH_P
		for t, so in (("2025-05", cung // 2), ("2025-06", cung // 2), ("2026-04", sau)) if so])
	khach_moi(w, ten(6))
	for i, _co, nay, *_cu in KHACH_P:
		for ngay in ("2026-05-10", "2026-06-10") if nay else ():
			hoa_don(w, ngay, ten(i), [("NP01", 1, nay * 500)])
	hoa_don(w, "2026-06-11", ten(7), [("NP01", -1, -50_000)], tra=1)
	hoa_don(w, "2026-06-12", ten(6), [("NP01", 1, 5_000_000)], duyet=0)
	khoa = {i: ten(i) if co else "ls:" + w.docnames["customers"][ten(i)] for i, co, *_so in KHACH_P}

	def dong_p(i) -> dict:
		co, nay, cung, sau = next(x[1:] for x in KHACH_P if x[0] == i)
		return {"customer": ten(i), "customer_id": khoa[i], "old_only": not co, "amount": nay * 1000, "same_period": cung * 1000,
			"last_year": (cung + sau) * 1000, "growth": tang(nay, cung) if co else None}

	with S.on_day("2026-06-30"):
		ds = [(x, kd.get_top_customers(limit=x[0], hist=1)) for x in TAY_P]
		nen = [(x, kd.get_top_customers(limit=x[0])["meta"]["limit"]) for x in TAY_P]
	so_nhieu("limit = 1, −3, 4, \"5\", 6, 8, 0, chữ lạ, None, rỗng, 50, 1000: số dòng được (1 → 50, như hist = 0), rows và ref_rows "
		"đúng khách, đúng thứ tự", [(f"limit={x[0]!r}", [p["meta"]["limit"], *([r["customer_id"] for r in p[k]] for k in ("rows",
		"ref_rows"))], [x[1], *([khoa[i] for i in y] for y in x[2:])]) for x, p in ds] + [(f"hist = 0, limit={x[0]!r}", n, x[1])
		for x, n in nen])
	p = next(p for x, p in ds if x[0] == 8)
	so("… mọi số của từng dòng: hoà số thì theo cùng kỳ (cả năm ngoái với ref_rows) rồi mã khách; khách mới, khách có cùng kỳ âm "
		"không tăng trưởng; khách cũ chưa khớp mang mã ls:…", {k: p[k] for k in ("rows", "ref_rows")}, {"rows": [dong_p(i) for i in (1, 3,
		2, 4, 5, 6, 13)],
		"ref_rows": [dong_p(i) for i in (7, 9, 8, 10, 12)]})
	so("… tổng gồm cả khách không có trong bảng (khách chỉ mua phần sau của năm ngoái)", p["meta"]["compare"],
		{"current": 3_100_000, "same_period": 7_000_000, "last_year": 9_600_000, "growth": -55.7})
	so_nhieu("… = kỳ vọng tính lại (30/06, và 15/06 có cặp hết T5)", nhu_mong(w, ("2026-06-30", "2026-06-15"),
		("top khách", "top khách 50")))
	for ngay, nhan, *kv in (("2026-04-30", "cả năm nay còn trong số cũ", (7, 9, 8, 10, 3, 11, 12, 2, 4, 5, 1), ()),
			("2026-05-05", "năm nay chưa bán gì, cùng kỳ 5/31 tháng 5", (), (7, 9, 8, 10, 3, 12, 2, 4, 5, 1))):
		with S.on_day(ngay):
			p = goi("top khách 50", hist=1)
		so(f"{ngay}, {nhan}: rows, ref_rows; hai khách số y hệt nhau theo mã, không theo thứ tự trong file", [[r["customer_id"]
			for r in p[k]] for k in ("rows", "ref_rows")], [[khoa[i] for i in x] for x in kv])

	def doi_ma(cu, moi, gop_vao=False):
		"""Đổi tên khách trên ERPNext (frappe.rename_doc): mã ở mọi cột Link đổi theo, customer_name trên hoá đơn cũ giữ nguyên;
		gop_vao: gộp vào khách `moi` đã có."""
		frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = %s" if gop_vao else
			"UPDATE `tabCustomer` SET name = %(m)s, customer_name = %(m)s WHERE name = %(c)s", (cu,) if gop_vao else {"m": moi, "c": cu})
		frappe.db.sql("UPDATE `tabSales Invoice` SET customer = %s WHERE customer = %s", (moi, cu))
		frappe.db.sql(f"UPDATE `tab{KHACH_CU}` SET customer = %s WHERE customer = %s", (moi, cu))
		for x in w.live:
			x["customer"] = moi if x["customer"] == cu else x["customer"]
		w.customer_group[moi], w.customer_name[moi] = w.customer_group.pop(cu), moi
		del w.customer_name[cu]
		w.links["customers"] = {k: moi if v == cu else v for k, v in w.links["customers"].items()}
		w.derive()

	doi_ma(ten(3), "A khách thử P3")
	doi_ma(ten(2), ten(1), gop_vao=True)
	with S.on_day("2026-06-30"):
		p = goi("top khách", hist=1)
	so("P3 đổi tên, P2 gộp vào P1 trên ERPNext: mỗi khách một dòng, đủ số cũ lẫn hoá đơn, tổng không đổi", ([[r[k] for k in (
		"customer_id", "old_only", "amount", "same_period", "last_year", "growth")] for r in p["rows"][:2]], len(p["rows"]),
		[r["customer_id"] for r in p["ref_rows"]], p["meta"]["compare"]["same_period"]), ([[ten(1), False, 1_400_000, 400_000, 400_000,
		250.0], ["A khách thử P3", False, 500_000, 800_000, 800_000, -37.5]], 6, [khoa[i] for i in (7, 9, 8, 10, 12)], 7_000_000))
	so("… tên hiện ra là tên đang dùng", [r["customer"] for r in p["rows"][:2]], [ten(1), "A khách thử P3"])


# Hoá đơn của phần Q: (ngày, khách "Khách thử T…", tỉnh ghi trên hoá đơn, tên ở 34 tỉnh, nghìn đồng)
HD_Q = (("2026-05-10", "1", "Hà Giang", "Tuyên Quang", 600), ("2026-05-11", "2", "TP Hồ Chí Minh", "TP. Hồ Chí Minh", 300),
	("2026-06-10", "3", "Quận thử 9, TP. Hồ Chí Minh", "TP. Hồ Chí Minh", 100), ("2026-06-11", "4", None, "Khác", 50),
	("2026-06-12", "4", "", "Khác", 30), ("2026-06-13", "5", "Chưa rõ", "Khác", 20), ("2026-06-14", "7 Đà Nẵng", "Huế", "Huế", 100),
	("2026-06-16", "6", "Quảng Trị", "Quảng Trị", 0), ("2026-06-17", "9", "Hà Nội", "Hà Nội", 10))
# Khách cũ: tỉnh trong file, tên ở 34 tỉnh, cỡ (tháng 5, 6/2025, 4/2026 bán 1, 2, 5 × cỡ nghìn đồng), địa bàn trên ERPNext
KHACH_Q = {"1": ("Hà Giang", "Tuyên Quang", 1, "Bắc Giang"), "2": ("Tuyên Quang", "Tuyên Quang", 2, "All Territories"),
	"3": ("Bình Dương", "TP. Hồ Chí Minh", 4, "Hà Nội"), "4": ("(không rõ)", "Khác", 8, None),
	"5": ("Nghệ An", "Nghệ An", 32, "TP. Hồ Chí Minh"), "6": ("Cần Thơ", "Cần Thơ", 64, "Việt Nam"),
	"7 Đà Nẵng": ("(không rõ)", "Đà Nẵng", 16, "Việt Nam"), "8": ("Yên Bái", "Lào Cai", 128, "Việt Nam"),
	"9": ("Vĩnh Long", "Vĩnh Long", 3, "Hà Nội"), "10": ("Kiên Giang", "An Giang", 3, "Việt Nam")}
# Ba kiểu site → các dòng ngày 30/06/2026, đúng thứ tự: (tỉnh, năm nay nghìn đồng, tỷ trọng, cỡ của số cũ)
_HET_Q = (("Lào Cai", 0, 0, 128), ("Cần Thơ", 0, 0, 64), ("Nghệ An", 0, 0, 32))
TAY_Q = (
	("custom_tỉnh", "cột tỉnh trên hoá đơn", (("Tuyên Quang", 600, 49.6, 3), ("TP. Hồ Chí Minh", 400, 33.1, 4),
		("Khác", 100, 8.3, 8), ("Huế", 100, 8.3, 0), ("Hà Nội", 10, 0.8, 0), *_HET_Q, ("Đà Nẵng", 0, 0, 16), ("An Giang", 0, 0, 3),
		("Vĩnh Long", 0, 0, 3))),
	("custom_tinh", "site đặt tên cột không dấu", (("Thanh Hóa", 1_210, 100.0, 0), *_HET_Q, ("Đà Nẵng", 0, 0, 16), ("Khác", 0, 0, 8),
		("TP. Hồ Chí Minh", 0, 0, 4), ("An Giang", 0, 0, 3), ("Tuyên Quang", 0, 0, 3), ("Vĩnh Long", 0, 0, 3))),
	# T3 không còn trên ERPNext; T2, T4, T6 không có địa bàn rõ và tên không có tên tỉnh; T7: tỉnh nằm trong tên
	("customer.territory", "không có cột tỉnh: địa bàn của khách, rồi tên khách", (("Bắc Ninh", 600, 49.6, 0),
		("Khác", 480, 39.7, 8), ("Đà Nẵng", 100, 8.3, 16), ("TP. Hồ Chí Minh", 20, 1.7, 4), ("Hà Nội", 10, 0.8, 0), *_HET_Q,
		("An Giang", 0, 0, 3), ("Tuyên Quang", 0, 0, 3), ("Vĩnh Long", 0, 0, 3))),
)


def phan_q():
	print("\nQ. Tỉnh thành, viết tay: tỉnh của số cũ và của hoá đơn, tỉnh chỉ có năm trước, ba kiểu site")
	ten = "Khách thử T{}".format
	w = the_gioi_nho({ten(k): (*x[:2], True) for k, x in KHACH_Q.items()}, {"NQ01": ("Hàng truyền thống", "Hàng truyền thống")},
		[(t, ten(k), "NQ01", he * x[2]) for t, he in (("2025-05", 1), ("2025-06", 2), ("2026-04", 5)) for k, x in KHACH_Q.items()])
	for k, x in KHACH_Q.items():
		frappe.db.sql("UPDATE `tabCustomer` SET territory = %s WHERE name = %s", (x[3], ten(k)))
	for ngay, k, tinh, tinh_34, nghin in HD_Q:
		hoa_don(w, ngay, ten(k), [("NQ01", 1, nghin * 1000)], tinh=tinh, tinh_34=tinh_34)
	hoa_don(w, "2026-06-15", ten("6"), [("NQ01", -1, -40_000)], tra=1, tinh="Quảng Ninh")
	hoa_don(w, "2026-06-15", ten("6"), [("NQ01", 1, 70_000)], dau_ky="Yes", tinh="Quảng Ninh")
	so_nhieu("cột tỉnh trên hoá đơn: 15/06 (có cặp hết T5), 30/06 = kỳ vọng tính lại", nhu_mong(w, ("2026-06-15", "2026-06-30"),
		("tỉnh",)))
	for nguon, nhan, dong_kv in TAY_Q:
		if nguon == "custom_tinh":
			frappe.db.sql("ALTER TABLE `tabSales Invoice` CHANGE `custom_tỉnh` `custom_tinh` VARCHAR(140)")
			frappe.db.sql("UPDATE `tabSales Invoice` SET custom_tinh = 'Thanh Hoá'")
		elif nguon == "customer.territory":
			drop_column("Sales Invoice", "custom_tinh")
			frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = %s", (ten("3"),))
		with S.on_day("2026-06-30"):
			p, nen = goi("tỉnh", hist=1), goi("tỉnh")
		so(f"{nhan}: mọi số, tỷ trọng (tỉnh năm nay chưa bán: 0), thứ tự; hoá đơn 0 đồng, hàng trả, số dư đầu kỳ không thành dòng",
			(p["meta"]["source"], p["meta"]["total"], p["rows"]), (nguon, 1_210_000, [{"province": t, "sales": s * 1000, "pct": ty,
			"same_period": 3000 * co, "last_year": 8000 * co, "growth": tang(s, 3 * co)} for t, s, ty, co in dong_kv]))
		nay = [({r["province"]: r["sales"] for r in x["rows"] if r["sales"]}, x["meta"]["source"], x["meta"]["total"])
			for x in (p, nen)]
		so_nhieu("… năm nay, nguồn, tổng như hist = 0; cả năm ngoái, năm nay như Lịch sử bán hàng › Tỉnh thành", [("hist = 0", *nay),
			nhu_lich_su("2026-06-30")])


def bo_ten(p) -> dict:
	"""Payload bỏ tên khách (customer), còn mã khách."""
	return {k: v if k == "meta" else [{a: b for a, b in r.items() if a != "customer"} for r in v] for k, v in p.items()}


def phan_r():
	print("\nR. Kỳ so chỉ từ hoá đơn, viết tay: năm trước cũng đã nằm trên ERPNext; số cũ đang tắt")
	ten, HTT, SPK = "Khách thử R{}".format, "Hàng truyền thống", "Sản phẩm khác"
	w = the_gioi_nho({ten(1): ("Hà Nội", "Hà Nội", True)}, {"NR01": (HTT, HTT), "NR02": ("Sản phẩm", SPK)},
		[(f"{y}-{m:02d}", ten(1), "NR01", 1_000) for y, m in ((2025, 5), (2025, 6), (2025, 12), (2026, 4))])
	for i in (2, 3, 4):
		khach_moi(w, ten(i))
	for ngay, i, ma, tinh, nghin in (("2026-05-15", 1, "NR01", "Hà Nội", 1_000), ("2026-06-10", 2, "NR02", "Huế", 400),
			("2026-06-25", 1, "NR01", "Hà Nội", 5_000), ("2026-12-10", 3, "NR02", "Cần Thơ", 700)):
		hoa_don(w, ngay, ten(i), [(ma, 1, nghin * 1000)], tinh=tinh)
	# Đầu năm TC mới khách R1 đổi tên trên ERPNext (mã giữ nguyên): hoá đơn cũ còn mang tên trước
	frappe.db.sql("UPDATE `tabCustomer` SET customer_name = 'An khách thử' WHERE name = %s", (ten(1),))
	w.customer_name[ten(1)] = "An khách thử"
	for ngay, i, ma, tinh, nghin in (("2027-05-10", 1, "NR01", "Hà Nội", 1_500), ("2027-06-20", 2, "NR02", "Huế", 100),
			("2027-06-20", 4, "NR01", "Đà Nẵng", 50), ("2027-06-21", 1, "NR01", "Hà Nội", 9_999)):
		hoa_don(w, ngay, ten(i), [(ma, 1, nghin * 1000)], tinh=tinh)
	frappe.db.sql("UPDATE `tabSales Invoice` SET customer_name = NULL WHERE customer = %s", (ten(4),))

	def dong_r(khoa, cot, ma, nay, cung, ca_nam, tang_truong, **khac) -> dict:
		return {khoa: ma, cot: nay * 1000, "same_period": cung * 1000, "last_year": ca_nam * 1000, "growth": tang_truong, **khac}

	kh = [dong_r("customer_id", "amount", ten(i), *x, old_only=False) for i, *x in ((1, 1_500, 1_000, 6_000, 50.0),
		(2, 100, 400, 400, -75.0), (4, 50, 0, 0, None))]
	kv = {"tỉnh": [dong_r("province", "sales", *x, pct=ty) for *x, ty in (("Hà Nội", 1_500, 1_000, 6_000, 50.0, 90.9),
			("Huế", 100, 400, 400, -75.0, 6.1), ("Đà Nẵng", 50, 0, 0, None, 3.0), ("Cần Thơ", 0, 0, 700, None, 0))],
		"ngành hàng": [dong_r("item_group", "amount", *x, old_only=False) for x in ((HTT, 1_550, 1_000, 6_000, 55.0),
			(SPK, 100, 400, 1_100, -75.0))], "top khách": kh, "top khách 50": kh}
	cp = {"current": 1_650_000, "same_period": 1_400_000, "last_year": 7_100_000, "growth": 17.9}
	for bat in (1, 0):
		dat(ls_in_reports=bat)
		with S.on_day("2027-06-20"):
			ds = {n: goi(n, hist=1) for n in BA}
			nen = {n: goi(n) for n in BA}
		so_nhieu(f"20/06/2027, hai năm đều nằm trên ERPNext, số cũ {'đang dùng (không kỳ nào chạm)' if bat else 'đang tắt'}: "
			"tăng trưởng tính thẳng, không history, không closed", [x for n, p in ds.items() for x in ((f"{n} · dòng",
			bo_ten(p)["rows"], kv[n]), (f"{n} · ref_rows", p.get("ref_rows"), [] if n.startswith("top") else None),
			(f"{n} · meta", p["meta"], {**nen[n]["meta"], "compare": cp}))])
	so("… hoá đơn không ghi tên khách: hiện mã khách, như hist = 0", [dong(p, "customer_id", ten(4)).get("customer") for p in (
		ds["top khách"], nen["top khách"])], [ten(4)] * 2)
	so("… khách đổi tên giữa hai năm: tên đang dùng như hist = 0, không phải tên trên hoá đơn năm ngoái", [dong(p, "customer_id",
		ten(1)).get("customer") for p in (ds["top khách"], nen["top khách"])], ["An khách thử"] * 2)
	with S.on_day("2026-06-20"):
		ds = {n: goi(n, hist=1) for n in BA}
	so_nhieu("20/06/2026, số cũ đang tắt: chưa năm nào trước đó có hoá đơn → kỳ so 0, không tăng trưởng", [(n, (p["meta"]["compare"],
		{x for r in p["rows"] for x in (r["same_period"], r["last_year"], r["growth"])}, "history" in p["meta"]), ({"current":
		1_400_000, "same_period": 0, "last_year": 0, "growth": None}, {0, None}, False)) for n, p in ds.items()])
	dat(ls_in_reports=1)
	so_nhieu("bật lại: = kỳ vọng tính lại ở 30/04 (năm trước còn ở số cũ), 20/06/2026 và 20/06/2027, kể cả tên khách",
		nhu_mong(w, ("2027-04-30", "2026-06-20", "2027-06-20")))


# ═══ M. Soát chung ════════════════════════════════════════════════════════════
SO_SANH = {"current", "same_period", "this_year", "last_year_out"}  # cửa sổ được đem so (last_year chỉ để xem)
TIEN = {"sales", "returns", "net", "this_year", "last_year", "last_year_out", "last_year_target", "total_in", "total_return",
	"ty_closed", "ly_closed", "amount", "current", "same_period", "cur_closed", "sp_closed", "total"}
HOP = {"qty", "qty_sp", "qty_closed", "qty_sp_closed", "ly_net_boxes"}


def phan_m():
	print(f"\nM. Soát chung {len(_DA_NHAN)} payload hist = 1 đã nhận ở mọi phần trên")
	xau = {"json": [], "tang": [], "cap": [], "tron": [], "est": []}
	for n, p in _DA_NHAN:
		try:
			json.dumps(p, allow_nan=False)
		except (TypeError, ValueError) as e:
			xau["json"].append((n, str(e)))
		h, cap, rows = p["meta"].get("history"), p["meta"].get("closed"), [*p["rows"], *p.get("ref_rows", ())]
		for r in (*rows, *((p["meta"], p["meta"]["compare"], cap or {}) if n in BA else ())):
			for k, v in r.items():
				if v is not None and (k in TIEN and v != round(v) or k in HOP and v != round(v, 3)):
					xau["tron"].append((n, k, v))
		if not h:  # ba bảng bán ra luôn có khoá old_only, nhưng dòng chỉ có ở hệ thống cũ thì phải có số cũ
			if cap or any(r["old_only"] if n in BA else True for r in rows if "old_only" in r):
				xau["cap"].append((n, "có số cũ mà không có meta.history"))
			continue
		for k, x in h["ref"].items():
			sai = [e for e in x["est"] if not 0 < e["days"] < e["of"]]
			if sai or (x["q"] == "est") != bool(x["est"]) or x["est"] and not x["used"]:
				xau["est"].append((n, k, x))
			if "gap" in x and not (x["gap"] and x["gap"] == sorted(set(x["gap"]))
					and all(re.fullmatch(r"\d{4}-\d\d", t) for t in x["gap"])):
				xau["est"].append((n, k, x))
		uoc = khong_so(*(x for k, x in h["ref"].items() if k in SO_SANH))
		tang_chinh = [*(r.get("growth_pct", r.get("growth")) for r in rows), *(p["meta"].get("growth") or {}).values(),
			lay(p, "meta.compare.growth")]
		if uoc and n not in ("theo tháng", "mã hàng Tết") and [v for v in tang_chinh if v is not None]:
			xau["tang"].append((n, h["ref"]))
		if cap and not (uoc and cap["label"] == f"hết T{int(cap['to'][5:7])}" and cap["to"][5:7] == cap["ref_to"][5:7]
				and cap["months"] >= 1):
			xau["cap"].append((n, cap))
	c("mọi payload ghi được ra JSON (không Decimal, không NaN)", not xau["json"], xau["json"][:3])
	c("tiền tròn đồng, số hộp không quá 3 chữ số thập phân, không đuôi nhị phân", not xau["tron"], xau["tron"][:3])
	c("q = est khi và chỉ khi có tháng phải chia (0 < ngày < số ngày của tháng); gap chỉ có mặt khi có tháng thiếu số",
		not xau["est"], xau["est"][:3])
	c("một trong hai kỳ đem so là ước tính / thiếu số → không một tăng trưởng chính nào", not xau["tang"], xau["tang"][:3])
	c("closed chỉ khi không so thẳng được, nhãn = tháng của ngày cuối, hai phía cùng tháng dương lịch", not xau["cap"],
		xau["cap"][:3])
	c("hist = 1: chỉ câu SELECT, không câu nào đọc đồng hồ của DB", not _CAU_LA, _CAU_LA[:3])


# ═══ Chạy ═════════════════════════════════════════════════════════════════════
def chay(fn, *a):
	"""Một phần ném exception ngoài dự kiến → một dòng trượt kèm traceback, chạy tiếp phần sau."""
	t0 = time.perf_counter()
	try:
		return fn(*a)
	except Exception:  # noqa: BLE001
		c(f"{fn.__name__} chạy hết", False, traceback.format_exc())
	finally:
		frappe.session.user = VIEWER
		S.reset_today()
		if os.environ.get("BC_TEST_GIO"):
			print(f"  · {fn.__name__}: {time.perf_counter() - t0:.1f} s")


def chay_chinh(lon=True):
	goc = chay(phan_a)
	print(f"\nDựng thế giới thử (ls_seed.world) trên DB {DB}")
	w = the_gioi()
	chay(phan_b, w)
	bo_sung(w)
	chay(phan_c, goc)
	for f in (phan_d, phan_e1, phan_e2, phan_e3, phan_f1, phan_f2, phan_f3, phan_f4, phan_g, phan_g2, phan_h):
		chay(f, w)
	chay(phan_i, w, goc)
	chay(phan_n, w)
	chay(phan_k, w, goc)  # phá dữ liệu (xoá bảng) — sau cùng của w
	for f in (phan_f5, phan_o, phan_p, phan_q, phan_r):  # mỗi phần dựng thế giới riêng
		chay(f)
	chay(phan_m)
	if lon:
		chay_con()


if __name__ == "__main__":
	if sys.argv[1:] == ["lon"]:
		chay(phan_l)
	else:
		chay_chinh(lon=sys.argv[1:] != ["nho"])
	c.done()

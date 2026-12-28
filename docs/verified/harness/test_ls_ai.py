"""Trợ lý AI và số hệ thống cũ (Lịch sử bán hàng) — đặc tả §5.6, §7.2: AI KHÔNG dùng số cũ, chỉ thêm hai lớp bảo vệ.

A. Tĩnh: redact.NGUON (mục Customer) có nguồn chép tên BC Sales History Customer (HE_THONG_CU); bảng nhãn kênh / tỉnh
   chép trong redact = bảng gốc của bc.api; sqlguard.TIEN_TO_CAM có "tabbc sales history"; bc/ai/collect.py không
   nhắc hist.
B. Mã giả (bc.ai.redact) trên thế giới của ls_fixture (22 khách đang dùng + một NCC), nạp file thử như bộ nạp
   (ls_nap.load_file, mốc 2026-04, đã TẮT trong báo cáo): mọi tên khách cũ là tên đã biết — che trong gói số (cả
   khoá không phải khoá đối tác), chữ tự do, câu hỏi (gõ thường / HOA / không dấu / NFD), câu trả lời cũ gửi lại, kết
   quả công cụ (xem_mang, run_select); cặp chỉ khác dấu → hai mã khác nhau; tên cũ đã nối → mã của khách đang dùng;
   tên chưa nối → mã riêng, ổn định qua hai lượt, nạp lại, đổi thứ tự khách trong file; nối tay; chỉ SELECT, bỏ trùng
   theo ĐÚNG chuỗi (đột biến: collation mặc định thì mất một tên của cặp Tam / Tâm).
   Liên kết treo (khách đã xoá) = chưa nối: mỗi tên cũ một mã, hoàn nguyên ra đúng tên đó, khách mới tên gần giống
   không giành được. Tên lưu hai dấu cách / NBSP, gõ một dấu cách vẫn che. Dấu cách cuối, thiếu cột tên: không thừa mã.
   Tên cũ trùng NHÃN báo cáo (kênh, tỉnh, Customer Group, Territory, Item Group): chỉ che dưới khoá khách, nhãn ở chỗ
   khác và trong câu hỏi để nguyên; tên cũ khác vẫn che; khách ĐANG DÙNG trùng nhãn vẫn che như trước.
C. Soát SQL: ba bảng bị từ chối ở FROM / JOIN / truy vấn con / CTE / UNION / `…` / hoa thường lẫn lộn / "…" / tiền
   tố CSDL / có chú thích…; doctype_allowed, get_schema không lộ; xem_mang không nhận hist; MariaDB thật qua tài
   khoản chỉ đọc bc_lsai_<crc32 tên DB> (tạo rồi XOÁ): select / run_select từ chối, bảng đang dùng vẫn đọc được (đột
   biến: bỏ tiền tố mới → tài khoản chỉ đọc đọc được bảng khách cũ — luật 4b không chặn phân hệ BC). Thiếu cột /
   thiếu bảng → mã giả y như khi chưa có số cũ, không lỗi.
D. Bộ gom số (bc.ai.collect) trên seed gộp seed_ui2 + bản ghi đang dùng của ls_fixture: đúng 26 lời gọi như trước
   (bảng viết tay, như test_ai_store), không lời nào truyền hist, không gọi API Lịch sử bán hàng; nạp số cũ (lần đầu
   tự bật ls_in_reports = 1) → gói số GIỐNG HỆT gói khi chưa có số cũ (cùng seed, cùng đồng hồ giả).
E. Đề bài đầu-cuối (dựng như test_ai_p2_e2e: lượt ngày người viết + phản biện, bản tin tuần / tháng, mô hình giả chép
   đề bài) khi năm khách cũ chưa nối mang tên nhãn CÓ THẬT trong đề bài (hai kênh, tỉnh, Customer Group, Item Group) và
   một khách cũ đã nối trùng tên kênh: gói số GIỐNG HỆT, mọi đề bài giống hệt lượt chưa có số cũ trừ mã giả dưới khoá
   đối tác — mà ở đây chỉ mã của nhãn chuỗi MT đổi số, khách đang dùng giữ mã (đột biến: không biết nhãn nào → bốn
   nhãn dài trong đề bài thành mã; "NPP", "Khác" còn nguyên nhờ luật tên một từ ngắn).

Mã kỳ vọng viết tay: khách đang dùng theo `name` tăng dần (điểm mã, như sắp ở Python), tên cũ chưa nối đánh số tiếp
theo chuỗi tăng dần — không lấy từ code đang thử. File thử ghi vào thư mục tạm, không vào repo. Không lượt nào ra mạng.

Chạy: BC_TEST_DB=bc_test_ls_ai python3 -B test_ls_ai.py
"""
import atexit
import contextlib
import copy
import datetime
import importlib
import inspect
import io
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import time
import unicodedata
import zlib

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_ai")

# ─── Chặn mạng: mọi socket không phải unix (MariaDB) và mọi lượt tra DNS ném lỗi ───────────────────────────────
CHAN: list = []
_noi_goc = socket.socket.connect


def _cam_noi(self, address, *a):
	if self.family != socket.AF_UNIX:
		CHAN.append(("connect", address))
		raise OSError(f"bộ thử: cấm ra mạng ({address})")
	return _noi_goc(self, address, *a)


def _cam_dns(host, *a, **k):
	CHAN.append(("dns", host))
	raise OSError(f"bộ thử: cấm tra DNS ({host})")


socket.socket.connect = _cam_noi
socket.getaddrinfo = _cam_dns

from seed import Check, bc_settings, drop_column, drop_doctype, insert, reset, single  # noqa: E402
from paths import DB, SOCK  # noqa: E402

import pymysql  # noqa: E402  (chỉ bộ thử: tạo / xoá tài khoản chỉ đọc bằng root)

import frappe  # noqa: E402  (giả)
import ls_fixture as F  # noqa: E402

from bc.ai import collect, qa, redact, sqlguard, sqlro  # noqa: E402
from bc.api import _common, _ls, _provinces, ls_nap  # noqa: E402

c = Check()
TODAY = datetime.date(2026, 10, 27)  # = đồng hồ giả của frappe (FAKE_TODAY)
BANG = ["BC Tet Date", "BC Sales History", "BC Sales History Customer", "BC Sales History Item", "Customer",
	"Customer Group", "Item", "Item Group", "Sales Invoice", "Supplier", "Version"]
FACT, KH, MH = "BC Sales History", "BC Sales History Customer", "BC Sales History Item"
BA_BANG = (FACT, KH, MH)
TMP = tempfile.mkdtemp(prefix="bc_ls_ai_")
atexit.register(shutil.rmtree, TMP, True)  # cả khi bộ thử dừng giữa chừng
# Cây Customer Group của test_ls_nap (chép tay): name, parent, lft, rgt
CAY_NHOM = [("All Customer Groups", None, 1, 20), ("Nhà phân phối", "All Customer Groups", 2, 5),
	("NPP", "Nhà phân phối", 3, 4), ("Siêu thị", "All Customer Groups", 6, 9), ("Co.op", "Siêu thị", 7, 8),
	("Du lịch", "All Customer Groups", 10, 11), ("Showroom", "All Customer Groups", 12, 15),
	("Showroom HN", "Showroom", 13, 14), ("Khách lẻ", "All Customer Groups", 16, 17)]
NHOM_HANG = ("Hàng Tết", "Hàng truyền thống", "Sản phẩm khác")
NCC = ("NCC-THU-01", "Nhà cung cấp thử 01")
# Tài khoản MariaDB riêng của bộ này, theo tên DB (chạy song song trên hai DB không giẫm nhau) — tạo rồi xoá
RO_U, RO_PW = f"bc_lsai_{zlib.crc32(DB.encode()):08x}", "Mk-lsai.RO#5vT"
TIEN_TO_MOI = "tabbc sales history"

# Mã của khách đang dùng = thứ tự Customer.name tăng dần theo điểm mã (viết tay): "KH-…" (H hoa) trước "Kh…";
# "Khách mới" trước "Khách thử"; "001" < "003" < "Lân"; "Showroom" trước "Siêu" (h < i).
MA_SONG = {"KH-THU-0101": 1, "KH-THU-0602": 2, "Khách mới thử 2026": 3, "Khách thử 001": 4, "Khách thử 003": 5,
	"Khách thử Lân": 6, "Lữ hành thử 01": 7, "Lữ hành thử 02": 8, "Lữ hành thử 03": 9, "Lữ hành thử 05": 10,
	"NPP Thử Nghiệm A": 11, "NPP Thử Nghiệm B": 12, "NPP Thử Nghiệm C": 13, "NPP Thử Nghiệm D": 14,
	"NPP Thử Nghiệm F": 15, "NPP Thử Nghiệm G": 16, "Showroom thử 01": 17, "Showroom thử 02": 18,
	"Showroom thử 03": 19, "Siêu thị thử 02": 20, "Siêu thị thử 03": 21, "Siêu thị thử Tấm": 22}
# Tên cũ CHƯA nối → mã riêng, đánh số tiếp sau 22 khách theo chuỗi tăng dần (viết tay): "Lan" < "Đà…" (L < Đ);
# "SHOWROOM" < "Showroom" < "Siêu"; "04" < "Tam" < "Tâm" (a < â).
MA_CU = {"Khách thử Lan": 23, "Khách thử Đà Nẵng 01": 24, "Lữ hành thử 04": 25, "NPP Thử Nghiệm E": 26,
	"NPP Thử Nghiệm H": 27, "SHOWROOM  THỬ 02": 28, "Showroom thử 04": 29, "Siêu thị thử 04": 30,
	"Siêu thị thử Tam": 31, "Siêu thị thử Tâm": 32}
# Chưa nối (trùng khoá với "SHOWROOM  THỬ 02") nhưng BẰNG ĐÚNG tên một khách đang dùng: một chuỗi chỉ có một mã.
CU_TRUNG_SONG = {"Showroom thử 02": 18}
# Tên cũ lưu HAI dấu cách: dạng gõ một dấu cách là bí danh của cùng mã (B HOA đã nối, SHOWROOM chưa nối).
MA_GOP = {"NPP THỬ NGHIỆM B": 12, "SHOWROOM THỬ 02": 28}
# 26 lời gọi của bộ gom số, hôm nay 27/10/2026 — chép tay bảng của test_ai_store (module, method, tham số ngoài refresh)
GOI = [
	("kd", "get_summary", {}), ("kd", "get_channels", {}), ("kd", "get_item_groups", {}),
	("kd", "get_top_customers", {}), ("kd", "get_daily", {"year": 2026, "month": 10}), ("kd", "get_monthly", {}),
	("tet", "get_npp_growth", {}), ("tet", "get_items", {}), ("kd", "get_provinces", {}),
	("kd", "get_top_products", {"group": "all"}), ("sx_hop", "get_overview", {}), ("sx_hop", "get_compare", {}),
	("sx", "get_items", {}), ("sx", "get_daily_summary", {"year": 2026, "month": 10}), ("kho_ton", "get_overview", {}),
	("kho_ton", "get_trend", {}), ("kho_han", "get_overview", {}), ("kho_kk", "get_overview", {}),
	("kho_nhap", "get_overview", {}), ("vc", "get_overview", {}), ("vc", "get_overview", {"thang": "2026-09"}),
	("cn", "get_receivables", {}), ("cn", "get_payables", {}), ("ns", "get_overview", {}), ("attp", "get_overview", {}),
	("attp", "get_report", {}),
]
MONG_GOI = [(m, f, (), {"refresh": 1, **kw}) for m, f, kw in GOI]
BAN_HANG = {"tong-quan", "ngay", "thang", "tet", "tinh-thanh", "san-pham"}  # mảng đọc số bán — chỗ số cũ sẽ ghép vào


# ─── Tiện ích ────────────────────────────────────────────────────────────────
def eq(label, got, want):
	c(label, got == want, f"\n      được: {got!r}\n      cần : {want!r}")


def ma(n: int) -> str:
	return f"KH#{n:04d}"


def the_gioi(*them):
	"""DB mới: BC Settings + bản ghi đang dùng của ls_fixture (như test_ls_nap) + một NCC; ba bảng số cũ có, rỗng.
	them: DocType dựng thêm ngoài BANG (Territory mặc định KHÔNG có bảng — nhãn đọc mềm)."""
	reset(only=[*BANG, *them])
	bc_settings()
	for n, p, l, r in CAY_NHOM:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=l, rgt=r,
			is_group=int(r - l > 1))
	for k in F.SONG_KHACH:
		insert("Customer", **k)
	for g in NHOM_HANG:
		insert("Item Group", name=g, item_group_name=g)
	for h in F.SONG_HANG:
		insert("Item", item_code=h["name"], **h)
	insert("Supplier", name=NCC[0], supplier_name=NCC[1])
	frappe.cache().store.clear()


def nap(raw=None, ten="bang_cu_thu.html") -> dict:
	"""Nạp file thử như bench execute (ls_nap.load_file, mốc 2026-04) — lần đầu thì tự bật trong báo cáo."""
	return ls_nap.load_file(F.ghi_html(DL["raw"] if raw is None else raw, TMP, ten=ten), cutover="2026-04")


def anh(m) -> tuple:
	return dict(m._ma), dict(m._ten)


def mong_goc() -> tuple:
	"""(_ma, _ten) kỳ vọng khi CHƯA có số cũ: mỗi khách đang dùng một mã (name và customer_name), một NCC."""
	m_, t_ = {}, {}
	for k in F.SONG_KHACH:
		code = ma(MA_SONG[k["name"]])
		m_[k["name"]] = m_[k["customer_name"]] = code
		t_[code] = k["customer_name"]
	m_[NCC[0]] = m_[NCC[1]] = "NCC#0001"
	t_["NCC#0001"] = NCC[1]
	return m_, t_


def mong_cu(ten: str) -> str:
	"""Mã kỳ vọng của một tên cũ: đã nối → mã khách đang dùng; chưa nối → mã riêng (hoặc mã của tên trùng)."""
	song = F.KHOP_KHACH[ten]
	if song is not None:
		return ma(MA_SONG[song])
	return ma(MA_CU[ten] if ten in MA_CU else CU_TRUNG_SONG[ten])


def mong_sau_nap() -> tuple:
	m_, t_ = mong_goc()
	for ten in F.KHOP_KHACH:
		m_[ten] = mong_cu(ten)
	for ten, n in MA_GOP.items():
		m_[ten] = ma(n)
	for ten, n in MA_CU.items():
		t_[ma(n)] = ten
	return m_, t_


@contextlib.contextmanager
def khach_cu(doi=None, noi=None):
	"""Biến thể của bảng khách cũ, bằng SQL: doi {tên cũ: tên mới}, noi {tên cũ: khách nối tới}; ra khỏi khối thì trả
	nguyên. So tên ở Python trên chuỗi đúng — SQL chỉ so khoá chính."""
	goc = {r[1]: (r[0], r[2]) for r in frappe.db.sql(f"SELECT name, customer_name, customer FROM `tab{KH}`")}
	lenh = f"UPDATE `tab{KH}` SET customer_name = %s, customer = %s WHERE name = %s"
	dung = {ten: goc[ten] for ten in {**(doi or {}), **(noi or {})}}
	for ten, (dong, noi_toi) in dung.items():
		frappe.db.sql(lenh, ((doi or {}).get(ten, ten), (noi or {}).get(ten, noi_toi), dong))
	try:
		yield
	finally:
		for ten, (dong, noi_toi) in dung.items():
			frappe.db.sql(lenh, (ten, noi_toi, dong))


@contextlib.contextmanager
def nguon_cu():
	"""Đột biến: redact như TRƯỚC phần này (NGUON không có nguồn BC Sales History Customer)."""
	goc = redact.NGUON
	redact.NGUON = tuple((d, cot, tt, tuple(n for n in ng if n[0] != KH)) for d, cot, tt, ng in goc)
	try:
		yield
	finally:
		redact.NGUON = goc


@contextlib.contextmanager
def tien_to_cu():
	"""Đột biến: sqlguard như TRƯỚC phần này (không có tiền tố "tabbc sales history")."""
	goc = sqlguard.TIEN_TO_CAM
	sqlguard.TIEN_TO_CAM = tuple(p for p in goc if p != TIEN_TO_MOI)
	try:
		yield
	finally:
		sqlguard.TIEN_TO_CAM = goc


def ghi_loi_sql(viec) -> tuple:
	"""(viec(), [lỗi của mọi câu SQL hỏng trong lúc chạy — kể cả lỗi mà nơi gọi nuốt đi])."""
	goc, loi = frappe.db.sql, []

	def sql(*a, **kw):
		try:
			return goc(*a, **kw)
		except Exception as e:
			loi.append(f"{type(e).__name__}: {e}")
			raise

	frappe.db.sql = sql
	try:
		return viec(), loi
	finally:
		del frappe.db.sql          # bỏ thuộc tính của đối tượng: về lại phương thức của lớp


def gap(s: str) -> str:
	"""Dạng so nhãn, viết lại ở bộ thử: thường, bỏ dấu, đ → d, gộp khoảng trắng."""
	t = unicodedata.normalize("NFD", s.lower())
	return " ".join("".join(ch for ch in t if not unicodedata.combining(ch)).replace("đ", "d").split())


def toan_kho(s: str) -> str:
	"""Chữ ASCII → chữ toàn khổ (NFKD đưa về ASCII)."""
	return "".join(chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch for ch in s)


def js(x) -> str:
	return json.dumps(x, sort_keys=True, ensure_ascii=False, default=str)


def rsql(q, args=None):
	con = pymysql.connect(user="root", unix_socket=SOCK, charset="utf8mb4", autocommit=True)
	try:
		cur = con.cursor()
		cur.execute(q, args)
		return cur.fetchall()
	finally:
		con.close()


# ═══ A. Tĩnh ════════════════════════════════════════════════════════════════
print("A. Tĩnh: nguồn chép tên mới của redact, tiền tố cấm mới của sqlguard, collect không nhắc hist")
kh_nguon = next((x for x in redact.NGUON if x[0] == "Customer"), None)
eq("NGUON / Customer: Sales Invoice (bản đã duyệt) rồi BC Sales History Customer (customer, customer_name, mọi bản)",
	kh_nguon and (kh_nguon[1], kh_nguon[2], list(kh_nguon[3])), ("customer_name", "KH", [
		("Sales Invoice", "customer", "customer_name", True), (KH, "customer", "customer_name", False)]))
eq("NGUON / Supplier: không đổi", next((x for x in redact.NGUON if x[0] == "Supplier"), None),
	("Supplier", "supplier_name", "NCC", (("Purchase Invoice", "supplier", "supplier_name", True),
		("SX Nhat Ky Cat", "ncc_cat", "ten_ncc", False), ("SX Danh Gia NCC", "supplier", "ten_ncc", False))))
eq("HE_THONG_CU = {BC Sales History Customer} (chỉ nguồn này theo luật liên kết treo / tên trùng nhãn)",
	set(redact.HE_THONG_CU), {KH})
eq("nhãn kênh chép trong redact = bc.api._common.CHANNEL_LABELS (khoá và nhãn), so như lượt khớp lỏng nhất",
	{gap(x) for x in redact.NHAN_KENH}, {gap(x) for kv in _common.CHANNEL_LABELS.items() for x in kv})
eq("tên tỉnh chép trong redact = bc.api._provinces (cũ, mới, cách viết đời thường, dạng tra)",
	{gap(x) for x in redact.NHAN_TINH}, {gap(x) for x in (*_provinces.OLD_TO_NEW, *_provinces.OLD_TO_NEW.values(),
		*_provinces.ALIASES, *_provinces.CANON)})
eq("nhãn đọc từ site: tên Customer Group, Territory, Item Group", redact.NHAN_BANG,
	("Customer Group", "Territory", "Item Group"))
eq("TIEN_TO_CAM: các tiền tố cũ + 'tabbc sales history' (chữ thường)", set(sqlguard.TIEN_TO_CAM),
	{"taboauth", "tabsalary", "tabpayroll", "tabemployee ", "tabsx phieu luong", "tabwebhook", "tabcommunication",
		"tabdata import", TIEN_TO_MOI})
with open(collect.__file__, encoding="utf-8") as f:
	c("bc/ai/collect.py không nhắc hist (bộ gom số không bao giờ truyền hist)", not re.search(r"\bhist\b", f.read()))

# ═══ B. Mã giả ══════════════════════════════════════════════════════════════
print("\nB. Mã giả: tên khách cũ là tên đã biết, thay đúng như tên khách đang dùng")
DL = F.du_lieu()
CU = [k["name"] for k in DL["customers"]]
c("(tiền đề) 30 tên cũ khác nhau = khoá của KHOP_KHACH; 19 đã nối, 11 chưa nối", len(CU) == len(set(CU)) == 30
	and set(CU) == set(F.KHOP_KHACH) and sum(v is not None for v in F.KHOP_KHACH.values()) == 19)
c("(tiền đề) bảng mã viết tay đủ: 22 khách đang dùng, 10 + 1 tên chưa nối",
	set(MA_SONG) == {k["name"] for k in F.SONG_KHACH}
	and set(MA_CU) | set(CU_TRUNG_SONG) == {t for t, v in F.KHOP_KHACH.items() if v is None})
the_gioi()
M0 = mong_goc()
eq("chưa nạp (ba bảng có, rỗng): mã giả = bảng viết tay (22 khách, 1 NCC) — y như trước phần này",
	anh(redact.build()), M0)
with nguon_cu():
	M_CU = anh(redact.build())
eq("(đối chứng) NGUON như trước phần này, cùng DB: cũng ra đúng bảng ấy", M_CU, M0)

kq = nap()
single("BC Settings", ls_in_reports=0)
c("nạp file thử: 3249 dòng, 30 khách cũ; số cũ đang TẮT trong báo cáo (tên cũ vẫn phải che)", kq["rows"] == 3249
	and kq["customers"] == 30 and _ls.available() and not _ls.in_reports(), kq)
dong = frappe.db.sql(f"SELECT customer_name, customer FROM `tab{KH}`")
eq("(tiền đề) bảng khách cũ: 30 dòng, tên lưu nguyên chữ (NFD, HOA hai dấu cách), liên kết như KHOP_KHACH",
	(len(dong), {r[0]: r[1] or None for r in dong}), (30, F.KHOP_KHACH))
with nguon_cu():
	m_truoc = redact.build()
eq("(đối chứng) NGUON như trước phần này, trên DB đã nạp: bỏ qua số cũ — mã giả y như khi chưa có số cũ",
	anh(m_truoc), M0)
n0 = len(frappe.db.queries)
m1 = redact.build()
cau_moi = frappe.db.queries[n0:]
eq("sau nạp: mã giả = bảng viết tay — 22 khách GIỮ mã, 3 bí danh mới (B HOA, C không dấu, NFD), KH#0023…KH#0032 cho 10 "
	"tên chưa nối, 2 bí danh gộp dấu cách (B HOA, SHOWROOM)", anh(m1), mong_sau_nap())
c("build chỉ chạy SELECT", all(str(q).lstrip().upper().startswith("SELECT") for q in cau_moi),
	[q for q in cau_moi if not str(q).lstrip().upper().startswith("SELECT")])
eq("không câu SQL nào hỏng, dù site không có bảng Territory (nhãn đọc mềm)",
	(ghi_loi_sql(redact.build)[1], frappe.db.table_exists("Territory")), ([], False))
doc_kh = [str(q) for q in cau_moi if f"`tab{KH}`" in str(q)]
c("bảng khách cũ đọc bằng MỘT câu", len(doc_kh) == 1, doc_kh)
doc = redact._ten_chep(KH, "customer", "customer_name", False)
c("… ra đúng 30 cặp (liên kết, tên) như đọc từng dòng, chuỗi là str: bỏ trùng trong SQL không gộp tên chỉ khác dấu / "
	"hoa thường", len(doc) == 30 and set(doc) == {(v, k) for k, v in F.KHOP_KHACH.items()}
	and {type(x) for cap in doc for x in cap} == {str, type(None)}, doc)
c("… không đọc hai bảng số còn lại", not any(f"`tab{b}`" in str(q) for q in cau_moi for b in (FACT, MH)))
CAP = {"Siêu thị thử Tam", "Siêu thị thử Tâm"}
goc_dc = redact.DUNG_CHUOI
redact.DUNG_CHUOI = "`{}`"
try:
	m_dt = redact.build()
finally:
	redact.DUNG_CHUOI = goc_dc
c("(đột biến) SELECT DISTINCT theo collation mặc định: gộp cặp Tam / Tâm → mất đúng một tên — lý do có DUNG_CHUOI",
	len(CAP & set(m_dt._ma)) == 1, sorted(CAP & set(m_dt._ma)))

print("  — chữ tự do, gói số")
sai = []
for ten in CU:
	m1.begin()
	ra = m1.mask_text(f"Doanh số của {ten} năm 2024")
	if ra != f"Doanh số của {mong_cu(ten)} năm 2024":
		sai.append((ten, ra))
c("chữ tự do: cả 30 tên cũ → đúng mã (đã nối → mã khách đang dùng, chưa nối → mã riêng; tên NFD cũng vậy)",
	not sai, sai)
lot = sorted(t for t in MA_CU if m_truoc.mask_text(f"Doanh số của {t}") == f"Doanh số của {t}")
eq("(đối chứng) NGUON như trước phần này: 10 tên cũ chưa nối lọt nguyên văn — đúng chỗ phần này bịt", lot,
	sorted(MA_CU))
CHU = ("Tháng 3/2024: Siêu thị thử Tam 12 triệu, Siêu thị thử Tâm 9 triệu, Siêu thị thử Tấm 3 triệu; Khách thử Lan và "
	"Khách thử Lân; SHOWROOM  THỬ 02 khác Showroom thử 02.")
eq("cặp chỉ khác dấu / hoa thường / dấu cách: mỗi tên một mã (Tam ≠ Tâm ≠ Tấm, Lan ≠ Lân, SHOWROOM  THỬ 02 ≠ "
	"Showroom thử 02)", m1.mask_text(CHU), "Tháng 3/2024: KH#0031 12 triệu, KH#0032 9 triệu, KH#0022 3 triệu; KH#0023 "
	"và KH#0006; KH#0028 khác KH#0018.")
eq("… cùng câu ở chế độ ngặt: y vậy", m1.mask_text(CHU, tat_ca=True), m1.mask_text(CHU))
eq("… trong câu hỏi: cặp khác dấu vẫn mỗi tên một mã; hai tên chỉ khác hoa / thường thì hiểu là khách ĐANG DÙNG (KH#0018)",
	qa._che(CHU, m1, qa.Nguoi()), m1.mask_text(CHU).replace("KH#0028", "KH#0018"))
GOI_SO = {
	"tong-quan": {"top_customers": {"rows": [
		{"customer": "Siêu thị thử Tam", "net": 1_200_000},
		{"customer_id": "ls:7", "customer_name": "Khách thử Lan", "net": 5},
		{"customer": "NPP THỬ NGHIỆM  B", "net": 3}]}},
	"lich": {"ghi_chu": "So với Siêu thị thử Tâm và NPP Thử Nghiệm E", "ten": "Khách thử Đà Nẵng 01",
		"ds": ["Lữ hành thử 04", "SHOWROOM  THỬ 02", F.TEN_NFD], "so": 12},
}
MONG_GOI_SO = {
	"tong-quan": {"top_customers": {"rows": [
		{"customer": "KH#0031", "net": 1_200_000},
		{"customer_id": "KH#0023", "customer_name": "KH#0023", "net": 5},
		{"customer": "KH#0012", "net": 3}]}},
	"lich": {"ghi_chu": "So với KH#0032 và KH#0026", "ten": "KH#0024", "ds": ["KH#0025", "KH#0028", "KH#0008"],
		"so": 12},
}
ban_sao = copy.deepcopy(GOI_SO)
mg = redact.build()
eq("gói số: tên cũ dưới khoá đối tác, dưới khoá thường, trong chữ tự do, tên NFD → đúng mã (mã cùng dòng cho ls:…)",
	mg.mask(GOI_SO), MONG_GOI_SO)
c("… mask không đổi gói gốc", GOI_SO == ban_sao)
lo = js(redact.build().mask({"lich": GOI_SO["lich"]}))
c("(đối chứng) NGUON như trước: tên cũ dưới khoá thường / trong chữ tự do lọt; NGUON mới: không lọt",
	all(t in js(m_truoc.mask({"lich": GOI_SO["lich"]})) for t in ("Siêu thị thử Tâm", "Khách thử Đà Nẵng 01"))
	and not any(t in lo for t in ("Siêu thị thử Tâm", "Khách thử Đà Nẵng 01")))

print("  — câu hỏi, câu trả lời, kết quả công cụ")
NG = qa.Nguoi()
eq("câu hỏi gõ thường / HOA: tên cũ → mã của ĐÚNG tên đó (không lẫn với cặp khác dấu)",
	qa._che("So sánh khách thử lan với SIÊU THỊ THỬ TAM, siêu thị thử tâm và ShowRoom Thử 04 năm 2024?", m1, NG),
	"So sánh KH#0023 với KH#0031, KH#0032 và KH#0029 năm 2024?")
eq("câu hỏi gõ không dấu (tên chỉ có một dạng không dấu): đúng mã",
	qa._che("khach thu da nang 01, lu hanh thu 04 va npp thu nghiem e", m1, NG), "KH#0024, KH#0025 va KH#0026")
for go in ("khach thu lan", "sieu thi thu tam", "Sieu Thi Thu Tam"):
	ra = qa._che(f"Doanh số {go} năm 2024", m1, NG)
	c(f"không dấu, cùng dạng với tên khác ({go!r}) → vẫn thành một mã KH (che thừa, không lọt)",
		re.fullmatch(r"Doanh số KH#\d{4} năm 2024", ra) is not None, ra)
eq("câu hỏi gõ NFD → NFC rồi che", qa._che(unicodedata.normalize("NFD", "Doanh số Siêu thị thử Tâm"), m1, NG),
	"Doanh số KH#0032")
msgs = qa._messages("Còn tháng 4?", [{"q": "Siêu thị thử Tam bán bao nhiêu?",
	"a": "Siêu thị thử Tam 12 triệu, hơn Khách thử Đà Nẵng 01."}], m1, NG)
eq("câu trả lời cũ gửi lại trong lịch sử hỏi đáp: tên cũ → mã", [x["content"] for x in msgs],
	["KH#0031 bán bao nhiêu?", "KH#0031 12 triệu, hơn KH#0024.", "Còn tháng 4?"])
m1.begin()
che = m1.mask_text("Siêu thị thử Tâm giảm, NPP THỬ NGHIỆM  B tăng")
eq("hoàn nguyên lời mô hình: mã riêng → đúng tên cũ; tên cũ đã nối → tên khách đang dùng",
	(che, m1.unmask(che)), ("KH#0032 giảm, KH#0012 tăng", "Siêu thị thử Tâm giảm, NPP Thử Nghiệm B tăng"))
obj, text = qa.gon({"rows": [{"ten_cu": "Siêu thị thử Tâm", "ghi_chu": "gộp với Khách thử Lan"}],
	"khach": "Lữ hành thử 04"}, m1)
eq("kết quả xem_mang (qa.gon): tên cũ ở khoá thường / chữ tự do → mã",
	obj, {"rows": [{"ten_cu": "KH#0032", "ghi_chu": "gộp với KH#0023"}], "khach": "KH#0025"})
obj, text = qa.gon_sql({"columns": ["customer_name", "ghi_chu"], "rows": [
	["Siêu thị thử Tâm", "mua cùng siêu thị thử tam"], ["SHOWROOM  THỬ 02", "Showroom thử 02"],
	[F.TEN_NFD, "Khách thử Đà Nẵng 01"]], "cut": False}, m1, NG)
eq("kết quả run_select (qa.gon_sql): ô chứa tên cũ → mã (cả gõ thường, cả NFD; chỉ khác hoa / thường với khách đang "
	"dùng → khách đang dùng)", obj["rows"],
	[["KH#0032", "mua cùng KH#0031"], ["KH#0018", "KH#0018"], ["KH#0008", "KH#0024"]])
c("… chuỗi JSON gửi mô hình không còn tên cũ nào", not [t for t in CU if t in text or
	unicodedata.normalize("NFC", t) in text], text)

print("  — ổn định, nối tay, liên kết treo")
MONG_1 = mong_sau_nap()
eq("lượt build thứ hai: cùng mã", anh(redact.build()), MONG_1)
kq = nap()
eq("nạp lại cùng file: cùng mã", (kq["rows"], anh(redact.build())), (3249, MONG_1))
dao = list(reversed(DL["customers"]))
raw_dao = F.ma_hoa(DL["rows"], DL["months"], dao, DL["items"], DL["grps"], DL["tinhs"], DL["nhoms"])
kq = nap(raw_dao, ten="bang_cu_dao.html")
eq("nạp file khác (khách xếp ngược trong file → thứ tự / tên dòng khác): cùng mã", (kq["rows"], anh(redact.build())),
	(3249, MONG_1))
TREO = "KH-DA-XOA-01"          # khách đã bị xoá: không còn bản ghi nào tên này
with khach_cu(noi={"Khách thử Lan": "Khách thử 003", "Siêu thị thử 04": TREO, "Showroom thử 04": TREO}):
	mt = redact.build()
	# Khách tạo SAU khi xoá, tên gần giống mã treo: collation của MariaDB coi là bằng nhau.
	insert("Customer", name="KH-Dà-Xoá-01", customer_name="Khách gần giống thử", customer_group="NPP")
	giong = [r[0] for r in frappe.db.sql("SELECT name FROM `tabCustomer` WHERE name = %s", (TREO,))]
	mt2 = redact.build()
	frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = %s", ("KH-Dà-Xoá-01",))
# Viết tay: "Lan" nối tay vào "Khách thử 003" (KH#0005). Hai tên treo là tên CHƯA nối: đánh số chung với bảy tên chưa
# nối còn lại theo chuỗi tăng dần (KH#0023…KH#0031); mã treo không phải tên của ai nên không có mã.
MONG_TAY = {"Khách thử Lan": "KH#0005", TREO: None, "Khách thử Đà Nẵng 01": "KH#0023", "Lữ hành thử 04": "KH#0024",
	"NPP Thử Nghiệm E": "KH#0025", "NPP Thử Nghiệm H": "KH#0026", "SHOWROOM  THỬ 02": "KH#0027",
	"Showroom thử 04": "KH#0028", "Siêu thị thử 04": "KH#0029", "Siêu thị thử Tam": "KH#0030",
	"Siêu thị thử Tâm": "KH#0031"}
eq("nối tay → mã của khách được nối; liên kết treo = chưa nối: hai tên cùng treo vào một khách đã xoá là HAI mã, đánh "
	"số chung với các tên chưa nối theo chuỗi tăng dần", {k: mt._ma.get(k) for k in MONG_TAY}, MONG_TAY)
eq("… 22 khách đang dùng giữ mã và tên hiển thị; hết mã ở KH#0031",
	({k["name"]: mt._ma.get(k["name"]) for k in F.SONG_KHACH}, mt._ten.get("KH#0005"), "KH#0032" in mt._ten),
	({k: ma(n) for k, n in MA_SONG.items()}, "Khách thử 003", False))
mt.begin()
che = mt.mask_text("Showroom thử 04 giảm, Siêu thị thử 04 tăng")
eq("… hoàn nguyên lời mô hình: mỗi mã ra ĐÚNG tên cũ của nó, không ra tên khách khác", (che, mt.unmask(che)),
	("KH#0028 giảm, KH#0029 tăng", "Showroom thử 04 giảm, Siêu thị thử 04 tăng"))
# Cùng một tên cũ có cả dòng chưa nối lẫn dòng đã nối: đã nối thắng, không thêm mã riêng.
dong_them = insert(KH, customer_name="Siêu thị thử 04", customer="Khách thử 003")
mh = redact.build()
frappe.db.sql(f"DELETE FROM `tab{KH}` WHERE name = %s", (dong_them,))
eq("một tên cũ vừa có dòng chưa nối vừa có dòng đã nối: về mã khách được nối, không có mã riêng",
	(mh._ma.get("Siêu thị thử 04"), [k for k, v in mh._ten.items() if v == "Siêu thị thử 04"]), ("KH#0005", []))
eq("(tiền đề) khách mới 'KH-Dà-Xoá-01' BẰNG mã treo theo collation của MariaDB", giong, ["KH-Dà-Xoá-01"])
# "KH-D…" đứng đầu → khách mới là KH#0001, mọi mã khác lùi một.
eq("… nhưng không giành được hai tên treo: vẫn hai mã riêng (KH#0029, KH#0030), không phải mã của khách mới (KH#0001)",
	[mt2._ma.get(k) for k in ("KH-Dà-Xoá-01", "Khách gần giống thử", "Showroom thử 04", "Siêu thị thử 04")],
	["KH#0001", "KH#0001", "KH#0029", "KH#0030"])

print("  — tên lưu hai dấu cách / NBSP, người dùng gõ một dấu cách")
HAI_CACH = {"Siêu thị thử 04": "Siêu thị  thử 04", "Lữ hành thử 04": "Lữ hành\u00a0thử 04",
	"Showroom thử 04": "Showroom  thử 01"}
DANG_DUNG = "Đại lý  thử 09"       # khách đang dùng cũng lưu hai dấu cách (mã và tên)
insert("Customer", name=DANG_DUNG, customer_name=DANG_DUNG, customer_group="NPP")
with khach_cu(HAI_CACH):
	mc = redact.build()
frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = %s", (DANG_DUNG,))
# Viết tay: "Đại lý…" (Đ sau S) là khách thứ 23; mười tên chưa nối KH#0024…KH#0033 theo chuỗi tăng dần.
eq("đánh số không đổi vì bí danh: 23 khách, 10 tên chưa nối theo chuỗi tăng dần, tên hiển thị nguyên như lưu",
	{k: v for k, v in mc._ten.items() if k > "KH#0022"}, {"KH#0023": DANG_DUNG, "KH#0024": "Khách thử Lan",
		"KH#0025": "Khách thử Đà Nẵng 01", "KH#0026": "Lữ hành\u00a0thử 04", "KH#0027": "NPP Thử Nghiệm E",
		"KH#0028": "NPP Thử Nghiệm H", "KH#0029": "SHOWROOM  THỬ 02", "KH#0030": "Showroom  thử 01",
		"KH#0031": "Siêu thị  thử 04", "KH#0032": "Siêu thị thử Tam", "KH#0033": "Siêu thị thử Tâm", "NCC#0001": NCC[1]})
eq("câu hỏi gõ một dấu cách (đúng dấu, HOA, không dấu): tên cũ lưu hai dấu cách / NBSP và khách đang dùng lưu hai dấu "
	"cách → đúng mã", qa._che("Siêu thị thử 04, LỮ HÀNH THỬ 04, đại lý thử 09; sieu thi thu 04, dai ly thu 09", mc, NG),
	"KH#0031, KH#0026, KH#0023; KH#0031, KH#0023")
eq("… gõ nguyên như lưu cũng vậy", qa._che("Siêu thị  thử 04, Lữ hành\u00a0thử 04, Đại lý  thử 09", mc, NG),
	"KH#0031, KH#0026, KH#0023")
obj, _t = qa.gon_sql({"columns": ["ten", "ghi_chu"], "rows": [["Siêu thị thử 04", "mua cùng Lữ hành thử 04"],
	["Đại lý thử 09", "Siêu thị  thử 04"]], "cut": False}, mc, NG)
eq("… ô kết quả run_select", obj["rows"], [["KH#0031", "mua cùng KH#0026"], ["KH#0023", "KH#0031"]])
eq("… gói số: nguyên chuỗi và giữa câu, khoá thường", mc.mask({"ten": "Siêu thị thử 04",
	"nhac": "So với Lữ hành thử 04 và Đại lý thử 09"}), {"ten": "KH#0031", "nhac": "So với KH#0026 và KH#0023"})
eq("tên đúng nguyên văn của khách khác thắng bí danh gộp dấu cách: 'Showroom thử 01' vẫn là khách đang dùng KH#0017, "
	"'Showroom  thử 01' (tên cũ) là KH#0030", mc.mask_text("Showroom thử 01 / Showroom  thử 01"), "KH#0017 / KH#0030")

print("  — dấu cách cuối, thiếu cột tên")
for nhan, duoi in (("dấu cách", " "), ("NBSP", "\u00a0")):
	with khach_cu({"Showroom thử 02": "Showroom thử 02" + duoi}):
		eq(f"tên cũ chưa nối có {nhan} cuối, bỏ đi thì BẰNG tên khách đang dùng: không thêm mã, mọi mã như cũ",
			anh(redact.build()), MONG_1)

print("  — tên cũ trùng nhãn báo cáo")
VUNG = "Vùng thử Tây Bắc"
NHAN_THU = {"Siêu thị thử 04": "Du lịch", "Showroom thử 04": "Khác", "Lữ hành thử 04": "Hải Phòng",
	"NPP Thử Nghiệm E": "Khách lẻ", "NPP Thử Nghiệm H": "Hàng Tết", "Siêu thị thử Tam": VUNG}
# Viết tay — chuỗi tăng dần: "Hàng" < "Hải" (à < ả), "Khác" < "Khách…", "SHOWROOM" < "Siêu" < "Vùng".
MA_NHAN = {"Du lịch": 23, "Hàng Tết": 24, "Hải Phòng": 25, "Khác": 26, "Khách lẻ": 27, "Khách thử Lan": 28,
	"Khách thử Đà Nẵng 01": 29, "SHOWROOM  THỬ 02": 30, "Siêu thị thử Tâm": 31, VUNG: 32}
NGUON_NHAN = {"Du lịch": "kênh bán", "Khác": "kênh bán", "Hải Phòng": "tỉnh", "Khách lẻ": "Customer Group",
	"Hàng Tết": "Item Group", VUNG: "Territory"}
KHOA_KHACH = ("customer", "customer_name", "customer_id", "khach", "khach_hang", "chain")   # = PARTY_KEYS, chép tay
the_gioi("Territory")
nap()
insert("Territory", name=VUNG, territory_name=VUNG)
n0 = len(frappe.db.queries)
with khach_cu(NHAN_THU):
	mn = redact.build()
doc_nhan = [b for b in redact.NHAN_BANG if any(f"`tab{b}`" in str(q) for q in frappe.db.queries[n0:])]
eq("đánh số như mọi tên chưa nối: tên trùng nhãn cũng có mã riêng, tên hiển thị của mình",
	{k: v for k, v in mn._ten.items() if k > "KH#0022"},
	{**{ma(n): t for t, n in MA_NHAN.items()}, "NCC#0001": NCC[1]})
eq("dưới MỌI khoá khách: nguyên chuỗi → mã của khách cũ ấy", {(k, t): mn.mask({k: t})[k] for k in KHOA_KHACH
	for t in NGUON_NHAN}, {(k, t): ma(MA_NHAN[t]) for k in KHOA_KHACH for t in NGUON_NHAN})
eq("… cả trong danh sách, và tên lạ cùng dòng → cùng mã", mn.mask({"khach": ["Du lịch", " Khác "], "ds": [
	{"customer": "Hải Phòng", "customer_name": "Tên lạ cùng dòng"}]}), {"khach": ["KH#0023", "KH#0026"], "ds": [
		{"customer": "KH#0025", "customer_name": "KH#0025"}]})
mn.begin()
eq("… hoàn nguyên ra đúng tên khách cũ", mn.unmask(" ".join(mn.mask({"khach": list(NGUON_NHAN)})["khach"])),
	" ".join(NGUON_NHAN))
sai = [(t, nguon, k, ra) for t, nguon in NGUON_NHAN.items() for k in ("label", "channel", "province", "customer_group",
	"item_group", "territory") for ra in (mn.mask({k: t})[k],) if ra != t]
eq("ở khoá khác của gói số: nhãn giữ nguyên (kênh, tỉnh, Customer Group, Item Group, Territory)", sai, [])
CAU_NHAN = [f"{x} tăng, hơn {x}" for t in NGUON_NHAN for x in (t, t.upper(), t.lower(), gap(t))]
eq("chữ tự do ở cả ba chế độ (gói số, ngặt, câu hỏi gõ mọi kiểu HOA / thường / không dấu): nhãn giữ nguyên",
	[(x, ra) for x in [*CAU_NHAN, *NGUON_NHAN] for ra in (mn.mask_text(x), mn.mask_text(x, tat_ca=True),
		qa._che(x, mn, NG)) if ra != x], [])
eq("tên cũ KHÔNG trùng nhãn trong cùng câu vẫn che như trước", qa._che("Kênh Du lịch ở Hải Phòng: Khách thử Đà Nẵng 01 "
	"và siêu thị thử tâm mua Hàng Tết, nhóm Khách lẻ, " + VUNG, mn, NG), "Kênh Du lịch ở Hải Phòng: KH#0029 và KH#0031 "
	"mua Hàng Tết, nhóm Khách lẻ, " + VUNG)
ra = mn.mask({"supplier": "Khác"})["supplier"]
c("dưới khoá NCC: không phải mã khách cũ mà mã NCC mới (như khi chưa có số cũ)", ra == "NCC#0002", ra)
eq("nhãn đọc đủ ba bảng của site khi có tên chỉ có ở hệ thống cũ", doc_nhan,
	["Customer Group", "Territory", "Item Group"])

# So nhãn như lượt khớp lỏng nhất: tên cũ HOA / không dấu / hai dấu cách / NFD của nhãn cũng không che nhãn gõ thường.
BIEN_THE = {"Siêu thị thử 04": "DU LỊCH", "Lữ hành thử 04": "hai phong", "NPP Thử Nghiệm E": "Khách  lẻ",
	"NPP Thử Nghiệm H": unicodedata.normalize("NFD", "Hàng Tết"), "Khách thử Đà Nẵng 01": "Da  Nang"}
with khach_cu(BIEN_THE):
	mb = redact.build()
CAU = "Kênh Du lịch, du lịch, DU LỊCH; Hải Phòng, hai phong; Khách lẻ, khach le; Hàng Tết, hang tet; Đà Nẵng, da nang"
eq("tên cũ là biến thể HOA / không dấu / hai dấu cách / NFD của nhãn: câu hỏi nhắc nhãn vẫn nguyên",
	qa._che(CAU, mb, NG), CAU)
eq("… mà dưới khoá khách vẫn thành mã, cả dạng gõ một dấu cách; hoàn nguyên ra tên như lưu",
	([mb._ten.get(mb.mask({"customer": t})["customer"]) for t in BIEN_THE.values()],
		[mb._ten.get(mb.mask({"customer": t})["customer"]) for t in ("Khách lẻ", "Da Nang")]),
	(list(BIEN_THE.values()), ["Khách  lẻ", "Da  Nang"]))

# Tên cũ ĐÃ NỐI cũng vậy khi chuỗi ấy chỉ có ở hệ thống cũ: bí danh của khách đang dùng, chỉ dưới khoá khách.
with khach_cu({"Khách thử 001": "Du lịch"}):
	ml = redact.build()
eq("tên cũ đã nối trùng nhãn: dưới khoá khách → mã khách đang dùng (KH#0004); nhãn ở chỗ khác và câu hỏi giữ nguyên",
	(ml.mask({"customer": "Du lịch", "channel": "Du lịch"}), qa._che("Kênh du lịch", ml, NG)),
	({"customer": "KH#0004", "channel": "Du lịch"}, "Kênh du lịch"))

# Khách ĐANG DÙNG trùng nhãn: đúng như trước — che mọi nơi, có hay không có số cũ.
insert("Customer", name="Khách lẻ", customer_name="Khách lẻ", customer_group="Khách lẻ")
MAU = {"customer": "Khách lẻ", "customer_group": "Khách lẻ", "nhac": "Nhóm Khách lẻ tăng"}
with nguon_cu():
	m_kl0 = redact.build()
m_kl1 = redact.build()
with khach_cu({"Siêu thị thử 04": "Khách lẻ"}):      # và một khách cũ cùng tên: không phải tên chỉ có ở hệ thống cũ
	m_kl2 = redact.build()
with khach_cu({"Siêu thị thử 04": "Khách  lẻ"}):     # hoặc cùng tên nhưng ghi hai dấu cách: tên cũ riêng, trùng nhãn
	m_kl3 = redact.build()
frappe.db.sql("DELETE FROM `tabCustomer` WHERE name = %s", ("Khách lẻ",))
# Viết tay: "Khách lẻ" đứng ngay trước "Khách mới…" (l < m) → khách thứ ba.
KL = {"customer": "KH#0003", "customer_group": "KH#0003", "nhac": "Nhóm KH#0003 tăng"}
eq("khách ĐANG DÙNG trùng nhãn: che mọi nơi như trước (chưa có số cũ / có số cũ / có khách cũ cùng tên / có khách cũ "
	"cùng tên ghi hai dấu cách)", [(m.mask(MAU), qa._che("nhóm khách lẻ", m, NG)) for m in (m_kl0, m_kl1, m_kl2, m_kl3)],
	[(KL, "nhóm KH#0003")] * 4)
eq("… khách cũ ghi hai dấu cách ấy có mã riêng dưới khoá khách",
	m_kl3._ten.get(m_kl3.mask({"customer": "Khách  lẻ"})["customer"]), "Khách  lẻ")

# Tên CHÉP trên hoá đơn trùng nhãn cũng là tên hiện hành: khách cũ cùng tên không đổi được gì.
insert("Sales Invoice", customer="Khách thử 001", customer_name="Showroom", docstatus=1)
with nguon_cu():
	m_sr0 = redact.build()
with khach_cu({"Siêu thị thử 04": "Showroom"}):
	m_sr1 = redact.build()
frappe.db.sql("DELETE FROM `tabSales Invoice`")
eq("tên chép trên hoá đơn trùng nhãn (có hay không có khách cũ cùng tên): che mọi nơi như trước, không thêm mã",
	[(m.mask({"customer": "Showroom", "channel": "Showroom"}), "Showroom" in m._ten.values()) for m in (m_sr0, m_sr1)],
	[({"customer": "KH#0004", "channel": "KH#0004"}, False)] * 2)

# Không có tên chỉ có ở hệ thống cũ → không đọc bảng nhãn nào.
the_gioi("Territory")
n0 = len(frappe.db.queries)
redact.build()
insert(KH, customer_name="Khách thử 001", customer="Khách thử 001")
insert(KH, customer_name="Showroom thử 02 ", customer=None)
redact.build()
eq("chưa có số cũ, hoặc mọi tên cũ đều là tên đang dùng: không đọc Customer Group / Territory / Item Group",
	[str(q) for q in frappe.db.queries[n0:] if any(f"FROM `tab{b}`" in str(q) for b in redact.NHAN_BANG)], [])

# NCC: tên cũ trùng tên NCC đang dùng không phải tên chỉ có ở hệ thống cũ → NCC giữ mã NCC.
insert(KH, customer_name=NCC[1], customer=None)
insert(KH, customer_name="NHÀ CUNG CẤP THỬ 01", customer=None)
m_ncc = redact.build()
eq("khách cũ trùng tên NCC đang dùng: tên ấy vẫn về mã NCC, không thêm mã khách; tên cũ chỉ khác hoa / thường có mã "
	"riêng (KH#0023) nhưng câu hỏi gõ kiểu nào cũng về NCC", (m_ncc.mask({"supplier": NCC[1], "customer": NCC[1]}),
		{k: v for k, v in m_ncc._ten.items() if k > "KH#0022"},
		qa._che("nhà cung cấp thử 01, NHÀ CUNG CẤP THỬ 01", m_ncc, NG)),
	({"supplier": "NCC#0001", "customer": "NCC#0001"}, {"KH#0023": "NHÀ CUNG CẤP THỬ 01", "NCC#0001": NCC[1]},
		"NCC#0001, NCC#0001"))

# Tên chép trên hoá đơn đã duyệt là tên hiện hành: thắng tên của hệ thống cũ, cả khi bằng đúng chuỗi lẫn khi chỉ trùng
# nhau ở dạng khớp lỏng (câu hỏi gõ thường).
insert("Sales Invoice", customer="Khách thử 001", customer_name="Đại lý thử Cũ", docstatus=1)
insert(KH, customer_name="Đại lý thử Cũ", customer="Khách thử 003")
insert(KH, customer_name="ĐẠI LÝ THỬ CŨ", customer=None)
m_hd = redact.build()
eq("tên chép trên hoá đơn của khách này (KH#0004) trùng tên cũ đã nối khách khác, và một tên cũ chỉ khác hoa / thường: "
	"về khách trên hoá đơn, câu hỏi gõ kiểu nào cũng vậy", (m_hd.mask("Đại lý thử Cũ"),
		qa._che("đại lý thử cũ, dai ly thu cu, ĐẠI LÝ THỬ CŨ", m_hd, NG), m_hd._ten.get("KH#0024")),
	("KH#0004", "KH#0004, KH#0004, KH#0004", "ĐẠI LÝ THỬ CŨ"))

# Khách đã xoá mà còn hoá đơn: nguồn hoá đơn như trước (một mã cho cả mã khách lẫn tên chép); tên cũ nối vào khách ấy
# vẫn là tên chưa nối. Viết tay: 22 khách, khách đã xoá KH#0023, rồi ba tên chưa nối "NHÀ…" < "Tên…" < "ĐẠI…".
insert("Sales Invoice", customer=TREO, customer_name="Khách thử đã xoá", docstatus=1)
insert(KH, customer_name="Tên cũ của khách đã xoá", customer=TREO)
m_xoa = redact.build()
eq("khách đã xoá còn hoá đơn: mã khách và tên trên hoá đơn chung một mã như trước; tên cũ nối vào khách ấy có mã riêng",
	(m_xoa.mask([TREO, "Khách thử đã xoá", "Tên cũ của khách đã xoá"]), m_xoa._ten.get("KH#0023"),
		m_xoa._ten.get("KH#0025")),
	(["KH#0023", "KH#0023", "KH#0025"], "Khách thử đã xoá", "Tên cũ của khách đã xoá"))

print("  — câu hỏi hiểu ĐÚNG khách nào: nạp số cũ không đổi khách, tên dài nhất, chữ thường để nguyên")


def bo_dau(s: str) -> str:
	return "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch)).replace(
		"đ", "d").replace("Đ", "D")


def kieu_go(s: str) -> list:
	"""Bảy kiểu gõ một tên: như lưu, thường, HOA, Hoa Đầu Từ, không dấu, NFD, bỏ dấu câu."""
	return [s, s.lower(), s.upper(), s.title(), bo_dau(s), unicodedata.normalize("NFD", s),
		" ".join(re.sub(r"[^\w\s]+", " ", s).split())]


doi = [(t, truoc, sau) for k in F.SONG_KHACH for t in kieu_go(k["customer_name"]) for truoc, sau in
	[(qa._che(f"{t} mua bao nhiêu?", m_truoc, NG), qa._che(f"{t} mua bao nhiêu?", m1, NG))]
	if truoc != sau or truoc != f"{ma(MA_SONG[k['name']])} mua bao nhiêu?"]
eq("22 khách đang dùng × 7 kiểu gõ: câu hỏi ra đúng mã khách đó, trước hay sau khi nạp 30 tên cũ cũng vậy", doi, [])


def gioi_ten(khach, cu) -> None:
	"""Thế giới chỉ có tên: khach [(name, customer_name)], cu [(tên cũ, khách được nối | None)]."""
	the_gioi()
	for bang in ("Customer", KH):
		frappe.db.sql(f"DELETE FROM `tab{bang}`")
	for n, t in khach:
		insert("Customer", name=n, customer_name=t, customer_group="NPP")
	for t, noi in cu:
		insert(KH, customer_name=t, customer=noi)


def doc_ten(cau: str, m) -> str:
	"""Câu gửi mô hình, mã viết lại thành <tên hiển thị> — kỳ vọng đọc được bằng mắt."""
	return re.sub(r"(?:KH|NCC)#\d+", lambda x: f"<{m._ten.get(x.group(0), x.group(0))}>", qa._che(cau, m, NG))


CHI_NHANH = "NPP THỬ THANH HÙNG - HẢI PHÒNG"
KHACH_2 = [("KH-01", "NPP THỬ THANH HÙNG"), ("KH-02", CHI_NHANH), ("KH-03", "SIÊU THỊ THỬ BÌNH AN"),
	("KH-04", "SIÊU THỊ THỬ BÌNH AN 2"), ("KH-05", "Công ty Thử Nghiệm Phương Đông"),
	("KH-06", "Siêu thị Thử Hương Giang 05"), ("KH-07", "NPP Thử"), ("KH-08", "Tâm"), ("KH-09", "Hà"),
	("KH-10", "Siêu thị Thử Hoà Ân")]
CU_2 = [("NPP Thử Thanh Hùng", "KH-01"), ("Siêu thị Thử Bình An", "KH-03"), ("công ty Thử Nghiệm Phương Đông", None),
	("Siêu thị Thử Hương Giang", None), *((t, None) for t in ("NPP Thử Nam", "Nhà hàng Thử Sao Mai", "(HN) Anh Thử A",
		"Đại lý Thử 12-5", "Nhà thuốc Thử (cơ sở 2)", "Siêu thị Thử Hoà An", "Hà", "Nam", "Hương", "Phương", "Bống", "KEM",
		"Thửnghiệm", "Chị Bống", "Cô Thể", "Chị Con", "Chi Xoan", "Anh Chụp", "Chú Thích", "Chị Quà", "Quang Trí",
		"Khánh Hoa", "Kênh NPP", "Tỉnh Hải Dương"))]
gioi_ten(KHACH_2, CU_2)
with nguon_cu():
	g0 = redact.build()
g1 = redact.build()
sai = [(t, a, b) for _n, ten in KHACH_2 for t in kieu_go(ten) for a, b in [(doc_ten(f"{t} nợ bao nhiêu?", g0),
	doc_ten(f"{t} nợ bao nhiêu?", g1))] if a != b or (" " in ten and a != f"<{ten}> nợ bao nhiêu?")]
eq("tên cũ là phần đầu / cùng chữ khác hoa thường / một từ của tên khách đang dùng: 10 khách × 7 kiểu gõ vẫn ra đúng "
	"khách, y như trước khi nạp", sai, [])
HIEU = [
	# tên dài nhất thắng dù gõ khác hoa / thường, khác dấu gạch, không dấu; có dấu câu, dấu cách lạ, ký tự vô hình
	("NPP Thử Thanh Hùng - Hải Phòng nợ bao nhiêu?", f"<{CHI_NHANH}> nợ bao nhiêu?"),
	("NPP Thử Thanh Hùng – Hải Phòng, npp thử thanh hùng (hải phòng", f"<{CHI_NHANH}>, <{CHI_NHANH}>"),
	("npp thu thanh hung hai phong no bao nhieu", f"<{CHI_NHANH}> no bao nhieu"),
	("NPP Thử Thanh Hùng nợ bao nhiêu?", "<NPP THỬ THANH HÙNG> nợ bao nhiêu?"),
	("Siêu thị Thử Bình An 2 tháng này, Siêu thị Thử Bình An tháng trước", "<SIÊU THỊ THỬ BÌNH AN 2> tháng này, "
		"<SIÊU THỊ THỬ BÌNH AN> tháng trước"),
	("Siêu thị Thử Hương Giang năm 2024", "<Siêu thị Thử Hương Giang> năm 2024"),
	("Nhà hàng  Thử\u00a0Sao\u200b Mai, nhà hàng thử sao mai", "<Nhà hàng Thử Sao Mai>, <Nhà hàng Thử Sao Mai>"),
	("(hn) anh thử a còn mua không?", "<(HN) Anh Thử A> còn mua không?"),
	("nhà thuốc thử (cơ sở 2) nợ gì, nhà hàng thử sáo mai", "<Nhà thuốc Thử (cơ sở 2)> nợ gì, <Nhà hàng Thử Sao Mai>"),
	# chỗ đặt dấu thanh khác nhau là cùng dấu: "Hòa An" là khách cũ "Hoà An", không phải khách đang dùng "Hoà Ân"
	("siêu thị thử hòa an", "<Siêu thị Thử Hoà An>"), ("sieu thi thu hoa an", "<Siêu thị Thử Hoà Ân>"),
	("đại lý thử 12-5 khác đại lý thử 12/5", "<Đại lý Thử 12-5> khác đại lý thử 12/5"),
	("\u00d0ại lý Thử 12-5 (chữ \u00d0 của phông cũ)", "<Đại lý Thử 12-5> (chữ \u00d0 của phông cũ)"),
	# trái dấu thì nhường tên ngắn hợp dấu; "nam 2024" trong câu không dấu là năm
	("NPP Thử năm 2024 mua gì?", "<NPP Thử> năm 2024 mua gì?"), ("NPP Thử Nam 2024 mua gì?", "<NPP Thử Nam> 2024 mua gì?"),
	("npp thu nam 2024 mua gi", "<NPP Thử> nam 2024 mua gi"), ("npp thu nam mua gi", "<NPP Thử Nam> mua gi"),
	("NPP Thu Nam 2024 mua gi", "<NPP Thử Nam> 2024 mua gi"), ("NPP THU NAM 2024 MUA GI", "<NPP Thử> NAM 2024 MUA GI"),
	# từ xưng hô gõ sai dấu / thiếu dấu là chữ thường
	("Có thể xem công nợ không? Chỉ còn mấy ngày?", "Có thể xem công nợ không? Chỉ còn mấy ngày?"),
	("Ảnh chụp kho ở đâu? Ghi chú thích hợp chưa?", "Ảnh chụp kho ở đâu? Ghi chú thích hợp chưa?"),
	("co the xem cong no khong, chi con may ngay", "co the xem cong no khong, chi con may ngay"),
	("Cô Thể nợ bao nhiêu? Còn cô thể thì sao?", "<Cô Thể> nợ bao nhiêu? Còn <Cô Thể> thì sao?"),
	("cong no cua co the, cua chi bong", "cong no cua <Cô Thể>, cua <Chị Bống>"),
	("Chi Bống, chị bong, Chi Bong mua gì?", "<Chị Bống>, <Chị Bống>, <Chị Bống> mua gì?"),
	("Hỏi chị còn mua không", "Hỏi chị còn mua không"), ("CO THE XEM CONG NO KHONG", "CO THE XEM CONG NO KHONG"),
	("nam nay chi Qua Tet bao nhieu, hoi chi Qua", "nam nay chi Qua Tet bao nhieu, hoi <Chị Quà>"),
	("co the", "<Cô Thể>"), ("chị xoắn và chị xoan mua gì", "<Chi Xoan> và <Chi Xoan> mua gì"),
	# tên cũ một từ ngắn chỉ nhận khi viết như tên riêng
	("Bống giao mấy chuyến? Doanh số của Bống? Mấy cái bống này", "Bống giao mấy chuyến? Doanh số của <Bống>? Mấy cái bống "
		"này"), ("Khách KEM và que kem", "Khách <KEM> và que kem"),
	("THỬNGHIỆM, thửnghiệm, thunghiem", "<Thửnghiệm>, <Thửnghiệm>, thunghiem"),
	("Tâm nợ bao nhiêu? TÂM và trung tâm", "<Tâm> nợ bao nhiêu? <Tâm> và trung tâm"),
	# nhãn: tên cũ nằm trong tên tỉnh, hoặc chỉ giống tên tỉnh khi bỏ dấu
	("Doanh số Hà Nội, Hà Nam, Quảng Nam, miền Nam?", "Doanh số Hà Nội, Hà Nam, Quảng Nam, miền Nam?"),
	("Doanh số của Nam ở Hà Nam", "Doanh số của <Nam> ở Hà Nam"),
	("Kênh NPP ở tỉnh Hải Dương bán gì?", "Kênh NPP ở tỉnh Hải Dương bán gì?"),
	("Khách Quang Trí ở Quảng Trị, Khánh Hoa ở Khánh Hòa", "Khách <Quang Trí> ở Quảng Trị, <Khánh Hoa> ở Khánh Hòa"),
	("doanh so quang tri, khanh hoa nam 2024", "doanh so quang tri, khanh hoa nam 2024"),
	("Đã có mã KH#0001 và NCC#0002", None),
]
eq(f"{len(HIEU)} câu hỏi viết tay: đúng tên nào, chữ nào để nguyên", [(q, ra) for q, mong in HIEU if mong for ra in
	(doc_ten(q, g1),) if ra != mong], [])
eq("mã giả có sẵn trong chữ không bị khớp lại, kể cả khi có khách tên là một phần của mã", (qa._che(HIEU[-1][0], g1, NG),
	redact.Mask([("KH#0001", "0002", {"0002"}), ("KH#0002", "KH", {"KH"})]).che_chu_go("KH#0002, KH, 0002")),
	(HIEU[-1][0], "KH#0002, KH#0002, KH#0001"))
CHU_MAY = ["Tỉnh Hà Nam giảm 35 %, miền Nam tăng", "Bánh Thử Hương Quê 200g sắp hết", "Bống, KEM"]
eq("chữ do máy chủ dựng (tiêu đề, gói số): tên cũ một từ ngắn không thay; khách đang dùng một từ vẫn thay",
	([g1.mask_text(x, tat_ca=True) for x in CHU_MAY], g1.mask([{"item_name": x} for x in (*CHU_MAY, "KEM", "Tâm")]),
		g1.mask_text("Khách Tâm quá hạn, Bống mới, Hà ở Hà Nam", tat_ca=True)),
	(CHU_MAY, [{"item_name": x} for x in (*CHU_MAY, "KEM", "KH#0008")], "Khách KH#0008 quá hạn, Bống mới, KH#0009 ở Hà Nam"))
eq("… dưới khoá khách thì tên ngắn ấy vẫn thành mã của mình", [g1._ten[g1.mask({"customer": x})["customer"]] for x in
	("KEM", "Bống")], ["KEM", "Bống"])

# Nhãn đứng NGAY TRƯỚC tên ("Khách lẻ" và "Khách Lê …", "Ảnh hưởng" và "anh Hương"): khách đang dùng không bao giờ được che
# kém đi; tên cũ chỉ nhường nhãn khi viết như chữ thường.
gioi_ten([(f"KH-{i:02d}", t) for i, t in enumerate(("Lê Thử", "Hằng Thử", "Nhật Thử", "Nam Thử", "Lê Quý", "Hương", "Hằng",
	"Lê", "Hang", "Nam", "Nhật"), 1)], [(t, None) for t in ("Lê Nháp", "Hằng Nháp", "Nhật Nháp", "Nam Nháp", "Hàng Nháp",
	"Nhật Nháp Thử", "Nháp Quà")])
g2 = redact.build()
SAT_NHAN = [
	("Khách Lê Thử mua gì? khách lê thử nợ gì? KHÁCH LÊ THỬ", "Khách <Lê Thử> mua gì? khách <Lê Thử> nợ gì? KHÁCH "
		"<Lê Thử>"),
	("khách Hằng Thử, khách hàng hằng thử, bán Lê Thử", "khách <Hằng Thử>, khách hàng <Hằng Thử>, bán <Lê Thử>"),
	("khach le thu mua gi", "khach <Lê Thử> mua gi"), ("khach hang thu no bao nhieu", "khach <Hằng Thử> no bao nhieu"),
	("chủ Nhật Thử là ai, chủ nhật thử, miền Nam Thử", "chủ <Nhật Thử> là ai, chủ <Nhật Thử>, miền <Nam Thử>"),
	("anh Hương nợ gì? Khách Hằng, khách Hang, bán Lê", "anh <Hương> nợ gì? Khách <Hằng>, khách <Hang>, bán <Lê>"),
	("khach Hang mua gi, khach hang mua gi", "khach <Hang> mua gi, khach hang mua gi"),
	("ANH HƯƠNG NỢ GÌ", "ANH <Hương> NỢ GÌ"), ("KHACH HANG MUA GI", "KHACH HANG MUA GI"),
	("Chủ Nhật bán bao nhiêu? Chủ tên Nhật", "Chủ Nhật bán bao nhiêu? Chủ tên <Nhật>"),
	("Ảnh hưởng tới khách hàng, bán lẻ và Khách lẻ ở miền Nam", "Ảnh hưởng tới khách hàng, bán lẻ và Khách lẻ ở miền Nam"),
	# câu không dấu, sau nhãn là thời gian: "khách lẻ quý này", không phải khách "Lê Quý"; không có nhãn thì vẫn là tên
	("khach le quy nay mua gi", "khach le quy nay mua gi"), ("khach le quy mua gi", "khach <Lê Quý> mua gi"),
	("Khach Le Quy nay mua gi", "Khach <Lê Quý> nay mua gi"), ("le quy nay mua gi", "<Lê Quý> nay mua gi"),
	("khách lê quý này mua gì, khách le quý này mua gì", "khách <Lê Quý> này mua gì, khách <Lê Quý> này mua gì"),
	# tên chỉ có ở hệ thống cũ
	("Khách Lê Nháp, khách hằng nháp", "Khách <Lê Nháp>, khách <Hằng Nháp>"), ("khach le nhap", "khach <Lê Nháp>"),
	("chủ Nhật Nháp, miền Nam Nháp", "chủ <Nhật Nháp>, miền <Nam Nháp>"), ("khách hàng nháp đơn", "khách <Hàng Nháp> đơn"),
	("chủ nhật nháp đơn, miền nam nháp, bán hàng nháp", "chủ nhật nháp đơn, miền nam nháp, bán hàng nháp"),
	("bán lê nhap, chủ nhật nháp thử đơn", "bán <Lê Nháp>, chủ <Nhật Nháp Thử> đơn"),
	("đơn của nháp quà tết", "đơn của <Nháp Quà> tết"),
]
eq(f"nhãn đứng ngay trước tên: {len(SAT_NHAN)} câu", [(q, ra) for q, mong in SAT_NHAN for ra in (doc_ten(q, g2),)
	if ra != mong], [])
eq("… chữ do máy chủ dựng cũng vậy", g2.mask_text("Khách Hằng giảm 35 %, Khách Lê Thử tăng, anh Hương ở miền Nam, Khách lẻ",
	tat_ca=True), "Khách KH#0007 giảm 35 %, Khách KH#0001 tăng, anh KH#0006 ở miền Nam, Khách lẻ")
# ── tên chỉ có ở hệ thống cũ: không đụng tới khách đang dùng, không bắt nhầm chữ thường ──
print("  — tên cũ lồng vào / đứng cạnh tên đang dùng, dấu câu giữa hai tên, chữ thường ngày trùng tên cũ")
SONG_3 = ("Nháp Thị Thử", "Thử Văn Nháp", "Lan Nháp", "Bền Thử", "NPP Nháp Hoa", "Công ty Thử Nháp Phát", "Đại lý Nháp 05",
	"Siêu thị Nháp Lan - Kho 2", "Nhà hàng Anh Nháp", "hàng Anh Nháp", "Chi Nháp Hai", "Anh Nháp", "Thử Hương Nháp", "Nháp")
TRUOC_3 = ("", "khách ", "của ", "anh ", "chị ", "cô ", "bác ", "đại lý ", "cửa hàng ", "nhà hàng ")
# Mọi tên cũ dựng được từ một khúc của tên đang dùng, có hay không có chữ dẫn: "Chị Nháp", "Anh Nháp Thị", "Đại lý Bền"…
cu_3 = sorted({f"{d}{khuc}" for t in SONG_3 for tu in (t.split(),) for a in range(len(tu)) for b in range(a + 1, len(tu) + 1)
	for khuc in (" ".join(tu[a:b]),) for d in ("", "Chị ", "Anh ", "Cô ", "Bác ", "Đại lý ", "NPP ", "Cửa hàng ")
	if any(ch.isalpha() for ch in khuc)} - set(SONG_3))
gioi_ten([(f"KH-{i:02d}", t) for i, t in enumerate(SONG_3, 1)], [(t, None) for t in cu_3])
with nguon_cu():
	s0 = redact.build()
s1 = redact.build()
sai = []
for ten in SONG_3:
	for p in TRUOC_3:
		for q in (f"Tháng này {p}{ten} mua gì?", f"So sánh {p}{ten}, chị Nháp với anh Thử", f"{p}{ten}"):
			for go in dict.fromkeys((q, q.lower(), q.upper(), bo_dau(q), bo_dau(q).lower())):
				a, b = (re.findall(r"<([^>]*)>", doc_ten(go, m)) for m in (s0, s1))
				# sau khi nạp chỉ thêm tên cũ ở chỗ còn trống; câu có dấu thì tên được hỏi (hay tên dài hơn chứa nó) phải ra
				if [x for x in b if x in SONG_3] != a or not (" " not in ten or any(ten in x for x in a) or bo_dau(q).lower()
						== go.lower()):
					sai.append((go, a, b))
eq(f"{len(cu_3)} tên cũ là một khúc của {len(SONG_3)} tên đang dùng × {len(TRUOC_3)} chữ dẫn × 5 kiểu gõ: khách đang dùng "
	"trong câu hỏi trước và sau khi nạp là một", sai[:6], [])

# "Chị Nháp Anh" với "chị Nháp, anh Thử": dấu câu nào nối được hai chữ của một tên, dấu nào ngăn hai người.
gioi_ten([("KH-1", "Nháp Thị Thử"), ("KH-2", "Lan Nháp"), ("KH-3", "NPP Nháp Hoa")], [(t, None) for t in (
	"Chị Nháp", "Anh Thử", "Chị Nháp Anh", "Đại lý Lan Nháp", "Hoàng Nháp", "Bác Khánh", "A Nháp", "Nháp 12 3", "Nháp 12-5",
	"Cửa hàng Nháp Hồng Vân", "Chị Nháp (HN)", "NPP Nháp Hoa Bắc", "Giả Thử Anh Mẫu Hai", "Giả Mẫu Thử Hai",
	"Công ty Nháp JSC.", "(HN) Mẫu Nháp")])
g3 = redact.build()
NOI = [
	("chị Nháp Thị Thử nợ gì? Chị Nháp nợ gì?", "chị <Nháp Thị Thử> nợ gì? <Chị Nháp> nợ gì?"),
	("đại lý lan nháp, Đại lý Lan Nháp", "đại lý <Lan Nháp>, Đại lý <Lan Nháp>"),
	("NPP Nháp Hoa Bắc, npp nháp hoa, npp nhap hoa bac", "<NPP Nháp Hoa Bắc>, <NPP Nháp Hoa>, <NPP Nháp Hoa Bắc>"),
	("So sánh chị Nháp, anh Thử tháng này", "So sánh <Chị Nháp>, <Anh Thử> tháng này"),
	("chị Nháp anh Thử; chị Nháp / anh Thử", "<Chị Nháp> <Anh Thử>; <Chị Nháp> / <Anh Thử>"),
	("chị Nháp (anh Thử giới thiệu)", "<Chị Nháp> (<Anh Thử> giới thiệu)"),
	("chị Nháp\nanh Thử\nchị Nháp", "<Chị Nháp>\n<Anh Thử>\n<Chị Nháp>"),
	("chị Nháp-anh Thử, Chị Nháp-Anh, chị nháp anh", "<Chị Nháp>-<Anh Thử>, <Chị Nháp Anh>, <Chị Nháp Anh>"),
	("Cửa hàng Nháp - Hồng Vân, cửa hàng nháp, hồng vân", "<Cửa hàng Nháp Hồng Vân>, <Cửa hàng Nháp Hồng Vân>"),
	("chị nháp hn, Chị Nháp (HN), chị Nháp ở HN", "<Chị Nháp (HN)>, <Chị Nháp (HN)>, <Chị Nháp> ở HN"),
	("nháp 12/3, nháp 12  3, nháp 12-5, nháp 12/5", "nháp 12/3, <Nháp 12 3>, <Nháp 12-5>, nháp 12/5"),
	# người thứ hai không có trong danh sách: dấu câu vẫn ngăn "Chị Nháp" với "Anh"; dấu câu chỉ nối hai khúc đều từ hai chữ
	("chị Nháp, anh Mẫu; chị Nháp. Anh Mẫu", "<Chị Nháp>, anh Mẫu; <Chị Nháp>. Anh Mẫu"),
	("chị Nháp, anh cần số; chị Nháp\nanh cần số", "<Chị Nháp>, anh cần số; <Chị Nháp>\nanh cần số"),
	("chị Nháp anh Mẫu, chị Nháp-anh Mẫu, chị Nháp-Anh Mẫu", "<Chị Nháp> anh Mẫu, <Chị Nháp>-anh Mẫu, <Chị Nháp>-Anh Mẫu"),
	("hỏi chị Nháp.Anh cần số", "hỏi <Chị Nháp>.Anh cần số"), ("Giả Thử, anh Mẫu Hai mua gì", "Giả Thử, anh Mẫu Hai mua gì"),
	("Giả, Mẫu Thử Hai; Giả Mẫu Thử, Hai; Giả Mẫu, Thử Hai", "Giả, Mẫu Thử Hai; Giả Mẫu Thử, Hai; <Giả Mẫu Thử Hai>"),
	("Cửa hàng Nháp (Hồng Vân) nợ, (khách Lan Nháp) nợ", "<Cửa hàng Nháp Hồng Vân> nợ, (khách <Lan Nháp>) nợ"),
	("chị Nháp - HN, Công ty Nháp JSC. nợ gì, (HN) Mẫu Nháp", "<Chị Nháp (HN)>, <Công ty Nháp JSC.> nợ gì, <(HN) Mẫu Nháp>"),
	# một khúc của tên dài hơn không có trong danh sách, hay của tên tỉnh
	("Tập đoàn Thử Hoàng Nháp, anh Hoàng Nháp", "Tập đoàn Thử Hoàng Nháp, anh <Hoàng Nháp>"),
	("chị Nháp Hương mua gì, chị Nháp mua gì", "chị Nháp Hương mua gì, <Chị Nháp> mua gì"),
	("bác Khánh Hoà, bác Khánh", "bác Khánh Hoà, <Bác Khánh>"),
	("hàng loại A nháp, A Nháp nợ", "hàng loại A nháp, <A Nháp> nợ"),
	# gạch dưới, dấu thăng, ký tự vô hình, gạch nối không ngắt dòng; số dính liền; mã giả không dính vào chữ bên cạnh
	("_Chị Nháp_, Chị_Nháp, #Chị Nháp", "_<Chị Nháp>_, <Chị Nháp>, #<Chị Nháp>"),
	("Chị\u200bNháp, Chị Nháp\u200bAnh, Chị Nháp\u2011Anh", "<Chị Nháp>, <Chị Nháp Anh>, <Chị Nháp Anh>"),
	("Chị Nháp2024", "Chị Nháp2024"), ("(Chị Nháp (HN)2024)", "(<Chị Nháp (HN)> 2024)"),
	("Chị Nháp (HN)Chị Nháp, 05(HN) Mẫu Nháp", "<Chị Nháp (HN)> <Chị Nháp>, 05 <(HN) Mẫu Nháp>"),
]
eq(f"{len(NOI)} câu: tên lồng nhau, dấu câu giữa hai tên, ký tự lạ", [(q, ra) for q, mong in NOI for ra in (doc_ten(q, g3),)
	if ra != mong], [])

# Tên đè lên nhau, cả hai đều đang dùng (hay đều chỉ có ở hệ thống cũ): tên nhận đúng nhiều chữ của tên riêng hơn.
DE_NHAU = [
	("NPP Nháp năm 2024, NPP Nháp Nam 2024, npp nháp nam", "<NPP Nháp> năm 2024, <NPP Nháp Nam> 2024, <NPP Nháp Nam>"),
	("npp nhap nam 2024 mua gi", "<NPP Nháp> nam 2024 mua gi"), ("npp nhap nam mua gi", "<NPP Nháp Nam> mua gi"),
	("NPP NHAP NAM 2024", "<NPP Nháp> NAM 2024"),
	("chị Mẫu Thị Nháp, chị mẫu thị nháp; chị Mẫu", "chị <Mẫu Thị Nháp>, chị <Mẫu Thị Nháp>; <Chị Mẫu>"),
	("chị giả thử mua gì, chị giả mua gì", "chị <Giả Thử> mua gì, <Chị Giả> mua gì"),
	("nháp Thử Mẫu, Nháp Thử mẫu, nháp thử mẫu", "nháp <Thử Mẫu>, <Nháp Thử> mẫu, <Nháp Thử> mẫu"),
	("Giả Mẫu Nháp Giả, giả mẫu", "<Giả Mẫu Nháp Giả>, <Giả Mẫu>"),
]
TEN_DE = ("NPP Nháp", "NPP Nháp Nam", "Chị Mẫu", "Mẫu Thị Nháp", "Chị Giả", "Giả Thử", "Nháp Thử", "Thử Mẫu", "Giả Mẫu",
	"Nháp Giả", "Giả Mẫu Nháp Giả")
for bang, khach, cu in (("đang dùng", [(f"KH-{i:02d}", t) for i, t in enumerate(TEN_DE, 1)], []),
		("chỉ có ở hệ thống cũ", [("KH-01", "Showroom Nháp")], [(t, None) for t in TEN_DE])):
	gioi_ten(khach, cu)
	m = redact.build()
	eq(f"{len(TEN_DE)} tên đè lên nhau, đều {bang}: {len(DE_NHAU)} câu", [(q, ra) for q, mong in DE_NHAU
		for ra in (doc_ten(q, m),) if ra != mong], [])
# Hai khách đang dùng chỉ khác nhau hoa / thường: gõ kiểu thứ ba thì là khách đứng trước, gõ đúng của ai là người ấy.
gioi_ten([("KH-1", "Nháp Thử"), ("KH-2", "NHÁP THỬ"), ("KH-3", "Mẫu Thử"), ("KH-4", "MẪU THỬ")], [("nháp THỬ", None)])
eq("hai khách đang dùng trùng tên, khác hoa / thường: đúng người khi gõ như lưu, không thì người đứng trước",
	qa._che("Nháp Thử, NHÁP THỬ, nháp thử, nháp THỬ, mẫu thử", redact.build(), NG),
	"KH#0001, KH#0002, KH#0001, KH#0001, KH#0003")
# Tên cũ dài hơn tên đang dùng: chỉ thay khi thêm được chữ của tên mà không kém dấu, không phải nhảy qua dấu câu.
gioi_ten([("KH-1", "NPP Nháp Hoa"), ("KH-2", "Lan Nháp"), ("KH-3", "Nháp Anh")], [(t, None) for t in (
	"Hoa Thử", "NPP Nháp Hoa Nam", "Lan Nháp Hồng Vân", "Đại lý Lan Nháp", "Nháp Anh Thử", "Anh Thử", "Thử")])
DAI_HON = [
	("NPP Nháp Hoa Thử mua gì, chị Hoa Thử", "<NPP Nháp Hoa> Thử mua gì, chị <Hoa Thử>"),
	("npp nháp hoa thử mua gì", "<NPP Nháp Hoa> thử mua gì"),
	("NPP Nháp Hoa năm 2024, NPP Nháp Hoa Nam", "<NPP Nháp Hoa> năm 2024, <NPP Nháp Hoa Nam>"),
	("Lan Nháp, Hồng Vân; Lan Nháp Hồng Vân", "<Lan Nháp>, Hồng Vân; <Lan Nháp Hồng Vân>"),
	("Đại lý Lan Nháp", "Đại lý <Lan Nháp>"),
	("đơn của Nháp Anh Thử, của Nháp Anh", "đơn của <Nháp Anh Thử>, của <Nháp Anh>"),
]
m = redact.build()
eq(f"tên cũ dài hơn tên đang dùng: {len(DAI_HON)} câu", [(q, ra) for q, mong in DAI_HON for ra in (doc_ten(q, m),)
	if ra != mong], [])

# Khách ĐANG DÙNG tên hai từ gõ thiếu dấu: chỗ nào là tên, chỗ nào là chữ thường ("có nhập", "ở Bình Định", "văn phòng").
gioi_ten([(f"KH-{i:02d}", t) for i, t in enumerate(("Cô Nháp", "Nháp Thử", "Ô Bình", "Bác Khánh", "Văn Phong", "Tàu",
	"Thửnghiệm", "Nháp Thị Thử"), 1)], [("NHAP THU", None), ("Nháp Thị Thự", None)])
m = redact.build()
HAI_TU = [
	("hỏi Co Nhap nợ gì, hỏi co Nhap, cô nhap, co nháp", "hỏi <Cô Nháp> nợ gì, hỏi <Cô Nháp>, <Cô Nháp>, <Cô Nháp>"),
	("hỏi co nhap nợ gì", "hỏi co nhap nợ gì"), ("co nhap no gi", "co nhap no gi"), ("CO NHAP NO GI", "CO NHAP NO GI"),
	("no cua co nhap, cho co nhap, voi co nhap", "no cua <Cô Nháp>, cho <Cô Nháp>, voi <Cô Nháp>"), ("co nhap", "<Cô Nháp>"),
	("nhấp thử, nhấp thư; Nhấp Thử", "nhấp thử, nhấp thư; <Nháp Thử>"),
	# tên cũ lưu không dấu, hay hợp dấu hơn tên đang dùng
	("nhap thu o dau", "<Nháp Thử> o dau"), ("Nháp Thi Thự, nháp thị thử", "<Nháp Thị Thự>, <Nháp Thị Thử>"),
	# nhãn: "ở Bình Định", "văn phòng", "Vũng Tàu"
	("kho o Binh Dinh, hoi o Binh no gi", "kho o Binh Dinh, hoi <Ô Bình> no gi"),
	("bác Khánh Hoà, bác Khánh", "<Bác Khánh> Hoà, <Bác Khánh>"),
	("hoi Van Phong no gi, hoi van phong no gi", "hoi <Văn Phong> no gi, hoi van phong no gi"),
	("kho Vũng-Tàu, VŨNG TÀU, chị Vũng, Tàu nợ", "kho Vũng-Tàu, VŨNG TÀU, chị Vũng, <Tàu> nợ"),
	("THỬNGHIỆM, thửnghiệm, thunghiem", "<Thửnghiệm>, <Thửnghiệm>, thunghiem"),
]
eq(f"khách đang dùng gõ thiếu dấu: {len(HAI_TU)} câu", [(q, ra) for q, mong in HAI_TU for ra in (doc_ten(q, m),)
	if ra != mong], [])
eq("… gõ kiểu NFD", m.che_chu_go(unicodedata.normalize("NFD", "hỏi cô Nháp, nháp thị thử")), "hỏi KH#0001, KH#0008")

# Khách đang dùng lưu thiếu dấu, hai từ, mở đầu như từ xưng hô: gõ đúng như lưu thì kiểu hoa nào cũng là khách đó.
gioi_ten([("KH-1", "Chi Mau"), ("KH-2", "Ba (NB)"), ("KH-3", "Ảnh Hường Nháp"), ("KH-4", "Lan Nháp")], [
	("Chị Mẫu Thử", None), ("Anh Nháp Hường", None), ("Ô Mẫu", None)])
g5 = redact.build()
eq("khách đang dùng lưu thiếu dấu, hai từ: gõ như lưu thì hoa / thường gì cũng nhận; chữ có dấu khác thì không",
	doc_ten("Chi Mau, chi mau, CHI MAU, ba (nb), Ba NB, chị mẫu; chỉ màu đỏ, chi máu; ở mẫu này, Ô Mẫu, ô mẫu", g5),
	"<Chi Mau>, <Chi Mau>, <Chi Mau>, <Ba (NB)>, <Ba (NB)>, <Chi Mau>; chỉ màu đỏ, chi máu; ở mẫu này, <Ô Mẫu>, <Ô Mẫu>")

# Danh sách cũ có đủ thứ tên trùng chữ thường: câu hỏi nói chuyện khác thì không được đổi chữ nào, kiểu gõ nào cũng vậy.
RUI_RO = ("Bà Năm", "Bà Thắng", "Bà Tháng", "Chị Cần", "Anh Cần", "Chị Tính", "Cô Tính", "Chị Hoàn", "Anh Nhận", "Bác Quý",
	"Chị Phi", "Anh Trả", "Cô Hợp", "Chị Đạt", "Anh Quyết", "Chú Trọng", "Chị Tiết", "Cô Hội", "Chú Định", "Chị Sản",
	"C Trong", "E Tính", "Đại lý Tài", "Đại lý Mới", "Cửa hàng Lớn", "Quán Trong", "Shop Mới", "NPP Trong", "Thu Hằng",
	"Hoa Hồng", "Hoa Quả", "Thành Công", "Thống Nhất", "Bền Vững", "Phát Đạt", "Thịnh Vượng", "Thắng Lợi", "An Khang",
	"Minh Bạch", "Tâm Lý", "Thanh Toàn", "Nguyên Vân", "Tiến Độ", "Trang Đài", "Nguyên", "Chuyên", "Thành", "Toàn", "Trong",
	"Thương", "Hoàn", "Thường")
gioi_ten([("KH-1", "NPP Nháp Hoa")], [(t, None) for t in RUI_RO])
g4 = redact.build()
THUONG = """Doanh số ba năm gần đây ra sao? Ba tháng nữa thì sao?
Mức chi hàng tháng là bao nhiêu? Chi phí nào tăng? Chi tiết giúp tôi
Kho đã thu hàng về chưa? Thu hằng tháng bao nhiêu?
Tiền hoa hồng cho nhân viên quý này? Hoa quả sấy còn không?
Nguyên liệu nào sắp hết? Nguyên nhân là gì? Nguyên văn trong báo cáo
Các đại lý tại Hà Nội, đại lý mới tháng này, cửa hàng lớn nhất
Anh cần số liệu gửi họp, chị cần xem công nợ, chị hoàn tiền cho khách chưa?
Chị tính giúp xem, em tính lại rồi, anh nhận hàng chưa?
Quán trong ngõ, NPP trong tỉnh, shop mới mở, trong kho còn gì?
Loại C trong kho, nhóm A thành phẩm, cột E tính sai
Thống nhất lại số, phương án thành công, tăng trưởng bền vững
Thanh toán đúng hạn, thanh toàn bộ công nợ, đã thành toán chưa
Cô hợp đồng, chú trọng chất lượng, chú định kỳ kiểm kê
Bác quý khách hàng, chị đạt chỉ tiêu chưa, anh quyết toán xong chưa
Tiến độ sản xuất ra sao? Trang 2 có gì? Trang nào đăng?
Toàn bộ kho thường xuyên thiếu, chuyên gia nói gì, hoàn thành chưa
Cả năm chị phí công, anh trả lời em, cô hội ý với kế toán
Thắng lợi lớn, minh bạch số liệu, tâm lý khách hàng, thương hiệu mạnh""".split("\n")
sai = [(go, ra) for q in THUONG for go in dict.fromkeys((q, q.lower(), q.upper(), bo_dau(q), bo_dau(q).lower()))
	for ra in (doc_ten(go, g4),) if ra != go]
eq(f"{len(RUI_RO)} tên cũ trùng chữ thường, {len(THUONG)} dòng nói chuyện khác × 5 kiểu gõ: không đổi chữ nào", sai, [])
LA_TEN = [
	("Doanh số của Bà Năm, chị Cần và anh Trả", "Doanh số của <Bà Năm>, <Chị Cần> và <Anh Trả>"),
	("Khách Hoa Hồng nợ gì, cửa hàng Thành Công mua gì", "Khách <Hoa Hồng> nợ gì, cửa hàng <Thành Công> mua gì"),
	("Hôm nay Bà Thắng gọi, công nợ của thống nhất", "Hôm nay <Bà Thắng> gọi, công nợ của <Thống Nhất>"),
	("hỏi Chú Trọng, hỏi chú Trọng nợ gì", "hỏi <Chú Trọng>, hỏi <Chú Trọng> nợ gì"),
	("đại lý tài", "<Đại lý Tài>"), ("công nợ của Đại lý Tài, của Nguyên", "công nợ của <Đại lý Tài>, của <Nguyên>"),
	("no cua ba nam, cua chi can", "no cua ba nam, cua <Chị Cần>"),
	("No cua Ba Nam, cua Chi Can", "No cua <Bà Năm>, cua <Chị Cần>"),
	("chị phi nợ bao nhiêu, thu hằng nợ bao nhiêu", "<Chị Phi> nợ bao nhiêu, <Thu Hằng> nợ bao nhiêu"),
]
eq("… mà viết như tên thì vẫn nhận ra", [(q, ra) for q, mong in LA_TEN for ra in (doc_ten(q, g4),) if ra != mong], [])
# Từng cách đọc khác của một tên cũ: gõ trái dấu, số đếm, từ ghép, chữ đầu câu, cụm VIẾT HOA, khúc của tên dài hơn.
gioi_ten([("KH-1", "NPP Nháp Hoa")], [(t, None) for t in ("Ánh Nháp", "Chị Nháp Mẫu Giả", "Chị Nháp Mẫu", "Nháp Thử",
	"Chị Mẫu", "Cô Mẫu", "KEM", "kẹo", "Tiết", "Nguyên", "Thành", "Nháp Mẫu Thanh", "Đại lý Ba", "A Nháp", "Chị Tiết",
	"Anh Tính", "Bác Quý", "Đại lý Quý", "Chị Đạt", "Chị Đạt 2", "Chị Cần", "Hoàng Nháp", "MK7")])
g6 = redact.build()
DOC_KHAC = [
	("hỏi Nhấp Thử, chị nhấp mậu giả, chị Nhấp Mậu Giả", "hỏi Nhấp Thử, chị nhấp mậu giả, <Chị Nháp Mẫu Giả>"),
	("hỏi anh Nháp nợ gì, chị Ánh Nháp", "hỏi anh Nháp nợ gì, chị <Ánh Nháp>"),
	("hỏi chị Đạt 2 nợ gì, chị đạt 5 tỷ", "hỏi <Chị Đạt 2> nợ gì, chị đạt 5 tỷ"),
	("số này CHỊ CẦN XEM gấp, hỏi chị Cần", "số này CHỊ CẦN XEM gấp, hỏi <Chị Cần>"),
	("Chi mau nao ban chay? Co mau nao moi", "Chi mau nao ban chay? Co mau nao moi"),
	("TỒN: KEM, BÁNH", "TỒN: KEM, BÁNH"), ("tồn KEM bao nhiêu", "tồn <KEM> bao nhiêu"), ("gói kẹo này", "gói kẹo này"),
	("xem Chi Tiết công nợ, hỏi Tiết nợ gì, Chị Tiết", "xem Chi Tiết công nợ, hỏi <Tiết> nợ gì, <Chị Tiết>"),
	("kho Nguyên liệu còn gì, đơn của Nguyên Mẫu, của Nguyên", "kho Nguyên liệu còn gì, đơn của Nguyên Mẫu, của <Nguyên>"),
	("tách ĐƠN NÀY THÀNH BỐN giúp, hỏi THÀNH nợ", "tách ĐƠN NÀY THÀNH BỐN giúp, hỏi <Thành> nợ"),
	("nháp mẫu thanh toán chưa", "<Nháp Mẫu Thanh> toán chưa"),
	("đại lý ba tháng nay chưa mua, đại lý Ba", "đại lý ba tháng nay chưa mua, <Đại lý Ba>"),
	("doanh số đại lý quý 2, đại lý Quý nợ", "doanh số đại lý quý 2, <Đại lý Quý> nợ"),
	("mã hàng B2-A nháp, hỏi A Nháp", "mã hàng B2-A nháp, hỏi <A Nháp>"),
	("chi nhap mau no gi", "<Chị Nháp Mẫu> no gi"), ("anh tinh no gi", "<Anh Tính> no gi"),
	("hoi Chi mau no gi? Xem Chi tiet cong no", "hoi <Chị Mẫu> no gi? Xem Chi tiet cong no"),
	("hoi Chi Tiet no gi", "hoi <Chị Tiết> no gi"),
	("lập phiếu nhap thu tháng này, khách nhap thu ở đâu", "lập phiếu nhap thu tháng này, khách <Nháp Thử> ở đâu"),
	("hỏi bác quý, trước giờ nợ bao nhiêu", "hỏi <Bác Quý>, trước giờ nợ bao nhiêu"),
	("Hỏi Hoàng Nháp, hỏi Showroom Hoàng Nháp", "Hỏi <Hoàng Nháp>, hỏi Showroom <Hoàng Nháp>"),
	("hỏi Anh Hoàng Nháp, hỏi Cửa Hàng Hoàng Nháp", "hỏi Anh <Hoàng Nháp>, hỏi Cửa Hàng <Hoàng Nháp>"),
	("tại Hà Nội Hoàng Nháp mua gì", "tại Hà Nội <Hoàng Nháp> mua gì"),
]
eq(f"tên cũ và cách đọc khác của cùng mấy chữ ấy: {len(DOC_KHAC)} câu", [(q, ra) for q, mong in DOC_KHAC
	for ra in (doc_ten(q, g6),) if ra != mong], [])
eq("… chữ do máy chủ dựng: tên cũ một âm tiết dài mấy cũng không thay (kho, nhóm hàng), dưới khoá khách thì vẫn thành mã",
	(g6.mask({"warehouse": "Kho Nguyên liệu", "item_group": "Nguyên", "note": "Khách Thành giảm, kho MK7"}),
		g6.mask_text("Nguyên liệu tăng, Thành phẩm, MK7", tat_ca=True), g6._ten[g6.mask({"customer": "Nguyên"})["customer"]]),
	({"warehouse": "Kho Nguyên liệu", "item_group": "Nguyên", "note": "Khách Thành giảm, kho MK7"},
		"Nguyên liệu tăng, Thành phẩm, MK7", "Nguyên"))
lau = []
for n in (10, 16, 20, 22, 24, 440):     # biểu thức lùi từng bước: mỗi gạch thêm một lần gấp đôi — dừng ngay khi đã chậm
	t0 = time.perf_counter()
	qa._che(f"NPP Nháp {'-' * n}\nHoa nợ gì", g3, NG)
	lau.append(time.perf_counter() - t0)
	if lau[-1] > 0.3:
		break
eq("câu hỏi có một dãy gạch dài sau chữ của một tên: dưới 0,3 giây dù dài tới đâu", (len(lau), lau[-1] < 0.3), (6, True))
print("  — mã nào cho tên nào: trùng nhãn, trùng khi gộp dấu cách, tên lạ, đọc bảng hỏng")
DAI = "Nhà phân phối Thử Nghiệm Tên Rất Dài Của Hệ Thống Cũ Chi Nhánh Hải Dương Số 0123456789 (đã đổi pháp nhân)"
gioi_ten([("KH-1", "Siêu thị Thử Một"), ("KH-2", "Quầy  thử 09"), ("KH-3", "Khách Thử Ba")], [(t, None) for t in
	("Khác", "Du lịch", "Du\u00a0lịch", "Quầy thử 09", DAI)])
mk = redact.build()
mk.begin()
nc, kh = mk.mask({"supplier": "Khác"})["supplier"], mk.mask({"customer": "Khác"})["customer"]
eq("chuỗi 'Khác' dưới khoá NCC rồi dưới khoá khách: NCC một mã mới, khách cũ vẫn mã KH của mình",
	(nc, mk._ten.get(kh), kh[:3]), ("NCC#0002", "Khác", "KH#"))
eq("dòng NCC có mã 'Khác' và tên lạ: hai ô cùng mã NCC, không mượn mã khách cũ", mk.mask({"supplier_id": "Khác",
	"supplier_name": "Tên NCC lạ"}), {"supplier_id": nc, "supplier_name": nc})
hai = [mk.mask({"customer": t})["customer"] for t in ("Du lịch", "Du\u00a0lịch")]
eq("hai khách cũ trùng nhãn, chỉ khác loại dấu cách: hai mã, hoàn nguyên đúng từng tên", (hai[0] != hai[1],
	[mk.unmask(x) for x in hai]), (True, ["Du lịch", "Du\u00a0lịch"]))
eq("khách đang dùng lưu hai dấu cách, khách cũ lưu một: tên nguyên văn của khách cũ thắng bí danh gộp dấu cách",
	[mk._ten[mk.mask({"customer": t})["customer"]] for t in ("Quầy  thử 09", "Quầy thử 09")], ["Quầy  thử 09", "Quầy thử 09"])
eq("tên cũ hơn 100 ký tự: hoàn nguyên đủ chữ", mk.unmask(mk.mask({"customer": DAI})["customer"]), DAI)
qa._che("câu hỏi đầu tiên", mk, NG)          # đã dựng chỉ mục câu hỏi, rồi mới gặp tên lạ trong kết quả công cụ
la = mk.mask({"customer_id": "KH-3", "customer_name": "Quán Thử Tên Trên Phiếu"})["customer_name"]
eq("tên lạ gặp trong kết quả công cụ: ô sau viết thường cũng ra mã đó", (la, qa._che("giao quán thử tên trên phiếu", mk, NG)),
	("KH#0003", "giao KH#0003"))
gioi_ten([("KH-1", "Siêu thị Thử Một"), ("KH-2", "Siêu thị Thử Hai")], [("Trùng Thử ", "KH-2"), ("Trùng Thử\u00a0", "KH-1")])
eq("hai dòng cũ cùng tên (khác dấu cách cuối) nối hai khách: về khách có mã nhỏ hơn, ghi thứ tự nào cũng vậy",
	redact.build()._ma.get("Trùng Thử"), "KH#0001")


@contextlib.contextmanager
def doc_hong(bang: str):
	"""Mọi câu SELECT vào bảng này lỗi (hết giờ chờ khoá…)."""
	goc = frappe.db.sql

	def sql(q, *a, **kw):
		if f"FROM `tab{bang}`" in str(q):
			raise RuntimeError(f"(1205) đọc {bang} hỏng")
		return goc(q, *a, **kw)

	frappe.db.sql = sql
	try:
		yield
	finally:
		del frappe.db.sql


kq = {}
for bang in ("Customer", "Supplier", KH, "Item Group"):
	with doc_hong(bang):
		try:
			kq[bang] = type(redact.build()).__name__
		except RuntimeError:
			kq[bang] = "dừng"
eq("đọc hỏng một bảng TÊN → build ném lỗi (nơi gọi dừng lượt AI), không lặng lẽ thiếu tên; hỏng bảng nhãn thì vẫn che",
	kq, {"Customer": "dừng", "Supplier": "dừng", KH: "dừng", "Item Group": "Mask"})

# ═══ C. Soát SQL ════════════════════════════════════════════════════════════
print("\nC. Soát SQL: ba bảng số cũ không đọc được, không xem được cấu trúc")
the_gioi()
nap()
T3 = [f"tab{b}" for b in BA_BANG]


def dang_bang(t: str) -> list:
	"""Các cách viết tham chiếu bảng t mà lớp soát phải chặn BẰNG LUẬT BẢNG CẤM (lý do "… không được đọc")."""
	lan = "".join(ch.upper() if i % 2 else ch.lower() for i, ch in enumerate(t))
	return [
		("FROM", f"SELECT * FROM `{t}`"),
		("FROM + bí danh, cột", f"SELECT h.name, h.modified FROM `{t}` h WHERE h.docstatus = 0"),
		("JOIN", f"SELECT c.name FROM `tabCustomer` c JOIN `{t}` h ON h.name = c.name"),
		("LEFT JOIN … AS", f"SELECT c.name FROM `tabCustomer` c LEFT JOIN `{t}` AS h ON h.name = c.name"),
		("STRAIGHT_JOIN", f"SELECT c.name FROM `tabCustomer` c STRAIGHT_JOIN `{t}` h ON h.name = c.name"),
		("dấu phẩy trong FROM", f"SELECT c.name FROM `tabCustomer` c, `{t}` h"),
		("truy vấn con ở FROM", f"SELECT x.n FROM (SELECT name AS n FROM `{t}`) x"),
		("truy vấn con vô hướng", f"SELECT (SELECT COUNT(*) FROM `{t}`) AS n"),
		("IN (truy vấn con)", f"SELECT name FROM `tabCustomer` WHERE name IN (SELECT name FROM `{t}`)"),
		("EXISTS", f"SELECT name FROM `tabCustomer` c WHERE EXISTS (SELECT 1 FROM `{t}` h WHERE h.name = c.name)"),
		("CTE", f"WITH h AS (SELECT * FROM `{t}`) SELECT * FROM h"),
		("CTE thứ hai", f"WITH a AS (SELECT name FROM `tabCustomer`), b AS (SELECT name FROM `{t}`) SELECT a.name "
			"FROM a JOIN b ON b.name = a.name"),
		("UNION", f"SELECT name FROM `tabCustomer` UNION SELECT name FROM `{t}`"),
		("UNION ALL", f"SELECT name FROM `tabCustomer` UNION ALL SELECT name FROM `{t}`"),
		("trong ngoặc", f"SELECT * FROM (`{t}`)"),
		("chữ thường", f"SELECT * FROM `{t.lower()}`"),
		("CHỮ HOA", f"SELECT * FROM `{t.upper()}`"),
		("hoa thường lẫn lộn", f"SELECT * FROM `{lan}`"),
		('"…" (ANSI_QUOTES)', f'SELECT * FROM "{t}"'),
		("dấu cách đầu trong `…`", f"SELECT * FROM ` {t}`"),
		("ı không chấm", f"SELECT * FROM `{t.replace('i', 'ı')}`"),
		("chữ toàn khổ", f"SELECT * FROM `{toan_kho(t)}`"),
		("xuống dòng, tab, ';' cuối", f"SELECT\n\t*\nFROM\n\t`{t}`\n;"),
	]


def dang_khac(t: str) -> list:
	"""Cách viết bị chặn bởi luật khác (tiền tố CSDL, chú thích) — vẫn phải bị từ chối."""
	return [
		("tiền tố CSDL `db`.`bảng`", f"SELECT * FROM `{DB}`.`{t}`"),
		("tiền tố CSDL db.`bảng`", f"SELECT * FROM {DB}.`{t}`"),
		("JOIN có tiền tố CSDL", f"SELECT c.name FROM `tabCustomer` c JOIN `{DB}`.`{t}` h ON h.name = c.name"),
		("chú thích /* */ giữa", f"SELECT * FROM /* x */ `{t}`"),
		("chú thích /**/ dính liền", f"SELECT * FROM/**/`{t}`"),
		("chú thích -- cuối", f"SELECT * FROM `{t}` -- x"),
		("chú thích # cuối", f"SELECT * FROM `{t}` # x"),
		("chú thích /*! */ (MariaDB chạy phần trong)", f"SELECT 1 /*!50000 FROM `{t}` */"),
		("chú thích /*M! */", f"SELECT 1 /*M!100100 FROM `{t}` */"),
	]


sai_bang, sai_khac = [], []
for t in T3:
	for mo_ta, q in dang_bang(t):
		ok, ly_do, _sach = sqlguard.check(q)
		if ok or "không được đọc" not in ly_do:
			sai_bang.append((t, mo_ta, ok, ly_do))
	for mo_ta, q in dang_khac(t):
		ok, ly_do, _sach = sqlguard.check(q)
		if ok or not ly_do:
			sai_khac.append((t, mo_ta, ok, ly_do))
c(f"sqlguard.check: ba bảng × {len(dang_bang(T3[0]))} cách viết (FROM / JOIN / truy vấn con / CTE / UNION / `…` / hoa "
	"thường / \"…\" …) → từ chối vì bảng cấm", not sai_bang, sai_bang)
c(f"sqlguard.check: ba bảng × {len(dang_khac(T3[0]))} cách viết có tiền tố CSDL / chú thích → từ chối", not sai_khac,
	sai_khac)
CHINH = ("FROM", "JOIN", "truy vấn con ở FROM", "IN (truy vấn con)", "CTE", "UNION", "hoa thường lẫn lộn")
with tien_to_cu():
	qua = [(t, mo_ta) for t in T3 for mo_ta, q in dang_bang(t) if mo_ta in CHINH and sqlguard.check(q)[0]]
eq("(đột biến) bỏ tiền tố mới: các dạng chính ĐỀU lọt qua check() — tiền tố là thứ chặn", len(qua), 3 * len(CHINH))
HOP_LE = ["SELECT name, customer_name FROM `tabCustomer`", "SELECT 'tabBC Sales History' AS ghi_chu",
	"SELECT COUNT(*) AS n FROM `tabSales Invoice` WHERE docstatus = 1", "SELECT name FROM `tabBC Tet Date`"]
eq("đối chứng: câu hợp lệ (bảng khác, tên bảng cũ nằm trong chuỗi '…') vẫn được nhận",
	[q for q in HOP_LE if not sqlguard.check(q)[0]], [])

KHONG_LO = [FACT, KH, MH, "bc sales history", "BC SALES HISTORY ITEM", "Bc Sales History Customer", "BC Sàles History",
	"BC Sales Hıstory Item", toan_kho("BC") + " Sales History Customer", f" {FACT}", f"{KH}\u00a0", "BC  Sales History",
	"BC\u00a0Sales History Customer", "\u00a0bc sales\thistory  item "]
eq("doctype_allowed: ba DocType (mọi kiểu hoa thường, có dấu, ı, toàn khổ, khoảng trắng / NBSP thừa ở mọi chỗ) → False",
	[d for d in KHONG_LO if sqlguard.doctype_allowed(d) is not False], [])
eq("doctype_allowed: Customer, Sales Invoice, BC Settings, 'BC Sales', 'BC Sales Target' → True (tiền tố không rộng "
	"hơn)",
	[d for d in ("Customer", "Sales Invoice", "BC Settings", "BC Sales", "BC Sales Target")
		if sqlguard.doctype_allowed(d) is not True], [])
CAU = type("C", (), {"buoc": [], "results": []})()
lo_cau_truc = []
for d in KHONG_LO + [f" {FACT} "]:
	kq = qa._get_schema(CAU, "t1", {"doctype": d}, m1, NG)
	if kq.get("is_error") is not True or "không được xem" not in kq.get("content", ""):
		lo_cau_truc.append((d, kq))
eq("công cụ get_schema: ba DocType (mọi cách viết, cả khoảng trắng / NBSP thừa) → lỗi 'không được xem'",
	lo_cau_truc, [])
kq = qa._get_schema(CAU, "t2", {"doctype": "Customer"}, m1, NG)
c("đối chứng: get_schema(Customer) vẫn trả cột", not kq.get("is_error") and "customer_name" in kq.get("content", ""),
	kq)
with tien_to_cu():
	kq = qa._get_schema(CAU, "t3", {"doctype": KH}, m1, NG)
c("(đột biến) bỏ tiền tố mới: get_schema(BC Sales History Customer) trả cột customer_name — tiền tố là thứ chặn",
	not kq.get("is_error") and "customer_name" in kq.get("content", ""), kq)
CAT = qa.catalog()
c("xem_mang: danh mục không có mảng lich-su, không method nào của bc.api.ls / ls_nap",
	"lich-su" not in {s for s, _n in CAT} and not [v for v in CAT.values() if v.split(".")[0] in ("ls", "ls_nap")], CAT)
eq("xem_mang: tham số hist bị từ chối ở mọi khối", [k for k in CAT if qa.check_params(k, {"hist": 1})[0] is not None],
	[])

print("  — MariaDB thật, tài khoản chỉ đọc")
for k in ("bc_ai_ro_user", "bc_ai_ro_password", "db_name", "db_socket"):
	frappe.conf.pop(k, None)
rsql(f"DROP USER IF EXISTS '{RO_U}'@'localhost'")
rsql(f"CREATE USER '{RO_U}'@'localhost' IDENTIFIED BY %s", (RO_PW,))
try:
	rsql(f"GRANT SELECT ON `{DB}`.* TO '{RO_U}'@'localhost'")
	frappe.conf.update({"db_name": DB, "db_socket": SOCK, "bc_ai_ro_user": RO_U, "bc_ai_ro_password": RO_PW})
	with sqlro.ReadOnly() as ro:
		r = ro.select("SELECT name, customer_name FROM `tabCustomer`")
		c("đối chứng: tài khoản chỉ đọc đọc được tabCustomer (22 dòng)", len(r["rows"]) == 22, r)
		lot_ro = []
		for t in T3:
			for mo_ta, q in dang_bang(t):
				if mo_ta not in CHINH:
					continue
				try:
					ro.select(q)
					lot_ro.append((t, mo_ta, "CHẠY ĐƯỢC"))
				except sqlro.SqlRefused as e:
					if "không được đọc" not in str(getattr(e, "reason", "") or e):
						lot_ro.append((t, mo_ta, str(e)))
		eq("ReadOnly.select: ba bảng bị chặn trước khi chạy (FROM / JOIN / truy vấn con / CTE / UNION / hoa thường)",
			lot_ro, [])
		cau = type("C", (), {"buoc": [], "results": [], "ro": ro})()
		kq = qa._run_select(cau, "t1", {"sql": f"SELECT customer_name, customer FROM `tab{KH}`"}, m1, NG)
		c("công cụ run_select trên bảng khách cũ: lỗi 'không được đọc', không có kết quả nào",
			kq.get("is_error") is True and "không được đọc" in kq.get("content", "") and not cau.results, kq)
		kq = qa._run_select(cau, "t2", {"sql": "SELECT name, customer_name FROM `tabCustomer`"}, m1, NG)
		o = json.loads(kq.get("content") or "{}") if not kq.get("is_error") else {}
		c("đối chứng: run_select trên tabCustomer chạy, mọi ô tên → mã KH",
			len(o.get("rows") or []) == 22 and all(re.fullmatch(r"KH#\d{4}", v) for r in o["rows"] for v in r), kq)
		with tien_to_cu():
			try:
				r = ro.select(f"SELECT COUNT(*) AS n FROM `tab{KH}`")
			except sqlro.SqlRefused as e:
				r = {"loi": str(e)}
		eq("(đột biến) bỏ tiền tố mới: tài khoản chỉ đọc ĐỌC ĐƯỢC bảng khách cũ (phân hệ BC qua luật 4b) — tiền tố là "
			"lớp chặn", r.get("rows"), [[30]])
finally:
	rsql(f"DROP USER IF EXISTS '{RO_U}'@'localhost'")
	for k in ("bc_ai_ro_user", "bc_ai_ro_password", "db_name", "db_socket"):
		frappe.conf.pop(k, None)
c(f"tài khoản {RO_U} đã xoá", not rsql("SELECT 1 FROM mysql.user WHERE user = %s", (RO_U,)))

print("  — thiếu cột / thiếu bảng (chưa bench migrate, DocType bị xoá)")
# Trước khi mất cột tên, một dòng còn trỏ tới khách đã xoá: không có tên thì không có gì để che, mã treo không đẻ ra mã.
frappe.db.sql(f"UPDATE `tab{KH}` SET customer = %s WHERE customer = %s", (TREO, "Khách thử 003"))
c("(tiền đề) có một dòng treo", len(frappe.db.sql(f"SELECT name FROM `tab{KH}` WHERE customer = %s", (TREO,))) == 1)
drop_column(KH, "customer_name")
m_tc, loi_sql = ghi_loi_sql(redact.build)
eq("thiếu cột customer_name: dòng đã nối vô hại, dòng treo không thêm mã → mã giả y như khi chưa có số cũ; không câu "
	"SQL nào hỏng", (anh(m_tc), loi_sql), (M0, []))
drop_column(KH, "customer")
m_tc, loi_sql = ghi_loi_sql(redact.build)
eq("thiếu cả cột customer: bỏ nguồn, không câu SQL nào hỏng → như khi chưa có số cũ", (anh(m_tc), loi_sql), (M0, []))
for b in BA_BANG:
	drop_doctype(b)
n0 = len(frappe.db.queries)
eq("thiếu cả ba bảng: không lỗi, mã giả y như khi chưa có số cũ", anh(redact.build()), M0)
c("… không câu nào đọc bảng khách cũ", not [q for q in frappe.db.queries[n0:] if f"`tab{KH}`" in str(q)])


# ═══ D. Bộ gom số ═══════════════════════════════════════════════════════════
print("\nD. Bộ gom số: đúng 26 lời gọi, không hist; nạp + bật số cũ → gói số y hệt")


def ghi_lai(viec):
	"""viec() với mọi method của GOI và mọi hàm công khai của bc.api.ls / ls_nap thay bằng máy ghi GỌI TIẾP hàm thật
	→ (kết quả, [(độ sâu, module, method, args, kwargs)], {(module, method): hàm thật})."""
	so, sau, goc = [], [0], {}
	dich = {(m, f) for m, f, _kw in GOI}
	for m in ("ls", "ls_nap"):
		mod = importlib.import_module(f"bc.api.{m}")
		dich |= {(m, f) for f, v in vars(mod).items() if inspect.isfunction(v) and not f.startswith("_")
			and v.__module__ == mod.__name__}
	for m, f in sorted(dich):
		mod = importlib.import_module(f"bc.api.{m}")
		goc[(m, f)] = getattr(mod, f)

		def boc(*a, _m=m, _f=f, _fn=goc[(m, f)], **kw):
			so.append((sau[0], _m, _f, a, dict(kw)))
			sau[0] += 1
			try:
				return _fn(*a, **kw)
			finally:
				sau[0] -= 1
		setattr(mod, f, boc)
	try:
		kq = viec()
	finally:
		for (m, f), fn in goc.items():
			setattr(importlib.import_module(f"bc.api.{m}"), f, fn)
	return kq, so, goc


def co_hist(goi, goc) -> list:
	"""Lời gọi có truyền hist (theo tên hoặc theo vị trí — gắn vào chữ ký thật)."""
	out = []
	for sau, m, f, a, kw in goi:
		try:
			da = inspect.signature(goc[(m, f)]).bind_partial(*a, **kw).arguments
		except TypeError:
			da = kw
		if "hist" in da:
			out.append((sau, m, f, da["hist"]))
	return out


def khoi_loi(pack) -> list:
	return sorted(f"{s}.{n}" for s, d in pack.items() for n, p in d.items() if isinstance(p, dict) and p.get("_error"))


def khac(a, b) -> list:
	return sorted(f"{s}.{n}" for s in set(a) | set(b) for n in set(a.get(s, {})) | set(b.get(s, {}))
		if js(a.get(s, {}).get(n)) != js(b.get(s, {}).get(n)))


import seed_ui2  # noqa: E402,F401  (reset + seed SX, công nợ, ATTP, vận chuyển, nhân sự, bán hàng)

co_khach = {r[0] for r in frappe.db.sql("SELECT name FROM `tabCustomer`")}
co_hang = {r[0] for r in frappe.db.sql("SELECT name FROM `tabItem`")}
co_nhom = {r[0] for r in frappe.db.sql("SELECT name FROM `tabCustomer Group`")}
co_nhom_hang = {r[0] for r in frappe.db.sql("SELECT name FROM `tabItem Group`")}
c("(tiền đề) seed gộp: đủ nhóm khách của ls_fixture, không trùng tên khách / mã hàng của ls_fixture",
	set(F.NHOM_KHACH_SONG) <= co_nhom and not co_khach & {k["name"] for k in F.SONG_KHACH}
	and not co_hang & {h["name"] for h in F.SONG_HANG})
for k in F.SONG_KHACH:
	insert("Customer", **k)
for g in NHOM_HANG:
	if g not in co_nhom_hang:
		insert("Item Group", name=g, item_group_name=g)
for h in F.SONG_HANG:
	insert("Item", item_code=h["name"], **h)
frappe.cache().store.clear()
frappe.set_user("Administrator")
c("(tiền đề) ba bảng số cũ có, rỗng; số cũ chưa dùng được", all(frappe.db.table_exists(b) for b in BA_BANG)
	and frappe.db.sql(f"SELECT COUNT(*) FROM `tab{FACT}`")[0][0] == 0 and not _ls.available())
A1, so_a1, goc_a = ghi_lai(lambda: collect.build(TODAY))
A2, _so, _goc = ghi_lai(lambda: collect.build(TODAY))
c("(đối chứng) hai lượt gom khi chưa có số cũ: gói giống hệt — gói số tất định, phép so dưới đây có nghĩa",
	A1 == A2 and js(A1) == js(A2), khac(A1, A2))
loi = khoi_loi(A1)
c(f"(tiền đề) gói đủ 26 khối; các khối bán hàng có số thật (khối _error: {loi or 'không'})",
	sum(len(d) for d in A1.values()) == 26 and not [x for x in loi if x.split(".")[0] in BAN_HANG], loi)
eq("chưa có số cũ: đúng 26 lời gọi của bảng viết tay, theo thứ tự, refresh=1, tham số theo tên",
	[(m, f, a, kw) for sau, m, f, a, kw in so_a1 if sau == 0], MONG_GOI)

kq = nap()
c("nạp lần đầu: 3249 dòng; các báo cáo dùng số cũ luôn (ls_in_reports = 1; _ls.in_reports() đúng)", kq["rows"] == 3249
	and _ls.in_reports() and frappe.db.get_single_value("BC Settings", "ls_in_reports") in (1, "1"), kq)
B, so_b, goc_b = ghi_lai(lambda: collect.build(TODAY))
eq("đã nạp + bật số cũ: vẫn đúng 26 lời gọi ấy (không thêm, không đổi tham số)",
	[(m, f, a, kw) for sau, m, f, a, kw in so_b if sau == 0], MONG_GOI)
eq("không lời gọi nào (kể cả gọi lồng bên trong) truyền hist", co_hist(so_a1, goc_a) + co_hist(so_b, goc_b), [])
eq("không gọi API Lịch sử bán hàng (bc.api.ls / ls_nap) ở bất kỳ độ sâu nào",
	[(sau, m, f) for sau, m, f, _a, _kw in so_a1 + so_b if m in ("ls", "ls_nap")], [])
c("gói số khi đã nạp + bật số cũ GIỐNG HỆT gói khi chưa có số cũ (cùng seed, cùng đồng hồ giả)",
	B == A1 and js(B) == js(A1), khac(A1, B))


# ═══ E. Đề bài đầu-cuối ═════════════════════════════════════════════════════
print("\nE. Đề bài đầu-cuối: có số cũ, có khách cũ mang tên nhãn → chỉ khác mã giả dưới khoá đối tác")
NHOM_MT, TINH_THU = "Chuỗi thử nghiệm", "Hải Phòng"
CHUOI_THU = "Sao Thử Mart"          # chuỗi của khách siêu thị trong seed
# Khách cũ đổi tên thành nhãn CÓ THẬT trong đề bài: kênh, tỉnh, Customer Group (nhóm MT của màn Công nợ), Item Group;
# "NPP" cho một khách cũ ĐÃ nối ("Khách thử 001").
NHAN_E = {"Siêu thị thử 04": "Du lịch", "Showroom thử 04": "Khác", "Lữ hành thử 04": TINH_THU,
	"NPP Thử Nghiệm E": NHOM_MT, "NPP Thử Nghiệm H": "Hàng Tết", "Khách thử 001": "NPP"}
KHOA_DT = {*KHOA_KHACH, "supplier", "supplier_name", "supplier_id", "ncc", "nha_cung_cap"}
BANG_AI = ("BC AI Run", "BC AI Insight", "BC AI Brief", "Error Log")


def dung_p2() -> dict:
	"""Chạy phần DỰNG của test_ai_p2_e2e (seed gộp, chứng từ kiểm soát, 60 ngày KPI, mô hình giả chép đề bài vào GOI)
	trong không gian tên riêng → không gian tên đó."""
	duong = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_ai_p2_e2e.py")
	with open(duong, encoding="utf-8") as fh:
		dong = fh.read().splitlines(keepends=True)
	het = next(i for i, ln in enumerate(dong) if ln.startswith("# Danh sách cấm trong mọi đề bài"))
	sys.modules.pop("seed_ui2", None)      # phần D đã nạp module này: bỏ để nó dựng lại DB
	g = {"__name__": "p2setup", "__file__": duong}
	with contextlib.redirect_stdout(io.StringIO()):
		exec(compile("".join(dong[:het]), duong, "exec"), g)
	return g


def luot() -> tuple:
	"""Một lượt ngày (người viết + phản biện) rồi bản tin tuần, tháng → (gói số, [(loại, nhà cung cấp, mô hình, system,
	đề bài, {mã giả: tên} của Mask đã che đề bài ấy)], trạng thái). Xoá mọi dòng lượt chạy vừa ghi: lượt sau bắt đầu y
	như lượt này."""
	def ten_dong():
		return {b: {r[0] for r in frappe.db.sql(f"SELECT name FROM `tab{b}`")} for b in BANG_AI}

	def build(*a, **kw):
		ban.append(goc_build(*a, **kw))
		return ban[-1]

	def goi(*a, **kw):
		ra = goc_goi(*a, **kw)
		ten_ma.append(dict(ban[-1]._ten))
		return ra

	ban, ten_ma, goc_build, goc_goi = [], [], redact.build, llm.call
	frappe.cache().store.clear()
	P2["GOI"].clear()
	truoc = ten_dong()
	redact.build, llm.call = build, goi
	try:
		tt = [pipeline.run_daily().get("status")]
		# Một nhận định trong kỳ có tiêu đề nhắc cả nhãn kênh lẫn tên khách: bản tin che tiêu đề bằng chế độ ngặt.
		frappe.db.sql("UPDATE `tabBC AI Insight` SET rule_title = %s, first_seen = '2026-10-21 05:30:00' "
			"WHERE signal_key = 'gia.ban_lech'", (f"Kênh Du lịch bán thấp giá cho {P2['KH_TEN']}",))
		tt += [brief.run_brief("tuan").get("status"), brief.run_brief("thang").get("status")]
	finally:
		redact.build, llm.call = goc_build, goc_goi
	tt.append(len(ten_dong()["Error Log"] - truoc["Error Log"]))
	de = [(g["kind"], g["provider"], g["model"], g["system"], g["obj"], t) for g, t in zip(P2["GOI"], ten_ma)]
	for b, co in ten_dong().items():
		for n in co - truoc[b]:
			frappe.db.sql(f"DELETE FROM `tab{b}` WHERE name = %s", (n,))
	return collect.build(TODAY), de, tt


def mo_khoa(de: list) -> list:
	"""Các đề bài, mã giả DƯỚI KHOÁ ĐỐI TÁC đổi về tên (theo Mask của chính lượt gọi ấy); mọi chỗ khác để nguyên."""
	def di(x, key, ten):
		if isinstance(x, dict):
			return {k: di(v, k, ten) for k, v in x.items()}
		if isinstance(x, list):
			return [di(v, key, ten) for v in x]
		return ten.get(x, x) if key in KHOA_DT and isinstance(x, str) else x

	return [(*d[:4], di(d[4], None, d[5])) for d in de]


def khac_de(a, b, duong: str = "") -> list:
	"""[(đường dẫn, a, b)] mọi chỗ khác nhau của hai cây JSON (kể cả thứ tự khoá, kiểu số)."""
	if isinstance(a, dict) and isinstance(b, dict) and list(a) == list(b):
		return [x for k in a for x in khac_de(a[k], b[k], f"{duong}.{k}")]
	if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
		return [x for i, (u, v) in enumerate(zip(a, b)) for x in khac_de(u, v, f"{duong}[{i}]")]
	return [] if type(a) is type(b) and a == b else [(duong, a, b)]


def doi_ma(cu: list, moi: list) -> set:
	"""Mọi chỗ khác nhau của hai bộ đề bài: {(khoá, số bậc lùi của mã, tên mà mã mới hoàn nguyên ra)}; chỗ không phải
	hai mã khách → (khoá, chữ cũ, chữ mới)."""
	ra = set()
	for duong, a, b in khac_de([d[:5] for d in cu], [d[:5] for d in moi]):
		khoa, lan = duong.rsplit(".", 1)[-1], re.match(r"\[(\d+)\]", duong)
		if lan and all(isinstance(x, str) and re.fullmatch(r"KH#\d+", x) for x in (a, b)):
			ra.add((khoa, int(b[3:]) - int(a[3:]), moi[int(lan.group(1))][5].get(b)))
		else:
			ra.add((khoa, str(a), str(b)))
	return ra


def nhan_trong(de: list, loai: str) -> set:
	"""Tên nhãn của NHAN_E đứng NGUYÊN chuỗi, không dưới khoá đối tác, trong đề bài loại đó."""
	ra = set()

	def di(x, key):
		if isinstance(x, dict):
			for k, v in x.items():
				di(v, k)
		elif isinstance(x, list):
			for v in x:
				di(v, key)
		elif isinstance(x, str) and key not in KHOA_DT and x in NHAN_E.values():
			ra.add(x)

	for d in de:
		if d[0] == loai:
			di(d[4], None)
	return ra


def tieu_de(de: list) -> list:
	"""Tiêu đề nhận định nhắc kênh trong đề bài bản tin."""
	return [n["tieu_de"] for d in de if d[0] == "ban_tin" for n in d[4]["nhan_dinh"] if n["tieu_de"].startswith("Kênh ")]


P2 = dung_p2()
from bc.ai import brief, llm, pipeline  # noqa: E402

c("(tiền đề) phần dựng của test_ai_p2_e2e chạy được, chưa lượt gọi mô hình nào", P2["c"].bad == 0 and P2["c"].ok > 0
	and P2["GOI"] == [])
nguoi_goi = frappe.session.user
frappe.set_user("Administrator")
co_nhom_hang = {r[0] for r in frappe.db.sql("SELECT name FROM `tabItem Group`")}
for k in F.SONG_KHACH:
	insert("Customer", **k)
for g in NHOM_HANG:
	if g not in co_nhom_hang:
		insert("Item Group", name=g, item_group_name=g)
for h in F.SONG_HANG:
	insert("Item", item_code=h["name"], **h)
# Nhóm MT của màn Công nợ mang tên riêng; khách siêu thị của seed vào nhóm ấy, thuộc chuỗi CHUOI_THU.
insert("Customer Group", name=NHOM_MT, customer_group_name=NHOM_MT, lft=98, rgt=99)
single("Ketoan Portal Settings", mt_customer_group=NHOM_MT)
frappe.db.sql("UPDATE `tabCustomer` SET customer_group = %s, custom_mt_chain = %s WHERE name = %s", (NHOM_MT, CHUOI_THU,
	"COOP-1"))
frappe.db.sql("UPDATE `tabMT Payment Advice` SET chain = %s", (CHUOI_THU,))
frappe.db.sql("UPDATE `tabSales Invoice` SET `custom_tỉnh` = %s WHERE customer = %s", (TINH_THU, "Lữ hành Sao"))
frappe.session.user = nguoi_goi
goi_a, de_a, tt_a = luot()
_g, de_a2, _tt = luot()
frappe.set_user("Administrator")
kq = nap()
bat = _ls.in_reports()
frappe.session.user = nguoi_goi
goc_nhan = redact._nhan_bao_cao
with khach_cu(NHAN_E):
	goi_b, de_b, tt_b = luot()
	me = redact.build()
	redact._nhan_bao_cao = set           # đột biến: không biết nhãn nào
	try:
		_g, de_dt, _tt = luot()
	finally:
		redact._nhan_bao_cao = goc_nhan
loai_a = [d[0] for d in de_a]
c("(tiền đề) mỗi lượt chạy trọn, không Error Log; có đề bài người viết, phản biện, bản tin tuần và tháng; số cũ đã nạp "
	"và bật", tt_a == tt_b == ["ok", "ok", "ok", 0] and loai_a.count("viet") >= 5 and loai_a.count("phan_bien") >= 3
	and loai_a.count("ban_tin") == 2 and kq["rows"] == 3249 and bat, (tt_a, tt_b, loai_a))
eq("(đối chứng) hai lượt khi chưa có số cũ: mọi đề bài giống hệt — phép so dưới đây có nghĩa", khac_de(de_a, de_a2), [])
eq("(tiền đề) cả sáu nhãn có thật trong đề bài người viết; ít nhất ba nhãn trong đề bài phản biện",
	(nhan_trong(de_a, "viet"), nhan_trong(de_a, "phan_bien") >= {"Du lịch", "NPP", NHOM_MT}), (set(NHAN_E.values()), True))
c("(tiền đề) tiêu đề nhắc kênh và khách có trong đề bài bản tin: nhãn đọc được, tên khách là mã", tieu_de(de_a)
	and all(re.fullmatch(r"Kênh Du lịch bán thấp giá cho KH#\d{4}", t) for t in tieu_de(de_a)), tieu_de(de_a))
c("gói số khi khách cũ mang tên nhãn GIỐNG HỆT gói khi chưa có số cũ", js(goi_b) == js(goi_a), khac(goi_a, goi_b))
eq("mọi đề bài (người viết, phản biện, bản tin) GIỐNG HỆT lượt chưa có số cũ trừ mã giả dưới khoá đối tác, mà mã nào "
	"cũng hoàn nguyên ra cùng tên", khac_de(mo_khoa(de_a), mo_khoa(de_b))[:6], [])
# Tên chuỗi (không có hồ sơ khách) đánh số chung với mười tên cũ chưa nối theo chuỗi tăng dần. Viết tay: tám tên đứng
# trước "Sao…" ("Chuỗi…", "Du lịch", "Hàng…", "Hải…", "Khác", hai "Khách thử…", "SHOWROOM…"), hai "Siêu thị…" đứng sau.
eq("… chỗ đổi mã duy nhất là tên chuỗi MT; khách đang dùng giữ mã ở mọi đề bài", doi_ma(de_a, de_b),
	{("chain", 8, CHUOI_THU)})
thanh_ma = {a for _d, a, b in khac_de(mo_khoa(de_a), mo_khoa(de_dt)) if isinstance(b, str)
	and re.fullmatch(r"KH#\d{4}", b)}
c("(đột biến) không biết nhãn: bốn nhãn dài trong đề bài, và 'Du lịch' trong tiêu đề bản tin, thành mã khách; hai nhãn "
	"một từ ngắn thì không (luật tên ngắn)", thanh_ma & set(NHAN_E.values()) == set(NHAN_E.values()) - {"NPP", "Khác"}
	and tieu_de(de_dt)
	and all(re.fullmatch(r"Kênh KH#\d{4} bán thấp giá cho KH#\d{4}", t) for t in tieu_de(de_dt)),
	(thanh_ma, tieu_de(de_dt)))
chu_de = js([d[3:5] for d in de_b])
eq("không tên khách cũ nào khác trong đề bài", [t for t in CU if t not in NHAN_E and t in chu_de], [])
eq("khách cũ mang tên nhãn vẫn bị che dưới khoá khách; hoàn nguyên ra đúng tên (đã nối → tên khách đang dùng)",
	{t: me._ten.get(me.mask({"customer": t})["customer"]) for t in NHAN_E.values()},
	{**{t: t for t in NHAN_E.values()}, "NPP": "Khách thử 001"})
ma_dn = me.mask({"customer": "Khách thử Đà Nẵng 01"})["customer"]
eq("câu hỏi nhắc nhãn và một khách cũ khác: nhãn giữ nguyên, khách cũ thành mã",
	(me._ten.get(ma_dn), qa._che(f"Kênh du lịch ở {TINH_THU}, hàng tết: Khách thử Đà Nẵng 01 mua gì?", me, NG)),
	("Khách thử Đà Nẵng 01", f"Kênh du lịch ở {TINH_THU}, hàng tết: {ma_dn} mua gì?"))

shutil.rmtree(TMP, ignore_errors=True)
c("thư mục tạm đã xoá; không lượt nào ra mạng", not os.path.exists(TMP) and not CHAN and not P2["MANG"],
	(CHAN, P2["MANG"]))
c.done()

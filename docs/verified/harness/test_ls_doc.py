"""Lịch sử bán hàng — phần THUẦN: bộ đọc file "bảng phân tích cũ" (bc.api._ls_doc), chuẩn hoá + khớp tên
(bc.api._ls_khop) và bộ thử giả (ls_fixture). KHÔNG cần MariaDB, không cần frappe, không ra mạng.

Số kỳ vọng: viết tay, hoặc tính lại từ DÒNG TRẦN của ls_fixture bằng hàm nhỏ riêng ở đây (tong, theo_thang,
moc_tay; luật "bán đều" viết lại ngây thơ ở ls_fixture) — không bao giờ lấy từ chính hàm đang thử.

0. Kiểm tĩnh: hai module chỉ import thư viện chuẩn (không frappe), không đọc thuộc tính trùng tên method của dict,
   nạp được khi `import frappe` bị chặn.
A. Vòng khép kín: bộ mặc định → file .html / .json / .json có BOM (thư mục tạm) → tach_raw → giai_ma: dòng giải
   ra == dòng trần, danh mục, tổng, theo tháng, mốc gợi ý. Khối RAW "vi mô" MÃ HOÁ TAY (giải tay từng dòng) neo cả
   bộ giải mã lẫn bộ mã hoá của ls_fixture. 150 bộ ngẫu nhiên có hạt giống.
B. tach_raw — chữ trong file và quyết định cho từng tình huống (ghi ở docstring của _ls_doc): không có RAW; hai
   khối RAW; rác sau đối tượng; "const RAW =" có khoảng trắng; RAW nằm trong trang lớn; mồi nhử; bytes / BOM.
C. giai_ma — MỌI luật kiểm của đặc tả §5.1, mỗi luật ít nhất một file hỏng. Mỗi ca lỗi được soát bằng máy: là
   LoiFile (ValueError), mở đầu "File không đúng: ", nêu đúng KHOÁ + VỊ TRÍ, và KHÔNG chứa tên khách / mã hàng /
   tên hàng / nhãn nào của file hay chuỗi "độc" vừa cài vào.
D. Mốc gợi ý (đặc tả §3.1): tháng CUỐI bán đều — bán ra và số dòng đều ≥ 10 % trung vị của chúng trên các tháng có
   bán ra > 0 (một dòng to tiền không làm nên tháng bán đều). thang_ban_deu có / không có "rows"; thang_dau_deu: tháng
   một hệ thống BẮT ĐẦU bán đều — ca viết tay (dòng lẻ quá sớm, tháng chạy thử, hệ thống mới vừa chạy một tháng) và
   6.000 bộ ngẫu nhiên so với bản tính bằng phân số.
E. Tốc độ: 150.000 dòng (cỡ file thật) tách + giải mã dưới 5 giây CPU; 300.000 dòng cũng vậy.
F. n1 / n2 / z / la_ma_gia: bảng viết tay + tính chất (bất động, không phụ thuộc hoa thường / NFC-NFD / khoảng trắng).
G. Luật khớp (đặc tả §4.1) với kỳ vọng viết tay: Lan / Lân, cặp trùng khoá, hai khoá tới một bản ghi, ưu tiên
   bước, mã giả, tên rỗng, tên không chuẩn NFC, bản ghi đang dùng bị TRANH (luật (d) bản chặt: bị chặn ở mọi bước
   sau), và bảng KHOP_KHACH / KHOP_HANG của ls_fixture. Rồi 8.000 bộ ngẫu nhiên (mỗi bộ chạy thêm một lần với thứ tự
   đầu vào bị xáo) đối chiếu với bản viết lại NGÂY THƠ của §4.1 (vòng lặp lồng, chép thẳng từ câu chữ). Sau đó luật
   GIỮ liên kết đang có (chot_khach / chot_hang): bảng ví dụ viết tay (đổi tên, gộp, trùng tên, khớp lỏng rồi có tên
   đúng, đích bị xoá, sửa tay, mã giả) và 8.000 bộ ngẫu nhiên so với bản ngây thơ; khớp lại lần hai không đổi gì.
H. ls_fixture giữ đúng lời hứa trong docstring của nó (số tròn, chia hết theo ngày, hàng Tết theo mùa, tên giả…);
   TINH_MOI viết tay khớp bc.api._provinces.resolve.

Chạy: python3 -B test_ls_doc.py      (BC_APP_ROOT=<bản sao> để soát một bản khác)
"""
import ast
import atexit
import copy
import importlib.util
import json
import os
import random
import shutil
import sys
import tempfile
import time
import types
import unicodedata
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from paths import BC_ROOT  # noqa: E402

sys.path.insert(0, BC_ROOT)
import bc.api._ls_doc as D  # noqa: E402
import bc.api._ls_khop as K  # noqa: E402
import ls_fixture as F  # noqa: E402

KHONG_FRAPPE = "frappe" not in sys.modules  # ghi lại NGAY sau khi nạp ba module: không cái nào kéo frappe theo


class Check:
	def __init__(self):
		self.ok = self.bad = 0

	def __call__(self, label, cond, detail=""):
		if cond:
			self.ok += 1
			print(f"  ✓ {label}")
		else:
			self.bad += 1
			print(f"  ✗ {label}  {detail}")

	def done(self):
		print(f"\n{self.ok} đạt, {self.bad} trượt")
		sys.exit(1 if self.bad else 0)


c = Check()
TMP = tempfile.mkdtemp(prefix="bc_ls_doc_")
atexit.register(shutil.rmtree, TMP, True)
API = os.path.join(BC_ROOT, "bc", "api")
NFC, NFD = (lambda s: unicodedata.normalize("NFC", s)), (lambda s: unicodedata.normalize("NFD", s))


# ═══ Hàm kỳ vọng ĐỘC LẬP (không dùng _ls_doc) ═══════════════════════════════
def tong(rows) -> dict:
	return {"rows": len(rows), "sales": sum(r["sales"] for r in rows), "returns": sum(r["returns"] for r in rows),
		"net": sum(r["net"] for r in rows), "qty": sum(r["qty"] for r in rows), "cartons": sum(r["cartons"] for r in rows)}


def theo_thang(rows, months) -> list:
	ra = {t: {"month": t, "sales": 0, "returns": 0, "net": 0, "qty": 0, "rows": 0} for t in months}
	for r in rows:
		x = ra[r["month"]]
		for k in ("sales", "returns", "net", "qty"):
			x[k] += r[k]
		x["rows"] += 1
	return [ra[t] for t in months]


def moc_tay(rows, months):
	"""Mốc gợi ý của một file tính từ dòng trần (luật viết lại ở ls_fixture): tháng CUỐI bán đều."""
	return (F.thang_deu(*F.theo_thang(rows)) or [None])[-1]


def dong_tu(kq) -> list:
	"""Kết quả giai_ma → dòng trần cùng dạng với ls_fixture (để so == với "rows")."""
	T, KH, MA = kq["months"], kq["customers"], kq["items"]
	return [{"month": T[m], "customer": KH[k]["name"], "item": MA[i]["code"], "sales": s, "returns": r, "net": s - r,
		"qty": q, "cartons": t} for m, k, i, s, r, q, t in kq["facts"]]


# ═══ Soát một ca lỗi bằng máy ════════════════════════════════════════════════
def gia_tri(raw) -> set:
	"""Mọi chuỗi "của file" dài ≥ 3 ký tự: tên khách, mã hàng, tên hàng, nhãn nhóm / tỉnh, tháng."""
	ra = set()
	if isinstance(raw, dict):
		for khoa in ("custs", "items", "item_n", "grps", "tinhs", "nhoms", "months"):
			v = raw.get(khoa)
			if isinstance(v, list):
				ra.update(x for x in v if isinstance(x, str) and len(x.strip()) >= 3)
	return ra


def soat(ham, doi, chua=(), doc=(), dung=None) -> str:
	"""ham(doi) PHẢI ném LoiFile "sạch": mở đầu "File không đúng: ", có đủ các đoạn `chua` (khoá + vị trí), không
	chứa giá trị nào của file (gia_tri) hay chuỗi độc `doc`; `dung` = cả thông báo phải đúng từng chữ.
	Trả "" khi đạt, mô tả chỗ sai khi không."""
	try:
		ham(doi)
	except D.LoiFile as e:
		tb = str(e)
	except Exception as e:  # noqa: BLE001
		return f"ném {type(e).__name__} chứ không phải LoiFile"
	else:
		return "không ném lỗi"
	if not tb.startswith("File không đúng: "):
		return f"không mở đầu bằng 'File không đúng: ': {tb!r}"
	thieu = [x for x in chua if x not in tb]
	if thieu:
		return f"thông báo thiếu {thieu}: {tb!r}"
	lo = [x for x in sorted(gia_tri(doi) | {str(x) for x in doc}) if x and x in tb]
	if lo:
		return f"thông báo LỘ giá trị của file {lo!r}: {tb!r}"
	if dung is not None and tb != dung:
		return f"thông báo khác mong đợi: {tb!r}"
	return ""


def loi(nhan, ham, doi, *chua, doc=(), dung=None):
	p = soat(ham, doi, chua, doc, dung)
	c(nhan, not p, p)


def chay(ham, *a):
	"""→ (kết quả, None) hoặc (None, ngoại lệ) — cho các ca PHẢI chạy được."""
	try:
		return ham(*a), None
	except Exception as e:  # noqa: BLE001
		return None, e


def duoc(nhan, ham, doi, kiem=None):
	"""ham(doi) phải chạy được; `kiem(kết quả)` (nếu có) phải đúng."""
	kq, e = chay(ham, doi)
	c(nhan, e is None and (kiem is None or kiem(kq)), f"{type(e).__name__}: {e}" if e else "kết quả không như mong đợi")
	return kq


def gan(raw, *duong_va_gt):
	"""gan(raw, "custs", 7, "x") ≡ raw["custs"][7] = "x"."""
	*duong, khoa, gt = duong_va_gt
	o = raw
	for k in duong:
		o = o[k]
	o[khoa] = gt


def so(raw, khoa, vt, chu):
	"""Đổi số thứ `vt` của dãy F[khoa] thành chữ `chu`."""
	ds = raw["F"][khoa].split(",")
	ds[vt] = chu
	raw["F"][khoa] = ",".join(ds)


# ═══ 0. Kiểm tĩnh hai module thuần ═══════════════════════════════════════════
print("0. Kiểm tĩnh")
c("LoiFile là ValueError (đặc tả: thông báo ValueError tiếng Việt)", issubclass(D.LoiFile, ValueError))
c("nạp _ls_doc, _ls_khop, ls_fixture không kéo theo frappe", KHONG_FRAPPE)
c("module đang thử lấy từ BC_ROOT", os.path.samefile(D.__file__, os.path.join(API, "_ls_doc.py"))
	and os.path.samefile(K.__file__, os.path.join(API, "_ls_khop.py")), (D.__file__, K.__file__))
CHUAN = {"_ls_doc.py": {"__future__", "json", "re"}, "_ls_khop.py": {"__future__", "unicodedata", "collections"}}
PP_DICT = {"items", "keys", "values", "get", "copy", "pop", "popitem", "update", "clear", "setdefault", "fromkeys"}
for ten, cho_phep in CHUAN.items():
	duong = os.path.join(API, ten)
	with open(duong, encoding="utf-8") as f:
		nguon = f.read()
	cay = ast.parse(nguon)
	nhap = set()
	for nut in ast.walk(cay):
		if isinstance(nut, ast.Import):
			nhap.update(a.name.split(".")[0] for a in nut.names)
		elif isinstance(nut, ast.ImportFrom):
			nhap.add("." * nut.level + (nut.module or "").split(".")[0])
	c(f"{ten}: chỉ import {sorted(cho_phep)} — không frappe, không module nào khác của bc", nhap <= cho_phep,
		sorted(nhap - cho_phep))
	goi = {n.func.id for n in ast.walk(cay) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
	cam = goi & {"__import__", "eval", "exec", "compile", "open", "print", "input", "breakpoint"}
	c(f"{ten}: không import động / eval / exec / open / print", not cam, sorted(cam))
	cha = {con: n for n in ast.walk(cay) for con in ast.iter_child_nodes(n)}
	doc_tt = [f"dòng {n.lineno}: .{n.attr}" for n in ast.walk(cay) if isinstance(n, ast.Attribute) and n.attr in PP_DICT
		and not (isinstance(cha.get(n), ast.Call) and cha[n].func is n)]
	c(f"{ten}: không đọc thuộc tính trùng tên method của dict mà không gọi", not doc_tt, doc_tt)
	c(f"{ten}: không có ba ký tự s, k, gạch nối đứng liền nhau", "s" + "k" + "-" not in nguon)
	# Nạp riêng file với `import frappe` bị chặn (sys.modules["frappe"] = None → ImportError)
	giu = sys.modules.get("frappe", "<không có>")
	sys.modules["frappe"] = None
	try:
		spec = importlib.util.spec_from_file_location("_ls_thu_rieng", duong)
		spec.loader.exec_module(importlib.util.module_from_spec(spec))
		nap = ""
	except Exception as e:  # noqa: BLE001
		nap = f"{type(e).__name__}: {e}"
	finally:
		if giu == "<không có>":
			del sys.modules["frappe"]
		else:
			sys.modules["frappe"] = giu
	c(f"{ten}: nạp được khi import frappe bị chặn", not nap, nap)
c("giới hạn đúng đặc tả §5.1: 2.000.000 dòng, 200.000 khách, 50.000 mã, 600 tháng; tên 200, mã 140 ký tự",
	(D.GH_DONG, D.GH_KHACH, D.GH_MA, D.GH_THANG, D.DAI_TEN, D.DAI_MA) == (2_000_000, 200_000, 50_000, 600, 200, 140))
c("câu báo 'không thấy khối RAW' đúng từng chữ của đặc tả",
	D.KHONG_THAY == "File không đúng: không thấy khối dữ liệu RAW của bảng phân tích cũ.")

# ═══ A. Vòng khép kín ════════════════════════════════════════════════════════
print("A. Vòng khép kín: bộ mặc định qua file .html / .json / .json có BOM")
B = F.du_lieu()
GOC, ROWS = B["raw"], B["rows"]
N = len(ROWS)
GOC_SAO = copy.deepcopy(GOC)
p_html = F.ghi_html(GOC, TMP)
p_json = F.ghi_json(GOC, TMP)
p_bom = F.ghi_json(GOC, TMP, ten="bang_cu_thu_bom.json", bom=True)


def doc_bytes(p):
	with open(p, "rb") as f:
		return f.read()


def doc_chu(p, bang_ma="utf-8"):
	with open(p, encoding=bang_ma, newline="") as f:
		return f.read()


BOM = b"\xef\xbb\xbf"
c("ba file nằm trong thư mục tạm, ngoài repo", all(os.path.dirname(p) == TMP for p in (p_html, p_json, p_bom))
	and not os.path.realpath(TMP).startswith(os.path.realpath(BC_ROOT) + os.sep))
c("file .json có BOM mở đầu bằng EF BB BF; hai file kia thì không", doc_bytes(p_bom).startswith(BOM)
	and not doc_bytes(p_json).startswith(BOM) and not doc_bytes(p_html).startswith(BOM))
c("hai file .json chỉ khác nhau ở BOM", doc_bytes(p_bom) == BOM + doc_bytes(p_json))
trang = doc_chu(p_html)
dong_raw = [ln for ln in trang.split("\n") if ln.startswith("<script>const RAW={")]
c("trang .html dáng như file thật: khối RAW nằm trọn trên MỘT dòng `<script>const RAW={…};</script>`, giữa các thẻ"
	" script và chữ khác", len(dong_raw) == 1 and dong_raw[0].endswith("};</script>")
	and json.loads(dong_raw[0][len("<script>const RAW="):-len(";</script>")]) == GOC
	and trang.count("<script") >= 4 and trang.index(dong_raw[0]) > 300 and not trang.endswith(dong_raw[0]))
c("trang .html do trang_html() dựng đúng bằng file ghi_html() ghi ra", F.trang_html(GOC) == trang)

for nhan, p in (("html", p_html), ("json", p_json), ("json có BOM", p_bom)):
	cach = {"bytes": doc_bytes(p), "chữ utf-8": doc_chu(p), "chữ utf-8-sig": doc_chu(p, "utf-8-sig"),
		"bytearray": bytearray(doc_bytes(p)), "memoryview": memoryview(doc_bytes(p))}
	sai = [k for k, v in cach.items() if chay(D.tach_raw, v)[0] != GOC]
	c(f"{nhan}: tach_raw ra đúng RAW gốc dù đưa bytes, chữ utf-8 (BOM còn nguyên) hay chữ utf-8-sig", not sai, sai)
	kq = D.giai_ma(D.tach_raw(doc_bytes(p)))
	c(f"{nhan}: kết quả có đúng 7 khoá của đặc tả", set(kq) == {"months", "customers", "items", "facts", "totals",
		"by_month", "suggested_cutover"}, sorted(kq))
	c(f"{nhan}: danh mục (tháng, khách + nhóm + tỉnh, mã + tên + nhóm + hộp/thùng) == danh mục của bộ thử",
		kq["months"] == B["months"] and kq["customers"] == B["customers"] and kq["items"] == B["items"])
	c(f"{nhan}: {N} dòng giải ra == dòng trần, đúng thứ tự (tiền đã là ĐỒNG)", dong_tu(kq) == ROWS)
	c(f"{nhan}: mọi số của facts là int (không float), mỗi dòng một bộ 7", len(kq["facts"]) == N
		and all(type(f) is tuple and len(f) == 7 and all(type(x) is int for x in f) for f in kq["facts"]))
	c(f"{nhan}: totals == tổng tính lại từ dòng trần", kq["totals"] == tong(ROWS), (kq["totals"], tong(ROWS)))
	c(f"{nhan}: by_month == từng tháng tính lại từ dòng trần (đủ 42 tháng, đúng thứ tự)",
		kq["by_month"] == theo_thang(ROWS, B["months"]) and len(kq["by_month"]) == 42)
	c(f"{nhan}: mốc gợi ý = {F.MOC} (= tính lại bằng phân số từ dòng trần)",
		kq["suggested_cutover"] == F.MOC == moc_tay(ROWS, B["months"]), kq["suggested_cutover"])
kq0 = D.giai_ma(GOC)
c("giai_ma không sửa RAW đưa vào; danh sách trả về là bản riêng", GOC == GOC_SAO and kq0["months"] == GOC["months"]
	and kq0["months"] is not GOC["months"] and kq0 == kq)
c("IC (số hoá đơn) có mặt trong RAW của bộ thử như file thật", isinstance(GOC.get("IC"), dict))
# Số GHIM của bộ mặc định — cộng tay được từ thiết kế của ls_fixture:
#   bán ra  = Σ NAM_TC = 8.820 + 34.820 + 38.510 + 43.864 + 77 = 126.091 triệu
#   trả về  = hàng thường 2 % × (126.014 − 4.284) + 92,4 (02/2026 đặt tay) = 2.527,0
#             + hàng Tết 31 + 168 + 87 + 248 + 6,2 + 336 + 61,6 + 434 = 1.371,8
#             + đuôi 15,5 + 3,1 + 6,0 = 24,6 ; − 0,31 (dòng trả về âm)                → 3.923,09 triệu
#   hộp     = bán 126.014 triệu / 50.000 đ = 2.520.280 ; trả (3.898,8 − 154) triệu / 50.000 đ + 28 × 102 = 77.752
#             ; đuôi −93 + 527 + 186 + 496 + 150 − 30 + 60 = 1.296                    → 2.443.824 hộp
c("số ghim: 3.249 dòng; bán ra 126.091.000.000; trả về 3.923.090.000; thực bán 122.167.910.000; 2.443.824 hộp;"
	" 96.358 thùng", kq["totals"] == {"rows": 3249, "sales": 126_091_000_000, "returns": 3_923_090_000,
		"net": 122_167_910_000, "qty": 2_443_824, "cartons": 96_358}, kq["totals"])

print("A. Khối RAW vi mô mã hoá TAY")
# Giải tay: "2s" = 2×36 + 28 = 100; "-a" = −10; "zz" = 35×36 + 35 = 1295; "-k" = −20; "-5" = −5; "a" = 10.
#  dòng 0: vị trí thật (tháng 0, khách 1, mã 0)   rev 100, ret 0    → bán 100.000, trả 0, hộp 10, thùng 1
#  dòng 1: mi 0, ci 0, ii +2 → (0, 1, 2)           rev −10, ret −5  → bán (−10 + 5) × 1000 = −5.000, trả 5.000, hộp −1
#  dòng 2: mi 0, ci +1, ii thật 1 → (0, 2, 1)      rev 1295, ret 0  → bán 1.295.000, hộp 5
#  dòng 3: mi +1, ci thật 0, ii thật 2 → (1, 0, 2) rev 0, ret −20   → bán 20.000, trả 20.000, hộp 0
#  dòng 4: mi 0, ci +2, ii thật 0 → (1, 2, 0)      rev 1, ret +3    → bán (1 − 3) × 1000 = −2.000, trả −3.000, hộp 2
VI_MO = {
	"months": ["2025-01", "2025-02"],
	"custs": ["Đại lý vi mô A", "Đại lý vi mô B", "Đại lý vi mô C"], "cust_g": [0, 1, 0], "cust_t": [0, 0, 1],
	"items": ["VM-1", "VM-2", "VM-3"], "item_n": ["Hàng vi mô 1", "Hàng vi mô 2", "Hàng vi mô 3"],
	"item_g": [0, 0, 1], "item_ht": [10, None, 0],
	"grps": ["NPP", "MT"], "tinhs": ["Hà Nội", "(không rõ)"], "nhoms": ["Hàng TTết", "Hộp"],
	"n": 5,
	"F": {"mi": "0,0,0,1,0", "ci": "1,0,1,0,2", "ii": "0,2,1,2,0", "rev": "2s,-a,zz,0,1", "hop": "a,-1,5,0,2",
		"thung": "1,0,0,0,0", "ret": "0,-5,0,-k,3"},
}
VM_DONG = [(0, 1, 0, 100_000, 0, 10, 1), (0, 1, 2, -5_000, 5_000, -1, 0), (0, 2, 1, 1_295_000, 0, 5, 0),
	(1, 0, 2, 20_000, 20_000, 0, 0), (1, 2, 0, -2_000, -3_000, 2, 0)]
VM_KHACH = [{"name": "Đại lý vi mô A", "group": "NPP", "province": "Hà Nội"},
	{"name": "Đại lý vi mô B", "group": "MT", "province": "Hà Nội"},
	{"name": "Đại lý vi mô C", "group": "NPP", "province": "(không rõ)"}]
VM_HANG = [{"code": "VM-1", "name": "Hàng vi mô 1", "group": "Hàng TTết", "per_carton": 10},
	{"code": "VM-2", "name": "Hàng vi mô 2", "group": "Hàng TTết", "per_carton": 0},
	{"code": "VM-3", "name": "Hàng vi mô 3", "group": "Hộp", "per_carton": 0}]
vm = D.giai_ma(copy.deepcopy(VI_MO))
c("vi mô: 5 dòng đúng như giải tay (độ lệch tháng / khách / mã, số âm, trả về âm)", vm["facts"] == VM_DONG, vm["facts"])
c("vi mô: danh mục — nhãn nhóm / tỉnh thay cho chỉ số; item_ht null → 0", vm["months"] == ["2025-01", "2025-02"]
	and vm["customers"] == VM_KHACH and vm["items"] == VM_HANG, (vm["customers"], vm["items"]))
c("vi mô: totals — bán 1.408.000, trả 22.000, thực bán 1.386.000 (= Σ rev × 1000), 16 hộp, 1 thùng",
	vm["totals"] == {"rows": 5, "sales": 1_408_000, "returns": 22_000, "net": 1_386_000, "qty": 16, "cartons": 1},
	vm["totals"])
c("vi mô: by_month — 01/2025 (1.390.000; 5.000; 1.385.000; 14 hộp; 3 dòng), 02/2025 (18.000; 17.000; 1.000; 2; 2)",
	vm["by_month"] == [{"month": "2025-01", "sales": 1_390_000, "returns": 5_000, "net": 1_385_000, "qty": 14, "rows": 3},
		{"month": "2025-02", "sales": 18_000, "returns": 17_000, "net": 1_000, "qty": 2, "rows": 2}], vm["by_month"])
c("vi mô: mốc gợi ý 2025-01 (trung vị 704.000 → ngưỡng 70.400; tháng 02 chỉ 18.000)", vm["suggested_cutover"] == "2025-01")
vm_rows = [F.dong(VI_MO["months"][m], VM_KHACH[k]["name"], VM_HANG[i]["code"], s, r, q, t)
	for m, k, i, s, r, q, t in VM_DONG]
vm_hang_null = [dict(h, per_carton=(None if h["code"] == "VM-2" else h["per_carton"])) for h in VM_HANG]
c("vi mô: ls_fixture.ma_hoa(dòng trần) ra ĐÚNG khối mã hoá tay (từng chuỗi của F) — bộ mã hoá không tự khớp với bộ giải",
	F.ma_hoa(vm_rows, VI_MO["months"], VM_KHACH, vm_hang_null, VI_MO["grps"], VI_MO["tinhs"], VI_MO["nhoms"], ic=False)
	== VI_MO)
c("vi mô: ma_hoa tự xếp lại dòng đưa vào lộn xộn (sap_xep mặc định)", F.ma_hoa(vm_rows[::-1], VI_MO["months"], VM_KHACH,
	vm_hang_null, VI_MO["grps"], VI_MO["tinhs"], VI_MO["nhoms"], ic=False) == VI_MO)
c("b36: 0 → '0', 35 → 'z', 36 → '10', 100 → '2s', 1295 → 'zz', −71 → '-1z'; đi về qua int(·, 36)",
	[F.b36(x) for x in (0, 35, 36, 100, 1295, -71)] == ["0", "z", "10", "2s", "zz", "-1z"]
	and all(int(F.b36(x), 36) == x for x in list(range(-1500, 1500)) + [10**9, -10**12, 36**13 - 1]))

print("A. Bộ ngẫu nhiên có hạt giống: mã hoá → file → giải mã")
rnd = random.Random(20260)
hong_nn = []
for lan in range(150):
	so_t, so_k, so_m = rnd.randint(1, 6), rnd.randint(1, 6), rnd.randint(1, 5)
	T = sorted(rnd.sample([f"{y}-{m:02d}" for y in (2019, 2020, 2021) for m in range(1, 13)], so_t))
	KH = [{"name": f"Khách ngẫu nhiên {k}", "group": rnd.choice(["N1", "N2"]), "province": rnd.choice(["T1", "T2", "T3"])}
		for k in range(so_k)]
	MA = [{"code": f"NN-{k}", "name": f"Hàng ngẫu nhiên {k}", "group": rnd.choice(["G1", "G2"]),
		"per_carton": rnd.choice([0, 10, 24, 2.5, None])} for k in range(so_m)]
	khoa = [(t, k, i) for t in range(so_t) for k in range(so_k) for i in range(so_m)]
	chon = rnd.sample(khoa, rnd.randint(1, len(khoa)))  # thứ tự lộn xộn
	rows = [F.dong(T[t], KH[k]["name"], MA[i]["code"], rnd.randint(-50, 5000) * 1000,
		rnd.choice([0, 0, rnd.randint(-20, 900) * 1000]), rnd.randint(-30, 400), rnd.randint(-3, 40)) for t, k, i in chon]
	raw = F.ma_hoa(rows, T, KH, MA)
	xep = sorted(rows, key=lambda r: (r["month"], int(r["customer"].split()[-1]), int(r["item"].split("-")[-1])))
	try:
		kq = D.giai_ma(D.tach_raw(F.trang_html(raw) if lan % 2 else json.dumps(raw, ensure_ascii=bool(lan % 4))))
		ok = (dong_tu(kq) == xep and kq["totals"] == tong(rows) and kq["by_month"] == theo_thang(rows, T)
			and kq["customers"] == KH and kq["items"] == [dict(h, per_carton=h["per_carton"] or 0) for h in MA]
			and kq["suggested_cutover"] == moc_tay(rows, T))
	except Exception as e:  # noqa: BLE001
		ok = type(e).__name__
	if ok is not True:
		hong_nn.append((lan, ok))
c("150 bộ ngẫu nhiên (1–6 tháng có khoảng trống, 1–6 khách, 1–5 mã, số âm, dòng đầu không ở gốc): dòng, tổng, theo"
	" tháng, danh mục, mốc gợi ý đều khớp", not hong_nn, hong_nn[:10])

# ═══ B. tach_raw ═════════════════════════════════════════════════════════════
print("B. tach_raw — chữ trong file")
J = json.dumps(VI_MO, ensure_ascii=False)
JG = json.dumps(VI_MO, ensure_ascii=False, separators=(",", ":"))
DOC_VM = sorted(gia_tri(VI_MO)) + ["ĐỘC-qzx7"]
KHAC = dict(VI_MO, custs=["Khách khác 1 ĐỘC-qzx7", "Khách khác 2", "Khách khác 3"])
JK = json.dumps(KHAC, ensure_ascii=False)


def tach_duoc(nhan, chu, mong=VI_MO):
	kq, e = chay(D.tach_raw, chu)
	c(nhan, e is None and kq == mong, f"{type(e).__name__}: {e}" if e else "ra đối tượng khác")


def khong_thay(nhan, chu):
	loi(nhan, D.tach_raw, chu, doc=DOC_VM, dung=D.KHONG_THAY)


# — file JSON trần —
tach_duoc("JSON trần", J)
tach_duoc("JSON trần có BOM (chữ còn U+FEFF ở đầu)", "\ufeff" + J)
tach_duoc("JSON trần: khoảng trắng / dòng trống trước và sau", " \n\t" + J + " \r\n\n")
tach_duoc("JSON trần ghi ASCII (\\uXXXX)", json.dumps(VI_MO))
tach_duoc("JSON trần: bytes UTF-8 có BOM", BOM + J.encode("utf-8"))
loi("rác sau đối tượng JSON (dấu chấm phẩy) → từ chối, không trích gì", D.tach_raw, J + ";", "sau khối dữ liệu", doc=DOC_VM)
loi("hai đối tượng JSON nối nhau → từ chối", D.tach_raw, J + "\n" + JK, "sau khối dữ liệu", doc=DOC_VM)
loi("đối tượng JSON rồi tới thẻ HTML → từ chối", D.tach_raw, J + "\n</script>", "sau khối dữ liệu", doc=DOC_VM)
khong_thay("JSON trần bị cắt cụt → không thấy khối RAW", J[:len(J) // 2])
khong_thay("JSON trần hỏng một dấu ngoặc → không thấy khối RAW", J.replace("]", ")", 1))
khong_thay("JSON trần là đối tượng KHÁC, không mang khoá nào của RAW → không thấy khối RAW", '{"a": 1, "ten": "ĐỘC-qzx7"}')
khong_thay("JSON trần là {} → không thấy khối RAW", "{}")
khong_thay("… khoá của RAW chỉ nằm ở tầng TRONG thì không tính", '{"du_lieu": {"months": [], "F": {}}}')
khong_thay("… đối tượng khác rồi tới rác: vẫn là 'không thấy khối RAW' (xét loại file trước)", '{"a": 1} ĐỘC-qzx7')
MOT_PHAN = {k: v for k, v in VI_MO.items() if k not in ("F", "nhoms")}
tach_duoc("JSON trần thiếu MỘT SỐ khoá vẫn là khối RAW → tách ra, để giai_ma nêu tên khoá thiếu",
	json.dumps(MOT_PHAN, ensure_ascii=False), MOT_PHAN)
loi("… giai_ma: 'thiếu khoá nhoms, F.'", D.giai_ma, MOT_PHAN, dung="File không đúng: thiếu khoá nhoms, F.")
tach_duoc("JSON trần chỉ mang ĐÚNG MỘT khoá của RAW cũng tách ra", '{"n": 5}', {"n": 5})
loi("… giai_ma nêu đủ 11 khoá còn thiếu, đúng thứ tự", D.giai_ma, {"n": 5},
	dung="File không đúng: thiếu khoá months, custs, cust_g, cust_t, items, item_n, item_g, grps, tinhs, nhoms, F.")
loi("giai_ma gọi thẳng với đối tượng không mang khoá nào → nêu đủ 12 khoá", D.giai_ma, {"a": 1},
	dung="File không đúng: thiếu khoá months, custs, cust_g, cust_t, items, item_n, item_g, grps, tinhs, nhoms, n, F.")
# — không phải file loại này —
for nhan, chu in (("chữ rỗng", ""), ("chỉ khoảng trắng", " \n "), ("chỉ BOM", "\ufeff"),
	("văn bản thường", "xin chào ĐỘC-qzx7"),
		("trang HTML không có RAW", "<html><script>const A={\"x\":1};</script><p>ĐỘC-qzx7</p></html>"),
		("JSON là mảng", "[" + J + "]"), ("JSON là số", "5"), ("JSON là null", "null"), ("JSON là chuỗi", json.dumps(J)),
		("bytes không phải UTF-8", b"\xff\xfe" + J.encode("utf-16-le")), ("bytes UTF-16", J.encode("utf-16")),
		("bytes có byte hỏng giữa chừng", J.encode("utf-8")[:40] + b"\xff" + J.encode("utf-8")[40:]),
		("không phải chữ: None", None), ("không phải chữ: số", 5), ("không phải chữ: list", [J]),
		("không phải chữ: dict", VI_MO)):
	khong_thay(f"{nhan} → 'không thấy khối dữ liệu RAW'", chu)
# — trang HTML —
tach_duoc("trang: <script>const RAW={…};</script>", f"<html><script>const RAW={JG};</script></html>")
tach_duoc("trang: 'const RAW = {…}' có dấu cách quanh dấu bằng", f"<script>\nconst RAW = {J};\n</script>")
tach_duoc("trang: 'const  RAW\\t=\\n{…}' (nhiều khoảng trắng, xuống dòng)", f"<script>const  RAW\t=\n\n{J}</script>")
tach_duoc("trang: không có dấu chấm phẩy sau khối", f"<script>const RAW={JG}</script>")
tach_duoc("trang: sau khối còn mã JS khác trên cùng dòng", f"<script>const RAW={JG},X=1;veRAW();</script><p>hết</p>")
tach_duoc("trang lớn của ls_fixture (script khác, JSON khác, chữ, mã dùng RAW.months ở dưới)", F.trang_html(VI_MO))
tach_duoc("trang: bytes UTF-8 có BOM", BOM + F.trang_html(VI_MO).encode("utf-8"))
tach_duoc("trang: xuống dòng kiểu Windows", F.trang_html(VI_MO).replace("\n", "\r\n"))
moi = ("<script>const RAW=5;</script>", "<script>const RAW=\"chuỗi\";</script>", "<script>const RAW=[1,2];</script>",
	"<script>const RAW=null;</script>", "<!-- const RAW = {…} là dữ liệu gốc -->",
	"<script>// const RAW={cắt cụt\n</script>",
	"<script>const RAW_PHIEN_BAN={\"n\":1};const RAW2={\"months\":[]};const RAWS={\"F\":{}};const RAW$={\"n\":2};</script>",
	"<script>const RAW={months:[\"2025-01\"]};</script>", "<script>const GHI=\"const RAW={\\\"a\\\":1}\";</script>",
	# đối tượng JSON trọn vẹn nhưng KHÔNG mang khoá nào của RAW (câu mẫu trong chuỗi / chú thích của trang)
	"<script>const RAW={};</script>", "<script>var s='const RAW={\"a\":1}';</script>",
	"<script>/* const RAW = {} */</script>",
	"<script>const MAU=`const RAW={\"du_lieu\":{\"months\":[\"ĐỘC-qzx7\"],\"n\":1}}`;</script>")
for k, m in enumerate(moi):
	tach_duoc(f"trang: mồi nhử {k + 1} đứng trước khối thật bị bỏ qua — {m.splitlines()[0][:44]}",
		m + "\n" + F.trang_html(VI_MO))
	tach_duoc(f"trang: mồi nhử {k + 1} đứng SAU khối thật cũng bị bỏ qua", F.trang_html(VI_MO) + "\n" + m)
c("có đủ 13 mồi nhử", len(moi) == 13, len(moi))
tach_duoc("trang: đủ 13 mồi nhử trước và sau khối thật", "\n".join(moi) + F.trang_html(VI_MO) + "\n".join(moi))
khong_thay("trang: chỉ có mồi nhử → không thấy khối RAW", "<html>" + "\n".join(moi) + "</html>")
khong_thay("trang: khối duy nhất sau const RAW= là đối tượng khác hẳn → không thấy khối RAW",
	"<script>const RAW={\"a\":1,\"ten\":\"ĐỘC-qzx7\"};</script>")
khong_thay("trang: hai đối tượng sau const RAW=, không cái nào mang khoá của RAW → không thấy khối RAW",
	"<script>const RAW={};</script><script>const RAW={\"a\":1};</script>")
tach_duoc("trang: khối thật thiếu khoá + mồi nhử {} → vẫn lấy khối thật (giai_ma sẽ nêu khoá thiếu)",
	"<script>const RAW={};</script><script>const RAW=" + json.dumps(MOT_PHAN, ensure_ascii=False) + ";</script>", MOT_PHAN)
for nhan, chu in (("let RAW", f"<script>let RAW={JG};</script>"), ("var RAW", f"<script>var RAW={JG};</script>"),
		("window.RAW", f"<script>window.RAW={JG};</script>"), ("RAW trần", f"<script>RAW={JG};</script>"),
		("const raw (chữ thường)", f"<script>const raw={JG};</script>"),
		("xconst RAW", f"<script>xconst RAW={JG};</script>"),
		("const RAW: (không có dấu bằng)", f"<script>const RAW:{JG};</script>"),
		("const RAW=JSON.parse('…')", "<script>const RAW=JSON.parse('" + JG + "');</script>")):
	khong_thay(f"trang: {nhan} không được nhận", chu)
khong_thay("trang bị cắt giữa khối RAW → không thấy khối RAW", F.trang_html(VI_MO)[:F.trang_html(VI_MO).index("\"F\"") + 20])
loi("trang có HAI khối RAW giống nhau → từ chối, không đoán", D.tach_raw, F.trang_html(VI_MO) + F.trang_html(VI_MO),
	"hơn một khối dữ liệu RAW", doc=DOC_VM)
loi("trang có HAI khối RAW khác nhau → từ chối", D.tach_raw, f"<script>const RAW={JK};</script>" + F.trang_html(VI_MO),
	"hơn một khối dữ liệu RAW", doc=DOC_VM)
loi("khối thứ hai chỉ mang MỘT khoá của RAW (trong một chuỗi JS nháy đơn) cũng là hai khối → từ chối (thà từ chối còn"
	" hơn lấy nhầm)", D.tach_raw, "<script>var s='const RAW={\"n\":0}';</script>" + F.trang_html(VI_MO),
	"hơn một khối dữ liệu RAW", doc=DOC_VM)
loi("… kể cả khi nó đứng SAU khối thật", D.tach_raw, F.trang_html(VI_MO) + "<script>var s='const RAW={\"F\":{}}';</script>",
	"hơn một khối dữ liệu RAW", doc=DOC_VM)
loi("ba khối RAW → từ chối", D.tach_raw, F.trang_html(VI_MO) + F.trang_html(KHAC) + F.trang_html(VI_MO),
	dung="File không đúng: có hơn một khối dữ liệu RAW (const RAW = {…}) trong trang — không biết lấy khối nào.", doc=DOC_VM)
TEN_MOC = dict(VI_MO, custs=['const RAW={"a":1}', "const RAW = {}", "Đại lý vi mô C"])
tach_duoc("tên khách chứa chữ 'const RAW={…}' nằm TRONG khối: không bị tính là khối thứ hai (trang)",
	F.trang_html(TEN_MOC), TEN_MOC)
tach_duoc("… và ở file JSON trần cũng vậy", json.dumps(TEN_MOC, ensure_ascii=False), TEN_MOC)
LONG = {"mảng lồng 200.000 tầng sau const RAW=": "<script>const RAW=" + "[" * 200_000,
	"JSON trần: đối tượng lồng 100.000 tầng": '{"a":' * 100_000,
	"JSON trần: đối tượng + mảng lồng 100.000 tầng": '{"a":[' * 100_000,
	"khối RAW chứa mảng lồng 100.000 tầng": "const RAW={\"n\":" + "[" * 100_000 + "]" * 100_000 + "}"}


def ne_de_quy(chu):
	"""Bộ đọc JSON của Python có thật sự ném RecursionError với chữ này không (để biết ca thử đi đúng đường)."""
	vt = chu.find("=") + 1 if chu.startswith(("<", "c")) else 0
	try:
		json.JSONDecoder().raw_decode(chu, vt)
	except RecursionError:
		return True
	except ValueError:
		return False
	return False


c("bốn chuỗi lồng sâu đều làm bộ đọc JSON ném RecursionError (ca thử đi đúng đường cần thử, không dừng sớm vì lỗi cú"
	" pháp)", all(ne_de_quy(chu) for chu in LONG.values()), [nhan for nhan, chu in LONG.items() if not ne_de_quy(chu)])
for nhan, chu in LONG.items():
	khong_thay(f"không sập với {nhan}", chu)
khong_thay("không sập với đối tượng lồng 100.000 tầng có lỗi cú pháp ngay tầng 2", "{" + '"a":[' * 100_000)
# Python mặc định không đổi chuỗi > 4.300 chữ số ra số nguyên (ValueError → "không thấy khối RAW"); máy nào tắt giới hạn
# đó thì khối tách ra được và giai_ma từ chối n. Cả hai đường đều phải là LoiFile sạch.
for nhan, chu in (("JSON trần", "{\"n\":" + "9" * 5_000 + "}"),
	("sau const RAW=", "const RAW={\"n\":" + "9" * 5_000 + "};")):
	kq, e = chay(D.tach_raw, chu)
	p = (soat(D.tach_raw, chu, dung=D.KHONG_THAY) if e is not None
		else soat(D.giai_ma, dict(VI_MO, n=kq.get("n")), ("quá nhiều dòng số liệu",), doc=["9999"]))
	c(f"không sập với số 5.000 chữ số ({nhan}): LoiFile sạch, không trích số", not p, p)

# ═══ C. giai_ma — luật kiểm của đặc tả §5.1 ══════════════════════════════════
print("C. giai_ma — thiếu khoá, sai kiểu")


def hong(nhan, sua, *chua, doc=(), goc=None, dung=None):
	"""Bản sao của RAW gốc (mặc định: bộ mặc định 3.249 dòng) + một chỗ hỏng → phải bị từ chối "sạch"
	(`dung` = cả thông báo phải đúng từng chữ)."""
	raw = copy.deepcopy(GOC if goc is None else goc)
	sua(raw)
	loi(nhan, D.giai_ma, raw, *chua, doc=doc, dung=dung)


def lanh(nhan, sua, kiem=None, goc=None):
	raw = copy.deepcopy(GOC if goc is None else goc)
	sua(raw)
	return duoc(nhan, D.giai_ma, raw, kiem)


CHUAN_KQ = D.giai_ma(copy.deepcopy(GOC))
for khoa in ("months", "custs", "cust_g", "cust_t", "items", "item_n", "item_g", "grps", "tinhs", "nhoms", "n", "F"):
	hong(f"thiếu khoá {khoa}", lambda r: r.pop(khoa), f"thiếu khoá {khoa}.")
hong("thiếu ba khoá → nêu đủ cả ba", lambda r: [r.pop(k) for k in ("custs", "n", "F")], "thiếu khoá custs, n, F.")
for khoa in ("mi", "ci", "ii", "rev", "hop", "thung", "ret"):
	hong(f"F thiếu khoá {khoa}", lambda r: r["F"].pop(khoa), f"F thiếu khoá {khoa}.")
lanh("không có khoá item_ht → hộp/thùng của mọi mã = 0, còn lại y nguyên", lambda r: r.pop("item_ht"),
	lambda kq: all(h["per_carton"] == 0 for h in kq["items"]) and kq["facts"] == CHUAN_KQ["facts"])
lanh("item_ht = null → hộp/thùng của mọi mã = 0", lambda r: gan(r, "item_ht", None),
	lambda kq: [h["per_carton"] for h in kq["items"]] == [0] * 16)
lanh("item_ht có phần tử null → 0, phần tử khác giữ nguyên (số lẻ 12,5 cũng nhận)",
	lambda r: (gan(r, "item_ht", 0, None), gan(r, "item_ht", 1, 12.5)),
	lambda kq: [h["per_carton"] for h in kq["items"]][:3] == [0, 12.5, 4])
lanh("không có khoá IC → kết quả y nguyên (IC không cần có)", lambda r: r.pop("IC"), lambda kq: kq == CHUAN_KQ)
for nhan, rac in (("một con số", 5), ("chuỗi vô nghĩa", "ĐỘC-qzx7"), ("dãy số hỏng", {"mi": "+,+", "ci": 5, "n": None}),
		("null", None)):
	lanh(f"IC là {nhan} → kết quả y nguyên (IC không được đọc)", lambda r: gan(r, "IC", rac), lambda kq: kq == CHUAN_KQ)
lanh("khoá lạ khác trong RAW bị bỏ qua", lambda r: gan(r, "KHOA_LA", {"x": [1, 2]}), lambda kq: kq == CHUAN_KQ)
for nhan, vat in (("list", [GOC]), ("chuỗi", "ĐỘC-qzx7"), ("None", None), ("số", 5)):
	loi(f"RAW không phải đối tượng ({nhan}) → 'không thấy khối dữ liệu RAW'", D.giai_ma, vat, doc=["ĐỘC-qzx7"],
		dung=D.KHONG_THAY)
for khoa in ("months", "custs", "cust_g", "cust_t", "items", "item_n", "item_g", "grps", "tinhs", "nhoms"):
	hong(f"{khoa} không phải danh sách (đối tượng)", lambda r: gan(r, khoa, {"0": "ĐỘC-qzx7"}),
		f"khoá {khoa} phải là một danh sách",
		doc=["ĐỘC-qzx7"])
hong("custs là chuỗi chứ không phải danh sách", lambda r: gan(r, "custs", "ĐỘC-qzx7"), "khoá custs phải là một danh sách",
	doc=["ĐỘC-qzx7"])
hong("item_ht không phải danh sách", lambda r: gan(r, "item_ht", 12), "khoá item_ht phải là một danh sách")
for nhan, gt in (("chuỗi '3249'", "3249"), ("số lẻ 3249.0", 3249.0), ("true", True), ("null", None), ("danh sách", [3249])):
	hong(f"n là {nhan} → phải là số nguyên", lambda r: gan(r, "n", gt), "khoá n phải là số nguyên")
hong("F là danh sách chứ không phải đối tượng", lambda r: gan(r, "F", [r["F"]["rev"]]), "khoá F phải là một đối tượng")
for khoa in ("mi", "ci", "ii", "rev", "hop", "thung", "ret"):
	hong(f"F.{khoa} là danh sách số chứ không phải MỘT chuỗi", lambda r: gan(r, "F", khoa, [1, 2, 3]),
		f"F.{khoa} phải là một chuỗi số hệ 36")

print("C. giai_ma — độ dài không bằng nhau, n khác số dòng")
hong("cust_g ngắn hơn custs", lambda r: r["cust_g"].pop(), "cust_g có 29 phần tử, custs có 30")
hong("cust_t dài hơn custs", lambda r: r["cust_t"].append(0), "cust_t có 31 phần tử, custs có 30")
hong("item_n ngắn hơn items", lambda r: r["item_n"].pop(), "item_n có 15 phần tử, items có 16")
hong("item_g dài hơn items", lambda r: r["item_g"].append(0), "item_g có 17 phần tử, items có 16")
hong("item_ht ngắn hơn items", lambda r: r["item_ht"].pop(), "item_ht có 15 phần tử, items có 16")
hong("custs thêm một tên (danh mục lệch)", lambda r: r["custs"].append("Khách ĐỘC-qzx7"),
	"cust_g có 30 phần tử, custs có 31",
	doc=["ĐỘC-qzx7"])
for khoa in ("ci", "ii", "rev", "hop", "thung", "ret"):
	hong(f"F.{khoa} thiếu số cuối", lambda r: gan(r, "F", khoa, r["F"][khoa].rsplit(",", 1)[0]),
		f"F.{khoa} có {N - 1} giá trị, F.mi có {N}")
hong("F.ret thừa một số", lambda r: gan(r, "F", "ret", r["F"]["ret"] + ",0"), f"F.ret có {N + 1} giá trị, F.mi có {N}")
hong("F.rev có dấu phẩy thừa ở cuối", lambda r: gan(r, "F", "rev", r["F"]["rev"] + ","), f"F.rev có {N + 1} giá trị")
hong("F.mi thiếu số cuối → dãy kế tiếp lệch với mi", lambda r: gan(r, "F", "mi", r["F"]["mi"].rsplit(",", 1)[0]),
	f"F.ci có {N} giá trị, F.mi có {N - 1}")
hong("n nhỏ hơn số dòng của F", lambda r: gan(r, "n", N - 1), f"n không bằng số dòng của F (F có {N} dòng)", doc=[N - 1])
hong("n lớn hơn số dòng của F", lambda r: gan(r, "n", N + 7), f"n không bằng số dòng của F (F có {N} dòng)", doc=[N + 7])
hong("cả bảy dãy cùng mất dòng cuối, n giữ nguyên", lambda r: [gan(r, "F", k, r["F"][k].rsplit(",", 1)[0]) for k in r["F"]],
	f"n không bằng số dòng của F (F có {N - 1} dòng)")
RONG = dict(VI_MO, n=0, F={k: "" for k in VI_MO["F"]})
loi("file không có dòng nào (n = 0, F rỗng) → từ chối", D.giai_ma, RONG, "không có dòng số liệu nào")
loi("n âm → từ chối", D.giai_ma, dict(VI_MO, n=-5), "không có dòng số liệu nào")
loi("n = 1 nhưng F rỗng → số thứ 0 không đọc được", D.giai_ma, dict(RONG, n=1), "F.mi[0] không phải số hệ 36")

print("C. giai_ma — số hệ 36 hỏng")
SAI = (("dấu cộng", "+1z"), ("chữ HOA", "1Z9"), ("gạch dưới (int() của Python nhận)", "1_0"), ("dấu cách đầu", " 1z"),
	("dấu cách cuối", "1z "), ("dấu chấm", "1.5"), ("hai dấu trừ", "--5"), ("chỉ có dấu trừ", "-"), ("rỗng", ""),
	("dấu trừ ở cuối", "5-"), ("chữ số Ả Rập (int() của Python nhận)", "\u0661\u0662\u0663"),
	("chữ z toàn chiều rộng", "\uff5a\uff5a\uff5a"),
	("xuống dòng ở cuối", "1z\n"), ("14 ký tự", "1" * 14), ("chữ có dấu", "ấn1"))
for q, (nhan, chu) in enumerate(SAI):
	khoa = ("mi", "ci", "ii", "rev", "hop", "thung", "ret")[q % 7]
	vt = (0, 17, N - 1)[q % 3]
	hong(f"F.{khoa}[{vt}] = {chu!r} ({nhan})", lambda r: so(r, khoa, vt, chu), f"F.{khoa}[{vt}] không phải số hệ 36 hợp lệ",
		doc=[chu] if len(chu.strip()) >= 3 else ())
for khoa in ("mi", "ci", "ii", "rev", "hop", "thung", "ret"):
	hong(f"F.{khoa}: số hỏng ở giữa dãy", lambda r: so(r, khoa, 1234, "+qzx7"), f"F.{khoa}[1234] không phải số hệ 36 hợp lệ",
		doc=["qzx7"])
hong("cả bảy dãy thừa dấu phẩy cuối và n tăng 1 → số rỗng ở cuối bị bắt",
	lambda r: ([gan(r, "F", k, r["F"][k] + ",") for k in r["F"]],
	gan(r, "n", N + 1)), f"F.mi[{N}] không phải số hệ 36 hợp lệ")
lanh("số hợp lệ lạ vẫn nhận: '007' = 7, '-0' = 0, '0x1f' = 33 × 1296 + 36 + 15 = 42.819 (x, f là chữ số hệ 36)",
	lambda r: (so(r, "hop", 0, "007"), so(r, "thung", 0, "-0"), so(r, "hop", 2, "0x1f")), goc=VI_MO,
	kiem=lambda kq: kq["facts"][0][5:] == (7, 0) and kq["facts"][2][5] == 42_819)

print("C. giai_ma — chỉ số ra ngoài danh sách")
hong("cust_g[4] = số nhóm (ngoài grps)", lambda r: gan(r, "cust_g", 4, 5), "cust_g[4] chỉ ra ngoài danh sách grps")
hong("cust_g[4] âm", lambda r: gan(r, "cust_g", 4, -1), "cust_g[4] chỉ ra ngoài danh sách grps")
hong("cust_t[29] ngoài tinhs", lambda r: gan(r, "cust_t", 29, 7777), "cust_t[29] chỉ ra ngoài danh sách tinhs", doc=[7777])
hong("item_g[0] ngoài nhoms", lambda r: gan(r, "item_g", 0, 4), "item_g[0] chỉ ra ngoài danh sách nhoms")
for nhan, gt in (("chuỗi '0'", "0"), ("số lẻ 1.0", 1.0), ("true", True), ("null", None), ("danh sách", [0])):
	hong(f"cust_g[4] là {nhan} → không phải số nguyên", lambda r: gan(r, "cust_g", 4, gt), "cust_g[4] không phải số nguyên")
hong("item_g[15] là chuỗi", lambda r: gan(r, "item_g", 15, "ĐỘC-qzx7"), "item_g[15] không phải số nguyên", doc=["ĐỘC-qzx7"])
hong("grps rỗng → mọi cust_g đều ra ngoài", lambda r: gan(r, "grps", []), "cust_g[0] chỉ ra ngoài danh sách grps")
K_THANG = next(k for k in range(1, N) if ROWS[k]["month"] != ROWS[k - 1]["month"])  # dòng đầu của tháng thứ hai
K_KHACH = next(k for k in range(1, N)
	if ROWS[k]["month"] == ROWS[k - 1]["month"] and ROWS[k]["customer"] != ROWS[k - 1]["customer"])
K_MA = next(k for k in range(1, N)
	if (ROWS[k]["month"], ROWS[k]["customer"]) == (ROWS[k - 1]["month"], ROWS[k - 1]["customer"]))
c("bộ mặc định có đủ ba kiểu dòng: sang tháng, sang khách, sang mã", 0 < K_MA < K_KHACH < K_THANG < N,
	(K_MA, K_KHACH, K_THANG))
hong("F.mi[0] = số tháng (ngoài months)", lambda r: so(r, "mi", 0, F.b36(42)), "F.mi[0] chỉ ra ngoài danh sách months")
hong("F.mi[0] âm", lambda r: so(r, "mi", 0, "-1"), "F.mi[0] chỉ ra ngoài danh sách months")
hong("F.mi nhảy quá tháng cuối", lambda r: so(r, "mi", K_THANG, "zz"), f"F.mi[{K_THANG}] chỉ ra ngoài danh sách months")
hong("F.ci[0] ngoài custs", lambda r: so(r, "ci", 0, F.b36(30)), "F.ci[0] chỉ ra ngoài danh sách custs")
hong("F.ci (vị trí thật ở đầu tháng) âm", lambda r: so(r, "ci", K_THANG, "-1"),
	f"F.ci[{K_THANG}] chỉ ra ngoài danh sách custs")
hong("F.ci (độ lệch) nhảy quá khách cuối", lambda r: so(r, "ci", K_KHACH, "zz"),
	f"F.ci[{K_KHACH}] chỉ ra ngoài danh sách custs")
VT_K = {k["name"]: q for q, k in enumerate(B["customers"])}
VT_M = {h["code"]: q for q, h in enumerate(B["items"])}
# Độ lệch dừng ĐÚNG ở vị trí ngay sau phần tử cuối (= số phần tử): sát biên, lệch 1 là lọt
hong("F.mi (độ lệch) dừng đúng ở vị trí = số tháng (42)", lambda r: so(r, "mi", K_THANG,
	F.b36(42 - B["months"].index(ROWS[K_THANG - 1]["month"]))),
	dung=f"File không đúng: F.mi[{K_THANG}] chỉ ra ngoài danh sách months.")
hong("F.ci (độ lệch) dừng đúng ở vị trí = số khách (30)", lambda r: so(r, "ci", K_KHACH,
	F.b36(30 - VT_K[ROWS[K_KHACH - 1]["customer"]])), dung=f"File không đúng: F.ci[{K_KHACH}] chỉ ra ngoài danh sách custs.")
hong("F.ii (độ lệch) dừng đúng ở vị trí = số mã (16)", lambda r: so(r, "ii", K_MA, F.b36(16 - VT_M[ROWS[K_MA - 1]["item"]])),
	dung=f"File không đúng: F.ii[{K_MA}] chỉ ra ngoài danh sách items.")
hong("F.ii[0] ngoài items", lambda r: so(r, "ii", 0, F.b36(16)), "F.ii[0] chỉ ra ngoài danh sách items")
hong("F.ii (vị trí thật khi sang khách) âm", lambda r: so(r, "ii", K_KHACH, "-1"),
	f"F.ii[{K_KHACH}] chỉ ra ngoài danh sách items")
hong("F.ii (vị trí thật khi sang tháng) ngoài items", lambda r: so(r, "ii", K_THANG, F.b36(16)),
	f"F.ii[{K_THANG}] chỉ ra ngoài danh sách items")
hong("F.ii (độ lệch) nhảy quá mã cuối", lambda r: so(r, "ii", K_MA, "zz"), f"F.ii[{K_MA}] chỉ ra ngoài danh sách items")

print("C. giai_ma — tháng")
for nhan, gt in (("thiếu số 0", "2023-6"), ("tháng 13", "2023-13"), ("tháng 00", "2023-00"), ("năm hai chữ số", "23-06"),
		("dấu gạch chéo", "2023/06"), ("có ngày", "2023-06-01"), ("dấu cách đầu", " 2023-06"),
		("xuống dòng cuối", "2023-06\n"),
		("chữ số toàn chiều rộng", "\uff12\uff10\uff12\uff13-06"), ("năm 1899", "1899-12"), ("năm 2100", "2100-01"),
		("số nguyên 202306", 202306), ("null", None), ("danh sách", ["2023-06"]), ("chuỗi rỗng", "")):
	hong(f"months[5] = {gt!r} ({nhan})", lambda r: gan(r, "months", 5, gt), "months[5] không đúng dạng YYYY-MM",
		doc=[gt] if isinstance(gt, str) and len(gt) >= 3 else ())
hong("months[5] lặp lại months[4]", lambda r: gan(r, "months", 5, r["months"][4]), "months[5] không lớn hơn months[4]")
hong("hai tháng đổi chỗ cho nhau",
	lambda r: (lambda a, b: (gan(r, "months", 5, b), gan(r, "months", 6, a)))(*r["months"][5:7]),
	"months[6] không lớn hơn months[5]")
hong("tháng cuối nhỏ hơn tháng trước nó", lambda r: gan(r, "months", 41, "2020-01"), "months[41] không lớn hơn months[40]")
lanh("tháng có khoảng trống (2025-01 rồi 2025-07) vẫn nhận — chỉ cần tăng chặt", lambda r: gan(r, "months", 1, "2025-07"),
	lambda kq: kq["months"] == ["2025-01", "2025-07"] and kq["by_month"][1]["month"] == "2025-07", goc=VI_MO)
lanh("năm 1900 và 2099 là hai đầu mút được nhận", lambda r: gan(r, "months", ["1900-01", "2099-12"]),
	lambda kq: kq["months"] == ["1900-01", "2099-12"], goc=VI_MO)

print("C. giai_ma — tên trùng, tên quá dài, tên không phải chuỗi")
hong("custs[7] trùng từng ký tự với custs[2]", lambda r: gan(r, "custs", 7, r["custs"][2]), "custs[7] trùng với custs[2]",
	"tên khách hàng phải khác nhau")
hong("items[9] trùng với items[3]", lambda r: gan(r, "items", 9, r["items"][3]), "items[9] trùng với items[3]",
	"mã hàng phải khác nhau")
hong("hai tên rỗng cũng là trùng", lambda r: (gan(r, "custs", 0, ""), gan(r, "custs", 29, "")),
	"custs[29] trùng với custs[0]")
hong("ba khách trùng tên → báo cái lặp ĐẦU TIÊN", lambda r: [gan(r, "custs", k, "Khách ĐỘC-qzx7") for k in (3, 11, 20)],
	"custs[11] trùng với custs[3]", doc=["ĐỘC-qzx7"])
c("bộ mặc định (được nhận) có sẵn tên chỉ khác dấu, chỉ khác hoa thường + dấu cách, hai mã trùng TÊN hàng",
	{"Khách thử Lan", "Khách thử Lân", "Showroom thử 02", "SHOWROOM  THỬ 02"} <= set(GOC["custs"])
	and GOC["item_n"].count("Bánh thử gấc 200g") == 2)
TEN = "Lữ hành thử 99"
lanh("cùng một tên lưu dạng NFC và dạng NFD là HAI khách (so từng ký tự), thêm bản có dấu cách cuối là ba",
	lambda r: gan(r, "custs", [NFC(TEN), NFD(TEN), NFC(TEN) + " "]),
	lambda kq: [k["name"] for k in kq["customers"]] == [NFC(TEN), NFD(TEN), NFC(TEN) + " "]
		and NFC(TEN) != NFD(TEN), goc=VI_MO)
hong("custs[3] dài 201 ký tự", lambda r: gan(r, "custs", 3, "K" * 201), "custs[3] dài hơn 200 ký tự", doc=["KKKK"])
hong("item_n[2] dài 201 ký tự", lambda r: gan(r, "item_n", 2, "H" * 201), "item_n[2] dài hơn 200 ký tự", doc=["HHHH"])
hong("items[2] dài 141 ký tự", lambda r: gan(r, "items", 2, "M" * 141), "items[2] dài hơn 140 ký tự", doc=["MMMM"])
hong("grps[1] dài 141 ký tự", lambda r: gan(r, "grps", 1, "G" * 141), "grps[1] dài hơn 140 ký tự", doc=["GGGG"])
hong("tinhs[20] dài 141 ký tự", lambda r: gan(r, "tinhs", 20, "T" * 141), "tinhs[20] dài hơn 140 ký tự", doc=["TTTT"])
hong("nhoms[0] dài 141 ký tự", lambda r: gan(r, "nhoms", 0, "N" * 141), "nhoms[0] dài hơn 140 ký tự", doc=["NNNN"])
lanh("vừa khít: tên khách 200 ký tự có dấu, tên hàng 200, mã 140, nhãn 140 — nhận (đếm ký tự, không đếm byte)",
	lambda r: (gan(r, "custs", 3, "\u1eed" * 200), gan(r, "item_n", 2, "\U0001f600" * 200), gan(r, "items", 2, "m" * 140),
		gan(r, "grps", 1, "g" * 140), gan(r, "tinhs", 20, "t" * 140), gan(r, "nhoms", 0, "n" * 140)),
	lambda kq: kq["customers"][3]["name"] == "\u1eed" * 200 and kq["items"][2]["code"] == "m" * 140)
for khoa, vt in (("custs", 3), ("items", 15), ("item_n", 0), ("grps", 4), ("tinhs", 0), ("nhoms", 3)):
	for nhan, gt in (("số", 5), ("null", None), ("danh sách", ["ĐỘC-qzx7"])):
		hong(f"{khoa}[{vt}] là {nhan} chứ không phải chuỗi", lambda r: gan(r, khoa, vt, gt),
			f"{khoa}[{vt}] không phải là chuỗi",
			doc=["ĐỘC-qzx7"])
hong("custs[3] chứa nửa cặp surrogate (không ghi được UTF-8)", lambda r: gan(r, "custs", 3, "Khách \ud800 qzx7"),
	"custs[3] chứa ký tự không hợp lệ", doc=["qzx7"])
hong("item_n[1] chứa nửa cặp surrogate", lambda r: gan(r, "item_n", 1, "Hàng qzx7 \udfff"),
	"item_n[1] chứa ký tự không hợp lệ",
	doc=["qzx7"])
loi("nửa cặp surrogate đi vào từ JSON '\\ud800' qua tach_raw → giai_ma từ chối", lambda chu: D.giai_ma(D.tach_raw(chu)),
	J.replace("Đại lý vi mô B", "Khách qzx7 \\ud800"), "custs[1] chứa ký tự không hợp lệ", doc=["qzx7"])

print("C. giai_ma — lặp tháng × khách × mã, xếp lùi")
TT_T = ["2024-01", "2024-02", "2024-03"]
TT_K = [{"name": f"Khách thử thứ tự {k}", "group": "NPP", "province": "Hà Nội"} for k in (1, 2, 3)]
TT_M = [{"code": f"TT-{k}", "name": f"Hàng thử thứ tự {k}", "group": "Hộp", "per_carton": 1} for k in (1, 2, 3)]


def xep(*khoa):
	"""RAW với các dòng (tháng, khách, mã) theo VỊ TRÍ, giữ ĐÚNG thứ tự đưa vào (sap_xep=False)."""
	rows = [F.dong(TT_T[m], TT_K[k]["name"], TT_M[i]["code"], 1000 * (j + 1), 0, j + 1, 0)
		for j, (m, k, i) in enumerate(khoa)]
	return F.ma_hoa(rows, TT_T, TT_K, TT_M, sap_xep=False, ic=False)


c("ma_hoa(sap_xep=False) ghi độ lệch 0 / âm đúng như dòng đưa vào (để dựng file hỏng)",
	{k: xep((0, 0, 0), (0, 0, 1), (0, 0, 1), (0, 1, 0), (0, 0, 2), (1, 2, 2), (0, 1, 1))["F"][k] for k in ("mi", "ci", "ii")}
	== {"mi": "0,0,0,0,0,1,-1", "ci": "0,0,0,1,-1,2,1", "ii": "0,1,0,0,2,2,1"})
loi("dòng lặp lại y nguyên dòng trước (độ lệch 0)", D.giai_ma, xep((0, 0, 0), (0, 0, 1), (0, 0, 1)), "F.ii[2] không dương",
	"dòng 2 lặp lại tháng × khách hàng × mã hàng")
loi("mã hàng xếp lùi trong cùng tháng + khách", D.giai_ma, xep((0, 0, 1), (0, 0, 0)), "F.ii[1] không dương")
loi("khách xếp lùi trong cùng tháng", D.giai_ma, xep((0, 1, 0), (0, 0, 0)), "F.ci[1] âm")
loi("tháng xếp lùi", D.giai_ma, xep((1, 0, 0), (0, 0, 0)), "F.mi[1] âm")
loi("dòng lặp KHÔNG liền nhau (quay lại khách cũ cùng tháng)", D.giai_ma, xep((0, 0, 0), (0, 1, 0), (0, 0, 0)), "F.ci[2] âm")
loi("dòng lặp ở tháng trước (quay lại tháng cũ)", D.giai_ma, xep((0, 0, 0), (0, 1, 0), (1, 0, 0), (0, 0, 0)), "F.mi[3] âm")
loi("dòng lặp sau khi đã sang mã khác rồi quay lại", D.giai_ma, xep((0, 0, 0), (0, 0, 2), (0, 0, 0)), "F.ii[2] không dương")
kq = duoc("thứ tự tăng chặt được nhận: dòng đầu không ở gốc, nhảy 2 tháng, sang tháng thì khách / mã quay về đầu",
	D.giai_ma, xep((0, 2, 2), (2, 0, 0), (2, 0, 2), (2, 1, 1), (2, 2, 0)),
	lambda kq: [f[:3] for f in kq["facts"]] == [(0, 2, 2), (2, 0, 0), (2, 0, 2), (2, 1, 1), (2, 2, 0)]
	and [x["rows"] for x in kq["by_month"]] == [1, 0, 4]
	and kq["by_month"][1] == {"month": "2024-02", "sales": 0, "returns": 0, "net": 0, "qty": 0, "rows": 0})
hong("bộ mặc định: một độ lệch mã = 0 → dòng lặp", lambda r: so(r, "ii", K_MA, "0"), f"F.ii[{K_MA}] không dương",
	f"dòng {K_MA} lặp lại")
hong("bộ mặc định: độ lệch mã âm", lambda r: so(r, "ii", K_MA, "-1"), f"F.ii[{K_MA}] không dương")
hong("bộ mặc định: độ lệch khách âm", lambda r: so(r, "ci", K_KHACH, "-1"), f"F.ci[{K_KHACH}] âm")
hong("bộ mặc định: độ lệch khách âm ở dòng vốn chỉ đổi mã", lambda r: so(r, "ci", K_MA, "-1"), f"F.ci[{K_MA}] âm")
hong("bộ mặc định: độ lệch tháng âm ở đầu tháng", lambda r: so(r, "mi", K_THANG, "-1"), f"F.mi[{K_THANG}] âm")
hong("bộ mặc định: độ lệch tháng âm giữa tháng", lambda r: so(r, "mi", K_MA, "-1"), f"F.mi[{K_MA}] âm")
hong("bộ mặc định: chép lại nguyên dòng cuối", lambda r: ([gan(r, "F", k, r["F"][k] + "," + ("0" if k in ("mi", "ci", "ii")
	else r["F"][k].rsplit(",", 1)[1])) for k in r["F"]], gan(r, "n", N + 1)), f"F.ii[{N}] không dương", f"dòng {N} lặp lại")

print("C. giai_ma — giới hạn")
hong("601 tháng", lambda r: gan(r, "months", [f"{1950 + q // 12}-{q % 12 + 1:02d}" for q in range(601)]),
	"quá nhiều tháng (khoá months có 601, tối đa 600)")
hong("200.001 khách", lambda r: gan(r, "custs", [f"Khách thử lớn {k}" for k in range(200_001)]),
	"quá nhiều khách hàng (khoá custs có 200001, tối đa 200000)")
hong("50.001 mã hàng", lambda r: gan(r, "items", [f"ML-{k}" for k in range(50_001)]),
	"quá nhiều mã hàng (khoá items có 50001, tối đa 50000)")
hong("n = 2.000.001 → từ chối ngay, không đọc F", lambda r: gan(r, "n", 2_000_001),
	"quá nhiều dòng số liệu (tối đa 2000000)")


def no_rong(r, so_thang=None, so_khach=None, so_ma=None):
	"""Nới danh mục của RAW vi mô lên đúng số phần tử cho trước (dòng số liệu giữ nguyên)."""
	if so_thang:
		r["months"] = [f"{1950 + q // 12}-{q % 12 + 1:02d}" for q in range(so_thang)]
	if so_khach:
		r["custs"] = [f"Khách thử lớn {k}" for k in range(so_khach)]
		r["cust_g"], r["cust_t"] = [0] * so_khach, [1] * so_khach
	if so_ma:
		r["items"] = [f"ML-{k}" for k in range(so_ma)]
		r["item_n"], r["item_g"], r["item_ht"] = [f"Hàng thử lớn {k}" for k in range(so_ma)], [1] * so_ma, [0] * so_ma


lanh("đúng 600 tháng, 200.000 khách, 50.000 mã — nhận", lambda r: no_rong(r, 600, 200_000, 50_000),
	lambda kq: (len(kq["months"]), len(kq["customers"]), len(kq["items"]), len(kq["by_month"]))
		== (600, 200_000, 50_000, 600) and kq["facts"] == VM_DONG, goc=VI_MO)
GIU = (D.GH_DONG, D.GH_KHACH, D.GH_MA, D.GH_THANG)
try:  # mốc sát nút bằng giới hạn thu nhỏ: đúng mức thì nhận, hơn 1 thì từ chối
	D.GH_DONG, D.GH_KHACH, D.GH_MA, D.GH_THANG = 5, 3, 3, 2
	lanh("giới hạn thu nhỏ = đúng cỡ khối vi mô (5 dòng, 3 khách, 3 mã, 2 tháng) → nhận", lambda r: None,
		lambda kq: kq["facts"] == VM_DONG, goc=VI_MO)
	D.GH_DONG = 4
	hong("… bớt giới hạn dòng còn 4 → từ chối", lambda r: None, "quá nhiều dòng số liệu (tối đa 4)", goc=VI_MO)
	D.GH_DONG, D.GH_KHACH = 5, 2
	hong("… bớt giới hạn khách còn 2 → từ chối", lambda r: None, "quá nhiều khách hàng (khoá custs có 3, tối đa 2)",
		goc=VI_MO)
	D.GH_KHACH, D.GH_MA = 3, 2
	hong("… bớt giới hạn mã còn 2 → từ chối", lambda r: None, "quá nhiều mã hàng (khoá items có 3, tối đa 2)", goc=VI_MO)
	D.GH_MA, D.GH_THANG = 3, 1
	hong("… bớt giới hạn tháng còn 1 → từ chối", lambda r: None, "quá nhiều tháng (khoá months có 2, tối đa 1)", goc=VI_MO)
finally:
	D.GH_DONG, D.GH_KHACH, D.GH_MA, D.GH_THANG = GIU
hong("F.rev[17] = 10⁹ nghìn đồng (≥ 10¹² đồng)", lambda r: so(r, "rev", 17, F.b36(10**9)), "F.rev[17] vượt giới hạn")
hong("F.ret[17] = −10⁹ nghìn đồng", lambda r: so(r, "ret", 17, F.b36(-10**9)),
	dung="File không đúng: F.ret[17] vượt giới hạn cho phép.")
hong("chỉ F.ret vượt (+10⁹ nghìn đồng), rev = 10⁹ − 1: bán ra = −1.000 đồng vẫn trong giới hạn nhưng trả về −10¹² đồng thì"
	" không → từ chối ở F.ret", lambda r: (so(r, "rev", 0, F.b36(10**9 - 1)), so(r, "ret", 0, F.b36(10**9))), goc=VI_MO,
	dung="File không đúng: F.ret[0] vượt giới hạn cho phép.")
hong("F.hop[17] = 10¹² hộp", lambda r: so(r, "hop", 17, F.b36(10**12)), "F.hop[17] vượt giới hạn")
hong("F.thung[17] = −10¹² thùng", lambda r: so(r, "thung", 17, F.b36(-10**12)), "F.thung[17] vượt giới hạn")
hong("số 13 chữ số hệ 36 lớn nhất (≈ 1,7 × 10²⁰) → vượt giới hạn, không sập", lambda r: so(r, "hop", 0, "z" * 13),
	"F.hop[0] vượt giới hạn")
hong("rev và ret đều trong giới hạn nhưng bán ra = rev − ret vượt 10¹² đồng", lambda r: (so(r, "rev", 0, F.b36(10**9 - 1)),
	so(r, "ret", 0, F.b36(1 - 10**9))), "F.rev[0] trừ F.ret[0] vượt giới hạn", goc=VI_MO)
lanh("sát giới hạn vẫn nhận: rev 10⁹ − 1 (ret 0), hộp 10¹² − 1, thùng −(10¹² − 1)",
	lambda r: (so(r, "rev", 0, F.b36(10**9 - 1)), so(r, "hop", 0, F.b36(10**12 - 1)), so(r, "thung", 0, F.b36(1 - 10**12))),
	lambda kq: kq["facts"][0] == (0, 1, 0, 999_999_999_000, 0, 10**12 - 1, 1 - 10**12), goc=VI_MO)
lanh("sát giới hạn: rev 5 × 10⁸, ret −(5 × 10⁸ − 1) → bán ra 999.999.999.000 đồng",
	lambda r: (so(r, "rev", 0, F.b36(5 * 10**8)), so(r, "ret", 0, F.b36(1 - 5 * 10**8))),
	lambda kq: kq["facts"][0][3:5] == (999_999_999_000, 499_999_999_000), goc=VI_MO)

print("C. giai_ma — item_ht")
for nhan, gt in (("số âm", -1), ("chuỗi '12'", "12"), ("true", True), ("NaN", float("nan")), ("vô cực", float("inf")),
		("10¹²", 10**12), ("danh sách", [12])):
	hong(f"item_ht[2] là {nhan}", lambda r: gan(r, "item_ht", 2, gt), "item_ht[2] phải là số không âm")
loi("NaN trong item_ht đi vào từ chữ JSON (Python đọc được 'NaN')", lambda chu: D.giai_ma(D.tach_raw(chu)),
	J.replace('"item_ht": [10, null, 0]', '"item_ht": [10, NaN, 0]'), "item_ht[1] phải là số không âm")
c("bộ mặc định: hộp/thùng giữ đúng số của file, có số 0", [h["per_carton"] for h in CHUAN_KQ["items"]]
	== [20, 10, 4, 0, 30, 15, 12, 0, 12, 40, 50, 0, 100, 24, 24, 0])

print("C. giai_ma — rác bất kỳ chỉ ra LoiFile; lỗi lạ của Python không lọt ra ngoài")
RAC = [None, True, False, 0, -1, 5, 2.5, float("nan"), "", "rác-qzx7", [], [None], [[]], ["rác-qzx7"], [0], [0, 0, 0], {},
	{"rác-qzx7": 1}]
la, so_ca = [], 0


def thu_rac(raw, mo_ta):
	global so_ca
	so_ca += 1
	try:
		kq = D.giai_ma(raw)
		if not (isinstance(kq, dict) and len(kq) == 7):
			la.append(f"{mo_ta}: trả về thứ lạ")
	except D.LoiFile as e:
		if "qzx7" in str(e) or not str(e).startswith("File không đúng: "):
			la.append(f"{mo_ta}: thông báo {e}")
	except Exception as e:  # noqa: BLE001
		la.append(f"{mo_ta}: {type(e).__name__}")


for khoa in list(VI_MO) + ["IC"]:
	for q, rac in enumerate(RAC):
		thu_rac(dict(copy.deepcopy(VI_MO), **{khoa: rac}), f"{khoa} = rác {q}")
for khoa in VI_MO["F"]:
	for q, rac in enumerate(RAC):
		raw = copy.deepcopy(VI_MO)
		raw["F"][khoa] = rac
		thu_rac(raw, f"F.{khoa} = rác {q}")
for khoa in ("months", "custs", "cust_g", "cust_t", "items", "item_n", "item_g", "item_ht", "grps", "tinhs", "nhoms"):
	for vt in (0, -1):
		for q, rac in enumerate(RAC):
			raw = copy.deepcopy(VI_MO)
			raw[khoa][vt] = rac
			thu_rac(raw, f"{khoa}[{vt}] = rác {q}")
c(f"{so_ca} ca rác (mỗi khoá, mỗi dãy của F, phần tử đầu / cuối của mỗi danh sách × 18 thứ rác): hoặc nhận, hoặc"
	" LoiFile sạch — không TypeError / KeyError / IndexError nào lọt ra", not la and so_ca == (14 + 7 + 22) * 18, la[:8])
giu_ham = D._doc_day


def _no(s, khoa):
	raise ValueError("invalid literal for int() with base 36: 'ĐỘC-qzx7'")


D._doc_day = _no
try:
	loi("ValueError lạ của Python (thông báo có thể trích giá trị) bị giai_ma đổi thành LoiFile không trích gì", D.giai_ma,
		copy.deepcopy(VI_MO), "dữ liệu không đọc được", doc=["ĐỘC-qzx7", "invalid literal"])
finally:
	D._doc_day = giu_ham
duoc("… và sau khi trả hàm về chỗ cũ, khối vi mô lại giải được", D.giai_ma, copy.deepcopy(VI_MO),
	lambda kq: kq["facts"] == VM_DONG)

# ═══ D. Mốc gợi ý ════════════════════════════════════════════════════════════
print("D. Mốc gợi ý (suggested_cutover)")
M_T = [f"2024-{m:02d}" for m in range(1, 13)]


def bo_thang(*ban_ra):
	"""RAW một khách, một mã: tháng thứ q có bán ra ban_ra[q] (đồng); None = tháng không có dòng; (bán, trả) = có trả về."""
	rows = []
	for q, v in enumerate(ban_ra):
		if v is not None:
			s, t = v if isinstance(v, tuple) else (v, 0)
			rows.append(F.dong(M_T[q], TT_K[0]["name"], TT_M[0]["code"], s, t, 1, 0))
	return F.ma_hoa(rows, M_T[:len(ban_ra)], TT_K, TT_M, ic=False), rows, M_T[:len(ban_ra)]


def moc(nhan, mong, *ban_ra):
	raw, rows, months = bo_thang(*ban_ra)
	kq, e = chay(D.giai_ma, raw)
	ra = None if e else kq["suggested_cutover"]
	c(f"{nhan} → {mong}", e is None and ra == mong and moc_tay(rows, months) == mong,
		f"ra {ra}, tính tay {moc_tay(rows, months)}, {e}")


TR = 1_000_000
moc("các tháng xấp xỉ nhau, không có đuôi: tháng cuối", "2024-04", 5 * TR, 6 * TR, 4 * TR, 5 * TR)
moc("đuôi nhỏ hai tháng (2 % và 1 % trung vị): tháng cuối trước đuôi", "2024-04", 5 * TR, 6 * TR, 4 * TR, 5 * TR,
	100_000, 50_000)
moc("tháng cuối ĐÚNG bằng 10 % trung vị (5 tháng: trung vị 1.000.000 → ngưỡng 100.000): được tính", "2024-05",
	1 * TR, 2 * TR, 3 * TR, 200_000, 100_000)
moc("tháng cuối kém ngưỡng 1.000 đồng: lùi về tháng trước", "2024-04", 1 * TR, 2 * TR, 3 * TR, 200_000, 99_000)
moc("số tháng chẵn — trung vị = trung bình hai tháng giữa (1.005.000 → ngưỡng 100.500): 100.000 chưa đủ", "2024-03",
	1_000_000, 1_010_000, 3 * TR, 100_000)
moc("… 101.000 thì đủ", "2024-04", 1_000_000, 1_010_000, 3 * TR, 101_000)
moc("trung vị chẵn 10.050.000 → ngưỡng 1.005.000: tháng cuối ĐÚNG bằng ngưỡng là đủ (lấy một tháng giữa làm trung vị"
	" thì ngưỡng thành 1.010.000 và tháng đó hụt)", "2024-04", 10 * TR, 10_100_000, 30 * TR, 1_005_000)
moc("tháng không có dòng ở giữa và ở cuối không được chọn, không tính vào trung vị", "2024-04", 5 * TR, None,
	4 * TR, 6 * TR, None, None)
moc("tháng chỉ có trả về (bán ra 0) và tháng bán ra âm không tính vào trung vị, không được chọn", "2024-02",
	5 * TR, 4 * TR, (0, 300_000), -2 * TR, (0, 50_000))
moc("đuôi lớn (≥ 10 % trung vị) thì chính tháng cuối là mốc", "2024-06", 5 * TR, 6 * TR, 4 * TR, 5 * TR, 500_000, 600_000)
moc("tháng nhỏ nằm GIỮA không cắt mốc — lấy tháng CUỐI đạt ngưỡng", "2024-05", 5 * TR, 10_000, 6 * TR, 20_000,
	5 * TR, 30_000)
moc("chỉ một tháng", "2024-01", 7 * TR)
moc("không tháng nào có bán ra > 0 (chỉ trả về) → None", None, (0, 500_000), (0, 100_000), -1 * TR)
c("bộ mặc định: hai tháng đuôi 62 triệu và 15 triệu < 10 % trung vị (40 tháng kia đều trên 1.000 triệu) → mốc 2026-04",
	CHUAN_KQ["suggested_cutover"] == "2026-04" and [x["sales"] for x in CHUAN_KQ["by_month"][-2:]] == [62 * TR, 15 * TR]
	and min(x["sales"] for x in CHUAN_KQ["by_month"][:-2]) > 1_000 * TR)
# Một dòng TO tiền ở tháng cuối của file: các tháng khác mỗi tháng 9 dòng → 1 dòng ≥ 10 % của 9; 20 dòng thì không
NHIEU_K = [{"name": f"Khách thử nhiều dòng {k:02d}", "group": "NPP", "province": "Hà Nội"} for k in range(1, 21)]
for so_dong, mong in ((9, "2024-05"), (20, "2024-04")):
	dt = [F.dong(t, NHIEU_K[k]["name"], TT_M[0]["code"], TR, 0, 1, 0) for t in M_T[:4] for k in range(so_dong)]
	dt.append(F.dong(M_T[4], NHIEU_K[0]["name"], TT_M[0]["code"], 50 * TR, 0, 1, 0))
	kq, e = chay(D.giai_ma, F.ma_hoa(dt, M_T[:5], NHIEU_K, TT_M, ic=False))
	c(f"một dòng 50 triệu ở tháng cuối, các tháng trước mỗi tháng {so_dong} dòng → mốc {mong}", e is None
		and kq["suggested_cutover"] == mong == moc_tay(dt, M_T[:5]), (e, kq and kq["suggested_cutover"]))
# thang_ban_deu dùng cả cho số của hệ thống mới (ls_nap._ban_moi, ls._thang_co_hd): trả mọi tháng đạt ngưỡng, giữ thứ tự
deu = lambda *v: D.thang_ban_deu([{"month": M_T[i], "sales": x} for i, x in enumerate(v)])  # noqa: E731
c("thang_ban_deu: bỏ tháng lẻ ở đầu, giữa, cuối; đúng bằng ngưỡng là đủ (trung vị 4 triệu → 400.000)",
	deu(399_999, 5 * TR, 10_000, 4 * TR, 400_000, 6 * TR, 4 * TR, 0, 5 * TR) == [M_T[i] for i in (1, 3, 4, 5, 6, 8)],
	deu(399_999, 5 * TR, 10_000, 4 * TR, 400_000, 6 * TR, 4 * TR, 0, 5 * TR))
c("… một tháng duy nhất, dù nhỏ, là bán đều; không có gì / toàn số ≤ 0 → []", deu(1) == [M_T[0]] and deu() == []
	and deu(0, -5) == [])


def bt(*so, tu="2024-01", dong=True) -> list:
	"""by_month liền tháng từ `tu`: mỗi phần tử (triệu bán ra, số dòng), số trần = 100 dòng, None = bỏ hẳn tháng đó."""
	ra, n = [], int(tu[:4]) * 12 + int(tu[5:]) - 1
	for i, v in enumerate(so):
		s, r = v if isinstance(v, tuple) else (v, 100)
		if v is not None:
			t = f"{(n + i) // 12}-{(n + i) % 12 + 1:02d}"
			ra.append({"month": t, "sales": s * TR, "rows": r} if dong else {"month": t, "sales": s * TR})
	return ra


def deu2(nhan, mong, *so, **kw):
	x = bt(*so, **kw)
	ra = D.thang_ban_deu(x)
	tay = F.thang_deu({y["month"]: y["sales"] for y in x},
		{y["month"]: y["rows"] for y in x} if kw.get("dong", True) else None)
	c(f"thang_ban_deu: {nhan}", ra == tay == [M_T[i] for i in mong], (ra, tay))


deu2("một dòng to gấp mười lần cả tháng thường (1 dòng, trung vị 100) → không bán đều", (1, 2, 3),
	(5000, 1), 500, 500, 500)
deu2("… không có số dòng thì chỉ xét tiền như cũ", (0, 1, 2, 3), (5000, 1), 500, 500, 500, dong=False)
deu2("số dòng ĐÚNG bằng 10 % trung vị (100 → 10) là đủ, 9 dòng thì không", (0, 2, 3, 4),
	(500, 10), (500, 9), 500, 500, 500)
deu2("nhiều dòng mà ít tiền cũng không", (0, 1, 3), 500, 500, (49, 100), 500)
deu2("trung vị số dòng chỉ của tháng có bán ra > 0: ba tháng chỉ có trả về (0 đồng, 1 dòng) không kéo ngưỡng",
	(3, 4, 5), (0, 1), (0, 1), (0, 1), 500, 500, 500, (500, 9))
deu2("số tháng chẵn: trung vị số dòng = trung bình hai số giữa (100, 140 → 120 → ngưỡng 12): 11 dòng thiếu, 12 dòng đủ",
	(1, 2, 3, 4, 5), (500, 11), (500, 12), (500, 100), (500, 140), (500, 200), (500, 300))


def dau(nhan, mong, x, moi=False):
	ra = D.thang_dau_deu(x, moi=moi) if moi else D.thang_dau_deu(x)
	ban, dem = {y["month"]: y["sales"] for y in x}, {y["month"]: y["rows"] for y in x}
	tay = F.bat_dau_deu(ban, dem, moi)
	c(f"thang_dau_deu{' (hệ thống đang chạy)' if moi else ''}: {nhan} → {mong}", ra == mong == tay, (ra, tay))


dau("bán đều ngay từ đầu: tháng đầu", "2024-01", bt(5, 6, 4, 5))
dau("một dòng lẻ ít tiền mười mấy năm trước", "2024-01", bt((1, 1), tu="2009-11") + bt(50, 60, 40, 50))
dau("một dòng lẻ TO tiền ngay tháng trước", "2024-01", bt((90, 1), 50, 60, 40, 50, tu="2023-12"))
dau("một THÁNG bán đều đứng riêng (chạy thử, ghi sai ngày cả một mớ) không mở đầu gì", "2024-04",
	bt(50, None, None, 50, 60, 40))
dau("hai tháng bán đều cách nhau một tháng yếu không phải liền nhau", "2024-05", bt(50, (1, 100), 50, 1, 50, 60, 40))
dau("liền nhau qua năm: 12/2023 rồi 01/2024", "2023-12", bt(50, None, 50, 60, 40, tu="2023-10"))
dau("cùng tháng của hai năm, hay 01 và 12 cùng năm, không liền nhau", "2024-11",
	bt(50, tu="2022-12") + bt(50, tu="2023-12") + bt(50, 50, tu="2024-11"))
dau("không có dải hai tháng nào → tháng bán đều đầu tiên", "2024-01", bt(50, None, 60, None, 40))
dau("… hệ thống đang chạy → tháng bán đều cuối cùng (vừa bắt đầu tháng này)", "2024-05", bt(50, None, 60, None, 40), True)
dau("hệ thống đang chạy, có dải: như số cũ (dải đầu tiên)", "2024-03", bt(50, None, 60, 50, 40), True)
dau("tháng chạy thử to tiền rồi hệ thống mới vừa chạy một tháng → tháng vừa chạy", "2024-06",
	bt(80, None, None, None, None, 40), True)
dau("một hoá đơn to lùi ngày + một tháng vừa chạy", "2024-06", bt((900, 1), None, None, None, None, (400, 80)), True)
dau("chỉ một tháng", "2024-01", bt(7))
c("thang_dau_deu: không có tháng nào / không tháng nào có bán ra → None",
	all(D.thang_dau_deu(x, moi=moi) is None for x in ([], bt(0, 0)) for moi in (False, True)))
# Cả bộ mặc định thêm dòng ghi sai ngày (ls_fixture.LE)
for nhan, le in (("11/2009, 3 triệu", F.LE[:1]), ("12/2022, một dòng 9 tỷ", F.LE[2:]), ("cả ba", F.LE)):
	bo = F.them_dong(B, le)
	kq, e = chay(D.giai_ma, bo["raw"])
	c(f"bộ mặc định + dòng lẻ {nhan}: dòng giải ra == dòng trần, bắt đầu bán đều vẫn từ 2023-01, mốc gợi ý như cũ",
		e is None and dong_tu(kq) == bo["rows"] and kq["months"] == bo["months"]
		and D.thang_dau_deu(kq["by_month"]) == "2023-01" == F.bat_dau_deu(*F.theo_thang(bo["rows"]))
		and kq["suggested_cutover"] == F.MOC, (e, kq and D.thang_dau_deu(kq["by_month"])))
rnd, sai, chia = random.Random(20261223), [], {"dải": 0, "rời": 0, "không": 0}
for lan in range(6000):
	muc = rnd.choice([(0, 1, 2, 5, 9, 10, 11, 50, 100), (0, 100), (0, 3, 100, 101, 400)])
	x = [{"month": f"{2019 + i // 12}-{i % 12 + 1:02d}", "sales": rnd.choice(muc) * 1000,
		"rows": rnd.choice((1, 2, 9, 10, 11, 100))} for i in range(rnd.randint(1, 30)) if rnd.random() < .7]
	co_dong = rnd.random() < .8
	if not co_dong:
		for y in x:
			del y["rows"]
	ban = {y["month"]: y["sales"] for y in x}
	dem = {y["month"]: y["rows"] for y in x} if co_dong else None
	for moi in (False, True):
		if (D.thang_ban_deu(x), D.thang_dau_deu(x, moi=moi)) != (F.thang_deu(ban, dem), F.bat_dau_deu(ban, dem, moi)):
			sai.append((lan, moi))
	dau_cuoi = F.bat_dau_deu(ban, dem), F.bat_dau_deu(ban, dem, True)
	chia["không" if dau_cuoi[0] is None else "rời" if dau_cuoi[0] != dau_cuoi[1] else "dải"] += 1
c("6.000 bộ ngẫu nhiên (có / không có số dòng, có / không có dải): bằng bản tính bằng phân số",
	not sai and min(chia.values()) > 200, (sai[:3], chia))

# ═══ E. Tốc độ ═══════════════════════════════════════════════════════════════
print("E. Tốc độ")


def do_gio(ham, *a):
	"""→ (kết quả, giây đồng hồ, giây CPU). Ca thử xét giây CPU của chính tiến trình (time.process_time): bộ thử khác
	chạy song song trên cùng máy làm chậm đồng hồ, không làm đổi giây CPU — không đỏ giả."""
	t0, c0 = time.perf_counter(), time.process_time()
	kq = ham(*a)
	return kq, time.perf_counter() - t0, time.process_time() - c0


L = F.lon()
trang_lon = F.trang_html(L["raw"])
kq, giay, cpu = do_gio(lambda t: D.giai_ma(D.tach_raw(t)), trang_lon)
print(f"    150.000 dòng, trang {len(trang_lon) / 1e6:.1f} MB: tách + giải mã {giay:.2f} giây ({cpu:.2f} giây CPU)")
c("150.000 dòng × 1.800 khách × 240 mã × 101 tháng (cỡ file thật): tách + giải mã dưới 5 giây CPU", cpu < 5, f"{cpu:.2f} s")
c("… và tổng == tổng bộ sinh tự tính lúc sinh (không qua bộ giải mã)",
	kq["totals"] == L["totals"] and len(kq["facts"]) == 150_000
	and (len(kq["months"]), len(kq["customers"]), len(kq["items"])) == (101, 1_800, 240), (kq["totals"], L["totals"]))
c("… khoá (tháng, khách, mã) của 150.000 dòng tăng chặt, không lặp",
	all(a[:3] < b[:3] for a, b in zip(kq["facts"], kq["facts"][1:])))
raw_hong = dict(L["raw"], F=dict(L["raw"]["F"]))
so(raw_hong, "thung", 149_999, "+qzx7")
p, giay, cpu = do_gio(soat, D.giai_ma, raw_hong, ["F.thung[149999] không phải số hệ 36 hợp lệ"], ["qzx7"])
c("số hỏng ở dòng CUỐI của dãy cuối trong 150.000 dòng: báo đúng vị trí, dưới 5 giây CPU", not p and cpu < 5,
	p or f"{cpu:.2f} s")
L2 = F.lon(300_000)
kq, giay, cpu = do_gio(D.giai_ma, L2["raw"])
print(f"    300.000 dòng: giải mã {giay:.2f} giây ({cpu:.2f} giây CPU)")
c("300.000 dòng: giải mã dưới 5 giây CPU, tổng khớp (không có cấu trúc bậc hai)", cpu < 5 and kq["totals"] == L2["totals"],
	f"{cpu:.2f} s")
for tham_so in ((1, 1, 1, 1), (6, 2, 1, 3), (12, 3, 2, 2), (50, 1, 60, 1), (1_000, 20, 10, 5), (600, 3, 2, 600)):
	nho = F.lon(*tham_so)
	kq, e = chay(D.giai_ma, nho["raw"])
	c(f"lon{tham_so}: bộ sinh ra RAW hợp lệ ở cỡ nhỏ / sát sức chứa, tổng khớp", e is None and kq["totals"] == nho["totals"]
		and kq["totals"]["rows"] == tham_so[0], e)
c("lon() từ chối tham số quá sức chứa (nhiều dòng hơn tháng × khách × mã) hoặc ít dòng hơn số tháng",
	all(isinstance(chay(F.lon, *ts)[1], ValueError) for ts in ((13, 3, 2, 2), (2, 5, 5, 3), (10, 1, 1, 601), (5, 0, 1, 1))))
del L, L2, trang_lon, raw_hong, kq

# ═══ F. Chuẩn hoá tên ════════════════════════════════════════════════════════
print("F. n1 / n2 / z / la_ma_gia")
for nhan, ham, bang in (
	("n1: NFC, gập hoa thường, bỏ khoảng trắng hai đầu, gộp khoảng trắng giữa", K.n1, (
		("  NPP   THỬ  nghiệm\u00a0A ", "npp thử nghiệm a"), ("Khách thử Lân", "khách thử lân"),
		("ĐẠI LÝ ĐÀ NẴNG", "đại lý đà nẵng"),
		("a\tb\r\nc\u3000d", "a b c d"), (NFD("Lữ hành thử 02"), NFC("lữ hành thử 02")), ("", ""), ("   ", ""), (None, ""),
		(123, "123"), ("MH08-ĐẶC", "mh08-đặc"), ("(Không Rõ)", "(không rõ)"), ("Straße", "strasse"),
		("STRASSE", "strasse"))),
	("n2: n1 rồi bỏ dấu, đ → d", K.n2, (
		("Đại lý Lân", "dai ly lan"), ("Khách thử Lan", "khach thu lan"), ("ĐƯỜNG  Đỗ", "duong do"), ("Tấm", "tam"),
		("Tâm", "tam"), ("Tam", "tam"), ("MH08-ĐẶC", "mh08-dac"), ("(không rõ)", "(khong ro)"), ("Café", "cafe"),
		(NFD("Thừa Thiên Huế"), "thua thien hue"), ("a \u0301 b", "a b"), ("\u0301", ""), (None, ""),
		("Bánh 250g", "banh 250g"))),
	("z: n2 rồi gộp chữ cái lặp liền nhau (chữ số, dấu câu giữ nguyên)", K.z, (
		("Hàng TTết", "hang tet"), ("Hàng Tết", "hang tet"), ("HÀNG  TẾT", "hang tet"),
		("Hàng truyền thống", "hang truyen thong"),
		("Hộp", "hop"), ("MH100", "mh100"), ("MH10", "mh10"), ("aá", "a"), ("Bánh  nướng", "banh nuong"), ("a--b", "a--b"),
		("a a", "a a"), ("Sản phẩm", "san pham"), ("xxxx", "x"), (None, ""), ("11", "11"))),
):
	sai = [(vao, ham(vao), ra) for vao, ra in bang if ham(vao) != ra]
	c(f"{nhan} — {len(bang)} dòng viết tay", not sai, sai)
c("z gộp 'Hàng TTết' (gõ sai của hệ thống cũ) về cùng khoá với 'Hàng Tết' nhưng KHÔNG về 'Hàng truyền thống'",
	K.z("Hàng TTết") == K.z("Hàng Tết") != K.z("Hàng truyền thống"))
# Bảng bỏ dấu tiếng Việt viết tay — độc lập với unicodedata mà n2 dùng
_BANG = {"a": "àáảãạăằắẳẵặâầấẩẫậ", "e": "èéẻẽẹêềếểễệ", "i": "ìíỉĩị", "o": "òóỏõọôồốổỗộơờớởỡợ", "u": "ùúủũụưừứửữự",
	"y": "ỳýỷỹỵ",
	"d": "đ"}
BO_DAU = {ord(ch): goc for goc, ds in _BANG.items() for ch in NFC(ds)}
c("bảng bỏ dấu viết tay đủ 66 nguyên âm có dấu (12 nguyên âm × 5 thanh + ă â ê ô ơ ư) + đ", len(BO_DAU) == 67)
VIET = ([k["name"] for k in B["customers"]] + [h["code"] for h in B["items"]] + [h["name"] for h in B["items"]] + B["grps"]
	+ B["tinhs"] + B["nhoms"] + [s["name"] for s in F.SONG_KHACH] + [s["customer_name"] for s in F.SONG_KHACH]
	+ [s["name"] for s in F.SONG_HANG] + [s["item_name"] for s in F.SONG_HANG] + [s["item_group"] for s in F.SONG_HANG]
	+ list(F.TINH_MOI.values()) + list(F.NHOM_KHACH_SONG) + ["Quý Đôn  ỶÝỲỸỴ", "NGUYỄN THỊ ƯỚC ĐƯỢC", "Ờ Ở Ỡ ợ ữ Ự"])


def thuong(s):
	return " ".join(NFC(s).lower().split())


sai = [s for s in VIET if K.n1(s) != thuong(s) or K.n2(s) != thuong(s).translate(BO_DAU)]
c(f"{len(VIET)} chuỗi tiếng Việt (mọi tên / mã / nhãn của ls_fixture): n1 = NFC + chữ thường + gộp trắng; n2 = n1 qua"
	" bảng bỏ dấu viết tay", not sai and len(VIET) > 150, sai[:5])
c("n2 của mọi chuỗi tiếng Việt trên là ASCII", all(K.n2(s).isascii() for s in VIET))
LA = ["\u00df", "\u0130stanbul", "\u01c5", "\u0390", "\u1fb3", "\u0345", "\u01f0", "\ufb01", "\u2167",
	"\uff46\uff55\uff4c\uff4c",
	"a\u00a0b", "a\u3000b", "\tTab\n", "\u0110", "\u0111", "\u00f0", "e\u0301", "\u00e9", "o\u031b\u0301", "\u1edb",
	"\ud55c\uae00",
	"a \u0301 b", "\u0301", "\u017f", "\u1e9e", "\u212a", "\u212b", "\u2126", "\u03d5", "\u03c2", "\u1e9b\u0323",
	"\u01c6", "\u0149",
	"\ufb03", "A\u0308\u0301", "\u1fb7", "\U0001f600 Bánh", "x\u200by", "ABC abc", "  ", "0", "Ⅻ"]
KHO = VIET + LA
for ten, ham in (("n1", K.n1), ("n2", K.n2), ("z", K.z)):
	c(f"{ten}: bất động — f(f(s)) = f(s)", not [s for s in KHO if ham(ham(s)) != ham(s)])
	c(f"{ten}: không phụ thuộc dạng NFC / NFD của chữ đưa vào",
		not [s for s in KHO if not ham(NFD(s)) == ham(NFC(s)) == ham(s)])
	c(f"{ten}: không phụ thuộc HOA / thường", not [s for s in KHO if not ham(s.upper()) == ham(s.lower()) == ham(s)])
	c(f"{ten}: không phụ thuộc khoảng trắng thừa (đầu, cuối, giữa; tab, xuống dòng, dấu cách không ngắt)",
		not [s for s in KHO if ham(" \t" + s.replace(" ", " \u00a0\n ") + "\u3000 ") != ham(s)])
	c(f"{ten}: kết quả ở dạng NFC, không có khoảng trắng đầu / cuối / kép", not [s for s in KHO if ham(s) != NFC(ham(s))
		or ham(s) != " ".join(ham(s).split())])
c("n2 = n2 ∘ n1;  z = z ∘ n2 = z ∘ n1;  n1 ∘ n2 = n2 (n2 đã ở dạng n1)", not [s for s in KHO if K.n2(K.n1(s)) != K.n2(s)
	or K.z(K.n2(s)) != K.z(s) or K.z(K.n1(s)) != K.z(s) or K.n1(K.n2(s)) != K.n2(s)])
c("n2: không còn dấu kết hợp (Mn), không còn 'đ'", not [s for s in KHO if "đ" in K.n2(s)
	or any(unicodedata.category(ch) == "Mn" for ch in K.n2(s))])
c("z: không còn hai CHỮ CÁI giống nhau đứng liền",
	not [s for s in KHO if any(a == b and a.isalpha() for a, b in zip(K.z(s), K.z(s)[1:]))])
c("n1 phân biệt dấu, n2 thì không: n1('Lan') ≠ n1('Lân'), n2('Lan') = n2('Lân') = n2('LẤN')", K.n1("Lan") != K.n1("Lân")
	and K.n2("Lan") == K.n2("Lân") == K.n2("LẤN") == "lan")
c("la_ma_gia: mã bọc trong ngoặc đơn (bỏ qua khoảng trắng hai đầu)",
	all(K.la_ma_gia(x) for x in ("(không rõ)", " (không rõ) ", "(x)", "()", "(KHÁC)", "(a)(b)"))
	and not any(K.la_ma_gia(x)
		for x in ("", None, "(", ")", "MH01", "(a) b", "a (b)", "MH(01)", "mh 07 thử", "không rõ", 5)))

# ═══ G. Luật khớp ════════════════════════════════════════════════════════════
print("G. Khớp khách (đặc tả §4.1) — kỳ vọng viết tay")


def kk(nhan, cu, song, mong):
	kq, e = chay(K.khop_khach, cu, song)
	c(nhan, e is None and kq == mong, f"ra {kq}, mong {mong}, {e}")


def kh(nhan, cu, song, mong):
	kq, e = chay(K.khop_hang, cu, song)
	c(nhan, e is None and kq == mong, f"ra {kq}, mong {mong}, {e}")


A = "Khách thử A"
kk("khớp y nguyên → Customer.name", [A], [(A, A)], {0: A})
kk("khớp qua customer_name khi name là mã → trả về name", [A], [("KH-01", A)], {0: "KH-01"})
kk("khớp qua name khi customer_name khác hẳn", [A], [(A, "Tên in hoá đơn khác")], {0: A})
kk("khác hoa thường + khoảng trắng (cả dấu cách không ngắt) → bước 1", ["  KHÁCH   thử\u00a0a "], [(A, A)], {0: A})
kk("chỉ khác dấu → bước 2", ["Khach thu A"], [(A, A)], {0: A})
kk("vị trí trả về là vị trí trong danh sách cũ; bản ghi không khớp vắng mặt", ["Không có ai", A, "Cũng không"],
	[(A, A)], {1: A})
LAN, LAAN = "Khách thử Lan", "Khách thử Lân"
kk("VÍ DỤ CỦA ĐẶC TẢ: cũ 'Lan' + cũ 'Lân', đang dùng 'Lân' → chỉ cũ 'Lân' được nối, 'Lan' để trống", [LAN, LAAN],
	[(LAAN, LAAN)], {1: LAAN})
kk("… đổi thứ tự hai bản ghi cũ: kết quả vẫn theo tên, không theo vị trí", [LAAN, LAN], [(LAAN, LAAN)], {0: LAAN})
kk("chỉ có cũ 'Lan', đang dùng 'Lân' → nối ở bước 2", [LAN], [(LAAN, LAAN)], {0: LAAN})
kk("cũ 'Tam' + cũ 'Tâm', đang dùng 'Tấm' → không ai được nối (hai bản ghi cũ cùng khoá không dấu)",
	["Siêu thị thử Tam", "Siêu thị thử Tâm"], [("Siêu thị thử Tấm", "Siêu thị thử Tấm")], {})
kk("hai bản ghi cũ chỉ khác hoa thường + dấu cách, đang dùng có đúng tên đó → không ai được nối (điều kiện b)",
	["Showroom thử 02", "SHOWROOM  THỬ 02"], [("Showroom thử 02", "Showroom thử 02")], {})
kk("hai Customer đang dùng cùng khoá (trùng customer_name) → không nối (điều kiện a)", [A],
	[("KH-01", A), ("KH-02", "KHÁCH THỬ A")], {})
kk("đang dùng 'Lân' và 'Lấn': cũ 'Lan' không nối được (khoá không dấu có hai chủ)", ["Lan"],
	[("Lân", "Lân"), ("Lấn", "Lấn")], {})
kk("… nhưng cũ 'Lân' và cũ 'Lấn' mỗi cái nối đúng một (khớp y nguyên ở bước 1)", ["Lấn", "Lân"],
	[("Lân", "Lân"), ("Lấn", "Lấn")],
	{0: "Lấn", 1: "Lân"})
kk("(a) đếm cả Customer ĐÃ nối ở bước trước: 'kh-01' nối KH-01 ở bước 1; bước 2 khoá 'khach thu lan' có ở KH-01 và"
	" KH-02 → cũ 'Khach thu Lan' không được nối vào KH-02", ["kh-01", "Khach thu Lan"],
	[("KH-01", LAAN), ("KH-02", "Khách thử Lấn")],
	{0: "KH-01"})
kk("(c) Customer đã nối ở bước 1 không nhận thêm ở bước 2", ["kh-01", "Dai ly thu Lan"],
	[("KH-01", "Đại lý thử Lân")], {0: "KH-01"})
kk("(d) hai bản ghi cũ tới CÙNG một Customer qua hai khoá khác nhau (mã và tên) trong bước 1 → không ai được nối",
	["kh-1", "Đại lý Thử Một"], [("KH-1", "Đại lý Thử Một")], {})
kk("(d) … cũng vậy ở bước 2", ["KH-E1", "Dai ly Thu Mot"], [("KH-Ê1", "Đại lý Thử Một")], {})
# (d) bản chặt: Customer bị hai bản ghi cũ trở lên CHẠM trong một bước thì bị tranh — bước đó không ai được nối, và
# Customer bị chặn ở MỌI bước sau (kể cả với bản ghi cũ chỉ khớp ở bước sau bằng một khoá riêng).
kk("(d) bị tranh ở bước 1 → chặn cả bước 2: 'Bánh Hà' (name) và 'Bánh Hà Nội' (customer_name) cùng chạm một Customer;"
	" bước 2 'Bánh Hà' có khoá không dấu riêng nhưng Customer đã bị tranh", ["Bánh Hà", "Bánh Hà Nội", "Bánh Hạ Nội"],
	[("Bánh Hà", "Bánh Hà Nội")], {})
kk("(d) bị tranh ở bước 1 → chặn cả bước 2: 'lán' (qua customer_name 'LÁN') và 'KH1' (qua name) cùng chạm 'kh1'"
	" → bước 2 'KH1' không được nối lại; 'l  an' nối 'TÂM' qua customer_name ở bước 1; 'lân' / 'lán' chung khoá"
	" không dấu",
	["lân", "lán", "l  an", "TAM", "KH1"], [("kh1", "LÁN"), ("KH-1", ""), ("KH-2", None), ("TÂM", "l  an")], {2: "TÂM"})
kk("(d) 'chạm' tính cả bản ghi cũ RỚT ở (b): 'Lân' + 'LÂN' (trùng khoá) cùng chạm Customer ở bước 1 → bị tranh;"
	" 'Quan thu Banh Mi' chỉ khớp ở bước 2 cũng không được nối", ["Lân", "LÂN", "Quan thu Banh Mi"],
	[("Lân", "Quán thử Bánh Mì")], {})
kk("(d) 'chạm' tính cả bản ghi cũ RỚT ở (a): 'Lan' chạm cả 'Lân' lẫn 'Lấn' ở bước 2 (không nối được vì hai chủ) —"
	" nhưng 'Lan' đi một mình thì không Customer nào bị tranh", ["Lan", "Khách thử Lấn"],
	[("Lân", "Lân"), ("Lấn", "Khách thử Lấn")], {1: "Lấn"})
kk("bị tranh ở bước 2 không ảnh hưởng nối ở bước 1 (bước trước được ưu tiên)",
	["KH-1", "Dai ly Thu Mot", "Đại lý Thứ Một"], [("KH-1", "Đại lý Thử Một")], {0: "KH-1"})
kk("Customer bị tranh không kéo theo Customer khác: 'kh-1' + 'Đại lý Thử Một' tranh KH-1, 'KH-2' vẫn nối",
	["kh-1", "Đại lý Thử Một", "KH-2"], [("KH-1", "Đại lý Thử Một"), ("KH-2", "Đại lý Thử Hai")], {2: "KH-2"})
kk("bước trước được ưu tiên: 'KH-1' khớp ở bước 1 thì 'Dai ly Thu Mot' (chỉ khớp ở bước 2) không tranh được",
	["KH-1", "Dai ly Thu Mot"], [("KH-1", "Đại lý Thử Một")], {0: "KH-1"})
kk("bước 1 thắng bước 2: cũ có dấu và cũ không dấu, đang dùng cũng có cả hai → nối 1 : 1 theo tên y nguyên",
	[A, "Khach thu A", "KHÁCH THỨ A"], [(A, A), ("Khach thu A", "Khach thu A")], {0: A, 1: "Khach thu A"})
# Thứ tự bước quyết định ai được nối: Customer có name "Khách thử Lân" và customer_name "Quán thử Bánh Mì".
#  - bước 1 (n1): cũ "Khách thử Lân" khớp y nguyên qua name → được nối;
#  - bước 2 (n2): cũ "Quan thu Banh Mi" tới cùng Customer qua customer_name nhưng Customer đã có chủ → để trống
#    (còn cũ "Khách thử Lan" chung khoá không dấu với "Khách thử Lân" → cũng để trống).
# Nếu chạy n2 trước: "Lân"/"Lan" chung khoá → không ai; "Quan thu Banh Mi" một mình → được nối — SAI.
kk("bước 1 (n1) được ưu tiên tuyệt đối: Customer khớp y nguyên ở bước 1 không bị bản ghi cũ chỉ khớp không dấu giành mất",
	[LAAN, LAN, "Quan thu Banh Mi"], [(LAAN, "Quán thử Bánh Mì")], {0: LAAN})
kk("tên rỗng / None / toàn dấu cách không bao giờ khớp (kể cả với Customer tên rỗng)", ["", None, "   "],
	[("", ""), ("KH-01", ""), ("KH-02", None), (None, A)], {})
# Từng dòng một: hai dòng chung customer_name thì (a) đã chặn rồi, không thử được việc bỏ dòng không có name.
kk("Customer có name None bị bỏ qua (không có gì để nối vào), dù customer_name khớp y nguyên", [A], [(None, A)], {})
kk("Customer có name rỗng bị bỏ qua, dù customer_name khớp y nguyên", [A], [("", A)], {})
kk("customer_name rỗng / None: vẫn khớp được qua name", ["kh-01", "KH-02"], [("KH-01", ""), ("KH-02", None)],
	{0: "KH-01", 1: "KH-02"})
T02 = "Lữ hành thử 02"
kk("tên cũ lưu dạng NFD khớp tên đang dùng dạng NFC ngay ở BƯỚC 1 (bản không dấu của nó để trống)",
	[NFD(T02), "Lu hanh thu 02"],
	[(T02, T02)], {0: T02})
kk("tên đang dùng lưu dạng NFD: vẫn khớp, và trả về đúng name như đã đưa vào", ["LỮ HÀNH THỬ 02"], [(NFD(T02), NFD(T02))],
	{0: NFD(T02)})
kk("name và customer_name của một Customer chuẩn hoá về CÙNG khoá → vẫn là một Customer, nối bình thường", [A],
	[("khách thử a", "KHÁCH  THỬ A")], {0: "khách thử a"})
kk("danh sách đang dùng lặp một Customer hai lần → vẫn là một", [A], [("KH-01", A), ("KH-01", A)], {0: "KH-01"})
kk("dòng đang dùng là list (không phải tuple), đầu vào là generator → nhận", (x for x in [A]),
	([a, b] for a, b in [("KH-01", A)]),
	{0: "KH-01"})
kk("không có gì để khớp", [], [], {})
kk("None / None", None, None, {})
kk("có khách cũ, không có Customer nào", [A, LAN], [], {})
cu_k = [k["name"] for k in B["customers"]]
song_k = [(s["name"], s["customer_name"]) for s in F.SONG_KHACH]
kq = K.khop_khach(cu_k, song_k)
c("ls_fixture: 30 khách cũ × 22 Customer khuyến nghị → đúng bảng KHOP_KHACH viết tay",
	{ten: kq.get(vt) for vt, ten in enumerate(cu_k)} == F.KHOP_KHACH and len(F.KHOP_KHACH) == 30,
	{ten: (kq.get(vt), F.KHOP_KHACH.get(ten)) for vt, ten in enumerate(cu_k) if kq.get(vt) != F.KHOP_KHACH.get(ten)})
c("… 1 : 1 — không Customer nào nhận hai khách cũ; 19 khách cũ được nối, 11 để trống; kết quả xếp theo vị trí",
	len(set(kq.values())) == len(kq) == 19 and list(kq) == sorted(kq)
	and set(kq.values()) <= {s["name"] for s in F.SONG_KHACH})
c("… đảo thứ tự danh sách đang dùng và danh sách cũ: kết quả theo TÊN không đổi", {cu_k[::-1][vt]: ten for vt, ten in
	K.khop_khach(cu_k[::-1], song_k[::-1]).items()} == {ten: v for ten, v in F.KHOP_KHACH.items() if v})

print("G. Khớp mã hàng — kỳ vọng viết tay")
BA = "Bánh thử A"
kh("khớp theo mã (tên hàng đã đổi vẫn nối)", [("MH01", "Tên cũ")], [("MH01", "Tên mới khác")], {0: "MH01"})
kh("mã khác hoa thường + khoảng trắng → bước 1", [("mh 07 thử", "x")], [("MH  07 THỬ", "y")], {0: "MH  07 THỬ"})
kh("mã chỉ khác dấu → bước 2", [("MH08-ĐẶC", "x")], [("MH08-DAC", "y")], {0: "MH08-DAC"})
kh("mã khác hẳn, TÊN hàng trùng (khác hoa thường) → bước 3", [("MH09", "Bánh thử dừa 300g")],
	[("SP-THU-0009", "BÁNH THỬ  DỪA 300G")], {0: "SP-THU-0009"})
kh("bước 3 so tên hàng có dấu (n1): tên chỉ khác dấu KHÔNG nối", [("MH09", "Banh thu dua 300g")],
	[("SP-THU-0009", "Bánh thử dừa 300g")], {})
kh("mã được ưu tiên hơn tên hàng", [("MH01", BA)], [("MH01", "Tên khác"), ("SP-9", BA)], {0: "MH01"})
kh("bước 2 (mã không dấu) được ưu tiên hơn bước 3 (tên hàng)", [("MH08-ĐẶC", BA)],
	[("MH08-DAC", "x"), ("SP-1", BA)], {0: "MH08-DAC"})
kh("(c) Item đã nối theo mã không nhận thêm mã cũ khác qua tên hàng", [("MH01", "x"), ("KHAC-1", "Bánh thử B")],
	[("MH01", "Bánh thử B")], {0: "MH01"})
kh("hai mã cũ trùng tên hàng, một Item mang tên đó → không ai được nối",
	[("MH14", "Bánh thử gấc"), ("MH15", "Bánh thử gấc")],
	[("SP-14", "Bánh thử gấc")], {})
kh("(d) bản chặt: hai mã cũ chung khoá n1 cùng chạm Item ở bước 1 (rớt ở b) → Item bị tranh → bước 3 mã khác"
	" mang đúng tên hàng của Item cũng không được nối", [("MH01", "x"), ("mh01", "y"), ("KHAC-9", "Bánh thử B")],
	[("MH01", "Bánh thử B")], {})
kh("(d) … bị tranh ở bước 2 (hai mã cũ chỉ khác dấu) → chặn bước 3",
	[("MH08-ĐẶC", "a"), ("MH08-DẶC", "b"), ("X-1", "Bánh thử B")], [("MH08-DAC", "Bánh thử B")], {})
kh("(d) mã giả cũng CHẠM: hai mã giả trùng mã của Item → Item bị tranh → bước 3 không nối",
	[("(không rõ)", "a"), ("(KHÔNG RÕ)", "b"), ("MH-9", "Bánh thử B")], [("(không rõ)", "Bánh thử B")], {})
kh("(d) một mã giả chạm một mình thì Item KHÔNG bị tranh (mã giả không được nối, mã khác vẫn nối theo tên)",
	[("(không rõ)", "a"), ("MH-9", "Bánh thử B")], [("(không rõ)", "Bánh thử B")], {1: "(không rõ)"})
kh("(b) đếm cả mã cũ ĐÃ nối ở bước trước: MH14 nối theo mã; MH15 trùng tên hàng với nó nên không được nối SP-14 ở bước 3",
	[("MH14", "Bánh thử gấc"), ("MH15", "Bánh thử gấc")], [("MH14", "Tên khác"), ("SP-14", "Bánh thử gấc")], {0: "MH14"})
kh("hai mã cũ chỉ khác dấu, đang dùng có mã không dấu → mã y nguyên nối ở bước 1, mã có dấu để trống (như Lan / Lân)",
	[("MH08-ĐẶC", "a"), ("MH08-DAC", "b")], [("MH08-DAC", "c")], {1: "MH08-DAC"})
kh("hai Item đang dùng trùng tên hàng → bước 3 không nối", [("MH09", BA)], [("SP-1", BA), ("SP-2", "bánh thử a")], {})
kh("mã giả '(không rõ)' không bao giờ được nối, kể cả khi mã và tên trùng y nguyên", [("(không rõ)", "Hàng thử không rõ")],
	[("(không rõ)", "Hàng thử không rõ")], {})
kh("mã giả có khoảng trắng hai đầu cũng vậy", [(" (kr) ", BA)], [("(kr)", BA)], {})
kh("mã giả vẫn được ĐẾM ở (b): mã thật trùng tên hàng với mã giả thì không nối qua tên", [("(không rõ)", BA), ("MH77", BA)],
	[("SP-1", BA)], {})
kh("mã giả không cản mã thật nối theo MÃ", [("(không rõ)", "Hàng thử X"), ("MH77", "Hàng thử Y")], [("MH77", "z")],
	{1: "MH77"})
kh("mã cũ rỗng / None: vẫn nối được qua tên hàng", [("", BA), (None, "Bánh thử B")], [("SP-1", BA), ("SP-2", "Bánh thử B")],
	{0: "SP-1", 1: "SP-2"})
kh("tên hàng rỗng / None không bao giờ khớp nhau", [("X1", ""), ("X2", None)], [("Y1", ""), ("Y2", None)], {})
kh("Item có name None bị bỏ qua, dù item_name khớp y nguyên", [("MH01", BA)], [(None, BA)], {})
kh("… name rỗng cũng vậy", [("MH01", BA)], [("", BA)], {})
kh("không so chéo trường: mã cũ với item_name, tên hàng cũ với Item.name", [("MH50", "SP-9")], [("SP-9", "MH50")], {})
kh("không có gì để khớp", [], [], {})
kh("None / None", None, None, {})
cu_h = [(h["code"], h["name"]) for h in B["items"]]
song_h = [(s["name"], s["item_name"]) for s in F.SONG_HANG]
kq = K.khop_hang(cu_h, song_h)
c("ls_fixture: 16 mã cũ × 13 Item khuyến nghị → đúng bảng KHOP_HANG viết tay",
	{ma: kq.get(vt) for vt, (ma, _t) in enumerate(cu_h)} == F.KHOP_HANG and len(F.KHOP_HANG) == 16,
	{ma: (kq.get(vt), F.KHOP_HANG.get(ma)) for vt, (ma, _t) in enumerate(cu_h) if kq.get(vt) != F.KHOP_HANG.get(ma)})
c("… 1 : 1; 10 mã được nối, 6 để trống; mã giả không được nối dù MH-KHAC mang đúng tên hàng của nó",
	len(set(kq.values())) == len(kq) == 10 and "MH-KHAC" not in kq.values() and F.KHOP_HANG["(không rõ)"] is None)

print("G. Đối chiếu ngẫu nhiên với bản viết lại NGÂY THƠ của đặc tả §4.1 (luật (d) bản chặt)")
LY_DO = {}  # luật nào đã chặn ít nhất một lần trong các bộ ngẫu nhiên: (a) (b) (c) (d) (d sau) + bước đã nối


def k1_tay(s):
	return "" if s is None else thuong(str(s))  # NFC + chữ thường + gộp trắng: đúng n1 với chữ Việt (đã soát ở mục F)


def k2_tay(s):
	return k1_tay(s).translate(BO_DAU)


def la_gia_tay(ma):
	t = (ma or "").strip()
	return len(t) >= 2 and t[0] == "(" and t[-1] == ")"


def dem_ly_do(khoa):
	LY_DO[khoa] = LY_DO.get(khoa, 0) + 1


def khop_ngay_tho(buoc, cu, song, cam=frozenset()):
	"""§4.1 chép thẳng từ câu chữ, đếm bằng vòng lặp lồng (chậm, dễ đọc). buoc = [(khoá cũ, tập khoá đang dùng)]
	→ {vị trí cũ: vị trí đang dùng}.

	Luật (d) bản chặt: bản ghi đang dùng mà HAI bản ghi cũ CHƯA NỐI trở lên CHẠM tới trong một bước (khoá cũ khác
	rỗng nằm trong tập khoá của nó — dù bản ghi cũ đó có đạt (a), (b) hay không, mã giả cũng tính) là bị TRANH:
	bước đó không ai được nối vào nó, và nó bị chặn ở mọi bước sau."""
	noi = {}
	bi_tranh = set()
	for b, (k_cu, k_song) in enumerate(buoc):
		cham = {j: [i for i, x in enumerate(cu) if i not in noi and k_cu(x) and k_cu(x) in k_song(y)]
			for j, y in enumerate(song)}
		moi = {}
		for i, x in enumerate(cu):
			khoa = k_cu(x)
			if i in noi or i in cam or not khoa:
				continue
			chu = [j for j, y in enumerate(song) if khoa in k_song(y)]  # (a) đếm trên MỌI bản ghi đang dùng
			cung = [i2 for i2, x2 in enumerate(cu) if k_cu(x2) == khoa]  # (b) đếm trên MỌI bản ghi cũ
			if len(chu) != 1:
				if len(chu) > 1:
					dem_ly_do("a")
				continue
			if len(cung) != 1:
				dem_ly_do("b")
				continue
			if chu[0] in noi.values():  # (c) đã có chủ từ bước trước
				dem_ly_do("c")
				continue
			if chu[0] in bi_tranh:  # (c) đã bị tranh ở bước trước
				dem_ly_do("d sau")
				continue
			if len(cham[chu[0]]) != 1:  # (d) bản ghi cũ khác cũng chạm nó trong bước này
				dem_ly_do("d")
				continue
			moi[i] = chu[0]
			dem_ly_do(f"bước {b + 1}")
		noi.update(moi)
		bi_tranh |= {j for j, ds in cham.items() if len(ds) > 1}
	return noi


def bien_the(rnd, s):
	if s is None or not rnd.randint(0, 2):
		return s
	return rnd.choice([s.upper(), s.lower(), "  " + s.replace(" ", " \u00a0 ") + " ", NFD(s), NFD(s.upper())])


def xao(rnd, ham, cu, song):
	"""Chạy `ham` trên danh sách cũ và danh sách đang dùng đã XÁO thứ tự; trả kết quả theo vị trí cũ BAN ĐẦU."""
	vt = list(range(len(cu)))
	rnd.shuffle(vt)
	song2 = list(song)
	rnd.shuffle(song2)
	kq, e = chay(ham, [cu[i] for i in vt], song2)
	return (None if kq is None else {vt[i]: v for i, v in kq.items()}), e


rnd = random.Random(4110)
BUOC_KHACH = [(k1_tay, lambda y: {k1_tay(y[0]), k1_tay(y[1])}), (k2_tay, lambda y: {k2_tay(y[0]), k2_tay(y[1])})]
TEN_GOC = ["Khách thử Lan", "Khách thử Lân", "Khách thử Lấn", "Khach thu Lan", "Đại lý thử Đức", "Dai ly thu Duc",
	"Quán thử Bánh Mì", "Quan thu Banh Mi", "Khách thử An", "Khách thử Ân", "KH-01", "KH-02", ""]
lech_k = []
for _lan in range(4000):
	cu = [bien_the(rnd, rnd.choice(TEN_GOC + [None])) for _ in range(rnd.randint(0, 7))]
	ten_song = rnd.sample(["KH-01", "KH-02", "KH-03", "Khách thử Lân", "Khach thu Lan", "Đại lý thử Đức", "kh-01"],
		rnd.randint(0, 5))
	song = [(t, bien_the(rnd, rnd.choice(TEN_GOC + [None]))) for t in ten_song]
	mong = {i: song[j][0] for i, j in sorted(khop_ngay_tho(BUOC_KHACH, cu, song).items())}
	kq, e = chay(K.khop_khach, cu, song)
	kq2, e2 = xao(rnd, K.khop_khach, cu, song)
	if e is not None or e2 is not None or kq != mong or kq2 != mong:
		lech_k.append((cu, song, kq, kq2, mong, e, e2))
c("4.000 bộ khách ngẫu nhiên (tên trùng khoá n1 / n2, name là mã, customer_name rỗng, chữ HOA, NFD, dấu cách thừa):"
	" khop_khach == bản ngây thơ, cả khi XÁO thứ tự hai danh sách đầu vào", not lech_k, lech_k[:2])
c("… các bộ ngẫu nhiên đã chạm đủ (a) (b) (c) (d), bị chặn vì đã bị tranh ở bước trước, và nối được ở cả hai bước",
	all(LY_DO.get(k, 0) > 20 for k in ("a", "b", "c", "d", "d sau", "bước 1", "bước 2")), LY_DO)
LY_DO.clear()
BUOC_HANG = [(lambda x: k1_tay(x[0]), lambda y: {k1_tay(y[0])}), (lambda x: k2_tay(x[0]), lambda y: {k2_tay(y[0])}),
	(lambda x: k1_tay(x[1]), lambda y: {k1_tay(y[1])})]
MA_GOC = ["MH01", "MH 01", "MH08-ĐẶC", "MH08-DAC", "MH08-DẶC", "(không rõ)", " (KR) ", "SP-1", "", None]
TEN_HANG = ["Bánh thử A", "Banh thu A", "Kẹo thử B", "Kẹo thử  b", "", None]
lech_h = []
for _lan in range(4000):
	cu = [(bien_the(rnd, rnd.choice(MA_GOC)), bien_the(rnd, rnd.choice(TEN_HANG))) for _ in range(rnd.randint(0, 7))]
	ma_song = rnd.sample(["MH01", "mh 01", "MH08-DAC", "MH08-ĐẶC", "SP-1", "SP-2", "(không rõ)"], rnd.randint(0, 5))
	song = [(m, bien_the(rnd, rnd.choice(TEN_HANG))) for m in ma_song]
	cam = frozenset(i for i, x in enumerate(cu) if la_gia_tay(x[0]))
	mong = {i: song[j][0] for i, j in sorted(khop_ngay_tho(BUOC_HANG, cu, song, cam).items())}
	kq, e = chay(K.khop_hang, cu, song)
	kq2, e2 = xao(rnd, K.khop_hang, cu, song)
	if e is not None or e2 is not None or kq != mong or kq2 != mong:
		lech_h.append((cu, song, kq, kq2, mong, e, e2))
c("4.000 bộ mã hàng ngẫu nhiên (mã trùng khoá n1 / n2, mã giả, tên hàng trùng, rỗng / None): khop_hang == bản ngây thơ,"
	" cả khi XÁO thứ tự hai danh sách đầu vào", not lech_h, lech_h[:2])
# Với mã hàng, mỗi Item chỉ có MỘT khoá ở mỗi bước: hai mã cũ cùng chạm một Item thì chung khoá và cả hai đã rớt ở (b)
# — nên "đạt (a) (b) (c) mà vẫn rớt ở (d)" không bao giờ xảy ra. Nhưng Item đó vẫn BỊ TRANH và bị chặn ở bước sau
# ("d sau"): mã cũ thứ ba mang đúng tên hàng của Item không được nối ở bước 3.
c("… các bộ ngẫu nhiên đã chạm đủ (a) (b) (c), bị chặn vì đã bị tranh ở bước trước, nối được ở cả ba bước, và"
	" '(d) trong cùng bước' không lần nào xảy ra",
	all(LY_DO.get(k, 0) > 20 for k in ("a", "b", "c", "d sau", "bước 1", "bước 2", "bước 3")) and "d" not in LY_DO,
	LY_DO)

print("G. Giữ liên kết đang có (chot_khach / chot_hang) — kỳ vọng viết tay")
# dang: {vị trí: (bản ghi đang dùng | None, sửa tay)}; kỳ vọng: [(bản ghi | None, sửa tay)] theo vị trí. Danh sách đang
# dùng ở mỗi ca là SAU khi khách / mã đã bị đổi trên ERPNext: ô Link của dòng cũ đã được Frappe sửa theo tên mới.


def ck(nhan, cu, song, dang, mong):
	kq, e = chay(K.chot_khach, cu, song, dang)
	c(nhan, e is None and kq == mong, f"ra {kq}, mong {mong}, {e}")


def ch(nhan, cu, song, dang, mong):
	kq, e = chay(K.chot_hang, cu, song, dang)
	c(nhan, e is None and kq == mong, f"ra {kq}, mong {mong}, {e}")


B_, KHONG = "Đại lý thử B", (None, 0)
ck("khách đổi cả name lẫn customer_name: không khoá nào còn khớp → vẫn giữ", [A], [("Khách thử mới", "Khách thử mới")],
	{0: ("Khách thử mới", 0)}, [("Khách thử mới", 0)])
ck("mã khách là mã số, chỉ đổi customer_name → vẫn giữ", [A, B_], [("KH-01", "Tên thử khác"), ("KH-02", B_)],
	{0: ("KH-01", 0), 1: ("KH-02", 0)}, [("KH-01", 0), ("KH-02", 0)])
ck("gộp khách A vào khách B: cả hai dòng cũ đang trỏ B → giữ cả hai (dù khớp theo tên chỉ ra dòng B)", [A, B_],
	[(B_, B_)], {0: (B_, 0), 1: (B_, 0)}, [(B_, 0), (B_, 0)])
ck("tạo thêm khách thứ hai trùng tên: dòng đang nối khách nào giữ khách đó", [A], [("KH-01", A), ("KH-02", A)],
	{0: ("KH-01", 0)}, [("KH-01", 0)])
ck("… dòng chưa nối thì vẫn để trống (hai khách cùng tên, không biết là ai)", [A], [("KH-01", A), ("KH-02", A)], {},
	[KHONG])
ck("đang khớp lỏng 'Lân' → 'Lan', nay có khách đúng tên 'Lân' → chuyển sang 'Lân'", [LAAN], [(LAN, LAN), (LAAN, LAAN)],
	{0: (LAN, 0)}, [(LAAN, 0)])
ck("đích bị xoá (bên gọi không đưa liên kết treo vào) → khớp lại từ đầu", [A], [("KH-02", A)], {}, [("KH-02", 0)])
ck("file mới có thêm dòng cũ đúng tên hơn: dòng mới lấy đích, dòng lỏng để trống", [LAAN, LAN], [(LAN, LAN)],
	{0: (LAN, 0)}, [KHONG, (LAN, 0)])
ck("khách của A đổi customer_name thành đúng tên dòng cũ B chưa khớp → A giữ, B để trống", [A, B_], [("KH-01", B_)],
	{0: ("KH-01", 0)}, [("KH-01", 0), KHONG])
ck("… name còn là tên A, customer_name đã là tên B: hai dòng cùng bước → A giữ", [A, B_], [(A, B_)], {0: (A, 0)},
	[(A, 0), KHONG])
ck("đang khớp lỏng 'Lân' → 'Lan', khách 'Lan' đổi tên thành tên dòng cũ B: liên kết mất bước → không thua ai", [LAAN, B_],
	[(B_, B_)], {0: (B_, 0)}, [(B_, 0), KHONG])
ck("kết quả mới phải thắng MỌI liên kết nó vướng: 'Lân' khớp đúng tên khách 'Lân' nhưng khách đó đang thuộc dòng khác"
	" (đã đổi tên, không còn bước) → giữ liên kết lỏng", [LAAN, B_], [(LAN, LAN), (LAAN, LAAN)],
	{0: (LAN, 0), 1: (LAAN, 0)}, [(LAN, 0), (LAAN, 0)])
ck("… thắng cả hai thì cả hai bị gỡ: hai dòng lỏng đã gộp vào 'Lan', file mới có dòng đúng tên 'Lan'",
	[LAAN, "Khách thử Lấn", LAN], [(LAN, LAN)], {0: (LAN, 0), 1: (LAN, 0)}, [KHONG, KHONG, (LAN, 0)])
ck("… thắng một, thua một thì bỏ: dòng thứ hai không còn bước", [LAAN, B_, LAN], [(LAN, LAN)], {0: (LAN, 0), 1: (LAN, 0)},
	[(LAN, 0), (LAN, 0), KHONG])
DUC = "Đại lý thử Đức"
ck("liên kết đã thua ở bước sớm không còn cản bước muộn: 'Lân' chuyển sang khách đúng tên, khách cũ của nó về dòng khớp"
	" nó — trong một lượt, không phải bấm lần hai", [LAAN, "Dai ly thu Duc"], [(DUC, LAN), (LAAN, LAAN)], {0: (DUC, 0)},
	[(LAAN, 0), (DUC, 0)])
ck("… khách đúng tên 'Lân' đã gán tay cho dòng khác thì dòng 'Lân' ở lại khách cũ; dòng kia cũng chỉ khớp lỏng tới khách"
	" đó, CÙNG bước → không thắng", [LAAN, "Dai ly thu Duc", B_], [(DUC, LAN), (LAAN, LAAN)], {0: (DUC, 0), 2: (LAAN, 1)},
	[(DUC, 0), KHONG, (LAAN, 1)])
ck("sửa tay giữ nguyên, kể cả khi có khách đúng tên hơn", [LAAN], [(LAN, LAN), (LAAN, LAAN)], {0: (LAN, 1)}, [(LAN, 1)])
ck("sửa tay để trống giữ nguyên, dù khớp được", [A], [(A, A)], {0: (None, 1)}, [(None, 1)])
ck("kết quả tự khớp ở dòng sửa tay bị bỏ qua hoàn toàn: không đẩy dòng khác đang nối lỏng vào khách đó", [LAN, LAAN],
	[(LAN, LAN), (B_, B_)], {0: (B_, 1), 1: (LAN, 0)}, [(B_, 1), (LAN, 0)])
ck("đích đã có dòng gán tay → liên kết tự khớp khác tới đó bị bỏ, dù đúng tên", [A, B_], [(A, A)],
	{0: (A, 0), 1: (A, 1)}, [KHONG, (A, 1)])
ck("… và không nối mới vào đó", [A, B_], [(A, A)], {1: (A, 1)}, [KHONG, (A, 1)])
ck("… hai dòng gán tay cùng một khách đều giữ", [A, B_, LAN], [("KH-01", LAN)], {0: ("KH-01", 1), 1: ("KH-01", 1)},
	[("KH-01", 1), ("KH-01", 1), KHONG])
ck("kết quả mới tới khách đã gán tay cho dòng khác thì bỏ: dòng này giữ liên kết lỏng đang có", [LAAN, B_],
	[(LAN, LAN), (LAAN, LAAN)], {0: (LAN, 0), 1: (LAAN, 1)}, [(LAN, 0), (LAAN, 1)])
ck("khách vừa tạo chưa có trong danh sách (đọc trước khi nó được tạo): liên kết đang có vẫn giữ", [A], [(B_, B_)],
	{0: ("KH-77", 0)}, [("KH-77", 0)])
ck("(None, 0) = chưa có gì: khớp như thường", [A], [(A, A)], {0: (None, 0)}, [(A, 0)])
ck("không có dòng cũ nào", [], [(A, A)], {}, [])
ch("mã hàng đổi mã (tên hàng giữ nguyên) → giữ", [("MH01", BA)], [("SP-0001", BA)], {0: ("SP-0001", 0)}, [("SP-0001", 0)])
ch("mã hàng đổi cả mã lẫn tên → giữ", [("MH01", BA)], [("SP-0001", "Kẹo thử")], {0: ("SP-0001", 0)}, [("SP-0001", 0)])
ch("đang nối qua TÊN HÀNG (bước 3), nay có Item đúng mã (bước 1) → chuyển", [("MH01", BA)], [("SP-9", BA), ("MH01", "x")],
	{0: ("SP-9", 0)}, [("MH01", 0)])
ch("… có Item đúng mã nhưng khác dấu (bước 2) → cũng chuyển", [("MH08-ĐẶC", BA)], [("SP-9", BA), ("MH08-DAC", "x")],
	{0: ("SP-9", 0)}, [("MH08-DAC", 0)])
ch("đang nối theo mã khác dấu (bước 2): Item khác trùng TÊN HÀNG (bước 3) không giành được", [("MH08-ĐẶC", BA)],
	[("MH08-DAC", "x"), ("SP-9", BA)], {0: ("MH08-DAC", 0)}, [("MH08-DAC", 0)])
ch("mã giả không bao giờ có liên kết tự khớp, kể cả đang có; và không cản mã thật", [("(không rõ)", "x"), ("MH01", "y")],
	[("MH01", "z")], {0: ("MH01", 0)}, [KHONG, ("MH01", 0)])
ch("mã giả gán TAY thì giữ", [("(không rõ)", "x")], [("MH01", "z")], {0: ("MH01", 1)}, [("MH01", 1)])
ch("mã rỗng, tên hàng rỗng: không bước nào → liên kết đang có vẫn giữ", [("", None)], [("", ""), ("SP-1", None)],
	{0: ("SP-1", 0)}, [("SP-1", 0)])
c("chưa có liên kết nào: chot_khach / chot_hang == khop_khach / khop_hang (bộ mặc định của ls_fixture)",
	K.chot_khach(cu_k, song_k, {}) == [(F.KHOP_KHACH[t], 0) for t in cu_k]
	and K.chot_hang(cu_h, song_h, {}) == [(F.KHOP_HANG[m], 0) for m, _t in cu_h])

print("G. Giữ liên kết đang có — đối chiếu ngẫu nhiên với bản viết lại NGÂY THƠ")


def chot_ngay_tho(buoc, cu, song, dang, cam=frozenset()):
	"""Sáu luật chép từ câu chữ, không xếp thứ tự bước: cứ lặp "có kết quả mới nào thắng mọi liên kết đang có mà nó vướng
	thì dùng nó, gỡ các liên kết thua" tới khi không còn gì đổi."""
	def buoc_cua(i, ten):
		for b, (k_cu, k_song) in enumerate(buoc):
			if k_cu(cu[i]) and any(y[0] == ten and k_cu(cu[i]) in k_song(y) for y in song):
				return b
		return None
	tay = {i: d for i, (d, m) in dang.items() if m}
	co = {i: d for i, (d, m) in dang.items() if not m and d and i not in cam}  # luật 6
	dem_ly_do("mã giả đang nối") if any(i in cam and d and not m for i, (d, m) in dang.items()) else None
	cho = {}  # kết quả mới còn chờ: dòng → (đích, bước)
	for i, j in khop_ngay_tho(buoc, cu, song, cam).items():
		if i not in tay and co.get(i) != song[j][0]:  # luật 1
			cho[i] = (song[j][0], next(b for b, (k_cu, k_song) in enumerate(buoc)
				if k_cu(cu[i]) and [y for y in song if k_cu(cu[i]) in k_song(y)] == [song[j]]))
	doi = True
	while doi:
		doi = False
		for i, (dich, b) in list(cho.items()):
			if dich in tay.values():
				dem_ly_do("đích gán tay")
				continue
			vuong = [k for k, d in co.items() if k == i or d == dich]  # luật 3
			thua = [k for k in vuong if buoc_cua(k, co[k]) is not None and b < buoc_cua(k, co[k])]
			if thua != vuong:
				continue
			for k in vuong:
				del co[k]
			dem_ly_do("thắng" if vuong else "nối vào chỗ trống")
			if len(vuong) > 1:
				dem_ly_do("thắng nhiều")
			co[i] = dich
			del cho[i]
			doi = True
	for i, _x in cho.items():
		dem_ly_do("bị bỏ, dòng giữ liên kết" if i in co else "bị bỏ, dòng để trống")
	ra = []
	for i in range(len(cu)):
		if i in tay:
			ra.append((tay[i], 1))
		elif i in co and co[i] in tay.values():  # luật 5
			dem_ly_do("trùng đích gán tay")
			ra.append((None, 0))
		else:
			ra.append((co.get(i), 0))
	if len({d for d, m in ra if d and not m}) < sum(1 for d, m in ra if d and not m):
		dem_ly_do("hai dòng một đích")
	return ra


def dang_co(buoc, cu, song):
	"""Liên kết đang có ngẫu nhiên: tự khớp tới một bản ghi còn khớp ở bước nào đó, hoặc tới bản ghi bất kỳ (như sau khi
	đổi tên, gộp); sửa tay; sửa tay để trống; còn lại chưa có gì."""
	ra = {}
	for i, x in enumerate(cu):
		gan = [y[0] for y in song if any(k_cu(x) and k_cu(x) in k_song(y) for k_cu, k_song in buoc)]
		p = rnd.random()
		if gan and p < 0.45:
			ra[i] = (rnd.choice(gan), 0)
		elif song and p < 0.6:
			ra[i] = (rnd.choice(song)[0], 0)
		elif song and p < 0.66:
			ra[i] = (rnd.choice(song)[0], 1)
		elif p < 0.7:
			ra[i] = (None, 1)
	return ra


def soat_chot(nhan, ham, buoc, sinh, so_bo, can):
	LY_DO.clear()
	lech, dem2 = [], [0, 0]
	for _lan in range(so_bo):
		cu, song = sinh()
		cam = frozenset(i for i, x in enumerate(cu) if isinstance(x, tuple) and la_gia_tay(x[0]))
		dang = dang_co(buoc, cu, song)
		mong = chot_ngay_tho(buoc, cu, song, dang, cam)
		kq, e = chay(ham, cu, song, dang)
		vt = list(range(len(cu)))
		rnd.shuffle(vt)
		kq2, e2 = chay(ham, [cu[i] for i in vt], rnd.sample(song, len(song)), {vt.index(i): v for i, v in dang.items()})
		if e is not None or e2 is not None or kq != mong or [kq2[vt.index(i)] for i in range(len(cu))] != mong:
			lech.append((cu, song, dang, kq, kq2, mong, e, e2))
			continue
		# Khớp lại lần hai trên chính kết quả đó: không đổi gì — trừ khi luật 5 vừa bỏ một liên kết trùng đích gán tay
		# (dòng đó nay trống, lần sau mới tìm được đích khác)
		dich_tay = {d for d, m in dang.values() if m}
		bo = any(d in dich_tay and not m and mong[i] == KHONG and i not in cam for i, (d, m) in dang.items() if d)
		lan2 = ham(cu, song, {i: v for i, v in enumerate(kq) if v != KHONG})
		dem2[bo] += 1
		if lan2 != kq and not bo:
			lech.append(("lần hai", cu, song, dang, kq, lan2))
	c(f"{nhan}: == bản ngây thơ, cả khi XÁO thứ tự; khớp lại lần hai không đổi gì", not lech and dem2[0] > so_bo // 2,
		(lech[:2], dem2))
	c(f"{nhan}: các bộ ngẫu nhiên đã chạm đủ từng luật", all(LY_DO.get(k, 0) > 20 for k in can), LY_DO)


def sinh_khach():
	cu = [bien_the(rnd, rnd.choice(TEN_GOC + [None])) for _ in range(rnd.randint(0, 7))]
	ten_song = rnd.sample(["KH-01", "KH-02", "KH-03", "Khách thử Lân", "Khach thu Lan", "Đại lý thử Đức", "kh-01"],
		rnd.randint(0, 6))
	return cu, [(t, bien_the(rnd, rnd.choice(TEN_GOC + [None]))) for t in ten_song]


def sinh_hang():
	cu = [(bien_the(rnd, rnd.choice(MA_GOC)), bien_the(rnd, rnd.choice(TEN_HANG))) for _ in range(rnd.randint(0, 7))]
	ma_song = rnd.sample(["MH01", "mh 01", "MH08-DAC", "MH08-ĐẶC", "SP-1", "SP-2", "(không rõ)"], rnd.randint(0, 6))
	return cu, [(m, bien_the(rnd, rnd.choice(TEN_HANG))) for m in ma_song]


rnd = random.Random(4222)
CHUNG_G = ("thắng", "nối vào chỗ trống", "bị bỏ, dòng giữ liên kết", "bị bỏ, dòng để trống", "đích gán tay",
	"trùng đích gán tay", "hai dòng một đích", "thắng nhiều")
soat_chot("4.000 bộ khách ngẫu nhiên", K.chot_khach, BUOC_KHACH, sinh_khach, 4000, CHUNG_G)
soat_chot("4.000 bộ mã hàng ngẫu nhiên", K.chot_hang, BUOC_HANG, sinh_hang, 4000, (*CHUNG_G, "mã giả đang nối"))

# ═══ H. ls_fixture giữ lời hứa ═══════════════════════════════════════════════
print("H. ls_fixture — bộ mặc định")
B2 = F.du_lieu()
c("du_lieu() gọi lại ra đúng bộ cũ (không ngẫu nhiên, không đồng hồ)", B2 == B)
B2["rows"][0]["sales"] += 1000
B2["raw"]["custs"][0] = "đã sửa"
B2["customers"][0]["name"] = "đã sửa"
B2["months"].append("2099-01")
c("… mỗi lần gọi là một bản MỚI: sửa bản này không dính sang bản sau", F.du_lieu() == B and F.THANG[-1] == "2026-06")
c("mã hoá lại dòng trần của bộ mặc định ra đúng RAW của nó",
	F.ma_hoa(ROWS, B["months"], B["customers"], B["items"], B["grps"],
	B["tinhs"], B["nhoms"]) == GOC)
DAU_VAN_GHIM = 3393196397  # crc32 của RAW mặc định (JSON gọn, khoá xếp theo tên)
dau_van = zlib.crc32(json.dumps(GOC, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))
c("dấu vân ghim của bộ mặc định không đổi (đổi bộ thử thì các bộ thử ls khác phải soát lại số viết tay — rồi mới sửa"
	" số ghim này)", (N, dau_van) == (3249, DAU_VAN_GHIM), f"crc32 = {dau_van}")
c("42 tháng 2023-01 → 2026-06; 30 khách; 16 mã; 5 nhóm khách; 4 nhóm hàng; trên 500 và không quá 5.000 dòng",
	B["months"] == F.THANG and (F.THANG[0], F.THANG[-1], len(F.THANG)) == ("2023-01", "2026-06", 42)
	and (len(B["customers"]), len(B["items"])) == (30, 16) and B["grps"] == ["NPP", "MT", "Du lịch", "Showroom", "Khác"]
	and B["nhoms"] == ["Hàng TTết", "Hàng truyền thống", "Sản phẩm", "Hộp"] and 500 < N <= 5_000, N)
khoa_dong = [(r["month"], cu_k.index(r["customer"]), [h["code"] for h in B["items"]].index(r["item"])) for r in ROWS]
c("dòng trần đúng thứ tự file (tháng, vị trí khách, vị trí mã), không lặp khoá", khoa_dong == sorted(set(khoa_dong)))
c("mọi dòng: net = sales − returns; tiền chia hết cho 1.000 (file ghi nghìn đồng); mọi số là int",
	all(r["net"] == r["sales"] - r["returns"] and r["sales"] % 1000 == 0 and r["returns"] % 1000 == 0
		and all(type(r[k]) is int for k in ("sales", "returns", "net", "qty", "cartons")) for r in ROWS))
nhom_cua = {k["name"]: k["group"] for k in B["customers"]}
nhom_hang = {h["code"]: h["group"] for h in B["items"]}
so_nhom = {g: sum(1 for k in B["customers"] if k["group"] == g) for g in B["grps"]}
c("mỗi nhóm khách cũ có ≥ 4 khách (NPP 8, MT 6, Du lịch 5, Showroom 5, Khác 6)", so_nhom == {"NPP": 8, "MT": 6, "Du lịch": 5,
	"Showroom": 5, "Khác": 6}, so_nhom)
ban_thang = {t: sum(r["sales"] for r in ROWS if r["month"] == t) for t in F.THANG}
c("bán ra từng tháng == BAN_RA (số ngày × mức ngày, triệu đồng)", ban_thang == F.BAN_RA)
c("… vài tháng viết tay: 01/2023 = 31 × 150 = 4.650 triệu; 02/2024 = 29 × 100 = 2.900; 10/2025 = 3.100; 02/2026 = 28 × 153 ="
	" 4.284; đuôi 62 và 15 triệu",
	[ban_thang[t] // TR for t in ("2023-01", "2024-02", "2025-10", "2026-02", "2026-05", "2026-06")]
	== [4650, 2900, 3100, 4284, 62, 15])
nam_tc = {}
for t, v in ban_thang.items():
	nam = int(t[:4]) - (int(t[5:]) < 5)  # năm tài chính bắt đầu tháng 5
	nam_tc[nam] = nam_tc.get(nam, 0) + v
c("bán ra theo năm tài chính (bắt đầu tháng 5) == NAM_TC: 8.820 / 34.820 / 38.510 / 43.864 / 77 triệu",
	nam_tc == F.NAM_TC == {2022: 8_820 * TR, 2023: 34_820 * TR, 2024: 38_510 * TR, 2025: 43_864 * TR, 2026: 77 * TR}, nam_tc)
for t, mong in F.THANG_TRON.items():
	ds = [r for r in ROWS if r["month"] == t]
	kenh = {g: sum(r["sales"] for r in ds if nhom_cua[r["customer"]] == g) for g in B["grps"]}
	c(f"THANG_TRON[{t}]: bán ra, trả về, thực bán, hộp và bán ra từng nhóm khách cũ đúng số viết tay",
		{"sales": tong(ds)["sales"], "returns": tong(ds)["returns"], "net": tong(ds)["net"], "qty": tong(ds)["qty"],
			"kenh": kenh}
		== mong and sum(mong["kenh"].values()) == mong["sales"], (tong(ds), kenh))
	cat = F.THANG_CAT[t]
	d, so_ng = cat["ngay"], F.so_ngay(t)
	chia_het = all(r[k] * d % so_ng == 0 for r in ds for k in ("sales", "returns", "qty"))
	kenh_cat = {g: sum(r["sales"] * d // so_ng for r in ds if nhom_cua[r["customer"]] == g) for g in B["grps"]}
	c(f"THANG_CAT[{t}]: {d}/{so_ng} tháng — từng DÒNG nhân {d}/{so_ng} ra số nguyên; cộng lại đúng số viết tay",
		chia_het and {"ngay": d, "sales": sum(r["sales"] * d // so_ng for r in ds),
			"returns": sum(r["returns"] * d // so_ng for r in ds),
			"net": sum(r["net"] * d // so_ng for r in ds), "qty": sum(r["qty"] * d // so_ng for r in ds),
			"kenh": kenh_cat} == cat)
c("THANG_CAT viết tay: 27/10 → 2.700 triệu (trả 54, 52.920 hộp); 15/12 → 3.000 triệu (trả 60, 58.800 hộp)",
	[(v["ngay"], v["sales"] // TR, v["returns"] // TR, v["qty"]) for v in F.THANG_CAT.values()] == [(27, 2700, 54, 52_920),
		(15, 3000, 60, 58_800)])
le = [r for r in ROWS if r["sales"] // 1000 % F.so_ngay(r["month"]) or r["returns"] // 1000 % F.so_ngay(r["month"])
	or r["qty"] % F.so_ngay(r["month"])]
c("MỌI dòng: bán ra, trả về (nghìn đồng) và số hộp chia hết cho số ngày của tháng → cắt tháng theo ngày ra số nguyên",
	not le, le[:3])
t2 = [r for r in ROWS if r["month"] == "2026-02"]
c("02/2026 (tháng Tết, mùng 1 = ngày 17, 28 ngày): bán ra và hộp còn chia hết cho 17, trả về chia hết cho 11 — quy ước"
	" tháng Tết (bán ÷ 17, trả ÷ 11) ra số nguyên",
	len(t2) > 50 and all(r["sales"] % (476 * 1000) == 0 and r["qty"] % 476 == 0
	and r["returns"] % (308 * 1000) == 0 for r in t2) and F.TET[2026] == "2026-02-17" and F.so_ngay("2026-02") == 28)
c("so_ngay: 02/2024 có 29 ngày, 02/2026 có 28, 12/2025 có 31, 06/2026 có 30",
	[F.so_ngay(t) for t in ("2024-02", "2026-02", "2025-12", "2026-06")] == [29, 28, 31, 30])

print("H. ls_fixture — khách, mã, mùa Tết, dòng đặc biệt")
co_k = {(r["month"], r["customer"]) for r in ROWS}
co_m = {(r["month"], r["item"]) for r in ROWS}
hai_ntc = [t for t in F.THANG if "2024-05" <= t <= "2026-04"]
du_k = [k for k in cu_k if all((t, k) in co_k for t in hai_ntc)]
du_m = [h["code"] for h in B["items"] if all((t, h["code"]) in co_m for t in hai_ntc)]
c("25/30 khách có dòng ở MỌI tháng của hai năm tài chính gần nhất (05/2024 → 04/2026)", len(du_k) == 25, len(du_k))
c("8 mã hàng thường có dòng ở mọi tháng của hai năm tài chính đó", set(du_m) == {"MH05", "MH06", "mh 07 thử", "MH08-ĐẶC",
	"MH09", "MH11", "MH13", "MH14"}, du_m)


def khoang(khoa, ten):
	ds = sorted(r["month"] for r in ROWS if r[khoa] == ten and r["month"] <= F.MOC)
	return ds[0], ds[-1]


c("khách nghỉ sớm / khách mới đúng tháng: E hết 08/2025, H hết 03/2024, Siêu thị 04 hết 10/2025, F từ 07/2024, Lữ hành 03 từ"
	" 11/2025",
	[khoang("customer", k)
		for k in ("NPP Thử Nghiệm E", "NPP Thử Nghiệm H", "Siêu thị thử 04", "NPP Thử Nghiệm F", "Lữ hành thử 03")]
	== [("2023-01", "2025-08"), ("2023-01", "2024-03"), ("2023-01", "2025-10"), ("2024-07", "2026-04"),
		("2025-11", "2026-04")])
c("mã dừng bán / mã mới đúng tháng: MH10 hết 12/2024, MH15 hết 08/2025, MH12 từ 01/2025",
	[khoang("item", m) for m in ("MH10", "MH15", "MH12")] == [("2023-01", "2024-12"), ("2023-01", "2025-08"),
		("2025-01", "2026-04")])
THANG_TET = {nam: ngay[:7] for nam, ngay in F.TET.items()}  # năm Tết → tháng có mùng 1 Tết
c("tháng có Tết: 01/2023, 02/2024, 01/2025, 02/2026",
	THANG_TET == {2023: "2023-01", 2024: "2024-02", 2025: "2025-01", 2026: "2026-02"})
mua, sau = set(), {}
for nam, tt in THANG_TET.items():
	mua.update(t for t in F.THANG if f"{nam - 1}-11" <= t <= tt)
	sau[F.THANG[F.THANG.index(tt) + 1]] = tt
tet = [r for r in ROWS if nhom_hang[r["item"]] == "Hàng TTết" and r["month"] <= F.MOC]
c("hàng Tết (4 mã nhóm 'Hàng TTết') chỉ có dòng trong mùa (tháng 11 → tháng có Tết) và tháng ngay sau tháng Tết",
	len(tet) > 300 and all(r["month"] in mua or r["month"] in sau for r in tet),
	sorted({r["month"] for r in tet} - mua - set(sau)))
c("… tháng ngay sau tháng Tết: dòng hàng Tết CHỈ có trả về (bán ra 0, trả về > 0, hộp ≤ 0)",
	all(r["sales"] == 0 and r["returns"] > 0 and r["qty"] <= 0 for r in tet if r["month"] in sau)
	and all(any(r["month"] == t for r in tet) for t in sau))
c("… trong mùa: dòng hàng Tết nào cũng có bán ra > 0; mùa nào cũng có đủ 4 mã",
	all(r["sales"] > 0 for r in tet if r["month"] in mua)
	and all({r["item"] for r in tet if r["month"] == tt} == {"MH01", "MH02", "MH03", "MH04"} for tt in THANG_TET.values()))
tra_tet = {t: sum(r["returns"] for r in tet if r["month"] == t) for t in list(sau) + list(sau.values())}
c("… trả về hàng Tết dồn vào tháng SAU tháng Tết (ít nhất gấp đôi phần ghi ngay trong tháng Tết)",
	all(tra_tet[t] >= 2 * tra_tet[tt] > 0 for t, tt in sau.items()), tra_tet)
am = [(r["month"], r["customer"], r["item"], r["returns"]) for r in ROWS if r["returns"] < 0]
c("đúng MỘT dòng có trả về âm = DONG_TRA_AM (−310.000 đ), bán ra của nó vẫn dương", am == [F.DONG_TRA_AM + (-310_000,)]
	and [r["sales"] > 0 and r["net"] == r["sales"] + 310_000
		for r in ROWS if (r["month"], r["customer"], r["item"]) == F.DONG_TRA_AM] == [True], am)
c("có dòng thực bán âm, dòng bán ra 0, dòng hộp âm, dòng thùng âm, mã có hộp/thùng = 0",
	all(any(dk(r) for r in ROWS) for dk in (lambda r: r["net"] < 0, lambda r: r["sales"] == 0, lambda r: r["qty"] < 0,
		lambda r: r["cartons"] < 0)) and [h["per_carton"] for h in B["items"]].count(0) == 4)
c("đuôi sau mốc: 05/2026 có 4 dòng, 06/2026 có 3 dòng, đều có trả về; không khách / mã nào chỉ xuất hiện ở đuôi",
	[sum(1 for r in ROWS if r["month"] == t) for t in ("2026-05", "2026-06")] == [4, 3]
	and all(sum(r["returns"] for r in ROWS if r["month"] == t) > 0 for t in ("2026-05", "2026-06"))
	and {r["customer"] for r in ROWS if r["month"] > F.MOC} <= {r["customer"] for r in ROWS if r["month"] <= F.MOC})
c("mọi khách và mọi mã của danh mục đều có ít nhất một dòng; mọi tháng đều có dòng",
	{r["customer"] for r in ROWS} == set(cu_k)
	and {r["item"] for r in ROWS} == {h["code"] for h in B["items"]} and {r["month"] for r in ROWS} == set(F.THANG))
c("tên đặc biệt có mặt: cặp khác dấu (Lan / Lân, Tam / Tâm), cặp khác hoa thường + dấu cách, tên viết HOA, tên không dấu,"
	" tên lưu NFD", {"Khách thử Lan", "Khách thử Lân", "Siêu thị thử Tam", "Siêu thị thử Tâm", "Showroom thử 02",
		"SHOWROOM  THỬ 02",
	"NPP THỬ NGHIỆM  B", "NPP Thu Nghiem C", F.TEN_NFD} <= set(cu_k) and F.TEN_NFD != NFC(F.TEN_NFD) == "Lữ hành thử 02"
	and sum(1 for k in cu_k if k != NFC(k)) == 1)
c("mã đặc biệt có mặt: mã có dấu cách + chữ thường + chữ Việt, mã có dấu, mã giả trong ngoặc, hai mã trùng tên hàng",
	{"mh 07 thử", "MH08-ĐẶC", "(không rõ)"} <= {h["code"] for h in B["items"]}
	and [h["code"] for h in B["items"] if h["name"] == "Bánh thử gấc 200g"] == ["MH14", "MH15"])
c("tỉnh: tên 63 tỉnh cũ (có tỉnh đã sáp nhập: Hải Dương, Bắc Giang, Bình Dương, Quảng Nam, Hà Nam, Yên Bái, Hà Giang) và"
	" '(không rõ)' ở 2 khách; TINH_MOI viết tay đủ 30 khách",
	{"Hải Dương", "Bắc Giang", "Bình Dương", "Quảng Nam", "Hà Nam", "Yên Bái", "Hà Giang", "(không rõ)"} <= set(B["tinhs"])
	and [k["name"] for k in B["customers"] if k["province"] == "(không rõ)"] == ["Khách thử 001", "Khách thử Đà Nẵng 01"]
	and set(F.TINH_MOI) == set(cu_k))
# TINH_MOI là số kỳ vọng viết tay cho các bộ thử có DB — soát nó với bc.api._provinces (module đó `import frappe` ở
# đầu nhưng resolve() không dùng tới): nạp riêng với một module frappe RỖNG rồi trả sys.modules về như cũ.
giu = sys.modules.get("frappe", "<không có>")
sys.modules["frappe"] = types.ModuleType("frappe")
try:
	spec = importlib.util.spec_from_file_location("_bc_provinces_thu", os.path.join(API, "_provinces.py"))
	PV = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(PV)
finally:
	if giu == "<không có>":
		del sys.modules["frappe"]
	else:
		sys.modules["frappe"] = giu
tinh_tinh = {k["name"]: PV.resolve(k["province"], None, k["name"]) for k in B["customers"]}
c("TINH_MOI viết tay == bc.api._provinces.resolve(tỉnh cũ, None, tên khách) ở cả 30 khách (tỉnh đã sáp nhập; '(không rõ)'"
	" → dò tên khách, không thấy → 'Khác')", tinh_tinh == F.TINH_MOI,
	{k: (v, F.TINH_MOI.get(k)) for k, v in tinh_tinh.items() if v != F.TINH_MOI.get(k)})
c("mọi tên khách / tên hàng đều lộ rõ là GIẢ (có chữ 'thử' / 'thu'); mã hàng dạng MH… hoặc mã giả",
	all("thử" in NFC(x).lower() or "thu" in x.lower() for x in cu_k + [h["name"] for h in B["items"]]
		+ [s["customer_name"] for s in F.SONG_KHACH] + [s["item_name"] for s in F.SONG_HANG])
	and all(h["code"].upper().startswith("MH") or h["code"] == "(không rõ)" for h in B["items"]))

print("H. ls_fixture — bản ghi 'đang dùng' khuyến nghị, hàm ghi file, bộ mã hoá")
ten_song = [s["name"] for s in F.SONG_KHACH]
c("SONG_KHACH: 22 Customer, name không trùng, đủ 5 nhóm lá của NHOM_KHACH_SONG, có Customer mà name ≠ customer_name",
	len(ten_song) == len(set(ten_song)) == 22 and {s["customer_group"] for s in F.SONG_KHACH} == set(F.NHOM_KHACH_SONG)
	and F.NHOM_KHACH_SONG == ("NPP", "Co.op", "Du lịch", "Showroom HN", "Khách lẻ")
	and sorted(s["name"] for s in F.SONG_KHACH if s["name"] != s["customer_name"]) == ["KH-THU-0101", "KH-THU-0602"])
c("SONG_KHACH: có Customer không có khách cũ nào ('Khách mới thử 2026'); có khách cũ đổi kênh (NPP cũ → nhóm Co.op)",
	"Khách mới thử 2026" in ten_song and "Khách mới thử 2026" not in F.KHOP_KHACH.values()
	and [s["customer_group"] for s in F.SONG_KHACH if s["name"] == "NPP Thử Nghiệm D"] == ["Co.op"]
	and nhom_cua["NPP Thử Nghiệm D"] == "NPP")
ma_song = [s["name"] for s in F.SONG_HANG]
c("SONG_HANG: 13 Item, name không trùng; nhóm 'Hàng Tết' / 'Hàng truyền thống' / 'Sản phẩm khác'; MH99 không có mã cũ",
	len(ma_song) == len(set(ma_song)) == 13
	and {s["item_group"] for s in F.SONG_HANG} == {"Hàng Tết", "Hàng truyền thống", "Sản phẩm khác"}
	and "MH99" in ma_song and "MH99" not in F.KHOP_HANG.values())
c("SONG_HANG: nhóm đang dùng khác nhóm cũ ở MH04 (Tết cũ → truyền thống) và MH12 (Sản phẩm cũ → Hàng Tết)",
	{s["name"]: s["item_group"] for s in F.SONG_HANG if s["name"] in ("MH04", "MH12")}
	== {"MH04": "Hàng truyền thống", "MH12": "Hàng Tết"}
	and (nhom_hang["MH04"], nhom_hang["MH12"]) == ("Hàng TTết", "Sản phẩm"))
c("KHOP_KHACH / KHOP_HANG chỉ trỏ tới bản ghi có trong SONG_KHACH / SONG_HANG",
	{v for v in F.KHOP_KHACH.values() if v} <= set(ten_song) and {v for v in F.KHOP_HANG.values() if v} <= set(ma_song)
	and set(F.KHOP_KHACH) == set(cu_k) and set(F.KHOP_HANG) == {h["code"] for h in B["items"]})
os.symlink(HERE, os.path.join(TMP, "lien_ket_vao_repo"))
TEN_CAM = f"_ls_doc_khong_duoc_ghi_{os.getpid()}.tmp"
for nhan, ham, thu_muc in (("ghi_html vào gốc repo", F.ghi_html, BC_ROOT), ("ghi_json vào thư mục bộ thử", F.ghi_json, HERE),
		("ghi_json vào bc/api", F.ghi_json, API),
		("ghi_html qua symlink trỏ vào repo", F.ghi_html, os.path.join(TMP, "lien_ket_vao_repo"))):
	try:
		ham(VI_MO, thu_muc, TEN_CAM)
		tu_choi = False
	except ValueError:
		tu_choi = True
	finally:
		da_ghi = os.path.exists(os.path.join(thu_muc, TEN_CAM))
		if da_ghi:
			os.remove(os.path.join(thu_muc, TEN_CAM))
	c(f"{nhan} → từ chối (ValueError), không file nào được tạo", tu_choi and not da_ghi)
c("ma_hoa từ chối tiền lẻ dưới 1.000 đồng và net không bằng sales − returns (ValueError)",
	all(isinstance(chay(F.ma_hoa, [r], TT_T, TT_K, TT_M)[1], ValueError) for r in (
		F.dong("2024-01", TT_K[0]["name"], "TT-1", 1500), F.dong("2024-01", TT_K[0]["name"], "TT-1", 1000, 250),
		dict(F.dong("2024-01", TT_K[0]["name"], "TT-1", 5000, 1000), net=5000))))
raw = F.ma_hoa([F.dong("2024-02", TT_K[2]["name"], "TT-2", 5000, 1000, 3, 1)], TT_T, TT_K, TT_M)
c("ma_hoa: nhãn nhóm / tỉnh tự suy từ danh mục khi không đưa; ic=True thêm khối IC; dong() tự tính net",
	(raw["grps"], raw["tinhs"], raw["nhoms"], raw["n"]) == (["NPP"], ["Hà Nội"], ["Hộp"], 1)
	and set(raw["IC"]) == {"mi", "ci", "n"}
	and raw["F"] == {"mi": "1", "ci": "2", "ii": "1", "rev": "4", "hop": "3", "thung": "1", "ret": "-1"}
	and F.dong("2024-02", "x", "y", 5000, 1000)["net"] == 4000)
L3, L4 = F.lon(2_000, 40, 12, 9), F.lon(2_000, 40, 12, 9)
c("lon() cũng cố định: gọi hai lần ra cùng một bộ; tên trong bộ lớn cũng là tên giả", L3 == L4
	and all("thử" in x for x in L3["raw"]["custs"] + L3["raw"]["item_n"]))

c.done()

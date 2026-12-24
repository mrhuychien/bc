"""Thế giới thử DÙNG CHUNG cho các bộ thử "Lịch sử bán hàng" có DB, sau bộ nạp (test_ls, test_ls_bc, test_ls_kd,
test_ls_ai …; đặc tả §7.1). Dựng trên DB của bộ thử đang chạy (BC_TEST_DB). Không mạng; file thử ghi vào thư mục tạm.

API (giữ nhỏ — các bộ thử khác dựa vào)
──────────────────────────────────────
world(live=True, publish=True, cutover="2026-04", them=(), **settings) → W
	XOÁ TRẮNG DB hiện tại (seed.reset()) rồi seed:
	- BC Settings: seed.bc_settings(**settings) (năm TC từ tháng 5, mùa Tết từ tháng 11, nhóm "Hàng Tết" / "Hàng
	  truyền thống", cache_ttl 0) + Ngày Tết 2023–2027 (TET_SEED); settings["tet_dates"] = {năm: "YYYY-MM-DD"} thay
	  cả bảng (dict rỗng = không khai năm nào).
	- Customer Group: cây CAY_NHOM (channel_map() ra NPP → npp, Co.op → mt, Du lịch → dulich, Showroom HN → showroom,
	  Khách lẻ → khac); Customer = ls_fixture.SONG_KHACH; Item Group "Hàng Tết", "Hàng truyền thống", "Sản phẩm khác";
	  Item = ls_fixture.SONG_HANG (bản ghi "đang dùng" ls_fixture khuyến nghị).
	- Số cũ: file của ls_fixture.du_lieu() nạp qua LÕI NẠP THẬT (bc.api.ls_nap.load_file), liên kết khớp được kiểm lại
	  với ls_fixture.KHOP_KHACH / KHOP_HANG; rồi ls_cutover = cutover (đặt NGUYÊN chuỗi — kể cả sai mẫu; None → ""),
	  ls_in_reports = 1 nếu publish. them = [ls_fixture.dong(…)]: dòng thêm vào file trước khi nạp (khách, mã có sẵn;
	  tháng nào cũng được — "dòng ghi sai ngày").
	- live=True: hoá đơn bán của hệ thống mới, đã duyệt, 01/05/2026 → 28/02/2027 (mọi tháng): bán + trả hàng, đủ năm
	  kênh, hàng Tết chỉ trong mùa (01/11/2026 → mùng 1 Tết 06/02/2027) và trả hàng Tết sau Tết, khách chỉ có ở hệ
	  thống mới ("Khách mới thử 2026", "Siêu thị thử Tấm", "Showroom thử 02") / chỉ ở số cũ (khách cũ chưa nối,
	  "Lữ hành thử 05") / cả hai; có hoá đơn đúng các ngày 27/10, 31/10, 15/12/2026, mùng 1 Tết và ngày sau đó, nhiều
	  hoá đơn sau "hôm nay" giả 27/10/2026; "NPP Thử Nghiệm D" ghi nhóm "NPP" trên hoá đơn trước 01/08/2026, "Co.op" từ
	  đó (nhóm hiện tại). Thêm ba hoá đơn báo cáo PHẢI BỎ QUA (opening, nháp, đã huỷ — có dòng hàng). Cột y như các báo
	  cáo đang đọc: Sales Invoice (docstatus, posting_date, posting_time, customer, customer_name, customer_group —
	  nhóm lúc lập —, territory, custom_tỉnh, company "HGC", net_total / base_net_total, grand_total /
	  base_grand_total / rounded_total, outstanding_amount, is_return, is_opening, due_date, status …), Sales Invoice Item
	  (parent, parenttype, parentfield "items", idx, docstatus, item_code, item_name, item_group, qty = stock_qty,
	  uom, rate, amount, net_amount, base_net_amount …); trả hàng: số lượng và tiền ÂM.
W (đọc; test sửa DB thì sửa W theo rồi gọi W.derive()):
	fixture   ls_fixture.du_lieu() (raw, rows, months, customers, items …)
	rows      dòng TRẦN số cũ: [{month, customer (tên cũ), item (mã cũ), sales, returns, net, qty, cartons}] (đồng)
	first     tháng đầu số cũ được DÙNG ("2023-01") = tháng hệ thống cũ bắt đầu bán đều, tính từ dòng trần bằng luật
	          viết lại ở ls_fixture (bat_dau_deu) — không đọc ls_info, không gọi app; dòng trước nó là số lẻ, không cộng
	          vào đâu
	cutover: mốc đã đặt (chuỗi);  published: bool;  settings: BC Settings
	tet       {năm: date} — Ngày Tết đã khai trong BC Settings (năm không khai: naive_hist lấy TET_SEED — xem tet_days)
	live      dòng bán hệ thống mới TÍNH vào báo cáo: [{date, invoice, customer, customer_name, customer_group (trên
	          hoá đơn), item_code, item_name, item_group, amount (net_amount, âm khi trả), qty (âm khi trả), is_return,
	          province (đã ở dạng 34 tỉnh)}]
	ignored   hoá đơn PHẢI bỏ qua: [{invoice, date, why: "opening" | "draft" | "cancelled", amount}]
	links     {"customers": {tên cũ: Customer.name | None}, "items": {mã cũ: Item.name | None}} — kỳ vọng viết tay
	docnames  {"customers": {tên cũ: "LSK-00001" …}, "items": {mã cũ: "LSM-00001" …}} (vị trí trong file)
	customer_group {Customer.name: nhóm hiện tại};  item_group {Item.name: nhóm};  kind_map: ls_kind_map đang đặt
	old_kind  nhóm hàng cũ → loại mặc định (viết tay, theo tên nhóm Tết / truyền thống mặc định)
	(derive) keys {"customers": {tên cũ: khoá}, "items": {mã cũ: khoá}} — khoá như đặc tả §4.2 (Customer / Item đang
	          dùng, hoặc "ls:LSK-…" / "ls:LSM-…"); old_channel / channel {tên cũ: kênh cũ / kênh hiện tại};
	          kind {mã cũ: loại}; province {tên cũ: tỉnh 34}
	history_ok() → mốc đúng mẫu và có dòng số cũ
naive_hist(w, a, b, kind=None, by=None, channels=None, mode="old", tet=None) → {"total": số, "rows": {khoá: số}}
	Số cũ của cửa sổ [a, b] tính NGÂY THƠ từ dòng trần: trọng số từng tháng đếm từng ngày một (cả tháng → 1; quy ước
	Tết khi tet — mặc định kind == "tet" — và tháng có mùng 1 Tết theo tet_days(w); còn lại số ngày / số ngày của tháng),
	chỉ tháng w.first → w.cutover. số = {"sales", "returns", "net", "qty", "cartons"} kiểu Fraction, CHƯA làm tròn.
	by: None | "channel" | "customer" | "item" | "kind" | "province" | "period"; mode "old" | "current"; dòng mà cả
	bốn số bằng 0 bị bỏ. KHÔNG dùng chung code với bc/api/_ls.py.
tet_days(w) → {"YYYY-MM": ngày mùng 1 Tết}: w.tet (BC Settings), năm KHÔNG khai → TET_SEED viết tay (đủ mọi năm của
	ls_fixture) — như _ls.tet_date tra tiếp bảng dựng sẵn; world(tet_dates={}) vẫn ra kỳ vọng đúng.
naive_live(w, a, b, kind=None, by=None, channels=None) → {"total": số, "rows": {khoá: số}}
	Số hệ thống mới của [a, b] từ w.live: bán ra = Σ tiền dòng bán, trả về = Σ −tiền dòng trả, hộp = Σ qty; kênh theo
	nhóm khách GHI TRÊN HOÁ ĐƠN; loại theo item_group của dòng; khoá khách = Customer.name, mã = item_code, tỉnh =
	province. số = {"sales", "returns", "net", "qty"} (Fraction).
published(so) → số công bố như payload của bc.api._ls: tiền round_half (nửa xa số 0, tròn đồng; net làm tròn từ bán
	ra − trả về CHƯA tròn), hộp / thùng round_boxes (3 chữ số thập phân; tròn → int). round_half(x, k=1), round_boxes(x).
set_today(d) → ngày cũ (đổi frappe.utils.FAKE_TODAY);  reset_today() → về 27/10/2026;  on_day(d): with on_day(d): …
"""
from __future__ import annotations

import contextlib
import datetime
import re
import shutil
import tempfile
import zlib
from fractions import Fraction

from seed import bc_settings, child, insert, reset  # noqa: F401  (seed nạp sys.path + bỏ qua khi không có MariaDB)

import frappe  # noqa: E402  (giả)
import frappe.utils  # noqa: E402
import ls_fixture as F  # noqa: E402

from bc.api import ls_nap  # noqa: E402

# ─── Hằng ─────────────────────────────────────────────────────────────────────
TET_SEED = {2023: "2023-01-22", 2024: "2024-02-10", 2025: "2025-01-29", 2026: "2026-02-17", 2027: "2027-02-06"}
# Cây Customer Group (như test_channel.GROUPS): name, parent, lft, rgt — không có PKD Settings → dò từ khoá tên nhóm
CAY_NHOM = [("All Customer Groups", None, 1, 20), ("Nhà phân phối", "All Customer Groups", 2, 5),
	("NPP", "Nhà phân phối", 3, 4), ("Siêu thị", "All Customer Groups", 6, 9), ("Co.op", "Siêu thị", 7, 8),
	("Du lịch", "All Customer Groups", 10, 11), ("Showroom", "All Customer Groups", 12, 15),
	("Showroom HN", "Showroom", 13, 14), ("Khách lẻ", "All Customer Groups", 16, 17)]
NHOM_HANG_SONG = ("Hàng Tết", "Hàng truyền thống", "Sản phẩm khác")
# Viết tay: nhóm khách CŨ → kênh (§4.2), nhóm khách ĐANG DÙNG → kênh, nhóm hàng cũ → loại mặc định
KENH_CU = {"NPP": "npp", "MT": "mt", "Du lịch": "dulich", "Showroom": "showroom", "Khác": "khac"}
KENH_NHOM = {"NPP": "npp", "Co.op": "mt", "Du lịch": "dulich", "Showroom HN": "showroom", "Khách lẻ": "khac",
	"Nhà phân phối": "npp", "Siêu thị": "mt", "Showroom": "showroom", "All Customer Groups": "khac"}
LOAI_CU = {"Hàng TTết": "tet", "Hàng truyền thống": "traditional", "Sản phẩm": "other", "Hộp": "other"}

HOM_NAY = datetime.date(2026, 10, 27)          # "hôm nay" mặc định của bộ giả
SONG_TU, SONG_DEN = datetime.date(2026, 5, 1), datetime.date(2027, 2, 28)
MUA_TU, TET_SONG = datetime.date(2026, 11, 1), datetime.date(2027, 2, 6)  # mùa Tết 2027 của hệ thống mới
GIA = {"MH01": 150_000, "MH02": 250_000, "MH04": 300_000, "MH05": 60_000, "MH06": 90_000, "MH 07 THỬ": 75_000,
	"MH08-DAC": 80_000, "SP-THU-0009": 70_000, "MH11": 25_000, "MH12": 45_000, "MH-KHAC": 50_000,
	"SP-THU-0014": 55_000, "MH99": 320_000}  # đồng / hộp (trước VAT)
HANG_TET = ("MH01", "MH02", "MH12", "MH99")  # Item nhóm "Hàng Tết": chỉ bán trong mùa
HANG_THUONG = ("MH04", "MH05", "MH06", "MH 07 THỬ", "MH08-DAC", "SP-THU-0009", "MH11", "MH-KHAC", "SP-THU-0014")
KHONG_MUA = ("Lữ hành thử 05",)  # đã nối với khách cũ nhưng không có hoá đơn mới
TINH_SONG = {  # Customer.name → custom_tỉnh trên hoá đơn (đã là tên 34 tỉnh)
	"NPP Thử Nghiệm A": "Hà Nội", "NPP Thử Nghiệm B": "Hải Phòng", "NPP Thử Nghiệm C": "Bắc Ninh",
	"NPP Thử Nghiệm D": "TP. Hồ Chí Minh", "NPP Thử Nghiệm F": "Đà Nẵng", "NPP Thử Nghiệm G": "Nghệ An",
	"KH-THU-0101": "Hà Nội", "Siêu thị thử 02": "TP. Hồ Chí Minh", "Siêu thị thử 03": "TP. Hồ Chí Minh",
	"Siêu thị thử Tấm": "Hà Nội", "Lữ hành thử 01": "Quảng Ninh", "Lữ hành thử 02": "Huế",
	"Lữ hành thử 03": "Khánh Hòa", "Lữ hành thử 05": "Lào Cai", "Showroom thử 01": "Hà Nội",
	"Showroom thử 02": "Hà Nội", "Showroom thử 03": "Hải Phòng", "Khách thử 001": "Cần Thơ",
	"KH-THU-0602": "Tuyên Quang", "Khách thử Lân": "Hà Nội", "Khách thử 003": "Cần Thơ",
	"Khách mới thử 2026": "Đà Nẵng",
}
D_DOI_NHOM, D_NGAY_DOI = "NPP Thử Nghiệm D", datetime.date(2026, 8, 1)  # trước ngày này hoá đơn ghi nhóm "NPP"
HAT = 20270
_MOC = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")


def _h(*phan) -> int:
	"""Số giả ngẫu nhiên CỐ ĐỊNH (crc32 — như ls_fixture)."""
	return zlib.crc32("|".join(str(p) for p in (HAT, *phan)).encode("utf-8"))


def _d(v) -> datetime.date:
	if isinstance(v, datetime.datetime):
		return v.date()
	if isinstance(v, datetime.date):
		return v
	return datetime.date.fromisoformat(str(v)[:10])


def _thang_sau(t: str) -> str:
	y, m = int(t[:4]), int(t[5:7])
	return f"{y + m // 12:04d}-{m % 12 + 1:02d}"


# ─── Đồng hồ bộ giả ───────────────────────────────────────────────────────────
def set_today(d) -> datetime.date:
	"""Đặt "hôm nay" của bộ giả (frappe.utils.FAKE_TODAY: getdate(), nowdate(), today() …) → trả ngày cũ."""
	cu = frappe.utils.FAKE_TODAY
	frappe.utils.FAKE_TODAY = _d(d)
	return cu


def reset_today() -> None:
	frappe.utils.FAKE_TODAY = HOM_NAY


@contextlib.contextmanager
def on_day(d):
	cu = set_today(d)
	try:
		yield
	finally:
		set_today(cu)


# ─── Thế giới ─────────────────────────────────────────────────────────────────
class W:
	"""Kết quả của world() — xem docstring module."""

	def __init__(self, them=()):
		self.fixture = F.them_dong(F.du_lieu(), them) if them else F.du_lieu()
		self.rows = self.fixture["rows"]
		self.first = F.bat_dau_deu(*F.theo_thang(self.rows))
		self.cutover = ""
		self.published = False
		self.settings = {}
		self.tet = {}
		self.live, self.ignored = [], []
		self.links = {"customers": dict(F.KHOP_KHACH), "items": dict(F.KHOP_HANG)}
		self.docnames = {
			"customers": {x["name"]: f"LSK-{i:05d}" for i, x in enumerate(self.fixture["customers"], 1)},
			"items": {x["code"]: f"LSM-{i:05d}" for i, x in enumerate(self.fixture["items"], 1)},
		}
		self.old_group = {x["name"]: x["group"] for x in self.fixture["customers"]}
		self.old_item_group = {x["code"]: x["group"] for x in self.fixture["items"]}
		self.customer_group = {k["name"]: k["customer_group"] for k in F.SONG_KHACH}
		self.customer_name = {k["name"]: k["customer_name"] for k in F.SONG_KHACH}
		self.item_group = {h["name"]: h["item_group"] for h in F.SONG_HANG}
		self.item_name = {h["name"]: h["item_name"] for h in F.SONG_HANG}
		self.kind_map = {}
		self.old_kind = dict(LOAI_CU)
		self.keys, self.old_channel, self.channel, self.kind, self.province = {}, {}, {}, {}, {}

	def live_kind(self, item_group) -> str:
		"""Loại theo nhóm hàng ĐANG DÙNG (tên y hệt nhóm Tết / truyền thống của BC Settings)."""
		if item_group and item_group == self.settings.get("tet_item_group"):
			return "tet"
		if item_group and item_group == self.settings.get("traditional_item_group"):
			return "traditional"
		return "other"

	def derive(self) -> "W":
		"""Tính lại khoá / kênh / loại / tỉnh của từng bản ghi cũ từ links, customer_group, item_group, kind_map,
		old_kind (bảng viết tay — không đọc DB, không gọi bc.api._ls)."""
		kh, mh = {}, {}
		for ten, dn in self.docnames["customers"].items():
			lk = self.links["customers"].get(ten)
			song = lk if lk and lk in self.customer_group else None
			kh[ten] = song or "ls:" + dn
			self.old_channel[ten] = KENH_CU.get(self.old_group[ten], "khac")
			self.channel[ten] = KENH_NHOM.get(self.customer_group[song], "khac") if song else self.old_channel[ten]
			self.province[ten] = F.TINH_MOI[ten]
		for ma, dn in self.docnames["items"].items():
			lk = self.links["items"].get(ma)
			song = lk if lk and lk in self.item_group else None
			mh[ma] = song or "ls:" + dn
			nhom = self.old_item_group[ma]
			self.kind[ma] = (self.live_kind(self.item_group[song]) if song
				else self.kind_map.get(nhom) or self.old_kind.get(nhom, "other"))
		self.keys = {"customers": kh, "items": mh}
		return self

	def history_ok(self) -> bool:
		c = self.cutover
		return bool(isinstance(c, str) and _MOC.fullmatch(c) and c[:4] != "0000" and self.rows)


def world(live=True, publish=True, cutover="2026-04", them=(), **settings) -> W:
	"""Xoá trắng DB hiện tại rồi dựng thế giới thử — xem docstring module."""
	w = W(them)
	reset()
	tet = settings.pop("tet_dates", None)
	tet = TET_SEED if tet is None else tet
	bc_settings(**settings)
	frappe.db.sql("DELETE FROM `tabBC Tet Date`")
	child("BC Settings", "BC Settings", "BC Tet Date", "tet_dates",
		[{"year": y, "tet_date": d} for y, d in sorted(tet.items())])
	w.tet = {int(y): _d(d) for y, d in tet.items()}
	w.settings = {r[0]: r[1] for r in frappe.db.sql(
		"SELECT field, value FROM `tabSingles` WHERE doctype = 'BC Settings'")}
	for n, p, lo, hi in CAY_NHOM:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lo, rgt=hi,
			is_group=int(hi - lo > 1))
	for k in F.SONG_KHACH:
		insert("Customer", territory="Việt Nam", **k)
	for g in NHOM_HANG_SONG:
		insert("Item Group", name=g, item_group_name=g)
	for h in F.SONG_HANG:
		insert("Item", item_code=h["name"], stock_uom="Hộp", **h)
	frappe.cache().store.clear()

	thu_muc = tempfile.mkdtemp(prefix="bc_ls_seed_")
	try:
		ls_nap.load_file(F.ghi_html(w.fixture["raw"], thu_muc))
	finally:
		shutil.rmtree(thu_muc, ignore_errors=True)
	_kiem_lien_ket(w)
	w.cutover = "" if cutover is None else cutover
	w.published = bool(publish)
	frappe.db.set_single_value("BC Settings", "ls_cutover", w.cutover)
	frappe.db.set_single_value("BC Settings", "ls_in_reports", 1 if publish else 0)
	if live:
		_hoa_don_song(w)
	frappe.db.commit()
	frappe.cache().store.clear()
	return w.derive()


def _kiem_lien_ket(w: W) -> None:
	"""Liên kết bộ nạp ghi phải đúng kỳ vọng viết tay (ls_fixture.KHOP_*) — sai thì dừng ngay, khỏi kỳ vọng lệch."""
	kh = {r[0]: r[1] or None for r in frappe.db.sql("SELECT customer_name, customer FROM `tabBC Sales History Customer`")}
	mh = {r[0]: r[1] or None for r in frappe.db.sql("SELECT item_code, item FROM `tabBC Sales History Item`")}
	if kh != w.links["customers"] or mh != w.links["items"]:
		raise AssertionError("ls_seed: liên kết sau khi nạp khác ls_fixture.KHOP_KHACH / KHOP_HANG")
	dn = {r[0]: r[1] for r in frappe.db.sql("SELECT customer_name, name FROM `tabBC Sales History Customer`")}
	dm = {r[0]: r[1] for r in frappe.db.sql("SELECT item_code, name FROM `tabBC Sales History Item`")}
	if dn != w.docnames["customers"] or dm != w.docnames["items"]:
		raise AssertionError("ls_seed: tên LSK / LSM khác vị trí trong file")


# ─── Hoá đơn hệ thống mới ─────────────────────────────────────────────────────
def _ngay_thang(t: str, d: int) -> datetime.date:
	return datetime.date(int(t[:4]), int(t[5:7]), d)


def _thang_song() -> list:
	ra, t = [], f"{SONG_TU.year:04d}-{SONG_TU.month:02d}"
	while t <= f"{SONG_DEN.year:04d}-{SONG_DEN.month:02d}":
		ra.append(t)
		t = _thang_sau(t)
	return ra


def _ke_hoach() -> list:
	"""[(ngày, khách, là trả hàng, [(mã, số hộp có dấu)], docstatus, opening, lý do bỏ qua)] — cố định."""
	khach = [k["name"] for k in F.SONG_KHACH if k["name"] not in KHONG_MUA]
	hd = []
	mua_tet = {}  # khách → {mã Tết: hộp đã mua}
	for t in _thang_song():
		n = F.so_ngay(t)
		for ten in khach:
			for lan, (lo, hi) in enumerate(((1, 14), (15, n))):
				ngay = _ngay_thang(t, lo + _h("ngay", t, ten, lan) % (hi - lo + 1))
				dong = []
				for j in range(2):
					ma = HANG_THUONG[_h("ma", t, ten, lan, j) % len(HANG_THUONG)]
					if all(x[0] != ma for x in dong):
						dong.append((ma, 5 + _h("sl", t, ten, lan, j) % 40))
				if MUA_TU <= ngay <= TET_SONG:
					ma = HANG_TET[_h("tet", t, ten, lan) % len(HANG_TET)]
					sl = 10 + _h("slt", t, ten, lan) % 60
					dong.append((ma, sl))
					mua_tet.setdefault(ten, {})
					mua_tet[ten][ma] = mua_tet[ten].get(ma, 0) + sl
				hd.append((ngay, ten, 0, dong, 1, "No", None))
			if _h("tra", t, ten) % 3 == 0:  # trả hàng thường: khoảng 1/3 số khách mỗi tháng
				ma = HANG_THUONG[_h("matra", t, ten) % len(HANG_THUONG)]
				hd.append((_ngay_thang(t, 10 + _h("ngtra", t, ten) % 15), ten, 1,
					[(ma, -(1 + _h("sltra", t, ten) % 6))], 1, "No", None))
	for ten in sorted(mua_tet):  # trả hàng Tết SAU Tết (07 → 28/02/2027)
		ma = sorted(mua_tet[ten])[0]
		sl = min(mua_tet[ten][ma], 2 + _h("tratet", ten) % 10)
		hd.append((datetime.date(2027, 2, 7 + _h("ngtt", ten) % 22), ten, 1, [(ma, -sl)], 1, "No", None))
	# Ngày đặc biệt (biên cửa sổ, "hôm nay" của các bộ thử, mùng 1 Tết và ngày sau)
	hd += [
		(SONG_TU, "NPP Thử Nghiệm A", 0, [("MH05", 40), ("MH06", 12)], 1, "No", None),
		(datetime.date(2026, 10, 27), "Lữ hành thử 01", 0, [("MH04", 7)], 1, "No", None),
		(datetime.date(2026, 10, 31), "Showroom thử 01", 0, [("MH06", 9)], 1, "No", None),
		(datetime.date(2026, 12, 15), "KH-THU-0101", 0, [("MH01", 30), ("MH05", 6)], 1, "No", None),
		(TET_SONG, "Siêu thị thử 02", 0, [("MH02", 25)], 1, "No", None),
		(datetime.date(2027, 2, 7), "NPP Thử Nghiệm B", 1, [("MH05", -3)], 1, "No", None),
		(SONG_DEN, "Khách thử 001", 0, [("MH11", 20)], 1, "No", None),
		# Báo cáo phải bỏ qua:
		(SONG_TU, "NPP Thử Nghiệm A", 0, [("MH05", 1000)], 1, "Yes", "opening"),
		(datetime.date(2026, 11, 20), "Khách thử 001", 0, [("MH01", 50)], 0, "No", "draft"),
		(datetime.date(2026, 6, 15), "Siêu thị thử 02", 0, [("MH06", 30)], 2, "No", "cancelled"),
	]
	return hd


def _hoa_don_song(w: W) -> None:
	"""Ghi hoá đơn + dòng hàng (INSERT nhiều dòng một câu), điền w.live / w.ignored."""
	khach = {k["name"]: k for k in F.SONG_KHACH}
	hang = {h["name"]: h for h in F.SONG_HANG}
	cot_hd = ("name", "docstatus", "posting_date", "posting_time", "set_posting_time", "customer", "customer_name",
		"customer_group", "territory", "custom_tỉnh", "company", "currency", "net_total", "base_net_total", "grand_total",
		"base_grand_total", "rounded_total", "outstanding_amount", "is_return", "is_opening", "due_date", "update_stock",
		"status", "title")
	cot_dong = ("name", "parent", "parenttype", "parentfield", "idx", "docstatus", "item_code", "item_name",
		"item_group", "qty", "stock_qty", "conversion_factor", "uom", "stock_uom", "rate", "net_rate", "amount",
		"net_amount", "base_net_amount", "warehouse")
	hd_rows, dong_rows = [], []
	so_dong = 0
	for so, (ngay, ten, tra, dong, ds, opening, bo) in enumerate(_ke_hoach(), 1):
		k = khach[ten]
		nhom = "NPP" if ten == D_DOI_NHOM and ngay < D_NGAY_DOI else k["customer_group"]
		hd_ten = f"SI-LS-{so:05d}"
		tong = sum(sl * GIA[ma] for ma, sl in dong)
		trang_thai = {0: "Draft", 2: "Cancelled"}.get(ds, "Return" if tra else "Paid")
		hd_rows.append((hd_ten, ds, ngay, "10:00:00", 1, ten, k["customer_name"], nhom, "Việt Nam", TINH_SONG[ten],
			"HGC", "VND", tong, tong, tong * 108 // 100, tong * 108 // 100, tong * 108 // 100, 0, tra, opening,
			ngay + datetime.timedelta(days=30), 0, trang_thai, k["customer_name"]))
		for idx, (ma, sl) in enumerate(dong, 1):
			so_dong += 1
			h = hang[ma]
			tien = sl * GIA[ma]
			dong_rows.append((f"SII-LS-{so_dong:06d}", hd_ten, "Sales Invoice", "items", idx, ds, ma, h["item_name"],
				h["item_group"], sl, sl, 1, "Hộp", "Hộp", GIA[ma], GIA[ma], tien, tien, tien, "Thành phẩm - HGC"))
			if bo is None:
				w.live.append({"date": ngay, "invoice": hd_ten, "customer": ten, "customer_name": k["customer_name"],
					"customer_group": nhom, "item_code": ma, "item_name": h["item_name"], "item_group": h["item_group"],
					"amount": tien, "qty": sl, "is_return": tra, "province": TINH_SONG[ten]})
		if bo is not None:
			w.ignored.append({"invoice": hd_ten, "date": ngay, "why": bo, "amount": tong})
	_chen("Sales Invoice", cot_hd, hd_rows)
	_chen("Sales Invoice Item", cot_dong, dong_rows)


def _chen(bang: str, cot: tuple, rows: list, lo: int = 300) -> None:
	cot_sql = ", ".join(f"`{c}`" for c in cot)
	mot = "(" + ", ".join(["%s"] * len(cot)) + ")"
	for a in range(0, len(rows), lo):
		me = rows[a:a + lo]
		frappe.db.sql(f"INSERT INTO `tab{bang}` ({cot_sql}) VALUES " + ", ".join([mot] * len(me)),
			[v for r in me for v in r])


# ─── Kỳ vọng ngây thơ ─────────────────────────────────────────────────────────
def round_half(x, k=1) -> int:
	"""round(x × k) nửa xa số 0 (2,5 → 3; −2,5 → −3) trên số đúng (Fraction / int) — không qua float."""
	y = Fraction(x) * k
	n = abs(y)
	q = n.numerator // n.denominator
	if n - q >= Fraction(1, 2):
		q += 1
	return q if y >= 0 else -q


def round_boxes(x):
	"""Hộp / thùng: 3 chữ số thập phân; tròn → int."""
	n = round_half(x, 1000)
	return n // 1000 if n % 1000 == 0 else n / 1000


def published(so: dict) -> dict:
	"""Số CHƯA làm tròn của naive_hist / naive_live → số công bố (cùng khoá; "cartons" chỉ khi có)."""
	ra = {"sales": round_half(so["sales"]), "returns": round_half(so["returns"]), "net": round_half(so["net"]),
		"qty": round_boxes(so["qty"])}
	if "cartons" in so:
		ra["cartons"] = round_boxes(so["cartons"])
	return ra


def _so0(hop_thung=True) -> dict:
	z = {"sales": Fraction(0), "returns": Fraction(0), "net": Fraction(0), "qty": Fraction(0)}
	if hop_thung:
		z["cartons"] = Fraction(0)
	return z


def _loc_kenh(channels):
	if channels is None:
		return None
	return {channels} if isinstance(channels, str) else set(channels)


def tet_days(w: W) -> dict:
	"""Xem docstring module."""
	ngay = {**{y: _d(d) for y, d in TET_SEED.items()}, **w.tet}
	return {f"{d.year:04d}-{d.month:02d}": d.day for y, d in ngay.items() if d.year == y}


def naive_hist(w: W, a, b, kind=None, by=None, channels=None, mode="old", tet=None) -> dict:
	"""Xem docstring module. Trọng số tháng: đếm từng ngày của tháng nằm trong [a, b]."""
	a, b = _d(a), _d(b)
	tet = (kind == "tet") if tet is None else bool(tet)
	kenh = _loc_kenh(channels)
	ra = {"total": _so0(), "rows": {}}
	if not w.history_ok():
		return ra
	ngay_tet = tet_days(w)
	trong_so = {}  # tháng → (bán ra, trả về, hộp)
	t = w.first
	while t <= w.cutover:
		n = F.so_ngay(t)
		ngay = [d for d in range(1, n + 1) if a <= _ngay_thang(t, d) <= b]
		if len(ngay) == n:
			trong_so[t] = (Fraction(1), Fraction(1), Fraction(1))
		elif ngay:
			tt = ngay_tet.get(t) if tet else None
			if tt:
				truoc = sum(1 for d in ngay if d <= tt)
				sau = len(ngay) - truoc
				ws = Fraction(truoc, tt)
				trong_so[t] = (ws, Fraction(sau, n - tt) if n > tt else Fraction(0), ws)
			else:
				ws = Fraction(len(ngay), n)
				trong_so[t] = (ws, ws, ws)
		t = _thang_sau(t)
	tho = {}  # (khoá, tháng) → [bán ra, trả về, hộp, thùng] số nguyên
	for r in w.rows:
		t = r["month"]
		if t not in trong_so:
			continue
		ten, ma = r["customer"], r["item"]
		if kind is not None and w.kind[ma] != kind:
			continue
		kenh_dong = w.old_channel[ten] if mode == "old" else w.channel[ten]
		if kenh is not None and kenh_dong not in kenh:
			continue
		khoa = {None: None, "channel": kenh_dong, "customer": w.keys["customers"][ten], "item": w.keys["items"][ma],
			"kind": w.kind[ma], "province": w.province[ten], "period": t}[by]
		x = tho.setdefault((khoa, t), [0, 0, 0, 0])
		x[0] += r["sales"]
		x[1] += r["returns"]
		x[2] += r["qty"]
		x[3] += r["cartons"]
	nhom = {}
	for (khoa, t), (s, rt, q, c) in tho.items():
		ws, wr, wq = trong_so[t]
		for dich in ([ra["total"], nhom.setdefault(khoa, _so0())] if by is not None else [ra["total"]]):
			dich["sales"] += ws * s
			dich["returns"] += wr * rt
			dich["qty"] += wq * q
			dich["cartons"] += wq * c
	for x in [ra["total"], *nhom.values()]:
		x["net"] = x["sales"] - x["returns"]
	ra["rows"] = {k: x for k, x in nhom.items() if any((x["sales"], x["returns"], x["qty"], x["cartons"]))}
	return ra


def naive_live(w: W, a, b, kind=None, by=None, channels=None) -> dict:
	"""Xem docstring module."""
	a, b = _d(a), _d(b)
	kenh = _loc_kenh(channels)
	ra = {"total": _so0(False), "rows": {}}
	for x in w.live:
		if not a <= x["date"] <= b:
			continue
		loai = w.live_kind(x["item_group"])
		if kind is not None and loai != kind:
			continue
		kenh_dong = KENH_NHOM.get(x["customer_group"], "khac")
		if kenh is not None and kenh_dong not in kenh:
			continue
		khoa = {None: None, "channel": kenh_dong, "customer": x["customer"], "item": x["item_code"], "kind": loai,
			"province": x["province"], "period": f"{x['date'].year:04d}-{x['date'].month:02d}"}[by]
		for dich in ([ra["total"], ra["rows"].setdefault(khoa, _so0(False))] if by is not None else [ra["total"]]):
			if x["is_return"]:
				dich["returns"] -= x["amount"]
			else:
				dich["sales"] += x["amount"]
			dich["qty"] += x["qty"]
			dich["net"] = dich["sales"] - dich["returns"]
	return ra

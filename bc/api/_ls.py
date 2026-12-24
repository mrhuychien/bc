# -*- coding: utf-8 -*-
"""bc.api._ls — số bán hàng của hệ thống cũ (ba bảng BC Sales History*): cấu hình, có dùng được hay không, và quy
tắc gán kênh / loại hàng cho nhãn cũ (đặc tả §3.2, §4.2, §5.2). KHÔNG có method whitelisted.

Phần 1 — viết cùng bước nạp (bc.api.ls_nap):
  cfg()                         → {"cutover", "in_reports", "kind_map", "info"}: MỘT câu SELECT thẳng tabSingles,
                                  đã làm sạch; không bao giờ ném lỗi
  ready()                       → đã `bench migrate`: ba bảng có thật + BC Settings có đủ bốn field ls_* trong meta
  available(c=None)             → ready + mốc hợp lệ + bảng số có ít nhất một dòng
  in_reports(c=None)            → available + công tắc ls_in_reports = 1
  stamp(c=None)                 → chuỗi ngắn cho khoá cache (mốc | công tắc | lúc nạp | dấu file | tháng bắt đầu bán đều |
                                  bản đồ loại hàng | lúc sửa cuối của hai bảng khách / mã hàng)
  cutover_end(cutover=None)     → ngày cuối tháng mốc | None
  dau_dung(co_dong, info)       → tháng đầu số cũ được dùng: tháng đầu có dòng, hoặc tháng bắt đầu bán đều nếu muộn hơn
  Tháng / năm TC: month_of, month_start, month_end, add_month, fy_start_month, fy_of, fy_bounds, fy_name
  Kênh cũ:   old_channels(groups) → {nhóm khách cũ: kênh}
  Loại hàng: default_kind, group_kinds (mã cũ CHƯA nối), live_kind (mã cũ ĐÃ nối)
  (`c` = kết quả cfg() đã đọc sẵn — truyền vào để không đọc lại tabSingles.)

Phần 2 — bước đọc số (đặc tả §3.3, §3.4, §4.2, §5.2; chỉ câu SELECT, không ghi gì, không nhớ gì qua lời gọi):
  tet_date(year, dates=None)    → mùng 1 Tết của năm: BC Settings › Ngày Tết → TET_CU (2000–2022) →
                                  bc.install.SEED_TET_DATES (2023 →) → None (không có ở đâu: tháng đó tính theo ngày)
  parts(a, b, tet=False)        → các tháng số cũ trong cửa sổ [a, b] kèm trọng số (Fraction) và chất lượng
  window(a, b, by=None, kind=None, channels=None, channel_mode="old", tet=None, khach=None, nhom_tet=None)
                                → {"total", "rows", "used", "q", "est"}: số cũ của cửa sổ, ĐÃ nhân trọng số, đã làm tròn
  series(by=None, kind=None, channels=None, channel_mode="old", group="month", tu=None, den=None, khach=None, nhom_tet=None)
                                → {(tháng | năm TC, khoá): số}: cả tháng, KHÔNG trọng số (tab Lịch sử)
  moc_khach()                   → {Customer đã nối: tháng đầu / cuối có mua trong số cũ}
  late(channels=None)           → tổng số SAU mốc {first, last, sales, returns, net} | None (không cộng vào đâu)
  early(channels=None)          → như late(), cho số lẻ TRƯỚC tháng hệ thống cũ bắt đầu bán đều (không cộng vào đâu)
  dims()                        → hai bảng chiều nối LEFT JOIN với bản ghi đang dùng (khoá, tên hiển thị, kênh, loại …)
  labels(by)                    → {khoá: tên hiển thị …} cho khoá khách / mã hàng của series()
  closed(a, b, pa, cap=None)    → cặp "đủ tháng" của §3.4 (chỉ tính ngày, không đọc DB)
Khoảng số cũ được dùng: từ tháng hệ thống cũ bắt đầu bán đều (ls_info.regular_from, tính lúc nạp) đến hết tháng mốc —
xem _nguon(). Vài dòng lẻ trước đó (ghi sai ngày) mà được tính thì mọi tháng trống sau nó thành "đủ số, bán 0 đồng".
Khi chưa có số cũ dùng được (available() sai) mọi hàm đọc trả kết quả rỗng — không ném lỗi, không chạy câu nào
có thể hỏng; tham số sai (by / kind / channel_mode / group / ngày không đọc được) là lỗi lập trình → ValueError.

Mọi hàm "có / không" ở đây KHÔNG bao giờ ném lỗi: trước `bench migrate`, khi bảng bị xoá, field chưa có trong meta,
giá trị lưu sai mẫu / JSON hỏng — đều coi như "chưa có số cũ". Không cache qua request (vài câu truy vấn rẻ).
"""

from __future__ import annotations

import calendar
import datetime
import hashlib
import json
import re
from decimal import Decimal, localcontext
from fractions import Fraction

import frappe

from bc.api._common import (_KEYWORDS, _plain, channel_map, setting_int, tet_dates, tet_group,
	traditional_group)
from bc.api._ls_khop import la_ma_gia, n1, n2, z
from bc.install import SEED_TET_DATES

SETTINGS = "BC Settings"
FACT = "BC Sales History"
CUSTOMERS = "BC Sales History Customer"
ITEMS = "BC Sales History Item"
TABLES = (FACT, CUSTOMERS, ITEMS)
FIELDS = ("ls_cutover", "ls_in_reports", "ls_kind_map", "ls_info")  # BC Settings, chỉ bc.api.ls_nap ghi
KINDS = ("tet", "traditional", "other")

# Mốc "YYYY-MM": chỉ chữ số ASCII (\d của re còn nhận chữ số Unicode), so bằng fullmatch ("$" còn khớp trước "\n").
_MOC = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")
_INFO_SO = ("rows", "customers", "items")          # ls_info: số đếm
_INFO_THANG = ("first", "last", "suggested", "regular_from")  # ls_info: tháng "YYYY-MM"
_INFO_CHU = ("at", "sha")                           # ls_info: chữ (lúc nạp, 16 ký tự đầu SHA-256 của file)


# ─── Cấu hình (§3.2) ─────────────────────────────────────────────────────────
def cfg() -> dict:
	"""Bốn ô ls_* của BC Settings, đã làm sạch:

	{"cutover": "YYYY-MM" | None, "in_reports": bool, "kind_map": {nhóm hàng cũ: "tet"|"traditional"|"other"},
	 "info": {at, rows, customers, items, first, last, sha, suggested, regular_from} | None}

	MỘT câu SELECT thẳng tabSingles (như _common.hidden_sections) — không qua get_settings() / get_single_value: hai
	đường đó ném lỗi khi site chưa migrate field. Không bao giờ ném lỗi: đọc không được, ô trống, mốc sai mẫu, JSON
	hỏng → giá trị "chưa có"."""
	try:
		rows = frappe.db.sql("SELECT field, value FROM `tabSingles` WHERE doctype = %s AND field IN %s",
			(SETTINGS, FIELDS))
		v = {r[0]: r[1] for r in rows}
	except Exception:  # noqa: BLE001  (không bao giờ làm hỏng báo cáo vì số cũ)
		v = {}
	return {
		"cutover": norm_cutover(v.get("ls_cutover")),
		"in_reports": is_on(v.get("ls_in_reports")),
		"kind_map": parse_kind_map(v.get("ls_kind_map")),
		"info": parse_info(v.get("ls_info")),
	}


def norm_cutover(value) -> str | None:
	"""Mốc lưu trong ls_cutover → "YYYY-MM" nếu đúng mẫu (tháng 01–12, năm 0001–9998: tháng sau mốc và năm TC chứa
	mốc vẫn là ngày đọc được), còn lại None. Không bỏ khoảng trắng: BC Settings.validate cũng từ chối giá trị có
	khoảng trắng."""
	if isinstance(value, str) and _MOC.fullmatch(value) and value[:4] not in ("0000", "9999"):
		return value
	return None


def is_on(value) -> bool:
	"""Ô Check đọc thẳng từ tabSingles ("1" / "0" / None / chữ lạ): chỉ giá trị bằng 1 là bật."""
	try:
		return float(str(value).strip()) == 1
	except (TypeError, ValueError):
		return False


def parse_kind_map(text) -> dict:
	"""ls_kind_map (JSON {nhóm hàng cũ: loại}) → dict; trống / JSON hỏng / không phải object → {}; cặp sai bị bỏ."""
	try:
		d = json.loads(text) if isinstance(text, str) and text.strip() else {}
	except (ValueError, RecursionError):
		return {}
	if not isinstance(d, dict):
		return {}
	return {k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, str) and v in KINDS}


def parse_info(text) -> dict | None:
	"""ls_info (JSON về lần nạp cuối, KHÔNG có tên) → dict đủ chín khoá (khoá sai kiểu → None); trống / hỏng → None."""
	try:
		d = json.loads(text) if isinstance(text, str) and text.strip() else None
	except (ValueError, RecursionError):
		return None
	if not isinstance(d, dict):
		return None
	out = {k: (d.get(k) if type(d.get(k)) is int else None) for k in _INFO_SO}
	out.update({k: norm_cutover(d.get(k)) for k in _INFO_THANG})
	out.update({k: (d.get(k) if isinstance(d.get(k), str) else None) for k in _INFO_CHU})
	return out


def ready() -> bool:
	"""Đã `bench migrate`: ba bảng BC Sales History* có thật (table_exists, không has_column) và meta BC Settings có
	đủ bốn field ls_*. Không bao giờ ném lỗi."""
	try:
		if not all(frappe.db.table_exists(dt) for dt in TABLES):
			return False
		meta = frappe.get_meta(SETTINGS)
		return all(meta.has_field(f) for f in FIELDS)
	except Exception:  # noqa: BLE001
		return False


def available(c: dict | None = None) -> bool:
	"""Có số cũ dùng được: mốc hợp lệ, đã migrate, bảng số có ít nhất một dòng. Không bao giờ ném lỗi."""
	try:
		c = cfg() if c is None else c
		if not c["cutover"] or not ready():
			return False
		return bool(frappe.db.sql(f"SELECT name FROM `tab{FACT}` LIMIT 1"))
	except Exception:  # noqa: BLE001
		return False


def in_reports(c: dict | None = None) -> bool:
	"""Số cũ được ghép vào các báo cáo hiện tại: available() và công tắc ls_in_reports = 1. Không bao giờ ném lỗi."""
	try:
		c = cfg() if c is None else c
		return bool(c["in_reports"]) and available(c)
	except Exception:  # noqa: BLE001
		return False


def _dau_lien_ket() -> str:
	"""Số dòng + lúc sửa cuối của hai bảng khách / mã hàng cũ: đổi khi sửa liên kết trên Desk hay "Khớp lại" (mọi chỗ ghi
	liên kết đều ghi `modified`). Không bao giờ ném lỗi (chưa có bảng → "")."""
	try:
		return "|".join(str(x) for dt in (CUSTOMERS, ITEMS)
			for x in frappe.db.sql(f"SELECT COUNT(*), MAX(modified) FROM `tab{dt}`")[0])
	except Exception:  # noqa: BLE001
		return ""


def stamp(c: dict | None = None) -> str:
	"""Chuỗi ngắn đổi mỗi khi số cũ đưa vào báo cáo có thể đổi (mốc, công tắc, lần nạp, bản đồ loại hàng, liên kết khách /
	mã hàng) — ghép vào tham số của run_cached. Chỉ xoá cache lúc sửa là chưa đủ: một lượt đang tính dở theo số trước khi
	sửa sẽ ghi bản của nó vào cache SAU lúc xoá, và người mở sau thấy số cũ tới khi cache hết hạn."""
	c = cfg() if c is None else c
	info = c["info"] or {}
	km = json.dumps(c["kind_map"], sort_keys=True, ensure_ascii=False)
	return "|".join((c["cutover"] or "", "1" if c["in_reports"] else "0", info.get("at") or "", info.get("sha") or "",
		info.get("regular_from") or "", hashlib.md5(km.encode("utf-8")).hexdigest()[:8], _dau_lien_ket()))


def cutover_end(cutover: str | None = None) -> datetime.date | None:
	"""Ngày cuối của tháng mốc ("2026-04" → 2026-04-30). Không truyền → đọc mốc đang lưu. Mốc sai / trống → None."""
	m = norm_cutover(cutover) if cutover is not None else cfg()["cutover"]
	return month_end(m) if m else None


# ─── Tháng "YYYY-MM" và năm tài chính ────────────────────────────────────────
def month_of(d) -> str:
	"""date / datetime / chuỗi "YYYY-MM-DD…" → "YYYY-MM"."""
	if isinstance(d, (datetime.date, datetime.datetime)):
		return f"{d.year:04d}-{d.month:02d}"
	return str(d)[:7]


def month_start(m: str) -> datetime.date:
	return datetime.date(int(m[:4]), int(m[5:7]), 1)


def month_end(m: str) -> datetime.date:
	y, mo = int(m[:4]), int(m[5:7])
	return datetime.date(y, mo, calendar.monthrange(y, mo)[1])


def add_month(m: str, n: int) -> str:
	"""Cộng / trừ n tháng: add_month("2026-01", -1) = "2025-12"."""
	k = int(m[:4]) * 12 + int(m[5:7]) - 1 + n
	return f"{k // 12:04d}-{k % 12 + 1:02d}"


def fy_start_month() -> int:
	"""Tháng bắt đầu năm TC của bc (BC Settings.fy_start_month, mặc định 5); giá trị ngoài 1–12 → 5."""
	m = setting_int("fy_start_month", 5)
	return m if 1 <= m <= 12 else 5


def fy_of(m: str, start_month: int) -> int:
	"""Năm TC chứa tháng m (khoá = năm dương lịch của tháng đầu năm TC)."""
	y, mo = int(m[:4]), int(m[5:7])
	return y if mo >= start_month else y - 1


def fy_bounds(fy: int, start_month: int) -> tuple:
	"""(ngày đầu, ngày cuối) của năm TC `fy`."""
	return datetime.date(fy, start_month, 1), month_end(add_month(f"{fy:04d}-{start_month:02d}", 11))


def fy_name(fy: int, start_month: int) -> str:
	"""Nhãn năm TC: "2025–26" (gạch ngang dài); năm TC trùng năm dương lịch (tháng 1) → "2025"."""
	return str(fy) if start_month == 1 else f"{fy}–{(fy + 1) % 100:02d}"


# ─── Nhóm khách cũ → kênh (§4.2) ─────────────────────────────────────────────
def old_channels(groups) -> dict:
	"""{nhóm khách CŨ: "npp"|"mt"|"dulich"|"showroom"|"khac"} cho các nhóm đưa vào.

	Tìm Customer Group đang dùng ứng với nhóm cũ G, lần lượt: (1) nhóm tên Y HỆT G; (2) nhóm DUY NHẤT có n1(tên) =
	n1(G) — khác hoa thường / khoảng trắng; (3) nhóm DUY NHẤT có n2(tên) = n2(G) — khác thêm dấu. Tìm được → kênh của
	nhóm đó (channel_map). Không tìm được (kể cả khi hai nhóm trở lên cùng khoá) → dò từ khoá trên tên không dấu
	(_common._KEYWORDS, như channel_map làm với tên nhóm). Kênh không có Customer Group đang dùng nào thuộc → "khac".
	So tên ở Python trên chuỗi đã chuẩn hoá (bc.api._ls_khop) — không để SQL so tên.
	"""
	cmap = channel_map()
	co = set(cmap.values())
	theo_khoa = ({}, {})  # n1 / n2 của tên nhóm đang dùng → các nhóm mang khoá đó
	for ten in cmap:
		for bang, k in zip(theo_khoa, (n1(ten), n2(ten))):
			if k:
				bang.setdefault(k, []).append(ten)
	out = {}
	for g in groups:
		g = "" if g is None else str(g)
		nhom = g if g in cmap else None
		for bang, k in zip(theo_khoa, (n1(g), n2(g))):
			if nhom is None and k and len(bang.get(k, ())) == 1:
				nhom = bang[k][0]
		if nhom is not None:
			k = cmap[nhom]
		else:
			text = _plain(g)
			k = next((key for key, pats in _KEYWORDS if any(re.search(p, text) for p in pats)), "khac")
		out[g] = k if k in co else "khac"
	return out


# ─── Nhóm hàng cũ → loại hàng (§4.2) ─────────────────────────────────────────
def default_kind(group, tet: str | None = None, traditional: str | None = None) -> str:
	"""Loại mặc định theo TÊN nhóm hàng cũ: z(nhóm) = z(nhóm Tết của BC Settings) → "tet"; = z(nhóm truyền thống) →
	"traditional"; còn lại "other". z bỏ dấu, hoa / thường, gộp chữ lặp: "Hàng TTết" ≈ "Hàng Tết".
	tet / traditional: tên nhóm đã đọc sẵn (None → đọc BC Settings)."""
	g = z(group or "")
	if not g:
		return "other"
	if g == z(tet_group() if tet is None else tet):
		return "tet"
	if g == z(traditional_group() if traditional is None else traditional):
		return "traditional"
	return "other"


def group_kinds(groups, kind_map: dict | None = None) -> dict:
	"""{nhóm hàng cũ: {"kind", "default_kind", "overridden"}} — loại áp cho mã cũ CHƯA nối của nhóm: quản trị đã đặt
	(ls_kind_map) thì theo đó, không thì mặc định theo tên. kind_map None → đọc cfg()."""
	km = cfg()["kind_map"] if kind_map is None else kind_map
	tet, trad = tet_group(), traditional_group()
	out = {}
	for g in groups:
		d = default_kind(g, tet, trad)
		k = km.get(g)
		out[g] = {"kind": k or d, "default_kind": d, "overridden": k is not None}
	return out


def live_kind(item_group, tet: str | None = None, traditional: str | None = None) -> str:
	"""Loại của mã cũ ĐÃ nối: theo nhóm của Item đang dùng, so tên y hệt như các báo cáo so sii.item_group."""
	if item_group and item_group == (tet_group() if tet is None else tet):
		return "tet"
	if item_group and item_group == (traditional_group() if traditional is None else traditional):
		return "traditional"
	return "other"


# ═══ Phần 2 — bước đọc số ════════════════════════════════════════════════════
# ─── Ngày Tết (§3.3) ─────────────────────────────────────────────────────────
# Mùng 1 Tết (dương lịch) 2000–2022 theo âm lịch VIỆT NAM (UTC+7 — vd 2007 là 17/02, lịch Trung Quốc ra 18/02). MỘT
# dict literal: lunar_check.mjs đối chiếu từng năm với lib/lunar.js, kiểm các năm liền nhau và nối ĐÚNG vào năm đầu
# của bc.install.SEED_TET_DATES (từ 2023 dùng bảng đó — nhập, không chép). Chỉ dùng cho năm BC Settings không khai.
TET_CU = {  # năm: (tháng, ngày)
	2000: (2, 5), 2001: (1, 24), 2002: (2, 12), 2003: (2, 1), 2004: (1, 22), 2005: (2, 9), 2006: (1, 29),
	2007: (2, 17), 2008: (2, 7), 2009: (1, 26), 2010: (2, 14), 2011: (2, 3), 2012: (1, 23), 2013: (2, 10),
	2014: (1, 31), 2015: (2, 19), 2016: (2, 8), 2017: (1, 28), 2018: (2, 16), 2019: (2, 5), 2020: (1, 25),
	2021: (2, 12), 2022: (2, 1),
}

_Q = {"exact": 0, "conv": 1, "est": 2}  # chất lượng: cửa sổ lấy mức TỆ nhất của các tháng
_BY = (None, "channel", "customer", "item", "kind", "group", "province", "period")
_BY_SERIES = (None, "channel", "customer", "item", "kind", "province")
_MODES = ("old", "current")
_GROUPS = ("month", "fy")
_TINH_TRONG = "Khác"  # tỉnh của khách cũ khi cột province trống (như _provinces.resolve)


def _tet_cai_dat() -> dict:
	"""BC Settings › Ngày Tết {năm: date}; đọc không được → {} (chỉ còn hai bảng dựng sẵn)."""
	try:
		return tet_dates()
	except Exception:  # noqa: BLE001  (không bao giờ làm hỏng báo cáo vì số cũ)
		return {}


def tet_date(year: int, dates: dict | None = None) -> datetime.date | None:
	"""Mùng 1 Tết của năm dương lịch `year`. Thứ tự tra: BC Settings › Ngày Tết (quản trị sửa được) → TET_CU
	(2000–2022) → bc.install.SEED_TET_DATES (2023 →); năm không có ở đâu → None (tháng có Tết của năm đó tính theo tỷ
	lệ ngày như mọi tháng). dates: tet_dates() đã đọc sẵn (None → đọc BC Settings)."""
	d = (_tet_cai_dat() if dates is None else dates).get(year)
	if d:
		return d
	md = TET_CU.get(year) or SEED_TET_DATES.get(year)
	return datetime.date(year, md[0], md[1]) if md else None


# ─── Tham số ─────────────────────────────────────────────────────────────────
def _ngay(v) -> datetime.date:
	"""date / datetime / chuỗi "YYYY-MM-DD…" → date. Khác → ValueError (lỗi lập trình, không phải "chưa có số")."""
	if isinstance(v, datetime.datetime):
		return v.date()
	if isinstance(v, datetime.date):
		return v
	if isinstance(v, str):
		return datetime.date.fromisoformat(v[:10])
	raise ValueError("bc.api._ls: ngày phải là date hoặc chuỗi YYYY-MM-DD")


def _kiem(value, allowed: tuple, ten: str) -> None:
	if value not in allowed:
		raise ValueError(f"bc.api._ls: tham số {ten} không hợp lệ")


def _kiem_thang(m, ten: str) -> None:
	if m is not None and norm_cutover(m) is None:
		raise ValueError(f"bc.api._ls: tham số {ten} phải là tháng YYYY-MM")


def _kenh_loc(channels) -> frozenset | None:
	"""channels: None = mọi kênh; một chuỗi = một kênh; tập / danh sách = các kênh đó (rỗng → không dòng nào)."""
	if channels is None:
		return None
	if isinstance(channels, str):
		return frozenset((channels,))
	return frozenset(channels)


def _khach_loc(khach) -> frozenset | None:
	"""khach: None = mọi khách cũ; một chuỗi = MỘT Customer đang dùng; tập / danh sách = các Customer đó (rỗng → không dòng
	nào). Chỉ khách cũ ĐÃ NỐI mới có Customer: lọc theo khách thì khách cũ chưa nối luôn bị bỏ (kể cả khi tập có None)."""
	loc = _kenh_loc(khach)
	return loc if loc is None else loc - {None, ""}


# ─── Có số cũ dùng được không + tháng đầu ────────────────────────────────────
def dau_dung(co_dong: str, info: dict | None) -> str:
	"""Tháng đầu số cũ được DÙNG = số lớn hơn giữa tháng đầu có dòng (co_dong) và ls_info.regular_from — tháng hệ thống cũ
	bắt đầu bán đều, bộ nạp tính bằng _ls_doc.thang_dau_deu. info = parse_info(ls_info); thiếu / hỏng → co_dong."""
	return max(co_dong, (info or {}).get("regular_from") or "")


def _nguon(c: dict | None = None) -> dict | None:
	"""Số cũ dùng được → {"cutover", "first", "co_dong", "kind_map"}; không → None. Không bao giờ ném lỗi: như
	available() (mốc hợp lệ, đã migrate, bảng số có dòng) — MIN(period) vừa kiểm có dòng vừa ra tháng đầu có dòng.

	first = dau_dung(co_dong, info): mọi hàm đọc bắt đầu từ đó; phần trước đó là số lẻ, chỉ early() nói tới."""
	try:
		c = cfg() if c is None else c
		if not c["cutover"] or not ready():
			return None
		r = frappe.db.sql(f"SELECT MIN(period) FROM `tab{FACT}`")
		d = r[0][0] if r else None
		if not d:
			return None
		co_dong = month_of(d)
		return {"cutover": c["cutover"], "first": dau_dung(co_dong, c["info"]), "co_dong": co_dong,
			"kind_map": c["kind_map"]}
	except Exception:  # noqa: BLE001
		return None


# ─── Trọng số tháng (§3.3) ───────────────────────────────────────────────────
def _giao(d0: int, d1: int, lo: int, hi: int) -> int:
	"""Số ngày chung của [d0, d1] và [lo, hi]."""
	return max(0, min(d1, hi) - max(d0, lo) + 1)


def parts(a, b, tet: bool = False) -> list:
	"""Các tháng số cũ (từ tháng đầu được dùng — _nguon()["first"] — đến hết tháng mốc) nằm trong cửa sổ [a, b] (tính cả
	hai đầu), tăng dần:

	[{"month": "YYYY-MM", "d0", "d1" (ngày đầu / cuối của cửa sổ trong tháng), "days" (= d1 − d0 + 1), "of" (số ngày
	  của tháng), "tet_day" (ngày mùng 1 Tết trong tháng khi áp quy ước Tết, không thì None),
	  "w_sales", "w_returns", "w_qty" (Fraction — trọng số bán ra / trả về / hộp, thùng dùng w_qty), "q"}]

	- Cả tháng (d0 = 1, d1 = N): trọng số 1, q "exact" (kể cả tháng có Tết).
	- tet=True (số chỉ hàng Tết) và tháng có mùng 1 Tết ngày T: w_sales = |[d0,d1] ∩ [1,T]| / T, w_returns =
	  |[d0,d1] ∩ [T+1,N]| / (N − T), w_qty = w_sales; q "conv" khi d0 = 1 và d1 = T, còn lại "est". T = N (Tết đúng
	  ngày cuối tháng — chỉ 31/01/2014 và 31/01/2033 trong 2000–2045): không còn ngày nào sau Tết trong tháng →
	  w_returns = 0 ở mọi cửa sổ cắt giữa tháng; trả về của tháng đó chỉ có mặt khi lấy trọn tháng.
	- Còn lại: mọi trọng số (d1 − d0 + 1) / N, q "est".
	b < a, hay cửa sổ không chạm tháng số cũ nào, hay chưa có số cũ → []."""
	return _phan(_ngay(a), _ngay(b), bool(tet), _nguon())


def _phan(a: datetime.date, b: datetime.date, tet: bool, h: dict | None) -> list:
	if h is None or b < a:
		return []
	dau, cuoi = max(month_of(a), h["first"]), min(month_of(b), h["cutover"])
	if dau > cuoi:
		return []
	ngay_tet = {}
	if tet:
		cd = _tet_cai_dat()
		for y in range(int(dau[:4]), int(cuoi[:4]) + 1):
			d = tet_date(y, cd)
			if d and d.year == y:
				ngay_tet[month_of(d)] = d.day
	ra, m = [], dau
	while m <= cuoi:
		e = month_end(m)
		n = e.day
		d0 = a.day if month_of(a) == m else 1
		d1 = b.day if month_of(b) == m else n
		t = ngay_tet.get(m)
		if d0 == 1 and d1 == n:
			ws = wr = Fraction(1)
			q = "exact"
		elif t:
			ws = Fraction(_giao(d0, d1, 1, t), t)
			wr = Fraction(_giao(d0, d1, t + 1, n), n - t) if n > t else Fraction(0)
			q = "conv" if d0 == 1 and d1 == t else "est"
		else:
			ws = wr = Fraction(d1 - d0 + 1, n)
			q = "est"
		ra.append({"month": m, "d0": d0, "d1": d1, "days": d1 - d0 + 1, "of": n, "tet_day": t, "w_sales": ws,
			"w_returns": wr, "w_qty": ws, "q": q})
		m = add_month(m, 1)
	return ra


# ─── Hai bảng chiều (§4.2) ───────────────────────────────────────────────────
def _so(v):
	"""Số từ DB (Decimal qua pymysql; Frappe thật đổi DECIMAL thành float) → int khi tròn, không thì float."""
	if v is None:
		return 0
	if isinstance(v, Decimal):
		return int(v) if v == v.to_integral_value() else float(v)
	if isinstance(v, float) and v.is_integer():
		return int(v)
	return v


def dich_that(lien_ket, dich) -> str | None:
	"""Bản ghi đang dùng mà một liên kết cũ THẬT SỰ trỏ tới, từ kết quả LEFT JOIN trên khoá chính (`dich` = tên bản ghi
	nối được | None): chỉ khi tên đó đúng Y giá trị đã lưu; không thì liên kết treo → None (tính là chưa nối, §4.2).

	JOIN của MariaDB so theo utf8mb4_unicode_ci: xoá khách 'Lân' rồi tạo khách khác tên 'Lan' (hay 'lân', 'Lân ') thì
	câu JOIN nối liên kết còn lại sang khách mới — số cũ của khách này sẽ chạy sang khách kia. So lại ở Python là đủ:
	Frappe luôn lưu ô Link đúng y tên bản ghi đích (Document.get_invalid_links ghi lại values.name), đổi tên bản ghi
	thì rename_doc sửa luôn ô Link."""
	return dich if dich and dich == lien_ket else None


def _khach() -> dict:
	"""{tên LSK-…: {...}} — MỘT câu SELECT: khách cũ LEFT JOIN Customer đang dùng (liên kết treo = chưa nối)."""
	rows = frappe.db.sql(f"""SELECT k.name, k.customer_name, k.old_group, k.province, k.customer, c.name,
			c.customer_name, c.customer_group
		FROM `tab{CUSTOMERS}` k LEFT JOIN `tabCustomer` c ON c.name = k.customer""")
	cu = old_channels({r[2] or "" for r in rows})
	cmap = channel_map()
	ra = {}
	for ten, ten_cu, nhom, tinh, lk, dich, ten_song, nhom_song in rows:
		song = dich_that(lk, dich)
		kenh_cu = cu[nhom or ""]
		ra[ten] = {
			"name": ten, "key": song if song else "ls:" + ten,
			"customer_name": (ten_song or song) if song else (ten_cu or ""),
			"linked": bool(song), "customer": song, "old_group": nhom or "",
			"old_channel": kenh_cu, "channel": cmap.get(nhom_song or "", "khac") if song else kenh_cu,
			"province": tinh or _TINH_TRONG,
		}
	return ra


def _hang(kind_map: dict, nhom_tet=None) -> dict:
	"""{tên LSM-…: {...}} — MỘT câu SELECT: mã cũ LEFT JOIN Item đang dùng (liên kết treo = chưa nối). nhom_tet: xem window()."""
	rows = frappe.db.sql(f"""SELECT m.name, m.item_code, m.item_name, m.old_group, m.boxes_per_carton, m.item, i.name,
			i.item_name, i.item_group
		FROM `tab{ITEMS}` m LEFT JOIN `tabItem` i ON i.name = m.item""")
	tet, trad = tet_group(), traditional_group()
	mot_nhom = tet if nhom_tet is None else ""  # có nhom_tet thì nhóm Tết của BC Settings không còn tự là hàng Tết
	ra = {}
	for ten, ma, ten_hang, nhom, hop_thung, lk, dich, ten_song, nhom_song in rows:
		song = dich_that(lk, dich)
		if song:
			loai = "tet" if nhom_tet is not None and nhom_song in nhom_tet else live_kind(nhom_song, mot_nhom, trad)
		else:
			loai = kind_map.get(nhom or "") or default_kind(nhom, tet, trad)
		ra[ten] = {
			"name": ten, "key": song if song else "ls:" + ten,
			"item_code": song if song else (ma or ""),
			"item_name": (ten_song or ten_hang or "") if song else (ten_hang or ""),
			"linked": bool(song), "item": song, "kind": loai,
			"placeholder": not song and la_ma_gia(ma), "old_code": ma or "", "old_group": nhom or "",
			"item_group": nhom_song if song else None, "boxes_per_carton": _so(hop_thung),
		}
	return ra


def _nhom_hang(mh: dict) -> dict:
	"""{tên LSM-…: {"item_group", "linked"}}: nhóm hàng ĐANG DÙNG mà số của từng mã cũ được tính vào — thêm MỘT câu SELECT
	(các Item Group, nhóm nào có mã hàng). Mã đã nối → nhóm của Item đang dùng. Mã chưa nối → theo loại của nó: Tết / truyền
	thống → nhóm Tết / truyền thống của BC Settings; loại khác → Item Group ứng với tên nhóm cũ, tìm như old_channels: tên Y
	HỆT, rồi nhóm DUY NHẤT cùng n1, rồi DUY NHẤT cùng n2; không có → chính tên nhóm cũ. Tên trống → "Khác" như
	kd.get_item_groups; loại khác mà tên ứng với nhóm Tết / truyền thống (quản trị đã đặt lại loại) cũng → "Khác".

	linked: nhóm đang dùng thật — có ít nhất một mã hàng, hoặc là "Khác" / hai nhóm của BC Settings (tính là nhóm đang dùng cả
	khi không có Item Group nào tên đó). Item Group trống (ERPNext tạo sẵn "Sản phẩm", "Dịch vụ"…) hay nhóm cha → False: năm
	nay chắc chắn không có số, coi là nhóm đang bán thì thành ngành hàng mất trắng."""
	theo_loai = {"tet": tet_group(), "traditional": traditional_group()}
	co = dict(frappe.db.sql("""SELECT g.name, EXISTS (SELECT 1 FROM `tabItem` i WHERE i.item_group = g.name)
		FROM `tabItem Group` g"""))
	da_co = {n1(t) for t in co}
	theo_khoa = ({}, {}, {})  # tên y hệt / n1 / n2 → các nhóm mang khoá đó
	for ten in [*co, *(t for t in ("Khác", *theo_loai.values()) if n1(t) not in da_co)]:
		for bang, k in zip(theo_khoa, (ten, n1(ten), n2(ten))):
			bang.setdefault(k, []).append(ten)

	def dang_dung(ten):
		return next((b[k][0] for b, k in zip(theo_khoa, (ten, n1(ten), n2(ten))) if k and len(b.get(k, ())) == 1), None)

	def dong(ten, linked=True):
		return {"item_group": ten or "Khác", "linked": linked}

	theo_loai = {k: dong(dang_dung(t) or t) for k, t in theo_loai.items()}
	hai_nhom, nhom_cu = {x["item_group"] for x in theo_loai.values()}, {}
	for g in {x["old_group"] for x in mh.values() if not x["linked"]}:
		t = dang_dung(g)
		nhom_cu[g] = dong("Khác") if not g or t in hai_nhom else dong(t or g, bool(co.get(t)) or n1(t or g) == n1("Khác"))
	return {ten: dong(x["item_group"]) if x["linked"] else theo_loai.get(x["kind"]) or nhom_cu[x["old_group"]]
		for ten, x in mh.items()}


def _khach_mo(ten) -> dict:
	"""Dòng số trỏ tới khách cũ không còn trong bảng chiều (không xảy ra với bộ nạp): khoá riêng, kênh / tỉnh Khác."""
	ten = ten or ""
	return {"name": ten, "key": "ls:" + ten, "customer_name": ten, "linked": False, "customer": None, "old_group": "",
		"old_channel": "khac", "channel": "khac", "province": _TINH_TRONG}


def _hang_mo(ten) -> dict:
	ten = ten or ""
	return {"name": ten, "key": "ls:" + ten, "item_code": ten, "item_name": "", "linked": False, "item": None,
		"kind": "other", "placeholder": False, "old_code": "", "old_group": "", "item_group": None,
		"boxes_per_carton": 0}


def dims() -> dict:
	"""Hai bảng chiều của số cũ nối với bản ghi đang dùng — HAI câu SELECT (mỗi bảng một câu LEFT JOIN), không nhớ gì
	sau lời gọi; chỉ channel_map() dùng cache chung của nó. Chưa có số cũ → {"customers": {}, "items": {}}.

	{"customers": {tên LSK-…: {"name", "key", "customer_name", "linked", "customer", "old_group", "old_channel",
	                            "channel", "province"}},
	 "items":     {tên LSM-…: {"name", "key", "item_code", "item_name", "linked", "item", "kind", "placeholder",
	                            "old_code", "old_group", "item_group", "boxes_per_carton"}}}

	Khách: đã nối (Customer đích CÓ THẬT — liên kết treo tính là chưa nối) → key = Customer.name, customer_name = tên
	đang dùng, channel = kênh của nhóm khách HIỆN TẠI; chưa nối → key "ls:" + tên LSK, tên cũ, channel = kênh cũ.
	old_channel = kênh của nhóm cũ (old_channels). province = tỉnh đã quy về 34 tỉnh lúc nạp (trống → "Khác").
	Mã hàng: đã nối → key = item_code = Item.name, item_name đang dùng, kind theo nhóm của Item đang dùng (live_kind);
	chưa nối → key "ls:" + tên LSM (mã cũ trùng mã một Item đang dùng vẫn là khoá riêng), item_code = mã cũ, kind =
	ls_kind_map nếu quản trị đã đặt, không thì theo tên nhóm cũ (default_kind). placeholder = mã giả "(…)" chưa nối.
	Tên LSK / LSM đổi sau mỗi lần nạp — không lưu ở đâu cả."""
	h = _nguon()
	if h is None:
		return {"customers": {}, "items": {}}
	return {"customers": _khach(), "items": _hang(h["kind_map"])}


def labels(by: str) -> dict:
	"""Tên hiển thị theo KHOÁ (khoá của series() / window()): by="customer" → {khoá: {"customer_name", "linked",
	"channel" (kênh hiện tại)}}; by="item" → {khoá: {"item_code", "item_name", "kind", "linked", "placeholder"}}.
	Nhiều khách cũ nối cùng một Customer → một khoá, thông tin của Customer đó. Chưa có số cũ → {}."""
	_kiem(by, ("customer", "item"), "by")
	h = _nguon()
	if h is None:
		return {}
	if by == "customer":
		return {x["key"]: {"customer_name": x["customer_name"], "linked": x["linked"], "channel": x["channel"]}
			for x in _khach().values()}
	return {x["key"]: {"item_code": x["item_code"], "item_name": x["item_name"], "kind": x["kind"],
		"linked": x["linked"], "placeholder": x["placeholder"]} for x in _hang(h["kind_map"]).values()}


# ─── Đọc bảng số ─────────────────────────────────────────────────────────────
def _dec(v) -> Decimal:
	"""Số của SUM (Decimal; float trên Frappe thật; None khi rỗng) → Decimal đúng y giá trị in ra."""
	if isinstance(v, Decimal):
		return v
	if v is None:
		return Decimal(0)
	if isinstance(v, float):
		return Decimal(repr(v))
	return Decimal(v)


def _loc_cot(cot: str, chieu: dict, dat, ngoai: bool) -> tuple | None:
	"""Điều kiện SQL "bản ghi cũ ở cột Link `cot` qua bộ lọc" → (mệnh đề, tham số), hoặc None khi chắc chắn không dòng
	nào qua. chieu: bảng chiều {tên bản ghi cũ: …}; dat(thông tin) → qua hay không; ngoai: dòng số trỏ tới bản ghi
	KHÔNG có trong bảng chiều (_khach_mo, _hang_mo) có qua không. Chỉ so khoá chính LSK-… / LSM-… (cột Link)."""
	ten = sorted(t for t, x in chieu.items() if dat(x) != ngoai)
	if ngoai:
		return (f" AND ({cot} IS NULL OR {cot} NOT IN %({cot})s)", {cot: tuple(ten)}) if ten else ("", {})
	return (f" AND {cot} IN %({cot})s", {cot: tuple(ten)}) if ten else None


def _quet(h: dict, khoang: list, by, kind, kenh, mode: str, khach: frozenset | None = None, nhom_tet=None):
	"""Đọc bảng số: mỗi (kỳ, tháng đầu, tháng cuối) của `khoang` là MỘT câu SELECT trên các dòng có period trong
	khoảng đó, gom theo period khi kỳ là None (kỳ = tháng "YYYY-MM" của dòng) — không thì cả khoảng là một kỳ — và
	CHỈ cột Link mà `by` cần (customer: kênh, khách, tỉnh; item: mã, loại) → lần lượt (kỳ, khoá, thông tin chiều,
	(bán ra, trả về, hộp, thùng) Decimal) của các nhóm qua bộ lọc.

	Kênh / loại của từng bản ghi cũ tra bằng Python trên bảng chiều (đọc một lần cho mọi khoảng); bộ lọc kênh / khách /
	loại đổi thành danh sách khoá chính trong WHERE (_loc_cot) — lọc rồi mới gom, không kéo mọi cặp tháng × khách × mã về
	Python. USE INDEX FOR GROUP BY (): không thì MariaDB gom bằng cách đọc cả chỉ mục customer / item rồi tra từng dòng
	— chậm gấp bốn đọc thẳng bảng; mệnh đề không nêu tên chỉ mục nào nên luôn hợp lệ."""
	kenh_cua = "channel" if mode == "current" else "old_channel"
	can_k, can_h = by in ("channel", "customer", "province"), by in ("item", "kind", "group")
	loc_k = kenh is not None or khach is not None
	kh = _khach() if can_k or loc_k else {}
	mh = _hang(h["kind_map"], nhom_tet) if can_h or kind is not None else {}
	nhom = _nhom_hang(mh) if by == "group" else {}
	loc, tham_so = "", {}
	for x in (_loc_cot("customer", kh, lambda k: (kenh is None or k[kenh_cua] in kenh)
				and (khach is None or k["customer"] in khach), khach is None and "khac" in kenh) if loc_k else ("", {}),
			_loc_cot("item", mh, lambda m: m["kind"] == kind, kind == "other") if kind is not None else ("", {})):
		if x is None:
			return
		loc += x[0]
		tham_so.update(x[1])
	lien_ket = ["customer"] if can_k else ["item"] if can_h else []
	for ky, dau, cuoi in khoang:
		cot = (["period"] if ky is None else []) + lien_ket
		chon = "".join(x + ", " for x in cot)
		goi_y, gom = (" USE INDEX FOR GROUP BY ()", " GROUP BY " + ", ".join(cot)) if cot else ("", "")
		rows = frappe.db.sql(f"""SELECT {chon}SUM(sales), SUM(returns), SUM(qty), SUM(cartons)
			FROM `tab{FACT}`{goi_y} WHERE period BETWEEN %(a)s AND %(b)s{loc}{gom}""",
			{"a": month_start(dau), "b": month_end(cuoi), **tham_so})
		o = 1 if ky is None else 0  # vị trí cột Link trong dòng kết quả
		for r in rows:
			ci = (kh.get(r[o]) or _khach_mo(r[o])) if can_k else None
			ii = (mh.get(r[o]) or _hang_mo(r[o])) if can_h else None
			m = month_of(r[0]) if ky is None else ky
			if by is None:
				k = None
			elif by == "period":
				k = m
			elif by == "channel":
				k = ci[kenh_cua]
			elif by == "customer":
				k = ci["key"]
			elif by == "province":
				k = ci["province"]
			elif by == "item":
				k = ii["key"]
			elif by == "group":
				ii = nhom.get(r[o]) or {"item_group": "Khác", "linked": True}
				k = ii["item_group"]
			else:
				k = ii["kind"]
			yield m, k, (ci if by == "customer" else ii if by in ("item", "group") else None), \
				(_dec(r[-4]), _dec(r[-3]), _dec(r[-2]), _dec(r[-1]))


def _cong(acc: dict, k, v: tuple) -> None:
	x = acc.get(k)
	if x is None:
		acc[k] = list(v)
	else:
		x[0] += v[0]
		x[1] += v[1]
		x[2] += v[2]
		x[3] += v[3]


# ─── Làm tròn (cuối cùng, một lần cho mỗi số công bố) ──────────────────────
def _tron(x: Fraction, k: int = 1) -> int:
	"""round(x × k) nửa xa số 0 (2,5 → 3; −2,5 → −3), trên số đúng (Fraction) — không qua float."""
	y = Fraction(x) * k
	q, r = divmod(abs(y.numerator), y.denominator)
	if 2 * r >= y.denominator:
		q += 1
	return q if y >= 0 else -q


def _hop(x: Fraction):
	"""Hộp / thùng: 3 chữ số thập phân; tròn → int."""
	n = _tron(x, 1000)
	return n // 1000 if n % 1000 == 0 else n / 1000


def _so_cong_bo(s: Fraction, r: Fraction, q: Fraction, c: Fraction) -> dict:
	"""Năm số công bố từ số CHƯA làm tròn: tiền tròn đồng (net = làm tròn của bán ra − trả về chưa tròn), hộp / thùng
	3 chữ số thập phân."""
	return {"sales": _tron(s), "returns": _tron(r), "net": _tron(s - r), "qty": _hop(q), "cartons": _hop(c)}


def _khong() -> dict:
	return {"sales": 0, "returns": 0, "net": 0, "qty": 0, "cartons": 0}


# ─── window (§3.3, §5.2) ─────────────────────────────────────────────────────
def window(a, b, by=None, kind=None, channels=None, channel_mode: str = "old", tet=None, khach=None, nhom_tet=None) -> dict:
	"""Số cũ của cửa sổ [a, b] (ngày, tính cả hai đầu): tháng ≤ mốc, mỗi tháng nhân trọng số của parts().

	{"total": {"sales", "returns", "net", "qty", "cartons"},
	 "rows":  {khoá: {cùng năm số, + với by="customer": "customer_name", "linked"; với by="item": "item_code",
	                  "item_name", "kind", "linked", "placeholder"; với by="group": "linked"}},
	 "used": cửa sổ chạm ít nhất một tháng số cũ, "q": "exact" | "conv" | "est" (tháng tệ nhất),
	 "est": [{"month", "days", "of"}] — các tháng ước tính theo tỷ lệ ngày; thêm "tet_day" khi tháng đó chia theo mùng 1
	         Tết (§3.3): trọng số bán ra là min(days, tet_day) / tet_day, không phải days / of}

	by: None (chỉ total; rows = {}) | "channel" (npp / mt / dulich / showroom / khac theo channel_mode) | "customer"
	(khoá khách, xem dims()) | "item" (khoá mã) | "kind" (tet / traditional / other) | "group" (tên nhóm hàng đang
	dùng, xem _nhom_hang) | "province" | "period" ("YYYY-MM"). kind: None | "tet" | "traditional" | "other" — chỉ tính
	mã thuộc loại đó. channels: None = mọi kênh, một chuỗi hay một tập kênh — lọc theo kênh của channel_mode: "old" (kênh
	của nhóm khách cũ — số tổng theo kênh) hoặc "current" (khách đã nối theo nhóm HIỆN TẠI của Customer — bảng theo từng
	khách). tet: quy ước tháng Tết của §3.3 (mặc định bật khi kind == "tet"). khach: chỉ các Customer đang dùng này
	(_khach_loc; None = mọi khách cũ, kể cả chưa nối). nhom_tet: tập tên các Item Group được tính là hàng Tết của mã ĐÃ NỐI,
	thay cho MỘT nhóm của BC Settings — app khác có quy ước rộng hơn thì truyền vào để hai vế cùng một cách tính; mã chưa nối
	vẫn theo loại của nhóm hàng cũ. None = theo BC Settings.

	MỘT câu SELECT gom theo period và các cột Link cần; trọng số nhân bằng Python trên số đúng (Fraction), làm tròn MỘT
	lần ở cuối: tiền tròn đồng (nửa xa số 0), hộp / thùng 3 chữ số thập phân. "total" làm tròn từ tổng CHƯA tròn nên có
	thể lệch tổng các dòng đã tròn vài đồng — báo cáo lấy số tổng từ "total", không cộng lại "rows". Dòng mà cả bốn số
	đều bằng 0 sau trọng số bị bỏ. Chưa có số cũ / b < a / cửa sổ ngoài các tháng số cũ → total 0, rows {}, used False,
	q "exact", est [] (không ném lỗi)."""
	a, b = _ngay(a), _ngay(b)
	_kiem(by, _BY, "by")
	_kiem(kind, (None, *KINDS), "kind")
	_kiem(channel_mode, _MODES, "channel_mode")
	kenh, khach = _kenh_loc(channels), _khach_loc(khach)
	tet = (kind == "tet") if tet is None else bool(tet)
	ra = {"total": _khong(), "rows": {}, "used": False, "q": "exact", "est": []}
	h = _nguon()
	ps = _phan(a, b, tet, h)
	if not ps:
		return ra
	ra["used"] = True
	ra["q"] = max((p["q"] for p in ps), key=lambda q: _Q[q])
	ra["est"] = [{"month": p["month"], "days": p["days"], "of": p["of"], **({"tet_day": p["tet_day"]} if p["tet_day"] else {})}
		for p in ps if p["q"] == "est"]
	w = {p["month"]: (p["w_sales"], p["w_returns"], p["w_qty"]) for p in ps}
	tong, nhom, nhan = {}, {}, {}
	with localcontext() as ctx:
		ctx.prec = 60  # cộng Decimal không bao giờ làm tròn
		for m, k, info, v in _quet(h, [(None, ps[0]["month"], ps[-1]["month"])], by, kind, kenh, channel_mode, khach,
				nhom_tet):
			wt = w[m]
			_cong(tong, wt, v)
			if by is not None:
				_cong(nhom.setdefault(k, {}), wt, v)
				if info is not None and k not in nhan:
					nhan[k] = info
	ra["total"] = _so_cong_bo(*_nhan_trong_so(tong))
	for k, acc in nhom.items():
		so = _nhan_trong_so(acc)
		if not any(so):
			continue
		row = _so_cong_bo(*so)
		info = nhan.get(k)
		if by == "customer":
			row["customer_name"], row["linked"] = info["customer_name"], info["linked"]
		elif by == "item":
			row.update(item_code=info["item_code"], item_name=info["item_name"], kind=info["kind"],
				linked=info["linked"], placeholder=info["placeholder"])
		elif by == "group":
			row["linked"] = info["linked"]
		ra["rows"][k] = row
	return ra


def _nhan_trong_so(acc: dict) -> tuple:
	"""{(w_sales, w_returns, w_qty): [bán ra, trả về, hộp, thùng] Decimal} → bốn tổng Fraction đã nhân trọng số."""
	s = r = q = c = Fraction(0)
	for (ws, wr, wq), x in acc.items():
		s += ws * Fraction(x[0])
		r += wr * Fraction(x[1])
		q += wq * Fraction(x[2])
		c += wq * Fraction(x[3])
	return s, r, q, c


# ─── series / late / early (§5.2) ────────────────────────────────────────────
def series(by=None, kind=None, channels=None, channel_mode: str = "old", group: str = "month", tu=None, den=None,
		khach=None, nhom_tet=None) -> dict:
	"""Số cũ CẢ THÁNG, KHÔNG trọng số, mọi tháng từ tháng đầu được dùng đến hết tháng mốc (tab Lịch sử bán hàng):

	{(kỳ, khoá): {"sales", "returns", "net", "qty", "cartons"}} — kỳ = "YYYY-MM" (group="month") hoặc năm TC kiểu int
	(group="fy", tháng đầu năm TC theo BC Settings, như fy_of); khoá như window() (None khi by=None). by: None |
	"channel" | "customer" | "item" | "kind" | "province"; kind / channels / channel_mode / khach / nhom_tet như window(). Gắn
	tên cho khoá khách / mã: labels(by). Cặp mà cả bốn số đều 0 bị bỏ. Chưa có số cũ → {}. tu / den ("YYYY-MM", tính cả hai đầu):
	chỉ các tháng đó (None = từ tháng đầu / đến tháng mốc); den < tu → {}.

	group="month": MỘT câu gom theo period + cột Link cần. group="fy": MỖI năm TC một câu (period trong năm đó), gom
	CHỈ theo cột Link — bảng theo khách cả lịch sử không phải gom tháng × khách (hàng chục nghìn nhóm, MariaDB phải
	đẩy bảng tạm xuống đĩa). Với by="customer" / "item" trên cả lịch sử nên dùng group="fy"."""
	_kiem(by, _BY_SERIES, "by")
	_kiem(kind, (None, *KINDS), "kind")
	_kiem(channel_mode, _MODES, "channel_mode")
	_kiem(group, _GROUPS, "group")
	kenh, khach = _kenh_loc(channels), _khach_loc(khach)
	_kiem_thang(tu, "tu")
	_kiem_thang(den, "den")
	h = _nguon()
	if h is None:
		return {}
	dau, het = max(h["first"], tu or ""), min(h["cutover"], den or h["cutover"])
	if dau > het:
		return {}
	if group == "fy":  # mỗi năm TC một câu, không gom theo period: số nhóm = số khách / mã của năm đó, không × 12
		bat_dau, khoang, m = fy_start_month(), [], dau
		while m <= het:
			fy = fy_of(m, bat_dau)
			cuoi = min(month_of(fy_bounds(fy, bat_dau)[1]), het)
			khoang.append((fy, m, cuoi))
			m = add_month(cuoi, 1)
	else:
		khoang = [(None, dau, het)]
	acc = {}
	with localcontext() as ctx:
		ctx.prec = 60
		for ky, k, _info, v in _quet(h, khoang, by, kind, kenh, channel_mode, khach, nhom_tet):
			_cong(acc, (ky, k), v)
	ra = {}
	for pk, x in acc.items():
		so = tuple(Fraction(y) for y in x)
		if any(so):
			ra[pk] = _so_cong_bo(*so)
	return ra


def moc_khach() -> dict:
	"""{Customer đang dùng: {"dau", "cuoi"}} — tháng "YYYY-MM" đầu / cuối khách đó có MUA (một dòng bán ra dương) trong khoảng
	số cũ được dùng. Chỉ khách cũ đã nối; nhiều khách cũ nối cùng một Customer → gộp. Khách chỉ có dòng trả về, hay chỉ có số
	lẻ trước tháng hệ thống cũ bán đều (early) → không có mặt. Chưa có số cũ → {}. MỘT câu gom theo khách + bảng chiều."""
	h = _nguon()
	if h is None or h["first"] > h["cutover"]:
		return {}
	kh, ra = _khach(), {}
	for ten, a, b in frappe.db.sql(f"""SELECT customer, MIN(period), MAX(period) FROM `tab{FACT}` USE INDEX FOR GROUP BY ()
			WHERE period BETWEEN %(a)s AND %(b)s AND sales > 0 GROUP BY customer""",
			{"a": month_start(h["first"]), "b": month_end(h["cutover"])}):
		song = (kh.get(ten) or {}).get("customer")
		if not song:
			continue
		a, b = month_of(a), month_of(b)
		x = ra.setdefault(song, {"dau": a, "cuoi": b})
		x["dau"], x["cuoi"] = min(x["dau"], a), max(x["cuoi"], b)
	return ra


def late(channels=None) -> dict | None:
	"""Số cũ SAU tháng mốc (đuôi của hệ thống cũ — không cộng vào số nào, chỉ ghi chú "sau mốc"):
	{"first", "last" ("YYYY-MM": tháng đầu / cuối có dòng), "sales", "returns", "net"} hoặc None (không có đuôi,
	chưa có số cũ). channels: lọc theo kênh của nhóm khách CŨ như window(channel_mode="old")."""
	kenh = _kenh_loc(channels)
	h = _nguon()
	return None if h is None else _phan_bo(h, add_month(h["cutover"], 1), "9999-12", kenh)


def early(channels=None) -> dict | None:
	"""Số lẻ TRƯỚC tháng đầu số cũ được dùng (_nguon()["first"]: hệ thống cũ chưa bán đều — thường là dòng ghi sai ngày):
	không cộng vào số nào, chỉ để ghi chú. Cùng dạng, cùng cách lọc kênh với late(); None khi không có, chưa có số cũ."""
	kenh = _kenh_loc(channels)
	h = _nguon()
	if h is None or h["co_dong"] >= h["first"]:
		return None
	return _phan_bo(h, h["co_dong"], add_month(h["first"], -1), kenh)


def _phan_bo(h: dict, dau: str, cuoi: str, kenh) -> dict | None:
	"""Tổng số cũ của các tháng [dau, cuoi] KHÔNG dùng trong báo cáo (late / early); không có dòng nào → None."""
	tong, thang = [Decimal(0)] * 4, []
	with localcontext() as ctx:
		ctx.prec = 60
		for m, _k, _info, v in _quet(h, [(None, dau, cuoi)], None, None, kenh, "old"):
			thang.append(m)
			tong = [x + y for x, y in zip(tong, v)]
	if not thang:
		return None
	s, r = Fraction(tong[0]), Fraction(tong[1])
	return {"first": min(thang), "last": max(thang), "sales": _tron(s), "returns": _tron(r), "net": _tron(s - r)}


# ─── Cặp "đủ tháng" (§3.4) ───────────────────────────────────────────────────
def closed(a, b, pa, cap=None) -> dict | None:
	"""Cặp so sánh trên các tháng ĐÃ TRỌN khi kỳ so là số ước tính (§3.4) — chỉ tính ngày, không đọc DB.

	c = ngày cuối của tháng liền trước tháng của b. Kỳ này = [a, c]; kỳ so = [pa, ref_to] với ref_to = min(ngày cuối
	của tháng (tháng của c − 12), cap) — cap là chặn trên báo cáo vốn áp cho kỳ so (bảng Tết: mùng 1 Tết năm trước).
	→ {"to": c, "ref_to": date, "label": "hết T11", "months": số tháng trọn trong [a, c]} hoặc None khi [a, c] không
	chứa trọn tháng nào (c < a, hay chỉ có phần cuối của tháng đầu) hoặc ref_to < pa. Báo cáo vẫn phải kiểm cả hai
	phía của cặp là exact / conv (window()["q"]) trước khi đưa ra."""
	a, b, pa = _ngay(a), _ngay(b), _ngay(pa)
	c = month_end(add_month(month_of(b), -1))
	if c < a:
		return None
	dau = month_of(a) if a.day == 1 else add_month(month_of(a), 1)
	cuoi = month_of(c)
	so_thang = (int(cuoi[:4]) * 12 + int(cuoi[5:7])) - (int(dau[:4]) * 12 + int(dau[5:7])) + 1
	if so_thang < 1:
		return None
	ref = month_end(add_month(cuoi, -12))
	if cap is not None:
		ref = min(ref, _ngay(cap))
	if ref < pa:
		return None
	return {"to": c, "ref_to": ref, "label": f"hết T{c.month}", "months": so_thang}

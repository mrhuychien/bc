# -*- coding: utf-8 -*-
"""bc.ai.registry — hợp đồng lõi của Trợ lý AI: tín hiệu (Signal), quy tắc (@rule), detector (@detector), đường dẫn
(path) vào gói số, placeholder, nhóm gọi mô hình, KPI.

Gói số (pack) = {mảng: {tên: payload của đúng một method bc.api.*}} (bc.ai.collect) + pack["he-thong"][tên] /
pack["tro-ly"][tên] do detector (theo mảng khai ở @detector) đổ vào. Path là ĐỊA CHỈ DUY NHẤT của mọi con số: "cong-no.receivables.kpis.overdue_pct",
"cong-no.receivables.top_overdue[0].overdue". Khoá cấp 1 = mảng → suy ra nhận định dùng số của mảng nào (ẩn mảng thì
ẩn nhận định).

Quy tắc = hàm THUẦN trên pack (không SQL, không frappe.db), trả list[Signal]. Lời quy tắc viết bằng placeholder
`{{path|kiểu}}` (kiểu: tien | so | pct | ngay | chu) — máy chủ thay bằng số thật (bc.ai.render). Số do quy tắc tự tính
(đếm, tổng) khai trong `tinh` của tín hiệu và viết `{{@tên|kiểu}}`; bộ chạy ghi chúng vào pack ở
`<mảng>._ai.<khoá tín hiệu>.<tên>` nên vẫn là một path như mọi số khác (mô hình cũng trích được).

Khối nguồn của quy tắc (`sources`) thiếu / `_error` / `available: False` → quy tắc "không chạy được": KHÔNG sinh và
KHÔNG đóng tín hiệu cũ (khác với "chạy, không còn tín hiệu" → đóng).
"""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from decimal import Decimal

import frappe

from bc.api._common import SECTIONS

HE_THONG = "he-thong"            # "mảng" của detector hệ thống — không nằm trong SECTIONS, chỉ quản trị thấy
TRO_LY = "tro-ly"                # mảng của detector kiểm soát (P2, đặc tả §4.3) — nằm trong SECTIONS, ẩn được
KIEM_SOAT = "kiem-soat"          # nhóm gọi mô hình / nhóm lọc của tín hiệu mảng tro-ly
AUDIENCES = ("lanh-dao", "quan-tri")
SEVERITIES = ("do", "vang")       # đỏ nặng hơn vàng
KINDS = ("tien", "so", "pct", "ngay", "chu")

# Nhóm gọi mô hình (mỗi nhóm một lượt) — cũng là nhóm lọc trên màn #/tro-ly. Thứ tự = thứ tự hiện.
GROUPS = {
	"kinh-doanh": {"label": "Kinh doanh", "sections": ("tong-quan", "ngay", "thang", "tet", "tinh-thanh", "san-pham"),
		"audience": "lanh-dao"},
	"kho-sx": {"label": "Kho & SX", "sections": ("san-xuat", "sx-tet", "ton-kho", "han-dung", "kiem-ke",
		"nhap-tp"),
		"audience": "lanh-dao"},
	"van-chuyen": {"label": "Vận chuyển", "sections": ("van-chuyen",), "audience": "lanh-dao"},
	"tai-chinh": {"label": "Công nợ", "sections": ("cong-no", "phai-tra"), "audience": "lanh-dao"},
	"nhan-su": {"label": "Nhân sự", "sections": ("nhan-su",), "audience": "lanh-dao"},
	"attp": {"label": "ATTP", "sections": ("attp",), "audience": "lanh-dao"},
	KIEM_SOAT: {"label": "Kiểm soát", "sections": (TRO_LY,), "audience": "lanh-dao"},
	HE_THONG: {"label": "Hệ thống", "sections": (HE_THONG,), "audience": "quan-tri"},
}

# Nhãn mảng — PHẢI khớp lib/nav.js (bộ thử so); dùng cho "Xem ở màn {nhãn}".
SECTION_LABELS = {
	"thoi-gian-thuc": "Thời gian thực", "hoat-dong": "Hoạt động nhân viên", "tro-ly": "Trợ lý AI", "tong-quan": "Tổng quan",
	"ngay": "Theo ngày", "thang": "Theo tháng", "tet": "Hàng Tết", "tinh-thanh": "Tỉnh thành", "san-pham": "Sản phẩm",
	"lich-su": "Lịch sử bán hàng",
	"san-xuat": "Báo cáo sản xuất", "sx-tet": "SX Hàng Tết", "ton-kho": "Tồn kho", "han-dung": "Hạn dùng & tồn âm",
	"kiem-ke": "Kiểm kê & điều chỉnh", "nhap-tp": "Nhập TP & giá vốn", "van-chuyen": "Giao hàng & xe",
	"cong-no": "Phải thu", "phai-tra": "Phải trả & quỹ", "dong-tien": "Dòng tiền", "bao-cao-tai-chinh": "Báo cáo tài chính",
	"nhan-su": "Nhân sự & lương",
	"attp": "An toàn thực phẩm", HE_THONG: "Hệ thống",
}

# Module chứa @rule / @detector — load() import để đăng ký.
_MODULES = ("bc.ai.rules.kd", "bc.ai.rules.kho", "bc.ai.rules.cn", "bc.ai.rules.vc", "bc.ai.rules.ns",
	"bc.ai.rules.attp", "bc.ai.rules.ks", "bc.ai.detectors.he_thong", "bc.ai.detectors.chung_tu",
	"bc.ai.detectors.gia", "bc.ai.detectors.kpi")


def group_of(section: str) -> str | None:
	"""Nhóm chứa mảng (None nếu mảng không thuộc nhóm nào, vd thoi-gian-thuc)."""
	return next((g for g, d in GROUPS.items() if section in d["sections"]), None)


# ─── Path ────────────────────────────────────────────────────────────────────
class PathError(KeyError):
	"""Path không phân giải được trên pack."""


_SEG = re.compile(r"^([^\[\]]+)((?:\[\d+\])*)$")
_IDX = re.compile(r"\[(\d+)\]")
_MISSING = object()


def split_path(path: str) -> list:
	"""'a.b[0].c' → ['a', 'b', 0, 'c']. Sai cú pháp → PathError. Khoá không được chứa . [ ] { } |"""
	out: list = []
	for seg in str(path).strip().split("."):
		m = _SEG.match(seg)
		if not m:
			raise PathError(path)
		out.append(m.group(1))
		out += [int(i) for i in _IDX.findall(m.group(2))]
	return out


def resolve(pack, path: str, default=_MISSING):
	"""Giá trị tại path. Thiếu → default nếu có, không thì PathError."""
	try:
		cur = pack
		for p in split_path(path):
			if isinstance(p, int):
				if not isinstance(cur, (list, tuple)) or p >= len(cur):
					raise PathError(path)
				cur = cur[p]
			else:
				if not isinstance(cur, dict) or p not in cur:
					raise PathError(path)
				cur = cur[p]
		return cur
	except PathError:
		if default is _MISSING:
			raise
		return default


def has(pack, path: str) -> bool:
	"""Path có trên pack (giá trị None vẫn tính là có)."""
	try:
		resolve(pack, path)
		return True
	except PathError:
		return False


def section_of(path: str) -> str:
	"""Mảng (khoá cấp 1) của path."""
	return str(path).split(".", 1)[0].strip()


def strip_index(path: str) -> str:
	"""Bỏ chỉ số mảng: 'a.b[0].c' → 'a.b.c' (khoá của nhận định tự do của AI)."""
	return _IDX.sub("", str(path))


# ─── Placeholder ─────────────────────────────────────────────────────────────
PLACEHOLDER = re.compile(r"\{\{\s*([^{}|]+?)\s*\|\s*([a-z]+)\s*\}\}")


def ph(path: str, kind: str) -> str:
	"""Placeholder '{{path|kiểu}}'."""
	if kind not in KINDS:
		raise ValueError(f"kiểu placeholder không hợp lệ: {kind}")
	return "{{" + f"{path}|{kind}" + "}}"


def placeholders(text: str) -> list:
	"""[(path, kiểu)] theo thứ tự xuất hiện (kiểu chưa được kiểm ở đây)."""
	return [(m.group(1).strip(), m.group(2)) for m in PLACEHOLDER.finditer(text or "")]


# ─── Tín hiệu, quy tắc ───────────────────────────────────────────────────────
@dataclass
class Signal:
	key: str            # ổn định: "<rule>" hoặc "<rule>:<đối tượng>"
	rule: str
	section: str        # mảng chính (một mã trong SECTIONS, hoặc "he-thong")
	audience: str       # "lanh-dao" | "quan-tri"
	severity: str       # "do" | "vang"
	title: str          # lời quy tắc, có placeholder
	detail: str = ""    # (tuỳ chọn) một câu nói rõ thêm — thân thẻ khi không có lời AI
	paths: list = field(default_factory=list)       # mọi path quy tắc đã dùng (bộ chạy tự thêm path trong lời)
	documents: list = field(default_factory=list)   # [{"doctype", "name"}] ≤ 20 — chỉ trả cho quản trị
	route: str = ""
	tinh: dict = field(default_factory=dict)        # số quy tắc tự tính: {tên: giá trị} → {{@tên|kiểu}}


@dataclass
class RuleDef:
	key: str
	fn: object
	section: str
	sources: tuple
	audience: str = "lanh-dao"
	vang: float | None = None
	do: float | None = None
	unit: str = ""
	label: str = ""
	lower: bool = False     # True: càng THẤP càng xấu (vd tỷ lệ giao lần đầu)
	route: str = ""


@dataclass
class DetectorDef:
	name: str
	fn: object          # hàm(ctx) → dict
	section: str        # mảng của pack nhận kết quả: HE_THONG hoặc TRO_LY


RULES: dict = {}        # key → RuleDef (thứ tự đăng ký)
DETECTORS: dict = {}    # tên → DetectorDef (thứ tự đăng ký); tên duy nhất trên MỌI mảng


class NotRunnable(Exception):
	"""Quy tắc tự báo không chạy được (thiếu số ngoài `sources`) — tín hiệu cũ giữ nguyên."""


def rule(key: str, *, section: str, sources, vang=None, do=None, unit: str = "", label: str = "",
		audience: str = "lanh-dao", lower: bool = False, route: str | None = None):
	"""Đăng ký quy tắc. `sources`: path các khối nguồn trong pack (vd "cong-no.receivables", "van-chuyen.overview.giao")
	— một khối thiếu / `_error` / `available: False` thì quy tắc không chạy. `vang` / `do`: ngưỡng mặc định (BC Settings
	.ai_rules ghi đè). `route` mặc định "#/<mảng>" (he-thong: không có)."""
	if section not in SECTIONS and section != HE_THONG:
		raise ValueError(f"bc.ai: mảng không tồn tại: {section}")
	if audience not in AUDIENCES:
		raise ValueError(f"bc.ai: audience không hợp lệ: {audience}")
	if isinstance(sources, str):
		sources = (sources,)

	def deco(fn):
		if key in RULES and RULES[key].fn.__module__ != fn.__module__:
			raise ValueError(f"bc.ai: trùng mã quy tắc {key}")
		RULES[key] = RuleDef(key=key, fn=fn, section=section, sources=tuple(sources), audience=audience, vang=vang,
			do=do, unit=unit, label=label or key, lower=lower,
			route=("" if section == HE_THONG else f"#/{section}") if route is None else route)
		return fn
	return deco


def detector(name: str, section: str = HE_THONG):
	"""Đăng ký detector: hàm(ctx) → dict, ctx = {"now": datetime, "today": date, "pack": gói số đã dựng tới lúc đó
	(None với detector he-thong; CHỈ ĐỌC — không sửa)}. Kết quả vào pack[section][name]. section: HE_THONG (mặc định,
	chỉ quản trị thấy) hoặc một mã trong SECTIONS (P2: "tro-ly"). SQL chỉ SELECT; mốc thời gian lấy từ ctx (không
	NOW() / CURDATE()). Tên trùng ở module khác → ValueError."""
	if section not in SECTIONS and section != HE_THONG:
		raise ValueError(f"bc.ai: mảng không tồn tại: {section}")

	def deco(fn):
		cu = DETECTORS.get(name)
		if cu is not None and cu.fn.__module__ != fn.__module__:
			raise ValueError(f"bc.ai: trùng tên detector {name}")
		DETECTORS[name] = DetectorDef(name=name, fn=fn, section=section)
		return fn
	return deco


class Cfg:
	"""Cấu hình đã phân giải của một quy tắc (mặc định + ghi đè từ BC Settings.ai_rules) + tiện ích dựng tín hiệu."""

	def __init__(self, rd: RuleDef, override: dict | None = None):
		o = override or {}
		self.rd = rd
		self.key, self.section, self.audience, self.route = rd.key, rd.section, rd.audience, rd.route
		self.unit, self.label, self.lower = rd.unit, rd.label, rd.lower
		self.disabled = bool(o.get("disabled"))
		self.giu: set = set()        # khoá tín hiệu GIỮ NGUYÊN lượt này (keep) — run_rules gom vào RuleRun.keep
		self.vang = o.get("vang") if o.get("vang") else rd.vang     # 0 / trống = dùng mặc định
		self.do = o.get("do") if o.get("do") else rd.do

	def _vuot(self, value, nguong, bang: bool) -> bool:
		if nguong is None or value is None:
			return False
		if self.lower:
			return value <= nguong if bang else value < nguong
		return value >= nguong if bang else value > nguong

	def muc(self, value, bang: bool = False) -> str | None:
		"""Mức của `value` theo ngưỡng: 'do' | 'vang' | None. Mặc định so NGẶT (> ; lower: <); bang=True: ≥ (≤)."""
		if self._vuot(value, self.do, bang):
			return "do"
		if self._vuot(value, self.vang, bang):
			return "vang"
		return None

	def keep(self, obj: str | None = None) -> None:
		"""Báo tín hiệu `<rule>:<obj>` (obj trống: `<rule>`) KHÔNG đánh giá được lượt này (số nguồn của riêng nó hỏng /
		thiếu) → tín hiệu cũ của khoá đó giữ nguyên (không đóng, không cập nhật) dù quy tắc vẫn chạy cho khoá khác."""
		self.giu.add(self.key if obj in (None, "") else f"{self.key}:{obj}")

	def signal(self, severity: str, title: str, *, detail: str = "", paths=(), tinh: dict | None = None,
			obj: str | None = None, documents=(), route: str | None = None, section: str | None = None) -> Signal:
		"""Tín hiệu của quy tắc này. `obj`: đối tượng (→ key '<rule>:<obj>') khi một quy tắc sinh nhiều tín hiệu.
		`section`: mảng của RIÊNG tín hiệu này khi khác mảng của quy tắc (kpi.lech_chuan: mảng của KPI) — mọi thứ phía
		sau theo mảng của TÍN HIỆU: path số tự tính `<section>._ai.<slug>.<tên>`, nhóm gọi mô hình / nhóm lọc, lọc mảng
		ẩn, route mặc định "#/<section>" (he-thong: ""). Mảng phải thuộc SECTIONS hoặc là he-thong (sai → ValueError)."""
		if section in (None, "", self.section):
			sec, rt = self.section, self.route
		else:
			if section not in SECTIONS and section != HE_THONG:
				raise ValueError(f"bc.ai: mảng không tồn tại: {section}")
			sec, rt = section, ("" if section == HE_THONG else f"#/{section}")
		return Signal(key=self.key if obj in (None, "") else f"{self.key}:{obj}", rule=self.key, section=sec,
			audience=self.audience, severity=severity, title=title, detail=detail, paths=list(paths),
			documents=list(documents)[:20], route=rt if route is None else route, tinh=dict(tinh or {}))


def load() -> None:
	"""Import mọi module quy tắc / detector (đăng ký vào RULES / DETECTORS). Gọi lại nhiều lần được."""
	for m in _MODULES:
		importlib.import_module(m)


def overrides_from_settings() -> dict:
	"""{rule_key: {"disabled": bool, "vang": float|None, "do": float|None}} từ BC Settings.ai_rules (dòng sau thắng)."""
	from bc.api._common import get_settings
	out: dict = {}
	for r in (get_settings().get("ai_rules") or []):
		k = (r.get("rule_key") or "").strip()
		if k:
			out[k] = {"disabled": bool(frappe.utils.cint(r.get("disabled"))),
				"vang": frappe.utils.flt(r.get("threshold")) or None, "do": frappe.utils.flt(r.get("threshold_red")) or None}
	return out


def source_ok(pack, source: str) -> bool:
	"""Khối nguồn dùng được: có trong pack, không `_error`, không `available: False` — kể cả ở MỌI khối cha."""
	cur = pack
	try:
		for p in split_path(source):
			cur = cur[p]
			if isinstance(cur, dict) and (cur.get("_error") or cur.get("available") is False):
				return False
	except (KeyError, IndexError, TypeError):
		return False
	return cur is not None


def slug(key: str) -> str:
	return re.sub(r"[^A-Za-z0-9_]", "_", key)


def tinh_path(sig: Signal, name: str) -> str:
	"""Path của số quy tắc tự tính."""
	return f"{sig.section}._ai.{slug(sig.key)}.{name}"


_AT = re.compile(r"\{\{\s*@([A-Za-z0-9_]+)\s*\|")


def _expand(sig: Signal, text: str) -> str:
	return _AT.sub(lambda m: "{{" + tinh_path(sig, m.group(1)) + "|", text or "")


@dataclass
class RuleRun:
	signals: list = field(default_factory=list)
	ran: set = field(default_factory=set)            # quy tắc đã chạy (kể cả đang tắt) → tín hiệu không còn thì đóng
	not_run: dict = field(default_factory=dict)      # {rule: lý do} → tín hiệu cũ giữ nguyên
	keep: set = field(default_factory=set)           # khoá tín hiệu của quy tắc ĐÃ chạy nhưng không đánh giá được (Cfg.keep)
	disabled: set = field(default_factory=set)


def run_rules(pack: dict, overrides: dict | None = None, only=None) -> RuleRun:
	"""Chạy mọi quy tắc trên pack (pack được GHI THÊM các khối `_ai` chứa số quy tắc tự tính).

	Trả RuleRun. Tín hiệu trả về đã: đúng key / rule / mảng / audience, placeholder `@tên` đã mở thành path đầy đủ,
	`paths` gồm mọi path trong lời, mọi path phân giải được trên pack. Quy tắc ném lỗi / sinh tín hiệu sai (key lạ,
	path không có) → coi là không chạy được (ghi Error Log), không làm hỏng quy tắc khác."""
	load()
	overrides = overrides or {}
	out = RuleRun()
	for key, rd in RULES.items():
		if only is not None and key not in only:
			continue
		cfg = Cfg(rd, overrides.get(key))
		if cfg.disabled:
			out.disabled.add(key)
			out.ran.add(key)
			continue
		bad = next((s for s in rd.sources if not source_ok(pack, s)), None)
		if bad:
			out.not_run[key] = f"nguon:{bad}"
			continue
		try:
			sigs = list(rd.fn(pack, cfg) or [])
			done = [_finish(pack, rd, s) for s in sigs]
			if len({s.key for s in done}) != len(done):
				raise ValueError(f"trùng khoá tín hiệu trong {key}")
		except NotRunnable as e:
			out.not_run[key] = f"khong-chay:{e}"
			continue
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"bc.ai quy tắc {key}")
			out.not_run[key] = "loi"
			continue
		out.signals += done
		out.ran.add(key)
		out.keep |= cfg.giu - {s.key for s in done}
	return out


def _finish(pack: dict, rd: RuleDef, s: Signal) -> Signal:
	if not isinstance(s, Signal):
		raise TypeError(f"{rd.key}: quy tắc phải trả Signal")
	if s.key != rd.key and not s.key.startswith(rd.key + ":"):
		raise ValueError(f"{rd.key}: khoá tín hiệu lạ {s.key}")
	if s.severity not in SEVERITIES:
		raise ValueError(f"{rd.key}: mức không hợp lệ {s.severity}")
	if s.section not in SECTIONS and s.section != HE_THONG:   # mảng riêng của tín hiệu (Cfg.signal(section=…))
		raise ValueError(f"{rd.key}: mảng lạ {s.section}")
	s.rule, s.audience = rd.key, rd.audience
	if s.tinh:
		if not isinstance(pack.get(s.section), dict):
			pack[s.section] = {}
		pack[s.section].setdefault("_ai", {})[slug(s.key)] = dict(s.tinh)
	s.title, s.detail = _expand(s, s.title), _expand(s, s.detail)
	paths = list(dict.fromkeys([*s.paths, *(p for p, _ in placeholders(s.title + " " + s.detail))]))
	for p, k in placeholders(s.title + " " + s.detail):
		if k not in KINDS:
			raise ValueError(f"{rd.key}: kiểu placeholder lạ {k}")
	for p in paths:
		resolve(pack, p)  # PathError → quy tắc không chạy được (lời sẽ không dựng được)
	s.paths = paths
	return s


def run_detectors(now, section: str = HE_THONG, pack: dict | None = None) -> dict:
	"""{tên: kết quả} của mọi detector thuộc `section` (lỗi / không trả dict → {"_error": True}, ghi Error Log) — nơi
	gọi đặt vào pack[section]. ctx = {"now", "today", "pack"}: pack = gói số đã dựng tới lúc gọi (detector chỉ đọc)."""
	load()
	ctx = {"now": now, "today": frappe.utils.getdate(now), "pack": pack}
	out = {}
	for name, d in DETECTORS.items():
		if d.section != section:
			continue
		try:
			res = d.fn(ctx)
			out[name] = res if isinstance(res, dict) else {"_error": True}
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"bc.ai detector {name}")
			frappe.clear_last_message()
			out[name] = {"_error": True}
	return out


# ─── Kiểu của từng con số (chặn mô hình dùng sai kiểu: số đếm viết thành %, tiền viết thành số đếm) ──────────────
SO_KIEU = ("tien", "so", "pct")

# (mảng, tên) có trong gói số cho quy tắc đọc nhưng KHÔNG gửi mô hình (kỳ trước — mô hình dễ kể như số kỳ này).
NO_SEND: frozenset = frozenset({("van-chuyen", "overview_truoc"),
	(TRO_LY, "kpi")})    # lịch sử KPI 28 ngày của detector kpi: số của MỌI mảng (không lọc được theo mảng ẩn)


def kind_map(signals=()) -> dict:
	"""{path đã bỏ chỉ số mảng: kiểu số đúng} — từ KPIS và mọi chỗ giữ trong lời quy tắc của `signals` (lời quy tắc do
	người viết, đã đối chiếu đơn vị với code). Một path bị hai nguồn khai hai kiểu khác nhau → bỏ (không đoán).
	bc.ai.render dùng để loại lời mô hình viết sai kiểu; path không có ở đây thì render xét theo tên khoá."""
	out, xung_dot = {}, set()

	def them(path, kind):
		if kind not in SO_KIEU:
			return
		p = strip_index(path)
		if out.setdefault(p, kind) != kind:
			xung_dot.add(p)

	for path, kind, _label in KPIS:
		them(path, kind)
	for s in signals:
		for text in (getattr(s, "title", ""), getattr(s, "detail", "")):
			for path, kind in placeholders(text or ""):
				them(path, kind)
	for p in xung_dot:
		out.pop(p, None)
	return out


# ─── KPI (ảnh chụp mỗi ngày vào BC AI Run.kpis — nền cho phát hiện lệch chuẩn / bản tin tuần ở P2) ─────────────
# Mỗi mục: (path, kiểu, nhãn). Chỉ path có thật trên payload (docs/ai-rules-audit.md); thiếu thì bỏ qua lúc chụp.
KPIS: list = [
	("tong-quan.summary.rows[0].sales", "tien", "Doanh số bán ra từ đầu năm tài chính"),
	("tong-quan.summary.rows[0].returns", "tien", "Hàng trả về từ đầu năm tài chính"),
	("tong-quan.summary.rows[0].net", "tien", "Thực bán từ đầu năm tài chính"),
	("tong-quan.summary.rows[0].return_rate", "pct", "Tỷ lệ trả hàng"),
	("tong-quan.summary.meta.growth.sales", "pct", "Tăng trưởng doanh số so cùng kỳ"),
	("tong-quan.summary.meta.growth.net", "pct", "Tăng trưởng thực bán so cùng kỳ"),
	("tong-quan.channels.rows[0].sales", "tien", "Doanh số kênh NPP từ đầu năm tài chính"),
	("tong-quan.channels.rows[1].sales", "tien", "Doanh số kênh MT từ đầu năm tài chính"),
	("tinh-thanh.provinces.rows[0].pct", "pct", "Tỷ trọng doanh số của tỉnh đứng đầu"),
	("ton-kho.overview.value.totals.value", "tien", "Tổng giá trị tồn kho"),
	("ton-kho.overview.value.totals.value_sellable", "tien", "Tồn ở kho bán được"),
	("ton-kho.overview.value.totals.value_unsellable", "tien", "Tồn ở kho trả về & cách ly"),
	("ton-kho.overview.value.tp.value", "tien", "Tồn thành phẩm"),
	("ton-kho.overview.doi.traditional.days", "so", "Số ngày tồn hàng truyền thống"),
	("ton-kho.overview.slow.total.slow_pct", "pct", "Tỷ lệ hàng chậm luân chuyển"),
	("ton-kho.overview.slow.total.dead_pct", "pct", "Tỷ lệ tồn chết"),
	("ton-kho.overview.tet_stock.value", "tien", "Tồn hàng Tết"),
	("han-dung.overview.khong_ban.het_han.value", "tien", "Thành phẩm đã hết hạn"),
	("han-dung.overview.han.can_date.value", "tien", "Hàng cận date"),
	("han-dung.overview.han.can_date.pct", "pct", "Tỷ lệ cận date / thành phẩm"),
	("han-dung.overview.khong_ban.tong", "tien", "Tồn không bán được"),
	("han-dung.overview.am.value_abs", "tien", "Giá trị tồn âm"),
	("han-dung.overview.am.items", "so", "Số mã tồn âm"),
	("han-dung.overview.khong_ban.thu_hoi.value", "tien", "Lô đang thu hồi"),
	("kiem-ke.overview.ira.ty_le", "pct", "Độ chính xác tồn"),
	("kiem-ke.overview.kho.tong.chua_kiem", "so", "Kho chưa kiểm kê lần nào"),
	("kiem-ke.overview.kho.tong.qua_30", "so", "Kho quá 30 ngày chưa kiểm"),
	("kiem-ke.overview.kho.tong.qua_90", "so", "Kho quá 90 ngày chưa kiểm"),
	("kiem-ke.overview.tong.gia_tri", "tien", "Tổng điều chỉnh kho trong tháng"),
	("kiem-ke.overview.xuat_khac.gia_tri", "tien", "Xuất khác trong tháng"),
	("kiem-ke.overview.dang_dem.so_phieu", "so", "Phiếu kiểm kê đang đếm dở"),
	("nhap-tp.overview.nhap.total.value", "tien", "Giá trị nhập thành phẩm trong tháng"),
	("nhap-tp.overview.cho_duyet.count", "so", "Phiếu nhập TP chờ duyệt"),
	("nhap-tp.overview.no_bom.items", "so", "Mã đang nợ BOM"),
	("nhap-tp.overview.no_bom.age_days", "so", "Tuổi nợ BOM cũ nhất"),
	("nhap-tp.overview.no_bom.value_tam", "tien", "Giá trị nợ BOM (giá tạm)"),
	("nhap-tp.overview.nvl_treo.value", "tien", "Nguyên liệu treo chưa trừ"),
	("nhap-tp.overview.gia_von_0.ton.items", "so", "Mã thành phẩm tồn giá vốn 0"),
	("cong-no.receivables.kpis.receivable", "tien", "Tổng phải thu"),
	("cong-no.receivables.kpis.overdue", "tien", "Nợ phải thu quá hạn"),
	("cong-no.receivables.kpis.overdue_pct", "pct", "Tỷ lệ nợ quá hạn"),
	("cong-no.receivables.kpis.overdue_customers", "so", "Số khách quá hạn"),
	("cong-no.receivables.kpis.dso.dso", "so", "Số ngày thu tiền bình quân"),
	("cong-no.receivables.kpis.unallocated", "tien", "Tiền khách trả chưa gắn hoá đơn (đã trừ tiền trả lại khách)"),
	("cong-no.receivables.kpis.over_limit", "so", "Khách vượt hạn mức"),
	("cong-no.receivables.kpis.net", "tien", "Phải thu ròng"),
	("phai-tra.payables.ap.total", "tien", "Tổng phải trả nhà cung cấp"),
	("phai-tra.payables.ap.overdue", "tien", "Phải trả quá hạn (tuổi nợ)"),
	("phai-tra.payables.ap.due.overdue_total", "tien", "Hoá đơn mua quá hạn chưa trả"),
	("phai-tra.payables.ap.due.overdue_count", "so", "Số hoá đơn mua quá hạn"),
	("phai-tra.payables.ap.due.upcoming_total", "tien", "Phải trả đến hạn 14 ngày tới"),
	("phai-tra.payables.cash.total", "tien", "Quỹ tiền mặt và ngân hàng"),
	("van-chuyen.overview.giao.total", "so", "Đơn giao trong tháng"),
	("van-chuyen.overview.giao.ty_le_giao", "pct", "Tỷ lệ đã giao trong tháng"),
	("van-chuyen.overview.giao.cho_qua_han.qua_n", "so", "Đơn chờ giao quá hạn"),
	("van-chuyen.overview.giao.xep.chua_xep", "so", "Đơn tự giao chưa xếp chuyến"),
	("van-chuyen.overview.giao.lan_dau.ty_le", "pct", "Tỷ lệ giao được lần đầu"),
	("van-chuyen.overview.su_co.dang_mo", "so", "Sự cố vận chuyển đang mở"),
	("van-chuyen.overview.su_co.mo_qua_n", "so", "Sự cố mở quá hạn"),
	("van-chuyen.overview.cuoc.ty_le_doanh_thu", "pct", "Cước xe nhà trên doanh thu đã giao"),
	("nhan-su.overview.nhan_su.dang_lam", "so", "Số người đang làm"),
	("nhan-su.overview.nhan_su.tam_nghi", "so", "Số người tạm nghỉ"),
	("nhan-su.overview.bien_dong.vao", "so", "Vào làm 12 tháng"),
	("nhan-su.overview.bien_dong.nghi", "so", "Nghỉ việc 12 tháng"),
	("nhan-su.overview.bhxh.ty_le", "pct", "Tỷ lệ đóng BHXH"),
	("nhan-su.overview.bhxh.rui_ro", "so", "Người quá một tháng chưa đóng BHXH, chưa ghi lý do"),
	("nhan-su.overview.giay_to.hd.do", "so", "Người hết hạn hợp đồng"),
	("nhan-su.overview.giay_to.ksk.do", "so", "Người hết hạn khám sức khỏe"),
	("attp.overview.dem.do", "so", "Lĩnh vực ATTP đèn đỏ"),
	("attp.overview.dem.vang", "so", "Lĩnh vực ATTP đèn vàng"),
]


# KPI cộng dồn trong một kỳ (luỹ kế tháng / năm tài chính / mùa tới hôm nay): so với trung vị 28 ngày hay tuần trước
# không có nghĩa (tự tăng theo ngày trong kỳ, rơi về 0 đầu kỳ) → kpi.lech_chuan bỏ qua, bản tin chỉ giữ phép so hợp lý.
# Lý do từng path (đã đọc method gốc): docs/ai-rules-audit.md, mục "Kiểm soát". Mỗi phần tử là một path của KPIS.
# Tỷ lệ trên kỳ tới hôm nay (tỷ lệ trả hàng, tăng trưởng, tỷ lệ giao trong tháng…) KHÔNG cộng dồn → không ở đây.
KPI_TICH_LUY: frozenset = frozenset({
	"tong-quan.summary.rows[0].sales",             # kd.get_summary: năm tài chính tới hôm nay
	"tong-quan.summary.rows[0].returns",
	"tong-quan.summary.rows[0].net",
	"tong-quan.channels.rows[0].sales",            # kd.get_channels: năm tài chính tới hôm nay
	"tong-quan.channels.rows[1].sales",
	"kiem-ke.overview.tong.gia_tri",               # kho_kk.get_overview: tháng này tới hôm nay (Σ có dấu)
	"kiem-ke.overview.xuat_khac.gia_tri",
	"nhap-tp.overview.nhap.total.value",           # kho_nhap.get_overview: tháng này tới hôm nay
	"van-chuyen.overview.giao.total",              # vc.get_overview: số đơn tháng này tới hôm nay
	"nhan-su.overview.bien_dong.vao",              # ns.get_overview: 12 tháng lịch neo đầu tháng (gồm tháng này tới
	"nhan-su.overview.bien_dong.nghi",             #   hôm nay) — cộng dồn trong tháng, rơi một tháng ở đầu tháng
})


# KPI vừa đổi cách tính → đuôi của khoá trong ảnh chụp, để số tính theo hai cách không bao giờ nằm chung một dãy so sánh.
# Phải thu: siêu thị tính theo sổ cái, trước đó theo bảng kê của chuỗi (cn.get_receivables). Tiền chưa gắn hoá đơn: trừ tiền trả lại khách, trước đó
# cộng (cn._unallocated). Đổi cách tính lần nữa → đuôi mới.
KPI_DOI_CACH: dict = {**{f"cong-no.receivables.kpis.{k}": "@so-cai" for k in ("receivable", "net", "overdue", "overdue_pct", "overdue_customers")},
	"cong-no.receivables.kpis.unallocated": "@tru-tra-lai"}
# Hôm nào không đọc được bảng kê của chuỗi thì hạn trả của siêu thị chỉ là tạm tính: không lưu ba số này.
KPI_THEO_BANG_KE: frozenset = frozenset(f"cong-no.receivables.kpis.{k}" for k in ("overdue", "overdue_pct", "overdue_customers"))


def khoa_anh(path: str) -> str:
	"""Khoá của một KPI trong ảnh chụp (snapshot_kpis, BC AI Run.kpis). Mọi chỗ khác, kể cả khoá tín hiệu, dùng path."""
	return path + KPI_DOI_CACH.get(path, "")


def snapshot_kpis(pack: dict) -> dict:
	"""{khoa_anh(path): giá trị số} của các KPI phân giải được (None / không phải số → bỏ)."""
	out = {}
	hong = resolve(pack, "cong-no.receivables.meta.mt.error", None)
	for path, _kind, _label in KPIS:
		if hong and path in KPI_THEO_BANG_KE:
			continue
		v = resolve(pack, path, None)
		if isinstance(v, Decimal):          # cột Float đọc bằng SQL thô trả Decimal
			v = float(v)
		if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
			continue
		out[khoa_anh(path)] = v
	return out

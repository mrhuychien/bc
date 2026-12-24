# -*- coding: utf-8 -*-
"""bc.api._ls_app — CỔNG số bán hàng của hệ thống cũ cho app KHÁC trên cùng site (hiện: app pkd, cổng /kd).
KHÔNG có method whitelisted, KHÔNG kiểm quyền: app gọi phải tự kiểm quyền của mình TRƯỚC khi gọi, và tự chịu trách nhiệm ai
được xem (số từng khách, tên khách của hệ thống cũ). Mảng ẩn của bc (BC Settings) không áp ở đây.

Vì sao có file này: số cũ chỉ nạp MỘT lần, ở bc (ba bảng BC Sales History*). App khác không đọc thẳng ba bảng đó mà gọi các
hàm dưới đây, nên con số ở hai cổng luôn là một: cùng tháng đầu, cùng mốc, cùng cách gán kênh / loại hàng, cùng trọng số
tháng lẻ, cùng cache.

Hợp đồng — app gọi kiểm PHIEN_BAN trước. Đổi nghĩa hay bỏ một hàm / một khoá, hoặc thêm thứ app gọi không có thì ra số khác,
thì tăng PHIEN_BAN; thêm thứ khác thì không (2: nhom_tet):
  trang_thai()     → có dùng được không, vì sao không, mốc, tháng đầu, dấu để ghép khoá cache. Không bao giờ ném lỗi.
  tong_quan, bang, thang
                   → y payload của bc.api.ls.get_overview / get_matrix / get_month_ref (cùng cache). CHỈ gọi khi
                     trang_thai()["available"] (thang: ["in_reports"])
  cua_so           → số cũ của các cửa sổ ngày + chất lượng ("exact" | "conv" | "est") + tháng hở
  theo_thang       → số cũ từng tháng trọn, theo khoá
  moc_khach, nhan, do_phu
  quen_kenh()      → bỏ bản đồ nhóm khách → kênh đang nhớ, khi app gọi vừa đọc lại bản đồ của nó
Dấu của số như trong bc: bán ra dương, trả về DƯƠNG (net = sales − returns), tiền đồng nguyên trước VAT, qty = hộp (đã trừ trả).
Khoá khách / mã hàng CHƯA nối là "ls:LSK-…" / "ls:LSM-…", đổi sau mỗi lần nạp: không lưu, không đưa vào đường dẫn.
Tên khách cũ là dữ liệu riêng: không ghi vào log, Error Log hay thông báo lỗi.
"""

from __future__ import annotations

import hashlib
import json

import frappe

from bc.api import _common, _ls, _ls_kd, ls

PHIEN_BAN = 2


# ─── Trạng thái ──────────────────────────────────────────────────────────────
def trang_thai() -> dict:
	"""{v, ready, available, in_reports, ly_do, cutover, first, imported_at, fy_start_month, season_start_month, stamp}

	ready: đã `bench migrate`. available / in_reports: như _ls.available / _ls.in_reports (tab Lịch sử xem được / được ghép vào
	báo cáo). ly_do — vì sao chưa ghép được: "chua_migrate" | "chua_nap" (bảng số chưa có dòng nào) | "chua_co_moc" (có dòng,
	chưa đặt mốc) | "dang_tat" (công tắc "Dùng trong báo cáo" tắt; tab vẫn xem được) | None. cutover / first: tháng mốc / tháng
	đầu số cũ được dùng ("YYYY-MM"); first None khi không tháng nào được dùng (mốc đặt trước tháng đầu). stamp: đổi mỗi khi số cũ
	có thể đổi, kể cả khi đổi nhóm một khách hay một mã hàng đang dùng — ghép vào khoá cache. Riêng bản đồ nhóm khách → kênh
	không nằm trong dấu: xem quen_kenh. Không bao giờ ném lỗi."""
	ra = {"v": PHIEN_BAN, "ready": False, "available": False, "in_reports": False, "ly_do": "chua_migrate", "cutover": None,
		"first": None, "imported_at": None, "fy_start_month": None, "season_start_month": None, "stamp": ""}
	if not _ls.ready():
		return ra
	ra["ready"] = True
	c = _ls.cfg()
	h = _ls._nguon(c)
	if h is None:
		ra["ly_do"] = "chua_co_moc" if _co_dong() else "chua_nap"
		return ra
	bat = bool(c["in_reports"])
	try:
		cd = ls._cai_dat()
		nam, mua = cd["fy"], cd["mua"]
	except Exception:  # noqa: BLE001  (không bao giờ làm hỏng app gọi vì BC Settings)
		nam, mua = 5, 11
	ra.update(available=True, in_reports=bat, ly_do=None if bat else "dang_tat", cutover=h["cutover"],
		first=h["first"] if h["first"] <= h["cutover"] else None, imported_at=(c["info"] or {}).get("at"),
		fy_start_month=nam, season_start_month=mua, stamp=_ls.stamp(c) + "|" + _dau_dang_dung())
	return ra


def _dau_dang_dung() -> str:
	"""Dấu của những gì ĐANG DÙNG mà số cũ được gán theo: tên + nhóm của từng khách / mã hàng, nhóm Tết, nhóm truyền thống, ngày
	Tết. Băm đúng các cột đó chứ không lấy `modified`: giá mua cuối của mã hàng đổi suốt ngày, còn nhóm đổi bằng SQL thì không
	đụng `modified`. Không bao giờ ném lỗi."""
	try:
		ds = [frappe.db.sql(f"""SELECT COUNT(*), BIT_XOR(CRC32(CONCAT_WS(CHAR(31), name, IFNULL({ten}, ''), IFNULL({nhom}, ''))))
			FROM `tab{dt}`""")[0] for dt, ten, nhom in (("Customer", "customer_name", "customer_group"),
			("Item", "item_name", "item_group"))]
		ds += [_common.tet_group(), _common.traditional_group(), sorted(_common.tet_dates().items())]
	except Exception:  # noqa: BLE001
		return ""
	return hashlib.md5(json.dumps(ds, default=str, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def quen_kenh() -> None:
	"""Bỏ bản đồ nhóm khách → kênh đang nhớ (_common.channel_map, 10 phút), lượt sau đọc lại. App gọi có bản đồ riêng cũng nhớ
	tạm thì gọi hàm này mỗi lần đọc lại bản đồ đó, để hoá đơn và số cũ không đứng ở hai bản đồ khác nhau."""
	frappe.cache().delete_value(_common._CHANNEL_KEY)


def _co_dong() -> bool:
	"""Bảng số có ít nhất một dòng. Không bao giờ ném lỗi."""
	try:
		return bool(frappe.db.sql(f"SELECT name FROM `tab{_ls.FACT}` LIMIT 1"))
	except Exception:  # noqa: BLE001
		return False


def do_phu() -> dict:
	"""{"cutover", "dau", "moi"}: tháng mốc, tháng đầu số cũ được dùng, tháng hệ thống mới BẮT ĐẦU BÁN ĐỀU (None = chưa). Tháng
	không thuộc [dau, cutover] và trước `moi` là tháng không hệ thống nào có đủ số. Đọc hết hoá đơn (gom theo tháng): gọi một
	lần rồi truyền vào cua_so(phu=…)."""
	p = _ls_kd._do_phu(_ls.cfg())
	return {"cutover": p["cutover"], "dau": p["dau"], "moi": p["moi"]}


# ─── Payload của tab Lịch sử bán hàng / màn Theo ngày ────────────────────────
def tong_quan(channel=None, refresh=0) -> dict:
	"""bc.api.ls.get_overview không kiểm quyền."""
	return ls._xem_tong_quan(channel, refresh)


def bang(dim, channel=None, refresh=0) -> dict:
	"""bc.api.ls.get_matrix không kiểm quyền: dim = khach | hang | tinh."""
	return ls._xem_bang(dim, channel, refresh)


def thang(year, month, channel=None, refresh=0) -> dict:
	"""bc.api.ls.get_month_ref không kiểm quyền."""
	return ls._xem_thang(year, month, channel, refresh)


# ─── Số cũ để ghép vào báo cáo của app gọi ───────────────────────────────────
def cua_so(ky: dict, by=None, kind=None, channels=None, channel_mode: str = "old", tet=None, khach=None, phu=None,
		nhom_tet=None) -> dict:
	"""{tên: _ls.window(a, b) + "gap"} cho mỗi cửa sổ của ky = {tên: (ngày đầu, ngày cuối)}. CHỈ số cũ: tháng ≤ mốc, tháng lẻ
	nhân trọng số ("q" = "est"). gap = các tháng của cửa sổ mà không hệ thống nào có đủ số. Cửa sổ "est" hay có gap không đem
	so thẳng (_ls_kd._khong_so). channels "" = mọi kênh. khach: một hay nhiều Customer đang dùng. phu = do_phu() đã đọc sẵn.
	nhom_tet: các Item Group mà app gọi tính là hàng Tết (None = một nhóm của BC Settings, xem _ls.window) — truyền mỗi khi app
	gọi tự có quy ước của mình, để số cũ và số hoá đơn cùng một cách tính.

	Cộng thẳng vào số hoá đơn của app gọi: tháng ≤ mốc = số cũ + hoá đơn của tháng đó (hai hệ thống không ghi trùng nhau)."""
	phu = do_phu() if phu is None else phu
	loc = {"by": by, "kind": kind, "channels": channels or None, "channel_mode": channel_mode, "tet": tet, "khach": khach,
		"nhom_tet": nhom_tet}
	return {ten: _ls_kd._cua(phu, a, b, **loc) for ten, (a, b) in ky.items()}


def theo_thang(tu: str, den: str, by=None, kind=None, channels=None, channel_mode: str = "old", khach=None,
		nhom_tet=None) -> dict:
	"""{khoá: {"YYYY-MM": {sales, returns, net, qty, cartons}}} — số cũ của từng tháng TRỌN trong [tu, den] (khoá None khi
	by=None). Tháng / khoá không có số → không có mặt. by: None | channel | customer | item | kind | province. nhom_tet: xem
	cua_so."""
	ra = {}
	for (m, k), v in _ls.series(by=by, kind=kind, channels=channels or None, channel_mode=channel_mode, tu=tu, den=den,
			khach=khach, nhom_tet=nhom_tet).items():
		ra.setdefault(k, {})[m] = v
	return ra


def moc_khach() -> dict:
	"""{Customer đang dùng: {"dau", "cuoi"}} — tháng đầu / cuối có mua trong số cũ (_ls.moc_khach)."""
	return _ls.moc_khach()


def nhan(by: str) -> dict:
	"""Tên hiển thị theo khoá, by = customer | item (_ls.labels)."""
	return _ls.labels(by)

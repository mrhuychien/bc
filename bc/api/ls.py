# -*- coding: utf-8 -*-
"""bc.api.ls — Lịch sử bán hàng (đặc tả §5.4): số hệ thống cũ (BC Sales History, theo tháng, đến hết tháng mốc
ls_cutover) ghép số hệ thống mới (Sales Invoice) THÁNG THEO THÁNG (§3.1). Chỉ đọc — chỉ câu SELECT.

get_overview, get_matrix: mảng lich-su (màn #/lich-su). get_month_ref: mảng ngay (số tham chiếu của màn Theo ngày).
Mỗi method = _guard(mảng) + thân cùng việc (_xem_tong_quan, _xem_bang, _xem_thang): thân KHÔNG kiểm quyền và không whitelisted — ngoài
file này chỉ bc.api._ls_app (cổng cho app khác, app đó tự kiểm quyền) được gọi.

Quy ước số:
- Số cũ chỉ đọc qua bc.api._ls: series() (cả tháng / cả năm TC, không trọng số) cho tab Lịch sử, window() cho tháng
  của get_month_ref. Chỉ từ tháng hệ thống cũ bắt đầu bán đều đến hết tháng mốc; số lẻ trước đó (meta.early) và số sau
  mốc (meta.late) chỉ ghi chú một lần, không cộng vào số nào.
- Số mới: hoá đơn bán đã duyệt (docstatus = 1), bỏ hoá đơn mở sổ, posting_date ≤ hôm nay (truyền tham số — không
  CURDATE()). Như kd.py: bán ra = net_total của hoá đơn bán, trả về = −net_total của hoá đơn trả (số dương). Theo
  loại / mã hàng: net_amount và stock_qty (hộp, dòng trả mang số âm) của Sales Invoice Item như tet.py. Kênh = nhóm
  khách GHI TRÊN HOÁ ĐƠN qua channel_map (riêng bảng theo khách: nhóm HIỆN TẠI của khách); loại = nhóm hàng của dòng
  so Y HỆT nhóm Tết / truyền thống của BC Settings (_ls.live_kind); tỉnh như kd.get_provinces. SQL chỉ gom theo cột
  Link / khoá chính; tên, mã, nhóm so bằng Python trên chuỗi y nguyên.
- Tiền tròn đồng (nửa xa số 0) cho từng tháng / từng ô; Thực bán = Bán ra − Trả về trên số đã tròn; số năm TC = Σ số
  tháng đã tròn. Hộp: 3 chữ số thập phân (tròn → int).
- Khung tháng: tháng ĐỦ SỐ = tháng số cũ (tháng hệ thống cũ bắt đầu bán đều → hết tháng mốc) + tháng hệ thống mới từ
  tháng nó BẮT ĐẦU BÁN ĐỀU (không sớm hơn tháng sau mốc) đến tháng đang chạy. "Bắt đầu bán đều" = _ls_doc.thang_dau_deu,
  một luật cho cả hai: dải đầu tiên có ít nhất hai tháng bán đều liền nhau, bán đều xét cả tiền lẫn số dòng / số hoá đơn.
  Không tính từ dòng / hoá đơn sớm nhất, cũng không từ một tháng đứng riêng: một dòng ghi sai ngày, một hoá đơn lùi ngày,
  một tháng chạy thử sẽ biến mọi tháng trống sau nó thành "đủ số, bán 0 đồng". Tháng "hở" (meta.gap) = sau mốc mà chưa đủ
  số; năm TC, mùa Tết chứa tháng hở không "complete". Hoá đơn lẻ ở tháng không đủ số vẫn cộng vào tháng, năm của nó, nhưng
  một mình nó không mở ra một năm hay một mùa mới.
- Khoá cache: tham số + _ls.stamp() (mốc, công tắc, lần nạp, bản đồ loại hàng, liên kết) + có số cũ hay không + hôm nay:
  đổi mốc / nạp lại / sửa liên kết không bao giờ trả bản cache cũ.
"""

from __future__ import annotations

import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext

import frappe
from frappe.utils import cint, getdate

from bc.api import _ls, _provinces
from bc.api._common import (CHANNEL_LABELS, OPENING_FILTER, SI_AMOUNT, SII_AMOUNT, _guard, channel_map, drop_hidden,
	get_settings, growth, iso, pct, run_cached)
from bc.api._ls_doc import thang_dau_deu

DIMS = ("khach", "hang", "tinh")
KINDS = ("tet", "traditional", "other")
KIND_LABELS = {"tet": "Hàng Tết", "traditional": "Truyền thống", "other": "Khác"}
_PREC = 60  # độ chính xác Decimal khi cộng: không bao giờ làm tròn giữa chừng
_HOP = Decimal("0.001")
# Năm TC của hoá đơn tính trong SQL (gom theo năm TC, không theo tháng × khách): tháng < tháng đầu năm TC → năm trước.
_NAM_TC = "YEAR(si.posting_date) - IF(MONTH(si.posting_date) < %(m)s, 1, 0)"
# Điều kiện chung của mọi câu đọc hoá đơn (như kd.py): đã duyệt, không mở sổ, đến hết hôm nay.
_HD = f"si.docstatus = 1 AND {OPENING_FILTER} AND si.posting_date <= %(d)s"
_SO_HD = "SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE 1 END)"  # số hoá đơn bán (không tính hoá đơn trả)


# ─── Tham số ─────────────────────────────────────────────────────────────────
def _kenh(channel):
	"""'' / None = mọi kênh; mã kênh lạ → lỗi (như kd.get_daily_report)."""
	if channel is None or channel == "":
		return None
	if not isinstance(channel, str) or channel not in CHANNEL_LABELS:
		frappe.throw("Kênh không hợp lệ")
	return channel


def _khoa(c: dict, ok: bool, today: datetime.date, **them) -> dict:
	"""Tham số cache: tham số gọi + dấu số cũ (_ls.stamp) + có số cũ hay không + hôm nay."""
	return {"s": _ls.stamp(c), "a": int(bool(ok)), "d": iso(today), **them}


def _thang_cd(v, mac_dinh: int) -> int:
	"""Ô "tháng" của BC Settings → 1–12: đọc như _common.setting_int; trống / sai / ngoài 1–12 → mặc định (như
	_ls.fy_start_month)."""
	try:
		m = int(v) if v not in (None, "") else mac_dinh
	except (TypeError, ValueError):
		return mac_dinh
	return m if 1 <= m <= 12 else mac_dinh


def _cai_dat() -> dict:
	"""BC Settings đọc MỘT lần cho cả lần tính, cùng quy tắc với _ls.fy_start_month (tháng đầu năm TC, mặc định 5),
	setting_int("tet_season_start_month", 11), _common.tet_group / traditional_group (so tên y hệt) và
	_common.tet_dates (đọc không được → {}: _ls.tet_date còn hai bảng dựng sẵn)."""
	s = get_settings()
	try:
		ngay_tet = {int(r.year): getdate(r.tet_date) for r in (s.get("tet_dates") or []) if r.year and r.tet_date}
	except Exception:  # noqa: BLE001  (không bao giờ làm hỏng báo cáo vì bảng Ngày Tết)
		ngay_tet = {}
	return {"fy": _thang_cd(s.get("fy_start_month"), 5), "mua": _thang_cd(s.get("tet_season_start_month"), 11),
		"tet": s.get("tet_item_group") or "Hàng Tết", "trad": s.get("traditional_item_group") or "Hàng truyền thống",
		"ngay_tet": ngay_tet}


# ─── Số ──────────────────────────────────────────────────────────────────────
def _d(v) -> Decimal:
	"""Số từ DB / từ _ls (Decimal qua pymysql; Frappe thật đổi DECIMAL thành float; int; None) → Decimal đúng y giá
	trị in ra."""
	if isinstance(v, Decimal):
		return v
	if v is None:
		return Decimal(0)
	if isinstance(v, float):
		return Decimal(repr(v))
	return Decimal(v)


def _dong(x) -> int:
	"""Tiền → đồng nguyên, nửa xa số 0 (2,5 → 3; −2,5 → −3)."""
	return int(_d(x).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _hop(x):
	"""Hộp: 3 chữ số thập phân (nửa xa số 0); tròn → int."""
	y = _d(x).quantize(_HOP, rounding=ROUND_HALF_UP)
	return int(y) if y == y.to_integral_value() else float(y)


def _cong(acc: dict, khoa, so) -> None:
	"""acc[khoa] += so (từng phần tử, Decimal)."""
	x = acc.get(khoa)
	if x is None:
		acc[khoa] = [_d(v) for v in so]
	else:
		for i, v in enumerate(so):
			x[i] += _d(v)


def _thang(y, m) -> str:
	return f"{int(y):04d}-{int(m):02d}"


def _thang_ds(a: str, b: str) -> list:
	"""Các tháng "YYYY-MM" từ a đến b, tính cả hai đầu (a > b → [])."""
	ra = []
	while a <= b:
		ra.append(a)
		a = _ls.add_month(a, 1)
	return ra


# ─── Khung tháng / năm TC (chung cho get_overview, get_matrix) ───────────────
def _thang_co_hd(today: datetime.date) -> dict:
	"""{tháng có hoá đơn của hệ thống mới: {"month", "sales": bán ra, "rows": số hoá đơn bán}} — mọi kênh, ≤ hôm nay."""
	rows = frappe.db.sql(f"""SELECT YEAR(si.posting_date), MONTH(si.posting_date),
			SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END), {_SO_HD}
		FROM `tabSales Invoice` si
		WHERE {_HD}
		GROUP BY YEAR(si.posting_date), MONTH(si.posting_date)""", {"d": today})
	return {_thang(y, m): {"month": _thang(y, m), "sales": _d(s), "rows": int(n)} for y, m, s, n in rows}


def _dau_moi(song: dict) -> str | None:
	"""Tháng hệ thống mới BẮT ĐẦU BÁN ĐỀU; song = _thang_co_hd(). Chưa có hoá đơn nào → None."""
	return thang_dau_deu([song[m] for m in sorted(song)], moi=True)


def _khung(c: dict, today: datetime.date, start: int, song: dict) -> dict:
	"""Khung chung — KHÔNG phụ thuộc kênh (độ phủ là của hai hệ thống, không của một kênh).

	song: {tháng có hoá đơn mới: {"month", "sales", "rows"}} (_thang_co_hd). → {"cu": [tháng số cũ], "song": {tháng có
	hoá đơn mới}, "phu": {tháng đủ số}, "gap": [tháng hở], "months": [tháng liệt kê, tăng dần], "running": tháng đang
	chạy, "years": [{fy, label, start, end, complete, running}]}

	- cu = mọi tháng từ tháng hệ thống cũ bắt đầu bán đều đến hết tháng mốc (_ls.parts) — kể cả tháng không có dòng nào.
	- phu = cu + mọi tháng từ max(tháng hệ thống mới bắt đầu bán đều, tháng sau mốc) đến tháng đang chạy.
	- gap = tháng sau mốc, đến tháng đang chạy, không thuộc phu (liền một dải; chưa có hoá đơn mới nào → tới tận nay).
	- years = các năm TC có tháng thuộc phu; months = phu + tháng chỉ có hoá đơn lẻ nằm trong các năm đó.
	- complete: năm TC đã hết (ngày cuối < hôm nay) và mọi tháng của năm đều đủ số — nên cũng không bắt đầu sớm hơn
	  tháng đầu số cũ được dùng. running: hôm nay nằm trong năm."""
	cu = [p["month"] for p in _ls.parts(datetime.date(1900, 1, 1), _ls.cutover_end(c["cutover"]))]
	running, sau_moc = _ls.month_of(today), _ls.add_month(c["cutover"], 1)
	moi_dau = _dau_moi(song)
	phu = set(cu)
	if moi_dau:
		phu.update(_thang_ds(max(moi_dau, sau_moc), running))
	nam = sorted({_ls.fy_of(m, start) for m in phu})
	years = []
	for fy in nam:
		a, b = _ls.fy_bounds(fy, start)
		trong = _thang_ds(_ls.month_of(a), _ls.month_of(b))
		years.append({"fy": fy, "label": _ls.fy_name(fy, start), "start": iso(a), "end": iso(b),
			"complete": b < today and all(m in phu for m in trong),
			"running": a <= today <= b})
	return {"cu": cu, "song": set(song), "phu": phu, "gap": [m for m in _thang_ds(sau_moc, running) if m not in phu],
		"months": sorted(phu | {m for m in song if _ls.fy_of(m, start) in nam}), "running": running, "years": years}


# ─── Số hệ thống mới ─────────────────────────────────────────────────────────
def _song_hd(today: datetime.date) -> dict:
	"""{(tháng, kênh): [bán ra, trả về, số hoá đơn bán] Decimal} — cấp hoá đơn (net_total như kd.py), mọi tháng ≤ hôm
	nay; kênh theo nhóm khách ghi trên hoá đơn."""
	rows = frappe.db.sql(f"""SELECT YEAR(si.posting_date), MONTH(si.posting_date), si.customer_group,
			SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END),
			SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END), {_SO_HD}
		FROM `tabSales Invoice` si
		WHERE {_HD}
		GROUP BY YEAR(si.posting_date), MONTH(si.posting_date), si.customer_group""", {"d": today})
	cmap = channel_map()
	ra = {}
	for y, m, nhom, s, r, n in rows:
		_cong(ra, (_thang(y, m), cmap.get(nhom or "", "khac")), (s, r, n))
	return ra


def _song_dong(today: datetime.date, tet: str, trad: str) -> dict:
	"""{(tháng, kênh, loại): [bán ra, trả về, hộp] Decimal} — cấp dòng hàng (net_amount, stock_qty như tet.py), mọi
	tháng ≤ hôm nay; loại theo nhóm hàng ghi trên dòng so y hệt tên nhóm Tết / truyền thống (_ls.live_kind)."""
	rows = frappe.db.sql(f"""SELECT YEAR(si.posting_date), MONTH(si.posting_date), si.customer_group, sii.item_group,
			SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SII_AMOUNT} END),
			SUM(CASE WHEN si.is_return = 1 THEN -{SII_AMOUNT} ELSE 0 END),
			SUM(sii.stock_qty)
		FROM `tabSales Invoice Item` sii
		JOIN `tabSales Invoice` si ON si.name = sii.parent
		WHERE {_HD}
		GROUP BY YEAR(si.posting_date), MONTH(si.posting_date), si.customer_group, sii.item_group""", {"d": today})
	cmap = channel_map()
	ra = {}
	for y, m, nhom, nhom_hang, s, r, q in rows:
		_cong(ra, (_thang(y, m), cmap.get(nhom or "", "khac"), _ls.live_kind(nhom_hang, tet, trad)), (s, r, q))
	return ra


# ─── get_overview ────────────────────────────────────────────────────────────
@frappe.whitelist()
def get_overview(channel=None, refresh=0):
	"""Tổng quan + Mùa Tết của tab Lịch sử bán hàng: Bán ra / Trả về / Thực bán = số mới + số cũ (tháng ≤ mốc), tháng
	theo tháng (đặc tả §5.4).

	{meta: {available, cutover, gap: ["YYYY-MM"], first, last, fy_start_month, season_start_month, channel, today,
	        imported_at, early: {first, last, sales, returns, net} | null, late: như early},
	 years:   [{fy, label, start, end, complete, running, sales, returns, net, return_rate, growth_pct,
	            by_channel: {npp, mt, dulich, showroom, khac} | null}],
	 months:  [{period, fy, fy_month, sales, returns, net, source: "cu" | "moi" | "ghep", partial}],
	 kinds:   [{key: "tet" | "traditional" | "other", label, sales: [...], returns: [...], net: [...], qty: [...]}],
	 seasons: [{tet_year, tet_date, months: [{period, sales, cum}], sales, returns, return_rate, returns_gap: [period],
	            growth_pct, complete, running}]}

	channel: "" (mọi kênh) | npp | mt | dulich | showroom | khac — lọc MỌI số (số cũ theo kênh của nhóm khách cũ,
	số mới theo nhóm ghi trên hoá đơn); by_channel (Bán ra từng kênh) chỉ có khi không lọc (lọc → null).
	first / last: tháng ĐỦ SỐ đầu / cuối; gap: các tháng sau mốc mà không hệ thống nào có đủ số (_khung). early / late: số
	cũ trước tháng hệ thống cũ bắt đầu bán đều / sau mốc (lọc kênh như mọi số) — chỉ để ghi chú, không cộng vào đâu. Chưa
	có số cũ dùng được (_ls.available() sai) → meta.available = false, bốn danh sách rỗng. Xem _overview()."""
	_guard("lich-su")
	return _xem_tong_quan(channel, refresh)


def _xem_tong_quan(channel=None, refresh=0) -> dict:
	"""Thân get_overview, KHÔNG kiểm quyền (xem đầu file): kiểm tham số, đọc cache, tính."""
	channel = _kenh(channel)
	today = getdate()
	c = _ls.cfg()
	ok = _ls.available(c)
	return run_cached("ls.get_overview", _khoa(c, ok, today, k=channel), lambda: _overview(c, ok, channel, today),
		refresh)


def _overview(c: dict, ok: bool, channel, today: datetime.date) -> dict:
	"""Thân get_overview.

	- months: mỗi tháng của khung; số = số cũ của tháng (Σ các loại hàng, đã lọc kênh cũ) + số mới (cấp hoá đơn, lọc
	  nhóm ghi trên hoá đơn). source: "ghep" khi tháng thuộc số cũ (≤ mốc) mà cũng có hoá đơn mới, "cu" / "moi" khi chỉ
	  một bên; partial = tháng đang chạy. fy_month: 1 = tháng đầu năm TC.
	- years: Σ các tháng của năm TC; return_rate = Trả về / Bán ra (%); growth_pct (Bán ra so năm TC liền trước) chỉ
	  khi CẢ HAI năm complete.
	- kinds: ba loại, mảng thẳng hàng với years; số cũ theo loại của mã cũ (_ls), số mới theo nhóm hàng của dòng;
	  qty = hộp thực (đã trừ trả).
	- seasons: mùa Tết năm Y = tháng tet_season_start_month của năm Y−1 → hết tháng có mùng 1 Tết năm Y (ngày Tết:
	  _ls.tet_date — BC Settings, rồi bảng dựng sẵn), chỉ hàng Tết; months = các tháng của mùa có trong khung (sales =
	  Bán ra của tháng, cum luỹ kế), sales = cum cuối; returns = Trả về hàng Tết của 12 tháng từ tháng đầu mùa (đến
	  hôm nay); returns_gap = các tháng của 12 tháng đó, đến tháng đang chạy, mà không đủ số: có thì returns mới là một
	  phần nên return_rate null; complete = tháng Tết đã hết VÀ mọi tháng của mùa đều đủ số (không tháng hở, không trước
	  tháng đầu số cũ được dùng); running = tháng đang chạy nằm trong mùa; growth_pct so mùa liền trước khi cả hai
	  complete. Mùa không có tháng nào đủ số, hoặc năm không có ngày Tết ở đâu → không liệt kê."""
	cd = _cai_dat()
	start = cd["fy"]
	meta = {"available": bool(ok), "cutover": None, "gap": [], "first": None, "last": None, "fy_start_month": start,
		"season_start_month": cd["mua"], "channel": channel, "today": iso(today), "imported_at": None,
		"early": None, "late": None}
	if not ok:
		return {"meta": meta, "years": [], "months": [], "kinds": [], "seasons": []}
	meta.update(cutover=c["cutover"], imported_at=(c["info"] or {}).get("at"))
	ra = {"meta": meta, "years": [], "months": [], "kinds": [], "seasons": []}
	with localcontext() as ctx:
		ctx.prec = _PREC
		hd = _song_hd(today)
		song = {}  # như _thang_co_hd, từ chính các dòng của hd
		for (m, _ch), v in hd.items():
			x = song.setdefault(m, {"month": m, "sales": 0, "rows": 0})
			x["sales"] += v[0]
			x["rows"] += v[2]
		k = _khung(c, today, start, song)
		dong = _song_dong(today, cd["tet"], cd["trad"])
		hk = _ls.series(by="kind", channels=channel)  # {(tháng, loại): số cũ cả tháng}
		cu_t, cu_l, moi_t, moi_l = {}, {}, {}, {}
		for (m, loai), v in hk.items():
			_cong(cu_l, (m, loai), (v["sales"], v["returns"], v["qty"]))
			_cong(cu_t, m, (v["sales"], v["returns"]))
		for (m, ch), v in hd.items():
			if channel is None or ch == channel:
				_cong(moi_t, m, v)
		for (m, ch, loai), v in dong.items():
			if channel is None or ch == channel:
				_cong(moi_l, (m, loai), v)

		cu, khong = set(k["cu"]), (0, 0, 0)
		months = []
		for m in k["months"]:
			a, b = cu_t.get(m, khong), moi_t.get(m, khong)
			s, r = _dong(a[0]) + _dong(b[0]), _dong(a[1]) + _dong(b[1])
			months.append({"period": m, "fy": _ls.fy_of(m, start), "fy_month": (int(m[5:7]) - start) % 12 + 1,
				"sales": s, "returns": r, "net": s - r,
				"source": "ghep" if m in cu and m in k["song"] else ("cu" if m in cu else "moi"),
				"partial": m == k["running"]})

		ra["years"] = _nam(k, months, hd, channel, start)
		ra["kinds"] = _loai(k, cu_l, moi_l, start)
		ra["seasons"] = _mua(k, cu_l, moi_l, today, cd)
		ra["months"] = months
		meta.update(gap=k["gap"], first=min(k["phu"], default=None), last=max(k["phu"], default=None),
			early=_ls.early(channels=channel), late=_ls.late(channels=channel))
	return ra


def _nam(k: dict, months: list, hd: dict, channel, start: int) -> list:
	"""years của get_overview (xem _overview)."""
	tong = {}
	for x in months:
		_cong(tong, x["fy"], (x["sales"], x["returns"]))
	kenh_cu, kenh_moi = {}, {}
	if channel is None:
		kenh_cu = _ls.series(by="channel", group="fy")  # {(năm TC, kênh): số cũ}
		for (m, ch), v in hd.items():
			_cong(kenh_moi, (_ls.fy_of(m, start), ch), v)
	ra, truoc = [], None
	for y in k["years"]:
		fy = y["fy"]
		s, r = (int(v) for v in tong.get(fy, (0, 0)))
		row = dict(y, sales=s, returns=r, net=s - r, return_rate=pct(r, s), growth_pct=None, by_channel=None)
		if truoc is not None and truoc["fy"] == fy - 1 and truoc["complete"] and row["complete"]:
			row["growth_pct"] = growth(s, truoc["sales"])
		if channel is None:
			row["by_channel"] = {ch: int((kenh_cu.get((fy, ch)) or {}).get("sales", 0))
				+ _dong((kenh_moi.get((fy, ch)) or (0,))[0]) for ch in CHANNEL_LABELS}
		ra.append(row)
		truoc = row
	return ra


def _loai(k: dict, cu_l: dict, moi_l: dict, start: int) -> list:
	"""kinds của get_overview: mảng thẳng hàng với years; số cũ đã tròn từng tháng, số mới tròn một lần mỗi năm."""
	cu, moi = {}, {}
	for (m, loai), v in cu_l.items():
		_cong(cu, (_ls.fy_of(m, start), loai), v)
	for (m, loai), v in moi_l.items():
		_cong(moi, (_ls.fy_of(m, start), loai), v)
	ra = []
	for loai in KINDS:
		row = {"key": loai, "label": KIND_LABELS[loai], "sales": [], "returns": [], "net": [], "qty": []}
		for y in k["years"]:
			a, b = cu.get((y["fy"], loai), (0, 0, 0)), moi.get((y["fy"], loai), (0, 0, 0))
			s, r = _dong(a[0]) + _dong(b[0]), _dong(a[1]) + _dong(b[1])
			row["sales"].append(s)
			row["returns"].append(r)
			row["net"].append(s - r)
			row["qty"].append(_hop(_d(a[2]) + _d(b[2])))
		ra.append(row)
	return ra


def _mua(k: dict, cu_l: dict, moi_l: dict, today: datetime.date, cd: dict) -> list:
	"""seasons của get_overview (xem _overview)."""
	if not k["months"]:
		return []
	bat_dau, ngay_tet, khong = cd["mua"], cd["ngay_tet"], (0, 0, 0)

	def tet(m: str) -> tuple:
		"""(bán ra, trả về) hàng Tết của tháng m, đã tròn: số cũ + số mới."""
		a, b = cu_l.get((m, "tet"), khong), moi_l.get((m, "tet"), khong)
		return _dong(a[0]) + _dong(b[0]), _dong(a[1]) + _dong(b[1])

	liet_ke = set(k["months"])
	ra, truoc = [], None
	for nam in range(int(k["months"][0][:4]), int(k["months"][-1][:4]) + 2):
		td = _ls.tet_date(nam, ngay_tet)
		if td is None:
			continue
		dau, cuoi = f"{nam - 1:04d}-{bat_dau:02d}", _ls.month_of(td)
		trong = _thang_ds(dau, cuoi)
		if not any(m in k["phu"] for m in trong):
			continue
		co = [m for m in trong if m in liet_ke]
		cum, thang = 0, []
		for m in co:
			s = tet(m)[0]
			cum += s
			thang.append({"period": m, "sales": s, "cum": cum})
		cua_so = _thang_ds(dau, _ls.add_month(dau, 11))
		tra = sum(tet(m)[1] for m in cua_so)
		thieu = [m for m in cua_so if m <= k["running"] and m not in k["phu"]]
		xong = _ls.month_end(cuoi) < today and all(m in k["phu"] for m in trong)
		row = {"tet_year": nam, "tet_date": iso(td), "months": thang, "sales": cum, "returns": tra,
			"return_rate": None if thieu else pct(tra, cum), "returns_gap": thieu, "growth_pct": None,
			"complete": xong, "running": dau <= k["running"] <= cuoi}
		if truoc is not None and truoc["tet_year"] == nam - 1 and truoc["complete"] and xong:
			row["growth_pct"] = growth(cum, truoc["sales"])
		ra.append(row)
		truoc = row
	return ra


# ─── get_matrix ──────────────────────────────────────────────────────────────
@frappe.whitelist()
def get_matrix(dim, channel=None, refresh=0):
	"""Từng khách (dim = khach) / mã hàng (hang) / tỉnh (tinh) × năm tài chính (đặc tả §5.4).

	{meta: {available, cutover, dim, channel, years: [{fy, label, complete, running}]}, rows: [...]} — mọi mảng
	thẳng hàng với meta.years (cùng các năm TC với get_overview); dòng mà mọi mảng đều 0 bị bỏ.
	- khach: {customer_id, customer, channel, old_only, sales: [...], net: [...]} — kênh HIỆN TẠI của khách (nối →
	  nhóm khách đang dùng; khách cũ chưa nối → kênh của nhóm cũ); lọc kênh giữ nguyên CẢ dòng. customer_id = mã
	  Customer, hoặc "ls:…" cho khách cũ chưa nối (old_only). Tên khách CHỈ nằm ở customer / customer_id.
	- hang: {item_code, item_name, kind, old_only, qty: [...], sales: [...], net: [...]} — mã cũ đã nối gộp vào mã đang
	  dùng; mã cũ chưa nối là dòng riêng (old_only, item_code = mã cũ — có thể trùng chữ với một mã đang dùng); mã giả
	  "(…)" không có dòng; mã đang ẩn (BC Settings › hàng ẩn) bỏ qua drop_hidden — chỉ mã đang dùng.
	- tinh: {province, sales: [...], net: [...]} — tỉnh của số mới như kd.get_provinces, của số cũ đã quy lúc nạp.
	hang / tinh lọc kênh như get_overview (số cũ: kênh nhóm cũ; số mới: nhóm ghi trên hoá đơn).
	Chưa có số cũ dùng được → meta.available = false, years / rows rỗng."""
	_guard("lich-su")
	return _xem_bang(dim, channel, refresh)


def _xem_bang(dim, channel=None, refresh=0) -> dict:
	"""Thân get_matrix, KHÔNG kiểm quyền (xem đầu file)."""
	if dim not in DIMS:
		frappe.throw("Bảng không hợp lệ (khach | hang | tinh)")
	channel = _kenh(channel)
	today = getdate()
	c = _ls.cfg()
	ok = _ls.available(c)
	return run_cached("ls.get_matrix", _khoa(c, ok, today, dim=dim, k=channel),
		lambda: _matrix(c, ok, dim, channel, today), refresh)


def _matrix(c: dict, ok: bool, dim: str, channel, today: datetime.date) -> dict:
	meta = {"available": False, "cutover": None, "dim": dim, "channel": channel, "years": []}
	ra = {"meta": meta, "rows": []}
	if not ok:
		return ra
	cd = _cai_dat()
	with localcontext() as ctx:
		ctx.prec = _PREC
		k = _khung(c, today, cd["fy"], _thang_co_hd(today))
		cot = {y["fy"]: i for i, y in enumerate(k["years"])}
		lam = {"khach": _mt_khach, "hang": _mt_hang, "tinh": _mt_tinh}[dim]
		ra["rows"] = lam(channel, today, cd, cot)
	meta.update(available=True, cutover=c["cutover"],
		years=[{"fy": y["fy"], "label": y["label"], "complete": y["complete"], "running": y["running"]}
			for y in k["years"]])
	return ra


def _o(cot: dict) -> list:
	return [Decimal(0)] * len(cot)


def _them(acc: dict, khoa, cot: dict, fy, so, n: int) -> None:
	"""acc[khoa][phần j][cột của năm fy] += so[j] (j < n). Năm ngoài khung (chỉ có hoá đơn lẻ, _khung) bị bỏ."""
	i = cot.get(fy)
	if i is None:
		return
	x = acc.get(khoa)
	if x is None:
		x = acc[khoa] = [_o(cot) for _j in range(n)]
	for j in range(n):
		x[j][i] += _d(so[j])


def _mang(cu: list | None, moi: list | None, cot: dict, j: int) -> list:
	"""Mảng phần j theo năm: số cũ (đã tròn) + số mới (tròn một lần mỗi ô)."""
	a = cu[j] if cu else _o(cot)
	b = moi[j] if moi else _o(cot)
	return [_dong(x) + _dong(y) for x, y in zip(a, b)]


def _mt_khach(channel, today: datetime.date, cd: dict, cot: dict) -> list:
	"""Dòng của bảng theo khách (xem get_matrix)."""
	cu = {}
	for (fy, khoa), v in _ls.series(by="customer", group="fy", channel_mode="current").items():
		_them(cu, khoa, cot, fy, (v["sales"], v["returns"]), 2)
	nhan = _ls.labels("customer")
	moi = {}
	for fy, khach, s, r in frappe.db.sql(f"""SELECT {_NAM_TC}, si.customer,
			SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END),
			SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END)
		FROM `tabSales Invoice` si
		WHERE {_HD}
		GROUP BY {_NAM_TC}, si.customer""", {"d": today, "m": cd["fy"]}):
		_them(moi, khach or "", cot, int(fy), (s, r), 2)
	can = sorted(x for x in moi if x not in nhan)
	song = {}
	if can:
		song = {r[0]: (r[1], r[2]) for r in frappe.db.sql(
			"SELECT name, customer_name, customer_group FROM `tabCustomer` WHERE name IN %(n)s", {"n": tuple(can)})}
	cmap = channel_map()
	ra = []
	for khoa in set(cu) | set(moi):
		if khoa in nhan:
			x = nhan[khoa]
			ten, kenh, cu_thoi = x["customer_name"], x["channel"], not x["linked"]
		else:
			ten, nhom = song.get(khoa) or (None, None)
			ten, kenh, cu_thoi = ten or khoa, cmap.get(nhom or "", "khac"), False
		if channel is not None and kenh != channel:
			continue
		ban, tra = _mang(cu.get(khoa), moi.get(khoa), cot, 0), _mang(cu.get(khoa), moi.get(khoa), cot, 1)
		thuc = [s - r for s, r in zip(ban, tra)]
		if any(ban) or any(thuc):
			ra.append({"customer_id": khoa, "customer": ten, "channel": kenh, "old_only": cu_thoi, "sales": ban,
				"net": thuc})
	ra.sort(key=lambda x: (-sum(x["sales"]), x["customer_id"]))
	return ra


def _mt_hang(channel, today: datetime.date, cd: dict, cot: dict) -> list:
	"""Dòng của bảng theo mã hàng (xem get_matrix)."""
	cu = {}
	for (fy, khoa), v in _ls.series(by="item", group="fy", channels=channel).items():
		_them(cu, khoa, cot, fy, (v["sales"], v["returns"], v["qty"]), 3)
	nhan = _ls.labels("item")
	cmap = channel_map()
	moi = {}
	for fy, ma, nhom, s, r, q in frappe.db.sql(f"""SELECT {_NAM_TC}, sii.item_code, si.customer_group,
			SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SII_AMOUNT} END),
			SUM(CASE WHEN si.is_return = 1 THEN -{SII_AMOUNT} ELSE 0 END),
			SUM(sii.stock_qty)
		FROM `tabSales Invoice Item` sii
		JOIN `tabSales Invoice` si ON si.name = sii.parent
		WHERE {_HD}
		GROUP BY {_NAM_TC}, sii.item_code, si.customer_group""", {"d": today, "m": cd["fy"]}):
		if channel is None or cmap.get(nhom or "", "khac") == channel:
			_them(moi, ma or "", cot, int(fy), (s, r, q), 3)
	can = sorted(x for x in moi if x not in nhan)
	song = {}
	if can:
		song = {r[0]: (r[1], r[2]) for r in frappe.db.sql(
			"SELECT name, item_name, item_group FROM `tabItem` WHERE name IN %(n)s", {"n": tuple(can)})}
	dong, cu_thoi = [], []
	for khoa in set(cu) | set(moi):
		if khoa in nhan:
			x = nhan[khoa]
			if x["placeholder"]:
				continue
			ma, ten, loai, chua_noi = x["item_code"], x["item_name"], x["kind"], not x["linked"]
		else:
			ten, nhom = song.get(khoa) or ("", None)
			ma, loai, chua_noi = khoa, _ls.live_kind(nhom, cd["tet"], cd["trad"]), False
		ban = _mang(cu.get(khoa), moi.get(khoa), cot, 0)
		tra = _mang(cu.get(khoa), moi.get(khoa), cot, 1)
		a, b = cu.get(khoa), moi.get(khoa)
		hop = [_hop(x + y) for x, y in zip(a[2] if a else _o(cot), b[2] if b else _o(cot))]
		thuc = [s - r for s, r in zip(ban, tra)]
		if any(ban) or any(thuc) or any(hop):
			row = {"item_code": ma, "item_name": ten or "", "kind": loai, "old_only": chua_noi, "qty": hop,
				"sales": ban, "net": thuc}
			(cu_thoi if chua_noi else dong).append(row)
	ra = drop_hidden(dong) + cu_thoi
	ra.sort(key=lambda x: (-sum(x["sales"]), x["old_only"], x["item_code"]))
	return ra


def _mt_tinh(channel, today: datetime.date, cd: dict, cot: dict) -> list:
	"""Dòng của bảng theo tỉnh (xem get_matrix). Số mới: cột tỉnh trên hoá đơn (_provinces.province_column) qua
	_provinces.resolve như kd.get_provinces; site không có cột → địa bàn + tên của khách (Customer)."""
	cu = {}
	for (fy, tinh), v in _ls.series(by="province", group="fy", channels=channel).items():
		_them(cu, tinh, cot, fy, (v["sales"], v["returns"]), 2)
	cmap = channel_map()
	col = _provinces.province_column()
	moi = {}
	if col:
		# col ∈ _provinces.PROV_COLUMNS (danh sách cố định) — không phải dữ liệu người dùng.
		rows = frappe.db.sql(f"""SELECT {_NAM_TC}, si.`{col}`, si.customer_group,
				SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END),
				SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END)
			FROM `tabSales Invoice` si
			WHERE {_HD}
			GROUP BY {_NAM_TC}, si.`{col}`, si.customer_group""", {"d": today, "m": cd["fy"]})
		for fy, tinh, nhom, s, r in rows:
			if channel is None or cmap.get(nhom or "", "khac") == channel:
				_them(moi, _provinces.resolve(tinh), cot, int(fy), (s, r), 2)
	else:
		rows = frappe.db.sql(f"""SELECT {_NAM_TC}, si.customer, si.customer_group,
				SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END),
				SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END)
			FROM `tabSales Invoice` si
			WHERE {_HD}
			GROUP BY {_NAM_TC}, si.customer, si.customer_group""", {"d": today, "m": cd["fy"]})
		ten = sorted({r[1] for r in rows if r[1]})
		dia = {}
		if ten:
			dia = {r[0]: (r[1], r[2]) for r in frappe.db.sql(
				"SELECT name, territory, customer_name FROM `tabCustomer` WHERE name IN %(n)s", {"n": tuple(ten)})}
		for fy, khach, nhom, s, r in rows:
			if channel is None or cmap.get(nhom or "", "khac") == channel:
				vung, ten_kh = dia.get(khach) or (None, None)
				_them(moi, _provinces.resolve(None, vung, ten_kh), cot, int(fy), (s, r), 2)
	ra = []
	for tinh in set(cu) | set(moi):
		ban, tra = _mang(cu.get(tinh), moi.get(tinh), cot, 0), _mang(cu.get(tinh), moi.get(tinh), cot, 1)
		thuc = [s - r for s, r in zip(ban, tra)]
		if any(ban) or any(thuc):
			ra.append({"province": tinh, "sales": ban, "net": thuc})
	ra.sort(key=lambda x: (-sum(x["sales"]), x["province"]))
	return ra


# ─── get_month_ref ───────────────────────────────────────────────────────────
@frappe.whitelist()
def get_month_ref(year, month, channel=None, refresh=0):
	"""Số tham chiếu của màn Theo ngày (đặc tả §5.4): cùng tháng năm trước (ly, CẢ tháng) và chính tháng đang xem
	(this) khi tháng đó thuộc số cũ (≤ mốc). available = _ls.in_reports() (số cũ đang được dùng trong báo cáo); false
	→ ly / this đều null.

	{meta: {available, year, month, channel, cutover}, ly: {year, month, sales, returns, net} | null,
	 this: {sales, returns, net} | null}
	Thêm mixed = true ở ly / this (chỉ khi có) khi số đó gồm cả hoá đơn trên hệ thống mới → màn ghi rõ là số cộng.
	Thêm meta.gap = true (chỉ khi có) khi có ly mà tháng đang xem nằm sau mốc nhưng hệ thống mới chưa bán đều: không hệ
	thống nào có đủ số của tháng đó → màn không đem so.

	Số của một tháng = số cũ cả tháng (_ls.window, kênh của nhóm khách cũ) + số mới của tháng đó (đến hết hôm nay,
	nhóm ghi trên hoá đơn) — §3.1. Tháng sau mốc, hay trước tháng hệ thống cũ bắt đầu bán đều (số cũ không phủ) → null."""
	_guard("ngay")
	return _xem_thang(year, month, channel, refresh)


def _xem_thang(year, month, channel=None, refresh=0) -> dict:
	"""Thân get_month_ref, KHÔNG kiểm quyền (xem đầu file)."""
	year, month = cint(year), cint(month)
	if not (1 <= month <= 12 and 2000 <= year <= 2100):
		frappe.throw("Tháng/năm không hợp lệ")
	channel = _kenh(channel)
	today = getdate()
	c = _ls.cfg()
	ok = _ls.in_reports(c)
	return run_cached("ls.get_month_ref", _khoa(c, ok, today, y=year, m=month, k=channel),
		lambda: _month_ref(c, ok, year, month, channel, today), refresh)


def _month_ref(c: dict, ok: bool, year: int, month: int, channel, today: datetime.date) -> dict:
	ra = {"meta": {"available": False, "year": year, "month": month, "channel": channel, "cutover": None},
		"ly": None, "this": None}
	if not ok:
		return ra
	ra["meta"].update(available=True, cutover=c["cutover"])
	m = _thang(year, month)
	with localcontext() as ctx:
		ctx.prec = _PREC
		ra["this"] = _thang_ref(c, m, channel, today)
		ly = _thang_ref(c, _thang(year - 1, month), channel, today)
	if ly is not None:
		ra["ly"] = {"year": year - 1, "month": month, **ly}
		if c["cutover"] < m <= _ls.month_of(today):
			dau = _dau_moi(_thang_co_hd(today))
			if not dau or m < dau:
				ra["meta"]["gap"] = True
	return ra


def _thang_ref(c: dict, m: str, channel, today: datetime.date) -> dict | None:
	"""{sales, returns, net} của CẢ tháng m (số cũ + số mới) khi m ≤ mốc và số cũ phủ tháng đó; không → None."""
	if m > c["cutover"]:
		return None
	a, b = _ls.month_start(m), _ls.month_end(m)
	w = _ls.window(a, b, channels=channel)
	if not w["used"]:
		return None
	cmap = channel_map()
	s = r = Decimal(0)
	for nhom, x, y in frappe.db.sql(f"""SELECT si.customer_group,
			SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END),
			SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END)
		FROM `tabSales Invoice` si
		WHERE {_HD} AND si.posting_date BETWEEN %(a)s AND %(b)s
		GROUP BY si.customer_group""", {"d": today, "a": a, "b": b}):
		if channel is None or cmap.get(nhom or "", "khac") == channel:
			s += _d(x)
			r += _d(y)
	ban, tra = w["total"]["sales"] + _dong(s), w["total"]["returns"] + _dong(r)
	return {"sales": ban, "returns": tra, "net": ban - tra, **({"mixed": True} if s or r else {})}

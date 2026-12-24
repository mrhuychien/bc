# -*- coding: utf-8 -*-
"""bc.api._ls_kd — ghép số hệ thống cũ (bc.api._ls) vào các báo cáo Kinh doanh / Hàng Tết đang có (đặc tả §5.5).
KHÔNG có method whitelisted.

kd.py, tet.py và live.py chỉ gọi vào đây khi dung(hist) trả cấu hình: trình duyệt xin số cũ (hist=1) VÀ "Dùng trong
báo cáo" đang bật (_ls.in_reports). Không thì ba file đó chạy đúng đường cũ, cùng khoá cache cũ — tab trình duyệt mở từ
trước và bộ thu thập của Trợ lý AI không gửi hist nên luôn nhận đúng số của hệ thống mới như trước. Trừ ba bảng bán ra
theo tỉnh, ngành hàng, khách (tinh, nganh_hang, khach_dau): vốn không có cột năm trước nào nên hist = 1 luôn gọi vào đây,
số cũ chưa nạp / đang tắt thì c = None và kỳ so chỉ gồm hoá đơn của hệ thống mới.

`c` = kết quả của dung(); `goc` = hàm dựng payload hôm nay của chính method đó. Không cửa sổ nào của báo cáo chạm tháng
số cũ hay tháng hở giữa hai hệ thống (vd hai năm sau khi đổi hệ thống) → payload là NGUYÊN payload hôm nay: không khoá nào
thêm, màn vẽ như chưa từng có số cũ (san_pham, khach_tet trả None để kd.py / tet.py tự chạy đường hôm nay); ba bảng bán ra
vẫn có kỳ so, không có meta.history.

Khoá thêm khi có số cũ (màn hình dựa vào đúng các khoá này):
  meta.history = {"cutover": "YYYY-MM", "ref": {<cửa sổ>: {"used", "q": "exact" | "conv" | "est",
                 "est": [{month, days, of, tet_day?}] (_ls.window), "gap": ["YYYY-MM"] (chỉ khi có — xem _cua)}}};
                 cửa sổ: current / same_period / last_year (kd), this_year / last_year / last_year_out (tet)
  meta.closed  = {"to", "ref_to" (ISO), "label": "hết T11", "months"} + các số của cặp "đủ tháng" (§3.4) — CHỈ khi
                 một trong hai kỳ không so thẳng được (_khong_so) và cặp đó đứng được trên các tháng trọn
  live.get_snapshot: hai khoá này nằm ngay trong khối fy (luy_ke), không ở meta
Số ước tính, hay kỳ thiếu số của tháng nào đó, không bao giờ sinh ra tăng trưởng: growth chính = None, tăng trưởng thật
nằm ở cặp đủ tháng.

Số mới lấy bằng đúng định nghĩa của kd.py / tet.py (hoá đơn đã duyệt, không opening, trả hàng = is_return). Số cũ: kênh
theo nhóm khách CŨ cho các bảng tổng theo kênh; theo nhóm HIỆN TẠI của khách cho bảng từng khách (_ls.window,
channel_mode). Tên khách cũ chưa khớp chỉ nằm ở customer / customer_id của các bảng Hàng Tết và của khach_dau; ẩn mảng Lịch
sử bán hàng không giấu các dòng đó (muốn giấu thì tắt "Dùng trong báo cáo").
"""

from __future__ import annotations

import frappe
from frappe.utils import cint, flt, getdate

from bc.api import _ls, _provinces, ls
from bc.api._common import (
	CHANNEL_LABELS,
	OPENING_FILTER,
	SI_AMOUNT,
	SII_AMOUNT,
	channel_of,
	drop_hidden,
	growth,
	hidden_items,
	iso,
	pct,
	run_cached,
	short_name,
)

TOI_DA = 300  # số dòng tối đa của bảng sản phẩm (như LIMIT của kd.get_top_products)


# ─── Có ghép hay không ───────────────────────────────────────────────────────
def dung(hist) -> dict | None:
	"""Cấu hình số cũ (_ls.cfg) khi báo cáo được ghép: hist = 1 và công tắc đang bật. Không → None (đường cũ). hist đọc
	như refresh (cint): "1" / 1 / True là xin; rỗng, "0", chữ lạ là không. Không bao giờ ném lỗi (_ls.in_reports)."""
	if not cint(hist):
		return None
	c = _ls.cfg()
	return c if _ls.in_reports(c) else None


def khoa(c: dict | None, **tham_so) -> dict:
	"""Tham số khoá cache của đường có số cũ: tham số hôm nay + dấu của số cũ (mốc, lần nạp, loại hàng); c None (kỳ so chỉ
	gồm hoá đơn của hệ thống mới — _so_sanh) → dấu rỗng, vẫn khác khoá của payload không có kỳ so."""
	return {**tham_so, "hist": _ls.stamp(c) if c else ""}


# ─── Dùng chung ──────────────────────────────────────────────────────────────
def _do_phu(c: dict) -> dict:
	"""c + hai mốc để biết tháng nào không hệ thống nào có đủ số: "dau" = tháng đầu số cũ được dùng, "moi" = tháng hệ
	thống mới bắt đầu bán đều (cùng luật với tab Lịch sử bán hàng); None = chưa có."""
	dau = _ls.parts("1900-01-01", _ls.cutover_end(c["cutover"]))
	return {**c, "dau": dau[0]["month"] if dau else None, "moi": ls._dau_moi(ls._thang_co_hd(getdate()))}


def _cua(c: dict, a, b, **loc) -> dict:
	"""_ls.window của kỳ [a, b] + "gap": các tháng của kỳ mà không hệ thống nào có đủ số — trước tháng hệ thống cũ bắt
	đầu bán đều, hoặc sau mốc mà hệ thống mới chưa bắt đầu bán đều (quản trị đặt mốc sớm quá). Kỳ có tháng như vậy thấp
	hơn thực tế, không đem so. Chưa tháng số cũ nào được dùng (mốc trước tháng đầu) → không xét, như chưa có số cũ."""
	w, ho = _ls.window(a, b, **loc), []
	m, cuoi = _ls.month_of(a), _ls.month_of(b)
	while c["dau"] and m <= cuoi:
		if (m < c["dau"] or m > c["cutover"]) and (not c["moi"] or m < c["moi"]):
			ho.append(m)
		m = _ls.add_month(m, 1)
	return {**w, "gap": ho}


def _khong_so(*cua_so) -> bool:
	"""Có cửa sổ nào không đem so thẳng được: số ước tính (tháng số cũ chia theo tỷ lệ ngày), hoặc thiếu số tháng nào."""
	return any(w["q"] == "est" or w["gap"] for w in cua_so)


def _co(*cua_so) -> bool:
	"""Có cửa sổ nào dính tới số cũ: chạm tháng số cũ, hoặc có tháng hở giữa hai hệ thống. Tháng hở còn nằm trong kỳ so thêm
	một năm sau khi số cũ đã ra khỏi mọi kỳ; bỏ qua nó thì hôm trước còn báo thiếu số, hôm sau ra tăng trưởng vài nghìn %."""
	return any(w["used"] or w["gap"] for w in cua_so)


def _tang(nay, truoc):
	"""growth(), chỉ khi kỳ trước dương: file cũ có dòng trả về ghi ngược dấu nên bán ra một khách trong kỳ có thể âm — chia cho
	số âm thì tăng thành giảm."""
	return growth(nay, truoc) if flt(truoc) > 0 else None


def _ghi_meta(meta: dict, c: dict, cua_so: dict) -> None:
	"""meta.history: mốc + chất lượng từng cửa sổ của báo cáo."""
	meta["history"] = {"cutover": c["cutover"], "ref": {k: {"used": w["used"], "q": w["q"], "est": w["est"],
		**({"gap": w["gap"]} if w["gap"] else {})} for k, w in cua_so.items()}}


def _cap_meta(cap: dict, **them) -> dict:
	return {"to": iso(cap["to"]), "ref_to": iso(cap["ref_to"]), "label": cap["label"], "months": cap["months"], **them}


def _tien(sales, returns) -> dict:
	"""Bốn số của một dòng doanh số — như kd._finish."""
	sales, returns = flt(sales), flt(returns)
	return {"sales": sales, "returns": returns, "net": sales - returns, "return_rate": pct(returns, sales)}


def _hop(v):
	"""Tổng hộp: bỏ phần đuôi nhị phân của phép cộng số thực (số cũ có tối đa 3 chữ số thập phân)."""
	v = round(flt(v), 3)
	return int(v) if v == int(v) else v


def _ky_kd(fy: dict) -> dict:
	"""Ba cửa sổ của kd.py, lấy từ meta.fy (chuỗi ISO) của chính payload đang ghép."""
	return {"current": (fy["fy_start"], fy["to_date"]), "same_period": (fy["sp_start"], fy["sp_end"]),
		"last_year": (fy["ly_start"], fy["ly_end"])}


def _dieu_kien(khoang: list) -> tuple:
	"""Các khoảng ngày → (["si.posting_date BETWEEN %(a0)s AND %(b0)s", …], {"a0": …, "b0": …})."""
	dk, p = [], {}
	for i, (a, b) in enumerate(khoang):
		dk.append(f"si.posting_date BETWEEN %(a{i})s AND %(b{i})s")
		p[f"a{i}"], p[f"b{i}"] = a, b
	return dk, p


def _moi_theo_kenh(khoang: list) -> list:
	"""Số MỚI của từng khoảng ngày: [{kênh: [bán ra, trả về]}, …] — cùng định nghĩa với kd._period_sums_by_group."""
	dk, p = _dieu_kien(khoang)
	cot = ", ".join(f"SUM(CASE WHEN {d} AND si.is_return = 0 THEN {SI_AMOUNT} ELSE 0 END),"
		f" SUM(CASE WHEN {d} AND si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END)" for d in dk)
	rows = frappe.db.sql(f"""SELECT si.customer_group, {cot}
		FROM `tabSales Invoice` si
		WHERE si.docstatus = 1 AND {OPENING_FILTER} AND ({" OR ".join(dk)})
		GROUP BY si.customer_group""", p)
	ra = [{k: [0.0, 0.0] for k in CHANNEL_LABELS} for _ in khoang]
	for r in rows:
		k = channel_of(r[0])
		for i, x in enumerate(ra):
			x[k][0] += flt(r[1 + 2 * i])
			x[k][1] += flt(r[2 + 2 * i])
	return ra


def _cap_kenh(c: dict, ky: dict) -> tuple | None:
	"""Cặp đủ tháng của Tổng quan: (cap, {kênh: [bán ra, trả về]} kỳ này, … kỳ so), số cũ + số mới; None khi chưa có
	tháng trọn nào, hoặc chính cặp đó cũng phải ước tính, cũng thiếu số."""
	(a, b), (pa, _pb) = ky["current"], ky["same_period"]
	cap = _ls.closed(a, b, pa)
	if not cap:
		return None
	khoang = [(a, cap["to"]), (pa, cap["ref_to"])]
	cu = [_cua(c, x, y, by="channel") for x, y in khoang]
	if _khong_so(*cu):
		return None
	ra = _moi_theo_kenh(khoang)
	for x, w in zip(ra, cu):
		for k, v in w["rows"].items():
			x[k][0] += v["sales"]
			x[k][1] += v["returns"]
	return cap, ra[0], ra[1]


def _cong_kenh(x: dict) -> dict:
	return _tien(sum(v[0] for v in x.values()), sum(v[1] for v in x.values()))


# ─── kd.get_summary · get_channels · get_monthly ─────────────────────────────
def tong_quan(c: dict, goc) -> dict:
	"""kd.get_summary: ba kỳ cộng số cũ. meta.growth = None ở mọi mục khi một trong hai kỳ đem so không so thẳng được, khi
	đó meta.closed kèm current / same_period (sales, returns, net, return_rate) và growth (sales, returns, net)."""
	res, c = goc(), _do_phu(c)
	ky = _ky_kd(res["meta"]["fy"])
	w = {k: _cua(c, a, b) for k, (a, b) in ky.items()}
	if not _co(*w.values()):
		return res
	for r in res["rows"]:
		t = w[r["period"]]["total"]
		r.update(_tien(r["sales"] + t["sales"], r["returns"] + t["returns"]))
	_ghi_meta(res["meta"], c, w)
	khong_so = _khong_so(w["current"], w["same_period"])
	dong = {r["period"]: r for r in res["rows"]}
	muc = ("sales", "returns", "net")
	res["meta"]["growth"] = {k: None if khong_so else _tang(dong["current"][k], dong["same_period"][k]) for k in muc}
	cap = _cap_kenh(c, ky) if khong_so else None
	if cap:
		nay, truoc = _cong_kenh(cap[1]), _cong_kenh(cap[2])
		res["meta"]["closed"] = _cap_meta(cap[0], current=nay, same_period=truoc,
			growth={k: _tang(nay[k], truoc[k]) for k in muc})
	return res


def kenh(c: dict, goc) -> dict:
	"""kd.get_channels: mỗi kênh × ba kỳ cộng số cũ (kênh của nhóm khách cũ). meta.closed.rows: mọi kênh, tăng trưởng
	tính trên bán ra (như thẻ kênh của màn Tổng quan)."""
	res, c = goc(), _do_phu(c)
	ky = _ky_kd(res["meta"]["fy"])
	w = {k: _cua(c, a, b, by="channel") for k, (a, b) in ky.items()}
	if not _co(*w.values()):
		return res
	for r in res["rows"]:
		t = w[r["period"]]["rows"].get(r["channel_key"])
		if t:
			r.update(_tien(r["sales"] + t["sales"], r["returns"] + t["returns"]))
	_ghi_meta(res["meta"], c, w)
	cap = _cap_kenh(c, ky) if _khong_so(w["current"], w["same_period"]) else None
	if cap:
		res["meta"]["closed"] = _cap_meta(cap[0], rows=[{"channel_key": k, "current": _tien(*cap[1][k]),
			"same_period": _tien(*cap[2][k]), "growth": _tang(cap[1][k][0], cap[2][k][0])} for k in CHANNEL_LABELS])
	return res


def thang(c: dict, goc) -> dict:
	"""kd.get_monthly: số cũ cộng vào đúng tháng của hai năm TC. Tháng trọn → số chính xác; chỉ tháng đang chạy mà còn
	thuộc số cũ (mốc đặt ở tháng này) mới là ước tính — meta.history.ref.current.q cho biết."""
	res, c = goc(), _do_phu(c)
	ky = _ky_kd(res["meta"]["fy"])
	w = {k: _cua(c, *ky[k], by="period") for k in ("current", "last_year")}
	if not _co(*w.values()):
		return res
	for r in res["rows"]:
		m = _ls.add_month(_ls.month_of(ky[r["period"]][0]), r["fy_month"] - 1)
		t = w[r["period"]]["rows"].get(m)
		if t:
			r["sales"] = flt(r["sales"]) + t["sales"]
			r["returns"] = flt(r["returns"]) + t["returns"]
	_ghi_meta(res["meta"], c, w)
	return res


# ─── kd.get_provinces · get_item_groups · get_top_customers ──────────────────
_KHONG_CU = {"total": {"sales": 0}, "rows": {}, "used": False, "q": "exact", "est": [], "gap": []}


def _ban_ra(khoang: list, chon: str, nguon: str, tien: str, gom: str) -> list:
	"""BÁN RA mới (như kd.py: đã duyệt, không opening, không phải hàng trả) của từng khoảng ngày, gom theo `gom`, trong một
	lượt quét: [(các cột của `chon`…, số của khoảng 0, khoảng 1, …)]. Bốn chuỗi là chữ cố định của mã nguồn (tên cột tỉnh
	lấy từ _provinces.PROV_COLUMNS), không phải dữ liệu người dùng."""
	dk, p = _dieu_kien(khoang)
	cot = ", ".join(f"SUM(CASE WHEN {d} THEN {tien} ELSE 0 END)" for d in dk)
	return frappe.db.sql(f"""SELECT {chon}, {cot}
		FROM {nguon}
		WHERE si.docstatus = 1 AND {OPENING_FILTER} AND si.is_return = 0 AND ({" OR ".join(dk)})
		GROUP BY {gom}""", p)


def _so_sanh(c: dict | None, fy: dict, by: str, cot: str, doc, nhan) -> tuple:
	"""Khung chung của ba bảng bán ra có kỳ so → (các dòng chưa xếp, meta thêm).

	Ba cửa sổ của Tổng quan (năm nay, cùng kỳ, cả năm ngoái); hai kỳ đem so không so thẳng được thì thêm cặp đủ tháng. Số
	mới: doc(khoang) → {khoá: {nhãn của dòng…, "so": [số của từng khoảng]}}. Số cũ: _ls.window(by=by) cùng khoá; khoá chỉ
	có ở số cũ thì nhãn = nhan(khoá, dòng số cũ). cot: tên khoá của số năm nay trong dòng.

	Dòng = {nhãn…, cot, same_period, last_year, growth}, thêm cur_closed, sp_closed, growth_closed khi có cặp đủ tháng;
	cả ba số đều 0 thì bỏ. growth None khi hai kỳ không so thẳng được hoặc dòng chỉ có ở hệ thống cũ (old_only). meta:
	compare = tổng ba kỳ của MỌI dòng + growth; history, closed như các báo cáo khác. Tổng lấy từ tổng chưa làm tròn của
	số cũ (_ls.window) nên khớp với Tổng quan tới từng đồng."""
	ky = _ky_kd(fy)
	khoang = list(ky.values())
	phu = _do_phu(c) if c else None
	cu = [_cua(phu, a, b, by=by) for a, b in khoang] if c else []
	co_cu = _co(*cu)
	if not co_cu:
		cu = [_KHONG_CU] * len(khoang)
	khong_so, cap = _khong_so(*cu[:2]), None
	if khong_so:
		(a, b), (pa, _pb) = khoang[:2]
		cap = _ls.closed(a, b, pa)
		if cap:
			them = [(a, cap["to"]), (pa, cap["ref_to"])]
			cu2 = [_cua(phu, x, y, by=by) for x, y in them]
			if _khong_so(*cu2):
				cap = None
			else:
				khoang, cu = khoang + them, cu + cu2
	gop = doc(khoang)
	tong = [sum(x["so"][i] for x in gop.values()) + w["total"]["sales"] for i, w in enumerate(cu)]
	for i, w in enumerate(cu):
		for k, v in w["rows"].items():
			x = gop.setdefault(k, {**nhan(k, v), "so": [0.0] * len(khoang)})
			x["so"][i] += v["sales"]
	rows = []
	for x in gop.values():
		so = x.pop("so")
		if not any(so[:3]):
			continue
		chi_cu = x.get("old_only")
		row = {**x, cot: so[0], "same_period": so[1], "last_year": so[2],
			"growth": None if khong_so or chi_cu else _tang(so[0], so[1])}
		if cap:
			row.update(cur_closed=so[3], sp_closed=so[4], growth_closed=None if chi_cu else _tang(so[3], so[4]))
		rows.append(row)
	meta = {"compare": {"current": tong[0], "same_period": tong[1], "last_year": tong[2],
		"growth": None if khong_so else _tang(tong[0], tong[1])}}
	if co_cu:
		_ghi_meta(meta, c, dict(zip(ky, cu)))
	if cap:
		meta["closed"] = _cap_meta(cap, current=tong[3], same_period=tong[4], growth=_tang(tong[3], tong[4]))
	return rows, meta


def tinh(c: dict | None, fy: dict) -> dict:
	"""kd.get_provinces có kỳ so: dòng = mọi tỉnh có số ở một trong ba kỳ (năm nay chưa bán → sales 0). Tỉnh của số mới như
	method đó; của số cũ là tỉnh trong file, đã quy về 34 tỉnh lúc nạp."""
	col = _provinces.province_column()

	def doc(khoang):
		if col:
			dong = [(_provinces.resolve(r[0]), r[1:]) for r in _ban_ra(khoang, f"si.`{col}`", "`tabSales Invoice` si", SI_AMOUNT,
				f"si.`{col}`")]
		else:
			dong = [(_provinces.resolve(None, r[0], r[1]), r[2:]) for r in _ban_ra(khoang, "c.territory, c.customer_name",
				"`tabSales Invoice` si LEFT JOIN `tabCustomer` c ON c.name = si.customer", SI_AMOUNT,
				"si.customer, c.territory, c.customer_name")]
		ra = {}
		for k, so in dong:
			x = ra.setdefault(k, {"province": k, "so": [0.0] * len(khoang)})
			x["so"] = [a + flt(b) for a, b in zip(x["so"], so)]
		return ra

	rows, meta = _so_sanh(c, fy, "province", "sales", doc, lambda k, v: {"province": k})
	total = meta["compare"]["current"]
	for r in rows:
		r["pct"] = pct(r["sales"], total)
	rows.sort(key=lambda r: (-r["sales"], -r["same_period"], r["province"]))
	return {"rows": rows, "meta": {"fy": fy, "source": col or "customer.territory", "total": total, **meta}}


def nganh_hang(c: dict | None, fy: dict) -> dict:
	"""kd.get_item_groups có kỳ so. Số cũ tính vào nhóm hàng đang dùng (_ls._nhom_hang); nhóm chỉ có ở hệ thống cũ là dòng
	riêng old_only = True, xếp sau. Không áp danh sách mã ẩn, như method đó.

	Dòng hoá đơn cũng xếp theo nhóm HIỆN TẠI của mã hàng, không theo nhóm ghi trên hoá đơn: số cũ chỉ biết nhóm hiện tại, mã
	chuyển nhóm giữa hai kỳ mà mỗi bên một cách xếp thì hai nhóm tăng, giảm giả. Mã đã xoá → nhóm ghi trên hoá đơn."""

	def doc(khoang):
		nhom, ra = dict(frappe.db.sql("SELECT name, item_group FROM `tabItem`")), {}
		for r in _ban_ra(khoang, "sii.item_code, sii.item_group", "`tabSales Invoice Item` sii JOIN `tabSales Invoice` si"
				" ON si.name = sii.parent", SII_AMOUNT, "sii.item_code, sii.item_group"):
			k = nhom.get(r[0]) or r[1] or "Khác"
			x = ra.setdefault(k, {"item_group": k, "old_only": False, "so": [0.0] * len(khoang)})
			x["so"] = [a + flt(b) for a, b in zip(x["so"], r[2:])]
		return ra

	rows, meta = _so_sanh(c, fy, "group", "amount", doc, lambda k, v: {"item_group": k, "old_only": not v["linked"]})
	rows.sort(key=lambda r: (r["old_only"], -r["amount"], -r["same_period"], r["item_group"]))
	return {"rows": rows, "meta": {"fy": fy, **meta}}


def khach_dau(c: dict | None, fy: dict, limit: int) -> dict:
	"""kd.get_top_customers có kỳ so: rows = `limit` khách đầu của năm nay (amount > 0); ref_rows = khách nằm trong `limit`
	khách đầu của CÙNG KỲ mà không có trong rows — để thấy khách lớn năm ngoái nay mua ít đi hoặc thôi mua. Khoá riêng chứ
	không nối vào rows: biểu đồ của màn chỉ vẽ rows. Khách cũ đã khớp → mã, tên đang dùng; chưa khớp → tên cũ, customer_id
	"ls:…", old_only = True. Tên khách của hoá đơn cũng là tên ĐANG DÙNG (Customer), không phải tên ghi trên hoá đơn: các kỳ
	dài hai năm, khách đổi tên giữa chừng thì hoá đơn năm ngoái còn mang tên cũ."""

	def doc(khoang):
		return {r[0]: {"customer": r[1] or r[0], "customer_id": r[0], "old_only": False, "so": [flt(x) for x in r[2:]]}
			for r in _ban_ra(khoang, "si.customer, MAX(COALESCE(c.customer_name, si.customer_name))",
				"`tabSales Invoice` si LEFT JOIN `tabCustomer` c ON c.name = si.customer", SI_AMOUNT, "si.customer")}

	rows, meta = _so_sanh(c, fy, "customer", "amount", doc,
		lambda k, v: {"customer": v["customer_name"], "customer_id": k, "old_only": not v["linked"]})
	nay = sorted((r for r in rows if r["amount"] > 0), key=lambda r: (-r["amount"], -r["same_period"], r["customer_id"]))[:limit]
	truoc = sorted((r for r in rows if r["same_period"] > 0),
		key=lambda r: (-r["same_period"], -r["last_year"], r["customer_id"]))[:limit]
	co = {r["customer_id"] for r in nay}
	return {"rows": nay, "ref_rows": [r for r in truoc if r["customer_id"] not in co], "meta": {"fy": fy, "limit": limit, **meta}}


# ─── live.get_snapshot ───────────────────────────────────────────────────────
def luy_ke(c: dict, fy: dict, goc: dict, refresh=0) -> dict:
	"""live.get_snapshot, khoá fy (Phòng Chủ tịch): goc = {sales, prev, growth, label} của hệ thống mới, cộng số cũ; thêm
	history / closed như meta của kd.get_summary (closed.growth: tăng trưởng bán ra của cặp đủ tháng). Phần số cũ và cặp
	đủ tháng không đổi theo phút: cache theo ngày với hạn chung của các báo cáo, không tính lại theo nhịp 30 giây."""
	ky = {"current": (fy["fy_start"], fy["to_date"]), "same_period": (fy["sp_start"], fy["sp_end"])}

	def build():
		phu = _do_phu(c)
		w = {k: _cua(phu, a, b) for k, (a, b) in ky.items()}
		# Cả năm ngoái không hiện trên thẻ, nhưng Tổng quan chỉ cần nó chạm số cũ là xét tháng thiếu số: thẻ phải xét như vậy
		if not _co(*w.values()) and not _co(_cua(phu, fy["ly_start"], fy["ly_end"])):
			return {}
		ra = {"cu": {k: x["total"]["sales"] for k, x in w.items()}, "khong_so": _khong_so(*w.values()), "them": {}}
		_ghi_meta(ra["them"], c, w)
		cap = _cap_kenh(phu, ky) if ra["khong_so"] else None
		if cap:
			nay, truoc = _cong_kenh(cap[1])["sales"], _cong_kenh(cap[2])["sales"]
			ra["them"]["closed"] = _cap_meta(cap[0], growth=_tang(nay, truoc))
		return ra

	x = run_cached("live.fy_cu", khoa(c, d=iso(fy["to_date"])), build, refresh)
	if "cu" not in x:
		return goc
	nay, truoc = goc["sales"] + x["cu"]["current"], goc["prev"] + x["cu"]["same_period"]
	return {**goc, "sales": nay, "prev": truoc, "growth": None if x["khong_so"] else _tang(nay, truoc), **x["them"]}


# ─── kd.get_top_products ─────────────────────────────────────────────────────
def san_pham(c: dict, group: str, p: dict, meta: dict) -> dict | None:
	"""kd.get_top_products có số cũ; None khi không cửa sổ nào chạm số cũ (kd chạy câu hôm nay).

	p = {cs, ce, ps, pe: hai cửa sổ hôm nay, grp: nhóm hàng lọc (không có khi group = "all")}. Câu SQL số mới không
	HAVING / LIMIT: một mã phải cộng đủ hai nguồn rồi mới lọc, xếp hạng và cắt 300 dòng. Mã cũ đã khớp cộng vào mã đang
	dùng; mã cũ chưa khớp là dòng riêng old_only = True (mã, tên cũ; growth_pct None; không áp danh sách mã ẩn — mã ẩn
	là mã đang dùng) và xếp sau mọi mã đang dùng; mã giả "(…)" không có dòng. Hai kỳ không so thẳng được → growth_pct None
	và, khi có cặp đủ tháng: qty_closed, qty_sp_closed, growth_closed ở mọi dòng."""
	loai, c = None if group == "all" else group, _do_phu(c)
	doc = lambda a, b: _cua(c, a, b, by="item", kind=loai)  # noqa: E731
	khoang = [(p["cs"], p["ce"]), (p["ps"], p["pe"])]
	cu = [doc(a, b) for a, b in khoang]
	if not _co(*cu):
		return None
	khong_so, cap = _khong_so(*cu), None
	if khong_so:
		cap = _ls.closed(p["cs"], p["ce"], p["ps"])
		if cap:
			them = [(p["cs"], cap["to"]), (p["ps"], cap["ref_to"])]
			cu2 = [doc(a, b) for a, b in them]
			if _khong_so(*cu2):
				cap = None
			else:
				khoang, cu = khoang + them, cu + cu2
	dk, ts = _dieu_kien(khoang)
	cot = ", ".join(f"SUM(CASE WHEN {d} THEN sii.stock_qty ELSE 0 END)" for d in dk)
	loc = "AND sii.item_group = %(grp)s" if "grp" in p else ""
	rows = frappe.db.sql(
		# stock_qty của dòng trả hàng là số âm → SUM ra số hộp thực bán (như kd.get_top_products).
		f"""SELECT sii.item_code, MAX(sii.item_name), MAX(sii.item_group), {cot}
		FROM `tabSales Invoice Item` sii
		JOIN `tabSales Invoice` si ON si.name = sii.parent
		WHERE si.docstatus = 1 AND {OPENING_FILTER} AND ({" OR ".join(dk)}) {loc}
		GROUP BY sii.item_code""", {**ts, **({"grp": p["grp"]} if "grp" in p else {})})
	n = len(khoang)
	gop = {r[0]: {"item_code": r[0], "item_name": r[1], "item_group": r[2], "old_only": False,
		"so": [flt(x) for x in r[3:3 + n]]} for r in rows}
	for i, w in enumerate(cu):
		for k, v in w["rows"].items():
			if v["placeholder"]:
				continue
			x = gop.setdefault(k, {"item_code": v["item_code"], "item_name": v["item_name"], "item_group": None,
				"old_only": not v["linked"], "so": [0.0] * n})
			x["so"][i] += v["qty"]
	song = [x for x in gop.values() if not x["old_only"]]
	thieu = tuple(sorted(x["item_code"] for x in song if x["item_group"] is None))  # đã khớp, không có dòng hoá đơn nào
	if thieu:
		nhom = dict(frappe.db.sql("SELECT name, item_group FROM `tabItem` WHERE name IN %(n)s", {"n": thieu}))
		for x in song:
			if x["item_group"] is None:
				x["item_group"] = nhom.get(x["item_code"])
	ra = []
	for x in drop_hidden(song) + [x for x in gop.values() if x["old_only"]]:
		so = [_hop(v) for v in x.pop("so")]
		if not (so[0] > 0 or so[1] > 0):
			continue
		row = {**x, "short_name": short_name(x["item_name"]), "qty": flt(so[0]), "qty_sp": flt(so[1]),
			"growth_pct": None if khong_so or x["old_only"] else _tang(so[0], so[1])}
		if cap:
			row.update(qty_closed=flt(so[2]), qty_sp_closed=flt(so[3]),
				growth_closed=None if x["old_only"] else _tang(so[2], so[3]))
		ra.append(row)
	ra.sort(key=lambda r: (r["old_only"], -r["qty"], -r["qty_sp"], r["item_code"]))
	meta = {**meta, "group": group, "item_group": p.get("grp")}
	_ghi_meta(meta, c, {"current": cu[0], "same_period": cu[1]})
	if cap:
		meta["closed"] = _cap_meta(cap)
	return {"rows": ra[:TOI_DA], "meta": meta}


# ─── Hàng Tết: bảng theo khách ───────────────────────────────────────────────
_COT_KHACH = ("this_year", "total_in", "total_return", "last_year", "last_year_out")


def khach_tet(c: dict, channel: str, p: dict, doc, muc_tieu=None) -> tuple | None:
	"""Bảng Hàng Tết theo khách của một kênh (npp / mt) có số cũ → (rows, meta thêm), hoặc None khi không cửa sổ nào
	chạm số cũ. muc_tieu None → dòng của tet.get_npp_growth (last_year = CÙNG KỲ, như method đó); là % mục tiêu → dòng của
	get_npp_detail / get_mt_detail (last_year = cả mùa, last_year_out = cùng kỳ).

	p = tet._params()[1]; doc(channel, p) = tet._customer_rows (số mới). Số cũ: chỉ Hàng Tết, quy ước tháng Tết (bán đến
	mùng 1 tính đủ, không tính hàng trả sau Tết), khách theo kênh HIỆN TẠI. Kỳ so chặn ở mùng 1 Tết năm trước như câu
	SQL của tet.py. Dòng = HỢP của khách có số mới và khách có số cũ: đã khớp → mã + tên đang dùng; chưa khớp → tên cũ,
	customer_id "ls:…", old_only = True, xếp sau.

	Khoá thêm so với hôm nay: old_only ở mọi dòng; ty_closed, ly_closed, growth_closed khi có cặp đủ tháng. growth_pct =
	None khi một trong hai kỳ đem so không so thẳng được, hoặc khách chưa khớp. meta thêm: history (this_year, last_year,
	last_year_out) và closed."""
	c = _do_phu(c)
	cua = lambda a, b: _cua(c, a, b, by="customer", kind="tet", channels=channel, channel_mode="current")  # noqa: E731
	dau, dau_truoc, het_truoc = p["season_start"], p["ly_season_start"], p["ly_season_end"]
	w = {"this_year": cua(dau, p["asof"]), "last_year": cua(dau_truoc, het_truoc),
		"last_year_out": cua(dau_truoc, min(p["ly_asof"], het_truoc))}
	if not _co(*w.values()):
		return None
	khong_so, cap = _khong_so(w["this_year"], w["last_year_out"]), None
	if khong_so:
		cap = _ls.closed(dau, p["asof"], dau_truoc, cap=het_truoc)
		if cap:
			cu2 = cua(dau, cap["to"]), cua(dau_truoc, cap["ref_to"])
			if _khong_so(*cu2):
				cap = None
	cot = _COT_KHACH + (("ty_closed", "ly_closed") if cap else ())
	gop = {}

	def dong(ma, ten, chua_khop):
		return gop.setdefault(ma, {"customer": ten, "customer_id": ma, "old_only": chua_khop, **dict.fromkeys(cot, 0.0)})

	def cong(cua_so, *cac_cot):
		"""cac_cot: (cột của dòng, số của số cũ)"""
		for ma, v in cua_so["rows"].items():
			x = dong(ma, v["customer_name"], not v["linked"])
			for k, so in cac_cot:
				x[k] += v[so]

	for r in doc(channel, p):
		x = dong(r.customer, r.customer_name or r.customer, False)
		for k in _COT_KHACH:
			x[k] += flt(r[k])
	cong(w["this_year"], ("this_year", "net"), ("total_in", "sales"), ("total_return", "returns"))
	cong(w["last_year"], ("last_year", "net"))
	cong(w["last_year_out"], ("last_year_out", "net"))
	if cap:
		for r in doc(channel, dict(p, asof=cap["to"], ly_season_end=cap["ref_to"], ly_asof=cap["ref_to"])):
			x = dong(r.customer, r.customer_name or r.customer, False)
			x["ty_closed"] += flt(r.this_year)
			x["ly_closed"] += flt(r.last_year_out)
		cong(cu2[0], ("ty_closed", "net"))
		cong(cu2[1], ("ly_closed", "net"))
	rows = []
	for x in sorted(gop.values(), key=lambda x: (x["old_only"], -x["this_year"], -x["last_year_out"], x["customer_id"])):
		nay, tin, tret, ly, ly_out = (x[k] for k in _COT_KHACH)
		row = {k: x[k] for k in ("customer", "customer_id", "old_only", "this_year")}
		if muc_tieu is None:
			if not (nay or ly_out):
				continue
			row["last_year"] = ly_out
		elif not any((ly, nay, tin, tret)):
			continue
		else:
			row.update(last_year=ly, last_year_target=round(ly * (1 + muc_tieu / 100), 0), last_year_out=ly_out,
				total_in=tin, total_return=tret, return_pct=pct(tret, tin))
		row["growth_pct"] = None if khong_so or x["old_only"] else _tang(nay, ly_out)
		if cap:
			row.update(ty_closed=x["ty_closed"], ly_closed=x["ly_closed"],
				growth_closed=None if x["old_only"] else _tang(x["ty_closed"], x["ly_closed"]))
		rows.append(row)
	meta = {}
	_ghi_meta(meta, c, w)
	if cap:
		meta["closed"] = _cap_meta(cap)
	return rows, meta


# ─── Hàng Tết: bảng mã hàng ──────────────────────────────────────────────────
def ma_tet(c: dict, goc, p: dict) -> dict:
	"""tet.get_items: các mã bán mùa này như hôm nay, thêm ly_net_boxes = số hộp thực bán của mã đó CẢ mùa trước (số cũ +
	số mới, đến mùng 1 Tết): một con số khi có mã cũ khớp vào mã này hoặc mã có dòng hoá đơn mùa trước; None khi không
	có gì nối tới (màn ghi "—", không phải 0). meta.history.ly_boxes_all = số hộp mùa trước của MỌI mã Hàng Tết (kể cả
	mã không bán mùa này và mã cũ chưa khớp), trừ mã đang ẩn khỏi báo cáo. Chỉ mùa ĐANG XEM nằm ở số cũ (số cũ bắt đầu sau
	mùa trước) → vẫn có meta.history để màn ghi rõ bảng thiếu phần đó, còn mùa trước thì không: ly_boxes_all None, dòng
	không có ly_net_boxes."""
	res, c = goc(), _do_phu(c)
	w = _cua(c, p["ly_season_start"], p["ly_season_end"], by="item", kind="tet")
	nay = _cua(c, p["season_start"], p["asof"], kind="tet")
	if not _co(w, nay):
		return res
	_ghi_meta(res["meta"], c, {"this_year": nay, "last_year": w})
	res["meta"]["history"]["ly_boxes_all"] = None
	if not w["used"]:
		return res
	truoc = {r[0]: flt(r[1]) for r in frappe.db.sql(f"""SELECT sii.item_code, SUM(sii.stock_qty)
		FROM `tabSales Invoice Item` sii
		JOIN `tabSales Invoice` si ON si.name = sii.parent
		WHERE si.docstatus = 1 AND {OPENING_FILTER} AND sii.item_group = %(tet_group)s
			AND si.posting_date BETWEEN %(ly_season_start)s AND %(ly_season_end)s
		GROUP BY sii.item_code""", {k: p[k] for k in ("tet_group", "ly_season_start", "ly_season_end")})}
	noi = {k for k, v in _ls.labels("item").items() if v["linked"]}
	an = hidden_items()
	for r in res["rows"]:
		ma = r["item_code"]
		cu = w["rows"].get(ma)
		r["ly_net_boxes"] = _hop((cu["qty"] if cu else 0) + truoc.get(ma, 0)) if ma in noi or ma in truoc else None
	ca_mua = sum(v["qty"] for k, v in w["rows"].items() if not (v["linked"] and k in an))
	ca_mua += sum(v for k, v in truoc.items() if k not in an)
	res["meta"]["history"]["ly_boxes_all"] = _hop(ca_mua)
	return res

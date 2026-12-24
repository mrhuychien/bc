# -*- coding: utf-8 -*-
"""bc.api.kd — Báo cáo Kinh doanh tổng quát (port từ các Query Report "Dashboard KD *").

Mọi method: _guard("<mảng>") dòng đầu, tham số `refresh`, trả {rows, meta} — riêng
get_daily_report (màn Theo ngày) trả báo cáo tháng {meta, totals, days, channel_days,
channel_totals, cum, customers}. Mốc thời gian do fy_range() tính ở Python
(period-aligned: năm nay đến hôm nay vs cùng kỳ năm trước cùng số ngày; get_daily_report
so tháng trước cùng số ngày). Doanh số loại opening; trả hàng = hoá đơn is_return=1
(giá trị âm trên ERPNext → đổi dấu thành số dương ở cột `returns`).

hist=1 (get_summary, get_channels, get_monthly, get_top_products): xin ghép số hệ thống cũ — chỉ có tác dụng khi đã nạp
số cũ và "Dùng trong báo cáo" ở màn Nạp số hệ thống cũ đang bật; phần ghép và các khoá thêm nằm ở bc.api._ls_kd. Không
thì mọi method chạy đúng câu truy vấn, khoá cache và payload như trước khi có số cũ.
hist=1 ở get_provinces, get_item_groups, get_top_customers: xin thêm kỳ so sánh (cùng kỳ, cả năm ngoái, tăng trưởng) — số
hệ thống cũ + hoá đơn khi số cũ đang được dùng, không thì chỉ hoá đơn; cũng dựng ở bc.api._ls_kd.

[VERIFY port] SQL dưới đây dựng theo mô tả cột của 15 report (SPEC bảng 3) vì phiên
build không truy cập được site. Trước khi nghiệm thu chạy:
  bench --site <site> execute bc.scripts.dump_report_sql.run      # lưu SQL gốc → docs/report-sql/
rồi so từng điều kiện (kênh, tỉnh, loại trả hàng) và chạy bc.scripts.compare_reports.
"""

from __future__ import annotations

import frappe
from frappe.utils import add_months, cint, flt, get_first_day, get_last_day, getdate

from bc.api import _ls_kd
from bc.api._common import (
	CHANNEL_LABELS,
	OPENING_FILTER,
	SI_AMOUNT,
	SII_AMOUNT,
	_guard,
	channel_map,
	channel_of,
	drop_hidden,
	forget_cached,
	fy_label,
	fy_range,
	growth,
	iso,
	iso_dict,
	pct,
	run_cached,
	short_name,
	tet_group,
	tet_season,
	traditional_group,
)

PERIODS = ("current", "same_period", "last_year")


def _fy_params():
	fy = fy_range()
	return fy, dict(fy)


def _period_sums_by_group() -> tuple[dict, dict]:
	"""{customer_group: {period: {sales, returns}}} cho 3 kỳ trong 1 lượt quét."""
	fy, p = _fy_params()
	rows = frappe.db.sql(
		# SQL thay ORM: tổng có điều kiện 3 kỳ × bán/trả trong 1 lượt quét hoá đơn.
		f"""
		SELECT si.customer_group AS grp,
			SUM(CASE WHEN si.posting_date BETWEEN %(fy_start)s AND %(to_date)s AND si.is_return = 0 THEN {SI_AMOUNT} ELSE 0 END) AS cur_s,
			SUM(CASE WHEN si.posting_date BETWEEN %(fy_start)s AND %(to_date)s AND si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END) AS cur_r,
			SUM(CASE WHEN si.posting_date BETWEEN %(sp_start)s AND %(sp_end)s AND si.is_return = 0 THEN {SI_AMOUNT} ELSE 0 END) AS sp_s,
			SUM(CASE WHEN si.posting_date BETWEEN %(sp_start)s AND %(sp_end)s AND si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END) AS sp_r,
			SUM(CASE WHEN si.posting_date BETWEEN %(ly_start)s AND %(ly_end)s AND si.is_return = 0 THEN {SI_AMOUNT} ELSE 0 END) AS ly_s,
			SUM(CASE WHEN si.posting_date BETWEEN %(ly_start)s AND %(ly_end)s AND si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END) AS ly_r
		FROM `tabSales Invoice` si
		WHERE si.docstatus = 1 AND {OPENING_FILTER}
		  AND si.posting_date BETWEEN %(ly_start)s AND %(to_date)s
		GROUP BY si.customer_group
		""",
		p,
		as_dict=True,
	)
	out = {}
	for r in rows:
		out[r.grp or ""] = {
			"current": {"sales": flt(r.cur_s), "returns": flt(r.cur_r)},
			"same_period": {"sales": flt(r.sp_s), "returns": flt(r.sp_r)},
			"last_year": {"sales": flt(r.ly_s), "returns": flt(r.ly_r)},
		}
	return out, fy


def _finish(sales, returns) -> dict:
	sales, returns = flt(sales), flt(returns)
	return {"sales": sales, "returns": returns, "net": sales - returns, "return_rate": pct(returns, sales)}


def _fy_meta(fy) -> dict:
	m = iso_dict(fy)
	m["label"] = fy_label(fy)
	return m


@frappe.whitelist()
def get_summary(refresh=0, hist=0):
	"""4 thẻ tổng quan: doanh số / trả về / thực bán / tỷ lệ trả × 3 kỳ.

	rows: [{period: current|same_period|last_year, sales, returns, net, return_rate}]
	"""
	_guard("tong-quan")

	def build():
		by_group, fy = _period_sums_by_group()
		rows = []
		for period in PERIODS:
			s = sum(v[period]["sales"] for v in by_group.values())
			r = sum(v[period]["returns"] for v in by_group.values())
			rows.append({"period": period, **_finish(s, r)})
		cur, sp = rows[0], rows[1]
		return {"rows": rows, "meta": {"fy": _fy_meta(fy),
			"growth": {k: growth(cur[k], sp[k]) for k in ("sales", "returns", "net")}}}

	c = _ls_kd.dung(hist)
	if c:
		return run_cached("kd.get_summary", _ls_kd.khoa(c), lambda: _ls_kd.tong_quan(c, build), refresh)
	return run_cached("kd.get_summary", {}, build, refresh)


@frappe.whitelist()
def get_channels(refresh=0, hist=0):
	"""Doanh số theo kênh (NPP/MT/Du lịch/Khác) × 3 kỳ.

	rows: [{period, channel, channel_key, sales, returns, net, return_rate}]
	"""
	_guard("tong-quan")

	def build():
		by_group, fy = _period_sums_by_group()
		agg = {(p, k): [0.0, 0.0] for p in PERIODS for k in CHANNEL_LABELS}
		for grp, periods in by_group.items():
			k = channel_of(grp)
			for p in PERIODS:
				agg[(p, k)][0] += periods[p]["sales"]
				agg[(p, k)][1] += periods[p]["returns"]
		rows = [{"period": p, "channel": CHANNEL_LABELS[k], "channel_key": k, **_finish(*agg[(p, k)])}
			for p in PERIODS for k in CHANNEL_LABELS]
		return {"rows": rows, "meta": {"fy": _fy_meta(fy)}}

	c = _ls_kd.dung(hist)
	if c:
		return run_cached("kd.get_channels", _ls_kd.khoa(c), lambda: _ls_kd.kenh(c, build), refresh)
	return run_cached("kd.get_channels", {}, build, refresh)


@frappe.whitelist()
def get_daily(year=None, month=None, refresh=0):
	"""Doanh số theo ngày của 1 tháng (mặc định tháng hiện tại) — tải 1 tháng/lần.

	rows: [{date, sales, returns, orders, return_orders}] (chỉ ngày có phát sinh)
	"""
	_guard("ngay")
	today = getdate()
	year, month = cint(year) or today.year, cint(month) or today.month
	if not (1 <= month <= 12 and 2000 <= year <= 2100):
		frappe.throw("Tháng/năm không hợp lệ")
	start = getdate(f"{year:04d}-{month:02d}-01")
	end = frappe.utils.get_last_day(start)

	def build():
		rows = frappe.db.sql(
			# SQL thay ORM: GROUP BY ngày + đếm đơn bán/trả trong 1 truy vấn.
			f"""
			SELECT si.posting_date AS date,
				SUM(CASE WHEN si.is_return = 0 THEN {SI_AMOUNT} ELSE 0 END) AS sales,
				SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END) AS returns,
				SUM(CASE WHEN si.is_return = 0 THEN 1 ELSE 0 END) AS orders,
				SUM(CASE WHEN si.is_return = 1 THEN 1 ELSE 0 END) AS return_orders
			FROM `tabSales Invoice` si
			WHERE si.docstatus = 1 AND {OPENING_FILTER}
			  AND si.posting_date BETWEEN %(start)s AND %(end)s
			GROUP BY si.posting_date ORDER BY si.posting_date
			""",
			{"start": start, "end": end},
			as_dict=True,
		)
		return {
			"rows": [{"date": iso(r.date), "sales": flt(r.sales), "returns": flt(r.returns),
				"orders": cint(r.orders), "return_orders": cint(r.return_orders)} for r in rows],
			"meta": {"year": year, "month": month, "start": iso(start), "end": iso(end)},
		}

	return run_cached("kd.get_daily", {"y": year, "m": month}, build, refresh)


@frappe.whitelist()
def get_orders(date=None, refresh=0):
	"""Danh sách hoá đơn bán/trả của 1 ngày.

	rows: [{name, customer, customer_name, channel, amount, is_return, posting_time}]
	"""
	_guard("ngay")
	d = getdate(date or getdate())

	def build():
		rows = frappe.db.sql(
			f"""
			SELECT si.name, si.customer, si.customer_name, si.customer_group,
				{SI_AMOUNT} AS amount, si.is_return, si.posting_time
			FROM `tabSales Invoice` si
			WHERE si.docstatus = 1 AND {OPENING_FILTER} AND si.posting_date = %(d)s
			ORDER BY si.posting_time DESC, si.name DESC
			""",
			{"d": d},
			as_dict=True,
		)
		return {
			"rows": [{"name": r.name, "customer": r.customer, "customer_name": r.customer_name or r.customer,
				"channel": CHANNEL_LABELS[channel_of(r.customer_group)], "amount": abs(flt(r.amount)),
				"is_return": cint(r.is_return), "posting_time": str(r.posting_time or "")[:5]} for r in rows],
			"meta": {"date": iso(d)},
		}

	return run_cached("kd.get_orders", {"d": iso(d)}, build, refresh)


def _pos_zero(v):
	"""-0.0 → 0.0 (tỷ lệ âm rất nhỏ làm tròn ra số 0 âm; JSON giữ dấu và màn sẽ hiện "-0,0 %")."""
	return v + 0.0 if v is not None else None


def _growth_abs(cur, prev):
	"""% tăng trưởng chia TRỊ TUYỆT ĐỐI của kỳ trước (kỳ trước âm vẫn ra đúng dấu), 1 số lẻ; None khi kỳ trước = 0.

	Khác `_common.growth` (chia số có dấu): giữ đúng cách tính của tab "Theo ngày" bên app kd."""
	p = flt(prev)
	if not p:
		return None
	return _pos_zero(round((flt(cur) - p) / abs(p) * 100, 1))


@frappe.whitelist()
def get_daily_report(year=None, month=None, channel=None, refresh=0):
	"""Báo cáo "Theo ngày" của 1 tháng (mặc định tháng hiện tại): tổng tháng, từng ngày, theo kênh, theo khách,
	luỹ kế thực bán so tháng trước — cùng số với tab "Theo ngày" của app kd (`get_daily_sales`), tên khoá và dấu
	theo quy ước của bc: sales = bán ra, returns = trả về (số DƯƠNG), net = sales − returns.

	channel: "" (tất cả) | npp | mt | dulich | showroom | khac — lọc totals / days / cum / customers; khối phân tách
	kênh (days[].channels, channel_days, channel_totals) LUÔN đủ mọi kênh để so tỷ trọng.
	So cùng kỳ: ngày 1..cmp_days của tháng này với ngày 1..cmp_days của tháng trước (cmp_days = số ngày đã qua,
	không vượt số ngày của tháng trước). Tổng tháng cộng mọi ngày có hoá đơn (kể cả hoá đơn ghi ngày sau hôm nay);
	best_day và cum.cur chỉ xét ngày đã qua.

	{meta, totals, days: [mọi ngày của tháng], channel_days, channel_totals, cum: {cur, prev},
	 customers: [một dòng / (ngày, khách)]}
	"""
	_guard("ngay")
	if channel is None or channel == "":
		channel = None
	elif not isinstance(channel, str) or channel not in CHANNEL_LABELS:
		frappe.throw("Kênh không hợp lệ")
	today = getdate()
	year, month = cint(year) or today.year, cint(month) or today.month
	if not (1 <= month <= 12 and 2000 <= year <= 2100):
		frappe.throw("Tháng/năm không hợp lệ")
	start = getdate(f"{year:04d}-{month:02d}-01")
	end = get_last_day(start)

	def build():
		days_total = end.day
		if start <= today <= end:
			days_passed, is_current = today.day, True
		elif today > end:
			days_passed, is_current = days_total, False
		else:
			days_passed, is_current = 0, False  # tháng chưa bắt đầu
		prev_start = get_first_day(add_months(start, -1))
		prev_end = get_last_day(prev_start)
		cmap = channel_map()

		def kenh(grp):
			return cmap.get(grp or "", "khac")

		def chon(key):
			return channel is None or key == channel

		rows = frappe.db.sql(
			# SQL thay ORM: 1 lượt quét tháng, gộp ngày × nhóm khách × khách; lọc kênh ở Python (khối phân tách kênh
			# cần đủ mọi kênh). KHÔNG ORDER BY — cùng thứ tự dòng với truy vấn của app kd (kênh của dòng ngày × khách
			# có hai nhóm lấy theo dòng đọc sau).
			f"""
			SELECT si.posting_date AS d, si.customer_group AS grp, si.customer AS cust,
				SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END) AS sales,
				SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END) AS returns,
				SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE 1 END) AS orders,
				SUM(CASE WHEN si.is_return = 1 THEN 1 ELSE 0 END) AS return_orders
			FROM `tabSales Invoice` si
			WHERE si.docstatus = 1 AND {OPENING_FILTER}
			  AND si.posting_date BETWEEN %(start)s AND %(end)s
			GROUP BY si.posting_date, si.customer_group, si.customer
			""",
			{"start": start, "end": end},
			as_dict=True,
		)
		day_nums = range(1, days_total + 1)
		ch_keys = list(CHANNEL_LABELS)
		d_sales = {d: 0.0 for d in day_nums}
		d_ret = {d: 0.0 for d in day_nums}
		d_orders = {d: 0 for d in day_nums}
		d_ret_orders = {d: 0 for d in day_nums}
		d_buyers = {d: set() for d in day_nums}
		ch_day = {k: [0.0] * days_total for k in ch_keys}
		ch_tot = {k: {"sales": 0.0, "returns": 0.0} for k in ch_keys}
		cust_day: dict = {}  # (ngày, khách) → dòng gộp
		buyers: set = set()
		for r in rows:
			day = getdate(r.d).day
			key = kenh(r.grp)
			s, rt = flt(r.sales), flt(r.returns)
			# Phân tách kênh: luôn đủ mọi kênh (không áp bộ lọc).
			ch_day[key][day - 1] += s
			ch_tot[key]["sales"] += s
			ch_tot[key]["returns"] += rt
			if not chon(key):
				continue
			d_sales[day] += s
			d_ret[day] += rt
			d_orders[day] += cint(r.orders)
			d_ret_orders[day] += cint(r.return_orders)
			if cint(r.orders):  # chỉ khách có hoá đơn BÁN mới tính là "mua"
				d_buyers[day].add(r.cust)
				buyers.add(r.cust)
			ck = (iso(r.d), r.cust)
			a = cust_day.setdefault(ck, {"date": ck[0], "customer": r.cust, "channel": key,
				"sales": 0.0, "returns": 0.0, "orders": 0, "return_orders": 0})
			a["sales"] += s
			a["returns"] += rt
			a["orders"] += cint(r.orders)
			a["return_orders"] += cint(r.return_orders)
			a["channel"] = key

		# Tháng trước, xếp theo ngày-trong-tháng (cùng bộ lọc kênh).
		prev_rows = frappe.db.sql(
			f"""
			SELECT si.posting_date AS d, si.customer_group AS grp,
				SUM(CASE WHEN si.is_return = 1 THEN 0 ELSE {SI_AMOUNT} END) AS sales,
				SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END) AS returns
			FROM `tabSales Invoice` si
			WHERE si.docstatus = 1 AND {OPENING_FILTER}
			  AND si.posting_date BETWEEN %(start)s AND %(end)s
			GROUP BY si.posting_date, si.customer_group
			""",
			{"start": prev_start, "end": prev_end},
			as_dict=True,
		)
		prev_days = prev_end.day
		p_sales = [0.0] * prev_days
		p_net = [0.0] * prev_days
		for r in prev_rows:
			if not chon(kenh(r.grp)):
				continue
			i = getdate(r.d).day - 1
			p_sales[i] += flt(r.sales)
			p_net[i] += flt(r.sales) - flt(r.returns)

		days = []
		for d in day_nums:
			dt = start.replace(day=d)
			days.append({
				"date": iso(dt), "day": d, "weekday": dt.weekday(),  # 0 = Thứ Hai … 6 = Chủ nhật
				"sales": d_sales[d], "returns": d_ret[d], "net": d_sales[d] - d_ret[d],
				"orders": d_orders[d], "return_orders": d_ret_orders[d], "buyers": len(d_buyers[d]),
				"channels": {k: ch_day[k][d - 1] for k in ch_keys if ch_day[k][d - 1]},
				"future": d > days_passed,
			})

		sales = sum(d_sales.values())  # cả tháng, kể cả hoá đơn ghi ngày sau hôm nay
		returns = sum(d_ret.values())
		cmp_days = min(days_passed, prev_days)  # so cùng số ngày, không vượt độ dài tháng trước
		prev_sales_aligned = sum(p_sales[:cmp_days])
		prev_net_aligned = sum(p_net[:cmp_days])
		cur_sales_aligned = sum(d_sales[d] for d in day_nums if d <= cmp_days)
		cur_net_aligned = sum(d_sales[d] - d_ret[d] for d in day_nums if d <= cmp_days)
		best = max((x for x in days if not x["future"]), key=lambda x: x["sales"], default=None)
		totals = {
			"sales": sales, "returns": returns, "net": sales - returns,
			"return_rate_pct": _pos_zero(round(returns / sales * 100, 2)) if sales else None,
			"orders": sum(d_orders.values()), "return_orders": sum(d_ret_orders.values()),
			"buyers": len(buyers),
			"selling_days": sum(1 for d in day_nums if d_sales[d] > 0),
			"avg_per_day": (sales / days_passed) if days_passed else None,
			"run_rate": (sales / days_passed * days_total) if is_current else None,  # ước cả tháng
			"prev_sales_aligned": prev_sales_aligned,
			"prev_net_aligned": prev_net_aligned,
			"sales_growth_pct": _growth_abs(cur_sales_aligned, prev_sales_aligned),
			"net_growth_pct": _growth_abs(cur_net_aligned, prev_net_aligned),
			"best_day": ({"date": best["date"], "weekday": best["weekday"], "sales": best["sales"]}
				if best and best["sales"] > 0 else None),
		}

		# Luỹ kế thực bán: tháng này (tới ngày đã qua) và tháng trước (đủ tháng).
		cum_cur, acc = [], 0.0
		for d in day_nums:
			if d > days_passed:
				cum_cur.append(None)
			else:
				acc += d_sales[d] - d_ret[d]
				cum_cur.append(acc)
		cum_prev, acc = [], 0.0
		for v in p_net:
			acc += v
			cum_prev.append(acc)

		all_sales = sum(v["sales"] for v in ch_tot.values())
		channel_totals = [
			{"key": k, "label": label, "sales": ch_tot[k]["sales"], "returns": ch_tot[k]["returns"],
				"net": ch_tot[k]["sales"] - ch_tot[k]["returns"],
				"share_pct": _pos_zero(pct(ch_tot[k]["sales"], all_sales))}
			for k, label in CHANNEL_LABELS.items()
		]

		# Tên khách theo hồ sơ khách hiện tại (1 câu IN); khách không còn hồ sơ → hiện mã.
		codes = tuple({v["customer"] for v in cust_day.values() if v["customer"]})
		names = dict(frappe.db.sql("SELECT name, customer_name FROM `tabCustomer` WHERE name IN %(codes)s",
			{"codes": codes})) if codes else {}
		customers = []
		for v in cust_day.values():
			v["customer_name"] = names.get(v["customer"]) or v["customer"]
			customers.append(v)

		return {
			"meta": {"year": year, "month": month, "start": iso(start), "end": iso(end), "today": iso(today),
				"days_total": days_total, "days_passed": days_passed, "is_current": is_current,
				"cmp_days": cmp_days,  # số ngày đầu tháng THỰC SỰ đem so với tháng trước
				"prev_year": prev_start.year, "prev_month": prev_start.month,
				"prev_label": f"T{prev_start.month}/{prev_start.year}",
				"channel": channel, "channels": [{"key": k, "label": label} for k, label in CHANNEL_LABELS.items()]},
			"totals": totals,
			"days": days,
			"channel_days": {"keys": ch_keys, "sales": ch_day},
			"channel_totals": channel_totals,
			"cum": {"cur": cum_cur, "prev": cum_prev},
			"customers": customers,
		}

	# Khoá cache có kênh và "hôm nay": số đổi theo bộ lọc và theo số ngày đã qua.
	params = {"y": year, "m": month, "k": channel or "", "d": iso(today)}
	if cint(refresh):
		# ↻ ở một bộ lọc kênh: bỏ luôn bản cache của các bộ lọc kênh khác cùng tháng — bản nào cũng mang khối phân tách
		# kênh của cùng dữ liệu, để lại thì đổi bộ lọc ngay sau ↻ sẽ thấy bảng kênh cũ trái với bảng vừa xem.
		for k in ("", *CHANNEL_LABELS):
			forget_cached("kd.get_daily_report", {**params, "k": k})
	return run_cached("kd.get_daily_report", params, build, refresh)


@frappe.whitelist()
def get_item_groups(refresh=0, hist=0):
	"""Doanh số bán ra theo ngành hàng (item_group dòng hoá đơn), năm TC đến hôm nay.

	rows: [{item_group, amount}] giảm dần; hist=1 thêm cùng kỳ, cả năm ngoái, tăng trưởng, và xếp theo nhóm hiện tại của mã
	hàng thay cho nhóm ghi trên hoá đơn (_ls_kd.nganh_hang)
	"""
	_guard("tong-quan")

	def build():
		fy, p = _fy_params()
		rows = frappe.db.sql(
			f"""
			SELECT sii.item_group, SUM({SII_AMOUNT}) AS amount
			FROM `tabSales Invoice Item` sii
			JOIN `tabSales Invoice` si ON si.name = sii.parent
			WHERE si.docstatus = 1 AND {OPENING_FILTER} AND si.is_return = 0
			  AND si.posting_date BETWEEN %(fy_start)s AND %(to_date)s
			GROUP BY sii.item_group ORDER BY amount DESC
			""",
			p,
			as_dict=True,
		)
		return {"rows": [{"item_group": r.item_group or "Khác", "amount": flt(r.amount)} for r in rows],
			"meta": {"fy": _fy_meta(fy)}}

	if cint(hist):
		c = _ls_kd.dung(hist)
		return run_cached("kd.get_item_groups", _ls_kd.khoa(c), lambda: _ls_kd.nganh_hang(c, _fy_meta(fy_range())), refresh)
	return run_cached("kd.get_item_groups", {}, build, refresh)


@frappe.whitelist()
def get_top_customers(limit=8, refresh=0, hist=0):
	"""Top khách hàng theo doanh số bán ra năm TC đến hôm nay.

	rows: [{customer, customer_id, amount}]; hist=1 thêm cùng kỳ, cả năm ngoái, tăng trưởng và ref_rows (_ls_kd.khach_dau)
	"""
	_guard("tong-quan")
	limit = min(max(cint(limit) or 8, 1), 50)

	def build():
		fy, p = _fy_params()
		p["limit"] = limit
		rows = frappe.db.sql(
			f"""
			SELECT si.customer AS customer_id, MAX(si.customer_name) AS customer, SUM({SI_AMOUNT}) AS amount
			FROM `tabSales Invoice` si
			WHERE si.docstatus = 1 AND {OPENING_FILTER} AND si.is_return = 0
			  AND si.posting_date BETWEEN %(fy_start)s AND %(to_date)s
			GROUP BY si.customer ORDER BY amount DESC LIMIT %(limit)s
			""",
			p,
			as_dict=True,
		)
		return {"rows": [{"customer": r.customer or r.customer_id, "customer_id": r.customer_id,
			"amount": flt(r.amount)} for r in rows], "meta": {"fy": _fy_meta(fy), "limit": limit}}

	if cint(hist):
		c = _ls_kd.dung(hist)
		return run_cached("kd.get_top_customers", _ls_kd.khoa(c, limit=limit),
			lambda: _ls_kd.khach_dau(c, _fy_meta(fy_range()), limit), refresh)
	return run_cached("kd.get_top_customers", {"limit": limit}, build, refresh)


@frappe.whitelist()
def get_monthly(refresh=0, hist=0):
	"""Doanh số 12 tháng năm TC (T{fy_start_month} → …): năm nay và năm trước.

	rows: [{period: current|last_year, month (1-12), fy_month (1-12, tháng đầu năm TC = 1),
	        sales, returns}]
	"""
	_guard("thang")

	def build():
		fy, p = _fy_params()
		start_m = fy["fy_start"].month
		rows = frappe.db.sql(
			# SQL thay ORM: GROUP BY năm-tháng 2 năm TC trong 1 truy vấn.
			f"""
			SELECT CASE WHEN si.posting_date >= %(fy_start)s THEN 'current' ELSE 'last_year' END AS period,
				MONTH(si.posting_date) AS month,
				SUM(CASE WHEN si.is_return = 0 THEN {SI_AMOUNT} ELSE 0 END) AS sales,
				SUM(CASE WHEN si.is_return = 1 THEN -{SI_AMOUNT} ELSE 0 END) AS returns
			FROM `tabSales Invoice` si
			WHERE si.docstatus = 1 AND {OPENING_FILTER}
			  AND si.posting_date BETWEEN %(ly_start)s AND %(to_date)s
			GROUP BY period, month
			""",
			p,
			as_dict=True,
		)
		got = {(r.period, cint(r.month)): r for r in rows}
		out = []
		for period in ("current", "last_year"):
			for i in range(12):
				m = (start_m - 1 + i) % 12 + 1
				r = got.get((period, m))
				out.append({"period": period, "month": m, "fy_month": i + 1,
					"sales": flt(r.sales) if r else 0.0, "returns": flt(r.returns) if r else 0.0})
		return {"rows": out, "meta": {"fy": _fy_meta(fy)}}

	c = _ls_kd.dung(hist)
	if c:
		return run_cached("kd.get_monthly", _ls_kd.khoa(c), lambda: _ls_kd.thang(c, build), refresh)
	return run_cached("kd.get_monthly", {}, build, refresh)


@frappe.whitelist()
def get_provinces(refresh=0, hist=0):
	"""Doanh số bán ra theo tỉnh (chuẩn hoá 34 tỉnh), năm TC đến hôm nay.

	rows: [{province, sales, pct}] giảm dần; pct = % tổng doanh số. hist=1 thêm cùng kỳ, cả năm ngoái, tăng trưởng (_ls_kd.tinh)
	"""
	_guard("tinh-thanh")
	from bc.api import _provinces

	def build():
		fy, p = _fy_params()
		col = _provinces.province_column()
		agg: dict[str, float] = {}
		if col:
			rows = frappe.db.sql(
				# col ∈ whitelist PROV_COLUMNS — không phải input người dùng.
				f"""
				SELECT si.`{col}` AS prov, MAX(si.customer_name) AS cname, SUM({SI_AMOUNT}) AS sales
				FROM `tabSales Invoice` si
				WHERE si.docstatus = 1 AND {OPENING_FILTER} AND si.is_return = 0
				  AND si.posting_date BETWEEN %(fy_start)s AND %(to_date)s
				GROUP BY si.`{col}`
				""",
				p,
				as_dict=True,
			)
			for r in rows:
				k = _provinces.resolve(r.prov)
				agg[k] = agg.get(k, 0.0) + flt(r.sales)
		else:
			rows = frappe.db.sql(
				f"""
				SELECT c.territory, c.customer_name, SUM({SI_AMOUNT}) AS sales
				FROM `tabSales Invoice` si
				LEFT JOIN `tabCustomer` c ON c.name = si.customer
				WHERE si.docstatus = 1 AND {OPENING_FILTER} AND si.is_return = 0
				  AND si.posting_date BETWEEN %(fy_start)s AND %(to_date)s
				GROUP BY si.customer, c.territory, c.customer_name
				""",
				p,
				as_dict=True,
			)
			for r in rows:
				k = _provinces.resolve(None, r.territory, r.customer_name)
				agg[k] = agg.get(k, 0.0) + flt(r.sales)
		total = sum(agg.values())
		out = sorted(({"province": k, "sales": v, "pct": pct(v, total)} for k, v in agg.items()),
			key=lambda x: x["sales"], reverse=True)
		return {"rows": out, "meta": {"fy": _fy_meta(fy), "source": col or "customer.territory", "total": total}}

	if cint(hist):
		c = _ls_kd.dung(hist)
		return run_cached("kd.get_provinces", _ls_kd.khoa(c), lambda: _ls_kd.tinh(c, _fy_meta(fy_range())), refresh)
	return run_cached("kd.get_provinces", {}, build, refresh)


@frappe.whitelist()
def get_top_products(group="all", refresh=0, hist=0):
	"""Top sản phẩm theo số hộp (đơn vị kho, đã trừ trả) — lọc theo item_group.

	group: all | tet | traditional. tet dùng mùa Tết (season_start → asof, so cùng kỳ
	mùa trước theo BC Settings.tet_compare_mode); còn lại dùng năm TC vs cùng kỳ.
	rows: [{item_code, item_name, short_name, item_group, qty, qty_sp, growth_pct}]
	"""
	_guard("san-pham")
	if group not in ("all", "tet", "traditional"):
		frappe.throw("Nhóm không hợp lệ")
	c = _ls_kd.dung(hist)

	def build():
		params: dict = {}
		group_sql = ""
		if group == "tet":
			s = tet_season()
			params.update(cs=s["season_start"], ce=s["asof"], ps=s["ly_season_start"], pe=s["ly_asof"])
			meta = {"window": "tet", "tet_year": s["tet_year"], "compare_mode": s["compare_mode"],
				**{k: iso(v) for k, v in params.items()}}
			params["grp"] = tet_group()
			group_sql = "AND sii.item_group = %(grp)s"
		else:
			fy = fy_range()
			params.update(cs=fy["fy_start"], ce=fy["to_date"], ps=fy["sp_start"], pe=fy["sp_end"])
			meta = {"window": "fy", **{k: iso(v) for k, v in params.items()}}
			if group == "traditional":
				params["grp"] = traditional_group()
				group_sql = "AND sii.item_group = %(grp)s"
		ghep = _ls_kd.san_pham(c, group, params, meta) if c else None
		if ghep:
			return ghep
		rows = frappe.db.sql(
			# stock_qty của dòng trả hàng là số âm → SUM ra số hộp thực bán.
			f"""
			SELECT sii.item_code, MAX(sii.item_name) AS item_name, MAX(sii.item_group) AS item_group,
				SUM(CASE WHEN si.posting_date BETWEEN %(cs)s AND %(ce)s THEN sii.stock_qty ELSE 0 END) AS qty,
				SUM(CASE WHEN si.posting_date BETWEEN %(ps)s AND %(pe)s THEN sii.stock_qty ELSE 0 END) AS qty_sp
			FROM `tabSales Invoice Item` sii
			JOIN `tabSales Invoice` si ON si.name = sii.parent
			WHERE si.docstatus = 1 AND {OPENING_FILTER}
			  AND (si.posting_date BETWEEN %(cs)s AND %(ce)s OR si.posting_date BETWEEN %(ps)s AND %(pe)s)
			  {group_sql}
			GROUP BY sii.item_code
			HAVING qty > 0 OR qty_sp > 0
			ORDER BY qty DESC
			LIMIT 300
			""",
			params,
			as_dict=True,
		)
		meta["group"] = group
		meta["item_group"] = params.get("grp")
		rows = drop_hidden(rows)  # mã admin đã ẩn khỏi báo cáo
		return {"rows": [{"item_code": r.item_code, "item_name": r.item_name, "short_name": short_name(r.item_name),
			"item_group": r.item_group, "qty": flt(r.qty), "qty_sp": flt(r.qty_sp),
			"growth_pct": growth(r.qty, r.qty_sp)} for r in rows], "meta": meta}

	return run_cached("kd.get_top_products", _ls_kd.khoa(c, group=group) if c else {"group": group}, build, refresh)

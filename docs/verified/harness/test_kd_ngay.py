"""Kinh doanh › Theo ngày: bc.api.kd.get_daily_report = tab "Theo ngày" của app kd (pkd.api.daily.get_daily_sales).

Ba lớp kiểm trên MariaDB thật:
1. Số TÍNH TAY trên hoá đơn chèn thật (tháng hiện tại / đã qua / tương lai / trống, từng bộ lọc kênh, hoá đơn trả, opening /
   nháp / huỷ, hoá đơn ghi ngày sau hôm nay, cmp_days khi tháng trước ngắn / dài hơn, kỳ trước âm / bằng 0, khách hai nhóm
   cùng ngày, khách chỉ trả, nhóm ngoài mọi cây, tên khách theo hồ sơ, tham số sai, ẩn mảng, cache).
2. So VI SAI với hàm THẬT của pkd trên cùng dữ liệu, qua bảng đổi tên (`doi_ten`): sales ↔ gross, returns đổi dấu,
   orders ↔ invoices, weekday ↔ dow, bỏ route — cả trên dữ liệu tính tay lẫn lượt NGẪU NHIÊN có hạt giống
   (SO_KICH_BAN kịch bản × 6 bộ lọc kênh, hôm nay / tháng xem / cây nhóm / root kênh / khách / hoá đơn đều đổi).
3. get_daily và get_orders KHÔNG đổi: nguyên văn từng chữ và cùng payload với bản e9b01f3 (`kd_e9b01f3.py.txt` = đúng
   blob `git rev-parse e9b01f3:bc/api/kd.py`) trên cùng dữ liệu.

_guard của pkd đòi vai trò Phòng Kinh doanh → bộ thử thay bằng hàm rỗng (chỉ so số, không so quyền).
"""
import ast
import copy
import datetime
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import random

from seed import Check, bc_settings, insert, reset, single
from paths import BC_ROOT, HERE

import frappe

M = 1_000_000
VIEWER, ADMIN = "viewer@example.com", "Administrator"
LOC = (None, "npp", "mt", "dulich", "showroom", "khac")          # 6 bộ lọc kênh của màn
KENH = ["npp", "mt", "dulich", "showroom", "khac"]
NHAN = {"npp": "NPP", "mt": "MT", "dulich": "Du lịch", "showroom": "Showroom", "khac": "Khác"}
DOW = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]                # pkd trả chữ; bc trả date.weekday()
SO_KICH_BAN = 180
HAT_GIONG = 20261027
BLOB_E9B01F3 = "95986ac37ec77c802f8fd2789311aa84f8cd8c3c"        # git rev-parse e9b01f3:bc/api/kd.py
KD_PY = os.path.join(BC_ROOT, "bc", "api", "kd.py")
KD_GOC = os.path.join(HERE, "kd_e9b01f3.py.txt")

# Khoá của từng tầng payload — đổi là quyết định có chủ ý (màn và bộ thử giao diện đọc đúng các khoá này).
K_META = {"year", "month", "start", "end", "today", "days_total", "days_passed", "is_current", "cmp_days", "prev_year",
	"prev_month", "prev_label", "channel", "channels", "cached", "generated_at"}
K_TOTALS = {"sales", "returns", "net", "return_rate_pct", "orders", "return_orders", "buyers", "selling_days", "avg_per_day",
	"run_rate", "prev_sales_aligned", "prev_net_aligned", "sales_growth_pct", "net_growth_pct", "best_day"}
K_DAY = {"date", "day", "weekday", "sales", "returns", "net", "orders", "return_orders", "buyers", "channels", "future"}
K_CUST = {"date", "customer", "customer_name", "channel", "sales", "returns", "orders", "return_orders"}
# Khoá của pkd mà bảng đổi tên đã biết — pkd thêm khoá mới thì đỏ (phải quyết định port hay bỏ).
P_PERIOD = {"nam", "thang", "start", "end", "days_total", "days_passed", "is_current", "cmp_days", "today", "prev_label"}
P_TOTALS = {"gross", "returns", "net", "return_rate_pct", "invoices", "ret_invoices", "buyers", "selling_days", "avg_per_day",
	"run_rate", "prev_gross_aligned", "prev_net_aligned", "gross_growth_pct", "net_growth_pct", "best_day"}
P_DAY = {"date", "day", "dow", "gross", "returns", "net", "invoices", "ret_invoices", "buyers", "channels", "future"}
P_CUST = {"date", "customer", "customer_name", "channel", "gross", "returns", "invoices", "ret_invoices", "route"}


# ═══════════════════════════════════════════════════════════════════════════
# Dụng cụ
# ═══════════════════════════════════════════════════════════════════════════
def hom_nay(y, m, d):
	frappe.utils.FAKE_TODAY = datetime.date(y, m, d)


def xoa():
	"""Xoá dữ liệu của kịch bản trước (giữ schema) + cache kênh của cả hai app (bc:channel_map, pkd:channel_map)."""
	for t in ("Sales Invoice", "Customer", "Customer Group"):
		frappe.db.sql(f"DELETE FROM `tab{t}`")
	frappe.db.sql("DELETE FROM `tabSingles` WHERE doctype = 'PKD Settings'")
	frappe.cache().store.clear()


def don(ngay, nhom, khach, tien, tra=0, ds=1, mo="No", ten=None, gio="10:00:00", name=None):
	"""Một Sales Invoice: tien = net_total (hoá đơn trả ghi ÂM như ERPNext)."""
	return insert("Sales Invoice", name=name, docstatus=ds, posting_date=ngay, posting_time=gio, customer=khach,
		customer_name=ten or khach, customer_group=nhom, net_total=tien, is_return=tra, is_opening=mo, company="HGC")


def bao_cao(year=None, month=None, channel=None, refresh=1):
	from bc.api import kd
	return kd.get_daily_report(year, month, channel, refresh=refresh)


def pkd_that(nam=None, thang=None, channel=None):
	return PKD.get_daily_sales(nam, thang, channel)


def bo_cache(out):
	"""Bản sao payload bc bỏ hai khoá do run_cached thêm."""
	out = copy.deepcopy(out)
	for k in ("cached", "generated_at"):
		out["meta"].pop(k)
	return out


def doi_ten(p):
	"""Kết quả pkd.get_daily_sales → dạng của bc.get_daily_report theo bảng đổi tên (đặc tả §1.1)."""
	pe, t, best = p["period"], p["totals"], p["totals"]["best_day"]
	thang_truoc, nam_truoc = pe["prev_label"][1:].split("/")      # "T9/2026"
	nhan = p["channel_days"]["labels"]
	return {
		"meta": {"year": pe["nam"], "month": pe["thang"], "start": pe["start"], "end": pe["end"], "today": pe["today"],
			"days_total": pe["days_total"], "days_passed": pe["days_passed"], "is_current": pe["is_current"],
			"cmp_days": pe["cmp_days"], "prev_year": int(nam_truoc), "prev_month": int(thang_truoc),
			"prev_label": pe["prev_label"], "channel": p["channel"],
			"channels": [{"key": k, "label": nhan[k]} for k in p["channel_days"]["keys"]]},
		"totals": {"sales": t["gross"], "returns": -t["returns"], "net": t["net"], "return_rate_pct": t["return_rate_pct"],
			"orders": t["invoices"], "return_orders": t["ret_invoices"], "buyers": t["buyers"],
			"selling_days": t["selling_days"], "avg_per_day": t["avg_per_day"], "run_rate": t["run_rate"],
			"prev_sales_aligned": t["prev_gross_aligned"], "prev_net_aligned": t["prev_net_aligned"],
			"sales_growth_pct": t["gross_growth_pct"], "net_growth_pct": t["net_growth_pct"],
			"best_day": best and {"date": best["date"], "weekday": DOW.index(best["dow"]), "sales": best["gross"]}},
		"days": [{"date": d["date"], "day": d["day"], "weekday": DOW.index(d["dow"]), "sales": d["gross"],
			"returns": -d["returns"], "net": d["net"], "orders": d["invoices"], "return_orders": d["ret_invoices"],
			"buyers": d["buyers"], "channels": d["channels"], "future": d["future"]} for d in p["days"]],
		"channel_days": {"keys": p["channel_days"]["keys"], "sales": p["channel_days"]["gross"]},
		"channel_totals": [{"key": x["key"], "label": x["label"], "sales": x["gross"], "returns": -x["returns"],
			"net": x["net"], "share_pct": x["share_pct"]} for x in p["channel_totals"]],
		"cum": p["cum"],
		"customers": [{"date": x["date"], "customer": x["customer"], "customer_name": x["customer_name"],
			"channel": x["channel"], "sales": x["gross"], "returns": -x["returns"], "orders": x["invoices"],
			"return_orders": x["ret_invoices"]} for x in p["customers"]],
	}


def khoa_pkd_la(p):
	"""Chỗ pkd có khoá mà bảng đổi tên chưa biết (pkd đổi payload → phải xem lại bản port)."""
	sai = []
	if set(p) != {"period", "channel", "totals", "days", "channel_days", "channel_totals", "cum", "customers"}:
		sai.append(("gốc", sorted(p)))
	if set(p["period"]) != P_PERIOD:
		sai.append(("period", sorted(set(p["period"]) ^ P_PERIOD)))
	if set(p["totals"]) != P_TOTALS:
		sai.append(("totals", sorted(set(p["totals"]) ^ P_TOTALS)))
	if any(set(d) != P_DAY for d in p["days"]):
		sai.append(("days", sorted(set(p["days"][0]) ^ P_DAY)))
	if any(set(x) != P_CUST for x in p["customers"]):
		sai.append(("customers", sorted(set(p["customers"][0]) ^ P_CUST)))
	if set(p["channel_days"]) != {"keys", "labels", "gross"}:
		sai.append(("channel_days", sorted(p["channel_days"])))
	return sai


def lech(a, b, path=""):
	"""Mọi chỗ khác nhau giữa hai cấu trúc — so cả KIỂU (0 ≠ 0.0 ≠ False), danh sách so đúng thứ tự."""
	if type(a) is not type(b):
		return [f"{path}: kiểu {type(a).__name__} ≠ {type(b).__name__} ({a!r} / {b!r})"]
	if isinstance(a, dict):
		out = [f"{path}: khoá lệch {sorted(map(str, set(a) ^ set(b)))}"] if set(a) != set(b) else []
		for k in a:
			if k in b:
				out += lech(a[k], b[k], f"{path}.{k}")
		return out
	if isinstance(a, list):
		if len(a) != len(b):
			return [f"{path}: dài {len(a)} ≠ {len(b)}"]
		out = []
		for i, (x, y) in enumerate(zip(a, b)):
			out += lech(x, y, f"{path}[{i}]")
		return out
	return [] if a == b else [f"{path}: {a!r} ≠ {b!r}"]


def vi_sai(year=None, month=None, channel=None):
	"""[] nếu bc = pkd thật (qua bảng đổi tên) cho đúng bộ tham số này."""
	b, p = bao_cao(year, month, channel), pkd_that(year, month, channel)
	return [f"pkd khoá lạ {x}" for x in khoa_pkd_la(p)] + lech(bo_cache(b), doi_ten(p))


def nem(fn, *a, **k):
	"""Tên lớp lỗi hàm ném ra (None nếu chạy được)."""
	try:
		fn(*a, **k)
		return None
	except Exception as e:  # noqa: BLE001
		return type(e).__name__


def gan(a, b):
	"""Bằng nhau trong sai số dấu phẩy động (cộng theo thứ tự khác nhau)."""
	return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))


def nap_ban_goc():
	"""Module kd.py của bản e9b01f3 (file chụp nguyên văn), chạy trên _common hiện tại."""
	loader = importlib.machinery.SourceFileLoader("kd_e9b01f3", KD_GOC)
	spec = importlib.util.spec_from_loader("kd_e9b01f3", loader)
	mod = importlib.util.module_from_spec(spec)
	loader.exec_module(mod)
	return mod


def nguon_ham(path, ten):
	"""Nguyên văn một hàm cấp module (từ dòng decorator đầu tới hết thân hàm)."""
	src = open(path, encoding="utf-8").read()
	node = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == ten)
	dau = min([node.lineno] + [d.lineno for d in node.decorator_list])
	return "\n".join(src.splitlines()[dau - 1:node.end_lineno])


# ═══════════════════════════════════════════════════════════════════════════
# Dữ liệu tính tay (hôm nay 27/10/2026)
# ═══════════════════════════════════════════════════════════════════════════
NHOM_A = [  # tên, cha, lft, rgt — tên trung tính: kênh CHỈ ra được từ 4 root của PKD Settings, không từ dò từ khoá
	("Tất cả nhóm", None, 1, 22), ("Kênh A", "Tất cả nhóm", 2, 7), ("Đối tác Bắc", "Kênh A", 3, 4),
	("Đối tác Nam", "Kênh A", 5, 6), ("Kênh B", "Tất cả nhóm", 8, 11), ("Hệ thống X", "Kênh B", 9, 10),
	("Kênh C", "Tất cả nhóm", 12, 13), ("Kênh D", "Tất cả nhóm", 14, 17), ("Cửa hàng HN", "Kênh D", 15, 16),
	("Khách vãng lai", "Tất cả nhóm", 18, 19), ("Nội bộ", "Tất cả nhóm", 20, 21)]
ROOT_A = dict(kenh_npp="Kênh A", kenh_mt="Kênh B", kenh_dulich="Kênh C", kenh_showroom="Kênh D")
NPP_B, NPP_N, MT, DL, SR, LE = "Đối tác Bắc", "Đối tác Nam", "Hệ thống X", "Kênh C", "Cửa hàng HN", "Khách vãng lai"


def cay_a():
	for n, p, lft, rgt in NHOM_A:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lft, rgt=rgt,
			is_group=int(rgt - lft > 1))
	single("PKD Settings", **ROOT_A)


def seed_a():
	"""Tháng 10 (hiện tại), tháng 9 (tháng trước), tháng 8 và 01/11 — số tính tay ở các bảng MONG_* bên dưới."""
	xoa()
	cay_a()
	for code, ten in [("KH-A1", "Đại lý An Bình"), ("KH-A2", "NPP Hoà Phát"), ("KH-B1", "Siêu thị Xanh"),
			("KH-C1", "Lữ hành Sông Hồng"), ("KH-D1", "Showroom Hà Nội"), ("KH-L1", "Anh Tư"), ("KH-R1", "Đại lý Chỉ Trả"),
			("KH-E0", "")]:                                   # KH-E0: hồ sơ không có tên; KH-X9: không còn hồ sơ
		insert("Customer", name=code, customer_name=ten)
	cu = "ĐL An Bình (tên cũ trên hoá đơn)"
	# ── Tháng 10/2026 ──
	don("2026-10-05", NPP_B, "KH-A1", 10 * M, ten=cu, gio="08:05:00")
	don("2026-10-05", NPP_B, "KH-A1", 2.5 * M, ten=cu, gio="09:40:00")
	don("2026-10-05", MT, "KH-B1", 8 * M)
	don("2026-10-12", NPP_N, "KH-A2", 6 * M)
	don("2026-10-12", NPP_N, "KH-A2", -1.5 * M, tra=1)
	don("2026-10-12", DL, "KH-C1", 3 * M)
	don("2026-10-12", LE, "KH-L1", 400_000.5)
	don("2026-10-15", NPP_B, "KH-A1", 4 * M, ten=cu, gio="10:15:00", name="HD-1508")       # cùng khách, hai nhóm một ngày
	don("2026-10-15", MT, "KH-A1", 1 * M, ten=cu, gio="11:00:00", name="HD-1509")
	don("2026-10-15", MT, "KH-B1", -2 * M, tra=1, ten="Siêu thị Xanh", gio="14:30:00", name="HD-1510")  # ngày này chỉ trả
	don("2026-10-15", SR, "KH-D1", 5 * M, ten="Showroom Hà Nội", gio="14:30:00", name="HD-1511")
	don("2026-10-20", "Nhóm đã xoá", "KH-X9", 700_000)                                     # nhóm ngoài mọi cây
	don("2026-10-20", "", "KH-E0", 300_000)                                                # nhóm rỗng
	don("2026-10-20", NPP_N, "KH-R1", -900_000, tra=1)                                     # khách cả tháng chỉ trả
	don("2026-10-20", None, "KH-C1", 250_000)                                              # nhóm NULL
	don("2026-10-27", NPP_N, "KH-A2", 7 * M)                                               # hôm nay
	don("2026-10-29", MT, "KH-B1", 50 * M)                                                 # ghi ngày SAU hôm nay → chưa tính
	don("2026-10-29", SR, "KH-D1", -1 * M, tra=1)
	don("2026-10-10", NPP_B, "KH-A1", 99 * M, mo="Yes", name="HD-OPENING")                 # opening → loại
	don("2026-10-10", NPP_B, "KH-A1", 88 * M, ds=0, name="HD-NHAP")                        # nháp → loại
	don("2026-10-10", NPP_B, "KH-A1", 77 * M, ds=2, name="HD-HUY")                         # đã huỷ → loại
	don("2026-10-10", NPP_B, "KH-A1", -66 * M, tra=1, mo="Yes")                            # opening trả → loại
	don("2026-11-01", NPP_B, "KH-A1", 66 * M)                                              # tháng sau
	# ── Tháng 9/2026 (30 ngày; so cùng kỳ chỉ ngày 1..27) ──
	don("2026-09-03", NPP_B, "KH-A1", 9 * M)
	don("2026-09-10", MT, "KH-B1", 5 * M)
	don("2026-09-10", MT, "KH-B1", -1 * M, tra=1)
	don("2026-09-20", LE, "KH-L1", -500_000, tra=1)                                        # kỳ trước của "Khác" ÂM
	don("2026-09-27", DL, "KH-C1", 2 * M)
	don("2026-09-28", NPP_N, "KH-A2", 40 * M)                                              # ngày 28 > 27: ngoài cùng kỳ
	don("2026-09-30", LE, "KH-L1", 1 * M)
	don("2026-09-15", NPP_B, "KH-A1", 55 * M, mo="Yes")
	don("2026-09-15", NPP_B, "KH-A1", 44 * M, ds=2)
	# ── Tháng 8/2026 (31 ngày) ──
	don("2026-08-15", MT, "KH-B1", 20 * M)
	don("2026-08-31", NPP_B, "KH-A1", 33 * M)                                              # ngày 31 > 30 ngày của tháng 9


# Tổng tháng 10 theo từng bộ lọc: sales, returns, tỷ lệ trả, orders, return_orders, buyers, selling_days,
# prev_sales_aligned, prev_net_aligned, sales_growth_pct, net_growth_pct, best_day (ngày, weekday, sales)
MONG_T10 = {
	None: (48_150_000.5, 4_400_000.0, 9.14, 13, 3, 8, 5, 16 * M, 14.5 * M, 200.9, 201.7, ("2026-10-05", 0, 20.5 * M)),
	"npp": (29.5 * M, 2_400_000.0, 8.14, 5, 2, 2, 4, 9 * M, 9 * M, 227.8, 201.1, ("2026-10-05", 0, 12.5 * M)),
	"mt": (9 * M, 2 * M, 22.22, 2, 1, 2, 2, 5 * M, 4 * M, 80.0, 75.0, ("2026-10-05", 0, 8 * M)),
	"dulich": (3 * M, 0.0, 0.0, 1, 0, 1, 1, 2 * M, 2 * M, 50.0, 50.0, ("2026-10-12", 0, 3 * M)),
	"showroom": (5 * M, 0.0, 0.0, 1, 0, 1, 1, 0.0, 0.0, None, None, ("2026-10-15", 3, 5 * M)),
	"khac": (1_650_000.5, 0.0, 0.0, 4, 0, 4, 2, 0.0, -0.5 * M, None, 430.0, ("2026-10-20", 1, 1.25 * M)),
}
# Ngày có phát sinh (không lọc): sales, returns, orders, return_orders, buyers, channels (bán ra từng kênh)
MONG_NGAY = {
	5: (20.5 * M, 0.0, 3, 0, 2, {"npp": 12.5 * M, "mt": 8 * M}),
	12: (9_400_000.5, 1.5 * M, 3, 1, 3, {"npp": 6 * M, "dulich": 3 * M, "khac": 400_000.5}),
	15: (10 * M, 2 * M, 3, 1, 2, {"npp": 4 * M, "mt": 1 * M, "showroom": 5 * M}),
	20: (1.25 * M, 900_000.0, 3, 1, 3, {"khac": 1.25 * M}),
	27: (7 * M, 0.0, 1, 0, 1, {"npp": 7 * M}),
}
# Bảng kênh (KHÔNG theo bộ lọc): sales, returns, tỷ trọng
MONG_KENH = {"npp": (29.5 * M, 2_400_000.0, 61.3), "mt": (9 * M, 2 * M, 18.7), "dulich": (3 * M, 0.0, 6.2),
	"showroom": (5 * M, 0.0, 10.4), "khac": (1_650_000.5, 0.0, 3.4)}
# Dòng (ngày, khách) không lọc: tên, kênh, sales, returns, orders, return_orders
MONG_KHACH = {
	("2026-10-05", "KH-A1"): ("Đại lý An Bình", "npp", 12.5 * M, 0.0, 2, 0),
	("2026-10-05", "KH-B1"): ("Siêu thị Xanh", "mt", 8 * M, 0.0, 1, 0),
	("2026-10-12", "KH-A2"): ("NPP Hoà Phát", "npp", 6 * M, 1.5 * M, 1, 1),
	("2026-10-12", "KH-C1"): ("Lữ hành Sông Hồng", "dulich", 3 * M, 0.0, 1, 0),
	("2026-10-12", "KH-L1"): ("Anh Tư", "khac", 400_000.5, 0.0, 1, 0),
	("2026-10-15", "KH-A1"): ("Đại lý An Bình", "mt", 5 * M, 0.0, 2, 0),     # hai nhóm → một dòng, kênh của dòng đọc sau
	("2026-10-15", "KH-B1"): ("Siêu thị Xanh", "mt", 0.0, 2 * M, 0, 1),
	("2026-10-15", "KH-D1"): ("Showroom Hà Nội", "showroom", 5 * M, 0.0, 1, 0),
	("2026-10-20", "KH-X9"): ("KH-X9", "khac", 700_000.0, 0.0, 1, 0),       # không còn hồ sơ → mã khách
	("2026-10-20", "KH-E0"): ("KH-E0", "khac", 300_000.0, 0.0, 1, 0),       # hồ sơ không tên → mã khách
	("2026-10-20", "KH-R1"): ("Đại lý Chỉ Trả", "npp", 0.0, 900_000.0, 0, 1),
	("2026-10-20", "KH-C1"): ("Lữ hành Sông Hồng", "khac", 250_000.0, 0.0, 1, 0),
	("2026-10-27", "KH-A2"): ("NPP Hoà Phát", "npp", 7 * M, 0.0, 1, 0),
}


def tong(t):
	b = t["best_day"]
	return (t["sales"], t["returns"], t["return_rate_pct"], t["orders"], t["return_orders"], t["buyers"], t["selling_days"],
		t["prev_sales_aligned"], t["prev_net_aligned"], t["sales_growth_pct"], t["net_growth_pct"],
		b and (b["date"], b["weekday"], b["sales"]))


def ngay(d):
	return (d["sales"], d["returns"], d["orders"], d["return_orders"], d["buyers"], d["channels"])


def khach(rows):
	return {(x["date"], x["customer"]): (x["customer_name"], x["channel"], x["sales"], x["returns"], x["orders"],
		x["return_orders"]) for x in rows}


# ═══════════════════════════════════════════════════════════════════════════
# A–C. Số tính tay
# ═══════════════════════════════════════════════════════════════════════════
def tinh_tay(c):
	print("A. Tháng hiện tại (10/2026, hôm nay 27/10) — số tính tay, từng bộ lọc kênh")
	hom_nay(2026, 10, 27)
	seed_a()
	ra = {k: bao_cao(channel=k) for k in LOC}
	a = ra[None]
	c("khoá của payload đúng đặc tả (meta, totals, days, channel_days, channel_totals, cum, customers)",
		set(a) == {"meta", "totals", "days", "channel_days", "channel_totals", "cum", "customers"} and set(a["meta"]) == K_META
		and set(a["totals"]) == K_TOTALS and all(set(d) == K_DAY for d in a["days"])
		and all(set(x) == K_CUST for x in a["customers"]) and set(a["channel_days"]) == {"keys", "sales"}
		and all(set(x) == {"key", "label", "sales", "returns", "net", "share_pct"} for x in a["channel_totals"])
		and set(a["cum"]) == {"cur", "prev"} and set(a["totals"]["best_day"]) == {"date", "weekday", "sales"},
		(sorted(a), sorted(a["meta"]), sorted(a["totals"])))
	m = bo_cache(a)["meta"]
	c("meta: tháng 10/2026, 31 ngày, đã qua 27, đang là tháng hiện tại, so 27 ngày đầu với T9/2026", m == {
		"year": 2026, "month": 10, "start": "2026-10-01", "end": "2026-10-31", "today": "2026-10-27", "days_total": 31,
		"days_passed": 27, "is_current": True, "cmp_days": 27, "prev_year": 2026, "prev_month": 9, "prev_label": "T9/2026",
		"channel": None, "channels": [{"key": k, "label": NHAN[k]} for k in KENH]}, m)
	c("meta.channel = khoá kênh đang lọc; không tham số = tháng hiện tại, mọi kênh",
		[ra[k]["meta"]["channel"] for k in LOC] == list(LOC) and bo_cache(bao_cao(2026, 10)) == bo_cache(a)
		and bo_cache(bao_cao(channel="")) == bo_cache(a))
	for k in LOC:
		c(f"tổng tháng [{k or 'mọi kênh'}]: bán ra, trả về (số DƯƠNG), tỷ lệ trả, HĐ, khách mua, ngày có bán, cùng kỳ, tăng trưởng, "
			"ngày cao nhất", tong(ra[k]["totals"]) == MONG_T10[k], tong(ra[k]["totals"]))
	t = a["totals"]
	c("thực bán = bán ra − trả về; TB/ngày = bán ra / 27; ước cả tháng = bán ra / 27 × 31 (mọi bộ lọc)",
		all(ra[k]["totals"]["net"] == MONG_T10[k][0] - MONG_T10[k][1]
			and ra[k]["totals"]["avg_per_day"] == MONG_T10[k][0] / 27
			and ra[k]["totals"]["run_rate"] == MONG_T10[k][0] / 27 * 31 for k in LOC) and t["net"] == 43_750_000.5,
		(t["net"], t["avg_per_day"], t["run_rate"]))
	c("opening / nháp / đã huỷ / opening trả không vào số nào (bán ra tháng = 48.150.000,5)",
		t["sales"] == 48_150_000.5 and t["returns"] == 4_400_000.0 and a["days"][9]["orders"] == 0 and a["days"][9]["sales"] == 0)
	c("hoá đơn ghi ngày sau hôm nay (29/10: bán 50 triệu, trả 1 triệu) chưa vào số nào: tổng, ngày có bán, bảng ngày, bảng kênh, khách",
		ngay(a["days"][28]) == (0.0, 0.0, 0, 0, 0, {}) and a["days"][28]["future"] is True and t["selling_days"] == 5
		and all(v[28] == 0 for v in a["channel_days"]["sales"].values()) and all(x["date"] <= "2026-10-27" for x in a["customers"])
		and t["best_day"]["date"] == "2026-10-05"
		and ra["mt"]["totals"]["best_day"] == {"date": "2026-10-05", "weekday": 0, "sales": 8 * M}, (a["days"][28], t["best_day"]))
	hom_nay(2026, 10, 29)
	toi = bao_cao()
	c("tới ngày 29/10 thì hai hoá đơn đó vào: bán 98.150.000,5, trả 5.400.000, 15 dòng khách, 29/10 là ngày bán cao nhất, luỹ kế cộng thêm",
		(toi["totals"]["sales"], toi["totals"]["returns"], len(toi["customers"]), toi["totals"]["best_day"]["date"], toi["cum"]["cur"][28],
			ngay(toi["days"][28])) == (98_150_000.5, 5_400_000.0, 15, "2026-10-29", 92_750_000.5, (50 * M, 1 * M, 1, 1, 1, {"mt": 50 * M})),
		(toi["totals"], ngay(toi["days"][28])))
	hom_nay(2026, 10, 27)
	co = {d["day"]: ngay(d) for d in a["days"] if d["orders"] or d["return_orders"]}
	c("từng ngày có phát sinh (không lọc): bán ra, trả về, HĐ bán / trả, khách mua, bán ra từng kênh", co == MONG_NGAY, co)
	c("đủ 31 ngày tăng dần; weekday = date.weekday() (01/10/2026 là thứ Năm = 3, 04/10 Chủ nhật = 6); future = ngày > 27",
		[d["day"] for d in a["days"]] == list(range(1, 32)) and [d["date"] for d in a["days"]]
		== [f"2026-10-{i:02d}" for i in range(1, 32)] and [d["weekday"] for d in a["days"][:5]] == [3, 4, 5, 6, 0]
		and [d["future"] for d in a["days"]] == [i > 27 for i in range(1, 32)]
		and all(d["net"] == d["sales"] - d["returns"] for d in a["days"]))
	c("khách mua trong ngày chỉ đếm khách có hoá đơn BÁN: 15/10 có 3 khách phát sinh, 2 khách mua (KH-B1 chỉ trả)",
		a["days"][14]["buyers"] == 2 and a["days"][14]["return_orders"] == 1 and ra["mt"]["days"][14]["buyers"] == 1)
	c("khách cả tháng chỉ trả (KH-R1) không tính là khách mua: 8 khách (không lọc), 2 khách NPP — nhưng có dòng trong customers",
		t["buyers"] == 8 and ra["npp"]["totals"]["buyers"] == 2 and ra["npp"]["days"][19]["buyers"] == 0
		and ("2026-10-20", "KH-R1") in khach(ra["npp"]["customers"]))
	ng_npp = {d["day"]: ngay(d)[:5] for d in ra["npp"]["days"] if d["orders"] or d["return_orders"]}
	c("lọc NPP: bảng ngày chỉ còn số của NPP (20/10 chỉ có hoá đơn trả → bán ra 0, trả 900.000)", ng_npp == {
		5: (12.5 * M, 0.0, 2, 0, 1), 12: (6 * M, 1.5 * M, 1, 1, 1), 15: (4 * M, 0.0, 1, 0, 1), 20: (0.0, 900_000.0, 0, 1, 0),
		27: (7 * M, 0.0, 1, 0, 1)}, ng_npp)
	c("khối phân tách kênh KHÔNG theo bộ lọc: days[].channels, channel_days, channel_totals giống hệt ở cả 6 bộ lọc",
		all([d["channels"] for d in ra[k]["days"]] == [d["channels"] for d in a["days"]]
			and ra[k]["channel_days"] == a["channel_days"] and ra[k]["channel_totals"] == a["channel_totals"] for k in LOC))
	kt = {x["key"]: (x["sales"], x["returns"], x["share_pct"]) for x in a["channel_totals"]}
	c("bảng kênh: bán ra, trả về, tỷ trọng (1 số lẻ) — đủ 5 kênh đúng thứ tự, nhãn đúng, thực bán = bán − trả",
		kt == MONG_KENH and [(x["key"], x["label"]) for x in a["channel_totals"]] == [(k, NHAN[k]) for k in KENH]
		and all(x["net"] == x["sales"] - x["returns"] for x in a["channel_totals"]), kt)
	cd = a["channel_days"]
	mong_cd = {k: [MONG_NGAY.get(i, (0, 0, 0, 0, 0, {}))[5].get(k, 0.0) for i in range(1, 32)] for k in KENH}
	c("channel_days: 5 khoá, mỗi kênh đủ 31 số bán ra theo ngày", cd["keys"] == KENH and cd["sales"] == mong_cd, cd)
	c("nhóm ngoài mọi cây / rỗng / NULL → kênh Khác (700.000 + 300.000 + 250.000 ngày 20/10)",
		a["days"][19]["channels"] == {"khac": 1.25 * M} and ra["khac"]["totals"]["orders"] == 4
		and ra["dulich"]["totals"]["sales"] == 3 * M)
	cum = a["cum"]
	mong_cur = [0.0] * 4 + [20.5 * M] * 7 + [28_400_000.5] * 3 + [36_400_000.5] * 5 + [36_750_000.5] * 7 + [43_750_000.5] \
		+ [None] * 4
	mong_prev = [0.0] * 2 + [9 * M] * 7 + [13 * M] * 10 + [12.5 * M] * 7 + [14.5 * M] + [54.5 * M] * 2 + [55.5 * M]
	c("luỹ kế thực bán tháng này: tới ngày 27, ngày chưa tới = None (29/10 không cộng)", cum["cur"] == mong_cur, cum["cur"])
	c("luỹ kế tháng trước: đủ 30 ngày của tháng 9 (kể cả ngày 28–30 ngoài cùng kỳ)", cum["prev"] == mong_prev, cum["prev"])
	c("luỹ kế theo bộ lọc NPP: 12,5 → 17 → 21 → 20,1 → 27,1 triệu; tháng trước 9 → 49 triệu",
		[ra["npp"]["cum"]["cur"][i] for i in (4, 11, 14, 19, 26, 27)] == [12.5 * M, 17 * M, 21 * M, 20_100_000.0, 27_100_000.0, None]
		and [ra["npp"]["cum"]["prev"][i] for i in (1, 2, 26, 27, 29)] == [0.0, 9 * M, 9 * M, 49 * M, 49 * M],
		ra["npp"]["cum"])
	kh = khach(a["customers"])
	c("customers: một dòng / (ngày, khách) — 13 dòng đúng tên, kênh, bán, trả, HĐ", kh == MONG_KHACH and len(a["customers"]) == 13,
		{k: v for k, v in kh.items() if MONG_KHACH.get(k) != v})
	c("tên khách lấy từ hồ sơ khách (khác tên ghi trên hoá đơn); hồ sơ không tên / không còn hồ sơ → mã khách; không trả route",
		kh[("2026-10-05", "KH-A1")][0] == "Đại lý An Bình" and kh[("2026-10-20", "KH-X9")][0] == "KH-X9"
		and kh[("2026-10-20", "KH-E0")][0] == "KH-E0" and "route" not in a["customers"][0])
	c("khách có hoá đơn ở hai nhóm cùng ngày (15/10 KH-A1): không lọc → MỘT dòng 5 triệu / 2 HĐ; lọc NPP → 4 triệu kênh npp; "
		"lọc MT → 1 triệu kênh mt",
		kh[("2026-10-15", "KH-A1")] == ("Đại lý An Bình", "mt", 5 * M, 0.0, 2, 0)
		and khach(ra["npp"]["customers"])[("2026-10-15", "KH-A1")] == ("Đại lý An Bình", "npp", 4 * M, 0.0, 1, 0)
		and khach(ra["mt"]["customers"])[("2026-10-15", "KH-A1")] == ("Đại lý An Bình", "mt", 1 * M, 0.0, 1, 0))
	c("customers theo bộ lọc: chỉ dòng của kênh đó (NPP 5, MT 3, Du lịch 1, Showroom 1, Khác 4); cộng lại = tổng tháng",
		[len(ra[k]["customers"]) for k in KENH] == [5, 3, 1, 1, 4]
		and all({x["channel"] for x in ra[k]["customers"]} == {k} for k in KENH)
		and all(sum(x["sales"] for x in ra[k]["customers"]) == ra[k]["totals"]["sales"]
			and sum(x["returns"] for x in ra[k]["customers"]) == ra[k]["totals"]["returns"] for k in LOC),
		[len(ra[k]["customers"]) for k in KENH])
	c("kỳ trước ÂM (Khác: tháng 9 chỉ có hoá đơn trả 500.000 trong 27 ngày đầu): tăng trưởng thực bán chia TRỊ TUYỆT ĐỐI → "
		"+430,0 (không phải −430,0); bán ra kỳ trước 0 → None",
		(ra["khac"]["totals"]["prev_net_aligned"], ra["khac"]["totals"]["net_growth_pct"],
			ra["khac"]["totals"]["sales_growth_pct"]) == (-0.5 * M, 430.0, None), ra["khac"]["totals"])
	c("kỳ trước 0 (Showroom tháng 9 không có hoá đơn): cả hai tăng trưởng None",
		(ra["showroom"]["totals"]["sales_growth_pct"], ra["showroom"]["totals"]["net_growth_pct"]) == (None, None))
	c("so cùng số ngày: hoá đơn 28/09 (40 triệu) và 30/09 KHÔNG vào kỳ trước — bán ra kỳ trước 16 triệu, không phải 57 triệu",
		t["prev_sales_aligned"] == 16 * M and ra["npp"]["totals"]["prev_sales_aligned"] == 9 * M)
	c("tỷ lệ trả 2 số lẻ: 4.400.000 / 48.150.000,5 = 9,14 %; NPP 8,14 %; không trả → 0.0; số tiền là float không làm tròn",
		t["return_rate_pct"] == 9.14 and ra["npp"]["totals"]["return_rate_pct"] == 8.14
		and ra["dulich"]["totals"]["return_rate_pct"] == 0.0 and isinstance(t["sales"], float)
		and a["days"][11]["sales"] == 9_400_000.5)
	c("bc.get_daily_report = pkd.get_daily_sales THẬT qua bảng đổi tên — tháng 10, cả 6 bộ lọc + chuỗi rỗng",
		not any(vi_sai(channel=k) for k in LOC + ("",)), [vi_sai(channel=k)[:3] for k in LOC])
	c("payload đi được qua JSON, không có -0.0 / NaN", all(
		"-0.0" not in json.dumps(ra[k], allow_nan=False) for k in LOC))

	print("B. Tháng đã qua / tương lai / trống (hôm nay vẫn 27/10/2026)")
	s = bao_cao(2026, 9)
	st = s["totals"]
	c("tháng 9 (đã qua): đủ 30 ngày, không phải tháng hiện tại, không ngày future, so 30 ngày với T8/2026 (tháng trước DÀI hơn)",
		(s["meta"]["days_total"], s["meta"]["days_passed"], s["meta"]["is_current"], s["meta"]["cmp_days"],
			s["meta"]["prev_label"], s["meta"]["prev_month"]) == (30, 30, False, 30, "T8/2026", 8)
		and not any(d["future"] for d in s["days"]) and len(s["days"]) == 30, s["meta"])
	c("tháng 9: bán 57 triệu, trả 1,5 triệu, tỷ lệ 2,63 %, 5 HĐ bán / 2 HĐ trả, 5 khách, 5 ngày có bán, ngày cao nhất 28/09",
		tong(st) == (57 * M, 1.5 * M, 2.63, 5, 2, 5, 5, 20 * M, 20 * M, 185.0, 177.5, ("2026-09-28", 0, 40 * M)), tong(st))
	c("tháng đã qua: TB/ngày = bán ra / 30, KHÔNG ước cả tháng (run_rate None); hoá đơn 31/08 nằm ngoài 30 ngày đem so",
		st["avg_per_day"] == 57 * M / 30 and st["run_rate"] is None and st["prev_sales_aligned"] == 20 * M)
	c("tháng đã qua: luỹ kế đủ 30 ngày (cuối = 55,5 triệu), tháng trước 31 ngày (cuối = 53 triệu, ngày 30 = 20 triệu)",
		None not in s["cum"]["cur"] and s["cum"]["cur"][-1] == 55.5 * M and len(s["cum"]["prev"]) == 31
		and s["cum"]["prev"][29:] == [20 * M, 53 * M] and s["cum"]["prev"][13:15] == [0.0, 20 * M], s["cum"])
	f = bao_cao(2026, 11)
	ft = f["totals"]
	c("tháng 11 (chưa bắt đầu): đã qua 0 ngày, không phải tháng hiện tại, mọi ngày future, cmp_days 0",
		(f["meta"]["days_passed"], f["meta"]["is_current"], f["meta"]["cmp_days"], f["meta"]["days_total"],
			f["meta"]["prev_label"]) == (0, False, 0, 30, "T10/2026") and all(d["future"] for d in f["days"]), f["meta"])
	c("tháng tương lai: hoá đơn 01/11 chưa tính (mọi tổng 0, không dòng khách); TB/ngày, ước tháng, tăng trưởng, ngày cao nhất đều None; "
		"luỹ kế tháng này toàn None, tháng trước = tháng 10 tới hôm nay",
		(ft["sales"], ft["orders"], ft["buyers"], ft["selling_days"], ft["avg_per_day"], ft["run_rate"],
			ft["sales_growth_pct"], ft["net_growth_pct"], ft["best_day"]) == (0.0, 0, 0, 0, None, None, None, None, None)
		and f["customers"] == [] and f["cum"]["cur"] == [None] * 30 and len(f["cum"]["prev"]) == 31 and f["cum"]["prev"][-1] == 43_750_000.5,
		(ft, f["cum"]["prev"][-1]))
	e = bao_cao(2026, 1)
	et = e["totals"]
	c("tháng không có hoá đơn (1/2026): mọi tổng 0, tỷ lệ trả / tăng trưởng / ngày cao nhất None, không dòng khách, tỷ trọng None, "
		"đủ 31 ngày số 0; tháng trước là T12/2025 (qua năm)",
		(et["sales"], et["returns"], et["net"], et["orders"], et["return_orders"], et["buyers"], et["selling_days"],
			et["avg_per_day"], et["return_rate_pct"], et["sales_growth_pct"], et["net_growth_pct"], et["best_day"],
			et["run_rate"]) == (0.0, 0.0, 0.0, 0, 0, 0, 0, 0.0, None, None, None, None, None)
		and e["customers"] == [] and all(x["share_pct"] is None and x["sales"] == 0 for x in e["channel_totals"])
		and len(e["days"]) == 31 and all(ngay(d) == (0.0, 0.0, 0, 0, 0, {}) for d in e["days"])
		and e["cum"] == {"cur": [0.0] * 31, "prev": [0.0] * 31}
		and (e["meta"]["prev_label"], e["meta"]["prev_year"], e["meta"]["prev_month"]) == ("T12/2025", 2025, 12),
		(et, e["meta"]))
	sai = {(y, mth, k): vi_sai(y, mth, k)[:3] for y, mth in ((2026, 9), (2026, 11), (2026, 1), (2026, 8), (2025, 10))
		for k in LOC}
	c("= pkd thật: tháng đã qua, tương lai, trống, tháng 8, cùng tháng năm trước × 6 bộ lọc (30 lượt)",
		not any(sai.values()), {k: v for k, v in sai.items() if v})

	print("C. cmp_days: tháng trước ngắn / dài hơn, năm nhuận, qua năm, ngày đầu tháng")
	xoa()
	cay_a()
	for d, tien in (("2026-03-05", 10 * M), ("2026-03-29", 7 * M), ("2026-03-31", 3 * M), ("2026-02-10", 5 * M),
			("2026-02-28", 5 * M), ("2026-01-15", 4 * M), ("2026-01-30", 6 * M), ("2028-02-29", 2 * M), ("2028-03-29", 3 * M),
			("2026-12-20", 8 * M), ("2027-01-05", 12 * M), ("2026-11-01", 9 * M), ("2026-10-01", 6 * M), ("2026-10-02", 30 * M)):
		don(d, NPP_B, "KH-A1", tien)
	hom_nay(2026, 4, 10)
	r = bao_cao(2026, 3)
	c("tháng 3 (31 ngày, đã qua) so tháng 2 (28 ngày): cmp_days = 28 — 28 ngày đầu tháng 3 (10 triệu) so cả tháng 2 (10 triệu) "
		"→ 0,0 %; 29/03 và 31/03 không vào kỳ đem so",
		(r["meta"]["days_passed"], r["meta"]["cmp_days"], r["totals"]["sales"], r["totals"]["prev_sales_aligned"],
			r["totals"]["sales_growth_pct"], r["totals"]["net_growth_pct"]) == (31, 28, 20 * M, 10 * M, 0.0, 0.0),
		(r["meta"], r["totals"]))
	hom_nay(2026, 3, 30)
	r = bao_cao()
	c("đang ở 30/03 (đã qua 30 ngày > 28 ngày của tháng 2): cmp_days vẫn 28 → 0,0 %; 31/03 là ngày future, hoá đơn ngày đó chưa tính; ước tháng = 17/30×31",
		(r["meta"]["is_current"], r["meta"]["days_passed"], r["meta"]["cmp_days"], r["totals"]["sales_growth_pct"],
			r["days"][30]["future"], r["totals"]["run_rate"], r["cum"]["cur"][29:])
		== (True, 30, 28, 0.0, True, 17 * M / 30 * 31, [17 * M, None]), (r["meta"], r["totals"]))
	hom_nay(2026, 3, 5)
	r = bao_cao(2026, 2)
	c("tháng 2 (28 ngày) so tháng 1 (31 ngày): cmp_days = 28 — hoá đơn 30/01 (6 triệu) ngoài kỳ → 10 so 4 triệu = +150,0 %",
		(r["meta"]["cmp_days"], r["meta"]["prev_label"], r["totals"]["prev_sales_aligned"], r["totals"]["sales_growth_pct"],
			len(r["cum"]["prev"]), r["cum"]["prev"][-1]) == (28, "T1/2026", 4 * M, 150.0, 31, 10 * M), (r["meta"], r["totals"]))
	hom_nay(2028, 3, 31)
	r = bao_cao()
	c("năm nhuận: tháng 3/2028 so tháng 2/2028 (29 ngày): cmp_days = 29 — hoá đơn 29/02 CÓ trong kỳ trước → 3 so 2 triệu = +50,0 %",
		(r["meta"]["cmp_days"], r["totals"]["prev_sales_aligned"], r["totals"]["sales_growth_pct"], len(r["cum"]["prev"]))
		== (29, 2 * M, 50.0, 29), (r["meta"], r["totals"]))
	hom_nay(2027, 1, 10)
	r = bao_cao()
	c("tháng 1/2027 so T12/2026 (qua năm): đã qua 10 ngày, cmp_days 10; hoá đơn 20/12 ngoài 10 ngày đầu → kỳ trước 0 → None",
		(r["meta"]["year"], r["meta"]["month"], r["meta"]["prev_year"], r["meta"]["prev_month"], r["meta"]["prev_label"],
			r["meta"]["cmp_days"], r["totals"]["sales"], r["totals"]["prev_sales_aligned"], r["totals"]["sales_growth_pct"])
		== (2027, 1, 2026, 12, "T12/2026", 10, 12 * M, 0.0, None), (r["meta"], r["totals"]))
	hom_nay(2026, 11, 1)
	r = bao_cao()
	c("ngày 01 của tháng: đã qua 1 ngày, so 1 ngày đầu (9 triệu so 6 triệu của 01/10 = +50,0 %, không so 36 triệu cả tháng); "
		"TB/ngày = bán ra; ước tháng = bán ra × 30",
		(r["meta"]["days_passed"], r["meta"]["cmp_days"], r["totals"]["prev_sales_aligned"], r["totals"]["sales_growth_pct"],
			r["totals"]["avg_per_day"], r["totals"]["run_rate"], r["days"][0]["future"], r["days"][1]["future"])
		== (1, 1, 6 * M, 50.0, 9 * M, 9 * M / 1 * 30, False, True), (r["meta"], r["totals"]))
	sai = {}
	for (y, mth, d), xem in (((2026, 4, 10), (2026, 3)), ((2026, 3, 30), (None, None)), ((2026, 3, 5), (2026, 2)),
			((2028, 3, 31), (None, None)), ((2027, 1, 10), (None, None)), ((2026, 11, 1), (None, None)),
			((2026, 2, 28), (None, None)), ((2026, 3, 1), (None, None)), ((2028, 2, 29), (None, None))):
		hom_nay(y, mth, d)
		for k in LOC:
			sai[(y, mth, d, k)] = vi_sai(*xem, k)[:3]
	c("= pkd thật ở 9 mốc 'hôm nay' quanh tháng 2 / 3, năm nhuận, đầu năm, đầu tháng × 6 bộ lọc (54 lượt)",
		not any(sai.values()), {k: v for k, v in sai.items() if v})

	print("D. Tăng trưởng chia trị tuyệt đối của kỳ trước")
	hom_nay(2026, 10, 27)
	xoa()
	cay_a()
	don("2026-09-05", NPP_B, "KH-A1", -2 * M, tra=1)          # NPP: kỳ trước −2 triệu, kỳ này +1 triệu
	don("2026-10-05", NPP_B, "KH-A1", 1 * M)
	don("2026-09-06", MT, "KH-B1", -2 * M, tra=1)             # MT: kỳ trước −2 triệu, kỳ này −3 triệu
	don("2026-10-06", MT, "KH-B1", -3 * M, tra=1)
	don("2026-09-07", DL, "KH-C1", 4 * M)                     # Du lịch: kỳ trước +4 triệu, kỳ này −1 triệu
	don("2026-10-07", DL, "KH-C1", 1 * M)
	don("2026-10-08", DL, "KH-C1", -2 * M, tra=1)
	don("2026-09-09", LE, "KH-L1", 10 * M)                    # Khác: 10.000.000 → 9.996.000 = −0,04 %
	don("2026-10-09", LE, "KH-L1", 9_996_000)
	g = {k: bao_cao(channel=k)["totals"] for k in ("npp", "mt", "dulich", "showroom", "khac")}
	c("kỳ trước −2 triệu → kỳ này +1 triệu: +150,0 % (chia số có dấu sẽ ra −150,0)",
		(g["npp"]["prev_net_aligned"], g["npp"]["net_growth_pct"], g["npp"]["sales_growth_pct"]) == (-2 * M, 150.0, None),
		g["npp"])
	c("kỳ trước −2 triệu → kỳ này −3 triệu: −50,0 % (xấu đi thì âm)",
		(g["mt"]["prev_net_aligned"], g["mt"]["net"], g["mt"]["net_growth_pct"]) == (-2 * M, -3 * M, -50.0), g["mt"])
	c("kỳ trước +4 triệu → bán 1 triệu, thực bán −1 triệu: bán ra −75,0 %, thực bán −125,0 %",
		(g["dulich"]["sales_growth_pct"], g["dulich"]["net_growth_pct"]) == (-75.0, -125.0), g["dulich"])
	c("kỳ trước 0 và kỳ này 0 → None (không chia 0)", (g["showroom"]["sales_growth_pct"], g["showroom"]["net_growth_pct"],
		g["showroom"]["return_rate_pct"]) == (None, None, None), g["showroom"])
	c("tháng chỉ có hoá đơn trả (MT): bán ra 0, tỷ lệ trả None, không ngày cao nhất, không khách mua, 0 ngày có bán",
		(g["mt"]["sales"], g["mt"]["returns"], g["mt"]["return_rate_pct"], g["mt"]["best_day"], g["mt"]["buyers"],
			g["mt"]["selling_days"], g["mt"]["return_orders"]) == (0.0, 3 * M, None, None, 0, 0, 1), g["mt"])
	c("giảm 0,04 % làm tròn 1 số lẻ ra 0.0 — KHÔNG phải số 0 âm (JSON '-0.0' → màn hiện '-0,0 %'); không trả hàng → tỷ lệ trả 0.0",
		(repr(g["khac"]["sales_growth_pct"]), repr(g["khac"]["net_growth_pct"]), repr(g["khac"]["return_rate_pct"]),
			repr(g["npp"]["return_rate_pct"])) == ("0.0", "0.0", "0.0", "0.0")
		and "-0.0" not in json.dumps(bao_cao(channel="khac")), g["khac"])
	c("= pkd thật trên dữ liệu kỳ trước âm × 6 bộ lọc", not any(vi_sai(channel=k) for k in LOC),
		[vi_sai(channel=k)[:3] for k in LOC])

	print("D2. Root kênh lồng nhau / trỏ tới nhóm không còn / không khai root")
	xoa()
	for n, p, lft, rgt in NHOM_A:
		insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lft, rgt=rgt)
	# Showroom khai root NẰM TRONG cây NPP (đọc sau → ghi đè); Du lịch trỏ tới nhóm đã xoá; Kênh C / Kênh D không còn là root
	single("PKD Settings", kenh_npp="Kênh A", kenh_mt="Kênh B", kenh_dulich="Nhóm đã xoá", kenh_showroom=NPP_N)
	for nhom, tien in ((NPP_B, 1 * M), (NPP_N, 2 * M), (DL, 3 * M), (SR, 4 * M), (MT, 5 * M)):
		don("2026-10-06", nhom, "KH-A1", tien)
	kt = {x["key"]: x["sales"] for x in bao_cao()["channel_totals"]}
	c("root đọc sau ghi đè nhóm con nằm trong root trước (Đối tác Nam → showroom); root trỏ nhóm không còn → bỏ qua; nhóm ngoài 4 "
		"root → Khác — và = pkd thật", kt == {"npp": 1 * M, "mt": 5 * M, "dulich": 0.0, "showroom": 2 * M, "khac": 7 * M}
		and not any(vi_sai(channel=k) for k in LOC), (kt, [vi_sai(channel=k)[:2] for k in LOC]))
	c("khách có hoá đơn ở 5 nhóm / 4 kênh cùng ngày: không lọc vẫn MỘT dòng 15 triệu / 5 HĐ; mỗi bộ lọc một dòng riêng của kênh đó",
		[(x["sales"], x["orders"]) for x in bao_cao()["customers"]] == [(15 * M, 5)]
		and {k: [(x["channel"], x["sales"]) for x in bao_cao(channel=k)["customers"]] for k in KENH} == {"npp": [("npp", 1 * M)],
			"mt": [("mt", 5 * M)], "dulich": [], "showroom": [("showroom", 2 * M)], "khac": [("khac", 7 * M)]})
	frappe.db.sql("DELETE FROM `tabSingles` WHERE doctype = 'PKD Settings'")
	insert("Customer Group", name="Siêu thị Co.op", customer_group_name="Siêu thị Co.op", parent_customer_group="Tất cả nhóm",
		lft=23, rgt=24)
	don("2026-10-07", "Siêu thị Co.op", "KH-B1", 6 * M)
	frappe.cache().store.clear()
	kt = {x["key"]: x["sales"] for x in bao_cao()["channel_totals"]}
	c("PKD Settings chưa khai root nào: kênh theo từ khoá tên nhóm như mọi màn khác của bc (channel_of) — 'Siêu thị Co.op' → MT, "
		"nhóm tên trung tính → Khác", kt == {"npp": 0.0, "mt": 6 * M, "dulich": 0.0, "showroom": 0.0, "khac": 15 * M}, kt)

	print("D3. Root kênh ghi khác tên nhóm ở chữ hoa / dấu / dấu cách cuối; nhóm trên hoá đơn thừa dấu cách đầu")
	from bc.api import kd
	sai = {}
	for root in ("kênh a", "KÊNH A", "Kênh A ", "Kenh A"):
		xoa()
		for n, p, lft, rgt in NHOM_A:
			insert("Customer Group", name=n, customer_group_name=n, parent_customer_group=p, lft=lft, rgt=rgt)
		# NPP: root lệch chữ; Du lịch: lệch cả chữ hoa lẫn dấu cách cuối; Showroom: không khớp nhóm nào (bỏ qua)
		single("PKD Settings", kenh_npp=root, kenh_mt="Kênh B", kenh_dulich="kênh c ", kenh_showroom="Kênh Z")
		don("2026-10-06", NPP_B, "KH-A1", 10 * M, name="HD-ROOT")
		don("2026-10-06", MT, "KH-B1", 4 * M)
		don("2026-10-07", DL, "KH-C1", 3 * M)
		don("2026-10-07", SR, "KH-D1", 2 * M)
		don("2026-10-08", " " + NPP_B, "KH-A2", 1 * M)      # nhóm ghi trên hoá đơn thừa dấu cách ĐẦU: không phải nhóm nào
		kt = {x["key"]: x["sales"] for x in bao_cao()["channel_totals"]}
		nhan = {r["name"]: r["channel"] for r in kd.get_orders("2026-10-06", refresh=1)["rows"]}.get("HD-ROOT")
		lech_pkd = [vi_sai(channel=k)[:2] for k in LOC]
		if kt != {"npp": 10 * M, "mt": 4 * M, "dulich": 3 * M, "showroom": 0.0, "khac": 3 * M} or nhan != "NPP" or any(lech_pkd):
			sai[root] = (kt, nhan, lech_pkd)
	c("root 'kênh a' / 'KÊNH A' / 'Kênh A ' / 'Kenh A' vẫn là nhóm Kênh A như pkd tra bằng SQL (NPP 10 triệu, Du lịch 3 triệu — "
		"không rơi về Khác; thẻ đơn hàng ghi NPP); root không khớp nhóm nào → bỏ qua; nhóm hoá đơn thừa dấu cách đầu → Khác — "
		"= pkd thật × 6 bộ lọc", not sai, sai)


# ═══════════════════════════════════════════════════════════════════════════
# E–G. Tham số, quyền, cache
# ═══════════════════════════════════════════════════════════════════════════
def tham_so_quyen_cache(c):
	from bc.api import kd
	print("E. Tham số")
	hom_nay(2026, 10, 27)
	seed_a()
	goc = bo_cache(bao_cao(2026, 9, "npp"))
	c("tham số dạng chuỗi (từ HTTP): year='2026', month='9', channel='npp' = dạng số",
		bo_cache(kd.get_daily_report("2026", "9", "npp", refresh="1")) == goc and goc["meta"]["channel"] == "npp")
	c("bỏ trống / 0 / chuỗi rỗng → tháng hiện tại; chỉ truyền năm → tháng hiện tại của năm đó",
		all(bo_cache(kd.get_daily_report(y, mth))["meta"]["start"] == "2026-10-01" for y, mth in ((None, None), ("", ""), (0, 0),
			(2026, None), (None, 10))) and kd.get_daily_report(2025)["meta"]["start"] == "2025-10-01")
	hong = [(2026, 13, None), (2026, -1, None), (2026, "13", None), (1999, 5, None), (2101, 5, None), ("1999", "5", None),
		(2026, 10, "abc"), (2026, 10, "NPP"), (2026, 10, "npp "), (2026, 10, "all"), (2026, 10, 0), (2026, 10, ["npp"])]
	ra = [nem(kd.get_daily_report, *x) for x in hong]
	c("tháng ngoài 1..12, năm ngoài 2000..2100, kênh lạ (sai chữ hoa, thừa dấu cách, số, danh sách) → frappe.throw",
		ra == ["ValidationError"] * len(hong), list(zip(hong, ra)))
	cung = [(x, nem(kd.get_daily_report, *x), nem(pkd_that, *x)) for x in hong[:10] + [(2026, 10, k) for k in LOC + ("",)]
		+ [(2100, 12, None), (2000, 1, "khac"), ("abc", "xyz", None)]]
	c("pkd thật từ chối / nhận đúng các bộ tham số đó (cùng luật kiểm tham số)",
		all((a is None) == (b is None) for _, a, b in cung), [x for x in cung if (x[1] is None) != (x[2] is None)])

	print("F. Quyền + ẩn mảng `ngay`")
	frappe.session.user = "ke-toan@example.com"   # không có vai BC Viewer / System Manager
	c("tài khoản không có vai bị chặn", nem(kd.get_daily_report) == "PermissionError")
	frappe.session.user = "Guest"
	c("Guest bị chặn", nem(kd.get_daily_report) == "PermissionError")
	frappe.session.user = ADMIN
	from bc.api import sections
	sections.set_hidden("ngay", 1)
	frappe.session.user = VIEWER
	try:
		kd.get_daily_report(refresh=1)
		c("mảng `ngay` đang ẩn → người xem bị chặn", False)
	except frappe.PermissionError as e:
		c("mảng `ngay` đang ẩn → người xem bị chặn", "quản trị ẩn" in str(e), str(e))
	c("chặn TRƯỚC khi xét tham số (tham số sai vẫn là lỗi quyền, không lộ lỗi tham số)",
		nem(kd.get_daily_report, 2026, 13, "abc") == "PermissionError")
	c("ẩn mảng `ngay` cũng chặn get_daily / get_orders (cùng mảng)",
		(nem(kd.get_daily), nem(kd.get_orders)) == ("PermissionError", "PermissionError"))
	frappe.session.user = ADMIN
	c("mảng ẩn: quản trị vẫn xem được", kd.get_daily_report(refresh=1)["totals"]["sales"] == 48_150_000.5)
	sections.set_hidden("ngay", 0)
	sections.set_hidden("thang", 1)
	frappe.session.user = VIEWER
	c("ẩn mảng khác (thang) không chặn màn Theo ngày", kd.get_daily_report(refresh=1)["totals"]["sales"] == 48_150_000.5)
	frappe.session.user = ADMIN
	sections.set_hidden("thang", 0)
	frappe.session.user = VIEWER

	print("G. Cache: khoá theo tháng + kênh + ngày hôm nay; refresh=1 lấy số mới")
	single("BC Settings", cache_ttl=300)
	frappe.cache().store.clear()
	try:
		a1 = bao_cao(refresh=0)
		a2 = bao_cao(refresh=0)
		c("lần 2 trả bản cache, cùng số (qua vòng JSON của cache)", (a1["meta"]["cached"], a2["meta"]["cached"]) == (False, True)
			and bo_cache(a1) == bo_cache(a2) and a1["meta"]["generated_at"] == a2["meta"]["generated_at"])
		c("khoá cache theo method", sum(k.startswith("bc:kd.get_daily_report:") for k in frappe.cache().store) == 1,
			list(frappe.cache().store))
		don("2026-10-26", NPP_B, "KH-A1", 1 * M)
		a3 = bao_cao(refresh=0)
		n1 = bao_cao(channel="npp", refresh=0)
		c("có hoá đơn mới: bản cache 'mọi kênh' còn số cũ; kênh NPP (khoá khác) tính mới — đúng payload của NPP",
			(a3["meta"]["cached"], a3["totals"]["sales"], n1["meta"]["cached"], n1["meta"]["channel"], n1["totals"]["sales"])
			== (True, 48_150_000.5, False, "npp", 30.5 * M), (a3["totals"]["sales"], n1["meta"], n1["totals"]["sales"]))
		m1 = bao_cao(channel="mt", refresh=0)
		c("mỗi kênh một khoá: MT không nhận nhầm bản của NPP / mọi kênh", (m1["meta"]["cached"], m1["meta"]["channel"],
			m1["totals"]["sales"]) == (False, "mt", 9 * M) and bao_cao(channel="npp", refresh=0)["meta"]["cached"] is True
			and bao_cao(channel="npp", refresh=0)["totals"]["sales"] == 30.5 * M, m1["meta"])
		c("chuỗi rỗng và None dùng chung một khoá (cùng là 'mọi kênh')", bao_cao(channel="", refresh=0)["meta"]["cached"] is True)
		a4 = bao_cao(refresh=1)
		a5 = bao_cao(refresh=0)
		c("refresh=1 tính lại và ghi đè cache", (a4["meta"]["cached"], a4["totals"]["sales"], a5["meta"]["cached"],
			a5["totals"]["sales"]) == (False, 49_150_000.5, True, 49_150_000.5), (a4["totals"]["sales"], a5["meta"]))
		for k in LOC:
			bao_cao(channel=k, refresh=0)              # cả 6 bộ lọc kênh đang có bản cache
		don("2026-10-26", MT, "KH-B1", 2 * M)
		r1 = bao_cao(channel="npp", refresh=1)         # bấm ↻ khi đang lọc NPP
		kia = {k: bao_cao(channel=k, refresh=0) for k in LOC}
		c("↻ ở MỘT bộ lọc kênh (refresh=1 khi lọc NPP) bỏ luôn bản cache của 5 bộ lọc kia cùng tháng: đổi bộ lọc ngay sau đó là "
			"số mới (MT 11 triệu, mọi kênh 51.150.000,5), bảng kênh giống nhau ở cả 6 bộ lọc; bản NPP vừa tính được giữ",
			[kia[k]["meta"]["cached"] for k in LOC] == [k == "npp" for k in LOC]
			and (kia["mt"]["totals"]["sales"], kia[None]["totals"]["sales"]) == (11 * M, 51_150_000.5)
			and all(kia[k]["channel_totals"] == r1["channel_totals"] for k in LOC)
			and {x["key"]: x["sales"] for x in r1["channel_totals"]}["mt"] == 11 * M,
			({str(k): (kia[k]["meta"]["cached"], kia[k]["totals"]["sales"]) for k in LOC},
				{x["key"]: x["sales"] for x in kia["mt"]["channel_totals"]}))
		s1 = bao_cao(2026, 9, refresh=0)
		c("tháng khác là khoá khác", (s1["meta"]["cached"], s1["totals"]["sales"]) == (False, 57 * M))
		bao_cao(channel="mt", refresh=1)
		c("refresh=1 của tháng 10 chỉ bỏ bản cache của tháng 10: tháng 9 còn nguyên", bao_cao(2026, 9, refresh=0)["meta"]["cached"] is True)
		don("2025-10-05", NPP_B, "KH-A1", 3 * M)
		bao_cao(refresh=1)                             # bản 10/2026 mọi kênh mới nhất nằm trong cache
		y1 = bao_cao(2025, 10, refresh=0)
		c("NĂM khác là khoá khác: 10/2025 không nhận bản cache của 10/2026 (cùng tháng, cùng kênh, cùng hôm nay) — số của chính nó",
			(y1["meta"]["cached"], y1["meta"]["start"], y1["meta"]["year"], y1["totals"]["sales"]) == (False, "2025-10-01", 2025, 3 * M)
			and bao_cao(2025, 10, refresh=0)["meta"]["cached"] is True
			and (bao_cao(refresh=0)["meta"]["start"], bao_cao(refresh=0)["totals"]["sales"]) == ("2026-10-01", 51_150_000.5),
			(y1["meta"], y1["totals"]["sales"]))
		hom_nay(2026, 10, 28)
		b1 = bao_cao(refresh=0)
		c("sang ngày mới (28/10): không dùng bản cache của hôm qua — đã qua 28 ngày", (b1["meta"]["cached"],
			b1["meta"]["days_passed"], b1["meta"]["today"], b1["days"][27]["future"]) == (False, 28, "2026-10-28", False),
			b1["meta"])
		hom_nay(2026, 10, 27)
		c("quay lại 27/10: bản cache của 27/10 còn nguyên", (bao_cao(refresh=0)["meta"]["cached"],
			bao_cao(refresh=0)["meta"]["days_passed"]) == (True, 27))
		single("BC Settings", hidden_sections="ngay")
		c("ẩn mảng rồi thì bản cache cũng không trả cho người xem", nem(bao_cao, refresh=0) == "PermissionError")
	finally:
		single("BC Settings", hidden_sections="", cache_ttl=0)
		frappe.cache().store.clear()
		hom_nay(2026, 10, 27)


# ═══════════════════════════════════════════════════════════════════════════
# H. get_daily / get_orders không đổi + luật tĩnh của method mới
# ═══════════════════════════════════════════════════════════════════════════
def khong_doi_va_tinh(c):
	from bc.api import kd
	print("H. get_daily / get_orders KHÔNG đổi so với bản e9b01f3")
	raw = open(KD_GOC, "rb").read()
	c("kd_e9b01f3.py.txt đúng là blob e9b01f3:bc/api/kd.py (git rev-parse cho cùng mã)",
		hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == BLOB_E9B01F3)
	for ten in ("get_daily", "get_orders"):
		c(f"{ten}: nguyên văn từng chữ như bản e9b01f3", nguon_ham(KD_PY, ten) == nguon_ham(KD_GOC, ten))
	goc = nap_ban_goc()
	hom_nay(2026, 10, 27)
	seed_a()
	d = kd.get_daily(2026, 10, refresh=1)
	c("get_daily tháng 10: chỉ ngày có phát sinh, số tính tay (trả về dương; opening / nháp / huỷ bị loại)", d["rows"] == [
		{"date": "2026-10-05", "sales": 20.5 * M, "returns": 0.0, "orders": 3, "return_orders": 0},
		{"date": "2026-10-12", "sales": 9_400_000.5, "returns": 1.5 * M, "orders": 3, "return_orders": 1},
		{"date": "2026-10-15", "sales": 10 * M, "returns": 2 * M, "orders": 3, "return_orders": 1},
		{"date": "2026-10-20", "sales": 1.25 * M, "returns": 900_000.0, "orders": 3, "return_orders": 1},
		{"date": "2026-10-27", "sales": 7 * M, "returns": 0.0, "orders": 1, "return_orders": 0},
		{"date": "2026-10-29", "sales": 50 * M, "returns": 1 * M, "orders": 1, "return_orders": 1}]
		and {k: d["meta"][k] for k in ("year", "month", "start", "end")}
		== {"year": 2026, "month": 10, "start": "2026-10-01", "end": "2026-10-31"}, d)
	o = kd.get_orders("2026-10-15", refresh=1)
	cu = "ĐL An Bình (tên cũ trên hoá đơn)"
	c("get_orders 15/10: 4 hoá đơn, giờ giảm dần, tên ghi trên hoá đơn, nhãn kênh, giá trị dương, cờ trả", o["rows"] == [
		{"name": "HD-1511", "customer": "KH-D1", "customer_name": "Showroom Hà Nội", "channel": "Showroom", "amount": 5 * M,
			"is_return": 0, "posting_time": "14:30"},
		{"name": "HD-1510", "customer": "KH-B1", "customer_name": "Siêu thị Xanh", "channel": "MT", "amount": 2 * M,
			"is_return": 1, "posting_time": "14:30"},
		{"name": "HD-1509", "customer": "KH-A1", "customer_name": cu, "channel": "MT", "amount": 1 * M, "is_return": 0,
			"posting_time": "11:00"},
		{"name": "HD-1508", "customer": "KH-A1", "customer_name": cu, "channel": "NPP", "amount": 4 * M, "is_return": 0,
			"posting_time": "10:15"}] and o["meta"]["date"] == "2026-10-15", o["rows"])
	c("get_orders 10/10: opening / nháp / đã huỷ không hiện", kd.get_orders("2026-10-10", refresh=1)["rows"] == [])
	sai = []
	for y, mth in ((2026, 10), (2026, 9), (2026, 8), (2026, 11), (2026, 1), (None, None)):
		if kd.get_daily(y, mth, refresh=1) != goc.get_daily(y, mth, refresh=1):
			sai.append(("get_daily", y, mth))
	for ngay_ in ("2026-10-05", "2026-10-12", "2026-10-15", "2026-10-20", "2026-10-27", "2026-10-29", "2026-10-10",
			"2026-09-10", "2026-11-01", None):
		if kd.get_orders(ngay_, refresh=1) != goc.get_orders(ngay_, refresh=1):
			sai.append(("get_orders", ngay_))
	c("cùng payload với bản e9b01f3 trên cùng dữ liệu: get_daily 6 tháng, get_orders 10 ngày", not sai, sai)
	a = bao_cao()
	theo_ngay = {r["date"]: r for r in d["rows"]}
	c("bảng ngày của get_daily_report (không lọc) khớp get_daily (số Trợ lý AI đọc) ở mọi ngày tới hôm nay",
		all({k: x[k] for k in ("sales", "returns", "orders", "return_orders")} == {k: theo_ngay.get(x["date"], {}).get(k, 0)
			for k in ("sales", "returns", "orders", "return_orders")} for x in a["days"][:27]))
	don_ngay = kd.get_orders("2026-10-15", refresh=1)["rows"]
	c("thẻ Chi tiết đơn hàng (get_orders) khớp dòng ngày 15/10: tổng bán, tổng trả, số HĐ",
		(sum(r["amount"] for r in don_ngay if not r["is_return"]), sum(r["amount"] for r in don_ngay if r["is_return"]),
			sum(1 for r in don_ngay if not r["is_return"]), sum(1 for r in don_ngay if r["is_return"]))
		== (a["days"][14]["sales"], a["days"][14]["returns"], a["days"][14]["orders"], a["days"][14]["return_orders"]))

	print("I. Luật tĩnh của get_daily_report")
	src = open(KD_PY, encoding="utf-8").read()
	tree = ast.parse(src)
	imports = []
	for n in ast.walk(tree):
		if isinstance(n, ast.Import):
			imports += [x.name for x in n.names]
		elif isinstance(n, ast.ImportFrom):
			imports.append(n.module or "")
	c("bc/api/kd.py không import module của app khác (pkd…): chỉ __future__, frappe, bc.api.*",
		all(x == "__future__" or x.split(".")[0] == "frappe" or x == "bc.api" or x.startswith("bc.api.") for x in imports)
		and "import_module" not in src and "__import__" not in src, imports)
	fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "get_daily_report")
	goi = [n for st in fn.body for n in ast.walk(st) if isinstance(n, ast.Call)]      # thân hàm (không tính decorator)
	sql = [n for n in goi if ast.unparse(n.func) == "frappe.db.sql"]
	db_khac = sorted({ast.unparse(n.func) for n in goi if ast.unparse(n.func).startswith("frappe.")
		and ast.unparse(n.func) not in ("frappe.db.sql", "frappe.throw")})
	c("chỉ đọc: 3 câu frappe.db.sql, không lời gọi frappe.* nào khác (set_value, get_doc, enqueue…)",
		len(sql) == 3 and not db_khac, (len(sql), db_khac))
	van = ["".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.args[0].values)
		if isinstance(n.args[0], ast.JoinedStr) else n.args[0].value for n in sql]
	c("mọi câu là SELECT (không INSERT / UPDATE / DELETE / ; / CURDATE / NOW)", all(
		v.strip().upper().startswith("SELECT") and not any(x in v.upper() for x in ("INSERT", "UPDATE", "DELETE", "REPLACE ",
			"ALTER", "DROP", ";", "CURDATE", "NOW(")) for v in van), van)
	noi_suy = sorted({ast.unparse(v.value) for n in sql if isinstance(n.args[0], ast.JoinedStr)
		for v in n.args[0].values if isinstance(v, ast.FormattedValue)})
	c("nội suy vào SQL chỉ là hằng của app (SI_AMOUNT, OPENING_FILTER); tham số người dùng đi qua tham số câu lệnh",
		noi_suy == ["OPENING_FILTER", "SI_AMOUNT"] and all(len(n.args) == 2 and isinstance(n.args[1], ast.Dict) for n in sql),
		noi_suy)
	frappe.db.queries.clear()
	bao_cao()
	c("chạy thật: mọi câu SQL phát ra đều là SELECT", frappe.db.queries and all(
		q.strip().upper().startswith("SELECT") for q in frappe.db.queries), [q[:60] for q in frappe.db.queries])
	than = ast.unparse(fn)
	c("riêng tư: không đọc / trả owner, modified_by, remarks, người bán, nhân viên; không trả route",
		not any(x in than for x in ("owner", "modified_by", "remarks", "sales_person", "sales_partner", "employee", "route",
			"contact", "address", "tax_id")), than[:0])
	c("tham số refresh có mặc định 0 và là tham số cuối (màn gửi refresh=1 khi bấm ↻)",
		[x.arg for x in fn.args.args] == ["year", "month", "channel", "refresh"]
		and [ast.unparse(x) for x in fn.args.defaults] == ["None", "None", "None", "0"])
	js = open(os.path.join(BC_ROOT, "bc", "public", "bc", "lib", "api.js"), encoding="utf-8").read()
	c("lib/api.js: kd.dailyReport gọi bc.api.kd.get_daily_report với year, month, channel; kd.daily và kd.orders còn nguyên",
		"dailyReport:" in js and "'bc.api.kd.get_daily_report', { year, month, channel" in js
		and "call('bc.api.kd.get_daily', { year, month })" in js and "call('bc.api.kd.get_orders', { date })" in js)
	return goc


# ═══════════════════════════════════════════════════════════════════════════
# J. Lượt ngẫu nhiên có hạt giống: so với pkd thật
# ═══════════════════════════════════════════════════════════════════════════
MOC = [(2026, 10, 27), (2026, 10, 1), (2026, 10, 31), (2026, 3, 30), (2026, 3, 31), (2026, 3, 1), (2026, 2, 28), (2026, 2, 14),
	(2026, 1, 15), (2026, 1, 31), (2028, 2, 29), (2028, 3, 31), (2026, 5, 31), (2026, 12, 31), (2027, 1, 1), (2026, 7, 30)]


def cay_ngau_nhien(rng):
	"""Cây Customer Group ngẫu nhiên có lft / rgt đúng nested set; trả danh sách tên nhóm."""
	n = rng.randint(4, 13)
	ten = [f"Nhóm {i:02d}" for i in range(n)]
	con = {t: [] for t in ten}
	cha = {ten[0]: None}
	for i in range(1, n):
		cha[ten[i]] = ten[rng.randrange(0, i)]
		con[cha[ten[i]]].append(ten[i])
	dem = [0]
	vi_tri = {}

	def duyet(t):
		dem[0] += 1
		lft = dem[0]
		for x in con[t]:
			duyet(x)
		dem[0] += 1
		vi_tri[t] = (lft, dem[0])

	duyet(ten[0])
	for t in ten:
		insert("Customer Group", name=t, customer_group_name=t, parent_customer_group=cha[t], lft=vi_tri[t][0],
			rgt=vi_tri[t][1], is_group=int(bool(con[t])))
	o = ("kenh_npp", "kenh_mt", "kenh_dulich", "kenh_showroom")
	if n >= 5 and rng.random() < 0.5:
		root = dict(zip(o, rng.sample(ten[1:], 4)))      # 4 root là 4 nhóm khác nhau (vẫn có thể lồng nhau)
	else:
		root = {}
		for f in o:
			x = rng.random()
			# root trùng nhau / lồng nhau (root đọc sau ghi đè), là gốc cây, bỏ trống, hoặc trỏ tới nhóm không còn
			root[f] = rng.choice(ten[1:] if x < 0.62 else ten) if x < 0.72 else (None if x < 0.88 else "Nhóm đã xoá")
	if not any(root.values()):
		root["kenh_npp"] = rng.choice(ten)  # không root nào → bc chuyển sang dò từ khoá (pkd thì không): ngoài phạm vi so
	single("PKD Settings", **{k: v for k, v in root.items() if v})
	return ten


def lui_thang(y, m, n):
	i = y * 12 + (m - 1) - n
	return i // 12, i % 12 + 1


def so_ngay(y, m):
	return (datetime.date(*lui_thang(y, m, -1), 1) - datetime.timedelta(days=1)).day


def kich_ban(rng):
	"""Dựng một kịch bản trong DB (hôm nay, cây nhóm, root kênh, khách, hoá đơn). Trả ((năm, tháng) truyền cho API —
	(None, None) khi xem tháng hiện tại không tham số; (năm, tháng) thật của tháng đang xem)."""
	xoa()
	today = datetime.date(*rng.choice(MOC)) if rng.random() < 0.6 else (
		datetime.date(2025, 1, 1) + datetime.timedelta(days=rng.randrange(0, 1460)))
	frappe.utils.FAKE_TODAY = today
	x = rng.random()
	lui = 0 if x < 0.45 else 1 if x < 0.65 else -1 if x < 0.75 else 2 if x < 0.85 else 12 if x < 0.9 else None
	y, m = lui_thang(today.year, today.month, lui) if lui is not None else (today.year, rng.choice((2, 3)))
	xem = (None, None) if lui == 0 and rng.random() < 0.5 else (y, m)
	nhom = cay_ngau_nhien(rng)
	kieu = rng.choice(["thuong"] * 5 + ["truoc_am", "truoc_trong", "chi_tra", "it_ngay", "it_khach"])
	khach_ = [f"KH-{i:03d}" for i in range(2 if kieu == "it_khach" else rng.randint(3, 12))]
	for i, k in enumerate(khach_):
		z = rng.random()
		if z < 0.6:
			insert("Customer", name=k, customer_name=f"Khách số {i} (hồ sơ)")
		elif z < 0.75:
			insert("Customer", name=k, customer_name="")
		elif z < 0.8:
			insert("Customer", name=k, customer_name=None)
		# còn lại: không còn hồ sơ khách
	py, pm = lui_thang(y, m, 1)
	it_ngay = {(y, m): rng.sample(range(1, so_ngay(y, m) + 1), 3), (py, pm): rng.sample(range(1, so_ngay(py, pm) + 1), 3)}
	for _ in range(rng.choice([0, 2, 6, 15, 30, 60, 60, 110])):
		z = rng.random()
		if z < 0.55 or (kieu == "truoc_trong" and z < 0.85):
			dy, dm = y, m
		elif z < 0.85:
			dy, dm = py, pm
		elif z < 0.9:
			dy, dm = lui_thang(y, m, 2)
		elif z < 0.95:
			dy, dm = lui_thang(y, m, -1)
		else:
			dy, dm = lui_thang(y, m, rng.choice((12, 3, -2)))
		ng = rng.choice(it_ngay[(dy, dm)]) if kieu == "it_ngay" and (dy, dm) in it_ngay else rng.randint(1, so_ngay(dy, dm))
		tra = kieu == "chi_tra" or rng.random() < (0.9 if kieu == "truoc_am" and (dy, dm) == (py, pm) else 0.2)
		tien = float(rng.randint(50_000, 80_000_000)) if rng.random() < 0.7 else round(rng.uniform(1_000, 50_000_000), 2)
		z = rng.random()
		if z < 0.02:
			tien = 0.0                      # hoá đơn giá trị 0
		elif z < 0.04:
			tien = tien if tra else -tien   # dữ liệu lạ: hoá đơn trả ghi số DƯƠNG / hoá đơn bán ghi số ÂM — dấu theo cờ is_return
		else:
			tien = -tien if tra else tien
		z = rng.random()
		g = rng.choice(nhom) if z < 0.85 else "Nhóm ngoài cây" if z < 0.9 else "" if z < 0.95 else None
		z = rng.random()
		ds = 1 if z < 0.86 else 0 if z < 0.93 else 2
		z = rng.random()
		mo = "No" if z < 0.86 else "Yes" if z < 0.94 else None
		don(f"{dy:04d}-{dm:02d}-{ng:02d}", g, rng.choice(khach_), tien, tra=int(tra), ds=ds, mo=mo,
			gio=f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}:00")
	return xem, (y, m)


def ngau_nhien(c, goc):
	from bc.api import kd
	print(f"J. Lượt ngẫu nhiên (hạt giống {HAT_GIONG}): {SO_KICH_BAN} kịch bản × 6 bộ lọc kênh so với pkd.get_daily_sales THẬT")
	rng = random.Random(HAT_GIONG)
	sai, sai_bat_bien, sai_cu, sai_json = [], [], [], []
	phu = dict(hien_tai=0, da_qua=0, tuong_lai=0, co_tra=0, truoc_am=0, truoc_0=0, hd_tuong_lai=0, hai_kenh=0, chi_tra=0,
		cmp_cat=0, mat_ho_so=0, khac=0, bi_loai=0, trong=0, moi_kenh=0, so_le=0)
	luot = 0
	for i in range(SO_KICH_BAN):
		xem, (y, m) = kich_ban(rng)
		ra = {}
		for k in LOC:
			b, p = bao_cao(*xem, k), pkd_that(*xem, k)
			luot += 1
			d = [f"pkd khoá lạ {x}" for x in khoa_pkd_la(p)] + lech(bo_cache(b), doi_ten(p))
			if d:
				sai.append((i, str(frappe.utils.FAKE_TODAY), xem, k, d[:4]))
			if "-0.0" in json.dumps(b, allow_nan=False):
				sai_json.append((i, k))
			ra[k] = b
		a, t = ra[None], ra[None]["totals"]
		# Bất biến nội tại (không dựa vào pkd): cộng ngày = tổng; cộng 5 bộ lọc = không lọc; cộng khách = tổng; bảng kênh = tổng
		for k in LOC:
			x, tt = ra[k], ra[k]["totals"]
			if not (gan(sum(d["sales"] for d in x["days"]), tt["sales"]) and gan(sum(d["returns"] for d in x["days"]), tt["returns"])
					and gan(sum(c_["sales"] for c_ in x["customers"]), tt["sales"])
					and gan(sum(c_["returns"] for c_ in x["customers"]), tt["returns"])
					and sum(c_["orders"] for c_ in x["customers"]) == tt["orders"] == sum(d["orders"] for d in x["days"])
					and sum(c_["return_orders"] for c_ in x["customers"]) == tt["return_orders"]
					and gan(tt["net"], tt["sales"] - tt["returns"]) and tt["buyers"] <= len({c_["customer"] for c_ in x["customers"]})
					and all(d["buyers"] <= d["orders"] for d in x["days"])):
				sai_bat_bien.append((i, k, "cộng ngày / khách ≠ tổng"))
		if not (all(gan(sum(ra[k]["totals"][f] for k in KENH), t[f]) for f in ("sales", "returns", "net", "prev_sales_aligned",
				"prev_net_aligned")) and sum(ra[k]["totals"]["orders"] for k in KENH) == t["orders"]
				and all(gan(x["sales"], ra[x["key"]]["totals"]["sales"]) and gan(x["returns"], ra[x["key"]]["totals"]["returns"])
					for x in a["channel_totals"])):
			sai_bat_bien.append((i, None, "5 bộ lọc cộng lại ≠ không lọc / bảng kênh ≠ tổng của bộ lọc"))
		# get_daily / get_orders: bản hiện tại = bản e9b01f3; bảng ngày khớp get_daily
		gd = kd.get_daily(y, m, refresh=1)
		ngay_thu = f"{y:04d}-{m:02d}-{rng.randint(1, so_ngay(y, m)):02d}"
		if gd != goc.get_daily(y, m, refresh=1) or kd.get_orders(ngay_thu, refresh=1) != goc.get_orders(ngay_thu, refresh=1):
			sai_cu.append((i, y, m, ngay_thu))
		theo_ngay = {r["date"]: r for r in gd["rows"]}
		khong = {"sales": 0.0, "returns": 0.0, "orders": 0, "return_orders": 0}
		for d in a["days"]:   # get_daily liệt kê cả hoá đơn ghi ngày sau hôm nay; báo cáo thì chưa tính
			r = khong if d["future"] else theo_ngay.get(d["date"], khong)
			if not (gan(d["sales"], r["sales"]) and gan(d["returns"], r["returns"]) and d["orders"] == r["orders"]
					and d["return_orders"] == r["return_orders"]):
				sai_cu.append((i, d["date"], "bảng ngày ≠ get_daily, hoặc ngày chưa tới mà có số"))
		# Độ phủ của dữ liệu ngẫu nhiên
		mt = a["meta"]
		phu["hien_tai" if mt["is_current"] else "da_qua" if mt["days_passed"] else "tuong_lai"] += 1
		phu["co_tra"] += t["returns"] > 0
		phu["truoc_am"] += any(ra[k]["totals"]["prev_net_aligned"] < 0 and ra[k]["totals"]["net_growth_pct"] is not None for k in LOC)
		phu["truoc_0"] += any(ra[k]["totals"]["prev_sales_aligned"] == 0 and ra[k]["totals"]["sales"] > 0 for k in LOC)
		phu["hd_tuong_lai"] += mt["is_current"] and any(r["date"] > mt["today"] for r in gd["rows"])
		dong = [(x["date"], x["customer"]) for k in KENH for x in ra[k]["customers"]]
		phu["hai_kenh"] += len(dong) > len(set(dong))   # một (ngày, khách) có hoá đơn ở hai KÊNH → kênh theo dòng đọc sau
		phu["chi_tra"] += any(x["orders"] == 0 and x["return_orders"] > 0 for x in a["customers"])
		phu["cmp_cat"] += mt["cmp_days"] < mt["days_passed"]
		phu["mat_ho_so"] += any(x["customer_name"] == x["customer"] for x in a["customers"])
		phu["khac"] += ra["khac"]["totals"]["orders"] > 0
		phu["bi_loai"] += bool(frappe.db.sql("""SELECT 1 FROM `tabSales Invoice` WHERE posting_date BETWEEN %s AND %s
			AND (docstatus != 1 OR is_opening = 'Yes') LIMIT 1""", (mt["start"], mt["end"])))
		phu["trong"] += not a["customers"]
		phu["moi_kenh"] += sum(1 for x in a["channel_totals"] if x["sales"]) >= 4
		phu["so_le"] += t["sales"] != int(t["sales"])
	c(f"{SO_KICH_BAN} kịch bản × 6 bộ lọc = {luot} lượt: MỌI khoá của bc = pkd thật qua bảng đổi tên (so cả kiểu, đúng thứ tự dòng)",
		luot == SO_KICH_BAN * 6 >= 900 and not sai, sai[:5])
	c("không payload nào có -0.0 / NaN (trả về là số dương sạch)", not sai_json, sai_json[:5])
	c("bất biến nội tại ở mọi kịch bản: cộng ngày = cộng khách = tổng; 5 bộ lọc cộng lại = không lọc; bảng kênh = tổng từng bộ lọc",
		not sai_bat_bien, sai_bat_bien[:5])
	c("get_daily / get_orders: bản hiện tại = bản e9b01f3 ở mọi kịch bản; bảng ngày (không lọc) khớp get_daily từng ngày tới hôm nay, "
		"ngày chưa tới toàn số 0",
		not sai_cu, sai_cu[:5])
	nguong = dict(hien_tai=50, da_qua=40, tuong_lai=12, co_tra=80, truoc_am=20, truoc_0=50, hd_tuong_lai=15, hai_kenh=20,
		chi_tra=60, cmp_cat=20, mat_ho_so=80, khac=60, bi_loai=80, trong=15, moi_kenh=15, so_le=60)
	c("độ phủ của lượt ngẫu nhiên: tháng hiện tại / đã qua / tương lai, hoá đơn trả, kỳ trước âm / bằng 0, hoá đơn ngày sau hôm nay, "
		"khách hai kênh cùng ngày, khách chỉ trả, cmp_days bị chặn, khách mất hồ sơ, kênh Khác, hoá đơn bị loại, tháng trống, "
		"≥ 4 kênh có số, số tiền lẻ", all(phu[k] >= v for k, v in nguong.items()),
		{k: (phu[k], v) for k, v in nguong.items() if phu[k] < v} or phu)
	return phu


if __name__ == "__main__":
	c = Check()
	reset()
	bc_settings()
	try:
		import pkd.api.daily as PKD
		PKD._guard = lambda *a, **k: None   # chỉ so số; quyền của pkd (vai Phòng Kinh doanh) không thuộc phạm vi
	except Exception as e:  # noqa: BLE001
		c("nạp được pkd.api.daily THẬT (app pkd nằm cạnh repo bc)", False, repr(e))
		c.done()
	tinh_tay(c)
	tham_so_quyen_cache(c)
	goc = khong_doi_va_tinh(c)
	ngau_nhien(c, goc)
	hom_nay(2026, 10, 27)
	c.done()

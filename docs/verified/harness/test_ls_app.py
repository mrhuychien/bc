"""Bộ thử cổng số cũ cho app khác: bc.api._ls_app + phần mới của bc.api._ls nó dùng (lọc theo khách, khoảng tháng tu / den,
moc_khach) + thân không kiểm quyền của bc.api.ls (_xem_tong_quan, _xem_bang, _xem_thang).

DB riêng (BC_TEST_DB, mặc định bc_test_ls_app), dựng bằng ls_seed.world(). Kỳ vọng tính từ dòng TRẦN của thế giới thử bằng
ls_seed.naive_hist hoặc vòng lặp nhỏ trong file này — không gọi code đang thử để ra kỳ vọng. Không mạng.

Chạy: BC_TEST_DB=bc_test_ls_app python3 -B test_ls_app.py
"""
import ast
import copy
import datetime
import inspect
import os
import random

os.environ.setdefault("BC_TEST_DB", "bc_test_ls_app")

import ls_seed as S  # noqa: E402  (nạp seed: sys.path, bỏ qua khi không có MariaDB)
from seed import Check, drop_doctype, reset  # noqa: E402

import frappe  # noqa: E402  (giả)
import ls_fixture as F  # noqa: E402
from paths import BC_ROOT  # noqa: E402

from bc.api import _common, _ls, _ls_app, _ls_kd, ls  # noqa: E402

D = datetime.date
KENH = ("npp", "mt", "dulich", "showroom", "khac")
SO = ("sales", "returns", "net", "qty", "cartons")
c = Check()


def bo(x):
	"""Payload bỏ hai khoá run_cached thêm."""
	x = copy.deepcopy(x)
	for k in ("cached", "generated_at"):
		x["meta"].pop(k, None)
	return x


def loi(fn, *a, **k):
	try:
		fn(*a, **k)
	except Exception as e:  # noqa: BLE001
		return type(e).__name__
	return None


def the(user):
	frappe.session.user = user


def rieng(w, khach):
	"""Thế giới chỉ còn dòng của các khách cũ nối tới `khach` (tập Customer)."""
	w2 = copy.copy(w)
	w2.rows = [r for r in w.rows if w.links["customers"][r["customer"]] in khach]
	return w2


def nhom_tet_la(w, nhom):
	"""Thế giới mà hàng Tết của mã ĐÃ NỐI là các Item Group trong `nhom`, không phải một nhóm của BC Settings; mã chưa nối giữ
	nguyên loại."""
	w2 = copy.copy(w)
	w2.kind = dict(w.kind)
	for ma, song in w.links["items"].items():
		g = w.item_group.get(song) if song else None
		if g:
			w2.kind[ma] = "tet" if g in nhom else "traditional" if g == "Hàng truyền thống" else "other"
	return w2


def so(row):
	return {k: row[k] for k in SO}


def cong_bo(nh):
	return {k: S.published(v) for k, v in nh["rows"].items()}


# ═══ 1. Hợp đồng: đọc mã nguồn ═══════════════════════════════════════════════
def ma_nguon():
	print("\n── hợp đồng ──")
	cay = ast.parse(open(os.path.join(BC_ROOT, "bc", "api", "_ls_app.py"), encoding="utf-8").read())
	ham = {n.name: n for n in cay.body if isinstance(n, ast.FunctionDef)}
	c("PHIEN_BAN = 2", _ls_app.PHIEN_BAN == 2)
	c("đủ hàm công khai của hợp đồng", {k for k in ham if not k.startswith("_")} == {"trang_thai", "do_phu", "tong_quan",
		"bang", "thang", "cua_so", "theo_thang", "moc_khach", "nhan", "quen_kenh"})
	c("không hàm nào whitelisted", all(not n.decorator_list for n in ham.values()))
	chu = {x.attr if isinstance(x, ast.Attribute) else x.id for x in ast.walk(cay) if isinstance(x, (ast.Attribute, ast.Name))}
	c("không _guard, không ghi log, không ghi DB", not chu & {"_guard", "log_error", "set_value", "set_single_value",
		"commit", "whitelist"})
	chu_ky = {k: list(inspect.signature(getattr(_ls_app, k)).parameters) for k in ("trang_thai", "do_phu", "tong_quan", "bang",
		"thang", "cua_so", "theo_thang", "moc_khach", "nhan", "quen_kenh")}
	c("tham số từng hàm", chu_ky == {"trang_thai": [], "do_phu": [], "tong_quan": ["channel", "refresh"],
		"bang": ["dim", "channel", "refresh"], "thang": ["year", "month", "channel", "refresh"],
		"cua_so": ["ky", "by", "kind", "channels", "channel_mode", "tet", "khach", "phu", "nhom_tet"],
		"theo_thang": ["tu", "den", "by", "kind", "channels", "channel_mode", "khach", "nhom_tet"], "moc_khach": [],
		"nhan": ["by"], "quen_kenh": []},
		chu_ky)
	cay = ast.parse(open(os.path.join(BC_ROOT, "bc", "api", "ls.py"), encoding="utf-8").read())
	ham = {n.name: n for n in cay.body if isinstance(n, ast.FunctionDef)}
	for ten, than, mang in (("get_overview", "_xem_tong_quan", "lich-su"), ("get_matrix", "_xem_bang", "lich-su"),
			("get_month_ref", "_xem_thang", "ngay")):
		viec = [x for x in ham[ten].body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]
		c(f"{ten}: whitelisted, _guard('{mang}') rồi trả {than}()", len(viec) == 2 and len(ham[ten].decorator_list) == 1
			and ast.unparse(viec[0]) == f"_guard('{mang}')" and ast.unparse(viec[1]).startswith(f"return {than}("),
			[ast.unparse(x) for x in viec])
		c(f"{than}: không whitelisted", not ham[than].decorator_list)
	dung = {n.name for n in cay.body if isinstance(n, ast.FunctionDef) and n.decorator_list}
	c("ls.py chỉ có ba method whitelisted", dung == {"get_overview", "get_matrix", "get_month_ref"}, dung)


# ═══ 2. Cùng payload với method của bc, không cần vai trò của bc ══════════════
def payload(w):
	print("\n── payload ──")
	the("viewer@example.com")
	goc = {k: bo(ls.get_overview(k, refresh=1)) for k in ("", *KENH)}
	bang = {(d, k): bo(ls.get_matrix(d, k, refresh=1)) for d in ("khach", "hang", "tinh") for k in ("", "npp", "khac")}
	thang = {(y, m, k): bo(ls.get_month_ref(y, m, k, refresh=1)) for y, m in ((2026, 10), (2026, 4), (2026, 3), (2027, 5))
		for k in ("", "mt")}
	the("kd@example.com")
	c("người không có vai trò của bc: ba method của bc từ chối", {loi(ls.get_overview), loi(ls.get_matrix, "khach"),
		loi(ls.get_month_ref, 2026, 10)} == {"PermissionError"})
	c("tong_quan = get_overview (mọi kênh)", all(bo(_ls_app.tong_quan(k, 1)) == v for k, v in goc.items()))
	c("bang = get_matrix (ba bảng × kênh)", all(bo(_ls_app.bang(d, k, 1)) == v for (d, k), v in bang.items()))
	c("thang = get_month_ref", all(bo(_ls_app.thang(y, m, k, 1)) == v for (y, m, k), v in thang.items()))
	c("tham số sai vẫn bị chặn", loi(_ls_app.bang, "nhanvien") == "ValidationError"
		and loi(_ls_app.tong_quan, "abc") == "ValidationError" and loi(_ls_app.thang, 2026, 13) == "ValidationError")
	frappe.db.set_single_value("BC Settings", "cache_ttl", 300)
	frappe.cache().store.clear()
	_ls_app.tong_quan("npp")
	the("viewer@example.com")
	c("chung cache với tab của bc", ls.get_overview("npp")["meta"]["cached"] is True)
	frappe.db.set_single_value("BC Settings", "cache_ttl", 0)
	frappe.cache().store.clear()
	the("kd@example.com")


# ═══ 3. Trạng thái ════════════════════════════════════════════════════════════
def trang_thai(w):
	print("\n── trạng thái ──")
	t = _ls_app.trang_thai()
	c("đang dùng", (t["v"], t["ready"], t["available"], t["in_reports"], t["ly_do"], t["cutover"], t["first"],
		t["fy_start_month"], t["season_start_month"]) == (2, True, True, True, None, "2026-04", w.first, 5, 11), t)
	c("lúc nạp + dấu", bool(t["imported_at"]) and t["stamp"].startswith(_ls.stamp() + "|"))
	dau = t["stamp"]
	frappe.db.set_single_value("BC Settings", "ls_in_reports", 0)
	t = _ls_app.trang_thai()
	c("tắt công tắc: tab còn, báo cáo không", (t["available"], t["in_reports"], t["ly_do"], t["cutover"]) ==
		(True, False, "dang_tat", "2026-04") and t["stamp"] != dau)
	frappe.db.set_single_value("BC Settings", "ls_in_reports", 1)
	for moc in ("", "2026-13", "04/2026"):
		frappe.db.set_single_value("BC Settings", "ls_cutover", moc)
		t = _ls_app.trang_thai()
		c(f"mốc {moc!r}: chưa có mốc", (t["ready"], t["available"], t["in_reports"], t["ly_do"], t["cutover"], t["first"]) ==
			(True, False, False, "chua_co_moc", None, None), t)
	frappe.db.set_single_value("BC Settings", "ls_cutover", "2020-01")
	t = _ls_app.trang_thai()
	c("mốc trước tháng đầu: không tháng nào được dùng", t["available"] and t["first"] is None and t["cutover"] == "2020-01")
	c("… cua_so / theo_thang / moc_khach rỗng", not _ls_app.cua_so({"x": ("2025-01-01", "2025-12-31")})["x"]["used"]
		and _ls_app.theo_thang("2025-01", "2025-12") == {} and _ls_app.moc_khach() == {})
	frappe.db.set_single_value("BC Settings", "ls_cutover", "2026-04")
	c("về như cũ", _ls_app.trang_thai()["stamp"] == dau)
	khach = next(x for x in w.links["customers"].values() if x)
	ma = next(x for x in w.links["items"].values() if x)
	tet = frappe.get_cached_doc("BC Settings").tet_dates[0].name

	def doi(viec, tra):
		viec()
		moi = _ls_app.trang_thai()["stamp"]
		tra()
		return moi != dau and _ls_app.trang_thai()["stamp"] == dau

	def cot(dt, ten, truong, gia_tri):
		cu = frappe.db.get_value(dt, ten, truong)
		return doi(lambda: frappe.db.set_value(dt, ten, truong, gia_tri), lambda: frappe.db.set_value(dt, ten, truong, cu))

	c("đổi nhóm / tên một khách, một mã hàng đang dùng, nhóm Tết, nhóm truyền thống, ngày Tết: dấu đổi; đổi lại thì về như cũ", all([
		cot("Customer", khach, "customer_group", "Nhóm khác (thử)"), cot("Customer", khach, "customer_name", "Tên khác (thử)"),
		cot("Item", ma, "item_group", "Nhóm khác (thử)"), cot("Item", ma, "item_name", "Tên khác (thử)"),
		*(doi(lambda f=f: frappe.db.set_single_value("BC Settings", f, "Nhóm khác (thử)"),
			lambda f=f, x=frappe.db.get_single_value("BC Settings", f): frappe.db.set_single_value("BC Settings", f, x))
			for f in ("tet_item_group", "traditional_item_group")),
		cot("BC Tet Date", tet, "tet_date", "2023-01-23")]))
	c("sửa thứ khác của khách / mã hàng: dấu giữ nguyên", not cot("Item", ma, "modified", "2031-01-01")
		and not cot("Customer", khach, "modified", "2031-01-01"))


def kenh(w):
	print("\n── bản đồ nhóm khách → kênh ──")
	doc = lambda: so(_ls_app.cua_so({"x": ("2025-05-01", "2026-04-30")}, channels="mt", channel_mode="current")["x"]["total"])  # noqa: E731
	goc = doc()
	nhom = next(g for g, k in _common.channel_map().items() if k == "npp" and any(
		w.customer_group.get(x) == g for x in w.links["customers"].values() if x))
	that = _common.channel_map
	ban_do = {**that(), nhom: "mt"}
	frappe.cache().set_value(_common._CHANNEL_KEY, ban_do)
	moi = doc()
	c("số theo kênh đi theo bản đồ đang nhớ", moi["sales"] > goc["sales"], (goc, moi))
	_ls_app.quen_kenh()
	c("quen_kenh: đọc lại bản đồ, số về đúng", doc() == goc and that() == {**ban_do, nhom: "npp"})


def chua_co():
	print("\n── chưa nạp / chưa migrate ──")
	frappe.db.sql("DELETE FROM `tabBC Sales History`")
	t = _ls_app.trang_thai()
	c("bảng trống: chưa nạp", (t["ready"], t["available"], t["ly_do"]) == (True, False, "chua_nap"), t)
	c("đọc số khi chưa nạp: rỗng, không lỗi", _ls_app.cua_so({"x": ("2025-01-01", "2025-12-31")})["x"]["total"]["sales"] == 0
		and _ls_app.theo_thang("2025-01", "2025-12", by="customer") == {} and _ls_app.moc_khach() == {}
		and _ls_app.nhan("customer") == {} and _ls_app.tong_quan(refresh=1)["meta"]["available"] is False)
	drop_doctype("BC Sales History")
	t = _ls_app.trang_thai()
	c("mất bảng: chưa migrate, không ném lỗi", (t["ready"], t["available"], t["in_reports"], t["ly_do"], t["stamp"]) ==
		(False, False, False, "chua_migrate", ""), t)


# ═══ 4. Số ════════════════════════════════════════════════════════════════════
def cua_so(w):
	print("\n── cua_so ──")
	r = random.Random(20261224)
	khach_noi = sorted({x for x in w.links["customers"].values() if x})
	sai = []
	for i in range(140):
		a = D(2022, 11, 1) + datetime.timedelta(days=r.randrange(1500))
		b = a + datetime.timedelta(days=r.randrange(400))
		if i % 3 == 0:
			a = a.replace(day=1)
		by = r.choice((None, "channel", "customer", "item", "kind", "province", "period"))
		mode = r.choice(("old", "current"))
		kenh = r.choice((None, "", "npp", "mt", "khac", {"npp", "khac"}))
		loai = r.choice((None, None, "tet", "other"))
		khach = r.choice((None, None, r.choice(khach_noi), set(r.sample(khach_noi, 5))))
		w2 = w if khach is None else rieng(w, {khach} if isinstance(khach, str) else khach)
		x = _ls_app.cua_so({"x": (a, b)}, by=by, kind=loai, channels=kenh, channel_mode=mode, khach=khach)["x"]
		n = S.naive_hist(w2, a, b, kind=loai, by=by, channels=kenh or None, mode=mode)
		if x["total"] != S.published(n["total"]) or {k: so(v) for k, v in x["rows"].items()} != cong_bo(n):
			sai.append((a, b, by, mode, kenh, loai, khach))
	c("140 cửa sổ ngẫu nhiên khớp dòng trần (mọi chiều, kênh, loại, khách)", not sai, sai[:3])
	sai, khac = [], 0
	for i in range(60):   # app gọi tự khai nhóm hàng Tết
		nhom = r.choice((["Hàng Tết", "Sản phẩm khác"], {"Hàng truyền thống"}, ("Hàng Tết",), [], ["Nhóm không có thật"]))
		a = D(2023, 1, 1) + datetime.timedelta(days=r.randrange(1100))
		b = a + datetime.timedelta(days=r.randrange(400))
		by, loai = r.choice((None, "channel", "customer", "item", "kind", "period")), r.choice((None, "tet", "tet", "traditional", "other"))
		x = _ls_app.cua_so({"x": (a, b)}, by=by, kind=loai, channel_mode="current", nhom_tet=nhom)["x"]
		n = S.naive_hist(nhom_tet_la(w, nhom), a, b, kind=loai, by=by, mode="current")
		if x["total"] != S.published(n["total"]) or {k: so(v) for k, v in x["rows"].items()} != cong_bo(n):
			sai.append((a, b, by, loai, nhom))
		khac += x["total"] != _ls_app.cua_so({"x": (a, b)}, by=by, kind=loai, channel_mode="current")["x"]["total"]
	c("nhom_tet: 60 cửa sổ khớp dòng trần, và có chỗ khác hẳn khi không truyền", not sai and khac > 10, (sai[:3], khac))
	nam = ("2025-05-01", "2026-04-30")
	c("nhom_tet = nhóm của BC Settings: y như không truyền", all(_ls_app.cua_so({"x": nam}, by=b, kind=k, nhom_tet=["Hàng Tết"]) ==
		_ls_app.cua_so({"x": nam}, by=b, kind=k) for b in ("item", "kind", "customer", "group") for k in (None, "tet", "other")))
	x = _ls_app.cua_so({"a": ("2025-05-01", "2026-04-30"), "b": ("2025-12-01", "2025-12-24"), "c": ("2026-06-01", "2026-06-30")})
	c("nhiều cửa sổ một lần: chất lượng, dùng / không dùng", [(v["used"], v["q"], v["gap"]) for v in x.values()] ==
		[(True, "exact", []), (True, "est", []), (False, "exact", [])])
	c("khách không nối / không có thật: 0", _ls_app.cua_so({"x": ("2025-01-01", "2025-12-31")}, khach="Không có khách này")["x"]
		["total"]["sales"] == 0 and _ls_app.cua_so({"x": ("2025-01-01", "2025-12-31")}, khach=[])["x"]["total"]["sales"] == 0
		and _ls_app.cua_so({"x": ("2025-01-01", "2025-12-31")}, khach=[None, ""])["x"]["total"]["sales"] == 0)
	p = _ls_app.do_phu()
	c("do_phu", p == {"cutover": "2026-04", "dau": w.first, "moi": "2026-05"}, p)
	frappe.db.set_single_value("BC Settings", "ls_cutover", "2026-02")
	p = _ls_app.do_phu()
	x = _ls_app.cua_so({"x": ("2026-01-01", "2026-06-30"), "y": ("2022-11-01", "2023-01-31")}, phu=p)
	c("mốc sớm hơn tháng hệ thống mới bán đều: tháng 3, 4 là tháng hở", x["x"]["gap"] == ["2026-03", "2026-04"], x["x"]["gap"])
	c("trước tháng đầu số cũ cũng là tháng hở", x["y"]["gap"] == ["2022-11", "2022-12"], x["y"]["gap"])
	c("không truyền phu: tự đọc, cùng kết quả", _ls_app.cua_so({"x": ("2026-01-01", "2026-06-30"),
		"y": ("2022-11-01", "2023-01-31")}) == x)
	frappe.db.set_single_value("BC Settings", "ls_cutover", "2026-04")


def theo_thang(w):
	print("\n── theo_thang ──")
	r = random.Random(7)
	khach_noi = sorted({x for x in w.links["customers"].values() if x})
	sai = []
	for _i in range(60):
		t1 = _ls.add_month("2022-10", r.randrange(45))
		t2 = _ls.add_month(t1, r.randrange(-1, 18))
		by = r.choice((None, "channel", "customer", "item", "kind", "province"))
		mode = r.choice(("old", "current"))
		kenh = r.choice((None, "", "npp", "dulich"))
		khach = r.choice((None, r.choice(khach_noi)))
		w2 = w if khach is None else rieng(w, {khach})
		x = _ls_app.theo_thang(t1, t2, by=by, channels=kenh, channel_mode=mode, khach=khach)
		mong, t = {}, t1
		while t <= t2:
			n = S.naive_hist(w2, _ls.month_start(t), _ls.month_end(t), by=by, channels=kenh or None, mode=mode)
			nhom = n["rows"] if by else ({None: n["total"]} if any(n["total"].values()) else {})
			for k, v in nhom.items():
				mong.setdefault(k, {})[t] = S.published(v)
			t = _ls.add_month(t, 1)
		if x != mong:
			sai.append((t1, t2, by, mode, kenh, khach))
	c("60 khoảng tháng ngẫu nhiên khớp dòng trần", not sai, sai[:3])
	w2 = nhom_tet_la(w, {"Hàng Tết", "Sản phẩm khác"})
	mong, t = {}, "2024-11"
	while t <= "2026-04":
		for k, v in S.naive_hist(w2, _ls.month_start(t), _ls.month_end(t), kind="tet", by="customer", mode="current")["rows"].items():
			mong.setdefault(k, {})[t] = S.published(v)
		t = _ls.add_month(t, 1)
	x = _ls_app.theo_thang("2024-11", "2026-04", by="customer", kind="tet", channel_mode="current", nhom_tet=["Hàng Tết",
		"Sản phẩm khác"])
	c("nhom_tet: theo tháng khớp dòng trần, khác khi không truyền", x == mong and x != _ls_app.theo_thang("2024-11", "2026-04",
		by="customer", kind="tet", channel_mode="current"))
	c("tháng sai mẫu: lỗi lập trình", loi(_ls_app.theo_thang, "2025-13", "2026-01") == "ValueError"
		and loi(_ls_app.theo_thang, "2025-01", "04/2026") == "ValueError")
	tron = _ls.series(by="customer", group="fy", channel_mode="current")
	c("series không tu / den: như trước", tron == _ls.series(by="customer", group="fy", channel_mode="current", tu=w.first,
		den=w.cutover) and bool(tron))
	x = _ls.series(group="fy", tu="2024-03", den="2025-06")
	mong = {}
	for fy, a, b in ((2023, "2024-03", "2024-04"), (2024, "2024-05", "2025-04"), (2025, "2025-05", "2025-06")):
		mong[(fy, None)] = S.published(S.naive_hist(w, _ls.month_start(a), _ls.month_end(b))["total"])
	c("series theo năm TC có tu / den: năm bị cắt chỉ tính tháng trong khoảng", x == mong)


def mong_moc(w, noi=None):
	"""Tháng mua đầu / cuối của từng khách đang dùng, tính từ dòng trần. noi: {khách cũ: Customer} thay liên kết của w."""
	mong = {}
	for r in w.rows:
		k = (noi or w.links["customers"])[r["customer"]]
		if not k or r["sales"] <= 0 or not w.first <= r["month"] <= w.cutover:
			continue
		x = mong.setdefault(k, {"dau": r["month"], "cuoi": r["month"]})
		x["dau"], x["cuoi"] = min(x["dau"], r["month"]), max(x["cuoi"], r["month"])
	return mong


def moc(w):
	print("\n── moc_khach ──")
	mong = mong_moc(w)
	x = _ls_app.moc_khach()
	c("tháng mua đầu / cuối khớp dòng trần", x == mong and len(x) > 5, (len(x), len(mong)))
	# Hai khách cũ có khoảng mua khác nhau nối cùng một Customer: gộp thành một khoảng
	don = {o: mong_moc(w, {**{k: None for k in w.links["customers"]}, o: "x"}).get("x") for o in w.links["customers"]}
	cap = [(a, b) for a in don for b in don if don[a] and don[b] and don[a]["dau"] < don[b]["dau"] and
		don[a]["cuoi"] < don[b]["cuoi"] and w.links["customers"][b]]
	c("thế giới thử có cặp khách cũ khoảng mua lệch nhau", bool(cap))
	for a, b in cap[:2]:
		noi = {**w.links["customers"], a: w.links["customers"][b]}
		cu = frappe.db.sql("SELECT customer FROM `tabBC Sales History Customer` WHERE customer_name = %s", (a,))[0][0]
		frappe.db.sql("UPDATE `tabBC Sales History Customer` SET customer = %s WHERE customer_name = %s", (noi[a], a))
		frappe.cache().store.clear()
		c("hai khách cũ nối một khách: một khoảng tháng chung", _ls_app.moc_khach() == mong_moc(w, noi))
		frappe.db.sql("UPDATE `tabBC Sales History Customer` SET customer = %s WHERE customer_name = %s", (cu, a))
		frappe.cache().store.clear()
	c("chỉ khách đang dùng đã nối, không khoá 'ls:'", all(not k.startswith("ls:") for k in x) and set(x) <=
		{v for v in w.links["customers"].values() if v})
	n = _ls_app.nhan("customer")
	c("nhan = labels", n == _ls.labels("customer") and _ls_app.nhan("item") == _ls.labels("item") and bool(n))


def dong_le():
	"""Dòng ghi sai ngày trước khi hệ thống cũ bán đều + khách chỉ có dòng trả về: không vào moc_khach."""
	print("\n── dòng lẻ trước tháng đầu ──")
	kh = [x for x, v in F.KHOP_KHACH.items() if v]
	ma = F.du_lieu()["items"][0]["code"]
	ban = {}
	for r in F.du_lieu()["rows"]:
		if r["sales"] > 0:
			ban.setdefault(r["customer"], set()).add(r["month"])
	muon = next(k for k in kh if min(ban[k]) > "2023-03")   # khách mua lần đầu sau 03/2023: thêm dòng chỉ trả về trước đó
	w = S.world(live=False, them=[F.dong("2019-03", kh[0], ma, 1_000_000), F.dong("2023-02", muon, ma, 0, 500_000)])
	x = _ls_app.moc_khach()
	c("tháng đầu số cũ vẫn là tháng bán đều", w.first == "2023-01" and _ls_app.trang_thai()["first"] == "2023-01")
	c("dòng lẻ 03/2019 không kéo lùi tháng mua đầu", all(v["dau"] >= "2023-01" for v in x.values()) and bool(x))
	c("tháng chỉ có hàng trả về không phải tháng mua", x == mong_moc(w) and x[w.links["customers"][muon]]["dau"] > "2023-02")


def chi_doc(w):
	print("\n── chỉ đọc ──")
	tu = len(frappe.db.queries)
	_ls_app.trang_thai()
	_ls_app.do_phu()
	_ls_app.tong_quan("npp", 1)
	_ls_app.bang("tinh", None, 1)
	_ls_app.thang(2026, 10, None, 1)
	_ls_app.cua_so({"x": ("2025-05-01", "2025-12-24")}, by="customer")
	_ls_app.theo_thang("2025-05", "2026-04", by="customer")
	_ls_app.moc_khach()
	cau = frappe.db.queries[tu:]
	c("mọi câu là SELECT", bool(cau) and all(str(q).lstrip(" \t\n(").lower().startswith("select") for q in cau))
	c("không ghi Error Log", not frappe.LOGGED)


def main():
	frappe.ROLES["kd@example.com"] = ["Sales Dashboard"]
	ma_nguon()
	w = S.world()
	payload(w)
	trang_thai(w)
	kenh(w)
	cua_so(w)
	theo_thang(w)
	moc(w)
	chi_doc(w)
	dong_le()
	chua_co()
	reset()
	the("viewer@example.com")
	c.done()


if __name__ == "__main__":
	main()

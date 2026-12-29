"""Ẩn / hiện mảng báo cáo: bc.api.sections (chỉ quản trị) + _guard("<mảng>") ở MỌI method báo cáo.

Kiểm tĩnh (AST): mọi method @frappe.whitelist của bc.api gọi _guard đúng mảng ở dòng đầu — method mới quên khai
mảng thì đỏ. Kiểm động trên MariaDB: ẩn từng mảng → người xem gọi method của mảng đó bị chặn, quản trị vẫn qua,
mảng khác không bị ảnh hưởng; cache dùng chung không lách được; dữ liệu lưu rác vẫn đọc an toàn.
"""
import ast
import glob
import importlib
import inspect
import os
import re

from seed import Check, bc_settings, reset, single
from paths import BC_ROOT

import frappe  # noqa: E402

VIEWER, ADMIN, SM = "viewer@example.com", "Administrator", "sm@example.com"  # SM: quản trị KHÔNG phải Administrator
# method → mảng (route bỏ "/"). Đổi bảng này phải là quyết định có chủ ý.
EXPECTED = {
	"live.get_snapshot": "thoi-gian-thuc",
	"hoat_dong.get_live": "hoat-dong", "hoat_dong.get_day": "hoat-dong",
	"ai.get_feed": "tro-ly", "ai.get_badge": "tro-ly",
	"ai.get_qa": "tro-ly", "ai.ask": "tro-ly", "ai.get_answer": "tro-ly",   # hỏi đáp (P3)
	"kd.get_summary": "tong-quan", "kd.get_channels": "tong-quan", "kd.get_item_groups": "tong-quan",
	"kd.get_top_customers": "tong-quan", "kd.get_daily": "ngay", "kd.get_daily_report": "ngay", "kd.get_orders": "ngay",
	"kd.get_monthly": "thang",
	"kd.get_provinces": "tinh-thanh", "kd.get_top_products": "san-pham",
	"ls.get_overview": "lich-su", "ls.get_matrix": "lich-su", "ls.get_month_ref": "ngay",
	"tet.get_npp_growth": "tet", "tet.get_npp_detail": "tet", "tet.get_mt_detail": "tet", "tet.get_items": "tet",
	"sx_hop.get_overview": "san-xuat", "sx_hop.get_day": "san-xuat", "sx_hop.get_compare": "san-xuat",
	"sx.get_items": "sx-tet", "sx.get_daily_summary": "sx-tet", "sx.get_daily_detail": "sx-tet",
	"cn.get_receivables": "cong-no", "cn.get_payables": "phai-tra",
	"cn_ct.get_customer": "cong-no", "cn_ct.get_customer_ledger": "cong-no",
	"cn_ct.get_supplier": "phai-tra", "cn_ct.get_supplier_ledger": "phai-tra",
	"dt.get_overview": "dong-tien", "dt.get_group": "dong-tien", "dt.get_account": "dong-tien",
	"tc.get_statements": "bao-cao-tai-chinh", "tc.get_account": "bao-cao-tai-chinh",
	"attp.get_overview": "attp", "attp.get_report": "attp",
	"vc.get_overview": "van-chuyen", "ns.get_overview": "nhan-su",
	"kho_ton.get_overview": "ton-kho", "kho_ton.get_trend": "ton-kho", "kho_han.get_overview": "han-dung",
	"kho_kk.get_overview": "kiem-ke", "kho_nhap.get_overview": "nhap-tp",
}
KHONG_MANG = {"ai.get_admin", "ai.run_now", "ai.run_brief", "ai.set_status", "ai.set_rule", "ai.test_connection",
	"common.get_context_meta", "sections.get_hidden", "sections.set_hidden", "hidden.list_hidden",
	"hidden.search_items", "hidden.hide_item", "hidden.unhide_item", "share.list_leaders", "share.create_leader",
	"share.grant_existing", "share.issue_link", "share.revoke_link", "share.set_enabled", "share.login", "share.logout",
	"ls_nap.preview", "ls_nap.commit", "ls_nap.get_status", "ls_nap.set_cutover", "ls_nap.set_in_reports",
	"ls_nap.set_kind", "ls_nap.rematch", "ls_nap.clear"}


def whitelisted():
	"""{'mod.fn': first_statement_node} cho mọi hàm @frappe.whitelist trong bc/api."""
	out = {}
	for path in sorted(glob.glob(os.path.join(BC_ROOT, "bc", "api", "*.py"))):
		mod = os.path.basename(path)[:-3]
		for node in ast.parse(open(path, encoding="utf-8").read()).body:
			if not isinstance(node, ast.FunctionDef):
				continue
			if not any("whitelist" in ast.unparse(d) for d in node.decorator_list):
				continue
			body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
			out[f"{mod}.{node.name}"] = body[0] if body else None
	return out


def guard_section(stmt):
	"""'tong-quan' nếu câu đầu là _guard("tong-quan"); '' nếu _guard(); None nếu không phải _guard."""
	if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and getattr(stmt.value.func, "id", "") == "_guard"):
		return None
	a = stmt.value.args
	return a[0].value if a and isinstance(a[0], ast.Constant) else ""


def cuoi_doan(src, i):
	"""Vị trí ngay sau khối {…} bắt đầu ở i, hoặc sau dấu ";" kết thúc câu bắt đầu ở i (đếm ngoặc, bỏ qua chuỗi
	'…' "…" `…` và chú thích //)."""
	khoi, muc, j = src[i] == "{", 0, i
	while j < len(src):
		ch = src[j]
		if ch in "'\"`":
			k = j + 1
			while k < len(src) and src[k] != ch:
				k += 2 if src[k] == "\\" else 1
			j = k + 1
			continue
		if src.startswith("//", j):
			j = src.find("\n", j)
			if j < 0:
				break
			continue
		if ch in "([{":
			muc += 1
		elif ch in ")]}":
			muc -= 1
			if khoi and muc == 0:
				return j + 1
		elif ch == ";" and muc == 0 and not khoi:
			return j + 1
		j += 1
	return len(src)


def loi_route_quan_tri(src, route, nhan):
	"""shell.js: màn quản trị `route` chỉ được nhắc trong đoạn chạy khi IS_ADMIN (thân `if (IS_ADMIN) { … }` hoặc câu
	`if (IS_ADMIN) …;`); đăng ký VIEW_MODULES đúng một lần, trong khối if (IS_ADMIN) { … }; đúng một mục menu nhãn
	`nhan` trong nhóm Quản trị (câu if (IS_ADMIN) NAV_GROUPS.push(…)). Trả danh sách chỗ sai ([] = đúng)."""
	doan = [(m.end(), cuoi_doan(src, m.end())) for m in re.finditer(r"\bif \(IS_ADMIN\)\s*", src)]
	trong = lambda i, ds: any(a <= i < b for a, b in ds)  # noqa: E731
	ten = route.strip("/")
	ra = [("nhắc ngoài đoạn IS_ADMIN, dòng", src.count("\n", 0, m.start()) + 1)
		for m in re.finditer(re.escape(ten), src) if not trong(m.start(), doan)]
	dk = list(re.finditer(re.escape(f"VIEW_MODULES['{route}'] = () => import(withV('./views/{ten}.js'))"), src))
	if len(dk) != 1 or not trong(dk[0].start(), [(a, b) for a, b in doan if src[a] == "{"]):
		ra.append(("đăng ký trong khối if (IS_ADMIN) { … }", len(dk)))
	menu = [(a, b) for a, b in doan if src.startswith("NAV_GROUPS.push({ title: 'Quản trị', admin: true,", a)]
	muc = list(re.finditer(r"\{ route: '" + re.escape(route) + r"', label: '([^']*)'", src))
	if len(muc) != 1 or muc[0].group(1) != nhan or not trong(muc[0].start(), menu):
		ra.append(("mục menu nhóm Quản trị", [m.group(1) for m in muc]))
	return ra


def call(dotted, user):
	"""Gọi method dưới user: refresh=1 nếu method nhận; tham số bắt buộc khác (ask.question, get_answer.id) = "" —
	guard phải chặn TRƯỚC khi xét tham số."""
	mod, fn = dotted.split(".")
	frappe.session.user = user
	try:
		f = getattr(importlib.import_module(f"bc.api.{mod}"), fn)
		sig = inspect.signature(f).parameters
		kw = {k: "" for k, p in sig.items() if p.default is inspect.Parameter.empty}
		if "refresh" in sig:
			kw["refresh"] = 1
		f(**kw)
		return None
	except frappe.PermissionError as e:
		return f"PermissionError: {e}"
	except Exception as e:  # noqa: BLE001 — lỗi dữ liệu trống không liên quan việc chặn
		return f"other: {type(e).__name__}"
	finally:
		frappe.session.user = VIEWER


def an(keys):
	frappe.session.user = ADMIN
	try:
		from bc.api import sections
		return sections.set_hidden(keys, 1)["hidden"]
	finally:
		frappe.session.user = VIEWER


def hien_het():
	frappe.db.sql("DELETE FROM `tabSingles` WHERE doctype = 'BC Settings' AND field = 'hidden_sections'")


if __name__ == "__main__":
	c = Check()
	frappe.ROLES[SM] = ["System Manager"]
	reset(); bc_settings()
	from bc.api import _common, common, sections

	# ── Tĩnh: mọi method báo cáo khai đúng mảng ──
	wl = whitelisted()
	report = {k: guard_section(v) for k, v in wl.items() if k not in KHONG_MANG}
	c("mọi method báo cáo gọi _guard(\"<mảng>\") ở dòng đầu, đúng mảng", report == EXPECTED,
		{k: v for k, v in report.items() if EXPECTED.get(k) != v} or set(EXPECTED) - set(report))
	c("method ngoài mảng chỉ là quản trị / dùng chung (không sót method báo cáo)", set(wl) - set(EXPECTED) == KHONG_MANG,
		set(wl) - set(EXPECTED) ^ KHONG_MANG)
	c("mọi mảng đều có method; không mảng thừa", set(EXPECTED.values()) == set(_common.SECTIONS))
	nav = re.findall(r"route: '/([a-z-]+)'", open(os.path.join(BC_ROOT, "bc/public/bc/lib/nav.js"), encoding="utf-8").read())
	c("lib/nav.js (menu) khớp SECTIONS, đúng thứ tự", nav == list(_common.SECTIONS), nav)
	from bc.ai import registry
	nhan = dict(re.findall(r"route: '/([a-z-]+)', label: '([^']+)'",
		open(os.path.join(BC_ROOT, "bc/public/bc/lib/nav.js"), encoding="utf-8").read()))
	c("nhãn mảng của Trợ lý AI (registry.SECTION_LABELS) = nhãn menu lib/nav.js, đủ mọi mảng",
		{s: registry.SECTION_LABELS.get(s) for s in _common.SECTIONS} == nhan,
		{s: (registry.SECTION_LABELS.get(s), nhan.get(s)) for s in _common.SECTIONS if registry.SECTION_LABELS.get(s) != nhan.get(s)})
	shell = open(os.path.join(BC_ROOT, "bc/public/bc/shell.js"), encoding="utf-8").read()
	views = re.findall(r"'/([a-z-]+)': \(\) => import\(withV\('\./views/", shell.split("const IS_ADMIN")[0])
	c("shell.js ALL_VIEWS = đúng các mảng", sorted(views) == sorted(_common.SECTIONS), views)
	loi_nap = loi_route_quan_tri(shell, "/nap-lich-su", "Nạp số hệ thống cũ")
	c("shell.js: #/nap-lich-su chỉ đăng ký trong khối if (IS_ADMIN) { … }, mục menu 'Nạp số hệ thống cũ' ở nhóm"
		" Quản trị", not loi_nap, loi_nap)

	# ── Mặc định + quyền quản lý ──
	c("mặc định không ẩn gì", _common.hidden_sections() == set() and common.build_context_meta()["hiddenSections"] == [])
	for fn, args in ((sections.get_hidden, ()), (sections.set_hidden, ("cong-no", 1))):
		try:
			fn(*args)
			c(f"người xem không gọi được {fn.__name__}", False)
		except frappe.PermissionError:
			c(f"người xem không gọi được {fn.__name__}", True)
	c("người xem gọi cũng không đổi gì", _common.hidden_sections() == set())

	frappe.session.user = SM  # tài khoản có vai System Manager (không phải Administrator) quản lý được
	n_ver0 = frappe.db.sql("SELECT COUNT(*) FROM `tabVersion` WHERE ref_doctype = 'BC Settings'")[0][0]
	r1 = sections.set_hidden("cong-no", 1)["hidden"]
	c("đọc danh sách CÓ KHOÁ trước khi ghi (hai quản trị cùng lúc không đè nhau)", frappe.db.last_for_update is True)
	r2 = sections.set_hidden('["attp", "nhan-su"]', "1")["hidden"]
	r3 = sections.set_hidden(["attp"], 1)["hidden"]
	c("quản trị ẩn một / nhiều mảng, lặp lại không đổi, lưu theo thứ tự menu", (r1, r2, r3) == (
		["cong-no"], ["cong-no", "nhan-su", "attp"], ["cong-no", "nhan-su", "attp"]), (r1, r2, r3))
	raw = frappe.db.sql("SELECT value FROM `tabSingles` WHERE doctype='BC Settings' AND field='hidden_sections'")[0][0]
	c("lưu ở BC Settings.hidden_sections, mỗi dòng một mã", raw == "cong-no\nnhan-su\nattp", repr(raw))
	c("xoá cache doc BC Settings sau khi lưu", ("BC Settings", "BC Settings") in frappe.DOC_CACHE_CLEARED)
	ver = frappe.db.sql("""SELECT owner, data FROM `tabVersion` WHERE ref_doctype = 'BC Settings' AND docname = 'BC Settings'
		ORDER BY creation, name""", as_dict=True)
	c("mỗi lần ĐỔI ghi Version (ai, trước / sau) — lần lặp không đổi thì không ghi", len(ver) - n_ver0 == 2
		and ver[-1].owner == SM and '"changed": [["hidden_sections", "cong-no", "cong-no\\nnhan-su\\nattp"]]' in ver[-1].data,
		[(v.owner, v.data) for v in ver])
	g = sections.get_hidden()
	c("get_hidden: mọi mảng + đang ẩn", g == {"sections": list(_common.SECTIONS), "hidden": ["cong-no", "nhan-su", "attp"]}, g)
	for bad in ("khong-co", '["cong-no", "rac"]', "[sai json", "[]", ""):
		try:
			sections.set_hidden(bad, 1)
			c(f"mã không hợp lệ bị từ chối ({bad!r})", False)
		except frappe.ValidationError:
			c(f"mã không hợp lệ bị từ chối ({bad!r})", True)
	c("mã sai không làm đổi danh sách", _common.hidden_sections() == {"cong-no", "nhan-su", "attp"})
	c("hiện lại một mảng", sections.set_hidden("nhan-su", 0)["hidden"] == ["cong-no", "attp"])
	h_t = sections.set_hidden("nhan-su", "true")["hidden"]
	h_f = sections.set_hidden("nhan-su", "false")["hidden"]
	h_T = sections.set_hidden("nhan-su", True)["hidden"]
	h_F = sections.set_hidden("nhan-su", False)["hidden"]
	c("hidden = 'true' / 'false' / True / False (frappe.call từ Desk, Server Script) hiểu đúng",
		("nhan-su" in h_t, "nhan-su" in h_f, "nhan-su" in h_T, "nhan-su" in h_F) == (True, False, True, False), (h_t, h_f, h_T, h_F))
	for bad in ("yes", "2", "", None):
		try:
			sections.set_hidden("nhan-su", bad)
			c(f"hidden không rõ ({bad!r}) bị từ chối, không đoán", False)
		except frappe.ValidationError:
			c(f"hidden không rõ ({bad!r}) bị từ chối, không đoán", True)
	c("ngữ cảnh trang có danh sách ẩn mới", common.build_context_meta()["hiddenSections"] == ["cong-no", "attp"])
	frappe.session.user = VIEWER

	# ── Động: ẩn từng mảng → đúng method của mảng đó bị chặn với người xem ──
	hien_het()
	sai = []
	for key in _common.SECTIONS:
		hien_het()
		h = an(key)
		if h != [key] or _common.hidden_sections() != {key}:
			sai.append((key, "ẩn một mảng mà danh sách ẩn thành", h))
		for dotted, k2 in EXPECTED.items():
			v = call(dotted, VIEWER)
			if k2 == key:
				if not (v and v.startswith("PermissionError") and "quản trị ẩn" in v):
					sai.append((dotted, "người xem không bị chặn", v))
				for u in (ADMIN, SM):
					a = call(dotted, u)
					if a and a.startswith("PermissionError"):
						sai.append((dotted, f"quản trị {u} bị chặn", a))
			elif v and v.startswith("PermissionError"):
				sai.append((dotted, f"bị chặn khi chỉ ẩn {key}", v))
	c(f"ẩn từng mảng ({len(_common.SECTIONS)}): người xem bị chặn ĐÚNG các method của mảng đó, mọi method khác vẫn mở; quản trị (Administrator, "
		"vai System Manager) vẫn xem", not sai, sai)
	hien_het()
	bi_chan = [d for d in EXPECTED if (call(d, VIEWER) or "").startswith("PermissionError")]
	c("không ẩn gì: người xem gọi được mọi method", not bi_chan, bi_chan)

	# ── Cache dùng chung không lách được ──
	single("BC Settings", cache_ttl=300)
	single("Global Defaults", default_company="HGC")  # có công ty thì Phải thu mới tính và ghi cache
	frappe.cache().store.clear()
	v0 = call("cn.get_receivables", ADMIN)  # refresh=1: tính và ghi cache (cache dùng chung mọi người)
	c("Phải thu đã vào cache dùng chung", v0 is None and any(k.startswith("bc:cn.get_receivables:") for k in frappe.cache().store),
		(v0, list(frappe.cache().store)))
	an("cong-no")
	from bc.api import cn
	try:
		cn.get_receivables()  # không refresh → nếu guard nằm sau cache sẽ trả bản cache
		c("ẩn rồi thì bản cache cũng không trả cho người xem", False)
	except frappe.PermissionError:
		c("ẩn rồi thì bản cache cũng không trả cho người xem", True)
	single("BC Settings", cache_ttl=0)
	hien_het()

	# ── Dữ liệu lưu tay / rác ──
	frappe.db.set_single_value("BC Settings", "hidden_sections", " cong-no , rác\r\nnhan-su\n\nCONG-NO\n")
	c("giá trị lưu tay có khoảng trắng, dấu phẩy, mã lạ → chỉ lấy mã hợp lệ", _common.hidden_sections() == {"cong-no", "nhan-su"},
		_common.hidden_sections())
	hien_het()
	try:
		_common._guard("khong-co-mang")
		c("_guard với mảng không tồn tại là lỗi lập trình", False)
	except ValueError:
		c("_guard với mảng không tồn tại là lỗi lập trình", True)

	# ── Site chưa migrate field (code mới đã nạp, meta cũ) ──
	import schema
	meta = schema.doctype_files()["BC Settings"][1]
	goc = meta["fields"]
	meta["fields"] = [x for x in goc if x.get("fieldname") != "hidden_sections"]
	try:
		frappe.session.user = VIEWER
		_common._guard("tong-quan")
		c("chưa migrate: không ẩn gì, người xem vẫn qua _guard, ngữ cảnh trang dựng được",
			_common.hidden_sections() == set() and common.build_context_meta()["hiddenSections"] == [])
		frappe.session.user = ADMIN
		try:
			sections.set_hidden("nhan-su", 1)
			c("chưa migrate: quản trị chưa ẩn được (lần lưu Desk sau sẽ xoá mất)", False)
		except frappe.ValidationError as e:
			c("chưa migrate: quản trị chưa ẩn được (lần lưu Desk sau sẽ xoá mất)", "migrate" in str(e), str(e))
		c("chưa migrate: không ghi gì", _common.hidden_sections() == set())
	finally:
		meta["fields"] = goc
		frappe.session.user = VIEWER

	# ── Sửa trên Desk: controller BC Settings kiểm mã ──
	from bc.bc.doctype.bc_settings.bc_settings import BCSettings
	d = BCSettings({"tet_dates": [], "hidden_sections": "nhan-su, cong-no\ncong-no"})
	d.validate()
	c("Desk: chuẩn hoá về mỗi dòng một mã, đúng thứ tự, không trùng", d.hidden_sections == "cong-no\nnhan-su", repr(d.hidden_sections))
	try:
		BCSettings({"tet_dates": [], "hidden_sections": "cong-no\nkhong-co"}).validate()
		c("Desk: mã sai bị từ chối", False)
	except frappe.ValidationError:
		c("Desk: mã sai bị từ chối", True)
	c.done()

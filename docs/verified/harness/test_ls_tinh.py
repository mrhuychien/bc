"""Lịch sử bán hàng — kiểm TĨNH (không DB): quyền và cờ của ba DocType BC Sales History*, bốn ô ls_* của BC Settings,
hook ignore_links_on_delete, BCSettings.validate với mốc ls_cutover (đặc tả §3.2, §5.3).

1. Quyền (DocPerm trong JSON): ba DocType số cũ chỉ System Manager. Bảng số (BC Sales History) chỉ ĐỌC — không
   create / write / delete / import / export / report / share / print / email … Hai bảng chiều: đọc + sửa (liên kết
   sửa tay trên Desk), không gì khác (dòng chỉ do bộ nạp tạo / xoá).
2. Cờ: in_create 1, track_changes 0 (ba DocType); mọi field của bảng số read_only; mọi field chép từ file cũ của hai
   bảng chiều read_only (chỉ liên kết + manual sửa được) và mọi field Data có "ignore_xss_filter": 1 — lưu form trên
   Desk không làm sạch HTML (frappe/model/document.py v16: _validate → _sanitize_content, bỏ qua khi
   df.get("ignore_xss_filter")) nên tên / mã cũ không bị đổi lặng lẽ.
3. BC Settings: bốn ô ls_* permlevel 1 + read_only; mọi dòng quyền permlevel ≥ 1 chỉ System Manager (BC Viewer chỉ có
   permlevel 0).
4. bc/hooks.py: ignore_links_on_delete == ["BC Sales History Customer", "BC Sales History Item"].
5. BCSettings.validate: ls_cutover "2026-13", "2026-00", " 2026-04", "2026-4", "2026-04 ", "2026-04\\n" → từ chối;
   "2026-04", "", None → nhận.
6. Đột biến: mỗi luật chạy lại trên một bản đã sửa hỏng (vai trò → All, bảng số → BC Viewer, ls_cutover permlevel 0 và
   sửa được, track_changes 1, hook đổi tên, mẫu tháng nới thành [0-9]{2} …) — luật phải bắt được từng bản.

Chạy: python3 -B test_ls_tinh.py   (BC_APP_ROOT=<bản sao> để soát một bản khác)
"""
import ast
import copy
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from paths import BC_ROOT  # noqa: E402

sys.path.insert(0, BC_ROOT)
import frappe  # noqa: E402  (giả — chỉ để import module của bc)


class Check:
	def __init__(self):
		self.ok = self.bad = 0

	def __call__(self, label, cond, detail=""):
		if cond:
			self.ok += 1
			print(f"  ✓ {label}")
		else:
			self.bad += 1
			print(f"  ✗ {label}  {detail}")

	def done(self):
		print(f"\n{self.ok} đạt, {self.bad} trượt")
		sys.exit(1 if self.bad else 0)


c = Check()
DT_DIR = os.path.join(BC_ROOT, "bc", "bc", "doctype")
SM = "System Manager"
FACT, KH, MH, ST = "bc_sales_history", "bc_sales_history_customer", "bc_sales_history_item", "bc_settings"
TEN_DT = {FACT: "BC Sales History", KH: "BC Sales History Customer", MH: "BC Sales History Item"}
# Mọi cờ quyền của DocPerm (frappe/core/doctype/docperm) — bảng số chỉ được "read"
QUYEN = ("select", "read", "write", "create", "delete", "submit", "cancel", "amend", "report", "export", "import",
	"share", "print", "email", "set_user_permissions")
CHO = {FACT: {"read"}, KH: {"read", "write"}, MH: {"read", "write"}}
SUA = {FACT: set(), KH: {"customer", "manual"}, MH: {"item", "manual"}}  # field sửa được trên Desk
CHEP = {FACT: ("period", "customer", "item", "sales", "returns", "qty", "cartons"),  # chép từ file cũ (viết tay)
	KH: ("customer_name", "old_group", "old_province", "province"),
	MH: ("item_code", "item_name", "old_group", "boxes_per_carton")}
LS = ("ls_cutover", "ls_in_reports", "ls_kind_map", "ls_info")
HOOK = ["BC Sales History Customer", "BC Sales History Item"]
KHUNG = ("Section Break", "Column Break", "Tab Break")


def doc_json(ten) -> dict:
	with open(os.path.join(DT_DIR, ten, ten + ".json"), encoding="utf-8") as f:
		return json.load(f)


def doc_src(*p) -> str:
	with open(os.path.join(BC_ROOT, *p), encoding="utf-8") as f:
		return f.read()


# ─── Luật (trả danh sách chỗ sai; [] = đúng) ─────────────────────────────────
def loi_quyen(ten, d) -> list:
	"""Ba DocType số cũ: chỉ System Manager, permlevel 0, không if_owner; đúng bộ cờ CHO[ten]."""
	p = d.get("permissions") or []
	ra = [] if p else ["không có dòng quyền nào"]
	for x in p:
		if x.get("role") != SM:
			ra.append(("vai trò", x.get("role")))
		if int(x.get("permlevel") or 0) != 0 or x.get("if_owner"):
			ra.append(("permlevel / if_owner", x.get("permlevel"), x.get("if_owner")))
	co = {k for x in p for k in QUYEN if x.get(k)}
	if co != CHO[ten]:
		ra.append(("cờ quyền", sorted(co), "phải là", sorted(CHO[ten])))
	return ra


def loi_co(ten, d) -> list:
	"""in_create 1, track_changes 0; field chép từ file cũ có đủ và read_only; chỉ SUA[ten] sửa được; field Data có
	ignore_xss_filter 1."""
	ra = []
	if d.get("in_create") != 1:
		ra.append(("in_create", d.get("in_create")))
	if d.get("track_changes") != 0:
		ra.append(("track_changes", d.get("track_changes")))
	f = {x.get("fieldname"): x for x in d.get("fields") or []}
	ra += [("thiếu field", k) for k in CHEP[ten] if k not in f]
	ra += [("sửa được", k) for k, x in f.items() if k not in SUA[ten] and x.get("fieldtype") not in KHUNG
		and x.get("read_only") != 1]
	ra += [("thiếu ignore_xss_filter", k) for k, x in f.items() if x.get("fieldtype") == "Data"
		and x.get("ignore_xss_filter") != 1]
	return ra


def loi_settings(d) -> list:
	"""Bốn ô ls_* permlevel 1 + read_only; mọi dòng quyền permlevel ≥ 1 chỉ System Manager."""
	ra = []
	f = {x.get("fieldname"): x for x in d.get("fields") or []}
	for k in LS:
		x = f.get(k)
		if x is None:
			ra.append(("thiếu field", k))
			continue
		if int(x.get("permlevel") or 0) != 1:
			ra.append(("permlevel", k, x.get("permlevel")))
		if x.get("read_only") != 1:
			ra.append(("sửa được", k))
	cap1 = [x for x in d.get("permissions") or [] if int(x.get("permlevel") or 0) >= 1]
	if not [x for x in cap1 if x.get("role") == SM and x.get("read")]:
		ra.append("System Manager không đọc được permlevel 1")
	ra += [("permlevel ≥ 1 cho vai trò khác", x.get("role")) for x in cap1 if x.get("role") != SM]
	return ra


def loi_hook(src) -> list:
	"""ignore_links_on_delete (gán ở cấp module của hooks.py) đúng HOOK."""
	gt = [ast.literal_eval(n.value) for n in ast.parse(src).body if isinstance(n, ast.Assign)
		and any(isinstance(t, ast.Name) and t.id == "ignore_links_on_delete" for t in n.targets)]
	return [] if gt == [HOOK] else [("ignore_links_on_delete", gt)]


MOC = (("2026-13", False), ("2026-00", False), (" 2026-04", False), ("2026-4", False), ("2026-04 ", False),
	("2026-04\n", False), ("2026-04", True), ("", True), (None, True))


def loi_moc(cls) -> list:
	"""BCSettings.validate với từng giá trị ls_cutover → nhận / từ chối đúng MOC."""
	ra = []
	for v, nhan in MOC:
		try:
			cls({"doctype": "BC Settings", "ls_cutover": v, "tet_dates": []}).validate()
			duoc = True
		except frappe.ValidationError:
			duoc = False
		if duoc != nhan:
			ra.append((v, "nhận" if duoc else "từ chối"))
	return ra


def lop_tu_nguon(src, ten_file):
	"""BCSettings dựng từ mã nguồn (đã sửa) — chạy riêng, không đụng module thật."""
	ns = {"__name__": "bc_settings_thu"}
	exec(compile(src, ten_file, "exec"), ns)  # noqa: S102  (mã của chính app, chỉ để thử đột biến)
	return ns["BCSettings"]


# ─── Bản thật ────────────────────────────────────────────────────────────────
print("1–2. Ba DocType BC Sales History*: quyền, cờ, field")
J = {ten: doc_json(ten) for ten in (FACT, KH, MH, ST)}
for ten in (FACT, KH, MH):
	c(f"{TEN_DT[ten]}: name đúng", J[ten].get("name") == TEN_DT[ten], J[ten].get("name"))
	c(f"{TEN_DT[ten]}: chỉ System Manager, cờ quyền đúng {sorted(CHO[ten])}", not loi_quyen(ten, J[ten]),
		loi_quyen(ten, J[ten]))
	c(f"{TEN_DT[ten]}: in_create 1, track_changes 0, field chép từ file cũ read_only, field Data ignore_xss_filter 1",
		not loi_co(ten, J[ten]), loi_co(ten, J[ten]))
c("hai bảng chiều: ô \"Sửa tay\" nói rõ bỏ dấu thì liên kết bị xoá trống (viết tay)", [next(x["description"]
	for x in J[ten]["fields"] if x["fieldname"] == "manual") for ten in (KH, MH)] == [
	"Bỏ dấu rồi Lưu: liên kết bị xoá trống, nút \"Khớp lại\" tự tìm lại từ đầu."] * 2)
c("hai bảng chiều: đúng các field Data chép từ file cũ mang ignore_xss_filter 1 (viết tay)", sorted(
	x["fieldname"] for ten in (KH, MH) for x in J[ten]["fields"] if x.get("ignore_xss_filter") == 1) == sorted(
	["customer_name", "old_group", "old_province", "province", "item_code", "item_name", "old_group"]))

print("\n3. BC Settings: bốn ô ls_*")
c("ls_cutover / ls_in_reports / ls_kind_map / ls_info: permlevel 1, read_only; permlevel ≥ 1 chỉ System Manager",
	not loi_settings(J[ST]), loi_settings(J[ST]))

print("\n4. bc/hooks.py")
HOOKS_SRC = doc_src("bc", "hooks.py")
c("ignore_links_on_delete (AST) đúng hai bảng chiều", not loi_hook(HOOKS_SRC), loi_hook(HOOKS_SRC))
c("import bc.hooks: ignore_links_on_delete == [BC Sales History Customer, BC Sales History Item]",
	importlib.import_module("bc.hooks").ignore_links_on_delete == HOOK)

print("\n5. BCSettings.validate với ls_cutover")
from bc.bc.doctype.bc_settings.bc_settings import BCSettings  # noqa: E402

c("từ chối 2026-13, 2026-00, \" 2026-04\", 2026-4, \"2026-04 \", \"2026-04\\n\"; nhận 2026-04, \"\", None",
	not loi_moc(BCSettings), loi_moc(BCSettings))

print("\n6. Đột biến — luật phải bắt được từng bản sửa hỏng")


def sua_json(ten, f):
	d = copy.deepcopy(J[ten])
	f(d)
	return d


def field(d, k):
	return next(x for x in d["fields"] if x["fieldname"] == k)


DOT_BIEN = (
	("bảng số: vai trò → All", lambda: loi_quyen(FACT, sua_json(FACT,
		lambda d: d["permissions"][0].update(role="All")))),
	("bảng số: vai trò → BC Viewer", lambda: loi_quyen(FACT, sua_json(FACT,
		lambda d: d["permissions"][0].update(role="BC Viewer")))),
	("bảng số: thêm dòng quyền đọc cho BC Viewer", lambda: loi_quyen(FACT, sua_json(FACT,
		lambda d: d["permissions"].append({"read": 1, "role": "BC Viewer"})))),
	("bảng số: được write", lambda: loi_quyen(FACT, sua_json(FACT, lambda d: d["permissions"][0].update(write=1)))),
	("bảng số: được export", lambda: loi_quyen(FACT, sua_json(FACT, lambda d: d["permissions"][0].update(export=1)))),
	("bảng chiều khách: vai trò → All", lambda: loi_quyen(KH, sua_json(KH, lambda d: d["permissions"][0].update(
		role="All")))),
	("bảng chiều mã: được delete", lambda: loi_quyen(MH, sua_json(MH, lambda d: d["permissions"][0].update(delete=1)))),
	("bảng chiều mã: được import", lambda: loi_quyen(MH, sua_json(MH, lambda d: d["permissions"][0].update(
		{"import": 1})))),
	("bảng số: track_changes 1", lambda: loi_co(FACT, sua_json(FACT, lambda d: d.update(track_changes=1)))),
	("bảng chiều mã: track_changes 1", lambda: loi_co(MH, sua_json(MH, lambda d: d.update(track_changes=1)))),
	("bảng số: in_create 0", lambda: loi_co(FACT, sua_json(FACT, lambda d: d.update(in_create=0)))),
	("bảng số: field sales sửa được", lambda: loi_co(FACT, sua_json(FACT, lambda d: field(d, "sales").update(
		read_only=0)))),
	("bảng chiều khách: tên khách cũ sửa được", lambda: loi_co(KH, sua_json(KH, lambda d: field(d, "customer_name")
		.update(read_only=0)))),
	("bảng chiều khách: bỏ ignore_xss_filter của old_province", lambda: loi_co(KH, sua_json(KH,
		lambda d: field(d, "old_province").pop("ignore_xss_filter")))),
	("bảng chiều mã: bỏ ignore_xss_filter của item_name", lambda: loi_co(MH, sua_json(MH,
		lambda d: field(d, "item_name").pop("ignore_xss_filter")))),
	("BC Settings: ls_cutover permlevel 0 và sửa được", lambda: loi_settings(sua_json(ST, lambda d: field(d,
		"ls_cutover").update(permlevel=0, read_only=0)))),
	("BC Settings: ls_info sửa được", lambda: loi_settings(sua_json(ST, lambda d: field(d, "ls_info").update(
		read_only=0)))),
	("BC Settings: BC Viewer đọc permlevel 1", lambda: loi_settings(sua_json(ST, lambda d: d["permissions"].append(
		{"permlevel": 1, "read": 1, "role": "BC Viewer"})))),
	("hooks: đổi tên một DocType", lambda: loi_hook(HOOKS_SRC.replace("\"BC Sales History Item\"]",
		"\"BC Sales History Items\"]"))),
	("hooks: thêm bảng số vào danh sách", lambda: loi_hook(HOOKS_SRC.replace("\"BC Sales History Item\"]",
		"\"BC Sales History Item\", \"BC Sales History\"]"))),
	("hooks: đổi tên biến", lambda: loi_hook(HOOKS_SRC.replace("ignore_links_on_delete =",
		"ignore_link_on_delete ="))),
)
for nhan, chay in DOT_BIEN:
	try:
		loi = chay()
	except Exception as e:  # noqa: BLE001
		loi = None
		nhan += f" (lỗi khi dựng đột biến: {type(e).__name__})"
	c(f"đột biến «{nhan}» bị bắt", bool(loi), loi)

ST_SRC = doc_src("bc", "bc", "doctype", "bc_settings", "bc_settings.py")
MAU = "r\"[0-9]{4}-(0[1-9]|1[0-2])\""
c("(mẫu tháng có đúng một chỗ trong bc_settings.py để thử đột biến)", ST_SRC.count(MAU) == 1, ST_SRC.count(MAU))
for nhan, src in (("mẫu tháng nới thành [0-9]{2}", ST_SRC.replace(MAU, "r\"[0-9]{4}-[0-9]{2}\"")),
		("mẫu tháng nhận cả 00", ST_SRC.replace(MAU, "r\"[0-9]{4}-(0[0-9]|1[0-2])\"")),
		("match thay fullmatch", ST_SRC.replace("LS_CUTOVER.fullmatch(", "LS_CUTOVER.match(")),
		("bỏ kiểm ls_cutover", ST_SRC.replace("frappe.throw(_(\"Mốc dùng số hệ thống cũ", "pass  # (_(\"Mốc dùng số"))):
	try:
		loi = loi_moc(lop_tu_nguon(src, "bc_settings.py")) if src != ST_SRC else None
	except Exception as e:  # noqa: BLE001
		loi = None
		nhan += f" (lỗi khi dựng đột biến: {type(e).__name__})"
	c(f"đột biến «{nhan}» bị bắt", bool(loi), loi)

c.done()

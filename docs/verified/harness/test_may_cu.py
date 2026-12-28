"""Cổng /bc trên iPhone cũ: phần kiểm không cần trình duyệt (phần mở trang thật ở ui_may_cu.mjs).

A. CSS và JS của app không dùng thứ iOS 13.4 – 15 chưa hiểu mà thiếu là hỏng: `inset` (14.5) thì hộp thoại và bảng "Thêm" văng khỏi màn
   hình; một bộ chọn lạ trong danh sách thì trình duyệt bỏ cả luật; `gap` của khung flex (14.5) thì các ô dính liền nhau. Thư viện biểu đồ
   có hai đời (lib/chart.js), tuỳ chọn viết cho cả hai.
B. JS không cần import map (iOS dưới 16.4 không có): import nào cũng tương đối và trỏ tới tệp có thật; trang chỉ nạp tệp qua asset_base.
C. bc/asset_renderer.py: /bc-assets/<phiên bản>/<tệp>: nội dung, kiểu tệp, thời hạn giữ, 304, 404; phiên bản đổi khi và chỉ khi nội dung đổi;
   danh sách hook trong Redis còn của bản trước thì tự bỏ.
D. get_context thật của hai trang www đưa đúng asset_base.
"""
import os
import re
import shutil
import tempfile

os.environ.setdefault("BC_TEST_DB", "bc_test_may_cu")

from paths import BC_ROOT  # noqa: E402
from seed import Check, bc_settings, reset  # noqa: E402

import frappe  # noqa: E402  (giả)

PUBLIC, WWW = os.path.join(BC_ROOT, "bc", "public", "bc"), os.path.join(BC_ROOT, "bc", "www")
c = Check()


def doc(tep):
	with open(tep, encoding="utf-8") as f:
		return f.read()


def ds_tep(*duoi):
	return sorted(os.path.join(d, t) for d, _con, ten in os.walk(PUBLIC) for t in ten if t.endswith(duoi))


def ten(tep):
	return os.path.relpath(tep, BC_ROOT)


def bo_ghi_chu(s, js=False):
	"""Bỏ lời ghi. JS: `//` ngay sau dấu hai chấm là địa chỉ web, không phải lời ghi."""
	s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
	return re.sub(r"(?<!:)//[^\n]*", "", s) if js else s


def luat_css(css):
	"""[(các @… bao ngoài, bộ chọn, [(thuộc tính, giá trị)])]"""
	ra, ngan = [], []
	for m in re.finditer(r"([^{}]*)([{}])", bo_ghi_chu(css)):
		if m[2] == "{":
			ngan.append(m[1].split(";")[-1].strip())
			continue
		bo_chon, khai = ngan.pop(), re.findall(r"([\w-]+)\s*:((?:[^;()]|\([^()]*(?:\([^()]*\)[^()]*)*\))+)", m[1])
		if khai:
			ra.append((list(ngan), " ".join(bo_chon.split()), [(k, v.strip()) for k, v in khai]))
	return ra


def tach(bo_chon):
	"""Danh sách bộ chọn, cắt ở dấu phẩy ngoài ngoặc."""
	return [x.strip() for x in re.split(r",(?![^(]*\))", bo_chon)]


# ─── A ─────────────────────────────────────────────────────────────────────
print("A. CSS, JS: không dùng thứ iPhone cũ chưa hiểu")
CSS, JS = ds_tep(".css"), [t for t in ds_tep(".js") if "/vendor/" not in t]
HTML = sorted(os.path.join(WWW, t) for t in os.listdir(WWW) if t.endswith(".html"))
c("có đủ tệp để soát", len(CSS) >= 3 and len(JS) >= 40 and len(HTML) >= 2, (len(CSS), len(JS), len(HTML)))
INSET = r"(?<![\w-])inset(?:-(?:inline|block)(?:-(?:start|end))?)?\s*:|\.style\.inset"
co = [f"{ten(t)}: {m[0]}" for t in CSS + JS + HTML for m in re.finditer(INSET, bo_ghi_chu(doc(t), t.endswith(".js")))]
c("không nơi nào dùng inset: viết top / right / bottom / left (iOS dưới 14.5 không hiểu)", not co, co)
c("… phép này nhận ra inset thật, bỏ qua env(safe-area-inset-…), box-shadow: inset, clip-path: inset(…)", bool(re.search(INSET, ".a{inset:0}"))
	and bool(re.search(INSET, "x; inset-inline-start : 1px")) and not re.search(INSET, "padding: env(safe-area-inset-bottom, 0px); box-shadow: inset 0 1px #fff; clip-path: inset(50%)"))

LUAT = {t: luat_css(doc(t)) for t in CSS}
c("đọc được các luật CSS", sum(map(len, LUAT.values())) > 900, {ten(t): len(x) for t, x in LUAT.items()})
LA = r":(?:is|where)\("
co = [f"{ten(t)}: {b}" for t, ds in LUAT.items() for _bao, b, _k in ds if re.search(LA, b)]
c("không bộ chọn nào dùng :is() / :where() (iOS dưới 14 bỏ cả luật)", not co, co)
# :has(), :focus-visible (15.4), :fullscreen (iPhone không có): thiếu thì mất một nét phụ. Đứng chung danh sách với bộ chọn thường thì mất luôn cả bộ chọn thường.
RIENG = r":(?:has\(|focus-visible|fullscreen|modal)"
co = [f"{ten(t)}: {b}" for t, ds in LUAT.items() for _bao, b, _k in ds if len({bool(re.search(RIENG, x)) for x in tach(b)}) > 1]
c(":has(), :focus-visible, :fullscreen đứng ở luật riêng, không kéo bộ chọn thường mất theo", not co, co)
DON_VI = r"\d(?:[dsl]v[hw]|cq(?:w|h|i|b|min|max))\b"
co = [f"{ten(t)}: {b} {{ {k}: {v} }}" for t, ds in LUAT.items() for _bao, b, khai in ds for i, (k, v) in enumerate(khai)
	if re.search(DON_VI, v) and not any(k2 == k and not re.search(DON_VI, v2) for k2, v2 in khai[:i])]
c("dvh, cqi …: ngay trước đó có dòng cùng thuộc tính viết bằng đơn vị cũ", not co, co)

SHELL = next(t for t in CSS if t.endswith("bc/shell.css"))
KHOI = "@supports not (margin-inline: 0)"
thay = [x for bao, b, _k in LUAT[SHELL] if KHOI in bao for x in tach(b)]


def px(gia_tri):
	"""gap → khe rộng nhất (px)"""
	return max(float(so) * (16 if dv == "rem" else 1) for so, dv in re.findall(r"([\d.]+)(rem|px|)", gia_tri))


thieu = [f"{x} (gap {dict(khai)['gap']})" for bao, b, khai in LUAT[SHELL] if KHOI not in bao and re.fullmatch(r"(?:inline-)?flex", dict(khai).get("display", ""))
	and px(dict(khai).get("gap", "0")) >= 4 for x in tach(b) if not any(y.startswith((f"{x} >", f"{x}::", f"{x} td")) for y in thay)]
c(f"khung flex nào có gap từ 4px cũng có lề thay thế trong {KHOI}", len(thay) > 60 and not thieu, thieu)

JS_CAM = {  # cú pháp thì cả tệp không chạy, hàm thì hỏng giữa chừng
	"??= ||= &&= (14.0)": r"\?\?=|\|\|=|&&=",
	"await ngoài hàm (15.0)": r"(?m)^(?:(?:export )?(?:const|let|var) [^=\n]+= *)?await\b",
	"thuộc tính lớp (14.5), thành phần riêng của lớp, khối static (15.0, 16.4)": r"\bthis\.#\w|\bstatic\s*\{|\bstatic\s+\w+\s*[=;]",
	"nhìn lùi trong biểu thức chính quy (16.4)": r"\(\?<[=!]",
	".at(), .findLast() (15.4), .toSorted() … (16.0)": r"\.(?:at|findLast|findLastIndex|toSorted|toReversed|toSpliced)\(",
	"Object.hasOwn, structuredClone, randomUUID (15.4), AbortSignal.timeout (16.0)": r"\bObject\.hasOwn\(|\bstructuredClone\(|\brandomUUID\(|\bAbortSignal\.(?:timeout|any)\(",
	"canvas roundRect (16.0)": r"\.roundRect\(",
}
for nhan, mau in JS_CAM.items():
	co = [f"{ten(t)}: {m[0]}" for t in JS for m in re.finditer(mau, bo_ghi_chu(doc(t), True))]
	c(f"JS không dùng {nhan}", not co, co)
# Chart.js 4 viết bằng thuộc tính lớp, iOS dưới 14.5 không đọc được nên lib/chart.js đưa bản 3: tuỳ chọn nào bản 4 đổi tên thì ghi cả hai tên
co = [f"{ten(t)}: {d.strip()[:140]}" for t in JS for d in bo_ghi_chu(doc(t), True).splitlines() if re.search(r"\bborder:\s*\{", d) and not re.search(r"\bdrawBorder\s*:", d)]
c("biểu đồ: trục nào có border: { … } (tên ở Chart.js 4) thì cùng dòng có drawBorder (tên ở bản 3)", not co, co)

# ─── B ─────────────────────────────────────────────────────────────────────
print("\nB. Không cần import map")
xin = [(t, m[1] or m[2] or m[3]) for t in ds_tep(".js") for m in re.finditer(
	r"""(?m)^[ \t]*(?:import|export)\b[^'"`;()]*?\bfrom\s*['"]([^'"]+)['"]|^[ \t]*import\s*['"]([^'"]+)['"]|\bimport\(\s*(?:withV\()?['"`]([^'"`]+)""", bo_ghi_chu(doc(t), True))]
hong = [f"{ten(t)}: {x}" for t, x in xin if not (x.startswith(("./", "../")) and os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(t), x.split("?")[0]))))]
c(f"cả {len(xin)} câu import đều tương đối và trỏ tới tệp có thật (tên trần, đường dẫn từ gốc thì không mang theo phiên bản)", len(xin) > 150 and not hong, hong[:8])
trang = {os.path.basename(t): doc(t) for t in HTML}
c("hai trang www không còn import map", not [t for t, s in trang.items() if "importmap" in s])
le = {t: re.findall(r"""["'(]/assets/bc/[^"')]*""", s.replace("{{ asset_base or '/assets/bc/bc' }}", "")) for t, s in trang.items()}
c("… và nạp tệp của app qua asset_base, không ghi thẳng /assets/bc/…", not any(le.values()) and all("{{ asset_base or '/assets/bc/bc' }}/" in trang[t] for t in ("bc.html", "bc_xuong.html")), le)

# ─── C ─────────────────────────────────────────────────────────────────────
print("\nC. bc/asset_renderer.py")
from bc import asset_renderer as ar  # noqa: E402


def xin_tep(duong_dan, **headers):
	with frappe.fake_request(method="GET", path=f"/{duong_dan}", headers=headers):
		r = ar.BCAssetRenderer(duong_dan)
		return r.render() if r.can_render() else None


c("khai ở hooks.py, Frappe lấy ra đúng lớp này", frappe.get_hooks("page_renderer") == [ar.HOOK] and frappe.get_attr(ar.HOOK) is ar.BCAssetRenderer)
c("chỉ nhận /bc-assets/…, không đụng trang nào khác", all(xin_tep(x) is None for x in ("bc", "bc_xuong", "bc-asset", "kd-assets/1/shell.js", "app/bc-assets/1/shell.js")))
base = ar.asset_base()
c("asset_base = /bc-assets/<12 ký tự băm>", bool(re.fullmatch(r"/bc-assets/[0-9a-f]{12}", base)) and base.endswith(ar.asset_version()), base)
sai = []
for t in ds_tep(".js", ".css"):
	rel = os.path.relpath(t, PUBLIC)
	r = xin_tep(f"{base[1:]}/{rel}")
	with open(t, "rb") as f:
		if not (r.status_code == 200 and r.data == f.read() and r.headers["Content-Type"] == ("text/css" if rel.endswith(".css") else "application/javascript") + "; charset=utf-8"
				and r.headers["Cache-Control"] == "public, max-age=31536000, immutable" and r.headers.get("X-Content-Type-Options") == "nosniff" and r.headers.get("ETag")):
			sai.append((rel, r.status_code, dict(r.headers)))
c(f"mọi tệp .js, .css ({len(ds_tep('.js', '.css'))}): đúng nội dung, đúng kiểu, được giữ một năm", not sai, sai[:3])
goc_root, tam = ar.ROOT, tempfile.mkdtemp(prefix="bc-may-cu-")
try:
	ar.ROOT = os.path.join(tam, "bc")
	os.makedirs(os.path.join(ar.ROOT, "lib"))

	def ghi(rel, chu):
		with open(os.path.join(ar.ROOT, rel), "w", encoding="utf-8") as f:
			f.write(chu)
	ghi("shell.js", "mot")
	ghi("lib/api.js", "hai")
	ghi("ghi-chu.md", "x")
	v1 = ar.asset_version()
	os.utime(os.path.join(ar.ROOT, "shell.js"), (1, 1))
	ghi("ghi-chu.md", "yy")
	c("phiên bản đứng yên khi chỉ giờ sửa đổi, khi tệp không phục vụ đổi", ar.asset_version() == v1)
	ban = {"đầu": v1}
	for viec, lam in {
		"sửa một tệp, cỡ không đổi": lambda: ghi("lib/api.js", "ba!"),
		"thêm tệp": lambda: ghi("lib/them.js", "x"),
		"đổi tên tệp": lambda: os.rename(os.path.join(ar.ROOT, "lib/them.js"), os.path.join(ar.ROOT, "lib/ten.js")),
		"đổi chỗ nội dung hai tệp": lambda: (ghi("shell.js", "ba!"), ghi("lib/api.js", "mot")),
		"xoá tệp": lambda: os.remove(os.path.join(ar.ROOT, "lib/ten.js")),
	}.items():
		cu = ar.asset_version()
		lam()
		moi = ban[viec] = ar.asset_version()
		c(f"phiên bản đổi khi {viec}", moi != cu, moi)
	c("… mỗi nội dung một phiên bản", len(set(ban.values())) == len(ban), ban)
	r = xin_tep(f"bc-assets/{v1}/lib/api.js")
	c("tab đang giữ phiên bản cũ: nhận nội dung đang có trên máy chủ, không được giữ lại", r.status_code == 200 and r.data == b"mot" and r.headers["Cache-Control"] == "no-cache",
		(r.data, dict(r.headers)))
	r = xin_tep(f"bc-assets/{ar.asset_version()}/lib/api.js")
	c("… phiên bản đang chạy: cùng nội dung, giữ một năm", r.data == b"mot" and "immutable" in r.headers["Cache-Control"], dict(r.headers))
	for etag in (r.headers["ETag"], f'W/{r.headers["ETag"]}'):
		b = xin_tep(f"bc-assets/{ar.asset_version()}/lib/api.js", **{"If-None-Match": etag})
		c(f"máy khách đang giữ đúng bản đó ({etag[:4]}…) → 304, không gửi lại thân", b.status_code == 304 and not b.data and b.headers["Cache-Control"] == r.headers["Cache-Control"], b.status_code)
	with open(os.path.join(tam, "ngoai.js"), "w") as f:
		f.write("bí mật")
	la = {}
	for x in ("khong-co.js", "../ngoai.js", "lib/../../ngoai.js", "/etc/passwd", f"{tam}/ngoai.js", "ghi-chu.md", "lib", "lib/", "", "SHELL.JS", "./shell.js"):
		r = xin_tep(f"bc-assets/{ar.asset_version()}/{x}")
		if r.status_code != 404 or "bí mật" in r.data.decode() or r.headers.get("Cache-Control") != "no-cache":
			la[x] = (r.status_code, r.data, dict(r.headers))
	c("tệp không có, thoát khỏi thư mục, loại khác → 404, không được giữ lại", not la and xin_tep("bc-assets/shell.js").status_code == 404, la)

	# Tệp đổi đúng lúc đang trả, ngay trước hay ngay sau khi máy chủ hỏi phiên bản: nội dung mới không được nằm một năm dưới địa chỉ của bản cũ
	bam, lan = ar.asset_version, {}
	for luc in ("ngay trước", "ngay sau"):
		cu, v2 = doc(os.path.join(ar.ROOT, "shell.js")), bam()

		def chen(luc=luc):
			v = bam()
			ghi("shell.js", f"chen {luc}")
			return v if luc == "ngay sau" else bam()
		ar.asset_version = chen
		r = xin_tep(f"bc-assets/{v2}/shell.js")
		ar.asset_version = bam
		lan[luc] = (r.data.decode(), r.headers["Cache-Control"])
		lan[f"{luc}: đúng"] = r.data.decode() == cu or r.headers["Cache-Control"] == "no-cache"
	c("tệp đổi đúng lúc đang trả: nội dung mới không được giữ lại dưới phiên bản cũ", all(lan.values()), lan)
finally:
	ar.ROOT = goc_root
	shutil.rmtree(tam)

lay_hook, kho = frappe.get_hooks, frappe.cache()
try:
	for nhan, ds, con in (("danh sách hook trong Redis chưa có renderer: tự bỏ nó và danh sách địa chỉ đã trả 404", ["pkd.asset_renderer.PKDAssetRenderer"], [None, None, "giu"]),
			("… đã có thì không đụng tới Redis", [ar.HOOK], ["a", "b", "giu"])):
		for k, v in (("app_hooks", "a"), ("website_404", "b"), ("khac", "giu")):
			kho.set_value(k, v)
		frappe.get_hooks = lambda *_a, ds=ds, **_k: ds
		d = ar.asset_base()
		c(nhan, d == base and [kho.get_value(k) for k in ("app_hooks", "website_404", "khac")] == con, [kho.get_value(k) for k in ("app_hooks", "website_404", "khac")])
finally:
	frappe.get_hooks = lay_hook
	for k in ("app_hooks", "website_404", "khac"):
		kho.delete_value(k)

# ─── D ─────────────────────────────────────────────────────────────────────
print("\nD. get_context thật của www/bc.py, www/bc_xuong.py")
reset()
bc_settings()
import bc.www.bc as trang_bc  # noqa: E402
import bc.www.bc_xuong as trang_3d  # noqa: E402

frappe.sessions = frappe._dict(get_csrf_token=lambda: "x")  # Frappe giả không có phiên thật
ctx = trang_bc.get_context(frappe._dict())
c("/bc: asset_base và assetVersion cùng một phiên bản, là phiên bản đang chạy", ctx.asset_base == base and base.endswith(f"/{ctx.bc_context['assetVersion']}") and not ctx.no_access,
	(ctx.asset_base, ctx.bc_context and ctx.bc_context.get("assetVersion")))
c("/bc_xuong: cùng asset_base", trang_3d.get_context(frappe._dict()).asset_base == base)
nguoi = frappe.session.user
try:
	frappe.session.user = "khong-quyen@thu.local"
	ctx = trang_bc.get_context(frappe._dict())
	c("người không có quyền: trang báo không có quyền, không có asset_base", ctx.no_access and not ctx.asset_base, dict(ctx))
finally:
	frappe.session.user = nguoi
c.done()

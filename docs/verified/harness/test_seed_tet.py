"""Bảng ngày Tết mặc định (bc/install.py SEED_TET_DATES) + seed_settings() — MariaDB, bảng thật v16.

bc không có ngày Tết dự phòng: báo cáo Tết chỉ đọc BC Settings › Ngày Tết, năm thiếu → "Chưa khai báo ngày Tết …".
seed_settings() (after_install + after_migrate, tức MỖI lần bench migrate) nối các năm của SEED_TET_DATES còn thiếu,
không ghi đè dòng đã có.

1. import bc.install không đổi gì: không câu SQL nào, không gọi frappe.get_single; DB / cache / Error Log như trước.
2. Bảng SEED_TET_DATES: năm liền một dãy theo thứ tự viết, từ 2023 tới ít nhất 2045; literal không có khoá trùng
   (Python lặng lẽ gộp); mỗi giá trị là (tháng, ngày) có thật trong 21/01–20/02 cùng năm; hai Tết liền nhau cách 12
   hoặc 13 tháng âm; khớp TỪNG năm với phép tính thiên văn độc lập (THIEN_VAN). Đối chiếu lib/lunar.js: lunar_check.mjs.
3–5. seed_settings() trên doc thay thế (DocThay: get_single của frappe giả trả dict, không có append / save — và frappe
   giả không được sửa): (a) site đã seed 2023–2030, quản trị sửa 2027 → nối 2031–2045 mỗi năm một lần, tăng dần, đúng
   ngày; dòng cũ (cả 2027) giữ nguyên; không năm nào hai dòng; save() đúng một lần, BCSettings.validate thật qua; (b)
   chạy lại không nối gì; (c) site mới chưa có dòng → đúng 2023–2045; (d) site có 2040 (ngày quản trị) mà thiếu
   2031–2039 → chỉ nối năm thiếu, 2040 giữ nguyên; (e) mọi dòng được nối: năm của ngày = năm của dòng, ngày rơi vào
   tháng 1–2. (Bảng nối dài quá 2045 thì các ca tự đòi tới năm cuối của bảng.)
6. after_migrate() (hook của bench migrate) cũng nối năm thiếu, không Error Log; đối chứng: bảng có năm trùng thì
   BCSettings.validate (chạy trong save() của doc thay thế) chặn — validate chạy thật, không phải cho qua.
"""
import ast
import contextlib
import datetime
import importlib
import sys

from seed import Check, bc_settings, insert, reset
from schema import doctype_files

import frappe  # noqa: E402  (fake)
from bc.bc.doctype.bc_settings.bc_settings import BCSettings  # noqa: E402  (controller THẬT)

TET = "BC Tet Date"
GOC = frappe.get_single  # get_single của frappe giả (đọc site từ MariaDB) — mỗi ca xong phải trả lại đúng hàm này
SUA_2027 = "2027-02-07"  # ngày quản trị tự đặt cho 2027 — cố ý khác SEED_TET_DATES[2027] (06/02)
SUA_2040 = "2040-02-11"  # ngày quản trị nhập trước cho 2040 — cố ý khác SEED_TET_DATES[2040] (12/02)
# Dòng quản trị có mà bảng mặc định KHÔNG có (bảng bắt đầu 2023): 2022 giữ lại để so sánh, 2099 khai trước trên Desk.
# Ngày = mùng 1 Tết thật (lib/lunar.js).
NGOAI = {2022: "2022-02-01", 2099: "2099-01-21"}

# Mùng 1 Tết âm lịch Việt Nam tính từ thiên văn, ĐỘC LẬP với install.py và lib/lunar.js (phép tính không đọc repo nào):
# điểm sóc + trung khí từ PyEphem, đối chiếu chéo với Meeus viết tay và Skyfield + JPL DE421 — ba cách cùng ra một ngày.
# Tháng âm bắt đầu ở NGÀY có điểm sóc theo giờ UTC+7, tháng 11 chứa đông chí, năm 13 tháng thì tháng đầu tiên không có
# trung khí là tháng nhuận. Chỉ chép kết quả (bộ thử không cần thư viện nào). Sát nửa đêm nhất: 2030 — sóc 23:07 ngày
# 02/02 giờ Việt Nam = 00:07 ngày 03/02 giờ Bắc Kinh, nên lịch Trung Quốc ra 03/02.
THIEN_VAN = {
	2023: "2023-01-22", 2024: "2024-02-10", 2025: "2025-01-29", 2026: "2026-02-17",
	2027: "2027-02-06", 2028: "2028-01-26", 2029: "2029-02-13", 2030: "2030-02-02",
	2031: "2031-01-23", 2032: "2032-02-11", 2033: "2033-01-31", 2034: "2034-02-19",
	2035: "2035-02-08", 2036: "2036-01-28", 2037: "2037-02-15", 2038: "2038-02-04",
	2039: "2039-01-24", 2040: "2040-02-12", 2041: "2041-02-01", 2042: "2042-01-22",
	2043: "2043-02-10", 2044: "2044-01-30", 2045: "2045-02-17",
}
FIELDS = [frappe._dict(f) for f in doctype_files()["BC Settings"][1].get("fields") or [] if f.get("fieldname")]
BANG = {f.fieldname: f.options for f in FIELDS if f.fieldtype in ("Table", "Table MultiSelect")}  # bảng con → DocType


class MetaThay:
	"""doc.meta của DocThay: field theo DocType JSON thật của BC Settings."""

	fields = FIELDS

	def get_field(self, fieldname):
		return next((f for f in FIELDS if f.fieldname == fieldname), None)

	def has_field(self, fieldname):
		return self.get_field(fieldname) is not None

	def get_label(self, fieldname):
		f = self.get_field(fieldname)
		return (f and f.label) or fieldname


class DocThay:
	"""BC Settings thay cho frappe.get_single("BC Settings") trong lúc chạy seed_settings(). Giữ ngữ nghĩa Document v16
	ở mọi chỗ seed_settings() + BCSettings.validate dùng: mọi field của DocType là thuộc tính (tên khác →
	AttributeError), get / set (bảng con: thay cả bảng), append(bảng, dict) → dòng mới cuối bảng, idx nối tiếp, mang
	doctype / parent / parenttype / parentfield (field không phải bảng con → AttributeError), meta.has_field /
	get_label, flags. save() ghi lại lời gọi (cờ + bảng ngày Tết lúc đó) rồi chạy BCSettings.validate THẬT trên chính
	dữ liệu này; lỗi validate ghi lại rồi ném tiếp như save() thật. Không ghi DB: bộ thử đọc thẳng doc sau khi chạy."""

	def __init__(self, goc):
		self.doctype = self.name = "BC Settings"
		self.meta = MetaThay()
		self.flags = frappe._dict()
		self.lan_save = []
		for f in FIELDS:
			self.set(f.fieldname, goc.get(f.fieldname))

	def get(self, key, default=None):
		return self.__dict__.get(key, default)

	def set(self, key, value):
		if key in BANG:
			self.__dict__[key] = []
			for r in value or []:
				self.append(key, r)
		else:
			self.__dict__[key] = value

	def append(self, key, value=None):
		if key not in BANG:
			raise AttributeError(key)
		bang = self.__dict__.setdefault(key, [])
		dong = frappe._dict(value or {})
		dong.update(doctype=BANG[key], parent=self.name, parenttype=self.doctype, parentfield=key)
		dong.docstatus = dong.docstatus or 0
		dong.idx = dong.idx or len(bang) + 1
		bang.append(dong)
		return dong

	def save(self, *a, **k):
		lan = frappe._dict(flags=dict(self.flags), tet=nam_ngay(self.tet_dates), loi=None)
		self.lan_save.append(lan)
		try:
			BCSettings.validate(self)
		except Exception as e:
			lan.loi = f"{type(e).__name__}: {e}"
			raise
		return self


def nam_cua(r):
	try:
		return int(r.year)
	except (TypeError, ValueError):
		return r.year


def nam_ngay(rows):
	return [(nam_cua(r), str(r.tet_date)) for r in rows]


def iso(y):
	"""SEED_TET_DATES[y] dạng 'YYYY-MM-DD'; None khi thiếu năm / giá trị hỏng (bộ thử báo trượt chứ không nổ)."""
	try:
		return datetime.date(y, *install.SEED_TET_DATES[y]).isoformat()
	except (KeyError, TypeError, ValueError):
		return None


def dung_ngay(r):
	"""Dòng mang đúng ngày: = SEED_TET_DATES và = phép tính thiên văn (năm sau 2045: chỉ so SEED_TET_DATES)."""
	y = nam_cua(r)
	return iso(y) is not None and str(r.tet_date) == iso(y) == THIEN_VAN.get(y, iso(y))


def anh_db():
	return (frappe.db.sql("SELECT doctype, field, value FROM `tabSingles` ORDER BY doctype, field, value"),
		frappe.db.sql(f"SELECT name, parent, parenttype, parentfield, idx, `year`, tet_date FROM `tab{TET}` "
			"ORDER BY name"))


def site(dong=None):
	"""DB sạch. dong = [(năm, 'YYYY-MM-DD')…] → BC Settings như seed.bc_settings() với bảng ngày Tết đúng các dòng đó
	(idx theo thứ tự); None → site mới cài: BC Settings chưa lưu gì, chưa có dòng nào."""
	reset()
	if dong is None:
		return
	bc_settings()
	frappe.db.sql(f"DELETE FROM `tab{TET}`")
	for i, (y, d) in enumerate(dong, 1):
		insert(TET, parent="BC Settings", parenttype="BC Settings", parentfield="tet_dates", idx=i, year=y, tet_date=d)


@contextlib.contextmanager
def get_single_tra(doc):
	"""frappe.get_single("BC Settings") → doc trong khối; ra khỏi khối (kể cả khi lỗi) trả lại get_single gốc."""
	goi = []

	def get_single(doctype):
		goi.append(doctype)
		return doc if doctype == "BC Settings" else GOC(doctype)

	frappe.get_single = get_single
	try:
		yield goi
	finally:
		frappe.get_single = GOC


def chay(doc, ham=None):
	"""Chạy seed_settings() (hoặc ham) với doc thay cho BC Settings → (lỗi hoặc None, các lần gọi get_single)."""
	with get_single_tra(doc) as goi:
		try:
			(ham or install.seed_settings)()
			loi = None
		except Exception as e:  # noqa: BLE001
			loi = f"{type(e).__name__}: {e}"
	return loi, goi


def da_luu(doc, lan=1):
	"""save() đúng `lan` lần, lần cuối có cờ của seed_settings, validate thật qua, thấy đúng bảng ngày Tết hiện tại."""
	s = doc.lan_save
	return (len(s) == lan and s[-1].loi is None and s[-1].tet == nam_ngay(doc.tet_dates)
		and s[-1].flags.get("ignore_permissions") is True and s[-1].flags.get("ignore_mandatory") is True)


def kiem_e(c, nhan, moi):
	sai = []
	for r in moi:
		try:
			d = datetime.date.fromisoformat(str(r.tet_date))
			ok = d.year == nam_cua(r) and d.month in (1, 2)
		except (TypeError, ValueError):
			ok = False
		if not ok:
			sai.append((r.year, str(r.tet_date)))
	c(f"{nhan}: mọi dòng được nối có năm của ngày = năm của dòng, ngày rơi vào tháng 1–2 ({len(moi)} dòng)",
		bool(moi) and not sai, sai)


if __name__ == "__main__":
	c = Check()

	print("1. import bc.install")
	site([(y, THIEN_VAN[y]) for y in range(2023, 2031)])
	frappe.cache().set_value("bc:kd.get_summary:x", {"rows": []})
	db0, cache0, log0, n0 = anh_db(), dict(frappe.cache().store), list(frappe.LOGGED), len(frappe.db.queries)
	goi = []
	frappe.get_single = lambda doctype: goi.append(doctype) or GOC(doctype)
	try:
		sys.modules.pop("bc.install", None)
		install = importlib.import_module("bc.install")
	finally:
		frappe.get_single = GOC
	sql = frappe.db.queries[n0:]
	c("import bc.install: không chạy câu SQL nào", not sql, sql[:3])
	c("import bc.install: không gọi frappe.get_single (không seed lúc import)", not goi, goi)
	c("import bc.install: DB (tabSingles + BC Tet Date), cache, Error Log y như trước",
		anh_db() == db0 and dict(frappe.cache().store) == cache0 and frappe.LOGGED == log0)
	BAN_DAU = dict(install.SEED_TET_DATES)

	print("\n2. Bảng SEED_TET_DATES")
	S = install.SEED_TET_DATES
	nam = list(S)
	dau, cuoi = (nam[0], nam[-1]) if nam else (None, None)
	HET = max(2045, cuoi or 0)  # năm cuối các ca dưới đòi: 2045, hoặc năm cuối của bảng khi bảng đã nối dài hơn
	c(f"năm liền một dãy theo thứ tự viết, từ 2023 tới ít nhất 2045: {dau}–{cuoi}, {len(nam)} năm",
		bool(nam) and nam == list(range(2023, cuoi + 1)) and cuoi >= 2045, nam)
	lit = next((n.value for n in ast.parse(open(install.__file__, encoding="utf-8").read()).body
		if isinstance(n, ast.Assign) and [getattr(t, "id", None) for t in n.targets] == ["SEED_TET_DATES"]), None)
	khoa = [ast.unparse(k) if k is not None else "**" for k in lit.keys] if isinstance(lit, ast.Dict) else None
	c(f"literal viết thẳng có {len(khoa or [])} khoá = {len(S)} năm của dict (không khoá trùng bị Python gộp mất)",
		khoa == [str(y) for y in nam], khoa)
	sai = {y: v for y, v in S.items() if not (isinstance(v, tuple) and len(v) == 2 and iso(y)
		and f"{y:04d}-01-21" <= iso(y) <= f"{y:04d}-02-20")}
	c("mỗi giá trị là (tháng, ngày) có thật, trong 21/01–20/02 cùng năm", not sai, sai)
	ngay = {y: datetime.date.fromisoformat(iso(y)) for y in nam if y not in sai}
	cach = [(a, b, (ngay[b] - ngay[a]).days) for a, b in zip(nam, nam[1:]) if a in ngay and b in ngay]
	xa = [x for x in cach if not (353 <= x[2] <= 355 or 383 <= x[2] <= 385)]
	c("hai Tết liền nhau cách 12 hoặc 13 tháng âm (353–355 hoặc 383–385 ngày)", bool(cach) and not xa, xa)
	lech = {y: (iso(y), d) for y, d in THIEN_VAN.items() if iso(y) != d}
	c(f"khớp TỪNG năm với phép tính thiên văn độc lập (UTC+7, {min(THIEN_VAN)}–{max(THIEN_VAN)}; vd 2030 = 02/02)",
		not lech, lech)

	print(f"\n3. Site đã seed 2023–2030, quản trị sửa 2027 → seed_settings() nối 2031–{HET}")
	cu = {y: THIEN_VAN[y] for y in range(2023, 2031)}
	cu[2027] = SUA_2027
	site(cu.items())
	doc = DocThay(GOC("BC Settings"))
	truoc = [dict(r) for r in doc.tet_dates]
	c("trước seed: 8 dòng 2023–2030 đọc từ DB (2027 = 07/02 quản trị đặt)", nam_ngay(doc.tet_dates) == list(cu.items()),
		nam_ngay(doc.tet_dates))
	loi, goi = chay(doc)
	c("seed_settings() chạy không lỗi, đọc BC Settings một lần, xong trả lại get_single gốc",
		loi is None and goi == ["BC Settings"] and frappe.get_single is GOC, (loi, goi))
	c("8 dòng cũ giữ nguyên từng cột, ở đầu bảng, đúng thứ tự — 2027 vẫn là ngày quản trị đặt",
		[dict(r) for r in doc.tet_dates[:8]] == truoc and str(doc.tet_dates[4].tet_date) == SUA_2027,
		nam_ngay(doc.tet_dates[:8]))
	moi = doc.tet_dates[8:]
	c(f"(a) nối 2031–{HET}, mỗi năm đúng một dòng, tăng dần", [nam_cua(r) for r in moi] == list(range(2031, HET + 1)),
		[r.year for r in moi])
	c("(a) ngày từng dòng nối = SEED_TET_DATES = phép tính thiên văn", bool(moi) and all(dung_ngay(r) for r in moi),
		nam_ngay(moi))
	c(f"(a) dòng nối là BC Tet Date của BC Settings › tet_dates, idx 9–{8 + len(moi)} nối tiếp", bool(moi)
		and [r.idx for r in moi] == list(range(9, 9 + len(moi))) and all((r.doctype, r.parent, r.parenttype,
		r.parentfield) == (TET, "BC Settings", "BC Settings", "tet_dates") for r in moi),
		[(r.idx, r.parentfield) for r in moi])
	nam = [nam_cua(r) for r in doc.tet_dates]
	c(f"(a) không năm nào hai dòng; bảng đủ 2023–{HET}", len(nam) == len(set(nam))
		and sorted(nam) == list(range(2023, HET + 1)), nam)
	c("(a) save() đúng một lần (ignore_permissions + ignore_mandatory), BCSettings.validate thật qua trên cả bảng",
		da_luu(doc), doc.lan_save)
	kiem_e(c, "(e) site đã seed", moi)
	anh = [dict(r) for r in doc.tet_dates]
	loi, goi = chay(doc)
	c("(b) chạy lại (bench migrate lần sau): không nối dòng nào, mọi dòng giữ nguyên từng cột",
		loi is None and [dict(r) for r in doc.tet_dates] == anh, (loi, nam_ngay(doc.tet_dates[len(anh):])))
	c("(b) chạy lại: save() lần thứ hai, validate vẫn qua", da_luu(doc, 2), doc.lan_save[1:])

	print("\n4. Site mới cài: BC Settings chưa lưu gì, chưa có dòng ngày Tết")
	site(None)
	doc = DocThay(GOC("BC Settings"))
	c("trước seed: bảng ngày Tết trống", doc.tet_dates == [], doc.tet_dates)
	loi, goi = chay(doc)
	c("seed_settings() chạy không lỗi, xong trả lại get_single gốc",
		loi is None and goi == ["BC Settings"] and frappe.get_single is GOC, (loi, goi))
	n = HET - 2022
	c(f"(c) đúng 2023–{HET} ({n} dòng), tăng dần, idx 1–{n}", [nam_cua(r) for r in doc.tet_dates]
		== list(range(2023, HET + 1)) and [r.idx for r in doc.tet_dates] == list(range(1, n + 1)),
		nam_ngay(doc.tet_dates))
	c("(c) ngày = SEED_TET_DATES = phép tính thiên văn (cả 2030 = 02/02)",
		bool(doc.tet_dates) and all(dung_ngay(r) for r in doc.tet_dates), nam_ngay(doc.tet_dates))
	c("(c) save() đúng một lần, validate thật qua", da_luu(doc), doc.lan_save)
	kiem_e(c, "(e) site mới", doc.tet_dates)

	print("\n5. Site có sẵn 2040 (ngày quản trị) mà thiếu 2031–2039")
	cu = {y: THIEN_VAN[y] for y in range(2023, 2031)}
	cu[2040] = SUA_2040
	site(cu.items())
	doc = DocThay(GOC("BC Settings"))
	truoc = [dict(r) for r in doc.tet_dates]
	loi, goi = chay(doc)
	c("seed_settings() chạy không lỗi, xong trả lại get_single gốc",
		loi is None and goi == ["BC Settings"] and frappe.get_single is GOC, (loi, goi))
	moi = doc.tet_dates[len(truoc):]
	c(f"(d) chỉ nối năm còn thiếu, tăng dần: 2031–2039 rồi 2041–{HET}",
		[nam_cua(r) for r in moi] == [*range(2031, 2040), *range(2041, HET + 1)], [r.year for r in moi])
	c("(d) 9 dòng cũ giữ nguyên từng cột — 2040 vẫn là 11/02 quản trị nhập", len(truoc) == 9
		and [dict(r) for r in doc.tet_dates[:9]] == truoc and str(doc.tet_dates[8].tet_date) == SUA_2040,
		nam_ngay(doc.tet_dates[:9]))
	nam = [nam_cua(r) for r in doc.tet_dates]
	c(f"(d) 2040 đúng một dòng, không năm nào hai dòng; bảng đủ 2023–{HET}",
		nam.count(2040) == 1 and len(nam) == len(set(nam)) and sorted(nam) == list(range(2023, HET + 1)), nam)
	c(f"(d) ngày các dòng nối = SEED_TET_DATES = phép tính thiên văn, idx 10–{9 + len(moi)} nối tiếp", bool(moi)
		and all(dung_ngay(r) for r in moi) and [r.idx for r in moi] == list(range(10, 10 + len(moi))), nam_ngay(moi))
	c("(d) save() đúng một lần, validate thật qua", da_luu(doc), doc.lan_save)
	kiem_e(c, "(e) site có 2040", moi)

	print("\n6. Site có dòng NGOÀI bảng mặc định: 2022 (giữ để so sánh), 2099 (quản trị khai trước)")
	site([(2022, NGOAI[2022]), *((y, THIEN_VAN[y]) for y in range(2023, 2031)), (2099, NGOAI[2099])])
	doc = DocThay(GOC("BC Settings"))
	truoc = [dict(r) for r in doc.tet_dates]
	loi, goi = chay(doc)
	c("seed_settings() chạy không lỗi, xong trả lại get_single gốc",
		loi is None and goi == ["BC Settings"] and frappe.get_single is GOC, (loi, goi))
	c("10 dòng cũ — kể cả 2022 và 2099, không có trong bảng mặc định — giữ nguyên từng cột, ở đầu bảng, đúng thứ tự",
		len(truoc) == 10 and [dict(r) for r in doc.tet_dates[:10]] == truoc, nam_ngay(doc.tet_dates[:10]))
	moi = doc.tet_dates[len(truoc):]
	mong = [y for y in range(2031, HET + 1) if y not in NGOAI]
	c(f"chỉ nối năm bảng mặc định còn thiếu (2031–{HET}), tăng dần, đúng ngày; không xoá, không chèn trước dòng cũ",
		bool(moi) and [nam_cua(r) for r in moi] == mong and all(dung_ngay(r) for r in moi), nam_ngay(moi))
	nam = [nam_cua(r) for r in doc.tet_dates]
	c("2022 và 2099 mỗi năm đúng một dòng, không năm nào hai dòng",
		nam.count(2022) == 1 and nam.count(2099) == 1 and len(nam) == len(set(nam)), nam)
	c("save() đúng một lần, validate thật qua", da_luu(doc), doc.lan_save)
	anh = [dict(r) for r in doc.tet_dates]
	loi, goi = chay(doc)
	c("chạy lại: không nối, không xoá dòng nào, mọi dòng giữ nguyên từng cột",
		loi is None and [dict(r) for r in doc.tet_dates] == anh, (loi, nam_ngay(doc.tet_dates)))

	print("\n7. after_migrate (bench migrate) + đối chứng validate")
	site([(y, THIEN_VAN[y]) for y in range(2023, 2031)])
	doc = DocThay(GOC("BC Settings"))
	log0 = len(frappe.LOGGED)
	loi, goi = chay(doc, install.after_migrate)
	c(f"after_migrate(): nối 2031–{HET} qua seed_settings(), save() một lần, không Error Log",
		loi is None and goi == ["BC Settings"] and [nam_cua(r) for r in doc.tet_dates] == list(range(2023, HET + 1))
		and da_luu(doc) and len(frappe.LOGGED) == log0 and frappe.get_single is GOC, (loi, frappe.LOGGED[log0:]))
	site([(2023, THIEN_VAN[2023]), (2024, THIEN_VAN[2024]), (2024, "2024-02-11")])  # quản trị nhập 2024 hai lần
	doc = DocThay(GOC("BC Settings"))
	loi, goi = chay(doc)
	c("đối chứng: bảng có năm trùng → BCSettings.validate THẬT trong save() chặn (Mỗi năm chỉ khai báo một ngày Tết.)",
		loi == "ValidationError: Mỗi năm chỉ khai báo một ngày Tết." and len(doc.lan_save) == 1
		and doc.lan_save[0].loi == loi and frappe.get_single is GOC, (loi, doc.lan_save))
	c("seed_settings() không sửa SEED_TET_DATES", install.SEED_TET_DATES == BAN_DAU, install.SEED_TET_DATES)
	c.done()

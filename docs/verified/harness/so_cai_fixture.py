"""Sổ cái thử cho test_tc.py (Báo cáo tài chính) và test_dt.py (Dòng tiền): hệ thống tài khoản, hàm ghi chứng từ, sổ cái sinh ngẫu nhiên, và SoCham, bản tính lại mọi số từ
TỪNG DÒNG sổ cái. SoCham viết riêng từ câu chữ của luật, đọc GL Entry bằng một câu SELECT trần rồi cộng bằng số nguyên, không gọi hàm nào của app: hai bên sai giống nhau là
chuyện khó xảy ra. Mọi tên đều bịa; tiền của ghi() tính bằng triệu đồng, trong SoCham tính bằng đồng.

  danh_muc()                       → nạp công ty, tài khoản, khách, nhà cung cấp, cài đặt
  ghi(loại, số, ngày, *dòng, …)    → một chứng từ, dòng = (khoá tài khoản, nợ, có[, loại đối tượng, đối tượng])
  the_gioi_la(hat)                 → một sổ cái ngẫu nhiên đủ mọi loại chứng từ
  SoCham().can_doi / lai_lo / tai_khoan / tien / so_chi_tiet … → số kỳ vọng
  goi, lech, khop, soat_chu …      → gọi app có ghi lại bản trả về, so số, soát hợp đồng, soát chữ không được trả ra

Nạp tệp này TRƯỚC code của app: flt của bộ giả được thay ở đây.
"""
from __future__ import annotations

import collections
import contextlib
import datetime
import json
import random
from fractions import Fraction

import frappe
from frappe import utils
from seed import bc_settings, insert, reset, single


def flt(v, precision=None):
	"""flt của Frappe v16. Bản của bộ giả là float(v or 0): đổi -0.0 thành 0 nên che mất chỗ app trả -0.0."""
	try:
		so = float(v.replace(",", "") if isinstance(v, str) else v)
	except (TypeError, ValueError):
		return 0.0
	return so if precision is None else round(so, precision)


utils.flt = flt

M, C, C2, HOM_NAY = 1_000_000, "HGC", "KHAC", datetime.date(2026, 10, 27)
CAM = "CHỮ KHÔNG ĐƯỢC TRẢ RA"  # nằm sẵn ở mọi ô diễn giải, đối ứng, người lập
BANG = ("GL Entry", "Account", "Customer", "Supplier", "Company", "Sales Invoice", "Purchase Invoice", "Finance Book", "BC Tet Date", "Employee")

# khoá: (tên tài khoản, Account Number, cha, gốc, loại, dòng khi dư nợ, dòng khi dư có, khoản của dòng tiền). Bốn cột cuối của cây là kỳ vọng VIẾT TAY.
TK = {
	"TS": ("Tài sản", None, None, "Asset", None), "NO": ("Nợ phải trả", None, None, "Liability", None), "VON": ("Vốn chủ sở hữu", None, None, "Equity", None),
	"THU": ("Doanh thu", None, None, "Income", None), "CHI": ("Chi phí", None, None, "Expense", None),
	"111": ("Tiền mặt", "111", "TS", "Asset", None), "112": ("112 - Tiền gửi ngân hàng", None, "TS", "Asset", None),
	"1111": ("Tiền mặt văn phòng", "1111", "111", "Asset", "Cash", "cash", "cash", ""), "1112": ("1112 - Quỹ showroom", None, "111", "Asset", "Cash", "cash", "cash", ""),
	"1121": ("Ngân hàng Thử A 0011223344556", "1121", "112", "Asset", "Bank", "cash", "cash", ""), "1122": ("1122 - Ngân hàng Thử B 9988776655443", None, "112", "Asset", "Bank", "cash", "cash", ""),
	"NHC": ("Ngân hàng Thử C", "19035544332211", "112", "Asset", "Bank", "cash", "cash", ""), "QCU": ("1113 - Quỹ kho cũ", None, "111", "Asset", "Cash", "cash", "cash", ""),
	"113": ("Tiền đang chuyển", "113", "TS", "Asset", "", "cash", "cash", "transfer"), "1281": ("1281 - Tiền gửi có kỳ hạn", None, "TS", "Asset", "", "invest", "invest", "invest"),
	"131": ("131 - Phải thu của khách hàng", None, "TS", "Asset", "Receivable", "receivable", "customer_advance", "customer"),
	"1312": ("Phải thu khách lẻ", "1312", "TS", "Asset", "Receivable", "receivable", "customer_advance", "customer"), "1331": ("1331 - Thuế GTGT được khấu trừ", None, "TS", "Asset", "Tax", "vat", "vat", "tax"),
	"1388": ("1388 - Phải thu khác", None, "TS", "Asset", "", "other_receivable", "other_payable", "other"), "141": ("141 - Tạm ứng", None, "TS", "Asset", "", "other_receivable", "other_payable", "advance"),
	"156": ("156 - Hàng hoá", None, "TS", "Asset", "Stock", "stock", "stock", "supplier"), "211": ("211 - Tài sản cố định", None, "TS", "Asset", "Fixed Asset", "fixed", "fixed", "asset"),
	"2141": ("2141 - Hao mòn", None, "TS", "Asset", "Accumulated Depreciation", "fixed", "fixed", "asset"), "242": ("242 - Chi phí trả trước", None, "TS", "Asset", "", "prepaid", "prepaid", "prepaid"),
	"244": ("244 - Ký cược", None, "TS", "Asset", "", "other_receivable", "other_payable", "deposit"),
	"331": ("331 - Phải trả cho người bán", None, "NO", "Liability", "Payable", "supplier_advance", "payable", "supplier"), "SRB": ("Hàng về chưa có hoá đơn", None, "NO", "Liability", "Stock Received But Not Billed", "unbilled", "unbilled", "supplier"),
	"3331": ("33311 - Thuế GTGT đầu ra", None, "NO", "Liability", "Tax", "tax_paid", "tax", "tax"), "3334": ("3334 - Thuế TNDN", None, "NO", "Liability", "Tax", "tax_paid", "tax", "tax"),
	"334": ("334 - Phải trả người lao động", None, "NO", "Liability", "", "other_receivable", "wages", "wages"), "3383": ("3383 - Bảo hiểm xã hội", None, "NO", "Liability", "", "other_receivable", "other_payable", "insurance"),
	"3388": ("3388 - Phải trả khác", None, "NO", "Liability", "", "other_receivable", "other_payable", "other"), "341": ("341 - Vay ngân hàng", None, "NO", "Liability", "", "loan", "loan", "loan"),
	"411": ("411 - Vốn góp", None, "VON", "Equity", "Equity", "capital", "capital", "capital"), "4211": ("4211 - Lợi nhuận năm trước", None, "VON", "Equity", "", "retained", "retained", "profit"),
	"4212": ("4212 - Lợi nhuận năm nay", None, "VON", "Equity", "", "retained", "retained", "profit"), "TAM": ("Số dư ban đầu tạm", None, "VON", "Equity", "Temporary", "temporary", "temporary", "opening"),
	"511": ("511 - Doanh thu bán hàng", None, "THU", "Income", "Income Account", "revenue", "revenue", "customer"), "5211": ("5211 - Chiết khấu thương mại", None, "THU", "Income", "", "deduction", "deduction", "customer"),
	"5213": ("5213 - Hàng bán bị trả lại", None, "THU", "Income", "", "deduction", "deduction", "customer"), "515": ("515 - Thu tài chính", None, "THU", "Income", "", "fin_income", "fin_income", "finance"),
	"711": ("711 - Thu nhập khác", None, "THU", "Income", "", "other_income", "other_income", "other"), "632": ("632 - Giá vốn hàng bán", None, "CHI", "Expense", "Cost of Goods Sold", "cost", "cost", "supplier"),
	"635": ("635 - Chi phí tài chính", None, "CHI", "Expense", "", "fin_cost", "fin_cost", "finance"), "6411": ("6411 - Chi phí bán hàng MT", None, "CHI", "Expense", "", "selling", "selling", "selling"),
	"6421": ("6421 - Chi phí nhân viên quản lý", None, "CHI", "Expense", "", "admin", "admin", "admin"), "6427": ("6427 - Chi phí dịch vụ mua ngoài", None, "CHI", "Expense", "", "admin", "admin", "admin"),
	"LA": ("Chi phí lặt vặt", None, "CHI", "Expense", "", "unsorted", "unsorted", "other"), "811": ("811 - Chi phí khác", None, "CHI", "Expense", "", "other_cost", "other_cost", "other"),
	"8211": ("8211 - Thuế thu nhập doanh nghiệp", None, "CHI", "Expense", "", "income_tax", "income_tax", "tax"), "911": ("911 - Xác định kết quả kinh doanh", None, "CHI", "Expense", "", "closing", "closing", "other"),
}
TEN = {k: f"{so + ' - ' if so and len(so) < 6 else ''}{ten} - HGC" for k, (ten, so, *_x) in TK.items()}
LA = {k: k for k in TK if TK[k][4] is not None}  # các tài khoản ghi sổ được
SO = {k: {"3331": "33311", "QCU": "1113", "NHC": "", "SRB": "", "TAM": "", "LA": ""}.get(k, k) for k in LA}  # số hiệu hiện ra màn hình
TIEN = [k for k in LA if TK[k][4] in ("Cash", "Bank")]
KHACH = {f"KH-{i}": f"Khách thử {i:02d}" for i in range(1, 9)}
NCC = {f"NCC-{i}": f"Nhà cung cấp thử {i:02d}" for i in range(1, 6)}
NHAN_VIEN = [f"HR-EMP-{i:05d}" for i in range(1, 5)]
HO_TEN = ["Nguyễn Văn Bịa", "Trần Thị Bịa", "Lê Bịa", "Phạm Bịa Bịa"]
RIENG = [f"141{i} - Tạm ứng {ten} - HGC" for i, ten in enumerate(HO_TEN, 1)]   # tạm ứng mở riêng cho từng người (tam_ung_rieng): app phải cộng vào 141
TAI_SAN = {"cash", "invest", "receivable", "supplier_advance", "other_receivable", "bad_debt", "stock", "vat", "tax_paid", "prepaid", "fixed", "building", "property", "long_invest", "other_asset"}
CO_THU = {"revenue", "fin_income", "other_income"}
LAI_LO = CO_THU | {"deduction", "cost", "selling", "admin", "making", "fin_cost", "other_cost", "unsorted", "income_tax"}

_giay = [0]


def don_sach():
	"""Về DB trống mà không dựng lại bảng."""
	for b in BANG:
		frappe.db.sql(f"DELETE FROM `tab{b}`")
	frappe.db.sql("DELETE FROM `tabSingles`")
	frappe.cache().store.clear()


def danh_muc(cache_ttl=0):
	bc_settings(cache_ttl=cache_ttl)
	single("Global Defaults", default_company=C)
	single("Ketoan Portal Settings", default_company=C, cash_bank_account_filter="Cash and Bank")
	insert("Company", name=C, company_name=C, abbr="HGC", default_currency="VND")
	for i, (k, (ten, so, cha, goc, loai, *_x)) in enumerate(TK.items(), 1):
		insert("Account", name=TEN[k], account_name=ten, account_number=so, company=C, is_group=int(loai is None), root_type=goc, account_type=loai or "",
			parent_account=TEN[cha] if cha else None, lft=i, rgt=i)
	insert("Account", name="1111 - KHAC", account_name="Tiền mặt công ty khác", account_number="1111", company=C2, is_group=0, root_type="Asset", account_type="Cash", lft=999, rgt=999)
	for ma, ten in KHACH.items():
		insert("Customer", name=ma, customer_name=ten)
	for ma, ten in NCC.items():
		insert("Supplier", name=ma, supplier_name=ten)
	for ma, ten in zip(NHAN_VIEN, HO_TEN):
		insert("Employee", name=ma, employee_name=ten)


def tam_ung_rieng():
	"""141 thành tài khoản cha, mỗi nhân viên một tài khoản con mang họ tên người đó."""
	frappe.db.sql("UPDATE `tabAccount` SET is_group = 1 WHERE name = %s", TEN["141"])
	for i, ten in enumerate(RIENG):
		insert("Account", name=ten, account_name=ten[:-6], company=C, is_group=0, root_type="Asset", account_type="", parent_account=TEN["141"], lft=900 + i, rgt=900 + i)


def ghi(loai, so, ngay, *dong, mo="No", huy=0, cty=C, **o):
	"""Một chứng từ, tiền tính bằng triệu đồng. Mỗi dòng muộn hơn dòng trước một giây: chứng từ ghi sau thì creation lớn hơn."""
	for tk, no, co, *ai in dong:
		_giay[0] += 1
		luc = datetime.datetime(2025, 1, 1) + datetime.timedelta(seconds=_giay[0])
		insert("GL Entry", **{"posting_date": str(ngay), "account": TEN.get(tk, tk), "debit": round(no * M), "credit": round(co * M), "voucher_type": loai, "voucher_no": so, "company": cty,
			"party_type": ai[0] if ai else None, "party": ai[1] if ai else None, "is_opening": mo, "is_cancelled": huy, "creation": str(luc), "remarks": CAM, "against": CAM, "owner": CAM, **o})


def bt(so, ngay, *dong, **o):
	ghi("Journal Entry", so, ngay, *dong, **o)


def kh(i):
	return "Customer", f"KH-{i}"


def nc(i):
	return "Supplier", f"NCC-{i}"


def nv(i):
	return "Employee", NHAN_VIEN[i - 1]


@contextlib.contextmanager
def mot_lan():
	"""Gộp mọi câu ghi vào một giao dịch cho nhanh."""
	frappe.db.sql("START TRANSACTION")
	yield
	frappe.db.sql("COMMIT")


@contextlib.contextmanager
def tam(sach=False):
	"""Dữ liệu thêm cho một phép thử: ra khỏi khối là mất sạch. sach: bắt đầu từ sổ cái trống."""
	frappe.db.sql("START TRANSACTION")
	try:
		if sach:
			frappe.db.sql("DELETE FROM `tabGL Entry`")
		yield
	finally:
		frappe.db.sql("ROLLBACK")
		frappe.cache().store.clear()


# ═══════════════════════════════════════════════════════════════════════════
# Gọi app, so sánh
# ═══════════════════════════════════════════════════════════════════════════
XEM, LA_MAT = "viewer@example.com", "nguoi-la@example.com"
CHAN, AN = ("PermissionError", "Không có quyền"), ("PermissionError", "Mảng báo cáo này đang được quản trị ẩn.")
DA_GOI = []   # [(tên method, bản trả về)] của cả bộ, để soát hợp đồng ở phần cuối


def goi(ham, *a, **k):
	d = ham(*a, **k)
	DA_GOI.append((ham.__module__[7:] + "." + ham.__name__, d))
	return d


def loi_cua(ham, *a, **k):
	"""(lớp lỗi, câu báo) của một lời gọi phải lỗi; None nếu nó chạy trót lọt."""
	try:
		ham(*a, **k)
	except Exception as e:  # noqa: BLE001
		return type(e).__name__, str(e)


def trieu(v):
	return None if v is None else round(v / M, 6)


def lech(a, b, o=""):
	"""Chỗ lệch đầu tiên giữa số nhận được (a) và số tính tay (b)."""
	if isinstance(a, dict) and isinstance(b, dict):
		o_, a, b = f"{o}.", {k: a.get(k, "∅") for k in {**a, **b}}, {k: b.get(k, "∅") for k in {**a, **b}}
		return next((lech(a[k], b[k], o_ + str(k)) for k in a if a[k] != b[k]), "")
	if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
		return next((lech(x, y, f"{o}[{i}]") for i, (x, y) in enumerate(zip(a, b)) if x != y), "")
	return f"{o}: nhận {str(a)[:300]} ≠ đúng ra {str(b)[:300]}" if a != b else ""


def dong_so(d):
	"""Các dòng của một trang sổ: (ngày/tháng, số chứng từ hoặc "nhân viên", tăng, giảm, số dư)."""
	return [(f"{int(r['date'][8:])}/{int(r['date'][5:7])}", "nhân viên" if r.get("staff") else r["voucher"], trieu(r["inc"]), trieu(r["dec"]), trieu(r["balance"])) for r in d["rows"]]


# ─── Hợp đồng ────────────────────────────────────────────────────────────────
def _so(x):
	return isinstance(x, (int, float)) and not isinstance(x, bool) and str(x) != "-0.0" and round(x, 2) == x


def _kieu(ham, trong=False):
	return lambda x: (trong and x is None) or ham(x)


def _ngay(x):
	return isinstance(x, str) and len(x) == 10 and bool(datetime.date.fromisoformat(x))


H_SO, H_SO0 = _kieu(_so), _kieu(_so, True)   # số tiền; số tiền hoặc null
H_NGAY, H_NGAY0 = _kieu(_ngay), _kieu(_ngay, True)
H_DEM, H_DEM0 = _kieu(lambda x: type(x) is int), _kieu(lambda x: type(x) is int, True)
H_CHU, H_CHU0, H_CO = _kieu(lambda x: isinstance(x, str)), _kieu(lambda x: isinstance(x, str), True), _kieu(lambda x: isinstance(x, bool))


def ds(mau):
	return lambda x: isinstance(x, list) and all(khop(mau, y) for y in x)


def mot_trong(*mau):
	return lambda x: any(x is None if m is None else khop(m, x) for m in mau)


def khop(mau, x):
	"""x có đủ và chỉ có các khoá của mau (khoá có dấu ? ở đầu: có thể vắng), giá trị nào cũng đúng kiểu."""
	if not isinstance(mau, dict):
		return mau(x)
	return isinstance(x, dict) and {k for k in mau if k[0] != "?"} <= set(x) <= {k.lstrip("?") for k in mau} and all(khop(mau.get(k) or mau["?" + k], v) for k, v in x.items())


H_TK = {"key": H_CHU, "no": H_CHU, "name": H_CHU}
H_KY = {"key": H_CHU, "kind": H_CHU, "from": H_NGAY, "to": H_NGAY, "end": H_NGAY, "running": H_CO}
H_SO_KY = {"key": H_CHU, "from": H_NGAY, "to": H_NGAY, "has_data": H_CO}
H_KHOAN = ds({"key": H_CHU, "label": H_CHU, "amount": H_SO, "prev": H_SO0})
H_DONG = ds(mot_trong({"date": H_NGAY, "inc": H_SO, "dec": H_SO, "balance": H_SO0, "staff": H_CO}, {"date": H_NGAY, "inc": H_SO, "dec": H_SO, "balance": H_SO0, "kind": H_CHU, "voucher": H_CHU,
	"counter": ds({"no": H_CHU, "name": H_CHU, "amount": H_SO, "?customer": H_CHU, "?supplier": H_CHU, "?cash": H_CO}), "?counter_more": H_DEM, "?customer": H_CHU, "?supplier": H_CHU, "?customers": H_DEM, "?suppliers": H_DEM,
	"?transfer": H_CO}))
H_SO_TIEN = {"meta": {"today": H_NGAY, "first_day": H_NGAY0}, "period": H_KY, "account": {**H_TK, "kind": H_CHU, "side": H_CHU}, "sort": H_CHU, "only": H_CHU, "opening": H_SO, "in": H_SO, "out": H_SO, "transfer_in": H_SO,
	"transfer_out": H_SO, "closing": H_SO, "in_groups": H_KHOAN, "out_groups": H_KHOAN, "rows": H_DONG, "cut": H_CO}


def _cap(x):
	"""Mọi cặp (khoá, chữ) trong một bản trả về."""
	if isinstance(x, dict):
		for k, v in x.items():
			yield from ([(k, v)] if isinstance(v, str) else _cap(v))
	elif isinstance(x, list):
		for v in x:
			yield from _cap(v)


def soat_chu(cam=()) -> list:
	"""Chữ không được có trong mọi bản trả về đã gọi: diễn giải, người lập, tên tài khoản trên ERPNext, số tài khoản ngân hàng, họ tên và mã nhân viên, cam (số chứng từ có dòng của nhân viên);
	tên khách, nhà cung cấp chỉ được nằm ở các khoá tên."""
	nguoi, ra = {*KHACH.values(), *NCC.values()}, set()
	for ten, d in DA_GOI:
		chu = json.dumps(d, ensure_ascii=False)
		ra |= {(ten, x) for x in (CAM, ' - HGC"', "0011223344556", "9988776655443", "19035544332211", "Bịa", "BIA", *NHAN_VIEN, *cam) if x in chu}
		ra |= {(ten, k) for k, v in _cap(d) if v in nguoi and k not in ("customer", "supplier")}
	return sorted(ra)[:5]


# ═══════════════════════════════════════════════════════════════════════════
# Bản tính chậm
# ═══════════════════════════════════════════════════════════════════════════
KHOA = {**{ten: k for k, ten in TEN.items()}, **dict.fromkeys(RIENG, "141")}
Dong = collections.namedtuple("Dong", "ngay loai so tk ben ai no co mo luc rieng")   # rieng: tên tài khoản mở riêng cho một người


def cuoi_thang(d: datetime.date) -> datetime.date:
	return (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)


class SoCham:
	def __init__(self, hom_nay=HOM_NAY):
		self.moi = []   # mọi dòng còn hiệu lực, kể cả ghi sau hôm nay
		for r in frappe.db.sql("SELECT * FROM `tabGL Entry`", as_dict=True):
			if r.company == C and not r.is_cancelled:
				self.moi.append(Dong(r.posting_date, r.voucher_type, r.voucher_no, KHOA[r.account], r.party_type or "", r.party or "", int(r.debit), int(r.credit), r.is_opening == "Yes", str(r.creation), r.account if r.account in RIENG else ""))
		self.dong = [d for d in self.moi if d.ngay <= hom_nay]
		self.ket = self._ket_chuyen()
		self.kin = {(d.loai, d.so) for d in self.dong if self.rieng_tu(d)}

	# ── Kết chuyển ──
	def _ket_chuyen(self) -> dict:
		"""{(loại, số, ngày): {tài khoản lãi lỗ: [nợ, có]}} phần là bút toán kết chuyển. Luật: Period Closing Voucher thì mọi dòng lãi lỗ; bút toán thì
		a) chỉ có lãi lỗ với 911 (và 421): cả tờ; b) chỉ có lãi lỗ với 421: cả tờ nếu có dòng ghi ngược bên (doanh thu ghi nợ, chi phí ghi có); c) có thêm tài khoản khác mà có 911, 421: chỉ
		các dòng ghi ngược bên; d) chỉ có 521 ghi có với 511: cả tờ. Dòng ghi ở ngày sau ngày đầu của tờ là dòng huỷ của sổ cái bất biến: đọc ngược lại."""
		to = collections.defaultdict(list)
		for d in self.moi:
			if d.loai in ("Journal Entry", "Period Closing Voucher"):
				to[(d.loai, d.so)].append(d)
		ra = {}
		for (loai, so), ds in to.items():
			dau = min(d.ngay for d in ds)
			gop = collections.defaultdict(lambda: [0, 0])
			for d in ds:
				x = gop[(d.ngay, d.tk)]
				x[0] += d.no
				x[1] += d.co
			dong = {k: TK[k][5] for _n, k in gop}
			la_ket = loai == "Period Closing Voucher"
			nguoc = set()
			for (ngay, tk), (no, co) in gop.items():
				if dong[tk] in LAI_LO:
					no, co = (no, co) if ngay == dau else (co, no)
					if (no if dong[tk] in CO_THU else co) > 0:
						nguoc.add((ngay, tk))
			cac = set(dong.values())
			khac = cac - LAI_LO - {"closing", "retained"}
			tru_co = any(dong[tk] == "deduction" and (co if ngay == dau else no) > 0 for (ngay, tk), (no, co) in gop.items())
			for (ngay, tk), (no, co) in gop.items():
				if dong[tk] not in LAI_LO:
					continue
				if la_ket or (cac & {"closing", "retained"} and not khac and ("closing" in cac or nguoc)) or (cac == {"revenue", "deduction"} and tru_co):
					phan = [no, co]
				elif cac & {"closing", "retained"} and khac and (ngay, tk) in nguoc:
					phan = [no, 0] if (dong[tk] in CO_THU) == (ngay == dau) else [0, co]
				else:
					continue
				if phan[0] or phan[1]:
					ra.setdefault((loai, so, ngay), {})[tk] = phan
		return ra

	# ── Bảng cân đối ──
	def can_doi(self, dong: list) -> dict:
		"""{(dòng, tài khoản hoặc "" = lãi lỗ chưa kết chuyển): số tiền theo chiều của dòng} của các dòng sổ cái dong."""
		ra, co_trong = collections.defaultdict(int), {d.tk for d in dong if not d.ben and not d.rieng}
		nguoi = collections.defaultdict(lambda: collections.defaultdict(int))
		for d in dong:
			no_, co_ = TK[d.tk][5:7]
			if no_ in LAI_LO:
				ra[("retained", "")] += d.co - d.no
			elif no_ == "closing":
				ra[("retained", d.tk)] += d.co - d.no
			elif no_ == co_:
				ra[(no_, d.tk)] += d.no - d.co if no_ in TAI_SAN else d.co - d.no
			elif d.rieng:   # mỗi tài khoản riêng là một người
				nguoi[(no_, co_, "", d.rieng)][d.tk] += d.no - d.co
			elif d.ben and (d.tk in ("131", "1312", "331") or d.tk not in co_trong):
				if (d.tk in ("131", "1312") and d.ben != "Customer") or (d.tk == "331" and d.ben != "Supplier"):
					no_, co_ = "other_receivable", "other_payable"
				nguoi[(no_, co_, d.ben, d.ai)][d.tk] += d.no - d.co
			else:
				nguoi[(no_, co_, "", d.tk)][d.tk] += d.no - d.co
		for (no_, co_, _b, _a), theo in nguoi.items():
			for tk, v in theo.items():
				ra[(no_, tk) if sum(theo.values()) > 0 else (co_, tk)] += v if sum(theo.values()) > 0 else -v
		return {k: v for k, v in ra.items() if v}

	def den(self, ngay) -> list:
		return [d for d in self.dong if d.ngay <= ngay]

	def dau_ky(self, tu, den) -> list:
		"""Các dòng làm nên số dư đầu kỳ: ghi trước kỳ, hoặc là số dư ban đầu ghi trong kỳ."""
		return [d for d in self.dong if d.ngay < tu or (d.mo and d.ngay <= den)]

	# ── Kết quả kinh doanh ──
	def lai_lo(self, tu, den) -> dict:
		"""{tài khoản: có − nợ} trong kỳ, không kể kết chuyển."""
		ra = collections.defaultdict(int)
		for d in self.dong:
			if tu <= d.ngay <= den and TK[d.tk][5] in LAI_LO:
				ra[d.tk] += d.co - d.no
		for (_l, _s, ngay), theo in self.ket.items():
			if tu <= ngay <= den:
				for tk, (no, co) in theo.items():
					ra[tk] -= co - no
		return {k: v for k, v in ra.items() if v}

	def dong_lai(self, tu, den, *dong) -> int:
		return sum(v for tk, v in self.lai_lo(tu, den).items() if TK[tk][5] in dong)

	# ── Từng tài khoản ──
	def tai_khoan(self, tu, den) -> dict:
		"""{tài khoản: [dư đầu, nợ, có]}; tài khoản lãi lỗ: dư đầu 0, phát sinh gồm cả dòng mở sổ, không kể kết chuyển."""
		ra = collections.defaultdict(lambda: [0, 0, 0])
		for d in self.dong:
			if d.ngay > den:
				continue
			lai = TK[d.tk][5] in LAI_LO
			if d.ngay < tu or (d.mo and not lai):
				if not lai:
					ra[d.tk][0] += d.no - d.co
			else:
				ra[d.tk][1] += d.no
				ra[d.tk][2] += d.co
		for (_l, _s, ngay), theo in self.ket.items():
			if tu <= ngay <= den:
				for tk, (no, co) in theo.items():
					ra[tk][1] -= no
					ra[tk][2] -= co
		return {k: v for k, v in ra.items() if any(v)}

	def rieng_tu(self, d: Dong) -> bool:
		"""Dòng ghi cho nhân viên."""
		return d.ben == "Employee" or d.tk in ("334", "6421")

	def so_chi_tiet(self, tk: str, tu, den) -> list:
		"""[(ngày, số chứng từ hoặc None, nợ, có)] cũ trước; None: cộng mọi chứng từ có dòng của nhân viên trong ngày, đứng trước các dòng khác của ngày đó."""
		to = collections.defaultdict(list)
		for d in self.dong:
			to[(d.loai, d.so, d.ngay)].append(d)
		ra, kin = [], collections.defaultdict(lambda: [0, 0])
		for (loai, so, ngay), ds in to.items():
			cua = [d for d in ds if d.tk == tk and not d.mo]
			if not cua or not tu <= ngay <= den:
				continue
			no, co = sum(d.no for d in cua), sum(d.co for d in cua)
			tru = self.ket.get((loai, so, ngay), {}).get(tk, [0, 0])
			no, co = no - tru[0], co - tru[1]
			khoa_so = all(TK[d.tk][5] in LAI_LO | {"closing", "retained"} and not d.ben for d in ds)
			if (loai, so) in self.kin and not (khoa_so and TK[tk][5] in ("closing", "retained")):
				kin[ngay][0] += no
				kin[ngay][1] += co
			elif no or co:
				ra.append((ngay, 1, min(d.luc for d in cua), so, no, co))
		ra += [(ngay, 0, "", None, *x) for ngay, x in kin.items() if x[0] or x[1]]
		return [(x[0], x[3], x[4], x[5]) for x in sorted(ra, key=lambda x: x[:3])]

	# ── Tiền ──
	def tien(self, tu, den) -> dict:
		"""{(loại, số, ngày): {"tk": {tài khoản tiền: [vào, ra]}, "vao": {khoản: số}, "ra": {khoản: số}, "kin": bool}}: số là phân số, không làm tròn."""
		to = collections.defaultdict(list)
		for d in self.dong:
			if tu <= d.ngay <= den:
				to[(d.loai, d.so, d.ngay)].append(d)
		ra = {}
		for khoa, ds in to.items():
			tien = [d for d in ds if d.tk in TIEN and not d.mo]
			if tien:
				ra[khoa] = self._chia(khoa[0], ds, tien)
		return ra

	def _chia(self, loai: str, ds: list, tien: list) -> dict:
		tk = {k: [sum(d.no for d in tien if d.tk == k), sum(d.co for d in tien if d.tk == k)] for k in dict.fromkeys(d.tk for d in tien)}
		gop = collections.defaultdict(int)
		for d in ds:
			if d.tk not in TIEN:
				gop[(d.tk, d.ben, d.ai)] += d.no - d.co
		kho = [k for k in gop if TK[k[0]][5] in ("stock", "cost")]
		if kho and len(kho) < len(gop) and not sum(gop[k] for k in kho):   # hoá đơn kiêm xuất kho
			gop = {k: v for k, v in gop.items() if k not in kho}
		vao, ra_ = sum(x[0] for x in tk.values()), sum(x[1] for x in tk.values())
		co, no = {k: -v for k, v in gop.items() if v < 0}, {k: v for k, v in gop.items() if v > 0}
		chuyen = max(0, min(max(0, vao - sum(co.values())), max(0, ra_ - sum(no.values()))))
		nguoi = next(((d.tk, d.ai) for d in ds if d.ai), None)
		return {"tk": tk, "vao": self._khoan(loai, nguoi, co, vao - chuyen, chuyen, True), "ra": self._khoan(loai, nguoi, no, ra_ - chuyen, chuyen, False), "kin": any(self.rieng_tu(d) for d in ds)}

	def _khoan(self, loai: str, nguoi, dong: dict, that: int, chuyen: int, vao: bool) -> dict:
		"""{(khoản, tài khoản đối ứng, đối tượng): số tiền}."""
		ra = collections.defaultdict(Fraction)
		if chuyen:
			ra[("transfer", "", "")] += chuyen
		if not that:
			return ra
		if not dong:
			ra[("other", "", "")] += that
			return ra
		if loai in ("Sales Invoice", "Purchase Invoice"):   # trả tiền ngay trên hoá đơn: cả tờ là của người ghi trên hoá đơn
			ra[("customer" if loai == "Sales Invoice" else "supplier", *(nguoi or (max(dong, key=lambda k: dong[k])[0], "")))] += that
			return ra
		thue = [k for k in dong if k[0] in ("1331", "3331")]
		hang = [k for k in dong if k not in thue]
		kem = [k for k in hang if not k[1] and TK[k[0]][7] in ("supplier", "selling", "admin", "making", "asset", "prepaid", "other")] or hang
		goc = max(kem, key=lambda k: dong[k]) if kem else None
		for k, v in dong.items():
			ve = goc if goc and k in thue else k
			ra[(self._ten(ve, vao), ve[0], ve[2] if ve[1] in ("Customer", "Supplier") else "")] += Fraction(v * that, sum(dong.values()))
		return ra

	def _ten(self, k: tuple, vao: bool) -> str:
		x = TK[k[0]][7]
		if k[1] and x in ("other", "customer", "supplier", "advance"):
			x = {"Customer": "customer", "Supplier": "supplier", "Employee": "advance", "Shareholder": "capital"}[k[1]]
		if vao:
			x = {"wages": "advance", "insurance": "tax"}.get(x, x)
			return x if x not in ("selling", "admin", "making", "prepaid", "profit") else "other"
		return {"capital": "profit"}.get(x, x)


# ═══════════════════════════════════════════════════════════════════════════
# Sổ cái ngẫu nhiên
# ═══════════════════════════════════════════════════════════════════════════
def the_gioi_la(hat: int, so_phieu=260):
	"""Sổ cái ngẫu nhiên từ 03/2025 đến 11/2026: mọi loại chứng từ kế toán của công ty hay ghi, và những thứ hiếm (huỷ, công ty khác, ghi sau hôm nay, sổ cái bất biến, kết chuyển ba kiểu, phiếu
	chạm nhiều tài khoản tiền, đối tượng lạ, số dư ban đầu ghi giữa chừng). Tiền là số nguyên đồng nên mọi phép cộng đều đúng tuyệt đối."""
	don_sach()
	danh_muc()
	if hat % 2 == 0:
		tam_ung_rieng()
	r = random.Random(hat)
	dau, n = datetime.date(2025, 3, 1), (datetime.date(2026, 11, 20) - datetime.date(2025, 3, 1)).days
	t = lambda lo=1, hi=90: r.randint(lo * 10_000, hi * 10_000) * 100 / M  # noqa: E731  bội của 100 đồng: 8%, 10%, 60% của nó vẫn là số nguyên
	tien, i = lambda: r.choice(TIEN), 0  # noqa: E731
	ung = lambda e: ("141", e) if hat % 2 else (RIENG[NHAN_VIEN.index(e[1])], r.choice([e, ()]))  # noqa: E731  tài khoản tạm ứng của người này, có hay không ghi tên trên dòng
	du = collections.defaultdict(float)
	frappe.db.sql("START TRANSACTION")
	mo = [(k, t(50, 400), 0) for k in ("1111", "1121", "1122", "156", "211")] + [("131", t(), 0, *kh(1)), ("331", 0, t(), *nc(1)), ("334", 0, t()), ("341", 0, t(100, 300))]
	lech = sum(x[1] - x[2] for x in mo)
	bt("JV-DAU", dau, *mo, ("411" if hat % 3 else "TAM", max(-lech, 0), max(lech, 0)), mo="Yes")

	def phieu(ngay):
		nonlocal i
		i += 1
		a, b, k, s, e = t(), t(), kh(r.randint(1, 8)), nc(r.randint(1, 5)), nv(r.randint(1, 4))
		x, y = tien(), tien()
		no = r.choice(["131", "131", "1312"])
		dang = r.randint(1, 30)
		if dang <= 5:
			ghi("Sales Invoice", f"HD-{i}", ngay, (no, a * 1.08, 0, *k), ("511", 0, a), ("3331", 0, a * .08), ("632", a * .6, 0), ("156", 0, a * .6))
		elif dang == 6:
			ghi("Sales Invoice", f"HD-{i}", ngay, *([(no, a + b, 0, *k), (no, 0, a + b, *k)] if r.random() < .5 else []), (x, a, 0), (y, b, 0), ("511", 0, a + b), ("632", a * .5, 0), ("156", 0, a * .5))
		elif dang == 7:
			insert("Sales Invoice", name=f"TH-{i}", docstatus=1, company=C, is_return=1, customer=k[1])
			ghi("Sales Invoice", f"TH-{i}", ngay, (no, 0, a, *k), ("5213", a, 0))
		elif dang <= 11:
			ghi("Payment Entry", f"PT-{i}", ngay, (x, a, 0), (no, 0, a, *k))
		elif dang <= 13:
			ghi("Purchase Invoice", f"HM-{i}", ngay, ("156", a, 0), ("1331", a * .1, 0), ("331", 0, a * 1.1, *s), *([("331", a * 1.1, 0, *s), (x, 0, a * 1.1)] if r.random() < .2 else []))
		elif dang <= 15:
			ghi("Payment Entry", f"PC-{i}", ngay, ("331", a, 0, *s), (x, 0, a))
		elif dang == 16:
			ghi("Payment Entry", f"CT-{i}", ngay, (r.choice(["1121", "1111", "113"]), a, 0), (r.choice(["1122", "NHC"]), 0, a))
		elif dang == 17:
			bt(f"JV-{i}", ngay, (r.choice(["6411", "6427", "LA", "811", "242", "211"]), a, 0), ("1331", a * .1, 0), (x, 0, a * 1.1))
		elif dang == 18:
			bt(f"JV-{i}", ngay, ("6421", a, 0), ("334", 0, a))
		elif dang == 19:
			bt(f"JV-{i}", ngay, ("334", a, 0, *(e if r.random() < .5 else ())), (x, 0, a))
		elif dang == 20:
			(tk, ai), (tk2, ai2) = ung(e), ung(nv(1))
			bt(f"JV-{i}", ngay, (tk, a, 0, *ai), (x, 0, a), *([(tk2, 0, b, *ai2), (x, b, 0)] if r.random() < .3 else []))   # có khi một người lấy, một người trả
		elif dang == 21:
			tk, ai = ung(e)
			bt(f"JV-{i}", ngay, ("6411", a, 0), (tk, 0, a, *ai))
		elif dang == 22:
			bt(f"JV-{i}", ngay, *r.choice([[("635", a, 0), ("341", b, 0), (x, 0, a + b)], [(x, a, 0), ("341", 0, a)], [(x, a, 0), ("515", 0, a)], [("3331", a, 0), (x, 0, a)], [(x, a, 0), ("411", 0, a)],
				[("4211", a, 0), (x, 0, a)], [("8211", a, 0), ("3334", 0, a)], [("1281", a, 0), (x, 0, a)], [("3383", a, 0), (x, 0, a)], [(x, a, 0), ("244", 0, a)]]))
		elif dang == 23:   # mấy tài khoản tiền trong một tờ, vừa vào vừa ra
			bt(f"JV-{i}", ngay, ("1111", a, 0), ("1121", b, 0), ("1122", 0, a), ("131", 0, b, *k))
		elif dang == 24:   # hai khách, hai khoản, thuế
			bt(f"JV-{i}", ngay, (x, a + b, 0), ("131", 0, a, *k), ("711", 0, b * .9), ("3331", 0, b - b * .9))
		elif dang == 25:   # khách cũng là nhà cung cấp; đối tượng lạ trên 131
			bt(f"JV-{i}", ngay, ("331", a, 0, *s), ("131", 0, a, *k)) if r.random() < .5 else bt(f"JV-{i}", ngay, ("131", a, 0, *e), ("1388", 0, a, *k))
		elif dang == 26:
			bt(f"JV-{i}", ngay, ("1388", a, 0, *(s if r.random() < .5 else k)), (r.choice([x, "3388"]), 0, a))
		elif dang == 27:   # chi phí năm trước, đưa vào hay lấy ra khỏi lợi nhuận
			bt(f"JV-{i}", ngay, *r.choice([[("6427", a, 0), ("4211", 0, a)], [("4211", a, 0), ("6427", 0, a)], [("511", a, 0), ("4211", 0, a)]]))
		elif dang == 28:
			bt(f"JV-{i}", ngay, *r.choice([[("511", a, 0), ("5211", 0, a)], [("5211", a, 0), ("511", 0, a)], [("5211", a, 0), ("3331", a * .1, 0), ("131", 0, a * 1.1, *k)]]))
		elif dang == 29:   # tờ vừa kết chuyển vừa có tài khoản khác; tờ ghi nợ và có trên cùng một tài khoản
			bt(f"JV-{i}", ngay, *r.choice([[("911", a, 0), ("6411", 0, a * .7), ("156", 0, a - a * .7)], [("511", a, 0), ("6411", b, 0), ("911", 0, a), ("331", 0, b, *s)],
				[(x, a, 0), (x, 0, a), ("6427", b, 0), ("6427", 0, b)], [("1121", a, 0), ("1121", 0, b), ("131", 0, a, *k), ("6411", b, 0)]]))
		else:
			bt(f"JV-{i}", ngay, ("SRB", a, 0), ("331", 0, a, *s))

	ngay_ghi = sorted(dau + datetime.timedelta(days=r.randint(1, n)) for _ in range(so_phieu))
	thang = None
	for ngay in ngay_ghi:
		if thang and (ngay.year, ngay.month) != thang and thang[1] % 2 == hat % 2:
			_khoa_so(r, datetime.date(*thang, 1), du, hat)
		thang = (ngay.year, ngay.month)
		phieu(ngay)
	for ngay in r.sample(ngay_ghi, 12):   # thứ không được tính
		a = t()
		bt(f"HUY-{ngay}-{a}", ngay, (tien(), a, 0), ("511", 0, a), huy=1)
		ghi("Journal Entry", f"CTY-{ngay}-{a}", ngay, ("1111 - KHAC", a, 0), cty=C2)
	bt("JV-DAU-2", datetime.date(2026, 7, 9), ("1122", 7, 0), ("411", 0, 7), mo="Yes")   # số dư ban đầu nhập bổ sung giữa chừng
	for so in r.sample([x[0] for x in frappe.db.sql("SELECT DISTINCT voucher_no FROM `tabGL Entry` WHERE voucher_type = 'Journal Entry' AND company = %s AND is_cancelled = 0 AND is_opening = 'No'", C)], 9):
		ds = frappe.db.sql("SELECT * FROM `tabGL Entry` WHERE voucher_no = %s", so, as_dict=True)   # huỷ khi bật sổ cái bất biến: ghi ngược ở ngày huỷ, cùng số chứng từ
		sau = ds[0].posting_date + datetime.timedelta(days=r.choice([1, 9, 40]))
		bt(so, sau, *[(d.account, flt(d.credit) / M, flt(d.debit) / M, *([d.party_type, d.party] if d.party else [])) for d in ds])
	frappe.db.sql("COMMIT")


def _khoa_so(r, thang: datetime.date, du, hat: int):
	"""Khoá sổ tháng: qua 911, thẳng sang 421, hay Period Closing Voucher, tuỳ hạt giống."""
	het, theo = cuoi_thang(thang), collections.defaultdict(int)
	for tk, no, co in frappe.db.sql("SELECT account, debit, credit FROM `tabGL Entry` WHERE company = %s AND is_cancelled = 0 AND posting_date <= %s", (C, str(het))):
		if TK[KHOA[tk]][5] in LAI_LO:
			theo[KHOA[tk]] += int(no) - int(co)
	theo = {k: v / M for k, v in theo.items() if v}
	if not theo:
		return
	kieu, lai = hat % 4, -sum(theo.values())
	dao = [(k, max(-v, 0), max(v, 0)) for k, v in theo.items()]
	if kieu == 0:
		for k, no, co in dao:
			bt(f"KC-{thang:%y%m}-{k}", het, (k, no, co), ("911", co, no))
		bt(f"KC-{thang:%y%m}-LAI", het, ("911", max(lai, 0), max(-lai, 0)), ("4212", max(-lai, 0), max(lai, 0)))
	elif kieu == 1:
		bt(f"KC-{thang:%y%m}", het, *dao, ("4212", max(-lai, 0), max(lai, 0)))
	elif kieu == 2:
		ghi("Period Closing Voucher", f"PCV-{thang:%y%m}", het, *dao, ("4212", max(-lai, 0), max(lai, 0)))
	else:   # một tờ có cả 911 hai bên
		bt(f"KC-{thang:%y%m}", het, *dao, ("911", max(-lai, 0), max(lai, 0)), ("911", max(lai, 0), max(-lai, 0)), ("4212", max(-lai, 0), max(lai, 0)))

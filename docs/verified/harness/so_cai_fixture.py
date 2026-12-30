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
BANG = ("GL Entry", "Account", "Customer", "Supplier", "Company", "Sales Invoice", "Purchase Invoice", "Journal Entry", "Finance Book", "BC Tet Date", "Employee")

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
	"413": ("413 - Chênh lệch tỷ giá", None, "VON", "Equity", "", "other_equity", "other_equity", "fx"), "627": ("627 - Chi phí sản xuất chung", None, "CHI", "Expense", "", "making", "making", "making"), "154": ("154 - Chi phí sản xuất dở dang", None, "TS", "Asset", "", "stock", "stock", "supplier"),
	"LA": ("Chi phí lặt vặt", None, "CHI", "Expense", "", "unsorted", "unsorted", "other"), "811": ("811 - Chi phí khác", None, "CHI", "Expense", "", "other_cost", "other_cost", "other"),
	"8211": ("8211 - Thuế thu nhập doanh nghiệp", None, "CHI", "Expense", "", "income_tax", "income_tax", "tax"), "911": ("911 - Xác định kết quả kinh doanh", None, "CHI", "Expense", "", "closing", "closing", "other"),
}
TEN = {k: f"{so + ' - ' if so and len(so) < 6 else ''}{ten} - HGC" for k, (ten, so, *_x) in TK.items()}
LA = {k: k for k in TK if TK[k][4] is not None}  # các tài khoản ghi sổ được
SO = {k: {"3331": "33311", "QCU": "1113", "NHC": "", "SRB": "", "TAM": "", "LA": ""}.get(k, k) for k in LA}  # số hiệu hiện ra màn hình
QUY = [k for k in LA if TK[k][4] in ("Cash", "Bank")]   # tài khoản tiền của app Kế toán và màn Phải trả & quỹ
TIEN = QUY + ["113"]                                  # của Dòng tiền: thêm tiền đang chuyển
KHACH = {f"KH-{i}": f"Khách thử {i:02d}" for i in range(1, 9)}
NCC = {f"NCC-{i}": f"Nhà cung cấp thử {i:02d}" for i in range(1, 6)}
NHAN_VIEN = [f"HR-EMP-{i:05d}" for i in range(1, 5)]
HO_TEN = ["Nguyễn Văn Bịa", "Trần Thị Bịa", "Lê Bịa", "Phạm Bịa Bịa"]
RIENG = [f"141{i} - Tạm ứng {ten} - HGC" for i, ten in enumerate(HO_TEN, 1)]   # tạm ứng mở riêng cho từng người (tam_ung_rieng): app phải cộng vào 141
LUONG = ["64211 - Lương khối văn phòng - HGC", "64212 - Thưởng, phụ cấp - HGC"]   # chi phí nhân viên chia nhỏ (luong_chia_nho): app phải cộng vào 6421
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


def luong_chia_nho():
	"""6421 thành tài khoản cha của hai tài khoản con."""
	frappe.db.sql("UPDATE `tabAccount` SET is_group = 1 WHERE name = %s", TEN["6421"])
	for i, ten in enumerate(LUONG):
		insert("Account", name=ten, account_name=ten[:-6], company=C, is_group=0, root_type="Expense", account_type="", parent_account=TEN["6421"], lft=910 + i, rgt=910 + i)


def ghi(loai, so, ngay, *dong, mo="No", huy=0, cty=C, **o):
	"""Một chứng từ, tiền tính bằng triệu đồng. Mỗi dòng muộn hơn dòng trước một giây: chứng từ ghi sau thì creation lớn hơn."""
	for tk, no, co, *ai in dong:
		_giay[0] += 1
		luc = datetime.datetime(2025, 1, 1) + datetime.timedelta(seconds=_giay[0])
		insert("GL Entry", **{"posting_date": str(ngay), "account": TEN.get(tk, tk), "debit": round(no * M), "credit": round(co * M), "voucher_type": loai, "voucher_no": so, "company": cty,
			"party_type": ai[0] if ai else None, "party": ai[1] if ai else None, "is_opening": mo, "is_cancelled": huy, "creation": str(luc), "remarks": CAM, "against": CAM, "owner": CAM, **o})


def bt(so, ngay, *dong, **o):
	ghi("Journal Entry", so, ngay, *dong, **o)


def dao(so, goc, ngay, tay=False):
	"""Bút toán đảo của tờ goc: tờ mới, ghi ngược từng dòng. Lập bằng nút Reverse Journal Entry của ERPNext thì ô reversal_of là số tờ gốc; tay: kế toán tự gõ, ô ấy trống."""
	insert("Journal Entry", name=so, docstatus=1, company=C, reversal_of=None if tay else goc)
	bt(so, ngay, *[(tk, co / M, no / M, *([ben, ai] if ai else [])) for tk, no, co, ben, ai in frappe.db.sql(
		"SELECT account, debit, credit, party_type, party FROM `tabGL Entry` WHERE voucher_type = 'Journal Entry' AND voucher_no = %s AND is_cancelled = 0 ORDER BY creation", goc)])


def huy_to(so, ngay):
	"""Huỷ tờ so khi site bật Immutable Ledger: dòng gốc giữ nguyên, thêm dòng ngược cùng số chứng từ, đề ngày huỷ. ERPNext ghi các dòng này không theo thứ tự nào; ở đây là từ dưới lên."""
	dong = frappe.db.sql("SELECT voucher_type, account, debit, credit, party_type, party FROM `tabGL Entry` WHERE voucher_no = %s AND is_cancelled = 0 ORDER BY creation DESC", so)
	ghi(dong[0][0], so, ngay, *[(tk, co / M, no / M, *([ben, ai] if ai else [])) for _loai, tk, no, co, ben, ai in dong])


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
KHOA = {**{ten: k for k, ten in TEN.items()}, **dict.fromkeys(RIENG, "141"), **dict.fromkeys(LUONG, "6421")}
Dong = collections.namedtuple("Dong", "ngay loai so tk ben ai no co mo luc rieng kieu")   # rieng: tên tài khoản mở riêng cho một người


def cuoi_thang(d: datetime.date) -> datetime.date:
	return (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)


class SoCham:
	def __init__(self, hom_nay=HOM_NAY):
		self.hom_nay = hom_nay
		self.moi = []   # mọi dòng còn hiệu lực, kể cả ghi sau hôm nay
		for r in frappe.db.sql("SELECT * FROM `tabGL Entry`", as_dict=True):
			if r.company == C and not r.is_cancelled:
				self.moi.append(Dong(r.posting_date, r.voucher_type, r.voucher_no, KHOA[r.account], r.party_type or "", r.party or "", int(r.debit), int(r.credit), r.is_opening == "Yes", str(r.creation), r.account if r.account in RIENG else "", r.voucher_subtype))
		self.dong = [d for d in self.moi if d.ngay <= hom_nay]
		self.gop = bool(frappe.db.sql("SELECT 1 FROM `tabGL Entry` WHERE account IN %s LIMIT 1", (LUONG,)))   # 6421 chia làm hai tài khoản con
		self.ket = self._ket_chuyen()
		self.kin = {(d.loai, d.so) for d in self.dong if self.rieng_tu(d)}

	# ── Kết chuyển ──
	def _ket_chuyen(self) -> dict:
		"""{(loại, số, ngày): {tài khoản lãi lỗ: [nợ, có]}} phần là bút toán kết chuyển. Period Closing Voucher thì mọi dòng lãi lỗ. Bút toán thì cắt theo thứ tự ghi, cứ nợ bằng có là xong một việc, gom
		các việc cùng phần (_phan) lại, đọc như tờ gốc (tờ có reversal_of thì nợ là có), rồi xét từng phần (_xet) theo ngày của tờ; cùng ngày thì phần "năm nay" chỉ ghi thêm doanh thu, chi phí xét sau cùng, còn lại
		tờ vào sổ trước xét trước. Tờ huỷ của sổ cái bất biến là nửa sau của tờ, ghi ngược nửa trước ở ngày huỷ: chỉ xét nửa trước, nửa sau lấy ngược lại.
		Phần "giảm trừ" mà phần "năm khác" của cùng tờ cũng ghi vào tài khoản doanh thu ấy ("nợ 511, có 5213; nợ 4211, có 511"): xét chung một lần ở "năm khác"."""
		dao, ra = {r[0] for r in frappe.db.sql("SELECT name FROM `tabJournal Entry` WHERE reversal_of != ''")}, {}
		to, khoa, phan, cu = collections.defaultdict(list), collections.defaultdict(collections.Counter), [], []

		def ghi(loai, so, ngay, gop, tinh=True):
			for tk, (no, co) in gop.items():
				if no or co:
					x = ra.setdefault((loai, so, ngay), {}).setdefault(tk, [0, 0])
					x[0], x[1] = x[0] + no, x[1] + co
				if tinh:
					khoa[ngay][tk] += no - co
		for d in sorted(self.moi, key=lambda d: d.luc):
			if d.loai == "Journal Entry":
				to[d.so].append(d)
			elif d.loai == "Period Closing Voucher" and TK[d.tk][5] in LAI_LO:
				ghi(d.loai, d.so, d.ngay, {d.tk: (d.no, d.co)})
		for so, ds in to.items():
			n, gom = len(ds) // 2, {}
			ngay_huy = ds[n].ngay if sorted((d.tk, d.no, d.co) for d in ds[:n]) == sorted((d.tk, d.co, d.no) for d in ds[n:]) else None
			goc = ds[:n] if ngay_huy else ds
			for viec in self._cat(goc, True):
				theo = gom.setdefault(self._phan({x.tk for x in viec}), {})
				for x in viec:
					y = theo.setdefault(x.tk, [0, 0])
					y[so in dao] += x.no
					y[so not in dao] += x.co
			chung = gom.get("giảm trừ", {}).keys() & gom.get("năm khác", {}).keys()
			if any(TK[tk][5] == "revenue" for tk in chung):
				tru, vao = gom.pop("giảm trừ"), gom["năm khác"]
				gom["năm khác"] = {tk: [sum(x.get(tk, (0, 0))[i] for x in (tru, vao)) for i in (0, 1)] for tk in (*vao, *(tk for tk in tru if tk not in vao))}
			for ten, gop in gom.items():
				if ten:
					them = ten == "năm nay" and not self._la(gop) and self._roi(gop) < 0
					phan.append(((ds[0].ngay, them, ds[0].luc), so, ngay_huy, ten, gop))
		for (goc, *_x), so, ngay_huy, ten, gop in sorted(phan, key=lambda x: x[0]):
			ket = self._xet(ten, gop, cu, [x for ngay, x in khoa.items() if ngay <= goc])
			for ngay, nguoc in ((goc, so in dao), *([(ngay_huy, so not in dao)] if ngay_huy else [])):
				if ket:
					ghi("Journal Entry", so, ngay, {tk: x[::-1] if nguoc else x for tk, x in ket.items()}, ten != "giảm trừ")
		return ra

	@staticmethod
	def _cat(ds: list, khoa_so=False) -> list:
		"""Cắt các dòng của một bút toán ra từng việc: cứ nợ bằng có, tính từ chỗ cắt trước, là xong một việc. Dòng mà chính nó nợ bằng có thì không làm nên một việc: đi với việc sau, không còn việc sau thì với việc trước.
		khoa_so: doanh thu với chi phí cân nhau mà không có tài khoản nào khác thì cũng thế."""
		def cho_tiep(x):
			ben = {TK[d.tk][5] in CO_THU | {"deduction"} for d in x}
			return all(d.no == d.co for d in x) or (khoa_so and len(ben) == 2 and all(TK[d.tk][5] in LAI_LO for d in x))
		chan = [i + 1 for i in range(len(ds)) if sum(d.no - d.co for d in ds[:i + 1]) == 0]   # chỗ cắt được
		ra = []
		for i, j in zip([0, *chan], [*chan, len(ds)]):
			if ds[i:j]:
				cho = ra.pop() if ra and cho_tiep(ra[-1]) else []
				ra.append(cho + ds[i:j])
		if len(ra) > 1 and cho_tiep(ra[-1]):
			ra[-2:] = [ra[-2] + ra[-1]]
		return ra

	@staticmethod
	def _phan(tk: set) -> str:
		"""Một việc ghi vào các tài khoản tk thì thuộc phần nào của việc khoá sổ. "": không phần nào, là số thật."""
		dong, loi_nhuan = {TK[x][5] for x in tk}, {x for x in tk if TK[x][5] == "retained"}
		if "closing" in dong or (loi_nhuan == {"4212"} and dong & LAI_LO):
			return "năm nay"
		if loi_nhuan and dong & LAI_LO:
			return "năm khác"
		return "giảm trừ" if dong == {"revenue", "deduction"} else ""

	@staticmethod
	def _la(gop: dict) -> set:
		return {TK[tk][5] for tk in gop} - LAI_LO - {"closing", "retained"}

	@staticmethod
	def _roi(gop: dict) -> int:
		"""Doanh thu, chi phí rời đi trừ phần ghi thêm."""
		return sum((x[0] - x[1]) * (1 if TK[tk][5] in CO_THU else -1) for tk, x in gop.items() if TK[tk][5] in LAI_LO)

	def _xet(self, ten: str, gop: dict, cu: list, da: list) -> dict:
		"""{tài khoản lãi lỗ: [nợ, có]} kết chuyển trong phần gop {tài khoản: [nợ, có]} của một bút toán, đọc như tờ gốc. cu: [(số chênh, phần)] đã xét; da: đã kết chuyển mỗi ngày trước đó.
		a) năm nay (911, hay thẳng 4212): cả hai cột. Chỉ ghi thêm, hay phải đọc ngược, mà trước đó chưa có tờ khoá sổ nào: không phải kết chuyển;
		b) năm khác (421 khác): như a, trừ khi tờ lập đầu tiên trong các tờ cùng những số ấy (xuôi hay ngược) chỉ thêm doanh thu, chi phí, mà nó cũng không lật lại đúng số đã kết chuyển của một ngày nào;
		c) có thêm tài khoản khác: chỉ cột bớt doanh thu (nợ), bớt chi phí (có), theo cách đọc _cach_doc của tờ đầu tiên có đúng những số ấy (tờ này ghi ngược tờ ấy thì cách đọc cũng lật),
		   trừ chi phí sản xuất đem vào giá thành (có 627 và có hàng tồn kho);
		d) giảm trừ: 521 ghi có với 511 thì cả hai cột; 521 ghi nợ thì chỉ khi trước đó có tờ loại này đúng những số ấy."""
		chenh, la = {tk: x[0] - x[1] for tk, x in gop.items()}, self._la(gop)
		lai, nguoc, ca_hai = {tk: v for tk, v in chenh.items() if TK[tk][5] in LAI_LO}, False, set(gop)
		truoc = next((x for x in cu if x[0] in (chenh, {tk: -v for tk, v in chenh.items()})), None)
		if ten == "giảm trừ":
			if any(x[1] for tk, x in gop.items() if TK[tk][5] == "deduction"):
				cu.append((chenh, gop))
			elif truoc is None:
				return {}
		elif truoc is None:
			truoc = chenh, gop
			cu.append(truoc)
		if la:
			cach = self._cach_doc(truoc[1])
			if not cach:
				return {}
			nguoc, ca_hai = cach[0] == (truoc[0] == chenh), cach[1]
		if ten == "năm khác":
			bot = {(v > 0) == (TK[tk][5] in CO_THU) for tk, v in truoc[0].items() if v and TK[tk][5] in LAI_LO}
			if bot == {False} and not any(all(x[tk] == -v for tk, v in lai.items() if v) for x in da):
				return {}
		elif ten == "năm nay" and not da and (nguoc if la else self._roi(gop) < 0):
			return {}
		ra = {}
		for tk in lai:
			no, co = gop[tk]
			if tk not in ca_hai:
				if TK[tk][5] == "making" and "stock" in la:
					continue
				no, co = (no, 0) if (TK[tk][5] in CO_THU) != nguoc else (0, co)
			ra[tk] = [no, co]
		return ra

	@staticmethod
	def _cach_doc(gop: dict):
		"""Phần có 911, 421 và tài khoản khác, gop {tài khoản: [nợ, có]} đã đọc như tờ gốc: (có phải đọc ngược không, các tài khoản lấy cả hai bên) hay None = không có gì là kết chuyển.
		Thử lần lượt: đọc xuôi; đọc ngược; đọc xuôi mà kể cả các tài khoản chỉ có số ở bên thêm; đọc ngược như thế. Cách đầu tiên mà tiền rời doanh thu, chi phí khớp với 911 và 421 (cả hai bên của 421,
		hay một bên của nó) là đúng, miễn là có doanh thu, chi phí rời đi. Không cách nào khớp: đọc xuôi nếu có 911, hay bên kia của 421 đủ tiền cho phần ấy, hay số lệch nhỏ hơn cả doanh thu rời đi lẫn chi phí rời đi."""
		cac = {TK[tk][5] for tk in gop}
		lai_lo = {tk: TK[tk][5] in CO_THU for tk in gop if TK[tk][5] in LAI_LO - ({"making"} if "stock" in cac else set())}

		def thu(lat, them):
			doc = {tk: x[::-1] if lat else x for tk, x in gop.items()}
			mot_ben = {tk for tk, thu_ in lai_lo.items() if not doc[tk][0 if thu_ else 1]} if them else set()
			phan = {tk: doc[tk][0] - doc[tk][1] if tk in mot_ben else doc[tk][0] if thu_ else -doc[tk][1] for tk, thu_ in lai_lo.items()}
			roi = sum(phan.values()) + sum(x[0] - x[1] for tk, x in doc.items() if TK[tk][5] == "closing")
			no, co = (sum(x[i] for tk, x in doc.items() if TK[tk][5] == "retained") for i in (0, 1))
			return roi, no, co, mot_ben, phan, min(abs(roi - x) for x in (co - no, *([-no] if no else []), *([co] if co else [])))
		for them in (False, True):
			for lat in (False, True):
				_roi, _no, _co, mot_ben, phan, lech = thu(lat, them)
				if any(phan.values()) and not lech:
					return lat, mot_ben
		roi, no, co, _x, phan, lech = thu(False, False)
		doanh_thu, chi_phi = (sum(abs(v) for tk, v in phan.items() if lai_lo[tk] == thu_) for thu_ in (True, False))
		return (False, set()) if "closing" in cac or (co if roi > 0 else no) >= abs(roi) or lech < min(doanh_thu, chi_phi) else None

	# ── Bảng cân đối ──
	def can_doi(self, dong: list) -> dict:
		"""{(dòng, tài khoản hoặc "" = lãi lỗ chưa kết chuyển): số tiền theo chiều của dòng} của các dòng sổ cái dong."""
		ra, co_trong = collections.defaultdict(int), {d.rieng or d.tk for d in dong if not d.ben}
		nguoi = collections.defaultdict(lambda: collections.defaultdict(int))
		for d in dong:
			no_, co_ = TK[d.tk][5:7]
			if no_ in LAI_LO:
				ra[("retained", "")] += d.co - d.no
			elif no_ == "closing":
				ra[("retained", d.tk)] += d.co - d.no
			elif no_ == co_:
				ra[(no_, d.tk)] += d.no - d.co if no_ in TAI_SAN else d.co - d.no
			elif d.ben and (d.tk in ("131", "1312", "331") or (d.rieng or d.tk) not in co_trong):
				if (d.tk in ("131", "1312") and d.ben != "Customer") or (d.tk == "331" and d.ben != "Supplier"):
					no_, co_ = "other_receivable", "other_payable"
				nguoi[(no_, co_, d.ben, d.ai)][d.tk] += d.no - d.co
			else:   # tài khoản mở riêng cho một người mà có dòng không ghi tên: cả tài khoản ấy là một người
				nguoi[(no_, co_, "", d.rieng or d.tk)][d.tk] += d.no - d.co
		for (no_, co_, _b, _a), theo in nguoi.items():
			for tk, v in theo.items():
				ra[(no_, tk) if sum(theo.values()) > 0 else (co_, tk)] += v if sum(theo.values()) > 0 else -v
		return {k: v for k, v in ra.items() if v}

	def den(self, ngay) -> list:
		return [d for d in self.dong if d.ngay <= ngay]

	def truoc_ky(self, tu, den) -> tuple:
		"""(các dòng làm nên cột để so của bảng cân đối: ghi trước kỳ, None). Sổ mới bắt đầu trong kỳ, tức là số dư ban đầu ghi trong kỳ hơn mười lần mọi phát sinh thật trước đó: thêm cả số dư ban đầu ấy, và
		tháng nhập nhiều nhất."""
		truoc, trong, theo = [d for d in self.dong if d.ngay < tu], [d for d in self.dong if d.mo and tu <= d.ngay <= den], collections.defaultdict(int)
		if sum(d.no for d in trong) <= 10 * sum(d.no for d in truoc if not d.mo):
			return truoc, None
		for d in truoc + trong:
			if d.mo:
				theo[f"{d.ngay:%Y-%m}"] += d.no
		return truoc + trong, min(theo, key=lambda k: (-theo[k], k))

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

	def _da_khoa(self) -> collections.Counter:
		"""{(năm, tháng): doanh thu thuần cộng chi phí đã kết chuyển}, đọc các tờ theo thứ tự vào sổ. Bỏ các tờ đã huỷ kiểu sổ cái bất biến (cùng số chứng từ mà hai ngày). Tờ ngược từng tài khoản, đúng số với một tờ trước nó thì cả hai như
		chưa từng có (nhiều tờ thế thì tờ vào sổ sau cùng). Còn lại: tờ đề từ ngày 11 của tháng đến ngày 10 tháng sau là khoá tháng ấy; tờ gỡ thì trừ vào tháng gần nhất đang khoá đúng ngần ấy, rồi mới tới tháng gần nhất khoá được hơn ngần
		ấy, không có tháng nào thì như tờ khoá."""
		vao_so, cac = {}, []   # cac: [(năm, tháng), {tài khoản: nợ − có}, số] của các tờ còn lại
		for d in self.moi:
			k = (d.loai, d.so, d.ngay)
			vao_so[k] = min(d.luc, vao_so.get(k, d.luc))
		den_nay = [k for k in self.ket if k[2] <= self.hom_nay]
		for k in sorted((k for k in den_nay if sum(x[:2] == k[:2] for x in den_nay) == 1), key=vao_so.get):
			theo, truoc, thang = {tk: no - co for tk, (no, co) in self.ket[k].items()}, k[2] - datetime.timedelta(days=10), collections.Counter()
			so = sum(v * (1 if TK[tk][5] in CO_THU or TK[tk][5] == "deduction" else -1) for tk, v in theo.items())
			goc = [x for x in cac if x[1] == {tk: -v for tk, v in theo.items()}]
			if goc:
				cac.remove(goc[-1])
				continue
			for t, _theo, v in cac:
				thang[t] += v
			du = {t: v for t, v in thang.items() if so < 0 and v >= -so}
			cac.append([max([t for t, v in du.items() if v == -so] or du, default=(truoc.year, truoc.month)), theo, so])
		return collections.Counter({t: sum(x[2] for x in cac if x[0] == t) for t in {x[0] for x in cac}})

	def khoa_so(self, ngay) -> str | None:
		"""Tháng của ngày ấy đã khoá sổ chưa, tức là kết chuyển quá nửa doanh thu, chi phí thật của tháng. Chưa mà trong ba tháng trước có hai tháng đã khoá: "open"."""
		xong, dau, da = [], ngay.replace(day=1), self._da_khoa()
		for _i in range(4):
			that = sum(v * (1 if TK[tk][5] in CO_THU or TK[tk][5] == "deduction" else -1) for tk, v in self.lai_lo(dau, cuoi_thang(dau)).items())
			sang = da[(dau.year, dau.month)]
			xong.append(sang > 1 and 2 * sang > that)
			dau = (dau - datetime.timedelta(days=1)).replace(day=1)
		return "closed" if xong[0] else "open" if sum(xong[1:]) > 1 else None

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
		"""Dòng ghi cho nhân viên: tạm ứng thì kể cả khi không ghi tên ai."""
		return d.ben == "Employee" or d.tk in ("141", "334", "6421")

	def so_chi_tiet(self, tk: str, tu, den) -> list:
		"""[(ngày, số chứng từ hoặc None, nợ, có)] cũ trước; None: cộng mọi chứng từ có dòng của nhân viên trong ngày, đứng trước các dòng khác của ngày đó.
		Tài khoản tiền: vào, ra của phiếu ở tài khoản ấy theo cách chia của tien()."""
		to, thu_chi = collections.defaultdict(list), self.tien(tu, den) if tk in TIEN else {}
		for d in self.dong:
			to[(d.loai, d.so, d.ngay)].append(d)
		lan = collections.Counter((ngay.year, ngay.month) for (_l, _s, ngay), theo in self.ket.items() if "6421" in theo)   # tháng nào khoá 6421 mấy lần
		ra, kin = [], collections.defaultdict(lambda: [0, 0])
		for (loai, so, ngay), ds in to.items():
			cua = [d for d in ds if d.tk == tk and not d.mo]
			if not cua or not tu <= ngay <= den:
				continue
			no, co = sum(d.no for d in cua), sum(d.co for d in cua)
			tru = self.ket.get((loai, so, ngay), {}).get(tk, [0, 0])
			no, co = no - tru[0], co - tru[1]
			if tk in TIEN:
				no, co = (sum(v for x, v in thu_chi[(loai, so, ngay)]["dong"].items() if x[:2] == (tk, i)) for i in (0, 1))
			if loai == "Journal Entry":   # tờ gồm mấy việc: chỉ xem những việc có ghi vào tài khoản này
				ds = [d for viec in self._cat(sorted(ds, key=lambda d: d.luc)) if any(d.tk == tk for d in viec) for d in viec]
			khoa_so = (loai, so, ngay) in self.ket and all(TK[d.tk][5] in LAI_LO | {"closing", "retained"} and not d.ben for d in ds)
			phan, luong = self.ket.get((loai, so, ngay), {}), [d.no - d.co for d in ds if d.tk == "6421"]
			if luong and sum(luong) != sum(x * y for x, y in zip(phan.get("6421", (0, 0)), (1, -1))):   # có khoản lương thật gõ chung tờ
				khoa_so = False
			if self.gop and "6421" in phan and (len(phan) == 1 or lan[(ngay.year, ngay.month)] > 1):   # có khi chỉ là lương của một người
				khoa_so = False
			if (loai, so) in self.kin and not (khoa_so and TK[tk][5] in ("closing", "retained")):
				kin[ngay][0] += no
				kin[ngay][1] += co
			elif no or co:
				ra.append((ngay, 1, min(d.luc for d in cua), so, no, co))
		ra += [(ngay, 0, "", None, *x) for ngay, x in kin.items() if x[0] or x[1]]
		return [(x[0], x[3], x[4], x[5]) for x in sorted(ra, key=lambda x: x[:3])]

	# ── Tiền ──
	def tien(self, tu, den) -> dict:
		"""{(loại, số, ngày): {"dong": {(tài khoản tiền, 0 vào | 1 ra, khoản, tài khoản đối ứng, khách hay nhà cung cấp): số tiền}, "kin": bool}}: số là phân số, không làm tròn."""
		to = collections.defaultdict(list)
		for d in self.dong:
			if tu <= d.ngay <= den and not d.mo:
				to[(d.loai, d.so, d.ngay)].append(d)
		return {k: {"dong": self._chia(k[0], sorted(ds, key=lambda d: d.luc)), "kin": any(self.rieng_tu(d) for d in ds)} for k, ds in to.items() if any(d.tk in TIEN for d in ds)}

	def _chia(self, loai: str, ds: list) -> dict:
		"""Một tờ: bút toán thì từng dòng theo thứ tự gõ, các loại khác thì số chênh của từng tài khoản, đối tượng."""
		gop = collections.defaultdict(Fraction)
		for d in ds:
			gop[(d.tk, d.ben, d.ai) if d.tk not in TIEN else (d.tk, "", "")] += d.no - d.co
		tien, ung = [{k: v for k, v in gop.items() if (k[0] in TIEN) == la} for la in (True, False)]
		if not any(gop.values()):
			return {}   # ghi vào rồi ghi ra hết
		if ds[0].kieu == "Exchange Rate Revaluation":   # đánh giá lại số dư ngoại tệ: mỗi tài khoản tiền tăng hay giảm đúng phần chênh
			ve = max(ung, key=lambda k: (TK[k[0]][7] in ("fx", "finance"), abs(ung[k])))
			return {(tk, int(v < 0), "fx", ve[0], ""): abs(v) for (tk, *_x), v in tien.items() if v}
		if loai == "Journal Entry":
			return self._cong(self._viec(x, None) for x in self._kem_thue([[[(d.tk, d.ben, d.ai), Fraction(v)] for d in viec for v in (d.no, -d.co) if v] for viec in self._cat(ds)]))
		kho = [k for k in ung if TK[k[0]][5] in ("stock", "cost")]
		if not sum(ung[k] for k in kho):   # hoá đơn kiêm xuất kho
			ung = {k: v for k, v in ung.items() if k not in kho}
		if ung and loai in ("Sales Invoice", "Purchase Invoice"):   # trả tiền ngay trên hoá đơn: cả tờ là của người ghi trên hoá đơn
			ung = {next((k for k in ung if k[2]), max(ung, key=lambda k: abs(ung[k]))): sum(ung.values())}
			return self._viec([*tien.items(), *ung.items()], "customer" if loai == "Sales Invoice" else "supplier")
		return self._viec(self._kem_thue([[[k, v] for k, v in (*tien.items(), *ung.items())]])[0], None)

	@staticmethod
	def _cong(cac) -> dict:
		ra = collections.defaultdict(Fraction)
		for x in cac:
			for k, v in x.items():
				ra[k] += v
		return ra

	def _kem_thue(self, cac_viec: list) -> list:
		"""Thuế GTGT cộng vào món tính ra nó, xếp hạng mọi cách ghép rồi lấy cách đứng đầu: (0) món trong cùng một việc (_cat) hơn món ở việc khác của tờ;
		(1) đúng 10%, 8% hay 5% và món ấy chưa có thuế nào, hơn là chỉ đủ lớn (thuế không quá 11%); (2) hàng, chi phí không ghi đối tượng rồi nợ nhà cung cấp cho thuế đầu vào; doanh thu, hàng trả lại, món khác thu được (khi ghi nợ: chỉ thu nhập khác trả lại), rồi nợ của khách cho thuế đầu ra; (3) một món
		hơn mấy món gần nhất cộng lại; (4) đứng trước hơn đứng sau, gần hơn xa. Mọi dòng thuế được xét một hạng rồi mới có dòng nào xuống hạng sau.
		Món ở việc khác thì chỉ khi cả hai việc đều dính tiền; mà nộp thuế, được hoàn thuế (1331 ghi có, 3331 ghi nợ) thì chỉ nhận khi đúng thuế suất. Nhận rồi thì hai việc ấy là một."""
		dong, viec = [d for x in cac_viec for d in x], [n for n, x in enumerate(cac_viec) for _d in x]
		la_thue, tinh, con = [k[0] in ("1331", "3331") for k, _v in dong], [Fraction(0)] * len(dong), [i for i, (k, v) in enumerate(dong) if k[0] in ("1331", "3331") and v]
		chi = {"supplier", "selling", "admin", "making", "asset", "prepaid", "finance", "other"}
		for pham_vi, hang in (("cùng việc", "đúng thuế suất"), ("cùng việc", "đủ lớn"), ("cả tờ", "đúng thuế suất"), ("cả tờ", "đủ lớn")):
			for i in list(con):
				(tk, *_x), thue = dong[i]
				duoc = {viec[i]} if pham_vi == "cùng việc" else {viec[j] for j, (k, _v) in enumerate(dong) if k[0] in TIEN}   # món phải ở các việc này, thuế cũng thế
				if viec[i] not in duoc or ((pham_vi, hang) == ("cả tờ", "đủ lớn") and (tk == "1331") != (thue > 0)):
					continue
				gan = [j for j in (*range(i - 1, -1, -1), *range(i + 1, len(dong))) if dong[j][1] * thue > 0 and not la_thue[j] and viec[j] in duoc]
				loai = {j: TK[dong[j][0][0]] for j in gan}
				la_thu = {j: loai[j][5] in CO_THU for j in gan}
				nhom = {"mua": [j for j in gan if loai[j][7] in chi and not dong[j][0][1] and (not la_thu[j] if tk == "1331" else thue < 0 or la_thu[j])], "nợ mua": [j for j in gan if loai[j][7] == "supplier"],
					"bán": [j for j in gan if loai[j][5] in ("revenue", "deduction")], "nợ bán": [j for j in gan if loai[j][7] == "customer"]}
				for ten in ["mua", "nợ mua"] if tk == "1331" else ["bán", "mua", "nợ bán"]:
					cach = [[j] for j in nhom[ten]] + [nhom[ten][:n] for n in range(2, len(nhom[ten]) + 1)]
					for ds in cach:
						gia, da = sum(dong[j][1] for j in ds), sum(tinh[j] for j in ds)
						if (not da and min(abs(gia * r / 100 - thue) for r in (10, 8, 5)) < 5) if hang == "đúng thuế suất" else (thue + da) / gia <= Fraction(11, 100):
							for j in ds:
								tinh[j] += thue * dong[j][1] / gia
							con.remove(i)
							cu = [viec[j] for j in (i, *ds)]
							viec = [viec[i] if n in cu else n for n in viec]
							break
					if i not in con:
						break
		xong = {i for i in range(len(dong)) if la_thue[i]} - set(con)
		return [[[k, v + tinh[j]] for j, (k, v) in enumerate(dong) if viec[j] == n and j not in xong] for n in sorted(set(viec))]

	def _viec(self, dong: list, khoan) -> dict:
		"""{(tài khoản tiền, 0 vào | 1 ra, khoản, tài khoản đối ứng, khách hay nhà cung cấp): số tiền} của một việc: các dòng [(tài khoản, loại đối tượng, đối tượng), nợ − có]."""
		tien, ung = ({}, {}), ({}, {})   # [vào, ra]: tiền theo tài khoản; dòng ghi có là nguồn của tiền vào, dòng ghi nợ là chỗ tiền ra đi tới
		for k, v in dong:
			cot = tien[v < 0] if k[0] in TIEN else ung[v > 0]
			if v:
				cot[k[0] if k[0] in TIEN else k] = cot.get(k[0] if k[0] in TIEN else k, 0) + abs(v)
		ra = collections.defaultdict(Fraction)
		cong = lambda x: sum(x.values())  # noqa: E731

		def bang_nhau(a, b, toi_da=None):
			"""Các đôi cùng số, hai khoá khác nhau, mà số ấy chỉ có một cách ghép, cộng lại không quá toi_da; lấy ra khỏi hai bên."""
			doi = []
			for x, so in list(a.items()):
				ben_a, ben_b = [k for k, v in a.items() if round(v, 2) == round(so, 2)], [k for k, v in b.items() if round(v, 2) == round(so, 2)]
				cach = [(p, q) for p in ben_a for q in ben_b if p != q]
				if so and len(cach) == 1 and cach[0][0] == x and (toi_da is None or so <= toi_da - sum(d[2] for d in doi)):
					doi.append((*cach[0], so))
			for x, y, _so in doi:
				a[x] = b[y] = 0
			return doi

		def chuyen_duoc():   # nhiều nhất bao nhiêu tiền đi được từ một tài khoản sang tài khoản KHÁC
			het = cong(tien[0]) + cong(tien[1])
			return het - max([cong(tien[0]), cong(tien[1])] + [tien[0].get(tk, 0) + tien[1].get(tk, 0) for tk in {*tien[0], *tien[1]}])

		def ghi_khoan(tk, i, k, so):
			ra[(tk, i, khoan or self._ten(k, i == 0), k[0], k[2] if k[1] in ("Customer", "Supplier") else "")] += so

		chi = {"stock", "fixed", "building", "property", "prepaid", "cost", "selling", "admin", "making", "fin_cost", "other_cost", "unsorted", "income_tax"}
		bang = [(chi, {"payable", "unbilled", "wages", "accrued", "tax", "prepaid", "fixed", "stock"}, True), ({"receivable"}, {"revenue", "deduction", "other_income", "fin_income"}, True), ({"tax"}, {"vat"}, True),
			({"wages"}, {"other_payable", "tax"}, False), (chi, {"other_payable", "loan", "receivable"}, False)]
		dong_cua = lambda k: {TK[k[0]][5], TK[k[0]][6]}  # noqa: E731
		co = lambda i, nhom: any(dong_cua(k) & nhom for k in ung[i])  # noqa: E731
		if (co(0, {"wages"}) and co(1, chi)) or (co(1, {"wages"}) and co(0, {"cost", "selling", "admin", "making"})):   # có ghi nhận lương, hay đảo lại nó: bảo hiểm, thuế phải nộp trừ vào chi phí trước, vào lương sau
			bang.append(bang.pop(3))
		cap = [([k for k in ung[1] if dong_cua(k) & x], [k for k in ung[0] if dong_cua(k) & y], bo_han) for a, b, bo_han in bang for x, y in ((a, b), (b, a))]
		chuyen_truoc, tu_can, da_xet = [], 0, set()   # tu_can: những việc không dính tiền mà hai bên vừa bằng nhau (mua chịu, bán chịu, ghi nhận lương…)
		for no, nguon, bo_han in cap:
			no, nguon = ([k for k in ks if (i, k) not in da_xet] for i, ks in ((1, no), (0, nguon)))
			if bo_han and sum(ung[1][k] for k in no) == sum(ung[0][k] for k in nguon) > 0:
				tu_can += sum(ung[1][k] for k in no)
				da_xet |= {(1, k) for k in no} | {(0, k) for k in nguon}
		vao_ra = sum(d[2] for d in bang_nhau(dict(tien[0]), dict(tien[1]))) if any(ung[0].values()) and any(ung[1].values()) else 0
		if vao_ra and 0 < tu_can == vao_ra + min(cong(ung[i]) - cong(tien[i]) for i in (0, 1)):   # vào chỗ này bằng ra chỗ kia, mà coi là chuyển thì các dòng dôi ra đúng là những việc ấy: là chuyển, trước khi xét tiền với các dòng
			chuyen_truoc = bang_nhau(tien[0], tien[1])
		for i in (0, 1):
			for tk, k, so in bang_nhau(tien[i], ung[i]):
				ghi_khoan(tk, i, k, so)
		thua = min(cong(ung[i]) - cong(tien[i]) for i in (0, 1))   # phần chắc chắn không dính tiền; âm: phần chuyển nội bộ
		bang_vao_ra = bang_nhau(dict(tien[0]), dict(tien[1])) if thua else []   # tiền vào chỗ này bằng tiền ra chỗ kia: là chuyển, nếu phần các dòng dôi ra khi ấy bù trừ được với nhau
		doi_ra = thua + sum(d[2] for d in bang_vao_ra)
		bu_duoc = [sum(v for k, v in ung[i].items() if any(k in x[1 - i] and any(ung[1 - i][z] for z in x[i]) for x in cap)) for i in (0, 1)]
		if bang_vao_ra and 0 <= doi_ra <= min(bu_duoc):
			thua, chuyen_truoc = doi_ra, chuyen_truoc + bang_nhau(tien[0], tien[1])
		cap.append((*([k for k in ung[i] if dong_cua(k) & {"receivable", "payable"}] for i in (1, 0)), False))   # đối trừ công nợ: chỉ bớt phần dôi ra, không dùng để đoán là chuyển tiền
		cap += [([k], [k], False) for k in ung[1] if k in ung[0]]
		for luot in (0, 1):
			for no, co, bo_han in cap:
				a, b = {k: ung[1][k] for k in no}, {k: ung[0][k] for k in co}
				toi_da = thua + (chuyen_duoc() if bo_han else 0)
				if luot == 0:
					bo = sum(d[2] for d in bang_nhau(a, b, toi_da))
				else:
					bo = min(cong(a), cong(b))
					if cong(a) != cong(b) or bo > toi_da:
						bo = max(min(bo, thua), 0)
					if bo:
						a, b = ({k: v * (1 - bo / cong(x)) for k, v in x.items()} for x in (a, b))
				ung[1].update(a)
				ung[0].update(b)
				thua -= bo
		chuyen = max(-thua, 0)
		doi = chuyen_truoc + bang_nhau(tien[0], tien[1], chuyen)
		chuyen -= sum(d[2] for d in doi[len(chuyen_truoc):])
		bo = max(chuyen - chuyen_duoc(), 0)   # vào rồi ra cùng một tài khoản, vì mọi tài khoản khác cộng lại cũng không đủ để chuyển với nó
		if bo:
			tk = max({*tien[0], *tien[1]}, key=lambda k: tien[0].get(k, 0) + tien[1].get(k, 0))
			tien[0][tk], tien[1][tk], chuyen = tien[0][tk] - bo, tien[1][tk] - bo, chuyen - bo
		while chuyen:   # số lớn nhất trước, miễn là phần còn lại vẫn có chỗ chuyển
			tot = (0, None, None)
			for den in tien[0]:
				for tu in tien[1]:
					nac = {chuyen, tien[0][den], tien[1][tu]} | {cong(tien[0]) + cong(tien[1]) - chuyen - tien[0].get(k, 0) - tien[1].get(k, 0) for k in {*tien[0], *tien[1]} - {den, tu}}
					x = min(nac)
					if den != tu and x > tot[0]:
						tot = (x, den, tu)
			x, den, tu = tot
			doi.append((den, tu, x))
			tien[0][den], tien[1][tu], chuyen = tien[0][den] - x, tien[1][tu] - x, chuyen - x
		for den, tu, x in doi:
			ra[(den, 0, "transfer", tu, "")] += x
			ra[(tu, 1, "transfer", den, "")] += x
		for i in (0, 1):
			for tk, x in tien[i].items():
				for k, y in ung[i].items() if any(ung[i].values()) else ():
					if x * y:
						ghi_khoan(tk, i, k, x * y / cong(ung[i]))
				if x and not any(ung[i].values()):
					ra[(tk, i, "other", "", "")] += x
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
	if hat % 3 == 0:
		luong_chia_nho()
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
	if r.random() < .5:   # bắt đầu dùng sổ giữa năm: đưa số luỹ kế của doanh thu, chi phí vào
		luy_ke, lai = [("632", t(), 0), ("6427", t(), 0), ("511", 0, t(100, 400))], lambda ds: sum(d[2] - d[1] for d in ds)
		bt("LUY-KE", dau, *luy_ke, (r.choice(["4212", "4211", "911", "TAM"]), max(lai(luy_ke), 0), max(-lai(luy_ke), 0)))

	def mot_viec():
		a, thue, x, y, k, s = t(), r.choice([.05, .08, .1]), tien(), tien(), kh(r.randint(1, 8)), nc(r.randint(1, 5))
		viec = r.choice([[(x, a, 0), ("131", 0, a, *k)], [(x, a * .95, 0), ("6411", a - a * .95, 0), ("131", 0, a, *k)], [(x, a * (1 + thue), 0), ("511", 0, a), ("3331", 0, a * thue)],
			[("331", a, 0, *s), (x, 0, a)], [("6427", a, 0), ("1331", a * thue, 0), (x, 0, a * (1 + thue))], [("6427", a, 0), (x, 0, a), ("1331", a * thue, 0), (x, 0, a * thue)], [("3331", a, 0), (x, 0, a)],
			[("6411", a, 0), ("811", a * 2, 0), ("1331", a * 3 * thue, 0), (x, 0, a * 3 * (1 + thue))], [("334", a, 0), ("3383", 0, a * .1), ("3334", 0, a * .02), (x, 0, a * .88)], [(x, a, 0), ("341", 0, a)],
			[("341", a, 0), ("635", a * .05, 0), (x, 0, a * 1.05)], [(x, a, 0), (y, 0, a)], [(x, a, 0), (y, 0, a)], [("5213", a, 0), ("3331", a * thue, 0), (x, 0, a * (1 + thue))], [(x, a * 1.1, 0), ("711", 0, a), ("3331", 0, a * .1)],
			[("6427", a, 0), ("1331", a * thue, 0), ("331", 0, a * (1 + thue), *s)], [("5211", a, 0), ("3331", a * .1, 0), ("131", 0, a * 1.1, *k)], [("632", a, 0), ("156", 0, a)], [("3331", a, 0), ("1331", 0, a)],
			[("6427", a, 0), ("242", 0, a)], [("6411", a, 0), ("1331", a * thue, 0), ("131", 0, a * (1 + thue), *k)], [("331", a, 0, *s), ("131", 0, a, *k)], [("1388", a, 0), (x, 0, a)]])
		return viec if r.random() > .12 else [(d[0], d[2], d[1], *d[3:]) for d in viec]   # có khi là việc ấy ghi ngược lại

	def phieu(ngay):
		nonlocal i
		i += 1
		a, b, k, s, e = t(), t(), kh(r.randint(1, 8)), nc(r.randint(1, 5)), nv(r.randint(1, 4))
		x, y = tien(), tien()
		no = r.choice(["131", "131", "1312"])
		dang = r.randint(1, 42)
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
			bt(f"JV-{i}", ngay, *([(LUONG[0], a, 0), (LUONG[1], b, 0), ("334", 0, a + b)] if hat % 3 == 0 else [("6421", a, 0), ("334", 0, a)]))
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
			bt(f"JV-{i}", ngay, *r.choice([[("6427", a, 0), ("4211", 0, a)], [("4211", a, 0), ("6427", 0, a)], [("511", a, 0), ("4211", 0, a)],
				[("632", a, 0), ("4212", 0, a)], [("4212", a, 0), ("515", 0, a)]]))
		elif dang == 28:
			bt(f"JV-{i}", ngay, *r.choice([[("511", a, 0), ("5211", 0, a)], [("5211", a, 0), ("511", 0, a)], [("5211", a, 0), ("3331", a * .1, 0), ("131", 0, a * 1.1, *k)]]))
		elif dang == 29:   # tờ vừa kết chuyển vừa có tài khoản khác; tờ ghi nợ và có trên cùng một tài khoản
			bt(f"JV-{i}", ngay, *r.choice([[("911", a, 0), ("6411", 0, a * .7), ("156", 0, a - a * .7)], [("511", a, 0), ("6411", b, 0), ("911", 0, a), ("331", 0, b, *s)],
				[(x, a, 0), (x, 0, a), ("6427", b, 0), ("6427", 0, b)], [("1121", a, 0), ("1121", 0, b), ("131", 0, a, *k), ("6411", b, 0)]]))
		elif dang == 31:   # trả nhà cung cấp, giữ lại thuế; khách đưa thừa, thối lại
			ghi("Payment Entry", f"PC-{i}", ngay, ("331", a, 0, *s), (x, 0, a), (x, a * .05, 0), ("3334", 0, a * .05)) if r.random() < .5 else ghi("Sales Invoice", f"HD-{i}", ngay, (x, a + b, 0), (x, 0, b), ("511", 0, a))
		elif dang == 32:   # đánh giá lại số dư ngoại tệ: ghi có cả số cũ, ghi nợ cả số mới
			ngoai, m = [(x, a), *((z, t()) for z in r.sample(TIEN, 2) if z != x)], [t(), t(), t()]
			if r.random() < .5:
				bt(f"JV-{i}", ngay, (x, a + b, 0), (x, 0, a), (r.choice(["515", "3388", "413"]), 0, b))
			else:   # tờ của ERPNext: mấy tài khoản một lúc, có khi cả nợ của khách
				ds = [y for (z, cu), them in zip(ngoai, m) for y in ((z, max(0, cu + them * r.choice([1, -1]) / 100), 0), (z, 0, cu))] + ([("131", b, 0, *k), ("131", 0, a, *k)] if r.random() < .4 else [])
				chenh = sum(y[1] - y[2] for y in ds)
				bt(f"JV-{i}", ngay, *ds, (r.choice(["413", "515" if chenh > 0 else "635"]), max(0, -chenh), max(0, chenh)), voucher_subtype="Exchange Rate Revaluation")
		elif dang == 33:   # thu mấy khách, nộp ngay một phần vào ngân hàng; có khi trùng số
			nop = r.choice([a, b])
			bt(f"JV-{i}", ngay, ("1111", a + b, 0), ("131", 0, a, *k), ("131", 0, b, *kh(r.randint(1, 8))), ("1121", nop, 0), (r.choice(["113", "1111"]), 0, nop), *([("811", 1, 0), ("711", 0, 1)] if r.random() < .3 else []))
		elif dang == 34:   # thuế đi với khoản nào: khoản nhỏ không sinh ra được số thuế ấy
			bt(f"JV-{i}", ngay, *r.choice([[("3331", a, 0), ("635", .02, 0), (x, 0, a + .02)], [("3331", a, 0), ("331", b, 0, *s), (x, 0, a + b)], [("1331", a * .1, 0), ("331", a, 0, *s), ("635", .02, 0), (x, 0, a * 1.1 + .02)],
				[(x, a * 1.08 + .1, 0), ("511", 0, a), ("3331", 0, a * .08), ("711", 0, .1)], [("5213", a, 0), ("3331", a * .08, 0), ("6427", .1, 0), (x, 0, a * 1.08 + .1)], [("3331", a, 0), ("3334", b, 0), (x, 0, a + b)]]))
		elif dang == 35:   # chi phí sản xuất; vào giá thành, có khi chung một tờ với kết chuyển
			bt(f"JV-{i}", ngay, *r.choice([[("627", a, 0), (x, 0, a)], [("627", a, 0), ("331", 0, a, *s)], [("154", a, 0), ("627", 0, a)], [("154", a, 0), ("627", 0, a), ("511", b, 0), ("911", 0, b)]]))
		elif dang == 36:   # ba tài khoản tiền, vừa thu vừa chi vừa chuyển
			bt(f"JV-{i}", ngay, *([("1121", a, 0), ("1122", 0, b), ("NHC", b, 0), ("1111", 0, a), (x, 3, 0), ("711", 0, 3), ("6427", 2, 0), (y, 0, 2)] if r.random() < .7 else
				[("1111", 3, 0), ("1121", a + b, 0), ("1111", 0, b), ("1121", 0, a + 3)]))   # hai tài khoản đều vừa vào vừa ra
		elif dang >= 37:   # hai, ba việc trong một tờ: gõ lần lượt, gõ hết dòng nợ rồi tới dòng có, sổ cái gộp dòng cùng tài khoản, hay lộn xộn
			ds, kieu = [d for _n in range(r.choice([2, 2, 3])) for d in mot_viec()], r.randint(1, 5)
			if kieu == 3:
				ds.sort(key=lambda d: not d[1])
			elif kieu == 4:
				ds = _gop(ds)
			elif kieu == 5:
				r.shuffle(ds)
			bt(f"JV-{i}", ngay, *ds)
		else:
			bt(f"JV-{i}", ngay, ("SRB", a, 0), ("331", 0, a, *s))

	ngay_ghi = sorted(dau + datetime.timedelta(days=r.randint(1, n)) for _ in range(so_phieu))
	thang = None
	for ngay in ngay_ghi:
		if thang and (ngay.year, ngay.month) != thang and thang[1] % 2 == hat % 2:
			_khoa_so(datetime.date(*thang, 1), hat)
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
		r.shuffle(ds)
		bt(so, sau, *[(d.account, flt(d.credit) / M, flt(d.debit) / M, *([d.party_type, d.party] if d.party else [])) for d in ds], voucher_subtype=ds[0].voucher_subtype)
	ket = [x[0] for x in frappe.db.sql("SELECT DISTINCT voucher_no FROM `tabGL Entry` WHERE voucher_type = 'Journal Entry' AND company = %s AND account IN %s ORDER BY voucher_no", (C, (TEN["911"], TEN["4211"], TEN["4212"])))]
	for n_, so in enumerate(r.sample(ket, min(5, len(ket)))):   # kế toán đảo tờ kết chuyển bằng một tờ mới, cùng ngày hay tháng sau; có khi rồi lại ghi lại tờ cũ
		ngay = frappe.db.sql("SELECT MIN(posting_date) FROM `tabGL Entry` WHERE voucher_no = %s", so)[0][0]
		dao(f"DAO-{n_}", so, ngay + datetime.timedelta(days=r.choice([0, 0, 12])), tay=r.random() < .4)
		if r.random() < .4:
			dao(f"LAI-{n_}", f"DAO-{n_}", ngay + datetime.timedelta(days=r.choice([12, 40])), tay=True)
	tru = [x[0] for x in frappe.db.sql("""SELECT voucher_no FROM `tabGL Entry` WHERE voucher_type = 'Journal Entry' AND company = %s AND is_cancelled = 0
		GROUP BY voucher_no HAVING SUM(account IN %s) = COUNT(*) AND MIN(account) != MAX(account) ORDER BY voucher_no""", (C, (TEN["511"], TEN["5211"])))]
	for n_, so in enumerate(r.sample(tru, min(3, len(tru)))):   # "nợ 5211, có 511" khi là chiết khấu thật, khi là gỡ tờ kết chuyển
		ngay = frappe.db.sql("SELECT MIN(posting_date) FROM `tabGL Entry` WHERE voucher_no = %s", so)[0][0]
		dao(f"GO-{n_}", so, ngay + datetime.timedelta(days=r.choice([0, 12, 40])), tay=r.random() < .7)
	frappe.db.sql("COMMIT")


def _gop(ds: list) -> list:
	"""Các dòng (tài khoản, nợ, có, *đối tượng) cộng theo tài khoản và đối tượng, như ERPNext khi bật Merge Similar Account Heads."""
	return [(tk, sum(d[1] for d in ds if (d[0], d[3:]) == (tk, ai)), sum(d[2] for d in ds if (d[0], d[3:]) == (tk, ai)), *ai) for tk, ai in dict.fromkeys((d[0], d[3:]) for d in ds)]


def _khoa_so(thang: datetime.date, hat: int):
	"""Khoá sổ tháng theo năm kiểu, tuỳ hạt giống: mỗi tài khoản một tờ sang 911; một tờ thẳng sang 4212; Period Closing Voucher; một tờ có 911 cả hai bên; mỗi tài khoản một tờ thẳng sang 4211.
	Một tờ thì có khi gõ lẫn mấy việc thật, gõ hết nợ rồi mới tới có, gộp dòng cùng tài khoản, hay lộn xộn; nhiều tờ thì có khi gỡ hết bằng một tờ gõ tay rồi khoá lại."""
	r, het, theo = random.Random(f"{thang} {hat}"), cuoi_thang(thang), collections.defaultdict(int)
	for tk, no, co in frappe.db.sql("SELECT account, debit, credit FROM `tabGL Entry` WHERE company = %s AND is_cancelled = 0 AND posting_date <= %s", (C, str(het))):
		if TK[KHOA[tk]][5] in LAI_LO:
			theo[tk if tk in LUONG else KHOA[tk]] += int(no) - int(co)
	if not any(theo.values()):
		return
	kieu, them, ten, so = hat % 5, [], f"KC-{thang:%y%m}", lambda x: (max(x, 0) / M, max(-x, 0) / M)
	if kieu in (1, 3):
		for no, co in r.sample([("3331", "1331"), ("8211", "3334"), ("1388", "6427"), ("511", "3388"), ("632", "627"), ("154", "627"), ("4211", "3388"), ("4212", "4211"), ("4212", "3388"), ("635", "3388"), ("6427", "4211"), ("5211", "511")],
				r.choice([0, 0, 1, 2, 3])):
			a = r.randint(1, 2000) * 10_000
			them += [(no, a / M, 0), (co, 0, a / M)]
			for tk, x in ((no, a), (co, -a)):
				if TK[tk][5] in LAI_LO:
					theo[tk] += x
	lai, dao_ = -sum(theo.values()), [(k, *so(-v)) for k, v in theo.items() if v]
	if kieu in (0, 4):
		tk, cac = ("911", "4211")[kieu > 0], [f"{ten}-{k[:5]}" for k, *_x in dao_]
		for lan in ("", "-LAI") if r.random() < .3 else ("",):
			for x, (k, no, co) in zip(cac, dao_):
				bt(x + lan, het, (k, no, co), (tk, co, no))
			if not lan and r.random() < .5:   # một tờ gõ tay gỡ hết: 421 thì ghi từng dòng hay ghi số chênh
				bt(f"{ten}-GO", het, *[(k, co, no) for k, no, co in dao_], *([(tk, no, co) for _k, no, co in dao_] if kieu == 0 or r.random() < .5 else [(tk, *so(lai))]))
			elif not lan:
				break
		if kieu == 0:
			bt(f"{ten}-SANG", het, ("911", *so(lai)), ("4212", *so(-lai)))
	elif kieu == 2:
		ghi("Period Closing Voucher", f"PCV-{thang:%y%m}", het, *dao_, ("4212", *so(-lai)))
	else:
		khoa = [*dao_, *([("911", *so(-lai)), ("911", *so(lai))] if kieu == 3 else []), ("4212", *so(-lai))]
		ds, go = [*them, *khoa] if r.random() < .7 else [*khoa, *them], r.randint(1, 6) if them else 1
		if go == 4:
			ds.sort(key=lambda d: not d[1])
		elif go == 5:
			ds = _gop(ds)
		elif go == 6:
			r.shuffle(ds)
		bt(ten, het, *[d for d in ds if d[1] or d[2]])

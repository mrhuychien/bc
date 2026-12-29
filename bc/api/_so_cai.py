# -*- coding: utf-8 -*-
"""bc.api._so_cai — Lõi đọc SỔ CÁI cho Dòng tiền (bc.api.dt) và Báo cáo tài chính (bc.api.tc). Không có method nào gọi được từ ngoài.

Mọi số lấy từ GL Entry chưa huỷ của một công ty (cn.company), như báo cáo chuẩn của ERPNext:
- Số dư đến một ngày = Σ (nợ − có) của mọi dòng ghi đến hết ngày đó, kể cả bút toán kết chuyển.
- Dư đầu kỳ = các dòng ghi trước kỳ + bút toán số dư đầu kỳ (is_opening) ghi trong kỳ, như Trial Balance.
- Lãi lỗ của một kỳ không kể phần KẾT CHUYỂN cuối kỳ (closings). ERPNext chỉ bỏ Period Closing Voucher: công ty kết chuyển hằng tháng bằng bút
  toán qua 911 thì báo cáo Profit and Loss của ERPNext ra 0 ở tháng đã kết chuyển, ở đây vẫn ra lãi lỗ thật.
Chứng từ ghi ngày sau hôm nay không tính vào đâu cả.

Tài khoản xếp vào dòng báo cáo theo số hiệu của hệ thống tài khoản Việt Nam (PLACE). Số hiệu ở ô Account Number, hoặc nằm đầu tên ("1111 - Tiền mặt").
Tài khoản không có số thì theo số của tài khoản cha, không có nữa thì theo Account Type, Account Category, Root Type. Site dùng hệ thống tài khoản khác
(511 không phải doanh thu; bảng mẫu tiếng Anh của ERPNext dùng 5111 cho giá vốn) thì bỏ qua số.
"""

from __future__ import annotations

import collections
import datetime
import hashlib
import re
import unicodedata

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate

from bc.api import cn
from bc.api._common import fmt_vn, forget_cached, fy_range, iso, run_cached
from bc.api.hoat_dong import _label

MAX_ROWS = 1000  # số chứng từ mới nhất liệt kê trong một sổ
TINY = 0.005  # dưới nửa xu là sai số cộng số thực

# ─── Tài khoản nào vào dòng nào ──────────────────────────────────────────────
# Đầu số → (dòng khi dư nợ, dòng khi dư có, khoản của dòng tiền). Đầu số dài xét trước. Tên các dòng: bc.api.tc (bảng cân đối SIDES, kết quả kinh doanh
# PROFIT).
# Hai dòng khác nhau: số dư tính riêng từng đối tượng, người nợ mình là tài sản, người mình nợ là nợ phải trả, không bù trừ (place).
PLACE = {
	"111": ("cash", "cash", None), "112": ("cash", "cash", None), "113": ("cash", "cash", "transfer"),
	"121": ("invest", "invest", "invest"), "128": ("invest", "invest", "invest"), "2291": ("invest", "invest", "invest"),
	"131": ("receivable", "customer_advance", "customer"), "331": ("supplier_advance", "payable", "supplier"),
	"133": ("vat", "vat", "tax"), "333": ("tax_paid", "tax", "tax"),
	"136": ("other_receivable", "other_payable", "other"), "138": ("other_receivable", "other_payable", "other"),
	"141": ("other_receivable", "other_payable", "advance"),
	"244": ("other_receivable", "other_payable", "deposit"), "2293": ("bad_debt", "bad_debt", "other"),
	"15": ("stock", "stock", "supplier"), "2294": ("stock", "stock", "other"),
	"21": ("fixed", "fixed", "asset"), "214": ("fixed", "fixed", "asset"), "2147": ("property", "property", "asset"),
	"217": ("property", "property", "asset"),
	"241": ("building", "building", "asset"), "22": ("long_invest", "long_invest", "invest"), "229": ("long_invest", "long_invest", "invest"),
	"242": ("prepaid", "prepaid", "prepaid"), "243": ("other_asset", "other_asset", "tax"), "161": ("other_asset", "other_equity", "other"),
	"171": ("invest", "other_payable", "invest"),
	"332": ("other_receivable", "other_payable", "profit"), "334": ("other_receivable", "wages", "wages"), "335": ("other_receivable", "accrued", "other"),
	"336": ("other_receivable", "other_payable", "other"), "337": ("other_receivable", "other_payable", "other"),
	"338": ("other_receivable", "other_payable", "other"),
	"3382": ("other_receivable", "other_payable", "insurance"), "3383": ("other_receivable", "other_payable", "insurance"),
	"3384": ("other_receivable", "other_payable", "insurance"),
	"3385": ("other_receivable", "other_payable", "insurance"), "3386": ("other_receivable", "other_payable", "insurance"),
	"3387": ("other_receivable", "other_payable", "customer"),
	"341": ("loan", "loan", "loan"), "343": ("loan", "loan", "loan"), "344": ("other_receivable", "other_payable", "deposit"),
	"347": ("provision", "provision", "tax"),
	"35": ("provision", "provision", "other"), "353": ("welfare", "welfare", "wages"),
	"411": ("capital", "capital", "capital"), "419": ("capital", "capital", "capital"), "421": ("retained", "retained", "profit"),
	"41": ("other_equity", "other_equity", "other"),
	"44": ("other_equity", "other_equity", "other"), "46": ("other_equity", "other_equity", "other"),
	"511": ("revenue", "revenue", "customer"), "512": ("revenue", "revenue", "customer"), "521": ("deduction", "deduction", "customer"),
	"531": ("deduction", "deduction", "customer"),
	"532": ("deduction", "deduction", "customer"), "632": ("cost", "cost", "supplier"), "641": ("selling", "selling", "selling"),
	"642": ("admin", "admin", "admin"),
	"611": ("making", "making", "supplier"), "62": ("making", "making", "making"), "631": ("making", "making", "making"),
	"515": ("fin_income", "fin_income", "finance"), "635": ("fin_cost", "fin_cost", "finance"), "711": ("other_income", "other_income", "other"),
	"811": ("other_cost", "other_cost", "other"), "821": ("income_tax", "income_tax", "tax"), "911": ("closing", "closing", "other"),
}
# Loại tài khoản xét trước cả số hiệu.
FIRST = {"Stock Received But Not Billed": ("unbilled", "unbilled", "supplier"), "Service Received But Not Billed": ("unbilled", "unbilled", "supplier"),
	"Asset Received But Not Billed": ("unbilled", "unbilled", "asset"), "Temporary": ("temporary", "temporary", "opening")}
# Không có số hiệu: theo Account Type, rồi Account Category (ERPNext v16), rồi Root Type.
BY_TYPE = {"Cash": "111", "Bank": "112", "Receivable": "131", "Payable": "331", "Stock": "156", "Fixed Asset": "211", "Accumulated Depreciation": "214",
	"Capital Work in Progress": "241",
	"Cost of Goods Sold": "632", "Stock Adjustment": "632", "Expenses Included In Valuation": "632", "Expenses Included In Asset Valuation": "632",
	"Direct Expense": "632",
	"Depreciation": "642", "Indirect Expense": "642", "Chargeable": "642", "Round Off": "811", "Round Off for Opening": "811", "Income Account": "511",
	"Direct Income": "511",
	"Indirect Income": "711"}
BY_CATEGORY = {"Cash and Cash Equivalents": "112", "Trade Receivables": "131", "Other Receivables": "138", "Stock Assets": "156", "Tangible Assets": "211",
	"Intangible Assets": "213",
	"Short-term Investments": "128", "Long-term Investments": "228", "Trade Payables": "331", "Other Payables": "338", "Current Tax Liabilities": "333",
	"Short-term Borrowings": "341",
	"Long-term Borrowings": "341", "Short-term Provisions": "352", "Long-term Provisions": "352", "Share Capital": "411", "Reserves and Surplus": "421",
	"Revenue from Operations": "511",
	"Investment Income": "515", "Other Operating Income": "711", "Cost of Goods Sold": "632", "Other Direct Costs": "632", "Operating Expenses": "642",
	"Finance Costs": "635", "Tax Expense": "821"}
BY_ROOT = {"Asset": ("other_asset", "other_asset", "other"), "Liability": ("other_payable", "other_payable", "other"),
	"Equity": ("other_equity", "other_equity", "other"),
	"Income": ("other_income", "other_income", "customer"), "Expense": ("unsorted", "unsorted", "other")}
ASSET_LINES = frozenset("""cash invest receivable supplier_advance other_receivable bad_debt stock vat tax_paid prepaid fixed building property long_invest
	other_asset""".split())
PROFIT_LINES = frozenset("revenue deduction cost selling admin making fin_income fin_cost other_income other_cost unsorted income_tax".split())
INCOME_LINES = frozenset("revenue fin_income other_income".split())  # bình thường ghi bên có; các dòng lãi lỗ khác bình thường ghi bên nợ
# Tài khoản 131, 331 là của ai; đối tượng khác ghi vào đó thì là phải thu khác, phải trả khác.
OWNER = {"receivable": "Customer", "supplier_advance": "Supplier"}

# Tài khoản cấp 1 của Thông tư 200, 133 và 99. Số không bắt đầu bằng một trong các số này thì không phải số hiệu tài khoản (vd số tài khoản ngân hàng
# gõ vào ô Account Number, mà bản dịch của ERPNext ghi là "Số tài khoản").
LEVEL1 = frozenset("""111 112 113 121 128 131 133 136 138 141 151 152 153 154 155 156 157 158 161 171 211 212 213 214 215 217 221 222 228 229 241 242 243
	244 331 332 333 334 335 336 337 338 341 343 344 347 352 353 356 357 411 412 413 414 415 417 418 419 421 441 461 466 511 512 515 521 531 532 611 621
	622 623 627 631 632 635 641 642 711 811 821 911""".split())
_NUMBER = re.compile(r"\s*(?:TK\s*)?([1-9]\d{2}(?:\.?\d{1,3}){0,3})(?![.\d]*[^\W_])\s*[-–:.]?\s*(.*)", re.S | re.I)


def money(v) -> float:
	return round(flt(v), 2) + 0.0  # + 0.0: không trả về -0.0


# ─── Kỳ báo cáo ──────────────────────────────────────────────────────────────
_PERIOD = re.compile(r"(?P<y>\d{4})-(?:(?P<m>0[1-9]|1[0-2])|q(?P<q>[1-4]))|nam-(?P<fy>\d{4})|(?P<a>\d{4}-\d\d-\d\d)_(?P<b>\d{4}-\d\d-\d\d)", re.ASCII)


def month_end(y: int, m: int) -> datetime.date:
	return datetime.date(y + m // 12, m % 12 + 1, 1) - datetime.timedelta(days=1)


def shift(d: datetime.date, months: int) -> datetime.date:
	"""Cùng ngày của tháng cách đó `months` tháng; ngày cuối tháng thì ra ngày cuối tháng."""
	y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
	het = month_end(y, m + 1)
	return het if d == month_end(d.year, d.month) or d.day > het.day else het.replace(day=d.day)


def period(key, today: datetime.date) -> frappe._dict:
	"""Kỳ báo cáo từ khoá trên đường dẫn: '2026-10' tháng, '2026-q4' quý, 'nam-2026' năm tài chính bắt đầu trong 2026, '2026-10-01_2026-10-15' từ ngày đến
	ngày; trống = tháng này.

	{key, kind: month|quarter|year|range, start, end, to: min(end, hôm nay), running: kỳ chưa hết, label, prev: (từ, đến), last_year: (từ, đến)}. Kỳ chưa hết
	thì kỳ trước và cùng kỳ năm trước cũng chỉ lấy ngần ấy ngày."""
	key = cstr(key).strip() or f"{today:%Y-%m}"
	m = _PERIOD.fullmatch(key)
	loi = _("Kỳ báo cáo không hợp lệ.")
	if not m:
		frappe.throw(loi)
	try:
		if m["m"]:
			kind, start = "month", datetime.date(int(m["y"]), int(m["m"]), 1)
			end, truoc, ten = month_end(start.year, start.month), shift(start, -1), f"tháng {start.month}/{start.year}"
		elif m["q"]:
			kind, start = "quarter", datetime.date(int(m["y"]), int(m["q"]) * 3 - 2, 1)
			end, truoc, ten = month_end(start.year, start.month + 2), shift(start, -3), f"quý {m['q']}/{start.year}"
		elif m["fy"]:
			fy = fy_range(datetime.date(int(m["fy"]), 12, 31))
			kind, start, end, truoc = "year", fy["fy_start"], fy["fy_end"], fy["ly_start"]
			ten = f"năm tài chính {fmt_vn(start)} – {fmt_vn(end)}"
		else:
			kind, start, end = "range", datetime.date.fromisoformat(m["a"]), datetime.date.fromisoformat(m["b"])
			truoc, ten = start - (end - start) - datetime.timedelta(days=1), f"{fmt_vn(start)} – {fmt_vn(end)}"
		nam_truoc = shift(start, -12)
	except (ValueError, OverflowError):
		frappe.throw(loi)
	if start > end:
		frappe.throw(_("Từ ngày phải trước đến ngày."))
	if start > today:
		frappe.throw(_("Kỳ này chưa tới."))
	to, mot = min(end, today), datetime.timedelta(days=1)
	return frappe._dict(key=key, kind=kind, start=start, end=end, to=to, running=end > today, label=ten,
		prev=(truoc, start - mot if to == end else min(start - mot, truoc + (to - start))), last_year=(nam_truoc, shift(to, -12)))


def period_out(per) -> dict:
	"""Phần của kỳ được gửi ra màn hình."""
	return {"key": per.key, "kind": per.kind, "from": iso(per.start), "to": iso(per.to), "end": iso(per.end), "running": per.running}


def compare(per, so: str, first) -> dict:
	"""Kỳ để so: so = prev (kỳ trước) | year (cùng kỳ năm trước). first: ngày đầu của sổ; kỳ để so bắt đầu trước tháng đó thì thiếu số, so là sai: has_data =
	False."""
	tu, den = per.last_year if so == "year" else per.prev
	return {"key": so, "from": tu, "to": den, "has_data": bool(first) and tu >= first.replace(day=1)}


# ─── Danh mục tài khoản ──────────────────────────────────────────────────────
def _text(s) -> str:
	"""Bỏ dấu cách hai đầu; dấu tiếng Việt gõ rời khỏi chữ (bảng mã Unicode tổ hợp) thì ghép lại."""
	return unicodedata.normalize("NFC", cstr(s)).strip()


def split_number(text) -> tuple[str, str]:
	"""'1121 - Vietcombank' → ('1121', 'Vietcombank'). Không mở đầu bằng số hiệu tài khoản → ('', nguyên chữ)."""
	text = _text(text)
	m = _NUMBER.match(text)
	if not m or m.group(1)[:3] not in LEVEL1 or len(m.group(1).replace(".", "")) > 8:
		return "", text
	return m.group(1), m.group(2).strip()


def _key(name: str) -> str:
	return hashlib.md5(name.encode()).hexdigest()[:10]


class Accounts(dict):
	"""{tên trên sổ cái: tài khoản}; mấy tên có thể ra cùng một tài khoản (_hide_people). Sổ cái ghi tên khác chữ hoa thường, dấu cách cuối (MariaDB coi là
	một, Python thì không), hay ghi một tài khoản không còn trong danh mục của công ty: tra vẫn ra, để số đó không biến mất khỏi báo cáo."""

	def __missing__(self, name):
		la = cstr(name)
		a = next((x for k, x in self.items() if k.casefold().rstrip() == la.casefold().rstrip()), None)
		if not a:
			so, ten = split_number(la)
			a = frappe._dict(name=la, parent_account=None, is_group=0, root_type=None, account_type=None, disabled=1, so=so, ten=cn.mask_account(ten) or so,
				lop="", ma=_key(la), names=[la], dong=("other_asset", "other_payable", "other"))
		self[name] = a
		return a


def accounts(comp: str) -> Accounts:
	"""{tên trên sổ cái: tài khoản}, cả cây, cha trước con. Mỗi tài khoản có thêm:

	so, ten: số hiệu, tên không kèm số (số tài khoản ngân hàng trong tên đã che); ma: khoá gửi ra màn hình và nằm trong đường dẫn, không để lộ số tài khoản
	ngân hàng như name; lop: chữ số dùng để xếp dòng, của chính nó hay của tài khoản cha; dong: (dòng khi dư nợ, dòng khi dư có, khoản của dòng tiền);
	names: các tên trên sổ cái cộng vào nó.
	"""
	cot = "account_category" if frappe.db.has_column("Account", "account_category") else "NULL"
	out = Accounts()
	for a in frappe.db.sql(
		f"""SELECT name, account_name, account_number, parent_account, is_group, root_type, account_type, {cot} AS account_category, account_currency, disabled
		FROM `tabAccount` WHERE company = %s ORDER BY lft, name""", comp, as_dict=True):
		so, le = split_number(a.account_number)
		trong_ten, ten = split_number(a.account_name)
		if so and trong_ten != so:
			ten = _text(a.account_name)
		so = so or trong_ten
		cha = out.get(a.parent_account)
		a.lop = so.replace(".", "") or (cha.lop if cha else "")
		if le and not so and re.fullmatch(r"\d{1,6}", le):  # số ngắn của hệ thống tài khoản khác: chỉ để hiện
			so, le = le, ""
		if le:  # ô Account Number ghi thứ khác, vd số tài khoản ngân hàng: thêm vào tên (đã che) để hai tài khoản cùng tên còn phân biệt được
			ten = f"{ten} {le}"
		a.so, a.ten = so, cn.mask_account(ten) or so
		out[a.name] = a
	viet = any(a.lop[:3] == "511" and a.root_type == "Income" for a in out.values())
	tt133 = any(a.lop == "6421" and "bán hàng" in a.ten.lower() for a in out.values())  # Thông tư 133: 6421 là chi phí bán hàng, 6422 là chi phí quản lý
	dem = collections.Counter(a.so for a in out.values())
	for a in out.values():
		if not viet or (a.account_type in ("Cash", "Bank") and a.lop[:2] not in ("11", "12")):  # "711A 0123…" là số tài khoản ở ngân hàng, không phải 711
			a.lop = ""
		elif tt133 and a.lop[:4] == "6421":
			a.lop = "641"
		a.ma = a.so if a.so and dem[a.so] == 1 else _key(a.name)
		a.names, a.dong = [a.name], _place(a)
	_hide_people(out)
	return out


def _hide_people(accs: Accounts) -> None:
	"""Tài khoản mở riêng cho từng người, vd "1411 - Tạm ứng Nguyễn Văn A": các tài khoản con của 141, 334 cộng vào tài khoản mẹ, tra tên nào cũng ra tài khoản mẹ;
	334 chỉ chia thành 3341, 3348 như hệ thống tài khoản thì để nguyên. Ở mọi tài khoản, họ tên nhân viên trong tên được thay bằng chữ "nhân viên"."""
	gop = {a.parent_account for a in accs.values() if a.dong[2] in ("wages", "advance") and a.lop[:3] != "353" and a.so not in ("3341", "3348")}
	for ten, a in list(accs.items()):
		cha = accs.get(a.parent_account) if a.parent_account in gop else None
		if cha and cha.dong == a.dong:
			accs[ten], cha.is_group = cha, 0
			cha.names.append(ten)
	nguoi = {" ".join(_fold(cstr(x)).split()) for (x,) in frappe.db.sql("SELECT DISTINCT employee_name FROM `tabEmployee`")}
	nguoi = sorted((f" {x} " for x in nguoi if " " in x), key=len, reverse=True)   # tên một chữ thì hay trùng với chữ thường
	for a in accs.values():
		ten = " ".join(a.ten.split())
		doc = f" {_fold(ten)} "
		for x in nguoi:
			i = doc.find(x)
			# Tên hai chữ có khi là việc chứ không phải người, vd nhân viên tên "Bán Hàng": phải viết hoa cả hai chữ mới nhận
			if i >= 0 and (x.count(" ") > 3 or all(w[0].isupper() for w in ten[i:i + len(x) - 2].split())):
				ten = f"{ten[:i]}nhân viên{ten[i + len(x) - 2:]}"
				a.ten, doc = ten[0].upper() + ten[1:], f" {_fold(ten)} "


def owner(accs: Accounts, tk: str, loai: str, ai) -> tuple:
	"""(loại đối tượng, đối tượng) của một nhóm dòng trên tài khoản tk, để chia hai bên (sides). Tài khoản con đã gộp vào tài khoản mẹ (_hide_people) thì mỗi
	tài khoản là một người."""
	return ("", tk) if tk in accs[tk].names[1:] else (loai, cstr(ai).rstrip().casefold())


def _fold(s: str) -> str:
	"""Chữ thường không dấu, dấu câu thành dấu cách, mỗi ký tự vẫn ở đúng chỗ của nó trong s (s ở dạng NFC)."""
	s = "".join(unicodedata.normalize("NFD", c.lower())[0] for c in unicodedata.normalize("NFC", s)).replace("đ", "d")
	return "".join(c if c.isalnum() else " " for c in s)


def _place(a) -> tuple:
	if a.account_type in FIRST:
		return FIRST[a.account_type]
	so = a.lop if a.lop[:2] in PLACE or a.lop[:3] in PLACE else ""
	if not so and a.account_type == "Tax":
		so = {"Asset": "133", "Liability": "333"}.get(a.root_type, "821")
	if not so and a.account_type == "Payable" and a.root_type == "Asset":  # tài khoản tạm ứng cho nhân viên của bảng mẫu tiếng Anh
		so = "141"
	so = so or BY_TYPE.get(a.account_type) or BY_CATEGORY.get(a.account_category) or ""
	return next((PLACE[so[:n]] for n in (4, 3, 2) if so[:n] in PLACE), None) or BY_ROOT.get(a.root_type, ("other_asset", "other_payable", "other"))


def is_profit(a) -> bool:
	"""Tài khoản doanh thu, chi phí."""
	return a.dong[0] in PROFIT_LINES


def two_sided(a) -> bool:
	return a.dong[0] != a.dong[1]


def debit_side(a) -> bool:
	"""Tài khoản bình thường ghi tăng bên nợ (tài sản, chi phí) hay bên có (nợ phải trả, vốn, doanh thu)."""
	if two_sided(a):
		return a.root_type != "Liability"
	return a.dong[0] in ASSET_LINES or a.dong[0] in PROFIT_LINES - INCOME_LINES


_STAFF_NAME = re.compile(r"\b(lương|tiền công|nhân công|nhân viên|người lao động)\b", re.I)


def staff(a, party_type: str) -> bool:
	"""Dòng ghi cho nhân viên: lương, thưởng, tạm ứng, hoàn chi. Chứng từ có dòng như thế không hiện riêng ở đâu cả, chỉ cộng theo ngày."""
	return party_type == "Employee" or a.dong[2] == "wages" or (a.dong[0] != "cash" and bool(_STAFF_NAME.search(a.ten)))


def find(accs: Accounts, ma):
	"""Tài khoản chi tiết mang khoá ma (accounts). Tài khoản cha không có dòng nào trong sổ cái."""
	for a in accs.values():
		if a.ma == cstr(ma) and not a.is_group:
			return a
	frappe.throw(_("Không tìm thấy tài khoản này."))


def names(accs: Accounts, chon) -> list:
	"""Tên trên sổ cái của các tài khoản chi tiết mà chon(tài khoản) đúng, để đặt sau IN."""
	return [ten for ten, a in accs.items() if not a.is_group and chon(a)] or [""]


def public(a) -> dict:
	"""Phần của một tài khoản được gửi ra màn hình."""
	return {"key": a.ma, "no": a.so, "name": a.ten}


def cash_accounts(accs: Accounts) -> list:
	"""Tài khoản tiền: đúng các tài khoản ở màn Phải trả & quỹ và app Kế toán (loại Cash, Bank)."""
	types = cn.cash_types()
	return [a for a in accs.values() if not a.is_group and a.account_type in types]


# ─── Số dư, phát sinh ────────────────────────────────────────────────────────
def scope(comp: str, p: dict, g: str = "") -> str:
	"""Điều kiện chung của mọi câu đọc sổ cái. Công ty có dùng Finance Book thì như báo cáo của ERPNext: sổ mặc định và các dòng không ghi sổ nào."""
	p["comp"] = comp
	where = f"{g}company = %(comp)s AND {g}is_cancelled = 0"
	if not frappe.db.exists("Finance Book", {}):
		return where
	p["book"] = cstr(frappe.db.get_value("Company", comp, "default_finance_book"))
	return f"{where} AND ({g}finance_book IS NULL OR {g}finance_book IN ('', %(book)s))"


OPENING = "(posting_date < %(start)s OR IFNULL(is_opening, 'No') = 'Yes')"


def first_day(comp: str):
	"""Ngày của chứng từ đầu tiên trong sổ, không kể số dư đầu kỳ; None: sổ chưa có gì."""
	p = {}
	r = frappe.db.sql(f"SELECT posting_date FROM `tabGL Entry` WHERE {scope(comp, p)} AND IFNULL(is_opening, 'No') != 'Yes' ORDER BY posting_date LIMIT 1", p)
	return getdate(r[0][0]) if r else None


def movements(comp: str, accs: Accounts, names: list, start, end) -> dict:
	"""{tài khoản: (dư đầu kỳ, phát sinh nợ, phát sinh có)} của các tài khoản names; dư = nợ − có. Dư cuối kỳ = dư đầu + nợ − có."""
	if not names:
		return {}
	p = {"start": start, "end": end, "names": names}
	return {accs[r[0]].name: (flt(r[1]), flt(r[2]), flt(r[3])) for r in frappe.db.sql(
		f"""SELECT account, SUM(IF({OPENING}, debit - credit, 0)), SUM(IF({OPENING}, 0, debit)), SUM(IF({OPENING}, 0, credit))
		FROM `tabGL Entry` WHERE {scope(comp, p)} AND account IN %(names)s AND posting_date <= %(end)s GROUP BY account""", p)}


# ─── Kết chuyển cuối kỳ ─────────────────────────────────────────────────────
def closings(comp: str, accs: Accounts, start, end) -> dict:
	"""{(loại, số chứng từ, ngày): {tài khoản doanh thu, chi phí: (nợ, có)}}: phần KẾT CHUYỂN cuối kỳ ghi trong kỳ, tức là chuyển số đã có sang tài khoản khác
	chứ không phải doanh thu hay chi phí mới. Gồm Period Closing Voucher và bút toán:
	- chỉ có tài khoản doanh thu, chi phí với 911, 421. Không qua 911 thì phải có dòng ghi ngược bên (có 642, nợ 511): "nợ 642, có 421" là đưa số của năm
	  trước vào chi phí năm nay;
	- lẫn cả tài khoản khác với 911, 421: chỉ các dòng ghi ngược bên;
	- chỉ có 521 (531, 532) với 511, 512: đưa chiết khấu, hàng trả lại vào doanh thu thuần.
	Bút toán huỷ mà site bật sổ cái bất biến (Enable Immutable Ledger) thì có thêm các dòng ghi ngược ở ngày huỷ, cùng số chứng từ: xét như dòng gốc, nên cũng
	là kết chuyển."""
	p = {"start": start, "end": end}
	where = f"{scope(comp, p)} AND posting_date BETWEEN %(start)s AND %(end)s"
	out = collections.defaultdict(dict)
	for loai, so, ngay, tk, no, co in frappe.db.sql(
		f"""SELECT voucher_type, voucher_no, posting_date, account, SUM(debit), SUM(credit) FROM `tabGL Entry`
		WHERE {where} AND voucher_type = 'Period Closing Voucher' GROUP BY voucher_type, voucher_no, posting_date, account""", p):
		if is_profit(accs[tk]):
			out[(loai, so, ngay)][accs[tk].name] = (flt(no), flt(co))
	p["moc"] = names(accs, lambda a: a.dong[0] in ("closing", "retained", "deduction"))
	phieu = collections.defaultdict(list)
	for so, ngay, tk, no, co in frappe.db.sql(
		f"""SELECT g.voucher_no, g.posting_date, g.account, SUM(g.debit), SUM(g.credit)
		FROM (SELECT DISTINCT voucher_no FROM `tabGL Entry` WHERE {where} AND voucher_type = 'Journal Entry' AND account IN %(moc)s) x
		STRAIGHT_JOIN `tabGL Entry` g ON g.voucher_type = 'Journal Entry' AND g.voucher_no = x.voucher_no
		WHERE {scope(comp, p, "g.")} GROUP BY g.voucher_no, g.posting_date, g.account""", p):
		phieu[so].append((ngay, accs[tk], flt(no), flt(co)))
	for so, tat in phieu.items():
		goc = min(d[0] for d in tat)
		dong = [(a, no, co) if ngay == goc else (a, co, no) for ngay, a, no, co in tat]
		loai = {a.dong[0] for a, _no, _co in dong}
		khac = loai - PROFIT_LINES - {"closing", "retained"}
		nguoc = any((no if a.dong[0] in INCOME_LINES else co) > TINY for a, no, co in dong if is_profit(a))
		if loai & {"closing", "retained"}:
			if not khac and "closing" not in loai and not nguoc:
				continue
		elif loai != {"revenue", "deduction"} or not any(co > TINY for a, _no, co in dong if a.dong[0] == "deduction"):
			continue
		for ngay, a, no, co in tat:
			if not is_profit(a) or not getdate(start) <= ngay <= getdate(end):
				continue
			if khac:  # chỉ phần ghi ngược bên
				no, co = (no, 0.0) if (a.dong[0] in INCOME_LINES) == (ngay == goc) else (0.0, co)
			if no or co:
				out[("Journal Entry", so, ngay)][a.name] = (no, co)
	return out


# ─── Khối tháng: cả sổ cái đọc một lượt ──────────────────────────────────────
def month_of(d) -> int:
	return d.year * 100 + d.month


def entries(comp: str, accs: Accounts, start, end) -> list:
	"""Sổ cái từ ngày start (None = từ đầu) đến hết ngày end, gộp theo tháng: [(tài khoản, loại đối tượng, đối tượng, tháng YYYYMM, 1 nếu là bút toán số dư
	đầu kỳ, nợ, có)].
	Chỉ tài khoản có thể dư hai bên (131, 331, 338…) mới tách theo đối tượng."""
	p = {"start": start, "end": end, "hai": names(accs, two_sided)}
	where = f"{scope(comp, p)} AND posting_date <= %(end)s" + (" AND posting_date >= %(start)s" if start else "")
	cot = "EXTRACT(YEAR_MONTH FROM posting_date) AS thang, IFNULL(is_opening, 'No') = 'Yes' AS mo, SUM(debit), SUM(credit) FROM `tabGL Entry`"
	out = [(accs[tk].name, "", "", cint(thang), cint(mo), flt(no), flt(co)) for tk, thang, mo, no, co in frappe.db.sql(
		f"SELECT account, {cot} WHERE {where} AND account NOT IN %(hai)s GROUP BY account, thang, mo", p)]
	return out + [(accs[tk].name, *owner(accs, tk, loai, ai), cint(thang), cint(mo), flt(no), flt(co))
		for tk, loai, ai, thang, mo, no, co in frappe.db.sql(
		f"""SELECT account, IFNULL(party_type, '') AS loai, IFNULL(party, '') AS ai, {cot}
		WHERE {where} AND account IN %(hai)s GROUP BY account, loai, ai, thang, mo""", p)]


def closed_entries(comp: str, accs: Accounts, start, end) -> list:
	"""[(tài khoản doanh thu / chi phí, tháng, nợ, có, số chứng từ)]: phần kết chuyển (closings) ghi trong kỳ."""
	return [(tk, month_of(ngay), no, co, so) for (_loai, so, ngay), dong in closings(comp, accs, start, end).items() for tk, (no, co) in dong.items()]


def cube(comp: str, accs: Accounts, today: datetime.date, refresh=0) -> dict:
	"""Cả sổ cái đến hết hôm nay, gộp theo tháng, nhớ tạm như mọi báo cáo: đổi tháng ở Báo cáo tài chính không phải đọc lại sổ cái, và số của các tháng luôn
	khớp nhau.

	{rows: entries, closed: closed_entries, first: tháng có chứng từ đầu tiên không kể số dư đầu kỳ, later: số chứng từ ghi ngày sau hôm nay}."""
	def build():
		p = {"end": today}
		rows = entries(comp, accs, None, today)
		later = frappe.db.sql(f"SELECT COUNT(DISTINCT voucher_type, voucher_no) FROM `tabGL Entry` WHERE {scope(comp, p)} AND posting_date > %(end)s",
			p)[0][0]
		return {"rows": rows, "closed": closed_entries(comp, accs, "1900-01-01", today), "first": min((r[3] for r in rows if not r[4]), default=0),
			"later": cint(later)}
	return run_cached("so_cai.cube", {"comp": comp, "today": str(today)}, build, refresh)


def forget_cube(comp: str, today: datetime.date) -> None:
	"""Bấm Làm mới ở sổ của một tài khoản: lần sau mở Báo cáo tài chính cũng đọc lại sổ cái, hai nơi không ra hai số."""
	forget_cached("so_cai.cube", {"comp": comp, "today": str(today)})


def part(comp: str, accs: Accounts, cub: dict, first: int, end: datetime.date, today: datetime.date) -> tuple[list, list]:
	"""(rows, closed) của khối, từ tháng first (0 = từ đầu sổ) đến hết ngày end. Tháng cuối dở dang thì phần của tháng đó đọc thêm từ sổ cái."""
	last = month_of(end)
	if end == today or end == month_end(end.year, end.month):
		return [r for r in cub["rows"] if first <= r[3] <= last], [c for c in cub["closed"] if first <= c[1] <= last]
	dau = end.replace(day=1)
	return ([r for r in cub["rows"] if first <= r[3] < last] + entries(comp, accs, dau, end),
		[c for c in cub["closed"] if first <= c[1] < last] + closed_entries(comp, accs, dau, end))


def sides(accs: Accounts, rows: list) -> list:
	"""[(dòng, tài khoản, loại đối tượng, đối tượng, nợ − có)] của các tài khoản có thể dư hai bên trong rows: mỗi đối tượng một số dư, cộng các tài khoản
	cùng cặp dòng (1311 với 1312);
	còn nợ mình thì sang tài sản, mình còn nợ thì sang nợ phải trả, không bù người này với người khác. Nhân viên, cổ đông ghi trên 131, 331 thì vào phải thu
	khác, phải trả khác.
	Dòng không ghi đối tượng thì mỗi tài khoản một số dư. Tài khoản khác 131, 331 (lương, tạm ứng, phải thu phải trả khác) mà dòng ghi đối tượng dòng không,
	vd tính lương ghi một số chung còn trả lương ghi tên từng người, thì cả tài khoản một số dư: tách ra sẽ thành vừa nợ lương vừa có người nợ lại."""
	hai = [r for r in rows if two_sided(accs[r[0]])]
	chung = {r[0] for r in hai if not r[2] and accs[r[0]].dong[0] not in ("receivable", "supplier_advance")}
	nhom = collections.defaultdict(lambda: collections.defaultdict(float))
	for tk, loai, ai, _thang, _mo, no, co in hai:
		ben_no, ben_co, _k = accs[tk].dong
		ai = "" if tk in chung else ai
		if ai and OWNER.get(ben_no, loai) != loai:
			ben_no, ben_co = "other_receivable", "other_payable"
		nhom[(ben_no, ben_co, loai, ai) if ai else (ben_no, ben_co, "", tk)][tk] += no - co
	return [(ben_no if sum(ds.values()) > 0 else ben_co, tk, loai, ai if loai else "", v) for (ben_no, ben_co, loai, ai), ds in nhom.items()
		for tk, v in ds.items()]


def place(accs: Accounts, rows: list) -> dict:
	"""{(dòng, tài khoản): nợ − có} của các dòng rows; tài khoản có thể dư hai bên: xem sides."""
	out = collections.defaultdict(float)
	for tk, _loai, _ai, _thang, _mo, no, co in rows:
		if not two_sided(accs[tk]):
			out[(accs[tk].dong[0], tk)] += no - co
	for dong, tk, _loai, _ai, v in sides(accs, rows):
		out[(dong, tk)] += v
	return out


# ─── Sổ chi tiết một tài khoản ───────────────────────────────────────────────
def voucher_lines(comp: str, accs: Accounts, keys: list) -> dict:
	"""{(loại, số chứng từ, ngày): [(tài khoản, loại đối tượng, đối tượng, nợ − có)]}: mọi dòng của các chứng từ keys, gộp theo tài khoản và đối tượng."""
	out, theo = {k: collections.defaultdict(float) for k in keys}, collections.defaultdict(list)
	for loai, so, _ngay in keys:
		theo[loai].append(so)
	for loai, ds in theo.items():
		for i in range(0, len(ds), 500):
			p = {"loai": loai, "so": ds[i:i + 500]}
			for r in frappe.db.sql(
				f"""SELECT voucher_type, voucher_no, posting_date, account, IFNULL(party_type, ''), IFNULL(party, ''), SUM(debit) - SUM(credit) FROM `tabGL Entry`
				WHERE voucher_type = %(loai)s AND voucher_no IN %(so)s AND {scope(comp, p)}
				GROUP BY voucher_type, voucher_no, posting_date, account, IFNULL(party_type, ''), IFNULL(party, '')""", p):
				if r[:3] in out:
					out[r[:3]][(accs[r[3]].name, r[4], r[5])] += flt(r[6])
	return {k: [(accs[tk], loai, ai, v) for (tk, loai, ai), v in x.items()] for k, x in out.items()}


def staff_vouchers(comp: str, accs: Accounts, a, start, end) -> dict:
	"""{(loại, số chứng từ, ngày): (nợ, có)} trên tài khoản a, của các chứng từ trong kỳ có dòng ghi cho nhân viên. Không kể bút toán khoá sổ (chỉ gồm doanh
	thu, chi phí với 911, 421):
	chi phí nhân viên trên đó là số cộng cả kỳ của tài khoản, báo cáo kết quả kinh doanh đã có."""
	p = {"start": start, "end": end, "tk": a.names, "nv": names(accs, lambda x: staff(x, ""))}
	out = {(loai, so, ngay): (flt(no), flt(co)) for loai, so, ngay, no, co in frappe.db.sql(
		f"""SELECT g.voucher_type, g.voucher_no, g.posting_date, SUM(g.debit), SUM(g.credit)
		FROM (SELECT DISTINCT voucher_type, voucher_no FROM `tabGL Entry` WHERE {scope(comp, p)} AND posting_date BETWEEN %(start)s AND %(end)s
			AND (party_type = 'Employee' OR account IN %(nv)s)) x
		STRAIGHT_JOIN `tabGL Entry` g ON g.voucher_type = x.voucher_type AND g.voucher_no = x.voucher_no
		WHERE {scope(comp, p, "g.")} AND g.account IN %(tk)s AND g.posting_date BETWEEN %(start)s AND %(end)s AND IFNULL(g.is_opening, 'No') != 'Yes'
		GROUP BY g.voucher_type, g.voucher_no, g.posting_date""", p)}
	if out and a.dong[0] in ("closing", "retained"):
		for k, lines in voucher_lines(comp, accs, list(out)).items():
			if all((is_profit(d[0]) or d[0].dong[0] in ("closing", "retained")) and not d[1] for d in lines):
				del out[k]
	return out


def ledger(comp: str, a, start, end, most: int, largest=False) -> dict:
	"""Phát sinh của tài khoản a trong kỳ: {opening, debit, credit, days: {ngày: (nợ, có)}, vouchers: [((loại, số chứng từ, ngày), nợ, có)] mới nhất (largest:
	lớn nhất) trước, nhiều nhất `most`,
	cut: còn chứng từ nữa?}. Một lượt đọc cộng số theo ngày, rồi chỉ đọc chứng từ của các ngày cuối kỳ, đủ `most` thì thôi: tài khoản có hàng trăm nghìn dòng
	vẫn mở nhanh."""
	p = {"start": start, "end": end, "tk": a.names}
	where = f"{scope(comp, p)} AND account IN %(tk)s"
	dau, ngay = 0.0, []
	for d, no, co, dem in frappe.db.sql(
		f"""SELECT IF({OPENING}, NULL, posting_date) AS ngay, SUM(debit), SUM(credit), COUNT(*) FROM `tabGL Entry`
		WHERE {where} AND posting_date <= %(end)s GROUP BY ngay ORDER BY ngay""", p):
		if d is None:
			dau = flt(no) - flt(co)
		else:
			ngay.append((d, flt(no), flt(co), dem))
	can, ds = most, []
	while ngay:
		dem, p["tu"] = 0, ngay[0][0]
		for d, _no, _co, n in reversed(ngay):
			dem += n
			if dem > can and not largest:
				p["tu"] = d
				break
		xep = "GREATEST(SUM(debit), SUM(credit)) DESC, " if largest else ""
		ds = frappe.db.sql(
			f"""SELECT voucher_type, voucher_no, posting_date, SUM(debit), SUM(credit) FROM `tabGL Entry`
			WHERE {where} AND posting_date BETWEEN %(tu)s AND %(end)s AND NOT {OPENING}
			GROUP BY voucher_type, voucher_no, posting_date HAVING SUM(debit) != 0 OR SUM(credit) != 0
			ORDER BY {xep}posting_date DESC, MIN(creation) DESC, voucher_no DESC LIMIT {cint(most) + 1}""", p)
		if len(ds) > most or p["tu"] == ngay[0][0]:
			break
		can *= 4
	return {"opening": dau, "debit": sum(x[1] for x in ngay), "credit": sum(x[2] for x in ngay), "days": {x[0]: (x[1], x[2]) for x in ngay},
		"vouchers": [((loai, so, d), flt(no), flt(co)) for loai, so, d, no, co in ds[:most]], "cut": len(ds) > most}


def page_rows(dong: list, sign: int, closing: float, largest=False, only="") -> tuple[list, list, bool]:
	"""Dòng của trang sổ. dong: [(ngày, chứng từ, nợ, có)] mới nhất trước; chứng từ None = cộng các chứng từ có dòng của nhân viên trong ngày. closing: số dư
	cuối kỳ theo chiều của tài khoản (sign 1: nợ − có, −1: có − nợ). only: chỉ lấy dòng ghi tăng ("inc") hay ghi giảm ("dec").

	→ ([{date, inc, dec, balance: số dư sau dòng đó, staff}], [chứng từ của từng dòng], còn dòng không hiện?)."""
	ra, du = [], closing
	for ngay, v, no, co in dong:
		tang, giam = (no, co) if sign > 0 else (co, no)
		ra.append(({"date": iso(ngay), "inc": money(tang), "dec": money(giam), "balance": None if largest else money(du), **({} if v else {"staff": True})},
			v))
		du -= tang - giam
	if only:
		ra = [x for x in ra if x[0][only]]
	if largest:
		ra.sort(key=lambda x: -max(x[0]["inc"], x[0]["dec"]))
	return [x[0] for x in ra[:MAX_ROWS]], [x[1] for x in ra[:MAX_ROWS]], len(ra) > MAX_ROWS


def fill_rows(a, rows: list, docs: list) -> None:
	"""Thêm vào từng dòng của trang sổ: kind, voucher, customer | supplier (chứng từ chỉ của một người) hoặc customers | suppliers (của mấy người), counter
	[{no, name, customer | supplier, amount, cash: true nếu là tài khoản tiền}] tài khoản đối ứng, counter_more: số dòng đối ứng không liệt kê. Phiếu chỉ ghi
	qua lại trên chính a thì amount có dấu: tăng > 0, giảm < 0.
	docs[i] = (loại chứng từ, số chứng từ, [(tài khoản, loại đối tượng, đối tượng, nợ − có)] mọi dòng) hoặc None (dòng cộng của nhân viên, để nguyên)."""
	tra = set()
	for loai in ("Sales Invoice", "Purchase Invoice"):
		so = [d[1] for d in docs if d and d[0] == loai]
		tra |= {(loai, x) for i in range(0, len(so), 500)
			for x in frappe.get_all(loai, pluck="name", filters={"is_return": 1, "name": ["in", so[i:i + 500]]})}
	ten = party_names({(d[1], d[2]) for doc in docs if doc for d in doc[2]})
	for r, doc in zip(rows, docs):
		if not doc:
			continue
		loai, so, lines = doc
		doi, ai = _counters(a, lines), {(d[1], d[2]) for d in lines if (d[1], d[2]) in ten}
		mot, chieu = next(iter(ai)) if len(ai) == 1 else None, 1 if debit_side(a) else -1
		r.update(kind=kind(loai, (loai, so) in tra, lines), voucher=so,
			counter=[{"no": d[0].so, "name": d[0].ten, "amount": money(d[3] * chieu if d[0].name == a.name else abs(d[3])),
			**({d[1].lower(): ten[(d[1], d[2])]} if (d[1], d[2]) in ten and not mot else {}), **({"cash": True} if d[0].dong[0] == "cash" else {})}
			for d in doi[:8]])
		if mot:
			r[mot[0].lower()] = ten[mot]
		elif ai and len({x[0] for x in ai}) == 1:
			r[f"{next(iter(ai))[0].lower()}s"] = len(ai)
		if len(doi) > 8:
			r["counter_more"] = len(doi) - 8


def kind(loai: str, tra: bool, lines: list) -> str:
	"""Tên loại chứng từ; tra: hoá đơn trả hàng."""
	if loai == "Payment Entry":
		tien = [d[3] for d in lines if d[0].account_type in ("Cash", "Bank")]
		return "Phiếu chuyển tiền" if tien and min(tien) < 0 < max(tien) else "Phiếu thu" if sum(tien) > 0 else "Phiếu chi"
	return ("Hoá đơn trả hàng cho nhà cung cấp" if loai == "Purchase Invoice" else "Hoá đơn trả hàng") if tra else _label(loai)


def split_stock(lines: list) -> tuple[list, list]:
	"""(các dòng khác, cặp giá vốn và hàng xuất kho): hoá đơn kiêm xuất kho ghi thêm nợ giá vốn, có hàng tồn kho bằng nhau, đó là chuyện riêng, không phải đối
	ứng của tiền hàng."""
	kho = [d for d in lines if d[0].dong[0] in ("stock", "cost")]
	return ([d for d in lines if d not in kho], kho) if kho and abs(sum(d[3] for d in kho)) < 1 else (lines, [])


def _counters(a, lines: list) -> list:
	"""Các dòng đối ứng với tài khoản a: ghi ngược bên với a; tài khoản nhiều tiền nhất trước, trong một tài khoản thì người nhiều tiền nhất trước. Phiếu chỉ
	ghi trên chính a: các đối tượng được chuyển qua lại. Rỗng: ghi có rồi ghi nợ lại đúng một người, hoặc chứng từ chỉ ghi một bên."""
	lines, kho = split_stock(lines)
	if kho and a.dong[0] in ("stock", "cost"):
		lines = kho
	lines = [d for d in lines if abs(d[3]) > TINY]
	ben, khac = sum(d[3] for d in lines if d[0].name == a.name), [d for d in lines if d[0].name != a.name]
	ds, tong = [d for d in khac if d[3] * ben < 0] or khac or ([] if abs(ben) > TINY else lines), collections.defaultdict(float)
	for d in ds:
		tong[d[0].name] += abs(d[3])
	return sorted(ds, key=lambda d: (-tong[d[0].name], d[0].name, -abs(d[3])))


def party_names(keys) -> dict:
	"""{(Customer | Supplier, mã): tên}."""
	out = {}
	for loai, cot in (("Customer", "customer_name"), ("Supplier", "supplier_name")):
		ma = sorted({ai for ben, ai in keys if ben == loai and ai})
		for i in range(0, len(ma), 500):
			co = {cstr(r[0]).casefold().rstrip(): r[1] or r[0]
				for r in frappe.db.sql(f"SELECT name, {cot} FROM `tab{loai}` WHERE name IN %s", (ma[i:i + 500],))}
			out.update({(loai, m): co.get(cstr(m).casefold().rstrip(), m) for m in ma[i:i + 500]})
	return out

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
import os
import re
import unicodedata

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate

from bc.api import cn
from bc.api._common import CACHE_PREFIX, fy_range, iso, run_cached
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
	"1386": ("other_receivable", "other_payable", "deposit"),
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
	"413": ("other_equity", "other_equity", "fx"),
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
TRADE_LINES = frozenset("revenue deduction receivable supplier_advance unbilled stock cost".split())  # mua bán, không phải tiền của nhân viên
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

	{key, kind: month|quarter|year|range, start, end, to: min(end, hôm nay), running: kỳ chưa hết, prev: (từ, đến), last_year: (từ, đến)}. Kỳ chưa hết thì kỳ
	trước và cùng kỳ năm trước cũng chỉ lấy ngần ấy ngày."""
	key = cstr(key).strip() or f"{today:%Y-%m}"
	m = _PERIOD.fullmatch(key)
	loi = _("Kỳ báo cáo không hợp lệ.")
	if not m:
		frappe.throw(loi)
	try:
		if m["m"]:
			kind, start = "month", datetime.date(int(m["y"]), int(m["m"]), 1)
			end, truoc = month_end(start.year, start.month), shift(start, -1)
		elif m["q"]:
			kind, start = "quarter", datetime.date(int(m["y"]), int(m["q"]) * 3 - 2, 1)
			end, truoc = month_end(start.year, start.month + 2), shift(start, -3)
		elif m["fy"]:
			fy = fy_range(datetime.date(int(m["fy"]), 12, 31))
			kind, start, end, truoc = "year", fy["fy_start"], fy["fy_end"], fy["ly_start"]
		else:
			kind, start, end = "range", datetime.date.fromisoformat(m["a"]), datetime.date.fromisoformat(m["b"])
			truoc = start - (end - start) - datetime.timedelta(days=1)
		nam_truoc = shift(start, -12)
	except (ValueError, OverflowError):
		frappe.throw(loi)
	if start.year < 1900:
		frappe.throw(loi)
	if start > end:
		frappe.throw(_("Ngày bắt đầu đang ở sau ngày kết thúc."))
	if start > today:
		frappe.throw(_("Kỳ này chưa tới."))
	to, mot = min(end, today), datetime.timedelta(days=1)
	return frappe._dict(key=key, kind=kind, start=start, end=end, to=to, running=end > today,
		prev=(truoc, start - mot if to == end else min(start - mot, truoc + (to - start))), last_year=(nam_truoc, shift(to, -12)))


def period_out(per) -> dict:
	"""Phần của kỳ được gửi ra màn hình."""
	return {"key": per.key, "kind": per.kind, "from": iso(per.start), "to": iso(per.to), "end": iso(per.end), "running": per.running}


def compare(per, so: str, first) -> dict:
	"""Kỳ để so: so = prev (kỳ trước) | year (cùng kỳ năm trước). first: ngày đầu của sổ; kỳ để so bắt đầu trước tháng đó, hay đã hết trước ngày đó, thì
	thiếu số, so là sai: has_data = False."""
	tu, den = per.last_year if so == "year" else per.prev
	return {"key": so, "from": tu, "to": den, "has_data": bool(first) and tu >= first.replace(day=1) and den >= first}


# ─── Danh mục tài khoản ──────────────────────────────────────────────────────
def _text(s) -> str:
	"""Bỏ dấu cách hai đầu và ký tự vô hình dính theo khi dán từ Word, Excel (gạch nối mềm, dấu cách không bề rộng); dấu tiếng Việt gõ rời khỏi chữ (bảng mã
	Unicode tổ hợp) thì ghép lại."""
	return "".join(c for c in unicodedata.normalize("NFC", cstr(s)) if unicodedata.category(c) != "Cf").strip()


def split_number(text) -> tuple[str, str]:
	"""'1121 - Vietcombank' → ('1121', 'Vietcombank'). Không mở đầu bằng số hiệu tài khoản → ('', nguyên chữ)."""
	text = _text(text)
	m = _NUMBER.match(text)
	if not m or m.group(1)[:3] not in LEVEL1 or len(m.group(1).replace(".", "")) > 8:
		return "", text
	return m.group(1), m.group(2).strip()


def _key(a) -> str:
	"""Mã băm của tài khoản, có cả giờ tạo tới phần triệu giây: chỉ băm tên thì từ tên đã che dò ngược ra số tài khoản ngân hàng được."""
	return hashlib.md5(f"{a.creation} {a.name}".encode()).hexdigest()[:10]


class Accounts(dict):
	"""{tên trên sổ cái: tài khoản}; mấy tên có thể ra cùng một tài khoản (_hide_people). Sổ cái ghi tên khác chữ hoa thường, dấu cách cuối (MariaDB coi là
	một, Python thì không), hay ghi một tài khoản không còn trong danh mục của công ty: tra vẫn ra, để số đó không biến mất khỏi báo cáo; tài khoản ấy không có
	khoá (ma) vì không có sổ để mở.

	duoi: phần cuối của tên trên sổ cái, vd " - HGC"; nguoi: {chữ đầu: [họ tên nhân viên]}, xem _hide_names."""
	duoi, nguoi = "", {}

	def __missing__(self, name):
		la = cstr(name)
		a = next((x for k, x in self.items() if k.casefold().rstrip() == la.casefold().rstrip()), None)
		if not a:
			so, ten = split_number(la.removesuffix(self.duoi))
			a = frappe._dict(name=la, parent_account=None, is_group=0, root_type=None, account_type=None, so=so,
				ten=_hide_names(cn.mask_account(ten), self.nguoi) or so, lop="", ma="", names=[la], dong=("other_asset", "other_payable", "other"))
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
	out.duoi = f" - {cstr(frappe.db.get_value('Company', comp, 'abbr'))}"
	for a in frappe.db.sql(
		f"""SELECT name, creation, account_name, account_number, parent_account, is_group, root_type, account_type, {cot} AS account_category
		FROM `tabAccount` WHERE company = %s ORDER BY lft, name""", comp, as_dict=True):
		so, le = split_number(a.account_number)
		trong_ten, ten = split_number(a.account_name)
		if so and trong_ten != so:
			ten = _text(a.account_name)
		so, cha = so or trong_ten, out.get(a.parent_account)
		tien = a.account_type in ("Cash", "Bank") or "11" in (so[:2], cha.lop[:2] if cha else "")
		if so and tien and (so[:2] not in ("11", "12") or len(so.replace(".", "")) > 6):
			so, ten = "", f"{ten} {so}"  # số tài khoản ở ngân hàng cũng có khi bắt đầu như số hiệu, vd 11223344: để trong tên thì được che
		a.lop = so.replace(".", "") or (cha.lop if cha else "")
		a.bac = len(so.replace(".", "")) or (cha.bac + 1 if cha else 0)  # số chữ số; không có số thì dưới tài khoản cha một bậc
		if le and not so and re.fullmatch(r"\d{1,5}", le):  # số ngắn của hệ thống tài khoản khác: chỉ để hiện
			so, le = le, ""
		if le:  # ô Account Number ghi thứ khác, vd số tài khoản ngân hàng: thêm vào tên (đã che) để hai tài khoản cùng tên còn phân biệt được
			ten = f"{ten} {le}"
		a.so, a.ten = so, cn.mask_account(ten) or so
		out[a.name] = a
	con = collections.defaultdict(list)
	for a in reversed(out.values()):  # nhóm không ghi số mà các con là 6421, 6427: nhóm ấy là 642
		so = [x for x in con[a.name] if x]
		if len(so) > 1 and not a.lop:
			a.lop = os.path.commonprefix(so)[:min(map(len, so)) - 1]
		con[a.parent_account].append(a.lop)
	viet = any(a.lop[:3] == "511" and a.root_type == "Income" for a in out.values())
	# Thông tư 133: 6421 là chi phí bán hàng, 6422 là chi phí quản lý, 1386 và 3386 là tiền cọc, ký quỹ
	tt133 = any(a.lop == "6421" and "bán hàng" in a.ten.lower() for a in out.values())
	dem = collections.Counter(a.so for a in out.values())
	for a in out.values():
		if not viet or (a.account_type in ("Cash", "Bank") and a.lop[:2] not in ("11", "12")):  # "711A 0123…" là số tài khoản ở ngân hàng, không phải 711
			a.lop = ""
		elif tt133:
			a.lop = {"6421": "641", "3386": "344"}.get(a.lop[:4], a.lop)
		a.ma = a.so if a.so and dem[a.so] == 1 else _key(a)
		a.names, a.dong = [a.name], _place(a)
	_hide_people(out)
	return out


def _hide_people(accs: Accounts) -> None:
	"""Tiền của một người không thành một tài khoản riêng: các tài khoản sau cộng vào tài khoản mẹ, tra tên nào cũng ra tài khoản mẹ.
	- con của 141, 334, vd "1411 - Tạm ứng Nguyễn Văn A"; 334 chỉ chia thành 3341, 3348 như hệ thống tài khoản thì để nguyên;
	- con của tài khoản mang tên lương, nhân viên (staff_name), vd 64211, 64212 của "6421 - Chi phí nhân viên quản lý";
	- tài khoản mang tên lương mà nằm dưới bậc bốn chữ số ("64281 - Lương thời vụ"), hay nói về một người ("6424 - Lương giám đốc", "Lương anh A"): khi đó mọi
	  tài khoản tên lương cùng mẹ cộng làm một, để số đó không phải của riêng ai. Mẹ thành "Chi phí quản lý, phần chi cho nhân viên".
	Mẹ thuộc dòng báo cáo khác, vd 6424 đứng cạnh 6421 ngay dưới nhóm "Chi phí", thì các tài khoản như thế cùng mẹ, cùng dòng cộng vào một tài khoản trong số đó.
	Ở mọi tài khoản, họ tên nhân viên trong tên được thay bằng chữ "nhân viên"; riêng ở các dòng mua bán thì chữ thay vào ấy không làm nó thành tài khoản lương
	(a.ban): có nhân viên tên Hà Giang thì "Doanh thu Hà Giang", "Siêu thị Hoàng Long" vẫn là doanh thu, là khách hàng."""
	cat = lambda x: {x, re.split(r"[(\[,;/_]|\s[-–]\s|\d", x)[0]}  # noqa: E731  "Nguyễn Văn A (LX)", "Nguyễn Văn A - Kho" cũng là Nguyễn Văn A
	# ERPNext ghép employee_name từ ba ô theo thứ tự Tên, Tên đệm, Họ: ai điền đúng từng ô thì họ tên bị ngược; ô Tên cũng hay ghi luôn cả họ tên
	nguoi = {" ".join(_fold(y).split()) for ten, nguoc, rieng in frappe.db.sql(
		"SELECT DISTINCT employee_name, CONCAT_WS(' ', last_name, middle_name, first_name), first_name FROM `tabEmployee`")
		for x in (ten, nguoc, rieng if cstr(rieng).count(" ") > 1 else "") for y in cat(_text(x))}
	accs.nguoi = collections.defaultdict(list)
	for x in nguoi:
		if " " in x:  # tên một chữ thì hay trùng với chữ thường
			accs.nguoi[x.split()[0]].append(x)
	for a in accs.values():
		goc, a.ten = " ".join(a.ten.split()), _hide_names(a.ten, accs.nguoi)
		a.mot_nguoi = a.ten != goc or _one_person(a.ten)
		a.ban = a.ten != goc and a.dong[0] in TRADE_LINES and not staff_name(goc)
	cha_cung = lambda a: accs[a.parent_account].dong == a.dong if a.parent_account in accs else False  # noqa: E731
	cua_nv = {ten for ten, a in accs.items() if a.dong[2] in ("wages", "advance") and a.lop[:3] != "353"}   # 353: quỹ khen thưởng, phúc lợi, không của riêng ai
	gop = {accs[x].parent_account for x in cua_nv if accs[x].so not in ("3341", "3348") and cha_cung(accs[x])}
	luong = {ten for ten, a in accs.items() if a.dong[2] not in ("wages", "advance") and _wage_account(a)}
	nho = {accs[x].parent_account for x in luong if accs[x].bac > 4 or accs[x].mot_nguoi}
	canh = collections.defaultdict(list)
	for ten, a in list(accs.items()):
		me = a.parent_account
		if me in luong and cha_cung(a):
			luong.add(ten)
		if cha_cung(a) and (me in gop or me in luong or (me in nho and ten in luong)):
			accs[ten] = cha = accs[me]
			cha.is_group = 0
			cha.names.append(ten)
			if ten in luong and not _wage_account(cha):
				cha.ten += ", phần chi cho nhân viên" if is_profit(a) and a.dong[0] not in INCOME_LINES else ", phần của nhân viên"
				cha.ban = False
		elif ten in luong or ten in cua_nv:
			canh[me, a.dong].append(a)
	for ds in canh.values():
		ds = [a for a in ds if not a.is_group]
		if any(a.mot_nguoi or (a.bac > 4 if a.name in luong else a.so not in ("3341", "3348")) for a in ds):
			chung = next((a for a in ds if not a.mot_nguoi), ds[0])
			if _one_person(chung.ten):
				chung.ten = "Các khoản cho nhân viên"
			for a in ds:
				if a is not chung:
					chung.names += a.names
					accs.update(dict.fromkeys(a.names, chung))


def _hide_names(ten: str, nguoi: dict) -> str:
	"""Thay họ tên nhân viên (nguoi: {chữ đầu: [họ tên dạng _fold]}) trong ten bằng chữ "nhân viên"."""
	goc = ten = " ".join(ten.split())
	doc = _fold(ten)
	for x in sorted((x for chu in set(doc.split()) for x in nguoi.get(chu, ())), key=len, reverse=True):  # tên dài trước
		for m in reversed(list(re.finditer(rf"(?<!\S){x}(?!\S)", doc)) if x in doc else []):
			# Tên hai chữ có khi là việc chứ không phải người, vd nhân viên tên "Bán Hàng": phải viết hoa cả hai chữ mới nhận
			if x.count(" ") > 1 or all(w[0].isupper() for w in ten[m.start():m.end()].split()):
				ten = f"{ten[:m.start()]}nhân viên{ten[m.end():]}"
				doc = _fold(ten)
	return ten if ten == goc else ten[0].upper() + ten[1:]


def who(ai) -> str:
	"""Đối tượng trên dòng sổ cái, viết một kiểu: MariaDB coi "KH-1" với "kh-1 " là một, câu này trả về kiểu này câu kia kiểu khác."""
	return cstr(ai).rstrip().casefold()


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
	if not so and a.root_type == "Asset" and (a.account_type == "Payable"  # không có số hiệu: tạm ứng, hoặc trả trước
		or a.account_type not in ("Cash", "Bank") and re.match(r"tạm ứng\b(?! (?:thuế|cổ tức)\b)", a.ten, re.I)):
		so = "331" if re.search(r"nhà cung cấp|người bán|\bncc\b|supplier|vendor", a.ten, re.I) else "141"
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


_STAFF_NAME = r"""\b((?<!chất\ )(?<!số\ )(?<!sản\ )(?<!khối\ )(?<!trọng\ )(?<!năng\ )(?<!định\ )(?<!dung\ )lương(?!\ khô\b|\ thực(?:$|\s*[,;/&()-]|\ (?:thực\ phẩm|và)\b))|tiền\ công|nhân\ công
	|nhân\ viên|nhân\ sự|công\ nhân|(?:cb)?c?nv|nv(?:ql|bh|kd|px|vp|sx|gh)|cán\ bộ|người\ lao\ động|nlđ|chi\ phí\ lao\ động|lao\ động\ (?:thời\ vụ|phổ\ thông)|nctt|nc\ trực\ tiếp
	|khen\ thưởng|tiền\ thưởng|thưởng\ (?:tết|lễ|nóng|kpi|tháng\ 13|cuối\ năm|năng\ suất)|phúc\ lợi|phụ\ cấp|thù\ lao|trợ\ cấp\ (?:thôi|mất)\ việc
	|ăn\ (?:giữa\ )?ca|tăng\ ca|(?:làm|cộng)\ thêm\ giờ|làm\ ngoài\ giờ
	|salary|salaries|wages?|payroll|employees?|staff|labou?r|bonus(?:es)?|remuneration)\b"""
# So không dấu: chức danh của một người; tiền thưởng, thù lao, tiền công trả cho khách, cho bên làm thuê
_BOSS = re.compile(r"""\b(giam\ doc | chu\ tich | hoi\ dong | lanh\ dao | dieu\ hanh | sep | hdqt | hdtv | bld | bdh | [bpt]{0,3}gd\w{0,2} | ke\ toan\ truong | ktt
	| truong\ phong | quan\ doc | thu\ (?:quy|ky) | directors? | managers? | boss | chairman | ceo | cfo | coo)\b""", re.I | re.X)
_OTHERS = re.compile(r"\b(dai ly|npp|nha phan phoi|khach hang|sieu thi|tien cong (gia cong|van chuyen))\b", re.I)
_SURE = re.compile(r"\b(luong|nhan (vien|su|cong)|cong nhan|cb?c?nv|nv\w{0,2}|can bo|nguoi lao dong)\b", re.I)


def _no_accent(s: str) -> str:
	return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).replace("đ", "d").replace("Đ", "D")


_STAFF_RE = tuple(re.compile(x, re.I | re.X) for x in (_STAFF_NAME, _no_accent(_STAFF_NAME)))
_CALLED = r"\b(?:ông|bà|anh|chị|cô|chú|bác|mrs?|ms|miss)(?:\.\s*|\s+)(?!(?:rịa|trưng)\b)(\w)"  # xưng hô rồi tới tên riêng, chữ đầu viết hoa
_CALLED_RE = tuple(re.compile(x, re.I) for x in (_CALLED, _no_accent(_CALLED)))
# Tên tài khoản gõ không dấu, viết hoa: "CHI PHI", "CO BAN", "BAC NINH" không phải là chị Phi, cô Ban, bác Ninh
_NOT_CALLED = re.compile(r"""\b(?:chi\ (?:phi|nhanh|tra|luong|thuong|tien|ho|khac|tiet|cho|cuc|bo|nop|mua|an|bao|phuc|tam)
	| co\ (?:ban|khi|dien|phan|dong|tuc|so|huu|quan|cau|dinh|mat|thue|hop) | chu\ (?:nhat|ky|xe|hang|ho) | bac\ (?:ninh|giang|kan|lieu|bo|luong|tho)
	| ba\ (?:dinh|vi|to|thang|ca|ngay))\b""", re.I | re.X)


def _one_person(ten: str) -> bool:
	"""Tên tài khoản lương nói về một người: một chức danh ("Lương giám đốc"), hay tên gọi ("Lương anh A")."""
	khong_dau = _no_accent(ten)
	go_khong_dau = khong_dau == ten
	return bool(_BOSS.search(khong_dau)) or any(m[1].isupper() for m in _CALLED_RE[go_khong_dau].finditer(_NOT_CALLED.sub("-", ten) if go_khong_dau else ten))


def staff_name(ten: str) -> bool:
	"""Tên tài khoản nói về lương, thưởng, tiền cho nhân viên. Tên gõ không dấu ("Chi phi luong") thì so không dấu, trừ "chat luong", "san luong"…; chỉ có chữ
	"thưởng", hay "tiền thưởng đại lý", "tiền công vận chuyển" thì không kể: đó là tiền của khách hàng, của bên làm thuê."""
	ten = " ".join(ten.split())
	khong_dau = _no_accent(ten)
	return bool(_STAFF_RE[khong_dau == ten].search(ten)) and not (_OTHERS.search(khong_dau) and not _SURE.search(khong_dau))


def staff(a, party_type: str) -> bool:
	"""Dòng ghi cho nhân viên: lương, thưởng, tạm ứng, hoàn chi. Chứng từ có dòng như thế không hiện riêng ở đâu cả, chỉ cộng theo ngày. Tạm ứng (141) là tiền
	của nhân viên cả khi không ghi tên ai: ERPNext không bắt ghi, sao kê ngân hàng nhập ở app Kế toán cũng không ghi được."""
	return party_type == "Employee" or a.dong[2] in ("wages", "advance") or _wage_account(a)


def _wage_account(a) -> bool:
	"""Tài khoản mang tên lương, nhân viên (staff_name); a.ban: xem _hide_people."""
	return a.dong[0] != "cash" and not a.ban and staff_name(a.ten)


def find(accs: Accounts, ma):
	"""Tài khoản chi tiết mang khoá ma (accounts). Tài khoản cha không có dòng nào trong sổ cái."""
	for a in accs.values():
		if a.ma and a.ma == cstr(ma) and not a.is_group:
			return a
	frappe.throw(_("Không tìm thấy tài khoản này."))


def names(accs: Accounts, chon) -> list:
	"""Tên trên sổ cái của các tài khoản chi tiết mà chon(tài khoản) đúng, để đặt sau IN."""
	return [ten for ten, a in accs.items() if not a.is_group and chon(a)] or [""]


def public(a) -> dict:
	"""Phần của một tài khoản được gửi ra màn hình."""
	return {"key": a.ma, "no": a.so, "name": a.ten}


def is_cash(a) -> bool:
	"""Tài khoản tiền, kể cả tài khoản số 111, 112, 113 mà trên ERPNext chưa đặt loại Cash, Bank."""
	return a.dong[0] == "cash" or a.account_type in ("Cash", "Bank")


def cash_accounts(accs: Accounts) -> list:
	"""Tài khoản tiền: các tài khoản ở màn Phải trả & quỹ và app Kế toán (loại Cash, Bank), và tiền đang chuyển (113): khách trả vào 113 rồi mới về ngân hàng
	thì vẫn là khách trả. App Kế toán chỉ tính riêng tiền mặt hay riêng ngân hàng thì không kể 113."""
	types = cn.cash_types()
	return [a for a in accs.values() if not a.is_group and (a.account_type in types or (a.dong[2] == "transfer" and len(types) > 1))]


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
	"""{(loại, số chứng từ, ngày): {tài khoản doanh thu, chi phí: (nợ, có)}}, theo thứ tự vào sổ: phần KẾT CHUYỂN cuối kỳ ghi trong kỳ, tức là chuyển số đã có
	sang tài khoản khác chứ không phải doanh thu hay chi phí mới. Đó là Period Closing Voucher và các phần khoá sổ (_parts, _closed) của bút toán. Phải đọc cả các
	tờ trước kỳ: có thấy tờ khoá sổ thì mới nhận ra tờ gỡ nó."""
	p = {"end": end, "moc": names(accs, lambda a: a.dong[0] in ("closing", "retained", "deduction"))}
	out = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0]))
	da = collections.defaultdict(lambda: collections.defaultdict(float))   # {ngày: {tài khoản: nợ − có đã kết chuyển sang 911, 421}}
	vao_so = {}   # {(loại, số chứng từ, ngày): giờ vào sổ}

	def ghi(loai, so, ngay, a, no, co):  # cộng thêm: mấy tài khoản con có thể đã là một tài khoản (_hide_people)
		if getdate(start) <= ngay <= getdate(end):
			out[(loai, so, ngay)][a.name][0] += no
			out[(loai, so, ngay)][a.name][1] += co
	for so, ngay, tk, no, co, luc in frappe.db.sql(
		f"""SELECT voucher_no, posting_date, account, SUM(debit), SUM(credit), MIN(creation) AS luc FROM `tabGL Entry`
		WHERE {scope(comp, p)} AND posting_date <= %(end)s AND voucher_type = 'Period Closing Voucher'
		GROUP BY voucher_no, posting_date, account ORDER BY luc""", p):
		vao_so.setdefault(("Period Closing Voucher", so, ngay), luc)
		if is_profit(accs[tk]):
			ghi("Period Closing Voucher", so, ngay, accs[tk], flt(no), flt(co))
			da[ngay][accs[tk].name] += flt(no) - flt(co)
	phieu, phan = collections.defaultdict(list), []
	for so, luc, ngay, tk, no, co in frappe.db.sql(
		f"""SELECT g.voucher_no, g.creation, g.posting_date, g.account, g.debit, g.credit
		FROM (SELECT DISTINCT voucher_no FROM `tabGL Entry` WHERE {scope(comp, p)} AND posting_date <= %(end)s AND voucher_type = 'Journal Entry'
			AND account IN %(moc)s) x
		STRAIGHT_JOIN `tabGL Entry` g ON g.voucher_type = 'Journal Entry' AND g.voucher_no = x.voucher_no
		WHERE {scope(comp, p, "g.")} ORDER BY g.creation, g.name""", p):
		vao_so.setdefault(("Journal Entry", so, ngay), luc)
		phieu[so].append((luc, ngay, accs[tk], flt(no), flt(co)))
	dao = {r[0] for r in frappe.db.sql("SELECT name FROM `tabJournal Entry` WHERE name IN %s AND IFNULL(reversal_of, '') != ''", (list(phieu) or [""],))}
	for goc, _luc, so in sorted((*ds[0][1::-1], so) for so, ds in phieu.items()):   # cùng ngày thì tờ vào sổ trước đứng trước
		phan += [(goc, so, *x) for x in _parts(phieu[so], so in dao)]
	dau = {}
	for goc, so, nhom, tat in sorted(phan, key=lambda x: (x[0], x[2] == "thêm")):   # … và phần chỉ ghi thêm thì xét sau các tờ khoá sổ cùng ngày
		for ngay, a, no, co in _closed(nhom, tat, dau, [x for ngay, x in da.items() if ngay <= goc]):
			ghi("Journal Entry", so, ngay, a, no, co)
			if nhom != "521":
				da[ngay][a.name] += no - co
	return dict(sorted(out.items(), key=lambda x: vao_so[x[0]]))


def _parts(ds: list, dao: bool) -> list:
	"""Các phần khoá sổ của một bút toán, mỗi phần xét như một tờ riêng: [(phần, [(ngày, ghi như tờ gốc?, tài khoản, nợ, có)] cộng theo tài khoản)]. Nợ, có là số
	đọc như tờ gốc: tờ lập bằng nút Reverse Journal Entry (dao) thì đọc ngược lại. ds: [(giờ, ngày, tài khoản, nợ, có)] theo thứ tự vào sổ.

	Kế toán hay gõ chung tờ khoá sổ với việc khác (khấu trừ thuế, hoàn nhập dự phòng, chia lãi…), nên cắt tờ ra từng việc (matters) rồi xếp:
	- "911": việc có 911, và việc đưa doanh thu, chi phí thẳng sang 4212 (lãi năm nay); "thêm": cũng thế nhưng chỉ ghi thêm doanh thu, chi phí;
	- "421": việc có doanh thu, chi phí với 421 khác;
	- "521": việc chỉ có 521 (531, 532) với 511, 512; cùng tờ mà "421" cũng ghi vào chính 511 ấy ("nợ 511, có 5213" rồi "nợ 4211, có 511") thì là một lần khoá hàng
	  trả lại: xét chung ở "421".
	Việc còn lại là số thật. Riêng doanh thu với chi phí mới tự cân nhau (khoá sổ mà đến giữa tờ thì hai bên vừa bằng nhau) là chưa xong việc.
	Huỷ một tờ khi site bật sổ cái bất biến (Enable Immutable Ledger) thì sổ có thêm đủ các dòng của nó ghi ngược, cùng số chứng từ, đề ngày huỷ, thứ tự lộn xộn:
	chỉ cắt nửa đầu, nửa sau theo đó mà lật lại."""
	nua, goc, theo = len(ds) // 2, ds[0][1], collections.defaultdict(dict)
	huy = ds[nua][1] if sorted((a.name, no, co) for _luc, _ngay, a, no, co in ds[:nua]) == sorted((a.name, co, no) for _luc, _ngay, a, no, co in ds[nua:]) else None
	thu = {*INCOME_LINES, "deduction"}
	do_dang = lambda viec: all(is_profit(d[0]) for d in viec) and {d[0].dong[0] in thu for d in viec} == {True, False}  # noqa: E731
	for viec in matters([(a, no, co, no - co, ngay) for _luc, ngay, a, no, co in (ds[:nua] if huy else ds)], do_dang):
		loai, nam_nay = {d[0].dong[0] for d in viec}, [d[0].lop[:4] == "4212" for d in viec if d[0].dong[0] == "retained"]
		if "closing" in loai or (nam_nay and loai & PROFIT_LINES):
			nhom = theo["911" if "closing" in loai or all(nam_nay) else "421"]
		elif loai == {"revenue", "deduction"}:
			nhom = theo["521"]
		else:
			continue
		for a, no, co, _x, ngay in viec:
			xuoi = (ngay == goc) != dao
			for khoa in ((ngay, xuoi), *([(huy, not xuoi)] if huy else [])):
				x = nhom.setdefault((*khoa, a.name), [*khoa, a, 0.0, 0.0])
				x[3], x[4] = x[3] + (no if xuoi else co), x[4] + (co if xuoi else no)
	doanh_thu = lambda nhom: {x[2].name for x in theo.get(nhom, {}).values() if x[2].dong[0] == "revenue"}  # noqa: E731
	if doanh_thu("521") & doanh_thu("421"):
		for khoa, x in theo.pop("521").items():
			y = theo["421"].setdefault(khoa, [*x[:3], 0.0, 0.0])
			y[3], y[4] = y[3] + x[3], y[4] + x[4]
	out = []
	for nhom, x in theo.items():
		tat = list(x.values())
		if nhom == "911" and all(is_profit(d[2]) or d[2].dong[0] in ("closing", "retained") for d in tat) and _taken(tat) < 0:
			nhom = "thêm"
		out.append((nhom, tat))
	return out


def _taken(tat: list) -> float:
	"""Bao nhiêu doanh thu, chi phí rời đi trong một phần (_parts) của bút toán; âm là ghi thêm."""
	return sum((no - co) * (1 if a.dong[0] in INCOME_LINES else -1) for _ngay, _xuoi, a, no, co in tat if is_profit(a))


def _closed(nhom: str, tat: list, dau: dict, da: list) -> list:
	"""[(ngày, tài khoản, nợ, có)] kết chuyển trong một phần (_parts) của bút toán. da: [{tài khoản: nợ − có}] đã kết chuyển mỗi ngày trước đó; dau: {_shape: các
	dòng của tờ lập đầu tiên}.
	- Có 911, hay thẳng với 4212: khoá sổ, hay gỡ khoá sổ. Chưa có tờ khoá sổ nào mà ghi thêm doanh thu, chi phí thì không gỡ gì cả: đó là số luỹ kế từ đầu năm,
	  đưa vào lúc bắt đầu dùng sổ.
	- Thẳng với 421 khác: "nợ 642, có 4211" là đưa số của năm trước vào chi phí năm nay, nên phải có dòng ghi ngược bên (có 642, nợ 511), ở chính nó hay ở tờ lập
	  đầu tiên trong các tờ có đúng những số ấy, ghi xuôi hay ghi ngược; hoặc nó lật lại đúng số đã kết chuyển trong một ngày: gỡ nhiều tờ bằng một tờ.
	- Có cả tài khoản khác: chỉ các dòng ghi ngược bên (_reading; tờ có đúng những số của một tờ lập trước, ghi xuôi hay ghi ngược, thì đọc theo tờ ấy). Có 621,
	  622, 627 mà trong đó có hàng tồn kho (154, 155) thì không kể: đó là chuyển chi phí sản xuất vào giá thành.
	- Chỉ có 521 với 511: "nợ 511, có 521" là đưa chiết khấu, hàng trả lại vào doanh thu thuần; ngược lại là gỡ tờ ấy, chưa có tờ nào như thế thì là số thật."""
	dong = [d[2:] for d in tat]
	loai, lai = {a.dong[0] for a, _no, _co in dong}, [(a, no - co) for a, no, co in dong if is_profit(a) and abs(no - co) > TINY]
	khac, xuoi, tron = loai - PROFIT_LINES - {"closing", "retained"}, True, ()
	if khac:
		cu = dau.setdefault(_shape(dong), dong)
		doc = _reading(cu)
		if not doc:
			return []
		so = {a.name: no - co for a, no, co in cu}
		xuoi, tron = doc[0] == (sum((no - co) * so[a.name] for a, no, co in dong) >= 0), doc[1]
	if nhom == "521":
		if any(co > TINY for a, _no, co in dong if a.dong[0] == "deduction"):
			dau.setdefault(_shape(dong), dong)
		elif _shape(dong) not in dau:
			return []
	elif nhom == "421":
		bot = {(a.dong[0] in INCOME_LINES) == (no > co) for a, no, co in dau.setdefault(_shape(dong), dong) if is_profit(a) and abs(no - co) > TINY}
		if bot == {False} and not any(all(abs(x.get(a.name, 0.0) + v) < 1 for a, v in lai) for x in da):
			return []
	elif not da and (nhom == "thêm" or not xuoi):
		return []
	out = []
	for ngay, goc, a, no, co in tat:
		if not is_profit(a):
			continue
		if khac and a.name not in tron:  # chỉ phần ghi ngược bên
			if a.dong[0] == "making" and "stock" in loai:
				continue
			no, co = (no, 0.0) if (a.dong[0] in INCOME_LINES) == xuoi else (0.0, co)
		if no or co:
			out.append((ngay, a, no, co) if goc else (ngay, a, co, no))
	return out


def _shape(dong: list) -> frozenset:
	"""Dấu vân tay của một tờ [(tài khoản, nợ, có)]: tài khoản nào bao nhiêu tiền, không kể ghi xuôi hay ghi ngược."""
	x = sorted((a.name, round(no - co)) for a, no, co in dong)
	return frozenset(max(x, [(tk, -v) for tk, v in x]))


def _reading(dong: list) -> tuple | None:
	"""Tờ [(tài khoản, nợ, có)] có 911, 421 lẫn với tài khoản khác: (đọc xuôi hay đọc ngược, các tài khoản kết chuyển trọn cả hai bên); None: tờ ấy không kết
	chuyển gì.

	Phần kết chuyển là doanh thu ghi nợ, chi phí ghi có (không kể chi phí sản xuất đem vào giá thành), và phải cân với 911, 421. 421 thì có khi chỉ một bên cân,
	bên kia là chia lãi, trích quỹ ngay trong tờ. Không cân thì đọc ngược lại: tờ gõ tay ghi ngược một tờ khoá sổ. Vẫn không cân thì kể thêm các tài khoản chỉ ghi
	ở bên thường ngày: tài khoản dư ngược, vd "nợ 6426, có 911" sau khi hoàn nhập dự phòng. Không cách nào cân (việc thật gõ xen vào, không cắt ra được) thì đọc
	xuôi, miễn là có 911, hay có 421 ở bên đối ứng đủ số ấy, hay chỗ lệch nhỏ hơn cả doanh thu lẫn chi phí rời đi: "nợ 331, có 6427, có 4211" là bớt chi phí thật.
	Không có doanh thu, chi phí nào rời đi thì chưa phải là cân: đảo tờ khoá sổ kiêm chia hết lãi thì 911, 421 cũng ghi hai bên bằng nhau."""
	loai, doi = {a.dong[0] for a, _no, _co in dong}, None
	for ca_du_nguoc in (False, True):
		for xuoi in (True, False):
			tong, no421, co421, tron, di = 0.0, 0.0, 0.0, set(), [0.0, 0.0]
			for a, no, co in dong:
				no, co = (no, co) if xuoi else (co, no)
				if a.dong[0] == "retained":
					no421, co421 = no421 + no, co421 + co
				elif a.dong[0] == "closing":
					tong += no - co
				elif is_profit(a) and not (a.dong[0] == "making" and "stock" in loai):
					bot = no if a.dong[0] in INCOME_LINES else -co
					if ca_du_nguoc and abs(bot) < TINY:
						tron.add(a.name)
						bot = no - co
					tong += bot
					di[a.dong[0] in INCOME_LINES] += abs(bot)
			lech = min(abs(tong + x) for x in (no421 - co421, no421 or -co421, -co421 or no421))
			if sum(di) > TINY and lech < 1:
				return xuoi, tron
			if doi is None:
				doi = "closing" in loai or (co421 if tong > 0 else no421) > abs(tong) - 1 or lech < min(di)
	return (True, ()) if doi else None


# ─── Khối tháng: cả sổ cái đọc một lượt ──────────────────────────────────────
def month_of(d) -> int:
	return d.year * 100 + d.month


def entries(comp: str, accs: Accounts, start, end) -> list:
	"""Sổ cái từ ngày start (None = từ đầu) đến hết ngày end, gộp theo tháng: [(tài khoản, loại đối tượng, đối tượng, tháng YYYYMM, 1 nếu là bút toán số dư
	đầu kỳ, nợ, có)].
	Chỉ tài khoản có thể dư hai bên (131, 331, 338…) mới tách theo đối tượng; ở đó tài khoản là tên trên sổ cái, chưa cộng vào tài khoản mẹ (_hide_people), vì
	mỗi tài khoản con có khi là của một người (sides)."""
	p = {"start": start, "end": end, "hai": names(accs, two_sided)}
	where = f"{scope(comp, p)} AND posting_date <= %(end)s" + (" AND posting_date >= %(start)s" if start else "")
	cot = "EXTRACT(YEAR_MONTH FROM posting_date) AS thang, IFNULL(is_opening, 'No') = 'Yes' AS mo, SUM(debit), SUM(credit) FROM `tabGL Entry`"
	out = [(accs[tk].name, "", "", cint(thang), cint(mo), flt(no), flt(co)) for tk, thang, mo, no, co in frappe.db.sql(
		f"SELECT account, {cot} WHERE {where} AND account NOT IN %(hai)s GROUP BY account, thang, mo", p)]
	return out + [(tk, loai, who(ai), cint(thang), cint(mo), flt(no), flt(co))
		for tk, loai, ai, thang, mo, no, co in frappe.db.sql(
		f"""SELECT account, IFNULL(party_type, '') AS loai, IFNULL(party, '') AS ai, {cot}
		WHERE {where} AND account IN %(hai)s GROUP BY account, loai, ai, thang, mo""", p)]


def closed_entries(ket: dict) -> list:
	"""[(tài khoản doanh thu / chi phí, tháng, nợ, có, số chứng từ)] của phần kết chuyển ket (closings)."""
	return [(tk, month_of(ngay), no, co, so) for (_loai, so, ngay), dong in ket.items() for tk, (no, co) in dong.items()]


def volume(accs: Accounts, tk: dict) -> float:
	"""Doanh thu thuần cộng chi phí của {tài khoản: có − nợ}. Hỏi kế toán đã kết chuyển được bao nhiêu phần của một tháng thì so số này, không so số lãi."""
	return sum(v if accs[x].dong[0] in INCOME_LINES or accs[x].dong[0] == "deduction" else -v for x, v in tk.items())


def cube(comp: str, accs: Accounts, today: datetime.date) -> dict:
	"""Cả sổ cái đến hết hôm nay, gộp theo tháng, nhớ tạm như mọi báo cáo: đổi tháng ở Báo cáo tài chính không phải đọc lại sổ cái, và số của các tháng luôn
	khớp nhau.

	{rows: entries, closed: closed_entries, part: {ngày: (rows, closed) từ đầu tháng đến hết ngày đó}, các ngày mà kỳ để so của kỳ đang chạy dừng giữa tháng,
	books: [(tháng, doanh thu và chi phí (volume) đã kết chuyển)], tờ khoá sổ đề mười ngày đầu tháng là khoá tháng trước, first: first_day, later: số chứng từ
	ghi ngày sau hôm nay}."""
	khoa = {"comp": comp, "today": str(today), "chart": chart(accs)}

	def build():
		p, ket, to = {"end": today}, closings(comp, accs, "1900-01-01", today), collections.defaultdict(list)
		for (loai, so, ngay), dong in ket.items():
			to[loai, so].append((ngay, {tk: no - co for tk, (no, co) in dong.items()}))
		books, con = collections.defaultdict(float), collections.defaultdict(list)   # con: {các dòng của tờ: [tháng của những tờ như thế còn hiệu lực]}
		for (ngay, dong), *huy in to.values():
			if huy:   # đã huỷ trên site bật sổ cái bất biến: sổ có hai ngày ghi ngược nhau, cùng số chứng từ
				continue
			thang, v = month_of(ngay - datetime.timedelta(days=10)), volume(accs, dong)
			xuoi, nguoc = (frozenset((tk, round(dau * x)) for tk, x in dong.items()) for dau in (1, -1))
			if con[nguoc]:   # lật lại đúng một tờ trước nó (nút Reverse, gõ tay): vào tháng của tờ ấy, dù đề ngày nào
				books[con[nguoc].pop()] += v
				continue
			if v < 0:   # gỡ mấy tờ bằng một tờ, gỡ một phần: tháng đã khoá đúng ngần ấy, không có thì tháng gần nhất đã khoá nhiều hơn
				du = [t for t in sorted(books, reverse=True) if books[t] > -v - 1]
				thang = next((t for t in du if books[t] < 1 - v), (du or [thang])[0])
			con[xuoi].append(thang)
			books[thang] += v
		chay = [period(k, today) for k in ("", f"{today.year}-q{(today.month + 2) // 3}", f"nam-{fy_range(today)['fy_start'].year}")]
		dung = {d for per in chay for d in (per.prev[1], per.last_year[1]) if d != month_end(d.year, d.month)}
		later = frappe.db.sql(f"SELECT COUNT(DISTINCT voucher_type, voucher_no) FROM `tabGL Entry` WHERE {scope(comp, p)} AND posting_date > %(end)s",
			p)[0][0]
		return {"rows": entries(comp, accs, None, today), "closed": closed_entries(ket), "books": list(books.items()), "first": iso(first_day(comp)),
			"later": cint(later),
			"part": {iso(d): (entries(comp, accs, d.replace(day=1), d), closed_entries({k: x for k, x in ket.items() if d.replace(day=1) <= k[2] <= d}))
				for d in dung}}
	return run_cached("so_cai.cube", khoa, build)


def chart(accs: Accounts) -> str:
	"""Dấu vân tay của danh mục tài khoản, nằm trong khoá của mọi bản nhớ tạm: kế toán đổi tên, đổi loại một tài khoản thì không ghép số nhớ theo danh mục cũ
	với danh mục mới. Gọi ngay sau accounts(): tra một tên lạ là danh mục có thêm tài khoản (Accounts.__missing__)."""
	return hashlib.md5(repr(sorted((ten, a.ma, a.so, a.ten, a.dong, a.account_type or "") for ten, a in accs.items())).encode()).hexdigest()


def forget(refresh) -> None:
	"""Bấm Làm mới ở bất cứ màn nào của Dòng tiền, Báo cáo tài chính: bỏ hết số nhớ tạm của cả hai, mọi kỳ. Đổi kỳ, đổi kỳ để so hay sang màn kia sau đó không
	thấy lại số cũ hơn số vừa đọc."""
	if cint(refresh):
		for ten in ("so_cai.cube", "dt.get_overview"):
			frappe.cache().delete_keys(f"{CACHE_PREFIX}{ten}:")


def part(cub: dict, first: int, end: datetime.date) -> tuple[list, list]:
	"""(rows, closed) của khối, từ tháng first (0 = từ đầu sổ) đến hết ngày end: hôm nay, một ngày cuối tháng, hay một ngày có trong cub["part"]."""
	last, do_dang = month_of(end), cub["part"].get(iso(end))
	rows, closed = [r for r in cub["rows"] if first <= r[3] <= last], [c for c in cub["closed"] if first <= c[1] <= last]
	return ([r for r in rows if r[3] < last] + do_dang[0], [c for c in closed if c[1] < last] + do_dang[1]) if do_dang else (rows, closed)


def sides(accs: Accounts, rows: list) -> list:
	"""[(dòng, tài khoản, loại đối tượng, đối tượng, nợ − có)] của các tài khoản có thể dư hai bên trong rows: mỗi đối tượng một số dư, cộng các tài khoản
	cùng cặp dòng (1311 với 1312);
	còn nợ mình thì sang tài sản, mình còn nợ thì sang nợ phải trả, không bù người này với người khác. Nhân viên, cổ đông ghi trên 131, 331 thì vào phải thu
	khác, phải trả khác.
	Dòng không ghi đối tượng thì mỗi tài khoản một số dư, tài khoản con đã cộng vào tài khoản mẹ (_hide_people) cũng vậy: "1411 - Tạm ứng Nguyễn Văn A" là của
	một người. Tài khoản khác 131, 331 (lương, tạm ứng, phải thu phải trả khác) mà dòng ghi đối tượng dòng không, vd tính lương ghi một số chung còn trả lương
	ghi tên từng người, thì cả tài khoản một số dư: tách ra sẽ thành vừa nợ lương vừa có người nợ lại."""
	hai = [r for r in rows if two_sided(accs[r[0]])]
	chung = {r[0] for r in hai if not r[2] and accs[r[0]].dong[0] not in ("receivable", "supplier_advance")}
	nhom = collections.defaultdict(lambda: collections.defaultdict(float))
	for tk, loai, ai, _thang, _mo, no, co in hai:
		ben_no, ben_co, _k = accs[tk].dong
		ai = "" if tk in chung else ai
		if ai and OWNER.get(ben_no, loai) != loai:
			ben_no, ben_co = "other_receivable", "other_payable"
		nhom[(ben_no, ben_co, loai, ai) if ai else (ben_no, ben_co, "", tk)][tk] += no - co
	return [(ben_no if sum(ds.values()) > 0 else ben_co, accs[tk].name, loai, ai if loai else "", v) for (ben_no, ben_co, loai, ai), ds in nhom.items()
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
def matters(dong: list, do_dang=lambda viec: False) -> list:
	"""Các việc trong một bút toán, mỗi việc là mấy dòng (tài khoản, loại đối tượng, đối tượng, nợ − có…) liền nhau: gõ xong việc này mới gõ việc khác, xong thì
	nợ bằng có, sổ cái giữ nguyên thứ tự gõ. Vd ghi nhận lương, trừ bảo hiểm, trả lương là ba việc, chỉ việc cuối dính tiền. Gõ hết các dòng nợ rồi mới tới các
	dòng có của mấy việc thì không tách được. ERPNext gộp các dòng cùng tài khoản (Accounts Settings, Merge Similar Account Heads) thì một dòng có cả nợ lẫn có:
	nợ, có của nó bằng nhau cũng chưa phải là xong một việc, dòng đối ứng còn ở sau, không có ở sau thì ở trước. do_dang(các dòng): còn trường hợp nào nợ đã bằng
	có mà vẫn dở dang như thế."""
	out, du = [[]], 0.0
	for d in dong:
		out[-1].append(d)
		du += d[3]
		if abs(du) < TINY and any(abs(x[3]) > TINY for x in out[-1]) and not do_dang(out[-1]):
			out.append([])
	cuoi = out.pop()
	return [*out[:-1], [*out[-1], *cuoi]] if out else [cuoi]


def voucher_lines(comp: str, accs: Accounts, keys: list, a=None) -> dict:
	"""{(loại, số chứng từ, ngày): [(tài khoản, loại đối tượng, đối tượng, nợ − có)]}: mọi dòng của các chứng từ keys, gộp theo tài khoản và đối tượng. a: bút
	toán gồm mấy việc (matters) thì chỉ những việc có ghi vào tài khoản a."""
	out, theo = {k: [] for k in keys}, collections.defaultdict(list)
	for loai, so, _ngay in keys:
		theo[loai].append(so)
	for loai, ds in theo.items():
		for i in range(0, len(ds), 500):
			p = {"loai": loai, "so": ds[i:i + 500]}
			for r in frappe.db.sql(
				f"""SELECT voucher_type, voucher_no, posting_date, account, IFNULL(party_type, ''), IFNULL(party, ''), SUM(debit) - SUM(credit) FROM `tabGL Entry`
				WHERE voucher_type = %(loai)s AND voucher_no IN %(so)s AND {scope(comp, p)}
				GROUP BY voucher_type, voucher_no, posting_date, account, IFNULL(party_type, ''), IFNULL(party, ''),
					IF(voucher_type = 'Journal Entry', name, '')
				ORDER BY MIN(creation), account""", p):
				if r[:3] in out:
					out[r[:3]].append((accs[r[3]], r[4], r[5], flt(r[6])))
	for k, ds in out.items():
		gop = collections.defaultdict(float)
		for viec in matters(ds) if a and k[0] == "Journal Entry" else [ds]:
			for d in viec if not a or any(x[0].name == a.name for x in viec) else ():
				gop[(d[0].name, *d[1:3])] += d[3]
		out[k] = [(accs[tk], loai, ai, v) for (tk, loai, ai), v in gop.items()]
	return out


def staff_vouchers(comp: str, accs: Accounts, a, start, end) -> dict:
	"""{(loại, số chứng từ, ngày): (nợ, có)} trên tài khoản a, của các chứng từ trong kỳ có dòng ghi cho nhân viên. Không kể bút toán khoá sổ (closings, chỉ gồm
	doanh thu, chi phí với 911, 421): chi phí nhân viên trên đó là số cộng cả tháng của tài khoản, báo cáo kết quả kinh doanh đã có. Tài khoản đã gộp
	(_hide_people) thì có khi tờ ấy chỉ khoá một phần của nó, vd lương giám đốc: tờ chỉ khoá một mình nó, hay trong tháng có mấy tờ cùng khoá nó, thì vẫn kể.
	Tờ khoá sổ gõ chung với việc khác thì chỉ xét những việc có ghi vào a (voucher_lines); lẫn một khoản lương thật mà không cắt ra được thì vẫn kể."""
	p = {"start": start, "end": end, "tk": a.names, "nv": names(accs, lambda x: staff(x, ""))}
	out = {(loai, so, ngay): (flt(no), flt(co)) for loai, so, ngay, no, co in frappe.db.sql(
		f"""SELECT g.voucher_type, g.voucher_no, g.posting_date, SUM(g.debit), SUM(g.credit)
		FROM (SELECT DISTINCT voucher_type, voucher_no FROM `tabGL Entry` WHERE {scope(comp, p)} AND posting_date BETWEEN %(start)s AND %(end)s
			AND (party_type = 'Employee' OR account IN %(nv)s)) x
		STRAIGHT_JOIN `tabGL Entry` g ON g.voucher_type = x.voucher_type AND g.voucher_no = x.voucher_no
		WHERE {scope(comp, p, "g.")} AND g.account IN %(tk)s AND g.posting_date BETWEEN %(start)s AND %(end)s AND IFNULL(g.is_opening, 'No') != 'Yes'
		GROUP BY g.voucher_type, g.voucher_no, g.posting_date""", p)}
	if out and a.dong[0] in ("closing", "retained"):
		ket = closings(comp, accs, start.replace(day=1), month_end(end.year, end.month))
		dem = collections.Counter((month_of(k[2]), tk) for k, ds in ket.items() for tk in ds)
		mot_phan = {k for k, ds in ket.items() for tk in ds if len(accs[tk].names) > 1 and (len(ds) == 1 or dem[month_of(k[2]), tk] > 1)}
		for k, lines in voucher_lines(comp, accs, [k for k in out if k in ket and k not in mot_phan], a).items():
			if all((is_profit(x) or x.dong[0] in ("closing", "retained")) and not ben for x, ben, _ai, _v in lines) and all(
				abs(v - ket[k][x.name][0] + ket[k][x.name][1]) < 1 for x, _ben, _ai, v in lines if staff(x, "")):
				del out[k]
	return out


def ledger(comp: str, a, start, end, most: int, largest=False) -> dict:
	"""Phát sinh của tài khoản a trong kỳ: {opening, debit, credit, vouchers: [((loại, số chứng từ, ngày), nợ, có)] mới nhất (largest: lớn nhất) trước, nhiều
	nhất `most`, cut: còn chứng từ nữa?}. Một lượt đọc cộng số theo ngày, rồi chỉ đọc chứng từ của các ngày cuối kỳ, đủ `most` thì thôi: tài khoản có hàng trăm
	nghìn dòng vẫn mở nhanh."""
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
	return {"opening": dau, "debit": sum(x[1] for x in ngay), "credit": sum(x[2] for x in ngay),
		"vouchers": [((loai, so, d), flt(no), flt(co)) for loai, so, d, no, co in ds[:most]], "cut": len(ds) > most}


def page_rows(dong: list, sign: int, closing: float, largest=False, only=None) -> tuple[list, list, bool]:
	"""Dòng của trang sổ. dong: [(ngày, chứng từ, nợ, có)] mới nhất trước; chứng từ None = cộng các chứng từ có dòng của nhân viên trong ngày. closing: số dư
	cuối kỳ theo chiều của tài khoản (sign 1: nợ − có, −1: có − nợ). only: [(tăng, giảm)] phần được hiện của từng dòng, không có gì thì bỏ dòng đó.

	→ ([{date, inc, dec, balance: số dư sau dòng đó, None khi xếp từ lớn, staff}], [chứng từ của từng dòng], còn dòng không hiện?)."""
	ra, du = [], closing
	for ngay, v, no, co in dong:
		tang, giam = (no, co) if sign > 0 else (co, no)
		ra.append(({"date": iso(ngay), "inc": money(tang), "dec": money(giam), "balance": None if largest else money(du), **({} if v else {"staff": True})},
			v))
		du -= tang - giam
	if only is not None:
		ra = [({**r, "inc": money(x[0]), "dec": money(x[1])}, v) for (r, v), x in zip(ra, only) if any(x)]
	if largest:
		ra.sort(key=lambda x: -max(x[0]["inc"], x[0]["dec"]))
	return [x[0] for x in ra[:MAX_ROWS]], [x[1] for x in ra[:MAX_ROWS]], len(ra) > MAX_ROWS


INVOICES = {"Sales Invoice": "customer", "POS Invoice": "customer", "Purchase Invoice": "supplier"}


def returns(docs) -> set:
	"""Những hoá đơn trả hàng trong các (loại, số chứng từ) docs."""
	tra = set()
	for loai in ("Sales Invoice", "Purchase Invoice"):
		so = sorted({x[1] for x in docs if x[0] == loai})
		tra |= {(loai, x) for i in range(0, len(so), 500)
			for x in frappe.get_all(loai, pluck="name", filters={"is_return": 1, "name": ["in", so[i:i + 500]]})}
	return tra


def fill_rows(a, rows: list, docs: list) -> None:
	"""Thêm vào từng dòng của trang sổ: kind, voucher, customer | supplier (chứng từ của một người) hoặc customers | suppliers (của mấy người), counter
	[{no, name, customer | supplier, amount, cash: true nếu là tài khoản tiền}] tài khoản đối ứng, counter_more: số dòng đối ứng không liệt kê. Phiếu chỉ ghi
	qua lại trên chính a thì amount có dấu: tăng > 0, giảm < 0. Người nào có tên trên chứng từ mà phần lớn số tiền không phải của người đó thì chỉ nêu ở dòng
	đối ứng của họ.
	docs[i] = (loại chứng từ, số chứng từ, [(tài khoản, loại đối tượng, đối tượng, nợ − có)] mọi dòng, các dòng đối ứng nếu đã biết, amount giữ nguyên dấu, chỉ
	nêu người có tên ở các dòng ấy | None) hoặc None (dòng cộng của nhân viên, để nguyên)."""
	tra = returns([d for d in docs if d])
	ten = party_names({(d[1], d[2]) for doc in docs if doc for d in doc[2]})
	for r, doc in zip(rows, docs):
		if not doc:
			continue
		loai, so, lines, biet = doc
		doi, ai = biet or _counters(a, lines), {(d[1], d[2]) for d in biet or lines if (d[1], d[2]) in ten}
		chinh = loai in INVOICES or not doi or doi[0][1:3] in ai or any(d[1:3] in ai for d in lines if d[0].name == a.name)
		mot, chieu = next(iter(ai)) if chinh and len(ai) == 1 else None, 1 if debit_side(a) else -1
		r.update(kind=kind(loai, (loai, so) in tra, lines), voucher=so,
			counter=[{"no": d[0].so, "name": d[0].ten, "amount": money(d[3] if biet else d[3] * chieu if d[0].name == a.name else abs(d[3])),
			**({d[1].lower(): ten[d[1:3]]} if d[1:3] in ten and not mot else {}), **({"cash": True} if d[0].dong[0] == "cash" else {})}
			for d in doi[:8]])
		if mot:
			r[mot[0].lower()] = ten[mot]
		elif chinh and len({x[0] for x in ai}) == 1:
			r[f"{next(iter(ai))[0].lower()}s"] = len(ai)
		if len(doi) > 8:
			r["counter_more"] = len(doi) - 8


def kind(loai: str, tra: bool, lines: list) -> str:
	"""Tên loại chứng từ; tra: hoá đơn trả hàng."""
	if loai == "Payment Entry":
		tien = [d[3] for d in lines if is_cash(d[0])]
		return "Phiếu chuyển tiền" if tien and min(tien) < 0 < max(tien) else "Phiếu thu" if sum(tien) > 0 else "Phiếu chi"
	return ("Hoá đơn trả hàng cho nhà cung cấp" if loai == "Purchase Invoice" else "Hoá đơn trả hàng") if tra else _label(loai)


def _counters(a, lines: list) -> list:
	"""Các dòng đối ứng với tài khoản a: ghi ngược bên với a; tài khoản nhiều tiền nhất trước, trong một tài khoản thì người nhiều tiền nhất trước. Phiếu chỉ
	ghi trên chính a: các đối tượng được chuyển qua lại. Rỗng: ghi có rồi ghi nợ lại đúng một người, hoặc chứng từ chỉ ghi một bên.
	Hoá đơn kiêm xuất kho ghi thêm nợ giá vốn, có hàng tồn kho bằng nhau: cặp ấy là chuyện riêng, không phải đối ứng của tiền hàng."""
	kho = [d for d in lines if d[0].dong[0] in ("stock", "cost")]
	if abs(sum(d[3] for d in kho)) < 1:
		lines = kho if a.dong[0] in ("stock", "cost") else [d for d in lines if d not in kho]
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

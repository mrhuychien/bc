# -*- coding: utf-8 -*-
"""Lịch sử bán hàng — đọc file "bảng phân tích bán hàng" của hệ thống cũ (khối RAW).

Hàm THUẦN: không import frappe, không đụng CSDL, không ghi gì. Bên gọi là bc.api.ls_nap.

File là trang HTML có đúng một khối `<script>const RAW={…};</script>` (đối tượng là JSON hợp lệ), hoặc file .json
chỉ chứa đối tượng đó (có hay không có BOM UTF-8). Các khoá của RAW:

  months            ["YYYY-MM", …] tăng dần, không lặp
  custs             tên khách (chuỗi, không trùng TỪNG KÝ TỰ — hai tên chỉ khác dấu / hoa thường là hai khách)
  cust_g, cust_t    từng khách: vị trí trong grps (nhóm khách cũ) / tinhs (tỉnh cũ)
  items             mã hàng (chuỗi, không trùng);  item_n tên hàng;  item_g vị trí trong nhoms (nhóm hàng cũ)
  item_ht           hộp / thùng (số ≥ 0; null hoặc không có khoá → 0)
  n                 số dòng số liệu
  F                 {mi, ci, ii, rev, hop, thung, ret}: mỗi dãy là MỘT chuỗi số nguyên hệ 36 cách nhau bằng dấu phẩy
  IC                số hoá đơn — không cần có, không đọc

Một dòng của F = tháng × khách × mã hàng. mi / ci / ii ghi theo ĐỘ LỆCH với dòng trước: dòng 0 ghi vị trí thật;
dòng sau: mi ≠ 0 → tháng += mi, ci và ii là vị trí thật; mi = 0 và ci ≠ 0 → khách += ci, ii là vị trí thật; còn lại
→ mã hàng += ii. rev = thực bán, ret = trả về ghi ÂM, đơn vị NGHÌN đồng; hop = hộp ròng; thung = thùng. Ra:

  sales (bán ra) = (rev − ret) × 1000      returns (trả về, số dương) = −ret × 1000      net = rev × 1000      (đồng)

Dòng có ret > 0 (trả về âm) vẫn giữ đúng phép tính, không ép về 0.

Quyết định của bộ đọc (đều có ca thử ở docs/verified/harness/test_ls_doc.py):

- "Khối RAW" = một đối tượng JSON mang ÍT NHẤT MỘT khoá bắt buộc ở bảng trên (mọi khoá trừ item_ht, IC). Đối tượng
  không mang khoá nào (`{}`, file JSON của việc khác) không phải khối RAW; khối thiếu MỘT SỐ khoá vẫn là khối RAW —
  giai_ma sẽ nêu tên khoá thiếu.
- Chữ bắt đầu bằng "{" (sau BOM / khoảng trắng) = file JSON trần: phải là ĐÚNG MỘT khối RAW, sau nó chỉ được là
  khoảng trắng — còn chữ khác (file bị nối) thì từ chối. Không tìm `const RAW =` bên trong file loại này.
- Còn lại = trang HTML / JS: tìm `const RAW =` (khoảng trắng tuỳ ý quanh dấu bằng) theo sau là một khối RAW; phần
  còn lại của trang (trước và sau khối) bỏ qua. `let` / `var` / `window.RAW` không nhận. Chỗ `const RAW =` không
  theo sau bởi một khối RAW (chuỗi, số, mảng, JSON hỏng / bị cắt, `{}` hay đối tượng khác hẳn — vd câu mẫu nằm trong
  một chuỗi hay một chú thích của trang) thì bỏ qua; có HAI khối RAW trở lên → từ chối (không đoán khối nào đúng);
  không có khối nào → "không thấy khối dữ liệu RAW".
- Khoá (tháng, khách, mã hàng) phải TĂNG CHẶT theo thứ tự file (file thật luôn như vậy) — độ lệch âm hoặc dòng
  lặp lại đều bị từ chối: đây chính là luật "không lặp tháng × khách × mã hàng".
- Số hệ 36: chỉ chữ số và chữ a–z THƯỜNG, dấu trừ ở đầu nếu âm, không dấu cộng, không khoảng trắng, không rỗng,
  dài tối đa 13 ký tự (int() của Python dễ dãi hơn: nhận cả "_", khoảng trắng, chữ số Unicode).
- File không có dòng nào (n = 0) bị từ chối: nạp nó chỉ có tác dụng xoá số đang có.
- Tháng chỉ nhận năm 1900–2099.
- Mọi lỗi là LoiFile (lớp con của ValueError), tiếng Việt, chỉ nêu KHOÁ và VỊ TRÍ (đếm từ 0, như chỉ số mảng trong
  file), KHÔNG BAO GIỜ trích một giá trị trong file — tên khách, mã hàng, con số đều không. ValueError khác của
  Python (có thể trích giá trị) không lọt ra ngoài hai hàm công khai.
"""

from __future__ import annotations

import json
import re

# Giới hạn (đặc tả §5.1)
GH_DONG = 2_000_000
GH_KHACH = 200_000
GH_MA = 50_000
GH_THANG = 600
DAI_TEN = 200  # customer_name / item_name: Data dài 200
DAI_MA = 140  # item_code, nhóm cũ, tỉnh cũ: Data mặc định 140
GH_SO = 10**12  # |tiền (đồng)|, |hộp|, |thùng| của một dòng phải nhỏ hơn mức này — cột decimal(21,9) chứa được

KHONG_THAY = "File không đúng: không thấy khối dữ liệu RAW của bảng phân tích cũ."

_KHOA = ("months", "custs", "cust_g", "cust_t", "items", "item_n", "item_g", "grps", "tinhs", "nhoms", "n", "F")
_KHOA_F = ("mi", "ci", "ii", "rev", "hop", "thung", "ret")
_MOC_RAW = re.compile(r"\bconst\s+RAW\s*=\s*")
_DAU_FILE = re.compile(r"[\ufeff\s]*")
_THANG = re.compile(r"(?:19|20)[0-9][0-9]-(?:0[1-9]|1[0-2])")
_MOT_SO = re.compile(r"-?[0-9a-z]{1,13}")
_DAY_SO = re.compile(r"-?[0-9a-z]{1,13}(?:,-?[0-9a-z]{1,13})*")


class LoiFile(ValueError):
	"""File nạp không đúng dạng. Thông báo chỉ nêu khoá và vị trí, không trích giá trị nào trong file."""


def _loi(y: str):
	raise LoiFile("File không đúng: " + y)


# ─── Tách khối RAW khỏi trang HTML / file JSON ───────────────────────────────
def tach_raw(text) -> dict:
	"""Chữ của cả file (str, hoặc bytes UTF-8) → đối tượng RAW (dict), CHƯA kiểm nội dung (việc của giai_ma).

	Nhận trang HTML chứa `const RAW={…}` hoặc file JSON trần; BOM ở đầu bỏ qua. Không phải file loại này → LoiFile
	"File không đúng: không thấy khối dữ liệu RAW của bảng phân tích cũ.".
	"""
	try:
		return _tach_raw(text)
	except LoiFile:
		raise
	except (ValueError, RecursionError):  # JSON hỏng / lồng quá sâu / bytes không phải UTF-8
		raise LoiFile(KHONG_THAY) from None


def _la_khoi_raw(obj) -> bool:
	"""Đối tượng JSON mang ít nhất một khoá bắt buộc của RAW (`{}` hay đối tượng của việc khác thì không)."""
	return isinstance(obj, dict) and any(k in obj for k in _KHOA)


def _tach_raw(text) -> dict:
	if isinstance(text, (bytes, bytearray, memoryview)):
		text = bytes(text).decode("utf-8")
	if not isinstance(text, str):
		raise LoiFile(KHONG_THAY)
	giai = json.JSONDecoder()
	dau = _DAU_FILE.match(text).end()
	if text[dau:dau + 1] == "{":  # file JSON trần: đúng một khối RAW
		obj, het = giai.raw_decode(text, dau)
		if not _la_khoi_raw(obj):
			raise LoiFile(KHONG_THAY)
		if text[het:].strip():
			_loi("sau khối dữ liệu còn nội dung khác (file JSON chỉ được chứa đúng một đối tượng).")
		return obj
	thay, pos = [], 0
	while True:
		m = _MOC_RAW.search(text, pos)
		if not m:
			break
		pos = m.end()
		try:
			obj, pos = giai.raw_decode(text, pos)  # đọc tiếp từ SAU đối tượng: chữ nằm trong nó không bị dò lại
		except (ValueError, RecursionError):
			continue  # sau dấu bằng không phải JSON trọn vẹn → không phải khối dữ liệu
		if _la_khoi_raw(obj):
			thay.append(obj)
	if not thay:
		raise LoiFile(KHONG_THAY)
	if len(thay) > 1:
		_loi("có hơn một khối dữ liệu RAW (const RAW = {…}) trong trang — không biết lấy khối nào.")
	return thay[0]


# ─── Kiểm từng phần ──────────────────────────────────────────────────────────
def _ds(raw: dict, khoa: str, toi_da: int | None = None, ten: str = "") -> list:
	v = raw[khoa]
	if not isinstance(v, list):
		_loi(f"khoá {khoa} phải là một danh sách.")
	if toi_da is not None and len(v) > toi_da:
		_loi(f"quá nhiều {ten} (khoá {khoa} có {len(v)}, tối đa {toi_da}).")
	return v


def _cung_dai(ds: list, khoa: str, goc: list, khoa_goc: str):
	if len(ds) != len(goc):
		_loi(f"{khoa} có {len(ds)} phần tử, {khoa_goc} có {len(goc)} (phải bằng nhau).")


def _chuoi(ds: list, khoa: str, dai: int):
	for k, s in enumerate(ds):
		if not isinstance(s, str):
			_loi(f"{khoa}[{k}] không phải là chuỗi.")
		if len(s) > dai:
			_loi(f"{khoa}[{k}] dài hơn {dai} ký tự.")
	try:
		"\x00".join(ds).encode("utf-8")
	except UnicodeEncodeError:
		# Nửa cặp surrogate (JSON "\ud800"): không ghi được vào CSDL, không trả được về trình duyệt
		for k, s in enumerate(ds):
			try:
				s.encode("utf-8")
			except UnicodeEncodeError:
				_loi(f"{khoa}[{k}] chứa ký tự không hợp lệ.")


def _khong_trung(ds: list, khoa: str, ten: str):
	thay: dict[str, int] = {}
	for k, s in enumerate(ds):
		if s in thay:
			_loi(f"{khoa}[{k}] trùng với {khoa}[{thay[s]}] ({ten} phải khác nhau).")
		thay[s] = k


def _chi_so(ds: list, khoa: str, dich: list, khoa_dich: str):
	n = len(dich)
	for k, v in enumerate(ds):
		if type(v) is not int:
			_loi(f"{khoa}[{k}] không phải số nguyên.")
		if not 0 <= v < n:
			_loi(f"{khoa}[{k}] chỉ ra ngoài danh sách {khoa_dich}.")


def _moi_thung(raw: dict, so_ma: int) -> list:
	"""item_ht: số hộp / thùng từng mã. Không có khoá hoặc null → 0 hết; từng phần tử null → 0."""
	v = raw.get("item_ht")
	if v is None:
		return [0] * so_ma
	if not isinstance(v, list):
		_loi("khoá item_ht phải là một danh sách.")
	if len(v) != so_ma:
		_loi(f"item_ht có {len(v)} phần tử, items có {so_ma} (phải bằng nhau).")
	ra = []
	for k, x in enumerate(v):
		if x is None:
			x = 0
		elif type(x) not in (int, float) or not 0 <= x < GH_SO:  # NaN / vô cực cũng rơi vào đây
			_loi(f"item_ht[{k}] phải là số không âm (hoặc để trống).")
		ra.append(x)
	return ra


def _doc_day(s: str, khoa: str) -> list:
	"""Một dãy của F: "a,-1z,0" → [10, -71, 0]. Kiểm cả dãy bằng MỘT lần so mẫu; chỉ khi sai mới dò từng số."""
	if not _DAY_SO.fullmatch(s):
		for k, t in enumerate(s.split(",")):
			if not _MOT_SO.fullmatch(t):
				_loi(f"F.{khoa}[{k}] không phải số hệ 36 hợp lệ (chỉ gồm chữ số và chữ a–z thường, số âm có dấu trừ"
					" ở đầu, tối đa 13 ký tự).")
		_loi(f"F.{khoa} không đọc được.")
	return [int(t, 36) for t in s.split(",")]


def _trong_gioi_han(ds: list, khoa: str, gh: int):
	if max(ds) >= gh or min(ds) <= -gh:
		k = next(k for k, v in enumerate(ds) if not -gh < v < gh)
		_loi(f"F.{khoa}[{k}] vượt giới hạn cho phép.")


# ─── Tháng bán đều (§3.1) — dùng chung cho số cũ và hoá đơn của hệ thống mới ────────────────────────────────
def _hai_trung_vi(ds: list):
	"""2 × trung vị của danh sách không rỗng — nhân đôi để khỏi chia (số phần tử chẵn: tổng hai số giữa)."""
	ds, h = sorted(ds), len(ds) // 2
	return 2 * ds[h] if len(ds) % 2 else ds[h - 1] + ds[h]


def thang_ban_deu(by_month: list) -> list:
	"""Các tháng BÁN ĐỀU, theo thứ tự của by_month = [{"month", "sales", "rows" (có thể không có)}]. Bán đều khi bán ra
	≥ 10 % trung vị bán ra theo tháng VÀ — khi phần tử có "rows" (số dòng của file cũ / số hoá đơn bán của hệ thống mới) —
	rows ≥ 10 % trung vị rows: một dòng, một hoá đơn dù TO tiền không làm nên một tháng bán đều. Hai trung vị đều chỉ
	tính trên các tháng có bán ra > 0; không có tháng nào như vậy → []. So không chia: 20 × số ≥ 2 × trung vị.

	Mốc gợi ý = tháng CUỐI bán đều của số cũ; hệ thống bắt đầu bán đều từ tháng nào: thang_dau_deu()."""
	duong = [x for x in by_month if x["sales"] > 0]
	if not duong:
		return []
	tien = _hai_trung_vi([x["sales"] for x in duong])
	dem = [x["rows"] for x in duong if x.get("rows") is not None]
	dong = _hai_trung_vi(dem) if dem else 0
	return [x["month"] for x in by_month if 20 * x["sales"] >= tien
		and (x.get("rows") is None or 20 * x["rows"] >= dong)]


def _thang_ke(a: str, b: str) -> bool:
	"""Tháng b ("YYYY-MM") đứng ngay sau tháng a trên lịch."""
	return int(b[:4]) * 12 + int(b[5:7]) == int(a[:4]) * 12 + int(a[5:7]) + 1


def thang_dau_deu(by_month: list, moi: bool = False) -> str | None:
	"""Tháng một hệ thống BẮT ĐẦU bán đều = tháng đầu của dải đầu tiên có ít nhất HAI tháng bán đều (thang_ban_deu) liền
	nhau theo lịch. Một tháng bán đều đứng riêng (dòng ghi sai ngày, tháng chạy thử) không mở đầu gì: coi nó là tháng đầu
	thì mọi tháng trống sau nó thành "đủ số, bán 0 đồng".

	Không có dải nào như vậy → tháng bán đều ĐẦU tiên; moi=True (hệ thống đang chạy, có thể vừa bắt đầu tháng trước) →
	tháng bán đều CUỐI cùng. Không có tháng bán đều nào → None."""
	deu = sorted(thang_ban_deu(by_month))
	for a, b in zip(deu, deu[1:]):
		if _thang_ke(a, b):
			return a
	return deu[-1 if moi else 0] if deu else None


# ─── Giải mã ─────────────────────────────────────────────────────────────────
def giai_ma(raw) -> dict:
	"""Đối tượng RAW → dữ liệu đã kiểm, tiền tính bằng ĐỒNG (số nguyên):

	{months: ["YYYY-MM", …],
	 customers: [{name, group, province}],                # đúng thứ tự file; group / province = nhãn cũ
	 items: [{code, name, group, per_carton}],
	 facts: [(mi, ci, ii, sales, returns, qty, cartons)],  # mi / ci / ii = vị trí THẬT trong months / customers / items
	 totals: {rows, sales, returns, net, qty, cartons},
	 by_month: [{month, sales, returns, net, qty, rows}],  # MỖI tháng của months một phần tử (tháng trống: rows 0)
	 suggested_cutover: "YYYY-MM" | None}                  # None khi không tháng nào có bán ra > 0

	Sai chỗ nào → LoiFile nêu khoá và vị trí (đếm từ 0), không trích giá trị.
	"""
	try:
		return _giai_ma(raw)
	except LoiFile:
		raise
	except ValueError:  # phòng hờ: thông báo ValueError của Python có thể trích giá trị trong file
		raise LoiFile("File không đúng: dữ liệu không đọc được.") from None


def _giai_ma(raw) -> dict:
	if not isinstance(raw, dict):
		raise LoiFile(KHONG_THAY)
	thieu = [k for k in _KHOA if k not in raw]
	if thieu:
		_loi("thiếu khoá " + ", ".join(thieu) + ".")

	# ── Danh mục ──
	months = _ds(raw, "months", GH_THANG, "tháng")
	custs = _ds(raw, "custs", GH_KHACH, "khách hàng")
	items = _ds(raw, "items", GH_MA, "mã hàng")
	cust_g, cust_t = _ds(raw, "cust_g"), _ds(raw, "cust_t")
	item_n, item_g = _ds(raw, "item_n"), _ds(raw, "item_g")
	grps, tinhs, nhoms = _ds(raw, "grps"), _ds(raw, "tinhs"), _ds(raw, "nhoms")
	_cung_dai(cust_g, "cust_g", custs, "custs")
	_cung_dai(cust_t, "cust_t", custs, "custs")
	_cung_dai(item_n, "item_n", items, "items")
	_cung_dai(item_g, "item_g", items, "items")
	for k, t in enumerate(months):
		if not isinstance(t, str) or not _THANG.fullmatch(t):
			_loi(f"months[{k}] không đúng dạng YYYY-MM.")
		if k and t <= months[k - 1]:
			_loi(f"months[{k}] không lớn hơn months[{k - 1}] (tháng phải tăng dần, không lặp).")
	_chuoi(custs, "custs", DAI_TEN)
	_chuoi(items, "items", DAI_MA)
	_chuoi(item_n, "item_n", DAI_TEN)
	_chuoi(grps, "grps", DAI_MA)
	_chuoi(tinhs, "tinhs", DAI_MA)
	_chuoi(nhoms, "nhoms", DAI_MA)
	_khong_trung(custs, "custs", "tên khách hàng")
	_khong_trung(items, "items", "mã hàng")
	_chi_so(cust_g, "cust_g", grps, "grps")
	_chi_so(cust_t, "cust_t", tinhs, "tinhs")
	_chi_so(item_g, "item_g", nhoms, "nhoms")
	moi_thung = _moi_thung(raw, len(items))

	# ── Số liệu: bảy dãy cùng số phần tử = n ──
	n = raw["n"]
	if type(n) is not int:
		_loi("khoá n phải là số nguyên.")
	if n < 1:
		_loi("file không có dòng số liệu nào (n phải lớn hơn 0).")
	if n > GH_DONG:
		_loi(f"quá nhiều dòng số liệu (tối đa {GH_DONG}).")
	F = raw["F"]
	if not isinstance(F, dict):
		_loi("khoá F phải là một đối tượng gồm " + ", ".join(_KHOA_F) + ".")
	thieu = [k for k in _KHOA_F if k not in F]
	if thieu:
		_loi("F thiếu khoá " + ", ".join(thieu) + ".")
	so = {}
	for khoa in _KHOA_F:
		if not isinstance(F[khoa], str):
			_loi(f"F.{khoa} phải là một chuỗi số hệ 36 cách nhau bằng dấu phẩy.")
		so[khoa] = F[khoa].count(",") + 1
		if so[khoa] != so["mi"]:
			_loi(f"F.{khoa} có {so[khoa]} giá trị, F.mi có {so['mi']} (bảy dãy của F phải dài bằng nhau).")
	if so["mi"] != n:
		_loi(f"n không bằng số dòng của F (F có {so['mi']} dòng).")
	d_mi, d_ci, d_ii = _doc_day(F["mi"], "mi"), _doc_day(F["ci"], "ci"), _doc_day(F["ii"], "ii")
	rev, ret = _doc_day(F["rev"], "rev"), _doc_day(F["ret"], "ret")
	hop, thung = _doc_day(F["hop"], "hop"), _doc_day(F["thung"], "thung")
	_trong_gioi_han(rev, "rev", GH_SO // 1000)
	_trong_gioi_han(ret, "ret", GH_SO // 1000)
	_trong_gioi_han(hop, "hop", GH_SO)
	_trong_gioi_han(thung, "thung", GH_SO)
	ban = [(r - t) * 1000 for r, t in zip(rev, ret)]
	if max(ban) >= GH_SO or min(ban) <= -GH_SO:
		k = next(k for k, v in enumerate(ban) if not -GH_SO < v < GH_SO)
		_loi(f"F.rev[{k}] trừ F.ret[{k}] vượt giới hạn cho phép.")
	tra = [-t * 1000 for t in ret]

	# ── Bỏ độ lệch: khoá (tháng, khách, mã) phải tăng chặt ──
	so_thang, so_khach, so_ma = len(months), len(custs), len(items)
	c_m, c_c, c_i = [0] * n, [0] * n, [0] * n
	dau_thang = []  # (vị trí tháng, dòng đầu của tháng)
	m = c = i = 0
	for k in range(n):
		dm, dc, di = d_mi[k], d_ci[k], d_ii[k]
		if k == 0 or dm > 0:
			m = dm if k == 0 else m + dm
			c, i = dc, di
			if not 0 <= m < so_thang:
				_loi(f"F.mi[{k}] chỉ ra ngoài danh sách months.")
			if not 0 <= c < so_khach:
				_loi(f"F.ci[{k}] chỉ ra ngoài danh sách custs.")
			dau_thang.append((m, k))
		elif dm < 0:
			_loi(f"F.mi[{k}] âm: các dòng phải xếp theo tháng tăng dần.")
		elif dc > 0:
			c += dc
			i = di
			if c >= so_khach:
				_loi(f"F.ci[{k}] chỉ ra ngoài danh sách custs.")
		elif dc < 0:
			_loi(f"F.ci[{k}] âm: trong một tháng các dòng phải xếp theo khách hàng tăng dần.")
		elif di > 0:
			i += di
		else:
			_loi(f"F.ii[{k}] không dương: dòng {k} lặp lại tháng × khách hàng × mã hàng của dòng trước"
				" (hoặc xếp lùi).")
		if not 0 <= i < so_ma:
			_loi(f"F.ii[{k}] chỉ ra ngoài danh sách items.")
		c_m[k], c_c[k], c_i[k] = m, c, i

	# ── Kết quả ──
	khoang = {mi: (a, b) for (mi, a), (_mj, b) in zip(dau_thang, dau_thang[1:] + [(None, n)])}
	by_month = []
	for q, t in enumerate(months):
		a, b = khoang.get(q, (0, 0))
		s, r = sum(ban[a:b]), sum(tra[a:b])
		by_month.append({"month": t, "sales": s, "returns": r, "net": s - r, "qty": sum(hop[a:b]), "rows": b - a})
	s, r = sum(ban), sum(tra)
	return {
		"months": list(months),
		"customers": [{"name": ten, "group": grps[g], "province": tinhs[t]}
			for ten, g, t in zip(custs, cust_g, cust_t)],
		"items": [{"code": ma, "name": ten, "group": nhoms[g], "per_carton": ht}
			for ma, ten, g, ht in zip(items, item_n, item_g, moi_thung)],
		"facts": list(zip(c_m, c_c, c_i, ban, tra, hop, thung)),
		"totals": {"rows": n, "sales": s, "returns": r, "net": s - r, "qty": sum(hop), "cartons": sum(thung)},
		"by_month": by_month,
		"suggested_cutover": (thang_ban_deu(by_month) or [None])[-1],
	}

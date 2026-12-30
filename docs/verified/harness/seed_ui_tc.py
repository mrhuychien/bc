"""Seed cho kiểm giao diện Dòng tiền, Báo cáo tài chính (ui_tc.mjs): #/dong-tien, #/bao-cao-tai-chinh và các trang trong của chúng. Số trên màn được so với chính API
nên ở đây chỉ cần đủ TÌNH HUỐNG, mọi tên và số đều bịa. Hôm nay giả 27/10/2026; công ty HGC; đơn vị của các hàm dưới: triệu đồng.

BC_TEST_DB=bc_test_tc_ui python3 -B seed_ui_tc.py [trong | moi | lech]

- Hệ thống tài khoản Việt Nam, số nằm đầu tên ("1111 - Tiền mặt văn phòng"), có tài khoản cha. Bảy tài khoản tiền: hai tài khoản ở cùng một ngân hàng, một tên rất
  dài, các tên có số tài khoản (phải che), quỹ showroom đang âm, một quỹ không có số nào (không được hiện).
- Sổ bắt đầu bằng số dư đầu kỳ ngày 31/05/2025 (is_opening), chứng từ đầu tiên tháng 6/2025: năm tài chính 2025 so với năm trước là thiếu số.
- Mỗi tháng: bán chịu cho 40 khách, bán lẻ thu tiền mặt, thu nợ qua ba ngân hàng, mua chịu của 12 nhà cung cấp, trả tiền, lương (334), tạm ứng (141 có tài khoản con
  mang họ tên từng người, đối tượng Employee), thuế, vay, lãi vay, khấu hao, chi phí. Kết chuyển qua 911 cuối mỗi tháng đến hết 9/2026. Tháng 2/2026 lỗ. Tháng 10/2026 chưa có lương, khấu hao: màn Kết
  quả kinh doanh phải nói rõ còn thiếu 6421, 6424.
- Riêng 10/2026: khách trả thừa, tên khách có HTML, góp vốn, gửi có kỳ hạn, tiền đang chuyển chưa tới nơi (113), hoá đơn khách trả ngay vào hai ngân hàng, phiếu thu
  của mười khách, bút toán chuyển nợ giữa hai khách, hàng trả lại, một ngày có 64 phiếu thu vào cùng một tài khoản, hai chứng từ ghi ngày 30/10 (sau hôm nay).
trong: chưa có chứng từ nào. moi: chỉ có tháng 10/2026, không có số dư đầu kỳ. lech: sổ còn nhiều chỗ chưa ổn: hai chứng từ chỉ ghi một bên, số dư ban đầu chưa cân (tài khoản
tạm), một tài khoản ngân hàng chưa đặt loại Bank (có tiền chuyển sang và chuyển về), tài khoản gửi có kỳ hạn lại đặt loại Bank, tháng 9/2026 chưa khoá sổ, chi phí sản xuất
chung chưa vào giá thành ở tháng 8 và 10/2026, tháng 3/2026 lỗ ít hơn tháng 2, tháng 4/2026 được giảm thuế, trả quá số vay, chia lãi quá số vốn đang có.
"""
import calendar
import random
import sys
from datetime import date

from seed import bc_settings, insert, reset, single

M, C, HOM_NAY = 1_000_000, "HGC", date(2026, 10, 27)
TEN_HTML = "Đại lý thử <img src=x onerror=window.__xss=1>"
TEN_DAI = "Công ty cổ phần sản xuất và thương mại bao bì giấy thử nghiệm có tên rất dài ở khu công nghiệp xa nhất"
BANK_DAI = "Ngân hàng Thử B chi nhánh khu công nghiệp phía Đông, nhận tiền các chuỗi siêu thị 1903 5544 3322 11"

# (số, tên, gốc, loại); loại None: tài khoản cha.
TK = [
	("111", "Tiền mặt", "Asset", None), ("1111", "Tiền mặt văn phòng", "Asset", "Cash"), ("1112", "Tiền mặt showroom Phố Thử", "Asset", "Cash"),
	("1113", "Tiền mặt kho cũ", "Asset", "Cash"), ("112", "Tiền gửi ngân hàng", "Asset", None), ("1121", "Ngân hàng Thử A 0099887766554", "Asset", "Bank"),
	("1122", "Ngân hàng Thử A 0099887700112", "Asset", "Bank"), ("1123", BANK_DAI, "Asset", "Bank"), ("1124", "Ngân hàng Thử C 21510001234567", "Asset", "Bank"),
	("1125", "Ngân hàng Thử D 0451000998877", "Asset", ""),
	("113", "Tiền đang chuyển", "Asset", ""), ("1281", "Tiền gửi có kỳ hạn", "Asset", ""), ("131", "Phải thu của khách hàng", "Asset", "Receivable"),
	("1331", "Thuế GTGT được khấu trừ", "Asset", "Tax"), ("141", "Tạm ứng", "Asset", None),
	("1411", "Tạm ứng Nguyễn Văn Bịa", "Asset", ""), ("1412", "Tạm ứng Trần Thị Bịa", "Asset", ""), ("152", "Nguyên liệu, vật liệu", "Asset", "Stock"),
	("154", "Chi phí sản xuất dở dang", "Asset", ""), ("155", "Thành phẩm", "Asset", "Stock"), ("211", "Tài sản cố định hữu hình", "Asset", "Fixed Asset"),
	("2141", "Hao mòn tài sản cố định", "Asset", "Accumulated Depreciation"), ("242", "Chi phí trả trước", "Asset", ""),
	("331", "Phải trả cho người bán", "Liability", "Payable"), ("33311", "Thuế GTGT đầu ra", "Liability", "Tax"),
	("3334", "Thuế thu nhập doanh nghiệp", "Liability", "Tax"), ("334", "Phải trả người lao động", "Liability", ""), ("3383", "Bảo hiểm xã hội", "Liability", ""),
	("3388", "Phải trả, phải nộp khác", "Liability", ""), ("341", "Vay ngân hàng", "Liability", ""), ("411", "Vốn đầu tư của chủ sở hữu", "Equity", "Equity"), ("421", "Lợi nhuận sau thuế chưa phân phối", "Equity", None),
	("4211", "Lợi nhuận năm trước", "Equity", ""), ("4212", "Lợi nhuận năm nay", "Equity", ""), ("511", "Doanh thu bán hàng", "Income", "Income Account"),
	("515", "Doanh thu hoạt động tài chính", "Income", ""), ("521", "Các khoản giảm trừ doanh thu", "Income", None), ("5211", "Chiết khấu thương mại", "Income", ""),
	("5213", "Hàng bán bị trả lại", "Income", ""), ("711", "Thu nhập khác", "Income", ""), ("627", "Chi phí sản xuất chung", "Expense", ""), ("632", "Giá vốn hàng bán", "Expense", "Cost of Goods Sold"),
	("635", "Chi phí tài chính", "Expense", ""), ("641", "Chi phí bán hàng", "Expense", None), ("6411", "Chi phí bán hàng MT", "Expense", ""),
	("6412", "Chi phí bán hàng GT", "Expense", ""), ("642", "Chi phí quản lý", "Expense", ""), ("6421", "Chi phí nhân viên quản lý", "Expense", ""),
	("6424", "Khấu hao, phân bổ chi phí trả trước", "Expense", ""), ("811", "Chi phí khác", "Expense", ""),
	("8211", "Chi phí thuế thu nhập doanh nghiệp", "Expense", ""), ("911", "Xác định kết quả kinh doanh", "Expense", ""), ("9999", "Số dư ban đầu tạm", "Equity", "Temporary"),
]
TEN = {so: f"{so} - {ten} - HGC" for so, ten, *_x in TK}
GOC = {"Asset": "Tài sản", "Liability": "Nợ phải trả", "Equity": "Vốn chủ sở hữu", "Income": "Doanh thu", "Expense": "Chi phí"}
LAI_LO = [so for so, _t, g, loai in TK if g in ("Income", "Expense") and loai is not None and so != "911"]
KH = [(f"KH-{i:02d}", f"Đại lý thử {i:02d}") for i in range(1, 39)] + [("KH-39", TEN_HTML), ("KH-40", "Siêu thị thử")]
NCC = [("NCC-01", TEN_DAI)] + [(f"NCC-{i:02d}", f"Nhà cung cấp thử {i:02d}") for i in range(2, 13)]
MUA_VU = {1: 1.5, 2: .3, 3: .8, 4: .85, 5: .8, 6: .8, 7: .85, 8: .95, 9: 1.0, 10: 1.1, 11: 1.2, 12: 1.45}

R = random.Random(2026)
KHONG_KHOA = set()   # (năm, tháng) không có bút toán kết chuyển
dem, dong_gl = {}, [0]
du = {}   # {(tài khoản, đối tượng | None): nợ − có}: trả nợ theo số đang nợ, chi không quá số đang có, kết chuyển đúng số


def so_phieu(dau: str) -> str:
	dem[dau] = dem.get(dau, 0) + 1
	return f"{dau}-{dem[dau]:05d}"


def ghi(loai, so, ngay, *dong, mo="No", huy=0, mot_ben=False):
	"""Một chứng từ. dong: (tài khoản, nợ, có[, loại đối tượng, đối tượng]). Phần lẻ do làm tròn vào dòng lớn nhất; mot_ben: cố ý chỉ ghi một bên."""
	dong = [[tk, round(no, 3), round(co, 3), *ai] for tk, no, co, *ai in dong if round(no, 3) or round(co, 3)]
	if not so.startswith(("KC-", "JV-DAU")) and any(x[0] in ("334", "6421") or "Employee" in x for x in dong):
		so = f"NV-{so}"   # số chứng từ có dòng của nhân viên: bộ kiểm soi xem có lọt ra màn không
	le = round(sum(x[1] - x[2] for x in dong), 3)
	assert mot_ben or abs(le) < .01, (so, le)
	if le and not mot_ben:
		lon = max(dong, key=lambda x: x[1] + x[2])
		i = 1 if lon[1] else 2
		lon[i] = round(lon[i] + (-le if i == 1 else le), 3)
	for tk, no, co, *ai in dong:
		dong_gl[0] += 1
		i = dong_gl[0]
		for khoa in {(tk, None), (tk, ai[1] if ai else None)}:
			du[khoa] = round(du.get(khoa, 0) + (0 if huy else no - co), 3)
		insert("GL Entry", posting_date=str(ngay), account=TEN[tk], debit=round(no * M), credit=round(co * M), voucher_type=loai, voucher_no=so, company=C,
			party_type=ai[0] if ai else None, party=ai[1] if ai else None, is_opening=mo, is_cancelled=huy, creation=f"{ngay} {8 + i // 3600 % 12:02d}:{i // 60 % 60:02d}:{i % 60:02d}")


def jv(ngay, *dong, so=None, **k):
	ghi("Journal Entry", so or so_phieu("JV"), ngay, *dong, **k)


def khach(i):
	return "Customer", KH[i % len(KH)][0]


def ncc(i):
	return "Supplier", NCC[i % len(NCC)][0]


def nv(i):
	return "Employee", f"HR-EMP-{i % 30 + 1:05d}"


def s(lo, hi):
	return round(R.uniform(lo, hi), 3)


def tu_dau(tien):
	"""Tài khoản ngân hàng đủ tiền để chi."""
	return next((tk for tk in ("1121", "1123", "1122") if du.get((tk, None), 0) > tien + 50), "1121")


def danh_muc(kieu=""):
	i, cha = 0, {}
	for goc, ten in GOC.items():
		loai_bc = "Balance Sheet" if goc in ("Asset", "Liability", "Equity") else "Profit and Loss"
		i += 1
		insert("Account", name=f"{ten} - HGC", account_name=ten, company=C, is_group=1, root_type=goc, report_type=loai_bc, lft=i, rgt=i)
		for so, t, g, loai in TK:
			if g != goc:
				continue
			i += 1
			insert("Account", name=TEN[so], account_name=f"{so} - {t}", company=C, is_group=int(loai is None), root_type=g,
				account_type="Bank" if kieu == "lech" and so == "1281" else loai or "",
				parent_account=cha.get(so[:3], f"{ten} - HGC"), report_type=loai_bc, lft=i, rgt=i)
			if loai is None:
				cha[so] = TEN[so]
	for ma, ten in KH:
		insert("Customer", name=ma, customer_name=ten, customer_group="NPP")
	for ma, ten in NCC:
		insert("Supplier", name=ma, supplier_name=ten)
	for i, ten in enumerate(("Nguyễn Văn Bịa", "Trần Thị Bịa"), 1):   # có tài khoản tạm ứng riêng; họ tên không được hiện ra màn
		insert("Employee", name=f"HR-EMP-{i:05d}", employee_name=ten)


# ─── Các loại chứng từ ───────────────────────────────────────────────────────
def ban(ngay, i, tien, tra_ngay=None):
	"""Hoá đơn bán hàng kèm giá vốn. tra_ngay: {tài khoản tiền: số tiền khách trả ngay trên hoá đơn}."""
	thue, von, giam, so = round(tien * .08, 3), round(tien * s(.58, .64), 3), round(tien * .03, 3) if i % 5 == 0 else 0, so_phieu("HD")
	dong = [("131", tien + thue - giam, 0, *khach(i)), ("5211", giam, 0), ("511", 0, tien), ("33311", 0, thue), ("632", von, 0), ("155", 0, von)]
	for tk, x in (tra_ngay or {}).items():
		dong += [(tk, x, 0), ("131", 0, x, *khach(i))]
	ghi("Sales Invoice", so, ngay, *dong)


def ban_le(ngay, tien):
	chua_thue = round(tien / 1.08, 3)
	ghi("Sales Invoice", so_phieu("HD"), ngay, ("1112", tien, 0), ("511", 0, chua_thue), ("33311", 0, tien - chua_thue), ("632", tien * .55, 0), ("155", 0, tien * .55))


def tra_hang(ngay, i, tien):
	so, thue = so_phieu("HD-TRA"), round(tien * .08, 3)
	insert("Sales Invoice", name=so, docstatus=1, company=C, customer=khach(i)[1], customer_name=KH[i][1], posting_date=str(ngay), is_return=1, grand_total=-(tien + thue) * M)
	ghi("Sales Invoice", so, ngay, ("131", 0, tien + thue, *khach(i)), ("5213", tien, 0), ("33311", thue, 0))


def thu(ngay, i, tien, tk, loai="Payment Entry"):
	ghi(loai, so_phieu("PT" if loai == "Payment Entry" else "JV"), ngay, (tk, tien, 0), ("131", 0, tien, *khach(i)))


def mua(ngay, i, tien, tk="152"):
	thue = round(tien * .08, 3)
	ghi("Purchase Invoice", so_phieu("MH"), ngay, (tk, tien, 0), ("1331", thue, 0), ("331", 0, tien + thue, *ncc(i)))


def tra(ngay, i, tien):
	ghi("Payment Entry", so_phieu("PC"), ngay, ("331", tien, 0, *ncc(i)), (tu_dau(tien), 0, tien))


def chuyen(ngay, tu, den, tien):
	ghi("Payment Entry", so_phieu("CT"), ngay, (den, tien, 0), (tu, 0, tien))


def chi(ngay, tk, tien, tu=None, thue=0.0):
	jv(ngay, (tk, tien, 0), ("1331", thue, 0), (tu or tu_dau(tien + thue), 0, tien + thue))


# ─── Một tháng làm ăn ────────────────────────────────────────────────────────
def thang(y, m, het: date):
	k, cuoi = MUA_VU[m] * (1.0 if y == 2025 else 1.12), date(y, m, calendar.monthrange(y, m)[1])
	ngay = lambda d: date(y, m, d)  # noqa: E731
	for d in range(1, het.day + 1):
		hom = ngay(d)
		if hom.weekday() < 6:
			ban(hom, d * 7 + m, s(35, 75) * k)
			ban(hom, d * 11 + m + 3, s(35, 75) * k)
			ban_le(hom, s(4, 11) * k)
			for j in (0, 1):   # mỗi ngày hai khách trả gần hết nợ
				i = d * 2 + j + m
				no = du.get(("131", khach(i)[1]), 0)
				if no > 15:
					thu(hom, i, round(no * s(.75, 1), 3), ("1121", "1123", "1122")[(d + j) % 3], "Journal Entry" if d % 6 == 0 else "Payment Entry")
			if d % 5 == 1:
				mua(hom, d + m, s(200, 330) * k)
			if d % 4 == 2:
				i = d + m
				no = -du.get(("331", ncc(i)[1]), 0)
				if no > 15:
					tra(hom, i, round(no * s(.7, 1), 3))
			if d % 9 == 4:
				chi(hom, "6411", s(60, 110) * k, thue=4.5)
			if d % 7 == 3:
				chi(hom, "6412", s(25, 60) * k)
			if d % 6 == 5:
				chi(hom, "642", s(4, 14), "1111")
		if d == 3:
			chi(hom, "642", 105, thue=8.4)
		elif d == 5:
			jv(hom, ("1411", 9, 0, *nv(m)), ("1412", 6.5, 0, *nv(m + 7)), ("1111", 0, 15.5))
		elif d == 8:
			for tk in ("1123", "1122"):
				chuyen(hom, tk, "1121", round(max(50, du.get((tk, None), 0) * .5)))
		elif d == 10 and du.get(("334", None), 0) < 0:   # trả lương tháng trước, ba người có tên trên bút toán
			luong = -du[("334", None)]
			jv(hom, ("334", 14.2, 0, *nv(1)), ("334", 11.8, 0, *nv(2)), ("334", 12.6, 0, *nv(3)), ("334", luong - 38.6, 0), ("1121", 0, luong))
		elif d == 15:
			chuyen(hom, "1121", "1111", 90)
		elif d == 18:
			jv(hom, ("6412", 7.4, 0), ("1411", 0, 7.4, *nv(m)))
		elif d == 19:
			jv(hom, ("1122", 2.7, 0), ("515", 0, 2.7))
		elif d == 20:
			vat = -du.get(("33311", None), 0) - du.get(("1331", None), 0)
			if vat > 20:
				jv(hom, ("33311", round(vat * .5, 3), 0), ("1122", 0, round(vat * .5, 3)))
		elif d == 22:
			jv(hom, ("1111", 1.6, 0), ("1411", 0, 1.6, *nv(m)))
		elif d == 24:
			chuyen(hom, "1112", "1121", round(du[("1112", None)] + (38 if (y, m) == (2026, 10) else -20)))   # 10/2026 nộp quá số đang có: quỹ âm
		elif d == 25:
			jv(hom, ("635", 21.5, 0), ("341", 100, 0), ("1122", 0, 121.5))
			if m % 3 == 0:
				jv(hom, ("1122", 450, 0), ("341", 0, 450))
		elif d == 26:
			chi(hom, "3383", 75)
			if du.get(("3334", None), 0) < 0:
				chi(hom, "3334", -du[("3334", None)])
		if d in (12, 26):   # nhập kho thành phẩm
			x = round(max(0, du.get(("152", None), 0) - 1500) * .8, 3)
			jv(hom, ("154", x, 0), ("152", 0, x))
			jv(hom, ("155", x, 0), ("154", 0, x))
	if het == cuoi:
		jv(cuoi, ("6421", 165, 0), ("6411", 60, 0), ("6412", 70, 0), ("154", 310, 0), ("334", 0, 530), ("3383", 0, 75))
		jv(cuoi, ("6424", 40, 0), ("154", 60, 0), ("2141", 0, 100))
		jv(cuoi, ("6424", 15, 0), ("242", 0, 15))
		jv(cuoi, ("155", 370, 0), ("154", 0, 370))
		x = min(du[("1331", None)], -du[("33311", None)])
		jv(cuoi, ("33311", x, 0), ("1331", 0, x))
		if m % 3 == 0:
			jv(cuoi, ("8211", 160, 0), ("3334", 0, 160))
		if (y, m) not in KHONG_KHOA:
			ket_chuyen(cuoi)


def ket_chuyen(ngay):
	"""Đưa hết doanh thu, chi phí của tháng qua 911 sang 4212, như kế toán Việt Nam khoá sổ."""
	lai = 0
	for tk in LAI_LO:
		x = du.get((tk, None), 0)
		if x:
			jv(ngay, (tk, max(-x, 0), max(x, 0)), ("911", max(x, 0), max(-x, 0)), so=f"KC-{ngay:%y%m}-{tk}")
			lai -= x
	jv(ngay, ("911", max(lai, 0), max(-lai, 0)), ("4212", max(-lai, 0), max(lai, 0)), so=f"KC-{ngay:%y%m}-LAI")


def rieng_thang_10():
	n = lambda d: date(2026, 10, d)  # noqa: E731
	jv(n(2), ("1124", 1500, 0), ("411", 0, 1500))
	jv(n(6), ("1281", 1000, 0), ("1124", 0, 1000))
	thu(n(7), 4, round(max(0, du.get(("131", "KH-05"), 0)) + 60, 3), "1121")   # hai khách trả thừa
	thu(n(9), 38, round(max(0, du.get(("131", "KH-39"), 0)) + 45, 3), "1123")
	ban(n(13), 39, 88, {"1121": 50, "1122": 30})
	tra_hang(n(14), 11, 18.5)
	for i in range(64):
		thu(n(15), i, 2 + i * .125, "1122")
	jv(n(16), ("1121", 27.5, 0), *[("131", 0, 2 + i * .1, *khach(i + 20)) for i in range(10)], ("5211", 0, 3))
	jv(n(17), ("131", 40, 0, *khach(2)), ("131", 0, 40, *khach(3)))
	jv(n(19), ("1121", 100, 0), ("1121", 0, 3), ("635", 3, 0), ("131", 0, 100, *khach(9)))   # khách trả 100, ngân hàng trừ phí 3, ghi chung một bút toán
	jv(n(21), ("811", 3.2, 0), ("1111", 0, 3.2))
	jv(n(23), ("1111", 2.4, 0), ("711", 0, 2.4))
	ghi("Payment Entry", so_phieu("CT"), n(26), ("113", 250, 0), ("1121", 0, 250))
	thu(n(30), 6, 500, "1121")
	ban(n(30), 7, 300)


def seed(kieu=""):
	reset()
	bc_settings()
	single("Global Defaults", default_company=C)
	single("Ketoan Portal Settings", default_company=C, mt_customer_group="MT", npp_customer_group="NPP", invoice_due_days=30, aging_bucket_1=30, aging_bucket_2=60,
		aging_bucket_3=90, dso_window_days=365, cash_bank_account_filter="Cash and Bank")
	insert("Company", name=C, company_name=C, abbr="HGC", default_currency="VND")
	danh_muc(kieu)
	if kieu == "lech":
		KHONG_KHOA.add((2026, 9))
	if kieu == "trong":
		return
	if kieu != "moi":
		dau = [("1111", 180, 0), ("1112", 40, 0), ("1121", 2600, 0), ("1122", 900, 0), ("1123", 1400, 0), ("1124", 300, 0), ("1281", 2000, 0), ("152", 2300, 0), ("155", 2900, 0),
			("211", 14000, 0), ("2141", 0, 4200), ("242", 480, 0), ("33311", 0, 120), ("334", 0, 530), ("3383", 0, 75), ("341", 0, 3500), ("411", 0, 12000)]
		dau += [("131", 70, 0, *khach(i)) for i in range(len(KH))] + [("331", 0, 110, *ncc(i)) for i in range(len(NCC))]
		lech = 35 if kieu == "lech" else 0
		dau += [("9999", 0, lech), ("4211", 0, sum(x[1] - x[2] for x in dau) - lech)]
		jv(date(2025, 5, 31), *dau, mo="Yes", so="JV-DAU-KY")
		y, m = 2025, 6
		while (y, m) < (2026, 10):
			if (y, m) == (2025, 12):
				jv(date(y, m, 20), ("4211", 800, 0), ("1121", 0, 800))
				jv(date(y, m, 21), ("1121", 999, 0), ("131", 0, 999, *khach(1)), huy=1)
			if (y, m) == (2026, 2):
				chi(date(y, m, 11), "811", 60)
			if (y, m) == (2026, 7):
				chi(date(y, m, 14), "211", 640, thue=51.2)
			if kieu == "lech" and (y, m) == (2026, 3):
				chi(date(y, m, 11), "811", 130)
			if kieu == "lech" and (y, m) == (2026, 4):
				jv(date(y, m, 14), ("3334", 50, 0), ("8211", 0, 50))
			if kieu == "lech" and (y, m) == (2026, 8):
				jv(date(y, m, 28), ("627", 90, 0), ("331", 0, 90, *ncc(4)))
			thang(y, m, date(y, m, calendar.monthrange(y, m)[1]))
			y, m = (y, m + 1) if m < 12 else (y + 1, 1)
	thang(2026, 10, HOM_NAY)
	rieng_thang_10()
	if kieu == "lech":
		ghi("Stock Entry", so_phieu("NK"), date(2026, 10, 20), ("152", 12.5, 0), mot_ben=True)
		ghi("Journal Entry", so_phieu("JV"), date(2026, 10, 22), ("1111", 0, 2.5), mot_ben=True)
		jv(date(2026, 10, 21), ("1125", 42, 0), ("1121", 0, 42))
		jv(date(2026, 10, 23), ("1122", 12, 0), ("1125", 0, 12))
		jv(date(2026, 10, 12), ("627", 150, 0), ("331", 0, 150, *ncc(5)))
		jv(date(2026, 10, 23), ("341", -du[("341", None)] + 100, 0), ("1121", 0, -du[("341", None)] + 100))
		jv(date(2026, 10, 24), ("4211", 26000, 0), ("3388", 0, 26000))


if __name__ == "__main__":
	seed(sys.argv[1] if len(sys.argv) > 1 else "")
	print(f"đã nạp {dong_gl[0]} dòng sổ cái")
	print({tk: round(x) for (tk, ai), x in sorted(du.items(), key=lambda y: (y[0][0], y[0][1] or "")) if ai is None})

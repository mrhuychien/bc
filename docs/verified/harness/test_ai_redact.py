"""Trợ lý AI — bc.ai.redact sau vòng soát chéo (quyết định D2, D3, D4 của FIXES).

- D2: tên khách / NCC chép trên hoá đơn đã duyệt (khác hồ sơ hiện tại — đổi tên sau khi xuất hoá đơn) là bí danh của
  CÙNG mã; đối tác chỉ có trên hoá đơn vẫn có mã; chuỗi dưới khoá đối tác (customer, customer_name, customer_id,
  chain, supplier …) mà không phải tên đã biết → mã cùng dòng (customer_id) hoặc mã MỚI, hoàn nguyên ra đúng chuỗi.
- D3: tên nằm GIỮA câu trong gói số (attp "Nguồn: <NCC>") được thay khi đứng riêng thành từ; nhanh với 5.000 đối tác
  × gói 150 KB.
- D4: chỉ mã ĐÃ PHÁT RA (gửi) mới hoàn nguyên / bỏ; begin() xoá bản ghi.
- Đọc tên chép theo ĐÚNG chuỗi: hai hoá đơn / phiếu chỉ khác dấu, khác hoa thường ở tên → cả hai đều là tên đã biết
  (đột biến: collation mặc định thì chỉ còn một); vẫn bỏ trùng trong SQL. Tên có hai dấu cách / NBSP: thêm bí danh gộp
  khoảng trắng cùng mã, đứng sau mọi tên nguyên văn.
- Tên chuỗi siêu thị (Customer.custom_mt_chain, MT Payment Advice.chain) là tên đã biết: câu hỏi, ô kết quả SQL và khoá
  "chain" của gói số cùng một mã; trùng tên khách thì dùng mã khách; "Chưa gán chuỗi" đọc được; thiếu bảng / cột thì bỏ.
render.py và phần redact cũ có bộ thử riêng (test_ai_render.py). Chỉ redact.build cần MariaDB.

Chạy: BC_TEST_DB=bc_test_ai_redact python3 -B test_ai_redact.py
"""
import copy
import json
import random
import time

from seed import Check, drop_column, drop_doctype, insert, reset

import frappe  # noqa: E402  (giả)

from bc.ai import redact, render  # noqa: E402

c = Check()
LAN_ANH, ABC, BAO_BI = "Tạp hoá 268 Lan Anh", "Công ty ABC", "NCC Bao Bì Số 1"


def eq(label, got, want):
	c(label, got == want, f"\n      được: {got!r}\n      cần : {want!r}")


def begin(m):
	"""Mask.begin() (bản trước sửa không có → bỏ qua)."""
	getattr(m, "begin", lambda: None)()


def base():
	return redact.Mask([
		("KH#0001", LAN_ANH, {"CUST-0001", LAN_ANH}),
		("KH#0002", ABC, {"CUST-0002", ABC}),
		("NCC#0001", BAO_BI, {"SUP-0001", BAO_BI}),
	])


# ══ D2: đóng chặt theo khoá ═══════════════════════════════════════════════════
print("\n— D2: chuỗi dưới khoá đối tác không có trong bảng vẫn ra mã —")
M = base()
goc = {
	"tong-quan": {"top_customers": {"rows": [
		{"customer": "Đại lý Phúc Lộc (tên cũ)", "customer_id": "CUST-0001", "amount": 450_000_000},
		{"customer": "Khách Vãng Lai Mới", "customer_id": "KHONG-CO-HO-SO", "amount": 1},
		{"customer": ABC, "customer_id": "CUST-0002", "amount": 2},
	]}},
	"cong-no": {"receivables": {"chains": {"rows": [{"chain": "Saigon Co.op", "receivable": 38_000_000},
		{"chain": "Chưa gán chuỗi", "receivable": 5_000_000}]},
		"top_overdue": [{"customer": "Khách Lẻ Không Mã", "overdue": 5}]}},
	"phai-tra": {"payables": {"ap": {"due": {"rows": [{"supplier": "NCC Bao bì (tên cũ)", "amount": 15_000_000}]},
		"top": [{"supplier": "NCC Đường Lạ", "outstanding": 1}]}}},
	"san-pham": {"top_products": {"rows": [{"item_name": "Khách Vãng Lai Mới", "item_group": "Hàng Tết"}]}},
	"van-chuyen": {"overview": {"giao": {"by_type": [{"hinh_thuc": "Viettel Post", "n": 6}]},
		"xe": {"can_xu_ly": [{"xe": "29C-111.11", "loai": "Xe tải"}]}}},
	"tinh-thanh": {"provinces": {"rows": [{"province": "Hà Nội", "sales": 1}]}},
}
truoc = copy.deepcopy(goc)
che = M.mask(goc)
c("mask không đổi obj gốc", goc == truoc)
r0, r1, r2 = che["tong-quan"]["top_customers"]["rows"]
eq("tên cũ cạnh customer_id đã biết → mã CỦA khách đó (KH#0001)", (r0["customer"], r0["customer_id"]), ("KH#0001", "KH#0001"))
c("khách không có hồ sơ (cả tên lẫn mã) → mã MỚI, đánh số sau mã có sẵn", r1["customer"].startswith("KH#")
	and r1["customer_id"].startswith("KH#") and int(r1["customer"][3:]) >= 3 and int(r1["customer_id"][3:]) >= 3, str(r1))
eq("tên đã biết vẫn như cũ", (r2["customer"], r2["customer_id"]), ("KH#0002", "KH#0002"))
ch = che["cong-no"]["receivables"]["chains"]["rows"][0]["chain"]
c("nhãn chuỗi MT (khoá chain) → mã KH mới", ch.startswith("KH#") and ch not in ("KH#0001", "KH#0002"), ch)
eq("siêu thị chưa khai chuỗi: nhãn cố định giữ nguyên", che["cong-no"]["receivables"]["chains"]["rows"][1]["chain"], "Chưa gán chuỗi")
c("khách lẻ không mã (khoá customer) → mã KH mới", che["cong-no"]["receivables"]["top_overdue"][0]["customer"].startswith("KH#"),
	str(che["cong-no"]["receivables"]["top_overdue"]))
s_due = che["phai-tra"]["payables"]["ap"]["due"]["rows"][0]["supplier"]
s_top = che["phai-tra"]["payables"]["ap"]["top"][0]["supplier"]
c("NCC tên cũ / NCC lạ (khoá supplier) → mã NCC mới, khác nhau", s_due.startswith("NCC#") and s_top.startswith("NCC#")
	and s_due != s_top and "NCC#0001" not in (s_due, s_top), f"{s_due} {s_top}")
eq("khoá KHÔNG phải đối tác (tên hàng, hãng xe, xe, tỉnh, nhóm hàng) giữ nguyên",
	(che["san-pham"]["top_products"]["rows"][0], che["van-chuyen"]["overview"]["giao"]["by_type"][0]["hinh_thuc"],
	che["van-chuyen"]["overview"]["xe"]["can_xu_ly"][0], che["tinh-thanh"]["provinces"]["rows"][0]["province"]),
	({"item_name": "KH#" + r1["customer"][3:], "item_group": "Hàng Tết"}, "Viettel Post",
	{"xe": "29C-111.11", "loai": "Xe tải"}, "Hà Nội"))
gui = json.dumps(che, ensure_ascii=False)
c("không tên khách / NCC nào (kể cả tên cũ, khách lạ, nhãn chuỗi) còn trong bản gửi", not any(x in gui for x in (
	"Phúc Lộc", "Khách Vãng Lai", "KHONG-CO-HO-SO", "Saigon Co.op", "Khách Lẻ", "Bao bì (tên cũ)", "NCC Đường Lạ",
	LAN_ANH, ABC, BAO_BI)), gui[:400])
eq("hoàn nguyên: mã mới ra đúng chuỗi đã che; mã dùng lại ra tên hồ sơ",
	(M.unmask(r1["customer"]), M.unmask(ch), M.unmask(s_due), M.unmask(s_top), M.unmask("KH#0001")),
	("Khách Vãng Lai Mới", "Saigon Co.op", "NCC Bao bì (tên cũ)", "NCC Đường Lạ", LAN_ANH))
che2 = M.mask(goc)
eq("che lần hai (nhóm khác) cho cùng mã", (che2["cong-no"]["receivables"]["chains"]["rows"][0]["chain"],
	che2["tong-quan"]["top_customers"]["rows"][1]["customer"]), (ch, r1["customer"]))
eq("tên cũ đã thành bí danh → giữa câu cũng ra cùng mã", M.mask_text("Gọi Đại lý Phúc Lộc (tên cũ) hôm nay"),
	"Gọi KH#0001 hôm nay")
eq("chuỗi rỗng / khoảng trắng / không phải chuỗi dưới khoá đối tác giữ nguyên",
	M.mask({"customer": "", "supplier": "  ", "customer_name": None, "chain": 5}),
	{"customer": "", "supplier": "  ", "customer_name": None, "chain": 5})
eq("Mask() rỗng (tắt che): khoá đối tác cũng không che", redact.Mask().mask({"customer": "Khách X", "chain": "Co.op"}),
	{"customer": "Khách X", "chain": "Co.op"})

# ══ D3: tên giữa câu ══════════════════════════════════════════════════════════
print("\n— D3: tên đã biết nằm giữa câu trong gói số được thay (đứng riêng thành từ) —")
M3 = redact.Mask([
	("NCC#0001", "Công ty Cát Vàng Sông Hồng", {"NCC-CAT-01", "Công ty Cát Vàng Sông Hồng"}),
	("KH#0001", "Hà An", {"C-HA", "Hà An"}),
	("KH#0002", "Hùng", {"C-HUNG", "Hùng"}),
	("KH#0003", "Phương", {"C-PHUONG", "Phương"}),
])
attp = {"attp": {"overview": {"linh_vuc": [{"ma": "cat", "dong": ["Nguồn: Công ty Cát Vàng Sông Hồng",
	"1 lần đổi nguồn chờ kết quả kim loại nặng"], "nhac": [{"chi_tiet": "Nguồn Công ty Cát Vàng Sông Hồng, nhập ngày "
	"20/10. Đổi nguồn cát phải kiểm kim loại nặng.", "tieu_de": "Cát từ Hà An chưa kiểm"}]}]}}}
che = M3.mask(attp)
lv = che["attp"]["overview"]["linh_vuc"][0]
eq("attp: 'Nguồn: <NCC>' trong dòng / lời nhắc → mã", (lv["dong"][0], lv["nhac"][0]["chi_tiet"][:16], lv["nhac"][0]["tieu_de"]),
	("Nguồn: NCC#0001", "Nguồn NCC#0001, ", "Cát từ KH#0001 chưa kiểm"))
c("attp: tên NCC không còn trong bản gửi", "Cát Vàng" not in json.dumps(che, ensure_ascii=False))
eq("path phân giải như cũ trên bản gốc (khoá không đổi)", list(lv), list(attp["attp"]["overview"]["linh_vuc"][0]))
eq("tên ≥ 2 từ thay dù ngắn; tên MỘT từ < 6 ký tự không thay; một từ ≥ 6 ký tự thì thay",
	M3.mask(["Gặp Hà An chiều nay", "Anh Hùng gọi", "Chị Phương gọi"]),
	["Gặp KH#0001 chiều nay", "Anh Hùng gọi", "Chị KH#0003 gọi"])
eq("'từ' = dãy chữ / số: mã ngắn có gạch ('NPP-B', 'C-HA') là 2 từ → thay giữa câu",
	redact.Mask([("KH#0009", "NPP-B", {"NPP-B"}), ("KH#0001", "Hà An", {"C-HA"})]).mask(["Đã gọi NPP-B và C-HA."]),
	["Đã gọi KH#0009 và KH#0001."])
eq("tên dính chữ / số hai bên không thay", M3.mask(["xHà An", "Hà An2", "Hà Anh", "Công ty Cát Vàng Sông Hồng9"]),
	["xHà An", "Hà An2", "Hà Anh", "Công ty Cát Vàng Sông Hồng9"])
eq("chuỗi bằng đúng tên một từ ngắn vẫn thay (khớp đúng, như cũ)", M3.mask("Hùng"), "KH#0002")
eq("unmask lời có mã đã gửi", M3.unmask("Kiểm cát của NCC#0001 và KH#0001."),
	"Kiểm cát của Công ty Cát Vàng Sông Hồng và Hà An.")

print("\n— D3: nhanh — 5.000 đối tác × gói số 150 KB —")
rnd = random.Random(7)
HO = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Vũ", "Đặng", "Bùi"]
parties = [(f"KH#{i:04d}", f"Đại lý {HO[i % 8]} Văn {i}", {f"CUST-{i:05d}", f"Đại lý {HO[i % 8]} Văn {i}"})
	for i in range(1, 4001)]
parties += [(f"NCC#{i:04d}", f"Công ty Cung Ứng {i}", {f"SUP-{i:05d}", f"Công ty Cung Ứng {i}"}) for i in range(1, 1001)]
MB = redact.Mask(parties)
rows = []
while len(json.dumps(rows, ensure_ascii=False)) < 150_000:
	i = rnd.randint(1, 4000)
	rows.append({"customer": f"CUST-{i:05d}", "customer_name": f"Đại lý {HO[i % 8]} Văn {i}", "amount": i * 1000,
		"ghi_chu": f"Giao cho Đại lý {HO[i % 8]} Văn {i} và Công ty Cung Ứng {rnd.randint(1, 1000)} ngày 5/11, "
		f"tổng {rnd.randint(1, 99)} hộp bánh đậu xanh",
		"item_name": "Bánh đậu xanh Tết hộp quà cao cấp loại một"})
pack = {"tong-quan": {"x": {"rows": rows}}}
kb = len(json.dumps(pack, ensure_ascii=False)) // 1000
t0 = time.monotonic()
che = MB.mask(pack)
dt = time.monotonic() - t0
gui = json.dumps(che, ensure_ascii=False)
c(f"5.000 đối tác × gói {kb} KB: mask < 5 s ({dt:.2f} s)", dt < 5, f"{dt:.2f} s")
c("… và không tên nào còn sót (kể cả giữa câu)", "Đại lý " not in gui and "Công ty Cung Ứng" not in gui
	and "CUST-" not in gui, gui[:300])
t0 = time.monotonic()
for _ in range(200):
	MB.mask_text("Gọi Đại lý Trần Văn 9 và Công ty Cung Ứng 77 trước 5/11; nhắc Đại lý Lê Văn 3999.")
dt = time.monotonic() - t0
c(f"mask_text 200 lời ngắn với bảng 5.000 đối tác < 2 s ({dt:.2f} s)", dt < 2, f"{dt:.2f} s")
eq("… kết quả đúng (tên dài thắng tên là tiền tố của nó: 'Văn 3999' không thành 'Văn 399' + '9'; 'Văn 3999x' dính chữ)",
	MB.mask_text("nhắc Đại lý Bùi Văn 3999 và Đại lý Phạm Văn 3, Đại lý Bùi Văn 399x."),
	"nhắc KH#3999 và KH#0003, Đại lý Bùi Văn 399x.")

# ══ D4: chỉ mã đã gửi ═════════════════════════════════════════════════════════
print("\n— D4: unmask / strip chỉ với mã ĐÃ GỬI; begin() xoá bản ghi —")
M4 = base()
begin(M4)
M4.mask({"rows": [{"customer": "CUST-0001"}]})
eq("mã đã gửi → tên; mã có trong bảng nhưng chưa gửi → giữ nguyên",
	M4.unmask("KH#0001 / KH#0002 / NCC#0001"), f"{LAN_ANH} / KH#0002 / NCC#0001")
eq("strip chỉ bỏ mã đã gửi (mã chưa gửi còn lại cho lint bắt)", M4.strip("KH#0001, KH#0002."), " , KH#0002.")
eq("lint bắt mã chưa gửi", render.lint(M4.strip("KH#0001 và KH#0002")), ["KH#0002"])
begin(M4)
eq("begin() → mã của đề bài trước không còn hoàn nguyên", M4.unmask("KH#0001"), "KH#0001")
M4.mask_text("gọi Công ty ABC")
eq("mã phát qua mask_text cũng là đã gửi", M4.unmask("KH#0002 / KH#0001"), f"{ABC} / KH#0001")
M5 = base()
eq("Mask mới (chưa begin, chưa phát mã) → không hoàn nguyên mã nào (ví dụ đề bài 'KH#0001' không thành tên)",
	(M5.unmask("KH#0001"), M5.strip("NCC#0001")), ("KH#0001", "NCC#0001"))

# ══ D2: redact.build đọc tên trên hoá đơn ═════════════════════════════════════
print("\n— D2: redact.build thêm tên chép trên hoá đơn đã duyệt (MariaDB) —")
reset(only={"Customer", "Supplier", "Sales Invoice", "Purchase Invoice"})
insert("Customer", name="NPP-A", customer_name="Công ty Hà Thành (tên mới)")
insert("Customer", name="NPP-B", customer_name="Đại lý Bình Minh")
insert("Supplier", name="SUP-BB", supplier_name="NCC Bao bì Mới")
insert("Sales Invoice", name="SI-1", customer="NPP-A", customer_name="Đại lý Phúc Lộc (tên cũ)", docstatus=1)
insert("Sales Invoice", name="SI-2", customer="NPP-A", customer_name="Công ty Hà Thành (tên mới)", docstatus=1)
insert("Sales Invoice", name="SI-3", customer="NPP-XOA", customer_name="Khách Đã Xoá Hồ Sơ", docstatus=1)
insert("Sales Invoice", name="SI-4", customer="NPP-B", customer_name="Tên Nháp Chưa Duyệt", docstatus=0)
insert("Sales Invoice", name="SI-5", customer="NPP-B", customer_name=None, docstatus=1)
insert("Purchase Invoice", name="PI-1", supplier="SUP-BB", supplier_name="NCC Bao bì (tên cũ)", docstatus=1)
insert("Purchase Invoice", name="PI-2", supplier="SUP-XOA", supplier_name="NCC Đã Xoá", docstatus=1)
B = redact.build()
begin(B)
eq("tên cũ trên hoá đơn → CÙNG mã với hồ sơ", B.mask(["NPP-A", "Công ty Hà Thành (tên mới)", "Đại lý Phúc Lộc (tên cũ)"]),
	["KH#0001", "KH#0001", "KH#0001"])
eq("khách chỉ còn trên hoá đơn → mã đánh tiếp sau hồ sơ (KH#0003), cả mã lẫn tên",
	B.mask(["NPP-XOA", "Khách Đã Xoá Hồ Sơ"]), ["KH#0003", "KH#0003"])
eq("NCC: tên cũ trên hoá đơn mua → cùng mã; NCC chỉ có trên hoá đơn → NCC#0002",
	B.mask(["SUP-BB", "NCC Bao bì (tên cũ)", "SUP-XOA", "NCC Đã Xoá"]), ["NCC#0001", "NCC#0001", "NCC#0002", "NCC#0002"])
eq("hoá đơn chưa duyệt (docstatus 0) không thêm tên", B.mask("Tên Nháp Chưa Duyệt"), "Tên Nháp Chưa Duyệt")
eq("hoàn nguyên: mã hồ sơ ra tên HIỆN TẠI; mã chỉ có trên hoá đơn ra tên trên hoá đơn",
	B.unmask("KH#0001 | KH#0003 | NCC#0002"), "Công ty Hà Thành (tên mới) | Khách Đã Xoá Hồ Sơ | NCC Đã Xoá")
dong = B.mask({"rows": [{"customer": "Đại lý Phúc Lộc (tên cũ)", "customer_id": "NPP-A", "amount": 450_000_000}]})
eq("payload kd.get_top_customers (tên chép trên hoá đơn + mã) → cùng một mã", dong["rows"][0],
	{"customer": "KH#0001", "customer_id": "KH#0001", "amount": 450_000_000})
eq("tên cũ giữa câu cũng che", B.mask_text("Đã gọi Đại lý Phúc Lộc (tên cũ) hôm qua"), "Đã gọi KH#0001 hôm qua")
frappe.db.queries.clear()
redact.build()
c("build chỉ SELECT", frappe.db.queries and all(q.lstrip().upper().startswith("SELECT") for q in frappe.db.queries),
	str(frappe.db.queries))
drop_column("Sales Invoice", "customer_name")
B = redact.build()
eq("thiếu cột tên trên hoá đơn → vẫn chạy, mã khách chỉ có trên hoá đơn vẫn có mã (tên cũ thì không đọc được)",
	B.mask(["NPP-A", "NPP-XOA", "Đại lý Phúc Lộc (tên cũ)"]), ["KH#0001", "KH#0003", "Đại lý Phúc Lộc (tên cũ)"])
drop_doctype("Purchase Invoice")
drop_doctype("Sales Invoice")
B = redact.build()
eq("thiếu bảng hoá đơn → như cũ (chỉ hồ sơ)", B.mask(["NPP-A", "SUP-BB", "Đại lý Phúc Lộc (tên cũ)"]),
	["KH#0001", "NCC#0001", "Đại lý Phúc Lộc (tên cũ)"])
eq("… nhưng chuỗi lạ dưới khoá đối tác vẫn ra mã (đóng chặt theo khoá)",
	B.mask({"customer": "Đại lý Phúc Lộc (tên cũ)", "customer_id": "NPP-A"})["customer"], "KH#0001")

# ══ E6: tên NCC chép trong sổ của app sx; nhãn cố định không phải đối tác ════════════════════════════════
print("\n— E6: redact.build thêm tên NCC chép trong sổ cát / đánh giá NCC của sx (MariaDB) —")
reset(only={"Customer", "Supplier", "Sales Invoice", "Purchase Invoice", "SX Nhat Ky Cat", "SX Danh Gia NCC"})
insert("Supplier", name="NCC-BB", supplier_name="NCC Bao bì Mới")
insert("Supplier", name="NCC-CAT-01", supplier_name="Công ty TNHH Cát Sạch Miền Bắc")      # đã đổi tên
insert("SX Nhat Ky Cat", ngay="2026-10-20", viec="Nhập cát", ncc_cat="NCC-CAT-01", ten_ncc="Công ty Cát Vàng Sông Hồng",
	so_cu=0)
insert("SX Nhat Ky Cat", ngay="2026-10-22", viec="Nhập cát", ncc_cat="NCC-CAT-XOA", ten_ncc="Cát Đã Xoá Hồ Sơ", so_cu=0)
insert("SX Nhat Ky Cat", ngay="2026-10-23", viec="Nhập cát", ncc_cat=None, ten_ncc="Nguồn Cát Không Mã", so_cu=0)
insert("SX Nhat Ky Cat", ngay="2026-10-24", viec="Rang", ncc_cat=None, ten_ncc="NCC Bao bì Mới", so_cu=0)
insert("SX Danh Gia NCC", supplier="NCC-BB", ten_ncc="NCC Bao bì Tên Cũ")
B = redact.build()
begin(B)
eq("E6: tên cũ trong sổ cát → CÙNG mã với hồ sơ NCC đã đổi tên",
	B.mask(["NCC-CAT-01", "Công ty TNHH Cát Sạch Miền Bắc", "Công ty Cát Vàng Sông Hồng"]), ["NCC#0002"] * 3)
eq("E6: tên cũ trên phiếu đánh giá NCC → cùng mã", B.mask(["NCC-BB", "NCC Bao bì Tên Cũ"]), ["NCC#0001"] * 2)
eq("E6: NCC chỉ có trong sổ cát → mã đánh tiếp (NCC#0003), cả mã lẫn tên", B.mask(["NCC-CAT-XOA", "Cát Đã Xoá Hồ Sơ"]),
	["NCC#0003", "NCC#0003"])
eq("E6: tên chép KHÔNG có mã đi kèm → một mã riêng (NCC#0004); tên đã biết thì giữ mã cũ",
	B.mask(["Nguồn Cát Không Mã", "NCC Bao bì Mới"]), ["NCC#0004", "NCC#0001"])
eq("E6: câu ATTP 'Nguồn: <tên cũ>' trong gói số được che", B.mask({"attp": {"overview": {"viec": [
	{"mo_ta": "Nguồn: Công ty Cát Vàng Sông Hồng, nhập ngày 20/10."}]}}})["attp"]["overview"]["viec"][0]["mo_ta"],
	"Nguồn: NCC#0002, nhập ngày 20/10.")
eq("E6: hoàn nguyên ra tên HIỆN TẠI của hồ sơ", B.unmask("NCC#0002"), "Công ty TNHH Cát Sạch Miền Bắc")
drop_doctype("SX Danh Gia NCC")
drop_column("SX Nhat Ky Cat", "ten_ncc")
B = redact.build()
eq("E6: thiếu bảng / cột của sx → vẫn chạy (đọc mềm)", B.mask(["NCC-CAT-01", "NCC-CAT-XOA"]), ["NCC#0002", "NCC#0003"])

# ══ Tên chép đọc theo ĐÚNG chuỗi, ở mọi nguồn ═════════════════════════════════════════════════════════════
print("\n— Tên chép chỉ khác dấu / hoa thường: mọi biến thể đều là tên đã biết (MariaDB) —")
reset(only={"Customer", "Supplier", "Sales Invoice", "Purchase Invoice", "SX Nhat Ky Cat", "SX Danh Gia NCC"})
insert("Customer", name="KH-01", customer_name="Đại lý thử đã đổi tên")
insert("Supplier", name="NCC-01", supplier_name="Nhà cung cấp thử đã đổi tên")
# Mỗi nguồn một bộ biến thể: khác dấu, khác hoa / thường — utf8mb4_unicode_ci coi cả bộ là MỘT giá trị.
SI_TEN = ["Khách thử Lan", "Khách thử Lân", "KHÁCH THỬ LAN"]
PI_TEN = ["Bao bì thử Tam", "Bao bì thử Tâm", "bao bì thử tam"]
CAT_TEN = ["Cát thử Hồng", "Cát thử Hông", "CÁT THỬ HỒNG"]
DG_TEN = ["Đánh giá thử Hà", "Đánh giá thử Hạ", "Đánh Giá Thử Hà"]
for _i in range(30):         # nhiều hoá đơn trùng y hệt: SQL phải bỏ trùng, không kéo cả bảng về
	for t in SI_TEN:
		insert("Sales Invoice", customer="KH-01", customer_name=t, docstatus=1)
for t in PI_TEN:
	insert("Purchase Invoice", supplier="NCC-01", supplier_name=t, docstatus=1)
for t in CAT_TEN:
	insert("SX Nhat Ky Cat", ngay="2026-10-20", viec="Nhập cát", ncc_cat="NCC-01", ten_ncc=t, so_cu=0)
insert("SX Nhat Ky Cat", ngay="2026-10-21", viec="Nhập cát", ncc_cat=None, ten_ncc="Nguồn thử không mã", so_cu=0)
insert("SX Nhat Ky Cat", ngay="2026-10-22", viec="Nhập cát", ncc_cat=None, ten_ncc="Nhà cung cấp thử đã đổi tên ",
	so_cu=0)
for t in DG_TEN:
	insert("SX Danh Gia NCC", supplier="NCC-01", ten_ncc=t)
# Hai khách đã xoá mà MÃ chỉ khác dấu, tên chép trên hoá đơn giống nhau.
insert("Sales Invoice", customer="KH-XOA-Ba", customer_name="Khách thử đã xoá", docstatus=1)
insert("Sales Invoice", customer="KH-XOA-Bà", customer_name="Khách thử đã xoá", docstatus=1)
frappe.db.queries.clear()
B = redact.build()
CAU = {b: next(q for q in frappe.db.queries if f"FROM `tab{b}`" in q)
	for b in ("Sales Invoice", "Purchase Invoice", "SX Nhat Ky Cat", "SX Danh Gia NCC")}
eq("Sales Invoice: tên chỉ khác dấu / hoa thường → đều về KH#0001 trong gói số (khớp đúng chuỗi)",
	B.mask(SI_TEN), ["KH#0001"] * 3)
eq("Purchase Invoice, sổ cát, đánh giá NCC: cũng vậy", [B.mask(x) for x in (PI_TEN, CAT_TEN, DG_TEN)],
	[["NCC#0001"] * 3] * 3)
eq("… cả khi tên nằm giữa câu của gói số và ở chế độ ngặt",
	(B.mask({"viec": "Nguồn: Cát thử Hông, giao Khách thử Lân."}),
		B.mask_text("Bán thấp giá cho KHÁCH THỬ LAN", tat_ca=True)),
	({"viec": "Nguồn: NCC#0001, giao KH#0001."}, "Bán thấp giá cho KH#0001"))
eq("mã khách đã xoá chỉ khác dấu: mỗi mã một đối tác (KH#0002, KH#0003)", B.mask(["KH-XOA-Ba", "KH-XOA-Bà"]),
	["KH#0002", "KH#0003"])
eq("tên chép không mã: một mã riêng; bằng tên hồ sơ sau khi bỏ dấu cách cuối thì không thêm mã",
	{k: v for k, v in B._ten.items() if k.startswith("NCC")},
	{"NCC#0001": "Nhà cung cấp thử đã đổi tên", "NCC#0002": "Nguồn thử không mã"})
doc = [redact._ten_chep(*n) for _d, _c, _t, ds in redact.NGUON for n in ds]
c("mọi mã và tên đọc ra là str (không phải bytes)", {type(x) for ds in doc for cap in ds for x in cap}
	== {str, type(None)}, str(doc))
eq("SQL vẫn bỏ trùng: 92 hoá đơn đã duyệt chỉ ra 5 dòng", (len(frappe.db.sql("SELECT name FROM `tabSales Invoice`")),
	len(frappe.db.sql(CAU["Sales Invoice"]))), (92, 5))
frappe.db.sql("ALTER TABLE `tabSales Invoice` MODIFY customer_name VARCHAR(140) CHARACTER SET utf8mb3 "
	"COLLATE utf8mb3_unicode_ci")
eq("cột tên còn là utf8mb3 (bảng rất cũ): vẫn đọc được mọi biến thể", redact.build().mask(SI_TEN), ["KH#0001"] * 3)
goc_dc = redact.DUNG_CHUOI
redact.DUNG_CHUOI = "`{}`"
try:
	B0 = redact.build()
finally:
	redact.DUNG_CHUOI = goc_dc
eq("(đột biến) DISTINCT theo collation mặc định: mỗi nguồn chỉ còn MỘT trong ba biến thể là tên đã biết — lý do có "
	"DUNG_CHUOI", [len(set(x) & set(B0._ma)) for x in (SI_TEN, PI_TEN, CAT_TEN, DG_TEN)], [1, 1, 1, 1])

print("\n— Tên lưu hai dấu cách / NBSP: gõ một dấu cách vẫn che (hồ sơ và tên chép) —")
reset(only={"Customer", "Supplier", "Sales Invoice", "Purchase Invoice"})
insert("Customer", name="KH-01", customer_name="Quầy  thử 09")               # hai dấu cách
insert("Customer", name="KH-02", customer_name="Quầy thử 09")                # khách khác, đúng dạng một dấu cách
insert("Customer", name="KH-03", customer_name="Đại lý thử mới")
insert("Sales Invoice", customer="KH-03", customer_name="Tạp hoá \u00a0 thử 05", docstatus=1)
insert("Sales Invoice", customer="KH-03", customer_name="Showroom", docstatus=1)
insert("Supplier", name="NCC  01", supplier_name="Bao bì\u00a0thử 07")
B = redact.build()
begin(B)
eq("hồ sơ NCC ghi NBSP, tên trên hoá đơn có ba khoảng trắng: gõ một dấu cách → đúng mã; mã đối tác cũng vậy",
	B.mask(["Bao bì thử 07", "NCC 01", "Tạp hoá thử 05", "So Tạp hoá thử 05 với Bao bì thử 07"]),
	["NCC#0001", "NCC#0001", "KH#0003", "So KH#0003 với NCC#0001"])
eq("tên nguyên văn của khách khác thắng bí danh gộp khoảng trắng, dù khách kia đứng trước", B.mask(["Quầy thử 09",
	"Quầy  thử 09"]), ["KH#0002", "KH#0001"])
eq("không thêm mã nào; hoàn nguyên ra tên nguyên như lưu", (len(B._ten), B.unmask("KH#0001 | NCC#0001")),
	(4, "Quầy  thử 09 | Bao bì\u00a0thử 07"))
eq("tên chép trên hoá đơn trùng nhãn kênh bán: như trước, che mọi nơi (luật nhãn chỉ cho tên của hệ thống cũ)",
	B.mask({"channel": "Showroom"}), {"channel": "KH#0003"})

print("\n— E6: nhãn cố định dưới khoá đối tác không bị che —")
M6 = base()
g6 = M6.mask({"chains": [{"chain": "Chưa gán chuỗi", "amount": 5e6}, {"chain": "Saigon Co.op", "amount": 1}],
	"rows": [{"customer": "Chưa gán chuỗi"}]})
eq("E6: 'Chưa gán chuỗi' giữ nguyên; chuỗi thật vẫn ra mã", ([x["chain"] for x in g6["chains"]], g6["rows"][0]["customer"]),
	(["Chưa gán chuỗi", "KH#0003"], "Chưa gán chuỗi"))
c("E6: danh sách nhãn cố định là hằng trong redact.py", "Chưa gán chuỗi" in getattr(redact, "NHAN_CO_DINH", ()),
	getattr(redact, "NHAN_CO_DINH", None))

# ══ Tên chuỗi siêu thị của ketoan: Customer.custom_mt_chain, MT Payment Advice.chain ═══════════════════════
print("\n— Tên chuỗi siêu thị: câu hỏi, ô kết quả SQL và khoá chain của gói số cùng ra một mã (MariaDB) —")
BANG_CHUOI = {"Customer", "Supplier", "Sales Invoice", "Purchase Invoice", "MT Payment Advice"}


def sieu_thi(*dong):
	"""Dựng lại DB rồi thêm khách siêu thị: dong = (mã, tên, chuỗi)."""
	reset(only=BANG_CHUOI)
	for ma, ten, chuoi in dong:
		insert("Customer", name=ma, customer_name=ten, custom_mt_chain=chuoi)


def ma_moi(m, tu: str) -> dict:
	"""{mã: tên hiển thị} của các mã khách đánh sau mã `tu`."""
	return {k: v for k, v in m._ten.items() if k.startswith("KH#") and k > tu}


BA_KHACH = (("ST-1", "Siêu thị thử 01", "Chuỗi thử A"), ("ST-2", "Siêu thị thử 02", "Chuỗi thử A"),
	("ST-3", "Siêu thị thử 03", "ThuNghiemMart"), ("ST-4", "Siêu thị thử 04", "Chưa gán chuỗi"),
	("ST-5", "Siêu thị thử 05", None), ("ST-6", "Siêu thị thử 06", ""))
sieu_thi(*BA_KHACH)
insert("MT Payment Advice", chain="Chuỗi thử B", customer="ST-5", status="Nháp")       # chuỗi chỉ có ở bảng kê
insert("MT Payment Advice", chain="Chuỗi thử A", customer="ST-1", status="Nháp")
insert("MT Payment Advice", chain="Chưa gán chuỗi", status="Nháp")
frappe.db.queries.clear()
B = redact.build()
c("build chỉ SELECT", frappe.db.queries and all(q.lstrip().upper().startswith("SELECT") for q in frappe.db.queries),
	str(frappe.db.queries))
begin(B)
# Viết tay: sáu khách KH#0001…KH#0006 theo mã, rồi ba tên chuỗi theo chuỗi tăng dần.
eq("hai nguồn, mỗi tên chuỗi một mã đánh sau mã khách; ô trống và 'Chưa gán chuỗi' không có mã", ma_moi(B, "KH#0006"),
	{"KH#0007": "Chuỗi thử A", "KH#0008": "Chuỗi thử B", "KH#0009": "ThuNghiemMart"})
# Đúng thứ tự một lượt hỏi: câu hỏi che trước, rồi gói số (chuỗi nợ nhiều đứng trước), rồi ô kết quả SQL.
eq("câu hỏi: tên chuỗi gõ đúng, gõ thường, VIẾT HOA, thiếu dấu → đúng mã", [B.che_chu_go(q) for q in (
	"Chuỗi thử A nợ bao nhiêu?", "so chuỗi thử a với CHUỖI THỬ B", "chuoi thu b no may ty", "thunghiemmart thì sao")],
	["KH#0007 nợ bao nhiêu?", "so KH#0007 với KH#0008", "KH#0008 no may ty", "KH#0009 thì sao"])
g_ch = B.mask({"chains": {"rows": [{"chain": "ThuNghiemMart", "receivable": 3}, {"chain": "Chuỗi thử B", "receivable": 2},
	{"chain": "Chuỗi thử A", "receivable": 1}, {"chain": "Chưa gán chuỗi", "receivable": 1}]}})
eq("gói số (khoá chain): cùng mã với câu hỏi", [r["chain"] for r in g_ch["chains"]["rows"]],
	["KH#0009", "KH#0008", "KH#0007", "Chưa gán chuỗi"])
eq("ô kết quả SQL, tiêu đề nhận định đã lưu (chế độ ngặt): cùng mã", [B.mask_text(o, tat_ca=True) for o in (
	"Chuỗi thử A", "ThuNghiemMart", "Chuỗi Chuỗi thử B quá hạn 2 tỷ")], ["KH#0007", "KH#0009", "Chuỗi KH#0008 quá hạn 2 tỷ"])
eq("dòng có cả khách lẫn chuỗi: chuỗi mang mã của chuỗi, không phải mã khách cùng dòng", B.mask({"rows": [
	{"customer_id": "ST-2", "customer": "Siêu thị thử 02", "chain": "Chuỗi thử A"}]})["rows"],
	[{"customer_id": "KH#0002", "customer": "KH#0002", "chain": "KH#0007"}])
eq("đổi mã ngược lại đúng tên chuỗi", B.unmask("KH#0007 nợ 3 tỷ, KH#0008 2 tỷ, KH#0009 1 tỷ; siêu thị KH#0002"),
	"Chuỗi thử A nợ 3 tỷ, Chuỗi thử B 2 tỷ, ThuNghiemMart 1 tỷ; siêu thị Siêu thị thử 02")
eq("'Chưa gán chuỗi' đọc được ở câu hỏi, gói số, ô kết quả SQL", (B.che_chu_go("siêu thị Chưa gán chuỗi nợ bao nhiêu"),
	B.mask({"chain": "Chưa gán chuỗi"}), B.mask({"o": "Chưa gán chuỗi"}), B.mask_text("Chưa gán chuỗi", tat_ca=True)),
	("siêu thị Chưa gán chuỗi nợ bao nhiêu", {"chain": "Chưa gán chuỗi"}, {"o": "Chưa gán chuỗi"}, "Chưa gán chuỗi"))

print("\n— Tên chuỗi trùng tên đối tác: một chữ một mã —")
sieu_thi(("ST-1", "Siêu thị thử 01", "Hệ thống thử Một"), ("ST-2", "Hệ thống thử Một", "Hệ thống thử Một"),
	("HT-HAI", "Siêu thị thử 03", "HT-HAI"), ("ST-4", "HỆ THỐNG THỬ BA", "Hệ thống thử Ba"),
	("ST-5", "Siêu thị thử 05 (tên mới)", "Hệ thống thử Bốn"))
insert("Sales Invoice", customer="ST-5", customer_name="Hệ thống thử Bốn", docstatus=1)       # tên cũ trên hoá đơn
insert("Supplier", name="NCC-1", supplier_name="Hệ thống thử Năm")
insert("MT Payment Advice", chain="Hệ thống thử Năm", customer="ST-1", status="Nháp")
B = redact.build()
begin(B)
TRUNG = ["Hệ thống thử Một", "HT-HAI", "Hệ thống thử Ba", "Hệ thống thử Bốn"]
# Viết tay: khách xếp theo mã HT-HAI, ST-1, ST-2, ST-4, ST-5 → KH#0001…KH#0005.
eq("trùng tên khách, mã khách, tên khách VIẾT HOA HẾT, tên cũ trên hoá đơn → mã của khách đó, ở cả ba chỗ",
	(B.mask([{"chain": t} for t in TRUNG]), [B.che_chu_go(f"{t} nợ gì") for t in TRUNG],
	B.che_chu_go("hệ thống thử ba, hệ thống thử một"), [B.mask_text(t, tat_ca=True) for t in TRUNG]),
	([{"chain": x} for x in ("KH#0003", "KH#0001", "KH#0004", "KH#0005")],
	[f"{x} nợ gì" for x in ("KH#0003", "KH#0001", "KH#0004", "KH#0005")], "KH#0004, KH#0003",
	["KH#0003", "KH#0001", "KH#0004", "KH#0005"]))
eq("… không sinh mã thứ hai; chuỗi trùng tên nhà cung cấp cũng chỉ một mã", (ma_moi(B, "KH#0005"),
	B.mask({"chain": "Hệ thống thử Năm", "supplier": "Hệ thống thử Năm"}), B.che_chu_go("hệ thống thử năm nợ gì")),
	({"KH#0006": "Hệ thống thử Năm"}, {"chain": "KH#0006", "supplier": "KH#0006"}, "KH#0006 nợ gì"))

print("\n— Tên chuỗi: khác dấu, dấu cách, trùng nhãn kênh, một từ ngắn —")
BANG_CHUOI |= {"Customer Group", "BC Sales History Customer"}
sieu_thi(("ST-1", "Siêu thị thử 01", "Hệ thống thử Tam"), ("ST-2", "Siêu thị thử 02", "Hệ thống thử Tâm"),
	("ST-3", "Siêu thị thử 03", "Abcxy"), ("ST-4", "Siêu thị thử 04", "Nhóm thử MT"),
	("ST-5", "Siêu thị thử 05", "Hệ thống  thử Đôi"))
insert("Customer Group", name="Nhóm thử MT", customer_group_name="Nhóm thử MT")
insert("BC Sales History Customer", name="CU-1", customer_name="Nhóm thử MT")      # khách hệ thống cũ, chưa nối
B = redact.build()
begin(B)
# Viết tay: năm khách, rồi "Abcxy" < "Hệ thống  thử…" (dấu cách) < "Hệ thống thử Tam" < "…Tâm" < "Nhóm thử MT".
eq("hai tên chỉ khác dấu là hai mã; tên trùng một khách của hệ thống cũ không thêm mã", ma_moi(B, "KH#0005"),
	{"KH#0006": "Abcxy", "KH#0007": "Hệ thống  thử Đôi", "KH#0008": "Hệ thống thử Tam", "KH#0009": "Hệ thống thử Tâm",
	"KH#0010": "Nhóm thử MT"})
eq("gõ đúng dấu → đúng chuỗi; lưu hai dấu cách, gõ một → vẫn nhận", B.che_chu_go(
	"Hệ thống thử Tam, hệ thống thử tâm, Hệ thống thử Đôi"), "KH#0008, KH#0009, KH#0007")
eq("chuỗi trùng tên nhóm khách vẫn che, như tên khách đang dùng", (B.mask({"channel": "Nhóm thử MT"}),
	B.che_chu_go("Nhóm thử MT nợ gì")), ({"channel": "KH#0010"}, "KH#0010 nợ gì"))
eq("tên MỘT từ ngắn: gõ đúng như lưu hay VIẾT HOA HẾT thì che; gõ khác kiểu hoa / thường thì không nhận ra (giới hạn đã "
	"chốt, như tên khách)", (B.che_chu_go("Abcxy với ABCXY"), B.che_chu_go("abcxy nợ gì"), B.mask({"chain": "Abcxy"})),
	("KH#0006 với KH#0006", "abcxy nợ gì", {"chain": "KH#0006"}))
BANG_CHUOI -= {"Customer Group", "BC Sales History Customer"}

print("\n— Tên chuỗi: đọc mềm khi app ketoan chưa cài hoặc thiếu cột —")


def thieu(*bo):
	"""Dựng BA_KHACH + một bảng kê, bỏ bảng / cột rồi build: ({mã chuỗi: tên}, câu hỏi nhắc hai chuỗi sau khi che)."""
	sieu_thi(*BA_KHACH)
	insert("MT Payment Advice", chain="Chuỗi thử B", customer="ST-5", status="Nháp")
	for x in bo:
		drop_column(*x) if isinstance(x, tuple) else drop_doctype(x)
	m = redact.build()
	return ma_moi(m, "KH#0006"), m.che_chu_go("Chuỗi thử A và Chuỗi thử B"), m.mask(["ST-1", "Siêu thị thử 05"])


CON_LAI = ["KH#0001", "KH#0005"]
CHI_KHACH = ({"KH#0007": "Chuỗi thử A", "KH#0008": "ThuNghiemMart"}, "KH#0007 và Chuỗi thử B", CON_LAI)
eq("thiếu cột custom_mt_chain → chỉ còn tên ở bảng kê", thieu(("Customer", "custom_mt_chain")),
	({"KH#0007": "Chuỗi thử B"}, "Chuỗi thử A và KH#0007", CON_LAI))
eq("thiếu bảng MT Payment Advice → chỉ còn tên ở hồ sơ khách", thieu("MT Payment Advice"), CHI_KHACH)
eq("có bảng kê mà thiếu cột chain → như trên", thieu(("MT Payment Advice", "chain")), CHI_KHACH)
eq("thiếu cả hai → bộ che như khi chưa có ketoan, không lỗi", thieu(("Customer", "custom_mt_chain"), "MT Payment Advice"),
	({}, "Chuỗi thử A và Chuỗi thử B", CON_LAI))
sieu_thi(*BA_KHACH)
goc_sql = frappe.db.sql


def sql_hong(q, *a, **kw):
	if "tabMT Payment Advice" in q:
		raise RuntimeError("hỏng giả")
	return goc_sql(q, *a, **kw)


frappe.db.sql = sql_hong
try:
	redact.build()
	loi_doc = "không ném"
except RuntimeError as e:
	loi_doc = str(e)
finally:
	frappe.db.sql = goc_sql
eq("bảng có mà câu đọc hỏng → ném, không dựng bộ che thiếu tên", loi_doc, "hỏng giả")

# ══ E7: "đã gửi" = có mặt trong đề bài cuối cùng ═══════════════════════════════════════════════════════════
print("\n— E7: Mask.restrict(text) — chỉ mã có trong đề bài cuối cùng mới được hoàn nguyên —")
M7 = base()
begin(M7)
goi7 = M7.mask({"top": [{"customer": "CUST-0001"}, {"customer": "CUST-0002"}], "ncc": [{"supplier": "SUP-0001"}]})
de_bai = json.dumps({"top": goi7["top"][:1]}, ensure_ascii=False)        # dòng KH#0002, NCC#0001 bị cắt khỏi đề bài
c("E7: có Mask.restrict", callable(getattr(M7, "restrict", None)))
getattr(M7, "restrict", lambda t: None)(de_bai)
eq("E7: mã có trong đề bài → vẫn hoàn nguyên; mã bị cắt khỏi đề bài → để nguyên (lint loại)",
	M7.unmask("KH#0001, KH#0002, NCC#0001"), f"{LAN_ANH}, KH#0002, NCC#0001")
r7 = render.render_insight({"title": "Khách KH#0002", "body": "Cần chăm sóc thêm KH#0001.", "advice": []},
	{"x": {}}, {"x"}, M7)
c("E7: render_insight loại mã đã ghi nhận nhưng không có trong đề bài cuối", r7["ok"] is False
	and "so-tran:KH#0002" in r7["errors"] and ABC not in r7["title"], f"{r7['errors']} {r7['title']!r}")
getattr(M7, "restrict", lambda t: None)("")
eq("E7: restrict với đề bài không còn mã nào → không còn mã nào được hoàn nguyên", M7.unmask("KH#0001"), "KH#0001")
M8 = redact.Mask([("KH-LE", "Khách Lẻ Riêng", {"X-1"})])
M8.mask("X-1")
getattr(M8, "restrict", lambda t: None)('{"a": "KH-LE"}')
eq("E7: mã không theo dạng chuẩn (nơi gọi tự đặt) cũng nhận ra trong đề bài", M8.unmask("Gọi KH-LE"), "Gọi Khách Lẻ Riêng")
M9 = redact.Mask()
getattr(M9, "restrict", lambda t: None)("KH#0001")
eq("E7: Mask rỗng — restrict không lỗi, không đổi gì", M9.unmask("KH#0001"), "KH#0001")

c.done()

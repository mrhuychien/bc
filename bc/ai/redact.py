# -*- coding: utf-8 -*-
"""bc.ai.redact — mã giả khách / nhà cung cấp trước khi gửi gói số cho mô hình (đặc tả §5.4, quyết định D2–D4).

Bảng ánh xạ dựng MỖI LƯỢT từ tabCustomer (name, customer_name) và tabSupplier (name, supplier_name) → "KH#0001…",
"NCC#0001…" (một đối tác một mã, cả mã chứng từ lẫn tên hiển thị cùng về mã đó). Thêm: tên hiển thị CHÉP lúc ghi
(Sales Invoice.customer_name, Purchase Invoice.supplier_name đã duyệt — ERPNext không sửa lại khi đổi tên đối tác; sổ
cát SX Nhat Ky Cat.ten_ncc và SX Danh Gia NCC.ten_ncc của app sx — E6; tên khách của hệ thống cũ BC Sales History
Customer.customer_name — Lịch sử bán hàng, dòng đã nối khách đang dùng) là bí danh của CÙNG mã; đối tác chỉ có ở bảng
chép tên (không còn hồ sơ) vẫn được một mã; tên chép không có mã đi kèm (khách cũ chưa nối, hoặc nối vào khách đã bị
xoá) được mã riêng, mỗi tên một mã; tên chuỗi siêu thị (CHUOI) cũng vậy. Nhãn cố định không phải đối tác (NHAN_CO_DINH:
"Chưa gán chuỗi") không bị che.
Bảng không lưu, không gửi. Path luôn phân giải trên pack GỐC (bc.ai.render) nên số / tên chèn vào lời là thật.

Chi tiết:
- mask (gói số): chuỗi BẰNG ĐÚNG một tên (sau khi bỏ khoảng trắng hai đầu; phân biệt hoa / thường, dấu) → mã. Chuỗi
  không bằng tên nào → mask_text (tên nằm giữa câu). Khoá dict giữ nguyên (path phải phân giải như nhau trên bản gốc
  và bản che); số / ngày / None không đụng tới.
- Đóng chặt theo khoá (D2): chuỗi khác rỗng nằm dưới khoá trong PARTY_KEYS mà không phải tên đã biết → vẫn ra mã: dùng
  mã của đối tác cùng dòng (khoá *_id / khoá đối tác khác của dict đó bằng đúng một tên đã biết) nếu có, không thì
  một mã MỚI (đánh số tiếp sau mã có sẵn) — hoàn nguyên ra đúng chuỗi đó.
- mask_text (chữ tự do, và mọi chuỗi không khớp đúng trong gói số — D3): thay tên đã biết đứng riêng thành từ (không
  dính chữ / số hai bên), chỉ tên ≥ 2 từ (dãy chữ / số: "NPP-B" là 2 từ) hoặc ≥ 6 ký tự (tên ngắn một từ dễ trùng
  chữ thường). Tên dài thắng.
- mask_text(text, tat_ca=True) — chế độ NGẶT cho chữ do MÁY CHỦ đã điền tên thật vào (tiêu đề nhận định đã lưu gửi
  vào bản tin tuần / tháng): thay MỌI tên đã biết đứng riêng thành từ, kể cả tên một từ ngắn ("Hùng", "ABC"). Thay
  nhầm một chữ thường trùng tên thì chấp nhận (che thừa được, lọt tên thì không).
- mask_text(text, tat_ca=True, bo_hoa=True) — cho chữ NGƯỜI DÙNG GÕ (câu hỏi / lịch sử của hỏi đáp P3, ô chuỗi SQL,
  bối cảnh công ty, ghi chú của quản trị): so theo TỪ (_khop_hoi), không so theo ký tự; chữ đưa về NFC và bỏ ký tự vô
  hình trước. Mã giả đã có trong chữ không bị khớp lại. Tên gọi tắt không nhận ra được.
  · Hai bước: chọn chỗ của tên HIỆN HÀNH trước, rồi tên chỉ có ở hệ thống cũ mới lấp chỗ còn trống — thay tên hiện hành
    chỉ khi khớp rõ hơn (_hon_ten_nay). Nạp số cũ không đổi khách mà câu hỏi nhắc tới: "chị Nháp Thị Thử" vẫn là khách
    "Nháp Thị Thử" dù có khách cũ "Chị Nháp".
  · Các tên đè lên nhau thì chọn cách nhận đúng nhiều chữ nhất (_phu): TÊN DÀI thắng tên nằm trong nó dù gõ khác hoa /
    thường hay không dấu — "NPP A" mà thắng "NPP A - TỈNH B" thì câu hỏi thành câu hỏi về KHÁCH KHÁC. Chữ gõ TRÁI dấu
    không được kể: "NPP Thử năm 2024" là "NPP Thử", không phải "NPP Thử Nam". Nhiều tên cùng một đoạn: tên đúng dấu trước
    tên gõ thiếu dấu, trái dấu ("Hoà" = "Hòa" là cùng dấu); rồi đúng dấu câu; rồi đúng hoa / thường.
  · Giữa hai từ của tên (_dau_noi): khoảng trắng và gạch nối, dấu chấm dính liền coi như nhau; dấu phẩy, ngoặc, xuống
    dòng thì thường là chỗ hết một tên: "chị Nháp, anh Thử" là hai người, không phải khách "Chị Nháp Anh".
  · Tên hiện hành: ≥ 3 từ thì bỏ qua dấu và hoa / thường; 2 từ gõ khác dấu chỉ nhận khi đúng là đang gõ tên (_hai_tu).
    Mở đầu bằng từ xưng hô (XUNG_HO) mà từ ấy gõ trái dấu là chữ thường: "có thể", "chỉ còn", "ảnh chụp" không phải
    khách "Cô Thể", "Chị Con", "Anh Chụp". Một từ: ≥ TEN_TOI_THIEU ký tự thì mọi kiểu hoa; ngắn hơn chỉ nhận đúng như lưu
    hoặc VIẾT HOA HẾT ("tâm" trong "trung tâm" không bị che).
  · Tên chỉ có ở hệ thống cũ nhận chặt hơn (_doc_cu): viết hoa như một tên riêng, hoặc gõ thường mà không đọc được thành
    chữ thường — "chị cần", "ba tháng", "thành công" để nguyên dù có khách cũ mang đúng tên ấy.
- Nhãn che chắn (NHAN_KENH, NHAN_TINH, NHAN_CHUNG — chế độ ngặt và chữ người dùng gõ): tên nằm LỌT TRONG một nhãn dài
  hơn không bị thay ("Hà" trong "Hà Nội", "Nam" trong "Quảng Nam"); chữ khớp nhãn mà chỉ giống tên khi bỏ dấu là nhãn
  ("Quảng Trị" không phải khách "Quang Trí"). Có chữ TRÁI dấu với nhãn, hay có dấu câu ở giữa, thì không phải nhãn, nên
  tên khách đứng ngay sau chữ khách / anh / chủ vẫn bị thay: "Khách Lê …" không phải "Khách lẻ", "khách Hằng" không
  phải "Khách hàng" (_la_chu_cua_nhan).
- Hai đối tác trùng một chuỗi: chuỗi về mã của đối tác đứng TRƯỚC (khách trước NCC, trong mỗi loại theo `name` tăng
  dần; tên trên hồ sơ trước bí danh từ hoá đơn; tên của hệ thống cũ sau mọi tên hiện hành, kể cả khi hai tên chỉ trùng
  nhau ở dạng khớp lỏng). Hoàn nguyên vẫn ra đúng tên hiển thị của mã đó.
- Tên chép đọc bằng SELECT DISTINCT theo collation nhị phân (DUNG_CHUOI): utf8mb4_unicode_ci của Frappe coi "Lan" =
  "Lân" = "LAN" nên gộp mất một tên; hai tên chỉ khác dấu / hoa thường đều phải là tên đã biết.
- Tên chuỗi siêu thị của app ketoan (CHUOI: Customer.custom_mt_chain, MT Payment Advice.chain): tên phía khách không có
  hồ sơ đi kèm, mỗi tên một mã — tên gõ trong câu hỏi, ô kết quả SQL và khoá "chain" của gói số cùng ra một mã nên mô
  hình nối được chúng với nhau. Trùng tên hay mã một khách (chỉ khác hoa / thường, dấu câu cũng là trùng) thì dùng mã
  giả của khách đó, không sinh mã thứ hai cho cùng một chữ. Theo đúng luật của tên khách đang dùng, kể cả giới hạn của
  nó: tên MỘT từ ngắn hơn TEN_TOI_THIEU ký tự mà gõ khác kiểu hoa / thường ("abcxy" cho chuỗi "Abcxy") thì không nhận
  ra, chữ đi ra nguyên; gõ đúng như lưu hoặc VIẾT HOA HẾT thì nhận.
- Khoảng trắng: tên (hồ sơ, chép, hệ thống cũ) có khoảng trắng đôi / NBSP / tab bên trong thêm một bí danh cùng mã đã
  gộp khoảng trắng — hồ sơ ghi "A  B", người dùng gõ "A B" vẫn che. Bí danh này đứng sau mọi tên nguyên văn: "A B" là
  tên của đối tác khác thì vẫn về mã của đối tác đó.
- Khách của hệ thống cũ chỉ là "đã nối" khi liên kết bằng ĐÚNG từng ký tự `name` của một khách đang có (so ở Python —
  collation nhận nhầm khách tên gần giống). Liên kết treo (khách đã bị xoá) = chưa nối: hai tên cũ cùng treo vào một
  khách đã xoá là hai mã, hoàn nguyên ra đúng từng tên.
- Tên CHỈ có ở hệ thống cũ (không bằng mã / tên hồ sơ / tên chép nào của khách và NCC) mà trùng một NHÃN báo cáo hay
  dùng (_nhan_bao_cao: kênh bán, Customer Group, Territory, Item Group, tỉnh, chữ chung như "Khách lẻ"; kể cả "Kênh NPP",
  "Tỉnh Hải Dương" — _la_nhan; không phân biệt hoa / thường, chỗ đặt dấu thanh, khoảng trắng — nhưng PHẢI cùng dấu): chỉ
  thành mã khi là NGUYÊN chuỗi dưới khoá trong PARTY_KEYS. Ở mọi chỗ khác — khoá khác của gói số, chữ tự do, câu hỏi —
  để nguyên: khách cũ tên "Du lịch" mà che cả nhãn kênh "Du lịch" thì đề bài mất nghĩa, còn cái nhãn thì không lộ ai.
  Khác dấu là tên người ("Quang Trí", "Khánh Hoa"): che như mọi tên cũ, trừ khi câu gõ không dấu đọc được cả hai cách
  thì đọc là nhãn. Tên hồ sơ / tên chép trùng nhãn vẫn che mọi nơi.
- Tên CHỈ có ở hệ thống cũ, một từ, < TEN_TOI_THIEU ký tự ("Bống", "kẹo", "KEM") hoặc là một âm tiết dài mấy cũng vậy
  ("Nguyên"): không thay trong chữ do máy chủ dựng (chế độ ngặt; gói số, trừ dưới khoá đối tác) — số đang chạy không thể
  chứa tên đó, mà "Kho Nguyên liệu" thì có; trong chữ người dùng gõ chỉ thay khi viết như tên riêng (_mot_tu_cu): "của
  Bống" có; "Bống giao mấy chuyến", "gói kẹo này" không.
- Đọc bảng tên HỎNG (bảng có, câu đọc lỗi) → ném lỗi, lượt gọi AI dừng: bộ mã thiếu một nguồn tên thì tên của nguồn đó
  đi ra ngoài mà không ai biết. Thiếu bảng / thiếu cột vẫn là đọc mềm. Đọc hỏng bảng NHÃN chỉ che thừa → bỏ qua.
- Chỉ mã ĐÃ GỬI mới được hoàn nguyên / bỏ (D4): mọi mã do mask / mask_text phát ra được ghi lại; begin() xoá bản ghi
  (nơi gọi gọi trước khi dựng đề bài mỗi nhóm). Mask chưa từng begin() cũng vậy: mã chỉ tính là đã gửi khi đã phát ra.
  Mã không có trong bản ghi (mô hình bịa / liệt kê) để nguyên cho lint của bc.ai.render bắt.
- restrict(text) (E7): nơi gọi đưa ĐỀ BÀI CUỐI CÙNG (sau khi bc.ai.prompt.build_user cắt danh sách) — chỉ mã có mặt
  trong đó còn là "đã gửi"; mã của dòng bị cắt khỏi đề bài thành mã lạ.
- Mã giả trong lời chỉ được nhận khi đứng riêng thành một từ ("KH#0001," được; "KH#00012", "KH#0001x" không).
"""

from __future__ import annotations

import re
import unicodedata
from typing import NamedTuple

import frappe

# (DocType, cột tên hiển thị, tiền tố mã giả, [(DocType chép tên, cột mã đối tác, cột tên chép, chỉ bản đã duyệt)])
# — thứ tự = ưu tiên. Tên CHÉP lúc ghi (không sửa lại khi đổi tên đối tác): hoá đơn đã duyệt của ERPNext; sổ cát và
# đánh giá NCC của app sx (E6 — "Nguồn: <tên NCC>" trong lời ATTP); tên khách của hệ thống cũ (bc.api.ls_nap — cột
# customer nối khách đang dùng: dòng đã nối là bí danh của mã khách đó, dòng chưa nối / treo được mã riêng theo tên).
NGUON = (
	("Customer", "customer_name", "KH", (("Sales Invoice", "customer", "customer_name", True),
		("BC Sales History Customer", "customer", "customer_name", False))),
	("Supplier", "supplier_name", "NCC", (("Purchase Invoice", "supplier", "supplier_name", True),
		("SX Nhat Ky Cat", "ncc_cat", "ten_ncc", False), ("SX Danh Gia NCC", "supplier", "ten_ncc", False))),
)
# Nguồn chép tên là dữ liệu hệ thống CŨ (Lịch sử bán hàng): luật riêng cho liên kết treo và tên trùng nhãn — build().
HE_THONG_CU = frozenset({"BC Sales History Customer"})
# Tên chuỗi siêu thị (DocType, cột). Chuỗi không có hồ sơ riêng: tên chỉ là giá trị khai trên khách và trên bảng kê thanh
# toán của chuỗi — đúng hai nguồn ketoan lấy chuỗi của từng khách, nên có đủ mọi tên bc.api.cn đặt dưới khoá "chain".
CHUOI = (("Customer", "custom_mt_chain"), ("MT Payment Advice", "chain"))
# Cột đọc theo ĐÚNG chuỗi để DISTINCT trong SQL không gộp mất tên: collation mặc định utf8mb4_unicode_ci coi "Lan" =
# "Lân" = "LAN". utf8mb4_bin chỉ còn bỏ qua dấu cách ở CUỐI chuỗi (PAD SPACE) — Mask cũng bỏ khoảng trắng hai đầu.
# CONVERT trước: cột còn là utf8mb3 (bảng rất cũ) mà COLLATE thẳng thì câu lỗi, _doc nuốt lỗi và mất cả nguồn tên.
DUNG_CHUOI = "CONVERT(`{}` USING utf8mb4) COLLATE utf8mb4_bin"
# Nhãn mà báo cáo và câu hỏi dùng như chữ thường (_nhan_bao_cao): tên bản ghi của các DocType này trên site …
NHAN_BANG = ("Customer Group", "Territory", "Item Group")
# … kênh bán (khoá và nhãn của bc.api._common.CHANNEL_LABELS) và tên tỉnh cũ, mới, viết đời thường (bc.api._provinces).
# Hai bảng này là bản CHÉP: module đứng riêng, không nhập gì của bc (test_ai_render); test_ls_ai so với bảng gốc.
NHAN_KENH = frozenset({"NPP", "MT", "Du lịch", "dulich", "Showroom", "Khác"})
NHAN_TINH = frozenset({
	"Hà Nội", "Cao Bằng", "Lạng Sơn", "Quảng Ninh", "Lai Châu", "Điện Biên", "Sơn La", "Thanh Hóa", "Nghệ An", "Hà Tĩnh",
	"Thừa Thiên Huế", "Huế", "Tuyên Quang", "Hà Giang", "Lào Cai", "Yên Bái", "Thái Nguyên", "Bắc Kạn", "Phú Thọ",
	"Vĩnh Phúc", "Hòa Bình", "Bắc Ninh", "Bắc Giang", "Hưng Yên", "Thái Bình", "Hải Phòng", "Hải Dương", "Ninh Bình",
	"Hà Nam", "Nam Định", "Quảng Trị", "Quảng Bình", "Đà Nẵng", "Quảng Nam", "Quảng Ngãi", "Kon Tum", "Gia Lai",
	"Bình Định", "Khánh Hòa", "Ninh Thuận", "Lâm Đồng", "Đắk Nông", "Bình Thuận", "Đắk Lắk", "Phú Yên",
	"TP. Hồ Chí Minh", "Bình Dương", "Bà Rịa-Vũng Tàu", "Đồng Nai", "Bình Phước", "Tây Ninh", "Long An", "Cần Thơ",
	"Sóc Trăng", "Hậu Giang", "Vĩnh Long", "Bến Tre", "Trà Vinh", "Đồng Tháp", "Tiền Giang", "An Giang", "Kiên Giang",
	"Cà Mau", "Bạc Liêu",
	"Hồ Chí Minh", "HCM", "TP HCM", "TPHCM", "Sài Gòn", "Saigon", "Bà Rịa", "Vũng Tàu", "Bà Rịa Vũng Tàu", "TT Huế",
	"Daklak", "Dac Lac", "Kontum", "Bac Can",
})
# Chữ chung của việc bán hàng: hệ thống cũ có "khách" mang những tên này, mà câu hỏi và báo cáo cũng dùng chúng như chữ
# thường. Dòng cuối: chữ thường có một phần đọc như tên người.
NHAN_CHUNG = frozenset({"Khách lẻ", "Khách hàng", "Khách vãng lai", "Bán lẻ", "Bán hàng", "Kinh doanh", "Kế toán",
	"Nhân sự", "Sản xuất", "Văn phòng", "Nội bộ", "Nhân viên", "Nhà cung cấp", "Nhà phân phối", "Siêu thị", "Công ty",
	"Quà biếu", "Quà tặng", "Quà biếu tặng", "Quà Tết", "Hàng mẫu", "Hàng tặng", "Hàng biếu", "Khuyến mãi", "Hội chợ",
	"Miền Bắc", "Miền Trung", "Miền Nam", "Miền Tây", "Việt Nam", "Ngân hàng", "Chủ Nhật", "Ảnh hưởng", "Ghi chú"})
# Tên cũ = một trong các chữ này + một nhãn ("Kênh NPP", "Tỉnh Hải Dương") cũng là nhãn. Viết không dấu, theo từ.
DAU_NHAN = (("kenh",), ("nhom",), ("tinh",), ("thanh", "pho"), ("tp",), ("khu", "vuc"), ("khach",))
# Từ xưng hô hay đứng đầu tên khách {không dấu: viết đúng}. Gõ sai dấu / thiếu dấu thì thành chữ thường: có, chỉ, chủ, ở.
XUNG_HO = {"anh": "anh", "chi": "chị", "co": "cô", "chu": "chú", "bac": "bác", "em": "em", "ong": "ông", "o": "ô",
	"ba": "bà", "di": "dì", "cau": "cậu", "mo": "mợ", "thim": "thím", "be": "bé", "me": "mẹ", "bo": "bố", "cu": "cụ"}
HAY_LAN = frozenset(XUNG_HO) - {"anh", "em", "ong", "thim"}      # gõ không dấu là chữ rất thường gặp
TRUOC_TEN = frozenset({"cua", "cho", "voi"})     # sau của / cho / với là tên người, không phải "có…", "chỉ…"
# Từ xưng hô viết tắt đứng đầu tên cũ: "A Nháp", "C Nháp".
VIET_TAT = frozenset({"a", "c", "e"})
# Chữ chỉ loại khách đứng đầu tên ("Đại lý Thử", "NPP Thử"): không phải phần tên riêng.
LOAI_KHACH = (
	"đại lý", "cửa hàng", "nhà hàng", "nhà thuốc", "nhà phân phối", "siêu thị", "công ty", "khách sạn",
	"khách hàng", "khách lẻ", "tạp hoá", "hộ kinh doanh", "trạm dừng", "điểm dừng", "sân bay", "npp", "khách",
	"shop", "quán", "tiệm", "cty", "hkd", "st", "đl")

# ── Tên CHỈ có ở hệ thống cũ gõ như chữ thường (_la_chu_thuong): những cách đọc khác của cùng mấy chữ ấy. Bảng viết đủ
# dấu; câu gõ không dấu so theo chữ bỏ dấu. Dấu *: bỏ dấu thì trùng một tên rất thường gặp ("anh tai" là "anh Tài") nên
# chỉ kể khi gõ đủ dấu.
# Từ ghép có một tiếng hay dùng làm tên người; mỗi nhóm: tiếng đầu, rồi các tiếng đứng sau nó.
TU_GHEP = """
	an toàn tâm; ảnh hưởng chụp; bảo hành vệ mật hiểm dưỡng trì đảm quản; bền vững; biên bản lợi độ; bảng này số giá
	kê lương tính biểu tổng; bình thường quân luận ổn; bút toán; cá nhân; cảnh báo; cập nhật; chất lượng; chi tiết
	phí nhánh tiền trả tiêu thưởng lương hộ quỹ hàng tháng năm cho bao mua ngoài khác thu hoa phiếu hết; chính sách
	xác thức là chủ; chú ý trọng thích; chủ yếu nhật; chuyên gia môn cần viên dụng biệt nghiệp; chứng minh; công nợ
	ty nhân nhật khoán đoạn bố thức cụ việc tác khai suất trình bằng đoàn nghiệp nghệ; doanh số thu nghiệp nhân;
	dung lượng sai; duy trì nhất; đã chấm chốt giao thu trả duyệt nhập xuất bán mua đặt gửi làm sửa huỷ có được qua;
	đại lý diện lượng; đạt được mục chỉ bao yêu trên dưới gần hơn mức kế chuẩn doanh; đề nghị; định kỳ nghĩa mức
	dạng vị giá hướng mua bán làm; đoàn khách xe thể kiểm; đồng bộ hồ ý thời đều nghiệp nhất; gia hạn công đình tăng
	vị; giá thành; giao hàng dịch cho nhận việc xe đủ trễ tiền; hàng hoá ngày tháng năm tuần quý tết loạt tồn mẫu
	lỗi về; hằng ngày tháng năm tuần quý; hành chính động trình khách; hiển thị; hiện tại nay hành trạng trường đang
	có; hiệu quả lực suất chỉnh; hình thành; hoa hồng quả văn; hoà vốn bình giải; hoá đơn chất; hoàn thành tất toàn
	tiền trả thiện cảnh hàng lại vốn; hoạt động; hội chợ nghị đồng ý; hợp đồng lệ lý tác nhất pháp thức; hưng thịnh;
	hương vị liệu; hữu ích hạn cơ; kế hoạch toán tiếp; khánh thành; khoa học; khối lượng; khuyến mãi mại nghị khích;
	kim loại ngạch; kinh doanh phí nghiệm tế; kỳ này trước sau vọng tới hạn; liên quan hệ tục kết doanh tiếp; lịch
	sử; lợi nhuận ích thế; lương tháng thưởng khoán cơ cứng công; lưu ý trữ lại kho; lý do; mai anh chị em mình tôi
	bác; mạnh nhất hơn mẽ; minh bạch hoạ chứng; môi trường; năm nay trước ngoái qua sau tới tài nào; nghĩa là vụ;
	nghị quyết định; nguyên liệu nhân văn tắc vật giá tem đai trạng vẹn kiện quán; ngân hàng sách quỹ; nhận hàng
	được tiền đơn xét; nhân viên sự công lực đôi dịp khẩu với; nhật ký trình; nội bộ dung địa; pháp nhân; phát hành
	hiện sinh triển lương đạt hàng thưởng; phân phối tích loại bổ xưởng công quyền; phong phú cách trào bì; phúc
	lợi; phương án pháp thức tiện châm; quan trọng tâm hệ điểm sát; quản lý trị đốc; quốc gia tế khánh lộ; quý này
	trước sau khách nào tới đầu cuối gần; quyết định toán liệt tâm; quyền lợi truy xem hạn; riêng tư; sản lượng phẩm
	xuất; sang tháng năm tuần quý kho tên trang; sáng nay mai qua sớm; sinh nhật ra viên hoạt; số lượng dư; sử dụng;
	sự cố kiện thật việc vụ; tài khoản liệu chính sản xế trợ khoá; tâm lý điểm; tăng trưởng cường đều thêm; tập
	trung; thái độ; thanh toán lý khoản tra; thành công phẩm tiền phố lập viên phần tích đạt một hai tựu; thảo luận;
	thắng lợi lớn; thân thiện thiết; thị trường phần xã trấn; thịnh vượng; thống nhất kê; thu tiền nợ hồi nhập chi
	mua hàng về được đủ bao thêm gọn ngân hút hoạch lãi hộ hẹp; thuận lợi tiện; thư viện ký mời mục; thương hiệu mại
	lượng vụ; thưởng tết cho tháng nóng doanh năm lễ đạt phạt; tiến độ hành trình triển bộ; tín dụng hiệu nhiệm
	chấp; tình hình trạng huống; tính toán theo lại đến từ cả trên ra giúp năng cho thêm tới được; toàn bộ quốc công
	hệ diện phần thể kênh miền; tổng hợp; trang chủ trại trí bị thiết này sau trước đầu cuối nào in; trạng thái;
	trọng lượng tâm yếu điểm số tải; trung bình tâm thu quốc gian thành thực; trường hợp học; trưởng phòng nhóm ban
	bộ; tư vấn nhân liệu cách; tường thuật minh; tỷ lệ; vân tay; văn bản phòng hoá thư minh; viết tắt hoa lại tay
	sai thêm; vui lòng vẻ; xử lý; ý kiến nghĩa; yên tâm
"""
SO_DEM = "hai ba bốn tư* năm* sáu bảy tám chín mười"
DON_VI = """
	năm tháng quý tuần ngày giờ phút lần lượt đơn mã loại khách kênh tỉnh miền kho xe chuyến hộp thùng gói cân kg
	tấn triệu tỷ nghìn ngàn trăm chục mươi đồng người cái chiếc dòng cột điểm phần nhóm mặt lô bộ cấp
"""
# Hay đứng ngay sau "anh / chị …", ngay sau "khách / đại lý …".
SAU_XUNG_HO = """
	cần muốn xem hỏi gửi nhờ nhớ tính* nhận* lập thích giao duyệt* viết* làm* dùng* thử* tìm lấy đặt* mua bán trả
	báo* gọi nói sửa thêm chọn chốt nghỉ* đi về có còn không chưa đã đang* sẽ vừa mới cũng vẫn* nên phải được bị là
	thì* và với cho ở này nào kia ấy đều hay nếu để biết thấy nghe hiểu* tin* nhắc định* tự*
"""
SAU_LOAI = """
	mới cũ lớn nhỏ to chính khác lẻ sỉ nào này kia đó ấy quen lạ xa gần tại ở trong ngoài trên dưới có còn không
	chưa đã đang sẽ vừa cũng phải được bị là thì và với cho của từ đến theo nợ trả mua đặt lấy nhận bán thu chi
"""
# Số đứng sau là số thứ tự ("trang 2", "kho 02"), hay số đếm ("thu 5 triệu"; "Thử 05" thì là số hiệu của cái tên).
TRUOC_SO = "trang quý năm tháng tuần ngày ca tổ lô kho bàn đợt kỳ lớp khu cụm phòng nhóm loại hạng mã số giờ thứ"
TRUOC_DEM = "thu chi đạt trả giao tính cần mua bán lấy nhận từ* đến trên dưới còn được"
# Một chữ cái đứng sau là tên loại, tên cột: "loại A", "kho C" — không phải "A Nháp", "C Nháp".
TRUOC_CHU = """
	loại nhóm hạng* phần cột mục kho lô* ca* tổ* khu dãy* bảng dòng* mẫu* ô* lớp khối vòng mã* bản* chuyền máy*
"""

# Khoá trong payload bc.api.* chứa TÊN / mã khách, NCC (đã soát kd, tet, cn, vc, attp: "customer", "customer_id",
# "chain" của cong-no; "supplier" của phai-tra). Không có khoá chứa tên hàng, kho, hãng xe, xe, bộ phận, tỉnh.
PARTY_KEYS = {"customer", "customer_name", "customer_id", "khach", "khach_hang", "chain"}
SUPPLIER_KEYS = {"supplier", "supplier_name", "supplier_id", "ncc", "nha_cung_cap"}
# Nhãn CỐ ĐỊNH của bc.api.* nằm dưới khoá đối tác mà không phải đối tác (E6) — không bao giờ che. Đã soát bc/api/*.py:
# cn.py ghi "Chưa gán chuỗi" (NO_CHAIN) vào "chain" cho các siêu thị chưa khai chuỗi.
NHAN_CO_DINH = frozenset({"Chưa gán chuỗi"})

TEN_TOI_THIEU = 6        # mask_text: tên MỘT từ ngắn hơn không thay trong chữ tự do (tên ≥ 2 từ thì luôn thay;
                         # "từ" = dãy chữ / số: "NPP-B", "Co.op", "Hà An" là 2 từ — "Hùng", "ABC" là 1)
_MA = re.compile(r"(?<![^\W_])(?<!#)[A-Za-z]+#\d+(?![^\W_])(?!#)")     # dạng mã giả chuẩn: KH#0001, NCC#0012
_TU = re.compile(r"\w+")
_TU_GO = re.compile(r"[^\W_]+")         # từ của chữ người dùng gõ: "_" là dấu nối ("Chị_Nháp", "_Chị Nháp_")
# Ký tự vô hình lẫn trong chữ chép từ trang web / file: gạch nối mềm, rộng 0, đổi chiều chữ, BOM.
_VO_HINH = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_RONG_0 = re.compile("(?<=[^\\W\\d_])\u200b(?=[^\\W\\d_])")
_GACH = "-\u2010\u2011\u2012\u2013\u2014\u2015\u2212"      # gạch nối, gạch ngang, dấu trừ
_NHE = frozenset(_GACH + "/&+,()[]'’\"“”_·")       # dấu câu nhẹ: có thể nằm giữa hai từ của một tên
_DINH = frozenset(_GACH + ".'’_")                  # nối liền hai từ: "Co.op", "Hoa-Mai"
_THOI_GIAN = re.compile(r"nam (?:19|20)\d\d|(?:thang|quy|tuan|ngay) \d\d?")     # câu gõ không dấu
_NAY = re.compile(r"(?:nam|thang|quy|tuan|ngay) (?:nay|truoc|sau|qua)")             # như trên, sau một nhãn
_THANH = frozenset("\u0300\u0301\u0303\u0309\u0323")     # năm dấu thanh ở dạng NFD: huyền, sắc, ngã, hỏi, nặng
# Một âm tiết tiếng Việt viết không dấu: "nguyen", "hoa" — không phải "emart", "thunghiem".
_AM_TIET = re.compile(r"(?:ngh?|gh?|gi|kh?|ch?|nh?|ph|qu|th?|tr|[bdhlmrsvx])?"
	r"(?:[aeiouy]|ai|ao|au|ay|eo|eu|ia|ie|iu|oa|oe|oi|ua|ue|ui|uo|uu|uy|ye|ieu|yeu|oai|oay|oeo|uay|uoi|uou|uya|uye|uyu)"
	r"(?:ch|ng|nh|[cmnpt])?")


def _tien_to(ma: str) -> str | None:
	m = re.fullmatch(r"([A-Za-z]+)#(\d+)", ma)
	return m.group(1) if m else None


class Mask:
	"""Bộ mã giả của một lượt chạy. Mask() rỗng = không che gì (ai_mask_parties tắt)."""

	def __init__(self, parties=None, on=None):
		"""parties: [(mã_giả, tên_hiển_thị, {các chuỗi cần thay})]. on: bật đóng chặt theo khoá (mặc định: có parties)."""
		self._ma: dict = {}      # chuỗi cần thay (đã bỏ khoảng trắng hai đầu) → mã giả
		self._ma_khoa: dict = {}  # như trên, nhưng CHỈ thay khi đứng dưới PARTY_KEYS (tên khách cũ trùng nhãn báo cáo)
		self._ten: dict = {}     # mã giả → tên hiển thị thật
		self._gui: set = set()   # mã đã phát ra (đã gửi) từ lần begin() gần nhất
		self._so: dict = {}      # tiền tố → số lớn nhất đã dùng (mã mới đánh tiếp)
		self._cu: set = set()    # chuỗi của _ma CHỈ có ở hệ thống cũ (build) — luật riêng, xem docstring
		self.on = bool(parties) if on is None else bool(on)   # Mask() rỗng: tắt che, kể cả theo khoá
		for ma, ten, chuoi in (parties or ()):
			ma = str(ma)
			if ma in self._ten:
				continue
			ds = [s.strip() for s in (chuoi or ()) if isinstance(s, str) and s.strip()]
			self._ten[ma] = ten.strip() if isinstance(ten, str) and ten.strip() else (sorted(ds)[0] if ds else ma)
			self._dem(ma)
			for s in ds:
				self._ma.setdefault(s, ma)      # trùng chuỗi: đối tác đứng trước giữ
		self._dung_lai()

	# ── nội bộ ──
	def _dem(self, ma: str) -> None:
		m = re.fullmatch(r"([A-Za-z]+)#(\d+)", ma)
		if m:
			self._so[m.group(1)] = max(self._so.get(m.group(1), 0), int(m.group(2)))

	def _dung_lai(self) -> None:
		"""Dựng lại chỉ mục (sau khi thêm chuỗi / mã)."""
		# Mã không theo dạng chuẩn (nơi gọi tự đặt) → soát bằng biểu thức riêng, dài trước.
		le = sorted((m for m in self._ten if not _MA.fullmatch(m)), key=len, reverse=True)
		self._le = re.compile(r"(?<![\w#])(?:" + "|".join(map(re.escape, le)) + r")(?![\w#])") if le else None
		self._chi_muc = None     # mask_text: {từ đầu: [tên, dài trước]}, dựng khi cần
		self._chi_muc_het = None  # như trên, chế độ ngặt (mọi tên, kể cả một từ ngắn)
		self._chi_muc_hoi = None  # bo_hoa: ({các từ không dấu của tên: [_Ten]}, {từ đầu: số từ của tên, dài trước})

	def _alias(self, s, ma: str, cu: bool = False) -> None:
		"""Thêm chuỗi s làm bí danh của mã (đã có chuỗi đó thì giữ mã cũ). cu: chuỗi chỉ có ở hệ thống cũ."""
		s = s.strip() if isinstance(s, str) else ""
		if s and ma in self._ten and s not in self._ma:
			if cu:
				self._cu.add(s)
			self._them(s, ma)

	def _them(self, s: str, ma: str) -> None:
		self._ma[s] = ma
		self._chi_muc = self._chi_muc_het = None
		if self._chi_muc_hoi is not None:      # thêm thẳng: tên lạ gặp dần trong kết quả công cụ, khỏi dựng lại cả bảng
			self._ghi_hoi(s, ma)

	def _alias_khoa(self, s: str, ma: str) -> None:
		"""Như _alias, nhưng chuỗi chỉ thành mã dưới PARTY_KEYS: không vào _ma nên không lượt khớp chữ nào thấy nó."""
		s = s.strip()
		if s and ma in self._ten and s not in self._ma:
			self._ma_khoa.setdefault(s, ma)

	def _tra(self, s: str, khach: bool):
		"""Mã của chuỗi bằng ĐÚNG một tên (None: không có). khach: chuỗi nằm dưới khoá khách → xét cả _ma_khoa."""
		return (self._ma_khoa.get(s) if khach else None) or self._ma.get(s)

	def _phat(self, ma: str) -> str:
		self._gui.add(ma)
		return ma

	def _ma_moi(self, s: str, tien_to: str) -> str:
		"""Chuỗi dưới khoá đối tác không khớp tên nào → mã mới, hoàn nguyên ra đúng chuỗi đó."""
		n = self._so.get(tien_to, 0) + 1
		ma = f"{tien_to}#{n:04d}"
		while ma in self._ten:
			n += 1
			ma = f"{tien_to}#{n:04d}"
		self._so[tien_to] = n
		self._ten[ma] = s
		self._them(s, ma)
		return ma

	def _cu_mot_tu(self, s: str) -> bool:
		"""Tên chỉ có ở hệ thống cũ, một từ ngắn hoặc một âm tiết: không thay trong chữ do máy chủ dựng (docstring)."""
		return s in self._cu and (_la_ten_ngan(s) or _la_mot_am_tiet(s))

	def _chi_muc_ten(self, tat_ca: bool = False) -> dict:
		cm = self._chi_muc_het if tat_ca else self._chi_muc
		if cm is None:
			cm = {}
			for s in self._ma:
				if self._cu_mot_tu(s) or (not tat_ca and _la_ten_ngan(s)):
					continue
				m = _TU.match(s)
				cm.setdefault(m.group(0) if m else "", []).append(s)     # "" = tên mở đầu bằng ký tự không phải chữ
			for ds in cm.values():
				ds.sort(key=len, reverse=True)
			if tat_ca:
				self._chi_muc_het = cm
			else:
				self._chi_muc = cm
		return cm

	# ── công khai ──
	def begin(self) -> None:
		"""Bắt đầu một đề bài mới: quên các mã đã gửi trước đó (chỉ mã gửi SAU lần này mới được hoàn nguyên)."""
		self._gui = set()

	def mask(self, obj):
		"""Bản SAO sâu của obj (dict / list / scalar): chuỗi bằng đúng một tên → mã giả; chuỗi khác → mask_text; chuỗi
		dưới khoá đối tác (PARTY_KEYS / SUPPLIER_KEYS) chưa biết → mã cùng dòng hoặc mã mới. Không đổi obj gốc."""
		return self._mask(obj, None, None)

	def _mask(self, obj, key, dong):
		if isinstance(obj, dict):
			return {k: self._mask(v, k, obj) for k, v in obj.items()}
		if isinstance(obj, list):
			return [self._mask(v, key, None) for v in obj]
		if isinstance(obj, tuple):
			return tuple(self._mask(v, key, None) for v in obj)
		if isinstance(obj, str):
			s = obj.strip()
			if s in NHAN_CO_DINH and (key in PARTY_KEYS or key in SUPPLIER_KEYS):
				return obj
			tien_to = "KH" if key in PARTY_KEYS else "NCC" if key in SUPPLIER_KEYS else None
			ma = self._tra(s, tien_to == "KH")
			if ma is not None:
				return obj if tien_to is None and self._cu_mot_tu(s) else self._phat(ma)
			if tien_to and s and self.on:
				ma = self._cung_dong(dong, key, tien_to)
				if ma is None:
					ma = self._ma_moi(s, tien_to)
				else:
					self._alias(s, ma)
				return self._phat(ma)
			return self.mask_text(obj)
		return obj

	def _cung_dong(self, dong, key, tien_to):
		"""Mã của đối tác cùng dòng (dict chứa chuỗi): khoá *_id trước, rồi các khoá đối tác khác cùng loại."""
		if not isinstance(dong, dict):
			return None
		khoa = PARTY_KEYS if tien_to == "KH" else SUPPLIER_KEYS
		ung = sorted((k for k in dong if k != key and isinstance(k, str) and (k in khoa or k.endswith("_id"))
			and (k in khoa or k[:-3] in khoa)), key=lambda k: (not k.endswith("_id"), k))
		for k in ung:
			v = dong.get(k)
			ma = self._tra(v.strip(), tien_to == "KH") if isinstance(v, str) else None
			if ma is not None and _tien_to(ma) in (tien_to, None):
				return ma
		return None

	# ── chữ người dùng gõ: so theo từ ──
	def _ghi_hoi(self, s: str, ma: str) -> None:
		"""Ghi tên s vào chỉ mục câu hỏi. Tên không có chữ / số nào thì bỏ."""
		t = _Ten(s, ma, s in self._cu)
		if not t.tu:
			return
		cm, dai = self._chi_muc_hoi
		cm.setdefault(t.tran, []).append(t)
		ds = dai.get(t.tran[0], ())
		if len(t.tu) not in ds:
			dai[t.tran[0]] = tuple(sorted((*ds, len(t.tu)), reverse=True))

	def _khop_hoi(self, text: str, tat_ca: bool) -> str:
		"""Hai bước. Một: chỉ xét tên HIỆN HÀNH — đúng các đoạn sẽ che khi chưa nạp số cũ. Hai: thêm tên chỉ có ở hệ thống
		cũ vào chỗ còn trống; chỗ đã có tên hiện hành thì phải khớp rõ hơn mới thay được (_hon_ten_nay)."""
		if self._chi_muc_hoi is None:
			self._chi_muc_hoi = ({}, {})
			for s, ma in self._ma.items():
				self._ghi_hoi(s, ma)
		cau = _Cau(text)
		nay, cu = self._doan(cau, tat_ca)
		nay = _phu(_can(cau, nay), len(cau.tu))
		if cu:
			them = []
			for x in _can(cau, cu):
				de = [y for y in nay if y.a < x.b and x.a < y.b]
				if not de:
					them.append(x)
				elif _hon_ten_nay(x, de):         # mang theo cân của các tên bị thay: tên cũ khác không đẩy được
					them.append(x._replace(can=x.can + sum(y.can for y in de)))
			nay = _phu(nay + them, len(cau.tu))
		return self._viet(text, cau, nay)

	def _doan(self, cau, tat_ca: bool) -> tuple:
		"""([đoạn đọc được thành tên hiện hành], [… thành tên chỉ có ở hệ thống cũ]). Cùng một đoạn có nhiều tên thì lấy
		tên viết gần nhất: đúng dấu, rồi đúng dấu câu, rồi đúng hoa / thường, rồi tên đứng trước."""
		cm, dai = self._chi_muc_hoi
		ra = ([], [])
		for i, tu in enumerate(cau.tran):
			for n in dai.get(tu, ()):
				tot = [None, None]
				for t in cm.get(cau.tran[i:i + n], ()) if i + n <= len(cau.tu) else ():
					gan = (_doc_cu if t.cu else _doc_nay)(cau, i, t, tat_ca)
					if gan is not None and (tot[t.cu] is None or gan < tot[t.cu][0]):
						tot[t.cu] = (gan, t)
				for ds, x in zip(ra, tot):
					if x is not None:
						ds.append(_Doan(i, i + n, 0, x[0], x[1]))
		return ra

	def _viet(self, text: str, cau, doan: list) -> str:
		"""text với mỗi đoạn thay bằng mã giả."""
		out, cuoi = [], 0
		for x in doan:
			a, b, t = cau.tu[x.a][1], cau.tu[x.b - 1][2], x.ten
			# thay luôn dấu câu mở đầu / kết thúc của chính cái tên ("(HN) Anh A"), ngoặc đóng của ngoặc nằm trong đoạn
			if t.dau and text.endswith(t.dau, cuoi, a):
				a -= len(t.dau)
			if t.duoi and text.startswith(t.duoi, b):
				b += len(t.duoi)
			elif text[b:b + 1] == ")" and text.count("(", a, b) > text.count(")", a, b):
				b += 1
			# mã giả chỉ được nhận khi đứng riêng thành từ: chèn dấu cách khi dính chữ, số
			truoc = out[-1][-1:] if out and a == cuoi else text[a - 1:a] if a else ""
			out += (text[cuoi:a], " " if truoc.isalnum() else "", self._phat(t.ma))
			if text[b:b + 1].isalnum():
				out.append(" ")
			cuoi = b
		return "".join((*out, text[cuoi:]))

	def mask_text(self, text, tat_ca: bool = False, bo_hoa: bool = False) -> str:
		"""Chữ TỰ DO: thay mọi tên đã biết đứng riêng thành từ → mã giả (tên dài trước). Chỉ tên ≥ 2 từ hoặc ≥
		TEN_TOI_THIEU ký tự — trừ khi tat_ca=True (chế độ ngặt: MỌI tên đã biết, kể cả một từ ngắn — cho chữ mà máy chủ
		đã chèn tên thật từ đúng giá trị trường, vd tiêu đề nhận định đã lưu). Là che HẾT SỨC: tên gọi tắt, tên viết
		khác hồ sơ không nhận ra được. Nhanh: chỉ xét tên có từ đầu trùng một từ của câu (không dò cả bảng bằng một
		biểu thức).

		bo_hoa=True (chữ người dùng gõ): so theo từ — _khop_hoi, luật ở docstring module."""
		text = "" if text is None else str(text)
		if bo_hoa:
			text = _sach(text)
		if not self._ma or not text:
			return text
		return self._khop_hoi(text, tat_ca) if bo_hoa else self._khop_dung(text, tat_ca)

	def che_chu_go(self, text) -> str:
		"""Chữ NGƯỜI gõ gửi mô hình (câu hỏi, lịch sử, bối cảnh công ty, ghi chú của quản trị): che rộng nhất."""
		return self.mask_text(text, tat_ca=True, bo_hoa=True)

	def _khop_dung(self, text: str, tat_ca: bool) -> str:
		cm = self._chi_muc_ten(tat_ca)
		if not cm:
			return text
		vung = None              # các đoạn là nhãn báo cáo, tính khi có tên khớp (chỉ chế độ ngặt)
		le = cm.get("")          # tên mở đầu bằng ký tự không phải chữ: soát bằng tìm chuỗi con
		out, i, n = [], 0, len(text)
		vi_tri = [(m.start(), m.group(0)) for m in _TU.finditer(text)]
		if le:
			for s in le:
				j = text.find(s)
				while j >= 0:
					vi_tri.append((j, None))
					j = text.find(s, j + 1)
			vi_tri.sort(key=lambda x: x[0])
		for a, tu in vi_tri:
			if a < i:
				continue
			ung = cm.get(tu, ()) if tu is not None else le
			for s in ung:
				b = a + len(s)
				if text.startswith(s, a) and not (a > 0 and _la_chu(text[a - 1])) and not (b < n and _la_chu(text[b])):
					if tat_ca:
						vung = _Cau(text).vung() if vung is None else vung
						if any(x <= a and b <= y and y - x > b - a for x, y in vung):
							continue      # nằm lọt trong một nhãn dài hơn: "Hà" của "Hà Nội"
					out.append(text[i:a])
					out.append(self._phat(self._ma[s]))
					i = b
					break
		if i == 0:
			return text
		out.append(text[i:])
		return "".join(out)

	def _thay(self, text, fn) -> str:
		text = "" if text is None else str(text)
		if not self._gui:
			return text
		text = _MA.sub(lambda m: fn(m.group(0)) if m.group(0) in self._gui else m.group(0), text)
		if self._le is not None:
			text = self._le.sub(lambda m: fn(m.group(0)) if m.group(0) in self._gui else m.group(0), text)
		return text

	def restrict(self, text) -> None:
		"""Chỉ giữ là "đã gửi" những mã đã ghi nhận mà CÓ MẶT nguyên văn trong text (đề bài cuối cùng, sau khi
		bc.ai.prompt.build_user cắt danh sách — E7): mã của dòng bị cắt khỏi đề bài thành mã lạ (lint loại), không bị
		hoàn nguyên thành tên."""
		text = "" if text is None else str(text)
		if not self._gui:
			return
		co = {m.group(0) for m in _MA.finditer(text)}
		if self._le is not None:
			co |= {m.group(0) for m in self._le.finditer(text)}
		self._gui &= co

	def unmask(self, text: str) -> str:
		"""Thay mã giả ĐÃ GỬI trong text về tên hiển thị thật; mã khác để nguyên."""
		return self._thay(text, lambda ma: self._ten[ma])

	def strip(self, text: str) -> str:
		"""Bỏ mã giả ĐÃ GỬI khỏi text (thay bằng dấu cách) — để lint không bắt nhầm chữ số trong mã giả; mã khác (mô
		hình bịa / chưa gửi) giữ nguyên để lint bắt."""
		return self._thay(text, lambda ma: " ")


def _la_ten_ngan(s: str) -> bool:
	"""Tên một từ, ngắn hơn TEN_TOI_THIEU ký tự: dễ trùng chữ thường."""
	return len(s) < TEN_TOI_THIEU and len(_TU.findall(s)) < 2


def _la_mot_am_tiet(s: str) -> bool:
	"""Tên một âm tiết ("Nguyên", "Phương"): dài mấy cũng dễ trùng chữ thường."""
	tu = _TU.findall(s)
	return len(tu) == 1 and _AM_TIET.fullmatch(_phan(tu[0])[0]) is not None


def _la_chu(ch: str) -> bool:
	return ch.isalnum() or ch == "_"


def _sach(text: str) -> str:
	"""NFC (gõ kiểu NFD của macOS / bộ gõ) và bỏ ký tự vô hình. Dấu cách rộng 0 là chỗ DUY NHẤT ngăn hai từ ("Lan|Anh":
	chữ thường rồi chữ hoa) thì thành dấu cách thường."""
	text = unicodedata.normalize("NFC", text)
	if "\u200b" in text:
		text = _RONG_0.sub(lambda m: " " if text[m.start() - 1].islower() and text[m.end()].isupper() else "", text)
	return _VO_HINH.sub("", text)


_PHAN: dict = {}


def _phan(tu: str) -> tuple:
	"""Một từ → (không dấu, chữ cái còn dấu mũ / móc / trăng, dấu thanh), chữ thường cả. Dấu thanh tách riêng nên chỗ đặt
	dấu không đáng kể: "Hoà" = "Hòa". Chữ Ð (U+00D0) của phông cũ = Đ."""
	p = _PHAN.get(tu)
	if p is None:
		nfd = unicodedata.normalize("NFD", tu.casefold().replace("ð", "đ"))
		chu = "".join(c for c in nfd if c not in _THANH)
		tran = "".join(c for c in chu if not unicodedata.combining(c)).replace("đ", "d")
		p = (tran, unicodedata.normalize("NFC", chu), "".join(c for c in nfd if c in _THANH))
		if len(_PHAN) < 20000:
			_PHAN[tu] = p
	return p


def _co_dau(p: tuple) -> bool:
	return bool(p[2]) or p[0] != p[1]


def _hop_dau(go: tuple, ten: tuple) -> bool:
	"""Từ người dùng gõ là từ của tên, có thể thiếu dấu — không trái dấu: "Bong", "Bông", "Bống" hợp "Bống"; "Bóng" thì
	không."""
	return go[2] in ("", ten[2]) and all(a in (b, c) for a, b, c in zip(go[1], ten[1], ten[0]))


def _dung_dau(go, ten) -> bool:
	"""Hai dãy từ (đã giống nhau khi bỏ dấu) giống nhau cả dấu — không kể hoa / thường, chỗ đặt dấu thanh."""
	return all(x[1:] == y[1:] for x, y in zip(go, ten))


class _Ten:
	"""Một tên đã biết, tách từ để so với chữ người dùng gõ."""
	__slots__ = ("cach", "cu", "dai", "dau", "duoi", "ma", "phan", "rieng", "tran", "tu", "xh", "xung_ho")

	def __init__(self, s: str, ma: str, cu: bool):
		s = _sach(s)
		vt = [(m.group(0), m.start(), m.end()) for m in _TU_GO.finditer(s)]
		self.tu = tuple(t for t, _a, _b in vt)
		self.phan = tuple(_phan(t) for t in self.tu)
		self.tran = tuple(p[0] for p in self.phan)
		self.cach = tuple(s[x[2]:y[1]] for x, y in zip(vt, vt[1:]))     # chữ giữa hai từ liền nhau
		self.dau, self.duoi = (s[:vt[0][1]], s[vt[-1][2]:]) if vt else ("", "")
		self.ma, self.cu, self.dai = ma, cu, len(s)
		# tên ≥ 2 từ mở đầu bằng từ xưng hô (lưu đúng dấu, hoặc lưu thiếu dấu "Chi ..."): từ ấy viết đúng, đã tách dấu
		dung = _phan(XUNG_HO[self.tran[0]]) if len(vt) > 1 and self.tran[0] in XUNG_HO else None
		self.xung_ho = dung if dung and self.phan[0] in (dung, (dung[0], dung[0], "")) else None
		# xh: chỗ của từ xưng hô (kể cả viết tắt "C Nháp") sau từ chỉ loại khách; rieng: từ đầu tiên của phần tên riêng
		n = _loai_khach(self.phan)
		n = n if n < len(vt) else 0
		self.xh = n if n + 1 < len(vt) and (self.tran[n] in VIET_TAT or (self.tran[n] in XUNG_HO
			and _hop_dau(self.phan[n], _phan(XUNG_HO[self.tran[n]])))) else None
		self.rieng = n if self.xh is None else n + 1


def _bang(chu: str) -> tuple:
	"""Bảng chữ thường viết trong một chuỗi → ({chữ đủ dấu}, {chữ không dấu}); chữ có dấu * chỉ vào tập đầu."""
	tu = chu.split()
	return ({_phan(x.rstrip("*"))[1:] for x in tu}, {_phan(x)[0] for x in tu if x[-1] != "*"})


_LOAI = sorted((tuple(map(_phan, x.split())) for x in LOAI_KHACH), key=len, reverse=True)
_SAU_XUNG_HO, _SAU_LOAI, _SO_DEM, _TRUOC_SO, _TRUOC_DEM, _TRUOC_CHU = map(_bang, (
	SAU_XUNG_HO, SAU_LOAI, SO_DEM, TRUOC_SO, TRUOC_DEM, TRUOC_CHU))
_DON_VI = _bang(DON_VI)[1]


def _loai_khach(phan) -> int:
	"""Số từ đầu dãy là chữ chỉ loại khách ("Đại lý", "NPP"), gõ đủ dấu hay thiếu dấu."""
	return next((len(x) for x in _LOAI if len(x) <= len(phan) and all(map(_hop_dau, phan, x))), 0)


class _Doan(NamedTuple):
	"""Đoạn từ [a, b) của câu đọc được thành một tên. can: _can; gan: _doc_nay / _doc_cu."""
	a: int
	b: int
	can: int
	gan: tuple
	ten: _Ten


def _phu(ds: list, n: int) -> list:
	"""Trong các đoạn ds của câu n từ, chọn những đoạn không đè nhau có tổng can lớn nhất: tên dài thắng tên nằm trong nó,
	và "chị Dương Thị Hiên" là khách "Dương Thị Hiên" chứ không phải "Chị Dương" thừa hai chữ. Bằng nhau thì viết gần tên
	hơn, rồi đoạn đứng trước, dài hơn."""
	o, tot, chon = {}, [(0, 0)] * (n + 1), [None] * n
	for x in ds:
		o.setdefault(x.a, []).append(x)
	for i in range(n - 1, -1, -1):
		tot[i] = tot[i + 1]
		for x in sorted(o.get(i, ()), key=lambda x: -x.b):
			t = (tot[x.b][0] + x.can, tot[x.b][1] - x.gan[2])
			if t > tot[i] or (t == tot[i] and chon[i] is None):
				tot[i], chon[i] = t, x
	ra, i = [], 0
	while i < n:
		if chon[i] is not None:
			ra.append(chon[i])
		i = chon[i].b if chon[i] is not None else i + 1
	return ra


def _can(cau, ds: list) -> list:
	"""ds với can = đoạn ấy nhận đúng bao nhiêu chữ của tên, ít nhất 1. Mỗi từ của câu: 2; từ là chữ chung (xưng hô, "đại
	lý") của một tên nào đó trong ds: 1 với mọi tên — nên tên dài luôn nặng hơn tên nằm trong nó; từ gõ trái dấu với tên:
	−1 — "NPP Thử năm" nhẹ hơn "NPP Thử" khi tên là "NPP Thử Nam"."""
	chung = {k for x in ds for k in range(x.a, x.a + x.ten.rieng)}
	return [x._replace(can=max(1, sum(-1 if not _hop_dau(p, q) else 1 if k in chung else 2
		for k, p, q in zip(range(x.a, x.b), cau.phan[x.a:x.b], x.ten.phan)))) for x in ds]


def _hon_ten_nay(x: _Doan, de: list) -> bool:
	"""Đoạn x của tên chỉ có ở hệ thống cũ có thay được các đoạn de của tên hiện hành mà nó đè lên không: phải trùm cả các
	đoạn ấy, và đúng dấu hơn; hoặc dài hơn mà không kém dấu, không phải bỏ qua dấu câu, thêm được chữ của phần tên riêng —
	"NPP Thử Nam" thay "NPP Thử"; "Đại lý Bền Thử", "Chị Nháp Thử" không thay khách "Bền Thử", "Nháp Thử"."""
	if any(y.a < x.a or x.b < y.b for y in de):
		return False
	return all(x.gan[0] < y.gan[0] for y in de) or (x.gan[1] == 0 and all(x.gan[0] <= y.gan[0] for y in de)
		and any(not any(y.a <= k < y.b for y in de) for k in range(x.a + x.ten.rieng, x.b)))


TRONG, DINH, NHE, HET_Y = range(4)       # chữ giữa hai từ liền nhau: khoảng trắng, dấu nối dính liền, dấu câu nhẹ, hết ý


def _kieu_noi(giua: str) -> int:
	"""Chữ giữa hai từ liền nhau thuộc loại nào. Xuống dòng (danh sách khách mỗi dòng một tên) như dấu phẩy."""
	if not giua.strip():
		return NHE if "\n" in giua else TRONG
	if len(giua) == 1 and giua in _DINH:
		return DINH
	return NHE if all(x.isspace() or x in _NHE for x in giua) else HET_Y


class _Cau:
	"""Câu người dùng gõ, tách từ."""
	__slots__ = ("_nhan", "dau_cau", "giua", "hoa_ca", "khong_dau", "ma", "noi", "phan", "text", "tran", "tu")

	def __init__(self, text: str):
		self.text = text
		self.tu = [(m.group(0), m.start(), m.end()) for m in _TU_GO.finditer(text)]
		self.phan = [_phan(t) for t, _a, _b in self.tu]
		self.tran = tuple(p[0] for p in self.phan)
		self.giua = [text[x[2]:y[1]] for x, y in zip(self.tu, self.tu[1:])]
		self.noi = [_kieu_noi(g) for g in self.giua]
		self.dau_cau = [k == 0 or self.noi[k - 1] == HET_Y or "\n" in self.giua[k - 1] for k in range(len(self.tu))]
		self.khong_dau = not any(map(_co_dau, self.phan))       # cả câu gõ không dấu
		self.hoa_ca = text.isupper()                            # cả câu VIẾT HOA: chữ hoa không nói lên gì
		ma = [m.span() for m in _MA.finditer(text)] if "#" in text else []       # mã giả có sẵn trong chữ
		self.ma = {k for k, (_t, a, _b) in enumerate(self.tu) if any(x <= a < y for x, y in ma)}
		self._nhan = None

	def nhan(self) -> list:
		"""[(từ đầu, từ sau cuối, gõ trọn, [nhãn])] của các nhãn ≥ 2 từ có mặt trong câu, các từ cách nhau bằng khoảng
		trắng hay gạch nối. Có chữ TRÁI dấu với nhãn thì không phải nhãn: "Khách Lê", "khách Hằng" không phải "Khách
		lẻ", "Khách hàng". gõ trọn: đúng mọi dấu, hoặc không dấu nào; không thì là gõ thiếu vài dấu ("khách hang" cho
		"Khách hàng") — tên gõ đúng thắng (_la_chu_cua_nhan)."""
		if self._nhan is None:
			cm, dai = _nhan_che()
			self._nhan = []
			for i, t in enumerate(self.tran):
				for n in dai.get(t, ()):
					doan = tuple(self.phan[i:i + n])
					ds = [x for x in cm.get(self.tran[i:i + n], ()) if all(map(_hop_dau, doan, x.phan))]
					if ds and len(doan) == n and all(self.noi[k] == TRONG or set(self.giua[k].strip()) <= {*_GACH}
							for k in range(i, i + n - 1)):
						tron = not any(map(_co_dau, doan)) or any(_dung_dau(doan, x.phan) for x in ds)
						self._nhan.append((i, i + n, tron, ds))
		return self._nhan

	def vung(self) -> list:
		"""Các nhãn gõ trọn, theo vị trí ký tự."""
		return [(self.tu[i][1], self.tu[j - 1][2]) for i, j, tron, _ds in self.nhan() if tron]

	def viet_hoa(self, i: int, j: int) -> list:
		"""Từng từ của đoạn [i, j): viết hoa mà không phải chỉ vì đứng đầu câu, hay vì cả cụm quanh đó VIẾT HOA HẾT."""
		ben = [k for k in (i - 1, j) if 0 <= k < len(self.tu) and self.noi[min(k, j - 1)] == TRONG]
		het = all(_hoa_het(self.tu[k][0]) for k in range(i, j)) and any(_hoa_het(self.tu[k][0]) for k in ben)
		if self.hoa_ca or het:
			return [False] * (j - i)
		return [self.tu[k][0][0].isupper() and not self.dau_cau[k] for k in range(i, j)]

	def la_ten_rieng(self, k: int) -> bool:
		"""Từ thứ k viết hoa như chữ của một tên riêng ("Hoàng", "Lan") — không phải đầu câu, chữ dẫn ("Khách", "Anh") hay
		chữ của một nhãn ("Hà Nội")."""
		tu = self.tu[k][0]
		return (tu[0].isupper() and tu[1:].islower() and not self.dau_cau[k]
			and _AM_TIET.fullmatch(self.tran[k]) is not None and not self.dan(k)
			and not any(x <= k < y and tron for x, y, tron, _ds in self.nhan()))

	def dan(self, k: int) -> bool:
		"""Từ thứ k là chữ người ta hay viết ngay trước tên khách: của / cho / với, anh / chị…, khách / đại lý…"""
		tu = self.tran[k]
		return tu in TRUOC_TEN or tu in XUNG_HO or tu in VIET_TAT or any(k + 1 >= len(x) and self.tran[k] == x[-1][0]
			and all(map(_hop_dau, self.phan[k + 1 - len(x):k + 1], x)) for x in _LOAI)

	def ghep(self, k: int) -> bool:
		"""Từ thứ k và từ sau nó là một từ ghép thường gặp ("thanh toán", "thu tiền", "trang 2")."""
		if not 0 <= k < len(self.noi) or self.noi[k] != TRONG:
			return False
		x, y = self.phan[k], self.phan[k + 1]
		if y[0].isdigit():
			return _chu_thuong(self, k, _TRUOC_SO) or (y[0][0] != "0" and _chu_thuong(self, k, _TRUOC_DEM))
		if _co_dau(x) or _co_dau(y):
			return y[1:] in _GHEP[0].get(x[1:], ())
		return y[0] in _GHEP[1].get(x[0], ())


def _hoa_het(tu: str) -> bool:
	"""Chữ thường VIẾT HOA HẾT ("TRANG", "TRẢ") — không phải chữ viết tắt ("NPP", "MT")."""
	return len(tu) > 1 and tu.isupper() and _AM_TIET.fullmatch(_phan(tu)[0]) is not None


class _Nhan(NamedTuple):
	"""Một nhãn viết sẵn ≥ 2 từ, tách từ: phan như _phan, hoa: từ ấy vốn viết hoa ("Nội" của "Hà Nội")."""
	phan: tuple
	hoa: tuple


def _nhan_che() -> tuple:
	"""({dãy từ không dấu: [_Nhan]}, {từ đầu: số từ, dài trước}) của các nhãn viết sẵn ≥ 2 từ."""
	if not _NHAN_CHE:
		cm, dai = {}, {}
		for nhan in (*NHAN_KENH, *NHAN_TINH, *NHAN_CHUNG):
			tu = _TU.findall(nhan)
			if len(tu) > 1:
				x = _Nhan(tuple(map(_phan, tu)), tuple(t[0].isupper() for t in tu))
				cm.setdefault(tuple(p[0] for p in x.phan), []).append(x)
				dai.setdefault(x.phan[0][0], set()).add(len(tu))
		_NHAN_CHE.extend((cm, {k: tuple(sorted(v, reverse=True)) for k, v in dai.items()}))
	return tuple(_NHAN_CHE)


_NHAN_CHE: list = []


def _tu_ghep() -> tuple:
	"""TU_GHEP thành ({tiếng đầu đủ dấu: {tiếng sau}}, {tiếng đầu không dấu: {tiếng sau không dấu}})."""
	du, tran = {}, {}
	for dong in TU_GHEP.split(";"):
		dau, *sau = map(_phan, dong.split())
		du.setdefault(dau[1:], set()).update(x[1:] for x in sau)
		tran.setdefault(dau[0], set()).update(x[0] for x in sau)
	return du, tran


_GHEP = _tu_ghep()


THIEU_DAU, TRAI_DAU = 2, 3      # hạng của cách viết: 0 đúng từng chữ, 1 khác hoa / thường, chỗ đặt dấu thanh


def _dau_noi(cau: _Cau, i: int, t: _Ten):
	"""Dấu câu giữa các từ của đoạn thứ i có nối được thành tên t không. None: không; 0: như tên lưu; 1: khác tên lưu.
	Tên lưu có dấu câu ở đó thì gõ khoảng trắng hay dấu câu nhẹ nào cũng được. Tên lưu chỉ có khoảng trắng thì gõ dấu nối
	dính liền được; dấu phẩy, ngoặc, gạch ngang, xuống dòng chỉ khi hai bên đều còn ≥ 2 từ của tên và bên sau không mở đầu
	bằng từ xưng hô: "chị Nháp, anh Thử" là hai người, không phải khách "Chị Nháp Anh"."""
	khac, n = 0, len(t.tu)
	for k, cach in enumerate(t.cach):
		giua, kieu = cau.giua[i + k], cau.noi[i + k]
		if giua == cach:
			continue
		khac = 1
		if giua.split() == cach.split() and "\n" not in giua:
			continue
		if kieu == HET_Y or (cau.tu[i + k][0].isdigit() and cau.tu[i + k + 1][0].isdigit()):
			return None              # "12/3" là ngày, không phải tên "12 3"
		if not cach.strip():
			xung_ho = t.tran[k + 1] in XUNG_HO or t.tran[k + 1] in VIET_TAT
			if kieu == NHE and (xung_ho or k < 1 or n - k < 3):
				return None
			if kieu == DINH and xung_ho and not (k == n - 2 and giua != "." and cau.tu[i + k + 1][0][0].isupper()
					and not (i + n < len(cau.tu) and cau.la_ten_rieng(i + n))):
				return None          # "Nháp-Anh" là một tên; "chị Nháp-anh Thử" là hai người
	return khac


def _doc_nay(cau: _Cau, i: int, t: _Ten, tat_ca: bool):
	"""Đoạn từ thứ i của câu (đã giống tên hiện hành t khi bỏ dấu) viết gần tên tới đâu → (dấu, nối, viết), nhỏ là gần;
	None: không coi là tên đó. dấu: 0 hợp dấu hoặc đoạn không gõ dấu nào, THIEU_DAU gõ thiếu vài dấu (hoặc tên lưu thiếu
	dấu), TRAI_DAU có chữ trái dấu với tên ("năm" / "Nam"). nối: _dau_noi. viết: THIEU_DAU."""
	n = len(t.tu)
	noi = _dau_noi(cau, i, t) if cau.ma.isdisjoint(range(i, i + n)) and not _la_thoi_gian(cau, i, n) else None
	if noi is None:
		return None
	phan, viet = cau.phan[i:i + n], _cach_viet(cau, i, t)
	if viet is None:
		tung_tu = [_hop_dau(x, y) for x, y in zip(phan, t.phan)]
		hop = all(tung_tu)
		if t.xung_ho and not tung_tu[0]:
			if phan[0] != t.xung_ho:
				return None          # "có", "chỉ", "chủ", "ảnh": chữ thường, không phải "Cô", "Chị", "Chú", "Anh"
			hop = all(tung_tu[1:]) or not any(map(_co_dau, t.phan))      # tên lưu thiếu dấu "Chi Bong", gõ đủ dấu
		viet = THIEU_DAU if hop else TRAI_DAU
	if (n == 1 and not _mot_tu(cau, i, t, viet, tat_ca)) or (n == 2 and not _hai_tu(cau, i, t, viet)) \
			or _la_chu_cua_nhan(cau, i, t, viet):
		return None
	return _hang_dau(viet, phan), noi, viet


def _hang_dau(viet: int, phan) -> int:
	return viet if viet == TRAI_DAU or (viet == THIEU_DAU and any(map(_co_dau, phan))) else 0


def _cach_viet(cau: _Cau, i: int, t: _Ten):
	"""0, 1 khi đoạn từ thứ i đúng mọi dấu của tên t (xem THIEU_DAU); None: thiếu hoặc trái dấu."""
	j = i + len(t.tu)
	if tuple(x[0] for x in cau.tu[i:j]) == t.tu:
		return 0
	return 1 if _dung_dau(cau.phan[i:j], t.phan) else None


def _la_thoi_gian(cau: _Cau, i: int, n: int) -> bool:
	"""Từ cuối của đoạn cùng số đứng sau là thời gian, trong câu gõ không dấu: "npp thu nam 2024" là "NPP Thử năm 2024",
	không phải khách "NPP Thử Nam"."""
	j = i + n
	return (cau.khong_dau and j < len(cau.tu) and (cau.hoa_ca or cau.tu[j - 1][0][0].islower())
		and _THOI_GIAN.fullmatch(f"{cau.tran[j - 1]} {cau.tran[j]}") is not None)


def _mot_tu(cau: _Cau, i: int, t: _Ten, viet: int, tat_ca: bool) -> bool:
	"""Tên MỘT từ: ≥ TEN_TOI_THIEU ký tự thì mọi kiểu hoa; ngắn hơn chỉ khi tat_ca — đúng như lưu hoặc VIẾT HOA HẾT."""
	return viet < THIEU_DAU if t.dai >= TEN_TOI_THIEU else tat_ca and cau.tu[i][0] in (t.tu[0], t.tu[0].upper())


def _hai_tu(cau: _Cau, i: int, t: _Ten, viet: int) -> bool:
	"""Tên HAI từ: đang gõ tên, hay chỉ là hai chữ thường? Đúng từng dấu với tên lưu là tên. Khác dấu thì là tên khi viết
	hoa cả hai từ ("Thứ Nghiệm" cho "Thử Nghiệm"); hoặc chỉ thiếu dấu mà có một dấu đúng ("chi bống"), từ sau viết hoa
	("chi Bong"; "o Phu Tho" là "ở Phú Thọ"), đứng sau của / cho / với, là nguyên cả chuỗi, hay cả câu gõ không dấu —
	riêng từ xưng hô HAY_LAN thì câu không dấu chưa đủ: "co the" là "có thể"."""
	hoa = [not cau.hoa_ca and x[0][0].isupper() for x in cau.tu[i:i + 2]]
	if viet < THIEU_DAU or all(hoa):
		return True
	if viet == TRAI_DAU:
		return False
	return (any(map(_co_dau, cau.phan[i:i + 2])) or (hoa[1] and all(x[0] != i + 1 for x in cau.nhan()))
		or (i > 0 and cau.tran[i - 1] in TRUOC_TEN) or len(cau.tu) == 2
		or (cau.khong_dau and (t.xung_ho is None or t.tran[0] not in HAY_LAN)))


def _doc_cu(cau: _Cau, i: int, t: _Ten, tat_ca: bool):
	"""Như _doc_nay, cho tên CHỈ có ở hệ thống cũ — chặt hơn: người ta ít gõ những tên này, mà danh sách cũ đầy tên trùng
	chữ thường ("Chị Cần", "Bà Tháng", "Thành Công"). Nhận khi:
	· chữ gõ đúng dấu hoặc không dấu; có chữ trái dấu thì tên phải ≥ 3 từ, mà chữ ấy viết hoa hay là chữ duy nhất sai;
	· phần tên riêng viết hoa giữa câu ("chị Nháp"), và không phải một khúc của tên dài hơn ("chị Nháp Thử", "Tập đoàn
	  Thử Hoàng Nháp"); hoặc gõ thường mà không đọc được thành chữ thường (_la_chu_thuong)."""
	n, j, phan = len(t.tu), i + len(t.tu), cau.phan[i:i + len(t.tu)]
	noi = _dau_noi(cau, i, t) if cau.ma.isdisjoint(range(i, j)) and not _la_thoi_gian(cau, i, n) else None
	if noi is None:
		return None
	viet = _cach_viet(cau, i, t)
	hoa = cau.viet_hoa(i, j)
	if viet is None:
		# chữ "anh" trong câu có dấu là đúng chữ "anh", không phải "Ánh" gõ thiếu dấu
		sai = [k for k, (x, y) in enumerate(zip(phan, t.phan)) if x[1:] != y[1:]
			and (_co_dau(x) or (not cau.khong_dau and x[0] in ("anh", "em")))]
		if t.xung_ho == phan[0] and not any(map(_co_dau, t.phan)):
			sai = []                 # tên lưu thiếu dấu "Chi Bong", gõ đủ dấu
		dung = sum(k not in sai and x[1:] == t.phan[k][1:] for k, x in enumerate(phan) if k >= t.rieng)
		if sai and (n < 3 or not (all(hoa[k] for k in sai) or (len(sai) == 1 and dung > 1))):
			return None
		viet = TRAI_DAU if sai else THIEU_DAU
	if _la_chu_cua_nhan(cau, i, t, viet):
		return None
	canh_ten = j < len(cau.tu) and cau.noi[j - 1] == TRONG and cau.la_ten_rieng(j)      # ngay sau là chữ của tên riêng
	if n > 1 and canh_ten and t.tran[-1] in XUNG_HO and cau.tu[j - 1][0].islower():
		return None                  # "chị Nháp anh Thử" là hai người, không phải "Chị Nháp Anh"
	if (t.xh is not None and viet == THIEU_DAU and not _co_dau(phan[t.xh]) and _co_dau(phan[t.xh + 1])
			and cau.ghep(i + t.xh)):
		return None                  # "Chi Tiết", "Chi Nhánh" là từ ghép viết hoa, không phải "Chị Tiết"
	if n == 1:
		if not _mot_tu_cu(cau, i, t, viet, tat_ca):
			return None
	elif all(cau.tu[k][0][0].isupper() or cau.tu[k][0].isdigit() for k in range(i + t.rieng, j)) and any(hoa[t.rieng:]):
		if n - t.rieng == 1 and canh_ten:
			return None              # "chị Nháp" của "chị Nháp Thử"
		if t.rieng == 0 and i and cau.noi[i - 1] == TRONG and cau.la_ten_rieng(i - 1):
			return None              # "Hoàng Nháp" của "Tập đoàn Thử Hoàng Nháp"
	elif _la_chu_thuong(cau, i, t):
		return None
	return _hang_dau(viet, phan), noi, viet


def _mot_tu_cu(cau: _Cau, i: int, t: _Ten, viet: int, tat_ca: bool) -> bool:
	"""Tên MỘT từ chỉ có ở hệ thống cũ. Không phải một âm tiết và ≥ TEN_TOI_THIEU ký tự ("Thửnghiệm", tên hiệu): mọi kiểu
	hoa. Còn lại phải viết như tên riêng: có ≥ 2 chữ hoa ("KEM"), hoặc viết hoa giữa câu ("của Bống") — mà không nằm trong
	một tên dài hơn, một cụm VIẾT HOA HẾT hay một từ ghép ("Nguyên liệu", "chữ HOA")."""
	mot = _AM_TIET.fullmatch(t.tran[0]) is not None
	if t.dai >= TEN_TOI_THIEU and not mot:
		return viet < THIEU_DAU
	go, goc = cau.tu[i][0], t.tu[0]
	if not tat_ca or cau.hoa_ca or not go[0].isupper() or go not in (goc, goc.upper(), goc[0].upper() + goc[1:]):
		return False
	if sum(map(str.isupper, go)) < 2 and cau.dau_cau[i]:
		return False
	ben = [k for k in (i - 1, i + 1) if 0 <= k < len(cau.tu) and cau.noi[min(k, i)] == TRONG]
	return not mot or not (cau.ghep(i - 1) or cau.ghep(i) or any(cau.la_ten_rieng(k) for k in ben)
		or (_hoa_het(go) and any(_hoa_het(cau.tu[k][0]) for k in ben)))


def _la_chu_thuong(cau: _Cau, i: int, t: _Ten) -> bool:
	"""Đoạn từ thứ i của câu giống tên cũ t (≥ 2 từ) nhưng không viết hoa như tên: có đọc được thành chữ thường không?"""
	n, j = len(t.tu), i + len(t.tu)
	dau, m = i + t.rieng, n - t.rieng               # phần tên riêng: m từ, bắt đầu ở từ thứ dau của câu
	truoc = cau.tran[i - 1] if i and cau.noi[i - 1] == TRONG else ""
	sau = cau.tran[j] if j < len(cau.tu) and cau.noi[j - 1] == TRONG else ""
	rieng = (m == 2 and cau.ghep(dau)) or (m == 1 and _chu_thuong(cau, dau, _SAU_LOAI if t.xh is None else _SAU_XUNG_HO))
	if rieng and truoc != "cua":
		return True                      # "chị cần", "đại lý mới", "thành công"
	if n == len(cau.tu):
		return False                     # cả chuỗi chỉ có cái tên
	if (m < 3 and cau.ghep(j - 1)) or (t.rieng == 0 and n == 2 and cau.ghep(i - 1)):
		return True                      # "chị thu tiền", "nguyên văn trong"
	if m == 1 and sau in _DON_VI and _chu_thuong(cau, dau, _SO_DEM):
		return True                      # "chị ba tháng"
	if t.xh is not None:
		k = i + t.xh                     # chữ xưng hô
		if cau.tran[k] == "ba" and not _co_dau(cau.phan[k]) and cau.tran[k + 1] in _DON_VI:
			return True                  # "ba năm", "ba tháng"
		if len(cau.tran[k]) == 1 and k and (cau.noi[k - 1] == DINH
				or (cau.noi[k - 1] == TRONG and _chu_thuong(cau, k - 1, _TRUOC_CHU))):
			return True                  # "loại A thành", "nhóm C trong"
		if m == 1 and _co_dau(cau.phan[k]) and cau.ghep(k) and truoc != "cua":
			return True                  # "chú trọng", "cụ thể"
		return (t.xh == 0 and cau.tran[k] in HAY_LAN and not _co_dau(cau.phan[k]) and truoc not in TRUOC_TEN
			and not (cau.khong_dau and m > 1)
			and (cau.ghep(k) or not cau.viet_hoa(i, j)[0]))      # "chi", "co", "ba" gõ thiếu dấu còn là chữ thường
	if t.rieng or n > 2 or (truoc and cau.dan(i - 1)):
		return False
	phan = cau.phan[i:j]                 # "thu ha" gõ thiếu dấu trong câu có dấu
	return not cau.khong_dau and any(x[1:] != y[1:] for x, y in zip(phan, t.phan)) and not any(map(_co_dau, phan))


def _chu_thuong(cau: _Cau, k: int, bang: tuple) -> bool:
	"""Từ thứ k của câu có trong bảng chữ thường (_bang)."""
	return cau.phan[k][0] in bang[1] if cau.khong_dau else cau.phan[k][1:] in bang[0]


def _la_chu_cua_nhan(cau: _Cau, i: int, t: _Ten, viet: int) -> bool:
	"""Đoạn từ thứ i của câu là chữ của một nhãn báo cáo chứ không phải tên t. Nhãn gõ thiếu dấu mà tên gõ đúng thì là
	tên ("khách Hang" khi có khách tên Hang, không phải "khách hàng"). Còn lại:
	· Lọt trong nhãn dài hơn ("Hà" của "Hà Nội") → nhãn; trừ khi viết hoa chữ mà nhãn viết thường ("khach Hang").
	· Mở đầu ở giữa nhãn, dài quá cuối nhãn: là tên. Là nhãn chỉ khi tên có hai từ, không viết hoa cả hai, và: chỉ có ở hệ
	  thống cũ ("Ghi chú thích hợp" không có khách "Chú Thích") — trừ sau chữ "khách", chỗ người ta gõ tên khách; hay
	  câu không dấu mà sau nhãn là thời gian ("khach le thang nay" là "khách lẻ tháng này", không phải "Lê Thắng").
	· Kết thúc ở giữa nhãn ("Bác Khánh Hoà"): tên hiện hành là tên; tên chỉ có ở hệ thống cũ là nhãn, trừ sau của / cho /
	  với.
	· Trùng cả nhãn → nhãn khi chỉ giống tên lúc bỏ dấu, hay (tên chỉ có ở hệ thống cũ) gõ không dấu và không viết như
	  tên riêng; trừ khi viết hoa mọi chữ mà nhãn thì không: "Van Phong" không phải "văn phòng"."""
	j = i + len(t.tu)
	hoa = [not cau.hoa_ca and x[0][0].isupper() for x in cau.tu[i:j]]
	tran_tron = not any(map(_co_dau, cau.phan[i:j])) and (cau.khong_dau or not cau.tu[j - 1][0][0].isupper())
	for x, y, tron, ds in cau.nhan():
		if j <= x or y <= i or (viet < THIEU_DAU and not tron):
			continue
		if x <= i and j <= y and y - x > j - i:
			if not all(hoa) or any(any(nhan.hoa[i - x:j - x]) for nhan in ds):
				return True
		elif (x, y) != (i, j):
			if x < i and j - i == 2 and not all(hoa) and ((t.cu and cau.tran[x] != "khach")
					or (cau.khong_dau and _NAY.fullmatch(" ".join(cau.tran[j - 1:j + 1])))):
				return True
			if t.cu and i < x < j < y and tron and not (i and cau.tran[i - 1] in TRUOC_TEN):
				return True
		elif any(_dung_dau(t.phan, nhan.phan) for nhan in ds) or (all(hoa) and not any(all(nhan.hoa) for nhan in ds)):
			continue          # khách đang dùng mang đúng tên của nhãn: che như trước
		elif viet >= THIEU_DAU or (t.cu and tran_tron):
			return True
	return False


def _doc(sql: str) -> list:
	"""Đọc bảng tên. Lỗi thì NÉM (docstring module): nơi gọi đã xem bảng / cột có hay không, còn lỗi là lỗi thật."""
	return list(frappe.db.sql(sql))


def _doi_tac(doctype: str, cot: str) -> list:
	"""[(name, tên hiển thị)] của một DocType, sắp theo `name` ở Python (không phụ thuộc collation của DB). Thiếu
	bảng → []; thiếu cột tên → chỉ dùng `name`."""
	if not frappe.db.table_exists(doctype):
		return []
	chon = f"`name`, `{cot}`" if frappe.db.has_column(doctype, cot) else "`name`, NULL"
	rows = _doc(f"SELECT {chon} FROM `tab{doctype}`")
	return sorted(((r[0], r[1]) for r in rows if r[0]), key=lambda r: r[0])


def _ten_chep(doctype: str, cot_ma: str, cot_ten: str, da_duyet: bool) -> list:
	"""[(mã đối tác hoặc None, tên chép)], bỏ trùng theo đúng chuỗi (DUNG_CHUOI) — da_duyet: chỉ bản đã duyệt (docstatus
	1), không thì mọi bản trừ bản huỷ. Đọc mềm: thiếu bảng / cột mã → [] (thiếu cột tên → chỉ mã). Dòng không mã mà có
	tên vẫn lấy (mã None)."""
	if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, cot_ma):
		return []
	ten = DUNG_CHUOI.format(cot_ten) if frappe.db.has_column(doctype, cot_ten) else "NULL"
	loc = ""
	if frappe.db.has_column(doctype, "docstatus"):
		loc = " WHERE docstatus = 1" if da_duyet else " WHERE docstatus < 2"
	rows = _doc(f"SELECT DISTINCT {DUNG_CHUOI.format(cot_ma)}, {ten} FROM `tab{doctype}`{loc}")
	rows = [(r[0] or None, r[1]) for r in rows if r[0] or (isinstance(r[1], str) and r[1].strip())]
	return sorted(rows, key=lambda r: (r[0] is None, str(r[0] or ""), str(r[1] or "")))


def _ten_chuoi(khach: list) -> list:
	"""[(mã của khách trùng tên hoặc None, tên chuỗi)] từ CHUOI, như _ten_chep; trừ nhãn cố định. khach: [(mã, tên)] trên
	hồ sơ; trùng tên so theo _khoa_nhan. Đọc mềm: thiếu bảng / cột thì bỏ (app ketoan có thể chưa cài)."""
	chuoi = set()
	for doctype, cot in CHUOI:
		if frappe.db.table_exists(doctype) and frappe.db.has_column(doctype, cot):
			rows = _doc(f"SELECT DISTINCT {DUNG_CHUOI.format(cot)} FROM `tab{doctype}`")
			chuoi |= {r[0].strip() for r in rows if isinstance(r[0], str)}
	chuoi -= {"", *NHAN_CO_DINH}
	trung = {}
	for dong in khach if chuoi else ():
		for x in dong:
			if isinstance(x, str):
				trung.setdefault(_khoa_nhan(x), dong[0])      # hai khách cùng tên: khách đứng trước, như Mask
	return [(trung.get(_khoa_nhan(t)), t) for t in sorted(chuoi)]


def _nhan_bao_cao() -> set:
	"""Nhãn mà báo cáo và câu hỏi dùng như chữ thường: kênh bán, tên tỉnh, chữ chung và tên bản ghi của NHAN_BANG (đọc
	mềm: thiếu bảng hay đọc hỏng thì bỏ — thiếu nhãn chỉ che thừa)."""
	nhan = {*NHAN_KENH, *NHAN_TINH, *NHAN_CHUNG}
	for doctype in NHAN_BANG:
		if frappe.db.table_exists(doctype):
			try:
				nhan |= {r[0] for r in _doc(f"SELECT `name` FROM `tab{doctype}`") if isinstance(r[0], str)}
			except Exception:
				pass
	return nhan


def _khoa_nhan(s: str) -> tuple:
	"""Dạng so nhãn: từng từ theo _phan — bỏ qua hoa / thường, chỗ đặt dấu thanh, dấu câu, khoảng trắng; GIỮ dấu."""
	return tuple(_phan(t) for t in _TU.findall(_sach(s)))


def _la_nhan(ten: str, nhan: set) -> bool:
	"""ten đọc như một nhãn (nhan: tập _khoa_nhan) — cả khi có chữ dẫn đứng trước: "Kênh NPP", "Tỉnh Hải Dương"."""
	k = _khoa_nhan(ten)
	return k in nhan or any(len(k) > len(d) and tuple(p[0] for p in k[:len(d)]) == d and k[len(d):] in nhan
		for d in DAU_NHAN)


def build(enabled: bool = True) -> Mask:
	"""Mask từ tabCustomer / tabSupplier + tên chép (hoá đơn đã duyệt; sổ cát / đánh giá NCC của sx; tên khách của
	hệ thống cũ) + tên chuỗi siêu thị — đọc mềm: thiếu bảng / cột thì bỏ. enabled False → Mask rỗng. Mã đánh số theo
	`name` tăng dần (ổn định trong một lượt); đối tác chỉ có ở bảng chép tên hiện hành (không còn hồ sơ) đánh số tiếp
	sau, cũng theo mã tăng dần; tên không có mã đi kèm và chưa là tên đã biết — tên chuỗi, tên chép không có mã, khách cũ
	chưa nối hoặc nối vào khách đã bị xoá — đánh số sau cùng theo chuỗi tăng dần, mỗi tên một mã. Luật của hệ thống cũ
	(liên kết so đúng chuỗi, tên trùng nhãn báo cáo), tên chuỗi trùng tên khách và bí danh gộp khoảng trắng: docstring
	module."""
	if not enabled:
		return Mask()
	loai, hien = [], set()     # hien: mọi mã / tên HIỆN HÀNH của khách và NCC (hồ sơ + bảng chép, không kể hệ thống cũ)
	for doctype, cot, tien_to, nguon_chep in NGUON:
		ho_so, chep, cu = _doi_tac(doctype, cot), [], []
		for nguon in nguon_chep:
			(cu if nguon[0] in HE_THONG_CU else chep).extend(_ten_chep(*nguon))
		if doctype == "Customer":
			chep += _ten_chuoi(ho_so)
		cu = [(m, t.strip()) for m, t in cu if isinstance(t, str) and t.strip()]
		loai.append((tien_to, ho_so, chep, cu))
		hien |= {x.strip() for dong in (*ho_so, *chep) for x in dong if isinstance(x, str)}
	chi_cu = {t for *_x, cu in loai for _m, t in cu} - hien     # chuỗi chỉ có ở hệ thống cũ
	nhan = {_khoa_nhan(x) for x in _nhan_bao_cao()} - {()} if chi_cu else set()
	trung_nhan = {t for t in chi_cu if _la_nhan(t, nhan)}

	parties, bi_danh, ten_cu = [], [], []
	for tien_to, ho_so, chep, cu in loai:
		ma_cua = {}
		for i, (name, ten) in enumerate(ho_so, 1):
			ma_cua[name] = f"{tien_to}#{i:04d}"
			parties.append((ma_cua[name], ten or name, {name, ten}))
		da_noi = [(ma_cua[m], t) for m, t in cu if m in ma_cua]           # ma_cua lúc này: chỉ đối tác còn hồ sơ
		chua_noi = {t for m, t in cu if m not in ma_cua} - {t for _m, t in da_noi} - hien
		co_ma = [(m, t) for m, t in chep if m is not None]
		them = sorted({str(ma) for ma, _t in co_ma if ma not in ma_cua})
		n = len(ho_so)
		for name in them:
			ten = next((t for m, t in co_ma if str(m) == name and isinstance(t, str) and t.strip()), None)
			n += 1
			ma_cua[name] = f"{tien_to}#{n:04d}"
			parties.append((ma_cua[name], ten or name, {name}))
		bi_danh += [(ma_cua[str(m)], t) for m, t in co_ma if str(m) in ma_cua]
		biet = {str(x).strip() for _m, ten, ds in parties for x in (ten, *ds) if isinstance(x, str)} \
			| {t.strip() for _m, t in bi_danh if isinstance(t, str)}
		khong_ma = {t.strip() for m, t in chep if m is None} - biet      # tên chép không có mã
		ten_cu += da_noi
		for ten in sorted(khong_ma | chua_noi):
			n += 1
			ma = f"{tien_to}#{n:04d}"
			parties.append((ma, ten, {ten} if ten in khong_ma else set()))
			if ten in chua_noi:
				ten_cu.append((ma, ten))
	mask = Mask(parties, on=True)
	for ma, ten in bi_danh:        # sau hồ sơ: tên trên hồ sơ của đối tác khác thắng bí danh
		mask._alias(ten, ma)
	for ma, ten in ten_cu:         # sau mọi tên hiện hành; trùng nhãn báo cáo → chỉ dưới khoá khách
		if ten in trung_nhan:
			mask._alias_khoa(ten, ma)
		else:
			mask._alias(ten, ma, ten in chi_cu)
	for s, ma in list(mask._ma.items()):       # dạng gộp khoảng trắng: sau MỌI tên nguyên văn
		mask._alias(" ".join(s.split()), ma, s in mask._cu)
	for s, ma in list(mask._ma_khoa.items()):
		mask._alias_khoa(" ".join(s.split()), ma)
	return mask

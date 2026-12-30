# bc — Báo cáo điều hành cho Ban lãnh đạo RVHG

Custom app Frappe/ERPNext v16, **chỉ đọc**: Ban lãnh đạo xem báo cáo toàn công ty
trên điện thoại + desktop. Thay 2 dashboard HTML cũ (Báo cáo KD tổng quát v29,
Báo cáo SX Tết v6) bằng SPA tại **`/bc`**; số liệu do whitelisted method
`bc.api.*` tính (port từ 15 Query Report), frontend không còn chạy Query Report
qua desk API.

- www route `/bc` · CSS prefix `bc-` · context `window.BC_CONTEXT`
- Quyền: role **BC Viewer** (fixture) hoặc System Manager — kiểm ở www page và ở
  dòng đầu mọi API (`_guard()` → `PermissionError`).
- Cấu hình: **BC Settings** (Single) — tháng bắt đầu năm TC, nhóm Hàng Tết / Hàng
  truyền thống, % mục tiêu Tết, bảng ngày mùng 1 Tết, khoảng SX mặc định, TTL cache,
  cách tính cùng kỳ Tết. Không còn hardcode năm/ngày/tên nhóm trong JS.

## Định nghĩa số liệu dùng chung (đã chốt)

- **Doanh số** = `net_total` (tiền hàng trước VAT, loại hoá đơn số dư đầu kỳ). Mọi màn có doanh số ghi
  rõ dòng này ở cuối trang (`salesBasisNote()` trong `lib/format.js`). Portal NPP và Kế toán dùng
  `grand_total` (gồm VAT) nên số ở đó cao hơn.
- **Công nợ** tính như app **ketoan**: số dư sổ cái của từng khách, **kể cả siêu thị (MT)**. Bảng kê thanh toán của
  chuỗi chỉ cho biết hoá đơn nào còn nợ. Tiền ở nhóm Công nợ GỒM VAT.
- **Ngày Tết**: một nguồn duy nhất là **BC Settings › Ngày mùng 1 Tết**. Frontend nhận
  `BC_CONTEXT.tetDates` (lịch SX Tết tô mùng 1–3 theo bảng này, năm chưa khai mới dùng thuật toán âm
  lịch); app **pkd** đọc mềm bảng này (đè từng năm lên hằng số dự phòng của nó).
- **Kênh**: NPP / MT / Du lịch / **Showroom** / Khác — theo 4 nhóm gốc trong PKD Settings (`kenh_*`,
  đọc từng field: pkd chưa có `kenh_showroom` thì chỉ mất Showroom), không có PKD Settings thì dò từ
  khoá tên nhóm. Showroom chỉ hiện thẻ khi có số. Root ghi khác tên nhóm ở chữ hoa / dấu / dấu cách cuối
  (nhập bằng import hay SQL) vẫn ra đúng nhóm: bc tra tên chuẩn theo collation của DB, như pkd tra root.
- **Sản xuất** = phiếu SẢN XUẤT nhập kho thành phẩm (`bc.api.sx.production_filter`): Manufacture (dòng
  thành phẩm — app sx ghi Work Order + Manufacture cho mã có BOM) + Material Receipt, TRỪ phiếu điều
  chỉnh của app sx (kiểm kê / bù sau kiểm kê có `custom_kiem_ke`; dọn lô / tồn âm theo `remarks`) + phiếu
  chuyển từ Kho Xưởng sản xuất (`SX Settings.kho_xuong`) vào Kho TP — trước D191 (12/10/2026) thành phẩm vào
  kho bằng phiếu chuyển này mà không ghi sản xuất vào Xưởng. Trước đây chỉ đếm Material Receipt → thiếu hàng
  có BOM và hàng chuyển từ Xưởng, thừa phiếu kiểm kê. Kho thành phẩm: BC Settings → `SX Settings.kho_tp` →
  "Thành phẩm - HGC".
  **Bỏ phiếu NHẬP LẠI sau kiểm kê** (`sx.nhap_lai_sau_kiem_ke`): lần kiểm kê sx đã chốt ở Kho TP đưa một mã KHÔNG
  ĐẾM về 0 (không dòng đếm nào — bấm "Không còn" là hàng hết thật; biên bản: số trước > 0, số sau = 0, bỏ lô đang thu
  hồi; sổ kho xác nhận phiếu của lần kiểm kê xuất đúng số đó, không tính phiếu bù D216) rồi hàng được nhập lại vào lô
  theo hạn dùng đúng bằng số đó → nhóm phiếu kho của MỘT phiếu Nhập TP (sx ghi mỗi lô một phiếu kho) hoặc một phiếu kho
  nhập trên Desk, TẠO sau giờ chốt (không theo giờ ghi sổ — phiếu sx ghi ngày lập phiếu), trong 60 ngày, có số của mã
  đúng bằng số bị đưa về 0, nhóm tạo sớm nhất, là nhập lại, không phải sản xuất (10/2026, KK-2026-002: ĐTL, HDT, BCT,
  CVTT, CĐTT, CLV, SR900 — không bỏ thì cùng số hàng tính hai lần). Áp cho SX Hàng Tết (theo mã, theo ngày, chi tiết
  ngày) và Thời gian thực; thẻ sản phẩm ghi rõ phần không tính. Kho › Nhập TP (đối chiếu sổ kho ↔ phiếu nhập) vẫn
  theo sổ.
  Màn **Báo cáo sản xuất** (`#/san-xuat`) KHÔNG theo định nghĩa này: ở đó là số hộp QC ghi đóng xong ở phần Ghi hộp
  của app sx, trước khi vào kho (mục riêng dưới).

## Kinh doanh › Theo ngày (`#/ngay`)

Doanh số từng ngày của một tháng — **cùng số và cùng thứ tự khối với tab "Theo ngày" của app kd**
(`pkd.api.daily.get_daily_sales`), cộng hai khối của bc: **lịch tháng** (dương + âm lịch, mỗi ô ghi bán ra của ngày) và thẻ
**Chi tiết đơn hàng**. Cả màn đọc một lượt `bc.api.kd.get_daily_report(year, month, channel)`; thẻ đơn hàng gọi
`bc.api.kd.get_orders(date)` khi bấm một ngày. Các khối khác của màn cũ (thẻ Tổng tháng, KPI của ngày, biểu đồ đường) đã bỏ;
`bc.api.kd.get_daily` vẫn còn vì Trợ lý AI đang đọc.

Khối, từ trên xuống:

1. **Thanh lọc** — Tháng (18 tháng gần nhất, tính theo ngày của máy chủ) và Kênh (Tất cả / NPP / MT / Du lịch / Showroom /
   Khác). Tháng, kênh, ngày đang chọn nằm trên URL (`#/ngay?m=2026-10&k=mt&d=2026-10-27`): gửi link là người nhận thấy đúng
   chỗ đang xem, nút ↻ tải lại đúng chỗ đó. Link có tháng ngoài 18 tháng thì tháng đó được thêm vào ô chọn; `k` / `d` sai (kể
   cả năm ngoài 2000–2100, máy chủ không nhận) bị bỏ qua. Nút ↻ ở một bộ lọc kênh làm mới số của **mọi** bộ lọc kênh của tháng đang xem (đổi kênh ngay sau đó không gặp
   lại số cũ); tháng khác vẫn giữ bản cache của nó tới khi hết hạn hoặc ↻ ở tháng đó.
2. **Bốn ô số** — *Bán ra tháng* (tiền hàng chưa VAT của hoá đơn bán đã duyệt, không gồm hoá đơn số dư đầu kỳ) · *Trả về*
   (hoá đơn trả hàng, ghi số dương; tỷ lệ trả = trả về / bán ra; số hoá đơn trả) · *Thực bán* (= bán ra − trả về) · *Bán ra
   TB / ngày* (= bán ra / số ngày đã qua; tháng đang chạy có thêm "Ước cả tháng" = TB / ngày × số ngày của tháng, tháng đã
   qua ghi số ngày có bán).
3. Dòng **ngày bán cao nhất** + số hoá đơn bán, số khách mua (khách chỉ có hoá đơn trả không tính), số ngày có bán.
4. **Lịch doanh số** (của bc): lịch tháng thứ Hai đầu tuần, mỗi ô có ngày dương, ngày âm và **bán ra của ngày** (theo ô
   Kênh; ngày chỉ có hoá đơn trả, hoặc chỉ có hoá đơn 0 đ, ghi 0). Ô tím đậm = ngày đạt từ 70% ngày bán cao nhất trong các
   ngày đã qua; rê chuột thấy bán ra, trả về, thực bán, số hoá đơn. Ô có số bấm được — chọn ngày y như bấm ở bảng ngày (bấm
   lại để bỏ chọn; bảng ngày tự lật tới trang có ngày đó, giữ nguyên thứ tự đang hiện); ngày chưa tới và ngày không có hoá đơn là ô trơn (vẫn được viền
   khi đang chọn ngày đó ở bảng ngày, bấm lại ô viền đó cũng bỏ chọn). Vòng "hôm nay" theo ngày **của máy chủ**. Nút ◀ ▶ lùi / tới một tháng, ● luôn hỏi lại máy chủ
   tháng hiện tại **của máy chủ** (tab để mở qua sang tháng mới thì ● đưa về tháng mới); lịch đứng yên trên màn khi bấm; ▶ khoá ở tháng hiện tại (không sang tháng chưa tới), ◀ khoá ở 1/2000 (máy chủ không nhận năm
   trước 2000); bấm bằng bàn phím thì tiêu điểm ở lại nút vừa bấm ngay khi lịch vẽ xong (nút đó vừa bị khoá thì sang ●; người
   dùng đã đặt tiêu điểm chỗ khác thì không giành lại). Trên điện thoại đơn vị (tr / tỷ) xuống dòng dưới số để
   số không bị cắt (tab mở trước deploy cần F5 mới có kiểu chữ này).
5. **Bán ra theo ngày — phân tách kênh**: cột chồng từng ngày theo kênh và bảng kênh (bán ra, trả về, thực bán, tỷ trọng).
   Khối này **luôn đủ mọi kênh**, không theo ô Kênh — để còn so được tỷ trọng. Rê vào một ngày thấy từng kênh có số và
   "Tổng bán ra"; ngày không bán thì không hiện ô chú thích.
6. **Luỹ kế thực bán**: tháng đang xem (tới ngày đã qua) và tháng trước theo cùng ngày-trong-tháng (nét đứt). Trục tiền
   bắt đầu từ 0 (xuống dưới 0 chỉ khi luỹ kế âm vì trả về nhiều hơn bán).
7. **Chi tiết theo ngày**: mỗi ngày đã qua một dòng, mới nhất trước (bán ra, trả về, thực bán, số hoá đơn, số khách, và từng
   kênh khi không lọc kênh). Bấm một ngày để chọn; bấm lại để bỏ chọn.
8. **Khách hàng**: gộp theo khách, thực bán giảm dần — cả tháng, hoặc riêng ngày đang chọn ("× Xem cả tháng" để quay lại).
   Ô tìm không phân biệt dấu ("dong" ra "Đông"), tìm cả mã khách. Tên lấy theo hồ sơ khách hiện tại.
9. **Chi tiết đơn hàng** (của bc): từng hoá đơn của ngày đang chọn — số hoá đơn (link mở Desk), khách (tên ghi trên hoá
   đơn; tên dài tự xuống dòng), kênh, giá trị (đơn trả màu đỏ, có dấu −), loại, giờ. Đang lọc kênh thì chỉ còn hoá đơn của
   kênh đó. Hoá đơn ghi giờ đúng 00:00:00 hiện "—" ở cột Giờ (`get_orders` giữ nguyên bản cũ: nó trả chuỗi rỗng cho cả
   giờ 0 lẫn không có giờ).

Quy ước cần biết khi đọc số:

- **So cùng kỳ** là so *cùng số ngày đầu tháng*: ngày 1..N của tháng này với ngày 1..N của tháng trước, N = số ngày đã qua
  và không vượt số ngày của tháng trước (27/10 so 1–27/9; tháng 3 đủ 31 ngày so cả tháng 2). Nhãn trên ô số ghi rõ N. Tăng
  trưởng chia cho trị tuyệt đối của kỳ trước; kỳ trước bằng 0 thì hiện "—".
- **Hoá đơn ghi ngày sau hôm nay** chưa tính vào số nào của màn này, tới ngày đó mới vào — như các màn doanh số khác và như
  app kd.
- **Ô Kênh** lọc ô số, dòng ngày cao nhất, lịch, luỹ kế, bảng ngày, bảng khách và thẻ đơn hàng; riêng khối phân tách kênh (mục 5)
  và cột "Theo kênh" thì không (cột này ẩn khi đang lọc). Kênh của hoá đơn theo nhóm khách ghi trên hoá đơn (mục Kênh ở trên).
- Tháng chưa bắt đầu chỉ hiện "Tháng m/yyyy chưa bắt đầu" (không có lịch; đổi tháng bằng ô Tháng).
- Mở màn **chưa chọn ngày nào** (như kd): thẻ đơn hàng nhắc bấm một ngày trên lịch hoặc ở bảng ngày.

Màn này không thêm bảng hay field nào: deploy chỉ cần `bench build --app bc && bench restart` (**không cần `migrate`**).
Sau deploy tab mở từ trước nên F5 (xem mục Cài đặt / deploy).

## Lịch sử bán hàng (`#/lich-su`) và Nạp số hệ thống cũ (`#/nap-lich-su`)

Nhóm **Kinh doanh**, ngay dưới Sản phẩm: doanh số các năm tài chính, ghép số của **hệ thống cũ** (theo tháng) với hoá đơn của
hệ thống mới. Số cũ do quản trị nạp từ file "bảng phân tích bán hàng" của hệ thống cũ (`.html`); chưa nạp thì màn báo "Chưa có
số liệu của hệ thống cũ". Các báo cáo khác lấy số cũ làm **kỳ so sánh** khi quản trị đã bật (mục "Số cũ trong các báo cáo khác").

**Cách ghép** (`bc/api/_ls.py`, `bc/api/ls.py`): số của một tháng = hoá đơn trên hệ thống mới + số cũ của tháng đó, nếu tháng đó
nằm từ tháng hệ thống cũ **bắt đầu bán đều** đến hết **mốc** (BC Settings › "Dùng số hệ thống cũ đến hết tháng"). Số cũ ngoài
khoảng đó — vài dòng lẻ trước nó (thường là ghi sai ngày), phần sau mốc — không cộng vào đâu, chỉ ghi ở chân màn. Tháng ≤ mốc mà
cả hai hệ thống đều có số thì cộng cả hai — trang nạp liệt kê các tháng đó để quản trị lùi mốc nếu là cùng một hoá đơn. Tháng
sau mốc mà hệ thống mới **chưa bắt đầu bán đều** (chưa có hoá đơn, hoặc chỉ có vài hoá đơn lùi ngày, chạy thử) là **tháng hở**:
báo ngay đầu màn; năm và mùa Tết chứa nó không coi là trọn nên không so tăng trưởng.

**Bán đều** (một luật cho cả hai hệ thống, `bc/api/_ls_doc.py`): tháng có bán ra **và** số dòng (hệ thống mới: số hoá đơn bán) đều
≥ 10% trung vị các tháng của chính hệ thống đó. Một hệ thống *bắt đầu* bán đều ở tháng đầu của dải đầu tiên có ít nhất hai tháng
bán đều liền nhau: một dòng ghi sai ngày, một hoá đơn to hay một tháng chạy thử đứng riêng không mở đầu gì, nên các tháng trống
sau nó không thành "bán 0 đồng". Hệ thống mới vừa chạy một tháng thì tính từ tháng đó.

Năm tab, một ô Kênh; tab và kênh nằm trên URL (`#/lich-su?t=khach&k=npp`):

1. **Tổng quan** — bốn ô số (năm trọn gần nhất, mùa Tết gần nhất, tăng trưởng bình quân/năm, tháng cao nhất), biểu đồ bán ra
   từng năm chồng theo kênh (bấm một năm xem cơ cấu), bảng bán ra / trả về / thực bán / tỷ lệ trả / tăng trưởng, lưới tỷ trọng
   từng tháng trong năm (bấm một ô xem số).
2. **Mùa Tết** — mùa Tết năm Y = hàng Tết bán ra từ tháng đầu mùa (BC Settings) của năm Y−1 đến hết tháng có mùng 1 Tết; luỹ
   kế hết từng tháng; trả về = hàng Tết khách trả trong 12 tháng kể từ tháng đầu mùa — tháng nào trong đó không đủ số thì ghi
   "thiếu T3, T4" dưới số và không tính tỷ lệ trả. Kèm bán ra và số hộp theo nhóm hàng.
3. **Khách hàng**, 4. **Sản phẩm**, 5. **Tỉnh thành** — từng dòng × năm tài chính: xem theo bán ra / thực bán (Sản phẩm thêm số
   hộp), tìm không dấu, bấm một dòng xem đủ các năm. Mặc định ẩn dòng không phát sinh gì từ năm gốc của Δ % đến nay (có câu báo
   số dòng đang ẩn; dòng Tổng không gồm các dòng đó); khách đã ngừng mua sau năm gốc vẫn còn, nên Δ % của dòng Tổng đúng bằng
   tăng trưởng ở tab Tổng quan.

Quy ước cần biết khi đọc số:

- **Tiền trước VAT** như mọi màn doanh số: bán ra, trả về (ghi số dương), thực bán = bán ra − trả về. Số cũ lưu theo tháng ×
  khách × mã hàng, đơn vị nghìn đồng.
- **Năm tài chính** theo BC Settings. Năm / mùa đang chạy hoặc thiếu tháng luôn ghi rõ "(đến dd/mm)", "(từ 01/2023)", "(thiếu
  T5)" — có tháng hở nữa thì ghép cả hai: "(đến 15/12, thiếu 4 tháng)" — và không đem so tăng trưởng với năm trọn.
- **Kênh**: tab Tổng quan và Mùa Tết tính theo kênh lúc bán (nhóm khách ghi trên hoá đơn; số cũ theo nhóm khách của hệ thống
  cũ). Tab Khách hàng theo kênh **hiện tại** của khách, nên tổng có thể khác tab Tổng quan.
- **Loại hàng**: mã cũ đã khớp theo nhóm hàng đang dùng; mã chưa khớp theo bảng "Nhóm hàng cũ → loại hàng" trên trang nạp.
- Khách / mã hàng cũ **chưa khớp** với bản ghi đang dùng vẫn được tính, đứng thành dòng riêng có nhãn "chưa khớp". Năm đã sang hệ
  thống mới của dòng đó để "—", không phải 0, và không tính Δ %: có thể đang mua / bán dưới tên, mã khác.
- Tab Sản phẩm không gồm hàng đang ẩn và phần hệ thống cũ không ghi rõ mã, nên tổng có thể thấp hơn tab Tổng quan.

### Nạp số cũ (chỉ quản trị)

Sau khi cập nhật app và chạy `bench migrate` (tạo ba bảng `BC Sales History`, `… Customer`, `… Item`), vào `/bc` › **Quản trị ›
Nạp số hệ thống cũ**:

1. **Chọn file** (`.html` của bảng phân tích cũ, hoặc `.json` xuất từ nó; tối đa 24 MB) → **Kiểm tra file**: chưa ghi gì, chỉ
   hiện số dòng, tổng, từng năm, mốc sẽ dùng, cái gì bị thay, sửa tay nào giữ / mất.
2. **Nạp vào hệ thống** — thay toàn bộ số cũ đang có trong **một giao dịch**: đọc lại cơ sở dữ liệu so với tổng của file rồi mới
   xong; lỗi ở bước nào thì số cũ, liên kết và mốc còn nguyên. Số cũ, mốc, loại hàng hay liên kết đã bị người khác đổi từ lúc kiểm
   tra thì máy chủ từ chối: kiểm tra lại file rồi nạp. Mạng đứt giữa chừng thì màn tự hỏi lại máy chủ rồi mới báo; máy chủ còn
   đang ghi thì hỏi tiếp tới khoảng 5 phút, hết giờ mà vẫn chưa xong thì nói rõ là chưa có kết quả.
3. **Đối chiếu** bảng từng năm với bảng cũ. Bảng cũ tính năm từ tháng 4; bc tính theo BC Settings nên từng năm có thể khác,
   tổng cả kỳ thì trùng.
4. **Mốc dùng số cũ**: hệ thống gợi ý tháng cuối hệ thống cũ còn bán đều, trước tháng hệ thống mới bắt đầu bán đều; vài hoá đơn
   lẻ (lùi ngày, chạy thử) không kéo mốc. Chỉ chọn được từ tháng hệ thống cũ bắt đầu bán đều: các dòng lẻ trước đó vẫn được nạp
   để đối chiếu, trang ghi rõ là không dùng. Bấm Lưu để giữ mốc đó qua các lần nạp sau.
5. **Khớp khách, mã hàng**: tự nối theo tên / mã (bỏ qua hoa thường, khoảng trắng, dấu), chỉ khi đúng một–một — hai tên chỉ khác
   dấu không bao giờ bị gộp, chỗ còn nghi ngờ thì để trống. **Liên kết đang có được giữ** qua "Khớp lại" và mọi lần nạp sau, kể
   cả khi khách / mã hàng trên ERPNext đã đổi tên hay được gộp; chỉ nhường cho kết quả khớp đúng tên hơn (đang nối "Lân" với
   "Lan" mà có thêm khách đúng tên "Lân" thì chuyển sang khách đó). "Khớp lại" tìm cho các dòng còn trống: bấm sau khi tạo
   thêm khách, mã hàng. Bấm một dòng chưa khớp để sửa liên kết trên form Desk — dòng thành "Sửa tay", máy không đụng tới nữa;
   bỏ dấu "Sửa tay" rồi Lưu thì liên kết bị xoá trống và "Khớp lại" tìm từ đầu. Đổi tên hay xoá khách / mã hàng trên ERPNext
   không bị số cũ chặn; xoá thì dòng cũ về "chưa khớp".
6. **Nhóm hàng cũ → loại hàng**: sửa khi tên nhóm cũ làm hàng Tết bị xếp nhầm. **Xoá dữ liệu lịch sử** khi nạp nhầm file.
7. Có mốc là **các báo cáo khác có kỳ so sánh luôn**, với mọi người xem (mục dưới). Chưa muốn thế thì bấm Tắt ở khung **Dùng trong
   báo cáo**; các lần nạp sau giữ nguyên lựa chọn đó, miễn là vẫn còn mốc: xoá dữ liệu lịch sử, hay nạp một file không có mốc dùng
   được, thì lần có mốc kế tiếp lại tính như lần đầu.

Nạp thẳng trên máy chủ: `bench --site <site> execute bc.api.ls_nap.load_file --kwargs "{'path': '/…/file.html'}"`. Site đang bật
`"logging": 2` (Frappe ghi mọi câu truy vấn kèm giá trị) thì trang nạp từ chối, để tên khách không lọt vào log.

**Riêng tư**: file thật, tên khách và tổng thật **không nằm trong repo** (bộ thử dùng số bịa), không ra log hay lời báo lỗi. Ba bảng
chỉ System Manager mở được trên Desk. Người xem thấy tên khách cũ ở màn Lịch sử bán hàng (ẩn được ở Quản trị › Ẩn / hiện mảng), và ở
Hàng Tết, Top khách hàng khi báo cáo dùng số cũ — muốn giấu cả hai chỗ này thì tắt "Dùng trong báo cáo". Trợ lý AI **không dùng** số
cũ, không đọc được ba bảng này. Tên khách cũ được che như tên khách đang dùng, trừ: tên trùng một
nhãn báo cáo ("Khách lẻ", "Du lịch", tên tỉnh) để nguyên; tên gõ thường mà trùng chữ hay dùng ("chị cần", "thành công")
chỉ nhận khi viết hoa như tên riêng hoặc đứng sau "của". Câu hỏi gõ một tên có ở cả hai hệ thống thì hiểu là khách **đang
dùng** — nạp số cũ không đổi khách của câu hỏi nào.

### Số cũ trong các báo cáo khác

Tự bật khi số cũ có mốc lần đầu (thường là ngay lần nạp đầu); tắt, bật lại ở trang nạp › **Dùng trong báo cáo** (BC Settings ›
`ls_in_reports`). Site đã nạp số cũ bằng bản `bc-p12-r1`, khi chưa báo cáo nào dùng số đó, thì `bench migrate` bật giúp một lần
(patch `bc.patches.v0_3.so_cu_trong_bao_cao`). Khi bật, Tổng quan, Theo tháng, Hàng Tết, Tỉnh thành, Sản phẩm cộng số cũ vào mọi kỳ có
tháng ≤ mốc (cùng kỳ, năm trước, mùa Tết trước…); Theo ngày có thêm một khung số cả tháng của cùng tháng năm trước; thẻ Phòng Chủ
tịch ở Thời gian thực (luỹ kế năm tài chính) có cùng kỳ năm trước. Tắt, chưa nạp, hoặc kỳ đang xem không chạm số cũ → phản hồi của
máy chủ và màn hình y như chưa có tính năng này, trừ ba điểm ghi "kể cả khi tắt" dưới đây.

- **Số ước tính (≈)**: hệ thống cũ chỉ có số theo tháng. Kỳ dừng giữa tháng thì tháng cuối tính theo tỷ lệ ngày (đến 15/12/2025 =
  15/31 số của tháng 12/2025). Số ước tính luôn có dấu ≈, làm tròn, không tô xanh / đỏ, và màn ghi rõ tháng nào, tỷ lệ nào.
- **Tăng trưởng** không bao giờ tính trên số ước tính: thay bằng cặp **đủ tháng**, ghi rõ "hết T11" (01/05 → 30/11 của hai năm). Chưa
  có tháng nào trọn thì chưa có tăng trưởng.
- **Thiếu số**: kỳ có tháng mà không hệ thống nào có đủ số (trước tháng hệ thống cũ bắt đầu bán đều, hoặc sau mốc mà hệ thống
  mới chưa bắt đầu bán đều) thì màn ghi rõ thiếu tháng nào và không tính tăng trưởng trên kỳ đó; cặp đủ tháng không dính tháng
  thiếu thì vẫn dùng được. Tháng thiếu còn nằm trong kỳ nào thì còn báo, kể cả khi kỳ đó đã qua hết số cũ. Khi tắt số cũ thì không xét
  tháng thiếu: năm đầu dùng ERPNext mới có vài hoá đơn thì tăng trưởng của năm sau rất lớn, như thẻ Tổng quan lâu nay.
- **Tháng có mùng 1 Tết, hàng Tết**: hàng Tết bán trước Tết, trả về sau Tết, nên đến mùng 1 là đủ số bán của tháng và chưa có hàng
  trả; trước mùng 1 thì chia theo số ngày đến Tết. Riêng số **hộp** của mùa trước đã trừ cả phần trả sau Tết trong tháng đó: hệ
  thống cũ chỉ ghi số hộp đã trừ hàng trả.
- **Tháng cả hai hệ thống cùng có số** (mốc đặt sau ngày bắt đầu dùng ERPNext): Theo ngày ghi rõ số ở khung là số cộng, đã gồm phần
  hoá đơn bên dưới.
- **Theo tháng** (kể cả khi tắt): tăng trưởng, dòng tổng và ô "Cùng kỳ" chỉ tính trên các tháng đã trọn; tháng đang chạy ghi
  "T12 (đến 15/12)", tháng chưa tới để "—".
- **Thẻ ở Tổng quan** (kể cả khi tắt): dòng tăng trưởng tô xanh khi tăng, đỏ khi giảm; riêng thẻ Trả về ngược lại, vì hàng trả
  giảm mới là tốt.
- **Hàng Tết**: khách hệ thống cũ chưa khớp khách đang dùng là dòng riêng "Khách cũ, chưa khớp"; bảng Mã hàng có cột "Cả mùa trước
  (hộp)". **Sản phẩm**: mã cũ chưa khớp là dòng riêng ở cuối.
- **Tỉnh thành** và hai bảng dưới ba biểu đồ của Tổng quan — **Ngành hàng so với năm trước**, **Top khách hàng so với năm trước** — có cùng
  kỳ, tăng trưởng, cả năm ngoái của doanh số bán ra; dòng tổng của tỉnh và ngành hàng bằng thẻ "Doanh số bán ra". Kể cả khi tắt: năm
  trước có hoá đơn trên ERPNext thì vẫn có các cột này; không có số năm trước nào thì màn như chưa có tính năng này. Kỳ dừng giữa tháng
  thì tăng trưởng lấy cặp đủ tháng, hai số của cặp ghi nhỏ ngay dưới phần trăm. Cửa sổ hẹp hơn 1140px thì số rút gọn ("12,3 tỷ"); trên
  điện thoại mỗi dòng gồm tên và bốn số ngay bên dưới, không phải cuộn ngang.
  - Tỉnh thành: tỉnh chỉ có ở năm trước vẫn là một dòng (năm nay 0). Phần chưa rõ tỉnh (dòng "Khác") của hai kỳ chênh nhau từ 1 điểm
    phần trăm thì dưới bảng có câu nhắc: tăng trưởng của từng tỉnh lệch theo. Số cũ xếp theo tỉnh của khách, hoá đơn xếp theo tỉnh ghi
    trên hoá đơn: khách nhận hàng ở nhiều tỉnh thì tăng trưởng của những tỉnh đó cũng lệch (có câu nhắc dưới bảng).
  - Ngành hàng: mỗi mã tính vào nhóm hàng **hiện tại** của nó, cả số cũ đã khớp lẫn hoá đơn, nên chuyển mã sang nhóm khác không làm tăng,
    giảm giả. Mã cũ chưa khớp tính theo loại hàng của nhóm cũ (Tết / truyền thống), rồi theo tên nhóm; không ứng với nhóm nào, hay chỉ
    trùng tên một nhóm trống trên ERPNext, thì là dòng riêng "Nhóm của hệ thống cũ". Tháng có mùng 1 Tết ở bảng này chia theo số ngày như
    mọi nhóm khác (để cộng lại đúng bằng thẻ tổng), nên dòng Hàng Tết khác màn Hàng Tết khi kỳ dừng giữa tháng đó.
  - Top khách hàng: 8 khách đầu năm nay, thêm những khách từng nằm trong 8 khách đầu cùng kỳ năm trước mà nay không còn — để thấy khách
    lớn mua ít đi. Với từng khách, số ước tính của tháng dở dang có thể lệch nhiều (khách mua dồn vài đợt trong tháng).
- Không đổi: Theo ngày (phần từng ngày), phần còn lại của Thời gian thực, và số gửi cho Trợ lý AI.

Trong code: `bc/api/_ls_kd.py` ghép số; các method của `kd.py` / `tet.py` và `live.get_snapshot` nhận `hist=1` từ màn hình (trang mở
từ trước khi cập nhật không gửi `hist` nên vẫn thấy số như cũ); payload thêm `meta.history`, `meta.closed` (`live.get_snapshot`: ngay
trong khối `fy`), màn đọc qua `lib/so-cu.js`. `get_provinces`, `get_item_groups`, `get_top_customers` với `hist=1` luôn trả kỳ so
(`same_period`, `last_year`, `growth` ở mỗi dòng, tổng ở `meta.compare`), bảng dựng bằng `components/so-nam-truoc.js`.

**App khác trên cùng site** đọc số cũ qua `bc/api/_ls_app.py` (hiện: app `pkd`, cổng `/kd`), không đọc thẳng ba bảng
`BC Sales History*`. File này không có method gọi được từ trình duyệt và không kiểm quyền: app gọi tự kiểm quyền của mình, và mảng
ẩn trong BC Settings không áp cho app đó. Mốc và công tắc "Dùng trong báo cáo" là chung: đổi ở `#/nap-lich-su` thì cả hai cổng đổi
theo. Đổi nghĩa, bỏ một hàm của file hay thêm thứ app gọi bắt buộc phải có thì tăng `PHIEN_BAN` (app gọi gặp số khác thì coi như
không có số cũ, không vỡ màn). App tự có quy ước nhóm nào là hàng Tết thì truyền `nhom_tet` để số cũ theo cùng quy ước.

## Công nợ (`#/cong-no`, `#/phai-tra`)

`bc.api.cn` — công ty do server chọn (Ketoan Portal Settings.default_company → Global Defaults), không
nhận từ client; cache dùng chung theo ngày.
- **Phải thu**: số dư GL từng khách trên TK phải thu (Ketoan Portal Settings.receivable_account, trống thì
  mọi TK loại Receivable). Quá hạn phân bổ FIFO như danh sách công nợ của Kế toán (số dư thuộc hoá đơn
  mới nhất; hạn = due_date, trống thì ngày HĐ + invoice_due_days); phần không gắn được hoá đơn → cột
  "Chưa rõ hạn". Tuổi nợ theo aging_bucket_1/2/3 (mặc định 30/60/90). DSO như `ketoan.get_dso` (nợ GL toàn
  công ty / doanh thu gồm VAT từ dso_window_days ngày trước, không cận trên — y như Kế toán).
- **Siêu thị (MT)**: khách thuộc Ketoan Portal Settings.mt_customer_group cũng nợ theo số dư sổ cái. Bút toán tiền chuỗi trả chỉ
  có một dòng tổng nên sổ cái không nói được trả hoá đơn nào; hoá đơn nào còn nợ lấy theo bảng kê thanh toán của chuỗi, gọi thẳng
  helper của ketoan (`mt_debt._fetch/_enrich/_rollup/_orphan_returns/_customer_chain_map` — không guard, không phụ thuộc phiên). Hạn
  trả không ở bảng kê: ngày hoá đơn + số ngày Kế toán khai cho khách (Kênh MT, mở chuỗi, Công nợ đến hạn, Khai hạn thanh toán), chưa
  khai thì hạn trên hoá đơn nếu sau ngày hoá đơn, không có cả hai thì vào "Chưa rõ hạn".
  Số dư chỉ rải lên các hoá đơn chuỗi còn nợ, mới nhất trước. Sổ cái **cao hơn** bảng kê: phần dư vào "Chưa rõ hạn", không tính là
  quá hạn, vì có thể chuỗi đã trả mà bút toán chưa duyệt. Sổ cái **thấp hơn**: bớt ở hoá đơn chuỗi báo đã trả mà Kế toán chưa xác
  nhận, rồi tới hoá đơn cũ nhất. Lệch dưới 1.000đ là số lẻ, dồn vào hoá đơn cũ nhất. Site chưa có bảng kê, hoặc đọc bảng kê bị lỗi
  (trang ghi rõ) → rải lên hoá đơn như khách khác, số nợ không đổi. Khách ở kênh MT mà không thuộc đúng nhóm đó (vd nhóm con) thì
  Kế toán không có bảng kê: cũng rải như khách khác.
- **Bảng "Siêu thị (MT) theo chuỗi"**: nợ trên sổ cái của các khách trong chuỗi đặt cạnh số chuỗi còn nợ theo bảng kê (đúng số ở mục
  Kênh MT của app Kế toán, đến hôm nay), cột cuối là phần chênh. Cộng cột Phải thu = kênh MT ở bảng tuổi nợ. Khách chưa khai chuỗi
  nằm ở dòng "Chưa gán chuỗi". Xem từng khoản lệch ở app Kế toán: mục Kênh MT, mở từng chuỗi, Vì sao lệch (khách chưa khai chuỗi thì
  không có ở đó).
- **Đối chiếu với sổ cái** (khối ngay dưới các ô số): ô Phải thu không phải số dư tài khoản phải thu, khối này kể từng khoản khác nhau.
  Phải thu − tiền khách trả trước − chứng từ ghi ngày sau hôm nay đã nằm trong hai ô đầu + bút toán không gắn với khách nào = số dư sổ
  cái đến hôm nay. Khách còn nợ mà có tiền chưa gắn hoá đơn thì tiền đó đã trừ vào nợ của khách ấy; chỉ khách trả nhiều hơn nợ mới nằm
  ở Khách trả trước. Khoản bằng 0 thì không hiện, cộng không đủ thì có dòng "Khoản chưa rõ". Kế toán khai một TK phải thu thì chỉ tính TK
  đó, TK phải thu khác còn số dư được kể tên ở ghi chú.
- **Tiền trả chưa gắn HĐ** (ô Cần lưu ý, trang từng khách, quy tắc `cn.chua_phan_bo` của Trợ lý AI): tiền trên phiếu thu chưa gắn vào
  chứng từ nào, trừ tiền trên phiếu chi trả lại khách mà cũng chưa gắn. Thu trước 10 triệu rồi trả lại đủ 10 triệu thì ra 0, dù Kế toán đã
  đối trừ hai phiếu trên ERPNext hay chưa (đối trừ xong ERPNext chỉ hạ "Unallocated Amount" của phiếu thu, phiếu chi vẫn ghi 10 triệu, nên
  cộng trừ thẳng ô đó trên các phiếu sẽ ra số khác). Trả lại nhiều hơn thu thì màn ghi "Trả lại khách nhiều hơn thu, chưa gắn HĐ". App Kế
  toán (`ketoan.api.receivables.unallocated_total`) tính cùng một cách: sửa một bên thì sửa cả bên kia.
- **Tự so với ERPNext**: mở General Ledger, ngày cuối là hôm nay, đúng các tài khoản ghi trong khối, xem dòng Closing. Accounts Receivable
  cùng ngày thì phải cộng thêm dòng "Bút toán không gắn với khách nào". Cây tài khoản lấy mọi ngày, Trial Balance mặc định lấy đến hết
  năm tài chính, nên cả hai có chứng từ ghi ngày sau hôm nay. Tài khoản con của 131 không mang loại Receivable thì bc không tính. Ô DSO
  lấy nợ sổ cái mọi ngày của mọi khách, kể cả siêu thị; khác khối này bao nhiêu và vì sao thì ghi chú của khối nói rõ.
- **Phải trả & quỹ**: GL TK loại Payable, lịch trả 14 ngày; tuổi nợ và từng chứng từ còn nợ đọc Payment Ledger Entry như báo
  cáo Accounts Payable của ERPNext (tiền chi trước rồi mới đối trừ vào hoá đơn thì sổ cái không ghi lại; nhà cung cấp nào bảng
  đó lệch sổ cái thì gộp theo sổ cái), hạn theo Purchase Invoice. Kế toán còn gộp theo sổ cái nên có thể ra số quá hạn khác; số dư TK
  Cash/Bank (`cash_bank_account_filter`), số tài khoản ngân hàng trong tên TK được che (`•••1234`, kể cả số
  viết theo nhóm "1903 5678 9012").
- **Từng khách** (ở Phải thu, dưới bảng tuổi nợ): mọi khách đang nợ, chia theo kênh, lọc Đang nợ / Quá hạn / Trả trước /
  Vượt hạn mức, tìm theo tên (không cần dấu), mã, chuỗi. Bấm vào một khách → `#/cong-no?khach=<mã>`: còn phải thu, quá hạn,
  hạn mức, tuổi nợ, từng hoá đơn còn nợ, sổ chi tiết công nợ theo kỳ.
- **Từng nhà cung cấp** (ở Phải trả & quỹ, trang `#/phai-tra?ncc=<mã>`): như trên, theo từng chứng từ chưa tất toán (hoá đơn
  mua, trả trước, tiền họ trả lại, bút toán). Tiền họ trả lại không phải khoản mình trả trễ: không ghi quá hạn, vẫn xếp ô tuổi nợ
  theo ngày chứng từ.
- Số của từng người tính bằng chính các hàm làm nên số tổng nên cộng lại đúng số tổng. Trang của một siêu thị ghi thêm số còn nợ theo
  bảng kê, phần chênh với sổ cái và phần ghi ngày sau hôm nay; sổ cái cao hơn thì bảng hoá đơn có dòng cuối "Sổ cái cao hơn bảng kê".
  "Vượt hạn mức" so số dư sổ cái với hạn mức, như cảnh báo của Kế toán.
- **Sổ chi tiết** luôn là sổ cái. Hoá đơn ghi đủ hai bên (hoá đơn trả tiền ngay vừa tăng vừa giảm), chứng từ khác chỉ lấy phần
  chênh, chênh 0 thì bỏ — như "Show Net Values in Party Account" của ERPNext. Một kỳ liệt kê tối đa 1.000 chứng từ mới nhất,
  số dư vẫn tính trên mọi chứng từ. Không trả diễn giải, số hoá đơn của bên bán, tên người lập.
- API: `cn.get_receivables(detail=1)`, `cn.get_payables(detail=1)` thêm danh sách từng người, bên phải thu thêm khối `ledger` để đối chiếu
  với sổ cái (không có `detail` thì không có hai phần đó, Trợ lý AI đọc bản đó); `cn_ct.get_customer`, `get_customer_ledger`,
  `get_supplier`, `get_supplier_ledger`.
- **Nhớ tạm**: chỉ hai danh sách (theo TTL cache). Trang và sổ của một người luôn tính mới, nên số ở đầu trang và số cuối của sổ
  không lệch nhau; ↻ Làm mới ở trang một người bỏ luôn bản nhớ của danh sách bên đó.
- **So với tab Công nợ của app kd**: tổng nợ của một khách như nhau vì cả hai lấy số dư sổ cái (kd cộng mọi công ty, mọi tài khoản có ghi
  khách; ở đây một công ty, các tài khoản phải thu). kd không đếm khách nợ dưới 1.000đ, ở đây đếm đủ.
  Khác ở phần quá hạn: kd coi phần nợ không gắn được hoá đơn là quá hạn, lấy phần còn nợ ghi trên từng hoá đơn (kế toán đã đối trừ
  hoá đơn nào); ở đây phần không gắn được để riêng ở "Chưa rõ hạn", số dư xếp vào các hoá đơn mới nhất như Kế toán (hoá đơn đã đối
  trừ xong vẫn có thể nằm trong danh sách còn nợ), siêu thị thì xếp vào các hoá đơn chuỗi còn nợ theo bảng kê. Siêu thị còn khác ở
  hạn trả: kd lấy hạn ghi trên hoá đơn, trùng ngày hoá đơn thì hôm sau đã là quá hạn; ở đây lấy số ngày Kế toán khai cho khách, chưa
  khai mà hạn trên hoá đơn không sau ngày hoá đơn thì vào "Chưa rõ hạn".
- **Trước `bc-p12-r6`** nợ siêu thị ở trang này là số trên bảng kê của chuỗi. Trợ lý AI không so tổng phải thu, phải thu ròng, nợ quá
  hạn, tỷ lệ và số khách quá hạn với những ngày tính theo cách cũ (`registry.KPI_DOI_CACH`).
- **Trước `bc-p12-r7`** ô Tiền trả chưa gắn HĐ cộng cả phiếu chi trả lại khách (thu 10, trả lại 10 ra 20). Trợ lý AI cũng không so số này
  với những ngày tính theo cách cũ. Cập nhật app Kế toán cùng lúc để hai app ra một số.

## Dòng tiền (`#/dong-tien`)

`bc.api.dt` — tiền mặt và tiền gửi ngân hàng trên sổ cái: còn bao nhiêu, ở tài khoản nào, trong kỳ tiền vào từ đâu, ra cho việc gì. Mở cho
mọi người xem như các mảng khác; muốn giữ kín thì ẩn ở Quản trị › Ẩn / hiện mảng (xem **Ẩn mảng** ở mục Báo cáo tài chính).

- **Tài khoản tiền** = tài khoản chi tiết loại Cash, Bank (hoặc một trong hai, theo Ketoan Portal Settings.cash_bank_account_filter): đúng
  các tài khoản ở Phải trả & quỹ và ở Sổ quỹ của app Kế toán, thêm tiền đang chuyển (113). Vì vậy tổng ở đây lớn hơn Phải trả & quỹ đúng
  bằng số dư 113. Tài khoản số 111, 112 mà trên ERPNext chưa đặt loại thì không tính, màn kể tên và số dư để kế toán đặt loại. Tài khoản
  128 đặt loại Bank thì nằm trong Dòng tiền, Bảng cân đối vẫn xếp vào đầu tư ngắn hạn.
- **Tiền vào, tiền ra** không kể tiền chuyển giữa các tài khoản của công ty và số dư đầu kỳ nhập lúc bắt đầu dùng sổ (`is_opening`). Vì
  vậy số vào, số ra nhỏ hơn Sổ quỹ của app Kế toán, ở đó cộng cả hai thứ này; số dư từng tài khoản thì hai app như nhau.
- **Chia khoản** (`bc.api._tien`): mỗi chứng từ chia theo tài khoản đối ứng của nó (bảng `PLACE` trong `bc.api._so_cai`). Cộng các khoản =
  tổng vào, tổng ra.
  - Bút toán gồm mấy việc gõ lần lượt, xong việc này nợ bằng có rồi mới tới việc sau, thì tách ra từng việc. Trong một việc: số nào bằng
    nhau thì của nhau (vào tài khoản này bằng ra tài khoản kia, mà các dòng còn lại tự cân nhau, thì là chuyển); dòng không dính tiền (mua
    chịu, phân bổ chi phí, trừ lương, bù trừ công nợ) bỏ ra trước; tiền nhiều hơn các dòng đối ứng thì phần hơn là chuyển giữa các tài
    khoản của công ty; còn lại chia theo tỷ lệ.
  - Gõ hết các dòng nợ của mấy việc rồi mới tới các dòng có, hoặc bật Merge Similar Account Heads, thì sổ cái không còn cho biết dòng nào
    của việc nào, phần chia theo tỷ lệ chỉ gần đúng. Số vào trừ số ra và số dư từng tài khoản vẫn đúng; tờ nào có cả tiền chuyển giữa các
    tài khoản của công ty thì tổng vào, tổng ra có khi cùng cao hơn thật.
  - Hoá đơn trả tiền ngay là tiền của khách, nhà cung cấp ghi trên hoá đơn. Phiếu thu chi có dòng thuế khấu trừ, tiền thối lại thì tính số
    thật vào ra tài khoản.
  - Thuế GTGT đi cùng dòng hàng, chi phí, doanh thu sinh ra nó: trước hết là dòng mà thuế đúng 10%, 8% hay 5%, rồi tới dòng đủ lớn để có
    số thuế ấy (tới 11%). Dòng ấy phải ở cùng một việc với dòng thuế; ở việc khác của bút toán thì cả hai việc phải cùng trả hay thu bằng
    tiền. Không có dòng nào như thế là nộp thuế, hay được hoàn thuế.
  - Đánh giá lại số dư ngoại tệ (Exchange Rate Revaluation): mỗi tài khoản chỉ tính phần chênh, vào khoản Chênh lệch tỷ giá.
- **Biểu đồ** vẽ theo ngày (đến 31 ngày), tuần (đến 92 ngày) hay tháng, bắt đầu từ ngày đầu tiên có chứng từ.
- **Trang của một khoản** `#/dong-tien/khoan?k=&chieu=in|out&ky=[&tk=]`: gộp theo khách, nhà cung cấp, còn lại theo tài khoản đối ứng; 200
  dòng lớn nhất, mỗi dòng 50 lần mới nhất, phần còn lại ghi rõ bao nhiêu.
- **Sổ của một tài khoản** `#/dong-tien/so?tk=&ky=[&loc=in|out|transfer][&xep=big]`: dư đầu, vào, ra, dư cuối và từng chứng từ. Lọc Tiền
  vào, Tiền ra, Chuyển nội bộ thì mỗi dòng chỉ còn phần đúng loại đó của chứng từ, cộng lại bằng số ở đầu trang; số dư sau mỗi dòng vẫn là
  số thật. Bút toán gồm mấy việc thì sổ của tài khoản nào chỉ nêu đối ứng của việc có ghi vào tài khoản ấy. Tối đa 1.000 dòng mới nhất
  (xếp theo số tiền thì 1.000 dòng lớn nhất), số dư vẫn tính trên mọi chứng từ.
- **Kỳ** (`ky`): `2026-10` tháng, `2026-q4` quý dương lịch, `nam-2026` năm tài chính theo BC Settings, `2026-10-01_2026-10-15` từ ngày đến
  ngày. Kỳ chưa hết thì kỳ để so cũng chỉ lấy ngần ấy ngày. Kỳ để so bắt đầu trước tháng đầu tiên của sổ, hay kết thúc trước ngày đầu tiên
  của sổ, thì không so.

## Báo cáo tài chính (`#/bao-cao-tai-chinh`)

`bc.api.tc.get_statements` trả một lượt cả ba thẻ nên chúng luôn khớp nhau: **Bảng cân đối**, **Kết quả kinh doanh**, **Chi tiết tài
khoản**. Bấm một tài khoản thì vào sổ của nó, `#/bao-cao-tai-chinh/so?tk=&ky=`. Xem theo tháng, quý, năm tài chính. Đây là báo cáo quản
trị, tên dòng viết cho người không làm kế toán, không phải mẫu báo cáo nộp cơ quan thuế.

- **Nguồn**: `GL Entry` chưa huỷ của một công ty (`cn.company`), đến hết hôm nay, theo sổ tài chính mặc định nếu có dùng Finance Book.
  Chứng từ ghi ngày sau hôm nay không tính ở hai màn này (Báo cáo tài chính ghi có bao nhiêu), mục Phải thu, Phải trả thì tính.
- **Tài khoản nào vào dòng nào** (`_so_cai.PLACE`): theo số hiệu của hệ thống tài khoản Việt Nam (Thông tư 200, 133, 99), đọc ở ô Account
  Number hoặc đầu tên ("1111 - Tiền mặt"). Không có số thì theo tài khoản cha, rồi Account Type, Account Category, Root Type. Site dùng hệ
  thống tài khoản khác thì bỏ qua số.
- **Bảng cân đối**: khách còn nợ ở Tài sản, khách trả trước ở Nợ phải trả, không trừ cho nhau; nhà cung cấp, tạm ứng, phải thu phải trả
  khác cũng vậy. Balance Sheet của ERPNext trừ sẵn nên từng dòng, và tổng tài sản, có thể khác; tài sản trừ nợ phải trả thì như nhau. Lãi
  lỗ chưa kết chuyển nằm sẵn trong Lãi để lại. Cột để so là số dư cuối kỳ trước. Riêng kỳ mà sổ mới bắt đầu, trước đó chỉ có hoá đơn cũ
  nhập làm số dư ban đầu và vài chứng từ lẻ, thì cột ấy là số dư ban đầu, màn ghi rõ nhập tháng nào.
- **Kết quả kinh doanh** bỏ mọi bút toán **kết chuyển** (`_so_cai.closings`). Profit and Loss của ERPNext chỉ bỏ Period Closing Voucher,
  nên công ty kết chuyển hằng tháng qua 911 thì báo cáo đó ra 0 ở tháng đã kết chuyển, ở đây vẫn ra lãi lỗ thật. Số chính là lãi **trước
  thuế**, vì thuế thu nhập doanh nghiệp thường ghi theo quý. Bút toán gồm mấy việc thì tách ra như ở Dòng tiền rồi xét từng việc, nên hoàn
  nhập dự phòng, giảm giá cho khách, khấu trừ thuế gõ chung tờ khoá sổ vẫn là số thật. Việc nào là kết chuyển:
  - doanh thu, chi phí với 911 hoặc 4212 (lãi năm nay). Với 4211, hay 421 không chia nhỏ, thì phải lấy bớt doanh thu, chi phí đi (nợ 511,
    có 642); chỉ ghi thêm chi phí ("nợ 642, có 4211") là đưa số của năm trước vào năm nay, vẫn kể. Bút toán sau đó ghi ngược lại đúng số
    ấy được hiểu là gỡ ra, nên tài khoản nào cả tháng chỉ có mỗi bút toán của năm trước mà khoá sổ thẳng sang 4211 bằng một tờ riêng thì
    chi phí ấy không hiện nữa;
  - lẫn cả tài khoản khác mà không tách ra được (thuế, chia lãi, trích quỹ): chỉ phần chuyển sang 911, 421, và phần ấy phải cân với 911,
    421. Chi phí 621, 622, 627 chuyển vào 154, 155 không phải kết chuyển;
  - 521 sang 511; cùng tờ mà chuyển tiếp chính 511 ấy sang 4211 thì cả hai;
  - ghi ngược lại một lần kết chuyển: nút Reverse Journal Entry, huỷ chứng từ khi bật Enable Immutable Ledger, hay kế toán gõ tay ngược
    lại đúng các số ấy, một tờ gỡ một tờ hay gỡ cả ngày khoá sổ.
  - Không phải: ghi thêm doanh thu và chi phí với 911, 4212 khi sổ chưa khoá lần nào. Đó là số luỹ kế từ đầu năm, đưa vào lúc bắt đầu dùng
    sổ.
  - Chỗ không nhận ra được: tờ khoá sổ gõ hết các dòng nợ rồi mới tới các dòng có thì việc thật lẫn trong đó bị coi là kết chuyển; tháng
    có lãi đúng bằng 0 thì tờ khoá sổ không có dòng 911, 421 nào, doanh thu và chi phí tháng ấy ra 0.
- **Đã khoá sổ chưa** (`_books`): kỳ đã hết mà quá nửa doanh thu, chi phí của tháng cuối đã kết chuyển thì màn ghi "Đã có bút toán khoá
  sổ". Bút toán đề mười ngày đầu tháng là khoá tháng trước; tờ ghi ngược lại đúng một tờ khoá sổ thì bỏ tờ ấy khỏi tháng của nó, dù đề
  ngày nào; gỡ mấy tờ bằng một tờ, hay gỡ một phần, thì trừ vào tháng đã khoá đúng số ấy, không có thì tháng gần nhất đã khoá ít nhất ngần
  ấy. Chưa khoá, mà ba tháng trước đó có ít nhất hai tháng đã khoá, thì nhắc số còn có thể thay đổi. Công ty kết chuyển mỗi năm một lần
  thì không nhắc.
- **Nhắc việc trên màn**: hai bên lệch nhau (chứng từ chỉ ghi một bên), số dư đầu kỳ chưa cân, tiền hoặc hàng âm, có doanh thu mà chưa có
  giá vốn, chi phí sản xuất còn ở 621, 622, 627 (chưa tính vào giá thành thì lãi đang thấp hơn thật; tháng đang chạy có thì là bình
  thường), chi phí mà ba tháng trước tháng nào cũng có còn tháng này chưa ghi, vd lương, khấu hao (lãi đang cao hơn thật).
- **Tự so với ERPNext**: Trial Balance cùng kỳ (bỏ chọn "Show net values in opening and closing columns") cho dư đầu, phát sinh, dư cuối
  từng tài khoản; General Ledger cho sổ của một tài khoản. Tài khoản doanh thu, chi phí của tháng đã kết chuyển thì khác: Trial Balance
  cộng cả bút toán kết chuyển, ở đây không kể. Lãi lỗ của tháng chưa kết chuyển bằng Profit and Loss cùng kỳ.
- **Riêng tư** (cả hai màn): chứng từ có dòng của nhân viên (đối tượng Employee; tài khoản 141, 334, 353, kể cả khi không ghi tên ai; tài
  khoản có tên là lương, nhân công…) chỉ hiện tổng từng ngày, không tên, không số phiếu, không đếm số phiếu. Không trả diễn giải, số séc,
  tên người lập.
  - Tài khoản con của 141, 334 (trừ 3341, 3348) và của tài khoản chi phí nhân viên cộng vào tài khoản mẹ. Tài khoản chi phí mang tên lương
    của một người (họ tên, hay chỉ ông, bà, anh, chị… kèm tên), một chức danh thì cộng chung với các tài khoản lương cùng mẹ
    (`_so_cai._hide_people`). Mẹ là nhóm không có số thì lấy phần đầu số của các con; mẹ nằm ở dòng báo cáo khác thì các tài khoản ấy cộng
    vào nhau. Họ tên nhân viên (lấy ở Employee) nằm trong tên tài khoản khác thì thay bằng chữ "nhân viên"; ở doanh thu, giá vốn, hàng tồn
    kho, phải thu khách hàng, phải trả nhà cung cấp thì chỉ đổi tên, vẫn hiện từng chứng từ, vì có khi đó là tên một tỉnh, một siêu thị
    trùng tên nhân viên.
  - Số tài khoản ngân hàng che như ở Phải trả & quỹ. Đường dẫn dùng số hiệu tài khoản hoặc mã băm có cả giờ tạo tài khoản, không dùng tên
    đầy đủ.
  - Khác mục Nhân sự & lương: tổng chi phí lương ở đây **gồm cả lương Ban lãnh đạo** và xem được cả tháng đang chạy. Ai xem được cả hai
    mục thì trừ ra được khoảng lương của Ban lãnh đạo.
- **Ẩn mảng**: hai mảng này lấy lại số của Phải thu, Phải trả & quỹ, nên đang ẩn một trong hai mục đó thì ẩn cả hai mảng này. Ẩn Dòng tiền
  thì sổ của tài khoản tiền cũng không mở được từ Báo cáo tài chính, nhưng số dư và tổng vào, ra từng tài khoản vẫn còn ở thẻ Chi tiết tài
  khoản. Ẩn Nhân sự & lương không bỏ chi phí lương khỏi Báo cáo tài chính.
- **Trợ lý AI** không đọc hai mảng này. Công cụ tra SQL của Trợ lý (chỉ người quản trị hỏi được) thì trước đây đã đọc được bảng sổ cái,
  hai mảng này không mở thêm gì.
- **Nhớ tạm**: Dòng tiền theo TTL cache; Báo cáo tài chính nhớ cả sổ cái gộp theo tháng (`_so_cai.cube`), nên đổi kỳ không phải đọc lại cả
  sổ. Kế toán đổi tên, đổi loại một tài khoản thì bản nhớ cũ tự bỏ. Trang của một khoản và sổ của một tài khoản luôn đọc mới; ↻ Làm mới ở
  đó bỏ luôn bản nhớ của màn ngoài.

## ATTP (`#/attp`)

`bc.api.attp` — cùng số với màn **Tổng quan ATTP** và **Báo cáo tháng** của Ban ISO (app sx): gọi helper
của sx (19 mảng, hộp nhắc, luật đèn), chỉ làm lại 2 chỗ phụ thuộc người xem: chỉ số Vòng kiểm (sx gọi
`dashboard` có guard) và mục biên bản (sx tính "chờ BẠN ký" theo người mở màn). Không trả route SPA của
sx, bỏ chi tiết dòng sổ. Site không cài sx → trang báo "chưa có số liệu".

## Vận chuyển (`#/van-chuyen`)

`bc.api.vc` đọc mềm app **vanchuyen** (+ phiếu kiểm thu hồi của **ketoan**), một tháng chọn được (mặc
định tháng này, cắt ở hôm nay):

- **Giao hàng**: hoá đơn bán đã duyệt trong tháng theo hình thức × trạng thái vận chuyển (bỏ hàng trả,
  hoá đơn đầu kỳ, đúng nhóm khách `Showroom` như vanchuyen), giá trị trước VAT. **Giao được ngay lần
  đầu** = dòng chuyến kết thúc đầu tiên của mỗi đơn là "Đã giao".
- **Ảnh chụp hôm nay** (không đổi theo tháng chọn, như pool điều phối của vanchuyen; bỏ đơn cũ hơn 180
  ngày): đơn **chờ giao quá 3 ngày** và đơn xe nhà **chưa xếp chuyến** — tính theo dòng chuyến (chuyến
  nháp vẫn tính; cột trạng thái xếp trên hoá đơn chỉ cập nhật khi duyệt chuyến).
- **Chuyến**: tải trung bình có trọng số theo m³ (% thể tích), bỏ chuyến mà xe chưa khai sức chứa.
- **Cước**: chỉ chuyến đã duyệt. % cước / doanh thu đã giao tính CẢ HAI vế trên chuyến đã hoàn thành
  (đơn tách nhiều chuyến chia theo số kiện). Cảnh báo: chuyến đánh dấu đã trả mà bút toán chi chưa duyệt /
  đã huỷ; chuyến đã huỷ mà bút toán trả cước còn hiệu lực; cước sửa tay. **Tháng dưới 5 lái xe chạy: không
  hiện tiền cước** (cước là thu nhập lái xe — cùng ngưỡng với lương).
- **Sự cố** ("hàng chưa về" chỉ tính sự cố có hàng quay về — trường này mặc định "Chưa về" trên mọi sự
  cố), **thu hồi hàng** (chặng theo phiếu kiểm của Kế toán khi đã có), **đội xe** (lịch đăng kiểm / thay
  dầu / bảo dưỡng gọi hàm thuần của vanchuyen, chi phí xe năm nay).

Mỗi khối chạy riêng: site chạy bản vanchuyen cũ (thiếu cột hàng-về / trả cước) chỉ mất đúng chỉ số đó; lỗi
bất kỳ trong một khối chỉ tắt khối đó (ghi Error Log). Không trả tên / SĐT lái xe, tên khách, người liên hệ,
ghi chú tự do; biển số xe được hiện.

## Nhân sự (`#/nhan-su`)

`bc.api.ns` — chỉ số tổng hợp, không tên / mã nhân viên:

- **Quân số** theo trạng thái × bộ phận (khoán = bộ phận "Công khoán - HGC" như app ns); **vào / nghỉ
  12 tháng** theo ngày vào làm / ngày nghỉ trên hồ sơ (không dùng ngày sửa hồ sơ).
- **BHXH**: tỷ lệ đóng trong số đang làm, số người quá 30 ngày chưa đóng mà chưa ghi lý do (= cảnh báo
  của ns). Lý do không đóng chỉ hiện gộp, nhóm < 5 người bị gộp.
- **Quỹ lương THỰC NHẬN** 12 tháng theo loại: công nhật (SalaryDay) và khoán (phiếu lương khoán của
  sx); mỗi người mỗi tháng một phiếu như màn Lương của ns. Tháng trước + tháng này là tạm tính (gồm
  nháp); tháng cũ hơn chỉ phiếu đã duyệt. Trước tháng có phiếu đầu tiên hiện "chưa có dữ liệu" (không
  phải 0); tổng tháng ghi "chưa gồm khoán" khi một loại chưa có phiếu. **Không gồm lương Ban lãnh đạo.**
  Theo bộ phận chỉ cho **tháng đã chốt gần nhất, phiếu đã duyệt** (tháng tạm tính đổi theo từng phiếu HR
  nhập — so hai lần xem sẽ ra lương một người). Ngưỡng **5 người có tiền trên phiếu** (phiếu 0 đ không
  tính): nhóm nhỏ hơn gộp vào nhóm khác, không hiện tiền; tiền làm tròn 100.000 đ; người xem không bỏ qua
  cache được (chỉ quản trị bấm Làm mới mới tính lại ngay). Cảnh báo khi site chưa bật tính lại phiếu công
  nhật (`ns_tinh_lai_salaryday`).
- **Giấy tờ** hết hạn / sắp hết (HĐ, khám SK, ATTP — ATTP khớp cả option lưu sai chữ trên site) và
  **việc tồn** của Phòng nhân sự (gọi hàm thuần `canh_bao.tinh` của ns, đếm theo người).

## Báo cáo sản xuất (`#/san-xuat`)

`bc.api.sx_hop` — số hộp sản xuất **QC ghi theo ngày ở phần Ghi hộp của app sx**, một tháng chọn được (mặc định tháng
này, cắt ở hôm nay; tháng sai dạng / tương lai → tháng này — như mọi màn theo tháng; Hỏi đáp thì từ chối tháng tương
lai, xem dưới). Nhóm menu **Sản xuất**, đứng trước SX Hàng Tết.

- **Nguồn** (chỉ đọc): ngày sản xuất `SX Ngay San Xuat` chưa huỷ → bảng vào hộp `SX Bang Vao Hop` chưa huỷ của ngày đó →
  dòng `SX Bang Vao Hop Item` (mã, số hộp, cờ công nhật / khoán chung). Ngày huỷ, bảng huỷ không tính.
- **Đếm gì**: mọi dòng đều là hộp đã làm — dòng khoán của từng người, dòng **công khoán chung** (cả hai là "khoán") và
  dòng **công nhật** (dòng vừa công nhật vừa khoán chung tính là công nhật, như sx). Tổng từng ngày = đúng con số ô ngày
  trên lịch tháng của tab Ghi hộp mà quản lý thấy (bộ thử so vi sai với `sx.api.lich` thật). Dòng chưa chọn mã vẫn vào
  tổng ngày (nhóm "Khác") nhưng không có dòng theo mã.
- **Đã chốt** = viền xanh của lịch Ghi hộp: ngày có bảng còn hiệu lực mà phần vào hộp đã đồng bộ lương xong (không chờ,
  không lỗi) — từ D123 sx bỏ nút chốt nên cờ `chot_vaohop` không còn ai đặt; sx cũ chưa có hai cột đồng bộ thì dùng cờ
  đó. KPI cảnh báo "n ngày chưa chốt" (số còn có thể đổi).
- **Màn**: Tổng hộp tháng (so cùng kỳ tháng trước — ngày 1 tới cùng ngày trong tháng, kẹp cuối tháng — và cả tháng
  trước), quy thùng, TB hộp / ngày có ghi, ngày ghi gần nhất, công nhật (hộp + tỷ lệ), số mã; biểu đồ từng ngày (khoán /
  công nhật chồng nhau, Chủ nhật tô đỏ, đường TB / ngày của tháng trước); bảng **Theo ngày** (ngày không ghi hiện "—",
  bấm một ngày mở chi tiết theo mã của ngày đó — `get_day`, có tách phần khoán chung); nhóm Tết / truyền thống / khác;
  bảng **Theo mã** (10 dòng / trang); 12 tháng. Điện thoại: bảng theo ngày thành thẻ. `days` của API xếp **mới nhất
  trước** (như bảng; biểu đồ tự đảo lại).
- **Chi tiết ngày không cũ hơn dòng ngày**: màn gửi `since` = `meta.generated_at` của bảng tháng đang hiện; bản cache
  của `get_day` tính không sau mốc đó thì máy chủ tính lại (sau ↻ hay Làm mới chung, hôm nay QC còn ghi tiếp, chi tiết
  vẫn khớp dòng ngày); bản cache mới hơn vẫn dùng.
- **Lỗi ≠ chưa cài**: chỉ `meta.sx = false` mới hiện "app sx chưa cài"; máy chủ tính hỏng (`error: true`, đã ghi Error
  Log) → "Không tải được số ghi hộp — quản trị xem Error Log"; chi tiết ngày hỏng → "Không tải được chi tiết ngày".
- Thùng = hộp / quy cách "Thùng" của mã (như SX Hàng Tết): mã chưa khai quy cách không góp thùng, số hộp vẫn đủ. Làm
  tròn 2 số lẻ một lần: thùng một ngày (= total của chi tiết ngày) từ tổng chưa làm tròn của các mã; KPI thùng = cộng cột
  thùng các ngày, nên dòng "Cả tháng" đúng bằng cộng cột (cộng thùng theo mã có thể lệch vài phần trăm thùng). Mã ẩn
  (Quản trị › Ẩn sản phẩm) chỉ mất khỏi danh sách theo mã; mọi tổng giữ nguyên.
- **Khác SX Hàng Tết và Nhập TP**: SX Hàng Tết đếm hàng **đã nhập kho thành phẩm** theo phiếu kho (Manufacture /
  Material Receipt…); Kho › Nhập TP đếm **phiếu nhập thủ kho đã duyệt** và giá trị theo sổ. Màn này là số **đã ghi là
  đóng xong** trong ngày, trước khi vào kho — nên lệch ngày / lệch số với hai màn kia là bình thường (hàng ghi hôm nay có
  thể mai mới nhập kho, hộp chưa nhập vẫn nằm ở "đã vào hộp chưa nhập kho" của Nhập TP).
- **Riêng tư**: chỉ số hộp theo ngày × mã × loại dòng. Không đọc người làm, người ghi, đơn giá, thành tiền, bảng ăn ca,
  người chốt (bộ thử tĩnh chặn trên SQL của module).
- **Ghi hộp so với nhập kho** (khối giữa "Theo ngày" và "Theo mã", `get_compare`, cùng tháng chọn; tải song song, hỏng
  riêng — khối này lỗi không xoá phần trên và ngược lại):
  - **Ghi hộp** = đúng số hộp ở trên, theo **ngày sản xuất**. **Nhập kho** = phiếu nhập thành phẩm **thủ kho đã duyệt**
    (`SX Phieu Nhap TP` docstatus 1) theo **ngày nhận**, số = Σ số đếm của dòng — tổng tháng và từng ngày bằng đúng màn
    Kho › Nhập TP (bộ thử so vi sai). Phiếu nháp (kể cả phiếu nháp Tết đang giữ hàng) và phiếu huỷ chưa phải nhập kho.
  - **Chênh lệch = nhập kho − ghi hộp**, cùng dấu với bảng đối chiếu kho của Quản lý trên app sx
    (`sx.api.portal._vao_hop_vs_nhap_kho`, bộ thử so vi sai từng mã). Âm = đã ghi hộp mà chưa nhập kho (bình thường khi
    hàng còn ở xưởng); dương = kho nhận nhiều hơn số ghi (thường là ghi sót). Màn luôn ghi dấu + chữ ("−120 hộp · chưa
    nhập kho", "+30 hộp · nhập vượt số ghi", "0 · khớp"), không chỉ tô màu. sx cắt số đếm lẻ thành số nguyên; bc giữ 2
    số lẻ — số nguyên thì hai bên trùng.
  - **Từng ngày lệch là thường**: hàng ghi hôm nay mai mới nhập, hàng ghi cuối tháng trước nhập đầu tháng này — xem cột
    **Luỹ kế** (cộng dồn chênh lệch từ ngày 1). Bảng theo ngày chỉ hiện ngày có dòng **so được** (hộp hoặc phiếu của mã
    đơn vị Hộp, hộp chưa chọn mã) — ngày chỉ có mã khác đơn vị / dòng phiếu không mã không thành dòng "0 · 0 · 0".
    Ngay trên ba thẻ ghi tháng của khối ("Tháng MM/YYYY · từ … đến …"); trang tổng lỗi thì ô chọn tháng vẫn giữ tháng vừa
    chọn — ô chọn, khối và nút làm mới luôn cùng một tháng.
  - **Đơn vị**: ghi hộp đếm hộp, phiếu nhập đếm theo đơn vị kho của mã. Mã có đơn vị kho khác "Hộp" (hoặc không còn
    trong danh mục) vẫn liệt kê với nhãn **ĐVT khác** (cột chênh lệch "—"; API trả `lech: null` để Trợ lý AI không trích
    "Kg trừ hộp" như lệch hộp) nhưng ra khỏi cả hai vế của mọi tổng và mọi dòng ngày. Hộp **chưa chọn mã** vẫn vào ghi hộp, không phiếu nào khớp được nên nằm trong phần "chưa nhập kho"; dòng
    phiếu không mã không cộng. Ghi chú dưới bảng nói số hộp / số mã bị loại khi có.
  - Thẻ **Chưa nhập kho** / **Nhập vượt số ghi** = cộng phần âm / phần dương theo từng mã, mọi mã đơn vị Hộp kể cả mã
    "khớp" (nên lệch tổng = nhập vượt − chưa nhập, đúng cả sau làm tròn: ba mã +0,004 → "nhập vượt 0,01 hộp (0 mã)"), kèm số mã; chip lọc bảng theo mã theo hai nhóm đó. Mã xếp nhóm theo lệch **đã làm tròn 2 số lẻ** — đúng số
    trên bảng: lệch 0,004 là "0 · khớp" ở thẻ, bảng lẫn chip (số mã ở thẻ = số đếm ở chip); mã không có hộp mà nhập làm
    tròn 0 không thành dòng. Mọi số lượng làm tròn 2 số lẻ một lần từ số gốc (cả hai số "hiện tại" lấy từ Nhập TP: Nhập TP
    hiện 3 số lẻ, ở đây 2 số lẻ từ cùng số gốc — 0,3749 là 0,37, không 0,38).
  - Trên điện thoại bảng ngày đối chiếu là thẻ: bốn số của một ngày nằm một hàng, thẳng cột giữa các thẻ; số dài (6 chữ
    số có phần lẻ) không đè sang ô bên mà cả ô xuống hàng dưới. Bảng theo mã cũng thành thẻ (tên ở hàng đầu, Ghi hộp ·
    Nhập kho · Chênh lệch có nhãn — cột chênh lệch không bị đẩy khuất). Ở thẻ Chênh lệch, chữ "chưa nhập kho" / "nhập
    vượt số ghi" / "khớp" nằm dòng riêng dưới con số.
  - Dải **Hiện tại** (tới hôm nay, KHÔNG theo tháng chọn), mỗi số tính riêng (một số hỏng thì hiện "—"): **Đã ghi hộp,
    chưa nhập kho** = khối "đã vào hộp chưa nhập kho" của Nhập TP (`kho_nhap._vao_hop`, port `sx.api.khotp.tran_con_lai`
    / `cho_nhan`: 30 ngày gần nhất, trừ phần phiếu nháp Tết; khi xưởng đã đặt **mốc tính nợ vào hộp** (sx D230) và mốc nằm
    trong 30 ngày đó thì tính từ mốc, cộng phần mang sang — ô ghi "n mã · tính từ mốc dd/mm", API kèm `moc` / `mang_sang`),
    **Phiếu nhập chờ thủ kho duyệt** = khối phiếu chờ duyệt của
    Nhập TP (`kho_nhap._cho_duyet`), **Kho nhận vượt số ghi hộp** = sổ nợ vào hộp sx tự ghi khi phiếu nhận vượt số chấm
    (`SX No Vao Hop` đang "Chờ chấm", như `khotp.so_no_vao_hop`; thiếu bảng → "—"). Số nợ theo đơn vị kho của từng mã
    (sx ghi nợ cả mã Kg / Gói) nên ô này chỉ cộng mã đơn vị **Hộp** (số, số mã, lâu nhất) và nói thêm "n mã đơn vị khác
    không cộng" — như sx `so_no_vao_hop` không bao giờ cộng lẫn mã. Phiếu chờ duyệt lẫn đơn vị → "nhiều đơn vị kho, không
    cộng" thay vì một số hộp. Hai số đầu bấm sang Nhập TP. Phần tháng hỏng (`error: true`) thì vẫn hiện dải này.
  - Site không cài sx → khối ẩn (phần trên đã báo); có sx mà thiếu bảng phiếu nhập → "Chưa đối chiếu được"; tháng không
    có cả hai → "Tháng này chưa có số ghi hộp lẫn nhập kho". Không đọc người lập / duyệt, ghi chú, lý do, tên phiếu.
- Site không cài sx / thiếu bảng → "Chưa có số liệu ghi hộp" (không lỗi, không Error Log); tháng không có số → "Chưa có
  số ghi hộp trong tháng này". Ẩn / hiện được như mọi mảng (`_guard("san-xuat")`). Trợ lý AI đọc hai khối tháng này
  (`san-xuat.overview` và `san-xuat.compare`, nhóm "Kho & SX"; hỏi đáp nhận `thang` ở cả hai), chưa có quy tắc riêng. Gói số cắt danh sách còn 30
  phần tử đầu — vì `days` mới nhất trước, tháng 31 ngày chỉ mất ngày 1, không mất hôm nay. Hỏi đáp từ chối `thang` sau
  tháng này (mọi khối theo tháng: Báo cáo sản xuất, Kiểm kê, Nhập TP, Vận chuyển, ATTP báo cáo) — các khối đó lặng lẽ trả
  tháng này nên mô hình sẽ đọc nhầm số tháng này thành số tháng hỏi.

## Kho (`#/ton-kho`, `#/han-dung`, `#/kiem-ke`, `#/nhap-tp`)

Bốn màn, mỗi màn một mảng ẩn / hiện được. Chung cho cả nhóm (`bc.api.kho`):

- **Số "bây giờ" = Bin** (như ERPNext / sổ cái, gồm cả phiếu ghi ngày sau hôm nay); giá trị tại một ngày và mọi dòng
  chảy (nhập, xuất bán, kiểm kê, điều chỉnh) = Σ chênh lệch giá trị trên sổ kho (dòng chưa huỷ). Giá trị theo **giá vốn,
  chưa VAT**. Không bao giờ cộng số lượng sổ kho làm số tồn (phiếu kiểm kê không lô ghi số lượng 0).
- Công ty = công ty mặc định của Kế toán (như Công nợ); kho thuộc công ty theo danh mục kho. **Vai trò kho**: kho thành
  phẩm (BC Settings / SX Settings), cửa hàng (kho của POS Profile đang dùng), hàng đi đường (loại Transit), xưởng / bán
  thành phẩm / nguyên vật liệu (SX Settings), **kho trả về & cách ly** (SX Settings hoặc cờ kho hàng lỗi) — kho nhóm cấu
  hình được bung ra các kho con; kho ngừng dùng còn hàng vẫn tính.
- **Thành phẩm** = danh sách thành phẩm của app sx (gồm mã ngừng dùng); site không có sx → mọi mã trong cây nhóm Tết và
  truyền thống. Nhóm hàng theo **cây** (nhóm con của "Hàng Tết" vẫn là Tết — các màn Kinh doanh so đúng tên nhóm, chỉ lệch
  khi nhóm có nhóm con; dải sức khoẻ báo).
- Số lượng theo đơn vị kho; **không cộng Hộp với Kg**; thùng theo quy cách "Thùng" của mã, mọi tổng thùng kèm phần hộp
  chưa khai quy cách. **Giá vốn dự phòng** (tồn âm, mã chưa có giá): giá kho đó → giá kho khác cùng công ty → lần ghi sổ
  gần nhất → giá vốn trên mã → "chưa có giá vốn"; không dùng giá mua.
- Đọc mềm app sx; không gọi method whitelisted nào của app khác, không dùng hàm có ghi dữ liệu của sx (bộ thử chặn
  import). BC Settings mục **Kho**: số ngày tính số ngày tồn (90), chậm luân chuyển (90), tồn chết (180), cận date (60).

**Tồn kho** — giá trị tồn hiện tại theo khu vực kho và nhóm hàng (thành phẩm hộp / thùng ngoài kho trả về & cách ly; dòng
"Kho thành phẩm" cùng số với màn Thời gian thực), xu hướng 12 tháng + **nhập–xuất–tồn theo tháng** (tồn đầu + nhập mua,
xuất bán (giá vốn hàng xuất, gần như gộp — hàng trả MT/NPP không qua kho), kiểm kê sản xuất, phiếu kiểm kho cửa hàng &
kho khác, dọn tồn, nhập tạm, bù nợ BOM, nhập / xuất khác, nội bộ = tồn cuối — khớp từng đồng), **số ngày tồn kho**
(truyền thống luôn; Tết chỉ trong mùa bán), **hàng chậm luân chuyển / tồn chết** (theo ngày xuất bán hoặc dùng sản xuất
cuối, gồm xuất bù nợ BOM; Tết tách riêng theo giai đoạn mùa), **sức khoẻ số liệu** (định giá lại đang chạy / lỗi, phiếu
ghi ngày tương lai, sổ lệch Bin, cho phép âm, hoá đơn POS chưa gộp, hoá đơn chưa trừ kho, …). Phần quét cả sổ cache theo
ngày (Làm mới tính lại).

**Hạn dùng & tồn âm** — thành phẩm theo hạn dùng: hết hạn (lô hết hạn hôm nay vẫn còn hạn), cận date ≤ N ngày, chưa rõ
hạn (lô không ghi HSD, lô tồn cũ, phần chưa gắn lô, mã chưa quản lý lô), phần âm — các phần cộng lại **đúng bằng** tồn
thành phẩm theo sổ; giá trị theo lô là ước tính (số lượng × giá vốn bình quân kho). **Tồn không bán được** = kho trả về &
cách ly + lô đang thu hồi còn ngoài kho đó + hàng hết hạn. **Tồn âm** theo mã (giá trị theo giá vốn dự phòng) và theo lô.
Số theo lô chụp cùng lúc với Bin, giữ ≤ 1 giờ (ghi giờ chụp).

**Kiểm kê & điều chỉnh** (chọn tháng) — lần kiểm kê gần nhất từng kho (phiếu kiểm kê sx; cửa hàng / kho khác theo phiếu
kiểm kho ERPNext; kho sx lấy lần mới hơn của hai nguồn), phiếu đang đếm, phiếu huỷ chốt, độ chính xác tồn của lần kiểm
gần nhất; chênh lệch trong tháng: kiểm kê sản xuất (theo ngày hiệu lực của lần kiểm, gồm phiếu bù ghi lùi và phần ghi ở
**kho khác** khi bật quản lý lô — sx nhập bù tồn âm về 0 là điều chỉnh thật), phiếu kiểm kho cửa hàng & kho khác (thừa /
thiếu / đổi giá), dọn tồn của sx, **xuất huỷ / xuất mẫu / xuất khác** (không gồm xuất bù nợ BOM). Kiểm kê sản xuất ở đây
khớp dòng tương ứng của nhập–xuất–tồn trừ phần ghi lùi ngày.

**Nhập TP & giá vốn** (chọn tháng) — thành phẩm nhập kho theo phiếu nhập đã duyệt (từng ngày, 12 tháng, hộp + thùng +
giá trị theo sổ), đối chiếu phiếu ↔ phiếu kho, hàng nhập Kho TP ngoài phiếu sx; **tình hình hôm nay**: phiếu chờ duyệt
(phần sẽ thành nợ BOM), đã vào hộp chưa nhập kho (như danh sách "Vừa vào hộp — chưa nhập kho" của sx: 30 ngày gần nhất;
khi xưởng đã đặt **mốc tính nợ vào hộp** — sx D230, `SX Settings.no_vh_tu_ngay` — mà mốc nằm trong 30 ngày đó thì chấm,
đã nhận và phiếu nháp Tết đều tính từ mốc, cộng phần đã vào hộp trước mốc mà lúc đặt mốc chưa nhập kho
(`no_vh_mang_sang`, chỉ dòng chấm trong 30 ngày); màn ghi "Tính từ mốc dd/mm/yyyy (sx chỉ tính nợ vào hộp từ mốc này)…
cộng X hộp…", API trả thêm `moc` / `mang_sang`; phần mang sang của mã khác đơn vị Hộp (Kg…) không nằm trong X hộp mà
ghi ngay trên dòng "Mã không tính bằng hộp" của mã đó — "(tính cả 1,5 Kg vào hộp trước mốc…)", API `rows[].mang_sang`;
hai ô do lệnh sx ghi dạng ngày ISO — mốc không phải ngày thật thì như chưa đặt mốc, dòng mang sang có ngày hỏng
(kể cả `0000-00-00`) chỉ bỏ mã đó, không lời nhắn lỗi nào theo phản hồi; Trợ lý AI được dặn: có `moc` thì số tính từ
`moc`, `from` / `so_ngay` chỉ là cửa sổ 30 ngày gốc), **nợ BOM đang mở** (giá tạm lúc nhập, tuổi, mã đã có BOM xử lý được
ngay), nguyên liệu còn treo trên sổ (ước tính), thành phẩm đang tồn giá vốn 0.

## Trợ lý AI (`#/tro-ly`, quản trị: `#/ai`)

Mỗi sáng 5:30 máy chủ đọc lại **đúng các con số của các màn báo cáo**, dùng quy tắc có ngưỡng để tìm việc đáng chú
ý toàn công ty, rồi (nếu bật) nhờ Claude viết lại lời cho dễ đọc. Lãnh đạo mở `/bc#/tro-ly` thấy danh sách việc
cần chú ý: cái gì, bao nhiêu, nên làm gì, bấm sang màn gốc để xem số. Đặc tả: `docs/SPEC_bc_ai.md`; bản này làm
giai đoạn P0 + P1 + P2 (P2: OpenAI phản biện lời AI, nhóm Kiểm soát chứng từ / giá / chỉ số lệch chuẩn, bản tin tuần /
tháng) + P3 (hỏi đáp bằng lời ở `#/hoi-dap`, đặc tả riêng `docs/SPEC_bc_ai_p3.md`, **mặc định tắt**) — mục "Hỏi đáp
(P3)" cuối phần này.

**Luồng một lượt chạy** (`bc.ai.pipeline.run_daily`, cron `30 5 * * *` giờ của site → hàng đợi `long`, chống chạy
trùng):

1. `collect` gọi lại 25 lượt method `bc.api.*` dưới Administrator (`refresh=1`, làm ấm luôn cache buổi sáng) → gói
   số `pack[mảng][tên]`: 24 mục đúng như các màn đang hiện (gồm Báo cáo sản xuất tháng này, nhóm "Kho & SX"), cộng số vận chuyển của tháng trước (chỉ để quy tắc đọc,
   không gửi mô hình). Không đọc thẳng chứng từ nào: muốn Trợ lý thấy thêm số gì thì thêm vào màn báo cáo trước.
2. 8 bộ dò hệ thống (`bc/ai/detectors/he_thong.py`, chỉ `SELECT`): Error Log tăng vọt, tác vụ định kỳ lỗi, email
   lỗi, hàng đợi ứ, sao lưu cũ, đĩa đầy, đăng nhập sai nhiều lần, Trợ lý lỗi 3 lượt liền. Error Log chỉ được đếm
   theo tên lớp lỗi / tên method của app đã cài; tiêu đề lỗi nguyên văn (có thể chứa email, tên khách) không vào
   gói số. Rồi 3 bộ dò kiểm soát (P2, mảng `tro-ly`, đọc được gói vừa dựng): chứng từ (`chung_tu.py`), giá
   (`gia.py`), lịch sử chỉ số (`kpi.py`) — mục "Nhóm Kiểm soát" dưới.
3. 49 quy tắc (`bc/ai/rules/*.py`, hàm thuần trên gói số, không SQL): kinh doanh 5, kho & sản xuất 11, công nợ 7,
   vận chuyển 6, nhân sự 3, ATTP 2, hệ thống 8, kiểm soát 7. Từng quy tắc đọc số nào, so ngưỡng ra sao:
   `docs/ai-rules-audit.md`.
4. Lưu vào `BC AI Insight` theo khoá tín hiệu: mới → mở; còn → cộng ngày kéo dài; hết → tự đóng; nguồn số lỗi →
   **giữ nguyên**, không đóng nhầm; đã đóng mà xuất hiện lại → mở lại.
5. Nếu bật AI, có khoá và chưa chạm trần chi: mỗi nhóm một lượt gọi Claude — viết lại lời, xếp ưu tiên, thêm khuyến
   nghị theo **bộ phận**, và được nêu thêm tối đa 3 nhận định ngoài quy tắc.
6. Máy chủ thay số vào lời rồi kiểm; lời không qua kiểm thì bỏ, tín hiệu giữ lời theo quy tắc.
7. (P2, khi đặt `ai_openai_model`) Ngay sau mỗi nhóm viết xong: OpenAI phản biện các lời AI vừa lưu của nhóm đó —
   mục "Phản biện" dưới.
8. Ghi `BC AI Run`: một dòng tổng + một dòng mỗi lượt gọi (token, chi phí, trạng thái) và ảnh chụp 70 chỉ số đầu màn.

Bước 5–7 hỏng kiểu gì (tắt AI, hết credit, API lỗi, quá giờ) cũng chỉ thành một trạng thái trong `BC AI Run`; màn
vẫn hiện đủ tín hiệu với nhãn "Quy tắc". Phản biện chạy sau khi lời của nhóm đã được lưu chắc: phản biện hỏng không
xoá được lời đã viết.

**Luật số.** Mô hình **không được viết con số**. Mọi số trong lời là chỗ giữ `{{path|kiểu}}` trỏ vào gói số
(`{{cong-no.receivables.kpis.overdue_pct|pct}}`), kiểu `tien | so | pct | ngay | chu`; máy chủ chèn số thật theo
đúng cách viết của màn báo cáo ("1,6 tỷ", "251 triệu", "35,0%", "5/11/2026"). Sau khi chèn, phần lời do mô hình viết
được soát lại; phạm một luật dưới đây, hoặc path không có thật, sai kiểu, path của nhóm khác → bỏ cả nhận định (đếm ở
cột "Bị loại" của lượt chạy, quản trị xem ở `#/ai`), thẻ giữ lời của quy tắc. Lời theo quy tắc cũng dựng bằng chỗ
giữ nên luôn khớp màn gốc tại lúc chạy.

Bộ soát là **danh sách cho phép** — cái gì không nằm trong danh sách thì bị loại:

- **Chữ số viết tay** chỉ được ở bốn dạng: (1) năm `20xx` hoặc cặp năm "2026/27"; (2) ngày **đủ năm** ("5/11/2026",
  "05.11.2026", "2026-11-05"), tháng/năm "10/2026", riêng "24/7" — "5/11" thiếu năm bị loại; (3) mã chứng từ / mã
  hàng viết hoa **chép nguyên văn từ dữ liệu đã gửi cho mô hình** (mã bịa, mã của dòng bị cắt khỏi đề bài, kiểu
  "SL-350 khách" bị loại), số hiệu sau ISO / HACCP / TCVN / QCVN / TK / QĐ / NĐ / TT, và cách viết tắt "T10",
  "Q3/2026"; (4) thời hạn / thứ tự tối đa hai chữ số đứng sát từ chỉ thời gian ("trong 7 ngày", "quý 4", "tuần 2").
  Cả bốn dạng vẫn bị loại khi có đơn vị đi sau ("5/11/2026 tỷ", "Tết 26 tỏi", "tháng 10 lần").
- **Số viết bằng chữ** bị loại khi đứng trước đơn vị, dù viết hoa, không dấu, viết tắt, tiếng lóng hay tiếng Anh
  ("HAI TỶ", "ba tram trieu", "hai mươi k", "năm xị", "five million"); cũng bị loại phân số bằng chữ ("ba phần
  năm"), bội số ("nhân đôi", "gấp ba", "tăng ba lần"). Số La Mã I / V / X chỉ được đứng sau từ chỉ thứ tự ("quý IV").
- **Chỉ chữ La-tinh**: chữ của bảng chữ khác (Nga, Hy Lạp…) bị loại; chữ trông như chữ số ("I2O", "lOO triệu") được
  tính là số.
- **Quanh mỗi chỗ giữ** (mọi kiểu): ngay trước chỉ được là đầu câu, một từ thường, hoặc `( , : ;` rồi dấu cách;
  ngay sau chỉ được là hết câu, một từ thường, hoặc dấu đóng / ngắt rồi dấu cách. Không được là chữ số, dấu cộng
  trừ, đơn vị, tên tiền tệ, "đồng" (trừ "đồng hồ", "đồng thời", "đồng nghiệp"…), "lần", "năm", từ chỉ số, từ phép
  tính ("trừ", "cộng", "trên", "gấp", "âm"…), "điểm" sau tỷ lệ. Giữa hai chỗ giữ luôn phải có một từ thường.
- Tiêu đề và mỗi khuyến nghị được soát như một dòng; trong thân, xuống dòng sau chỗ giữ không tính là hết câu.
- **Kiểu phải đúng với con số** — số đếm không được viết thành %, tiền không được viết thành số đếm (đối chiếu với
  70 chỉ số đã khai kiểu, với lời quy tắc của lượt đó, còn lại xét theo tên khoá).

Lời nhắc gửi mô hình nêu đủ các luật trên kèm ví dụ đúng / sai (test kiểm từng ví dụ đúng như lời nhắc nói). Soát
nhầm thì thẻ chỉ quay về lời quy tắc; soát sót mới là lỗi, nên bộ soát nghiêng về phía loại. **Giới hạn đã biết**
(máy không phân biệt được thật / giả): dạng chữ số được phép nhưng dùng sai nghĩa ("DSO 62 ngày"); số bằng chữ không
kèm đơn vị và không sát chỗ giữ ("hai khách lớn nhất"); số La Mã có L, C, D, M không kèm đơn vị.

Thẻ của quy tắc **không chạy được** ở lượt gần nhất (nguồn số lỗi) vẫn hiện nhưng mang nhãn "Số ngày … — chưa cập
nhật được", để số cũ không bị đọc như số sáng nay.

**Luật riêng tư.**

- Khoá API chỉ nằm trong `site_config.json` (`bc_ai_anthropic_key`, `bc_ai_openai_key`); không ở DocType, không trả ra API, không vào
  Error Log (thông báo lỗi được xoá mọi chuỗi trùng khoá trước khi lưu; Error Log của phần này chỉ ghi tên loại lỗi
  và dòng code). Chỉ `bc/ai/llm/` được gọi mạng và đọc khoá. Khoá dán lỗi (có dấu cách, xuống dòng) được coi như
  chưa có khoá — lượt chạy ghi `khong-khoa`.
- Gửi đi chỉ có payload của bc (đã qua luật riêng tư của từng màn: không tên nhân viên, lương gộp nhóm, số tài
  khoản đã che). Tên khách, chuỗi siêu thị và nhà cung cấp được thay bằng mã `KH#0001`, `NCC#0001` trước khi gửi và đổi
  lại khi lưu (`ai_mask_parties`, mặc định bật):
  - tên trên hồ sơ, mã hồ sơ, và cả tên cũ còn nằm trên hoá đơn đã duyệt (khách đổi tên) về cùng một mã;
  - tên chuỗi siêu thị khai trên khách (`custom_mt_chain`) và trên bảng kê thanh toán (`MT Payment Advice`): mỗi chuỗi một
    mã `KH#…`, dùng chung cho câu hỏi, kết quả SQL và gói số màn Phải thu; chuỗi trùng tên một khách thì dùng mã của khách
    đó. Nhãn "Chưa gán chuỗi" để nguyên;
  - tên nằm giữa một câu (vd "Nguồn: <tên NCC>" trong số ATTP) cũng được thay, khi đứng riêng thành từ và đủ dài
    (từ 2 từ hoặc 6 ký tự);
  - ô nào mang tên khách / NCC / chuỗi siêu thị mà không khớp hồ sơ nào thì vẫn được cấp mã mới — không để lọt;
  - khi lưu, chỉ mã **đã thật sự gửi trong lượt gọi đó** mới được đổi lại thành tên; mã mô hình tự bịa bị loại.
  Ghi chú của quản trị trên thẻ và ô "Bối cảnh công ty" là chữ tự do: cả hai được che như câu hỏi của phần Hỏi số
  liệu (gõ thường, VIẾT HOA, thiếu dấu đều nhận ra), còn tên gọi tắt thì máy không nhận ra — đừng ghi tên gọi tắt vào
  hai chỗ này. Đọc bảng tên bị lỗi thì lượt AI dừng, không gửi đề bài thiếu tên cần che.
- Đề bài và gói số không được lưu, không được ghi log. Lời chỉ được lưu sau khi đã thay số và kiểm.
- Người xem chỉ thấy nhận định dành cho lãnh đạo, đang mở, và **mọi** mảng mà nhận định dùng số đều đang hiện với
  họ (ẩn mảng Công nợ → nhận định công nợ biến mất; ẩn mảng Trợ lý AI → mất menu, API trả 403). Chứng từ liên quan,
  ghi chú quản trị, nhóm Hệ thống chỉ System Manager thấy.
- Mảng đang ẩn không được gửi cho mô hình. Lời AI được tính là "dùng số" của mọi mảng mô hình đã thấy trong lượt
  gọi đó, nên **vừa ẩn thêm một mảng thì các thẻ lời AI cùng nhóm tạm biến mất với người xem cho tới lượt chạy sau**
  — ẩn xong hãy bấm "Chạy ngay" ở `#/ai` để lời được viết lại không có số của mảng đó.
- Việc quản trị đã "Bỏ qua" không quay lại dưới dạng nhận định tự do của AI.
- Lời mô hình chỉ được trích số có trong **chính đề bài nó nhận**: số nằm trong khối không gửi (lịch sử chỉ số của mọi
  mảng, số vận chuyển tháng trước) hay phần danh sách bị cắt khỏi đề bài thì máy chủ vẫn điền được, nhưng lời đó bị loại
  như path sai (để một nhận định không mang số của mảng đang ẩn vào nhóm khác).
- bc vẫn chỉ đọc: phần này chỉ ghi `BC AI Insight`, `BC AI Run`, `BC AI Brief` và mục "Trợ lý AI" của BC Settings.

**Cấu hình** (`/bc#/ai`, hoặc mục "Trợ lý AI" trong `/app/bc-settings` — mọi field permlevel 1):

| Field | Ý nghĩa | Mặc định |
|---|---|---|
| `ai_enabled` | Cho Claude viết lời (lượt ngày + bản tin). Tắt thì vẫn chạy quy tắc mỗi sáng và bản tin theo quy tắc | tắt |
| `ai_claude_model` | Model viết lời hằng ngày | `claude-sonnet-5-5` |
| `ai_claude_model_deep` | Model viết bản tin tuần / tháng (trống = dùng model ngày) | `claude-opus-5-5` |
| `ai_openai_model` | Model OpenAI phản biện. **Trống = phản biện tắt** | trống |
| `ai_cap_openai_usd`, `ai_cycle_day_openai` | Trần chi / kỳ và ngày bắt đầu kỳ của OpenAI (như Claude) | 90 USD, ngày 1 |
| `ai_mask_parties` | Thay tên khách / chuỗi siêu thị / NCC bằng mã trước khi gửi | bật |
| `ai_max_signals` | Số tín hiệu tối đa gửi mỗi nhóm (đỏ trước, mới trước) | 40 |
| `ai_cap_claude_usd`, `ai_cycle_day_claude` | Trần chi mỗi kỳ và ngày bắt đầu kỳ; đã chi tới trần thì thôi gọi (đặt 0 = chặn hết) | 90 USD, ngày 1 |
| `ai_prices` | Giá mỗi model (USD / 1 triệu token vào, ra). Model chưa khai giá: vẫn chạy, chi phí ghi "chưa khai giá" và không tính vào trần | Sonnet 5.5: 2 / 10, Opus 5.5: 4 / 20 |
| `ai_context` | Bối cảnh công ty gửi kèm mọi lượt (mùa vụ, ưu tiên của năm) | trống |
| `ai_rules` | Ghi đè từng quy tắc: tắt, ngưỡng vàng, ngưỡng đỏ (trống hoặc 0 = dùng mặc định) | trống |

Ngoài trần mềm trên còn chặn cứng 30 lượt gọi mỗi ngày **mỗi nhà cung cấp** (bản tin tính chung với lượt ngày của
Claude; nút "Thử kết nối" cũng tính). Trần thật nằm ở Console của Anthropic / OpenAI: không gắn thẻ, không bật tự nạp —
hết credit thì API tự từ chối, lượt chạy ghi `het-credit` và dừng gọi tiếp nhà cung cấp đó. Giá ghi `ai_prices` theo
tên model đã đặt; model trả lời bằng tên bản chụp có hậu tố ngày (OpenAI hay làm vậy) mà chưa khai giá → tính theo giá
model đã đặt.

Trên màn `#/tro-ly`, quản trị đánh dấu từng việc "Đang xử lý", "Bỏ qua" 7 ngày / 30 ngày / hẳn, ghi chú (lượt sau mô
hình đọc ghi chú này để nói tiến triển thay vì báo như việc mới). Màn `#/ai`: trạng thái khoá Claude / OpenAI, "Thử kết
nối" từng bên, chi phí kỳ này / trần từng bên, "Chạy ngay", "Tạo bản tin tuần" / "Tạo bản tin tháng" + bảng 6 bản tin
gần nhất, bảng quy tắc (bật / tắt, ngưỡng), các lượt chạy gần nhất (cột bước đọc được: "Phản biện · <nhóm>", "Bản tin
tuần / tháng"), lời AI bị loại.

**Phản biện (P2, OpenAI).** Chỉ chạy khi `ai_openai_model` khác trống. Sau mỗi nhóm Claude viết xong, một lượt gọi
OpenAI (Responses API, ép đầu ra theo JSON schema, `store: false` — OpenAI không giữ lại câu trả lời) nhận **đúng gói số
người viết đã nhận** (đã che tên, đã bỏ mảng ẩn) cùng các lời AI vừa lưu (đã thay số, còn mã giả) và chấm từng lời:
`dong-y` hoặc `nghi-ngo` (khẳng định không có số đỡ, nguyên nhân không bằng chứng, dùng số sai nghĩa, mức đỏ / vàng
không tương xứng) kèm ghi chú ≤ 30 từ. Ghi chú qua đúng bộ soát số như lời người viết, thêm luật không thời hạn viết
tay ("45 ngày", "chín mươi ngày" — phản biện không có số ngày để đối chiếu) (sai → bỏ ghi chú, giữ verdict).
`nghi-ngo` → thẻ có badge "Cần kiểm chứng" (mọi người); ghi chú chỉ quản trị thấy. Phản biện không đổi lời, mức, trạng
thái, không ẩn gì; lời AI mới hôm sau xoá verdict cũ. Không model → không dòng Run nào; có model mà thiếu khoá / vượt
trần / hết credit → MỘT dòng `review:<nhóm>` của trạng thái đó rồi thôi phản biện cho cả lượt. Lời có số ngoài đề bài
người viết không được gửi phản biện.

**Nhóm Kiểm soát (P2).** Ba bộ dò mới chỉ đọc chứng từ (SQL chỉ `SELECT`, mốc ngày truyền tham số, bỏ chứng từ đầu kỳ;
"7 ngày" = hôm nay và 6 ngày trước). Tín hiệu nằm ở mảng `tro-ly`, nhóm lọc "Kiểm soát", dành cho lãnh đạo, không có nút
sang màn gốc; danh sách chứng từ làm bằng chứng (≤ 20) chỉ quản trị thấy. Mức vàng mặc định, đỏ chỉ khi quản trị đặt
ngưỡng đỏ ở `#/ai`.

| Quy tắc | Báo khi (ngưỡng vàng mặc định) |
|---|---|
| `ct.huy_nhieu` | Số chứng từ bị huỷ trong 7 ngày (hoá đơn bán / mua, phiếu thu chi, bút toán nhập tay, phiếu kho) ≥ 5 **và** > 2 × trung bình mỗi tuần của 8 tuần trước |
| `ct.ghi_lui` | Chứng từ tạo trong 7 ngày (đã duyệt; xét theo ngày TẠO bản nháp — v16 không có cột thời điểm duyệt có chỉ mục), có ngày hạch toán lùi quá 10 ngày so với ngày tạo |
| `ct.but_toan_tay_lon` | Bút toán nhập tay (không phải bút toán do chứng từ / tác vụ khác sinh) đã duyệt trong 7 ngày, tổng nợ ≥ 100 triệu |
| `gia.ban_lech` | Dòng hoá đơn bán 7 ngày có đơn giá (theo đơn vị kho, **tiền công ty** — hoá đơn ngoại tệ đã quy đổi) thấp hơn trung vị 90 ngày trước của cùng mã × kênh quá 15% (cần ≥ 5 dòng nền; bỏ giá 0, trả hàng) |
| `gia.chiet_khau_cao` | Dòng hoá đơn bán 7 ngày có chiết khấu dòng > 15% (giá trị các dòng tính bằng tiền công ty) |
| `gia.mua_tang` | Giá mua bình quân 30 ngày của một mã tăng > 10% so 90 ngày trước đó (chỉ mã mua ≥ 20 triệu trong 30 ngày) |
| `kpi.lech_chuan` | Một trong 70 chỉ số đầu màn lệch khỏi trung vị 28 ngày quá 3 lần độ lệch trung vị (MAD), đủ lớn để không phải nhiễu; cần ≥ 14 ngày ảnh chụp (lời nêu số ngày có số thật sự làm nền). Một tín hiệu / chỉ số, nằm ở **mảng của chỉ số đó** (ẩn theo mảng đó). Bỏ chỉ số cộng dồn trong kỳ và tỷ lệ tính trên kỳ tới hôm nay (đổi kỳ là đổi nền). Ngày màn nguồn của chỉ số lỗi (hoặc lịch sử tụt dưới 14 ngày) → tín hiệu đang mở **giữ nguyên**, không đóng rồi mở lại; trừ chỉ số vừa đổi cách tính (năm chỉ số phải thu, `registry.KPI_DOI_CACH`): tín hiệu cũ đóng |

Nhóm Kiểm soát chỉ gọi mô hình khi có tín hiệu và không nhận nhận định tự do (như nhóm Hệ thống). Lịch sử chỉ số
không bao giờ gửi mô hình (có số của mọi mảng). Gói số chỉ có số đếm, số tiền, ngày, mã chứng từ, mã + tên hàng, tên
khách / NCC (che bằng mã giả); không người lập / người sửa, không diễn giải bút toán. Phân loại 70 chỉ số (cộng dồn /
tỷ lệ theo kỳ / ảnh chụp) và điều kiện SQL từng khối: `docs/ai-rules-audit.md` mục "Kiểm soát (P2)".

**Bản tin tuần / tháng (P2).** Thứ Hai 06:00 (cron `0 6 * * 1`, `bc.ai.jobs.weekly`) viết bản tin của tuần trọn trước
(thứ Hai → Chủ nhật); ngày 2 lúc 07:00 (`0 7 2 * *`, `bc.ai.jobs.monthly`) bản tin của tháng trước; quản trị bấm được ở
`#/ai`. Hàng đợi `long`, khoá riêng từng loại (bản tin không chặn lượt ngày và ngược lại; bản tin tuần còn chạy lúc 07:00
ngày 2 không chặn bản tin tháng); chạy lại trong cùng tuần / tháng thì ghi đè cùng bản tin. Đầu vào do Python tính sẵn từ ảnh chụp chỉ số hằng ngày: giá trị cuối kỳ, so kỳ trước, so 4 tuần / 3
tháng trước, cùng kỳ năm trước (tháng), thấp nhất / cao nhất 8 tuần / 12 tháng; chỉ số cộng dồn trong kỳ chỉ có giá trị
(không phép so). Kèm tiêu đề các việc của kỳ (mới mở, đã đóng, còn tồn ≥ 7 / 30 ngày; che tên NGẶT — cả tên khách / NCC
một từ ngắn như "Hùng", vì tiêu đề đã lưu mang tên thật) và số ngày đã kéo dài của từng việc ở dạng trích được — không
gửi thân lời, ghi chú, chứng từ. Thời hạn trong bản tin chỉ qua chỗ giữ số ngày đó; "45 ngày", "chín mươi ngày", "trong
7 ngày" viết tay làm hỏng mục. Claude (model deep) viết ba phần "Điều đáng chú ý", "Việc tồn chưa xử lý", "Ưu tiên tuần / tháng tới" (≤ 5
mục mỗi phần), số chỉ qua chỗ giữ và qua đúng bộ soát của lượt ngày; mục hỏng bị bỏ. AI tắt / hỏng / mọi mục bị loại →
**bản tin theo quy tắc**: tối đa 5 chỉ số đổi nhiều nhất (≥ 10%; chỉ số là tỷ lệ thì ≥ 2 điểm phần trăm — 1,0% → 1,1%
không phải "+10%"), 5 việc tồn lâu nhất, 3 việc đỏ đang mở. Bản tin hiện
dưới bản tin ngày ở `#/tro-ly` (tuần ≤ 14 ngày, tháng ≤ 45 ngày), badge "AI" / "Quy tắc". Mục AI mang mọi mảng mô hình
đã thấy: người xem bị ẩn một trong các mảng đó thì không thấy mục đó (bản tin hết mục thì vắng; tiêu đề AI đổi thành
tiêu đề trung tính); mục theo quy tắc chỉ mang mảng của chính nó.

**Thêm một quy tắc.** Viết một hàm trong `bc/ai/rules/<nhóm>.py`; không cần khai báo ở đâu khác (màn `#/ai` tự có
dòng mới; file quy tắc mới thì thêm tên module vào `_MODULES` của `bc/ai/registry.py`). Số phải có sẵn trong payload của một màn; đọc code method đó để lấy đúng tên khoá và đơn vị, rồi ghi vào
`docs/ai-rules-audit.md`.

```python
from bc.ai.registry import ph, resolve, rule

SRC = "cong-no.receivables"

@rule("cn.qua_han_ty_le", section="cong-no", sources=[SRC], vang=20, do=35, unit="%", label="Tỷ lệ nợ quá hạn")
def qua_han_ty_le(pack, cfg):
	p = f"{SRC}.kpis.overdue_pct"
	muc = cfg.muc(resolve(pack, p))          # None | "vang" | "do" theo ngưỡng (đã tính ghi đè của quản trị)
	if not muc:
		return []
	return [cfg.signal(muc, f"Nợ quá hạn chiếm {ph(p, 'pct')} phải thu", paths=[p])]
```

Khối nguồn trong `sources` bị lỗi hoặc `available: False` → quy tắc được ghi là "không chạy được" và tín hiệu cũ giữ
nguyên. Số quy tắc tự tính (không có sẵn trên payload) đưa qua `tinh={"ten": giá_trị}` và viết `{{@ten|kiểu}}` trong
lời — không gõ số vào chuỗi. Mỗi quy tắc cần ca dương, ca âm, ca đúng ngưỡng trong `test_ai_rules_*.py`.

**Deploy lần đầu.**

```bash
cd ~/frappe-bench
 bench --site a.rongvanghoanggia.com set-config bc_ai_anthropic_key 'KHOÁ'   # dấu cách đầu dòng: không vào history
cd apps/bc && git pull && cd ../..
bench --site a.rongvanghoanggia.com migrate && bench build --app bc && bench restart
bench --site a.rongvanghoanggia.com execute bc.ai.pipeline.run_daily          # chạy thử ngay, chưa gọi Claude
```

Thứ tự nên làm: (1) deploy, để AI **tắt**, xem 3 sáng liên tiếp — tín hiệu phải khớp số trên màn gốc, chỉnh ngưỡng
ở `#/ai`; (2) tạo API key ở Console (không gắn thẻ, không tự nạp), `set-config`, vào `#/ai` bấm "Thử kết nối", kiểm
lại bảng giá `ai_prices` theo bảng giá hiện hành; (3) bật `ai_enabled`. Sau một tuần xem cột "Bị loại" ở `#/ai`: mục
tiêu dưới 10% lời AI bị loại.

**Deploy P2.** `migrate` tạo DocType `BC AI Brief`, thêm lựa chọn `thang` cho `BC AI Run.run_type` và hai cron bản tin;
không đổi gì trên site cho tới khi quản trị bật (phản biện tắt vì `ai_openai_model` trống; nhóm Kiểm soát và bản tin
theo quy tắc chạy ngay không cần khoá). `kpi.lech_chuan` cần 14 sáng có ảnh chụp mới bắt đầu so; bản tin tháng cần vài
tháng ảnh chụp mới có đủ phép so (thiếu thì phép so vắng mặt, không thành 0). Bật phản biện:

```bash
 bench --site a.rongvanghoanggia.com set-config bc_ai_openai_key 'KHOÁ'      # dấu cách đầu dòng: không vào history
bench --site a.rongvanghoanggia.com migrate && bench build --app bc && bench restart
```

rồi tạo key ở platform.openai.com (project riêng, không gắn thẻ, không auto recharge, đặt giới hạn chi của project),
khai giá model vào `ai_prices`, đặt `ai_openai_model` ở `/app/bc-settings`, vào `#/ai` bấm "Thử kết nối" OpenAI. Tên
model OpenAI không điền sẵn: chọn model hiện hành trên trang models của OpenAI lúc bật.

Khác đặc tả (đã cân nhắc, ghi ở đầu các module): ép đầu ra bằng structured outputs thay cho tool bắt buộc (các
model Claude 5.5 từ chối `tool_choice` ép buộc); `max_tokens` 16.000 vì model luôn suy nghĩ trước khi trả lời; có thêm
trạng thái lỗi "bị từ chối"; giá hai model được điền sẵn khi migrate; nhận định tự do của AI tự đóng khi lượt sau
không nêu lại; che tên cả khi nằm giữa câu (đặc tả chỉ thay chuỗi bằng đúng một tên); cảnh báo trả cước xe nhà tính
cả tháng trước để không tự đóng vào ngày 1 (chỉ theo dõi tháng này và tháng trước — chuyến cũ hơn thì thẻ tự đóng,
phải xem màn Vận chuyển theo tháng); đề bài kèm bảng kiểu của các con số. Kiểm nhanh sau deploy:
`grep -rn "sk-" apps/bc/bc` phải rỗng. **Chưa kiểm trên site thật**: chưa có lượt gọi Claude thật nào (bộ thử dùng mô hình giả, không ra
mạng) và chưa chạy trên bench thật.

Khác đặc tả ở P2 (đã cân nhắc, ghi ở đầu các module): phản biện chạy ngay sau từng nhóm (không phải một bước cuối) và
chấm mọi lời AI vừa lưu của nhóm (cả nhận định tự do), một lượt gọi / nhóm; lời có số ngoài đề bài người viết không gửi
phản biện, và (đặt ở bước 6 của lượt ngày) bị loại luôn; nhóm Kiểm soát không nhận nhận định tự do; `kpi.lech_chuan`
bỏ cả tỷ lệ tính trên kỳ tới hôm nay (không chỉ số cộng dồn); bộ lọc "bút toán nhập tay" áp cho bút toán ở cả ba khối
chứng từ (huỷ chứng từ gốc kéo theo huỷ bút toán hệ thống không bị đếm hai lần); giá bán so theo đơn vị kho, giá mua
theo tiền công ty; Retry-After của OpenAI từ 60 giây trở lên → chờ mặc định 5 / 20 giây; bản tin có bản theo quy tắc
khi AI tắt; khoá bản tin là "loại:ngày sau kỳ" (một bản / tuần / tháng); người xem bị ẩn mảng thấy tiêu đề bản tin
trung tính. **Giới hạn đã biết của P2**: một số chi tiết API OpenAI chưa đối chiếu được trên tài liệu (mẫu đầy đủ của
thân lỗi, `usage` khi lượt hỏng, thử lại 502 / 504, header `retry-after-ms`) — làm theo dạng thường gặp, ghi ở đầu
`bc/ai/llm/openai.py`; `ct.huy_nhieu` lọc theo `modified` không có chỉ mục trên v16 → mỗi bảng quét một lượt lúc 5:30;
nút bản tin ở `#/ai` không tự làm mới (tải lại trang để thấy bản mới); chưa có lượt gọi OpenAI thật nào.

### Hỏi đáp (P3, `#/hoi-dap`)

Người vào được mảng Trợ lý AI gõ câu hỏi bằng lời ("Phải thu quá hạn tháng này bao nhiêu, khách nào nợ nhiều nhất?");
máy chủ cho Claude tra **đúng các khối số của màn báo cáo**, Claude viết câu trả lời có số, máy chủ đối chiếu từng con
số với kết quả vừa tra rồi trả về màn hình. Vào từ nút "Hỏi trợ lý" trên `#/tro-ly` (chỉ hiện khi hỏi đáp đang bật và
có khoá Claude); không có mục menu. Ẩn mảng Trợ lý AI với ai thì người đó mất luôn hỏi đáp (API 403, route chuyển về
như màn ẩn).

**Luồng.** `bc.api.ai.ask(question, history)` (POST, `_guard("tro-ly")`) kiểm bật / khoá / giới hạn / trần chi, tạo
một dòng `BC AI Run` loại `hoi-dap` (đếm lượt ngay), xếp job `bc.ai.qa.run` (hàng `default`, timeout 300) và trả
`{id, status: "cho"}`. Khoá "đang hỏi" của người hỏi lấy **nguyên tử** (Redis `SET NX EX`) trước khi đếm; đếm giới hạn
+ ghi dòng Run nằm trong khoá MariaDB `GET_LOCK` theo CSDL của site — yêu cầu song song (nhiều tab, nhiều worker) không
lọt qua giới hạn. Tham số job chỉ có `qid` + `user`; câu hỏi + lịch sử nằm trong cache (hạn 330 giây), job đọc xong xoá
ngay. Job chạy **dưới chính người hỏi**: dựng đề bài (vai trò, luật trả lời, bối cảnh công ty đã
che tên, ngày hôm nay, năm tài chính — không số liệu kinh doanh), rồi vòng tool use ≤ 7 lượt gọi Claude, ≤ 6 bước tra;
hết lượt tra thì lượt cuối buộc trả lời bằng số đã có (`tool_choice: none`). Hạn 150 giây tính **từ lúc hỏi** (gồm
thời gian chờ trong hàng đợi). Lượt gọi của hỏi đáp **không thử lại** (429 / 5xx / quá giờ → báo bận ngay để người hỏi
hỏi lại): nhờ vậy mỗi lượt được chờ đọc tới 60 giây, và chỉ bắt đầu khi (10 giây nối + chờ đọc) vẫn xong trước hạn;
công cụ xin sau hạn không chạy. Màn hình hỏi `get_answer(id)` mỗi 2
giây, tối đa 180 giây (hạn máy chủ + 30 giây, để luôn lấy được kết quả cuối). Câu trả lời nằm trong cache 30 phút dưới khoá gắn với người hỏi — người khác (kể cả quản trị) không
lấy được.

**Hai tầng công cụ.**

- `xem_mang(mang, ten, tham_so)` — mọi người: 25 khối của `bc.ai.collect.CALLS` (bỏ khối vận chuyển tháng trước) trên
  17 mảng; tham số theo bảng cố định (`limit` 1–20, `year` / `month`, `group` = `all` | `tet` | `traditional`,
  `from_date` + `to_date` đi cùng nhau ≤ 731 ngày, `thang`) — lạ, sai kiểu, ngoài khoảng → lỗi cho mô hình, không gọi;
  method vẫn từ chối tham số (`frappe.throw`) → lỗi "tham số không hợp lệ" cho mô hình, không Error Log; **không bao giờ** `refresh` (đọc cache như màn). Gọi thẳng
  method `bc.api.*` dưới phiên người hỏi: mảng đang ẩn với họ bị chặn hai lớp (trước khi gọi và `_guard` của method),
  và không có trong mô tả công cụ gửi mô hình. Kết quả: danh sách cắt 30 phần tử (khoá `_cat` ghi số bị cắt),
  ≤ 40.000 ký tự JSON, che tên khách / NCC, rồi mới gửi.
- `get_schema(doctype)` + `run_select(sql)` — chỉ System Manager, và chỉ khi `site_config.json` có tài khoản MariaDB
  chỉ đọc **và** tài khoản đó thật sự chỉ đọc (máy chủ nối thử, chạy `SHOW GRANTS`: chỉ `USAGE` / `SELECT` / `SHOW VIEW`
  trên đúng CSDL của site; thấy quyền khác, `*.*`, CSDL khác, `WITH GRANT OPTION`, vai trò → không dùng). Ba lớp chặn:
  tài khoản chỉ đọc; phiên `SET SESSION TRANSACTION READ ONLY` + `max_statement_time` 10 giây; bộ soát
  `bc/ai/sqlguard.py` (hàm thuần): một câu `SELECT` / `WITH` ≤ 4.000 ký tự, không chú thích, không biến, không từ khoá
  ghi / khoá / hàm ngủ, ngoặc phải cân, không CSDL hệ thống, không bảng nhạy cảm (phiên, khoá, OAuth, Error Log, Singles,
  bảng lương, bảng con của Employee…) và **không bảng chép lại dữ liệu của bảng khác** (`tabVersion`, `tabDeleted
  Document`, Comment / Communication, các log, Prepared Report, Submission Queue, Data Import, Webhook*, Bank Account),
  `tabEmployee` / `tabUser` chỉ cột được phép và không `*` (từ đứng ngay sau hai bảng đó luôn coi là bí danh, kể cả
  `END` / `FULL`… — CTE cùng tên không mở được cột cấm). Trên danh sách tên còn một **lớp theo cấu trúc**: mọi bảng
  `tab…` trong câu phải là bảng của một DocType có trên site, và DocType đó không thuộc phân hệ hệ thống / thư / tích
  hợp / địa chỉ liên hệ / nhân sự (Core, Desk, Email, Integrations, Website, Automation, Custom, Printing, Social,
  Workflow, Portal, Telephony, Contacts, HR, Payroll, app `ns`, MISA Integration) — bảng mới của các phân hệ đó bị
  chặn mà không cần kể tên; `get_schema` theo cùng luật. Tên trong dấu `` ` `` có ký tự `#` bị chặn (`` `#mysql50#…` `` là
  cách MariaDB mở một bảng dưới tên khác, né mọi luật theo tên). Câu bị chặn → lý do ngắn cho mô
  hình, mô hình viết lại câu khác. Chạy dạng `SET STATEMENT max_statement_time=10 FOR SELECT * FROM (<câu>) AS _t LIMIT
  …`: ≤ 200 dòng, ≤ 40.000 ký tự. Ô chữ được che tên khách / chuỗi siêu thị / NCC và tên người (không phân biệt hoa thường
  — `UPPER(tên)` cũng che) **rồi mới** cắt 200 ký tự (cắt trước thì tên nằm ở chỗ cắt lọt một nửa); cột người
  (`owner`, `modified_by`, tên cột có `user`, `employee_name`, `full_name`) thành `NV#01…`, đổi lại khi hiển thị.

**Đối chiếu số.** Sau khi có câu trả lời (còn mã giả), máy chủ tách mọi con số kèm đơn vị (tỷ, triệu, nghìn, %, đ, và
dạng viết tắt / dính liền "47tr", "999k", "2tỷ5" = 2,5 tỷ; khoảng "1–30 triệu", "từ 9 đến 30 triệu" — đầu dưới dùng chung
đơn vị đầu trên),
đổi mỗi số thành khoảng theo độ chính xác nó được viết ("1,6 tỷ" → [1,55; 1,65) tỷ, "35,2%" → [35,15; 35,25) và dạng tỷ
số 0,3515–0,3525, "1.250.000 đ" → đúng 1.250.000) và tìm trong **mọi kết quả tra cứu của chính lượt hỏi đó** (bản mô
hình đã thấy) một giá trị rơi vào khoảng. Số "%" chỉ so với lá tỷ lệ (khoá có `pct` / `ty_le` / `rate` / `growth`…,
hoặc dòng có `don_vi` = "%") và thang tỷ số 0–1 — không với số đếm / số ngày. Ngày ("5/11", "5/11/2026") so với ngày có
trong kết quả (chuỗi ISO) và ngày của đề bài hệ thống (hôm nay, năm tài chính). Không tìm thấy → "chưa kiểm": màn gạch
chấm dưới số đó và ghi một dòng nhắc kiểm ở màn gốc. Không tính: năm `20xx`, tháng / năm, giờ, mã (`KH#0007`, mã chứng
từ), số thứ tự đầu dòng; số dính chữ không đọc được ("10A1") luôn "chưa kiểm". Bước
này không sửa, không xoá chữ nào của mô hình. **Giới hạn**: số viết bằng chữ ("hai tỷ") không được tách; so theo trị
tuyệt đối ("giảm 12,3%" khớp số −12,34); một số tự tính tình cờ rơi vào khoảng của một giá trị bất kỳ trong kết quả
(nhất là số nhỏ, tỷ số nhỏ) vẫn được tính là đã kiểm — "đã kiểm" nghĩa là "có số như vậy trong dữ liệu đã tra", không
phải "đúng nghĩa".

**Riêng tư.** Gửi Claude chỉ có: đề bài hệ thống, câu hỏi + tối đa 3 lượt hỏi đáp trước (trình duyệt giữ, ≤ 4.000 ký
tự, máy chủ không lưu), kết quả công cụ đã cắt, đã che. Câu hỏi, lịch sử, bối cảnh công ty, ô chữ của kết quả SQL được
che **ngặt**, che xong mới cắt: mọi tên khách / chuỗi siêu thị / NCC đã biết và tên người đã biết (tài khoản, nhân viên).
Hỏi về một chuỗi thì mã trong câu hỏi, trong gói số Phải thu và trong kết quả SQL là một, nên trợ lý nối được. Tên so theo
từ, không so theo ký tự: gõ thường, VIẾT HOA, thiếu dấu, khác dấu câu, chỗ đặt dấu thanh đều nhận ra; tên một từ ngắn
(< 6 ký tự) chỉ nhận khi viết đúng như lưu hoặc VIẾT HOA. Một chỗ khớp nhiều tên thì tên nhận được **nhiều chữ nhất**
thắng ("NPP A - Tỉnh B" không thành câu hỏi về "NPP A"); khách đang dùng xét trước, khách của hệ thống cũ chỉ lấp chỗ còn
trống. Dấu phẩy, ngoặc, xuống dòng ngăn hai tên. Tên tỉnh, kênh, chữ thường chỉ giống tên khi bỏ dấu ("có thể", "chỉ còn"),
chữ thường trùng tên khách cũ ("ba năm", "thành công") để nguyên. Chỉ mã đã thật sự gửi trong câu hỏi đó được đổi lại
thành tên. Không lưu câu hỏi, câu trả lời, đề bài, kết quả tra cứu vào CSDL: `BC AI Run` chỉ ghi model, token, chi phí, số
bước tra, số con số đã kiểm / chưa kiểm, số lượt gọi, trạng thái và một lời báo ngắn cố định. Error Log của phần này chỉ có
tên loại lỗi + dòng code; câu hỏi và lịch sử bị bỏ khỏi tham số
của yêu cầu ngay khi nhận, vì Frappe chép cả tham số vào Error Log. Khoá Claude chỉ `bc/ai/llm/` đọc;
mật khẩu tài khoản chỉ đọc chỉ `bc/ai/sqlro.py` đọc (luật tĩnh kiểm cả cây `bc/`). Công cụ chỉ đọc, không công cụ nào
gửi dữ liệu ra ngoài. **Lưu ý cho quản trị**: `run_select` gửi kết quả truy vấn cho Claude — tên khách / chuỗi siêu
thị / NCC / người đã che, còn nội dung khác của ô (địa chỉ, ghi chú, diễn giải) thì không; không muốn gửi thì đừng khai
tài khoản chỉ đọc.

**Giới hạn và chi phí.** `ai_qa_per_day` câu / người / ngày (mặc định 20; đếm dòng `BC AI Run` `hoi-dap` của người đó
trong ngày, cả câu lỗi; câu bị từ chối lúc hỏi không tính); 200 câu / ngày toàn site; mỗi người một câu tại một thời
điểm; câu hỏi ≤ 500 ký tự; ≤ 6 bước tra, ≤ 7 lượt gọi, `max_tokens` 6.000 mỗi lượt (gồm phần suy nghĩ), cả câu ≤ 150 giây (thời gian chờ
tính từ lúc hỏi; chờ đọc mỗi lượt gọi tối đa 60 giây, thu theo thời gian còn lại; không thử lại). Chi phí tính vào **cùng trần chi theo kỳ của Claude** (`ai_cap_claude_usd`;
chạm trần → từ chối), ghi theo token thực tế sau mỗi lượt gọi (đọc cache × 0,1, ghi cache × 1,25 giá token vào —
`cache_control` cấp trên cho phần lặp lại giữa các lượt của một câu). Lượt gọi hỏi đáp **không** tính vào 30 lượt / ngày
của lượt sáng; có giới hạn riêng 300 lượt gọi / ngày (câu đang chạy giữ chỗ 7 lượt). Mọi lỗi (tắt, thiếu khoá, hết
credit, vượt trần, quá giờ, mô hình từ chối, trả lời bị cắt) thành một trạng thái có lời báo ngắn cho người hỏi và một
dòng `BC AI Run`; không lỗi nào đụng tới lượt chạy sáng.

**Cấu hình** (BC Settings, mục "Trợ lý AI — hỏi đáp", permlevel 1):

| Field | Ý nghĩa | Mặc định |
|---|---|---|
| `ai_qa_enabled` | Bật hỏi đáp (cần khoá Claude) | tắt |
| `ai_qa_per_day` | Số câu / người / ngày (trống, 0 → 20) | 20 |
| `ai_qa_model` | Model Claude cho hỏi đáp; trống = `ai_claude_model` | trống |

Tài khoản chỉ đọc (chỉ khi muốn quản trị hỏi được bằng SQL) — tạo trên MariaDB của site, host phải khớp cách Frappe nối
(`localhost` khi nối qua socket; nối qua `db_host` khác thì dùng đúng host / IP đó), quyền **chỉ** `SELECT` trên đúng CSDL
của site (tên CSDL = `db_name` trong `site_config.json`):

```sql
CREATE USER 'bc_ai_ro'@'localhost' IDENTIFIED BY '<mật khẩu dài, ngẫu nhiên>';
GRANT SELECT ON `<db_name của site>`.* TO 'bc_ai_ro'@'localhost';
SHOW GRANTS FOR 'bc_ai_ro'@'localhost';   -- chỉ được thấy USAGE + SELECT ON `<db_name>`.*
```

```bash
 bench --site a.rongvanghoanggia.com set-config bc_ai_ro_user bc_ai_ro            # dấu cách đầu dòng: không vào history
 bench --site a.rongvanghoanggia.com set-config bc_ai_ro_password '<mật khẩu>'
```

Kiểm: `bench --site a.rongvanghoanggia.com execute bc.ai.qa.status` (chạy dưới Administrator) phải trả `"sql": true`;
`false` nghĩa là tài khoản chưa dùng được (chưa khai, nối không được, hoặc có quyền ngoài `SELECT`) — khi đó quản trị
vẫn hỏi được bằng `xem_mang`, chỉ không có SQL.

**Deploy P3.** `migrate` thêm ba field trên (điền `ai_qa_per_day` = 20, `ai_qa_enabled` để tắt) — không đổi gì trên site
cho tới khi quản trị bật; `bench build --app bc && bench restart` (dấu build lúc giao P3 là `bc-p9-r1`; bản hiện tại
`bc-p13-r1` — gõ `BC.build` trong Console phải ra đúng chuỗi của bản đang chạy). Bật: đặt `ai_qa_model` nếu muốn model khác lượt ngày, khai giá model đó ở `ai_prices`, tick
`ai_qa_enabled`; người xem thấy nút "Hỏi trợ lý" ở `#/tro-ly`. Worker hàng `default` phải đang chạy (`bench doctor`).

**Khác `docs/SPEC_bc_ai_p3.md`** (đã cân nhắc): `get_qa.enabled` chỉ đúng khi bật **và** có khoá Claude dùng được;
`get_qa.sql` nối thử và kiểm `SHOW GRANTS` thật (không chỉ xem đã khai); bộ soát SQL chặt hơn đặc tả (thêm mọi bảng `__…`,
bảng chép lại dữ liệu (Version, Deleted Document, Comment, Communication, log, Webhook, Bank Account…), số dính chữ
"1e0union",
mọi bảng `tabEmployee …`, bảng email / webhook / tích hợp / thưởng / thuế lương, từ khoá `TABLE` `SHOW` `PROCEDURE`
`OUTFILE` …; quyền đọc chỉ được trên CSDL của site); câu có `ORDER BY` mà không `LIMIT` được thêm `LIMIT` bên trong
(MariaDB bỏ `ORDER BY` của bảng dẫn xuất không `LIMIT`); "bước tra" đếm theo từng khối `tool_use` (một lượt xin 4 khối
là 4 bước; khối vượt trần nhận lỗi "đã hết lượt tra"); che cả tên người trong câu hỏi / lịch sử / bối cảnh / ô SQL (đặc
tả chỉ nói cột người); `steps` mang cờ `ok`, bước bị chặn trước khi chạy (tham số sai, mảng ẩn, DocType cấm) không liệt
kê, câu SQL bị soát chặn vẫn liệt kê cho quản trị; câu chờ quá 330 giây báo lỗi; quá đông yêu cầu cùng lúc (khoá đếm
không lấy được trong 5 giây) → "đang nhận nhiều câu hỏi cùng lúc"; job đã xếp mà quản trị tắt hỏi đáp trước
khi chạy → không gọi mô hình (Run `tat`); trả lời bị cắt vì `max_tokens` → báo lỗi, không trả nửa câu; lỗi lạ của lượt
gọi mô hình chỉ ghi tên loại + dòng code (không lời của lỗi — có thể chép câu hỏi).

**Giới hạn đã biết của P3.** Model Claude 5.5 luôn suy nghĩ trước khi trả lời và phần suy nghĩ tính vào `max_tokens`
(6.000 mỗi lượt) — câu hỏi rất rộng vẫn có thể bị cắt ("Câu trả lời bị cắt giữa chừng — thử hỏi hẹp hơn"); nếu gặp
thường xuyên thì nâng `MAX_TOKENS` trong `bc/ai/qa.py`. Giá đọc cache tính 0,1× (Sonnet / Opus 5.5 thật là 0,05×) — chi phí ghi
hơi cao hơn thực, an toàn cho trần. Vì tên khách và tên chuỗi siêu thị đã thành mã, SQL của quản trị không lọc thẳng
theo một khách hay một chuỗi được (mô hình được dặn gộp theo cột rồi đọc dòng mang mã đó; hỏi theo nhóm, kênh, tỉnh thì
như thường). Chuỗi chưa khách nào, bảng kê nào dùng thì chưa là tên đã biết: tên đó còn nguyên chữ trong danh sách lựa
chọn mà `get_schema` trả về và ở các bảng khác của ketoan có cột chuỗi. Chữ tự do trong payload màn báo cáo (ghi chú,
diễn giải) chỉ che tên khách / chuỗi siêu thị / NCC từ 2 từ hoặc 6 ký tự (như lượt ngày) — tên một từ ngắn nằm giữa câu
trong ô đó có thể lọt. Tên gọi tắt ("Tân Phát"), tên một từ ngắn gõ chữ thường, tên dính liền chữ khác
(`CONCAT(x, tên)` không dấu cách) không nhận ra được — khách, chuỗi siêu thị hay NCC đều vậy. Tên hai từ mở
đầu bằng từ xưng hô ("Cô …", "Chị …") mà cả câu gõ không dấu thì chỉ nhận khi viết hoa hoặc đứng sau "của / cho / với".
Khách chỉ có ở hệ thống cũ mà tên gõ thường thành chữ hay dùng ("chị cần", "cửa hàng lớn") thì để nguyên. Câu hỏi + lịch sử
nằm tạm trong cache Redis (không trong tham số job) từ lúc hỏi tới lúc job bắt đầu, tối đa 330 giây. Khối "Thời gian thực"
chưa tra được. **Chưa kiểm trên site thật**: chưa có lượt gọi Claude thật nào với công cụ (bộ thử dựng request thật nhưng mô
hình giả), chưa chạy tài khoản chỉ đọc trên MariaDB của bench thật.

## Kiểm thử

Bộ thử chạy SQL thật trên MariaDB với schema sinh từ DocType JSON của ERPNext v16 + các app (không cần
bench): sản xuất 54 (gồm kiểm kê đưa về 0 rồi nhập lại), kênh 9, công nợ 93 và từng khách / từng nhà cung cấp 234 (code ketoan thật
cho MT) + giao diện 3.773 (+ 822 lượt site không có bảng kê chuỗi), ATTP 15 (so vi sai với `tong_quan`
/ `so_lieu` của sx thật), ngày Tết 6 + 58 (bảng ngày Tết mặc định 2023–2045 và bảng các năm trước đó dùng cho số cũ: liền một dãy, khớp âm lịch
Việt Nam từng năm) + 41 (`seed_settings()` chỉ nối năm còn thiếu, giữ dòng đã có; bảng khớp phép tính thiên văn độc lập), patch 23,
vận chuyển 65 (lịch xe gọi code vanchuyen thật), nhân sự 58
(so vi sai với cảnh báo của ns thật), ẩn / hiện mảng 41 + 36 giao diện (vai quản trị + người xem), **Kho**: tồn kho
121, hạn dùng 88, kiểm kê 73, nhập TP 152, nền dùng chung 39 + giao diện 4 màn trên sổ kho gộp 115 / 70 (+ 72 / 66 / 52
lượt cache, chỉ còn lô thu hồi, sổ rỗng) / 126 / 119 (+ 123 lượt có mốc tính nợ vào hộp) và Thời gian thực trên sổ kho 16; **Báo cáo sản xuất** 163
(so vi sai với lịch Ghi hộp và bảng đối chiếu kho của sx thật, với màn Nhập TP) + giao diện 798 (+ 12 lượt site không cài sx, + 20 lượt có mốc); **Kinh doanh › Theo ngày** 107
(số tính tay + so vi sai với `get_daily_sales` của pkd thật trên 180 kịch bản ngẫu nhiên × 6 bộ lọc kênh) + giao diện 1049 (hai vai × desktop / điện thoại: mọi số trên màn = API, lịch tháng từng ô; thêm điện thoại 360 / 375 px, đồng hồ trình duyệt lệch tháng, tab mở qua sang tháng mới, lịch đứng yên khi bấm ◀ ● ▶, payload biên của lịch, tháng 1/2000);
giao diện Playwright chung 172 (desktop + điện thoại), khung chung của mọi màn (chỗ cuộn, lựa chọn còn nguyên khi Quay lại, câu báo lỗi) 556 (+ 98 lượt nhớ lựa chọn trên tám bộ dữ liệu khác), cổng trên iPhone cũ 41 + giao diện 42, tab mở trước deploy 22 (hai kiểu tab cũ); **Hoạt động nhân viên** 164 (API trên bảng thật v16: trạng thái ở biên giờ, mọi nguồn, chính sách tên chứng từ, Tuỳ chỉnh biểu mẫu, đăng nhập thay, riêng tư, hiệu năng) + giao diện 299 (hai vai × desktop / điện thoại, không ra mạng: mọi số = API, đổi ngày, tự làm mới bằng đồng hồ giả, lỗi / chậm / phản hồi cũ, gói gửi sơ đồ 3D, ẩn mảng);
**Dòng tiền, Báo cáo tài chính** (sổ cái bịa): máy chủ 258 + 110 (số tính tay, và sổ cái ngẫu nhiên so với một bản tính lại từng dòng viết riêng) + giao diện 3.371 (hai vai × desktop / điện thoại, 320–1920 px, cỡ chữ 16 / 20 / 24 px: mọi số trên màn = API) và 881 / 257 / 221 lượt sổ có chứng từ lệch, công ty mới, sổ trống;
**Lịch sử bán hàng** (số bịa, không bao giờ dùng file thật): bộ đọc file cũ + khớp tên 628, quyền ba bảng 41, nạp số cũ 526 (giao dịch thật, lỗi giữa chừng, hai lượt cùng lúc), lõi đọc số 243 (so với phép đếm từng ngày viết riêng), API 250, số cũ trong báo cáo khác 507 (khi tắt = y bản trước khi có tính năng), che tên với Trợ lý AI 152, bộ giả tự soát 168 + giao diện tab 1.627, trang nạp 340, năm báo cáo và thẻ Phòng Chủ tịch có số cũ 2.300 (hai vai × desktop / điện thoại). **Trợ lý AI** (mô hình giả, không bộ nào ra mạng): dựng lời + soát số
928, mã giả khách / chuỗi siêu thị / NCC 91, cửa gọi Claude + trần chi + đề bài 346, lưu trữ + thu số 176, quy tắc 683 (kinh doanh 189,
kho 182, công nợ 134, vận chuyển 116, nhân sự + ATTP 62), bộ dò hệ thống 75, API 174, một lượt chạy trọn vẹn 278, luật
tĩnh 65, giao diện hai màn 268 + 183 (lượt "đã cũ"); P2: nền dùng chung 123, cửa gọi OpenAI 140, phản biện 84, nhóm
Kiểm soát 98, chỉ số lệch chuẩn 81, bản tin tuần / tháng 165, đầu-cuối P2 (Claude + OpenAI giả, ẩn mảng, AI tắt) 58; P3 hỏi đáp: `llm.chat` 120, bộ soát SQL + kết nối chỉ đọc trên MariaDB thật 153, máy hỏi đáp 196, đầu-cuối P3 (request thật, cửa HTTP giả, tài khoản chỉ đọc thật, ẩn mảng, lỗi, giới hạn, tắt) 105, giao diện `#/hoi-dap` 74. Mỗi bản sửa đều đã thử phá (đưa code về bản lỗi → test phải đỏ). Chạy:
`docs/verified/harness/run_all.sh` (xem README trong thư mục đó).

## Cài đặt / deploy

```bash
cd ~/frappe-bench
bench get-app bc https://github.com/mrhuychien/bc
bench --site a.rongvanghoanggia.com install-app bc
# mỗi lần cập nhật:
bench --site a.rongvanghoanggia.com migrate && bench build --app bc && bench restart
```

Dấu build hiện tại **`bc-p13-r1`** (hai màn mới Dòng tiền và Báo cáo tài chính, nhóm Tài chính trên menu — không cần migrate; `bc-p12-r10`: Quay lại, Tiến, Làm mới, F5 thì màn còn nguyên lựa chọn lúc rời đi: trang và cách sắp xếp của từng bảng, ngày đang mở, chữ đang tìm,
tháng của lịch: `lib/nho-chon.js` — không cần migrate; `bc-p12-r9`: cổng chạy đúng trên iPhone cũ, xem mục dưới — không cần migrate;
`bc-p12-r8`: bảng ở màn Vận chuyển vuốt ngang được trên điện thoại, thấy đủ cột trên iPad nằm ngang; công tắc bật / tắt hiện đúng hình,
không còn là ô vuông của stylesheet Frappe; người xem mở mảng đang ẩn rồi đã sang màn khác thì không bị kéo về trang đầu; hộp thoại nhận tiêu điểm bàn phím lúc mở, trả về nút đã
bấm lúc đóng — không cần migrate; `bc-p12-r7`: Tiền trả chưa gắn HĐ ở Phải thu trừ phiếu chi trả lại tiền khách thay vì cộng, cùng số với app Kế toán —
không cần migrate; `bc-p12-r6`: Phải thu tính nợ siêu thị theo số dư sổ cái như mọi khách, ở cả danh sách, trang từng khách và Trợ lý AI;
bảng Siêu thị theo chuỗi đặt số sổ cái cạnh số trên bảng kê — không cần migrate; `bc-p12-r5`: mở màn khác thì màn mới bắt đầu từ đầu trang, Quay lại / Tiến / F5 về đúng chỗ đang xem: `lib/cho-cuon.js`; hết phiên,
mất mạng, máy chủ bận, máy chủ chưa cập nhật xong đều báo bằng một câu tiếng Việt kèm nút Tải lại trang hoặc Thử lại: `lib/loi.js`; màn Phải thu có
khối đối chiếu với sổ cái — không cần migrate; `bc-p12-r4`: Lịch sử bán hàng: khách, mã cũ
chưa khớp để “—” ở năm đã sang hệ thống mới, không tính Δ %; cổng số cũ cho app khác lên phiên bản 2: app pkd bản có tab Lịch sử bán hàng cần bc từ bản này, cập nhật bc trước — không cần migrate; `bc-p12-r3`: Tỉnh
thành và hai bảng Ngành hàng, Top khách hàng ở Tổng quan có cùng kỳ, tăng trưởng, cả năm ngoái — không cần migrate; `bc-p12-r2`: số cũ làm kỳ so sánh trong các báo cáo khác, tắt được ở trang nạp; Theo tháng chỉ so trên
các tháng đã trọn; **cần `bench migrate`**: site đã nạp số cũ thì từ lúc đó các báo cáo dùng số cũ; `bc-p12-r1`: màn Lịch sử bán
hàng + trang Nạp số hệ thống cũ — **cần `bench migrate`** để tạo ba bảng số cũ; chưa migrate thì trang nạp báo rõ, màn khác không bị ảnh hưởng; `bc-p11-r2`: màn Kinh doanh › Theo ngày có lại lịch tháng kèm bán ra từng ngày; `bc-p11-r1`: màn này viết lại theo tab Theo ngày của app kd; bản trước `bc-p10-r3`: "đã vào hộp
chưa nhập kho" theo mốc tính nợ vào hộp của sx — D230): sau `bench build` + `restart`, gõ `BC.build` trong
Console của `/bc` phải ra đúng chuỗi này (khác là trình duyệt / CDN còn shell cũ). Trang mở mới luôn lấy trọn bản mới; riêng **tab
đã mở trước deploy** còn giữ view cũ mà gọi API mới: với p10-r3, view r2 của Nhập TP / Báo cáo sản xuất vẫn chạy không lỗi nhưng ghi "Vào hộp từ 28/09 …" /
"30 ngày gần nhất" cạnh số đã tính từ mốc (`from` giữ nghĩa cửa sổ gốc theo hợp đồng) — sau deploy bấm F5 tab đang mở. Với p11-r1, tab mở trước deploy mà CHƯA từng mở Theo ngày, nay
bấm sang, thì nhận view mới chạy trên `lib/` cũ: màn vẫn tải đủ số (view tự gọi `get_daily_report`) nhưng thiếu kiểu trình bày
mới của `shell.css` cho tới khi F5; tab đã mở Theo ngày từ trước thì giữ màn cũ (`get_daily` còn nguyên) tới khi F5. Với p12-r6, danh
sách Phải thu trong tab mở trước deploy đã là số mới, riêng khối Siêu thị theo chuỗi còn ghi Kế toán chưa có bảng kê; bấm vào một siêu thị thì trang
báo cách tính nợ vừa đổi, bảo tải lại trang. Với p12-r10, tab mở trước deploy vẫn mở được mọi màn, riêng trang và cách sắp xếp của bảng thì tới khi F5
mới được nhớ. Với p13-r1, tab mở trước deploy chạy như cũ, tới khi F5 mới thấy hai màn mới trên menu. Các màn Báo cáo sản xuất / Theo ngày không cần `migrate` (chỉ đọc bảng có sẵn); site chưa cài sx
thì màn Báo cáo sản xuất báo "chưa có số liệu".

**Tệp giao diện mang phiên bản trong đường dẫn** (`bc/asset_renderer.py`, cùng cách với cổng `/kd`): trang nạp mọi tệp JS, CSS từ
`/bc-assets/<phiên bản>/…`, phiên bản là băm nội dung của chính các tệp đó. Nhờ vậy cập nhật xong thì máy nào cũng nhận trọn bản mới ngay lần
mở đầu, kể cả iPhone dưới iOS 16.4 (không hiểu import map); giữa hai lần cập nhật thì không phải tải lại tệp nào. Không cần purge CDN.
Thêm tệp mới vào `lib/`, `components/`, `views/` thì chỉ việc `import` bằng đường dẫn tương đối, không khai thêm ở đâu. Frappe giữ danh sách
hook trong Redis: cập nhật mà chỉ `bench build` + `restart`, không `migrate`, thì trang tự bỏ danh sách cũ ở lần mở đầu.

**Máy dùng được:** iPhone từ iOS 13.4 (máy cũ hơn thấy băng đỏ nói cần bản nào); Sơ đồ xưởng 3D cần iOS 15 trở lên, máy cũ hơn thì ô đó báo rõ,
phần còn lại của Thời gian thực vẫn chạy. Biểu đồ ở iOS dưới 14.5 vẽ bằng Chart.js 3.9.1, vì các máy đó không đọc được bản 4 (`lib/chart.js` tự chọn);
trông như nhau. Mã của app vì vậy không dùng thứ các máy đó chưa hiểu (`inset`, `:is()`, `??=`, thuộc tính lớp, `await` ngoài hàm …), và khung flex
nào có `gap` thì có thêm lề thay thế ở cuối `shell.css`: `test_may_cu.py` canh cả hai việc.

Sau khi cài: mở `/app/bc-settings`, kiểm tra nhóm hàng + bảng ngày Tết (đã seed
2023–2045, theo âm lịch Việt Nam), gán role **BC Viewer** cho người xem.

**Ngày Tết tới 2045.** Bảng mặc định (`SEED_TET_DATES` trong `bc/install.py`) đi liền 2023–2045, từng năm đã đối chiếu
với `lib/lunar.js` và với một phép tính thiên văn độc lập (giờ Việt Nam, UTC+7). Mỗi lần `bench migrate`, bc tự thêm vào
BC Settings › Ngày Tết những năm của bảng mà site còn thiếu — site đang dừng ở 2030 nhận 2031–2045 ở lần migrate kế tiếp,
không cần patch; dòng đã có (kể cả dòng quản trị đã tự sửa) giữ nguyên, không ghi đè. BC Settings đang không lưu được (vd
một năm có hai dòng) thì migrate không thêm năm nào, lỗi nằm ở Error Log "bc after_migrate: seed BC Settings". bc không có
ngày Tết dự phòng: thiếu năm thì phần Tết của báo cáo báo "Chưa khai báo ngày Tết …" (khoảng 60 ngày sau Tết cuối của
bảng) — trước đó quản trị thêm năm mới trên Desk hoặc nối dài bảng mặc định (chỉ SỬA giá trị đã seed mới cần patch,
xem Tết 2030 dưới đây).

**Tết 2030.** Bảng seed cũ ghi mùng 1 Tết 2030 là 03/02 (ngày của lịch Trung Quốc); âm lịch Việt Nam là **02/02/2030**.
`bench migrate` chạy patch `bc.patches.v0_3.tet_2030` một lần: đổi dòng 2030 của BC Settings › Ngày Tết sang 02/02 nếu nó
còn đúng giá trị seed cũ 03/02 (ngày quản trị đã tự sửa sang ngày khác giữ nguyên), rồi xoá cache. Site cài mới nhận ngày đúng
ngay lúc cài.

## Chia sẻ cho lãnh đạo (link / QR tự đăng nhập)

Quản trị (System Manager) vào `/bc` → **Quản trị › Chia sẻ lãnh đạo**:

1. **Tạo tài khoản lãnh đạo** (họ tên, SĐT tuỳ chọn) → tài khoản Website User + role
   BC Viewer: chỉ xem `/bc`, không vào được ERPNext. Hoặc cấp quyền xem cho user có sẵn.
2. Hệ thống hiện **QR + link** `https://<site>/bc?k=<token>` (chỉ hiện 1 lần — DB lưu
   hash). Gửi Zalo / cho quét QR.
3. Lãnh đạo quét/bấm → đăng nhập ngay, thiết bị được **nhớ 400 ngày** (cookie httponly
   `bc_key`): phiên Frappe hết hạn thì mở `/bc` sẽ tự đăng nhập lại.
4. **Thu hồi** từng link (mất máy) hoặc **Khoá** tài khoản. Nút "Đăng xuất" trong app
   xoá luôn cookie nhớ đăng nhập trên thiết bị đó.

An toàn: không bao giờ cấp/tự đăng nhập link cho tài khoản System Manager; login bằng
link giới hạn 30 lần/phút/IP; bảng link ở permlevel 1 (BC Viewer không đọc được).
Lưu ý iPhone: mở link bằng Safari (khung xem trong Zalo có kho cookie riêng).

## Ẩn / hiện mảng báo cáo (chỉ quản trị)

System Manager vào `/bc` → **Quản trị › Ẩn / hiện mảng**: mỗi màn báo cáo (Thời gian thực, Tổng quan, …,
Nhân sự & lương, An toàn thực phẩm) có một công tắc, nhóm nhiều màn có nút "Ẩn / Hiện cả nhóm", và nút
"Hiện tất cả". Áp dụng cho mọi người xem (BC Viewer):

- mảng bị ẩn không còn trong menu (nhóm ẩn hết thì mất cả nhóm); mở đường dẫn cũ sẽ về trang đầu (Tổng quan,
  hoặc màn còn mở đầu tiên); ẩn hết thì người xem thấy "chưa có mảng báo cáo nào được mở";
- **máy chủ chặn thật**: mọi method báo cáo gọi `_guard("<mảng>")` ở dòng đầu, trước cache — gọi thẳng API
  của mảng đang ẩn trả 403 "Mảng báo cáo này đang được quản trị ẩn";
- quản trị vẫn mở được mọi mảng (menu có dấu 👁‍🗨 "đang ẩn") để kiểm tra trước khi mở lại;
- người xem đang mở trang thấy thay đổi khi tải lại trang hoặc bấm Làm mới.

Ẩn theo màn, không theo nguồn số liệu: số dùng chung vẫn có thể hiện ở màn khác (vd doanh số hôm nay ở Thời
gian thực). Lưu ở `BC Settings.hidden_sections` (permlevel 1, mỗi dòng một mã màn — sửa được cả trên Desk,
mã sai bị từ chối); mỗi lần đổi ghi vào lịch sử (Version) của BC Settings — biết ai ẩn / mở mảng nào, lúc nào.
**Phải `bench migrate` trước** khi ẩn (chưa migrate thì màn quản trị báo lỗi, người xem vẫn thấy đủ).

## Ẩn sản phẩm khỏi báo cáo (chỉ quản trị)

System Manager: bấm biểu tượng 👁‍🗨 cạnh tên sản phẩm (thẻ SX Hàng Tết, Sản phẩm bán chạy,
bảng Mã hàng Tết) hoặc vào **Quản trị › Ẩn sản phẩm** (tìm mã để ẩn, danh sách đang ẩn,
"Hiện lại"). Mã ẩn không hiện ở các danh sách THEO MÃ; tổng doanh số / kênh / tỉnh /
lịch ngày / lịch SX không đổi. Lưu ở BC Settings.hidden_items (permlevel 1); server chặn
mọi thao tác ẩn của user không phải System Manager.

## Báo cáo thời gian thực + sơ đồ xưởng 3D (`#/thoi-gian-thuc`)

Tab đầu tiên của menu (nhóm **Điều hành**). Đồng hồ + chấm LIVE, tự làm mới 60 giây
(dừng khi tab ẩn); 6 KPI hôm nay có hiệu ứng đếm số; **sơ đồ xưởng 3D** (mã nguồn
RVHG-Xuong-3D, three.js 0.180 MIT, tại `bc/public/bc/xuong3d/`) với bảng số liệu nổi +
vòng sáng trên từng khu; dòng sự kiện trong ngày; biểu đồ theo giờ; top mã SX hôm nay.

- API `bc.api.live.get_snapshot` (cache 30 giây, dùng chung): bán hôm nay so cùng giờ hôm
  qua, luỹ kế tháng so cùng kỳ, SX hôm nay (phiếu sản xuất nhập kho thành phẩm như SX
  Hàng Tết — `production_filter`), tồn kho thành phẩm, Sales Order chờ giao, Purchase Receipt hôm nay, sự kiện.
- 3D chạy trong iframe `/bc_xuong` (www page riêng, cùng quyền BC Viewer/System Manager);
  SPA gửi số liệu bằng postMessage cùng origin → `xuong3d/bridge.js` dùng `window.__RVHG`
  của mô hình để gắn nhãn; KHÔNG sửa lõi 3D (`app.js`, `view-ui.js` giữ nguyên bản gốc).
- Sơ đồ thoáng: KHÔNG vẽ khung số liệu đè lên mô hình, chỉ chấm sáng (cỡ cố định ~26px, đủ
  cho ngón tay) + vòng sáng ở khu đang hoạt động. **Bấm vào khu bất kỳ (sàn, máy hoặc chấm
  sáng) → card của khu đó hiện khối "Số liệu trực tiếp"**. Nút ▦ "Số liệu" trên thanh điều
  khiển bật lại khung số nổi khi cần nhìn tổng thể. Nhúng không còn "khung trong khung":
  bỏ thanh tiêu đề riêng của mô hình (nút tạm dừng thành nút nổi), bỏ thẻ bọc; điện thoại
  tràn sát mép.
- Số liệu theo khu: các phòng sản xuất (SX hôm nay toàn xưởng, top mã), Phòng đóng gói
  chính (SX hôm nay), Kho thành phẩm (tồn thùng/hộp/giá trị, mã tồn nhiều), các kho nguyên
  liệu/vật tư — tự khớp tên khu với kho ERPNext ("Kho đường" ↔ "Kho đường - HGC": giá trị
  tồn, mã giá trị lớn), Kho vật tư (+ nhập NVL hôm nay), Phòng kinh doanh (DS, theo kênh,
  top khách), Kế toán (hoá đơn bán/trả), Giám đốc (luỹ kế tháng), Chủ tịch (luỹ kế năm TC so
  cùng kỳ năm trước, gồm cả số hệ thống cũ),
  Phòng họp (toàn cảnh), Bảo vệ (hàng ra/vào theo chứng từ), Nhà xe (đơn chờ giao, quá hạn).
  Khu không có số liệu phù hợp (WC, thay đồ, trạm biến áp…) chỉ hiện mô tả của mô hình.
  Chuyển động máy/người trong mô hình vẫn là minh hoạ, không phải dữ liệu vận hành.

## Hoạt động nhân viên (`#/hoat-dong`, khối trên `#/thoi-gian-thuc`)

Nhóm **Điều hành**, ngay dưới Thời gian thực: ai đang làm việc trên ERPNext, đang làm gì, trong ngày đã làm những gì.
Chỉ ĐỌC nhật ký sẵn có của ERPNext — không cài thêm theo dõi, không job nền, không ghi gì vào site.

- **Khối "👥 Nhân viên trên ERPNext"** trên `#/thoi-gian-thuc` (ngay dưới sơ đồ xưởng): số đang trực tuyến · người làm
  việc hôm nay · thao tác hôm nay; "Ai đang làm gì" ("Đang: …" / "Lần cuối: …" + "x phút trước" theo giờ máy chủ, tối
  đa 40 người, quá thì ghi "+ N người khác"); 20 thao tác mới nhất; link "Xem chi tiết →". API riêng
  `bc.api.hoat_dong.get_live`, cùng nhịp 60 giây với `get_snapshot` nhưng độc lập: bên này lỗi / chậm không làm hỏng số
  thời gian thực và ngược lại; phản hồi cũ về muộn bị bỏ.
- **Sơ đồ 3D**: khu có tên trùng bộ phận (so tên đã bỏ dấu; trùng hẳn hoặc chứa trọn nhau từ hai chữ trở lên —
  "Phòng kế toán" ↔ "Kế toán - HGC", nhưng "Kho hàng" không khớp "Bán hàng") có thêm danh sách "Đang làm việc trên
  ERPNext" (người trực tuyến / vừa rời của bộ phận, tối đa 8) NỐI vào cuối card số liệu sẵn có của khu; khu chưa có số
  liệu nào thì được một card tối giản (số trực tuyến + thao tác của bộ phận).
- **Màn `#/hoat-dong`** (`get_day`): chọn ngày ◀ / ô ngày / ▶ / "Hôm nay" (`?d=YYYY-MM-DD`; 90 ngày gần nhất — ERPNext
  tự dọn nhật ký đăng nhập / trang xem sau 90 ngày; "hôm nay" theo giờ máy chủ), ↻ đọc lại ngay (`refresh=1`), tự làm
  mới 60 giây khi đang xem hôm nay và tab đang mở (giữ bộ lọc, sắp xếp, chữ đang gõ); 8 ô số (đang trực tuyến — chỉ hôm
  nay, người làm việc + lượt đăng nhập, thao tác, tạo mới, duyệt, huỷ / xoá, đăng nhập sai = tài khoản nhân viên + tên
  lạ / người ngoài, trang xem); biểu đồ theo giờ (cột = thao tác, đường = số người có thao tác); chip bộ phận + tìm
  tên không dấu; bảng nhân viên (trạng thái · đang làm, đầu – cuối, thao tác — tổng + tách loại "3 tạo · 8 sửa · 1
  duyệt", trang xem, việc đang giao, chứng từ chính; vừa màn 1366 px, điện thoại mỗi người một thẻ); bấm một người →
  dòng thời gian trong ngày (thao tác + trang xem, mới nhất trước) và việc đang giao; bảng theo bộ phận (bấm để lọc) và theo loại chứng từ; dòng sự kiện đủ ngày
  ("Xem thêm" mỗi lần 50 dòng). Quản trị (System Manager) có link mở chứng từ trên Desk (`/app/<loại>/<số>`, tab mới);
  người xem chỉ thấy chữ.

**Nguồn** (chỉ SELECT): phiên đăng nhập (`tabSessions`), chứng từ tạo trong ngày (chính dòng chứng từ của loại có duyệt
hoặc bật “Theo dõi thay đổi”; chỉ DocType có chỉ mục `creation` / `modified`, bảng không chỉ mục bị bỏ, không quét cả
bảng), lịch sử sửa / duyệt / huỷ / sửa đổi (`tabVersion` — chỉ loại bật “Theo dõi thay đổi” (Track Changes), kể cả bật
bằng Tuỳ chỉnh biểu mẫu; loại có duyệt đang dùng mà chưa bật được liệt kê trong ghi chú trên màn kèm cách bật), chứng
từ đã xoá, bình luận / đính kèm / giao việc / hoàn thành việc / chuyển bước duyệt / chia sẻ (`tabComment`), đăng nhập /
đăng xuất / đăng nhập sai (`tabActivity Log`), trang đã xem (`tabRoute History`; giờ trình duyệt lệch ra ngoài khoảng
20 phút trước giờ máy chủ ghi thì dùng giờ ghi), việc đang giao (`tabToDo`; đếm đủ, liệt kê 5 việc hạn sớm nhất, đọc lại
sau 5 phút hoặc khi bấm ↻). Bản ghi hệ thống (tệp đính kèm, chia sẻ, việc được giao, người dùng, lô / số serial tự
sinh…) không tính. Đăng xuất do hệ thống tự ghi không tính: phiên hết hạn / bị đóng khi trong ngày chưa có hoạt động
nào trước đó, và phiên cũ bị đóng ngay lúc nhân viên đăng nhập máy khác (Logout ≤ 10 giây trước Login của chính người
đó). Lượt quản trị "đăng nhập thay" (Impersonate) mang nhãn, không tính là lượt đăng
nhập / có mặt của nhân viên; sửa / duyệt lúc đó mang nhãn. Thao tác = tạo + sửa + duyệt + huỷ + sửa đổi + xoá + 6 loại
ghi ở Comment; đăng nhập và xem trang không phải thao tác. Sửa liên tiếp cùng chứng từ trong 10 phút gộp một dòng (×N). Một nguồn hỏng thì nguồn đó tắt (ghi
chú trên màn), các nguồn khác vẫn có số.

**Độ trễ** (ghi cả trên màn): thao tác trên chứng từ hiện ngay khi nhân viên lưu; trạng thái trực tuyến cập nhật
khoảng mỗi 10 phút (ERPNext chỉ ghi phiên định kỳ); trang đang xem trễ tới khoảng 15 phút, mở form một chứng từ để xem
thì không được ghi. Trực tuyến = có phiên / thao tác / trang xem / đăng nhập trong 15 phút qua; vừa rời = trong 60 phút;
ngày đã qua không có trạng thái trực tuyến. Job nền của hệ thống chạy dưới Administrator nên hiện là "Quản trị hệ
thống". Cache dùng chung: hôm nay theo phút (30 giây), ngày đã qua 10 phút.

**Riêng tư**: chỉ hiện tên nhân viên (hồ sơ Employee, không có thì tên tài khoản), bộ phận, chức danh, giờ và số đếm.
Không bao giờ gửi về trình duyệt: email / user id (payload không có ký tự "@"), IP, dữ liệu phiên, giá trị field đã
sửa, nội dung bình luận / việc / nhật ký, dữ liệu chứng từ đã xoá, đường dẫn thô, field lương / ngân hàng / điện thoại /
CCCD. Số chứng từ chỉ hiện khi đặt tên theo dãy số (hoặc mã hàng) — xét cả mẫu `naming_series` (kể cả mẫu thêm bằng
Custom Field / Tuỳ chỉnh biểu mẫu: có mẫu ghép field thì ẩn) và cách đặt tên đổi bằng Tuỳ chỉnh biểu mẫu; chứng từ
nhân sự / lương / tài khoản / liên hệ chỉ hiện loại, không hiện số. Tên loại chứng từ / báo cáo / workspace: bảng nhãn
của bc, rồi bản dịch tiếng Việt của Frappe, rồi tên gốc. Mảng này **không gửi cho Trợ lý AI** (không nằm trong `bc.ai.collect.CALLS`, không thuộc nhóm
AI nào).

**Ẩn**: Quản trị › Ẩn / hiện mảng › "Hoạt động nhân viên" — người xem mất menu, route và cả khối trên Thời gian thực
(trang không gọi `get_live`; sơ đồ 3D không còn danh sách nhân viên; trang đang mở từ trước bỏ khối ở lượt làm mới kế
tiếp); gọi thẳng API trả 403. Quản trị vẫn thấy để kiểm tra.

> **Trước khi mở cho lãnh đạo**: thông báo cho nhân viên (văn bản / nội quy) rằng thao tác của họ trên ERPNext được ghi
> nhật ký và lãnh đạo xem được theo từng người, từng giờ. Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15 (hiệu lực từ
> 01/01/2026, hướng dẫn bởi Nghị định 356/2025/NĐ-CP — thay Nghị định 13/2023/NĐ-CP), khoản 3 Điều 25: dữ liệu của người
> lao động thu thập bằng biện pháp công nghệ chỉ được xử lý khi người lao động biết rõ biện pháp đó. Chưa thông báo thì
> ẩn mảng này.

## Đối chiếu với Query Report cũ (bắt buộc trước nghiệm thu)

Phiên build không truy cập được site nên SQL trong `bc/api/*.py` được dựng theo
mô tả cột (SPEC bảng 3) và đánh dấu `[VERIFY]`. Trên bench:

```bash
# 1) Lưu SQL gốc của 15 report vào docs/report-sql/ (để port 1:1 và review)
bench --site a.rongvanghoanggia.com execute bc.scripts.dump_report_sql.run
# 2) So 4 report Tết cũ ↔ 4 method mới (diff phải rỗng, sai số ≤ 1)
bench --site a.rongvanghoanggia.com execute bc.scripts.compare_tet_reports.run
# 3) So các report KD (tổng quan, kênh, ngày, tỉnh, ngành hàng, top KH)
bench --site a.rongvanghoanggia.com execute bc.scripts.compare_tet_reports.run_kd
```

Chỗ chỉnh tập trung khi diff lệch: `SI_AMOUNT`/`SII_AMOUNT` (net_total vs
grand_total), `_KEYWORDS` (map kênh), `PLAN_COLUMNS` (cột kế hoạch trên Item) —
đều trong `bc/api/_common.py`.

## Cấu trúc

```
bc/api/        _common.py (guard, settings, fy_range, tet_season, cache, kênh),
               common.py, kd.py, tet.py, sx.py, sx_hop.py (Báo cáo sản xuất — Ghi hộp), live.py, cn.py (công nợ),
               cn_ct.py (công nợ của một khách, một nhà cung cấp),
               dt.py (Dòng tiền), tc.py (Báo cáo tài chính), _so_cai.py (lõi đọc sổ cái), _tien.py (tiền vào từ đâu, ra cho việc gì),
               attp.py, vc.py (vận chuyển), ns.py (nhân sự), kho.py (nền nhóm Kho) + kho_ton.py, kho_han.py, kho_kk.py, kho_nhap.py,
               sections.py (ẩn / hiện mảng), hidden.py, share.py, _provinces.py,
               ls.py (Lịch sử bán hàng), ls_nap.py (nạp số cũ), _ls.py (lõi đọc số cũ), _ls_doc.py (đọc file cũ),
               _ls_khop.py (khớp tên), hoat_dong.py (Hoạt động nhân viên),
               ai.py (API màn Trợ lý AI + Cấu hình AI)
bc/ai/         Trợ lý AI: registry.py (Signal, @rule, @detector, KPIS), collect.py, rules/, detectors/,
               store.py, render.py, redact.py, budget.py, prompt.py, llm/ (nơi duy nhất gọi mạng + đọc khoá),
               pipeline.py, jobs.py
bc/www/        bc.py (guard + BC_CONTEXT), bc.html (shell), bc_xuong.py + bc_xuong.html (Sơ đồ xưởng 3D)
bc/asset_renderer.py   tệp giao diện theo đường dẫn mang phiên bản /bc-assets/<phiên bản>/…
bc/public/bc/  shell.js, shell.css, lib/, components/, views/
bc/scripts/    dump_report_sql.py, compare_tet_reports.py
docs/          tet-curdate-audit.md, report-sql/, SPEC_bc_ai.md, ai-rules-audit.md
```

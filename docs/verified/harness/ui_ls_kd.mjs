// Kiểm "số hệ thống cũ làm kỳ so sánh" trên sáu màn đang có — Tổng quan, Tỉnh thành, Theo tháng, Theo ngày, Hàng Tết, Sản
// phẩm (lib/so-cu.js, components/so-nam-truoc.js + sáu view) — và ở thẻ Phòng Chủ tịch của Thời gian thực, bằng màn thật,
// bc.api thật và MariaDB; dữ liệu của seed_ui_ls_kd.py (số cũ giả đến 04/2026, hoá đơn mới từ 05/2026).
//
// node ui_ls_kd.mjs                                tự seed, tự mở / dừng máy chủ, chạy đủ năm phần
// node ui_ls_kd.mjs uoc | thieu | bang | tat | cu  chỉ (các) phần nêu tên (để gỡ lỗi, thử phá):
//   uoc    đã bật, mốc 04/2026: 15/12/2026 (ước tính, đang trong mùa) · 31/10/2026 (số đúng, giữa hai mùa) · 20/05/2026 (chưa có
//          tháng nào trọn) · 12/11/2026 (đầu mùa: riêng Hàng Tết chưa có tháng nào trọn) · 10/01/2026 (Hàng Tết: mùa đang chạy cũng
//          là ước tính) · 03/05/2027 (năm nay chưa bán gì, hai kỳ trước đều trên ERPNext) · khung tham chiếu của màn Theo ngày ·
//          mảng Lịch sử bán hàng đang ẩn
//   thieu  10/02/2027 (tháng có Tết là ước tính) · 20/04/2026 (chính năm nay là ước tính) · 30/04/2027 (đủ mười hai tháng) · mốc
//          đặt sớm quá nên có tháng không hệ thống nào có đủ số: 03/2026 và 02/2026 xem ngày 15/04/2027, 12/2025 xem ngày 15/01/2027;
//          vừa ước tính vừa thiếu tháng: 03/2026 xem ngày 15/12/2026, 02/2026 xem ngày 20/04/2026; cả mùa Tết trước không hệ thống nào có:
//          06/2025 xem ngày 15/01/2027
//          mốc 06/2026 xem ngày 15/12/2026: hai tháng có số ở cả hai hệ thống
//   bang   riêng ba bảng "so với năm trước" (Tổng quan › Ngành hàng, Top khách hàng; Tỉnh thành): điện thoại 390 và 360, xoay
//          máy, kéo hẹp cửa sổ, bấm tiêu đề sắp xếp; số to nhất, tên khó, mười ba nhóm hàng; cùng kỳ bằng 0; số cũ chỉ có từ
//          trong năm nay (không có năm trước nào để so mà năm nay là số ước tính); dòng phụ dưới
//          tên khách; câu về dòng Khác; bản đồ bằng chuột thật và bằng ngón tay; một khối lỗi / trống, không tải được bản đồ;
//          nút Tải lại
//   tat    số cũ không dùng (đã nạp mà tắt trong báo cáo; chưa nạp gì): sáu màn và thẻ Phòng Chủ tịch y hệt bản giao diện
//          TRƯỚC khi có tính năng (commit CO_SO), chỉ trừ luật tháng trọn của màn Theo tháng — từng chỗ khác được phép nằm
//          trong doiThang() — và ba bảng "so với năm trước" từ khi năm trước có hoá đơn trên ERPNext (15/06/2027):
//          boPhanMoi()
//   cu     tab mở trước deploy trên máy chủ mới đã bật số cũ: cả giao diện cũ (không gửi hist → số như chưa có số cũ); lib/
//          và components/ cũ với màn mới. Hai màn có ba bảng nói trên còn được thử với tệp của bản R2: cả lib/ + components/
//          + shell.css, riêng lib/api.js, riêng data-table.js + shell.css
// DB <BC_TEST_DB> (mặc định bc_test_ls_kd_ui) và <BC_TEST_DB>2, đều bị xoá trắng. Cổng: UI_LS_KD_PORTS (mặc định 8174,8175,8176,8177).
// UI_LS_KD_GOC, UI_LS_KD_R2=<thư mục có bc/www + bc/public của CO_SO, của R2>: dùng bản cũ đã giải nén sẵn, khỏi cần git.
//
// Kỳ vọng: câu chữ, nhãn, kỳ nào là ước tính, tháng nào thiếu đều VIẾT TAY ở LAN. Con số = phản hồi thật của máy chủ (bộ thử
// tự gọi API với hist=1) qua bộ định dạng viết riêng bên dưới, tăng trưởng tính lại từ hai vế; các con số chính của phản hồi
// lại được so với số tính tay từ dòng trần (seed ghi ra tệp). Không nhập mã của view hay lib/. Không mạng: Chart.js là bản
// giả, đọc cấu hình của nó; Leaflet là bản thật, lấy ở app cạnh repo (APPS_ROOT), mảnh bản đồ là ảnh trống.
import { createRequire } from 'module';
import { spawn, spawnSync } from 'child_process';
import fs from 'fs';
import os from 'os';
import path from 'path';
import { fileURLToPath } from 'url';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = process.env.BC_APP_ROOT || path.resolve(HERE, '..', '..', '..');
const CO_SO = '1705a32';   // bản giao diện ngay trước khi có số hệ thống cũ
const R2 = '3101d84';      // bản ngay trước khi Tỉnh thành, Ngành hàng, Top khách hàng có số năm trước (bc-p12-r2)
const DB = process.env.BC_TEST_DB || 'bc_test_ls_kd_ui', DB2 = `${DB}2`;
const CONG = (process.env.UI_LS_KD_PORTS || '8174,8175,8176,8177').split(',');
const TAM = fs.mkdtempSync(path.join(os.tmpdir(), 'ui-ls-kd-'));

// Trùng seed_ui_ls_kd.py
const XSS_KHACH = 'Đại lý <img src=x onerror=window.__xss=1> thử';
const XSS_HANG = 'Bánh <b onclick=window.__xss=2>thử</b> & "mứt" Tết';
const XSS_KHACH_CU = 'NPP cũ <img src=x onerror=window.__xss=3> E';
const XSS_MA_CU = 'Giỏ quà <b onclick=window.__xss=4>cũ</b> & "thử" Tết';
const SO_MA_CU = 'MH03<img src=x onerror=window.__xss=5>';
const XSS_NHOM = 'Quà <b onclick=window.__xss=6>biếu</b> & "thử"';
const XSS_NHOM_CU = 'Vỏ <img src=x onerror=window.__xss=7> hộp';
const TEN_DAI = 'CÔNG TY TNHH MỘT THÀNH VIÊN THƯƠNG MẠI DỊCH VỤ VÀ PHÂN PHỐI HÀNG TIÊU DÙNG GIẢ ĐỊNH THỬ NGHIỆM — CHI NHÁNH THỬ';
// Chỉ có trong phản hồi do bộ thử sửa
const XSS_TINH = 'Tỉnh <img src=x onerror=window.__xss=8> thử', TEN_LIEN = 'KHACH_THU_NGHIEM_TEN_RAT_DAI_KHONG_CO_CHO_NGAT_0001';

const KENH = [['npp', 'NPP', '🚚'], ['mt', 'MT', '🏬'], ['dulich', 'Du lịch', '🧳'], ['showroom', 'Showroom', '🏪'], ['khac', 'Khác', '📦']];
const TEN_KENH = Object.fromEntries(KENH);
const MAN = { 'tong-quan': 'Tổng quan', thang: 'Theo tháng', ngay: 'Theo ngày', tet: 'Hàng Tết', 'san-pham': 'Sản phẩm',
    'tinh-thanh': 'Tỉnh thành',
    'lich-su': 'Lịch sử bán hàng', 'nap-lich-su': 'Nạp số hệ thống cũ', 'thoi-gian-thuc': 'Thời gian thực' };
const SAU_MAN = Object.keys(MAN).slice(0, 6);   // các báo cáo có số hệ thống cũ làm kỳ so sánh

let bad = 0, total = 0;
function check(label, ok, detail = '') {
    total++;
    if (ok) console.log(`  ✓ ${label}`); else { bad++; console.log(`  ✗ ${label} ${String(detail).slice(0, 900)}`); }
}
const J = (x) => JSON.stringify(x);
const squash = (s) => String(s || '').replace(/\s+/g, ' ').trim();
const loiNgan = (e) => String(e?.stack || e).split('\n').slice(0, 4).join(' | ');
/** Mọi chỗ lệch giữa hai mảng, tối đa ba ('' = khớp hết). */
function diff(got, want) {
    if (!Array.isArray(got)) return `${J(got)} ≠ chờ ${J(want)}`;
    const lech = [];
    for (let i = 0; i < Math.max(got.length, want.length) && lech.length < 3; i++) {
        if (J(got[i]) !== J(want[i])) lech.push(`[${i}] ${J(got[i])} ≠ chờ ${J(want[i])}`);
    }
    return lech.join(' ; ');
}
const same = (label, got, want) => { const d = diff(got, want); check(label, !d, d); };

// ─── Bộ định dạng viết riêng cho bộ thử ──────────────────────────────────────
const nghin = (n) => (n < 0 ? '-' : '') + String(Math.abs(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const so = (n) => nghin(Math.round(n));
const mot = (v) => String(Math.round(v * 10) / 10).replace('.', ',');   // 1 số lẻ, bỏ ",0"
/** "1,6 tỷ" · "133 tr" (từ 100 triệu: tròn triệu) · "33,5 tr" · "12k" · "900". */
function tien(n) {
    const a = Math.abs(n);
    if (a >= 1e9) return `${mot(n / 1e9)} tỷ`;
    if (a >= 1e8) return `${so(n / 1e6)} tr`;
    if (a >= 1e6) return `${mot(n / 1e6)} tr`;
    return a >= 1e3 ? `${so(n / 1e3)}k` : so(n);
}
/** Phần trăm đúng 1 số lẻ: 13.9 → "13,9%". */
function pt(v) {
    const x = Math.round(Math.abs(v) * 10);
    return `${v < 0 && x ? '-' : ''}${nghin(Math.floor(x / 10))},${x % 10}%`;
}
const tang = (v) => (v === null || v === undefined ? '—' : `${v >= 0 ? '▲' : '▼'} ${pt(Math.abs(v))}`);
/** Tăng trưởng % (1 số lẻ) của a so b; b = 0 → null. */
const soVoi = (a, b) => (b ? Math.round((a - b) / Math.abs(b) * 1000) / 10 : null);
const tyLe = (a, b) => (b ? Math.round(a / b * 1000) / 10 : null);
const ptLe = (a, b) => (b ? pt(a / b * 100) : '—');
/** Số ước tính: luôn rút gọn, có "≈"; bằng 0 thì chỉ là "0". uoc = false → f(v). */
const uocTien = (v) => (v ? `≈ ${tien(v)}` : '0');
const oTien = (uoc, f = tien) => (v) => (uoc ? uocTien(v) : f(v));
const oHop = (uoc) => (v) => (uoc && v ? `≈ ${so(v)}` : so(v));
const cong = (rows, k, n = rows.length) => rows.slice(0, n).reduce((a, r) => a + (r[k] || 0), 0);
const thangN = (ym) => `${Number(ym.slice(5, 7))}/${ym.slice(0, 4)}`;   // "2025-12" → "12/2025" (màn Theo ngày không thêm số 0)

function soDinhDang() {
    same('bộ định dạng của bộ thử ra đúng chuỗi viết tay', [
        ...[43864000000, 1999999999, 999600000, 359685000, 24630000, 77000000, 12500, 900, 0].map(tien), so(1234567),
        pt(13.9), pt(0), pt(1234.5),
        tang(-3.1), tang(28.5), tang(null), tang(soVoi(9282510000, 20750000000)), uocTien(23750000000), uocTien(0), thangN('2026-04'),
    ], ['43,9 tỷ', '2 tỷ', '1.000 tr', '360 tr', '24,6 tr', '77 tr', '13k', '900', '0', '1.234.567', '13,9%', '0,0%', '1.234,5%',
        '▼ 3,1%', '▲ 28,5%', '—', '▼ 55,3%', '≈ 23,8 tỷ', '0', '4/2026']);
}

// ─── Mỗi lần xem: câu chữ và luật, viết tay ──────────────────────────────────
// nay / truoc: số của năm nay (mùa này) / cùng kỳ là ước tính. het: nhãn cặp tháng đã trọn; '' = không có cặp nào; null = hai kỳ so thẳng.
// thang: tron = số tháng đã trọn, toi = chữ của tháng đang chạy, tong = nhãn dòng tổng, ho = thứ tự (từ 0) các tháng thiếu số,
// hoNay: tháng thiếu nằm ở năm nay (không thì ở năm trước), oNay / oTruoc = chữ đếm tháng của hai ô số đầu khi trong đó có tháng
// thiếu số, nayTrong: chính tháng đang chạy không có số ở đâu cả. thieuSo: không so được vì thiếu số, không phải vì chưa đủ
// tháng trọn. tongQuan: khung + câu ghi nguồn số ở Tổng quan và (cùng ba kỳ nên cùng câu) ở Tỉnh thành; null = không kỳ nào chạm
// số cũ. khac: tỷ trọng dòng Khác ở hai vế của tăng trưởng và chiều lệch, khi lệch từ 1 điểm; không có = không có câu đó.
// chuTich: câu sau dòng năm tài chính ở thẻ Phòng Chủ tịch — chỉ nói hai kỳ đem so, không có "Cả năm ngoái".
const UOC = 'Số có dấu ≈ là ước tính: hệ thống cũ chỉ có số theo tháng nên';
const KHONG_UOC = ', không dùng số ước tính.';
const THIEU = ': không hệ thống nào có đủ, nên kỳ nào có tháng đó thì thấp hơn thực tế.';
const TET_CU = 'Tiền cả mùa: tháng có Tết của hệ thống cũ được tính đủ số bán đến mùng 1, không tính hàng trả về sau Tết.';
const THIEU_KY = 'Kỳ đem so có tháng thiếu số nên không tính tăng trưởng.';   // khác "chưa đủ tháng trọn": thiếu là thiếu hẳn
const LECH = 'Với từng khách, số ước tính có thể lệch nhiều.';
const XEP_TINH = 'Số hệ thống cũ xếp theo tỉnh của khách, hoá đơn ERPNext xếp theo tỉnh ghi trên hoá đơn. Khách nhận hàng ở nhiều tỉnh làm '
    + 'tăng trưởng của những tỉnh đó lệch.';
const GHI_NHOM_CU = 'Nhóm của hệ thống cũ gồm mã hàng cũ chưa khớp mã đang dùng. Hàng đó nay có thể bán ở nhóm khác, nên tăng trưởng của '
    + 'nhóm khác có thể cao hơn thực tế.';
// Dòng phụ dưới tên khách ở Top khách hàng
const KHACH_CU = 'Khách của hệ thống cũ, chưa khớp khách đang dùng', KHACH_NGHI = 'Năm nay chưa mua',
    KHACH_NGOAI = 'Năm nay ngoài 8 khách mua nhiều nhất', KHACH_MOI = 'Khách mới, hoặc tên ở hệ thống cũ chưa khớp';
const GIUA_MUA = 'Đang giữa hai mùa — số liệu đã khoá tại mùng 1 Tết 17/02/2026. Mùa Tết 2027 bắt đầu tính từ 01/11/2026.';
const GIUA_MUA_27 = 'Đang giữa hai mùa — số liệu đã khoá tại mùng 1 Tết 06/02/2027. Mùa Tết 2028 bắt đầu tính từ 01/11/2027.';
// Mùa Tết 2026 nằm trọn ở hệ thống cũ: 31/10, 20/05 và 20/04/2026 cùng xem mùa này, so với mùa 2025
const MUA_2026 = {
    tet: { bao: [GIUA_MUA, `Mùa này (Tết 2026), Mùa trước (Tết 2025): số hệ thống cũ. ${TET_CU}`], nay: false, truoc: false, het: null,
        mua: 'Mùa 01/11/2025 → 17/02/2026 · so cùng kỳ: theo lịch dương (đến 17/02/2025)',
        tong: ['Tổng (5 + 1 chưa khớp)', 'Tổng (4 + 3 chưa khớp)'],
        hop: '165.539', nayCu: true },
    spTet: { ky: 'Mùa Tết 2026: 01/11/2025 → 17/02/2026 · cùng kỳ đến 17/02/2025', nay: false, truoc: true, het: 'hết T1',
        cau: `Năm nay, Cùng kỳ: số hệ thống cũ. ${UOC} tháng 02/2025 được tính 17/28 số cả tháng. `
            + `Tăng trưởng tính đến hết tháng 1 (3 tháng đã trọn)${KHONG_UOC}` },
};
const MUA_2027 = { tong: ['Tổng (7)', 'Tổng (6 + 2 chưa khớp)'], hop: '200.989', nayCu: false, nay: false };
const TET_0610 = `${UOC} tháng 02/2026 được tính 6/17 số bán đến mùng 1 Tết. Tăng trưởng tính đến hết tháng 1 (3 tháng đã trọn)${KHONG_UOC}`;
const CO_CAU = 'Kênh bán gồm cả phần của năm nay ở hệ thống cũ. Ngành hàng và Top khách hàng chỉ gồm hoá đơn trên ERPNext; '
    + 'đủ cả hai hệ thống xem ở Lịch sử bán hàng.';
const LAN = {
    '2026-12-15 mốc 2026-04': {
        nay: false, truoc: true, het: 'hết T11', khac: ['4,5%', '1,4%', 'thấp'],
        chuTich: `${UOC} tháng 12/2025 được tính 15/31 số cả tháng. Tăng trưởng tính đến hết tháng 11 (7 tháng đã trọn)${KHONG_UOC}`,
        tongQuan: ['bc-alert', `${UOC} tháng 12/2025 được tính 15/31 số cả tháng. `
            + `Tăng trưởng tính đến hết tháng 11 (7 tháng đã trọn)${KHONG_UOC}`
            + ' Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
        thang: { tron: 7, toi: 'đến 15/12', tong: 'Tổng (T5 → T11)', ho: [],
            cau: 'T12 mới có số đến 15/12, cột Cùng kỳ là cả tháng. Cùng kỳ: số hệ thống cũ.' },
        tet: { ...MUA_2027, truoc: true, het: 'hết T11', mua: 'Mùa 01/11/2026 → 15/12/2026 · so cùng kỳ: theo lịch dương (đến 15/12/2025)',
            bao: [`Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU} ${UOC} tháng 12/2025 được tính 15/31 số cả tháng. `
                + `Tăng trưởng tính đến hết tháng 11 (1 tháng đã trọn)${KHONG_UOC} ${LECH}`] },
        sp: { ky: 'Năm TC: 01/05/2026 → 15/12/2026 · cùng kỳ 01/05/2025 → 15/12/2025',
            cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 12/2025 được tính 15/31 số cả tháng. `
                + `Tăng trưởng tính đến hết tháng 11 (7 tháng đã trọn)${KHONG_UOC}` },
        spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 15/12/2026 · cùng kỳ đến 15/12/2025', nay: false, truoc: true, het: 'hết T11',
            cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 12/2025 được tính 15/31 số cả tháng. `
                + `Tăng trưởng tính đến hết tháng 11 (1 tháng đã trọn)${KHONG_UOC}` },
    },
    // Đầu mùa: Hàng Tết chưa có tháng nào trọn để so, còn các màn tính theo năm tài chính thì đã có sáu tháng
    '2026-11-12 mốc 2026-04': {
        nay: false, truoc: true, het: 'hết T10', khac: ['9,8%', '1,4%', 'thấp'],
        chuTich: `${UOC} tháng 11/2025 được tính 12/30 số cả tháng. Tăng trưởng tính đến hết tháng 10 (6 tháng đã trọn)${KHONG_UOC}`,
        tongQuan: ['bc-alert', `${UOC} tháng 11/2025 được tính 12/30 số cả tháng. `
            + `Tăng trưởng tính đến hết tháng 10 (6 tháng đã trọn)${KHONG_UOC}`
            + ' Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
        thang: { tron: 6, toi: 'đến 12/11', tong: 'Tổng (T5 → T10)', ho: [],
            cau: 'T11 mới có số đến 12/11, cột Cùng kỳ là cả tháng. Cùng kỳ: số hệ thống cũ.' },
        tet: { ...MUA_2027, tong: ['Tổng (6)', 'Tổng (4 + 2 chưa khớp)'], truoc: true, het: '',
            mua: 'Mùa 01/11/2026 → 12/11/2026 · so cùng kỳ: theo lịch dương (đến 12/11/2025)',
            bao: [`Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU} ${UOC} tháng 11/2025 được tính 12/30 số cả tháng. `
                + `Chưa đủ tháng trọn để so nên chưa có tăng trưởng. ${LECH}`] },
        sp: { ky: 'Năm TC: 01/05/2026 → 12/11/2026 · cùng kỳ 01/05/2025 → 12/11/2025',
            cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 11/2025 được tính 12/30 số cả tháng. `
                + `Tăng trưởng tính đến hết tháng 10 (6 tháng đã trọn)${KHONG_UOC}` },
        spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 12/11/2026 · cùng kỳ đến 12/11/2025', nay: false, truoc: true, het: '',
            cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 11/2025 được tính 12/30 số cả tháng. `
                + 'Chưa đủ tháng trọn để so nên chưa có tăng trưởng.' },
    },
    '2026-10-31 mốc 2026-04': {
        nay: false, truoc: false, het: null, chuTich: '', khac: ['9,8%', '1,4%', 'thấp'],
        tongQuan: ['bc-note', 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
        thang: { tron: 6, toi: '', tong: 'Tổng (T5 → T10)', ho: [], cau: 'Cùng kỳ: số hệ thống cũ.' },
        ...MUA_2026,
        sp: { ky: 'Năm TC: 01/05/2026 → 31/10/2026 · cùng kỳ 01/05/2025 → 31/10/2025', cau: 'Cùng kỳ: số hệ thống cũ.' },
    },
    '2026-05-20 mốc 2026-04': {
        nay: false, truoc: true, het: '',
        chuTich: `${UOC} tháng 05/2025 được tính 20/31 số cả tháng. Chưa đủ tháng trọn để so nên chưa có tăng trưởng.`,
        tongQuan: ['bc-alert', `${UOC} tháng 05/2025 được tính 20/31 số cả tháng. Chưa đủ tháng trọn để so nên chưa có tăng trưởng. `
            + 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
        thang: { tron: 0, toi: 'đến 20/05', tong: '', ho: [], cau: 'T5 mới có số đến 20/05, cột Cùng kỳ là cả tháng. Cùng kỳ: số hệ thống cũ.' },
        ...MUA_2026,
        sp: { ky: 'Năm TC: 01/05/2026 → 20/05/2026 · cùng kỳ 01/05/2025 → 20/05/2025',
            cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 05/2025 được tính 20/31 số cả tháng. `
                + 'Chưa đủ tháng trọn để so nên chưa có tăng trưởng.' },
    },
    '2026-04-20 mốc 2026-04': {
        nay: true, truoc: true, het: 'hết T3',
        chuTich: `${UOC} tháng 04/2026 được tính 20/30 số cả tháng, tháng 04/2025 được tính 20/30 số cả tháng. `
            + `Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn)${KHONG_UOC}`,
        tongQuan: ['bc-alert', `${UOC} tháng 04/2026 được tính 20/30 số cả tháng, tháng 04/2025 được tính 20/30 số cả tháng. `
            + `Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn)${KHONG_UOC} Năm nay, Cùng kỳ, Cả năm ngoái: số hệ thống cũ.`],
        thang: { tron: 11, toi: 'đến 20/04', tong: 'Tổng (T5 → T3)', ho: [],
            cau: 'T4 mới có số đến 20/04, cột Cùng kỳ là cả tháng. Năm nay, Cùng kỳ: số hệ thống cũ. '
                + `${UOC} tháng 04/2026 được tính 20/30 số cả tháng.` },
        ...MUA_2026,
        sp: { ky: 'Năm TC: 01/05/2025 → 20/04/2026 · cùng kỳ 01/05/2024 → 20/04/2025',
            cau: `Năm nay, Cùng kỳ: số hệ thống cũ. ${UOC} tháng 04/2026 được tính 20/30 số cả tháng, `
                + 'tháng 04/2025 được tính 20/30 số cả tháng. '
                + `Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn)${KHONG_UOC}` },
    },
    '2027-02-10 mốc 2026-04': {
        nay: false, truoc: true, het: 'hết T1', khac: ['4,1%', '1,4%', 'thấp'],
        chuTich: `${UOC} tháng 02/2026 được tính 10/28 số cả tháng. Tăng trưởng tính đến hết tháng 1 (9 tháng đã trọn)${KHONG_UOC}`,
        tongQuan: ['bc-alert', `${UOC} tháng 02/2026 được tính 10/28 số cả tháng. Tăng trưởng tính đến hết tháng 1 (9 tháng đã trọn)${KHONG_UOC}`
            + ' Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
        thang: { tron: 9, toi: 'đến 10/02', tong: 'Tổng (T5 → T1)', ho: [],
            cau: 'T2 mới có số đến 10/02, cột Cùng kỳ là cả tháng. Cùng kỳ: số hệ thống cũ.' },
        tet: { ...MUA_2027, truoc: true, het: 'hết T1', mua: 'Mùa 01/11/2026 → 06/02/2027 · so cùng kỳ: theo lịch dương (đến 06/02/2026)',
            bao: [`Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU} ${TET_0610} ${LECH}`] },
        sp: { ky: 'Năm TC: 01/05/2026 → 10/02/2027 · cùng kỳ 01/05/2025 → 10/02/2026',
            cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 02/2026 được tính 10/28 số cả tháng. `
                + `Tăng trưởng tính đến hết tháng 1 (9 tháng đã trọn)${KHONG_UOC}` },
        spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 06/02/2027 · cùng kỳ đến 06/02/2026', nay: false, truoc: true, het: 'hết T1',
            cau: `Cùng kỳ: số hệ thống cũ. ${TET_0610}` },
    },
    // Hệ thống mới bán từ 05/2026: đặt mốc 03/2026 thì tháng 4 không hệ thống nào có; mốc 02/2026 thì cả tháng 3 và 4.
    '2027-04-15 mốc 2026-03': {
        nay: false, truoc: false, het: 'hết T3', khac: ['3,6%', '1,4%', 'thấp'],
        chuTich: `Thiếu số tháng 04/2026${THIEU} Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn).`,
        tongQuan: ['bc-alert', `Thiếu số tháng 04/2026${THIEU} Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn). `
            + 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext.'],
        thang: { tron: 11, toi: 'đến 15/04', tong: 'Tổng (T5 → T3)', ho: [11], cau: 'T4 mới có số đến 15/04, cột Cùng kỳ là cả tháng. '
            + `Cùng kỳ: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext. Thiếu số tháng 04/2026${THIEU}` },
        tet: { ...MUA_2027, truoc: true, het: 'hết T1', mua: 'Mùa 01/11/2026 → 06/02/2027 · so cùng kỳ: theo lịch dương (đến 06/02/2026)',
            bao: [GIUA_MUA_27, `Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU} ${TET_0610} ${LECH}`] },
        sp: { ky: 'Năm TC: 01/05/2026 → 15/04/2027 · cùng kỳ 01/05/2025 → 15/04/2026',
            cau: `Cùng kỳ: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext. Thiếu số tháng 04/2026${THIEU} `
                + 'Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn).' },
        spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 06/02/2027 · cùng kỳ đến 06/02/2026', nay: false, truoc: true, het: 'hết T1',
            cau: `Cùng kỳ: số hệ thống cũ. ${TET_0610}` },
    },
    '2027-04-15 mốc 2026-02': {
        nay: false, truoc: false, het: '', thieuSo: true, chuTich: `Thiếu số tháng 03/2026 – 04/2026${THIEU} ${THIEU_KY}`,
        tongQuan: ['bc-alert', `Thiếu số tháng 03/2026 – 04/2026${THIEU} ${THIEU_KY} `
            + 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ đến hết 02/2026, sau đó là số trên ERPNext.'],
        thang: { tron: 11, toi: 'đến 15/04', tong: 'Tổng (T5 → T3)', ho: [10, 11], oTruoc: '11 tháng, thiếu 1', cau: 'T4 mới có số đến 15/04, cột Cùng kỳ là cả tháng. '
            + `Cùng kỳ: số hệ thống cũ đến hết 02/2026, sau đó là số trên ERPNext. Thiếu số tháng 03/2026 – 04/2026${THIEU}` },
        tet: { ...MUA_2027, truoc: true, het: 'hết T1', mua: 'Mùa 01/11/2026 → 06/02/2027 · so cùng kỳ: theo lịch dương (đến 06/02/2026)',
            bao: [GIUA_MUA_27, `Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU} ${TET_0610} ${LECH}`] },
        sp: { ky: 'Năm TC: 01/05/2026 → 15/04/2027 · cùng kỳ 01/05/2025 → 15/04/2026',
            cau: `Cùng kỳ: số hệ thống cũ đến hết 02/2026, sau đó là số trên ERPNext. Thiếu số tháng 03/2026 – 04/2026${THIEU} `
                + THIEU_KY },
        spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 06/02/2027 · cùng kỳ đến 06/02/2026', nay: false, truoc: true, het: 'hết T1',
            cau: `Cùng kỳ: số hệ thống cũ. ${TET_0610}` },
    },
    // Mốc 12/2025: tháng có Tết (02/2026) không lấy từ hệ thống cũ, và cũng không có trên ERPNext — câu TET_CU không còn đúng.
    '2027-01-15 mốc 2025-12': {
        nay: false, truoc: false, het: 'hết T12', khac: ['4,2%', '1,4%', 'thấp'],
        chuTich: `Thiếu số tháng 01/2026${THIEU} Tăng trưởng tính đến hết tháng 12 (8 tháng đã trọn).`,
        tongQuan: ['bc-alert', `Thiếu số tháng 01/2026 – 04/2026${THIEU} Tăng trưởng tính đến hết tháng 12 (8 tháng đã trọn). `
            + 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ đến hết 12/2025, sau đó là số trên ERPNext.'],
        thang: { tron: 8, toi: 'đến 15/01', tong: 'Tổng (T5 → T12)', ho: [8, 9, 10, 11], cau: 'T1 mới có số đến 15/01, cột Cùng kỳ là cả tháng. '
            + `Cùng kỳ: số hệ thống cũ đến hết 12/2025, sau đó là số trên ERPNext. Thiếu số tháng 01/2026 – 04/2026${THIEU}` },
        tet: { ...MUA_2027, hop: '77.298', truoc: false, het: 'hết T12', thangTetCu: false, thieu: '01/2026 – 02/2026',
            mua: 'Mùa 01/11/2026 → 15/01/2027 · so cùng kỳ: theo lịch dương (đến 15/01/2026)',
            bao: ['Mùa trước (Tết 2026): số hệ thống cũ đến hết 12/2025, sau đó là số trên ERPNext. '
                + `Thiếu số tháng 01/2026 – 02/2026${THIEU} Tăng trưởng tính đến hết tháng 12 (2 tháng đã trọn).`] },
        sp: { ky: 'Năm TC: 01/05/2026 → 15/01/2027 · cùng kỳ 01/05/2025 → 15/01/2026',
            cau: `Cùng kỳ: số hệ thống cũ đến hết 12/2025, sau đó là số trên ERPNext. Thiếu số tháng 01/2026${THIEU} `
                + 'Tăng trưởng tính đến hết tháng 12 (8 tháng đã trọn).' },
        spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 15/01/2027 · cùng kỳ đến 15/01/2026', nay: false, truoc: false, het: 'hết T12',
            cau: `Cùng kỳ: số hệ thống cũ đến hết 12/2025, sau đó là số trên ERPNext. Thiếu số tháng 01/2026${THIEU} `
                + 'Tăng trưởng tính đến hết tháng 12 (2 tháng đã trọn).' },
    },
};
// Mốc 03/2026 xem ngày 31/10/2026: chỉ "Cả năm ngoái" thiếu tháng 4, hai kỳ đem so vẫn đủ → tăng trưởng so thẳng, có câu thiếu số.
LAN['2026-10-31 mốc 2026-03'] = {
    ...LAN['2026-10-31 mốc 2026-04'],
    tongQuan: ['bc-alert', `Thiếu số tháng 04/2026${THIEU} Cùng kỳ: số hệ thống cũ. `
        + 'Cả năm ngoái: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext.'],
    thang: { tron: 6, toi: '', tong: 'Tổng (T5 → T10)', ho: [11],
        cau: `Cùng kỳ: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext. Thiếu số tháng 04/2026${THIEU}` },
};
// Vừa có số ước tính (cùng kỳ) vừa thiếu tháng (cả năm ngoái): đủ cả hai câu, tăng trưởng vẫn là của cặp tháng trọn.
LAN['2026-12-15 mốc 2026-03'] = {
    ...LAN['2026-12-15 mốc 2026-04'],
    tongQuan: ['bc-alert', `${UOC} tháng 12/2025 được tính 15/31 số cả tháng. Thiếu số tháng 04/2026${THIEU} `
        + `Tăng trưởng tính đến hết tháng 11 (7 tháng đã trọn)${KHONG_UOC} `
        + 'Cùng kỳ: số hệ thống cũ. Cả năm ngoái: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext.'],
    thang: { tron: 7, toi: 'đến 15/12', tong: 'Tổng (T5 → T11)', ho: [11], cau: 'T12 mới có số đến 15/12, cột Cùng kỳ là cả tháng. '
        + `Cùng kỳ: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext. Thiếu số tháng 04/2026${THIEU}` },
};
// Tháng đầu năm tài chính: chưa có tháng nào trọn, còn tháng thiếu chỉ nằm ở "Cả năm ngoái" → lý do chưa so là chưa đủ tháng trọn.
LAN['2026-05-20 mốc 2026-03'] = {
    ...LAN['2026-05-20 mốc 2026-04'],
    tongQuan: ['bc-alert', `${UOC} tháng 05/2025 được tính 20/31 số cả tháng. Thiếu số tháng 04/2026${THIEU} `
        + 'Chưa đủ tháng trọn để so nên chưa có tăng trưởng. '
        + 'Cùng kỳ: số hệ thống cũ. Cả năm ngoái: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext.'],
    thang: { tron: 0, toi: 'đến 20/05', tong: '', ho: [11], cau: 'T5 mới có số đến 20/05, cột Cùng kỳ là cả tháng. '
        + `Cùng kỳ: số hệ thống cũ đến hết 03/2026, sau đó là số trên ERPNext. Thiếu số tháng 04/2026${THIEU}` },
};
// Mốc 06/2025: Hàng Tết không chạm số cũ nào mà cả mùa trước vẫn thiếu số → chỉ còn câu thiếu số, bảng mã hàng như khi chưa có số cũ.
LAN['2027-01-15 mốc 2025-06'] = {
    nay: false, truoc: false, het: '', thieuSo: true, chuTich: `Thiếu số tháng 07/2025 – 01/2026${THIEU} ${THIEU_KY}`,
    tongQuan: ['bc-alert', `Thiếu số tháng 07/2025 – 04/2026${THIEU} ${THIEU_KY} `
        + 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ đến hết 06/2025, sau đó là số trên ERPNext.'],
    tet: { tong: ['Tổng (7)', 'Tổng (6)'], hop: null, nayCu: false, nay: false, truoc: false, het: '',
        mua: 'Mùa 01/11/2026 → 15/01/2027 · so cùng kỳ: theo lịch dương (đến 15/01/2026)',
        bao: [`Thiếu số tháng 11/2025 – 02/2026${THIEU} ${THIEU_KY}`] },
};
// Mốc đặt sau ngày hệ thống mới bắt đầu bán: hai tháng đầu của năm nay có số ở cả hai hệ thống.
LAN['2026-12-15 mốc 2026-06'] = {
    ...LAN['2026-12-15 mốc 2026-04'],
    tongQuan: ['bc-alert', `${UOC} tháng 12/2025 được tính 15/31 số cả tháng. Tăng trưởng tính đến hết tháng 11 (7 tháng đã trọn)${KHONG_UOC} `
        + 'Năm nay: số hệ thống cũ đến hết 06/2026, sau đó là số trên ERPNext. Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
    thang: { tron: 7, toi: 'đến 15/12', tong: 'Tổng (T5 → T11)', ho: [], cau: 'T12 mới có số đến 15/12, cột Cùng kỳ là cả tháng. '
        + 'Năm nay: số hệ thống cũ đến hết 06/2026, sau đó là số trên ERPNext. Cùng kỳ: số hệ thống cũ.' },
};
// Mùa Tết ĐANG chạy cũng nằm ở hệ thống cũ: các cột của mùa này, cả % Về, đều là số ước tính.
const UOC_1001 = `${UOC} tháng 01/2026 được tính 10/31 số cả tháng, tháng 01/2025 được tính 10/31 số cả tháng. `
    + `Tăng trưởng tính đến hết tháng 12 (8 tháng đã trọn)${KHONG_UOC}`;
LAN['2026-01-10 mốc 2026-04'] = {
    nay: true, truoc: true, het: 'hết T12', chuTich: UOC_1001,
    tongQuan: ['bc-alert', `${UOC_1001} Năm nay, Cùng kỳ, Cả năm ngoái: số hệ thống cũ.`],
    tet: { ...MUA_2026.tet, nay: true, truoc: true, het: 'hết T12', tong: ['Tổng (5 + 1 chưa khớp)', 'Tổng (4 + 3 chưa khớp)'],
        mua: 'Mùa 01/11/2025 → 10/01/2026 · so cùng kỳ: theo lịch dương (đến 10/01/2025)',
        bao: [`Mùa này (Tết 2026), Mùa trước (Tết 2025): số hệ thống cũ. ${TET_CU} ${UOC} tháng 01/2026 được tính 10/31 số cả tháng, `
            + 'tháng 01/2025 được tính 10/29 số bán đến mùng 1 Tết. '
            + `Tăng trưởng tính đến hết tháng 12 (2 tháng đã trọn)${KHONG_UOC} ${LECH}`] },
};
// Tháng thiếu nằm ở chính năm nay (tháng 3 đã trọn, tháng 4 đang chạy): cũng không so, và kéo theo dòng tổng.
LAN['2026-04-20 mốc 2026-02'] = {
    nay: false, truoc: true, het: '', thieuSo: true,
    chuTich: `${UOC} tháng 04/2025 được tính 20/30 số cả tháng. Thiếu số tháng 03/2026 – 04/2026${THIEU} ${THIEU_KY}`,
    tongQuan: ['bc-alert', `${UOC} tháng 04/2025 được tính 20/30 số cả tháng. Thiếu số tháng 03/2026 – 04/2026${THIEU} `
        + `${THIEU_KY} Năm nay: số hệ thống cũ đến hết 02/2026, sau đó là số trên ERPNext. `
        + 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
    thang: { tron: 11, toi: 'đến 20/04', tong: 'Tổng (T5 → T3)', ho: [10, 11], hoNay: true, oNay: '12 tháng, thiếu 2', nayTrong: true,
        cau: 'Năm nay: số hệ thống cũ đến hết 02/2026, sau đó là số trên ERPNext. Cùng kỳ: số hệ thống cũ. '
        + `Thiếu số tháng 03/2026 – 04/2026${THIEU}` },
};
// Ngày cuối năm tài chính: 12 tháng đều trọn, mọi kỳ là số đúng.
LAN['2027-04-30 mốc 2026-04'] = {
    nay: false, truoc: false, het: null, chuTich: '', khac: ['3,5%', '1,4%', 'thấp'],
    tongQuan: ['bc-note', 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
    thang: { tron: 12, toi: '', tong: 'Tổng', ho: [], cau: 'Cùng kỳ: số hệ thống cũ.' },
};
// So cùng kỳ "căn theo Tết": cả hai mùa dừng ở đúng mùng 1 → số cũ của tháng 2 lấy trọn, không còn gì là ước tính.
LAN['2027-02-10 mốc 2026-04, căn theo Tết'] = {
    ...LAN['2027-02-10 mốc 2026-04'],
    tet: { ...MUA_2027, truoc: false, het: null, mua: 'Mùa 01/11/2026 → 06/02/2027 · so cùng kỳ: căn theo Tết (đến 17/02/2026)',
        bao: [`Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU}`] },
    spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 06/02/2027 · cùng kỳ đến 17/02/2026', nay: false, truoc: false, het: null,
        cau: 'Cùng kỳ: số hệ thống cũ.' },
};
// Mùng 1 Tết 2027 đổi thành 20/02: theo lịch dương thì cùng kỳ dừng ở 20/02/2026, SAU mùng 1 Tết 2026 (17/02) → câu thứ hai của
// tháng có Tết; Hàng Tết dừng ở mùng 1 nên là số đúng.
const UOC_1504 = `${UOC} tháng 04/2026 được tính 15/30 số cả tháng. `
    + `Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn)${KHONG_UOC}`;
LAN['2027-04-15 mốc 2026-04, mùng 1 Tết 20/02'] = {
    nay: false, truoc: true, het: 'hết T3', khac: ['3,6%', '1,4%', 'thấp'], chuTich: UOC_1504,
    tongQuan: ['bc-alert', `${UOC_1504} Cùng kỳ, Cả năm ngoái: số hệ thống cũ.`],
    tet: { ...MUA_2027, truoc: false, het: null, mua: 'Mùa 01/11/2026 → 20/02/2027 · so cùng kỳ: theo lịch dương (đến 20/02/2026)',
        bao: [`Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU}`] },
    sp: { ky: 'Năm TC: 01/05/2026 → 15/04/2027 · cùng kỳ 01/05/2025 → 15/04/2026',
        cau: `Cùng kỳ: số hệ thống cũ. ${UOC_1504}` },
    spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 20/02/2027 · cùng kỳ đến 20/02/2026', nay: false, truoc: true, het: 'hết T1',
        cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 02/2026 được tính đủ số bán đến mùng 1 Tết và 3/11 số trả về sau đó. `
            + `Tăng trưởng tính đến hết tháng 1 (3 tháng đã trọn)${KHONG_UOC}` },
};
// Hai kỳ trước đã nằm trọn trên ERPNext: không kỳ nào chạm số cũ, nhưng ba bảng vẫn có cột năm trước. 03/05/2027: năm nay chưa
// bán đồng nào.
LAN['2027-05-03 mốc 2026-04'] = { nay: false, truoc: false, het: null, chuTich: '', tongQuan: null };
LAN['2027-06-15, đang tắt'] = LAN['2027-05-03 mốc 2026-04'];

// ─── Số chờ trên từng màn, từ phản hồi của máy chủ + luật ở LAN ──────────────
const theoKy = (res) => ['current', 'same_period', 'last_year'].map((k) => res.rows.find((r) => r.period === k));
/** Dòng tăng trưởng của một thẻ: [nhãn, giá trị]. thang = hai vế khi so thẳng, dong = hai vế của cặp tháng trọn. */
function dongTang(L, thang, dong) {
    if (L.het === null) return ['Tăng trưởng', tang(soVoi(...thang()))];
    return L.het ? [`Tăng trưởng (${L.het})`, tang(soVoi(...dong()))] : ['Tăng trưởng', `— (${L.thieuSo ? 'thiếu số' : 'chưa đủ tháng'})`];
}
/** Chênh lệch tỷ lệ trả hàng của hai kỳ, mỗi kỳ [trả, bán]; kỳ không bán đồng nào thì không có tỷ lệ. */
function diem(a, b) {
    if (!a[1] || !b[1]) return '—';
    const d = Math.round((tyLe(...a) - tyLe(...b)) * 10) / 10;
    return `${d > 0 ? '+' : ''}${mot(d)} điểm`;
}

function choTongQuan(res, L) {
    const thuc = (r) => ({ ...r, net: r.sales - r.returns }), [nay, sp, ly] = theoKy(res).map(thuc), oN = oTien(L.nay), oT = oTien(L.truoc);
    const c = res.meta.closed && { current: thuc(res.meta.closed.current), same_period: thuc(res.meta.closed.same_period) };
    const le = (uoc, r) => `${uoc ? '≈ ' : ''}${ptLe(r.returns, r.sales)}`, hai = (r) => [r.returns, r.sales];
    return [...[['💰Doanh số bán ra', 'sales'], ['↩️Trả về', 'returns'], ['✅Thực bán', 'net']].map(([nhan, k]) => [nhan, oN(nay[k]),
        ['Cùng kỳ', oT(sp[k])], ['Cả năm ngoái', tien(ly[k])], dongTang(L, () => [nay[k], sp[k]], () => [c.current[k], c.same_period[k]])]),
    ['📉Tỷ lệ trả', le(L.nay, nay), ['Cùng kỳ', le(L.truoc, sp)], ['Cả năm ngoái', le(false, ly)],
        L.het === null ? ['So cùng kỳ', diem(hai(nay), hai(sp))]
            : L.het ? [`So cùng kỳ (${L.het})`, diem(hai(c.current), hai(c.same_period))] : ['So cùng kỳ', `— (${L.thieuSo ? 'thiếu số' : 'chưa đủ tháng'})`]]];
}
function choKenh(res, L) {
    const lay = (ky, k) => res.rows.find((r) => r.period === ky && r.channel_key === k);
    // Thẻ Showroom chỉ hiện khi có số
    const coThe = ([k]) => k !== 'showroom' || lay('current', k).sales || lay('same_period', k).sales;
    return KENH.filter(coThe).map(([k, ten, icon]) => {
        const nay = lay('current', k), sp = lay('same_period', k), c = () => res.meta.closed.rows.find((r) => r.channel_key === k);
        return [`${icon}${ten}`, oTien(L.nay)(nay.sales), ['Cùng kỳ', oTien(L.truoc)(sp.sales)],
            ['Tỷ lệ trả', `${L.nay ? '≈ ' : ''}${ptLe(nay.returns, nay.sales)}`],
            dongTang(L, () => [nay.sales, sp.sales], () => [c().current.sales, c().same_period.sales])];
    });
}
function choThang(res, L) {
    const { tron, toi, tong, ho } = L.thang, cua = (ky) => res.rows.filter((r) => r.period === ky);
    const nay = cua('current'), cu = cua('last_year');
    const co = tron + (toi ? 1 : 0), dangChay = toi ? `T${nay[tron].month}` : '', u = oTien(L.nay, so);
    // Tháng không hệ thống nào có số: "—" ở bảng, để trống ở biểu đồ — không phải bán 0 đồng
    const coSo = (rows, k, laNay) => rows.map((r, i) => (!r[k] && ho.includes(i) && laNay === !!L.thang.hoNay ? null : r[k]));
    const [sN, tN, sC] = [coSo(nay, 'sales', true), coSo(nay, 'returns', true), coSo(cu, 'sales', false)];
    const o = (v, f = so) => (v === null ? '—' : f(v));
    const tangTong = ho.some((i) => i < tron) ? '—' : tang(soVoi(cong(nay, 'sales', tron), cong(cu, 'sales', tron)));
    return {
        kpi: [['Lũy kế năm nay', oTien(L.nay)(cong(nay, 'sales')), `${L.thang.oNay || `${co} tháng`}${toi && !L.thang.nayTrong ? ` (${dangChay} ${toi})` : ''}`],
            tron ? [`Cùng kỳ (${L.thang.oTruoc || `${tron} tháng trọn`})`, tien(cong(cu, 'sales', tron)), `Năm nay ${tien(cong(nay, 'sales', tron))} · ${tangTong}`]
                : ['Cùng kỳ', '—', 'Chưa có tháng nào trọn để so'],
            [`Cả năm trước${ho.length && !L.thang.hoNay ? ` (12 tháng, thiếu ${ho.length})` : ''}`, tien(cong(cu, 'sales')), `Trả ${tien(cong(cu, 'returns'))}`]],
        rows: nay.map((r, i) => (i < tron
            ? [`T${r.month}`, o(sN[i]), o(sC[i]), ho.includes(i) ? '—' : tang(soVoi(r.sales, cu[i].sales)), o(tN[i])]
            : i < co ? [`${dangChay} (${toi})`, o(sN[i], u), o(sC[i]), '—', o(tN[i], u)]
                : [`T${r.month}`, '—', o(sC[i]), '—', '—'])),
        total: tron ? [tong, so(cong(nay, 'sales', tron)), so(cong(cu, 'sales', tron)), tangTong, so(cong(nay, 'returns', tron))] : null,
        nhan: nay.map((r) => `T${r.month}`),
        day: [['Năm nay', sN.map((v, i) => (i < co ? v : null))], ['Cùng kỳ', sC], ['Trả hàng', tN.map((v, i) => (i < co ? v : null))]],
        tieuDe: nay.map((r, i) => (toi && i === tron ? `${dangChay} ${toi}` : `T${r.month}`)),
        chu: nay.map((r, i) => [`Năm nay: ${i < co ? o(sN[i], tien) : '—'}`, `Cùng kỳ: ${o(sC[i], tien)}`,
            `Trả hàng: ${i < co ? o(tN[i], tien) : '—'}`]),
        cot: [nay.map((r, i) => (i < co && r.sales > 0 ? tien(r.sales) : '')), cu.map((r) => (r.sales > 0 ? tien(r.sales) : '')),
            nay.map(() => '')],
    };
}
/** Tăng trưởng của một khách: khách cũ chưa khớp thì không so; b = tên cột kỳ trước khi so thẳng. */
const tangKhach = (r, T, b) => tang(r.old_only || T.het === '' ? null : T.het ? soVoi(r.ty_closed, r.ly_closed) : soVoi(r.this_year, r[b]));
const tenKhach = (r, ...sau) => [squash(r.customer), ...(r.old_only ? ['Khách cũ, chưa khớp'] : sau)].filter(Boolean).join(' | ');
const xep = (rows, k) => rows.slice().sort((a, b) => b[k] - a[k]);
function choTangNpp(res, T) {
    const rows = xep(res.rows, 'this_year'), n = oTien(T.nay, so), t = oTien(T.truoc, so);
    const nhan = T.het ? `Tăng trưởng (${T.het})` : 'Tăng trưởng';
    const ve = T.het ? ['ty_closed', 'ly_closed'] : ['this_year', 'last_year'];
    return { head: ['NPP', `${T.nay ? '≈ ' : ''}Năm nay`, `${T.truoc ? '≈ ' : ''}Năm trước (cùng kỳ)`, nhan],
        rows: rows.map((r) => [tenKhach(r), n(r.this_year), t(r.last_year), tangKhach(r, T, 'last_year')]),
        total: [T.tong[0], n(cong(rows, 'this_year')), t(cong(rows, 'last_year')),
            T.het === '' ? '—' : tang(soVoi(cong(rows, ve[0]), cong(rows, ve[1])))] };
}
function choChiTiet(res, T, ai, tong) {
    const rows = xep(res.rows, 'this_year'), n = oTien(T.nay, so), t = oTien(T.truoc, so), dN = T.nay ? '≈ ' : '';
    const hang = (r) => [so(r.last_year), so(r.last_year * 1.2), t(r.last_year_out), n(r.this_year), n(r.total_in), n(r.total_return),
        r.total_in ? `${dN}${ptLe(r.total_return, r.total_in)}` : '—'];
    const c = Object.fromEntries(['last_year', 'last_year_out', 'this_year', 'total_in', 'total_return'].map((k) => [k, cong(rows, k)]));
    return { head: [ai, 'Năm trước', 'NT + 20%', `${T.truoc ? '≈ ' : ''}NT đi (cùng kỳ)`, `${dN}Năm nay`, `${dN}Tổng nhập`, `${dN}Tổng về`, `${dN}% Về`,
        T.het ? `Tăng trưởng (${T.het})` : 'Tăng trưởng'],
    rows: rows.map((r) => { const g = tangKhach(r, T, 'last_year_out'); return [tenKhach(r, g, g !== '—' && T.het), ...hang(r), g]; }),
    total: [tong, ...hang(c), ''] };
}
const COT_HANG = ['Mã hàng', 'Giá trị', 'Kế hoạch', '% KH', 'Thực (hộp)', 'Cả mùa trước (hộp)', 'Hộp đi', 'Thùng đi', 'Hộp về', '% Về',
    'MT', 'GT', 'MT đi', 'MT về',
    '% MT về', 'NPP đi', 'NPP về', '% NPP về'];
/** Bảng mã hàng Tết: [tên | mã, giá trị, thực, mùa trước, hộp đi] của từng dòng + dòng tổng. */
function choHangTet(res) {
    const o = (r) => [so(r.value), so(r.net_boxes), r.ly_net_boxes === null ? '—' : so(r.ly_net_boxes), so(r.boxes_out)];
    const rows = xep(res.rows, 'value');
    const c = Object.fromEntries(['value', 'net_boxes', 'ly_net_boxes', 'boxes_out'].map((k) => [k, cong(rows, k)]));
    return { rows: rows.map((r) => [`${squash(r.short_name)} | ${r.item_code}`, ...o(r)]), total: [`Tổng (${rows.length})`, ...o(c)] };
}
/** coMa: bảng có dòng nào không (bảng trống thì không giải nghĩa dấu — của nó). */
const ghiHang = (T, coMa = true) => `Cả mùa trước bán ${T.hop} hộp Hàng Tết${T.thieu ? ` (thiếu số tháng ${T.thieu})` : ''}, gồm cả mã không bán mùa này và mã cũ chưa khớp mã đang dùng, `
    + `không tính mã đang ẩn khỏi báo cáo.${coMa ? ' Dấu — : mã chưa bán mùa trước, hoặc chưa khớp với mã cũ nào.' : ''}${
        T.thangTetCu === false ? ''
        : ' Hệ thống cũ chỉ ghi số hộp đã trừ hàng trả, nên số hộp mùa trước trừ cả phần trả sau Tết trong tháng có Tết.'}${T.nayCu
        ? ' Bảng này chỉ tính hoá đơn trên ERPNext; phần của mùa này ở hệ thống cũ xem tại Lịch sử bán hàng › Sản phẩm.' : ''}`;
/** Ba dạng của bảng "so với năm trước" theo bề rộng màn. 0: từ 1140 px, đủ chữ số; 1: từ 641 px, số rút gọn; 2: điện thoại, số rút
 *  gọn, tên đứng riêng một dòng trên bốn số. */
const dangBang = (rong) => (rong <= 640 ? 2 : rong < 1140 ? 1 : 0);
/** Câu ngay trên bảng khi phần trăm không tính từ hai cột bên cạnh; số tháng như câu ghi nguồn viết tay ở LAN. */
function cauTren(L) {
    if (L.het === null) return '';
    if (!L.het) return `Chưa tính tăng trưởng vì ${L.thieuSo ? 'kỳ đem so có tháng thiếu số' : 'chưa có tháng nào trọn để so'}.`;
    return `Tăng trưởng so ${/\((\d+) tháng đã trọn\)/.exec(L.tongQuan[1])[1]} tháng đã trọn, đến hết tháng ${L.het.slice(5)}; `
        + 'dưới phần trăm là năm nay / cùng kỳ của các tháng đó.';
}
/** Bốn cột số của một bảng "so với năm trước": {head, dong(r), tong}. k, nhan: khoá và tiêu đề của số năm nay; gon: như dangBang.
 *  Tăng trưởng tính lại từ hai vế (cùng kỳ bằng 0 hay âm: không có); là của cặp tháng trọn thì hai vế ghi ngay dưới phần trăm. */
function cotNam({ compare: c, closed: d }, L, k, nhan, gon) {
    const f = gon ? tien : so, n = oTien(L.nay, f), t = oTien(L.truoc, f);
    const g = (thang, dong, cu) => {
        const ve = L.het ? dong : thang;
        return `${L.het === '' || cu || !(ve[1] > 0) ? '—' : tang(soVoi(...ve))}${L.het && dong.some(Boolean) ? ` | ${dong.map(tien).join(' / ')}` : ''}`;
    };
    return { head: [`${L.nay ? '≈ ' : ''}${nhan}`, `${L.truoc ? '≈ ' : ''}Cùng kỳ`,
        L.het ? `Tăng trưởng (${L.het})` : 'Tăng trưởng', 'Cả năm ngoái'],
    dong: (r) => [n(r[k]), t(r.same_period), g([r[k], r.same_period], [r.cur_closed, r.sp_closed], r.old_only), f(r.last_year)],
    tong: [n(c.current), t(c.same_period), g([c.current, c.same_period], [d?.current, d?.same_period]), f(c.last_year)] };
}
/** Bảng tỉnh; tỷ trọng là một cột, ở điện thoại thì đứng cạnh tên tỉnh. theo: cột sắp xếp. */
function choTinh({ rows, meta }, L, gon, theo = 'sales') {
    const c = cotNam(meta, L, 'sales', 'Doanh số', gon), le = (v) => `${L.nay ? '≈ ' : ''}${ptLe(v, meta.compare.current)}`;
    const dong = (ten, tyTrong, [nay, ...sau]) => (gon === 2 ? [ten, nay, ...sau] : [ten, nay, tyTrong, ...sau]);
    return { head: dong('Tỉnh / thành', '% tổng', c.head),
        rows: xep(rows, theo).map((r) => dong(gon === 2 ? `${r.province} ${le(r.sales)} tổng` : r.province, le(r.sales), c.dong(r))),
        total: dong(`Tổng (${rows.length})`, le(meta.compare.current), c.tong) };
}
function choNhom({ rows, meta }, L, gon) {
    const c = cotNam(meta, L, 'amount', 'Năm nay', gon);
    return { head: ['Ngành hàng', ...c.head], total: ['Tổng', ...c.tong],
        rows: xep(rows, 'amount').map((r) => [`${r.item_group}${r.old_only ? ' | Nhóm của hệ thống cũ' : ''}`, ...c.dong(r)]) };
}
/** Khách đầu của năm nay và khách đầu của cùng kỳ; dòng phụ dưới tên theo đúng thứ tự ưu tiên; không có dòng tổng. */
function choKhach({ rows, ref_rows: ngoai, meta }, L, gon) {
    const c = cotNam(meta, L, 'amount', 'Năm nay', gon);
    const phu = (r) => (r.old_only ? KHACH_CU : !r.amount ? KHACH_NGHI : ngoai.includes(r) ? KHACH_NGOAI
        : L.tongQuan && !r.same_period && !r.last_year ? KHACH_MOI : '');
    const ten = (r) => [squash(r.customer), phu(r)].filter(Boolean).join(' | ');
    return { head: ['Khách hàng', ...c.head], total: null,
        rows: xep([...rows, ...ngoai], 'amount').map((r) => [ten(r), ...c.dong(r)]) };
}
/** Các chấm trên bản đồ, theo thứ tự vẽ: [chữ khi rê chuột, ...từng dòng của ô bật]. "Khác" không có toạ độ; tỉnh năm nay chưa
 *  bán không có chấm. */
function choCham({ rows, meta }, L) {
    const dN = L.nay ? '≈ ' : '', du = (uoc, v) => (uoc ? uocTien(v) : `${so(v)} ₫`), c = cotNam(meta, L, 'sales', '');
    return rows.filter((r) => r.sales > 0 && r.province !== 'Khác').map((r) => [`${r.province}: ${dN}${tien(r.sales)}`,
        r.province, du(L.nay, r.sales), `${dN}${ptLe(r.sales, meta.compare.current)} tổng`,
        `Cùng kỳ: ${du(L.truoc, r.same_period)}`, `${c.head[2]}: ${c.dong(r)[2].split(' | ')[0]}`]);
}
const cauKhac = ([nay, truoc, chieu], het) => `${het ? `Tính đến ${het}, doanh` : 'Doanh'} số chưa rõ tỉnh (dòng Khác) chiếm ${nay} năm nay và ${truoc} cùng kỳ, `
    + `nên tăng trưởng của các tỉnh còn lại nhìn chung ${chieu} hơn thực tế.`;
const LS_TINH = 'Từng năm từ khi có số: Lịch sử bán hàng › Tỉnh thành.';
/** Các khối trong khung bảng tỉnh, từ trên xuống. xep: hoá đơn có ô tỉnh riêng nên hai hệ thống xếp tỉnh khác nhau. */
const khoiTinhCho = (L, khac = L.khac, xep = true) => [cauTren(L), '', khac && cauKhac(khac, L.het), L.tongQuan && xep && XEP_TINH, L.tongQuan && LS_TINH]
    .map((x, i) => (i === 1 ? ['bc-table-wrap', ''] : ['bc-note', x])).filter(([lop, x]) => lop === 'bc-table-wrap' || x);
const LS_KHACH = 'Mọi khách, từng năm: Lịch sử bán hàng › Khách hàng.';
/** Danh sách sản phẩm của một tab: [thứ tự, tên, "Mã cũ …", hộp năm nay, hộp cùng kỳ, nhãn tăng trưởng, "hết T11", có nút ẩn]. */
function choSanPham(res, P, laQt) {
    return res.rows.map((r, i) => {
        const g = r.old_only || P.het === '' ? null : P.het ? soVoi(r.qty_closed, r.qty_sp_closed) : soVoi(r.qty, r.qty_sp);
        return [String(i + 1), squash(r.short_name), r.old_only ? `Mã cũ ${r.item_code} — chưa khớp mã đang dùng` : '',
            oHop(P.nay)(r.qty), oHop(P.truoc)(r.qty_sp),
            tang(g), P.het && g !== null ? P.het : '', laQt && !r.old_only];
    });
}

// ─── Trình duyệt ─────────────────────────────────────────────────────────────
// Chart.js giả: chỉ giữ cấu hình, để đọc lại nhãn, dãy số và gọi hàm chú thích
const CHART_STUB = `(() => { const song = new Map();
    class Chart { constructor(el, cfg) { this.canvas = el; this.data = cfg.data; this.options = cfg.options || {}; song.set(el, this); }
    destroy() { if (song.get(this.canvas) === this) song.delete(this.canvas); } update() {} resize() {} stop() {}
    static getChart(el) { return song.get(typeof el === 'string' ? document.getElementById(el) : el); } static register() {} }
    Chart.defaults = { font: {}, plugins: {}, set() {} }; window.Chart = Chart; })();`;
// Leaflet thật, đúng bản lib/leaflet.js xin từ CDN: lấy tệp đóng sẵn trong một app cạnh repo (thư mục APPS_ROOT, như paths.py)
const con = (d) => { try { return fs.readdirSync(d).map((x) => path.join(d, x)); } catch { return []; } };
const LEAFLET = con(process.env.APPS_ROOT || path.resolve(HERE, '..', '..', '..', '..')).flatMap(con)
    .flatMap((d) => con(path.join(d, 'public'))).map((d) => path.join(d, 'vendor', 'leaflet'))
    .find((d) => con(d).some((x) => x.endsWith('leaflet.js') && fs.readFileSync(x, 'utf8').includes('Leaflet 1.9.4')));
const ANH_TRONG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=',
    'base64');   // một điểm ảnh, thay cho mảnh bản đồ
function ngoaiMang(route) {
    const u = route.request().url(), lf = /\/leaflet@1\.9\.4\/dist\/(leaflet\.(?:js|css))$/.exec(u);
    if (lf && LEAFLET) return route.fulfill({ path: path.join(LEAFLET, lf[1]) });
    if (/openstreetmap|arcgisonline/.test(u)) return route.fulfill({ contentType: 'image/png', body: ANH_TRONG });
    if (/chart\.umd/.test(u)) return route.fulfill({ contentType: 'text/javascript', body: CHART_STUB });
    if (/chartjs-plugin-datalabels/.test(u)) {
        return route.fulfill({ contentType: 'text/javascript', body: 'window.ChartDataLabels = { id: "datalabels" };' });
    }
    return route.fulfill({ status: 200, contentType: 'text/css', body: '' });   // phông chữ, biểu tượng
}
let browser;
/** Trang mới trên máy chủ base: P = {page, base, loi (lỗi JS / console / HTTP), goi (các lượt gọi API: [method, tham số]),
 *  tepCu}. rong: điện thoại rộng chừng đó. cu = [thư mục bản cũ, /mẫu tên tệp/]: tệp giao diện khớp mẫu lấy ở bản cũ, như tab mở
 *  trước deploy còn giữ chúng (tepCu: tên các tệp đã lấy). */
async function trang(base, { rong = 0, cu = null } = {}) {
    const ctx = await browser.newContext({ viewport: rong ? { width: rong, height: 844 } : { width: 1280, height: 900 },
        isMobile: rong > 0, hasTouch: rong > 0, deviceScaleFactor: 1 });
    ctx.setDefaultTimeout(30000);
    await ctx.route(/^https?:\/\/(?!127\.0\.0\.1[:/])/, ngoaiMang);
    const page = await ctx.newPage(), loi = [], goi = [], tepCu = new Set();
    if (cu) {
        const TEN = /\/(?:bc-assets\/[^/]+|assets\/bc\/bc)\/([^?]+)/;
        await ctx.route(TEN, (route) => {
            const ten = TEN.exec(route.request().url())[1];
            const tep = path.join(cu[0], 'bc', 'public', 'bc', ten);
            if (!cu[1].test(ten) || !fs.existsSync(tep)) return route.continue();
            tepCu.add(ten);
            return route.fulfill({ path: tep });
        });
    }
    page.on('pageerror', (e) => loi.push('pageerror: ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error') loi.push('console: ' + m.text()); });
    page.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('favicon.ico')) loi.push(`${r.status()} ${r.url()}`); });
    page.on('requestfailed', (r) => {
        const vi = r.failure()?.errorText || '';
        if (!/ERR_ABORTED/.test(vi)) loi.push(`${vi} ${r.url()}`);
    });
    page.on('request', (r) => {
        const m = /\/api\/method\/(bc\.api\.[\w.]+)/.exec(r.url());
        if (m) goi.push([m[1], Object.fromEntries(new URLSearchParams(r.postData() || ''))]);
        // Tệp ở /assets được giữ cả năm: địa chỉ không mang phiên bản thì sau lần cập nhật trình duyệt / CDN vẫn đưa bản cũ
        if (/\/assets\/bc\/bc\/.+\.(js|css)$/.test(r.url())) loi.push(`tệp nạp không mang phiên bản: ${r.url()}`);
    });
    return { page, base, loi, goi, tepCu };
}
/** Mở màn `man` (kèm query) và chờ khung báo "Hoàn thành". */
async function xem(P, man, query = '') {
    const { page, base } = P, dich = `#/${man}${query ? `?${query}` : ''}`;
    if (page.url().startsWith(base)) {
        await page.evaluate((h) => { document.getElementById('bc-header-status').textContent = ''; location.hash = h; }, dich);
    } else await page.goto(`${base}/bc${dich}`);
    await page.waitForFunction((t) => document.getElementById('bc-header-title')?.textContent === t
        && /^Hoàn thành/.test(document.getElementById('bc-header-status').textContent), MAN[man]);
}
/** Biểu đồ của Tổng quan vẽ sau khi khung đã báo "Hoàn thành": chờ mọi canvas trong màn có biểu đồ. */
const veXong = (page, timeout = 30000) => page.waitForFunction(
    () => [...document.querySelectorAll('#bc-view canvas')].every((c) => window.Chart?.getChart(c)), null, { timeout });
async function dong(P, tag) {
    check(`${tag} không lỗi JS / console / HTTP, tệp giao diện nào cũng mang phiên bản`, !P.loi.length, P.loi.slice(0, 5).join(' | '));
    await P.page.context().close();
}
async function goi(base, method, args = {}) {
    const r = await fetch(`${base}/api/method/${method}`, { method: 'POST', body: new URLSearchParams(args) });
    const j = await r.json();
    if (!r.ok) throw new Error(`${method} → ${r.status} ${J(j).slice(0, 300)}`);
    return j.message;
}
/** Phản hồi thật của một method, qua tay `sua` rồi mới tới màn. */
const chan = (page, method, sua) => page.route(`**/api/method/${method}`, async (route) => {
    const r = await route.fetch(), j = await r.json();
    sua(j.message);
    await route.fulfill({ response: r, json: j });
});
const API_TINH = 'bc.api.kd.get_provinces', API_NHOM = 'bc.api.kd.get_item_groups', API_KHACH = 'bc.api.kd.get_top_customers';
/** Phản hồi của ba bảng "so với năm trước", như lib/api.js gọi. */
const layBa = async (base) => ({ tinh: await goi(base, API_TINH, { hist: 1 }), nhom: await goi(base, API_NHOM, { hist: 1 }),
    khach: await goi(base, API_KHACH, { limit: 8, hist: 1 }) });
/** Mọi phản hồi của các màn, như lib/api.js gọi (hist = 1), và ảnh chụp của Thời gian thực. */
async function layApi(base) {
    const h = { hist: 1 }, d = { tq: await goi(base, 'bc.api.kd.get_summary', h), kenh: await goi(base, 'bc.api.kd.get_channels', h),
        ...await layBa(base),
        thang: await goi(base, 'bc.api.kd.get_monthly', h), tt: await goi(base, 'bc.api.live.get_snapshot', h), sp: {} };
    for (const g of ['all', 'traditional', 'tet']) d.sp[g] = await goi(base, 'bc.api.kd.get_top_products', { group: g, ...h });
    const TET = { tang: 'get_npp_growth', npp: 'get_npp_detail', mt: 'get_mt_detail', hang: 'get_items' };
    for (const [k, m] of Object.entries(TET)) d[k] = await goi(base, `bc.api.tet.${m}`, h);
    return d;
}

// ─── Đọc màn ─────────────────────────────────────────────────────────────────
const chu = (page, sel) => page.$$eval(sel, (l) => l.map((x) => x.textContent.replace(/\s+/g, ' ').trim()));
const docThe = (page, sel) => page.$$eval(`${sel} .bc-stat`, (l) => l.map((c) => {
    const sq = (x) => x.textContent.replace(/\s+/g, ' ').trim();
    const hang = [...c.querySelectorAll('.bc-stat-row')].map((r) => [...r.children].map(sq));
    return [sq(c.querySelector('.bc-stat-label')), sq(c.querySelector('.bc-stat-value')), ...hang];
}));
/** Ba ô số của Theo tháng: [nhãn, số, dòng nhỏ]. */
const docKpi = (page) => page.$$eval('#th-kpi .bc-kpi',
    (l) => l.map((k) => [...k.children].map((x) => x.textContent.replace(/\s+/g, ' ').trim())));
/** Các khối con của một khung: [lớp đầu, chữ]. */
const docKhoi = (page, sel) => page.$$eval(`${sel} > *`, (l) => l.map((x) => [x.classList[0] || '', x.textContent.replace(/\s+/g, ' ').trim()]));
/** Như docKhoi, chữ trong bảng bỏ đi (đã so riêng từng ô). */
const docKhoiNgoai = async (page, sel) => (await docKhoi(page, sel)).map(([lop, x]) => [lop, lop === 'bc-table-wrap' ? '' : x]);
/** Bảng (components/data-table.js) trong sel; ô = "chữ | dòng phụ hay nhãn". */
const docBang = (page, sel) => page.evaluate((s) => {
    const t = document.querySelector(`${s} table.bc-table`), sq = (x) => x.textContent.replace(/\s+/g, ' ').trim();
    if (!t) return null;
    const o = (td) => {
        const c = td.cloneNode(true), phu = [];
        c.querySelectorAll('.bc-sort-ico, button').forEach((x) => x.remove());
        c.querySelectorAll('div.bc-muted, .bc-badge, span.cu-nho').forEach((x) => { phu.push(sq(x)); x.remove(); });
        return [sq(c), ...phu].filter(Boolean).join(' | ');
    };
    const rows = [...t.tBodies[0].rows], tong = rows.find((r) => r.classList.contains('bc-row-total'));
    const cac = (r) => [...r.cells].map(o);
    return { head: cac(t.tHead.rows[0]), rows: rows.filter((r) => r !== tong).map(cac), total: tong ? cac(tong) : null };
}, sel);
const docBieuDo = (page, id) => page.evaluate((i) => {
    const c = window.Chart?.getChart(i);
    if (!c) return null;
    const tip = c.options.plugins.tooltip.callbacks, nhan = c.data.labels;
    return { nhan: [...nhan], day: c.data.datasets.map((d) => [d.label ?? '', [...d.data]]),
        tieuDe: nhan.map((x, k) => (tip.title ? tip.title([{ dataIndex: k, label: x }]) : x)),
        chu: nhan.map((x, k) => c.data.datasets.map((d, n) => (
            tip.label({ dataset: d, datasetIndex: n, dataIndex: k, label: x, raw: d.data[k] })))),
        cot: c.data.datasets.map((d, n) => d.data.map((v, k) => {
            const m = c.options.plugins.datalabels, x = { dataset: d, datasetIndex: n, dataIndex: k };
            return m.display(x) ? m.formatter(v, x) : ''; })) };
}, id);
/** Danh sách sản phẩm đang hiện (một trang). */
const docSp = (page) => page.$$eval('#sp-list .bc-rank-row', (l) => l.map((r) => {
    const sq = (x) => (x ? x.textContent.replace(/\s+/g, ' ').trim() : ''), nhan = r.querySelector('.bc-badge');
    const ten = r.querySelector('.bc-rank-name'), b = [...r.querySelectorAll('.bc-rank-bar b')].map(sq);
    return [sq(r.querySelector('.bc-rank-no')), sq(ten), sq(ten.parentElement.querySelector('.cu-nho')), ...b,
        sq(nhan), sq(nhan.parentElement.querySelector('.cu-nho')), !!r.querySelector('[data-hide-item]')];
}));
async function docHetSp(page) {
    const nut = () => page.$eval('#sp-list [data-sp-page="1"]:not([disabled])', (b) => { b.click(); return true; }).catch(() => false);
    const ra = await docSp(page);
    while (await nut()) ra.push(...await docSp(page));
    return ra;
}
const lienKet = (page, sel) => page.$$eval(`${sel} a`, (l) => l.map((a) => [a.getAttribute('href'), a.textContent]));
/** Một trang của bảng "so với năm trước" ĐÚNG NHƯ ĐANG HIỆN: mỗi ô mang hai dạng số, CSS chọn một → bỏ ô ẩn và chữ ẩn trong ô.
 *  Ô = "chữ | dòng phụ". */
const docTrangSo = (page, sel) => page.evaluate((s) => {
    const k = document.querySelector(`${s} .bc-table-wrap`), gon = (x) => x.replace(/\s+/g, ' ').trim();
    if (!k) return null;
    const t = k.querySelector('table'), hien = (r) => [...r.cells].filter((o) => o.getClientRects().length);
    const cac = (r) => hien(r).map((o) => o.innerText.split('\n').map(gon).filter(Boolean).join(' | '));
    const rows = [...t.tBodies[0].rows], tong = rows.find((r) => r.classList.contains('bc-row-total'));
    return { head: hien(t.tHead.rows[0]).map((o) => gon(o.firstChild.data)), rows: rows.filter((r) => r !== tong).map(cac),
        total: tong ? cac(tong) : null, trang: [...k.querySelectorAll('.bc-pager-info')].map((x) => gon(x.textContent)) };
}, sel);
/** Bấm "Trước" (-1) / "Sau" (1) của bảng; không bấm được → false. */
const lat = (page, sel, huong) => page.$eval(`${sel} [data-dt-page][data-dir="${huong}"]:not([disabled])`,
    (b) => { b.click(); return true; }).catch(() => false);
/** Cả bảng, từ trang đầu: {head, rows, total: [dòng tổng của từng trang], trang: ["Trang 1/2 · 14 dòng", …], loi}; không có bảng
 *  thì cái nào cũng rỗng. doTrang: hàm đo bố cục, chạy ở từng trang (→ loi). */
async function docSoNam(page, sel, doTrang = async () => []) {
    while (await lat(page, sel, -1));
    const ra = await docTrangSo(page, sel);
    if (!ra) return { head: [], rows: [], total: [], trang: [], loi: [] };
    Object.assign(ra, { total: [ra.total], loi: await doTrang(page, sel) });
    while (await lat(page, sel, 1)) {
        const t = await docTrangSo(page, sel);
        ra.rows.push(...t.rows); ra.total.push(t.total); ra.trang.push(...t.trang); ra.loi.push(...await doTrang(page, sel));
    }
    return ra;
}
/** Mọi chấm trên bản đồ, theo thứ tự vẽ: [chữ khi rê chuột, ...từng dòng của ô bật khi bấm]. */
const docCham = (page) => page.evaluate(() => {
    const k = document.getElementById('tt-map'), gon = (x) => x.replace(/\s+/g, ' ').trim();
    const cuoi = (sel) => [...k.querySelectorAll(sel)].pop()?.innerText || '';   // cái vừa bật; cái trước còn đang mờ dần
    return [...k.querySelectorAll('path.leaflet-interactive')].map((x) => {
        const ban = (loai) => x.dispatchEvent(new MouseEvent(loai, { bubbles: true, cancelable: true }));
        ban('mouseover');
        const chu = gon(cuoi('.leaflet-tooltip'));
        ban('mouseout');
        ban('click');
        return [chu, ...cuoi('.leaflet-popup-content').split('\n').map(gon).filter(Boolean)];
    });
});
/** (chạy trong trang) Hai vế "5,7 tỷ / 4 tỷ" dưới phần trăm của ô o: hẹp quá thì xuống dòng ở dấu /, còn số không được rời đơn vị. Trả
 *  chữ của ô khi có vế bị tách, không thì ''. */
const haiVeTach = (o) => {
    const t = o.querySelector('.cu-nho')?.firstChild, g = document.createRange(), giua = t ? t.data.indexOf('/') : -1;
    return giua > 0 && [[0, giua - 1], [giua + 2, t.data.length]].some(([a, b]) => {
        g.setStart(t, a); g.setEnd(t, b);
        return new Set([...g.getClientRects()].map((r) => Math.round(r.top))).size > 1;
    }) ? t.data : '';
};
/** Đo một bảng "so với năm trước" ở màn hẹp: không cuộn ngang, không còn nút ◀ ▶; tên trải hết hàng, đứng trên bốn số; số thẳng
 *  cột với tiêu đề, cùng một hàng và sát mép phải cột; không chữ nào tràn khỏi ô hay đè chữ khác, hai số cạnh nhau cách ít nhất 3 px; tỷ trọng
 *  (nếu có) đứng ngay sau tên; tiêu đề cột nhiều nhất hai dòng; màn từ 360 px không số nào bị tách khỏi đơn vị (riêng tăng trưởng
 *  năm chữ số: từ 412 px). Trả các câu lỗi. */
const doBangGon = (page, sel) => page.evaluate(([s, haiVe]) => {
    const haiVeTach = eval(haiVe);   // eslint-disable-line no-eval
    const k = document.querySelector(`${s} .bc-table-wrap`), cuon = k.querySelector('.bc-table-scroll'), loi = [], tatCa = [];
    const hien = (x) => x.getClientRects().length > 0, lech = (a, b) => Math.abs(a - b) > 1;
    const max = (ds, m) => Math.max(...ds.map((x) => x.r[m])), min = (ds, m) => Math.min(...ds.map((x) => x.r[m]));
    if (cuon.scrollWidth > cuon.clientWidth) loi.push(`bảng cuộn ngang ${cuon.scrollWidth} > ${cuon.clientWidth}`);
    if ([...k.querySelectorAll('.bc-scroll-btns')].some(hien)) loi.push('còn nút ◀ ▶');
    const chuCua = (o) => {   // khung của từng dòng của từng đoạn chữ đang hiện trong ô; phu: chữ nhỏ đi kèm tên
        const ra = [], d = document.createTreeWalker(o, NodeFilter.SHOW_TEXT), g = document.createRange();
        for (let t = d.nextNode(); t; t = d.nextNode()) {
            const chu = t.data.trim(), phu = !!t.parentElement.closest('.cu-nho');
            g.selectNodeContents(t);
            if (chu) [...g.getClientRects()].filter((r) => r.width > 0.5).forEach((r) => ra.push({ r, o, chu, phu }));
        }
        return ra;
    };
    const soDong = (ds) => ds.map((x) => x.r).sort((a, b) => a.top - b.top)   // khung chữ nằm dưới hẳn các khung trước: dòng mới
        .reduce(([n, day], r) => [r.top > day - 3 ? n + 1 : n, Math.max(day, r.bottom)], [0, -Infinity])[0];
    const dong = [...k.querySelectorAll('tr')].map((tr) => [...tr.cells].filter(hien));
    const cot = dong[0].map((o) => o.getBoundingClientRect());
    dong.forEach((o, hang) => {
        const ten = `"${o[0].innerText.split('\n')[0].slice(0, 24)}"`, sai = (cau) => loi.push(`${ten}: ${cau}`);
        const h = o.map((x) => x.getBoundingClientRect()), c = o.map(chuCua);
        if (o.length !== 5) { sai(`có ${o.length} ô`); return; }
        tatCa.push(...c.flat());
        c.forEach((ds, i) => {
            if (lech(h[i].left, cot[i].left) || lech(h[i].right, cot[i].right)) sai(`ô ${i} lệch cột tiêu đề`);
            if (i && ds.length && lech(max(ds, 'right'), h[i].right)) sai(`ô ${i} không sát mép phải cột`);
            const tran = ds.find((x) => x.r.left < h[i].left - 1 || x.r.right > h[i].right + 1);
            if (tran) sai(`"${tran.chu}" tràn khỏi ô`);
            if (i > 1 && min(ds, 'left') - max(c[i - 1], 'right') < 3) sai(`ô ${i} dính vào ô bên trái`);
            if (!hang && soDong(ds) > 2) sai(`tiêu đề "${ds[0].chu}" dài hơn hai dòng`);
            const tu = /\d\d\.\d{3},\d%/.test(o[i].innerText) ? 412 : 360;   // bề rộng màn mà từ đó chữ này phải nằm trên một dòng
            if (hang && i && innerWidth >= tu && soDong(ds.filter((x) => !x.phu)) > 1) sai(`"${o[i].innerText}" bị tách làm hai dòng`);
            if (hang && i && haiVeTach(o[i])) sai(`hai vế của tăng trưởng "${haiVeTach(o[i])}" xuống dòng không đúng ở dấu /`);
        });
        // Bốn số cùng một hàng: hai vế nhỏ dưới phần trăm không được kéo ba số kia xuống theo
        const dau = c.slice(1).filter((ds) => ds.length).map((ds) => Math.min(...ds.filter((x) => !x.phu).map((x) => x.r.bottom)));
        if (hang && Math.max(...dau) - Math.min(...dau) > 3) sai(`bốn số không cùng hàng ${dau.map(Math.round)}`);
        const chinh = c[0].filter((x) => !x.phu), le = c[0].find((x) => x.phu && /%$/.test(x.chu));
        const cuoi = chinh.filter((x) => x.r.bottom > max(chinh, 'bottom') - 2);   // dòng cuối của tên (tên dài thì xuống dòng)
        if (max(c[0], 'bottom') > min(c.slice(1).flat(), 'top') + 1) sai('tên không đứng riêng một dòng phía trên các số');
        if (lech(h[0].left, h[1].left) || lech(h[0].right, h[4].right)) sai('ô tên không trải hết hàng');
        if (le && (le.r.left < max(cuoi, 'right') - 1 || le.r.top > max(cuoi, 'bottom'))) sai('tỷ trọng không đứng cạnh tên');
    });
    tatCa.forEach((a, i) => tatCa.slice(i + 1).forEach((b) => {
        if (a.o !== b.o && Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left) > 0.5
            && Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top) > 1) loi.push(`"${a.chu}" đè lên "${b.chu}"`);
    }));
    return loi.slice(0, 8);
}, [sel, String(haiVeTach)]);
/** Đo một bảng "so với năm trước" ở màn từ 641 px: đủ mọi cột trong khung (không cột nào bị cắt, phải cuộn mới thấy), không số nào xuống
 *  dòng (hai vế của tăng trưởng: được, ở dấu /), không chữ nào tràn khỏi ô, tiêu đề nhiều nhất ba dòng. */
const doBangRong = (page, sel) => page.evaluate(([s, haiVe]) => {
    const haiVeTach = eval(haiVe);   // eslint-disable-line no-eval
    const k = document.querySelector(`${s} .bc-table-wrap`), cuon = k.querySelector('.bc-table-scroll'), loi = [], g = document.createRange();
    if (cuon.scrollWidth > cuon.clientWidth) loi.push(`cột bị cắt: bảng rộng ${cuon.scrollWidth}, khung ${cuon.clientWidth}`);
    k.querySelectorAll('tr').forEach((tr, hang) => [...tr.cells].forEach((o, i) => {
        const h = o.getBoundingClientRect(), d = document.createTreeWalker(o, NodeFilter.SHOW_TEXT);
        const dong = new Set();
        for (let t = d.nextNode(); t; t = d.nextNode()) {
            if (!t.data.trim() || t.parentElement.closest('.bc-sort-ico')) continue;
            g.selectNodeContents(t);
            const ds = [...g.getClientRects()].filter((r) => r.width > 0.5), tran = ds.find((r) => r.left < h.left - 1 || r.right > h.right + 1);
            if (tran) loi.push(`"${t.data.trim()}" tràn khỏi ô`);
            if (hang && i && !t.parentElement.closest('.cu-nho') && ds.length > 1) loi.push(`"${t.data.trim()}" xuống dòng`);
            ds.forEach((r) => dong.add(Math.round(r.top)));
        }
        if (!hang && dong.size > 3) loi.push(`tiêu đề "${o.innerText}" dài ${dong.size} dòng`);
        if (hang && i && haiVeTach(o)) loi.push(`hai vế của tăng trưởng "${haiVeTach(o)}" xuống dòng không đúng ở dấu /`);
    }));
    return loi.slice(0, 6);
}, [sel, String(haiVeTach)]);
/** Soát cả khung nhìn: {loi, uoc}. loi: trang cuộn ngang, phần tử vượt mép phải, chữ của phần số cũ bị cắt, số ước tính tô màu
 *  hoặc lộ tới đồng, mũi tên sai màu, dấu "—" ở dòng so sánh của thẻ không mờ, thẻ HTML trong tên bị dựng thành phần tử, khung ghi
 *  chú không có chữ nào. uoc: số lần dấu "≈" đứng trước một con số, nhãn cột hay tỷ lệ. */
const quet = (page) => page.evaluate(() => {
    const goc = document.getElementById('bc-view'), w = document.documentElement.clientWidth, loi = [];
    let uoc = 0;
    if (document.scrollingElement.scrollWidth > w) loi.push(`trang cuộn ngang ${document.scrollingElement.scrollWidth} > ${w}`);
    if (window.__xss !== undefined || goc.querySelector('img[src="x"], [onclick]')) loi.push('HTML trong tên bị dựng thành phần tử');
    const doc = document.createTreeWalker(goc, NodeFilter.SHOW_TEXT);
    for (let t = doc.nextNode(); t; t = doc.nextNode()) {
        const s = t.data.replace(/\s+/g, ' ').trim(), e = t.parentElement;
        if (/^≈ /.test(s)) uoc += 1;
        if (s.includes('≈')) {
            const [r, g, b] = getComputedStyle(e).color.match(/[\d.]+/g).map(Number);
            if ((r > 150 && g < 100 && b < 110) || (g > r + 60 && g > b + 20)) loi.push(`số ước tính tô màu: ${s}`);
            const chuThich = e.closest('[title]')?.title || '';
            if (/^≈ [\d.]{9,}$/.test(s) || /\d ₫/.test(chuThich)) loi.push(`số ước tính ghi tới đồng: ${s} ${chuThich}`);
        }
        if (/^—/.test(s) && /^(Tăng trưởng|So cùng kỳ)/.test(e.closest('.bc-stat-row')?.textContent.trim() || '')
            && getComputedStyle(e).color !== 'rgb(156, 163, 175)') loi.push(`dấu — không mờ: ${s} ${getComputedStyle(e).color}`);
        if (/^[▲▼] \d/.test(s)) {
            const lop = e.closest('.bc-up, .bc-down, .bc-badge-success, .bc-badge-danger');
            const mau = lop?.matches('.bc-up, .bc-down') ? getComputedStyle(e).color : '';
            if (mau && mau !== (lop.matches('.bc-up') ? 'rgb(5, 150, 105)' : 'rgb(220, 38, 38)')) loi.push(`tăng trưởng không tô màu: ${s} ${mau}`);
            const nguoc = /Trả về/.test(e.closest('.bc-stat')?.querySelector('.bc-stat-label')?.textContent || '');   // giảm mới là tốt
            if (!lop || lop.matches('.bc-up, .bc-badge-success') !== (s[0] === (nguoc ? '▼' : '▲'))) loi.push(`mũi tên sai màu: ${s} ${lop?.className}`);
        }
    }
    if ([...goc.querySelectorAll('.bc-note, .bc-alert')].some((e) => !e.textContent.trim())) loi.push('khung ghi chú trống');
    goc.querySelectorAll('*').forEach((e) => {
        const s = e.textContent.replace(/\s+/g, ' ').trim().slice(0, 50);
        if (s && e.matches('.cu-nho, .cu-tang, .ng-so-cu, .bc-alert, .bc-note, .bc-kpi *, .bc-stat-row *, .bc-card-sub')
            && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible') loi.push(`chữ bị cắt: ${s}`);
        const r = e.getBoundingClientRect(), khung = e.closest('.bc-table-scroll, .leaflet-container');   // khung tự cuộn, tự cắt; Chart.js giả không co biểu đồ
        if (!khung && r.width && r.right > w + 0.5 && e.tagName !== 'CANVAS') loi.push(`vượt mép phải: ${e.className || e.tagName} ${s}`);
    });
    return { loi: [...new Set(loi)], uoc };
});
/** Tăng trưởng của cặp đủ tháng ở ô tên khách (hai bảng chi tiết của Hàng Tết): cả số lẫn "hết T11" phải nằm trọn trong ô. Khách
 *  không có số để so thì chỉ có "—" ngay sau tên, tên dài che mất cũng không mất gì (cột cuối cũng ghi). */
async function soNhanKhach(page, tag) {
    const [n, cat] = await page.$$eval('#tet-npp tbody td:first-child, #tet-mt tbody td:first-child', (l) => {
        const ds = l.flatMap((td) => [...td.querySelectorAll('.bc-badge, span.cu-nho')].filter((x) => x.textContent !== '—').map((x) => [td, x]));
        return [ds.length, ds.filter(([td, x]) => x.getBoundingClientRect().right > td.getBoundingClientRect().right + 0.5)
            .map(([td, x]) => `${x.textContent} (${td.textContent.trim().slice(0, 24)}…)`)];
    });
    check(`${tag} Hàng Tết: tăng trưởng và "hết T…" dưới tên khách hiện trọn trong ô`, n > 0 && !cat.length, `${n} nhãn, bị cắt: ${cat.join(' | ')}`);
}
async function soQuet(P, tag, coUoc) {
    const q = await quet(P.page);
    check(`${tag} bố cục, màu số ước tính, mũi tên, tên có HTML đều ổn`, !q.loi.length, q.loi.join(' | '));
    if (!coUoc) check(`${tag} không có dấu "≈" nào trước một con số`, q.uoc === 0, `${q.uoc} chỗ`);
}

/** Khung "Phòng Chủ tịch" màn Thời gian thực gửi sang sơ đồ 3D (/bc_xuong của máy chủ thử là trang trống): mọi chữ, theo thứ tự hiện. */
async function docChuTich(P) {
    const { page } = P;
    await xem(P, 'thoi-gian-thuc');
    await page.locator('#lv-3d').scrollIntoViewIfNeeded();
    await page.waitForFunction(() => (document.getElementById('lv-3d')?.contentWindow?.location?.pathname || '').startsWith('/bc_xuong'));
    const z = await (await (await page.$('#lv-3d')).contentFrame()).evaluate(() => new Promise((ok, hong) => {
        window.addEventListener('message', (e) => { if (e.data?.type === 'bc-live') ok(e.data.zones.chairman); });
        parent.postMessage({ type: 'bc-3d-ready', zones: [{ id: 'chairman', title: 'Phòng Chủ tịch HĐQT' }] }, location.origin);
        setTimeout(() => hong(new Error('màn Thời gian thực không gửi số sang sơ đồ')), 10000);
    }));
    return [z.title, z.headline, ...z.tiles.map((o) => [o.label, o.value, o.tone || '', o.sub || '']), z.note];
}

// ─── So các màn của một lần xem ──────────────────────────────────────────────
let KV;   // số tính tay từ dòng trần (seed_ui_ls_kd.py ky_vong)
/** Các con số chính của máy chủ = số tính tay: ba kỳ, cặp tháng trọn, kênh, từng tháng, từng khách Hàng Tết, từng mã. */
function soMayChu(tag, d, lan) {
    const k = KV[lan], hai = (r) => [r.sales, r.returns];
    const xepO = (o) => Object.entries(o).filter(([, v]) => J(v) !== '[0,0]').sort(([a], [b]) => (a < b ? -1 : 1));
    const c = d.tq.meta.closed, ck = d.kenh.meta.closed, theoKenh = (rows) => xepO(Object.fromEntries(rows.map((r) => [r.channel_key, hai(r)])));
    same(`${tag} máy chủ = tính tay: luỹ kế và cùng kỳ của Thời gian thực`, [d.tt.fy.sales, d.tt.fy.prev], k.tong.slice(0, 2).map((x) => x[0]));
    same(`${tag} máy chủ = tính tay: ba kỳ và cặp tháng trọn của Tổng quan`, [...theoKy(d.tq), ...(c ? [c.current, c.same_period] : [])].map(hai),
        [...k.tong, ...(k.dong || [])].map((x) => x.slice(0, 2)));
    same(`${tag} máy chủ = tính tay: từng kênh`,
        ['current', 'same_period', 'last_year'].map((p) => theoKenh(d.kenh.rows.filter((r) => r.period === p))),
        k.kenh.map(xepO));
    same(`${tag} máy chủ = tính tay: cặp tháng trọn của từng kênh`, ck
        ? ['current', 'same_period'].map((p) => theoKenh(ck.rows.map((r) => ({ ...r[p], channel_key: r.channel_key }))))
        : [], (k.dongkenh || []).map(xepO));
    const thang = (p, dau) => xepO(Object.fromEntries(d.thang.rows.filter((r) => r.period === p).map((r) => {
        const n = Number(dau.slice(0, 4)) + (r.month < Number(dau.slice(5, 7)) ? 1 : 0);
        return [`${n}-${String(r.month).padStart(2, '0')}`, hai(r)];
    })));
    same(`${tag} máy chủ = tính tay: từng tháng của hai năm`,
        [thang('current', d.thang.meta.fy.fy_start), thang('last_year', d.thang.meta.fy.ly_start)], k.thang.map(xepO));
    for (const [ten, ds, dong, res] of [['NPP', k.npp, k.dongnpp, d.npp], ['siêu thị', k.mt, k.dongmt, d.mt]]) {
        const ma = [...new Set(ds.flatMap(Object.keys))].filter((m) => ds.some((x) => x[m])).sort();
        same(`${tag} máy chủ = tính tay: từng ${ten} mua Hàng Tết`, res.rows.map((r) => [r.customer_id, r.this_year, r.last_year, r.last_year_out,
            ...(dong ? [r.ty_closed, r.ly_closed] : [])]).sort((a, b) => (a[0] < b[0] ? -1 : 1)),
        ma.map((m) => [m, ...[...ds, ...(dong || [])].map((x) => x[m] || 0)]));
    }
    // Mã cũ chỉ để giữ chỗ "(không rõ)" và mã không còn hộp nào ở cả hai kỳ thì không lên danh sách
    const ma = Object.keys({ ...k.ma[0], ...k.ma[1] }).filter((m) => m !== 'cũ:(không rõ)' && (k.ma[0][m] > 0 || k.ma[1][m] > 0)).sort();
    same(`${tag} máy chủ = tính tay: số hộp mùa Tết trước của từng mã Hàng Tết đang bán`, d.hang.rows.map((r) => [r.item_code, r.ly_net_boxes]),
        d.hang.rows.map((r) => [r.item_code, k.hang[r.item_code] ?? null]));
    same(`${tag} máy chủ = tính tay: số hộp từng mã`, d.sp.all.rows
        .map((r) => [`${r.old_only ? 'cũ:' : ''}${r.item_code}`, r.qty, r.qty_sp]).sort((a, b) => (a[0] < b[0] ? -1 : 1)),
        ma.map((m) => [m, k.ma[0][m] || 0, k.ma[1][m] || 0]));
    soMayChuBa(tag, d, k, LAN[lan]);
}
/** Ba bảng "so với năm trước" của máy chủ = bán ra của từng tỉnh / nhóm / khách tính tay (mỗi kỳ một {khoá: số}): đủ dòng, đúng
 *  thứ tự, chọn đúng 8 khách đầu của mỗi năm; tổng ba kỳ và cặp tháng trọn = "Doanh số bán ra" của Tổng quan. */
function soMayChuBa(tag, { tinh, nhom, khach }, k, L) {
    const cac = (ds) => ds.map((x) => x[0]), t = `${tag} máy chủ = tính tay:`;
    // [[khoá, năm nay, cùng kỳ, cả năm ngoái, ...cặp tháng trọn]], bỏ dòng trống, xếp giảm dần theo các cột nêu rồi theo khoá
    const gop = (ky, ...cot) => [...new Set(ky.flatMap(Object.keys))].map((m) => [m, ...ky.map((x) => x[m] || 0)])
        .filter((r) => r[1] || r[2] || r[3]).sort((a, b) => {
            const i = cot.find((c) => a[c] !== b[c]);
            return i ? b[i] - a[i] : a[0] < b[0] ? -1 : 1;
        });
    const doc = (rows, khoa, nay) => rows.map((r) => [r[khoa], r[nay], r.same_period, r.last_year,
        ...(k.dong ? [r.cur_closed, r.sp_closed] : [])]);
    same(`${t} từng tỉnh`, doc(tinh.rows, 'province', 'sales'), gop(k.tinh, 1, 2));
    const ds = gop(k.nhom, 1, 2), cu = (x) => [XSS_NHOM_CU, 'Sản phẩm'].includes(x[0]);   // không ứng với nhóm nào đang dùng
    same(`${t} từng nhóm hàng, nhóm chỉ có ở hệ thống cũ đứng sau`, doc(nhom.rows, 'item_group', 'amount'),
        [...ds.filter((x) => !cu(x)), ...ds.filter(cu)]);
    same(`${tag} máy chủ: đúng các nhóm chỉ có ở hệ thống cũ được đánh dấu`,
        nhom.rows.filter((r) => r.old_only).map((r) => r.item_group), cac(ds.filter(cu)));
    const dau = gop(k.khach, 1, 2).filter((r) => r[1] > 0).slice(0, 8);
    const truoc = gop(k.khach, 2, 3).filter((r) => r[2] > 0).slice(0, 8).filter((r) => !cac(dau).includes(r[0]));
    same(`${t} 8 khách đầu năm nay`, doc(khach.rows, 'customer_id', 'amount'), dau);
    same(`${t} khách đầu cùng kỳ mà năm nay nằm ngoài`, doc(khach.ref_rows, 'customer_id', 'amount'), truoc);
    same(`${tag} máy chủ: tên khách, khách nào chỉ có ở hệ thống cũ`,
        [...khach.rows, ...khach.ref_rows].map((r) => [r.customer, r.old_only]),
        cac([...dau, ...truoc]).map((ma) => [KV['khách'][ma], ma.startsWith('ls:')]));
    const ba = cac(k.tong), dong = k.dong && cac(k.dong);
    for (const [ten, res] of [['Tỉnh thành', tinh], ['Ngành hàng', nhom], ['Top khách hàng', khach]]) {
        const { compare: c, closed: d } = res.meta;
        same(`${t} tổng ba kỳ của ${ten}`, [c.current, c.same_period, c.last_year, c.growth],
            [...ba, L.het === null ? soVoi(ba[0], ba[1]) : null]);
        same(`${t} cặp tháng trọn của ${ten}`, d ? [d.label, d.current, d.same_period, d.growth] : [],
            dong ? [L.het, ...dong, soVoi(...dong)] : []);
    }
}

/** Một biểu đồ tròn của Tổng quan. ds = [[nhãn, số]]; trống thì ô đó ghi "Chưa có doanh số". */
async function soBieuDoTron(page, tag, ten, id, ds, uoc) {
    const t = `${tag} Tổng quan:`;
    if (!ds.length) {
        same(`${t} biểu đồ ${ten} trống`, [await page.$(`#${id}`), await chu(page, `#${id}-wrap .bc-empty-title`)],
            [null, ['Chưa có doanh số']]);
        return;
    }
    const b = await docBieuDo(page, id), tong = ds.reduce((a, [, v]) => a + v, 0);
    same(`${t} biểu đồ ${ten}`, [b?.nhan, b?.day[0][1]], [ds.map(([n]) => n), ds.map(([, v]) => v)]);
    same(`${t} chú thích của biểu đồ ${ten}${uoc ? ' ghi "≈" vì là số ước tính' : ''}`, b?.chu.map(([x]) => x),
        ds.map(([n, v]) => `${n}: ${uoc ? '≈ ' : ''}${tien(v)} (${pt(tyLe(v, tong))})`));
}
/** Một bảng "so với năm trước" trong khung sel: cột, từng ô của mọi trang, dòng tổng ở trang nào cũng có, số trang (trang10: mỗi
 *  trang 10 dòng). */
async function soBangNam(page, tag, sel, w, trang10 = false) {
    const g = await docSoNam(page, sel), n = trang10 ? Math.ceil(w.rows.length / 10) : 1;
    const soTrang = n > 1 ? Array.from({ length: n }, (_, i) => `Trang ${i + 1}/${n} · ${w.rows.length} dòng`) : [];
    same(`${tag}: cột`, g.head, w.head);
    same(`${tag}: từng dòng${n > 1 ? ', cả trang sau' : ''}`, g.rows, w.rows);
    same(`${tag}: ${w.total ? '' : 'không có '}dòng tổng${n > 1 ? ' ở mọi trang' : ''}`, g.total, Array(n).fill(w.total));
    same(`${tag}: ${n > 1 ? 'số trang' : 'mọi dòng trên một trang'}`, g.trang, soTrang);
}
/** Mọi ô tiền ước tính của từng dòng (không kể dòng tổng, cột tỷ trọng) ghi chữ mờ. */
async function soUocMo(page, tag, sel) {
    const mo = await page.$$eval(`${sel} tbody tr:not(.bc-row-total) td`,
        (l) => l.filter((x) => /^≈ .*[^%]$/.test(x.innerText.trim())).map((x) => !!x.querySelector('.bc-muted')));
    check(`${tag}: mọi ô ước tính ghi chữ mờ`, mo.length > 0 && mo.every(Boolean), J(mo));
}
/** Hai bảng dưới ba biểu đồ của Tổng quan: tiêu đề, bảng, câu cuối, lối sang Lịch sử bán hàng. */
async function soHaiBang(page, tag, { nhom, khach }, L) {
    const co = L.nay || L.truoc, n = khach.rows.length, m = khach.ref_rows.length;
    const phuKhach = [n ? `${n} khách mua nhiều nhất năm nay` : 'Năm nay chưa có doanh số',
        ...(m ? [`thêm ${m} khách từng trong 8 khách mua nhiều nhất cùng kỳ năm trước`] : [])].join(', ');
    const cuoi = [co ? LECH : '', L.tongQuan ? LS_KHACH : ''].filter(Boolean).join(' ');
    for (const [sel, ten, phu, w, ghi, lien] of [
        ['#tq-ss-groups', 'Ngành hàng so với năm trước', 'Doanh số bán ra theo nhóm hàng', choNhom(nhom, L),
            nhom.rows.some((r) => r.old_only) ? GHI_NHOM_CU : '', []],
        ['#tq-ss-customers', 'Top khách hàng so với năm trước', phuKhach, choKhach(khach, L), cuoi,
            L.tongQuan ? [['#/lich-su?t=khach', 'Lịch sử bán hàng › Khách hàng']] : []]]) {
        const t = `${tag} Tổng quan › ${ten}`, tren = cauTren(L);
        same(`${t}: tiêu đề, câu trên bảng, bảng rồi câu cuối bảng`, await docKhoiNgoai(page, `${sel} .bc-card`),
            [['bc-card-head', `${ten} ${phu}`], ...(tren ? [['bc-note', tren]] : []), ['bc-table-wrap', ''], ...(ghi ? [['bc-note', ghi]] : [])]);
        await soBangNam(page, t, sel, w);
        same(`${t}: lối sang Lịch sử bán hàng`, await lienKet(page, sel), lien);
        if (co && nhom.meta.compare.same_period) await soUocMo(page, t, sel);   // số ước tính bằng 0 thì chỉ ghi "0"
    }
}

async function soTongQuan(P, tag, d, L) {
    const { page } = P;
    await xem(P, 'tong-quan');
    same(`${tag} Tổng quan: bốn thẻ`, await docThe(page, '#tq-summary'), choTongQuan(d.tq, L));
    same(`${tag} Tổng quan: thẻ từng kênh`, await docThe(page, '#tq-channels'), choKenh(d.kenh, L));
    same(`${tag} Tổng quan: câu ghi nguồn, đúng loại khung`, await docKhoi(page, '#tq-so-cu'), [L.tongQuan].filter(Boolean));
    same(`${tag} Tổng quan: ba biểu đồ cùng gồm số cũ → không còn câu "chỉ gồm hoá đơn trên ERPNext"`,
        await docKhoi(page, '#tq-co-cau'), []);
    await veXong(page);
    // Biểu đồ chỉ vẽ nhóm, khách năm nay có mua; hai bảng bên dưới mới có thêm nhóm, khách của năm trước
    const ban = (rows, ten, k) => rows.filter((r) => r[k] > 0).map((r) => [r[ten], r[k]]);
    const kenh = d.kenh.rows.filter((r) => r.period === 'current');
    await soBieuDoTron(page, tag, 'kênh', 'tq-c-channels', ban(kenh, 'channel', 'sales'), L.nay);
    await soBieuDoTron(page, tag, 'ngành hàng', 'tq-c-groups', ban(xep(d.nhom.rows, 'amount'), 'item_group', 'amount'), L.nay);
    await soBieuDoTron(page, tag, 'khách hàng', 'tq-c-customers', ban(d.khach.rows, 'customer', 'amount'), L.nay);
    await soHaiBang(page, tag, d, L);
    await soQuet(P, `${tag} Tổng quan:`, L.nay || L.truoc);
}
async function soTinhThanh(P, tag, d, L) {
    const { page } = P, t = `${tag} Tỉnh thành`, co = L.nay || L.truoc, w = choTinh(d.tinh, L);
    await xem(P, 'tinh-thanh');
    same(`${t}: câu ghi nguồn, đúng loại khung`, await docKhoi(page, '#tt-so-cu'), [L.tongQuan].filter(Boolean));
    same(`${t}: tổng và nguồn tỉnh`, await chu(page, '#tt-src'),
        [`Tổng ${oTien(L.nay)(d.tinh.meta.compare.current)} · nguồn tỉnh: custom_tỉnh`]);
    same(`${t}: chấm trên bản đồ — chữ khi rê chuột, ô bật khi bấm`, await docCham(page), choCham(d.tinh, L));
    await soQuet(P, `${t}:`, co);
    if (co) await soUocMo(page, t, '#tt-table');
    await soBangNam(page, `${t}: bảng tỉnh`, '#tt-table', w, true);
    if (w.rows.length > 10) await soQuet(P, `${t}, trang cuối của bảng:`, co);
    same(`${t}: câu trên bảng, bảng, các câu dưới bảng (dòng Khác, cách xếp tỉnh, từng năm)`, await docKhoiNgoai(page, '#tt-table'), khoiTinhCho(L));
    same(`${t}: lối sang Lịch sử bán hàng`, await lienKet(page, '#tt-table'),
        L.tongQuan ? [['#/lich-su?t=tinh', 'Lịch sử bán hàng › Tỉnh thành']] : []);
}
/** Thẻ Phòng Chủ tịch của Thời gian thực: số "Doanh số bán ra" của Tổng quan cùng lúc đó, cùng luật "≈", cặp tháng đã trọn và câu ghi
 *  chú (L.chuTich: chỉ hai kỳ của thẻ, nên có khi ngắn hơn câu ở Tổng quan). */
async function soChuTich(P, tag, d, L, lan) {
    const [nay, sp] = theoKy(d.tq), c = d.tq.meta.closed, [y, m, ngay] = lan.slice(0, 10).split('-').map(Number);
    const g = L.het === null ? soVoi(nay.sales, sp.sales) : L.het ? soVoi(c.current.sales, c.same_period.sales) : null;
    const luyKe = oTien(L.nay)(nay.sales);
    same(`${tag} Thời gian thực › Phòng Chủ tịch: số lớn, bốn ô, ghi chú`, await docChuTich(P), ['Luỹ kế năm tài chính', luyKe,
        ['Luỹ kế năm TC', luyKe, '', ''],
        [`So cùng kỳ năm trước${L.het ? ` (${L.het})` : ''}`, tang(g), g === null ? '' : g >= 0 ? 'up' : 'down',
            `Năm trước ${oTien(L.truoc)(sp.sales)}`],
        ['Luỹ kế tháng', tien(d.tt.mtd.sales), '', ''], ['Giá trị tồn thành phẩm', tien(d.tt.stock.value), '', ''],
        `Năm tài chính 1/5/${m < 5 ? y - 1 : y} → ${ngay}/${m}/${y}.${L.chuTich && ` ${L.chuTich}`}`]);
}
async function soThang(P, tag, d, L) {
    const { page } = P, w = choThang(d.thang, L);
    await xem(P, 'thang');
    same(`${tag} Theo tháng: ba ô số`, await docKpi(page), w.kpi);
    same(`${tag} Theo tháng: câu dưới tiêu đề biểu đồ`, await chu(page, '#th-sub'), [L.thang.cau]);
    const g = await docBang(page, '#th-table'), b = await docBieuDo(page, 'th-bar');
    same(`${tag} Theo tháng: cột của bảng`, g.head, ['Tháng', 'Năm nay', 'Cùng kỳ', 'Tăng trưởng', 'Trả hàng']);
    same(`${tag} Theo tháng: 12 dòng`, g.rows, w.rows);
    same(`${tag} Theo tháng: dòng tổng chỉ gồm tháng đã trọn`, [g.total], [w.total]);
    same(`${tag} Theo tháng: dãy số của biểu đồ (tháng chưa tới để trống)`, [b.nhan, ...b.day], [w.nhan, ...w.day]);
    same(`${tag} Theo tháng: tiêu đề chú thích từng cột`, b.tieuDe, w.tieuDe);
    if (L.nay) {   // tháng đang chạy là số ước tính: bảng ghi "≈" thì biểu đồ cũng phải ghi
        const i = L.thang.tron, uoc = [b.chu[i][0], b.chu[i][2], b.cot[0][i]].filter(Boolean);
        check(`${tag} Theo tháng: biểu đồ cũng ghi "≈" ở tháng đang chạy (chú thích và nhãn trên cột)`, uoc.every((x) => x.includes('≈ ')), J(uoc));
        b.chu[i] = b.chu[i].map((x) => x.replace('≈ ', ''));
        b.cot[0][i] = b.cot[0][i].replace('≈ ', '');
    }
    same(`${tag} Theo tháng: chữ chú thích và nhãn trên từng cột`, [...b.chu, ...b.cot], [...w.chu, ...w.cot]);
    await soQuet(P, `${tag} Theo tháng:`, L.nay);
}
async function soTet(P, tag, d, L) {
    const { page } = P, T = L.tet;
    await xem(P, 'tet');
    const bao = (await docKhoi(page, '#bc-view')).filter(([l]) => l === 'bc-alert').concat(await docKhoi(page, '#tet-so-cu'));
    if (T.thangTetCu === false) {
        check(`${tag} Hàng Tết: tháng có Tết (02/2026) không lấy từ hệ thống cũ → không được nói "${TET_CU}"`, !J(bao).includes(TET_CU), J(bao));
        bao.forEach((b) => { b[1] = b[1].replace(`${TET_CU} `, ''); });
    }
    same(`${tag} Hàng Tết: câu báo`, bao, T.bao.map((c) => ['bc-alert', c]));
    same(`${tag} Hàng Tết: dòng mùa dưới bốn tiêu đề`, await chu(page, '#bc-view .bc-card-sub'),
        [T.mua, `${T.mua}Cột NT + 20% = mục tiêu trong BC Settings`, T.mua, T.mua]);
    const BANG = [['NPP tăng trưởng', '#tet-growth', choTangNpp(d.tang, T)],
        ['NPP chi tiết', '#tet-npp', choChiTiet(d.npp, T, 'NPP', T.tong[0])],
        ['Siêu thị', '#tet-mt', choChiTiet(d.mt, T, 'Siêu thị', T.tong[1])]];
    for (const [ten, sel, w] of BANG) {
        const g = await docBang(page, sel);
        same(`${tag} Hàng Tết › ${ten}: cột`, g.head, w.head);
        same(`${tag} Hàng Tết › ${ten}: từng khách`, g.rows, w.rows);
        same(`${tag} Hàng Tết › ${ten}: dòng tổng`, [g.total], [w.total]);
    }
    if (T.nay || T.truoc) {
        const mo = await page.$$eval('#tet-growth td, #tet-npp td, #tet-mt td', (l) => l.filter((x) => /^≈ /.test(x.textContent.trim())
            && !x.closest('.bc-row-total')).map((x) => !!x.querySelector('.bc-muted')));
        check(`${tag} Hàng Tết: mọi ô ước tính của từng khách ghi chữ mờ`, mo.length > 0 && mo.every(Boolean), J(mo));
    }
    // Mùa trước không có số cũ nào (hop: null) thì bảng không có cột "Cả mùa trước (hộp)", cũng không có ghi chú về cột đó
    const boCot = (ds) => (T.hop === null ? ds.filter((_, i) => i !== 3) : ds), COT = COT_HANG.filter((c) => T.hop !== null || c !== 'Cả mùa trước (hộp)');
    const cot = boCot(['Mã hàng', 'Giá trị', 'Thực (hộp)', 'Cả mùa trước (hộp)', 'Hộp đi']).map((c) => COT.indexOf(c));
    const g = await docBang(page, '#tet-items'), w0 = choHangTet(d.hang), w = { rows: w0.rows.map(boCot), total: boCot(w0.total) };
    if (d.hang.rows.length) {
        same(`${tag} Hàng Tết › Mã hàng: cột`, g.head, COT);
        same(`${tag} Hàng Tết › Mã hàng: từng mã`, g.rows.map((r) => cot.map((i) => r[i])), w.rows);
        same(`${tag} Hàng Tết › Mã hàng: dòng tổng`, cot.map((i) => g.total[i]), w.total);
    } else {
        check(`${tag} Hàng Tết › Mã hàng: mùa nằm trọn ở hệ thống cũ → bảng trống`, !g
            && await page.$eval('#tet-items .bc-empty-title', (x) => x.textContent) === 'Chưa có mã Hàng Tết phát sinh');
    }
    same(`${tag} Hàng Tết › Mã hàng: ghi chú dưới bảng`, await chu(page, '#tet-items .bc-note'),
        [...(T.hop === null ? [] : [ghiHang(T, d.hang.rows.length > 0)]), 'Chưa tìm thấy cột kế hoạch trên Item — cột Kế hoạch/% KH để trống.']);
    const lien = await page.$$eval('#bc-view a', (l) => l.map((a) => [a.getAttribute('href'), a.textContent]));
    same(`${tag} Hàng Tết: lối sang Lịch sử bán hàng`, lien,
        T.nayCu ? [['#/lich-su?t=hang', 'Lịch sử bán hàng › Sản phẩm']] : []);
    if (T.het) await soNhanKhach(page, tag);
    await soQuet(P, `${tag} Hàng Tết:`, T.nay || T.truoc);
}
async function soSanPham(P, tag, d, L, laQt) {
    const { page } = P;
    await xem(P, 'san-pham');
    const nam = { ...L.sp, nay: L.nay, truoc: L.truoc, het: L.het };
    for (const [nhom, ten, S, duoi] of [['all', 'Tất cả', nam, ''], ['traditional', 'Truyền thống', nam, ' · nhóm "Hàng truyền thống"'],
        ['tet', 'Hàng Tết', L.spTet, ' · nhóm "Hàng Tết"']]) {
        if (nhom !== 'all') {
            await page.click(`[data-tabs="sp"] [data-tab-key="${nhom}"]`);
            await page.waitForSelector('#sp-sub:not(:empty)');
        }
        const w = choSanPham(d.sp[nhom], S, laQt), trang2 = w.length > 10;
        same(`${tag} Sản phẩm › ${ten}: dòng kỳ + câu nguồn`, await page.$eval('#sp-sub', (x) => x.innerHTML.split('<br>').map((s) => {
            const e = document.createElement('i'); e.innerHTML = s; return e.textContent.replace(/\s+/g, ' ').trim();
        })), [`${S.ky}${duoi}`, S.cau]);
        same(`${tag} Sản phẩm › ${ten}: số trang`, await chu(page, '#sp-list .bc-pager-info'),
            trang2 ? [`Trang 1/${Math.ceil(w.length / 10)} · ${w.length} SP`] : []);
        const co = S.nay || S.truoc;
        await soQuet(P, `${tag} Sản phẩm › ${ten}:`, co);
        same(`${tag} Sản phẩm › ${ten}: mọi dòng${trang2 ? ', cả trang sau' : ''}`, await docHetSp(page), w);
        if (trang2) await soQuet(P, `${tag} Sản phẩm › ${ten}, trang cuối:`, co);
    }
}
/** Các màn của một lần xem (Theo ngày có kịch bản riêng). tq gồm cả thẻ Phòng Chủ tịch: cùng con số. */
async function soNam(base, lan, { laQt = false, d, man = ['tq', 'tinh', 'thang', 'tet', 'sp'] } = {}) {
    const tag = `[${nhanLan(lan)}${laQt ? ', quản trị' : ''}]`, L = LAN[lan], P = await trang(base);
    if (man.includes('tq')) {
        await soTongQuan(P, tag, d, L);
        await soChuTich(P, tag, d, L, lan);
    }
    if (man.includes('tinh')) await soTinhThanh(P, tag, d, L);
    if (man.includes('thang')) await soThang(P, tag, d, L);
    if (man.includes('tet')) await soTet(P, tag, d, L);
    if (man.includes('sp')) await soSanPham(P, tag, d, L, laQt);
    await dong(P, tag);
}

// ─── Màn Theo ngày: khung số hệ thống cũ (#ng-so-cu) ─────────────────────────
const docKhung = (page) => page.evaluate(() => {
    const k = document.getElementById('ng-so-cu'), e = k.firstElementChild;
    return { lop: e?.classList[0] || '', chu: k.textContent.replace(/\s+/g, ' ').trim(), an: getComputedStyle(k).visibility !== 'visible',
        lien: [...k.querySelectorAll('a')].map((a) => [a.getAttribute('href'), a.textContent]) };
});
/** Chờ thân màn vẽ xong tháng ym ("2026-11") và khung tham chiếu đã hiện lại. */
const khungXong = (page, ym) => page.waitForFunction((t) => document.querySelector('#ng-kpi .bc-stat')
    && document.getElementById('ng-thang').value === t
    && document.getElementById('ng-so-cu').style.visibility !== 'hidden', ym);
const chonThang = (page, ym) => page.selectOption('#ng-thang', ym);
const chonKenh = (page, k) => page.selectOption('#ng-kenh', k);
const baSo = ([ban, tra]) => `Bán ra ${tien(ban)} · Trả về ${tien(tra)} · Thực bán ${tien(ban - tra)}`;
const soCuThang = (ym, k = '') => KV['tháng'][ym][k];
const cuaKenh = (k) => (k ? `, kênh ${TEN_KENH[k]}` : '');
const cungThang = (ym, k, duoi) => `Cùng tháng năm trước (${thangN(ym)}, cả tháng${cuaKenh(k)}, số hệ thống cũ): `
    + `${baSo(soCuThang(ym, k))}. ${duoi}`;
const chinhThang = (ym, k) => `Tháng ${thangN(ym)} nằm ở hệ thống cũ, chỉ có số cả tháng${cuaKenh(k)}: ${baSo(soCuThang(ym, k))}. `
    + 'Số từng ngày, khách hàng và đơn hàng bên dưới chỉ lấy từ hoá đơn trên ERPNext nên không có phần này; xem thêm ở Lịch sử bán hàng.';
const namTruoc = (ym) => `${Number(ym.slice(0, 4)) - 1}${ym.slice(4)}`;
/** "Bán ra tháng … so với tháng đó: ▲ 5,0%." từ hai số bán ra. */
const soVoiDo = (ym, ban, banCu) => `Bán ra tháng ${thangN(ym)} so với tháng đó: ${tang(soVoi(ban, banCu))}.`;
/** Số bán ra của tháng trên ERPNext, theo báo cáo ngày của chính máy chủ đó. */
const banThang = async (base, ym, k = '') => (await goi(base, 'bc.api.kd.get_daily_report',
    { year: ym.slice(0, 4), month: Number(ym.slice(5)), ...(k ? { channel: k } : {}) })).totals.sales;

async function kbKhungNgay(base) {
    const tag = '[15/12/2026 Theo ngày]', P = await trang(base), { page } = P;
    await xem(P, 'ngay');
    await khungXong(page, '2026-12');
    let k = await docKhung(page);
    same(`${tag} tháng đang chạy: số cả tháng năm trước + đến nay được bao nhiêu phần`, [k.lop, k.chu, k.lien],
        ['ng-so-cu', 'Cùng tháng năm trước (12/2025, cả tháng, số hệ thống cũ): '
            + 'Bán ra 6,2 tỷ · Trả về 124 tr · Thực bán 6,1 tỷ. Bán ra đến nay bằng 6,0% của cả tháng đó.', []]);
    // Người xem đổi tháng rồi đổi kênh: từng lần đúng tháng, đúng kênh, đúng cách so
    await chonThang(page, '2026-11');
    await khungXong(page, '2026-11');
    k = await docKhung(page);
    same(`${tag} tháng đã hết: so thẳng với cả tháng năm trước`, [k.lop, k.chu],
        ['ng-so-cu', 'Cùng tháng năm trước (11/2025, cả tháng, số hệ thống cũ): '
            + 'Bán ra 4,5 tỷ · Trả về 90 tr · Thực bán 4,4 tỷ. Bán ra tháng 11/2026 so với tháng đó: ▲ 29,7%.']);
    for (const [ma] of KENH) {
        P.goi.length = 0;
        await chonKenh(page, ma);
        await khungXong(page, '2026-11');
        const hoi = P.goi.filter(([m]) => m.endsWith('get_month_ref')).map(([, a]) => a);
        same(`${tag} tháng đã hết, kênh ${TEN_KENH[ma]}`, [(await docKhung(page)).chu, hoi],
            [cungThang('2025-11', ma, soVoiDo('2026-11', await banThang(base, '2026-11', ma), soCuThang('2025-11', ma)[0])),
                [{ year: '2026', month: '11', channel: ma }]]);
    }
    await chonKenh(page, 'mt');
    await chonThang(page, '2026-04');
    await khungXong(page, '2026-04');
    k = await docKhung(page);
    same(`${tag} chính tháng đang xem ở hệ thống cũ, kênh MT`, [k.lop, k.chu, k.lien], ['bc-alert', chinhThang('2026-04', 'mt')
        + cungThang('2025-04', 'mt', soVoiDo('2026-04', soCuThang('2026-04', 'mt')[0], soCuThang('2025-04', 'mt')[0])),
    [['#/lich-su', 'Lịch sử bán hàng']]]);
    await soQuet(P, `${tag} tháng ở hệ thống cũ:`, false);
    await chonKenh(page, '');
    await khungXong(page, '2026-04');
    same(`${tag} chính tháng đang xem ở hệ thống cũ, mọi kênh`, [(await docKhung(page)).chu], [
        'Tháng 4/2026 nằm ở hệ thống cũ, chỉ có số cả tháng: Bán ra 2,4 tỷ · Trả về 48 tr · Thực bán 2,4 tỷ. '
        + 'Số từng ngày, khách hàng và đơn hàng bên dưới chỉ lấy từ hoá đơn trên ERPNext nên không có phần này; '
        + 'xem thêm ở Lịch sử bán hàng.'
        + 'Cùng tháng năm trước (4/2025, cả tháng, số hệ thống cũ): Bán ra 2,1 tỷ · Trả về 42 tr · Thực bán 2,1 tỷ. '
        + 'Bán ra tháng 4/2026 so với tháng đó: ▲ 14,3%.']);
    await page.click('#ng-so-cu a');
    await page.waitForFunction(() => document.querySelector('#ls-kpi .bc-stat'));
    check(`${tag} bấm "Lịch sử bán hàng" trong khung → mở đúng màn`, await page.evaluate(() => location.hash) === '#/lich-su');
    // Tháng chưa tới mà cùng tháng năm trước ở hệ thống cũ: chỉ có số tham chiếu, chưa có gì để so
    await xem(P, 'ngay', 'm=2027-03');
    await page.waitForFunction(() => { const k = document.getElementById('ng-so-cu'); return k.textContent && k.style.visibility !== 'hidden'; });
    same(`${tag} tháng chưa tới: chỉ số cả tháng năm trước, không so`, [(await docKhung(page)).chu, await chu(page, '#ng-body .bc-empty-title')],
        [cungThang('2026-03', '', '').trim(), ['Tháng 3/2027 chưa bắt đầu']]);
    // Năm đầu của số cũ: 12/2022 chỉ có một dòng lẻ ghi sai ngày (9 tỷ), không phải kỳ để so
    await xem(P, 'ngay', 'm=2023-12');
    await khungXong(page, '2023-12');
    k = await docKhung(page);
    same(`${tag} cùng tháng năm trước chỉ có dòng lẻ ghi sai ngày: chỉ ghi số của chính tháng đang xem`, [k.lop, k.chu],
        ['bc-alert', chinhThang('2023-12', '')]);
    // Tháng không hệ thống nào có (chính 12/2022): khung trống, báo cáo vẫn vẽ
    await xem(P, 'ngay', 'm=2022-12');
    await khungXong(page, '2022-12');
    k = await docKhung(page);
    check(`${tag} tháng không có ở đâu: khung trống, báo cáo vẫn đủ`, k.chu === '' && !k.an
        && (await page.$$('#ng-kpi .bc-stat')).length === 4, J(k));
    await dong(P, tag);
}

/** Hôm nay là ngày cuối tháng: tháng đã trọn nên so thẳng, như màn Theo tháng cùng ngày. */
async function kbNgayCuoi(base) {
    const tag = '[31/10/2026 Theo ngày]', P = await trang(base), { page } = P;
    await xem(P, 'ngay');
    await khungXong(page, '2026-10');
    same(`${tag} ngày cuối tháng: so thẳng với cả tháng năm trước`, [(await docKhung(page)).chu],
        [cungThang('2025-10', '', 'Bán ra tháng 10/2026 so với tháng đó: ▼ 94,7%.')]);
    await dong(P, tag);
}

/** Ghi mọi khung hình mà chữ trong khung (đang hiện) không phải của tháng + kênh đang chọn trên thanh lọc — chạy trong trang. */
function canhKhung() {
    window.__sai = [];
    const kenh = { npp: 'NPP', mt: 'MT', dulich: 'Du lịch', showroom: 'Showroom', khac: 'Khác' };
    const soi = () => {
        const k = document.getElementById('ng-so-cu'), t = document.getElementById('ng-thang'), c = document.getElementById('ng-kenh');
        if (k && t && k.textContent.trim() && getComputedStyle(k).visibility === 'visible') {
            const [y, m] = t.value.split('-').map(Number), chu = k.textContent;
            const dung = chu.includes(`(${m}/${y - 1}, cả tháng${c.value ? `, kênh ${kenh[c.value]},` : ', số'}`);
            if (!dung && window.__sai.length < 5) window.__sai.push(`${t.value}/${c.value}: ${chu.trim().slice(0, 60)}`);
        }
        requestAnimationFrame(soi);
    };
    soi();
}
const LOI_500 = { status: 500, contentType: 'application/json', body: J({ exc_type: 'Exception', exception: 'Exception: hỏng thử' }) };
const CAU_500 = 'Máy chủ gặp lỗi. Thử lại sau ít phút.';
async function kbDoiNhanh(base) {
    const tag = '[15/12/2026 Theo ngày, đổi nhanh]', P = await trang(base), { page } = P, giu = [];
    await xem(P, 'ngay');
    await khungXong(page, '2026-12');
    await page.evaluate(canhKhung);
    // Giữ lại phản hồi của tháng 11 và của kênh NPP; mọi lượt khác đi thẳng
    await page.route('**/api/method/bc.api.ls.get_month_ref', (route) => {
        const a = new URLSearchParams(route.request().postData());
        if (a.get('month') === '11' || a.get('channel') === 'npp') giu.push(() => route.continue());
        else route.continue();
        return undefined;
    });
    await chonThang(page, '2026-11');
    await page.waitForFunction(() => document.querySelector('#ng-kpi .bc-stat')
        && /Tháng 11\/2026/.test(document.querySelector('#ng-body').textContent));
    check(`${tag} số cũ của tháng mới chưa về: báo cáo đã vẽ, khung của tháng trước bị che`, (await docKhung(page)).an, J(await docKhung(page)));
    await chonThang(page, '2026-10');
    await khungXong(page, '2026-10');
    const muoi = (await docKhung(page)).chu;
    check(`${tag} tháng 10 về trước tháng 11: khung là của tháng 10/2025`,
        muoi.startsWith('Cùng tháng năm trước (10/2025, cả tháng, số hệ thống cũ)'), muoi);
    await chonKenh(page, 'npp');
    for (let i = 0; i < 200 && giu.length < 2; i++) await page.waitForTimeout(50);   // báo cáo NPP đã vẽ, số cũ của NPP đang treo
    await chonKenh(page, 'khac');
    await page.waitForFunction(() => /kênh Khác/.test(document.getElementById('ng-so-cu').textContent));
    check(`${tag} đã giữ đúng hai lượt đến muộn`, giu.length === 2, giu.length);
    giu.splice(0).forEach((f) => f());
    await page.waitForTimeout(700);
    const sau = await docKhung(page);
    const muoiKhac = soVoiDo('2026-10', await banThang(base, '2026-10', 'khac'), soCuThang('2025-10', 'khac')[0]);
    same(`${tag} hai phản hồi đến muộn không đè khung đang xem`, [sau.chu, sau.an], [cungThang('2025-10', 'khac', muoiKhac), false]);
    await page.unroute('**/api/method/bc.api.ls.get_month_ref');

    // get_month_ref lỗi: khung trống, báo cáo nguyên vẹn; tháng sau hết lỗi thì khung lại có
    await page.route('**/api/method/bc.api.ls.get_month_ref', (route) => route.fulfill(LOI_500));
    await chonKenh(page, '');
    await khungXong(page, '2026-10');
    await chonThang(page, '2026-09');
    await khungXong(page, '2026-09');
    const loi = await docKhung(page), t9 = await goi(base, 'bc.api.kd.get_daily_report', { year: 2026, month: 9 });
    check(`${tag} số cũ lỗi: khung trống (không giữ chữ của tháng trước), không báo lỗi trên màn`, loi.chu === '' && !loi.an
        && !(await page.textContent('body')).includes('hỏng thử'), J(loi));
    const the = (await docThe(page, '#ng-kpi'))[0];
    check(`${tag} số cũ lỗi: báo cáo của tháng vẫn đúng số`, the[1] === tien(t9.totals.sales), J(the));
    P.loi.splice(0, P.loi.length, ...P.loi.filter((x) => !/500/.test(x)));
    await page.unroute('**/api/method/bc.api.ls.get_month_ref');
    await chonThang(page, '2026-08');
    await khungXong(page, '2026-08');
    const lai = await docKhung(page);
    check(`${tag} hết lỗi: khung có lại`, lai.chu.startsWith('Cùng tháng năm trước (8/2025, cả tháng, số hệ thống cũ): Bán ra 2,8 tỷ'),
        J(lai));
    // Chính báo cáo lỗi: khung cũng phải trống, không để số của tháng trước đứng cạnh câu báo lỗi
    await page.route('**/api/method/bc.api.kd.get_daily_report', (route) => route.fulfill(LOI_500));
    await chonThang(page, '2026-07');
    await page.waitForSelector('#ng-body .bc-empty-title');
    check(`${tag} báo cáo lỗi: khung trống`, (await docKhung(page)).chu === '', J(await docKhung(page)));
    P.loi.splice(0, P.loi.length, ...P.loi.filter((x) => !/500/.test(x)));
    same(`${tag} không khung hình nào hiện số cũ của tháng / kênh khác với thanh lọc`, await page.evaluate(() => window.__sai), []);
    await dong(P, tag);
}

/** Mốc 06/2026: tháng 5 và 6/2026 có bán ở cả hai hệ thống. Số ở khung là số cộng, đã gồm phần trên màn → phải nói rõ. */
async function kbNgayGhep(base) {
    const tag = '[15/12/2026, mốc 06/2026, Theo ngày]', P = await trang(base), { page } = P;
    await xem(P, 'ngay', 'm=2026-05');
    await khungXong(page, '2026-05');
    const k = await docKhung(page), GHEP = 'Bán ra 212 tr · Trả về 21 tr · Thực bán 191 tr';
    same(`${tag} tháng 5/2026: ghi rõ là số cộng của hai hệ thống, đã gồm các hoá đơn bên dưới`, [k.lop, k.chu], ['bc-alert',
        `Tháng 5/2026 có số ở cả hệ thống cũ và ERPNext, cộng lại cả tháng: ${GHEP}. Số từng ngày, khách hàng và đơn hàng bên dưới chỉ `
        + 'lấy từ hoá đơn trên ERPNext, đã gồm trong số cộng này; xem thêm ở Lịch sử bán hàng.'
        + 'Cùng tháng năm trước (5/2025, cả tháng, số hệ thống cũ): Bán ra 2,5 tỷ · Trả về 49,6 tr · Thực bán 2,4 tỷ. '
        + 'Bán ra tháng 5/2026 so với tháng đó: ▼ 91,4%.']);
    const the = (await docThe(page, '#ng-kpi')).slice(0, 2).map((x) => x[1]);
    same(`${tag} … và phần trên màn là phần của ERPNext (150 tr trong 212 tr)`, the, ['150 tr', '2,4 tr']);
    await xem(P, 'ngay', 'm=2027-05');
    await page.waitForFunction(() => { const x = document.getElementById('ng-so-cu'); return x.textContent && x.style.visibility !== 'hidden'; });
    same(`${tag} xem tháng 5/2027: cùng tháng năm trước ghi là số hệ thống cũ cộng ERPNext`, [(await docKhung(page)).chu],
        [`Cùng tháng năm trước (5/2026, cả tháng, số hệ thống cũ cộng ERPNext): ${GHEP}.`]);
    await dong(P, tag);
}

/** Mốc đặt ở chính tháng đang chạy: số ở khung mới tới hôm nay, nên chỉ nói bằng bao nhiêu phần của cả tháng năm trước. */
async function kbNgayDangChay(base) {
    const tag = '[10/06/2026, mốc 06/2026, Theo ngày]', P = await trang(base), { page } = P;
    await xem(P, 'ngay');
    await khungXong(page, '2026-06');
    const k = await docKhung(page);
    same(`${tag} tháng đang chạy có số ở cả hai hệ thống: cộng lại đến nay, không so thẳng với cả tháng năm trước`, [k.lop, k.chu], ['bc-alert',
        'Tháng 6/2026 có số ở cả hệ thống cũ và ERPNext, cộng lại đến nay: Bán ra 64,8 tr · Trả về 6 tr · Thực bán 58,8 tr. Số từng ngày, khách '
        + 'hàng và đơn hàng bên dưới chỉ lấy từ hoá đơn trên ERPNext, đã gồm trong số cộng này; xem thêm ở Lịch sử bán hàng.'
        + cungThang('2025-06', '', 'Bán ra đến nay bằng 2,7% của cả tháng đó.')]);
    await dong(P, tag);
}
async function kbNgayCuDangChay(base) {
    const tag = '[20/04/2026, mốc 04/2026, Theo ngày]', P = await trang(base), { page } = P;
    await xem(P, 'ngay');
    await khungXong(page, '2026-04');
    same(`${tag} tháng đang chạy chỉ có ở hệ thống cũ: cũng không so thẳng`, [(await docKhung(page)).chu], [
        chinhThang('2026-04', '').replace('chỉ có số cả tháng', 'chỉ có số theo tháng')
        + cungThang('2025-04', '', 'Bán ra đến nay bằng 114,3% của cả tháng đó.')]);
    await dong(P, tag);
}
/** Tháng đang chạy là số ước tính mà không có đồng hàng trả nào: số 0 không mang dấu "≈", ở bảng cũng như ở biểu đồ. */
async function kbThangKhongTra(base) {
    const tag = '[20/04/2026, mốc 04/2026, Theo tháng]', P = await trang(base), { page } = P;
    await chan(page, 'bc.api.kd.get_monthly',
        (m) => { m.rows.find((x) => x.period === 'current' && x.month === 4).returns = 0; });
    await xem(P, 'thang');
    const b = await docBieuDo(page, 'th-bar'), g = await docBang(page, '#th-table');
    same(`${tag} tháng đang chạy chưa có hàng trả: "0" chứ không "≈ 0" (chú thích biểu đồ, bảng); bán ra vẫn "≈"`,
        [b.chu[11][2], g.rows[11][4], b.chu[11][0]], ['Trả hàng: 0', '0', 'Năm nay: ≈ 1,6 tỷ']);
    await dong(P, tag);
}

/** Mốc đặt sớm quá: tháng không hệ thống nào có đủ số. */
async function kbNgayThieu(base) {
    const tag = '[15/04/2027, mốc 03/2026, Theo ngày]', P = await trang(base), { page } = P;
    await xem(P, 'ngay');
    await khungXong(page, '2027-04');
    const t4 = (await docKhung(page)).chu;   // để trống, hay ghi rõ là thiếu số, đều được — miễn không đem 0 ra so
    check(`${tag} tháng 4/2027: năm trước (04/2026) không hệ thống nào có → không so`,
        t4 === '' || (/Thiếu số/.test(t4) && !/[▲▼%]/.test(t4)), t4);
    await chonThang(page, '2027-03');
    await khungXong(page, '2027-03');
    same(`${tag} tháng 3/2027: năm trước là tháng cuối của số cũ`, [(await docKhung(page)).chu],
        [cungThang('2026-03', '', 'Bán ra tháng 3/2027 so với tháng đó: ▼ 40,4%.')]);
    await chonThang(page, '2026-04');
    await khungXong(page, '2026-04');
    same(`${tag} xem chính tháng 4/2026 (thiếu số ở cả hai hệ thống): nói rõ, không đem số 0 ra so`, [(await docKhung(page)).chu],
        [cungThang('2025-04', '', 'Tháng 4/2026 không hệ thống nào có đủ số nên không so được.')]);
    await dong(P, tag);
}

// ─── Kịch bản lẻ ─────────────────────────────────────────────────────────────
const tenHangTet = (page) => page.$$eval('#tet-npp tbody td:first-child, #tet-items tbody b',
    (l) => l.map((x) => (x.firstChild?.data || '').trim()));
/** Khách của hệ thống cũ có HTML trong tên (chỉ mua mùa Tết 2025, nên xem ở ngày 31/10/2026). */
async function kbTenCu(base) {
    const tag = '[31/10/2026]', P = await trang(base);
    await xem(P, 'tet');
    const ten = await tenHangTet(P.page);
    check(`${tag} Hàng Tết: khách cũ chưa khớp có HTML trong tên hiện nguyên văn`, ten.includes(XSS_KHACH_CU), J(ten));
    await dong(P, tag);
}
/** Câu về số cũ đứng ngay cạnh số mà nó nói tới; tên có HTML của dữ liệu thử có mặt thật trên màn, nguyên văn. */
async function kbViTri(base) {
    const tag = '[15/12/2026]', P = await trang(base), { page } = P;
    const canh = (sel) => page.$eval(sel, (k) => [k.previousElementSibling, k.nextElementSibling]
        .map((x) => (x.id ? `#${x.id}` : (x.querySelector('.bc-card-title') || x).textContent.trim())));
    await xem(P, 'tong-quan');
    same(`${tag} Tổng quan: câu về số cũ nằm giữa bốn thẻ và "Theo kênh"`, await canh('#tq-so-cu'), ['#tq-summary', 'Theo kênh']);
    same(`${tag} Tổng quan: hai bảng so với năm trước nằm ngay dưới ba biểu đồ`,
        await page.$$eval('.bc-grid-charts ~ *', (l) => l.filter((x) => x.textContent.trim()).map((x) => x.id || x.classList[0])),
        ['tq-ss-groups', 'tq-ss-customers', 'bc-note']);
    const moTab = async (sel) => {
        await page.click(`${sel} a`);
        await page.waitForSelector('[data-tabs="ls"] .bc-tab.bc-active');
        return [await page.evaluate(() => location.hash), ...await chu(page, '[data-tabs="ls"] .bc-tab.bc-active')];
    };
    same(`${tag} Tổng quan: bấm "Lịch sử bán hàng › Khách hàng" → đúng tab`, await moTab('#tq-ss-customers'),
        ['#/lich-su?t=khach', 'Khách hàng']);
    await xem(P, 'tinh-thanh');
    same(`${tag} Tỉnh thành: câu về số cũ nằm dưới đầu màn, trên bản đồ`, await page.$eval('#tt-so-cu', (k) => [
        k.previousElementSibling.className, k.nextElementSibling.querySelector('.bc-map').id]), ['bc-view-banner', 'tt-map']);
    same(`${tag} Tỉnh thành: bấm "Lịch sử bán hàng › Tỉnh thành" → đúng tab`, await moTab('#tt-table'),
        ['#/lich-su?t=tinh', 'Tỉnh thành']);
    await xem(P, 'thang');
    same(`${tag} Theo tháng: câu về số cũ nằm dưới tiêu đề biểu đồ, trên biểu đồ`, await page.$eval('#th-sub', (k) => [
        k.previousElementSibling.textContent,
        k.closest('.bc-card').querySelector('canvas').id]), ['Năm nay · Cùng kỳ · Trả hàng', 'th-bar']);
    await xem(P, 'ngay');
    await khungXong(page, '2026-12');
    check(`${tag} Theo ngày: khung số cũ nằm giữa thanh lọc và thân màn`, await page.$eval('#ng-so-cu', (k) => (
        k.previousElementSibling.matches('.bc-filter-bar')
        && k.nextElementSibling.id === 'ng-body')));
    await xem(P, 'tet');
    check(`${tag} Hàng Tết: câu về số cũ nằm giữa đầu màn và bảng đầu tiên`, await page.$eval('#tet-so-cu', (k) => (
        k.previousElementSibling.matches('.bc-view-banner')
        && !!k.nextElementSibling.querySelector('#tet-growth'))));
    check(`${tag} Hàng Tết: người xem không có nút ẩn mã`, !(await page.$('[data-hide-item]')));
    const ten = await tenHangTet(page);
    same(`${tag} Hàng Tết: khách và mã có HTML trong tên hiện nguyên văn`,
        [XSS_KHACH, XSS_HANG].map((x) => ten.some((t) => t.includes('<') && x.startsWith(t))),
        [true, true]);
    await xem(P, 'san-pham');
    const chuThich = [], dongMaCu = [];
    for (let i = 0; i < 2; i++) {
        chuThich.push(...await page.$$eval('#sp-list .bc-rank-name', (l) => l.map((x) => x.title)));
        dongMaCu.push(...await chu(page, '#sp-list .cu-nho'));
        if (!i) await page.click('#sp-list [data-sp-page="1"]');
    }
    same(`${tag} Sản phẩm: mã mới và mã cũ có HTML, dấu nháy trong tên hiện nguyên văn ở chú thích`,
        [XSS_HANG, XSS_MA_CU].map((x) => chuThich.includes(x)), [true, true]);
    check(`${tag} Sản phẩm: chính mã cũ có HTML cũng hiện nguyên văn`, dongMaCu.includes(`Mã cũ ${SO_MA_CU} — chưa khớp mã đang dùng`),
        J(dongMaCu));
    await dong(P, tag);
}
/** Bảng mã hàng Tết của quản trị: cột "Cả mùa trước (hộp)" chỉ có khi máy chủ có số; ẩn một mã → bảng vẽ lại, còn đủ cột và ghi chú. */
async function kbBangMa(base) {
    const tag = '[15/12/2026, quản trị, Hàng Tết › Mã hàng]', P = await trang(base), { page } = P;
    await chan(page, 'bc.api.tet.get_items', (m) => {
        m.meta.history.ly_boxes_all = null;
        m.rows.forEach((x) => { x.ly_net_boxes = null; });
    });
    await xem(P, 'tet');
    const cot = await docBang(page, '#tet-items'), ghi = await chu(page, '#tet-items .bc-note');
    same(`${tag} mùa trước không có ở số cũ: không có cột "Cả mùa trước (hộp)"`, cot.head, COT_HANG.filter((c) => c !== 'Cả mùa trước (hộp)'));
    check(`${tag} mùa trước không có ở số cũ: ghi chú không nhắc tới mùa trước`, !ghi.some((x) => /[Mm]ùa trước/.test(x)), J(ghi));
    await page.unroute('**/api/method/bc.api.tet.get_items');
    // Ẩn một mã: bộ thử trả lời thay máy chủ (dữ liệu không đổi), màn phải tải lại bảng
    page.on('dialog', (h) => h.accept('thử'));
    await page.route('**/api/method/bc.api.hidden.hide_item',
        (route) => route.fulfill({ contentType: 'application/json', body: '{"message":{}}' }));
    await page.click('#tet-items [data-hide-item]');
    await page.waitForFunction(() => /Cả mùa trước \(hộp\)/.test(document.getElementById('tet-items').textContent));
    same(`${tag} mã nào cũng có nút ẩn`, await page.$$eval('#tet-items [data-hide-item]', (l) => l.map((x) => x.dataset.hideItem)),
        xep((await goi(base, 'bc.api.tet.get_items', { hist: 1 })).rows, 'value').map((r) => r.item_code));
    same(`${tag} ẩn một mã: bảng tải lại có cột "Cả mùa trước (hộp)" và đủ ghi chú`,
        [(await docBang(page, '#tet-items')).head, (await chu(page, '#tet-items .bc-note'))[0]],
        [COT_HANG, ghiHang(LAN['2026-12-15 mốc 2026-04'].tet)]);
    await dong(P, tag);
}
/** Mảng Lịch sử bán hàng đang ẩn: người xem không còn lối nào sang đó (chữ vẫn đủ câu); quản trị vẫn có. */
async function kbAnMang(base, laQt) {
    const tag = `[mảng Lịch sử bán hàng đang ẩn, ${laQt ? 'quản trị' : 'người xem'}]`, P = await trang(base), { page } = P;
    const lien = async (sel) => (await lienKet(page, sel)).map(([href]) => href);
    for (const [man, sel, cau, href] of [['tong-quan', '#tq-ss-customers', LS_KHACH, '#/lich-su?t=khach'],
        ['tinh-thanh', '#tt-table', LS_TINH, '#/lich-su?t=tinh']]) {
        await xem(P, man);
        same(`${tag} ${MAN[man]}: câu "… Lịch sử bán hàng" đủ chữ, lối sang ${laQt ? 'còn' : 'không còn'}`,
            [(await chu(page, `${sel} .bc-note`)).pop(), await lien(sel)], [cau, laQt ? [href] : []]);
    }
    await xem(P, 'tet');
    same(`${tag} Hàng Tết › Mã hàng: ghi chú đủ câu, lối sang ${laQt ? 'còn' : 'không còn'}`,
        [(await chu(page, '#tet-items .bc-note'))[0], await lien('#bc-view')],
        [ghiHang(MUA_2026.tet, false), laQt ? ['#/lich-su?t=hang'] : []]);
    await xem(P, 'ngay', 'm=2026-04');
    await khungXong(page, '2026-04');
    const k = await docKhung(page);
    check(`${tag} Theo ngày, tháng ở hệ thống cũ: câu vẫn đủ chữ`, k.chu.includes('nên không có phần này; xem thêm ở Lịch sử bán hàng.'), k.chu);
    same(`${tag} Theo ngày, tháng ở hệ thống cũ: lối sang ${laQt ? 'còn' : 'không còn'}`, await lien('#ng-so-cu'), laQt ? ['#/lich-su'] : []);
    await dong(P, tag);
}
/** 390 px: không màn nào cuộn ngang, không chữ nào của phần số cũ bị cắt; ba bảng so với năm trước ở dạng hẹp. */
async function soDienThoai(base, lan, thangCu = '') {
    const P = await trang(base, { rong: 390 }), { page } = P, tag = `[${nhanLan(lan)}, 390px]`, d = await layBa(base);
    for (const man of ['tong-quan', 'tinh-thanh', 'thang', 'tet']) {
        await xem(P, man);
        if (HAI.includes(man)) { await soBangGon(P, tag, man, d, LAN[lan], 2); continue; }
        await soQuet(P, `${tag} ${MAN[man]}:`, true);
        const cat = await page.$$eval('#bc-view .bc-row-total td:first-child', (l) => l.filter((x) => x.scrollWidth > x.clientWidth + 1)
            .map((x) => x.textContent.trim()));
        check(`${tag} ${MAN[man]}: nhãn dòng tổng đọc được trọn chữ`, !cat.length, `bị cắt: ${cat.join(' | ')}`);
        if (man === 'tet' && LAN[lan].tet.het) await soNhanKhach(page, tag);
    }
    await xem(P, 'san-pham');
    for (const nhom of ['all', 'tet']) {
        await page.click(`[data-tabs="sp"] [data-tab-key="${nhom}"]`);
        await page.waitForSelector('#sp-sub:not(:empty)');
        await soQuet(P, `${tag} Sản phẩm › ${nhom}:`, true);
    }
    for (const ym of thangCu ? [lan.slice(0, 7), thangCu] : [lan.slice(0, 7)]) {
        await xem(P, 'ngay', `m=${ym}`);
        await khungXong(page, ym);
        await soQuet(P, `${tag} Theo ngày ${thangN(ym)}:`, true);
        const tach = await page.$$eval('#ng-so-cu b, #ng-so-cu .bc-up, #ng-so-cu .bc-down', (l) => [l.length,
            ...l.filter((x) => x.getClientRects().length > 1).map((x) => x.textContent)]);
        const trong = (await docKhung(page)).chu === '';   // năm trước không hệ thống nào có: khung trống
        check(`${tag} Theo ngày ${thangN(ym)}: không số nào bị tách khỏi đơn vị`, tach.length === 1 && (tach[0] > 0) !== trong, J(tach));
    }
    await dong(P, tag);
}

// ─── Kịch bản riêng của ba bảng "so với năm trước" ───────────────────────────
const HAI = ['tong-quan', 'tinh-thanh'];   // hai màn có các bảng đó
/** [khung, tên, bảng chờ] của các bảng trên một màn. */
const bangCua = (man, d, L, gon) => (man === 'tinh-thanh' ? [['#tt-table', 'bảng tỉnh', choTinh(d.tinh, L, gon)]]
    : [['#tq-ss-groups', 'bảng ngành hàng', choNhom(d.nhom, L, gon)],
        ['#tq-ss-customers', 'bảng khách hàng', choKhach(d.khach, L, gon)]]);
/** Đọc và đo mọi bảng của màn đang mở (chỉ bảng tỉnh phân trang). gon: như dangBang; đo bố cục từng trang, trừ khi do = false. */
async function soBangGon(P, tag, man, d, L, gon, do_ = true) {
    for (const [sel, ten, w] of bangCua(man, d, L, gon)) {
        const g = await docSoNam(P.page, sel, !do_ ? undefined : gon === 2 ? doBangGon : doBangRong);
        const soTrang = man === 'tinh-thanh' ? Math.ceil(w.rows.length / 10) : 1;
        same(`${tag} ${ten}: ${gon ? 'số rút gọn' : 'số đủ chữ số'}, chỉ một dạng`, [g.head, ...g.rows, ...g.total],
            [w.head, ...w.rows, ...Array(soTrang).fill(w.total)]);
        if (do_) same(`${tag} ${ten}: ${gon === 2 ? 'tên trên, bốn số thẳng cột ở dưới, không cuộn ngang, không chữ nào đè chữ khác' : 'không cột nào bị cắt'}`, g.loi, []);
    }
    await soQuet(P, `${tag} ${MAN[man]}:`, true);
}
/** Đổi bề rộng màn đang mở (xoay máy, kéo cửa sổ): màn không vẽ lại, chỉ CSS đổi dạng bảng. */
async function doiRong(page, w, h) {
    await page.setViewportSize({ width: w, height: h });
    await page.waitForFunction((x) => matchMedia(`(width: ${x}px)`).matches, w);
}
/** Điện thoại 390 và 360; vẽ xong mới xoay ngang rồi xoay lại; màn rộng kéo hẹp, dừng ở hai bên mốc 1140 và 640 px, rồi mở lại;
 *  sắp xếp theo mọi cột. */
async function kbDienThoai(base) {
    const d = await layBa(base), L = LAN['2026-12-15 mốc 2026-04'];
    const DOI = { 1280: [[390, 844], [1140, 900], [1139, 900], [641, 900], [640, 900], [1280, 900]], 390: [[844, 390], [390, 844]], 360: [] };
    for (const rong of [1280, 390, 360]) {
        const gon = dangBang(rong), P = await trang(base, { rong: gon ? rong : 0 }), { page } = P, tag = `[15/12/2026, ${rong}px]`;
        for (const man of HAI) {
            await xem(P, man);
            if (gon) await soBangGon(P, tag, man, d, L, gon);
            for (const [w, h] of DOI[rong]) {
                await doiRong(page, w, h);
                await soBangGon(P, `${tag} vẽ xong đổi sang ${w}px,`, man, d, L, dangBang(w));
            }
            for (const [sel, ten, w] of bangCua(man, d, L, gon)) await soSapXep(page, `${tag} ${ten}`, sel, w, gon);
        }
        await dong(P, tag);
    }
}
/** Bấm từng tiêu đề đang hiện: cột đó giảm dần, bấm lần nữa tăng dần; khách, tỉnh không có tăng trưởng đứng cuối ở cả hai chiều. Lần
 *  bấm nào cũng về trang đầu, vẫn đủ dòng và đúng bố cục. */
async function soSapXep(page, tag, sel, w, gon) {
    const DON_VI = { tỷ: 1e9, tr: 1e6, k: 1e3 }, sai = [], tap = (ds) => J(ds.map(J).sort());
    const gt = (o) => {   // "≈ 7,8 tỷ" → 7800000000 · "▼ 94,1% | 1 tỷ / 17 tỷ" → -94.1 · "—" → null
        const m = /^([≈▲▼])? ?([\d.,]+) ?(tỷ|tr|k)?%?$/.exec(o.split(' | ')[0]);
        return m && Number(m[2].replace(/\./g, '').replace(',', '.')) * (DON_VI[m[3]] || 1) * (m[1] === '▼' ? -1 : 1);
    };
    const ten = (r) => r[0].split(' | ')[0].replace(/ (≈ )?[\d.,]+% tổng$/, '');   // bỏ dòng phụ, bỏ tỷ trọng cạnh tên
    const dungSau = (i, huong, a, b) => {   // dòng b được đứng ngay sau dòng a
        if (!i) return ten(a).localeCompare(ten(b), 'vi') * huong <= 0;
        const [x, y] = [gt(a[i]), gt(b[i])];
        return x === null || y === null ? y === null : (x - y) * huong <= 0;
    };
    for (const [i, cot] of w.head.entries()) {
        for (const huong of [-1, 1]) {
            const o = page.locator(`${sel} th:visible`).nth(i);
            await (gon ? o.tap() : o.click());
            const trang1 = (await chu(page, `${sel} .bc-pager-info`)).every((x) => x.startsWith('Trang 1/'));
            const g = await docSoNam(page, sel, gon ? doBangGon : undefined);
            const dung = g.rows.every((r, k) => !k || dungSau(i, huong, g.rows[k - 1], r)) && tap(g.rows) === tap(w.rows);
            if (dung && trang1 && !g.loi.length) continue;
            sai.push(`${cot} ${huong}: ${J(g.rows.map((r) => r[i]))}${trang1 ? '' : ' không về trang 1'} ${g.loi}`);
        }
    }
    same(`${tag}: bấm tiêu đề nào cũng xếp đúng theo cột đó, giảm dần rồi tăng dần`, sai, []);
}
/** Hai màn vẽ từ phản hồi đã sửa: sua = {tinh, nhom, khach: hàm sửa một phản hồi}. Trả ba phản hồi chờ, cũng đã sửa như vậy. */
async function suaBa(P, sua) {
    const d = await layBa(P.base);
    for (const [k, api] of [['tinh', API_TINH], ['nhom', API_NHOM], ['khach', API_KHACH]]) {
        sua[k](d[k]);
        await chan(P.page, api, sua[k]);
    }
    return d;
}
const moiDong = (m) => [...m.rows, ...(m.ref_rows || [])];
/** Số to nhất bảng phải chứa nổi (gần 1.000 tỷ, có "≈"), tăng trưởng năm chữ số; tên rất dài, không có chỗ ngắt, có HTML (tỉnh,
 *  nhóm, khách); mười ba nhóm hàng: ở 360 px vẫn không đè chữ, ngành hàng không phân trang, biểu đồ gộp từ nhóm thứ tám thành
 *  "Khác". */
async function kbSoTo(base) {
    const L = LAN['2026-04-20 mốc 2026-04'], tag = '[20/04/2026, số to, tên khó, 360px]', P = await trang(base, { rong: 360 });
    const TO = 999_949_999_999, NHO = 8_099_000_000, g = soVoi(TO, NHO), hai = { same_period: TO, last_year: TO };
    const phong = (k) => (m) => {
        moiDong(m).forEach((r) => Object.assign(r, hai, { [k]: TO, cur_closed: TO, sp_closed: NHO, pct: 100 },
            { growth_closed: r.old_only ? null : g }));
        Object.assign(m.meta.compare, hai, { current: TO });
        Object.assign(m.meta.closed, { current: TO, same_period: NHO, growth: g });
        m.meta.total = TO;
    };
    const d = await suaBa(P, {
        tinh: (m) => { m.rows[1].province = XSS_TINH; phong('sales')(m); },
        nhom: (m) => {
            for (let i = 1; i < 8; i++) m.rows.push({ ...m.rows[0], item_group: `Nhóm hàng thử ${i}` });
            phong('amount')(m);
            m.rows.forEach((r, i) => { r.amount -= (m.rows.length - i) * 1e9; });   // nhóm đứng sau trong phản hồi lại bán nhiều hơn
        },
        khach: (m) => { [XSS_KHACH, TEN_DAI, TEN_LIEN].forEach((x, i) => { m.rows[i].customer = x; }); phong('amount')(m); },
    });
    for (const man of HAI) {
        await xem(P, man);
        await soBangGon(P, tag, man, d, L, 2);
        if (man === 'tinh-thanh') continue;
        const ds = xep(d.nhom.rows, 'amount').map((r) => [r.item_group, r.amount]);   // sáu nhóm ít nhất mới gộp vào "Khác"
        await soBieuDoTron(P.page, tag, 'ngành hàng, từ nhóm thứ tám gộp lại', 'tq-c-groups',
            [...ds.slice(0, 7), ['Khác', ds.slice(7).reduce((a, [, v]) => a + v, 0)]], true);
    }
    await dong(P, tag);
}
/** Tổng gần 400 tỷ, mỗi dòng gần 100 tỷ — hơn gấp đôi số thật — ở mọi bề rộng từ 641 px: không cột nào bị cắt, không số nào xuống dòng.
 *  Có và không có số cũ (không có thì cả ba cột tiền đều đủ chữ số). */
async function kbBeRong(base) {
    const TONG = 399_949_999_999, DONG = 99_949_999_999, hai = (v) => ({ same_period: v, last_year: v });
    for (const coCu of [true, false]) {
        const P = await trang(base), { page } = P, tag = `[15/12/2026, số lớn, ${coCu ? 'có' : 'không'} số hệ thống cũ]`;
        const lon = (k) => (m) => {
            moiDong(m).forEach((r) => Object.assign(r, hai(DONG), { [k]: DONG, cur_closed: DONG, sp_closed: 8_099_000_000, growth: 1134.1, growth_closed: 1134.1 }));
            Object.assign(m.meta.compare, hai(TONG), { current: TONG, growth: 1134.1 });
            Object.assign(m.meta.closed, { current: TONG, same_period: TONG });
            m.meta.total = TONG;
            if (!coCu) { delete m.meta.history; delete m.meta.closed; }
        };
        await suaBa(P, { tinh: lon('sales'), nhom: lon('amount'), khach: lon('amount') });
        for (const man of HAI) {
            await doiRong(page, 1280, 900);
            await xem(P, man);
            const sai = [];
            for (const w of [641, 700, 768, 820, 899, 900, 960, 1024, 1139, 1140, 1200, 1280]) {
                await doiRong(page, w, 900);
                for (const sel of man === 'tinh-thanh' ? ['#tt-table'] : ['#tq-ss-groups', '#tq-ss-customers']) {
                    const loi = await doBangRong(page, sel);
                    if (loi.length) sai.push(`${w}px ${sel}: ${loi.join(' · ')}`);
                }
            }
            same(`${tag} ${MAN[man]}, 641 → 1280px: không cột nào bị cắt, không số nào xuống dòng`, sai, []);
        }
        await dong(P, tag);
    }
}
/** Cùng kỳ bằng 0 mà cả năm ngoái có số (hệ thống mới bắt đầu bán sau ngày đó một năm): ba bảng vẫn có, tăng trưởng "—", không
 *  khách nào là "khách đầu cùng kỳ". */
async function kbKhongCungKy(base) {
    const tag = '[15/12/2026, cùng kỳ bằng 0]', P = await trang(base), L = LAN['2026-12-15 mốc 2026-04'];
    const bo = (m) => {
        if (m.ref_rows) m.ref_rows = [];
        m.rows.forEach((r) => Object.assign(r, { same_period: 0, sp_closed: 0, growth_closed: null }));
        m.meta.compare.same_period = 0;
        Object.assign(m.meta.closed, { same_period: 0, growth: null });
    };
    const d = await suaBa(P, { tinh: bo, nhom: bo, khach: bo });
    await xem(P, 'tong-quan');
    await soHaiBang(P.page, tag, d, L);
    await xem(P, 'tinh-thanh');
    await soBangNam(P.page, `${tag} Tỉnh thành: bảng tỉnh`, '#tt-table', choTinh(d.tinh, L), true);
    await dong(P, tag);
}
/** Số cũ chỉ có từ trong năm nay: không có số năm trước nào để so → Tổng quan không có hai bảng, bảng tỉnh giữ ba cột như trước;
 *  nhưng số năm nay vẫn là ước tính nên vẫn phải có "≈", rút gọn. */
async function kbChiNamNay(base) {
    const tag = '[20/04/2026, không có số năm trước nào]', P = await trang(base), { page } = P;
    const bo = (m) => {
        moiDong(m).forEach((r) => Object.assign(r, { same_period: 0, last_year: 0, growth: null, sp_closed: 0, growth_closed: null }));
        Object.assign(m.meta.compare, { same_period: 0, last_year: 0, growth: null });
        if (m.ref_rows) m.ref_rows = [];
    };
    const d = await suaBa(P, { tinh: bo, nhom: bo, khach: bo }), nay = d.tinh.meta.compare.current;
    await xem(P, 'tinh-thanh');
    const g = await docSoNam(page, '#tt-table');
    same(`${tag} bảng tỉnh ba cột, số ước tính có "≈"`, [g.head, ...g.rows], [['Tỉnh / thành', '≈ Doanh số', '% tổng'],
        ...xep(d.tinh.rows, 'sales').map((r) => [r.province, uocTien(r.sales), `≈ ${ptLe(r.sales, nay)}`])]);
    same(`${tag} không dòng tổng, không câu nào về tăng trưởng; tổng ở góc bảng cũng "≈"`, [g.total.filter(Boolean),
        await docKhoiNgoai(page, '#tt-table'), (await chu(page, '#tt-src')).join('')],
        [[], [['bc-table-wrap', ''], ['bc-note', LS_TINH]], `Tổng ${uocTien(nay)} · nguồn tỉnh: custom_tỉnh`]);
    await xem(P, 'tong-quan');
    same(`${tag} Tổng quan: không có hai bảng so với năm trước`, [await chu(page, '#tq-ss-groups'), await chu(page, '#tq-ss-customers')],
        [[''], ['']]);
    await dong(P, tag);
}
/** Dòng phụ dưới tên khách, đủ mọi ca, viết tay: khách của hệ thống cũ chưa khớp thì ghi vậy trước hết, dù năm nay có số hay
 *  không. */
async function kbDongPhu(base) {
    const tag = '[15/12/2026, Top khách hàng]', P = await trang(base), ten = [];
    const CA = [[0, true, KHACH_CU], [5e6, true, KHACH_CU], [0, false, KHACH_NGHI], [5e6, false, KHACH_NGOAI]];
    const DAU = [[true, 0, 0, KHACH_CU],   // khách đầu năm nay cũng có thể chỉ có ở hệ thống cũ
        [false, 0, 0, KHACH_MOI], [false, 0, 5e6, ''], [false, 5e6, 5e6, '']];
    await chan(P.page, API_KHACH, (m) => {
        DAU.forEach(([old_only, same_period, last_year], i) => Object.assign(m.rows[i], { old_only, same_period, last_year }));
        CA.forEach(([amount, old_only], i) => Object.assign(m.ref_rows[i], { amount, old_only }));
        ten.push(...[...m.rows.slice(0, 4), ...m.ref_rows.slice(0, 4)].map((r) => squash(r.customer)));
    });
    await xem(P, 'tong-quan');
    const g = await docSoNam(P.page, '#tq-ss-customers'), phu = Object.fromEntries(g.rows.map((r) => r[0].split(' | ')));
    same(`${tag} dòng phụ dưới tên, theo thứ tự ưu tiên`, ten.map((x) => phu[x] ?? ''), [...DAU.map((x) => x[3]), ...CA.map((x) => x[2])]);
    same(`${tag} mười bốn khách trên một trang, không có dòng tổng`, [g.rows.length, g.trang, g.total], [14, [], [null]]);
    await dong(P, tag);
}
/** Câu về dòng Khác theo hai vế CỦA TĂNG TRƯỞNG (đang là cặp tháng trọn), lệch từ đúng 1 điểm; một vế không có số → không câu. Câu về
 *  cách xếp tỉnh: chỉ khi hoá đơn có ô tỉnh riêng. */
async function kbKhac(base) {
    const tag = '[15/12/2026, Tỉnh thành, dòng Khác]', P = await trang(base), { page } = P;
    let ca, nguon;   // ca, của cặp tháng trọn: [dòng Khác năm nay, tổng năm nay, dòng Khác cùng kỳ, tổng cùng kỳ]; null = không có dòng Khác
    await chan(page, API_TINH, ({ rows, meta }) => {
        const k = rows.find((r) => r.province === 'Khác');
        if (ca) [k.cur_closed, meta.closed.current, k.sp_closed, meta.closed.same_period] = ca;
        else rows.splice(rows.indexOf(k), 1);
        if (nguon) meta.source = nguon;
    });
    const CA = [
        ['năm nay ít hơn → tăng trưởng nhìn cao hơn', [12, 1000, 50, 2000], ['1,2%', '2,5%', 'cao']],
        ['nhiều hơn đúng 1 điểm → có câu', [3, 100, 2, 100], ['3,0%', '2,0%', 'thấp']],
        ['lệch 0,9 điểm → không có câu', [29, 1000, 2, 100]],
        ['cùng kỳ không có số → không có câu', [3, 100, 0, 0]],
        ['năm nay không có số → không có câu', [0, 0, 3, 100]],
        ['tỉnh nào cũng rõ (không có dòng Khác) → không có câu', null],
        ['hoá đơn không có ô tỉnh, hai hệ thống cùng xếp theo tỉnh của khách → không có câu về cách xếp', null, , 'customer.territory']];
    for (const [i, [ten, so4, w, o]] of CA.entries()) {
        [ca, nguon] = [so4, o];
        await xem(P, 'tinh-thanh', `ca=${i}`);
        same(`${tag} ${ten}`, await docKhoiNgoai(page, '#tt-table'), khoiTinhCho(LAN['2026-12-15 mốc 2026-04'], w || null, !o));
    }
    await dong(P, tag);
}
/** Bản đồ bằng chuột thật (rê lên chấm thấy chữ, bấm thì bật ô) và bằng ngón tay ở 390 px: ô bật, nay dài thêm hai dòng, nằm trọn
 *  trong khung, không nằm dưới hai nút phóng to / thu nhỏ. Góc bản đồ không còn liên kết rời báo cáo (dễ chạm nhầm). */
async function kbBanDo(base) {
    const cham = choCham(await goi(base, API_TINH, { hist: 1 }), LAN['2026-12-15 mốc 2026-04']);
    for (const rong of [0, 390]) {
        const tag = `[15/12/2026, Tỉnh thành, bản đồ, ${rong || 1280}px]`, P = await trang(base, { rong }), { page } = P;
        await xem(P, 'tinh-thanh');
        await page.$eval('#tt-map', (x) => x.scrollIntoView({ block: 'center' }));
        for (const ten of ['Đà Nẵng', 'TP. Hồ Chí Minh', 'Hà Nội']) {
            const i = cham.findIndex((x) => x[1] === ten);
            await page.waitForFunction((k) => {   // bản đồ còn đang trượt theo ô bật trước: chờ hai lần đọc liền nhau cùng một chỗ
                const { left, top } = document.querySelectorAll('#tt-map path.leaflet-interactive')[k].getBoundingClientRect(), cu = window.__cho;
                window.__cho = `${k} ${left} ${top}`;
                return window.__cho === cu;
            }, i, { polling: 100 });
            const [x, y] = await diemCuaCham(page, i);
            if (rong) await page.touchscreen.tap(x, y);
            else {
                await page.mouse.move(x, y);
                same(`${tag} rê chuột lên chấm ${ten}`, (await chu(page, '.leaflet-tooltip')).slice(-1), [cham[i][0]]);
                await page.mouse.click(x, y);
            }
            const trong = await page.waitForFunction(() => {
                const [o, k, n] = ['.leaflet-popup', '#tt-map', '.leaflet-control-zoom'].map((q) => document.querySelector(q)?.getBoundingClientRect());
                return o && o.width && o.left >= k.left && o.right <= k.right && o.top >= k.top && o.bottom <= k.bottom
                    && (o.left >= n.right || o.top >= n.bottom);
            }, null, { timeout: 3000 }).then(() => true, () => false);
            const o = await page.$$eval('.leaflet-popup-content', (l) => l.map((e) => e.innerText.split('\n')));
            same(`${tag} ${rong ? 'chạm' : 'bấm'} chấm ${ten}: ô bật đủ dòng, nằm trọn trong khung bản đồ, không bị nút nào che`, [o, trong],
                [[cham[i].slice(1)], true]);
            await page.click('.leaflet-popup-close-button').catch(() => {});
            await page.waitForFunction(() => !document.querySelector('.leaflet-popup'));
        }
        same(`${tag} góc bản đồ chỉ ghi nguồn ảnh, không liên kết nào`, [await chu(page, '.leaflet-control-attribution'),
            await lienKet(page, '.leaflet-control-attribution')], [['© OpenStreetMap'], []]);
        await dong(P, tag);
    }
}
/** Một điểm trên màn đúng là của chấm thứ i (chấm khác có thể đè lên một phần). */
const diemCuaCham = (page, i) => page.evaluate((k) => {
    const c = document.querySelectorAll('#tt-map path.leaflet-interactive')[k], r = c.getBoundingClientRect();
    for (let a = 0.5; a < 1; a += 0.05) {
        for (const [p, q] of [[a, a], [1 - a, a], [a, 1 - a], [1 - a, 1 - a]]) {
            const [x, y] = [r.left + r.width * p, r.top + r.height * q];
            if (document.elementFromPoint(x, y) === c) return [x, y];
        }
    }
    return [0, 0];
}, i);
/** Phần của a không có trong b, tính cả số lần lặp. */
function hieu(a, b) {
    const con = b.slice();
    return a.filter((x) => { const i = con.indexOf(x); if (i >= 0) con.splice(i, 1); return i < 0; });
}
const boLoi = (P, mau) => P.loi.splice(0, P.loi.length, ...P.loi.filter((x) => !mau.test(x)));   // lỗi do chính kịch bản gây ra
/** Một khối lỗi hay trống thì chỉ khối đó đổi, mọi chữ mọi số khác của màn còn nguyên. */
async function kbLoiTrong(base) {
    const tag = '[15/12/2026, khối lỗi / trống]', P = await trang(base), { page } = P;
    const hong = (api) => page.route(`**/api/method/${api}`, (r) => r.fulfill(LOI_500));
    const rong = (api) => chan(page, api, (m) => {
        const { fy, source, limit } = m.meta, compare = { current: 0, same_period: 0, last_year: 0, growth: null };
        Object.assign(m, { rows: [], ...(m.ref_rows && { ref_rows: [] }), meta: { fy, source, limit, total: 0, compare } });
    });
    const thoi = async (api) => { await page.unroute(`**/api/method/${api}`); boLoi(P, /500/); };
    const doc = async (ca) => {
        await xem(P, 'tong-quan', ca);
        await veXong(page, 5000).catch(() => {});   // khung nào trống mãi thì bản đọc ghi "không vẽ"
        return docMan(page);
    };
    const du = await doc('');
    for (const [api, ten, bang, bieu] of [[API_NHOM, 'Ngành hàng', 'tq-ss-groups', 'tq-c-groups'],
        [API_KHACH, 'Top khách hàng', 'tq-ss-customers', 'tq-c-customers']]) {
        for (const [kieu, chanLai, w] of [['lỗi', hong, ['⚠️', 'Không tải được dữ liệu', CAU_500, 'Thử lại']],
            ['trống', rong, ['📭', 'Chưa có doanh số']]]) {
            await chanLai(api);
            const sau = await doc(`${bang}=${kieu === 'lỗi' ? 1 : 0}`), mat = hieu(du, sau).map((x) => x.split(' › ')[0]);
            same(`${tag} ${ten} ${kieu}: chỉ mất bảng và biểu đồ của chính nó`, [...new Set(mat)], [bang, `biểu đồ ${bieu}`]);
            same(`${tag} ${ten} ${kieu}: chỗ biểu đồ ghi rõ, không thêm gì khác`, hieu(sau, du), w.map((x) => `bc-grid › ${x}`));
            await thoi(api);
        }
    }
    // Ba khối có cùng ba kỳ nên cùng câu ghi chú: khối thẻ tổng lỗi thì bảng nào còn cũng ghi được, để có chỗ giải thích dấu "≈"
    for (const them of [API_NHOM, API_KHACH]) {
        await hong('bc.api.kd.get_summary');
        await hong(them);
        await xem(P, 'tong-quan', `loi=${them}`);
        same(`${tag} thẻ tổng và ${them === API_NHOM ? 'Ngành hàng' : 'Top khách hàng'} cùng lỗi: vẫn có câu ghi nguồn số`,
            await docKhoi(page, '#tq-so-cu'), [LAN['2026-12-15 mốc 2026-04'].tongQuan]);
        await thoi('bc.api.kd.get_summary');
        await thoi(them);
    }
    const docTinh = async () => [await chu(page, '#tt-map .bc-empty-title'), await chu(page, '#tt-table'),
        await chu(page, '#tt-so-cu'), await chu(page, '#tt-src'), (await docCham(page)).length,
        await page.$$eval('#bc-view .bc-skeleton', (l) => l.length)];   // khung chờ còn nhấp nháy
    await hong(API_TINH);
    await xem(P, 'tinh-thanh');
    same(`${tag} Tỉnh thành lỗi: báo ở khung bản đồ, không bảng, không khung chờ, không câu nào nói về số`, await docTinh(),
        [['Không tải được dữ liệu'], [''], [''], [''], 0, 0]);
    await thoi(API_TINH);
    await rong(API_TINH);
    await xem(P, 'tinh-thanh', 'trong=1');
    same(`${tag} Tỉnh thành trống: bản đồ không chấm, bảng ghi "Chưa có doanh số", không câu nào khác`, await docTinh(),
        [[], ['📭 Chưa có doanh số'], [''], ['Tổng 0 · nguồn tỉnh: custom_tỉnh'], 0, 0]);
    await thoi(API_TINH);
    // Lượt mở trước báo lỗi sau khi lượt mở sau đã vẽ xong (sang màn khác rồi quay lại, mạng chậm): không được xoá bảng, bản đồ mới
    let tha, dau = true;
    await page.route(`**/api/method/${API_TINH}`, async (r) => {
        if (!dau) { await r.continue(); return; }
        dau = false;
        await new Promise((ok) => { tha = ok; });
        await r.fulfill(LOI_500);
    });
    await page.evaluate(() => { location.hash = '#/tinh-thanh?cham=1'; });
    await page.waitForFunction(() => /Bảng tỉnh/.test(document.getElementById('bc-view').textContent));
    while (!tha) await page.waitForTimeout(20);
    await xem(P, 'thang');
    await xem(P, 'tinh-thanh', 'cham=2');
    const moi = await docTinh(), loi500 = page.waitForResponse((r) => r.status() === 500);
    tha();
    await (await loi500).finished();
    await page.waitForTimeout(100);   // đủ cho phần xử lý lỗi của lượt trước chạy
    same(`${tag} Tỉnh thành: lỗi của lượt mở trước về sau không xoá màn đang xem`, await docTinh(), moi);
    check(`${tag} Tỉnh thành: màn đang xem có bản đồ và bảng`, moi[4] > 0 && moi[1][0].length > 100, J(moi).slice(0, 200));
    await thoi(API_TINH);
    // Trang mới (thư viện chưa nạp) mà không tải được Leaflet: bảng so với năm trước vẫn đủ
    await page.route('**/dist/leaflet.js', (r) => r.abort());   // chỉ thư viện ngoài, không phải lib/leaflet.js của app
    await page.reload();
    await xem(P, 'tinh-thanh', 'ban-do=0');
    const w = choTinh(await goi(base, API_TINH, { hist: 1 }), LAN['2026-12-15 mốc 2026-04']);
    const g = await docSoNam(page, '#tt-table');
    same(`${tag} Tỉnh thành không tải được bản đồ: bảng vẫn đủ`, [await chu(page, '#tt-map .bc-empty-title'), g.head, ...g.rows],
        [['Không tải được bản đồ'], w.head, ...w.rows]);
    boLoi(P, /leaflet\.js|ERR_FAILED/);
    await dong(P, tag);
}
/** Mở màn: mỗi method đúng một lượt, có hist. Nút "Tải lại": cũng chừng ấy lượt, gửi refresh kèm hist, màn vẽ lại y như cũ. */
async function kbTaiLai(base) {
    const tag = '[15/12/2026, Tải lại]', P = await trang(base), { page } = P, KD = 'bc.api.kd.';
    const luot = () => P.goi.splice(0).filter(([m]) => m.startsWith(KD))
        .map(([m, a]) => `${m.slice(KD.length)} ${Object.entries(a).sort().map((x) => x.join('=')).join(' ')}`).sort();
    const LUOT = { 'tinh-thanh': ['get_provinces hist=1'], 'tong-quan': ['get_channels hist=1', 'get_item_groups hist=1',
        'get_summary hist=1', 'get_top_customers hist=1 limit=8'] };
    for (const [man, w] of Object.entries(LUOT)) {
        await xem(P, man);
        await veXong(page);
        same(`${tag} ${MAN[man]}: mở màn gọi đúng chừng này`, luot(), w);
        const cu = await docMan(page);
        await page.evaluate(() => { document.getElementById('bc-header-status').textContent = ''; });
        await page.click('#bc-btn-refresh');
        await page.waitForFunction(() => /^Hoàn thành/.test(document.getElementById('bc-header-status').textContent));
        await veXong(page);
        same(`${tag} ${MAN[man]}: bấm Tải lại → cũng chừng ấy lượt, refresh kèm hist`, luot(), w.map((x) => `${x} refresh=1`));
        same(`${tag} ${MAN[man]}: tải lại xong màn y như cũ`, await docMan(page), cu);
    }
    await dong(P, tag);
}

// ─── So với bản giao diện trước khi có tính năng ─────────────────────────────
/** Mọi chữ nhìn thấy trong màn, từng dòng một, rồi title và đường dẫn, có tên khối đứng trước; thêm dãy số mọi biểu đồ. */
const docMan = (page) => page.evaluate(() => {
    const gon = (s) => s.replace(/\s+/g, ' ').trim(), goc = document.getElementById('bc-view'), ra = [];
    const them = (k, d) => ra.push(`${k.id || k.classList[0]} › ${d}`);
    [...goc.children].forEach((k) => k.innerText.split('\n').map(gon).filter(Boolean).forEach((d) => them(k, d)));
    [...goc.children].forEach((k) => k.querySelectorAll('[title], a[href]')
        .forEach((x) => them(k, `${x.tagName} ${x.title} ${x.getAttribute('href') || ''}`)));
    goc.querySelectorAll('canvas').forEach((c) => {
        const b = window.Chart?.getChart(c);
        ra.push(`biểu đồ ${c.id} › ${b ? JSON.stringify([b.data.labels, b.data.datasets.map((d) => [d.label ?? '', d.data])]) : 'không vẽ'}`);
    });
    return ra;
});
/** Màn Theo tháng đọc riêng phần có luật mới (ba ô số, câu dưới tiêu đề, bảng, biểu đồ), phần còn lại như docMan. */
async function docManThang(page) {
    const ra = { kpi: await docKpi(page),
        cau: (await chu(page, '#th-sub')).join(''), bang: await docBang(page, '#th-table'), bieu: await docBieuDo(page, 'th-bar') };
    await page.evaluate(() => ['th-kpi', 'th-sub', 'th-table'].forEach((i) => { document.getElementById(i)?.remove(); }));
    ra.khac = (await docMan(page)).filter((d) => !d.startsWith('biểu đồ '));
    return ra;
}
/** Màn Tỉnh thành đọc riêng bảng (mọi trang) và các chấm trên bản đồ, phần còn lại như docMan. */
async function docManTinh(page) {
    const bang = await docSoNam(page, '#tt-table');
    await page.evaluate(() => document.querySelector('#tt-table .bc-table-wrap')?.remove());
    return { bang, khac: await docMan(page), cham: await docCham(page) };   // chấm đọc sau cùng: ô bật còn mở lại trên màn
}
/** Đọc các màn (Sản phẩm: ba tab; Theo ngày: thêm tháng 4/2026, trước khi có hệ thống mới, và một kênh) và thẻ Phòng Chủ tịch,
 *  kèm các lượt gọi API của từng màn. cu: như trang(). */
async function docNam(base, tag, { hist, cu, man = [...SAU_MAN, 'thoi-gian-thuc'] } = {}) {
    const P = await trang(base, { cu }), { page } = P, ra = {}, luot = [];
    for (const m of man) {
        const tu = P.goi.length;
        await docMotMan(P, m, ra);
        // Theo ngày có thêm khung số cũ (get_month_ref) từ bc-p12-r2; Thời gian thực tự gọi lại theo giờ
        if (!['ngay', 'thoi-gian-thuc'].includes(m)) {
            const ten = P.goi.slice(tu).map(([x]) => x).filter((x) => /^bc\.api\.(kd|tet|ls)\./.test(x));
            luot.push(`${m}: ${ten.sort().join(' ')}`);
        }
    }
    ra['lượt gọi API của từng màn'] = luot;
    if (cu) check(`${tag} đã dùng tệp giao diện cũ`, P.tepCu.size > 0);
    // Bản cũ không gửi hist; bản mới có gửi (không gửi thì cả phần so này không chứng minh được gì)
    const co = P.goi.filter(([, a]) => 'hist' in a).length;
    check(`${tag} ${hist ? 'có' : 'không'} gửi hist lên máy chủ`, hist ? co > 0 : co === 0, `${co} lượt gọi có hist`);
    await dong(P, tag);
    return ra;
}
async function docMotMan(P, m, ra) {
    const { page } = P;
    if (m === 'thoi-gian-thuc') { ra[`${m} › Phòng Chủ tịch`] = await docChuTich(P); return; }
    await xem(P, m);
    if (m === 'thang') ra[m] = await docManThang(page);
    else if (m === 'tinh-thanh') ra[m] = await docManTinh(page);
    else if (m === 'san-pham') {
        for (const nhom of ['all', 'traditional', 'tet']) {
            await page.click(`[data-tabs="sp"] [data-tab-key="${nhom}"]`);
            await page.waitForSelector('#sp-sub:not(:empty)');
            const bang = (await docHetSp(page)).map((r) => r.slice(1)).sort((a, b) => (J(a) < J(b) ? -1 : 1));
            await page.evaluate(() => document.querySelector('#sp-list .bc-rank-list')?.remove());
            // Câu SQL có sẵn chỉ xếp theo số hộp: các mã cùng số hộp đứng thứ tự nào cũng được → so theo tên, không so số thứ tự
            ra[`${m} › ${nhom}`] = [...bang.map(J), ...await docMan(page)];
        }
    } else if (m === 'ngay') {
        const cho = (ym) => page.waitForFunction((t) => document.querySelector('#ng-kpi .bc-stat')
            && (!t || document.getElementById('ng-thang').value === t)
            && document.getElementById('ng-so-cu')?.style.visibility !== 'hidden', ym);
        await veXong(page);
        await cho('');
        ra[m] = await docMan(page);
        await xem(P, 'ngay', 'm=2026-04&k=npp');
        await cho('2026-04');
        ra[`${m} › 4/2026, kênh NPP`] = await docMan(page);
    } else {
        await veXong(page);
        ra[m] = await docMan(page);
    }
}
/** Bản đọc của giao diện mới khi năm trước ĐÃ có hoá đơn trên ERPNext, bỏ đi TOÀN BỘ phần được phép thêm → phần còn lại phải y
 *  giao diện cũ. Tổng quan: hai bảng dưới ba biểu đồ. Tỉnh thành: ba cột cuối, dòng tổng, các tỉnh năm nay chưa bán, hai dòng
 *  cuối của ô bật trên bản đồ. */
function boPhanMoi(D) {
    const { bang: b, khac, cham } = D['tinh-thanh'], ba = (r) => r.slice(0, 3);
    const bang = { head: ba(b.head), rows: b.rows.filter((r) => r[1] !== '0').map(ba), total: [null] };
    return { ...D, 'tong-quan': D['tong-quan'].filter((x) => !x.startsWith('tq-ss-')),
        'tinh-thanh': { bang, khac, cham: cham.map((x) => x.slice(0, -2)) } };
}
/** Bản đọc màn Theo tháng của giao diện cũ → bản phải thấy ở giao diện mới. Đây là TOÀN BỘ chỗ được phép khác khi chưa dùng số cũ
 *  (luật "chỉ đem so các tháng đã trọn", áp dụng cả khi không có số hệ thống cũ):
 *  1. ô "Lũy kế năm nay" ghi thêm tháng đang chạy có số đến ngày nào;
 *  2. ô "Cùng kỳ (tháng)" → "Cùng kỳ (N tháng trọn)": cả hai vế và tăng trưởng chỉ gồm tháng đã trọn;
 *  3. một câu dưới tiêu đề biểu đồ khi có tháng đang chạy;
 *  4. bảng: tháng đang chạy ghi "T12 (đến 15/12)", không có tăng trưởng; tháng chưa tới là "—" thay cho 0;
 *  5. dòng tổng chỉ gồm tháng đã trọn, và có tăng trưởng;
 *  6. biểu đồ: tháng chưa tới để trống thay cho cột bằng 0; chú thích của tháng đang chạy ghi "T12 đến 15/12". */
function doiThang(b, { tron, toi, tong }) {
    const gt = (s) => Number(s.replace(/\./g, '')), co = tron + (toi ? 1 : 0), dc = toi ? b.bang.rows[tron][0] : '';
    const c = (k) => b.bang.rows.slice(0, tron).reduce((a, r) => a + gt(r[k]), 0), g = tang(soVoi(c(1), c(2)));
    return {
        kpi: [[b.kpi[0][0], b.kpi[0][1], `${b.kpi[0][2]}${toi ? ` (${dc} ${toi})` : ''}`],
            [`Cùng kỳ (${tron} tháng trọn)`, tien(c(2)), `Năm nay ${tien(c(1))} · ${g}`], b.kpi[2]],
        cau: toi ? `${dc} mới có số ${toi}, cột Cùng kỳ là cả tháng.` : '',
        bang: { head: b.bang.head, total: [tong, so(c(1)), so(c(2)), g, so(c(4))],
            rows: b.bang.rows.map((r, i) => (i < tron ? r : i < co ? [`${dc} (${toi})`, r[1], r[2], '—', r[4]] : [r[0], '—', r[2], '—', '—'])) },
        bieu: { nhan: b.bieu.nhan, day: b.bieu.day.map(([ten, ds], k) => [ten, k === 1 ? ds : ds.map((v, i) => (i < co ? v : null))]),
            tieuDe: b.bieu.tieuDe.map((t, i) => (toi && i === tron ? `${dc} ${toi}` : t)),
            chu: b.bieu.chu.map((x, i) => (i < co ? x : ['Năm nay: —', x[1], 'Trả hàng: —'])), cot: b.bieu.cot },
        khac: b.khac,
    };
}
/** Hai bản đọc giống nhau từng dòng; luat: màn Theo tháng của bản "cũ" phải qua doiThang trước. */
function soHaiBan(tag, moi, cu, luat) {
    for (const [ten, w] of Object.entries(cu)) {
        if (ten === 'tinh-thanh') {
            // Góc bản đồ nay chỉ ghi nguồn ảnh (kbBanDo kiểm): liên kết tới trang của Leaflet ở bản cũ không tính là khác
            const boLeaflet = (ds) => ds.filter((x) => !x.includes('leafletjs.com')).map((x) => x.replace('Leaflet | ', ''));
            const [g, x] = [moi[ten], w].map((d) => [[d.bang.head, ...d.bang.rows, ...d.bang.total], d.cham, boLeaflet(d.khac)]);
            ['bảng tỉnh', 'chấm, chữ và ô bật trên bản đồ', 'mọi chữ còn lại']
                .forEach((k, i) => same(`${tag} tinh-thanh: ${k}`, g[i], x[i]));
            continue;
        }
        if (ten !== 'thang') { same(`${tag} ${ten}`, moi[ten], w); continue; }
        const x = luat ? doiThang(w, luat) : w, g = moi.thang;
        for (const [k, chuK] of [['kpi', 'ba ô số'], ['cau', 'câu dưới tiêu đề biểu đồ'], ['khac', 'mọi chữ còn lại']]) {
            same(`${tag} thang: ${chuK}`, [g[k]].flat(), [x[k]].flat());
        }
        same(`${tag} thang: bảng`, [g.bang.head, ...g.bang.rows, g.bang.total], [x.bang.head, ...x.bang.rows, x.bang.total]);
        const bieu = (d) => [d.nhan, ...d.day, ...d.tieuDe, ...d.chu, ...d.cot];
        same(`${tag} thang: biểu đồ và chú thích`, bieu(g.bieu), bieu(x.bieu));
    }
}
/** Tab cũ (lib/, components/ cũ, màn mới): Thời gian thực tự xin số cũ (không qua lib/api.js) nên có luôn; hai màn riêng của tính năng. */
async function kbTabCu(base) {
    const tag = '[tab còn giữ lib/ cũ, màn mới, quản trị]', P = await trang(base), { page } = P;
    const lan = '2026-12-15 mốc 2026-04';
    await soChuTich(P, tag, { tq: await goi(base, 'bc.api.kd.get_summary', { hist: 1 }), tt: await goi(base, 'bc.api.live.get_snapshot') },
        LAN[lan], lan);
    await page.goto(`${base}/bc#/lich-su`);
    await page.waitForFunction(() => document.querySelectorAll('#ls-kpi .bc-stat').length > 0
        || document.querySelector('#bc-view .bc-empty-title'));
    check(`${tag} #/lich-su vẽ đủ ô số và bảng`, await page.evaluate(() => document.querySelectorAll('#ls-kpi .bc-stat').length >= 4
        && document.querySelectorAll('#bc-view table.bc-table tbody tr').length > 2),
    await page.$eval('#bc-view', (x) => x.textContent.slice(0, 200)));
    await page.evaluate(() => { location.hash = '#/nap-lich-su'; });
    await page.waitForFunction(() => /data-tai-trang|nl-body/.test(document.getElementById('bc-view').innerHTML));
    same(`${tag} #/nap-lich-su mời tải lại trang`, await chu(page, '#bc-view .bc-empty-title, #bc-view [data-tai-trang]'), ['Trang vừa có bản mới', 'Tải lại trang']);
    await dong(P, tag);
}
/** Trang mở giữa lúc deploy: màn mới và lib/ mới (có xin số năm trước) mà components/data-table.js, shell.css còn cũ → có cột
 *  mới, ở dạng bảng cuộn ngang như mọi bảng khác; mỗi ô vẫn chỉ một dạng số (đủ chữ số), trang không tràn. */
const kbCssCu = (goc) => async function kbCssCu(base) {
    const d = await layBa(base), L = LAN['2026-12-15 mốc 2026-04'], TEP = ['components/data-table.js', 'shell.css'];
    for (const rong of [0, 390]) {
        const P = await trang(base, { rong, cu: [goc, new RegExp(`^(${TEP.join('|')})$`)] });
        const tag = `[15/12/2026, shell.css + data-table.js cũ, ${rong || 1280}px]`;
        for (const man of HAI) {
            await xem(P, man);
            await soBangGon(P, tag, man, d, L, 0, false);
            if (!rong) continue;
            const cuon = await P.page.$$eval('#bc-view .bc-table-scroll', (l) => l.map((x) => x.scrollWidth > x.clientWidth));
            same(`${tag} ${MAN[man]}: bảng cuộn ngang trong khung của nó`, cuon, bangCua(man, d, L).map(() => true));
        }
        same(`${tag} đã dùng đúng hai tệp cũ`, [...P.tepCu].sort(), TEP);
        await dong(P, tag);
    }
};

// ─── Chạy ────────────────────────────────────────────────────────────────────
const nhanLan = (lan) => lan.replace(/^(\d+)-(\d+)-(\d+)/, '$3/$2/$1').replace(/ mốc (\d+)-(\d+)/, ', mốc $2/$1');
const PY = ['-B', 'seed_ui_ls_kd.py'], mayChu = new Set();
function moiTruong(db, { vai, goc, lib } = {}) {
    const e = { ...process.env, BC_TEST_DB: db, BC_APP_ROOT: ROOT, PYTHONDONTWRITEBYTECODE: '1',
        BC_UI_USER: vai || '', BC_UI_GOC: goc || '', BC_OLD_PUBLIC: lib || '' };
    if (!lib) delete e.BC_OLD_PUBLIC;
    return e;
}
/** Chạy một lệnh của tệp seed, chờ xong. */
const gieo = (db, ...lenh) => new Promise((ok, hong) => {
    const p = spawn('python3', [...PY, ...lenh], { cwd: HERE, env: moiTruong(db), stdio: ['ignore', 'pipe', 'pipe'] });
    let ra = '';
    p.stdout.on('data', (x) => { ra += x; });
    p.stderr.on('data', (x) => { ra += x; });
    p.on('exit', (ma) => (ma === 0 ? ok(ra)
        : hong(new Error(`seed_ui_ls_kd.py ${lenh.join(' ')} hỏng: ${ra.trim().split('\n').slice(-6).join(' | ')}`))));
});
/** Seed cả thế giới thử (số cũ đang bật) và lấy số tính tay. */
async function gieoDu(db) {
    const tep = path.join(TAM, `${db}.json`);
    await gieo(db, 'seed', tep);
    KV = JSON.parse(fs.readFileSync(tep, 'utf8'));   // hai DB cùng dữ liệu nên cùng số
}
/** Mở máy chủ của `viec` trên cổng, chờ nó in địa chỉ. */
function moMayChu(cong, db, viec) {
    const p = spawn('python3', [...PY, 'serve', cong, viec.ngay], { cwd: HERE, env: moiTruong(db, viec), stdio: ['ignore', 'pipe', 'pipe'] });
    mayChu.add(p);
    return new Promise((ok, hong) => {
        let ra = '', loi = '';
        p.stderr.on('data', (x) => { loi = (loi + x).slice(-2000); });
        p.stdout.on('data', (x) => { ra += x; if (/http:\/\/\S+/.test(ra)) ok(p); });
        p.on('exit', (ma) => hong(new Error(`máy chủ cổng ${cong} dừng (mã ${ma}): ${loi || ra}`)));
    });
}
const dungMayChu = (p) => new Promise((ok) => {
    mayChu.delete(p);
    if (p.exitCode !== null || p.signalCode) { ok(); return; }
    p.removeAllListeners('exit');
    p.on('exit', ok);
    p.kill();
});
/** Một bước (một cấu hình của DB): mỗi việc {ngay, vai, goc, lib, lam: [(base) => …]} có máy chủ riêng; mỗi cổng làm một việc một lúc. */
async function buoc(db, cong, viec) {
    const hang = viec.slice();
    await Promise.all(cong.map(async (c) => {
        for (let v = hang.shift(); v; v = hang.shift()) {
            const p = await moMayChu(c, db, v);
            for (const f of v.lam) {
                const ten = `[${v.ngay}${v.vai ? ', quản trị' : ''}] kịch bản ${f.name || f.ten || ''} chạy đến cuối`;
                await f(`http://127.0.0.1:${c}`).catch((e) => check(ten, false, loiNgan(e)));
            }
            await dungMayChu(p);
        }
    }));
}
/** Một lần xem: đối chiếu máy chủ với số tính tay rồi so các màn với phản hồi của máy chủ. */
const xemLan = (lan, tuy = {}) => async function xemMotLan(base) {
    const d = await layApi(base);
    soMayChu(`[${nhanLan(lan)}]`, d, lan);
    await soNam(base, lan, { d, ...tuy });
};

/** Phần uoc: mốc 04/2026, hai cổng, một DB. */
async function phanUoc(db, cong) {
    const QT = 'Administrator';
    await buoc(db, cong, [
        { ngay: '2026-12-15', lam: [xemLan('2026-12-15 mốc 2026-04'), kbViTri, kbKhungNgay, kbDoiNhanh] },
        { ngay: '2026-10-31', lam: [xemLan('2026-10-31 mốc 2026-04'), kbTenCu, kbNgayCuoi, (b) => soDienThoai(b, '2026-10-31 mốc 2026-04')] },
        { ngay: '2026-05-20', lam: [xemLan('2026-05-20 mốc 2026-04')] },
        { ngay: '2026-11-12', lam: [xemLan('2026-11-12 mốc 2026-04')] },
        { ngay: '2026-01-10', lam: [xemLan('2026-01-10 mốc 2026-04', { man: ['tq', 'tinh', 'tet'] })] },
        { ngay: '2027-05-03', lam: [xemLan('2027-05-03 mốc 2026-04', { man: ['tq', 'tinh'] })] },
        { ngay: '2026-12-15', vai: QT, lam: [
            async (b) => soNam(b, '2026-12-15 mốc 2026-04', { d: await layApi(b), laQt: true, man: ['sp'] }), kbBangMa,
            (b) => soDienThoai(b, '2026-12-15 mốc 2026-04', '2026-04')] },
    ]);
    await gieo(db, 'dat', 'hidden_sections=lich-su');
    await buoc(db, cong, [{ ngay: '2026-10-31', lam: [(b) => kbAnMang(b, false)] },
        { ngay: '2026-10-31', vai: QT, lam: [(b) => kbAnMang(b, true)] }]);
    await gieo(db, 'dat', 'hidden_sections=');
}
/** Phần thieu: các ngày sau Tết và các mốc đặt sớm quá. */
async function phanThieu(db, cong) {
    const lan = (ten, ...them) => ({ ngay: ten.slice(0, 10), lam: [xemLan(ten), ...them] });
    const haiMan = (ten) => ({ ngay: ten.slice(0, 10), lam: [xemLan(ten, { man: ['tq', 'tinh', 'thang'] })] });
    await buoc(db, cong, [lan('2027-02-10 mốc 2026-04', (b) => soDienThoai(b, '2027-02-10 mốc 2026-04')), lan('2026-04-20 mốc 2026-04', kbNgayCuDangChay, kbThangKhongTra),
        haiMan('2027-04-30 mốc 2026-04')]);
    await gieo(db, 'dat', 'tet_compare_mode=tet_aligned');
    const tetMan = (ten, man = ['tq', 'tinh', 'tet', 'sp']) => ({ ngay: ten.slice(0, 10), lam: [xemLan(ten, { man })] });
    await buoc(db, cong.slice(0, 1), [tetMan('2027-02-10 mốc 2026-04, căn theo Tết')]);
    await gieo(db, 'dat', 'tet_compare_mode=calendar', 'tet_2027=2027-02-20');
    await buoc(db, cong.slice(0, 1), [tetMan('2027-04-15 mốc 2026-04, mùng 1 Tết 20/02')]);
    await gieo(db, 'dat', 'tet_2027=2027-02-06', 'ls_cutover=2026-03');
    await buoc(db, cong, [lan('2027-04-15 mốc 2026-03', kbNgayThieu),
        ...['2026-10-31 mốc 2026-03', '2026-12-15 mốc 2026-03', '2026-05-20 mốc 2026-03'].map((x) => haiMan(x))]);
    await gieo(db, 'dat', 'ls_cutover=2026-02');
    await buoc(db, cong, [lan('2027-04-15 mốc 2026-02', (b) => soDienThoai(b, '2027-04-15 mốc 2026-02')), haiMan('2026-04-20 mốc 2026-02')]);
    await gieo(db, 'dat', 'ls_cutover=2025-12');
    await buoc(db, cong, [lan('2027-01-15 mốc 2025-12')]);
    await gieo(db, 'dat', 'ls_cutover=2025-06');
    await buoc(db, cong.slice(0, 1), [tetMan('2027-01-15 mốc 2025-06', ['tq', 'tinh', 'tet'])]);
    await gieo(db, 'dat', 'ls_cutover=2026-06');
    await buoc(db, cong, [haiMan('2026-12-15 mốc 2026-06'), { ngay: '2026-12-15', lam: [kbNgayGhep] },
        { ngay: '2026-06-10', lam: [kbNgayDangChay] }]);
    await gieo(db, 'dat', 'ls_cutover=2026-04');
}
/** Phần bang: kịch bản riêng của ba bảng "so với năm trước", số cũ đang bật. */
const phanBang = (db, cong) => buoc(db, cong, [
    { ngay: '2026-12-15', lam: [kbDienThoai] },
    { ngay: '2026-12-15', lam: [kbKhac, kbKhongCungKy, kbDongPhu, kbBanDo, kbLoiTrong, kbTaiLai, kbBeRong] },
    { ngay: '2026-04-20', lam: [kbSoTo, kbChiNamNay] },
]);
/** Phần cu (tab mở trước deploy, số cũ đang bật) và phần tat (đã nạp mà tắt; chưa nạp): so với bản giao diện CO_SO trên cùng máy
 *  chủ, cùng DB. Riêng cu, với hai màn có bảng "so với năm trước": so cả với R2. */
async function phanBanCu(db, cong, { cu, tat }) {
    const goc = banCu(CO_SO, 'UI_LS_KD_GOC'), r2 = cu && banCu(R2, 'UI_LS_KD_R2');
    if (!goc || (cu && !r2)) return;
    const QT = 'Administrator', lib = path.join(goc, 'bc', 'public', 'bc'), D = {};
    const doc = (o, tag, tuy) => async function docBan(b) { D[o] = await docNam(b, tag, tuy); };
    const KHONG_CU = ['tong-quan', 'tinh-thanh', 'thang', 'san-pham', 'thoi-gian-thuc'];
    const L15 = { tron: 7, toi: 'đến 15/12', tong: 'Tổng (T5 → T11)' };
    const L6 = { tron: 1, toi: 'đến 15/06', tong: 'Tổng (T5)' };
    if (cu) {
        const TEP = /^(lib|components)\/|^shell\.css$/;
        const doc2 = (o, ten, mau) => doc(o, ten, { hist: true, man: HAI, ...(mau && { cu: [r2, mau] }) });
        await buoc(db, cong, [
            { ngay: '2026-12-15', vai: QT, goc, lam: [doc('batGoc', '[đang bật, giao diện cũ, 15/12/2026]', { hist: false })] },
            { ngay: '2026-12-15', vai: QT, lib, lam: [doc('batLib', '[đang bật, lib/ + CSS cũ + màn mới, 15/12/2026]',
                { hist: false, man: SAU_MAN, cu: [goc, /^shell\.css$/] }), kbTabCu] },
            { ngay: '2027-06-15', lam: [doc('batMoi', '[đang bật, giao diện mới, 15/06/2027]', { hist: true, man: KHONG_CU })] },
            { ngay: '2026-12-15', goc: r2, lam: [doc2('r2', '[giao diện r2, 15/12/2026]')] },
            { ngay: '2026-04-20', goc: r2, lam: [doc2('r2T4', '[giao diện r2, 20/04/2026]')] },
            { ngay: '2026-12-15', lam: [doc2('tab', '[tab của bản r2, màn mới, 15/12/2026]', TEP), kbCssCu(r2)] },
            { ngay: '2026-04-20', lam: [doc2('tabT4', '[tab của bản r2, màn mới, 20/04/2026]', TEP),
                doc2('apiT4', '[chỉ lib/api.js còn của bản r2, 20/04/2026]', /^lib\/api\.js$/)] },
        ]);
        soHaiBan('[tab của bản r2, màn mới, 15/12/2026] = giao diện r2 ›', D.tab, D.r2);
        soHaiBan('[tab của bản r2, màn mới, 20/04/2026] = giao diện r2 ›', D.tabT4, D.r2T4);
        soHaiBan('[chỉ lib/api.js còn của bản r2, 20/04/2026] = giao diện r2 ›', D.apiT4, D.r2T4);
        same('[chỉ lib/api.js còn của bản r2, 20/04/2026] Tổng quan nói rõ hai khối kia chưa gồm số cũ',
            D.apiT4['tong-quan'].filter((x) => x.startsWith('tq-co-cau')), [`tq-co-cau › ${CO_CAU}`, 'tq-co-cau › A  #/lich-su']);
    }
    await gieo(db, 'dat', 'ls_in_reports=0');
    await buoc(db, cong, [
        { ngay: '2026-12-15', vai: QT, goc, lam: [doc('goc', '[đang tắt, giao diện cũ, 15/12/2026]', { hist: false })] },
        { ngay: '2026-12-15', vai: QT, lam: [doc('moi', '[đang tắt, giao diện mới, 15/12/2026]', { hist: true })] },
        { ngay: '2027-06-15', goc, lam: tat ? [doc('goc6', '[đang tắt, giao diện cũ, 15/06/2027]', { hist: false })] : [] },
        { ngay: '2027-06-15', lam: [doc('moi6', '[đang tắt, giao diện mới, 15/06/2027]', { hist: true }),
            ...(tat ? [xemLan('2027-06-15, đang tắt', { man: ['tq', 'tinh'] })] : [])] },
    ].filter((v) => v.lam.length));
    if (cu) {
        soHaiBan('[tab cũ, giao diện cũ] đang bật = lúc tắt ›', D.batGoc, D.goc);
        soHaiBan('[tab còn giữ lib/ cũ, màn mới] đang bật = màn mới lúc tắt ›', D.batLib,
            Object.fromEntries(Object.entries(D.moi).filter(([k]) => SAU_MAN.includes(k.split(' ')[0]))));
        const nhu = Object.entries(D.moi6).filter(([k]) => KHONG_CU.includes(k.split(' ')[0]) && k !== 'san-pham › tet');
        soHaiBan('[15/06/2027, đang bật nhưng không kỳ nào chạm số cũ] = lúc tắt ›', D.batMoi, Object.fromEntries(nhu));
    }
    if (!tat) return;
    soHaiBan('[đã nạp, đang tắt, 15/12/2026, quản trị] = giao diện cũ ›', D.moi, D.goc, L15);
    soHaiBan('[đã nạp, đang tắt, 15/06/2027] bỏ phần so với năm trước ra = giao diện cũ ›', boPhanMoi(D.moi6), D.goc6, L6);
    await gieo(db, 'xoa-so-cu');
    await buoc(db, cong, [
        { ngay: '2026-12-15', goc, lam: [doc('gocRong', '[chưa nạp, giao diện cũ, 15/12/2026]', { hist: false })] },
        { ngay: '2026-12-15', lam: [doc('moiRong', '[chưa nạp, giao diện mới, 15/12/2026]', { hist: true })] },
    ]);
    soHaiBan('[chưa nạp gì, 15/12/2026] = giao diện cũ ›', D.moiRong, D.gocRong, L15);
}
/** Bản giao diện của một commit cũ: thư mục có bc/www + bc/public (bien: biến môi trường chỉ sẵn thư mục đó). Không lấy được →
 *  một dòng trượt, null. */
function banCu(commit, bien) {
    if (process.env[bien]) return process.env[bien];
    const ra = path.join(TAM, commit), goi = `${ra}.tar`;
    fs.mkdirSync(ra);
    const git = spawnSync('git', ['-C', ROOT, 'archive', '-o', goi, commit, 'bc/public/bc', 'bc/www'], { encoding: 'utf8' });
    const xa = git.status === 0 ? spawnSync('tar', ['-xf', goi, '-C', ra], { encoding: 'utf8' }) : git;
    if (xa.status === 0) return ra;
    check(`lấy được bản giao diện cũ (git archive ${commit}) để so`, false, xa.error?.message || xa.stderr || git.stderr);
    return null;
}

const PHAN = ['uoc', 'thieu', 'bang', 'tat', 'cu'], CHAY = process.argv.length > 2 ? process.argv.slice(2) : PHAN;
if (CHAY.some((x) => !PHAN.includes(x))) {
    console.log(`dùng: node ui_ls_kd.mjs ${PHAN.map((x) => `[${x}]`).join(' ')}`);
    process.exit(2);
}
process.on('exit', () => { mayChu.forEach((p) => p.kill()); fs.rmSync(TAM, { recursive: true, force: true }); });
process.on('unhandledRejection', (e) => check('không lời gọi nào hỏng mà bị bỏ qua', false, loiNgan(e)));   // không để mất dòng tổng kết
['SIGINT', 'SIGTERM'].forEach((s) => process.on(s, () => process.exit(1)));   // bị ngắt giữa chừng cũng dừng máy chủ
setTimeout(() => { console.log('  ✗ quá 10 phút, dừng bộ thử'); process.exit(1); }, 600000).unref();

const co = (...x) => x.some((k) => CHAY.includes(k));
soDinhDang();
check('có Leaflet 1.9.4 để vẽ bản đồ thật', !!LEAFLET, 'không có ở <APPS_ROOT>/<app>/<app>/public/<app>/vendor/leaflet');
browser = await chromium.launch();
try {
    await Promise.all([
        co('uoc', 'thieu') && gieoDu(DB).then(async () => {
            if (co('uoc')) await phanUoc(DB, CONG.slice(0, 2));
            if (co('thieu')) await phanThieu(DB, CONG.slice(0, 2));
        }),
        co('bang', 'tat', 'cu') && gieoDu(DB2).then(async () => {
            if (co('bang')) await phanBang(DB2, CONG.slice(2, 4));
            if (co('tat', 'cu')) await phanBanCu(DB2, CONG.slice(2, 4), { cu: co('cu'), tat: co('tat') });
        }),
    ].filter(Boolean).map((p) => p.catch((e) => check('bộ thử chạy hết', false, loiNgan(e)))));
} finally {
    // Kịch bản dừng giữa chừng thì trang của nó còn mở, có thể còn đường chặn đang treo: bỏ hẳn rồi mới đóng trình duyệt
    await Promise.all(browser.contexts().flatMap((c) => c.pages()).map((p) => p.unrouteAll({ behavior: 'ignoreErrors' }).catch(() => {})));
    await browser.close().catch(() => {});
    await Promise.all([...mayChu].map(dungMayChu));
}
console.log(`\n${total - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);

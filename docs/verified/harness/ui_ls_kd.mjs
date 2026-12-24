// Kiểm "số hệ thống cũ làm kỳ so sánh" trên năm màn đang có — Tổng quan, Theo tháng, Theo ngày, Hàng Tết, Sản phẩm (lib/so-cu.js + năm
// view) — và ở thẻ Phòng Chủ tịch của Thời gian thực, bằng màn thật, bc.api thật và MariaDB; dữ liệu của seed_ui_ls_kd.py (số cũ giả đến
// 04/2026, hoá đơn mới từ 05/2026).
//
// node ui_ls_kd.mjs                         tự seed, tự mở / dừng máy chủ, chạy đủ bốn phần
// node ui_ls_kd.mjs uoc | thieu | tat | cu  chỉ (các) phần nêu tên (để gỡ lỗi, thử phá):
//   uoc    đã bật, mốc 04/2026: 15/12/2026 (ước tính, đang trong mùa) · 31/10/2026 (số đúng, giữa hai mùa) · 20/05/2026 (chưa có
//          tháng nào trọn) · 12/11/2026 (đầu mùa: riêng Hàng Tết chưa có tháng nào trọn) · 10/01/2026 (Hàng Tết: mùa đang chạy cũng
//          là ước tính) · khung tham chiếu của màn Theo ngày ·
//          mảng Lịch sử bán hàng đang ẩn
//   thieu  10/02/2027 (tháng có Tết là ước tính) · 20/04/2026 (chính năm nay là ước tính) · 30/04/2027 (đủ mười hai tháng) · mốc
//          đặt sớm quá nên có tháng không hệ thống nào có đủ số: 03/2026 và 02/2026 xem ngày 15/04/2027, 12/2025 xem ngày 15/01/2027;
//          vừa ước tính vừa thiếu tháng: 03/2026 xem ngày 15/12/2026, 02/2026 xem ngày 20/04/2026
//          mốc 06/2026 xem ngày 15/12/2026: hai tháng có số ở cả hai hệ thống
//   tat    số cũ không dùng (đã nạp mà tắt trong báo cáo; chưa nạp gì): năm màn và thẻ Phòng Chủ tịch y hệt bản giao diện TRƯỚC khi có
//          tính năng (commit CO_SO), chỉ trừ luật tháng trọn của màn Theo tháng — từng chỗ khác được phép nằm trong doiThang()
//   cu     tab mở trước deploy trên máy chủ mới đã bật số cũ: cả giao diện cũ (không gửi hist → số như chưa có số cũ); lib/ và
//          components/ cũ với màn mới
// DB <BC_TEST_DB> (mặc định bc_test_ls_kd_ui) và <BC_TEST_DB>2, đều bị xoá trắng. Cổng: UI_LS_KD_PORTS (mặc định 8174,8175,8176,8177).
// UI_LS_KD_GOC=<thư mục có bc/www + bc/public của CO_SO>: dùng bản cũ đã giải nén sẵn, khỏi cần git.
//
// Kỳ vọng: câu chữ, nhãn, kỳ nào là ước tính, tháng nào thiếu đều VIẾT TAY ở LAN. Con số = phản hồi thật của máy chủ (bộ thử tự gọi
// API với hist=1) qua bộ định dạng viết riêng bên dưới, tăng trưởng tính lại từ hai vế; các con số chính của phản hồi lại được so với
// số tính tay từ dòng trần (seed ghi ra tệp). Không nhập mã của view hay lib/. Không mạng: Chart.js là bản giả, đọc cấu hình của nó.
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
const DB = process.env.BC_TEST_DB || 'bc_test_ls_kd_ui', DB2 = `${DB}2`;
const CONG = (process.env.UI_LS_KD_PORTS || '8174,8175,8176,8177').split(',');
const TAM = fs.mkdtempSync(path.join(os.tmpdir(), 'ui-ls-kd-'));

// Trùng seed_ui_ls_kd.py
const XSS_KHACH = 'Đại lý <img src=x onerror=window.__xss=1> thử';
const XSS_HANG = 'Bánh <b onclick=window.__xss=2>thử</b> & "mứt" Tết';
const XSS_KHACH_CU = 'NPP cũ <img src=x onerror=window.__xss=3> E';
const XSS_MA_CU = 'Giỏ quà <b onclick=window.__xss=4>cũ</b> & "thử" Tết';
const SO_MA_CU = 'MH03<img src=x onerror=window.__xss=5>';

const KENH = [['npp', 'NPP', '🚚'], ['mt', 'MT', '🏬'], ['dulich', 'Du lịch', '🧳'], ['showroom', 'Showroom', '🏪'], ['khac', 'Khác', '📦']];
const TEN_KENH = Object.fromEntries(KENH);
const MAN = { 'tong-quan': 'Tổng quan', thang: 'Theo tháng', ngay: 'Theo ngày', tet: 'Hàng Tết', 'san-pham': 'Sản phẩm',
    'lich-su': 'Lịch sử bán hàng', 'nap-lich-su': 'Nạp số hệ thống cũ', 'thoi-gian-thuc': 'Thời gian thực' };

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
// thiếu số, nayTrong: chính tháng đang chạy không có số ở đâu cả. coCau: năm nay có phần ở hệ thống cũ. thieuSo: không so được vì thiếu số, không phải vì chưa đủ tháng trọn. chuTich: câu
// sau dòng năm tài chính ở thẻ Phòng Chủ tịch — chỉ nói hai kỳ đem so, không có "Cả năm ngoái".
const UOC = 'Số có dấu ≈ là ước tính: hệ thống cũ chỉ có số theo tháng nên';
const KHONG_UOC = ', không dùng số ước tính.';
const THIEU = ': không hệ thống nào có đủ, nên kỳ nào có tháng đó thì thấp hơn thực tế.';
const TET_CU = 'Tiền cả mùa: tháng có Tết của hệ thống cũ được tính đủ số bán đến mùng 1, không tính hàng trả về sau Tết.';
const THIEU_KY = 'Kỳ đem so có tháng thiếu số nên không tính tăng trưởng.';   // khác "chưa đủ tháng trọn": thiếu là thiếu hẳn
const LECH = 'Với từng khách, số ước tính có thể lệch nhiều.';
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
        nay: false, truoc: true, het: 'hết T11',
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
        nay: false, truoc: true, het: 'hết T10',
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
        nay: false, truoc: false, het: null, chuTich: '',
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
        nay: true, truoc: true, het: 'hết T3', coCau: true,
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
        nay: false, truoc: true, het: 'hết T1',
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
        nay: false, truoc: false, het: 'hết T3',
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
        nay: false, truoc: false, het: 'hết T12',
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
// Mốc đặt sau ngày hệ thống mới bắt đầu bán: hai tháng đầu của năm nay có số ở cả hai hệ thống.
LAN['2026-12-15 mốc 2026-06'] = {
    ...LAN['2026-12-15 mốc 2026-04'], coCau: true,
    tongQuan: ['bc-alert', `${UOC} tháng 12/2025 được tính 15/31 số cả tháng. Tăng trưởng tính đến hết tháng 11 (7 tháng đã trọn)${KHONG_UOC} `
        + 'Năm nay: số hệ thống cũ đến hết 06/2026, sau đó là số trên ERPNext. Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
    thang: { tron: 7, toi: 'đến 15/12', tong: 'Tổng (T5 → T11)', ho: [], cau: 'T12 mới có số đến 15/12, cột Cùng kỳ là cả tháng. '
        + 'Năm nay: số hệ thống cũ đến hết 06/2026, sau đó là số trên ERPNext. Cùng kỳ: số hệ thống cũ.' },
};
// Mùa Tết ĐANG chạy cũng nằm ở hệ thống cũ: các cột của mùa này, cả % Về, đều là số ước tính.
LAN['2026-01-10 mốc 2026-04'] = {
    tet: { ...MUA_2026.tet, nay: true, truoc: true, het: 'hết T12', tong: ['Tổng (5 + 1 chưa khớp)', 'Tổng (4 + 3 chưa khớp)'],
        mua: 'Mùa 01/11/2025 → 10/01/2026 · so cùng kỳ: theo lịch dương (đến 10/01/2025)',
        bao: [`Mùa này (Tết 2026), Mùa trước (Tết 2025): số hệ thống cũ. ${TET_CU} ${UOC} tháng 01/2026 được tính 10/31 số cả tháng, `
            + 'tháng 01/2025 được tính 10/29 số bán đến mùng 1 Tết. '
            + `Tăng trưởng tính đến hết tháng 12 (2 tháng đã trọn)${KHONG_UOC} ${LECH}`] },
};
// Tháng thiếu nằm ở chính năm nay (tháng 3 đã trọn, tháng 4 đang chạy): cũng không so, và kéo theo dòng tổng.
LAN['2026-04-20 mốc 2026-02'] = {
    nay: false, truoc: true, het: '', coCau: true, thieuSo: true,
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
    nay: false, truoc: false, het: null, chuTich: '', tongQuan: ['bc-note', 'Cùng kỳ, Cả năm ngoái: số hệ thống cũ.'],
    thang: { tron: 12, toi: '', tong: 'Tổng', ho: [], cau: 'Cùng kỳ: số hệ thống cũ.' },
};
// So cùng kỳ "căn theo Tết": cả hai mùa dừng ở đúng mùng 1 → số cũ của tháng 2 lấy trọn, không còn gì là ước tính.
LAN['2027-02-10 mốc 2026-04, căn theo Tết'] = {
    nay: false, truoc: true, het: 'hết T1', sp: LAN['2027-02-10 mốc 2026-04'].sp,
    tet: { ...MUA_2027, truoc: false, het: null, mua: 'Mùa 01/11/2026 → 06/02/2027 · so cùng kỳ: căn theo Tết (đến 17/02/2026)',
        bao: [`Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU}`] },
    spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 06/02/2027 · cùng kỳ đến 17/02/2026', nay: false, truoc: false, het: null,
        cau: 'Cùng kỳ: số hệ thống cũ.' },
};
// Mùng 1 Tết 2027 đổi thành 20/02: theo lịch dương thì cùng kỳ dừng ở 20/02/2026, SAU mùng 1 Tết 2026 (17/02) → câu thứ hai của
// tháng có Tết; Hàng Tết dừng ở mùng 1 nên là số đúng.
LAN['2027-04-15 mốc 2026-04, mùng 1 Tết 20/02'] = {
    nay: false, truoc: true, het: 'hết T3',
    tet: { ...MUA_2027, truoc: false, het: null, mua: 'Mùa 01/11/2026 → 20/02/2027 · so cùng kỳ: theo lịch dương (đến 20/02/2026)',
        bao: [`Mùa trước (Tết 2026): số hệ thống cũ. ${TET_CU}`] },
    sp: { ky: 'Năm TC: 01/05/2026 → 15/04/2027 · cùng kỳ 01/05/2025 → 15/04/2026',
        cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 04/2026 được tính 15/30 số cả tháng. `
            + `Tăng trưởng tính đến hết tháng 3 (11 tháng đã trọn)${KHONG_UOC}` },
    spTet: { ky: 'Mùa Tết 2027: 01/11/2026 → 20/02/2027 · cùng kỳ đến 20/02/2026', nay: false, truoc: true, het: 'hết T1',
        cau: `Cùng kỳ: số hệ thống cũ. ${UOC} tháng 02/2026 được tính đủ số bán đến mùng 1 Tết và 3/11 số trả về sau đó. `
            + `Tăng trưởng tính đến hết tháng 1 (3 tháng đã trọn)${KHONG_UOC}` },
};

// ─── Số chờ trên từng màn, từ phản hồi của máy chủ + luật ở LAN ──────────────
const theoKy = (res) => ['current', 'same_period', 'last_year'].map((k) => res.rows.find((r) => r.period === k));
/** Dòng tăng trưởng của một thẻ: [nhãn, giá trị]. thang = hai vế khi so thẳng, dong = hai vế của cặp tháng trọn. */
function dongTang(L, thang, dong) {
    if (L.het === null) return ['Tăng trưởng', tang(soVoi(...thang()))];
    return L.het ? [`Tăng trưởng (${L.het})`, tang(soVoi(...dong()))] : ['Tăng trưởng', `— (${L.thieuSo ? 'thiếu số' : 'chưa đủ tháng'})`];
}
const diem = (a, b) => { const d = Math.round((tyLe(...a) - tyLe(...b)) * 10) / 10; return `${d > 0 ? '+' : ''}${mot(d)} điểm`; };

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
    return KENH.map(([k, ten, icon]) => {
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
function ngoaiMang(route) {
    const u = route.request().url();
    if (/chart\.umd/.test(u)) return route.fulfill({ contentType: 'text/javascript', body: CHART_STUB });
    if (/chartjs-plugin-datalabels/.test(u)) {
        return route.fulfill({ contentType: 'text/javascript', body: 'window.ChartDataLabels = { id: "datalabels" };' });
    }
    return route.fulfill({ status: 200, contentType: 'text/css', body: '' });   // phông chữ, biểu tượng
}
let browser;
/** Trang mới trên máy chủ base: P = {page, base, loi (lỗi JS / console / HTTP), goi (các lượt gọi API: [method, tham số])}. */
async function trang(base, { mobile = false } = {}) {
    const ctx = await browser.newContext(mobile ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 }
        : { viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
    ctx.setDefaultTimeout(30000);
    await ctx.route(/^https?:\/\/(?!127\.0\.0\.1[:/])/, ngoaiMang);
    const page = await ctx.newPage(), loi = [], goi = [];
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
    });
    return { page, base, loi, goi };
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
const veXong = (page) => page.waitForFunction(() => [...document.querySelectorAll('#bc-view canvas')].every((c) => window.Chart?.getChart(c)));
async function dong(P, tag) {
    check(`${tag} không lỗi JS / console / HTTP`, !P.loi.length, P.loi.slice(0, 5).join(' | '));
    await P.page.context().close();
}
async function goi(base, method, args = {}) {
    const r = await fetch(`${base}/api/method/${method}`, { method: 'POST', body: new URLSearchParams(args) });
    const j = await r.json();
    if (!r.ok) throw new Error(`${method} → ${r.status} ${J(j).slice(0, 300)}`);
    return j.message;
}
/** Mọi phản hồi của năm màn, như lib/api.js gọi (hist = 1), và ảnh chụp của Thời gian thực. */
async function layApi(base) {
    const h = { hist: 1 }, d = { tq: await goi(base, 'bc.api.kd.get_summary', h), kenh: await goi(base, 'bc.api.kd.get_channels', h),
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
/** Soát cả khung nhìn: {loi, uoc}. loi: trang cuộn ngang, phần tử vượt mép phải, chữ của phần số cũ bị cắt, số ước tính tô màu
 *  hoặc lộ tới đồng, mũi tên sai màu, dấu "—" ở dòng so sánh của thẻ không mờ, thẻ HTML trong tên bị dựng thành phần tử. uoc: số lần dấu "≈" đứng trước một con số, nhãn cột hay tỷ lệ. */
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
    goc.querySelectorAll('*').forEach((e) => {
        const s = e.textContent.replace(/\s+/g, ' ').trim().slice(0, 50);
        if (s && e.matches('.cu-nho, .cu-tang, .ng-so-cu, .bc-alert, .bc-note, .bc-kpi *, .bc-stat-row *, .bc-card-sub')
            && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible') loi.push(`chữ bị cắt: ${s}`);
        const r = e.getBoundingClientRect();
        if (!e.closest('.bc-table-scroll') && r.width && r.right > w + 0.5) loi.push(`vượt mép phải: ${e.className || e.tagName} ${s}`);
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

// ─── So năm màn của một lần xem ──────────────────────────────────────────────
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
}

async function soTongQuan(P, tag, d, L) {
    const { page } = P;
    await xem(P, 'tong-quan');
    same(`${tag} Tổng quan: bốn thẻ`, await docThe(page, '#tq-summary'), choTongQuan(d.tq, L));
    same(`${tag} Tổng quan: thẻ từng kênh`, await docThe(page, '#tq-channels'), choKenh(d.kenh, L));
    same(`${tag} Tổng quan: câu ghi nguồn, đúng loại khung`, await docKhoi(page, '#tq-so-cu'), [L.tongQuan]);
    same(`${tag} Tổng quan: câu dưới ba biểu đồ ${L.coCau ? 'nói biểu đồ nào gồm số cũ' : 'không có gì phải nói'}`,
        await docKhoi(page, '#tq-co-cau'), L.coCau ? [['bc-note', CO_CAU]] : []);
    await veXong(page);
    const kenh = d.kenh.rows.filter((r) => r.period === 'current' && r.sales > 0), b = await docBieuDo(page, 'tq-c-channels');
    same(`${tag} Tổng quan: biểu đồ kênh`, [b?.nhan, b?.day[0][1]], [kenh.map((r) => r.channel), kenh.map((r) => r.sales)]);
    if (L.nay) check(`${tag} Tổng quan: chú thích của biểu đồ kênh ghi "≈" vì là số ước tính`, b.chu.every(([x]) => x.includes('≈ ')), J(b.chu));
    same(`${tag} Tổng quan: chữ chú thích của biểu đồ kênh`, b?.chu.map(([x]) => x.replace('≈ ', '')),
        kenh.map((r) => `${r.channel}: ${tien(r.sales)} (${pt(tyLe(r.sales, cong(kenh, 'sales')))})`));
    await soQuet(P, `${tag} Tổng quan:`, L.nay || L.truoc);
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
    const COT = ['Mã hàng', 'Giá trị', 'Thực (hộp)', 'Cả mùa trước (hộp)', 'Hộp đi'], cot = COT.map((c) => COT_HANG.indexOf(c));
    const g = await docBang(page, '#tet-items'), w = choHangTet(d.hang);
    if (d.hang.rows.length) {
        same(`${tag} Hàng Tết › Mã hàng: cột`, g.head, COT_HANG);
        same(`${tag} Hàng Tết › Mã hàng: từng mã`, g.rows.map((r) => cot.map((i) => r[i])), w.rows);
        same(`${tag} Hàng Tết › Mã hàng: dòng tổng`, cot.map((i) => g.total[i]), w.total);
    } else {
        check(`${tag} Hàng Tết › Mã hàng: mùa nằm trọn ở hệ thống cũ → bảng trống`, !g
            && await page.$eval('#tet-items .bc-empty-title', (x) => x.textContent) === 'Chưa có mã Hàng Tết phát sinh');
    }
    same(`${tag} Hàng Tết › Mã hàng: ghi chú dưới bảng`, (await chu(page, '#tet-items .bc-note')).slice(0, 1), [ghiHang(T, d.hang.rows.length > 0)]);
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
async function soNam(base, lan, { laQt = false, d, man = ['tq', 'thang', 'tet', 'sp'] } = {}) {
    const tag = `[${nhanLan(lan)}${laQt ? ', quản trị' : ''}]`, L = LAN[lan], P = await trang(base);
    if (man.includes('tq')) {
        await soTongQuan(P, tag, d, L);
        await soChuTich(P, tag, d, L, lan);
    }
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
            + 'Bán ra 6,2 tỷ · Trả về 124 tr · Thực bán 6,1 tỷ. Bán ra đến nay bằng 9,0% của cả tháng đó.', []]);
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
    await page.route('**/api/method/bc.api.kd.get_monthly', async (route) => {
        const r = await route.fetch(), j = await r.json();
        j.message.rows.find((x) => x.period === 'current' && x.month === 4).returns = 0;
        await route.fulfill({ response: r, json: j });
    });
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
        await page.click('#sp-list [data-sp-page="1"]:not([disabled])').catch(() => {});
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
    const API = '**/api/method/bc.api.tet.get_items';
    await page.route(API, async (route) => {
        const r = await route.fetch(), j = await r.json();
        j.message.meta.history.ly_boxes_all = null;
        j.message.rows.forEach((x) => { x.ly_net_boxes = null; });
        await route.fulfill({ response: r, json: j });
    });
    await xem(P, 'tet');
    const cot = await docBang(page, '#tet-items'), ghi = await chu(page, '#tet-items .bc-note');
    same(`${tag} mùa trước không có ở số cũ: không có cột "Cả mùa trước (hộp)"`, cot.head, COT_HANG.filter((c) => c !== 'Cả mùa trước (hộp)'));
    check(`${tag} mùa trước không có ở số cũ: ghi chú không nhắc tới mùa trước`, !ghi.some((x) => /[Mm]ùa trước/.test(x)), J(ghi));
    await page.unroute(API);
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
    const lien = (sel) => page.$$eval(`${sel} a`, (l) => l.map((a) => a.getAttribute('href')));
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
/** 390 px: không màn nào cuộn ngang, không chữ nào của phần số cũ bị cắt. */
async function soDienThoai(base, lan, thangCu = '') {
    const P = await trang(base, { mobile: true }), { page } = P, tag = `[${nhanLan(lan)}, 390px]`;
    for (const man of ['tong-quan', 'thang', 'tet']) {
        await xem(P, man);
        await soQuet(P, `${tag} ${MAN[man]}:`, true);
        if (man === 'tong-quan') continue;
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

// ─── So với bản giao diện trước khi có tính năng ─────────────────────────────
/** Mọi chữ nhìn thấy trong màn, từng dòng một, có tên khối đứng trước; thêm chữ của title, đường dẫn và dãy số mọi biểu đồ. */
const docMan = (page) => page.evaluate(() => {
    const gon = (s) => s.replace(/\s+/g, ' ').trim(), goc = document.getElementById('bc-view'), ra = [];
    [...goc.children].forEach((k) => k.innerText.split('\n').map(gon).filter(Boolean)
        .forEach((d) => ra.push(`${k.id || k.classList[0]} › ${d}`)));
    goc.querySelectorAll('[title], a[href]').forEach((x) => ra.push(`${x.tagName} ${x.title} ${x.getAttribute('href') || ''}`));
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
/** Đọc năm màn (Sản phẩm: ba tab; Theo ngày: thêm tháng 4/2026, trước khi có hệ thống mới, và một kênh) và thẻ Phòng Chủ tịch. */
async function docNam(base, tag, { hist, man = [...Object.keys(MAN).slice(0, 5), 'thoi-gian-thuc'] } = {}) {
    const P = await trang(base), { page } = P, ra = {};
    for (const m of man) {
        if (m === 'thoi-gian-thuc') { ra[`${m} › Phòng Chủ tịch`] = await docChuTich(P); continue; }
        await xem(P, m);
        if (m === 'thang') { ra[m] = await docManThang(page); continue; }
        if (m === 'san-pham') {
            for (const nhom of ['all', 'traditional', 'tet']) {
                await page.click(`[data-tabs="sp"] [data-tab-key="${nhom}"]`);
                await page.waitForSelector('#sp-sub:not(:empty)');
                const bang = (await docHetSp(page)).map((r) => r.slice(1)).sort((a, b) => (J(a) < J(b) ? -1 : 1));
                await page.evaluate(() => document.querySelector('#sp-list .bc-rank-list')?.remove());
                // Câu SQL có sẵn chỉ xếp theo số hộp: các mã cùng số hộp đứng thứ tự nào cũng được → so theo tên, không so số thứ tự
                ra[`${m} › ${nhom}`] = [...bang.map(J), ...await docMan(page)];
            }
            continue;
        }
        await veXong(page);
        if (m === 'ngay') {
            const cho = (ym) => page.waitForFunction((t) => document.querySelector('#ng-kpi .bc-stat')
                && (!t || document.getElementById('ng-thang').value === t)
                && document.getElementById('ng-so-cu')?.style.visibility !== 'hidden', ym);
            await cho('');
            ra[m] = await docMan(page);
            await xem(P, 'ngay', 'm=2026-04&k=npp');
            await cho('2026-04');
            ra[`${m} › 4/2026, kênh NPP`] = await docMan(page);
            continue;
        }
        ra[m] = await docMan(page);
    }
    // Bản cũ không gửi hist; bản mới có gửi (không gửi thì cả phần so này không chứng minh được gì)
    const co = P.goi.filter(([, a]) => 'hist' in a).length;
    check(`${tag} ${hist ? 'có' : 'không'} gửi hist lên máy chủ`, hist ? co > 0 : co === 0, `${co} lượt gọi có hist`);
    await dong(P, tag);
    return ra;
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
/** Hai bản đọc năm màn giống nhau từng dòng; luat: màn Theo tháng của bản "cũ" phải qua doiThang trước. */
function soHaiBan(tag, moi, cu, luat) {
    for (const [ten, w] of Object.entries(cu)) {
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
    await page.waitForFunction(() => /Tải lại trang rồi mở lại màn này|nl-body/.test(document.getElementById('bc-view').innerHTML));
    same(`${tag} #/nap-lich-su mời tải lại trang`, await chu(page, '#bc-view .bc-empty-title'), ['Trang vừa có bản mới']);
    await dong(P, tag);
}

// ─── Chạy ────────────────────────────────────────────────────────────────────
const nhanLan = (lan) => lan.replace(/^(\d+)-(\d+)-(\d+) mốc (\d+)-(\d+)/, '$3/$2/$1, mốc $5/$4');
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
        { ngay: '2026-01-10', lam: [xemLan('2026-01-10 mốc 2026-04', { man: ['tet'] })] },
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
    const haiMan = (ten) => ({ ngay: ten.slice(0, 10), lam: [xemLan(ten, { man: ['tq', 'thang'] })] });
    await buoc(db, cong, [lan('2027-02-10 mốc 2026-04', (b) => soDienThoai(b, '2027-02-10 mốc 2026-04')), lan('2026-04-20 mốc 2026-04', kbNgayCuDangChay, kbThangKhongTra),
        haiMan('2027-04-30 mốc 2026-04')]);
    await gieo(db, 'dat', 'tet_compare_mode=tet_aligned');
    await buoc(db, cong.slice(0, 1), [{ ngay: '2027-02-10', lam: [xemLan('2027-02-10 mốc 2026-04, căn theo Tết', { man: ['tet', 'sp'] })] }]);
    await gieo(db, 'dat', 'tet_compare_mode=calendar', 'tet_2027=2027-02-20');
    await buoc(db, cong.slice(0, 1),
        [{ ngay: '2027-04-15', lam: [xemLan('2027-04-15 mốc 2026-04, mùng 1 Tết 20/02', { man: ['tet', 'sp'] })] }]);
    await gieo(db, 'dat', 'tet_2027=2027-02-06', 'ls_cutover=2026-03');
    await buoc(db, cong, [lan('2027-04-15 mốc 2026-03', kbNgayThieu),
        ...['2026-10-31 mốc 2026-03', '2026-12-15 mốc 2026-03', '2026-05-20 mốc 2026-03'].map((x) => haiMan(x))]);
    await gieo(db, 'dat', 'ls_cutover=2026-02');
    await buoc(db, cong, [lan('2027-04-15 mốc 2026-02', (b) => soDienThoai(b, '2027-04-15 mốc 2026-02')), haiMan('2026-04-20 mốc 2026-02')]);
    await gieo(db, 'dat', 'ls_cutover=2025-12');
    await buoc(db, cong, [lan('2027-01-15 mốc 2025-12')]);
    await gieo(db, 'dat', 'ls_cutover=2026-06');
    await buoc(db, cong, [haiMan('2026-12-15 mốc 2026-06'), { ngay: '2026-12-15', lam: [kbNgayGhep] },
        { ngay: '2026-06-10', lam: [kbNgayDangChay] }]);
    await gieo(db, 'dat', 'ls_cutover=2026-04');
}
/** Phần cu (tab mở trước deploy, số cũ đang bật) và phần tat (đã nạp mà tắt; chưa nạp): so với bản giao diện CO_SO trên cùng máy chủ, cùng DB. */
async function phanBanCu(db, cong, { cu, tat }) {
    const goc = banCoSo();
    if (!goc) return;
    const QT = 'Administrator', lib = path.join(goc, 'bc', 'public', 'bc'), D = {};
    const doc = (o, tag, tuy) => async function docBan(b) { D[o] = await docNam(b, tag, tuy); };
    const NAM = Object.keys(MAN).slice(0, 5), BA = ['tong-quan', 'thang', 'san-pham', 'thoi-gian-thuc'];
    const L15 = { tron: 7, toi: 'đến 15/12', tong: 'Tổng (T5 → T11)' };
    const L6 = { tron: 1, toi: 'đến 15/06', tong: 'Tổng (T5)' };
    if (cu) {
        await buoc(db, cong, [
            { ngay: '2026-12-15', vai: QT, goc, lam: [doc('batGoc', '[đang bật, giao diện cũ, 15/12/2026]', { hist: false })] },
            { ngay: '2026-12-15', vai: QT, lib, lam: [
                doc('batLib', '[đang bật, lib/ cũ + màn mới, 15/12/2026]', { hist: false, man: NAM }), kbTabCu] },
            { ngay: '2027-06-15', lam: [doc('batMoi', '[đang bật, giao diện mới, 15/06/2027]', { hist: true, man: BA })] },
        ]);
    }
    await gieo(db, 'dat', 'ls_in_reports=0');
    await buoc(db, cong, [
        { ngay: '2026-12-15', vai: QT, goc, lam: [doc('goc', '[đang tắt, giao diện cũ, 15/12/2026]', { hist: false })] },
        { ngay: '2026-12-15', vai: QT, lam: [doc('moi', '[đang tắt, giao diện mới, 15/12/2026]', { hist: true })] },
        { ngay: '2027-06-15', goc, lam: tat ? [doc('goc6', '[đang tắt, giao diện cũ, 15/06/2027]', { hist: false })] : [] },
        { ngay: '2027-06-15', lam: [doc('moi6', '[đang tắt, giao diện mới, 15/06/2027]', { hist: true })] },
    ].filter((v) => v.lam.length));
    if (cu) {
        soHaiBan('[tab cũ, giao diện cũ] đang bật = lúc tắt ›', D.batGoc, D.goc);
        soHaiBan('[tab còn giữ lib/ cũ, màn mới] đang bật = màn mới lúc tắt ›', D.batLib,
            Object.fromEntries(Object.entries(D.moi).filter(([k]) => NAM.includes(k.split(' ')[0]))));
        const ba = Object.entries(D.moi6).filter(([k]) => BA.includes(k.split(' ')[0]) && k !== 'san-pham › tet');
        soHaiBan('[15/06/2027, đang bật nhưng không kỳ nào chạm số cũ] = lúc tắt ›', D.batMoi, Object.fromEntries(ba));
    }
    if (!tat) return;
    soHaiBan('[đã nạp, đang tắt, 15/12/2026, quản trị] = giao diện cũ ›', D.moi, D.goc, L15);
    soHaiBan('[đã nạp, đang tắt, 15/06/2027] = giao diện cũ ›', D.moi6, D.goc6, L6);
    await gieo(db, 'xoa-so-cu');
    await buoc(db, cong, [
        { ngay: '2026-12-15', goc, lam: [doc('gocRong', '[chưa nạp, giao diện cũ, 15/12/2026]', { hist: false })] },
        { ngay: '2026-12-15', lam: [doc('moiRong', '[chưa nạp, giao diện mới, 15/12/2026]', { hist: true })] },
    ]);
    soHaiBan('[chưa nạp gì, 15/12/2026] = giao diện cũ ›', D.moiRong, D.gocRong, L15);
}
/** Bản giao diện CO_SO: thư mục có bc/www + bc/public. Không lấy được → một dòng trượt, null. */
function banCoSo() {
    if (process.env.UI_LS_KD_GOC) return process.env.UI_LS_KD_GOC;
    const ra = path.join(TAM, 'goc');
    fs.mkdirSync(ra);
    const git = spawnSync('git', ['-C', ROOT, 'archive', '-o', path.join(TAM, 'goc.tar'), CO_SO, 'bc/public/bc', 'bc/www'],
        { encoding: 'utf8' });
    const xa = git.status === 0 ? spawnSync('tar', ['-xf', path.join(TAM, 'goc.tar'), '-C', ra], { encoding: 'utf8' }) : git;
    if (xa.status === 0) return ra;
    check(`lấy được bản giao diện cũ (git archive ${CO_SO}) để so`, false, xa.error?.message || xa.stderr || git.stderr);
    return null;
}

const CHAY = process.argv.slice(2).length ? process.argv.slice(2) : ['uoc', 'thieu', 'tat', 'cu'];
if (CHAY.some((x) => !['uoc', 'thieu', 'tat', 'cu'].includes(x))) {
    console.log('dùng: node ui_ls_kd.mjs [uoc] [thieu] [tat] [cu]');
    process.exit(2);
}
process.on('exit', () => { mayChu.forEach((p) => p.kill()); fs.rmSync(TAM, { recursive: true, force: true }); });
process.on('unhandledRejection', (e) => check('không lời gọi nào hỏng mà bị bỏ qua', false, loiNgan(e)));   // không để mất dòng tổng kết
['SIGINT', 'SIGTERM'].forEach((s) => process.on(s, () => process.exit(1)));   // bị ngắt giữa chừng cũng dừng máy chủ
setTimeout(() => { console.log('  ✗ quá 10 phút, dừng bộ thử'); process.exit(1); }, 600000).unref();

const co = (...x) => x.some((k) => CHAY.includes(k));
soDinhDang();
browser = await chromium.launch();
try {
    const kv = path.join(TAM, 'kv.json');
    await Promise.all([
        co('uoc', 'thieu') && gieo(DB, 'seed', kv).then(async () => {
            KV = JSON.parse(fs.readFileSync(kv, 'utf8'));
            if (co('uoc')) await phanUoc(DB, CONG.slice(0, 2));
            if (co('thieu')) await phanThieu(DB, CONG.slice(0, 2));
        }),
        co('tat', 'cu') && gieo(DB2, 'seed').then(() => phanBanCu(DB2, CONG.slice(2, 4), { cu: co('cu'), tat: co('tat') })),
    ].filter(Boolean).map((p) => p.catch((e) => check('bộ thử chạy hết', false, loiNgan(e)))));
} finally {
    // Kịch bản dừng giữa chừng thì trang của nó còn mở, có thể còn đường chặn đang treo: bỏ hẳn rồi mới đóng trình duyệt
    await Promise.all(browser.contexts().flatMap((c) => c.pages()).map((p) => p.unrouteAll({ behavior: 'ignoreErrors' }).catch(() => {})));
    await browser.close().catch(() => {});
    await Promise.all([...mayChu].map(dungMayChu));
}
console.log(`\n${total - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);

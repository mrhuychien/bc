// Kiểm màn #/lich-su (Kinh doanh › Lịch sử bán hàng) thật: view thật + bc.api.ls.get_overview / get_matrix thật trên MariaDB
// (seed_ui_ls.py: số cũ giả 01/2023 – 04/2026 kèm ba dòng lẻ ghi sai ngày trước đó, hoá đơn hệ thống mới từ 05/2026, công tắc
// "Dùng trong báo cáo" TẮT).
//
// node ui_ls.mjs                                  tự chạy đủ 4 lượt trên DB <BC_TEST_DB> (mặc định bc_test_ls_ui — bị xoá trắng):
//                                                 seed + hôm nay 27/10/2026 · cùng DB + hôm nay 15/12/2026 · seed-empty · seed-hidden
// node ui_ls.mjs <viewerBase> <adminBase> <full|empty|hidden>   một lượt trên hai máy chủ đang chạy sẵn (để gỡ lỗi)
//
// "Hôm nay" là của tiến trình máy chủ và mỗi lần seed dựng lại cả DB, nên mỗi lượt KHỞI ĐỘNG LẠI một cặp máy chủ (người xem /
// quản trị, cổng UI_LS_PORTS, mặc định 8170,8171) thay vì mở nhiều cặp: chỉ cần hai cổng. Máy chủ do bộ này mở thì dừng bằng PID.
//
// Mọi con số trên màn được so với số TÍNH LẠI Ở ĐÂY từ phản hồi thật của máy chủ (bộ thử tự gọi API ngoài trang), bằng bộ định
// dạng viết riêng bên dưới — không nhập mã của view hay lib/format.js:
//   · hai vai × desktop 1280px + điện thoại 390px × năm tab: bốn thẻ số, dữ liệu + chữ vẽ trên hai biểu đồ, dòng cơ cấu từng năm,
//     bảng năm, lưới tháng (nhãn đọc, màu theo tỷ trọng, dòng chữ của MỌI ô), bảng mùa Tết, bảng hộp, ba bảng × năm (mọi trang,
//     dòng tổng, chú thích) và hộp chi tiết của mọi dòng trang đầu, chân màn; không cuộn ngang, không số nào gãy dòng;
//   · năm kênh trên từng tab; URL ↔ tab + kênh, tải lại giữ nguyên; công tắc "có phát sinh từ NTC …" (dòng Tổng vẫn đúng bằng
//     tab Tổng quan), ô tìm không dấu, nhóm hàng, số đo, sắp xếp;
//   · số lượt gọi (đổi tab không gọi lại, bảng khách lọc kênh tại chỗ), ↻ gửi refresh=1 cả cho tab mở sau và giữ bộ lọc;
//   · lỗi máy chủ, thư viện biểu đồ không tải được, phản hồi cũ về sau, tab mở trước deploy (lib/api.js chưa có nhóm ls), tên có
//     HTML, tên rất dài, bàn phím; số giả qua page.route cho ca không có trong seed (tháng hở — cả ở năm / mùa đang chạy, ở năm số cũ
//     mới bắt đầu, trong 12 tháng nhận hàng trả —, hoá đơn lẻ trong tháng hở, hệ thống mới chưa có hoá đơn, năm TC từ tháng 1, mùa
//     Tết từ tháng 10, chưa có năm trọn, kênh không bán gì, doanh số hàng trăm tỷ trên máy 390 / 375 / 360px, cột sát trần thang đo,
//     đầu tháng 11);
//   · chưa nạp gì; mảng đang ẩn.
import { createRequire } from 'module';
import { spawn, spawnSync } from 'child_process';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = process.env.BC_APP_ROOT || path.resolve(HERE, '..', '..', '..');
const SHELL_BUILD = (fs.readFileSync(path.join(ROOT, 'bc', 'www', 'bc.py'), 'utf8').match(/SHELL_BUILD = "([^"]+)"/) || [])[1];
const TQ = 'bc.api.ls.get_overview', MT = 'bc.api.ls.get_matrix';
const glob = (m) => `**/api/method/${m}*`;
let viewer, admin;   // địa chỉ hai máy chủ của lượt đang chạy

// Trùng seed_ui_ls.py
const XSS_KHACH = 'Đại lý <img src=x onerror=window.__xss=1> thử';
const XSS_HANG = 'Bánh <b onclick=window.__xss=2>thử</b> & "mứt"';
const TEN_DAI = 'CÔNG TY TNHH MỘT THÀNH VIÊN THƯƠNG MẠI DỊCH VỤ VÀ PHÂN PHỐI HÀNG TIÊU DÙNG GIẢ ĐỊNH THỬ NGHIỆM — CHI NHÁNH THỬ';

const KENH = [['', 'Tất cả'], ['npp', 'NPP'], ['mt', 'MT'], ['dulich', 'Du lịch'], ['showroom', 'Showroom'], ['khac', 'Khác']];
const TEN_KENH = Object.fromEntries(KENH.slice(1));
const MAU_KENH = { npp: '#7c3aed', mt: '#ec4899', dulich: '#f59e0b', showroom: '#10b981', khac: '#64748b' };
const TAB = [['tong-quan', 'Tổng quan'], ['tet', 'Mùa Tết'], ['khach', 'Khách hàng'], ['hang', 'Sản phẩm'], ['tinh', 'Tỉnh thành']];
const LOAI = { tet: 'Hàng Tết', traditional: 'Truyền thống', other: 'Khác' };
const SO_DO = { qty: 'Số hộp', sales: 'Bán ra', net: 'Thực bán' };
const BANG = {
    khach: { cot: 'Khách', dem: 'khách', theo: 'khách hàng', ten: (r) => r.customer, ma: (r) => (r.old_only ? '' : r.customer_id), macDinh: 'sales' },
    hang: { cot: 'Sản phẩm', dem: 'mã', theo: 'mã hàng', ten: (r) => r.item_name, ma: (r) => r.item_code, macDinh: 'qty' },
    tinh: { cot: 'Tỉnh thành', dem: 'tỉnh', theo: 'tỉnh thành', ten: (r) => r.province, ma: () => '', macDinh: 'sales' },
};

let bad = 0, total = 0;
function check(label, ok, detail = '') {
    total++;
    if (ok) console.log(`  ✓ ${label}`); else { bad++; console.log(`  ✗ ${label} ${String(detail).slice(0, 700)}`); }
}
const J = (x) => JSON.stringify(x);
const squash = (s) => String(s || '').replace(/\s+/g, ' ').trim();
/** Chỗ lệch đầu tiên giữa hai mảng ('' = khớp hết). */
function diff(got, want) {
    if (!Array.isArray(got) || got.length !== want.length) return `${got?.length} dòng ≠ ${want.length} dòng chờ: ${J(got)}`;
    for (let i = 0; i < want.length; i++) if (J(got[i]) !== J(want[i])) return `dòng ${i + 1}: ${J(got[i])} ≠ chờ ${J(want[i])}`;
    return '';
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
const tyTrong = (a, b) => { const v = b > 0 ? a / b * 100 : 0; return v > 0 && v < 1 ? 'dưới 1%' : `${Math.round(v)}%`; };
const dm = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}`;
const dmy = (s) => `${dm(s)}/${s.slice(0, 4)}`;
const my = (ym) => `${ym.slice(5, 7)}/${ym.slice(0, 4)}`;
const ngan = (label) => (label.includes('–') ? label.slice(2) : label);   // "2025–26" → "25–26"
const congThang = (ym, n) => {
    const d = new Date(Date.UTC(Number(ym.slice(0, 4)), Number(ym.slice(5, 7)) - 1 + n, 1));
    return d.toISOString().slice(0, 7);
};
const bo = (s) => String(s ?? '').normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase().replace(/\s+/g, ' ').trim();

function soDinhDang() {
    same('bộ định dạng của bộ thử ra đúng chuỗi viết tay', [
        ...[43864000000, 1999999999, 2000000000, 999600000, 359685000, 24630000, 77000000, 12500, 900, 0, -200000].map(tien),
        so(1234567), pt(13.9), pt(0), pt(1234.5), tang(-3.1), tang(28.5), tang(null), tyTrong(1, 3), tyTrong(1, 300), tyTrong(0, 300),
    ], [
        '43,9 tỷ', '2 tỷ', '2 tỷ', '1.000 tr', '360 tr', '24,6 tr', '77 tr', '13k', '900', '0', '-200k',
        '1.234.567', '13,9%', '0,0%', '1.234,5%', '▼ 3,1%', '▲ 28,5%', '—', '33%', 'dưới 1%', '0%',
    ]);
}

// ─── Số chờ, tính lại từ phản hồi của máy chủ ────────────────────────────────
/** Tháng m đủ số: không phải tháng hở, không trước tháng số cũ đầu tiên (ở đó chỉ có thể có vài hoá đơn lẻ). */
const duSo = (o, m) => m >= o.meta.first && !o.meta.gap.includes(m);
/** Tháng đầu lấy số hệ thống mới: sau tháng hở cuối cùng (không hở: sau mốc); null khi tới nay chưa có. */
const tuMoi = (o) => { const m = congThang(o.meta.gap[o.meta.gap.length - 1] || o.meta.cutover, 1); return m > o.meta.today.slice(0, 7) ? null : m; };
const choDau = (o) => `Doanh số các năm tài chính — hệ thống cũ đến hết ${my(o.meta.cutover)}${tuMoi(o) ? `, hệ thống mới từ ${my(tuMoi(o))}` : ''}`;
const tThang = (m) => `T${Number(m.slice(5, 7))}`;
/** Tên các tháng của một danh sách tăng dần: "T3, T4"; từ ba tháng liền nhau: "T5–T10". */
function tenThang(l) {
    const doan = new Map();   // các tháng liền nhau có cùng hiệu (số thứ tự của tháng trừ chỗ đứng trong danh sách)
    l.forEach((m, i) => {
        const k = Number(m.slice(0, 4)) * 12 + Number(m.slice(5, 7)) - i;
        doan.set(k, [...(doan.get(k) || []), tThang(m)]);
    });
    return [...doan.values()].map((d) => (d.length > 2 ? `${d[0]}–${d.pop()}` : d.join(', '))).join(', ');
}
/** Các lý do năm fy chưa trọn, mỗi lý do một phần: "đến 15/12" hoặc "từ 01/2023", rồi "thiếu T5" / "thiếu 2 tháng" (tháng hở của
 *  năm đó, không kể tháng chưa tới); năm trọn → []. */
function phanNam(o, fy) {
    const y = o.years.find((x) => x.fy === fy);
    if (y.complete) return [];
    const ho = Array.from({ length: 12 }, (_, i) => congThang(y.start, i)).filter((m) => m <= o.meta.today && o.meta.gap.includes(m));
    return [y.running ? `đến ${dm(o.meta.today)}` : '', !y.running && y.start.slice(0, 7) < o.meta.first ? `từ ${my(o.meta.first)}` : '',
        ho.length ? `thiếu ${ho.length === 1 ? tThang(ho[0]) : `${ho.length} tháng`}` : ''].filter(Boolean);
}
const ghiChu = (o, fy) => phanNam(o, fy).join(', ');
const tenNam = (o, y) => (ghiChu(o, y.fy) ? `${y.label} (${ghiChu(o, y.fy)})` : y.label);
const oNam = (o, y) => [y.label, ghiChu(o, y.fy)].filter(Boolean).join(' | ');
/** Các tháng của mùa Tết: từ tháng đầu mùa của năm trước đến tháng có mùng 1 Tết. */
function thangMua(o, s) {
    const ra = [];
    for (let m = `${s.tet_year - 1}-${o.meta.season_start_month}`; m <= s.tet_date.slice(0, 7); m = congThang(m, 1)) ra.push(m);
    return ra;
}
/** Như ghiChu, của một mùa Tết: "đến 15/12, thiếu T11" · "từ 12/2025, thiếu T2"; chỉ một lý do: "thiếu T11, T12" / "chỉ có T1". */
function ghiChuMua(o, s) {
    if (s.complete) return '';
    const thang = thangMua(o, s), ho = thang.filter((m) => m <= o.meta.today && o.meta.gap.includes(m));
    const thieuHo = ho.length ? `, thiếu ${tenThang(ho)}` : '';
    if (s.running) return `đến ${dm(o.meta.today)}${thieuHo}`;
    if (thang[0] < o.meta.first && ho.length) return `từ ${my(o.meta.first)}${thieuHo}`;
    const thieu = thang.filter((m) => !duSo(o, m)), con = thang.filter((m) => duSo(o, m));
    return thieu.length <= con.length ? `thiếu ${thieu.map(tThang).join(', ')}` : `chỉ có ${con.map(tThang).join(', ')}`;
}

function choThe(o) {
    const den = `đến ${dm(o.meta.today)}`, tron = o.years.filter((y) => y.complete), chay = o.years.find((y) => y.running);
    const y1 = tron[tron.length - 1], y0 = tron[0], muaTron = o.seasons.filter((s) => s.complete), s1 = muaTron[muaTron.length - 1];
    const muaChay = o.seasons.find((s) => s.running), s0 = s1 && o.seasons.find((s) => s.tet_year === s1.tet_year - 1);
    const n = y1 ? y1.fy - y0.fy : 0;
    const bq = n > 0 && y0.sales > 0 && y1.sales > 0 ? Math.round((Math.exp(Math.log(y1.sales / y0.sales) / n) - 1) * 1000) / 10 : null;
    const top = o.months.slice().sort((a, b) => b.sales - a.sales)[0];
    const truoc = y1 && o.years.find((y) => y.fy === y1.fy - 1);
    return [
        ['💰NTC trọn gần nhất', y1 ? tien(y1.sales) : '—',
            ...(y1 ? [['Bán ra NTC', y1.label], [truoc ? `So ${truoc.label}` : 'Tăng trưởng', tang(y1.growth_pct)]]
                : [['Chưa có năm nào đủ 12 tháng', '']]),
            ...(chay ? [[`${ngan(chay.label)} (${ghiChu(o, chay.fy)})`, tien(chay.sales)]] : [])],
        ['🧧Mùa Tết gần nhất', s1 ? tien(s1.sales) : '—',
            ...(s1 ? [['Bán ra hàng Tết', String(s1.tet_year)], [`So ${s1.tet_year - 1}`, tang(s1.growth_pct)]] : [['Chưa có mùa nào trọn', '']]),
            ...(s1 && s1.growth_pct !== null && s0.months.length !== s1.months.length
                ? [['Số tháng', `${s1.months.length} (${s0.tet_year}: ${s0.months.length})`]] : []),
            ...(muaChay ? [[`${muaChay.tet_year} (${ghiChuMua(o, muaChay)})`, tien(muaChay.sales)]] : [])],
        ['📈Tăng trưởng bình quân/năm', tang(bq),
            ...(n > 0 ? [[`Bán ra ${y0.label}`, tien(y0.sales)], [`Bán ra ${y1.label}`, tien(y1.sales)]] : [['Cần ít nhất hai năm đủ 12 tháng', '']])],
        top.sales > 0 ? ['🏆Tháng cao nhất', tien(top.sales), ['Bán ra tháng', my(top.period) + (top.partial ? ` (${den})` : '')],
            ['Thuộc NTC', o.years.find((y) => y.fy === top.fy).label]] : ['🏆Tháng cao nhất', '—'],
    ];
}

const choBangNam = (o) => o.years.slice().reverse().map((y) => [oNam(o, y), tien(y.sales), tien(y.returns), tien(y.sales - y.returns),
    y.sales ? pt(y.return_rate) : '—', tang(y.growth_pct)]);

/** Dòng cơ cấu của năm thứ i: ["NTC 2025–26: 43,9 tỷ", "NPP 21,1 tỷ · 48%", …]. phan: [[nhãn, mảng số theo năm]]. */
function choCoCau(o, phan, i) {
    const tong = phan.reduce((s, [, a]) => s + a[i], 0);
    return [`NTC ${tenNam(o, o.years[i])}: ${tien(tong)}`, ...phan.map(([l, a]) => `${l} ${tien(a[i])}${tong > 0 ? ` · ${tyTrong(a[i], tong)}` : ''}`)];
}
const phanKenh = (o) => KENH.slice(1).map(([k, l]) => [l, o.years.map((y) => y.by_channel[k]), MAU_KENH[k]]);
const phanLoai = (o) => o.kinds.map((x) => [LOAI[x.key], x.sales, { tet: '#ec4899', traditional: '#7c3aed', other: '#f59e0b' }[x.key]]);
const choNote = (o, nhieu) => {
    const nhat = o.years.filter((y) => !y.complete).map((y) => tenNam(o, y));
    return [nhat.length && `Màu nhạt: năm chưa đủ 12 tháng — ${nhat.join(' · ')}.`, nhieu && 'Bấm vào một năm trên biểu đồ để xem cơ cấu của năm đó.']
        .filter(Boolean).join(' ');
};

/** Lưới tháng: mỗi ô [tháng, nhãn đọc, dòng chữ khi bấm, tỷ trọng | null], năm mới nhất trước. */
function choLuoi(o) {
    return o.years.slice().reverse().map((y) => ({ nam: ngan(y.label), o: Array.from({ length: 12 }, (_, i) => {
        const p = congThang(y.start, i), m = o.months.find((x) => x.period === p);
        if (!m) return null;
        const t = `T${Number(p.slice(5))}${m.partial ? ` (đến ${dm(o.meta.today)})` : (duSo(o, p) ? '' : ' (vài hoá đơn lẻ)')}`, tt = tyTrong(m.sales, y.sales);
        return y.complete
            ? [p, `Tháng ${my(p)}, NTC ${y.label}: ${tt} bán ra cả năm, ${tien(m.sales)}`,
                `${t} · NTC ${y.label}: ${tt} · ${tien(m.sales)}`, y.sales ? m.sales / y.sales : 0]
            : [p, `Tháng ${my(p)}, NTC ${tenNam(o, y)}: ${tien(m.sales)}, chưa tính tỷ trọng`,
                `${t} · NTC ${tenNam(o, y)}: ${tien(m.sales)} · năm chưa trọn nên chưa tính tỷ trọng`, null];
    }) }));
}

/** Các cột "hết T…" của bảng mùa Tết: tháng nào có ở ít nhất một mùa, trừ tháng cuối cùng (hết tháng cuối = cột Cả mùa). */
const cotMua = (o) => [...new Set(o.seasons.flatMap((s) => s.months.map((m) => (Number(m.period.slice(0, 4)) - s.tet_year) * 12
    + Number(m.period.slice(5)))))].sort((a, b) => a - b).slice(0, -1).map((v) => (v + 11) % 12 + 1);   // T11 = −1, T12 = 0, T1 = 1
const dauMua = (o) => ['Tết', ...cotMua(o).map((t) => `hết T${t}`), 'Cả mùa', 'Trả về', 'Tỷ lệ trả', 'Tăng trưởng (cả mùa)'];
/** Bảng mùa Tết của dữ liệu thử (có mùa Tết tháng 1 và mùa Tết tháng 2). */
function choMua(o) {
    const nay = o.meta.today.slice(0, 7), den = `đến ${dm(o.meta.today)}`;
    return o.seasons.slice().reverse().map((s) => {
        const Y = s.tet_year, thang = thangMua(o, s);
        const co = new Map(s.months.filter((m) => duSo(o, m.period)).map((m) => [m.period, m.sales]));
        const het = cotMua(o).map((_t, i) => {
            const can = thang.slice(0, i + 1);
            if (can.length <= i || !can.every((m) => co.has(m))) return '—';
            return [tien(can.reduce((a, m) => a + co.get(m), 0)), can[i] === nay ? den : ''].filter(Boolean).join(' | ');
        });
        const nhan = Array.from({ length: 12 }, (_, i) => congThang(thang[0], i));   // 12 tháng nhận hàng trả: T11 năm trước → hết T10
        const mo = nay <= nhan[11], thieu = nhan.filter((m) => m <= nay && !duSo(o, m));
        const tra = [mo ? den : '', thieu.length ? `thiếu ${tenThang(thieu)}` : ''].filter(Boolean).join(', ');
        return [`Tết ${Y} | ${dmy(s.tet_date)}`, ...het,
            [tien(s.months.reduce((a, m) => a + m.sales, 0)), ghiChuMua(o, s)].filter(Boolean).join(' | '), [tien(s.returns), tra].filter(Boolean).join(' | '),
            s.complete && !thieu.length ? [pt(s.return_rate), mo ? den : ''].filter(Boolean).join(' | ') : '—', tang(s.growth_pct)];
    });
}
const DAU_HOP = ['Năm TC', 'Hàng Tết (hộp)', 'Truyền thống (hộp)', 'Hàng Tết (bán ra)', 'Truyền thống (bán ra)', 'Khác (bán ra)'];
function choHop(o) {
    const k = Object.fromEntries(o.kinds.map((x) => [x.key, x]));
    return o.years.map((y, i) => [oNam(o, y), so(k.tet.qty[i]), so(k.traditional.qty[i]), tien(k.tet.sales[i]), tien(k.traditional.sales[i]),
        tien(k.other.sales[i])]).reverse();
}

/** Khách / mã cũ chưa khớp: năm chưa nằm trọn ở hệ thống cũ thì trống là chưa biết ("—"), và không đem so. */
const trongCu = (o, fy) => o.years.find((y) => y.fy === fy).end.slice(0, 7) <= o.meta.cutover;
const chuaBiet = (o, y, r, i) => r.old_only && !trongCu(o, y.fy) && ![r.sales, r.net, r.qty].some((v) => v?.[i]);

/** Bảng × năm: {head, rows, total, an (số dòng bị công tắc ẩn), tu (nhãn năm đầu của công tắc), list}. loc: {m, kind, q, gan, k};
 *  rong: màn từ 1100px. Công tắc giữ mọi dòng có số từ năm GỐC của Δ % trở đi, nên không đổi hai số của Δ %. */
function choBang(o, mt, dim, loc, rong) {
    const b = BANG[dim], { m = b.macDinh, kind = '', q = '', gan = true, k = '' } = loc, ys = mt.meta.years, n = ys.length;
    const f = m === 'qty' ? so : tien;
    let main = -1;
    ys.forEach((y, i) => { if (y.complete) main = i; });
    const coTron = main >= 0;
    if (!coTron) main = n - 1;
    const prev = main > 0 && ys[main - 1].fy === ys[main].fy - 1 ? main - 1 : null, tu = prev ?? main, sau = [], cu = [];
    ys.forEach((_, i) => { if (i > main) sau.push(i); else if (i < main - 1) cu.unshift(i); });
    const dau = (i) => { const g = ghiChu(o, ys[i].fy); return ngan(ys[i].label) + (g ? ` (${g})` : ''); };
    const delta = (r) => (prev !== null && coTron && ys[prev].complete && (!r.old_only || trongCu(o, ys[main].fy)) ? soVoi(r[m][main], r[m][prev]) : null);
    const head = [b.cot, dau(main), ...(prev === null ? [] : [dau(prev), 'Δ %']), ...sau.map(dau), ...(rong ? [...cu.map(dau), 'Tổng'] : [])];
    const o1 = (r, i) => (chuaBiet(o, ys[i], r, i) ? '—' : f(r[m][i]));
    const oSo = (r) => [o1(r, main), ...(prev === null ? [] : [o1(r, prev), tang(delta(r))]), ...sau.map((i) => o1(r, i)),
        ...(rong ? [...cu.map((i) => o1(r, i)), f(r[m].reduce((a, v) => a + v, 0))] : [])];
    const khop = mt.rows.filter((r) => (!k || dim !== 'khach' || r.channel === k) && (!kind || r.kind === kind)
        && bo(`${b.ten(r)} ${b.ma(r)}`).includes(bo(q)));
    const list = khop.filter((r) => !gan || ys.some((_, i) => i >= tu && (r.sales[i] || r.net[i] || (r.qty && r.qty[i]))));
    list.sort((x, y) => y[m][main] - x[m][main]);
    const tong = { [m]: ys.map((_, i) => list.reduce((a, r) => a + r[m][i], 0)) };
    return { head, list, an: khop.length - list.length, tu: ys[tu].label,
        rows: list.map((r) => [[squash(b.ten(r)), ...(dim === 'hang' ? [r.item_code] : []), ...(r.old_only ? ['chưa khớp'] : [])].join(' | '), ...oSo(r)]),
        total: list.length ? [`Tổng ${so(list.length)} ${b.dem}`, ...oSo(tong)] : null };
}
/** Hộp chi tiết của một dòng: {title, about, head, rows, total}; cột: năm, số đang xem, tăng trưởng của nó, rồi các số còn lại. */
function choHopChiTiet(o, mt, dim, m, r) {
    const b = BANG[dim], ys = mt.meta.years, cong = (a) => a.reduce((x, v) => x + v, 0);
    const chua = `chưa khớp: chỉ có trong hệ thống cũ, chưa nối được với ${b.dem} nào của hệ thống mới`;
    const about = [dim === 'khach' && `Kênh hiện tại: ${TEN_KENH[r.channel]}`, dim === 'hang' && `Mã ${r.item_code} · Nhóm hàng: ${LOAI[r.kind]}`,
        r.old_only && chua].filter(Boolean).join(' · ');
    const cot = [['qty', 'Hộp', r.qty], ['sales', 'Bán ra', r.sales], ['returns', 'Trả về', r.sales.map((v, i) => v - r.net[i])], ['net', 'Thực bán', r.net]];
    const xem = cot.find((c) => c[0] === m), con = cot.filter((c) => c[0] !== m && c[2]), f = (c, v) => (c[0] === 'qty' ? so(v) : tien(v));
    return { title: squash(b.ten(r)), about,
        head: ['Năm TC', xem[1], `Tăng trưởng (${SO_DO[m].toLowerCase()})`, ...con.map((c) => c[1])],
        rows: ys.map((y, i) => {
            const o1 = (c) => (chuaBiet(o, y, r, i) ? '—' : f(c, c[2][i])), so2 = i && y.complete && ys[i - 1].complete && (!r.old_only || trongCu(o, y.fy));
            return [oNam(o, o.years.find((x) => x.fy === y.fy)), o1(xem), tang(so2 ? soVoi(xem[2][i], xem[2][i - 1]) : null), ...con.map(o1)];
        }).reverse(),
        total: ['Tổng', f(xem, cong(xem[2])), '', ...con.map((c) => f(c, cong(c[2])))] };
}

function choChan(o, k) {
    const { early: e, late: l } = o.meta, hai = o.months.filter((m) => m.source === 'ghep').map((m) => my(m.period));
    const dai = (x) => (x.first === x.last ? my(x.first)
        : `${x.first.slice(0, 4) === x.last.slice(0, 4) ? x.first.slice(5, 7) : my(x.first)}–${my(x.last)}`);
    const tai = k ? ` ở kênh ${TEN_KENH[k]}` : '';
    return `Bán ra, Trả về: trước VAT; Thực bán = Bán ra − Trả về. Đến hết ${my(o.meta.cutover)}: số hệ thống cũ (theo tháng)${tuMoi(o) ? `; từ ${my(tuMoi(o))}: hệ thống mới` : ''}.`
        + (hai.length ? ` ${hai.length > 3 ? `${hai.length} tháng` : `Tháng ${hai.join(', ')}`} có hoá đơn ở cả hai hệ thống: cộng cả hai.` : '')
        + (e ? ` Trước ${my(o.meta.first)}, hệ thống cũ chỉ có vài dòng lẻ (${dai(e)}): bán ra ${tien(e.sales)} · trả về ${tien(e.returns)}${tai}`
            + ' — không cộng vào báo cáo.' : '')
        + (l ? ` Sau mốc, hệ thống cũ còn ghi nhận bán ra ${tien(l.sales)} · trả về ${tien(l.returns)}${tai} (${dai(l)})`
            + ' — không cộng vào báo cáo.' : '');
}

// ─── Trình duyệt ─────────────────────────────────────────────────────────────
let browser;
function watch(page, errors) {
    page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
    page.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('favicon.ico')) errors.push(`${r.status()} ${r.url()}`); });
    page.on('requestfailed', (r) => { if (!/ERR_ABORTED/.test(r.failure()?.errorText || '')) errors.push(`${r.failure()?.errorText} ${r.url()}`); });
}
/** Ghi mọi chữ vẽ lên canvas (con số đầu cột / thanh của biểu đồ) kèm mép phải, mép trên — chạy trong trang. */
function installCanvasSpy() {
    window.__chu = [];
    const goc = CanvasRenderingContext2D.prototype.fillText;
    CanvasRenderingContext2D.prototype.fillText = function (text, x, y, ...r) {
        const w = this.measureText(text).width, a = this.textAlign;
        const left = a === 'center' ? x - w / 2 : (a === 'right' || a === 'end' ? x - w : x);
        window.__chu.push({ id: this.canvas.id, text: String(text), left, right: left + w, y });
        return goc.call(this, text, x, y, ...r);
    };
}
async function ctxOf(mobile, width = 390) {
    const ctx = await browser.newContext(mobile ? { viewport: { width, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 }
        : { viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
    ctx.setDefaultTimeout(20000);
    await ctx.addInitScript(installCanvasSpy);
    return ctx;
}
/** Chờ màn vẽ xong tab t, kênh k (#ls-body[data-view] chỉ có khi đã vẽ) và mọi biểu đồ của tab đã dựng. */
async function xong(page, t = 'tong-quan', k = '') {
    await page.waitForSelector(`#ls-body[data-view="${t}|${k}"]:not([aria-busy])`);
    await page.waitForFunction(() => [...document.querySelectorAll('#ls-body canvas')].every((c) => window.Chart?.getChart(c)));
}
async function mo(base, q, { mobile = false, width, errors, before } = {}) {
    const page = await (await ctxOf(mobile, width)).newPage();
    if (errors) watch(page, errors);
    if (before) await before(page);
    await page.goto(`${base}/bc#/lich-su${q ? `?${q}` : ''}`);
    return page;
}
async function dong(page, tag, errors) {
    check(`${tag}: không lỗi JS / console / HTTP`, !errors.length, errors.slice(0, 5).join(' | '));
    await page.context().close();
}
/** Chờ hai khung hình — Chart.js gom sự kiện chuột / chạm sang khung hình kế. */
const khungHinh = (page) => page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok))));
const hashOf = (page) => page.evaluate(() => location.hash);
const txt = (page, sel) => page.evaluate((s) => document.querySelector(s)?.textContent ?? null, sel).then((s) => (s === null ? null : squash(s)));

async function post(page, base, method, args = {}) {
    const r = await page.request.post(`${base}/api/method/${method}`, { form: args });
    return { status: r.status(), j: await r.json().catch(() => ({})) };
}
/** Ghi các lượt màn gọi bc.api.ls.*. */
function record(page) {
    const log = [];
    page.on('request', (r) => {
        const m = /\/api\/method\/(bc\.api\.ls\.\w+)/.exec(r.url());
        if (m) log.push([m[1].split('.').pop(), Object.fromEntries(new URLSearchParams(r.postData() || ''))]);
    });
    return { get: () => log.map(([m, a]) => `${m}${J(a)}`), clear: () => { log.length = 0; } };
}
const tra = (message) => ({ status: 200, contentType: 'application/json', body: JSON.stringify({ message }) });
const fail500 = (route) => route.fulfill({ status: 500, contentType: 'application/json',
    body: J({ exc_type: 'Exception', exception: 'Exception: hỏng thử' }) });

// ─── Đọc màn ─────────────────────────────────────────────────────────────────
/** Bảng (components/data-table.js) trong sel: tiêu đề (bỏ mũi tên sắp xếp), dòng, dòng tổng; ô = "chính | phụ | nhãn". */
const docBang = (page, sel) => page.evaluate((s) => {
    const t = document.querySelector(`${s} table.bc-table`);
    if (!t) return null;
    const sq = (x) => x.replace(/\s+/g, ' ').trim();
    const o = (td) => {
        const c = td.cloneNode(true), phu = [];
        c.querySelectorAll('.bc-sort-ico').forEach((x) => x.remove());
        c.querySelectorAll('.ls-sub, .ls-tag').forEach((x) => { phu.push(sq(x.textContent)); x.remove(); });
        return [sq(c.textContent), ...phu].join(' | ');
    };
    const rows = [...t.tBodies[0].rows], tong = rows.filter((r) => r.classList.contains('bc-row-total'));
    return { head: [...t.tHead.rows[0].cells].map(o), rows: rows.filter((r) => !tong.includes(r)).map((r) => [...r.cells].map(o)),
        total: tong.length ? [...tong[0].cells].map(o) : null };
}, sel);
/** Như docBang nhưng đi hết các trang (rồi về trang đầu). */
async function docHet(page, sel) {
    const ra = await docBang(page, sel);
    if (!ra) return null;
    const nut = (d) => page.evaluate(([s, dir]) => {
        const b = document.querySelector(`${s} .bc-pager-btn[data-dir="${dir}"]`);
        if (!b || b.disabled) return false;
        b.click();
        return true;
    }, [sel, d]);
    while (await nut('1')) ra.rows.push(...(await docBang(page, sel)).rows);
    while (await nut('-1')) { /* về trang đầu */ }
    return ra;
}
const docThe = (page) => page.evaluate(() => {
    const sq = (x) => x.replace(/\s+/g, ' ').trim();
    return [...document.querySelectorAll('#ls-kpi > .bc-stat')].map((c) => [
        sq(c.querySelector('.bc-stat-label').textContent), sq(c.querySelector('.bc-stat-value').textContent),
        ...[...c.querySelectorAll('.bc-stat-row')].map((r) => [sq(r.children[0].textContent), sq(r.children[1].textContent)])]);
});
/** Biểu đồ id: chiều, nhãn, từng dãy (nhãn, số, màu cột), chữ con số vẽ sau cùng (n chữ), có chữ nào tràn khung không. */
const docBieuDo = (page, id) => page.evaluate((i) => {
    const c = window.Chart.getChart(i), n = c.data.labels.length;
    window.__chu = [];
    c.draw();
    const chu = window.__chu.filter((x) => x.id === i).slice(-n);
    return { chieu: c.options.indexAxis, nhan: c.data.labels.map((x) => [].concat(x).join(' | ')),
        day: c.data.datasets.map((d) => [d.label, d.data.slice(), d.backgroundColor.slice()]),
        chu: chu.map((x) => x.text), tran: chu.filter((x) => x.left < 0 || x.right > c.width || x.y < 8 || x.y > c.height).map((x) => x.text) };
}, id);
const docCoCau = (page, id) => page.$$eval(`#${id}-mix .ls-mix > *`, (l) => l.map((x) => x.textContent.replace(/\s+/g, ' ').trim()));
const docLuoi = (page) => page.evaluate(() => {
    const line = document.getElementById('ls-heat-line');
    const dauTien = line.textContent;
    const chon = document.querySelector('.ls-cell[aria-pressed="true"]').dataset.lsCell;
    const docO = (td) => {   // bấm từng ô rồi đọc dòng chữ dưới lưới
        const b = td.querySelector('button');
        if (!b) return td.textContent.trim() ? 'ô trống có chữ' : null;
        b.click();
        const bg = getComputedStyle(b), rgb = (bg.backgroundColor.match(/[\d.]+/g) || []).map(Number);
        return { p: b.dataset.lsCell, aria: b.getAttribute('aria-label').replace(/\s+/g, ' '), line: line.textContent.replace(/\s+/g, ' ').trim(), chu: b.textContent.trim(),
            gach: bg.backgroundImage !== 'none', sang: 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2],
            chon: document.querySelectorAll('.ls-cell[aria-pressed="true"]').length === 1 };
    };
    const rows = [...document.querySelectorAll('.ls-heat tbody tr')].map((tr) => ({ nam: tr.cells[0].textContent.trim(), o: [...tr.cells].slice(1).map(docO) }));
    document.querySelector(`[data-ls-cell="${chon}"]`).click();
    return { dau: [...document.querySelectorAll('.ls-heat thead th')].map((x) => x.textContent.trim()), rows, chon, dauTien, sau: line.textContent };
});
/** Bố cục trong khung (mặc định: thanh tab + thân màn): tràn ngang trang, khung bảng ra khỏi thẻ, phần tử ngoài khung cuộn vượt mép
 *  phải, chữ bị cắt, cụm số gãy dòng, dòng chữ mở đầu bằng dấu "·", chữ tăng / giảm sai màu. [] = ổn. */
const docBoCuc = (page, khung = '#ls-bar, #ls-body') => page.evaluate((k) => {
    const w = document.documentElement.clientWidth, loi = [], goc = [...document.querySelectorAll(k)];
    if (document.scrollingElement.scrollWidth > w) loi.push(`trang cuộn ngang ${document.scrollingElement.scrollWidth} > ${w}`);
    goc.flatMap((g) => [...g.querySelectorAll('*')]).forEach((e) => {
        const chu = e.textContent.trim().slice(0, 40);
        if (e.matches('.ls-nb') && e.getClientRects().length > 1) loi.push(`gãy dòng: ${chu}`);
        if (e.matches('.bc-up, .bc-down') && (chu[0] === '▲') !== e.matches('.bc-up')) loi.push(`sai màu: ${chu}`);
        if (e.matches('.bc-table-scroll')) {   // khung bảng được lấn sang lề thẻ, không được ra khỏi thẻ
            const a = e.getBoundingClientRect(), b = e.closest('.bc-card, .bc-modal-content').getBoundingClientRect();
            if (a.left < b.left || a.right > b.right) loi.push(`bảng ra khỏi thẻ ${Math.round(Math.max(b.left - a.left, a.right - b.right))}px`);
        }
        if (e.closest('.bc-table-scroll')) return;
        const r = e.getBoundingClientRect();
        if (r.width && r.right > w + 0.5) loi.push(`vượt mép phải: ${e.className || e.tagName} ${Math.round(r.right)}`);
        if (chu && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX === 'hidden') loi.push(`chữ bị cắt: ${chu}`);
        if (!e.matches('.bc-note, .ls-heat-line, .ls-about')) return;
        const mep = r.left + parseFloat(getComputedStyle(e).paddingLeft), doc = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), rg = document.createRange();
        for (let t = doc.nextNode(); t; t = doc.nextNode()) {
            for (let i = t.data.indexOf('·'); i >= 0; i = t.data.indexOf('·', i + 1)) {
                rg.setStart(t, i); rg.setEnd(t, i + 1);
                if (rg.getBoundingClientRect().left < mep + 6) loi.push(`dòng mở đầu bằng "·": ${t.data.slice(i, i + 30)}`);
            }
        }
    });
    return loi.slice(0, 5);
}, khung);

// ─── So một tab đang hiện với phản hồi API ───────────────────────────────────
async function soBieuDo(page, tag, o, id, phan, dung) {
    const c = await docBieuDo(page, id), n = o.years.length, iTai = (i) => (dung ? i : n - 1 - i);
    const tong = o.years.map((_, i) => phan.reduce((s, [, a]) => s + a[iTai(i)], 0));
    check(`${tag} biểu đồ: ${dung ? 'cột đứng, năm cũ → mới' : 'thanh ngang, năm mới nhất trên cùng'}, nhãn năm có ghi chú`, c.chieu === (dung ? 'x' : 'y')
        && J(c.nhan) === J(o.years.map((_, i) => [o.years[iTai(i)].label, ...phanNam(o, o.years[iTai(i)].fy)].join(' | '))), J([c.chieu, c.nhan]));
    same(`${tag} biểu đồ: dữ liệu từng dãy = API; năm chưa trọn nhạt màu`, c.day,
        phan.map(([l, a, mau]) => [l, o.years.map((_, i) => a[iTai(i)]), o.years.map((_, i) => (o.years[iTai(i)].complete ? mau : `${mau}59`))]));
    check(`${tag} biểu đồ: số ghi ở đầu mỗi cột = tổng năm, không bị cắt`, J(c.chu) === J(tong.map(tien)) && !c.tran.length, J([c.chu, tong.map(tien), c.tran]));
}

async function soTongQuan(page, tag, o, k, dung) {
    same(`${tag} bốn thẻ số`, await docThe(page), choThe(o));
    const phan = k ? [['Bán ra', o.years.map((y) => y.sales), MAU_KENH[k]]] : phanKenh(o);
    await soBieuDo(page, tag, o, 'ls-year-chart', phan, dung);
    check(`${tag} ghi chú dưới biểu đồ`, await txt(page, '#ls-year-chart-note') === choNote(o, !k), await txt(page, '#ls-year-chart-note'));
    const tron = o.years.map((y, i) => (y.complete ? i : -1)).filter((i) => i >= 0).pop() ?? o.years.length - 1;
    same(`${tag} dòng cơ cấu theo kênh mở đầu ở năm trọn mới nhất`, await docCoCau(page, 'ls-year-chart'), k ? [] : choCoCau(o, phan, tron));
    const b = await docBang(page, '#ls-year-table');
    same(`${tag} bảng năm: tiêu đề`, b.head, ['Năm TC', 'Bán ra', 'Trả về', 'Thực bán', 'Tỷ lệ trả', 'Tăng trưởng (bán ra)']);
    same(`${tag} bảng năm: mọi ô, mới nhất trước`, b.rows, choBangNam(o));
    same(`${tag} bảng năm: số đầy đủ khi rê chuột`, await page.$$eval('#ls-year-table tbody [title]', (l) => l.map((x) => x.title)),
        o.years.slice().reverse().flatMap((y) => [y.sales, y.returns, y.sales - y.returns].map((v) => `${nghin(v)} ₫`)));
    const l = await docLuoi(page), cho = choLuoi(o), dau = Number(o.years[0].start.slice(5, 7));
    same(`${tag} lưới tháng: 12 tháng từ tháng đầu năm TC`, l.dau, ['NTC', ...Array.from({ length: 12 }, (_, i) => `T${(dau - 1 + i) % 12 + 1}`)]);
    same(`${tag} lưới tháng: nhãn đọc + dòng chữ khi bấm của mọi ô, không số nào in trong ô`,
        l.rows.map((r) => [r.nam, ...r.o.map((x) => x && [x.p, x.aria, x.line, x.chu, x.chon])]),
        cho.map((r) => [r.nam, ...r.o.map((x) => x && [x[0], x[1], x[2], '', true])]));
    // Màu: tỷ trọng lớn hơn thì ô phải tối hơn; năm chưa trọn thì gạch chéo, không tô theo tỷ trọng.
    const oMau = l.rows.flatMap((r, i) => r.o.map((x, j) => x && { ...x, tt: cho[i].o[j][3] })).filter(Boolean);
    const xep = oMau.filter((x) => x.tt !== null).sort((a, b2) => a.tt - b2.tt);
    check(`${tag} lưới tháng: tỷ trọng càng cao ô càng đậm, năm chưa trọn gạch chéo`, xep.every((x, i) => !i || x.sang <= xep[i - 1].sang + 1)
        && (!xep.length || xep[0].sang - xep[xep.length - 1].sang > 100) && oMau.every((x) => x.gach === (x.tt === null)),
    J(xep.map((x) => [x.p, Math.round(x.sang)])));
    const cao = o.months.filter((m) => !o.years.some((y) => y.complete) || m.fy === o.years[tron].fy).sort((a, b2) => b2.sales - a.sales)[0].period;
    const dongCao = cho.flatMap((r) => r.o).find((x) => x && x[0] === cao)[2];
    check(`${tag} lưới tháng: mở đầu ở tháng cao nhất của năm trọn mới nhất (chưa có năm trọn: của mọi năm)`,
        l.chon === cao && squash(l.dauTien) === dongCao && squash(l.sau) === dongCao, `${l.chon} ${l.dauTien}`);
    const max = Math.max(0, ...xep.map((x) => x.tt));
    const key = [xep.length && `Nhạt = ít (0%) đậm = nhiều (${tyTrong(max, 1)})`, oMau.some((x) => x.tt === null) && 'Năm chưa trọn: chỉ có số tiền'];
    check(`${tag} lưới tháng: chú giải nói rõ nhạt / đậm là gì`, await txt(page, '.ls-heat-key') === key.filter(Boolean).join(' '), await txt(page, '.ls-heat-key'));
}

async function soTet(page, tag, o, k, dung) {
    const b = await docBang(page, '#ls-seasons');
    same(`${tag} bảng mùa Tết: tiêu đề`, b.head, dauMua(o));
    same(`${tag} bảng mùa Tết: mọi ô, mùa mới nhất trước`, b.rows, choMua(o));
    check(`${tag} chú thích mùa Tết: từ tháng nào, trả về 12 tháng, mùa ngắn dài khác nhau`, await txt(page, '#ls-seasons .bc-note')
        === `Mùa Tết = hàng Tết bán ra từ T${o.meta.season_start_month} năm trước đến hết tháng có mùng 1 Tết. Trả về = hàng Tết khách trả trong`
        + ` 12 tháng kể từ T${o.meta.season_start_month}.` + ' Tết rơi vào tháng 1 thì mùa ngắn hơn một tháng, nên tăng trưởng giữa hai mùa có phần do số tháng khác nhau.', await txt(page, '#ls-seasons .bc-note'));
    await soBieuDo(page, tag, o, 'ls-kind-chart', phanLoai(o), dung);
    const tron = o.years.map((y, i) => (y.complete ? i : -1)).filter((i) => i >= 0).pop();
    same(`${tag} dòng cơ cấu theo nhóm hàng`, await docCoCau(page, 'ls-kind-chart'), choCoCau(o, phanLoai(o), tron));
    const h = await docBang(page, '#ls-boxes');
    same(`${tag} bảng hộp: tiêu đề`, h.head, DAU_HOP);
    same(`${tag} bảng hộp: mọi ô`, h.rows, choHop(o));
}

const tieuDe = (dim, m, k) => `${SO_DO[m]} theo ${BANG[dim].theo}, từng năm tài chính${k ? ` — kênh ${TEN_KENH[k]}` : ''}`;
async function soBang(page, tag, o, mt, dim, loc, rong) {
    const w = choBang(o, mt, dim, loc, rong), g = await docHet(page, '#ls-table'), b = BANG[dim], m = loc.m || b.macDinh;
    check(`${tag} tiêu đề thẻ`, await txt(page, '#ls-matrix-title') === tieuDe(dim, m, loc.k), await txt(page, '#ls-matrix-title'));
    if (!w.list.length) {
        check(`${tag} không dòng nào khớp → câu báo trống`, !g && (await txt(page, '#ls-table .bc-empty-title'))
            === `Không có ${b.dem} nào khớp${w.an ? ' — tắt công tắc để xem cả các năm trước' : ''}`, await txt(page, '#ls-table'));
        return w;
    }
    same(`${tag} tiêu đề cột`, g?.head, w.head);
    same(`${tag} mọi dòng, mọi trang (${w.rows.length} dòng), xếp theo năm trọn mới nhất`, g?.rows, w.rows);
    same(`${tag} dòng tổng`, g?.total, w.total);
    check(`${tag} công tắc ghi năm gốc của Δ %, dòng báo số ${b.dem} đang bị nó ẩn (${w.an})`, await txt(page, '#ls-hidden')
        === (w.an ? `Đang ẩn ${so(w.an)} ${b.dem} không phát sinh từ NTC ${w.tu} đến nay — dòng Tổng không gồm các ${b.dem} này.` : null)
        && await txt(page, '.ls-switch') === `Chỉ ${b.dem} có phát sinh từ NTC ${w.tu}`, `${await txt(page, '#ls-hidden')} ${await txt(page, '.ls-switch')}`);
    const tron = o.years.filter((y) => y.complete), c = tron[tron.length - 1];
    const note = ['Bấm vào một dòng để xem đủ các năm.',
        tron.length > 1 && tron[tron.length - 2].fy === c.fy - 1 && `Δ % = NTC ${c.label} so với NTC ${tron[tron.length - 2].label}.`,
        rong && `Tổng = cộng từ ${my(o.meta.first)} đến ${duSo(o, o.meta.today.slice(0, 7)) ? dmy(o.meta.today) : `hết ${my(o.meta.last)}`}.`,
        m === 'qty' && 'Số hộp đã trừ hộp khách trả.',
        w.list.some((r) => r.old_only) && `“chưa khớp” = ${b.dem} chỉ có trong hệ thống cũ, chưa nối được với ${b.dem} nào của hệ thống mới; có thể đang ${
            dim === 'hang' ? 'bán dưới mã' : 'mua dưới tên'} khác nên năm đã sang hệ thống mới để “—”.`,
        dim === 'khach' && loc.k && 'Kênh ở bảng này là kênh hiện tại của khách nên tổng có thể khác tab Tổng quan (tính theo kênh lúc bán).',
        dim === 'hang' && 'Không gồm hàng đang ẩn và phần hệ thống cũ không ghi rõ mã nên tổng có thể thấp hơn tab Tổng quan.',
        dim === 'tinh' && w.list.some((r) => r.province === 'Khác') && '“Khác” = không xác định được tỉnh.'].filter(Boolean).join(' ');
    check(`${tag} chú thích dưới bảng`, await txt(page, '#ls-table-note') === note, `${await txt(page, '#ls-table-note')} ≠ ${note}`);
    return w;
}

const docHop = async (page) => {
    const b = await docBang(page, '#bc-modal-mount #ls-row-years');
    return { title: await txt(page, '#bc-modal-mount .bc-modal-title'), about: (await txt(page, '#bc-modal-mount .ls-about')) || '', ...b };
};
/** Chữ ở cột Tăng trưởng / Δ % (tiêu đề + mọi dòng) của bảng trong sel thừa ra ngoài khung bao nhiêu px; ≤ 0 = thấy trọn mà không phải cuộn ngang. */
const thuaTang = (page, sel) => page.evaluate((s) => {
    const khung = document.querySelector(`${s} .bc-table-scroll`), mep = khung.getBoundingClientRect().left + khung.clientLeft + khung.clientWidth;
    const cot = [...khung.querySelectorAll('thead th')].findIndex((x) => /^(Tăng trưởng|Δ %)/.test(x.textContent.trim()));
    const phai = (o) => { const r = document.createRange(); r.selectNodeContents(o); return r.getBoundingClientRect().right; };
    return Math.ceil(Math.max(...[...khung.querySelectorAll('tr')].map((tr) => phai(tr.cells[cot]))) - mep);
}, sel);
/** Mở hộp chi tiết của n dòng đầu trang đang hiện rồi so với chuỗi năm của dòng đó. */
async function soHop(page, tag, o, mt, dim, m, list, n) {
    const loi = [];
    for (let i = 0; i < Math.min(n, list.length); i++) {
        await page.evaluate((j) => document.querySelectorAll('#ls-table tbody tr .ls-name')[j].click(), i);
        const g = await docHop(page), w = choHopChiTiet(o, mt, dim, m, list[i]);
        if (J(g) !== J(w)) loi.push(`${J(g)} ≠ ${J(w)}`);
        if (!i) {
            loi.push(...await docBoCuc(page, '#bc-modal-mount'));
            const thua = await thuaTang(page, '#ls-row-years');
            if (thua > 0) loi.push(`cột Tăng trưởng của hộp bị cắt ${thua}px`);
        }
        await page.keyboard.press('Escape');
        if (await page.$('#bc-modal-mount.bc-show')) loi.push('ESC không đóng hộp');
        if (await tenDangChon(page) !== i) loi.push(`đóng hộp, tiêu điểm không về tên vừa bấm: ${await tenDangChon(page)} ≠ ${i}`);
    }
    check(`${tag} hộp chi tiết của ${Math.min(n, list.length)} dòng đầu: đủ mọi năm, tổng, tăng trưởng, không tràn; đóng thì về tên vừa bấm`, !loi.length, loi[0]);
}
/** Tiêu điểm bàn phím đang ở tên của dòng thứ mấy; -1 = không ở tên nào. */
const tenDangChon = (page) => page.evaluate(() => [...document.querySelectorAll('#ls-table tbody tr .ls-name')].indexOf(document.activeElement));
/** Công tắc phải giữ hình của nó dù trang có luật ô checkbox của Frappe (server.py). */
async function soCongTac(page, tag) {
    const g = await page.$eval('#ls-recent', (e) => { const k = getComputedStyle(e); return [`${e.offsetWidth}×${e.offsetHeight}`, k.margin, k.borderWidth, k.boxShadow, k.backgroundImage.split('(')[0], k.backgroundSize]; });
    same(`${tag} công tắc giữ đúng hình, không thành ô checkbox của Frappe`, g, ['42×24', '0px', '1px', 'none', 'linear-gradient', 'auto']);
}

const chonTab = (page, t) => page.click(`#ls-bar [data-tab-key="${t}"]`);
async function chonKenh(page, t, k) { await page.selectOption('#ls-k', k); await xong(page, t, k); }

// ═══ Lượt "đủ số": so mọi số, hai vai × hai bề rộng ═══════════════════════════
async function docApi(base) {
    const page = await (await ctxOf(false)).newPage(), d = { o: {}, mt: {} };
    for (const [k] of KENH) {
        const a = k ? { channel: k } : {};
        d.o[k] = (await post(page, base, TQ, a)).j.message;
        for (const dim of Object.keys(BANG)) d.mt[`${dim}|${k}`] = (await post(page, base, MT, { dim, ...a })).j.message;
    }
    d.tt = (await post(page, admin, 'bc.api.ls_nap.get_status')).j.message;
    await page.context().close();
    return d;
}

async function soDuSo(d, vai, base, mobile) {
    const tag = `[${vai} ${mobile ? '390px' : '1280px'}]`, errors = [], o = d.o[''];
    const page = await mo(base, '', { mobile, errors });
    await xong(page);
    const build = await page.evaluate(() => window.BC?.build);
    check(`${tag} dấu build shell = www/bc.py`, !!build && build === SHELL_BUILD, `${build} / ${SHELL_BUILD}`);
    check(`${tag} đầu màn: tên + khoảng dữ liệu`, await txt(page, '.bc-view-banner-title') === 'Lịch sử bán hàng'
        && await txt(page, '#ls-sub') === choDau(o), await txt(page, '#ls-sub'));
    same(`${tag} năm tab + sáu lựa chọn kênh`, await page.evaluate(() => [[...document.querySelectorAll('#ls-bar .bc-tab')].map((x) => x.textContent.trim()),
        [...document.querySelectorAll('#ls-k option')].map((x) => [x.value, x.textContent])]), [TAB.map(([, l]) => l), KENH]);
    for (const [t, ten] of TAB) {
        const g = `${tag} ${ten}:`;
        if (t !== 'tong-quan') await chonTab(page, t);
        await xong(page, t);
        check(`${g} URL`, await hashOf(page) === `#/lich-su${t === 'tong-quan' ? '' : `?t=${t}`}`, await hashOf(page));
        if (t === 'tong-quan') {
            await soTongQuan(page, g, o, '', !mobile);
            const thua = await thuaTang(page, '#ls-year-table');
            check(`${g} bảng năm: cột Tăng trưởng hiện trọn trong thẻ, không phải cuộn ngang mới thấy`, thua <= 0, `thừa ${thua}px`);
        } else if (t === 'tet') await soTet(page, g, o, '', !mobile);
        else {
            const mt = d.mt[`${t}|`], w = await soBang(page, g, o, mt, t, {}, !mobile);
            await soHop(page, g, o, mt, t, BANG[t].macDinh, w.list, 15);
            // Bảng khách, bảng tỉnh có đủ mọi khách / tỉnh: dù công tắc đang bật, dòng Tổng phải ra đúng số của tab Tổng quan
            if (t !== 'hang') {
                same(`${g} dòng tổng = tab Tổng quan (hai năm trọn + tăng trưởng)`, (await docBang(page, '#ls-table')).total.slice(1, 4),
                    [tien(o.years[3].sales), tien(o.years[2].sales), tang(o.years[3].growth_pct)]);
            }
            const thua = await thuaTang(page, '#ls-table');
            check(`${g} hai năm trọn + Δ % hiện trọn trong thẻ, không phải cuộn ngang mới thấy`, thua <= 0, `thừa ${thua}px`);
        }
        check(`${g} chân màn`, await txt(page, '#ls-foot') === choChan(o, ''), `${await txt(page, '#ls-foot')} ≠ ${choChan(o, '')}`);
        const bc = await docBoCuc(page);
        check(`${g} không cuộn ngang, không số nào gãy dòng, mũi tên tăng / giảm đúng màu`, !bc.length, bc.join(' | '));
    }
    await dong(page, tag, errors);
}

/** Năm kênh trên cả năm tab: số đổi theo kênh, URL mang kênh. Một vai, mỗi kênh một trang (mở thẳng bằng URL). */
async function soKenh(d, vai, base, mobile, k) {
    const tag = `[${vai} ${mobile ? '390px' : '1280px'} kênh ${TEN_KENH[k]}]`, errors = [], o = d.o[k];
    const page = await mo(base, `k=${k}`, { mobile, errors });
    const loi = [];
    for (const [t, ten] of TAB) {
        const g = `${tag} ${ten}:`;
        if (t !== 'tong-quan') await chonTab(page, t);
        await xong(page, t, k);
        const url = `#/lich-su?${t === 'tong-quan' ? '' : `t=${t}&`}k=${k}`;
        if (await hashOf(page) !== url || await page.$eval('#ls-k', (e) => e.value) !== k) loi.push(`${t}: ${await hashOf(page)}`);
        if (t === 'tong-quan') await soTongQuan(page, g, o, k, !mobile);
        else if (t === 'tet') await soTet(page, g, o, k, !mobile);
        else await soBang(page, g, o, d.mt[t === 'khach' ? 'khach|' : `${t}|${k}`], t, { k }, !mobile);
        if (await txt(page, '#ls-foot') !== choChan(o, k)) loi.push(`${t}: ${await txt(page, '#ls-foot')}`);
        loi.push(...await docBoCuc(page));
    }
    check(`${tag} URL + ô chọn mang kênh, chân màn, bố cục trên cả năm tab`, !loi.length, loi.join(' | '));
    await dong(page, tag, errors);
}

/** Điều phải đúng với dữ liệu thử, viết tay (không suy từ phản hồi): năm nào trọn, mùa nào liệt kê, công tắc báo cáo tắt. */
function soViet(d) {
    const o = d.o[''], hai = o.meta.today === '2026-12-15';
    soDinhDang();
    same('dữ liệu thử: số cũ 01/2023 – 04/2026, năm trọn 2023–24 · 2024–25 · 2025–26, năm đang chạy 2026–27',
        [o.meta.first, o.meta.cutover, ...o.years.map((y) => `${y.label}${y.complete ? ' trọn' : ''}${y.running ? ' chạy' : ''}`)],
        ['2023-01', '2026-04', '2022–23', '2023–24 trọn', '2024–25 trọn', '2025–26 trọn', '2026–27 chạy']);
    const nghi = d.mt['khach|'].rows.find((r) => r.customer_id === 'KH-UI-NGHI');
    same('dữ liệu thử: một khách chỉ mua ở NTC 2024–25, bằng hoá đơn lùi ngày trên hệ thống mới; không tháng hở',
        [nghi?.sales.map((v) => v > 0), o.months.filter((m) => m.source === 'ghep').map((m) => m.period), o.meta.gap], [[false, false, true, false, false], ['2023-08', '2024-08'], []]);
    check('chân màn viết tay: hệ thống mới từ 05/2026, không phải từ hoá đơn lùi ngày 08/2023', choChan(o, '').includes('Đến hết 04/2026: số hệ thống cũ'
        + ' (theo tháng); từ 05/2026: hệ thống mới. Tháng 08/2023, 08/2024 có hoá đơn ở cả hai hệ thống: cộng cả hai. Trước'), choChan(o, ''));
    // Ba dòng lẻ trước 01/2023 (11/2009 NPP, 06/2021 Du lịch, 12/2022 MT 9 tỷ): chỉ có ở chân màn, theo đúng kênh
    const le = (k) => (/ Trước 01\/2023, hệ thống cũ chỉ có vài dòng lẻ (.*?báo cáo\.)/.exec(choChan(d.o[k], k)) || ['', ''])[1];
    const khong = ' — không cộng vào báo cáo.';
    same('chân màn viết tay: số cũ lẻ trước 01/2023, mọi kênh và từng kênh', KENH.map(([k]) => le(k)), [
        `(11/2009–12/2022): bán ra 9 tỷ · trả về 500k${khong}`, `(11/2009): bán ra 3 tr · trả về 0 ở kênh NPP${khong}`,
        `(12/2022): bán ra 9 tỷ · trả về 0 ở kênh MT${khong}`, `(06/2021): bán ra 2 tr · trả về 500k ở kênh Du lịch${khong}`, '', '']);
    check(`dữ liệu thử: ${hai ? 'ngày 15/12 có mùa Tết 2027 đang chạy' : 'ngày 27/10 chưa có mùa Tết 2027'}`, o.seasons.map((s) => s.tet_year).join()
        === `2023,2024,2025,2026${hai ? ',2027' : ''}` && o.seasons.some((s) => s.running) === hai, J(o.seasons.map((s) => s.tet_year)));
    const tung = o.years.map((_, i) => KENH.slice(1).map(([k]) => d.o[k].years[i].sales));   // bán ra từng kênh của từng năm
    check('dữ liệu thử: năm kênh cộng lại = mọi kênh, không kênh nào trùng số mọi kênh',
        o.years.every((y, i) => tung[i].reduce((a, v) => a + v, 0) === y.sales && tung[i].every((v) => v < y.sales)), J(tung));
    check('dữ liệu thử: công tắc "Dùng trong báo cáo" đang TẮT', d.tt && !d.tt.in_reports, J(d.tt).slice(0, 300));
    check('dữ liệu thử: có khách và mã chưa khớp, có khách / mã / tỉnh chỉ phát sinh các năm trước', ['khach', 'hang'].every((x) => d.mt[`${x}|`].rows.some((r) => r.old_only))
        && ['khach', 'hang', 'tinh'].every((x) => choBang(o, d.mt[`${x}|`], x, {}, false).an > 0)
        && ['khach', 'hang'].every((x) => d.mt[`${x}|`].rows.some((r) => r.old_only && chuaBiet(o, d.mt[`${x}|`].meta.years.at(-1), r, d.mt[`${x}|`].meta.years.length - 1))));
}

// ═══ Lượt "đủ số": thao tác ═══════════════════════════════════════════════════
const kichBan = [];
const loiNgan = (e) => e.message.split('\n').slice(0, 3).join(' ');
/** Một kịch bản = một trang riêng; ném lỗi giữa chừng → một mục trượt, các kịch bản khác vẫn chạy. */
const them = (ten, fn) => kichBan.push(async (d) => {
    const errors = [];
    let page;
    try { page = await fn(d, ten, errors); } catch (e) { check(`${ten}: kịch bản chạy hết`, false, loiNgan(e)); return; }
    await dong(page, ten, errors);
});

them('URL', async (d, tag, errors) => {
    const page = await mo(viewer, 't=hang&k=mt', { errors });
    await xong(page, 'hang', 'mt');
    await soBang(page, `${tag} mở thẳng ?t=hang&k=mt:`, d.o.mt, d.mt['hang|mt'], 'hang', { k: 'mt' }, true);
    await page.reload();
    await xong(page, 'hang', 'mt');
    check(`${tag} tải lại trang giữ tab + kênh`, await hashOf(page) === '#/lich-su?t=hang&k=mt' && await page.$eval('#ls-k', (e) => e.value) === 'mt'
        && await txt(page, '#ls-bar .bc-tab.bc-active') === 'Sản phẩm', await hashOf(page));
    await chonKenh(page, 'hang', '');
    check(`${tag} chọn lại "Tất cả" → bỏ k khỏi URL`, await hashOf(page) === '#/lich-su?t=hang', await hashOf(page));
    await chonTab(page, 'tong-quan');
    await xong(page);
    check(`${tag} về Tổng quan → URL gọn`, await hashOf(page) === '#/lich-su', await hashOf(page));
    await page.goto('about:blank');
    await page.goto(`${viewer}/bc#/lich-su?t=abc&k=xyz`);
    await xong(page);
    check(`${tag} t / k lạ → Tổng quan, mọi kênh`, await txt(page, '#ls-bar .bc-tab.bc-active') === 'Tổng quan' && await page.$eval('#ls-k', (e) => e.value) === '');
    return page;
});

them('Đi rồi về', async (d, tag, errors) => {
    const page = await mo(viewer, 't=khach', { errors });
    await page.setViewportSize({ width: 1280, height: 480 });   // cửa sổ thấp: tab nào cũng dài hơn màn hình, có chỗ mà cuộn
    await xong(page, 'khach');
    const dang = () => page.evaluate(() => ['ls-m', 'ls-kind', 'ls-q', 'ls-recent'].map((i) => { const e = document.getElementById(i); return e && (e.type === 'checkbox' ? e.checked : e.value); }));
    const goc = { khach: await dang() }, chon = {};
    await page.selectOption('#ls-m', 'net');
    await page.fill('#ls-q', 'npp');
    await page.click('#ls-recent');
    await page.waitForTimeout(250);
    chon.khach = await dang();
    await chonTab(page, 'hang'); await xong(page, 'hang');
    goc.hang = await dang();
    await page.selectOption('#ls-m', 'sales');
    await page.selectOption('#ls-kind', 'tet');
    chon.hang = await dang();
    const xem = async () => { const ra = { hang: await dang() }; await chonTab(page, 'khach'); await xong(page, 'khach'); ra.khach = await dang(); await chonTab(page, 'hang'); await xong(page, 'hang'); return ra; };
    const roi = async () => { await page.click('#bc-sidebar a[data-route="/thang"]'); await page.waitForSelector('#th-wrap canvas'); };
    for (const [ten, viec] of [['Quay lại', async () => { await roi(); await page.goBack(); }], ['tải lại trang', () => page.reload()],
        ['↻', async () => { await page.click('#bc-btn-refresh'); await page.waitForFunction(() => !document.querySelector('#bc-btn-refresh.bc-spin')); }]]) {
        const y = await page.evaluate(() => { scrollTo(0, (document.documentElement.scrollHeight - innerHeight) / 2); return Math.round(scrollY); });
        await viec();
        await xong(page, 'hang');
        const cho = await page.waitForFunction((c) => Math.abs(scrollY - c) < 3, y, { timeout: 8000 }).then(() => y > 200, () => false), nay = await page.evaluate(() => scrollY);
        const ra = await xem();
        check(`${tag} ${ten}: đúng chỗ đang đọc, hai tab Khách hàng, Sản phẩm còn đúng số đo, nhóm hàng, chữ tìm, công tắc vừa chọn`, cho && J([ra.khach, ra.hang]) === J([chon.khach, chon.hang])
            && ['khach', 'hang'].every((k) => J(goc[k]) !== J(chon[k])), J([y, nay, ra, chon, goc]));
    }
    await soBang(page, `${tag} bảng sau khi quay lại:`, d.o[''], d.mt['hang|'], 'hang', { m: 'sales', kind: 'tet' }, true);
    await roi();
    await page.click('#bc-sidebar a[data-route="/lich-su"]');
    await xong(page);
    const lai = await (async () => { await chonTab(page, 'hang'); await xong(page, 'hang'); return xem(); })();
    check(`${tag} mở lại từ menu: hai tab về mặc định`, J([lai.khach, lai.hang]) === J([goc.khach, goc.hang]), J([lai, goc]));
    await page.selectOption('#ls-m', 'sales');
    await page.fill('#ls-q', 'a');
    await page.waitForTimeout(250);
    const hai = [await dang()];
    await page.click('#bc-sidebar a[data-route="/lich-su"]');
    await xong(page);
    await chonTab(page, 'hang'); await xong(page, 'hang');
    hai.push(await dang());
    const trung = [await hashOf(page)];
    for (const [i, buoc] of [-1, 1].entries()) {
        await page.evaluate((n) => history.go(n), buoc);
        await page.waitForFunction((q) => document.getElementById('ls-q')?.value === q, hai[i][2], { timeout: 4000 }).catch(() => {});
        await xong(page, 'hang');
        trung.push(await dang());
    }
    check(`${tag} bấm lại mục menu rồi chọn lại đúng tab đó (hai lần xem cùng địa chỉ): Quay lại, Tiến đều hiện đúng lựa chọn của lần đó`,
        J(trung) === J(['#/lich-su?t=hang', ...hai]) && J(hai[0]) !== J(hai[1]), J([trung, hai]));
    return page;
});

them('Lượt gọi', async (d, tag, errors) => {
    const page = await mo(viewer, '', { errors, before: async (p) => { p.nk = record(p); } }), nk = page.nk;
    const buoc = async (ten, cho) => { same(`${tag} ${ten}`, nk.get().sort(), cho.slice().sort()); nk.clear(); };
    await xong(page);
    await buoc('mở màn: một lượt tổng quan', ['get_overview{}']);
    await chonTab(page, 'tet'); await xong(page, 'tet');
    await chonTab(page, 'khach'); await xong(page, 'khach');
    await chonTab(page, 'tong-quan'); await xong(page);
    await chonTab(page, 'khach'); await xong(page, 'khach');
    await buoc('đổi tab qua lại: chỉ thêm một lượt bảng khách', [`get_matrix${J({ dim: 'khach' })}`]);
    await chonKenh(page, 'khach', 'npp');
    await buoc('đổi kênh ở tab Khách hàng: bảng khách lọc tại chỗ, chỉ tải tổng quan của kênh', [`get_overview${J({ channel: 'npp' })}`]);
    await chonTab(page, 'hang'); await xong(page, 'hang', 'npp');
    await chonTab(page, 'tinh'); await xong(page, 'tinh', 'npp');
    await buoc('bảng mã hàng / tỉnh tải theo kênh', [`get_matrix${J({ dim: 'hang', channel: 'npp' })}`, `get_matrix${J({ dim: 'tinh', channel: 'npp' })}`]);
    await chonKenh(page, 'tinh', '');
    await buoc('về mọi kênh: chỉ tải bảng tỉnh chưa lọc', [`get_matrix${J({ dim: 'tinh' })}`]);
    await chonTab(page, 'khach'); await xong(page, 'khach');
    await page.selectOption('#ls-m', 'net');
    await page.fill('#ls-q', 'npp');
    await page.waitForFunction(() => document.querySelectorAll('#ls-table tbody tr').length < 12);
    await buoc('số đo, ô tìm: không gọi gì', []);
    await page.click('#bc-btn-refresh');
    await page.waitForFunction(() => !document.querySelector('#bc-btn-refresh.bc-spin'));
    await xong(page, 'khach');
    await buoc('↻: gọi lại với refresh=1', [`get_overview${J({ refresh: '1' })}`, `get_matrix${J({ dim: 'khach', refresh: '1' })}`]);
    check(`${tag} ↻ giữ số đo + chữ tìm đang chọn`, await page.$eval('#ls-m', (e) => e.value) === 'net' && await page.$eval('#ls-q', (e) => e.value) === 'npp');
    await soBang(page, `${tag} sau ↻:`, d.o[''], d.mt['khach|'], 'khach', { m: 'net', q: 'npp' }, true);
    nk.clear();
    await chonTab(page, 'hang'); await xong(page, 'hang');
    await buoc('tab mở sau ↻ cũng lấy số mới (refresh=1)', [`get_matrix${J({ dim: 'hang', refresh: '1' })}`]);
    return page;
});

them('Bảng khách', async (d, tag, errors) => {
    const o = d.o[''], mt = d.mt['khach|'], page = await mo(viewer, 't=khach', { errors });
    await xong(page, 'khach');
    const go = async (loc, ten) => soBang(page, `${tag} ${ten}:`, o, mt, 'khach', loc, true);
    check(`${tag} công tắc bật sẵn, nhãn ghi rõ từ năm nào`, await page.isChecked('#ls-recent')
        && await txt(page, '.ls-switch') === 'Chỉ khách có phát sinh từ NTC 2024–25', await txt(page, '.ls-switch'));
    await soCongTac(page, tag);
    const bat = choBang(o, mt, 'khach', {}, true), tat = choBang(o, mt, 'khach', { gan: false }, true);
    await page.uncheck('#ls-recent');
    await go({ gan: false }, 'tắt công tắc');
    check(`${tag} tắt công tắc hiện thêm khách các năm trước`, tat.list.length > bat.list.length && tat.list.length === mt.rows.length,
        `${bat.list.length} → ${tat.list.length}`);
    await page.check('#ls-recent');
    const tim = async (q) => {
        await page.fill('#ls-q', q);
        await page.waitForTimeout(260);   // ô tìm gom phím 150ms
    };
    // Không dấu ↔ có dấu, hoa ↔ thường, đ ↔ d, mã khách
    for (const [q, ten] of [['sieu thi', 'tìm "sieu thi" khớp "Siêu thị"'], ['ĐẠI LÝ', 'tìm hoa có dấu'], ['da nang', 'tìm "da nang" khớp "Đà Nẵng"'],
        ['kh-thu-0101', 'tìm theo mã khách']]) {
        await tim(q);
        const w = await go({ q }, ten);
        check(`${tag} ${ten} lọc thật (${w.list.length} dòng)`, w.list.length > 0 && w.list.length < bat.list.length);
    }
    const cu = tat.list.find((r) => !bat.list.includes(r));
    await tim(cu.customer);
    await go({ q: cu.customer }, 'tìm khách đã nghỉ khi công tắc đang bật');
    await page.uncheck('#ls-recent');
    await go({ q: cu.customer, gan: false }, 'tắt công tắc thì thấy khách đó');
    await page.check('#ls-recent');
    await tim('không có ai tên này');
    await go({ q: 'không có ai tên này' }, 'tìm không ra');
    await tim('');
    await page.selectOption('#ls-m', 'net');
    const w = await go({ m: 'net' }, 'số đo Thực bán');
    await soHop(page, `${tag} Thực bán:`, o, mt, 'khach', 'net', w.list, 3);
    // Sắp xếp theo cột khác: năm trước, rồi Δ % (chưa so được xếp cuối)
    const ten = (r) => squash(r.customer) + (r.old_only ? ' | chưa khớp' : ''), theo = async () => (await docHet(page, '#ls-table')).rows.map((r) => r[0]);
    await page.click('#ls-table th[data-key="y2024"]');
    same(`${tag} bấm tiêu đề 24–25 → xếp theo năm đó`, await theo(), w.list.slice().sort((a, b) => b.net[2] - a.net[2]).map(ten));
    await page.click('#ls-table th[data-key="delta"]');
    const de = (r) => soVoi(r.net[3], r.net[2]) ?? -Infinity;
    same(`${tag} bấm tiêu đề Δ % → xếp theo tăng trưởng`, (await theo()).map((x) => de(w.list.find((r) => ten(r) === x))), w.list.map(de).sort((a, b) => b - a));
    // Kéo chuột bôi đen một con số để chép: thả chuột không mở hộp, nhưng bấm hay Enter ở tên khách của chính dòng đó thì vẫn mở
    const hop = () => page.isVisible('#bc-modal-mount .bc-modal-title');
    const [x1, x2, y] = await page.evaluate(() => { const r = document.createRange();
        r.selectNodeContents([...document.querySelector('#ls-table tbody tr').cells].slice(1).find((c) => /\d/.test(c.textContent)));
        const o = r.getBoundingClientRect();
        return [o.left - 1, o.right + 1, o.top + o.height / 2]; });
    await page.mouse.move(x1, y);
    await page.mouse.down();
    await page.mouse.move(x2, y, { steps: 5 });
    await page.mouse.up();
    const thay = [/\d/.test(await page.evaluate(() => getSelection().toString())), await hop()];
    await page.click('#ls-table .ls-name');
    thay.push(await hop());
    await page.keyboard.press('Escape');
    await page.focus('#ls-table .ls-name');
    await page.keyboard.press('Enter');
    thay.push(await hop());
    await page.keyboard.press('Escape');
    same(`${tag} bôi đen một số: thả chuột không mở hộp; bấm tên khách, Enter ở tên khách thì mở`, thay, [true, false, true, true]);
    await page.evaluate(() => getSelection().removeAllRanges());
    await page.click('#ls-table tbody tr:nth-child(3) td:nth-child(2)');
    const bam = [await hop(), await page.evaluate(() => !!document.activeElement.closest('.bc-modal-content'))];
    await page.keyboard.press('Escape');
    same(`${tag} bấm vào một số trong dòng: tiêu điểm vào hộp, đóng thì về tên khách của dòng đó`, [...bam, await tenDangChon(page)], [true, true, 2]);
    return page;
});

them('Sản phẩm', async (d, tag, errors) => {
    const o = d.o[''], mt = d.mt['hang|'], page = await mo(admin, 't=hang', { errors, mobile: true });
    await xong(page, 'hang');
    await soCongTac(page, tag);
    same(`${tag} số đo + nhóm hàng`, await page.evaluate(() => ['ls-m', 'ls-kind'].map((i) => [...document.getElementById(i).options].map((x) => x.textContent))),
        [['Hộp', 'Bán ra', 'Thực bán'], ['Tất cả', 'Hàng Tết', 'Truyền thống', 'Khác']]);
    for (const kind of ['tet', 'traditional', 'other']) {
        await page.selectOption('#ls-kind', kind);
        const w = await soBang(page, `${tag} nhóm ${LOAI[kind]}:`, o, mt, 'hang', { kind }, false);
        check(`${tag} nhóm ${LOAI[kind]} lọc thật`, w.list.length > 0 && w.list.length < mt.rows.length && w.list.every((r) => r.kind === kind));
    }
    await page.selectOption('#ls-kind', '');
    for (const m of ['sales', 'net']) {
        await page.selectOption('#ls-m', m);
        const w = await soBang(page, `${tag} ${SO_DO[m]}:`, o, mt, 'hang', { m }, false);
        await soHop(page, `${tag} ${SO_DO[m]}:`, o, mt, 'hang', m, w.list, 2);
    }
    await page.fill('#ls-q', 'banh thu gac');
    await page.waitForTimeout(260);
    await soBang(page, `${tag} tìm "banh thu gac":`, o, mt, 'hang', { m: 'net', q: 'banh thu gac' }, false);
    // Đổi kênh giữ nguyên số đo + chữ tìm
    await chonKenh(page, 'hang', 'npp');
    await soBang(page, `${tag} đổi kênh giữ bộ lọc:`, d.o.npp, d.mt['hang|npp'], 'hang', { m: 'net', q: 'banh thu gac', k: 'npp' }, false);
    return page;
});

them('Tỉnh thành', async (d, tag, errors) => {
    const o = d.o[''], mt = d.mt['tinh|'], page = await mo(viewer, 't=tinh', { errors, mobile: true });
    await xong(page, 'tinh');
    const go = async (loc, ten) => soBang(page, `${tag} ${ten}:`, o, mt, 'tinh', loc, false);
    await page.selectOption('#ls-m', 'net');
    const w = await go({ m: 'net' }, 'số đo Thực bán');
    await soHop(page, `${tag} Thực bán:`, o, mt, 'tinh', 'net', w.list, 2);
    await page.fill('#ls-q', 'thanh hoa');
    await page.waitForTimeout(260);
    await go({ m: 'net', q: 'thanh hoa' }, 'tìm "thanh hoa" khi công tắc bật');
    await page.uncheck('#ls-recent');
    const t = await go({ m: 'net', q: 'thanh hoa', gan: false }, 'tắt công tắc');
    check(`${tag} chỉ còn Thanh Hóa`, t.list.map((r) => r.province).join() === 'Thanh Hóa', J(t.list));
    return page;
});

them('Biểu đồ', async (d, tag, errors) => {
    const o = d.o[''], page = await mo(viewer, '', { errors, mobile: true });
    await xong(page);
    const n = o.years.length, loi = [];
    for (const [t, id, phan] of [['tong-quan', 'ls-year-chart', phanKenh(o)], ['tet', 'ls-kind-chart', phanLoai(o)]]) {
        await chonTab(page, t); await xong(page, t);
        await page.$eval(`#${id}`, (e) => e.scrollIntoView({ block: 'center' }));   // giữa màn: thanh menu dưới đáy không che
        for (let i = 0; i < n; i++) {   // chạm từng thanh (hàng thứ n−1−i từ trên xuống)
            const p = await page.evaluate(([c, j]) => { const x = window.Chart.getChart(c), r = x.canvas.getBoundingClientRect();
                return { x: r.left + x.chartArea.left + 12, y: r.top + x.getDatasetMeta(0).data[j].y }; }, [id, n - 1 - i]);
            await page.touchscreen.tap(p.x, p.y);
            await khungHinh(page);
            const g = await docCoCau(page, id), w = choCoCau(o, phan, i);
            if (J(g) !== J(w)) loi.push(`${t} năm ${i}: ${J(g)} ≠ ${J(w)}`);
        }
    }
    check(`${tag} chạm từng năm → dòng cơ cấu của đúng năm đó, năm chưa trọn có ghi chú`, !loi.length, loi.join(' | '));
    return page;
});

them('Biểu đồ desktop', async (d, tag, errors) => {
    const o = d.o[''], page = await mo(admin, '', { errors }), loi = [];
    await xong(page);
    for (let i = 0; i < o.years.length; i++) {
        const p = await page.evaluate((j) => { const x = window.Chart.getChart('ls-year-chart'), r = x.canvas.getBoundingClientRect();
            return { x: r.left + x.getDatasetMeta(0).data[j].x, y: r.top + (x.chartArea.top + x.chartArea.bottom) / 2 }; }, i);
        await page.mouse.move(p.x, p.y);
        await khungHinh(page);
        const g = await page.evaluate(() => { const t = window.Chart.getChart('ls-year-chart').tooltip;
            return [t.opacity > 0, ...t.title, ...t.body.flatMap((b) => b.lines), ...t.footer]; });
        const w = [true, `NTC ${tenNam(o, o.years[i])}`, ...phanKenh(o).filter(([, a]) => a[i]).map(([l, a]) => `${l}: ${tien(a[i])}`),
            `Tổng: ${tien(o.years[i].sales)}`];
        if (J(g) !== J(w)) loi.push(`rê năm ${i}: ${J(g)} ≠ ${J(w)}`);
        await page.mouse.click(p.x, p.y);
        await khungHinh(page);
        const c = await docCoCau(page, 'ls-year-chart'), wc = choCoCau(o, phanKenh(o), i);
        if (J(c) !== J(wc)) loi.push(`bấm năm ${i}: ${J(c)} ≠ ${J(wc)}`);
    }
    check(`${tag}: rê chuột hiện từng kênh + tổng của năm, bấm cột đổi dòng cơ cấu`, !loi.length, loi.join(' | '));
    return page;
});

them('Lưới tháng', async (d, tag, errors) => {
    const o = d.o[''], page = await mo(viewer, '', { errors, mobile: true });
    await xong(page);
    const o1 = (p) => page.locator(`[data-ls-cell="${p}"]`), dong1 = () => txt(page, '#ls-heat-line');
    const cho = (p) => choLuoi(o).flatMap((r) => r.o).find((x) => x && x[0] === p)[2];
    await o1('2025-12').tap();
    check(`${tag} chạm ô T12 · NTC 2025–26 → dòng dưới lưới`, await dong1() === cho('2025-12')
        && /^T12 · NTC 2025–26: \d+% · [\d,]+ tỷ$/.test(await dong1()), await dong1());
    await o1('2025-12').focus();
    for (const [phim, p] of [['ArrowLeft', '2025-11'], ['ArrowDown', '2024-11'], ['ArrowRight', '2024-12'], ['ArrowUp', '2025-12']]) {
        await page.keyboard.press(phim);
        check(`${tag} bàn phím ${phim} → ô ${my(p)}`, await dong1() === cho(p) && await page.evaluate(() => document.activeElement.dataset.lsCell) === p, await dong1());
    }
    check(`${tag} cả lưới là một điểm dừng Tab`, await page.evaluate(() => document.querySelectorAll('.ls-cell[tabindex="0"]').length) === 1);
    const kt = await page.evaluate(() => { const r = document.querySelector('.ls-cell').getBoundingClientRect(); return [r.width, r.height]; });
    check(`${tag} ô đủ lớn để chạm trên 390px`, kt[0] >= 20 && kt[1] >= 32, J(kt));
    return page;
});

them('Tên lạ', async (d, tag, errors) => {
    const o = d.o[''], page = await mo(viewer, 't=khach', { errors, mobile: true });
    await xong(page, 'khach');
    const tim = async (q) => { await page.fill('#ls-q', q); await page.waitForTimeout(260); };
    await tim('onerror');
    const w = choBang(o, d.mt['khach|'], 'khach', { q: 'onerror' }, false);
    check(`${tag} tên khách có HTML hiện thành chữ`, w.list.length === 1 && w.list[0].customer === XSS_KHACH
        && (await docBang(page, '#ls-table')).rows[0][0] === XSS_KHACH);
    await page.focus('#ls-table .ls-name');
    await page.keyboard.press('Enter');   // bàn phím: tên khách là nút bấm thật
    check(`${tag} Enter trên tên khách mở hộp chi tiết, tiêu đề là chữ`, (await docHop(page)).title === XSS_KHACH, (await docHop(page)).title);
    await page.keyboard.press('Escape');
    await tim(TEN_DAI.toLowerCase());
    const r = await page.evaluate(() => {
        const hop = (e) => e.getBoundingClientRect(), b = document.querySelector('#ls-table .ls-name'), td = b.closest('td');
        return { ten: b.textContent, rong: hop(td).width, trong: hop(b).right <= hop(td).right + 0.5,
            so: hop(td.nextElementSibling).right <= hop(td.closest('.bc-table-scroll')).right };
    });
    check(`${tag} tên rất dài xuống dòng trong cột tên, cột số vẫn trong thẻ`, r.ten === TEN_DAI && r.rong <= 170 && r.trong && r.so, J(r));
    await chonTab(page, 'hang'); await xong(page, 'hang');
    await tim('mứt');
    same(`${tag} tên hàng có HTML hiện thành chữ`, (await docBang(page, '#ls-table'))?.rows.map((x) => x[0]), [`${XSS_HANG} | MH-UI-HTML`]);
    check(`${tag} không đoạn HTML nào chạy`, await page.evaluate(() => window.__xss === undefined && !document.querySelector('#ls-body img, #bc-modal-mount img')));
    return page;
});

them('Điện thoại 360 / 375px', async (d, tag, errors) => {
    const loi = [];
    let page;
    for (const width of [375, 360]) {
        page = await mo(viewer, '', { errors, mobile: true, width });
        for (const [t] of TAB) {
            await chonTab(page, t); await xong(page, t);
            loi.push(...(await docBoCuc(page)).map((x) => `${width} ${t}: ${x}`));
        }
        const ngoai = await page.$$eval('#ls-bar .bc-tab', (l) => l.filter((x) => x.getBoundingClientRect().left < 0 || x.getBoundingClientRect().right > innerWidth).length);
        if (ngoai) loi.push(`${width}: ${ngoai} tab nằm ngoài màn`);
        if (width === 375) await page.context().close();
    }
    check(`${tag} không cuộn ngang, đủ năm tab trong màn`, !loi.length, loi.join(' | '));
    return page;
});

them('Đổi bề rộng', async (d, tag, errors) => {
    const page = await mo(viewer, 't=khach', { errors });
    await xong(page, 'khach');
    const rong = (await docBang(page, '#ls-table')).head.length;
    await page.setViewportSize({ width: 1000, height: 800 });
    await page.waitForFunction((n) => document.querySelectorAll('#ls-table th').length < n, rong);
    same(`${tag} dưới 1100px bảng khách còn năm cột (không cuộn thêm năm cũ)`, (await docBang(page, '#ls-table')).head,
        choBang(d.o[''], d.mt['khach|'], 'khach', {}, false).head);
    await chonTab(page, 'tet'); await xong(page, 'tet');
    await page.setViewportSize({ width: 800, height: 800 });
    await page.waitForFunction(() => window.Chart.getChart('ls-kind-chart')?.options.indexAxis === 'y');
    await soBieuDo(page, `${tag} dưới 900px:`, d.o[''], 'ls-kind-chart', phanLoai(d.o['']), false);
    return page;
});

them('Phản hồi cũ về sau', async (d, tag, errors) => {
    const page = await mo(viewer, '', { errors });
    await xong(page);
    // Lượt kênh NPP: máy chủ trả ngay, đường truyền giao muộn 900ms — tới sau khi đã chuyển sang MT rồi sang tab Mùa Tết.
    await page.route(glob(TQ), async (r) => {
        if (!/channel=npp/.test(r.request().postData() || '')) return r.continue();
        const t = await r.fetch(), body = await t.body();
        await new Promise((ok) => setTimeout(ok, 900));
        return r.fulfill({ response: t, body }).catch(() => {});
    });
    const ve = page.waitForResponse((r) => r.url().includes(TQ) && /channel=npp/.test(r.request().postData() || ''));
    await page.selectOption('#ls-k', 'npp');
    const cho = await page.waitForFunction(() => document.querySelector('#ls-body[aria-busy="true"] .bc-skeleton'), null, { timeout: 5000 }).catch(() => null);
    check(`${tag} đang chờ: khung xương, vùng số báo bận`, !!cho);
    await page.selectOption('#ls-k', 'mt');
    await xong(page, 'tong-quan', 'mt');
    await ve;
    await page.waitForTimeout(150);
    same(`${tag} lượt NPP về sau không đè số kênh MT`, await docThe(page), choThe(d.o.mt));
    check(`${tag} vẫn là kênh MT`, await hashOf(page) === '#/lich-su?k=mt' && await page.getAttribute('#ls-body', 'data-view') === 'tong-quan|mt');
    // Số NPP đã về sau vẫn dùng được cho lần chọn kế (không gọi lại)
    await chonKenh(page, 'tong-quan', 'npp');
    same(`${tag} chọn lại NPP → đúng số NPP`, await docThe(page), choThe(d.o.npp));
    return page;
});

them('Tab mở trước deploy', async (d, tag, errors) => {
    // lib/api.js cũ chưa có nhóm ls / lsNap: màn gọi thẳng method qua api.call
    const page = await mo(viewer, 't=tinh&k=mt', { errors, before: async (p) => {
        p.nk = record(p);
        await p.route(/\/lib\/api\.js/, async (r) => {
            const t = await r.fetch(), js = await t.text();
            const cu = js.replace(/export const ls(Nap)? = \{[\s\S]*?\n\};\n/g, '');
            await r.fulfill({ response: t, body: cu });
        });
    } });
    await xong(page, 'tinh', 'mt');
    check(`${tag}: lib/api.js đang chạy không có nhóm ls`, await page.evaluate(() => window.BC.api.ls === undefined));
    await soBang(page, `${tag}:`, d.o.mt, d.mt['tinh|mt'], 'tinh', { k: 'mt' }, true);
    same(`${tag} gửi đúng tham số`, page.nk.get().sort(), [`get_matrix${J({ dim: 'tinh', channel: 'mt' })}`, `get_overview${J({ channel: 'mt' })}`]);
    return page;
});

/** Kịch bản có lỗi máy chủ cố ý: trình duyệt tự ghi lỗi 500 vào console → chỉ tính lỗi JS không bắt được. */
const themLoi = (ten, fn) => kichBan.push(async (d) => {
    const loi = [];
    let page;
    try {
        page = await fn(d, ten, (p) => p.on('pageerror', (e) => loi.push(e.message)));
        check(`${ten}: không lỗi JS nào thoát ra ngoài`, !loi.length, loi.join(' | '));
        await page.context().close();
    } catch (e) { check(`${ten}: kịch bản chạy hết`, false, loiNgan(e)); }
});

themLoi('Lỗi máy chủ', async (d, tag, nghe) => {
    const page = await mo(viewer, '', { before: async (p) => { nghe(p); await p.route(glob(TQ), fail500); } });
    await xong(page);
    check(`${tag} tổng quan lỗi → báo lỗi trong màn, tab còn đó`, await txt(page, '#ls-body .bc-empty-title') === 'Không tải được dữ liệu'
        && (await txt(page, '#ls-body')).includes('Máy chủ gặp lỗi. Thử lại sau ít phút.') && !/hỏng thử/.test(await txt(page, '#ls-body'))
        && await page.isVisible('#ls-bar') && !(await page.$('#ls-body .bc-skeleton')), await txt(page, '#ls-body'));
    await page.unroute(glob(TQ));
    await chonTab(page, 'tong-quan');
    await page.waitForSelector('#ls-kpi');
    await xong(page);
    same(`${tag} bấm lại tab → tải lại được`, await docThe(page), choThe(d.o['']));
    await page.route(glob(MT), fail500);
    await chonTab(page, 'khach'); await xong(page, 'khach');
    check(`${tag} bảng khách lỗi → báo lỗi`, await txt(page, '#ls-body .bc-empty-title') === 'Không tải được dữ liệu', await txt(page, '#ls-body'));
    await chonTab(page, 'tet'); await xong(page, 'tet');
    check(`${tag} các tab khác vẫn xem được`, !!(await page.$('#ls-seasons table')));
    await page.unroute(glob(MT));
    await chonTab(page, 'khach'); await xong(page, 'khach');
    await soBang(page, `${tag} hết lỗi:`, d.o[''], d.mt['khach|'], 'khach', {}, true);
    await page.selectOption('#ls-m', 'net');
    await page.fill('#ls-q', 'a'); await page.waitForTimeout(250);   // ô tìm chờ 150 ms mới lọc
    await page.route(glob(TQ), fail500);
    await chonKenh(page, 'khach', 'mt');
    await page.unroute(glob(TQ));
    const nk = record(page);
    await page.click('#ls-body [data-thu-lai]'); await xong(page, 'khach', 'mt');
    same(`${tag} đổi kênh đúng lúc máy chủ lỗi rồi bấm Thử lại: đúng kênh đó; cách xem và chữ đang tìm còn nguyên`,
        [...await page.evaluate(() => ['ls-k', 'ls-m', 'ls-q'].map((i) => document.getElementById(i)?.value)), ...nk.get()], ['mt', 'net', 'a', `get_overview${J({ channel: 'mt' })}`]);
    return page;
});

themLoi('Mất thư viện biểu đồ', async (d, tag, nghe) => {
    const page = await mo(viewer, '', { mobile: true, before: async (p) => { nghe(p); await p.route(/cdn\.jsdelivr\.net/, (r) => r.abort()); } });
    await page.waitForSelector('#ls-year-chart-box .bc-empty-title');
    check(`${tag} chỉ khung biểu đồ báo lỗi`, await txt(page, '#ls-year-chart-box .bc-empty-title') === 'Không tải được biểu đồ');
    same(`${tag} thẻ số vẫn đủ`, await docThe(page), choThe(d.o['']));
    same(`${tag} dòng cơ cấu vẫn đủ`, await docCoCau(page, 'ls-year-chart'), choCoCau(d.o[''], phanKenh(d.o['']), 3));
    same(`${tag} bảng năm vẫn đủ`, (await docBang(page, '#ls-year-table')).rows, choBangNam(d.o['']));
    const bc = await docBoCuc(page);
    check(`${tag} không cuộn ngang`, !bc.length, bc.join(' | '));
    return page;
});

// ─── Ca không có trong seed: phản hồi GIẢ dựng từ phản hồi thật (page.route) ─
const saoChep = (x) => JSON.parse(JSON.stringify(x));
/** Mở màn với phản hồi giả; bảng khách giả giữ nguyên dòng thật, chỉ đổi cờ năm cho khớp. */
async function moGia(o, mt, q, errors, mobile = false) {
    const m2 = saoChep(mt);
    m2.meta.years = o.years.map(({ fy, label, complete, running }) => ({ fy, label, complete, running }));
    m2.meta.cutover = o.meta.cutover;
    const page = await mo(viewer, q, { errors, mobile, before: async (p) => {
        await p.route(glob(TQ), (r) => r.fulfill(tra(o)));
        await p.route(glob(MT), (r) => r.fulfill(tra(m2)));
    } });
    return [page, m2];
}

/** Phản hồi tổng quan khi mốc sớm hơn (moc) và hệ thống mới chỉ đủ số từ tháng tu (null: chưa có), như máy chủ trả: tháng hở không có số;
 *  năm, mùa Tết có tháng hở không trọn; mùa không còn tháng nào thì không liệt kê; tổng trả về thiếu tháng thì không có tỷ lệ. */
function mocSom(d, moc, tu) {
    const o = saoChep(d.o['']), nay = o.meta.today.slice(0, 7), ho = [], cong = (l, f) => l.reduce((s, m) => s + m[f], 0);
    for (let m = congThang(moc, 1); m < (tu || congThang(nay, 1)); m = congThang(m, 1)) ho.push(m);
    Object.assign(o.meta, { cutover: moc, gap: ho, last: tu ? nay : moc });
    o.months = o.months.filter((m) => !ho.includes(m.period));
    o.years.filter((y) => ho.some((m) => m >= y.start.slice(0, 7) && m <= y.end)).forEach((y) => {
        const l = o.months.filter((m) => m.fy === y.fy);
        Object.assign(y, { complete: false, growth_pct: null, sales: cong(l, 'sales'), returns: cong(l, 'returns'), net: cong(l, 'net') });
    });
    o.seasons = o.seasons.filter((s) => s.months.some((m) => !ho.includes(m.period)));
    o.seasons.forEach((s) => {
        const l = s.months.filter((m) => !ho.includes(m.period));
        if (l.length < s.months.length) {
            Object.assign(s, { months: l.map((m, i) => ({ ...m, cum: cong(l.slice(0, i + 1), 'sales') })), sales: cong(l, 'sales'),
                complete: false, growth_pct: null });
        }
        s.returns_gap = Array.from({ length: 12 }, (_, i) => congThang(`${s.tet_year - 1}-11`, i)).filter((m) => m <= nay && !duSo(o, m));
        if (s.returns_gap.length) s.return_rate = null;
    });
    return o;
}

/** Như phản hồi của số cũ chỉ dùng được từ tháng dau: bỏ các năm, mùa, tháng trước nó (và cột của các năm đó ở mt). */
function catDau(o, mt, dau) {
    const bo1 = o.years.filter((y) => y.end < dau).length;
    o.meta.first = dau;
    o.months = o.months.filter((m) => m.period >= dau);
    o.years = o.years.slice(bo1).map((y) => (y.start.slice(0, 7) < dau ? { ...y, complete: false, growth_pct: null } : y));
    o.kinds.forEach((k) => { for (const f of ['sales', 'returns', 'net', 'qty']) k[f] = k[f].slice(bo1); });
    mt.rows.forEach((r) => { r.sales = r.sales.slice(bo1); r.net = r.net.slice(bo1); });
    o.seasons = o.seasons.filter((s) => s.months.some((m) => m.period >= dau));
    o.seasons.forEach((s) => {
        const l = s.months.filter((m) => m.period >= dau), truoc = (s.months.find((m) => m.period === congThang(dau, -1)) || { cum: 0 }).cum;
        const thieu = Array.from({ length: 12 }, (_, i) => congThang(`${s.tet_year - 1}-11`, i)).filter((m) => m <= o.meta.today && !duSo(o, m));
        if (l.length < s.months.length) Object.assign(s, { sales: s.sales - truoc, complete: false, growth_pct: null });
        Object.assign(s, { months: l.map((m) => ({ ...m, cum: m.cum - truoc })), returns_gap: thieu, return_rate: thieu.length ? null : s.return_rate });
    });
}

them('Chưa có hoá đơn mới', async (d, tag, errors) => {
    // Đã nạp số cũ, hệ thống mới chưa có hoá đơn nào: số dừng ở tháng mốc 02/2026. NTC 2025–26 đã qua mà thiếu hai tháng CUỐI;
    // không có năm đang chạy, không có mùa Tết đang chạy; mọi tháng sau mốc tới nay là tháng hở.
    const o = mocSom(d, '2026-02', null), mt = saoChep(d.mt['khach|']);
    o.years.pop();
    o.kinds.forEach((k) => { for (const f of ['sales', 'returns', 'net', 'qty']) k[f].pop(); });
    mt.rows.forEach((r) => { r.sales.pop(); r.net.pop(); });
    const [page, m2] = await moGia(o, mt, '', errors);
    await xong(page);
    check(`${tag} băng báo: chưa đủ số từ sau mốc đến tháng này`, await txt(page, '#ls-gap') === 'Chưa đủ số của 10 tháng 03/2026 – 12/2026:'
        + ' số hệ thống cũ chỉ lấy đến hết 02/2026, hệ thống mới chưa có đủ hoá đơn của các tháng này.', await txt(page, '#ls-gap'));
    check(`${tag} đầu màn, chân màn không nói "hệ thống mới từ …"`, await txt(page, '#ls-sub') === 'Doanh số các năm tài chính — hệ thống cũ đến hết 02/2026'
        && (await txt(page, '#ls-foot')).includes('Đến hết 02/2026: số hệ thống cũ (theo tháng). '), `${await txt(page, '#ls-sub')} ${await txt(page, '#ls-foot')}`);
    await soTongQuan(page, `${tag}:`, o, '', true);
    check(`${tag} năm thiếu tháng ghi "thiếu 2 tháng"`, (await docBang(page, '#ls-year-table')).rows[0][0] === '2025–26 | thiếu 2 tháng',
        (await docBang(page, '#ls-year-table')).rows[0][0]);
    check(`${tag} chân màn`, await txt(page, '#ls-foot') === choChan(o, ''), await txt(page, '#ls-foot'));
    await chonTab(page, 'tet'); await xong(page, 'tet');
    await soTet(page, `${tag} mùa Tết:`, o, '', true);
    await chonTab(page, 'khach'); await xong(page, 'khach');
    const w = await soBang(page, `${tag} khách:`, o, m2, 'khach', {}, true);
    same(`${tag} cột năm`, w.head, ['Khách', '24–25', '23–24', 'Δ %', '25–26 (thiếu 2 tháng)', '22–23 (từ 01/2023)', 'Tổng']);
    const bc = await docBoCuc(page);
    check(`${tag} không cuộn ngang`, !bc.length, bc.join(' | '));
    return page;
});

them('Tháng hở', async (d, tag, errors) => {
    // Mốc 02/2026, hệ thống mới bán đều từ 05/2026: tháng 3 và 4/2026 không hệ thống nào có số.
    const o = mocSom(d, '2026-02', '2026-05'), dai = mocSom(d, '2025-09', '2026-05'), mot1 = mocSom(d, '2026-03', '2026-05');
    o.months.find((m) => m.period === '2025-06').source = 'ghep';   // cùng hai tháng của dữ liệu thử: ba tháng, vẫn kê đủ tên
    dai.meta.late = { first: '2025-10', last: '2026-06', sales: 21.4e9, returns: 6e8, net: 20.8e9 };
    const nho = dai.months.find((m) => m.period === '2024-07');   // một tháng của năm trọn chỉ bằng 0,7% cả năm → "dưới 1%"
    nho.sales = Math.round(dai.years.find((y) => y.fy === 2024).sales * 0.007);
    const [xa] = await moGia(dai, d.mt['khach|'], '', errors, true);
    await xong(xa);
    check(`${tag} mốc quá sớm (hở bảy tháng): băng báo gọn thành một khoảng`, await txt(xa, '#ls-gap') === 'Chưa đủ số của 7 tháng'
        + ' 10/2025 – 04/2026: số hệ thống cũ chỉ lấy đến hết 09/2025, hệ thống mới chưa có đủ hoá đơn của các tháng này.', await txt(xa, '#ls-gap'));
    await soTongQuan(xa, `${tag} hở bảy tháng:`, dai, '', false);
    check(`${tag} số cũ sau mốc trải qua hai năm dương lịch: chân màn ghi đủ năm của cả hai đầu`, /\(10\/2025–06\/2026\)/.test(await txt(xa, '#ls-foot'))
        && await txt(xa, '#ls-foot') === choChan(dai, ''), await txt(xa, '#ls-foot'));
    await xa.context().close();
    const [gan] = await moGia(mot1, d.mt['khach|'], '', errors, true);
    await xong(gan);
    check(`${tag} hở một tháng: băng báo nêu đúng tháng đó, bảng năm ghi "thiếu T4"`, await txt(gan, '#ls-gap') === 'Chưa đủ số của tháng 04/2026: số hệ'
        + ' thống cũ chỉ lấy đến hết 03/2026, hệ thống mới chưa có đủ hoá đơn của tháng này.'
        && (await docBang(gan, '#ls-year-table')).rows[1][0] === '2025–26 | thiếu T4', await txt(gan, '#ls-gap'));
    await gan.context().close();
    const [page, mt] = await moGia(o, d.mt['khach|'], '', errors);
    await xong(page);
    check(`${tag} băng báo nêu đúng hai tháng không có số`, await txt(page, '#ls-gap') === 'Chưa đủ số của 2 tháng 03/2026 – 04/2026: số hệ thống cũ chỉ lấy'
        + ' đến hết 02/2026, hệ thống mới chưa có đủ hoá đơn của các tháng này.', await txt(page, '#ls-gap'));
    check(`${tag} đầu màn, chân màn: hệ thống mới từ 05/2026, không phải từ tháng ngay sau mốc`, await txt(page, '#ls-sub') === choDau(o)
        && choDau(o).endsWith('hệ thống mới từ 05/2026') && await txt(page, '#ls-foot') === choChan(o, '')
        && choChan(o, '').includes('từ 05/2026: hệ thống mới. Tháng 08/2023, 08/2024, 06/2025 có hoá đơn ở cả hai hệ thống: cộng cả hai.'), `${await txt(page, '#ls-sub')} ${await txt(page, '#ls-foot')}`);
    await soTongQuan(page, `${tag}:`, o, '', true);
    const the = await docThe(page);
    check(`${tag} thẻ "NTC trọn gần nhất" lùi về 2024–25`, the[0][2][1] === '2024–25', J(the[0]));
    await chonTab(page, 'khach'); await xong(page, 'khach');
    const w = await soBang(page, `${tag} khách:`, o, mt, 'khach', {}, true);
    same(`${tag} cột: năm thiếu tháng ghi rõ, không đem so`, w.head,
        ['Khách', '24–25', '23–24', 'Δ %', '25–26 (thiếu 2 tháng)', '26–27 (đến 15/12)', '22–23 (từ 01/2023)', 'Tổng']);
    return page;
});

them('Tháng hở trong năm đang chạy', async (d, tag, errors) => {
    // Mốc 02/2026, hệ thống mới đủ số từ 10/2026: NTC 2025–26 thiếu T3, T4; NTC 2026–27 đang chạy thiếu T5 → T9; mùa Tết 2026 đủ tháng
    // nhưng tổng trả về của nó (T11/2025 → T10/2026) thiếu bảy tháng nên không có tỷ lệ.
    const o = mocSom(d, '2026-02', '2026-10'), NAM = 'đến 15/12, thiếu 5 tháng';
    for (const [rong, dung] of [[390, false], [1280, true]]) {
        const [page, mt] = await moGia(o, d.mt['khach|'], '', errors, !dung), g = `${tag} ${rong}px`;
        await xong(page);
        await soTongQuan(page, `${g}:`, o, '', dung);
        same(`${g}: năm đang chạy ghi cả hai lý do — bảng năm, thẻ số`,
            [...(await docBang(page, '#ls-year-table')).rows.map((r) => r[0]), (await docThe(page))[0].pop()[0]],
            [`2026–27 | ${NAM}`, '2025–26 | thiếu 2 tháng', '2024–25', '2023–24', '2022–23 | từ 01/2023', `26–27 (${NAM})`]);
        const nhan = await page.evaluate(() => {   // nhãn ba dòng: hai năm kề nhau phải cách nhau hơn ba dòng chữ
            const c = window.Chart.getChart('ls-year-chart'), s = c.scales[c.options.indexAxis === 'y' ? 'y' : 'x'];
            return [c.data.labels.map((x) => x.length), Math.abs(s.getPixelForTick(1) - s.getPixelForTick(0))];
        });
        check(`${g}: nhãn biểu đồ mỗi lý do một dòng, không chồng nhãn năm kề`, J(nhan[0]) === J(dung ? [2, 1, 1, 2, 3] : [3, 2, 1, 1, 2])
            && (dung || nhan[1] >= 3 * 13.2 + 6), J(nhan));
        const loi = await docBoCuc(page);
        check(`${g}: Tổng quan không cuộn ngang, không gãy số`, !loi.length, loi.join(' | '));
        await chonTab(page, 'tet'); await xong(page, 'tet');
        await soTet(page, `${g} mùa Tết:`, o, '', dung);
        const m26 = (await docBang(page, '#ls-seasons')).rows[1], s26 = o.seasons.find((s) => s.tet_year === 2026);
        check(`${g}: mùa 2026 trọn — có tăng trưởng, không ghi chú; Trả về "thiếu T3–T9", Tỷ lệ trả "—"`, m26[4] === tien(s26.sales)
            && m26[5] === `${tien(s26.returns)} | thiếu T3–T9` && m26[6] === '—' && /^[▲▼]/.test(m26[7]), J(m26));
        const loi2 = await docBoCuc(page);
        check(`${g}: Mùa Tết không cuộn ngang, không gãy số`, !loi2.length, loi2.join(' | '));
        await chonTab(page, 'khach'); await xong(page, 'khach');
        const w = await soBang(page, `${g} khách:`, o, mt, 'khach', {}, dung);
        check(`${g}: tiêu đề cột năm đang chạy`, w.head.includes(`26–27 (${NAM})`), J(w.head));
        const loi3 = await docBoCuc(page);
        check(`${g}: bảng khách không cuộn ngang trang`, !loi3.length, loi3.join(' | '));
        if (dung) return page;
        await page.context().close();
    }
    return null;
});

them('Mùa Tết thiếu tháng', async (d, tag, errors) => {
    // Mốc 10/2026, hệ thống mới đủ số từ 12/2026: T11/2026 không có số — thiếu ở năm đang chạy lẫn mùa đang chạy.
    const o = mocSom(d, '2026-10', '2026-12');
    const [hep] = await moGia(o, d.mt['khach|'], '', errors, true);
    await xong(hep);
    await soTongQuan(hep, `${tag}:`, o, '', false);
    same(`${tag} thẻ số: năm và mùa đang chạy đều nói rõ thiếu T11`, (await docThe(hep)).slice(0, 2).map((x) => x.pop()[0]),
        ['26–27 (đến 15/12, thiếu T11)', '2027 (đến 15/12, thiếu T11)']);
    await chonTab(hep, 'tet'); await xong(hep, 'tet');
    await soTet(hep, `${tag} mùa Tết:`, o, '', false);
    const s27 = o.seasons.find((s) => s.tet_year === 2027);
    same(`${tag} mùa đang chạy: không có luỹ kế; Cả mùa và Trả về ghi hai lý do`, (await docBang(hep, '#ls-seasons')).rows[0],
        [`Tết 2027 | ${dmy(s27.tet_date)}`, '—', '—', '—', `${tien(s27.sales)} | đến 15/12, thiếu T11`, `${tien(s27.returns)} | đến 15/12, thiếu T11`, '—', '—']);
    const loi = await docBoCuc(hep);
    check(`${tag} 390px: không cuộn ngang, không gãy số`, !loi.length, loi.join(' | '));
    await hep.context().close();
    // Số cũ dùng được từ 12/2025, mốc 01/2026, hệ thống mới từ 03/2026: năm 2025–26 và mùa 2026 vừa bắt đầu muộn vừa hở T2.
    const muon = mocSom(d, '2026-01', '2026-03'), mt = saoChep(d.mt['khach|']);
    catDau(muon, mt, '2025-12');
    const [page, m2] = await moGia(muon, mt, '', errors);
    await xong(page);
    await soTongQuan(page, `${tag} bắt đầu muộn:`, muon, '', true);
    check(`${tag} bắt đầu muộn: năm ghi "từ 12/2025, thiếu T2"`, (await docBang(page, '#ls-year-table')).rows[1][0] === '2025–26 | từ 12/2025, thiếu T2'
        && (await txt(page, '#ls-year-chart-note')).startsWith('Màu nhạt: năm chưa đủ 12 tháng — 2025–26 (từ 12/2025, thiếu T2) · 2026–27 (đến 15/12).'),
    await txt(page, '#ls-year-chart-note'));
    await chonTab(page, 'tet'); await xong(page, 'tet');
    const b = await docBang(page, '#ls-seasons'), m26 = b.rows[1];
    same(`${tag} bắt đầu muộn, bảng mùa Tết`, [b.head, ...b.rows], [dauMua(muon), ...choMua(muon)]);
    check(`${tag} bắt đầu muộn: mùa 2026 ghi "từ 12/2025, thiếu T2", Trả về "thiếu T11, T2"`, m26[3].endsWith(' | từ 12/2025, thiếu T2')
        && m26[4].endsWith(' | thiếu T11, T2') && m26[5] === '—', J(m26));
    await chonTab(page, 'khach'); await xong(page, 'khach');
    await soBang(page, `${tag} bắt đầu muộn, khách:`, muon, m2, 'khach', {}, true);
    return page;
});

them('Số dừng giữa năm đang chạy', async (d, tag, errors) => {
    // Mốc 06/2026, hệ thống mới chưa bán gì: tháng đang chạy là tháng hở → "Tổng" chỉ cộng đến hết tháng mốc. Phản hồi còn trong cache
    // của bản trước (mùa chưa có khoá returns_gap): bảng mùa Tết vẫn vẽ như bản trước.
    const o = mocSom(d, '2026-06', null);
    const cu = saoChep(o);
    cu.seasons.forEach((s) => { delete s.returns_gap; });
    const [page, mt] = await moGia(cu, d.mt['khach|'], 't=khach', errors);
    await xong(page, 'khach');
    const w = await soBang(page, `${tag} khách:`, o, mt, 'khach', {}, true);
    check(`${tag} chú thích nói đến hết 06/2026, tiêu đề cột năm đang chạy ghi thiếu 6 tháng`, w.head.includes('26–27 (đến 15/12, thiếu 6 tháng)')
        && (await txt(page, '#ls-table-note')).includes('Tổng = cộng từ 01/2023 đến hết 06/2026.'), await txt(page, '#ls-table-note'));
    await chonTab(page, 'tet'); await xong(page, 'tet');
    same(`${tag} phản hồi cũ chưa có returns_gap: không lỗi, chỉ không có chữ "thiếu …" ở cột Trả về`, (await docBang(page, '#ls-seasons')).rows,
        choMua(o).map((r) => r.map((x, i) => (i === 5 ? x.replace(/(?: \| |, )thiếu .*$/, '') : x))));
    return page;
});

them('Hoá đơn lẻ', async (d, tag, errors) => {
    // Mốc 01/2026, hệ thống mới đủ số từ 05/2026, nhưng 02/2026 (trong tháng hở) và 08/2022 (trước số cũ) có một hoá đơn lẻ: hai tháng
    // đó có trong phản hồi mà không đủ số. Bốn tháng ≤ mốc cũng có hoá đơn mới (ghep).
    const o = mocSom(d, '2026-01', '2026-05'), le = (period, fy, fy_month) => ({ period, fy, fy_month, sales: 5e6, returns: 0, net: 5e6, source: 'moi', partial: false });
    o.months = [le('2022-08', 2022, 4), ...o.months, le('2026-02', 2025, 10)].sort((a, b) => (a.period < b.period ? -1 : 1));
    for (const i of [0, 3]) for (const f of ['sales', 'net']) o.years[i][f] += 5e6;
    o.months.filter((m) => /^2025-0[56]/.test(m.period)).forEach((m) => { m.source = 'ghep'; });
    const s = o.seasons.find((x) => x.tet_year === 2026);
    s.sales = s.months[2].cum + 5e6;
    s.months.push({ period: '2026-02', sales: 5e6, cum: s.sales });
    const [page, mt] = await moGia(o, d.mt['khach|'], '', errors);
    await xong(page);
    await soTongQuan(page, `${tag}:`, o, '', true);
    same(`${tag} năm có hoá đơn lẻ vẫn ghi đúng phần thiếu`, (await docBang(page, '#ls-year-table')).rows.map((r) => r[0]),
        ['2026–27 | đến 15/12', '2025–26 | thiếu 3 tháng', '2024–25', '2023–24', '2022–23 | từ 01/2023']);
    await page.click('[data-ls-cell="2026-02"]');
    check(`${tag} bấm ô của tháng đó: nói rõ chỉ là vài hoá đơn lẻ`, await txt(page, '#ls-heat-line')
        === 'T2 (vài hoá đơn lẻ) · NTC 2025–26 (thiếu 3 tháng): 5 tr · năm chưa trọn nên chưa tính tỷ trọng', await txt(page, '#ls-heat-line'));
    check(`${tag} chân màn: từ bốn tháng ghép trở lên thì chỉ ghi số tháng`, await txt(page, '#ls-foot') === choChan(o, '')
        && (await txt(page, '#ls-foot')).includes('từ 05/2026: hệ thống mới. 4 tháng có hoá đơn ở cả hai hệ thống: cộng cả hai.'), await txt(page, '#ls-foot'));
    await chonTab(page, 'tet'); await xong(page, 'tet');
    await soTet(page, `${tag} mùa Tết:`, o, '', true);
    const m26 = (await docBang(page, '#ls-seasons')).rows.find((r) => r[0].startsWith('Tết 2026'));
    check(`${tag} mùa 2026: đủ luỹ kế hết T1, cả mùa ghi "thiếu T2"`, m26[3] === tien(s.months[2].cum) && m26[4].endsWith('| thiếu T2'), J(m26));
    await chonTab(page, 'khach'); await xong(page, 'khach');
    await soBang(page, `${tag} khách:`, o, mt, 'khach', {}, true);
    return page;
});

them('Số cũ lẻ', async (d, tag, errors) => {
    // Một dòng ghi sai ngày ở một tháng / vài tháng của cùng một năm; không có số cũ sau mốc thì câu này đứng cuối chân màn.
    const o = saoChep(d.o['']);
    const doc = async (page) => (await txt(page, '#ls-foot')).split('cộng cả hai. ').slice(1);
    o.meta.early = { first: '2021-06', last: '2021-06', sales: 3e6, returns: 0, net: 3e6 };
    o.meta.late = null;
    const [mot1] = await moGia(o, d.mt['khach|'], '', errors, true);
    await xong(mot1);
    same(`${tag} một tháng`, await doc(mot1),
        ['Trước 01/2023, hệ thống cũ chỉ có vài dòng lẻ (06/2021): bán ra 3 tr · trả về 0 — không cộng vào báo cáo.']);
    const bc = await docBoCuc(mot1);
    check(`${tag} 390px: không cuộn ngang, không gãy số`, !bc.length, bc.join(' | '));
    await mot1.context().close();
    o.meta.early = { first: '2022-03', last: '2022-08', sales: 12.4e6, returns: 1.5e6, net: 10.9e6 };
    const [page] = await moGia(o, d.mt['khach|'], 't=tet&k=mt', errors);
    await xong(page, 'tet', 'mt');
    same(`${tag} hai tháng cùng năm, đang lọc kênh`, await doc(page),
        ['Trước 01/2023, hệ thống cũ chỉ có vài dòng lẻ (03–08/2022): bán ra 12,4 tr · trả về 1,5 tr ở kênh MT — không cộng vào báo cáo.']);
    return page;
});

them('Kênh không bán gì', async (d, tag, errors) => {
    const o = nhanLen(d.o.khac, 0), mt = nhanLen(d.mt['khach|'], 0);
    [...o.years, ...o.seasons].forEach((x) => Object.assign(x, { growth_pct: null, return_rate: null }));
    mt.rows = [];
    const [page] = await moGia(o, mt, 'k=khac', errors, true);
    await xong(page, 'tong-quan', 'khac');
    same(`${tag} thẻ Tháng cao nhất để "—", không chỉ ra tháng nào`, (await docThe(page))[3], ['🏆Tháng cao nhất', '—']);
    same(`${tag} các thẻ kia`, await docThe(page), choThe(o));
    await chonTab(page, 'khach'); await xong(page, 'khach', 'khac');
    check(`${tag} bảng khách trống có câu báo`, await txt(page, '#ls-table .bc-empty-title') === 'Không có khách nào khớp', await txt(page, '#ls-table'));
    return page;
});

them('Năm TC từ tháng 1', async (d, tag, errors) => {
    const o = saoChep(d.o['']), thang = o.months, nam = [...new Set(thang.map((m) => Number(m.period.slice(0, 4))))];
    o.meta.fy_start_month = 1;
    thang.forEach((m) => { m.fy = Number(m.period.slice(0, 4)); m.fy_month = Number(m.period.slice(5)); });
    const chay = thang[thang.length - 1];   // tháng đang chạy cũng là tháng cao nhất từ trước tới nay
    chay.sales += 9e9;
    chay.net += 9e9;
    o.years = nam.map((fy) => {
        const l = thang.filter((m) => m.fy === fy), s = l.reduce((a, m) => a + m.sales, 0), r = l.reduce((a, m) => a + m.returns, 0);
        return { fy, label: String(fy), start: `${fy}-01-01`, end: `${fy}-12-31`, complete: fy < 2026, running: fy === 2026, sales: s, returns: r, net: s - r,
            return_rate: Math.round(r / s * 1000) / 10, growth_pct: null, by_channel: { npp: s, mt: 0, dulich: 0, showroom: 0, khac: 0 } };
    });
    o.kinds.forEach((k) => { for (const f of ['sales', 'returns', 'net', 'qty']) k[f] = nam.map((_, i) => k[f][i] || 0); });
    const mt = saoChep(d.mt['khach|']);
    mt.rows.forEach((r) => { r.sales = nam.map((_, i) => r.sales[i]); r.net = nam.map((_, i) => r.net[i]); });
    const [page, m2] = await moGia(o, mt, '', errors, true);
    await xong(page);
    await soTongQuan(page, `${tag}:`, o, '', false);
    check(`${tag} tháng cao nhất đang chạy thì ghi rõ đến ngày nào`, (await docThe(page))[3][2][1] === '12/2026 (đến 15/12)', J((await docThe(page))[3]));
    check(`${tag} lưới bắt đầu từ T1, nhãn năm "2025"`, (await docLuoi(page)).dau[1] === 'T1' && (await docLuoi(page)).rows[1].nam === '2025');
    await chonTab(page, 'khach'); await xong(page, 'khach');
    const w = await soBang(page, `${tag} khách:`, o, m2, 'khach', {}, false);
    same(`${tag} cột năm`, w.head, ['Khách', '2025', '2024', 'Δ %', '2026 (đến 15/12)']);
    return page;
});

const CO_LUONG = new Set(['sales', 'returns', 'net', 'cum', 'qty', 'npp', 'mt', 'dulich', 'showroom', 'khac']);
/** Nhân mọi số tiền, số hộp của một phản hồi lên n lần; tỷ lệ % không đổi. */
const nhanLen = (x, n) => JSON.parse(JSON.stringify(x), (k, v) => (!CO_LUONG.has(k) ? v : Array.isArray(v) ? v.map((a) => a * n) : typeof v === 'number' ? v * n : v));

them('Số cỡ lớn', async (d, tag, errors) => {
    // Doanh số năm hàng trăm tỷ, tổng số hộp hàng triệu (seed chỉ có hàng chục tỷ): trên máy 390px cả bốn bảng vẫn hiện trọn cột
    // Tăng trưởng / Δ %; máy hẹp hơn thì các bảng ghi trong VUA, bảng còn lại cuộn ngang trong thẻ (nút ◀ ▶).
    const VUA = [[390, ['tong-quan', 'khach', 'hang', 'tinh']], [375, ['tong-quan', 'khach', 'tinh']], [360, ['khach', 'tinh']]];
    const o = nhanLen(d.o[''], 6), mt = Object.fromEntries(['khach', 'hang', 'tinh'].map((x) => [x, nhanLen(d.mt[`${x}|`], 6)]));
    const page = await mo(viewer, '', { errors, mobile: true, before: async (p) => {
        await p.route(glob(TQ), (r) => r.fulfill(tra(o)));
        await p.route(glob(MT), (r) => r.fulfill(tra(mt[new URLSearchParams(r.request().postData()).get('dim')])));
    } });
    await xong(page);
    const lon = Math.max(...o.years.map((y) => y.sales)), hop = Math.max(...o.years.map((_y, i) => mt.hang.rows.reduce((a, r) => a + r.qty[i], 0)));
    check(`${tag} dữ liệu thử: năm cao nhất hàng trăm tỷ, tổng số hộp hàng triệu`, lon >= 1e11 && lon < 1e12 && hop >= 1e6, `${lon} ${hop}`);
    await soTongQuan(page, `${tag}:`, o, '', false);
    for (const [rong, vua] of VUA) {
        await page.setViewportSize({ width: rong, height: 844 });
        for (const t of VUA[0][1]) {
            await chonTab(page, t); await xong(page, t);
            if (t !== 'tong-quan' && rong === 390) await soBang(page, `${tag} ${t}:`, o, mt[t], t, {}, false);
            const thua = await thuaTang(page, t === 'tong-quan' ? '#ls-year-table' : '#ls-table'), bc = await docBoCuc(page), tron = vua.includes(t);
            check(`${tag} ${rong}px, ${t}: ${tron ? 'cột Tăng trưởng / Δ % hiện trọn, ' : ''}trang không cuộn ngang`, (!tron || thua <= 0) && !bc.length,
                `thừa ${thua}px ${bc.join(' | ')}`);
        }
        await chonTab(page, 'tong-quan'); await xong(page);
    }
    return page;
});

them('Cột sát trần', async (d, tag, errors) => {
    // Năm lớn nhất 59,9 tỷ, thang đo kết ở 60 tỷ: con số ở đầu cột / đầu thanh vẫn phải nằm trong khung.
    const o = saoChep(d.o['']), y = o.years[3];
    y.sales = 59.9e9;
    y.by_channel = { npp: 59.9e9, mt: 0, dulich: 0, showroom: 0, khac: 0 };
    const [hep] = await moGia(o, d.mt['khach|'], '', errors, true), [rong] = await moGia(o, d.mt['khach|'], '', errors);
    for (const [page, dung] of [[hep, false], [rong, true]]) {
        await xong(page);
        await soBieuDo(page, `${tag} ${dung ? '1280px' : '390px'}`, o, 'ls-year-chart', phanKenh(o), dung);
    }
    await hep.context().close();
    return rong;
});

them('Mùa Tết từ tháng 10', async (d, tag, errors) => {
    // BC Settings đặt mùa Tết bắt đầu tháng 10: bảng thêm cột "hết T10"; 12 tháng nhận hàng trả là T10 → hết T9.
    const o = saoChep(d.o['']);
    o.meta.season_start_month = 10;
    o.meta.today = '2026-10-05';
    o.seasons = o.seasons.filter((s) => s.tet_year < 2027);
    o.seasons[0].returns_gap.unshift('2022-10');
    o.seasons.slice(1).forEach((s) => {   // mùa 2023 chỉ có T1: số cũ bắt đầu 01/2023
        s.months = [{ period: `${s.tet_year - 1}-10`, sales: 7e7, cum: 7e7 }, ...s.months.map((m) => ({ ...m, cum: m.cum + 7e7 }))];
        s.sales += 7e7;
    });
    const [page] = await moGia(o, d.mt['khach|'], 't=tet', errors);
    await xong(page, 'tet');
    await soTet(page, `${tag}:`, o, '', true);
    const b = await docBang(page, '#ls-seasons');
    check(`${tag} cột đầu là "hết T10"; mùa 2023 ghi "chỉ có T1"; 05/10/2026 mùa 2026 đã hết hạn trả hàng`, b.head[1] === 'hết T10' && b.rows[0][1] === '70 tr'
        && b.rows[3][5].endsWith('| chỉ có T1') && !b.rows[0][6].includes('đến'), J(b.rows));
    return page;
});

them('Mốc giữa năm', async (d, tag, errors) => {
    // Mốc 12/2025: năm 2025–26 trọn mà phần sau ở hệ thống mới — khách chưa khớp thì không đem so, năm trống là chưa biết, không phải 0.
    const o = saoChep(d.o['']);
    o.meta.cutover = '2025-12';
    const [page, mt] = await moGia(o, d.mt['khach|'], 't=khach', errors, false);
    await xong(page, 'khach');
    await page.uncheck('#ls-recent');
    const { list, rows } = await soBang(page, `${tag}`, o, mt, 'khach', { gan: false }, true);
    const cu = list.map((r, i) => [r.sales[3], ...rows[i]]).filter((r) => / \| chưa khớp$/.test(r[1]));
    check(`${tag} khách chưa khớp: có số thì vẫn hiện, trống là "—", không dòng nào có phần trăm`, cu.some((r) => r[0]) && cu.some((r) => !r[0])
        && cu.every((r) => (r[2] === '—') === !r[0] && r[4] === '—'), J(cu));
    await soHop(page, `${tag}`, o, mt, 'khach', 'sales', list, 15);
    return page;
});

them('Đầu tháng 11', async (d, tag, errors) => {
    // 05/11/2026: mùa Tết 2027 vừa mở (chỉ có T11 đang chạy), 12 tháng nhận hàng trả của mùa 2026 (T11 → T10) vừa hết.
    const o = saoChep(d.o['']), m27 = o.seasons[4];
    o.meta.today = '2026-11-05';
    o.meta.last = '2026-11';
    o.months.pop();
    o.months[o.months.length - 1].partial = true;
    m27.months.length = 1;
    m27.sales = m27.months[0].sales;
    const [page] = await moGia(o, d.mt['khach|'], 't=tet', errors, true);
    await xong(page, 'tet');
    const b = await docBang(page, '#ls-seasons');
    same(`${tag} bảng mùa Tết`, b.rows, choMua(o));
    check(`${tag} mùa 2027: T11 và Cả mùa ghi "đến 05/11"; mùa 2026: Trả về đã chốt, không ghi`, /\| đến 05\/11$/.test(b.rows[0][1]) && b.rows[0][2] === '—'
        && /\| đến 05\/11$/.test(b.rows[0][4]) && /\| đến 05\/11$/.test(b.rows[0][5]) && !b.rows[1][5].includes('đến'), J(b.rows.slice(0, 2)));
    return page;
});

them('Chưa có năm trọn', async (d, tag, errors) => {
    // Số cũ chỉ có từ 01/2026: hai năm tài chính đều chưa đủ 12 tháng, một mùa Tết thiếu T11 · T12.
    const o = saoChep(d.o['']);
    const mt = saoChep(d.mt['khach|']);
    catDau(o, mt, '2026-01');
    const [page, m2] = await moGia(o, mt, '', errors, true);
    await xong(page);
    await soTongQuan(page, `${tag}:`, o, '', false);
    await chonTab(page, 'tet'); await xong(page, 'tet');
    same(`${tag} bảng mùa Tết`, (await docBang(page, '#ls-seasons')).rows, choMua(o));
    check(`${tag} mùa thiếu tháng ghi rõ, không có luỹ kế giả`, (await docBang(page, '#ls-seasons')).rows[1].slice(1, 5).join(';').startsWith('—;—;—;')
        && /thiếu T11, T12$/.test((await docBang(page, '#ls-seasons')).rows[1][4]), J((await docBang(page, '#ls-seasons')).rows[1]));
    await chonTab(page, 'khach'); await xong(page, 'khach');
    const g = await docBang(page, '#ls-table');
    same(`${tag} cột: hai năm đều ghi chú, Δ % không tính`, g.head, ['Khách', '26–27 (đến 15/12)', '25–26 (từ 01/2026)', 'Δ %']);
    check(`${tag} Δ % để trống ở mọi dòng`, g.rows.length > 5 && g.rows.every((r) => r[3] === '—') && g.total[3] === '—');
    check(`${tag} giữ đủ dòng của máy chủ`, (await docHet(page, '#ls-table')).rows.length === choBang(o, m2, 'khach', {}, false).list.length);
    return page;
});

// ═══ Các lượt ═════════════════════════════════════════════════════════════════
async function luotDuSo(thaoTac) {
    const d = await docApi(viewer), q = await docApi(admin);
    check('hai vai nhận cùng một phản hồi', J([d.o, d.mt]) === J([q.o, q.mt]) && !!d.o['']?.meta?.available);
    soViet(d);
    const viec = [
        ...[['người xem', viewer], ['quản trị', admin]].flatMap(([v, b]) => [false, true].map((m) => () => soDuSo(d, v, b, m))),
        // Kênh: mỗi kênh một vai / một bề rộng, xen kẽ
        ...KENH.slice(1).map(([k], i) => () => soKenh(d, i % 2 ? 'quản trị' : 'người xem', i % 2 ? admin : viewer, i % 2 === 0, k)),
        ...(thaoTac ? kichBan.map((f) => () => f(d)) : []),
    ];
    // Bốn trang một lúc: mỗi trang một ngữ cảnh riêng, không chung trạng thái
    const chay = async () => { while (viec.length) await viec.shift()().catch((e) => check('kịch bản chạy hết', false, loiNgan(e))); };
    await Promise.all([chay(), chay(), chay(), chay()]);
}

async function luotTrong() {
    for (const [vai, base, laQt] of [['người xem', viewer, false], ['quản trị', admin, true]]) {
        for (const [mobile, q] of [[false, ''], [true, 't=khach&k=npp']]) {
            const tag = `[${vai} ${mobile ? '390px' : '1280px'} chưa nạp gì]`, errors = [];
            const page = await mo(base, q, { mobile, errors });
            await page.waitForSelector('#ls-body .bc-empty-title');
            await page.waitForSelector('#ls-body:not([aria-busy])');
            check(`${tag} câu báo + không tab, không ô kênh, không số nào`, await txt(page, '#ls-body .bc-empty-title') === 'Chưa có số liệu của hệ thống cũ'
                && !(await page.isVisible('#ls-bar')) && !(await page.$('#ls-body table, #ls-body canvas, #ls-kpi, #ls-foot')), await txt(page, '#ls-body'));
            const nut = await page.$$eval('#ls-body a, #ls-body button', (l) => l.map((x) => [x.textContent.trim(), x.getAttribute('href')]));
            same(`${tag} ${laQt ? 'có nút sang trang nạp' : 'không có nút nào'}`, nut, laQt ? [['Nạp số hệ thống cũ', '#/nap-lich-su']] : []);
            if (laQt) {
                same(`${tag} nút đọc được: chữ trắng trên nền màu, không gạch chân`, await page.$eval('#ls-body a', (a) => {
                    const c = getComputedStyle(a);
                    return [c.color, c.textDecorationLine, c.backgroundImage.includes('gradient')];
                }), ['rgb(255, 255, 255)', 'none', true]);
            }
            const bc = await docBoCuc(page);
            check(`${tag} không cuộn ngang`, !bc.length, bc.join(' | '));
            if (laQt) {
                await page.click('#ls-body a');
                await page.waitForFunction(() => location.hash === '#/nap-lich-su' && !document.querySelector('#ls-body'));
                check(`${tag} bấm nút → mở trang nạp`, await hashOf(page) === '#/nap-lich-su');
            }
            await dong(page, tag, errors);
        }
    }
}

async function luotAn() {
    const errors = [], page = await mo(viewer, 't=khach', { errors });
    await page.waitForFunction(() => !location.hash.startsWith('#/lich-su'));
    await page.waitForSelector('#bc-sidebar .bc-side-link');
    check('[người xem, mảng ẩn] mở #/lich-su bị đưa về trang đầu, menu không có mục này', !(await page.$('a[data-route="/lich-su"]'))
        && !!(await page.$('a[data-route="/san-pham"]')) && !(await page.$('#ls-body')), await hashOf(page));
    check('[người xem, mảng ẩn] có câu báo mảng đang ẩn', await page.evaluate(() => document.body.textContent.includes('Mảng báo cáo này đang được quản trị ẩn.')));
    for (const [m, a] of [[TQ, {}], [TQ, { channel: 'npp' }], [MT, { dim: 'khach' }], [MT, { dim: 'hang' }], [MT, { dim: 'tinh' }]]) {
        const x = await post(page, viewer, m, a);
        check(`[người xem, mảng ẩn] ${m} ${J(a)} → 403, không kèm số`, x.status === 403 && !x.j.message, `${x.status} ${J(x.j).slice(0, 200)}`);
    }
    await dong(page, '[người xem, mảng ẩn]', errors);
    const loiA = [], A = await mo(admin, '', { errors: loiA });
    await xong(A);
    const o = (await post(A, admin, TQ)).j.message;
    same('[quản trị, mảng ẩn] vẫn xem đủ số', await docThe(A), choThe(o));
    check('[quản trị, mảng ẩn] menu có dấu "đang ẩn"', !!(await A.$('#bc-sidebar a[data-route="/lich-su"] .bc-side-hidden')));
    await dong(A, '[quản trị, mảng ẩn]', loiA);
}

// ─── Chạy ────────────────────────────────────────────────────────────────────
const DB = process.env.BC_TEST_DB || 'bc_test_ls_ui';
function moiTruong(thu = {}) {
    const e = { ...process.env, BC_TEST_DB: DB, PYTHONDONTWRITEBYTECODE: '1', ...thu };
    delete e.BC_OLD_PUBLIC;
    return e;
}
const mayChu = [];
/** Mở một máy chủ thử (seed_ui_ls.py serve) và chờ nó in địa chỉ. */
function moMayChu(cong, ngay, user) {
    const p = spawn('python3', ['-B', 'seed_ui_ls.py', 'serve', cong, ngay],
        { cwd: HERE, env: moiTruong(user ? { BC_UI_USER: user } : {}), stdio: ['ignore', 'pipe', 'pipe'] });
    mayChu.push(p);
    return new Promise((ok, hong) => {
        let ra = '', loi = '';
        p.stderr.on('data', (x) => { loi = (loi + x).slice(-2000); });
        p.stdout.on('data', (x) => { ra += x; if (/http:\/\/\S+/.test(ra)) ok(`http://127.0.0.1:${cong}`); });
        p.on('exit', (ma) => hong(new Error(`máy chủ cổng ${cong} dừng (mã ${ma}): ${loi || ra}`)));
    });
}
async function dungMayChu() {
    await Promise.all(mayChu.splice(0).map((p) => new Promise((ok) => {
        if (p.exitCode !== null || p.signalCode) return ok();
        p.removeAllListeners('exit');
        p.on('exit', ok);
        p.kill();
        return undefined;
    })));
}
process.on('exit', () => mayChu.forEach((p) => p.kill()));
process.on('unhandledRejection', (e) => check('không lời gọi nào hỏng mà bị bỏ qua', false, loiNgan(e)));   // không để mất dòng tổng kết
['SIGINT', 'SIGTERM'].forEach((s) => process.on(s, () => process.exit(1)));   // bị ngắt giữa chừng cũng dừng máy chủ

const LUOT = { full: () => luotDuSo(true), empty: luotTrong, hidden: luotAn };
const [a1, a2, a3] = process.argv.slice(2);
browser = await chromium.launch();
try {
    if (a1) {
        viewer = a1; admin = a2;
        await LUOT[a3 || 'full']();
    } else {
        const cong = (process.env.UI_LS_PORTS || '8170,8171').split(',');
        for (const [ten, gieo, ngay, chay] of [
            ['Đủ số, hôm nay 27/10/2026', 'seed', '2026-10-27', () => luotDuSo(false)],
            ['Đủ số, hôm nay 15/12/2026', null, '2026-12-15', () => luotDuSo(true)],
            ['Chưa nạp gì', 'seed-empty', '2026-12-15', luotTrong],
            ['Mảng đang ẩn', 'seed-hidden', '2026-12-15', luotAn],
        ]) {
            console.log(`\n═ ${ten}`);
            if (gieo) {
                const r = spawnSync('python3', ['-B', 'seed_ui_ls.py', gieo], { cwd: HERE, env: moiTruong(), encoding: 'utf8' });
                if (/^BỎ QUA/m.test(r.stdout || '')) { console.log(r.stdout.trim()); await browser.close(); process.exit(0); }
                if (r.status !== 0) throw new Error(`seed ${gieo} hỏng: ${(r.stderr || r.stdout || '').slice(-1500)}`);
            }
            [viewer, admin] = await Promise.all([moMayChu(cong[0], ngay, ''), moMayChu(cong[1], ngay, 'Administrator')]);
            await chay();
            await dungMayChu();
        }
    }
} catch (e) {
    check('bộ thử chạy hết', false, e.stack);
} finally {
    // Kịch bản dừng giữa chừng thì trang của nó còn mở, có thể còn đường chặn đang treo: bỏ hẳn rồi mới đóng trình duyệt
    await Promise.all(browser.contexts().flatMap((c) => c.pages()).map((p) => p.unrouteAll({ behavior: 'ignoreErrors' }).catch(() => {})));
    await browser.close().catch(() => {});
    await dungMayChu();
}
console.log(`\n${total - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);

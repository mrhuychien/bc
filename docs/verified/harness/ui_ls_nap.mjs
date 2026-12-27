// Kiểm màn quản trị #/nap-lich-su ("Nạp số hệ thống cũ") thật: view thật + bc.api.ls_nap thật trên MariaDB, máy chủ chạy chế độ
// giao dịch (seed_ui_ls_nap.py: khách, mã hàng, hoá đơn hệ thống mới từ 05/2026; chưa nạp số cũ; file thử ghi vào thư mục tạm).
//
// node ui_ls_nap.mjs        tự gieo DB <BC_TEST_DB> (mặc định bc_test_ls_nap_ui — bị xoá trắng), tự mở hai máy chủ (người xem, quản trị;
//                           cổng UI_LS_NAP_PORTS, mặc định 8172,8173), chạy hết kịch bản, dừng máy chủ bằng PID, xoá thư mục tạm.
//
// Hai nguồn số chờ, không nguồn nào đi qua mã của view: (1) phản hồi thật của máy chủ do bộ thử tự gọi; (2) số tự cộng ở đây từ file
// ls.json (giaiMa, tuTinh) và bảng liên kết viết tay khop.json. Màn = (1) ở MỌI trạng thái (soMan), (1) = (2) sau mỗi lượt nạp.
//
//   · người xem: không menu, không route (như màn quản trị khác), mọi method 403, gọi thẳng render() cũng không có gì;
//   · chưa nạp: chỉ hai khối; file bị loại ngay tại trình duyệt (không có RAW, trống, > 24 MB) không gửi lượt nào; file máy chủ từ chối
//     hiện nguyên lời máy chủ, không lộ chữ trong file, không ghi gì;
//   · kiểm tra → nạp: nút tắt trong lúc chạy, số xem trước = số tự cộng, lời hỏi đủ ý, bấm Huỷ thì không gửi, nạp xong số trên màn = API;
//   · mốc (gợi ý ↔ quản trị chọn, tháng trống, tháng cộng hai lần, Huỷ), loại hàng của nhóm (đổi, về mặc định), liên kết sửa tay còn
//     nguyên sau "Khớp lại", dòng chưa khớp mở form Desk ở tab mới, máy chủ đang bận (khoá thật từ kết nối thứ hai);
//   · khối "Dùng trong báo cáo": chỗ của nó trên màn, hai trạng thái, chưa có mốc thì chưa bật được; lời hỏi, Huỷ, bấm đúp; bật / tắt thật
//     thì Tổng quan của người xem có / thôi có số cũ; máy chủ từ chối, mất phản hồi; lời hỏi đổi mốc, nạp, xoá ở cả hai trạng thái; xoá số
//     cũ là tắt luôn;
//   · nạp file bỏ một nhóm hàng đã đổi loại: lời hỏi nêu tên nhóm và số liên kết mất, nạp xong thì hết;
//   · người khác đổi mốc / loại hàng trước lúc kiểm tra file (màn đọc lại trạng thái) hoặc giữa lúc kiểm tra và lúc nạp (máy chủ
//     từ chối, màn bỏ kết quả kiểm tra);
//   · file có vài dòng lẻ ghi sai ngày: nói rõ phần không dùng ở kết quả kiểm tra, lời hỏi và khối Mốc; các tháng đó không chọn
//     làm mốc được;
//   · đứt mạng lúc nạp TRƯỚC / SAU khi máy chủ ghi xong, quá giờ, máy chủ ghi xong muộn, không hỏi lại được, 500 / 502 / 413;
//   · mất phản hồi mà máy chủ còn đang ghi (khoá thật): hỏi tiếp tới khoảng 5 phút, chưa xong thì không kết luận;
//   · sang màn khác giữa lúc nạp, bấm nút trong lúc ↻, tên có HTML, xoá (Huỷ / đồng ý), chưa migrate, chưa có mốc, hoá đơn lùi ngày
//     làm trùng lẻ một tháng, tab mở trước deploy;
//   · cả vòng đời trên điện thoại 390px (và 360px): không cuộn ngang, không số nào gãy dòng, không chữ nào bị cắt; không lỗi console.
import { createRequire } from 'module';
import { spawn, spawnSync } from 'child_process';
import crypto from 'crypto';
import fs from 'fs';
import os from 'os';
import path from 'path';
import { fileURLToPath } from 'url';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = process.env.BC_APP_ROOT || path.resolve(HERE, '..', '..', '..');
const SHELL_BUILD = (fs.readFileSync(path.join(ROOT, 'bc', 'www', 'bc.py'), 'utf8').match(/SHELL_BUILD = "([^"]+)"/) || [])[1];
const LS = 'bc.api.ls_nap.';
const glob = (m) => `**/api/method/${m}*`;
const DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'ls-nap-'));
const tep = (ten) => path.join(DIR, ten);
let viewer, admin;

// Trùng seed_ui_ls_nap.py
const TEN_KIN = 'Khách kín thử nghiệm 9f3a';
const XSS_KHACH = 'Khách <img src=x onerror=window.__xss=1> thử';
const XSS_HANG = 'Hộp <b onclick=window.__xss=2>thử</b> & "rỗng"';
const XSS_NHOM = "Nhóm <i>thử</i> & 'cũ'";

const LOAI = { tet: 'Hàng Tết', traditional: 'Truyền thống', other: 'Khác' };
const DAU_NAM = 5;   // năm tài chính của thế giới thử bắt đầu tháng 5 (bảng phân tích cũ: tháng 4)
const BAN = 'Đang có một lượt nạp / chỉnh số hệ thống cũ khác chạy — thử lại sau ít phút. Chưa thay đổi gì.';
const DU = ['nl-tt', 'nl-moc', 'nl-dung', 'nl-khop', 'nl-nhom', 'nl-nap', 'nl-xoa'], TRONG = ['nl-tt', 'nl-nap'];
const BAO_CAO = 'Tổng quan, Theo ngày, Theo tháng, Hàng Tết, Sản phẩm, Thời gian thực';   // những màn lấy số cũ làm kỳ so sánh

let bad = 0, total = 0;
function check(label, ok, detail = '') {
    total++;
    if (ok) console.log(`  ✓ ${label}`); else { bad++; console.log(`  ✗ ${label} ${String(detail).slice(0, 900)}`); }
}
const J = (x) => JSON.stringify(x);
const squash = (s) => String(s ?? '').replace(/\s+/g, ' ').trim();
/** Chỗ lệch đầu tiên giữa hai giá trị ('' = khớp hết). */
function diff(got, want, cho = '') {
    if (Array.isArray(want) && Array.isArray(got)) {
        for (let i = 0; i < Math.max(got.length, want.length); i++) {
            const d = diff(got[i], want[i], `${cho}[${i}]`);
            if (d) return d;
        }
        return '';
    }
    if (want && got && typeof want === 'object' && typeof got === 'object') {
        for (const k of new Set([...Object.keys(want), ...Object.keys(got)])) {
            const d = diff(got[k], want[k], `${cho}.${k}`);
            if (d) return d;
        }
        return '';
    }
    return J(got) === J(want) ? '' : `${cho}: ${J(got)} ≠ chờ ${J(want)}`;
}
const same = (label, got, want) => { const d = diff(got, want); check(label, !d, d); };

// ─── Bộ định dạng viết riêng cho bộ thử ──────────────────────────────────────
const nghin = (n) => (n < 0 ? '-' : '') + String(Math.abs(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const so = (n) => nghin(Math.round(n));
const mot = (v) => String(Math.round(v * 10) / 10).replace('.', ',');
function tien(n) {
    const a = Math.abs(n);
    if (a >= 1e9) return `${mot(n / 1e9)} tỷ`;
    if (a >= 1e8) return `${so(n / 1e6)} tr`;
    if (a >= 1e6) return `${mot(n / 1e6)} tr`;
    return a >= 1e3 ? `${so(n / 1e3)}k` : so(n);
}
const pt = (v) => { const x = Math.round(v * 10); return `${nghin(Math.floor(x / 10))},${x % 10}%`; };
const my = (ym) => `${ym.slice(5, 7)}/${ym.slice(0, 4)}`;
const khoang = (a, b) => (a === b ? my(a) : `${my(a)} – ${my(b)}`);
const congThang = (ym, n) => new Date(Date.UTC(Number(ym.slice(0, 4)), Number(ym.slice(5, 7)) - 1 + n, 1)).toISOString().slice(0, 7);
const cacThang = (a, b) => { const ra = []; for (let t = a; t <= b; t = congThang(t, 1)) ra.push(t); return ra; };
const soDong = (x) => `${so(x.rows)} dòng, ${so(x.customers)} khách, ${so(x.items)} mã hàng`;
const AI = { auto: 'gợi ý', admin: 'quản trị chọn' };
const khachHang = (k, h) => [k ? `${so(k)} khách` : '', h ? `${so(h)} mã hàng` : ''].filter(Boolean).join(', ');

// ─── Số tự cộng từ file, không qua mã của bc ─────────────────────────────────
/** Khối RAW → từng dòng {thang, khach, hang (vị trí trong danh mục của file), sales, returns, net, qty, cartons}. */
function giaiMa(raw) {
    const c = Object.fromEntries(Object.entries(raw.F).map(([k, v]) => [k, v.split(',').map((x) => parseInt(x, 36))]));
    let m = 0, k = 0, i = 0;
    return c.mi.map((_, n) => {
        const thangMoi = n === 0 || c.mi[n], khachMoi = thangMoi || c.ci[n];
        m += c.mi[n];
        k = thangMoi ? c.ci[n] : k + c.ci[n];
        i = khachMoi ? c.ii[n] : i + c.ii[n];
        const net = c.rev[n] * 1000, returns = -c.ret[n] * 1000;
        return { thang: raw.months[m], khach: k, hang: i, sales: net + returns, returns, net, qty: c.hop[n], cartons: c.thung[n] };
    });
}
const cong = (ds, theo) => ds.reduce((t, r) => t + r[theo], 0);
const cong4 = (ds) => ({ sales: cong(ds, 'sales'), returns: cong(ds, 'returns'), net: cong(ds, 'net'), qty: cong(ds, 'qty') });
const phanTram = (a, b) => Math.round(a / b * 1000) / 10;

/** Tháng hệ thống cũ bắt đầu bán đều: tháng đầu của hai tháng liền nhau mà bán ra và số dòng đều từ 10% trung vị trở lên. */
function dauDeu(ds) {
    const theo = new Map();
    ds.forEach((r) => { const x = theo.get(r.thang) || [0, 0]; theo.set(r.thang, [x[0] + r.sales, x[1] + 1]); });
    const co = [...theo.values()].filter((x) => x[0] > 0);
    const giua = (i) => {
        const l = co.map((x) => x[i]).sort((a, b) => a - b), n = l.length;
        return (l[(n - 1) >> 1] + l[n >> 1]) / 2;
    };
    const deu = (t) => !!theo.get(t) && theo.get(t).every((v, i) => v * 10 >= giua(i));
    return [...theo.keys()].sort().find((t) => deu(t) && deu(congThang(t, 1)));
}

/** Mọi con số màn này phải có sau khi nạp `raw` với mốc `moc`; khop = {khach, hang}: tên / mã cũ → bản ghi đang dùng | null. */
function tuTinh(raw, khop, moc) {
    const ds = giaiMa(raw), thang = [...new Set(ds.map((r) => r.thang))].sort(), nam = new Map(), tu = dauDeu(ds);
    ds.forEach((r) => {
        const fy = Number(r.thang.slice(0, 4)) - (Number(r.thang.slice(5, 7)) < DAU_NAM ? 1 : 0);
        nam.set(fy, [...(nam.get(fy) || []), r]);
    });
    const den = ds.filter((r) => r.thang >= tu && r.thang <= moc);
    const phan = (x) => (x.length ? { first: x.map((r) => r.thang).sort()[0], last: x.map((r) => r.thang).sort().pop(),
        sales: cong(x, 'sales'), returns: cong(x, 'returns'), net: cong(x, 'net') } : null);
    const cuaSo = den.filter((r) => r.thang >= congThang(moc, -23));   // 24 tháng cuối tính đến hết mốc
    const ben = (ten, cot, theo, noi) => {
        const moi = ten.map((t, i) => ({ ten: t, tong: cong(cuaSo.filter((r) => r[cot] === i), theo), noi: !!noi[t] }));
        return { total: ten.length, linked: moi.filter((x) => x.noi).length,
            share: phanTram(cong(moi.filter((x) => x.noi), 'tong'), cong(moi, 'tong')),
            chua: moi.filter((x) => !x.noi && !/^\(.*\)$/.test(x.ten)).sort((a, b) => b.tong - a.tong).map((x) => [x.ten, x.tong]) };
    };
    const theoNhom = (ten, cua, cot, theo) => ten.map((t, g) => [t, cua.filter((x) => x === g).length,
        phanTram(cong(den.filter((r) => cua[r[cot]] === g), theo), cong(den, theo))]).sort((a, b) => b[2] - a[2]);
    return {
        file: { rows: ds.length, customers: raw.custs.length, items: raw.items.length, months: thang.length, first: thang[0],
            last: thang[thang.length - 1] },
        thang, tong: cong4(ds), thung: cong(ds, 'cartons'),
        nam: [...nam].sort((a, b) => a[0] - b[0]).map(([fy, x]) => ({ fy, ...cong4(x) })),
        tu, le: phan(ds.filter((r) => r.thang < tu)), sau: phan(ds.filter((r) => r.thang > moc)),
        khach: ben(raw.custs, 'khach', 'net', khop.khach), hang: ben(raw.items, 'hang', 'qty', khop.hang),
        nhomKhach: theoNhom(raw.grps, raw.cust_g, 'khach', 'net'), nhomHang: theoNhom(raw.nhoms, raw.item_g, 'hang', 'sales'),
    };
}
const namTuApi = (years) => years.map(({ fy, sales, returns, net, qty }) => ({ fy, sales, returns, net, qty }));
/** Trạng thái máy chủ trả = số tự cộng (đủ cả tỷ lệ khớp, danh sách chưa khớp, tỷ trọng nhóm). */
function soDocLap(nhan, t, d) {
    const m = t.match, ben = (x) => [x.total, x.linked, x.share];
    same(`${nhan}: máy chủ = số tự cộng từ file (tổng, từng năm, số lẻ, sau mốc, tỷ lệ khớp, tỷ trọng nhóm)`, {
        dong: t.info.rows, thang: t.months, tong: t.totals, nam: namTuApi(t.years), tu: t.regular_from, le: t.early, sau: t.late,
        khach: ben(m.customers),
        hang: ben(m.items),
        khachChua: m.unlinked_customers.map((x) => [x.customer, x.net]), hangChua: m.unlinked_items.map((x) => [x.item_code, x.qty]),
        nhomKhach: t.groups.map((g) => [g.old_group, g.customers, g.share]),
        nhomHang: t.kinds.map((g) => [g.old_group, g.items, g.share]),
    }, {
        dong: d.file.rows, thang: d.thang, tong: d.tong, nam: d.nam, tu: d.tu, le: d.le, sau: d.sau,
        khach: ben(d.khach), hang: ben(d.hang),
        khachChua: d.khach.chua, hangChua: d.hang.chua, nhomKhach: d.nhomKhach, nhomHang: d.nhomHang,
    });
}

// ─── Trình duyệt ─────────────────────────────────────────────────────────────
let browser;
const moiConsole = [];   // mọi dòng console của mọi trang (không riêng lỗi): không được có chữ nào trong file
/** Trang mới: ghi lỗi, mọi lượt gọi bc.api.ls_nap.*, và trả lời hộp hỏi theo hàng đợi P.dap (hộp không chờ sẵn = lỗi). */
async function mo(base, { mobile = false, width = 390, truoc, hash = '#/nap-lich-su', dongHo = false } = {}) {
    const ctx = await browser.newContext(mobile
        ? { viewport: { width, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 }
        : { viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
    ctx.setDefaultTimeout(20000);
    ctx.setDefaultNavigationTimeout(60000);   // kbHiemGap mở cả chục trang một lúc: máy đang bận thì lượt tải đầu quá 20 giây
    const P = await ctx.newPage();
    Object.assign(P, { base, cham: mobile, loi: [], goi: [], dap: [], hop: [] });
    P.on('pageerror', (e) => P.loi.push('pageerror: ' + e.message));
    P.on('console', (m) => { moiConsole.push(m.text()); if (m.type() === 'error') P.loi.push('console: ' + m.text()); });
    P.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('favicon.ico')) P.loi.push(`${r.status()} ${r.url()}`); });
    P.on('requestfailed', (r) => P.loi.push(`hỏng ${r.failure()?.errorText} ${r.url()}`));
    P.on('request', (r) => {
        const m = /\/api\/method\/bc\.api\.ls_nap\.(\w+)/.exec(r.url());
        if (m) P.goi.push([m[1], /multipart/.test(r.headers()['content-type'] || '')
            ? {} : Object.fromEntries(new URLSearchParams(r.postData() || ''))]);
    });
    P.on('dialog', (d) => {
        const dongY = P.dap.shift();
        P.hop.push(d.message());
        if (dongY === undefined) P.loi.push(`hộp hỏi ngoài dự kiến: ${d.message().slice(0, 80)}`);
        return dongY ? d.accept() : d.dismiss();
    });
    if (dongHo) await P.clock.install();
    if (truoc) await truoc(P);
    await P.goto(`${base}/bc${hash}`);
    return P;
}
/** Bỏ khỏi sổ lỗi đúng những lỗi chờ sẵn của bước vừa rồi; còn lỗi khác hoặc không có lỗi nào như chờ → trượt. */
function nuot(P, nhan, mau) {
    const la = P.loi.filter((x) => !mau.test(x)), dung = P.loi.length - la.length;
    if (la.length || !dung) check(`${nhan}: chỉ có lỗi chờ sẵn`, false, `${dung} lỗi khớp ${mau}; khác: ${la.join(' | ')}`);
    P.loi.length = 0;
}
async function dong(P, nhan) {
    check(`${nhan}: không lỗi JS / console / HTTP, không hộp hỏi ngoài dự kiến`, !P.loi.length && !P.dap.length,
        [...P.loi, ...P.dap].join(' | '));
    await P.unrouteAll({ behavior: 'ignoreErrors' });
    await P.context().close();
}
const nhay = (P, sel) => (P.cham ? P.tap(sel) : P.click(sel));
/** Bấm một nút có hộp hỏi, trả lời dongY, trả chữ của hộp. */
async function bamHoi(P, sel, dongY) {
    const n = P.hop.length;
    P.dap.push(dongY);
    await nhay(P, sel);
    if (P.hop.length !== n + 1) { P.dap.length = 0; return `(${P.hop.length - n} hộp hỏi)`; }
    return P.hop[n];
}
const nut = (lenh) => `#nl-body [data-lenh="${lenh}"]`;
/** Lời báo ở chỗ `o` khi lệnh xong: "ok|loi|tin: chữ"; kèm chữ của lời báo khác nếu trên màn có hơn một. */
async function tin(P, o) {
    await P.waitForSelector(`#nl-tin-${o} .nl-bao`);
    return P.evaluate((s) => {
        const g = (e) => `${/nl-bao-(\w+)/.exec(e.className)[1]}: ${e.textContent.replace(/\s+/g, ' ').trim()}`;
        const ds = [...document.querySelectorAll('#nl-body .nl-bao')], day = document.querySelector(s);
        return [day, ...ds.filter((x) => x !== day)].map(g).join(' ++ ');
    }, `#nl-tin-${o} .nl-bao`);
}
/** Cả màn vẽ xong từ get_status(): các khối đang có. */
const cacKhoi = (P) => P.evaluate(() => [...document.querySelectorAll('#nl-body > *')].map((e) => e.id));
const choMan = (P, ds) => P.waitForFunction(
    (d) => JSON.stringify([...document.querySelectorAll('#nl-body > *')].map((e) => e.id)) === d, J(ds));
const lamMoi = async (P, ds = DU) => {
    const n = P.goi.length;
    await nhay(P, '#bc-btn-refresh');
    await P.waitForFunction(() => !document.querySelector('#bc-btn-refresh').classList.contains('bc-spin'));
    await choMan(P, ds);
    return P.goi.slice(n);
};
/** Điều khiển còn bấm được / đang tắt (kể cả nhãn "Chọn file" đi theo ô chọn file); chinh: nút chính (tím) của khung Nạp file. */
const dieuKhien = (P) => P.evaluate(() => {
    const ds = [...document.querySelectorAll('#nl-body button, #nl-body select, #nl-body input')]
        .filter((e) => !e.closest('.bc-pager'));
    const nhan = document.querySelector('#nl-tep + label');
    return { tat: ds.filter((e) => e.disabled).map((e) => e.dataset.lenh),
        mo: ds.filter((e) => !e.disabled).map((e) => e.dataset.lenh),
        chinh: ds.filter((e) => e.matches('#nl-nap .bc-btn-primary')).map((e) => e.dataset.lenh),
        nhanBamDuoc: nhan && getComputedStyle(nhan).pointerEvents !== 'none' };
});

// ─── Bộ thử tự gọi máy chủ (ngoài trang: không lẫn vào các lượt của màn, không dính đường chặn) ──────────────────────
async function post(P, method, form = {}, base = admin) {
    const r = await P.request.post(`${base}/api/method/${LS}${method}`, { form });
    return { ma: r.status(), j: await r.json().catch(() => ({})) };
}
async function guiTep(P, method, ten, form = {}, base = admin) {
    const r = await P.request.post(`${base}/api/method/${LS}${method}`, { multipart: { ...form,
        file: { name: 'thu', mimeType: 'application/octet-stream', buffer: fs.readFileSync(tep(ten)) } } });
    return { ma: r.status(), j: await r.json().catch(() => ({})) };
}
const trangThai = async (P) => (await post(P, 'get_status')).j.message;
/** Lời của máy chủ trong một phản hồi lỗi (_server_messages: mảng JSON của các chuỗi JSON). */
const loiCua = (r) => JSON.parse(JSON.parse(r.j._server_messages || '["{}"]')[0]).message;
const sha = (ten) => crypto.createHash('sha256').update(fs.readFileSync(tep(ten))).digest('hex');
const tra = (message) => ({ status: 200, contentType: 'application/json', body: J({ message }) });
const traLoi = (ma, chu) => ({ status: ma, contentType: 'application/json', body: J({ exc_type: 'ValidationError',
    _server_messages: J([J({ message: chu })]) }) });

/** Chạy một lệnh của seed_ui_ls_nap.py. */
function gieo(...ts) {
    const r = spawnSync('python3', ['-B', 'seed_ui_ls_nap.py', ...ts],
        { cwd: HERE, env: moiTruong(), encoding: 'utf8', timeout: 120000 });
    if (/^BỎ QUA/m.test(r.stdout || '')) { console.log(r.stdout.trim()); throw Object.assign(new Error('bỏ qua'), { boQua: true }); }
    if (r.status !== 0) throw new Error(`seed_ui_ls_nap.py ${ts[0]} hỏng: ${(r.stderr || r.stdout || '').slice(-1500)}`);
    return r.stdout.trim();
}
/** Kết nối thứ hai giữ khoá BC Settings; trả hàm nhả khoá. */
async function giuKhoa() {
    const p = spawn('python3', ['-B', 'seed_ui_ls_nap.py', 'giu-khoa'],
        { cwd: HERE, env: moiTruong(), stdio: ['pipe', 'pipe', 'inherit'] });
    mayChu.push(p);
    await new Promise((ok, hong) => {
        p.stdout.once('data', ok);
        p.once('exit', (ma) => hong(new Error(`giu-khoa dừng (mã ${ma})`)));
    });
    return () => new Promise((ok) => { p.removeAllListeners('exit'); p.once('exit', ok); p.stdin.end(); });
}

// ─── Đọc màn ─────────────────────────────────────────────────────────────────
/** Mọi thứ đang hiện trong #nl-body, thành chữ. Ô bảng = "chính | phụ"; ô chọn = chữ đang chọn. Bảng nhiều trang: chỉ trang đang mở. */
const docMan = (P) => P.evaluate(() => {
    const g = (e) => (e ? e.textContent.replace(/\s+/g, ' ').trim() : null);
    const q = (s, goc = document) => goc?.querySelector(s) ?? null;
    const o = (td) => (q('select', td) ? g(q('select', td).selectedOptions[0])
        : [...td.childNodes].map((n) => n.textContent.replace(/\s+/g, ' ').trim()).filter(Boolean).join(' | '));
    const dong = (tr) => [...tr.cells].map(o);
    const bang = (goc) => {
        const t = q('table.bc-table', goc);
        if (!t) return null;
        const tong = q('.bc-row-total', t), rows = [...t.tBodies[0].rows].filter((r) => r !== tong).map(dong);
        return { dau: [...t.tHead.rows[0].cells].map((c) => g(c)), rows, tong: tong && dong(tong) };
    };
    const the = (goc) => [...(goc?.querySelectorAll('.bc-kpi') || [])]
        .map((k) => ['label', 'value', 'sub'].map((x) => g(q(`.bc-kpi-${x}`, k))));
    const chu = (goc, s) => g(q(s, goc));
    const tt = q('#nl-tt'), moc = q('#nl-moc'), dung = q('#nl-dung'), xem = q('#nl-xem');
    const ben = (id) => {
        const e = q(`#nl-khop-${id}`);
        return e && { dau: g(q('.nl-ben-dau', e)), ghi: [...e.querySelectorAll('.nl-ghi')].map(g), ten: chu(e, '.nl-ten-bang'),
            bang: bang(e), trang: chu(e, '.bc-pager-info'), rong: q('.bc-progress > span', e).style.width };
    };
    return {
        khoi: [...document.querySelectorAll('#nl-body > *')].map((e) => e.id),
        tieuDe: [...document.querySelectorAll('#nl-body > section')].map((e) => g(q('.bc-card-title', e))),
        moDau: [...document.querySelectorAll('#nl-body > section')]
            .map((e) => q('.bc-card-head + .nl-de', e)?.textContent.trim().length > 20),
        tt: { nhan: chu(tt, '.bc-card-head .bc-badge'), trong: chu(tt, '.nl-trong'), the: the(tt), lanNap: chu(tt, '#nl-lan-nap'),
            bang: bang(tt),
            ghiNam: chu(tt, '[data-ghi="nam-tc"]'), trung: chu(tt, '[data-canh="trung"]') },
        moc: moc && { dang: chu(moc, '#nl-moc-dang'), chon: q('#nl-moc-chon').value, y: [...q('#nl-moc-chon').options].map(g),
            chuaLuu: chu(moc, '#nl-chua-luu'), le: chu(moc, '[data-ghi="so-le"]'),
            sau: chu(moc, '[data-ghi="sau-moc"]'), thieu: chu(moc, '[data-ghi="thieu"]') },
        dung: dung && { nhan: chu(dung, '.bc-card-head .bc-badge'), de: chu(dung, '.nl-de'), dang: chu(dung, '#nl-dung-dang'),
            nut: [...dung.querySelectorAll('.nl-hang button')].map((b) => `${g(b)}${b.disabled ? ' (tắt)' : ''}`) },
        khach: ben('khach'), hang: ben('hang'), suaTay: chu(document, '[data-ghi="sua-tay"]'),
        nhomKhach: bang(q('#nl-nhom-khach')), nhomHang: bang(q('#nl-nhom-hang')), nhomDe: chu(document, '#nl-nhom .nl-de'),
        yLoai: [...document.querySelectorAll('#nl-nhom-hang select')].map((s) => [...s.options].map((x) => `${x.value}=${g(x)}`)),
        tep: chu(document, '#nl-ten-tep'), kiemLai: chu(document, '[data-ghi="kiem-lai"]'),
        xem: xem && { the: the(xem), bang: bang(xem), ghiNam: chu(xem, '[data-ghi="nam-tc"]'), trung: chu(xem, '[data-canh="trung"]'),
            neu: [...xem.querySelectorAll('#nl-neu-nap > div')].map((d) => [chu(d, 'dt'), chu(d, 'dd')]) },
    };
});
/** Mọi dòng của một danh sách chưa khớp, lật hết các trang rồi về trang đầu: [tên | phụ, số, đường dẫn form]. */
async function docChuaKhop(P, id) {
    const goc = `#nl-khop-${id}`, ra = [];
    const doc = () => P.$$eval(`${goc} tbody tr`, (ds) => ds.map((tr) => { const a = tr.querySelector('a'); return [
        [...tr.cells[0].childNodes].map((n) => n.textContent.trim()).filter(Boolean).join(' | '), tr.cells[1].textContent.trim(),
        `${a.getAttribute('href')} ${a.target} ${a.rel}`]; }));
    for (;;) {
        ra.push(...await doc());
        const sau = await P.$(`${goc} .bc-pager-btn[data-dir="1"]:not([disabled])`);
        if (!sau) break;
        await sau.click();
    }
    const veTruoc = `${goc} .bc-pager-btn[data-dir="-1"]:not([disabled])`;
    while (await P.$(veTruoc)) await P.click(veTruoc);
    return ra;
}

// ─── Màn phải hiện gì, dựng từ phản hồi của máy chủ ──────────────────────────
const phanNam = (y, dau, cuoi) => {
    const muon = y.start.slice(0, 7) < dau, som = y.end.slice(0, 7) > cuoi;
    return muon && som ? khoang(dau, cuoi) : muon ? `từ ${my(dau)}` : som ? `đến ${my(cuoi)}` : '';
};
const choBangNam = (years, tong, dau, cuoi) => ({
    dau: ['Năm TC', 'Bán ra', 'Trả về', 'Thực bán', 'Hộp'],
    rows: years.slice().sort((a, b) => b.fy - a.fy).map((y) => [[y.label, phanNam(y, dau, cuoi)].filter(Boolean).join(' | '),
        tien(y.sales), tien(y.returns), tien(y.net), so(y.qty)]),
    tong: ['Cả kỳ', tien(tong.sales), tien(tong.returns), tien(tong.net), so(tong.qty)],
});
const choThe = (rows, k, h, thang, dau, cuoi) => [['Dòng số liệu', so(rows), 'tháng × khách × mã hàng'],
    ['Khách hàng', so(k), 'tên của hệ thống cũ'],
    ['Mã hàng', so(h), 'mã của hệ thống cũ'], ['Số tháng', so(thang), khoang(dau, cuoi)]];
const GHI_NAM = 'Bảng phân tích cũ tính năm TC từ tháng 4; ở đây tính theo BC Settings (từ tháng 5) nên số từng năm có thể khác '
    + 'bảng cũ — tổng cả kỳ thì trùng.';
const luc = (s) => `${s.slice(11, 16)} ngày ${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
function choTrung(ds, dang, lui) {
    if (!ds.length) return null;
    const ke = ds.map((x) => `${my(x.month)} (hệ thống mới bán ${tien(x.live_sales)})`).join(', ');
    return `${ds.length} tháng ${dang ? 'đang' : 'sẽ'} bị cộng hai lần vì cả hai hệ thống đều có số: ${ke}.${
        lui ? ` Chuyển mốc về hết ${my(lui)} thì hết trùng.` : ''}`;
}

/** Khối "Dùng trong báo cáo" ở từng trạng thái; coMoc = false: đã nạp mà chưa đặt mốc. */
const choDung = (bat, coMoc = true) => ({
    nhan: bat ? 'Đang bật' : 'Đang tắt',
    de: `Lấy số cũ làm kỳ so sánh — cùng kỳ, năm trước, mùa Tết trước — ở các màn ${BAO_CAO}.`,
    dang: bat ? 'Đang bật: mọi người xem các màn đó đều thấy số cũ. Kỳ nào dừng giữa tháng thì là số ước tính, có dấu ≈, vì hệ thống cũ '
        + 'chỉ có số theo tháng.' : `Đang tắt: các màn đó chỉ có số trên ERPNext.${
        coMoc ? '' : ' Chọn mốc dùng số cũ ở trên thì các màn đó dùng số cũ luôn.'}`,
    nut: [bat ? 'Tắt' : `Bật số cũ trong báo cáo${coMoc ? '' : ' (tắt)'}`],
});
/** Lời hỏi trước khi bật / tắt; moc: "MM/YYYY". */
const choHoiDung = (bat, moc) => (bat ? ['Bật số hệ thống cũ trong các báo cáo?', '',
    `• Cùng kỳ, năm trước, mùa Tết trước ở ${BAO_CAO} sẽ tính cả số cũ đến hết ${moc}, với mọi người xem.`,
    '• Kỳ dừng giữa tháng là số ước tính (dấu ≈); tăng trưởng khi đó chỉ tính trên các tháng đã trọn.', '',
    'Số đã nạp không bị sửa; tắt lại lúc nào cũng được.'] : ['Tắt số hệ thống cũ trong các báo cáo?', '',
    `• ${BAO_CAO} trở lại chỉ dùng số trên ERPNext: cùng kỳ năm trước sẽ thiếu hoặc trống.`,
    '• Màn Lịch sử bán hàng không đổi.']).join('\n');
const MAN_CA_BAO_CAO = 'Màn Lịch sử bán hàng và các báo cáo dùng số cũ';
const DA_BAT = `ok: Đã bật: ${BAO_CAO} đã có số cũ làm kỳ so sánh.`, DA_TAT = 'ok: Đã tắt: các báo cáo chỉ còn dùng số trên ERPNext.';

function choMan2(t) {
    const m = t.match, dau = t.months[0], cuoi = t.months[t.months.length - 1], l = t.late, e = t.early;
    const lamMoc = t.months.filter((x) => x >= t.regular_from).reverse();
    const thieu = t.cutover && t.live_first ? cacThang(congThang(t.cutover, 1), congThang(t.live_first, -1)) : [];
    const cuaSo = `24 tháng đến hết ${my(t.cutover)}`;
    const ben = (ten, mot, x, theo, ds, cot, dong, bo) => {
        const chua = x.total - x.linked;
        return { dau: `${ten}: đã khớp ${so(x.linked)} / ${so(x.total)} ${so(x.manual)} sửa tay`,
            ten: `${ten} chưa khớp (${so(ds.length)})`,
            ghi: [`Phần đã khớp chiếm ${pt(x.share)} ${theo} của ${cuaSo}.`,
                ...(chua > ds.length ? [`${so(chua - ds.length)} ${mot} khác không liệt kê: ${bo}.`] : [])],
            bang: { dau: [ten, cot], rows: ds.slice(0, 10).map(dong), tong: null }, trang: ds.length > 10
                ? `Trang 1/${Math.ceil(ds.length / 10)} · ${ds.length} dòng` : null,
            rong: `${x.share}%` };
    };
    return {
        khoi: DU, tieuDe: ['Trạng thái', 'Mốc dùng số cũ', 'Dùng trong báo cáo', 'Khớp khách hàng, mã hàng', 'Nhóm cũ → kênh, loại hàng',
            'Nạp file', 'Xoá dữ liệu lịch sử'],
        moDau: DU.map(() => true),
        tt: { nhan: `Dùng đến hết ${my(t.cutover)}`, trong: null,
            the: choThe(t.info.rows, m.customers.total, m.items.total, t.months.length, dau, cuoi),
            lanNap: `Nạp lúc ${luc(t.info.at)} · mã file ${t.info.sha} (cùng một file thì cùng mã)`,
            bang: choBangNam(t.years, t.totals, dau, cuoi),
            ghiNam: GHI_NAM, trung: choTrung(t.overlap, true, t.overlap.length && congThang(t.overlap[0].month, -1)) },
        moc: {
            dang: `Đang dùng: đến hết ${my(t.cutover)} ${AI[t.cutover_by]} ${t.cutover_by === 'auto'
                ? `Hệ thống tự chọn lúc nạp: tháng cuối còn bán đều trước khi hệ thống mới bán đều. ${
                    'Đồng ý thì bấm Lưu để các lần nạp sau giữ mốc này.'}`
                : 'Lần nạp sau vẫn giữ mốc này, miễn là file mới còn có số của tháng đó.'}`,
            chon: t.cutover, y: lamMoc.map((x) => my(x) + (x === t.info.suggested ? ' — gợi ý' : '')), chuaLuu: '',
            le: e && `Trước ${my(t.regular_from)}, số cũ chỉ có vài dòng lẻ ${khoang(e.first, e.last)}: bán ra ${tien(e.sales)}, ${
                `trả về ${tien(e.returns)}, thực bán ${tien(e.net)} — không dùng.`}`,
            sau: l && `Sau mốc, số cũ còn ${khoang(l.first, l.last)}: bán ra ${tien(l.sales)}, trả về ${tien(l.returns)}, ${
                `thực bán ${tien(l.net)} — không dùng.`}`,
            thieu: thieu.length ? `Tháng ${khoang(thieu[0], thieu[thieu.length - 1])} đang trống: ${
                `sau mốc thì không dùng số cũ, còn hệ thống mới bán đều từ ${my(t.live_first)}.`}` : null,
        },
        dung: choDung(t.in_reports, !!t.cutover),
        khach: ben('Khách', 'khách', m.customers, 'thực bán', m.unlinked_customers, 'Thực bán',
            (r) => [squash(r.customer), tien(r.net)],
            'đã xem trên form và để trống (không có khách tương ứng)'),
        hang: ben('Mã hàng', 'mã hàng', m.items, 'số hộp', m.unlinked_items, 'Hộp',
            (r) => [`${r.item_code} | ${r.item_name}`, so(r.qty)],
            'mã giả trong ngoặc như “(không rõ)”, hoặc đã xem trên form và để trống'),
        suaTay: `Bấm một dòng để mở form của nó ở tab mới. Sửa liên kết trên form rồi bấm Lưu; “Khớp lại” không đụng tới dòng đã sửa tay (${
            so(m.customers.manual + m.items.manual)} dòng). Sửa xong, bấm ↻ ở đầu trang để đọc lại số ở đây.`,
        nhomKhach: { dau: ['Nhóm khách cũ', '% thực bán', 'Kênh'], tong: null,
            rows: t.groups.map((g) => [`${g.old_group} | ${so(g.customers)} khách`, pt(g.share), g.channel_label]) },
        nhomHang: { dau: ['Nhóm hàng cũ', '% bán ra', 'Loại hàng'], tong: null,
            rows: t.kinds.map((k) => [`${k.old_group} | ${so(k.items)} mã, ${so(k.unlinked)} chưa khớp`,
            pt(k.share), k.overridden ? LOAI[k.kind] : `Mặc định (${LOAI[k.default_kind]})`]) },
        nhomDe: 'Khách và mã hàng chưa khớp được xếp kênh, loại hàng theo nhóm của hệ thống cũ. Đã khớp thì theo nhóm đang dùng trên'
            + ` hệ thống mới. Cột % tính trên toàn bộ số cũ đến hết ${my(t.cutover)}.`,
        yLoai: t.kinds.map((k) => [`=Mặc định (${LOAI[k.default_kind]})`, 'tet=Hàng Tết', 'traditional=Truyền thống', 'other=Khác']),
    };
}
/** Cả màn (trừ khung Nạp file) = trạng thái máy chủ đang có; trả trạng thái đó. */
async function soMan(P, nhan, t) {
    t = t || await trangThai(P);
    const { tep: _tep, xem: _xem, kiemLai: _kiemLai, ...man } = await docMan(P);
    same(`${nhan}: mọi số và chữ trên màn = máy chủ`, man, choMan2(t));
    return t;
}
/** Danh sách chưa khớp (mọi trang) + đường dẫn mở form Desk = máy chủ. */
async function soChuaKhop(P, nhan, t) {
    const dau = (dt, r) => `/app/${dt}/${r.name} _blank noopener`;
    same(`${nhan}: danh sách khách và mã hàng chưa khớp, đủ mọi trang, mỗi dòng dẫn tới form của nó`,
        [await docChuaKhop(P, 'khach'), await docChuaKhop(P, 'hang')],
        [t.match.unlinked_customers.map((r) => [r.customer, tien(r.net), dau('bc-sales-history-customer', r)]),
            t.match.unlinked_items.map((r) => [`${r.item_code} | ${r.item_name}`, so(r.qty), dau('bc-sales-history-item', r)])]);
}
const keTen = (ds) => ds.map((g) => `“${g}”`).join(', ');
/** Khối kết quả kiểm tra = phản hồi preview() bộ thử tự gọi với cùng file. */
function choXem(x) {
    const c = x.loaded, k = x.manual.customers, h = x.manual.items, { kept: giu, lost: bo } = x.manual.kinds;
    const l = x.late, e = x.early;
    const thay = !c ? 'Không thay gì — hệ thống chưa có số cũ nào.'
        : `Toàn bộ số cũ đang có: ${soDong(c)}, ${khoang(c.first, c.last)} (nạp lúc ${luc(c.at)}).`
            + (x.same_file ? ' File này chính là file đang dùng (cùng mã file): nạp lại thì số vẫn như cũ.' : '');
    const lkGiu = khachHang(k.kept, h.kept), lkMat = khachHang(k.lost, h.lost);
    const mat = lkMat && `${lkGiu ? 'mất' : 'Mất hết:'} ${lkMat} (tên / mã cũ không còn trong file này, hoặc bản ghi được nối đã bị xoá)`;
    const loai = [giu.length ? `Giữ ${keTen(giu)}` : '', bo.length ? `bỏ ${keTen(bo)} (file này không còn nhóm đó)` : ''];
    return {
        the: choThe(x.file.rows, x.file.customers, x.file.items, x.file.months, x.file.first, x.file.last),
        bang: choBangNam(x.years, x.totals, x.file.first, x.file.last),
        ghiNam: GHI_NAM, trung: choTrung(x.overlap, false),
        neu: [
            ['Thay thế', thay],
            ['Mốc dùng số cũ', `${x.cutover.value ? `đến hết ${my(x.cutover.value)} ${AI[x.cutover.by]}` : 'chưa có'} ${x.cutover.note}`],
            e && [`Trước ${my(x.regular_from)}`, `chỉ có vài dòng lẻ, ${khoang(e.first, e.last)}: bán ra ${tien(e.sales)}, ${
                `trả về ${tien(e.returns)} — không dùng.`}`],
            l && ['Sau mốc', `${khoang(l.first, l.last)}: bán ra ${tien(l.sales)}, trả về ${tien(l.returns)} — không dùng.`],
            ['Liên kết sửa tay', !lkGiu ? mat || 'Chưa có dòng nào sửa tay.'
                : lkMat ? `Giữ ${lkGiu} · ${mat}` : `Giữ hết: ${lkGiu}`],
            giu.length + bo.length ? ['Loại hàng đổi tay', loai.filter(Boolean).join(' · ')] : null,
        ].filter(Boolean),
    };
}
/** Lời hỏi trước khi nạp, theo preview(); bat: các báo cáo đang dùng số cũ (file không có mốc dùng được thì thôi dùng). */
function choHoiNap(x, bat = false) {
    const c = x.loaded, k = x.manual.customers, h = x.manual.items, { kept: giu, lost: bo } = x.manual.kinds;
    const o = x.overlap, e = x.early, le = e && `${khoang(e.first, e.last)}, bán ra ${tien(e.sales)}`;
    const moc = x.cutover.value ? `đến hết ${my(x.cutover.value)} (${AI[x.cutover.by]})` : 'chưa có';
    const mocCu = c?.cutover && c.cutover !== x.cutover.value ? `, đang là hết ${my(c.cutover)}` : '';
    const lkGiu = khachHang(k.kept, h.kept), lkMat = khachHang(k.lost, h.lost);
    return ['Nạp file này vào hệ thống?', '', `Trong file: ${soDong(x.file)}, ${khoang(x.file.first, x.file.last)}.`,
        c ? `THAY TOÀN BỘ số cũ đang có: ${soDong(c)}, ${khoang(c.first, c.last)}.` : 'Hệ thống chưa có số cũ nào nên không thay gì.', '',
        `• Mốc dùng số cũ: ${moc}${mocCu}. ${x.cutover.note}`,
        ...(e ? [`• Trước ${my(x.regular_from)} chỉ có vài dòng lẻ (${le}): không dùng.`] : []),
        `• Liên kết sửa tay: ${!lkGiu && !lkMat ? 'chưa có dòng nào' : !lkMat ? `giữ hết (${lkGiu})`
            : lkGiu ? `giữ ${lkGiu}; MẤT ${lkMat}` : `MẤT HẾT (${lkMat})`}.`,
        ...(giu.length ? [`• Loại hàng đổi tay được giữ: ${keTen(giu)}.`] : []),
        ...(bo.length ? [`• Loại hàng đổi tay BỊ BỎ: ${keTen(bo)} (file này không còn nhóm đó).`] : []),
        ...(o.length ? [`• CỘNG HAI LẦN tháng ${khoang(o[0].month, o[o.length - 1].month)}: cả hai hệ thống đều có số.`] : []),
        ...(bat ? [x.cutover.value ? '• Các báo cáo đang dùng số cũ sẽ đổi theo file này ngay.'
            : `• ${BAO_CAO}: THÔI dùng số cũ, với mọi người xem, cho tới khi chọn mốc.`] : x.cutover.value && !c?.cutover
            ? [`• ${BAO_CAO}: có số cũ làm kỳ so sánh ngay khi nạp xong, với mọi người xem.`] : []), '',
        'Khách hàng, mã hàng, hoá đơn của hệ thống mới không bị đụng tới.'].join('\n');
}
/** Lời hỏi trước khi xoá, theo get_status(); bat: các báo cáo đang dùng số cũ. */
function choHoiXoa(t, bat) {
    const m = t.match, tay = m.customers.manual + m.items.manual, loai = t.kinds.filter((k) => k.overridden).length;
    return ['Xoá toàn bộ số hệ thống cũ?', '', 'Sẽ mất, không khôi phục được:',
        `• ${soDong({ rows: t.info.rows, customers: m.customers.total, items: m.items.total })}, ${khoang(t.months[0], t.months.at(-1))}`,
        ...(tay ? [`• ${tay} liên kết sửa tay`] : []), ...(t.cutover ? [`• Mốc dùng số cũ: đến hết ${my(t.cutover)}`] : []),
        ...(loai ? [`• ${loai} nhóm hàng đã đổi loại`] : []),
        ...(bat || !t.cutover ? [] : ['• Lựa chọn tắt số cũ trong các báo cáo: nạp lại thì các báo cáo dùng số cũ luôn']), '',
        'Màn Lịch sử bán hàng sẽ trống cho tới khi nạp lại file.',
        ...(bat ? [`${BAO_CAO} thôi dùng số cũ: cùng kỳ năm trước sẽ thiếu hoặc trống.`] : []),
        'Khách hàng, mã hàng, hoá đơn của hệ thống mới không bị đụng tới.'].join('\n');
}
/** Nạp xong: các báo cáo có số cũ luôn; quản trị đã tắt từ trước thì nói vẫn tắt, kèm nút đi tới khung "Dùng trong báo cáo". */
const choNapXong = (r, dau = 'Đã nạp xong:') => `ok: ${dau} ${soDong(r)}, ${khoang(r.first, r.last)}. `
    + `Dùng số cũ đến hết ${my(r.cutover)} (${AI[r.cutover_by]}). Đã khớp ${r.linked.customers} khách, ${r.linked.items} mã hàng.`
    + ` ${r.in_reports ? `${BAO_CAO} đã có số cũ làm kỳ so sánh.` : 'Các báo cáo khác vẫn đang tắt số cũ.'} Xem màn Lịch sử bán hàng.${
        r.in_reports ? '' : ' Tới khung Dùng trong báo cáo'}`;
const napXongTu = (t) => ({ ...t.info, cutover: t.cutover, cutover_by: t.cutover_by, in_reports: t.in_reports,
    linked: { customers: t.match.customers.linked, items: t.match.items.linked } });
const DOC_DUOC = 'ok: File đọc được. Chưa nạp gì — xem kết quả bên dưới rồi bấm “Nạp vào hệ thống”.';
const CHUA_RO = 'loi: Chưa rõ đã nạp hay chưa. Mất kết nối tới máy chủ. Cũng chưa hỏi lại được máy chủ: có mạng lại thì hỏi lại '
    + 'trước khi nạp lần nữa. Hỏi lại máy chủ';
/** Đã hỏi lại được: máy chủ không nạp, không còn lượt ghi nào. */
const khongNap = (con, vi) => `loi: Máy chủ không nạp file này, cũng không còn lượt nạp nào đang chạy — ${con}. ${vi} `;
const THU_LAI = 'Bấm “Nạp vào hệ thống” để thử lại.', MAT_MANG = 'Mất kết nối tới máy chủ.';
const CHUA_NAP = khongNap('số cũ còn nguyên', MAT_MANG) + THU_LAI;
const DANG_GHI = 'Máy chủ vẫn đang ghi… Hỏi lại mỗi 10 giây, tối đa khoảng 5 phút — cứ để trang này mở.';
const CON_GHI = 'loi: Chưa có kết quả: máy chủ vẫn đang chạy một lượt nạp / chỉnh số hệ thống cũ, có thể chính là lượt vừa gửi. '
    + 'Đợi ít phút rồi hỏi lại trước khi nạp lần nữa. Hỏi lại máy chủ';
const KIEM_LAI = 'Kết quả kiểm tra trước đã bỏ vì trạng thái vừa đổi hoặc vừa đọc lại — bấm “Kiểm tra file” lại trước khi nạp.';
const NGAT = 'Đã nạp xong (lượt nạp bị ngắt giữa chừng, vừa hỏi lại máy chủ):';

/** Bố cục: trang cuộn ngang, khung bảng / phần tử vượt mép phải, cụm số gãy dòng, chữ bị cắt, nút khuất trong bảng cuộn. [] = ổn. */
const boCuc = (P) => P.evaluate(() => {
    const w = document.documentElement.clientWidth, loi = [];
    if (document.scrollingElement.scrollWidth > w) loi.push(`trang cuộn ngang ${document.scrollingElement.scrollWidth} > ${w}`);
    document.querySelectorAll('#nl-body *').forEach((e) => {
        const chu = e.textContent.trim().slice(0, 40), r = e.getBoundingClientRect();
        if (e.matches('.nl-an') || !r.width) return;
        if (e.matches('.nl-nb') && e.getClientRects().length > 1) loi.push(`gãy dòng: ${chu}`);
        if (e.matches('button, select, label.bc-btn') && (r.right > w || r.left < 0)) loi.push(`nút khuất ngoài mép: ${chu}`);
        const ben = e.closest('.nl-ben')?.getBoundingClientRect();
        if (e.matches('#nl-nhom select') && r.right > ben.right + 0.5) loi.push(`ô chọn ra khỏi khung bảng: ${chu}`);
        if (e.closest('.bc-table-scroll') && !e.matches('.bc-table-scroll')) return;
        if (r.right > w + 0.5) loi.push(`vượt mép phải: ${e.className || e.tagName} ${Math.round(r.right)}`);
        const cat = ['hidden', 'clip'].includes(getComputedStyle(e).overflowX);
        if (chu && cat && e.scrollWidth > e.clientWidth + 1) loi.push(`chữ bị cắt: ${chu}`);
    });
    return loi.slice(0, 6);
});
const kiemBoCuc = async (P, nhan) => same(`${nhan}: vừa khung (không cuộn ngang, không gãy số, không nút khuất)`, await boCuc(P), []);

// ─── Thao tác ────────────────────────────────────────────────────────────────
async function chonFile(P, ten) {
    await P.setInputFiles('#nl-tep', path.isAbsolute(ten) ? ten : tep(ten));
    await P.waitForFunction(() => !document.querySelector('#nl-body .nl-cho'));
}
/** Chọn file rồi "Kiểm tra file"; trả phản hồi preview() bộ thử tự gọi với cùng file. */
async function kiemTra(P, ten) {
    await chonFile(P, ten);
    await nhay(P, nut('kiem-tra'));
    await tin(P, 'nap');
    return (await guiTep(P, 'preview', ten)).j.message;
}
const doiHash = (P, h) => P.evaluate((x) => { location.hash = x; }, h);
/** Giữ mọi lượt gọi `method` tới khi nhả; trả {den: lượt đầu tiên đã tới (hỏng nếu 20 giây không có lượt nào), nha: cho đi tiếp
 *  rồi gỡ đường chặn}. */
async function giu(P, method, roi = (r) => r.continue()) {
    let nha, bao;
    const mo1 = new Promise((ok) => { nha = ok; }), viec = [];
    const den = new Promise((ok, hong) => {
        bao = ok;
        setTimeout(hong, 20000, new Error(`màn không gửi lượt ${method} nào`)).unref();
    });
    await P.route(glob(method), (r) => { bao(r); viec.push(mo1.then(() => roi(r))); return viec[viec.length - 1]; });
    return { den, nha: async () => { nha(); await Promise.all(viec); await P.unroute(glob(method)); } };
}
/** Tua đồng hồ của trang từng `buoc` giây tới khi có lời báo cuối ở một trong các chỗ `o` (màn nghỉ giữa các lần hỏi lại máy
 *  chủ). Tua đủ mà chưa có thì chờ thêm theo giờ thật: máy đang tải nặng, lượt gọi thật chưa kịp xong. */
async function tuaToi(P, o, giay = 40, buoc = 1) {
    const cho = o.map((x) => `#nl-tin-${x} .nl-bao`).join(', ');
    for (let i = 0; i < giay * 2; i += buoc) {
        if (await P.$(cho)) return;
        await P.clock.fastForward(buoc * 1000);
        await P.waitForTimeout(15);
    }
    await P.waitForSelector(cho, { timeout: 30000 })
        .catch(() => { throw new Error(`không có lời báo ở ${o} sau ${giay * 2} giây tua + 30 giây chờ`); });
}

// ─── Kịch bản ────────────────────────────────────────────────────────────────
let RAW, RAW_LE, KHOP, X;   // ls.json, ls_le.json, khop.json, số tự cộng của ls.json với mốc 04/2026

/** Bộ thử tự kiểm mình: định dạng và bộ giải mã ra đúng số viết tay của ls_fixture. */
function soTuKiem() {
    same('bộ thử: định dạng ra đúng chuỗi viết tay',
        [...[126091000000, 1999999999, 375400000, 24600000, 12500, 0].map(tien), so(2443824), pt(83.4), pt(100),
            khoang('2026-05', '2026-05')],
        ['126,1 tỷ', '2 tỷ', '375 tr', '24,6 tr', '13k', '0', '2.443.824', '83,4%', '100,0%', '05/2026']);
    same('bộ thử: số tự cộng từ ls.json = số viết tay',
        [X.file, X.tong, X.thung, X.nam.map((y) => y.sales), X.khach.linked, X.hang.linked, X.sau, X.tu, X.le], [
        { rows: 3249, customers: 30, items: 16, months: 42, first: '2023-01', last: '2026-06' },
        { sales: 126091000000, returns: 3923090000, net: 122167910000, qty: 2443824 },
        96358, [8820000000, 34820000000, 38510000000, 43864000000, 77000000], 19, 10,
        { first: '2026-05', last: '2026-06', sales: 77000000, returns: 24600000, net: 52400000 }, '2023-01', null]);
    const le = tuTinh(RAW_LE, KHOP, '2026-04');
    same('bộ thử: ls_le.json = ls.json + ba dòng lẻ trước 01/2023 (viết tay); tỷ lệ khớp, tỷ trọng nhóm không đổi',
        [le.file.rows, le.file.first, le.nam.map((y) => y.fy), le.tu, le.le, le.khach, le.hang, le.nhomKhach, le.nhomHang],
        [3252, '2009-11', [2009, 2021, 2022, 2023, 2024, 2025, 2026], '2023-01',
            { first: '2009-11', last: '2022-12', sales: 9005000000, returns: 500000, net: 9004500000 },
            X.khach, X.hang, X.nhomKhach, X.nhomHang]);
}

async function kbNguoiXem() {
    const n = '[người xem]', P = await mo(viewer);
    await P.waitForFunction(() => /^#\/tong-quan/.test(location.hash));
    const Q = await mo(viewer, { hash: '#/an-mang' });
    await Q.waitForFunction(() => /^#\/tong-quan/.test(location.hash));
    check(`${n} mở #/nap-lich-su bị đưa về Tổng quan như màn quản trị khác, không vẽ gì của màn này`,
        !(await P.$('#nl-body')) && !P.goi.length, J(P.goi));
    check(`${n} menu không có mục này`, await P.evaluate(() => !!document.querySelector('#bc-sidebar a[data-route="/tong-quan"]')
        && !document.querySelector('[data-route="/nap-lich-su"], a[href*="nap-lich-su"]')));
    const goi = [['get_status', {}], ['set_cutover', { cutover: '2026-04' }], ['set_in_reports', { on: 1 }],
        ['set_kind', { old_group: 'Hộp', kind: 'tet' }], ['rematch', {}], ['clear', {}]];
    const kq = [];
    for (const [m, f] of goi) kq.push([m, await post(P, m, f, viewer)]);
    for (const m of ['preview', 'commit']) kq.push([m,
        await guiTep(P, m, 'ls.html', m === 'commit' ? { sha256: sha('ls.html') } : {}, viewer)]);
    same(`${n} cả 8 method của ls_nap trả 403, không kèm dữ liệu`, kq.map(([m, r]) => [m, r.ma, r.j.message ?? null, loiCua(r)]),
        kq.map(([m]) => [m, 403, null, 'Chỉ quản trị (System Manager) được nạp / chỉnh số hệ thống cũ.']));
    const chu = await P.evaluate(async () => {
        const url = performance.getEntriesByType('resource').map((x) => x.name)
            .find((x) => /\/views\/[\w-]+\.js/.test(x)).replace(/views\/[\w-]+\.js/, 'views/nap-lich-su.js');
        const hop = document.createElement('div');
        await (await import(url)).render({ container: hop, isCurrent: () => true });
        return hop.textContent.replace(/\s+/g, ' ').trim();
    });
    check(`${n} gọi thẳng render() của màn: chỉ có "Chỉ dành cho quản trị", không gửi lượt nào`,
        chu === '🔒 Chỉ dành cho quản trị' && !P.goi.length, chu);
    await dong(Q, `${n} màn quản trị khác`);
    await dong(P, n);
}

/** Chưa nạp gì: hai khối; file bị loại ngay tại trình duyệt; file máy chủ từ chối. Không việc nào được ghi. */
async function kbTuChoi(P, n) {
    check(`${n} dấu build`, moiConsole.some((x) => x.includes(`[BC] shell build=${SHELL_BUILD}`)), moiConsole.slice(0, 3).join(' | '));
    await choMan(P, TRONG);
    const m = await docMan(P);
    same(`${n} chưa nạp gì: chỉ có Trạng thái và Nạp file, mỗi khối mở đầu bằng một câu nói để làm gì`,
        [m.tieuDe, m.moDau, m.tt.nhan, m.tt.trong, m.tt.the, m.tep, m.xem], [['Trạng thái', 'Nạp file'], [true, true], 'Chưa có số',
            'Chưa nạp số hệ thống cũ Màn Lịch sử bán hàng còn trống. Chọn file ở khung Nạp file bên dưới, kiểm tra, rồi nạp một lần.',
            [], 'Chưa chọn file (.html hoặc .json, tối đa 24 MB)', null]);
    same(`${n} chưa chọn file thì "Kiểm tra file" chưa bấm được`, await dieuKhien(P),
        { tat: ['kiem-tra'], mo: ['chon-tep'], chinh: [], nhanBamDuoc: true });
    check(`${n} đúng mục menu quản trị`,
        await P.evaluate(() => document.querySelector('#bc-sidebar a[data-route="/nap-lich-su"]')?.classList.contains('bc-active')
        && document.querySelector('#bc-header-title').textContent === 'Nạp số hệ thống cũ'));
    await kiemBoCuc(P, `${n} chưa nạp gì`);

    // Trình duyệt tự loại, chưa gửi gì
    fs.writeFileSync(tep('khac.html'), `<html><body>const raw = 1; ${TEN_KIN}</body></html>`);
    fs.writeFileSync(tep('trong.json'), '');
    fs.writeFileSync(tep('to.html'), 'const RAW={}');
    fs.truncateSync(tep('to.html'), 24 * 1024 * 1024 + 60000);
    fs.writeFileSync(tep('vua.html'), 'const RAW={}');
    fs.truncateSync(tep('vua.html'), 24 * 1024 * 1024);
    P.goi.length = 0;
    for (const [ten, cho] of [
        ['khac.html', 'Không thấy khối dữ liệu RAW trong file “khac.html” — chọn đúng file .html của bảng phân tích cũ, '
            + 'hoặc file .json xuất từ nó.'],
        ['trong.json', 'File “trong.json” trống, không có nội dung.'],
        ['to.html', 'File “to.html” nặng 24,1 MB, quá 24 MB — không phải file của bảng phân tích cũ.']]) {
        await chonFile(P, ten);
        same(`${n} ${ten}: loại ngay, nói rõ vì sao`, [await tin(P, 'nap'), (await dieuKhien(P)).tat],
            [`loi: ${cho} Chưa gửi gì lên máy chủ.`, ['kiem-tra']]);
    }
    await chonFile(P, 'vua.html');
    same(`${n} đúng 24 MB thì vẫn nhận, lời báo cũ mất`,
        [(await docMan(P)).tep, (await dieuKhien(P)).tat, await P.$('#nl-body .nl-bao')], ['vua.html 24 MB', [], null]);
    const [hopTep] = await Promise.all([P.waitForEvent('filechooser'), nhay(P, '#nl-tep + label')]);
    await hopTep.setFiles([]);   // như bấm Huỷ trong hộp chọn file
    same(`${n} "Chọn file khác…" mở hộp chọn một file .html / .json; không chọn gì thì file đang có còn nguyên`,
        [hopTep.isMultiple(), await P.getAttribute('#nl-tep', 'accept'), (await docMan(P)).tep, await P.$('#nl-body .nl-bao')],
        [false, '.html,.json', 'vua.html 24 MB', null]);
    check(`${n} chưa có lượt nào gửi lên máy chủ`, !P.goi.length, J(P.goi));

    // Máy chủ từ chối: nguyên lời của máy chủ, cạnh nút, giữ tới thao tác sau
    for (const [ten, cho] of [['ls_hong.html', 'File không đúng: không thấy khối dữ liệu RAW của bảng phân tích cũ.'],
        ['ls_ten_dai.html', 'File không đúng: custs[29] dài hơn 200 ký tự.']]) {
        await chonFile(P, ten);
        await nhay(P, nut('kiem-tra'));
        const that = await guiTep(P, 'preview', ten);
        same(`${n} ${ten}: hiện nguyên lời máy chủ`, [await tin(P, 'nap'), loiCua(that), that.ma], [`loi: ${cho}`, cho, 417]);
        same(`${n} ${ten}: nút mở lại, file vẫn được giữ, không có kết quả kiểm tra`,
            [(await dieuKhien(P)).tat, (await docMan(P)).tep.split(' ')[0], (await docMan(P)).xem], [[], ten, null]);
        nuot(P, `${n} ${ten}`, /\b417\b/);
    }
    check(`${n} không chữ nào trong file lọt ra màn`, !(await P.content()).includes(TEN_KIN.slice(0, 12)));
    same(`${n} bị từ chối thì không ghi gì`, ((t) => [t.available, t.info, t.months])(await trangThai(P)), [false, null, []]);
    same(`${n} trình đọc màn hình nghe được lời báo`,
        await P.evaluate(() => [document.querySelector('#nl-doc').getAttribute('aria-live'),
            document.querySelector('#nl-doc').textContent]),
        ['polite', 'File không đúng: custs[29] dài hơn 200 ký tự.']);
}

/** Chưa có số cũ nào mà đứt mạng trước khi máy chủ nhận file: lời báo không được nói "số cũ còn nguyên". */
async function kbMangLucTrong(n) {
    const P = await mo(admin, { dongHo: true });
    await choMan(P, TRONG);
    await kiemTra(P, 'ls.json');
    await P.route(glob(`${LS}commit`), (r) => r.abort('connectionreset'));
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    same(`${n} đứt mạng lúc nạp lần đầu: nói rõ hệ thống vẫn chưa có số cũ nào`,
        [await tin(P, 'ghi'), await cacKhoi(P), (await trangThai(P)).available],
        [khongNap('hệ thống vẫn chưa có số cũ nào', MAT_MANG) + THU_LAI, TRONG, false]);
    nuot(P, n, /ERR_CONNECTION_RESET/);
    await dong(P, n);
}

/** Kiểm tra file → bấm Huỷ → nạp thật: các báo cáo có số cũ luôn. Xong: số cũ đã nạp, mốc gợi ý 04/2026, đã tắt trong báo cáo. */
async function kbNap(P, n) {
    await chonFile(P, 'ls.html');
    const kb = so(fs.statSync(tep('ls.html')).size / 1024);
    same(`${n} chọn file khác: lời báo cũ mất, tên và cỡ file hiện ra, "Kiểm tra file" bấm được`,
        [(await docMan(P)).tep, await P.$('#nl-body .nl-bao'), (await dieuKhien(P)).tat], [`ls.html ${kb} KB`, null, []]);
    const g = await giu(P, `${LS}preview`);
    await nhay(P, nut('kiem-tra'));
    const yc = (await g.den).request(), than = yc.postDataBuffer().toString('latin1');
    const luc1 = await dieuKhien(P);
    same(`${n} đang kiểm tra: có tiến độ, mọi nút tắt`,
        [squash(await P.textContent('#nl-tin-nap .nl-cho')), luc1.mo, luc1.nhanBamDuoc],
        ['Đang gửi và kiểm tra file, chưa ghi gì vào hệ thống…', [], false]);
    check(`${n} lượt gửi file: có tiêu đề CSRF, chỉ một ô "file", không kèm tên file trên máy người dùng`,
        !!yc.headers()['x-frappe-csrf-token'] && (than.match(/Content-Disposition: form-data; /g) || []).length === 1
        && /^-+\S+\r\nContent-Disposition: form-data; name="file"; filename="so-he-thong-cu"\r\n/.test(than), than.slice(0, 200));
    await g.nha();
    same(`${n} kiểm tra xong: nói rõ chưa nạp gì, nút mở lại, nút chính là nạp`,
        [await tin(P, 'nap'), (await dieuKhien(P)).tat, (await dieuKhien(P)).chinh], [DOC_DUOC, [], ['nap']]);
    const x = (await guiTep(P, 'preview', 'ls.html')).j.message, man = (await docMan(P)).xem;
    same(`${n} kết quả kiểm tra = preview() của máy chủ`, man, choXem(x));
    same(`${n} kết quả kiểm tra = số tự cộng từ file`,
        [x.file, { ...x.totals, cartons: undefined }, x.totals.cartons, namTuApi(x.years), x.late, x.sha256],
        [X.file, { ...X.tong, cartons: undefined }, X.thung, X.nam, X.sau, sha('ls.html')]);
    same(`${n} thẻ số của kết quả kiểm tra, viết tay`, man.the.map((o) => o[1]), ['3.249', '30', '16', '42']);
    await kiemBoCuc(P, `${n} kết quả kiểm tra`);

    // Bấm Huỷ
    P.goi.length = 0;
    const hoi = await bamHoi(P, nut('nap'), false);
    same(`${n} lời hỏi trước khi nạp (lần đầu)`, hoi, choHoiNap(x));
    same(`${n} bấm Huỷ: không gửi gì, nói rõ là chưa nạp`, [await tin(P, 'ghi'), P.goi], ['tin: Chưa nạp gì — bạn đã bấm Huỷ.', []]);

    // Nạp thật
    const c = await giu(P, `${LS}commit`);
    await bamHoi(P, nut('nap'), true);
    const than2 = (await c.den).request().postDataBuffer().toString('latin1');
    const luc2 = await dieuKhien(P);
    same(`${n} đang nạp: có tiến độ cạnh nút, mọi nút tắt`,
        [squash(await P.textContent('#nl-tin-ghi .nl-cho')), luc2.mo, luc2.nhanBamDuoc],
        ['Đang nạp vào hệ thống — đừng đóng trang cho tới khi có kết quả…', [], false]);
    same(`${n} lượt nạp gửi file, mã SHA-256 và state của lần kiểm tra, không gì khác (không chọn mốc, không refresh)`,
        [[...than2.matchAll(/Content-Disposition: form-data; name="(\w+)"/g)].map((m) => m[1]),
            /name="sha256"\r\n\r\n(\w+)\r\n/.exec(than2)?.[1], /name="state"\r\n\r\n(\w+)\r\n/.exec(than2)?.[1]],
        [['file', 'sha256', 'state'], sha('ls.html'), x.state]);
    await c.nha();
    const loi = await tin(P, 'nap');
    const t = await soMan(P, `${n} nạp xong`);
    same(`${n} nạp xong: nói rõ đã nạp gì, file đã bỏ khỏi khung chọn`,
        [loi, (await docMan(P)).tep, (await docMan(P)).xem, (await dieuKhien(P)).tat],
        [choNapXong(napXongTu(t)), 'Chưa chọn file (.html hoặc .json, tối đa 24 MB)', null, ['kiem-tra']]);
    soDocLap(`${n} nạp xong`, t, X);
    same(`${n} mã file trong máy chủ = SHA-256 của file; lần nạp đầu tự bật cho các báo cáo, không còn nút nhắc bật`,
        [t.info.sha, t.in_reports, t.cutover, t.cutover_by, await P.$(nut('toi-dung'))], [sha('ls.html').slice(0, 16), true, '2026-04',
            'auto', null]);
    check(`${n} lời báo nằm trong khung nhìn`,
        await P.evaluate(() => { const r = document.querySelector('#nl-tin-nap .nl-bao').getBoundingClientRect(); return r.top > 60
            && r.bottom < innerHeight; }));
    await soChuaKhop(P, `${n} nạp xong`, t);
    await kiemBoCuc(P, `${n} nạp xong`);
    same(`${n} nạp xong, không bấm gì thêm: Tổng quan của người xem có số cũ ở các dòng cùng kỳ, năm ngoái`,
        (await tongQuanNguoiXem(`${n} nạp xong`))[0].slice(0, 2), choTongQuan());
    await nhay(P, '#nl-tin-nap a');
    await P.waitForSelector('#ls-body');
    check(`${n} "Xem màn Lịch sử bán hàng" mở đúng màn, màn đó đã có số`, /^#\/lich-su/.test(await P.evaluate(() => location.hash))
        && !!(await P.waitForSelector('#ls-body canvas')));
    await doiHash(P, '#/nap-lich-su');
    await choMan(P, DU);
    same(`${n} quay lại: lời báo cũ không còn`, await P.$('#nl-body .nl-bao'), null);
    await bamHoi(P, nut('dung'), true);
    same(`${n} tắt số cũ trong báo cáo`, [await tin(P, 'dung'), (await docMan(P)).dung], [DA_TAT, choDung(false)]);
}

/** Khung "Dùng trong báo cáo" nằm trọn trong khung nhìn? và điều khiển đang giữ con trỏ bàn phím. */
const dungO = (P) => P.evaluate(() => {
    const r = document.querySelector('#nl-dung').getBoundingClientRect();
    return [r.top >= 50 && r.bottom <= innerHeight, document.activeElement?.dataset.lenh ?? null];
});
const KHONG_SO_CU = [['Cùng kỳ 0', 'Cả năm ngoái 0', 'Tăng trưởng —'], ''];   // hệ thống mới chưa có hoá đơn nào trước 05/2026
/** Hai dòng đầu của thẻ đó khi các báo cáo dùng số cũ, mốc 04/2026. Hôm nay của máy chủ thử 27/10/2026: cùng kỳ = 05/2025 –
 *  27/10/2025, cả năm ngoái = 05/2025 – 04/2026. */
function choTongQuan() {
    const ds = giaiMa(RAW), ban = (a, b) => cong(ds.filter((r) => r.thang >= a && r.thang <= b), 'sales');
    return [`Cùng kỳ ≈ ${tien(ban('2025-05', '2025-09') + ban('2025-10', '2025-10') * 27 / 31)}`,
        `Cả năm ngoái ${tien(ban('2025-05', '2026-04'))}`];
}
/** Tổng quan của NGƯỜI XEM, mở trang mới trên máy chủ kia (chỉ đọc được cái đã commit): các dòng của thẻ Doanh số bán ra, câu ghi nguồn. */
async function tongQuanNguoiXem(nhan) {
    const P = await mo(viewer, { hash: '#/tong-quan', truoc: (p) => p.route(/^https:\/\/cdn\.jsdelivr\.net\//, (r) => r.fulfill({
        contentType: 'text/javascript', body: 'window.Chart = class { destroy() {} static register() {} }; '
            + 'Chart.defaults = { font: {}, plugins: {}, set() {} };' })) });
    await P.waitForSelector('#tq-summary .bc-stat');
    const kq = await P.evaluate(() => {
        const g = (e) => e.textContent.replace(/\s+/g, ' ').trim(), the = document.querySelector('#tq-summary .bc-stat');
        return [[...the.querySelectorAll('.bc-stat-row')].map((r) => [...r.children].map(g).join(' ')), g(document.querySelector('#tq-so-cu'))];
    });
    await dong(P, `${nhan}, Tổng quan của người xem`);
    return kq;
}

/** Khối "Dùng trong báo cáo": bật, tắt thật; Tổng quan của người xem đổi theo. Trước và sau kịch bản: đang tắt, mốc 04/2026. */
async function kbDung(P, n) {
    const o = nut('dung'), t0 = await soMan(P, `${n} đang tắt`);
    const ds = giaiMa(RAW), ban = (a, b) => cong(ds.filter((r) => r.thang >= a && r.thang <= b), 'sales');
    same(`${n} đang tắt: Tổng quan của người xem chưa có số cũ nào`, await tongQuanNguoiXem(`${n} đang tắt`), KHONG_SO_CU);

    // Huỷ; máy chủ từ chối thật vì đang bận
    P.goi.length = 0;
    same(`${n} lời hỏi trước khi bật`, await bamHoi(P, o, false), choHoiDung(true, '04/2026'));
    same(`${n} bấm Huỷ: không gửi, vẫn tắt`, [await tin(P, 'dung'), P.goi, await trangThai(P)],
        ['tin: Chưa đổi gì — vẫn đang tắt.', [], t0]);
    const nha = await giuKhoa();
    await bamHoi(P, o, true);
    same(`${n} bật lúc máy chủ đang bận: hiện lời máy chủ cạnh nút, vẫn tắt, nút mở lại`, [await tin(P, 'dung'), (await docMan(P)).dung],
        [`loi: ${BAN}`, choDung(false)]);
    nuot(P, `${n} máy chủ đang bận`, /\b417\b/);
    await nha();
    same(`${n} bị từ chối thì không đổi gì`, await trangThai(P), t0);

    // Bấm đúp nút bật: một hộp hỏi, một lượt gửi (hộp thứ hai, nếu có, cũng được đồng ý → sẽ thấy hai lượt)
    const g = await giu(P, `${LS}set_in_reports`);
    P.goi.length = P.hop.length = 0;
    P.dap.push(true, true);
    await P.dblclick(o);
    await g.den;
    same(`${n} bấm đúp nút bật: hỏi một lần, gửi một lượt; đang chạy thì có tiến độ, mọi nút tắt`,
        [P.hop.length, P.goi, squash(await P.textContent('#nl-tin-dung .nl-cho')), (await dieuKhien(P)).mo],
        [1, [['set_in_reports', { on: '1' }]], 'Đang bật…', []]);
    P.dap.length = 0;
    await g.nha();
    same(`${n} bật xong: nói rõ màn nào đã có số cũ, đọc lại trạng thái, con trỏ bàn phím về lại nút`,
        [await tin(P, 'dung'), P.goi.map(([m]) => m), (await dungO(P))[1]], [DA_BAT, ['set_in_reports', 'get_status'], 'dung']);
    same(`${n} bật chỉ đổi đúng ô ls_in_reports`, await soMan(P, `${n} đang bật`), { ...t0, in_reports: true });
    await kiemBoCuc(P, `${n} đang bật`);
    let [dongThe, ghi] = await tongQuanNguoiXem(`${n} đang bật`);
    same(`${n} đang bật: Tổng quan của người xem có số cũ, kỳ dừng giữa tháng 10 là số ước tính, tăng trưởng đến hết tháng 9`,
        [...dongThe.slice(0, 2), dongThe[2].slice(0, 20)], [...choTongQuan(), 'Tăng trưởng (hết T9)']);
    check(`${n} đang bật: Tổng quan của người xem nói rõ tháng nào ước tính, số nào của hệ thống cũ`,
        /tháng 10\/2025 được tính 27\/31 số cả tháng/.test(ghi) && /Cùng kỳ.*số hệ thống cũ/.test(ghi), ghi);

    // Đang bật: lời hỏi và lời báo của các việc khác nêu cả các báo cáo
    const manDung = MAN_CA_BAO_CAO;
    await P.selectOption('#nl-moc-chon', '2026-03');
    same(`${n} đang bật, đổi mốc: lời hỏi nói các báo cáo cũng tính lại`, (await bamHoi(P, nut('luu-moc'), true)).split('\n')[2],
        `• ${manDung} tính lại: đến hết 03/2026 lấy số hệ thống cũ, từ 04/2026 lấy số hệ thống mới.`);
    same(`${n} đang bật, đổi mốc xong`, await tin(P, 'moc'), `ok: Đã lưu: dùng số cũ đến hết 03/2026. ${manDung} đã tính theo mốc này.`);
    [dongThe, ghi] = await tongQuanNguoiXem(`${n} đang bật, mốc 03/2026`);
    same(`${n} đang bật: Tổng quan của người xem theo mốc mới, nói rõ tháng thiếu`,
        [dongThe[1], /Thiếu số tháng 04\/2026/.test(ghi)], [`Cả năm ngoái ${tien(ban('2025-05', '2026-03'))}`, true]);
    await P.selectOption('#nl-moc-chon', '2026-04');
    await bamHoi(P, nut('luu-moc'), true);
    await tin(P, 'moc');
    const x = await kiemTra(P, 'ls.html');
    same(`${n} đang bật, nạp lại: lời hỏi nói các báo cáo đổi theo file ngay`, await bamHoi(P, nut('nap'), true), choHoiNap(x, true));
    const xong = await tin(P, 'nap'), t = await soMan(P, `${n} đang bật, nạp lại xong`);
    same(`${n} đang bật, nạp lại xong: vẫn bật, không có nút nhắc bật`, [xong, t.in_reports, await P.$(nut('toi-dung'))],
        [choNapXong(napXongTu(t)), true, null]);

    // Tắt: Huỷ; mất phản hồi khi máy chủ đã tắt xong; máy chủ hỏng lúc bật
    P.goi.length = 0;
    same(`${n} lời hỏi trước khi tắt`, await bamHoi(P, o, false), choHoiDung(false));
    same(`${n} bấm Huỷ: không gửi, vẫn bật`, [await tin(P, 'dung'), P.goi, (await trangThai(P)).in_reports],
        ['tin: Chưa đổi gì — vẫn đang bật.', [], true]);
    await P.route(glob(`${LS}set_in_reports`), async (r) => { await post(P, 'set_in_reports', { on: 0 }); await r.abort('connectionreset'); });
    await bamHoi(P, o, true);
    const DOC_LAI = 'Đã đọc lại trạng thái từ máy chủ: màn này đang hiện đúng cái đang có.';
    same(`${n} tắt mà mất phản hồi: màn đọc lại, hiện đúng cái máy chủ đang có (đã tắt)`, [await tin(P, 'dung'), (await docMan(P)).dung],
        [`loi: Mất kết nối tới máy chủ. ${DOC_LAI}`, choDung(false)]);
    await P.unroute(glob(`${LS}set_in_reports`));
    nuot(P, `${n} tắt mà mất phản hồi`, /ERR_CONNECTION_RESET/);
    await P.route(glob(`${LS}set_in_reports`), (r) => r.fulfill(traLoi(500, 'Máy chủ hỏng thử')));
    await bamHoi(P, o, true);
    same(`${n} bật mà máy chủ hỏng: nói rõ, vẫn tắt`, [await tin(P, 'dung'), (await docMan(P)).dung, (await trangThai(P)).in_reports],
        [`loi: Máy chủ hỏng thử. ${DOC_LAI}`, choDung(false), false]);
    await P.unroute(glob(`${LS}set_in_reports`));
    nuot(P, `${n} bật mà máy chủ hỏng`, /\b500\b/);

    // Bật lại rồi tắt thật
    await bamHoi(P, o, true);
    same(`${n} bấm lại là được`, [await tin(P, 'dung'), (await trangThai(P)).in_reports], [DA_BAT, true]);
    P.goi.length = 0;
    await bamHoi(P, o, true);
    same(`${n} tắt xong`, [await tin(P, 'dung'), P.goi], [DA_TAT, [['set_in_reports', { on: '0' }], ['get_status', {}]]]);
    same(`${n} tắt xong: máy chủ đã tắt`, (await soMan(P, `${n} tắt xong`)).in_reports, false);
    same(`${n} tắt xong: Tổng quan của người xem thôi có số cũ`, await tongQuanNguoiXem(`${n} tắt xong`), KHONG_SO_CU);
}

async function kbMoc(P, n) {
    const doi = async (moi) => { await P.selectOption('#nl-moc-chon', moi); };
    const luu = nut('luu-moc');
    let t = await trangThai(P);
    // Cùng tháng, đang là gợi ý → giữ cố định
    let hoi = await bamHoi(P, luu, true);
    same(`${n} Lưu đúng tháng đang gợi ý: hỏi "giữ cố định", số không đổi`, hoi,
        ['Giữ cố định mốc dùng số cũ: đến hết 04/2026?', '', '• Số trên các màn không đổi.',
        '• Mốc thành “quản trị chọn”: lần nạp sau vẫn giữ, nếu file mới có số tháng 04/2026.', '',
        'Số đã nạp không bị sửa; đổi lại mốc lúc nào cũng được.'].join('\n'));
    same(`${n} giữ cố định xong`, await tin(P, 'moc'), 'ok: Đã giữ cố định mốc hết 04/2026 cho các lần nạp sau.');
    t = await soMan(P, `${n} mốc 04/2026 do quản trị chọn`);
    same(`${n} dòng mốc nói "quản trị chọn"`, [t.cutover_by, /quản trị chọn/.test((await docMan(P)).moc.dang)], ['admin', true]);
    P.goi.length = 0;
    await nhay(P, luu);
    same(`${n} Lưu lại lần nữa: không có gì để lưu, không gửi`, [await tin(P, 'moc'), P.goi],
        ['tin: Mốc đang dùng đã là hết 04/2026, do quản trị chọn — không có gì để lưu.', []]);

    // Lùi một tháng: Huỷ rồi đồng ý
    await doi('2026-03');
    same(`${n} chọn tháng khác: nhắc chưa lưu, lời báo cũ mất, chưa gửi gì`,
        [(await docMan(P)).moc.chuaLuu, await P.$('#nl-body .nl-bao'), P.goi], ['Đang chọn hết 03/2026 — chưa lưu.', null, []]);
    const choHoi = ['Đổi mốc dùng số cũ: từ hết 04/2026 sang hết 03/2026?', '',
        '• Màn Lịch sử bán hàng tính lại: đến hết 03/2026 lấy số hệ thống cũ, từ 04/2026 lấy số hệ thống mới.',
        '• TRỐNG tháng 04/2026: không dùng số cũ, mà hệ thống mới bán đều từ 05/2026.',
        '• Mốc thành “quản trị chọn”: lần nạp sau vẫn giữ, nếu file mới có số tháng 03/2026.', '',
        'Số đã nạp không bị sửa; đổi lại mốc lúc nào cũng được.'].join('\n');
    hoi = await bamHoi(P, luu, false);
    same(`${n} lời hỏi đổi mốc nêu màn tính lại, tháng trống, "quản trị chọn"`, hoi, choHoi);
    same(`${n} bấm Huỷ: không gửi, mốc giữ nguyên`, [await tin(P, 'moc'), P.goi, await trangThai(P)],
        ['tin: Chưa lưu gì — mốc vẫn là hết 04/2026.', [], t]);
    const g = await giu(P, `${LS}set_cutover`);
    await bamHoi(P, luu, true);
    await g.den;
    const khi = await dieuKhien(P);
    same(`${n} đang lưu mốc: có tiến độ, mọi nút tắt`, [squash(await P.textContent('#nl-tin-moc .nl-cho')), khi.mo],
        ['Đang lưu mốc…', []]);
    await g.nha();
    same(`${n} lưu xong, gửi đúng tháng, không kèm refresh`, [await tin(P, 'moc'), P.goi],
        ['ok: Đã lưu: dùng số cũ đến hết 03/2026. Màn Lịch sử bán hàng đã tính theo mốc này.',
            [['set_cutover', { cutover: '2026-03' }], ['get_status', {}]]]);
    check(`${n} lưu xong con trỏ bàn phím về lại nút Lưu`, await P.evaluate(() => document.activeElement?.dataset.lenh === 'luu-moc'));
    t = await soMan(P, `${n} mốc 03/2026`);
    soDocLap(`${n} mốc 03/2026`, t, tuTinh(RAW, KHOP, '2026-03'));
    check(`${n} mốc 03/2026: màn nói rõ tháng 04/2026 đang trống`,
        /^Tháng 04\/2026 đang trống/.test((await docMan(P)).moc.thieu || ''), J((await docMan(P)).moc));

    // Tới tháng hệ thống mới đã có bán: cộng hai lần
    await doi('2026-06');
    hoi = await bamHoi(P, luu, true);
    same(`${n} mốc 06/2026: lời hỏi nêu tháng chắc chắn và tháng có thể bị cộng hai lần, không nêu tháng trống`,
        hoi.split('\n').filter((x) => /HAI LẦN|TRỐNG/.test(x)), ['• CỘNG HAI LẦN tháng 05/2026: cả hai hệ thống đều có số.',
            '• Có thể CỘNG HAI LẦN cả tháng 06/2026: hệ thống mới bán đều từ 05/2026.']);
    await tin(P, 'moc');
    t = await soMan(P, `${n} mốc 06/2026 (trùng hai tháng)`);
    check(`${n} cảnh báo cộng hai lần nêu từng tháng và cách sửa`, t.overlap.length === 2
        && /^2 tháng đang bị cộng hai lần .*Chuyển mốc về hết 04\/2026 thì hết trùng\.$/.test((await docMan(P)).tt.trung || ''),
            (await docMan(P)).tt.trung);
    await kiemBoCuc(P, `${n} cảnh báo cộng hai lần`);
    await doi('2026-04');
    await bamHoi(P, luu, true);
    await tin(P, 'moc');
    await soMan(P, `${n} trả mốc về 04/2026`);
}

async function kbLoai(P, n) {
    const loaiMH13 = async () => (await (await P.request.post(`${admin}/api/method/bc.api.ls.get_matrix`,
        { form: { dim: 'hang' } })).json()).message.rows.find((r) => r.item_code === 'MH13')?.kind;
    const i = (await trangThai(P)).kinds.findIndex((k) => k.old_group === 'Hộp'), o = `#nl-nhom-hang select[data-i="${i}"]`;
    same(`${n} trước khi đổi: nhóm “Hộp” theo mặc định, MH13 là hàng khác`, [(await docMan(P)).nhomHang.rows[i][2], await loaiMH13()],
        ['Mặc định (Khác)', 'other']);
    P.goi.length = 0;
    await P.selectOption(o, 'tet');
    same(`${n} đổi loại: lưu ngay, gửi đúng nhóm`, [await tin(P, 'nhom'), P.goi],
        ['ok: Đã lưu: nhóm “Hộp” là Hàng Tết.', [['set_kind', { old_group: 'Hộp', kind: 'tet' }], ['get_status', {}]]]);
    const t = await soMan(P, `${n} sau khi đổi loại`);
    same(`${n} bảng nhóm hàng đổi theo, và màn Lịch sử xếp MH13 vào hàng Tết`,
        [t.kinds[i].overridden, (await docMan(P)).nhomHang.rows[i][2], await loaiMH13()], [true, 'Hàng Tết', 'tet']);
    P.goi.length = 0;
    await P.selectOption('#nl-moc-chon', '2025-12');   // chọn mốc mà chưa lưu, rồi bấm việc khác
    await P.selectOption(o, '');
    same(`${n} "Mặc định (…)" trả nhóm về mặc định`, [await tin(P, 'nhom'), P.goi[0]],
        ['ok: Đã lưu: nhóm “Hộp” là Khác (mặc định).', ['set_kind', { old_group: 'Hộp', kind: '' }]]);
    const m = (await docMan(P)).moc;
    same(`${n} việc khác không làm mất tháng đang chọn mà chưa lưu: ô chọn, lời nhắc và lời hỏi vẫn nói cùng một tháng`,
        [m.chon, m.chuaLuu, (await bamHoi(P, nut('luu-moc'), false)).split('\n')[0]],
        ['2025-12', 'Đang chọn hết 12/2025 — chưa lưu.', 'Đổi mốc dùng số cũ: từ hết 04/2026 sang hết 12/2025?']);
    await P.selectOption('#nl-moc-chon', '2026-04');
    same(`${n} đã về mặc định`, [(await soMan(P, `${n} sau khi về mặc định`)).kinds[i].overridden, await loaiMH13()],
        [false, 'other']);
}

/** Liên kết sửa tay, "Khớp lại", dòng mở form, máy chủ đang bận. Xong: hai dòng sửa tay (khách “Siêu thị thử Tam”, mã MH13). */
async function kbKhop(P, n) {
    gieo('noi-tay', 'khach', 'Siêu thị thử Tam', 'Siêu thị thử Tấm');
    gieo('noi-tay', 'hang', 'MH13', 'MH99');
    gieo('noi-tay', 'khach', 'Siêu thị thử 01', '', 'tu-dong');   // mất liên kết tự động: "Khớp lại" phải tìm lại được
    same(`${n} ↻ gửi refresh=1 cho get_status, và chỉ cho nó`, await lamMoi(P), [['get_status', { refresh: '1' }]]);
    let t = await soMan(P, `${n} sau khi sửa tay trên form`);
    same(`${n} đếm được hai dòng sửa tay`,
        [t.match.customers.manual, t.match.items.manual, t.match.customers.linked, t.match.items.linked], [1, 1, 19, 11]);
    same(`${n} cạnh nút Khớp lại: nói rõ liên kết đang có được giữ`,
        await P.$eval('#nl-body .nl-hang:has([data-lenh="khop-lai"]) .nl-canh-nut',
            (e) => e.textContent.replace(/\s+/g, ' ').trim()),
        'Tìm theo tên khách, mã và tên hàng — bấm sau khi tạo thêm khách, mã hàng trên hệ thống mới. '
            + 'Liên kết đang có được giữ, kể cả khi khách, mã hàng đã đổi tên.');
    P.goi.length = 0;
    await nhay(P, nut('khop-lai'));
    same(`${n} Khớp lại: nói rõ đổi gì, giữ gì`, [await tin(P, 'khop'), P.goi],
        ['ok: Đã khớp lại: 20 / 30 khách, 11 / 16 mã hàng. Vừa thay đổi 1 khách. Giữ nguyên 2 dòng sửa tay.',
            [['rematch', {}], ['get_status', {}]]]);
    t = await soMan(P, `${n} sau Khớp lại`);
    const tay = { khach: { ...KHOP.khach, 'Siêu thị thử Tam': 'Siêu thị thử Tấm' }, hang: { ...KHOP.hang, MH13: 'MH99' } };
    soDocLap(`${n} sau Khớp lại (hai dòng sửa tay còn nguyên)`, t, tuTinh(RAW, tay, '2026-04'));
    same(`${n} hai dòng sửa tay vẫn là sửa tay`, [t.match.customers.manual, t.match.items.manual], [1, 1]);
    await soChuaKhop(P, `${n} sau Khớp lại`, t);
    await nhay(P, nut('khop-lai'));
    same(`${n} Khớp lại lần nữa: không có gì đổi`, await tin(P, 'khop'),
        'ok: Đã khớp lại: 20 / 30 khách, 11 / 16 mã hàng. Không có gì thay đổi. Giữ nguyên 2 dòng sửa tay.');

    // Dòng chưa khớp mở form ở tab mới: bấm cả dòng, và bấm đúng vào tên (chỉ một tab)
    const ctx = P.context(), mongDoi = [t.match.unlinked_customers[1], t.match.unlinked_items[0]], tab = [];
    ctx.on('page', (p) => tab.push(p));
    for (const sel of ['#nl-khop-khach tbody tr:nth-child(2) td:nth-child(2)',
        '#nl-khop-hang tbody tr:nth-child(1) a']) { const cho = ctx.waitForEvent('page'); await P.click(sel); await cho; }
    await P.waitForTimeout(150);
    await Promise.all(tab.map((p) => p.waitForLoadState().catch(() => {})));
    same(`${n} bấm một dòng chưa khớp: form của nó mở ở đúng một tab mới, màn này đứng yên`,
        [tab.map((p) => new URL(p.url()).pathname), await P.evaluate(() => location.hash)],
        [[`/app/bc-sales-history-customer/${mongDoi[0].name}`, `/app/bc-sales-history-item/${mongDoi[1].name}`], '#/nap-lich-su']);
    await Promise.all(tab.map((p) => p.close()));

    // Một lượt khác đang giữ khoá: máy chủ từ chối thật
    const nha = await giuKhoa();
    await nhay(P, nut('khop-lai'));
    const khi = await dieuKhien(P);
    same(`${n} máy chủ đang bận: trong lúc chờ mọi nút tắt`, khi.mo, []);
    same(`${n} máy chủ đang bận: hiện nguyên lời máy chủ cạnh nút, nút mở lại`, [await tin(P, 'khop'), (await dieuKhien(P)).tat],
        [`loi: ${BAN}`, ['kiem-tra']]);
    nuot(P, `${n} máy chủ đang bận`, /\b417\b/);
    await kiemBoCuc(P, `${n} lời từ chối`);
    await nha();
    same(`${n} bị từ chối thì không đổi gì`, await trangThai(P), t);
    await nhay(P, nut('khop-lai'));
    same(`${n} hết bận: bấm lại là được`, (await tin(P, 'khop')).slice(0, 20), 'ok: Đã khớp lại: 20 ');
}

/** Nạp file không còn nhóm hàng "Hộp" (đang đổi loại) và mã MH13 (đang sửa tay); rồi nạp lại file đầy đủ. */
async function kbNapLai(P, n) {
    const i = (await trangThai(P)).kinds.findIndex((k) => k.old_group === 'Hộp');
    const boKq = async (viec) => {
        const m = await docMan(P);
        same(`${n} ${viec} sau khi kiểm tra file: kết quả cũ bị bỏ, nhắc kiểm tra lại, file vẫn giữ`,
            [m.xem, m.kiemLai, m.tep.split(' ')[0], await P.$(nut('nap')), (await dieuKhien(P)).tat],
            [null, KIEM_LAI, 'ls_bo_hop.html', null, []]);
    };
    await kiemTra(P, 'ls_bo_hop.html');
    await P.selectOption(`#nl-nhom-hang select[data-i="${i}"]`, 'tet');
    await tin(P, 'nhom');
    await boKq('đổi loại hàng');
    const y3 = await kiemTra(P, 'ls_bo_hop.html');
    await P.selectOption('#nl-moc-chon', '2026-03');
    await bamHoi(P, nut('luu-moc'), true);
    await tin(P, 'moc');
    await boKq('đổi mốc');
    const y4 = await kiemTra(P, 'ls_bo_hop.html');
    same(`${n} kiểm tra lại: kết quả nói theo mốc vừa đổi`,
        [y3.cutover.value, y4.cutover.value, (await docMan(P)).xem.neu[1][1].slice(0, 29), (await docMan(P)).kiemLai],
        ['2026-04', '2026-03', 'đến hết 03/2026 quản trị chọn', null]);
    await P.selectOption('#nl-moc-chon', '2026-04');
    await bamHoi(P, nut('luu-moc'), true);
    await tin(P, 'moc');
    await kiemTra(P, 'ls_bo_hop.html');
    await nhay(P, nut('khop-lai'));
    await tin(P, 'khop');
    await boKq('Khớp lại');
    await kiemTra(P, 'ls_bo_hop.html');
    await lamMoi(P);
    await boKq('↻');
    const x = await kiemTra(P, 'ls_bo_hop.html');
    same(`${n} kết quả kiểm tra file thiếu nhóm “Hộp” = preview()`, (await docMan(P)).xem, choXem(x));
    same(`${n} preview() báo đúng cái mất (viết tay)`, [x.manual, x.cutover.why, x.cutover.by, x.file.rows, x.same_file],
        [{ customers: { kept: 1, lost: 0 }, items: { kept: 0, lost: 1 }, kinds: { kept: [], lost: ['Hộp'] } }, 'giu', 'admin',
            2817, false]);
    const truoc = await trangThai(P);
    const nha = await giuKhoa();
    const hoi = await bamHoi(P, nut('nap'), true);
    same(`${n} lời hỏi nêu tên nhóm bị bỏ, liên kết mất, cái bị thay, mốc được giữ và vì sao`, hoi, choHoiNap(x));
    check(`${n} lời hỏi (viết tay)`,
        ['THAY TOÀN BỘ số cũ đang có: 3.249 dòng, 30 khách, 16 mã hàng, 01/2023 – 06/2026.',
            '• Mốc dùng số cũ: đến hết 04/2026 (quản trị chọn). Giữ mốc quản trị đã chọn',
        '• Liên kết sửa tay: giữ 1 khách; MẤT 1 mã hàng.',
        '• Loại hàng đổi tay BỊ BỎ: “Hộp” (file này không còn nhóm đó).'].every((y) => hoi.includes(y)), hoi);
    same(`${n} nạp lúc máy chủ đang bận: hiện lời máy chủ cạnh nút nạp, kết quả kiểm tra còn đó để bấm lại`,
        [await tin(P, 'ghi'), !!(await docMan(P)).xem, (await dieuKhien(P)).tat], [`loi: ${BAN}`, true, []]);
    nuot(P, `${n} máy chủ đang bận`, /\b417\b/);
    await nha();
    same(`${n} bị từ chối thì số cũ còn nguyên`, await trangThai(P), truoc);
    await bamHoi(P, nut('nap'), true);
    await tin(P, 'nap');
    let t = await soMan(P, `${n} nạp file thiếu nhóm “Hộp”`);
    same(`${n} bảng loại hàng không còn nhóm “Hộp”, mốc quản trị chọn được giữ, một dòng sửa tay còn`,
        [t.kinds.map((k) => k.old_group).includes('Hộp'), t.kinds.some((k) => k.overridden),
        t.cutover, t.cutover_by, t.match.customers.manual, t.match.items.manual, t.info.rows],
        [false, false, '2026-04', 'admin', 1, 0, 2817]);
    P.goi.length = 0;
    await nhay(P, nut('toi-dung'));
    same(`${n} quản trị đã tắt, nạp lại: vẫn tắt; "Tới khung Dùng trong báo cáo" cuộn tới đúng khung, con trỏ bàn phím ở nút bật, `
        + 'chưa bật gì', [t.in_reports, ...await dungO(P), P.goi], [false, true, 'dung', []]);

    // Nạp lại file đầy đủ, dạng .json có BOM + dòng trống ở đầu rồi dạng .html viết "const  RAW =": nhóm "Hộp" trở lại với loại
    // mặc định
    fs.writeFileSync(tep('ls_bom.json'), '\ufeff\r\n ' + fs.readFileSync(tep('ls.json'), 'utf8'));
    fs.writeFileSync(tep('ls_cach.html'), fs.readFileSync(tep('ls.html'), 'utf8').replace('const RAW=', 'const  RAW ='));
    for (const ten of ['ls_bom.json', 'ls_cach.html']) {
        const y = await kiemTra(P, ten);
        same(`${n} ${ten}: đọc được, số = số tự cộng`, [(await docMan(P)).xem, y.file, y.totals.net], [choXem(y), X.file, X.tong.net]);
    }
    await bamHoi(P, nut('nap'), true);
    await tin(P, 'nap');
    t = await soMan(P, `${n} nạp lại file đầy đủ`);
    same(`${n} nhóm “Hộp” trở lại với loại mặc định, không nhớ lần đổi trước`,
        t.kinds.filter((k) => k.old_group === 'Hộp').map((k) => [k.kind, k.overridden]), [['other', false]]);
    same(`${n} mã file mới`, t.info.sha, sha('ls_cach.html').slice(0, 16));
}

/** Người khác đổi mốc, loại hàng … trước lúc kiểm tra file (màn chưa biết), rồi giữa lúc kiểm tra và lúc nạp. */
async function kbNguoiKhacDoi(P, n) {
    const DA_DOI = 'Số cũ, mốc hoặc liên kết đã thay đổi sau lần kiểm tra — bấm "Kiểm tra file" lại rồi hãy nạp. Chưa nạp gì.';
    const cacLuot = () => P.goi.map(([m]) => m);
    await post(P, 'set_cutover', { cutover: '2026-03' });
    await chonFile(P, 'ls.html');
    P.goi.length = 0;
    await nhay(P, nut('kiem-tra'));
    const loi = await tin(P, 'nap'), x = (await guiTep(P, 'preview', 'ls.html')).j.message;
    same(`${n} người khác vừa đổi mốc, màn chưa biết: kiểm tra file xong thì đọc lại trạng thái`,
        [loi, cacLuot(), (await docMan(P)).xem, x.cutover.value], [DOC_DUOC, ['preview', 'get_status'], choXem(x), '2026-03']);
    await soMan(P, `${n} người khác vừa đổi mốc: các khối phía trên nói cùng một mốc với kết quả kiểm tra`);
    P.goi.length = 0;
    await nhay(P, nut('kiem-tra'));
    await tin(P, 'nap');
    same(`${n} kiểm tra lại mà không ai đổi gì: không phải đọc lại trạng thái`, cacLuot(), ['preview']);

    await post(P, 'set_kind', { old_group: 'Hộp', kind: 'tet' });
    const truoc = await trangThai(P);
    P.goi.length = 0;
    await bamHoi(P, nut('nap'), true);
    const m = await tin(P, 'nap').then(() => docMan(P)), dk = await dieuKhien(P);
    same(`${n} người khác đổi loại hàng sau lần kiểm tra: máy chủ từ chối, màn bỏ kết quả kiểm tra, báo ở khung Nạp file`,
        [await tin(P, 'nap'), cacLuot(), m.xem, m.kiemLai, m.tep.split(' ')[0], dk.tat, dk.chinh],
        [`loi: ${DA_DOI}`, ['commit', 'get_status'], null, KIEM_LAI, 'ls.html', [], ['kiem-tra']]);
    nuot(P, `${n} trạng thái đã đổi`, /\b417\b/);
    same(`${n} trạng thái đã đổi: không nạp gì, các khối hiện đúng cái người khác vừa đổi`,
        await soMan(P, `${n} sau khi bị từ chối vì trạng thái đã đổi`), truoc);
    await kiemBoCuc(P, `${n} trạng thái đã đổi`);
    check(`${n} trạng thái đã đổi: lời báo nằm trong khung nhìn`, await P.$eval('#nl-tin-nap .nl-bao',
        (e) => { const r = e.getBoundingClientRect(); return r.top > 60 && r.bottom < innerHeight; }));

    // Không đọc lại được trạng thái sau khi bị từ chối: giữ kết quả kiểm tra (máy chủ vẫn sẽ từ chối), đầu màn nhắc số có thể cũ
    await kiemTra(P, 'ls.html');
    await post(P, 'set_kind', { old_group: 'Hộp', kind: '' });
    await P.route(glob(`${LS}get_status`), (r) => r.abort('connectionreset'));
    await bamHoi(P, nut('nap'), true);
    same(`${n} bị từ chối rồi mất mạng: vẫn hiện lời máy chủ, đầu màn nhắc chưa đọc lại được`,
        [await tin(P, 'ghi'), (await cacKhoi(P))[0], !!(await docMan(P)).xem], [`loi: ${DA_DOI}`, 'nl-cu', true]);
    await P.unroute(glob(`${LS}get_status`));
    P.loi = P.loi.filter((y) => !/\b417\b/.test(y));
    nuot(P, `${n} bị từ chối rồi mất mạng`, /ERR_CONNECTION_RESET/);
    await nhay(P, nut('doc-lai'));
    await choMan(P, DU);
    same(`${n} có mạng, "Đọc lại": bỏ kết quả kiểm tra cũ`, [(await docMan(P)).xem, (await docMan(P)).kiemLai], [null, KIEM_LAI]);

    await post(P, 'set_cutover', { cutover: '2026-04' });
    await kiemTra(P, 'ls.html');
    await bamHoi(P, nut('nap'), true);
    const xong = await tin(P, 'nap'), t = await soMan(P, `${n} kiểm tra lại rồi nạp`);
    same(`${n} kiểm tra lại rồi nạp thì được`, [xong, t.info.sha, t.cutover],
        [choNapXong(napXongTu(t)), sha('ls.html').slice(0, 16), '2026-04']);
}

/** Đứt mạng, quá giờ, máy chủ lỗi trong lúc nạp. Đồng hồ của trang tua nhanh nên không phải chờ thật. */
async function kbMang(n) {
    const P = await mo(admin, { dongHo: true });
    await choMan(P, DU);
    const cdp = await P.context().newCDPSession(P);
    let catSau = false;   // true: để máy chủ làm xong rồi mới cắt phản hồi
    cdp.on('Fetch.requestPaused',
        (e) => cdp.send(catSau ? 'Fetch.failRequest' : 'Fetch.continueRequest',
            { requestId: e.requestId, ...(catSau ? { errorReason: 'ConnectionReset' } : {}) }).catch(() => {}));
    await cdp.send('Fetch.enable',
        { patterns: ['commit', 'set_cutover'].map((m) => ({ urlPattern: `*${LS}${m}*`, requestStage: 'Response' })) });
    const dut = async (method) => { await P.route(glob(LS + method),
        (r) => r.abort('connectionreset')); return () => P.unroute(glob(LS + method)); };
    const MANG = /ERR_CONNECTION_RESET/;
    const hoiLai = () => P.goi.filter(([m]) => m === 'get_status').length;

    // SAU khi máy chủ ghi xong
    await kiemTra(P, 'ls.html');
    catSau = true;
    P.goi.length = 0;
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    catSau = false;
    let t = await soMan(P, `${n} đứt SAU khi ghi xong`);
    same(`${n} đứt SAU khi ghi xong: nói "Đã nạp xong", mã file khớp, hỏi lại một lần là đủ`,
        [await tin(P, 'nap'), t.info.sha, hoiLai()], [choNapXong(napXongTu(t), NGAT), sha('ls.html').slice(0, 16), 1]);
    nuot(P, `${n} đứt sau`, MANG);

    // TRƯỚC khi máy chủ nhận
    const x = await kiemTra(P, 'ls_bo_hop.html');
    const truoc = await trangThai(P);
    let noi = await dut('commit');
    P.goi.length = 0;
    await bamHoi(P, nut('nap'), true);
    await P.waitForFunction(() => /Đang hỏi lại máy chủ/.test(document.querySelector('#nl-tin-ghi .nl-cho')?.textContent || ''));
    same(`${n} đang hỏi lại: nói rõ đang làm gì, nút vẫn tắt`,
        [squash(await P.textContent('#nl-tin-ghi .nl-cho')), (await dieuKhien(P)).mo],
        ['Mất kết nối tới máy chủ. Đang hỏi lại máy chủ xem đã nạp xong chưa, có thể mất nửa phút…', []]);
    await tuaToi(P, ['nap', 'ghi']);
    same(`${n} đứt TRƯỚC khi gửi: hỏi năm lần rồi nói máy chủ không nạp, số cũ còn nguyên`, [await tin(P, 'ghi'), hoiLai()],
        [CHUA_NAP, 5]);
    same(`${n} đứt TRƯỚC: máy chủ không đổi gì, kết quả kiểm tra còn đó, nút mở lại`,
        [await trangThai(P), (await docMan(P)).xem, (await dieuKhien(P)).tat], [truoc, choXem(x), []]);
    nuot(P, `${n} đứt trước`, MANG);
    await noi();

    // Máy chủ ghi xong MUỘN: lần hỏi đầu chưa thấy, lần sau mới thấy
    let lan = 0;
    noi = await dut('commit');
    await P.route(glob(`${LS}get_status`),
        async (r) => { if (++lan === 2) await guiTep(P, 'commit', 'ls_bo_hop.html',
            { sha256: sha('ls_bo_hop.html') }); await r.continue(); });
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    t = await trangThai(P);
    same(`${n} máy chủ ghi xong muộn: vẫn nhận ra là đã nạp`, [await tin(P, 'nap'), lan, t.info.sha],
        [choNapXong(napXongTu(t), NGAT), 2, sha('ls_bo_hop.html').slice(0, 16)]);
    await P.unroute(glob(`${LS}get_status`));
    await noi();
    nuot(P, `${n} ghi muộn`, MANG);

    // Không hỏi lại được: "Chưa rõ" + nút hỏi lại
    await kiemTra(P, 'ls.html');
    catSau = true;
    noi = await dut('get_status');
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    catSau = false;
    const luc3 = await dieuKhien(P);
    same(`${n} không hỏi lại được: nói "Chưa rõ", nút chính là hỏi lại (không phải nạp nữa), đầu màn nhắc số có thể đã cũ`,
        [await tin(P, 'ghi'), (await cacKhoi(P))[0], luc3.tat, luc3.chinh], [CHUA_RO, 'nl-cu', [], ['hoi-lai']]);
    await kiemBoCuc(P, `${n} chưa rõ đã nạp hay chưa`);
    P.goi.length = 0;
    await nhay(P, nut('doc-lai'));
    await P.waitForFunction(() => document.querySelector('#nl-tin-ghi .nl-bao'));   // không tua đồng hồ: còn mất mạng thì trả lời ngay
    same(`${n} "Đọc lại" lúc vẫn mất mạng: trả lời ngay sau một lần hỏi`, [await tin(P, 'ghi'), hoiLai()], [CHUA_RO, 1]);
    await noi();
    nuot(P, `${n} không hỏi lại được`, MANG);
    // Có mạng lại: cả ba đường — "Đọc lại" ở đầu màn, "Hỏi lại máy chủ" cạnh lời báo, ↻ của khung — đều cho luôn kết quả của lượt đó
    const duong = [['"Đọc lại"', () => nhay(P, nut('doc-lai')), 'ls.html'],
        ['"Hỏi lại máy chủ"', () => nhay(P, nut('hoi-lai')), 'ls_bo_hop.html'],
        ['↻', () => nhay(P, '#bc-btn-refresh'), 'ls.html']];
    for (const [ten, bam, file] of duong) {
        if (!(await P.$('#nl-tin-ghi .nl-bao'))) {
            await kiemTra(P, file);
            catSau = true;
            noi = await dut('get_status');
            await bamHoi(P, nut('nap'), true);
            await tuaToi(P, ['ghi']);
            catSau = false;
            await noi();
            nuot(P, `${n} trước khi bấm ${ten}`, MANG);
        }
        await bam();
        await P.waitForSelector('#nl-tin-nap .nl-bao');
        await P.waitForFunction(() => !document.querySelector('#bc-btn-refresh').classList.contains('bc-spin'));
        t = await soMan(P, `${n} có mạng lại, bấm ${ten}`);
        same(`${n} có mạng lại, ${ten} cho luôn kết quả của lượt nạp đang dở`,
            [await tin(P, 'nap'), t.info.sha, (await docMan(P)).tep.startsWith('Chưa chọn file')],
            [choNapXong(napXongTu(t), NGAT), sha(file).slice(0, 16), true]);
    }

    // Mất mạng lúc nạp LẠI ĐÚNG file đang dùng (mã file trong máy chủ khớp sẵn: chỉ giờ nạp mới cho biết lượt này chưa vào), người
    // dùng đang ở màn khác: quay lại (còn mất mạng, rồi có mạng) thì có câu trả lời, kết quả kiểm tra còn đó
    same(`${n} file sắp nạp lại chính là file đang dùng`, (await kiemTra(P, 'ls.html')).same_file, true);
    noi = await dut('commit');
    let noi2 = await dut('get_status');
    await bamHoi(P, nut('nap'), true);
    await doiHash(P, '#/an-mang');
    for (let i = 0; i < 60 && !(await P.$('.bc-toast')); i++) { await P.clock.fastForward(1000); await P.waitForTimeout(15); }
    check(`${n} đang ở màn khác: báo nổi "Chưa rõ đã nạp hay chưa"`, /Chưa rõ đã nạp hay chưa/.test(await P.textContent('.bc-toast')));
    await doiHash(P, '#/nap-lich-su');
    await P.waitForSelector('#nl-body .bc-empty');
    check(`${n} quay lại lúc vẫn mất mạng: nói không tải được`,
        /Không tải được dữ liệu.*Không kết nối được máy chủ\. Kiểm tra mạng rồi thử lại\./.test(squash(await P.textContent('#nl-body'))),
        squash(await P.textContent('#nl-body')));
    await noi();
    await noi2();
    nuot(P, `${n} mất mạng lúc ở màn khác`, MANG);
    await lamMoi(P);
    same(`${n} có mạng lại, ↻: nói rõ là chưa nạp, kết quả kiểm tra còn đó để nạp lại`,
        [await tin(P, 'ghi'), !!(await docMan(P)).xem, (await dieuKhien(P)).tat], [CHUA_NAP, true, []]);

    // Cũng lượt nạp đó, tự bấm "Hỏi lại máy chủ" khi có mạng lại: máy chủ có thể còn đang ghi nên hỏi đủ năm lần rồi mới nói chưa nạp
    noi = await dut('commit');
    noi2 = await dut('get_status');
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['ghi']);
    const roi = await tin(P, 'ghi');
    await noi();
    await noi2();
    nuot(P, `${n} mất mạng lần nữa`, MANG);
    P.goi.length = 0;
    await nhay(P, nut('hoi-lai'));
    const dangHoi = squash(await P.textContent('#nl-tin-ghi .nl-cho'));
    await tuaToi(P, ['ghi']);
    same(`${n} "Hỏi lại máy chủ" khi lượt đó chưa vào: nói phải chờ bao lâu, hỏi năm lần, rồi nói "Chưa nạp"`,
        [roi, dangHoi, await tin(P, 'ghi'), hoiLai(), (await dieuKhien(P)).tat, (await dieuKhien(P)).chinh],
        [CHUA_RO, 'Đang hỏi lại máy chủ xem đã nạp xong chưa, có thể mất nửa phút…', CHUA_NAP, 5, [], ['nap']]);

    // Bốn lần hỏi đầu chưa thấy, lần cuối lại mất mạng: lượt nạp có thể vừa ghi xong sau lần đọc cuối cùng → không được nói "Chưa nạp"
    noi = await dut('commit');
    let hoi5 = 0;
    await P.route(glob(`${LS}get_status`), (r) => (++hoi5 === 5 ? r.abort('connectionreset') : r.continue()));
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    same(`${n} lần hỏi cuối mất mạng: nói "Chưa rõ", không nói "Chưa nạp"`, [await tin(P, 'ghi'), hoi5], [CHUA_RO, 5]);
    await P.unroute(glob(`${LS}get_status`));
    await noi();
    nuot(P, `${n} lần hỏi cuối mất mạng`, MANG);
    await lamMoi(P);
    same(`${n} … ↻ thì đọc được: nói rõ là chưa nạp`, await tin(P, 'ghi'), CHUA_NAP);

    // Máy chủ không trả lời: quá giờ
    await kiemTra(P, 'ls_bo_hop.html');
    const giua = await trangThai(P);
    const treo = await giu(P, `${LS}commit`, (r) => r.abort().catch(() => {}));
    await bamHoi(P, nut('nap'), true);
    await treo.den;
    await P.clock.fastForward(179000);
    check(`${n} chưa tới 3 phút thì vẫn chờ`, /Đang nạp vào hệ thống/.test(await P.textContent('#nl-tin-ghi .nl-cho')));
    await P.clock.fastForward(2000);
    await tuaToi(P, ['nap', 'ghi']);
    same(`${n} quá giờ: hỏi lại rồi nói máy chủ không nạp, số cũ còn nguyên`, [await tin(P, 'ghi'), await trangThai(P)],
        [khongNap('số cũ còn nguyên', 'Máy chủ trả lời quá lâu.') + THU_LAI, giua]);
    await treo.nha();
    nuot(P, `${n} quá giờ`, /ERR_ABORTED/);

    // Máy chủ báo 500: trước khi ghi, và sau khi đã ghi xong
    await P.route(glob(`${LS}commit`), (r) => r.fulfill(traLoi(500, 'Máy chủ hỏng thử')));
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    same(`${n} máy chủ báo 500, chưa ghi: kèm lời của máy chủ`, [await tin(P, 'ghi'), await trangThai(P)],
        [khongNap('số cũ còn nguyên', 'Máy chủ hỏng thử.') + THU_LAI, giua]);
    await P.unroute(glob(`${LS}commit`));
    await P.route(glob(`${LS}commit`),
        async (r) => { await guiTep(P, 'commit', 'ls_bo_hop.html',
            { sha256: sha('ls_bo_hop.html') }); await r.fulfill({ status: 502, contentType: 'text/html', body: '<h1>502</h1>' }); });
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    t = await trangThai(P);
    same(`${n} cổng báo 502 nhưng máy chủ đã ghi xong: nói "Đã nạp xong"`, [await tin(P, 'nap'), t.info.sha],
        [choNapXong(napXongTu(t), NGAT), sha('ls_bo_hop.html').slice(0, 16)]);
    await P.unroute(glob(`${LS}commit`));
    nuot(P, `${n} 500 / 502`, /\b50[02]\b/);

    // Cổng trả một trang HTML với mã 200 (vd trang đăng nhập của proxy) sau khi máy chủ đã ghi xong: cũng là chưa rõ kết quả → hỏi lại
    await kiemTra(P, 'ls.html');
    await P.route(glob(`${LS}commit`),
        async (r) => { await guiTep(P, 'commit', 'ls.html',
            { sha256: sha('ls.html') }); await r.fulfill({ status: 200, contentType: 'text/html', body: '<h1>Đăng nhập</h1>' }); });
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    t = await trangThai(P);
    same(`${n} trả lời mã 200 nhưng không phải của máy chủ bc: hỏi lại, nói "Đã nạp xong"`, [await tin(P, 'nap'), t.info.sha],
        [choNapXong(napXongTu(t), NGAT), sha('ls.html').slice(0, 16)]);
    await P.unroute(glob(`${LS}commit`));

    // Kiểm tra file bị lỗi mạng / cổng: không có gì phải hỏi lại
    await chonFile(P, 'ls.html');
    for (const [tl, cho, mau] of [
        [(r) => r.abort('connectionreset'), 'Mất kết nối tới máy chủ. Chưa có gì thay đổi — bấm “Kiểm tra file” để thử lại.', MANG],
        [(r) => r.fulfill({ status: 502, contentType: 'text/html', body: '<h1>502</h1>' }),
            'Máy chủ không trả lời trọn vẹn (502). Chưa có gì thay đổi — bấm “Kiểm tra file” để thử lại.', /\b502\b/],
        [(r) => r.fulfill({ status: 413, contentType: 'text/html', body: '<h1>413</h1>' }),
            'Máy chủ không nhận file lớn như vậy (413) — chưa gửi được gì.', /\b413\b/],
        [(r) => r.fulfill(traLoi(417, 'Lời <b>máy chủ</b> thử')), 'Lời máy chủ thử', /\b417\b/]]) {
        await P.route(glob(`${LS}preview`), tl);
        await nhay(P, nut('kiem-tra'));
        same(`${n} kiểm tra file, ${cho.slice(0, 42)}…`,
            [await tin(P, 'nap'), (await dieuKhien(P)).tat, (await docMan(P)).tep.split(' ')[0]], [`loi: ${cho}`, [], 'ls.html']);
        await P.unroute(glob(`${LS}preview`));
        nuot(P, `${n} kiểm tra file lỗi`, mau);
    }
    await nhay(P, nut('kiem-tra'));
    same(`${n} thử lại là được`, await tin(P, 'nap'), DOC_DUOC);
    await nhay(P, nut('bo-tep'));
    same(`${n} "Bỏ file này": về lại khung chọn file`, [(await docMan(P)).tep, (await docMan(P)).xem, await P.$('#nl-body .nl-bao')],
        ['Chưa chọn file (.html hoặc .json, tối đa 24 MB)', null, null]);

    // Đổi loại hàng xong mà không đọc lại được trạng thái: lời nhắc ở đầu màn; lệnh sau đọc lại được thì lời nhắc mất
    t = await trangThai(P);
    const oLoai = '#nl-nhom-hang select[data-i="0"]', nhom0 = t.kinds[0].old_group;
    noi = await dut('get_status');
    await P.selectOption(oLoai, 'other');
    same(`${n} đổi loại xong nhưng không đọc lại được: vẫn nói đã lưu, ô chọn đúng cái vừa lưu, đầu màn nhắc`,
        [await tin(P, 'nhom'), await P.inputValue(oLoai), (await cacKhoi(P))[0], (await trangThai(P)).kinds[0].kind],
        [`ok: Đã lưu: nhóm “${nhom0}” là Khác.`, 'other', 'nl-cu', 'other']);
    await noi();
    nuot(P, `${n} đổi loại, không đọc lại được`, MANG);
    await P.selectOption(oLoai, '');
    same(`${n} lệnh sau đọc lại được thì lời nhắc ở đầu màn mất`, [(await tin(P, 'nhom')).slice(0, 12), await cacKhoi(P)], ['ok: Đã lưu: ', DU]);
    await soMan(P, `${n} sau khi trả loại hàng về mặc định`);

    // Một lệnh ghi khác (mốc) mất phản hồi: đọc lại nên màn hiện đúng cái đang có
    catSau = true;
    await P.selectOption('#nl-moc-chon', '2026-02');
    await bamHoi(P, nut('luu-moc'), true);
    same(`${n} lưu mốc mất phản hồi: đọc lại trạng thái`, await tin(P, 'moc'),
        'loi: Mất kết nối tới máy chủ. Đã đọc lại trạng thái từ máy chủ: màn này đang hiện đúng cái đang có.');
    catSau = false;
    same(`${n} lưu mốc mất phản hồi: màn hiện mốc máy chủ đã lưu`, (await soMan(P, `${n} mốc 02/2026`)).cutover, '2026-02');
    noi = await dut('set_cutover');
    noi2 = await dut('get_status');
    await P.selectOption('#nl-moc-chon', '2026-04');
    await bamHoi(P, nut('luu-moc'), true);
    same(`${n} lưu mốc lúc mất hẳn mạng: nói chưa rõ, nhắc ở đầu màn`, [await tin(P, 'moc'), (await cacKhoi(P))[0]],
        ['loi: Mất kết nối tới máy chủ. Chưa rõ thay đổi đã được ghi chưa — có mạng lại thì bấm “Đọc lại” ở đầu màn.', 'nl-cu']);
    await nhay(P, nut('doc-lai'));
    same(`${n} "Đọc lại" lúc vẫn mất mạng: báo cạnh nút đó, tháng đang chọn còn nguyên`,
        [await tin(P, 'cu'), (await docMan(P)).moc.chon], ['loi: Mất kết nối tới máy chủ.', '2026-04']);
    await noi();
    await noi2();
    nuot(P, `${n} lưu mốc`, MANG);
    await nhay(P, nut('doc-lai'));
    await choMan(P, DU);
    await bamHoi(P, nut('luu-moc'), true);   // tháng 04/2026 vẫn đang được chọn: bấm Lưu là được
    same(`${n} có mạng lại: lưu tiếp tháng đang chọn`, [await tin(P, 'moc'), (await trangThai(P)).cutover],
        ['ok: Đã lưu: dùng số cũ đến hết 04/2026. Màn Lịch sử bán hàng đã tính theo mốc này.', '2026-04']);
    await dong(P, n);
}

/** Phản hồi của lượt nạp mất mà máy chủ còn đang ghi — đóng giả bằng khoá thật của một kết nối thứ hai. */
async function kbDangGhi(n) {
    const P = await mo(admin, { dongHo: true });
    await choMan(P, DU);
    const MANG = /ERR_CONNECTION_RESET/, cat = (r) => r.abort('connectionreset');
    const hoi = () => P.goi.filter(([m]) => m === 'get_status').length;
    const tienDo = async () => squash(await P.textContent('#nl-tin-ghi').catch(() => ''));
    /** Bấm "Nạp" (phản hồi mất, `truoc` chạy trước khi cắt) rồi tua tới khi màn nói máy chủ vẫn đang ghi. */
    const napMat = async (truoc = async () => {}) => {
        await P.route(glob(`${LS}commit`), async (r) => { await truoc(); await cat(r); });
        P.goi.length = 0;
        await bamHoi(P, nut('nap'), true);
    };
    const tuaDangGhi = async () => {
        for (let i = 0; i < 80 && await tienDo() !== DANG_GHI; i++) {
            await P.clock.fastForward(1000);
            await P.waitForTimeout(15);
        }
    };

    // Lượt đó ghi xong sau khi màn đã hỏi hết các nhịp đầu
    await kiemTra(P, 'ls_bo_hop.html');
    let nha = await giuKhoa();
    await napMat();
    await tuaDangGhi();
    same(`${n} hỏi năm lần máy chủ vẫn giữ khoá: nói rõ vẫn đang ghi, chờ tiếp, nút vẫn tắt`,
        [await tienDo(), hoi(), (await dieuKhien(P)).mo], [DANG_GHI, 5, []]);
    await kiemBoCuc(P, `${n} máy chủ vẫn đang ghi`);
    await nha();
    await guiTep(P, 'commit', 'ls_bo_hop.html', { sha256: sha('ls_bo_hop.html') });
    await tuaToi(P, ['nap', 'ghi']);
    let t = await soMan(P, `${n} ghi xong sau hơn 20 giây`);
    same(`${n} ghi xong sau hơn 20 giây: lần hỏi kế tiếp (10 giây sau) báo "Đã nạp xong"`,
        [await tin(P, 'nap'), hoi(), t.info.sha], [choNapXong(napXongTu(t), NGAT), 6, sha('ls_bo_hop.html').slice(0, 16)]);

    // Khoá nhả mà file này không vào (lượt khác, hoặc lượt này hoàn tác)
    const x = await kiemTra(P, 'ls.html');
    const truoc = await trangThai(P);
    nha = await giuKhoa();
    await napMat();
    await tuaDangGhi();
    await nha();
    await tuaToi(P, ['nap', 'ghi']);
    same(`${n} khoá nhả mà file này không vào: nói máy chủ không nạp, kết quả kiểm tra còn đó`,
        [await tin(P, 'ghi'), hoi(), (await docMan(P)).xem, await trangThai(P)], [CHUA_NAP, 6, choXem(x), truoc]);

    // Giữ khoá mãi: hết khoảng 5 phút thì thôi hỏi, nhưng không kết luận
    nha = await giuKhoa();
    await napMat();
    await tuaToi(P, ['nap', 'ghi'], 3000, 10);
    let dk = await dieuKhien(P);
    same(`${n} hỏi hơn 5 phút vẫn đang ghi: "Chưa có kết quả", nút chính là hỏi lại, kết quả kiểm tra còn đó`,
        [await tin(P, 'ghi'), hoi(), dk.tat, dk.chinh, !!(await docMan(P)).xem], [CON_GHI, 35, [], ['hoi-lai'], true]);
    await kiemBoCuc(P, `${n} hết giờ mà vẫn đang ghi`);
    await lamMoi(P);
    dk = await dieuKhien(P);
    same(`${n} … ↻ lúc vẫn đang ghi: vẫn "Chưa có kết quả", không nói "không nạp"`, [await tin(P, 'ghi'), dk.chinh],
        [CON_GHI, ['hoi-lai']]);
    await P.unroute(glob(`${LS}commit`));
    nuot(P, `${n} mất phản hồi lúc đang ghi`, MANG);
    P.goi.length = 0;
    await bamHoi(P, nut('nap'), true);
    same(`${n} … bấm nạp lần nữa thì máy chủ từ chối vì đang bận: vẫn giữ câu hỏi về lượt trước`,
        [await tin(P, 'ghi'), P.goi.map(([m]) => m), (await dieuKhien(P)).chinh], [CON_GHI, ['commit', 'get_status'], ['hoi-lai']]);
    nuot(P, `${n} nạp lần nữa lúc đang ghi`, /\b417\b/);
    await nhay(P, nut('hoi-lai'));
    await tuaDangGhi();
    same(`${n} … "Hỏi lại máy chủ" lúc vẫn đang ghi: lại chờ như trên`, [await tienDo(), (await dieuKhien(P)).mo],
        [DANG_GHI, []]);
    await nha();
    await guiTep(P, 'commit', 'ls.html', { sha256: sha('ls.html') });
    await tuaToi(P, ['nap', 'ghi']);
    t = await soMan(P, `${n} hỏi lại, lượt trước ghi xong`);
    same(`${n} … lượt trước ghi xong trong lúc đó: báo "Đã nạp xong"`, [await tin(P, 'nap'), t.info.sha],
        [choNapXong(napXongTu(t), NGAT), sha('ls.html').slice(0, 16)]);

    // Lượt trước chưa rõ, bấm nạp lần nữa khi nó đã vào xong: máy chủ từ chối vì trạng thái đã đổi → chính là đã nạp
    await kiemTra(P, 'ls_bo_hop.html');
    await P.route(glob(`${LS}get_status`), cat);
    await napMat();
    await tuaToi(P, ['ghi']);
    const chua = await tin(P, 'ghi');
    await P.unroute(glob(`${LS}get_status`));
    await P.unroute(glob(`${LS}commit`));
    nuot(P, `${n} mất hẳn mạng`, MANG);
    await guiTep(P, 'commit', 'ls_bo_hop.html', { sha256: sha('ls_bo_hop.html') });
    await bamHoi(P, nut('nap'), true);
    await tuaToi(P, ['nap', 'ghi']);
    t = await soMan(P, `${n} nạp lần nữa khi lượt trước đã vào`);
    same(`${n} lượt trước chưa rõ, thật ra đã vào; bấm nạp lần nữa: báo "Đã nạp xong", không bắt kiểm tra lại`,
        [chua, await tin(P, 'nap'), t.info.sha],
        [CHUA_RO, choNapXong(napXongTu(t), NGAT), sha('ls_bo_hop.html').slice(0, 16)]);
    nuot(P, `${n} nạp lần nữa khi lượt trước đã vào`, /\b417\b/);

    // Mất mạng giữa lúc máy chủ đang ghi: một lần ở các nhịp đầu thì hỏi tiếp; lúc đang hỏi lâu thì trả lời ngay
    await kiemTra(P, 'ls.html');
    nha = await giuKhoa();
    let lan = 0;
    await P.route(glob(`${LS}get_status`), (r) => ([5, 7].includes(++lan) ? cat(r) : r.continue()));
    await napMat();
    await tuaToi(P, ['nap', 'ghi'], 3000, 10);
    same(`${n} mất mạng ở lần hỏi thứ 5 (lần trước nói đang ghi): vẫn hỏi tiếp; ở lần thứ 7: trả lời ngay "Chưa rõ"`,
        [await tin(P, 'ghi'), lan], [CHUA_RO, 7]);
    await P.unroute(glob(`${LS}get_status`));
    await P.unroute(glob(`${LS}commit`));
    await nha();
    nuot(P, `${n} mất mạng lúc đang ghi`, MANG);
    await lamMoi(P);
    same(`${n} … nhả khoá, có mạng, ↻: nói rõ là máy chủ không nạp`, await tin(P, 'ghi'), CHUA_NAP);

    // Phản hồi mất, file không vào, người khác vừa đổi mốc: không được nói "số cũ còn nguyên", bỏ kết quả kiểm tra cũ
    await napMat(() => post(P, 'set_cutover', { cutover: '2026-03' }));
    await tuaToi(P, ['nap', 'ghi']);
    const m = await docMan(P);
    same(`${n} phản hồi mất, file không vào, người khác vừa đổi mốc: phải kiểm tra lại`,
        [await tin(P, 'nap'), m.xem, m.kiemLai, (await dieuKhien(P)).chinh],
        [`${khongNap('số cũ, mốc hoặc liên kết thì vừa bị lượt khác đổi', MAT_MANG)}Bấm “Kiểm tra file” lại rồi hãy nạp.`, null,
            KIEM_LAI, ['kiem-tra']]);
    await P.unroute(glob(`${LS}commit`));
    nuot(P, `${n} người khác vừa đổi mốc`, MANG);
    await post(P, 'set_cutover', { cutover: '2026-04' });
    await kiemTra(P, 'ls.html');
    await bamHoi(P, nut('nap'), true);
    t = await tin(P, 'nap').then(() => soMan(P, `${n} kiểm tra lại rồi nạp`));
    same(`${n} kiểm tra lại rồi nạp thì được`, [t.info.sha, t.cutover, t.busy], [sha('ls.html').slice(0, 16), '2026-04', false]);
    await dong(P, n);
}

/** Sang màn khác giữa lúc nạp rồi quay lại; bấm nút trong lúc ↻; tên có HTML. */
async function kbDiVe(P, n) {
    await chonFile(P, 'ls_html.html');
    let c = await giu(P, `${LS}preview`);
    await nhay(P, nut('kiem-tra'));
    await c.den;
    await doiHash(P, '#/an-mang');
    await P.waitForFunction(() => !document.querySelector('#nl-body'));
    await c.nha();
    await P.waitForSelector('.bc-toast');
    await doiHash(P, '#/nap-lich-su');
    await choMan(P, DU);
    same(`${n} file kiểm tra xong lúc đang ở màn khác: quay lại vẫn thấy lời báo và kết quả`,
        [await tin(P, 'nap'), (await docMan(P)).xem], [DOC_DUOC, choXem((await guiTep(P, 'preview', 'ls_html.html')).j.message)]);
    c = await giu(P, `${LS}commit`);
    await bamHoi(P, nut('nap'), true);
    await c.den;
    await doiHash(P, '#/an-mang');
    await P.waitForFunction(() => !document.querySelector('#nl-body') && !document.querySelector('.bc-skeleton'));
    await doiHash(P, '#/nap-lich-su');
    await P.waitForSelector('#nl-tin-ghi .nl-cho');
    same(`${n} quay lại lúc đang nạp: vẫn thấy tiến độ, mọi nút tắt`, (await dieuKhien(P)).mo, []);
    await c.nha();
    const nap = await tin(P, 'nap');   // nha() chỉ đợi lượt gửi đi, chưa đợi máy chủ ghi xong
    let t = await trangThai(P);
    same(`${n} nạp xong sau khi quay lại`, [nap, t.info.sha],
        [choNapXong(napXongTu(t)), sha('ls_html.html').slice(0, 16)]);

    // Tên có HTML hiện thành chữ ở mọi nơi
    t = await soMan(P, `${n} tên có HTML`);
    await soChuaKhop(P, `${n} tên có HTML`, t);
    same(`${n} tên có HTML hiện thành chữ, không chạy`, [
        t.match.unlinked_customers.some((r) => r.customer === XSS_KHACH), t.match.unlinked_items.some((r) => r.item_name === XSS_HANG),
        t.kinds.some((k) => k.old_group === XSS_NHOM),
        await P.evaluate(() => [window.__xss ?? null, !!document.querySelector('#nl-body img, #nl-body i:not([class]), #nl-body [onclick]')]),
    ], [true, true, true, [null, false]]);
    const i = t.kinds.findIndex((k) => k.old_group === XSS_NHOM);
    await P.selectOption(`#nl-nhom-hang select[data-i="${i}"]`, 'traditional');
    same(`${n} đổi loại của nhóm có HTML trong tên`, await tin(P, 'nhom'), `ok: Đã lưu: nhóm “${XSS_NHOM}” là Truyền thống.`);
    const tenXss = 'ls <img src=x onerror=window.__xss=3>.html';
    fs.copyFileSync(tep('ls.html'), tep(tenXss));
    const y = await kiemTra(P, tenXss);
    same(`${n} tên file có HTML hiện thành chữ; nhóm có HTML trong lời báo mất cũng vậy`,
        [(await docMan(P)).tep.startsWith(tenXss), (await docMan(P)).xem, await P.evaluate(() => window.__xss ?? null)],
        [true, choXem(y), null]);

    // Nạp xong lúc đang ở màn khác: báo nổi ngay ở đó, quay lại vẫn còn lời báo
    c = await giu(P, `${LS}commit`);
    const hoi = await bamHoi(P, nut('nap'), true);
    same(`${n} lời hỏi khi nhóm bị bỏ có HTML trong tên`, hoi, choHoiNap(y));
    await c.den;
    await doiHash(P, '#/an-mang');
    await P.waitForFunction(() => !document.querySelector('#nl-body'));
    await c.nha();
    const noi = squash(await (await P.waitForSelector('.bc-toast:has-text("Đã nạp xong")')).textContent());
    t = await trangThai(P);
    const cho = choNapXong(napXongTu(t)).slice(4).split(' Xem màn Lịch sử bán hàng')[0];
    check(`${n} nạp xong lúc đang ở màn khác: báo nổi ở đó`, noi.includes(cho), noi);
    await doiHash(P, '#/nap-lich-su');
    await choMan(P, DU);
    same(`${n} quay lại sau đó: lời báo còn, số đã mới`,
        [await tin(P, 'nap'), (await soMan(P, `${n} quay lại sau khi nạp xong`)).info.sha],
        [choNapXong(napXongTu(t)), sha('ls.html').slice(0, 16)]);

    // Bấm nút trong lúc ↻ (lib/api.js đang gắn refresh=1 vào mọi lượt gọi): không gửi lệnh nào
    const g = await giu(P, 'bc.api.common.get_context_meta');
    P.goi.length = 0;
    await nhay(P, '#bc-btn-refresh');
    await g.den;
    await nhay(P, nut('khop-lai'));
    await P.selectOption('#nl-nhom-hang select[data-i="0"]', 'other');
    await P.waitForSelector('.bc-toast:has-text("Đang làm mới màn này — bấm lại sau giây lát")');
    same(`${n} bấm nút trong lúc ↻: không gửi gì, ô chọn trở về giá trị đang lưu`, [P.goi, (await docMan(P)).nhomHang.rows[0][2]],
        [[], choMan2(t).nhomHang.rows[0][2]]);
    await g.nha();
    await P.waitForFunction(() => !document.querySelector('#bc-btn-refresh').classList.contains('bc-spin'));
    await choMan(P, DU);
    same(`${n} ↻ xong: chỉ có get_status, lời báo cũ mất`, [P.goi, await P.$('#nl-body .nl-bao')],
        [[['get_status', { refresh: '1' }]], null]);
}

/** File có vài dòng lẻ ghi sai ngày trước tháng hệ thống cũ bắt đầu bán đều: nói rõ là không dùng, không cho làm mốc. */
async function kbDongLe(P, n) {
    const x = await kiemTra(P, 'ls_le.json');
    same(`${n} file có dòng lẻ: kết quả kiểm tra = preview() của máy chủ`, (await docMan(P)).xem, choXem(x));
    same(`${n} file có dòng lẻ: kết quả kiểm tra, viết tay`, (await docMan(P)).xem.neu.find((d) => d[0].startsWith('Trước')),
        ['Trước 01/2023', 'chỉ có vài dòng lẻ, 11/2009 – 12/2022: bán ra 9 tỷ, trả về 500k — không dùng.']);
    await kiemBoCuc(P, `${n} file có dòng lẻ, kết quả kiểm tra`);
    const hoi = await bamHoi(P, nut('nap'), true);
    same(`${n} file có dòng lẻ: lời hỏi thêm một gạch đầu dòng`, hoi, choHoiNap(x));
    check(`${n} file có dòng lẻ: lời hỏi (viết tay)`,
        hoi.includes('\n• Trước 01/2023 chỉ có vài dòng lẻ (11/2009 – 12/2022, bán ra 9 tỷ): không dùng.\n'), hoi);
    await tin(P, 'nap');
    const t = await soMan(P, `${n} nạp file có dòng lẻ`), m = (await docMan(P)).moc;
    // Liên kết sửa tay của khách này (kbKhop) đi qua mọi lần nạp
    const khop = { ...KHOP, khach: { ...KHOP.khach, 'Siêu thị thử Tam': 'Siêu thị thử Tấm' } };
    soDocLap(`${n} nạp file có dòng lẻ`, t, tuTinh(RAW_LE, khop, '2026-04'));
    same(`${n} nạp file có dòng lẻ: khối Mốc nói rõ phần không dùng, ô chọn chỉ có từ 01/2023 (viết tay)`,
        [m.le, m.y.length, m.y.at(-1)],
        ['Trước 01/2023, số cũ chỉ có vài dòng lẻ 11/2009 – 12/2022: bán ra 9 tỷ, trả về 500k, thực bán 9 tỷ — không dùng.',
            42, '01/2023']);
    await kiemBoCuc(P, `${n} nạp file có dòng lẻ`);
}

async function kbXoa(P, n) {
    const t = await trangThai(P), m = t.match, cho = (bat) => choHoiXoa(t, bat);
    const co = soDong({ rows: t.info.rows, customers: m.customers.total, items: m.items.total });
    P.goi.length = 0;
    const hoi = await bamHoi(P, nut('xoa'), false);
    same(`${n} lời hỏi trước khi xoá nêu đủ cái mất`, hoi, cho(false));
    same(`${n} bấm Huỷ: không gửi, không mất gì`, [await tin(P, 'xoa'), P.goi, await trangThai(P)],
        ['tin: Chưa xoá gì — bạn đã bấm Huỷ.', [], t]);
    await bamHoi(P, nut('dung'), true);
    same(`${n} bật số cũ trong báo cáo trước khi xoá`, await tin(P, 'dung'), DA_BAT);
    P.goi.length = 0;
    same(`${n} đang bật: lời hỏi trước khi xoá nói thêm các báo cáo mất kỳ so sánh`, await bamHoi(P, nut('xoa'), true), cho(true));
    await choMan(P, TRONG);
    same(`${n} xoá xong: nói rõ đã xoá gì, màn về lúc chưa nạp`, [await tin(P, 'tt'), (await docMan(P)).tt.nhan, P.goi],
        [`ok: Đã xoá ${co} của hệ thống cũ. Màn Lịch sử bán hàng trống cho tới khi nạp lại file.`, 'Chưa có số',
            [['clear', {}], ['get_status', {}]]]);
    same(`${n} máy chủ đã trống, thôi dùng số cũ trong các báo cáo`,
        ((z) => [z.available, z.in_reports, z.info, z.cutover, z.cutover_by, z.months, z.kinds])(await trangThai(P)),
        [false, false, null, null, null, [], []]);
    same(`${n} xoá xong: Tổng quan của người xem như khi chưa nạp`, await tongQuanNguoiXem(`${n} xoá xong`), KHONG_SO_CU);
    await kiemBoCuc(P, `${n} xoá xong`);
}

/** Trạng thái không có sẵn trong thế giới thử: sửa phản hồi thật của get_status() / preview() trên đường về. */
async function kbHiemGap(n, t) {
    const voi = async (sua, viec, opt = {}) => {
        const P = await mo(admin,
            { ...opt, truoc: (p) => p.route(glob(`${LS}get_status`), (r) => r.fulfill(tra(sua(JSON.parse(J(t)))))) });
        await viec(P);
        await dong(P, `${n} ${opt.ten}`);
    };
    const viec = [];
    viec.push(voi((x) => ({ ...x, ready: false, available: false }), async (P) => {
        await choMan(P, ['nl-tt']);
        check(`${n} chưa migrate: chỉ nói phải chạy migrate, không có nút nào`,
            /Chưa chạy bench migrate/.test(await P.textContent('#nl-tt')) && !(await P.$('#nl-body button')));
    }, { ten: 'chưa migrate' }));
    let datMoc = false;
    const chuaMoc = { available: false, in_reports: false, cutover: null, cutover_by: null, late: null };
    viec.push(voi((x) => (datMoc ? { ...x, in_reports: true } : { ...x, ...chuaMoc }), async (P) => {
        await choMan(P, DU);
        const m = await docMan(P);
        same(`${n} chưa có mốc: nói rõ số cũ chưa được dùng, ô chọn chưa có tháng nào`,
            [m.tt.nhan, m.moc.dang, m.moc.chon, m.moc.y[0], m.moc.sau, m.moc.thieu],
            ['Đã nạp, chưa có mốc', 'Chưa có mốc nên số cũ chưa được dùng: chọn một tháng rồi bấm Lưu.', '', '— chọn tháng —',
                null, null]);
        P.goi.length = 0;
        await nhay(P, nut('luu-moc'));
        same(`${n} chưa có mốc, Lưu khi chưa chọn tháng: nhắc chọn, không gửi`, [await tin(P, 'moc'), P.goi],
            ['loi: Chưa chọn tháng nào.', []]);
        await P.selectOption('#nl-moc-chon', '2025-12');
        const hoi = await bamHoi(P, nut('luu-moc'), false);
        check(`${n} chưa có mốc: lời hỏi "Đặt mốc", nói mọi người xem thấy số cũ ở những màn nào từ đó, nêu các tháng trống`,
            hoi.startsWith(`Đặt mốc dùng số cũ: đến hết 12/2025?\n\n• Màn Lịch sử bán hàng và ${BAO_CAO}: dùng số cũ đến hết 12/2025, `
                + 'với mọi người xem; từ 01/2026 lấy số hệ thống mới.\n') && hoi.includes('• TRỐNG tháng 01/2026 – 04/2026: '), hoi);
        same(`${n} chưa có mốc, bấm Huỷ`, await tin(P, 'moc'), 'tin: Chưa lưu gì — vẫn chưa có mốc.');
        await P.evaluate((s) => document.querySelector(s).click(), nut('dung'));
        same(`${n} chưa có mốc: nút bật số cũ trong báo cáo chưa bấm được (cả sau khi một việc khác vừa xong), nói rõ vì sao`,
            [m.dung, (await docMan(P)).dung, P.goi, P.hop.length], [choDung(false, false), choDung(false, false), [], 1]);
        same(`${n} chưa có mốc: lời hỏi trước khi xoá không nói mất mốc, cũng không nói mất lựa chọn tắt (chưa ai chọn)`,
            await bamHoi(P, nut('xoa'), false), choHoiXoa({ ...t, ...chuaMoc }, false));
        // Nạp xong mà vẫn chưa có mốc: chỉ khung Mốc, chưa nói tới các báo cáo. Đặt mốc xong thì các báo cáo dùng số cũ luôn.
        const xem = await kiemTra(P, 'ls.html');
        await P.route(glob(`${LS}commit`), (r) => r.fulfill(tra({ ...xem.file, ...chuaMoc, linked: { customers: 19, items: 10 } })));
        await bamHoi(P, nut('nap'), true);
        same(`${n} nạp xong mà chưa có mốc: chỉ sang khung Mốc, không kèm nút nào`,
            [await tin(P, 'nap'), await P.$('#nl-tin-nap button, #nl-tin-nap a')],
            [`ok: Đã nạp xong: ${soDong(xem.file)}, ${khoang(xem.file.first, xem.file.last)}. Chưa có mốc: chọn ở khung Mốc dùng số cũ thì `
                + 'số cũ mới được dùng. Đã khớp 19 khách, 10 mã hàng.', null]);
        await P.route(glob(`${LS}set_cutover`), (r) => {
            datMoc = true;
            return r.fulfill(tra({ cutover: t.cutover, changed: true, cutover_by: 'admin' }));
        });
        await P.selectOption('#nl-moc-chon', t.cutover);
        await bamHoi(P, nut('luu-moc'), true);
        same(`${n} vừa đặt mốc: các báo cáo dùng số cũ luôn`, [await tin(P, 'moc'), (await docMan(P)).dung],
            [`ok: Đã lưu: dùng số cũ đến hết ${my(t.cutover)}. ${MAN_CA_BAO_CAO} đã tính theo mốc này.`, choDung(true)]);
    }, { ten: 'chưa có mốc' }));
    // Các báo cáo ĐANG dùng số cũ. File không có mốc dùng được: nói trước là các báo cáo thôi dùng. Lượt nạp mất phản hồi mà máy chủ
    // đã ghi: câu kết quả lấy theo trạng thái vừa hỏi lại, tức các báo cáo có số cũ.
    let daGhi = false;
    viec.push(voi((x) => ({ ...x, in_reports: true,
        ...(daGhi ? { info: { ...x.info, sha: sha('ls.html').slice(0, 16), at: '2026-10-27 10:59:00' } } : {}) }), async (P) => {
        await choMan(P, DU);
        const that = (await guiTep(P, 'preview', 'ls.html')).j.message;
        const khongMoc = { ...that, late: null, overlap: [], cutover: { value: null, why: 'khong_co', by: null,
            note: 'Không tìm được mốc phù hợp — nạp xong phải chọn mốc thì số cũ mới dùng được.' } };
        await P.route(glob(`${LS}preview`), (r) => r.fulfill(tra(khongMoc)));
        await chonFile(P, 'ls.html');
        await nhay(P, nut('kiem-tra'));
        await tin(P, 'nap');
        same(`${n} đang dùng trong báo cáo, file không có mốc: lời hỏi nói các báo cáo thôi dùng số cũ`,
            await bamHoi(P, nut('nap'), false), choHoiNap(khongMoc, true));
        await P.unroute(glob(`${LS}preview`));
        await kiemTra(P, 'ls.html');
        await P.route(glob(`${LS}commit`), (r) => { daGhi = true; return r.abort('connectionreset'); });
        const hoi = await bamHoi(P, nut('nap'), true);
        check(`${n} đang dùng trong báo cáo, file có mốc: lời hỏi nói các báo cáo đổi theo file`,
            hoi.includes('\n• Các báo cáo đang dùng số cũ sẽ đổi theo file này ngay.\n'), hoi);
        await tuaToi(P, ['nap', 'ghi']);
        same(`${n} đang dùng trong báo cáo, lượt nạp mất phản hồi: hỏi lại rồi nói các báo cáo có số cũ`, await tin(P, 'nap'),
            choNapXong(napXongTu({ ...t, in_reports: true }), NGAT));
        nuot(P, `${n} mất phản hồi khi đang dùng trong báo cáo`, /ERR_CONNECTION_RESET/);
    }, { ten: 'đang dùng trong báo cáo', dongHo: true }));
    // Lần nạp đầu xong nhưng không đọc lại được trạng thái: màn còn giữ trạng thái CŨ (chưa có mốc, các báo cáo chưa dùng số cũ),
    // câu kết quả phải theo lời máy chủ vừa trả
    viec.push((async () => {
        let mat = false;
        const P = await mo(admin, { truoc: (p) => p.route(glob(`${LS}get_status`), (r) => (mat ? r.abort('connectionreset')
            : r.fulfill(tra({ ...JSON.parse(J(t)), ...chuaMoc })))) });
        await choMan(P, DU);
        const xem = await kiemTra(P, 'ls.html');
        const kq = { ...xem.file, cutover: '2026-04', cutover_by: 'auto', in_reports: true, linked: { customers: 19, items: 10 } };
        await P.route(glob(`${LS}commit`), (r) => { mat = true; return r.fulfill(tra(kq)); });
        await bamHoi(P, nut('nap'), true);
        same(`${n} nạp xong mà không đọc lại được trạng thái: nói đúng là các báo cáo có số cũ, kèm lời nhắc số khác có thể đã cũ`,
            await tin(P, 'nap'), choNapXong(kq).replace(' Xem màn Lịch sử bán hàng.',
                ' Chưa đọc lại được trạng thái: các số khác trên màn có thể là số trước khi nạp. Xem màn Lịch sử bán hàng.'));
        nuot(P, `${n} không đọc lại được sau khi nạp`, /ERR_CONNECTION_RESET/);
        await dong(P, `${n} không đọc lại được sau khi nạp`);
    })());
    // Một hoá đơn lùi ngày của hệ thống mới rơi vào giữa kỳ số cũ: trùng đúng một tháng, lùi mốc là mất số cũ của hai năm sau nó
    const LUI_NGAY = 'Xem lại hoá đơn của các tháng đó trên hệ thống mới: có thể là hoá đơn lùi ngày.';
    viec.push(voi((x) => ({ ...x, overlap: [{ month: '2024-03', live_sales: 5000000 }] }), async (P) => {
        await choMan(P, DU);
        const m = await docMan(P), haiLan = async (moc) => {
            await P.selectOption('#nl-moc-chon', moc);
            return (await bamHoi(P, nut('luu-moc'), false)).split('\n').filter((y) => /HAI LẦN|TRỐNG/.test(y));
        };
        same(`${n} trùng lẻ một tháng: nêu đúng tháng, khuyên xem lại hoá đơn chứ không khuyên lùi mốc`, [m.tt.trung, m.moc.thieu],
            ['1 tháng đang bị cộng hai lần vì cả hai hệ thống đều có số: 03/2024 (hệ thống mới bán 5 tr). '
                + LUI_NGAY, null]);
        same(`${n} trùng lẻ: lời hỏi đổi mốc chỉ nói chắc tháng máy chủ đã xác nhận`,
            [await haiLan('2026-03'), await haiLan('2026-06'), await haiLan('2024-02')], [
                ['• TRỐNG tháng 04/2026: không dùng số cũ, mà hệ thống mới bán đều từ 05/2026.',
                    '• CỘNG HAI LẦN tháng 03/2024: cả hai hệ thống đều có số.'],
                ['• CỘNG HAI LẦN tháng 03/2024, 05/2026: cả hai hệ thống đều có số.',
                    '• Có thể CỘNG HAI LẦN cả tháng 06/2026: hệ thống mới bán đều từ 05/2026.'],
                ['• TRỐNG tháng 03/2024 – 04/2026: không dùng số cũ, mà hệ thống mới bán đều từ 05/2026.']]);
    }, { ten: 'hoá đơn lùi ngày' }));
    // … và rơi đúng vào tháng cuối của số cũ: lùi mốc một tháng thì mất cả tháng đó của hệ thống cũ, chỉ còn vài hoá đơn lẻ
    viec.push(voi((x) => ({ ...x, overlap: [{ month: '2026-04', live_sales: 5000000 }] }), async (P) => {
        await choMan(P, DU);
        same(`${n} trùng lẻ đúng tháng mốc: cũng khuyên xem lại hoá đơn, không khuyên lùi mốc`, (await docMan(P)).tt.trung,
            `1 tháng đang bị cộng hai lần vì cả hai hệ thống đều có số: 04/2026 (hệ thống mới bán 5 tr). ${LUI_NGAY}`);
    }, { ten: 'hoá đơn lùi ngày trong tháng mốc' }));
    // Số cũ dừng đúng tháng cuối của một năm tài chính; liên kết sửa tay ở cả hai bảng; tháng chọn dở bị mất khỏi số cũ
    let bot = false, tu = t.regular_from;
    const DEM = { total: 9, linked: 7, manual: 2, changed: 0, dangling: 0 };
    const tronNam = (x) => ({ ...x, months: x.months.filter((m) => m <= '2026-04' && !(bot && m < '2023-03')), late: null, overlap: [],
        regular_from: tu,
        years: x.years.filter((y) => y.end < '2026-05'),
        match: { ...x.match, customers: { ...x.match.customers, manual: 2 }, items: { ...x.match.items, manual: 3 } } });
    viec.push(voi(tronNam, async (P) => {
        await choMan(P, DU);
        await soMan(P, `${n} số cũ dừng đúng cuối năm TC`, tronNam(t));
        same(`${n} số cũ dừng đúng cuối năm TC: năm cuối đủ tháng nên không ghi "đến …"`, (await docMan(P)).tt.bang.rows[0][0], '2025–26');
        const hoi = await bamHoi(P, nut('xoa'), false);
        check(`${n} lời hỏi xoá đếm liên kết sửa tay của cả khách lẫn mã hàng`, hoi.includes('\n• 5 liên kết sửa tay\n'), hoi);
        await P.selectOption('#nl-moc-chon', '2023-02');
        await P.route(glob(`${LS}rematch`), (r) => r.fulfill(tra({ customers: DEM, items: DEM })));
        const dangChon = (await docMan(P)).moc;
        bot = true;
        await nhay(P, nut('khop-lai'));
        await tin(P, 'khop');
        const moc = (await docMan(P)).moc;
        same(`${n} tháng chọn dở không còn trong số cũ: bỏ chọn, ô chọn về mốc đang dùng`,
            [dangChon.chon, !!dangChon.chuaLuu, moc.chon, moc.chuaLuu, moc.y.includes('02/2023')], ['2023-02', true, t.cutover, '', false]);
        // … và tháng chọn dở còn trong số cũ nhưng nay đứng trước tháng bắt đầu bán đều (dòng lẻ): cũng bỏ chọn
        await P.selectOption('#nl-moc-chon', '2023-04');
        tu = '2023-06';
        await nhay(P, nut('khop-lai'));
        await tin(P, 'khop');
        const m2 = (await docMan(P)).moc;
        same(`${n} tháng chọn dở nay là tháng của dòng lẻ: bỏ chọn, không còn trong ô chọn`, [m2.chon, m2.chuaLuu, m2.y.at(-1)],
            [t.cutover, '', '06/2023']);
    }, { ten: 'số cũ dừng cuối năm TC' }));
    // Hai hệ thống trùng từ đúng tháng số cũ bắt đầu bán đều: lùi thêm một tháng là rơi vào dòng lẻ → không khuyên lùi mốc
    viec.push(voi((x) => ({ ...x, months: ['2022-12', ...x.months], live_first: '2023-01',
        overlap: x.months.filter((m) => m <= '2026-04').map((month) => ({ month, live_sales: 5e6 })) }), async (P) => {
        await choMan(P, DU);
        const g = (await docMan(P)).tt.trung;
        check(`${n} trùng từ tháng số cũ bắt đầu bán đều: không khuyên lùi mốc về tháng của dòng lẻ`,
            g.startsWith('40 tháng đang bị cộng hai lần') && g.endsWith(LUI_NGAY) && !g.includes('Chuyển mốc'), g);
    }, { ten: 'trùng cả kỳ số cũ' }));
    // Hệ thống mới chưa có hoá đơn; năm tài chính từ tháng 4; danh sách dài; doanh số lớn; điện thoại hẹp
    viec.push(voi((x) => {
        const khach = Array.from({ length: 30 },
            (_, i) => ({ name: `LSK-${i}`, customer: `CÔNG TY TNHH THƯƠNG MẠI DỊCH VỤ GIẢ ĐỊNH THỬ NGHIỆM SỐ ${i + 1} — CHI NHÁNH THỬ`,
                net: 9e9 - i * 1e8 }));
        return { ...x, live_first: null,
            years: x.years.map((y) => ({ ...y, start: y.start.replace('-05-', '-04-'), end: y.end.replace('04-30', '03-31'),
                sales: y.sales * 9, net: y.net * 9 })),
            totals: { ...x.totals, sales: x.totals.sales * 9, net: x.totals.net * 9, qty: x.totals.qty * 9 },
            match: { ...x.match, customers: { ...x.match.customers, total: 812, linked: 640, manual: 1234, share: null },
                unlinked_customers: khach } };
    }, async (P) => {
        await choMan(P, DU);
        const m = await docMan(P);
        same(`${n} năm tài chính cùng tháng với bảng cũ: không còn câu giải thích; danh sách bị cắt ở 30; chưa đủ số thì không nói tỷ lệ`,
            [m.tt.ghiNam, m.moc.thieu, m.khach.ten, m.khach.ghi, m.khach.trang],
            [null, null, 'Khách chưa khớp — 30 khách lớn nhất trong 172', ['Chưa đủ số để tính tỷ trọng.'], 'Trang 1/3 · 30 dòng']);
        await kiemBoCuc(P, `${n} số lớn, tên dài, 360px`);
        await P.selectOption('#nl-moc-chon', '2026-03');
        const hoi = await bamHoi(P, nut('luu-moc'), false);
        check(`${n} hệ thống mới chưa có hoá đơn: lời hỏi nói sau mốc chưa có số nào`,
            hoi.includes('• Sau 03/2026 chưa có số nào: hệ thống mới chưa có hoá đơn bán.') && !hoi.includes('TRỐNG'), hoi);
    }, { ten: 'số lớn, 360px', mobile: true, width: 360 }));
    viec.push((async () => {
        const P = await mo(admin,
            { truoc: (p) => p.route(glob(`${LS}get_status`), (r) => r.fulfill(traLoi(500, 'Máy chủ hỏng thử'))) });
        await P.waitForSelector('#nl-body .bc-empty');
        check(`${n} không đọc được trạng thái: hiện lời của máy chủ`,
            /Không tải được dữ liệu.*Máy chủ hỏng thử/.test(squash(await P.textContent('#nl-body'))));
        nuot(P, `${n} trạng thái 500`, /\b500\b/);
        await dong(P, `${n} trạng thái 500`);
    })());
    viec.push((async () => {   // hết phiên đăng nhập giữa lúc làm: nói rõ, có nút Tải lại trang; chưa có gì được ghi
        const HET = 'Phiên đăng nhập đã hết. Tải lại trang để vào lại.', P = await mo(admin);
        const het = (ma) => (r) => r.fulfill({ status: ma, contentType: 'application/json', body: J(ma === 401
            ? { session_expired: 1, exc_type: 'AuthenticationError' }
            : { exc_type: 'PermissionError', _server_messages: J([J({ message: 'Function <strong>bc.api.ls_nap.thu</strong> is not whitelisted.' })]) }) });
        await choMan(P, DU);
        await chonFile(P, 'ls.html');
        for (const ma of [401, 403]) {
            await P.route(glob(`${LS}preview`), het(ma));
            await nhay(P, nut('kiem-tra'));
            same(`${n} hết phiên (${ma}) lúc kiểm tra file: nói rõ, có nút, file đã chọn còn đó`, [await tin(P, 'nap'), (await docMan(P)).tep.split(' ')[0]],
                [`loi: ${HET}Tải lại trang`, 'ls.html']);
            await P.unroute(glob(`${LS}preview`));
        }
        await P.route(glob(`${LS}set_kind`), het(403));
        await P.selectOption('#nl-nhom-hang select[data-i="0"]', 'other');
        same(`${n} hết phiên lúc đổi loại hàng: nói rõ, có nút`, await tin(P, 'nhom'), `loi: ${HET}Tải lại trang`);
        await P.unroute(glob(`${LS}set_kind`));
        await P.route(glob(`${LS}set_kind`), (r) => r.fulfill({ contentType: 'application/json', body: J({ message: { kind: 'tet', overridden: true } }) }));   // không ghi thật
        await P.route(glob(`${LS}get_status`), het(403));
        await P.selectOption('#nl-nhom-hang select[data-i="0"]', 'tet');
        await P.waitForSelector('#nl-cu');
        await nhay(P, nut('doc-lai'));
        same(`${n} hết phiên lúc đọc lại trạng thái, bấm "Đọc lại": báo cạnh nút đó, đầu màn vẫn chỉ một nút Tải lại trang`,
            [await tin(P, 'cu'), await P.$$eval('#nl-cu button', (l) => l.map((x) => x.textContent))], [`loi: ${HET}`, ['Tải lại trang', 'Đọc lại']]);
        for (const m of ['set_kind', 'get_status']) await P.unroute(glob(LS + m));
        await kiemTra(P, 'ls.html');
        for (const m of ['commit', 'get_status']) await P.route(glob(LS + m), het(403));
        await bamHoi(P, nut('nap'), true);
        same(`${n} hết phiên lúc nạp: nói rõ, có nút; đầu màn cũng có nút`, [await tin(P, 'ghi'), (await cacKhoi(P))[0], await P.$$eval('#nl-cu button', (l) => l.map((x) => x.textContent))],
            [`loi: ${HET}Tải lại trang`, 'nl-cu', ['Tải lại trang', 'Đọc lại']]);
        await kiemBoCuc(P, `${n} hết phiên lúc nạp`);
        await P.unrouteAll({ behavior: 'ignoreErrors' });
        nuot(P, `${n} hết phiên`, /\b40[13]\b/);
        await P.evaluate(() => { window.__cu = 1; });
        await nhay(P, '#nl-tin-ghi [data-tai-trang]');
        await P.waitForFunction(() => !window.__cu && document.getElementById('nl-nap'));
        same(`${n} hết phiên, bấm Tải lại trang: màn mở lại đủ khối`, await cacKhoi(P), DU);
        await dong(P, `${n} hết phiên`);
    })());
    viec.push((async () => {   // tab mở từ trước deploy: lib/api.js trong tab chưa có nhóm lsNap
        const P = await mo(admin, { truoc: (p) => p.route('**/lib/api.js*', async (r) => {
            const g = await r.fetch();
            await r.fulfill({ response: g, body: (await g.text()).replace('export const lsNap', 'const lsNap') });
        }) });
        await P.waitForSelector('#bc-view .bc-empty');
        check(`${n} tab mở trước deploy: nhắc tải lại trang, không vỡ màn`,
            /Trang vừa có bản mới Tải lại trang để dùng màn này\. Tải lại trang/.test(squash(await P.textContent('#bc-view'))) && !!(await P.$('#bc-view [data-tai-trang]')) && !P.goi.length);
        await dong(P, `${n} tab mở trước deploy`);
    })());
    await Promise.all(viec);
    // Kiểm tra file: không tìm được mốc, và mốc rơi vào tháng hệ thống mới đã có bán
    const P = await mo(admin);
    await choMan(P, DU);
    const that = (await guiTep(P, 'preview', 'ls.html')).j.message;
    const tay = (k1, k0, h1, h0) => ({ ...that.manual, customers: { kept: k1, lost: k0 }, items: { kept: h1, lost: h0 } });
    for (const [ten, lkXem, lkHoi, x] of [
        ['không tìm được mốc, mất hết liên kết sửa tay',
            'Mất hết: 2 khách (tên / mã cũ không còn trong file này, hoặc bản ghi được nối đã bị xoá)', 'MẤT HẾT (2 khách)',
            { ...that, late: null, overlap: [], manual: tay(0, 2, 0, 0), cutover: { value: null, why: 'khong_co', by: null,
                note: 'Không tìm được mốc phù hợp — nạp xong phải chọn mốc thì số cũ mới dùng được.' } }],
        ['mốc trùng tháng hệ thống mới, giữ hết liên kết sửa tay', 'Giữ hết: 1.234 khách, 5 mã hàng', 'giữ hết (1.234 khách, 5 mã hàng)',
            { ...that, late: null, manual: tay(1234, 0, 5, 0),
                cutover: { value: '2026-06', why: 'giu', by: 'admin', note: 'Giữ mốc thử.' },
                overlap: [{ month: '2026-05', live_sales: 1.6e9 }, { month: '2026-06', live_sales: 4.25e8 }] }]]) {
        await P.route(glob(`${LS}preview`), (r) => r.fulfill(tra(x)));
        await chonFile(P, 'ls.html');
        await nhay(P, nut('kiem-tra'));
        await tin(P, 'nap');
        const man = (await docMan(P)).xem;
        same(`${n} ${ten}: kết quả kiểm tra`, man, choXem(x));
        const hoi = await bamHoi(P, nut('nap'), false);
        same(`${n} ${ten}: lời hỏi`, hoi, choHoiNap(x));
        same(`${n} ${ten}: dòng liên kết sửa tay (viết tay)`,
            [man.neu.find((d) => d[0] === 'Liên kết sửa tay')[1], hoi.split('\n').find((y) => y.includes('Liên kết sửa tay'))],
            [lkXem, `• Liên kết sửa tay: ${lkHoi}.`]);
        await P.unroute(glob(`${LS}preview`));
    }
    await dong(P, `${n} mốc hiếm gặp`);
}

/** Cả vòng đời trên điện thoại 390px, bằng chạm; ở mỗi trạng thái đo bố cục. Bắt đầu và kết thúc lúc chưa có số cũ. */
async function kbDienThoai() {
    const n = '[điện thoại 390px]', P = await mo(admin, { mobile: true });
    await choMan(P, TRONG);
    await kiemBoCuc(P, `${n} chưa nạp`);
    await chonFile(P, 'ls_ten_dai.html');
    await nhay(P, nut('kiem-tra'));
    same(`${n} file bị từ chối`, await tin(P, 'nap'), 'loi: File không đúng: custs[29] dài hơn 200 ký tự.');
    nuot(P, `${n} file bị từ chối`, /\b417\b/);
    await kiemBoCuc(P, `${n} file bị từ chối`);
    const x = await kiemTra(P, 'ls_le.json');
    const le = tuTinh(RAW_LE, KHOP, '2026-04');
    same(`${n} kết quả kiểm tra .json (có dòng lẻ) = preview() = số tự cộng`, [(await docMan(P)).xem, x.file, x.totals.net],
        [choXem(x), le.file, le.tong.net]);
    await kiemBoCuc(P, `${n} kết quả kiểm tra`);
    same(`${n} lời hỏi trước khi nạp`, await bamHoi(P, nut('nap'), true), choHoiNap(x));
    await choMan(P, DU);
    let t = await soMan(P, `${n} nạp xong`);
    same(`${n} nạp xong`, [await tin(P, 'nap'), t.cutover_by], [choNapXong(napXongTu(t)), 'auto']);
    soDocLap(`${n} nạp xong`, t, le);
    await kiemBoCuc(P, `${n} nạp xong`);
    same(`${n} nạp lại sau khi xoá: các báo cáo dùng số cũ luôn, không còn nút nhắc bật`,
        [t.in_reports, (await docMan(P)).dung, await P.$(nut('toi-dung'))], [true, choDung(true), null]);
    await bamHoi(P, nut('dung'), true);
    same(`${n} tắt số cũ trong báo cáo`, [await tin(P, 'dung'), (await docMan(P)).dung], [DA_TAT, choDung(false)]);
    const y = await kiemTra(P, 'ls_le.json');
    same(`${n} đang tắt, nạp lại: lời hỏi không nói gì tới các báo cáo`, await bamHoi(P, nut('nap'), true), choHoiNap(y));
    const xong = await tin(P, 'nap');
    t = await soMan(P, `${n} đang tắt, nạp lại xong`);
    same(`${n} đang tắt, nạp lại xong: vẫn tắt, có nút nhắc bật`, [xong, t.in_reports], [choNapXong(napXongTu(t)), false]);
    await kiemBoCuc(P, `${n} đang tắt, nạp lại xong`);
    await nhay(P, nut('toi-dung'));
    same(`${n} "Tới khung Dùng trong báo cáo" cuộn tới đúng khung`, await dungO(P), [true, 'dung']);
    await bamHoi(P, nut('dung'), true);
    same(`${n} bật số cũ trong báo cáo`, [await tin(P, 'dung'), (await docMan(P)).dung], [DA_BAT, choDung(true)]);
    await kiemBoCuc(P, `${n} đang bật`);
    await bamHoi(P, nut('dung'), true);
    same(`${n} tắt lại`, [await tin(P, 'dung'), (await docMan(P)).dung], [DA_TAT, choDung(false)]);
    await soChuaKhop(P, n, t);
    await nhay(P, nut('toi-nap'));
    check(`${n} "Nạp file mới" cuộn tới khung nạp file`,
        await P.$eval('#nl-nap .bc-card-title', (e) => { const y = e.getBoundingClientRect().top; return y >= 60 && y < innerHeight; }));
    const i = t.kinds.findIndex((k) => k.old_group === 'Hộp');
    await P.selectOption(`#nl-nhom-hang select[data-i="${i}"]`, 'tet');
    same(`${n} đổi loại hàng`, await tin(P, 'nhom'), 'ok: Đã lưu: nhóm “Hộp” là Hàng Tết.');
    await P.selectOption('#nl-moc-chon', '2026-06');
    await kiemBoCuc(P, `${n} đang chọn mốc khác`);
    await bamHoi(P, nut('luu-moc'), true);
    await tin(P, 'moc');
    t = await soMan(P, `${n} mốc 06/2026`);
    await kiemBoCuc(P, `${n} cảnh báo cộng hai lần`);
    await P.selectOption('#nl-moc-chon', '2026-03');
    await bamHoi(P, nut('luu-moc'), true);
    await tin(P, 'moc');
    await nhay(P, nut('khop-lai'));
    await tin(P, 'khop');
    await kiemTra(P, 'ls_bo_hop.html');
    t = await soMan(P, `${n} mốc 03/2026`);
    await kiemBoCuc(P, `${n} kiểm tra file nạp lại`);
    await bamHoi(P, nut('xoa'), true);
    await choMan(P, TRONG);
    same(`${n} xoá xong`, (await tin(P, 'tt')).slice(0, 24), 'ok: Đã xoá 3.252 dòng, 3');
    await kiemBoCuc(P, `${n} xoá xong`);
    await dong(P, n);
}

// ─── Chạy ────────────────────────────────────────────────────────────────────
const DB = process.env.BC_TEST_DB || 'bc_test_ls_nap_ui';
function moiTruong(them = {}) {
    const e = { ...process.env, BC_TEST_DB: DB, PYTHONDONTWRITEBYTECODE: '1', ...them };
    delete e.BC_OLD_PUBLIC;
    return e;
}
const mayChu = [];   // mọi tiến trình con: dừng bằng tay cầm của chính nó
/** Mở một máy chủ thử (chế độ giao dịch như site thật) và chờ nó in địa chỉ. */
function moMayChu(cong, user) {
    const p = spawn('python3', ['-B', 'seed_ui_ls_nap.py', 'serve', cong],
        { cwd: HERE, env: moiTruong({ BC_TEST_TX: '1', ...(user ? { BC_UI_USER: user } : {}) }), stdio: ['ignore', 'pipe', 'pipe'] });
    mayChu.push(p);
    return new Promise((ok, hong) => {
        let ra = '', loi = '';
        p.stderr.on('data', (x) => { loi = (loi + x).slice(-2000); });
        p.stdout.on('data', (x) => { ra += x; if (/http:\/\/\S+/.test(ra)) ok(`http://127.0.0.1:${cong}`); });
        p.on('exit', (ma) => hong(new Error(`máy chủ cổng ${cong} dừng (mã ${ma}): ${loi || ra}`)));
    });
}
const dungHet = () => Promise.all(mayChu.splice(0).map((p) => new Promise((ok) => {
    if (p.exitCode !== null || p.signalCode) { ok(); return; }
    p.removeAllListeners('exit');
    p.on('exit', ok);
    p.kill();
})));
process.on('exit', () => { mayChu.forEach((p) => p.kill()); fs.rmSync(DIR, { recursive: true, force: true }); });
process.on('unhandledRejection', (e) => check('không lời gọi nào hỏng mà bị bỏ qua', false, e?.stack || e));
['SIGINT', 'SIGTERM'].forEach((s) => process.on(s, () => process.exit(1)));

// Bộ thử thường xong trong chưa tới một phút: kẹt ở đâu đó thì cũng phải dừng, không treo cả run_all.sh
setTimeout(() => { check('bộ thử xong trong 5 phút', false); process.exit(1); }, 300000).unref();

browser = await chromium.launch();
let boQua = false;
try {
    gieo('seed', DIR);
    RAW = JSON.parse(fs.readFileSync(tep('ls.json'), 'utf8'));
    KHOP = JSON.parse(fs.readFileSync(tep('khop.json'), 'utf8'));
    X = tuTinh(RAW, KHOP, '2026-04');
    RAW_LE = JSON.parse(fs.readFileSync(tep('ls_le.json'), 'utf8'));
    const cong2 = (process.env.UI_LS_NAP_PORTS || '8172,8173').split(',');
    [viewer, admin] = await Promise.all([moMayChu(cong2[0], ''), moMayChu(cong2[1], 'Administrator')]);
    soTuKiem();
    await kbNguoiXem();
    const n = '[quản trị]', P = await mo(admin);
    await kbTuChoi(P, n);
    await kbMangLucTrong('[mạng, chưa nạp gì]');
    await kbNap(P, n);
    await kbMoc(P, n);
    await kbLoai(P, n);
    await kbKhop(P, n);
    await kbDung(P, '[dùng trong báo cáo]');
    await kbNapLai(P, n);
    await kbNguoiKhacDoi(P, n);
    await kbMang('[mạng]');
    await kbDangGhi('[đang ghi]');
    await lamMoi(P);
    await kbDiVe(P, n);
    await kbHiemGap('[hiếm gặp]', await trangThai(P));
    await kbDongLe(P, n);
    await kbXoa(P, n);
    await dong(P, n);
    await kbDienThoai();
    check('không chữ nào trong file lọt ra console',
        !moiConsole.some((x) => x.includes(TEN_KIN) || x.includes('Siêu thị thử') || x.includes('NPP Thử')),
        moiConsole.slice(0, 5).join(' | '));
} catch (e) {
    boQua = !!e.boQua;
    if (!boQua) check('bộ thử chạy hết', false, e.stack);
} finally {
    await Promise.all(browser.contexts().flatMap((c) => c.pages())
        .map((p) => p.unrouteAll({ behavior: 'ignoreErrors' }).catch(() => {})));
    await browser.close().catch(() => {});
    await dungHet();
}
if (boQua) process.exit(0);
console.log(`\n${total - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);

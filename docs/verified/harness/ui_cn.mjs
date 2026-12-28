// Kiểm công nợ TỪNG khách (#/cong-no, trang ?khach=<mã>) và TỪNG nhà cung cấp (#/phai-tra, trang ?ncc=<mã>) thật: trang + view thật +
// bc.api.cn / bc.api.cn_ct thật trên MariaDB (seed_ui_cn.py). Hai server cùng DB: vai người xem (BC Viewer) và vai quản trị.
// node ui_cn.mjs <viewerBase> <adminBase> [khong_mt]
//   CN_NHOM=ds,tim,giu,khach,so,ncc,loi,bam,cham,hinh,an — chỉ chạy các nhóm đó (dùng khi thử phá); CN_SONG: số nhóm chạy cùng lúc, mặc định 4.
//   Mọi con số chờ dựng lại từ câu trả lời của API (gọi từ chính trang) bằng bộ định dạng viết riêng ở đây, không nhập hàm của app.
//   ds     #/cong-no hai vai × 1366 / 390 px: các khối cũ (ô số, tuổi nợ theo kênh, biểu đồ, khách quá hạn nhiều nhất, MT theo chuỗi, ghi chú), khối
//          đối chiếu với sổ cái; siêu thị theo chuỗi: sổ cái đặt cạnh bảng kê;
//          danh sách mỗi kênh một khối, mọi ô của mọi dòng ở mọi trang, dòng cộng = kênh ở bảng tuổi nợ, số đếm, từng bộ lọc, nhãn; số lượt gọi
//   tim    tìm (không dấu, đ/Đ, mã, chuỗi, thừa dấu cách, không thấy), sắp xếp từng cột hai chiều, dòng bằng nhau, sang trang, các ca hiếm
//   giu    chỗ đang xem: "←", Quay lại, F5, Làm mới, mở từ menu, đường dẫn sai / dán thẳng, con trỏ bàn phím, số lần ghi lịch sử trình duyệt
//   khach  trang của MỌI khách × 1366 / 390 px: ô số, ghi chú, tuổi nợ, bảng hoá đơn, sổ 90 ngày; bốn kỳ của sổ
//   so     sổ chi tiết: gõ ngày (đồng hồ giả), ngày sai, chọn trên lịch, sang trang, sổ trống, hơn 1.000 chứng từ, trả lời về ngược thứ tự
//   ncc    #/phai-tra và trang của MỌI nhà cung cấp
//   loi    mã không có, máy chủ 500, mất mạng, hết phiên, máy chủ bản cũ, chỉ sổ hỏng, Thử lại
//   bam    Ctrl / nút giữa mở tab mới, bàn phím, bấm vào dòng, kéo bôi đen một con số
//   cham   tay người dùng: nút nhảy tới danh sách, "Sau ›" hai lần liền ở một chỗ, lùi giữa hai mục trùng đường dẫn, tên tab, ngày sai ở ô đang trống,
//          chứng từ mới ghi trong lúc trang đang mở, wifi chờ đăng nhập, hết phiên giữa chừng, máy để chữ lớn
//   hinh   320 – 1920 px: không cuộn ngang cả trang, không ô số nào bị cắt, nút đủ cao, sổ và bảng hoá đơn trên điện thoại; lượt giả trình
//          duyệt chưa có đơn vị cqi
//   an     quản trị ẩn mảng Phải thu (chạy sau cùng, một mình)
//   Lượt "khong_mt" (seed_ui_cn.py khong_mt): site không có bảng kê chuỗi, tuổi nợ của siêu thị tính như các kênh khác.
import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const thamSo = process.argv.slice(2).filter((x) => x !== 'khong_mt');
const khongMt = process.argv.includes('khong_mt');
const nguoiXem = thamSo[0] || 'http://127.0.0.1:8190', quanTri = thamSo[1] || 'http://127.0.0.1:8191';
const CHON = new Set((process.env.CN_NHOM || '').split(',').map((x) => x.trim()).filter(Boolean));
const SONG = Number(process.env.CN_SONG) || 4;
const PHAI_THU = 'bc.api.cn.get_receivables', PHAI_TRA = 'bc.api.cn.get_payables';
const MOT_KHACH = 'bc.api.cn_ct.get_customer', SO_KHACH = 'bc.api.cn_ct.get_customer_ledger';
const MOT_NCC = 'bc.api.cn_ct.get_supplier', SO_NCC = 'bc.api.cn_ct.get_supplier_ledger';
const duongApi = (ten) => `**/api/method/${ten}`;
// Trùng seed_ui_cn.py
const MA_LA = "KH A&B 100% +1/2 #3 'x'", TEN_HTML = 'Lữ hành thử <img src=x onerror=window.__xss=1>';
const KENH = [['npp', 'NPP'], ['mt', 'MT'], ['dulich', 'Du lịch'], ['showroom', 'Showroom'], ['khac', 'Khác']];
const TEN_KENH = Object.fromEntries(KENH);
const CHUA_CAP_NHAT = 'Máy chủ chưa cập nhật xong phần này. Thử lại sau ít phút.';

// ─── Ghi kết quả: mỗi nhóm một sổ, in ra khi nhóm xong ───────────────────────
let truot = 0, dat = 0;
function soKiem(ten) {
    const dong = [];
    const kiem = (nhan, ok, chiTiet = '') => {
        if (ok) { dat++; dong.push(`  ✓ ${nhan}`); } else { truot++; dong.push(`  ✗ ${nhan} ${String(chiTiet).slice(0, 900)}`); }
        return ok;
    };
    const bang = (nhan, thay, cho) => { const l = lech(thay, cho); return kiem(nhan, !l, l); };
    return { ten, dong, kiem, bang };
}
const J = (x) => JSON.stringify(x);
/** Chỗ lệch đầu tiên ('' = giống hệt). */
function lech(thay, cho, duong = '') {
    if (Array.isArray(cho) && Array.isArray(thay)) {
        if (thay.length !== cho.length) return `${duong} có ${thay.length} ≠ chờ ${cho.length}: ${J(thay).slice(0, 300)} ≠ ${J(cho).slice(0, 300)}`;
        for (let i = 0; i < cho.length; i++) { const l = lech(thay[i], cho[i], `${duong}[${i}]`); if (l) return l; }
        return '';
    }
    if (cho && thay && typeof cho === 'object' && typeof thay === 'object' && !Array.isArray(cho) && !Array.isArray(thay)) {
        for (const k of new Set([...Object.keys(cho), ...Object.keys(thay)])) { const l = lech(thay[k], cho[k], `${duong}.${k}`); if (l) return l; }
        return '';
    }
    return J(thay) === J(cho) ? '' : `${duong} ${J(thay)} ≠ ${J(cho)}`;
}

// ─── Định dạng (viết riêng) ──────────────────────────────────────────────────
const nguyen = (v) => { const n = Number(v) || 0; return (n < 0 ? -1 : 1) * Math.round(Math.abs(n)) || 0; };
const so = (v) => { const n = nguyen(v); return (n < 0 ? '-' : '') + String(Math.abs(n)).replace(/\B(?=(\d{3})+$)/g, '.'); };
const mot = (v) => String(Math.round(v * 10) / 10).replace('.', ',');
const gon = (v) => {
    const a = Math.abs(v);
    if (a >= 1e9) return `${mot(v / 1e9)} tỷ`;
    if (a >= 1e6) return `${a >= 1e8 ? so(v / 1e6) : mot(v / 1e6)} tr`;
    return a >= 1e3 ? `${so(v / 1e3)}k` : so(v);
};
const dong = (v) => `${so(v)} ₫`;
const ptram = (v) => `${(Math.round(v * 10) / 10).toFixed(1).replace('.', ',')}%`;
const ngay = (s) => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`;
const lui = (iso, n) => { const t = new Date(`${iso}T00:00:00Z`); t.setUTCDate(t.getUTCDate() - n); return t.toISOString().slice(0, 10); };
// Ô trên màn đọc ra dạng "chữ{chú thích}", đỏ thì có "!" ở đầu, dòng phụ sau dấu " | ", nhãn màu trong [ ].
const tien = (v) => `${gon(v)}{${dong(v)}}`;
const co = (v) => Math.abs(v || 0) > 0.5;
const tienGach = (v) => (co(v) ? tien(v) : '–');
const doNeu = (v, chu) => `${v > 0.5 ? '!' : ''}${chu}`;
const oQuaHan = (v) => (co(v) ? doNeu(v, tien(v)) : '–');   // của nhà cung cấp có thể âm: vẫn ghi ra
const soNgay = (n) => (n > 0 ? `${so(n)} ngày` : '–');
const cong = (rows, lay) => rows.reduce((s, r) => s + (lay(r) || 0), 0);
const boDau = (s) => [...String(s ?? '').normalize('NFD')].filter((c) => !/\p{M}/u.test(c)).join('').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
const kep = (...cac) => cac.filter(Boolean).join(' ');

// ─── Đọc màn (chạy trong trang) ──────────────────────────────────────────────
function caiDoc() {
    const gonChu = (s) => (s || '').replace(/\s+/g, ' ').trim();
    const chuNhan = (el) => [...el.childNodes].map((n) => {
        const chu = gonChu(n.textContent);
        return n.nodeType === 1 && n.classList.contains('bc-badge') ? `[${chu}·${/bc-badge-(\w+)/.exec(n.className)?.[1]}]` : chu;
    }).filter(Boolean).join(' ');
    const oChu = (td) => {
        const phu = [...td.querySelectorAll('.bc-cn-phu')].map(chuNhan);
        const goc = td.cloneNode(true);
        goc.querySelectorAll('.bc-cn-phu').forEach((x) => x.remove());
        const chuThich = goc.querySelector('[title]')?.getAttribute('title');
        return `${goc.querySelector('.bc-txt-danger') ? '!' : ''}${gonChu(goc.textContent)}${chuThich ? `{${chuThich}}`
            : ''}${phu.map((p) => ` | ${p}`).join('')}`;
    };
    const chuRieng = (th) => gonChu([...th.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' '));
    const motTrang = (w) => {
        const trs = [...w.querySelectorAll('tbody tr')], tong = trs.find((t) => t.classList.contains('bc-row-total'));
        return { cot: [...w.querySelectorAll('thead th')].map(chuRieng),
            sap: [...w.querySelectorAll('thead th')].filter((t) => /[▲▼]/.test(t.textContent)).map((t) =>
                `${chuRieng(t)} ${/[▲▼]/.exec(t.textContent)[0]}`).join(','),
            dong: trs.filter((t) => t !== tong).map((t) => [...t.children].map(oChu)), cong: tong ? [...tong.children].map(oChu) : null,
            trang: gonChu(w.querySelector('.bc-pager-info')?.textContent) };
    };
    /** Mọi dòng ở mọi trang (bấm nút sang trang của chính bảng), xong trả bảng về trang đang xem. */
    const moiTrang = (w) => {
        const nut = (d) => w.querySelector(`.bc-pager-btn[data-dir="${d}"]:not([disabled])`);
        const dau = motTrang(w), dongs = [], cacTrang = [];
        let lui = 0;
        while (nut(-1)) { nut(-1).click(); lui++; }
        for (let i = 0; i < 400; i++) {
            const t = motTrang(w);
            dongs.push(...t.dong);
            cacTrang.push(t.dong.length);
            if (JSON.stringify(t.cong) !== JSON.stringify(dau.cong)) dongs.push(['dòng cộng đổi theo trang', t.cong]);
            if (!nut(1)) break;
            nut(1).click();
        }
        while (nut(-1)) nut(-1).click();
        for (let i = 0; i < lui; i++) nut(1).click();
        return { ...dau, dong: dongs, cacTrang };
    };
    const trong = (el) => {
        const e = el?.querySelector('.bc-empty');
        return e ? [gonChu(e.querySelector('.bc-empty-title')?.textContent), gonChu(e.querySelector('.bc-text-sm')?.textContent)] : null;
    };
    const nutTab = (el, ten) => [...el.querySelectorAll(`[data-tabs="${ten}"] [data-tab-key]`)].map((b) =>
        ({ khoa: b.dataset.tabKey, chu: gonChu(b.textContent),
        chon: b.classList.contains('bc-active'), aria: b.getAttribute('aria-selected') }));
    const the = (el) => [...el.querySelectorAll('.bc-stat')].map((c) => [
        gonChu(c.querySelector('.bc-stat-label').lastChild.textContent), gonChu(c.querySelector('.bc-stat-value').textContent),
        /bc-tone-(\w+)/.exec(c.className)?.[1] || '', [...c.querySelectorAll('.bc-stat-row')].map((r) => [...r.children].map((x) => gonChu(x.textContent)))]);
    window.__cn = {
        gonChu, trong, the,
        bang: (sel, het = true) => { const w = document.querySelector(sel); return w ? (het ? moiTrang(w) : motTrang(w)) : null; },
        dau: (goc) => ({ kenh: nutTab(document, 'cn-kenh'), loc: nutTab(document, 'cn-loc'), tim: document.querySelector(`${goc} .bc-cn-tim`)?.value }),
        /** Danh sách trong khung goc: dòng tóm tắt, từng khối. het: mọi trang của mỗi bảng. */
        ds: (goc, het) => {
            const el = document.querySelector(goc);
            return { tom: el.querySelector('.bc-cn-tom') ? oChu(el.querySelector('.bc-cn-tom')) : null, trong: trong(el.querySelector('.bc-cn-ds')),
                khoi: [...el.querySelectorAll('.bc-cn-khoi')].map((k) => ({ kenh: k.dataset.kenh || '',
                    ten: gonChu(k.querySelector('.bc-card-title')?.textContent),
                    dau: [...k.querySelectorAll('.bc-cn-dau-so > span')].map((s) => `${s.querySelector('.bc-txt-danger') ? '!' : ''}${gonChu(s.textContent)}`),
                    bang: (het ? moiTrang : motTrang)(k.querySelector('.bc-table-wrap')),
                        ghi: [...k.querySelectorAll('.bc-cn-ghi')].map((g) => gonChu(g.textContent)) })) };
        },
        /** Chỗ đang xem của danh sách. */
        cho: () => ({ duong: location.hash, kenh: nutTab(document, 'cn-kenh').find((b) => b.chon)?.khoa ?? null,
            loc: nutTab(document, 'cn-loc').find((b) => b.chon)?.khoa,
            tim: document.querySelector('.bc-cn-tim')?.value, y: Math.round(window.scrollY),
            khoi: [...document.querySelectorAll('.bc-cn-khoi')].map((k) => { const b = motTrang(k.querySelector('.bc-table-wrap'));
                return `${k.dataset.kenh || ''}: ${b.sap} · ${b.trang} · ${b.dong.map((d) => d[0]).join(' ; ')}`; }) }),
        /** Trang của một người, trừ phần sổ. */
        nguoi: () => {
            const phu = document.getElementById('ct-phu'), nhan = phu.querySelector('.bc-cn-phu'), chuPhu = phu.cloneNode(true),
                hd = document.getElementById('ct-hd');
            chuPhu.querySelectorAll('.bc-cn-phu').forEach((x) => x.remove());
            const tuoi = document.getElementById('ct-tuoi'), w = hd?.querySelector('.bc-table-wrap');
            return { ten: gonChu(document.getElementById('ct-ten').textContent), phu: gonChu(chuPhu.textContent), nhan: nhan ? chuNhan(nhan) : '',
                the: the(document.getElementById('ct-the')), ghi: [...document.querySelectorAll('#ct-ghi .bc-cn-ghi')].map((g) => gonChu(g.textContent)),
                tuoi: tuoi ? [...tuoi.querySelectorAll('.bc-kpi')].map((k) => [gonChu(k.querySelector('.bc-kpi-label').textContent),
                    `${k.querySelector('.bc-kpi-value').classList.contains('bc-txt-danger') ? '!'
                        : ''}${gonChu(k.querySelector('.bc-kpi-value').textContent)}`]) : null,
                muc: [...document.querySelectorAll('#ct-than .bc-section-title')].map((x) => gonChu(x.textContent)), bang: w ? moiTrang(w) : null,
                trong: trong(hd), cach: [...hd.querySelectorAll('.bc-cn-ghi')].map((g) => gonChu(g.textContent)).join(' ') };
        },
        so: (het = true) => {
            const el = document.getElementById('ct-so'), w = el?.querySelector('.bc-table-wrap'), sai = el?.querySelector('.bc-cn-sai');
            if (!el) return null;
            const o = (k) => el.querySelector(`[data-ngay="${k}"]`).value;
            const b = w ? (het ? moiTrang(w) : motTrang(w)) : null;
            return { ky: nutTab(el, 'ct-ky').filter((x) => x.chon && x.aria === 'true').map((x) => x.khoa).join(','), tu: o('from'), den: o('to'),
                sai: sai && sai.offsetParent ? gonChu(sai.textContent) : '', dai: [...el.querySelectorAll('.bc-cn-dai span')].map((s) => gonChu(s.textContent)),
                bang: b, trong: trong(el.querySelector('.bc-cn-so-than')), ghi: [...el.querySelectorAll('.bc-cn-ghi')].map((g) => gonChu(g.textContent)) };
        },
    };
    // Đếm số lần trang ghi lại lịch sử trình duyệt
    window.__ghi = 0;
    const goc = history.replaceState;
    history.replaceState = function (...a) { window.__ghi++; return goc.apply(this, a); };
}

// ─── Trình duyệt ─────────────────────────────────────────────────────────────
const trinhDuyet = await chromium.launch();
// Máy chủ thử chỉ có một luồng, mà Chrome hay mở sẵn kết nối rồi để không: nhiều trang cùng chạy thì nó đứng đợi một kết nối trống. Nên mọi lời gọi
// tới 127.0.0.1 đi qua bộ thử, xếp hàng từng hai cái một.
const choTai = [];
let dangTai = 0;
async function xepHang(viec) {
    while (dangTai >= 2) await new Promise((r) => { choTai.push(r); });
    dangTai++;
    try { return await viec(); } finally { dangTai--; choTai.shift()?.(); }
}
const lay = (route) => xepHang(async () => {
    const r = await route.fetch({ timeout: 20000, maxRedirects: 0 });
    return { status: r.status(), headers: r.headers(), body: await r.body() };
});
// Tệp tĩnh — js / css của app; phông chữ, biểu tượng, Chart.js trang tự tải ở ngoài: mỗi tệp chỉ tải một lần cho cả bộ thử, các trang sau lấy bản đã có.
const TEP = new Map();
const layTep = (route) => {
    const url = route.request().url();
    if (!TEP.has(url)) {
        TEP.set(url, (async () => {
            for (let lan = 0; lan < 3; lan++) {
                try { const r = await lay(route); if (r.status < 400) return r; } catch { /* mạng chập chờn: thử lại */ }
            }
            TEP.delete(url);
            return null;
        })());
    }
    return TEP.get(url);
};
/** Chỗ chặn chung của mọi trang: đặt trước, để chỗ chặn riêng của từng phép thử được hỏi trước. */
async function chanChung(ctx) {
    await ctx.route(/^http:\/\/127\.0\.0\.1[:/]/, async (route) => {
        try { await route.fulfill(await lay(route)); } catch { await route.abort().catch(() => {}); }   // trang đã đóng
    });
    await ctx.route(/^https?:\/\/(?!127\.0\.0\.1[:/])|^http:\/\/127\.0\.0\.1(:\d+)?\/(bc-)?assets\//, async (route) => {
        const r = await layTep(route);
        await (r ? route.fulfill(r) : route.abort()).catch(() => {});
    });
}

/** Mở một trang mới. vai: 'xem' | 'qt'; rong: bề ngang; truoc(page): đặt chỗ chặn API trước khi mở; chapNhan: mã HTTP lỗi mà nhóm cố tình gây ra. */
async function mo(K, { vai = 'xem', rong = 1366, cao, duong = '#/cong-no', truoc, chapNhan = [], dongHo = false, doi = true } = {}) {
    const hepMay = rong < 768;
    const ctx = await trinhDuyet.newContext({ viewport: { width: rong, height: cao || (hepMay ? 844 : 900) }, isMobile: hepMay, hasTouch: hepMay });
    ctx.setDefaultTimeout(20000);
    await chanChung(ctx);
    await ctx.addInitScript(caiDoc);
    const page = await ctx.newPage(), loi = [], goi = [], goc = vai === 'qt' ? quanTri : nguoiXem;
    page.on('pageerror', (e) => loi.push(`lỗi JS: ${e.message}`));
    page.on('console', (m) => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) loi.push(`console: ${m.text()}`); });
    page.on('response', (r) => { if (r.status() >= 400 && r.url().startsWith('http://127.0.0.1') &&
        !chapNhan.includes(r.status())) loi.push(`HTTP ${r.status()} ${r.url()}`); });
    page.on('request', (r) => {
        const m = /\/api\/method\/(bc\.api\.[\w.]+)/.exec(r.url());
        if (m && !r.headers()['x-thu']) goi.push([m[1], Object.fromEntries(new URLSearchParams(r.postData() || ''))]);
    });
    if (dongHo) await page.clock.install({ time: new Date('2026-10-27T10:30:00') });
    if (truoc) await truoc(page);
    await page.goto(`${goc}/bc${duong}`);
    const M = { K, page, ctx, loi, goc, goi, chapNhan };
    M.cua = (ten) => goi.filter(([m]) => m === ten).map(([, a]) => a);
    M.quen = () => { goi.length = 0; };
    if (doi) await xong(M);
    return M;
}
/** Lời gọi API của chính bộ thử, đi từ trang (có dấu riêng để không lẫn với lời gọi của màn). */
const api = async (page, ten, a = {}) => page.evaluate(async ([m, thanh]) => {
    const r = await fetch(`/api/method/${m}`, { method: 'POST', headers: { Accept: 'application/json', 'X-Thu': '1' }, body: new URLSearchParams(thanh) });
    const j = await r.json().catch(() => ({}));
    return { ma: r.status, tin: j.message };
}, [ten, a]);

/** Đợi màn vẽ xong: dòng trạng thái ở đầu trang. Trước khi bấm gì làm đổi màn thì xoá dòng đó bằng lam() để khỏi đọc nhầm của màn trước. */
const xong = (M) => M.page.waitForFunction(() => (document.getElementById('bc-header-status')?.textContent || '').startsWith('Hoàn thành'), null,
    { polling: 30 });
async function lam(M, viec) {
    await M.page.evaluate(() => { document.getElementById('bc-header-status').textContent = ''; });
    await viec();
    await xong(M);
}
const sang = (M, duong) => lam(M, () => M.page.evaluate((h) => { location.hash = h; }, duong));
const doc = (M, ham, ...a) => M.page.evaluate(([h, x]) => window.__cn[h](...x), [ham, a]);
async function dong2(M, ten) {
    const xss = await M.page.evaluate(() => window.__xss).catch(() => undefined);
    M.K.kiem(`${ten}: không lỗi JS, không lỗi HTTP, tên có thẻ HTML không chạy`, !M.loi.length && xss === undefined, [...M.loi, xss].join(' | '));
    await M.ctx.close();
}
const tim = async (M, chu) => {
    await M.page.fill('.bc-cn-tim', chu);
    await M.page.waitForFunction((q) => history.state?.bcCn?.q === q || (!q && !history.state?.bcCn?.q), chu, { polling: 30 });
};
const nutKenh = (M, k) => M.page.click(`[data-tabs="cn-kenh"] [data-tab-key="${k}"]`);
const nutLoc = (M, k) => M.page.click(`[data-tabs="cn-loc"] [data-tab-key="${k}"]`);
const cotDau = (M, khoi, khoa) => M.page.click(`${khoi} th[data-key="${khoa}"]`);

// ─── Dữ liệu thật của máy chủ, đọc một lần ───────────────────────────────────
const KY = ['90', 'thang', '12', 'het'];
const kyTu = (ky, homNay) => ({ thang: `${homNay.slice(0, 8)}01`, 90: lui(homNay, 90), 12: `${Number(homNay.slice(0, 4)) - 1}${homNay.slice(4)}`,
    het: '' }[ky]);
async function docDuLieu() {
    const ctx = await trinhDuyet.newContext();
    await chanChung(ctx);
    const p = await ctx.newPage(), D = { khach: {}, ncc: {} };
    await p.goto(`${quanTri}/bc#/cong-no`, { timeout: 60000 });   // hai lần mở này tải sẵn tệp tĩnh của cả hai địa chỉ
    await p.waitForSelector('.bc-cn-khoi', { timeout: 60000 });
    await p.goto(`${nguoiXem}/bc#/phai-tra`, { timeout: 60000 });
    await p.waitForSelector('.bc-cn-khoi', { timeout: 60000 });
    D.thu = (await api(p, PHAI_THU, { detail: 1 })).tin;
    D.tra = (await api(p, PHAI_TRA, { detail: 1 })).tin;
    D.thuCu = (await api(p, PHAI_THU)).tin;
    const homNay = D.thu.meta.as_of;
    const moi = async (vao, ma, mot1, so1, khoa, them = {}) => {
        const x = { d: (await api(p, mot1, { [khoa]: ma, ...them })).tin, so: {} };
        for (const ky of KY) x.so[ky] = (await api(p, so1, { [khoa]: ma, from_date: kyTu(ky, homNay), to_date: '' })).tin;
        vao[ma] = x;
    };
    for (const ma of new Set([...D.thu.customers, ...D.thu.advances].map((r) => r.customer_id).concat('ST-4', 'KH-0', 'TT-4'))) await moi(D.khach, ma,
        MOT_KHACH, SO_KHACH, 'customer', { v: 2 });
    for (const ma of new Set(D.tra.suppliers.map((r) => r.supplier_id).concat('NCC-0'))) await moi(D.ncc, ma, MOT_NCC, SO_NCC, 'supplier');
    await ctx.close();
    return D;
}

// ─── Số chờ: danh sách ───────────────────────────────────────────────────────
/** Tên (không dấu) có từ hai mã trở lên. */
function tenTrung(rows, ten, ma) {
    const m = new Map();
    rows.forEach((r) => { const t = boDau(r[ten]); m.set(t, (m.get(t) || new Set()).add(r[ma])); });
    return (r) => m.get(boDau(r[ten])).size > 1;
}
const LOC_KHACH = { 'dang-no': () => true, 'qua-han': (r) => r.overdue > 0.5, 'vuot-han-muc': (r) => r.over_limit };
const cotTuoi = (d) => d.meta.buckets.map((b) => b.label);
/** Các khối chờ của danh sách khách: loc, kenh ('' = mọi kênh), khop(r) khi đang tìm. */
function choKhach(d, { loc = 'dang-no', kenh = '', khop } = {}) {
    const trung = tenTrung([...d.customers, ...d.advances], 'customer', 'customer_id'), O = d.meta.buckets.map((b) => b.key);
    const nguon = loc === 'tra-truoc' ? d.advances : d.customers.filter(LOC_KHACH[loc]);
    const loai = KENH.filter(([k]) => !kenh || k === kenh).map(([k, ten]) => [k, ten,
        nguon.filter((r) => r.channel === k && (!khop || khop(r)))]).filter(([, , rows]) => rows.length);
    const tatCa = loai.flatMap(([, , rows]) => rows);
    const khoi = loai.map(([k, ten, rows]) => {
        const c = d.channels.find((x) => x.key === k), nhan = (r) => (trung(r) ? r.customer_id : '');
        if (loc === 'tra-truoc') {
            return { kenh: k, ten, dau: [`${so(rows.length)} khách`], ghi: [], bang: { cot: ['Khách hàng', 'Khách trả trước'], sap: 'Khách trả trước ▼',
                dong: rows.map((r) => [noi(r.customer, kep(nhan(r), r.chain, r.closed && '[đã ngừng·muted]')), tien(r.amount)]),
                cong: [`Cộng ${so(rows.length)} khách`, tien(cong(rows, (r) => r.amount))] } };
        }
        const hm = rows.some((r) => r.credit_limit), tron = loc === 'dang-no' && !khop, tong = (lay) => (tron ? lay(c) : cong(rows, lay));
        // Đầu khối: không lọc, không tìm thì là số của cả kênh; đang lọc, đang tìm thì là số của những khách đang liệt kê, như dòng cộng.
        const no1 = tong((r) => r.receivable), qua1 = tong((r) => r.overdue);
        return { kenh: k, ten, dau: [`Phải thu ${gon(no1)}`, doNeu(qua1, `Quá hạn ${gon(qua1)}${no1 > 0.5 ? ` (${ptram(qua1 / no1 * 100)})` : ''}`),
            tron ? `${so(c.overdue_customers)}/${so(c.customers)} khách quá hạn` : `${so(rows.length)} khách`],
        ghi: k === 'mt' && d.chains ? [`Nợ siêu thị là số dư sổ cái. Khách ở nhóm ${d.meta.mt.group} thì hoá đơn nào còn nợ lấy theo bảng kê `
            + 'thanh toán đã nạp, hạn trả theo số ngày Kế toán khai cho từng khách. Chưa rõ hạn là hoá đơn chưa khai hạn và phần sổ cái cao hơn bảng kê.'] : [],
        bang: { cot: ['Khách hàng', 'Phải thu', 'Quá hạn', 'Quá hạn xa nhất', ...cotTuoi(d), ...(hm ? ['Hạn mức'] : [])], sap: 'Phải thu ▼',
            dong: rows.map((r) => [noi(r.customer, kep(nhan(r), r.chain, r.closed && '[đã ngừng·muted]', r.over_limit && '[vượt hạn mức·danger]')), tien(r.receivable), oQuaHan(r.overdue), soNgay(r.max_days),
            ...O.map((b) => tienGach(r.buckets[b])), ...(hm ? [r.credit_limit ? tien(r.credit_limit) : '–'] : [])]),
            cong: [`Cộng ${so(rows.length)} khách`, tien(tong((r) => r.receivable)), tienGach(tong((r) => r.overdue)), '',
                ...O.map((b) => tienGach(tong((r) => r.buckets[b]))), ...(hm ? [''] : [])] } };
    });
    const no = cong(tatCa, (r) => r.receivable), qua = cong(tatCa, (r) => r.overdue);
    const tom = khoi.length < 2 ? null : loc === 'tra-truoc' ? `${so(tatCa.length)} khách trả trước ${gon(khop ? cong(tatCa, (r) => r.amount)
        : d.kpis.advances)}`
        : `${so(tatCa.length)} khách · phải thu ${gon(no)} · quá hạn ${gon(qua)}`;
    return { tom, khoi };
}
const noi = (ten, phu) => (phu ? `${ten} | ${phu}` : ten);
const LOC_NCC = { 'tat-ca': () => true, 'qua-han': (r) => r.overdue > 0.5, 'tra-truoc': (r) => r.outstanding < -0.5 };
const GHI_AM = 'Phải trả ghi số âm là mình đang trả trước. Tiền trả trước và hàng trả lại chưa trừ vào hoá đơn nào được xếp theo ngày chứng từ, '
    + 'nên một ô tuổi nợ có thể âm và tổng quá hạn đã trừ khoản đó.';
const GHI_SANG_THU = 'Khách hàng đã trả tiền trước: xem ở Phải thu, mục Trả trước.';
function choNcc(d, { loc = 'tat-ca', khop, moThu = true } = {}) {
    const trung = tenTrung(d.suppliers, 'supplier', 'supplier_id'), O = d.meta.buckets.map((b) => b.key);
    const rows = d.suppliers.filter((r) => LOC_NCC[loc](r) && (!khop || khop(r))), tron = loc === 'tat-ca' && !khop;
    const tong = (kenh, lay) => (tron ? kenh : cong(rows, lay));
    if (!rows.length) return { tom: null, khoi: [] };
    return { tom: null, khoi: [{ kenh: '', ten: '', dau: [],
        ghi: [d.suppliers.some((r) => O.some((b) => r.buckets[b] < -0.5)) && GHI_AM, moThu && GHI_SANG_THU].filter(Boolean),
        bang: { cot: ['Nhà cung cấp', 'Phải trả', 'Quá hạn', 'Quá hạn xa nhất', ...cotTuoi(d)], sap: 'Phải trả ▼',
            dong: rows.map((r) => [noi(r.supplier, kep(trung(r) && r.supplier_id, r.closed && '[đã ngừng·muted]')), tien(r.outstanding), oQuaHan(r.overdue),
                soNgay(r.max_days),
                ...O.map((b) => tienGach(r.buckets[b]))]),
            cong: [`Cộng ${so(rows.length)} nhà cung cấp`, tien(tong(d.ap.total, (r) => r.outstanding)), tienGach(tong(d.ap.overdue, (r) => r.overdue)), '',
                ...O.map((b) => tienGach(tong(d.ap.buckets[b], (r) => r.buckets[b])))] } }] };
}
/** Bỏ chú thích ở dòng tóm tắt (đọc ra "…{…}") và phần chỉ để dò trang trước khi so. */
function gonDs(x) {
    return { tom: x.tom ? x.tom.replace(/^!/, '').replace(/\{[^}]*\}/g, '') : null,
        khoi: x.khoi.map((k) => ({ kenh: k.kenh, ten: k.ten, dau: k.dau, ghi: k.ghi,
            bang: { cot: k.bang.cot, sap: k.bang.sap, dong: k.bang.dong, cong: k.bang.cong } })) };
}
const chiaTrang = (n, co1 = 10) => Array.from({ length: Math.ceil(n / co1) }, (_, i) => Math.min(co1, n - i * co1));
const chuTrang = (n, trang = 1, co1 = 10) => (n > co1 ? `Trang ${so(trang)}/${so(Math.ceil(n / co1))} · ${so(n)} dòng` : '');

// ─── Số chờ: trang của một người, sổ ─────────────────────────────────────────
const GACH = '–';
const oHan = (n) => (n === null || n === undefined ? GACH : n > 0 ? `!${so(n)} ngày` : n === 0 ? 'hạn hôm nay' : `còn ${so(-n)} ngày`);
/** Quá hạn nhiều ngày trước, chưa có hạn thì cuối; bằng nhau giữ thứ tự của máy chủ. */
const theoHan = (rows) => [...rows].sort((a, b) => (a.qua === null ? 1 : 0) - (b.qua === null ? 1 : 0) || (a.qua === null ? 0 : b.qua - a.qua));
const choTuoi = (d) => d.meta.buckets.map((b) => { const v = d.buckets[b.key];
    return [b.label, co(v) ? `${v > 0.5 && b.key !== 'current' && b.key !== 'unknown' ? '!' : ''}${dong(v)}` : GACH]; });
/** Bảng hoá đơn / chứng từ. rows: {so, loai?, ngay, han, qua, khong, tong, con, tra?, lai?}; cuoi: {so, tong?, con, tra?, lai?, khong?}. */
function choBang(rows, cuoi, hepMay, [cotTen, cotCon], ke) {
    const them = ke ? [['tra', 'đã trả', 'Đã trả'], ['lai', 'trả hàng', 'Trả hàng']] : [];
    const xep = theoHan(rows), chuHan = (r) => (r.han ? ngay(r.han) : r.khong ? GACH : 'chưa khai hạn');
    // có khoản không phải hoá đơn thì số còn nợ lớn hơn tổng hoá đơn: màn hẹp không ghi tổng ngay bên dưới
    const phuTien = (r) => [!r.khong && co(r.con - r.tong) && co(r.tong) && `tổng ${so(r.tong)}`,
        ...them.map(([k, chu]) => co(r[k]) && `${chu} ${so(r[k])}`)].filter(Boolean).map((x) => ` | ${x}`).join('');
    const chung = { sap: 'Quá hạn ▼', trang: chuTrang(rows.length), cacTrang: chiaTrang(rows.length) };
    if (hepMay) {
        return { ...chung, cot: [cotTen, cotCon, 'Quá hạn'], dong: xep.map((r) => [r.so + (r.phuHep ? ` | ${r.phuHep}` : ''), so(r.con) + phuTien(r),
            oHan(r.qua) + (r.han ? ` | hạn ${ngay(r.han)}` : r.khong ? '' : ' | chưa khai hạn')]),
            cong: [cuoi.so, so(cuoi.con) + ('tong' in cuoi ? phuTien(cuoi) : ''), ''] };
    }
    const tien1 = (v) => (co(v) ? so(v) : GACH);
    return { ...chung, cot: [cotTen, 'Ngày', 'Hạn', 'Quá hạn', 'Tổng hoá đơn', ...them.map(([, , nhan]) => nhan), cotCon],
        dong: xep.map((r) => [r.so + (r.phu ? ` | ${r.phu}` : ''), r.ngay ? ngay(r.ngay) : GACH, chuHan(r), oHan(r.qua), tien1(r.tong),
            ...them.map(([k]) => tien1(r[k])), so(r.con)]),
        cong: [cuoi.so, '', '', '', 'tong' in cuoi ? so(cuoi.tong) : '', ...them.map(([k]) => so(cuoi[k])), so(cuoi.con)] };
}
// Vì sao sổ cái của một siêu thị khác bảng kê của chuỗi.
const VI_CAO = ' Có thể do chuỗi đã trả mà bút toán chưa duyệt, nợ cũ hoặc nợ đầu kỳ không có trong bảng kê, hoặc tiền trả cho khách này ghi vào khách khác '
    + 'cùng chuỗi.';
const VI_THAP = ' Có thể do tiền đã ghi sổ mà bảng kê chưa nạp hoặc chưa khớp được hoá đơn, tiền chuỗi báo đã trả còn chờ Kế toán xác nhận, chiết khấu, phí '
    + 'chuỗi trừ, hàng trả lại chưa gắn hoá đơn hoặc thuộc hoá đơn đã trả đủ, hoặc tiền của khách khác cùng chuỗi ghi vào khách này.';
const TRA_LAI_NHIEU = 'Tiền trả lại khách nhiều hơn tiền khách trả, tính trên các phiếu chưa gắn hoá đơn: ';
const XEM_LECH_CHUOI = (chuoi) => `Xem từng khoản lệch của cả chuỗi: app Kế toán, mục Kênh MT, mở ${chuoi}, bấm Vì sao lệch.`;
const CACH_BOT = 'Nợ trên sổ cái ít hơn bảng kê: phần chênh đã bớt vào hoá đơn cũ nhất (hoá đơn nào chuỗi báo đã trả mà Kế toán chưa xác nhận thì bớt trước). '
    + 'Vì vậy có hoá đơn còn nợ ít hơn trên bảng kê, hoặc không có trong bảng này.';
const CHUA_KHAI = 'Hoá đơn chưa khai hạn thì chưa tính là quá hạn. Khai số ngày ở app Kế toán: mục Kênh MT, mở chuỗi, Công nợ đến hạn, bấm Khai hạn thanh toán.';
const HONG_KE_KHACH = 'Không đọc được bảng kê của chuỗi nên hạn trả và quá hạn ở trang này đang tính như các kênh khác, có thể khác ngày thường.';
const NO_SO_CAI = 'Nợ là số dư sổ cái. Tính từ bảng kê thanh toán đã nạp, như mục Kênh MT của app Kế toán, thì còn nợ ';
const LUAT_HAN = ' Hạn trả = ngày hoá đơn + số ngày Kế toán khai cho khách, chưa khai thì theo hạn trên hoá đơn nếu sau ngày hoá đơn.';
function choTrangKhach(d, hepMay) {
    const p = d.profile, ke = d.meta.basis === 'statement', han = d.credit_limit, vuot = d.over_limit ? d.gl_balance - han : 0, B = d.bills,
        cu = ke && !('statement' in d);   // máy chủ bản cũ: nợ là số trên bảng kê
    const hon = ke && !cu ? d.gl_balance - d.statement_open : 0, khac = hon >= 1000 ? 'cao' : hon <= -1000 ? 'thấp' : '';
    const khong = ke ? B.some((b) => b.ledger_only) : d.unknown > 0.5;
    const rows = B.map((b) => ({ so: b.name, phuHep: b.posting_date && ngay(b.posting_date), ngay: b.posting_date, han: b.due_date, qua: b.days,
        khong: b.ledger_only, tong: b.total, con: b.owed, tra: b.paid, lai: b.returned }));
    if (!ke && khong) rows.push({ so: 'Nợ không gắn được hoá đơn', khong: true, qua: null, con: d.unknown });
    const coTuoi = d.receivable > 0.5;
    return {
        ten: p.customer, phu: [p.customer !== p.customer_id && `Mã ${p.customer_id}`, `Kênh ${p.channel_label}`, p.chain, `đến ${ngay(d.meta.as_of)}`,
            'tiền gồm VAT'].filter(Boolean).join(' · '),
        nhan: kep(p.closed && '[đã ngừng·muted]', d.over_limit && '[vượt hạn mức·danger]'),
        the: [d.advance > 0.5 ? ['Khách đang trả trước', dong(d.advance), 'success', []] : ['Còn phải thu', dong(d.receivable), '', []],
            ['Quá hạn', dong(d.overdue), d.overdue > 0.5 ? 'danger' : '', [d.max_days > 0 && ['Xa nhất', `${so(d.max_days)} ngày`],
                ke && d.statement_overdue - d.overdue >= 1000 && ['Theo bảng kê', dong(d.statement_overdue)]].filter(Boolean)],
            ['Chưa rõ hạn', dong(d.unknown), '', !ke ? (d.unknown > 0.5 ? [['Không gắn được hoá đơn', '']] : [])
                : [['Hoá đơn chưa khai hạn', d.unknown - (d.above || 0)], ['Sổ cái cao hơn bảng kê', d.above || 0]].filter(([, v]) => v > 0.5)
                    .map(([chu, v]) => [chu, dong(v)])],
            ['Hạn mức', han ? dong(han) : 'Chưa đặt', d.over_limit ? 'danger' : '',
                vuot > 0.5 ? [['Đang vượt', dong(vuot)]] : han ? [['Đã dùng', ptram(Math.max(d.gl_balance, 0) / han * 100)]] : []]],
        ghi: [cu && `Nợ của khách này tính theo bảng kê thanh toán của chuỗi. Số dư trên sổ cái: ${dong(d.gl_balance)}.`,
        ke && !cu && `${NO_SO_CAI}${dong(d.statement)}, `
            + `${khac ? `sổ cái ${khac} hơn ${dong(Math.abs(hon))}` : 'khớp với sổ cái'}`
            + `${co(d.gl_later) ? ` (sổ cái ${d.gl_later < 0 ? 'đã trừ' : 'gồm cả'} ${dong(Math.abs(d.gl_later))} ghi ngày sau hôm nay)` : ''}.`
            + `${khac === 'cao' ? VI_CAO : khac ? VI_THAP : ''}`,
        khac && p.chain && XEM_LECH_CHUOI(p.chain),
        ke && !cu && d.unknown - d.above > 0.5 && CHUA_KHAI,
        d.meta.mt_error && HONG_KE_KHACH,
        d.unallocated > 0.5 && `Tiền khách đã trả mà chưa gắn vào hoá đơn nào: ${dong(d.unallocated)}`
            + `${cu ? '' : d.advance > 0.5 ? ', đã tính vào số trả trước ở trên' : ', đã trừ vào số còn phải thu ở trên'}.`,
        d.unallocated < -0.5 && `${TRA_LAI_NHIEU}${dong(-d.unallocated)}`
            + `${cu ? '' : d.advance > 0.5 ? ', đã trừ vào số trả trước ở trên' : ', đã cộng vào số còn phải thu ở trên'}.`].filter(Boolean),
        tuoi: coTuoi ? choTuoi(d) : null, muc: [coTuoi && 'Tuổi nợ, theo số ngày quá hạn', 'Hoá đơn còn nợ', 'Sổ chi tiết công nợ'].filter(Boolean),
        bang: rows.length ? choBang(rows, { so: khong ? 'Cộng' : `Cộng ${so(B.length)} hoá đơn`, khong, tong: cong(B, (b) => b.total), con: d.receivable,
            tra: cong(B, (b) => b.paid), lai: cong(B, (b) => b.returned) }, hepMay, ['Hoá đơn', 'Còn nợ'], ke) : null,
        trong: rows.length ? null : ke && !cu && d.statement >= 1000 ? ['Theo sổ cái thì không còn hoá đơn nào nợ',
            `Tính từ bảng kê thì còn ${dong(d.statement)} chưa thấy trả, nhưng các khoản ghi giảm nợ trên sổ cái đã đủ trừ hết nên không tính là nợ.`]
            : ['Không có hoá đơn nào còn nợ', ''],
        cach: !rows.length ? '' : khac === 'thấp' ? CACH_BOT + LUAT_HAN : ke && B.every((b) => b.ledger_only)
            ? 'Theo mục Kênh MT của app Kế toán thì không còn hoá đơn nào chưa trả, phần nợ này chỉ có trên sổ cái.'
            : ke ? `Còn nợ = tổng hoá đơn − đã trả − trả hàng, theo bảng kê thanh toán đã nạp.${khong ? ` Dòng Cộng có thêm ${dong(d.above)} sổ cái cao hơn bảng kê, `
                + 'không ứng với hoá đơn nào.' : ''}${LUAT_HAN}`
            : 'Theo sổ cái: tiền khách trả được trừ vào hoá đơn cũ nhất trước, nên số còn nợ của từng hoá đơn có thể khác phần Kế toán đã gắn tiền. '
                + `Hoá đơn không ghi hạn thì tính ${d.meta.due_days} ngày từ ngày hoá đơn.`
                + (khong ? ' Phần nợ không gắn được hoá đơn thường là số dư đầu kỳ hoặc bút toán: bấm Tất cả ở sổ bên dưới để xem.' : ''),
    };
}
const loaiCt = (c) => ({ advance: 'Trả trước', refund: 'Nhận lại tiền', entry: 'Bút toán' }[c.kind] || (c.total < 0 ? 'Trả hàng' : 'Hoá đơn mua'));
function choTrangNcc(d, hepMay) {
    const p = d.profile, am = d.docs.filter((c) => c.owed < 0), hoan = d.docs.filter((c) => c.kind === 'refund');
    // Tiền họ đã trả lại thì không còn là tiền mình trả trước.
    const tru = Math.max(0, -cong(am, (c) => c.owed) - cong(hoan, (c) => c.owed)), lui1 = -cong(am.filter((c) => c.days > 0), (c) => c.owed);
    // Khoản âm, tiền họ trả lại: không phải khoản mình trả trễ, hai cột hạn và quá hạn để trống.
    const rows = d.docs.map((c) => { const khong = c.owed < 0 || c.kind === 'refund', loai = loaiCt(c);
        return { so: c.voucher, phu: loai, phuHep: `${loai} · ${ngay(c.date)}`, ngay: c.date, han: khong ? null : c.due_date, khong,
            qua: khong ? null : c.days, tong: c.total, con: c.owed }; });
    return {
        ten: p.supplier, phu: [p.supplier !== p.supplier_id && `Mã ${p.supplier_id}`, `đến ${ngay(d.meta.as_of)}`, 'tiền gồm VAT'].filter(Boolean).join(' · '),
        nhan: p.closed ? '[đã ngừng·muted]' : '',
        the: [d.outstanding < -0.5 ? ['Mình đang trả trước', dong(-d.outstanding), 'success', []] : ['Còn phải trả', dong(d.outstanding), '', []],
            ['Quá hạn', dong(d.overdue), d.overdue > 0.5 ? 'danger' : '', d.max_days > 0 ? [['Xa nhất', `${so(d.max_days)} ngày`]] : []],
            ['Trả trước chưa trừ', dong(tru), '', [am.some((c) => c.kind === 'invoice') && ['Kể cả hàng trả lại', ''],
                hoan.length > 0 && ['Đã bớt tiền họ trả lại', '']].filter(Boolean)]],
        ghi: lui1 > 0.5 ? [`Số quá hạn đã trừ ${dong(lui1)} trả trước, hàng trả lại chưa trừ vào hoá đơn nào.`] : [],
        tuoi: rows.length ? choTuoi(d) : null,
        muc: [rows.length && 'Tuổi nợ, theo số ngày quá hạn', 'Chứng từ chưa tất toán', 'Sổ chi tiết công nợ'].filter(Boolean),
        bang: rows.length ? choBang(rows, { so: `Cộng ${so(rows.length)} chứng từ`, con: d.outstanding }, hepMay, ['Chứng từ', 'Còn phải trả'], false) : null,
        trong: rows.length ? null : ['Không còn chứng từ nào chưa tất toán', ''],
        cach: [am.length > 0 &&
            'Số âm là tiền đã trả trước hoặc hàng trả lại chưa trừ vào hoá đơn nào. Khoản đó xếp vào ô tuổi nợ theo ngày chứng từ, nên một ô có thể âm.',
        hoan.length > 0 && 'Tiền nhà cung cấp trả lại xếp vào ô tuổi nợ theo ngày chứng từ.',
        rows.some((r) => !r.han && !r.khong) && 'Chứng từ không ghi hạn thì đếm số ngày từ ngày chứng từ.'].filter(Boolean).join(' '),
    };
}
const LOAI = {
    khach: { opening: 'Số dư đầu', invoice: 'Hoá đơn', return: 'Trả hàng', payment: 'Khách trả tiền', refund: 'Trả lại tiền khách', entry: 'Bút toán' },
    ncc: { opening: 'Số dư đầu', invoice: 'Hoá đơn mua', return: 'Trả hàng', payment: 'Trả tiền', refund: 'Nhận lại tiền', entry: 'Bút toán' },
};
/** Sổ chờ trên màn. ai: 'khach' | 'ncc'; ky: nút kỳ đang chọn; tu, den: hai ô ngày. */
function choSo(r, ai, { ky = '90', tu = '', den = '', sai = '' } = {}) {
    const [tang, giam] = ai === 'khach' ? ['debit', 'credit'] : ['credit', 'debit'], nhanCon = ai === 'khach' ? 'Còn nợ' : 'Còn phải trả',
        o = (v) => (co(v) ? so(v) : GACH);
    const traTruoc = (v) => (ai === 'khach' ? (v < 0 ? `khách đang trả trước ${dong(-v)}` : `khách nợ ${dong(v)}`) : v < 0
        ? `mình đang trả trước ${dong(-v)}` : `còn phải trả ${dong(v)}`);
    return { ky, tu, den, sai, dai: [`Dư đầu kỳ ${so(r.opening)}`, `+ tăng ${so(r[tang])}`, `− giảm ${so(r[giam])}`,
        `= ${nhanCon.toLowerCase()}${r.to_date ? ` đến ${ngay(r.to_date)}` : ''} ${so(r.closing)}`],
    bang: r.rows.length ? { cot: ['Ngày', 'Tăng', 'Giảm', nhanCon], sap: '', cong: null, trang: chuTrang(r.rows.length, 1, 20),
        cacTrang: chiaTrang(r.rows.length, 20),
        dong: r.rows.map((x) => [`${ngay(x.date)} ${LOAI[ai][x.kind]} ${x.voucher}`, o(x[tang]), o(x[giam]), so(x.balance)]) } : null,
    trong: r.rows.length ? null : ['Không có phát sinh trong kỳ này', co(r.opening) ? 'Số dư có từ trước kỳ này. Bấm Tất cả để xem.' : ''],
    ghi: [r.more && `Kỳ này có nhiều chứng từ: chỉ liệt kê ${so(r.rows.length)} chứng từ mới nhất, `
            + `còn ${so(r.more.count)} chứng từ cũ hơn. Trước đó ${traTruoc(r.more.balance)}.`,
        [r.opening, r.closing, ...r.rows.map((x) => x.balance)].some((v) => v < -0.5) &&
            (ai === 'khach' ? 'Số âm: khách đang trả trước.' : 'Số âm: mình đang trả trước.')].filter(Boolean) };
}
/** Tự cộng lại sổ từ chính các con số đọc trên màn: dư đầu + tăng − giảm = cuối, từng dòng cũng vậy. '' = khớp. */
function congLaiSo(s, more) {
    const n = (chu) => (chu === GACH ? 0 : Number(chu.replace(/\./g, '').replace('−', '-'))), cuoi = (chu) => n(chu.split(' ').pop());
    const [dau, tang, giam, con] = s.dai.map(cuoi);
    if (dau + tang - giam !== con) return `dải: ${s.dai.join(' ')}`;
    const dongs = s.bang?.dong || [];
    let du = con;
    for (const d of dongs) {
        if (n(d[3]) !== du) return `dòng ${d.join(' ')}: số dư phải là ${so(du)}`;
        du -= n(d[1]) - n(d[2]);
    }
    return more || !dongs.length || du === dau ? '' : `trước dòng cũ nhất còn ${so(du)} ≠ dư đầu ${so(dau)}`;
}

const D = await docDuLieu();
const HOM_NAY = D.thu.meta.as_of;
const tuMacDinh = lui(HOM_NAY, 90);
const lienKhach = (ma) => `#/cong-no?khach=${encodeURIComponent(ma)}`, lienNcc = (ma) => `#/phai-tra?ncc=${encodeURIComponent(ma)}`;
const NHOM = {};

// ─── ds: #/cong-no, các khối cũ + danh sách từng khách ───────────────────────
const XEM_LECH = 'Xem từng khoản lệch: app Kế toán, mục Kênh MT, mở từng chuỗi, bấm Vì sao lệch. Khách chưa khai chuỗi thì không có ở đó.';
/** Khối "Đối chiếu với sổ cái" đọc trên màn: { dong: [[chữ, số]], ghi: [câu] }; null: không có khối. */
const docSoCai = (page) => page.evaluate(() => {
    const o = document.getElementById('cn-so-cai'), g = (x) => x.replace(/\s+/g, ' ').trim();
    return o.children.length ? { dong: [...o.querySelectorAll('tr')].map((r) => [...r.children].map((x) => g(x.textContent))),
        ghi: o.querySelector('.bc-cn-ghi').innerText.split('\n').map(g).filter(Boolean) } : null;
});
/** Cộng các số trên màn từ trên xuống có ra dòng cuối không; mỗi số đã làm tròn đến đồng nên cho lệch chừng ấy. */
const congRa = ({ dong: d }) => { const n = d.map(([, x]) => Number(x.replace(/[.₫+ ]/g, '')));
    return Math.abs(n.slice(0, -1).reduce((a, b) => a + b, 0) - n[n.length - 1]) <= d.length; };
// Siêu thị theo chuỗi: sổ cái đặt cạnh bảng kê của chuỗi.
const COT_CHUOI = ['Chuỗi', 'Phải thu', 'Quá hạn', 'Chưa rõ hạn', 'Theo bảng kê', 'Sổ cái − bảng kê'];
const GHI_CHUOI = 'Phải thu là tổng số dư sổ cái của các khách đang nợ trong chuỗi. Theo bảng kê là số chuỗi còn nợ tính từ bảng kê thanh toán đã nạp, như mục '
    + 'Kênh MT của app Kế toán, để đối chiếu.';
const CHUOI_CAO = (nhom) => 'Sổ cái cao hơn có thể do chuỗi đã trả mà bút toán chưa duyệt, nợ cũ hoặc nợ đầu kỳ không có trong bảng kê, hoặc khách không ở nhóm '
    + `${nhom} nên bảng kê không có.`;
const CHUOI_THAP = 'Sổ cái thấp hơn có thể do tiền đã ghi sổ mà bảng kê chưa nạp hoặc chưa khớp được hoá đơn, chiết khấu, phí chuỗi trừ, hàng trả lại chưa gắn '
    + 'hoá đơn hoặc thuộc hoá đơn đã trả đủ.';
const BU_NHAU = 'Khách cao hơn và khách thấp hơn bù nhau ở cột cuối, vd tiền chuỗi trả chung ghi cả vào một khách.';
const CHUA_CO_KE = 'Hệ thống Kế toán chưa có bảng kê thanh toán của chuỗi. Tuổi nợ của siêu thị đang tính như các kênh khác.',
    HONG_KE = 'Không đọc được bảng kê chuỗi, lỗi đã được ghi lại cho người quản trị. Tuổi nợ của siêu thị đang tính như các kênh khác.';
const docChuoi = async (M) => {
    const b = await doc(M, 'bang', '#cn-mt .bc-table-wrap');
    return { trong: (await M.page.evaluate(() => window.__cn.trong(document.getElementById('cn-mt'))))?.[0] || '',
        canh: await M.page.$$eval('#cn-mt .bc-alert', (e) => e.flatMap((x) => x.innerText.split('\n').map((c) => c.replace(/\s+/g, ' ').trim()))),
        bang: b && { cot: b.cot, sap: b.sap, dong: b.dong, cong: b.cong },
        ghi: await M.page.$$eval('#cn-mt .bc-cn-ghi', (e) => e.map((x) => x.textContent.replace(/\s+/g, ' ').trim())) };
};
function choChuoi(d) {
    const c = d.chains, lon = (v) => Math.abs(v) >= 1000, o = (v, hien = tien) => (lon(v) ? hien(v) : GACH);
    if (d.mt) return { trong: CHUA_CAP_NHAT, canh: [], bang: null, ghi: [] };
    if (!c) return { trong: '', canh: [d.meta.mt.error ? HONG_KE : CHUA_CO_KE], bang: null, ghi: [] };
    const phu = (...cac) => cac.filter(([, v]) => lon(v)).map(([chu, v]) => ` | ${chu} ${gon(v)}`).join('');
    const hang = (ten, tong) => {
        const [thu, qua, han, hon, truoc, den, ke, quaKe, chuaSo] = ['receivable', 'overdue', 'unknown', 'above', 'advance', 'balance', 'statement',
            'statement_overdue', 'einv_pending'].map(tong), hieu = den - ke, sau = thu - truoc - den;   // sau: phần ghi ngày sau hôm nay
        return [ten, tien(thu) + phu(['chưa trừ khách trả trước', truoc], [`${sau < 0 ? 'đã trừ' : 'gồm'} phần ghi ngày sau`, Math.abs(sau)]), o(qua, (v) => `!${tien(v)}`),
            o(han) + phu(['chưa khai hạn', han - hon], ['sổ cái cao hơn bảng kê', hon]), o(ke) + phu(['chưa có số HĐĐT', chuaSo], ['quá hạn', quaKe - qua >= 1000 ? quaKe : 0]),
            o(hieu, (v) => (v > 0 ? '+' : '') + tien(v)) + (lon(hieu) && hieu * sau < 0 ? phu([`chưa ${sau < 0 ? 'trừ' : 'kể'} phần ghi ngày sau`, Math.abs(sau)]) : '')];
    };
    // Phần cao hơn của các khách nhiều hơn phần cao hơn của cả chuỗi: có khách khác trong chuỗi thấp hơn
    const bu = [...c.rows, Object.fromEntries(['receivable', 'advance', 'statement', 'above'].map((k) => [k, cong(c.rows, (r) => r[k])]))]
        .some((r) => r.above - Math.max(r.receivable - r.advance - r.statement, 0) >= 1000);
    // Chênh chỉ vì phiếu trừ nợ ghi ngày sau thì không kể lý do, vẫn chỉ chỗ xem.
    const chenh = c.rows.map((r) => Math.min(r.balance, r.receivable - r.advance) - r.statement), lech1 = c.rows.some((r) => lon(r.balance - r.statement));
    const cao = c.rows.some((r) => lon(r.above)) || chenh.some((v) => v >= 1000), thap = bu || chenh.some((v) => v <= -1000);
    const rows = [...c.rows].sort((a, b) => b.receivable - a.receivable);
    return { trong: rows.length ? '' : 'Siêu thị không còn nợ',
        canh: [c.orphan_return_count > 0 && `${so(c.orphan_return_count)} hoá đơn trả hàng của siêu thị (${gon(c.orphan_return_amount)}) chưa gắn hoá đơn gốc: `
            + 'sổ cái đã trừ, cột Theo bảng kê chưa trừ.',
        lon(c.pending_review) && `${gon(c.pending_review)} chuỗi báo đã trả còn chờ Kế toán xác nhận: cột Theo bảng kê chưa trừ, sổ cái trừ khi bút toán được `
            + 'duyệt.'].filter(Boolean),
        bang: rows.length ? { cot: COT_CHUOI, sap: 'Phải thu ▼', dong: rows.map((r) => hang(r.chain, (k) => r[k] || 0)),
            cong: hang('Tổng', (k) => cong(rows, (r) => r[k])) } : null,
        ghi: [GHI_CHUOI, cao && CHUOI_CAO(d.meta.mt.group), thap && CHUOI_THAP, bu && BU_NHAU, (cao || thap || lech1) && XEM_LECH].filter(Boolean) };
}
/** Ô Cần lưu ý khi trả lại khách nhiều hơn thu: đổi nhãn, ghi phần nhiều hơn; không in số âm trơ, không in "-0". */
async function kiemChuaGan(K) {
    await Promise.all([[-7e6, 1366], [-7e6, 390], [0, 1366], [-0.3, 390]].map(async ([v, rong]) => {
        const sua = (t) => ({ ...t, kpis: { ...t.kpis, unallocated: v } }), ten = `tiền chưa gắn hoá đơn ${v} đồng, ${rong}px`;
        const M = await mo(K, { rong, truoc: suaApi(PHAI_THU, sua) }), o = (await M.page.evaluate(() => window.__cn.the(document.getElementById('cn-kpis'))))[3];
        K.bang(`${ten}: số viết tay`, o[3].at(-1), v < -1 ? ['Trả lại khách nhiều hơn thu, chưa gắn HĐ', '7 tr'] : ['Tiền trả chưa gắn HĐ', '0']);
        K.bang(`${ten}: nhãn và số nằm gọn trong thẻ`, await M.page.$$eval('#cn-kpis .bc-stat:last-child .bc-stat-row > *', (es) => es.filter((e) => {
            const r = e.getBoundingClientRect(), the = e.closest('.bc-stat').getBoundingClientRect();
            return !r.width || r.left < the.left || r.right > the.right || r.bottom > the.bottom; }).map((e) => e.textContent)), []);
        await dong2(M, ten);
    }));
}
async function kiemKhoiCu(M, d, ten) {
    const { K, page } = M, k = d.kpis, O = d.meta.buckets, hetNo = d.mt && d.customers ? k.over_limit - d.customers.filter((r) => r.over_limit).length : 0,
        hon = cong(d.chains?.rows || [], (c) => c.above), coSoCai = !!d.ledger && !d.mt;
    K.bang(`${ten}: các mục đúng thứ tự`, await page.$$eval('#bc-view .bc-section-title', (e) => e.map((x) => x.textContent.trim())),
        [...(coSoCai ? ['Đối chiếu với sổ cái'] : []), 'Tuổi nợ theo kênh', 'Công nợ từng khách hàng', 'Khách quá hạn nhiều nhất', 'Siêu thị (MT) theo chuỗi']);
    K.kiem(`${ten}: đầu trang ghi ngày, công ty`, (await page.textContent('#cn-sub')) === `Số liệu ngày ${ngay(HOM_NAY)} · tiền gồm VAT · ${d.meta.company}`
        + (d.mt ? ' · siêu thị còn tính theo bảng kê' : ''), await page.textContent('#cn-sub'));
    K.bang(`${ten}: bốn ô số`, await page.evaluate(() => window.__cn.the(document.getElementById('cn-kpis'))), [
        ['Phải thu', gon(k.receivable), '', [['Khách trả trước', gon(k.advances)], ['Còn phải thu ròng', gon(k.net)]]],
        ['Quá hạn', gon(k.overdue), 'danger', [['Tỷ lệ', ptram(k.overdue_pct)], ['Số khách quá hạn', so(k.overdue_customers)],
            ['Chưa rõ hạn', gon(k.unknown)], ...(hon >= 1000 ? [['Trong đó sổ cái siêu thị cao hơn bảng kê', gon(hon)]] : [])]],
        [`DSO ${k.dso.window_days} ngày`, `${String(k.dso.dso).replace('.', ',')} ngày`, 'warning',
            [['Nợ trên sổ cái', gon(k.dso.debt)], ['Doanh thu gồm VAT', gon(k.dso.revenue)]]],
        ['Cần lưu ý', `${so(k.over_limit)} khách vượt hạn mức`, '', [...(hetNo ? [['Gồm siêu thị hết nợ theo bảng kê', so(hetNo)]] : []),
            k.unallocated < -0.5 ? ['Trả lại khách nhiều hơn thu, chưa gắn HĐ', gon(-k.unallocated)] : ['Tiền trả chưa gắn HĐ', gon(k.unallocated)]]]]);
    const sc = await docSoCai(page);
    if (coSoCai) K.kiem(`${ten}: đối chiếu với sổ cái, cộng các số trên màn ra đúng số dư, không còn khoản chưa rõ`, congRa(sc) && !sc.dong.some(([t]) => t === 'Khoản chưa rõ'), J(sc));
    else K.bang(`${ten}: máy chủ bản cũ thì không có khối đối chiếu với sổ cái`, sc, null);
    const tong = (b) => cong(d.channels, (c) => c.buckets[b]);
    const aging = await doc(M, 'bang', '#cn-aging .bc-table-wrap');
    K.bang(`${ten}: bảng tuổi nợ theo kênh`, { cot: aging.cot, dong: aging.dong, cong: aging.cong }, {
        cot: ['Kênh', 'Phải thu', ...cotTuoi(d), 'Khách nợ / quá hạn'],
        dong: d.channels.map((c) => [c.label, tien(c.receivable), ...O.map((b) => (c.buckets[b.key] ? tien(c.buckets[b.key]) : GACH)),
            `${c.overdue_customers ? '!' : ''}${so(c.customers)} / ${so(c.overdue_customers)}`]),
        cong: ['Tổng', tien(k.receivable), ...O.map((b) => (tong(b.key) ? tien(tong(b.key)) : GACH)),
            `${so(cong(d.channels, (c) => c.customers))} / ${so(k.overdue_customers)}`] });
    const ve = await page.evaluate(() => { const c = window.Chart?.getChart(document.getElementById('cn-chart'));
        return c && { nhan: c.data.labels, day: c.data.datasets.map((x) => [x.label, x.data]), to: [c.width > 200, c.height > 100] }; });
    const coNo = d.channels.filter((c) => c.receivable > 0);
    K.bang(`${ten}: biểu đồ tuổi nợ = bảng`, ve, { nhan: coNo.map((c) => c.label), day: O.map((b) => [b.label, coNo.map((c) => c.buckets[b.key] || 0)]),
        to: [true, true] });
    // Máy chủ bản cũ không đưa siêu thị tính theo bảng kê vào top_overdue, màn lấy từ danh sách nên có đủ
    const top = await doc(M, 'bang', '#cn-top .bc-table-wrap'), nhat = !(d.mt && d.customers) ? d.top_overdue : d.customers.filter((r) => r.overdue > 0.5)
        .sort((a, b) => b.overdue - a.overdue || b.receivable - a.receivable).map((r) => ({ ...r, channel: TEN_KENH[r.channel], unknown: r.buckets.unknown }));
    K.bang(`${ten}: mười khách quá hạn nhiều nhất, kể cả siêu thị`, { cot: top.cot, sap: top.sap, dong: top.dong }, {
        cot: ['Khách hàng', 'Kênh', 'Phải thu', 'Quá hạn', 'Quá hạn xa nhất', 'Chưa rõ hạn'], sap: 'Quá hạn ▼',
        dong: nhat.slice(0, 10).map((r) => [r.customer, r.channel, tien(r.receivable), `!${tien(r.overdue)}`, `${so(r.max_days)} ngày`,
            r.unknown ? tien(r.unknown) : GACH]) });
    K.bang(`${ten}: siêu thị theo chuỗi, bảng, dòng tổng, câu báo, ghi chú`, await docChuoi(M), choChuoi(d));
    K.bang(`${ten}: ghi chú cách tính ở cuối`, (await page.textContent('#cn-basis')).replace(/\s+/g, ' ').trim(),
        `ⓘ ${d.mt ? 'Ngoài siêu thị, nợ' : 'Nợ'} của từng khách là số dư sổ cái, như danh sách công nợ của Kế toán. Tiền khách trả được trừ vào hoá đơn cũ nhất `
        + `trước; hạn = hạn trên hoá đơn, trống thì ngày hoá đơn + ${d.meta.due_days} ngày. `
        + `${d.chains ? `Siêu thị (nhóm ${d.meta.mt.group}) thì hoá đơn nào còn nợ lấy theo bảng kê thanh toán đã nạp, hạn = ngày hoá đơn + số ngày Kế toán khai cho khách, `
            + 'chưa khai thì hạn trên hoá đơn nếu sau ngày hoá đơn. ' : ''}Phần nợ không gắn được hoá đơn `
        + `(vd nợ đầu kỳ ghi bằng bút toán)${d.chains ? ' và hoá đơn siêu thị chưa có hạn' : ''}` + ' để ở cột "Chưa rõ hạn". Kênh theo nhóm khách hiện tại. DSO tính như Kế toán: nợ sổ cái toàn công ty / doanh thu gồm VAT.');
}
/**
 * Câu trả lời của máy chủ bản cũ (tệp mới đã lên mà chưa khởi động lại), dựng từ câu trả lời của bản này: nợ siêu thị là số trên bảng kê, có mt, không có
 * chains; siêu thị hết nợ trên bảng kê thì không có trong danh sách mà vẫn được đếm ở khách vượt hạn mức.
 */
function banCu(t) {
    const { chains: c, ...d } = JSON.parse(J(t)), hon = cong(c.rows, (r) => r.above), mt = d.channels.find((x) => x.key === 'mt'), tru = (o, k) => { o[k] -= hon; };
    d.customers = d.customers.map((r) => { const ke = D.khach[r.customer_id].d;
        if (ke.meta.basis !== 'statement') return r;
        return { ...r, basis: 'statement', receivable: ke.statement, buckets: { ...r.buckets, unknown: r.buckets.unknown - ke.above } };
    }).filter((r) => r.receivable > 0.5).sort((a, b) => b.receivable - a.receivable);
    ['receivable', 'net', 'unknown'].forEach((k) => tru(d.kpis, k));
    d.kpis.overdue_pct = Math.round(d.kpis.overdue / d.kpis.receivable * 1000) / 10;
    tru(mt, 'receivable');
    tru(mt.buckets, 'unknown');
    mt.customers = d.customers.filter((r) => r.channel === 'mt').length;
    d.top_overdue = d.top_overdue.filter((r) => r.channel !== 'MT').slice(0, 10);
    const tong = cong(c.rows, (r) => r.statement), so1 = cong(c.rows, (r) => r.balance);
    d.mt = { total: tong, overdue: cong(c.rows, (r) => r.statement_overdue), pending_review: 0, orphan_return_count: 0, orphan_return_amount: 0,
        einv_known: true, chains: c.rows.filter((r) => r.statement).map((r) => ({ chain: r.chain, amount: r.statement, overdue: r.statement_overdue, count: 3,
            unknown_term: 0, einv_pending: r.einv_pending })) };
    d.meta.mt = { source: 'statement', basis: 'Cách tính bản cũ.', error: null, group: 'MT', gl_total: so1 };
    Object.assign(d.ledger, { mt: so1, mt_later: 0 });
    return d;
}
/** Bảng siêu thị theo chuỗi ở các cảnh seed không có: chỗ khác thường viết tay, cả khối còn phải khớp với choChuoi. */
async function kiemChuoi(K, d) {
    const tr = 1e6, A = (them) => (t) => { Object.assign(t.chains.rows.find((r) => r.chain === 'Chuỗi thử A'), them); };
    const HON = ['Trong đó sổ cái siêu thị cao hơn bảng kê', '43 tr'], dongA = (x) => x.bang.dong[0];
    await Promise.all([
        ['có khách trả trước, có hoá đơn ghi ngày sau', A({ advance: 12 * tr, balance: 280.6 * tr }), (x, o) => [dongA(x)[1], dongA(x)[5], x.bang.cong[1], o[3]],
            ['298 tr{297.600.000 ₫} | chưa trừ khách trả trước 12 tr | gồm phần ghi ngày sau 5 tr', '+26 tr{26.000.000 ₫}',
                '365 tr{364.600.000 ₫} | chưa trừ khách trả trước 12 tr | gồm phần ghi ngày sau 5 tr', HON]],
        ['phiếu thu ghi ngày sau', A({ balance: 302.6 * tr }), (x) => [dongA(x)[1], dongA(x)[5], x.ghi],
            ['298 tr{297.600.000 ₫} | đã trừ phần ghi ngày sau 5 tr', '+48 tr{48.000.000 ₫} | chưa trừ phần ghi ngày sau 5 tr', [GHI_CHUOI, CHUOI_CAO('MT'), XEM_LECH]]],
        ['phiếu thu ghi ngày sau mà bảng kê đã trừ', (t) => { t.chains.rows = t.chains.rows.filter((r) => r.statement);
            A({ receivable: 254.6 * tr, balance: 259.6 * tr, unknown: 15 * tr, above: 0 })(t); }, (x) => [dongA(x)[1], dongA(x)[5], x.ghi],
        ['255 tr{254.600.000 ₫} | đã trừ phần ghi ngày sau 5 tr', '+5 tr{5.000.000 ₫} | chưa trừ phần ghi ngày sau 5 tr', [GHI_CHUOI, XEM_LECH]]],
        ['hoá đơn ghi ngày sau nhiều hơn phần chênh', A({ balance: 244.6 * tr }), (x) => [dongA(x)[1], dongA(x)[5]],
            ['298 tr{297.600.000 ₫} | gồm phần ghi ngày sau 53 tr', '-10 tr{-10.000.000 ₫} | chưa kể phần ghi ngày sau 53 tr']],
        ['chuỗi khớp vì khách cao hơn, khách thấp hơn bù nhau', (t) => { t.chains.rows = t.chains.rows.filter((r) => r.statement);
            A({ receivable: 254.6 * tr, balance: 254.6 * tr, unknown: 35 * tr, above: 20 * tr })(t); }, (x) => [dongA(x)[3], dongA(x)[5], x.ghi],
        ['35 tr{35.000.000 ₫} | chưa khai hạn 15 tr | sổ cái cao hơn bảng kê 20 tr', '–', [GHI_CHUOI, CHUOI_CAO('MT'), CHUOI_THAP, BU_NHAU, XEM_LECH]]],
        ['một chuỗi cao hơn 43, một chuỗi thấp hơn 9: bù nhau ở dòng tổng', (t) => { Object.assign(t.chains.rows.find((r) => r.chain === 'Chuỗi thử B'),
            { receivable: 29 * tr, balance: 29 * tr, unknown: 29 * tr }); t.chains.rows = t.chains.rows.filter((r) => r.statement); },
        (x) => [x.bang.dong.map((r) => r[5]), x.bang.cong[5], x.ghi.includes(BU_NHAU)], [['+43 tr{43.000.000 ₫}', '-9 tr{-9.000.000 ₫}'], '+34 tr{34.000.000 ₫}', true]],
        ['nhóm siêu thị có tên khác, có thẻ HTML', (t) => { t.meta.mt.group = 'MT <i>x'; }, (x, o, cuoi) => [x.ghi[1].endsWith('khách không ở nhóm MT <i>x nên bảng kê không có.'),
            x.ghi.length, cuoi.includes('Siêu thị (nhóm MT <i>x) thì')], [true, 3, true]],
        ['bảng kê quá hạn nhiều hơn sổ cái', A({ overdue: 150 * tr, statement_overdue: 190 * tr }), (x) => [dongA(x)[2], dongA(x)[4]],
            ['!150 tr{150.000.000 ₫}', '255 tr{254.600.000 ₫} | chưa có số HĐĐT 255 tr | quá hạn 190 tr']],
        ['sổ cái thấp hơn bảng kê', A({ receivable: 234.6 * tr, balance: 234.6 * tr, unknown: 0, above: 0 }), (x, o) => [dongA(x)[3], dongA(x)[5], x.bang.cong[5], o.length, x.ghi],
            ['–', '-20 tr{-20.000.000 ₫}', '+9 tr{9.000.000 ₫}', 3, [GHI_CHUOI, CHUOI_CAO('MT'), CHUOI_THAP, XEM_LECH]]],
        ['hoá đơn điện tử không có số để so', (t) => { t.chains.einv_known = false; t.chains.rows.forEach((r) => { delete r.einv_pending; }); }, (x) => [dongA(x)[4], x.bang.cong[4]],
            ['255 tr{254.600.000 ₫}', '293 tr{292.600.000 ₫}']],
        ['có hàng trả lại chưa gắn hoá đơn, có tiền chờ xác nhận', (t) => { Object.assign(t.chains, { orphan_return_count: 3, orphan_return_amount: 4.2 * tr, pending_review: 17 * tr }); },
            (x) => x.canh, ['3 hoá đơn trả hàng của siêu thị (4,2 tr) chưa gắn hoá đơn gốc: sổ cái đã trừ, cột Theo bảng kê chưa trừ.',
                '17 tr chuỗi báo đã trả còn chờ Kế toán xác nhận: cột Theo bảng kê chưa trừ, sổ cái trừ khi bút toán được duyệt.']],
        ['mọi chuỗi khớp, lệch 900 đồng do làm tròn', (t) => { t.chains.rows = t.chains.rows.filter((r) => r.statement).map((r) =>
            ({ ...r, receivable: r.statement + 900, balance: r.statement + 900, unknown: r.unknown - r.above, above: 0 })); }, (x, o) => [x.bang.dong.map((r) => r[5]), x.ghi, o.length],
        [['–', '–'], [GHI_CHUOI], 3]],
        ['không siêu thị nào còn nợ', (t) => { t.chains.rows = []; }, (x) => [x.trong, x.bang, x.ghi], ['Siêu thị không còn nợ', null, [GHI_CHUOI]]],
        ['không đọc được bảng kê', (t) => { t.chains = null; t.meta.mt.error = 'x'; }, (x, o, cuoi) => [x.canh, x.ghi, o.length, cuoi.includes('bảng kê')], [[HONG_KE], [], 3, false]],
        ['tên chuỗi có thẻ HTML', A({ chain: TEN_HTML }), (x) => dongA(x)[0], TEN_HTML],
    ].map(async ([ten, sua, layRa, cho], i) => {
        const rong = i % 2 ? 1366 : 390, t = JSON.parse(J(d));
        sua(t);
        const M = await mo(K, { rong, truoc: suaApi(PHAI_THU, (x) => { sua(x); return x; }) }), thay = await docChuoi(M),
            oQua = (await M.page.evaluate(() => window.__cn.the(document.getElementById('cn-kpis'))))[1][3];
        K.bang(`siêu thị theo chuỗi, ${ten} ${rong}px: mọi ô, câu báo, ghi chú`, thay, choChuoi(t));
        K.bang(`siêu thị theo chuỗi, ${ten}: số viết tay`, layRa(thay, oQua, await M.page.textContent('#cn-basis')), cho);
        const ghiMt = (x) => x.khoi.find((k) => k.kenh === 'mt')?.ghi;
        K.bang(`siêu thị theo chuỗi, ${ten}: ghi chú dưới nhóm siêu thị ở danh sách khách`, ghiMt(await doc(M, 'ds', '#cn-khach', true)), ghiMt(choKhach(t)));
        await dong2(M, `siêu thị theo chuỗi, ${ten}`);
    }));
    const M = await mo(K, {}), thuTu = [];
    for (const cot of ['chain', 'lech', 'lech', 'overdue', 'statement']) {
        await cotDau(M, '#cn-mt', cot);
        const b = await doc(M, 'bang', '#cn-mt .bc-table-wrap');
        thuTu.push([b.sap, ...b.dong.map((r) => r[0].split(' ').pop())]);
    }
    K.bang('siêu thị theo chuỗi: bấm tên cột thì sắp theo cột đó', thuTu, [['Chuỗi ▲', 'A', 'B', 'chuỗi'], ['Sổ cái − bảng kê ▼', 'A', 'chuỗi', 'B'],
        ['Sổ cái − bảng kê ▲', 'B', 'chuỗi', 'A'], ['Quá hạn ▼', 'A', 'chuỗi', 'B'], ['Theo bảng kê ▼', 'A', 'B', 'chuỗi']]);
    await dong2(M, 'siêu thị theo chuỗi, sắp theo cột');
}
/** Nút kênh, nút lọc: nhãn, số đếm, nút đang chọn. */
function choNut(d, kenh, loc) {
    const coKenh = KENH.filter(([k]) => [...d.customers, ...d.advances].some((r) => r.channel === k));
    const dem = (l, k) => (l === 'tra-truoc' ? d.advances : d.customers.filter(LOC_KHACH[l])).filter((r) => !k || r.channel === k).length;
    const nut = (khoa, chu, n, chon) => ({ khoa, chu: `${chu}${so(n)}`, chon, aria: String(chon) });
    return { kenh: [nut('', 'Tất cả', dem(loc, ''), kenh === ''), ...coKenh.map(([k, t]) => nut(k, t, dem(loc, k), kenh === k))],
        loc: [['dang-no', 'Đang nợ'], ['qua-han', 'Quá hạn'], ['tra-truoc', 'Trả trước'],
            ...(d.customers.some((r) => r.over_limit) ? [['vuot-han-muc', 'Vượt hạn mức']] : [])]
            .map(([l, t]) => nut(l, t, dem(l, kenh), loc === l)) };
}
async function kiemDs(M, d, ten, chon = {}) {
    const { K } = M, { loc = 'dang-no', kenh = '' } = chon, s = await doc(M, 'ds', '#cn-khach', true), dau = await doc(M, 'dau', '#cn-khach');
    K.bang(`${ten}: dòng tóm tắt, đầu khối, mọi ô của mọi dòng, dòng cộng`, gonDs(s), choKhach(d, chon));
    K.bang(`${ten}: số đếm trên các nút`, { kenh: dau.kenh, loc: dau.loc }, choNut(d, kenh, loc));
    K.kiem(`${ten}: trang 10 dòng, "Trang x/y · n dòng"`, s.khoi.every((k) => J(k.bang.cacTrang) === J(chiaTrang(k.bang.dong.length)) &&
        k.bang.trang === chuTrang(k.bang.dong.length)),
        J(s.khoi.map((k) => [k.bang.trang, k.bang.cacTrang])));
}
/** Chữ, số của khối đối chiếu lọt ra ngoài lòng thẻ, số bị bẻ làm nhiều dòng, hay nhãn bị bẻ giữa một từ vì số chiếm hết chỗ (beDuoc: thôi xét). */
const khuatDoi = (M, beDuoc = false) => M.page.$$eval('.bc-cn-doi th, .bc-cn-doi td', (es, beDuoc) => es.filter((e) => {
    const r = document.createRange(), o = e.closest('.bc-card').getBoundingClientRect();
    r.selectNodeContents(e);
    const k = r.getBoundingClientRect(), chu = e.firstChild, be = (m) => { r.setStart(chu, m.index); r.setEnd(chu, m.index + m[0].length); return r.getClientRects().length > 1; };
    return k.left < o.left + 8 || k.right > o.right - 8 || (e.tagName === 'TD' ? r.getClientRects().length > 1 : !beDuoc && [...chu.data.matchAll(/\S+/g)].some(be));
}).map((e) => e.textContent.trim()), beDuoc);
NHOM.ds = async (K) => {
    const d = D.thu;
    K.kiem('hôm nay của máy chủ = 27/10/2026, seed đủ ca', HOM_NAY === '2026-10-27' && d.customers.length > 30 && !d.chains === khongMt,
        J([HOM_NAY, d.customers.length, !!d.chains]));
    if (!khongMt) {   // vài số viết tay: bộ định dạng ở đây và ở app không cùng sai một kiểu
        const n11 = choKhach(d).khoi[0].bang.dong[0];
        K.bang('khách nợ nhiều nhất: số viết tay', n11.slice(0, 7), ['NPP Thử 11', '11,2 tỷ{11.204.361.118 ₫}', '!8,7 tỷ{8.694.725.321 ₫}', '36 ngày',
            '2,5 tỷ{2.509.635.797 ₫}', '–', '8,7 tỷ{8.694.725.321 ₫}']);
        K.bang('kênh NPP: số viết tay', choKhach(d).khoi[0].dau, ['Phải thu 13,7 tỷ', '!Quá hạn 10 tỷ (72,5%)', '21/24 khách quá hạn']);
        K.bang('kênh MT: số viết tay, siêu thị hết nợ theo bảng kê mà sổ cái còn nợ cũng có tên', [choKhach(d, { kenh: 'mt' }).khoi[0].dau,
            choKhach(d, { kenh: 'mt' }).khoi[0].bang.dong.map((x) => [x[0], x[1], x[2], x[9]])], [['Phải thu 365 tr', '!Quá hạn 199 tr (54,6%)', '3/5 khách quá hạn'],
            [['Siêu thị thử 01 | Chuỗi thử A [vượt hạn mức·danger]', '210 tr{209.600.000 ₫}', '!140 tr{140.000.000 ₫}', '6 tr{6.000.000 ₫}'],
                ['Siêu thị thử 02 | Chuỗi thử A', '76 tr{76.000.000 ₫}', '!30 tr{30.000.000 ₫}', '25 tr{25.000.000 ₫}'],
                ['Siêu thị thử 03 | Chuỗi thử B', '38 tr{38.000.000 ₫}', '–', '38 tr{38.000.000 ₫}'],
                ['Siêu thị thử 05', '29 tr{29.000.000 ₫}', '!29 tr{29.000.000 ₫}', '–'],
                ['Siêu thị thử 04 | Chuỗi thử A [vượt hạn mức·danger]', '12 tr{12.000.000 ₫}', '–', '12 tr{12.000.000 ₫}']]]);
        K.bang('ba khách vượt hạn mức đều có trong danh sách', [d.kpis.over_limit, d.customers.filter((r) => r.over_limit).map((r) => r.customer_id)],
            [3, ['ST-1', 'KH-N02', 'ST-4']]);
        const c = choChuoi(d).bang;
        K.bang('siêu thị theo chuỗi: số viết tay', [...c.dong, c.cong], [
            ['Chuỗi thử A', '298 tr{297.600.000 ₫}', '!170 tr{170.000.000 ₫}', '43 tr{43.000.000 ₫} | sổ cái cao hơn bảng kê 43 tr',
                '255 tr{254.600.000 ₫} | chưa có số HĐĐT 255 tr', '+43 tr{43.000.000 ₫}'],
            ['Chuỗi thử B', '38 tr{38.000.000 ₫}', '–', '38 tr{38.000.000 ₫} | chưa khai hạn 38 tr', '38 tr{38.000.000 ₫} | chưa có số HĐĐT 38 tr', '–'],
            ['Chưa gán chuỗi', '29 tr{29.000.000 ₫}', '!29 tr{29.000.000 ₫}', '–', '–', '+29 tr{29.000.000 ₫}'],
            ['Tổng', '365 tr{364.600.000 ₫}', '!199 tr{199.000.000 ₫}', '81 tr{81.000.000 ₫} | chưa khai hạn 38 tr | sổ cái cao hơn bảng kê 43 tr',
                '293 tr{292.600.000 ₫} | chưa có số HĐĐT 293 tr', '+72 tr{72.000.000 ₫}']]);
    }
    const TK = 'Sổ cái lấy tài khoản 131 - HGC.', SAU = 'Chứng từ ghi ngày sau hôm nay đã tính vào Phải thu hoặc Khách trả trước, như danh sách của Kế toán.';
    const soCai = async (nhan, sua, cho, rong = 390) => {
        const M = await mo(K, { rong, ...(sua ? { truoc: suaApi(PHAI_THU, (t) => { sua(t); return t; }) } : {}) });
        K.bang(`đối chiếu với sổ cái, ${nhan}`, await docSoCai(M.page), cho);
        await dong2(M, `đối chiếu với sổ cái, ${nhan}`);
    };
    // Có bảng kê của chuỗi hay không thì Phải thu vẫn là một số: số dư sổ cái
    const PT = ['Phải thu ở trang này', '14.155.211.118 ₫'], TT = ['Trừ tiền khách trả trước', '-32.700.000 ₫'],
        SO = ['Số dư sổ cái đến 27/10/2026', '14.122.511.118 ₫'];
    await soCai('số viết tay', null, { dong: [PT, TT, SO], ghi: [TK] }, 1366);
    if (!khongMt) {
        await Promise.all([
            soCai('đủ các khoản, ba tài khoản', (t) => {
                Object.assign(t.ledger, { later: 8_800_000, no_customer: 687_300, balance: t.kpis.net - 8_800_000 + 687_300,
                    accounts: [{ account: '131 - HGC', balance: 14e9, counted: true }, { account: '1312 <b>x</b>', balance: -5_400_000, counted: true },
                        { account: '1313 - HGC', balance: 400, counted: true }, { account: '1388 - HGC', balance: 25_000_000, counted: false },
                        { account: '1389 - HGC', balance: 0, counted: false }] });
                t.kpis.dso.debt = t.ledger.balance + 8_800_000 - 687_300;
            }, { dong: [PT, TT, ['Không kể chứng từ ghi ngày sau 27/10/2026', '-8.800.000 ₫'], ['Bút toán không gắn với khách nào', '+687.300 ₫'],
                ['Số dư sổ cái đến 27/10/2026', '14.114.398.418 ₫']],
            ghi: [SAU, 'Ô DSO lấy nợ sổ cái 14.122.511.118 ₫: gồm cả 8.800.000 ₫ ghi ngày sau hôm nay, không kể bút toán không gắn với khách nào.',
                'Sổ cái lấy tài khoản 131 - HGC (14 tỷ), 1312 <b>x</b> (-5,4 tr).',
                'Chưa tính 1388 - HGC (25 tr), vì cài đặt của app Kế toán chỉ khai một tài khoản phải thu.'] }),
            soCai('phiếu thu ghi ngày sau thì cộng lại, lệch 900 đồng do bỏ số lẻ thì thôi', (t) => {
                Object.assign(t.ledger, { later: -6_000_000, balance: t.kpis.net + 6_000_900 });
                t.kpis.dso.debt = t.kpis.net;
            }, { dong: [PT, TT, ['Không kể chứng từ ghi ngày sau 27/10/2026', '+6.000.000 ₫'], ['Số dư sổ cái đến 27/10/2026', '14.128.512.018 ₫']],
            ghi: [SAU, 'Ô DSO lấy nợ sổ cái 14.122.511.118 ₫: gồm cả -6.000.000 ₫ ghi ngày sau hôm nay.', TK] }),
            (async () => {
                const M = await mo(K, { rong: 390, truoc: suaApi(PHAI_THU, (t) => ({ ...t, channels: null })) });
                K.bang('đối chiếu với sổ cái: đang vẽ dở mà hỏng thì chỉ còn câu báo lỗi', [await docSoCai(M.page), M.loi.splice(0).length], [null, 1]);
                await dong2(M, 'đối chiếu với sổ cái: đang vẽ dở mà hỏng');
            })(),
            soCai('các khoản không cộng đủ thì nói là chưa rõ', (t) => { t.ledger.balance += 5_000_000; },
                { dong: [PT, TT, ['Khoản chưa rõ', '+5.000.000 ₫'], ['Số dư sổ cái đến 27/10/2026', '14.127.511.118 ₫']], ghi: ['Ô DSO lấy nợ sổ cái 14.122.511.118 ₫.', TK] }),
            soCai('… thiếu hay thừa cũng nói, ô DSO cùng số thì không nhắc', (t) => { t.ledger.balance -= 5_000_000; t.kpis.dso.debt -= 5_000_000; },
                { dong: [PT, TT, ['Khoản chưa rõ', '-5.000.000 ₫'], ['Số dư sổ cái đến 27/10/2026', '14.117.511.118 ₫']], ghi: [TK] }),
            soCai('không khác khoản nào, chưa có tài khoản nào', (t) => {
                t.kpis.receivable = 0; t.kpis.advances = 0.4; t.kpis.dso.debt = 900;
                Object.assign(t.ledger, { balance: -0.4, accounts: [] });
            }, { dong: [['Phải thu ở trang này', '0 ₫'], ['Số dư sổ cái đến 27/10/2026', '0 ₫']], ghi: [] }),
            soCai('máy chủ bản cũ, chưa có khối này', (t) => { delete t.ledger; }, null)]);
        await kiemChuoi(K, d);
        // Tệp mới đã lên mà máy chủ chưa khởi động lại: số của siêu thị còn theo bảng kê thì nói ra, không ghép chữ mới với số cũ
        const cu = banCu(d);
        K.bang('máy chủ bản cũ: số viết tay', [cu.kpis.receivable, cu.customers.filter((r) => r.channel === 'mt').map((r) => [r.customer_id, r.receivable])],
            [14_112_211_118, [['ST-1', 203_600_000], ['ST-2', 51_000_000], ['ST-3', 38_000_000], ['ST-5', 29_000_000]]]);
        await Promise.all([1366, 390].map(async (rong) => {
            const M = await mo(K, { rong, truoc: suaApi(PHAI_THU, banCu) }), ten = `máy chủ bản cũ, nợ siêu thị theo bảng kê, ${rong}px`;
            await kiemKhoiCu(M, cu, ten);
            await kiemDs(M, cu, ten);
            K.bang(`${ten}: ô Cần lưu ý nói có siêu thị hết nợ theo bảng kê`, (await M.page.evaluate(() => window.__cn.the(document.getElementById('cn-kpis'))))[3][3][0],
                ['Gồm siêu thị hết nợ theo bảng kê', '1']);
            await dong2(M, ten);
        }));
    }
    await kiemChuaGan(K);
    let tha;
    const treo = new Promise((r) => { tha = r; }), C = await mo(K, { rong: 390, doi: false, truoc: (p) => p.route(duongApi(PHAI_THU), async (r) => { await treo; await r.fallback(); }) });
    await C.page.waitForSelector('#cn-kpis .bc-skeleton');
    const khungCho = await C.page.$eval('#cn-so-cai', (e) => [!!e.querySelector('.bc-skeleton'), e.offsetHeight > 200]);
    tha();
    await xong(C);
    K.kiem('đối chiếu với sổ cái: đang tải thì có khung chờ, số về không đẩy phần dưới xuống', J(khungCho) === '[true,true]' && (await docSoCai(C.page)).dong.length > 2, J(khungCho));
    await dong2(C, 'đối chiếu với sổ cái: khung chờ');
    for (const k of ['kpis', 'channels', 'top_overdue']) K.bang(`không xin danh sách: ${k} như nhau`, D.thuCu[k], d[k]);
    K.bang('không xin danh sách: mỗi chuỗi chỉ có bốn số của Phải thu', D.thuCu.chains, d.chains && { rows: d.chains.rows.map((r) =>
        ({ chain: r.chain, receivable: r.receivable, overdue: r.overdue, unknown: r.unknown, above: r.above })) });
    K.kiem('không xin danh sách thì không có danh sách', !['customers', 'advances', 'ledger'].some((k) => k in D.thuCu));
    await Promise.all([['xem', 1366], ['qt', 390], ['xem', 390], ['qt', 1366]].map(async ([vai, rong]) => {
        const ten = `${vai === 'qt' ? 'quản trị' : 'người xem'} ${rong}px`, M = await mo(K, { vai, rong });
        const goi = M.goi.filter(([m]) => m !== 'bc.api.ai.get_badge');
        K.bang(`${ten}: chỉ gọi máy chủ một lần, xin kèm danh sách`, goi, [[PHAI_THU, { detail: '1' }]]);
        K.kiem(`${ten}: đường dẫn giữ nguyên khi mở từ menu`, await M.page.evaluate(() => location.hash) === '#/cong-no');
        await kiemKhoiCu(M, d, ten);
        await kiemDs(M, d, `${ten}, mặc định`);
        K.kiem(`${ten}: ai cũng theo sổ cái nên không dòng nào còn nhãn "theo sổ cái"`, !(await M.page.textContent('#cn-khach')).includes('theo sổ cái'));
        const lien = await M.page.$$eval('#cn-khach a[data-cn-ma], #cn-top a[data-cn-ma]',
            (as) => as.filter((a) => a.getAttribute('href') !== `#/cong-no?khach=${encodeURIComponent(a.dataset.cnMa)}`)
            .map((a) => a.outerHTML));
        K.kiem(`${ten}: tên là đường dẫn mở trang của đúng khách`, !lien.length, lien[0]);
        M.quen();
        for (const loc of ['qua-han', 'tra-truoc', 'vuot-han-muc', 'dang-no']) {
            await nutLoc(M, loc);
            await kiemDs(M, d, `${ten}, lọc ${loc}`, { loc });
            K.kiem(`${ten}, lọc ${loc}: đường dẫn`, await M.page.evaluate(() => location.hash) === `#/cong-no${loc === 'dang-no' ? '' : `?loc=${loc}`}`);
        }
        const kenhThu = rong === 1366 ? [['npp', 'qua-han'], ['mt', 'dang-no'], ['dulich', 'tra-truoc'], ['khac', 'dang-no'], ['showroom', 'dang-no']]
            : [['mt', 'qua-han'], ['npp', 'tra-truoc']];
        for (const [kenh, loc] of kenhThu) {
            await nutKenh(M, kenh);
            await nutLoc(M, loc);
            await kiemDs(M, d, `${ten}, kênh ${kenh} lọc ${loc}`, { loc, kenh });
            K.kiem(`${ten}, kênh ${kenh} lọc ${loc}: đường dẫn`,
                await M.page.evaluate(() => location.hash) === `#/cong-no?kenh=${kenh}${loc === 'dang-no' ? '' : `&loc=${loc}`}`);
        }
        // Kênh không có ai ở mục đang lọc: nói rõ mục đó trống, không phải màn trắng.
        await nutKenh(M, 'showroom');
        await nutLoc(M, 'tra-truoc');
        K.bang(`${ten}: kênh không có ai ở mục đang lọc`, (await doc(M, 'ds', '#cn-khach')).trong, ['Không có khách trả trước', '']);
        await nutLoc(M, 'qua-han');
        K.bang(`${ten}: kênh không có khách quá hạn`, (await doc(M, 'ds', '#cn-khach')).trong, ['Không có khách quá hạn', '']);
        await nutLoc(M, 'vuot-han-muc');
        K.bang(`${ten}: kênh không có khách vượt hạn mức`, (await doc(M, 'ds', '#cn-khach')).trong, ['Không có khách vượt hạn mức', '']);
        K.kiem(`${ten}: lọc, đổi kênh, sang trang không gọi máy chủ`, !M.goi.length, J(M.goi));
        await dong2(M, ten);
    }));
};

// ─── tim: tìm, sắp xếp, sang trang, các ca hiếm của danh sách ────────────────
const khopChu = (cac, q) => { const t = boDau(q).replace(/\s+/g, ' ').trim(); return (r) => cac(r).some((x) => boDau(x).replace(/\s+/g, ' ').includes(t)); };
const khopKhach = (q) => khopChu((r) => [r.customer, r.customer_id, r.chain], q);
/** Xếp rows theo một cột: bằng nhau giữ thứ tự của máy chủ, trống thì cuối. */
const xepTheo = (rows, lay, chieu) => [...rows].sort((a, b) => {
    const x = lay(a), y = lay(b);
    if ((x === null) !== (y === null)) return x === null ? 1 : -1;
    return chieu * (typeof x === 'string' ? x.localeCompare(y, 'vi') : x - y);
});
const COT_SAP = (d) => [['customer', 'Khách hàng', (r) => r.customer, 1], ['receivable', 'Phải thu', (r) => r.receivable, -1],
    ['overdue', 'Quá hạn', (r) => r.overdue, -1], ['max_days', 'Quá hạn xa nhất', (r) => r.max_days, -1],
    ...d.meta.buckets.map((b) => [b.key, b.label, (r) => r.buckets[b.key], -1]), ['credit_limit', 'Hạn mức', (r) => r.credit_limit, -1]];
/** d với khách của một kênh xếp lại theo cột: đưa vào choKhach để có đủ dòng chờ. */
const voiThuTu = (d, kenh, lay, chieu) => ({ ...d, customers: [...d.customers.filter((r) => r.channel !== kenh),
    ...xepTheo(d.customers.filter((r) => r.channel === kenh), lay, chieu)] });
/** Trả lời của máy chủ đã sửa đi: các ca seed không có. */
const suaApi = (ten, sua) => (page) => page.route(duongApi(ten), async (route) => {
    if (route.request().headers()['x-thu']) return route.fallback();
    const j = JSON.parse((await lay(route)).body.toString());
    return route.fulfill({ status: 200, contentType: 'application/json', body: J({ message: sua(j.message) }) });
});
NHOM.tim = async (K) => {
    const d = D.thu;
    await Promise.all([1366, 390].map(async (rong) => {
        const ten = `tìm ${rong}px`, M = await mo(K, { rong }), { page } = M;
        const ma = async () => (await doc(M, 'ds', '#cn-khach', true)).khoi.flatMap((k) => k.bang.dong.map((x) => x[0]));
        const thu = async (q, nhan, coAi, chon = {}) => {
            await tim(M, q);
            const s = await doc(M, 'ds', '#cn-khach', true), cho = choKhach(d, { ...chon, khop: khopKhach(q) });
            K.bang(`${ten}: ${nhan}`, gonDs(s), cho);
            if (coAi) K.bang(`${ten}: ${nhan}, đúng người`, s.khoi.flatMap((k) => k.bang.dong.map((x) => x[0].split(' | ')[0])), coAi);
        };
        await thu('thu trung ten', 'không dấu', ['NPP Thử trùng tên', 'NPP Thử trùng tên']);
        K.bang(`${ten}: hai khách trùng tên thì ghi thêm mã`, await ma(), ['NPP Thử trùng tên | KH-N04', 'NPP Thử trùng tên | KH-N05']);
        await thu('Thử Trùng Tên', 'có dấu, hoa thường', ['NPP Thử trùng tên', 'NPP Thử trùng tên']);
        await thu('NPP THỬ 0', 'chữ hoa có dấu', ['NPP Thử 08', 'NPP Thử 01', 'NPP Thử 02', 'NPP Thử 03', 'NPP Thử 09', 'NPP Thử 07']);
        await thu('kh-n08', 'mã', ['NPP Thử 08']);
        await thu(MA_LA, 'mã có dấu cách, &, %, +, #, nháy', ['Lữ hành thử 02']);
        if (!khongMt) {
            await thu('chuỗi thử b', 'tên chuỗi', ['Siêu thị thử 03']);
            await thu('CHUOI THU A', 'tên chuỗi không dấu', ['Siêu thị thử 01', 'Siêu thị thử 02', 'Siêu thị thử 04']);
        }
        await thu('  npp \t thử   08 ', 'thừa dấu cách ở đầu, giữa, cuối', ['NPP Thử 08']);
        await thu('<img src=x', 'tên có thẻ HTML', [TEN_HTML]);
        K.kiem(`${ten}: thẻ HTML trong tên hiện thành chữ`, await page.$('#cn-khach .bc-cn-ds img') === null);
        await thu('thu', 'nhiều kênh: có dòng tóm tắt cộng lại');
        await nutLoc(M, 'tra-truoc');
        await thu('khach bia', 'tìm trong mục Trả trước', ['Khách bịa 3', 'Khách bịa 4', 'Khách bịa 2'], { loc: 'tra-truoc' });
        await nutLoc(M, 'dang-no');
        const khong = async (q, cho, nhan) => { await tim(M, q); K.bang(`${ten}: ${nhan}`, (await doc(M, 'ds', '#cn-khach')).trong, cho); };
        await khong('khong co ai ten nay', ['Không có ai khớp “khong co ai ten nay”',
            'Khách không nợ, cũng không trả trước thì không có trong danh sách này.'], 'không thấy ở đâu');
        await khong('Khách bịa 2', ['Không có ai khớp “Khách bịa 2”', 'Có ở mục Trả trước, kênh Khác.'], 'có ở mục khác thì nói mục nào');
        await nutKenh(M, 'mt');
        await khong(' NPP Thử 08 ', ['Không có ai khớp “NPP Thử 08”', 'Có ở mục Đang nợ, kênh NPP.'], 'có ở kênh khác thì nói kênh nào');
        await nutKenh(M, '');
        await khong('"><b id=xx>', ['Không có ai khớp “"><b id=xx>”', 'Khách không nợ, cũng không trả trước thì không có trong danh sách này.'],
            'chữ tìm có thẻ HTML hiện thành chữ');
        K.kiem(`${ten}: chữ tìm không thành thẻ`, await page.$('#xx') === null);
        await khong('KH-N05x', ['Không có ai khớp “KH-N05x”', 'Khách không nợ, cũng không trả trước thì không có trong danh sách này.'], 'thừa một chữ');
        await tim(M, '   ');
        await kiemDs(M, d, `${ten}, chỉ có dấu cách = không tìm`);
        await tim(M, '');
        await kiemDs(M, d, `${ten}, xoá chữ tìm`);
        K.kiem(`${ten}: tìm không gọi máy chủ`, M.goi.filter(([m]) => m !== 'bc.api.ai.get_badge').length === 1, J(M.goi));
        await dong2(M, ten);
    }));

    // Sắp xếp từng cột của khối NPP, hai chiều
    const M = await mo(K), { page } = M, khoi = '.bc-cn-khoi[data-kenh="npp"]', npp = async () => (await doc(M, 'ds', '#cn-khach', true)).khoi[0].bang;
    const cotBang = COT_SAP(d);
    K.bang('các cột sắp xếp được', await page.$$eval(`${khoi} th[data-key]`, (ths) => ths.map((t) => t.dataset.key)), cotBang.map(([k]) => k));
    for (const [khoa, nhan, lay, chieuDau] of [...cotBang.slice(2), ...cotBang.slice(0, 2)]) {
        for (const chieu of [chieuDau, -chieuDau]) {
            await cotDau(M, khoi, khoa);
            const b = await npp(), cho = choKhach(voiThuTu(d, 'npp', lay, chieu)).khoi[0].bang;
            K.bang(`sắp theo ${nhan} ${chieu > 0 ? 'tăng' : 'giảm'}${chieu === chieuDau ? ' (lần bấm đầu)' : ''}`, { sap: b.sap, dong: b.dong, cong: b.cong },
                { sap: `${nhan} ${chieu > 0 ? '▲' : '▼'}`, dong: cho.dong, cong: cho.cong });
        }
    }
    // Đang sắp theo Phải thu tăng dần. Khối khác không đổi theo; sang trang rồi sắp lại thì về trang 1.
    K.bang('sắp khối NPP không đụng khối MT', (await doc(M, 'ds', '#cn-khach')).khoi[1].bang.sap, 'Phải thu ▼');
    const trang = () => page.textContent(`${khoi} .bc-pager-info`), nutTrang = (k) => page.click(`${khoi} .bc-pager-btn[data-dir="${k}"]`);
    const khoaNut = () => page.$$eval(`${khoi} .bc-pager-btn`, (b) => b.map((x) => `${x.textContent.trim()}${x.disabled ? ' (mờ)' : ''}`));
    const n = d.customers.filter((r) => r.channel === 'npp').length;
    K.bang('trang đầu: nút Trước mờ', [await trang(), ...await khoaNut()], [chuTrang(n, 1), '‹ Trước (mờ)', 'Sau ›']);
    await nutTrang(1);
    K.bang('sang trang 2', [await trang(), ...await khoaNut()], [chuTrang(n, 2), '‹ Trước', 'Sau ›']);
    const tang = choKhach(voiThuTu(d, 'npp', (r) => r.receivable, 1)).khoi[0].bang;
    const xem = async () => page.evaluate((k) => { const w = document.querySelector(`${k} .bc-table-wrap`);
        return [...w.querySelectorAll('tbody tr')].map((t) => t.querySelector('td').textContent.trim().split(/\s{2,}|\n/)[0]); }, khoi);
    const tenDong = (b, tu) => [...b.dong.slice(tu, tu + 10).map((x) => x[0].split(' | ')[0]), b.cong[0]];
    K.bang('trang 2 là dòng 11 – 20, dòng cộng vẫn ở cuối', (await xem()).map((x) => x.split(' KH-')[0]), tenDong(tang, 10));
    await nutTrang(1);
    K.bang('trang cuối: nút Sau mờ', [await trang(), ...await khoaNut()], [chuTrang(n, 3), '‹ Trước', 'Sau › (mờ)']);
    await cotDau(M, khoi, 'overdue');
    K.kiem('sắp lại thì về trang 1', await trang() === chuTrang(n, 1), await trang());
    // Đổi lọc, tìm: các bảng về trang 1, giữ cột đang sắp. Đổi kênh: giữ nguyên trang (danh sách của khối không đổi).
    await nutTrang(1);
    await nutKenh(M, 'npp');
    K.bang('đổi kênh giữ trang, giữ cột đang sắp', [await trang(), (await doc(M, 'ds', '#cn-khach')).khoi[0].bang.sap], [chuTrang(n, 2), 'Quá hạn ▼']);
    await nutLoc(M, 'qua-han');
    const nQua = d.customers.filter((r) => r.channel === 'npp' && r.overdue > 0.5).length;
    K.bang('đổi lọc về trang 1, giữ cột đang sắp', [await trang(), (await doc(M, 'ds', '#cn-khach')).khoi[0].bang.sap], [chuTrang(nQua, 1), 'Quá hạn ▼']);
    await nutTrang(1);
    await tim(M, 'npp');
    K.bang('gõ tìm về trang 1, giữ cột đang sắp', [await trang(), (await doc(M, 'ds', '#cn-khach')).khoi[0].bang.sap],
        [chuTrang(d.customers.filter((r) => r.channel === 'npp' && r.overdue > 0.5 && khopKhach('npp')(r)).length, 1), 'Quá hạn ▼']);
    await tim(M, '');
    await nutKenh(M, '');
    // Bảng hai cột của mục Trả trước nhớ cách sắp riêng, không lẫn với bảng khách đang nợ của cùng kênh.
    await nutLoc(M, 'tra-truoc');
    K.bang('mục Trả trước có cách sắp riêng', (await doc(M, 'ds', '#cn-khach')).khoi.map((k) => k.bang.sap),
        ['Khách trả trước ▼', 'Khách trả trước ▼', 'Khách trả trước ▼']);
    await cotDau(M, khoi, 'customer');
    K.kiem('Trả trước: bấm cột tên lần đầu xếp A → Z', (await npp()).sap === 'Khách hàng ▲');
    await nutLoc(M, 'dang-no');
    K.kiem('quay lại Đang nợ vẫn sắp theo cột cũ', (await npp()).sap === 'Quá hạn ▼', (await npp()).sap);
    await dong2(M, 'sắp xếp');

    // Các ca seed không có: câu trả lời của máy chủ được sửa đi trước khi màn nhận
    const khongVuot = (x) => ({ ...x, kpis: { ...x.kpis, over_limit: 0 }, customers: x.customers.map((r) => ({ ...r, over_limit: false })) });
    const A = await mo(K, { duong: '#/cong-no?loc=vuot-han-muc&kenh=khac', truoc: suaApi(PHAI_THU, khongVuot) });
    K.bang('không ai vượt hạn mức: không có nút Vượt hạn mức, đường dẫn tới mục đó về Đang nợ',
        (await doc(A, 'dau', '#cn-khach')).loc.map((b) => `${b.chu}${b.chon ? '*' : ''}`),
        [`Đang nợ${so(d.customers.filter((r) => r.channel === 'khac').length)}*`,
            `Quá hạn${so(d.customers.filter((r) => r.channel === 'khac' && r.overdue > 0.5).length)}`,
            `Trả trước${so(d.advances.filter((r) => r.channel === 'khac').length)}`]);
    await dong2(A, 'không ai vượt hạn mức');
    const rong0 = (x) => ({ ...x, customers: [], advances: [], top_overdue: [],
        channels: x.channels.map((c) => ({ ...c, receivable: 0, overdue: 0, customers: 0, overdue_customers: 0,
        buckets: Object.fromEntries(Object.keys(c.buckets).map((b) => [b, 0])) })) });
    const B = await mo(K, { truoc: suaApi(PHAI_THU, rong0) });
    K.bang('không ai nợ: nói rõ', (await doc(B, 'ds', '#cn-khach')).trong, ['Không có khách nào đang nợ', '']);
    K.bang('không ai nợ: chỉ còn nút Tất cả', (await doc(B, 'dau', '#cn-khach')).kenh.map((b) => b.chu), ['Tất cả0']);
    K.bang('không ai nợ: khung khách quá hạn', await B.page.evaluate(() => window.__cn.trong(document.getElementById('cn-top'))),
        ['Không có khách quá hạn', '']);
    await nutLoc(B, 'tra-truoc');
    K.bang('không ai trả trước: nói rõ', (await doc(B, 'ds', '#cn-khach')).trong, ['Không có khách trả trước', '']);
    await dong2(B, 'không ai nợ');
    // Hơn nghìn khách, tên có Đ / đ, kênh chỉ có người trả trước (một siêu thị có khai chuỗi), nhiều người bằng số nhau
    const NHIEU = 1234, mau = d.customers.find((r) => r.customer_id === 'KH-N05');
    const nhieu = (x) => ({ ...x, customers: Array.from({ length: NHIEU }, (_, i) => ({ ...mau, customer_id: `KH-Z${String(i).padStart(4, '0')}`,
        customer: i === 700 ? 'Khách bịa đ, Đ' : `Khách bịa ${i + 1}`, receivable: 5e6 - (i % 7) * 1e5, overdue: i % 3 ? 0 : 1e5, max_days: i % 5 })),
    advances: [{ customer_id: 'TT-Z', customer: 'Khách bịa Z', channel: 'showroom', amount: 7e5, closed: false },
        { customer_id: 'TT-S', customer: 'Siêu thị thử Z', channel: 'mt', chain: 'Chuỗi <i>thử Z', amount: 6e5, closed: true }],
    channels: x.channels.filter((c) => c.key !== 'showroom').map((c) => (c.key === 'npp' ? { ...c, customers: NHIEU } : c)) });
    const N = await mo(K, { truoc: suaApi(PHAI_THU, nhieu) }), dn = nhieu(d);
    const bn = async () => (await doc(N, 'ds', '#cn-khach')).khoi[0]?.bang || { dong: [], trang: '' };
    K.kiem('hơn nghìn khách: số trang, số dòng có dấu chấm ngăn nghìn', (await bn()).trang === 'Trang 1/124 · 1.234 dòng', (await bn()).trang);
    K.bang('hơn nghìn khách: số đếm trên nút', (await doc(N, 'dau', '#cn-khach')).kenh.map((b) => b.chu), ['Tất cả1.234', 'NPP1.234', 'MT0', 'Showroom0']);
    for (const [khoa, lay] of [['max_days', (r) => r.max_days], ['overdue', (r) => r.overdue]]) {
        for (const chieu of [-1, 1]) {
            await cotDau(N, '.bc-cn-khoi', khoa);
            K.bang(`nhiều người bằng nhau, sắp theo ${khoa} ${chieu > 0 ? 'tăng' : 'giảm'}: giữ thứ tự của máy chủ`, (await bn()).dong.map((x) => x[0]),
                xepTheo(dn.customers, lay, chieu).slice(0, 10).map((r) => r.customer));
        }
    }
    await tim(N, 'khach bia d, d');
    K.bang('tên có Đ, đ: gõ d', (await bn()).dong.map((x) => x[0]), ['Khách bịa đ, Đ']);
    await tim(N, 'BỊA Đ');
    K.bang('tên có Đ, đ: gõ Đ', (await bn()).dong.map((x) => x[0]), ['Khách bịa đ, Đ']);
    await tim(N, '');
    await nutLoc(N, 'tra-truoc');
    const mot = (kenh, ten, ai, tienAi) => ({ kenh, ten, dau: ['1 khách'], ghi: [], bang: { cot: ['Khách hàng', 'Khách trả trước'], sap: 'Khách trả trước ▼',
        dong: [[ai, tienAi]], cong: ['Cộng 1 khách', tienAi] } });
    K.bang('kênh chỉ có người trả trước; siêu thị thì có tên chuỗi', gonDs(await doc(N, 'ds', '#cn-khach', true)), { tom: `2 khách trả trước ${gon(dn.kpis.advances)}`, khoi: [
        mot('mt', 'MT', 'Siêu thị thử Z | Chuỗi <i>thử Z [đã ngừng·muted]', '600k{600.000 ₫}'), mot('showroom', 'Showroom', 'Khách bịa Z', '700k{700.000 ₫}')] });
    await tim(N, 'CHUOI <i>thử z');
    K.bang('mục Trả trước: tìm theo tên chuỗi ra đúng siêu thị của chuỗi', (await doc(N, 'ds', '#cn-khach', true)).khoi.map((k) => [k.kenh, k.bang.dong]),
        [['mt', [['Siêu thị thử Z | Chuỗi <i>thử Z [đã ngừng·muted]', '600k{600.000 ₫}']]]]);
    await dong2(N, 'hơn nghìn khách');
};

// ─── giu: chỗ đang xem ───────────────────────────────────────────────────────
const choDangXem = (M) => doc(M, 'cho');
/** So chỗ đang xem; vị trí cuộn cho lệch vài điểm ảnh. */
function cungCho(K, nhan, thay, cho) {
    const { y, ...a } = thay, { y: y0, ...b } = cho;
    K.bang(nhan, a, b);
    K.kiem(`${nhan}: đúng chỗ cuộn`, Math.abs(y - y0) <= 3, `${y} ≠ ${y0}`);
}
/** Đợi màn cất chỗ đang cuộn tới: sau khi ngừng cuộn 0,2 giây, máy đang chạy nhiều việc thì lâu hơn. Màn không cất thì phép so ở sau nói ra. */
const catCho = async (M) => {
    await M.page.waitForTimeout(320);
    await M.page.waitForFunction(() => !/^#\/(cong-no|phai-tra)/.test(location.hash) || (history.state?.bcCn?.y || 0) === Math.round(window.scrollY),
        null, { polling: 30, timeout: 5000 }).catch(() => {});
};
const cuonToi = async (M, y) => { await M.page.evaluate((v) => window.scrollTo(0, v), y); await catCho(M); };
/** Nơi con trỏ bàn phím đang đứng: mã người ở tên đang được chọn, '' = không ở tên ai. */
const conTro = (M) => M.page.evaluate(() => document.activeElement?.dataset?.cnMa || '');
const trongManHinh = (M, ma) => M.page.evaluate((m) => { const o = [...document.querySelectorAll('.bc-cn-ds a[data-cn-ma]')].find((a) =>
    a.dataset.cnMa === m)?.getBoundingClientRect();
    return !!o && o.top >= 0 && o.bottom <= window.innerHeight; }, ma);
/** Bấm một mục của menu: máy bàn ở cột trái, điện thoại trong "Thêm". */
const moMenu = async (M, route) => {
    if (await M.page.isVisible('#bc-sidebar')) return M.page.click(`#bc-sidebar a[data-route="${route}"]`);
    await M.page.click('#bc-nav-more');
    return M.page.click(`.bc-menu-tile[href="#${route}"]`);
};
NHOM.giu = async (K) => {
    const cacBo = [
        { ten: 'khách 1366px', rong: 1366, duong: '/cong-no', khoi: '.bc-cn-khoi[data-kenh="npp"]', api: PHAI_THU, mot: lienKhach,
            tham: [['kenh', 'npp'], ['loc', 'qua-han']], tim: 'thử', cot: 'overdue', ve: 'Phải thu' },
        { ten: 'khách 390px', rong: 390, duong: '/cong-no', khoi: '.bc-cn-khoi[data-kenh="npp"]', api: PHAI_THU, mot: lienKhach,
            tham: [['loc', 'qua-han'], ['kenh', 'npp']], tim: 'NPP', cot: 'receivable', ve: 'Phải thu' },
        { ten: 'nhà cung cấp 1366px', rong: 1366, duong: '/phai-tra', khoi: '.bc-cn-khoi', api: PHAI_TRA, mot: lienNcc, tham: [['loc', 'tat-ca']],
            tim: 'ung', cot: 'overdue', ve: 'Phải trả & quỹ' },
    ];
    await Promise.all(cacBo.map(async (B) => {
        const M = await mo(K, { rong: B.rong, duong: `#${B.duong}` }), { page } = M, T = (x) => `${B.ten}: ${x}`;
        for (const [loai, gt] of B.tham) await (loai === 'kenh' ? nutKenh : nutLoc)(M, gt);
        await tim(M, B.tim);
        await cotDau(M, B.khoi, B.cot);
        if (B.cot === 'overdue') await cotDau(M, B.khoi, B.cot);   // tăng dần: khác hẳn mặc định
        await page.click(`${B.khoi} .bc-pager-btn[data-dir="1"]`);
        const ma = await page.$$eval(`${B.khoi} a[data-cn-ma]`, (as) => as[Math.min(2, as.length - 1)].dataset.cnMa),
            chonTen = `${B.khoi} a[data-cn-ma="${ma}"]`;
        await cuonToi(M, await page.$eval(chonTen, (a) => Math.round(a.getBoundingClientRect().top + window.scrollY - 300)));
        const truoc = await choDangXem(M);
        K.kiem(T('đang ở trang 2, có chữ tìm, có cuộn'), truoc.khoi[0].includes('Trang 2/') && truoc.tim === B.tim && truoc.y > 200, J(truoc));
        const moNguoi = async (cach) => {
            await lam(M, () => page.click(chonTen));
            const o = await page.evaluate(() => ({ duong: location.hash, y: Math.round(window.scrollY),
                man: document.querySelector('.bc-view-banner-title').textContent }));
            K.kiem(T(`${cach}: bấm tên mở trang của người đó, từ đầu trang`), o.duong === B.mot(ma) && o.y === 0, J(o));
        };
        await moNguoi('lần 1');
        K.kiem(T('nút quay lại ghi tên màn'), (await page.textContent('.bc-cn-ve')).trim() === `← ${B.ve}`, await page.textContent('.bc-cn-ve'));
        await lam(M, () => page.click('.bc-cn-ve'));
        cungCho(K, T('bấm "←" về đúng chỗ cũ'), await choDangXem(M), truoc);
        K.kiem(T('con trỏ bàn phím đứng ở tên người vừa xem'), await conTro(M) === ma && await trongManHinh(M, ma), await conTro(M));
        await lam(M, () => page.reload());
        cungCho(K, T('F5 ở danh sách vẫn đúng chỗ cũ'), await choDangXem(M), truoc);
        K.kiem(T('chỉ đứng lại một lần: F5 thì thôi'), await conTro(M) === '', await conTro(M));

        await moNguoi('lần 2');
        await lam(M, () => page.goBack());
        cungCho(K, T('nút Quay lại của trình duyệt về đúng chỗ cũ'), await choDangXem(M), truoc);
        K.kiem(T('nút Quay lại: con trỏ bàn phím cũng đứng ở tên đó'), await conTro(M) === ma, await conTro(M));

        await moNguoi('lần 3');
        await lam(M, () => page.evaluate(() => history.back()));
        cungCho(K, T('history.back về đúng chỗ cũ'), await choDangXem(M), truoc);

        await moNguoi('lần 4');
        await lam(M, () => page.reload());
        await lam(M, () => page.click('#bc-btn-refresh'));
        await lam(M, () => page.click('.bc-cn-ve'));
        cungCho(K, T('ở trang một người F5 rồi Làm mới rồi "←" vẫn về đúng chỗ cũ'), await choDangXem(M), truoc);
        K.kiem(T('"←" là quay lại, không chồng thêm một mục lịch sử'), await page.evaluate(() => history.state?.bcCnVe === undefined &&
            !!history.state?.bcCn), J(await page.evaluate(() => history.state)));

        // Làm mới ngay khi vừa cuộn: chưa kịp cất chỗ theo nhịp thì cái bấm cất.
        const moi = truoc.y + 60;
        M.quen();
        await lam(M, () => page.evaluate((y) => { window.scrollTo(0, y); document.getElementById('bc-btn-refresh').click(); }, moi));
        cungCho(K, T('Làm mới ngay khi vừa cuộn vẫn đứng nguyên chỗ'), await choDangXem(M),
            { ...truoc, y: Math.min(moi, await page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight)) });
        K.bang(T('Làm mới xin số mới'), M.cua(B.api), [{ detail: '1', refresh: '1' }]);

        // Mở từ menu: một mục mới, mọi thứ về mặc định
        await lam(M, () => moMenu(M, B.duong === '/cong-no' ? '/phai-tra' : '/cong-no'));
        await lam(M, () => moMenu(M, B.duong));
        const s = await choDangXem(M);
        K.bang(T('mở từ menu: mọi thứ về mặc định'), { duong: s.duong, kenh: s.kenh, loc: s.loc, tim: s.tim,
            sap: s.khoi.map((x) => x.split(' · ')[0].split(': ')[1]).filter((x, i, a) => a.indexOf(x) === i),
            trang: s.khoi.filter((x) => x.includes('Trang') && !x.includes('Trang 1/')) },
        { duong: `#${B.duong}`, kenh: B.duong === '/cong-no' ? '' : null, loc: B.duong === '/cong-no' ? 'dang-no' : 'tat-ca', tim: '',
            sap: [B.duong === '/cong-no' ? 'Phải thu ▼' : 'Phải trả ▼'], trang: [] });
        await lam(M, () => page.goBack());
        await lam(M, () => page.goBack());
        const { y: yCu, ...conLai } = await choDangXem(M), { y: yTruoc, ...choConLai } = truoc;
        K.bang(T('Quay lại qua hai màn vẫn về đúng danh sách đang xem'), conLai, choConLai);
        K.kiem(T('Quay lại qua hai màn vẫn đúng chỗ cuộn'), Math.abs(yCu - yTruoc) <= 63, `${yCu} ≠ ${yTruoc}`);
        await dong2(M, B.ten);
    }));

    // Đang đọc sổ ở cuối trang một khách, quay lại đúng lúc riêng phần sổ hỏng: trang ngắn lại. Bấm Thử lại ở khối sổ, sổ về đủ thì về chỗ đang đọc
    // (có cuộn một chút để tìm nút cũng vậy); trong lúc chờ mà tự cuộn thì thôi. Không bấm Thử lại mà bấm Làm mới, hay đi rồi quay lại, cũng về chỗ đang đọc
    await Promise.all([[1366, 0, 0], [390, 0, 0], [390, -120, 0], [390, 0, -120], [1366, 0, 0, 'Làm mới'], [390, 0, 0, 'đi rồi quay lại']].map(async ([rong, truocBam, dangCho, cach = 'Thử lại']) => {
        const S = await mo(K, { rong, duong: lienKhach('KH-N01'), chapNhan: [500] }), { page } = S, dau = () => page.evaluate(() => Math.round(window.scrollY));
        const cuonThem = async (v) => { if (v) { await page.evaluate((b) => window.scrollBy(0, b), v); await page.waitForTimeout(60); } };
        await soXong(S);
        const y = await page.evaluate(() => { document.querySelector('.bc-cn-so tbody tr:last-child').scrollIntoView({ block: 'center' }); return Math.round(window.scrollY); });
        await catCho(S);
        await sang(S, '#/phai-tra');
        let lan = 0;
        await page.route(duongApi(SO_KHACH), async (r) => {
            if (!lan++) return r.fulfill({ status: 500, contentType: 'application/json', body: '{}' });
            await new Promise((ok) => { setTimeout(ok, 400); });
            return r.continue();
        });
        await lam(S, () => page.goBack());
        await page.waitForSelector('#ct-so [data-thu-lai]');
        await page.waitForFunction(() => !document.getElementById('bc-view').style.minHeight);   // tải xong, thôi giữ sẵn chiều cao
        const luc = await dau();
        await cuonThem(truocBam);
        if (cach === 'Làm mới') await lam(S, () => page.click('#bc-btn-refresh'));
        else if (cach === 'đi rồi quay lại') { await page.waitForTimeout(320); await sang(S, '#/phai-tra'); await lam(S, () => page.goBack()); }
        else await page.evaluate(() => document.querySelector('#ct-so [data-thu-lai]').click());
        await cuonThem(dangCho);
        await soXong(S);
        const ve = await dau(), viec = truocBam ? 'cuộn một chút tới nút, ' : '';
        K.kiem(`${rong}px, đang đọc sổ của một khách (${y}px), quay lại đúng lúc phần sổ hỏng (${luc}px), ${viec}${cach}${dangCho ? ', đang chờ thì tự cuộn → đứng yên chỗ vừa cuộn tới' : ' → về chỗ đang đọc'}`,
            luc < y - 100 && Math.abs(ve - (dangCho ? luc + dangCho : y)) <= 3, J([y, luc, ve]));
        await dong2(S, `${rong}px, sổ hỏng lúc quay lại`);
    }));

    // Thử lại ở khối sổ chỉ kéo trang khi lúc hỏng trang ngắn quá, chưa về tới chỗ đang đọc. Chỗ đó ở phần trên, hay đã về tới rồi mới đổi kỳ mà hỏng, thì đứng yên
    await Promise.all([1366, 390].map(async (rong) => {
        const S = await mo(K, { rong, duong: lienKhach('KH-N01'), chapNhan: [500] }), { page } = S, dau = () => page.evaluate(() => Math.round(window.scrollY));
        const thuLai = async () => {
            await page.waitForSelector('#ct-so [data-thu-lai]');
            await page.waitForFunction(() => !document.getElementById('bc-view').style.minHeight);
            const y = [await dau()];
            await page.evaluate(() => document.querySelector('#ct-so [data-thu-lai]').scrollIntoView({ block: 'center' }));
            y.push(await dau());
            await page.click('#ct-so [data-thu-lai]');
            await soXong(S);
            await page.waitForTimeout(350);
            return [...y, await dau()];
        };
        let hong = 0;
        await page.route(duongApi(SO_KHACH), (r) => (hong-- > 0 ? r.fulfill({ status: 500, contentType: 'application/json', body: '{}' }) : r.continue()));
        await soXong(S);
        await cuonToi(S, 120);
        await sang(S, '#/phai-tra');
        hong = 1;
        await lam(S, () => page.goBack());
        const a = await thuLai();
        K.kiem(`${rong}px, đang đọc phần trên của một khách (120px), quay lại đúng lúc phần sổ hỏng: đã về đúng chỗ; cuộn xuống khối sổ (${a[1]}px) bấm Thử lại → đứng yên ở khối sổ`,
            a[0] === 120 && a[1] > 200 && Math.abs(a[2] - a[1]) <= 2, J(a));
        const y = await page.evaluate(() => { document.querySelector('.bc-cn-so tbody tr:last-child').scrollIntoView({ block: 'center' }); return Math.round(window.scrollY); });
        await catCho(S);
        await sang(S, '#/phai-tra');
        await lam(S, () => page.goBack());
        await soXong(S);
        await page.waitForTimeout(350);
        const ve = await dau();
        hong = 1;
        await page.evaluate(() => document.querySelector('[data-tabs="ct-ky"]').scrollIntoView({ block: 'center' }));
        await page.click('[data-tabs="ct-ky"] [data-tab-key="12"]');
        const b = await thuLai();
        K.kiem(`${rong}px, quay lại đã đọc tiếp sổ (${y}px) rồi cuộn lên đổi kỳ: kỳ đó hỏng, bấm Thử lại → đứng yên ở khối sổ (${b[1]}px)`,
            Math.abs(ve - y) <= 2 && b[1] < y - 100 && Math.abs(b[2] - b[1]) <= 2, J([y, ve, b]));
        // Quay lại đúng lúc sổ hỏng, chưa tới được chỗ đang đọc, rồi chọn kỳ khác mà vẫn hỏng: kỳ khác là sổ khác, chỗ đọc dở của kỳ cũ thôi không tính nữa
        const y2 = await page.evaluate(() => { document.querySelector('.bc-cn-so tbody tr:last-child').scrollIntoView({ block: 'center' }); return Math.round(window.scrollY); });
        await catCho(S);
        await sang(S, '#/phai-tra');
        hong = 2;
        await lam(S, () => page.goBack());
        await page.waitForSelector('#ct-so [data-thu-lai]');
        await page.waitForFunction(() => !document.getElementById('bc-view').style.minHeight);
        const ngan = await dau();
        await page.evaluate(() => document.querySelector('[data-tabs="ct-ky"]').scrollIntoView({ block: 'center' }));
        await page.click('[data-tabs="ct-ky"] [data-tab-key="het"]');
        await page.waitForFunction(() => !document.querySelector('#ct-so .bc-cn-cho'));
        const c = await thuLai();
        K.kiem(`${rong}px, đang đọc sổ (${y2}px), quay lại đúng lúc phần sổ hỏng (${ngan}px), chọn kỳ khác cũng hỏng, bấm Thử lại → đứng yên ở khối sổ (${c[1]}px)`,
            ngan < y2 - 100 && c[1] < y2 - 100 && Math.abs(c[2] - c[1]) <= 2, J([y2, ngan, c]));
        await dong2(S, `${rong}px, Thử lại ở khối sổ thì đứng yên`);
    }));

    // Đang đọc sổ ở cuối trang, sang một màn ngắn hơn rồi Quay lại, máy chủ chậm. Chrome mới nhớ chỗ nó chưa đưa tới được (hết cỡ của màn kia) và tự cuộn
    // tới đó khi trang dài ra: vẫn phải ở chỗ đang đọc, suốt lúc chờ cũng vậy. Tự cuộn lúc trang còn trống thì đứng yên chỗ vừa cuộn tới
    await Promise.all([[1366, 0], [390, 0], [390, -200], [390, -200, 'F5']].map(async ([rong, tuCuon, f5]) => {
        const S = await mo(K, { rong, duong: lienKhach('KH-N01') }), { page } = S, dau = () => page.evaluate(() => Math.round(window.scrollY));
        await soXong(S);
        const y = await page.evaluate(() => { document.querySelector('.bc-cn-so tbody tr:last-child').scrollIntoView({ block: 'center' }); return Math.round(window.scrollY); });
        await catCho(S);
        if (f5) {
            // Tải lại trang mà tệp của màn về chậm, máy bận nên khung hình đầu cũng tới chậm: tự cuộn lúc màn còn chưa chạy cũng là chỗ người xem muốn đứng
            await page.addInitScript(() => {
                const that = window.requestAnimationFrame.bind(window), het = performance.now() + 1000;
                window.requestAnimationFrame = (f) => (performance.now() < het ? setTimeout(() => that(f), 400) : that(f));
            });
            await page.route('**/views/cong-no.js*', async (r) => { await new Promise((ok) => { setTimeout(ok, 700); }); return r.continue(); });
            await page.reload({ waitUntil: 'commit' });
            await page.waitForFunction(() => document.querySelector('.bc-giu-cho'), null, { polling: 30 });
            await page.waitForTimeout(150);
            const som = await page.evaluate((b) => { window.scrollBy(0, b); return [Math.round(window.scrollY), !!document.getElementById('ct-than')]; }, tuCuon);
            await soXong(S);
            await page.waitForTimeout(500);
            K.kiem(`${rong}px, đang đọc sổ của một khách (${y}px), tải lại trang ở máy bận, tệp của màn chưa về đã tự cuộn ${tuCuon}px → đứng yên chỗ vừa cuộn tới`,
                y > 600 && !som[1] && som[0] === y + tuCuon && Math.abs(await dau() - y - tuCuon) <= 2, J([y, som, await dau()]));
            await dong2(S, `${rong}px, tải lại trang, tệp về chậm`);
            return;
        }
        await sang(S, '#/phai-tra');
        const dai = await page.evaluate((h) => {
            const v = document.getElementById('bc-view'), them = document.documentElement.scrollHeight - v.offsetHeight;
            v.firstElementChild.style.cssText = `height:${h + window.innerHeight - them - 60}px;overflow:hidden`;
            [...v.children].slice(1).forEach((x) => x.remove());
            window.__cho = [];
            window.addEventListener('hashchange', () => { const ghi = () => { window.__cho.push(Math.round(window.scrollY)); window.__ghi = requestAnimationFrame(ghi); }; requestAnimationFrame(ghi); }, { once: true });
            return document.documentElement.scrollHeight - window.innerHeight;
        }, y - 300);
        for (const [ham, cho1] of [[MOT_KHACH, 300], [SO_KHACH, 500]]) {
            await page.route(duongApi(ham), async (r) => { await new Promise((ok) => { setTimeout(ok, cho1); }); return r.continue(); });
        }
        await page.goBack();
        await page.waitForTimeout(150);
        if (tuCuon) {
            // Vừa về thì trang bị khoá cuộn chừng 0,1 giây kể từ khung hình đầu (kẻo còn trôi theo đà), máy bận thì khung hình đó tới muộn: hết khoá mới cuộn
            await page.waitForFunction(() => window.__cho.length > 2 && getComputedStyle(document.documentElement).overflowY !== 'hidden', null, { polling: 30 });
            await page.evaluate((b) => window.scrollBy(0, b), tuCuon);
        }
        await soXong(S);
        await page.waitForTimeout(500);
        const cacCho = await page.evaluate(() => { cancelAnimationFrame(window.__ghi); return [...new Set(window.__cho)]; }), ve = await dau(), dich = y + tuCuon;
        K.kiem(`${rong}px, đang đọc sổ của một khách (${y}px), sang màn ngắn hơn (cuộn hết cỡ ${dai}px) rồi Quay lại, máy chủ chậm${
            tuCuon ? `, đang chờ thì tự cuộn ${tuCuon}px → đứng yên chỗ vừa cuộn tới` : ' → vẫn ở chỗ đang đọc, suốt lúc chờ cũng vậy'}`,
            dai > 600 && dai < y - 200 && Math.abs(ve - dich) <= 2 && cacCho.every((c) => [y, dich].some((d) => Math.abs(c - d) <= 2)), J([y, dai, ve, cacCho]));
        await sang(S, '#/phai-tra');
        await lam(S, () => page.goBack());
        await soXong(S);
        await page.waitForTimeout(350);
        K.kiem(`${rong}px, … đi rồi về lần nữa cũng đúng chỗ đó`, Math.abs(await dau() - dich) <= 2, J([dich, await dau()]));
        await dong2(S, `${rong}px, quay lại từ màn ngắn hơn`);
    }));

    // Màn thấp (điện thoại nằm ngang): khung chờ của trang mới cao hơn màn nên trình duyệt không tự về đầu trang
    for (const [duong, lien1] of [['#/cong-no?kenh=npp', lienKhach], ['#/phai-tra', lienNcc]]) {
        const P = await mo(K, { rong: 844, cao: 390, duong }), ma = await P.page.$$eval('.bc-cn-khoi a[data-cn-ma]', (as) => as[7].dataset.cnMa),
            chon = `.bc-cn-khoi a[data-cn-ma="${ma}"]`;
        await cuonToi(P, await P.page.$eval(chon, (a) => Math.round(a.getBoundingClientRect().top + window.scrollY - 150)));
        const y0 = await P.page.evaluate(() => Math.round(window.scrollY));
        await P.page.evaluate(() => { document.getElementById('bc-header-status').textContent = ''; });
        await P.page.click(chon);
        await P.page.waitForSelector('#ct-than');
        const luc = [await P.page.evaluate(() => Math.round(window.scrollY))];
        await xong(P);
        luc.push(await P.page.evaluate(() => Math.round(window.scrollY)));
        K.bang(`điện thoại nằm ngang, bấm một tên từ giữa danh sách (${y0}px): trang của người đó bắt đầu từ đầu, cả lúc đang tải`,
            [await P.page.evaluate(() => location.hash), ...luc], [lien1(ma), 0, 0]);
        await lam(P, () => P.page.click('.bc-cn-ve'));
        const y1 = await P.page.evaluate(() => Math.round(window.scrollY));
        K.kiem(`điện thoại nằm ngang, "←" về đúng chỗ cũ ở ${duong}`, y0 > 300 && Math.abs(y1 - y0) <= 3, `${y1} ≠ ${y0}`);
        await dong2(P, `điện thoại nằm ngang ${duong}`);
    }

    // Đang ở trang 3 mà danh sách ngắn lại (khách trả bớt nợ): về trang cuối còn có, không phải bảng trắng
    const N = await mo(K, { duong: '#/cong-no?kenh=npp' });
    for (let i = 0; i < 2; i++) await N.page.click('.bc-cn-khoi .bc-pager-btn[data-dir="1"]');
    const itLai = (x) => ({ ...x, customers: x.customers.filter((r, i, a) => r.channel !== 'npp' ||
        a.slice(0, i).filter((q) => q.channel === 'npp').length < 12) });
    await suaApi(PHAI_THU, itLai)(N.page);
    await lam(N, () => N.page.click('#bc-btn-refresh'));
    const con = (await doc(N, 'ds', '#cn-khach')).khoi[0].bang;
    K.bang('đang ở trang 3 mà danh sách còn hai trang: đứng ở trang cuối', [con.trang, con.dong.map((r) => r[0])],
        [chuTrang(12, 2), choKhach(itLai(D.thu), { kenh: 'npp' }).khoi[0].bang.dong.slice(10).map((r) => r[0])]);
    await dong2(N, 'danh sách ngắn lại');

    // Trang một người cũng giữ chỗ: kỳ của sổ, trang của hai bảng, vị trí cuộn
    const M = await mo(K, { duong: lienKhach('KH-N01') }), { page } = M;
    const cho1 = () => page.evaluate(() => ({ y: Math.round(window.scrollY), hd: window.__cn.bang('#ct-hd .bc-table-wrap', false),
        so: window.__cn.so(false) }));
    await cotDau(M, '#ct-hd', 'con');
    await page.click('#ct-hd .bc-pager-btn[data-dir="1"]');
    await page.click('[data-tabs="ct-ky"] [data-tab-key="12"]');
    await page.waitForFunction(() => document.querySelector('[data-tab-key="12"]').classList.contains('bc-active') && !document.querySelector('.bc-cn-cho'));
    await page.click('#ct-so .bc-pager-btn[data-dir="1"]');
    await cuonToi(M, 700);
    const truoc = await cho1();
    K.kiem('trang một khách: sổ 12 tháng trang 2, hoá đơn trang 2 sắp theo Còn nợ', truoc.so.ky === '12' && truoc.so.bang.trang.startsWith('Trang 2/') &&
        truoc.hd.trang === 'Trang 2/2 · 18 dòng'
        && truoc.hd.sap === 'Còn nợ ▼' && truoc.y === 700, J([truoc.so.ky, truoc.so.bang.trang, truoc.hd.trang, truoc.hd.sap, truoc.y]));
    const giongTrang = async (nhan) => { const t = await cho1(); K.bang(nhan, { hd: t.hd, so: t.so }, { hd: truoc.hd, so: truoc.so });
        K.kiem(`${nhan}: đúng chỗ cuộn`, Math.abs(t.y - truoc.y) <= 3, `${t.y} ≠ ${truoc.y}`); };
    await lam(M, () => page.reload());
    await giongTrang('trang một khách: F5 giữ kỳ, trang, cách sắp');
    M.quen();
    await lam(M, () => page.click('#bc-btn-refresh'));
    await giongTrang('trang một khách: Làm mới giữ kỳ, trang, cách sắp');
    K.bang('trang một khách: Làm mới xin số mới cho cả hai phần', [...M.cua(MOT_KHACH), ...M.cua(SO_KHACH)], [{ customer: 'KH-N01', v: '2', refresh: '1' },
        { customer: 'KH-N01', from_date: kyTu('12', HOM_NAY), to_date: '', refresh: '1' }]);
    M.quen();
    await page.click('[data-tabs="ct-ky"] [data-tab-key="thang"]');
    await page.waitForFunction(() => !document.querySelector('.bc-cn-cho'));
    K.bang('sau Làm mới, đổi kỳ lại đọc như thường', M.cua(SO_KHACH), [{ customer: 'KH-N01', from_date: kyTu('thang', HOM_NAY), to_date: '' }]);
    await page.click('[data-tabs="ct-ky"] [data-tab-key="12"]');
    await page.waitForFunction(() => !document.querySelector('.bc-cn-cho'));
    await page.click('#ct-so .bc-pager-btn[data-dir="1"]');
    await cuonToi(M, 700);
    await lam(M, () => moMenu(M, '/cong-no'));
    await lam(M, () => page.goBack());
    await giongTrang('trang một khách: rời đi rồi Quay lại vẫn đúng chỗ');
    await lam(M, () => page.click('.bc-cn-ve'));
    K.kiem('mở thẳng trang một khách rồi "←": về danh sách', await page.evaluate(() => location.hash) === '#/cong-no' && !!(await page.$('.bc-cn-khoi')));
    // Trang của người khác là một mục mới: không mang theo kỳ, trang của người trước
    await sang(M, lienKhach('KH-N24'));
    const khac = await cho1();
    K.bang('trang của người khác: mọi thứ mặc định', [khac.y, khac.so.ky, khac.so.tu, khac.hd.sap], [0, '90', tuMacDinh, 'Quá hạn ▼']);
    await dong2(M, 'giữ chỗ ở trang một khách');

    // Đang ở giữa một danh sách dài mà bấm một mục menu: màn mới bắt đầu từ đầu trang. Đo ở màn thấp: màn cao thì khung chờ ngắn hơn màn,
    // trình duyệt có lúc tự về đầu trang tuỳ máy chủ nhanh hay chậm
    const U = await mo(K, { rong: 844, cao: 390, duong: '#/cong-no?kenh=npp' });
    for (const [tu, y, toi] of [['#/cong-no?kenh=npp', 1500, '/cong-no'], ['#/cong-no', 2500, '/phai-tra'], ['#/phai-tra', 1200, '/phai-tra?loc=qua-han']]) {
        await cuonToi(U, y);
        if (toi.includes('?')) await sang(U, `#${toi}`);
        else await lam(U, () => moMenu(U, toi));
        const yMoi = await U.page.evaluate(() => Math.round(window.scrollY)), l = toi.includes('?') ? await thayKhoi(U, '#pt-ncc') : yMoi && `đang ở ${yMoi}px`;
        K.kiem(`đang cuộn ${y}px ở ${tu}, ${toi.includes('?') ? `dán đường dẫn ${toi}: xuống thẳng danh sách`
            : `bấm menu ${toi}: màn mới bắt đầu từ đầu trang`}`, !l, l);
        await U.page.evaluate(() => window.scrollTo(0, 0));
    }
    await dong2(U, 'bấm menu khi đang cuộn');

    // Đường dẫn
    for (const [duong, kenh, loc] of [['#/cong-no?kenh=mt&loc=qua-han', 'mt', 'qua-han'], ['#/cong-no?loc=tra-truoc', '', 'tra-truoc'],
        ['#/cong-no?kenh=xyz&loc=abc', '', 'dang-no'],
        ['#/cong-no?kenh=&loc=', '', 'dang-no'], ['#/cong-no?kenh=NPP', '', 'dang-no'], ['#/cong-no?khach=', '', 'dang-no'],
            ['#/cong-no?loc=vuot-han-muc&kenh=npp', 'npp', 'vuot-han-muc'], ['#/cong-no?kenh=mt&x=%E0%A4%A', 'mt', 'dang-no']]) {
        const P = await mo(K, { duong });
        await kiemDs(P, D.thu, `dán đường dẫn ${duong}`, { kenh, loc });
        await dong2(P, `đường dẫn ${duong}`);
    }
    for (const [duong, loc] of [['#/phai-tra?loc=tra-truoc', 'tra-truoc'], ['#/phai-tra?loc=dang-no', 'tat-ca']]) {
        const P = await mo(K, { duong });
        K.bang(`dán đường dẫn ${duong}`, gonDs(await doc(P, 'ds', '#pt-ncc', true)), choNcc(D.tra, { loc }));
        await dong2(P, `đường dẫn ${duong}`);
    }

    // Lịch sử trình duyệt: Safari chỉ cho ghi 100 lần trong 30 giây
    const L = await mo(K), ghi = () => L.page.evaluate(() => window.__ghi);
    const n0 = await ghi(), dau0 = await choDangXem(L);
    for (const cho of ['.bc-view-banner-title', '#cn-sub', '#cn-kpis .bc-stat', '#bc-header-title']) await L.page.click(cho, { position: { x: 5, y: 5 } });
    await L.page.waitForTimeout(300);
    const nBam = await ghi();
    K.kiem('bấm khi chưa cuộn đi đâu: không ghi gì vào lịch sử trình duyệt', nBam === n0, `${n0} → ${nBam}`);
    for (let y = 100; y <= 900; y += 100) await L.page.evaluate((v) => window.scrollTo(0, v), y);
    await L.page.waitForTimeout(400);
    const nCuon = await ghi() - nBam;
    K.kiem('cuộn một mạch chỉ ghi khi dừng tay', nCuon >= 1 && nCuon <= 3 && dau0.y === 0, nCuon);
    const n1 = await ghi();
    for (let i = 0; i < 5; i++) await L.page.evaluate(() => document.querySelector('#cn-basis').click());
    K.kiem('đứng yên bấm tiếp: không ghi thêm', await ghi() === n1, `${n1} → ${await ghi()}`);
    // Trình duyệt chặn ghi (Safari ném lỗi khi quá nhiều lần): màn vẫn chạy
    await L.page.evaluate(() => { history.replaceState = () => { throw new DOMException('quá 100 lần', 'SecurityError'); }; });
    await nutLoc(L, 'qua-han');
    await L.page.fill('.bc-cn-tim', 'NPP Thử 2');
    await L.page.waitForFunction(() => document.querySelectorAll('.bc-cn-ds tbody a').length === 5);
    K.bang('trình duyệt chặn ghi lịch sử: lọc, tìm vẫn chạy', gonDs(await doc(L, 'ds', '#cn-khach')),
        choKhach(D.thu, { loc: 'qua-han', khop: khopKhach('NPP Thử 2') }));
    await lam(L, () => L.page.click('a[data-cn-ma="KH-N24"]'));
    K.kiem('trình duyệt chặn ghi lịch sử: vẫn mở được trang một khách', (await L.page.textContent('#ct-ten')) === 'NPP Thử 24');
    await dong2(L, 'ghi lịch sử');
};

// ─── khach, ncc: trang của MỌI người ─────────────────────────────────────────
const AI = {
    khach: { kho: () => D.khach, lien: lienKhach, mot: MOT_KHACH, so: SO_KHACH, tham: 'customer', them: { v: '2' }, cho: choTrangKhach, man: 'Công nợ khách hàng' },
    ncc: { kho: () => D.ncc, lien: lienNcc, mot: MOT_NCC, so: SO_NCC, tham: 'supplier', cho: choTrangNcc, man: 'Công nợ nhà cung cấp' },
};
/** Đợi sổ tải xong (đổi kỳ không vẽ lại cả màn). */
const soXong = (M) => M.page.waitForFunction(() => { const t = document.querySelector('.bc-cn-so-than'); return t && !t.classList.contains('bc-cn-cho') &&
    !t.querySelector('.bc-skeleton'); }, null, { polling: 30 });
const nutKy = async (M, ky) => { await M.page.click(`[data-tabs="ct-ky"] [data-tab-key="${ky}"]`); await soXong(M); };
/** Trang của một người đang mở: mọi ô = API. x: {d, so}. */
async function kiemNguoi(M, ai, ma, x, hepMay, ten) {
    const { K } = M;
    K.bang(`${ten}: đầu trang, ô số, ghi chú, tuổi nợ, bảng chứng từ, dòng cộng`, await doc(M, 'nguoi'), AI[ai].cho(x.d, hepMay));
    const s = await doc(M, 'so');
    K.bang(`${ten}: sổ 90 ngày, mọi dòng ở mọi trang`, s, choSo(x.so['90'], ai, { tu: tuMacDinh }));
    const l = congLaiSo(s, x.so['90'].more);
    K.kiem(`${ten}: tự cộng lại sổ đọc trên màn thì khớp`, !l, l);
}
async function moiNguoi(K, ai, ten1) {
    const A = AI[ai];
    await Promise.all([1366, 390].map(async (rong) => {
        const M = await mo(K, { rong, vai: rong === 1366 ? 'xem' : 'qt', duong: '#/phai-tra' });
        for (const [ma, x] of Object.entries(A.kho())) {
            const ten = `${ten1} ${ma} ${rong}px`;
            M.quen();
            await sang(M, A.lien(ma));
            await kiemNguoi(M, ai, ma, x, rong < 1200, ten);
            K.bang(`${ten}: chỉ hai lần gọi máy chủ`, M.goi, [[A.mot, { [A.tham]: ma, ...A.them }], [A.so, { [A.tham]: ma, from_date: tuMacDinh, to_date: '' }]]);
        }
        await dong2(M, `${ten1}, mọi trang ${rong}px`);
    }));
}
/** Bảng hoá đơn / chứng từ sắp theo từng cột, hai chiều: ô trống luôn ở cuối, dòng bằng nhau giữ thứ tự của máy chủ. */
async function sapChungTu(K, ai, ma, rong) {
    const M = await mo(K, { rong, duong: AI[ai].lien(ma) }), { d } = AI[ai].kho()[ma], goc = AI[ai].cho(d, rong < 1200).bang, ten = `${ma} ${rong}px`;
    const khoa1 = (o) => o.split(' | ')[0], dongCua = new Map(goc.dong.map((r) => [khoa1(r[0]), r]));
    const tho = ai === 'khach' ? d.bills.map((b) => ({ ma: b.name, so: b.name, ngay: b.posting_date, han: b.due_date, qua: b.days, tong: b.total,
        con: b.owed, tra: b.paid, lai: b.returned }))
        : d.docs.map((c) => ({ ma: c.voucher, so: c.voucher, ngay: c.date, han: c.due_date, qua: c.owed < 0 || c.kind === 'refund' ? null : c.days,
            tong: c.total, con: c.owed }));
    if (tho.length < goc.dong.length) tho.push({ ma: 'Nợ không gắn được hoá đơn', so: '', ngay: null, han: null, qua: null, tong: null, con: d.unknown });
    for (const khoa of await M.page.$$eval('#ct-hd th[data-key]', (t) => t.map((x) => x.dataset.key))) {
        const chieu = [];
        for (let i = 0; i < 2; i++) {
            await cotDau(M, '#ct-hd', khoa);
            const b = await doc(M, 'bang', '#ct-hd .bc-table-wrap'), c = b.sap.endsWith('▲') ? 1 : -1;
            chieu.push(c);
            K.bang(`${ten}: chứng từ sắp theo cột ${b.sap}`, b.dong, xepTheo(tho, (r) => r[khoa], c).map((r) => dongCua.get(r.ma)));
        }
        K.kiem(`${ten}: bấm lại cột ${khoa} thì đảo chiều`, chieu[0] === -chieu[1], J(chieu));
    }
    await dong2(M, `${ten}: sắp chứng từ`);
}
/** Bốn kỳ của sổ. */
async function bonKy(K, ai, cacMa, rong) {
    const A = AI[ai], M = await mo(K, { rong, duong: A.lien(cacMa[0]) });
    for (const ma of cacMa) {
        if (ma !== cacMa[0]) await sang(M, A.lien(ma));
        for (const ky of ['thang', '12', 'het', '90']) {
            M.quen();
            await nutKy(M, ky);
            const s = await doc(M, 'so'), r = A.kho()[ma].so[ky], tu = kyTu(ky, HOM_NAY), ten = `${ma}, sổ ${ky} ${rong}px`;
            K.bang(`${ten}: hai ô ngày, dải cộng, mọi dòng`, s, choSo(r, ai, { ky, tu }));
            K.bang(`${ten}: hỏi máy chủ đúng kỳ, một lần`, M.goi, [[A.so, { [A.tham]: ma, from_date: tu, to_date: '' }]]);
            const l = congLaiSo(s, r.more);
            K.kiem(`${ten}: tự cộng lại thì khớp`, !l, l);
        }
    }
    await dong2(M, `bốn kỳ ${rong}px`);
}
NHOM.khach = async (K) => {
    if (!khongMt) {   // vài số viết tay cho các ca khó, để số chờ không chỉ là lặp lại phép tính của app
        const t = (ma, hepMay = false) => choTrangKhach(D.khach[ma].d, hepMay);
        K.bang('KH-N11: ô số viết tay', t('KH-N11').the.slice(0, 2), [['Còn phải thu', '11.204.361.118 ₫', '', []],
            ['Quá hạn', '8.694.725.321 ₫', 'danger', [['Xa nhất', '36 ngày']]]]);
        K.bang('KH-N10: hạn hôm nay, hôm qua, ngày mai', t('KH-N10').bang.dong.map((x) => x[3]), ['!1 ngày', 'hạn hôm nay', 'còn 1 ngày']);
        K.bang('KH-N03: chỉ có nợ đầu kỳ', t('KH-N03').bang.dong, [['Nợ không gắn được hoá đơn', '–', '–', '–', '–', '48.000.000']]);
        K.bang('KH-N06: vừa có hoá đơn vừa có phần không gắn được', t('KH-N06').bang.cong, ['Cộng', '', '', '', '64.250.000', '84.250.000']);
        K.bang('KH-N06, màn hẹp: dòng cộng không ghi tổng hoá đơn nhỏ hơn số còn nợ', t('KH-N06', true).bang.cong, ['Cộng', '84.250.000', '']);
        K.bang('ST-3: chuỗi chưa khai hạn', [t('ST-3', true).bang.dong, t('ST-3').ghi], [[['HD-S3-1 | 22/09/2026', '38.000.000', '– | chưa khai hạn']],
            ['Nợ là số dư sổ cái. Tính từ bảng kê thanh toán đã nạp, như mục Kênh MT của app Kế toán, thì còn nợ 38.000.000 ₫, khớp với sổ cái.', CHUA_KHAI]]);
        K.bang('KH-N02: đang vượt hạn mức', t('KH-N02').the[3], ['Hạn mức', '60.000.000 ₫', 'danger', [['Đang vượt', '35.500.000 ₫']]]);
        K.bang('KH-N08: đã dùng bao nhiêu hạn mức', t('KH-N08').the[3], ['Hạn mức', '900.000.000 ₫', '', [['Đã dùng', '38,9%']]]);
        K.bang('TT-1: đang trả trước', [t('TT-1').the[0], t('TT-1').ghi], [['Khách đang trả trước', '21.000.000 ₫', 'success', []],
            ['Tiền khách đã trả mà chưa gắn vào hoá đơn nào: 21.000.000 ₫, đã tính vào số trả trước ở trên.']]);
        K.bang('ST-4: chuỗi báo đã trả hết mà sổ cái còn nợ: nợ theo sổ cái, chưa rõ hạn', [t('ST-4').the, t('ST-4').ghi, t('ST-4').bang.dong, t('ST-4').cach], [
            [['Còn phải thu', '12.000.000 ₫', '', []], ['Quá hạn', '0 ₫', '', []], ['Chưa rõ hạn', '12.000.000 ₫', '', [['Sổ cái cao hơn bảng kê', '12.000.000 ₫']]],
                ['Hạn mức', '5.000.000 ₫', 'danger', [['Đang vượt', '7.000.000 ₫']]]],
            ['Nợ là số dư sổ cái. Tính từ bảng kê thanh toán đã nạp, như mục Kênh MT của app Kế toán, thì còn nợ 0 ₫, sổ cái cao hơn 12.000.000 ₫. '
                + 'Có thể do chuỗi đã trả mà bút toán chưa duyệt, nợ cũ hoặc nợ đầu kỳ không có trong bảng kê, hoặc tiền trả cho khách này ghi vào khách khác cùng chuỗi.',
            'Xem từng khoản lệch của cả chuỗi: app Kế toán, mục Kênh MT, mở Chuỗi thử A, bấm Vì sao lệch.'],
            [['Sổ cái cao hơn bảng kê', '–', '–', '–', '–', '–', '–', '12.000.000']],
            'Theo mục Kênh MT của app Kế toán thì không còn hoá đơn nào chưa trả, phần nợ này chỉ có trên sổ cái.']);
        K.bang('ST-1: nợ là số dư sổ cái, hoá đơn theo bảng kê, phần cao hơn ở dòng cuối', [t('ST-1').the[0], t('ST-1').the[3], t('ST-1').bang.dong.at(-1), t('ST-1').bang.cong,
            t('ST-1', true).bang.dong.at(-1), t('ST-1', true).bang.cong, t('ST-1').cach], [['Còn phải thu', '209.600.000 ₫', '', []],
            ['Hạn mức', '205.000.000 ₫', 'danger', [['Đang vượt', '4.600.000 ₫']]], ['Sổ cái cao hơn bảng kê', '–', '–', '–', '–', '–', '–', '6.000.000'],
            ['Cộng', '', '', '', '226.600.000', '20.000.000', '3.000.000', '209.600.000'], ['Sổ cái cao hơn bảng kê', '6.000.000', '–'],
            ['Cộng', '209.600.000 | đã trả 20.000.000 | trả hàng 3.000.000', ''], 'Còn nợ = tổng hoá đơn − đã trả − trả hàng, theo bảng kê thanh toán đã nạp. '
                + 'Dòng Cộng có thêm 6.000.000 ₫ sổ cái cao hơn bảng kê, không ứng với hoá đơn nào. Hạn trả = ngày hoá đơn + số ngày Kế toán khai cho khách, chưa khai thì theo hạn '
                + 'trên hoá đơn nếu sau ngày hoá đơn.']);
        const n01 = D.khach['KH-N01'].so['90'];
        K.kiem('KH-N01: sổ có đủ các loại chứng từ, hơn một trang', new Set(D.khach['KH-N01'].so.het.rows.map((r) => r.kind)).size === 6 &&
            n01.rows.length > 20, n01.rows.length);
    }
    await moiNguoi(K, 'khach', 'khách');
    await Promise.all([bonKy(K, 'khach', ['KH-N01', 'KH-N03', 'TT-1', 'ST-1', MA_LA], 1366), bonKy(K, 'khach', ['KH-N01', 'KH-N06', 'KH-0'], 390)]);
    await Promise.all([['KH-N01', 1366], ['KH-N06', 1366], ['KH-N06', 390], ...(khongMt ? [] : [['ST-1', 1366], ['ST-3', 1366]])].map(([ma, rong]) =>
        sapChungTu(K, 'khach', ma, rong)));
    const M = await mo(K, { duong: lienKhach('kh-n02') });
    await kiemNguoi(M, 'khach', 'KH-N02', D.khach['KH-N02'], false, 'mã gõ chữ thường: vẫn là khách đó');
    K.kiem('mã gõ chữ thường: sổ hỏi theo mã thật', M.cua(SO_KHACH)[0].customer === 'KH-N02', J(M.cua(SO_KHACH)));
    await dong2(M, 'mã gõ chữ thường');
    // Lẻ đúng nửa đồng: thẻ (số dương) và sổ (số âm) vẫn ghi cùng một số
    const L = await mo(K, { duong: lienKhach('TT-1'), truoc: async (p) => {
        await suaApi(MOT_KHACH, (d) => ({ ...d, advance: 501.5 }))(p);
        await suaApi(SO_KHACH, (r) => ({ ...r, closing: -501.5 }))(p); } });
    K.bang('số dư lẻ nửa đồng: thẻ và sổ cùng một số', [(await doc(L, 'nguoi')).the[0].slice(0, 2), (await doc(L, 'so')).dai[3]],
        [['Khách đang trả trước', '502 ₫'], '= còn nợ -502']);
    await dong2(L, 'lẻ nửa đồng');
    // Trả lại khách nhiều hơn khách trả: nói thành lời phần nhiều hơn đã nằm ở số nào, không in số âm trơ
    await Promise.all([['KH-N02', -7e6, 390, `${TRA_LAI_NHIEU}7.000.000 ₫, đã cộng vào số còn phải thu ở trên.`],
        ['TT-1', -7e6, 1366, `${TRA_LAI_NHIEU}7.000.000 ₫, đã trừ vào số trả trước ở trên.`], ['TT-1', -0.4, 390, undefined]].map(async ([ma, v, rong, cau]) => {
        const sua = (d) => ({ ...d, unallocated: v }), ten = `${ma}, tiền chưa gắn hoá đơn ${v} đồng, ${rong}px`;
        const T = await mo(K, { rong, duong: lienKhach(ma), truoc: suaApi(MOT_KHACH, sua) }), thay = await doc(T, 'nguoi');
        K.bang(`${ten}: mọi ô, ghi chú, bảng hoá đơn`, thay, choTrangKhach(sua(D.khach[ma].d), rong < 1200));
        K.bang(`${ten}: câu viết tay`, thay.ghi.at(-1), cau);
        await dong2(T, ten);
    }));
    if (!khongMt) await kiemSieuThi(K);
};
/** Trang một siêu thị khi sổ cái và bảng kê lệch nhau theo các kiểu seed không có. Số viết tay; cả trang còn phải khớp với choTrangKhach. */
async function kiemSieuThi(K) {
    const goc = D.khach['ST-1'].d, tr = 1e6, hoaDon = goc.bills.filter((b) => !b.ledger_only);
    // Bớt vào hoá đơn cũ nhất: tuổi nợ, quá hạn cũng bớt theo
    const bot = (n, them = {}) => (d) => {
        const bills = hoaDon.map((b) => ({ ...b })), buckets = { ...d.buckets, unknown: 0 };
        let con = n;
        for (const b of [...bills].reverse()) { const v = Math.min(con, b.owed); b.owed -= v; con -= v;
            buckets[b.days <= 0 ? 'current' : b.days <= 30 ? 'b1' : b.days <= 60 ? 'b2' : 'b3'] -= v; }
        const no = cong(bills, (b) => b.owed);
        return { ...d, bills: bills.filter((b) => b.owed), buckets, unknown: 0, above: 0, gl_balance: no, receivable: no, overdue: d.overdue - Math.min(n, d.overdue),
            max_days: Math.max(0, ...bills.filter((b) => b.owed).map((b) => b.days)), over_limit: no > d.credit_limit, ...them };
    };
    const KE = 'Tính từ bảng kê thanh toán đã nạp, như mục Kênh MT của app Kế toán, thì còn nợ 203.600.000 ₫, ';
    await Promise.all([
        ['sổ cái thấp hơn bảng kê 40 triệu', bot(40 * tr), KE + 'sổ cái thấp hơn 40.000.000 ₫. Có thể do tiền đã ghi sổ mà bảng kê chưa nạp', (x) =>
            [x.the[1], x.the[2], x.bang.dong.length, x.cach], [['Quá hạn', '100.000.000 ₫', 'danger', [['Xa nhất', '44 ngày'], ['Theo bảng kê', '140.000.000 ₫']]],
            ['Chưa rõ hạn', '0 ₫', '', []], 9, CACH_BOT + LUAT_HAN]],
        ['sổ cái khớp bảng kê', bot(0), KE + 'khớp với sổ cái.', (x) => [x.the[0][1], x.the[2], x.bang.cong[0]], ['203.600.000 ₫', ['Chưa rõ hạn', '0 ₫', '', []],
            'Cộng 11 hoá đơn']],
        ['lệch 900 đồng do làm tròn thì coi như khớp', bot(0, { gl_balance: 203_600_900, receivable: 203_600_900 }), KE + 'khớp với sổ cái.', (x) => x.the[0][1],
            '203.600.900 ₫'],
        ['hoá đơn ghi ngày sau: nợ gồm cả, so với bảng kê thì cả hai đều kể', (d) => ({ ...d, gl_balance: d.gl_balance + 250 * tr, receivable: d.receivable + 250 * tr,
            statement_open: d.statement_open + 250 * tr, gl_later: 250 * tr, bills: [{ name: 'HD-MAI', posting_date: '2026-10-29', due_date: '2026-11-28', days: -32, total: 250 * tr, owed: 250 * tr, paid: 0, returned: 0 },
                ...d.bills] }), KE + 'sổ cái cao hơn 6.000.000 ₫ (sổ cái gồm cả 250.000.000 ₫ ghi ngày sau hôm nay). Có thể do chuỗi đã trả', (x) => x.the[0][1], '459.600.000 ₫'],
        ['phiếu thu ghi ngày sau: sổ cái đã trừ nên hoá đơn cũ đã bớt', bot(20 * tr, { gl_later: -20 * tr }), KE
            + 'sổ cái thấp hơn 20.000.000 ₫ (sổ cái đã trừ 20.000.000 ₫ ghi ngày sau hôm nay). Có thể do tiền đã ghi sổ mà bảng kê chưa nạp', (x) => [x.the[0][1], x.cach], ['183.600.000 ₫', CACH_BOT + LUAT_HAN]],
        ['phần ghi ngày sau dưới một đồng thì không nói', (d) => ({ ...d, gl_later: 0.3 }), KE + 'sổ cái cao hơn 6.000.000 ₫. Có thể', (x) => x.ghi.length, 2],
        ['sổ cái ghi khách đang trả trước mà bảng kê còn nợ', (d) => ({ ...d, bills: [], buckets: Object.fromEntries(Object.keys(d.buckets).map((k) => [k, 0])),
            gl_balance: -8 * tr, receivable: 0, advance: 8 * tr, overdue: 0, unknown: 0, above: 0, max_days: 0, over_limit: false, unallocated: 8 * tr }),
        KE + 'sổ cái thấp hơn 211.600.000 ₫.', (x) => [x.the[0], x.the[1], x.trong, x.ghi[2]], [['Khách đang trả trước', '8.000.000 ₫', 'success', []],
            ['Quá hạn', '0 ₫', '', [['Theo bảng kê', '140.000.000 ₫']]], ['Theo sổ cái thì không còn hoá đơn nào nợ',
            'Tính từ bảng kê thì còn 203.600.000 ₫ chưa thấy trả, nhưng các khoản ghi giảm nợ trên sổ cái đã đủ trừ hết nên không tính là nợ.'],
            'Tiền khách đã trả mà chưa gắn vào hoá đơn nào: 8.000.000 ₫, đã tính vào số trả trước ở trên.']],
        ['hai nơi đều hết nợ', (d) => ({ ...d, bills: [], buckets: Object.fromEntries(Object.keys(d.buckets).map((k) => [k, 0])), gl_balance: 0, receivable: 0, overdue: 0,
            unknown: 0, above: 0, max_days: 0, over_limit: false, statement: 900, statement_overdue: 0, statement_open: 900 }), 'thì còn nợ 900 ₫, khớp với sổ cái.',
        (x) => [x.trong, x.cach], [['Không có hoá đơn nào còn nợ', ''], '']],
        ['vừa có hoá đơn chưa khai hạn vừa cao hơn bảng kê', (d) => ({ ...d, unknown: 21 * tr, buckets: { ...d.buckets, unknown: 21 * tr, current: d.buckets.current - 15 * tr },
            bills: d.bills.map((b, i) => (i ? b : { ...b, due_date: null, days: null })) }), KE + 'sổ cái cao hơn 6.000.000 ₫.', (x) => [x.the[2], x.ghi.slice(1)],
        [['Chưa rõ hạn', '21.000.000 ₫', '', [['Hoá đơn chưa khai hạn', '15.000.000 ₫'], ['Sổ cái cao hơn bảng kê', '6.000.000 ₫']]], [XEM_LECH_CHUOI('Chuỗi thử A'), CHUA_KHAI]]],
        ['sổ cái thấp hơn, khách chưa khai chuỗi: không có chỗ nào để xem', (d) => ({ ...bot(40 * tr)(d), profile: { ...d.profile, chain: null } }), KE
            + 'sổ cái thấp hơn 40.000.000 ₫. Có thể', (x) => x.ghi.length, 1],
        ['sổ cái thấp hơn, tên chuỗi có thẻ HTML', (d) => ({ ...bot(40 * tr)(d), profile: { ...d.profile, chain: 'Chuỗi <i>thử Z' } }), KE + 'sổ cái thấp hơn 40.000.000 ₫. Có thể',
            (x) => x.ghi.slice(1), [XEM_LECH_CHUOI('Chuỗi <i>thử Z')]],
        ['không đọc được bảng kê: tính như khách khác, có nói ra', ({ statement, statement_overdue, statement_open, above, gl_later, ...d }) => ({ ...d,
            meta: { ...d.meta, basis: 'gl', mt_error: true }, bills: hoaDon.map(({ paid, returned, ledger_only, ...b }) => b) }), HONG_KE_KHACH, (x) => [x.ghi.length, x.bang.cot],
        [1, ['Hoá đơn', 'Ngày', 'Hạn', 'Quá hạn', 'Tổng hoá đơn', 'Còn nợ']], 1366],
        ['máy chủ bản cũ, nợ theo bảng kê', ({ statement, statement_overdue, statement_open, above, ...d }) => ({ ...d, bills: hoaDon, receivable: 203_600_000, unknown: 0,
            buckets: { ...d.buckets, unknown: 0 }, unallocated: 5 * tr }), 'Nợ của khách này tính theo bảng kê thanh toán của chuỗi. Số dư trên sổ cái: 209.600.000 ₫.', (x) => [x.the[0][1], x.cach, x.ghi[1]],
        ['203.600.000 ₫', `Còn nợ = tổng hoá đơn − đã trả − trả hàng, theo bảng kê thanh toán đã nạp.${LUAT_HAN}`, 'Tiền khách đã trả mà chưa gắn vào hoá đơn nào: 5.000.000 ₫.']],
        ['máy chủ bản cũ, trả lại khách nhiều hơn khách trả', ({ statement, statement_overdue, statement_open, above, ...d }) => ({ ...d, bills: hoaDon, receivable: 203_600_000,
            unknown: 0, buckets: { ...d.buckets, unknown: 0 }, unallocated: -5 * tr }), 'Nợ của khách này tính theo bảng kê thanh toán của chuỗi.', (x) => x.ghi[1], `${TRA_LAI_NHIEU}5.000.000 ₫.`],
        ['trả lại khách nhiều hơn khách trả', (d) => ({ ...d, unallocated: -4 * tr }), KE + 'sổ cái cao hơn 6.000.000 ₫.', (x) => x.ghi.at(-1),
            `${TRA_LAI_NHIEU}4.000.000 ₫, đã cộng vào số còn phải thu ở trên.`],
    ].map(async ([ten, sua, cau, layRa, cho, rong1], i) => {
        const rong = rong1 || (i % 2 ? 1366 : 390), S = await mo(K, { rong, duong: lienKhach('ST-1'), truoc: suaApi(MOT_KHACH, sua) }), thay = await doc(S, 'nguoi');
        K.bang(`siêu thị, ${ten} ${rong}px: mọi ô, ghi chú, bảng hoá đơn, dòng cộng`, thay, choTrangKhach(sua(JSON.parse(J(goc))), rong < 1200));
        K.kiem(`siêu thị, ${ten}: câu so với bảng kê`, thay.ghi[0].includes(cau) && !thay.ghi.join(' ').includes('NaN'), thay.ghi[0]);
        K.bang(`siêu thị, ${ten}: số viết tay`, layRa(thay), cho);
        await dong2(S, `siêu thị, ${ten}`);
    }));
}

// ─── ncc: #/phai-tra ─────────────────────────────────────────────────────────
async function kiemPhaiTra(M, d, ten) {
    const { K, page } = M, { ap, cash } = d;
    K.bang(`${ten}: các mục đúng thứ tự`, await page.$$eval('#bc-view .bc-section-title, #bc-view .bc-card-title',
        (e) => e.map((x) => x.textContent.trim()).filter(Boolean)),
        ['Tuổi nợ phải trả', 'Công nợ từng nhà cung cấp', 'Nhà cung cấp phải trả nhiều nhất', 'Sắp đến hạn trả', 'Số dư quỹ']);
    K.bang(`${ten}: bốn ô số`, await page.evaluate(() => window.__cn.the(document.getElementById('pt-kpis'))), [
        ['Phải trả nhà cung cấp', gon(ap.total), '', [['Quá hạn', gon(ap.overdue)]]],
        [`Đến hạn ${d.meta.due_ahead} ngày tới`, gon(ap.due.upcoming_total), 'warning', [['Số hoá đơn', so(ap.due.upcoming_count)]]],
        ['Quá hạn chưa trả', gon(ap.due.overdue_total), 'danger', [['Số hoá đơn', so(ap.due.overdue_count)]]],
        ['Quỹ tiền', gon(cash.total), 'success', [['Tiền mặt', gon(cash.cash)], ['Ngân hàng', gon(cash.bank)]]]]);
    K.bang(`${ten}: tuổi nợ phải trả`, await page.$$eval('#pt-aging .bc-kpi', (e) =>
        e.map((k) => [k.querySelector('.bc-kpi-label').textContent.trim(), k.querySelector('.bc-kpi-value').textContent.trim(),
        k.querySelector('.bc-txt-danger') !== null])), d.meta.buckets.map((b) =>
            [b.label, gon(ap.buckets[b.key]), b.key !== 'current' && ap.buckets[b.key] > 0]));
    // Bảng "phải trả nhiều nhất" lấy từ chính danh sách: cùng số phải trả, cùng số ngày với dòng của người đó
    const top = await doc(M, 'bang', '#pt-top .bc-table-wrap');
    K.bang(`${ten}: phải trả nhiều nhất = mười dòng đầu của danh sách`, { cot: top.cot, dong: top.dong }, {
        cot: ['Nhà cung cấp', 'Phải trả', 'Quá hạn xa nhất'], dong: d.suppliers.filter((r) => r.outstanding > 0).slice(0, 10).map((r) =>
            [r.supplier, tien(r.outstanding), r.max_days ? `!${so(r.max_days)} ngày` : 'Trong hạn']) });
    const den = await doc(M, 'bang', '#pt-due .bc-table-wrap');
    K.bang(`${ten}: sắp đến hạn trả`, den.dong, ap.due.rows.map((r) => [r.supplier, ngay(r.due_date),
        r.days_to_due ? `${so(r.days_to_due)} ngày` : 'Hôm nay', tien(r.amount)]));
    const quy = await doc(M, 'bang', '#pt-cash .bc-table-wrap');
    K.bang(`${ten}: số dư quỹ`, { dong: quy.dong, cong: quy.cong }, { dong: [...cash.rows].sort((a, b) => b.balance - a.balance).map((r) =>
        [r.account, { Cash: 'Tiền mặt', Bank: 'Ngân hàng' }[r.type], tien(r.balance)]),
        cong: ['Tổng', '', tien(cash.total)] });
}
const nutNcc = (d, loc) => [['tat-ca', 'Tất cả'], ['qua-han', 'Quá hạn'], ['tra-truoc', 'Trả trước']].map(([k, t]) =>
    ({ khoa: k, chu: `${t}${so(d.suppliers.filter(LOC_NCC[k]).length)}`, chon: k === loc, aria: String(k === loc) }));
NHOM.ncc = async (K) => {
    const d = D.tra;
    // Cộng danh sách = số ở đầu màn (kể cả khoản âm)
    K.bang('cộng mọi nhà cung cấp = tổng phải trả, từng ô tuổi nợ', [cong(d.suppliers, (r) => r.outstanding),
        ...d.meta.buckets.map((b) => cong(d.suppliers, (r) => r.buckets[b.key]))],
        [d.ap.total, ...d.meta.buckets.map((b) => d.ap.buckets[b.key])]);
    const t = (ma, hepMay = false) => choTrangNcc(D.ncc[ma].d, hepMay);
    K.bang('NCC-01: số viết tay — trả trước và hàng trả lại để trống hai cột hạn', t('NCC-01').bang.dong.filter((x) => x[5].startsWith('-')).sort(), [
        ['HM-01-TRA | Trả hàng', ngay(lui(HOM_NAY, 18)), '–', '–', '-6.500.000', '-6.500.000'],
            ['PC-01-TRUOC | Trả trước', ngay(lui(HOM_NAY, 50)), '–', '–', '–', '-90.000.000']]);
    K.bang('NCC-13: chi trước rồi mới đối trừ, chỉ còn một hoá đơn', t('NCC-13').bang.dong,
        [['HM-13-2 | Hoá đơn mua', '20/09/2026', '20/10/2026', '!7 ngày', '25.000.000', '25.000.000']]);
    K.bang('NCC-14: nhận lại tiền không phải khoản trả trễ', [t('NCC-14').bang.dong.find((x) => x[0].startsWith('PT-14')), t('NCC-14').the[1]],
        [['PT-14-HOAN | Nhận lại tiền', '24/10/2026', '–', '–', '–', '8.000.000'], ['Quá hạn', '-7.000.000 ₫', '', []]]);
    K.bang('NCC-02: mình chỉ trả trước', t('NCC-02').the[0], ['Mình đang trả trước', '34.000.000 ₫', 'success', []]);
    await Promise.all([['xem', 1366], ['qt', 390]].map(async ([vai, rong]) => {
        const ten = `${vai === 'qt' ? 'quản trị' : 'người xem'} ${rong}px`, M = await mo(K, { vai, rong, duong: '#/phai-tra' }), { page } = M;
        K.bang(`${ten}: chỉ gọi máy chủ một lần, xin kèm danh sách`, M.goi.filter(([m]) => m !== 'bc.api.ai.get_badge'), [[PHAI_TRA, { detail: '1' }]]);
        await kiemPhaiTra(M, d, ten);
        K.bang(`${ten}: đầu trang ghi ngày, công ty`, await page.textContent('#pt-sub'), `Số liệu ngày ${ngay(HOM_NAY)} · tiền gồm VAT · ${d.meta.company}`);
        M.quen();
        for (const loc of ['tat-ca', 'qua-han', 'tra-truoc']) {
            if (loc !== 'tat-ca') await nutLoc(M, loc);
            const s = await doc(M, 'ds', '#pt-ncc', true), dau = await doc(M, 'dau', '#pt-ncc');
            K.bang(`${ten}, lọc ${loc}: mọi ô của mọi dòng, dòng cộng, ghi chú`, gonDs(s), choNcc(d, { loc }));
            K.bang(`${ten}, lọc ${loc}: số đếm trên các nút, không có nút kênh`, { loc: dau.loc, kenh: dau.kenh }, { loc: nutNcc(d, loc), kenh: [] });
            K.kiem(`${ten}, lọc ${loc}: đường dẫn`, await page.evaluate(() => location.hash) === `#/phai-tra${loc === 'tat-ca' ? '' : `?loc=${loc}`}`);
        }
        await nutLoc(M, 'tat-ca');
        const lien = await page.$$eval('#pt-ncc a[data-cn-ma], #pt-top a[data-cn-ma]',
            (as) => as.filter((a) => a.getAttribute('href') !== `#/phai-tra?ncc=${encodeURIComponent(a.dataset.cnMa)}`).length);
        K.kiem(`${ten}: tên là đường dẫn mở trang của đúng nhà cung cấp`, lien === 0, lien);
        for (const [q, coAi] of [['nha cung cap thu 1', 5], ['NCC-03', 1], ['  công ty   THỬ ', 1]]) {
            await tim(M, q);
            const s = await doc(M, 'ds', '#pt-ncc', true);
            K.bang(`${ten}: tìm "${q}"`, gonDs(s), choNcc(d, { khop: khopChu((r) => [r.supplier, r.supplier_id], q) }));
            K.kiem(`${ten}: tìm "${q}" ra ${coAi} nơi`, s.khoi[0]?.bang.dong.length === coAi, s.khoi[0]?.bang.dong.length);
        }
        await tim(M, 'khong co');
        K.bang(`${ten}: tìm không thấy`, (await doc(M, 'ds', '#pt-ncc')).trong,
            ['Không có ai khớp “khong co”', 'Nhà cung cấp không còn chứng từ nào chưa tất toán thì không có trong danh sách này.']);
        await nutLoc(M, 'tra-truoc');
        await tim(M, 'thử 12');
        K.bang(`${ten}: có ở mục khác thì nói mục nào`, (await doc(M, 'ds', '#pt-ncc')).trong, ['Không có ai khớp “thử 12”', 'Có ở mục Tất cả.']);
        await tim(M, '');
        await nutLoc(M, 'tat-ca');
        for (const [khoa, nhan, lay, chieuDau] of [['supplier', 'Nhà cung cấp', (r) => r.supplier, 1], ['overdue', 'Quá hạn', (r) => r.overdue, -1],
            ['b1', '1–30 ngày', (r) => r.buckets.b1, -1]]) {
            for (const chieu of [chieuDau, -chieuDau]) {
                await cotDau(M, '.bc-cn-khoi', khoa);
                const b = (await doc(M, 'ds', '#pt-ncc', true)).khoi[0].bang, cho = choNcc({ ...d, suppliers: xepTheo(d.suppliers, lay, chieu) }).khoi[0].bang;
                K.bang(`${ten}: sắp theo ${nhan} ${chieu > 0 ? 'tăng' : 'giảm'}`, { sap: b.sap, dong: b.dong },
                    { sap: `${nhan} ${chieu > 0 ? '▲' : '▼'}`, dong: cho.dong });
            }
        }
        K.kiem(`${ten}: lọc, tìm, sắp xếp không gọi máy chủ`, !M.goi.length, J(M.goi));
        // Đường dẫn sang mục Trả trước của Phải thu
        await lam(M, () => page.click('.bc-cn-ghi a[href="#/cong-no?loc=tra-truoc"]'));
        K.bang(`${ten}: "Phải thu, mục Trả trước" mở đúng mục`, gonDs(await doc(M, 'ds', '#cn-khach', true)), choKhach(D.thu, { loc: 'tra-truoc' }));
        await dong2(M, ten);
    }));
    await moiNguoi(K, 'ncc', 'nhà cung cấp');
    await Promise.all([bonKy(K, 'ncc', ['NCC-01', 'NCC-14', 'NCC-0'], 1366), bonKy(K, 'ncc', ['NCC-01', 'NCC-02'], 390)]);
    await Promise.all([['NCC-01', 1366], ['NCC-14', 390]].map(([ma, rong]) => sapChungTu(K, 'ncc', ma, rong)));
    // Các ca seed không có: không nợ ai, không khoản âm nào, hoá đơn trả hàng có ghi hạn
    const A = await mo(K, { duong: '#/phai-tra', truoc: suaApi(PHAI_TRA, (x) =>
        ({ ...x, suppliers: [], ap: { ...x.ap, total: 0, overdue: 0, buckets: Object.fromEntries(Object.keys(x.ap.buckets).map((b) => [b, 0])) } })) });
    for (const [loc, chu] of [['tat-ca', 'Không có công nợ phải trả'], ['qua-han', 'Không có khoản quá hạn'],
        ['tra-truoc', 'Không có nhà cung cấp nào mình trả trước']]) {
        await nutLoc(A, loc);
        K.bang(`không nợ ai, mục ${loc}: nói rõ`, (await doc(A, 'ds', '#pt-ncc')).trong, [chu, '']);
    }
    K.bang('không nợ ai: khung phải trả nhiều nhất', await A.page.evaluate(() => window.__cn.trong(document.getElementById('pt-top'))),
        ['Không có công nợ phải trả', '']);
    await dong2(A, 'không nợ ai');
    const duong0 = (x) => ({ ...x, suppliers: x.suppliers.filter((r) => Object.values(r.buckets).every((v) => v >= 0)) });
    const B = await mo(K, { duong: '#/phai-tra', truoc: suaApi(PHAI_TRA, duong0) });
    K.bang('không có khoản âm thì không có câu giải thích số âm', (await doc(B, 'ds', '#pt-ncc')).khoi[0].ghi, [GHI_SANG_THU]);
    await dong2(B, 'không có khoản âm');
    for (const rong of [1366, 390]) {
        const traHang = (x) => ({ ...x, docs: x.docs.map((c) => (c.voucher === 'HM-01-TRA' ? { ...c, due_date: c.date } : c)) });
        const C = await mo(K, { rong, duong: lienNcc('NCC-01'), truoc: suaApi(MOT_NCC, traHang) });
        K.bang(`hàng trả lại có ghi hạn trên chứng từ ${rong}px: vẫn để trống hai cột hạn, quá hạn`,
            (await doc(C, 'nguoi')).bang.dong.find((x) => x[0].startsWith('HM-01-TRA')),
            choTrangNcc(traHang(D.ncc['NCC-01'].d), rong < 1200).bang.dong.find((x) => x[0].startsWith('HM-01-TRA')));
        await dong2(C, `hàng trả lại có ghi hạn ${rong}px`);
    }
};

// ─── so: sổ chi tiết công nợ, gõ ngày ────────────────────────────────────────
/** Gõ một ngày vào ô ngày bằng bàn phím, như tay người: mỗi phím cách nhau `nhip` mili giây (đồng hồ giả). Thứ tự ngày / tháng theo ngôn ngữ trình duyệt. */
async function goNgay(M, o, iso, nhip = 100, soPhim = 8) {
    const { page } = M, [y, th, n] = iso.split('-');
    if (M.kieu === undefined) {
        M.kieu = await page.evaluate(() => new Intl.DateTimeFormat(undefined).formatToParts(new Date(2003, 10, 25)).filter((p) =>
            p.type !== 'literal').map((p) => p.type[0]).join(''));
    }
    const chu = [...M.kieu].map((k) => ({ d: n, m: th, y }[k])).join('');
    await page.locator(`[data-ngay="${o}"]`).focus();
    for (let i = 0; i < 2; i++) await page.keyboard.press('ArrowLeft');   // ô đang được chọn sẵn thì con trỏ còn ở phần năm
    for (const k of chu.slice(0, soPhim)) { await page.keyboard.press(k); await page.clock.runFor(nhip); }
}
const giaDongHo = async (M) => { await M.page.clock.pauseAt(new Date('2026-10-27T11:00:00')); };
/** Đợi vài nhịp thật để lời gọi (nếu có) kịp đi. */
const doiGoi = (M) => M.page.evaluate(() => fetch('/bc', { headers: { 'x-thu': '1' } }).then((r) => r.text()).then(() => 0));
NHOM.so = async (K) => {
    const ma = 'KH-N01', x = D.khach[ma];
    for (const rong of [1366, 390]) {
        const M = await mo(K, { rong, duong: lienKhach(ma), dongHo: true }), { page } = M, T = (n) => `${n} ${rong}px`;
        const hoi = (tu, den) => ({ customer: ma, from_date: tu, to_date: den }), sai = async () => (await doc(M, 'so', false)).sai;
        const that = async (tu, den) => (await api(page, SO_KHACH, hoi(tu, den))).tin;
        await giaDongHo(M);
        M.quen();
        // Gõ liền tám số: mỗi phím ra một ngày khác, chỉ hỏi máy chủ một lần sau khi ngừng tay nửa giây
        await goNgay(M, 'from', '2026-09-15', 120);
        await page.clock.runFor(370);
        await doiGoi(M);
        K.bang(T('đang gõ và chưa ngừng tay đủ nửa giây: chưa hỏi máy chủ'), M.cua(SO_KHACH), []);
        await page.clock.runFor(20);
        await soXong(M);
        await doiGoi(M);
        K.bang(T('gõ liền tám số: hỏi đúng một lần'), M.cua(SO_KHACH), [hoi('2026-09-15', '')]);
        const mot1 = await that('2026-09-15', '');
        K.bang(T('kỳ tự gõ từ 15/09: mọi dòng, không nút kỳ nào sáng'), await doc(M, 'so'), choSo(mot1, 'khach', { ky: '', tu: '2026-09-15' }));
        // Rời ô thì xem ngay, không đợi nửa giây
        M.quen();
        await goNgay(M, 'to', '2026-10-10', 30);
        await page.evaluate(() => document.activeElement.blur());
        await soXong(M);
        await doiGoi(M);
        K.bang(T('gõ xong rời ô: xem ngay, một lần'), M.cua(SO_KHACH), [hoi('2026-09-15', '2026-10-10')]);
        await page.clock.runFor(2000);
        await doiGoi(M);
        K.kiem(T('gõ xong rời ô: không hỏi lại lần nữa'), M.cua(SO_KHACH).length === 1, J(M.cua(SO_KHACH)));
        const hai = await that('2026-09-15', '2026-10-10'), cho2 = choSo(hai, 'khach', { ky: '', tu: '2026-09-15', den: '2026-10-10' });
        const s2 = await doc(M, 'so');
        K.bang(T('kỳ 15/09 – 10/10: dải cộng ghi "đến" ngày cuối, mọi dòng'), s2, cho2);
        K.kiem(T('kỳ 15/09 – 10/10: tự cộng lại thì khớp'), !congLaiSo(s2), congLaiSo(s2));
        // Ngày sai: báo một câu, giữ nguyên sổ của kỳ xem trước, không hỏi máy chủ
        M.quen();
        const giu = async (nhan, cau, o) => {
            await page.clock.runFor(1000);   // ô không ra một ngày nào thì chờ một giây, cho người gõ chậm
            await doiGoi(M);
            const s = await doc(M, 'so');
            K.bang(T(`${nhan}: báo một câu`), s.sai, cau);
            K.bang(T(`${nhan}: sổ vẫn là kỳ xem trước`), { dai: s.dai, bang: s.bang }, { dai: cho2.dai, bang: cho2.bang });
            K.bang(T(`${nhan}: không hỏi máy chủ`), M.cua(SO_KHACH), []);
            if (o) K.bang(T(`${nhan}: ô ngày còn nguyên chữ đang gõ`), await page.$eval(`[data-ngay="${o[0]}"]`, (e) => [e.value, e.validity.badInput]), o[1]);
        };
        await goNgay(M, 'from', '2026-11-31');
        await giu('ngày không có thật (31/11)', 'Ngày chưa đủ hoặc không có thật. Sổ bên dưới vẫn là kỳ xem trước đó.', ['from', ['', true]]);
        await goNgay(M, 'from', '2026-10-20');
        await giu('từ ngày sau đến ngày', 'Từ ngày phải trước đến ngày.', ['from', ['2026-10-20', false]]);
        await goNgay(M, 'from', '2026-09-01', 100, 6);   // năm mới gõ "20"
        await giu('năm mới gõ hai chữ số', 'Năm phải đủ bốn chữ số.', ['from', ['0020-09-01', false]]);
        await page.locator('[data-ngay="to"]').focus();
        await page.keyboard.press('Backspace');
        await giu('xoá dở một phần ngày', 'Ngày chưa đủ hoặc không có thật. Sổ bên dưới vẫn là kỳ xem trước đó.', ['to', ['', true]]);
        // Đang báo lỗi mà bấm một kỳ chọn sẵn: hết báo, hai ô ngày về đúng kỳ đó
        await nutKy(M, 'thang');
        await doiGoi(M);
        K.bang(T('đang báo lỗi, bấm Tháng này: hết báo, sổ đúng kỳ'), await doc(M, 'so'),
            choSo(x.so.thang, 'khach', { ky: 'thang', tu: kyTu('thang', HOM_NAY) }));
        await page.clock.runFor(1500);
        await doiGoi(M);
        K.bang(T('không còn lượt đợi cũ nào chạy tiếp'), [M.cua(SO_KHACH), await sai()], [[hoi(kyTu('thang', HOM_NAY), '')], '']);
        // Chọn trên lịch (không có phím nào vừa gõ): xem ngay
        await page.clock.runFor(3000);
        M.quen();
        await page.fill('[data-ngay="from"]', '2026-08-01');
        await soXong(M);
        await doiGoi(M);
        K.bang(T('chọn trên lịch: xem ngay, không đợi'), M.cua(SO_KHACH), [hoi('2026-08-01', '')]);
        await page.fill('[data-ngay="to"]', '2026-08-01');
        await soXong(M);
        const motNgay = await that('2026-08-01', '2026-08-01');
        K.bang(T('kỳ một ngày (từ = đến) xem được'), await doc(M, 'so'), choSo(motNgay, 'khach', { ky: '', tu: '2026-08-01', den: '2026-08-01' }));
        // Bỏ trống cả hai ô = Tất cả
        await page.fill('[data-ngay="to"]', '');
        await soXong(M);
        M.quen();
        await page.fill('[data-ngay="from"]', '');
        await soXong(M);
        K.bang(T('bỏ trống cả hai ô: là Tất cả'), [M.cua(SO_KHACH), (await doc(M, 'so', false)).ky], [[hoi('', '')], 'het']);
        // Chọn lại đúng ngày đang xem thì không hỏi lại
        M.quen();
        await page.fill('[data-ngay="from"]', '');
        await page.locator('[data-ngay="from"]').focus();
        await page.evaluate(() => document.activeElement.blur());
        await doiGoi(M);
        K.bang(T('bấm vào ô ngày rồi rời ra mà không đổi gì: không hỏi lại'), M.cua(SO_KHACH), []);
        // Năm ngoài khoảng: chọn trên lịch hay dán vào
        await page.fill('[data-ngay="from"]', '0999-05-01');
        K.bang(T('năm trước 1900'), await sai(), 'Năm phải đủ bốn chữ số.');
        await page.fill('[data-ngay="from"]', '12026-05-01');
        K.bang(T('năm năm chữ số'), await sai(), 'Năm phải đủ bốn chữ số.');
        await doiGoi(M);
        K.bang(T('năm sai: không hỏi máy chủ'), M.cua(SO_KHACH), []);
        // Sổ trống, dư đầu còn nguyên
        await page.fill('[data-ngay="from"]', '2026-01-10');
        await page.fill('[data-ngay="to"]', '2026-01-20');
        await soXong(M);
        const rongKy = await that('2026-01-10', '2026-01-20');
        K.kiem(T('sổ trống: seed có dư đầu'), !rongKy.rows.length && rongKy.opening === 33e6, J(rongKy));
        K.bang(T('sổ trống: nói rõ, vẫn đủ dải cộng'), await doc(M, 'so'), choSo(rongKy, 'khach', { ky: '', tu: '2026-01-10', den: '2026-01-20' }));
        await dong2(M, T('gõ ngày'));
    }

    // Đồng hồ thật, gõ nhanh: cũng một lần hỏi
    const G = await mo(K, { duong: lienKhach(ma) });
    G.quen();
    await G.page.locator('[data-ngay="from"]').focus();
    const thuTu = await G.page.evaluate(() => new Intl.DateTimeFormat(undefined).formatToParts(new Date(2003, 10, 25)).filter((p) =>
        p.type !== 'literal').map((p) => p.type[0]).join(''));
    await G.page.keyboard.type([...thuTu].map((k) => ({ d: '05', m: '10', y: '2026' }[k])).join(''));
    await G.page.waitForTimeout(900);
    await soXong(G);
    K.bang('đồng hồ thật, gõ nhanh tám số: hỏi đúng một lần', G.cua(SO_KHACH), [{ customer: ma, from_date: '2026-10-05', to_date: '' }]);
    await dong2(G, 'đồng hồ thật');

    // Sang trang của sổ: 20 dòng một trang, tiêu đề cột không bấm được (số dư luỹ kế chỉ đúng theo thứ tự ngày)
    const P = await mo(K, { duong: lienKhach(ma) }), pg = P.page, n = x.so['90'].rows.length;
    K.bang('sổ: cột không sắp xếp được', await pg.$$eval('#ct-so th', (t) => t.filter((e) => e.classList.contains('bc-sortable') ||
        e.dataset.dtSort).length), 0);
    P.quen();
    await pg.click('#ct-so .bc-pager-btn[data-dir="1"]');
    const t2 = (await doc(P, 'so', false)).bang;
    K.bang('sổ trang 2: dòng 21 trở đi', [t2.trang, t2.dong.map((r) => r[0])], [chuTrang(n, 2, 20),
        choSo(x.so['90'], 'khach').bang.dong.slice(20, 40).map((r) => r[0])]);
    await nutKy(P, '12');
    K.bang('đổi kỳ thì về trang 1', (await doc(P, 'so', false)).bang.trang, chuTrang(x.so['12'].rows.length, 1, 20));
    K.kiem('sang trang không hỏi máy chủ, đổi kỳ hỏi một lần', P.goi.length === 1, J(P.goi));
    const mau = await pg.evaluate(() => ['tang', 'giam'].map((k) => getComputedStyle([...document.querySelectorAll(`.bc-cn-${k} span`)].find((e) =>
        !e.classList.contains('bc-muted'))).color));
    K.kiem('số tăng và số giảm khác màu', mau[0] !== mau[1] && mau.length === 2, J(mau));
    await dong2(P, 'sang trang của sổ');

    // Hơn 1.000 chứng từ trong kỳ
    for (const [ai, ma1, du, duong, ten1] of [['khach', ma, 5.5e6, lienKhach(ma), SO_KHACH], ['khach', ma, -7.25e6, lienKhach(ma), SO_KHACH],
        ['ncc', 'NCC-01', 4e6, lienNcc('NCC-01'), SO_NCC], ['ncc', 'NCC-01', -3e6, lienNcc('NCC-01'), SO_NCC]]) {
        const them = (r) => ({ ...r, more: { count: 1234, balance: du } });
        const M = await mo(K, { duong, truoc: suaApi(ten1, them) });
        K.bang(`hơn 1.000 chứng từ (${ai}, trước đó ${so(du)}): nói rõ còn bao nhiêu, trước đó ra sao`, await doc(M, 'so'),
            choSo(them(AI[ai].kho()[ma1].so['90']), ai, { tu: tuMacDinh }));
        await dong2(M, `hơn 1.000 chứng từ ${ai}`);
    }

    // Chỉ dư đầu kỳ là số âm (khách trả trước rồi mới lấy hàng): vẫn phải nói số âm nghĩa là gì; không số nào âm thì không nói
    for (const [dau, tang] of [[-1e6, 5e6], [0, 5e6], [2e6, -3e6]]) {
        const r = { ...x.so['90'], opening: dau, debit: Math.max(tang, 0), credit: Math.max(-tang, 0), closing: dau + tang, more: null,
            rows: [{ date: '2026-10-05', kind: tang > 0 ? 'invoice' : 'payment', voucher: 'CT-THU-1', debit: Math.max(tang, 0), credit: Math.max(-tang, 0),
                balance: dau + tang }] };
        const M = await mo(K, { duong: lienKhach(ma), truoc: suaApi(SO_KHACH, () => r) });
        K.bang(`sổ có dư đầu ${so(dau)}, dư cuối ${so(dau + tang)}: ${Math.min(dau, dau + tang) < 0 ? 'nói số âm nghĩa là gì' : 'không có câu về số âm'}`,
            await doc(M, 'so'), choSo(r, 'khach', { tu: tuMacDinh }));
        await dong2(M, 'số âm trong sổ');
    }

    // Trả lời chậm về ngược thứ tự: bấm "Tháng này" (chậm) rồi "Tất cả" (nhanh)
    const C = await mo(K, { duong: lienKhach(ma) }), cp = C.page;
    let tha = [];
    const cham = async (route) => {
        const than = new URLSearchParams(route.request().postData() || '');
        if (than.get('from_date') === kyTu('thang', HOM_NAY)) await new Promise((r) => { tha.push(r); });
        return route.fallback();
    };
    await cp.route(duongApi(SO_KHACH), cham);
    await cp.click('[data-tab-key="thang"]');
    K.kiem('đang đợi kỳ mới: sổ cũ mờ đi, không biến mất', await cp.evaluate(() =>
        document.querySelector('.bc-cn-so-than').classList.contains('bc-cn-cho') && !!document.querySelector('.bc-cn-dai')));
    await cp.click('[data-tab-key="het"]');
    await soXong(C);
    const choHet = choSo(x.so.het, 'khach', { ky: 'het' });
    K.bang('đổi kỳ liên tiếp: hiện kỳ bấm sau', await doc(C, 'so'), choHet);
    tha.forEach((f) => f());
    await cp.waitForTimeout(400);
    K.bang('câu trả lời của kỳ bấm trước về sau: không đè', await doc(C, 'so'), choHet);
    // Bấm ngược lại: kỳ đang chờ là kỳ chậm → sổ không được dừng ở kỳ nhanh khi nó về
    tha = [];
    await cp.click('[data-tab-key="thang"]');
    await cp.waitForTimeout(150);
    K.kiem('đang chờ kỳ chậm: vẫn mờ, chưa nhận bừa', await cp.evaluate(() => document.querySelector('.bc-cn-so-than').classList.contains('bc-cn-cho')));
    tha.forEach((f) => f());
    await soXong(C);
    K.bang('kỳ chậm về thì hiện kỳ đó', await doc(C, 'so'), choSo(x.so.thang, 'khach', { ky: 'thang', tu: kyTu('thang', HOM_NAY) }));
    // Rời màn khi sổ còn đang tải: câu trả lời về sau không vẽ vào màn mới, không lỗi
    tha = [];
    await cp.click('[data-tab-key="90"]');
    await soXong(C);
    await cp.click('[data-tab-key="thang"]');
    await sang(C, lienKhach('KH-N24'));
    const choN24 = choSo(D.khach['KH-N24'].so['90'], 'khach', { tu: tuMacDinh });
    tha.forEach((f) => f());
    await cp.waitForTimeout(400);
    K.bang('rời màn khi sổ còn đang tải: màn mới không bị đè', await doc(C, 'so'), choN24);
    await dong2(C, 'trả lời chậm');

    // Trang của một khách trả lời chậm, đã sang khách khác
    let thaTrang = null;
    const T1 = await mo(K, { duong: lienKhach('KH-N24') });
    await T1.page.route(duongApi(MOT_KHACH), async (route) => {
        if ((route.request().postData() || '').includes('KH-N02')) await new Promise((r) => { thaTrang = r; });
        return route.fallback();
    });
    await T1.page.evaluate((h) => { location.hash = h; }, lienKhach('KH-N02'));
    await T1.page.waitForFunction(() => document.getElementById('ct-ten')?.textContent === 'Công nợ khách hàng');
    K.kiem('đang tải trang một khách: có khung chờ, chưa có tên khách trước', await T1.page.evaluate(() =>
        !!document.querySelector('#ct-than .bc-skeleton') && document.getElementById('ct-phu').textContent === 'Đang tải…'));
    await sang(T1, lienKhach('KH-N04'));
    thaTrang();
    await T1.page.waitForTimeout(400);
    K.bang('trang của khách bấm trước về sau: không đè lên khách đang xem', await doc(T1, 'nguoi'), choTrangKhach(D.khach['KH-N04'].d, false));
    await dong2(T1, 'trang trả lời chậm');
};

// ─── loi: máy chủ từ chối, hỏng, mất mạng, bản cũ ────────────────────────────
/** Câu trả lời lỗi đúng dạng của Frappe v16. */
const loiFrappe = (ma, loai, cau) => (route) => (route.request().headers()['x-thu'] ? route.fallback()
    : route.fulfill({ status: ma, contentType: 'application/json', body: J({ exc_type: loai,
        ...(cau ? { _server_messages: J([J({ message: cau })]) } : {}) }) }));
const matMang = (route) => (route.request().headers()['x-thu'] ? route.fallback() : route.abort('internetdisconnected'));
const CAU = { 500: 'Máy chủ gặp lỗi. Thử lại sau ít phút.', mang: 'Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.' };
const HET_PHIEN = 'Phiên đăng nhập đã hết. Tải lại trang để vào lại.';
/** Khung báo lỗi của trang một người: câu, các nút. */
const khungLoi = (M) => M.page.evaluate(() => { const e = document.querySelector('#ct-than > [data-loi]');
    return e && { cau: window.__cn.trong(e)[0], nut: [...e.querySelectorAll('button, a')].map((b) =>
        `${b.textContent.trim()}${b.getAttribute('href') || ''}`), khac: document.querySelectorAll('#ct-than > *').length }; });
const loiSo = (M) => M.page.evaluate(() => { const t = document.querySelector('.bc-cn-so-than');
    return { cau: window.__cn.trong(t), nut: [...t.querySelectorAll('button')].map((b) => b.textContent.trim()), cho: t.classList.contains('bc-cn-cho') }; });
NHOM.loi = async (K) => {
    const hai = [{ ai: 'khach', ma: 'KH-N02', ve: 'Phải thu', route: '/cong-no', khong: 'Không tìm thấy khách này.' },
        { ai: 'ncc', ma: 'NCC-01', ve: 'Phải trả & quỹ', route: '/phai-tra', khong: 'Không tìm thấy nhà cung cấp này.' }];
    for (const { ai, ma, ve, route, khong } of hai) {
        const A = AI[ai], nutVe = `Về ${ve}#${route}`, x = A.kho()[ma];
        // Mã không có, mã rác, mã của bên kia
        for (const la of ['KHONG-CO', '<img src=x onerror=window.__xss=1>', ai === 'khach' ? 'NCC-01' : 'KH-N01', '%']) {
            const M = await mo(K, { duong: A.lien(la), chapNhan: [417] });
            K.bang(`${ai}, mã không có "${la}": nói rõ, có nút về, không có Thử lại`, await khungLoi(M), { cau: khong, nut: [nutVe], khac: 1 });
            K.bang(`${ai}, mã không có "${la}": đầu trang không kẹt chữ Đang tải`,
                await M.page.evaluate(() => [document.getElementById('ct-ten').textContent, document.getElementById('ct-phu').textContent]), [A.man, '']);
            K.bang(`${ai}, mã không có "${la}": không gọi sổ`, M.goi.map(([m]) => m).filter((m) => m !== 'bc.api.ai.get_badge'), [A.mot]);
            await lam(M, () => M.page.click('#ct-than [data-loi] a'));
            K.kiem(`${ai}, mã không có "${la}": nút về mở danh sách`, await M.page.evaluate(() => location.hash) === `#${route}` &&
                !!(await M.page.$('.bc-cn-khoi')));
            await dong2(M, `${ai}, mã không có`);
        }
        // Hỏng cả trang: câu nói đúng chuyện, Thử lại thì vẽ đủ
        const chuaCo = `Failed to get method for command ${A.mot} with No module named 'bc.api.cn_ct'`,
            chuaCoVi = `Không lấy được phương thức cho lệnh ${A.mot} với No module named 'bc.api.cn_ct'`;
        for (const [ten, chan, cau, chapNhan] of [['máy chủ 500', loiFrappe(500, 'OperationalError', ''), CAU[500], [500]],
            ['cổng vào báo 502', (r) => r.fulfill({ status: 502, contentType: 'text/html', body: '<html>Bad Gateway</html>' }), CAU[500], [502]],
            ['mất mạng', matMang, CAU.mang, []], ['máy chủ chưa có hàm', loiFrappe(417, 'ValidationError', chuaCo), CHUA_CAP_NHAT, [417]],
            ['máy chủ chưa có hàm, Frappe nói tiếng Việt', loiFrappe(417, 'ValidationError', chuaCoVi), CHUA_CAP_NHAT, [417]]]) {
            const M = await mo(K, { duong: A.lien(ma), chapNhan, truoc: (p) => p.route(duongApi(A.mot), chan) });
            const k = await khungLoi(M);
            K.bang(`${ai}, ${ten}: câu người xem hiểu, có Thử lại, có nút về`, k, { cau, nut: ['Thử lại', nutVe], khac: 1 });
            await M.page.unroute(duongApi(A.mot));
            M.quen();
            if (k?.nut.includes('Thử lại')) {
                await M.page.click('[data-thu-lai]');
                await soXong(M);
                await kiemNguoi(M, ai, ma, x, false, `${ai}, ${ten}, bấm Thử lại`);
                K.bang(`${ai}, ${ten}: Thử lại gọi mỗi thứ một lần`, M.goi.map(([m]) => m), [A.mot, A.so]);
            }
            await dong2(M, `${ai}, ${ten}`);
        }
        // Hết phiên đăng nhập: lần đầu Frappe trả 401 không kèm câu nào, các lần sau 403 kèm tên hàm; đăng nhập lại ở tab khác thì mã của phiên cũ bị trả 400
        const khongQuyen = '<p>You are not permitted to access this resource. Login to access</p>'
            + `<div>Function <strong>${A.mot}</strong> is not whitelisted.</div>`;
        for (const [ma1, loai, cau] of [[401, 'SessionExpired', ''], [403, 'PermissionError', khongQuyen], [400, 'CSRFTokenError', 'Invalid Request']]) {
            const M = await mo(K, { duong: A.lien(ma), chapNhan: [ma1], truoc: (p) => p.route(duongApi(A.mot), loiFrappe(ma1, loai, cau)) });
            const k = await khungLoi(M);
            K.bang(`${ai}, hết phiên (${ma1}): bảo tải lại trang để vào lại, không mời thử lại hay sang màn khác`, k,
                { cau: HET_PHIEN, nut: ['Tải lại trang'], khac: 1 });
            await M.page.unroute(duongApi(A.mot));
            await lam(M, () => M.page.click('[data-tai-trang]'));
            await kiemNguoi(M, ai, ma, x, false, `${ai}, hết phiên (${ma1}), bấm Tải lại trang`);
            await dong2(M, `${ai}, hết phiên ${ma1}`);
        }
        // Chỉ sổ hỏng: phần trên đứng yên, khung sổ tự báo, Thử lại chỉ gọi sổ
        for (const [ten, chan, cau, chapNhan] of [['máy chủ 500', loiFrappe(500, 'OperationalError', ''), CAU[500], [500]],
            ['mất mạng', matMang, CAU.mang, []], ['máy chủ chưa có hàm', loiFrappe(417, 'ValidationError', chuaCo), CHUA_CAP_NHAT, [417]]]) {
            const M = await mo(K, { duong: A.lien(ma), chapNhan, truoc: (p) => p.route(duongApi(A.so), chan) });
            K.bang(`${ai}, chỉ sổ hỏng (${ten}): khung sổ báo lỗi, có Thử lại`, await loiSo(M),
                { cau: ['Không tải được sổ chi tiết', cau], nut: ['Thử lại'], cho: false });
            K.bang(`${ai}, chỉ sổ hỏng (${ten}): phần trên vẫn đủ số`, await doc(M, 'nguoi'), A.cho(x.d, false));
            // Đang hỏng mà bấm Thử lại vẫn hỏng, rồi đổi kỳ khi máy chủ đã chạy lại
            await M.page.click('.bc-cn-so-than [data-thu-lai]');
            await soXong(M);
            K.bang(`${ai}, chỉ sổ hỏng (${ten}): Thử lại vẫn hỏng thì vẫn báo`, (await loiSo(M)).cau, ['Không tải được sổ chi tiết', cau]);
            await M.page.unroute(duongApi(A.so));
            M.quen();
            await M.page.click('.bc-cn-so-than [data-thu-lai]');
            await soXong(M);
            K.bang(`${ai}, chỉ sổ hỏng (${ten}): Thử lại chạy được, đủ sổ`, await doc(M, 'so'), choSo(x.so['90'], ai, { tu: tuMacDinh }));
            K.bang(`${ai}, chỉ sổ hỏng (${ten}): Thử lại chỉ gọi sổ`, M.goi.map(([m]) => m), [A.so]);
            await dong2(M, `${ai}, chỉ sổ hỏng (${ten})`);
        }
    }
    // Đổi kỳ mà hỏng: không để số của kỳ cũ dưới nhãn kỳ mới
    const E = await mo(K, { duong: lienKhach('KH-N01'), chapNhan: [500] });
    await E.page.route(duongApi(SO_KHACH), loiFrappe(500, 'OperationalError', ''));
    await nutKy(E, '12');
    K.bang('đổi kỳ mà máy chủ lỗi: khung sổ báo lỗi, không để số của kỳ trước',
        [(await loiSo(E)).cau, await E.page.$$eval('.bc-cn-dai', (e) => e.length), (await doc(E, 'so', false)).ky],
        [['Không tải được sổ chi tiết', CAU[500]], 0, '12']);
    await E.page.unroute(duongApi(SO_KHACH));
    await E.page.click('.bc-cn-so-than [data-thu-lai]');
    await soXong(E);
    K.bang('đổi kỳ mà máy chủ lỗi, bấm Thử lại: đúng kỳ vừa chọn', await doc(E, 'so'),
        choSo(D.khach['KH-N01'].so['12'], 'khach', { ky: '12', tu: kyTu('12', HOM_NAY) }));
    await dong2(E, 'đổi kỳ mà máy chủ lỗi');

    // Màn danh sách: máy chủ bản cũ chưa trả customers / suppliers → chỉ phần mới báo, các khối cũ vẫn đủ số
    const cuHon = (t) => { const { customers, advances, ledger, ...conLai } = khongMt ? t : banCu(t); return conLai; };
    const C = await mo(K, { truoc: suaApi(PHAI_THU, cuHon) });
    K.bang('máy chủ bản cũ, Phải thu: phần từng khách nói rõ', await C.page.evaluate(() => window.__cn.trong(document.getElementById('cn-khach'))),
        [CHUA_CAP_NHAT, '']);
    await kiemKhoiCu(C, cuHon(D.thu), 'máy chủ bản cũ, Phải thu');
    K.kiem('máy chủ bản cũ, Phải thu: tên khách ở bảng quá hạn là chữ thường, không phải đường dẫn hỏng', !(await C.page.$('#cn-top a')));
    await dong2(C, 'máy chủ bản cũ, Phải thu');
    let topCu;   // đúng bản màn này nhận: hai nơi nợ bằng nhau ở hạng 10 thì ap.top của mỗi lần tính có thể chọn một nơi khác
    const T = await mo(K, { duong: '#/phai-tra', truoc: suaApi(PHAI_TRA, ({ suppliers, ...conLai }) => { topCu = conLai.ap.top; return conLai; }) });
    K.bang('máy chủ bản cũ, Phải trả: phần từng nhà cung cấp nói rõ', await T.page.evaluate(() => window.__cn.trong(document.getElementById('pt-ncc'))),
        [CHUA_CAP_NHAT, '']);
    K.bang('máy chủ bản cũ, Phải trả: bảng phải trả nhiều nhất vẫn có', (await doc(T, 'bang', '#pt-top .bc-table-wrap')).dong.map((r) => r.slice(0, 2)),
        topCu.map((r) => [r.supplier, tien(r.outstanding)]));
    K.kiem('máy chủ bản cũ, Phải trả: ô số, quỹ vẫn đủ', await T.page.evaluate(() => document.querySelectorAll('#pt-kpis .bc-stat').length === 4 &&
        !!document.querySelector('#pt-cash .bc-table')));
    await dong2(T, 'máy chủ bản cũ, Phải trả');
    // Màn danh sách hỏng: báo lỗi, không kẹt khung chờ; Làm mới thì vẽ lại đủ
    for (const [duong, ten1, o, goc, cho] of [['#/cong-no', PHAI_THU, 'cn-kpis', '#cn-khach', () => choKhach(D.thu)],
        ['#/phai-tra', PHAI_TRA, 'pt-kpis', '#pt-ncc', () => choNcc(D.tra)]]) {
        const M = await mo(K, { duong, chapNhan: [500], truoc: (p) => p.route(duongApi(ten1), loiFrappe(500, 'OperationalError', '')) });
        K.kiem(`${duong} máy chủ 500: báo lỗi, không kẹt khung chờ`, (await M.page.evaluate((x) => window.__cn.trong(document.getElementById(x))?.[0],
            o)) === 'Không tải được dữ liệu' && !(await M.page.$('#bc-view .bc-skeleton')));
        await M.page.unroute(duongApi(ten1));
        await lam(M, () => M.page.click('#bc-btn-refresh'));
        K.bang(`${duong} máy chủ 500 rồi bấm Làm mới: đủ danh sách`, gonDs(await doc(M, 'ds', goc, true)), cho());
        await dong2(M, `${duong} máy chủ 500`);
    }
    // Danh sách trả lời chậm, đã sang màn khác
    let tha = null;
    const S = await mo(K, { duong: '#/phai-tra' });
    await S.page.route(duongApi(PHAI_THU), async (r) => { await new Promise((f) => { tha = f; }); return r.fallback(); });
    await S.page.evaluate(() => { location.hash = '#/cong-no'; });
    await S.page.waitForFunction(() => !!document.getElementById('cn-khach'));
    await sang(S, lienNcc('NCC-13'));
    tha();
    await S.page.waitForTimeout(400);
    K.bang('danh sách trả lời chậm, đã sang trang khác: không đè', (await doc(S, 'nguoi')).ten, D.ncc['NCC-13'].d.profile.supplier);
    await dong2(S, 'danh sách trả lời chậm');
    // Chart.js không tải được: chỉ khung biểu đồ báo, danh sách vẫn đủ
    const B = await mo(K, { truoc: (p) => p.context().route(/cdn\.jsdelivr\.net/, (r) => r.abort()) });
    K.kiem('không tải được thư viện biểu đồ: chỉ khung biểu đồ báo', (await B.page.evaluate(() =>
        window.__cn.trong(document.getElementById('cn-chart-wrap'))?.[0])) === 'Không tải được biểu đồ');
    K.bang('không tải được thư viện biểu đồ: danh sách từng khách vẫn đủ', gonDs(await doc(B, 'ds', '#cn-khach', true)), choKhach(D.thu));
    await dong2(B, 'không tải được thư viện biểu đồ');
};

// ─── bam: chuột, bàn phím ────────────────────────────────────────────────────
/** Việc viec() mở thêm một tab: trả tab đó. */
const tabMoi = async (M, viec) => {
    const [p] = await Promise.all([M.ctx.waitForEvent('page', { timeout: 8000 }).catch(() => null), viec()]);
    if (p) await xong({ page: p });
    return p;
};
/** Khung của đúng con số trong một ô (toạ độ màn hình). */
const khungSo = (page, chon) => page.evaluate((c) => {
    const td = document.querySelector(c), r = document.createRange(), w = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);
    td.scrollIntoView({ block: 'center' });
    let n = w.nextNode();
    while (n && !n.textContent.trim()) n = w.nextNode();
    r.selectNodeContents(n);
    const o = r.getBoundingClientRect();
    return { x1: o.left, x2: o.right, y: o.top + o.height / 2, chu: n.textContent.trim() };
}, chon);
NHOM.bam = async (K) => {
    for (const { ten, duong, lien, goc, cot } of [{ ten: 'khách', duong: '#/cong-no', lien: lienKhach, goc: '#cn-khach', cot: 2 },
        { ten: 'nhà cung cấp', duong: '#/phai-tra', lien: lienNcc, goc: '#pt-ncc', cot: 2 }]) {
        const M = await mo(K, { duong }), { page } = M, o1 = `${goc} .bc-cn-khoi a[data-cn-ma]`;
        const ma = await page.$eval(o1, (a) => a.dataset.cnMa), dongDau = `${goc} .bc-cn-khoi tbody tr:nth-child(1)`;
        const dangO = () => page.evaluate(() => location.hash);
        for (const [cach, viec] of [['Ctrl + bấm tên', () => page.click(o1, { modifiers: ['Control'] })],
            ['nút giữa vào tên', () => page.click(o1, { button: 'middle' })],
            ['Shift + bấm tên', () => page.click(o1, { modifiers: ['Shift'] })],
            ['Ctrl + bấm dòng', () => page.click(`${dongDau} td:nth-child(3)`, { modifiers: ['Control'] })]]) {
            const p = await tabMoi(M, viec), o = await dangO();
            K.kiem(`${ten}: ${cach} mở tab mới đúng người, tab này đứng yên`, p && new URL(p.url()).hash === lien(ma)
                && !!(await p.$('#ct-the .bc-stat')) && o === duong, `tab mới: ${p?.url() || 'không có'}, tab này: ${o}`);
            if (!p) {
                if (o !== duong) await sang(M, duong);
                continue;
            }
            const tabKia = { K, page: p };
            await lam(tabKia, () => p.click('.bc-cn-ve'));
            K.kiem(`${ten}: ${cach}, ở tab mới bấm "←" về danh sách (không có gì để quay lại)`, await p.evaluate(() => location.hash) === duong);
            await p.close();
        }
        // Bấm vào dòng (không phải vào tên) cũng mở
        await lam(M, () => page.click(`${dongDau} td:nth-child(3)`));
        K.kiem(`${ten}: bấm vào dòng mở trang của người đó`, await dangO() === lien(ma));
        await lam(M, () => page.click('.bc-cn-ve'));
        // Dòng cộng, tiêu đề cột: không mở gì
        await page.click(`${goc} .bc-cn-khoi .bc-row-total td`);
        K.kiem(`${ten}: bấm dòng cộng không mở gì`, await dangO() === duong);
        // Kéo chuột bôi đen một con số để chép
        const s = await khungSo(page, `${dongDau} td:nth-child(${cot})`);
        for (const [x1, x2] of [[s.x1 - 1, s.x2 + 1], [s.x2 + 1, s.x1 - 1]]) {
            await page.mouse.move(x1, s.y);
            await page.mouse.down();
            await page.mouse.move((x1 + x2) / 2, s.y, { steps: 4 });
            await page.mouse.move(x2, s.y, { steps: 4 });
            await page.mouse.up();
            await page.waitForTimeout(120);
            K.bang(`${ten}: kéo bôi đen ${x1 < x2 ? 'từ trái' : 'từ phải'}: không mở trang, chọn đúng con số`,
                [await dangO(), await page.evaluate(() => getSelection().toString().trim())], [duong, s.chu]);
        }
        await page.mouse.click(5, 300);   // bỏ bôi đen
        await lam(M, () => page.click(`${dongDau} td:nth-child(${cot})`));
        K.kiem(`${ten}: bỏ bôi đen rồi bấm lại dòng đó vẫn mở được`, await dangO() === lien(ma));
        await lam(M, () => page.click('.bc-cn-ve'));
        // Bàn phím: Tab từ ô tìm tới tên đầu tiên, Enter mở, Enter ở "←" quay lại, con trỏ đứng ở tên vừa xem
        await page.focus('.bc-cn-tim');
        await page.keyboard.press('Tab');
        K.kiem(`${ten}: Tab từ ô tìm tới tên đầu tiên`, await conTro(M) === ma, await page.evaluate(() => document.activeElement.outerHTML.slice(0, 120)));
        K.kiem(`${ten}: tên đang chọn bằng bàn phím có viền thấy được`, await page.evaluate(() =>
            { const c = getComputedStyle(document.activeElement); return c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0; }));
        await lam(M, () => page.keyboard.press('Enter'));
        K.kiem(`${ten}: Enter mở trang của người đó`, await dangO() === lien(ma));
        await page.focus('.bc-cn-ve');
        await lam(M, () => page.keyboard.press('Enter'));
        K.kiem(`${ten}: Enter ở "←" quay lại, con trỏ đứng ở tên vừa xem`, await dangO() === duong && await conTro(M) === ma, await conTro(M));
        // Nút kênh, nút lọc bấm bằng bàn phím
        await page.focus('[data-tabs="cn-loc"] [data-tab-key="qua-han"]');
        await page.keyboard.press('Space');
        K.kiem(`${ten}: chọn mục lọc bằng bàn phím`, await dangO() === `${duong}?loc=qua-han`);
        await nutLoc(M, duong === '#/cong-no' ? 'dang-no' : 'tat-ca');
        // Ctrl + bấm "←": tab mới, tab này đứng yên
        await lam(M, () => page.click(o1));
        const p2 = await tabMoi(M, () => page.click('.bc-cn-ve', { modifiers: ['Control'] }));
        const o2 = await dangO();
        K.kiem(`${ten}: Ctrl + bấm "←" mở danh sách ở tab mới, tab này đứng yên`, p2 && new URL(p2.url()).hash === duong && o2 === lien(ma), o2);
        await p2?.close();
        if (o2 !== duong) await lam(M, () => page.goBack());
        // Bảng "nhiều nhất": bấm tên mở trang, quay lại đúng chỗ
        const top = duong === '#/cong-no' ? '#cn-top' : '#pt-top', y = await page.$eval(`${top} a[data-cn-ma]`,
            (a) => Math.round(a.getBoundingClientRect().top + window.scrollY - 200));
        await cuonToi(M, y);
        const yThat = await page.evaluate(() => Math.round(window.scrollY)), maTop = await page.$$eval(`${top} a[data-cn-ma]`, (as) => as[1].dataset.cnMa);
        await lam(M, () => page.click(`${top} a[data-cn-ma="${maTop}"]`));
        K.kiem(`${ten}: tên ở bảng "nhiều nhất" mở đúng trang`, await dangO() === lien(maTop));
        await lam(M, () => page.click('.bc-cn-ve'));
        K.kiem(`${ten}: quay lại đúng chỗ ở bảng "nhiều nhất"`, Math.abs(await page.evaluate(() => window.scrollY) - yThat) <= 3,
            `${await page.evaluate(() => window.scrollY)} ≠ ${yThat}`);
        await dong2(M, `${ten}: chuột, bàn phím`);
    }
    // Tên lạ: Ctrl + bấm vẫn ra đúng đường dẫn đã mã hoá
    const M = await mo(K, { duong: '#/cong-no?kenh=dulich' });
    const p = await tabMoi(M, () => M.page.click(`.bc-cn-khoi tr:has(a[href="${lienKhach(MA_LA)}"]) td:nth-child(2)`, { modifiers: ['Control'] }));
    K.kiem('mã có dấu cách, &, %, +, #, nháy: tab mới vẫn đúng khách', (await p?.textContent('#ct-ten')) === D.khach[MA_LA].d.profile.customer, p?.url());
    await p?.close();
    await dong2(M, 'mã lạ ở tab mới');
};

// ─── cham: tay người dùng ────────────────────────────────────────────────────
/** Đáy thanh trên và đỉnh các phần tử, tính từ mép trên màn hình. */
const doDinh = (M, chon) => M.page.evaluate((c) => [document.querySelector('.bc-header').getBoundingClientRect().bottom,
    ...c.map((x) => document.querySelector(x).getBoundingClientRect().top)].map(Math.round), chon);
/** Tiêu đề của khối danh sách nằm ngay trên khung goc. '' = tiêu đề và hàng nút đầu đều thấy, ngay dưới thanh trên. */
async function thayKhoi(M, goc) {
    const [thanh, khoi, nut] = await doDinh(M, [goc, `${goc} .bc-cn-chon .bc-tab`]);
    const de = await M.page.evaluate((g) => { const t = document.querySelector(g).previousElementSibling; return t.classList.contains('bc-section-title') ?
        Math.round(t.getBoundingClientRect().top) : null; }, goc);
    return de !== null && de >= thanh && de < thanh + 40 && nut > thanh ? '' : `thanh trên hết ở ${thanh}, tiêu đề ở ${de}, khối ở ${khoi}, nút đầu ở ${nut}`;
}
/** Máy để chữ lớn: nút Aa của iPhone, cỡ chữ của Android. */
const chuLon = (M, phanTram) => M.page.addStyleTag({ content:
    `html, body { -webkit-text-size-adjust: ${phanTram}% !important; text-size-adjust: ${phanTram}% !important; }` });
/** Câu trả lời đăng nhập wifi: mã 200 mà là trang HTML. */
const trangWifi = (route) => (route.request().headers()['x-thu'] ? route.fallback()
    : route.fulfill({ status: 200, contentType: 'text/html', body: '<html>Đăng nhập wifi</html>' }));
NHOM.cham = async (K) => {
    const HAI = [{ ten: 'Phải thu', duong: '#/cong-no', nut: '#cn-toi', goc: '#cn-khach' },
        { ten: 'Phải trả', duong: '#/phai-tra', nut: '#pt-toi', goc: '#pt-ncc' }];
    // "Xem từng … ↓": tới ngay, thấy cả tiêu đề và hàng nút đầu, không nằm dưới thanh trên
    for (const { ten, duong, nut, goc } of HAI) {
        for (const [rong, cao] of [[1366, 900], [390, 844], [320, 640], [844, 390]]) {
            const M = await mo(K, { rong, cao, duong });
            if (rong < 600) {
                K.kiem(`${ten} ${rong}px: nút nhảy tới danh sách đủ cao cho ngón tay`,
                    await M.page.$eval(nut, (b) => b.getBoundingClientRect().height) >= 40);
            }
            await M.page.evaluate((n) => document.querySelector(n).click(), nut);
            const l = await thayKhoi(M, goc);
            K.kiem(`${ten} ${rong}px: nút nhảy đưa tới ngay, thấy tiêu đề và hàng nút đầu của danh sách`, !l, l);
            await dong2(M, `${ten} ${rong}px, nút nhảy`);
        }
    }
    // Đường dẫn đã chọn sẵn mục (ở Phải trả bấm sang, hay ai đó gửi cho): xuống thẳng danh sách; tự cuộn lên rồi F5 thì đứng yên chỗ đó
    for (const rong of [1366, 390]) {
        const M = await mo(K, { rong, duong: '#/phai-tra' }), { page } = M, T = (x) => `đường dẫn chọn sẵn mục ${rong}px: ${x}`;
        await cuonToi(M, await page.$eval('.bc-cn-ghi a', (a) => Math.round(a.getBoundingClientRect().top + window.scrollY - 200)));
        const y0 = await page.evaluate(() => Math.round(window.scrollY));
        await lam(M, () => page.click('.bc-cn-ghi a[href="#/cong-no?loc=tra-truoc"]'));
        let l = await thayKhoi(M, '#cn-khach');
        K.kiem(T('"Phải thu, mục Trả trước" xuống thẳng danh sách'), !l, l);
        await catCho(M);
        await lam(M, () => page.reload());
        l = await thayKhoi(M, '#cn-khach');
        K.kiem(T('F5 vẫn ở danh sách'), !l, l);
        await cuonToi(M, 0);
        await lam(M, () => page.reload());
        K.kiem(T('tự cuộn lên đầu trang rồi F5: đứng ở đầu trang'), await page.evaluate(() => window.scrollY) === 0);
        await lam(M, () => page.goBack());
        K.kiem(T('Quay lại thì về đúng chỗ ở Phải trả'), Math.abs(await page.evaluate(() => window.scrollY) - y0) <= 3 && y0 > 300);
        await dong2(M, T('đi, về'));
    }
    // Hai mục lịch sử liền nhau trùng đường dẫn (mở lại từ menu rồi chọn đúng mục cũ): lùi, tới một lần là về đúng chỗ của mục đó
    for (const rong of [1366, 390]) {
        const M = await mo(K, { rong, duong: '#/cong-no' }), { page } = M;
        const chon = async (y) => { await nutKenh(M, 'npp'); await nutLoc(M, 'qua-han'); await cuonToi(M, y); };
        await chon(900);
        await page.click('.bc-cn-khoi .bc-pager-btn[data-dir="1"]');
        await cuonToi(M, 950);
        const cu = await choDangXem(M);
        await lam(M, () => moMenu(M, '/cong-no'));
        await chon(500);
        const moi = await choDangXem(M);
        K.kiem(`hai mục trùng đường dẫn ${rong}px: khác chỗ, cùng đường dẫn`, cu.duong === moi.duong && J(cu) !== J(moi) && moi.y !== cu.y,
            J([cu.duong, moi.duong]));
        await lam(M, () => page.goBack()).catch(() => {});   // màn không vẽ lại thì phép so ở dưới nói ra
        cungCho(K, `hai mục trùng đường dẫn ${rong}px: lùi một lần là về chỗ trước`, await choDangXem(M), cu);
        await lam(M, () => page.goForward()).catch(() => {});
        cungCho(K, `hai mục trùng đường dẫn ${rong}px: tới một lần là về chỗ sau`, await choDangXem(M), moi);
        await dong2(M, `hai mục trùng đường dẫn ${rong}px`);
    }
    // "Sau ›" bấm hai lần liền ở cùng một chỗ, trang sau có tên dài hai, ba dòng: nút vẫn nằm dưới ngón tay, không trúng một người
    const tenDai = (x) => { let i = 0; return { ...x, customers: x.customers.map((r) => (r.channel === 'npp' && ++i > 10 && i <= 20
        ? { ...r, customer: `Công ty thương mại và dịch vụ thử có tên rất dài ở mãi cuối huyện số ${i}` } : r)) }; };
    for (const { duong, goc } of HAI) {
        const thu = duong === '#/cong-no', so1 = thu ? D.thu.customers.filter((r) => r.channel === 'npp').length : D.tra.suppliers.length;
        const cuoi = Math.min(3, Math.ceil(so1 / 10));
        for (const rong of [320, 390, 1366]) {
            const M = await mo(K, { rong, duong, truoc: thu ? suaApi(PHAI_THU, tenDai) : undefined }), { page } = M;
            const khoi = `${goc} .bc-cn-khoi`, nut = `${khoi} .bc-pager-btn[data-dir="1"]`;
            const giua = () => page.evaluate((n) => { const o = document.querySelector(n)?.getBoundingClientRect();   // trống: đã lỡ sang trang khác
                return o ? [Math.round(o.left + o.width / 2), Math.round(o.top + o.height / 2)] : [0, 0]; }, nut);
            await page.$eval(nut, (b) => b.scrollIntoView({ block: 'center' }));
            await page.waitForTimeout(300);
            const [x, y] = await giua(), lech1 = [];
            for (let i = 0; i < 2; i++) {
                await (rong < 768 ? page.touchscreen.tap(x, y) : page.mouse.click(x, y));
                await page.waitForTimeout(120);
                lech1.push(Math.abs((await giua())[1] - y) <= 1);
            }
            K.bang(`${duong} ${rong}px: bấm "Sau ›" hai lần liền ở cùng một chỗ`,
                [...await page.evaluate((c) => [location.hash, document.querySelector(c)?.textContent], `${khoi} .bc-pager-info`), lech1],
                [duong, chuTrang(so1, cuoi), [true, true]]);
            await dong2(M, `${duong} ${rong}px, bấm "Sau ›" hai lần`);
        }
    }
    // Bàn phím: Enter ở "Sau ›" rồi Enter nữa là sang tiếp; tới trang cuối nút đó mờ đi thì con trỏ đứng ở "‹ Trước"
    const P = await mo(K, { duong: '#/cong-no?kenh=npp' }), khoiP = '.bc-cn-khoi', n = D.thu.customers.filter((r) => r.channel === 'npp').length;
    const dung = async () => [await P.page.textContent(`${khoiP} .bc-pager-info`), await P.page.evaluate(() => document.activeElement.textContent.trim())];
    await P.page.focus(`${khoiP} .bc-pager-btn[data-dir="1"]`);
    const buoc = [];
    for (let i = 0; i < 3; i++) { await P.page.keyboard.press('Enter'); buoc.push(await dung()); }
    K.bang('bàn phím ở nút sang trang: bấm tiếp được, tới trang cuối thì đứng ở nút lùi', buoc,
        [[chuTrang(n, 2), 'Sau ›'], [chuTrang(n, 3), '‹ Trước'], [chuTrang(n, 2), '‹ Trước']]);
    K.bang('hai hàng nút có tên cho người dùng trình đọc màn hình',
        await P.page.$$eval('.bc-cn-chon .bc-tabs', (e) => e.map((x) => x.getAttribute('aria-label'))), ['Kênh', 'Lọc theo']);
    await dong2(P, 'bàn phím ở nút sang trang');

    // Tên tab trình duyệt ở trang một người là tên người đó
    const N = await mo(K, { duong: '#/cong-no', chapNhan: [417] }), tab = [await N.page.title()];
    for (const duong of [lienKhach('KH-N01'), lienKhach(MA_LA), lienNcc('NCC-01')]) { await sang(N, duong); tab.push(await N.page.title()); }
    await lam(N, () => moMenu(N, '/cong-no'));
    tab.push(await N.page.title());
    await sang(N, lienKhach('KHONG-CO'));
    tab.push(await N.page.title());
    K.bang('tên tab trình duyệt: trang một người là tên người đó, màn khác giữ tên màn', tab, ['Phải thu · BC', `${D.khach['KH-N01'].d.profile.customer} · BC`,
        `${D.khach[MA_LA].d.profile.customer} · BC`, `${D.ncc['NCC-01'].d.profile.supplier} · BC`, 'Phải thu · BC', 'Phải thu · BC']);
    await dong2(N, 'tên tab trình duyệt');

    // Ô ngày đang trống: gõ ngày không có thật thì ngừng tay một giây là được nhắc, dù giá trị của ô vẫn là trống; xoá từng phần cho trống lại thì hết nhắc
    for (const rong of [1366, 390]) {
        const M = await mo(K, { rong, duong: lienKhach('KH-N01'), dongHo: true }), { page } = M;
        const s0 = choSo(D.khach['KH-N01'].so['90'], 'khach', { tu: tuMacDinh });
        await giaDongHo(M);
        M.quen();
        await goNgay(M, 'to', '2026-11-31');
        // Đọc thẳng câu nhắc trước: doc() sang trang của sổ
        const nhac = () => page.$eval('.bc-cn-sai', (e) => (e.hidden ? '' : e.textContent));
        const cau = 'Ngày chưa đủ hoặc không có thật. Sổ bên dưới vẫn là kỳ xem trước đó.';
        await page.clock.runFor(800);
        const truoc = await nhac();
        await page.clock.runFor(250);
        K.bang(`ô Đến đang trống ${rong}px, gõ 31/11, con trỏ vẫn trong ô: một giây sau thì nhắc`, [truoc, await nhac()], ['', cau]);
        K.bang(`ô Đến đang trống ${rong}px, gõ 31/11: sổ giữ nguyên`, await doc(M, 'so'), { ...s0, sai: cau });
        await page.$eval('[data-ngay="to"]', (x) => { x.blur(); x.focus(); });   // vào lại ô thì đứng ở phần đầu
        for (const phim of ['Backspace', 'ArrowRight', 'Backspace', 'ArrowRight', 'Backspace']) {
            await page.keyboard.press(phim);
            await page.clock.runFor(100);
        }
        await page.clock.runFor(1000);
        await doiGoi(M);
        K.bang(`ô Đến ${rong}px, xoá từng phần cho trống lại, con trỏ vẫn trong ô: hết nhắc, không hỏi máy chủ`,
            [await nhac(), await doc(M, 'so'), M.cua(SO_KHACH)], ['', s0, []]);
        await dong2(M, `ô Đến đang trống ${rong}px`);
    }

    // Sổ dài hơn màn hình: sang trang thì thấy từ dòng đầu của trang đó, ngay dưới thanh trên
    const gocSo = D.khach['KH-N01'].so['90'];
    const soDai = { ...gocSo, rows: Array.from({ length: 65 }, (_, i) => ({ ...gocSo.rows[i % gocSo.rows.length], voucher: `CT-THU-${i}` })) };
    for (const rong of [1366, 390]) {
        const M = await mo(K, { rong, duong: lienKhach('KH-N01'), truoc: suaApi(SO_KHACH, () => soDai) }), { page } = M, thay = [];
        for (const huong of [1, 1, -1]) {
            const nut = `#ct-so .bc-pager-btn[data-dir="${huong}"]`;
            await page.$eval(nut, (b) => b.scrollIntoView({ block: 'center' }));
            await page.click(nut);
            const [thanh, bang] = await doDinh(M, ['#ct-so .bc-cn-so']);
            thay.push([await page.textContent('#ct-so tbody .bc-cn-so-ma'), bang >= thanh && bang <= thanh + 16]);
        }
        K.bang(`sổ nhiều trang ${rong}px: sang trang, lùi trang thì thấy từ dòng đầu của trang đó`, thay,
            [['CT-THU-20', true], ['CT-THU-40', true], ['CT-THU-20', true]]);
        await dong2(M, `sổ nhiều trang ${rong}px`);
    }

    // Đang mở trang của một người thì sổ cái có thêm chứng từ: đổi kỳ là cả trang lên số mới, không để phần trên và sổ nói hai số nợ khác nhau
    for (const [ai, ma, rong] of [['khach', 'KH-N01', 1366], ['khach', 'KH-N01', 390], ['ncc', 'NCC-01', 1366],
        ...(khongMt ? [] : [['khach', 'ST-1', 1366]])]) {
        const A = AI[ai], T = (x) => `${ma} ${rong}px, có chứng từ mới trong lúc trang đang mở: ${x}`, x = A.kho()[ma];
        let moi = 0;
        const M = await mo(K, { rong, duong: A.lien(ma), truoc: async (p) => {
            await suaApi(A.mot, (d) => (ai === 'khach' ? { ...d, gl_balance: d.gl_balance + moi, receivable: d.receivable + moi }
                : { ...d, outstanding: d.outstanding + moi }))(p);
            await suaApi(A.so, (r) => ({ ...r, debit: r.debit + (ai === 'khach' ? moi : 0), credit: r.credit + (ai === 'khach' ? 0 : moi),
                closing: r.closing + (r.to_date ? 0 : moi) }))(p);
        } }), { page } = M, goi = () => { const g = M.goi.map(([m]) => m); M.quen(); return g; };
        const hai = async () => {
            const s = await doc(M, 'so', false);
            return [await page.textContent('#ct-the .bc-stat-value'), s.dai[3].split(' ').pop(), s.ky];
        };
        const no = ai === 'khach' ? x.d.gl_balance : x.d.outstanding, cho = (v, ky) => [dong(v), so(v), ky];
        K.bang(T('lúc mới mở'), await hai(), cho(no, '90'));
        moi = 5e7;
        goi();
        await page.fill('[data-ngay="to"]', '2026-10-20');
        await soXong(M);
        K.bang(T('kỳ có ngày cuối thì chỉ xem sổ của kỳ đó'), goi(), [A.so]);
        await cuonToi(M, 200);
        // Bấm bằng JS vì page.click tự cuộn tới nút. Trang không vẽ lại thì phép so ở dưới nói ra
        await lam(M, () => page.evaluate(() => document.querySelector('[data-tab-key="12"]').click())).catch(() => {});
        K.bang(T('đổi kỳ: hai chỗ cùng lên số mới, giữ kỳ vừa chọn và chỗ đang xem'),
            [await hai(), await page.evaluate(() => Math.round(window.scrollY))], [cho(no + 5e7, '12'), 200]);
        K.bang(T('đổi kỳ: hỏi sổ, rồi hỏi lại cả trang'), goi(), [A.so, A.mot, A.so]);
        await nutKy(M, 'het');
        K.bang(T('đổi kỳ nữa mà không có gì mới: chỉ hỏi sổ'), [await hai(), goi()], [cho(no + 5e7, 'het'), [A.so]]);
        await dong2(M, T('xong'));
    }

    // Trả lời lạ: wifi chờ đăng nhập (mã 200 mà là trang HTML), máy chủ bảo chờ (429)
    for (const { ai, ma, ve, route } of [{ ai: 'khach', ma: 'KH-N02', ve: 'Phải thu', route: '/cong-no' },
        { ai: 'ncc', ma: 'NCC-01', ve: 'Phải trả & quỹ', route: '/phai-tra' }]) {
        const A = AI[ai];
        for (const [ten, chan, cau, chapNhan] of [['wifi chờ đăng nhập', trangWifi, CAU.mang, []],
            ['máy chủ bảo chờ (429)', loiFrappe(429, 'TooManyRequestsError', ''), CAU[500], [429]]]) {
            const M = await mo(K, { duong: A.lien(ma), chapNhan, truoc: (p) => p.route(duongApi(A.mot), chan) });
            K.bang(`${ai}, ${ten}: câu người xem hiểu, có Thử lại, có nút về`, await khungLoi(M), { cau, nut: ['Thử lại', `Về ${ve}#${route}`], khac: 1 });
            await dong2(M, `${ai}, ${ten}`);
            const S = await mo(K, { duong: A.lien(ma), chapNhan, truoc: (p) => p.route(duongApi(A.so), chan) });
            K.bang(`${ai}, chỉ sổ gặp ${ten}`, await loiSo(S), { cau: ['Không tải được sổ chi tiết', cau], nut: ['Thử lại'], cho: false });
            await dong2(S, `${ai}, chỉ sổ gặp ${ten}`);
        }
        // Hết phiên mà chỉ sổ biết (đổi kỳ sau khi để máy qua đêm): cũng bảo tải lại trang, bấm nút là tải lại thật
        const H = await mo(K, { duong: A.lien(ma), chapNhan: [401] });
        await H.page.route(duongApi(A.so), loiFrappe(401, 'SessionExpired', ''));
        await nutKy(H, '12');
        K.bang(`${ai}, đổi kỳ thì đã hết phiên: bảo tải lại trang`, await loiSo(H),
            { cau: ['Không tải được sổ chi tiết', HET_PHIEN], nut: ['Tải lại trang'], cho: false });
        await H.page.unroute(duongApi(A.so));
        await lam(H, () => H.page.click('[data-tai-trang]'));
        K.bang(`${ai}, bấm Tải lại trang: vào lại được, đúng kỳ vừa chọn`, await doc(H, 'so'),
            choSo(A.kho()[ma].so['12'], ai, { ky: '12', tu: kyTu('12', HOM_NAY) }));
        await dong2(H, `${ai}, đổi kỳ thì đã hết phiên`);
    }

    // Kỳ có ngày cuối trên màn hẹp: dòng cuối kỳ dài nhất vẫn nằm trong khung
    const G = await mo(K, { rong: 320 });
    for (const [duong, tenG] of [[lienKhach('KH-N11'), 'KH-N11'], [lienNcc('NCC-01'), 'NCC-01']]) {
        await sang(G, duong);
        await G.page.fill('[data-ngay="to"]', '2026-10-20');
        await soXong(G);
        for (const rong of [320, 344, 360, 390]) {
            await doiRong(G, rong);
            const ra = await G.page.evaluate(() => {
                const o = document.querySelector('.bc-cn-dai').getBoundingClientRect();
                return [...document.querySelectorAll('.bc-cn-dai span, .bc-cn-dai b')].filter((e) => {
                    const r = document.createRange();
                    r.selectNodeContents(e);
                    const k = r.getBoundingClientRect();
                    return k.left < o.left + 6 || k.right > o.right - 6;
                }).map((e) => e.textContent.trim());
            });
            K.bang(`${tenG} ${rong}px, kỳ có ngày cuối: dải cộng nằm trọn trong khung`, ra, []);
        }
    }
    await dong2(G, 'dải cộng trên màn hẹp');

    // Máy để chữ lớn: số vẫn đủ chữ số, không đè lên nhau
    for (const [rong, phanTram] of [[320, 130], [360, 150], [390, 200], [390, 115]]) {
        const M = await mo(K, { rong });
        const cao = () => M.page.$eval('#cn-khach', (e) => {
            const r = document.createRange();
            r.selectNodeContents(e.previousElementSibling);
            return r.getBoundingClientRect().height;
        });
        const caoTruoc = await cao();
        await chuLon(M, phanTram);
        const caoSau = await cao();
        K.kiem(`chữ ${phanTram}% ở ${rong}px: chữ thường có to lên (phép thử có thử)`, caoSau > caoTruoc * (1 + (phanTram - 100) / 200),
            `${caoTruoc} → ${caoSau}`);
        K.bang(`chữ ${phanTram}% ở ${rong}px, đối chiếu với sổ cái: đủ chữ số`, [await M.page.$$eval('.bc-cn-doi td', (e) => e.length > 2), await khuatDoi(M)], [true, []]);
        for (const duong of [lienKhach('KH-N11'), lienKhach('KH-N01'), ...(khongMt ? [] : [lienKhach('ST-1')]), lienNcc('NCC-01')]) {
            await sang(M, duong);
            await M.page.waitForTimeout(60);
            const ra = await M.page.evaluate(() => {
                const khung = (e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
                const thay = (o) => o.width > 0, loi = [];
                const de = (r, q) => r.left < q.right - 1 && q.left < r.right - 1 && r.top < q.bottom - 1 && q.top < r.bottom - 1;
                [['.bc-stat-value', '.bc-stat'], ['.bc-kpi-value', '.bc-kpi'], ['.bc-cn-so td:not(:first-child)', 'td'], ['.bc-cn-dai b', '.bc-cn-dai'],
                    ['.bc-cn-ky .bc-tab', '.bc-tab'], ['.bc-cn-ngay label', '.bc-cn-ngay']].forEach(([con, cha]) => {
                    document.querySelectorAll(`#ct-than ${con}`).forEach((e) => {
                        const a = khung(e), o = e.closest(cha).getBoundingClientRect();
                        if (thay(a) && (a.left < o.left - 1 || a.right > o.right + 1 || a.right > innerWidth)) loi.push(`cắt ${con}: ${e.textContent.trim()}`);
                    });
                });
                document.querySelectorAll('.bc-cn-so tbody tr').forEach((tr) => {
                    const k = [...tr.children].slice(1).map(khung).filter(thay);
                    if (k.some((r, i) => k.slice(i + 1).some((q) => de(r, q)))) loi.push(`đè: ${tr.textContent.trim().slice(0, 80)}`);
                });
                // Bảng hoá đơn: thấy đủ ba cột mà không phải cuộn, ngày không bị bẻ làm hai dòng
                const mep = document.querySelector('#ct-hd .bc-table-scroll').getBoundingClientRect().right, doan = document.createRange();
                document.querySelectorAll('#ct-hd tbody td').forEach((td) => {
                    if (khung(td).right > mep + 1) loi.push(`khuất: ${td.textContent.trim()}`);
                    const chu = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);
                    while (chu.nextNode()) {
                        const m = /\d\d\/\d\d\/\d{4}/.exec(chu.currentNode.data);
                        if (!m) continue;
                        doan.setStart(chu.currentNode, m.index);
                        doan.setEnd(chu.currentNode, m.index + 10);
                        if (doan.getClientRects().length > 1) loi.push(`ngày bị bẻ đôi: ${m[0]}`);
                    }
                });
                return loi;
            });
            K.bang(`chữ ${phanTram}% ở ${rong}px, ${decodeURIComponent(duong)}: số đủ chữ số, không đè nhau`, ra, []);
        }
        await dong2(M, `chữ ${phanTram}% ở ${rong}px`);
    }
    // Chữ phụ trong bảng hoá đơn (còn bao nhiêu ngày, chưa khai hạn) đủ đậm để đọc
    const Z = await mo(K, { duong: lienKhach('KH-N10') });
    const dam = await Z.page.$$eval('#ct-hd .bc-cn-mo', (es) => es.map((e) => {   // tương phản của chữ trên nền trắng, theo WCAG
        const [r, g, b] = getComputedStyle(e).color.match(/[\d.]+/g).slice(0, 3).map((v) => v / 255)
            .map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
        return Math.round(1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) * 10) / 10;
    }));
    K.kiem('chữ phụ trong bảng hoá đơn đủ tương phản (4,5 trở lên)', dam.length > 0 && Math.min(...dam) >= 4.5, J(dam));
    await dong2(Z, 'chữ phụ');
};

// ─── hinh: 320 – 1920 px ─────────────────────────────────────────────────────
/** Đo trong trang: cuộn ngang cả trang, chữ số tràn khỏi thẻ, chiều cao nút, bảng tràn khung. */
const doHinh = (M, chiMep) => M.page.evaluate((chiMep1) => {
    const thay = (e) => !!e && e.getClientRects().length > 0, W = document.documentElement.clientWidth;
    const khung = (e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
    const ten = (e) => `${e.className.split(' ')[0]} "${e.textContent.trim().slice(0, 40)}"`, tran = [], thap = [], ngoai = [];
    // Ô số: ở trang một người, chữ nằm trọn trong lòng thẻ (đã trừ lề); thẻ của các khối cũ thì miễn không chạm mép (thẻ ẩn phần thừa)
    document.querySelectorAll('#bc-view .bc-stat, #bc-view .bc-kpi').forEach((the) => {
        const c = getComputedStyle(the), o = the.getBoundingClientRect(), le = the.closest('.bc-cn-trang') && !chiMep1 ? parseFloat(c.paddingRight) - 1 : 2,
            phai = o.right - le, trai = o.left + le;
        the.querySelectorAll('.bc-stat-value, .bc-kpi-value, .bc-stat-row > *, .bc-stat-label, .bc-kpi-label').forEach((e) => {
            const k = khung(e);
            if (thay(e) && e.textContent.trim() && !e.querySelector('.bc-text-sm') &&
                (k.right > phai || k.left < trai)) tran.push(`${ten(e)} dài ${Math.round(k.right - k.left)} / chỗ ${Math.round(phai - trai)}`);
        });
    });
    // Dải cộng của sổ, đầu khối, câu ghi chú, tiêu đề: không chữ nào lọt ra ngoài màn
    document.querySelectorAll(['.bc-cn-dai > span', '.bc-cn-dau-so > span', '.bc-cn-ghi', '.bc-cn-tom', '.bc-view-banner-title', '.bc-view-banner-sub',
        '.bc-cn-meo', '.bc-cn-ngay', '.bc-tab'].map((x) => `#bc-view ${x}`).join(','))
        .forEach((e) => { const k = khung(e); if (thay(e) && (k.right > W + 0.5 || k.left < -0.5)) ngoai.push(ten(e)); });
    const cao = [['.bc-cn-chon .bc-tab, .bc-cn-ky .bc-tab', 38], ['.bc-cn-trang .bc-pager-btn, .bc-cn-ds .bc-pager-btn', 38], ['.bc-cn-tim', 42],
        ['.bc-cn-ngay .bc-input', 40], ['.bc-cn-ve', 34]];
    cao.forEach(([sel, h]) => document.querySelectorAll(sel).forEach((e) => { const o = e.getBoundingClientRect();
        if (thay(e) && (o.height < h - 0.5 || o.right > W + 0.5 || o.left < -0.5)) thap.push(`${ten(e)} cao ${Math.round(o.height)} < ${h}`); }));
    // Bảng: khung nằm gọn trong màn, phần thừa thì cuộn được trong khung và có nút ◀ ▶ hoặc câu bảo vuốt
    const bang = [...document.querySelectorAll('#bc-view .bc-table-scroll')].filter(thay).map((s) => { const o = s.getBoundingClientRect();
        return { lop: s.parentElement.className, trong: o.left >= -0.5 && o.right <= W + 0.5, thua: s.scrollWidth - s.clientWidth,
            cuon: ['auto', 'scroll'].includes(getComputedStyle(s).overflowX), dau: s.querySelector('th')?.textContent.trim(),
            nhac: !!s.parentElement.querySelector('.bc-scroll-btns') || [...document.querySelectorAll('.bc-cn-vuot')].some((v) => thay(v) && v.closest('.bc-cn-chon').parentElement.contains(s)) }; });
    // Thẻ "Cần lưu ý": số kèm chữ nhỏ trong cùng ô
    const luuY = [...document.querySelectorAll('#bc-view .bc-stat-value')].filter((e) => e.querySelector('.bc-text-sm')).map((e) =>
        Math.round(khung(e).right - e.closest('.bc-stat').getBoundingClientRect().right));
    return { cuonNgang: document.documentElement.scrollWidth - W, tran, thap, ngoai, bang, luuY };
}, !!chiMep);
const choHinh = (K, ten, o) => {
    K.kiem(`${ten}: cả trang không cuộn ngang`, o.cuonNgang <= 0, `thừa ${o.cuonNgang}px`);
    K.kiem(`${ten}: không ô số nào bị cắt`, !o.tran.length, o.tran.join(' | '));
    K.kiem(`${ten}: không chữ nào lọt ra ngoài màn`, !o.ngoai.length, o.ngoai.join(' | '));
    K.kiem(`${ten}: nút, ô nhập đủ cao, nằm trong màn`, !o.thap.length, o.thap.join(' | '));
    K.kiem(`${ten}: bảng nằm trong khung, phần thừa cuộn trong khung`, o.bang.length > 0 && o.bang.every((b) => b.trong && (b.thua <= 0 || b.cuon)), J(o.bang));
    K.kiem(`${ten}: bảng khuất cột thì có nút cuộn hoặc câu bảo vuốt`, o.bang.every((b) => b.thua <= 4 || b.nhac), J(o.bang.filter((b) => b.thua > 4 && !b.nhac)));
};
/** Sổ trên điện thoại: mỗi chứng từ hai hàng (ngày, loại, mã; rồi ba số cùng một hàng, không chạm nhau, trong khung). '' = đúng. */
const doSoHep = (M) => M.page.evaluate(() => {
    const khung = (e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); },
        w = document.querySelector('#ct-so .bc-cn-so .bc-table-scroll'), O = w.getBoundingClientRect();
    if (w.scrollWidth > w.clientWidth) return `phải cuộn ngang ${w.scrollWidth - w.clientWidth}px`;
    const dau = [...w.querySelectorAll('thead th')].filter((t) => t.getClientRects().length).map((t) => t.textContent.trim());
    if (dau.length !== 3) return `tiêu đề cột: ${dau}`;
    for (const tr of w.querySelectorAll('tbody tr')) {
        const [ten, ...so] = [...tr.children], k = so.map((td) => khung(td.querySelector('span, b'))), t = khung(ten);
        if (so.length !== 3 || k.some((o) => !o.width)) return `thiếu số: ${tr.textContent}`;
        if (Math.max(...k.map((o) => o.top)) - Math.min(...k.map((o) => o.top)) > 6 ||
            k.some((o) => o.height > 26)) return `ba số không cùng hàng: ${tr.textContent}`;
        if (k.some((o) => o.top < t.bottom - 2)) return `số chồng lên tên chứng từ: ${tr.textContent}`;
        const xep = [...k].sort((a, b) => a.left - b.left);
        const cach = [xep[1].left - xep[0].right, xep[2].left - xep[1].right];
        if (Math.min(...cach) < 4) return `hai số chạm nhau (${cach.map(Math.round).join(', ')}px): ${tr.textContent}`;
        if (xep[0].left < O.left - 0.5 || xep[2].right > O.right + 0.5) return `số ra ngoài khung: ${tr.textContent}`;
        if (parseFloat(getComputedStyle(so[2]).fontSize) < 9.5) return `chữ quá nhỏ ${getComputedStyle(so[2]).fontSize}`;
        const thu = so.map((td, i) => [td, w.querySelectorAll('thead th')[i + 1]]).find(([td, th]) =>
            Math.abs(td.getBoundingClientRect().right - th.getBoundingClientRect().right) > 2);
        if (thu) return `số không thẳng cột với tiêu đề: ${tr.textContent}`;
    }
    return '';
});
/** Đặt lại bề rộng cho trang đang mở. */
const doiRong = async (M, rong) => { await M.page.setViewportSize({ width: rong, height: rong < 768 ? 844 : 900 }); await M.page.waitForTimeout(120); };
const RONG = [320, 360, 390, 768, 1024, 1200, 1366, 1920], DIEN_THOAI = [320, 344, 360, 390, 414];
NHOM.hinh = async (K) => {
    const nguoi = [lienKhach('KH-N11'), lienKhach('KH-N01'), lienKhach('KH-N06'), lienKhach('TT-1'),
        ...(khongMt ? [] : [lienKhach('ST-1'), lienKhach('ST-4')]), lienKhach(MA_LA), lienNcc('NCC-01'), lienNcc('NCC-02'), lienNcc('NCC-11')];
    // Mỗi bề rộng một lượt mở, đi qua hai danh sách (mọi mục lọc có dạng bảng khác) và các trang có số dài nhất
    const motRong = async (rong, { cu = false } = {}) => {
        const ten = `${rong}px${cu ? ', trình duyệt chưa có đơn vị cqi' : ''}`;
        const M = await mo(K, { rong, truoc: cu ? (p) => p.route(/shell\.css/, async (r) =>
            r.fulfill({ contentType: 'text/css', body: (await layTep(r)).body.toString().replaceAll('cqi', 'zqi') })) : undefined });
        const o = await doHinh(M), ds = o.bang.filter((b) => b.lop.includes('bc-cn-bang'));
        choHinh(K, `${ten}, Phải thu`, o);
        K.bang(`${ten}, Phải thu: khối đối chiếu nằm trọn trong thẻ, mỗi số một dòng`, await khuatDoi(M), []);
        if (!cu) {
            const meo = await M.page.isVisible('.bc-cn-vuot');
            K.kiem(`${ten}, Phải thu: thẻ "Cần lưu ý" đọc được trọn chữ`, o.luuY.length === 1 && o.luuY[0] < 0, `chữ dài quá mép thẻ ${o.luuY}px`);
            K.kiem(`${ten}, Phải thu: ${rong >= 1200 ? 'đủ chỗ cho mọi cột, không bảo vuốt' : 'bảng cuộn ngang trong khung, có câu bảo vuốt'}`,
                ds.length >= 4 && (rong >= 1200 ? ds.every((b) => b.thua <= 0) && !meo : meo && ds.some((b) => b.thua > 0)), J(ds.map((b) => b.thua)));
            const dinh = rong >= 1200 ? 0 : await M.page.evaluate(() => { const s = document.querySelector('.bc-cn-bang .bc-table-scroll');
                s.scrollLeft = 200; const td = s.querySelector('tbody td'), a = td.querySelector('a').getBoundingClientRect();
                const r = Math.round(a.left - s.getBoundingClientRect().left); s.scrollLeft = 0; return r; });
            K.kiem(`${ten}, Phải thu: vuốt ngang bảng thì tên khách vẫn đứng yên`, dinh >= 0 && dinh < 30, dinh);
        }
        await nutLoc(M, 'tra-truoc');
        choHinh(K, `${ten}, Phải thu mục Trả trước`, await doHinh(M));
        if (!cu) {
            const cot = await M.page.evaluate(() => { const k = [...document.querySelectorAll('.bc-cn-khoi')].map((x) => x.getBoundingClientRect());
                return k.length > 1 && Math.abs(k[0].top - k[1].top) < 2 && k[1].left > k[0].right ? 2 : 1; });
            K.kiem(`${ten}, mục Trả trước: ${rong >= 900 ? 'hai khối một hàng' : 'mỗi khối một hàng'}`, cot === (rong >= 900 ? 2 : 1), cot);
        }
        await sang(M, '#/phai-tra');
        choHinh(K, `${ten}, Phải trả`, await doHinh(M));
        for (const duong of nguoi) {
            await sang(M, duong);
            const h = await doHinh(M), ten1 = `${ten}, ${decodeURIComponent(duong)}`;
            choHinh(K, ten1, h);
            const hd = h.bang.find((b) => b.lop.includes('bc-cn-hd')), so1 = h.bang.find((b) => b.lop.includes('bc-cn-so'));
            if (hd) K.kiem(`${ten1}: bảng chứng từ không phải cuộn ngang`, hd.thua <= (duong.endsWith('KH-N11') && rong < 400 ? 4 : 0), `thừa ${hd.thua}px`);
            if (so1) K.kiem(`${ten1}: sổ không phải cuộn ngang`, so1.thua <= 0, `thừa ${so1.thua}px`);
        }
        await dong2(M, `trình bày ${ten}`);
    };
    const viec = [...RONG.map((r) => () => motRong(r)), ...RONG.map((r) => () => motRong(r, { cu: true }))];
    viec.push(async () => {
        const M = await mo(K, { rong: 320, truoc: suaApi(PHAI_THU, (t) => {
            Object.assign(t.kpis, { receivable: 9_876_543_210_987, advances: 8_765_432_109_876 });
            Object.assign(t.ledger, { later: 7_654_321_098_765, no_customer: -6_543_210_987_654, balance: -1_111_111_111_111 });
            return t; }) });
        for (const rong of DIEN_THOAI) {
            await doiRong(M, rong);
            K.bang(`khối đối chiếu có số nghìn tỷ ở ${rong}px: nằm trọn trong thẻ, mỗi số một dòng`, await khuatDoi(M, rong < 360), []);
        }
        await dong2(M, 'khối đối chiếu có số nghìn tỷ');
    });
    // Điện thoại: sổ hai hàng một chứng từ, bảng chứng từ ba cột
    viec.push(async () => {
        const M = await mo(K, { rong: 390 });
        for (const [duong, cotCon] of [[lienKhach('KH-N11'), 'Còn nợ'], [lienKhach('KH-N01'), 'Còn nợ'], [lienNcc('NCC-01'), 'Còn phải trả'],
            [lienKhach('KH-N06'), 'Còn nợ'], ...(khongMt ? [] : [[lienKhach('ST-1'), 'Còn nợ']])]) {
            for (const rong of DIEN_THOAI) {
                await doiRong(M, rong);
                if (rong === DIEN_THOAI[0]) await sang(M, duong);   // cỡ chữ tính lúc vẽ: vẽ ở màn hẹp nhất rồi xoay, nới ra
                await nutKy(M, 'het');
                const l = await doSoHep(M), ten = `${decodeURIComponent(duong)} ${rong}px`;
                K.kiem(`${ten}: sổ hai hàng một chứng từ, đủ ba số, không chạm nhau`, !l, l);
                const h = await M.page.evaluate(() => { const s = document.querySelector('#ct-hd .bc-table-scroll');
                    return { cot: [...s.querySelectorAll('th')].map((t) => t.firstChild.textContent.replace(/\s+/g, ' ').trim()),
                        thua: s.scrollWidth - s.clientWidth }; });
                K.bang(`${ten}: bảng chứng từ ba cột`, h.cot, [duong.includes('ncc') ? 'Chứng từ' : 'Hoá đơn', cotCon, 'Quá hạn']);
                K.kiem(`${ten}: bảng chứng từ không phải cuộn ngang`, h.thua <= (duong.endsWith('KH-N11') ? 4 : 0), `thừa ${h.thua}px`);
            }
        }
        await dong2(M, 'sổ trên điện thoại');
    });
    // Cỡ chữ của một hàng thẻ theo số dài nhất trong hàng: nợ ít thì chữ to hơn hẳn nợ chục tỷ, mọi thẻ một cỡ
    viec.push(async () => {
        const M = await mo(K, { rong: 390, duong: lienKhach('KH-N24') });
        const co1 = () => M.page.evaluate(() => ['#ct-the .bc-stat-value', '#ct-tuoi .bc-kpi-value'].map((x) =>
            [...new Set([...document.querySelectorAll(x)].map((e) => parseFloat(getComputedStyle(e).fontSize)))]));
        const it = await co1();
        await sang(M, lienKhach('KH-N11'));
        const nhieu = await co1();
        K.kiem('390px: cỡ chữ của ô số theo số dài nhất trong hàng', it.concat(nhieu).every((x) => x.length === 1) && it[0][0] > nhieu[0][0] * 1.15 &&
            it[1][0] > nhieu[1][0] * 1.15, J([it, nhieu]));
        await dong2(M, 'cỡ chữ của ô số');
    });
    // Số thật dài (hàng trăm tỷ, lẻ đồng) và mã chứng từ dài: vẫn không cắt
    viec.push(async () => {
        const to = (v) => (typeof v === 'number' && Math.abs(v) > 1e5 ? Math.round(v * 11.3) : v),
            nhan = (o) => (Array.isArray(o) ? o.map(nhan) : o && typeof o === 'object'
                ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, k === 'voucher' || k === 'name' ? `${v}-DAI-DANG-DAC-2026-10` : nhan(v)])) : to(o));
        for (const rong of [320, 360, 390, 414, 768, 1200, 1366]) {
            const M = await mo(K, { rong, duong: lienKhach('KH-N11'), truoc: async (p) =>
                { await suaApi(MOT_KHACH, nhan)(p); await suaApi(SO_KHACH, nhan)(p); } }), o = await doHinh(M, true);
            K.kiem(`${rong}px, nợ hàng trăm tỷ: không ô số nào bị cắt, trang không cuộn ngang`, !o.tran.length && !o.ngoai.length && o.cuonNgang <= 0,
                [...o.tran, ...o.ngoai, o.cuonNgang].join(' | '));
            if (rong < 600) { const l = await doSoHep(M); K.kiem(`${rong}px, nợ hàng trăm tỷ: ba số của sổ không chạm nhau`, !l, l); }
            await dong2(M, `${rong}px, nợ hàng trăm tỷ`);
        }
    });
    await Promise.all(Array.from({ length: 3 }, async () => { while (viec.length) await viec.shift()(); }));
};

// ─── an: quản trị ẩn mảng ────────────────────────────────────────────────────
NHOM.an = async (K) => {
    const Q = await mo(K, { vai: 'qt' });
    const datAn = async (mang, an) => { const r = await api(Q.page, 'bc.api.sections.set_hidden', { sections: J([mang]), hidden: an });
        if (r.ma !== 200) throw new Error(`set_hidden ${mang}: HTTP ${r.ma}`); };
    const biDuaVe = async (duong, ten) => {
        const M = await mo(K, { duong, doi: false }), { page } = M;
        await page.waitForFunction(() => document.querySelector('#bc-view .bc-view-banner, #bc-view .bc-lv-hero') &&
            !/^#\/(cong-no|phai-tra)/.test(location.hash), null, { timeout: 15000 }).catch(() => {});
        const o = await page.evaluate(() => ({ duong: location.hash, bao: document.body.textContent.includes('Mảng báo cáo này đang được quản trị ẩn.'),
            trang: !!document.querySelector('.bc-cn-trang, .bc-cn-khoi'),
            menu: [...document.querySelectorAll('#bc-sidebar a[data-route]')].map((a) => a.dataset.route) }));
        K.kiem(`${ten}: người xem gõ thẳng đường dẫn thì bị đưa về trang đầu, có báo`, o.duong && !/cong-no|phai-tra/.test(o.duong) && o.bao && !o.trang,
            J([o.duong, o.bao, o.trang]));
        K.bang(`${ten}: không gọi máy chủ phần công nợ`, M.goi.map(([m]) => m).filter((m) => /\.cn(_ct)?\./.test(m)), []);
        await dong2(M, ten);
        return o.menu;
    };
    try {
        await datAn('cong-no', 1);
        for (const duong of [lienKhach('KH-N01'), '#/cong-no', '#/cong-no?loc=tra-truoc']) {
            const menu = await biDuaVe(duong, `ẩn Phải thu, ${duong}`);
            K.kiem(`ẩn Phải thu, ${duong}: menu không còn mục Phải thu, còn Phải trả`, !menu.includes('/cong-no') && menu.includes('/phai-tra'), J(menu));
        }
        const X = await mo(K, { duong: '#/phai-tra' });
        K.bang('ẩn Phải thu: Phải trả vẫn đủ, không có đường dẫn sang Phải thu', gonDs(await doc(X, 'ds', '#pt-ncc', true)), choNcc(D.tra, { moThu: false }));
        K.kiem('ẩn Phải thu: không đường dẫn nào trong màn dẫn tới mảng đang ẩn', !(await X.page.$('#bc-view a[href*="#/cong-no"]')));
        for (const [ten, a] of [[PHAI_THU, { detail: 1 }], [MOT_KHACH, { customer: 'KH-N01' }],
            [SO_KHACH, { customer: 'KH-N01', from_date: '', to_date: '' }]]) {
            K.kiem(`ẩn Phải thu: người xem gọi thẳng ${ten} bị từ chối`, (await api(X.page, ten, a)).ma === 403);
        }
        X.loi.length = 0;   // ba lượt 403 vừa rồi là cố ý
        await sang(X, lienNcc('NCC-01'));
        K.kiem('ẩn Phải thu: trang một nhà cung cấp vẫn mở được', (await X.page.textContent('#ct-ten')) === D.ncc['NCC-01'].d.profile.supplier &&
            !!(await X.page.$('.bc-cn-so')));
        await dong2(X, 'ẩn Phải thu, người xem');
        // Quản trị vẫn mở được cả hai
        const A = await mo(K, { vai: 'qt', duong: lienKhach('KH-N01') });
        await kiemNguoi(A, 'khach', 'KH-N01', D.khach['KH-N01'], false, 'ẩn Phải thu, quản trị');
        await sang(A, '#/phai-tra');
        K.bang('ẩn Phải thu, quản trị: vẫn có đường dẫn sang Phải thu, mục Trả trước', (await doc(A, 'ds', '#pt-ncc')).khoi[0].ghi, [GHI_AM, GHI_SANG_THU]);
        await dong2(A, 'ẩn Phải thu, quản trị');
        // Đang mở sẵn danh sách thì quản trị ẩn: bấm vào một khách, máy chủ từ chối thì nói lý do của máy chủ, không trắng màn
        await datAn('cong-no', 0);
        const S = await mo(K, { chapNhan: [403] });
        await datAn('cong-no', 1);
        await lam(S, () => S.page.click('a[data-cn-ma="KH-N01"]'));
        const k = await khungLoi(S);
        K.kiem('mảng bị ẩn khi đang xem danh sách: bấm một khách thì báo lý do, không có Thử lại', /ẩn/.test(k?.cau || '') && !k.nut.includes('Thử lại'), J(k));
        await dong2(S, 'mảng bị ẩn khi đang xem');
        await datAn('cong-no', 0);
        await datAn('phai-tra', 1);
        await biDuaVe(lienNcc('NCC-01'), 'ẩn Phải trả');
    } finally {
        await datAn('cong-no', 0);
        await datAn('phai-tra', 0);
    }
    const M = await mo(K, { duong: lienKhach('KH-N01') });
    K.kiem('mở lại mảng: người xem lại vào được', (await M.page.textContent('#ct-ten')) === D.khach['KH-N01'].d.profile.customer);
    await dong2(M, 'mở lại mảng');
    await dong2(Q, 'quản trị ẩn, mở mảng');
};

// ─── Chạy ────────────────────────────────────────────────────────────────────
const RIENG = ['an'];   // đổi cài đặt chung của hai máy chủ: chạy sau cùng, một mình
// Nhóm lâu chạy trước để bốn hàng xong cùng lúc. Site không có bảng kê: chỉ các nhóm có số khác đi.
const THU_TU = khongMt ? ['khach', 'tim', 'ds'] : ['loi', 'giu', 'cham', 'hinh', 'so', 'bam', 'tim', 'khach', 'ncc', 'ds', 'an'];
const ten = CHON.size ? THU_TU.concat(Object.keys(NHOM).filter((k) => !THU_TU.includes(k))).filter((k) => CHON.has(k)) : THU_TU;
const inSo = (K, giay) => console.log(`── ${K.ten} (${giay.toFixed(1)} giây)\n${K.dong.join('\n')}`);
async function chay(k) {
    const K = soKiem(k), t0 = Date.now();
    try { await NHOM[k](K); } catch (e) { K.kiem(`nhóm ${k} chạy hết`, false, e.stack || e); }
    inSo(K, (Date.now() - t0) / 1000);
}
const hang = ten.filter((k) => !RIENG.includes(k));
await Promise.all(Array.from({ length: SONG }, async () => { while (hang.length) await chay(hang.shift()); }));
for (const k of ten.filter((x) => RIENG.includes(x))) await chay(k);
await trinhDuyet.close();
console.log(`${dat} đạt, ${truot} trượt`);
process.exit(truot ? 1 : 0);

// Kiểm Dòng tiền (#/dong-tien), Báo cáo tài chính (#/bao-cao-tai-chinh) và các trang trong của chúng thật: trang + view thật + bc.api.dt / bc.api.tc thật trên
// MariaDB (seed_ui_tc.py, hôm nay giả 27/10/2026). Hai server cùng DB: vai người xem (BC Viewer) và vai quản trị.
// node ui_tc.mjs <viewerBase> <adminBase> [lech | trong | moi]
//   TC_NHOM=tien,khoan,so,… — chỉ chạy các nhóm đó (dùng khi thử phá); TC_SONG: số nhóm chạy cùng lúc, mặc định 4.
//   Màn được đọc như người xem đọc: chỉ chữ đang hiện, đúng cột đang hiện ở bề ngang đó. Mọi con số chờ dựng lại từ câu trả lời của API (gọi riêng từ chính
//   trang) bằng bộ định dạng viết riêng ở đây, không nhập hàm của app; nhóm chuan so với số ghi thẳng trong seed.
//   chuan    các tình huống biết trước đáp số: góp vốn, gửi có kỳ hạn, tiền đang chuyển, 64 phiếu thu một ngày, phiếu thu của mười khách, hàng trả lại…
//   tien     #/dong-tien, hai vai × 1366 / 390 px, chín kỳ: mọi ô số, từng tài khoản, từng khoản, biểu đồ kèm chú thích khi rê chuột, câu ghi chú, tham số gửi đi
//   khoan    từng khoản tiền vào, tiền ra, của cả công ty và của riêng một tài khoản: đủ người, đủ từng lần, cộng lại đúng bằng số ở màn ngoài
//   so       sổ của từng tài khoản tiền: phần tóm tắt, từng dòng, dòng ngày, xếp, lọc, hiện thêm, phần mở ra của một dòng
//   taichinh #/bao-cao-tai-chinh, ba thẻ × 1366 / 390 px, tám kỳ; mở hết các dòng ra
//   sotk     sổ của MỌI tài khoản khác, ở cả hai bề ngang
//   ky       thanh kỳ, hộp chọn kỳ, kỳ viết sai trên đường dẫn, ngày sai
//   giu      chỗ đang xem: "‹ …", Quay lại, tải lại trang, Làm mới, mở từ liên kết người khác gửi, đổi kỳ rồi quay ra
//   loi      máy chủ hỏng, mất mạng, hết phiên, máy chủ bản cũ, trả lời chậm, trả lời ngược thứ tự, tài khoản không có, thư viện biểu đồ không tải được
//   bam      Ctrl / nút giữa mở thẻ mới, bàn phím, bấm chỗ nào của dòng cũng được, bôi đen một con số để chép
//   hinh     320 – 1920 px: không cuộn ngang, không chữ nào bị cắt hay đè nhau, nút đủ cao; số hàng nghìn tỷ, tên rất dài
//   kin      không số tài khoản ngân hàng, không mã nhân viên, không số chứng từ có nhân viên, ở màn hình lẫn ở câu trả lời của máy chủ
//   an       quản trị ẩn từng mảng (chạy sau cùng, một mình)
//   Lượt lech (sổ có chứng từ ghi một bên, số dư ban đầu chưa cân, tài khoản tiền chưa đặt loại), trong (chưa có chứng từ nào), moi (sổ chỉ có một tháng):
//   chạy lại các nhóm có số khác đi, thêm nhóm rieng cho các câu báo.
import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const KIEU = ['lech', 'trong', 'moi'].find((x) => process.argv.includes(x)) || '';
const thamSo = process.argv.slice(2).filter((x) => x !== KIEU);
const nguoiXem = thamSo[0] || 'http://127.0.0.1:8194', quanTri = thamSo[1] || 'http://127.0.0.1:8195';
const CHON = new Set((process.env.TC_NHOM || '').split(',').map((x) => x.trim()).filter(Boolean));
const SONG = Number(process.env.TC_SONG) || 4;
const TONG = 'bc.api.dt.get_overview', KHOAN = 'bc.api.dt.get_group', SO_TIEN = 'bc.api.dt.get_account';
const BAO_CAO = 'bc.api.tc.get_statements', SO_TK = 'bc.api.tc.get_account';
const DT = '#/dong-tien', TC = '#/bao-cao-tai-chinh';
const duongApi = (ten) => `**/api/method/${ten}`;
// Trùng seed_ui_tc.py
const HOM_NAY = '2026-10-27', THANG_NAY = '2026-10', DAU_NAM = 5;
const TEN_HTML = 'Đại lý thử <img src=x onerror=window.__xss=1>';
const NHAN_VIEN = 'Lương, tạm ứng, hoàn chi của nhân viên';
// Không được ra khỏi máy chủ: số tài khoản ngân hàng, mã ERPNext của tài khoản (có cả số đó, luôn kết thúc bằng tên tắt công ty), mã nhân viên, số chứng từ có dòng của nhân viên
const CAM = /0099\s*887766554|0099\s*887700112|1903\s*5544\s*3322\s*11|21510001234567|0451000998877| - HGC\b|HR-EMP|Bịa|\bNV-[A-Z]+-\d/;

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
        for (let i = 0; i < Math.min(cho.length, thay.length); i++) { const l = lech(thay[i], cho[i], `${duong}[${i}]`); if (l) return l; }
        const n = Math.min(cho.length, thay.length);
        return thay.length === cho.length ? '' : `${duong} có ${thay.length} ≠ chờ ${cho.length}; phần dôi: ${J(thay.slice(n)).slice(0, 300)} ≠ ${J(cho.slice(n)).slice(0, 300)}`;
    }
    if (cho && thay && typeof cho === 'object' && typeof thay === 'object' && !Array.isArray(cho) && !Array.isArray(thay)) {
        for (const k of new Set([...Object.keys(cho), ...Object.keys(thay)])) { const l = lech(thay[k], cho[k], `${duong}.${k}`); if (l) return l; }
        return '';
    }
    return J(thay) === J(cho) ? '' : `${duong} ${J(thay)} ≠ ${J(cho)}`;
}

// ─── Định dạng (viết riêng) ──────────────────────────────────────────────────
const nguyen = (v) => Math.round(Number(v) || 0) || 0;
const so = (v) => { const n = nguyen(v); return (n < 0 ? '-' : '') + String(Math.abs(n)).replace(/\B(?=(\d{3})+$)/g, '.'); };
const mot = (v) => String(Math.round(v * 10) / 10).replace('.', ',');
const gon = (v) => {
    const a = Math.abs(v);
    if (a >= 1e9) return `${mot(v / 1e9)} tỷ`;
    if (a >= 1e6) return `${a >= 1e8 ? so(v / 1e6) : mot(v / 1e6)} tr`;
    return a >= 1e3 ? `${so(v / 1e3)}k` : so(v);
};
const dong = (v) => `${so(v)} ₫`;
const co = (v) => Math.abs(v || 0) > 0.5;
const cong = (rows, lay) => rows.reduce((s, r) => s + (lay(r) || 0), 0);
const hoa = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const thuong = (s) => s.charAt(0).toLowerCase() + s.slice(1);
const boDau = (s) => [...String(s ?? '').normalize('NFD')].filter((c) => !/\p{M}/u.test(c)).join('').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
// Ô trên màn đọc ra dạng "chữ{chú thích khi rê chuột}", đỏ vì âm thì có "!" ở đầu, xanh / đỏ khen chê thì ▲ / ▼, dòng phụ sau " | ".
const tien = (v) => `${gon(v)}{${dong(v)}}`;
const tienDau = (v) => `${v > 0 ? '+' : ''}${tien(v)}`;
const laiLo = (v) => `${v < 0 ? 'lỗ' : 'lãi'} ${gon(Math.abs(v))}`;

// Ngày, kỳ
const p2 = (n) => String(n).padStart(2, '0');
const nam = (s) => Number(s.slice(0, 4));
/** "2026-10-27" → "27/10/2026"; trùng năm y thì "27/10". */
const ngay = (s, y) => `${Number(s.slice(8, 10))}/${Number(s.slice(5, 7))}${nam(s) === y ? '' : `/${nam(s)}`}`;
const doan = ({ from, to }) => (from === to ? ngay(to) : `${ngay(from, nam(to))} – ${ngay(to)}`);
const cong1 = (iso, n) => { const t = new Date(`${iso}T00:00:00Z`); t.setUTCDate(t.getUTCDate() + n); return t.toISOString().slice(0, 10); };
const THU = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
const thu = (iso) => THU[new Date(`${iso}T00:00:00Z`).getUTCDay()];
const loaiKy = (k) => (/^nam-/.test(k) ? 'nam' : /q\d$/.test(k) ? 'quy' : k.length === 7 ? 'thang' : 'khoang');
const tenLoai = (k) => ({ nam: 'năm', quy: 'quý', thang: 'tháng', khoang: 'kỳ' }[loaiKy(k)]);
const dauKy = (k) => ({ nam: () => `${k.slice(4)}-${p2(DAU_NAM)}-01`, quy: () => `${k.slice(0, 4)}-${p2(Number(k.slice(6)) * 3 - 2)}-01`, thang: () => `${k}-01`,
    khoang: () => k.slice(0, 10) }[loaiKy(k)]());
const nhan = (k) => {
    const y = nam(k.replace('nam-', ''));
    return { nam: () => `Năm tài chính ${y}–${y + 1}`, quy: () => `Quý ${k.slice(6)}/${y}`, thang: () => `Tháng ${Number(k.slice(5))}/${y}`,
        khoang: () => { const [a, b] = k.split('_'); return a === b ? `Ngày ${ngay(b)}` : doan({ from: a, to: b }); } }[loaiKy(k)]();
};
/** Kỳ cách kỳ k đúng n kỳ. */
const buoc = (k, n) => {
    const y = nam(k.replace('nam-', '')), thangThu = (t) => `${Math.floor(t / 12)}-${p2((t % 12) + 1)}`;
    return { nam: () => `nam-${y + n}`, thang: () => thangThu(y * 12 + Number(k.slice(5)) - 1 + n),
        quy: () => { const q = y * 4 + Number(k.slice(6)) - 1 + n; return `${Math.floor(q / 4)}-q${(q % 4) + 1}`; },
        khoang: () => { const [a, b] = k.split('_'), d = Math.round((Date.parse(b) - Date.parse(a)) / 864e5) + 1; return `${cong1(a, d * n)}_${cong1(b, d * n)}`; } }[loaiKy(k)]();
};
/** Gọi kỳ để so: "tháng trước", "cùng quý năm trước". */
const tenSo = (k, kieu) => (kieu !== 'year' ? `${tenLoai(k)} trước` : tenLoai(k) === 'năm' ? 'năm trước' : `cùng ${tenLoai(k)} năm trước`);
/** Như trên, kỳ đang xem chưa hết thì nói rõ kỳ để so cũng chỉ lấy ngần ấy ngày. */
const kySo = ({ period: p, compare: c }) => `${tenSo(p.key, c.key)}${p.running && p.kind !== 'range' ? ` tính đến ${ngay(c.to, nam(p.to))}` : ''}`;
/** "tăng 5%", "gấp 3 lần" */
const hon = (nay, truoc) => {
    if (!(truoc > 0) || nay < 0) return '';
    const p = (nay / truoc - 1) * 100;
    return Math.abs(p) < 0.5 ? 'bằng nhau' : p > 200 ? `gấp ${so(nay / truoc)} lần` : `${p > 0 ? 'tăng' : 'giảm'} ${so(Math.abs(p))}%`;
};

// ─── Đọc màn (chạy trong trang) ──────────────────────────────────────────────
function caiDoc() {
    const gonChu = (s) => (s || '').replace(/\s+/g, ' ').trim();
    const thay = (e) => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
    const tho = (n) => {
        if (n.nodeType === 3) return n.data;
        if (n.nodeType !== 1 || !thay(n) || n.getAttribute('aria-hidden') === 'true') return '';
        const c = n.classList;
        let s = c.contains('bc-tc-mau') ? [...n.firstElementChild.children].map(o).join(' · ') : [...n.childNodes].map(tho).join('');
        if (n.title && !c.contains('bc-stat-value')) s = `${gonChu(s)}{${n.title}}`;
        const dau = c.contains('bc-tc-am') ? '!' : c.contains('bc-up') ? '▲' : c.contains('bc-down') ? '▼' : '';
        if (dau) s = `${dau}${gonChu(s)}`;
        if (n.tagName === 'SMALL') return s.trim() ? ` | ${gonChu(s)}` : '';
        return getComputedStyle(n).display.startsWith('inline') ? s : ` ${s} `;
    };
    const o = (e) => (e ? gonChu(tho(e)) : null);
    const cac = (goc, chon) => [...(goc || document).querySelectorAll(chon)].filter(thay).map(o);
    /** Một hàng: chữ từng ô đang hiện, rồi chỗ bấm: "›" + đường dẫn, hay mũi tên kèm đang mở / đóng. Dấu + − = trước tên thì đứng đầu, hàng cộng thì có [cộng]. */
    const hang = (tr) => {
        const nut = tr.querySelector('.bc-tc-nut'), mui = gonChu([...tr.querySelectorAll('.bc-tc-mui')].map((x) => x.textContent).join('')), dau = tr.querySelector('.bc-tc-dau')?.textContent;
        const bam = nut?.tagName === 'A' ? `›${nut.getAttribute('href')}` : nut?.tagName === 'BUTTON' ? `${mui}${{ true: 'mở', false: 'đóng' }[nut.getAttribute('aria-expanded')] || 'nút'}` : '';
        const ds = [...tr.children].filter(thay).map(o);
        if (dau) ds[0] = `${dau} ${ds[0]}`;
        if (tr.classList.contains('bc-tc-tong')) ds[0] += ' [cộng]';
        if (tr.classList.contains('bc-tc-bam') !== !!bam) ds.push('chỗ bấm và con trỏ tay không khớp nhau');
        if (nut?.tagName === 'A' && mui !== '›') ds.push(`liên kết mà mũi tên là "${mui}"`);
        return bam ? [...ds, bam] : ds;
    };
    const bang = (t) => (thay(t) ? { cot: [...t.querySelectorAll('thead th')].filter(thay).map(o), dong: [...t.querySelectorAll('tbody tr, :scope > tr')].filter(thay).map(hang) } : null);
    const the = (e) => (e ? { ten: o(e.querySelector('.bc-card-title')), bang: bang(e.querySelector('table')), ghi: cac(e, '.bc-tc-ghi') } : null);
    const trong = (goc) => { const e = goc?.querySelector('.bc-empty'); return thay(e) ? [o(e.querySelector('.bc-empty-title')), o(e.querySelector('.bc-text-sm')) || ''] : null; };
    const bieuDo = (e) => {
        if (!thay(e)) return null;
        const c = e.querySelector('canvas'), ch = c && window.Chart?.getChart(c), t = ch?.tooltip;
        const re = ch ? ch.data.labels.map((_, i) => {
            t.setActiveElements(ch.data.datasets.map((_d, d) => ({ datasetIndex: d, index: i })), { x: 0, y: 0 });
            return [...t.title, ...t.body.flatMap((b) => b.lines), ...t.footer].map(gonChu);
        }) : null;
        t?.setActiveElements([], { x: 0, y: 0 });
        return { ten: o(e.querySelector('.bc-card-title')), ghi: cac(e, '.bc-tc-ghi'), giai: cac(e, '.bc-tc-chu-giai > span'), nhan: gonChu(c?.getAttribute('aria-label')),
            cot: ch?.data.labels.map((x) => [x].flat().join(' ')), so: ch?.data.datasets.map((d) => [...d.data]), mau: ch?.data.datasets.map((d) => [d.backgroundColor].flat()), re };
    };
    window.__tc = {
        o, cac, trong,
        chu: (chon) => o(document.querySelector(chon)),
        thanh: () => { const [a, b, c] = document.querySelectorAll('.bc-tc-ky button'), ten = (x) => (x.disabled ? '' : x.getAttribute('aria-label'));
            return { ky: o(b.querySelector('.bc-tc-ky-chu')), phu: o(b.querySelector('.bc-tc-ky-phu')), truoc: ten(a), sau: ten(c) }; },
        dau: () => ({ tieuDe: document.getElementById('bc-header-title').textContent, sang: [...document.querySelectorAll('#bc-sidebar .bc-active')].map((x) => x.dataset.route).join(),
            duong: location.hash }),
        dongTien: () => ({ dau: [...document.querySelector('#dt-dau .bc-tc-hero > div').children].map(o), the: [...document.querySelectorAll('#dt-dau .bc-stat')].map((x) =>
            [o(x.querySelector('.bc-stat-label')), gonChu([...x.querySelector('.bc-stat-value').childNodes].map(tho).join('')), ...cac(x, '.bc-stat-row')]),
            ghi: cac(document, '#dt-dau > .bc-tc-ghi, #dt-dau > .bc-alert'), tk: the(document.getElementById('dt-tk')),
            ra: khoan('dt-ra'), vao: khoan('dt-vao'), bd: bieuDo(document.getElementById('dt-bd')) }),
        khoan: () => ({ ...the(document.getElementById('kt-bang')), ten: o(document.querySelector('#kt-ten h2')), phu: o(document.querySelector('#kt-ten h2 + span')), ve: ve(),
            trong: trong(document.getElementById('kt-bang')) }),
        so: () => { const b = document.getElementById('so-bang'), x = document.getElementById('so-xep');
            return { ten: o(document.querySelector('#so-ten h2')), phu: o(document.querySelector('#so-ten h2 + span')), ve: ve(), tom: bang(document.querySelector('#so-tom table')),
                ghi: cac(document, '#so-tom .bc-tc-ghi'), lien: [...document.querySelectorAll('#so-tom .bc-tc-lien')].map((a) => `${o(a)}${a.getAttribute('href')}`),
                tieuDe: o(b.querySelector('.bc-card-title')), xep: gonChu(x.selectedOptions[0].textContent),
                loc: [...b.querySelectorAll('.bc-tab')].map((t) => `${o(t)}${t.classList.contains('bc-active') && t.getAttribute('aria-selected') === 'true' ? '*' : ''}`),
                bang: bang(document.querySelector('#so-ds table')), trong: trong(document.getElementById('so-ds')), them: o(document.querySelector('[data-them]')), cat: cac(document, '#so-ds .bc-tc-ghi') }; },
        canDoi: () => ({ dau: [...document.querySelector('#tc-dau .bc-tc-hero > div').children].filter((x) => !x.matches('.bc-tc-hai-chu') && o(x)).map(o), phan: cac(document, '.bc-tc-hai-chu > span'),
            thanh: document.querySelector('.bc-tc-hai-phan i')?.style.width ?? null, bao: cac(document, '#tc-dau > .bc-alert'),
            ben: ['assets', 'liabilities', 'equity'].map((k) => the(document.getElementById(`cd-${k}`))) }),
        ketQua: () => ({ dau: document.querySelector('#tc-dau .bc-tc-hero') ? [...document.querySelector('#tc-dau .bc-tc-hero > div').children].map(o) : null,
            lo: !!document.querySelector('.bc-tc-hero.bc-tc-lo'), bao: cac(document, '#tc-dau > .bc-alert'),
            viSao: document.getElementById('tc-vi-sao') ? [o(document.querySelector('#tc-vi-sao h2')), ...cac(document, '#tc-vi-sao li')] : null, bang: the(document.getElementById('tc-bang')),
            bd: bieuDo(document.getElementById('tc-bd')), trong: trong(document.getElementById('tc-than')) }),
        thang: () => bang(document.querySelector('.bc-tc-thang')),
        taiKhoan: () => ({ tim: document.getElementById('tc-tim')?.value, trong: trong(document.getElementById('tc-ds')),
            nhom: ['assets', 'liabilities', 'equity', 'income', 'expense'].map((k) => the(document.getElementById(`tk-${k}`))).filter(Boolean) }),
        /** Hộp chọn kỳ. Nút khoá có chữ "khoá", nút đang chọn có dấu *. */
        hop: () => { const h = document.querySelector('#bc-modal-mount .bc-tc-hop'), f = h?.querySelector('form');
            const nut = (x) => `${o(x)}${x.disabled ? ' khoá' : ''}${x.classList.contains('bc-active') && x.getAttribute('aria-pressed') === 'true' ? '*' : ''}`;
            return h && { ten: o(document.querySelector('.bc-modal-title')), nhanh: [...h.querySelectorAll('.bc-tc-chip[data-ky]')].map(nut), nam: o(h.querySelector('.bc-tc-nam b')),
                doiNam: [...h.querySelectorAll('[data-nam]')].map((x) => !x.disabled), luoi: [...h.querySelectorAll('.bc-tc-o')].map(nut), ngay: f && [f.tu.value, f.den.value],
                sai: f && o(f.querySelector('.bc-tc-sai:not([hidden])')), so: [...h.querySelectorAll('[data-so]')].map(nut) }; },
        /** Khối báo lỗi trong một khối: câu, các nút, còn gì khác cạnh nó. */
        loi: (chon) => { const goc = document.querySelector(chon), e = goc?.querySelector('[data-loi]');
            return e && { cau: trong(e.parentElement), nut: [...e.querySelectorAll('button, a')].map((b) => `${o(b)}${b.disabled ? ' khoá' : ''}`), khac: goc.children.length - 1 }; },
        /** Con trỏ bàn phím đang ở đâu. */
        conTro: () => { const a = document.activeElement, d = a.dataset;
            return d.sau ? `sau ${d.sau}` : d.kyBuoc ? `kỳ ${d.kyBuoc}` : d.kyMo !== undefined ? 'kỳ' : d.nam ? `năm ${d.nam}` : a.name || (a.closest('.bc-modal-content') ? 'hộp' : a.id || a.tagName); },
        cach: () => ({ mo: document.querySelector('details.bc-card')?.open, cau: [...document.querySelectorAll('details.bc-card li')].map((x) => gonChu(x.textContent)) }),
        /** Mở hết các dòng có phần con (chỉ các dòng của bảng, không đụng tới nút khác). */
        moHet: (chon) => document.querySelectorAll(`${chon} button.bc-tc-nut[aria-expanded="false"]`).forEach((b) => b.click()),
    };
    const khoan = (id) => { const e = document.getElementById(id);
        return { ten: o(e.querySelector('h2')), trong: o(e.querySelector('.bc-tc-trong')), ghi: cac(e, '.bc-tc-ghi'), dong: [...e.querySelectorAll('a.bc-tc-khoan')].map((a) => {
            const [ten, tien, phu] = [a.querySelector('span'), a.querySelector('b'), a.querySelector('small')].map(o);
            return [ten, `${tien}${phu}`, a.querySelector('i').style.width, a.querySelector('.bc-tc-mui').textContent + a.getAttribute('href')]; }) }; };
    const ve = () => { const a = document.querySelector('[data-ve]'); return `${o(a)}${a.getAttribute('href')}`; };
    // Lời gọi máy chủ của màn còn đang chờ trả lời (lời gọi của bộ thử có dấu riêng thì không kể)
    const goc = window.fetch;
    window.__dang = 0;
    window.fetch = (url, k) => {
        if (!/\/api\/method\/bc\.api\.(dt|tc)\./.test(String(url)) || k?.headers?.['X-Thu']) return goc(url, k);
        window.__dang++;
        return goc(url, k).finally(() => { window.__dang--; });
    };
    // Đếm số lần trang ghi lại lịch sử trình duyệt
    window.__ghi = 0;
    const ghi = history.replaceState;
    history.replaceState = function (...a) { window.__ghi++; return ghi.apply(this, a); };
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
async function mo(K, { vai = 'xem', rong = 1366, cao, duong = DT, truoc, chapNhan = [], doi = true } = {}) {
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
        const m = /\/api\/method\/(bc\.api\.(?:dt|tc)\.\w+)/.exec(r.url());
        if (m && !r.headers()['x-thu']) goi.push([m[1], Object.fromEntries(new URLSearchParams(r.postData() || ''))]);
    });
    if (truoc) await truoc(page);
    await page.goto(`${goc}/bc${duong}`);
    const M = { K, page, ctx, loi, goc, goi, chapNhan, rong, hep: rong < 900 };
    M.cua = (ten) => goi.filter(([m]) => m === ten).map(([, a]) => a);
    M.quen = () => { goi.length = 0; };
    if (doi) await xong(M);
    return M;
}
/** Đợi màn đứng yên: vẽ xong khung (dòng trạng thái ở đầu trang), không còn lời gọi nào đang chờ, không còn khung chờ, biểu đồ đã vẽ. */
const xong = (M) => M.page.waitForFunction(() => (document.getElementById('bc-header-status')?.textContent || '').startsWith('Hoàn thành') && !window.__dang
    && !document.querySelector('#bc-view .bc-tc-cho, #bc-view .bc-skeleton') && [...document.querySelectorAll('#bc-view canvas')].every((c) => window.Chart?.getChart(c)), null, { polling: 30 });
/** Việc đưa sang màn khác: xoá dòng trạng thái trước để khỏi đọc nhầm của màn cũ. */
async function lam(M, viec) {
    await M.page.evaluate(() => { document.getElementById('bc-header-status').textContent = ''; });
    await viec();
    await xong(M);
}
/** Việc làm ngay trong màn đang xem: đổi kỳ, đổi thẻ, lọc. */
async function trongMan(M, viec) { await viec(); await xong(M); }
const sang = (M, duong) => lam(M, () => M.page.evaluate((h) => { location.hash = h; }, duong));
const doc = (M, ham, ...a) => M.page.evaluate(([h, x]) => window.__tc[h](...x), [ham, a]);
const duongNay = (M) => M.page.evaluate(() => location.hash);
async function dong2(M, ten) {
    const [xss, lo] = await M.page.evaluate((cam) => [window.__xss, new RegExp(cam).exec([document.documentElement.outerHTML, location.href, JSON.stringify(history.state),
        JSON.stringify({ ...sessionStorage })].join('\n'))?.[0]], CAM.source);
    M.K.kiem(`${ten}: không lỗi JS, không lỗi HTTP, tên có thẻ HTML không chạy, không lộ số tài khoản, nhân viên`, !M.loi.length && xss == null && !lo, [...M.loi, xss, lo && `lộ "${lo}"`].join(' | '));
    await M.ctx.close();
}
/** Lời gọi API của chính bộ thử, đi từ trang (có dấu riêng để không lẫn với lời gọi của màn). */
const api = async (page, ten, a = {}) => page.evaluate(async ([m, thanh]) => {
    const r = await fetch(`/api/method/${m}`, { method: 'POST', headers: { Accept: 'application/json', 'X-Thu': '1' }, body: new URLSearchParams(thanh) });
    const j = await r.json().catch(() => ({}));
    return { ma: r.status, tin: j.message };
}, [ten, a]);
/** Câu trả lời của máy chủ cho đúng các tham số này, hỏi từ một trang riêng; mỗi câu chỉ hỏi một lần cho cả bộ thử. */
const KHO = new Map(), nguon = {};
async function hoi(ten, a = {}) {
    const khoa = `${ten} ${J(a)}`;
    if (!KHO.has(khoa)) KHO.set(khoa, api(nguon.page, ten, a).then((r) => { if (r.ma !== 200) throw new Error(`${khoa}: HTTP ${r.ma}`); return r.tin; }));
    return KHO.get(khoa);
}
/** Trả lời của máy chủ đã sửa đi: các ca seed không có. */
const suaApi = (ten, sua) => (page) => page.route(duongApi(ten), async (route) => {
    if (route.request().headers()['x-thu']) return route.fallback();
    const j = JSON.parse((await lay(route)).body.toString());
    return route.fulfill({ status: 200, contentType: 'application/json', body: J({ message: sua(j.message) }) });
});
const NHOM = {};
/** Chạy các việc, nhiều nhất n việc cùng lúc. */
async function cungLuc(n, viec) { const hang = [...viec]; await Promise.all(Array.from({ length: n }, async () => { while (hang.length) await hang.shift()(); })); }
const MAY = [['xem', 1366], ['xem', 390], ['qt', 1366], ['qt', 390]], HAI_MAY = [1366, 390];
const tenMay = (vai, rong) => `${vai === 'qt' ? 'quản trị' : 'người xem'} ${rong}px`;

// ─── Chữ và số chờ thấy, dựng từ câu trả lời của máy chủ ─────────────────────
const lienSo = (goc, key, ky) => `${goc}/so?tk=${encodeURIComponent(key)}&ky=${ky}`;
/** Thanh kỳ: phu là dòng nhỏ; nút lùi khoá ở kỳ có ngày đầu của sổ, nút tới khoá khi kỳ sau chưa tới. */
const choThanh = (d, phu) => { const k = d.period.key, dau = d.meta.first_day; return { ky: nhan(k), phu, truoc: dau && dauKy(k) <= dau ? '' : `Kỳ trước: ${nhan(buoc(k, -1))}`,
    sau: dauKy(buoc(k, 1)) > d.meta.today ? '' : `Kỳ sau: ${nhan(buoc(k, 1))}` }; };
const thieuSo = (d) => `${tenSo(d.period.key, d.compare.key)}: sổ chưa đủ số`;
const phuDongTien = (d) => `${d.period.kind === 'range' ? '' : `${doan(d.period)} `}so với ${d.compare.has_data ? doan(d.compare) : thieuSo(d)}`;

function choCacKhoan(d, chieu) {
    const het = d[`${chieu}_groups`], ds = het.filter((x) => co(x.amount)), mat = het.filter((x) => !co(x.amount) && co(x.prev)).sort((a, b) => b.prev - a.prev);
    const tong = cong(ds, (x) => x.amount), lon = Math.max(0, ...ds.map((x) => x.amount)), truoc = tenSo(d.period.key, d.compare.key), k = d.period.key;
    const phan = (v) => (v / tong < 0.005 ? 'dưới 1%' : v < tong && v / tong > 0.995 ? 'hơn 99%' : `${so(v / tong * 100)}%`);
    return { ten: chieu === 'in' ? 'Tiền vào từ đâu' : 'Tiền ra cho việc gì', trong: ds.length ? null : `Kỳ này chưa có tiền ${chieu === 'in' ? 'vào' : 'ra'}.`,
        ghi: mat.length ? [`${hoa(truoc)} còn có: ${mat.slice(0, 4).map((x) => `${thuong(x.label)} ${gon(x.prev)}`).join('; ')}${mat.length > 4 ? ` và ${mat.length - 4} khoản khác` : ''}.`] : [],
        dong: ds.map((x) => [x.label, `${tien(x.amount)}| ${phan(x.amount)}${x.prev === null ? '' : ` · ${truoc} ${co(x.prev) ? gon(x.prev) : 'không có'}`}`,
            `${Number(Math.max(1, x.amount / lon * 100).toFixed(1))}%`, `›${DT}/khoan?k=${x.key}&chieu=${chieu}&ky=${k}`]) };
}
function choDongTien(d, hep) {
    const t = d.totals, doi = t.closing - t.opening, k = d.period.key, o = (v, viet = tien) => (co(v) ? viet(v) : '0'), am = (v) => `${v < -0.5 ? '!' : ''}${tien(v)}`;
    const the = (ten, nay, cu) => [ten, tien(nay), ...(cu === null ? [] : [`${hoa(kySo(d))} ${[gon(cu), hon(nay, cu)].filter(Boolean).join(', ')}`])];
    const vaoRa = (a) => (co(a.in) || co(a.out) || co(a.transfer) ? [`vào ${gon(a.in)}`, `ra ${gon(a.out)}`, a.transfer > 0.5 && `chuyển đến ${gon(a.transfer)}`,
        a.transfer < -0.5 && `chuyển đi ${gon(-a.transfer)}`].filter(Boolean).join(' · ') : 'kỳ này không có thu chi');
    const cot = (x) => (hep ? [] : [o(x.opening), o(x.in), o(x.out), o(x.transfer, tienDau)]);
    const dong1 = d.accounts.map((a) => [hep ? `${a.name} | ${vaoRa(a)}` : a.name, ...cot(a), am(a.closing), `›${lienSo(DT, a.key, k)}`]);
    const b = d.buckets, TUNG = { day: 'từng ngày', week: 'từng tuần', month: 'từng tháng' }[b.unit], thang = b.unit === 'month';
    return {
        dau: [`Còn lại đến ${ngay(d.period.to)}`, tien(t.closing), `Ngân hàng ${tien(t.bank)} · Tiền mặt ${tien(t.cash)}`,
            `Đầu kỳ có ${tien(t.opening)}, trong kỳ ${co(doi) ? `${doi > 0 ? 'thêm' : 'bớt'} ${tien(Math.abs(doi))}` : 'không đổi'}`],
        the: [the('Tiền vào', t.in, t.prev_in), the('Tiền ra', t.out, t.prev_out)],
        ghi: [...(co(t.moved) ? [`Ngoài ra đã chuyển ${tien(t.moved)} qua lại giữa các tài khoản của công ty. Đó chỉ là đổi chỗ, không tính vào tiền vào, tiền ra.${co(t.transfer)
            ? ` Còn ${tien(Math.abs(t.transfer))} ${t.transfer < 0 ? 'đã chuyển đi nhưng chưa ghi ở nơi nhận' : 'đã nhận nhưng chưa ghi ở nơi chuyển'}.` : ''}`] : []),
        ...(d.untyped.length ? [`Chưa tính ở đây vì trên ERPNext chưa đặt loại Cash hoặc Bank: ${d.untyped.map((a) => `${a.name} (${a.no}) ${gon(a.closing)}`).join(', ')
            }. Cần kế toán đặt loại cho tài khoản đó.`] : [])],
        tk: { ten: 'Tiền vào, tiền ra từng tài khoản', bang: { cot: hep ? [] : ['Tài khoản', 'Đầu kỳ', 'Tiền vào', 'Tiền ra', 'Chuyển nội bộ', 'Còn lại'],
            dong: d.accounts.length > 1 ? [...dong1, ['Tổng [cộng]', ...cot(t), tien(t.closing)]] : dong1 },
        ghi: d.hidden_accounts ? [`${so(d.hidden_accounts)} tài khoản không có số nào trong kỳ, không hiện ở đây.`] : [] },
        ra: choCacKhoan(d, 'out'), vao: choCacKhoan(d, 'in'),
        bd: b.rows.length < 2 || !b.rows.some((r) => r.in || r.out) ? null : { ten: `Tiền vào, tiền ra ${TUNG}`,
            ghi: t.low ? [`Cuối ngày ${ngay(t.low.date)} còn ít tiền nhất: ${tien(t.low.balance)}.`] : [], giai: ['Tiền vào (cột lên)', 'Tiền ra (cột xuống)'],
            nhan: `Tiền vào, tiền ra ${TUNG}. Tổng vào ${gon(t.in)}, tổng ra ${gon(t.out)}.`, cot: b.rows.map((r) => (thang ? `T${Number(r.from.slice(5, 7))}` : ngay(r.from, nam(r.from)))),
            so: [b.rows.map((r) => r.in), b.rows.map((r) => -r.out)], mau: [['#10b981'], ['#f59e0b']], re: b.rows.map((r) => [thang && r.from.endsWith('-01') ? nhan(r.from.slice(0, 7)) : doan(r),
                `Tiền vào: ${gon(r.in)}`, `Tiền ra: ${gon(r.out)}`, `Còn lại: ${gon(r.closing)}`]) },
    };
}
/** Các số của chính câu trả lời phải khớp nhau: người xem cộng tay ra đúng. '' = khớp. */
function canDongTien(d) {
    const t = d.totals, sai = [], bang = (ten, a, b) => { if (Math.abs(a - b) > 1) sai.push(`${ten}: ${so(a)} ≠ ${so(b)}`); };
    for (const x of [...d.accounts, { ...t, name: 'tổng' }]) bang(`${x.name}: đầu + vào − ra + chuyển = cuối`, x.opening + x.in - x.out + x.transfer, x.closing);
    for (const k of ['opening', 'in', 'out', 'transfer', 'closing']) bang(`cộng các tài khoản, ${k}`, cong(d.accounts, (a) => a[k]), t[k]);
    bang('ngân hàng + tiền mặt', t.bank + t.cash, t.closing);
    for (const c of ['in', 'out']) {
        bang(`cộng các khoản, ${c}`, cong(d[`${c}_groups`], (x) => x.amount), t[c]);
        if (t[`prev_${c}`] !== null) bang(`cộng các khoản kỳ trước, ${c}`, cong(d[`${c}_groups`], (x) => x.prev), t[`prev_${c}`]);
        bang(`cộng các cột biểu đồ, ${c}`, cong(d.buckets.rows, (r) => r[c]), t[c]);
        if (d[`${c}_groups`].some((x, i, ds) => i && x.amount > ds[i - 1].amount)) sai.push(`các khoản ${c} không xếp lớn trước`);
    }
    bang('số dư ở cột cuối', d.buckets.rows[d.buckets.rows.length - 1].closing, t.closing);
    if (t.low && d.buckets.unit === 'day' && d.buckets.rows.find((r) => r.from === t.low.date)?.closing !== t.low.balance) sai.push('ngày còn ít tiền nhất không khớp với cột của ngày đó');
    if (t.low && d.buckets.rows.some((r) => r.closing < t.low.balance - 1 && (r.in || r.out))) sai.push('có cột còn ít tiền hơn "ngày còn ít tiền nhất"');
    return sai.join(' | ');
}

function choKhoan(d, mo, tk = '') {
    const vao = d.group.dir === 'in', lan = (r) => `${ngay(r.date)}${r.kind ? ` | ${r.kind} ${r.voucher}${r.accounts.length ? ` ${vao ? 'vào' : 'từ'} ${r.accounts.join(', ')}` : ''}` : ''} ${so(r.amount)}`;
    return { ten: d.group.label, phu: `${vao ? 'Tiền vào' : 'Tiền ra'} ${tien(d.total)}${d.account ? `, ${d.account.name}` : ''}`,
        ve: `‹ ${d.account ? d.account.name : 'Dòng tiền'}${DT}${tk ? `/so?tk=${tk}&` : '?'}ky=${d.period.key}`, trong: d.rows.length ? null : ['Kỳ này không có khoản này', ''],
        bang: d.rows.length ? { cot: [], dong: d.rows.flatMap((x) => [[`${x.staff ? NHAN_VIEN : x.customer || x.supplier || x.name} | ${x.staff ? 'cộng theo ngày, không hiện từng phiếu'
            : `${so(x.times.length + x.more)} lần${x.no ? ` · tài khoản ${x.no}` : ''}`}`, tien(x.amount), mo ? '▴mở' : '▾đóng'],
        ...(mo ? [[[...x.times.map(lan), ...(x.more ? [`Còn ${so(x.more)} lần cũ hơn. Chọn kỳ ngắn hơn để xem hết.`] : [])].join(' ')]] : [])]) } : null,
        ghi: d.more ? [`Còn ${so(d.more.count)} dòng nhỏ hơn, cộng ${tien(d.more.amount)}. Chọn kỳ ngắn hơn để xem hết.`] : [] };
}

// Sổ của một tài khoản
const CHU = { cash: ['Tiền vào', 'Tiền ra', 'Còn lại'], balance: ['Tăng', 'Giảm', 'Số dư'], profit: ['Ghi tăng', 'Ghi giảm'] };
function lyDo(r, a) {
    const c = r.counter[0];
    if (r.transfer) return `${r.inc ? 'Nhận từ' : 'Chuyển sang'} ${c ? c.name : 'tài khoản khác'}`;
    if (r.customer || r.supplier) return r.customer || r.supplier;
    if (r.customers) return `${so(r.customers)} khách hàng`;
    if (r.suppliers) return `${so(r.suppliers)} nhà cung cấp`;
    if (!c) return r.inc === r.dec ? 'Ghi qua lại trong cùng tài khoản' : 'Chứng từ chỉ ghi một bên';
    if (!c.cash || a.kind === 'cash') return c.name;
    const ghiNo = a.side === 'debit' ? r.inc > r.dec : r.dec > r.inc;   // tài khoản này ghi Nợ thì tài khoản tiền ghi Có: tiền đi ra
    return `${ghiNo ? 'Chi từ' : 'Thu vào'} ${c.name}`;
}
/** mo: các số thứ tự dòng đang mở; het: số dòng đang hiện. */
function choBangSo(d, hep, het = 60, mo = []) {
    const a = d.account, lon = d.sort === 'big', lai = a.kind === 'profit', tienMat = a.kind === 'cash', chu = CHU[a.kind], o = (v) => (co(v) ? so(v) : ''), ra = [];
    const ghi = (no) => (tienMat ? '' : ` | ghi ${no ? 'Nợ' : 'Có'}`), no = a.side === 'debit';
    d.rows.slice(0, het).forEach((r, i) => {
        const v = r.inc - r.dec, truoc = d.rows[i - 1];
        if (hep && !lon && r.date !== truoc?.date) ra.push([`${thu(r.date)}, ${ngay(r.date, nam(d.period.to))}${lai || d.only ? '' : ` ${tienMat ? 'còn' : 'số dư'} ${so(r.balance)}`}`]);
        const ten = `${r.staff ? NHAN_VIEN : lyDo(r, a)} | ${hep && lon ? `${ngay(r.date)} · ` : ''}${r.staff ? 'cộng cả ngày, không hiện từng phiếu' : `${r.kind} ${r.voucher}`}`;
        const doi = r.staff ? '' : [...new Set(r.counter.map((c) => c.no || c.name))].join(', ') + (r.counter_more ? ', …' : '');
        const bam = r.staff ? [] : [mo.includes(i) ? '▴mở' : '▾đóng'];
        ra.push(hep ? [ten, `${v < 0 ? '−' : lai || !v ? '' : '+'}${so(Math.abs(v))}`, ...bam] : [ngay(r.date), ten, doi, o(r.inc), o(r.dec), ...(lai ? [] : [lon ? '' : so(r.balance)]), ...bam]);
        if (mo.includes(i)) ra.push([choMoRa(r, a)]);
    });
    return { cot: hep ? [] : ['Ngày', 'Nội dung', 'Đối ứng', `${chu[0]}${ghi(no)}`, `${chu[1]}${ghi(!no)}`, ...(lai ? [] : [chu[2]])], dong: ra };
}
const choMoRa = (r, a) => [`Ngày ghi sổ ${ngay(r.date)}`, r.counter.length && 'Tài khoản đối ứng', ...r.counter.map((c) =>
    `${c.no} ${c.name}${c.customer || c.supplier ? `, ${c.customer || c.supplier}` : ''} ${c.no === a.no && c.name === a.name && c.amount > 0 ? '+' : ''}${so(c.amount)}`),
    r.counter_more && `và ${so(r.counter_more)} dòng khác`, a.kind !== 'profit' && r.balance !== null && `${a.kind === 'cash' ? 'Còn lại' : 'Số dư'} sau chứng từ này ${so(r.balance)}`].filter(Boolean).join(' ');
function choTom(d, tk, mo = false) {
    const a = d.account, am = (v) => `${v < -0.5 ? '!' : ''}${so(v)}`, dau = `Đầu ngày ${ngay(d.period.from)}`, cuoi = `Hết ngày ${ngay(d.period.to)} [cộng]`;
    const phan = (ten, dauSo, v, c) => { const ds = d[`${c}_groups`]; return [[ten, `${dauSo} ${so(v)}`, ...(ds.length ? [mo ? '▴mở' : '▾đóng'] : [])],
        ...(mo ? ds.map((x) => [x.label, so(x.amount), `›${DT}/khoan?tk=${encodeURIComponent(tk)}&k=${x.key}&chieu=${c}&ky=${d.period.key}`]) : [])]; };
    const dong1 = { cash: () => [[dau, am(d.opening)], ...phan('Tiền vào', '+', d.in, 'in'), ...phan('Tiền ra', '−', d.out, 'out'),
        ...(co(d.transfer_in) ? [['Chuyển đến từ tài khoản khác', `+ ${so(d.transfer_in)}`]] : []), ...(co(d.transfer_out) ? [['Chuyển sang tài khoản khác', `− ${so(d.transfer_out)}`]] : []), [cuoi, am(d.closing)]],
    balance: () => [[dau, am(d.opening)], ['Tăng', `+ ${so(d.inc)}`], ['Giảm', `− ${so(d.dec)}`], [cuoi, am(d.closing)]],
    profit: () => [...(co(d.dec) ? [['Ghi tăng', `+ ${so(d.inc)}`], ['Ghi giảm', `− ${so(d.dec)}`]] : []), ['Cộng trong kỳ [cộng]', am(d.closing)]] }[a.kind]();
    return { cot: [], dong: dong1 };
}
function choSo(d, tk, { hep, goc = DT, het = 60, moTom = false, moDong = [], moMang = () => true } = {}) {
    const a = d.account, tienMat = a.kind === 'cash', s = d.split, k = d.period.key, con = d.rows.length - het, ghi = [];
    if (s && co(s.receivable) && co(s.payable)) {
        ghi.push(`${s.party === 'customer' ? `${so(s.receivable_count)} khách còn nợ ${gon(s.receivable)}, ${so(s.payable_count)} khách trả trước ${gon(s.payable)}.` : s.party === 'supplier'
            ? `Còn nợ ${so(s.payable_count)} nhà cung cấp ${gon(s.payable)}, đã trả trước ${so(s.receivable_count)} nhà cung cấp ${gon(s.receivable)}.`
            : `Còn phải thu ${gon(s.receivable)}, còn phải trả ${gon(s.payable)}.`} Bảng cân đối ghi hai số này ở hai bên, không trừ cho nhau.`);
    }
    if (d.closed) ghi.push(`Không kể ${so(d.closed.count)} bút toán kết chuyển cuối kỳ, ${gon(d.closed.amount)}: đó là việc khoá sổ, không phải doanh thu hay chi phí.`);
    const lien = { customer: ['cong-no', 'Xem từng khách ở mục Phải thu ›'], supplier: ['phai-tra', 'Xem từng nhà cung cấp ở mục Phải trả & quỹ ›'] }[s?.party];
    const trong = { in: 'Kỳ này không có tiền vào', out: 'Kỳ này không có tiền ra' }[d.only];
    return { ten: a.name, phu: a.no ? `Tài khoản ${a.no}` : null, ve: goc === DT ? `‹ Dòng tiền${DT}?ky=${k}` : `‹ Báo cáo tài chính${TC}?xem=tai-khoan&ky=${k}`,
        tom: choTom(d, tk, moTom), ghi, lien: lien && moMang(lien[0]) ? [`${lien[1]}#/${lien[0]}`] : [], tieuDe: tienMat ? 'Từng lần thu chi' : 'Từng chứng từ',
        xep: d.sort === 'big' ? 'Số lớn trước' : 'Mới nhất trước', loc: tienMat ? [['Tất cả', ''], ['Tiền vào', 'in'], ['Tiền ra', 'out']].map(([t, m]) => `${t}${d.only === m ? '*' : ''}`) : [],
        bang: d.rows.length ? choBangSo(d, hep, het, moDong) : null,
        trong: d.rows.length ? null : [trong || 'Kỳ này không có chứng từ nào', trong || a.kind === 'profit' ? '' : `Số dư vẫn là ${gon(d.closing)}.`],
        them: con > 0 ? `Xem thêm ${so(Math.min(60, con))} dòng, còn ${so(con)}` : null,
        cat: con <= 0 && d.cut ? [`Kỳ này có nhiều chứng từ: chỉ hiện ${so(d.rows.length)} dòng ${d.sort === 'big' ? 'lớn nhất' : 'mới nhất'}. Chọn kỳ ngắn hơn để xem hết.`] : [] };
}
/** Sổ phải tự khớp: số dư từng dòng nối nhau, cộng các dòng bằng phần tóm tắt. '' = khớp. */
function canSo(d) {
    const tienMat = d.account.kind === 'cash', sai = [], r = d.rows, tang = tienMat ? d.in + d.transfer_in : d.inc, giam = tienMat ? d.out + d.transfer_out : d.dec;
    if (Math.abs((d.opening || 0) + tang - giam - d.closing) > 1) sai.push('đầu + tăng − giảm ≠ cuối');
    if (d.sort === 'new' && !d.only) {
        if (r.length && r[0].balance !== d.closing) sai.push(`dòng mới nhất còn ${r[0].balance} ≠ ${d.closing}`);
        r.forEach((x, i) => { if (i && Math.abs(r[i - 1].balance - r[i - 1].inc + r[i - 1].dec - x.balance) > 1) sai.push(`số dư đứt ở dòng ${i + 1}`); });
    }
    if (r.some((x, i) => i && (d.sort === 'new' ? x.date > r[i - 1].date : Math.max(x.inc, x.dec) > Math.max(r[i - 1].inc, r[i - 1].dec) + 1))) sai.push('sai thứ tự');
    if (!d.cut && !d.only && (Math.abs(cong(r, (x) => x.inc) - tang) > 1 || Math.abs(cong(r, (x) => x.dec) - giam) > 1)) sai.push('cộng các dòng ≠ phần tóm tắt');
    if (tienMat) for (const [c, v] of [['in', d.in], ['out', d.out]]) if (Math.abs(cong(d[`${c}_groups`], (x) => x.amount) - v) > 1) sai.push(`cộng các khoản ${c} ≠ ${so(v)}`);
    return sai.slice(0, 5).join(' | ');
}

// Báo cáo tài chính
const donVi = (ds) => { const lon = Math.max(0, ...ds.map((v) => Math.abs(v || 0))); return lon >= 1e8 ? [1e6, 'triệu đồng'] : lon >= 1e5 ? [1e3, 'nghìn đồng'] : [1, 'đồng']; };
const oSo = (v, chia, doAm) => (v === null ? '–' : !co(v) ? '0' : `${Math.round(v / chia) < 0 && doAm ? '!' : ''}${so(v / chia)}{${dong(v)}}`);
const oLech = (v, cu, chia, tot) => { if (cu === null) return ''; const x = Math.round((v - cu) / chia); return `${!x || !tot ? '' : x * tot > 0 ? '▲' : '▼'}${x > 0 ? '+' : ''}${so(x)}`; };
/** Các hàng của một bảng báo cáo. ds: [{label, hint, op, tong, tot, am, amount, prev, accounts}]; mo: mở hết phần con; moTien: người xem mở được mảng Dòng tiền. */
function choHang(ds, { hep, chia, dt = 0, coTruoc, mo, ky, moTien = true }) {
    const lien = (t) => (t.key && (moTien || !t.cash) ? `›${lienSo(TC, t.key, ky)}` : '');
    const o = (x, tot, am) => [oSo(x.amount, chia, am), ...(dt && !hep ? [`${so(x.amount / dt * 100)}%`] : []), ...(coTruoc ? [oSo(x.prev, chia, am), ...(hep ? [] : [oLech(x.amount, x.prev, chia, tot)])] : [])];
    return ds.flatMap((x) => {
        const tk = x.accounts || [], mot = tk.length === 1 && lien(tk[0]), nhieu = tk.length > 0 && !mot, tong = x.op === '=' || x.tong, hint = x.hint && !(dt && !hep) ? ` | ${x.hint}` : '';
        const ten = `${{ '-': '− ', '+': '+ ', '=': '= ' }[x.op] || ''}${x.label}${hint}${tong ? ' [cộng]' : ''}`;
        return [[ten, ...o(x, x.tot || 0, x.op === '=' || x.am), ...(mot ? [mot] : nhieu ? [mo ? '▴mở' : '▾đóng'] : [])],
            ...(nhieu && mo ? tk.map((t) => [`${t.name}${t.no ? ` | ${t.no}` : ''}`, ...o(t, 0, false), ...(lien(t) ? [lien(t)] : [])]) : [])];
    });
}
const NGHIA = { assets: 'Tài sản công ty có gì', liabilities: 'Nợ phải trả công ty nợ ai', equity: 'Vốn chủ sở hữu phần của chủ công ty' };
function choCanDoi(d, hep, mo = false, moTien = true) {
    const b = d.balance, [ts, no, von] = b.sides, p = d.period, ten = tenLoai(p.key), [chia, dv] = donVi(b.sides.flatMap((s) => [s.amount, s.prev])), pt = ts.amount > 0 ? no.amount / ts.amount * 100 : null;
    const phan = (chu, s, ty) => `${chu} ${tien(s.amount)}${pt === null ? '' : ` · ${so(ty)}%`}`, tam = von.lines.find((x) => x.key === 'temporary'), coTruoc = b.compare.has_data;
    const cot = [`Khoản mục | ${dv}`, `${p.running ? 'Đến nay' : `Cuối ${ten}`} | ${ngay(p.to)}`, ...(coTruoc ? [`${d.compare.key === 'year' ? 'Năm trước' : `Đầu ${ten}`} | ${ngay(b.compare.date)}`, ...(hep ? [] : ['Tăng, giảm'])] : [])];
    const sua = (x) => {
        const am = { cash: 'đang âm: sổ ghi chi nhiều hơn thu', stock: 'đang âm: sổ ghi xuất nhiều hơn nhập' }[x.key];
        if (am && x.amount < -0.5) return { ...x, hint: am, am: true };
        return x.key === 'retained' && co(b.year.profit) ? { ...x, hint: `trong đó ${thuong(nhan(`nam-${nam(b.year.from)}`))} ${laiLo(b.year.profit)}` } : x;
    };
    return { dau: [`Đến ${ngay(p.to)}, công ty có`, tien(ts.amount)], phan: [phan('Nợ phải trả', no, pt), phan('Vốn chủ sở hữu', von, 100 - pt)],
        thanh: pt === null ? null : `${Number(Math.min(100, Math.max(0, pt)).toFixed(1))}%`,
        bao: [...(Math.abs(b.diff) >= 1000 ? [`Hai bên lệch nhau ${tien(Math.abs(b.diff))}: sổ cái có chứng từ chỉ ghi một bên. Cần kế toán kiểm tra.`] : []),
            ...(tam && Math.abs(tam.amount) >= 1000 ? [`Kế toán chưa nhập đủ số dư ban đầu: còn lệch ${tien(Math.abs(tam.amount))} ở tài khoản tạm, nên bảng này chưa đúng hẳn.`] : [])],
        ben: b.sides.map((s) => ({ ten: NGHIA[s.key], ghi: [], bang: { cot, dong: choHang([...s.lines.map(sua),
            { label: `Cộng ${{ assets: 'tài sản', liabilities: 'nợ phải trả', equity: 'vốn chủ sở hữu' }[s.key]}`, tong: true, amount: s.amount, prev: s.prev }], { hep, chia, coTruoc, mo, ky: p.key, moTien }) } })) };
}
const tenCot = (k, a, khacNam) => { const y = nam(a.to), m = Number(a.to.slice(5, 7)), q = Math.ceil(m / 3), d = nam(a.from);
    return `${{ thang: khacNam ? `${m}/${y}` : `Tháng ${m}`, quy: khacNam ? `Q${q}/${y}` : `Quý ${q}`, nam: `${d}–${String(d + 1).slice(2)}` }[loaiKy(k)]} | đến ${ngay(a.to, y)}`; };
/** Các dòng người xem thấy: bỏ dòng không có số ở cả hai kỳ; chưa ghi thuế thì dừng ở lãi trước thuế; hai dòng cộng liền nhau thì chỉ giữ dòng sau. */
function dongKetQua(lines) {
    const coSo = lines.filter((x) => x.op === '=' || co(x.amount) || co(x.prev)), coThue = coSo.some((x) => x.key === 'income_tax'), ra = [];
    for (const x of coSo) {
        if (x.key === 'net' && !coThue) continue;
        if (x.op === '=' && ra.length && ra[ra.length - 1].op === '=') ra.pop();
        ra.push(x);
    }
    return ra;
}
function choBaoKq(d, ln) {
    const p = d.period, f = d.income.full, t = d.income.missing, ra = [], ky = tenLoai(p.key);
    const thieu = t && `${t.accounts.slice(0, 3).map((a) => a.name).join(', ')}${t.accounts.length > 3 ? ` và ${t.accounts.length - 3} khoản khác` : ''} (tháng trước đó ${gon(t.amount)})`;
    if (p.running) {
        ra.push(`${hoa(ky)} này chưa hết. Lương, khấu hao và nhiều chi phí khác thường được ghi vào cuối tháng${thieu ? `, đến nay chưa thấy ${thieu}` : ''}.${f ? ` ${hoa(tenSo(p.key, d.compare.key))
            } đến ${ngay(d.compare.to, nam(f.to))} ${laiLo(ln.before_tax.prev)}, hết ${ky} ${laiLo(f.before_tax)}.` : ''}`);
    } else if (thieu) ra.push(`${nhan(t.month)} không có ${thieu}. Nếu là kế toán chưa ghi thì lãi thực tế thấp hơn số ở đây.`);
    if (ln.net_revenue.amount > 0.5 && !co(ln.cost.amount) && !co(ln.making?.amount)) ra.push('Sổ của kỳ này chưa có giá vốn hàng bán, nên lãi ở đây cao hơn thực tế.');
    return ra;
}
const p1 = (v) => (Math.round(v * 10) / 10).toFixed(1).replace('.', ',');
function choViSao(d) {
    const ds = d.income.why;
    if (!ds?.length) return null;
    const lonNhat = Math.max(...ds.map((w) => Math.abs(w.effect))), xep = [...ds].sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)), nguong = Math.max(5e5, lonNhat * 0.03);
    const chinh = xep.slice(0, 5).filter((w) => Math.abs(w.effect) >= nguong), tong = cong(ds, (w) => w.effect), con = tong - cong(chinh, (w) => w.effect);
    if (!chinh.length) return null;
    const tuDen = (w) => { const v = gon(w.from) === gon(w.to) ? (x) => `${so(x / 1e6)} tr` : gon; return `từ ${v(w.from)} ${w.to >= w.from ? 'lên' : 'xuống'} ${v(w.to)}`; };
    const chu = { volume: (t) => [`Bán được ${t ? 'nhiều' : 'ít'} hơn`, (w) => `doanh thu thuần ${tuDen(w)}`],
        margin: (t) => [`Lãi gộp trên mỗi đồng bán ${t ? 'cao' : 'thấp'} hơn`, (w) => `bán 100 đồng lãi gộp ${p1(w.to)} đồng, trước đó ${p1(w.from)} đồng`],
        gross: (t) => [`Lãi gộp ${t ? 'tăng' : 'giảm'}`, tuDen], selling: (t) => [`Chi phí bán hàng ${t ? 'giảm' : 'tăng'}`, tuDen], admin: (t) => [`Chi phí quản lý ${t ? 'giảm' : 'tăng'}`, tuDen],
        finance: () => ['Lãi vay, thu chi tài chính'], other: () => ['Thu nhập, chi phí khác'] };
    const dong1 = (v) => `${v >= 0 ? '▲' : '▼'}${tienDau(v)}`;
    return [`Vì sao lãi ${tong >= 0 ? 'hơn' : 'kém'} ${tenSo(d.period.key, d.compare.key)} ${gon(Math.abs(tong))}`, ...chinh.map((w) => { const [ten, phu] = chu[w.key](w.effect >= 0);
        return `${ten}${phu ? ` | ${phu(w)}` : ''} ${dong1(w.effect)}`; }), ...(Math.abs(con) >= 5e4 ? [`Các khoản khác ${dong1(con)}`] : [])];
}
const thangCoSo = (d) => { const i = d.income.months.findIndex((m) => m.has_data); return i < 0 ? [] : d.income.months.slice(i); };
function choKetQua(d, hep, mo = false) {
    const ls = d.income.lines, ln = Object.fromEntries(ls.map((x) => [x.key, x])), k = d.period.key, coTruoc = d.compare.has_data, ms = thangCoSo(d);
    const bd = ms.length < 2 ? null : { ten: `Lãi, lỗ ${ms.length} tháng gần nhất`, ghi: [`Tỷ đồng, trước thuế. Cột đỏ hướng xuống là lỗ.${d.period.running ? ' Tháng cuối chưa hết.' : ''}`], giai: [],
        nhan: 'Lãi, lỗ từng tháng, số ở bảng ngay dưới', cot: ms.map((m, i) => `T${Number(m.key.slice(5))}${!i || m.key.endsWith('-01') ? ` ${nam(m.key)}` : ''}`), so: [ms.map((m) => m.before_tax)],
        mau: [ms.map((m, i) => (m.before_tax < 0 ? '#ef4444' : d.period.running && i === ms.length - 1 ? '#c4b5fd' : '#7c3aed'))],
        re: ms.map((m) => [nhan(m.key), hoa(laiLo(m.before_tax)), `Doanh thu thuần ${gon(m.revenue)}`]) };
    if (!ls.some((x) => co(x.amount) || co(x.prev))) return { dau: null, lo: false, bao: [], viSao: null, bang: null, bd, trong: ['Kỳ này chưa có doanh thu, chi phí', 'Kế toán chưa ghi hoá đơn, chi phí nào của kỳ này.'] };
    const v = ln.before_tax.amount, cu = ln.before_tax.prev, thue = ln.income_tax?.amount, dt = ln.net_revenue.amount > 0.5 ? ln.net_revenue.amount : 0, [chia, dv] = donVi(ls.flatMap((x) => [x.amount, x.prev]));
    const khacNam = nam(d.period.to) !== nam(d.compare.to), KHEN = ['revenue', 'net_revenue', 'gross', 'operating', 'before_tax', 'net'], TY_LE = ['cost', 'gross', 'selling', 'admin'];
    return { dau: [`${v < 0 ? 'Lỗ' : 'Lãi'} trước thuế, ${doan(d.period)}`, tien(Math.abs(v)), cu === null ? `${hoa(tenSo(k, d.compare.key))} sổ chưa đủ số để so.` : Math.abs(v - cu) < 5e4 ? `Bằng ${kySo(d)}.`
        : `${v > cu ? 'Hơn' : 'Kém'} ${tien(Math.abs(v - cu))} so với ${kySo(d)} (${laiLo(cu)}).`, ...(co(thue) ? [`Trừ thuế thu nhập doanh nghiệp ${tien(thue)}, còn ${laiLo(ln.net.amount)}.`] : [])],
    lo: v < 0, bao: choBaoKq(d, ln), viSao: choViSao(d), bd, trong: null,
    bang: { ten: 'Kết quả kinh doanh', ghi: d.income.closed ? [`Đã bỏ ra ${so(d.income.closed)} bút toán kết chuyển cuối kỳ: đó là việc khoá sổ, không phải doanh thu hay chi phí.`] : [],
        bang: { cot: [`Khoản mục | ${dv}`, tenCot(k, d.period, khacNam), ...(dt && !hep ? ['% doanh thu | thuần'] : []), ...(coTruoc ? [tenCot(k, d.compare, khacNam), ...(hep ? [] : ['Tăng, giảm'])] : [])],
            dong: choHang(dongKetQua(ls).map((x) => ({ ...x, tot: KHEN.includes(x.key) ? 1 : 0, hint: dt && TY_LE.includes(x.key) && co(x.amount) ? `${so(x.amount / dt * 100)}% doanh thu` : '' })),
                { hep, chia, dt, coTruoc, mo, ky: k }) } } };
}
const choThang = (d) => ({ cot: ['Tháng', 'Doanh thu thuần', 'Lãi, lỗ'], dong: [...thangCoSo(d)].reverse().map((m) => [`${Number(m.key.slice(5))}/${nam(m.key)}`, tien(m.revenue),
    `${m.before_tax < 0 ? '!' : ''}${tien(m.before_tax)}`, 'nút']) });
const TEN_NHOM = { assets: 'Tài sản', liabilities: 'Nợ phải trả', equity: 'Vốn chủ sở hữu', income: 'Doanh thu, thu nhập', expense: 'Chi phí' };
function choTaiKhoan(d, hep, tim = '', moTien = true) {
    const q = boDau(tim).trim(), ds = d.accounts.filter((r) => boDau(`${r.no} ${r.name}`).includes(q)), o = (v) => (co(v) ? tien(v) : '0');
    return { tim, trong: ds.length ? null : q ? ['Không có tài khoản nào khớp', 'Gõ số tài khoản, ví dụ 131, hoặc một phần tên. Tài khoản không có số trong kỳ thì không có ở đây.'] : ['Kỳ này chưa có tài khoản nào có số', ''],
        nhom: Object.keys(TEN_NHOM).filter((g) => ds.some((r) => r.group === g)).map((g) => {
            const lai = g === 'income' || g === 'expense';
            const phu = (r) => [r.no, r.hint, co(r.inc) && (!lai || co(r.dec)) && `tăng ${gon(r.inc)}`, co(r.dec) && `giảm ${gon(r.dec)}`, !co(r.inc) && !co(r.dec) && 'kỳ này không đổi'].filter(Boolean).join(' · ');
            return { ten: `${TEN_NHOM[g]}${hep ? ` ${lai ? 'trong kỳ' : `còn đến ${ngay(d.period.to)}`}` : ''}`, ghi: [], bang: {
                cot: hep ? [] : ['Tài khoản', ...(lai ? [] : ['Đầu kỳ']), 'Tăng', 'Giảm', lai ? 'Trong kỳ' : 'Cuối kỳ'],
                dong: ds.filter((r) => r.group === g).map((r) => [[r.name, hep ? phu(r) : [r.no, r.hint].filter(Boolean).join(', ')].filter(Boolean).join(' | '), ...(hep ? [] : [...(lai ? [] : [o(r.opening)]), o(r.inc), o(r.dec)]),
                    tien(r.closing), ...(moTien || !r.cash ? [`›${lienSo(TC, r.key, d.period.key)}`] : [])]) } }; }) };
}
const phuTaiChinh = { 'can-doi': (d) => `Số ở ngày ${ngay(d.period.to)} so với ${!d.balance.compare.has_data ? thieuSo(d) : `${d.compare.key === 'year' ? '' : 'đầu ngày '}${ngay(d.balance.compare.date)}`}`,
    'ket-qua': (d) => `${doan(d.period)} so với ${d.compare.has_data ? doan(d.compare) : thieuSo(d)}`, 'tai-khoan': (d) => doan(d.period) };
/** Ba báo cáo phải tự khớp và khớp nhau. '' = khớp. */
function canTaiChinh(d) {
    const sai = [], bang = (ten, a, b) => { if (Math.abs(a - b) > 1.5) sai.push(`${ten}: ${so(a)} ≠ ${so(b)}`); }, [ts, no, von] = d.balance.sides, ln = Object.fromEntries(d.income.lines.map((x) => [x.key, x]));
    for (const k of ['amount', ...(d.balance.compare.has_data ? ['prev'] : [])]) {
        if (k === 'amount' || !d.balance.diff) bang(`tài sản = nợ + vốn (${k})`, ts[k], no[k] + von[k] + (k === 'amount' ? d.balance.diff : 0));
        for (const s of d.balance.sides) { bang(`cộng ${s.key} (${k})`, cong(s.lines, (x) => x[k]), s[k]); s.lines.forEach((x) => bang(`${x.label} (${k})`, cong(x.accounts, (t) => t[k]), x[k])); }
    }
    for (const k of ['amount', ...(d.compare.has_data ? ['prev'] : [])]) {
        let chay = 0;
        for (const x of d.income.lines) {
            if (x.op === '=') bang(`${x.label} (${k})`, x[k], chay);
            else { chay += (x.op === '-' ? -1 : 1) * x[k]; bang(`${x.label} (${k})`, cong(x.accounts, (t) => t[k]), x[k]); }
        }
    }
    if (d.income.why) bang('các lý do', cong(d.income.why, (w) => w.effect), ln.before_tax.amount - ln.before_tax.prev);
    if (loaiKy(d.period.key) === 'thang') { const m = d.income.months[11]; bang('tháng cuối trong biểu đồ', m.before_tax, ln.before_tax.amount); bang('doanh thu tháng cuối', m.revenue, ln.net_revenue.amount); }
    const nhom = (g) => cong(d.accounts.filter((r) => r.group === g), (r) => (r.hint ? -1 : 1) * r.closing);
    bang('cộng các tài khoản doanh thu, chi phí = lãi sau thuế', nhom('income') - nhom('expense'), ln.net.amount);
    for (const r of d.accounts) bang(`${r.no}: đầu + tăng − giảm`, (r.opening || 0) + r.inc - r.dec, r.closing);
    return sai.slice(0, 6).join(' | ');
}

// ─── tien: #/dong-tien ───────────────────────────────────────────────────────
const duongKy = (goc, ky, so1 = 'prev', them = '') => { const q = [them, ky && `ky=${ky}`, so1 === 'year' && 'so=year'].filter(Boolean).join('&'); return `${goc}${q ? `?${q}` : ''}`; };
const KY_TIEN = [['', 'prev'], ['2026-09', 'prev'], ['2026-q3', 'prev'], ['nam-2026', 'year'], ['nam-2025', 'year'], ['2026-10-05_2026-10-11', 'prev'], ['2026-10-15_2026-10-15', 'prev'],
    ['2025-06', 'prev'], ['2026-q4', 'prev']];
async function kiemTien(M, ky, so1, ten) {
    const { K } = M, d = await hoi(TONG, { ...(ky ? { ky } : {}), so: so1 });
    if (!d.accounts.length && (!d.meta.first_day || d.period.to < d.meta.first_day)) {
        K.bang(`${ten}: nói rõ kỳ này sổ chưa có số`, await M.page.evaluate(() => window.__tc.trong(document.getElementById('dt-than'))),
            ['Kỳ này sổ chưa có số', d.meta.first_day ? `Sổ của công ty bắt đầu từ ${ngay(d.meta.first_day)}.` : 'Kế toán chưa ghi chứng từ nào.']);
        return d;
    }
    K.bang(`${ten}: mọi số, mọi chữ`, await doc(M, 'dongTien'), choDongTien(d, M.hep));
    K.bang(`${ten}: thanh kỳ`, await doc(M, 'thanh'), choThanh(d, phuDongTien(d)));
    K.kiem(`${ten}: cộng tay ra đúng`, !canDongTien(d), canDongTien(d));
    return d;
}
NHOM.tien = async (K) => {
    const ky = KIEU ? [['', 'prev'], ['2026-10-05_2026-10-11', 'prev'], ['nam-2026', 'year'], ['2025-06', 'prev']] : KY_TIEN;
    await cungLuc(2, MAY.map(([vai, rong]) => async () => {
        const M = await mo(K, { vai, rong });
        for (const [k, so1] of ky) {
            const ten = `${tenMay(vai, rong)}, ${k || 'chưa chọn kỳ'}${so1 === 'year' ? ' so năm trước' : ''}`;
            if (k) { M.quen(); await sang(M, duongKy(DT, k, so1)); }
            await kiemTien(M, k, so1, ten);
            K.bang(`${ten}: hỏi máy chủ một lần, đúng tham số`, M.goi, [[TONG, { ...(k ? { ky: k } : {}), so: so1 }]]);
        }
        K.bang(`${tenMay(vai, rong)}: tiêu đề, mục menu đang sáng`, await doc(M, 'dau'), { tieuDe: 'Dòng tiền', sang: '/dong-tien', duong: duongKy(DT, ...ky[ky.length - 1]) });
        const cach = await doc(M, 'cach');
        if (!KIEU) K.kiem(`${tenMay(vai, rong)}: có phần "Cách tính", lúc đầu đóng`, cach.mo === false && cach.cau.length === 5 && cach.cau.every((x) => x.length > 40), J(cach));
        await dong2(M, tenMay(vai, rong));
    }));
};

// ─── khoan: một khoản gồm những gì ───────────────────────────────────────────
async function kiemKhoan(M, a, ten, tong) {
    const { K } = M, d = await hoi(KHOAN, a), tk = a.tk || '';
    await sang(M, `${DT}/khoan?${tk ? `tk=${tk}&` : ''}k=${a.k}&chieu=${a.chieu}&ky=${a.ky}`);
    K.bang(`${ten}: lúc mở`, await doc(M, 'khoan'), choKhoan(d, false, tk));
    await M.page.evaluate(() => window.__tc.moHet('#kt-bang'));
    K.bang(`${ten}: mở hết từng dòng`, await doc(M, 'khoan'), choKhoan(d, true, tk));
    K.bang(`${ten}: thanh kỳ`, await doc(M, 'thanh'), choThanh(d, doan(d.period)));
    const sai = d.rows.filter((r) => !r.more && Math.abs(cong(r.times, (x) => x.amount) - r.amount) > 1).map((r) => r.customer || r.supplier || r.name || 'nhân viên');
    K.kiem(`${ten}: từng lần cộng lại bằng dòng, các dòng cộng lại bằng số ở màn ngoài`, !sai.length && Math.abs(cong(d.rows, (r) => r.amount) + (d.more?.amount || 0) - d.total) < 2
        && Math.abs(d.total - tong) < 2, `${sai.join(', ')} · ${cong(d.rows, (r) => r.amount)} · ${d.total} · ${tong}`);
}
NHOM.khoan = async (K) => {
    const d = await hoi(TONG, { so: 'prev' }), n = await hoi(TONG, { ky: 'nam-2026', so: 'prev' }), viec = ['in', 'out'].flatMap((chieu) => d[`${chieu}_groups`].filter((x) => co(x.amount)).map((x) =>
        [{ k: x.key, chieu, ky: THANG_NAY }, x.amount]));
    for (const key of ['1121', '1111']) {
        const s = await hoi(SO_TIEN, { tk: key, ky: THANG_NAY });
        for (const chieu of ['in', 'out']) viec.push(...s[`${chieu}_groups`].map((x) => [{ k: x.key, chieu, ky: THANG_NAY, tk: key }, x.amount]));
    }
    for (const [k, chieu] of [['customer', 'in'], ['supplier', 'out'], ['wages', 'out']]) viec.push([{ k, chieu, ky: 'nam-2026' }, n[`${chieu}_groups`].find((x) => x.key === k).amount]);
    await Promise.all(HAI_MAY.map(async (rong) => {
        const M = await mo(K, { rong });
        for (const [a, tong] of viec) await kiemKhoan(M, a, `${rong}px, ${a.chieu === 'in' ? 'vào' : 'ra'} ${a.k}${a.tk ? ` của ${a.tk}` : ''}, ${a.ky}`, tong);
        K.bang(`${rong}px: trang một khoản: tiêu đề, menu vẫn sáng ở Dòng tiền`, { ...(await doc(M, 'dau')), duong: '' }, { tieuDe: 'Chi tiết khoản', sang: '/dong-tien', duong: '' });
        // Kỳ không có khoản đó; khoản dài hơn 200 người
        await sang(M, `${DT}/khoan?k=capital&chieu=in&ky=2026-09`);
        K.bang(`${rong}px: kỳ không có khoản này`, (await doc(M, 'khoan')).trong, ['Kỳ này không có khoản này', '']);
        await dong2(M, `${rong}px, các khoản`);
        const nhieu = (t) => ({ ...t, rows: t.rows.map((r) => ({ ...r, more: r.staff ? 0 : 1234 })), more: { count: 1500, amount: 98_765_432 } });
        const L = await mo(K, { rong, duong: `${DT}/khoan?k=customer&chieu=in&ky=${THANG_NAY}`, truoc: suaApi(KHOAN, nhieu) });
        await L.page.evaluate(() => window.__tc.moHet('#kt-bang'));
        K.bang(`${rong}px: còn dòng, còn lần không liệt kê thì nói ra`, await doc(L, 'khoan'), choKhoan(nhieu(await hoi(KHOAN, { k: 'customer', chieu: 'in', ky: THANG_NAY })), true));
        await dong2(L, `${rong}px, khoản quá dài`);
    }));
};

// ─── so, sotk: sổ của một tài khoản ──────────────────────────────────────────
const thamSoSo = (a) => ({ tk: a.tk, ky: a.ky, ...(a.xep ? { xep: a.xep } : {}), ...(a.loc ? { chieu: a.loc } : {}) });
async function kiemSo(M, goc, a, ten, { het = false, mang } = {}) {
    const { K, hep } = M, d = await hoi(goc === DT ? SO_TIEN : SO_TK, thamSoSo(a)), kieu = { hep, goc, moMang: mang };
    M.quen();
    await sang(M, `${lienSo(goc, a.tk, a.ky)}${a.xep ? `&xep=${a.xep}` : ''}${a.loc ? `&loc=${a.loc}` : ''}`);
    K.bang(`${ten}: lúc mở`, await doc(M, 'so'), choSo(d, a.tk, kieu));
    K.bang(`${ten}: thanh kỳ`, await doc(M, 'thanh'), choThanh(d, doan(d.period)));
    K.bang(`${ten}: hỏi máy chủ một lần, đúng tham số`, M.goi, [[goc === DT ? SO_TIEN : SO_TK, thamSoSo(a)]]);
    K.kiem(`${ten}: sổ tự khớp`, !canSo(d), canSo(d));
    if (!het) return d;
    await M.page.evaluate(() => { window.__tc.moHet('#so-tom'); for (let b; (b = document.querySelector('[data-them]'));) b.click(); window.__tc.moHet('#so-ds'); });
    K.bang(`${ten}: hiện hết, mở hết`, await doc(M, 'so'), choSo(d, a.tk, { ...kieu, het: d.rows.length || 60, moTom: true, moDong: d.rows.map((r, i) => (r.staff ? -1 : i)) }));
    return d;
}
NHOM.so = async (K) => {
    const d = await hoi(TONG, { so: 'prev' }), khoa = d.accounts.map((a) => a.key);
    await Promise.all(HAI_MAY.map(async (rong) => {
        const M = await mo(K, { rong });
        for (const tk of khoa) {
            const s = await kiemSo(M, DT, { tk, ky: THANG_NAY }, `${rong}px, sổ ${tk}`, { het: true }), a = d.accounts.find((x) => x.key === tk);
            K.bang(`${rong}px, sổ ${tk}: khớp với dòng của nó ở Dòng tiền`, [s.opening, s.in, s.out, s.transfer_in - s.transfer_out, s.closing], [a.opening, a.in, a.out, a.transfer, a.closing]);
        }
        for (const a of [{ tk: '1121', ky: THANG_NAY, xep: 'big' }, { tk: '1121', ky: THANG_NAY, loc: 'in' }, { tk: '1121', ky: THANG_NAY, loc: 'out', xep: 'big' }, { tk: '1111', ky: '2026-q3' },
            { tk: '1124', ky: '2026-09' }, { tk: '1124', ky: '2026-09', loc: 'in' }, { tk: '1121', ky: '2026-10-10_2026-10-10' }, { tk: '1122', ky: 'nam-2025', loc: 'out' }]) {
            await kiemSo(M, DT, a, `${rong}px, sổ ${Object.values(a).join(' ')}`, { het: !a.ky.startsWith('nam') });
        }
        K.bang(`${rong}px, trang sổ: tiêu đề, menu vẫn sáng ở Dòng tiền`, { ...(await doc(M, 'dau')), duong: '' }, { tieuDe: 'Sổ tài khoản', sang: '/dong-tien', duong: '' });
        await dong2(M, `${rong}px, sổ tài khoản tiền`);
        // Bấm từng nút trên trang sổ: xếp, lọc, hiện thêm 60 dòng một lần
        const B = await mo(K, { rong, duong: lienSo(DT, '1122', THANG_NAY) }), hien = () => B.page.$$eval('#so-ds tr[data-i]', (e) => e.length);
        const cho = async (ten, a, them = {}) => { const s = await hoi(SO_TIEN, thamSoSo({ tk: '1122', ky: THANG_NAY, ...a })); K.bang(`${rong}px, ${ten}`, await doc(B, 'so'), choSo(s, '1122', { hep: B.hep, ...them })); return s; };
        const s = await cho('sổ 1122 dài hơn 60 dòng', {});
        K.kiem(`${rong}px: sổ 1122 đủ dài để thử nút Xem thêm`, s.rows.length > 60 && await hien() === 60, s.rows.length);
        await trongMan(B, () => B.page.click('[data-them]'));
        await cho('bấm Xem thêm', {}, { het: 120 });
        await trongMan(B, () => B.page.selectOption('#so-xep', 'big'));
        await cho('chọn Số lớn trước: xếp lại, lại hiện 60 dòng', { xep: 'big' });
        await trongMan(B, () => B.page.click('#so-bang [data-tab-key="in"]'));
        await cho('chọn Tiền vào', { xep: 'big', loc: 'in' });
        K.kiem(`${rong}px: lựa chọn nằm trên đường dẫn`, await duongNay(B) === `${lienSo(DT, '1122', THANG_NAY)}&xep=big&loc=in`, await duongNay(B));
        await trongMan(B, () => B.page.selectOption('#so-xep', ''));
        await trongMan(B, () => B.page.click('#so-bang [data-tab-key=""]'));
        await cho('trở về như lúc đầu', {});
        K.kiem(`${rong}px: đường dẫn trở về như lúc đầu`, await duongNay(B) === lienSo(DT, '1122', THANG_NAY), await duongNay(B));
        await dong2(B, `${rong}px, nút trên trang sổ`);
        // Máy chủ chỉ gửi 1.000 dòng: hiện tới dòng cuối mới nói là còn
        const cat = (t) => ({ ...t, rows: t.rows.slice(0, 70), cut: true }), C = await mo(K, { rong, duong: lienSo(DT, '1122', THANG_NAY), truoc: suaApi(SO_TIEN, cat) });
        K.bang(`${rong}px, sổ bị cắt: chưa tới cuối thì chưa nói`, (await doc(C, 'so')).cat, []);
        await C.page.click('[data-them]');
        K.bang(`${rong}px, sổ bị cắt: tới cuối thì nói rõ`, await doc(C, 'so'), choSo(cat(s), '1122', { hep: C.hep, het: 120 }));
        await dong2(C, `${rong}px, sổ bị cắt`);
    }));
};
NHOM.sotk = async (K) => {
    const nay = (await hoi(BAO_CAO, { so: 'prev' })).accounts, truoc = (await hoi(BAO_CAO, { ky: '2026-09', so: 'prev' })).accounts, HAY = ['1121', '131', '331', '334', '141', '511', '5211', '5213', '632', '6412', '4212', '33311'];
    await cungLuc(3, HAI_MAY.flatMap((rong) => [[THANG_NAY, nay], ['2026-09', truoc]].map(([ky, ds]) => async () => {
        const M = await mo(K, { rong, duong: duongKy(TC, ky, 'prev', 'xem=tai-khoan') });
        for (const r of ds.filter((x) => (rong > 900) === (ky === THANG_NAY) || HAY.includes(x.key))) {
            const d = await kiemSo(M, TC, { tk: r.key, ky }, `${rong}px, sổ ${r.key} ${ky}`, { het: true }), tienMat = d.account.kind === 'cash';
            K.bang(`${rong}px, sổ ${r.key} ${ky}: khớp với thẻ Chi tiết tài khoản`, [d.opening, tienMat ? d.in + d.transfer_in : d.inc, tienMat ? d.out + d.transfer_out : d.dec, d.closing],
                [r.opening, r.inc, r.dec, r.closing]);
        }
        K.bang(`${rong}px, ${ky}: tiêu đề, menu vẫn sáng ở Báo cáo tài chính`, { ...(await doc(M, 'dau')), duong: '' }, { tieuDe: 'Sổ tài khoản', sang: '/bao-cao-tai-chinh', duong: '' });
        for (const a of ky === THANG_NAY ? [{ tk: '131', ky, xep: 'big' }, { tk: '6411', ky: '2026-q3', xep: 'big' }, { tk: '331', ky: '2026-q3' }] : []) await kiemSo(M, TC, a, `${rong}px, sổ ${Object.values(a).join(' ')}`);
        await dong2(M, `${rong}px, ${ky}, sổ các tài khoản`);
    })));
};

// ─── taichinh: ba thẻ của #/bao-cao-tai-chinh ────────────────────────────────
const KY_TC = [['', 'prev'], ['2026-09', 'prev'], ['2026-02', 'prev'], ['2026-q3', 'prev'], ['nam-2025', 'prev'], ['nam-2026', 'year'], ['2025-06', 'prev'], [THANG_NAY, 'year']];
const THE_TC = [['can-doi', 'canDoi', choCanDoi], ['ket-qua', 'ketQua', choKetQua], ['tai-khoan', 'taiKhoan', choTaiKhoan]];
const doiThe = (M, k) => trongMan(M, () => M.page.click(`#tc-the [data-tab-key="${k}"]`));
async function kiemTaiChinh(M, ky, so1, ten) {
    const { K, page, hep } = M, d = await hoi(BAO_CAO, { ...(ky ? { ky } : {}), so: so1 }), dau = d.meta.first_day;
    for (const [the, ham, cho] of THE_TC) {
        await doiThe(M, the);
        const ten1 = `${ten}, thẻ ${the}`;
        K.bang(`${ten1}: thanh kỳ`, await doc(M, 'thanh'), choThanh(d, phuTaiChinh[the](d)));
        K.kiem(`${ten1}: đường dẫn`, await duongNay(M) === duongKy(TC, ky, so1, `xem=${the}`), await duongNay(M));
        if (!d.accounts.length && (!dau || d.period.to < dau)) {
            K.bang(`${ten1}: nói rõ kỳ này sổ chưa có số`, await page.evaluate(() => window.__tc.trong(document.getElementById('tc-than'))),
                ['Kỳ này sổ chưa có số', dau ? `Sổ của công ty bắt đầu từ tháng ${Number(dau.slice(5, 7))}/${nam(dau)}.` : 'Kế toán chưa ghi chứng từ nào.']);
            continue;
        }
        K.bang(`${ten1}: lúc mở`, await doc(M, ham), cho(d, hep));
        if (the === 'tai-khoan') continue;
        await page.evaluate(() => window.__tc.moHet('#tc-than'));
        K.bang(`${ten1}: mở hết các dòng`, await doc(M, ham), cho(d, hep, true));
        if (the !== 'ket-qua' || thangCoSo(d).length < 2) continue;
        await page.evaluate(() => { document.querySelector('#tc-bd details').open = true; });
        K.bang(`${ten1}: bảng số từng tháng`, await doc(M, 'thang'), choThang(d));
    }
    K.kiem(`${ten}: ba báo cáo tự khớp, khớp nhau`, !canTaiChinh(d), canTaiChinh(d));
    return d;
}
NHOM.taichinh = async (K) => {
    const ky = KIEU ? [['', 'prev'], ['nam-2026', 'year'], ['2025-06', 'prev']] : KY_TC;
    await cungLuc(2, MAY.map(([vai, rong]) => async () => {
        const M = await mo(K, { vai, rong, duong: TC }), may = tenMay(vai, rong);
        for (const [k, so1] of ky) {
            const ten = `${may}, ${k || 'chưa chọn kỳ'}${so1 === 'year' ? ' so năm trước' : ''}`;
            if (k) { M.quen(); await sang(M, duongKy(TC, k, so1)); }
            const d = await kiemTaiChinh(M, k, so1, ten);
            K.bang(`${ten}: xem cả ba thẻ chỉ hỏi máy chủ một lần, đúng tham số`, M.goi, [[BAO_CAO, { ...(k ? { ky: k } : {}), so: so1 }]]);
            // Tiền đang chuyển (113) và tài khoản tiền chưa đặt loại nằm trong dòng Tiền của bảng cân đối; Dòng tiền thì nói riêng chúng ra
            const tk = d.balance.sides[0].lines.find((x) => x.key === 'cash')?.accounts || [], dt = await hoi(TONG, { ...(k ? { ky: k } : {}), so: so1 });
            const t = dt.totals.closing + cong(dt.untyped, (x) => x.closing);
            const tienMat = cong(tk.filter((x) => !x.no.startsWith('113')), (x) => x.amount), dangChuyen = cong(tk.filter((x) => x.no.startsWith('113')), (x) => x.amount);
            K.kiem(`${ten}: dòng Tiền ở bảng cân đối, trừ tiền đang chuyển, bằng số còn lại ở Dòng tiền cộng tài khoản chưa đặt loại`, Math.abs(tienMat - t) < 1
                && (KIEU || dangChuyen === (d.period.to >= '2026-10-26' ? 250e6 : 0)), `${tienMat} ≠ ${t}, đang chuyển ${dangChuyen}`);
        }
        K.bang(`${may}: tiêu đề, mục menu đang sáng`, { ...(await doc(M, 'dau')), duong: '' }, { tieuDe: 'Tài chính', sang: '/bao-cao-tai-chinh', duong: '' });
        await dong2(M, may);
    }));
};

// ─── chuan: tình huống biết trước đáp số (ghi thẳng trong seed_ui_tc.py) ─────
const trieu = (v) => Math.round(v * 1e6);
/** Dòng có chữ đầu là ten trong một danh sách hay một bảng. */
const dongTen = (ds, ten) => (ds || []).find((r) => r[0] === ten || r[0].startsWith(`${ten} |`) || r[0].startsWith(`${ten} [`)) || null;
NHOM.chuan = async (K) => {
    const M = await mo(K, { duong: `${DT}?ky=${THANG_NAY}` });
    const d = await doc(M, 'dongTien');
    for (const [chieu, ds] of [['vao', [['Chủ sở hữu góp vốn', 1500], ['Lãi tiền gửi, thu tài chính', 2.7], ['Thu khác', 2.4], ['Nhân viên hoàn lại', 1.6]]],
        ['ra', [['Gửi có kỳ hạn, đầu tư', 1000], ['Lương, thưởng', 530], ['Trả nợ vay', 100], ['Bảo hiểm, công đoàn', 75], ['Lãi vay, phí ngân hàng', 21.5],
            ['Tạm ứng, hoàn chi cho nhân viên', 15.5], ['Chi khác', 3.2]]]]) {
        for (const [ten, v] of ds) K.kiem(`tháng 10, tiền ${chieu === 'vao' ? 'vào' : 'ra'}: ${ten} ${so(trieu(v))} đ`, dongTen(d[chieu].dong, ten)?.[1].startsWith(`${tien(trieu(v))}|`), J(dongTen(d[chieu].dong, ten)));
    }
    K.kiem('250 triệu đã rời ngân hàng, chưa tới nơi: nói riêng, không tính là tiền ra', d.ghi[0]?.endsWith('Còn 250 tr{250.000.000 ₫} đã chuyển đi nhưng chưa ghi ở nơi nhận.'), d.ghi[0]);
    K.kiem('hai số tài khoản của cùng một ngân hàng: phân biệt được, chỉ thấy bốn số cuối', !!dongTen(d.tk.bang.dong, 'Ngân hàng Thử A •••6554') && !!dongTen(d.tk.bang.dong, 'Ngân hàng Thử A •••0112'));
    K.kiem('quỹ showroom nộp quá số đang có: số còn lại âm, tô đỏ', dongTen(d.tk.bang.dong, 'Tiền mặt showroom Phố Thử')?.[5].startsWith('!-'), J(dongTen(d.tk.bang.dong, 'Tiền mặt showroom Phố Thử')));
    K.kiem('quỹ kho cũ chưa từng có số: không hiện, chỉ đếm', !dongTen(d.tk.bang.dong, 'Tiền mặt kho cũ') && d.tk.ghi[0] === '1 tài khoản không có số nào trong kỳ, không hiện ở đây.', J(d.tk.ghi));
    // Trang sổ biết trước trọn vẹn: 1124 chỉ có hai bút toán trong tháng 10
    await sang(M, lienSo(DT, '1124', THANG_NAY));
    const s = await doc(M, 'so');
    K.bang('sổ 1124 tháng 10: phần tóm tắt', s.tom.dong, [['Đầu ngày 1/10/2026', '300.000.000'], ['Tiền vào', '+ 1.500.000.000', '▾đóng'], ['Tiền ra', '− 1.000.000.000', '▾đóng'], ['Hết ngày 27/10/2026 [cộng]', '800.000.000']]);
    K.bang('sổ 1124 tháng 10: hai dòng, đối ứng, số dư', s.bang.dong.map((r) => [r[0], r[1].split(' | ')[0], ...r.slice(2, 6)]),
        [['6/10/2026', 'Tiền gửi có kỳ hạn', '1281', '', '1.000.000.000', '800.000.000'], ['2/10/2026', 'Vốn đầu tư của chủ sở hữu', '411', '1.500.000.000', '', '1.800.000.000']]);
    // Một ngày 64 phiếu thu, cộng 380 triệu
    await sang(M, lienSo(DT, '1122', '2026-10-15_2026-10-15'));
    const n = await doc(M, 'so');
    K.bang('ngày 15/10: 64 phiếu thu, cộng 380 triệu', [dongTen(n.tom.dong, 'Tiền vào')[1], n.bang.dong.length, n.them, n.bang.dong[0][1].split(' | ')[0], n.bang.dong[0][3]],
        ['+ 380.000.000', 60, 'Xem thêm 4 dòng, còn 4', 'Đại lý thử 24', '9.875.000']);
    // Phiếu thu của mười khách; hoá đơn khách trả ngay vào hai ngân hàng
    await sang(M, lienSo(DT, '1121', '2026-10-16_2026-10-16'));
    await M.page.evaluate(() => window.__tc.moHet('#so-ds'));
    const m = (await doc(M, 'so')).bang.dong;
    K.kiem('phiếu thu chung của mười khách: "10 khách hàng", mở ra thấy ai trả bao nhiêu', m.length === 2 && m[0][1].startsWith('10 khách hàng | Bút toán JV-') && m[0][3] === '27.500.000'
        && m[1][0].includes('Đại lý thử 30 2.900.000') && m[1][0].includes('và 3 dòng khác'), J(m));
    for (const [tk, v] of [['1121', '50.000.000'], ['1122', '30.000.000']]) {
        await sang(M, lienSo(DT, tk, '2026-10-13_2026-10-13'));
        const r = dongTen((await doc(M, 'so')).bang.dong.map((x) => x.slice(1)), 'Siêu thị thử');
        K.kiem(`hoá đơn trả ngay vào hai ngân hàng, sổ ${tk}: đúng phần của nó, đúng tên khách`, r?.[0].startsWith('Siêu thị thử | Hoá đơn bán hàng HD-') && r[2] === v, J(r));
    }
    await sang(M, `${DT}/khoan?k=customer&chieu=in&ky=2026-10-13_2026-10-13`);
    await M.page.evaluate(() => window.__tc.moHet('#kt-bang'));
    const kt = (await doc(M, 'khoan')).bang.dong, i = kt.findIndex((r) => r[0].startsWith('Siêu thị thử |'));
    K.kiem('hoá đơn trả ngay vào hai ngân hàng: một lần 80 triệu của một khách', kt[i]?.[1] === '80 tr{80.000.000 ₫}' && kt[i][0] === 'Siêu thị thử | 1 lần'
        && /^13\/10\/2026 \| Hoá đơn bán hàng HD-\d+ vào Ngân hàng Thử A •••6554, Ngân hàng Thử A •••0112 80\.000\.000$/.test(kt[i + 1][0]), J(kt.slice(i, i + 2)));
    // Phiếu có nhân viên: một dòng cho cả ngày, không tên, không số phiếu, không mở ra được
    await sang(M, lienSo(DT, '1111', '2026-10-05_2026-10-05'));
    K.bang('tạm ứng cho hai nhân viên: một dòng cho cả ngày', dongTen((await doc(M, 'so')).bang.dong.map((x) => x.slice(1)), NHAN_VIEN),
        [`${NHAN_VIEN} | cộng cả ngày, không hiện từng phiếu`, '', '', '15.500.000', (await hoi(SO_TIEN, { tk: '1111', ky: '2026-10-05_2026-10-05' })).rows.find((r) => r.staff).balance].map((x) =>
            (typeof x === 'number' ? so(x) : x)));
    // Hàng trả lại, chuyển nợ giữa hai khách, chứng từ đã huỷ
    await sang(M, lienSo(TC, '131', '2026-10'));
    const g = (await hoi(SO_TK, { tk: '131', ky: '2026-10' })).rows.findIndex((r) => r.voucher === 'HD-TRA-00001');
    await M.page.evaluate(() => { for (let b; (b = document.querySelector('[data-them]'));) b.click(); });
    K.bang('khách trả lại hàng: ghi giảm nợ của đúng khách, gọi đúng tên chứng từ', (await doc(M, 'so')).bang.dong[g].slice(0, 5), ['14/10/2026', 'Đại lý thử 12 | Hoá đơn trả hàng HD-TRA-00001', '5213, 33311', '', '19.980.000']);
    await sang(M, lienSo(TC, '131', '2026-10-17_2026-10-17'));
    await M.page.click('#so-ds tr[data-i="0"]');
    const q = (await doc(M, 'so')).bang.dong;
    K.kiem('chuyển nợ giữa hai khách: nói rõ ai tăng, ai giảm', q[0][1].startsWith('2 khách hàng | Bút toán JV-') && q[0][3] === '40.000.000' && q[0][4] === '40.000.000'
        && q[1][0].includes('131 Phải thu của khách hàng, Đại lý thử 03 +40.000.000 131 Phải thu của khách hàng, Đại lý thử 04 -40.000.000'), J(q.slice(0, 2)));
    await sang(M, lienSo(DT, '1121', '2025-12-21_2025-12-21'));
    K.kiem('phiếu thu 999 triệu đã huỷ: không có trong sổ', (await doc(M, 'so')).trong?.[0] === 'Kỳ này không có chứng từ nào', J(await doc(M, 'so')));
    await sang(M, `${DT}?ky=2025-12`);
    K.kiem('tháng 12/2025: chia lợi nhuận 800 triệu', dongTen((await doc(M, 'dongTien')).ra.dong, 'Chia lợi nhuận, trả vốn')?.[1].startsWith('800 tr{800.000.000 ₫}|'));
    // Bảng cân đối ngày 27/10/2026
    await sang(M, `${TC}?xem=can-doi&ky=${THANG_NAY}`);
    await M.page.evaluate(() => window.__tc.moHet('#tc-than'));
    const cd = await doc(M, 'canDoi'), het = cd.ben.flatMap((b) => b.bang.dong);
    for (const [ten, v] of [['Tài sản cố định', 8840], ['Tài sản cố định hữu hình', 14640], ['Hao mòn tài sản cố định', -5800], ['Tiền gửi có kỳ hạn, đầu tư ngắn hạn', 3000], ['Chi phí trả trước', 240],
        ['Tiền đang chuyển', 250], ['Vốn góp của chủ sở hữu', 13500], ['Vay', 4500]]) {
        K.kiem(`cân đối 27/10: ${ten} ${so(v)} triệu`, dongTen(het, ten)?.[1] === `${so(v)}{${dong(trieu(v))}}`, J(dongTen(het, ten)));
    }
    K.kiem('sổ đủ hai bên: không báo lệch', !cd.bao.length, J(cd.bao));
    const cong2 = (s) => Number(/\{(-?[\d.]+) ₫\}/.exec(s)[1].replace(/\./g, '')), tong = ['tài sản', 'nợ phải trả', 'vốn chủ sở hữu'].map((x) => cong2(dongTen(het, `Cộng ${x}`)[1]));
    K.kiem('cân đối 27/10: đọc trên màn, tài sản đúng bằng nợ phải trả cộng vốn chủ sở hữu', tong[0] === tong[1] + tong[2] && tong[0] > 0, J(tong));
    // Kết quả kinh doanh: tháng đang chạy còn thiếu lương, khấu hao; tháng 9 đã kết chuyển qua 911 vẫn đủ lãi; tháng 2 lỗ
    await doiThe(M, 'ket-qua');
    const kq = await doc(M, 'ketQua');
    K.kiem('tháng 10 chưa hết: nói đích danh chi phí chưa thấy', kq.bao[0]?.includes('đến nay chưa thấy Chi phí nhân viên quản lý, Khấu hao, phân bổ chi phí trả trước (tháng trước đó 220 tr).'), J(kq.bao));
    K.kiem('chứng từ ghi ngày sau hôm nay: đếm, không tính vào', (await doc(M, 'cach')).cau.includes('Có 2 chứng từ ghi ngày sau hôm nay, chưa tính vào đâu cả.'));
    await sang(M, `${TC}?xem=ket-qua&ky=2026-09`);
    const t9 = await doc(M, 'ketQua');
    K.kiem('tháng 9 đã khoá sổ: vẫn có lãi, thuế 160 triệu tách riêng', /^Lãi trước thuế, 1\/9 – 30\/9\/2026$/.test(t9.dau[0]) && t9.dau[3]?.startsWith('Trừ thuế thu nhập doanh nghiệp 160 tr{160.000.000 ₫}, còn lãi ')
        && dongTen(t9.bang.bang.dong, '− Thuế thu nhập doanh nghiệp')?.[1] === '160{160.000.000 ₫}', J(t9.dau));
    K.bang('tháng 9: mười một tài khoản doanh thu, chi phí được kết chuyển sang 911, bỏ ra hết', t9.bang.ghi, ['Đã bỏ ra 11 bút toán kết chuyển cuối kỳ: đó là việc khoá sổ, không phải doanh thu hay chi phí.']);
    await sang(M, `${TC}?xem=ket-qua&ky=2026-02`);
    const t2 = await doc(M, 'ketQua');
    K.kiem('tháng 2/2026 lỗ: đầu trang ghi Lỗ, đổi màu; cột tháng 2 của biểu đồ màu đỏ, hướng xuống', t2.dau[0].startsWith('Lỗ trước thuế') && t2.lo && t2.bd.mau[0].at(-1) === '#ef4444' && t2.bd.so[0].at(-1) < 0, J(t2.dau));
    // Số âm chưa tới nửa triệu trong bảng tính bằng triệu
    const nho = (t) => ({ ...t, income: { ...t.income, lines: t.income.lines.map((x) => ({ ...x, ...{ selling: { amount: x.prev - 3e5 }, other_income: { amount: -3e5, prev: 0 } }[x.key] })) } });
    const N = await mo(K, { duong: `${TC}?xem=ket-qua&ky=${THANG_NAY}`, truoc: suaApi(BAO_CAO, nho) }), hang = (await doc(N, 'ketQua')).bang.bang.dong;
    K.bang('số âm làm tròn thành 0 thì ghi 0, không ghi -0', [dongTen(hang, '− Chi phí bán hàng')?.[4], dongTen(hang, '+ Thu nhập khác')?.slice(1, 5)], ['0', ['0{-300.000 ₫}', '0%', '0', '0']]);
    await dong2(N, 'số âm rất nhỏ');
    await sang(M, `${TC}?xem=tai-khoan&ky=${THANG_NAY}`);
    K.bang('chi tiết tài khoản: vốn đầu tư của chủ sở hữu', dongTen((await doc(M, 'taiKhoan')).nhom.find((x) => x.ten === 'Vốn chủ sở hữu').bang.dong, 'Vốn đầu tư của chủ sở hữu'),
        ['Vốn đầu tư của chủ sở hữu | 411', '12 tỷ{12.000.000.000 ₫}', '1,5 tỷ{1.500.000.000 ₫}', '0', '13,5 tỷ{13.500.000.000 ₫}', `›${lienSo(TC, '411', THANG_NAY)}`]);
    await dong2(M, 'tình huống biết trước đáp số');
};

// ─── ky: thanh kỳ, hộp chọn kỳ ───────────────────────────────────────────────
const bamKy = (M, n) => trongMan(M, () => M.page.click(`[data-ky-buoc="${n}"]`));
const moHop = async (M) => { await M.page.click('[data-ky-mo]'); await M.page.waitForSelector('.bc-tc-hop'); };
const chonHop = async (M, chon) => { await moHop(M); await trongMan(M, () => M.page.click(`.bc-tc-hop ${chon}`)); };
/** Lưới tháng, quý của một năm. khoa: các ô khoá; chon: ô đang xem. */
const choLuoi = (khoa, chon) => [...Array.from({ length: 12 }, (_, i) => `Tháng ${i + 1}`), ...[1, 2, 3, 4].map((q) => `Quý ${q}`)].map((x) => `${x}${khoa.includes(x) ? ' khoá' : ''}${x === chon ? '*' : ''}`);
const KHOA_26 = ['Tháng 11', 'Tháng 12'], KHOA_25 = ['Tháng 1', 'Tháng 2', 'Tháng 3', 'Tháng 4', 'Tháng 5', 'Quý 1'];
NHOM.ky = async (K) => {
    await Promise.all(HAI_MAY.map(async (rong) => {
        const M = await mo(K, { rong }), { page } = M, ten = `${rong}px`, dai = () => page.evaluate(() => history.length), n0 = await dai();
        const o = async () => [await duongNay(M), (await doc(M, 'thanh')).ky, await doc(M, 'conTro')];
        // Lùi, tới bằng bàn phím: con trỏ đứng yên ở nút, tới kỳ mới nhất thì nút khoá, con trỏ sang chữ ở giữa
        await page.focus('[data-ky-buoc="-1"]');
        await trongMan(M, () => page.keyboard.press('Enter'));
        await trongMan(M, () => page.keyboard.press('Enter'));
        K.bang(`${ten}: lùi hai tháng bằng bàn phím`, await o(), [`${DT}?ky=2026-08`, 'Tháng 8/2026', 'kỳ -1']);
        await page.focus('[data-ky-buoc="1"]');
        await trongMan(M, () => page.keyboard.press('Enter'));
        await trongMan(M, () => page.keyboard.press('Enter'));
        K.bang(`${ten}: tới tháng này thì nút tới khoá, con trỏ không rơi mất`, await o(), [`${DT}?ky=2026-10`, 'Tháng 10/2026', 'kỳ']);
        K.bang(`${ten}: … số trên màn đúng kỳ`, await doc(M, 'dongTien'), choDongTien(await hoi(TONG, { ky: THANG_NAY, so: 'prev' }), M.hep));
        // Hộp chọn kỳ: mọi nút
        await moHop(M);
        const hop = { ten: 'Chọn kỳ xem', nhanh: ['Tháng này*', 'Tháng trước', 'Quý này', 'Năm tài chính này', '12 tháng qua'], nam: 'Năm 2026', doiNam: [true, false],
            luoi: choLuoi(KHOA_26, 'Tháng 10'), ngay: ['2026-10-01', '2026-10-27'], sai: null, so: ['Kỳ ngay trước*', 'Cùng kỳ năm trước'] };
        K.bang(`${ten}: hộp chọn kỳ lúc mở`, await doc(M, 'hop'), hop);
        K.bang(`${ten}: mở hộp thì con trỏ vào hộp`, await doc(M, 'conTro'), 'hộp');
        await page.click('[data-nam="-1"]');
        K.bang(`${ten}: lùi về 2025: trước khi có sổ thì khoá; hết năm để lùi thì con trỏ sang nút kia`, [await doc(M, 'hop'), await doc(M, 'conTro')],
            [{ ...hop, nam: 'Năm 2025', doiNam: [false, true], luoi: choLuoi(KHOA_25) }, 'năm 1']);
        await page.click('[data-nam="1"]');
        K.bang(`${ten}: tới lại 2026`, [(await doc(M, 'hop')).luoi, await doc(M, 'conTro')], [hop.luoi, 'năm -1']);
        for (const [cach, dong1] of [['phím Esc', () => page.keyboard.press('Escape')], ['nút ×', () => page.click('.bc-modal-close')], ['bấm ra ngoài', () => page.mouse.click(5, 5)]]) {
            if (!await doc(M, 'hop')) await moHop(M);
            M.quen();
            await dong1();
            K.bang(`${ten}: đóng hộp bằng ${cach}: không đổi gì, con trỏ về chữ ở giữa`, [await doc(M, 'hop'), await duongNay(M), M.goi, await doc(M, 'conTro')], [null, `${DT}?ky=2026-10`, [], 'kỳ']);
        }
        // Từng nút bấm nhanh, một tháng, một quý
        for (const [chon, k] of [['.bc-tc-chip[data-ky]:nth-child(2)', '2026-09'], ['.bc-tc-chip[data-ky]:nth-child(3)', '2026-q4'], ['.bc-tc-chip[data-ky]:nth-child(4)', 'nam-2026'],
            ['.bc-tc-chip[data-ky]:nth-child(5)', '2025-11-01_2026-10-27'], ['.bc-tc-o[data-ky="2026-q3"]', '2026-q3'], ['.bc-tc-o[data-ky="2026-02"]', '2026-02'], ['.bc-tc-chip[data-ky]:nth-child(1)', '2026-10']]) {
            M.quen();
            await chonHop(M, chon);
            K.bang(`${ten}: chọn ${k} trong hộp: hộp đóng, hỏi máy chủ một lần, con trỏ về thanh kỳ`, [await duongNay(M), await doc(M, 'hop'), M.goi, await doc(M, 'conTro')],
                [`${DT}?ky=${k}`, null, [[TONG, { ky: k, so: 'prev' }]], 'kỳ']);
            K.bang(`${ten}: … thanh kỳ`, await doc(M, 'thanh'), await hoi(TONG, { ky: k, so: 'prev' }).then((d) => choThanh(d, phuDongTien(d))));
        }
        // Từ ngày đến ngày: nhập sai thì nói rõ sai gì, con trỏ vào ô sai
        await moHop(M);
        for (const [tu, den, cau, noi] of [['2026-10-20', '2026-10-05', 'Từ ngày phải trước đến ngày.', 'tu'], ['', '2026-10-05', 'Ngày chưa đủ hoặc không có thật.', 'tu'],
            ['2026-10-01', '', 'Ngày chưa đủ hoặc không có thật.', 'den'], ['2026-10-28', '2026-10-30', 'Từ ngày chưa tới.', 'tu']]) {
            await page.fill('.bc-tc-hop [name=tu]', tu);
            await page.fill('.bc-tc-hop [name=den]', den);
            await page.click('.bc-tc-hop form button');
            K.bang(`${ten}: từ ngày "${tu}" đến ngày "${den}": báo sai, chưa đi đâu`, [(await doc(M, 'hop')).sai, await doc(M, 'conTro'), await duongNay(M)], [cau, noi, `${DT}?ky=2026-10`]);
        }
        await page.fill('.bc-tc-hop [name=tu]', '2026-10-20');
        await page.fill('.bc-tc-hop [name=den]', '2026-12-31');
        await trongMan(M, () => page.keyboard.press('Enter'));
        K.bang(`${ten}: đến ngày sau hôm nay thì lấy đến hôm nay; phím Enter trong ô ngày cũng xem`, await o(), [`${DT}?ky=2026-10-20_2026-10-27`, '20/10 – 27/10/2026', 'kỳ']);
        await moHop(M);
        K.bang(`${ten}: đang xem từ ngày đến ngày: ô ngày giữ đúng, không nút nào sáng`, [(await doc(M, 'hop')).ngay, (await doc(M, 'hop')).nhanh.concat((await doc(M, 'hop')).luoi).filter((x) => x.endsWith('*'))],
            [['2026-10-20', '2026-10-27'], []]);
        await page.keyboard.press('Escape');
        await bamKy(M, -1);
        K.bang(`${ten}: lùi đúng tám ngày`, (await o()).slice(0, 2), [`${DT}?ky=2026-10-12_2026-10-19`, '12/10 – 19/10/2026']);
        // So với cùng kỳ năm trước, giữ khi đổi kỳ
        await chonHop(M, '[data-so="year"]');
        await chonHop(M, '.bc-tc-o[data-ky="2026-09"]');
        K.bang(`${ten}: so cùng kỳ năm trước, đổi kỳ vẫn giữ`, [await duongNay(M), (await doc(M, 'thanh')).phu], [`${DT}?ky=2026-09&so=year`, '1/9 – 30/9/2026 so với 1/9 – 30/9/2025']);
        K.bang(`${ten}: … số trên màn`, await doc(M, 'dongTien'), choDongTien(await hoi(TONG, { ky: '2026-09', so: 'year' }), M.hep));
        // Bấm lùi liền ba lần: hiện kỳ cuối cùng
        await trongMan(M, () => page.evaluate(() => { for (let i = 0; i < 3; i++) document.querySelector('[data-ky-buoc="-1"]').click(); }));
        K.bang(`${ten}: bấm lùi liền ba lần`, await doc(M, 'dongTien'), choDongTien(await hoi(TONG, { ky: '2026-06', so: 'year' }), M.hep));
        K.kiem(`${ten}: đổi kỳ không thêm mục lịch sử: Quay lại là rời màn, không phải lùi từng kỳ`, await dai() === n0, `${await dai()} ≠ ${n0}`);
        await dong2(M, `${ten}, thanh kỳ Dòng tiền`);
        // Báo cáo tài chính: không có từ ngày đến ngày
        const T = await mo(K, { rong, duong: TC });
        await moHop(T);
        K.bang(`${ten}, Báo cáo tài chính: hộp chọn kỳ`, await doc(T, 'hop'), { ...hop, nhanh: hop.nhanh.slice(0, 4), ngay: null });
        await trongMan(T, () => T.page.click('.bc-tc-hop .bc-tc-o[data-ky="2026-q2"]'));
        await chonHop(T, '[data-so="year"]');
        await bamKy(T, 1);
        K.bang(`${ten}, Báo cáo tài chính: quý 2 rồi tới quý 3, so cùng kỳ`, await duongNay(T), `${TC}?xem=can-doi&ky=2026-q3&so=year`);
        K.bang(`${ten}, Báo cáo tài chính: … số trên màn`, await doc(T, 'canDoi'), choCanDoi(await hoi(BAO_CAO, { ky: '2026-q3', so: 'year' }), T.hep));
        // Bảng số từng tháng: bấm một tháng thì sang tháng đó, bảng vẫn mở
        await doiThe(T, 'ket-qua');
        await T.page.click('#tc-bd summary');
        await trongMan(T, () => T.page.click('#tc-bd [data-ky-thang="2026-05"]'));
        K.bang(`${ten}: bấm 5/2026 trong bảng từng tháng`, [await duongNay(T), await T.page.$eval('#tc-bd details', (e) => e.open)], [`${TC}?xem=ket-qua&ky=2026-05&so=year`, true]);
        K.bang(`${ten}: … số trên màn`, await doc(T, 'ketQua'), choKetQua(await hoi(BAO_CAO, { ky: '2026-05', so: 'year' }), T.hep));
        await dong2(T, `${ten}, thanh kỳ Báo cáo tài chính`);
        // Đổi kỳ trong trang sổ, trang một khoản: giữ tài khoản, cách xếp, lọc; dòng "‹ …" mang kỳ mới; dòng đang mở thì đóng lại
        const S = await mo(K, { rong, duong: `${lienSo(DT, '1121', THANG_NAY)}&xep=big&loc=in` });
        await S.page.click('#so-ds tr[data-i="0"]');
        await S.page.click('#so-tom button[aria-controls="so-in"]');
        await bamKy(S, -1);
        K.bang(`${ten}: đổi kỳ trong trang sổ`, await duongNay(S), `${lienSo(DT, '1121', '2026-09')}&xep=big&loc=in`);
        K.kiem(`${ten}: … phần Tiền vào còn mở`, await S.page.$eval('#so-in', (e) => !e.hidden) && await S.page.$eval('#so-out', (e) => e.hidden));
        await S.page.click('#so-tom button[aria-controls="so-in"]');
        K.bang(`${ten}: … số trên màn`, await doc(S, 'so'), choSo(await hoi(SO_TIEN, { tk: '1121', ky: '2026-09', xep: 'big', chieu: 'in' }), '1121', { hep: S.hep }));
        await sang(S, `${DT}/khoan?tk=1121&k=supplier&chieu=out&ky=2026-09`);
        await S.page.click('#kt-bang tr.bc-tc-bam');
        await bamKy(S, -1);
        K.bang(`${ten}: đổi kỳ trong trang một khoản`, [await duongNay(S), await doc(S, 'khoan')], [`${DT}/khoan?tk=1121&k=supplier&chieu=out&ky=2026-08`,
            choKhoan(await hoi(KHOAN, { tk: '1121', k: 'supplier', chieu: 'out', ky: '2026-08' }), false, '1121')]);
        await dong2(S, `${ten}, đổi kỳ ở trang trong`);
    }));
    // Kỳ viết sai trên đường dẫn: xem tháng này, không báo lỗi, không gửi kỳ sai lên máy chủ
    const X = await mo(K);
    for (const [goc, ham, a, them] of [[DT, TONG, { so: 'prev' }, []], [`${DT}/so?tk=1121`, SO_TIEN, { tk: '1121' }, []], [TC, BAO_CAO, { so: 'prev' }, ['2026-10-01_2026-10-15']]]) {
        for (const ky of ['2026-13', '2026-1', 'abc', '2027-01', '2026-11', 'nam-2027', '2026-q5', '2026-10-20_2026-10-05', '2026-02-30_2026-03-01', '2026-10-28_2026-10-30', '%', ...them]) {
            X.quen();
            await sang(X, `${goc}${goc.includes('?') ? '&' : '?'}ky=${ky}&so=abc`);
            K.bang(`${goc}, kỳ "${ky}": xem tháng này`, [(await doc(X, 'thanh')).ky, X.goi], ['Tháng 10/2026', [[ham, a]]]);
        }
    }
    await dong2(X, 'kỳ viết sai');
};

// ─── giu: chỗ đang xem ───────────────────────────────────────────────────────
const yNay = (M) => M.page.evaluate(() => Math.round(window.scrollY));
/** Cuộn cho phần tử vào giữa màn hình, trả chỗ cuộn; đợi trang cất chỗ đó. */
const cuonGiua = async (M, chon) => { await M.page.evaluate((c) => document.querySelector(c).scrollIntoView({ block: 'center' }), chon); await M.page.waitForTimeout(320); return yNay(M); };
const quayRa = (M) => lam(M, () => M.page.click('[data-ve]'));
/** Bấm một mục của menu: máy bàn ở cột trái, điện thoại trong "Thêm". */
const moMenu = async (M, route) => {
    if (await M.page.isVisible('#bc-sidebar')) return M.page.click(`#bc-sidebar a[data-route="${route}"]`);
    await M.page.click('#bc-nav-more');
    return M.page.click(`.bc-menu-tile[href="#${route}"]`);
};
NHOM.giu = async (K) => {
    const cungCho = (nhan, y, y0) => K.kiem(`${nhan}: đúng chỗ cuộn`, Math.abs(y - y0) <= 3, `${y} ≠ ${y0}`);
    await Promise.all(HAI_MAY.map(async (rong) => {
        const M = await mo(K, { rong, duong: `${DT}?ky=2026-09` }), { page } = M, ten = `${rong}px`;
        // Dòng tiền → sổ 1121 → một khoản của nó → "‹" → "‹"
        const y1 = await cuonGiua(M, '#dt-tk a[data-sau="tk-1121"]');
        await lam(M, () => page.click('#dt-tk a[data-sau="tk-1121"]'));
        K.bang(`${ten}: vào sổ 1121: cùng kỳ, từ đầu trang`, [await duongNay(M), await yNay(M)], [lienSo(DT, '1121', '2026-09'), 0]);
        await page.click('#so-tom button[aria-controls="so-out"]');
        await trongMan(M, () => page.selectOption('#so-xep', 'big'));
        const s = await hoi(SO_TIEN, { tk: '1121', ky: '2026-09', xep: 'big' }), y2 = await cuonGiua(M, '#so-tom a[data-sau="out-supplier"]');
        await lam(M, () => page.click('#so-tom a[data-sau="out-supplier"]'));
        await page.click('#kt-bang tr.bc-tc-bam >> nth=1');
        const kt = await doc(M, 'khoan');
        // Tải lại trang, Làm mới: vẫn mở đúng dòng đang mở
        await page.waitForTimeout(600);
        await lam(M, () => page.reload());
        K.bang(`${ten}: trang một khoản, tải lại trang: dòng đang mở vẫn mở`, await doc(M, 'khoan'), kt);
        M.quen();
        await lam(M, () => page.click('#bc-btn-refresh'));
        K.bang(`${ten}: trang một khoản, bấm Làm mới: đọc số mới, giữ nguyên màn`, [await doc(M, 'khoan'), M.goi], [kt, [[KHOAN, { k: 'supplier', chieu: 'out', ky: '2026-09', tk: '1121', refresh: '1' }]]]);
        await quayRa(M);
        const veSo = async (nhan) => {
            K.bang(`${nhan}: vẫn xếp Số lớn trước, phần Tiền ra còn mở`, [await duongNay(M), (await doc(M, 'so')).xep, await page.$eval('#so-out', (e) => !e.hidden), await page.$eval('#so-in', (e) => e.hidden)],
                [`${lienSo(DT, '1121', '2026-09')}&xep=big`, 'Số lớn trước', true, true]);
            K.bang(`${nhan}: danh sách`, (await doc(M, 'so')).bang, choBangSo(s, M.hep));
        };
        await veSo(`${ten}: "‹" từ một khoản về sổ`);
        cungCho(`${ten}: "‹" từ một khoản về sổ`, await yNay(M), y2);
        K.bang(`${ten}: … con trỏ ở khoản vừa bấm`, await doc(M, 'conTro'), 'sau out-supplier');
        await page.waitForTimeout(600);
        await lam(M, () => page.reload());
        await veSo(`${ten}: trang sổ, tải lại trang`);
        await quayRa(M);
        K.bang(`${ten}: "‹" từ sổ về Dòng tiền: đúng kỳ, con trỏ ở tài khoản vừa bấm`, [await duongNay(M), await doc(M, 'conTro')], [`${DT}?ky=2026-09`, 'sau tk-1121']);
        cungCho(`${ten}: "‹" từ sổ về Dòng tiền`, await yNay(M), y1);
        await lam(M, () => page.goForward());
        await veSo(`${ten}: nút Tiến của trình duyệt`);
        await lam(M, () => page.goBack());
        cungCho(`${ten}: nút Quay lại của trình duyệt`, await yNay(M), y1);
        // Vào một khoản từ màn ngoài; đổi kỳ ở trong rồi "‹": về đúng kỳ đang đọc lúc nãy
        const y3 = await cuonGiua(M, '#dt-vao a[data-sau="in-customer"]');
        await lam(M, () => page.click('#dt-vao a[data-sau="in-customer"]'));
        await bamKy(M, -1);
        await quayRa(M);
        K.bang(`${ten}: đổi kỳ ở trang trong rồi "‹": màn ngoài ở kỳ của nó`, [await duongNay(M), await doc(M, 'conTro')], [`${DT}?ky=2026-09`, 'sau in-customer']);
        cungCho(`${ten}: đổi kỳ ở trang trong rồi "‹"`, await yNay(M), y3);
        // Hiện thêm dòng rồi rời đi: quay lại vẫn đủ dòng, đúng chỗ
        const dai = (await hoi(SO_TIEN, { tk: '1122', ky: THANG_NAY })).rows.length;
        await sang(M, lienSo(DT, '1122', THANG_NAY));
        await page.click('[data-them]');
        const n4 = Math.min(dai, 120), y4 = await cuonGiua(M, `#so-ds tr[data-i="${n4 - 5}"]`);
        await lam(M, () => moMenu(M, '/dong-tien'));
        K.bang(`${ten}: bấm menu Dòng tiền khi đang ở trang sổ: màn ngoài, tháng này, từ đầu trang`, [await duongNay(M), await yNay(M), (await doc(M, 'thanh')).ky], [DT, 0, 'Tháng 10/2026']);
        await lam(M, () => page.goBack());
        K.bang(`${ten}: quay lại sổ dài (${dai} dòng): vẫn đủ các dòng đã hiện thêm`, await page.$$eval('#so-ds tr[data-i]', (e) => e.length), n4);
        cungCho(`${ten}: quay lại sổ dài`, await yNay(M), y4);
        await dong2(M, `${ten}, Dòng tiền`);

        // Mở từ liên kết người khác gửi: "‹" sang màn ngoài cùng kỳ
        for (const [duong, ve, chu] of [[lienSo(DT, '1121', '2026-09'), `${DT}?ky=2026-09`, '‹ Dòng tiền'], [`${DT}/khoan?tk=1121&k=supplier&chieu=out&ky=2026-08`, `${DT}/so?tk=1121&ky=2026-08`, '‹ Ngân hàng Thử A •••6554'],
            [`${DT}/khoan?k=customer&chieu=in&ky=2026-08`, `${DT}?ky=2026-08`, '‹ Dòng tiền'], [lienSo(TC, '131', '2026-q3'), `${TC}?xem=tai-khoan&ky=2026-q3`, '‹ Báo cáo tài chính']]) {
            const L = await mo(K, { rong, duong });
            K.bang(`${ten}: mở thẳng ${duong}: tên dòng quay ra`, (await L.page.textContent('[data-ve]')), chu);
            await quayRa(L);
            K.bang(`${ten}: mở thẳng ${duong} rồi "‹"`, [await duongNay(L), await yNay(L)], [ve, 0]);
            await lam(L, () => L.page.goBack());
            K.bang(`${ten}: … Quay lại thì về trang trong`, await duongNay(L), duong);
            await dong2(L, `${ten}, mở thẳng ${duong}`);
        }

        // Báo cáo tài chính: dòng đang mở, thẻ, chữ đang tìm, bảng từng tháng
        const T = await mo(K, { rong, duong: `${TC}?xem=ket-qua&ky=2026-q3` }), d = await hoi(BAO_CAO, { ky: '2026-q3', so: 'prev' }), n0 = await T.page.evaluate(() => history.length);
        await T.page.click('#tc-bang button[aria-controls="kq-selling"]');
        await T.page.click('#tc-bd summary');
        await doiThe(T, 'can-doi');
        await T.page.click('#cd-assets button[aria-controls="b-assets-cash"]');
        await doiThe(T, 'ket-qua');
        const moGi = () => T.page.evaluate(() => ({ dong: [...document.querySelectorAll('.bc-tc-con:not([hidden])')].map((e) => e.id), thang: document.querySelector('#tc-bd details')?.open ?? null }));
        K.bang(`${ten}: sang thẻ khác rồi về: dòng đang mở, bảng từng tháng còn nguyên`, await moGi(), { dong: ['kq-selling'], thang: true });
        K.kiem(`${ten}: đổi thẻ không thêm mục lịch sử`, await T.page.evaluate(() => history.length) === n0);
        const y5 = await cuonGiua(T, '#kq-selling a[data-sau="6412"]');
        await lam(T, () => T.page.click('#kq-selling a[data-sau="6412"]'));
        K.bang(`${ten}: từ Kết quả kinh doanh vào sổ 6412: cùng kỳ, từ đầu trang`, [await duongNay(T), await yNay(T)], [lienSo(TC, '6412', '2026-q3'), 0]);
        await quayRa(T);
        K.bang(`${ten}: "‹" về đúng thẻ, đúng dòng`, [await duongNay(T), await moGi(), await doc(T, 'conTro')], [`${TC}?xem=ket-qua&ky=2026-q3`, { dong: ['kq-selling'], thang: true }, 'sau 6412']);
        cungCho(`${ten}: "‹" về Kết quả kinh doanh`, await yNay(T), y5);
        await T.page.waitForTimeout(600);
        await lam(T, () => T.page.reload());
        K.bang(`${ten}: tải lại trang: còn nguyên thẻ, dòng đang mở`, [await duongNay(T), await moGi()], [`${TC}?xem=ket-qua&ky=2026-q3`, { dong: ['kq-selling'], thang: true }]);
        T.quen();
        await lam(T, () => T.page.click('#bc-btn-refresh'));
        K.bang(`${ten}: Làm mới: còn nguyên, máy chủ được bảo đọc lại`, [await moGi(), T.goi], [{ dong: ['kq-selling'], thang: true }, [[BAO_CAO, { ky: '2026-q3', so: 'prev', refresh: '1' }]]]);
        await doiThe(T, 'can-doi');
        K.bang(`${ten}: thẻ kia cũng còn nguyên dòng đang mở`, (await moGi()).dong, ['b-assets-cash']);
        await doiThe(T, 'tai-khoan');
        for (const [q, nhan] of [['ngan hang', 'không dấu'], ['THUẾ', 'có dấu, chữ hoa'], ['64', 'theo số'], ['  131 ', 'thừa dấu cách'], ['đại', 'chữ đ'], ['xyz', 'không có gì khớp'], ['642', 'một nhóm']]) {
            await T.page.fill('#tc-tim', q);
            K.bang(`${ten}: tìm tài khoản ${nhan} "${q}"`, await doc(T, 'taiKhoan'), choTaiKhoan(d, T.hep, q));
        }
        await lam(T, () => T.page.click('#tc-ds a[data-sau="6424"]'));
        await quayRa(T);
        K.bang(`${ten}: vào sổ rồi "‹": chữ đang tìm còn nguyên`, [await doc(T, 'taiKhoan'), await doc(T, 'conTro')], [choTaiKhoan(d, T.hep, '642'), 'sau 6424']);
        await T.page.waitForTimeout(600);
        await lam(T, () => T.page.reload());
        K.bang(`${ten}: tải lại trang: chữ đang tìm còn nguyên`, await doc(T, 'taiKhoan'), choTaiKhoan(d, T.hep, '642'));
        // Sổ 131 ↔ Phải thu; Phải trả & quỹ → Dòng tiền
        await sang(T, lienSo(TC, '131', THANG_NAY));
        await lam(T, () => T.page.click('.bc-tc-lien'));
        K.bang(`${ten}: từ sổ 131 sang Phải thu`, await duongNay(T), '#/cong-no');
        await lam(T, () => T.page.goBack());
        K.bang(`${ten}: … Quay lại sổ 131`, await doc(T, 'so'), choSo(await hoi(SO_TK, { tk: '131', ky: THANG_NAY }), '131', { hep: T.hep, goc: TC }));
        await sang(T, '#/phai-tra');
        await lam(T, () => T.page.click('#pt-dong-tien'));
        K.bang(`${ten}: từ Số dư quỹ ở Phải trả & quỹ sang Dòng tiền`, [await duongNay(T), await yNay(T)], [DT, 0]);
        await dong2(T, `${ten}, Báo cáo tài chính`);
    }));
};

// ─── loi: máy chủ hỏng, mất mạng, trả lời chậm ───────────────────────────────
/** Câu trả lời lỗi đúng dạng của Frappe v16. */
const loiFrappe = (ma, loai, cau) => (route) => (route.request().headers()['x-thu'] ? route.fallback()
    : route.fulfill({ status: ma, contentType: 'application/json', body: J({ exc_type: loai, ...(cau ? { _server_messages: J([J({ message: cau })]) } : {}) }) }));
const matMang = (route) => (route.request().headers()['x-thu'] ? route.fallback() : route.abort('internetdisconnected'));
const HONG = 'Không tải được dữ liệu', CAU = { 500: 'Máy chủ gặp lỗi. Thử lại sau ít phút.', mang: 'Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.',
    cu: 'Máy chủ chưa cập nhật xong phần này. Thử lại sau ít phút.', phien: 'Phiên đăng nhập đã hết. Tải lại trang để vào lại.' };
NHOM.loi = async (K) => {
    const cacMan = [{ ten: 'Dòng tiền', duong: `${DT}?ky=2026-09`, ham: TONG, a: { ky: '2026-09', so: 'prev' }, than: '#dt-than', kieu: 'dongTien', cho: (d, hep) => choDongTien(d, hep), truoc: { ky: '2026-08', so: 'prev' } },
        { ten: 'sổ 1111', duong: lienSo(DT, '1111', '2026-09'), ham: SO_TIEN, a: { tk: '1111', ky: '2026-09' }, than: '#so-than', kieu: 'so', cho: (d, hep) => choSo(d, '1111', { hep }), truoc: { tk: '1111', ky: '2026-08' } },
        { ten: 'khoản Trả nhà cung cấp', duong: `${DT}/khoan?k=supplier&chieu=out&ky=2026-09`, ham: KHOAN, a: { k: 'supplier', chieu: 'out', ky: '2026-09' }, than: '#kt-than', kieu: 'khoan',
            cho: (d) => choKhoan(d, false), truoc: { k: 'supplier', chieu: 'out', ky: '2026-08' } },
        { ten: 'Bảng cân đối', duong: `${TC}?xem=can-doi&ky=2026-09`, ham: BAO_CAO, a: { ky: '2026-09', so: 'prev' }, than: '#tc-than', kieu: 'canDoi', cho: choCanDoi, truoc: { ky: '2026-08', so: 'prev' } }];
    await cungLuc(3, cacMan.map((X) => async () => {
        const chuaCo = `Failed to get method for command ${X.ham} with No module named 'bc.api.x'`;
        for (const [nhan, chan, cau, chapNhan, nut] of [['máy chủ 500', loiFrappe(500, 'OperationalError', ''), CAU[500], [500], 'Thử lại'], ['mất mạng', matMang, CAU.mang, [], 'Thử lại'],
            ['máy chủ chưa có hàm này', loiFrappe(417, 'ValidationError', chuaCo), CAU.cu, [417], 'Thử lại'], ['hết phiên đăng nhập', loiFrappe(401, 'SessionExpired', ''), CAU.phien, [401], 'Tải lại trang']]) {
            const M = await mo(K, { duong: X.duong, chapNhan, truoc: (p) => p.route(duongApi(X.ham), chan) }), { page } = M, ten = `${X.ten}, ${nhan}`;
            K.bang(`${ten}: câu người xem hiểu, đúng nút`, await doc(M, 'loi', X.than), { cau: [HONG, cau], nut: [nut], khac: 0 });
            K.bang(`${ten}: thanh kỳ vẫn ở đúng kỳ, không kẹt chữ Đang tải`, [(await doc(M, 'thanh')).ky, (await doc(M, 'thanh')).phu], ['Tháng 9/2026', '']);
            await page.click(`${X.than} [data-loi] button`).catch(() => {});
            await xong(M);
            K.bang(`${ten}: làm lại vẫn hỏng thì vẫn báo`, (await doc(M, 'loi', X.than))?.cau, [HONG, cau]);
            await page.unroute(duongApi(X.ham));
            M.quen();
            await lam(M, async () => { await page.click(`${X.than} [data-loi] button`); if (nut === 'Thử lại') await page.evaluate(() => { document.getElementById('bc-header-status').textContent = 'Hoàn thành'; }); });
            K.bang(`${ten}: máy chủ chạy lại, bấm ${nut}: đủ số, gọi một lần`, [await doc(M, X.kieu), M.goi], [X.cho(await hoi(X.ham, X.a), M.hep), [[X.ham, X.a]]]);
            await dong2(M, ten);
        }
        // Đang xem mà đổi kỳ thì hỏng: không để số của kỳ cũ dưới tên kỳ mới; đổi kỳ tiếp thì vẫn dùng được
        const E = await mo(K, { duong: X.duong, chapNhan: [500] });
        await E.page.route(duongApi(X.ham), loiFrappe(500, 'OperationalError', ''));
        await bamKy(E, -1);
        K.bang(`${X.ten}, đổi kỳ thì máy chủ lỗi: chỉ còn câu báo lỗi, thanh kỳ ở kỳ vừa chọn`, [await doc(E, 'loi', X.than), (await doc(E, 'thanh')).ky], [{ cau: [HONG, CAU[500]], nut: ['Thử lại'], khac: 0 }, 'Tháng 8/2026']);
        await E.page.unroute(duongApi(X.ham));
        await trongMan(E, () => E.page.click('[data-thu-lai]'));
        K.bang(`${X.ten}, đổi kỳ thì máy chủ lỗi, bấm Thử lại: đúng kỳ vừa chọn`, await doc(E, X.kieu), X.cho(await hoi(X.ham, X.truoc), E.hep));
        await bamKy(E, 1);
        K.bang(`${X.ten}: … rồi đổi kỳ tiếp`, await doc(E, X.kieu), X.cho(await hoi(X.ham, X.a), E.hep));
        await dong2(E, `${X.ten}, đổi kỳ thì máy chủ lỗi`);
        // Trả lời chậm: số cũ mờ đi chứ không biến mất, quá ba giây thì nói; trả lời của kỳ bấm trước tới sau thì bỏ
        const C = await mo(K, { duong: X.duong }), { page } = C, tha = [], mo1 = (e) => page.$eval(X.than, (x) => [x.classList.contains('bc-tc-cho'), x.textContent.length > 200], e);
        await page.route(duongApi(X.ham), async (r) => {
            if (!r.request().headers()['x-thu'] && new URLSearchParams(r.request().postData() || '').get('ky') === '2026-08') await new Promise((f) => { tha.push(f); });
            return r.fallback();
        });
        await page.click('[data-ky-buoc="-1"]');
        K.bang(`${X.ten}, máy chủ trả lời chậm: số cũ mờ đi, thanh kỳ ở kỳ mới, nói đang tải`, [await mo1(), (await doc(C, 'thanh')).ky, (await doc(C, 'thanh')).phu], [[true, true], 'Tháng 8/2026', 'Đang tải…']);
        await page.waitForTimeout(3150);
        K.bang(`${X.ten}, chờ quá ba giây: nói rõ đang làm gì`, (await doc(C, 'thanh')).phu, 'Đang đọc sổ cái, đợi thêm vài giây…');
        await trongMan(C, () => page.click('[data-ky-buoc="1"]')).catch(() => {});
        await page.waitForFunction((t) => !document.querySelector(t).classList.contains('bc-tc-cho'), X.than);
        tha.splice(0).forEach((f) => f());
        await xong(C);
        await page.waitForTimeout(150);
        K.bang(`${X.ten}: trả lời của kỳ bấm trước tới sau thì bỏ`, [(await doc(C, 'thanh')).ky, await doc(C, X.kieu)], ['Tháng 9/2026', X.cho(await hoi(X.ham, X.a), C.hep)]);
        // Rời màn khi còn đang tải: câu trả lời tới sau không vẽ vào màn mới
        await page.click('[data-ky-buoc="-1"]');
        await C.page.evaluate(() => { document.getElementById('bc-header-status').textContent = ''; location.hash = '#/phai-tra'; });
        await page.waitForSelector('#pt-cash table');
        tha.splice(0).forEach((f) => f());
        await xong(C);
        K.kiem(`${X.ten}: rời màn khi còn đang tải: màn mới không bị vẽ đè`, !(await page.$('.bc-tc-ky')) && !!(await page.$('#pt-cash table')) && await duongNay(C) === '#/phai-tra');
        await dong2(C, `${X.ten}, máy chủ trả lời chậm`);
    }));
    // Tài khoản, khoản không có thật: nói rõ, không mời thử lại, vẫn có đường quay ra
    const khongTk = 'Không tìm thấy tài khoản này.', khongKhoan = 'Không tìm thấy khoản này.';
    for (const [duong, than, cau, ve] of [[`${DT}/so?tk=khong-co`, '#so-than', khongTk, `${DT}?ky=2026-10`], [`${DT}/so`, '#so-than', khongTk, `${DT}?ky=2026-10`], [`${DT}/so?tk=131&ky=2026-09`, '#so-than', 'Đây không phải tài khoản tiền.', `${DT}?ky=2026-09`],
        [`${TC}/so?tk=<img src=x onerror=window.__xss=1>`, '#so-than', khongTk, `${TC}?xem=tai-khoan&ky=2026-10`], [`${DT}/khoan?k=abc&chieu=in`, '#kt-than', khongKhoan, `${DT}?ky=2026-10`],
        [`${DT}/khoan?k=customer&chieu=len`, '#kt-than', khongKhoan, `${DT}?ky=2026-10`], [`${DT}/khoan`, '#kt-than', khongKhoan, `${DT}?ky=2026-10`], [`${DT}/khoan?tk=111&k=customer&chieu=in`, '#kt-than', khongTk, `${DT}/so?tk=111&ky=2026-10`]]) {
        const M = await mo(K, { duong, chapNhan: [417] });
        K.bang(`${duong}: nói rõ, không mời thử lại`, await doc(M, 'loi', than), { cau: [HONG, cau], nut: [], khac: 0 });
        K.kiem(`${duong}: "‹" vẫn dùng được`, await M.page.$eval('[data-ve]', (a) => a.getAttribute('href')) === ve, await M.page.$eval('[data-ve]', (a) => a.getAttribute('href')));
        await dong2(M, duong);
    }
    // Thư viện biểu đồ tải lâu, số thì đã có: thanh kỳ không quay lại nói "đang đọc sổ cái"
    const L = await mo(K, { duong: `${DT}?ky=2026-09`, truoc: (p) => p.context().route(/cdn\.jsdelivr\.net.*chart\.umd/, async (r) => { await new Promise((f) => { setTimeout(f, 3500); }); return r.fallback(); }) });
    const dl = await hoi(TONG, { ky: '2026-09', so: 'prev' });
    K.bang('thư viện biểu đồ tải quá ba giây: thanh kỳ vẫn đúng, biểu đồ rồi cũng vẽ', [await doc(L, 'thanh'), await doc(L, 'dongTien')], [choThanh(dl, phuDongTien(dl)), choDongTien(dl, L.hep)]);
    await dong2(L, 'thư viện biểu đồ tải lâu');
    // Không tải được thư viện biểu đồ: chỉ khung biểu đồ báo, số vẫn đủ; mạng có lại thì bấm Thử lại là vẽ
    for (const [duong, khung, kieu, cho] of [[`${DT}?ky=2026-09`, '#dt-bd', 'dongTien', async (hep) => choDongTien(await hoi(TONG, { ky: '2026-09', so: 'prev' }), hep)],
        [`${TC}?xem=ket-qua&ky=2026-09`, '#tc-bd', 'ketQua', async (hep) => choKetQua(await hoi(BAO_CAO, { ky: '2026-09', so: 'prev' }), hep)]]) {
        const cdn = /cdn\.jsdelivr\.net/, M = await mo(K, { duong, truoc: (p) => p.context().route(cdn, (r) => r.abort()) }), cho1 = await cho(M.hep), thay = await doc(M, kieu);
        K.bang(`${duong}: không tải được thư viện biểu đồ: khung biểu đồ báo`, await M.page.evaluate((k) => window.__tc.trong(document.querySelector(k)), khung), ['Không tải được biểu đồ', 'Kiểm tra mạng rồi thử lại.']);
        K.bang(`${duong}: … các số khác vẫn đủ`, { ...thay, bd: 0, trong: 0 }, { ...cho1, bd: 0, trong: 0 });
        await M.page.context().unroute(cdn);
        await M.ctx.unrouteAll();
        await chanChung(M.ctx);
        await M.page.click(`${khung} [data-thu-lai]`);
        await M.page.waitForFunction((k) => { const c = document.querySelector(`${k} canvas`); return c && window.Chart?.getChart(c); }, khung);
        K.bang(`${duong}: mạng có lại, bấm Thử lại: vẽ được biểu đồ`, await doc(M, kieu), cho1);
        await dong2(M, `${duong}, thiếu thư viện biểu đồ`);
    }
};

// ─── bam: chuột, bàn phím, ngón tay ──────────────────────────────────────────
/** Việc viec() mở thêm một thẻ: trả thẻ đó. */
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
    const k = r.getBoundingClientRect();
    return { x1: k.left, x2: k.right, y: k.top + k.height / 2, chu: n.textContent.trim() };
}, chon);
const keo = async (page, x1, x2, y) => {
    await page.mouse.move(x1, y);
    await page.mouse.down();
    await page.mouse.move((x1 + x2) / 2, y, { steps: 4 });
    await page.mouse.move(x2, y, { steps: 4 });
    await page.mouse.up();
    await page.waitForTimeout(80);
};
const vien = (page) => page.evaluate(() => { const c = getComputedStyle(document.activeElement); return c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) >= 2; });
NHOM.bam = async (K) => {
    const T9 = '2026-09', cacDong = [   // mỗi loại dòng dẫn sang trang khác. o: ô số cùng dòng, ngoài tên
        { ten: 'tài khoản ở Dòng tiền', duong: `${DT}?ky=${T9}`, sau: 'tk-1121', goc: '#dt-tk', o: 'td:last-child', sang: lienSo(DT, '1121', T9), ve: `${DT}?ky=${T9}` },
        { ten: 'khoản tiền ra', duong: `${DT}?ky=${T9}`, sau: 'out-supplier', goc: '#dt-ra', sang: `${DT}/khoan?k=supplier&chieu=out&ky=${T9}`, ve: `${DT}?ky=${T9}` },
        { ten: 'khoản trong sổ một tài khoản', duong: lienSo(DT, '1121', T9), mo: '#so-tom button[aria-controls="so-out"]', sau: 'out-supplier', goc: '#so-tom', o: 'td:last-child',
            sang: `${DT}/khoan?tk=1121&k=supplier&chieu=out&ky=${T9}`, ve: lienSo(DT, '1121', T9) },
        { ten: 'tài khoản ở Kết quả kinh doanh', duong: `${TC}?xem=ket-qua&ky=${T9}`, mo: '#tc-bang button[aria-controls="kq-selling"]', sau: '6412', goc: '#tc-bang', o: 'td:nth-child(2)', sang: lienSo(TC, '6412', T9),
            ve: `${TC}?xem=tai-khoan&ky=${T9}` },
        { ten: 'tài khoản ở Chi tiết tài khoản', duong: `${TC}?xem=tai-khoan&ky=${T9}`, sau: '131', goc: '#tc-ds', o: 'td:last-child', sang: lienSo(TC, '131', T9), ve: `${TC}?xem=tai-khoan&ky=${T9}` }];
    await cungLuc(2, cacDong.map((X) => async () => {
        const M = await mo(K, { duong: X.duong }), { page } = M, a = `${X.goc} a[data-sau="${X.sau}"]`, tr = X.o && `${X.goc} tr:has(a[data-sau="${X.sau}"]) ${X.o}`;
        if (X.mo) await page.click(X.mo);
        for (const [cach, viec] of [['Ctrl + bấm tên', () => page.click(a, { modifiers: ['Control'] })], ['nút giữa vào tên', () => page.click(a, { button: 'middle' })],
            ['Shift + bấm tên', () => page.click(a, { modifiers: ['Shift'] })], ...(tr ? [['Ctrl + bấm ô số', () => page.click(tr, { modifiers: ['Control'] })]] : [])]) {
            const p = await tabMoi(M, viec);
            K.bang(`${X.ten}: ${cach} mở thẻ mới đúng chỗ, thẻ này đứng yên`, [p && new URL(p.url()).hash, await duongNay(M)], [X.sang, X.duong]);
            if (!p) continue;
            await lam({ page: p }, () => p.click('[data-ve]'));
            K.bang(`${X.ten}: ${cach}, ở thẻ mới bấm "‹": sang màn ngoài cùng kỳ`, await p.evaluate(() => location.hash), X.ve);
            await p.close();
        }
        // Kéo chuột bôi đen một con số để chép: cả hai chiều đều không mở trang
        if (tr) {
            const s = await khungSo(page, tr);
            for (const [x1, x2] of [[s.x1 - 1, s.x2 + 1], [s.x2 + 1, s.x1 - 1]]) {
                await keo(page, x1, x2, s.y);
                K.bang(`${X.ten}: kéo bôi đen ${x1 < x2 ? 'từ trái' : 'từ phải'}: chọn đúng con số, không sang trang`, [await duongNay(M), await page.evaluate(() => getSelection().toString().trim())], [X.duong, s.chu]);
            }
            await page.evaluate(() => getSelection().removeAllRanges());
        }
        await lam(M, () => page.click(tr || a));
        K.bang(`${X.ten}: bấm ${tr ? 'ô số cùng dòng' : 'vào giữa'}: sang trang đó`, await duongNay(M), X.sang);
        const p = await tabMoi(M, () => page.click('[data-ve]', { modifiers: ['Control'] }));
        K.bang(`${X.ten}: Ctrl + bấm "‹": màn ngoài ở thẻ mới, thẻ này đứng yên`, [p && new URL(p.url()).hash, await duongNay(M)], [X.ve, X.sang]);
        await p?.close();
        // Bàn phím: Enter ở "‹" quay ra, con trỏ ở dòng vừa xem, có viền; Enter lại vào
        await page.focus('[data-ve]');
        await page.keyboard.press('Shift+Tab');
        await page.keyboard.press('Tab');
        K.kiem(`${X.ten}: "‹" đang chọn bằng bàn phím có viền`, await page.evaluate(() => document.activeElement.dataset.ve !== undefined) && await vien(page));
        await lam(M, () => page.keyboard.press('Enter'));
        K.bang(`${X.ten}: Enter ở "‹": quay ra, con trỏ ở dòng vừa xem`, [await duongNay(M), await doc(M, 'conTro')], [X.duong, `sau ${X.sau}`]);
        await page.keyboard.press('Shift+Tab');
        await page.keyboard.press('Tab');
        K.kiem(`${X.ten}: dòng đang chọn bằng bàn phím có viền`, await doc(M, 'conTro') === `sau ${X.sau}` && await vien(page));
        await lam(M, () => page.keyboard.press('Enter'));
        K.bang(`${X.ten}: Enter ở dòng: sang trang đó`, await duongNay(M), X.sang);
        await dong2(M, `${X.ten}: chuột, bàn phím`);
    }));
    // Dòng mở ra tại chỗ: bấm chỗ nào của dòng cũng được, bàn phím, bôi đen; dòng cộng không làm gì
    const cacMo = [{ ten: 'Bảng cân đối', duong: `${TC}?xem=can-doi&ky=${T9}`, nut: '#cd-assets button[aria-controls="b-assets-cash"]', cong: '#cd-assets .bc-tc-tong' },
        { ten: 'Kết quả kinh doanh', duong: `${TC}?xem=ket-qua&ky=${T9}`, nut: '#tc-bang button[aria-controls="kq-cost"]', nutKhac: '#tc-bang button[aria-controls="kq-selling"]', cong: '#tc-bang .bc-tc-tong' },
        { ten: 'từng dòng của sổ', duong: lienSo(DT, '1121', T9), nut: '#so-ds button.bc-tc-nut', cong: '#so-tom .bc-tc-tong' },
        { ten: 'chi tiết một khoản', duong: `${DT}/khoan?k=customer&chieu=in&ky=${T9}`, nut: '#kt-bang button.bc-tc-nut', cong: '' }];
    await cungLuc(2, cacMo.map((X) => async () => {
        const M = await mo(K, { duong: X.duong }), { page } = M;
        const nut = (await page.$(X.nut)) ? X.nut : X.nutKhac;
        await page.$eval(nut, (b) => { b.setAttribute('data-thu', ''); b.closest('tr').querySelector('td:last-child, td.bc-tc-nay').setAttribute('data-thu-so', ''); });
        const n = '[data-thu]', oSo1 = '[data-thu-so]', dang = () => page.$eval(n, (b) => { const x = document.getElementById(b.getAttribute('aria-controls'));
            return [b.getAttribute('aria-expanded'), !x.hidden, x.textContent.trim().length > 0, b.closest('tr').querySelector('.bc-tc-mui')?.textContent.trim()]; });
        const MO = ['true', true, true, '▴'], DONG = ['false', false];
        M.quen();
        for (const [cach, viec] of [['bấm tên', () => page.click(n)], ['bấm ô số', () => page.click(oSo1)], ['phím Enter', async () => { await page.focus(n); await page.keyboard.press('Enter'); }],
            ['phím cách', async () => { await page.focus(n); await page.keyboard.press('Space'); }]]) {
            await viec();
            K.bang(`${X.ten}: ${cach} thì mở ra`, await dang(), MO);
            await viec();
            K.bang(`${X.ten}: ${cach} lần nữa thì đóng lại`, (await dang()).slice(0, 2), DONG);
        }
        const s = await khungSo(page, oSo1);
        await keo(page, s.x1 - 1, s.x2 + 1, s.y);
        K.bang(`${X.ten}: kéo bôi đen con số thì dòng đứng yên`, [(await dang()).slice(0, 2), await page.evaluate(() => getSelection().toString().trim())], [DONG, s.chu]);
        await page.evaluate(() => getSelection().removeAllRanges());
        await page.focus(n);
        await page.keyboard.press('Shift+Tab');
        await page.keyboard.press('Tab');
        K.kiem(`${X.ten}: nút đang chọn bằng bàn phím có viền`, await vien(page) && await page.$eval(n, (b) => b === document.activeElement));
        if (X.cong) {
            const truoc = await page.evaluate(() => document.querySelectorAll('[aria-expanded="true"]').length);
            await page.click(`${X.cong} td`);
            K.bang(`${X.ten}: bấm dòng cộng không làm gì`, [await duongNay(M), await page.evaluate(() => document.querySelectorAll('[aria-expanded="true"]').length)], [X.duong, truoc]);
        }
        K.bang(`${X.ten}: mở, đóng không hỏi lại máy chủ`, M.goi, []);
        await dong2(M, `${X.ten}: mở, đóng`);
    }));
    // Bảng từng tháng: bấm ô số cũng sang tháng đó; điện thoại chạm
    const B = await mo(K, { duong: `${TC}?xem=ket-qua&ky=${T9}` });
    await B.page.click('#tc-bd summary');
    await trongMan(B, () => B.page.click('#tc-bd tr[data-ky-thang="2026-03"] td:last-child'));
    K.bang('bảng từng tháng: bấm ô số của 3/2026', await duongNay(B), `${TC}?xem=ket-qua&ky=2026-03`);
    await dong2(B, 'bảng từng tháng');
    const D = await mo(K, { rong: 390, duong: `${TC}?xem=can-doi&ky=${T9}` });
    await D.page.tap('#cd-assets tr:has(button[aria-controls="b-assets-cash"]) td.bc-tc-nay');
    K.kiem('390px: chạm vào số thì mở ra', await D.page.$eval('#b-assets-cash', (e) => !e.hidden));
    await lam(D, () => D.page.tap('#b-assets-cash tr:has(a[data-sau="1121"]) td.bc-tc-nay'));
    K.bang('390px: chạm vào số của một tài khoản tiền: sang sổ của nó, cùng kỳ', await duongNay(D), lienSo(TC, '1121', T9));
    await dong2(D, '390px: chạm');
};

// ─── hinh: 320 – 1920 px ─────────────────────────────────────────────────────
/** Đo trong trang: mọi chữ đang hiện nằm trọn trong màn, trong thẻ, trong khung cắt của nó; không hai chữ nào đè nhau; chữ không quá nhỏ; chỗ bấm đủ to để chạm. */
const doHinh = (M, chon = '#bc-view') => M.page.evaluate(([goc, cham]) => {
    const G = document.querySelector(goc), W = document.documentElement.clientWidth, chu = [], loi = [];
    const thay = (e) => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
    const ten = (s) => `"${s.trim().replace(/\s+/g, ' ').slice(0, 40)}"`, r0 = (v) => Math.round(v * 10) / 10;
    const w = document.createTreeWalker(G, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
        const e = n.parentElement;
        if (!n.data.trim() || !thay(e) || e.closest('select, canvas, script, style')) continue;
        const co = parseFloat(getComputedStyle(e).fontSize), r = document.createRange();
        r.selectNodeContents(n);
        if (co < 11) loi.push(`chữ nhỏ ${co}px: ${ten(n.data)}`);
        for (const k of r.getClientRects()) if (k.width > 0.5) chu.push({ e, chu: n.data, x1: k.left, x2: k.right, y1: (k.top + k.bottom) / 2 - co * 0.36, y2: (k.top + k.bottom) / 2 + co * 0.36 });
    }
    for (const c of chu) {
        if (c.x1 < -0.5 || c.x2 > W + 0.5) loi.push(`ra ngoài màn: ${ten(c.chu)} ${r0(c.x1)}–${r0(c.x2)}`);
        const the = c.e.closest('.bc-card, .bc-stat, .bc-tc-hero, .bc-alert, .bc-tc-ky button, .bc-tc-chip, .bc-tc-o, .bc-tab, .bc-btn, .bc-modal-content');
        for (let x = c.e; x && G.contains(x); x = x.parentElement) {
            const s = getComputedStyle(x), cat = s.overflowX !== 'visible' || s.overflowY !== 'visible';
            if (x !== the && !cat) continue;
            const o = x.getBoundingClientRect(), le = x === the ? [parseFloat(s.paddingLeft), parseFloat(s.paddingRight)] : [0, 0];
            if (c.x1 < o.left + le[0] - 1 || c.x2 > o.right - le[1] + 1) loi.push(`tràn ngang khỏi ${x.className || x.tagName}: ${ten(c.chu)} ${r0(c.x1)}–${r0(c.x2)} / ${r0(o.left + le[0])}–${r0(o.right - le[1])}`);
            if (cat && s.overflowY !== 'auto' && s.overflowY !== 'scroll' && (c.y1 < o.top - 1 || c.y2 > o.bottom + 1)) loi.push(`bị cắt trên dưới trong ${x.className || x.tagName}: ${ten(c.chu)}`);
        }
    }
    chu.sort((a, b) => a.y1 - b.y1);
    chu.forEach((a, i) => { for (let j = i + 1; j < chu.length && chu[j].y1 < a.y2 - 0.5; j++) { const b = chu[j];
        if (Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1) > 0.5 && Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1) > 0.5) loi.push(`đè nhau: ${ten(a.chu)} và ${ten(b.chu)}`); } });
    if (cham) G.querySelectorAll('a, button, select, input, summary').forEach((e) => {
        const o = e.getBoundingClientRect(), can = e.closest('#so-bang .bc-tabs') ? 40 : 44;
        if (thay(e) && !e.matches('.bc-modal-close') && (o.height < can - 0.5 || o.width < 40)) loi.push(`chỗ chạm nhỏ ${r0(o.width)}×${r0(o.height)}: ${ten(e.textContent || e.name || e.id)}`);
    });
    const thua = document.documentElement.scrollWidth - W;
    if (thua > 0) loi.push(`cả trang cuộn ngang ${thua}px`);
    return { loi: [...new Set(loi)], chu: chu.length };
}, [chon, M.hep]);
const RONG = [320, 344, 360, 390, 414, 768, 899, 900, 1024, 1099, 1100, 1366, 1920];
NHOM.hinh = async (K) => {
    const do1 = async (M, ten, chon) => { const x = await doHinh(M, chon); K.kiem(ten, !x.loi.length && x.chu > 10, `${x.chu} chữ; ${x.loi.slice(0, 6).join(' | ')}${x.loi.length > 6 ? ` … ${x.loi.length} chỗ` : ''}`); };
    /** Đi hết các màn ở một bề ngang, mở hết mọi thứ mở ra được. */
    const diHet = async (rong, ten, { ky = '2026-09', truoc } = {}) => {
        const M = await mo(K, { rong, duong: `${DT}?ky=${ky}`, truoc }), { page } = M, moHet = (chon) => page.evaluate((c) => window.__tc.moHet(c), chon);
        await page.click('.bc-tc-cach summary');
        await do1(M, `${ten}: Dòng tiền`);
        await page.click('[data-ky-mo]');
        await page.waitForSelector('.bc-tc-hop');
        await page.fill('.bc-tc-hop [name=tu]', '2026-10-28');
        await page.click('.bc-tc-hop form button');
        await do1(M, `${ten}: hộp chọn kỳ`, '.bc-modal-content');
        const h = await page.$eval('.bc-modal-content', (e) => { const o = e.getBoundingClientRect(); return [o.left >= 0, o.right <= innerWidth, o.top >= 0, o.bottom <= innerHeight + 1]; });
        K.bang(`${ten}: hộp chọn kỳ nằm trọn trong màn hình`, h, [true, true, true, true]);
        await page.keyboard.press('Escape');
        for (const tk of ['1121', '1123', '1111']) {
            await sang(M, lienSo(DT, tk, ky));
            await moHet('#so-than');
            await do1(M, `${ten}: sổ ${tk}, mở hết`);
        }
        for (const [k, chieu] of [['customer', 'in'], ['supplier', 'out'], ['wages', 'out']]) {
            await sang(M, `${DT}/khoan?k=${k}&chieu=${chieu}&ky=${ky}`);
            await moHet('#kt-bang');
            await do1(M, `${ten}: khoản ${k}, mở hết`);
        }
        for (const tk of ['131', '331', '511', '6412']) {
            await sang(M, lienSo(TC, tk, ky));
            await moHet('#so-than');
            await do1(M, `${ten}: sổ ${tk}, mở hết`);
        }
        await sang(M, `${TC}?xem=can-doi&ky=${ky}`);
        await moHet('#tc-than');
        await do1(M, `${ten}: Bảng cân đối, mở hết`);
        await doiThe(M, 'ket-qua');
        await moHet('#tc-than');
        await page.click('#tc-bd summary');
        await do1(M, `${ten}: Kết quả kinh doanh, mở hết`);
        await doiThe(M, 'tai-khoan');
        await do1(M, `${ten}: Chi tiết tài khoản`);
        await dong2(M, `${ten}, trình bày`);
    };
    // Số hàng nghìn tỷ (máy hẹp nhất: hàng trăm tỷ), tên thật dài không có dấu cách
    const to = (x, lan, khoa) => (Array.isArray(x) ? x.map((v) => to(v, lan)) : x && typeof x === 'object' ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k, to(v, lan, k)]))
        : typeof x === 'number' && Math.abs(x) > 1e4 ? Math.round(x * lan) : khoa === 'voucher' ? `${x}-DAI-DANG-DAC-KHONG-DAU-CACH-2026-10` : ['customer', 'supplier'].includes(khoa) ? `${x} Congtytrachnhiemhuuhanthuongmaidichvu` : x);
    const viec = RONG.map((r) => () => diHet(r, `${r}px`));
    for (const r of [320, 390, 768, 900, 1366]) viec.push(() => diHet(r, `${r}px, số rất lớn, tên rất dài`, { truoc: async (p) => { for (const ten of [TONG, KHOAN, SO_TIEN, BAO_CAO, SO_TK]) await suaApi(ten, (d) => to(d, r < 360 ? 13.777 : 1377.7))(p); } }));
    for (const r of [320, 390, 1366]) viec.push(() => diHet(r, `${r}px, cả năm`, { ky: 'nam-2026' }));
    await cungLuc(4, viec);
};

// ─── kin: số tài khoản ngân hàng, nhân viên ──────────────────────────────────
/** Chỗ lộ trong một câu trả lời của máy chủ: chữ cấm, tên khách / nhà cung cấp dưới khoá lạ, dòng của nhân viên có thêm thứ khác ngoài ngày và tiền. [] = kín. */
function timLo(ten, tin) {
    const ra = [], chu = CAM.exec(J(tin)), KHACH = /^(Đại lý thử|Siêu thị thử|KH-\d)/, NCC = /^(Nhà cung cấp thử|Công ty cổ phần sản xuất|NCC-\d)/;
    if (chu) ra.push(`${ten}: có "${chu[0]}"`);
    const xet = (x, khoa, duong) => {
        if (typeof x === 'string') {
            if (KHACH.test(x) && !/^customer(_id|_name)?$/.test(khoa)) ra.push(`${ten}: tên khách ở ${duong}`);
            if (NCC.test(x) && !/^supplier(_id|_name)?$/.test(khoa)) ra.push(`${ten}: tên nhà cung cấp ở ${duong}`);
        } else if (Array.isArray(x)) x.forEach((y) => xet(y, khoa, `${duong}[]`));
        else if (x) {
            if (x.staff) {
                const du = Object.keys(x).filter((k) => !(x.times ? ['staff', 'amount', 'times', 'more'] : ['staff', 'date', 'inc', 'dec', 'balance']).includes(k));
                if (du.length || x.more || (x.times || []).some((t) => Object.keys(t).sort().join() !== 'amount,date')) ra.push(`${ten}: dòng của nhân viên ở ${duong} có thêm ${du.join() || 'thứ khác'}`);
            }
            for (const [k, v] of Object.entries(x)) xet(v, k, `${duong}.${k}`);
        }
    };
    xet(tin, '', '');
    return ra;
}
NHOM.kin = async (K) => {
    const viec = [];
    for (const [ky, so1] of KIEU ? [['', 'prev']] : KY_TIEN.filter(([k], i, ds) => i === ds.findIndex(([x]) => x === k))) {
        const a = ky ? { ky } : {}, d = await hoi(TONG, { ...a, so: so1 });
        for (const chieu of ['in', 'out']) for (const g of d[`${chieu}_groups`]) viec.push(() => hoi(KHOAN, { k: g.key, chieu, ...a }));
    }
    for (const [ky, so1] of KIEU ? [['', 'prev']] : KY_TC) await hoi(BAO_CAO, { ...(ky ? { ky } : {}), so: so1 });
    // Sổ của mọi tài khoản, cả năm; tài khoản tiền thì cả từng khoản của riêng nó
    const ky = KIEU ? THANG_NAY : 'nam-2026', b = await hoi(BAO_CAO, { ky, so: 'prev' }), t = await hoi(TONG, { ky, so: 'prev' }), tien1 = t.accounts.map((x) => x.key);
    for (const { key } of b.accounts) for (const xep of ['', 'big']) viec.push(() => hoi(SO_TK, { tk: key, ky, ...(xep ? { xep } : {}) }));
    for (const tk of tien1) for (const chieu of ['', 'in', 'out']) viec.push(async () => {
        const d = await hoi(SO_TIEN, { tk, ky, ...(chieu ? { chieu } : {}) });
        if (chieu) await Promise.all(d[`${chieu}_groups`].map((g) => hoi(KHOAN, { k: g.key, chieu, ky, tk })));
    });
    await cungLuc(4, viec);
    const het = [];
    for (const [khoa, x] of KHO) het.push(...timLo(khoa, await x));
    K.bang(`${KHO.size} câu trả lời của máy chủ: không số tài khoản ngân hàng, không mã nhân viên, dòng của nhân viên chỉ có ngày và tiền`, het.slice(0, 6), []);
    const nv = [...KHO].filter(([, x]) => x).length, coNv = J(await hoi(SO_TK, { tk: '141', ky }).catch(() => ({}))).includes('"staff":true');
    K.kiem('… trong đó thật sự có dòng của nhân viên', KIEU === 'trong' || (nv > 0 && coNv));
    // Trên màn: tên tài khoản chỉ còn bốn số cuối; chữ của mọi trang trong mọi nhóm đã được dong2() soi bằng cùng một danh sách chữ cấm
    const M = await mo(K, { duong: lienSo(TC, '1121', THANG_NAY) });
    K.kiem('tên tài khoản ngân hàng chỉ hiện bốn số cuối', KIEU === 'trong' || (await doc(M, 'chu', '#so-ten h2')) === 'Ngân hàng Thử A •••6554', await doc(M, 'chu', '#so-ten h2'));
    const xau = await api(M.page, SO_TK, { tk: 'HR-EMP-00001', ky: THANG_NAY }), xau2 = await api(M.page, SO_TK, { tk: '1121 - Ngân hàng Thử A 0099887766554 - HGC', ky: THANG_NAY });
    K.bang('mã nhân viên, tên đầy đủ của tài khoản trong tham số: không nhận', [xau.ma, xau2.ma], [417, 417]);
    M.loi.length = 0;   // hai lượt 417 vừa rồi là cố ý
    await dong2(M, 'sổ 1121');
};

// ─── rieng: ba loại sổ đặc biệt ──────────────────────────────────────────────
const trongO = (M, chon) => M.page.evaluate((c) => window.__tc.trong(document.querySelector(c)), chon);
const RIENG_KIEU = {
    lech: async (K) => {
        for (const rong of HAI_MAY) {
            const M = await mo(K, { rong, duong: TC }), ten = `${rong}px`;
            K.bang(`${ten}: bảng cân đối nói rõ hai chỗ chưa đúng`, (await doc(M, 'canDoi')).bao, ['Hai bên lệch nhau 10 tr{10.000.000 ₫}: sổ cái có chứng từ chỉ ghi một bên. Cần kế toán kiểm tra.',
                'Kế toán chưa nhập đủ số dư ban đầu: còn lệch 35 tr{35.000.000 ₫} ở tài khoản tạm, nên bảng này chưa đúng hẳn.']);
            K.bang(`${ten}: … có dòng riêng cho chỗ chưa cân`, dongTen((await doc(M, 'canDoi')).ben[2].bang.dong, 'Số dư đầu kỳ chưa cân')?.[1], '35{35.000.000 ₫}');
            await sang(M, DT);
            K.bang(`${ten}: Dòng tiền nói rõ tài khoản chưa đặt loại, còn bao nhiêu`, (await doc(M, 'dongTien')).ghi.filter((x) => /đặt loại/.test(x)),
                ['Chưa tính ở đây vì trên ERPNext chưa đặt loại Cash hoặc Bank: Ngân hàng Thử D •••8877 (1125) 42 tr. Cần kế toán đặt loại cho tài khoản đó.']);
            await sang(M, `${DT}/khoan?k=other&chieu=out&ky=${THANG_NAY}`);
            K.bang(`${ten}: tiền ra không có tài khoản đối ứng vẫn được kể`, dongTen((await doc(M, 'khoan')).bang.dong, 'Không rõ tài khoản đối ứng')?.[1], '2,5 tr{2.500.000 ₫}');
            for (const [tk, tien1] of [['152', 12.5], ['1111', 2.5]]) {
                await sang(M, lienSo(TC, tk, THANG_NAY));
                const d = (await doc(M, 'so')).bang.dong.filter((r) => r.some((o) => /^Chứng từ chỉ ghi một bên/.test(o)));
                K.kiem(`${ten}, sổ ${tk}: chứng từ chỉ ghi một bên được gọi đúng tên`, d.length === 1 && d[0].some((o) => o.replace(/^[+−]/, '') === so(trieu(tien1))), J(d));
            }
            await dong2(M, `${ten}, sổ lệch`);
        }
    },
    trong: async (K) => {
        const KHONG = ['Kỳ này sổ chưa có số', 'Kế toán chưa ghi chứng từ nào.'];
        for (const rong of HAI_MAY) {
            const M = await mo(K, { rong, duong: lienSo(TC, '642', THANG_NAY) }), ten = `${rong}px, sổ trống`;
            for (const [duong, than, cho] of [[DT, '#dt-than', KHONG], [`${DT}?ky=nam-2026&so=year`, '#dt-than', KHONG], ...THE_TC.map(([the]) => [`${TC}?xem=${the}`, '#tc-than', KHONG]),
                [`${DT}/khoan?k=customer&chieu=in`, '#kt-bang', ['Kỳ này không có khoản này', '']], [lienSo(DT, '1121', THANG_NAY), '#so-ds', ['Kỳ này không có chứng từ nào', 'Số dư vẫn là 0.']],
                [`${lienSo(DT, '1121', THANG_NAY)}&loc=in`, '#so-ds', ['Kỳ này không có tiền vào', '']], [lienSo(TC, '131', THANG_NAY), '#so-ds', ['Kỳ này không có chứng từ nào', 'Số dư vẫn là 0.']],
                [lienSo(TC, '511', THANG_NAY), '#so-ds', ['Kỳ này không có chứng từ nào', '']]]) {
                await sang(M, duong);
                K.bang(`${ten}, ${duong}: nói rõ là chưa có gì`, await trongO(M, than), cho);
            }
            K.kiem(`${ten}: không còn thẻ số, biểu đồ hay bảng nào`, !(await M.page.$('#bc-view canvas, #bc-view .bc-stat, #bc-view .bc-tc-hero')));
            await dong2(M, ten);
        }
    },
    moi: async (K) => {
        for (const rong of HAI_MAY) {
            const M = await mo(K, { rong, duong: DT }), ten = `${rong}px, sổ mới có một tháng`, lui = () => M.page.$eval('[data-ky-buoc="-1"]', (b) => b.disabled);
            K.bang(`${ten}, Dòng tiền: nói rõ chưa so được, không lùi được nữa`, [(await doc(M, 'thanh')).phu, await lui()], ['1/10 – 27/10/2026 so với tháng trước: sổ chưa đủ số', true]);
            K.kiem(`${ten}, Dòng tiền: không có số "tháng trước" nào`, !/tháng trước/i.test((await M.page.innerText('#dt-than'))));
            await moHop(M);
            const h = await doc(M, 'hop');
            K.bang(`${ten}: hộp chọn kỳ khoá các tháng chưa có sổ và các tháng chưa tới`, [h.nam, h.doiNam, h.luoi], ['Năm 2026', [false, false],
                choLuoi([...Array.from({ length: 9 }, (_, i) => `Tháng ${i + 1}`), ...KHOA_26, 'Quý 1', 'Quý 2', 'Quý 3'], 'Tháng 10')]);
            await M.page.keyboard.press('Escape');
            await sang(M, `${DT}?ky=2026-09`);
            K.bang(`${ten}, xem tháng trước khi có sổ: nói sổ bắt đầu từ bao giờ`, await trongO(M, '#dt-than'), ['Kỳ này sổ chưa có số', 'Sổ của công ty bắt đầu từ 1/10/2026.']);
            await sang(M, `${TC}?xem=ket-qua`);
            const k = await doc(M, 'ketQua');
            K.bang(`${ten}, Kết quả kinh doanh: chưa so được, không đoán vì sao, chưa vẽ biểu đồ một cột`, [k.dau[2], k.viSao, k.bd, await lui()], ['Tháng trước sổ chưa đủ số để so.', null, null, true]);
            await doiThe(M, 'can-doi');
            K.bang(`${ten}, Bảng cân đối: chỉ có một cột số`, [(await doc(M, 'canDoi')).ben[0].bang.cot.length, (await doc(M, 'thanh')).phu], [2, 'Số ở ngày 27/10/2026 so với tháng trước: sổ chưa đủ số']);
            await sang(M, `${TC}?xem=can-doi&ky=2026-09`);
            K.bang(`${ten}, Báo cáo tài chính trước khi có sổ`, await trongO(M, '#tc-than'), ['Kỳ này sổ chưa có số', 'Sổ của công ty bắt đầu từ tháng 10/2026.']);
            await dong2(M, ten);
        }
    },
};
NHOM.rieng = async (K) => { await RIENG_KIEU[KIEU](K); };

// ─── an: quản trị ẩn mảng ────────────────────────────────────────────────────
NHOM.an = async (K) => {
    const Q = await mo(K, { vai: 'qt' }), AN = 'Mảng báo cáo này đang được quản trị ẩn.', MANG = { 'dong-tien': '/dong-tien', 'bao-cao-tai-chinh': '/bao-cao-tai-chinh' };
    const datAn = async (mang, an) => {
        const r = await api(Q.page, 'bc.api.sections.set_hidden', { sections: J([mang]), hidden: an });
        if (r.ma !== 200) throw new Error(`set_hidden ${mang}: HTTP ${r.ma}`);
    };
    const menu = (M) => M.page.evaluate(() => [...document.querySelectorAll('#bc-sidebar a[data-route]')].map((a) => a.dataset.route));
    const biDuaVe = async (duong, mang) => {
        const M = await mo(K, { duong, doi: false }), ten = `ẩn ${mang}, ${duong}`;
        await M.page.waitForFunction((r) => document.querySelector('#bc-view .bc-view-banner, #bc-view .bc-lv-hero') && !location.hash.startsWith(`#${r}`), MANG[mang], { timeout: 15000 }).catch(() => {});
        const o = await M.page.evaluate((cau) => [location.hash, document.body.textContent.includes(cau), !!document.querySelector('.bc-tc-ky')], AN);
        K.kiem(`${ten}: người xem gõ thẳng đường dẫn thì bị đưa về trang đầu, có báo`, o[0] && !o[0].startsWith(`#${MANG[mang]}`) && o[1] && !o[2], J(o));
        K.bang(`${ten}: không gọi máy chủ`, M.goi, []);
        const m = await menu(M);
        K.kiem(`${ten}: menu chỉ mất đúng mục đó`, !m.includes(MANG[mang]) && Object.values(MANG).filter((r) => r !== MANG[mang]).every((r) => m.includes(r)), J(m));
        await dong2(M, ten);
    };
    const biTuChoi = async (M, ds, ten) => {
        for (const [ham, a] of ds) K.bang(`${ten}: gọi thẳng ${ham} bị từ chối`, (await api(M.page, ham, a)).ma, 403);
        M.loi.length = 0;   // các lượt 403 vừa rồi là cố ý
    };
    /** Quản trị ẩn trong lúc người xem đang mở màn: đổi kỳ thì máy chủ từ chối, phải nói lý do. */
    const anKhiDangXem = async (mang, ds) => {
        const cac = [];
        for (const [duong, than] of ds) cac.push([await mo(K, { duong, chapNhan: [403] }), than, duong]);
        await datAn(mang, 1);
        for (const [M, than, duong] of cac) {
            await bamKy(M, -1);
            K.bang(`${duong}: mảng bị ẩn khi đang xem thì nói lý do, không mời thử lại, không để lại số cũ`, await doc(M, 'loi', than), { cau: [HONG, AN], nut: [], khac: 0 });
            await dong2(M, `${duong}, mảng bị ẩn khi đang xem`);
        }
    };
    const tc9 = await hoi(BAO_CAO, { ky: '2026-09', so: 'prev' }), soTien = lienSo(TC, '1121', '2026-09'), dt9 = await hoi(TONG, { ky: '2026-09', so: 'prev' }), so9 = await hoi(SO_TK, { tk: '1121', ky: '2026-09' });
    const [no131, no331] = [await hoi(SO_TK, { tk: '131', ky: '2026-09' }), await hoi(SO_TK, { tk: '331', ky: '2026-09' })];
    try {
        await anKhiDangXem('dong-tien', [[`${DT}?ky=2026-09`, '#dt-than'], [lienSo(DT, '1121', '2026-09'), '#so-than'], [`${DT}/khoan?k=supplier&chieu=out&ky=2026-09`, '#kt-than'],
            [soTien, '#so-than']]);
        for (const duong of [DT, lienSo(DT, '1121', '2026-09'), `${DT}/khoan?k=supplier&chieu=out&ky=2026-09`]) await biDuaVe(duong, 'dong-tien');
        const X = await mo(K, { duong: '#/phai-tra', doi: false });
        await X.page.waitForSelector('#pt-cash table');
        K.kiem('ẩn Dòng tiền: Phải trả & quỹ vẫn đủ số dư, không có đường dẫn sang Dòng tiền', !(await X.page.$('#bc-view a[href*="#/dong-tien"]')));
        await biTuChoi(X, [[TONG, {}], [KHOAN, { k: 'supplier', chieu: 'out' }], [SO_TIEN, { tk: '1121' }], [SO_TK, { tk: '1121' }]], 'ẩn Dòng tiền');
        await sang(X, `${TC}?ky=2026-09`);
        await doc(X, 'moHet', '#tc-than');
        K.bang('ẩn Dòng tiền: Báo cáo tài chính vẫn đủ, tài khoản tiền chỉ còn là chữ', await doc(X, 'canDoi'), choCanDoi(tc9, false, true, false));
        await sang(X, `${TC}?xem=tai-khoan&ky=2026-09`);
        K.bang('… ở danh sách tài khoản cũng vậy', await doc(X, 'taiKhoan'), choTaiKhoan(tc9, false, '', false));
        await X.page.click('#tk-assets tbody tr:first-child td:last-child');
        K.bang('… bấm vào không đi đâu', await duongNay(X), `${TC}?xem=tai-khoan&ky=2026-09`);
        await dong2(X, 'ẩn Dòng tiền, người xem');
        const L = await mo(K, { duong: soTien, chapNhan: [403] });
        K.bang('ẩn Dòng tiền: gõ thẳng đường dẫn sổ của tài khoản tiền thì nói lý do', await doc(L, 'loi', '#so-than'), { cau: [HONG, AN], nut: [], khac: 0 });
        await dong2(L, 'ẩn Dòng tiền, gõ thẳng đường dẫn sổ');
        const A = await mo(K, { vai: 'qt', duong: `${DT}?ky=2026-09` });
        K.bang('ẩn Dòng tiền: quản trị vẫn xem được đủ', await doc(A, 'dongTien'), choDongTien(dt9, false));
        await lam(A, () => A.page.click('#dt-tk a[data-sau="tk-1121"]'));
        K.bang('… cả trang trong', await doc(A, 'so'), choSo(so9, '1121', { hep: false }));
        await sang(A, `${TC}?ky=2026-09`);
        await doc(A, 'moHet', '#tc-than');
        K.bang('… và mở được tài khoản tiền từ bảng cân đối', await doc(A, 'canDoi'), choCanDoi(tc9, false, true));
        await dong2(A, 'ẩn Dòng tiền, quản trị');
        await datAn('dong-tien', 0);

        await anKhiDangXem('bao-cao-tai-chinh', [[`${TC}?xem=ket-qua&ky=2026-09`, '#tc-than'], [lienSo(TC, '131', '2026-09'), '#so-than']]);
        for (const duong of [TC, `${TC}?xem=tai-khoan&ky=2026-09`, lienSo(TC, '1121', '2026-09')]) await biDuaVe(duong, 'bao-cao-tai-chinh');
        const Y = await mo(K, { duong: `${DT}?ky=2026-09` });
        await biTuChoi(Y, [[BAO_CAO, {}], [SO_TK, { tk: '131' }], [SO_TK, { tk: '1121' }]], 'ẩn Báo cáo tài chính');
        K.bang('ẩn Báo cáo tài chính: Dòng tiền vẫn đủ', await doc(Y, 'dongTien'), choDongTien(dt9, false));
        await dong2(Y, 'ẩn Báo cáo tài chính, người xem');
        await datAn('dong-tien', 1);
        const Z = await mo(K, { duong: '#/phai-tra', doi: false });
        await Z.page.waitForSelector('#pt-cash table');
        K.kiem('ẩn cả hai: nhóm Tài chính trên menu cũng không còn', !(await Z.page.evaluate(() => document.getElementById('bc-sidebar').textContent)).includes('Tài chính'));
        await dong2(Z, 'ẩn cả hai');
        for (const mang of Object.keys(MANG)) await datAn(mang, 0);

        // Phải thu, Phải trả bị ẩn: sổ 131, 331 không còn đường dẫn sang đó
        for (const [mang, tk, d] of [['cong-no', '131', no131], ['phai-tra', '331', no331]]) {
            await datAn(mang, 1);
            const M = await mo(K, { duong: lienSo(TC, tk, '2026-09') });
            K.bang(`ẩn ${mang}: sổ ${tk} vẫn đủ, không có đường dẫn sang đó`, await doc(M, 'so'), choSo(d, tk, { hep: false, goc: TC, moMang: (m) => m !== mang }));
            await dong2(M, `ẩn ${mang}`);
            await datAn(mang, 0);
        }
    } finally {
        for (const mang of ['dong-tien', 'bao-cao-tai-chinh', 'cong-no', 'phai-tra']) await datAn(mang, 0);
    }
    const M = await mo(K, { duong: `${DT}?ky=2026-09` });
    K.bang('mở lại: người xem lại thấy đủ', await doc(M, 'dongTien'), choDongTien(dt9, false));
    const m = await menu(M);
    K.kiem('mở lại: menu có đủ hai mục', Object.values(MANG).every((r) => m.includes(r)), J(m));
    await dong2(M, 'mở lại');
    await dong2(Q, 'quản trị ẩn, mở mảng');
};

// ─── Chạy ────────────────────────────────────────────────────────────────────
const RIENG = ['an'];   // đổi cài đặt chung của hai máy chủ: chạy sau cùng, một mình
// Nhóm lâu chạy trước để bốn hàng xong cùng lúc. Sổ trống, sổ mới, sổ lệch: chỉ các nhóm có số khác đi.
const THU_TU = KIEU ? ['taichinh', 'tien', ...(KIEU === 'lech' ? ['khoan'] : []), 'rieng', 'kin'] : ['loi', 'bam', 'ky', 'giu', 'hinh', 'taichinh', 'sotk', 'so', 'tien', 'chuan', 'khoan', 'kin', 'an'];
const cacNhom = CHON.size ? THU_TU.concat(Object.keys(NHOM).filter((k) => !THU_TU.includes(k))).filter((k) => CHON.has(k)) : THU_TU;
const inSo = (K, giay) => console.log(`── ${K.ten} (${giay.toFixed(1)} giây)\n${K.dong.join('\n')}`);
async function chay(k) {
    const K = soKiem(k), t0 = Date.now();
    try { await NHOM[k](K); } catch (e) { K.kiem(`nhóm ${k} chạy hết`, false, e.stack || e); }
    inSo(K, (Date.now() - t0) / 1000);
}
nguon.ctx = await trinhDuyet.newContext();
await chanChung(nguon.ctx);
nguon.page = await nguon.ctx.newPage();
await nguon.page.goto(`${quanTri}/bc${DT}`, { timeout: 60000 });   // hai lần mở này tải sẵn tệp tĩnh của cả hai địa chỉ
await nguon.page.goto(`${nguoiXem}/bc${DT}`, { timeout: 60000 });
const hang = cacNhom.filter((k) => !RIENG.includes(k));
await Promise.all(Array.from({ length: SONG }, async () => { while (hang.length) await chay(hang.shift()); }));
for (const k of cacNhom.filter((x) => RIENG.includes(x))) await chay(k);
await trinhDuyet.close();
console.log(`${dat} đạt, ${truot} trượt`);
process.exit(truot ? 1 : 0);

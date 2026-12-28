// Công nợ TỪNG khách (#/cong-no) và TỪNG nhà cung cấp (#/phai-tra): danh sách có lọc, có tìm; trang của một người (?khach=<mã>,
// ?ncc=<mã>); sổ chi tiết công nợ.
//
// Chỗ đang xem — chữ tìm, sắp xếp, trang của từng bảng, vị trí cuộn, kỳ của sổ — nằm trong history.state của đúng mục lịch sử đó: Quay lại,
// F5 và Làm mới đều về chỗ cũ, còn mở từ menu là một mục mới nên mọi thứ về mặc định. Kênh và bộ lọc nằm trên đường dẫn.

import * as api from '../lib/api.js';
import { fill, on } from '../lib/dom.js';
import { debounce, escapeHtml, fmtDate, fmtMoney, fmtMoneyFull, fmtNum, fmtPct, isoOf } from '../lib/format.js';
import { CHUA_CAP_NHAT, HET_PHIEN, doiLoi, loiMayChu, nutLoi } from '../lib/loi.js';
import { reload } from '../lib/router.js';
import { bindTabs, tabs } from './tabs.js';
import { dataTable } from './data-table.js';
import { emptyState } from './empty-state.js';
import { kpiGrid } from './kpi-grid.js';
import { skeleton, skeletonGrid } from './skeleton.js';
import { statCard } from './stat-card.js';

const KENH = { npp: 'NPP', mt: 'MT', dulich: 'Du lịch', showroom: 'Showroom', khac: 'Khác' };
const GACH = '<span class="bc-muted">–</span>';

const tron = (v) => Math.sign(v) * Math.round(Math.abs(v)) || 0;   // -501,5 và 501,5 tròn như nhau; || 0: -0,3 đồng không thành "-0"
const du = (v) => fmtNum(tron(v));
const dong = (v) => fmtMoneyFull(tron(v));
const gon = (v) => `<span title="${dong(v)}">${fmtMoney(tron(v))}</span>`;
const co = (v) => Math.abs(v) > 0.5;       // lệch dưới một đồng thì coi như không có, như máy chủ
const quaHan = (v) => v > 0.5;
const oTien = (v) => (co(v) ? gon(v) : GACH);
const doNeuQua = (v, chu) => (quaHan(v) ? `<b class="bc-txt-danger">${chu}</b>` : chu);
const oNgay = (n) => (n > 0 ? `${fmtNum(n)} ngày` : GACH);
const cong = (rows, lay) => rows.reduce((s, r) => s + (lay(r) || 0), 0);
const boDau = (s) => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd').toLowerCase()
    .replace(/\s+/g, ' ').trim();
const bamThuong = (e) => !(e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey);
const lien = (m, ma) => `#${m.route}?${m.khoa}=${encodeURIComponent(ma)}`;
const nhan = (chu, mau) => `<span class="bc-badge bc-badge-${mau}">${chu}</span>`;
const phu = (...cac) => { const c = cac.filter(Boolean).join(' '); return c ? `<div class="bc-cn-phu">${c}</div>` : ''; };

/** Chỗ đang xem của trang đang mở (goc: khối của trang đó). cu: bản đã lưu, trang vừa mở thì rỗng. */
function choXem(goc) {
    const cu = { ...history.state?.bcCn }, cho = { ...cu };
    // daCuon: chỗ đã đưa người xem tới. Khung đang giữ chỗ (lib/cho-cuon.js) là đã đưa về đó rồi; tab mở từ trước lần cập nhật thì chưa.
    let hash = location.hash, daCuon = document.querySelector('.bc-giu-cho') ? cu.y : null, theoDoi = false;
    /** Lùi, tiến giữa hai mục lịch sử cùng một đường dẫn: không có hashchange nên phải tự vẽ lại. */
    const ngheLui = () => {
        if (!goc.isConnected) window.removeEventListener('popstate', ngheLui);
        else if (location.hash === hash && JSON.stringify(history.state?.bcCn || {}) !== JSON.stringify(cho)) reload();
    };
    window.addEventListener('popstate', ngheLui);
    /** Lưu thêm; có url thì đổi luôn đường dẫn mà không vẽ lại màn. */
    const luu = (them, url) => {
        Object.assign(cho, them);
        if (!goc.isConnected || location.hash !== hash) return;   // đã sang trang khác: history.state là của trang đó
        try { history.replaceState({ ...history.state, bcCn: cho }, '', url || hash); } catch { /* Safari: quá 100 lần trong 30 giây */ }
        hash = location.hash;
    };
    /** Cất chỗ đang cuộn tới; chưa cuộn đi đâu thì thôi, khỏi ghi lại lịch sử trình duyệt ở mỗi cái bấm. */
    const luuCho = () => {
        const y = Math.round(window.scrollY);
        // Phần sổ hỏng nên trang ngắn, không tới được chỗ cũ, người xem còn đứng ở cuối trang: vẫn nhớ chỗ cũ
        const conThieu = cho.y === cu.y && y < cu.y && y + window.innerHeight > document.documentElement.scrollHeight - 2;
        if (y !== (cho.y || 0) && !conThieu) luu({ y });
    };
    const luuCuon = debounce(luuCho, 200);
    const nghe = () => { if (goc.isConnected) luuCuon(); else window.removeEventListener('scroll', nghe); };
    /** Bấm gì (Làm mới, một mục menu) ngay khi vừa cuộn: cất chỗ luôn, không đợi. */
    const ngheBam = () => { if (goc.isConnected) luuCho(); else document.removeEventListener('click', ngheBam, true); };
    /** Gọi khi đã vẽ xong: cuộn về chỗ cũ. Gọi lại khi trang dài thêm (sổ tải xong). Người xem đã tự cuộn trong lúc chờ thì thôi, cất chỗ đó; ep: cuộn luôn. */
    const veCho = ({ ep } = {}) => {
        if (cu.y && (ep || daCuon === null || Math.abs(window.scrollY - daCuon) < 2)) { window.scrollTo(0, cu.y); daCuon = window.scrollY; } else luuCho();
        if (theoDoi) return;
        theoDoi = true;
        window.addEventListener('scroll', nghe, { passive: true });
        document.addEventListener('click', ngheBam, true);
    };
    /** Sang trang của một người (them: thứ cần nhớ thêm). Đánh dấu mục lịch sử mới để nút "←" ở đó quay về đúng danh sách này. */
    const mo = (href, them) => {
        luu({ y: Math.round(window.scrollY), ...them });
        location.hash = href;
        try { history.replaceState({ bcCnVe: true }, ''); } catch { /* như trên */ }
    };
    return { cu, luu, veCho, mo };
}

// ─── Danh sách ─────────────────────────────────────────────────────────────

/**
 * Nút kênh, hàng lọc, ô tìm, mỗi kênh một khối bảng.
 * m: { route, khoa: tham số mở trang một người, ma(r), ten(r), tim(r): các chữ tìm được, goiY: chữ mờ trong ô tìm,
 *      kenh: [{key, label}] | null (không chia kênh), khoi(kênh, lọc, bảng, rows, còn nguyên) → HTML một khối, vang: vì sao tìm không thấy,
 *      loc: [{key, label, rows, sap: cột xếp đầu, bang: bảng khác cột thì nhớ sắp xếp riêng, cot(rows), tong(rows, kênh | null khi
 *             đang tìm), tomTat(rows, còn nguyên), trong}] — cái đầu là mặc định }
 * → { mo(mã), veCho() }
 */
function danhSach(el, m, query) {
    const cho = choXem(el), macDinh = m.loc[0], cacKenh = m.kenh || [{ key: '' }];
    const ui = {
        kenh: cacKenh.some((k) => k.key === query.kenh) ? query.kenh : '',
        loc: m.loc.find((l) => l.key === query.loc) || macDinh,
        q: cho.cu.q || '', bang: { ...cho.cu.bang },
    };
    const mo = (ma) => cho.mo(lien(m, ma), { vua: ma });
    /** Quay lại từ trang của một người: con trỏ bàn phím đứng lại ở tên người đó, nếu đang thấy trên màn. Mới mở mà đường dẫn đã chọn sẵn kênh, bộ
     *  lọc (bấm từ màn Phải trả, hay ai đó gửi cho): xuống thẳng danh sách. */
    const veCho = () => {
        cho.veCho();
        if (!history.state?.bcCn && (ui.kenh || ui.loc !== macDinh)) el.scrollIntoView();
        if (!cho.cu.vua) return;
        [...document.querySelectorAll('a[data-cn-ma]')].find((a) => {
            const o = a.getBoundingClientRect();
            return a.dataset.cnMa === cho.cu.vua && o.bottom > 0 && o.top < window.innerHeight;
        })?.focus({ preventScroll: true });
        cho.luu({ vua: undefined });
    };
    const cua = (loc, kenh) => (kenh ? loc.rows.filter((r) => r.channel === kenh) : loc.rows);
    const chuTim = new Map();
    const khop = (r, q) => {
        if (!chuTim.has(r)) chuTim.set(r, m.tim(r).map(boDau).join('\n'));
        return chuTim.get(r).includes(q);
    };

    el.innerHTML = `<div class="bc-card bc-cn-chon">
            ${m.kenh ? tabs([{ key: '', label: 'Tất cả', count: 0 }, ...m.kenh.map((k) => ({ ...k, count: 0 }))], ui.kenh, 'cn-kenh') : ''}
            ${tabs(m.loc.map((l) => ({ key: l.key, label: l.label, count: 0 })), ui.loc.key, 'cn-loc')}
            <input type="search" class="bc-input bc-cn-tim" autocomplete="off" placeholder="${m.goiY}" aria-label="${m.goiY}" value="${escapeHtml(ui.q)}">
            <div class="bc-cn-meo">Bấm vào tên để xem chi tiết.<span class="bc-cn-vuot"> Vuốt ngang bảng để xem tuổi nợ.</span></div>
        </div>
        <div class="bc-cn-ds"></div>`;
    const ds = el.querySelector('.bc-cn-ds'), oTim = el.querySelector('.bc-cn-tim');
    Object.entries({ 'cn-kenh': 'Kênh', 'cn-loc': 'Lọc theo' }).forEach(([k, ten]) => el.querySelector(`[data-tabs="${k}"]`)?.setAttribute('aria-label', ten));

    const demLai = (bar, dem) => el.querySelectorAll(`[data-tabs="${bar}"] [data-tab-key]`).forEach((b) => {
        b.querySelector('.bc-tab-count').textContent = fmtNum(dem(b.dataset.tabKey));
    });
    const bang = (k, rows, nguyen) => {
        const { loc } = ui, khoa = `${k.key}${loc.bang || ''}`, st = ui.bang[khoa] || {};
        return dataTable({
            rows, columns: loc.cot(rows), totalRow: loc.tong(rows, nguyen ? k : null), cls: 'bc-cn-bang', scrollButtons: false,
            sortKey: st.sortKey || loc.sap, sortDir: st.sortDir, page: st.page,
            onRowClick: (r, e) => (!e || bamThuong(e) ? mo(m.ma(r)) : window.open(lien(m, m.ma(r)))),   // Ctrl + bấm: tab mới, như bấm vào tên
            onChange: (moi) => { ui.bang[khoa] = moi; cho.luu({ bang: ui.bang }); },
        });
    };
    // Tìm mà không thấy: người đó có thể đang ở mục lọc / kênh khác.
    const trong = (q) => {
        if (!q) return emptyState({ title: ui.loc.trong });
        const o = m.loc.map((l) => [l, l.rows.find((r) => khop(r, q))]).find(([, r]) => r);
        return emptyState({ icon: '🔍', title: `Không có ai khớp “${ui.q.trim()}”`,
            message: o ? `Có ở mục ${o[0].label}${m.kenh ? `, kênh ${KENH[o[1].channel]}` : ''}.` : m.vang });
    };
    const ve = () => {
        const { loc, kenh } = ui, q = boDau(ui.q), nguyen = !q && loc === macDinh;
        demLai('cn-kenh', (k) => cua(loc, k).length);
        demLai('cn-loc', (k) => cua(m.loc.find((l) => l.key === k), kenh).length);
        const khoi = cacKenh.filter((k) => !kenh || k.key === kenh)
            .map((k) => [k, cua(loc, k.key).filter((r) => !q || khop(r, q))]).filter(([, rows]) => rows.length);
        const tatCa = [].concat(...khoi.map(([, rows]) => rows));
        ds.innerHTML = !khoi.length ? `<div class="bc-card">${trong(q)}</div>`
            : (khoi.length > 1 ? `<div class="bc-cn-tom">${loc.tomTat(tatCa, !q)}</div>` : '')
                + `<div class="${loc.bang ? 'bc-cn-hai' : ''}">${khoi.map(([k, rows]) => m.khoi(k, loc, bang(k, rows, nguyen), rows, nguyen)).join('')}</div>`;
    };
    /** Đổi kênh / lọc / chữ tìm. veDau: danh sách đã khác thì các bảng về trang 1, giữ cột đang sắp xếp. */
    const doi = (veDau) => {
        if (veDau) Object.keys(ui.bang).forEach((k) => { ui.bang[k] = { ...ui.bang[k], page: 0 }; });
        ve();
        const p = [ui.kenh && `kenh=${ui.kenh}`, ui.loc !== macDinh && `loc=${ui.loc.key}`].filter(Boolean).join('&');
        cho.luu({ q: ui.q, bang: ui.bang }, `#${m.route}${p ? `?${p}` : ''}`);
    };
    bindTabs(el, 'cn-kenh', (k) => { ui.kenh = k; doi(); });
    bindTabs(el, 'cn-loc', (k) => { ui.loc = m.loc.find((l) => l.key === k); doi(true); });
    const tim = debounce(() => { if (el.isConnected && oTim.value !== ui.q) { ui.q = oTim.value; doi(true); } }, 150);
    oTim.addEventListener('input', tim);
    batLien(el, mo);
    ve();
    return { mo, veCho };
}

/** Bấm vào tên: mở trong tab này và nhớ chỗ đang xem. Ctrl, nút giữa… thì để trình duyệt mở tab mới. */
export function batLien(el, mo) {
    on(el, 'click', 'a[data-cn-ma]', (e, a) => { if (bamThuong(e)) { e.preventDefault(); mo(a.dataset.cnMa); } });
}

const lienTen = (m, ma, ten) => `<a href="${escapeHtml(lien(m, ma))}" data-cn-ma="${escapeHtml(ma)}">${escapeHtml(ten)}</a>`;

/** Tên nào có từ hai người trở lên → dòng của họ ghi thêm mã. */
function tenTrung(rows, m) {
    const thay = new Map();
    rows.forEach((r) => { const t = boDau(m.ten(r)); thay.set(t, (thay.get(t) || new Set()).add(m.ma(r))); });
    return (r) => (thay.get(boDau(m.ten(r))).size > 1 ? escapeHtml(m.ma(r)) : '');
}

/** Các cột tuổi nợ. Nhãn dài xuống dòng ở dấu cách cho cột hẹp lại. */
const cotTuoi = (d) => d.meta.buckets.map((b) => ({ key: b.key, label: b.label.replace(' ', '\n'),
    sortValue: (r) => r.buckets[b.key] || 0, render: (r) => oTien(r.buckets[b.key]) }));
const tongTuoi = (d, lay) => Object.fromEntries(d.meta.buckets.map((b) => [b.key, oTien(lay(b.key))]));

/** Quá hạn ròng: của nhà cung cấp có thể âm (trả trước lấn hết phần quá hạn), vẫn ghi ra để cả cột cộng đúng dòng cộng. */
const oQuaHan = (v) => (co(v) ? doNeuQua(v, gon(v)) : GACH);
const cotQuaHan = [
    { key: 'overdue', label: 'Quá hạn', render: (r) => oQuaHan(r.overdue) },
    { key: 'max_days', label: 'Quá hạn\nxa nhất', render: (r) => oNgay(r.max_days) },
];

const KHACH = {
    route: '/cong-no', khoa: 'khach', ma: (r) => r.customer_id, ten: (r) => r.customer,
    goi: 'bc.api.cn_ct.get_customer', goiSo: 'bc.api.cn_ct.get_customer_ledger', thamSo: 'customer', them: { v: 2 },
    ve: 'Phải thu', man: 'Công nợ khách hàng', tang: 'debit', giam: 'credit', nhanCon: 'Còn nợ', soDu: (d) => d.gl_balance,
    am: 'Số âm: khách đang trả trước.', truoc: (v) => (v < 0 ? `khách đang trả trước ${dong(-v)}` : `khách nợ ${dong(v)}`),
    loai: { opening: 'Số dư đầu', invoice: 'Hoá đơn', return: 'Trả hàng', payment: 'Khách trả tiền', refund: 'Trả lại tiền khách', entry: 'Bút toán' },
};
const NCC = {
    route: '/phai-tra', khoa: 'ncc', ma: (r) => r.supplier_id, ten: (r) => r.supplier,
    goi: 'bc.api.cn_ct.get_supplier', goiSo: 'bc.api.cn_ct.get_supplier_ledger', thamSo: 'supplier',
    ve: 'Phải trả & quỹ', man: 'Công nợ nhà cung cấp', tang: 'credit', giam: 'debit', nhanCon: 'Còn phải trả', soDu: (d) => d.outstanding,
    am: 'Số âm: mình đang trả trước.', truoc: (v) => (v < 0 ? `mình đang trả trước ${dong(-v)}` : `còn phải trả ${dong(v)}`),
    loai: { opening: 'Số dư đầu', invoice: 'Hoá đơn mua', return: 'Trả hàng', payment: 'Trả tiền', refund: 'Nhận lại tiền', entry: 'Bút toán' },
};

/** Công nợ từng khách, nhóm theo kênh. d: get_receivables(detail=1). Máy chủ bản cũ (không có customers) → báo, trả null. */
export function dsKhach(el, d, query) {
    if (!d.customers) { el.innerHTML = `<div class="bc-card">${emptyState({ icon: '⏳', title: CHUA_CAP_NHAT })}</div>`; return null; }
    const tatCa = [...d.customers, ...d.advances], maTrung = tenTrung(tatCa, KHACH);
    const soKenh = Object.fromEntries(d.channels.map((c) => [c.key, c]));
    const kenh = Object.keys(KENH).filter((k) => tatCa.some((r) => r.channel === k)).map((k) => ({ key: k, label: KENH[k] }));
    const daNgung = (r) => r.closed && nhan('đã ngừng', 'muted');

    const cotNo = (rows) => {
        const cot = [
            { key: 'customer', label: 'Khách hàng', align: 'left', chieuDau: 'asc', render: (r) => lienTen(KHACH, r.customer_id, r.customer)
                + phu(maTrung(r), escapeHtml(r.chain), daNgung(r), r.over_limit && nhan('vượt hạn mức', 'danger')) },
            { key: 'receivable', label: 'Phải thu', render: (r) => gon(r.receivable) },
            ...cotQuaHan, ...cotTuoi(d),
        ];
        if (rows.some((r) => r.credit_limit)) {
            cot.push({ key: 'credit_limit', label: 'Hạn mức', trongCuoi: true, render: (r) => (r.credit_limit ? gon(r.credit_limit) : GACH) });
        }
        return cot;
    };
    // Không lọc, không tìm thì lấy thẳng số của kênh: dòng cộng luôn bằng dòng kênh đó ở bảng tuổi nợ.
    const tongNo = (rows, k) => {
        const c = k && soKenh[k.key], tong = (khoa) => (c ? c[khoa] : cong(rows, (r) => r[khoa]));
        return { customer: `Cộng ${fmtNum(rows.length)} khách`, receivable: gon(tong('receivable')), overdue: oTien(tong('overdue')),
            ...tongTuoi(d, (b) => (c ? c.buckets[b] : cong(rows, (r) => r.buckets[b]))) };
    };
    const no = (key, label, trong, chon) => ({
        key, label, trong, rows: d.customers.filter(chon), sap: 'receivable', cot: cotNo, tong: tongNo,
        tomTat: (rows) => `<b>${fmtNum(rows.length)} khách</b> · phải thu <b>${gon(cong(rows, (r) => r.receivable))}</b>
            · quá hạn ${doNeuQua(cong(rows, (r) => r.overdue), gon(cong(rows, (r) => r.overdue)))}`,
    });
    const loc = [
        no('dang-no', 'Đang nợ', 'Không có khách nào đang nợ', () => true),
        no('qua-han', 'Quá hạn', 'Không có khách quá hạn', (r) => quaHan(r.overdue)),
        { key: 'tra-truoc', label: 'Trả trước', trong: 'Không có khách trả trước', rows: d.advances, sap: 'amount', bang: ':tt',
            cot: () => [
                { key: 'customer', label: 'Khách hàng', align: 'left', chieuDau: 'asc',
                    render: (r) => lienTen(KHACH, r.customer_id, r.customer) + phu(maTrung(r), escapeHtml(r.chain), daNgung(r)) },
                { key: 'amount', label: 'Khách trả trước', render: (r) => gon(r.amount) },
            ],
            tong: (rows) => ({ customer: `Cộng ${fmtNum(rows.length)} khách`, amount: gon(cong(rows, (r) => r.amount)) }),
            tomTat: (rows, nguyen) => `<b>${fmtNum(rows.length)} khách</b> trả trước <b>${gon(nguyen ? d.kpis.advances : cong(rows, (r) => r.amount))}</b>` },
    ];
    if (d.customers.some((r) => r.over_limit)) loc.push(no('vuot-han-muc', 'Vượt hạn mức', 'Không có khách vượt hạn mức', (r) => r.over_limit));

    /** Số ở đầu khối là số của những khách đang liệt kê: đang lọc, đang tìm thì không phải số của cả kênh. */
    const dau = (k, l, rows, nguyen) => {
        const ca = nguyen && soKenh[k.key];
        if (l.bang) return `<span>${fmtNum(rows.length)} khách</span>`;
        const no = ca ? ca.receivable : cong(rows, (r) => r.receivable), qua = ca ? ca.overdue : cong(rows, (r) => r.overdue);
        return `<span>Phải thu <b>${gon(no)}</b></span>
            <span>Quá hạn ${doNeuQua(qua, gon(qua))}${no > 0.5 ? ` (${fmtPct(qua / no * 100)})` : ''}</span>
            <span>${ca ? `<b>${fmtNum(ca.overdue_customers)}</b>/${fmtNum(ca.customers)} khách quá hạn` : `${fmtNum(rows.length)} khách`}</span>`;
    };
    return danhSach(el, { ...KHACH, kenh, loc, goiY: 'Tìm tên khách, mã, chuỗi…', tim: (r) => [r.customer, r.customer_id, r.chain],
        vang: 'Khách không nợ, cũng không trả trước thì không có trong danh sách này.',
        khoi: (k, l, bang, rows, nguyen) => `<div class="bc-card bc-cn-khoi" data-kenh="${k.key}">
            <div class="bc-cn-dau"><div class="bc-card-title">${escapeHtml(k.label)}</div><div class="bc-cn-dau-so">${dau(k, l, rows, nguyen)}</div></div>
            ${bang}
            ${k.key === 'mt' && d.chains && !l.bang ? `<div class="bc-cn-ghi">Nợ siêu thị là số dư sổ cái. Khách ở nhóm ${escapeHtml(d.meta.mt.group)} thì hoá đơn nào còn nợ
                lấy theo bảng kê thanh toán đã nạp, hạn trả theo số ngày Kế toán khai cho từng khách. Chưa rõ hạn là hoá đơn chưa khai hạn và phần sổ cái cao
                hơn bảng kê.</div>` : ''}</div>`,
    }, query);
}

/** Mười khách quá hạn nhiều nhất, là mười khách đầu của top_overdue, kèm mã để tên là đường dẫn mở trang của khách. */
export function topQuaHan(d) {
    return d.customers.filter((r) => quaHan(r.overdue))
        .sort((a, b) => b.overdue - a.overdue || b.receivable - a.receivable).slice(0, 10)
        .map((r) => ({ ...r, channel: KENH[r.channel], unknown: r.buckets.unknown }));
}
export const tenKhach = (r) => lienTen(KHACH, r.customer_id, r.customer);
/** Mười nhà cung cấp phải trả nhiều nhất, lấy từ chính danh sách để hai bảng trên một màn không nói hai số quá hạn khác nhau. */
export const topNcc = (d) => d.suppliers.filter((r) => r.outstanding > 0).slice(0, 10).map((r) => ({ ...r, days_overdue: r.max_days }));
export const tenNcc = (r) => lienTen(NCC, r.supplier_id, r.supplier);

/** Công nợ từng nhà cung cấp. d: get_payables(detail=1); moPhaiThu: người xem mở được mảng Phải thu. */
export function dsNcc(el, d, query, moPhaiThu) {
    if (!d.suppliers) { el.innerHTML = `<div class="bc-card">${emptyState({ icon: '⏳', title: CHUA_CAP_NHAT })}</div>`; return null; }
    const { ap } = d, maTrung = tenTrung(d.suppliers, NCC);
    const loc = (key, label, trong, chon) => ({
        key, label, trong, rows: d.suppliers.filter(chon), sap: 'outstanding',
        cot: () => [
            { key: 'supplier', label: 'Nhà cung cấp', align: 'left', chieuDau: 'asc', render: (r) => lienTen(NCC, r.supplier_id, r.supplier)
                + phu(maTrung(r), r.closed && nhan('đã ngừng', 'muted')) },
            { key: 'outstanding', label: 'Phải trả', render: (r) => gon(r.outstanding) },
            ...cotQuaHan, ...cotTuoi(d),
        ],
        tong: (rows, k) => ({ supplier: `Cộng ${fmtNum(rows.length)} nhà cung cấp`,
            outstanding: gon(k ? ap.total : cong(rows, (r) => r.outstanding)), overdue: oTien(k ? ap.overdue : cong(rows, (r) => r.overdue)),
            ...tongTuoi(d, (b) => (k ? ap.buckets[b] : cong(rows, (r) => r.buckets[b]))) }),
    });
    const coAm = d.suppliers.some((r) => d.meta.buckets.some((b) => r.buckets[b.key] < -0.5));
    return danhSach(el, { ...NCC, kenh: null, goiY: 'Tìm tên nhà cung cấp, mã…', tim: (r) => [r.supplier, r.supplier_id],
        vang: 'Nhà cung cấp không còn chứng từ nào chưa tất toán thì không có trong danh sách này.',
        loc: [loc('tat-ca', 'Tất cả', 'Không có công nợ phải trả', () => true),
            loc('qua-han', 'Quá hạn', 'Không có khoản quá hạn', (r) => quaHan(r.overdue)),
            loc('tra-truoc', 'Trả trước', 'Không có nhà cung cấp nào mình trả trước', (r) => r.outstanding < -0.5)],
        khoi: (k, l, bang) => `<div class="bc-card bc-cn-khoi">${bang}
            ${coAm ? `<div class="bc-cn-ghi">Phải trả ghi số âm là mình đang trả trước. Tiền trả trước và hàng trả lại chưa trừ vào hoá đơn nào được
                xếp theo ngày chứng từ, nên một ô tuổi nợ có thể âm và tổng quá hạn đã trừ khoản đó.</div>` : ''}
            ${moPhaiThu ? '<div class="bc-cn-ghi">Khách hàng đã trả tiền trước: xem ở <a href="#/cong-no?loc=tra-truoc">Phải thu, mục Trả trước</a>.</div>' : ''}</div>`,
    }, query);
}

// ─── Trang của một người ───────────────────────────────────────────────────

const hep = () => window.matchMedia('(max-width: 1199px)').matches;

/** Cột "Quá hạn" của hoá đơn: số ngày so với hạn, ≤ 0 là chưa quá hạn, null là chưa có hạn. */
function oHan(n) {
    if (n === null || n === undefined) return GACH;
    if (n > 0) return `<b class="bc-txt-danger">${fmtNum(n)} ngày</b>`;
    return n ? `<span class="bc-cn-mo">còn ${fmtNum(-n)} ngày</span>` : 'hạn hôm nay';
}

/**
 * Bảng hoá đơn / chứng từ còn lại. Màn hẹp chỉ có ba cột, thấy đủ mà không phải cuộn ngang: ngày nằm dưới số chứng từ, hạn dưới số ngày quá hạn, tổng
 * (cùng đã trả, trả hàng) dưới số còn lại. them: [khoá, nhãn] các cột tiền nữa; tong: { so: chữ đầu dòng cộng, con, tong, …them } — số.
 * khong: khoản này không phải hoá đơn (dòng cộng: có khoản như vậy), số còn lại không so được với tổng hoá đơn.
 */
function bangChungTu(rows, { ten, nhanTen, nhanCon, nhanTong, them = [], tong, cho }) {
    const nho = hep(), st = cho.cu.hd || {}, chuaKhai = '<span class="bc-cn-mo">chưa khai hạn</span>';
    const tienPhu = (r) => [...(!r.khong && co(r.con - r.tong) ? [['tong', 'tổng']] : []), ...them].filter(([k]) => co(r[k] || 0))
        .map(([k, nhanCot]) => phu(`${nhanCot.toLowerCase()} ${du(r[k])}`)).join('');
    const con = (r) => `<b>${du(r.con)}</b>${nho ? tienPhu(r) : ''}`;
    const tien = ([key, label]) => ({ key, label, trongCuoi: true, render: (r) => (co(r[key] || 0) ? du(r[key]) : GACH) });
    const cotCon = { key: 'con', label: nhanCon, render: con };
    const cotTen = { key: 'so', label: nhanTen, align: 'left', render: (r) => ten(r, nho) };
    const cotQua = { key: 'qua', label: 'Quá hạn', trongCuoi: true,
        render: (r) => oHan(r.qua) + (nho ? phu(r.han ? `hạn ${fmtDate(r.han)}` : !r.khong && chuaKhai) : '') };
    const columns = nho ? [cotTen, cotCon, cotQua] : [cotTen,
        { key: 'ngay', label: 'Ngày', trongCuoi: true, render: (r) => (r.ngay ? fmtDate(r.ngay) : GACH) },
        { key: 'han', label: 'Hạn', trongCuoi: true, render: (r) => (r.han ? fmtDate(r.han) : r.khong ? GACH : chuaKhai) },
        cotQua, ...[['tong', nhanTong], ...them].map(tien), cotCon];
    const cuoi = { so: tong.so, con: con(tong) };
    ['tong', ...them.map(([k]) => k)].forEach((k) => { if (k in tong) cuoi[k] = du(tong[k]); });
    return dataTable({ rows, columns, totalRow: cuoi, sortKey: st.sortKey || 'qua', sortDir: st.sortDir, page: st.page, cls: 'bc-cn-hd',
        scrollButtons: false, onChange: (moi) => cho.luu({ hd: moi }) });
}

function thanKhach(d, cho) {
    const theoKe = d.meta.basis === 'statement', han = d.credit_limit, vuot = d.over_limit ? d.gl_balance - han : 0;
    const cu = theoKe && d.statement === undefined;   // máy chủ bản cũ: nợ của khách siêu thị còn là số trên bảng kê
    // Sổ cái so với bảng kê của chuỗi, cả hai kể cả chứng từ ghi ngày sau hôm nay: đúng phần đã vào Chưa rõ hạn hay đã bớt ở các hoá đơn. Dưới
    // một nghìn đồng là số lẻ do làm tròn.
    const soKe = theoKe && !cu, lech = soKe ? d.gl_balance - d.statement_open : 0, cao = lech >= 1000, thap = lech <= -1000;
    const hon = d.above || 0;
    const the = [
        d.advance > 0.5 ? statCard({ label: 'Khách đang trả trước', icon: '💳', tone: 'success', value: dong(d.advance) })
            : statCard({ label: 'Còn phải thu', icon: '💳', value: dong(d.receivable) }),
        statCard({ label: 'Quá hạn', icon: '⏰', tone: quaHan(d.overdue) ? 'danger' : '', value: dong(d.overdue),
            rows: [d.max_days > 0 && ['Xa nhất', `${fmtNum(d.max_days)} ngày`],
                soKe && d.statement_overdue - d.overdue >= 1000 && ['Theo bảng kê', dong(d.statement_overdue)]].filter(Boolean) }),
        statCard({ label: 'Chưa rõ hạn', icon: '❔', value: dong(d.unknown),
            rows: theoKe ? [['Hoá đơn chưa khai hạn', d.unknown - hon], ['Sổ cái cao hơn bảng kê', hon]].filter(([, v]) => quaHan(v)).map(([ten, v]) => [ten, dong(v)])
                : quaHan(d.unknown) ? [['Không gắn được hoá đơn', '']] : [] }),
        statCard({ label: 'Hạn mức', icon: '🚦', tone: d.over_limit ? 'danger' : '', value: han ? dong(han) : 'Chưa đặt',
            rows: vuot > 0.5 ? [['Đang vượt', `<span class="bc-txt-danger">${dong(vuot)}</span>`]]
                : han ? [['Đã dùng', fmtPct(Math.max(d.gl_balance, 0) / han * 100)]] : [] }),
    ];
    const ghi = [];
    if (cu) ghi.push(`Nợ của khách này tính theo bảng kê thanh toán của chuỗi. Số dư trên sổ cái: <b>${dong(d.gl_balance)}</b>.`);
    if (soKe) {
        ghi.push(`Nợ là số dư sổ cái. Tính từ bảng kê thanh toán đã nạp, như mục Kênh MT của app Kế toán, thì còn nợ
            <b>${dong(d.statement)}</b>, ${cao || thap ? `sổ cái ${cao ? 'cao' : 'thấp'} hơn <b>${dong(Math.abs(lech))}</b>` : 'khớp với sổ cái'}${
            co(d.gl_later) ? ` (sổ cái ${d.gl_later < 0 ? 'đã trừ' : 'gồm cả'} <b>${dong(Math.abs(d.gl_later))}</b> ghi ngày sau hôm nay)` : ''}.${
            cao ? ` Có thể do chuỗi đã trả mà bút toán chưa duyệt, nợ cũ hoặc nợ đầu kỳ không có trong bảng kê, hoặc tiền trả cho khách này ghi vào khách khác
                cùng chuỗi.`
                : thap ? ` Có thể do tiền đã ghi sổ mà bảng kê chưa nạp hoặc chưa khớp được hoá đơn, tiền chuỗi báo đã trả còn chờ Kế toán xác nhận, chiết
                khấu, phí chuỗi trừ, hàng trả lại chưa gắn hoá đơn hoặc thuộc hoá đơn đã trả đủ, hoặc tiền của khách khác cùng chuỗi ghi vào khách này.` : ''}`);
        if ((cao || thap) && d.profile.chain) ghi.push(`Xem từng khoản lệch của cả chuỗi: app Kế toán, mục Kênh MT, mở ${escapeHtml(d.profile.chain)}, bấm Vì sao lệch.`);
        if (quaHan(d.unknown - hon)) ghi.push(`Hoá đơn chưa khai hạn thì chưa tính là quá hạn. Khai số ngày ở app Kế toán: mục Kênh MT, mở chuỗi, Công nợ đến hạn, bấm Khai hạn
            thanh toán.`);
    }
    if (d.meta.mt_error) ghi.push(`Không đọc được bảng kê của chuỗi nên hạn trả và quá hạn ở trang này đang tính như các kênh khác, có thể khác ngày thường.`);
    if (co(d.unallocated)) {   // máy chủ đã trừ tiền trả lại khách: âm là trả lại nhiều hơn khách trả
        const [chu, oTraTruoc, oConNo] = d.unallocated > 0
            ? ['Tiền khách đã trả mà chưa gắn vào hoá đơn nào', 'đã tính vào số trả trước', 'đã trừ vào số còn phải thu']
            : ['Tiền trả lại khách nhiều hơn tiền khách trả, tính trên các phiếu chưa gắn hoá đơn', 'đã trừ vào số trả trước', 'đã cộng vào số còn phải thu'];
        ghi.push(`${chu}: <b>${dong(Math.abs(d.unallocated))}</b>${cu ? '' : `, ${d.advance > 0.5 ? oTraTruoc : oConNo} ở trên`}.`);
    }
    // khong: tên của khoản nợ không có hoá đơn nào ứng với
    const rows = d.bills.map((b) => ({ so: b.name, khong: b.ledger_only ? b.name : '', ngay: b.posting_date, han: b.due_date, qua: b.days,
        tong: b.total, con: b.owed, tra: b.paid, lai: b.returned }));
    if (!theoKe && quaHan(d.unknown)) {
        rows.push({ so: '', khong: 'Nợ không gắn được hoá đơn', ngay: null, han: null, qua: null, tong: null, con: d.unknown });
    }
    const khong = rows.some((r) => r.khong);
    const luatHan = ' Hạn trả = ngày hoá đơn + số ngày Kế toán khai cho khách, chưa khai thì theo hạn trên hoá đơn nếu sau ngày hoá đơn.';
    const bang = rows.length ? bangChungTu(rows, {
        cho, nhanTen: 'Hoá đơn', nhanTong: 'Tổng hoá đơn', nhanCon: 'Còn nợ', them: theoKe ? [['tra', 'Đã trả'], ['lai', 'Trả hàng']] : [],
        ten: (r, nho) => (r.khong ? escapeHtml(r.khong) : escapeHtml(r.so) + phu(nho && fmtDate(r.ngay))),
        tong: { so: khong ? 'Cộng' : `Cộng ${fmtNum(d.bills.length)} hoá đơn`, khong, tong: cong(d.bills, (b) => b.total), con: d.receivable,
            ...(theoKe ? { tra: cong(d.bills, (b) => b.paid), lai: cong(d.bills, (b) => b.returned) } : {}) },
    }) : '';
    return {
        the, ghi, tuoi: d.receivable > 0.5, tieuDe: 'Hoá đơn còn nợ',
        bang: bang || emptyState(soKe && d.statement >= 1000 ? { icon: '✅', title: 'Theo sổ cái thì không còn hoá đơn nào nợ',
            message: `Tính từ bảng kê thì còn ${dong(d.statement)} chưa thấy trả, nhưng các khoản ghi giảm nợ trên sổ cái đã đủ trừ hết nên không tính là nợ.` }
            : { icon: '✅', title: 'Không có hoá đơn nào còn nợ' }),
        cach: !bang ? '' : thap ? `Nợ trên sổ cái ít hơn bảng kê: phần chênh đã bớt vào hoá đơn cũ nhất (hoá đơn nào chuỗi báo đã trả mà Kế toán chưa xác nhận thì bớt
                trước). Vì vậy có hoá đơn còn nợ ít hơn trên bảng kê, hoặc không có trong bảng này.${luatHan}`
            : rows.every((r) => r.khong) && theoKe ? 'Theo mục Kênh MT của app Kế toán thì không còn hoá đơn nào chưa trả, phần nợ này chỉ có trên sổ cái.'
            : theoKe ? `Còn nợ = tổng hoá đơn − đã trả − trả hàng, theo bảng kê thanh toán đã nạp.${quaHan(hon) ? ` Dòng Cộng có thêm ${dong(hon)} sổ cái cao hơn
                bảng kê, không ứng với hoá đơn nào.` : ''}${luatHan}`
            : `Theo sổ cái: tiền khách trả được trừ vào hoá đơn cũ nhất trước, nên số còn nợ của từng hoá đơn có thể khác phần Kế toán đã gắn tiền.
                Hoá đơn không ghi hạn thì tính ${fmtNum(d.meta.due_days)} ngày từ ngày hoá đơn.${khong ? ` Phần nợ không gắn được hoá đơn thường là
                số dư đầu kỳ hoặc bút toán: bấm Tất cả ở sổ bên dưới để xem.` : ''}`,
    };
}

function thanNcc(d, cho) {
    const am = d.docs.filter((c) => c.owed < 0), hoan = d.docs.filter((c) => c.kind === 'refund');
    // Đã trả trước, trả hàng mà chưa trừ vào hoá đơn nào; tiền họ đã trả lại thì không còn là trả trước nữa.
    const tru = Math.max(0, -cong([...am, ...hoan], (c) => c.owed)), lui = -cong(am, (c) => (c.days > 0 ? c.owed : 0));
    const the = [
        d.outstanding < -0.5 ? statCard({ label: 'Mình đang trả trước', icon: '🧾', tone: 'success', value: dong(-d.outstanding) })
            : statCard({ label: 'Còn phải trả', icon: '🧾', value: dong(d.outstanding) }),
        statCard({ label: 'Quá hạn', icon: '⏰', tone: quaHan(d.overdue) ? 'danger' : '', value: dong(d.overdue),
            rows: d.max_days > 0 ? [['Xa nhất', `${fmtNum(d.max_days)} ngày`]] : [] }),
        statCard({ label: 'Trả trước chưa trừ', icon: '💸', value: dong(tru), rows: [am.some((c) => c.kind === 'invoice') && ['Kể cả hàng trả lại', ''],
            hoan.length && ['Đã bớt tiền họ trả lại', '']].filter(Boolean) }),
    ];
    const loai = (c) => (c.kind !== 'invoice' ? { advance: 'Trả trước', refund: 'Nhận lại tiền' }[c.kind] || 'Bút toán' : c.total < 0 ? 'Trả hàng' : 'Hoá đơn mua');
    // Khoản âm và tiền họ trả lại không phải khoản mình trả trễ: hai cột hạn, quá hạn để trống.
    const rows = d.docs.map((c) => {
        const khong = c.owed < 0 || c.kind === 'refund';
        return { so: c.voucher, loai: loai(c), ngay: c.date, han: khong ? null : c.due_date, khong, qua: khong ? null : c.days, tong: c.total, con: c.owed };
    });
    const khongHan = rows.some((r) => !r.han && !r.khong);
    return {
        the, tuoi: rows.length > 0, tieuDe: 'Chứng từ chưa tất toán',
        ghi: quaHan(lui) ? [`Số quá hạn đã trừ <b>${dong(lui)}</b> trả trước, hàng trả lại chưa trừ vào hoá đơn nào.`] : [],
        bang: rows.length ? bangChungTu(rows, {
            cho, nhanTen: 'Chứng từ', nhanTong: 'Tổng hoá đơn', nhanCon: 'Còn phải trả',
            ten: (r, nho) => escapeHtml(r.so) + phu(nho ? `${r.loai} · ${fmtDate(r.ngay)}` : r.loai),
            tong: { so: `Cộng ${fmtNum(rows.length)} chứng từ`, con: d.outstanding },
        }) : emptyState({ icon: '✅', title: 'Không còn chứng từ nào chưa tất toán' }),
        cach: [am.length && `Số âm là tiền đã trả trước hoặc hàng trả lại chưa trừ vào hoá đơn nào. Khoản đó xếp vào ô tuổi nợ theo ngày chứng từ,
            nên một ô có thể âm.`,
        hoan.length && 'Tiền nhà cung cấp trả lại xếp vào ô tuổi nợ theo ngày chứng từ.',
        khongHan && 'Chứng từ không ghi hạn thì đếm số ngày từ ngày chứng từ.'].filter(Boolean).join(' '),
    };
}

/** Tuổi nợ của một người: ô nào cũng ghi số đầy đủ, ô quá hạn thì đỏ. */
function oTuoi(d) {
    return kpiGrid(d.meta.buckets.map((b) => {
        const v = d.buckets[b.key], qua = !['current', 'unknown'].includes(b.key);
        return { label: b.label, value: co(v) ? dong(v) : GACH, cls: qua && quaHan(v) ? 'bc-txt-danger' : '' };
    }));
}

/** Thay cả nội dung màn bằng trang của một người (cùng route với danh sách nên không phải khai thêm menu, quyền, mảng ẩn). */
async function trangMotNguoi({ container, ma, isCurrent }, m, veThan) {
    if (!history.state?.bcCn) window.scrollTo(0, 0);   // vừa bấm vào từ giữa danh sách dài
    container.innerHTML = `<div class="bc-cn-trang">
        <div class="bc-view-banner"><div>
            <a class="bc-cn-ve" href="#${m.route}">← ${escapeHtml(m.ve)}</a>
            <div class="bc-view-banner-title" id="ct-ten">${m.man}</div>
            <div class="bc-view-banner-sub" id="ct-phu"></div>
        </div></div>
        <div id="ct-than"></div></div>`;
    const goc = container.firstElementChild, cho = choXem(goc), tai = (ep) => taiTrang({ ma, isCurrent }, m, veThan, cho, ep);
    on(goc, 'click', '.bc-cn-ve', (e) => {
        if (bamThuong(e) && history.state?.bcCnVe) { e.preventDefault(); history.back(); }
    });
    on(goc, 'click', '#ct-than > [data-loi] [data-thu-lai]', (e) => { e.preventDefault(); tai(true); });   // đã nhận: lib/loi.js không vẽ lại cả màn
    return tai();
}

/** ep: thử lại sau khi cả trang hỏng, trang báo lỗi ngắn nên chỗ đang cuộn không nói lên gì: về chỗ cũ. */
async function taiTrang({ ma, isCurrent }, m, veThan, cho, ep) {
    fill('ct-phu', 'Đang tải…');
    fill('ct-than', `${skeletonGrid(4, 104)}<div class="bc-mt-3">${skeleton(220)}</div>`);
    let d;
    try {
        d = await api.call(m.goi, { [m.thamSo]: ma, ...m.them });
        if (!d) throw loiMayChu(0);
    } catch (err) {
        if (!isCurrent()) return;
        const { cau, viec } = doiLoi(err);
        fill('ct-phu', '');
        fill('ct-than', `<div class="bc-card" data-loi>${emptyState({ icon: '⚠️', title: cau, action: nutLoi(viec)
            + (cau === HET_PHIEN ? '' : `<a class="bc-btn bc-btn-primary bc-mt-2" href="#${m.route}">Về ${escapeHtml(m.ve)}</a>`) })}</div>`);
        return;
    }
    if (!isCurrent()) return;
    const p = d.profile, t = veThan(d, cho);
    document.title = `${m.ten(p)} · BC`;   // mở vài người ở vài tab vẫn phân biệt được
    fill('ct-ten', escapeHtml(m.ten(p)));
    fill('ct-phu', [m.ten(p) !== m.ma(p) && `Mã ${escapeHtml(m.ma(p))}`, p.channel_label && `Kênh ${escapeHtml(p.channel_label)}`,
        escapeHtml(p.chain || ''), `đến ${fmtDate(d.meta.as_of)}`, 'tiền gồm VAT'].filter(Boolean).join(' · ')
        + phu(p.closed && nhan('đã ngừng', 'muted'), d.over_limit && nhan('vượt hạn mức', 'danger')));
    fill('ct-than', `<div class="bc-grid bc-cn-the" id="ct-the">${t.the.join('')}</div>
        <div id="ct-ghi">${t.ghi.map((g) => `<div class="bc-cn-ghi">${g}</div>`).join('')}</div>
        ${t.tuoi ? `<div class="bc-section-title">Tuổi nợ, theo số ngày quá hạn</div>
        <div class="bc-cn-tuoi" id="ct-tuoi">${oTuoi(d)}</div>` : ''}
        <div class="bc-section-title">${t.tieuDe}</div>
        <div class="bc-card" id="ct-hd">${t.bang}${t.cach ? `<div class="bc-cn-ghi">${t.cach}</div>` : ''}</div>
        <div class="bc-section-title">Sổ chi tiết công nợ</div>
        <div class="bc-card" id="ct-so"></div>`);
    coChu('ct-the');
    coChu('ct-tuoi');
    cho.veCho({ ep });
    await soChiTiet(document.getElementById('ct-so'), m, d, cho);
    if (isCurrent()) cho.veCho();
}

/** Cỡ chữ của một hàng thẻ theo số dài nhất trong hàng (--so trong shell.css). */
function coChu(id) {
    const el = document.getElementById(id);
    if (el) el.style.setProperty('--so', Math.max(9, ...[...el.querySelectorAll('.bc-stat-value, .bc-kpi-value')].map((x) => x.textContent.trim().length)));
}

export const trangKhach = (v) => trangMotNguoi(v, KHACH, thanKhach);
export const trangNcc = (v) => trangMotNguoi(v, NCC, thanNcc);

// ─── Sổ chi tiết ───────────────────────────────────────────────────────────

const KY = [{ key: 'thang', label: 'Tháng này' }, { key: '90', label: '90 ngày' }, { key: '12', label: '12 tháng' }, { key: 'het', label: 'Tất cả' }];

/** Ngày đầu của kỳ, tính từ ngày của máy chủ. Kỳ chọn sẵn không chặn ngày cuối: số cuối phải bằng công nợ đang hiện ở trên. */
function tuNgay(ky, homNay) {
    const [y, th, n] = homNay.split('-').map(Number);
    if (ky === 'het') return '';
    const t = ky === 'thang' ? Date.UTC(y, th - 1, 1) : ky === '90' ? Date.UTC(y, th - 1, n - 90) : Date.UTC(y - 1, th - 1, n);
    const x = new Date(t);
    return isoOf(x.getUTCFullYear(), x.getUTCMonth() + 1, x.getUTCDate());
}

/** r: một kỳ của sổ. trang: trang đang xem của bảng; doiTrang(trang mới). */
function veSo(r, m, trang, doiTrang) {
    const coAm = [r.opening, r.closing, ...r.rows.map((x) => x.balance)].some((v) => v < -0.5);
    const tien = (key, label, cls) => ({ key, label, cls, render: (x) => (co(x[key]) ? `<span>${du(x[key])}</span>` : GACH) });
    // Cỡ chữ của ba số trên điện thoại hẹp (--dai trong shell.css). Hai cột tăng, giảm hẹp hơn cột số dư nên tính dài hơn một chút.
    const dai = Math.max(9, ...r.rows.map((x) => Math.max(du(x.balance).length, 1.12 * du(Math.max(x.debit, x.credit)).length)));
    const bang = r.rows.length ? dataTable({
        rows: r.rows, pageSize: 20, page: trang, cls: 'bc-cn-so', scrollButtons: false, onChange: (st) => doiTrang(st.page),
        columns: [
            { key: 'date', label: 'Ngày', align: 'left', render: (x) => `<span class="bc-cn-so-ngay">${fmtDate(x.date)}</span>
                <span class="bc-cn-so-loai">${m.loai[x.kind] || m.loai.entry}</span> <span class="bc-cn-so-ma">${escapeHtml(x.voucher)}</span>` },
            tien(m.tang, 'Tăng', 'bc-cn-tang'), tien(m.giam, 'Giảm', 'bc-cn-giam'),
            { key: 'balance', label: m.nhanCon, render: (x) => `<b>${du(x.balance)}</b>` },
        ].map((c) => ({ ...c, sortable: false })),   // số dư luỹ kế chỉ đúng theo thứ tự ngày
    }) : emptyState({ icon: '📒', title: 'Không có phát sinh trong kỳ này',
        message: co(r.opening) ? 'Số dư có từ trước kỳ này. Bấm Tất cả để xem.' : '' });
    return `<div class="bc-cn-dai">
            <span>Dư đầu kỳ <b>${du(r.opening)}</b></span>
            <span>+ tăng <b>${du(r[m.tang])}</b></span>
            <span>− giảm <b>${du(r[m.giam])}</b></span>
            <span>= ${m.nhanCon.toLowerCase()}${r.to_date ? ` đến ${fmtDate(r.to_date)}` : ''} <b>${du(r.closing)}</b></span>
        </div>
        <div style="--dai:${dai}">${bang}</div>
        ${r.more ? `<div class="bc-cn-ghi">Kỳ này có nhiều chứng từ: chỉ liệt kê ${fmtNum(r.rows.length)} chứng từ mới nhất, còn ${fmtNum(r.more.count)}
            chứng từ cũ hơn. Trước đó ${m.truoc(r.more.balance)}.</div>` : ''}
        ${coAm ? `<div class="bc-cn-ghi">${m.am}</div>` : ''}`;
}

/** d: số của trang. Tải riêng: hỏng thì chỉ khung này báo lỗi. Đổi kỳ liên tiếp thì chỉ nhận câu trả lời của lượt cuối. */
function soChiTiet(el, m, d, cho) {
    const ma = m.ma(d.profile), homNay = d.meta.as_of, cu = cho.cu.ky || { key: '90' };
    let ky = cu.key ? { key: cu.key, from: tuNgay(cu.key, homNay), to: '' } : cu, trang = cho.cu.soTrang || 0, luot = 0, daCo = false;
    el.innerHTML = `<div class="bc-cn-ky">${tabs(KY, ky.key, 'ct-ky')}
            <div class="bc-cn-ngay">
                <label>Từ <input type="date" class="bc-input" data-ngay="from"></label>
                <label>Đến <input type="date" class="bc-input" data-ngay="to"></label>
            </div></div>
        <div class="bc-cn-sai" role="alert" hidden></div>
        <div class="bc-cn-so-than">${skeleton(200)}</div>`;
    const than = el.querySelector('.bc-cn-so-than'), sai = el.querySelector('.bc-cn-sai');
    const [oTu, oDen] = ['from', 'to'].map((k) => el.querySelector(`[data-ngay="${k}"]`));
    const hienKy = () => {
        oTu.value = ky.from;
        oDen.value = ky.to;
        el.querySelectorAll('[data-tab-key]').forEach((b) => {
            const chon = b.dataset.tabKey === ky.key;
            b.classList.toggle('bc-active', chon);
            b.setAttribute('aria-selected', chon);
        });
    };
    /** Một trang sổ dài hơn màn hình điện thoại: sang trang thì đưa dòng đầu về dưới thanh trên. Bảng ngắn thì để yên, hai nút nằm nguyên chỗ. */
    const doiTrang = (n) => {
        trang = n;
        cho.luu({ soTrang: n });
        const so = than.querySelector('.bc-cn-so');
        if (so.getBoundingClientRect().top < 0) so.scrollIntoView();
    };
    const tai = async (vuaDoiKy) => {
        const l = ++luot;
        than.classList.add('bc-cn-cho');
        let html, lech = 0;
        try {
            const r = await api.call(m.goiSo, { [m.thamSo]: ma, from_date: ky.from, to_date: ky.to });
            daCo = true;
            html = veSo(r, m, trang, doiTrang);
            lech = ky.to ? 0 : Math.abs(r.closing - m.soDu(d));
        } catch (err) {
            const { cau, viec } = doiLoi(err);
            html = emptyState({ icon: '⚠️', title: 'Không tải được sổ chi tiết', message: cau, action: nutLoi(viec) });
        }
        if (l !== luot || !el.isConnected) return;
        // Từ lúc mở trang đã có chứng từ ghi thêm: vẽ lại cả trang, để phần trên và sổ không nói hai số nợ khác nhau.
        if (vuaDoiKy === true && lech > 1) { reload(); return; }
        than.classList.remove('bc-cn-cho');
        than.innerHTML = html;
    };
    const doiKy = (moi) => {
        ky = moi;
        trang = 0;
        sai.hidden = true;
        hienKy();
        cho.cu.y = 0;   // kỳ khác là sổ khác: đang quay lại mà chưa tới được chỗ đọc dở thì thôi
        cho.luu({ ky, soTrang: 0, y: Math.round(window.scrollY) });
        return tai(true);
    };
    bindTabs(el, 'ct-ky', (k) => doiKy({ key: k, from: tuNgay(k, homNay), to: '' }));
    // Gõ bằng bàn phím thì mỗi phím đã ra một ngày khác (31/11: ngày 3 rồi ngày 31, năm 0002, 0020…): ngừng tay nửa giây mới xem. Chọn trên lịch: xem ngay.
    // Ô đang trống mà gõ dở, gõ ngày không có thật, hay xoá nốt: giá trị vẫn là trống nên không có change, chỉ biết nhờ phím; chờ một giây cho người gõ chậm.
    let luc = 0, doi = 0;
    const chut = (ms) => { clearTimeout(doi); doi = setTimeout(xetNgay, ms); };
    function xetNgay() {
        clearTimeout(doi);
        if (!el.isConnected) return;
        const from = oTu.value, to = oDen.value;
        // badInput: ngày mới gõ một phần, hay không có thật (31/11). Ô khi đó không có giá trị, không phải là bỏ trống.
        const loi = [oTu, oDen].some((x) => x.validity.badInput) ? 'Ngày chưa đủ hoặc không có thật. Sổ bên dưới vẫn là kỳ xem trước đó.'
            : [from, to].some((v) => v && (v < '1900' || v.length > 10)) ? 'Năm phải đủ bốn chữ số.'
            : from && to && from > to ? 'Từ ngày phải trước đến ngày.' : '';
        sai.textContent = loi;
        sai.hidden = !loi;
        if (!loi && (from !== ky.from || to !== ky.to)) doiKy({ key: from || to ? '' : 'het', from, to });
    }
    [oTu, oDen].forEach((x) => {
        x.addEventListener('keydown', () => { luc = Date.now(); chut(1000); });
        x.addEventListener('change', () => (Date.now() - luc < 1000 ? chut(500) : xetNgay()));
        x.addEventListener('blur', xetNgay);
    });
    on(el, 'click', '[data-thu-lai]', async (e) => {
        e.preventDefault();
        const chuaCo = !daCo, y = window.scrollY, ngan = cho.cu.y > document.documentElement.scrollHeight - window.innerHeight;   // chưa tới được chỗ cũ
        await tai();
        if (chuaCo && ngan && daCo && Math.abs(window.scrollY - y) < 2) cho.veCho({ ep: true });   // Quay lại đúng lúc sổ hỏng, nay mới đủ dài
    });
    hienKy();
    return tai();
}

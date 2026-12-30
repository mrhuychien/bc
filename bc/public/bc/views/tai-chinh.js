// #/bao-cao-tai-chinh: ba thẻ của cùng một kỳ, lấy một lượt (bc.api.tc.get_statements) nên đổi thẻ không phải tải lại. Bảng cân đối: đến cuối kỳ công ty có gì, nợ ai.
// Kết quả kinh doanh: lãi hay lỗ, vì sao khác kỳ trước. Chi tiết tài khoản: mọi tài khoản có số. ?xem= thẻ, ?ky=, ?so=. Bấm một tài khoản → #/bao-cao-tai-chinh/so.

import * as api from '../lib/api.js';
import * as K from '../lib/ky.js';
import { escapeHtml, fmtNum, fmtPct } from '../lib/format.js';
import { chuTien, mau, tien, tienDau } from '../lib/tien.js';
import { chartRegistry, loadChartLib } from '../lib/chart.js';
import { thuLai } from '../lib/loi.js';
import { daChon, nhoChon } from '../lib/nho-chon.js';
import { dangBoiDen, doiDuong, moDuoc, noiVaoSau, veDongVua } from '../lib/vao-sau.js';
import { skeleton } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { bindTabs, tabs } from '../components/tabs.js';
import { kyDau, manKy, thamSo } from '../components/chon-ky.js';
import { bangDong, donVi, noiBang } from '../components/bang-dong.js';

const charts = chartRegistry();
const THE = [['can-doi', 'Bảng cân đối'], ['ket-qua', 'Kết quả kinh doanh'], ['tai-khoan', 'Chi tiết tài khoản']];
const co = (v) => Math.abs(v || 0) > 0.5;
const boDau = (s) => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd').toLowerCase();
const laiLo = (v) => `${v < 0 ? 'lỗ' : 'lãi'} ${chuTien(Math.abs(v))}`;
/** "2026-09" → "tháng 9/2026" */
const thang = (k) => K.nhan(k).toLowerCase();
/** Lãi lỗ kỳ này so với kỳ để so, nói được cả khi lỗ: "hơn 293 tr", "đỡ lỗ 236 tr", "lỗ thêm 1,7 tỷ". */
const chenh = (nay, truoc) => `${nay < 0 && truoc < 0 ? (nay > truoc ? 'đỡ lỗ' : 'lỗ thêm') : nay > truoc ? 'hơn' : 'kém'} ${tien(Math.abs(nay - truoc))}`;

// ─── Bảng cân đối ────────────────────────────────────────────────────────────
const BEN = { assets: ['Tài sản', 'công ty có gì'], liabilities: ['Nợ phải trả', 'công ty nợ ai'], equity: ['Vốn chủ sở hữu', 'phần của chủ công ty'] };
// Tiền, hàng, nợ vay mà âm là sổ ghi thiếu, không phải chuyện bình thường.
const AM = { cash: 'đang âm: sổ ghi chi nhiều hơn thu', stock: 'đang âm: sổ ghi xuất nhiều hơn nhập', loan: 'đang âm: sổ ghi trả nhiều hơn vay' };
const LECH = 1000;   // dưới một nghìn đồng là do làm tròn từng chứng từ, không phải ghi thiếu

function canDoiHtml(d, st) {
    const b = d.balance, { period: p, compare: c } = d, [ts, no, von] = b.sides, ten = K.tenKy(p.key), tam = von.lines.find((x) => x.key === 'temporary');
    if (!b.sides.some((s) => s.lines.length)) return emptyState({ icon: '📄', title: `Đến ${K.ngay(p.to)} sổ chưa có số nào` });
    const dv = donVi(b.sides.flatMap((s) => [s.amount, s.prev])), pt = ts.amount > 0 && no.amount >= 0 && von.amount >= 0 ? no.amount / ts.amount * 100 : null;
    const cot = [[p.running ? 'Đến nay' : `Cuối ${ten}`, K.ngay(p.to)], !b.compare.has_data ? null : b.compare.opening ? ['Số ban đầu', `nhập ${thang(b.compare.opening)}`]
        : [c.key === 'year' ? 'Năm trước' : `${K.hoa(ten)} trước`, K.ngay(b.compare.date)]];
    const am = (x) => x.amount < -0.5, coAm = (x) => AM[x.key] && (am(x) || x.accounts.some(am));
    // Dòng có tài khoản âm: nói ngay ở dòng đó, mở ra thì thấy tài khoản nào.
    const dongAm = (x) => ({ ...x, hint: am(x) ? AM[x.key] : 'có tài khoản đang âm', am: am(x), accounts: x.accounts.map((t) => (am(t) ? { ...t, hint: 'đang âm', am: true } : t)) });
    const bang = (s) => `<div class="bc-card" id="cd-${s.key}"><div class="bc-card-head"><h2 class="bc-card-title">${BEN[s.key][0]} <span class="bc-tc-nghia">${BEN[s.key][1]}</span></h2></div>
        ${bangDong({ id: `b-${s.key}`, cot, dv, mo: st.mo, duong: st.duong, dong: [
            ...s.lines.map((x) => (coAm(x) ? dongAm(x) : x.key === 'retained' && co(b.year.profit) ? { ...x, hint: laiNam } : x)),
            { key: 'cong', label: `Cộng ${BEN[s.key][0].toLowerCase()}`, amount: s.amount, prev: s.prev, tong: true }] })}</div>`;
    const laiNam = `trong đó ${K.nhan(`nam-${b.year.from.slice(0, 4)}`).toLowerCase()} ${b.year.profit < 0 ? 'lỗ' : 'lãi'} sau thuế ${chuTien(Math.abs(b.year.profit))}`;
    const phan = (chu, s, ty) => `<span>${chu}<b>${tien(s.amount)}${pt === null ? '' : ` · ${fmtNum(ty)}%`}</b></span>`;
    return `<div id="tc-dau"><div class="bc-view-banner bc-tc-hero"><div>
            <div class="bc-view-banner-sub">Tổng tài sản đến ${K.ngay(p.to)}</div><div class="bc-tc-lon">${tien(ts.amount)}</div>
            ${pt === null ? '' : `<div class="bc-tc-hai-phan" aria-hidden="true"><i style="width:${Math.min(100, Math.max(0, pt)).toFixed(1)}%"></i></div>`}
            <div class="bc-tc-hai-chu">${phan('Nợ phải trả', no, pt)}${phan('Vốn chủ sở hữu', von, 100 - pt)}</div>
            ${am(von) ? `<div class="bc-view-banner-sub">Nợ nhiều hơn tài sản ${tien(-von.amount)}.</div>` : ''}</div></div>
        ${Math.abs(b.diff) >= LECH ? `<div class="bc-alert bc-tc-bao">Hai bên lệch nhau ${tien(Math.abs(b.diff))}: sổ cái có chứng từ chỉ ghi một bên. Cần kế toán kiểm tra.</div>` : ''}
        ${tam && Math.abs(tam.amount) >= LECH ? `<div class="bc-alert bc-tc-bao">Kế toán chưa nhập đủ số dư ban đầu: còn lệch ${tien(Math.abs(tam.amount))} ở tài khoản tạm,
            nên bảng này chưa đúng hẳn.</div>` : ''}
        ${b.no_opening && d.meta.first_day && b.sides.some((s) => s.lines.some(coAm)) ? `<div class="bc-alert bc-tc-bao">Sổ bắt đầu từ ${thang(d.meta.first_day.slice(0, 7))} và chưa thấy
            bút toán số dư ban đầu, nên tài sản, nợ có từ trước có thể chưa nằm đủ trong bảng này.</div>` : ''}</div>
        <div class="bc-tc-hai"><div>${bang(ts)}</div><div>${bang(no)}${bang(von)}</div></div>`;
}

// ─── Kết quả kinh doanh ──────────────────────────────────────────────────────
// Chỉ khen chê dòng doanh thu và dòng lãi: chi phí tăng theo doanh thu là bình thường, tô đỏ thì báo động nhầm.
const KHEN = ['revenue', 'net_revenue', 'gross', 'operating', 'before_tax', 'net'];
const PHAN_TRAM = ['cost', 'gross', 'selling', 'admin'];

/** Bỏ dòng bằng 0 ở cả hai kỳ, và dòng cộng mà ngay sau nó là một dòng cộng nữa (hai số giống hệt nhau). Chưa ghi thuế thì dừng ở Lãi trước thuế. */
function gonDong(lines) {
    const ra = lines.filter((x) => x.op === '=' || co(x.amount) || co(x.prev)), thue = ra.some((x) => x.key === 'income_tax'), ds = thue ? ra : ra.filter((x) => x.key !== 'net');
    return ds.filter((x, i) => !(x.op === '=' && ds[i + 1]?.op === '='));
}

/** Số chính là lãi trước thuế: thuế thu nhập doanh nghiệp thường ghi theo quý, lấy lãi sau thuế thì tháng nào ghi thuế cũng thành tháng xấu. */
function dauKq(d, ln) {
    const v = ln.before_tax.amount, truoc = ln.before_tax.prev, thue = ln.income_tax?.amount, dau = d.meta.first_day;
    const cau = truoc === null ? `Chưa so được với ${K.tenSo(d.period.key, d.compare.key)}${dau ? `: sổ bắt đầu từ ${thang(dau.slice(0, 7))}` : ''}.`
        : Math.abs(v - truoc) < 5e4 ? `Bằng ${K.kySo(d)}.` : `${K.hoa(chenh(v, truoc))} so với ${K.kySo(d)} (${laiLo(truoc)}).`;
    return `<div class="bc-view-banner bc-tc-hero ${v < 0 ? 'bc-tc-lo' : ''}"><div><div class="bc-view-banner-sub">${v < 0 ? 'Lỗ' : 'Lãi'} trước thuế, ${K.doan(d.period)}</div>
        <div class="bc-tc-lon">${tien(Math.abs(v))}</div><div class="bc-view-banner-sub">${cau}</div>
        ${co(thue) ? `<div class="bc-view-banner-sub">${thue < 0 ? 'Được giảm thuế' : 'Thuế'} thu nhập doanh nghiệp ${tien(Math.abs(thue))}, sau thuế ${laiLo(ln.net.amount)}.</div>` : ''}
        ${d.income.books === 'closed' ? `<div class="bc-view-banner-sub">Đã có bút toán khoá sổ ${thang(d.period.to.slice(0, 7))}.</div>` : ''}</div></div>`;
}
function baoKq(d, ln) {
    const ra = [], f = d.income.full, t = d.income.missing, lo = ln.before_tax.amount < 0, chay = d.period.running, sx = ln.making?.amount;
    // Chi phí tháng nào cũng có mà tháng này không thấy: nói đích danh, kèm số của tháng trước để biết lãi đang cao hơn thực tế chừng nào.
    const thieu = t && `${t.accounts.slice(0, 3).map((a) => escapeHtml(a.name)).join('; ')}${t.accounts.length > 3 ? ` và ${t.accounts.length - 3} khoản khác` : ''}
        (tháng ${Number(K.buoc(t.month, -1).slice(5))} ${t.accounts.length > 1 ? 'cộng lại ' : ''}là ${chuTien(t.amount)})`;
    if (d.income.books === 'open') ra.push(`Chưa thấy bút toán khoá sổ ${thang(d.period.to.slice(0, 7))}, số ở đây còn có thể thay đổi.`);
    if (chay) {
        const cu = f && `${K.hoa(K.tenSo(d.period.key, d.compare.key))} đến ${K.ngay(d.compare.to, Number(f.to.slice(0, 4)))} ${laiLo(ln.before_tax.prev)},
            hết ${K.tenKy(d.period.key)} ${laiLo(f.before_tax)}.`;
        ra.push(`${d.period.kind === 'year' ? 'Năm tài chính' : K.hoa(K.tenKy(d.period.key))} này chưa hết. Lương, khấu hao và nhiều chi phí khác thường được ghi vào cuối tháng${
            thieu ? `, ${d.period.kind === 'month' ? '' : `${thang(t.month)} `}đến nay chưa thấy ${thieu}` : ''}.${cu ? ` ${cu}` : ''}`);
    } else if (thieu) ra.push(`${K.nhan(t.month)} không có ${thieu}. Nếu là kế toán chưa ghi thì ${lo ? 'thực tế lỗ nhiều hơn' : 'lãi thực tế thấp hơn'} số ở đây.`);
    if (ln.net_revenue.amount > 0.5 && !co(ln.cost.amount) && !co(sx)) {
        ra.push(`Sổ của kỳ này chưa có giá vốn hàng bán, nên ${lo ? 'thực tế lỗ nhiều hơn số ở đây' : 'lãi ở đây cao hơn thực tế'}.`);
    }
    if (sx > 5e5) {   // 621, 622, 627 còn số: phần của hàng chưa bán đang bị trừ vào lãi
        ra.push(`Số ở đây đang trừ cả ${tien(sx)} chi phí sản xuất chưa tính vào giá thành. Khi kế toán tính xong${chay ? ', thường vào cuối tháng' : ''}, phần của hàng còn trong kho
            sẽ không trừ nữa, nên ${lo ? 'lỗ sẽ ít hơn' : 'lãi sẽ cao hơn'} số ở đây.`);
    }
    return ra.map((x) => `<div class="bc-alert bc-tc-bao">${x}</div>`).join('');
}

/** "từ 8,5 tỷ lên 10,2 tỷ"; rút gọn ra hai số giống nhau thì ghi theo triệu. */
function tuDen({ from, to }) {
    const viet = chuTien(from) === chuTien(to) ? (v) => `${fmtNum(v / 1e6)}\u00a0tr` : chuTien;
    return `từ ${viet(from)} ${to >= from ? 'lên' : 'xuống'} ${viet(to)}`;
}
const dong100 = (v) => fmtPct(v).replace('%', '');
// [lãi tăng nhờ, lãi giảm vì, diễn giải]
const VI_SAO = {
    volume: ['Doanh thu tăng', 'Doanh thu giảm', (w) => `doanh thu thuần ${tuDen(w)}`],
    margin: ['Lãi gộp trên mỗi đồng bán cao hơn', 'Lãi gộp trên mỗi đồng bán thấp hơn', (w) => `bán 100 đồng lãi gộp ${dong100(w.to)} đồng, trước đó ${dong100(w.from)} đồng`],
    gross: ['Lãi gộp tăng', 'Lãi gộp giảm', tuDen],
    selling: ['Chi phí bán hàng giảm', 'Chi phí bán hàng tăng', tuDen],
    admin: ['Chi phí quản lý giảm', 'Chi phí quản lý tăng', tuDen],
    unsorted: ['Chi phí chưa xếp loại giảm', 'Chi phí chưa xếp loại tăng', tuDen],
    finance: ['Lãi vay, thu chi tài chính', 'Lãi vay, thu chi tài chính', () => ''],
    other: ['Thu nhập khác, chi phí khác', 'Thu nhập khác, chi phí khác', () => ''],
};
/** Nhiều nhất năm lý do lớn nhất, còn lại gộp một dòng: cộng cả bảng luôn đúng bằng phần chênh ở tiêu đề. */
function viSaoHtml(d, { amount: nay, prev: truoc }) {
    const xep = (d.income.why || []).slice().sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
    const lon = xep.filter((w, i) => i < 5 && Math.abs(w.effect) >= Math.max(5e5, Math.abs(xep[0].effect) * 0.03));
    const con = xep.filter((w) => !lon.includes(w)).reduce((a, w) => a + w.effect, 0);
    if (!lon.length) return '';
    const dong = (ten, phu, v) => `<li><span>${ten}${phu ? `<small>${phu}</small>` : ''}</span><b class="${v >= 0 ? 'bc-up' : 'bc-down'}">${tienDau(v)}</b></li>`;
    return `<div class="bc-card" id="tc-vi-sao"><div class="bc-card-head"><h2 class="bc-card-title">Vì sao ${nay >= 0 && truoc >= 0 ? 'lãi ' : ''}${chenh(nay, truoc)}
            so với ${K.kySo(d)}</h2></div>
        <div class="bc-tc-ghi bc-tc-ghi-dau">Số bên phải là phần lãi tăng hay giảm vì từng lý do.</div>
        <ul class="bc-tc-vi-sao">${lon.map((w) => dong(VI_SAO[w.key][w.effect >= 0 ? 0 : 1], VI_SAO[w.key][2](w), w.effect)).join('')}
        ${Math.abs(con) >= 5e4 ? dong('Các lý do khác', '', con) : ''}</ul></div>`;
}

function ketQuaHtml(d, st) {
    const lines = d.income.lines, ln = Object.fromEntries(lines.map((x) => [x.key, x])), dong = gonDong(lines);
    if (!lines.some((x) => co(x.amount) || co(x.prev))) {
        return `${emptyState({ icon: '📄', title: 'Kỳ này chưa có doanh thu, chi phí', message: 'Kế toán chưa ghi hoá đơn, chi phí nào của kỳ này.' })}<div class="bc-card" id="tc-bd"></div>`;
    }
    const R = ln.net_revenue.amount > 0.5 ? ln.net_revenue.amount : 0, khacNam = d.period.to.slice(0, 4) !== d.compare.to.slice(0, 4);
    const tyLe = (x) => (R && PHAN_TRAM.includes(x.key) && co(x.amount) ? `${fmtNum(x.amount / R * 100)}% doanh thu` : '');
    return `<div id="tc-dau">${dauKq(d, ln)}${baoKq(d, ln)}</div>
        <div class="bc-tc-kq">${viSaoHtml(d, ln.before_tax)}
            <div class="bc-card" id="tc-bang"><div class="bc-card-head"><h2 class="bc-card-title">Kết quả kinh doanh</h2></div>
                ${bangDong({ id: 'kq', dv: donVi(lines.flatMap((x) => [x.amount, x.prev])), mo: st.mo, duong: st.duong, chia: R,
                    cot: [K.tenCot(d.period.key, d.period, khacNam), d.compare.has_data ? K.tenCot(d.period.key, d.compare, khacNam) : null],
                    dong: dong.map((x) => ({ ...x, hint: tyLe(x), tot: KHEN.includes(x.key) ? 1 : 0 })) })}
                ${d.income.closed ? `<div class="bc-tc-ghi">Không kể ${fmtNum(d.income.closed)} bút toán kết chuyển cuối kỳ: đó là việc khoá sổ, không phải doanh thu hay chi phí.</div>` : ''}</div>
            <div class="bc-card" id="tc-bd"></div></div>`;
}

/** Lãi lỗ từng tháng, đến tháng cuối của kỳ đang xem. */
async function bieuDo(d, song, chonKy) {
    const el = document.getElementById('tc-bd'), dau = d.income.months.findIndex((m) => m.has_data), ms = dau < 0 ? [] : d.income.months.slice(dau);   // bỏ các tháng trước khi có sổ
    if (ms.length < 2) { el.hidden = true; return; }
    const cuoi = d.period.running ? ' Tháng cuối chưa hết.' : '', het = ms[ms.length - 1].key, den = het === d.meta.today.slice(0, 7) ? ' gần nhất' : `, đến ${thang(het)}`;
    const trieu = Math.max(...ms.map((m) => Math.abs(m.before_tax))) < 9.995e8;   // không tháng nào tới 1 tỷ thì ghi theo triệu, theo tỷ sẽ chỉ còn 0,1 với 0,02
    el.innerHTML = `<div class="bc-card-head"><h2 class="bc-card-title">Lãi, lỗ ${ms.length} tháng${den}</h2></div>
        <div class="bc-tc-ghi bc-tc-ghi-dau">${trieu ? 'Triệu' : 'Tỷ'} đồng, trước thuế. Cột đỏ hướng xuống là lỗ.${cuoi}</div>
        <div class="bc-chart-wrap" style="height:210px"><canvas role="img" aria-label="Lãi, lỗ từng tháng, số ở bảng ngay dưới"></canvas></div>
        <details class="bc-tc-cach" ${daChon('thang') ? 'open' : ''}><summary>Xem số từng tháng</summary><table class="bc-tc-bang bc-tc-thang">
            <thead><tr><th scope="col">Tháng</th><th scope="col">Doanh thu thuần</th><th scope="col">Lãi, lỗ</th></tr></thead>
            <tbody>${ms.slice().reverse().map((m) => `<tr class="bc-tc-bam" data-ky-thang="${m.key}">
                <th scope="row"><button type="button" class="bc-tc-nut">${Number(m.key.slice(5))}/${m.key.slice(0, 4)}</button></th><td>${tien(m.revenue)}</td>
                <td class="${m.before_tax < 0 ? 'bc-tc-am' : ''}">${tien(m.before_tax)}</td></tr>`).join('')}</tbody></table></details>`;
    el.querySelector('details').addEventListener('toggle', (e) => nhoChon('thang', e.target.open || undefined));
    el.querySelector('table').addEventListener('click', (e) => {
        const tr = e.target.closest('[data-ky-thang]');
        e.stopPropagation();   // bảng này không có dòng mở ra (noiBang)
        if (tr && !dangBoiDen(tr)) chonKy(tr.dataset.kyThang);
    });
    let Chart;
    try { Chart = await loadChartLib(); } catch (e) {
        if (!song()) return;
        el.querySelector('.bc-chart-wrap').innerHTML = errorState(e, 'Không tải được biểu đồ');
        thuLai(el, () => bieuDo(d, song, chonKy));
        return;
    }
    if (!song()) return;
    const ty = (v) => { const s = (v / 1e9).toFixed(Math.abs(v) >= 5e7 ? 1 : 2); return Number(s) ? s.replace('.', ',') : '0'; };
    const am = (c) => ms[c.dataIndex].before_tax < 0;
    const ten = (m) => (m.key.endsWith('-01') || m === ms[0] ? [`T${Number(m.key.slice(5))}`, m.key.slice(0, 4)] : `T${Number(m.key.slice(5))}`);
    charts.add(new Chart(el.querySelector('canvas'), {
        type: 'bar',
        data: { labels: ms.map(ten), datasets: [{ data: ms.map((m) => m.before_tax), borderRadius: 4,
            backgroundColor: ms.map((m, i) => (m.before_tax < 0 ? '#ef4444' : d.period.running && i === ms.length - 1 ? '#c4b5fd' : '#7c3aed')) }] },
        options: {
            animation: false,
            layout: { padding: { top: 16, bottom: ms.some((m) => m.before_tax < 0) ? 14 : 0 } },
            plugins: {
                legend: { display: false },
                datalabels: { display: true, anchor: (c) => (am(c) ? 'start' : 'end'), align: (c) => (am(c) ? 'bottom' : 'top'), offset: 1,
                    font: { size: 10, weight: 700 }, color: '#1e1b4b', formatter: (v) => (trieu ? fmtNum(v / 1e6) : ty(v)) },
                tooltip: { callbacks: { title: (i) => K.nhan(ms[i[0].dataIndex].key), label: (i) => K.hoa(laiLo(i.raw)), footer: (i) => `Doanh thu thuần ${chuTien(ms[i[0].dataIndex].revenue)}` } },
            },
            scales: {
                x: { border: { display: false }, grid: { display: false, drawBorder: false }, ticks: { maxRotation: 0, autoSkip: false, font: { size: 10 } } },
                y: { grace: '8%', border: { display: false }, ticks: { display: false }, grid: { drawTicks: false, drawBorder: false, color: (c) => (c.tick.value === 0 ? '#9ca3af' : 'transparent') } },
            },
        },
    }));
}

// ─── Chi tiết tài khoản ──────────────────────────────────────────────────────
const NHOM = [['assets', 'Tài sản'], ['liabilities', 'Nợ phải trả'], ['equity', 'Vốn chủ sở hữu'], ['income', 'Doanh thu, thu nhập'], ['expense', 'Chi phí']];
function dsTk(d, st, tim) {
    const q = boDau(tim).trim(), ds = d.accounts.filter((r) => !q || boDau(`${r.no} ${r.name}`).includes(q));
    if (!ds.length) {
        return emptyState({ icon: '🔍', title: q ? 'Không có tài khoản nào khớp' : 'Kỳ này chưa có tài khoản nào có số',
            message: q ? 'Gõ số tài khoản, ví dụ 131, hoặc một phần tên. Tài khoản không có số trong kỳ thì không có ở đây.' : '' });
    }
    const o = (v) => `<td class="bc-tc-rong">${co(v) ? tien(v) : '<span class="bc-tc-mo">0</span>'}</td>`;
    // Tài khoản tiền, hàng, nợ vay đang âm: báo như ở Bảng cân đối. Tài khoản khác âm có khi là bình thường (hao mòn, hàng trả lại).
    const dangAm = Object.fromEntries(d.balance.sides.flatMap((s) => s.lines).flatMap((x) => (AM[x.key] ? x.accounts.filter((t) => t.amount < -0.5).map((t) => [t.key, AM[x.key]]) : [])));
    return NHOM.map(([nhom, ten]) => {
        const rows = ds.filter((r) => r.group === nhom), lai = nhom === 'income' || nhom === 'expense';   // doanh thu, chi phí không có số dư đầu kỳ
        const phu = (r) => mau(escapeHtml(r.no), escapeHtml(r.hint || ''), co(r.inc) && (!lai || co(r.dec)) && `tăng ${chuTien(r.inc)}`,
            co(r.dec) && `giảm ${chuTien(r.dec)}`, !co(r.inc) && !co(r.dec) && 'kỳ này không đổi');
        const hang = (r) => {
            const url = st.duong(r), chu = `<span class="bc-tc-ten">${escapeHtml(r.name)}<small class="bc-tc-hep">${phu(r)}</small>
                <small class="bc-tc-rong">${escapeHtml([r.no, r.hint].filter(Boolean).join(', '))}</small>${dangAm[r.key] ? `<small>${dangAm[r.key]}</small>` : ''}</span>`;
            return `<tr class="${url ? 'bc-tc-bam' : ''}"><th scope="row">${url ? `<a class="bc-tc-nut" data-sau="${escapeHtml(r.key)}" href="${url}">${chu}</a>`
                : `<span class="bc-tc-nut">${chu}</span>`}</th>${lai ? '' : o(r.opening)}${o(r.inc)}${o(r.dec)}
                <td class="bc-tc-nay ${dangAm[r.key] ? 'bc-tc-am' : ''}">${tien(r.closing)}<span class="bc-tc-mui" aria-hidden="true">${url ? '›' : ''}</span></td></tr>`;
        };
        return rows.length ? `<div class="bc-card" id="tk-${nhom}"><div class="bc-card-head"><h2 class="bc-card-title">${ten} <span class="bc-tc-nghia bc-tc-hep-i">${
            lai ? 'trong kỳ' : `số dư ngày ${K.ngay(d.period.to)}`}</span></h2></div><table class="bc-tc-bang bc-tc-ds">
            <thead class="bc-tc-rong"><tr><th scope="col">Tài khoản</th>${lai ? '' : '<th scope="col">Đầu kỳ</th>'}<th scope="col">Tăng</th><th scope="col">Giảm</th>
                <th scope="col">${lai ? 'Trong kỳ' : 'Cuối kỳ'}</th></tr></thead>
            <tbody>${rows.map(hang).join('')}</tbody></table></div>` : '';
    }).join('');
}
function taiKhoanHtml(d, st) {
    const tim = daChon('tim') || '';
    return `<input type="search" class="bc-input bc-tc-tim" id="tc-tim" placeholder="Tìm theo số hoặc tên tài khoản" aria-label="Tìm tài khoản" value="${escapeHtml(tim)}">
        <div id="tc-ds">${dsTk(d, st, tim)}</div>`;
}

const CHUNG = `<li>Số trong bảng đã làm tròn nên cộng tay có thể lệch 1. Muốn xem đủ từng đồng thì mở sổ của tài khoản.</li>
        <li>Đây là báo cáo quản trị lấy thẳng từ sổ cái, không thay cho báo cáo tài chính nộp cơ quan thuế.</li>`;
/** Tài khoản gửi có kỳ hạn mà ERPNext đặt loại Bank: màn Dòng tiền tính là tiền, bảng cân đối thì không. */
const guiLaTien = (d) => d.balance.sides[0].lines.some((x) => x.key === 'invest' && x.accounts.some((t) => t.cash));
const CACH = {
    'can-doi': (d) => `<li>Số lấy từ sổ cái của kế toán, tính đến hết ngày cuối kỳ. Sổ ghi đúng thì tài sản bằng nợ phải trả cộng vốn chủ sở hữu; lệch thì có lời báo ở đầu trang.</li>
        <li>Khách còn nợ nằm ở Tài sản, khách trả trước nằm ở Nợ phải trả, không trừ cho nhau. Nhà cung cấp cũng vậy. Báo cáo Balance Sheet của ERPNext thì
            trừ sẵn, nên từng dòng và tổng tài sản có thể khác; lấy tài sản trừ nợ phải trả thì hai nơi như nhau.</li>
        <li>Lãi, lỗ của những tháng chưa kết chuyển đã cộng sẵn vào dòng Lãi để lại, chưa chia.</li>
        <li>Không tách ngắn hạn, dài hạn vì sổ cái không ghi thời hạn của từng khoản.</li>
        ${guiLaTien(d) && moDuoc('dong-tien') ? `<li>Tài khoản gửi có kỳ hạn trên ERPNext đặt loại Bank nên màn Dòng tiền tính nó là tiền. Ở đây nó nằm ở dòng Tiền gửi có kỳ hạn, đầu tư
            ngắn hạn.</li>` : ''}${CHUNG}`,
    'ket-qua': () => `<li>Doanh thu, chi phí lấy từ sổ cái, theo ngày ghi sổ. Doanh thu ở đây có thể khác doanh số ở các màn Kinh doanh, vốn cộng từ từng hoá đơn bán hàng.</li>
        <li>Bút toán kết chuyển cuối kỳ không tính là doanh thu hay chi phí, nên tháng đã khoá sổ vẫn hiện đúng lãi, lỗ.</li>
        <li>Chi phí lương ở đây gồm cả lương Ban lãnh đạo${moDuoc('nhan-su') ? ', khác mục Nhân sự &amp; lương' : ''}.</li>
        <li>Lãi không phải là tiền: bán chịu thì đã có doanh thu mà chưa có tiền.${moDuoc('dong-tien') ? ' Tiền thực thu, thực chi xem ở Dòng tiền.' : ''}</li>${CHUNG}`,
    'tai-khoan': () => `<li>Tăng, giảm là số ghi vào tài khoản trong kỳ. Tài sản và chi phí tăng khi ghi Nợ; nợ phải trả, vốn và doanh thu tăng khi ghi Có.</li>
        <li>Tài khoản 131, 331 và các khoản phải thu, phải trả khác ở đây là số đã trừ giữa người còn nợ và người trả trước. Bảng cân đối ghi riêng hai bên; mở sổ của
            tài khoản để thấy từng phần.</li>
        <li>Doanh thu, chi phí không kể bút toán kết chuyển cuối kỳ.</li>
        <li>Phiếu có lương, tạm ứng, hoàn chi của nhân viên chỉ hiện tổng từng ngày trong sổ của tài khoản, không hiện tên và số phiếu.</li>`,
};
/** Hai màn công nợ luôn là số hiện nay, kể cả chứng từ ghi ngày sau hôm nay: nói vì sao số nợ ở đây khác. */
function khacNo(d, xem) {
    const mang = xem === 'ket-qua' ? '' : [moDuoc('cong-no') && 'Phải thu', moDuoc('phai-tra') && 'Phải trả &amp; quỹ'].filter(Boolean).join(', ');
    if (d.period.to < d.meta.today) return mang ? `<li>Mục ${mang} luôn là số hiện nay, ở đây là số hết ngày ${K.ngay(d.period.to)}.</li>` : '';
    return d.meta.later ? `<li>Có ${fmtNum(d.meta.later)} chứng từ ghi ngày sau hôm nay, chưa tính ở đây.${mang ? ` Mục ${mang} thì tính cả, nên số nợ ở hai nơi có thể khác nhau.` : ''}</li>` : '';
}
const cachHtml = (d, xem) => `<details class="bc-card bc-tc-cach"><summary>Cách tính các số này</summary><ul>${CACH[xem](d)}${khacNo(d, xem)}</ul></details>`;

export async function render({ container, query, isCurrent }) {
    charts.destroy();
    const st = Object.assign(kyDau(query, false), { xem: THE.some(([k]) => k === query.xem) ? query.xem : THE[0][0], mo: new Set(daChon('mo') || []) });
    const moTien = moDuoc('dong-tien');   // sổ của tài khoản tiền là của mảng Dòng tiền
    st.duong = (t) => (t.key && (moTien || !t.cash) ? `#/bao-cao-tai-chinh/so?tk=${encodeURIComponent(t.key)}&ky=${st.ky}` : '');
    container.innerHTML = `<div class="bc-tc-the" id="tc-the">${tabs(THE.map(([key, label]) => ({ key, label })), st.xem, 'tc')}</div><div id="tc-ky"></div><div id="tc-than"></div>`;
    const than = document.getElementById('tc-than');
    const url = () => `#/bao-cao-tai-chinh?${[`xem=${st.xem}`, ...thamSo(st)].join('&')}`;
    const man = manKy({
        goc: document.getElementById('tc-ky'), than, st, isCurrent, url, coSo: () => st.xem !== 'tai-khoan', khoang: false,
        goi: () => api.call('bc.api.tc.get_statements', { ky: st.tuChon ? st.ky : undefined, so: st.so }),
        cho: skeleton(120) + skeleton(420),
        phu: (d) => {
            const { period: p, compare: c, balance: { compare: b } } = d;
            const so = (co, x) => `<span class="bc-tc-lien-chu">${co ? `so với ${x}` : `chưa so được với ${K.tenSo(p.key, c.key)}`}</span>`;
            if (st.xem === 'tai-khoan') return K.doan(p);
            if (st.xem === 'ket-qua') return `${K.doan(p)} ${so(c.has_data, K.doan(c))}`;
            return `Số dư hết ngày ${K.ngay(p.to)} ${so(b.has_data, b.opening ? `số dư ban đầu nhập ${thang(b.opening)}` : `hết ngày ${K.ngay(b.date)}`)}`;
        },
        ve: (d, song) => {
            charts.destroy();
            const dau = d.meta.first_day;
            if (!d.accounts.length && (!dau || d.period.to < dau)) {
                than.innerHTML = emptyState({ icon: '📭', title: 'Kỳ này sổ chưa có số',
                    message: dau ? `Sổ của công ty bắt đầu từ tháng ${Number(dau.slice(5, 7))}/${dau.slice(0, 4)}.` : 'Kế toán chưa ghi chứng từ nào.' });
                return null;
            }
            than.innerHTML = `${{ 'can-doi': canDoiHtml, 'ket-qua': ketQuaHtml, 'tai-khoan': taiKhoanHtml }[st.xem](d, st)}${cachHtml(d, st.xem)}`;
            document.getElementById('tc-tim')?.addEventListener('input', (e) => {
                nhoChon('tim', e.target.value || undefined);
                document.getElementById('tc-ds').innerHTML = dsTk(d, st, e.target.value);
            });
            veDongVua(than);
            return st.xem === 'ket-qua' ? bieuDo(d, song, (ky) => {
                man.doi({ ky });
                window.scrollTo(0, 0);   // bảng từng tháng ở cuối trang, số vừa đổi thì ở đầu trang
                document.querySelector('#tc-ky [data-ky-mo]').focus({ preventScroll: true });
            }) : null;
        },
    });
    bindTabs(document.getElementById('tc-the'), 'tc', (xem) => {
        st.xem = xem;
        doiDuong(url());
        man.veLai();
    });
    noiVaoSau(than);
    noiBang(than, st.mo, () => nhoChon('mo', st.mo.size ? [...st.mo] : undefined));
    await man.tai();
}

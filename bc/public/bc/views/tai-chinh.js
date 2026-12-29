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

// ─── Bảng cân đối ────────────────────────────────────────────────────────────
const BEN = { assets: ['Tài sản', 'công ty có gì'], liabilities: ['Nợ phải trả', 'công ty nợ ai'], equity: ['Vốn chủ sở hữu', 'phần của chủ công ty'] };
// Tiền, hàng mà âm là sổ ghi thiếu, không phải chuyện bình thường.
const AM = { cash: 'đang âm: sổ ghi chi nhiều hơn thu', stock: 'đang âm: sổ ghi xuất nhiều hơn nhập' };
const LECH = 1000;   // dưới một nghìn đồng là do làm tròn từng chứng từ, không phải ghi thiếu

function canDoiHtml(d, st) {
    const b = d.balance, { period: p, compare: c } = d, [ts, no, von] = b.sides, ten = K.tenKy(p.key), tam = von.lines.find((x) => x.key === 'temporary');
    if (!b.sides.some((s) => s.lines.length)) return emptyState({ icon: '📄', title: `Đến ${K.ngay(p.to)} sổ chưa có số nào` });
    const dv = donVi(b.sides.flatMap((s) => [s.amount, s.prev])), pt = ts.amount > 0 ? no.amount / ts.amount * 100 : null;
    const cot = [[p.running ? 'Đến nay' : `Cuối ${ten}`, K.ngay(p.to)], b.compare.has_data ? [c.key === 'year' ? 'Năm trước' : `Đầu ${ten}`, K.ngay(b.compare.date)] : null];
    const bang = (s) => `<div class="bc-card" id="cd-${s.key}"><div class="bc-card-head"><h2 class="bc-card-title">${BEN[s.key][0]} <span class="bc-tc-nghia">${BEN[s.key][1]}</span></h2></div>
        ${bangDong({ id: `b-${s.key}`, cot, dv, mo: st.mo, duong: st.duong, dong: [
            ...s.lines.map((x) => (AM[x.key] && x.amount < -0.5 ? { ...x, hint: AM[x.key], am: true } : x.key === 'retained' && co(b.year.profit) ? { ...x, hint: laiNam } : x)),
            { key: 'cong', label: `Cộng ${BEN[s.key][0].toLowerCase()}`, amount: s.amount, prev: s.prev, tong: true }] })}</div>`;
    const laiNam = `trong đó ${K.nhan(`nam-${b.year.from.slice(0, 4)}`).toLowerCase()} ${laiLo(b.year.profit)}`;
    const phan = (chu, s, ty) => `<span>${chu}<b>${tien(s.amount)}${pt === null ? '' : ` · ${fmtNum(ty)}%`}</b></span>`;
    return `<div id="tc-dau"><div class="bc-view-banner bc-tc-hero"><div>
            <div class="bc-view-banner-sub">Đến ${K.ngay(p.to)}, công ty có</div><div class="bc-tc-lon">${tien(ts.amount)}</div>
            ${pt === null ? '' : `<div class="bc-tc-hai-phan" aria-hidden="true"><i style="width:${Math.min(100, Math.max(0, pt)).toFixed(1)}%"></i></div>`}
            <div class="bc-tc-hai-chu">${phan('Nợ phải trả', no, pt)}${phan('Vốn chủ sở hữu', von, 100 - pt)}</div></div></div>
        ${Math.abs(b.diff) >= LECH ? `<div class="bc-alert bc-tc-bao">Hai bên lệch nhau ${tien(Math.abs(b.diff))}: sổ cái có chứng từ chỉ ghi một bên. Cần kế toán kiểm tra.</div>` : ''}
        ${tam && Math.abs(tam.amount) >= LECH ? `<div class="bc-alert bc-tc-bao">Kế toán chưa nhập đủ số dư ban đầu: còn lệch ${tien(Math.abs(tam.amount))} ở tài khoản tạm,
            nên bảng này chưa đúng hẳn.</div>` : ''}</div>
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
    const v = ln.before_tax.amount, truoc = ln.before_tax.prev, hieu = truoc === null ? 0 : v - truoc, thue = ln.income_tax?.amount;
    const cau = truoc === null ? `${K.hoa(K.tenSo(d.period.key, d.compare.key))} sổ chưa đủ số để so.`
        : Math.abs(hieu) < 5e4 ? `Bằng ${K.kySo(d)}.` : `${hieu > 0 ? 'Hơn' : 'Kém'} ${tien(Math.abs(hieu))} so với ${K.kySo(d)} (${laiLo(truoc)}).`;
    return `<div class="bc-view-banner bc-tc-hero ${v < 0 ? 'bc-tc-lo' : ''}"><div><div class="bc-view-banner-sub">${v < 0 ? 'Lỗ' : 'Lãi'} trước thuế, ${K.doan(d.period)}</div>
        <div class="bc-tc-lon">${tien(Math.abs(v))}</div><div class="bc-view-banner-sub">${cau}</div>
        ${co(thue) ? `<div class="bc-view-banner-sub">Trừ thuế thu nhập doanh nghiệp ${tien(thue)}, còn ${laiLo(ln.net.amount)}.</div>` : ''}</div></div>`;
}
function baoKq(d, ln) {
    const ra = [], f = d.income.full, t = d.income.missing;
    // Chi phí tháng nào cũng có mà tháng này không thấy: nói đích danh, kèm số của tháng trước để biết lãi đang cao hơn thực tế chừng nào.
    const thieu = t && `${t.accounts.slice(0, 3).map((a) => escapeHtml(a.name)).join(', ')}${t.accounts.length > 3 ? ` và ${t.accounts.length - 3} khoản khác` : ''}
        (tháng trước đó ${chuTien(t.amount)})`;
    if (d.period.running) {
        const cu = f && `${K.hoa(K.tenSo(d.period.key, d.compare.key))} đến ${K.ngay(d.compare.to, Number(f.to.slice(0, 4)))} ${laiLo(ln.before_tax.prev)},
            hết ${K.tenKy(d.period.key)} ${laiLo(f.before_tax)}.`;
        ra.push(`${K.hoa(K.tenKy(d.period.key))} này chưa hết. Lương, khấu hao và nhiều chi phí khác thường được ghi vào cuối tháng${
            thieu ? `, đến nay chưa thấy ${thieu}` : ''}.${cu ? ` ${cu}` : ''}`);
    } else if (thieu) ra.push(`${K.nhan(t.month)} không có ${thieu}. Nếu là kế toán chưa ghi thì lãi thực tế thấp hơn số ở đây.`);
    if (ln.net_revenue.amount > 0.5 && !co(ln.cost.amount) && !co(ln.making?.amount)) ra.push('Sổ của kỳ này chưa có giá vốn hàng bán, nên lãi ở đây cao hơn thực tế.');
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
    volume: ['Bán được nhiều hơn', 'Bán được ít hơn', (w) => `doanh thu thuần ${tuDen(w)}`],
    margin: ['Lãi gộp trên mỗi đồng bán cao hơn', 'Lãi gộp trên mỗi đồng bán thấp hơn', (w) => `bán 100 đồng lãi gộp ${dong100(w.to)} đồng, trước đó ${dong100(w.from)} đồng`],
    gross: ['Lãi gộp tăng', 'Lãi gộp giảm', tuDen],
    selling: ['Chi phí bán hàng giảm', 'Chi phí bán hàng tăng', tuDen],
    admin: ['Chi phí quản lý giảm', 'Chi phí quản lý tăng', tuDen],
    finance: ['Lãi vay, thu chi tài chính', 'Lãi vay, thu chi tài chính', () => ''],
    other: ['Thu nhập, chi phí khác', 'Thu nhập, chi phí khác', () => ''],
};
/** Nhiều nhất năm lý do lớn nhất, còn lại gộp một dòng: cộng cả bảng luôn đúng bằng phần chênh ở tiêu đề. */
function viSaoHtml(d) {
    const ds = d.income.why || [], xep = ds.slice().sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect)), tong = ds.reduce((a, w) => a + w.effect, 0);
    const lon = xep.filter((w, i) => i < 5 && Math.abs(w.effect) >= Math.max(5e5, Math.abs(xep[0].effect) * 0.03));
    const con = xep.filter((w) => !lon.includes(w)).reduce((a, w) => a + w.effect, 0);
    if (!lon.length) return '';
    const dong = (ten, phu, v) => `<li><span>${ten}${phu ? `<small>${phu}</small>` : ''}</span><b class="${v >= 0 ? 'bc-up' : 'bc-down'}">${tienDau(v)}</b></li>`;
    return `<div class="bc-card" id="tc-vi-sao"><div class="bc-card-head"><h2 class="bc-card-title">Vì sao lãi ${tong >= 0 ? 'hơn' : 'kém'}
            ${K.tenSo(d.period.key, d.compare.key)} ${chuTien(Math.abs(tong))}</h2></div>
        <ul class="bc-tc-vi-sao">${lon.map((w) => dong(VI_SAO[w.key][w.effect >= 0 ? 0 : 1], VI_SAO[w.key][2](w), w.effect)).join('')}
        ${Math.abs(con) >= 5e4 ? dong('Các khoản khác', '', con) : ''}</ul></div>`;
}

function ketQuaHtml(d, st) {
    const lines = d.income.lines, ln = Object.fromEntries(lines.map((x) => [x.key, x])), dong = gonDong(lines);
    if (!lines.some((x) => co(x.amount) || co(x.prev))) {
        return `${emptyState({ icon: '📄', title: 'Kỳ này chưa có doanh thu, chi phí', message: 'Kế toán chưa ghi hoá đơn, chi phí nào của kỳ này.' })}<div class="bc-card" id="tc-bd"></div>`;
    }
    const R = ln.net_revenue.amount > 0.5 ? ln.net_revenue.amount : 0, khacNam = d.period.to.slice(0, 4) !== d.compare.to.slice(0, 4);
    const tyLe = (x) => (R && PHAN_TRAM.includes(x.key) && co(x.amount) ? `${fmtNum(x.amount / R * 100)}% doanh thu` : '');
    return `<div id="tc-dau">${dauKq(d, ln)}${baoKq(d, ln)}</div>
        <div class="bc-tc-kq">${viSaoHtml(d)}
            <div class="bc-card" id="tc-bang"><div class="bc-card-head"><h2 class="bc-card-title">Kết quả kinh doanh</h2></div>
                ${bangDong({ id: 'kq', dv: donVi(lines.flatMap((x) => [x.amount, x.prev])), mo: st.mo, duong: st.duong, chia: R,
                    cot: [K.tenCot(d.period.key, d.period, khacNam), d.compare.has_data ? K.tenCot(d.period.key, d.compare, khacNam) : null],
                    dong: dong.map((x) => ({ ...x, hint: tyLe(x), tot: KHEN.includes(x.key) ? 1 : 0 })) })}
                ${d.income.closed ? `<div class="bc-tc-ghi">Đã bỏ ra ${fmtNum(d.income.closed)} bút toán kết chuyển cuối kỳ: đó là việc khoá sổ, không phải doanh thu hay chi phí.</div>` : ''}</div>
            <div class="bc-card" id="tc-bd"></div></div>`;
}

/** Lãi lỗ từng tháng, đến tháng cuối của kỳ đang xem. */
async function bieuDo(d, song, chonKy) {
    const el = document.getElementById('tc-bd'), dau = d.income.months.findIndex((m) => m.has_data), ms = dau < 0 ? [] : d.income.months.slice(dau);   // bỏ các tháng trước khi có sổ
    if (ms.length < 2) { el.hidden = true; return; }
    const cuoi = d.period.running ? ' Tháng cuối chưa hết.' : '';
    el.innerHTML = `<div class="bc-card-head"><h2 class="bc-card-title">Lãi, lỗ ${ms.length} tháng gần nhất</h2></div>
        <div class="bc-tc-ghi bc-tc-ghi-dau">Tỷ đồng, trước thuế. Cột đỏ hướng xuống là lỗ.${cuoi}</div>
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
    const ty = (v) => (v / 1e9).toFixed(Math.abs(v) >= 9.95e8 || Math.abs(v) >= 5e7 ? 1 : 2).replace('.', ','), am = (c) => ms[c.dataIndex].before_tax < 0;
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
                    font: { size: 10, weight: 700 }, color: '#1e1b4b', formatter: ty },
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
    return NHOM.map(([nhom, ten]) => {
        const rows = ds.filter((r) => r.group === nhom), lai = nhom === 'income' || nhom === 'expense';   // doanh thu, chi phí không có số dư đầu kỳ
        const phu = (r) => mau(escapeHtml(r.no), escapeHtml(r.hint || ''), co(r.inc) && (!lai || co(r.dec)) && `tăng ${chuTien(r.inc)}`,
            co(r.dec) && `giảm ${chuTien(r.dec)}`, !co(r.inc) && !co(r.dec) && 'kỳ này không đổi');
        const hang = (r) => {
            const url = st.duong(r), chu = `<span class="bc-tc-ten">${escapeHtml(r.name)}<small class="bc-tc-hep">${phu(r)}</small>
                <small class="bc-tc-rong">${escapeHtml([r.no, r.hint].filter(Boolean).join(', '))}</small></span>`;
            return `<tr class="${url ? 'bc-tc-bam' : ''}"><th scope="row">${url ? `<a class="bc-tc-nut" data-sau="${escapeHtml(r.key)}" href="${url}">${chu}</a>`
                : `<span class="bc-tc-nut">${chu}</span>`}</th>${lai ? '' : o(r.opening)}${o(r.inc)}${o(r.dec)}
                <td class="bc-tc-nay">${tien(r.closing)}<span class="bc-tc-mui" aria-hidden="true">${url ? '›' : ''}</span></td></tr>`;
        };
        return rows.length ? `<div class="bc-card" id="tk-${nhom}"><div class="bc-card-head"><h2 class="bc-card-title">${ten} <span class="bc-tc-nghia bc-tc-hep-i">${
            lai ? 'trong kỳ' : `còn đến ${K.ngay(d.period.to)}`}</span></h2></div><table class="bc-tc-bang bc-tc-ds">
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
const CACH = {
    'can-doi': `<li>Số lấy từ sổ cái của kế toán, tính đến hết ngày cuối kỳ. Tài sản luôn bằng nợ phải trả cộng vốn chủ sở hữu.</li>
        <li>Khách còn nợ nằm ở Tài sản, khách trả trước nằm ở Nợ phải trả, không trừ cho nhau. Nhà cung cấp cũng vậy. Báo cáo Balance Sheet của ERPNext thì
            trừ sẵn, nên từng dòng có thể khác, tổng vốn vẫn như nhau.</li>
        <li>Lãi, lỗ của những tháng chưa kết chuyển đã cộng sẵn vào dòng Lãi để lại, chưa chia.</li>
        <li>Không tách ngắn hạn, dài hạn vì sổ cái không ghi thời hạn của từng khoản.</li>${CHUNG}`,
    'ket-qua': `<li>Doanh thu, chi phí lấy từ sổ cái, theo ngày ghi sổ. Doanh thu ở đây có thể khác doanh số ở các màn Kinh doanh, vốn cộng từ từng hoá đơn bán hàng.</li>
        <li>Bút toán kết chuyển cuối kỳ không tính là doanh thu hay chi phí, nên tháng đã khoá sổ vẫn hiện đúng lãi, lỗ.</li>
        <li>Chi phí lương ở đây gồm cả lương Ban lãnh đạo, khác mục Nhân sự &amp; lương.</li>${CHUNG}`,
    'tai-khoan': `<li>Tăng, giảm là số ghi vào tài khoản trong kỳ. Tài sản và chi phí tăng khi ghi Nợ; nợ phải trả, vốn và doanh thu tăng khi ghi Có.</li>
        <li>Phiếu có lương, tạm ứng, hoàn chi của nhân viên chỉ hiện tổng từng ngày trong sổ của tài khoản, không hiện tên và số phiếu.</li>`,
};
const cachHtml = (d, xem) => `<details class="bc-card bc-tc-cach"><summary>Cách tính các số này</summary><ul>${CACH[xem]}
    ${d.meta.later ? `<li>Có ${fmtNum(d.meta.later)} chứng từ ghi ngày sau hôm nay, chưa tính vào đâu cả.</li>` : ''}</ul></details>`;

export async function render({ container, query, isCurrent }) {
    charts.destroy();
    const st = Object.assign(kyDau(query, false), { xem: THE.some(([k]) => k === query.xem) ? query.xem : THE[0][0], mo: new Set(daChon('mo') || []) });
    const moTien = moDuoc('dong-tien');   // sổ của tài khoản tiền là của mảng Dòng tiền
    st.duong = (t) => (t.key && (moTien || !t.cash) ? `#/bao-cao-tai-chinh/so?tk=${encodeURIComponent(t.key)}&ky=${st.ky}` : '');
    container.innerHTML = `<div class="bc-tc-the" id="tc-the">${tabs(THE.map(([key, label]) => ({ key, label })), st.xem, 'tc')}</div><div id="tc-ky"></div><div id="tc-than"></div>`;
    const than = document.getElementById('tc-than');
    const url = () => `#/bao-cao-tai-chinh?${[`xem=${st.xem}`, ...thamSo(st)].join('&')}`;
    const man = manKy({
        goc: document.getElementById('tc-ky'), than, st, isCurrent, url, coSo: true, khoang: false,
        goi: () => api.call('bc.api.tc.get_statements', { ky: st.tuChon ? st.ky : undefined, so: st.so }),
        cho: skeleton(120) + skeleton(420),
        phu: (d) => {
            const { period: p, compare: c, balance: b } = d, thieu = `${K.tenSo(p.key, c.key)}: sổ chưa đủ số`, so = (x) => `<span class="bc-tc-lien-chu">so với ${x}</span>`;
            if (st.xem === 'tai-khoan') return K.doan(p);
            if (st.xem === 'ket-qua') return `${K.doan(p)} ${so(c.has_data ? K.doan(c) : thieu)}`;
            return `Số ở ngày ${K.ngay(p.to)} ${so(!b.compare.has_data ? thieu : c.key === 'year' ? K.ngay(b.compare.date) : `đầu ngày ${K.ngay(b.compare.date)}`)}`;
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
            return st.xem === 'ket-qua' ? bieuDo(d, song, (ky) => man.doi({ ky })) : null;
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

// #/dong-tien: tiền vào từ đâu, ra cho việc gì, từng tài khoản vào ra bao nhiêu và còn lại bao nhiêu. Một lượt gọi bc.api.dt.get_overview(ky, so).
// Bấm một tài khoản → sổ của nó (views/so-tai-khoan.js), bấm một khoản → khoản đó gồm những gì (views/khoan-tien.js). Kỳ ở ?ky=, so với kỳ nào ở ?so=.

import * as api from '../lib/api.js';
import * as K from '../lib/ky.js';
import { escapeHtml, fmtNum } from '../lib/format.js';
import { chuTien, hon, mau, tien, tienDau } from '../lib/tien.js';
import { chartRegistry, loadChartLib } from '../lib/chart.js';
import { thuLai } from '../lib/loi.js';
import { noiVaoSau, veDongVua } from '../lib/vao-sau.js';
import { skeleton } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { statCard } from '../components/stat-card.js';
import { kyDau, manKy, thamSo } from '../components/chon-ky.js';
import { noiBang } from '../components/bang-dong.js';

const charts = chartRegistry();
const co = (v) => Math.abs(v) > 0.5;

function dauHtml(d) {
    const t = d.totals, doi = t.closing - t.opening, sot = d.untyped.map((a) => `${escapeHtml(a.name)}${a.no ? ` (${escapeHtml(a.no)})` : ''} ${chuTien(a.closing)}`);
    const truoc = (nay, cu) => (cu === null ? [] : [[K.hoa(K.kySo(d)), [chuTien(cu), hon(nay, cu)].filter(Boolean).join(', ')]]);
    return `<div class="bc-tc-dau-trang">
            <div class="bc-view-banner bc-tc-hero"><div>
                <div class="bc-view-banner-sub">Còn lại đến ${K.ngay(d.period.to)}</div>
                <div class="bc-tc-lon">${tien(t.closing)}</div>
                <div class="bc-view-banner-sub">${mau(`Ngân hàng ${tien(t.bank)}`, `Tiền mặt ${tien(t.cash)}`)}</div>
                <div class="bc-view-banner-sub">Đầu kỳ có ${tien(t.opening)}, trong kỳ ${co(doi) ? `${doi > 0 ? 'thêm' : 'bớt'} ${tien(Math.abs(doi))}` : 'không đổi'}</div></div></div>
            ${statCard({ label: 'Tiền vào', tone: 'success', value: tien(t.in), rows: truoc(t.in, t.prev_in) })}
            ${statCard({ label: 'Tiền ra', tone: 'warning', value: tien(t.out), rows: truoc(t.out, t.prev_out) })}
        </div>
        ${co(t.moved) ? `<div class="bc-tc-ghi">Ngoài ra đã chuyển ${tien(t.moved)} qua lại giữa các tài khoản của công ty. Đó chỉ là đổi chỗ, không tính vào
            tiền vào, tiền ra.${co(t.transfer) ? ` Còn ${tien(Math.abs(t.transfer))} ${t.transfer < 0 ? 'đã chuyển đi nhưng chưa ghi ở nơi nhận' : 'đã nhận nhưng chưa ghi ở nơi chuyển'}.` : ''}</div>` : ''}
        ${sot.length ? `<div class="bc-alert bc-tc-bao">Chưa tính ở đây vì trên ERPNext chưa đặt loại Cash hoặc Bank: ${sot.join(', ')}.
            Cần kế toán đặt loại cho tài khoản đó.</div>` : ''}`;
}

function taiKhoanHtml(d) {
    if (!d.accounts.length) return emptyState({ icon: '🏦', title: 'Chưa có tài khoản tiền nào có số', message: 'Trên ERPNext, tài khoản tiền là tài khoản có loại Cash hoặc Bank.' });
    const o = (v, viet = tien) => `<td class="bc-tc-rong">${co(v) ? viet(v) : '<span class="bc-tc-mo">0</span>'}</td>`, t = d.totals;
    const chuyen = (v) => co(v) && (v > 0 ? `chuyển đến ${chuTien(v)}` : `chuyển đi ${chuTien(-v)}`);
    const vaoRa = (a) => (co(a.in) || co(a.out) || co(a.transfer) ? mau(`vào <b class="bc-tc-c-vao">${chuTien(a.in)}</b>`, `ra <b class="bc-tc-c-ra">${chuTien(a.out)}</b>`,
        chuyen(a.transfer)) : 'kỳ này không có thu chi');
    return `<table class="bc-tc-bang bc-tc-ds"><thead class="bc-tc-rong"><tr><th scope="col">Tài khoản</th><th scope="col">Đầu kỳ</th><th scope="col">Tiền vào</th>
            <th scope="col">Tiền ra</th><th scope="col">Chuyển nội bộ</th><th scope="col">Còn lại</th></tr></thead>
        <tbody>${d.accounts.map((a) => `<tr class="bc-tc-bam"><th scope="row"><a class="bc-tc-nut" data-sau="tk-${escapeHtml(a.key)}"
                href="#/dong-tien/so?tk=${encodeURIComponent(a.key)}&ky=${d.period.key}"><span class="bc-tc-ten">${escapeHtml(a.name)}<small class="bc-tc-hep">${vaoRa(a)}</small></span></a></th>
            ${o(a.opening)}${o(a.in)}${o(a.out)}${o(a.transfer, tienDau)}
            <td class="bc-tc-nay ${a.closing < -0.5 ? 'bc-tc-am' : ''}">${tien(a.closing)}<span class="bc-tc-mui" aria-hidden="true">›</span></td></tr>`).join('')}
        ${d.accounts.length > 1 ? `<tr class="bc-tc-tong"><th scope="row"><span class="bc-tc-nut">Tổng</span></th>${o(t.opening)}${o(t.in)}${o(t.out)}${o(t.transfer, tienDau)}
            <td class="bc-tc-nay">${tien(t.closing)}<span class="bc-tc-mui"></span></td></tr>` : ''}</tbody></table>
        ${d.hidden_accounts ? `<div class="bc-tc-ghi">${fmtNum(d.hidden_accounts)} tài khoản không có số nào trong kỳ, không hiện ở đây.</div>` : ''}`;
}

const phanTram = (x) => `${x < 0.005 ? 'dưới 1' : x > 0.995 && x < 1 ? 'hơn 99' : fmtNum(x * 100)}%`;
/** Các khoản tiền vào (chieu = in) hay tiền ra (out), khoản lớn trước, thanh dài theo khoản lớn nhất. */
function khoanHtml(d, chieu) {
    const ds = d[`${chieu}_groups`].filter((x) => co(x.amount)), tong = ds.reduce((a, x) => a + x.amount, 0), lon = Math.max(0, ...ds.map((x) => x.amount));
    const truoc = K.tenSo(d.period.key, d.compare.key);
    return `${ds.length ? '' : `<div class="bc-tc-trong">Kỳ này chưa có tiền ${chieu === 'in' ? 'vào' : 'ra'}.</div>`}${ds.map((x) => `
        <a class="bc-tc-khoan" data-sau="${chieu}-${x.key}" href="#/dong-tien/khoan?k=${x.key}&chieu=${chieu}&ky=${d.period.key}">
        <span>${escapeHtml(x.label)}</span><b>${tien(x.amount)}<span class="bc-tc-mui" aria-hidden="true">›</span></b>
        <span class="bc-tc-thanh" aria-hidden="true"><i class="${chieu === 'in' ? 'bc-tc-vao' : 'bc-tc-ra'}" style="width:${Math.max(1, x.amount / lon * 100).toFixed(1)}%"></i></span>
        <small>${phanTram(x.amount / tong)}${x.prev === null ? '' : ` · ${truoc} ${co(x.prev) ? chuTien(x.prev) : 'không có'}`}</small></a>`).join('')}${conCo(d, chieu, truoc)}`;
}
/** Khoản chỉ kỳ trước mới có: nói ra, không thì tổng của kỳ trước ở đầu trang không khớp với danh sách này. */
function conCo(d, chieu, truoc) {
    const ds = d[`${chieu}_groups`].filter((x) => !co(x.amount) && co(x.prev)).sort((a, b) => b.prev - a.prev), con = ds.length - 4;
    const ten = (x) => `${x.label.charAt(0).toLowerCase()}${x.label.slice(1)} ${chuTien(x.prev)}`;
    return ds.length ? `<div class="bc-tc-ghi">${K.hoa(truoc)} còn có: ${ds.slice(0, 4).map((x) => escapeHtml(ten(x))).join('; ')}${con > 0 ? ` và ${con} khoản khác` : ''}.</div>` : '';
}

const TUNG = { day: 'từng ngày', week: 'từng tuần', month: 'từng tháng' };
async function bieuDo(d, song) {
    const el = document.getElementById('dt-bd'), rows = d.buckets.rows, don = d.buckets.unit, thap = d.totals.low;
    if (rows.length < 2 || !rows.some((r) => r.in || r.out)) { el.hidden = true; return; }   // một ngày: hai ô số ở trên đã nói hết
    el.innerHTML = `<div class="bc-card-head"><h2 class="bc-card-title">Tiền vào, tiền ra ${TUNG[don]}</h2></div>
        ${thap ? `<div class="bc-tc-ghi bc-tc-ghi-dau">Cuối ngày ${K.ngay(thap.date)} còn ít tiền nhất: ${tien(thap.balance)}.</div>` : ''}
        <div class="bc-tc-chu-giai"><span><i class="bc-tc-vao"></i>Tiền vào (cột lên)</span><span><i class="bc-tc-ra"></i>Tiền ra (cột xuống)</span></div>
        <div class="bc-chart-wrap" style="height:220px"><canvas role="img"
            aria-label="Tiền vào, tiền ra ${TUNG[don]}. Tổng vào ${chuTien(d.totals.in)}, tổng ra ${chuTien(d.totals.out)}."></canvas></div>`;
    let Chart;
    try { Chart = await loadChartLib(); } catch (e) {
        if (!song()) return;
        el.querySelector('.bc-chart-wrap').innerHTML = errorState(e, 'Không tải được biểu đồ');
        thuLai(el, () => bieuDo(d, song));
        return;
    }
    if (!song()) return;
    const cot = (r) => (don === 'month' ? `T${Number(r.from.slice(5, 7))}` : K.ngay(r.from, Number(r.from.slice(0, 4))));
    const doan = (r) => (don === 'month' && r.from.endsWith('-01') ? K.nhan(r.from.slice(0, 7)) : K.doan(r));
    charts.add(new Chart(el.querySelector('canvas'), {
        type: 'bar',
        data: { labels: rows.map(cot), datasets: [
            { label: 'Tiền vào', data: rows.map((r) => r.in), backgroundColor: '#10b981', borderRadius: 3, stack: 'a' },
            { label: 'Tiền ra', data: rows.map((r) => -r.out), backgroundColor: '#f59e0b', borderRadius: 3, stack: 'a' }] },
        options: {
            animation: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { display: false }, tooltip: { callbacks: {
                title: (i) => doan(rows[i[0].dataIndex]),
                label: (i) => `${i.dataset.label}: ${chuTien(Math.abs(i.raw))}`,
                footer: (i) => `Còn lại: ${chuTien(rows[i[0].dataIndex].closing)}`,
            } } },
            scales: {
                x: { stacked: true, grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 8 } },
                y: { stacked: true, border: { display: false }, grid: { color: '#ece9f7', drawBorder: false }, ticks: { maxTicksLimit: 6, callback: (v) => chuTien(Math.abs(v)) } },
            },
        },
    }));
}

const CACH = `<details class="bc-card bc-tc-cach"><summary>Cách tính các số này</summary><ul>
    <li>Tiền là tiền mặt và tiền gửi ngân hàng ghi trong sổ cái của kế toán, cùng các tài khoản với mục Phải trả &amp; quỹ. Tiền gửi có kỳ hạn xem ở Báo cáo tài
        chính, thẻ Bảng cân đối.</li>
    <li>Chuyển từ tài khoản này sang tài khoản khác của công ty không tính vào tiền vào, tiền ra.</li>
    <li>Mỗi khoản xếp nhóm theo tài khoản đối ứng kế toán ghi trên chứng từ. Thuế GTGT đi cùng món hàng, chi phí đã mua.</li>
    <li>Chứng từ kế toán chưa ghi, hoặc ghi ngày sau hôm nay, thì chưa có ở đây, nên số có thể khác số ở ngân hàng.</li>
    <li>Phiếu có lương, tạm ứng, hoàn chi của nhân viên chỉ hiện tổng từng ngày, không hiện tên và số phiếu.</li></ul></details>`;

export async function render({ container, query, isCurrent }) {
    charts.destroy();
    const st = kyDau(query);
    container.innerHTML = '<div id="dt-ky"></div><div id="dt-than"></div>';
    const than = document.getElementById('dt-than');
    const man = manKy({
        goc: document.getElementById('dt-ky'), than, st, isCurrent, coSo: true,
        url: () => ['#/dong-tien', thamSo(st).join('&')].filter(Boolean).join('?'),
        goi: () => api.call('bc.api.dt.get_overview', { ky: st.tuChon ? st.ky : undefined, so: st.so }),
        cho: skeleton(120) + skeleton(70) + skeleton(300, 2),
        phu: (d) => `${K.doc(d.period.key).loai === 'khoang' ? '' : K.doan(d.period)} <span class="bc-tc-lien-chu">so với ${d.compare.has_data ? K.doan(d.compare)
            : `${K.tenSo(d.period.key, d.compare.key)}: sổ chưa đủ số`}</span>`,
        ve: (d, song) => {
            charts.destroy();
            const dauSo = d.meta.first_day;
            if (!d.accounts.length && (!dauSo || d.period.to < dauSo)) {
                than.innerHTML = emptyState({ icon: '📭', title: 'Kỳ này sổ chưa có số',
                    message: dauSo ? `Sổ của công ty bắt đầu từ ${K.ngay(dauSo)}.` : 'Kế toán chưa ghi chứng từ nào.' });
                return null;
            }
            than.innerHTML = `<div id="dt-dau">${dauHtml(d)}</div>
                <div class="bc-card" id="dt-tk"><div class="bc-card-head"><h2 class="bc-card-title">Tiền vào, tiền ra từng tài khoản</h2></div>${taiKhoanHtml(d)}</div>
                <div class="bc-tc-hai"><div class="bc-card" id="dt-ra"><div class="bc-card-head"><h2 class="bc-card-title">Tiền ra cho việc gì</h2></div>${khoanHtml(d, 'out')}</div>
                    <div class="bc-card" id="dt-vao"><div class="bc-card-head"><h2 class="bc-card-title">Tiền vào từ đâu</h2></div>${khoanHtml(d, 'in')}</div>
                    <div class="bc-card" id="dt-bd"></div></div>${CACH}`;
            veDongVua(than);
            return bieuDo(d, song);
        },
    });
    noiVaoSau(than);
    noiBang(than, new Set(), () => {});
    await man.tai();
}

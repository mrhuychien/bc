// #/lich-su — Lịch sử bán hàng: doanh số các năm tài chính, số hệ thống cũ (theo tháng, đến hết tháng mốc) ghép số hệ thống
// mới. Năm tab — Tổng quan · Mùa Tết (bc.api.ls.get_overview), Khách hàng · Sản phẩm · Tỉnh thành (bc.api.ls.get_matrix) — và
// ô chọn kênh; tab + kênh nằm trên URL (#/lich-su?t=khach&k=npp) để chia sẻ link và để nút ↻ của khung tải lại đúng chỗ.
//
// Luật hiển thị: năm / mùa / tháng ĐANG CHẠY luôn ghi "(đến dd/mm)" và không bao giờ đem so với kỳ trọn; kỳ thiếu tháng cũng
// ghi rõ thiếu gì; "—" = không so được / không có số. Tháng đầu năm tài chính, tháng đầu mùa Tết và tháng mốc đều lấy từ
// phản hồi của máy chủ, không viết cứng ở đây.

import * as api from '../lib/api.js';
import { calcGrowth, debounce, escapeHtml, fmtDate, fmtMoney, fmtMoneyFull, fmtNum, fmtPct, growthClass, growthText } from '../lib/format.js';
import { loadChartLib, chartRegistry } from '../lib/chart.js';
import { statCard } from '../components/stat-card.js';
import { tabs, bindTabs } from '../components/tabs.js';
import { dataTable } from '../components/data-table.js';
import { showModal } from '../components/modal.js';
import { skeleton, skeletonGrid } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { thuLai } from '../lib/loi.js';

const CHANNELS = [['', 'Tất cả'], ['npp', 'NPP'], ['mt', 'MT'], ['dulich', 'Du lịch'], ['showroom', 'Showroom'], ['khac', 'Khác']];
const CH_LABEL = Object.fromEntries(CHANNELS.slice(1));
const CH_COLOR = { npp: '#7c3aed', mt: '#ec4899', dulich: '#f59e0b', showroom: '#10b981', khac: '#64748b' };   // như màn Theo ngày
const KIND_COLOR = { tet: '#ec4899', traditional: '#7c3aed', other: '#f59e0b' };   // như màn Tồn kho
const TABS = [['tong-quan', 'Tổng quan'], ['tet', 'Mùa Tết'], ['khach', 'Khách hàng'], ['hang', 'Sản phẩm'], ['tinh', 'Tỉnh thành']];
const MONEY = [['sales', 'Bán ra'], ['net', 'Thực bán']];
// Ba bảng "× năm tài chính": of = tên dòng, id = mã tìm kèm tên, m = các số đo (số đầu là mặc định), one = từ đếm dòng.
const DIMS = {
    khach: { of: (r) => r.customer || r.customer_id || '(không rõ)', id: (r) => (String(r.customer_id).startsWith('ls:') ? '' : r.customer_id),
        m: MONEY, col: 'Khách', one: 'khách', by: 'khách hàng', find: 'Tên hoặc mã khách' },
    hang: { of: (r) => r.item_name || r.item_code || '(không rõ)', id: (r) => r.item_code, m: [['qty', 'Hộp'], ...MONEY],
        col: 'Sản phẩm', one: 'mã', by: 'mã hàng', find: 'Tên hoặc mã hàng' },
    tinh: { of: (r) => r.province || 'Khác', id: () => '', m: MONEY,
        col: 'Tỉnh thành', one: 'tỉnh', by: 'tỉnh thành', find: 'Tên tỉnh' },
};
const KINDS = [['', 'Tất cả'], ['tet', 'Hàng Tết'], ['traditional', 'Truyền thống'], ['other', 'Khác']];
const WIDE = '(min-width: 900px)';     // từ bề rộng này biểu đồ là cột đứng; hẹp hơn là thanh ngang (đọc được nhãn mười năm)
const XWIDE = '(min-width: 1100px)';   // từ bề rộng này bảng thêm các năm cũ hơn và cột Tổng
// Tỷ trọng tháng: MỘT màu tím, nhạt → đậm (các bậc sáng dần đều); vị trí 0 → 1 = 0% → tỷ trọng cao nhất trên lưới.
const RAMP = ['#f5f3ff', '#ddd6fe', '#c4b5fd', '#a78bfa', '#8b5cf6', '#7c3aed', '#5b21b6', '#3b0764'];

const charts = chartRegistry();
let redraw = null;   // vẽ lại lượt mở màn hiện tại (từ phản hồi đã tải) khi bề rộng qua ngưỡng: xoay máy, kéo cửa sổ
[WIDE, XWIDE].forEach((mq) => matchMedia(mq).addEventListener?.('change', () => redraw?.()));   // ?.: Safari trước bản 14 chưa có

// ─── Chữ và số ───────────────────────────────────────────────────────────────
const dash = '<span class="bc-muted">—</span>';
const has = (v) => v !== null && v !== undefined;
const money = (v) => `<span title="${fmtMoneyFull(v)}">${fmtMoney(v)}</span>`;
const grow = (v) => `<span class="${growthClass(v)}">${growthText(v)}</span>`;
/** Chữ nhỏ dưới một con số / một nhãn; nhiều vế thì mỗi vế một dòng: "đến 15/12," / "thiếu T5". */
function sub(...parts) {
    const text = parts.filter(Boolean).map((x) => escapeHtml(x));
    return text.length ? `<span class="ls-sub">${text.join(', <br>')}</span>` : '';
}
// Chữ thường → HTML, cụm số không bao giờ gãy dòng ở giữa: "2025–26", "(đến 15/12)", "24,6 tr", "(05–06/2026)"; dấu "·" dính
// với cụm đứng trước nó (dòng dưới không mở đầu bằng dấu ngăn).
const NUMERIC = /(\([^()\d]{0,12}\d[^()]{0,16}\)|\d[\d.,/]*(?:–\d[\d/]*)?(?:%|k\b| (?:tỷ|tr)(?!\p{L}))?)/u;
const flow = (text) => String(text).replace(/ · /g, '\u00a0· ').split(NUMERIC)
    .map((s, i) => (i % 2 ? `<span class="ls-nb">${escapeHtml(s)}</span>` : escapeHtml(s))).join('');
const dm = (iso) => fmtDate(iso, true);                              // "15/12"
const monthYear = (ym) => `${ym.slice(5, 7)}/${ym.slice(0, 4)}`;     // "2026-04" → "04/2026"
const tMonth = (ym) => `T${Number(ym.slice(5, 7))}`;                 // "2025-12" → "T12"
/** Tên các tháng (đã xếp tăng dần); từ ba tháng liền nhau thì ghi gộp: "T3, T4" · "T5–T10" · "T11, T3–T6". */
function tMonths(yms) {
    const runs = [];
    yms.forEach((ym) => {
        const run = runs[runs.length - 1];
        if (run && shiftYm(run[run.length - 1], 1) === ym) run.push(ym); else runs.push([ym]);
    });
    return runs.map((r) => (r.length > 2 ? `${tMonth(r[0])}–${tMonth(r[r.length - 1])}` : r.map(tMonth).join(', '))).join(', ');
}
const shortFy = (label) => String(label).replace(/^\d\d(\d\d–)/, '$1');   // "2025–26" → "25–26"; "2025" giữ nguyên
// Tìm không dấu: "da nang" khớp "Đà Nẵng"; nhiều khoảng trắng coi như một.
const norm = (s) => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd').toLowerCase()
    .replace(/\s+/g, ' ').trim();

function shiftYm(ym, n) {
    const i = Number(ym.slice(0, 4)) * 12 + Number(ym.slice(5, 7)) - 1 + n;
    return `${Math.floor(i / 12)}-${String(i % 12 + 1).padStart(2, '0')}`;
}

/** Tháng ym có ĐỦ số không: tháng hở (meta.gap — sau mốc mà hệ thống mới chưa bán đều) và tháng trước tháng đầu số cũ được dùng
 *  có thể vẫn mang vài hoá đơn lẻ của hệ thống mới, không phải số của cả tháng. */
const isFull = (ov, ym) => ym >= ov.meta.first && !ov.meta.gap.includes(ym);

/** Tháng đầu lấy số của hệ thống mới: ngay sau mốc, hoặc sau tháng hở cuối cùng; null khi nó chưa có tháng nào đủ số. */
function liveFrom(ov) {
    const { cutover, gap, today } = ov.meta, ym = shiftYm(gap.length ? gap[gap.length - 1] : cutover, 1);
    return ym <= today.slice(0, 7) ? ym : null;
}

/** Vì sao một năm TC chưa trọn, mỗi lý do một vế: "đến 15/12" (đang chạy) hoặc "từ 01/2023" (số cũ bắt đầu giữa năm), rồi
 *  "thiếu T5" / "thiếu 2 tháng" (tháng hở của năm đó); trọn → []. year: dòng năm của get_overview hoặc của get_matrix (bản này
 *  không có ngày đầu / cuối năm). */
function yearMarks(ov, year) {
    if (year.complete) return [];
    const { first, gap, today } = ov.meta, y = ov.years.find((x) => x.fy === year.fy);
    const holes = y ? gap.filter((ym) => ym >= y.start.slice(0, 7) && ym <= y.end) : [];
    const marks = [
        year.running ? `đến ${dm(today)}` : (y && y.start.slice(0, 7) < first ? `từ ${monthYear(first)}` : ''),
        holes.length > 1 ? `thiếu ${holes.length} tháng` : (holes.length ? `thiếu ${tMonth(holes[0])}` : ''),
    ].filter(Boolean);
    return marks.length ? marks : ['chưa đủ tháng'];
}

/** Vì sao một mùa Tết chưa trọn, như yearMarks: "đến 15/01" · "từ 01/2023", rồi "thiếu T11, T12" (tháng hở của mùa đó);
 *  trọn → []. Mùa đã qua chỉ vì một lý do: "thiếu T11, T12" hoặc "chỉ có T1", bên nào ít tháng hơn thì ghi. */
function seasonMarks(ov, s) {
    if (s.complete) return [];
    const { first, gap, today, season_start_month: start } = ov.meta, all = [];
    let ym = `${s.tet_year - 1}-${String(start).padStart(2, '0')}`;
    for (; ym <= s.tet_date.slice(0, 7); ym = shiftYm(ym, 1)) all.push(ym);
    const holes = all.filter((x) => gap.includes(x)), missing = holes.length ? [`thiếu ${tMonths(holes)}`] : [];
    if (s.running) return [`đến ${dm(today)}`, ...missing];
    if (holes.length && all[0] < first) return [`từ ${monthYear(first)}`, ...missing];
    const have = all.filter((x) => isFull(ov, x)), lack = all.filter((x) => !isFull(ov, x));
    return [lack.length <= have.length ? `thiếu ${lack.map(tMonth).join(', ')}` : `chỉ có ${have.map(tMonth).join(', ')}`];
}

/** Các lý do trong ngoặc, sau tên năm / mùa: " (đến 15/12)", " (đến 15/12, thiếu 4 tháng)" — chỉ gãy dòng giữa hai vế. */
const inParens = (marks) => (marks.length > 1 ? ` (${marks.map((x) => x.replace(/ /g, '\u00a0')).join(', ')})`
    : marks.length ? ` (${marks[0]})` : '');

/** "2026–27 (đến 15/12)"; năm trọn chỉ có tên. */
const yearName = (ov, y) => y.label + inParens(yearMarks(ov, y));

/** Năm year nằm trọn ở hệ thống cũ. Dòng chưa khớp (old_only): số của năm khác không đủ để đem so, năm trống là chưa biết — có thể
 *  đang mua / bán dưới tên, mã khác ở hệ thống mới. */
const inOld = (ov, year) => (ov.years.find((x) => x.fy === year.fy)?.end || '').slice(0, 7) <= ov.meta.cutover;
const unknown = (ov, year, r, i) => !!r.old_only && !(r.sales[i] || r.net[i] || r.qty?.[i]) && !inOld(ov, year);

/** Năm TC trọn mới nhất (null khi chưa có năm nào trọn). */
const lastFull = (years) => years.filter((y) => y.complete).pop() || null;

function yearCell(ov, y) {
    return `<b>${escapeHtml(y.label)}</b>${sub(...yearMarks(ov, y))}`;
}

/** Bảng ngắn theo thời gian (đã xếp mới nhất trước): tiêu đề không có nút sắp xếp, đỡ chật trên điện thoại. */
const fixed = (columns) => columns.map((c) => ({ ...c, sortable: false }));

function card(id, title, side, inner) {
    return `<div class="bc-card" id="${id}"><div class="bc-card-head"><div class="bc-card-title">${title}</div>
        ${side ? `<div class="bc-card-sub">${side}</div>` : ''}</div>${inner}</div>`;
}

const ofChannel = (k) => (k ? ` — kênh ${CH_LABEL[k]}` : '');

// ─── Biểu đồ bán ra từng năm tài chính (chồng theo kênh / theo nhóm hàng) ────
/** Khung biểu đồ + dòng cơ cấu của MỘT năm (thay chú giải: màu nào là gì, bao nhiêu tiền, bao nhiêu phần) + ghi chú năm nhạt.
 *  Dòng cơ cấu mở đầu bằng năm trọn mới nhất; bấm một cột / thanh thì đổi sang năm đó. */
function yearChartHtml(ov, id, what, series) {
    const tint = ov.years.filter((y) => !y.complete).map((y) => yearName(ov, y));
    const lines = Math.max(...ov.years.map((y) => yearMarks(ov, y).length + 1));   // nhãn ba dòng thì thanh ngang giãn ra
    const h = matchMedia(WIDE).matches ? 300 : ov.years.length * (lines > 2 ? 50 : 40) + 34;
    return `<div class="bc-chart-wrap" id="${id}-box" style="height:${h}px">
            <canvas id="${id}" role="img" aria-label="Biểu đồ ${escapeHtml(what)}"></canvas></div>
        <div id="${id}-mix" aria-live="polite"></div>
        <div class="bc-note" id="${id}-note">${tint.length ? flow(`Màu nhạt: năm chưa đủ 12 tháng — ${tint.join(' · ')}.`) : ''}${
            series.length > 1 ? ' Bấm vào một năm trên biểu đồ để xem cơ cấu của năm đó.' : ''}</div>`;
}

function mixHtml(ov, series, i) {
    const y = ov.years[i], total = series.reduce((s, x) => s + x.data[i], 0);
    return `<div class="bc-legend ls-mix">
        <b>${flow(`NTC ${yearName(ov, y)}: ${fmtMoney(total)}`)}</b>
        ${series.map((x) => `<span><i style="background:${x.color}"></i>${escapeHtml(x.label)} <b>${fmtMoney(x.data[i])}</b>${
            total > 0 ? ` · ${share(x.data[i] / total * 100)}` : ''}</span>`).join('')}</div>`;
}

/** Tỷ trọng tròn số nguyên; khác 0 mà chưa tới 1% thì ghi rõ thay vì "0%". */
function share(v) {
    if (!isFinite(v)) return '—';
    return v > 0 && v < 1 ? 'dưới 1%' : fmtPct(v, 0);
}

/** series: [{label, color, data: [bán ra từng năm, thẳng hàng với ov.years]}]. live(): khung này còn trên màn không. */
async function drawYears(ov, id, series, live) {
    const mix = document.getElementById(`${id}-mix`);
    const n = ov.years.length, split = series.length > 1;
    const full = lastFull(ov.years);
    let picked = full ? ov.years.indexOf(full) : n - 1;
    const paintMix = () => { if (split && mix) mix.innerHTML = mixHtml(ov, series, picked); };
    paintMix();   // chú giải + số có ngay cả khi thư viện biểu đồ chưa về / không về
    let Chart;
    try {
        Chart = await loadChartLib();
    } catch (e) {
        const box = document.getElementById(`${id}-box`);
        if (live() && box) {
            box.style.height = 'auto';
            box.innerHTML = errorState(e, 'Không tải được biểu đồ');
        }
        return;
    }
    const el = document.getElementById(id);
    if (!live() || !el) return;
    const wide = matchMedia(WIDE).matches;
    const at = (i) => (wide ? i : n - 1 - i);   // thanh ngang: năm mới nhất trên cùng, như các bảng
    const years = ov.years.map((_y, i) => ov.years[at(i)]);
    const totals = years.map((_y, i) => series.reduce((s, x) => s + x.data[at(i)], 0));
    const val = wide ? 'y' : 'x', cat = wide ? 'x' : 'y';
    // Khe trắng 1px giữa các đoạn chồng; đoạn mỏng hơn 6px thì bỏ khe, không thì viền trắng che mất cả đoạn (năm mới chạy).
    const gap = (c) => {
        const scale = c.chart.scales[val];
        return split && scale && Math.abs(scale.getPixelForValue(c.raw || 0) - scale.getPixelForValue(0)) >= 6 ? 1 : 0;
    };
    const total = {
        id: 'lsTotal',
        afterDatasetsDraw(c) {
            const bars = c.getDatasetMeta(0).data, scale = c.scales[val], ctx = c.ctx;
            ctx.save();
            ctx.textAlign = wide ? 'center' : 'left';
            ctx.textBaseline = wide ? 'bottom' : 'middle';
            totals.forEach((t, i) => {
                if (!bars[i]) return;
                const on = split && at(i) === picked, end = scale.getPixelForValue(Math.max(0, t));
                ctx.font = `${on ? 800 : 600} 11.5px Inter, sans-serif`;
                ctx.fillStyle = on ? '#1e1b4b' : '#4b5563';
                ctx.fillText(fmtMoney(t), wide ? bars[i].x : end + 6, wide ? end - 5 : bars[i].y);
            });
            ctx.restore();
        },
    };
    charts.add(new Chart(el, {
        type: 'bar',
        data: {
            labels: years.map((y) => [y.label, ...yearMarks(ov, y)]),   // mỗi phần một dòng
            datasets: series.map((x) => ({
                label: x.label, data: years.map((_y, i) => x.data[at(i)]), stack: 's',
                backgroundColor: years.map((y) => (y.complete ? x.color : `${x.color}59`)),
                borderColor: '#ffffff', borderWidth: gap, borderSkipped: false, borderRadius: split ? 0 : 4,
                maxBarThickness: wide ? 64 : 24,
            })),
        },
        options: {
            indexAxis: cat, maintainAspectRatio: false, animation: false, layout: { padding: wide ? { top: 20 } : { right: 58 } },
            interaction: { mode: 'index', axis: cat, intersect: false },
            onClick: (_e, els, c) => {
                if (!split || !els.length) return;
                picked = at(els[0].index);
                paintMix();
                c.update('none');
            },
            plugins: { legend: { display: false }, tooltip: {
                filter: (it) => !!it.raw,
                callbacks: {
                    title: (items) => { const y = years[items[0]?.dataIndex]; return y ? `NTC ${yearName(ov, y)}` : ''; },
                    label: (c) => `${c.dataset.label}: ${fmtMoney(c.raw)}`,
                    footer: (items) => (split && items.length ? `Tổng: ${fmtMoney(totals[items[0].dataIndex])}` : ''),
                } } },
            scales: {
                [cat]: { stacked: true, grid: { display: false }, ticks: { autoSkip: false, maxRotation: 0, font: { size: 11 } } },
                [val]: { stacked: true, beginAtZero: true, suggestedMax: 1000000, border: { display: false }, grid: { color: '#efecf9', drawBorder: false },
                    ticks: { maxTicksLimit: wide ? 6 : 4, font: { size: 10.5 }, callback: (v) => fmtMoney(v) } },
            },
        },
        plugins: [total],
    }));
}

// ─── Tổng quan ───────────────────────────────────────────────────────────────
function kpisHtml(ov) {
    const { years, seasons, months, meta } = ov;
    const toDay = `đến ${dm(meta.today)}`;
    // Năm trọn mới nhất; năm đang chạy là một dòng riêng, không so với năm trọn.
    const full = years.filter((y) => y.complete), y1 = full[full.length - 1], y0 = full[0];
    const run = years.find((y) => y.running);
    const before = y1 && years.find((y) => y.fy === y1.fy - 1);
    const year = statCard({
        label: 'NTC trọn gần nhất', icon: '💰', value: y1 ? money(y1.sales) : '—',
        rows: [
            ...(y1 ? [['Bán ra NTC', escapeHtml(y1.label)], [before ? `So ${before.label}` : 'Tăng trưởng', grow(y1.growth_pct)]]
                : [['Chưa có năm nào đủ 12 tháng', '']]),
            ...(run ? [[shortFy(run.label) + inParens(yearMarks(ov, run)), money(run.sales)]] : []),
        ],
    });
    const done = seasons.filter((s) => s.complete), s1 = done[done.length - 1], sRun = seasons.find((s) => s.running);
    const s0 = s1 && has(s1.growth_pct) && done[done.length - 2];
    const season = statCard({
        label: 'Mùa Tết gần nhất', icon: '🧧', value: s1 ? money(s1.sales) : '—',
        rows: [
            ...(s1 ? [['Bán ra hàng Tết', String(s1.tet_year)], [`So ${s1.tet_year - 1}`, grow(s1.growth_pct)]]
                : [['Chưa có mùa nào trọn', '']]),
            // Tết rơi vào tháng 1 thì mùa ngắn hơn một tháng: phần trăm ở trên không phải của hai mùa dài bằng nhau.
            ...(s0 && s0.months.length !== s1.months.length
                ? [['Số tháng', `${s1.months.length} (${s0.tet_year}: ${s0.months.length})`]] : []),
            ...(sRun ? [[sRun.tet_year + inParens(seasonMarks(ov, sRun)), money(sRun.sales)]] : []),
        ],
    });
    // Tăng trưởng kép giữa năm trọn ĐẦU và năm trọn CUỐI: (cuối / đầu)^(1 / số năm) − 1.
    const n = y1 && y0 ? y1.fy - y0.fy : 0;
    const avg = n > 0 && y0.sales > 0 && y1.sales > 0 ? Math.round(((y1.sales / y0.sales) ** (1 / n) - 1) * 1000) / 10 : null;
    const pace = statCard({
        label: 'Tăng trưởng bình quân/năm', icon: '📈', value: has(avg) ? grow(avg) : '—',
        rows: n > 0 ? [[`Bán ra ${y0.label}`, money(y0.sales)], [`Bán ra ${y1.label}`, money(y1.sales)]]
            : [['Cần ít nhất hai năm đủ 12 tháng', '']],
    });
    const top = months.reduce((a, m) => (m.sales > (a?.sales || 0) ? m : a), null);
    const topFy = top && years.find((y) => y.fy === top.fy);
    const peak = statCard({
        label: 'Tháng cao nhất', icon: '🏆', value: top ? money(top.sales) : '—',
        rows: top ? [['Bán ra tháng', monthYear(top.period) + (top.partial ? ` (${toDay})` : '')],
            ['Thuộc NTC', escapeHtml(topFy?.label || '')]] : [],
    });
    return `<div class="bc-grid bc-grid-4" id="ls-kpi">${year}${season}${pace}${peak}</div>`;
}

function yearTableHtml(ov) {
    return dataTable({
        pageSize: 20, rows: ov.years.slice().reverse(),
        columns: fixed([
            { key: 'fy', label: 'Năm TC', align: 'left', render: (y) => yearCell(ov, y) },
            { key: 'sales', label: 'Bán ra', render: (y) => money(y.sales) },
            { key: 'returns', label: 'Trả về', render: (y) => money(y.returns) },
            { key: 'net', label: 'Thực bán', render: (y) => money(y.net) },
            { key: 'return_rate', label: 'Tỷ lệ trả', render: (y) => (has(y.return_rate) ? fmtPct(y.return_rate) : dash) },
            { key: 'growth_pct', label: 'Tăng trưởng\n(bán\u00a0ra)', render: (y) => grow(y.growth_pct) },
        ]),
    });
}

/** Màu của bậc t ∈ [0, 1] trên thang RAMP (nội suy thẳng giữa hai bậc kề). */
function rampColor(t) {
    const x = Math.min(1, Math.max(0, t)) * (RAMP.length - 1), i = Math.min(RAMP.length - 2, Math.floor(x));
    const rgb = (h) => [1, 3, 5].map((p) => parseInt(h.slice(p, p + 2), 16));
    const a = rgb(RAMP[i]), b = rgb(RAMP[i + 1]);
    return `rgb(${a.map((v, j) => Math.round(v + (b[j] - v) * (x - i))).join(',')})`;
}

/** Số của từng ô lưới tháng: {m, y, pct} — pct chỉ tính cho năm trọn (năm chưa trọn thì "cả năm" chưa có để chia). */
function heatCells(ov) {
    const year = new Map(ov.years.map((y) => [y.fy, y]));
    return new Map(ov.months.map((m) => {
        const y = year.get(m.fy);
        return [m.period, { m, y, pct: y.complete ? (y.sales > 0 ? m.sales / y.sales * 100 : 0) : null }];
    }));
}

function heatLine(ov, c) {
    const moc = c.m.partial ? ` (đến ${dm(ov.meta.today)})` : (isFull(ov, c.m.period) ? '' : ' (vài hoá đơn lẻ)');
    return `${tMonth(c.m.period)}${moc} · NTC ${yearName(ov, c.y)}: ${has(c.pct) ? `${share(c.pct)} · ${fmtMoney(c.m.sales)}`
        : `${fmtMoney(c.m.sales)} · năm chưa trọn nên chưa tính tỷ trọng`}`;
}

/** Ô mở đầu: tháng cao nhất của năm trọn mới nhất (chưa có năm trọn: tháng cao nhất). */
function heatStart(ov, cells) {
    const full = lastFull(ov.years);
    return [...cells.values()].filter((c) => !full || c.y.fy === full.fy).reduce((a, c) => (!a || c.m.sales > a.m.sales ? c : a), null);
}

function heatHtml(ov, cells) {
    const max = Math.max(0, ...[...cells.values()].map((c) => c.pct || 0));
    const first = ov.meta.fy_start_month, pick = heatStart(ov, cells);
    const cols = Array.from({ length: 12 }, (_x, i) => (first - 1 + i) % 12 + 1);
    const cell = (y, i) => {
        const c = cells.get(shiftYm(y.start.slice(0, 7), i));
        if (!c) return '<td class="ls-heat-none"></td>';
        const on = c === pick;
        const look = has(c.pct) ? `style="background:${rampColor(max ? c.pct / max : 0)}"` : '';
        return `<td><button type="button" class="ls-cell${has(c.pct) ? '' : ' ls-cell-part'}" data-ls-cell="${c.m.period}" ${look}
            tabindex="${on ? 0 : -1}" aria-pressed="${on}" aria-label="${escapeHtml(`Tháng ${monthYear(c.m.period)}, NTC ${yearName(ov, y)}: `
            + (has(c.pct) ? `${share(c.pct)} bán ra cả năm, ${fmtMoney(c.m.sales)}` : `${fmtMoney(c.m.sales)}, chưa tính tỷ trọng`))}"></button></td>`;
    };
    const rows = ov.years.slice().reverse().map((y) => `<tr><th scope="row">${escapeHtml(shortFy(y.label))}</th>${
        cols.map((_m, i) => cell(y, i)).join('')}</tr>`).join('');
    const list = [...cells.values()], part = list.some((c) => !has(c.pct)), scale = list.some((c) => has(c.pct));
    return `<table class="ls-heat"><thead><tr><th scope="col">NTC</th>${cols.map((m) => `<th scope="col">T${m}</th>`).join('')}</tr></thead>
            <tbody>${rows}</tbody></table>
        <div class="ls-heat-line" id="ls-heat-line" aria-live="polite">${pick ? flow(heatLine(ov, pick)) : ''}</div>
        <div class="bc-legend ls-heat-key">
            ${scale ? `<span class="ls-scale">Nhạt = ít (0%) <i style="background:linear-gradient(90deg, ${RAMP.join(', ')})"></i>
                đậm = nhiều (${share(max)})</span>` : ''}
            ${part ? '<span><i class="ls-cell-part"></i>Năm chưa trọn: chỉ có số tiền</span>' : ''}
        </div>
        <div class="bc-note">Bấm vào một ô để xem tháng, năm, tỷ trọng và số tiền. Ô trống: chưa có số.</div>`;
}

/** Bấm một ô → dòng dưới lưới ghi tháng · năm · tỷ trọng · số tiền (không thông tin nào chỉ hiện khi rê chuột). Bàn phím:
 *  cả lưới là một điểm dừng Tab, bốn phím mũi tên đi từng ô (bỏ qua ô chưa có số). */
function bindHeat(root, ov, cells) {
    const grid = root.querySelector('.ls-heat'), line = root.querySelector('#ls-heat-line');
    if (!grid) return;
    const pick = (btn) => {
        grid.querySelectorAll('.ls-cell[aria-pressed="true"]').forEach((b) => { b.setAttribute('aria-pressed', 'false'); b.tabIndex = -1; });
        btn.setAttribute('aria-pressed', 'true');
        btn.tabIndex = 0;
        line.innerHTML = flow(heatLine(ov, cells.get(btn.dataset.lsCell)));
    };
    grid.addEventListener('click', (e) => { const btn = e.target.closest('.ls-cell'); if (btn) pick(btn); });
    grid.addEventListener('keydown', (e) => {
        const step = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[e.key];
        const td = e.target.closest('td');
        if (!step || !td) return;
        e.preventDefault();
        const rows = grid.tBodies[0].rows;
        let r = td.parentElement.sectionRowIndex + step[0], c = td.cellIndex + step[1];
        while (rows[r]?.cells[c] && !rows[r].cells[c].querySelector('.ls-cell')) { r += step[0]; c += step[1]; }
        const btn = rows[r]?.cells[c]?.querySelector('.ls-cell');
        if (btn) { pick(btn); btn.focus(); }
    });
}

function channelSeries(ov, k) {
    if (!k && ov.years.every((y) => y.by_channel)) {
        return CHANNELS.slice(1).map(([key, label]) => ({ label, color: CH_COLOR[key], data: ov.years.map((y) => y.by_channel[key] || 0) }));
    }
    return [{ label: 'Bán ra', color: CH_COLOR[k] || CH_COLOR.npp, data: ov.years.map((y) => y.sales) }];
}

// ─── Mùa Tết ─────────────────────────────────────────────────────────────────
// Vị trí của một tháng trong mùa Tết năm Y, tính từ tháng 1 năm Y−1: T11 = 11, T12 = 12, T1 = 13, T2 = 14 — nên vị trí tháng
// đầu mùa chính là meta.season_start_month.
const seasonPos = (s, ym) => (Number(ym.slice(0, 4)) - s.tet_year + 1) * 12 + Number(ym.slice(5, 7));
const posName = (p) => `T${(p - 1) % 12 + 1}`;

/** Bảng mùa Tết. Cột "hết T…": mọi tháng của mùa trừ tháng cuối cùng (hết tháng cuối = cột Cả mùa). */
function seasonTableHtml(ov) {
    const { seasons, meta } = ov;
    const pos = [...new Set(seasons.flatMap((s) => s.months.map((m) => seasonPos(s, m.period))))].sort((a, b) => a - b);
    const start = meta.season_start_month, toDay = `đến ${dm(meta.today)}`, now = meta.today.slice(0, 7);
    const full = (s) => s.months.filter((m) => isFull(ov, m.period));
    const cum = (s, p) => {   // luỹ kế "hết T…" chỉ có nghĩa khi MỌI tháng từ đầu mùa tới tháng đó đủ số
        const den = full(s).filter((m) => seasonPos(s, m.period) <= p);
        return den.length === p - start + 1 ? den[den.length - 1] : null;
    };
    // Trả về hàng Tết đếm 12 tháng từ tháng đầu mùa: chưa hết 12 tháng thì số còn thay đổi; tháng nào không đủ số
    // (returns_gap; phản hồi còn trong cache của bản trước thì chưa có khoá này) thì tổng thiếu phần trả của tháng đó.
    const open = (s) => seasonPos(s, now) <= start + 11, holes = (s) => s.returns_gap || [];
    return dataTable({
        pageSize: 20, rows: seasons.slice().reverse(),
        columns: fixed([
            { key: 'tet_year', label: 'Tết', align: 'left', render: (s) => `<b>Tết ${s.tet_year}</b>${sub(fmtDate(s.tet_date))}` },
            ...pos.slice(0, -1).map((p) => ({
                key: `p${p}`, label: `hết ${posName(p)}`,
                render: (s) => { const m = cum(s, p); return m ? money(m.cum) + sub(m.period === now ? toDay : '') : dash; },
            })),
            { key: 'sales', label: 'Cả mùa', render: (s) => `<b>${money(s.sales)}</b>${sub(...seasonMarks(ov, s))}` },
            { key: 'returns', label: 'Trả về', render: (s) => money(s.returns)
                + sub(open(s) ? toDay : '', holes(s).length ? `thiếu ${tMonths(holes(s))}` : '') },
            // Mùa đang chạy (hàng trả về sau Tết), mùa thiếu tháng: tỷ lệ chưa có nghĩa; tổng trả về thiếu tháng: null.
            { key: 'return_rate', label: 'Tỷ lệ trả',
                render: (s) => (s.complete && has(s.return_rate) ? fmtPct(s.return_rate) + sub(open(s) ? toDay : '') : dash) },
            { key: 'growth_pct', label: 'Tăng trưởng\n(cả mùa)', render: (s) => grow(s.growth_pct) },
        ]),
    });
}

function seasonNote(ov) {
    const done = ov.seasons.filter((s) => s.complete);
    const from = posName(ov.meta.season_start_month);
    const uneven = new Set(done.map((s) => s.months.length)).size > 1;
    return `Mùa Tết = hàng Tết bán ra từ ${from} năm trước đến hết tháng có mùng 1 Tết. Trả về = hàng Tết khách trả trong
        12 tháng kể từ ${from}.${uneven ? ` Tết rơi vào tháng 1 thì mùa ngắn hơn một tháng, nên tăng trưởng giữa hai mùa
        có phần do số tháng khác nhau.` : ''}`;
}

function kindTableHtml(ov) {
    const kind = Object.fromEntries(ov.kinds.map((x) => [x.key, x]));
    const cot = (k, m, label, show) => ({ key: `${k}_${m}`, label, render: (r) => show(kind[k][m][r.i]) });
    return dataTable({
        pageSize: 20, rows: ov.years.map((y, i) => ({ y, i })).reverse(),
        columns: fixed([
            { key: 'fy', label: 'Năm TC', align: 'left', render: (r) => yearCell(ov, r.y) },
            cot('tet', 'qty', 'Hàng Tết\n(hộp)', fmtNum),
            cot('traditional', 'qty', 'Truyền thống\n(hộp)', fmtNum),
            cot('tet', 'sales', 'Hàng Tết\n(bán ra)', money),
            cot('traditional', 'sales', 'Truyền thống\n(bán ra)', money),
            cot('other', 'sales', 'Khác\n(bán ra)', money),
        ]),
    });
}

function kindSeries(ov) {
    return ov.kinds.map((x) => ({ label: x.label, color: KIND_COLOR[x.key] || CH_COLOR.khac, data: x.sales }));
}

// ─── Khách hàng · Sản phẩm · Tỉnh thành: từng dòng × năm tài chính ───────────
/** Chọn cột: main = năm trọn mới nhất (chưa có thì năm cuối), prev = năm liền trước, later = các năm sau main (năm đang chạy,
 *  năm thiếu tháng), older = các năm cũ hơn prev (chỉ màn rộng); from = năm đầu của công tắc "có phát sinh từ …" — phải gồm cả
 *  prev, năm gốc của Δ %: thiếu nó thì khách đã ngừng mua biến khỏi số gốc và Δ % của dòng Tổng cao hơn thật. Tất cả là vị trí
 *  trong meta.years. */
function yearCols(years) {
    const full = lastFull(years), main = full ? years.indexOf(full) : years.length - 1;
    const prev = main > 0 && years[main - 1].fy === years[main].fy - 1 ? main - 1 : null;
    const seen = new Set([main, prev]);
    return { main, prev, from: prev ?? main, compare: !!full && prev !== null && years[prev].complete,
        later: years.map((_y, i) => i).filter((i) => i > main),
        older: years.map((_y, i) => i).filter((i) => i < main && !seen.has(i)).reverse() };
}

const measureText = (m) => ({ qty: 'Số hộp', sales: 'Bán ra', net: 'Thực bán' }[m]);
const showOf = (m) => (m === 'qty' ? fmtNum : money);
const activeFrom = (r, i) => ['sales', 'net', 'qty'].some((m) => r[m]?.slice(i).some((v) => v));

function matrixHtml(mt, dim, ui) {
    const d = DIMS[dim], years = mt.meta.years;
    const opts = (list, cur) => list.map(([v, l]) => `<option value="${v}"${v === cur ? ' selected' : ''}>${l}</option>`).join('');
    return `<div class="bc-filter-bar ls-tools">
            <label>Xem theo <select class="bc-input" id="ls-m">${opts(d.m, ui.m)}</select></label>
            ${dim === 'hang' ? `<label>Nhóm hàng <select class="bc-input" id="ls-kind">${opts(KINDS, ui.kind)}</select></label>` : ''}
            <label class="bc-search">Tìm <input class="bc-input" id="ls-q" type="search" placeholder="${d.find}" autocomplete="off"
                value="${escapeHtml(ui.q)}"></label>
            <label class="ls-switch"><input type="checkbox" class="bc-switch" id="ls-recent"${ui.recent ? ' checked' : ''}>
                <span>${flow(`Chỉ ${d.one} có phát sinh từ NTC ${years[yearCols(years).from].label}`)}</span></label>
        </div>
        <div id="ls-table" data-dim="${dim}"></div>`;
}

/** Bảng + các dòng chú thích đứng ngay dưới bảng. rows: đã lọc kênh; ui: số đo, nhóm hàng, chữ tìm, công tắc. */
function matrixTable(ov, mt, dim, k, ui, rows) {
    const d = DIMS[dim], years = mt.meta.years, c = yearCols(years), show = showOf(ui.m);
    const q = norm(ui.q);
    const found = rows.filter((r) => (!ui.kind || dim !== 'hang' || r.kind === ui.kind) && (!q || r.ls_key.includes(q)));
    const list = ui.recent ? found.filter((r) => activeFrom(r, c.from)) : found;
    const hidden = found.length - list.length;
    const wide = matchMedia(XWIDE).matches;
    const head = (i) => {   // mỗi phần một dòng: "26–27" / "(đến 15/12," / "thiếu 4 tháng)"
        const marks = yearMarks(ov, years[i]);
        return shortFy(years[i].label) + (marks.length ? `\n(${marks.join(',\n')})` : '');
    };
    const col = (i) => ({ key: `y${years[i].fy}`, label: head(i), sortValue: (r) => r[ui.m][i],
        render: (r) => (unknown(ov, years[i], r, i) ? dash : show(r[ui.m][i])) });
    const delta = (r) => (c.compare && (!r.old_only || inOld(ov, years[c.main])) ? calcGrowth(r[ui.m][c.main], r[ui.m][c.prev]) : null);
    const sum = (r) => r[ui.m].reduce((a, v) => a + v, 0);
    const columns = [
        { key: 'name', label: d.col, align: 'left', sortValue: (r) => d.of(r),
            render: (r) => `<button type="button" class="ls-name">${escapeHtml(d.of(r))}</button>${
                dim === 'hang' ? sub(r.item_code) : ''}${r.old_only ? ' <span class="bc-badge bc-badge-muted ls-tag">chưa khớp</span>' : ''}` },
        col(c.main),
        ...(c.prev !== null ? [col(c.prev), { key: 'delta', label: 'Δ %', sortValue: delta, render: (r) => grow(delta(r)) }] : []),
        ...c.later.map(col),
        ...(wide ? [...c.older.map(col), { key: 'all', label: 'Tổng', sortValue: sum, render: (r) => `<b>${show(sum(r))}</b>` }] : []),
    ];
    const all = { [ui.m]: years.map((_y, i) => list.reduce((a, r) => a + r[ui.m][i], 0)) };
    const totalRow = Object.fromEntries(columns.map((x) => [x.key, x.key === 'name' ? `Tổng ${fmtNum(list.length)} ${d.one}` : x.render(all)]));
    // Tháng đang chạy là tháng hở thì số chỉ đủ đến hết tháng meta.last.
    const until = isFull(ov, ov.meta.today.slice(0, 7)) ? fmtDate(ov.meta.today) : `hết ${monthYear(ov.meta.last)}`;
    const notes = [
        'Bấm vào một dòng để xem đủ các năm.',
        c.compare && `Δ % = NTC ${years[c.main].label} so với NTC ${years[c.prev].label}.`,
        wide && `Tổng = cộng từ ${monthYear(ov.meta.first)} đến ${until}.`,
        ui.m === 'qty' && 'Số hộp đã trừ hộp khách trả.',
        list.some((r) => r.old_only) && `“chưa khớp” = ${d.one} chỉ có trong hệ thống cũ, chưa nối được với ${d.one} nào của hệ thống mới; `
            + `có thể đang ${dim === 'hang' ? 'bán dưới mã' : 'mua dưới tên'} khác nên năm đã sang hệ thống mới để “—”.`,
        dim === 'khach' && k && 'Kênh ở bảng này là kênh hiện tại của khách nên tổng có thể khác tab Tổng quan (tính theo kênh lúc bán).',
        dim === 'hang' && 'Không gồm hàng đang ẩn và phần hệ thống cũ không ghi rõ mã nên tổng có thể thấp hơn tab Tổng quan.',
        dim === 'tinh' && list.some((r) => r.province === 'Khác') && '“Khác” = không xác định được tỉnh.',
    ].filter(Boolean).join(' ');
    const hiddenText = `Đang ẩn ${fmtNum(hidden)} ${d.one} không phát sinh từ NTC ${years[c.from].label} đến nay `
        + `— dòng Tổng không gồm các ${d.one} này.`;
    return `${hidden ? `<div class="ls-hidden" id="ls-hidden">${flow(hiddenText)}</div>` : ''}
        ${dataTable({ columns, rows: list, nho: [dim, k, ui], pageSize: 15, sortKey: `y${years[c.main].fy}`, totalRow,
            emptyMessage: hidden ? `Không có ${d.one} nào khớp — tắt công tắc để xem cả các năm trước` : `Không có ${d.one} nào khớp`,
            onRowClick: (r) => openRow(ov, mt, dim, ui.m, r) })}
        ${list.length ? `<div class="bc-note" id="ls-table-note">${flow(notes)}</div>` : ''}`;
}

/** Bấm một dòng → cả chuỗi năm của khách / mã / tỉnh đó, năm mới nhất trước. Số đang xem và tăng trưởng của nó đứng đầu, các số
 *  khác theo sau (điện thoại không phải cuộn ngang mới thấy). Tăng trưởng chỉ giữa hai năm trọn liền nhau. */
function openRow(ov, mt, dim, m, r) {
    const d = DIMS[dim], years = mt.meta.years;
    const rows = years.map((y, i) => ({
        y, i, qty: r.qty ? r.qty[i] : null, sales: r.sales[i], returns: r.sales[i] - r.net[i], net: r.net[i],
        growth: i > 0 && y.complete && years[i - 1].complete && years[i - 1].fy === y.fy - 1 && (!r.old_only || inOld(ov, y))
            ? calcGrowth(r[m][i], r[m][i - 1]) : null,
    }));
    const label = { qty: 'Hộp', sales: 'Bán ra', returns: 'Trả về', net: 'Thực bán' };
    const others = Object.keys(label).filter((key) => key !== m && (key !== 'qty' || r.qty));
    const col = (key) => ({ key, label: label[key], render: (x) => (unknown(ov, x.y, r, x.i) ? dash : showOf(key)(x[key])) });
    const sum = (key) => showOf(key)(rows.reduce((a, x) => a + x[key], 0));
    const about = [
        ...(dim === 'khach' ? [`Kênh hiện tại: ${CH_LABEL[r.channel] || 'Khác'}`] : []),
        ...(dim === 'hang' ? [`Mã ${r.item_code}`, `Nhóm hàng: ${KINDS.find(([key]) => key && key === r.kind)?.[1] || 'Khác'}`] : []),
        ...(r.old_only ? [`chưa khớp: chỉ có trong hệ thống cũ, chưa nối được với ${d.one} nào của hệ thống mới`] : []),
    ];
    showModal({
        title: d.of(r),
        body: `${about.length ? `<div class="ls-about">${escapeHtml(about.join(' · '))}</div>` : ''}
            <div id="ls-row-years">${dataTable({
                rows: rows.slice().reverse(), pageSize: 20, scrollButtons: false,
                columns: fixed([
                    { key: 'fy', label: 'Năm TC', align: 'left', render: (x) => yearCell(ov, x.y) },
                    col(m),
                    { key: 'growth', label: `Tăng trưởng\n(${measureText(m).toLowerCase().replace(' ', '\u00a0')})`, render: (x) => grow(x.growth) },
                    ...others.map(col),
                ]),
                totalRow: { fy: 'Tổng', ...Object.fromEntries([m, ...others].map((key) => [key, sum(key)])) },
            })}</div>`,
    });
}

// ─── Chân màn, cảnh báo ──────────────────────────────────────────────────────
/** Các tháng của phần số cũ không dùng: "06/2021", "05–06/2026" (cùng năm), "11/2009–06/2021". */
function spanText({ first: a, last: b }) {
    const from = a.slice(0, 4) === b.slice(0, 4) ? a.slice(5, 7) : monthYear(a);
    return a === b ? monthYear(a) : `${from}–${monthYear(b)}`;
}

function footHtml(ov, k) {
    const { cutover, first, early, late } = ov.meta, live = liveFrom(ov), at = k ? ` ở kênh ${CH_LABEL[k]}` : '';
    const both = ov.months.filter((m) => m.source === 'ghep').map((m) => monthYear(m.period));
    let out = `Bán ra, Trả về: trước VAT; Thực bán = Bán ra − Trả về. Đến hết ${monthYear(cutover)}: số hệ thống cũ (theo tháng)`
        + `${live ? `; từ ${monthYear(live)}: hệ thống mới` : ''}.`;
    if (both.length) {
        out += ` ${both.length > 3 ? `${both.length} tháng` : `Tháng ${both.join(', ')}`} có hoá đơn ở cả hai hệ thống: cộng cả hai.`;
    }
    // Số cũ trước tháng hệ thống cũ bắt đầu bán đều (thường là dòng ghi sai ngày) và sau mốc: chỉ nói tới ở đây.
    if (early) {
        out += ` Trước ${monthYear(first)}, hệ thống cũ chỉ có vài dòng lẻ (${spanText(early)}): bán ra ${
            fmtMoney(early.sales)} · trả về ${fmtMoney(early.returns)}${at} — không cộng vào báo cáo.`;
    }
    if (late) {
        out += ` Sau mốc, hệ thống cũ còn ghi nhận bán ra ${fmtMoney(late.sales)} · trả về ${fmtMoney(late.returns)}${at} (${
            spanText(late)}) — không cộng vào báo cáo.`;
    }
    return `<div class="bc-note bc-mt-3" id="ls-foot">${flow(out)}</div>`;
}

/** Tháng hở (meta.gap, một dải liền ngay sau mốc): báo ngay đầu màn. */
function gapHtml(ov) {
    const { gap, cutover } = ov.meta, n = gap.length;
    if (!n) return '';
    const list = n > 1 ? `${n} tháng ${monthYear(gap[0])} – ${monthYear(gap[n - 1])}` : `tháng ${monthYear(gap[0])}`;
    return `<div class="bc-alert" id="ls-gap">${flow(`Chưa đủ số của ${list}: số hệ thống cũ chỉ lấy đến hết ${monthYear(cutover)}, `
        + `hệ thống mới chưa có đủ hoá đơn của ${n > 1 ? 'các tháng' : 'tháng'} này.`)}</div>`;
}

function loadingHtml(tab) {
    if (tab === 'tong-quan') return `${skeletonGrid(4, 118, 'bc-grid-4')}<div class="bc-card bc-mt-3">${skeleton(26, 9, 10)}</div>`;
    return `<div class="bc-card">${skeleton(34, 9, 10)}</div>`;
}

// ─── Màn ─────────────────────────────────────────────────────────────────────
export async function render({ container, query, isCurrent = () => true }) {
    charts.destroy();
    const q = query || {};
    // Nút ↻ gửi refresh=1 cho mọi lượt gọi TRONG lúc dựng màn (lib/api.js); tab mở sau đó tự gửi refresh=1 để cũng lấy số mới.
    const fresh = !!document.getElementById('bc-btn-refresh')?.classList.contains('bc-spin');
    // Trạng thái của MỘT lượt mở màn: tab, kênh (cả hai trên URL; giá trị lạ thì bỏ qua), bộ lọc từng bảng, phản hồi đã tải.
    const state = {
        t: TABS.some(([key]) => key === q.t) ? q.t : TABS[0][0],
        k: CHANNELS.some(([key]) => key && key === q.k) ? q.k : '',
        // Bộ lọc các bảng cất theo mục lịch sử: Quay lại, ↻ thì còn, mở lại từ menu thì về mặc định.
        ui: Object.fromEntries(Object.keys(DIMS).map((dim) => [dim, { m: DIMS[dim].m[0][0], kind: '', q: '', recent: true, ...history.state?.bcLs?.[dim] }])),
    };
    let seq = 0;   // lượt vẽ mới nhất: đổi tab / kênh nhanh thì phản hồi cũ về sau không đè màn mới

    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Lịch sử bán hàng</div>
                <div class="bc-view-banner-sub" id="ls-sub">Doanh số các năm tài chính — hệ thống cũ và hệ thống mới</div></div>
        </div>
        <div class="bc-filter-bar ls-bar" id="ls-bar">
            ${tabs(TABS.map(([key, label]) => ({ key, label })), state.t, 'ls')}
            <label class="ls-channel">Kênh <select class="bc-input" id="ls-k">${CHANNELS.map(([key, label]) =>
                `<option value="${key}"${key === state.k ? ' selected' : ''}>${label}</option>`).join('')}</select></label>
        </div>
        <div id="ls-body" role="tabpanel"></div>`;
    const body = container.querySelector('#ls-body');
    const alive = () => isCurrent() && body.isConnected;

    // Mỗi phản hồi tải một lần cho cả lượt mở màn (đổi tab qua lại không gọi lại); lỗi thì quên để lần bấm sau thử lại.
    const cache = new Map();
    const once = (key, run) => {
        if (!cache.has(key)) cache.set(key, run().catch((e) => { cache.delete(key); throw e; }));
        return cache.get(key);
    };
    // lib/api.js của tab mở trước deploy chưa có nhóm ls → gọi thẳng method qua hàm gọi chung.
    const overview = (k) => once(`tq|${k}`, () => (api.ls?.overview && !fresh ? api.ls.overview(k)
        : api.call('bc.api.ls.get_overview', { channel: k || undefined, refresh: fresh ? 1 : undefined })));
    // Bảng khách tải MỘT lần không lọc, đổi kênh lọc tại chỗ theo kênh của dòng; dòng mã hàng / tỉnh không mang kênh → tải theo kênh.
    const matrix = (dim, k) => {
        const ch = dim === 'khach' ? '' : k;
        return once(`${dim}|${ch}`, () => (api.ls?.matrix && !fresh ? api.ls.matrix(dim, ch)
            : api.call('bc.api.ls.get_matrix', { dim, channel: ch || undefined, refresh: fresh ? 1 : undefined }))
            .then((mt) => {   // chữ để tìm dựng một lần: gõ tìm trong vài nghìn dòng không phải bỏ dấu lại
                const d = DIMS[dim];
                (mt.rows || []).forEach((r) => { r.ls_key = norm(`${d.of(r)} ${d.id(r)}`); });
                return mt;
            }));
    };

    function syncUrl() {
        if (!/^#\/lich-su(\?|$)/.test(location.hash)) return;   // đã sang màn khác
        const qs = new URLSearchParams();
        if (state.t !== TABS[0][0]) qs.set('t', state.t);
        if (state.k) qs.set('k', state.k);
        const s = qs.toString();
        history.replaceState(history.state, '', `#/lich-su${s ? `?${s}` : ''}`);
    }

    function paintEmpty() {
        const admin = !!window.BC_CONTEXT?.isSysManager;
        container.querySelector('#ls-bar').hidden = true;
        body.innerHTML = emptyState({
            icon: '🗂️', title: 'Chưa có số liệu của hệ thống cũ',
            message: admin ? 'Nạp file số liệu của hệ thống cũ một lần, màn này sẽ có doanh số các năm trước.'
                : 'Quản trị cần nạp file số liệu của hệ thống cũ thì màn này mới có số.',
            action: admin ? `<a class="bc-btn bc-btn-primary bc-mt-2" href="#/nap-lich-su"><i class="fas fa-file-import"></i>
                Nạp số hệ thống cũ</a>` : '',
        });
    }

    function paintOverview(ov, k, live) {
        const cells = heatCells(ov), series = channelSeries(ov, k);
        body.innerHTML = `${gapHtml(ov)}${kpisHtml(ov)}
            ${card('ls-years', `Bán ra theo năm tài chính${ofChannel(k)}`, k ? '' : 'chia theo kênh',
                yearChartHtml(ov, 'ls-year-chart', 'bán ra theo năm tài chính', series))}
            ${card('ls-year-table', `Bán ra, trả về, thực bán từng năm${ofChannel(k)}`, '', yearTableHtml(ov))}
            ${card('ls-heat-card', `Tỷ trọng bán ra từng tháng trong năm${ofChannel(k)}`, '', heatHtml(ov, cells))}
            ${footHtml(ov, k)}`;
        bindHeat(body, ov, cells);
        drawYears(ov, 'ls-year-chart', series, live);
    }

    function paintTet(ov, k, live) {
        const series = kindSeries(ov);
        body.innerHTML = `${gapHtml(ov)}
            ${card('ls-seasons', `Bán ra hàng Tết từng mùa${ofChannel(k)}`, '', ov.seasons.length
                ? `${seasonTableHtml(ov)}<div class="bc-note">${seasonNote(ov)}</div>` : emptyState({ icon: '🧧', title: 'Chưa có mùa Tết nào có số' }))}
            ${card('ls-kinds', `Bán ra theo nhóm hàng, từng năm tài chính${ofChannel(k)}`, '',
                yearChartHtml(ov, 'ls-kind-chart', 'bán ra theo nhóm hàng', series))}
            ${card('ls-boxes', `Số hộp và bán ra theo nhóm hàng${ofChannel(k)}`, '',
                `${kindTableHtml(ov)}<div class="bc-note">Số hộp đã trừ hộp khách trả; bán ra chưa trừ hàng trả.</div>`)}
            ${footHtml(ov, k)}`;
        drawYears(ov, 'ls-kind-chart', series, live);
    }

    function paintMatrix(ov, mt, dim, k) {
        const d = DIMS[dim], ui = state.ui[dim];
        const rows = dim === 'khach' && k ? mt.rows.filter((r) => r.channel === k) : mt.rows;
        body.innerHTML = `${gapHtml(ov)}
            <div class="bc-card" id="ls-matrix"><div class="bc-card-head"><div class="bc-card-title" id="ls-matrix-title"></div></div>
                ${matrixHtml(mt, dim, ui)}</div>
            ${footHtml(ov, k)}`;
        const paint = () => {
            body.querySelector('#ls-matrix-title').textContent = `${measureText(ui.m)} theo ${d.by}, từng năm tài chính${ofChannel(k)}`;
            body.querySelector('#ls-table').innerHTML = matrixTable(ov, mt, dim, k, ui, rows);
        };
        const pick = (part) => {
            Object.assign(ui, part);
            try { history.replaceState({ ...history.state, bcLs: state.ui }, ''); } catch { /* Safari: quá 100 lần trong 30 giây */ }
            paint();
        };
        paint();
        body.querySelector('#ls-m').addEventListener('change', (e) => pick({ m: e.target.value }));
        body.querySelector('#ls-kind')?.addEventListener('change', (e) => pick({ kind: e.target.value }));
        body.querySelector('#ls-recent').addEventListener('change', (e) => pick({ recent: e.target.checked }));
        const search = body.querySelector('#ls-q');
        search.addEventListener('input', debounce(() => { if (search.isConnected) pick({ q: search.value }); }, 150));
    }

    async function load() {
        const my = ++seq, { t, k } = state;
        const live = () => my === seq && alive();
        charts.destroy();
        body.setAttribute('aria-busy', 'true');
        delete body.dataset.view;
        // Khung xương chỉ hiện khi phải chờ mạng: phản hồi đã có sẵn thì vẽ luôn, không chớp.
        const wait = setTimeout(() => { if (live()) body.innerHTML = loadingHtml(t); }, 0);
        try {
            const [ov, mt] = await Promise.all([overview(k), DIMS[t] ? matrix(t, k) : null]);
            clearTimeout(wait);
            if (!live()) return;
            if (!ov.meta.available || !ov.years.length || (mt && !mt.meta.available)) { paintEmpty(); return; }
            const from = liveFrom(ov);
            container.querySelector('#ls-sub').textContent = `Doanh số các năm tài chính — hệ thống cũ đến hết ${
                monthYear(ov.meta.cutover)}${from ? `, hệ thống mới từ ${monthYear(from)}` : ''}`;
            if (t === 'tet') paintTet(ov, k, live);
            else if (mt) paintMatrix(ov, mt, t, k);
            else paintOverview(ov, k, live);
        } catch (err) {
            clearTimeout(wait);
            if (live()) { console.warn(err); body.innerHTML = errorState(err); thuLai(body, load); }
        } finally {
            if (live()) { body.removeAttribute('aria-busy'); body.dataset.view = `${t}|${k}`; }
        }
    }

    bindTabs(container, 'ls', (key) => { state.t = key; syncUrl(); load(); });
    container.querySelector('#ls-k').addEventListener('change', (e) => { state.k = e.target.value; syncUrl(); load(); });
    redraw = () => { if (alive()) load(); };
    await load();
}

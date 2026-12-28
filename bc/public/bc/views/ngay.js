// #/ngay — Doanh số theo ngày của một tháng, cùng số và cùng thứ tự khối với tab "Theo ngày" của app kd, thêm hai khối của
// bc: LỊCH THÁNG (dương + âm lịch, mỗi ô ghi bán ra của ngày) và thẻ "Chi tiết đơn hàng". Một lượt gọi
// bc.api.kd.get_daily_report(year, month, channel) cho 4 ô số, lịch, biểu đồ cột chồng theo kênh + bảng kênh, luỹ kế thực
// bán so tháng trước, bảng từng ngày và bảng khách hàng; bấm một ngày (trên lịch hoặc ở bảng ngày) → bảng khách lọc theo
// ngày đó và thẻ "Chi tiết đơn hàng" tải bc.api.kd.get_orders(date). Tháng + kênh + ngày đang chọn đồng bộ lên URL
// (#/ngay?m=2026-10&k=npp&d=2026-10-27) để chia sẻ link và để nút ↻ của khung tải lại đúng chỗ đang xem.
// Khi các báo cáo dùng số hệ thống cũ: một khung tham chiếu ngay dưới thanh lọc (bc.api.ls.get_month_ref) — số cả
// tháng của cùng tháng năm trước, hoặc của chính tháng đang xem nếu tháng đó còn thuộc hệ thống cũ.

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { calcGrowth, escapeHtml, fmtDate, fmtMoney, fmtMoneyFull, fmtNum, fmtPct, growthClass, growthText } from '../lib/format.js';
// Namespace (không import theo tên): tab mở trước deploy giữ format.js cũ chưa có export này.
import * as fmt from '../lib/format.js';
import * as cu from '../lib/so-cu.js';
import { loadChartLib, chartRegistry } from '../lib/chart.js';
import { statCard } from '../components/stat-card.js';
import { renderCalendar } from '../components/calendar.js';
import { dataTable } from '../components/data-table.js';
import { skeleton, skeletonGrid } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { thuLai } from '../lib/loi.js';
import { daChon, doiChon } from '../lib/nho-chon.js';

const charts = chartRegistry();
const CHANNELS = [['', 'Tất cả'], ['npp', 'NPP'], ['mt', 'MT'], ['dulich', 'Du lịch'], ['showroom', 'Showroom'], ['khac', 'Khác']];
const CH_LABEL = Object.fromEntries(CHANNELS.slice(1));
const CH_COLOR = { npp: '#7c3aed', mt: '#ec4899', dulich: '#f59e0b', showroom: '#10b981', khac: '#64748b' };
const THU = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];  // weekday của máy chủ: thứ Hai = 0
const SUNDAY = 6;
const MONTHS = 18;     // ô chọn: 18 tháng gần nhất
const PAGE = 10;       // số dòng một trang của components/data-table.js
const HOT = 0.7;       // ô lịch tím đậm: bán ra của ngày ≥ 70% ngày cao nhất tháng
const MIN_YM = '2000-01';   // tháng sớm nhất máy chủ nhận (get_daily_report từ chối năm < 2000)
const P2 = new Intl.NumberFormat('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });  // tỷ lệ trả: 2 số lẻ

// ym: tháng đang xem "YYYY-MM" (null = chưa biết → máy chủ lấy tháng hiện tại của nó); k: kênh ('' = tất cả);
// day: ngày đang chọn — MỘT trạng thái cho cả bảng khách lẫn thẻ đơn hàng; q: ô tìm khách; anchor: tháng hiện tại theo MÁY
// CHỦ (meta.today) để dựng 18 tháng; d: báo cáo đang hiện; orders: đơn hàng đã tải của ngày đang chọn {date, rows}.
const state = { ym: null, k: '', day: null, q: '', anchor: null, d: null, orders: null };
let seq = 0;      // lượt tải báo cáo mới nhất — đổi bộ lọc nhanh thì phản hồi cũ về sau không đè phản hồi mới
let ordSeq = 0;   // lượt tải đơn hàng mới nhất
let navFrom = null;   // { seq, from, focus, top, y }: lượt tải mở từ nút ◀ ● ▶ của lịch → paintCalendar đặt lại chỗ + tiêu điểm

const dash = '<span class="bc-muted">—</span>';
const money = (v) => `<span title="${fmtMoneyFull(v)}">${fmtMoney(v)}</span>`;
const dm = (iso) => fmtDate(iso, true);   // "27/10"
const pad = (n) => String(n).padStart(2, '0');
const ymOf = (y, m) => `${y}-${pad(m)}`;
const ymLabel = (ym) => `${Number(ym.slice(5))}/${ym.slice(0, 4)}`;   // "10/2026" — như nhãn "T9/2026" của máy chủ
const dot = (k) => `<span class="ng-dot" style="background:${CH_COLOR[k] || CH_COLOR.khac}"></span>`;
// Tìm không dấu: "pho" khớp "Phố", "dong" khớp "Đông".
const norm = (s) => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[đĐ]/g, 'd').toLowerCase();

function shiftYm(ym, n) {
    let y = Number(ym.slice(0, 4)), m = Number(ym.slice(5, 7)) + n;
    while (m < 1) { m += 12; y -= 1; }
    while (m > 12) { m -= 12; y += 1; }
    return ymOf(y, m);
}
/** "2026-10" / "2026-9" hợp lệ (2000–2100, tháng 1–12 như máy chủ) → "2026-10"; sai → null. */
function validYm(s) {
    const m = /^(\d{4})-(\d{1,2})$/.exec(s || '');
    if (!m) return null;
    const y = Number(m[1]), mo = Number(m[2]);
    return y >= 2000 && y <= 2100 && mo >= 1 && mo <= 12 ? ymOf(y, mo) : null;
}
/** "YYYY-MM-DD" là ngày có thật → giữ; sai → null. */
function validDay(s) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s || '')) return null;
    const [y, m, d] = s.split('-').map(Number);
    const dt = new Date(y, m - 1, d);
    return dt.getFullYear() === y && dt.getMonth() === m - 1 && dt.getDate() === d ? s : null;
}
/** Nhãn kênh theo máy chủ (meta.channels) — thẻ đơn hàng lọc theo đúng nhãn này. */
function chLabel(k) {
    return (state.d?.meta?.channels || []).find((c) => c.key === k)?.label || CH_LABEL[k] || k || '';
}
/** Giờ hoá đơn: máy chủ cắt chuỗi thời lượng nên giờ trước 10h ra "9:40:" → "09:40" (hiển thị và sắp xếp). */
function hhmm(t) {
    const m = /^(\d{1,2}):(\d{2})/.exec(String(t || ''));
    return m ? `${m[1].padStart(2, '0')}:${m[2]}` : '';
}
/** lib/api.js của tab mở trước deploy chưa có kd.dailyReport → gọi thẳng method qua hàm gọi chung đã có từ trước. */
function fetchReport(year, month, channel) {
    if (api.kd?.dailyReport) return api.kd.dailyReport(year, month, channel);
    return api.call('bc.api.kd.get_daily_report', { year, month, channel: channel || undefined });
}

// ─── Số hệ thống cũ của tháng (tham chiếu) ───────────────────────────────────
const baSo = (x) => `Bán ra <b>${money(x.sales)}</b> · Trả về <b>${money(x.returns)}</b> · Thực bán <b>${money(x.net)}</b>`;

/** r: get_month_ref — {ly: cả tháng này của năm trước, this: cả tháng đang xem} (null khi tháng đó không thuộc hệ thống cũ);
 *  meta.gap: tháng đang xem không hệ thống nào có đủ số. */
function soCuHtml(r, d) {
    const m = d.meta, ly = r?.ly, day = r?.this;
    if (!ly && !day) return '';
    const thang = (y) => `${m.month}/${y}`, kenh = m.channel ? `, kênh ${escapeHtml(chLabel(m.channel))}` : '';
    // Vế "tháng này": số có phần của hệ thống cũ (day), hoặc số trên màn. Tháng đã trọn — kể cả hôm nay là ngày cuối tháng, như màn Theo
    // tháng — mới so thẳng với cả tháng năm trước.
    const nay = day || d.totals, tron = m.days_passed && m.days_passed >= m.days_total, g = tron && ly ? calcGrowth(nay.sales, ly.sales) : null;
    const soSanh = !ly || !ly.sales ? '' : r.meta?.gap ? `Tháng ${thang(m.year)} không hệ thống nào có đủ số nên không so được.`
        : tron ? `Bán ra tháng ${thang(m.year)} so với tháng đó: <span class="${growthClass(g)}">${growthText(g)}</span>.`
        : m.days_passed ? `Bán ra đến nay bằng <b>${fmtPct(nay.sales / ly.sales * 100)}</b> của cả tháng đó.` : '';
    const cauLy = ly ? `Cùng tháng năm trước (${thang(ly.year)}, cả tháng${kenh}, số hệ thống cũ${ly.mixed ? ' cộng ERPNext' : ''}): ${baSo(ly)}. ${soSanh}` : '';
    if (!day) return `<div class="ng-so-cu">${cauLy}</div>`;
    // mixed: tháng đó cả hai hệ thống cùng có bán. Số ở khung là số cộng, đã gồm phần trên màn: nói rõ để không ai cộng lần nữa.
    const [dau, sau] = day.mixed ? [`có số ở cả hệ thống cũ và ERPNext, cộng lại ${tron ? 'cả tháng' : 'đến nay'}`, ', đã gồm trong số cộng này']
        : [`nằm ở hệ thống cũ, chỉ có số ${tron ? 'cả tháng' : 'theo tháng'}`, ' nên không có phần này'];
    return `<div class="bc-alert">Tháng ${thang(m.year)} ${dau}${kenh}: ${baSo(day)}. Số từng ngày, khách hàng và đơn hàng
        bên dưới chỉ lấy từ hoá đơn trên ERPNext${sau}; xem thêm ở ${cu.linkLichSu('', 'Lịch sử bán hàng')}.${cauLy ? `<br>${cauLy}` : ''}</div>`;
}

/** Tải và hiện khung tham chiếu của tháng vừa vẽ. Đây là số phụ: quản trị đã tắt, máy chủ chưa có, hay lỗi mạng thì khung để
 *  trống, màn chính không đổi. lib/api.js của tab mở trước deploy chưa có api.ls → thôi. */
async function showSoCu(alive, d) {
    const r = api.ls?.monthRef ? await api.ls.monthRef(d.meta.year, d.meta.month, state.k).catch(() => null) : null;
    const khung = document.getElementById('ng-so-cu');
    if (!alive() || !khung) return;
    const { bottom, height } = khung.getBoundingClientRect();
    khung.innerHTML = soCuHtml(r, d);
    khung.style.visibility = '';
    // Người xem đã cuộn qua khung mà khung cao lên / thấp đi: giữ nguyên chỗ đang xem (trình duyệt có scroll anchoring tự lo; đang về chỗ cũ
    // thì chỗ đó đã tính cả khung này: lib/cho-cuon.js).
    if (bottom < 0 && !khung.closest('.bc-giu-cho') && !window.CSS?.supports?.('overflow-anchor', 'auto')) window.scrollBy(0, khung.offsetHeight - height);
}

// ─── Thanh lọc + URL ─────────────────────────────────────────────────────────
// 18 tháng gần nhất tính từ tháng hiện tại của MÁY CHỦ (chưa có phản hồi nào thì theo máy người xem); tháng đang xem
// nằm ngoài (link cũ, tháng chưa tới) → thêm vào danh sách chứ không lặng lẽ đổi sang tháng khác.
function anchorYm() {
    const now = new Date();
    return state.anchor || ymOf(now.getFullYear(), now.getMonth() + 1);
}

function monthOptions() {
    const anchor = anchorYm();
    const sel = state.ym || anchor;
    const list = [];
    for (let i = 0; i < MONTHS; i++) list.push(shiftYm(anchor, -i));
    if (!list.includes(sel)) { list.push(sel); list.sort().reverse(); }
    return list.map((x) => `<option value="${x}"${x === sel ? ' selected' : ''}>Tháng ${ymLabel(x)}</option>`).join('');
}

function syncUrl() {
    if (!/^#\/ngay(\?|$)/.test(location.hash)) return;   // đã sang màn khác
    const qs = new URLSearchParams();
    if (state.ym) qs.set('m', state.ym);
    if (state.k) qs.set('k', state.k);
    if (state.day) qs.set('d', state.day);
    const s = qs.toString();
    history.replaceState(history.state, '', `#/ngay${s ? `?${s}` : ''}`);
}

// ─── Ô số + dòng ngày cao nhất ───────────────────────────────────────────────
function ctxHtml(d) {
    const m = d.meta;
    const passed = m.is_current ? `đã qua ${fmtNum(m.days_passed)}/${fmtNum(m.days_total)} ngày` : `đủ ${fmtNum(m.days_total)} ngày`;
    const kenh = m.channel ? ` · kênh <b>${escapeHtml(chLabel(m.channel))}</b>` : '';
    return `<div class="ng-ctx" id="ng-ctx">Tháng <b>${fmtNum(m.month)}/${escapeHtml(m.year)}</b> · ${passed}${kenh} ·
        doanh số <b>chưa VAT</b>, toàn bộ hoá đơn (trừ opening) · trả về = hoá đơn trả hàng · so cùng kỳ tháng trước cùng số ngày</div>`;
}

function kpisHtml(d) {
    const m = d.meta, t = d.totals;
    const cmp = `vs ${m.prev_label} (cùng ${fmtNum(m.cmp_days)} ngày đầu)`;   // số ngày máy chủ THẬT SỰ đem so
    const g = (v, id) => `<span class="${growthClass(v)}" id="${id}">${growthText(v)}</span>`;
    const rate = t.return_rate_pct === null || t.return_rate_pct === undefined ? '—' : `${P2.format(t.return_rate_pct)}%`;
    return `<div class="bc-grid bc-grid-4" id="ng-kpi">
        ${statCard({ label: 'Bán ra tháng', icon: '💰', value: money(t.sales), rows: [[cmp, g(t.sales_growth_pct, 'ng-g-sales')]] })}
        ${statCard({ label: 'Trả về', icon: '↩️', tone: 'danger', value: money(t.returns),
            rows: [['Tỷ lệ trả', rate], ['HĐ trả', fmtNum(t.return_orders)]] })}
        ${statCard({ label: 'Thực bán', icon: '✅', tone: 'success', value: money(t.net), rows: [[cmp, g(t.net_growth_pct, 'ng-g-net')]] })}
        ${statCard({ label: 'Bán ra TB / ngày', icon: '📈', tone: 'warning',
            value: t.avg_per_day === null || t.avg_per_day === undefined ? '—' : money(t.avg_per_day),
            rows: [t.run_rate === null || t.run_rate === undefined ? ['Ngày có bán', fmtNum(t.selling_days)] : ['Ước cả tháng', money(t.run_rate)]] })}
    </div>`;
}

function bestHtml(d) {
    const t = d.totals, b = t.best_day;
    const head = b ? `🏆 Ngày bán cao nhất: <b>${escapeHtml(dm(b.date))} (${THU[b.weekday] || ''})</b> — ${money(b.sales)} · ` : '';
    return `<div class="ng-best" id="ng-best">${head}${fmtNum(t.orders)} hoá đơn bán · ${fmtNum(t.buyers)} khách mua · ${fmtNum(t.selling_days)} ngày có bán</div>`;
}

// ─── Lịch tháng: mỗi ô ghi BÁN RA của ngày (theo bộ lọc kênh); bấm ô = chọn ngày như bấm ở bảng ngày ─
/** "42,2 tr" → số + đơn vị nhỏ tách bằng dấu cách ngắt được: ô hẹp (điện thoại) thì đơn vị tự xuống dòng, số không bị
 *  cắt thành "42,…". fmtMoney chỉ ra chữ số, dấu phẩy / chấm và "tr" / "tỷ" / "k" nên không cần escape. */
function calVal(v) {
    const [num, unit] = fmtMoney(v).split(' ');
    return unit ? `${num} <span class="ng-cal-u">${unit}</span>` : num;
}

/** Ô có số = ngày đã qua có hoá đơn (bán hoặc trả, kể cả hoá đơn 0 đ — như bảng ngày cho bấm); ngày chưa tới và ngày không
 *  hoá đơn là ô trơn, không bấm được. Ô đậm so với ngày bán cao nhất trong các ngày ĐÃ QUA (ngày chưa tới không tính). */
function calCells(d) {
    const past = (d.days || []).filter((x) => !x.future);
    const max = Math.max(0, ...past.map((x) => x.sales || 0));
    const cells = {};
    for (const r of past) {
        if (!r.sales && !r.returns && !r.orders && !r.return_orders) continue;
        cells[r.date] = { v1: calVal(r.sales), hot: max > 0 && r.sales >= HOT * max,
            title: `Bán ra ${fmtMoneyFull(r.sales)} · Trả về ${fmtMoneyFull(r.returns)} · Thực bán ${fmtMoneyFull(r.net)} · ${fmtNum(r.orders)} HĐ bán`
                + `${r.return_orders ? ` · ${fmtNum(r.return_orders)} HĐ trả` : ''}` };
    }
    return cells;
}

/** Ngày đang chọn trên lịch, tại chỗ (không vẽ lại lịch): tô ĐÚNG MỘT ô — kể cả ô trơn khi ngày chọn ở bảng ngày là ngày
 *  không hoá đơn — và gỡ ở mọi ô khác. Mọi ô ngày mang data-ng-date (gắn lúc vẽ), không chỉ ô bấm được. */
function markCalDay() {
    document.querySelectorAll('#ng-cal [data-ng-date]').forEach((c) => {
        const on = c.getAttribute('data-ng-date') === state.day;
        c.classList.toggle('bc-selected', on);
        if (c.hasAttribute('data-cal-date')) c.setAttribute('aria-pressed', String(on));
    });
}

function paintCalendar(isCurrent) {
    const el = document.getElementById('ng-cal');
    const d = state.d;
    if (!el || !d) return;
    const m = d.meta;
    renderCalendar(el, { year: m.year, month: m.month, cells: calCells(d), selected: state.day,
        onSelect: (iso) => pickDay(iso, isCurrent) });
    // Gắn ngày cho MỌI ô ngày (lịch chỉ gắn cho ô bấm được); vòng "hôm nay" theo ngày của MÁY CHỦ (lịch tự tính theo đồng hồ
    // máy người xem); tên đọc của ô bấm được tách rõ ngày dương / âm / số (lịch ghép liền "2011 151 tr").
    const today = String(m.today || '').slice(0, 10);
    el.querySelectorAll('.bc-cal-cell:not(.bc-empty-cell)').forEach((c, i) => {
        const iso = `${ymOf(m.year, m.month)}-${pad(i + 1)}`;
        c.setAttribute('data-ng-date', iso);
        c.classList.toggle('bc-today', iso === today);
        if (c.hasAttribute('data-cal-date')) {
            const am = c.querySelector('.bc-cal-lunar')?.textContent || '';
            const so = (c.querySelector('.bc-cal-val')?.textContent || '').replace(/\s+/g, ' ').trim();
            c.setAttribute('aria-label', `Ngày ${dm(iso)}${am ? ` (âm ${am})` : ''} — bán ra ${so}`);
        }
    });
    markCalDay();
    // ◀ khoá ở tháng sớm nhất máy chủ nhận, ▶ khoá ở tháng hiện tại (không sang tháng chưa tới).
    const prev = el.querySelector('[data-cal-nav="-1"]'), next = el.querySelector('[data-cal-nav="1"]');
    if (prev) prev.disabled = state.ym <= MIN_YM;
    if (next) next.disabled = state.ym >= anchorYm();
    // Lượt tải mở từ nút ◀ ● ▶ của lịch (đúng lượt này), ngay khi lịch vẽ xong (không chờ biểu đồ): (1) thẻ lịch về đúng chỗ
    // trên màn hình như lúc bấm — trừ khi người xem đã tự cuộn trong lúc chờ; (2) tiêu điểm về nút vừa bấm (hoặc ● nếu nút
    // đó vừa bị khoá), chỉ khi tiêu điểm còn "mồ côi" (nút cũ đã bị thay) — không giành lại nếu người dùng đã đặt chỗ khác.
    if (navFrom && navFrom.seq === seq) {
        const { from, focus, top, y } = navFrom;
        navFrom = null;
        const card = document.getElementById('ng-cal-card');
        if (card && top !== null && Math.abs(window.scrollY - y) < 2) window.scrollBy(0, card.getBoundingClientRect().top - top);
        const a = document.activeElement;
        if (focus && (!a || a === document.body)) {
            (el.querySelector(`[data-cal-nav="${from}"]:not([disabled])`) || el.querySelector('[data-cal-nav="0"]'))?.focus({ preventScroll: true });
        }
    }
    // Nút ◀ ● ▶: tự xử lý (không đưa onNav cho lịch) vì lịch tính ● theo đồng hồ máy NGƯỜI XEM, còn màn này neo theo tháng
    // hiện tại của MÁY CHỦ. #ng-cal được dựng mới mỗi lượt vẽ thân màn nên chỉ gắn một lần cho mỗi phần tử.
    if (el.dataset.ngNav) return;
    el.dataset.ngNav = '1';
    el.addEventListener('click', (e) => {
        // Ô trơn đang là ngày chọn (chọn ở bảng ngày một ngày không hoá đơn, hoặc lọc kênh làm ô mất số): bấm = bỏ chọn, đúng
        // như chú thích dưới lịch "bấm lại để bỏ chọn" (ô có số do components/calendar.js lo).
        const plain = e.target.closest('[data-ng-date]:not([data-cal-date])');
        if (plain && state.day && plain.getAttribute('data-ng-date') === state.day) { pickDay(state.day, isCurrent); return; }
        const nav = e.target.closest('[data-cal-nav]');
        if (!nav || nav.disabled) return;
        const step = Number(nav.dataset.calNav);
        navMonth(step ? shiftYm(state.ym, step) : null, isCurrent, nav.dataset.calNav);
    });
}

/** ◀ ▶ (target = tháng đích) lùi / tới một tháng: không sang tháng chưa tới, không lùi quá MIN_YM. ● (target = null) LUÔN hỏi
 *  máy chủ tháng hiện tại của NÓ (không gửi năm / tháng) — tab để mở qua nửa đêm sang tháng mới bấm ● vẫn tới đúng tháng mới,
 *  không bị neo ở tháng của lượt tải trước. Thân màn dựng lại cả khối → ghi chỗ thẻ lịch trên màn hình và nút vừa bấm cho
 *  lượt tải sắp mở (seq + 1) để paintCalendar đặt lại. */
function navMonth(target, isCurrent, from) {
    if (target !== null) {
        const anchor = anchorYm();
        if (target > anchor) target = anchor;
        if (target < MIN_YM) target = MIN_YM;
        if (target === state.ym) return;
    }
    const card = document.getElementById('ng-cal-card');
    navFrom = { seq: seq + 1, from, focus: !!document.activeElement?.closest?.('#ng-cal [data-cal-nav]'),
        top: card ? card.getBoundingClientRect().top : null, y: window.scrollY };
    state.ym = target;
    fill('ng-thang', monthOptions());
    load(isCurrent, false);
}

// ─── Bảng kênh (luôn đủ mọi kênh, không theo bộ lọc) ─────────────────────────
function channelTable(d) {
    return dataTable({ rows: d.channel_totals || [], scrollButtons: false, emptyMessage: 'Chưa có số theo kênh',
        // 5 dòng theo thứ tự kênh cố định của máy chủ → không cần sắp xếp (bớt biểu tượng, đủ chỗ trên điện thoại)
        columns: [
            { key: 'label', label: 'Kênh', align: 'left', sortable: false, render: (c) => `${dot(c.key)}${escapeHtml(c.label)}` },
            { key: 'sales', label: 'Bán ra', sortable: false, render: (c) => money(c.sales) },
            { key: 'returns', label: 'Trả về', sortable: false, render: (c) => (c.returns ? `<span class="ng-ret">${money(c.returns)}</span>` : dash) },
            { key: 'net', label: 'Thực bán', sortable: false, render: (c) => `<b>${money(c.net)}</b>` },
            { key: 'share_pct', label: 'Tỷ trọng', sortable: false, render: (c) => fmtPct(c.share_pct) },
        ] });
}

// ─── Chi tiết theo ngày: chỉ ngày đã qua, mới nhất trước; bấm ngày → khách + đơn hàng ─
function dayRows(d) { return (d.days || []).filter((x) => !x.future).slice().reverse(); }

function daysTable(d) {
    const rows = dayRows(d);
    const columns = [
        { key: 'date', label: 'Ngày', align: 'left', render: (r) => {
            const on = r.date === state.day;
            return `<button type="button" class="ng-daybtn${r.weekday === SUNDAY ? ' ng-sun' : ''}${on ? ' ng-on' : ''}" data-ng-day="${escapeHtml(r.date)}"
                aria-pressed="${on}">${escapeHtml(dm(r.date))} · ${THU[r.weekday] || ''}</button>`;
        } },
        { key: 'sales', label: 'Bán ra', render: (r) => (r.sales ? money(r.sales) : dash) },
        { key: 'returns', label: 'Trả về', render: (r) => (r.returns ? `<span class="ng-ret">${money(r.returns)}</span>` : dash) },
        { key: 'net', label: 'Thực bán', render: (r) => (r.sales || r.returns ? `<b>${money(r.net)}</b>` : dash) },
        { key: 'orders', label: 'HĐ', render: (r) => `${fmtNum(r.orders)}${r.return_orders ? ` <span class="bc-muted">· ${fmtNum(r.return_orders)} trả</span>` : ''}` },
        { key: 'buyers', label: 'Khách', render: (r) => fmtNum(r.buyers) },
    ];
    // Đang lọc một kênh thì cột phân tách kênh (không theo bộ lọc) chỉ gây nhầm → ẩn.
    if (!d.meta.channel) {
        columns.push({ key: 'channels', label: 'Theo kênh', align: 'left', sortable: false, render: (r) => {
            const parts = Object.entries(r.channels || {}).sort((a, b) => b[1] - a[1]);
            if (!parts.length) return dash;
            return `<span class="ng-chips">${parts.map(([k, v]) =>
                `<span class="ng-chip">${dot(k)}${escapeHtml(chLabel(k))} ${fmtMoney(v)}</span>`).join('')}</span>`;
        } });
    }
    // Mở bằng link có ngày (hoặc sau ↻): bảng mở đúng trang chứa ngày đang chọn.
    const at = rows.findIndex((r) => r.date === state.day);
    return dataTable({ rows, columns, nho: ['ngay', d.meta.year, d.meta.month, d.meta.channel], sortKey: 'date', sortDir: 'desc', page: at > 0 ? Math.floor(at / PAGE) : 0,
        emptyMessage: 'Chưa có ngày nào trong kỳ' });
}

/** Ngày chọn trên lịch không nằm ở trang bảng ngày đang xem → lật bảng tới trang có ngày đó bằng chính nút trang của
 *  components/data-table.js (về trang 1 rồi "Sau ›" tới khi thấy): giữ nguyên thứ tự đang hiện — cách sắp người xem đã chọn,
 *  kể cả thứ tự các dòng bằng nhau — và chỗ cuộn ngang của bảng (nút trang của bảng đưa cuộn ngang về đầu). */
function showDayRow(day) {
    const root = document.getElementById('ng-days-table');
    const has = () => !!root.querySelector(`[data-ng-day="${day}"]`);
    if (!root || has()) return;
    const left = root.querySelector('.bc-table-scroll')?.scrollLeft || 0;
    const btn = (dir) => root.querySelector(`.bc-pager-btn[data-dir="${dir}"]:not([disabled])`);
    for (let i = 0, b; i < 50 && (b = btn(-1)); i++) b.click();
    for (let i = 0, b; i < 50 && !has() && (b = btn(1)); i++) b.click();
    const sc = root.querySelector('.bc-table-scroll');
    if (sc) sc.scrollLeft = left;
}

/** Tô ngày đang chọn TẠI CHỖ ở bảng ngày và trên lịch (không vẽ lại bảng → giữ nguyên trang đang xem); nền dòng do CSS
 *  :has(.ng-on) lo. */
function markSelectedDay() {
    document.querySelectorAll('#ng-days [data-ng-day]').forEach((b) => {
        const on = b.getAttribute('data-ng-day') === state.day;
        b.classList.toggle('ng-on', on);
        b.setAttribute('aria-pressed', String(on));
    });
    markCalDay();
}

// ─── Khách hàng: gộp theo khách (cả tháng hoặc ngày đang chọn), tìm không dấu ─
function custRows() {
    const agg = new Map();
    for (const r of state.d?.customers || []) {
        if (state.day && r.date !== state.day) continue;
        let a = agg.get(r.customer);
        if (!a) {
            a = { customer: r.customer, customer_name: r.customer_name, channel: r.channel, sales: 0, returns: 0, orders: 0,
                return_orders: 0, days: new Set() };
            agg.set(r.customer, a);
        }
        a.sales += r.sales || 0;
        a.returns += r.returns || 0;
        a.orders += r.orders || 0;
        a.return_orders += r.return_orders || 0;
        if (r.orders) a.days.add(r.date);
        a.channel = r.channel;
    }
    let rows = [...agg.values()].map((a) => ({ ...a, net: a.sales - a.returns, n_days: a.days.size }));
    const q = norm(state.q).trim();
    if (q) rows = rows.filter((a) => norm(a.customer_name).includes(q) || norm(a.customer).includes(q));
    rows.sort((x, y) => y.net - x.net);
    return { rows, q };
}

function renderCust() {
    if (!state.d) return;
    const { rows, q } = custRows();
    fill('ng-cust-title', state.day
        ? `Khách hàng ngày ${escapeHtml(dm(state.day))} <button type="button" class="bc-btn bc-btn-sm ng-clear" data-ng-clear>× Xem cả tháng</button>`
        : 'Khách hàng — cả tháng');
    const s = rows.reduce((x, a) => x + a.sales, 0), n = rows.reduce((x, a) => x + a.net, 0);
    fill('ng-cust-sum', `${fmtNum(rows.length)} khách · bán ra <b>${money(s)}</b> · thực bán <b>${money(n)}</b>${q ? ' · đang lọc theo tìm kiếm' : ''}`);
    const columns = [
        { key: 'customer_name', label: 'Khách', align: 'left', sortValue: (a) => String(a.customer_name || a.customer || ''),
            render: (a) => `<span class="ng-cust-name" title="${escapeHtml(a.customer)}">${escapeHtml(a.customer_name || a.customer || '—')}</span>` },
        { key: 'channel', label: 'Kênh', align: 'left', sortValue: (a) => chLabel(a.channel), render: (a) => `${dot(a.channel)}${escapeHtml(chLabel(a.channel))}` },
        { key: 'sales', label: 'Bán ra', render: (a) => (a.sales ? money(a.sales) : dash) },
        { key: 'returns', label: 'Trả về', render: (a) => (a.returns ? `<span class="ng-ret">${money(a.returns)}</span>` : dash) },
        { key: 'net', label: 'Thực bán', render: (a) => `<b>${money(a.net)}</b>` },
        { key: 'orders', label: 'HĐ', render: (a) => `${fmtNum(a.orders)}${a.return_orders ? ` <span class="bc-muted">· ${fmtNum(a.return_orders)} trả</span>` : ''}` },
    ];
    if (!state.day) columns.push({ key: 'n_days', label: 'Số ngày mua', render: (a) => fmtNum(a.n_days) });
    fill('ng-cust-table', dataTable({ rows, columns, nho: ['khach', state.ym, state.k, state.day, q], sortKey: 'net', sortDir: 'desc',
        emptyMessage: q ? 'Không có khách khớp tìm kiếm' : (state.day ? 'Ngày này không có hoá đơn' : 'Chưa có khách mua trong tháng') }));
}

// ─── Chi tiết đơn hàng của ngày đang chọn (bc.api.kd.get_orders) ─────────────
/** Đang lọc kênh → chỉ hoá đơn của kênh đó (get_orders trả nhãn kênh của từng hoá đơn; lọc phía trình duyệt). */
function orderRows() {
    const rows = state.orders?.rows || [];
    if (!state.k) return rows;
    const label = chLabel(state.k);
    return rows.filter((r) => r.channel === label);
}

function paintOrders() {
    const all = state.orders?.rows || [];
    const rows = orderRows();
    const kenh = state.k ? chLabel(state.k) : '';
    fill('ng-orders-sub', kenh ? `Chỉ hoá đơn kênh <b>${escapeHtml(kenh)}</b> · ${fmtNum(rows.length)}/${fmtNum(all.length)} hoá đơn của ngày` : '');
    fill('ng-orders-body', dataTable({
        rows, nho: ['don', state.day, state.k], sortKey: 'posting_time', sortDir: 'desc',
        emptyMessage: kenh && all.length ? `Ngày này không có hoá đơn của kênh ${kenh}` : 'Không có hoá đơn trong ngày',
        columns: [
            { key: 'name', label: 'Hoá đơn', align: 'left',
                render: (r) => `<a href="/app/sales-invoice/${encodeURIComponent(r.name)}" target="_blank" rel="noopener">${escapeHtml(r.name)}</a>` },
            { key: 'customer_name', label: 'Khách hàng', align: 'left' },
            { key: 'channel', label: 'Kênh', align: 'left' },
            { key: 'amount', label: 'Giá trị', sortValue: (r) => (r.is_return ? -r.amount : r.amount),
                render: (r) => `<span class="${r.is_return ? 'bc-txt-danger' : ''}">${r.is_return ? '−' : ''}${fmtNum(r.amount)}</span>` },
            { key: 'is_return', label: 'Loại', render: (r) => (r.is_return ? '<span class="bc-badge bc-badge-danger">Trả</span>' : '<span class="bc-badge bc-badge-success">Bán</span>') },
            { key: 'posting_time', label: 'Giờ', sortValue: (r) => hhmm(r.posting_time), render: (r) => escapeHtml(hhmm(r.posting_time) || '—') },
        ],
    }));
}

/** Vẽ thẻ đơn hàng theo ngày đang chọn: chưa chọn → lời nhắc; đã tải đúng ngày (đổi kênh) → lọc lại tại chỗ; còn lại → tải. */
async function showOrders(isCurrent) {
    const my = ++ordSeq;
    const day = state.day;
    fill('ng-orders-title', day ? `Chi tiết đơn hàng — ngày ${escapeHtml(fmtDate(day))}` : 'Chi tiết đơn hàng');
    if (!day) {
        fill('ng-orders-sub', '');
        fill('ng-orders-body', emptyState({ icon: '🧾', title: 'Bấm một ngày trên lịch hoặc ở bảng Chi tiết theo ngày để xem đơn hàng' }));
        return;
    }
    if (state.orders?.date === day) { paintOrders(); return; }
    fill('ng-orders-sub', '');
    fill('ng-orders-body', skeleton(44, 4, 6));
    try {
        const res = await api.kd.orders(day);
        if (my !== ordSeq || !isCurrent()) return;   // đã chọn ngày khác / đổi tháng trong lúc chờ → bỏ phản hồi cũ
        state.orders = { date: day, rows: res?.rows || [] };
        paintOrders();
    } catch (err) {
        if (my !== ordSeq || !isCurrent()) return;
        thuLai(fill('ng-orders-body', errorState(err, 'Không tải được đơn hàng của ngày')), () => showOrders(isCurrent));   // lỗi chỉ hỏng thẻ này
    }
}

/** Bấm một ngày trên lịch / ở bảng ngày (bấm lại = bỏ chọn): tô ô + dòng tại chỗ, bảng khách theo ngày, thẻ đơn hàng tải
 *  đơn của ngày. */
function pickDay(day, isCurrent) {
    // "× Xem cả tháng" nằm trong tiêu đề thẻ khách, bị vẽ lại → bấm bằng bàn phím thì tiêu điểm rơi về đầu trang.
    const clearing = !!document.activeElement?.closest?.('[data-ng-clear]');
    state.day = state.day === day ? null : day;
    state.orders = null;
    syncUrl();
    if (state.day) showDayRow(state.day);   // để dòng của ngày được tô
    markSelectedDay();
    renderCust();
    // … đặt tiêu điểm lên tiêu đề thẻ (không lên ô tìm: điện thoại sẽ bật bàn phím), Tab tiếp là tới ô tìm khách.
    const title = clearing && document.getElementById('ng-cust-title');
    if (title) { title.tabIndex = -1; title.focus({ preventScroll: true }); }
    if (state.day) document.getElementById('ng-cust')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return showOrders(isCurrent);
}

// ─── Biểu đồ ─────────────────────────────────────────────────────────────────
async function drawCharts(d, alive) {
    const days = d.days || [];
    const cd = d.channel_days || {};
    const m = d.meta;
    // 1) Cột chồng bán ra theo ngày × kênh: chỉ kênh có số; ngày chưa tới = null.
    const sets = (cd.keys || []).filter((k) => (cd.sales?.[k] || []).some((v) => v)).map((k) => ({
        label: chLabel(k), data: (cd.sales[k] || []).map((v, i) => (days[i]?.future ? null : v)),
        backgroundColor: CH_COLOR[k] || CH_COLOR.khac, borderWidth: 0, borderRadius: 3, maxBarThickness: 26, stack: 'ban' }));
    if (!sets.length) fill('ng-stack-wrap', emptyState({ icon: '📭', title: 'Tháng này chưa có doanh số bán ra' }));
    const Chart = await loadChartLib();
    if (!alive() || !document.getElementById('ng-cum-wrap')) return;   // đã đổi bộ lọc / sang màn khác
    charts.destroy();
    // Lần trước chưa tải được thư viện: khung đang là câu lỗi
    ['ng-cum', ...(sets.length ? ['ng-stack'] : [])].filter((id) => !document.getElementById(id)).forEach((id) => fill(`${id}-wrap`, `<canvas id="${id}"></canvas>`));
    const labels = days.map((x) => `${x.day}`);
    const legend = { position: 'bottom', labels: { boxWidth: 12, font: { size: 11 } } };
    const el1 = document.getElementById('ng-stack');
    if (el1 && sets.length) {
        charts.add(new Chart(el1, {
            type: 'bar',
            data: { labels, datasets: sets },
            options: {
                maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
                plugins: { legend, tooltip: {
                    filter: (it) => !!it.parsed.y,
                    callbacks: {
                        title: (items) => { const x = days[items[0]?.dataIndex]; return x ? `${dm(x.date)} (${THU[x.weekday] || ''})` : ''; },
                        label: (c) => `${c.dataset.label}: ${fmtMoney(c.parsed.y)}`,
                        // Ngày không kênh nào có số: bộ lọc trên bỏ hết dòng, tiêu đề (ngày) cũng rỗng → không vẽ ô chú thích
                        // (để lại chân thì hiện một ô "Tổng bán ra: 0" trơ trọi không biết của ngày nào).
                        footer: (items) => (items.length ? `Tổng bán ra: ${fmtMoney(items.reduce((s, it) => s + (it.parsed.y || 0), 0))}` : ''),
                    } } },
                scales: {
                    x: { stacked: true, ticks: { maxRotation: 0, font: { size: 10 },
                        color: (c) => (days[c.tick?.value ?? c.index]?.weekday === SUNDAY ? '#dc2626' : '#4b5563') } },
                    y: { stacked: true, beginAtZero: true, ticks: { callback: (v) => fmtMoney(v) } },
                },
            },
        }));
    }
    // 2) Luỹ kế thực bán: tháng này (tới ngày đã qua) và tháng trước cùng ngày-trong-tháng.
    const cum = d.cum || {};
    const prev = labels.map((_, i) => (cum.prev && i < cum.prev.length ? cum.prev[i] : null));
    charts.add(new Chart(document.getElementById('ng-cum'), {
        type: 'line',
        data: { labels, datasets: [
            { label: `Tháng ${m.month}/${m.year}`, data: cum.cur || [], borderColor: '#7c3aed', backgroundColor: 'rgba(124,58,237,.12)',
                fill: true, tension: .25, pointRadius: 2, spanGaps: false },
            { label: `${m.prev_label} (cùng ngày)`, data: prev, borderColor: '#94a3b8', backgroundColor: 'transparent',
                borderDash: [6, 4], tension: .25, pointRadius: 0 },
        ] },
        options: {
            maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
            plugins: { legend, tooltip: { callbacks: {
                title: (items) => `Ngày ${items[0]?.label}`,
                label: (c) => `${c.dataset.label}: ${c.parsed.y === null || c.parsed.y === undefined ? '—' : fmtMoney(c.parsed.y)}`,
            } } },
            // Tháng chưa có số (mọi điểm = 0): không có hai mốc dưới thì Chart.js tự chọn trục −1..1 và nhãn làm tròn thành
            // "-1 -1 -0 0 0 1 1" → trục từ 0, cao tối thiểu 1 triệu. Tháng có số từ 1 triệu trở lên không đổi gì.
            scales: { x: { ticks: { maxRotation: 0, font: { size: 10 } } },
                y: { beginAtZero: true, suggestedMax: 1000000, ticks: { callback: (v) => fmtMoney(v) } } },
        },
    }));
}

// ─── Thân màn ────────────────────────────────────────────────────────────────
function card(title, inner, id = '') {
    return `<div class="bc-card ng-card"${id ? ` id="${id}"` : ''}>
        <div class="bc-card-head"><div class="bc-card-title">${title}</div></div>${inner}</div>`;
}

function renderBody(body, d, isCurrent) {
    const m = d.meta;
    if (!m.days_passed) {   // tháng chưa bắt đầu: không ô số / biểu đồ / bảng
        body.innerHTML = emptyState({ icon: '🗓️', title: `Tháng ${m.month}/${m.year} chưa bắt đầu` });
        return;
    }
    const kenh = m.channel ? ` — kênh ${escapeHtml(chLabel(m.channel))}` : '';
    body.innerHTML = `${ctxHtml(d)}${kpisHtml(d)}${bestHtml(d)}
        ${card(`Lịch doanh số${kenh}`, `<div class="ng-cal" id="ng-cal"></div>
            <div class="bc-note ng-cal-note">Số trong ô = <b>bán ra</b> của ngày · ô tím đậm = ngày đạt từ 70% ngày bán cao nhất tháng ·
                bấm một ngày để xem khách hàng và đơn hàng của ngày đó (bấm lại để bỏ chọn).</div>`, 'ng-cal-card')}
        ${card('Bán ra theo ngày — phân tách kênh', `<div class="ng-split">
            <div><div class="bc-chart-wrap" id="ng-stack-wrap"><canvas id="ng-stack"></canvas></div>
                <div class="bc-note">Biểu đồ &amp; bảng kênh luôn đủ mọi kênh (không theo bộ lọc) để so sánh tỷ trọng.</div></div>
            <div id="ng-kenh-table">${channelTable(d)}</div></div>`)}
        ${card(`Luỹ kế thực bán — tháng này vs ${escapeHtml(m.prev_label)}`,
            '<div class="bc-chart-wrap" id="ng-cum-wrap"><canvas id="ng-cum"></canvas></div>')}
        ${card('Chi tiết theo ngày', `<div class="bc-note ng-hint">Bấm vào một ngày để xem khách hàng và đơn hàng của ngày đó (bấm lại để bỏ chọn).</div>
            <div id="ng-days-table">${daysTable(d)}</div>`, 'ng-days')}
        <div class="bc-card ng-card" id="ng-cust">
            <div class="bc-card-head"><div class="bc-card-title" id="ng-cust-title">Khách hàng</div>
                <input class="bc-input ng-search" id="ng-q" type="search" placeholder="Tìm khách (không cần dấu)…" aria-label="Tìm khách hàng"
                    autocomplete="off" value="${escapeHtml(state.q)}"></div>
            <div class="ng-sum" id="ng-cust-sum"></div>
            <div id="ng-cust-table"></div>
        </div>
        <div class="bc-card ng-card" id="ng-orders">
            <div class="bc-card-head"><div class="bc-card-title" id="ng-orders-title">Chi tiết đơn hàng</div></div>
            <div class="ng-sum" id="ng-orders-sub"></div>
            <div id="ng-orders-body"></div>
        </div>`;
    paintCalendar(isCurrent);
    renderCust();
}

// ─── Tải ─────────────────────────────────────────────────────────────────────
/** keepDay: giữ ngày đang chọn nếu ngày đó còn trong dữ liệu (đổi kênh, mở bằng link có ngày); đổi tháng thì bỏ chọn. */
async function load(isCurrent, keepDay) {
    const body = document.getElementById('ng-body');
    if (!body) return;
    const my = ++seq;
    const alive = () => my === seq && isCurrent();
    if (!keepDay) { state.day = null; state.orders = null; ordSeq++; }
    syncUrl();
    // Đổi tháng bằng ◀ ● ▶ của lịch: giữ chiều cao thân màn trong lúc chờ — khung chờ ngắn hơn nhiều, trang co lại thì trình
    // duyệt kéo trang lên và lịch trôi khỏi chỗ người xem đang nhìn.
    const keepH = navFrom?.seq === my ? body.offsetHeight : 0;
    charts.destroy();   // huỷ biểu đồ cũ TRƯỚC khi khung chờ thay canvas
    const khung = document.getElementById('ng-so-cu');   // chữ trong khung là của tháng / kênh cũ: che đi, giữ chỗ
    if (khung) khung.style.visibility = 'hidden';
    body.innerHTML = `${skeletonGrid(4, 110)}<div class="bc-mt-3">${skeleton(300)}</div>`;
    body.style.minHeight = keepH ? `${keepH}px` : '';
    const [y, mo] = state.ym ? state.ym.split('-').map(Number) : [undefined, undefined];
    let d;
    try {
        d = await fetchReport(y, mo, state.k);
        if (!alive()) return;   // phản hồi cũ (đã đổi bộ lọc / sang màn khác) → bỏ
    } catch (err) {
        if (!alive()) return;
        state.d = null;
        fill('ng-so-cu', '');
        body.style.minHeight = '';
        body.innerHTML = errorState(err, 'Không tải được doanh số theo ngày');
        thuLai(body, () => load(isCurrent, keepDay));
        return;
    }
    state.d = d;
    state.ym = ymOf(d.meta.year, d.meta.month);
    if (d.meta.today) state.anchor = String(d.meta.today).slice(0, 7);
    fill('ng-thang', monthOptions());
    if (state.day && !(d.days || []).some((x) => x.date === state.day && !x.future)) { state.day = null; state.orders = null; }
    syncUrl();
    body.style.minHeight = '';   // cùng lượt với vẽ thân mới → trang không co lại giữa chừng
    renderBody(body, d, isCurrent);
    showSoCu(alive, d);          // không chờ: số phụ về sau thì hiện sau
    if (!d.meta.days_passed) return;
    // Biểu đồ lỗi (CDN chặn / mạng yếu) chỉ thay khung biểu đồ, không xoá số đã hiện.
    const veBieuDo = () => drawCharts(d, alive).catch((e) => {
        if (alive()) ['ng-stack-wrap', 'ng-cum-wrap'].forEach((id) => thuLai(fill(id, errorState(e, 'Không tải được biểu đồ')), veBieuDo));
    });
    await Promise.all([veBieuDo(), showOrders(alive)]);
}

export async function render({ container, query, isCurrent = () => true }) {
    charts.destroy();
    const q = query || {};
    const day = validDay(q.d);
    // Link cũ #/ngay?m=2026-10 vẫn mở đúng tháng; k / d sai → bỏ qua; chỉ có d → mở tháng của ngày đó (d ngoài 2000–2100 coi
    // như sai, như m: không gửi tháng máy chủ không nhận).
    state.ym = validYm(q.m) || (day ? validYm(day.slice(0, 7)) : null);
    state.k = CHANNELS.some(([k]) => k && k === q.k) ? q.k : '';
    state.day = day && state.ym && day.startsWith(state.ym) ? day : null;
    state.q = daChon('q') || '';
    state.d = null;
    state.orders = null;
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Doanh số theo ngày</div>
                <div class="bc-view-banner-sub">Bán ra · trả về · thực bán từng ngày — theo kênh &amp; khách hàng</div></div>
        </div>
        <div class="bc-filter-bar ng-filter">
            <label>Tháng <select class="bc-input" id="ng-thang">${monthOptions()}</select></label>
            <label>Kênh <select class="bc-input" id="ng-kenh">${CHANNELS.map(([k, l]) =>
                `<option value="${k}"${k === state.k ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
        </div>
        <div id="ng-so-cu"></div>
        <div id="ng-body"></div>
        ${fmt.salesBasisNote ? fmt.salesBasisNote() : ''}`;
    const body = document.getElementById('ng-body');
    document.getElementById('ng-thang').addEventListener('change', (e) => { state.ym = validYm(e.target.value) || state.ym; load(isCurrent, false); });
    document.getElementById('ng-kenh').addEventListener('change', (e) => { state.k = e.target.value; load(isCurrent, true); });
    // Gắn MỘT lần lên #ng-body (sống suốt lượt dựng màn): bấm ngày ở bảng, "× Xem cả tháng", gõ tìm khách (ô lịch do
    // components/calendar.js bắt trên #ng-cal; nút ◀ ● ▶ do paintCalendar tự bắt).
    body.addEventListener('click', (e) => {
        const b = e.target.closest('[data-ng-day]');
        if (b) { pickDay(b.getAttribute('data-ng-day'), isCurrent); return; }
        if (state.day && e.target.closest('[data-ng-clear]')) pickDay(state.day, isCurrent);
    });
    body.addEventListener('input', (e) => {
        if (e.target.id !== 'ng-q') return;
        doiChon(state, 'q', e.target.value);
        renderCust();
    });
    await load(isCurrent, true);
}

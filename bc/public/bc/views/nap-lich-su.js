// #/nap-lich-su — Nạp số hệ thống cũ (CHỈ System Manager; máy chủ guard mọi method của bc.api.ls_nap). Một lượt get_status()
// vẽ các khối: Trạng thái · Mốc dùng số cũ · Dùng trong báo cáo · Khớp khách hàng, mã hàng · Nhóm cũ → kênh, loại hàng · Nạp
// file · Xoá dữ liệu lịch sử. Chưa nạp gì thì chỉ có Trạng thái và Nạp file.
//
// Nạp file đi hai bước trên CÙNG một bản byte đọc sẵn vào bộ nhớ: "Kiểm tra file" (preview, không ghi gì) rồi "Nạp vào hệ thống"
// (commit, máy chủ so lại mã SHA-256 và `state` — dấu vết của số cũ, mốc, loại hàng, liên kết lúc kiểm tra: đã đổi thì từ chối).
// Hai lượt này gửi multipart bằng fetch ngay ở đây; mọi lệnh khác qua lib/api.js. Đứt mạng / quá giờ giữa lúc nạp thì máy chủ có
// thể ĐÃ ghi xong, còn đang ghi (`busy`) hoặc không nhận được gì: hỏi lại get_status() rồi mới kết luận.
//
// Mỗi lúc chỉ MỘT lệnh chạy (st.ban), mọi nút của màn tắt tới khi xong. Lời báo (st.tin) nằm cạnh nút đã gây ra nó và giữ tới thao
// tác sau. st sống qua các lần vào màn: đang nạp mà sang màn khác thì quay lại vẫn thấy lượt nạp đó và kết quả của nó.

import * as api from '../lib/api.js';
import { escapeHtml, fmtDate, fmtMoney, fmtMoneyFull, fmtNum, fmtPct } from '../lib/format.js';
import { dataTable } from '../components/data-table.js';
import { kpiGrid } from '../components/kpi-grid.js';
import { showToast } from '../components/toast.js';
import { skeleton } from '../components/skeleton.js';
import { emptyState, errorState } from '../components/empty-state.js';
import { baoTaiTrang, doiLoi, loiMayChu, nutLoi } from '../lib/loi.js';

const TOI_DA_MB = 24;                   // như GH_TEP của bc.api.ls_nap
const CHO_TOI_DA = 180 * 1000;          // ms — quá lâu thế này thì thôi chờ một lượt gửi file
const NHIP_HOI = [0, 2, 3, 5, 10];      // giây nghỉ trước mỗi lần hỏi lại (máy chủ có thể vẫn đang ghi)
const NHIP_BAN = 10, LAN_BAN = 30;      // hỏi hết các nhịp trên mà máy chủ còn đang ghi: hỏi tiếp mỗi 10 giây, khoảng 5 phút
const THANG_DAU_BANG_CU = 4;            // bảng phân tích cũ tính năm tài chính từ tháng 4 (của bc: theo BC Settings, lấy từ API)
const LOAI = { tet: 'Hàng Tết', traditional: 'Truyền thống', other: 'Khác' };
const AI_DAT = { auto: 'gợi ý', admin: 'quản trị chọn' };
const FORM_KHACH = '/app/bc-sales-history-customer/', FORM_HANG = '/app/bc-sales-history-item/';
const MIGRATE = 'Chưa chạy bench migrate cho BC Settings / BC Sales History — chưa nạp / chỉnh được số hệ thống cũ.';

const st = {
    tt: null,     // phản hồi get_status() gần nhất
    cu: '',       // đọc lại trạng thái sau một thay đổi bị lỗi → st.tt có thể đã cũ (chữ = lý do)
    tep: null,    // file đã chọn và qua kiểm sơ: {ten, co, blob}
    xem: null,    // phản hồi preview() của đúng st.tep, so với trạng thái lúc kiểm tra
    kiemLai: false,   // kết quả kiểm tra vừa bị bỏ vì trạng thái đã đổi / đọc lại → nhắc kiểm tra lại
    moc: null,    // tháng đang chọn ở ô Mốc mà chưa lưu
    ban: null,    // lệnh đang chạy: {o: chỗ hiện tiến độ, chu, nut: bộ chọn của điều khiển đã bấm}
    tin: null,    // lời báo sau cùng: {o, loai: ok | loi | tin, chu, them: HTML nối sau, cho: báo lúc đang ở màn khác}
    do: null,     // lượt nạp chưa rõ kết quả: {xem, truoc: info trước khi nạp, vi: vì sao chưa rõ}
};

// ─── Chữ và số ───────────────────────────────────────────────────────────────
const my = (ym) => `${ym.slice(5, 7)}/${ym.slice(0, 4)}`;                      // "2026-04" → "04/2026"
const khoang = (a, b) => (a === b ? my(a) : `${my(a)} – ${my(b)}`);
const nb = (chu) => `<span class="nl-nb">${escapeHtml(chu)}</span>`;           // cụm số không gãy dòng ở giữa
const tien = (v) => `<span class="nl-nb" title="${fmtMoneyFull(v)}">${fmtMoney(v)}</span>`;
const phu = (chu) => (chu ? `<span class="nl-phu">${escapeHtml(chu)}</span>` : '');
const nhan = (chu, mau) => `<span class="bc-badge bc-badge-${mau}">${escapeHtml(chu)}</span>`;
const nhanMoc = (ai) => (AI_DAT[ai] ? nhan(AI_DAT[ai], ai === 'admin' ? 'primary' : 'warning') : '');
const dungLuong = (byte) => (byte < 1024 * 1024 ? `${fmtNum(Math.max(1, byte / 1024))} KB`
    : `${(byte / 1024 / 1024).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} MB`);
const tenNhom = (g) => g || '(không ghi nhóm)';
const dem = (n) => (n === null || n === undefined ? '—' : fmtNum(n));
const soDong = (x) => `${dem(x.rows)} dòng, ${dem(x.customers)} khách, ${dem(x.items)} mã hàng`;
/** "2 khách, 1 mã hàng", bỏ vế bằng 0. */
const khachHang = (k, h) => [k && `${fmtNum(k)} khách`, h && `${fmtNum(h)} mã hàng`].filter(Boolean).join(', ');

/** "2026-10-27 10:30:00.000000" → "10:30 ngày 27/10/2026". */
function luc(s) {
    const [ngay, gio = ''] = String(s || '').replace('T', ' ').split(' ');
    return ngay ? `${gio ? `${gio.slice(0, 5)} ngày ` : ''}${fmtDate(ngay)}` : '—';
}

function congThang(ym, n) {
    const i = Number(ym.slice(0, 4)) * 12 + Number(ym.slice(5, 7)) - 1 + n;
    return `${Math.floor(i / 12)}-${String(i % 12 + 1).padStart(2, '0')}`;
}

/** Các tháng từ a đến b, tính cả hai đầu (a sau b → rỗng). */
function cacThang(a, b) {
    const ra = [];
    for (let t = a; t <= b; t = congThang(t, 1)) ra.push(t);
    return ra;
}

/** ["2026-05", "2026-06", "2026-09"] → "05/2026 – 06/2026, 09/2026". */
function gopThang(ds) {
    const doan = [];
    for (const t of ds) {
        const cuoi = doan[doan.length - 1];
        if (cuoi && congThang(cuoi[1], 1) === t) cuoi[1] = t;
        else doan.push([t, t]);
    }
    return doan.map(([a, b]) => khoang(a, b)).join(', ');
}

/** Tên nhóm trong một câu: “A”, “B” và 3 nhóm khác. */
function keNhom(ds) {
    const dau = ds.slice(0, 8).map((g) => `“${tenNhom(g)}”`).join(', ');
    return ds.length > 8 ? `${dau} và ${fmtNum(ds.length - 8)} nhóm khác` : dau;
}

// ─── Khung của một khối, nút, lời báo ────────────────────────────────────────
/** Một khối: tiêu đề, một câu nói khối này để làm gì, rồi nội dung. */
function khoi(id, ten, de, trong, ben = '') {
    return `<section class="bc-card" id="nl-${id}"><div class="bc-card-head"><div class="bc-card-title">${ten}</div>${ben}</div>
        <p class="nl-de">${de}</p>${trong}</section>`;
}

/** Nút bấm; tat: chưa bấm được vì thiếu điều kiện (khác với tắt tạm trong lúc một lệnh chạy). */
function nut(lenh, chu, { kieu = '', tat = false } = {}) {
    return `<button type="button" class="bc-btn ${kieu}" data-lenh="${lenh}" ${tat ? 'data-tat' : ''}
        ${tat || st.ban ? 'disabled' : ''}>${chu}</button>`;
}

/** Chỗ hiện tiến độ + lời báo của các nút ngay phía trên nó. */
const oTin = (o) => `<div class="nl-tin" id="nl-tin-${o}" data-tin="${o}" tabindex="-1"></div>`;

/** Theo st.ban / st.tin: hiện tiến độ hoặc lời báo ở đúng chỗ của nó, tắt hoặc mở lại mọi nút. */
function veTin() {
    const { ban, tin } = st;
    document.querySelectorAll('#nl-body [data-tin]').forEach((el) => {
        const o = el.dataset.tin;
        if (ban) el.innerHTML = ban.o === o ? `<div class="nl-cho">${escapeHtml(ban.chu)}</div>` : '';
        else el.innerHTML = tin?.o === o ? `<div class="nl-bao nl-bao-${tin.loai}">${escapeHtml(tin.chu)}${tin.them}</div>` : '';
    });
    document.querySelectorAll('#nl-body [data-lenh]').forEach((el) => { el.disabled = !!ban || el.hasAttribute('data-tat'); });
    const doc = document.getElementById('nl-doc');   // vùng cho trình đọc màn hình: luôn còn trong trang nên lời mới được đọc
    const chu = ban ? ban.chu : tin ? tin.chu : '';
    if (doc && doc.textContent !== chu) doc.textContent = chu;
}

const dangMo = () => !!document.getElementById('nl-body');

/** Ghi lời báo vào chỗ `o`. Người dùng đang ở màn khác thì báo nổi ngay, và giữ lời để lần mở màn sau còn thấy. */
function bao(o, loai, chu, them = baoTaiTrang(chu) ? `<br>${nutLoi('tai-trang')}` : '') {
    st.tin = { o, loai, chu, them, cho: !dangMo() };
    if (st.tin.cho) showToast(chu, { ok: 'success', loi: 'error' }[loai] || 'info', 8000);
}

// ─── Gọi máy chủ ─────────────────────────────────────────────────────────────
/** Chưa rõ lệnh đã chạy xong hay chưa: câu báo không mời làm lại, màn đọc lại trạng thái rồi mới nói tiếp. */
const loiMang = (chu) => Object.assign(new Error(chu.replace(/ Thử lại .*$/, '')), { mang: true });
const cauTron = (chu) => (/[.!?…]\s*$/.test(chu) ? chu : `${chu}.`);          // lời của máy chủ có thể không có dấu chấm cuối

/** Gọi qua lib/api.js; đứt mạng (bản cũ của lib/api.js báo bằng TypeError) hay máy chủ báo 5xx → đánh dấu `mang`. */
async function goi(viec) {
    try {
        return await viec();
    } catch (err) {
        if (err instanceof TypeError || err.status === 0) throw loiMang('Mất kết nối tới máy chủ.');
        throw err.status >= 500 ? loiMang(err.message) : err;
    }
}

/** Gửi file đang giữ tới preview / commit: multipart, tiêu đề như call() của lib/api.js. Máy chủ từ chối (4xx) → Error mang lời
 *  của nó. KHÔNG RÕ kết quả → Error có mang = true: đứt mạng, quá giờ, cổng trung gian trả trang lỗi thay cho JSON, hoặc máy chủ báo
 *  5xx (có thể ghi xong rồi mới lỗi). */
async function guiTep(lenh, them = {}) {
    const form = new FormData();
    form.append('file', st.tep.blob, 'so-he-thong-cu');   // tên file trên máy người dùng không gửi đi
    Object.entries(them).forEach(([k, v]) => form.append(k, v));
    const dung = new AbortController();
    const hen = setTimeout(() => dung.abort(), CHO_TOI_DA);
    let res, chu;
    try {
        res = await fetch(`/api/method/bc.api.ls_nap.${lenh}`, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Accept': 'application/json',
                'X-Frappe-CSRF-Token': window.BC_CONTEXT?.csrfToken || window.frappe?.csrf_token || '',
            },
            body: form,
            signal: dung.signal,
        });
        chu = await res.text();
    } catch {
        throw loiMang(dung.signal.aborted ? 'Máy chủ trả lời quá lâu.' : 'Mất kết nối tới máy chủ.');
    } finally {
        clearTimeout(hen);
    }
    let data = null;
    try { data = JSON.parse(chu); } catch { /* không phải JSON */ }
    if (res.ok && data) return data.message;
    if (!data && (res.ok || res.status >= 500)) throw loiMang(`Máy chủ không trả lời trọn vẹn (${res.status}).`);
    if (res.status === 413) throw new Error('Máy chủ không nhận file lớn như vậy (413) — chưa gửi được gì.');
    const loi = loiMayChu(res.status, data);
    throw res.status >= 500 ? loiMang(loi.message) : loi;
}

/** Đọc lại trạng thái sau một thay đổi. Không đọc được thì giữ số cũ trên màn kèm lời nhắc — lệnh vừa xong không vì thế mà lỗi.
 *  Tháng đang chọn mà chưa lưu thì giữ (người dùng chỉ vừa bấm việc khác), trừ khi nó đã là mốc hoặc không còn làm mốc được. */
async function docLai() {
    try {
        st.tt = await goi(() => api.lsNap.status());
        st.cu = '';
        if (st.moc === st.tt.cutover || !thangMoc().includes(st.moc)) st.moc = null;
    } catch (err) {
        st.cu = err.message;
    }
}

/** Mốc, loại hàng, liên kết trong máy chủ vừa đổi (hoặc vừa đọc lại): kết quả kiểm tra file nói về trạng thái trước đó, lời hỏi
 *  trước khi nạp dựng từ nó sẽ sai → bỏ, phải kiểm tra lại. */
function boXem() {
    if (!st.xem) return;
    st.xem = st.do = null;
    st.kiemLai = true;
}

// ─── Chạy một lệnh ───────────────────────────────────────────────────────────
/** Khung đang "Làm mới" (↻): lib/api.js gắn refresh=1 vào MỌI lượt gọi và màn sắp được vẽ lại → chưa nhận lệnh nào. */
function dangLamMoi() {
    if (!document.getElementById('bc-btn-refresh')?.classList.contains('bc-spin')) return false;
    showToast('Đang làm mới màn này — bấm lại sau giây lát', 'info');
    return true;
}

/** Chạy một lệnh: xoá lời báo cũ, tắt mọi nút, hiện tiến độ ở `o`; xong thì vẽ lại các khối `veLai` (rỗng, hoặc `viec` trả
 *  true = cả màn) và trả focus về điều khiển đã bấm. Lỗi máy chủ hiện nguyên văn ở `o`; đứt mạng thì đọc lại trạng thái để màn
 *  hiện đúng cái đang có. */
async function chay(o, chu, el, viec, veLai = []) {
    st.ban = { o, chu, nut: el ? `[data-lenh="${el.dataset.lenh}"]${el.dataset.i ? `[data-i="${el.dataset.i}"]` : ''}` : '' };
    st.tin = null;
    veTin();
    try {
        if (await viec() === true) veLai = [];
    } catch (err) {
        if (err.mang) {
            await docLai();
            boXem();
            veLai = [];
            bao(o, 'loi', `${cauTron(err.message)} ${st.cu ? 'Chưa rõ thay đổi đã được ghi chưa — có mạng lại thì bấm “Đọc lại” ở đầu màn.'
                : 'Đã đọc lại trạng thái từ máy chủ: màn này đang hiện đúng cái đang có.'}`);
        } else bao(o, 'loi', err.message);
    }
    const { nut: chon } = st.ban;
    st.ban = null;
    ve(...veLai);
    if (dangMo() && (!document.activeElement || document.activeElement === document.body)) {
        const nutCu = chon && document.querySelector(`#nl-body ${chon}`);
        (nutCu && !nutCu.disabled ? nutCu : document.getElementById(`nl-tin-${st.tin?.o}`))?.focus({ preventScroll: true });
    }
}

const cuonToi = (id, block = 'nearest') => document.getElementById(id)?.scrollIntoView({ block });

// ─── Khối Trạng thái ─────────────────────────────────────────────────────────
const coSo = () => st.tt.months.length > 0;
/** Các tháng làm mốc được: từ tháng hệ thống cũ bắt đầu bán đều — trước đó chỉ có vài dòng lẻ, không dùng. */
const thangMoc = () => st.tt.months.filter((m) => m >= (st.tt.regular_from || ''));

/** Số cũ chỉ phủ một phần năm tài chính → "từ 01/2023" / "đến 06/2026"; phủ cả năm → "". */
function phanNam(y, dau, cuoi) {
    const muon = y.start.slice(0, 7) < dau, som = y.end.slice(0, 7) > cuoi;
    if (muon && som) return khoang(dau, cuoi);
    return muon ? `từ ${my(dau)}` : som ? `đến ${my(cuoi)}` : '';
}

/** Bán ra, trả về, thực bán, hộp từng năm tài chính (mới nhất trước) + dòng cả kỳ. */
function bangNam(years, tong, dau, cuoi) {
    const cot = (key, label) => ({ key, label, sortable: false, render: (y) => tien(y[key]) });
    return `<div class="nl-bang-nam">${dataTable({
        scrollButtons: false, pageSize: 1000, rows: [...years].reverse(),
        columns: [
            { key: 'fy', label: 'Năm TC', sortable: false, align: 'left',
                render: (y) => `<b>${escapeHtml(y.label)}</b>${phu(phanNam(y, dau, cuoi))}` },
            cot('sales', 'Bán ra'), cot('returns', 'Trả về'), cot('net', 'Thực bán'),
            { key: 'qty', label: 'Hộp', sortable: false, render: (y) => fmtNum(y.qty) },
        ],
        totalRow: { fy: 'Cả kỳ', sales: tien(tong.sales), returns: tien(tong.returns), net: tien(tong.net), qty: fmtNum(tong.qty) },
    })}</div>${ghiChuNam(years)}`;
}

/** Vì sao số từng năm có thể khác bảng cũ — không cần nói khi hai bên cùng tháng đầu năm. */
function ghiChuNam(years) {
    const dau = years.length ? Number(years[0].start.slice(5, 7)) : THANG_DAU_BANG_CU;
    if (dau === THANG_DAU_BANG_CU) return '';
    return `<p class="nl-ghi" data-ghi="nam-tc">Bảng phân tích cũ tính năm TC từ tháng ${THANG_DAU_BANG_CU}; ở đây tính theo BC Settings
        (từ tháng ${dau}) nên số từng năm có thể khác bảng cũ — tổng cả kỳ thì trùng.</p>`;
}

const oSo = (x, thang, dau, cuoi) => kpiGrid([
    { label: 'Dòng số liệu', value: dem(x.rows), sub: 'tháng × khách × mã hàng' },
    { label: 'Khách hàng', value: dem(x.customers), sub: 'tên của hệ thống cũ' },
    { label: 'Mã hàng', value: dem(x.items), sub: 'mã của hệ thống cũ' },
    { label: 'Số tháng', value: dem(thang), sub: nb(khoang(dau, cuoi)) },
], 4);

/** Tháng ≤ mốc mà cả hai hệ thống đều có số: đang cộng hai lần. Hệ thống mới đã bán đều từ tháng đó và liền tới mốc thì lùi mốc là
 *  xong; vài hoá đơn lẻ (lùi ngày) mà lùi mốc thì mất số cũ của tháng đó và những tháng sau nó → không khuyên lùi. */
function trungHtml(ds, dangDung) {
    if (!ds.length) return '';
    const ke = ds.slice(0, 6).map((x) => `${my(x.month)} (hệ thống mới bán ${fmtMoney(x.live_sales)})`).map(nb).join(', ');
    let sua = '';
    if (dangDung) {
        const { cutover, live_first: moi } = st.tt, months = thangMoc(), dau = ds[0].month, lui = congThang(dau, -1);
        const lien = dau >= moi && months.filter((m) => m >= dau && m <= cutover).length === ds.length;
        sua = lien && months.includes(lui) ? `Chuyển mốc về hết ${my(lui)} thì hết trùng.`
            : 'Xem lại hoá đơn của các tháng đó trên hệ thống mới: có thể là hoá đơn lùi ngày.';
    }
    return `<div class="bc-alert nl-canh" data-canh="trung"><b>${fmtNum(ds.length)} tháng ${dangDung ? 'đang' : 'sẽ'} bị cộng hai lần</b>
        vì cả hai hệ thống đều có số: ${ke}${ds.length > 6 ? ` và ${fmtNum(ds.length - 6)} tháng nữa` : ''}. ${sua}</div>`;
}

function khoiTrangThai() {
    const t = st.tt;
    if (!t.ready) {
        return khoi('tt', 'Trạng thái', 'Số của hệ thống cũ đang có trong máy chủ.', `
            <div class="bc-alert nl-canh">${escapeHtml(MIGRATE)}</div>${oTin('tt')}`);
    }
    if (!coSo()) {
        return khoi('tt', 'Trạng thái', `Số của hệ thống cũ đang có trong máy chủ, để màn Lịch sử bán hàng có doanh số các
                năm trước.`, `
            <div class="nl-trong"><b>Chưa nạp số hệ thống cũ</b>
                <span>Màn Lịch sử bán hàng còn trống. Chọn file ở khung Nạp file bên dưới, kiểm tra, rồi nạp một lần.</span></div>
            ${oTin('tt')}`, nhan('Chưa có số', 'muted'));
    }
    const i = t.info, dau = t.months[0], cuoi = t.months[t.months.length - 1], k = t.match.customers, h = t.match.items;
    return khoi('tt', 'Trạng thái', `Số của hệ thống cũ đang có trong máy chủ. Bảng theo năm cộng lại từ cơ sở dữ liệu, để đối chiếu với bảng
            phân tích cũ.`, `
        ${oTin('tt')}
        ${oSo({ rows: i?.rows, customers: k.total, items: h.total }, t.months.length, dau, cuoi)}
        <p class="nl-ghi" id="nl-lan-nap">${i ? `Nạp lúc ${nb(luc(i.at))} · mã file
            <span class="nl-ma">${escapeHtml(i.sha || '—')}</span> (cùng một file thì cùng mã)` : 'Không còn thông tin của lần nạp.'}</p>
        ${trungHtml(t.overlap, true)}
        ${bangNam(t.years, t.totals, dau, cuoi)}`,
    `<span class="nl-dau-phai">
        ${t.cutover ? nhan(`Dùng đến hết ${my(t.cutover)}`, 'success') : nhan('Đã nạp, chưa có mốc', 'warning')}
        ${nut('toi-nap', 'Nạp file mới', { kieu: 'bc-btn-sm' })}</span>`);
}

// ─── Khối Mốc dùng số cũ ─────────────────────────────────────────────────────
const mocChon = () => st.moc ?? (st.tt.cutover || '');

function chuaLuuHtml() {
    const t = st.tt, chon = mocChon();
    return chon && chon !== (t.cutover || '') ? `Đang chọn hết ${my(chon)} — chưa lưu.` : '';
}

/** Phần số cũ không dùng (số lẻ trước tháng bắt đầu bán đều, số sau mốc) và những tháng trống giữa mốc và tháng hệ thống mới bắt
 *  đầu bán đều. */
function khongDungHtml(t) {
    const { early: le, late: du, live_first: moi } = t;
    const trong = t.cutover && moi ? cacThang(congThang(t.cutover, 1), congThang(moi, -1)) : [];
    const cauLe = le && `Trước ${nb(my(t.regular_from))}, số cũ chỉ có vài dòng lẻ ${nb(khoang(le.first, le.last))}: bán ra
        ${tien(le.sales)}, trả về ${tien(le.returns)}, thực bán ${tien(le.net)} — không dùng.`;
    const cauDu = du && `Sau mốc, số cũ còn ${nb(khoang(du.first, du.last))}: bán ra ${tien(du.sales)}, trả về ${tien(du.returns)},
        thực bán ${tien(du.net)} — không dùng.`;
    const cauTrong = trong.length && `<b>Tháng ${nb(gopThang(trong))} đang trống</b>: sau mốc thì không dùng số cũ, còn hệ thống mới
        bán đều từ ${nb(my(moi))}.`;
    return `${le ? `<p class="nl-ghi" data-ghi="so-le">${cauLe}</p>` : ''}
        ${du ? `<p class="nl-ghi" data-ghi="sau-moc">${cauDu}</p>` : ''}
        ${trong.length ? `<p class="nl-ghi" data-ghi="thieu">${cauTrong}</p>` : ''}`;
}

function khoiMoc() {
    const t = st.tt, goiY = t.info?.suggested, chon = mocChon();
    const vi = {
        auto: `Hệ thống tự chọn lúc nạp: tháng cuối còn bán đều trước khi hệ thống mới bán đều. Đồng ý thì bấm Lưu để các lần nạp
            sau giữ mốc này.`,
        admin: 'Lần nạp sau vẫn giữ mốc này, miễn là file mới còn có số của tháng đó.',
    }[t.cutover_by] || '';
    const y = (m) => `<option value="${m}" ${m === chon ? 'selected' : ''}>${my(m)}${m === goiY ? ' — gợi ý' : ''}</option>`;
    return khoi('moc', 'Mốc dùng số cũ', 'Tháng cuối cùng lấy số hệ thống cũ. Từ tháng kế tiếp thì lấy số hệ thống mới.', `
        <p class="nl-ghi" id="nl-moc-dang">${t.cutover
            ? `Đang dùng: <b class="nl-nb">đến hết ${my(t.cutover)}</b> ${nhanMoc(t.cutover_by)} <span>${vi}</span>`
            : '<b>Chưa có mốc</b> nên số cũ chưa được dùng: chọn một tháng rồi bấm Lưu.'}</p>
        <div class="nl-hang">
            <label class="nl-nhan" for="nl-moc-chon">Dùng số cũ đến hết tháng</label>
            <select class="bc-input" id="nl-moc-chon" data-lenh="chon-moc" ${st.ban ? 'disabled' : ''}>
                ${t.cutover ? '' : `<option value="" ${chon ? '' : 'selected'}>— chọn tháng —</option>`}
                ${thangMoc().reverse().map(y).join('')}
            </select>
            ${nut('luu-moc', 'Lưu', { kieu: 'bc-btn-primary' })}
            <span class="nl-chua-luu" id="nl-chua-luu">${chuaLuuHtml()}</span>
        </div>
        ${oTin('moc')}${khongDungHtml(t)}`);
}

/** Lời hỏi trước khi lưu mốc `moi`: màn nào tính lại, tháng nào không còn số, tháng nào cộng hai lần. Đến hết mốc đang dùng thì máy
 *  chủ đã cho biết đích xác tháng nào trùng (overlap); sau đó chỉ chắc được tháng đầu hệ thống mới bán đều, các tháng kế là "có thể". */
function hoiMoc(moi) {
    const { cutover: cu, live_first: moiDau, overlap } = st.tt;
    const thieu = moiDau ? cacThang(congThang(moi, 1), congThang(moiDau, -1)) : [];
    const them = moiDau ? thangMoc().filter((m) => m >= moiDau && m > (cu || '') && m <= moi) : [];
    const trung = [...overlap.map((x) => x.month).filter((m) => m <= moi), ...them.filter((m) => m === moiDau)];
    const ngo = them.filter((m) => m > moiDau);
    return [
        !cu ? `Đặt mốc dùng số cũ: đến hết ${my(moi)}?` : cu === moi ? `Giữ cố định mốc dùng số cũ: đến hết ${my(moi)}?`
            : `Đổi mốc dùng số cũ: từ hết ${my(cu)} sang hết ${my(moi)}?`,
        '',
        cu === moi ? '• Số trên các màn không đổi.' : !cu
            ? `• Màn Lịch sử bán hàng và ${BAO_CAO}: dùng số cũ đến hết ${my(moi)}, với mọi người xem; từ ${my(congThang(moi, 1))} lấy số hệ thống mới.`
            : `• ${manDung()} tính lại: đến hết ${my(moi)} lấy số hệ thống cũ, từ ${my(congThang(moi, 1))} lấy số hệ thống mới.`,
        thieu.length ? `• TRỐNG tháng ${gopThang(thieu)}: không dùng số cũ, mà hệ thống mới bán đều từ ${my(moiDau)}.` : null,
        moiDau ? null : `• Sau ${my(moi)} chưa có số nào: hệ thống mới chưa có hoá đơn bán.`,
        trung.length ? `• CỘNG HAI LẦN tháng ${gopThang(trung)}: cả hai hệ thống đều có số.` : null,
        ngo.length ? `• Có thể CỘNG HAI LẦN cả tháng ${gopThang(ngo)}: hệ thống mới bán đều từ ${my(moiDau)}.` : null,
        `• Mốc thành “quản trị chọn”: lần nạp sau vẫn giữ, nếu file mới có số tháng ${my(moi)}.`,
        '',
        'Số đã nạp không bị sửa; đổi lại mốc lúc nào cũng được.',
    ].filter((x) => x !== null).join('\n');
}

async function luuMoc(el) {
    const t = st.tt, moi = mocChon();
    if (!moi) { bao('moc', 'loi', 'Chưa chọn tháng nào.'); veTin(); return; }
    if (moi === t.cutover && t.cutover_by === 'admin') {
        bao('moc', 'tin', `Mốc đang dùng đã là hết ${my(moi)}, do quản trị chọn — không có gì để lưu.`);
        veTin();
        return;
    }
    if (!window.confirm(hoiMoc(moi))) {
        bao('moc', 'tin', t.cutover ? `Chưa lưu gì — mốc vẫn là hết ${my(t.cutover)}.` : 'Chưa lưu gì — vẫn chưa có mốc.');
        veTin();
        return;
    }
    await chay('moc', 'Đang lưu mốc…', el, async () => {
        const r = await goi(() => api.lsNap.setCutover(moi));
        await docLai();
        boXem();
        bao('moc', 'ok', r.changed ? `Đã lưu: dùng số cũ đến hết ${my(r.cutover)}. ${manDung()} đã tính theo mốc này.`
            : `Đã giữ cố định mốc hết ${my(r.cutover)} cho các lần nạp sau.`);
    });
}

// ─── Khối Dùng trong báo cáo ─────────────────────────────────────────────────
const BAO_CAO = 'Tổng quan, Theo ngày, Theo tháng, Hàng Tết, Sản phẩm, Thời gian thực';

/** Những màn đang lấy số cũ. */
const manDung = () => (st.tt.in_reports ? 'Màn Lịch sử bán hàng và các báo cáo dùng số cũ' : 'Màn Lịch sử bán hàng');

function khoiDung() {
    const { in_reports: bat, available: duoc } = st.tt;
    return khoi('dung', 'Dùng trong báo cáo', `Lấy số cũ làm kỳ so sánh — cùng kỳ, năm trước, mùa Tết trước — ở các màn ${BAO_CAO}.`, `
        <p class="nl-ghi" id="nl-dung-dang">${bat ? `<b>Đang bật</b>: mọi người xem các màn đó đều thấy số cũ. Kỳ nào dừng giữa tháng thì là số ước tính,
            có dấu ≈, vì hệ thống cũ chỉ có số theo tháng.`
            : `<b>Đang tắt</b>: các màn đó chỉ có số trên ERPNext.${duoc ? '' : ' Chọn mốc dùng số cũ ở trên thì các màn đó dùng số cũ luôn.'}`}</p>
        <div class="nl-hang">${bat ? nut('dung', 'Tắt') : nut('dung', 'Bật số cũ trong báo cáo', { kieu: 'bc-btn-primary', tat: !duoc })}</div>
        ${oTin('dung')}`, bat ? nhan('Đang bật', 'success') : nhan('Đang tắt', 'muted'));
}

const hoiDung = (bat) => (bat ? [
    'Bật số hệ thống cũ trong các báo cáo?',
    '',
    `• Cùng kỳ, năm trước, mùa Tết trước ở ${BAO_CAO} sẽ tính cả số cũ đến hết ${my(st.tt.cutover)}, với mọi người xem.`,
    '• Kỳ dừng giữa tháng là số ước tính (dấu ≈); tăng trưởng khi đó chỉ tính trên các tháng đã trọn.',
    '',
    'Số đã nạp không bị sửa; tắt lại lúc nào cũng được.',
] : [
    'Tắt số hệ thống cũ trong các báo cáo?',
    '',
    `• ${BAO_CAO} trở lại chỉ dùng số trên ERPNext: cùng kỳ năm trước sẽ thiếu hoặc trống.`,
    '• Màn Lịch sử bán hàng không đổi.',
]).join('\n');

async function doiDung(el) {
    const bat = !st.tt.in_reports;
    if (!window.confirm(hoiDung(bat))) { bao('dung', 'tin', `Chưa đổi gì — vẫn đang ${bat ? 'tắt' : 'bật'}.`); veTin(); return; }
    await chay('dung', bat ? 'Đang bật…' : 'Đang tắt…', el, async () => {
        const r = await goi(() => api.lsNap.setInReports(bat));
        await docLai();
        bao('dung', 'ok', r.in_reports ? `Đã bật: ${BAO_CAO} đã có số cũ làm kỳ so sánh.` : 'Đã tắt: các báo cáo chỉ còn dùng số trên ERPNext.');
    });
}

// ─── Khối Khớp khách hàng, mã hàng ───────────────────────────────────────────
/** Một bên (khách | mã hàng): đã khớp bao nhiêu, chiếm bao nhiêu phần, và danh sách lớn nhất còn chưa khớp. */
function benKhop({ id, ten, mot, m, theo, ds, cot, form, bo }) {
    const chua = m.total - m.linked, moDong = (r) => form + encodeURIComponent(r.name);
    const dau = ds.length >= 30 && ds.length < chua ? `${ten} chưa khớp — ${fmtNum(ds.length)} ${mot} lớn nhất trong ${fmtNum(chua)}`
        : `${ten} chưa khớp (${fmtNum(ds.length)})`;
    const tenDong = (r) => `<a href="${escapeHtml(moDong(r))}" target="_blank" rel="noopener">${cot.ten(r)}</a>${
        cot.phu ? phu(cot.phu(r)) : ''}`;
    return `<div class="nl-ben" id="nl-khop-${id}">
        <div class="nl-ben-dau"><b>${ten}: đã khớp ${nb(`${fmtNum(m.linked)} / ${fmtNum(m.total)}`)}</b>
            <span>${fmtNum(m.manual)} sửa tay</span></div>
        <div class="bc-progress" aria-hidden="true"><span style="width:${Math.min(100, Math.max(0, m.share || 0))}%"></span></div>
        <p class="nl-ghi">${m.share === null ? 'Chưa đủ số để tính tỷ trọng.'
            : `Phần đã khớp chiếm <b>${fmtPct(m.share)}</b> ${theo}.`}</p>
        ${ds.length ? `<div class="nl-ten-bang">${dau}</div>${dataTable({
            scrollButtons: false, rows: ds, nho: [`khop-${id}`],
            columns: [{ key: 'ten', label: ten, align: 'left', sortable: false, render: tenDong },
                { key: 'so', label: cot.nhan, sortable: false, render: cot.so }],
            onRowClick: (r) => window.open(moDong(r), '_blank', 'noopener'),
        })}` : `<p class="nl-ghi"><b>Không còn ${mot} nào cần khớp.</b></p>`}
        ${chua > ds.length && ds.length < 30
            ? `<p class="nl-ghi">${fmtNum(chua - ds.length)} ${mot} khác không liệt kê: ${bo}.</p>` : ''}
    </div>`;
}

function khoiKhop() {
    const m = st.tt.match, tay = m.customers.manual + m.items.manual;
    const cuaSo = `24 tháng ${st.tt.cutover ? `đến hết ${my(st.tt.cutover)}` : 'cuối của số cũ'}`;
    return khoi('khop', 'Khớp khách hàng, mã hàng', `Nối khách và mã hàng của hệ thống cũ với bản ghi đang dùng, để số cũ và số mới
            của cùng một khách (mã hàng) nằm chung một dòng. Chưa khớp thì số vẫn được tính, nhưng đứng thành dòng riêng.`, `
        <div class="bc-grid bc-grid-even nl-hai">
            ${benKhop({ id: 'khach', ten: 'Khách', mot: 'khách', m: m.customers, theo: `thực bán của ${cuaSo}`,
                ds: m.unlinked_customers, form: FORM_KHACH, bo: 'đã xem trên form và để trống (không có khách tương ứng)',
                cot: { ten: (r) => escapeHtml(r.customer || r.name), nhan: 'Thực bán', so: (r) => tien(r.net) } })}
            ${benKhop({ id: 'hang', ten: 'Mã hàng', mot: 'mã hàng', m: m.items, theo: `số hộp của ${cuaSo}`,
                ds: m.unlinked_items, form: FORM_HANG, bo: 'mã giả trong ngoặc như “(không rõ)”, hoặc đã xem trên form và để trống',
                cot: { ten: (r) => escapeHtml(r.item_code || r.name), phu: (r) => r.item_name,
                    nhan: 'Hộp', so: (r) => fmtNum(r.qty) } })}
        </div>
        <p class="nl-ghi" data-ghi="sua-tay">Bấm một dòng để mở form của nó ở tab mới. Sửa liên kết trên form rồi bấm Lưu; “Khớp lại”
            không đụng tới dòng đã sửa tay (${fmtNum(tay)} dòng). Sửa xong, bấm ↻ ở đầu trang để đọc lại số ở đây.</p>
        <div class="nl-hang">${nut('khop-lai', 'Khớp lại')}
            <span class="nl-canh-nut">Tìm theo tên khách, mã và tên hàng — bấm sau khi tạo thêm khách, mã hàng trên hệ thống mới.
                Liên kết đang có được giữ, kể cả khi khách, mã hàng đã đổi tên.</span></div>
        ${oTin('khop')}`);
}

function ketQuaKhop(r) {
    const k = r.customers, h = r.items, treo = k.dangling + h.dangling, tay = k.manual + h.manual;
    return [
        `Đã khớp lại: ${fmtNum(k.linked)} / ${fmtNum(k.total)} khách, ${fmtNum(h.linked)} / ${fmtNum(h.total)} mã hàng.`,
        k.changed + h.changed ? `Vừa thay đổi ${khachHang(k.changed, h.changed)}.` : 'Không có gì thay đổi.',
        treo ? `${fmtNum(treo)} liên kết tới bản ghi đã bị xoá được khớp lại từ đầu.` : '',
        tay ? `Giữ nguyên ${fmtNum(tay)} dòng sửa tay.` : '',
    ].filter(Boolean).join(' ');
}

const khopLai = (el) => chay('khop', 'Đang khớp lại…', el, async () => {
    const r = await goi(() => api.lsNap.rematch());
    await docLai();
    boXem();
    bao('khop', 'ok', ketQuaKhop(r));
});

// ─── Khối Nhóm cũ → kênh, loại hàng ──────────────────────────────────────────
/** Ô chọn loại hàng của nhóm thứ i; lựa chọn đầu ('') là trở về mặc định. */
function chonLoai(k, i) {
    const dang = k.overridden ? k.kind : '', nhanO = `Loại hàng của nhóm ${tenNhom(k.old_group)}`;
    const y = ([v, chu]) => `<option value="${v}" ${v === dang ? 'selected' : ''}>${escapeHtml(chu)}</option>`;
    return `<select class="bc-input" data-lenh="loai" data-i="${i}" aria-label="${escapeHtml(nhanO)}" ${st.ban ? 'disabled' : ''}>
        ${[['', `Mặc định (${LOAI[k.default_kind] || k.default_kind})`], ...Object.entries(LOAI)].map(y).join('')}</select>`;
}

function khoiNhom() {
    const { groups, kinds, cutover } = st.tt;
    const ten = (g, duoi) => `<b>${escapeHtml(tenNhom(g))}</b>${phu(duoi)}`;
    return khoi('nhom', 'Nhóm cũ → kênh, loại hàng', `Khách và mã hàng chưa khớp được xếp kênh, loại hàng theo nhóm của hệ thống cũ.
            Đã khớp thì theo nhóm đang dùng trên hệ thống mới. Cột % tính trên toàn bộ số cũ${cutover ? ` đến hết ${my(cutover)}` : ''}.`, `
        <div class="bc-grid bc-grid-even nl-hai">
            <div class="nl-ben" id="nl-nhom-khach"><div class="nl-ten-bang">Nhóm khách cũ → kênh</div>${dataTable({
                scrollButtons: false, pageSize: 1000, rows: groups, emptyMessage: 'Không có nhóm khách nào',
                columns: [{ key: 'old_group', label: 'Nhóm khách cũ', align: 'left', sortable: false,
                    render: (g) => ten(g.old_group, `${fmtNum(g.customers)} khách`) },
                { key: 'share', label: '% thực bán', sortable: false, render: (g) => fmtPct(g.share) },
                { key: 'channel', label: 'Kênh', sortable: false, render: (g) => nhan(g.channel_label, 'muted') }] })}
                <p class="nl-ghi">Chỉ xem: kênh suy từ tên nhóm, như các báo cáo khác.</p></div>
            <div class="nl-ben" id="nl-nhom-hang"><div class="nl-ten-bang">Nhóm hàng cũ → loại hàng</div>${dataTable({
                scrollButtons: false, pageSize: 1000, rows: kinds.map((k, i) => ({ ...k, i })),
                emptyMessage: 'Không có nhóm hàng nào',
                columns: [{ key: 'old_group', label: 'Nhóm hàng cũ', align: 'left', sortable: false,
                    render: (k) => ten(k.old_group, `${fmtNum(k.items)} mã, ${fmtNum(k.unlinked)} chưa khớp`) },
                { key: 'share', label: '% bán ra', sortable: false, render: (k) => fmtPct(k.share) },
                { key: 'kind', label: 'Loại hàng', sortable: false, render: (k) => chonLoai(k, k.i) }] })}
                ${oTin('nhom')}
                <p class="nl-ghi">Đổi là lưu ngay, chỉ áp cho mã hàng chưa khớp của nhóm đó.</p></div>
        </div>`);
}

async function doiLoai(el) {
    const k = st.tt.kinds[Number(el.dataset.i)], loai = el.value;
    await chay('nhom', 'Đang lưu loại hàng…', el, async () => {
        const r = await goi(() => api.lsNap.setKind(k.old_group, loai));
        Object.assign(k, { kind: r.kind, overridden: r.overridden });   // đọc lại không được thì ô chọn vẫn đúng cái vừa lưu
        await docLai();
        boXem();
        const ten = `${LOAI[r.kind] || r.kind}${r.overridden ? '' : ' (mặc định)'}`;
        bao('nhom', 'ok', `Đã lưu: nhóm “${tenNhom(k.old_group)}” là ${ten}.`);
    }, ['nhom', 'nap']);
}

// ─── Khối Nạp file ───────────────────────────────────────────────────────────
/** Đọc file người dùng chọn vào bộ nhớ + kiểm sơ, CHƯA gửi gì lên máy chủ → {ten, co, blob} | {loi}. */
async function docTep(file) {
    const ten = `“${file.name}”`;
    if (file.size > TOI_DA_MB * 1024 * 1024) {
        return { loi: `File ${ten} nặng ${dungLuong(file.size)}, quá ${TOI_DA_MB} MB — không phải file của bảng phân tích cũ.` };
    }
    if (!file.size) return { loi: `File ${ten} trống, không có nội dung.` };
    let byte;
    try {
        byte = await new Response(file).arrayBuffer();
    } catch {
        return { loi: `Không đọc được file ${ten} trên máy này — chọn lại file.` };
    }
    const chu = new TextDecoder().decode(byte);
    if (!/\bconst\s+RAW\s*=/.test(chu) && !/^[\ufeff\s]*\{/.test(chu)) {
        return { loi: `Không thấy khối dữ liệu RAW trong file ${ten} — chọn đúng file .html của bảng phân tích cũ, `
            + 'hoặc file .json xuất từ nó.' };
    }
    return { ten: file.name, co: file.size, blob: new Blob([byte]) };
}

const chonTep = (el) => {
    const file = el.files?.[0];
    if (!file) return undefined;   // người dùng bấm Huỷ trong hộp chọn file
    return chay('nap', 'Đang đọc file…', el, async () => {
        const kq = await docTep(file);
        st.tep = kq.loi ? null : kq;
        st.xem = st.do = null;
        st.kiemLai = false;
        if (kq.loi) bao('nap', 'loi', `${kq.loi} Chưa gửi gì lên máy chủ.`);
    }, ['nap']);
};

const dongKv = (ten, chu) => (chu ? `<div><dt>${ten}</dt><dd>${chu}</dd></div>` : '');

/** Liên kết sửa tay còn giữ / mất đi khi nạp file, thành chữ ("" = không có dòng nào). */
const lienKetTay = ({ customers: k, items: h }) => ({ giu: khachHang(k.kept, h.kept), mat: khachHang(k.lost, h.lost) });

/** Kết quả kiểm tra: trong file có gì, và nạp vào thì cái gì bị thay, còn giữ, mất đi. */
function xemHtml(x) {
    const { loaded: co, cutover: m, early: le, late: du, manual: t } = x, tay = lienKetTay(t);
    const thay = !co ? 'Không thay gì — hệ thống chưa có số cũ nào.'
        : `Toàn bộ số cũ đang có: ${soDong(co)}, ${nb(khoang(co.first, co.last))}${co.at ? ` (nạp lúc ${nb(luc(co.at))})` : ''}.
            ${x.same_file ? '<b>File này chính là file đang dùng</b> (cùng mã file): nạp lại thì số vẫn như cũ.' : ''}`;
    const moc = `${m.value ? `<b class="nl-nb">đến hết ${my(m.value)}</b> ${nhanMoc(m.by)}` : '<b class="nl-mat">chưa có</b>'}
        ${escapeHtml(m.note)}`;
    const khongDung = (y) => `${nb(khoang(y.first, y.last))}: bán ra ${tien(y.sales)}, trả về ${tien(y.returns)} — không dùng.`;
    const truoc = le ? dongKv(`Trước ${my(x.regular_from)}`, `chỉ có vài dòng lẻ, ${khongDung(le)}`) : '';
    const lienKet = [tay.giu && `Giữ ${tay.mat ? '' : 'hết: '}${tay.giu}`,
        tay.mat && `<b class="nl-mat">${tay.giu ? 'mất' : 'Mất hết:'} ${tay.mat}</b>
            (tên / mã cũ không còn trong file này, hoặc bản ghi được nối đã bị xoá)`].filter(Boolean).join(' · ');
    const { kept: giu, lost: bo } = t.kinds;
    const nutNap = st.do && !st.ban ? '' : 'bc-btn-primary';   // chưa rõ lượt trước đã vào chưa: nút chính là "Hỏi lại máy chủ"
    const loai = [giu.length ? `Giữ ${escapeHtml(keNhom(giu))}` : '',
        bo.length ? `<b class="nl-mat">bỏ ${escapeHtml(keNhom(bo))}</b> (file này không còn nhóm đó)` : ''].filter(Boolean).join(' · ');
    return `<div class="nl-xem" id="nl-xem">
        <div class="nl-ten-bang">Trong file</div>
        ${oSo(x.file, x.file.months, x.file.first, x.file.last)}
        ${bangNam(x.years, x.totals, x.file.first, x.file.last)}
        <div class="nl-ten-bang">Nếu nạp vào hệ thống</div>
        <dl class="nl-kv" id="nl-neu-nap">
            ${dongKv('Thay thế', thay)}${dongKv('Mốc dùng số cũ', moc)}
            ${truoc}${du ? dongKv('Sau mốc', khongDung(du)) : ''}
            ${dongKv('Liên kết sửa tay', lienKet || 'Chưa có dòng nào sửa tay.')}${dongKv('Loại hàng đổi tay', loai)}
        </dl>
        ${trungHtml(x.overlap, false)}
        <div class="nl-hang">${nut('nap', 'Nạp vào hệ thống', { kieu: nutNap })}${nut('bo-tep', 'Bỏ file này')}</div>
        ${oTin('ghi')}
    </div>`;
}

function khoiNap() {
    const { tep, xem } = st;
    return khoi('nap', 'Nạp file', `Đưa số của hệ thống cũ vào từ file .html của bảng phân tích cũ (hoặc file .json xuất từ nó).
            ${coSo() ? 'Mỗi lần nạp thay TOÀN BỘ số cũ đang có. ' : ''}Kiểm tra trước, xem kết quả, rồi mới nạp.`, `
        <div class="nl-hang">
            <input type="file" id="nl-tep" class="nl-an" accept=".html,.json" data-lenh="chon-tep" ${st.ban ? 'disabled' : ''}>
            <label for="nl-tep" class="bc-btn">${tep ? 'Chọn file khác…' : 'Chọn file…'}</label>
            ${nut('kiem-tra', xem ? 'Kiểm tra lại' : 'Kiểm tra file', { kieu: tep && !xem ? 'bc-btn-primary' : '', tat: !tep })}
            <span class="nl-ten-tep" id="nl-ten-tep">${tep ? `<b>${escapeHtml(tep.ten)}</b> ${nb(dungLuong(tep.co))}`
                : `Chưa chọn file (.html hoặc .json, tối đa ${TOI_DA_MB} MB)`}</span>
        </div>
        ${st.kiemLai ? `<p class="nl-ghi" data-ghi="kiem-lai">Kết quả kiểm tra trước đã bỏ vì trạng thái vừa đổi hoặc vừa đọc lại — bấm “Kiểm tra
            file” lại trước khi nạp.</p>` : ''}
        ${oTin('nap')}
        ${xem ? xemHtml(xem) : ''}`);
}

async function kiemTra(el) {
    await chay('nap', 'Đang gửi và kiểm tra file, chưa ghi gì vào hệ thống…', el, async () => {
        st.xem = st.do = null;
        st.kiemLai = false;
        try {
            st.xem = await guiTep('preview');
        } catch (err) {
            throw err.mang ? new Error(`${cauTron(err.message)} Chưa có gì thay đổi — bấm “Kiểm tra file” để thử lại.`) : err;
        }
        // Số cũ, mốc hay liên kết đã đổi từ lúc vẽ màn (người khác, tab khác): các khối phía trên phải nói cùng một trạng thái
        const daDoi = st.xem.state !== st.tt.state;
        if (daDoi) await docLai();
        bao('nap', 'ok', 'File đọc được. Chưa nạp gì — xem kết quả bên dưới rồi bấm “Nạp vào hệ thống”.');
        return daDoi;
    }, ['nap']);
    if (st.xem) cuonToi('nl-tin-nap', 'start');
}

/** Lời hỏi trước khi nạp: cái gì bị thay, bằng cái gì, mốc nào áp dụng và vì sao, sửa tay nào giữ / mất. */
function hoiNap(x) {
    const { file: f, loaded: co, cutover: m, early: le, manual: t } = x, tay = lienKetTay(t);
    const moc = m.value ? `đến hết ${my(m.value)}${AI_DAT[m.by] ? ` (${AI_DAT[m.by]})` : ''}` : 'chưa có';
    const mocCu = co?.cutover && co.cutover !== m.value ? `, đang là hết ${my(co.cutover)}` : '';
    const lienKet = tay.giu && tay.mat ? `giữ ${tay.giu}; MẤT ${tay.mat}`
        : tay.giu ? `giữ hết (${tay.giu})` : tay.mat ? `MẤT HẾT (${tay.mat})` : 'chưa có dòng nào';
    return [
        'Nạp file này vào hệ thống?',
        '',
        `Trong file: ${soDong(f)}, ${khoang(f.first, f.last)}.`,
        co ? `THAY TOÀN BỘ số cũ đang có: ${soDong(co)}, ${khoang(co.first, co.last)}.`
            : 'Hệ thống chưa có số cũ nào nên không thay gì.',
        '',
        `• Mốc dùng số cũ: ${moc}${mocCu}. ${m.note}`,
        le ? `• Trước ${my(x.regular_from)} chỉ có vài dòng lẻ (${khoang(le.first, le.last)}, bán ra ${
            fmtMoney(le.sales)}): không dùng.` : null,
        `• Liên kết sửa tay: ${lienKet}.`,
        t.kinds.kept.length ? `• Loại hàng đổi tay được giữ: ${keNhom(t.kinds.kept)}.` : null,
        t.kinds.lost.length ? `• Loại hàng đổi tay BỊ BỎ: ${keNhom(t.kinds.lost)} (file này không còn nhóm đó).` : null,
        x.overlap.length ? `• CỘNG HAI LẦN tháng ${gopThang(x.overlap.map((o) => o.month))}: cả hai hệ thống đều có số.` : null,
        st.tt.in_reports ? (m.value ? '• Các báo cáo đang dùng số cũ sẽ đổi theo file này ngay.'
            : `• ${BAO_CAO}: THÔI dùng số cũ, với mọi người xem, cho tới khi chọn mốc.`)
            : m.value && !co?.cutover ? `• ${BAO_CAO}: có số cũ làm kỳ so sánh ngay khi nạp xong, với mọi người xem.` : null,
        '',
        'Khách hàng, mã hàng, hoá đơn của hệ thống mới không bị đụng tới.',
    ].filter((y) => y !== null).join('\n');
}

const LINK_LICH_SU = ' <a href="#/lich-su">Xem màn Lịch sử bán hàng</a>.';

/** Nạp xong (biết ngay, hoặc hỏi lại mới biết): bỏ file khỏi bộ nhớ, báo số vừa vào. r: phản hồi commit(), hoặc ghép từ
 *  get_status(). Các báo cáo chưa dùng số cũ = quản trị đã tắt từ trước (lần nạp đầu tự bật). */
function daNapXong(r, dau) {
    st.tep = st.xem = st.do = st.moc = null;
    const chuaDung = r.cutover && !r.in_reports;
    bao('nap', 'ok', [
        `${dau} ${soDong(r)}, ${khoang(r.first, r.last)}.`,
        r.cutover ? `Dùng số cũ đến hết ${my(r.cutover)} (${AI_DAT[r.cutover_by] || 'chưa rõ ai đặt'}).`
            : 'Chưa có mốc: chọn ở khung Mốc dùng số cũ thì số cũ mới được dùng.',
        `Đã khớp ${fmtNum(r.linked.customers)} khách, ${fmtNum(r.linked.items)} mã hàng.`,
        chuaDung ? 'Các báo cáo khác vẫn đang tắt số cũ.' : r.cutover ? `${BAO_CAO} đã có số cũ làm kỳ so sánh.` : '',
        st.cu ? 'Chưa đọc lại được trạng thái: các số khác trên màn có thể là số trước khi nạp.' : '',
    ].filter(Boolean).join(' '), `${r.cutover ? LINK_LICH_SU : ''}${chuaDung
        ? ` ${nut('toi-dung', 'Tới khung Dùng trong báo cáo', { kieu: 'bc-btn-sm' })}` : ''}`);
}

/** Lượt nạp chưa rõ kết quả (st.do) đối chiếu với trạng thái vừa đọc → đã ghi xong thì báo và trả true. Đã ghi = mã file trong máy
 *  chủ là mã của file vừa gửi, và (khi nạp lại đúng file đang dùng) lần nạp ghi trong máy chủ không còn là lần cũ. */
function daGhi() {
    const { xem, truoc } = st.do, ma = xem.sha256.slice(0, 16), { info, cutover, cutover_by, match } = st.tt;
    if (info?.sha !== ma || (truoc?.sha === ma && truoc.at === info.at)) return false;
    daNapXong({ ...info, cutover, cutover_by, in_reports: st.tt.in_reports,
        linked: { customers: match.customers.linked, items: match.items.linked } },
        'Đã nạp xong (lượt nạp bị ngắt giữa chừng, vừa hỏi lại máy chủ):');
    return true;
}

/** Đã đọc được trạng thái: file này chưa vào và máy chủ không còn lượt ghi nào đang chạy → lượt nạp đó coi như không có. */
function chuaGhi() {
    const { xem, vi } = st.do, daDoi = st.tt.state !== xem.state;   // ai đó đã đổi số cũ, mốc … từ lần kiểm tra
    st.do = null;
    if (daDoi) boXem();
    const conLai = daDoi ? 'số cũ, mốc hoặc liên kết thì vừa bị lượt khác đổi' : coSo() ? 'số cũ còn nguyên'
        : 'hệ thống vẫn chưa có số cũ nào';
    bao('ghi', 'loi', `Máy chủ không nạp file này, cũng không còn lượt nạp nào đang chạy — ${conLai}. ${vi} ${
        daDoi ? 'Bấm “Kiểm tra file” lại rồi hãy nạp.' : 'Bấm “Nạp vào hệ thống” để thử lại.'}`);
}

/** Chưa kết luận được về lượt nạp đang dở: giữ st.do, đưa nút hỏi lại. */
const chuaRo = (chu) => bao('ghi', 'loi', chu, ` ${nut('hoi-lai', 'Hỏi lại máy chủ', { kieu: 'bc-btn-primary bc-btn-sm' })}`);
const conGhi = () => chuaRo('Chưa có kết quả: máy chủ vẫn đang chạy một lượt nạp / chỉnh số hệ thống cũ, có thể chính là '
    + 'lượt vừa gửi. Đợi ít phút rồi hỏi lại trước khi nạp lần nữa.');

/** Lượt nạp đứt giữa chừng: hỏi lại get_status() vài lần; lần đọc được gần nhất nói máy chủ còn đang ghi thì hỏi tiếp, lâu hơn.
 *  Thôi hỏi rồi mới kết luận. Mất mạng lúc đang hỏi lâu, hay lúc người dùng tự bấm hỏi lại (tay) → trả lời ngay. */
async function hoiLai(tay = false) {
    let conBan = false;   // lần đọc được gần nhất (trong loạt hỏi này): máy chủ còn đang ghi
    for (let lan = 0; lan < NHIP_HOI.length + LAN_BAN; lan++) {
        if (lan >= NHIP_HOI.length && !conBan) break;
        if (lan === NHIP_HOI.length) {
            st.ban.chu = 'Máy chủ vẫn đang ghi… Hỏi lại mỗi 10 giây, tối đa khoảng 5 phút — cứ để trang này mở.';
            veTin();
        }
        const nghi = NHIP_HOI[lan] ?? NHIP_BAN;
        if (nghi) await new Promise((r) => { setTimeout(r, nghi * 1000); });
        await docLai();
        if (st.cu && (tay || lan >= NHIP_HOI.length)) break;
        if (st.cu) continue;
        if (daGhi()) return;
        conBan = !!st.tt.busy;
    }
    if (st.cu) {
        chuaRo(`Chưa rõ đã nạp hay chưa. ${st.do.vi} Cũng chưa hỏi lại được máy chủ: có mạng lại thì hỏi lại trước khi nạp lần `
            + 'nữa.');
    } else if (conBan) conGhi(); else chuaGhi();
}

async function nap(el) {
    const x = st.xem;
    if (!window.confirm(hoiNap(x))) { bao('ghi', 'tin', 'Chưa nạp gì — bạn đã bấm Huỷ.'); veTin(); return; }
    await chay('ghi', 'Đang nạp vào hệ thống — đừng đóng trang cho tới khi có kết quả…', el, async () => {
        const doTruoc = st.do;   // lượt nạp chính file này trước đó, còn chưa rõ kết quả
        st.do = { xem: x, truoc: st.tt.info, vi: '' };
        let r;
        try {
            r = await guiTep('commit', { sha256: x.sha256, ...(x.state ? { state: x.state } : {}) });
        } catch (err) {
            if (!err.mang) {   // máy chủ đã trả lời: từ chối, không ghi gì — có thể vì trạng thái đã đổi từ lần kiểm tra
                await docLai();
                if (doTruoc && !st.cu && daGhi()) return;   // lượt trước đó vừa vào xong
                st.do = doTruoc && (st.cu || st.tt.busy) ? doTruoc : null;   // hay vẫn chưa rõ: giữ lại, lần đọc sau trả lời
                if (st.do && !st.cu) { conGhi(); return; }
                if (!st.cu && st.tt.state !== x.state) boXem();
                throw err;
            }
            st.do.vi = cauTron(err.message);
            st.ban.chu = `${st.do.vi} Đang hỏi lại máy chủ xem đã nạp xong chưa, có thể mất nửa phút…`;
            veTin();
            await hoiLai();
            return;
        }
        await docLai();
        daNapXong(r, 'Đã nạp xong:');
    });
    cuonToi(`nl-tin-${st.tin?.o}`, 'center');
}

// ─── Khối Xoá dữ liệu lịch sử ────────────────────────────────────────────────
const khoiXoa = () => khoi('xoa', 'Xoá dữ liệu lịch sử', `Bỏ toàn bộ số hệ thống cũ, dùng khi nạp nhầm file. Khách hàng, mã hàng,
        hoá đơn của hệ thống mới không bị đụng tới.`, `
        <div class="nl-hang">${nut('xoa', 'Xoá dữ liệu lịch sử', { kieu: 'nl-nguy' })}</div>${oTin('xoa')}`);

function hoiXoa() {
    const t = st.tt, k = t.match.customers, h = t.match.items, tay = k.manual + h.manual;
    const loai = t.kinds.filter((x) => x.overridden).length;
    const thang = khoang(t.months[0], t.months[t.months.length - 1]);
    return [
        'Xoá toàn bộ số hệ thống cũ?',
        '',
        'Sẽ mất, không khôi phục được:',
        `• ${soDong({ rows: t.info?.rows, customers: k.total, items: h.total })}, ${thang}`,
        tay ? `• ${fmtNum(tay)} liên kết sửa tay` : null,
        t.cutover ? `• Mốc dùng số cũ: đến hết ${my(t.cutover)}` : null,
        loai ? `• ${fmtNum(loai)} nhóm hàng đã đổi loại` : null,
        t.cutover && !t.in_reports ? '• Lựa chọn tắt số cũ trong các báo cáo: nạp lại thì các báo cáo dùng số cũ luôn' : null,
        '',
        'Màn Lịch sử bán hàng sẽ trống cho tới khi nạp lại file.',
        t.in_reports ? `${BAO_CAO} thôi dùng số cũ: cùng kỳ năm trước sẽ thiếu hoặc trống.` : null,
        'Khách hàng, mã hàng, hoá đơn của hệ thống mới không bị đụng tới.',
    ].filter((x) => x !== null).join('\n');
}

async function xoa(el) {
    if (!window.confirm(hoiXoa())) { bao('xoa', 'tin', 'Chưa xoá gì — bạn đã bấm Huỷ.'); veTin(); return; }
    await chay('xoa', 'Đang xoá…', el, async () => {
        const r = await goi(() => api.lsNap.clear());
        st.moc = null;
        await docLai();
        boXem();
        bao('xoa', 'ok', `Đã xoá ${soDong(r)} của hệ thống cũ. Màn Lịch sử bán hàng trống cho tới khi nạp lại file.`);
    });
    cuonToi(`nl-tin-${st.tin?.o}`, 'center');
}

// ─── Vẽ ──────────────────────────────────────────────────────────────────────
const KHOI = { tt: khoiTrangThai, moc: khoiMoc, dung: khoiDung, khop: khoiKhop, nhom: khoiNhom, nap: khoiNap, xoa: khoiXoa };

function thuTu() {
    if (!st.tt.ready) return ['tt'];
    return coSo() ? ['tt', 'moc', 'dung', 'khop', 'nhom', 'nap', 'xoa'] : ['tt', 'nap'];
}

/** Lời nhắc đầu màn: thao tác vừa rồi đã xong nhưng chưa đọc lại được trạng thái. */
const cuHtml = () => `<div class="bc-alert nl-canh" id="nl-cu">Chưa đọc lại được trạng thái sau thao tác vừa rồi
    (${escapeHtml(st.cu)}) Số bên dưới có thể là số trước thao tác đó. ${baoTaiTrang(st.cu) ? nutLoi('tai-trang') : ''}
    ${nut('doc-lai', 'Đọc lại', { kieu: 'bc-btn-sm' })}${oTin('cu')}</div>`;

/** Vẽ lại các khối nêu tên; không nêu = cả màn (cũng vậy khi lời nhắc đầu màn phải hiện hay phải mất). Đang ở màn khác thì thôi —
 *  lần mở màn sau vẽ từ st. */
function ve(...ds) {
    const body = document.getElementById('nl-body');
    if (!body) return;
    if (ds.length && !st.cu && !document.getElementById('nl-cu')) {
        ds.forEach((id) => { const el = document.getElementById(`nl-${id}`); if (el) el.outerHTML = KHOI[id](); });
    } else body.innerHTML = `${st.cu ? cuHtml() : ''}${thuTu().map((id) => KHOI[id]()).join('')}`;
    // Nút gây ra lời báo không còn trên màn (vừa xoá hết số, kết quả kiểm tra đã đóng) → báo ở khối gần nhất còn lại.
    if (st.tin && !document.getElementById(`nl-tin-${st.tin.o}`)) st.tin.o = st.tin.o === 'ghi' ? 'nap' : 'tt';
    veTin();
}

const LENH = {
    'toi-nap': () => { cuonToi('nl-nap', 'start'); document.getElementById('nl-tep')?.focus({ preventScroll: true }); },
    'doc-lai': (el) => (st.do ? LENH['hoi-lai'](el) : chay('cu', 'Đang đọc lại…', el, async () => {
        await docLai();
        if (st.cu) bao('cu', 'loi', st.cu, ''); else boXem();   // nút, nếu có, đã nằm ngay phía trên
    })),
    'luu-moc': luuMoc,
    'dung': doiDung,
    'toi-dung': () => {
        cuonToi('nl-dung', 'center');
        document.querySelector('#nl-dung [data-lenh="dung"]')?.focus({ preventScroll: true });
    },
    'khop-lai': khopLai,
    'kiem-tra': kiemTra,
    'bo-tep': () => {
        st.tep = st.xem = st.do = st.tin = null;
        st.kiemLai = false;
        ve('nap');
        document.getElementById('nl-tep')?.focus();
    },
    'nap': nap,
    'hoi-lai': async (el) => {   // còn một lượt nạp chưa rõ kết quả: "Đọc lại" ở đầu màn cũng đi đường này
        await chay('ghi', 'Đang hỏi lại máy chủ xem đã nạp xong chưa, có thể mất nửa phút…', el, () => hoiLai(true));
        cuonToi(`nl-tin-${st.tin?.o}`, 'center');
    },
    'xoa': xoa,
};

export async function render({ container, isCurrent }) {
    if (!window.BC_CONTEXT?.isSysManager) {
        container.innerHTML = emptyState({ icon: '🔒', title: 'Chỉ dành cho quản trị' });
        return;
    }
    if (!api.lsNap) {   // tab mở từ trước khi có màn này còn giữ lib/api.js cũ
        container.innerHTML = emptyState({ icon: '🔄', title: 'Trang vừa có bản mới', message: 'Tải lại trang để dùng màn này.', action: nutLoi('tai-trang') });
        return;
    }
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Nạp số hệ thống cũ</div>
                <div class="bc-view-banner-sub">Số bán hàng theo tháng của hệ thống cũ, cho màn Lịch sử bán hàng và kỳ so sánh của các báo cáo</div></div>
            <span class="bc-view-banner-badge">📥 Quản trị</span>
        </div>
        <div class="nl-an" id="nl-doc" role="status" aria-live="polite"></div>
        <div id="nl-body">${skeleton(210)}${skeleton(170, 2)}</div>`;
    const body = document.getElementById('nl-body');
    body.addEventListener('click', (e) => {
        const el = e.target.closest('button[data-lenh]');
        if (el && !st.ban && !dangLamMoi()) LENH[el.dataset.lenh]?.(el);
    });
    body.addEventListener('change', (e) => {
        const lenh = e.target.dataset.lenh;
        if (lenh === 'chon-moc') {   // chỉ đổi lựa chọn trên màn, chưa gửi gì
            st.moc = e.target.value;
            if (st.tin?.o === 'moc') { st.tin = null; veTin(); }
            document.getElementById('nl-chua-luu').textContent = chuaLuuHtml();
        } else if (lenh === 'loai' || lenh === 'chon-tep') {
            if (st.ban || dangLamMoi()) { ve(lenh === 'loai' ? 'nhom' : 'nap'); return; }
            (lenh === 'loai' ? doiLoai : chonTep)(e.target);
        }
    });
    if (st.ban) { ve(); return; }   // lệnh của lần mở trước còn chạy: hiện tiến độ; xong nó tự vẽ lại
    // Mở màn / bấm ↻: đọc trạng thái mới, file đã chọn thì giữ. Giữ thêm hai thứ: lời báo của lệnh xong lúc đang ở màn khác (kèm kết
    // quả kiểm tra mà nó nhắc tới), và lượt nạp chưa rõ kết quả — lần đọc này trả lời luôn là đã nạp hay chưa.
    if (!st.tin?.cho && !st.do) {
        st.tin = st.moc = null;
        boXem();
    }
    try {
        const tt = await api.lsNap.status();
        if (!isCurrent()) return;
        st.tt = tt;
        st.cu = '';
        if (st.do && !daGhi()) (tt.busy ? conGhi : chuaGhi)();
        ve();
        if (st.tin) st.tin.cho = false;
    } catch (err) {
        if (!isCurrent()) return;
        const { cau, viec } = doiLoi(err);   // tab mở từ trước giữ errorState() cũ, hàm đó in nguyên câu của trình duyệt
        body.innerHTML = errorState(Object.assign(new Error(cau), { viec }));
    }
}

// #/tinh-thanh — bản đồ doanh số theo tỉnh (Leaflet nạp lazy CHỈ ở view này) +
// bảng tỉnh phân trang 10. Bán kính marker 6→28 theo doanh số, màu theo ngưỡng. Có số năm trước thì bảng và ô bật của bản đồ
// thêm cùng kỳ, tăng trưởng, cả năm ngoái (components/so-nam-truoc.js; số hệ thống cũ: lib/so-cu.js).

import * as api from '../lib/api.js';
import { fill } from '../lib/dom.js';
import { escapeHtml, fmtMoney, fmtNum, fmtPct, growthText } from '../lib/format.js';
// Namespace (không import theo tên): tab mở trước deploy giữ format.js cũ chưa có export này.
import * as fmt from '../lib/format.js';
import { loadLeaflet } from '../lib/leaflet.js';
import { PROVINCE_COORDS, VN_CENTER, VN_ZOOM } from '../lib/provinces.js';
import * as cu from '../lib/so-cu.js';
import { dataTable } from '../components/data-table.js';
import { cauTangTruong, coNamTruoc, cotNamTruoc, ghiChuSoCu, tangCuaDong, tyTrongHaiKy } from '../components/so-nam-truoc.js';
import { skeleton } from '../components/skeleton.js';
import { errorState } from '../components/empty-state.js';

const TILES = {
    map: ['https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }],
    sat: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { maxZoom: 18, attribution: '© Esri' }],
};
const LEVELS = [
    [5e9, '#6d28d9', '≥ 5 tỷ'],
    [1e9, '#db2777', '1 – 5 tỷ'],
    [5e8, '#f59e0b', '500 tr – 1 tỷ'],
    [0, '#10b981', '< 500 tr'],
];
let map = null;
let tile = null;

const colorOf = (v) => LEVELS.find(([t]) => v >= t)[1];

function destroyMap() {
    if (map) { try { map.remove(); } catch { /* đã gỡ */ } }
    map = null;
    tile = null;
}

function setTile(L, kind) {
    if (tile) map.removeLayer(tile);
    tile = L.tileLayer(TILES[kind][0], TILES[kind][1]).addTo(map);
}

/** Dòng "Khác" gồm hoá đơn chưa ghi tỉnh: tỷ trọng của nó ở hai kỳ chênh nhau thì tăng trưởng của từng tỉnh lệch theo. */
function khacNote({ rows, meta }) {
    const khac = rows.find((r) => r.province === 'Khác');
    const [nay, truoc, het] = (khac && tyTrongHaiKy(meta, khac, 'sales')) || [0, 0];
    if (Math.round(Math.abs(nay - truoc) * 10) < 10) return '';   // từ 1 điểm phần trăm, tính theo số lẻ hiện trên màn
    return `<div class="bc-note">${het ? `Tính đến ${escapeHtml(het)}, doanh` : 'Doanh'} số chưa rõ tỉnh (dòng Khác) chiếm ${fmtPct(nay)} năm nay và ${fmtPct(truoc)}
        cùng kỳ, nên tăng trưởng của các tỉnh còn lại nhìn chung ${nay > truoc ? 'thấp' : 'cao'} hơn thực tế.</div>`;
}

/** Hai hệ thống xếp tỉnh khác nhau khi hoá đơn có ô tỉnh riêng (tỉnh nhận hàng), còn số cũ chỉ có tỉnh của khách. */
const xepTinhNote = (meta) => (!meta.history || meta.source === 'customer.territory' ? ''
    : `<div class="bc-note">Số hệ thống cũ xếp theo tỉnh của khách, hoá đơn ERPNext xếp theo tỉnh ghi trên hoá đơn. Khách nhận hàng ở nhiều tỉnh làm
        tăng trưởng của những tỉnh đó lệch.</div>`);

async function drawMap(rows, meta) {
    const L = await loadLeaflet();
    const el = document.getElementById('tt-map');
    if (!el) return;
    destroyMap();
    map = L.map(el, { zoomControl: true, attributionControl: true }).setView(VN_CENTER, VN_ZOOM);
    map.attributionControl.setPrefix(false);   // bỏ liên kết "Leaflet": trên điện thoại nó đè lên chấm TP. Hồ Chí Minh, chạm trúng là rời báo cáo
    setTile(L, 'map');
    const max = Math.max(...rows.map((r) => r.sales), 1);
    const uoc = cu.laUoc(meta, 'current'), so = coNamTruoc(meta);
    const namTruoc = (r) => {
        const [nhan, v] = tangCuaDong(meta, r);
        return `<br>Cùng kỳ: ${cu.laUoc(meta, 'same_period') ? cu.tienUoc(r.same_period) : `${fmtNum(r.same_period)} ₫`}<br>${escapeHtml(nhan)}: ${growthText(v)}`;
    };
    rows.forEach((r) => {
        const c = PROVINCE_COORDS[r.province];
        if (!c || r.sales <= 0) return;
        const radius = 6 + 22 * Math.sqrt(r.sales / max);
        L.circleMarker(c, { radius, color: '#fff', weight: 1.5, fillColor: colorOf(r.sales), fillOpacity: 0.78 })
            .bindPopup(`<b>${escapeHtml(r.province)}</b><br>${uoc ? cu.tienUoc(r.sales) : `${fmtNum(r.sales)} ₫`}<br>${uoc ? '≈ ' : ''}${fmtPct(r.pct)} tổng${so ? namTruoc(r) : ''}`,
                { autoPanPaddingTopLeft: [50, 5] })   // ô bật chừa chỗ cho nút phóng to / thu nhỏ
            .bindTooltip(`${escapeHtml(r.province)}: ${uoc ? '≈ ' : ''}${fmtMoney(r.sales)}`)
            .addTo(map);
    });
    document.getElementById('tt-tools')?.addEventListener('click', (e) => {
        const b = e.target.closest('[data-tt]');
        if (!b || !map) return;
        if (b.dataset.tt === 'reset') map.setView(VN_CENTER, VN_ZOOM);
        else setTile(L, b.dataset.tt);
    });
    setTimeout(() => map && map.invalidateSize(), 50);
}

export async function render({ container, isCurrent }) {
    destroyMap();
    const fy = window.BC_CONTEXT?.fy;
    container.innerHTML = `
        <div class="bc-view-banner">
            <div><div class="bc-view-banner-title">Doanh số theo tỉnh thành</div>
                <div class="bc-view-banner-sub">Năm tài chính ${escapeHtml(fy?.label || '')} · 34 tỉnh/thành sau sáp nhập</div></div>
            <span class="bc-view-banner-badge">🗺️ Bản đồ</span>
        </div>
        <div id="tt-so-cu"></div>
        <div class="bc-card">
            <div class="bc-card-head"><div class="bc-card-title">Bản đồ doanh số</div>
                <div class="bc-map-tools" id="tt-tools">
                    <button type="button" class="bc-btn bc-btn-sm" data-tt="map"><i class="fas fa-map"></i> Bản đồ</button>
                    <button type="button" class="bc-btn bc-btn-sm" data-tt="sat"><i class="fas fa-satellite"></i> Vệ tinh</button>
                    <button type="button" class="bc-btn bc-btn-sm" data-tt="reset"><i class="fas fa-crosshairs"></i> Toàn quốc</button>
                </div></div>
            <div class="bc-map" id="tt-map">${skeleton(380, 1, 0)}</div>
            <div class="bc-legend">${LEVELS.map(([, c, l]) => `<span><i style="background:${c}"></i>${l}</span>`).join('')}</div>
        </div>
        <div class="bc-card bc-mt-3"><div class="bc-card-head"><div class="bc-card-title">Bảng tỉnh</div><div class="bc-card-sub" id="tt-src"></div></div>
            <div id="tt-table">${skeleton(220)}</div></div>
        ${fmt.salesBasisNote ? fmt.salesBasisNote() : ''}`;
    let res;
    try {
        res = await api.kd.provinces();
    } catch (err) {
        if (!isCurrent()) return;
        fill('tt-map', errorState(err));
        fill('tt-table', '');
        return;
    }
    if (!isCurrent()) return;
    const meta = res.meta, uoc = cu.laUoc(meta, 'current'), so = coNamTruoc(meta) ? cotNamTruoc(meta, 'sales', 'Doanh số') : null;
    const tyLe = (v) => `${uoc && meta.total ? '≈ ' : ''}${fmtPct(v)}`;
    fill('tt-so-cu', ghiChuSoCu(meta));
    fill('tt-src', `Tổng ${uoc ? cu.tienUoc(meta.total) : fmtMoney(meta.total)} · nguồn tỉnh: ${escapeHtml(meta.source)}`);
    const cau = so ? cauTangTruong(meta) : '';
    fill('tt-table', `${cau ? `<div class="bc-note bc-note-tren">${cau}</div>` : ''}${dataTable({
        rows: res.rows, nho: ['tinh'], sortKey: 'sales', emptyMessage: 'Chưa có doanh số', cls: so?.cls,
        columns: [   // có cột năm trước thì trên điện thoại tỷ trọng đứng cạnh tên tỉnh
            { key: 'province', label: 'Tỉnh / thành', align: 'left', ...(so && {
                render: (r) => `${escapeHtml(r.province)}${meta.total ? `<span class="bc-hep-hien bc-muted cu-nho" hidden> ${tyLe(r.pct)} tổng</span>` : ''}` }) },
            so ? so.nay : { key: 'sales', label: `${uoc ? '≈ ' : ''}Doanh số`, render: (r) => (uoc ? cu.tienUoc(r.sales) : fmtNum(r.sales)) },
            { key: 'pct', label: '% tổng', render: (r) => tyLe(r.pct), ...(so && { cls: 'bc-hep-an' }) },
            ...(so ? so.so : []),
        ],
        totalRow: so && res.rows.length ? { province: `Tổng (${res.rows.length})`, ...so.tong, pct: tyLe(meta.total ? 100 : null) } : null,
    })}${so ? khacNote(res) + xepTinhNote(meta) : ''}${meta.history ? `<div class="bc-note">Từng năm từ khi có số: ${cu.linkLichSu('tinh', 'Lịch sử bán hàng › Tỉnh thành')}.</div>` : ''}`);
    const mapEl = document.getElementById('tt-map');
    if (mapEl) mapEl.innerHTML = '';
    try {
        await drawMap(res.rows, meta);
    } catch (err) {
        fill('tt-map', errorState(err, 'Không tải được bản đồ'));
    }
}

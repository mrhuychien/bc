// Kiểm màn /bc thật (trang + view thật + API Python thật trên MariaDB).
// node ui_check.mjs <baseUrl> [routes...]   — bắt pageerror, console error, response >= 400.
// Có [routes...] (route chỉ định): sau khi tải, location.hash phải vẫn là route đã xin — shell chuyển đi màn khác
// (route chưa đăng ký với vai của server, mảng đang ẩn…) thì TRƯỢT, không "đạt" nhờ kịch bản mặc định trên màn khác.
import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const base = process.argv[2] || 'http://127.0.0.1:8124';
const SHOTS = process.env.SHOTS || '';
const checks = [];
let bad = 0;
function check(label, ok, detail = '') {
    checks.push(label);
    if (ok) console.log(`  ✓ ${label}`); else { bad++; console.log(`  ✗ ${label} ${detail}`); }
}

const SCEN = {
    '/tong-quan': async (page) => {
        await page.waitForSelector('#tq-channels .bc-stat', { timeout: 15000 });
        const labels = await page.$$eval('#tq-channels .bc-stat-label', (els) => els.map((e) => e.textContent.trim()));
        check('Tổng quan: có thẻ Showroom', labels.some((l) => l.includes('Showroom')), JSON.stringify(labels));
        check('Tổng quan: 5 thẻ kênh dùng lưới 5 cột', await page.$('#tq-channels .bc-grid-5') !== null);
        const note = await page.textContent('.bc-main');
        check('Tổng quan: ghi chú trước VAT', note.includes('trước VAT'));
    },
    '/sx-tet': async (page) => {
        await page.waitForSelector('.bc-main', { timeout: 15000 });
        await page.waitForTimeout(1500);
        const t = await page.textContent('.bc-main');
        check('SX Tết: không hiện lỗi', !t.includes('Không tải được'), t.slice(0, 200));
        // Kiểm kê đưa về 0 rồi nhập lại đúng số (seed_nhap_lai): thẻ DTL ghi phần không tính, số Sản xuất = API.
        await page.waitForSelector('#sx-prods .bc-pc', { timeout: 15000 });
        const api = await page.evaluate(() => fetch('/api/method/bc.api.sx.get_items', { method: 'POST' })
            .then((r) => r.json()).then((j) => j.message.rows.find((r) => r.item_code === 'DTL')));
        const card = await page.evaluate(() => [...document.querySelectorAll('#sx-prods .bc-pc')]
            .map((c) => c.textContent.replace(/\s+/g, ' ')).find((x) => x.includes('· DTL')) || '');
        const fmt = (n) => Number(n).toLocaleString('vi-VN');
        check(`SX Tết: thẻ DTL Sản xuất ${fmt(api?.produced)} (đã bỏ ${fmt(api?.nhap_lai)} hộp nhập lại) + ghi chú`,
            !!api && api.nhap_lai > 0 && card.includes(`Sản xuất ${fmt(api.produced)}`)
            && card.includes(`không tính ${fmt(api.nhap_lai)} hộp nhập lại`) && card.includes('sau kiểm kê 12/10/2026'), card.slice(0, 400));
        const note = await page.textContent('#sx-nhaplai').catch(() => '');
        check('SX Tết: ghi chú chung liệt kê mã có phần nhập lại không tính', note.includes('DTL') && note.includes('nhập lại'), note);
        // Bảng nhiều trang trong hộp thoại (bấm một ngày trên lịch): sang trang thì trang phía sau đứng yên.
        const ngay = '**/api/method/bc.api.sx.get_daily_detail';
        await page.route(ngay, (r) => r.fulfill({ json: { message: { rows: Array.from({ length: 23 }, (_, i) => ({ item_code: `MA-${i + 1}`,
            item_name: `Hàng thử ${i + 1}`, boxes: 1000 - i, cartons: 100 - i, amount: 1e6, voucher: `PNK-${i + 1}` })), meta: {} } } }));
        await page.evaluate(() => { document.querySelector('#sx-cal').scrollIntoView(); window.scrollBy(0, -120);
            document.querySelector('#sx-cal [data-cal-date]').click(); });
        await page.waitForSelector('#bc-modal-mount .bc-pager');
        const truoc = await page.evaluate(() => window.scrollY), thay = [];
        for (let i = 0; i < 2; i++) {
            await page.click('#bc-modal-mount .bc-pager-btn[data-dir="1"]');
            thay.push(await page.evaluate(() => [window.scrollY, document.querySelector('#bc-modal-mount .bc-pager-info').textContent.split(' · ')[0],
                document.querySelector('#bc-modal-mount tbody td').textContent]));
        }
        check(`SX Tết: bảng ba trang trong hộp thoại, "Sau ›" hai lần: đúng trang, trang phía sau vẫn ở ${truoc}px`,
            truoc > 0 && JSON.stringify(thay) === JSON.stringify([[truoc, 'Trang 2/3', 'MA-11'], [truoc, 'Trang 3/3', 'MA-21']]), JSON.stringify(thay));
        await page.click('.bc-modal-close');
        await page.unroute(ngay);
    },
    '/thoi-gian-thuc': async (page) => {
        await page.waitForSelector('#lv-kpis .bc-lv-kpis', { timeout: 15000 });
        await page.waitForTimeout(800);
        const t = await page.textContent('#lv-kpis');
        check('Thời gian thực: KPI sản xuất có số', /Sản xuất hôm nay/.test(t), t.slice(0, 300));
        const main = await page.textContent('.bc-main');
        check('Thời gian thực: ghi chú trước VAT', main.includes('trước VAT'));
        // XC-2: "Số mã có tồn" từng kho phải là số mã thật (alias SQL `items` trùng dict.items từng làm mọi kho = 0).
        // Giả lập sơ đồ 3D (iframe cùng origin): báo sẵn sàng với một khu "Kho <tên>" mỗi kho, đọc khung số view gửi xuống.
        const api = (m) => page.evaluate((x) => fetch(`/api/method/${x}`, { method: 'POST', body: new URLSearchParams({}) })
            .then((r) => r.json()).then((j) => j.message), m);
        const snap = await api('bc.api.live.get_snapshot');
        const whs = snap?.warehouses || [];
        const ov = await api('bc.api.kho_ton.get_overview');
        const ton = {};
        for (const r of ov?.value?.by_role || []) for (const w of r.warehouses || []) ton[w.name] = w.items;
        // Danh sách kho rỗng thì mọi phép so ở dưới đều "đạt" mà không so gì. Seed có sổ kho (màn Tồn kho thấy kho có mã,
        // hoặc BC_UI_KHO=1 khi chạy trên seed_ui_kho.py) mà live trả 0 kho → TRƯỢT; seed không có sổ kho → ghi rõ CHƯA KIỂM.
        const tonCoMa = Object.values(ton).filter((n) => n > 0).length;
        if (!whs.length) {
            if (process.env.BC_UI_KHO === '1' || tonCoMa) {
                check(`Thời gian thực: có danh sách kho (màn Tồn kho thấy ${tonCoMa} kho có mã)`, false,
                    `live.get_snapshot trả 0 kho${process.env.BC_UI_KHO === '1' ? ' trên seed Kho (BC_UI_KHO=1)' : ''}`);
            } else {
                console.log('  – CHƯA KIỂM XC-2 "Số mã có tồn": seed này không có kho nào có tồn (chạy lại trên seed_ui_kho.py với BC_UI_KHO=1)');
            }
        } else check(`Thời gian thực: số mã có tồn từng kho ≥ số mã trong danh sách tồn, > 0 khi có mã (${whs.filter((w) => (w.top || []).length).length}/${whs.length} kho có mã)`,
            whs.every((w) => w.items >= (w.top || []).length && (!(w.top || []).length || w.items > 0)),
            JSON.stringify(whs.map((w) => [w.name, w.items, (w.top || []).length])));
        if (whs.length) {
            await page.locator('#lv-3d').scrollIntoViewIfNeeded();
            await page.waitForFunction(() => (document.getElementById('lv-3d')?.contentWindow?.location?.pathname || '').startsWith('/bc_xuong'),
                null, { timeout: 15000 });
            const fr = await (await page.$('#lv-3d')).contentFrame();
            const zones = whs.map((w, i) => ({ id: `xc2-${i}`, title: /^kho\b/i.test(w.warehouse_name) ? w.warehouse_name : `Kho ${w.warehouse_name}` }));
            const msg = await fr.evaluate((zs) => new Promise((resolve) => {
                window.addEventListener('message', (e) => { if (e.data?.type === 'bc-live') resolve(e.data); });
                parent.postMessage({ type: 'bc-3d-ready', zones: zs }, location.origin);
                setTimeout(() => resolve(null), 8000);
            }), zones);
            const byName = Object.fromEntries(whs.map((w) => [w.name, w]));
            const tiles = Object.values(msg?.zones || {}).map((z) => ({ name: (z.note || '').replace('Kho ERPNext: ', ''),
                shown: (z.tiles || []).find((t) => t.label === 'Số mã có tồn')?.value }));
            const exp = await page.evaluate(async (vals) => {
                const f = await import('/assets/bc/bc/lib/format.js');
                return vals.map((v) => (v === undefined ? null : f.fmtNum(v)));
            }, tiles.map((t) => byName[t.name]?.items));
            check(`Thời gian thực: khung số ${tiles.length} kho trên sơ đồ hiện "Số mã có tồn" đúng payload`,
                tiles.length === whs.length && tiles.every((t, i) => t.shown !== undefined && t.shown === exp[i]),
                JSON.stringify(tiles.map((t, i) => [t.name, t.shown, exp[i]])).slice(0, 400));
            const both = whs.filter((w) => w.name in ton);
            check(`Thời gian thực: số mã có tồn từng kho = màn Tồn kho (${both.length} kho chung)`, both.length > 0 && both.every((w) => w.items === ton[w.name]),
                JSON.stringify(both.filter((w) => w.items !== ton[w.name]).map((w) => [w.name, w.items, ton[w.name]])));
        }
    },
    '/cong-no': async (page) => {
        await page.waitForSelector('#cn-kpis .bc-stat', { timeout: 15000 });
        const k = await page.textContent('#cn-kpis');
        check('Phải thu: KPI 218 tr, quá hạn 120 tr', k.includes('218 tr') && k.includes('120 tr'), k.slice(0, 200));
        const aging = await page.textContent('#cn-aging');
        check('Phải thu: bảng tuổi nợ có NPP, MT, Du lịch', ['NPP', 'MT', 'Du lịch'].every((x) => aging.includes(x)), aging.slice(0, 200));
        await page.waitForFunction(() => document.querySelector('#cn-chart')?.width > 0, null, { timeout: 15000 });
        check('Phải thu: có biểu đồ tuổi nợ', true);
        const mt = await page.textContent('#cn-mt');
        check('Phải thu: MT theo chuỗi Saigon Co.op + cảnh báo trả hàng mồ côi', mt.includes('Saigon Co.op') && mt.includes('chưa gắn hoá đơn gốc'), mt.slice(0, 300));
        const top = await page.textContent('#cn-top');
        check('Phải thu: top quá hạn có NPP-A và cả khách MT', top.includes('NPP-A') && top.includes('COOP-1'), top.slice(0, 200));
    },
    '/phai-tra': async (page) => {
        await page.waitForSelector('#pt-kpis .bc-stat', { timeout: 15000 });
        const k = await page.textContent('#pt-kpis');
        check('Phải trả: KPI 45 tr, quỹ 580 tr', k.includes('45 tr') && k.includes('580 tr'), k.slice(0, 300));
        const cash = await page.textContent('#pt-cash');
        check('Phải trả: số TK ngân hàng bị che', cash.includes('•••7890') && !cash.includes('0011004567890'), cash);
        const due = await page.textContent('#pt-due');
        check('Phải trả: lịch 14 ngày có NCC Bao bì', due.includes('NCC Bao bì'), due);
    },
    '/attp': async (page) => {
        await page.waitForSelector('.bc-attp-card', { timeout: 20000 });
        const n = await page.$$eval('.bc-attp-card', (els) => els.length);
        check('ATTP: 19 thẻ mảng', n === 19, String(n));
        const red = await page.$$eval('.bc-attp-card.bc-attp-do', (els) => els.length);
        check('ATTP: có thẻ đỏ (sự cố, thu hồi, khiếu nại…)', red >= 3, String(red));
        const first = await page.$eval('.bc-attp-card', (el) => el.className);
        check('ATTP: thẻ đỏ xếp đầu', first.includes('bc-attp-do'), first);
        await page.waitForSelector('#attp-thang', { timeout: 15000 });
        const rows = await page.$$eval('#attp-report table', (t) => t[0]?.querySelectorAll('tbody tr').length || 0);
        check('ATTP: bảng 16 chỉ số', rows === 16, String(rows));
        await page.selectOption('#attp-thang', { index: 2 });
        await page.waitForSelector('#attp-thang', { timeout: 15000 });
        await page.waitForTimeout(500);
        const t = await page.textContent('#attp-report');
        check('ATTP: đổi tháng vẫn hiện bảng', t.includes('Luỹ kế'), t.slice(0, 200));
        const nav = await page.textContent('#bc-sidebar');
        check('Menu: có Phải thu, Phải trả & quỹ, An toàn thực phẩm', ['Phải thu', 'Phải trả & quỹ', 'An toàn thực phẩm'].every((x) => nav.includes(x)));
    },
    '/van-chuyen': async (page) => {
        await page.waitForSelector('#vc-kpis .bc-stat', { timeout: 20000 });
        // Số trên màn phải khớp API (seed gộp có cả hoá đơn của bộ thử khác → không cố định 9 đơn ở đây).
        const api = (thang) => page.evaluate((t) => fetch('/api/method/bc.api.vc.get_overview', { method: 'POST',
            body: new URLSearchParams(t ? { thang: t } : {}) }).then((r) => r.json()).then((j) => j.message), thang);
        const d = await api();
        const k = await page.textContent('#vc-kpis');
        check(`Vận chuyển: KPI khớp API (${d.giao.total} đơn, chờ quá 3 ngày ${d.giao.cho_qua_han.qua_n} đến hôm nay, cước 1,3 tr, sự cố mở ${d.su_co.dang_mo})`,
            new RegExp(`Đơn giao trong tháng\\s*${d.giao.total}\\b`).test(k) && new RegExp(`quá 3 ngày \\(đến hôm nay\\)\\s*${d.giao.cho_qua_han.qua_n}\\b`).test(k)
            && k.includes('1,3 tr') && new RegExp(`Sự cố đang mở\\s*${d.su_co.dang_mo}\\b`).test(k), k.replace(/\s+/g, ' ').slice(0, 400));
        const g = await page.textContent('#vc-giao');
        check('Vận chuyển: bảng hình thức có Tự vận chuyển, Chưa phân công; giao lần đầu 66,7%',
            g.includes('Tự vận chuyển') && g.includes('Chưa phân công') && g.includes('66,7%'), g.replace(/\s+/g, ' ').slice(0, 300));
        const cu = await page.textContent('#vc-cuoc');
        check('Vận chuyển: cảnh báo trả cước bất thường, chuyến huỷ còn bút toán, điều chỉnh tay',
            cu.includes('chưa duyệt hoặc đã huỷ') && cu.includes('chuyến đã huỷ nhưng bút toán') && cu.includes('Điều chỉnh tay'), cu.slice(0, 400));
        const th = await page.textContent('#vc-thuhoi');
        check('Vận chuyển: thu hồi theo chặng phiếu kiểm', th.includes('Đang kiểm') && th.includes('Đã kiểm hàng') && !th.includes('Hủy tại chỗ'), th.slice(0, 300));
        const xe = await page.textContent('#vc-xe');
        check('Vận chuyển: xe đến hạn có 29C-111.11 quá hạn 7 ngày, không lộ xe ngừng',
            xe.includes('29C-111.11') && xe.includes('quá hạn 7 ngày') && !xe.includes('29C-333.33'), xe.replace(/\s+/g, ' ').slice(0, 300));
        const all = await page.textContent('main');
        check('Vận chuyển: không lộ tên lái xe / khách', !all.includes('Nguyễn Văn Lái') && !all.includes('Khách Bí Mật'));
        await page.focus('#vc-thang');  // người dùng bàn phím đang ở ô chọn tháng
        await page.selectOption('#vc-thang', '2026-09');
        await page.waitForFunction(() => /Từ 01\/09\/2026/.test(document.querySelector('#vc-filter')?.textContent || ''), null, { timeout: 15000 });
        const d9 = await api('2026-09');
        const k9 = await page.textContent('#vc-kpis');
        check(`Vận chuyển: đổi sang tháng 9 → khớp API (${d9.giao.total} đơn, khác tháng 10)`, d9.giao.total !== d.giao.total
            && new RegExp(`Đơn giao trong tháng\\s*${d9.giao.total}\\b`).test(k9), k9.replace(/\s+/g, ' ').slice(0, 200));
        check('Vận chuyển: tháng 9 dưới 5 lái xe → cước ẩn tiền', d9.cuoc.an === true && /Cước xe nhà\s*ẩn/.test(k9)
            && (await page.textContent('#vc-cuoc')).includes('không hiện tiền'), k9.replace(/\s+/g, ' ').slice(0, 300));
        check('Vận chuyển: ô chọn tháng vẫn giữ focus sau khi tải', await page.evaluate(() => document.activeElement?.id === 'vc-thang'));
        const nav = await page.textContent('.bc-sidebar, nav, body');
        check('Menu: có nhóm Vận chuyển', nav.includes('Giao hàng & xe'));
    },
    '/nhan-su': async (page) => {
        await page.waitForSelector('#ns-kpis .bc-stat', { timeout: 20000 });
        const k = await page.textContent('#ns-kpis');
        check('Nhân sự: KPI đang làm 21, BHXH 38,1%, quỹ T9/2026 tạm tính',
            /Đang làm\s*21/.test(k) && k.includes('38,1%') && k.includes('T9/2026'), k.replace(/\s+/g, ' ').slice(0, 400));
        const dept = await page.textContent('#ns-dept');
        check('Nhân sự: bảng bộ phận bỏ đuôi công ty', dept.includes('Công khoán') && !dept.includes('- HGC') && dept.includes('Chưa có bộ phận'),
            dept.replace(/\s+/g, ' ').slice(0, 300));
        const l = await page.textContent('#ns-luong');
        check('Nhân sự: lương có "chưa có dữ liệu", "tạm tính", "ẩn", cảnh báo hook, phiếu lỗi kỳ',
            ['chưa có dữ liệu', 'tạm tính', 'ẩn', 'chưa bật tính lại', 'tháng / năm hợp lệ'].every((x) => l.includes(x)), l.replace(/\s+/g, ' ').slice(0, 400));
        check('Nhân sự: tháng có công nhật mà chưa có phiếu khoán ghi "chưa gồm khoán"', l.includes('chưa gồm khoán'), l.replace(/\s+/g, ' ').slice(0, 300));
        const bp = await page.textContent('#ns-luong-bp');
        const bpt = await page.textContent('#ns-luong-bp-title');
        check('Nhân sự: lương theo bộ phận là tháng đã chốt T8/2026, gộp nhóm nhỏ, không có Showroom riêng',
            bpt.includes('T8/2026') && bpt.includes('đã chốt') && /nhóm nhỏ/i.test(bp) && !/Showroom/.test(bp), `${bpt} | ${bp.replace(/\s+/g, ' ').slice(0, 300)}`);
        const bh = await page.textContent('#ns-bhxh');
        check('Nhân sự: lý do BHXH không lộ lương hưu', !bh.includes('lương hưu') && bh.includes('Chưa ghi lý do'), bh.replace(/\s+/g, ' ').slice(0, 200));
        const v = await page.textContent('#ns-viec');
        check('Nhân sự: việc tồn có BHXH rủi ro + ghi chú khoán', v.includes('Không đóng BHXH quá 30 ngày') && v.includes('công khoán'), v.replace(/\s+/g, ' ').slice(0, 300));
        const all = await page.textContent('main');
        check('Nhân sự: không lộ tên / mã nhân viên', !all.includes('Nguyễn Thị Bí Mật') && !all.includes('HR-EMP'));
        const nav = await page.textContent('.bc-sidebar, nav, body');
        check('Menu: có Nhân sự & lương', nav.includes('Nhân sự & lương'));
    },
};

// Báo cáo sản xuất trên seed chung (không có bảng ghi hộp): màn dựng xong, không lỗi tải. Số liệu kiểm ở ui_san_xuat.mjs.
SCEN['/san-xuat'] = async (page) => {
    await page.waitForSelector('.bc-view-banner', { timeout: 15000 });
    await page.waitForFunction(() => !document.querySelector('.bc-main .bc-skeleton'), null, { timeout: 20000 });
    const t = await page.textContent('.bc-main');
    check('/san-xuat: dựng xong, không lỗi tải', t.includes('Báo cáo sản xuất') && !t.includes('Không tải được'), t.replace(/\s+/g, ' ').slice(0, 200));
};

// Kinh doanh › Theo ngày trên seed chung: màn mới (cùng khối với tab Theo ngày của app kd + thẻ Chi tiết đơn hàng của bc) dựng
// xong, ô số = API, bấm ngày → khách + đơn hàng của ngày. Từng số / từng khối kiểm ở ui_ngay.mjs (seed_ui_ngay.py).
SCEN['/ngay'] = async (page) => {
    await page.waitForSelector('#ng-kpi .bc-stat', { timeout: 20000 });
    await page.waitForFunction(() => !document.querySelector('.bc-main .bc-skeleton') && window.Chart
        && window.Chart.getChart(document.getElementById('ng-stack')) && window.Chart.getChart(document.getElementById('ng-cum')), null, { timeout: 20000 });
    const call = (m, a = {}) => page.evaluate(([x, y]) => fetch(`/api/method/${x}`, { method: 'POST', body: new URLSearchParams(y) })
        .then((r) => r.json()).then((j) => j.message), [m, a]);
    const d = await call('bc.api.kd.get_daily_report');
    const want = await page.evaluate(async (t) => {
        const f = await import('/assets/bc/bc/lib/format.js');
        return [f.fmtMoney(t.sales), f.fmtMoney(t.returns), f.fmtMoney(t.net), f.fmtNum(t.orders), f.growthText(t.sales_growth_pct)];
    }, d.totals);
    const sq = (s) => (s || '').replace(/\s+/g, ' ').trim();
    const k = sq(await page.textContent('#ng-kpi'));
    const best = sq(await page.textContent('#ng-best'));
    check(`Theo ngày: ô số Bán ra ${want[0]} (${want[4]}) · Trả về ${want[1]} · Thực bán ${want[2]}, ${want[3]} hoá đơn bán = API`, d.totals.sales > 0
        && k.includes(`Bán ra tháng ${want[0]}`) && k.includes(want[4]) && k.includes(`Trả về ${want[1]}`) && k.includes(`Thực bán ${want[2]}`)
        && best.includes(`${want[3]} hoá đơn bán`), `${k} | ${best}`);
    const t = sq(await page.textContent('.bc-main'));
    const calDays = await page.$$eval('#ng-cal .bc-cal-cell:not(.bc-empty-cell)', (e) => e.length);
    const calHas = await page.$$eval('#ng-cal [data-cal-date]', (e) => e.length);
    check(`Theo ngày: lịch tháng (${calDays} ô ngày, ${calHas} ô có số) + đủ khối của tab Theo ngày (kd) + thẻ Chi tiết đơn hàng; không còn thẻ Tổng tháng / biểu đồ đường của màn cũ`,
        ['Lịch doanh số', 'Bán ra theo ngày — phân tách kênh', 'Luỹ kế thực bán — tháng này vs', 'Chi tiết theo ngày', 'Khách hàng — cả tháng', 'Chi tiết đơn hàng',
            'Bấm một ngày trên lịch hoặc ở bảng Chi tiết theo ngày để xem đơn hàng'].every((x) => t.includes(x)) && calDays === d.days.length
        && calHas === d.days.filter((r) => !r.future && (r.sales || r.returns || r.orders || r.return_orders)).length && calHas > 0
        && !(await page.$('#ng-month-kpi, #ng-day-kpi, #ng-line')), t.slice(0, 300));
    const past = d.days.filter((r) => !r.future).length;
    const rows = await page.$$eval('#ng-days-table tbody tr', (e) => e.length);
    const pager = sq(await page.textContent('#ng-days-table .bc-pager-info').catch(() => ''));
    check(`Theo ngày: bảng ngày ${past} ngày đã qua (10 dòng / trang), mới nhất trước`, rows === Math.min(10, past) && pager.endsWith(`${past} dòng`)
        && await page.$eval('#ng-days-table [data-ng-day]', (b) => b.getAttribute('data-ng-day')) === d.meta.today, `${rows} ${pager}`);
    const day = d.meta.today;
    await page.click(`#ng-days-table [data-ng-day="${day}"]`);
    await page.waitForFunction(() => !document.querySelector('#ng-orders .bc-skeleton') && document.querySelector('#ng-orders-body tbody tr'), null, { timeout: 15000 });
    const o = await call('bc.api.kd.get_orders', { date: day });
    const n = await page.$$eval('#ng-orders-body tbody tr', (e) => e.length);
    const fd = `${day.slice(8, 10)}/${day.slice(5, 7)}`;
    check(`Theo ngày: bấm ${fd} → bảng khách của ngày + thẻ đơn hàng ${o.rows.length} hoá đơn`, o.rows.length > 0 && n === Math.min(10, o.rows.length)
        && sq(await page.textContent('#ng-orders-title')) === `Chi tiết đơn hàng — ngày ${fd}/${day.slice(0, 4)}`
        && sq(await page.textContent('#ng-cust-title')).startsWith(`Khách hàng ngày ${fd}`) && (await page.evaluate(() => location.hash)).endsWith(`d=${day}`), String(n));
    check('Theo ngày: ghi chú trước VAT', t.includes('trước VAT'));
};

// Dòng tiền, Báo cáo tài chính trên seed chung (sổ cái chỉ có vài dòng công nợ và quỹ): dựng xong, không lỗi tải. Từng số kiểm ở ui_tc.mjs.
for (const [r, ten] of [['/dong-tien', 'Còn lại đến'], ['/bao-cao-tai-chinh', 'công ty có']]) {
    SCEN[r] = async (page) => {
        await page.waitForSelector('.bc-tc-ky', { timeout: 15000 });
        await page.waitForFunction(() => !document.querySelector('.bc-main .bc-skeleton'), null, { timeout: 20000 });
        const t = (await page.textContent('.bc-main')).replace(/\s+/g, ' ');
        check(`${r}: dựng xong, có số của sổ cái, không lỗi tải`, t.includes(ten) && !t.includes('Không tải được'), t.slice(0, 200));
    };
}

// Nhóm Kho trên seed chung (không có sổ kho): mọi màn phải dựng xong, không lỗi tải, không treo khung chờ.
// Số liệu Kho kiểm riêng trên seed sổ kho (ui_kho_*.mjs, seed_ui_kho.py).
for (const r of ['/ton-kho', '/han-dung', '/kiem-ke', '/nhap-tp']) {
    SCEN[r] = async (page) => {
        await page.waitForSelector('.bc-view-banner', { timeout: 15000 });
        await page.waitForFunction(() => !document.querySelector('.bc-main .bc-skeleton'), null, { timeout: 20000 });
        const t = await page.textContent('.bc-main');
        check(`${r}: dựng xong khi chưa có sổ kho, không lỗi tải`, !t.includes('Không tải được'), t.replace(/\s+/g, ' ').slice(0, 200));
    };
}

const EXPLICIT = process.argv.slice(3).length > 0;
const routes = EXPLICIT ? process.argv.slice(3) : Object.keys(SCEN);
const routePath = (h) => (h || '').replace(/^#/, '').split('?')[0];  // như router.parseHash: bỏ "#" và query
/** location.hash sau khi trang yên (router chưa khớp route thì tải lại 1 lần rồi mới về trang đầu). */
async function hashSauTai(page) {
    for (let lan = 0; lan < 3; lan++) {
        await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => {});
        try { return await page.evaluate(() => location.hash); } catch { await page.waitForTimeout(500); }
    }
    return page.evaluate(() => location.hash);
}
const browser = await chromium.launch();
for (const mobile of [false, true]) {
    const ctx = await browser.newContext(mobile ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }
        : { viewport: { width: 1366, height: 900 } });
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
    page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
    page.on('response', (r) => { if (r.status() >= 400 && !r.url().endsWith('favicon.ico')) errors.push(`${r.status()} ${r.url()}`); });
    console.log(mobile ? '\n— Điện thoại 390px' : '— Desktop 1366px');
    for (const r of routes) {
        errors.length = 0;
        await page.goto(`${base}/bc#${r}`);
        try { await (SCEN[r] || (async (p) => { await p.waitForTimeout(2000); }))(page); }
        catch (e) { check(`${r}: kịch bản chạy hết`, false, e.message.split('\n')[0]); }
        if (EXPLICIT) {
            const h = await hashSauTai(page);
            check(`${r}: sau khi tải vẫn ở đúng route đã xin (location.hash ${h})`, routePath(h) === routePath(r),
                `shell đã chuyển sang ${h || '(trống)'} — route chưa đăng ký với vai này / mảng đang ẩn?`);
        }
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        check(`${r}: không cuộn ngang trang (${overflow}px)`, overflow <= 1);
        check(`${r}: không lỗi JS/HTTP`, errors.length === 0, errors.join(' | '));
        if (SHOTS) await page.screenshot({ path: `${SHOTS}/${r.slice(1)}-${mobile ? 'm' : 'd'}.png`, fullPage: true });
    }
    await ctx.close();
}
await browser.close();
console.log(`\n${checks.length - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);

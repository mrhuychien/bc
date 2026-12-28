// Tab mở TRƯỚC deploy: lib/format.js + lib/lunar.js là bản cũ (chưa có salesBasisNote / isTetDay), view là bản mới.
// Máy chủ chạy với BC_OLD_PUBLIC=<public/bc của bản cũ> (chỉ lib/, components/ là bản cũ), hoặc BC_OLD_APP=<gốc app bản cũ> (cả trang, shell.js, shell.css
// cũng là bản cũ: tab mở từ hồi trang còn dùng import map). View phải hiện bình thường (không SyntaxError lúc link).
// #/ngay (viết lại ở bc-p11-r1): lib/api.js cũ chưa có kd.dailyReport — view vẫn phải tải được báo cáo.
// #/cong-no, #/phai-tra: components/data-table.js cũ chưa biết các tham số mới — danh sách từng khách / nhà cung cấp và trang một người vẫn phải chạy.
// Lúc gặp lỗi: errorState() cũ in nguyên câu của lỗi, không kèm nút — hai màn trước đây tự lo phần đó thì vẫn phải lo được.
//   node old_tab_check.mjs <máy chủ, vai người xem> [máy chủ, vai quản trị: thêm #/nap-lich-su]
import { createRequire } from 'module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const base = process.argv[2] || 'http://127.0.0.1:8125', quanTri = process.argv[3];
let bad = 0, n = 0;
const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1366, height: 900 } })).newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
for (const r of ['/tong-quan', '/thang', '/tet', '/ngay', '/san-pham', '/sx-tet', '/thoi-gian-thuc', '/hoat-dong', '/cong-no', '/phai-tra']) {
    errors.length = 0;
    await page.goto(`${base}/bc#${r}`);
    await page.waitForTimeout(2500);
    const t = await page.textContent('#bc-view');
    // Phải THẤY view đã vẽ (banner / khối thời gian thực) — trang trắng không được tính là đạt.
    const drawn = await page.$('#bc-view .bc-view-banner, #bc-view .bc-lv-hero') !== null;
    const ok = drawn && !t.includes('Lỗi tải trang') && !errors.some((e) => /export named|binding name|import not found/i.test(e));
    n++; if (!ok) bad++;
    console.log(ok ? '  ✓' : '  ✗', `tab cũ mở ${r}`, ok ? '' : (errors.join(' | ') || t.slice(0, 120)));
    if (r === '/thoi-gian-thuc' || r === '/hoat-dong') {
        // Hoạt động nhân viên: khối mới trên Thời gian thực và màn #/hoat-dong chỉ dùng export CÓ SẴN của lib/ — với lib cũ vẫn
        // vẽ xong số (khối có dòng tóm tắt từ get_live; màn có ô số + bảng nhân viên), không kẹt ở khung chờ.
        const sel = r === '/hoat-dong' ? '#hd-kpis .bc-stat' : '#lv-hd #lv-hd-sum b';
        const full = await page.waitForFunction((x) => document.querySelectorAll(x).length > 0
            && (x !== '#hd-kpis .bc-stat' || !!document.querySelector('#hd-people-table [data-hd-uid], #hd-people-table .bc-empty')), sel, { timeout: 10000 }).then(() => true, () => false);
        n++; if (!full || errors.length) bad++;
        console.log(full && !errors.length ? '  ✓' : '  ✗', r === '/hoat-dong' ? 'tab cũ mở /hoat-dong: lib cũ → ô số + bảng nhân viên vẽ đủ'
            : 'tab cũ mở /thoi-gian-thuc: lib cũ → khối "Nhân viên trên ERPNext" vẽ số từ get_live', full && !errors.length ? '' : (errors.join(' | ') || t.slice(0, 200)));
    }
    if (r === '/ngay') {
        // lib/api.js cũ chưa có kd.dailyReport: view mới phải tự gọi được bc.api.kd.get_daily_report (hàm gọi chung đã có từ
        // trước) và vẽ đủ ô số + lịch tháng (components/calendar.js + lib/lunar.js cũ) + bảng ngày + thẻ đơn hàng — không dừng ở banner.
        const full = await page.evaluate(() => !!document.querySelector('#ng-kpi .bc-stat') && !!document.querySelector('#ng-days-table [data-ng-day]')
            && !!document.querySelector('#ng-orders') && document.querySelectorAll('#ng-cal .bc-cal-cell:not(.bc-empty-cell)').length >= 28
            && !!document.querySelector('#ng-cal .bc-cal-lunar') && typeof window.BC === 'object');
        n++; if (!full || errors.length) bad++;
        console.log(full && !errors.length ? '  ✓' : '  ✗', 'tab cũ mở /ngay: lib cũ chưa có kd.dailyReport → view tự gọi get_daily_report, vẽ đủ ô số + lịch tháng + bảng ngày + thẻ đơn hàng',
            full && !errors.length ? '' : (errors.join(' | ') || t.slice(0, 200)));
    }
    if (r === '/cong-no' || r === '/phai-tra') {
        const ghi = (ten, dat, chiTiet) => {
            const duoc = dat && !errors.length;
            n++;
            if (!duoc) bad++;
            console.log(duoc ? '  ✓' : '  ✗', ten, duoc ? '' : (errors.join(' | ') || chiTiet));
        };
        // Đủ dòng như máy chủ trả (seed ít người: mỗi khối một trang), khối nào cũng có dòng cộng
        const ds = await page.evaluate(async (route) => {
            const [ham, khoa, ma] = route === '/cong-no' ? ['get_receivables', 'customers', 'customer_id'] : ['get_payables', 'suppliers', 'supplier_id'];
            const j = await (await fetch(`/api/method/bc.api.cn.${ham}`, { method: 'POST', body: new URLSearchParams({ detail: 1 }) })).json();
            const thay = [...document.querySelectorAll('.bc-cn-khoi tbody a[data-cn-ma]')].map((a) => a.dataset.cnMa);
            const dem = (chon) => document.querySelectorAll(chon).length;
            return { thay: thay.sort().join(), cho: j.message[khoa].map((x) => x[ma]).sort().join(),
                cong: dem('.bc-cn-khoi .bc-row-total'), khoi: dem('.bc-cn-khoi') };
        }, r);
        ghi(`tab cũ mở ${r}: lib, bảng cũ → đủ danh sách từng ${r === '/cong-no' ? 'khách' : 'nhà cung cấp'}`,
            ds.cho && ds.thay === ds.cho && ds.khoi > 0 && ds.cong === ds.khoi, JSON.stringify(ds));
        await page.click('.bc-cn-khoi tbody a[data-cn-ma]');
        const mo = await page.waitForFunction(() => /[?](khach|ncc)=/.test(location.hash) && document.querySelectorAll('#ct-the .bc-stat').length >= 3
            && !!document.querySelector('#ct-hd .bc-table, #ct-hd .bc-empty') && !!document.querySelector('#ct-so .bc-cn-dai'), null, { timeout: 10000 })
            .then(() => true, () => false);
        ghi(`tab cũ mở ${r}: bấm một tên mở được trang của người đó, đủ ô số, hoá đơn, sổ`, mo, (await page.textContent('#bc-view')).slice(0, 200));
        await page.click('.bc-cn-ve');
        const ve = await page.waitForFunction((x) => location.hash === `#${x}` && !!document.querySelector('.bc-cn-khoi'), r, { timeout: 10000 })
            .then(() => true, () => false);
        ghi(`tab cũ mở ${r}: "←" về lại danh sách`, ve, await page.evaluate(() => location.hash));
    }
}
// Tab đang mở #/tet (mô-đun cũ đã nằm trong trang) thì hết phiên hay mất mạng, người xem bấm sang màn khác.
async function gapLoi(goc, man, hong) {
    const p = await (await browser.newContext({ viewport: { width: 1366, height: 900 } })).newPage();
    let loi = null;
    await p.route('**/api/method/**', (r) => (loi ? loi(r) : r.continue()));
    await p.goto(`${goc}/bc#/tet`);
    await p.waitForSelector('#bc-view .bc-view-banner');
    loi = hong;
    await p.evaluate((d) => { location.hash = `#${d}`; }, man);
    await p.waitForSelector('#bc-view .bc-empty');
    await p.waitForTimeout(300);
    return { p, chu: (await p.innerText('#bc-view')).replace(/\s+/g, ' '), nut: await p.$$eval('#bc-view button', (l) => l.map((x) => x.textContent.trim())),
        thoi: () => { loi = null; } };
}
const cham = (ten, dat, chiTiet) => { n++; if (!dat) bad++; console.log(dat ? '  ✓' : '  ✗', ten, dat ? '' : JSON.stringify(chiTiet)); };
const het = await gapLoi(base, '/hoat-dong', (r) => r.fulfill({ status: 401, json: { exc_type: 'SessionExpired', session_expired: 1 } }));
cham('tab cũ, hết phiên, mở /hoat-dong: có nút Tải lại trang', het.nut.includes('Tải lại trang') && !het.nut.includes('Thử lại'), [het.chu.slice(0, 200), het.nut]);
const mat = await gapLoi(base, '/hoat-dong', (r) => r.abort('internetdisconnected'));
mat.thoi();
await mat.p.click('#bc-view button:text-is("Thử lại")').catch(() => {});
cham('tab cũ, mất mạng, mở /hoat-dong: có nút Thử lại, bấm khi có mạng thì ra số', mat.nut.filter((x) => x === 'Thử lại').length === 1
    && await mat.p.waitForSelector('#hd-kpis .bc-stat', { timeout: 10000 }).then(() => true, () => false), [mat.chu.slice(0, 200), mat.nut]);
if (quanTri) {
    const nap = await gapLoi(quanTri, '/nap-lich-su', (r) => r.abort('internetdisconnected'));
    cham('tab cũ, mất mạng, quản trị mở /nap-lich-su: câu tiếng Việt', nap.chu.includes('Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.') && !/fetch/i.test(nap.chu), nap.chu.slice(0, 200));
}
await browser.close();
console.log(`${n - bad} đạt, ${bad} trượt`);
process.exit(bad ? 1 : 0);

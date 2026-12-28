// Cổng /bc trên iPhone cũ: trang và API thật, trình duyệt là Chromium giả thành Safari đời cũ (bỏ bớt những thứ Safari đó chưa có).
// Phần không cần trình duyệt ở test_may_cu.py.
// node ui_may_cu.mjs    tự nạp dữ liệu mẫu (seed_ui2.py, DB riêng), tự mở máy chủ trên BẢN CHÉP của app (BC_APP_ROOT, không đặt thì repo này)
//   MAY_CU_NHOM=noi,khe,capnhat,bieudo,3d,thay,quacu — chỉ chạy các nhóm đó (dùng khi thử phá).
//   noi      iOS 13 – 14.4 (chưa có inset, gap của flex): bảng "Thêm" của menu dưới, hộp thoại, màn Chia sẻ: nằm trọn trong màn hình, chạm được
//   khe      … mọi màn ở 390 px, 320 px (iPhone SE đời đầu) và 1024 px (iPad nằm ngang): hai ô liền nhau không dính nhau, không gì bị cắt ở mép phải
//   capnhat  iOS dưới 16.4 (chưa có import map): cập nhật bản mới xong thì lần mở ĐẦU đã là bản mới, từ shell tới lib/, components/, CSS; chưa cập nhật
//            gì thì mở lại không phải tải lại tệp nào; tab mở từ trước lần cập nhật vẫn chạy
//   bieudo   iOS 13.4 – 14.4 (không đọc được Chart.js 4): mọi biểu đồ vẫn vẽ ra, bằng Chart.js 3. Cần mạng: hai thư viện là bản thật ở CDN
//   3d       trang xưởng 3D thật: iOS 15 (chưa có import map, dvh, canvas roundRect) vẽ được; máy không có WebGL2 thì nói rõ
//   thay     hai việc shell.js làm thay Safari cũ: nhảy tới một khối không để thanh tiêu đề che, đặt con trỏ không kéo trang
//   quacu    iOS dưới 13.4 không đọc được mã của cổng: báo đúng lý do, không bảo xoá cache
import { createRequire } from 'module';
import { spawn, spawnSync } from 'child_process';
import fs from 'fs';
import os from 'os';
import path from 'path';
import { fileURLToPath } from 'url';
const { chromium, request } = createRequire(import.meta.url)('playwright');

const HERE = path.dirname(fileURLToPath(import.meta.url)), GOC = process.env.BC_APP_ROOT || path.resolve(HERE, '../../..');
const CHON = new Set((process.env.MAY_CU_NHOM || '').split(',').map((x) => x.trim()).filter(Boolean));
const co = (...n) => !CHON.size || n.some((x) => CHON.has(x));
const nghi = (ms) => new Promise((r) => { setTimeout(r, ms); }), J = (x) => JSON.stringify(x);
let dat = 0, truot = 0;
function kiem(nhan, ok, chiTiet = '') {
    if (ok) { dat++; console.log(`  ✓ ${nhan}`); } else { truot++; console.log(`  ✗ ${nhan} ${String(chiTiet).slice(0, 900)}`); }
    return ok;
}

// ─── Máy chủ trên bản chép của app ───────────────────────────────────────────
const TAM = fs.mkdtempSync(path.join(os.tmpdir(), 'bc-may-cu-')), mayChu = [];
const moiTruong = (them) => {
    const e = { ...process.env, BC_TEST_DB: process.env.BC_TEST_DB || 'bc_test_may_cu_ui', PYTHONDONTWRITEBYTECODE: '1', ...them };
    ['BC_OLD_PUBLIC', 'BC_OLD_APP', 'BC_TEST_TX'].forEach((k) => delete e[k]);
    return e;
};
/** Chép app ra thư mục tạm rồi mở máy chủ (vai quản trị) trên đó, cổng tự chọn → { goc: địa chỉ, app: thư mục }. */
async function moMayChu(ten, them = {}) {
    const app = path.join(TAM, ten);
    fs.cpSync(path.join(GOC, 'bc'), path.join(app, 'bc'), { recursive: true, filter: (t) => !t.includes('__pycache__') });
    const p = spawn('python3', ['-B', 'server.py', '0'], { cwd: HERE, env: moiTruong({ BC_APP_ROOT: app, BC_UI_USER: 'Administrator', BC_UI_3D: '1', BC_UI_KHONG_MAP: '1', ...them }), stdio: ['ignore', 'pipe', 'pipe'] });
    mayChu.push(p);
    const goc = await new Promise((ok, hong) => {
        let ra = '', loi = '';
        p.stderr.on('data', (x) => { loi = (loi + x).slice(-2000); });
        p.stdout.on('data', (x) => { ra += x; const m = /http:\/\/127\.0\.0\.1:\d+/.exec(ra); if (m) ok(m[0]); });
        p.on('exit', (ma) => hong(new Error(`máy chủ ${ten} dừng (mã ${ma}): ${loi || ra}`)));
    });
    return { goc, app };
}
process.on('exit', () => { mayChu.forEach((p) => p.kill()); fs.rmSync(TAM, { recursive: true, force: true }); });
['SIGINT', 'SIGTERM'].forEach((s) => process.on(s, () => process.exit(1)));

// ─── Safari cũ ───────────────────────────────────────────────────────────────
/** CSS như Safari dưới 14.5 đọc: khối @supports nào dành cho máy cũ thì có hiệu lực, cho máy mới thì không; khai báo nó không hiểu thì bỏ. */
const cssCu = (s) => s.replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/@supports (not )?\((?:margin-inline: 0|overflow-wrap: anywhere|width: 1cqi)\)/g, (_, khong) => `@supports (color: ${khong ? 'red' : 'khong-co'})`)
    .replace(/(?<=[{;]\s*)(?:inset(?:-inline|-block)?\s*:[^;}]*|overflow-wrap:\s*anywhere|scroll-margin-top\s*:[^;}]*|[\w-]+\s*:[^;{}]*\d(?:[dsl]v[hw]|cq(?:w|h|i|b|min|max))\b[^;}]*);?/g, '');
/** gap của khung flex coi như không có: ghi lại khe định đặt rồi gỡ. Trả các cặp ô liền nhau còn dính nhau. */
const doKhe = () => {
    const ds = [...document.querySelectorAll('body *')].filter((e) => /flex/.test(getComputedStyle(e).display)).map((e) => {
        const s = getComputedStyle(e), cot = /column/.test(s.flexDirection);
        return { e, cot, khe: parseFloat(cot ? s.rowGap : s.columnGap) || 0, dong: parseFloat(s.rowGap) || 0 };
    });
    ds.forEach(({ e }) => { e.style.setProperty('row-gap', '0', 'important'); e.style.setProperty('column-gap', '0', 'important'); });
    const hop = (n) => { if (n.nodeType === 1) return n.getBoundingClientRect(); const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect(); };
    const hien = (n) => (n.nodeType === 3 ? n.data.trim() : n.nodeType === 1 && getComputedStyle(n).display !== 'none' && !/absolute|fixed/.test(getComputedStyle(n).position));
    const ten = (n) => (n.nodeType === 3 ? `"${n.data.trim().slice(0, 14)}"` : `${n.tagName.toLowerCase()}.${n.className}`);
    const dinh = new Set();
    let cap = 0;
    ds.filter((x) => x.khe >= 4 && x.e.getClientRects().length).forEach(({ e, cot, dong }) => {
        const con = [...e.childNodes].filter(hien).map((n) => [n, hop(n)]).filter(([, r]) => r.width && r.height);
        for (let i = 1; i < con.length; i++) {
            const [a, x] = con[i - 1], [b, y] = con[i], ngang = !cot && y.top < x.bottom - 1 && y.left >= x.left;
            if (!cot && !ngang && dong < 4) continue;   // đã xuống dòng, mà khung này không đặt khe giữa hai dòng
            cap++;
            if ((ngang ? y.left - x.right : y.top - x.bottom) < 3) dinh.add(`.${e.className || `(trong .${e.parentElement.className})`}: ${ten(a)} | ${ten(b)}`);
        }
    });
    const app = document.querySelector('.bc-app');   // khung này overflow-x: hidden: phần tràn bị cắt mất, trang không dài ra nên đo ở trang là không thấy
    return { dinh: [...dinh], cap, tran: app.scrollWidth - app.clientWidth };
};

let trinhDuyet;
const NGOAI = /^https?:\/\/(?!127\.0\.0\.1[:/])/;
const LANH_DAO = Array.from({ length: 3 }, (_, i) => ({ user: `ld${i}@thu.local`, full_name: `Người thử ${i}`, enabled: 1, is_admin: false, links: [] }));
const CDN = new Map();
/** Tệp thật ở CDN: tải một lần cho cả lượt, CDN từ chối thì thử lại. */
const layCdn = (url) => {
    if (!CDN.has(url)) CDN.set(url, (async () => {
        const c = await request.newContext();
        for (let i = 0; ; i++) {
            const t = await c.get(url, { timeout: 20000 }).catch((e) => e);
            if (t.ok?.()) return { contentType: 'text/javascript', body: await t.body() };
            if (i > 4) throw new Error(`không tải được ${url}: ${t.message || t.status()}`);
            await nghi(500);
        }
    })());
    return CDN.get(url);
};
/** Mở một trang. cu: đọc CSS như Safari dưới 14.5; truoc(page): làm trước khi mở. Biểu tượng (phông ở ngoài, không tải) thay bằng ô vuông 1em. */
async function mo(goc, duong, { rong = 390, cao = 664, cu = true, truoc, cho = true } = {}) {
    const ctx = await trinhDuyet.newContext({ viewport: { width: rong, height: cao }, isMobile: true, hasTouch: true });
    ctx.setDefaultTimeout(20000);
    const M = { ctx, page: await ctx.newPage(), loi: [], tep: [] };
    M.page.on('pageerror', (e) => M.loi.push(`lỗi JS: ${e.message}`));
    M.page.on('request', (r) => { if (/\/(bc-)?assets\//.test(r.url())) M.tep.push(r.url().slice(goc.length)); });
    await ctx.route(NGOAI, (r) => r.fulfill({ status: 200, contentType: r.request().resourceType() === 'stylesheet' ? 'text/css' : 'text/javascript',
        body: r.request().url().includes('font-awesome') ? 'i[class^="fa"]{display:inline-block;width:1em;height:1em}' : '' }));
    // bc/api/share.py cần frappe.rate_limiter, máy chủ thử không có: trả lời thay, đúng dạng của nó
    await ctx.route(/bc\.api\.share\.(list_leaders|issue_link)/, (r) => r.fulfill({ json: { message: r.request().url().includes('issue_link')
        ? { user: LANH_DAO[0].user, url: 'https://thu.local/bc?k=khoa-thu-khong-co-that' } : { leaders: LANH_DAO } } }));
    if (cu) await ctx.route(/\.css(\?|$)/, async (r) => {
        if (NGOAI.test(r.request().url())) { await r.fallback(); return; }
        try {
            const t = await r.fetch();
            await r.fulfill({ response: t, body: cssCu(await t.text()) });
        } catch (e) { if (!M.dong) throw e; }   // trang đóng khi khung 3D còn đang tải
    });
    if (truoc) await truoc(M.page);
    await M.page.goto(goc + duong);
    if (cho) await xong(M);
    return M;
}
async function xong(M) {
    await M.page.waitForFunction(() => /^(Hoàn thành|Lỗi)/.test(document.getElementById('bc-header-status')?.textContent));
    await nghi(250);
}
async function dong(M, nhan) {
    kiem(`${nhan}: không lỗi JS`, !M.loi.length, M.loi.join(' | '));
    await bo(M);
}
async function bo(M) { M.dong = true; await M.ctx.close(); }

// ─── noi ─────────────────────────────────────────────────────────────────────
/** Tấm nổi phủ kín màn hình; bảng nằm trọn trong màn, sát đáy; ô nào trong `chon` không bị cuộn khuất thì chạm trúng chính nó. */
const xemNoi = (chon) => {
    const hop = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); };
    const nen = document.getElementById('bc-modal-mount'), bang = nen.querySelector('.bc-modal-content');
    if (!bang) return { loi: 'không có bảng nào' };
    const [l, t, r, b] = hop(bang), W = innerWidth, H = innerHeight, J = JSON.stringify;
    const cham = [...nen.querySelectorAll(chon)].map((e) => [e, hop(e)]).filter(([, o]) => (o[1] + o[3]) / 2 > t && (o[1] + o[3]) / 2 < b);
    const truot = cham.filter(([e, o]) => !e.contains(document.elementFromPoint((o[0] + o[2]) / 2, (o[1] + o[3]) / 2))).map(([e]) => e.textContent.trim().slice(0, 20) || e.className);
    return { nen: J(hop(nen)) === J([0, 0, W, H]), trong: l >= 0 && t >= 0 && r <= W && b <= H && b >= H - 1 && r - l > W * 0.7 && b - t > 80, cham: cham.length, truot, hop: { nen: hop(nen), bang: [l, t, r, b] } };
};
const DONG = '.bc-modal-close', noiDung = (k, it) => !k.loi && k.nen && k.trong && k.cham >= it && !k.truot.length;
async function nhomNoi({ goc }, rong, cao) {
    const tag = `[iOS 13 – 14.4, ${rong} × ${cao}]`, M = await mo(goc, '/bc#/tong-quan', { rong, cao }), { page } = M;
    const coBang = (co2) => page.waitForFunction((x) => !!document.querySelector('.bc-modal-content') === x, co2, { timeout: 5000 }).then(() => nghi(300)).then(() => true, () => false);
    const bam = (chon) => page.click(chon, { timeout: 3000 }).then(() => true, (e) => e.message.split('\n').slice(0, 3).join(' '));
    kiem(`${tag} nền của trang phủ kín màn hình`, J(await page.evaluate(() => { const s = getComputedStyle(document.querySelector('#bc-app'), '::before'); return [parseFloat(s.width), parseFloat(s.height)]; })) === J([rong, cao]));
    await bam('#bc-nav-more');
    await coBang(true);
    let k = await page.evaluate(xemNoi, `${DONG}, .bc-menu-tile`);
    kiem(`${tag} bấm "Thêm": bảng các báo cáo nằm trọn trong màn hình, ô nào đang thấy cũng chạm được`, noiDung(k, 7), J(k));
    k = [await bam(DONG), await coBang(false)];
    kiem(`${tag} … bấm × thì đóng`, J(k) === '[true,true]', J(k));
    await bam('#bc-nav-more');
    await coBang(true);
    k = [await bam('.bc-menu-tile[href="#/thang"]'), await coBang(false), await page.evaluate(() => location.hash)];
    kiem(`${tag} … bấm một ô thì sang màn đó và đóng bảng`, J(k) === '[true,true,"#/thang"]', J(k));
    await xong(M);
    await page.goto(`${goc}/bc#/sx-tet`);
    await xong(M);
    await page.evaluate(() => document.querySelector('#sx-cal [data-cal-date]').click());
    await page.waitForSelector('.bc-modal-body .bc-scroll-btns .bc-btn').then(() => nghi(300), () => {});
    k = await page.evaluate(xemNoi, `${DONG}, .bc-scroll-btns .bc-btn`);
    kiem(`${tag} hộp thoại một ngày sản xuất nằm trọn trong màn hình, chạm được`, noiDung(k, 3), J(k));
    await page.touchscreen.tap(rong / 2, 12);
    kiem(`${tag} … chạm phần nền phía trên thì đóng`, await coBang(false));
    // Trang Chia sẻ: danh sách, cấp link, hộp thoại mã QR
    await page.goto(`${goc}/bc#/chia-se`);
    await page.waitForSelector('[data-issue]');
    page.once('dialog', (d) => d.accept('Máy thử'));
    await bam('[data-issue]');
    await coBang(true);
    k = [await page.evaluate(xemNoi, DONG)];
    await page.evaluate(() => document.getElementById('cs-dl')?.scrollIntoView({ block: 'end' }));   // màn thấp: hai nút nằm dưới mã QR, phải cuộn
    k.push(await page.evaluate(xemNoi, '#cs-copy, #cs-dl'));
    const url = await page.textContent('#cs-url').catch(() => '');
    kiem(`${tag} Chia sẻ: cấp link thì hộp thoại có link, nằm trọn trong màn hình, chạm được`, noiDung(k[0], 1) && noiDung(k[1], 2) && url.includes('khoa-thu-khong-co-that'), J([k, url]));
    await dong(M, tag);
}

// ─── khe ─────────────────────────────────────────────────────────────────────
async function nhomKhe({ goc }) {
    const tag = '[iOS 13 – 14.4]', M0 = await mo(goc, '/bc#/tong-quan');
    await M0.page.click('#bc-nav-more');
    const man = await M0.page.$$eval('.bc-menu-tile[href]', (l) => l.map((a) => a.getAttribute('href').slice(1))), dinh = {}, tran = {};
    let cap = 0;
    const ghi = (r, k) => { cap += k.cap; if (k.dinh.length) dinh[r] = k.dinh; if (k.tran > 0) tran[r] = k.tran; };
    ghi('bảng Thêm', await M0.page.evaluate(doKhe));
    await dong(M0, `${tag} bảng Thêm`);
    const cho = [390, 320, 1024].flatMap((rong) => [...man, '/hoi-dap'].map((r) => [r, rong]));
    await Promise.all([0, 1, 2].map(async (i) => {
        for (let v = cho.shift(); v; v = cho.shift()) {
            const [r, rong] = v, M = await mo(goc, `/bc#${r}`, { rong });
            ghi(`${r} @${rong}`, await M.page.evaluate(doKhe));
            if (M.loi.length) kiem(`${tag} ${r} @${rong}: không lỗi JS`, false, M.loi.join(' | '));
            await bo(M);
        }
        return i;
    }));
    kiem(`${tag} ${man.length + 1} màn × ba cỡ máy, ${cap} cặp ô liền nhau: không cặp nào dính nhau`, man.length >= 25 && cap > 1500 && !Object.keys(dinh).length, J([man.length, cap, dinh]));
    kiem(`${tag} … không màn nào tràn ngang`, !Object.keys(tran).length, J(tran));
}

// ─── capnhat ─────────────────────────────────────────────────────────────────
// Không chặn đường nào: Playwright mà chặn là tắt luôn bộ nhớ đệm HTTP, thứ đang cần thử. Địa chỉ ngoài 127.0.0.1 bị trình duyệt từ chối ngay.
async function nhomCapNhat() {
    const { goc, app } = await moMayChu('cap-nhat'), tag = '[không có import map]', P = (...x) => path.join(app, 'bc', ...x);
    const b = await chromium.launch({ args: ['--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1'] });
    const ctx = await b.newContext({ viewport: { width: 390, height: 664 }, isMobile: true, hasTouch: true });
    ctx.setDefaultTimeout(20000);
    const moTab = async (duong) => {
        const M = { page: await ctx.newPage(), loi: [], tep: [] };
        M.page.on('pageerror', (e) => M.loi.push(`lỗi JS: ${e.message}`));
        M.page.on('response', (r) => { if (/\.(js|css)(\?|$)/.test(r.url()) && r.url().startsWith(goc)) M.tep.push([r.url().slice(goc.length), r.headers()['cache-control']]); });
        await M.page.goto(goc + duong);
        await xong(M);
        return M;
    };
    /** Trang đang chạy bản nào: dấu bản, các tệp đã tự ghi tên (cập nhật() bên dưới gắn vào), CSS, băng đỏ báo lệch bản. */
    const ban = (M) => M.page.evaluate(() => ({ dau: window.BC?.build, moi: [...new Set(window.__moi || [])].sort(), css: getComputedStyle(document.documentElement).getPropertyValue('--ban-moi').trim(),
        chu: window.__chuMoi || '', loi: /Lỗi tải trang|does not provide/.test(document.getElementById('bc-view').textContent) }));
    const taiLai = (M) => M.page.evaluate(() => performance.getEntriesByType('resource').filter((x) => /\/(bc-)?assets\/.+\.(js|css)/.test(x.name) && x.transferSize > 0).map((x) => new URL(x.name).pathname));
    const sua = (tep, ham) => { const t = P(...tep.split('/')); fs.writeFileSync(t, ham(fs.readFileSync(t, 'utf8'))); };

    const A = await moTab('/bc#/tong-quan'), banA = (await ban(A)).dau;   // tab này để mở suốt lần cập nhật
    kiem(`${tag} trình duyệt thử đúng là không hiểu import map; cổng vẫn mở được`, !!banA && !A.loi.length && !await A.page.$('script[type="importmap"]'), J([banA, A.loi]));
    kiem(`${tag} mọi tệp của cổng ở cùng một địa chỉ mang phiên bản`, A.tep.length > 12 && new Set(A.tep.map(([u]) => /^\/bc-assets\/([0-9a-f]{12})\//.exec(u)?.[1])).size === 1
        && A.tep.every(([u]) => u.startsWith('/bc-assets/')), J(A.tep.map(([u]) => u).slice(0, 6)));
    let N = await moTab('/bc#/tong-quan');
    let lai = await taiLai(N);
    kiem(`${tag} chưa cập nhật gì, mở lại: không tải lại tệp nào`, !lai.length && N.tep.length > 12, J(lai));
    await N.page.close();

    // Bản mới: màn Tổng quan dùng một thứ lib/ vừa có thêm (bản cũ của lib/ mà còn nằm trong máy thì trang hỏng ngay)
    const TEP = ['lib/api.js', 'lib/format.js', 'lib/loi.js', 'lib/router.js', 'components/stat-card.js', 'components/toast.js', 'views/tong-quan.js', 'views/tinh-thanh.js'];
    TEP.forEach((t) => sua(`public/bc/${t}`, (s) => `${s}\n(window.__moi = window.__moi || []).push('${t}');\n`));
    sua('public/bc/lib/format.js', (s) => `${s}export const CHU_MOI = 'chữ của bản mới';\n`);
    sua('public/bc/views/tong-quan.js', (s) => `import { CHU_MOI } from '../lib/format.js';\n${s}window.__chuMoi = CHU_MOI;\n`);
    sua('public/bc/shell.css', (s) => `${s}\n:root { --ban-moi: 1; }\n`);
    const MOI = 'bc-ban-moi';
    sua('public/bc/shell.js', (s) => s.replace(/const BUILD = '[^']+'/, `const BUILD = '${MOI}'`));
    sua('www/bc.py', (s) => s.replace(/SHELL_BUILD = "[^"]+"/, `SHELL_BUILD = "${MOI}"`));

    N = await moTab('/bc#/tong-quan');
    let k = await ban(N);
    const CAN = TEP.filter((t) => t !== 'views/tinh-thanh.js').sort();
    kiem(`${tag} cập nhật xong, lần mở ĐẦU: shell, lib/, components/, màn đang mở đều là bản mới`, k.dau === MOI && J(k.moi) === J(CAN) && k.chu === 'chữ của bản mới' && !k.loi && !N.loi.length, J([k, N.loi]));
    kiem(`${tag} … cả CSS`, k.css === '1', J(k));
    await N.page.waitForTimeout(3200);
    kiem(`${tag} … không có băng đỏ báo đang chạy bản cũ`, !/bản CŨ|quá cũ/.test(await N.page.textContent('body > div:last-of-type')) && !await N.page.evaluate(() => [...document.body.children].some((x) => x.style.zIndex === '99999')));
    await N.page.close();

    // Tab mở từ trước: sang một màn chưa mở bao giờ
    A.tep.length = 0;
    await A.page.evaluate(() => { document.getElementById('bc-header-status').textContent = ''; location.hash = '#/tinh-thanh'; });
    await xong(A);
    k = await ban(A);
    kiem(`${tag} tab mở từ trước lần cập nhật: sang màn chưa mở bao giờ vẫn chạy, tệp của màn đó là bản mới`, k.dau === banA && J(k.moi) === J(['views/tinh-thanh.js']) && !k.loi && !A.loi.length
        && !!await A.page.$('#bc-view .bc-view-banner'), J([k, A.loi]));
    kiem(`${tag} … tệp đó không bị giữ lại dưới địa chỉ của phiên bản cũ`, A.tep.some(([u]) => u.includes('views/tinh-thanh.js')) && A.tep.every(([, c]) => c === 'no-cache'), J(A.tep));
    N = await moTab('/bc#/tinh-thanh');
    lai = await taiLai(N);
    k = await ban(N);
    kiem(`${tag} mở lại lần nữa: vẫn bản mới, chỉ tải tệp của màn vừa mở lần đầu`, k.dau === MOI && !N.loi.length && lai.length > 0 && lai.every((u) => /\/(views|components|lib)\//.test(u)) && !lai.some((u) => /shell\.|lib\/(api|format|router)\.js/.test(u)), J([k, lai]));
    await b.close();
}

// ─── bieudo ──────────────────────────────────────────────────────────────────
/** Thư viện đời mấy; màn có báo hỏng không; từng biểu đồ: [id, số dãy số, số nhãn, đã hiện hình chưa (tâm một cột / miếng / điểm có màu đặc)]. */
const xemBieuDo = () => ({
    doi: parseInt(window.Chart?.version, 10) || 0, hong: /Không tải được biểu đồ/.test(document.getElementById('bc-view').textContent),
    ds: [...document.querySelectorAll('#bc-view canvas')].map((c) => {
        const x = window.Chart?.getChart(c), ti = x?.currentDevicePixelRatio, g = c.getContext('2d');
        return x ? [c.id, x.data.datasets.length, x.data.labels.length, x.getSortedVisibleDatasetMetas().some((m) => m.data.some((e) => {
            const p = e.getCenterPoint();
            return g.getImageData(Math.round(p.x * ti), Math.round(p.y * ti), 1, 1).data[3] > 100;
        }))] : [c.id, 'trống'];
    }),
});
async function nhomBieuDo({ goc }) {
    const tag = '[iOS 13.4 – 14.4]', MAN = ['tong-quan', 'ngay', 'thang', 'van-chuyen', 'cong-no', 'nhan-su', 'thoi-gian-thuc'], kq = { cu: {}, moi: {} };
    const cho = MAN.flatMap((m) => [[m, 'cu'], [m, 'moi']]);
    await Promise.all([0, 1].map(async () => {
        for (let v = cho.shift(); v; v = cho.shift()) {
            const [m, may] = v, xin = [], hongTai = [];
            let roi = false;
            const M = await mo(goc, `/bc#/${m}`, { cu: may === 'cu', truoc: (p) => p.route(/chart\.js@|chartjs-plugin/, async (r) => {
                const u = r.request().url();
                xin.push(u);
                // Safari dưới 14.5 gặp thuộc tính lớp của bản 4: tệp tải xong, báo lỗi cú pháp, không chạy dòng nào
                const t = may === 'cu' && /chart\.js@4/.test(u) ? { contentType: 'text/javascript', body: 'class A { static x = }' } : await layCdn(u).catch((e) => { hongTai.push(e.message); });
                await (t ? r.fulfill(t) : r.abort()).catch((e) => { if (!roi) throw e; });
            }) });
            const xem = () => M.page.evaluate(xemBieuDo);
            let k = await xem();
            for (const t0 = Date.now(); Date.now() - t0 < 10000 && !k.hong && !(k.ds.length && k.ds.every((x) => x[3])); k = await xem()) await nghi(150);
            kq[may][m] = { ...k, xin3: xin.some((u) => /chart\.js@3/.test(u)), loi: [...hongTai, ...M.loi.filter((x) => may === 'moi' || !/Unexpected token/.test(x))] };
            roi = true;
            await bo(M);
        }
    }));
    const so = Object.values(kq.moi).reduce((t, k) => t + k.ds.length, 0), sai = (may, ham) => MAN.filter((m) => !ham(kq[may][m], m)).map((m) => [m, kq[may][m], kq.moi[m].ds]);
    let x = sai('moi', (k) => k.doi === 4 && !k.xin3 && !k.hong && !k.loi.length && k.ds.length && k.ds.every((c) => c[3]));
    kiem(`${tag} máy mới: ${so} biểu đồ ở ${MAN.length} màn vẽ bằng Chart.js 4, không tải thêm bản 3`, so >= 10 && !x.length, J(x));
    x = sai('cu', (k, m) => k.doi === 3 && !k.hong && !k.loi.length && J(k.ds) === J(kq.moi[m].ds));
    kiem(`${tag} máy không đọc được Chart.js 4: chừng đó biểu đồ vẫn vẽ ra bằng bản 3, đủ dãy số`, !x.length, J(x));
}

// ─── 3d ──────────────────────────────────────────────────────────────────────
async function nhom3D({ goc }) {
    const tag = '[xưởng 3D]';
    /** Khung vẽ có hình thật: đếm màu trên ảnh chụp (nền trơn thì chỉ một hai màu). */
    const demMau = async (page, khung) => {
        const anh = (await khung.screenshot()).toString('base64');
        return page.evaluate(async (d) => {
            const im = new Image();
            im.src = `data:image/png;base64,${d}`;
            await im.decode();
            const c = Object.assign(document.createElement('canvas'), { width: im.width, height: im.height }).getContext('2d');
            c.drawImage(im, 0, 0);
            const px = c.getImageData(0, 0, im.width, im.height).data, mau = new Set();
            for (let i = 0; i < px.length; i += 16) mau.add((px[i] >> 4) << 8 | (px[i + 1] >> 4) << 4 | px[i + 2] >> 4);
            return mau.size;
        }, anh);
    };
    const M = await mo(goc, '/bc_xuong', { cho: false, truoc: (p) => p.addInitScript(() => { delete CanvasRenderingContext2D.prototype.roundRect; }) });
    await M.page.waitForFunction(() => window.__RVHG && !document.querySelector('#loading:not([hidden])')?.getClientRects().length, null, { timeout: 40000 }).catch(() => {});
    const k = await M.page.evaluate(() => { const c = document.querySelector('#canvas-wrap canvas')?.getBoundingClientRect();
        return { api: !!window.__RVHG, phong: window.__RVHG?.rooms?.length || Object.keys(window.__RVHG?.rooms || {}).length, rong: c?.width, cao: c?.height }; });
    kiem(`${tag} iOS 15 (không import map, dvh, roundRect): dựng xong cảnh, khung vẽ phủ màn hình`, k.api && k.phong > 5 && k.rong === 390 && k.cao === 664, J([k, M.loi]));
    kiem(`${tag} … có hình thật`, k.api && await demMau(M.page, await M.page.$('#canvas-wrap canvas')) > 25);
    kiem(`${tag} … mọi tệp ở địa chỉ mang phiên bản`, M.tep.length >= 9 && M.tep.every((u) => /^\/bc-assets\/[0-9a-f]{12}\/xuong3d\//.test(u)), J(M.tep));
    await dong(M, tag);
    const T = await mo(goc, '/bc#/thoi-gian-thuc'), khung = await T.page.waitForSelector('#lv-3d');
    await khung.scrollIntoViewIfNeeded();
    const f = await khung.contentFrame();
    kiem(`${tag} nằm trong màn Thời gian thực cũng dựng xong`, await f.waitForFunction(() => !!window.__RVHG, null, { timeout: 40000 }).then(() => true, () => false), J(T.loi));
    await dong(T, `${tag} trong Thời gian thực`);
    const K = await mo(goc, '/bc_xuong', { cho: false, truoc: (p) => p.addInitScript(() => { const g = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function (t, ...a) { return /^webgl/.test(t) ? null : g.call(this, t, ...a); }; }) });
    const noi = await K.page.waitForFunction(() => { const e = document.getElementById('loading'), r = e?.getBoundingClientRect(); return /chưa xem được sơ đồ 3D/.test(e?.textContent) && r.left >= 0 && r.right <= innerWidth && e.textContent; }, null, { timeout: 15000 })
        .then((h) => h.jsonValue(), () => '');
    kiem(`${tag} máy không có WebGL2 (iOS dưới 15): nói rõ cần máy nào`, /iOS 15 trở lên/.test(noi), J([noi, await K.page.textContent('#loading').catch(() => '')]));
    await bo(K);
}

// ─── thay ────────────────────────────────────────────────────────────────────
async function nhomThay({ goc }) {
    const tag = '[Safari cũ]';
    /** Safari dưới 14.5: không có thuộc tính scrollMarginTop; dưới 15.5: focus() không đọc tuỳ chọn. */
    const gia = (p) => p.addInitScript(() => {
        const that = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'style');
        Object.defineProperty(HTMLElement.prototype, 'style', { ...that, get() { const o = that.get.call(this); return this !== document.documentElement ? o
            : new Proxy(o, { has: (x, t) => t !== 'scrollMarginTop' && t in x, get: (x, t) => (typeof x[t] === 'function' ? x[t].bind(x) : x[t]), set: (x, t, v) => { x[t] = v; return true; } }); } });
        const g = HTMLElement.prototype.focus;
        HTMLElement.prototype.focus = function () { g.call(this); };
    });
    const M = await mo(goc, '/bc#/cong-no', { truoc: gia });
    await M.page.click('#cn-toi');
    await nghi(200);
    const [dau, thanh] = await M.page.evaluate(() => [document.getElementById('cn-khach').getBoundingClientRect().top, document.querySelector('.bc-header').getBoundingClientRect().bottom]);
    kiem(`${tag} "Xem từng khách ↓": đầu khối nằm dưới thanh tiêu đề, còn chỗ cho tiêu đề của khối`, dau >= thanh + 30 && dau <= thanh + 60, J([dau, thanh]));
    const cuon = await M.page.evaluate(() => { const nut = document.getElementById('cn-toi'); nut.blur(); window.scrollTo(0, 900); const y = [scrollY]; nut.focus({ preventScroll: true }); y.push(scrollY); nut.blur(); nut.focus(); y.push(scrollY); return y; });
    kiem(`${tag} focus({ preventScroll: true }) không kéo trang; focus() thường thì vẫn kéo`, cuon[0] > 500 && cuon[1] === cuon[0] && cuon[2] < cuon[0], J(cuon));
    await dong(M, tag);
}

// ─── quacu ───────────────────────────────────────────────────────────────────
async function nhomQuaCu({ goc }) {
    /** Trình duyệt không đọc được shell.js. khongHieu: vì chưa có ?. và ??; không thì vì tệp hỏng / bản cũ. */
    const bang = async (khongHieu) => {
        const M = await mo(goc, '/bc', { cho: false, truoc: async (p) => {
            await p.clock.install();
            await p.route(/\/shell\.js/, (r) => r.fulfill({ contentType: 'text/javascript', body: 'let x = ;' }));
            if (khongHieu) await p.addInitScript(() => { const F = window.Function; window.Function = function (...a) { if (/\?\.|\?\?/.test(a.join())) throw new SyntaxError('Unexpected token'); return new F(...a); }; });
        } });
        await M.page.clock.runFor(4000);
        const chu = await M.page.evaluate(() => [...document.body.children].filter((x) => x.style.zIndex === '99999').map((x) => x.textContent).join());
        await bo(M);
        return chu;
    };
    const [cu, thuong] = [await bang(true), await bang(false)];
    kiem('[iOS dưới 13.4] băng đỏ nói máy quá cũ và cần bản nào, không bảo xoá cache', /quá cũ/.test(cu) && /iOS 13\.4 trở lên/.test(cu) && !/cache/i.test(cu), cu);
    kiem('… máy đọc được mã mà shell không chạy thì vẫn là câu về bản cũ do cache', /bản CŨ do cache/.test(thuong) && !/quá cũ/.test(thuong), thuong);
}

// ─── Chạy ────────────────────────────────────────────────────────────────────
const gieo = spawnSync('python3', ['-B', 'extract_cf.py'], { cwd: HERE, env: moiTruong({}), encoding: 'utf8' });
const g2 = gieo.status ? gieo : spawnSync('python3', ['-B', 'seed_ui2.py'], { cwd: HERE, env: moiTruong({}), encoding: 'utf8' });
if (g2.status) { console.log(`  ✗ nạp dữ liệu mẫu: ${(g2.stderr || g2.stdout || '').slice(-1500)}`); process.exit(1); }
trinhDuyet = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
try {
    const nhom = [];
    if (co('noi', 'khe', 'bieudo', '3d', 'thay', 'quacu')) {
        const S = await moMayChu('chung');
        if (co('noi')) nhom.push(['noi', () => nhomNoi(S, 390, 664)], ['noi', () => nhomNoi(S, 320, 454)]);
        if (co('khe')) nhom.push(['khe', () => nhomKhe(S)]);
        if (co('bieudo')) nhom.push(['bieudo', () => nhomBieuDo(S)]);
        if (co('thay')) nhom.push(['thay', () => nhomThay(S)]);
        if (co('quacu')) nhom.push(['quacu', () => nhomQuaCu(S)]);
        if (co('3d')) nhom.push(['3d', () => nhom3D(S)]);
    }
    if (co('capnhat')) nhom.push(['capnhat', nhomCapNhat]);
    await Promise.all([0, 1, 2].map(async (i) => {
        for (let n = nhom.shift(); n; n = nhom.shift()) await n[1]().catch((e) => kiem(`nhóm ${n[0]} chạy hết`, false, e.stack));
        return i;
    }));
} finally { await trinhDuyet.close(); }
console.log(truot ? `TRƯỢT ${truot} phép (đạt ${dat})` : `ĐẠT ${dat} phép`);
process.exit(truot ? 1 : 0);

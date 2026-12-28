// Kiểm phần khung chung của MỌI màn /bc (danh sách màn lấy từ chính menu): chỗ cuộn khi chuyển màn, câu báo lỗi và nút đi kèm. Màn và API thật trên
// MariaDB (seed_ui2.py); chỗ nào cần chậm, cần lỗi thì chặn ở trình duyệt.
// node ui_khung.mjs <viewerBase> <adminBase>
//   KHUNG_NHOM=man,cham,giu,doc,muc,nho,chon,bang,loi,nut,rieng,hinh — chỉ chạy các nhóm đó (dùng khi thử phá).
//   KHUNG_MAN=/ton-kho,/kiem-ke — nhóm chon, bang chỉ xét các màn đó (run_all.sh dùng để xét màn có số trên các bộ dữ liệu mẫu khác)
//   man   mỗi màn × 1366 / 390 px: cuộn xuống, bấm menu sang màn kế → từ đầu trang ngay từ lúc bấm; Quay lại, Tiến → đúng chỗ, đúng khối đang nhìn
//   cham  máy chủ trả lời chậm: giữ chỗ và báo đang tải; tự cuộn trong lúc chờ; bỏ đi giữa chừng; khối ở trên về sau cùng; màn cũ về muộn; lời gọi treo
//   giu   Làm mới, F5, đổi tham số, chọn ngày rồi đi và về, lỗi rồi thử lại, tab nền, trang còn trôi theo đà vuốt, trình duyệt chặn bộ nhớ
//   doc   khối đang đọc đứng yên trên màn hình: khối khác về muộn, phần phía trên ngắn đi, nhích trang hay xoay điện thoại trong lúc chờ; sổ nhớ chỗ đầy
//   muc   một màn mở nhiều lần: mỗi mục lịch sử một chỗ; bấm liền hai màn; hộp thoại đang mở; màn có sau lần cập nhật; hai màn công nợ vẫn giữ chỗ riêng
//   nho   nhớ lựa chọn theo mục lịch sử: một màn mở nhiều lần, rời đi ngay sau khi gõ, bấm liền hai màn, bấm lại đúng màn đang xem, Safari không cho ghi
//   chon  mỗi màn: đổi mọi ô chọn, thẻ con, ô tìm, tháng của lịch, mở chi tiết một dòng rồi đi và về, Làm mới, F5 → y như lúc rời
//   bang  mỗi màn: đổi cột sắp xếp, sang trang ở mọi bảng rồi đi và về, Làm mới, F5 → y như lúc rời; mở từ menu thì như mới
//   loi   mỗi màn × mỗi kiểu lỗi (hết phiên, mất mạng, máy chủ bận, máy chủ chưa cập nhật xong, câu do app soạn): đúng câu, đúng nút;
//         mỗi màn: lượt tải trước về sau cùng và hỏng thì không đụng tới số đang hiện
//   nut   mỗi màn: bấm Thử lại, bấm Tải lại trang → hiện đủ như lúc không lỗi; thư viện biểu đồ, bản đồ, tệp của màn không tải được
//   rieng chỗ có nút Thử lại của riêng nó (tháng đang chọn, một khối, hộp thoại), màn tự làm mới, câu báo nổi, lỗi do lib/api.js bản cũ ném ra
//   hinh  320 / 390 / 1366 px: bảng trong lưới chia hai vuốt ngang tới được cột cuối; công tắc dưới luật ô checkbox của Frappe (server.py); tiêu điểm
//         bàn phím vào hộp thoại lúc mở, về nút đã bấm lúc đóng. iPad nằm ngang: hai bảng Đội xe ở Vận chuyển thấy đủ cột
import { createRequire } from 'module';
const { chromium } = createRequire(import.meta.url)('playwright');

const [nguoiXem = 'http://127.0.0.1:8124', quanTri = 'http://127.0.0.1:8126'] = process.argv.slice(2);
const CHON = new Set((process.env.KHUNG_NHOM || '').split(',').map((x) => x.trim()).filter(Boolean)), CHI_MAN = (process.env.KHUNG_MAN || '').split(',').filter(Boolean);
const nghi = (ms) => new Promise((r) => { setTimeout(r, ms); });
const J = (x) => JSON.stringify(x);
let truot = 0, dat = 0;
function kiem(nhan, ok, chiTiet = '') {
    if (ok) { dat++; console.log(`  ✓ ${nhan}`); } else { truot++; console.log(`  ✗ ${nhan} ${String(chiTiet).slice(0, 700)}`); }
    return ok;
}

// ─── Trình duyệt ─────────────────────────────────────────────────────────────
const trinhDuyet = await chromium.launch();
// Máy chủ thử chỉ có một luồng: mọi lời gọi tới nó đi qua đây, xếp hàng từng hai cái một. Tệp tĩnh chỉ tải một lần cho cả bộ thử.
const choTai = [], TEP = new Map();
let dangTai = 0;
async function lay(route) {
    while (dangTai >= 2) await new Promise((r) => { choTai.push(r); });
    dangTai++;
    try {
        const r = await route.fetch({ timeout: 30000, maxRedirects: 0 });
        return { status: r.status(), headers: r.headers(), body: await r.body() };
    } finally { dangTai--; choTai.shift()?.(); }
}
const layTep = (route) => {
    const url = route.request().url();
    if (!TEP.has(url)) TEP.set(url, lay(route).catch(() => { TEP.delete(url); return null; }));
    return TEP.get(url);
};

/** bc/api/share.py cần frappe.rate_limiter, máy chủ thử không có: trả lời thay, đúng dạng của list_leaders. */
const LANH_DAO = Array.from({ length: 6 }, (_, i) => ({ user: `ld${i}@thu.local`, full_name: `Người thử ${i}`, mobile_no: null, enabled: i < 5 ? 1 : 0, is_admin: i === 0, last_active: null,
    links: i % 2 ? [{ link: `l${i}`, label: 'Máy thử', enabled: 1, created_on: '2026-10-01 08:00', last_login: null, login_count: 0 }] : [] }));

/** Mở một trang. M.tre: mỗi lời gọi API phải đợi thêm bao lâu: số mi-li-giây, hay hàm (tên method) → mi-li-giây hoặc Promise; M.hong(route, tên): tự trả lời thay máy chủ;
 *  M.chan: biểu thức, địa chỉ nào khớp thì không tải được. */
async function mo({ vai = 'qt', rong = 1366, cao = 620, duong = '#/tong-quan', truoc, doi = true } = {}) {
    const hep = rong < 768;
    const ctx = await trinhDuyet.newContext({ viewport: { width: rong, height: cao }, isMobile: hep, hasTouch: hep });
    ctx.setDefaultTimeout(20000);
    const M = { ctx, hep, loi: [], goi: [], doi: [], ban: 0, tre: 0, hong: null, chan: null, goc: vai === 'qt' ? quanTri : nguoiXem };
    await ctx.route('**/*', async (route) => {
        const url = route.request().url(), ten = /\/api\/method\/([\w.]+)/.exec(url)?.[1];
        try {
            if (M.chan?.test(url)) { await route.abort('internetdisconnected'); return; }
            if (ten) {
                const tre = typeof M.tre === 'function' ? M.tre(ten) : M.tre;
                if (tre) await (tre.then ? tre : nghi(tre));
                if (M.hong && await M.hong(route, ten)) return;
                await route.fulfill(ten === 'bc.api.share.list_leaders' ? { json: { message: { leaders: LANH_DAO } } } : await lay(route));
                return;
            }
            const r = url.startsWith(M.goc) && !/\/(bc-)?assets\//.test(url) ? await lay(route) : await layTep(route);
            await (r ? route.fulfill(r) : route.abort());
        } catch { await route.abort().catch(() => {}); }   // trang đã đóng hay đã rời đi
    });
    // __dau: chỗ cuộn ở khung hình đầu tiên sau mỗi lần đổi địa chỉ (người xem không được thấy màn mới ở giữa trang dù chỉ một chớp).
    // __chan: tin rời trang mà trình duyệt không báo; phải nghe trước app thì mới chặn được.
    // __truot: màn cũ đang trượt êm thì trình duyệt cộng thêm chừng này vào khung hình đầu của màn mới, đúng lúc màn đó vẽ thêm một thứ.
    await ctx.addInitScript(() => {
        window.addEventListener('hashchange', () => { if (window.__truot) requestAnimationFrame(() => {
            window.scrollBy(0, window.__truot);
            document.getElementById('bc-view').append(Object.assign(document.createElement('i'), { hidden: true }));
        }); });
        window.addEventListener('hashchange', () => requestAnimationFrame(() => { window.__dau = Math.round(window.scrollY); }));
        ['pagehide', 'visibilitychange'].forEach((t) => window.addEventListener(t, (e) => { if (window.__chan === t) e.stopImmediatePropagation(); }, true));
    });
    // iPhone không tự neo cuộn: phần phía trên dài ngắn đi thì trang trôi theo.
    if (hep) await ctx.addInitScript(() => document.addEventListener('DOMContentLoaded', () => {
        document.head.append(Object.assign(document.createElement('style'), { textContent: '* { overflow-anchor: none !important; }' }));
    }));
    const page = M.page = await ctx.newPage();
    page.on('pageerror', (e) => M.loi.push(`lỗi JS: ${e.message}`));
    const api = (r) => /\/api\/method\//.test(r.url());
    page.on('request', (r) => { if (api(r)) { M.ban++; M.goi.push(/method\/([\w.]+)/.exec(r.url())[1]);
        M.doi.push(Object.fromEntries(new URLSearchParams(r.postData() || ''))); } });
    ['requestfinished', 'requestfailed'].forEach((k) => page.on(k, (r) => { if (api(r)) M.ban--; }));
    if (truoc) await truoc(page);
    await page.goto(`${M.goc}/bc${duong}`);
    if (doi) await xong(M);
    return M;
}
const trang = (M, ham, ...a) => M.page.evaluate(ham, ...a);
/** Màn vẽ xong: đầu trang báo xong, không còn lời gọi nào (trừ `treo` lời gọi đang bị giữ lại), đã thả chỗ giữ, phông chữ đã về, chiều dài trang đứng yên. */
async function xong(M, treo = 0, han = 25000) {
    const t0 = Date.now();
    let cu = '', yen = 0;
    while (Date.now() - t0 < han) {
        const [tt, giu, dai] = await trang(M, () => [document.getElementById('bc-header-status')?.textContent || '',
            !!document.querySelector('.bc-giu-cho') || document.fonts.status !== 'loaded', document.documentElement.scrollHeight]).catch(() => ['', true, 0]);
        const nay = `${tt}|${dai}`;
        yen = /^(Hoàn thành|Lỗi)/.test(tt) && !giu && M.ban <= treo && nay === cu ? yen + 1 : 0;
        cu = nay;
        if (yen >= 3) return;
        await nghi(40);
    }
    throw new Error(`màn không yên: ${cu}, còn ${M.ban} lời gọi`);
}
const cho = (M) => trang(M, () => Math.round(window.scrollY));
/** Trước khi bấm Thử lại ở điểm `nut` (trống: nút đầu tiên của màn) thì ghi chỗ của thứ trước mắt: mép trên của khối có nút đó, hay chữ giữa màn hình khi
 *  khối đó ở ngoài. Gọi hàm trả về để biết nó đã dời đi bao nhiêu; null = không còn. */
async function neoChu(M, nut) {
    await trang(M, (o) => {
        const n = o ? document.elementFromPoint(...o) : document.querySelector('#bc-view [data-thu-lai]'), k = n.closest('#bc-view [id]') || document.getElementById('bc-view'), r = k.getBoundingClientRect(),
            trong = r.bottom > 0 && r.top < innerHeight, e = trong ? k : document.elementFromPoint(innerWidth / 2, innerHeight / 2);
        window.__chu = [e, trong && k.id, e.getBoundingClientRect().top];
    }, nut);
    return () => trang(M, () => { const [e, id, o] = window.__chu || [], x = id ? document.getElementById(id) : e; return x?.isConnected ? Math.round(x.getBoundingClientRect().top - o) : null; });
}
/** Đợi trang hết tự trượt êm (scrollIntoView smooth): đứng yên 15 khung hình liền. */
const hetTruot = (M) => trang(M, async () => { for (let y = -1, n = 0; n < 15; n = window.scrollY === y ? n + 1 : 0) { y = window.scrollY; await new Promise((r) => { requestAnimationFrame(r); }); } });
/** Cuộn tới chừng `phan` chiều dài trang → chỗ thật sự tới được. */
async function cuon(M, phan = 0.6) {
    const no = await trang(M, (p) => { window.scrollTo(0, Math.round((document.documentElement.scrollHeight - innerHeight) * p));
        return /^#\/(cong-no|phai-tra)/.test(location.hash); }, phan);
    await nghi(60);
    // Hai màn công nợ tự cất chỗ sau khi ngừng cuộn 0,2 giây, máy bận thì lâu hơn.
    if (no) await M.page.waitForFunction(() => (history.state?.bcCn?.y || 0) === Math.round(window.scrollY), null, { polling: 30, timeout: 5000 }).catch(() => {});
    return cho(M);
}
/** Các tiêu đề của màn và chỗ của chúng trên màn hình: hai lần giống nhau tức là người xem thấy đúng khối cũ ở đúng chỗ cũ. */
const canh = (M) => trang(M, () => [...document.querySelectorAll('#bc-view :is(.bc-view-banner-title, .bc-card-title, .bc-section-title, .bc-lv-title, th)')]
    .filter((e) => e.offsetParent).map((e) => [e.textContent.replace(/\s+/g, ' ').trim().slice(0, 40), Math.round(e.getBoundingClientRect().top)]));
const lechCanh = (a, b) => {
    if (a.length !== b.length) return `${a.length} tiêu đề ≠ ${b.length}`;
    const i = a.findIndex(([t, y], k) => t !== b[k][0] || Math.abs(y - b[k][1]) > 2);
    return i < 0 ? '' : `${J(a[i])} ≠ ${J(b[i])}`;
};
/** Phần phía trên dài ngắn khác lúc đọc (a) thì chỗ cuộn đổi mà chữ đang đọc vẫn phải ở nguyên trên màn hình: xét tiêu đề ngay trên giữa màn hình. */
const lechGiua = (a, b, cao = 620) => {
    const [t, y] = a.filter(([, v]) => v < cao / 2).slice(-1)[0] || a[0];
    return b.some(([t2, y2]) => t2 === t && Math.abs(y2 - y) <= 2) ? '' : `${J([t, y])}, nay ở ${J(b.filter(([t2]) => t2 === t).map(([, v]) => v))}`;
};
/** Khối đang đọc: [id, mép trên của nó cách mép trên màn hình bao nhiêu]. */
const khoiDoc = (M) => trang(M, () => { const o = (x) => Math.round(x.getBoundingClientRect().top), e = [...document.querySelectorAll('#bc-view [id]')].reverse().find((x) => x.offsetHeight && o(x) < innerHeight / 2);
    return [e.id, o(e)]; });
const oDau = (M, id) => trang(M, (i) => Math.round(document.getElementById(i)?.getBoundingClientRect().top ?? 1e6), id);
const gan = (a, b) => Math.abs(a - b) < 3;
/** Cuộn cho mép trên của khối đó cách mép trên màn hình `tren` px → chỗ cuộn. */
async function dua(M, id, tren) {
    await trang(M, ([i, v]) => window.scrollBy(0, document.getElementById(i).getBoundingClientRect().top - v), [id, tren]);
    await nghi(200);
    return cho(M);
}
/** Bấm một mục của menu như người dùng: thanh bên ở máy tính; thanh dưới, hay hộp "Thêm", ở điện thoại. Trả về chỗ cuộn ở khung hình đầu tiên. */
async function bamMenu(M, route) {
    await trang(M, () => { window.__dau = null; });
    if (!M.hep) await M.page.click(`#bc-sidebar a[data-route="${route}"]`);
    else if (await M.page.$(`#bc-bottom-nav a[data-route="${route}"]`)) await M.page.click(`#bc-bottom-nav a[data-route="${route}"]`);
    else {
        await M.page.click('#bc-nav-more');
        await M.page.click(`.bc-menu-tile[href="#${route}"]`);
    }
    return (await M.page.waitForFunction((r) => (location.hash.startsWith(`#${r}`) && window.__dau !== null ? [window.__dau] : null), route)).evaluate((x) => x[0]);
}
/** Chỗ cuộn ở khung hình đầu tiên sau lần đổi địa chỉ kế tiếp; trước đó phải đặt window.__dau = null. */
const dau = async (M) => (await M.page.waitForFunction(() => (window.__dau === null ? null : [window.__dau]))).evaluate((x) => x[0]);
const cacMan = (M) => trang(M, () => [...document.querySelectorAll('#bc-sidebar a[data-route]')].map((a) => a.dataset.route));
async function dong(M, ten) {
    kiem(`${ten}: không lỗi JS`, !M.loi.length, M.loi.join(' | '));
    await M.ctx.close();
}

// ─── Mọi màn ─────────────────────────────────────────────────────────────────
/** phan: chia danh sách màn làm `tong` khúc nối đuôi nhau để chạy cùng lúc. */
async function nhomMan(rong, phan, tong, vai = 'qt') {
    const M = await mo({ rong, vai }), het = await cacMan(M), n = Math.ceil(het.length / tong);
    const man = [...het, het[0]].slice(phan * n, (phan + 1) * n + 1), ten = `${rong}px ${vai === 'qt' ? 'quản trị' : 'người xem'}`;
    if (man[0] !== '/tong-quan') { await bamMenu(M, man[0]); await xong(M); }
    let sau = 0;
    for (let i = 0; i + 1 < man.length; i++) {
        const [a, b] = [man[i], man[i + 1]];
        const yA = await cuon(M, 0.6), canhA = await canh(M);
        const ngay = await bamMenu(M, b);
        await xong(M);
        const moi = await cho(M);
        const yB = await cuon(M, 0.4), canhB = await canh(M);
        await M.page.goBack();
        await xong(M);
        const lui = [await cho(M), lechCanh(await canh(M), canhA), await trang(M, () => location.hash.split('?')[0])];
        await M.page.goForward();
        await xong(M);
        const tien = [await cho(M), lechCanh(await canh(M), canhB)];
        if (yA > 100) sau++;
        kiem(`${ten}: ${a} đang ở ${yA}px → ${b} mở từ đầu trang; Quay lại về ${yA}px, Tiến về ${yB}px`,
            ngay === 0 && moi === 0 && Math.abs(lui[0] - yA) < 2 && !lui[1] && lui[2] === `#${a}` && Math.abs(tien[0] - yB) < 2 && !tien[1],
            J({ ngay, moi, lui, tien }));
    }
    await dong(M, `${ten}, khúc ${phan + 1}/${tong}`);
    return [het.length, sau];
}

// ─── Máy chủ trả lời chậm ────────────────────────────────────────────────────
/** Câu "Đang tải…" lúc giữ chỗ: [chữ, đậm nhạt, chờ bao lâu mới hiện]; null = không giữ. */
const nhan = (M) => trang(M, () => { const v = document.getElementById('bc-view'), s = getComputedStyle(v, '::after');
    return v.classList.contains('bc-giu-cho') ? [s.content, Number(s.opacity), s.animationDelay] : null; });
const hienNhan = (M) => M.page.waitForFunction(() => Number(getComputedStyle(document.getElementById('bc-view'), '::after').opacity) > 0.5, null, { polling: 30, timeout: 2000 }).catch(() => {});
async function nhomCham(rong) {
    const M = await mo({ rong, duong: '#/nhap-tp' }), ten = `${rong}px, máy chủ chậm`;
    const yA = await cuon(M, 0.7), canhA = await canh(M), [khoi, oKhoi] = await khoiDoc(M);
    await bamMenu(M, '/thang');
    await xong(M);

    M.tre = 2500;
    await M.page.goBack();
    await nghi(150);
    const dungCho = async () => { const o = await oDau(M, khoi); return o < 1e6 ? gan(o, oKhoi) : await cho(M) === yA; };   // khối đó chưa có cả khung thì theo chỗ cuộn
    const som = [await dungCho(), await nhan(M)];
    await hienNhan(M);
    const muon = [await dungCho(), await nhan(M)];
    await M.page.screenshot({ path: process.env.SHOTS ? `${process.env.SHOTS}/khung_cho_${rong}.png` : undefined }).catch(() => {});
    await xong(M);
    kiem(`${ten}: Quay lại thì khung của khối đang đọc (${yA}px) đứng ngay ở chỗ cũ trên màn hình trong lúc chờ, chờ lâu mới hiện "Đang tải…", tải xong vẫn ở đó`,
        som[0] && som[1]?.[2] === '0.5s' && muon[0] && muon[1]?.[0].includes('Đang tải') && muon[1][1] > 0.5 && await cho(M) === yA && await nhan(M) === null
        && !lechCanh(await canh(M), canhA), J([khoi, oKhoi, som, muon, await cho(M), await nhan(M)]));
    kiem(`${ten}: xong thì trả lại chiều cao của trang`, await trang(M, () => document.getElementById('bc-view').style.minHeight) === '');

    M.tre = 1500;
    await bamMenu(M, '/thang');
    await xong(M);
    await M.page.goBack();
    await nghi(200);
    await M.page.mouse.move(rong / 2, 300);
    await M.page.mouse.wheel(0, -500);
    await nghi(400);
    const tuCuon = await cho(M);
    await xong(M);
    kiem(`${ten}: người xem tự cuộn trong lúc chờ (${yA} → ${tuCuon}px) thì tải xong không kéo về`, tuCuon < yA - 300 && await cho(M) === tuCuon, `${await cho(M)}`);
    await bamMenu(M, '/thang');
    await xong(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: sau đó đi rồi về thì về chỗ họ đã tự cuộn tới (${tuCuon}px)`, await cho(M) === tuCuon, `${await cho(M)}`);

    await cuon(M, 0.7);
    await bamMenu(M, '/thang');
    await xong(M);
    await M.page.goBack();
    await nghi(300);
    const boDi = await bamMenu(M, '/tet');
    await xong(M);
    const moDi = await cho(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: bỏ đi giữa lúc chờ → màn kia vẫn mở từ đầu trang; quay lại lần nữa vẫn về ${yA}px`, boDi === 0 && moDi === 0 && await cho(M) === yA,
        J([boDi, moDi, await cho(M)]));

    // Quay lại hai lần liền: màn ở giữa trả lời trước cũng không được thả chỗ của màn đang chờ.
    M.tre = 0;
    await bamMenu(M, '/ngay');
    await xong(M);
    await cuon(M, 0.5);
    await bamMenu(M, '/tet');
    await xong(M);
    M.tre = (m) => (m.includes('kho_nhap') ? 2000 : 600);
    await M.page.goBack();
    await nghi(150);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: Quay lại hai lần liền, màn ở giữa trả lời trước: vẫn về ${yA}px`, await cho(M) === yA && await trang(M, () => location.hash.startsWith('#/nhap-tp')), `${await cho(M)}`);

    // … màn sau cùng chưa hỏi máy chủ câu nào vì còn đợi tệp mã của nó (vừa tải lại trang, mạng chậm)
    M.tre = 0;
    await bamMenu(M, '/ngay');
    await xong(M);
    await cuon(M, 0.5);
    await bamMenu(M, '/tet');
    await xong(M);
    await M.page.reload();
    await xong(M);
    await M.page.route(/views\/nhap-tp\.js/, async (r) => { await nghi(2000); await r.fallback(); });
    await M.page.goBack();
    await nghi(150);
    await M.page.goBack();
    await xong(M);
    await M.page.unroute(/views\/nhap-tp\.js/);
    kiem(`${ten}: … màn sau cùng còn đợi tệp mã của nó cũng vậy: vẫn về ${yA}px`, await cho(M) === yA && await trang(M, () => location.hash.startsWith('#/nhap-tp')), `${await cho(M)}`);

    // Màn vừa mở còn đang chờ, câu trả lời của màn đã rời về sau cùng.
    M.tre = (m) => (m.includes('kho_nhap') ? 1800 : 100);
    await bamMenu(M, '/thang');
    await xong(M);
    await M.page.goBack();
    await nghi(200);
    await bamMenu(M, '/ngay');
    await M.page.waitForFunction(() => document.getElementById('bc-header-status').textContent.startsWith('Hoàn thành'));
    const y1 = await cuon(M, 0.5);
    await nghi(2000);
    kiem(`${ten}: màn đã rời trả lời muộn không đụng tới chỗ đang xem (${y1}px)`, y1 > 100 && await cho(M) === y1 && await trang(M, () => location.hash.startsWith('#/ngay')),
        `${await cho(M)}`);

    let traLoi;
    const treo = new Promise((r) => { traLoi = r; });   // chỉ trả lời khi phép kiểm này xong
    M.tre = (m) => (m.includes('kho_nhap') ? treo : 0);
    await bamMenu(M, '/nhap-tp');
    await nghi(200);
    await M.page.goBack();
    await nghi(50);
    const tha = await M.page.waitForFunction(() => document.getElementById('bc-header-status').textContent.startsWith('Hoàn thành') && !document.querySelector('.bc-giu-cho'),
        null, { timeout: 25000 }).then(() => true, () => false);
    kiem(`${ten}: lời gọi của màn đã rời còn dở thì màn đang xem không phải chờ theo`, tha && M.ban > 0 && await cho(M) === y1, J([tha, M.ban, await cho(M)]));
    traLoi();
    M.tre = 0;
    await xong(M);

    // Đang chờ mà lên chọn kênh khác: có số rồi vẫn phải thôi giữ chỗ, không để lại câu "Đang tải…" và khoảng trống ở cuối trang
    await bamMenu(M, '/ngay');
    await xong(M);
    await cuon(M, 0.5);
    await bamMenu(M, '/thang');
    await xong(M);
    M.tre = 1200;
    await M.page.goBack();
    await nghi(300);
    const dangGiu = !!await nhan(M);
    await M.page.selectOption('#ng-kenh', 'npp');
    await xong(M);
    await nghi(500);
    kiem(`${ten}: đang chờ số của Theo ngày mà chọn kênh khác → tải xong thì thôi báo đang tải, trả lại chiều cao của trang`,
        dangGiu && await nhan(M) === null && await trang(M, () => document.getElementById('bc-view').style.minHeight) === '', J([dangGiu, await nhan(M)]));

    // Số chưa về đã cuộn xuống rồi đi. Trước mắt chỉ có khung chờ (1366px) thì về đúng chừng đó px, không theo khung chờ tới chỗ khác; đang thấy một thẻ biểu
    // đồ (390px: thẻ có tên và có khung ngay từ đầu) thì về đúng thẻ đó
    await bamMenu(M, '/tong-quan');
    await nghi(200);
    const yKhung = await cuon(M, 0.7), oThe = await oDau(M, 'tq-c-channels-wrap');
    await bamMenu(M, '/thang');
    M.tre = 0;
    await xong(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: Tổng quan chưa có số nào mà cuộn xuống ${yKhung}px rồi sang màn khác; Quay lại vẫn ${M.hep ? 'thấy thẻ biểu đồ đó ở chỗ cũ' : `ở ${yKhung}px`}`,
        yKhung > 150 && (M.hep ? oThe < 310 && gan(await oDau(M, 'tq-c-channels-wrap'), oThe) : await cho(M) === yKhung), J([oThe, await oDau(M, 'tq-c-channels-wrap'), await cho(M)]));
    await dong(M, ten);
}
/** Lời gọi không bao giờ có câu trả lời (bên trung gian giữ kết nối): trang không được giữ chỗ và báo đang tải mãi. */
async function nhomTreo(rong) {
    const M = await mo({ rong, duong: '#/san-xuat', truoc: (p) => p.clock.install({ time: new Date() }) });
    const y = await cuon(M, 0.4), [khoi, oKhoi] = await khoiDoc(M);
    await bamMenu(M, '/tet');
    await xong(M);
    let tha;
    const treo = new Promise((r) => { tha = r; });
    M.hong = async (route, t) => { if (!t.endsWith('get_compare')) return false; await treo; return matMang(route); };
    await M.page.goBack();
    await M.page.waitForFunction(() => document.getElementById('bc-header-status').textContent.startsWith('Hoàn thành'));
    await nghi(1000);
    const cho1 = [!!await nhan(M), await cho(M)];
    await M.page.clock.runFor(61_000);
    kiem(`${rong}px: một lời gọi không bao giờ được trả lời → sau một phút trang thôi báo đang tải, vẫn ở ${y}px`, y > 200 && J(cho1) === J([true, y]) && await nhan(M) === null && await cho(M) === y
        && await trang(M, () => document.getElementById('bc-view').style.minHeight) === '', J([cho1, await nhan(M), await cho(M)]));
    tha();
    M.hong = null;
    await xong(M);
    // Lời gọi chính hơn một phút mới có câu trả lời: màn chưa vẽ thì còn phải chờ, vẽ xong là về đúng chỗ
    await bamMenu(M, '/tet');
    await xong(M);
    let tha2;
    const treo2 = new Promise((r) => { tha2 = r; });
    M.tre = (t) => (t.includes('sx_hop') ? treo2 : 0);
    await M.page.goBack();
    await nghi(1000);
    await M.page.clock.runFor(70_000);
    const cho2 = [!!await nhan(M), gan(await oDau(M, khoi), oKhoi)];
    tha2();
    M.tre = 0;
    await xong(M);
    kiem(`${rong}px: lời gọi chính của màn hơn một phút mới được trả lời → khung của khối đang đọc vẫn ở chỗ cũ, vẫn báo đang tải, vẽ xong thì ở đúng ${y}px`, J([...cho2, await nhan(M), await cho(M)]) === J([true, true, null, y]), J([khoi, cho2, await nhan(M), await cho(M)]));
    // Thư viện biểu đồ không bao giờ về: số đã đủ mà hàm vẽ màn không bao giờ xong
    await bamMenu(M, '/ngay');
    await xong(M);
    const y3 = await cuon(M, 0.6), canh3 = await canh(M);
    await M.page.route(/chart\.umd/, () => {});
    await M.page.reload({ waitUntil: 'commit' });
    await M.page.waitForFunction(() => document.querySelector('#bc-view .bc-card-title') && !document.querySelector('#bc-view .bc-skeleton'));
    await nghi(1000);
    const cho3 = [!!await nhan(M), await cho(M)];
    await M.page.clock.runFor(61_000);
    kiem(`${rong}px: thư viện biểu đồ không bao giờ tải xong → số vẫn hiện ở đúng ${y3}px, sau một phút trang thôi báo đang tải`,
        y3 > 200 && J([...cho3, await nhan(M), await cho(M), lechCanh(await canh(M), canh3)]) === J([true, y3, null, y3, '']), J([cho3, await nhan(M), await cho(M), lechCanh(await canh(M), canh3)]));
    await dong(M, `${rong}px, lời gọi treo`);
}
/** Tổng quan gồm nhiều khối tải riêng: khối ở TRÊN chỗ đang xem về sau cùng cũng không được đẩy trang đi. */
async function nhomKhoiTren(rong) {
    const M = await mo({ rong, duong: '#/tong-quan' }), ten = `${rong}px, khối trên về sau cùng`;
    const y = await cuon(M, 0.75), canhA = await canh(M);
    await bamMenu(M, '/thang');
    await xong(M);
    M.tre = (m) => ({ 'bc.api.kd.get_summary': 1500, 'bc.api.kd.get_channels': 1100, 'bc.api.kd.get_monthly': 700 }[m] || 0);
    await M.page.goBack();
    await xong(M);
    const l = lechCanh(await canh(M), canhA);
    kiem(`${ten}: Tổng quan vẫn ở ${y}px, đúng khối cũ`, y > 300 && await cho(M) === y && !l, `${await cho(M)} ${l}`);

    // Sản xuất: màn báo xong rồi khối đối chiếu nhập kho mới về, trang tới lúc đó mới đủ dài.
    M.tre = 0;
    await bamMenu(M, '/san-xuat');
    await xong(M);
    const y2 = await cuon(M, 1), c2 = await canh(M);
    await bamMenu(M, '/thang');
    await xong(M);
    M.tre = (m) => (m.endsWith('get_compare') ? 1500 : 0);
    await M.page.goBack();
    await xong(M);
    const l2 = lechCanh(await canh(M), c2);
    kiem(`${rong}px, khối về sau khi màn đã báo xong: Sản xuất vẫn ở ${y2}px, đúng khối cũ`, y2 > 300 && await cho(M) === y2 && !l2, `${await cho(M)} ${l2}`);
    await dong(M, ten);
}

// ─── Giữ chỗ khi vẽ lại cùng một màn ─────────────────────────────────────────
async function nhomGiu(rong) {
    const M = await mo({ rong, duong: '#/ngay' }), ten = `${rong}px`;
    let y = await cuon(M, 0.5), c = await canh(M);
    await M.page.click('#bc-btn-refresh');
    await nghi(50);
    await xong(M);
    kiem(`${ten}: Làm mới thì vẫn ở ${y}px`, y > 200 && await cho(M) === y && !lechCanh(await canh(M), c), `${await cho(M)}`);
    await M.page.reload();
    await xong(M);
    kiem(`${ten}: tải lại trang (F5) thì vẫn ở ${y}px`, await cho(M) === y && !lechCanh(await canh(M), c), `${await cho(M)}`);
    // Safari cũ rời trang mà không báo trang đã ẩn; điện thoại bỏ trang nằm nền thì chỉ kịp báo trang đã ẩn: có một trong hai tin cũng phải kịp cất chỗ.
    for (const [mat, phan] of [['visibilitychange', 0.3], ['pagehide', 0.7]]) {
        y = await cuon(M, phan);
        await trang(M, (s) => { sessionStorage.clear(); window.__chan = s; }, mat);
        await M.page.reload();
        await xong(M);
        kiem(`${ten}: trình duyệt không báo ${mat} thì tải lại trang vẫn ở ${y}px`, y > 200 && await cho(M) === y, `${await cho(M)}`);
    }

    // Chọn một ngày: màn tự ghi lại đường dẫn. Đi rồi về phải đúng ngày, đúng chỗ.
    await trang(M, () => document.querySelector('#ng-cal [data-cal-date]').click());
    await M.page.waitForFunction(() => /[?&]d=/.test(location.hash));
    await hetTruot(M);
    await xong(M);
    y = await cuon(M, 0.55);
    c = await canh(M);
    const duong = await trang(M, () => location.hash);
    await bamMenu(M, '/tet');
    await xong(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: Theo ngày đang chọn một ngày, sang màn khác rồi quay lại: đúng ngày, vẫn ở ${y}px`,
        await trang(M, () => location.hash) === duong && await cho(M) === y && !lechCanh(await canh(M), c), J([await cho(M), await trang(M, () => location.hash)]));
    await trang(M, () => { window.__dau = null; location.hash = '#/ngay?m=2026-09'; });
    const cung = [await dau(M), (await xong(M), await cho(M))];
    kiem(`${ten}: vẫn màn đó, chỉ đổi tham số (${duong} → #/ngay?m=2026-09) thì không nhảy về đầu trang`, cung[0] === y && cung[1] > 200, J([y, cung]));
    // Bấm lại mục menu của màn đang xem: địa chỉ không kèm ngày, màn mở lại từ đầu. Hai lần Quay lại là về ngày đang đọc dở.
    const lai = [await bamMenu(M, '/ngay'), (await xong(M), await cho(M))];
    for (let i = 0; i < 2; i++) { await M.page.goBack(); await xong(M); }
    kiem(`${ten}: đang xem ${duong} mà bấm lại mục Theo ngày của menu thì mở lại từ đầu trang; Quay lại thì về ngày đó, vẫn ở ${y}px`, !lai[0] && !lai[1]
        && await trang(M, () => location.hash) === duong && await cho(M) === y && !lechCanh(await canh(M), c), J([lai, await cho(M), await trang(M, () => location.hash)]));

    // Lỗi rồi thử lại: trang báo lỗi ngắn, người xem phải thấy ngay; tải lại được thì về chỗ cũ.
    y = await cuon(M, 0.5);
    await bamMenu(M, '/tet');
    await xong(M);
    M.hong = may500;
    await M.page.goBack();
    await xong(M);
    const thay = await trang(M, () => { const e = document.querySelector('#ng-body .bc-empty'), r = e?.getBoundingClientRect(); return e ? [Math.round(r.top), Math.round(r.bottom), innerHeight] : null; });
    M.hong = null;
    await M.page.click('#bc-btn-refresh');
    await nghi(50);
    await xong(M);
    kiem(`${ten}: quay lại đúng lúc máy chủ lỗi → thấy ngay khối báo lỗi; máy chủ chạy lại, bấm Làm mới → về ${y}px`,
        thay && thay[0] > 0 && thay[0] < thay[2] && await cho(M) === y, J([thay, await cho(M)]));
    await bamMenu(M, '/tet');
    await xong(M);
    M.hong = may500;
    await M.page.goBack();
    await xong(M);
    M.hong = null;
    await bamMenu(M, '/nhan-su');
    await xong(M);
    await bamMenu(M, '/tet');
    await xong(M);
    await M.page.goBack();
    await xong(M);
    const ke = await cho(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: quay lại đúng lúc máy chủ lỗi rồi bỏ đi: màn kế đi và về vẫn ở đầu trang, màn lỗi vẫn về ${y}px`, ke === 0 && await cho(M) === y, J([ke, await cho(M)]));

    await bamMenu(M, '/tet');
    await xong(M);
    M.hong = may500;
    await M.page.goBack();
    await xong(M);
    M.hong = null;
    const oLoi = await cho(M);
    await trang(M, () => { location.hash = '#/ngay?m=2026-09'; });
    await nghi(50);
    await xong(M);
    kiem(`${ten}: đang ở trang báo lỗi ngắn (${oLoi}px) mà chọn tháng khác thì đứng yên, không bị kéo xuống chỗ đọc dở`, oLoi < y - 200 && await cho(M) === oLoi, `${await cho(M)}`);
    // Chọn tháng khác ngay trên màn (màn chỉ tải lại số) rồi Làm mới: chỗ đọc dở của tháng trước không còn nghĩa gì
    for (const [r, nhan, chon] of [['/ngay', 'ô chọn tháng của Theo ngày', (n) => M.page.selectOption('#ng-thang', `2026-0${9 - n}`)], ['/san-xuat', 'nút ‹ của Báo cáo sản xuất', () => M.page.click('#sh-prev')]]) {
        await sang(M, r);
        await chon(0);
        await nghi(50);
        await xong(M);
        const yCu = await cuon(M, 0.5);
        await sang(M, '/tet');
        M.hong = may500;
        await M.page.goBack();
        await xong(M);
        M.hong = null;
        await chon(1);
        await nghi(50);
        await xong(M);
        const yMoi = await cho(M);
        await M.page.click('#bc-btn-refresh');
        await nghi(50);
        await xong(M);
        kiem(`${ten}: quay lại đúng lúc máy chủ lỗi, bấm ${nhan} (${yMoi}px) rồi Làm mới: đứng yên, không bị kéo xuống ${yCu}px`, yMoi < yCu - 100 && await cho(M) === yMoi, `${await cho(M)}`);
    }
    await dong(M, `${ten}, giữ chỗ`);

    // Trình duyệt chặn bộ nhớ của trang: đi và về trong cùng lượt mở vẫn đúng chỗ.
    const N = await mo({ rong, duong: '#/nhap-tp', truoc: (p) => p.addInitScript(() => {
        Object.defineProperty(window, 'sessionStorage', { get() { throw new DOMException('bị chặn', 'SecurityError'); } }); }) });
    y = await cuon(N);
    await bamMenu(N, '/thang');
    await xong(N);
    await N.page.goBack();
    await xong(N);
    kiem(`${ten}: trình duyệt chặn bộ nhớ của trang, Quay lại vẫn về ${y}px`, y > 200 && await cho(N) === y, `${await cho(N)}`);
    await dong(N, `${ten}, chặn bộ nhớ`);
}

/** Chỗ bấm của nút đầu tiên mà cả câu báo lẫn nút nằm gọn trong phần đang nhìn thấy: dưới thanh đầu trang, trên thanh menu dưới. null = khuất hết. */
const nutDangThay = (M) => trang(M, () => {
    const o = (e) => e.getBoundingClientRect(), menu = document.getElementById('bc-bottom-nav'), tren = o(document.querySelector('.bc-header')).bottom,
        duoi = menu.getClientRects().length ? o(menu).top : innerHeight;
    const n = [...document.querySelectorAll('#bc-view :is([data-thu-lai], [data-tai-trang])')].find((e) => o(e.closest('.bc-empty').querySelector('.bc-empty-title')).top >= tren && o(e).bottom <= duoi);
    return n ? [o(n).x + o(n).width / 2, o(n).y + o(n).height / 2] : null;
});
/** Quay lại một màn đang đọc dở đúng lúc máy chủ không trả lời: phải thấy ngay câu báo và nút của nó, dù trang có bị ngắn lại hay không. Bấm nút đó bằng
 *  chuột (Thử lại, hay Tải lại trang) khi máy chủ đã chạy → về đúng chỗ đang xem. */
async function nhomThuLai(rong, phan, tong) {
    const M = await mo({ rong, duong: '#/cong-no' }), ten = `${rong}px, phần ${phan + 1}/${tong}`, sai = [], KIEU = [matMang, may500, LOI[3][1]];
    const khach = await trang(M, () => document.querySelector('.bc-cn-khoi tbody a[data-cn-ma]').getAttribute('href').slice(1));
    const ds = [...await cacMan(M), khach].filter((_, i) => i % tong === phan).map((r, i) => [r, KIEU[i % 3]]);
    // Tồn kho có hai lời gọi, chỉ lời gọi chính hỏng: phần xu hướng vẫn hiện, trang ngắn lại.
    if (!phan) ds.push(['/ton-kho', (route, t) => t === 'bc.api.kho_ton.get_overview' && may500(route, t)]);
    let xa = 0, sau = 0, san = 0, phan2 = 0;
    for (const [r, hong] of ds) {
        await sang(M, r);
        const y = await cuon(M, 0.7), c = await canh(M);
        if (y < 60) continue;
        sau++;
        await bamMenu(M, r === '/tet' ? '/nhan-su' : '/tet');
        await xong(M);
        M.hong = hong;
        await M.page.goBack();
        await xong(M);
        let nut = null;
        for (let n = 0; n < 15 && !(nut = await nutDangThay(M)); n++) await nghi(100);   // màn tự giữ chỗ thì hiện câu báo sau 0,3 giây
        const luc = await cho(M);
        // Chỗ đang đọc có sẵn một câu báo trong tầm mắt: trang phải đứng yên, không bị kéo tới câu báo khác
        const yen = await trang(M, (cu) => {
            const y0 = Math.min(cu, document.documentElement.scrollHeight - window.innerHeight), o = [...document.querySelectorAll('#bc-view [data-loi]')].map((e) => e.getBoundingClientRect());
            return o.some((x) => x.height && x.top + window.scrollY - y0 >= 100 && x.bottom + window.scrollY - y0 <= window.innerHeight - 100) ? y0 : null;
        }, y);
        san += yen !== null;
        M.hong = null;
        // Màn tải làm nhiều phần thì mỗi phần hỏng có nút riêng, bấm lần lượt: khối đang đọc đã có lại thì về đúng chỗ, chưa có thì chữ trước mắt đứng yên
        let lech = '', lan = 0;
        const bam = async (o) => {
            const doi = await neoChu(M, o);
            await Promise.all([o && hong === KIEU[2] && M.page.waitForEvent('domcontentloaded'), o ? M.page.mouse.click(...o) : trang(M, () => document.querySelector('#bc-view [data-thu-lai]').click())]);
            await nghi(50);
            await xong(M);
            const d = await doi(), l = lechGiua(c, await canh(M));
            // iPhone không tự neo cuộn: một lời gọi vẽ cả khối phía trên thì khối vừa bấm nhích đi một chút
            if (l && (d === null || Math.abs(d) > (M.hep ? 100 : 1))) lech += `lần ${lan + 1}: chữ đang đọc dời ${d}px, ${l} `;
            lan++;
        };
        if (nut) await bam(nut);
        // Nút còn lại ở ngoài màn hình thì iPhone không giữ được chữ trước mắt, mà người xem cũng phải tự cuộn tới mới bấm được
        for (let o; lan < 6 && await M.page.$('#bc-view [data-thu-lai]') && ((o = await nutDangThay(M)) || !M.hep);) await bam(o);
        if (!await M.page.$('#bc-view [data-thu-lai]')) lech += lechCanh(await canh(M), c);
        phan2 += lan > 1;
        xa += Math.abs(luc - y) > 100;
        if (!nut || lech || (yen !== null && Math.abs(luc - yen) > 1)) sai.push([r.slice(0, 16), y, luc, yen, !!nut, lan, lech]);
    }
    kiem(`${ten}: ${sau} màn, quay lại đúng lúc máy chủ không trả lời → thấy ngay câu báo và nút; bấm nút → về đúng chỗ đang xem (${xa} màn lúc lỗi phải dời chỗ, ${san} màn có sẵn câu báo ở chỗ đang đọc thì đứng yên)`,
        !sai.length && sau > 5 && xa > 3 && san && (phan || M.hep || phan2), J([sai, xa, san, phan2]));
    if (phan) {
        await sang(M, '/ton-kho');
        const y = await trang(M, () => { window.scrollBy(0, document.getElementById('tk-slow').getBoundingClientRect().top - 200); return Math.round(window.scrollY); });
        await nghi(60);
        const cTk = await canh(M);
        await bamMenu(M, '/tet');
        await xong(M);
        M.hong = (route, t) => t === 'bc.api.kho_ton.get_trend' && may500(route, t);
        await M.page.goBack();
        await xong(M);
        await nghi(500);
        const khoi = (await baoLoi(M)).khoi.length;
        const lTk = lechGiua(cTk, await canh(M));
        kiem(`${rong}px: Tồn kho đang đọc phần Hàng chậm luân chuyển, hai phần phía trên nó hỏng → chữ đang đọc đứng yên (${y} → ${await cho(M)}px), không bị kéo tới câu báo`, y > 300 && khoi === 1 && !lTk && await cho(M) !== y, J([khoi, lTk]));
        M.hong = null;
        // Phần đối chiếu của Báo cáo sản xuất hỏng, mép trên của nó ở 420px (đang đọc phần phía trên), rồi ở 250px (đang đọc chính nó)
        for (const tren of [420, 250]) {
            await sang(M, '/san-xuat');
            const y2 = await trang(M, (v) => { window.scrollBy(0, document.getElementById('sh-cmp').getBoundingClientRect().top - v); return Math.round(window.scrollY); }, tren);
            await nghi(60);
            const cSx = await canh(M);
            await sang(M, '/tet');
            M.hong = (route, t) => t.endsWith('get_compare') && may500(route, t);
            await M.page.goBack();
            await xong(M);
            await nghi(500);
            M.hong = null;
            const o = [await cho(M), !!await nutDangThay(M), await trang(M, () => { document.querySelector('#sh-cmp [data-thu-lai]').click(); return !!document.querySelector('.bc-giu-cho'); })];
            await nghi(50);
            await xong(M);
            const sau = [await cho(M), lechCanh(await canh(M), cSx), (await baoLoi(M)).khoi.length];
            if (tren > 310) kiem(`${rong}px: Báo cáo sản xuất đang ở đúng chỗ đọc (${y2}px), Thử lại ở phần đối chiếu nằm dưới: trang đứng yên, không báo "Đang tải…" cả trang`, y2 > 100
                && o[0] === y2 && !o[2] && J(sau) === J([y2, '', 0]), J([y2, o, sau]));
            else kiem(`${rong}px: Báo cáo sản xuất đang đọc phần đối chiếu (${y2}px) mà quay lại đúng lúc phần đó hỏng → thấy câu báo và nút; Thử lại thì về ${y2}px`, y2 > 200 && o[1] && J(sau) === J([y2, '', 0]), J([y2, o, sau]));
        }
        // Cuối danh sách sản phẩm: lịch ở đầu màn hỏng nên trang ngắn đi một đoạn, nhưng số đang đọc vẫn đủ
        await sang(M, '/sx-tet');
        const y3 = await cuon(M, 1);
        await sang(M, '/tet');
        M.hong = (route, t) => t.endsWith('get_daily_summary') && may500(route, t);
        await M.page.goBack();
        await xong(M);
        await nghi(500);
        M.hong = null;
        const [hien, day, cao, loiLich] = await trang(M, () => [Math.round(window.scrollY), document.documentElement.scrollHeight - window.innerHeight, window.innerHeight, !!document.querySelector('#sx-cal [data-loi]')]);
        kiem(`${rong}px: SX Tết đang ở cuối danh sách (${y3}px) mà phần lịch ở đầu màn hỏng → vẫn ở cuối danh sách, không bị kéo lên khối hỏng cách đó mấy màn hình`,
            loiLich && y3 > 3 * cao && hien < y3 && Math.abs(hien - day) < 2, J([y3, hien, day, loiLich]));
        // Bấm Làm mới giữa màn đúng lúc máy chủ bận: phần khung của trang vẫn lấy được, chỉ báo cáo là không
        await sang(M, '/kiem-ke');
        const y4 = await cuon(M, 0.7);
        M.hong = (route, t) => !t.endsWith('get_context_meta') && may500(route, t);
        await M.page.click('#bc-btn-refresh');
        await nghi(50);
        await xong(M);
        const nut = await nutDangThay(M);
        M.hong = null;
        if (nut) await M.page.mouse.click(...nut);
        await nghi(50);
        await xong(M);
        kiem(`${rong}px: Kiểm kê đang ở ${y4}px, bấm Làm mới đúng lúc máy chủ bận → thấy ngay câu báo và nút; bấm nút → về ${y4}px`, y4 > 300 && nut && await cho(M) === y4, J([!!nut, await cho(M)]));
    }
    await dong(M, `${ten}, thử lại`);
}

/** Tổng quan gồm bốn khối, mỗi khối một lời gọi. Mép trên của khối `id` đặt ở `tren` px rồi sang màn khác; `hong`: các lời gọi hỏng lúc Quay lại. */
async function nhomDocDo(rong) {
    const M = await mo({ rong, duong: '#/tong-quan' }), ten = `${rong}px`, NHOM_HANG = 'get_item_groups', KHACH = 'get_top_customers';
    const hong = (...ham) => (route, t) => (ham.some((x) => t.endsWith(x)) ? may500(route, t) : false);
    const bamThay = async () => { const n = await nutDangThay(M); if (n) await M.page.mouse.click(...n); await nghi(50); await xong(M); return !!n; };

    // Khối đang đọc hỏng: phải thấy câu báo của nó, không phải khoảng trống hay khối khác
    let y = await dua(M, 'tq-ss-groups', 200), c = await canh(M);
    await sang(M, '/tet');
    M.hong = hong(NHOM_HANG);
    await M.page.goBack();
    await xong(M);
    const n1 = !!await nutDangThay(M);
    M.hong = null;
    await bamThay();
    kiem(`${ten} Tổng quan: đang đọc bảng Ngành hàng (${y}px), quay lại đúng lúc riêng phần đó hỏng → thấy câu báo và nút của nó; Thử lại thì về đúng chỗ`, n1 && !lechCanh(await canh(M), c), J([n1, lechCanh(await canh(M), c)]));

    // Khối phía trên hỏng: bảng đang đọc đứng yên trên màn hình, dù phần trên ngắn đi. Thử lại hỏng nữa thì vẫn đứng yên, không nhảy tới câu báo khác
    y = await dua(M, 'tq-ss-customers', 150);
    c = await canh(M);
    const k0 = await oDau(M, 'tq-ss-customers');
    await sang(M, '/tet');
    M.hong = hong('get_summary', NHOM_HANG);
    await M.page.goBack();
    await xong(M);
    const k1 = await oDau(M, 'tq-ss-customers'), y1 = await cho(M);
    await trang(M, () => document.querySelector('#tq-c-groups-wrap [data-thu-lai]').click());
    await nghi(50);
    await xong(M);
    const k2 = await oDau(M, 'tq-ss-customers');
    M.hong = null;
    await M.page.click('#bc-btn-refresh');
    await nghi(50);
    await xong(M);
    kiem(`${ten} Tổng quan: đang đọc bảng Khách hàng (${y}px), hai phần phía trên hỏng → bảng đang đọc đứng yên trên màn hình (${y1}px); Thử lại vẫn hỏng thì vẫn vậy; Làm mới, đủ số → ${y}px`,
        Math.abs(k1 - k0) < 2 && Math.abs(k2 - k0) < 2 && y1 < y - 100 && await cho(M) === y && !lechCanh(await canh(M), c), J([k0, k1, k2, y1, await cho(M)]));

    // Khối đang đọc và một khối phía trên cùng hỏng: Thử lại ở khối đang thấy mà vẫn hỏng thì không bị đưa tới khối kia
    y = await dua(M, 'tq-ss-groups', 200);
    c = await canh(M);
    await sang(M, '/tet');
    M.hong = hong('get_summary', NHOM_HANG);
    await M.page.goBack();
    await xong(M);
    const y2 = await cho(M), n2 = await bamThay(), y3 = await cho(M);
    M.hong = hong('get_summary');
    const n3 = await bamThay(), l3 = lechGiua(c, await canh(M));
    kiem(`${ten} Tổng quan: Thử lại ở phần đang đọc mà vẫn hỏng → đứng yên ở ${y2}px; lần sau được thì về đúng chỗ đang đọc, dù phần phía trên còn hỏng`, n2 && y3 === y2 && y2 > 300 && n3 && !l3, J([y2, n2, y3, n3, l3]));
    M.hong = null;

    // Khối dài hỏng cả: mép trên của nó, cũng là chỗ có câu báo, ở tít phía trên chỗ đang đọc
    await sang(M, '/attp');
    y = await cuon(M, 0.3);
    c = await canh(M);
    await sang(M, '/tet');
    M.hong = hong('attp.get_overview');
    await M.page.goBack();
    await xong(M);
    const n5 = !!await nutDangThay(M);
    M.hong = null;
    await bamThay();
    kiem(`${ten} ATTP: đang đọc giữa phần chính (${y}px), quay lại đúng lúc phần đó hỏng → thấy câu báo và nút của nó; Thử lại thì về đúng chỗ`, y > 300 && n5 && await cho(M) === y && !lechCanh(await canh(M), c),
        J([y, n5, await cho(M), lechCanh(await canh(M), c)]));

    // Đang chờ thì vuốt nhẹ một đoạn: có số thì đứng ở chỗ vừa vuốt tới, hỏng hết thì vẫn phải thấy câu báo, Thử lại rồi về chỗ đó
    await sang(M, '/nhap-tp');
    y = await cuon(M, 0.7);
    const veCham = async (tra) => {
        await sang(M, '/thang');
        M.tre = 900;
        M.hong = tra;
        await M.page.goBack();
        await nghi(250);
        const y0 = await cho(M);
        await M.page.mouse.move(rong / 2, 300);
        await M.page.mouse.wheel(0, -80);
        await nghi(300);
        return [y0, await cho(M)];
    };
    const v1 = await veCham(may500);
    await xong(M);
    M.hong = null;
    M.tre = 0;
    const n4 = await bamThay(), y4 = await cho(M);
    kiem(`${ten}: quay lại (${y}px), đang chờ thì vuốt nhẹ lên 80px, rồi máy chủ báo lỗi → vẫn thấy câu báo và nút; Thử lại thì về chỗ vừa vuốt tới`, v1[0] - v1[1] === 80 && n4 && y4 === y - 80, J([v1, n4, y4]));
    const v2 = await veCham(null);
    await sang(M, '/tet');
    M.tre = 0;
    await xong(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: đang chờ thì vuốt nhẹ rồi bỏ đi luôn; quay lại lần nữa thì về chỗ vừa vuốt tới`, v2[0] - v2[1] === 80 && await cho(M) === y - 160, J([v2, await cho(M)]));

    // Không vuốt thì không được khoá cuộn, dù chỉ một thoáng: người xem vuốt ngay sau khi bấm Quay lại là mất cú vuốt đó
    const khoa = [];
    for (const r of ['/thang', '/ngay', '/cong-no']) {
        await sang(M, r);
        await cuon(M, 0.5);
        await sang(M, '/tet');
        await nghi(300);
        await trang(M, () => {
            window.__khoa = 0;
            new MutationObserver(() => { window.__khoa += getComputedStyle(document.documentElement).overflowY === 'hidden'; }).observe(document.documentElement, { attributes: true });
            window.addEventListener('popstate', () => window.dispatchEvent(new Event('scroll')), { once: true });   // trình duyệt tự trả chỗ cuộn, có khi trước hashchange
        });
        await M.page.goBack();
        await xong(M);
        khoa.push(await trang(M, () => window.__khoa));
    }
    kiem(`${ten}: trang đứng yên mà bấm Quay lại thì cuộn được ngay, không lúc nào bị khoá`, J(khoa) === J([0, 0, 0]), J(khoa));
    await dong(M, `${ten}, đọc dở`);
}

/** Khối đang đọc đứng yên trên màn hình dù chỗ cuộn phải đổi. */
async function nhomDungYen(rong) {
    const M = await mo({ rong, duong: '#/tong-quan' }), ten = `${rong}px Tổng quan`, KHACH = 'tq-ss-customers', HANG = 'tq-ss-groups';
    const hong = (...ham) => (route, t) => (ham.some((x) => t.endsWith(x)) ? may500(route, t) : false);
    const coSo = async (id) => { await M.page.waitForFunction((i) => document.querySelector(`#${i} td`), id); await nghi(300); };
    /** Giữ câu trả lời của một lời gọi. Trả về hàm thả ra. */
    const giuLai = (ham) => { let tha; const p = new Promise((r) => { tha = r; }); M.tre = (t) => (t.endsWith(ham) ? p : 0); return async () => { M.tre = 0; tha(); await xong(M); }; };
    const lui = async () => { await M.page.goBack(); await xong(M); };

    await dua(M, 'tq-channels', 100);
    await sang(M, '/tet');
    let tha = giuLai('get_item_groups');
    await M.page.goBack();
    await coSo(KHACH);
    await dua(M, KHACH, 80);
    const k = [await oDau(M, KHACH), await cho(M)];
    await tha();
    k.push(await oDau(M, KHACH), await cho(M));
    await sang(M, '/tet');
    await lui();
    kiem(`${ten}: quay lại, bảng Ngành hàng chưa về, người xem đã cuộn sang đọc bảng Khách hàng nằm dưới: bảng kia hiện ra thì bảng đang đọc vẫn đứng yên; đi rồi về cũng về đúng bảng đó`,
        gan(k[0], 80) && gan(k[2], 80) && k[3] > k[1] + 200 && gan(await oDau(M, KHACH), 80), J([k, await oDau(M, KHACH)]));

    await sang(M, '/thang');
    tha = giuLai('get_item_groups');
    await bamMenu(M, '/tong-quan');
    await coSo(KHACH);
    await dua(M, KHACH, 100);
    await bamMenu(M, '/tet');
    await tha();
    await lui();
    kiem(`${ten}: lần đầu mở, bảng Ngành hàng chưa về đã đọc bảng nằm dưới nó rồi sang màn khác; Quay lại vẫn thấy bảng đó ở chỗ cũ`, gan(await oDau(M, KHACH), 100), J([await oDau(M, KHACH), await cho(M)]));

    // Có thứ vẽ thêm liên tục (mảnh bản đồ) thì vẫn nhận ra người xem đã cuộn sang khối khác
    await sang(M, '/tet');
    tha = giuLai('get_item_groups');
    await M.page.goBack();
    await trang(M, () => { const v = document.getElementById('bc-view'), e = Object.assign(document.createElement('i'), { hidden: true });
        window.__ve = setInterval(() => (e.parentNode ? e.remove() : v.append(e)), 30); });
    await coSo(KHACH);
    await dua(M, 'tq-channels', 60);
    const lien = [await oDau(M, 'tq-channels'), await cho(M)];
    await tha();
    await trang(M, () => clearInterval(window.__ve));
    lien.push(await oDau(M, 'tq-channels'), await cho(M));
    kiem(`${ten}: … màn còn vẽ thêm liên tục mà người xem đã cuộn lên đọc phần Kênh bán: bảng Ngành hàng hiện ra ở dưới thì phần đó đứng yên`, gan(lien[0], 60) && gan(lien[2], 60) && gan(lien[1], lien[3]), J(lien));

    let y = await dua(M, HANG, 150);
    await sang(M, '/tet');
    M.hong = hong('get_summary', 'get_channels');
    tha = giuLai('get_top_customers');
    await M.page.goBack();
    await coSo(HANG);
    const som = [await oDau(M, HANG), await cho(M), M.ban], cuoi = await trang(M, () => window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 1);
    await tha();
    kiem(`${ten}: phần phía trên hỏng nên ngắn đi, bảng đang đọc vừa có số là về đúng chỗ ngay (${y} → ${som[1]}px, hay hết cỡ trang lúc đó), không đợi bảng nằm dưới; bảng đó về rồi thì ở đúng chỗ`,
        (gan(som[0], 150) || (cuoi && som[1] > y)) && Math.abs(som[1] - y) > 50 && som[2] > 0 && gan(await oDau(M, HANG), 150), J([y, som, await oDau(M, HANG)]));
    await sang(M, '/tet');
    M.tre = 1200;
    await M.page.goBack();
    await nghi(500);
    await trang(M, () => window.scrollBy(0, 6));
    await nghi(150);
    M.tre = 0;
    await xong(M);
    kiem(`${ten}: … đang chờ mà lỡ tay nhích trang 6px: vẫn về bảng đang đọc, cộng thêm 6px đó`, gan(await oDau(M, HANG), 144), J([await oDau(M, HANG), await cho(M)]));

    if (M.hep) {
        M.hong = null;
        await M.page.click('#bc-btn-refresh');
        await nghi(50);
        await xong(M);
        y = await dua(M, KHACH, 150);
        await sang(M, '/tet');
        M.hong = hong('get_channels');
        M.tre = 1500;
        await M.page.goBack();
        await nghi(400);
        await M.page.mouse.move(rong / 2, 300);
        await M.page.mouse.wheel(0, -400);
        await nghi(300);
        const trong = [await cho(M), await trang(M, () => [...document.getElementById('bc-view').children].every((e) => e.getBoundingClientRect().bottom < 100))];
        M.tre = 0;
        await xong(M);
        kiem(`${ten}: trang còn trống mà người xem tự cuộn lên 400px (${y} → ${trong[0]}px) thì có số rồi thấy đúng chỗ cao hơn bảng đang đọc 400px, dù phần phía trên ngắn đi`,
            trong[1] && trong[0] === y - 400 && gan(await oDau(M, KHACH), 550) && Math.abs(await cho(M) - trong[0]) > 100, J([trong, await oDau(M, KHACH), await cho(M)]));
    }
    M.hong = null;

    await sang(M, '/nhap-tp');
    y = await cuon(M, 0.7);
    await sang(M, '/tet');
    M.hong = may500;
    await lui();
    M.hong = null;
    await M.page.setViewportSize({ width: rong, height: 260 });
    const nhich = await trang(M, () => { const y0 = window.scrollY; window.scrollBy(0, 15); return Math.round(window.scrollY - y0); });
    await nghi(100);
    await trang(M, () => document.querySelector('#bc-view [data-thu-lai]').click());
    await nghi(50);
    await xong(M);
    kiem(`${rong}px: quay lại đúng lúc hỏng, trang lỗi còn ngắn, lỡ tay nhích ${nhich}px rồi mới bấm Thử lại → vẫn về chỗ đang đọc`, y > 200 && nhich > 0 && Math.abs(await cho(M) - y - nhich) < 2, J([y, nhich, await cho(M)]));
    await M.page.setViewportSize({ width: rong, height: 620 });

    // Sổ nhớ 100 chỗ: đầy thì bỏ chỗ lâu không dùng nhất, không phải chỗ ghi vào sổ trước nhất
    y = await cuon(M, 0.6);
    await sang(M, '/tet');
    await trang(M, () => {
        window.dispatchEvent(new Event('pagehide'));   // cất sổ như lúc rời trang
        const nay = JSON.parse(sessionStorage.getItem('bc_cho_cuon')).slice(-2);   // hai mục cuối: màn vừa rời, màn đang xem
        sessionStorage.setItem('bc_cho_cuon', JSON.stringify([...nay, ...Array.from({ length: 98 }, (_, i) => [`gia.${i}`, [0, null]])]));
        Storage.prototype.setItem = () => {};
    });
    await M.page.reload();
    await xong(M);
    await lui();
    const day = [await cho(M)];
    await sang(M, '/thang');
    await sang(M, '/ngay');
    for (let i = 0; i < 2; i++) { await lui(); day.push(await cho(M)); }
    kiem(`${rong}px: sổ nhớ chỗ đã đầy: màn vừa dùng không bị quên, Quay lại vẫn về ${y}px`, y > 200 && J(day) === J([y, 0, y]), J(day));

    // Còn đang tải mà bấm mở một phần ngay trong trang (có khi nửa giây sau mới mở ra): phần đó đẩy khối đang đọc xuống, trang không đi theo mà để yên chỗ vừa bấm
    const phan = () => trang(M, () => [Math.round(document.querySelector('#tk-health-box summary').getBoundingClientRect().top), document.getElementById('tk-health-box').open]);
    for (const cham of [false, true]) {
        await sang(M, '/ton-kho');
        if ((await phan())[1]) await M.page.click('#tk-health-box summary');
        await dua(M, cham ? 'tk-slow' : 'tk-role', cham ? 150 : 290);
        await sang(M, '/tet');
        tha = giuLai('get_trend');
        await M.page.goBack();
        await M.page.waitForSelector('#tk-health-box');
        await nghi(300);
        if (cham) {
            await dua(M, 'tk-role', 290);
            await trang(M, () => {
                const hop = document.getElementById('tk-health-box');
                hop.firstElementChild.addEventListener('click', (e) => { e.preventDefault(); setTimeout(() => { hop.open = true; }, 500); });
            });
            await nghi(300);
        }
        if (!cham) await trang(M, () => window.scrollBy(0, 40));   // vừa cuộn vừa bấm
        const mo1 = [await phan()];
        if (cham) await M.page.click('#tk-health-box summary');
        else await trang(M, () => { window.scrollBy(0, -20); document.querySelector('#tk-health-box summary').click(); });
        mo1[0][0] += cham ? 0 : 20;
        await nghi(cham ? 900 : 300);
        mo1.push(await phan());
        await tha();
        mo1.push(await phan());
        kiem(`${rong}px Tồn kho: quay lại, còn đang tải${cham ? ', đã cuộn sang chỗ khác' : ''} mà bấm mở phần Sức khoẻ số liệu${cham ? ' (nửa giây sau mới mở ra)' : ''} → chỗ vừa bấm đứng yên, tải xong cũng vậy`,
            mo1[0][0] > 80 && !mo1[0][1] && mo1.slice(1).every((x) => gan(x[0], mo1[0][0]) && x[1]), J(mo1));
    }
    await dua(M, 'tk-role', 290);
    await sang(M, '/tet');
    tha = giuLai('get_trend');
    await M.page.goBack();
    await M.page.waitForSelector('#tk-health-box');
    await nghi(300);
    await M.page.click('#tk-health-box summary');
    await nghi(300);
    y = await dua(M, 'tk-slow', 180);
    await nghi(300);
    await tha();
    kiem(`${rong}px Tồn kho: … bấm rồi lại cuộn sang đọc bảng Chậm luân chuyển: phần Xu hướng phía trên về sau thì bảng đó đứng yên`, gan(await oDau(M, 'tk-slow'), 180) && Math.abs(await cho(M) - y) > 20,
        J([y, await cho(M), await oDau(M, 'tk-slow')]));

    // Khối phía trên hỏng, khối phía dưới còn đang tải mà bấm Thử lại ngay ở khối hỏng: vẫn về khối đang đọc, không phải khối vừa bấm
    await sang(M, '/tong-quan');
    y = await dua(M, 'tq-channels', 290);
    await sang(M, '/tet');
    M.hong = hong('get_summary');
    tha = giuLai('get_top_customers');
    await M.page.goBack();
    await M.page.waitForSelector('#tq-summary [data-thu-lai]');
    await nghi(300);
    M.hong = null;
    const cho1 = [await cho(M), await oDau(M, 'tq-channels')];
    await trang(M, () => document.querySelector('#tq-summary [data-thu-lai]').click());
    await M.page.waitForFunction(() => document.getElementById('tq-channels')?.offsetHeight && !document.querySelector('#tq-summary [data-loi], #tq-summary .bc-skeleton, #tq-channels .bc-skeleton'));
    await nghi(200);
    cho1.push(await oDau(M, 'tq-channels'));
    await tha();
    kiem(`${rong}px Tổng quan: quay lại, các ô số hỏng, Top khách còn đang tải mà bấm Thử lại ở các ô số → bảng Kênh đang đọc vẫn ở chỗ cũ trên màn hình, đủ số thì về ${y}px`,
        Math.abs(cho1[0] - y) > 20 && gan(cho1[1], 290) && gan(cho1[2], 290) && gan(await cho(M), y), J([y, cho1, await cho(M), await oDau(M, 'tq-channels')]));

    if (M.hep) {
        await sang(M, '/thang');
        await M.page.setViewportSize({ width: 844, height: 340 });
        await sang(M, '/tong-quan');
        y = await dua(M, KHACH, -100);
        await sang(M, '/tet');
        await M.page.reload();
        await xong(M);
        M.tre = 1300;
        await M.page.goBack();
        await nghi(300);
        await M.page.setViewportSize({ width: 390, height: 740 });
        await nghi(200);
        M.tre = 0;
        await xong(M);
        kiem(`${ten}: xoay điện thoại từ ngang sang dọc trong lúc chờ → vẫn thấy bảng đang đọc ở chỗ cũ trên màn hình`, y > 200 && gan(await oDau(M, KHACH), -100), J([y, await cho(M), await oDau(M, KHACH)]));
    }
    // Khối đang đọc vốn đã hỏng lúc rời đi (mạng công ty chặn máy chủ bản đồ), quay lại nó vẫn hỏng: người xem đọc câu báo đó rồi, về đúng chỗ cũ
    M.hong = null;
    M.tre = 0;
    M.chan = /(jsdelivr\.net|unpkg\.com)\/.*leaflet/;
    await sang(M, '/tinh-thanh');
    const oTinh = [await dua(M, 'tt-map', M.hep ? -120 : 40), await oDau(M, 'tt-map'), await trang(M, () => !!document.querySelector('#tt-map [data-loi]'))];
    await sang(M, '/tet');
    await lui();
    oTinh.push(await cho(M), await oDau(M, 'tt-map'));
    await M.page.click('#bc-btn-refresh');
    await nghi(50);
    await xong(M);
    oTinh.push(await cho(M), await oDau(M, 'tt-map'));
    M.chan = null;
    kiem(`${rong}px Tỉnh thành: bản đồ không tải được, đang đọc quanh đó rồi đi; Quay lại, Làm mới mà bản đồ vẫn hỏng → vẫn ở đúng chỗ cũ, không bị kéo tới câu báo`,
        oTinh[0] > 100 && oTinh[2] && [3, 5].every((i) => gan(oTinh[i], oTinh[0])) && [4, 6].every((i) => gan(oTinh[i], oTinh[1])), J(oTinh));
    // … cả màn hỏng, khối đang đọc chỉ là cái khung trống; hay còn ở đầu trang, chưa tới khối nào (điện thoại), mà bảng bên dưới hỏng từ trước, hay vừa mới hỏng
    if (M.hep) await M.page.setViewportSize({ width: rong, height: 600 });
    const nguyen = [], tet = (route, t) => (t.endsWith('get_npp_growth') ? may500(route, t) : false);
    for (const [r, cach, truoc, sau] of [['/thoi-gian-thuc', 400, may500, may500], ['/tet', 10, tet, tet], ...(M.hep ? [['/tet', 10, null, tet]] : [])]) {
        await sang(M, '/nhan-su');
        M.hong = truoc;
        await sang(M, r);
        await trang(M, (v) => window.scrollTo(0, v), cach);
        await nghi(80);
        const luc = [cach, await cho(M)];
        await sang(M, '/nhan-su');
        M.hong = sau;
        await lui();
        nguyen.push([...luc, await cho(M), await trang(M, () => document.querySelectorAll('#bc-view [data-loi]').length)]);
    }
    M.hong = null;
    kiem(`${rong}px: Thời gian thực hỏng cả màn; Doanh số Tết hỏng một bảng mà còn ở đầu trang: đi rồi quay lại vẫn hỏng như thế → trang không xê dịch`,
        nguyen.every(([dat, a, b, loi]) => a === dat && gan(a, b) && loi), J(nguyen));
    if (!M.hep) {
        // Màn cao: phần dưới hỏng nên trang ngắn lại, không đủ dài để về đúng chỗ
        await M.page.setViewportSize({ width: 820, height: 1180 });
        await sang(M, '/attp');
        y = await dua(M, 'attp-report', 620);
        await sang(M, '/tet');
        M.hong = hong('get_report');
        await lui();
        const ngan = await cho(M);
        M.hong = null;
        M.tre = 900;
        const nut = await neoChu(M);
        await trang(M, () => document.querySelector('#attp-report [data-thu-lai]').click());
        await nghi(200);
        await trang(M, () => document.querySelector('#attp-report').click());   // chạm thêm vào khung đó trong lúc chờ
        await nghi(200);
        const doi = [await nut(), M.ban];
        await xong(M);
        M.tre = 0;
        kiem(`máy tính bảng dựng đứng, An toàn thực phẩm: phần báo cáo tháng hỏng nên trang ngắn lại (${y} → ${ngan}px); bấm Thử lại thì trong lúc chờ nút vừa bấm đứng yên, có số rồi về ${y}px`,
            ngan > 0 && ngan < y - 60 && gan(doi[0], 0) && doi[1] === 1 && gan(await cho(M), y), J([y, ngan, doi, await cho(M)]));
    }
    await dong(M, `${rong}px, khối đang đọc`);
}

/** Quay lại, trang còn đang giữ chỗ mà người xem chạm, bấm Thử lại, bấm chỗ khác; hay trang tự ngắn lại. */
async function nhomBam(rong) {
    const M = await mo({ rong, duong: '#/attp' }), ten = `${rong}px An toàn thực phẩm`;
    const hong = (...goi) => (route, t) => (goi.some((x) => t.endsWith(x)) ? may500(route, t) : false);
    /** Bấm bằng chuột vào giữa phần đang thấy của phần tử đầu tiên khớp `chon`; tranh: phần tử nào thì không bấm. */
    const cham = async (chon, tranh = 'nothing') => {
        const o = await trang(M, ([s, k]) => {
            for (const e of document.querySelectorAll(s)) {
                const r = e.getBoundingClientRect(), a = Math.max(r.top, 70), b = Math.min(r.bottom, innerHeight - 80), x = r.left + r.width / 2;
                for (let y = b - 6; y > a + 6; y -= 8) { const t = document.elementFromPoint(x, y); if (t && e.contains(t) && !t.closest(k)) return [x, y]; }
            }
            return null;
        }, [chon, tranh]);
        if (o) await M.page.mouse.click(...o);
        return !!o;
    };
    // Trước mắt có ô xám của khối bên dưới, chạm vào đó thì không mở gì
    let y = await dua(M, 'attp-overview', -500);
    await sang(M, '/tet');
    M.tre = 1500;
    await M.page.goBack();
    let cham1 = false;
    for (let i = 0; i < 20 && !cham1; i++) { await nghi(50); cham1 = await cham('#attp-report .bc-skeleton'); }
    await xong(M);
    M.tre = 0;
    kiem(`${ten}: quay lại, số chưa về đã chạm vào ô xám của khối bên dưới → tải xong vẫn ở ${y}px, đúng khối đang đọc`, y > 200 && cham1 && gan(await cho(M), y) && gan(await oDau(M, 'attp-overview'), -500),
        J([y, cham1, await cho(M), await oDau(M, 'attp-overview')]));

    // Khối đang đọc hỏng, bấm Thử lại, trong lúc chờ bấm sang khối trên
    y = await dua(M, 'attp-report', -300);
    const hongRoiLai = async () => {
        await sang(M, '/tet');
        M.hong = hong('get_report');
        await M.page.goBack();
        await xong(M);
        M.hong = null;
        M.tre = 1000;
        await trang(M, () => document.querySelector('#attp-report [data-thu-lai]').click());
        await nghi(200);
    };
    await hongRoiLai();
    const o1 = await oDau(M, 'attp-overview'), cham2 = await cham('#attp-overview', 'a, button, select, input');
    await nghi(100);
    const conCho = M.ban;
    await xong(M);
    M.tre = 0;
    kiem(`${ten}: quay lại (${y}px) đúng lúc báo cáo tháng hỏng, bấm Thử lại, trong lúc chờ bấm sang phần tổng quan phía trên → chỗ vừa bấm đứng yên, không nhảy về chỗ đọc dở`,
        cham2 && conCho === 1 && gan(await oDau(M, 'attp-overview'), o1) && await trang(M, () => document.getElementById('attp-report').offsetHeight) > 600, J([o1, cham2, conCho, await oDau(M, 'attp-overview'), await cho(M)]));
    await dua(M, 'attp-report', -300);
    await hongRoiLai();
    await xong(M);
    M.tre = 0;
    kiem(`${ten}: … không bấm gì thêm thì số về là về chỗ đọc dở`, gan(await oDau(M, 'attp-report'), -300), J([await oDau(M, 'attp-report'), await cho(M)]));

    // Cuộn đi rồi mới bấm Thử lại: trang dài ra, chỗ đọc dở cũ thôi không tính nữa
    y = await dua(M, 'attp-report', -300);
    await sang(M, '/tet');
    M.hong = hong('get_report');
    await M.page.goBack();
    await xong(M);
    M.hong = null;
    const toi = await cho(M);
    await trang(M, () => { window.scrollBy(0, -160); });
    await nghi(60);
    await trang(M, () => document.querySelector('#attp-report [data-thu-lai]').click());
    await xong(M);
    await trang(M, (v) => { window.scrollTo(0, v - 60); }, toi);
    await nghi(60);
    const roi = await cho(M);
    await sang(M, '/tet');
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: quay lại (${y}px) đúng lúc báo cáo tháng hỏng, trang dừng ở ${toi}px; cuộn lên, bấm Thử lại, xem tới ${roi}px rồi đi → quay lại lần nữa thì về ${roi}px, không phải chỗ đọc trước đó`,
        toi > 300 && toi < y - 60 && gan(roi, toi - 60) && gan(await cho(M), roi), J([y, toi, roi, await cho(M)]));

    // Trang tự ngắn lại lúc đang tải: phần tổng quan phía trên hỏng từ lúc đọc; quay lại thì khung chờ của nó cao hơn câu báo lỗi nên trang đã theo xuống,
    // rồi nó lại hỏng. Câu trả lời đó được giữ tới khi đo xong: máy đang nặng cũng không đo muộn
    M.hong = (route, t) => (t.endsWith('get_overview') ? frappe(403, 'PermissionError', AN)(route, t) : false);
    await sang(M, '/tet');
    await sang(M, '/attp');
    y = await cuon(M, 1);
    const o2 = await oDau(M, 'attp-report');
    await sang(M, '/tet');
    let traLoi;
    const giu = new Promise((ok) => { traLoi = ok; });
    M.tre = (t) => (t.endsWith('get_overview') ? giu : 0);
    await M.page.goBack();
    await M.page.waitForSelector('#attp-report table');
    await nghi(300);
    const [dai, luc] = [await cho(M), await oDau(M, 'attp-report')];
    traLoi();
    await M.page.waitForSelector('#attp-overview [data-loi]');
    await nghi(30);
    const tut = await cho(M);
    await xong(M);
    M.hong = null;
    M.tre = 0;
    kiem(`${ten}: quay lại (${y}px), đang tải thì khối phía trên hỏng nên trang ngắn lại (${dai} → ${tut}px) → báo cáo tháng đang đọc vẫn đứng yên trên màn hình`,
        gan(luc, o2) && dai > y + 150 && tut < dai - 150 && gan(await oDau(M, 'attp-report'), o2) && gan(await cho(M), y), J([o2, luc, dai, tut, await oDau(M, 'attp-report'), await cho(M)]));

    // Khối phía trên hỏng, bấm Thử lại ở đó, trong lúc chờ bấm vào bảng bên dưới: khối trên vừa hiện ra là bảng đã phải đứng yên, không đợi tải xong hết
    await sang(M, '/san-xuat');
    await dua(M, 'sh-items', 250);
    await sang(M, '/tet');
    M.hong = hong('get_compare');
    await M.page.goBack();
    await xong(M);
    M.hong = null;
    M.tre = 900;
    await trang(M, () => document.querySelector('#sh-cmp [data-thu-lai]').click());
    await nghi(150);
    const o3 = [await oDau(M, 'sh-items'), await cham('#sh-items', 'a, button, select, input')];
    await M.page.waitForSelector('#sh-cmp-now');
    o3.push(await oDau(M, 'sh-items'));
    await xong(M);
    M.tre = 0;
    o3.push(await oDau(M, 'sh-items'));
    kiem(`${rong}px Sản xuất: quay lại đúng lúc phần đối chiếu hỏng, bấm Thử lại, trong lúc chờ bấm vào bảng bên dưới → phần đối chiếu vừa hiện ra, bảng vẫn đứng yên`,
        o3[0] > 80 && o3[1] && gan(o3[2], o3[0]) && gan(o3[3], o3[0]), J(o3));
    await dong(M, `${rong}px, bấm trong lúc giữ chỗ`);
}

/** Đổi tháng trong màn (không qua đường dẫn) rồi cuộn xuống xem trong lúc chờ: số về thì trang không bị kéo lên, con trỏ bàn phím vẫn ở nút vừa dùng.
 *  Máy tính tự neo cuộn nên chỗ cuộn nhích theo phần phía trên vài px. */
async function nhomDoiThang(rong) {
    const M = await mo({ rong, duong: '#/san-xuat' }), sai = [], xem = [];
    const o = () => trang(M, () => [document.activeElement?.id || document.activeElement?.dataset.section, Math.round(window.scrollY)]);
    for (const [r, id] of [['/san-xuat', 'sh-prev'], ['/nhap-tp', 'nt-thang'], ['/kiem-ke', 'kk-thang'], ['/van-chuyen', 'vc-thang']]) {
        await sang(M, r);
        const n = M.goi.length;
        M.tre = 700;
        await trang(M, (i) => {
            const e = document.getElementById(i);
            e.focus();
            if (e.tagName === 'SELECT') { e.selectedIndex = e.selectedIndex ? 0 : 1; e.dispatchEvent(new Event('change', { bubbles: true })); } else e.click();
        }, id);
        await nghi(250);
        const xa = await trang(M, (i) => { window.scrollBy(0, document.getElementById(i).getBoundingClientRect().bottom + 60); return Math.round(window.scrollY); }, id);
        await nghi(100);
        const cho1 = M.ban;
        await xong(M);
        M.tre = 0;
        const sau = await o();
        xem.push(xa);
        if (!(cho1 && xa > 80 && M.goi.length > n && sau[0] === id && Math.abs(sau[1] - xa) < 40)) sai.push([r, cho1, M.goi.length - n, xa, sau]);
    }
    kiem(`${rong}px: đổi tháng ở Báo cáo sản xuất, Nhập TP, Kiểm kê, Vận chuyển rồi cuộn xuống trong lúc chờ (${xem.join(', ')}px) → có số thì trang không bị kéo lên, con trỏ vẫn ở ô vừa dùng`, !sai.length, J(sai));

    await sang(M, '/an-mang');
    const [khoa, yA] = await trang(M, () => { const e = document.querySelector('#am-body [data-section]'); e.focus(); return [e.dataset.section, window.scrollY]; });
    let gui = 0;
    M.hong = async (route, t) => {
        if (!t.endsWith('sections.set_hidden')) return false;
        gui++;
        await nghi(500);
        await route.fulfill({ json: { message: { hidden: [khoa] } } });
        return true;
    };
    await trang(M, () => document.activeElement.click());
    await nghi(150);
    const yB = await trang(M, () => { window.scrollTo(0, document.documentElement.scrollHeight); return Math.round(window.scrollY); });
    await xong(M);
    await nghi(150);
    M.hong = null;
    const cuoi = await o();
    kiem(`${rong}px: Ẩn / hiện mảng: gạt một công tắc rồi cuộn xuống trong lúc chờ (${yA} → ${yB}px) → lưu xong thì trang đứng yên, con trỏ vẫn ở công tắc đó`, gui === 1 && yB > 200 && cuoi[0] === khoa && gan(cuoi[1], yB), J([gui, khoa, cuoi]));
    await dong(M, `${rong}px, đổi tháng`);
}

/** Điện thoại xoay ngang, màn hình thấp: trang báo lỗi của hai màn tự giữ chỗ dài hơn màn hình. */
async function nhomNgang() {
    const M = await mo({ rong: 740, cao: 360, duong: '#/cong-no' }), sai = [];
    for (const r of ['/cong-no', '/phai-tra']) {
        await sang(M, r);
        const y = await cuon(M, 0.5);
        await sang(M, '/tet');
        M.hong = may500;
        await M.page.goBack();
        await xong(M);
        let nut = null;
        for (let n = 0; n < 15 && !(nut = await nutDangThay(M)); n++) await nghi(100);
        M.hong = null;
        if (nut) await M.page.mouse.click(...nut);
        await nghi(50);
        await xong(M);
        if (!nut || y < 200 || await cho(M) !== y) sai.push([r, y, nut, await cho(M)]);
    }
    kiem('740x360px: Phải thu, Phải trả đang đọc dở, quay lại đúng lúc máy chủ bận → thấy ngay câu báo và nút; bấm nút → về đúng chỗ', !sai.length, J(sai));
    await dong(M, '740x360px, thử lại');
}

/** Đường dẫn chọn sẵn bộ lọc của danh sách công nợ, mở ở một tab nền: trình duyệt để dành mọi khung hình tới lúc người xem mở tab đó ra.
 *  Rồi tải lại ở tab đang xem của một máy bận: khung hình đầu cũng tới sau câu trả lời của máy chủ (sessionStorage.__ban). */
async function nhomNen(rong) {
    const M = await mo({ rong, duong: '#/cong-no?loc=tra-truoc', doi: false, truoc: (p) => p.addInitScript(() => {
        const that = window.requestAnimationFrame.bind(window), danh = [];
        window.__an = true;
        Object.defineProperty(document, 'hidden', { get: () => window.__an && !sessionStorage.getItem('__ban') });
        window.requestAnimationFrame = (f) => (window.__an ? danh.push(f) : that(f));
        window.__hien = () => { window.__an = false; danh.splice(0).forEach((f) => that(f)); };
    }) });
    await xong(M);
    const nen = await cho(M);
    await trang(M, () => window.__hien());
    await nghi(200);
    await xong(M);
    kiem(`${rong}px: mở ở tab nền một đường dẫn chọn sẵn bộ lọc → lúc mở tab ra vẫn đứng ở danh sách (${nen}px)`, nen > 100 && await cho(M) === nen, `${await cho(M)}`);
    const y = await cuon(M, 0.4);
    await trang(M, () => { sessionStorage.setItem('__ban', '1'); const { bcCho, ...con } = history.state; history.replaceState(con, ''); });
    await M.page.reload();
    await xong(M);
    const truoc = await cho(M);
    await trang(M, () => window.__hien());
    await nghi(200);
    await xong(M);
    kiem(`${rong}px: danh sách công nợ mở từ trước lần cập nhật, tải lại trang ở máy bận → vẫn ở ${y}px`, y > 100 && truoc === y && await cho(M) === y, J([truoc, await cho(M)]));
    const ban = [];
    for (const tu of ['/phai-tra', '/cong-no']) {
        await sang(M, tu);
        await trang(M, () => { window.__an = true; });
        await sang(M, '/cong-no?loc=tra-truoc');
        ban.push(await cho(M));
        await trang(M, () => window.__hien());
        await nghi(200);
        ban.push(await cho(M));
    }
    kiem(`${rong}px: đang ở Phải trả, hay ở ngay Phải thu, bấm một đường dẫn chọn sẵn bộ lọc ở máy bận → vẫn xuống thẳng danh sách`, ban.every((x) => x === nen), J([nen, ban]));

    // Như trên mà trang chưa tải thư viện biểu đồ lần nào: màn đã xuống tới danh sách, còn đợi thư viện, thì khung hình đầu mới tới
    await sang(M, '/phai-tra');
    let giao;
    const thuVien = new Promise((r) => { giao = r; });
    await M.page.route(/jsdelivr\.net\/.*chart\.umd/, async (r) => { await thuVien; await r.fallback(); });
    await M.page.reload();
    await xong(M);
    await trang(M, () => window.__hien());
    await nghi(200);
    await trang(M, () => { window.__an = true; location.hash = '#/cong-no?loc=tra-truoc'; });
    await M.page.waitForFunction(() => document.querySelector('#cn-khach .bc-cn-khoi'), null, { polling: 30 });
    const doiTep = [await cho(M)];
    await trang(M, () => window.__hien());
    await nghi(300);
    doiTep.push(await cho(M));
    giao();
    await xong(M);
    doiTep.push(await cho(M));
    kiem(`${rong}px: bấm một đường dẫn chọn sẵn bộ lọc ở máy bận, thư viện biểu đồ về chậm → vẫn ở danh sách`, doiTep.every((x) => x === nen), J([nen, doiTep]));

    // Có số, trang đã theo khối đang đọc tới chỗ mới rồi khung hình mới tới: không được bị kéo về chỗ lúc còn chờ
    await sang(M, '/tong-quan');
    await trang(M, () => window.scrollBy(0, document.getElementById('tq-ss-customers').getBoundingClientRect().top - 150));
    await nghi(200);
    const oBang = () => trang(M, () => Math.round(document.getElementById('tq-ss-customers').getBoundingClientRect().top)), yBang = await cho(M);
    await sang(M, '/tet');
    await trang(M, () => { window.__an = true; });
    M.hong = (route, t) => (/get_summary|get_item_groups/.test(t) ? may500(route, t) : false);
    await M.page.goBack();
    await xong(M);
    const bang = [await oBang()];
    await trang(M, () => window.__hien());
    await nghi(400);
    bang.push(await oBang());
    M.hong = null;
    kiem(`${rong}px Tổng quan: quay lại (${yBang}px), hai phần phía trên hỏng, máy bận nên khung hình tới sau khi có số → bảng đang đọc vẫn đứng yên trên màn hình`,
        Math.abs(await cho(M) - yBang) > 100 && bang.every((x) => Math.abs(x - 150) < 3), J([bang, await cho(M)]));

    // Vừa tải lại trang, khung hình đầu chưa tới mà người xem đã tự cuộn: không kéo ngược họ
    await M.page.click('#bc-btn-refresh');
    await nghi(50);
    await xong(M);
    await trang(M, () => window.scrollBy(0, document.getElementById('tq-ss-customers').getBoundingClientRect().top - 150));
    await nghi(200);
    const yTai = await cho(M);
    M.tre = 400;
    await M.page.reload({ waitUntil: 'commit' });
    await M.page.waitForFunction(() => document.querySelector('.bc-giu-cho'), null, { polling: 30 });
    const tuCuon = await trang(M, () => { window.scrollBy(0, -80); return Math.round(window.scrollY); });
    await xong(M);
    await trang(M, () => window.__hien());
    await nghi(300);
    M.tre = 0;
    kiem(`${rong}px: tải lại Tổng quan (${yTai}px) ở máy bận, khung hình đầu chưa tới đã tự cuộn lên 80px → không bị kéo ngược`,
        yTai > 200 && tuCuon === yTai - 80 && Math.abs(await oBang() - 230) < 3, J([yTai, tuCuon, await cho(M), await oBang()]));
    await dong(M, `${rong}px, tab nền`);
}
const dangKhoa = () => getComputedStyle(document.documentElement).overflowY === 'hidden';
/** Điện thoại: vuốt mạnh, trang còn trôi theo đà thì đã bấm Quay lại, hay đã sang màn khác. */
async function nhomVuot() {
    const M = await mo({ rong: 390, cao: 740, duong: '#/cong-no' }), cdp = await M.ctx.newCDPSession(M.page), sai = [];
    const cham = (type, y) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x: 190, y }] });
    const khach = await trang(M, () => document.querySelector('.bc-cn-khoi tbody a[data-cn-ma]').getAttribute('href').slice(1));
    const vuot = async (ms) => {
        await cham('touchStart', 700);
        for (let i = 1; i <= 8; i++) { await cham('touchMove', 700 - i * 75); await nghi(6); }
        await cham('touchEnd');
        await nghi(ms);
    };
    let troi = 0, luot = 0;
    // Máy bận thì có lượt trang dừng trước khi kịp bấm: vuốt lại tới khi đủ bốn lượt còn trôi.
    for (let vong = 0; vong < 4 && troi < 4; vong++) for (const [a, b] of [['/nhap-tp', '/ngay'], ['/cong-no', khach]]) for (const ms of [30, 70, 110, 150, 190]) {
        luot++;
        await sang(M, a);
        const y = await cuon(M, 0.5);
        await sang(M, b);
        await vuot(ms);
        troi += await trang(M, async () => { const y0 = scrollY; await new Promise((r) => { requestAnimationFrame(() => requestAnimationFrame(r)); }); const d = scrollY - y0; history.back(); return d > 3; });
        await nghi(100);
        await xong(M);
        await nghi(300);
        const ve = [await cho(M), await trang(M, dangKhoa)];
        // Đang trôi mà sang màn khác bằng đường dẫn thì màn mới ở đầu trang
        await vuot(ms);
        await sang(M, '/tet');
        await nghi(300);
        if (Math.abs(ve[0] - y) > 1 || ve[1] || await cho(M)) sai.push([a, ms, y, ...ve, await cho(M)]);
    }
    kiem(`390px: vuốt mạnh, trang còn trôi (${troi}/${luot} lượt) thì Quay lại vẫn về đúng chỗ, sang màn khác vẫn từ đầu trang, xong thì trang cuộn được như thường`, troi >= 4 && !sai.length, J([troi, sai]));
    // Trang còn trôi mà máy bận: tin cuộn chưa tới nơi thì đã sang màn khác. Khoá luồng chính 0,25 giây rồi đổi địa chỉ trong cùng một việc
    const banMay = [];
    for (const ms of [30, 110]) {
        await sang(M, '/ngay');
        await vuot(ms);
        const luc = await trang(M, () => { const y0 = Math.round(scrollY), t = performance.now(); while (performance.now() - t < 250); location.hash = '#/tet'; return y0; });
        await nghi(100);
        await xong(M);
        await nghi(200);
        banMay.push([luc, await cho(M), await trang(M, dangKhoa)]);
    }
    kiem('390px: vuốt mạnh, trang còn trôi mà máy bận 0,25 giây rồi sang màn khác → màn mới vẫn ở đầu trang', banMay.every(([a, b, c]) => a > 200 && b === 0 && !c), J(banMay));
    // Chạm lần đầu chỉ dừng đà (trình duyệt không tính là bấm), chạm lần nữa vào menu thì sang màn
    await sang(M, '/nhap-tp');
    await cuon(M, 0.3);
    const o = await trang(M, () => { const r = document.querySelector('#bc-bottom-nav a[href="#/tong-quan"]').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; });
    await vuot(60);
    for (let i = 0; i < 2; i++) {
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [o] });
        await cham('touchEnd');
        await nghi(60);
    }
    await M.page.waitForFunction(() => location.hash === '#/tong-quan', null, { timeout: 5000 });
    await xong(M);
    await nghi(300);
    kiem('390px: chạm dừng đà rồi chạm vào menu: màn mới từ đầu trang, cuộn được như thường', await cho(M) === 0 && await cuon(M, 0.5) > 200, `${await cho(M)}`);
    // Đang khoá để trang hết trôi mà mở ngay menu "Thêm" (hộp thoại cũng khoá trang phía sau)
    await sang(M, '/cong-no');
    const y = await cuon(M, 0.5), moThem = await trang(M, async () => {
        const nghi = () => new Promise((r) => { requestAnimationFrame(() => requestAnimationFrame(r)); }), khoa = (e) => getComputedStyle(e).overflowY === 'hidden';
        window.scrollBy(0, -1);
        await nghi();   // tin cuộn đã tới
        window.BC.router.reload();   // như Thử lại, Làm mới, mà không phải đợi máy chủ
        const luc = khoa(document.documentElement), ra = new Set();
        document.getElementById('bc-nav-more').click();
        for (let i = 0; i < 20; i++) { await nghi(); ra.add(Math.round(scrollY)); }
        return [luc, [...ra], khoa(document.documentElement), khoa(document.body)];
    });
    await xong(M);
    await M.page.keyboard.press('Escape');
    await nghi(500);
    kiem(`390px: vừa cuộn (${y}px) thì màn tải lại, mở ngay "Thêm" → trang phía sau đứng yên và không cuộn được, đóng lại vẫn ở chỗ đó, chỗ đó vẫn được nhớ`,
        y > 200 && J(moThem) === J([true, [y], false, true]) && J(await trang(M, () => [Math.round(scrollY), history.state.bcCn.y, getComputedStyle(document.body).overflowY])) === J([y, y, 'visible']),
        J([y, moThem, await trang(M, () => [Math.round(scrollY), history.state.bcCn, getComputedStyle(document.body).overflowY])]));
    await dong(M, '390px, đà vuốt');
}
/** Màn đang tự trượt êm tới một khối (Theo ngày: bấm một ngày) thì người xem đã sang màn khác: màn mới vẫn phải ở đầu trang. */
async function nhomTruot(rong) {
    const M = await mo({ rong, cao: 320, duong: '#/ngay' }), sau = [];
    const y = await cuon(M, 0.4);
    await trang(M, () => { window.__truot = 100; });
    await sang(M, '/tet');
    const moi = await cho(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${rong}px: trình duyệt còn đẩy thêm một bước trượt sau khi sang màn khác → màn mới vẫn ở đầu trang, quay lại vẫn về ${y}px`, y > 200 && moi === 0 && await cho(M) === y, J([moi, await cho(M)]));
    await trang(M, () => { window.__truot = 0; });
    for (const ms of [40, 80, 160, 320, 480]) {
        await sang(M, '/tong-quan');
        await sang(M, '/ngay');
        await trang(M, () => document.querySelector('#ng-cal [data-cal-date]').click());
        await nghi(ms);
        await sang(M, '/tet');
        sau.push(await cho(M));
    }
    kiem(`${rong}px: Theo ngày đang trượt tới chi tiết của ngày vừa bấm thì sang màn khác → màn mới ở đầu trang (5 lượt)`, sau.every((x) => x === 0), J(sau));
    await dong(M, `${rong}px, trượt êm`);
}

// ─── Nhiều mục lịch sử của một màn; hai màn công nợ ──────────────────────────
async function nhomMuc(rong) {
    const M = await mo({ rong, duong: '#/nhap-tp' }), ten = `${rong}px`;
    const di = async (r) => { const y = await bamMenu(M, r); await xong(M); return y; };
    const y1 = await cuon(M, 0.3), m1 = await di('/ngay'), y2 = await cuon(M, 0.5), m2 = await di('/nhap-tp'), y3 = await cuon(M, 0.8), m3 = await di('/tet');
    const lui = [];
    for (let i = 0; i < 3; i++) { await M.page.goBack(); await xong(M); lui.push(await cho(M)); }
    await M.page.evaluate(() => history.go(2));
    await nghi(100);
    await xong(M);
    kiem(`${ten}: Nhập TP mở hai lần, mỗi lần một chỗ (${y1}, ${y3}px), giữa là Theo ngày (${y2}px): lùi từng bước, nhảy hai bước đều đúng chỗ`,
        !m1 && !m2 && !m3 && new Set([y1, y2, y3]).size === 3 && J(lui) === J([y3, y2, y1]) && await cho(M) === y3, J([m1, m2, m3, [y1, y2, y3], lui, await cho(M)]));
    // Nhảy hai bước vừa rồi tới mục trùng địa chỉ: trình duyệt không báo đổi địa chỉ, router phải tự vẽ lại thì chỗ mới mới được nhớ.
    const y4 = await cuon(M, 0.55);
    await di('/tet');
    await M.page.goBack();
    await xong(M);
    const ve4 = await cho(M);
    await M.page.click('#bc-btn-refresh');
    await nghi(50);
    await xong(M);
    kiem(`${ten}: cuộn tiếp tới ${y4}px, sang màn khác rồi quay lại, rồi Làm mới: vẫn ở đó`, y4 !== y3 && ve4 === y4 && await cho(M) === y4, J([ve4, await cho(M)]));
    await M.page.reload();
    await xong(M);
    const nhay = [];
    for (const n of [-2, 2]) { await M.page.evaluate((x) => history.go(x), n); await nghi(100); await xong(M); nhay.push(await cho(M)); }
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: tải lại trang rồi mới nhảy hai bước, mới lùi: vẫn về ${y1}, ${y4}, ${y2}px`, J([...nhay, await cho(M)]) === J([y1, y4, y2]), J([nhay, await cho(M)]));

    // Máy bận: bấm liền hai màn, màn giữa chưa kịp hiện nên không có chỗ nào để nhớ
    await di('/ngay');
    const truoc = await cuon(M, 0.5);
    await trang(M, () => { location.hash = '#/nhap-tp'; location.hash = '#/tet'; });
    await nghi(50);
    await xong(M);
    const lien = [await cho(M)];
    for (let i = 0; i < 2; i++) { await M.page.goBack(); await xong(M); lien.push(await cho(M)); }
    kiem(`${ten}: bấm liền hai màn khi máy bận: màn cuối ở đầu trang; lùi lại, màn giữa cũng ở đầu trang, màn đầu về ${truoc}px`, truoc > 200 && J(lien) === J([0, 0, truoc]), J(lien));

    // Hộp thoại, bảng "Thêm" đang mở mà bấm Quay lại: hộp đóng, màn trước cuộn được
    const hop = [];
    for (const nut of M.hep ? ['#sx-cal [data-cal-date]', '#bc-nav-more'] : ['#sx-cal [data-cal-date]']) {
        await di('/sx-tet');
        await M.page.click(nut);
        await M.page.waitForSelector('.bc-modal-content');
        await M.page.goBack();
        await xong(M);
        const y0 = await cho(M);
        await M.page.mouse.move(rong / 2, 300);
        await M.page.mouse.wheel(0, -120);
        await nghi(300);
        hop.push([!!await M.page.$('.bc-modal-content'), y0, y0 - await cho(M)]);
    }
    kiem(`${ten}: đang mở hộp thoại mà bấm Quay lại: hộp đóng, màn trước ở đúng chỗ và cuộn được`, hop.length === (M.hep ? 2 : 1) && hop.every(([con, , d]) => !con && d === 120) && hop[0][1] === truoc, J([truoc, hop]));

    await di('/cong-no');
    const no = await cuon(M, 0.5);
    await trang(M, () => { window.__dau = null; document.querySelector('.bc-cn-khoi tbody a[data-cn-ma]').click(); });
    const moKhach = await dau(M);
    await xong(M);
    const oKhach = [await cho(M), await trang(M, () => location.hash.includes('khach='))];
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: từ danh sách công nợ (${no}px) mở một khách: từ đầu trang ngay từ lúc bấm; quay lại đúng chỗ`, moKhach === 0 && oKhach[0] === 0 && oKhach[1] && await cho(M) === no,
        J([moKhach, oKhach, await cho(M)]));
    // Mục lịch sử do bản trước để lại: có chỗ của màn công nợ mà chưa có số.
    await trang(M, () => { const { bcCho, ...con } = history.state; history.replaceState(con, ''); });
    await M.page.reload();
    await xong(M);
    kiem(`${ten}: danh sách công nợ mở từ trước lần cập nhật, tải lại trang vẫn ở ${no}px`, await cho(M) === no, `${await cho(M)}`);
    const moNo = await di('/phai-tra'), tra = await cuon(M, 0.5), moNgay = await di('/ngay');
    await M.page.goBack();
    await xong(M);
    const luiTra = await cho(M);
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: hai màn công nợ mở từ đầu trang, quay lại đúng chỗ (${no}, ${tra}px)`, !moNo && !moNgay && no > 100 && luiTra === tra && await cho(M) === no,
        J([moNo, moNgay, no, tra, luiTra, await cho(M)]));

    // Đường dẫn trong trang tới một màn khác, có kèm tham số
    await di('/nhap-tp');
    const y5 = await cuon(M, 0.5);
    await trang(M, () => { window.__dau = null; location.hash = '#/ngay?m=2026-09'; });
    const kem = [await dau(M), (await xong(M), await cho(M))];
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: đang ở ${y5}px, bấm đường dẫn #/ngay?m=2026-09: màn mới từ đầu trang; Quay lại về ${y5}px`, y5 > 200 && J(kem) === J([0, 0]) && await cho(M) === y5, J([kem, await cho(M)]));
    // Mục menu trỏ tới đúng địa chỉ đang xem: chỉ có popstate, không có lượt vẽ nào. Chrome vẫn giữ history.state, theo chuẩn thì trình duyệt xoá nó.
    await trang(M, () => document.querySelector('#bc-sidebar a[data-route="/nhap-tp"]').click());
    await nghi(100);
    await trang(M, () => { history.replaceState(null, ''); window.dispatchEvent(new PopStateEvent('popstate')); });
    await xong(M);
    const yLai = await cho(M), y6 = await cuon(M, 0.7);
    await di('/tet');
    await M.page.goBack();
    await xong(M);
    kiem(`${ten}: bấm mục menu trỏ tới đúng địa chỉ đang xem thì trang đứng yên; cuộn tiếp tới ${y6}px, sang màn khác rồi quay lại vẫn về ${y6}px`, yLai === y5 && y6 !== y5 && await cho(M) === y6,
        J([y5, yLai, await cho(M)]));
    await dong(M, `${ten}, nhiều mục`);

    // Vỏ mở từ trước lần cập nhật chưa biết màn mới: tự tải lại trang rồi mở màn đó từ đầu trang
    const N = await mo({ rong, duong: '#/nhap-tp', doi: false, truoc: (p) => p.route('**/shell.js*', async (r) => {
        const t = await r.fetch();
        await r.fulfill({ response: t, body: (await t.text()).replace(/ {4}'\/thang': [^\n]+\n/, '') });
    }, { times: 1 }) });
    await xong(N);
    const yN = await cuon(N, 0.7), biet = await trang(N, () => { window.__cu = true; return !!document.querySelector('#bc-sidebar a[data-route="/thang"]'); });
    await trang(N, () => { location.hash = '#/thang'; });
    await N.page.waitForFunction(() => !window.__cu && document.getElementById('bc-header-status')?.textContent.startsWith('Hoàn thành'));
    await xong(N);
    const oMoi = [await cho(N), await trang(N, () => location.hash)];
    await N.page.goBack();
    await xong(N);
    kiem(`${ten}: đang ở ${yN}px của một màn, bấm đường dẫn tới màn có sau lần cập nhật → tự tải lại, màn đó từ đầu trang; Quay lại về ${yN}px`, !biet && yN > 200
        && J(oMoi) === J([0, '#/thang']) && await cho(N) === yN, J([biet, oMoi, await cho(N)]));
    await dong(N, `${ten}, màn có sau lần cập nhật`);
}

// ─── Nhớ lựa chọn ────────────────────────────────────────────────────────────
const lui = async (M) => { await M.page.goBack(); await xong(M); };
const tien = async (M) => { await M.page.goForward(); await xong(M); };
const lamMoi = async (M) => { await M.page.click('#bc-btn-refresh'); await nghi(50); await xong(M); };
const taiLai = async (M) => { await M.page.reload(); await xong(M); };
/** Các ô chọn, ô ngày, ô tìm, thẻ con và công tắc của màn đang để gì. */
const luaChon = (M) => trang(M, () => Object.fromEntries([...[...document.querySelectorAll('#bc-view :is(select, input)[id]')].map((e) => [e.id, e.type === 'checkbox' ? e.checked : e.value]),
    ...[...document.querySelectorAll('#bc-view [aria-selected="true"], #bc-view [aria-expanded="true"]')].map((e, i) => [`thẻ ${i}`, e.textContent.replace(/\s+/g, ' ').trim().slice(0, 40)]),
    ...[...document.querySelectorAll('#bc-view .bc-cal-title')].map((e) => ['lịch', e.textContent])]));
/** Mỗi bảng của màn là [khối của nó, chữ trong bảng]: mũi tên sắp xếp, số trang, các dòng đang hiện đều là chữ. */
const cacBang = (M) => trang(M, () => [...document.querySelectorAll('#bc-view [data-dt], #sp-list')].map((e) => [e.closest('#bc-view [id]').id, e.textContent.replace(/\s+/g, ' ').trim()]));
const bangKhac = (a, b) => (a.length !== b.length ? `${a.length} bảng ≠ ${b.length}` : a.map(([id, chu], i) => (b[i][1] === chu ? '' : `${id}: ${chu.slice(0, 160)} ≠ ${b[i][1].slice(0, 160)}`)).filter(Boolean).join(' | '));
/** Mọi thứ người xem thấy lúc rời màn: chỗ cuộn, tiêu đề nằm đâu, lựa chọn, bảng. */
const anh = async (M) => ({ y: await cho(M), canh: await canh(M), chon: await luaChon(M), bang: await cacBang(M) });
const lechAnh = (a, b) => [Math.abs(a.y - b.y) < 3 ? '' : `cuộn ${a.y} ≠ ${b.y}`, lechCanh(b.canh, a.canh), J(a.chon) === J(b.chon) ? '' : `${J(a.chon)} ≠ ${J(b.chon)}`, bangKhac(a.bang, b.bang)].filter(Boolean).join(' · ');

/** Các màn `KHUNG_MAN` (trống: mọi màn trong menu) mà khớp với `loc`; hai màn công nợ tự giữ trạng thái, có bộ kiểm riêng. */
const manXet = async (M, phan, tong, loc = () => true) => (CHI_MAN.length ? CHI_MAN : await cacMan(M)).filter((r) => !/cong-no|phai-tra/.test(r) && loc(r)).filter((_, i) => i % tong === phan);
const moMan = async (M, r) => { if (!await trang(M, (d) => location.hash.split('?')[0] === `#${d}`, r)) { await bamMenu(M, r); await xong(M); } };
/** Rời màn rồi Quay lại, bấm Làm mới, tải lại trang: lần nào khác lúc rời thì khác ở đâu. */
async function diVe(M, r, roi) {
    const kq = [];
    for (const [viec, lam] of [['Quay lại', async () => { await bamMenu(M, r === '/thang' ? '/tet' : '/thang'); await xong(M); await lui(M); }], ['Làm mới', () => lamMoi(M)], ['F5', () => taiLai(M)]]) {
        await lam();
        const lech = lechAnh(roi, await anh(M));
        if (lech) kq.push(`${viec}: ${lech}`);
    }
    return kq;
}

/** Bảng chỉ có một trang và không cột nào sắp được thì không có gì để nhớ. Bảng khác mà quên đặt tên (tham số nho của dataTable) thì trượt ở đây. */
const MOT_TRANG = ['ng-kenh-table', 'kk-dc', 'kk-don', 'hd-am'];
/** Dữ liệu mẫu ít dòng: ở đây một trang chỉ có một dòng, để bảng nào cũng có trang sau. Bảng không tên mà vốn hơn mười dòng một trang (mười hai tháng) thì để nguyên. */
async function nhomBang(rong, phan, tong) {
    const M = await mo({ rong, truoc: (p) => p.route(/components\/data-table\.js|views\/san-pham\.js/, async (r) => {
        const t = await r.fetch(), cu = await t.text(), nay = cu.replace('opts.pageSize || 10', '(opts.nho || (opts.pageSize || 10) <= 10 ? 1 : 1000)').replace('const PAGE = 10', 'const PAGE = 1');
        await r.fulfill({ response: t, body: nay === cu ? 'throw new Error("không rút ngắn được trang của bảng")' : nay });
    }) });
    let soBang = 0;
    for (const r of await manXet(M, phan, tong)) {
        await moMan(M, r);
        const dau1 = await cacBang(M);
        const doi = await trang(M, (mot) => [...document.querySelectorAll('#bc-view [data-dt], #sp-list')].map((e) => {
            const id = e.closest('#bc-view [id]').id, cot = [...e.querySelectorAll('[data-dt-sort]')];
            if (!cot.length && mot.includes(id)) return '';
            (cot.filter((c) => !c.classList.contains('bc-sorted')).pop() || cot[0])?.click();
            const sau = e.querySelector(':is([data-dt-page][data-dir="1"], [data-sp-page="1"]):not([disabled])');
            sau?.click();
            return cot.length || sau ? id : '';
        }).filter(Boolean), MOT_TRANG);
        if (!doi.length) continue;
        await xong(M);
        await cuon(M, 0.6);
        const roi = await anh(M), kq = await diVe(M, r, roi);
        await bamMenu(M, r === '/thang' ? '/tet' : '/thang');
        await xong(M);
        await bamMenu(M, r);
        await xong(M);
        const moi = bangKhac(dau1, await cacBang(M));
        soBang += doi.length;
        kiem(`${rong}px ${r}: ${doi.length} bảng (${[...new Set(doi)].join(', ')}) đổi cột sắp xếp, sang trang 2 → Quay lại, Làm mới, F5 y như lúc rời; mở lại từ menu thì như mới`,
            !!bangKhac(dau1, roi.bang) && !kq.length && !moi, J([kq, moi]));
    }
    await dong(M, `${rong}px, nhớ bảng, khúc ${phan + 1}/${tong}`);
    return soBang;
}

/** Đổi lần lượt mọi thứ chọn được của màn, mỗi thứ một lần (đổi tháng xong thì màn vẽ lại, thẻ con ở khối dưới mới hiện) → tên những thứ đã đổi. */
async function doiLuaChon(M) {
    const da = [];
    for (;;) {
        const ten = await trang(M, (cu) => {
            for (const e of document.querySelectorAll('#bc-view :is(select[id], input[type="search"][id], [role="tablist"], [data-cal-nav="-1"], details[id], tr[aria-expanded="false"])')) {
                const t = e.matches('[role="tablist"]') ? `thẻ ${e.dataset.tabs || e.id || e.closest('#bc-view [id]').id}` : e.dataset.calNav ? 'lịch' : e.tagName === 'TR' ? 'dòng mở chi tiết' : e.id;
                if (cu.includes(t) || !(e.matches('[role="tablist"]') ? e.firstElementChild : e).offsetParent || e.disabled) continue;   // hàng thẻ con có khi là display: contents
                if (e.tagName === 'SELECT') {
                    const o = e.options[e.selectedIndex + 1] || e.options[e.selectedIndex - 1];
                    if (!o) continue;
                    e.value = o.value;
                    e.dispatchEvent(new Event('change', { bubbles: true }));
                } else if (e.tagName === 'INPUT') {
                    e.value = 'a';
                    e.dispatchEvent(new Event('input', { bubbles: true }));
                } else if (e.tagName === 'DETAILS') e.querySelector('summary').click();
                else if (e.dataset.calNav || e.tagName === 'TR') e.click();
                else {
                    const the = [...e.querySelectorAll('[role="tab"]')], i = the.findIndex((x) => x.getAttribute('aria-selected') === 'true');
                    if (the.length < 2) continue;
                    the[(i + 1) % the.length].click();
                }
                return t;
            }
            return '';
        }, da);
        if (!ten) return da;
        da.push(ten);
        await nghi(/-q$/.test(ten) ? 350 : 50);   // ô tìm đợi người xem ngừng gõ rồi mới lọc
        await xong(M);
    }
}
async function nhomChon(rong, phan, tong) {
    const M = await mo({ rong });
    let so = 0;
    // Bốn màn quản trị: ô chọn, công tắc ở đó là sửa cấu hình, bấm là lưu
    for (const r of await manXet(M, phan, tong, (x) => !['/an-mang', '/chia-se', '/ai', '/nap-lich-su'].includes(x))) {
        await moMan(M, r);
        const truoc = J(await luaChon(M)), doi = await doiLuaChon(M);
        if (!doi.length) continue;
        await cuon(M, 0.6);
        const roi = await anh(M), kq = await diVe(M, r, roi);
        so += doi.length;
        kiem(`${rong}px ${r}: đổi ${doi.length} lựa chọn (${doi.join(', ')}) → Quay lại, Làm mới, F5 y như lúc rời`, J(roi.chon) !== truoc && !kq.length, J([kq, roi.chon]));
    }
    await dong(M, `${rong}px, nhớ lựa chọn, khúc ${phan + 1}/${tong}`);
    return so;
}

/** Từng tình huống của lịch sử. SX Hàng Tết có tháng của lịch và Theo ngày có chữ tìm là hai thứ chỉ mục lịch sử giữ; tháng của ba màn Kho thì màn vốn giữ qua các lần mở. */
async function nhomNho(rong) {
    const M = await mo({ rong, duong: '#/tet', truoc: (p) => p.addInitScript(() => {
        const goc = history.replaceState;
        window.__ghi = 0;
        history.replaceState = function ghi(...a) { window.__ghi++; if (window.__camGhi) throw new DOMException('quá 100 lần', 'SecurityError'); return goc.apply(this, a); };
    }) }), ten = `${rong}px`;
    const di = async (r) => { await bamMenu(M, r); await xong(M); };
    const o = (id) => trang(M, (i) => document.getElementById(i)?.value, id);
    const lich = () => trang(M, () => document.querySelector('#sx-cal .bc-cal-title')?.textContent);
    const doiLich = async (n = 1) => { for (let i = 0; i < n; i++) { await M.page.click('#sx-cal [data-cal-nav="-1"]'); await nghi(50); await xong(M); } return lich(); };
    const chonThang = async (id, i) => {
        const v = await trang(M, ([x, n]) => document.getElementById(x).options[n].value, [id, i]);
        await M.page.selectOption(`#${id}`, v);
        await nghi(50);
        await xong(M);
        return v;
    };

    await di('/nhap-tp');
    const goc = await o('nt-thang'), a1 = await chonThang('nt-thang', 3), y1 = await cuon(M, 0.5);
    await di('/thang');
    await di('/nhap-tp');
    const b1 = await chonThang('nt-thang', 5), y2 = await cuon(M, 0.7);
    await di('/tet');
    const kq = [];
    for (const buoc of [-1, -2, 2]) { await M.page.evaluate((n) => history.go(n), buoc); await nghi(100); await xong(M); kq.push([await o('nt-thang'), await cho(M)]); }
    await taiLai(M);
    kq.push([await o('nt-thang'), await cho(M)]);
    await M.page.evaluate(() => history.go(-2));
    await nghi(100);
    await xong(M);
    kq.push([await o('nt-thang'), await cho(M)]);
    kiem(`${ten}: Nhập TP mở hai lần, mỗi lần chọn một tháng (${a1}, ${b1}): Quay lại, nhảy hai bước, F5 thì mỗi mục đúng tháng và chỗ của nó`,
        new Set([goc, a1, b1]).size === 3 && J(kq) === J([[b1, y2], [a1, y1], [b1, y2], [b1, y2], [a1, y1]]), J([goc, a1, b1, y1, y2, kq]));

    // Máy chủ chậm: chọn tháng xong đã sang màn khác khi số chưa về
    await di('/kiem-ke');
    M.tre = 1200;
    const c1 = await trang(M, () => document.getElementById('kk-thang').options[3].value);
    await M.page.selectOption('#kk-thang', c1);
    await nghi(80);
    M.tre = 0;
    await di('/tet');
    await lui(M);
    kiem(`${ten}: chọn tháng ${c1} ở Kiểm kê, số chưa về đã sang màn khác: Quay lại vẫn là tháng đó`, await o('kk-thang') === c1, await o('kk-thang'));

    // Máy bận, bấm liền hai màn: màn giữa chưa vẽ ra thì không được nhận lựa chọn của màn trước (cả hai cùng có ô tháng)
    await di('/van-chuyen');
    const macDinh = await o('vc-thang');
    await di('/nhap-tp');
    const d1 = await chonThang('nt-thang', 4);
    await trang(M, () => { location.hash = '#/van-chuyen'; location.hash = '#/tet'; });
    await nghi(50);
    await xong(M);
    await lui(M);
    const giua = await o('vc-thang');
    await lui(M);
    kiem(`${ten}: Nhập TP đang ở tháng ${d1}, bấm liền Vận chuyển rồi Hàng Tết: lùi về Vận chuyển vẫn tháng ${macDinh}, lùi nữa thì Nhập TP vẫn tháng ${d1}`,
        d1 !== macDinh && giua === macDinh && await o('nt-thang') === d1, J([d1, macDinh, giua, await o('nt-thang')]));

    await di('/sx-tet');
    const lich0 = await lich(), lich2 = await doiLich(2);
    await M.page.selectOption('#sx-sort', 'name');
    await M.page.fill('#sx-q', 'a');
    await di('/ngay');   // rời đi ngay, chưa hết 0,2 giây chờ của ô tìm
    const [ghi1, dungLau] = await trang(M, async () => {
        const e = document.getElementById('ng-q');
        let truoc = performance.now(), lau = 0;   // máy bận nên có lúc dừng lâu giữa hai phím: mỗi lần dừng thì được ghi một lần
        window.__ghi = 0;
        for (const x of 'khach hang so mot hai ba bon') {
            e.value += x;
            e.dispatchEvent(new Event('input', { bubbles: true }));
            await new Promise((ok) => { setTimeout(ok, 20); });
            const nay = performance.now();
            if (nay - truoc > 400) lau++;
            truoc = nay;
        }
        return [window.__ghi, lau];
    });
    await M.page.waitForFunction((n) => window.__ghi > n, ghi1, { timeout: 5000 }).catch(() => {});
    await nghi(700);
    const ghi2 = await trang(M, () => window.__ghi), y3 = await cuon(M, 0.5);
    await taiLai(M);
    await lui(M);
    const ve = [await lich(), await o('sx-sort'), await o('sx-q')];
    await tien(M);
    kiem(`${ten}: SX Hàng Tết lùi lịch tới ${lich2}, đổi cách sắp, gõ tìm rồi đi ngay; Theo ngày gõ tìm, F5: Quay lại, Tiến thì cả hai màn còn nguyên`,
        lich2 !== lich0 && J(ve) === J([lich2, 'name', 'a']) && await o('ng-q') === 'khach hang so mot hai ba bon' && await cho(M) === y3, J([lich0, lich2, ve, await o('ng-q'), y3, await cho(M)]));
    kiem(`${ten}: gõ liền 28 chữ chỉ ghi lịch sử một lần, khi đã ngừng gõ (Safari chỉ cho khoảng 100 lần trong 30 giây)`, ghi1 <= dungLau && ghi2 === ghi1 + 1, J([ghi1, dungLau, ghi2]));

    // Bấm nút Quay lại của trình duyệt ngay sau phím cuối: không có cú bấm liên kết nào để kịp ghi
    await M.page.fill('#ng-q', 'xyz');
    await lui(M);
    await tien(M);
    const ngay1 = [await o('ng-q')];
    await taiLai(M);
    ngay1.push(await o('ng-q'));
    // Vừa gõ đã tải lại trang, trong cùng một nhịp: chưa hết nửa giây chờ ghi
    await Promise.all([M.page.waitForEvent('load'), trang(M, () => { const e = document.getElementById('ng-q'); e.value = 'moi'; e.dispatchEvent(new Event('input', { bubbles: true })); location.reload(); }).catch(() => {})]);
    await xong(M);
    await M.page.waitForFunction(() => JSON.stringify(history.state.bcChon).includes('moi'), null, { timeout: 5000 }).catch(() => ngay1.push('không vào history.state'));
    ngay1.push(await o('ng-q'));
    // Điện thoại bỏ trang nằm nền mà không báo: vừa chuyển sang app khác là phải ghi ngay. Bản gửi cho lần tải lại thì dùng xong đã bỏ
    ngay1.push(await trang(M, () => {
        const e = document.getElementById('ng-q');
        e.value = 'nam nen';
        e.dispatchEvent(new Event('input', { bubbles: true }));
        Object.defineProperty(document, 'hidden', { value: true, configurable: true });
        document.dispatchEvent(new Event('visibilitychange'));
        delete document.hidden;
        return [JSON.stringify(history.state.bcChon).includes('nam nen'), sessionStorage.getItem('bc_chon')];
    }));
    await di('/tet');
    await di('/sx-tet');
    await di('/ngay');
    const nhuMoi = [await o('ng-q')];
    await lui(M);
    nhuMoi.push(await lich());
    kiem(`${ten}: gõ xong bấm ngay Quay lại rồi Tiến vẫn còn chữ, F5 cũng còn, gõ xong F5 ngay hay chuyển ngay sang app khác cũng còn; mở từ menu thì ô tìm trống, lịch SX Hàng Tết về ${lich0}`,
        J(ngay1) === J(['xyz', 'xyz', 'moi', [true, null]]) && J(nhuMoi) === J(['', lich0]), J([ngay1, nhuMoi]));

    // Bấm mục menu của đúng màn đang xem: mục cũ bị thay, màn hình đứng yên. Chrome giữ history.state, theo chuẩn thì trình duyệt xoá nó.
    const lich3 = await doiLich(3);
    await trang(M, () => document.querySelector('#bc-sidebar a[data-route="/sx-tet"]').click());
    await nghi(100);
    await trang(M, () => { history.replaceState(null, ''); window.dispatchEvent(new PopStateEvent('popstate')); });
    await xong(M);
    const yen = await lich();
    await di('/tet');
    await lui(M);
    const ve3 = await lich();
    await taiLai(M);
    kiem(`${ten}: đang ở ${lich3} mà bấm lại đúng mục SX Hàng Tết trên menu: màn đứng yên; sang màn khác rồi Quay lại, F5 vẫn ${lich3}`, lich3 !== lich0 && [yen, ve3, await lich()].every((x) => x === lich3),
        J([lich3, yen, ve3, await lich()]));

    // Safari không cho ghi lịch sử nữa: lựa chọn vẫn còn trong trang
    await trang(M, () => { window.__camGhi = true; });
    const lich4 = await doiLich(1);
    await trang(M, () => { location.hash = '#/tet'; });
    await nghi(50);
    await xong(M);
    await trang(M, () => { window.__camGhi = false; });
    await lui(M);
    const ve4 = await lich();
    await nghi(700);
    await taiLai(M);
    kiem(`${ten}: trình duyệt từ chối ghi lịch sử lúc lùi lịch tới ${lich4}: Quay lại vẫn ${lich4}, ghi lại được rồi thì F5 cũng còn`, lich4 !== lich3 && ve4 === lich4 && await lich() === lich4,
        J([lich3, lich4, ve4, await lich()]));

    // Theo ngày ghi tháng lên địa chỉ. Bấm lại mục menu của màn đang xem thì có hai mục trùng địa chỉ: trình duyệt không báo là đã sang mục khác
    const mucNgay = async () => [await trang(M, () => location.hash), await o('ng-q')];
    await di('/ngay');
    await M.page.fill('#ng-q', 'a');
    const trung = [await mucNgay()];
    await di('/ngay');
    trung.push(await mucNgay());
    for (const buoc of [-1, 1, -1]) { await M.page.evaluate((n) => history.go(n), buoc); await nghi(100); await xong(M); trung.push(await mucNgay()); }
    kiem(`${ten}: Theo ngày bấm lại mục menu, hai mục lịch sử trùng địa chỉ: mục sau ô tìm trống, Quay lại thì còn chữ tìm của mục trước, Tiến thì lại trống`,
        new Set(trung.map((x) => x[0])).size === 1 && J(trung.map((x) => x[1])) === J(['a', '', 'a', '', 'a']), J(trung));
    await dong(M, `${ten}, nhớ lựa chọn theo mục`);
}

// ─── Câu báo lỗi ─────────────────────────────────────────────────────────────
const HET_PHIEN = 'Phiên đăng nhập đã hết. Tải lại trang để vào lại.', MANG = 'Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.',
    MAY_CHU = 'Máy chủ gặp lỗi. Thử lại sau ít phút.', CHUA_CAP_NHAT = 'Máy chủ chưa cập nhật xong phần này. Thử lại sau ít phút.',
    TU_CHOI = 'Máy chủ từ chối yêu cầu này. Tải lại trang rồi thử lại.';
const TAI = 'Tải lại trang', THU = 'Thử lại', BD = 'Không tải được biểu đồ';
/** Câu trả lời lỗi đúng dạng của Frappe v16. cau: chữ, hay hàm (tên method) → chữ. */
const frappe = (ma, loai, cau, them) => (route, ten) => route.fulfill({ status: ma, contentType: 'application/json', body: J({ exc_type: loai, ...them,
    ...(cau && { _server_messages: J([J({ message: typeof cau === 'function' ? cau(ten) : cau })]) }) }) }).then(() => true);
const trangHtml = (ma) => (route) => route.fulfill({ status: ma, contentType: 'text/html', body: '<html><body>Bad Gateway</body></html>' }).then(() => true);
const matMang = (route) => route.abort('internetdisconnected').then(() => true);
const PYTHON = "(1062, \"Duplicate entry 'Nhóm thử' for key 'name'\")";   // có dấu mà không phải câu do app soạn
const het401 = frappe(401, 'SessionExpired', ''), may500 = frappe(500, 'IntegrityError', '',
    { exception: `pymysql.err.IntegrityError: ${PYTHON}`, exc: J(['Traceback (most recent call last):']) });
const AN = 'Mảng báo cáo này đang được quản trị ẩn.', THIEU = 'Chưa chọn kho nào trong BC Settings.';
/** [kiểu lỗi, cách giả, câu người xem phải thấy, nút phải có ('' = không nút nào)] */
const LOI = [
    ['hết phiên, lần gọi đầu (401 không kèm câu nào)', het401, HET_PHIEN, TAI],
    ['hết phiên, các lần sau (403 nêu tên hàm)', frappe(403, 'PermissionError', (t) => '<p>You are not permitted to access this resource. Login to access</p>'
        + `<div>Function <strong>${t}</strong> is not whitelisted.</div>`), HET_PHIEN, TAI],
    ['bị từ chối mà không rõ vì sao (403)', frappe(403, 'PermissionError', 'Not permitted'), TU_CHOI, TAI],
    ['đã đăng nhập lại ở thẻ khác, trang còn mã của phiên cũ (400)', frappe(400, 'CSRFTokenError', 'Invalid Request'), HET_PHIEN, TAI],
    ['mất mạng', matMang, MANG, THU],
    ['wifi chờ đăng nhập (200 mà là trang HTML)', trangHtml(200), MANG, THU],
    ['máy chủ lỗi (500 kèm lời của Python)', may500, MAY_CHU, THU],
    ['cổng vào báo 502', trangHtml(502), MAY_CHU, THU],
    ['máy chủ bảo chờ (429)', frappe(429, 'RateLimitExceededError', 'You hit the rate limit because of too many requests. Please try after sometime.'), MAY_CHU, THU],
    ['máy chủ chưa có hàm (417)', frappe(417, 'ValidationError', (t) => `Failed to get method for command ${t} with No module named 'bc.api.x'`), CHUA_CAP_NHAT, THU],
    ['câu của app: mảng bị ẩn (403)', frappe(403, 'PermissionError', AN), AN, ''],
    ['câu của app: thiếu cấu hình (417)', frappe(417, 'ValidationError', THIEU.replace('BC Settings', '<strong>$&</strong>')), THIEU, ''],
];
/** Màn đang báo gì: từng khối lỗi [tiêu đề, câu, các nút], chữ dành cho người viết mã lọt ra màn, khung chờ còn chạy, bề ngang bị tràn;
 *  xau: chỗ khó đọc, khó bấm (câu báo nhạt, nút thấp hay thò khỏi khung biểu đồ, khung biểu đồ trống mà vẫn chiếm chỗ). */
const baoLoi = (M, goc = '#bc-view') => trang(M, (g) => {
    const v = document.querySelector(g), hien = (e) => !!e.offsetParent, sach = (e) => e?.textContent.replace(/\s+/g, ' ').trim() || '';
    return { khoi: [...v.querySelectorAll('.bc-empty')].filter((e) => hien(e) && e.querySelector('.bc-empty-icon')?.textContent === '⚠️')
            .map((e) => [sach(e.querySelector('.bc-empty-title')), sach(e.querySelector('.bc-text-sm')), [...e.querySelectorAll('button, a')].map(sach).join(' / ')]),
        la: v.innerText.match(/bc\.api\S*|whitelist\w*|permitted|Traceback|pymysql\S*|Duplicate|Failed|Invalid|Error|Bad Gateway|fetch|rate limit|undefined|NaN|\[object|Đang tải/g) || [],
        cho: v.querySelectorAll('.bc-skeleton').length, tran: document.documentElement.scrollWidth - innerWidth,
        nutLac: [...v.querySelectorAll('button')].filter((e) => hien(e) && !e.closest('.bc-empty') && /^(Thử lại|Tải lại trang)$/.test(sach(e))).map(sach),
        xau: [...[...v.querySelectorAll('[data-loi]')].filter(hien).flatMap((e) => {
            const nut = e.querySelector('button')?.getBoundingClientRect(), khung = e.closest('.bc-chart-wrap')?.getBoundingClientRect(), toi = !!e.closest('.bc-lv'),
                sang = getComputedStyle(e.querySelector('.bc-text-sm')).color.match(/[\d.]+/g).slice(0, 3).map((x) => (x / 255 <= 0.04045 ? x / 255 / 12.92 : ((x / 255 + 0.055) / 1.055) ** 2.4))
                    .reduce((t, x, i) => t + x * [0.2126, 0.7152, 0.0722][i], 0);
            return [(toi ? sang < 0.3 : 1.05 / (sang + 0.05) < 4.5) && 'câu báo nhạt', nut && nut.height < 39.5 && 'nút thấp', nut && khung && nut.bottom > khung.bottom && 'nút thò khỏi khung'].filter(Boolean);
        }), ...[...v.querySelectorAll('.bc-chart-wrap')].filter((e) => hien(e) && e.getBoundingClientRect().height > 20 && !sach(e) && ![...e.querySelectorAll('canvas')].some((c) => window.Chart?.getChart(c)))
            .map((e) => `khung biểu đồ trống ${e.id}`)] };
}, goc);
const sang = async (M, r) => { await trang(M, (d) => { location.hash = `#${d}`; }, r); await nghi(50); await xong(M); };
/** phan: chia các kiểu lỗi làm `tong` phần để chạy cùng lúc. */
async function nhomLoi(rong, phan, tong, vai = 'qt') {
    const M = await mo({ rong, vai, duong: '#/tet' }), man = await cacMan(M);
    for (const [ten, tra, cau, nut] of LOI.filter((_, i) => i % tong === phan)) {
        M.hong = tra;
        const sai = [];
        for (const r of [...man.filter((x) => x !== '/tet'), '/tet']) {
            await sang(M, r);
            const b = await baoLoi(M);
            if (!b.khoi.length || b.khoi.some(([, c, n]) => c !== cau || n !== nut) || b.la.length || b.cho || b.tran > 0 || b.nutLac.length || b.xau.length) sai.push([r, b]);
        }
        kiem(`${rong}px ${vai === 'qt' ? 'quản trị' : 'người xem'}, ${ten}: ${man.length} màn đều báo "${cau}"${nut ? `, có nút ${nut}` : ', không mời làm gì vô ích'}`,
            man.length >= 20 && !sai.length, J(sai));
    }
    await dong(M, `${rong}px, báo lỗi, phần ${phan + 1}/${tong}`);
}

/** Dấu vết của màn đã hiện đủ: mọi chữ trừ con số (giờ, "3 phút trước" đổi theo lúc chạy), số biểu đồ đã vẽ. Ở Thời gian thực các ô số chạy dần lên:
 *  chờ tới lúc chữ đứng yên. */
async function dauVet(M) {
    for (let cu = '', i = 0; ; i++) {
        const nay = await trang(M, () => ({ chu: document.getElementById('bc-view').innerText,
            ve: [...document.querySelectorAll('#bc-view canvas')].filter((c) => c.offsetParent && c.width > 0).length }));
        if (J(nay) === cu || i > 40) return { ...nay, chu: nay.chu.replace(/\d+([.,]\d+)*/g, '0').replace(/0 (giây|phút|giờ) trước|vừa xong/g, '~').replace(/\s+/g, ' ') };
        cu = J(nay);
        await nghi(120);
    }
}
const khac = (a, b) => { let i = 0; while (i < a.chu.length && a.chu[i] === b.chu[i]) i++;
    return a.ve !== b.ve ? `${a.ve} biểu đồ ≠ ${b.ve}` : a.chu === b.chu ? '' : `…${a.chu.slice(Math.max(0, i - 40), i + 80)} ≠ …${b.chu.slice(Math.max(0, i - 40), i + 80)}`; };
/** Bấm lần lượt mọi nút Thử lại đang có trên màn (khối nào có nút riêng thì phải bấm riêng). */
async function bamThuLai(M) {
    for (let i = 0; i < 6 && await M.page.$('#bc-view [data-thu-lai]'); i++) { await M.page.click('#bc-view [data-thu-lai]'); await nghi(50); await hetCho(M); }
}
/** Nút Thử lại vừa bấm đã được thay (khối vẽ lại), màn đứng yên. */
async function hetCho(M) { await M.page.waitForFunction(() => !document.querySelector('[data-thu-lai]:disabled')); await xong(M); }
async function nhomNut(phan, tong) {
    const M = await mo({ duong: '#/tet' }), man = await cacMan(M);
    let ve = 0;
    for (const r of man.filter((_, i) => i % tong === phan)) {
        M.hong = M.chan = null;
        await sang(M, r === '/tet' ? '/nhan-su' : '/tet');
        await sang(M, r);
        const du = await dauVet(M), san = await baoLoi(M);
        ve += du.ve > 0;

        // Mất mạng → bấm Thử lại khi có mạng; hết phiên → bấm Tải lại trang
        await sang(M, r === '/tet' ? '/nhan-su' : '/tet');
        M.hong = matMang;
        await sang(M, r);
        M.hong = null;
        await bamThuLai(M);
        const thu = khac(du, await dauVet(M));
        await sang(M, r === '/tet' ? '/nhan-su' : '/tet');
        M.hong = het401;
        await sang(M, r);
        M.hong = null;
        await Promise.all([M.page.waitForNavigation(), M.page.click('#bc-view [data-tai-trang]')]);
        await xong(M);
        const tai = khac(du, await dauVet(M));
        kiem(`${r}: mất mạng rồi bấm Thử lại, hết phiên rồi bấm Tải lại trang → hiện đủ như lúc không lỗi`, !san.khoi.length && !san.cho && !thu && !tai, J([san, thu, tai]));

        // Thư viện biểu đồ, bản đồ không tải được (vừa tải lại trang: chưa có gì trong bộ nhớ) → số vẫn đủ, chỉ khung biểu đồ báo
        if (!du.ve && r !== '/tinh-thanh') continue;
        M.chan = /(jsdelivr\.net|unpkg\.com)\/.*(chart|leaflet)/;
        await M.page.reload();
        await xong(M);
        const b = await baoLoi(M), ten = r === '/tinh-thanh' ? 'Không tải được bản đồ' : BD;
        const bang = await trang(M, () => document.querySelectorAll('#bc-view :is(td, .bc-stat, .bc-lv-kpis > *)').length);
        M.chan = null;
        await bamThuLai(M);
        const sau = khac(du, await dauVet(M));
        kiem(`${r}: ${ten.toLowerCase()} → các khối số vẫn hiện, khung nào cũng báo và có Thử lại; có mạng, bấm là vẽ đủ`,
            b.khoi.length === (du.ve || 1) && b.khoi.every((k) => J(k) === J([ten, 'Kiểm tra mạng rồi thử lại.', THU])) && !b.cho && !b.xau.length && bang > 0 && !sau, J([du.ve, b, bang, sau]));
    }
    await dong(M, `nút ở khối lỗi, phần ${phan + 1}/${tong}`);
    return [man.length, ve];
}
/** Giữ lại lời gọi đầu tiên có tên kết thúc bằng một trong `ham` (trống: mọi lời gọi, tới khi M.tre đổi). → hàm thả: thả rồi đợi màn yên. */
function giuLai(M, ...ham) {
    let tha, con = true;
    const treo = new Promise((ok) => { tha = ok; });
    M.tre = ham.length ? (t) => { if (!con || !ham.some((x) => t.endsWith(x))) return 0; con = false; return treo; } : treo;
    return async (tra = null) => { M.hong = tra; M.tre = 0; tha(); await nghi(50); await xong(M); M.hong = null; };
}
/** Mỗi màn: máy chủ chậm nên bấm Làm mới, lượt sau về đủ rồi lượt đầu mới hỏng → màn phải đứng yên. */
async function nhomVeMuon(phan, tong) {
    const M = await mo({ duong: '#/tet' }), man = (await cacMan(M)).filter((_, i) => i % tong === phan), sai = [];
    for (const r of man) {
        await sang(M, r === '/tet' ? '/nhan-su' : '/tet');
        const tha = giuLai(M);
        await trang(M, (d) => { location.hash = `#${d}`; }, r);
        for (let i = 0; i < 100 && !M.ban; i++) await nghi(20);
        await nghi(80);
        const treo = M.ban;
        M.tre = 0;
        await M.page.click('#bc-btn-refresh');
        await nghi(50);
        await xong(M, treo);
        const du = await dauVet(M), loi0 = (await baoLoi(M)).khoi.length;
        await tha(may500);
        const doi = khac(du, await dauVet(M)), noi = await trang(M, () => [...document.querySelectorAll('.bc-toast')].map((e) => e.textContent));
        if (!treo || loi0 || doi || noi.length) sai.push([r, treo, loi0, doi, noi]);
    }
    kiem(`${man.length} màn (${phan + 1}/${tong}): bấm Làm mới, lượt sau về đủ rồi lượt đầu mới hỏng → số đang hiện đứng yên`, man.length > 5 && !sai.length, J(sai));
    await dong(M, `lượt đầu về muộn, phần ${phan + 1}/${tong}`);
}

/** Tệp mã của một màn không tải được, hay tải về bị hỏng. */
async function nhomTep() {
    const M = await mo({ duong: '#/tet' });
    const doc = async () => (await baoLoi(M)).khoi;
    M.chan = /views\/thang\.js/;
    await sang(M, '/thang');
    const lan1 = await doc();
    kiem('lỗi cả màn chỉ nói một lần, không lặp ở câu báo nổi; trình đọc màn hình đọc được', J(await trang(M, () => [document.querySelectorAll('.bc-toast').length,
        ...[...document.querySelectorAll('#bc-view .bc-empty')].map((e) => e.getAttribute('role'))])) === J([0, 'alert']));
    await M.page.click('#bc-view [data-thu-lai]');
    await xong(M);
    const lan2 = await doc();
    kiem('tệp của màn không tải được: nói rõ, mời thử lại; thử lại vẫn hỏng thì mời tải lại trang', J([lan1, lan2]) === J([
        [['Lỗi tải trang', 'Không tải được màn này. Kiểm tra mạng rồi thử lại.', THU]], [['Lỗi tải trang', 'Không tải được màn này. Kiểm tra mạng rồi tải lại trang.', TAI]]]), J([lan1, lan2]));
    M.chan = null;
    await Promise.all([M.page.waitForNavigation(), M.page.click('#bc-view [data-tai-trang]')]);
    await xong(M);
    kiem('tệp của màn không tải được: tải lại trang thì màn mở đủ', !(await doc()).length && !!(await M.page.$('#th-wrap canvas')));
    M.chan = /views\/nhap-tp\.js/;
    await sang(M, '/nhap-tp');
    M.chan = null;
    await M.page.click('#bc-view [data-thu-lai]');
    await xong(M);
    kiem('tệp của màn không tải được, có mạng lại: bấm Thử lại là mở được', !(await doc()).length && !!(await M.page.$('#nt-kpis .bc-stat')), J(await doc()));

    // Chia sẻ: link vừa cấp chỉ hiện một lần, thư viện vẽ mã QR hỏng thì link vẫn phải còn đó (máy chủ được trả lời thay: không tạo tài khoản thật)
    const LINK = 'https://bc.example.com/x?k=thu';
    await sang(M, '/chia-se');
    M.hong = (route, t) => (t === 'bc.api.share.create_leader'
        ? route.fulfill({ contentType: 'application/json', body: J({ message: { url: LINK, user: 'thu@example.com', full_name: 'Người xem thử' } }) }).then(() => true) : false);
    M.chan = /qrcode/;
    await M.page.fill('#cs-name', 'Người xem thử');
    await M.page.click('#cs-create');
    await M.page.waitForSelector('#cs-qr [data-thu-lai]');
    const docQr = () => trang(M, () => { const o = document.getElementById('cs-qr'), nut = o.querySelector('button'), k = o.getBoundingClientRect();
        return [o.textContent.trim(), document.getElementById('cs-url').textContent, !!o.querySelector('canvas'), !nut || nut.getBoundingClientRect().bottom <= k.bottom]; });
    const qr1 = await docQr();
    M.chan = null;
    M.goi.length = 0;
    await M.page.click('#cs-qr [data-thu-lai]');
    await M.page.waitForSelector('#cs-qr canvas', { state: 'attached' }).catch(() => {});
    kiem('mã QR không vẽ được: link vẫn hiện, ô mã báo và có Thử lại; có mạng, bấm là vẽ được, không cấp thêm link nào',
        J(qr1) === J([`Không tải được mã QR. Kiểm tra mạng rồi thử lại.${THU}`, LINK, false, true]) && J(await docQr()) === J(['', LINK, true, true]) && !M.goi.length, J([qr1, await docQr(), M.goi]));
    await M.page.keyboard.press('Escape');
    await M.page.reload();
    await xong(M);
    let qrVe;
    const choQr = new Promise((r) => { qrVe = r; }), QR = /qrcode/;
    await M.page.route(QR, async (r) => { await choQr; await r.fallback(); });
    await M.page.fill('#cs-name', 'Người xem thử');
    await M.page.click('#cs-create');
    const bao = [];
    for (const o of ['#cs-copy', '#cs-dl']) {
        await trang(M, () => document.querySelectorAll('.bc-toast').forEach((e) => e.remove()));
        await M.page.click(o);
        bao.push(await M.page.waitForSelector('.bc-toast', { timeout: 3000 }).then((e) => e.textContent(), () => ''));
    }
    qrVe();
    await M.page.waitForSelector('#cs-qr canvas', { state: 'attached' }).catch(() => {});
    kiem('mã QR chưa về: đã sao chép được link, Tải ảnh QR thì báo chưa có; mã về thì hiện', /Đã sao chép link|Bấm giữ để sao chép/.test(bao[0]) && bao[1].includes('Chưa có mã QR để tải') && (await docQr())[2], J([bao, await docQr()]));
    await M.page.unroute(QR);
    await M.page.keyboard.press('Escape');

    // Mất phản hồi: có khi tài khoản đã tạo rồi, mời bấm lại là thành hai. Máy chủ từ chối thì chưa có gì được tạo.
    const tao = async (tra) => {
        M.hong = (route, t) => (t === 'bc.api.share.create_leader' ? tra(route, t) : false);
        await trang(M, () => document.querySelectorAll('.bc-toast').forEach((e) => e.remove()));
        await M.page.fill('#cs-name', 'Người xem thử');
        M.goi.length = 0;
        await M.page.click('#cs-create');
        const cau = await (await M.page.waitForSelector('.bc-toast')).textContent();
        await xong(M);
        return [cau.replace(/^\S+\s+/, '').trim(), M.goi.map((x) => x.split('.').pop()), await trang(M, () => document.getElementById('cs-name').value)];
    };
    const CHUA_RO = 'Chưa rõ máy chủ đã làm xong chưa. Xem danh sách bên dưới trước khi bấm lại.', TRUNG = 'Số điện thoại này đã có tài khoản.';
    const t1 = [await tao(matMang), await tao(trangHtml(502)), await tao(frappe(417, 'ValidationError', TRUNG))];
    kiem('Chia sẻ, tạo tài khoản mà mất phản hồi: không mời bấm lại, tải lại danh sách để xem đã có chưa; máy chủ từ chối thì nói đúng lý do', J(t1) === J([
        ...[0, 1].map(() => [CHUA_RO, ['create_leader', 'list_leaders'], 'Người xem thử']), [TRUNG, ['create_leader'], 'Người xem thử']]), J(t1));
    M.hong = null;

    let lan = 0;
    M.page.on('load', () => { lan++; });
    await M.page.route('**/views/attp.js*', (r) => r.fulfill({ contentType: 'text/javascript', body: 'export const {' }));
    await trang(M, () => { location.hash = '#/attp'; });
    await M.page.waitForFunction(() => document.querySelector('#bc-view [data-tai-trang]')).catch(() => {});
    await nghi(600);
    kiem('tệp của màn tải về bị hỏng: tự tải lại trang đúng một lần, vẫn hỏng thì báo và mời tải lại trang', lan === 1
        && J(await doc()) === J([['Lỗi tải trang', 'Không tải được màn này. Kiểm tra mạng rồi tải lại trang.', TAI]]), J([lan, await doc()]));
    await dong(M, 'tệp của màn');
}

/** Khối có nút Thử lại của riêng nó: chỉ khối đó tải lại, giữ đúng thứ đang chọn. */
async function nhomRieng(rong) {
    const M = await mo({ rong, duong: '#/tet' }), ten = `${rong}px`;
    const danhDau = () => trang(M, () => { window.__giu = document.querySelector('#bc-view > *'); });
    const conDau = () => trang(M, () => !!window.__giu?.isConnected);
    for (const [r, o, khoi, ham] of [['/van-chuyen', '#vc-thang', '#vc-kpis', 'van_chuyen'], ['/nhap-tp', '#nt-thang', '#nt-kpis', 'kho_nhap'],
        ['/kiem-ke', '#kk-thang', '#kk-kpis', 'kiem_ke'], ['/san-xuat', '#sh-thang', '#sh-kpis', 'san_xuat'], ['/attp', '#attp-thang', '#attp-report', 'attp']]) {
        await sang(M, r);
        await danhDau();
        const [dang, khac1] = await trang(M, (x) => { const e = document.querySelector(x); return [e.value, e.options[e.selectedIndex + 1].value]; }, o);   // tháng liền trước
        M.hong = matMang;
        await M.page.selectOption(o, khac1);
        await nghi(50);
        await xong(M);
        const b = await baoLoi(M), oLoi = await trang(M, (x) => document.querySelector(x)?.value, o);
        M.hong = null;
        M.goi.length = M.doi.length = 0;
        await M.page.click(`${khoi} [data-thu-lai]`);
        await nghi(50);
        await xong(M);
        const xin = M.doi.filter((_, i) => M.goi[i].includes(ham) || M.goi[i].includes('bc.api')).map((x) => x.thang || x.month || '');
        kiem(`${ten} ${r}: đang ở tháng ${dang}, chọn ${khac1} đúng lúc mất mạng → ô chọn đứng ở ${khac1}; Thử lại xin đúng tháng đó, không vẽ lại cả màn`,
            !!khac1 && b.khoi.length && b.khoi.every(([, c, n]) => c === MANG && n === THU) && !b.cho && oLoi === khac1 && xin.length && xin.every((x) => x === khac1)
            && await trang(M, (x) => document.querySelector(x)?.value, o) === khac1 && !(await baoLoi(M)).khoi.length && await conDau(), J([b, oLoi, xin]));
    }

    // An toàn thực phẩm: tháng cứ hỏng mãi thì vẫn chọn được tháng khác, kể cả sau khi đi rồi về; Thử lại đang chờ mà chọn tháng khác thì tháng đó thắng
    const cacThang = await trang(M, () => [...document.getElementById('attp-thang').options].map((o) => o.value)), hu = cacThang[3];
    M.hong = (route, t) => (t.endsWith('attp.get_report') && new URLSearchParams(route.request().postData()).get('thang') === hu ? may500(route) : false);
    await M.page.selectOption('#attp-thang', hu);
    await nghi(50);
    await xong(M);
    await sang(M, '/tet');
    await sang(M, '/attp');
    const ket = [(await baoLoi(M)).khoi, await trang(M, () => document.getElementById('attp-thang')?.value)], thaThu = giuLai(M, 'attp.get_report');
    await M.page.click('#attp-report [data-thu-lai]');
    await nghi(50);
    await M.page.selectOption('#attp-thang', cacThang[2]);
    await nghi(50);
    await xong(M, 1);
    const thoat = () => trang(M, () => [document.getElementById('attp-thang')?.value, document.querySelectorAll('#attp-report table').length]), thoat1 = await thoat();
    await thaThu(may500);
    kiem(`${ten} An toàn thực phẩm: tháng ${hu} cứ hỏng mãi thì đi rồi về vẫn còn ô chọn; bấm Thử lại rồi chọn ${cacThang[2]} thì ra tháng đó, câu trả lời hỏng của lần Thử lại về sau không đè`,
        J(ket) === J([[['Không tải được dữ liệu', MAY_CHU, THU]], hu]) && J([thoat1, await thoat()]) === J([[cacThang[2], 2], [cacThang[2], 2]]), J([ket, thoat1, await thoat()]));

    // Báo cáo sản xuất: khối đối chiếu (chi tiết một ngày: ui_san_xuat.mjs)
    M.hong = (route, t) => (/compare|doi_chieu/.test(t) ? matMang(route) : false);
    await sang(M, '/tet');
    await sang(M, '/san-xuat');
    let b = await baoLoi(M);
    M.hong = null;
    M.goi.length = 0;
    await danhDau();
    await M.page.click('#sh-cmp [data-thu-lai]');
    await nghi(50);
    await xong(M);
    kiem(`${ten} Báo cáo sản xuất: chỉ phần đối chiếu hỏng → chỉ khối đó báo; Thử lại chỉ gọi lại phần đó`,
        J(b.khoi) === J([['Không tải được phần đối chiếu', MANG, THU]]) && M.goi.length === 1 && !(await baoLoi(M)).khoi.length && await conDau(), J([b, M.goi]));

    // SX Hàng Tết: hộp chi tiết ngày, chuyển tháng
    await sang(M, '/sx-tet');
    await danhDau();
    M.hong = matMang;
    await M.page.click('#sx-cal [data-cal-date]');
    await M.page.waitForSelector('#bc-modal-mount [data-thu-lai]');
    b = await baoLoi(M, '#bc-modal-mount');
    M.hong = null;
    await M.page.click('#bc-modal-mount [data-thu-lai]');
    await nghi(50);
    await xong(M);
    kiem(`${ten} SX Hàng Tết: chi tiết ngày hỏng → báo trong hộp thoại; Thử lại thì vẫn một hộp thoại đó, đủ bảng, màn phía sau đứng yên`,
        J(b.khoi) === J([['Không tải được dữ liệu', MANG, THU]]) && await trang(M, () => document.querySelectorAll('.bc-modal-content').length === 1 && !!document.querySelector('.bc-modal-body table')) && await conDau(), J(b));
    await M.page.keyboard.press('Escape');
    const thangCu = await trang(M, () => document.querySelector('#sx-cal .bc-cal-title')?.textContent);
    M.hong = matMang;
    await M.page.click('#sx-cal [data-cal-nav="-1"]');
    await nghi(50);
    await xong(M);
    b = await baoLoi(M);
    const tb = await trang(M, () => document.getElementById('sx-avg').textContent.trim());
    M.hong = null;
    await M.page.click('#sx-cal [data-thu-lai]');
    await nghi(50);
    await xong(M);
    const thangMoi = await trang(M, () => document.querySelector('#sx-cal .bc-cal-title')?.textContent);
    kiem(`${ten} SX Hàng Tết: chuyển tháng hỏng → lịch báo, không để số trung bình của tháng trước; Thử lại ra đúng tháng vừa bấm`,
        J(b.khoi) === J([['Không tải được dữ liệu', MANG, THU]]) && tb === '' && !!thangMoi && thangMoi !== thangCu && !(await baoLoi(M)).khoi.length && await conDau(), J([b, tb, thangCu, thangMoi]));

    // SX Hàng Tết: lọc theo khoảng ngày
    M.hong = matMang;
    await M.page.fill('#sx-from', '2026-10-05');
    await M.page.click('#sx-apply');
    await nghi(50);
    await xong(M);
    b = await trang(M, () => document.querySelector('#sx-stats .bc-empty .bc-text-sm')?.textContent.trim());
    await M.page.fill('#sx-q', 'a');
    await nghi(300);
    const sot = await trang(M, () => ['sx-prods', 'sx-tabs', 'sx-diag', 'sx-range'].map((i) => document.getElementById(i).textContent.trim()));
    await M.page.fill('#sx-q', '');
    await nghi(300);
    kiem(`${ten} SX Hàng Tết: lọc hỏng thì không còn gì của khoảng ngày trước, gõ tìm cũng không hiện lại`, J(sot) === J(['', '', '', '']), J(sot));
    M.hong = null;
    M.doi.length = 0;
    await M.page.click('#sx-stats [data-thu-lai]');
    await nghi(50);
    await xong(M);
    kiem(`${ten} SX Hàng Tết: lọc từ 05/10 đúng lúc mất mạng; Thử lại xin đúng khoảng ngày đó, lịch tháng bên dưới đứng yên`, b === MANG && M.doi.some((x) => x.from_date === '2026-10-05')
        && await trang(M, () => document.getElementById('sx-from').value) === '2026-10-05' && !(await trang(M, () => document.querySelector('#sx-stats .bc-empty'))) && await conDau(), J([b, M.doi]));

    // Vừa mở màn, danh sách còn đang tải mà đã chọn ngày
    await sang(M, '/tet');
    let thaDau = giuLai(M, 'sx.get_items');
    const oNgay = () => trang(M, () => ['sx-from', 'sx-to'].map((i) => document.getElementById(i).value));
    await trang(M, () => { location.hash = '#/sx-tet'; });
    await M.page.waitForSelector('#sx-from');
    await M.page.fill('#sx-from', '2026-10-06');
    await thaDau();
    const chon1 = await oNgay();
    M.doi.length = 0;
    await M.page.click('#sx-apply');
    await nghi(50);
    await xong(M);
    kiem(`${ten} SX Hàng Tết: chọn từ ngày 06/10 lúc danh sách đang tải → tải xong ô đó vẫn 06/10, ô kia nhận ngày mặc định; bấm Lọc xin đúng hai ngày đó`,
        chon1[0] === '2026-10-06' && /^\d{4}-\d\d-\d\d$/.test(chon1[1]) && M.doi.some((x) => x.from_date === chon1[0] && x.to_date === chon1[1]) && J(await oNgay()) === J(chon1), J([chon1, M.doi, await oNgay()]));

    // Hai lượt liền nhau mà lượt trước về sau cùng, đủ số hay hỏng: chỉ lượt bấm sau được hiện
    const loc = async (ngay1, treo) => { await M.page.fill('#sx-from', ngay1); await M.page.click('#sx-apply'); await nghi(50); if (treo !== undefined) await xong(M, treo); };
    const khoang = () => trang(M, () => [document.getElementById('sx-from').value, ...['sx-range', 'sx-stats'].map((i) => document.getElementById(i).textContent.replace(/\s+/g, ' ')), document.querySelectorAll('#sx-prods .bc-pc-img, #sx-prods .bc-pc-ini').length]);
    const lich = () => trang(M, () => [document.querySelector('#sx-cal .bc-cal-title')?.textContent, ...['sx-cal', 'sx-avg'].map((i) => document.getElementById(i).textContent.replace(/\s+/g, ' '))]);
    const lichGia = (route, t) => (t.endsWith('get_daily_summary') ? route.fulfill({ json: { message: { rows: [{ date: '2026-10-05', cartons: 500, boxes: 12000, amount: 480000000 }] } } }).then(() => true) : false);
    await loc('2026-10-05', 0);
    const so05 = await khoang(), lapLoc = [], lapLich = [];
    for (const [tra, traLich] of [[null, lichGia], [may500, may500]]) {
        let tha = giuLai(M, 'sx.get_items');
        await loc('2026-10-05');
        await loc('2026-09-01', 1);
        const a = await khoang();
        await tha(tra);
        lapLoc.push([a[0], a[2] !== so05[2], J(await khoang()) === J(a)]);
        tha = giuLai(M, 'sx.get_daily_summary');
        await M.page.click('#sx-cal [data-cal-nav="1"]');
        await nghi(50);
        await M.page.click('#bc-btn-refresh');
        await nghi(50);
        await xong(M, 1);
        const c = await lich();
        await tha(traLich);
        lapLich.push([c[2].length > 10, J(await lich()) === J(c)]);
    }
    kiem(`${ten} SX Hàng Tết: bấm Lọc hai khoảng ngày liền nhau, khoảng trước về sau cùng (đủ số, rồi hỏng) → vẫn là khoảng bấm sau`, J(lapLoc) === J([['2026-09-01', true, true], ['2026-09-01', true, true]]), J([lapLoc, await khoang()]));
    kiem(`${ten} SX Hàng Tết: đổi tháng rồi bấm Làm mới, lịch của tháng đó về sau cùng (đủ số, rồi hỏng) → lịch và số trung bình đứng yên`, J(lapLich) === J([[true, true], [true, true]]), J([lapLich, await lich()]));
    await sang(M, '/san-pham');
    const thaSp = giuLai(M, 'top_products'), nhom = () => trang(M, () => [document.querySelector('#bc-view [data-tab-key].bc-active, #bc-view [data-tab-key][aria-selected="true"]')?.dataset.tabKey, document.getElementById('sp-list').textContent.replace(/\s+/g, ' ')]);
    await M.page.click('#bc-view [data-tab-key="traditional"]');
    await nghi(50);
    await M.page.click('#bc-view [data-tab-key="tet"]');
    await nghi(50);
    await xong(M, 1);
    const sp = await nhom();
    await thaSp();
    kiem(`${ten} Sản phẩm: bấm Hàng truyền thống rồi Hàng Tết, nhóm bấm trước về sau cùng → vẫn là danh sách Hàng Tết`, sp[0] === 'tet' && sp[1].length > 20 && J(await nhom()) === J(sp), J([sp, await nhom()]));
    await M.page.click('#bc-view [data-tab-key="all"]');
    await nghi(50);
    await xong(M);

    // Hoạt động nhân viên: lùi một ngày
    await sang(M, '/hoat-dong');
    await danhDau();
    M.hong = matMang;
    await M.page.click('#hd-prev');
    await nghi(50);
    await xong(M);
    b = await baoLoi(M);
    const ngay = await trang(M, () => document.getElementById('hd-date').value);
    M.hong = null;
    M.doi.length = 0;
    await M.page.click('#hd-body [data-thu-lai]');
    await nghi(50);
    await xong(M);
    kiem(`${ten} Hoạt động nhân viên: lùi về ${ngay} đúng lúc mất mạng; Thử lại xin đúng ngày đó, thanh chọn ngày đứng yên`, J(b.khoi) === J([['Không tải được hoạt động nhân viên', MANG, THU]])
        && /^\d{4}-/.test(ngay) && J(M.doi.map((x) => x.date)) === J([ngay]) && !(await baoLoi(M)).khoi.length && await conDau(), J([b, ngay, M.doi]));

    // Vẽ lại cả màn vẫn giữ nhóm đang chọn
    await sang(M, '/san-pham');
    M.hong = matMang;
    await M.page.click('#bc-view [data-tab-key="tet"]');
    await nghi(50);
    await xong(M);
    b = await baoLoi(M);
    M.hong = null;
    M.goi.length = M.doi.length = 0;
    await bamThuLai(M);
    kiem(`${ten} Sản phẩm: chọn Hàng Tết đúng lúc mất mạng; Thử lại vẫn là Hàng Tết`, J(b.khoi) === J([['Không tải được dữ liệu', MANG, THU]])
        && M.doi.some((x) => x.group === 'tet') && !M.doi.some((x) => x.group && x.group !== 'tet'), J([b, M.doi]));
    await dong(M, `${ten}, nút Thử lại riêng`);
}

/** Màn có ô nhập: Thử lại ở một khối thì chữ đang gõ và khối kia còn nguyên. */
async function nhomNhap() {
    const M = await mo({ duong: '#/tet' });
    const thu = async (o) => { await M.page.click(`${o} [data-thu-lai]`); await nghi(50); await xong(M); };
    const chu = (o) => trang(M, (x) => { const e = document.querySelector(x); return e.value ?? e.textContent.replace(/\s+/g, ' ').trim(); }, o);
    const tim = async (x) => { await M.page.fill('#an-q', x); await nghi(350); await xong(M); };
    const hong = (ham) => (route, t) => (t.endsWith(ham) ? matMang(route) : false);
    M.hong = hong('list_hidden');
    await sang(M, '/an-sp');
    const dem = await chu('#an-count');
    await tim('bánh');
    const kq = await chu('#an-results');
    M.hong = null;
    await thu('#an-list');
    const l1 = [await chu('#an-q'), await chu('#an-results') === kq, (await baoLoi(M)).khoi.length, dem, /^\d+ mã đang ẩn$/.test(await chu('#an-count'))];
    M.hong = hong('search_items');
    await tim('bánh ');
    const bao = (await baoLoi(M)).khoi;
    M.hong = null;
    await thu('#an-results');
    const l2 = [await chu('#an-q'), await chu('#an-results') === kq, (await baoLoi(M)).khoi.length];
    kiem('Ẩn sản phẩm: danh sách hay ô tìm hỏng, Thử lại ở khối nào chỉ tải khối đó, chữ đang tìm còn nguyên', kq.length > 20 && J(l1) === J(['bánh', true, 0, '—', true])
        && J(bao) === J([['Không tải được dữ liệu', MANG, THU]]) && J(l2) === J(['bánh ', true, 0]), J([kq.slice(0, 80), l1, bao, l2]));
    const KHAC = [{ item_code: 'X-1', item_name: 'Hàng của chữ gõ trước', item_group: 'Nhóm thử', hidden: 0 }], muon = [];
    for (const [q2, tra] of [['bánh', matMang], ['bánh', (r) => r.fulfill({ json: { message: { rows: KHAC } } }).then(() => true)], ['', (r) => r.fulfill({ json: { message: { rows: KHAC } } }).then(() => true)]]) {
        let tha;
        const treo = new Promise((r) => { tha = r; });
        M.hong = async (route, t) => { if (!t.endsWith('search_items') || new URLSearchParams(route.request().postData()).get('q') !== 'khac') return false; await treo; return tra(route); };
        await M.page.fill('#an-q', 'khac');
        await nghi(400);
        await Promise.all([q2 && M.page.waitForResponse((r) => r.url().includes('search_items')), M.page.fill('#an-q', q2)]);
        await nghi(400);
        tha();
        await nghi(50);
        await xong(M);
        muon.push(await chu('#an-results'));
    }
    kiem('Ẩn sản phẩm: câu trả lời của chữ gõ trước về sau cùng (hỏng hay không) thì không đè kết quả của chữ đang tìm, cũng không hiện khi ô tìm đã xoá trống', J(muon) === J([kq, kq, '']), J(muon));
    M.hong = null;

    M.hong = hong('list_leaders');
    await sang(M, '/chia-se');
    await M.page.fill('#cs-name', 'Người thử');
    M.hong = null;
    await thu('#cs-list');
    kiem('Chia sẻ: danh sách hỏng, Thử lại thì danh sách hiện, họ tên đang gõ còn nguyên', await chu('#cs-name') === 'Người thử' && !(await baoLoi(M)).khoi.length && (await chu('#cs-list')).length > 20,
        J([await chu('#cs-name'), await chu('#cs-list')]));
    // Danh sách tải từ trước về sau cùng: thứ vừa ẩn, tài khoản vừa tạo không được biến mất
    const dsMuon = [];
    for (const [r, o, ham, rong] of [['/an-sp', '#an-list', 'list_hidden', { rows: [{ item_code: 'X-2', item_name: 'Mã của lượt tải trước', hidden_on: '2026-10-01 08:00', hidden_by: 'thu@example.com' }] }], ['/chia-se', '#cs-list', 'list_leaders', { leaders: [] }]]) {
        await sang(M, '/tet');
        const tha = giuLai(M, ham);
        await trang(M, (d) => { location.hash = `#${d}`; }, r);
        for (let i = 0; i < 100 && !M.ban; i++) await nghi(20);
        await M.page.click('#bc-btn-refresh');
        await nghi(50);
        await xong(M, 1);
        const a = await chu(o);
        await tha((route, t) => (t.endsWith(ham) ? route.fulfill({ json: { message: rong } }).then(() => true) : false));
        dsMuon.push([a.length > 20, await chu(o) === a]);
    }
    kiem('Ẩn sản phẩm, Chia sẻ: danh sách của lượt tải trước về sau cùng thì không đè danh sách mới', J(dsMuon) === J([[true, true], [true, true]]), J(dsMuon));
    await dong(M, 'màn có ô nhập');
}

/** Màn tự làm mới; câu báo nổi; lỗi nguyên bản của lib/api.js cũ. */
async function nhomTuMoi() {
    const M = await mo({ duong: '#/thoi-gian-thuc', truoc: (p) => p.clock.install({ time: new Date() }) });
    const phut = async () => { await M.page.clock.runFor(61_000); await nghi(80); await xong(M); };
    const so = async () => { await dauVet(M); return trang(M, () => [document.getElementById('lv-sales')?.textContent || '', document.getElementById('lv-updated').textContent.trim(),
        [...document.querySelectorAll('#lv-updated button')].map((x) => x.textContent).join()]); };
    const theNv = () => trang(M, () => document.getElementById('lv-hd-note').textContent.replace(/\s+/g, ' ').trim());
    await phut();
    const du = (await so())[0], cungHang = [];
    for (const rong of [360, 390, 430, 768]) {
        await M.page.setViewportSize({ width: rong, height: 620 });
        await nghi(80);
        cungHang.push(await trang(M, () => { const [a, b] = [...document.querySelector('.bc-lv-hero').children].map((e) => e.getBoundingClientRect()); return b.top < a.bottom && b.left >= a.right; }));
    }
    kiem('Thời gian thực lúc bình thường: đồng hồ và dòng "Cập nhật" vẫn cùng một hàng ở 360, 390, 430, 768px', cungHang.every(Boolean), J(cungHang));
    await M.page.setViewportSize({ width: 1366, height: 620 });
    M.hong = matMang;
    await phut();
    const mat = await so(), nv = [await theNv()];
    M.hong = het401;
    await phut();
    const het = await so();
    nv.push(await theNv());
    M.hong = null;
    await phut();
    const lai = await so();
    nv.push((await theNv()).slice(0, 18));
    kiem('Thời gian thực đang mở: mất mạng thì giữ số và báo sẽ thử lại; hết phiên thì giữ số, nói rõ, có nút Tải lại trang; chạy lại được thì hết báo',
        du !== '' && J(mat) === J([du, 'Lỗi tải — thử lại sau', '']) && J(het) === J([du, `${HET_PHIEN}${TAI}`, TAI]) && lai[0] === du && lai[1].startsWith('Cập nhật ') && !lai[2],
        J([du, mat, het, lai]));
    kiem('Thời gian thực đang mở: thẻ Nhân viên đang có số cũng nói rõ như vậy ngay trong thẻ', J(nv) === J(['Lỗi tải hoạt động nhân viên — thử lại sau', `${HET_PHIEN}${TAI}`, 'Thao tác hiện ngay']), J(nv));

    // Máy chủ trả lời chậm hơn một nhịp tự làm mới: các lượt chồng lên nhau, không về theo thứ tự
    const luot = [], hien = [];
    M.hong = (route, t) => (t.endsWith('get_snapshot') ? new Promise((ok) => { luot.push(async (gio) => {
        if (gio) { const d = JSON.parse((await lay(route)).body); d.message.meta.time = gio; await route.fulfill({ json: d }); } else await may500(route);
        ok(true);
        await nghi(80);
        hien.push(await trang(M, () => document.getElementById('lv-updated').textContent.trim()));
    }); }) : false);
    const nhip = async (n) => { for (let k = luot.length + n; luot.length < k;) { await M.page.clock.runFor(61_000); await nghi(80); } };
    await nhip(2);
    await luot[0]('lượt 1');   // chậm mấy cũng phải hiện, dù lượt 2 đã gửi đi
    await nhip(1);
    await luot[2]('lượt 3');
    await luot[1]('lượt 2');
    await nhip(2);
    await luot[4]('lượt 5');
    await luot[3]();
    M.hong = null;
    kiem('Thời gian thực, máy chủ trả lời chậm hơn 60 giây: số vẫn được làm mới; lượt cũ về sau lượt mới, đủ số hay hỏng, thì bỏ', J(hien) === J(['lượt 1', 'lượt 3', 'lượt 3', 'lượt 5', 'lượt 5'].map((x) => `Cập nhật ${x}`)), J(hien));
    M.hong = het401;
    const thua = [];
    for (const rong of [320, 390, 768, 1366]) {
        await M.page.setViewportSize({ width: rong, height: 620 });
        await phut();
        thua.push(await trang(M, () => { const h = document.querySelector('.bc-lv-hero'), r = h.getBoundingClientRect().right + 1;
            return [h.querySelectorAll('[data-tai-trang]').length, [...h.querySelectorAll('*')].filter((e) => e.getBoundingClientRect().right > r).length]; }));
    }
    kiem('Thời gian thực đang mở mà hết phiên: câu báo và nút nằm gọn trong màn hình ở 320, 390, 768, 1366px', J(thua) === J([[1, 0], [1, 0], [1, 0], [1, 0]]), J(thua));
    await M.page.setViewportSize({ width: 1366, height: 620 });
    await sang(M, '/tet');
    await sang(M, '/thoi-gian-thuc');
    const dongNho = await trang(M, () => ['lv-updated', 'lv-hd-note'].map((i) => document.getElementById(i).textContent));
    M.hong = matMang;
    await sang(M, '/tet');
    await sang(M, '/thoi-gian-thuc');
    dongNho.push(...await trang(M, () => ['lv-updated', 'lv-hd-note'].map((i) => document.getElementById(i).textContent)));
    kiem('Thời gian thực mở lúc hết phiên: dòng nhỏ không hứa "thử lại sau"; lúc mất mạng thì có', J(dongNho) === J(['', '', 'Lỗi tải — thử lại sau', 'Lỗi tải hoạt động nhân viên — thử lại sau']), J(dongNho));
    await trang(M, () => { window.__khung = document.getElementById('lv-3d'); });
    M.hong = null;
    M.tre = 300;
    M.goi.length = 0;
    const don = await trang(M, () => { const n = document.querySelector('#lv-kpis [data-thu-lai]'); for (let i = 0; i < 3; i++) n.click(); return [n.disabled, n.textContent]; });
    await nghi(50);
    kiem('bấm dồn Thử lại: nút nói đang tải, máy chủ chỉ bị hỏi một lần', J([don, M.goi]) === J([[true, 'Đang tải…'], ['bc.api.live.get_snapshot']]), J([don, M.goi]));
    M.tre = 0;
    await M.page.click('#lv-hd-people [data-thu-lai]');
    await nghi(50);
    await hetCho(M);
    kiem('Thời gian thực mở lúc mất mạng: mỗi khối thử lại riêng, sơ đồ xưởng không phải tải lại', (await so())[0] === du && !(await baoLoi(M)).khoi.length
        && await trang(M, () => window.__khung?.isConnected && !!document.querySelector('#lv-top > *')), J(await so()));

    M.chan = /jsdelivr\.net\/.*chart/;
    await M.page.reload();
    await xong(M);
    await trang(M, () => { window.__khung = document.getElementById('lv-3d'); });
    const bd = (await baoLoi(M)).khoi;
    M.chan = null;
    await M.page.click('#lv-hourly-wrap [data-thu-lai]');
    await nghi(50);
    await hetCho(M);
    kiem('Thời gian thực thiếu thư viện biểu đồ: Thử lại chỉ vẽ biểu đồ đó, phần khác đứng yên', J(bd) === J([[BD, 'Kiểm tra mạng rồi thử lại.', THU]])
        && await trang(M, () => window.__khung?.isConnected && document.getElementById('lv-hourly')?.width > 0) && !(await baoLoi(M)).khoi.length, J(bd));

    await sang(M, '/hoat-dong');
    await phut();
    M.hong = matMang;
    await phut();
    const giu = await trang(M, () => [!!document.getElementById('hd-kpis'), document.getElementById('hd-stamp').textContent]);
    M.hong = het401;
    await phut();
    const b = await baoLoi(M);
    kiem('Hoạt động nhân viên đang mở: mất mạng thì giữ số; hết phiên thì báo hẳn, chỉ có nút Tải lại trang', giu[0] && giu[1].startsWith('Chưa làm mới được, đang hiện số lúc ')
        && J(b.khoi) === J([['Không tải được hoạt động nhân viên', HET_PHIEN, TAI]]) && await trang(M, () => document.querySelectorAll('#hd-body button').length) === 1, J([giu, b]));
    // Quản trị Trợ lý AI: bấm Chạy ngay (máy chủ được trả lời thay) rồi mất mạng, hết phiên trong lúc chờ
    const chay = async (tra) => {
        M.hong = null;
        await sang(M, '/tet');
        await sang(M, '/ai');
        M.hong = (route, t) => (t.endsWith('run_now') ? route.fulfill({ json: { message: { queued: true } } }).then(() => true) : tra(route, t));
        await M.page.click('#ai-run');
        await M.page.waitForSelector('.bc-toast');   // "Đã xếp lượt chạy"
        await trang(M, () => document.querySelectorAll('.bc-toast').forEach((e) => e.remove()));
        const thay = () => trang(M, () => !!document.querySelector('.bc-toast, #ai-runbar [data-tai-trang]'));
        let n = 0;
        while (n < 70 && !(await thay())) { n++; await M.page.clock.runFor(5000); await nghi(30); }
        return [n, ...await trang(M, () => [document.querySelector('.bc-toast')?.textContent.replace(/^\S+\s+/, '').trim() || '', document.getElementById('ai-runbar').textContent.replace(/\s+/g, ' ').trim(),
            document.getElementById('ai-run')?.disabled ?? null])];
    };
    const a1 = await chay(het401), a2 = await chay(matMang);
    kiem('Quản trị Trợ lý AI, đang chờ lượt chạy: hết phiên thì nói ngay, có nút Tải lại trang; mất mạng suốt 5 phút thì nói chưa hỏi được, nút Chạy ngay bấm lại được',
        a1[0] <= 2 && a1[2] === `${HET_PHIEN} ${TAI}` && a2[1] === 'Chưa hỏi được máy chủ xem lượt chạy đã xong chưa. Bấm Làm mới để xem lại.' && a2[3] === false, J([a1, a2]));
    M.hong = null;
    await dong(M, 'màn tự làm mới');

    // Bấm nút trên màn đang đứng yên: câu báo nổi
    const N = await mo({ duong: '#/thang' });
    const noi = async (viec) => { await trang(N, () => document.querySelectorAll('.bc-toast').forEach((e) => e.remove())); await viec();
        await N.page.waitForSelector('.bc-toast'); return trang(N, () => [...document.querySelectorAll('.bc-toast')].map((t) => [t.querySelector('div')?.textContent.trim() || '', t.textContent.replace(/\s+/g, ' ')])); };
    const chuan = await dauVet(N);
    N.hong = matMang;
    const t1 = await noi(() => N.page.click('#bc-btn-refresh'));
    N.hong = het401;
    const t2 = await noi(() => N.page.click('#bc-btn-refresh'));
    kiem('bấm Làm mới lúc mất mạng, lúc hết phiên: câu báo nổi nói rõ, hết phiên thì có nút; số đang xem còn nguyên',
        t1.length === 1 && t1[0][1].includes(MANG) && !t1[0][0] && t2.length === 1 && t2[0][1].includes(HET_PHIEN) && t2[0][0] === TAI && !khac(chuan, await dauVet(N)), J([t1, t2]));
    await N.page.click('#bc-btn-refresh');
    await xong(N);
    await N.page.click('#bc-btn-refresh');
    await xong(N);
    const chong = await trang(N, async () => { const l = [...document.querySelectorAll('.bc-toast')];
        await Promise.all(l[l.length - 1].getAnimations().map((a) => a.finished));   // câu trượt từ ngoài mép phải vào: đo lúc nó đã đứng yên
        const b = l[l.length - 1].getBoundingClientRect(); return [l.length, l[l.length - 1].contains(document.elementFromPoint(b.left + 12, b.top + 12))]; });
    kiem('hết phiên mà bấm liên tiếp: chỉ một câu báo nổi, chạm vào câu thì không bấm nhầm thứ nằm dưới', J(chong) === J([1, true]), J(chong));
    N.hong = frappe(403, 'PermissionError', 'Not permitted');
    const tu = await noi(() => N.page.click('#bc-btn-refresh'));
    kiem('câu báo nổi "Tải lại trang rồi thử lại" cũng có nút Tải lại trang', tu.length === 1 && tu[0][1].includes(TU_CHOI) && tu[0][0] === TAI, J(tu));
    N.hong = het401;
    await noi(() => N.page.click('#bc-btn-refresh'));
    N.hong = null;
    await Promise.all([N.page.waitForNavigation(), N.page.click('.bc-toast [data-tai-trang]')]);
    await xong(N);
    kiem('bấm Tải lại trang ở câu báo nổi: trang vào lại, đúng màn đang xem', await trang(N, () => location.hash) === '#/thang' && !khac(chuan, await dauVet(N)));
    // Người đăng nhập bằng mật khẩu: tải lại trang là gặp trang đăng nhập (mất phần sau dấu #), đăng nhập xong được trả về /bc
    N.hong = het401;
    await noi(() => N.page.click('#bc-btn-refresh'));
    N.hong = null;
    await N.page.route('**/bc', (r) => r.fulfill({ contentType: 'text/html', body: '<a id="vao" href="/bc">Đăng nhập</a><script>history.replaceState(null, "", "/login")</script>' }), { times: 1 });
    await N.page.click('.bc-toast [data-tai-trang]');
    await N.page.click('#vao');
    await xong(N);
    const ve = [await trang(N, () => location.hash)];
    await N.page.goto(`${N.goc}/bc`);
    await xong(N);
    ve.push(await trang(N, () => location.hash));
    kiem('hết phiên, tải lại trang, đăng nhập lại: mở đúng màn đang xem; lần sau vào /bc thì lại là trang đầu', ve[0] === '#/thang' && /^#\//.test(ve[1]) && ve[1] !== '#/thang', J(ve));
    await sang(N, '/an-mang');
    N.hong = het401;
    const t3 = await noi(() => trang(N, () => document.querySelector('#am-body [data-section]').click()));
    kiem('Ẩn / hiện mảng, bấm công tắc khi đã hết phiên: câu báo nổi có nút Tải lại trang', t3.length === 1 && t3[0][1].includes(HET_PHIEN) && t3[0][0] === TAI, J(t3));

    // Tab mở từ trước lần cập nhật: lib/api.js bản cũ ném nguyên câu của máy chủ, của trình duyệt
    const cu = await trang(N, async (ds) => {
        const { doiLoi } = await import(new URL('lib/loi.js', document.querySelector('script[src*="/shell.js"]').src).href);
        const e = (chu, them) => Object.assign(them === 'mang' ? new TypeError(chu) : new Error(chu), typeof them === 'object' ? them : {});
        return ds.map(([chu, them]) => Object.values(doiLoi(e(chu, them))));
    }, [['Lỗi máy chủ (401)', { status: 401 }], ['Function bc.api.kd.get_summary is not whitelisted.', { status: 403 }], ['Invalid Request', { status: 400 }],
        ['Failed to fetch', 'mang'], ['Load failed', 'mang'], ['NetworkError when attempting to fetch resource.', 'mang'], ['Lỗi máy chủ (502)', { status: 502 }],
        [PYTHON, { status: 500 }], ['Lỗi máy chủ (429)', { status: 429 }], ['Failed to get method for command bc.api.x.y with x', { status: 417 }],
        [AN, { status: 403 }], [THIEU, { status: 417 }], ['x is not a function', 'mang'], ['Cannot read properties of undefined', null]]);
    kiem('lỗi do lib/api.js bản cũ ném ra cũng thành câu và nút như bản mới', J(cu) === J([[HET_PHIEN, 'tai-trang'], [HET_PHIEN, 'tai-trang'], [HET_PHIEN, 'tai-trang'],
        [MANG, 'thu-lai'], [MANG, 'thu-lai'], [MANG, 'thu-lai'], [MAY_CHU, 'thu-lai'], [MAY_CHU, 'thu-lai'], [MAY_CHU, 'thu-lai'], [CHUA_CAP_NHAT, 'thu-lai'], [AN, ''], [THIEU, ''],
        ['Trang gặp lỗi khi hiện số liệu. Tải lại trang rồi xem lại.', 'tai-trang'], ['Trang gặp lỗi khi hiện số liệu. Tải lại trang rồi xem lại.', 'tai-trang']]), J(cu));
    N.hong = null;
    await dong(N, 'câu báo nổi');
}

// ─── Bề ngang khối, công tắc, tiêu điểm của hộp thoại ────────────────────────
/** Điện thoại thì giống Safari: chạm vào nút mà nút không nhận tiêu điểm. 320px thì giống cả iPhone cũ (dưới iOS 15): focus() không hiểu preventScroll. */
async function nhomHinh(rong) {
    const cu = rong === 320, M = await mo({ rong, cao: rong < 768 ? 740 : 768, duong: '#/van-chuyen', truoc: (p) => p.addInitScript(([hep, bo]) => {
        if (hep) document.addEventListener('mousedown', (e) => e.preventDefault(), true);
        const goc = HTMLElement.prototype.focus;
        if (bo) HTMLElement.prototype.focus = function () { goc.call(this); };
    }, [rong < 768, cu]) }), ten = `${rong}px`, cdp = await M.ctx.newCDPSession(M.page);

    // Lưới chia hai: khối không rộng quá cột của nó, bảng rộng hơn khung thì vuốt ngang tới được cột cuối
    const BANG = '.bc-grid-split .bc-table-scroll';
    for (const [r, tenMan] of [['/van-chuyen', 'Vận chuyển'], ['/sx-tet', 'SX Hàng Tết'], ['/phai-tra', 'Phải trả']]) {
        await sang(M, r);
        const luoi = await trang(M, () => [...document.querySelectorAll('.bc-grid-split')].map((g) => {
            const o = g.getBoundingClientRect(), con = [...g.children].map((e) => e.getBoundingClientRect());
            return [con.length, new Set(con.map((x) => Math.round(x.left))).size, Math.max(0, ...con.map((x) => Math.round(x.right - Math.min(o.right, innerWidth))))];
        }));
        const bang = [];
        for (let i = 0; i < await M.page.locator(BANG).count(); i++) {
            const o = M.page.locator(BANG).nth(i);
            await o.evaluate((e) => window.scrollBy(0, e.getBoundingClientRect().top - 150));
            await nghi(150);
            const rongHon = await o.evaluate((e) => e.scrollWidth > e.clientWidth + 1), y = await o.evaluate((e) => Math.min(innerHeight - 150, e.getBoundingClientRect().top + e.offsetHeight / 2));
            if (!M.hep) {
                await M.page.mouse.move(await o.evaluate((e) => e.getBoundingClientRect().left + 40), y);
                await M.page.mouse.wheel(900, 0);
            }
            for (let lan = 0; M.hep && lan < 3; lan++) {
                for (let k = 0; k <= 8; k++) await cdp.send('Input.dispatchTouchEvent', { type: k ? 'touchMove' : 'touchStart', touchPoints: [{ x: rong - 40 - k * (rong - 80) / 8, y }] });
                await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
                await nghi(150);
            }
            await nghi(150);
            bang.push([rongHon, await o.evaluate((e) => Math.max(0, Math.round([...e.querySelectorAll('thead th')].pop().getBoundingClientRect().right - Math.min(e.getBoundingClientRect().right, innerWidth))))]);
        }
        kiem(`${ten}: ${tenMan}: ${M.hep ? 'các khối xếp một cột' : 'hai khối cạnh nhau'}, nằm gọn trong màn hình; bảng nào rộng hơn khung cũng ${M.hep ? 'vuốt' : 'cuộn'} ngang tới được cột cuối`,
            luoi.length > 0 && luoi.every(([n, cot, thua]) => n === 2 && cot === (M.hep ? 1 : 2) && !thua) && bang.every(([, thua]) => !thua)
            && (r !== '/van-chuyen' || (bang.length === 2 && bang.some(([hon]) => hon) === M.hep)), J([luoi, bang]));
    }

    // Công tắc là một ô checkbox: luật của Frappe cho ô checkbox không được đụng tới nó ở trạng thái nào
    const CT = '[data-section="thang"]', TAT = '42×24 lề 0px viền 1px nền tắt núm 0', BAT = '42×24 lề 0px viền 1px nền bật núm 18';
    const congTac = (s = '.bc-switch') => trang(M, (chon) => [...document.querySelectorAll(chon)].map((e) => {
        const nen = (x) => { const k = getComputedStyle(x); return [k.backgroundColor, k.backgroundImage, k.backgroundSize].join(); };
        const mau = (v) => { const x = document.createElement('i'); x.style.background = `var(${v})`; e.closest('.bc-app').append(x); const n = nen(x); x.remove(); return n; };
        const k = getComputedStyle(e), nut = getComputedStyle(e, '::after');
        return `${e.offsetWidth}×${e.offsetHeight} lề ${k.margin} viền ${k.borderWidth} nền ${{ [mau('--bc-accent-grad')]: 'bật', [mau('--bc-surface-2')]: 'tắt' }[nen(e)] || nen(e)} núm ${new DOMMatrix(nut.transform).e}${
            k.boxShadow === 'none' ? '' : ` bóng ${k.boxShadow}`}${e.disabled ? ` khoá ${k.opacity}` : ''}${k.outlineStyle === 'none' ? '' : ` vòng ${k.outlineWidth}`}`;
    }), s);
    const tronVen = await trang(M, () => { const e = document.createElement('input'); e.type = 'checkbox'; document.body.append(e); const w = e.offsetWidth; e.remove(); return w; });
    await sang(M, '/an-mang');
    const het = await congTac(), luu = [];
    for (const an of [['thang'], []]) {
        const tha = giuLai(M, 'set_hidden');
        await M.page.click(`.bc-am-row:has(${CT})`);
        await M.page.waitForSelector(`${CT}:disabled`);
        luu.push(...await congTac(CT));
        await tha((route, t) => (t.endsWith('set_hidden') ? route.fulfill({ json: { message: { hidden: an } } }).then(() => true) : false));   // trả lời thay: các nhóm khác đang dùng chung DB
        luu.push(...await congTac(CT));
    }
    await M.page.focus(CT);
    await M.page.keyboard.press('Shift+Tab');
    await M.page.keyboard.press('Tab');
    luu.push(...await congTac(CT));
    kiem(`${ten}: trang có luật ô checkbox của Frappe (ô thường ${tronVen}px) mà ${het.length} công tắc ở Ẩn / hiện mảng vẫn là công tắc: bật, tắt, khoá lúc chờ lưu, có vòng sáng khi đi bằng bàn phím`,
        tronVen === (M.hep ? 18 : 14) && het.length >= 21 && het.every((x) => x === BAT) && J(luu) === J([`${TAT} khoá 0.5`, TAT, `${BAT} khoá 0.5`, BAT, `${BAT} vòng 2px`]), J([tronVen, [...new Set(het)], luu]));
    const khac = [];
    for (const r of ['/tro-ly', '/ai']) { await sang(M, r); khac.push(await congTac()); }
    kiem(`${ten}: công tắc ở Trợ lý AI, Cấu hình AI cũng vậy`, khac.every((ds) => ds.length > 0 && ds.every((x) => x === TAT || x === BAT)), J(khac.map((ds) => [...new Set(ds)])));

    // Hộp thoại
    const tieu = () => trang(M, () => { const e = document.activeElement; return e.closest('.bc-modal-close') ? 'nút Đóng' : e.closest('.bc-modal-content') ? 'trong hộp' : e.dataset.calDate || e.dataset.issue || e.id || e.tagName; });
    const bam = async (nut, doiToi) => { await M.page.click(nut); await M.page.waitForSelector(doiToi); return tieu(); };
    const phim = async (...ds) => { for (const x of ds) await M.page.keyboard.press(x); return tieu(); };
    await sang(M, '/tet');
    const yTet = await cuon(M, 0.7);
    await sang(M, '/sx-tet');
    const ngay = await trang(M, () => [...document.querySelectorAll('#sx-cal [data-cal-date]')].pop().dataset.calDate), NGAY = `#sx-cal [data-cal-date="${ngay}"]`, XONG = '.bc-modal-body table';
    await dua(M, 'sx-cal', -60);
    await M.page.locator(NGAY).scrollIntoViewIfNeeded();
    const y = await cho(M), chuot = [await bam(NGAY, XONG), await phim('Tab'), await phim('Escape'), await cho(M)];
    kiem(`${ten}: bấm một ngày: tiêu điểm vào hộp thoại, Tab đi tiếp trong hộp; đóng thì về đúng ngày đó, trang phía sau đứng yên ở ${y}px`, y > 0 && J(chuot) === J(['trong hộp', 'nút Đóng', ngay, y]), J([y, chuot]));
    await M.page.keyboard.press('Enter');
    await M.page.waitForSelector(XONG);
    const banPhim = [await tieu(), await phim('Tab', 'Enter'), await trang(M, () => document.activeElement.matches(':focus-visible'))];
    M.hong = matMang;
    const thuHop = [await bam(NGAY, '#bc-modal-mount [data-thu-lai]')];
    M.hong = null;
    thuHop.push(await bam('#bc-modal-mount [data-thu-lai]', XONG), await phim('Escape'));
    kiem(`${ten}: chỉ dùng bàn phím (Enter mở, Tab rồi Enter ở nút Đóng), hay bấm Thử lại trong hộp thoại, thì đóng xong cũng về đúng ngày đó`,
        J([banPhim, thuHop]) === J([['trong hộp', ngay, true], ['trong hộp', 'trong hộp', ngay]]), J([banPhim, thuHop]));
    // Đang mở hộp mà Quay lại: màn trước về đúng chỗ ngay từ khung hình đầu, tiêu điểm không kéo trang tới nút vừa bấm
    await bam(NGAY, XONG);
    await trang(M, () => { window.__dau = null; history.back(); });
    const lui = [await dau(M), !!await M.page.$('.bc-modal-content')];
    await xong(M);
    lui.push(await cho(M));
    kiem(`${ten}: đang mở hộp thoại mà Quay lại${cu ? ' trên iPhone cũ' : ''}: màn trước ở đúng ${yTet}px ngay từ khung hình đầu`, yTet > 200 && J(lui) === J([yTet, false, yTet]), J([yTet, lui]));
    if (M.hep) {
        const them = [await bam('#bc-nav-more', '.bc-menu-tile')];
        await M.page.mouse.click(rong / 2, 12);   // chạm vào nền phía trên hộp
        them.push(await tieu(), !!await M.page.$('.bc-modal-content'), await cho(M));
        kiem(`${ten}: bảng "Thêm" cũng vậy: chạm ra ngoài thì đóng, tiêu điểm về nút Thêm, trang đứng yên`, J(them) === J(['trong hộp', 'bc-nav-more', false, yTet]), J(them));
    }
    // Chia sẻ lãnh đạo: nút bị khoá lúc chờ máy chủ, rồi danh sách tải lại ngay sau lưng hộp thoại. Người xem có chạm vào chỗ trống trong lúc chờ
    await sang(M, '/chia-se');
    const AI = 'ld3@thu.local', CAP = `[data-issue="${AI}"]`;
    M.page.on('dialog', (d) => d.accept('Máy thử'));
    await trang(M, (s) => { document.querySelector(s).__cu = 1; }, CAP);
    const thaCap = giuLai(M, 'issue_link');
    await M.page.click(CAP);
    await M.page.waitForSelector(`${CAP}:disabled`);
    await M.page.click('#bc-view .bc-view-banner-title');
    await thaCap((route, t) => (t.endsWith('issue_link') ? route.fulfill({ json: { message: { url: 'https://bc.example.com/x?k=thu', user: AI } } }).then(() => true) : false));
    const cap = [await tieu(), await phim('Escape'), await trang(M, () => !document.activeElement.__cu && document.activeElement.isConnected)];
    kiem(`${ten}: Chia sẻ lãnh đạo: cấp link xong thì tiêu điểm vào hộp; danh sách đã tải lại, đóng hộp thì về nút mới của đúng người đó`, J(cap) === J(['trong hộp', AI, true]), J(cap));
    await dong(M, `${ten}, bảng, công tắc, hộp thoại`);
}

/** iPad nằm ngang: menu trái vẫn chiếm chỗ nên phần nội dung hẹp hơn máy tính nhiều. Nhãn đặt dài hơn số của bộ kiểm cho giống thật. */
async function nhomMayBang() {
    const M = await mo({ rong: 1024, cao: 768 }), RONG = [900, 1024, 1080, 1133, 1180, 1280, 1366], ra = [];
    for (const loai of ['Xe tải 2,5 tấn', 'Xe tải thùng kín 2,5 tấn, có bàn nâng và camera hành trình']) {
        M.hong = async (route, t) => {
            if (!t.endsWith('vc.get_overview')) return false;
            const j = JSON.parse((await lay(route)).body);
            j.message.xe.can_xu_ly.forEach((x, i) => Object.assign(x, { xe: `29H-000.0${i}`, loai, viec: [{ viec: 'Thay dầu', muc: 'sap_den', con_km: 1250, con_ngay: 12 }] }));
            j.message.xe.chi_phi_nam.rows.forEach((x, i) => { x.loai = ['Sửa chữa, bảo dưỡng', 'Phí cầu đường'][i % 2]; });
            await route.fulfill({ json: j });
            return true;
        };
        await sang(M, '/tet');
        await sang(M, '/van-chuyen');
        const thay = [];
        for (const w of RONG) {
            await M.page.setViewportSize({ width: w, height: 768 });
            await nghi(100);
            thay.push(await trang(M, () => {   // [cách xếp, phần thò ra khỏi khung, phần khuất phải cuộn của từng bảng]
                const g = document.querySelector('.bc-grid-split'), [x, y] = [...g.children].map((e) => e.getBoundingClientRect());
                return [x.top === y.top ? 'cạnh nhau' : 'hai hàng', Math.max(0, Math.round(Math.max(x.right, y.right) - g.getBoundingClientRect().right)),
                    ...[...g.querySelectorAll('.bc-table-scroll')].map((e) => Math.max(0, e.scrollWidth - e.clientWidth - 1))];
            }));
        }
        ra.push(thay);
    }
    const [vua, dai] = ra;
    kiem(`${RONG.join(', ')}px: Vận chuyển, hai bảng Đội xe thấy đủ mọi cột, không bị cắt, không phải cuộn ngang; 1024px không đủ chỗ thì mỗi bảng một hàng, 1366px đứng cạnh nhau`,
        vua.every((x) => J(x.slice(1)) === '[0,0,0]') && vua[1][0] === 'hai hàng' && vua[6][0] === 'cạnh nhau', J(vua));
    kiem('Vận chuyển, nhãn dài hết cỡ: bảng rộng hơn cả hàng thì cuộn ngang trong khung của nó, vẫn không bị cắt', dai.every((x) => x.length === 4 && !x[1]) && dai[0][2] > 0, J(dai));
    await dong(M, 'Vận chuyển trên iPad nằm ngang');
}

// ─── Chạy ────────────────────────────────────────────────────────────────────
const KHUC = 3, KHUC_XET = Math.min(KHUC, CHI_MAN.length || KHUC), NHOM = [
    ...[1366, 390].flatMap((r) => Array.from({ length: KHUC }, (_, i) => ['man', () => nhomMan(r, i, KHUC)])),
    ['man', () => nhomMan(390, 0, 1, 'xem')],
    ...[1366, 390].flatMap((r) => [['cham', () => nhomCham(r)], ['cham', () => nhomKhoiTren(r)], ['cham', () => nhomTreo(r)], ['giu', () => nhomGiu(r)], ...[0, 1].map((i) => ['giu', () => nhomThuLai(r, i, 2)]), ['giu', () => nhomTruot(r)], ['giu', () => nhomNen(r)], ['giu', () => nhomDocDo(r)], ['muc', () => nhomMuc(r)]]),
    ...[1366, 390].flatMap((r) => [['doc', () => nhomDungYen(r)], ['doc', () => nhomDoiThang(r)], ['doc', () => nhomBam(r)]]), ['giu', nhomVuot], ['giu', nhomNgang], ...Array.from({ length: 4 }, (_, i) => ['nut', () => nhomNut(i, 4)]), ['nut', nhomTep],
    ...[1366, 390].flatMap((r) => Array.from({ length: 2 }, (_, i) => ['loi', () => nhomLoi(r, i, 2)])), ['loi', () => nhomLoi(390, 0, 1, 'xem')], ...[0, 1].map((i) => ['loi', () => nhomVeMuon(i, 2)]),
    ['nho', () => nhomNho(1366)], ['nho', () => nhomNho(390)],
    ...[1366, 390].flatMap((r) => Array.from({ length: KHUC_XET }, (_, i) => [['bang', () => nhomBang(r, i, KHUC_XET)], ['chon', () => nhomChon(r, i, KHUC_XET)]]).flat()),
    ['rieng', () => nhomRieng(1366)], ['rieng', () => nhomRieng(390)], ['rieng', nhomNhap], ['rieng', nhomTuMoi],
    ...[320, 390, 1366].map((r) => ['hinh', () => nhomHinh(r)]), ['hinh', nhomMayBang],
].filter(([t]) => !CHON.size || CHON.has(t));
const kq = [];
let i = 0;
await Promise.all(Array.from({ length: Number(process.env.KHUNG_SONG) || 4 }, async () => {
    while (i < NHOM.length) {
        const [ten, chay] = NHOM[i++];
        try { kq.push([ten, await chay()]); } catch (e) { kiem(`nhóm ${ten} chạy hết`, false, e.stack); }
    }
}));
const man = kq.filter(([t, r]) => t === 'man' && r).map(([, r]) => r);
if (man.length) kiem(`đủ màn, và phần lớn màn đủ dài để cuộn: ${man.map((r) => r.join(' màn, cuộn được ')).join(' · ')}`,
    man.every(([n]) => n >= 21) && man.reduce((s, [, k]) => s + k, 0) >= 45, J(man));
await trinhDuyet.close();
console.log(truot ? `TRƯỢT ${truot} phép (đạt ${dat})` : `ĐẠT ${dat} phép`);
process.exit(truot ? 1 : 0);

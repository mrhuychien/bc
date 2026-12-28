// Chỗ cuộn của trang: mở màn khác thì từ đầu trang; Quay lại, Tiến, tải lại trang, Làm mới, đổi tham số thì vẫn ở chỗ đang xem.
//
// Màn vẽ lại từ khung chờ nên trình duyệt không tự lo được: mở màn mới thì nó để nguyên chỗ cuộn của màn vừa rời; quay lại thì nó trả chỗ cũ lúc
// trang còn ngắn nên lại tụt về đầu. Ở đây mỗi mục lịch sử có một số (history.state.bcCho), chỗ cuộn cất theo số đó. Về chỗ cũ thì giữ sẵn chiều cao
// của trang tới khi tải xong, và khối đang đọc đứng yên trên màn hình dù các khối phía trên nó tới trước hay tới sau.

import * as api from './api.js';
import { mangTheo } from './nho-chon.js';

// LE: thanh đầu trang, thanh menu dưới (cả phần chừa ở đáy iPhone) che nhiều nhất chừng này; trang nhích ít hơn thế thì chưa phải là sang đọc chỗ khác
const KHOA = 'bc_cho_cuon', LE = 100;
const cho = docCho();   // số của mục → dangXem() lúc rời nó; cất vào sessionStorage để tải lại trang vẫn còn
let so = null, dem = 0;
let daVe = null;        // số của mục đã vẽ ra màn hình
let mang = null;        // mục mới đang mang tạm các lựa chọn của mục trước (nhan)
let giu = null;         // lần về chỗ cũ của màn đang xem: {y: chỗ phải về, moc: khối đang đọc lúc ở chỗ đó, toi: chỗ về tới được, no: đã tải xong mà
                        // vẫn chưa đúng chỗ, hay khối đó hỏng, rieng: màn tự giữ chỗ, nut: moc là khối có chỗ vừa bấm}
let nhac = 0;           // khung hình kế của nhacLai(), 0: trang đã dừng
let troi = 0;           // lúc trang cuộn gần nhất
let troiCu = 0;         // như trên, tính tới lúc đổi mục lịch sử: sau đó trình duyệt tự trả chỗ cuộn, không phải người xem cuộn

// Vừa tải lại trang mà có chỗ đã cất: ở đây tự về. Trình duyệt mà cũng về thì nó đè lên bằng chỗ của trang trước đó, có khi là một trang báo lỗi ngắn.
if (cho.has(history.state?.bcCho) && document.readyState !== 'complete') {
    history.scrollRestoration = 'manual';
    window.addEventListener('load', () => setTimeout(() => { history.scrollRestoration = 'auto'; }));
}

function docCho() {
    try { return new Map(JSON.parse(sessionStorage.getItem(KHOA) || '[]')); } catch { return new Map(); }
}

const tren = (e) => e.getBoundingClientRect().top;
const thay = (e) => tren(e) + e.offsetHeight > LE && tren(e) < window.innerHeight - LE;
const dangCho = (e) => [...e.querySelectorAll('.bc-skeleton')].some((k) => k.offsetHeight);
const cauLoi = () => [...document.querySelectorAll('#bc-view [data-loi]')].filter((x) => x.offsetHeight);
/** Chính khối đó hỏng; khối con của nó hỏng thì vẫn còn số để đọc. */
const hong = (id) => cauLoi().some((x) => x.closest('[id]').id === id);
/** [id của khối, mép trên của nó ở đâu trên màn hình, lúc đó nó đang báo lỗi hay cả màn không có số nào] */
const diem = (e) => [e.id, tren(e), hong(e.id) || (!api.dangGoi?.() && api.daDuoc?.() === 0)];
/** Khối đang đọc: phần tử có id, đã có số hay đã báo lỗi, nằm sát phía trên giữa màn hình; đang ở phần giới thiệu đầu trang thì là cả trang. Còn đang tải mà
 *  trong màn hình chưa có khối nào như thế thì chưa đọc gì. */
function mocNay() {
    const het = [...document.querySelectorAll('#bc-view, #bc-view [id]')].reverse();
    const doc = (x) => x.offsetHeight && tren(x) < window.innerHeight / 2 && !dangCho(x);
    const e = het.find(doc);
    return e && (!api.dangGoi?.() || het.some((x) => thay(x) && doc(x))) ? diem(e) : null;
}
/** Cuộn thêm `buoc` px thì khối đó ở đâu. */
const doi = (moc, buoc) => moc && [moc[0], moc[1] - buoc, moc[2]];

/** [chỗ đang xem, khối đang đọc ở chỗ đó] */
function dangXem() {
    const y = Math.round(window.scrollY), buoc = giu ? y - giu.toi : NaN;
    // Đang tải, hay báo lỗi, thì trang ngắn nên chưa về tới nơi: người xem chưa cuộn đi đâu thì chỗ của họ vẫn là chỗ phải về.
    return Math.abs(buoc) <= LE ? [giu.y + buoc, doi(giu.moc, buoc)] : [y, mocNay()];
}
/** Bấm Thử lại ở một khối: còn chỗ đọc dở chưa về được không. Đã cuộn đi chỗ khác rồi mới bấm thì thôi nhớ chỗ đó. */
export function conNo() {
    if (giu?.no !== undefined && Math.abs(window.scrollY - giu.toi) > LE) giu = null;
    return !!giu?.no;
}

function nho() {
    if (!so || so !== daVe) return;   // máy bận, bấm liền hai màn: màn giữa chưa kịp vẽ, trang còn đứng ở chỗ của màn trước
    const o = dangXem();
    cho.delete(so);   // mục vừa dùng xuống cuối sổ: đầy thì bỏ mục lâu không dùng nhất
    cho.set(so, o);
    if (cho.size > 100) cho.delete(cho.keys().next().value);
}

/** Nhận mục lịch sử hiện tại. Mục vừa mở chưa có số. */
function nhan() {
    if (mang && mang !== daVe) mangTheo(mang);   // máy bận, bấm liền hai màn: màn giữa chưa vẽ ra thì chưa ai chọn gì ở đó
    const truoc = so;
    so = history.state?.bcCho;
    if (so) return;
    so = `${Date.now().toString(36)}.${++dem}`;
    try { history.replaceState({ ...history.state, bcCho: so }, ''); } catch { /* Safari: quá 100 lần trong 30 giây */ }
    // Bấm một liên kết trỏ tới chính địa chỉ đang xem thì mục cũ bị thay mà màn hình vẫn y nguyên: các lựa chọn đang thấy là của mục này. Lúc này chưa
    // biết có phải thế không, cứ mang theo; vao() vẽ mới thì bỏ.
    mangTheo(so, truoc);
    mang = so;
}

// popstate tới trước khi trình duyệt đổi chỗ cuộn: lúc này vẫn đọc được chỗ của màn vừa rời.
window.addEventListener('popstate', () => {
    troiCu = troi;
    nho();
    nhan();
    setTimeout(() => { if (!cho.has(so)) daVe = so; });   // bấm một liên kết trỏ tới chính địa chỉ đang xem: không có lượt vẽ nào
});
/** Mục lịch sử vừa tới đã từng xem, mà trên màn hình còn là của mục khác: hai mục liền nhau trùng địa chỉ thì không có hashchange. */
export const chuaVe = () => so !== daVe && cho.has(so);

window.addEventListener('scroll', () => { troi = Date.now(); }, { passive: true });

function cat() {
    try { sessionStorage.setItem(KHOA, JSON.stringify([...cho, [so, dangXem()]])); } catch { /* bị chặn: chỉ mất chỗ khi tải lại trang */ }
}
window.addEventListener('pagehide', cat);
document.addEventListener('visibilitychange', () => { if (document.hidden) cat(); });   // điện thoại bỏ trang nằm nền mà không báo

/** Tải xong mà còn thiếu, người xem lại đã chọn tháng khác, sang thẻ khác: số mới là chuyện khác, thôi nhớ chỗ đọc dở. */
const sangViecKhac = (e) => {
    if (giu && giu.no !== undefined && e.target.closest?.('#bc-view') && !e.target.closest('[data-thu-lai], [data-tai-trang]')) giu = null;
};
/** Còn đang tải mà bấm mở một phần ngay trong trang: khối có nút đó đứng yên, phần mở ra đẩy khối đọc dở xuống thì trang không đi theo. Lấy khối chứ không
 *  lấy nút: "Xem thêm" nằm dưới các dòng nó vừa mở ra. Chạm vào ô xám, vào câu báo lỗi thì có gì để mở đâu. */
const bamCho = (e) => {
    if (!giu || giu.rieng || giu.no !== undefined || e.target.closest?.('[data-thu-lai], [data-tai-trang]')) return;
    const nut = e.target.closest?.('a, button, select, input, summary, label, tr'), khoi = (x) => x?.closest?.('#bc-view [id]');
    const k = khoi(nut ? nut.parentElement : e.target) || khoi(nut), y = window.scrollY;
    if (k && (nut || !(dangCho(k) || k.querySelector('[data-loi]')))) Object.assign(giu, { y, toi: y, moc: diem(k), nut: true });
};
document.addEventListener('click', (e) => { if (e.target.closest?.('button')) sangViecKhac(e); bamCho(e); }, true);
document.addEventListener('change', sangViecKhac, true);

/** Đưa khối đang đọc về đúng chỗ của nó trên màn hình: phần phía trên nay dài ngắn khác lúc đó (còn đang tải, có khối hỏng, bảng mở thêm đã thu lại).
 *  Trả về: khối đó còn không. */
function veMoc(moc) {
    const e = moc && document.getElementById(moc[0]);
    if (!e?.offsetHeight) return false;
    const buoc = tren(e) - moc[1];
    if (Math.abs(buoc) >= 1) window.scrollBy(0, buoc);   // đang đúng chỗ thì không gọi, kẻo ngắt cú vuốt của người xem
    return true;
}
/** Tải xong: về khối đang đọc. Khối đó vừa hỏng, nay trống không, hay cả màn chỉ còn câu báo lỗi (conSo: không) và các khung trống, thì đưa câu báo gần nhất
 *  và nút của nó vào màn hình (dungYen: thôi, để nguyên). Đã hỏng từ lúc ở chỗ đó thì câu báo ấy họ đọc rồi. Trả về: khối đó còn không. */
function timChoDoc(y, moc, conSo, dungYen) {
    const loi = cauLoi(), cao = window.innerHeight;
    if (moc && (moc[2] || (conSo && !hong(moc[0]))) && veMoc(moc)) return true;
    if (!loi.length) window.scrollTo(0, y);
    else if (!dungYen && !loi.some((x) => tren(x) >= LE && tren(x) + x.offsetHeight <= cao - LE)) {
        const cach = (x) => tren(x) + x.offsetHeight / 2 - cao / 2;   // tới giữa màn hình
        window.scrollBy(0, cach([...loi].sort((a, b) => Math.abs(cach(a)) - Math.abs(cach(b)))[0]));
    }
    return false;
}

/** Màn vừa rời đang trượt êm tới một khối (scrollIntoView smooth) thì trình duyệt còn đẩy thêm một bước: khung hình sau cuộn lại. dang: trang còn trôi
 *  theo đà (vuốt mạnh rồi bấm Quay lại), cuộn lại một lần không dừng được, phải khoá cuộn chừng 0,1 giây. Thanh cuộn chiếm chỗ (máy dùng chuột): khoá thì
 *  trang giật ngang, mà máy đó không có đà, nên chỉ cuộn lại. Máy bận thì không biết trang còn trôi: khung hình đầu mà trang đã rời chỗ vừa đặt là còn. */
function nhacLai(ve, dang) {
    const goc = document.documentElement, khoa = () => { if (goc.clientWidth === window.innerWidth) goc.classList.add('bc-dung-troi'); };
    let het = 0;
    if (dang) khoa();
    const buoc = () => {
        if (ve() && !het && !dang) { dang = true; khoa(); }
        het = het || Date.now() + (dang ? 120 : 0);   // tính từ khung hình đầu: lượt vẽ màn có khi lâu hơn chừng đó
        nhac = Date.now() < het ? requestAnimationFrame(buoc) : 0;
        if (!nhac) goc.classList.remove('bc-dung-troi');
    };
    nhac = requestAnimationFrame(buoc);
}

/**
 * Gọi ngay trước khi vẽ màn. cungMan: vẫn đường dẫn đang xem. veLai: vẽ lại đúng mục đang xem (Làm mới, Thử lại). motKhoi: chỉ một khối tải lại, trang
 * đứng yên ở nút vừa bấm, khối đó xong mới về chỗ đọc dở. tuLo: màn tự cất chỗ của nó trong history.state[tuLo].y và tự về đó khi vẽ xong; ở đây chỉ đưa
 * về đầu trang khi mới mở, về chỗ đó và giữ sẵn chiều cao khi quay lại.
 * Trả về hàm để gọi khi màn vẽ xong.
 */
export function vao({ cungMan, veLai, motKhoi, tuLo } = {}) {
    const khung = document.getElementById('bc-view'), dangO = dangXem(), dangThay = [Math.round(window.scrollY), mocNay()];
    if (!so || history.state?.bcCho !== so) { nho(); nhan(); }
    if (mang === so && !veLai) mangTheo(so);
    mang = null;
    if (!motKhoi) api.luotMoi?.();
    const vuaTai = !daVe;
    daVe = so;
    const daXem = cho.has(so) && !veLai, rieng = !!tuLo && (daXem || cungMan);
    // Vẽ lại thì về chỗ đọc dở, dù trang đang ngắn vì tải hỏng. Đổi tham số thì đứng yên ở chỗ đang thấy; bấm lại mục menu của màn đang xem (địa
    // chỉ không kèm gì) là mở lại từ đầu.
    const dungYen = cungMan && location.hash.includes('?');
    const [y, moc] = rieng ? [0] : daXem ? cho.get(so) : veLai ? dangO : dungYen ? dangThay : [0], tu = motKhoi ? dangThay[0] : y;
    const vuaBam = motKhoi || (dungYen && !daXem && !veLai);   // vừa bấm một nút trong màn: đang tải thì để yên nút đó, xong mới đi theo khối đang đọc
    let den = rieng ? history.state?.[tuLo]?.y || 0 : tu;
    const ve = () => {   // trả về: trang có đang ở chỗ khác không
        const khac = Math.abs(window.scrollY - den) > 1;
        window.scrollTo(0, den);
        return khac;
    };
    const tha = () => { khung.style.minHeight = ''; khung.classList.remove('bc-giu-cho'); };
    giu = null;
    cancelAnimationFrame(nhac);
    nhac = 0;
    document.documentElement.classList.remove('bc-dung-troi');
    tha();
    if (y || den) {
        khung.style.minHeight = `calc(${Math.max(y, den)}px + 100vh)`;   // vh: đang chờ mà xoay điện thoại thì vẫn đủ dài
        khung.classList.add('bc-giu-cho');
    }
    ve();
    // Trang vừa tải thì chưa có màn nào trước đó để mà trôi. Nhắc lại ở đó chỉ có hại: máy bận, hay tab mở ở nền, thì khung hình sau tới muộn, lúc người
    // xem đã tự cuộn, hay màn đã tự cuộn tới bảng cần xem.
    const dangTroi = Date.now() - (veLai ? troi : troiCu) < 150;
    // Màn tự giữ chỗ mà đã có số thì đã tự cuộn tới bảng cần xem: máy bận, khung hình đầu tới sau lúc đó thì đừng kéo lại.
    if (dangTroi || !vuaTai) nhacLai(() => (!tuLo || dangCho(khung)) && ve(), dangTroi);
    if (!rieng && !y && !tu) return () => {};
    const g = giu = { y, moc, toi: rieng ? NaN : tu, rieng };
    let veXong = false, diXa = false, lang = true;
    // Đang tải mà người xem tự cuộn thì chỗ phải về dời theo; cuộn hẳn đi (diXa) thì khối đang thấy là khối đang đọc. Trước mắt còn trống trơn, hay màn vừa
    // vẽ thêm (lang: không) mà họ không cuộn, thì vẫn nhắm khối cũ.
    const bam = () => {
        if (g !== giu || g.no !== undefined) { mat.disconnect(); return; }
        if (nhac || rieng) return;
        // Trang vừa ngắn lại (một khối hỏng) thì trình duyệt kéo chỗ cuộn lên theo cuối trang: đó không phải là người xem cuộn.
        const cuoi = document.documentElement.scrollHeight - window.innerHeight, buoc = Math.min(window.scrollY, cuoi) - Math.min(g.toi, cuoi);
        Object.assign(g, { y: g.y + buoc, moc: doi(g.moc, buoc), nut: g.nut && !buoc });
        diXa = diXa || Math.abs(g.y - y) > LE;
        if (diXa || g.nut || !vuaBam) veMoc(g.moc);
        if (diXa && (buoc || lang) && !g.nut && [...khung.children].some(thay)) Object.assign(g, { y: window.scrollY, moc: mocNay() });
        den = g.toi = window.scrollY;
    };
    const mat = new MutationObserver(() => { lang = false; bam(); });   // khối nào vừa vẽ xong thì chỉnh ngay, trước khi nó hiện ra
    mat.observe(khung, { childList: true, subtree: true });
    (async () => {
        // Có màn vẽ xong khung rồi mới tải tiếp từng khối: chờ tới khi không còn lời gọi nào trong 0,3 giây (CDN còn trả lib/api.js cũ thì chưa có
        // dangGoi: chỉ chờ 0,3 giây). Màn đã vẽ, hay chỉ còn đợi tệp bên ngoài (thư viện biểu đồ), thì chờ một phút thôi, vì có thứ không bao giờ về.
        for (let im = 0, n = 0; im < 3 && n < 600;) {
            await new Promise((r) => { setTimeout(r, 100); });
            if (g !== giu) return;
            bam();
            lang = true;
            const dangGoi = api.dangGoi?.();
            if (veXong || !dangGoi) n++;
            im = veXong && !dangGoi ? im + 1 : 0;
        }
        const conSo = api.daDuoc?.() !== 0;
        tha();
        giu = null;
        if (!((rieng || diXa) && conSo)) {   // không thì để yên: màn tự giữ chỗ, hay người xem đã tự cuộn đi mà vẫn có số để đọc
            const con = timChoDoc(rieng ? window.scrollY : g.y, g.moc, conSo, motKhoi), lech = Math.abs(window.scrollY - g.y) > 1;
            // Còn thiếu thì nhớ tiếp chỗ này và khối này: Thử lại, Làm mới, đi rồi về là tìm lại.
            if (!rieng && (lech || khung.querySelector('[data-loi]'))) giu = Object.assign(g, { toi: window.scrollY, no: lech || !con });
        }
        den = window.scrollY;   // máy bận, khung hình của nhacLai() tới sau lúc này: nhắc lại chỗ này, không phải chỗ lúc còn chờ
    })();
    return () => { veXong = true; };
}

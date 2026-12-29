// #/dong-tien/so, #/bao-cao-tai-chinh/so: sổ của một tài khoản trong kỳ. ?tk= khoá của tài khoản, ?ky=, ?xep=big số lớn trước, ?loc= in | out chỉ tiền vào, tiền ra (tài khoản tiền).
// Điện thoại: như sao kê ngân hàng, gom theo ngày; máy tính: bảng đủ cột. Bấm một dòng thì mở ra: các tài khoản đối ứng, số dư sau chứng từ đó.

import * as api from '../lib/api.js';
import * as K from '../lib/ky.js';
import { currentRoute } from '../lib/router.js';
import { escapeHtml, fmtNum } from '../lib/format.js';
import { chuTien } from '../lib/tien.js';
import { daChon, nhoChon } from '../lib/nho-chon.js';
import { moDuoc, noiQuayRa, noiVaoSau, veDongVua } from '../lib/vao-sau.js';
import { skeleton } from '../components/skeleton.js';
import { emptyState } from '../components/empty-state.js';
import { bindTabs, tabs } from '../components/tabs.js';
import { kyDau, manKy } from '../components/chon-ky.js';
import { coMui, noiBang } from '../components/bang-dong.js';

const TRANG = 60;   // số dòng mỗi lần hiện thêm
const NHAN_VIEN = 'Lương, tạm ứng, hoàn chi của nhân viên';
const THU = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
const co = (v) => Math.abs(v || 0) > 0.5;
/** Chữ của hai chiều và của số dư, theo loại tài khoản. */
const CHU = { cash: ['Tiền vào', 'Tiền ra', 'Còn lại'], balance: ['Tăng', 'Giảm', 'Số dư'], profit: ['Ghi tăng', 'Ghi giảm', ''] };

/** Vào từ đâu / ra cho việc gì của tài khoản tiền: phần mở ra dưới dòng Tiền vào, Tiền ra. */
function khoanHtml(d, chieu, tk) {
    return d[`${chieu}_groups`].map((x) => `<tr class="bc-tc-bam"><th scope="row"><a class="bc-tc-nut" data-sau="${chieu}-${x.key}"
        href="#/dong-tien/khoan?tk=${encodeURIComponent(tk)}&k=${x.key}&chieu=${chieu}&ky=${d.period.key}"><span class="bc-tc-ten">${coMui(x.label, '›')}</span></a></th>
        <td>${fmtNum(x.amount)}</td></tr>`).join('');
}

function tomHtml(d, tk, mo) {
    const a = d.account, tien = a.kind === 'cash', [tang, giam] = CHU[a.kind], dau = `Đầu ngày ${K.ngay(d.period.from)}`, cuoi = `Hết ngày ${K.ngay(d.period.to)}`;
    const hang = (ten, v, d1 = '', cls = '') => `<tbody><tr class="${cls}"><th scope="row"><span class="bc-tc-nut">${ten}</span></th>
        <td class="${v < -0.5 && !d1 ? 'bc-tc-am' : ''}">${d1}${fmtNum(d1 ? Math.abs(v) : v)}</td></tr></tbody>`;
    const moRa = (ten, v, d1, chieu) => {
        const con = khoanHtml(d, chieu, tk), id = `so-${chieu}`, dang = mo.has(id);
        if (!con) return hang(ten, v, d1);
        return `<tbody><tr class="bc-tc-bam"><th scope="row"><button type="button" class="bc-tc-nut" aria-expanded="${dang}" aria-controls="${id}"><span class="bc-tc-ten">${
            coMui(ten, dang ? '▴' : '▾')}</span></button></th><td>${d1}${fmtNum(v)}</td></tr></tbody><tbody id="${id}" class="bc-tc-con" ${dang ? '' : 'hidden'}>${con}</tbody>`;
    };
    const dong = tien ? [hang(dau, d.opening), moRa(tang, d.in, '+ ', 'in'), moRa(giam, d.out, '− ', 'out'), co(d.transfer_in) ? hang('Chuyển đến từ tài khoản khác', d.transfer_in, '+ ') : '',
        co(d.transfer_out) ? hang('Chuyển sang tài khoản khác', d.transfer_out, '− ') : '', hang(cuoi, d.closing, '', 'bc-tc-tong')]
        : a.kind === 'balance' ? [hang(dau, d.opening), hang(tang, d.inc, '+ '), hang(giam, d.dec, '− '), hang(cuoi, d.closing, '', 'bc-tc-tong')]
            : [...(co(d.dec) ? [hang(tang, d.inc, '+ '), hang(giam, d.dec, '− ')] : []), hang('Cộng trong kỳ', d.closing, '', 'bc-tc-tong')];
    return `<table class="bc-tc-bang bc-tc-tom">${dong.join('')}</table>${ghiHtml(d)}`;
}
/** Lời giải thích dưới phần tóm tắt: số dư gồm hai bên, bút toán kết chuyển không kể. */
function ghiHtml(d) {
    const s = d.split, ghi = [], ben = s?.party;
    if (s && co(s.receivable) && co(s.payable)) {
        const thu = chuTien(s.receivable), tra = chuTien(s.payable), n1 = fmtNum(s.receivable_count), n2 = fmtNum(s.payable_count);
        ghi.push(`${ben === 'customer' ? `${n1} khách còn nợ ${thu}, ${n2} khách trả trước ${tra}.` : ben === 'supplier' ? `Còn nợ ${n2} nhà cung cấp ${tra}, đã trả trước ${n1} nhà cung cấp ${thu}.`
            : `Còn phải thu ${thu}, còn phải trả ${tra}.`} Bảng cân đối ghi hai số này ở hai bên, không trừ cho nhau.`);
    }
    if (d.closed) ghi.push(`Không kể ${fmtNum(d.closed.count)} bút toán kết chuyển cuối kỳ, ${chuTien(d.closed.amount)}: đó là việc khoá sổ, không phải doanh thu hay chi phí.`);
    const [mang, ten, ai] = { customer: ['cong-no', 'Phải thu', 'khách'], supplier: ['phai-tra', 'Phải trả & quỹ', 'nhà cung cấp'] }[ben] || [];
    return `${ghi.map((x) => `<div class="bc-tc-ghi">${x}</div>`).join('')}
        ${mang && moDuoc(mang) ? `<a class="bc-tc-lien" href="#/${mang}">Xem từng ${ai} ở mục ${escapeHtml(ten)} ›</a>` : ''}`;
}

/** Dòng này là gì: tên khách, nhà cung cấp, không có thì tài khoản đối ứng. Diễn giải trên chứng từ không đọc vì có khi ghi tên người. */
function lyDo(r, a) {
    const d = r.counter[0];
    if (r.transfer) return `${r.inc ? 'Nhận từ' : 'Chuyển sang'} ${d?.name || 'tài khoản khác'}`;
    if (r.customer || r.supplier) return r.customer || r.supplier;
    if (r.customers || r.suppliers) return r.customers ? `${fmtNum(r.customers)} khách hàng` : `${fmtNum(r.suppliers)} nhà cung cấp`;
    if (!d) return r.inc === r.dec ? 'Ghi qua lại trong cùng tài khoản' : 'Chứng từ chỉ ghi một bên';
    return d.cash && a.kind !== 'cash' ? `${(r.inc > r.dec) === (a.side === 'debit') ? 'Chi từ' : 'Thu vào'} ${d.name}` : d.name;
}
function dongHtml(r, i, d) {
    const a = d.account, lon = d.sort === 'big', v = r.inc - r.dec, id = `so-ct-${i}`, so = (x) => (co(x) ? fmtNum(x) : '');
    const phu = `${lon ? `<span class="bc-tc-hep-i">${K.ngay(r.date)} · </span>` : ''}${escapeHtml(r.staff ? 'cộng cả ngày, không hiện từng phiếu' : `${r.kind} ${r.voucher}`)}`;
    const chu = `<span class="bc-tc-ten">${r.staff ? NHAN_VIEN : coMui(lyDo(r, a), '▾')}<small>${phu}</small></span>`;
    const dau = v < 0 ? '−' : a.kind === 'profit' || !co(v) ? '' : '+', mau = a.kind === 'cash' ? (v < 0 ? 'bc-tc-c-ra' : 'bc-tc-c-vao') : 'bc-tc-nay';
    const doi = r.staff ? '' : [...new Set(r.counter.map((c) => c.no || c.name))].join(', ') + (r.counter_more ? ', …' : '');
    return `<tr class="${r.staff ? '' : 'bc-tc-bam'}" data-i="${i}"><td class="bc-tc-rong bc-tc-ngay">${K.ngay(r.date)}</td>
        <th scope="row">${r.staff ? `<span class="bc-tc-nut">${chu}</span>` : `<button type="button" class="bc-tc-nut" aria-expanded="false" aria-controls="${id}">${chu}</button>`}</th>
        <td class="bc-tc-rong bc-tc-doi">${escapeHtml(doi)}</td><td class="bc-tc-hep ${mau}">${dau}${fmtNum(Math.abs(v))}</td>
        <td class="bc-tc-rong">${so(r.inc)}</td><td class="bc-tc-rong">${so(r.dec)}</td>
        ${a.kind === 'profit' ? '' : `<td class="bc-tc-rong bc-tc-phu-so">${lon ? '' : fmtNum(r.balance)}</td>`}</tr>
        ${r.staff ? '' : `<tr class="bc-tc-ct" id="${id}" hidden><td colspan="${a.kind === 'profit' ? 5 : 6}"></td></tr>`}`;
}
/** Phần mở ra của một dòng. */
function ctHtml(r, a) {
    const quaLai = (c) => c.no === a.no && c.name === a.name;   // chuyển nợ giữa hai khách: ai tăng, ai giảm
    const dong = r.counter.map((c) => [`${c.no} ${c.name}`.trim() + (c.customer || c.supplier ? `, ${c.customer || c.supplier}` : ''), `${quaLai(c) && c.amount > 0 ? '+' : ''}${fmtNum(c.amount)}`]);
    return `<ul class="bc-tc-lan"><li><span>Ngày ghi sổ</span><b>${K.ngay(r.date)}</b></li>
        ${dong.length ? `<li class="bc-tc-lan-dau">Tài khoản đối ứng</li>` : ''}${dong.map(([ten, v]) => `<li><span>${escapeHtml(ten)}</span><b>${v}</b></li>`).join('')}
        ${r.counter_more ? `<li>và ${fmtNum(r.counter_more)} dòng khác</li>` : ''}
        ${a.kind === 'profit' || r.balance === null ? '' : `<li><span>${a.kind === 'cash' ? 'Còn lại' : 'Số dư'} sau chứng từ này</span><b>${fmtNum(r.balance)}</b></li>`}</ul>`;
}

function dsHtml(d, het) {
    const a = d.account, lon = d.sort === 'big', [tang, giam, du] = CHU[a.kind], loc = d.only, no = a.side === 'debit';
    if (!d.rows.length) {
        const chieu = { in: 'tiền vào', out: 'tiền ra' }[loc];
        return emptyState({ icon: '📭', title: chieu ? `Kỳ này không có ${chieu}` : 'Kỳ này không có chứng từ nào',
            message: chieu || a.kind === 'profit' ? '' : `Số dư vẫn là ${chuTien(d.closing)}.` });
    }
    const ghi = (ten, x) => `<th scope="col">${ten}${a.kind === 'cash' ? '' : `<small>ghi ${x ? 'Nợ' : 'Có'}</small>`}</th>`;
    let ngay = '', ra = '';
    d.rows.slice(0, het).forEach((r, i) => {
        if (!lon && r.date !== ngay) {
            ngay = r.date;
            const [y, m, dd] = r.date.split('-').map(Number), con = a.kind === 'profit' || loc ? '' : `<span>${a.kind === 'cash' ? 'còn' : 'số dư'} ${fmtNum(r.balance)}</span>`;
            ra += `<tr class="bc-tc-hep bc-tc-ngay-dau"><th scope="rowgroup" colspan="2"><span>${THU[new Date(y, m - 1, dd).getDay()]}, ${K.ngay(r.date, Number(d.period.to.slice(0, 4)))}</span>${con}</th></tr>`;
        }
        ra += dongHtml(r, i, d);
    });
    const con = d.rows.length - het;
    return `<table class="bc-tc-bang bc-tc-so-ct"><thead class="bc-tc-rong"><tr><th scope="col">Ngày</th><th scope="col">Nội dung</th><th scope="col">Đối ứng</th>
            ${ghi(tang, no)}${ghi(giam, !no)}${du ? `<th scope="col">${du}</th>` : ''}</tr></thead><tbody>${ra}</tbody></table>
        ${con > 0 ? `<button type="button" class="bc-btn bc-tc-them" data-them>Xem thêm ${fmtNum(Math.min(TRANG, con))} dòng, còn ${fmtNum(con)}</button>` : ''}
        ${con <= 0 && d.cut ? `<div class="bc-tc-ghi">Kỳ này có nhiều chứng từ: chỉ hiện ${fmtNum(d.rows.length)} dòng ${lon ? 'lớn nhất' : 'mới nhất'}.
            Chọn kỳ ngắn hơn để xem hết.</div>` : ''}`;
}

export async function render({ container, query, isCurrent }) {
    const duong = currentRoute().path, tc = duong.startsWith('/bao-cao-tai-chinh'), tk = query.tk || '';
    const st = Object.assign(kyDau(query), { xep: query.xep === 'big' ? 'big' : '', loc: ['in', 'out'].includes(query.loc) ? query.loc : '' });
    const mo = new Set(daChon('mo') || []);
    let het = daChon('het') || TRANG;
    container.innerHTML = `<a class="bc-tc-ve" data-ve>‹ ${tc ? 'Báo cáo tài chính' : 'Dòng tiền'}</a><div id="so-ten"></div><div id="so-ky"></div><div id="so-than"></div>`;
    const ve = container.querySelector('[data-ve]'), than = document.getElementById('so-than');
    const sua = () => { ve.href = tc ? `#/bao-cao-tai-chinh?xem=tai-khoan&ky=${st.ky}` : `#/dong-tien?ky=${st.ky}`; };
    const veDs = () => { document.getElementById('so-ds').innerHTML = dsHtml(st.d, het); };
    sua();
    noiQuayRa(ve);
    const man = manKy({
        goc: document.getElementById('so-ky'), than, st, isCurrent,
        url: () => { sua(); return `#${duong}?tk=${encodeURIComponent(tk)}&ky=${st.ky}${st.xep && `&xep=${st.xep}`}${st.loc && `&loc=${st.loc}`}`; },
        goi: () => api.call(`bc.api.${tc ? 'tc' : 'dt'}.get_account`, { tk, ky: st.tuChon ? st.ky : undefined, xep: st.xep || undefined, chieu: st.loc || undefined }),
        cho: skeleton(130) + skeleton(420),
        phu: (d) => K.doan(d.period),
        quen: () => { het = TRANG; nhoChon('het', undefined); },
        ve: (d) => {
            const a = d.account, tien = a.kind === 'cash';
            document.getElementById('so-ten').innerHTML = `<div class="bc-tc-tieu-de"><h2>${escapeHtml(a.name)}</h2>${a.no ? `<span>Tài khoản ${escapeHtml(a.no)}</span>` : ''}</div>`;
            than.innerHTML = `<div class="bc-card" id="so-tom">${tomHtml(d, tk, mo)}</div>
                <div class="bc-card" id="so-bang"><div class="bc-card-head"><h2 class="bc-card-title">${tien ? 'Từng lần thu chi' : 'Từng chứng từ'}</h2>
                    <select class="bc-input" id="so-xep" aria-label="Xếp theo"><option value="">Mới nhất trước</option>
                        <option value="big" ${d.sort === 'big' ? 'selected' : ''}>Số lớn trước</option></select></div>
                    ${tien ? tabs([{ key: '', label: 'Tất cả' }, { key: 'in', label: 'Tiền vào' }, { key: 'out', label: 'Tiền ra' }], d.only, 'loc') : ''}<div id="so-ds"></div></div>`;
            veDs();
            veDongVua(than);
            bindTabs(than, 'loc', (loc) => man.doi({ loc }));
            document.getElementById('so-xep').addEventListener('change', (e) => man.doi({ xep: e.target.value }));
        },
    });
    than.addEventListener('click', (e) => {
        if (!e.target.closest('[data-them]')) return;
        het += TRANG;
        nhoChon('het', het);
        veDs();
    });
    noiVaoSau(than);
    // Phần mở ra của từng chứng từ không cần nhớ, chỉ nhớ phần của dòng Tiền vào, Tiền ra.
    noiBang(than, mo, () => nhoChon('mo', [...mo].filter((x) => !x.startsWith('so-ct-'))), (phan, tr) => {
        if (tr.dataset.i) phan.firstElementChild.innerHTML = ctHtml(st.d.rows[Number(tr.dataset.i)], st.d.account);
    });
    await man.tai();
}

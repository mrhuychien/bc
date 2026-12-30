// #/dong-tien/khoan: một khoản tiền vào hay tiền ra gồm những gì. ?k= khoản, ?chieu= in | out, ?ky=, ?tk= chỉ phần đi qua một tài khoản tiền. Gộp theo khách, theo nhà
// cung cấp, còn lại theo tài khoản đối ứng; bấm một dòng thì mở ra từng lần. Tiền của nhân viên chỉ có tổng từng ngày.

import * as api from '../lib/api.js';
import * as K from '../lib/ky.js';
import { escapeHtml, fmtNum } from '../lib/format.js';
import { HOI_THEM, NHAN_VIEN, tien } from '../lib/tien.js';
import { daChon, nhoChon } from '../lib/nho-chon.js';
import { noiQuayRa } from '../lib/vao-sau.js';
import { skeleton } from '../components/skeleton.js';
import { emptyState } from '../components/empty-state.js';
import { kyDau, manKy } from '../components/chon-ky.js';
import { noiBang } from '../components/bang-dong.js';

function lanHtml(r, vao) {
    const qua = r.accounts?.length ? ` ${vao ? 'vào' : 'từ'} ${r.accounts.join(', ')}` : '';
    return `<li><span>${K.ngay(r.date)}${r.kind ? `<small>${escapeHtml(`${r.kind} ${r.voucher}${qua}`)}</small>` : ''}</span><b>${fmtNum(r.amount)}</b></li>`;
}

function dsHtml(d, mo) {
    if (!d.rows.length) return emptyState({ icon: '📭', title: 'Kỳ này không có khoản này' });
    const vao = d.group.dir === 'in', dem = {}, mot = d.period.from === d.period.to;
    const het = mot ? 'Xem đủ ở sổ của tài khoản tiền.' : 'Chọn kỳ ngắn hơn để xem hết.';
    return `<table class="bc-tc-bang bc-tc-ds"><tbody>${d.rows.map((x) => {
        // Nhớ dòng đang mở theo tên của nó: tải lại mà có khách mới chen vào giữa thì vẫn đúng dòng ấy mở. Hai khách trùng tên thì thêm số thứ tự.
        const ten = encodeURIComponent(x.staff ? 'nv' : x.customer || x.supplier || `${x.no} ${x.name}`), so = dem[ten] = (dem[ten] || 0) + 1;
        const id = `kt-${ten}${so > 1 ? `-${so}` : ''}`, dang = mo.has(id), lan = x.times.length + x.more;
        const phu = x.staff ? 'cộng theo ngày, không hiện từng phiếu' : `${fmtNum(lan)} lần${x.no ? ` · tài khoản ${x.no}` : ''}`;
        return `<tr class="bc-tc-bam"><th scope="row"><button type="button" class="bc-tc-nut" aria-expanded="${dang}" aria-controls="${id}"><span class="bc-tc-ten">${
            escapeHtml(x.staff ? NHAN_VIEN : x.sale && vao ? 'Bán hàng thu tiền ngay, không ghi tên khách' : x.customer || x.supplier || x.name)}<small>${escapeHtml(phu)}</small></span></button></th>
            <td class="bc-tc-nay">${tien(x.amount)}<span class="bc-tc-mui" aria-hidden="true">${dang ? '▴' : '▾'}</span></td></tr>
        <tr class="bc-tc-ct" id="${id}" ${dang ? '' : 'hidden'}><td colspan="2"><ul class="bc-tc-lan">${x.times.map((r) => lanHtml(r, vao)).join('')}
            ${x.more ? `<li>Còn ${fmtNum(x.more)} lần ${mot ? 'nữa trong ngày' : 'cũ hơn'}. ${het}</li>` : ''}</ul></td></tr>`;
    }).join('')}</tbody></table>
    ${d.more ? `<div class="bc-tc-ghi">Còn ${fmtNum(d.more.count)} dòng nhỏ hơn, cộng ${tien(d.more.amount)}. ${het}</div>` : ''}`;
}

export async function render({ container, query, isCurrent }) {
    const st = kyDau(query), mo = new Set(daChon('mo') || []), tk = query.tk ? `tk=${encodeURIComponent(query.tk)}&` : '';
    container.innerHTML = `<a class="bc-tc-ve" data-ve>‹ ${tk ? 'Sổ tài khoản' : 'Dòng tiền'}</a><div id="kt-ten"></div><div id="kt-ky"></div><div id="kt-than"></div>`;
    const ve = container.querySelector('[data-ve]'), than = document.getElementById('kt-than');
    const sua = () => { ve.href = `#/dong-tien${tk ? '/so' : ''}?${tk}ky=${st.ky}`; };
    sua();
    noiQuayRa(ve);
    noiBang(than, mo, () => nhoChon('mo', mo.size ? [...mo] : undefined));
    await manKy({
        goc: document.getElementById('kt-ky'), than, st, isCurrent,
        url: () => { sua(); return `#/dong-tien/khoan?${tk}k=${encodeURIComponent(query.k || '')}&chieu=${encodeURIComponent(query.chieu || '')}&ky=${st.ky}`; },
        goi: () => api.call('bc.api.dt.get_group', { k: query.k, chieu: query.chieu, ky: st.tuChon ? st.ky : undefined, tk: query.tk || undefined }),
        cho: skeleton(90) + skeleton(380),
        phu: (d) => K.phuKy(d.period),
        quen: () => {
            mo.clear();
            nhoChon('mo', undefined);
            const tong = document.querySelector('#kt-ten span');
            if (tong) tong.innerHTML = '&nbsp;';   // tổng của kỳ cũ không đứng dưới tên kỳ mới trong lúc tải
        },
        ve: (d) => {
            if (d.account) ve.textContent = `‹ ${d.account.name}`;
            document.getElementById('kt-ten').innerHTML = `<div class="bc-tc-tieu-de"><h2>${escapeHtml(d.group.label)}</h2>
                <span>${d.group.dir === 'in' ? 'Tiền vào' : 'Tiền ra'} ${tien(d.total)}${d.account ? `, ${escapeHtml(d.account.name)}` : ''}</span></div>`;
            than.innerHTML = `<div class="bc-card" id="kt-bang">${dsHtml(d, mo)}</div>${d.rows.some((x) => !x.staff) ? HOI_THEM : ''}`;
        },
    }).tai();
}

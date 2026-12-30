// Modal: bottom-sheet trên mobile, hộp giữa trên desktop. Đóng bằng nút ×,
// click nền, phím ESC, hoặc vuốt xuống (kéo từ tay nắm/tiêu đề, hoặc khi nội dung
// đang ở đỉnh cuộn). Mở thì tiêu điểm bàn phím vào hộp, đóng thì về nút đã bấm.

import { escapeHtml } from '../lib/format.js';

let closeHandler = null;

// Nút bấm gần nhất. Không hỏi document.activeElement được: Safari bấm nút thì không đưa tiêu điểm vào nút, nút bị khoá trong lúc chờ máy chủ thì mất tiêu
// điểm, còn trong bảng thì bấm chỗ nào của dòng cũng mở được hộp (lấy nút của dòng đó).
let vuaBam = null;
document.addEventListener('click', (e) => {
    const nut = e.target.closest?.('a, button, input, select, textarea') || e.target.closest?.('tr')?.querySelector('button');
    if (nut) vuaBam = nut;
}, true);

let nutMo = null, thuMo = 0;   // nút đã mở hộp, và nó đứng thứ mấy trong các nút giống hệt nó trên trang
const giongNutMo = () => [...document.querySelectorAll(nutMo.tagName)].filter((x) => x.isEqualNode(nutMo));

/** Đóng hộp: tiêu điểm về nút đã mở nó. Màn vẽ lại lúc hộp đang mở (Chia sẻ lãnh đạo tải lại danh sách, Hoạt động nhân viên tự làm mới) thì nút đó không
 *  còn trên trang: về nút mới giống hệt nó. */
function veNutMo() {
    if (nutMo && !nutMo.isConnected) {
        nutMo.disabled = false;   // khoá trong lúc chờ máy chủ, nút mới thì không khoá
        const giong = giongNutMo();
        nutMo = giong[thuMo] || giong[0];
    }
    nutMo?.focus({ preventScroll: true });
    nutMo = null;
}

function root() { return document.getElementById('bc-modal-mount'); }

/** Esc đóng hộp; phím Tab đi vòng trong hộp, không ra trang ở dưới. */
function onKey(e) {
    if (e.key === 'Escape') closeModal();
    if (e.key !== 'Tab' || !root().classList.contains('bc-show')) return;
    const cac = [...root().querySelectorAll('a[href], button, input, select, textarea')].filter((x) => !x.disabled && x.tabIndex >= 0 && x.getClientRects().length);
    const dau = cac[0], cuoi = cac[cac.length - 1], o = document.activeElement, trong = cac.includes(o);
    const sang = e.shiftKey ? (o === dau || !trong) && cuoi : (o === cuoi || !root().contains(o)) && dau;
    if (sang) { e.preventDefault(); sang.focus(); }
}

export function showModal({ title, body, onClose = null }) {
    const el = root();
    if (!el) return null;
    closeHandler = onClose;
    if (!el.classList.contains('bc-show')) {   // bấm Thử lại trong hộp thì hộp mở đè lên chính nó: vẫn về nút lúc đầu
        nutMo = vuaBam;
        thuMo = nutMo ? giongNutMo().indexOf(nutMo) : 0;
    }
    el.innerHTML = `<div class="bc-modal-content" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}" tabindex="-1">
        <div class="bc-modal-grip"></div>
        <div class="bc-modal-header">
            <h3 class="bc-modal-title">${escapeHtml(title)}</h3>
            <button type="button" class="bc-modal-close" aria-label="Đóng"><i class="fas fa-times"></i></button>
        </div>
        <div class="bc-modal-body">${body}</div>
    </div>`;
    el.classList.add('bc-show');
    document.body.style.overflow = 'hidden';
    el.querySelector('.bc-modal-close').onclick = closeModal;
    el.onclick = (e) => { if (e.target === el) closeModal(); };
    document.addEventListener('keydown', onKey);
    bindSwipe(el.querySelector('.bc-modal-content'));
    el.querySelector('.bc-modal-content').focus({ preventScroll: true });
    return el.querySelector('.bc-modal-body');
}

function bindSwipe(sheet) {
    let startY = null, dy = 0;
    sheet.addEventListener('touchstart', (e) => {
        const fromHandle = e.target.closest('.bc-modal-grip, .bc-modal-header');
        if (!fromHandle && sheet.scrollTop > 0) { startY = null; return; }
        startY = e.touches[0].clientY;
        dy = 0;
        sheet.style.transition = 'none';
    }, { passive: true });
    sheet.addEventListener('touchmove', (e) => {
        if (startY === null) return;
        dy = Math.max(0, e.touches[0].clientY - startY);
        if (dy > 0) sheet.style.transform = `translateY(${dy}px)`;
    }, { passive: true });
    sheet.addEventListener('touchend', () => {
        if (startY === null) return;
        sheet.style.transition = '';
        if (dy > 90) closeModal();
        else sheet.style.transform = '';
        startY = null;
    });
}

export function closeModal() {
    const el = root();
    if (!el || !el.classList.contains('bc-show')) return;
    el.classList.remove('bc-show');
    el.innerHTML = '';
    document.body.style.overflow = '';
    document.removeEventListener('keydown', onKey);
    veNutMo();
    if (closeHandler) { try { closeHandler(); } catch (e) { console.error(e); } closeHandler = null; }
}

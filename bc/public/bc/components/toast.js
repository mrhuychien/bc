import { escapeHtml } from '../lib/format.js';
import { baoTaiTrang, nutLoi } from '../lib/loi.js';

const ICONS = { success: '✓', error: '✕', warning: '⚠', info: 'ℹ' };

export function showToast(message, type = 'info', durationMs = 3500) {
    const root = document.getElementById('bc-toast-mount');
    if (!root) return;
    const el = document.createElement('div');
    el.className = `bc-toast bc-${type}`;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.innerHTML = `<span>${ICONS[type] || ICONS.info}</span>&nbsp; ${escapeHtml(message)}`;
    // Lệnh vừa bấm không chạy vì hết phiên, vì máy chủ từ chối: màn đang xem vẫn đứng đó, nút phải nằm ngay ở câu báo.
    if (baoTaiTrang(message)) {
        el.insertAdjacentHTML('beforeend', `<div>${nutLoi('tai-trang')}</div>`);
        durationMs = 15000;
        [...root.children].forEach((e) => { if (e.dataset.cau === message) e.remove(); });   // hết phiên thì bấm gì cũng hỏng: chỉ để một câu
        el.dataset.cau = message;
    }
    root.appendChild(el);
    setTimeout(() => {
        el.style.animation = 'bcToastOut .25s ease forwards';
        setTimeout(() => el.remove(), 250);
    }, durationMs);
}

export const toast = {
    success: (m) => showToast(m, 'success'),
    error: (m) => showToast(m, 'error', 5000),
    warning: (m) => showToast(m, 'warning'),
    info: (m) => showToast(m, 'info'),
};

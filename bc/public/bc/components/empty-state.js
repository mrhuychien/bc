import { escapeHtml } from '../lib/format.js';
import { doiLoi, nutLoi } from '../lib/loi.js';

/** loi: khối báo lỗi; Quay lại đúng lúc hỏng thì lib/cho-cuon.js đưa nó vào giữa màn hình. */
export function emptyState({ icon = '📭', title = 'Không có dữ liệu', message = '', action = '', loi = false } = {}) {
    return `<div class="bc-empty"${loi ? ' data-loi role="alert"' : ''}>
        <div class="bc-empty-icon">${icon}</div>
        <div class="bc-empty-title">${escapeHtml(title)}</div>
        ${message ? `<div class="bc-text-sm">${escapeHtml(message)}</div>` : ''}
        ${action || ''}
    </div>`;
}

/** Empty-state cho lỗi API: câu và nút theo lib/loi.js. Thiếu ngày Tết → System Manager có link mở BC Settings. */
export function errorState(err, title = 'Không tải được dữ liệu') {
    const { cau, viec } = doiLoi(err);
    const missingTet = /ngày Tết/i.test(cau);
    const action = missingTet && window.BC_CONTEXT?.isSysManager
        ? '<a class="bc-btn bc-btn-primary bc-mt-2" href="/app/bc-settings" target="_blank" rel="noopener"><i class="fas fa-gear"></i> Mở BC Settings</a>'
        : nutLoi(viec);
    return emptyState({ icon: missingTet ? '🧧' : '⚠️', title: missingTet ? 'Thiếu cấu hình ngày Tết' : title, message: cau, action, loi: true });
}

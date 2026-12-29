// Danh mục màn báo cáo — MỘT nguồn cho menu (shell.js) và màn quản trị Ẩn / hiện mảng (views/an-mang.js).
// Mã mảng = route bỏ dấu "/" — PHẢI khớp bc.api._common.SECTIONS (máy chủ chặn method theo mã này).
// Nhóm có items rỗng = "Sắp có".

export const NAV_GROUPS = [
    { title: 'Điều hành', items: [
        { route: '/thoi-gian-thuc', label: 'Thời gian thực', icon: 'fa-tower-broadcast' },
        { route: '/hoat-dong', label: 'Hoạt động nhân viên', icon: 'fa-user-clock' },
        { route: '/tro-ly', label: 'Trợ lý AI', icon: 'fa-wand-magic-sparkles' },
    ] },
    { title: 'Kinh doanh', items: [
        { route: '/tong-quan', label: 'Tổng quan', icon: 'fa-chart-pie' },
        { route: '/ngay', label: 'Theo ngày', icon: 'fa-calendar-day' },
        { route: '/thang', label: 'Theo tháng', icon: 'fa-chart-column' },
        { route: '/tet', label: 'Hàng Tết', icon: 'fa-gift' },
        { route: '/tinh-thanh', label: 'Tỉnh thành', icon: 'fa-map-location-dot' },
        { route: '/san-pham', label: 'Sản phẩm', icon: 'fa-box' },
        { route: '/lich-su', label: 'Lịch sử bán hàng', icon: 'fa-clock-rotate-left' },
    ] },
    { title: 'Sản xuất', items: [
        { route: '/san-xuat', label: 'Báo cáo sản xuất', icon: 'fa-clipboard-list' },
        { route: '/sx-tet', label: 'SX Hàng Tết', icon: 'fa-industry' },
    ] },
    { title: 'Kho', items: [
        { route: '/ton-kho', label: 'Tồn kho', icon: 'fa-boxes-stacked' },
        { route: '/han-dung', label: 'Hạn dùng & tồn âm', icon: 'fa-hourglass-half' },
        { route: '/kiem-ke', label: 'Kiểm kê & điều chỉnh', icon: 'fa-clipboard-check' },
        { route: '/nhap-tp', label: 'Nhập TP & giá vốn', icon: 'fa-dolly' },
    ] },
    { title: 'Vận chuyển', items: [
        { route: '/van-chuyen', label: 'Giao hàng & xe', icon: 'fa-truck-fast' },
    ] },
    { title: 'Công nợ', items: [
        { route: '/cong-no', label: 'Phải thu', icon: 'fa-hand-holding-dollar' },
        { route: '/phai-tra', label: 'Phải trả & quỹ', icon: 'fa-building-columns' },
    ] },
    { title: 'Tài chính', items: [
        { route: '/dong-tien', label: 'Dòng tiền', icon: 'fa-money-bill-transfer' },
        { route: '/bao-cao-tai-chinh', label: 'Báo cáo tài chính', icon: 'fa-scale-balanced' },
    ] },
    { title: 'Nhân sự', items: [
        { route: '/nhan-su', label: 'Nhân sự & lương', icon: 'fa-users' },
    ] },
    { title: 'ATTP', items: [
        { route: '/attp', label: 'An toàn thực phẩm', icon: 'fa-shield-halved' },
    ] },
];

export function sectionOf(route) { return String(route || '').replace(/^\//, ''); }

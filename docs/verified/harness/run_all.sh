#!/usr/bin/env bash
# Chạy toàn bộ kiểm thử bc trên MariaDB (không cần bench). Cần: mariadb-server đang chạy, pip pymysql,
# DocType JSON v16 (./fetch_schema.sh). Giao diện: node + playwright (thiếu thì bỏ qua).
set -uo pipefail
cd "$(dirname "$0")"
S="${ERPNEXT_SRC_ROOT:-.src}"  # paths.py cũng đọc biến này — có sẵn bản ở chỗ khác thì không tải lại
[ -d "$S/erpnext" ] && [ -d "$S/frappe/frappe/email/doctype" ] || ./fetch_schema.sh
python3 -B extract_cf.py >/dev/null
fail=0
for t in test_sx.py test_channel.py test_cn.py test_attp.py test_tet_source.py test_vc.py test_ns.py test_sections.py \
		test_kho_ton.py test_kho_han.py test_kho_kk.py test_kho_nhap.py test_kho_nen.py test_sx_hop.py test_patches.py \
		test_seed_tet.py; do
	echo "═══ $t"; python3 -B "$t" | tail -1 || fail=1
	python3 -B "$t" >/dev/null 2>&1 || fail=1
done
# Kinh doanh › Theo ngày: số tính tay + so vi sai với pkd.api.daily.get_daily_sales THẬT (180 kịch bản ngẫu nhiên có hạt giống)
echo "═══ test_kd_ngay.py"; out=$(BC_TEST_DB=bc_test_kd_ngay python3 -B test_kd_ngay.py 2>&1); rc=$?
echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
# Chi tiết công nợ từng khách, từng nhà cung cấp: bc.api.cn (detail=1) và bc.api.cn_ct trên MariaDB thật, DB riêng
echo "═══ test_cn_ct.py"; out=$(BC_TEST_DB=bc_test_cn_ct python3 -B test_cn_ct.py 2>&1); rc=$?
echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
# Dòng tiền, Báo cáo tài chính: bc.api.dt, bc.api.tc trên sổ cái ghi thẳng vào MariaDB, số tính tay + so với bản tính chậm trên sổ ngẫu nhiên
for t in dt tc; do
	echo "═══ test_$t.py"; out=$(BC_TEST_DB=bc_test_$t python3 -B "test_$t.py" 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
done
# Lịch sử bán hàng: bộ giả tự soát (tệp tải lên, giao dịch thật), bộ đọc file cũ, quyền ba DocType, nạp số cũ, lõi đọc số, API,
# che tên khách cũ với Trợ lý AI, số cũ làm kỳ so sánh trong báo cáo khác — mỗi bộ một DB riêng (kèm …_tx, …_big), file thử tự
# sinh, không ra mạng
for t in harness_ls ls_doc ls_tinh ls_nap ls ls_bc ls_app ls_ai ls_kd; do
	echo "═══ test_$t.py"; out=$(BC_TEST_DB=bc_test_$t python3 -B "test_$t.py" 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
done
# iPhone cũ: CSS, JS của app không dùng thứ iOS 13.4 – 15 chưa hiểu; tệp giao diện theo đường dẫn mang phiên bản (bc/asset_renderer.py)
echo "═══ test_may_cu.py"; out=$(BC_TEST_DB=bc_test_may_cu python3 -B test_may_cu.py 2>&1); rc=$?
echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
# Hoạt động nhân viên: bc.api.hoat_dong.get_live / get_day trên MariaDB thật, DB riêng
echo "═══ test_hoat_dong.py"; out=$(BC_TEST_DB=bc_test_hd python3 -B test_hoat_dong.py 2>&1); rc=$?
echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
# Trợ lý AI: mỗi bộ thử một DB riêng; LLM giả, không bộ nào ra mạng
for t in render redact llm store rules_kd rules_kho rules_cn rules_vc rules_ns he_thong api pipeline tinh \
		p2_nen openai review ks kpi brief p2_e2e chat sql qa p3_e2e; do
	echo "═══ test_ai_$t.py"; out=$(BC_TEST_DB=bc_test_ai_$t python3 -B "test_ai_$t.py" 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
done
echo "═══ lunar_check.mjs"; node lunar_check.mjs | tail -1 || fail=1
# Nhớ lựa chọn khi Quay lại (nhóm bang, chon của ui_khung.mjs): bộ dữ liệu mẫu nào cũng chỉ có số ở vài màn, nên mỗi bộ xét mấy màn đó
nho() {  # <cổng người xem> <cổng quản trị> <các màn, cách nhau dấu phẩy>
	echo "═══ ui_khung.mjs nhớ lựa chọn $3"
	out=$(KHUNG_NHOM=bang,chon KHUNG_MAN="$3" node ui_khung.mjs "http://127.0.0.1:$1" "http://127.0.0.1:$2" 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
}
if node -e "require('playwright')" 2>/dev/null; then
	pkill -f '^python3 -B server.py 812' || true; sleep 0.5  # server cũ còn giữ cổng = code + cache cũ
	python3 -B seed_ui2.py >/dev/null && (env -u BC_OLD_PUBLIC python3 -B server.py 8124 > /tmp/bc-ui-server.log 2>&1 &) && sleep 1
	echo "═══ ui_check.mjs"; node ui_check.mjs http://127.0.0.1:8124 | tail -1 || fail=1
	(env -u BC_OLD_PUBLIC BC_UI_USER=Administrator python3 -B server.py 8126 > /tmp/bc-ui-server-admin.log 2>&1 &) && sleep 1
	# Phần khung chung của mọi màn: chỗ cuộn khi chuyển màn, câu báo lỗi và nút đi kèm
	echo "═══ ui_khung.mjs"; out=$(node ui_khung.mjs http://127.0.0.1:8124 http://127.0.0.1:8126 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	echo "═══ sections_check.mjs"; node sections_check.mjs http://127.0.0.1:8124 http://127.0.0.1:8126 | tail -1 || fail=1
	pkill -f '^python3 -B server.py 8124' || true
	pkill -f '^python3 -B server.py 8126' || true
	# Nhóm Kho: số liệu trên seed sổ kho riêng (DB khác) — 4 màn so với API
	pkill -f '^python3 -B server.py 8127' || true; sleep 0.5
	BC_TEST_DB=bc_test_kho_ui python3 -B seed_ui_kho.py >/dev/null \
		&& (env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_kho_ui python3 -B server.py 8127 > /tmp/bc-ui-server-kho.log 2>&1 &) && sleep 1
	for u in ui_kho_ton.mjs ui_kho_han.mjs ui_kho_kk.mjs ui_kho_nhap.mjs; do
		echo "═══ $u"; out=$(node "$u" http://127.0.0.1:8127 2>&1); rc=$?
		echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	done
	nho 8127 8127 /ton-kho,/han-dung,/kiem-ke,/nhap-tp
	# Thời gian thực trên seed có sổ kho: số mã có tồn từng kho (danh sách kho rỗng thì trượt)
	echo "═══ ui_check.mjs /thoi-gian-thuc (seed Kho)"; out=$(BC_UI_KHO=1 node ui_check.mjs http://127.0.0.1:8127 /thoi-gian-thuc 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	# Nhập TP — lượt phụ "moc": mốc tính nợ vào hộp của sx (D230) trên seed gộp đang có, rồi xoá hai ô
	BC_TEST_DB=bc_test_kho_ui python3 -B test_kho_nhap.py seed-moc >/dev/null || fail=1
	echo "═══ ui_kho_nhap.mjs moc"; out=$(node ui_kho_nhap.mjs http://127.0.0.1:8127 moc 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	BC_TEST_DB=bc_test_kho_ui python3 -B test_kho_nhap.py seed-moc-off >/dev/null || fail=1
	# Hạn dùng — lượt phụ (seed lại cùng DB, sau mọi kiểm trên seed gộp): bật cache, sổ chỉ còn lô thu hồi + phần âm, sổ rỗng
	for pass in cache thu-hoi empty; do
		BC_TEST_DB=bc_test_kho_ui python3 -B test_kho_han.py seed-$pass >/dev/null || fail=1
		echo "═══ ui_kho_han.mjs $pass"; out=$(node ui_kho_han.mjs http://127.0.0.1:8127 $pass 2>&1); rc=$?
		echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	done
	pkill -f '^python3 -B server.py 8127' || true
	# Báo cáo sản xuất: #/san-xuat hai vai trên seed Ghi hộp riêng (DB bc_test_sxh_ui, cổng 8160 / 8161) — số trên màn =
	# API thật; lượt phụ "nosx": site không cài sx (available False)
	pkill -f 'server.py 816[01]' || true; sleep 0.5
	BC_TEST_DB=bc_test_sxh_ui python3 -B seed_ui_san_xuat.py >/dev/null || fail=1
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_sxh_ui python3 -B server.py 8160 > /tmp/bc-ui-sx-v.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_sxh_ui BC_UI_USER=Administrator python3 -B server.py 8161 > /tmp/bc-ui-sx-a.log 2>&1 &)
	sleep 1.5
	echo "═══ ui_san_xuat.mjs"; out=$(node ui_san_xuat.mjs http://127.0.0.1:8160 http://127.0.0.1:8161 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	nho 8160 8161 /san-xuat
	BC_TEST_DB=bc_test_sxh_ui python3 -B seed_ui_san_xuat.py nosx >/dev/null || fail=1
	echo "═══ ui_san_xuat.mjs nosx"; out=$(node ui_san_xuat.mjs http://127.0.0.1:8160 http://127.0.0.1:8161 nosx 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	# lượt phụ "moc": mốc tính nợ vào hộp của sx (D230) — ô "Đã ghi hộp, chưa nhập kho" ghi "tính từ mốc"
	BC_TEST_DB=bc_test_sxh_ui python3 -B seed_ui_san_xuat.py moc >/dev/null || fail=1
	echo "═══ ui_san_xuat.mjs moc"; out=$(node ui_san_xuat.mjs http://127.0.0.1:8160 http://127.0.0.1:8161 moc 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	pkill -f 'server.py 816[01]' || true
	# Kinh doanh › Theo ngày: #/ngay hai vai trên seed hoá đơn riêng (DB bc_test_kd_ngay_ui, cổng 8164 / 8165) — mọi số trên
	# màn = bc.api.kd.get_daily_report / get_orders thật; URL, lọc kênh, bấm ngày, lỗi, phản hồi chậm, ẩn mảng
	pkill -f 'server.py 816[45]' || true; sleep 0.5
	BC_TEST_DB=bc_test_kd_ngay_ui python3 -B seed_ui_ngay.py >/dev/null || fail=1
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_kd_ngay_ui python3 -B server.py 8164 > /tmp/bc-ui-ngay-v.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_kd_ngay_ui BC_UI_USER=Administrator python3 -B server.py 8165 > /tmp/bc-ui-ngay-a.log 2>&1 &)
	sleep 1.5
	echo "═══ ui_ngay.mjs"; out=$(node ui_ngay.mjs http://127.0.0.1:8164 http://127.0.0.1:8165 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	nho 8164 8165 /ngay
	pkill -f 'server.py 816[45]' || true
	# Chi tiết công nợ: danh sách từng khách (#/cong-no), từng nhà cung cấp (#/phai-tra) và trang của mỗi người, hai vai trên seed riêng
	# (DB bc_test_cn_uit, cổng 8190 người xem / 8191 quản trị); lượt phụ "khong_mt": site không có bảng kê chuỗi, siêu thị tính tuổi nợ như khách khác
	pkill -f 'server.py 819[01]' || true; sleep 0.5
	BC_TEST_DB=bc_test_cn_uit python3 -B seed_ui_cn.py >/dev/null || fail=1
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_cn_uit python3 -B server.py 8190 > /tmp/bc-ui-cn-v.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_cn_uit BC_UI_USER=Administrator python3 -B server.py 8191 > /tmp/bc-ui-cn-a.log 2>&1 &)
	sleep 1.5
	echo "═══ ui_cn.mjs"; out=$(node ui_cn.mjs http://127.0.0.1:8190 http://127.0.0.1:8191 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	BC_TEST_DB=bc_test_cn_uit python3 -B seed_ui_cn.py khong_mt >/dev/null || fail=1
	echo "═══ ui_cn.mjs khong_mt"; out=$(node ui_cn.mjs http://127.0.0.1:8190 http://127.0.0.1:8191 khong_mt 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	pkill -f 'server.py 819[01]' || true
	# Dòng tiền (#/dong-tien), Báo cáo tài chính (#/bao-cao-tai-chinh) và sổ từng tài khoản, hai vai trên sổ cái giả riêng (DB bc_test_tc_ui, cổng 8194 người xem /
	# 8195 quản trị); ba lượt phụ: sổ lệch, sổ trống, sổ mới có một tháng
	pkill -f 'server.py 819[45]' || true; sleep 0.5
	BC_TEST_DB=bc_test_tc_ui python3 -B seed_ui_tc.py >/dev/null || fail=1
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_tc_ui python3 -B server.py 8194 > /tmp/bc-ui-tc-v.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_tc_ui BC_UI_USER=Administrator python3 -B server.py 8195 > /tmp/bc-ui-tc-a.log 2>&1 &)
	sleep 1.5
	echo "═══ ui_tc.mjs"; out=$(node ui_tc.mjs http://127.0.0.1:8194 http://127.0.0.1:8195 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	nho 8194 8195 /dong-tien,/bao-cao-tai-chinh
	for so in lech trong moi; do
		BC_TEST_DB=bc_test_tc_ui python3 -B seed_ui_tc.py $so >/dev/null || fail=1
		echo "═══ ui_tc.mjs $so"; out=$(node ui_tc.mjs http://127.0.0.1:8194 http://127.0.0.1:8195 $so 2>&1); rc=$?
		echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	done
	pkill -f 'server.py 819[45]' || true
	# Hoạt động nhân viên: #/hoat-dong + khối trên #/thoi-gian-thuc, hai vai × 1366 / 390 px trên seed riêng (DB bc_test_hd_ui,
	# cổng 8187 người xem / 8186 quản trị) — mọi số = get_day / get_live thật; đổi ngày, tự làm mới (đồng hồ giả), lỗi, 3D, ẩn mảng
	pkill -f 'server.py 818[67]' || true; sleep 0.5
	BC_TEST_DB=bc_test_hd_ui python3 -B seed_ui_hd.py >/dev/null || fail=1
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_hd_ui python3 -B server.py 8187 > /tmp/bc-ui-hd-v.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_hd_ui BC_UI_USER=Administrator python3 -B server.py 8186 > /tmp/bc-ui-hd-a.log 2>&1 &)
	sleep 1.5
	echo "═══ ui_hd.mjs"; out=$(node ui_hd.mjs http://127.0.0.1:8187 http://127.0.0.1:8186 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	nho 8187 8186 /hoat-dong
	pkill -f 'server.py 818[67]' || true
	# Lịch sử bán hàng: #/lich-su (cổng 8170 / 8171), trang quản trị "Nạp số hệ thống cũ" #/nap-lich-su (8172 / 8173), rồi số cũ
	# trong năm báo cáo khác (8174 – 8177). Ba bộ tự seed, tự mở và tự dừng máy chủ của mình ("hôm nay" là của tiến trình máy chủ)
	# — ở đây chỉ gọi
	for u in ls ls_nap ls_kd; do
		echo "═══ ui_$u.mjs"; out=$(BC_TEST_DB=bc_test_${u}_ui node "ui_$u.mjs" 2>&1); rc=$?
		echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	done
	# Vẫn hai bộ dữ liệu đó: chỉ khi đã nạp số cũ thì Tết, Lịch sử, bảng so với năm trước và bảng khớp tên mới có dòng
	pkill -f 'seed_ui_ls_(kd|nap).py serve 817[2-5]' || true; sleep 0.5
	so_cu=$(mktemp -d)
	BC_TEST_DB=bc_test_ls_kd_ui python3 -B seed_ui_ls_kd.py seed "$so_cu/kd.json" >/dev/null || fail=1
	BC_TEST_DB=bc_test_ls_nap_ui python3 -B seed_ui_ls_nap.py seed-loaded "$so_cu" >/dev/null || fail=1
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_ls_kd_ui python3 -B seed_ui_ls_kd.py serve 8174 2026-12-15 > /tmp/bc-ui-ls-kd-v.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_ls_kd_ui BC_UI_USER=Administrator python3 -B seed_ui_ls_kd.py serve 8175 2026-12-15 > /tmp/bc-ui-ls-kd-a.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_ls_nap_ui BC_UI_USER=Administrator python3 -B seed_ui_ls_nap.py serve 8173 > /tmp/bc-ui-ls-nap-a.log 2>&1 &)
	sleep 1.5
	nho 8174 8175 /tet,/lich-su,/tong-quan,/tinh-thanh
	nho 8173 8173 /nap-lich-su
	pkill -f 'seed_ui_ls_(kd|nap).py serve 817[2-5]' || true
	rm -rf "$so_cu"
	# Trợ lý AI: #/tro-ly + #/ai (LLM giả, hàng đợi giả, chặn mạng) — 2 lượt seed riêng (fresh / stale)
	for pass in fresh stale; do
		pkill -f 'seed_ui_ai.py serve 812[89]' || true; sleep 0.5
		BC_TEST_DB=bc_test_ai_ui python3 -B seed_ui_ai.py $pass >/dev/null || fail=1
		(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_ai_ui python3 -B seed_ui_ai.py serve 8128 > /tmp/bc-ui-ai-v.log 2>&1 &)
		(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_ai_ui BC_UI_USER=Administrator python3 -B seed_ui_ai.py serve 8129 > /tmp/bc-ui-ai-a.log 2>&1 &)
		sleep 1.5
		echo "═══ ui_ai.mjs $pass"; out=$(node ui_ai.mjs http://127.0.0.1:8128 http://127.0.0.1:8129 $pass 2>&1); rc=$?
		echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
		[ $pass = stale ] || nho 8128 8129 /tro-ly,/ai
	done
	pkill -f 'seed_ui_ai.py serve 812[89]' || true
	# Hỏi đáp (P3): #/hoi-dap hai vai — API thật (guard), máy hỏi đáp theo kịch bản (seed_ui_qa.py); seed lại mỗi lượt
	pkill -f 'seed_ui_qa.py serve 815[01]' || true; sleep 0.5
	rm -f /tmp/bc-ui-qa-mode.json
	BC_TEST_DB=bc_test_ai_qa_ui python3 -B seed_ui_qa.py seed >/dev/null || fail=1
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_ai_qa_ui BC_UI_QA_MODE=/tmp/bc-ui-qa-mode.json python3 -B seed_ui_qa.py serve 8150 > /tmp/bc-ui-qa-v.log 2>&1 &)
	(env -u BC_OLD_PUBLIC BC_TEST_DB=bc_test_ai_qa_ui BC_UI_QA_MODE=/tmp/bc-ui-qa-mode.json BC_UI_USER=Administrator python3 -B seed_ui_qa.py serve 8151 > /tmp/bc-ui-qa-a.log 2>&1 &)
	sleep 1.5
	echo "═══ ui_qa.mjs"; out=$(node ui_qa.mjs http://127.0.0.1:8150 http://127.0.0.1:8151 /tmp/bc-ui-qa-mode.json 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	pkill -f 'seed_ui_qa.py serve 815[01]' || true
	# Cổng trên iPhone cũ, kể cả cập nhật bản mới khi trình duyệt không có import map: bộ này tự seed, tự mở máy chủ trên bản chép của app
	echo "═══ ui_may_cu.mjs"; out=$(BC_TEST_DB=bc_test_may_cu_ui node ui_may_cu.mjs 2>&1); rc=$?
	echo "$out" | tail -1; [ $rc -eq 0 ] || fail=1
	if [ -n "${BC_OLD_PUBLIC:-}" ]; then  # public/bc của bản đang chạy trên site trước deploy
		# Hai kiểu tab mở từ trước: chỉ lib/, components/ là bản cũ; và cả trang, shell cũng là bản cũ (khi thư mục đó nằm trong cả cây mã bản cũ)
		cu="$(cd "$BC_OLD_PUBLIC/../../.." && pwd)"
		for kieu in "BC_OLD_PUBLIC=$BC_OLD_PUBLIC" "BC_OLD_APP=$cu"; do
			[ "${kieu%%=*}" = BC_OLD_PUBLIC ] || [ -f "$cu/bc/www/bc.html" ] || { echo "BỎ QUA old_tab_check.mjs BC_OLD_APP: không có $cu/bc/www/bc.html"; continue; }
			(env -u BC_OLD_PUBLIC "$kieu" python3 -B server.py 8125 > /tmp/bc-ui-server-old.log 2>&1 &)
			(env -u BC_OLD_PUBLIC "$kieu" BC_UI_USER=Administrator python3 -B server.py 8130 > /tmp/bc-ui-server-old-admin.log 2>&1 &) && sleep 1
			echo "═══ old_tab_check.mjs ${kieu%%=*}"; node old_tab_check.mjs http://127.0.0.1:8125 http://127.0.0.1:8130 | tail -1 || fail=1
			pkill -f '^python3 -B server.py 81(25|30)' || true; sleep 0.5
		done
	fi
else
	echo "BỎ QUA giao diện: không có playwright"
fi
exit $fail

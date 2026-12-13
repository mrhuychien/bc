# Quy ước làm việc với repo bc

## Đẩy lên `main`

- Làm xong một việc (code + bộ kiểm liên quan đã đạt) thì **tự đẩy lên `main`**, không cần hỏi lại người dùng.
- Thứ tự: commit và đẩy nhánh làm việc trước, rồi đẩy cùng commit đó lên `main` (`git push origin HEAD:main`).
- Chỉ đẩy kiểu tiến thẳng (fast-forward). Không force-push, không rebase / amend lịch sử đã đẩy. Nếu `main` có commit
  mới mà nhánh làm việc chưa có thì `git fetch origin main && git merge --no-edit FETCH_HEAD`, kiểm lại rồi mới đẩy.
- Bộ kiểm còn trượt hoặc việc còn dở thì không đẩy `main`; báo lại người dùng tình trạng.

# Tài khoản, hồ sơ và lịch sử — hợp đồng bổ sung

Yêu cầu người dùng ngày 03/12/2026: thêm đăng nhập và lưu dữ liệu riêng cho
từng tài khoản. API shopping hiện có giữ tương thích cho khách. Bản đầu dùng
số dư tự khai báo, không kết nối ví/ngân hàng, không tự trừ tiền.

## Phiên đăng nhập

- `POST /auth/register {username, password}` → `201 SessionView`.
- `POST /auth/login {username, password}` → `200 SessionView`.
- `GET /auth/me` → `SessionView`; khách nhận `user=null, csrf_token=null`.
- `POST /auth/logout` → `SessionView` với hai trường null, thu hồi cookie.
- `User = {id, username, created_at}`.
- `SessionView = {user: User|null, csrf_token: string|null}`.
- Username 3–32 ký tự ASCII chữ thường/số/`_`/`.`/`-`, chuẩn hóa chữ thường.
  Mật khẩu giữ nguyên nội dung, 15–128 ký tự và tối đa 512 byte UTF-8.
- Password hash: scrypt N=32768, r=8, p=3, salt riêng 16 byte, dklen=32.
  Hạn chế IP/username trước hashing và tối đa hai phép hash đồng thời.
- Cookie production: `__Host-saleai_session`, HttpOnly, Secure, SameSite=Lax,
  Path=/, không Domain; DB chỉ giữ hash token ngẫu nhiên 256 bit. TTL 7 ngày.
  Local HTTP cấu hình `AUTH_COOKIE_SECURE=0`, tên cookie `saleai_session`.
- Login/register cần JSON và Origin hợp lệ. Mọi mutation có session cần
  Origin chính xác và `X-CSRF-Token`. Token CSRF ổn định, suy ra bằng HMAC
  từ cookie token và domain-separation constant; chỉ giữ trong RAM frontend.
- CORS credential chỉ cho origin cụ thể; không wildcard/regex LAN cho auth.
  Local mặc định cho `http://localhost:3000`, `http://127.0.0.1:3000`, không
  trộn hostname frontend/API trong cùng phiên cookie SameSite.
- Auth/account và lỗi tương ứng trả `Cache-Control: no-store`.

## Dữ liệu riêng

- `GET /account/profile` → `AccountProfile`.
- `PUT /account/profile` nhận các trường editable của AccountProfile.
- `DELETE /account/profile` → `{deleted:true}`.
- `AccountProfile = {measurements, fit_pref, region, default_budget_vnd,
  updated_at}`; measurements cùng schema hiện có. Không nhận/trả anon_id.
  Hồ sơ chưa nhập trả các trường rỗng, không tự lấy dữ liệu guest.
- `GET /account/balance` → `{balance_vnd:null|int,currency:"VND",
  source:"self_reported",updated_at:null|string}`.
- `PUT /account/balance {balance_vnd:int}` → cùng response; integer strict,
  0 đến 1000000000000000 VND, không float/bool/âm. Chưa nhập là null.
- `DELETE /account` với `{password}` → `{deleted:true}`, xóa dữ liệu và
  mọi session của chính tài khoản sau khi xác thực lại.

## Lịch sử

- `GET /account/search-history?limit=20&cursor=...` →
  `{items:SearchHistoryItem[],next_cursor:null|string}`.
- `SearchHistoryItem = {id,created_at,intent}`; intent là ShoppingIntent.
- `DELETE /account/search-history` → `{deleted:true}`.
- `GET /account/purchases?limit=20&cursor=...` →
  `{items:PurchaseHistoryItem[],next_cursor:null|string}`.
- `PurchaseHistoryItem = {id,created_at,updated_at,offer_id,shop_id,source,
  selected_size:null|string,state:"prepared"|"self_reported_purchased",
  intent,paid_vnd:null|int}`.
- `PATCH /account/purchases/{id}` nhận
  `{state:"self_reported_purchased",paid_vnd?:null|int}` → PurchaseHistoryItem.
  paid_vnd là số người dùng tự khai báo với cùng giới hạn VND; không xác nhận
  thanh toán bên ngoài và không làm thay đổi số dư.
- `DELETE /account/purchases/{id}` → `{deleted:true}`.
- Cursor opaque, limit 1–50, mới nhất trước; tối đa 200 bản ghi mỗi loại/user.
  Mutation chỉ được thao tác trên dữ liệu owner của session, không nhận user_id.
- Shopping router tự ghi search thành công và lần chuẩn bị mua. Header tùy chọn
  `Idempotency-Key` UUID dùng tránh ghi trùng khi cùng request được gửi lại.
  Một key khác payload trả 409; không có key coi như thao tác mới.
- Không lưu raw text/transcript, số đo hồ sơ tạm, title/description/image/price
  snapshot hay danh sách Offer. Chỉ lưu intent đã validate và ID tham chiếu.
  Muốn xem lại phải tìm/recheck mới để lấy giá hiện tại.

## Nối shopping an toàn

AccountProfile là bảng riêng, guest /shop/profile không được truy cập nó.
Router xác định owner từ cookie; `body.anon_id` không chọn owner tài khoản.
`profile_mode=self` dùng hồ sơ account; `temp` dùng request và không ghi hồ sơ.
Cache snapshot có namespace `account:<id>` hoặc `guest:<anon_id>` do router
cung cấp, không nhận account namespace từ payload. Intent/search/recheck/order
đều áp dụng cùng principal. Trình duyệt gửi cookie và CSRF cho các POST khi
đã đăng nhập; khách tiếp tục gọi API không cần token.

Frontend chỉ localStorage anon_id. Logout/đổi tài khoản phải hủy hoặc bỏ response
cũ, xóa số đo/số dư/kết quả/lịch sử trong RAM và kết thúc phiên mic đang chạy.

Tham chiếu bảo mật: [OWASP Password Storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html),
[OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

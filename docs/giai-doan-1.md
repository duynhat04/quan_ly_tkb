# Giai đoạn 1 – Tài khoản, danh mục, nhập Excel, tra cứu TKB, link công khai

Cách cài và chạy: [van-hanh.md](van-hanh.md). Thay đổi CSDL: [van-hanh.md mục 9](van-hanh.md#9-cơ-sở-dữ-liệu--giai-đoạn-1).

## 1. Đã làm

| Hạng mục | Nội dung |
|---|---|
| Đăng nhập | Tên đăng nhập + mật khẩu (bcrypt). Không dùng số điện thoại để đăng nhập. Phiên lưu trong cookie httpOnly (SameSite=Strict), máy chủ chỉ giữ mã băm của phiên. Nhập sai 5 lần thì khóa tạm 15 phút. Lần đầu đăng nhập bắt buộc đổi mật khẩu tạm; đổi xong thì các máy khác bị đăng xuất. |
| Tài khoản | Quản trị tạo hàng loạt cho GV: tên đăng nhập theo mã GV (`gv21`) hoặc tên không dấu (`lannt`), sửa được, không trùng; mật khẩu tạm ngẫu nhiên, **chỉ hiện một lần**. Phát mật khẩu bằng file Excel hoặc in phiếu (Lưu thành PDF). Khóa/mở, mở khóa tạm, đặt lại mật khẩu, xuất danh sách Excel (không có mật khẩu). |
| Phân quyền | Quản trị, Hiệu trưởng, Phó HT (gắn cấp TH/THCS) gán tay. Giáo viên, Tổ trưởng, GVCN tự suy ra từ danh mục. Một người có nhiều vai trò. Mọi API kiểm tra quyền ở backend. |
| Danh mục theo năm học | Năm học, khung tiết (TH 35 phút, THCS 45 phút, giờ bắt đầu và kết thúc từng tiết), tổ, GV, môn, phòng, lớp, kế hoạch tiết/tuần, phân công. Có trang thêm/sửa/xóa. Trang **Định mức** cảnh báo GV thiếu hoặc vượt định mức tiết. |
| Nhập Excel | Tải file mẫu trống (có trang hướng dẫn, ô chọn sẵn). Xem trước, báo lỗi theo từng dòng (thiếu cột, trùng mã, GV không tồn tại…). Có lỗi thì **không ghi gì**. Mã đã có thì cập nhật, mã mới thì thêm; không tự xóa. |
| Nhập TKB đang dùng | Mỗi cấp một file (Lớp, Thứ, Buổi, Tiết, Môn, Mã GV, Phòng). Bắt trùng GV theo **giờ thực tế**, kể cả GV dạy hai cấp; bắt trùng phòng (sân thể dục được dùng chung). Ghi vào TKB gốc ở trạng thái **Đã ban hành**; TKB cũ cùng cấp chuyển sang "Hết hiệu lực". |
| Tra cứu TKB | Theo lớp, GV, phòng. Trên điện thoại xem theo ngày và vuốt để đổi ngày; trên máy tính xem lưới cả tuần. In ra A4 ngang. GV đăng nhập vào thẳng TKB của mình (GV dạy hai cấp thấy TKB gộp). |
| Link công khai lớp | Mỗi lớp một link có mã ngẫu nhiên, ví dụ `/lop/6a-x7k2q9m3ab`, kèm mã QR. In phiếu dán cửa lớp (A4 dọc). Chỉ có TKB đã ban hành, không có số điện thoại hay lý do vắng. **Đổi link** làm link cũ hết hiệu lực ngay. Thêm được vào màn hình chính (PWA). Mất mạng vẫn xem được bản đã tải gần nhất. |
| Nhật ký | Mọi thay đổi dữ liệu nghiệp vụ và đăng nhập đều ghi audit_log. Trang **Nhật ký** lọc theo thao tác, đối tượng, ngày, người; xem dữ liệu trước và sau. |

### Phân quyền

| Vai trò | Được làm |
|---|---|
| Quản trị | Tất cả: tài khoản, năm học, danh mục, nhập Excel, nhập TKB, link lớp (xem, đổi), nhật ký |
| Hiệu trưởng | Xem TKB, danh mục (cả số điện thoại GV), link lớp (chỉ xem), nhật ký |
| Phó HT (TH hoặc THCS) | Sửa danh mục, nhập Excel, nhập TKB của **cấp mình phụ trách**; xem số điện thoại; xem link lớp |
| Giáo viên, Tổ trưởng | Xem TKB đã ban hành (lớp, GV, phòng); xem TKB của mình |
| GVCN | Như GV, thêm link và mã QR của **lớp mình** để gửi phụ huynh |
| Học sinh/phụ huynh | Không đăng nhập; chỉ xem TKB lớp qua link/QR |

## 2. Màn hình

| Đường dẫn | Màn hình | Ai dùng |
|---|---|---|
| `/dang-nhap` | Đăng nhập (có đèn "Kết nối CSDL") | Mọi người |
| `/doi-mat-khau` | Đổi mật khẩu (bắt buộc lần đầu) | Người đăng nhập |
| `/tong-quan` | Trang chủ quản lý: lối tắt, TKB đang ban hành, cảnh báo định mức | Quản trị, HT, PHT |
| `/tkb/cua-toi` | TKB của tôi | GV |
| `/tkb` | Tra cứu theo lớp / GV / phòng | Người đăng nhập |
| `/danh-muc/...` | Khung tiết, Tổ, GV, Môn, Phòng, Lớp, Kế hoạch tiết, Phân công, Định mức, Năm học | Quản trị, HT, PHT |
| `/nhap-excel` | Nhập danh mục; nhập TKB đang dùng | Quản trị, PHT |
| `/quan-tri/tai-khoan` | Quản lý tài khoản | Quản trị |
| `/quan-tri/link-lop` | Link lớp, mã QR, in phiếu, Đổi link | Quản trị (HT, PHT chỉ xem) |
| `/quan-tri/nhat-ky` | Nhật ký thay đổi | Quản trị, HT |
| `/lop/<mã>` | TKB lớp cho học sinh/phụ huynh | Không cần đăng nhập |

Danh sách API đầy đủ: http://127.0.0.1:8000/docs khi đang chạy.

## 3. Kết quả nghiệm thu

Kiểm tra ngày 04/12/2026 trên máy phát triển:

- Test tự động backend: `uv run pytest` → **148 passed**.
- Kiểm tra mã: `ruff`, `pnpm lint`, `pnpm build` đều qua.
- Thao tác thật trên Chrome (Playwright), có giả lập điện thoại Pixel 7 và iPhone 13; mã QR được giải mã từ ảnh chụp màn hình.

| Tiêu chí | Kết quả | Cách đã kiểm tra |
|---|---|---|
| Tạo tài khoản hàng loạt cho toàn bộ GV mẫu và xuất file danh sách | Đạt | Tạo 40 tài khoản trên giao diện. Tải được file Excel mật khẩu tạm và file danh sách tài khoản (không có mật khẩu). In phiếu tài khoản ra PDF được 4 trang A4. Test: `test_accounts.py` |
| GV đăng nhập bằng tài khoản được cấp, bị bắt đổi mật khẩu lần đầu, sau đó thấy đúng TKB của mình trên điện thoại | Đạt | Dùng GV34 (dạy cả TH và THCS) trên điện thoại giả lập. Vào trang khác bị đưa về trang đổi mật khẩu, API trả 403. Đổi xong vào thẳng *TKB của tôi*. Vuốt qua 6 ngày, số tiết từng ngày khớp dữ liệu (15 tiết, hai cấp). Bản in ra A4 ngang. Test: `test_timetable.py` |
| GV không sửa được danh mục, kể cả gọi API trực tiếp | Đạt | Dùng phiên GV gọi thẳng POST/PUT/DELETE vào GV, khung tiết và GET danh sách tài khoản: tất cả trả 403. Trang danh mục báo không có quyền. Test: `test_permissions.py` quét **mọi** API ghi |
| Nhập được file Excel mẫu; cố ý làm sai 3 dòng thì hệ thống báo đúng 3 dòng đó | Đạt | File lỗi báo đúng 3 dòng (Giáo viên dòng 42 trùng GV05; Lớp dòng 9 thiếu Khối; Phân công dòng 2 GV999) và khóa nút Ghi. File mẫu nhập được 40 GV, 23 lớp, 309 phân công. Test: `test_imports.py` |
| Quét QR lớp 6A ra đúng TKB 6A, không cần đăng nhập | Đạt | Giải mã ảnh QR trên trang Link lớp, mở bằng điện thoại chưa đăng nhập: TKB lớp 6A, 29 tiết, không có số điện thoại. Test: `test_public.py` |
| Bấm "Đổi link" thì link cũ báo không còn hiệu lực | Đạt | Link cũ hiện "Link không còn hiệu lực"; QR mới mở được. GVCN 6A thấy đúng link mới. Test: `test_public.py` |
| Test phân quyền, đăng nhập, nhập Excel đều qua | Đạt | `test_permissions.py`, `test_auth.py`, `test_imports.py` nằm trong 148 test qua |

## 4. Hướng dẫn tự kiểm tra

Làm trên CSDL sạch để thấy đủ các bước. **Lệnh 1 xóa hết dữ liệu dev.**

```powershell
.\scripts\reset-db.ps1                 # gõ XOA để xác nhận
.\scripts\dev.ps1 -Lan                 # -Lan: để thử bằng điện thoại thật cùng Wi-Fi
cd backend
uv run python -m app.cli create-admin --username admin --full-name "Quản trị hệ thống"
cd ..
```

Mở trang web bằng địa chỉ LAN mà script in ra, ví dụ `http://192.168.1.10:5173`. Không mở bằng `localhost`, vì mã QR sẽ chứa địa chỉ trang đang mở.

**Chuẩn bị dữ liệu.** Đăng nhập `admin`.

1. Vào **Danh mục → Năm học → + Thêm năm học** và lưu với giá trị gợi ý.
2. Vào **Nhập Excel → Danh mục** và chọn `data\samples\danh-muc-mau.xlsx`.
3. Bấm **Xem trước**, rồi bấm **Ghi vào CSDL**.
4. Mở tab **TKB đang dùng**. Chọn cấp *Tiểu học*, nhập số hiệu `01/TKB-TH`, chọn `tkb-th-mau.xlsx`, bấm **Xem trước**, rồi **Ban hành TKB này**.
5. Làm lại bước 4 cho cấp *THCS*: số hiệu `01/TKB-THCS`, file `tkb-thcs-mau.xlsx`.

**Tiêu chí 1. Tạo tài khoản hàng loạt và xuất danh sách**

1. Vào **Tài khoản → Tạo tài khoản cho GV**, bấm **Lấy danh sách GV**. Danh sách có 40 GV, tên đăng nhập sửa được.
2. Bấm **Tạo 40 tài khoản**. Bảng mật khẩu tạm hiện ra.
3. Bấm **Tải Excel** (file để phát cho GV) và **In phiếu / Lưu PDF** (chọn máy in "Lưu thành PDF").
4. Bấm **Xuất danh sách Excel**. File này không có cột mật khẩu.

**Tiêu chí 2. GV đổi mật khẩu lần đầu và xem TKB trên điện thoại**

1. Trên điện thoại cùng Wi-Fi, mở địa chỉ LAN. Đăng nhập bằng tài khoản GV34 (dạy cả hai cấp) trong file vừa tải.
2. Kiểm tra màn hình "Bạn đang dùng mật khẩu tạm" hiện ra. Thử bấm sang trang khác: hệ thống vẫn giữ ở trang đổi mật khẩu.
3. Đổi mật khẩu. Kiểm tra màn hình chuyển thẳng tới *TKB của tôi*, đúng ngày hôm nay.
4. Vuốt trái/phải để đổi ngày. So với file `tkb-th-mau.xlsx` và `tkb-thcs-mau.xlsx`: lọc cột Mã GV = GV34, các tiết phải khớp.

**Tiêu chí 3. GV không sửa được danh mục**

1. Trên máy tính, đăng nhập GV vừa đổi mật khẩu. Kiểm tra menu không có *Danh mục*.
2. Gõ thẳng địa chỉ `/danh-muc/giao-vien`: trang báo không có quyền.
3. Gọi API trực tiếp. Bấm F12, mở tab Console, dán lệnh sau:
   ```js
   fetch('/api/school-years/1/teachers', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Requested-With': 'tkb'}, body: JSON.stringify({code: 'X', full_name: 'X', weekly_quota: 1})}).then(r => console.log(r.status))
   ```
   Kết quả phải là `403`.

**Tiêu chí 4. File sai 3 dòng**

1. Đăng nhập admin. Vào **Nhập Excel**, chọn `data\samples\danh-muc-loi-3-dong.xlsx`, bấm **Xem trước**.
2. Kiểm tra hệ thống báo đúng 3 dòng lỗi (trùng mã GV05, lớp thiếu Khối, GV999 không tồn tại) và nút **Ghi vào CSDL** bị khóa.

**Tiêu chí 5. Quét QR lớp 6A**

1. Vào **Link lớp**, bấm **In phiếu** ở lớp 6A (hoặc xem mã QR ngay trên màn hình).
2. Dùng camera một điện thoại **chưa đăng nhập** để quét. Kiểm tra trang mở ra TKB lớp 6A.
3. Thử nút **Thêm vào màn hình chính**. Trên iPhone: Chia sẻ → Thêm vào MH chính.

**Tiêu chí 6. Đổi link**

1. Ở lớp 6A, bấm **Đổi link** rồi xác nhận.
2. Trên điện thoại, mở lại link cũ. Trang phải báo "Link không còn hiệu lực".
3. Quét mã QR mới. Kiểm tra mã mới mở được TKB 6A.

**Tiêu chí 7. Test tự động**

```powershell
cd backend
uv run pytest tests/test_permissions.py tests/test_auth.py tests/test_imports.py
uv run pytest            # toàn bộ
```

## 5. Việc còn dở, giới hạn

- **PDF danh sách tài khoản.** PDF tạo bằng lệnh in của trình duyệt ("Lưu thành PDF"); máy chủ chỉ xuất Excel. Đây là phương án đã thống nhất.
- **Nhập Excel không xóa dữ liệu.** Dòng có trong CSDL mà không có trong file vẫn được giữ. Muốn xóa thì xóa trên trang danh mục. Dòng đang được dùng (ví dụ GV có phân công) sẽ không xóa được.
- **Trang công khai chưa có biến động trong ngày.** Trang chỉ có TKB gốc đã ban hành. TKB tuần và thay đổi trong ngày làm ở giai đoạn sau.
- **Tổ trưởng chưa có quyền riêng.** Vai trò đã được nhận diện, nhưng quyền duyệt và đề xuất làm ở giai đoạn sau.
- **Chưa có kiểm thử giao diện tự động trong repo.** Giao diện đã được kiểm tra bằng Playwright chạy ngoài repo.
- **Chưa triển khai máy chủ thật** (Docker Compose + Nginx + HTTPS). Khi chạy HTTPS phải đặt `COOKIE_SECURE=true`, đặt `VITE_PUBLIC_BASE_URL` là tên miền thật, rồi in lại phiếu QR.
- **Khóa sau 5 lần sai tính theo từng tài khoản.** Chưa giới hạn số lần thử theo địa chỉ IP; nên bổ sung ở Nginx khi triển khai.

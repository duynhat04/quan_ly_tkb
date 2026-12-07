# Giai đoạn 2 – Lịch bận GV, bộ điều kiện xếp, xếp TKB tự động, duyệt, TKB tuần

Cách cài và chạy: [van-hanh.md](van-hanh.md). Thay đổi CSDL: bước A ở [van-hanh.md mục 10](van-hanh.md#10-cơ-sở-dữ-liệu--giai-đoạn-2-bước-a),
bước B ở [van-hanh.md mục 11](van-hanh.md#11-cơ-sở-dữ-liệu--giai-đoạn-2-bước-b),
bước C ở [van-hanh.md mục 12](van-hanh.md#12-cơ-sở-dữ-liệu--giai-đoạn-2-bước-c),
bước D ở [van-hanh.md mục 13](van-hanh.md#13-cơ-sở-dữ-liệu--giai-đoạn-2-bước-d).

Giai đoạn 2 chia làm 4 bước, xong bước nào kiểm tra bước đó:

| Bước | Nội dung | Trạng thái |
|---|---|---|
| A | (1) Lịch bận GV, (2) bộ điều kiện xếp TKB | **Xong**, đã duyệt |
| B | (3) Kiểm tra trước khi xếp, (4) xếp TKB tự động (CP-SAT) | **Xong**, đã duyệt |
| C | (5) PHT sửa TKB bằng kéo thả, (6) quy trình trình – duyệt – ban hành | **Xong**, đã kiểm tra lại 07/12/2026 |
| D | (7) TKB tuần, (8) in và xuất file, (9) GV đề nghị đổi giờ theo tuần | **Xong**, chờ duyệt |

**Nguyên tắc:** bộ xếp TKB không tự đặt điều kiện nào. Mọi điều kiện (kể cả "một GV không dạy hai lớp
cùng lúc") nằm trong bộ điều kiện người dùng chọn, xem và sửa được.

## Bước A – Lịch bận GV và bộ điều kiện xếp

### 1. Đã làm

| Hạng mục | Nội dung |
|---|---|
| GV đăng ký lịch bận | Trên điện thoại: chọn loại (việc cố định/kiêm nhiệm; công tác, họp, tập huấn; nguyện vọng cá nhân; chế độ ưu tiên), lặp hằng tuần hoặc theo khoảng ngày, thứ – buổi – tiết (GV dạy hai cấp chọn theo **giờ đồng hồ**), mức (bắt buộc / ưu tiên cao / trung bình / thấp), lý do. Hệ thống viết lại thành câu, ví dụ *"Hệ thống hiểu là: Bận chiều thứ Năm hằng tuần"* để GV kiểm tra. Mỗi GV tối đa **3 nguyện vọng**. Sửa mục đã duyệt thì phải duyệt lại. |
| Duyệt lịch bận | PHT duyệt lịch bận của GV **cấp mình** (HT duyệt cả hai cấp). Khi duyệt có thể đổi mức, trọng số; từ chối kèm ghi chú. PHT, HT tự nhập hộ GV thì coi như đã duyệt. |
| Lý do riêng tư | Lý do bận chỉ PHT, HT và chính GV đó thấy. Người khác, **kể cả Quản trị và Tổ trưởng**, thấy "(ẩn – chỉ PHT, HT xem)". Nhật ký thay đổi cũng che lý do. Kiểm tra ở backend. |
| Sự kiện của trường | PHT, HT tạo sự kiện (hội thao, tập huấn…): ngày, thời gian, cấp/khối/lớp bị ảnh hưởng, GV tham gia. Mỗi GV tham gia tự có một mục lịch bận "Sự kiện của trường" đã duyệt; sửa, xóa sự kiện thì lịch bận đổi theo. |
| Bộ điều kiện xếp TKB | Mỗi năm học có nhiều bộ (theo cấp hoặc cả hai cấp). Mỗi điều kiện gồm: **loại**, **áp dụng cho** (GV, tổ, môn, lớp, khối, cấp, phòng), **thời gian** (thứ, buổi, tiết hoặc giờ đồng hồ), **tham số** riêng của loại, **mức** (bắt buộc hoặc ưu tiên kèm trọng số), **hiệu lực** (cả năm, HK I, HK II, khoảng ngày), lý do, ai xem lý do, bật/tắt. Câu mô tả tiếng Việt hiện ngay khi nhập, ví dụ *"GV Lý Phương Hằng không xếp sáng thứ Hai – bắt buộc"*. |
| 17 loại điều kiện | Mỗi loại là một plugin riêng (`backend/app/solver/constraints/`), tham số khai báo bằng JSON Schema nên biểu mẫu tự sinh. Thêm loại mới không cần sửa bộ xếp hay CSDL. Danh sách ở mục 4. |
| Bộ "Mẫu theo quy định" | Một nút bấm tạo bộ mẫu theo quy định của Bộ và mục 7.2 kế hoạch (đủ tiết/tuần, tiết 35/45 phút, số tiết tối đa, không trùng GV/lớp/phòng, Chào cờ, Sinh hoạt lớp, giãn môn, tiết đôi, hạn chế tiết trống…). Năm điều kiện theo quy định Bộ có dấu **🔒 Quy định Bộ**: chỉ HT, Quản trị sửa, tắt hoặc xóa được. |
| Lịch bận vào bộ điều kiện | Bộ bật "Lấy lịch bận GV" tự có các mục lịch bận **đã duyệt**; duyệt, sửa, xóa lịch bận thì bộ tự cập nhật. Không sửa các điều kiện này trong bộ (sửa ở lịch bận). |
| Sao chép bộ | Sao chép sang bộ mới trong cùng năm học hoặc sang năm học khác; mục nào không chuyển được (GV, lớp không có ở năm mới) thì ghi vào phần mô tả của bộ mới. |
| Nhập/xuất Excel | Tải file mẫu (có trang "Loại điều kiện" giải thích từng loại). Xuất bộ hiện có ra Excel, sửa rồi nhập lại. Nhập có bước xem trước, báo lỗi theo từng dòng; có lỗi thì không ghi gì. Dòng không đổi thì bỏ qua (không cần quyền sửa điều kiện khóa). Lý do "chỉ PHT, HT xem" không ra file Excel. |
| Tổ trưởng đề xuất | Tổ trưởng đề xuất điều kiện cho **tổ mình** (GV, môn của tổ). Đề xuất chờ PHT duyệt mới có hiệu lực. |
| Bổ sung GĐ1 | Một môn của lớp do **nhiều GV** cùng dạy (cột *Phân môn*, vd KHTN: Vật lý, Hóa học, Sinh học). Năm học có **ngày bắt đầu HK II** (để điều kiện theo học kỳ có hiệu lực đúng ngày). |
| Nhật ký | Mọi thao tác thêm, sửa, xóa, duyệt, bật/tắt, nhập Excel đều ghi audit_log (trước/sau). |

### 2. Phân quyền

| Vai trò | Lịch bận | Sự kiện | Bộ điều kiện |
|---|---|---|---|
| Quản trị | Xem danh sách, **không** thấy lý do, **không** duyệt | Thêm, sửa, xóa | Toàn quyền, kể cả điều kiện 🔒 |
| Hiệu trưởng | Xem lý do, duyệt cả hai cấp | Thêm, sửa, xóa | Toàn quyền, kể cả điều kiện 🔒 |
| Phó HT (TH hoặc THCS) | Xem lý do, duyệt GV **cấp mình** | Thêm, sửa, xóa sự kiện cấp mình | Tạo, sửa bộ và điều kiện **cấp mình**; duyệt đề xuất; **không** sửa điều kiện 🔒 |
| Tổ trưởng | Đăng ký của mình; xem danh sách (lý do ẩn) | Xem | Xem; đề xuất điều kiện cho tổ mình |
| Giáo viên | Đăng ký, sửa, xóa của **mình** | Xem | Không |

### 3. Màn hình mới

| Đường dẫn | Màn hình | Ai dùng |
|---|---|---|
| `/lich-ban` | Lịch bận của tôi (đăng ký, sửa, xóa, xem trạng thái duyệt) | GV |
| `/lich-ban/duyet` | Lịch bận GV: lọc theo trạng thái, GV; duyệt / từ chối | PHT, HT (Quản trị, Tổ trưởng chỉ xem) |
| `/su-kien` | Sự kiện của trường | PHT, HT, Quản trị sửa; người khác xem |
| `/dieu-kien` | Các bộ điều kiện; tạo bộ, tạo bộ mẫu, sao chép | PHT, HT, Quản trị, Tổ trưởng |
| `/dieu-kien/<mã bộ>` | Chi tiết bộ: lọc, thêm/sửa/xóa, bật/tắt, duyệt đề xuất, xuất/nhập Excel, thông tin bộ | như trên |
| `/danh-muc/nam-hoc` | Thêm cột và ô sửa *Ngày bắt đầu HK II* | Quản trị |
| `/danh-muc/phan-cong` | Thêm cột *Phân môn* | Quản trị, PHT |

### 4. Danh sách loại điều kiện

| Mã | Tên | Ví dụ |
|---|---|---|
| `weekly_lessons` | Đủ số tiết/tuần theo kế hoạch | Toàn trường: xếp đủ số tiết/tuần của mọi môn |
| `period_length` | Thời lượng tiết | Mỗi tiết của cấp Tiểu học dài 35 phút |
| `max_periods` | Số tiết tối đa mỗi ngày / buổi | Lớp 1–2: tối đa 7 tiết/ngày, buổi chiều tối đa 3 tiết |
| `no_overlap` | Không trùng lịch (theo giờ đồng hồ) | GV dạy cả hai cấp được kiểm tra theo giờ thực |
| `concurrent_capacity` | Sức chứa cùng lúc | Sân thể dục tối đa 3 lớp trong cùng một tiết |
| `fixed_slot` | Xếp cố định | Chào cờ tiết 1 sáng thứ Hai, tất cả các lớp |
| `forbid_slots` | Không xếp vào | GV X không xếp sáng thứ Hai; phòng Tin không dùng tiết 5 thứ Sáu |
| `only_slots` | Chỉ xếp vào | GV dạy liên trường chỉ dạy thứ Ba và thứ Năm |
| `avoid_slots` | Tránh vị trí | GDTC không xếp tiết 5 buổi sáng |
| `prefer_slots` | Ưu tiên vị trí | Toán, Tiếng Việt ưu tiên tiết 1–3 buổi sáng |
| `subject_daily_limit` | Giới hạn số tiết một môn trong ngày | Mỗi môn tối đa 2 tiết/ngày với một lớp |
| `double_period` | Tiết đôi | Ngữ văn 8, 9: mỗi tuần 1 lần 2 tiết liền nhau |
| `day_spacing` | Giãn cách ngày | Các tiết Toán của một lớp cách nhau ít nhất 1 ngày |
| `teacher_max_gaps` | Số tiết trống tối đa của GV | Mỗi GV tối đa 2 tiết trống xen giữa trong một ngày |
| `free_session` | Buổi nghỉ trọn | Mỗi GV có ít nhất 1 buổi nghỉ trọn trong tuần |
| `common_free` | Cùng trống | Tổ Văn – Sử trống chiều thứ Tư để sinh hoạt tổ |
| `homeroom_daily` | GVCN có tiết với lớp mỗi ngày | GVCN tiểu học có tiết với lớp mình mỗi ngày |

Bước A mới lưu và kiểm tra điều kiện; bước B mới dùng chúng để xếp TKB.

### 5. Kết quả kiểm tra bước A

Kiểm tra ngày 04/12/2026 trên máy phát triển:

- Test tự động backend: `uv run pytest` → **217 passed** (thêm `test_availability.py`, `test_constraints.py`, `test_solver_text.py`; sửa test danh mục, nhập Excel, migration, phân quyền).
- Kiểm tra mã: `ruff check`, `ruff format --check`, `pnpm lint`, `pnpm build` đều qua.
- Thao tác thật trên Chrome (Playwright), có giả lập điện thoại Pixel 7:

| Việc kiểm tra | Kết quả |
|---|---|
| GV đăng ký lịch bận trên điện thoại, thấy câu "Hệ thống hiểu là…" | Đạt |
| Đăng ký nguyện vọng thứ 4 bị từ chối | Đạt |
| PHT thấy lý do và duyệt; Quản trị chỉ thấy "(ẩn – chỉ PHT, HT xem)" | Đạt |
| Tạo bộ "Mẫu theo quy định": đủ 17 loại, 5 điều kiện 🔒, có lịch bận đã duyệt | Đạt |
| PHT không có nút Sửa ở điều kiện 🔒, gọi thẳng API bị 403; HT sửa được | Đạt |
| Thêm "GV X không dạy sáng thứ Hai" qua biểu mẫu, câu mô tả hiện ngay | Đạt |
| Tắt một điều kiện, tải lại trang vẫn tắt | Đạt |
| Xuất Excel rồi nhập lại: 25 dòng, không lỗi, không đổi gì | Đạt |
| Tạo sự kiện có GV tham gia → GV có lịch bận "Sự kiện của trường" đã duyệt | Đạt |
| Trang Năm học có cột HK II; Phân công có cột Phân môn | Đạt |

Bảng tiêu chí nghiệm thu đầy đủ của Giai đoạn 2 (Đạt / Chưa đạt): mục [Tổng kết Giai đoạn 2](#tổng-kết-giai-đoạn-2) ở cuối tài liệu.

### 6. Hướng dẫn tự kiểm tra bước A

**Chuẩn bị.**

1. Chạy `.\scripts\dev.ps1` (tự nâng CSDL lên migration `0003`). Nếu đang chạy sẵn thì dừng rồi chạy lại.
2. Đăng nhập `admin`. Nếu năm học chưa có dữ liệu thì nhập `data/samples/danh-muc-mau.xlsx` (xem
   [van-hanh.md mục 5.2](van-hanh.md#52-dữ-liệu-mẫu-tên-giả)). Đã nhập ở GĐ1 thì **nhập lại** file mẫu mới để có phân công nhiều GV.
3. **Quản trị → Tài khoản**: tạo tài khoản Hiệu trưởng, Phó HT **THCS** (chọn cấp THCS), và tài khoản cho một GV THCS
   (vd GV21) nếu chưa có. Ghi lại mật khẩu tạm.

**Bổ sung GĐ1.**

4. **Danh mục → Năm học** → *Sửa* năm hiện hành → nhập *Ngày bắt đầu HK II* (vd 18/01/2027) → Lưu. Nhập ngày trước ngày khai giảng thì phải báo lỗi.
5. **Danh mục → Phân công** → lọc lớp 6A: môn KHTN có nhiều dòng, mỗi dòng một GV và một *Phân môn*.

**Lịch bận GV** (mở bằng điện thoại, hoặc F12 → chế độ điện thoại).

6. Đăng nhập GV21 → **Menu → Lịch bận của tôi** → *+ Đăng ký lịch bận / nguyện vọng* → chọn *Nguyện vọng cá nhân*,
   thứ Năm, buổi Chiều, lý do "Đưa con đi khám" → thấy dòng *"Hệ thống hiểu là: Bận chiều thứ Năm hằng tuần"* → *Gửi*. Mục hiện *Chờ duyệt*.
7. Đăng ký thêm cho đủ 3 nguyện vọng; nguyện vọng thứ 4 phải báo *"Mỗi GV đăng ký tối đa 3 nguyện vọng…"*.
8. Đăng nhập PHT THCS → **Lịch bận GV** → lọc *Chờ duyệt* → thấy lý do → *Duyệt / Từ chối* → *Duyệt*.
9. Đăng nhập `admin` → **Lịch bận GV**: lý do hiện *"(ẩn – chỉ PHT, HT xem)"*, không có nút duyệt.

**Bộ điều kiện.**

10. PHT THCS → **Điều kiện xếp** → *Tạo bộ "Mẫu theo quy định"* → mở bộ: mỗi điều kiện có câu mô tả tiếng Việt;
    5 điều kiện có nhãn *🔒 Quy định Bộ*; mục lịch bận vừa duyệt ở bước 8 cũng có trong bộ.
11. Với tài khoản PHT: điều kiện 🔒 **không có** nút *Sửa*. Đăng nhập HT: có nút *Sửa*.
12. PHT → *+ Thêm điều kiện* → Loại *Không xếp vào* → Giáo viên: gõ GV21, chọn → Thứ: T2, Buổi: Sáng →
    câu mô tả hiện ngay *"GV … không xếp sáng thứ Hai – bắt buộc"* → Lưu.
13. Bỏ dấu *Bật* ở điều kiện vừa thêm → tải lại trang (F5): vẫn tắt.
14. *Xuất Excel* → *Nhập Excel* chọn đúng file vừa tải → *Xem trước*: mọi dòng *Không đổi*. Sửa một ô *Trọng số* trong file
    rồi nhập lại: đúng dòng đó *Cập nhật*. Ghi sai *Loại* ở một dòng: báo lỗi đúng dòng đó, không ghi được.
15. Quay lại **Điều kiện xếp** → *Sao chép* bộ mẫu → bộ mới có đủ điều kiện.

**Sự kiện và Tổ trưởng.**

16. PHT → **Sự kiện** → *+ Thêm sự kiện* → ngày, buổi, chọn GV21 tham gia → Lưu. Đăng nhập GV21 → *Lịch bận của tôi*:
    có mục *Sự kiện của trường* đã duyệt.
17. Tạo tài khoản cho một Tổ trưởng (dữ liệu mẫu: GV24, tổ trưởng tổ Khoa học tự nhiên) → đăng nhập → **Điều kiện xếp** → mở bộ →
    *+ Đề xuất điều kiện* cho một GV của tổ KHTN → mục hiện *Đề xuất*. PHT THCS mở bộ → *Duyệt*. Đề xuất cho GV tổ khác (vd GV21) thì bị báo lỗi.

**Nhật ký.** Đăng nhập `admin` → **Nhật ký**: có các thao tác tạo/sửa/duyệt lịch bận, điều kiện, nhập Excel;
lý do bận trong dữ liệu trước/sau hiện *"(ẩn – chỉ PHT, HT xem)"*.

### 7. Còn lại sau bước A

- Bước B, C, D chưa làm (xếp TKB, sửa kéo thả, duyệt – ban hành, TKB tuần, in/xuất).
- Điều kiện mới được lưu và kiểm tra hợp lệ; chưa có bộ xếp dùng chúng (bước B).
- Thông báo trong ứng dụng khi lịch bận được duyệt/từ chối làm ở bước C (cùng thông báo duyệt TKB); hiện GV xem trạng thái ở trang *Lịch bận của tôi*.

## Bước B – Kiểm tra trước và xếp TKB tự động

### 1. Đã làm

| Hạng mục | Nội dung |
|---|---|
| Không viết cứng điều kiện | Bộ xếp (`backend/app/solver/`) chỉ dựng biến "tiết nào vào ô nào". Mọi ràng buộc, kể cả "GV không dạy hai lớp cùng lúc", "đủ số tiết", "TH không học thứ Bảy", đều do plugin của từng điều kiện trong bộ người dùng chọn thêm vào. Bỏ điều kiện khỏi bộ thì bộ xếp không còn ràng buộc đó (có test kiểm tra). Điều kiện bắt buộc là ràng buộc cứng; điều kiện ưu tiên là điểm phạt × trọng số. |
| Kiểm tra trước | Bấm *Kiểm tra trước* (trang Xếp TKB hoặc trang bộ điều kiện). Phát hiện: (a) điều kiện **mâu thuẫn**, ví dụ "chỉ xếp thứ Ba" và "không xếp thứ Ba" cho cùng GV, hoặc "Chào cờ cố định tiết 1 sáng thứ Hai" và "GVCN không dạy sáng thứ Hai"; (b) điều kiện **làm không thể xếp**: GV có 16 tiết nhưng chỉ còn 5 ô rảnh (tính theo giờ đồng hồ), phòng Tin không đủ ô cho số tiết Tin, lớp không đủ ô, số tiết cố định vượt số tiết phân công, khung tiết sai thời lượng, ô đã khóa trái điều kiện; (c) điều kiện ưu tiên không thể đạt (chỉ cảnh báo). Mỗi lỗi nêu tên điều kiện gây ra, số ô bị chiếm và **gợi ý nên nới điều kiện nào**. Còn lỗi thì không bấm được *Bắt đầu xếp* (API cũng chặn). |
| Trùng giờ đồng hồ | Tiết TH 35 phút và tiết THCS 45 phút được so theo giờ thực: tại mỗi thời điểm, mỗi GV/lớp/phòng chỉ có tối đa số tiết điều kiện cho phép. GV dạy hai cấp không bị xếp tiết 2 TH (7:40–8:15) cùng tiết 1 THCS (7:00–7:45). |
| Xếp chung hai cấp | Chọn cả hai cấp thì TH và THCS xếp trong một lần (GV, phòng, sân dùng chung). Chỉ xếp một cấp thì TKB của cấp kia (bản đã ban hành) giữ nguyên làm nền để không trùng GV/phòng. |
| Nhiều GV một môn | Mỗi dòng phân công (lớp, môn, GV, số tiết) là một nhóm tiết riêng: KHTN 6A do 3 GV dạy thì mỗi GV đủ phần của mình. |
| Chạy nền | Worker riêng (`python -m app.worker`, `dev.ps1` tự mở). Thời gian tối đa mặc định 180 giây (`SOLVER_TIME_LIMIT` trong `.env`), chọn được 10–1800 giây. Thanh tiến độ cập nhật mỗi giây; rời trang rồi quay lại vẫn xem được. Nút **Dừng**: giữ các phương án đã tìm được. |
| 2–3 phương án | Phương án sau phải khác phương án trước ít nhất 10% số tiết (không tính ô khóa). Mỗi phương án có **điểm** (thang 100 = trung bình có trọng số % đạt của các điều kiện ưu tiên), % từng điều kiện ưu tiên, và danh sách vi phạm (lớp, môn, GV, thứ, tiết). Bấm một vi phạm: lưới chuyển tới lớp/GV đó, ô vi phạm viền đỏ. **So sánh** hai phương án cạnh nhau, ô khác nhau tô xanh. |
| Không xếp được | Nếu bộ xếp chứng minh không có lời giải (trường hợp kiểm tra trước chưa bắt được), nó nới các điều kiện bắt buộc thành điểm phạt để tìm **điều kiện nào gây xung đột** và hiện trong mục *Vì sao không xếp được*. |
| Bản nháp, khóa ô, xếp lại một phần | *Tạo bản nháp từ phương án này* (chỉ khi đạt 100% bắt buộc) → bản nháp TH + THCS trạng thái *Nháp*, không ảnh hưởng TKB đang dùng. Khóa/mở ô (🔒; từ bước C nền xám, vì nền vàng dành cho vi phạm ưu tiên), hoặc *Khóa cả lưới này*. *Xếp lại phần chưa khóa*: ô khóa giữ nguyên tuyệt đối, ô chưa khóa được xếp lại (vị trí cũ dùng làm gợi ý). |
| Bản chụp | Mỗi lượt lưu bản chụp toàn bộ điều kiện đã dùng (kèm câu mô tả), kết quả kiểm tra trước, các phương án và báo cáo. Sửa bộ điều kiện sau đó không làm đổi lượt cũ. |
| Nhật ký | Ghi audit_log: tạo lượt xếp, dừng, tạo bản nháp, khóa/mở ô, xóa bản nháp. |

### 2. Phân quyền

| Vai trò | Xếp TKB, phương án, bản nháp |
|---|---|
| Quản trị | Chạy cả hai cấp, tạo/xóa bản nháp, khóa ô |
| Phó HT (TH hoặc THCS) | Chạy, tạo bản nháp, khóa ô của **cấp mình**. Lượt xếp chung hai cấp có cấp mình: **chỉ xem**. Lượt, bản nháp chỉ của cấp kia: không thấy |
| Hiệu trưởng | Chưa có màn hình xếp (theo kế hoạch, HT duyệt và ban hành ở bước C) |
| Tổ trưởng, GV | Không (giao diện ẩn, API trả 403) |

### 3. Màn hình mới

| Đường dẫn | Màn hình |
|---|---|
| `/xep-tkb` | **Xếp TKB**: chọn cấp, bộ điều kiện, ngày áp dụng, thời gian tối đa, số phương án; *Kiểm tra trước*; *Bắt đầu xếp*; danh sách lượt xếp gần đây và bản nháp |
| `/xep-tkb/<mã lượt>` | Lượt xếp: tiến độ, *Dừng*, thẻ phương án (điểm, % điều kiện ưu tiên), báo cáo vi phạm, lưới theo lớp/GV/phòng, so sánh hai phương án, *Tạo bản nháp*; hoặc *Vì sao không xếp được* |
| `/ban-nhap/<mã nhóm>` | Bản nháp: lưới theo lớp/GV/phòng, khóa/mở ô, *Xếp lại phần chưa khóa*, *Xóa bản nháp* (bước C thay bằng trang sửa bản nháp, xem bên dưới) |
| `/dieu-kien/<mã bộ>` | Thêm nút *Kiểm tra trước* (mở trang Xếp TKB và tự kiểm tra bộ này) |

API mới (đều kiểm tra quyền ở backend): `GET /api/solver/defaults`; `POST /api/school-years/{y}/solver/precheck`;
`POST|GET /api/school-years/{y}/solver-runs`; `GET /api/solver-runs/{id}`; `POST /api/solver-runs/{id}/cancel`;
`GET /api/solver-runs/{id}/variants/{n}`; `POST /api/solver-runs/{id}/variants/{n}/draft`;
`GET /api/school-years/{y}/timetable-groups`; `GET|DELETE /api/timetable-groups/{g}`; `POST /api/timetable-groups/{g}/locks`.

### 4. Kết quả kiểm tra bước B

Kiểm tra ngày 04/12/2026 trên máy phát triển (Windows 11, 8 luồng):

- Test tự động backend: `uv run pytest` → **281 passed** (khoảng 2,5 phút). Mới: `test_solver_engine.py` (20 test
  bộ xếp thuần Python), `test_solver_runs.py` (19 test API, quyền, worker, bản nháp, khóa ô),
  `test_solver_sample.py` (dữ liệu mẫu). Kết quả mọi test bộ xếp đều được soát lại bằng **bộ kiểm tra độc lập** viết
  riêng trong test (không dùng mã của bộ xếp/plugin), so trùng giờ theo giờ đồng hồ.
- `ruff check`, `ruff format --check`, `pnpm lint`, `pnpm build` đều qua.
- Dữ liệu mẫu (23 lớp, 40 GV, 658 tiết/tuần, bộ "Mẫu theo quy định"): **xong trong khoảng 11–14 giây**, 3 phương án,
  điểm 99,8; 100% điều kiện bắt buộc; điều kiện ưu tiên thấp nhất "Tiếng Việt, Toán, Ngữ văn tiết 1–3 buổi sáng" đạt 97,7%.
- Thao tác thật trên Chrome (Playwright), có giả lập điện thoại 390 px:

| Việc kiểm tra | Kết quả |
|---|---|
| Kiểm tra trước trên dữ liệu mẫu: không lỗi | Đạt |
| Xếp nền, thanh tiến độ, xong ≤ 5 phút, 3 phương án đạt 100% bắt buộc | Đạt (13–14 giây) |
| Báo cáo % từng điều kiện ưu tiên; bấm vi phạm → ô viền đỏ trên lưới | Đạt |
| Thêm "GV … không xếp sáng thứ Hai" qua biểu mẫu → lượt mới GV đó 0 tiết sáng thứ Hai (trước đó 3–4 tiết) | Đạt |
| Tắt điều kiện đó → lượt sau không dùng nó, kết quả đổi (GV lại có 3 tiết sáng thứ Hai) | Đạt |
| "Chỉ thứ Ba" + "không thứ Ba" cùng GV → báo lỗi mâu thuẫn, gợi ý, khóa nút *Bắt đầu xếp* | Đạt |
| "GVCN không dạy sáng thứ Hai" → báo mâu thuẫn với "Chào cờ tiết 1 sáng thứ Hai" | Đạt |
| GV bận thứ Hai–Sáu → báo "có 16 tiết nhưng chỉ còn 5 ô…", nêu điều kiện gây ra và gợi ý | Đạt |
| Nút *Dừng* khi đang xếp | Đạt |
| Tạo bản nháp, khóa 10 ô, xếp lại phần chưa khóa → cả 2 phương án giữ nguyên 10/10 ô | Đạt |
| So sánh 2 phương án cạnh nhau, ô khác nhau tô xanh | Đạt |
| Nút *Kiểm tra trước* ở trang bộ điều kiện | Đạt |
| Trang lượt xếp, Xếp TKB, bản nháp trên điện thoại: không tràn ngang (lưới cuộn ngang) | Đạt |
| PHT TH chỉ chọn được cấp TH; lượt hai cấp chỉ xem, tạo bản nháp bị 403 | Đạt |
| GV không vào được trang Xếp TKB (giao diện + API 403) | Đạt |

### 5. Hướng dẫn tự kiểm tra bước B

**Chuẩn bị.**

1. `.\scripts\stop.ps1` rồi `.\scripts\dev.ps1` (tự nâng CSDL lên migration `0004`). Lần này mở **3 cửa sổ**; cửa sổ
   *TKB - Worker xep TKB* phải có dòng *"Worker bộ xếp TKB đã chạy, chờ lượt xếp mới…"*.
2. Đăng nhập `admin` (hoặc PHT). Cần dữ liệu mẫu và bộ *Mẫu theo quy định* từ bước A.

**Tiêu chí 1 – dữ liệu mẫu đạt 100% điều kiện bắt buộc trong ≤ 5 phút.**

3. Menu **Xếp TKB** → Cấp: chọn cả *Tiểu học* và *THCS* → Bộ điều kiện: *Mẫu theo quy định* → để nguyên ngày,
   thời gian 180, 3 phương án → *Kiểm tra trước*: thấy dòng tóm tắt (658 tiết/tuần của 23 lớp…) và *"Không phát hiện mâu thuẫn"*
   (có thể có vài *Lưu ý* màu vàng, không chặn).
4. *Bắt đầu xếp* → trang lượt xếp: thanh tiến độ chạy, khoảng 15 giây thì hiện *Đã xong*. Thẻ phương án ghi
   *"Đạt mọi điều kiện bắt buộc"*; bấm *"N điều kiện bắt buộc"* ở cuối khung *Điều kiện ưu tiên*: tất cả có dấu ✓.

**Tiêu chí 2 – bộ kiểm tra độc lập (kể cả trùng giờ thực của GV dạy hai cấp).**

5. ```powershell
   cd backend
   uv run pytest tests/test_solver_sample.py tests/test_solver_engine.py -v
   cd ..
   ```
   Tất cả *PASSED*. Test `test_gv_hai_cap_khong_trung_gio_dong_ho_du_khac_so_tiet` kiểm đúng ví dụ tiết 2 TH và tiết 1 THCS.

**Tiêu chí 3 – thêm/tắt "Thầy X không dạy sáng thứ Hai".**

6. Ở lưới phương án chọn *Giáo viên* → chọn một GV **không làm chủ nhiệm** có tiết sáng thứ Hai (GVCN có Chào cờ cố định sáng thứ Hai).
7. **Điều kiện xếp** → bộ *Mẫu theo quy định* → *+ Thêm điều kiện* → *Không xếp vào* → Giáo viên: chọn GV đó → T2, Sáng → *Lưu*.
8. Bấm *Kiểm tra trước* (ngay trên trang bộ) → *Bắt đầu xếp* (chọn 1 phương án cho nhanh) → xem lưới của GV đó: sáng thứ Hai trống.
9. Quay lại bộ, bỏ dấu *Bật* ở điều kiện vừa thêm → xếp lại → lượt mới không còn điều kiện đó trong danh sách điều kiện,
   lưới khác lượt trước (thường GV đó lại có tiết sáng thứ Hai).

**Tiêu chí 4 – hai điều kiện mâu thuẫn được cảnh báo trước khi chạy.**

10. Thêm cho cùng một GV: *Chỉ xếp vào* thứ Ba và *Không xếp vào* thứ Ba → *Kiểm tra trước*: khung đỏ *"Lỗi – phải sửa trước khi xếp"*
    nêu đủ hai điều kiện và *Gợi ý*; nút *Bắt đầu xếp* bị mờ. Xóa hai điều kiện thử.

**Tiêu chí 5 – dữ liệu không khả thi được giải thích.**

11. Thêm *Không xếp vào* thứ Hai–Thứ Sáu cho một GV THCS → *Kiểm tra trước*: *"GV … có N tiết/tuần nhưng chỉ còn 5 ô…"*, nêu điều
    kiện chiếm chỗ và gợi ý nới. Xóa điều kiện thử.

**Tiêu chí 6 – khóa 10 ô, xếp lại thì 10 ô không đổi.**

12. Mở một lượt đã xong → *Tạo bản nháp từ phương án này* → trang bản nháp: khóa 10 tiết bất kỳ (từ bước C: chạm tiết → *🔒 Khóa ô*; tiết hiện 🔒 nền xám).
13. *Xếp lại phần chưa khóa* → trang Xếp TKB có khung xanh *"Xếp lại một phần bản nháp #…"* → *Kiểm tra trước*: dòng tóm tắt có
    *"giữ nguyên 10 ô đã khóa"* → *Bắt đầu xếp* → khi xong, xem lớp vừa khóa: đúng 10 ô 🔒 ở đúng chỗ cũ, ở mọi phương án.

**Tiêu chí 7 – báo cáo % từng điều kiện ưu tiên.**

14. Ở trang lượt xếp: mỗi thẻ phương án có thanh % các điều kiện ưu tiên; khung *Điều kiện ưu tiên* ghi % và *(đạt/tổng)*.
    Bấm *Xem N vi phạm* → bấm một dòng: lưới chuyển tới lớp đó, ô vi phạm viền đỏ.

**Khác.**

15. *Dừng*: chạy một lượt 3 phương án, thời gian 300 → bấm *Dừng* khi đang xếp → trạng thái *Đã dừng* (hoặc *Đã xong* kèm
    "Đã dừng theo yêu cầu, giữ các phương án đã tìm được").
16. *So sánh*: ở lượt có 2–3 phương án, chọn *So sánh với phương án 2*: hai lưới cạnh nhau, ô khác nhau nền xanh.
17. Đóng cửa sổ worker → bấm xếp: lượt đứng ở *Đang chờ* kèm nhắc kiểm tra worker. Mở lại worker (`cd backend; uv run python -m app.worker`) → lượt tự chạy.
18. Đăng nhập PHT TH: chỉ chọn được *Tiểu học*. Đăng nhập GV: không có mục *Xếp TKB*; gõ thẳng `/xep-tkb` thì báo không có quyền.
19. **Nhật ký**: có *Lượt xếp TKB – Tạo mới / Dừng*, *TKB gốc – Tạo bản nháp / Khóa ô*.

### 6. Còn lại sau bước B

- Bước C: sửa bản nháp bằng kéo-thả (cảnh báo đỏ/vàng khi đổi ô), góp ý, trình – duyệt – ban hành, thông báo trong ứng dụng.
  Hiện bản nháp chỉ khóa/mở ô và xếp lại được.
- Bước D: TKB tuần (worker tự tạo lúc 8h thứ Sáu), in, xuất file.
- Bộ xếp chạy nhiều luồng nên **hai lần chạy cùng dữ liệu có thể ra TKB khác nhau** (đều đạt 100% bắt buộc). Vì vậy ở tiêu chí 3,
  "kết quả thay đổi khi tắt điều kiện" một phần do khác biệt ngẫu nhiên này; quan hệ nhân quả được kiểm chặt bằng test
  `test_them_va_tat_khong_day_sang_thu_hai` (có điều kiện ưu tiên kéo GV về sáng thứ Hai: bật cấm → 0 tiết, tắt → 4 tiết).
- Kiểm tra trước chỉ đếm ô (điều kiện cần). Trường hợp hiếm nó không bắt được thì bộ xếp báo *Không xếp được* kèm mục
  *Vì sao không xếp được*. Phần chẩn đoán này đã có test tự động; trên trình duyệt chưa dựng được ví dụ thật vì kiểm tra trước đã chặn mọi trường hợp thử.
- Hiệu trưởng chưa có màn hình xếp TKB (kế hoạch: HT duyệt ở bước C). Nếu muốn HT cũng chạy được bộ xếp thì chỉ cần cấp thêm quyền.
- Worker chưa có trong Docker Compose (chưa có file triển khai); sẽ thêm khi làm phần triển khai.
- Kịch bản thao tác trình duyệt (Playwright) vẫn nằm ngoài repo như GĐ1.
- CSDL phát triển còn các lượt xếp và bản nháp thử (lượt #2–#20, vài bản nháp): xóa bản nháp ở trang bản nháp nếu muốn gọn.

## Bước C – Sửa bản nháp bằng kéo-thả, quy trình duyệt TKB gốc

### 1. Đã làm

| Hạng mục | Nội dung |
|---|---|
| Lưới sửa bản nháp | Trang `/ban-nhap/<mã nhóm>` làm lại: lưới lớp × tiết, xem theo **lớp / GV / phòng**. **Kéo-thả** một tiết sang ô khác của cùng lớp; thả vào ô đã có tiết thì **hai tiết đổi chỗ**. Trên điện thoại: chạm tiết → *Chuyển tiết này…* → chạm ô viền xanh (*Đặt vào đây* / *Đổi chỗ*); giữ khoảng 0,3 giây rồi kéo cũng được. |
| Cảnh báo ngay khi thả | Mỗi lần thả, máy chủ chấm lại toàn bộ bản nháp theo bộ điều kiện (khoảng 0,25 giây với cả trường 658 tiết) và trả về: ô **đỏ** = vi phạm điều kiện bắt buộc, ô **vàng** = vi phạm điều kiện ưu tiên. Khung kết quả ghi *Đã chuyển … sang …*, liệt kê **vi phạm phát sinh** và **vi phạm đã hết**, có nút **Hoàn tác**. Không có điều kiện nào viết cứng: chấm bằng chính các plugin điều kiện của bộ xếp. |
| Danh sách vi phạm | Khung *Vi phạm*: số vi phạm bắt buộc / ưu tiên, điểm điều kiện ưu tiên, từng điều kiện kèm vi phạm. **Bấm một vi phạm thì lưới nhảy tới ô đó** (đổi sang lớp, hoặc sang GV/phòng nếu vi phạm dính nhiều lớp như GV trùng giờ), ô viền xanh và tự cuộn tới. |
| Bộ điều kiện của bản nháp | Bản nháp nhớ bộ điều kiện dùng để chấm (bản từ bộ xếp: bộ của lượt xếp). PHT đổi được bộ khác ngay trên trang. Chấm theo điều kiện **hiện hành** của bộ tại ngày áp dụng, nên điều kiện mới thêm cũng được tính. |
| Khóa/mở ô | Chạm tiết → *🔒 Khóa ô* / *Mở khóa ô*; *Khóa cả lưới này*. Ô khóa không kéo đi được và không bị đổi chỗ; *Xếp lại phần chưa khóa* như bước B. |
| So sánh phương án | Đã có ở trang lượt xếp (bước B): hai phương án cạnh nhau, ô khác nhau tô xanh. |
| Quy trình duyệt | **Nháp → Chờ duyệt → Đã ban hành → Hết hiệu lực**. PHT *Mời Tổ trưởng góp ý* (Tổ trưởng dạy cấp đó nhận thông báo) → Tổ trưởng góp ý → PHT *Trình duyệt* → HT *Duyệt và ban hành* (nhập **số hiệu**, **ngày áp dụng** cho từng cấp; có số hiệu gợi ý như `02/TKB-THCS`) hoặc *Trả lại* **kèm lý do** (bản quay về Nháp, PHT thấy lý do). Ban hành thì TKB đang ban hành cùng cấp **tự chuyển Hết hiệu lực**. |
| Chặn khi còn vi phạm bắt buộc | Còn ô đỏ thì không *Trình duyệt* và không *Duyệt và ban hành* được (nút mờ kèm lý do; API trả 409). Kể cả khi bản đã trình sạch nhưng trong lúc chờ duyệt có điều kiện bắt buộc mới mà bản vi phạm: HT không ban hành được, chỉ trả lại. |
| Không sửa được bản đã ban hành | Bản *Chờ duyệt* không sửa được cho tới khi HT trả lại. Bản *Đã ban hành* / *Hết hiệu lực* không bao giờ sửa (đổi ô, khóa ô, xóa, đổi bộ điều kiện, góp ý đều bị chặn ở API). Muốn điều chỉnh: *Tạo bản nháp để điều chỉnh* (chép thành bản nháp mới; bản gốc giữ nguyên tới khi bản mới được ban hành). TKB nhập từ Excel ở GĐ1 cũng mở xem và tạo bản nháp điều chỉnh được. |
| Góp ý | Góp ý trên bản Nháp / Chờ duyệt, **gắn vào một ô** nếu đang chọn ô. Ô có góp ý chưa xử lý hiện 💬; bấm dòng ô trong góp ý thì lưới nhảy tới ô. PHT/HT *Đánh dấu đã xử lý* / *Mở lại*. |
| Lịch sử | Khung *Lịch sử*: tạo bản nháp, mời góp ý, trình, trả lại (kèm lý do), duyệt và ban hành, hết hiệu lực — ai làm, lúc nào. |
| Chuông thông báo | 🔔 trên thanh đầu trang của mọi tài khoản, số đỏ = chưa đọc, tự tải lại mỗi 60 giây (và khi quay lại tab). Bấm thông báo → mở đúng trang. Có thông báo khi: mời góp ý (Tổ trưởng), góp ý mới (PHT), trình duyệt (HT), trả lại kèm lý do (PHT), ban hành (PHT; **GV có tiết** trong TKB mới), **lịch bận được duyệt / bị từ chối** (GV; không lộ lý do bận). Chỉ trong app, không email/SMS. |
| Trang Duyệt TKB | `/duyet-tkb`: Chờ duyệt (HT: *Cần bạn duyệt*), Bản nháp (đánh dấu *Đã mời góp ý*, *Bị trả lại*, số góp ý), Đang ban hành, Hết hiệu lực gần đây. |
| Nhật ký | audit_log: đổi ô (trước/sau), đổi bộ điều kiện, mời góp ý, góp ý, xử lý góp ý, trình, trả lại, ban hành, hết hiệu lực, tạo bản nháp điều chỉnh. |

### 2. Phân quyền

| Vai trò | Sửa bản nháp | Xem | Góp ý | Trình | Duyệt, ban hành, trả lại |
|---|---|---|---|---|---|
| Phó HT (theo cấp) | Bản nháp **cấp mình** (đổi ô, khóa, đổi bộ điều kiện, xóa, tạo bản nháp điều chỉnh) | Mọi bản có cấp mình | Có; đánh dấu đã xử lý | Có | Không |
| Tổ trưởng | Không (chỉ đọc) | Bản nháp **được mời góp ý** và bản chờ duyệt/đã ban hành của cấp mình dạy | Có | Không | Không |
| Hiệu trưởng | Không | Bản đã mời góp ý, chờ duyệt, bị trả lại, đã ban hành | Có; đánh dấu đã xử lý | Không | **Có** |
| Quản trị (nhân viên IT) | Như PHT cả hai cấp | Như PHT | Có | Có | **Không** (thẩm quyền của HT, giống việc không xem lý do bận) |
| GV | Không | Không | Không | Không | Không; chỉ nhận chuông |

Bản nháp PHT đang làm dở (chưa mời góp ý, chưa trình) thì Tổ trưởng và HT không thấy.

### 3. Màn hình và API mới

| Đường dẫn | Màn hình |
|---|---|
| `/ban-nhap/<mã nhóm>` | Sửa / xem TKB gốc (mọi trạng thái): trạng thái, nút theo quyền (*Mời Tổ trưởng góp ý*, *Trình duyệt*, *Duyệt và ban hành*, *Trả lại*, *Tạo bản nháp để điều chỉnh*), lưới kéo-thả, *Vi phạm*, *Góp ý*, *Lịch sử* |
| `/duyet-tkb` | Danh sách TKB gốc theo trạng thái (menu **Duyệt TKB**: PHT, Tổ trưởng, HT, Quản trị) |
| 🔔 | Chuông thông báo ở đầu mọi trang |

API (kiểm tra quyền ở backend): `GET /api/school-years/{y}/timetable-reviews`; `GET /api/timetable-groups/{g}/editor`;
`POST /api/timetable-groups/{g}/moves` (đổi ô, trả về kết quả chấm và lệnh hoàn tác); `PUT /api/timetable-groups/{g}/constraint-set`;
`POST /api/timetable-groups/{g}/request-review | submit | return | approve`; `POST /api/timetables/{id}/copy-to-draft`;
`POST /api/timetable-groups/{g}/comments`; `POST /api/timetable-comments/{id}/resolve`; `GET /api/notifications`; `POST /api/notifications/read`.
Kế hoạch ghi `/timetables/{id}/editor`, `/timetables/{id}/comments`; khi làm đổi sang theo **nhóm** (`/timetable-groups/{g}/…`) vì TH + THCS xếp chung
thì được góp ý, trình và duyệt cùng nhau. Khóa/mở ô và xóa bản nháp dùng lại API của bước B.

### 4. Kết quả kiểm tra bước C

Kiểm tra ngày 04/12/2026 trên máy phát triển:

- Test tự động backend: `uv run pytest` → **314 passed** (khoảng 5 phút). Mới: `test_timetable_workflow.py` (15 test): chấm bản nháp
  theo bộ điều kiện; đổi ô báo đỏ (thứ 7 bị cấm, bắt buộc) / vàng (GV tránh thứ 6, ưu tiên) và hoàn tác; thả vào ô có tiết thì đổi chỗ;
  ô khóa và tiết sai cấp bị chặn; nhật ký đổi ô; **đi hết quy trình PHT → Tổ trưởng → HT** (mời góp ý, góp ý gắn ô, trình, trả lại kèm lý do,
  trình lại, ban hành, lịch sử, thông báo); ban hành thì TKB cũ hết hiệu lực, trùng số hiệu / ngày ngoài năm học bị từ chối;
  **không sửa được bản đã ban hành**; **không trình / không ban hành được khi còn vi phạm bắt buộc**; chuyển trạng thái sai bị chặn;
  phân quyền; bản nháp điều chỉnh phải có bộ điều kiện mới trình được; thông báo; GV nhận chuông khi lịch bận bị từ chối.
  `test_permissions.py` tự quét thêm các API mới (GV gọi API ghi → 403).
- `ruff check`, `ruff format --check`, `pnpm lint`, `pnpm build` đều qua.
- Thao tác thật trên Chrome (Playwright) với **3 tài khoản PHT THCS, Tổ trưởng THCS (GV21), HT** và giả lập điện thoại 390 px:

| Việc kiểm tra | Kết quả |
|---|---|
| PHT THCS xếp riêng THCS (TKB TH đang dùng làm nền), tạo bản nháp, mở trang sửa | Đạt (232 tiết, 0 đỏ) |
| Kéo-thả một tiết vào ô GV đó đang dạy lớp khác → ô đỏ, khung *Phát sinh vi phạm* | Đạt (khoảng 1,4 giây kể cả thao tác kéo) |
| Bấm vi phạm *GV … trùng giờ* → lưới chuyển sang GV đó, làm nổi 2 ô trùng | Đạt |
| *Hoàn tác* → hết ô đỏ | Đạt |
| Xem theo lớp / GV / phòng | Đạt |
| Khóa ô → ô 🔒 không kéo đi được; mở khóa | Đạt |
| Còn ô đỏ → hộp *Trình duyệt* báo lỗi, nút mờ; API trả 409 | Đạt |
| *Mời Tổ trưởng góp ý* → 3 Tổ trưởng THCS nhận thông báo | Đạt |
| Tổ trưởng: chuông có số → bấm → mở bản nháp; không có nút sửa, không kéo được; góp ý gắn vào ô; API đổi ô trả 403 | Đạt |
| PHT: chuông *Góp ý mới* → bấm 💬 ô → lưới nhảy tới ô → *Đánh dấu đã xử lý* | Đạt |
| PHT *Trình duyệt* → Chờ duyệt, hết kéo-thả | Đạt |
| HT: chuông *TKB THCS chờ duyệt* → *Trả lại* kèm lý do → Nháp | Đạt |
| PHT: chuông *bị trả lại* kèm lý do; trang hiện khung *HT đã trả lại bản này*; trình lại | Đạt |
| HT *Duyệt và ban hành* (số hiệu gợi ý `02/TKB-THCS`, ngày 14/12/2026) → Đã ban hành; lịch sử đủ 6 bước | Đạt |
| TKB `01/TKB-THCS` đang dùng tự chuyển *Hết hiệu lực*; trang Duyệt TKB có mục *Hết hiệu lực* | Đạt |
| Bản đã ban hành: đổi ô, khóa ô, xóa, trình lại đều bị 409; chỉ còn *Tạo bản nháp để điều chỉnh* | Đạt |
| GV có tiết (GV21) nhận chuông *Có TKB gốc mới (THCS)* | Đạt |
| Điện thoại: chạm tiết → *Chuyển tiết này…* → *Đặt vào đây* → ô đỏ + hoàn tác; chuông; không tràn ngang | Đạt |

Kiểm tra lại ngày 07/12/2026: `pytest` **314 passed**; lint, build qua; chạy lại kịch bản 3 tài khoản: cả 20 mục trên **Đạt**
(ban hành `03/TKB-THCS`, `02/TKB-THCS` tự hết hiệu lực). Thêm kịch bản theo hướng dẫn tự kiểm tra bên dưới, đều **Đạt**:
bước 5 (Chào cờ sang ô khác → ô đỏ), bước 6 (Toán 6A sang tiết 4 → 1 ô vàng, không ô đỏ), bước 18 (tạo bản nháp điều chỉnh, bản
đã ban hành giữ nguyên), bước 21 (GV nhận chuông lịch bận bị từ chối kèm ghi chú, không lộ lý do), bước 23 (Quản trị không có nút
duyệt / trả lại, API trả 403), bước 24 (nhật ký có đổi ô, mời góp ý, góp ý, trình, trả lại, ban hành, hết hiệu lực).

Trong lúc kiểm tra phát hiện và đã sửa: (1) tiết đã khóa / người chỉ xem bị thư viện kéo-thả gắn `aria-disabled` nên
không chạm chọn được (để mở khóa, góp ý) và trình đọc màn hình báo nút bị vô hiệu; (2) hộp thoại dùng chung (có từ GĐ1) chưa
có tên cho trình đọc màn hình — đã gắn tiêu đề vào hộp thoại; (3) nhãn *Bắt buộc* trong khung báo vi phạm bị méo trên điện thoại.

### 5. Hướng dẫn tự kiểm tra bước C

**Chuẩn bị.**

1. `.\scripts\stop.ps1` rồi `.\scripts\dev.ps1` (tự nâng CSDL lên migration `0005`, mở 3 cửa sổ: backend, worker, frontend).
2. Cần 3 tài khoản. Đăng nhập `admin` → **Tài khoản**: tạo (hoặc *Đặt lại mật khẩu* nếu đã có) một tài khoản **Hiệu trưởng**,
   một tài khoản **Phó Hiệu trưởng cấp THCS**, và tài khoản của **một GV tổ trưởng dạy THCS** (dữ liệu mẫu: GV21 Lý Phương Hằng
   hoặc GV24 Trần Hồng Phương — vai trò Tổ trưởng tự có vì GV là tổ trưởng trong danh mục).
3. Mở 3 cửa sổ trình duyệt riêng (ví dụ Chrome, Chrome ẩn danh, Edge) và đăng nhập mỗi cửa sổ một tài khoản (đổi mật khẩu tạm nếu được hỏi).

**Tiêu chí – đi hết quy trình duyệt bằng 3 tài khoản PHT, Tổ trưởng, HT.**

*PHT – tạo và sửa bản nháp*

4. **Xếp TKB** → Cấp: chỉ *THCS* → bộ *Mẫu theo quy định* → 1 phương án → *Kiểm tra trước* → *Bắt đầu xếp* → khi xong bấm
   *Tạo bản nháp từ phương án này* → trang bản nháp: trạng thái **Nháp**, dòng trên ghi *Đạt mọi điều kiện bắt buộc*.
5. **Ô đỏ:** ở lưới lớp 6A, kéo tiết **Chào cờ** (thứ 2, tiết 1) sang một ô khác rồi thả → ngay sau khi thả: khung đỏ
   *Đã chuyển … – Phát sinh vi phạm: Bắt buộc …* và ô liên quan **nền đỏ**. Ở khung **Vi phạm** phía dưới, bấm một dòng vi phạm →
   lưới nhảy tới ô đó (viền xanh). Bấm **Hoàn tác** → hết đỏ.
6. **Ô vàng:** kéo một tiết **Toán** hoặc **Ngữ văn** buổi sáng sang **tiết 4 hoặc 5** (bộ mẫu ưu tiên các môn này tiết 1–3) → khung
   vàng *Phát sinh vi phạm: Ưu tiên …*, ô **nền vàng**. Hoàn tác (hoặc giữ lại — ô vàng không chặn trình duyệt).
   Nếu ô đích trùng giờ GV đó dạy lớp khác thì sẽ có thêm ô đỏ: hoàn tác rồi chọn ô khác.
7. **Khóa ô:** chạm một tiết → *🔒 Khóa ô* → tiết hiện 🔒 nền xám; thử kéo tiết đó: không đi. Chạm lại → *Mở khóa ô*.
8. **Xem theo GV / phòng:** bấm *Giáo viên* hoặc *Phòng* phía trên lưới, chọn trong danh sách; kéo-thả cũng làm được ở các lưới này.
9. Bấm **Mời Tổ trưởng góp ý** → *Gửi lời mời* → dòng *Đã mời N Tổ trưởng góp ý*.

*Tổ trưởng – xem và góp ý*

10. Trong ≤ 1 phút (hoặc tải lại trang) chuông 🔔 có số đỏ → bấm chuông → *Mời góp ý bản nháp TKB THCS* → mở đúng bản nháp.
    Không có nút sửa / trình; không kéo được. Chạm một tiết → gõ góp ý → để dấu *Gắn vào ô đang chọn* → **Gửi góp ý**: góp ý hiện kèm
    dòng 💬 *6A · Thứ … · tiết …*, tiết đó có 💬 trên lưới.

*PHT – xử lý góp ý, trình duyệt*

11. Chuông *Góp ý mới về TKB …* → bấm → bấm dòng 💬 trong khung *Góp ý*: lưới nhảy tới ô → *Đánh dấu đã xử lý*.
12. Thử chặn: kéo Chào cờ đi chỗ khác (ô đỏ) → **Trình duyệt**: hộp thoại báo *Còn … vi phạm điều kiện bắt buộc*, nút *Trình duyệt* mờ
    → *Hủy* → *Hoàn tác*.
13. **Trình duyệt** → *Trình duyệt*: trạng thái **Chờ duyệt**, khung *Đang chờ Hiệu trưởng duyệt*, không kéo-thả được nữa.

*HT – trả lại*

14. Chuông *TKB THCS chờ duyệt* → mở → **Trả lại** → nhập lý do → *Trả lại*: trạng thái về **Nháp**.

*PHT – sửa theo lý do, trình lại*

15. Chuông *TKB THCS bị trả lại* (thông báo có lý do) → trang hiện khung *HT đã trả lại bản này – Lý do: …* → sửa nếu cần → **Trình duyệt** lại.

*HT – duyệt và ban hành*

16. Mở bản chờ duyệt → **Duyệt và ban hành**: số hiệu đã điền sẵn (ví dụ `03/TKB-THCS`), ngày áp dụng dd/mm/yyyy → *Duyệt và ban hành* →
    khung xanh **Đã ban hành** (số hiệu, ngày áp dụng, người duyệt). Khung *Lịch sử* đủ: Tạo bản nháp → Mời góp ý → Trình → Trả lại (kèm lý do)
    → Trình → Duyệt và ban hành.
17. Menu **Duyệt TKB**: mục *Đang ban hành* có bản mới; mục *Hết hiệu lực* có TKB THCS trước đó (tự chuyển). **Tra cứu TKB** hiện TKB mới.

**Không sửa được TKB đã ban hành.**

18. PHT mở bản vừa ban hành: không còn kéo-thả, khóa ô, xóa; chỉ có **Tạo bản nháp để điều chỉnh** (bấm thử → ra bản nháp mới, bản đã ban hành giữ nguyên).
19. Kiểm tra API bằng test:
    ```powershell
    cd backend
    uv run pytest tests/test_timetable_workflow.py -v
    cd ..
    ```
    15 test *PASSED*, trong đó `test_khong_sua_duoc_tkb_da_ban_hanh`, `test_khong_trinh_duoc_khi_con_vi_pham_bat_buoc`,
    `test_khong_ban_hanh_duoc_khi_con_vi_pham_bat_buoc`, `test_chuyen_trang_thai_khong_hop_le`.

**Khác.**

20. Đăng nhập một GV có tiết THCS: chuông có *Có TKB gốc mới (THCS)* → bấm mở *TKB của tôi*.
21. GV đăng ký lịch bận, PHT *Từ chối* (hoặc *Duyệt*) → GV nhận chuông *Lịch bận của bạn bị từ chối* kèm ghi chú của PHT (không ghi lý do bận).
22. Điện thoại: mở bản nháp, chạm tiết → *Chuyển tiết này…* → các ô có viền xanh *Đặt vào đây* / *Đổi chỗ* → chạm một ô → khung kết quả và *Hoàn tác*.
23. Đăng nhập `admin`: mở bản chờ duyệt — không có nút *Duyệt và ban hành* / *Trả lại* (Quản trị không có thẩm quyền ban hành).
24. **Nhật ký**: *TKB gốc – Đổi ô / Mời góp ý / Góp ý / Trình duyệt / Trả lại / Ban hành / Hết hiệu lực*.

### 6. Còn lại sau bước C

- Bước D: TKB tuần (worker tự tạo lúc 8h thứ Sáu, chuông khi công bố TKB tuần), in, xuất file.
- Bước D thêm (thống nhất 07/12/2026): **GV đề nghị đổi giờ** khi bị trùng lịch. GV tạo bản nháp đổi giờ cho **tuần cụ thể**
  (đã tự trao đổi với GV khác), lưu nháp, gửi thẳng PHT cấp đó duyệt; GV bị đổi tiết chỉ nhận chuông, **không phải bấm xác nhận**.
  PHT duyệt thì áp vào **TKB tuần** của tuần đó, TKB gốc giữ nguyên; trả lại thì kèm lý do.
- Ban hành: TKB cũ **hết hiệu lực ngay lúc HT duyệt**, không đợi tới ngày áp dụng; ngày áp dụng được lưu và hiển thị. TKB tuần
  ở bước D sẽ dựa vào ngày áp dụng để lấy đúng TKB gốc cho từng tuần.
- Vi phạm ưu tiên dính tới nhiều tiết (hơn 4 tiết, ví dụ "GV có ít nhất 1 buổi nghỉ") không tô vàng cả loạt ô cho đỡ rối; chỉ hiện trong
  danh sách, bấm vào thì lưới làm nổi các ô đó.
- Lưới theo GV của **GV dạy hai cấp** chỉ hiện tiết của cấp đang sửa; tiết ở cấp kia (TKB đang ban hành) không hiện trên lưới nhưng vẫn
  được tính khi chấm trùng giờ.
- Chưa có nút PHT *rút lại* bản đã trình: muốn sửa thì HT trả lại.
- Ở màn hình 1366 px, thanh menu của PHT dài (thêm mục *Duyệt TKB* và chuông) nên phải cuộn ngang mới thấy mục cuối; màn hình nhỏ hơn dùng nút *Menu*.
- Kịch bản thao tác trình duyệt (Playwright) vẫn nằm ngoài repo.
- CSDL phát triển sau khi kiểm thử: `01/TKB-THCS` (nhập từ Excel) đã **Hết hiệu lực**, `02/TKB-THCS` (do kịch bản kiểm thử ban hành) đang
  ban hành; còn các lượt xếp và bản nháp thử. Muốn trở lại dữ liệu ban đầu: `.\scripts\reset-db.ps1` rồi nạp lại dữ liệu mẫu (mục 5 của van-hanh.md).

## Bước D – TKB tuần, đổi giờ, in và xuất vnEdu

### 1. Đã làm

| Hạng mục | Nội dung |
|---|---|
| Tạo TKB tuần | **8h sáng thứ Sáu** worker tự tạo TKB tuần sau cho từng cấp còn thiếu (bản *Nháp*) và báo chuông PHT cấp đó; PHT cũng bấm *Tạo TKB tuần* được cho bất kỳ tuần chưa qua nào. Cách tạo: (1) chép **TKB gốc áp dụng từng ngày** (TKB mới áp dụng từ giữa tuần thì các ngày sau lấy TKB mới); (2) lớp tham gia **sự kiện**: tiết trong giờ sự kiện thành *Nghỉ*; (3) áp các **đề nghị đổi giờ đã duyệt** của tuần; (4) chấm cả tuần theo **bộ điều kiện** (kể cả **lịch bận đã duyệt theo ngày** của tuần đó): tiết nào vi phạm điều kiện bắt buộc (vd GV đi công tác) thì thử **đổi tiết trong tuần** — sang ô trống hoặc đổi chỗ với tiết khác của cùng lớp, không sinh vi phạm bắt buộc mới, ưu tiên cùng ngày, gần nhất; không đổi được thì đánh dấu **Cần dạy thay**. **Chỉ các tiết bị ảnh hưởng thay đổi.** Không có điều kiện viết cứng: "bị ảnh hưởng" và "đổi được" do các plugin điều kiện quyết định (loại *đủ số tiết/tuần* tự khai báo không chấm trên TKB tuần). |
| Trang TKB tuần | `/tkb-tuan`: chọn cấp, chuyển tuần (*‹ Tuần trước / Tuần sau ›*). Trạng thái *Chưa tạo* (xem trước TKB gốc) / *Nháp* / *Đã chốt*; TKB gốc áp dụng; tóm tắt lúc tạo (số tiết tự đổi, cần dạy thay, nghỉ do sự kiện, đề nghị đổi giờ đã áp). Bảng **Thay đổi so với TKB gốc (N)**: bấm một dòng thì lưới nhảy tới ô. Lưới xem theo lớp / GV / phòng, tiêu đề cột có ngày (*Thứ 2 14/12*), nhãn màu *Đổi tiết, Dạy thay, Cần dạy thay, Dạy bù, Nghỉ*; ô đỏ/vàng và khung *Vi phạm* như bước C. |
| PHT sửa TKB tuần | **Kéo-thả** đổi tiết (thả vào ô có tiết thì hai tiết đổi chỗ) kèm *Hoàn tác*; trên điện thoại chạm tiết → *Chuyển tiết này…*. **Dạy thay / đổi phòng…** (danh sách GV ghi rõ GV nào đang có tiết giờ đó). **Cho nghỉ / Bỏ nghỉ.** **+ Thêm tiết dạy bù** vào ô trống của lớp; xóa tiết dạy bù. *Tạo lại bản nháp* (mất sửa tay; đề nghị đã duyệt được áp lại). Ngày đã qua không sửa được. Sửa TKB tuần **không bao giờ đụng TKB gốc**. |
| Chốt và công bố | Hộp thoại nhắc số tiết còn cần dạy thay, vi phạm bắt buộc, đề nghị chờ duyệt (vẫn chốt được). Chốt xong: GV có tiết trong tuần nhận chuông *TKB tuần … đã chốt* kèm số tiết thay đổi của mình. Sửa sau khi chốt: GV liên quan (trước và sau khi sửa) và GVCN lớp đó nhận chuông *TKB tuần … có thay đổi*. Đã chốt thì không tạo lại được (chỉ sửa từng tiết). |
| Hiển thị TKB tuần | *TKB của tôi*, *Tra cứu TKB*, **link lớp / QR** có thanh chuyển tuần. Tuần **đã chốt** hiện TKB tuần: nhãn thay đổi trên từng tiết, dòng *Tuần này có N tiết thay đổi…*, tiêu đề ngày có ngày tháng (*Thứ 3 (15/12)*), bản in ghi tuần. Tuần chưa chốt hiện TKB gốc áp dụng từng ngày; **bản nháp không hiện** cho GV, HS, PH. GV vắng có người dạy thay thấy tiết gạch ngang *Vắng – … dạy thay*. |
| Lý do vắng riêng tư | TKB tuần, danh sách thay đổi, thông báo, file xuất **không chứa lý do vắng cá nhân**; chỉ ghi *Đổi tiết trong tuần (GV bận)*, *Cần dạy thay*, hoặc tên sự kiện của trường. |
| GV đề nghị đổi giờ | `/doi-gio`: GV chọn tuần (tuần này và 3 tuần tới) và cấp → *Lập đề nghị* → lưới TKB của tuần đó (TKB tuần nếu đã có, không thì TKB gốc + sự kiện + các đề nghị đã duyệt khác). GV **kéo tiết của mình** sang ô khác của cùng lớp; thả vào tiết của GV khác thì hai tiết đổi chỗ. Mỗi lần kéo lưu ngay, *Hoàn tác lần đổi gần nhất*; ô đỏ/vàng như PHT. **Không gửi được nếu sinh vi phạm bắt buộc mới.** *Gửi PHT duyệt* → PHT cấp đó nhận chuông; **GV bị đổi tiết chỉ nhận chuông, không phải bấm xác nhận**. PHT *Duyệt* → áp ngay vào TKB tuần (nếu tuần đã tạo; chưa tạo thì áp khi tạo); *Trả lại* kèm lý do → GV sửa rồi gửi lại. Mỗi GV mỗi tuần một đề nghị đang mở. TKB gốc giữ nguyên. |
| In TKB | `/in-tkb`: in **toàn trường** (một bảng thứ × tiết × lớp), **từng lớp**, **từng GV** (tiết vắng ghi *Vắng*); khổ **A4 / A3 ngang**; chọn tuần (tuần đã chốt in TKB tuần, chưa chốt in TKB gốc); PHT in thử được bản nháp. *In / Lưu PDF* mở hộp thoại in của trình duyệt (chọn *Lưu dưới dạng PDF*). Trang *TKB của tôi* và trang lớp vẫn có nút *In TKB* như GĐ1. |
| Xuất Excel cho vnEdu | `/xuat-vnedu`: chọn tuần, cấp, cấu hình → **Thử xuất** (20 dòng đầu, tổng số dòng, cảnh báo nếu tuần chưa chốt hoặc có mã chưa đổi) → **Tải file Excel**. Cấu hình lưu trong CSDL, **sửa được hết, không phải sửa mã**: tên sheet, có dòng tiêu đề, có xuất tiết nghỉ, **định dạng thứ** (2…7 / Thứ Hai / T2), **định dạng tiết** (trong buổi / trong ngày / Sáng 1), **định dạng ngày**, **cột** (17 trường dữ liệu; thêm, xóa, đổi tên, đổi thứ tự), **bảng đổi mã lớp, mã GV, mã môn** sang mã vnEdu. Nhiều cấu hình, đặt một cấu hình mặc định. **Tải mẫu cấu hình**: file Excel chứa cấu hình hiện tại, danh sách trường, danh sách lớp/GV/môn để điền mã vnEdu → sửa → *Tải cấu hình lên* (sai thì báo đúng sheet, dòng). |
| Nhật ký | audit_log: tạo / tạo lại TKB tuần, đổi tiết, dạy thay, cho nghỉ, dạy bù, chốt; tạo, đổi, hoàn tác, gửi, duyệt, trả lại, xóa đề nghị đổi giờ; thêm, sửa, đặt mặc định, xóa cấu hình xuất. |

### 2. Phân quyền

| Vai trò | TKB tuần | Đề nghị đổi giờ | In TKB | Xuất vnEdu |
|---|---|---|---|---|
| Phó HT (theo cấp) | Xem hai cấp (cả bản nháp); tạo, sửa, chốt **cấp mình** | Xem; duyệt / trả lại đề nghị **cấp mình** | Mọi kiểu in; in thử bản nháp cấp mình | Sửa cấu hình, xuất |
| Hiệu trưởng | Xem hai cấp (cả bản nháp); không sửa, không chốt | Xem | Mọi kiểu in (bản đã chốt / TKB gốc) | Sửa cấu hình, xuất |
| Quản trị | Như PHT cả hai cấp | Như PHT cả hai cấp | Như PHT | Sửa cấu hình, xuất |
| Tổ trưởng, GV | Chỉ xem TKB tuần **đã chốt** (*TKB của tôi*, *Tra cứu TKB*) | GV lập, sửa, gửi đề nghị **của mình**; GV có tiết bị đổi xem được đề nghị đó | In TKB của mình (*TKB của tôi*) | Không |
| HS, PH (không đăng nhập) | Link lớp / QR: TKB tuần đã chốt | – | In từ trang lớp | – |

Mọi quyền kiểm tra ở backend; `test_permissions.py` tự quét các API mới (GV gọi API ghi của PHT → 403; API chỉ dành cho quản lý → 403).

### 3. Màn hình và API mới

| Đường dẫn | Màn hình | Ai dùng |
|---|---|---|
| `/tkb-tuan?cap=&tuan=` | TKB tuần: tạo, xem thay đổi, sửa, chốt | PHT, HT (xem), Quản trị |
| `/doi-gio`, `/doi-gio/<mã>` | Đổi giờ: lập đề nghị, kéo tiết, gửi; PHT duyệt / trả lại | GV, PHT, HT (xem), Quản trị |
| `/in-tkb` | In TKB toàn trường / lớp / GV, A4/A3 | PHT, HT, Quản trị |
| `/xuat-vnedu` | Thử xuất, tải Excel, cấu hình ánh xạ | PHT, HT, Quản trị |
| `/tkb/cua-toi`, `/tkb`, `/lop/<link>` | Thêm thanh chuyển tuần (`?tuan=`), hiện TKB tuần đã chốt | Mọi người |

API (kiểm tra quyền ở backend):
TKB tuần — `GET /api/school-years/{y}/weekly?level=&week=`, `GET /api/school-years/{y}/weekly/list`, `POST /api/school-years/{y}/weekly/generate`,
`POST /api/weekly-timetables/{id}/moves` (đổi tiết, trả về lệnh hoàn tác), `PATCH /api/weekly-timetables/{id}/entries/{e}` (dạy thay, phòng, nghỉ),
`POST /api/weekly-timetables/{id}/entries` (dạy bù), `DELETE /api/weekly-timetables/{id}/entries/{e}`, `POST /api/weekly-timetables/{id}/publish`.
Đổi giờ — `GET|POST /api/school-years/{y}/swap-requests`, `GET|PUT|DELETE /api/swap-requests/{id}`, `POST /api/swap-requests/{id}/ops | undo | submit | approve | return`.
In, xuất — `GET /api/school-years/{y}/print-data?level=&week=&draft=`, `GET /api/export-profiles/meta`, `GET|POST /api/export-profiles`,
`PUT|DELETE /api/export-profiles/{id}`, `POST /api/export-profiles/{id}/default`, `GET /api/school-years/{y}/export-profiles/{id}/config.xlsx` (tải mẫu cấu hình),
`POST /api/export-profiles/{id}/config` (tải cấu hình lên), `POST /api/school-years/{y}/export/preview` (thử xuất), `GET /api/school-years/{y}/export/vnedu.xlsx`.
Xem TKB — `GET /api/timetable/me | classes/{id} | teachers/{id} | rooms/{id}` và `GET /api/public/lop/{slug}` nhận thêm `week=`.

### 4. Kết quả kiểm tra bước D

Kiểm tra ngày 07/12/2026 trên máy phát triển:

- Test tự động backend: `uv run pytest` → **389 passed** (khoảng 6 phút). Mới: `test_weekly.py` (12 test): chưa tạo thì xem trước TKB gốc;
  không ai báo bận thì giữ nguyên; **GV bận một buổi chỉ đổi đúng các tiết bị ảnh hưởng**; GV bận cả tuần thì *Cần dạy thay*; sự kiện cho lớp
  nghỉ đúng giờ; tuần đã qua và quyền tạo; PHT đổi tiết, dạy thay, cho nghỉ, dạy bù (có nhật ký, **TKB gốc không đổi**); **chốt thì GV nhận
  chuông**, GV và trang lớp thấy TKB tuần; GV vắng thấy *Vắng*; **lý do vắng không lộ**; **tự tạo lúc 8h sáng thứ Sáu**, tắt được bằng cấu hình.
  `test_swap_requests.py` (7 test): GV đổi tiết của mình và hoàn tác; không gửi được khi sinh vi phạm bắt buộc; gửi thì PHT và GV liên quan nhận
  chuông; trả lại kèm lý do rồi gửi lại; duyệt trước khi tạo TKB tuần thì áp khi tạo; duyệt khi đã chốt thì áp ngay, chỉ báo đúng người; tài khoản
  không gắn GV không tạo được. `test_export.py` (8 test): cấu hình mặc định và thử xuất; cột, định dạng, đổi mã; cấu hình sai báo lỗi rõ; tải mẫu
  cấu hình, sửa, tải lên; file sai mẫu; mặc định và xóa cấu hình; quyền xuất và in; dữ liệu in toàn trường / lớp / GV.
- `ruff check`, `ruff format --check`, `pnpm lint`, `pnpm build` đều qua.
- Thử tự tạo trên CSDL phát triển (chạy rồi hoàn tác): 07:59 thứ Sáu 11/12 chưa tạo; **08:00** tạo TKB tuần TH 14/12 (426 tiết), PHT TH nhận
  chuông *"TKB tuần 14/12 – 19/12/2026 (TH) đã được tạo tự động"*; THCS đã có nên bỏ qua; chạy lại lúc 08:01 không tạo trùng.
- Thao tác thật trên Chrome (Playwright) với tài khoản **PHT THCS, GV21 (Lý Phương Hằng)**, trang lớp công khai và điện thoại 390 px,
  tuần 14/12 – 19/12/2026:

| Việc kiểm tra | Kết quả |
|---|---|
| GV21 có lịch bận đã duyệt; PHT bấm *Tạo TKB tuần* THCS → bản Nháp: 1 tiết tự đổi (7A Ngữ văn thứ Sáu → thứ Hai, vì GV21 đi sự kiện sáng thứ Sáu), 10 tiết 6A, 6B nghỉ do sự kiện *Hội khỏe Phù Đổng*; các tiết khác giữ nguyên | Đạt |
| Kéo-thả đổi chỗ hai tiết 6A → *Đã chuyển tiết (đổi chỗ hai tiết)*; *Hoàn tác* về như cũ | Đạt |
| *Dạy thay / đổi phòng…* → chọn GV khác → nhãn *Dạy thay* | Đạt |
| *+ Thêm tiết dạy bù* vào ô trống 6A thứ Hai → nhãn *Dạy bù*, có trong bảng thay đổi | Đạt |
| *Chốt và công bố* → *Đã chốt*, GV nhận thông báo | Đạt |
| GV21: chuông *TKB tuần … (THCS) đã chốt* → *TKB của tôi* tuần đó có nhãn thay đổi, chuyển tuần được | Đạt |
| Link lớp 6A trên điện thoại (không đăng nhập) hiện TKB tuần đã chốt, dòng *Tuần này có N tiết thay đổi* | Đạt |
| GV21 lập đề nghị đổi giờ, kéo tiết của mình sang ô của GV khác (kiểm tra đúng hai ô được đổi), không sinh vi phạm bắt buộc, *Gửi PHT duyệt* | Đạt |
| PHT: chuông → *Duyệt* → TKB tuần đã chốt cập nhật ngay; GV21 nhận chuông *đã duyệt* | Đạt |
| *Thử xuất* → đổi *Định dạng thứ* sang *T2 … T7* → *Lưu cấu hình* → *Tải file Excel*: 223 dòng, đúng cột | Đạt |
| *Tải mẫu cấu hình* → ghi mã vnEdu `VNEDU-6A` cho lớp 6A → *Tải cấu hình lên* → *Thử xuất* dùng mã mới | Đạt |
| In TKB toàn trường THCS khổ A3, TKB GV21 khổ A4 ra PDF; in từng lớp | Đạt |
| Điện thoại: *TKB của tôi* theo ngày, tiêu đề *Thứ 3 (15/12)* | Đạt |
| Không có lỗi trong console trình duyệt | Đạt |

Chạy lại kịch bản bổ sung bước C (kéo-thả trên bản nháp, ô đỏ/vàng, Quản trị không duyệt được, nhật ký): cả 6 mục **Đạt** sau khi sửa
cách nhận ô thả của lưới kéo-thả (dùng chung cho bản nháp TKB gốc, TKB tuần và đề nghị đổi giờ).

Trong lúc kiểm tra phát hiện và đã sửa: (1) duyệt đề nghị đổi giờ báo chuông cho **mọi GV** của tuần thay vì chỉ GV có tiết bị đổi; duyệt
đề nghị nay cũng ghi nhật ký cho TKB tuần; (2) thả tiết khi lưới rộng hơn màn hình đôi khi rơi vào ô bên cạnh — lưới giờ nhận ô **dưới con trỏ**;
(3) worker tự tạo TKB tuần: cấp này lỗi không làm hỏng cấp kia (mỗi cấp một điểm lưu, ghi log lỗi).

### 5. Hướng dẫn tự kiểm tra bước D

**Chuẩn bị.**

1. `.\scripts\stop.ps1` rồi `.\scripts\dev.ps1` (tự nâng CSDL lên migration `0006`; mở 3 cửa sổ: backend, worker, frontend).
2. Dùng lại 3 tài khoản của bước C: **PHT THCS**, **HT** và **GV21 Lý Phương Hằng** (GV dạy THCS). Mở 3 cửa sổ trình duyệt riêng, mỗi cửa sổ
   một tài khoản. Cần TKB THCS đã ban hành (có từ bước C).
3. Tạo lịch bận để thấy hệ thống tự đổi tiết: **PHT** → menu **Lịch bận GV** → **+ Nhập hộ GV** → Giáo viên: *Lý Phương Hằng*; Loại: *Công tác,
   họp, tập huấn*; chọn **Ngày cụ thể**; buổi **Sáng**; Từ ngày **17/12/2026** (Đến ngày để trống = cùng ngày); Mức **Bắt buộc**; Lý do
   *Họp cụm chuyên môn* → *Lưu* (PHT nhập hộ thì coi như đã duyệt). Sáng thứ Năm 17/12 GV21 có 4 tiết (Ngữ văn 7A, 6B, 6A; HĐTN 6A).

**Tiêu chí – tạo và chốt được TKB tuần.**

4. **PHT** → menu **TKB tuần** → bấm **THCS** → *Tuần sau ›* tới **Tuần 14/12 – 19/12/2026**: trạng thái *Chưa tạo*, lưới là TKB gốc.
5. Bấm **Tạo TKB tuần** → trạng thái **Nháp**, dòng *"Tạo bởi … : N tiết tự đổi, N tiết cần dạy thay, 10 tiết nghỉ do sự kiện"*.
   Bảng **Thay đổi so với TKB gốc**: các tiết sáng thứ Năm của GV21 đã chuyển sang ô khác của cùng lớp (nhãn *Đổi tiết*, ghi
   *từ thứ Năm tiết …*), tiết bị đổi chỗ với chúng cũng có nhãn *Đổi tiết*; tiết nào không đổi được thì *Cần dạy thay*; các tiết sáng
   thứ Sáu của 6A, 6B *Nghỉ* (sự kiện mẫu). Ngoài các tiết đó, TKB giữ nguyên như TKB gốc. (Thử trên dữ liệu mẫu ngày 07/12/2026:
   5 tiết tự đổi, 0 cần dạy thay, 10 nghỉ do sự kiện.)
6. Phía trên lưới chọn **Giáo viên** → *Lý Phương Hằng*: sáng thứ Năm không còn tiết (trừ tiết *Cần dạy thay*, nếu có). Bấm một dòng trong
   bảng thay đổi → lưới nhảy tới ô đó.
7. **Lý do riêng tư:** trên trang này, chữ *Họp cụm chuyên môn* **không** xuất hiện ở bảng thay đổi hay trên lưới (chỉ *GV bận*).
8. **Sửa:** chọn **Lớp** → 6A. Kéo một tiết sang ô có tiết khác → *Đã chuyển tiết (đổi chỗ hai tiết)* → **Hoàn tác**.
   Chạm một tiết → **Dạy thay / đổi phòng…** → chọn GV khác → *Lưu* → nhãn *Dạy thay*.
   **+ Thêm tiết dạy bù** → Lớp 6A, chọn thứ, tiết trống, môn, GV → *Thêm tiết* → ô nền vàng nhãn *Dạy bù*.
   Chạm một tiết → **Cho nghỉ** → tiết gạch ngang; **Bỏ nghỉ** để trả lại.
9. **Chốt và công bố** → hộp thoại → *Chốt và công bố* → khung xanh *"Đã chốt và công bố TKB tuần. N GV nhận thông báo trong app."*,
   trạng thái **Đã chốt**. Nút *Tạo lại bản nháp* không còn.
10. **GV21**: tải lại trang (hoặc đợi ≤ 1 phút) → chuông có số → *TKB tuần 14/12 – 19/12/2026 (THCS) đã chốt* → mở **TKB của tôi** đúng tuần
    đó: các tiết có nhãn màu, dòng *Tuần này có N tiết thay đổi*. Bấm *‹ Tuần trước*: tuần này (07/12) hiện TKB gốc, không có nhãn.
11. **Link lớp / QR:** **Quản trị** → **Link lớp** → mở link lớp 6A trong cửa sổ ẩn danh (hoặc quét QR bằng điện thoại khi chạy `dev.ps1 -Lan`)
    → *Tuần sau ›* → TKB tuần đã chốt của 6A, có nhãn thay đổi; không thấy lý do vắng.
12. **Sửa sau khi chốt:** PHT đổi GV dạy thay ở một tiết → GV liên quan nhận chuông *TKB tuần … có thay đổi*.
13. **TKB gốc không đổi:** menu **Duyệt TKB** → mở TKB THCS đang ban hành: không có thay đổi nào ở trên. **Tra cứu TKB** → tuần 21/12 vẫn là TKB gốc.

**Tự tạo lúc 8h sáng thứ Sáu.**

14. Để cửa sổ worker chạy tới **sau 8h sáng thứ Sáu 11/12/2026**: PHT TH nhận chuông *TKB tuần 14/12 – 19/12/2026 (TH) đã được tạo tự động*;
    trang TKB tuần (TH) có bản Nháp ghi *Hệ thống tự tạo*. THCS đã tạo tay ở bước 5 nên bỏ qua. Không đợi được thì chạy test:
    ```powershell
    cd backend
    uv run pytest tests/test_weekly.py -v
    cd ..
    ```
    12 test *PASSED*, trong đó `test_tu_tao_luc_8h_sang_thu_sau` (7:59 chưa tạo, 8:00 tạo, chạy lại không tạo trùng) và
    `test_tu_tao_tat_duoc_bang_cau_hinh`.

**GV đề nghị đổi giờ.**

15. **GV21** → menu **Đổi giờ** → Tuần: *14/12 – 19/12/2026 (tuần sau)*, Cấp: *THCS* → **Lập đề nghị**. Chọn **Lớp** → một lớp GV21 dạy → kéo
    một tiết **của GV21** vào ô có tiết của GV khác (cùng lớp, khác ngày) → *Đã đổi: …*. Nếu có ô đỏ (GV kia trùng giờ) → **Hoàn tác lần đổi gần
    nhất** → thử ô khác. Kéo tiết của GV khác thì không được.
16. Ghi chú *"Đã trao đổi với cô …"* → **Gửi PHT duyệt** → trạng thái *Chờ PHT duyệt*. GV bị đổi tiết nhận chuông *"… đề nghị đổi giờ với bạn"*,
    không phải bấm gì.
17. **PHT**: chuông *"Lý Phương Hằng đề nghị đổi giờ tuần …"* → **Duyệt** → *Đã duyệt và cập nhật vào TKB tuần*. Trang TKB tuần: hai tiết có
    nhãn *Đổi tiết*; GV21 nhận chuông *Đề nghị đổi giờ … đã được duyệt*.
18. Thử trả lại: GV21 lập đề nghị cho tuần 21/12 → gửi → PHT **Trả lại** kèm lý do → GV21 nhận chuông kèm lý do, sửa và gửi lại được.

**Tiêu chí – xuất được file Excel theo cấu hình ánh xạ.**

19. **PHT** → menu **Xuất vnEdu** → tuần 14/12 – 19/12/2026, Cấp *THCS* → **Thử xuất**: bảng 20 dòng đầu, dòng *"Tuần …: N dòng"*.
    (Tuần chưa chốt thì có cảnh báo vàng *"… chưa chốt: đang xuất bản nháp"*.)
20. Phần **Cấu hình**: *Định dạng thứ* → *Viết tắt: T2 … T7*; đổi tên một cột; đổi thứ tự bằng ↑ ↓; ✕ xóa một cột, *+ Thêm cột* → **Lưu cấu hình**
    → **Thử xuất**: bảng theo cấu hình mới → **Tải file Excel** → mở bằng Excel: đúng tên cột, thứ tự cột, cột Thứ ghi T2…T7.
21. **Tải mẫu cấu hình** → mở file: sheet *Cấu hình*, *Cột*, *Danh sách trường*, *Mã lớp*, *Mã GV*, *Mã môn*. Ở sheet *Mã lớp* ghi mã vnEdu cho
    6A (vd `VNEDU-6A`) → lưu file → **Tải cấu hình lên** → **Thử xuất**: lớp 6A ra `VNEDU-6A`.
22. Thử file sai: ở sheet *Cột* sửa tên trường thành `ma_sai` → tải lên → báo *"Sheet «Cột», dòng …: trường «ma_sai» không có"*, cấu hình không đổi.
23. **Lưu thành cấu hình mới** (đặt tên) → **Đặt làm mặc định** → **Xóa cấu hình** (cấu hình cuối cùng không xóa được).

**In TKB.**

24. **PHT** → menu **In TKB** → Cấp *THCS*, In theo *Toàn trường*, Khổ giấy *A3 ngang*, tuần 14/12 → **In / Lưu PDF** → máy in *Lưu dưới dạng PDF*
    (hoặc *Microsoft Print to PDF*) → PDF một bảng thứ × tiết × các lớp. Đổi *In theo* → *Giáo viên* → Lý Phương Hằng, khổ *A4* → in: tiết vắng ghi
    *Vắng*. *In theo* → *Lớp*: mỗi lớp một trang.

**Khác.**

25. **Điện thoại** (hoặc thu nhỏ cửa sổ): GV21 → *TKB của tôi* → *Theo ngày* → *T3*: tiêu đề *Thứ 3 (15/12)*; thanh *‹ ›* chuyển tuần.
26. **HT** mở **TKB tuần**: xem được cả bản nháp, không có nút *Tạo TKB tuần* / *Chốt và công bố*. **GV** gõ thẳng `/tkb-tuan`, `/xuat-vnedu`:
    báo không có quyền.
27. **Nhật ký** (Quản trị): *TKB tuần – Tạo TKB tuần / Đổi ô / Cập nhật / Chốt*, *Đề nghị đổi giờ – …*, *Cấu hình xuất vnEdu – …*.
28. Test riêng bước D:
    ```powershell
    cd backend
    uv run pytest tests/test_weekly.py tests/test_swap_requests.py tests/test_export.py -v
    cd ..
    ```
    27 test *PASSED*.

### 6. Còn lại sau bước D

- **Chưa có mẫu vnEdu thật**: cấu hình mặc định là phỏng đoán (*"Mẫu mặc định (chờ mẫu vnEdu thật)"*). Khi có file mẫu, chỉnh ở trang
  *Xuất vnEdu* hoặc qua *Tải mẫu cấu hình*; nếu vnEdu cần dạng file khác hẳn (nhiều sheet, ô gộp, bảng dạng lưới) thì báo lại để bổ sung.
- **In ra PDF dùng hộp thoại in của trình duyệt** (*Lưu dưới dạng PDF*), không sinh file PDF trên máy chủ. Trên điện thoại một số trình duyệt
  không chọn được khổ A3.
- Tự đổi tiết khi GV bận chỉ đổi **trong cùng lớp, trong tuần**; không tự tìm GV dạy thay (để PHT chọn, danh sách GV có đánh dấu ai đang có
  tiết). Gợi ý/hỏi ý GV dạy thay theo thứ hạng là phần **biến động ngày** (giai đoạn sau, mục 5 kế hoạch).
- Đề nghị đổi giờ chỉ đổi tiết **trong cùng lớp** (kéo tiết của mình); chưa có đổi tiết giữa hai lớp khác nhau.
- Chuông chỉ trong app (không email/SMS, không thông báo đẩy khi đóng ứng dụng).
- Worker phải chạy thì mới tự tạo lúc 8h thứ Sáu; worker chưa có trong Docker Compose (thêm khi làm phần triển khai).
- Kịch bản thao tác trình duyệt (Playwright) vẫn nằm ngoài repo.
- CSDL phát triển: dữ liệu do kịch bản kiểm thử bước D tạo (TKB tuần, đề nghị đổi giờ, lịch bận thử của GV21, các thông báo TKB tuần /
  đổi giờ) **đã được dọn** và cấu hình xuất vnEdu đã đặt lại về mặc định, để bạn tự kiểm tra từ đầu. Nhật ký vẫn giữ các dòng của lần
  kiểm thử. TKB THCS đang ban hành là `03/TKB-THCS` (từ bước C).

## Tổng kết Giai đoạn 2

Tiêu chí nghiệm thu (theo yêu cầu giao GĐ2), kiểm tra lần cuối ngày 07/12/2026:

| # | Tiêu chí | Kết quả | Bằng chứng |
|---|---|---|---|
| 1 | Với dữ liệu mẫu, bộ xếp ra TKB đạt 100% điều kiện bắt buộc trong ≤ 5 phút | **Đạt** | Bước B: 11–14 giây, 3 phương án 100% bắt buộc; `test_solver_sample.py` |
| 2 | Test tự động kiểm tra lại từng điều kiện bắt buộc trên kết quả (không chỉ tin solver), kể cả trùng giờ thực GV dạy hai cấp | **Đạt** | Bộ kiểm tra độc lập trong test; `test_gv_hai_cap_khong_trung_gio_dong_ho_du_khac_so_tiet` |
| 3 | Thêm "Thầy X không dạy sáng thứ Hai" qua giao diện → kết quả tuân theo; tắt → kết quả thay đổi tương ứng | **Đạt** | Bước B (giao diện: 0 tiết → lại 3 tiết); `test_them_va_tat_khong_day_sang_thu_hai` |
| 4 | Nhập 2 điều kiện mâu thuẫn → cảnh báo trước khi chạy; dữ liệu không khả thi → nói rõ vì sao | **Đạt** | Bước B: *Kiểm tra trước* báo lỗi, gợi ý, khóa nút xếp; *"có 16 tiết nhưng chỉ còn 5 ô…"* |
| 5 | Khóa 10 ô rồi xếp lại, 10 ô đó không đổi | **Đạt** | Bước B: 10/10 ô giữ nguyên ở mọi phương án |
| 6 | Báo cáo sau khi chạy: từng điều kiện ưu tiên đạt bao nhiêu % | **Đạt** | Bước B: thẻ phương án và khung *Điều kiện ưu tiên* |
| 7 | Đi hết quy trình duyệt bằng 3 tài khoản PHT, Tổ trưởng, HT | **Đạt** | Bước C: 20 mục, kiểm tra lại 07/12/2026 |
| 8 | Tạo và chốt được TKB tuần; xuất được file Excel theo cấu hình ánh xạ | **Đạt** | Bước D: mục 4 ở trên (tạo, sửa, chốt, chuông, xuất Excel theo cấu hình, đổi mã) |

Các yêu cầu chức năng (1)–(8) của GĐ2 và phần bổ sung *GV đề nghị đổi giờ* (thống nhất 07/12/2026) đều đã làm; phần còn dở và giới hạn
ghi ở mục *Còn lại* của từng bước. Toàn bộ test backend: **389 passed** (khoảng 6 phút).

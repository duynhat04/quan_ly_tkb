# Hướng dẫn vận hành – môi trường phát triển

Tài liệu cho người cài đặt và chạy hệ thống TKB trên máy Windows 11 để phát triển, thử nghiệm.
Mọi lệnh chạy trong **PowerShell**, tại thư mục gốc dự án (thư mục chứa `docker-compose.yml`), trừ khi ghi khác.

## 1. Phần mềm cần có

| Phần mềm | Phiên bản | Kiểm tra bằng lệnh |
|---|---|---|
| Git | bản mới | `git --version` |
| uv (quản lý Python) | bản mới | `uv --version` |
| Python | 3.12 (do uv cài, không cần gỡ bản Python khác) | `uv python list --only-installed` |
| Node.js | 20 trở lên (đang dùng 24) | `node --version` |
| pnpm | 9 trở lên | `pnpm --version` |
| Docker Desktop (WSL2) | bản mới | `docker compose version` |

### Cách cài (làm một lần)

1. Cho phép chạy script PowerShell (Windows 11 Home mặc định chặn file `.ps1`):
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```
2. uv và Python 3.12:
   ```powershell
   winget install --id astral-sh.uv -e
   # đóng và mở lại PowerShell, rồi:
   uv python install 3.12
   ```
3. pnpm:
   ```powershell
   npm install -g pnpm
   ```
4. Docker Desktop:
   - Mở PowerShell bằng **Run as Administrator**, chạy `wsl --install` (nếu chưa có WSL2), rồi khởi động lại máy.
   - `winget install -e --id Docker.DockerDesktop`, mở Docker Desktop, chấp nhận điều khoản, chọn dùng WSL2.
   - Thử: `docker run --rm hello-world`.
   - Báo lỗi ảo hóa thì bật Virtualization (VT-x/AMD-V) trong BIOS.

Sau khi cài, **đóng và mở lại PowerShell** để nhận đường dẫn mới.

## 2. Chạy môi trường phát triển

```powershell
.\scripts\dev.ps1
```

Script tự làm theo thứ tự:

1. Kiểm tra uv, pnpm, Docker và Docker Desktop đang chạy.
2. Lần đầu: tạo file `.env` từ `.env.example`, thay `CHANGE_ME` bằng mật khẩu ngẫu nhiên.
3. Bật PostgreSQL 16 trong Docker (container `tkb-db`), đợi sẵn sàng.
4. `uv sync` (cài thư viện backend) và `uv run alembic upgrade head` (cập nhật lược đồ CSDL).
5. `pnpm install` (cài thư viện frontend).
6. Mở 2 cửa sổ PowerShell: **TKB - Backend** (cổng 8000) và **TKB - Frontend** (cổng 5173).
7. Đợi cả hai sẵn sàng rồi mở trình duyệt.

Địa chỉ:

| Địa chỉ | Nội dung |
|---|---|
| http://localhost:5173 | Trang web. Trang đăng nhập (và trang chủ quản trị) có đèn **"Kết nối CSDL: OK"** |
| http://127.0.0.1:8000/health | Tình trạng backend (JSON) |
| http://127.0.0.1:8000/docs | Tài liệu API tự sinh |

Tùy chọn:

- `.\scripts\dev.ps1 -NoBrowser`: không tự mở trình duyệt.
- `.\scripts\dev.ps1 -Lan`: cho điện thoại **cùng mạng Wi-Fi** mở được trang web (để thử đăng nhập
  trên điện thoại, quét mã QR lớp). Script in thêm địa chỉ dạng `http://192.168.x.x:5173`.
  Mở trang quản trị bằng địa chỉ này thì mã QR in ra mới quét được bằng điện thoại
  (mã QR chứa địa chỉ trang đang mở; `localhost` chỉ dùng được trên chính máy tính).
  Windows có thể hỏi cho phép Node.js qua tường lửa: chọn mạng **Private**.

Backend và frontend tự nạp lại khi sửa mã nguồn, không cần chạy lại script.

## 3. Dừng

```powershell
.\scripts\stop.ps1          # tắt backend, frontend và tạm dừng CSDL
.\scripts\stop.ps1 -KeepDb  # chỉ tắt backend, frontend; CSDL vẫn chạy
```

Dữ liệu CSDL **được giữ** sau khi dừng (lưu trong volume Docker `tkb_pgdata`).

## 4. Reset CSDL (xóa sạch dữ liệu)

```powershell
.\scripts\reset-db.ps1        # hỏi xác nhận: gõ XOA
.\scripts\reset-db.ps1 -Force # không hỏi
```

Script xóa container và volume `tkb_pgdata`, tạo lại CSDL trống rồi chạy migration.
Mật khẩu trong `.env` giữ nguyên. **Chỉ dùng trên máy phát triển.**

Nếu đổi `POSTGRES_PASSWORD` trong `.env` sau khi CSDL đã được tạo, phải reset CSDL,
vì PostgreSQL chỉ đặt mật khẩu ở lần tạo đầu tiên.

## 5. Tài khoản quản trị đầu tiên và dữ liệu mẫu

### 5.1. Tạo tài khoản quản trị (làm một lần)

```powershell
cd backend
uv run python -m app.cli create-admin --username admin --full-name "Quản trị hệ thống"
# hỏi mật khẩu 2 lần (không hiện ra màn hình): ít nhất 8 ký tự, có chữ và số
cd ..
```

Quản trị quên mật khẩu hoặc bị khóa tạm do nhập sai 5 lần:

```powershell
cd backend
uv run python -m app.cli reset-password --username admin
cd ..
```

Lệnh đặt mật khẩu mới, mở khóa và đăng xuất tài khoản đó trên mọi máy; có ghi nhật ký.
Tài khoản khác (GV, BGH) do quản trị đặt lại mật khẩu trên trang **Tài khoản**.

### 5.2. Dữ liệu mẫu (tên giả)

Thư mục `data/samples/`:

| File | Nội dung |
|---|---|
| `danh-muc-mau.xlsx` | Một trường mẫu: khung tiết TH 35 phút / THCS 45 phút, 6 tổ, 40 GV (GV34–GV40 dạy cả hai cấp), 19 môn, 27 phòng, 23 lớp (TH 15 lớp khối 1–5, THCS 8 lớp khối 6–9), kế hoạch tiết theo CT GDPT 2018, 309 dòng phân công |
| `danh-muc-loi-3-dong.xlsx` | Như trên nhưng cố ý sai 3 dòng: trùng mã GV05, lớp 3B thiếu khối, phân công dùng GV999 không tồn tại |
| `tkb-th-mau.xlsx`, `tkb-thcs-mau.xlsx` | TKB đang dùng của từng cấp (không trùng GV, phòng; tính cả GV dạy hai cấp theo giờ thực tế) |

Sinh lại các file này (khi sửa bộ sinh dữ liệu):

```powershell
cd backend
uv run python -m app.devtools.generate_samples
cd ..
```

Nạp dữ liệu mẫu vào CSDL: đăng nhập quản trị → **Danh mục → Năm học** (tạo năm học hiện hành) →
**Nhập Excel** → tab *Danh mục* chọn `danh-muc-mau.xlsx` → *Xem trước* → *Ghi vào CSDL* →
tab *TKB đang dùng* nhập lần lượt `tkb-th-mau.xlsx` (cấp Tiểu học) và `tkb-thcs-mau.xlsx` (cấp THCS).

## 6. Kiểm thử và kiểm tra mã

CSDL phải đang chạy (`.\scripts\dev.ps1`, hoặc chỉ `docker compose up -d db`).

```powershell
# Backend
cd backend
uv run pytest                 # chạy test
uv run ruff check .           # kiểm tra lỗi mã
uv run ruff format --check .  # kiểm tra định dạng (bỏ --check để tự sửa)
cd ..

# Frontend
cd frontend
pnpm lint                     # ESLint + Prettier
pnpm format                   # tự sửa định dạng
pnpm build                    # kiểm tra TypeScript và đóng gói
cd ..
```

Test backend chạy trên CSDL **riêng** `tkb_test` (biến `TEST_DATABASE_URL`). CSDL này được tạo tự động
và bị xóa trắng mỗi lần test. Test từ chối chạy nếu `TEST_DATABASE_URL` trùng `DATABASE_URL`.

## 7. Cấu trúc thư mục

```
TKB/
├─ .env.example          mẫu cấu hình (file .env thật không đưa lên git)
├─ docker-compose.yml    PostgreSQL 16 cho môi trường phát triển
├─ backend/              FastAPI + SQLAlchemy 2 + Alembic (Python 3.12, uv)
│  ├─ app/main.py        điểm vào ứng dụng, chặn CSRF cho API
│  ├─ app/api/           endpoint: auth, users, school_years, catalog, imports, timetable,
│  │                     class_links, public, audit_logs
│  ├─ app/core/          cấu hình, bảo mật (bcrypt, phiên), phân quyền, lỗi, ghi nhật ký
│  ├─ app/services/      nghiệp vụ: đăng nhập, tài khoản, đọc/kiểm tra Excel, nhập TKB, xem TKB
│  ├─ app/cli.py         lệnh quản trị (create-admin, reset-password)
│  ├─ app/devtools/      bộ sinh dữ liệu mẫu
│  ├─ app/db/            kết nối CSDL, lớp cơ sở model
│  ├─ app/models/        bảng CSDL
│  ├─ app/solver/        bộ xếp TKB (giai đoạn sau)
│  ├─ alembic/versions/  migration CSDL
│  └─ tests/             pytest
├─ frontend/             React 18 + TypeScript + Vite + Tailwind + TanStack Query, PWA (pnpm)
│  └─ src/
│     ├─ api/            gọi API, kiểu dữ liệu
│     ├─ components/     khung trang, hiển thị TKB (ngày/tuần/in), mã QR, phiếu cửa lớp
│     ├─ pages/          các trang; catalog/ (danh mục), admin/ (tài khoản, link lớp, nhật ký)
│     └─ lib/            ngày giờ, nhãn tiếng Việt, in ấn, PWA
├─ data/samples/         file Excel mẫu (tên giả)
├─ scripts/              dev.ps1, stop.ps1, reset-db.ps1
└─ docs/                 tài liệu
```

## 8. Cơ sở dữ liệu – Giai đoạn 0

Migration `0001` (`backend/alembic/versions/0001_khoi_tao.py`) tạo:

| Bảng | Mục đích | Cột chính |
|---|---|---|
| `school_years` | Năm học | `code` (duy nhất, vd `2026-2027`), `name`, `start_date`, `end_date`, `is_current` (chỉ 1 năm học hiện hành) |
| `roles` | Vai trò | `code`, `name`, `description`. Nạp sẵn 6 vai trò: `admin`, `principal`, `vice_principal`, `dept_head`, `teacher`, `homeroom_teacher` |
| `users` | Tài khoản | `username` (tên đăng nhập, duy nhất; **không** dùng số điện thoại), `full_name`, `phone`, `email`, `password_hash`, `must_change_password`, `is_active`, `last_login_at` |
| `user_roles` | Gán vai trò (một người nhiều vai trò) | `user_id`, `role_id`, `school_level` (`primary` = Tiểu học, `secondary` = THCS, hoặc trống) |
| `audit_log` | Nhật ký thay đổi | `occurred_at`, `actor_user_id`, `action`, `entity_type`, `entity_id`, `before_data`, `after_data` (JSONB), `ip_address`, `user_agent`, `note` |

Thời gian lưu kiểu `timestamptz`; giao diện hiển thị theo giờ Asia/Ho_Chi_Minh, định dạng dd/mm/yyyy.

## 9. Cơ sở dữ liệu – Giai đoạn 1

Migration `0002` (`backend/alembic/versions/0002_danh_muc_tai_khoan_tkb_goc.py`). Mọi danh mục gắn với
một năm học (`school_year_id`); mã là duy nhất trong năm học.

| Bảng | Mục đích | Cột chính |
|---|---|---|
| `users` (thêm cột) | Khóa tạm khi nhập sai | `failed_login_count`, `locked_until`, `password_changed_at` |
| `user_sessions` | Phiên đăng nhập (cookie httpOnly) | `token_hash` (chỉ lưu SHA-256 của mã phiên), `expires_at`, `last_seen_at`, `revoked_at`, `ip_address`, `user_agent` |
| `periods` | Khung tiết | `school_level`, `session` (sáng/chiều), `period_number`, `start_time`, `end_time` |
| `departments` | Tổ chuyên môn | `code`, `name` |
| `teachers` | Giáo viên | `code`, `full_name`, `department_id`, `is_department_head`, `weekly_quota` (định mức tiết/tuần), `phone` (tùy chọn), `teaches_primary`, `teaches_secondary`, `user_id` (tài khoản) |
| `subjects` | Môn học | `code`, `name`, `short_name`, `school_level` (trống = cả hai cấp), `required_room_type`, `is_fixed_activity` (Chào cờ, SHL) |
| `rooms` | Phòng | `code`, `name`, `room_type`, `capacity` |
| `classes` | Lớp | `code`, `name`, `grade` (1–9), `school_level` (khớp khối), `homeroom_teacher_id`, `default_room_id`, `student_count` |
| `class_public_links` | Link công khai của lớp | `class_id`, `token` (10 ký tự ngẫu nhiên), `revoked_at`; mỗi lớp chỉ 1 link đang dùng |
| `curriculum_plans` | Kế hoạch tiết/tuần | `grade`, `subject_id`, `periods_per_week`, `double_periods` |
| `teaching_assignments` | Phân công chuyên môn | `class_id`, `subject_id` (duy nhất theo cặp), `teacher_id`, `periods_per_week` |
| `base_timetables` | TKB gốc | `school_level`, `code` (số hiệu), `effective_from`, `status` (draft/pending/published/expired), `published_at`, `expired_at`; mỗi cấp chỉ 1 TKB "Đã ban hành" |
| `base_timetable_entries` | Từng tiết của TKB gốc | `timetable_id`, `class_id`, `day_of_week` (1 = Thứ 2 … 6 = Thứ 7), `period_id`, `subject_id`, `teacher_id`, `room_id` |
| `import_batches` | Lần nhập Excel đang chờ ghi | `kind` (catalog/timetable), `payload` (JSONB), `status`, `expires_at` (60 phút) |

Vai trò Giáo viên, Tổ trưởng, GVCN **không lưu** trong `user_roles`: suy ra từ `teachers.user_id`,
`teachers.is_department_head`, `classes.homeroom_teacher_id` của năm học hiện hành.

Tạo migration mới sau khi sửa model:

```powershell
cd backend
uv run alembic revision --autogenerate -m "mo_ta_ngan"
# đọc lại file vừa sinh trong alembic/versions/ trước khi chạy
uv run alembic upgrade head
```

Test `test_model_khop_voi_migration` báo lỗi nếu model và migration không khớp nhau.

## 10. Biến môi trường (.env)

| Biến | Ý nghĩa |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Tài khoản và tên CSDL trong Docker |
| `POSTGRES_PORT` | Cổng PostgreSQL trên máy (mặc định 5432) |
| `DATABASE_URL` | Chuỗi kết nối backend dùng |
| `TEST_DATABASE_URL` | Chuỗi kết nối CSDL test (phải khác `DATABASE_URL`) |
| `APP_ENV`, `APP_TZ` | Môi trường chạy, múi giờ |
| `CORS_ORIGINS` | Địa chỉ frontend được gọi API, cách nhau bằng dấu phẩy |
| `BACKEND_PORT`, `FRONTEND_PORT` | Cổng backend (8000), frontend (5173) |
| `SESSION_DAYS` | Số ngày giữ đăng nhập (mặc định 30) |
| `COOKIE_SECURE` | `true` khi chạy HTTPS (máy chủ thật); `false` khi phát triển |
| `LOGIN_MAX_FAILED`, `LOGIN_LOCK_MINUTES` | Nhập sai mật khẩu bao nhiêu lần thì khóa tạm, khóa bao nhiêu phút (5 lần, 15 phút) |
| `VITE_PUBLIC_BASE_URL` | Địa chỉ gốc in trong mã QR lớp (vd `https://tkb.truong.edu.vn`). Để trống: dùng địa chỉ trang đang mở |

Đổi `POSTGRES_PORT` thì sửa cả cổng trong `DATABASE_URL` và `TEST_DATABASE_URL`.

## 11. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `...dev.ps1 cannot be loaded because running scripts is disabled` | Chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `Thiếu uv/pnpm/docker` | Cài theo mục 1, **mở lại PowerShell** |
| `Docker Desktop chưa chạy` | Mở Docker Desktop, đợi trạng thái "Engine running" |
| `Cổng 5432/8000/5173 đang bị dùng` | Tắt chương trình đang dùng cổng, hoặc đổi cổng trong `.env`. Xem ai dùng cổng: `Get-NetTCPConnection -LocalPort 5432 -State Listen` |
| `Môi trường phát triển đang chạy` | Chạy `.\scripts\stop.ps1` rồi chạy lại |
| Trang web hiện "Kết nối CSDL: LỖI" | Kiểm tra `docker ps` có `tkb-db` (healthy); kiểm tra mật khẩu trong `DATABASE_URL` trùng `POSTGRES_PASSWORD` |
| `password authentication failed` sau khi sửa `.env` | Mật khẩu chỉ áp dụng lúc tạo CSDL lần đầu: chạy `.\scripts\reset-db.ps1` |
| Test báo `Không kết nối được PostgreSQL` | Bật CSDL: `docker compose up -d db` |
| Chữ tiếng Việt bị lỗi font trong PowerShell | Dùng Windows Terminal; các script đã lưu dạng UTF-8 có BOM |
| Điện thoại quét QR lớp không mở được trang | Mã QR đang chứa `localhost`. Chạy `.\scripts\dev.ps1 -Lan`, mở trang quản trị bằng địa chỉ `http://192.168.x.x:5173` rồi in lại phiếu |
| Quản trị quên mật khẩu / bị khóa | `uv run python -m app.cli reset-password --username admin` (trong thư mục `backend`) |
| Nhập Excel báo "Bản xem trước đã hết hạn" | Bản xem trước chỉ giữ 60 phút: chọn lại file, bấm *Xem trước* rồi ghi |

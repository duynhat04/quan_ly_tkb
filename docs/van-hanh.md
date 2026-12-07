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
6. Mở 3 cửa sổ PowerShell: **TKB - Backend** (cổng 8000), **TKB - Worker xep TKB** (bộ xếp TKB và tự tạo
   TKB tuần, chạy nền) và **TKB - Frontend** (cổng 5173).
7. Đợi backend, frontend sẵn sàng rồi mở trình duyệt.

**Worker bộ xếp TKB** (`uv run python -m app.worker`, trong thư mục `backend`) là tiến trình riêng: trang web
chỉ tạo lượt xếp, worker nhận lượt, chạy OR-Tools và ghi kết quả. Đóng cửa sổ worker thì lượt xếp mới đứng ở
trạng thái *Đang chờ*; mở lại worker thì lượt được chạy tiếp. Lượt đang xếp mà worker bị tắt ngang sẽ được
đánh dấu *Lỗi* khi worker khởi động lại (bấm xếp lại).

Worker cũng **tự tạo TKB tuần**: mỗi phút kiểm tra một lần; từ 8h sáng thứ Sáu (đổi được, xem mục 14) tới hết
Chủ nhật, cấp nào chưa có TKB tuần sau thì tự tạo bản nháp và báo chuông cho PHT cấp đó. Worker tắt lúc 8h thì
khi bật lại (trước hết Chủ nhật) sẽ tạo bù. Muốn chạy worker bằng tay:

```powershell
cd backend
uv run python -m app.worker
```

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

Backend và frontend tự nạp lại khi sửa mã nguồn, không cần chạy lại script. **Worker thì không**: sửa mã
bộ xếp (`app/solver/`, `app/services/solver_runs.py`) hoặc TKB tuần (`app/services/weekly.py`) phải đóng cửa sổ
worker và chạy lại lệnh trên.

## 3. Dừng

```powershell
.\scripts\stop.ps1          # tắt backend, worker, frontend và tạm dừng CSDL
.\scripts\stop.ps1 -KeepDb  # chỉ tắt backend, worker, frontend; CSDL vẫn chạy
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
Toàn bộ test mất khoảng 5 phút (có test xếp TKB trên dữ liệu mẫu và test quy trình duyệt).

## 7. Cấu trúc thư mục

```
TKB/
├─ .env.example          mẫu cấu hình (file .env thật không đưa lên git)
├─ docker-compose.yml    PostgreSQL 16 cho môi trường phát triển
├─ backend/              FastAPI + SQLAlchemy 2 + Alembic (Python 3.12, uv)
│  ├─ app/main.py        điểm vào ứng dụng, chặn CSRF cho API
│  ├─ app/api/           endpoint: auth, users, school_years, catalog, imports, timetable,
│  │                     class_links, public, audit_logs, availability (lịch bận, sự kiện),
│  │                     constraints (bộ điều kiện xếp), solver (kiểm tra trước, lượt xếp, bản nháp),
│  │                     timetable_workflow (sửa bản nháp, trình – duyệt – ban hành, góp ý),
│  │                     notifications (chuông thông báo), weekly (TKB tuần), swap_requests
│  │                     (GV đề nghị đổi giờ), export (cấu hình xuất vnEdu, xuất Excel, dữ liệu in)
│  ├─ app/core/          cấu hình, bảo mật (bcrypt, phiên), phân quyền, lỗi, ghi nhật ký
│  ├─ app/services/      nghiệp vụ: đăng nhập, tài khoản, đọc/kiểm tra Excel, nhập TKB, xem TKB,
│  │                     lịch bận, bộ điều kiện, bộ mẫu theo quy định, nhập/xuất Excel điều kiện,
│  │                     solver_runs (dựng bài toán từ CSDL, chạy, lưu phương án, tạo bản nháp),
│  │                     timetable_workflow (chấm bản nháp đỏ/vàng, đổi ô, quy trình duyệt),
│  │                     notifications (thông báo trong app), weekly (tạo/sửa/chốt TKB tuần, tự đổi
│  │                     tiết khi GV bận), swap_requests (đề nghị đổi giờ), vnedu_export (xuất Excel
│  │                     theo cấu hình ánh xạ, file mẫu cấu hình)
│  ├─ app/worker.py      worker chạy nền (python -m app.worker): bộ xếp, tự tạo TKB tuần 8h thứ Sáu
│  ├─ app/cli.py         lệnh quản trị (create-admin, reset-password)
│  ├─ app/devtools/      bộ sinh dữ liệu mẫu
│  ├─ app/db/            kết nối CSDL, lớp cơ sở model
│  ├─ app/models/        bảng CSDL
│  ├─ app/solver/        bộ xếp TKB (không phụ thuộc API/CSDL): constraints/ (mỗi loại điều kiện
│  │                     một plugin), spec.py (phạm vi, thời gian), text.py (câu tiếng Việt),
│  │                     problem.py (bài toán), precheck.py (kiểm tra trước), model.py + engine.py
│  │                     (mô hình CP-SAT, chạy, phương án, chẩn đoán), evaluate.py (báo cáo %)
│  ├─ alembic/versions/  migration CSDL
│  └─ tests/             pytest
├─ frontend/             React 18 + TypeScript + Vite + Tailwind + TanStack Query, PWA (pnpm)
│  └─ src/
│     ├─ api/            gọi API, kiểu dữ liệu
│     ├─ components/     khung trang, hiển thị TKB (ngày/tuần/in), mã QR, phiếu cửa lớp,
│     │                  SolverGrid (lưới phương án), EditorGrid (lưới bản nháp kéo-thả, ô đỏ/vàng),
│     │                  NotificationBell (chuông thông báo), WeekNav (chuyển tuần)
│     ├─ pages/          các trang; catalog/ (danh mục), admin/ (tài khoản, link lớp, nhật ký),
│     │                  availability/ (lịch bận), constraints/ (bộ điều kiện), EventsPage (sự kiện),
│     │                  solver/ (xếp TKB, lượt xếp), workflow/ (sửa bản nháp, duyệt TKB),
│     │                  weekly/ (TKB tuần), swap/ (đổi giờ), print/ (in TKB), export/ (xuất vnEdu)
│     └─ lib/            ngày giờ, nhãn tiếng Việt, in ấn, PWA, gridModel (dựng lưới),
│                        violations (tô ô vi phạm, so vi phạm trước/sau khi đổi ô), week (tuần, nhãn thay đổi)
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

## 10. Cơ sở dữ liệu – Giai đoạn 2, bước A

Migration `0003` (`backend/alembic/versions/0003_gd2_lich_ban_su_kien_bo_dieu_kien.py`).
Cập nhật CSDL đang có: `cd backend; uv run alembic upgrade head; cd ..` (`dev.ps1` tự chạy lệnh này).

| Bảng | Mục đích | Cột chính |
|---|---|---|
| `school_years` (thêm cột) | Ngày bắt đầu học kỳ II | `semester2_start` (trống được; phải sau ngày khai giảng, trước ngày kết thúc năm học) |
| `teaching_assignments` (đổi) | Một môn của lớp do nhiều GV cùng dạy | thêm `part_name` (phân môn, vd "Vật lý" trong KHTN). Khóa duy nhất đổi từ (lớp, môn) thành (lớp, môn, GV) |
| `school_events` | Sự kiện của trường (hội thao, tập huấn…) | `title`, `date_from`, `date_to`, `time` (thứ/buổi/tiết/giờ), `scope` (cấp/khối/lớp bị ảnh hưởng), `teacher_ids` (GV tham gia), `note` |
| `teacher_availability` | Lịch bận / nguyện vọng của GV | `teacher_id`, `source` (việc cố định/kiêm nhiệm, công tác–họp–tập huấn, sự kiện của trường, nguyện vọng cá nhân, chế độ ưu tiên), `recurrence` (hằng tuần / theo khoảng ngày), `time`, `date_from`, `date_to`, `strength` (bắt buộc / ưu tiên cao / trung bình / thấp), `weight`, `reason` (chỉ PHT, HT xem), `status` (chờ duyệt / đã duyệt / từ chối), `reviewed_by`, `reviewed_at`, `review_note`, `event_id` |
| `constraint_types` | Danh sách loại điều kiện (17 loại) | `code`, `name`, `description`, `example`, `params_schema` (JSON Schema của tham số), `scope_kinds`, `time_mode`, `strengths`, `is_available`. **Không nhập tay**: hệ thống tự đồng bộ từ các plugin trong `app/solver/constraints/` |
| `constraint_sets` | Bộ điều kiện xếp TKB | `name`, `school_level` (trống = cả hai cấp), `description`, `is_template`, `include_availability` (tự kéo lịch bận đã duyệt vào bộ), `copied_from_id` |
| `constraints` | Từng điều kiện trong bộ | `set_id`, `type_code`, `scope`, `time`, `params` (JSONB), `strength`, `weight`, `valid_kind` (cả năm / HK I / HK II / khoảng ngày), `valid_from`, `valid_to`, `reason`, `reason_visibility`, `is_enabled`, `is_locked` (theo quy định Bộ, chỉ HT/Quản trị sửa), `approval_status`, `proposed_by` (Tổ trưởng đề xuất), `source` (nhập tay / bộ mẫu / từ lịch bận / nhập Excel / Tổ trưởng đề xuất), `availability_id` |

Thêm một loại điều kiện mới: viết một file plugin trong `backend/app/solver/constraints/` (khai báo tham số
bằng Pydantic, câu mô tả tiếng Việt) và đăng ký trong `REGISTRY`. Không cần migration: bảng
`constraint_types` tự cập nhật khi mở trang Điều kiện xếp.

## 11. Cơ sở dữ liệu – Giai đoạn 2, bước B

Migration `0004` (`backend/alembic/versions/0004_gd2_xep_tkb.py`). `dev.ps1` tự nâng CSDL; làm tay:
`cd backend; uv run alembic upgrade head; cd ..`

| Bảng | Mục đích | Cột chính |
|---|---|---|
| `solver_runs` | Mỗi lượt xếp TKB | `school_year_id`, `constraint_set_id`, `constraint_set_name`, `levels` (cấp xếp), `apply_date` (ngày áp dụng: chọn điều kiện còn hiệu lực), `mode` (`full` xếp mới / `partial` xếp lại phần chưa khóa), `source_group_id` (bản nháp nguồn khi xếp lại), `options` (thời gian tối đa, số phương án), `status` (đang chờ / đang xếp / đã xong / không xếp được / chưa tìm được phương án / đã dừng / lỗi), `progress` (tiến độ), `cancel_requested`, **`constraints_snapshot`** (bản chụp toàn bộ điều kiện đã dùng, kèm câu mô tả), `precheck` (kết quả kiểm tra trước), `result` (thông báo, thống kê, chẩn đoán khi không xếp được), `error`, `created_by`, `started_at`, `finished_at`, `heartbeat_at` |
| `solver_run_variants` | 1–3 phương án của một lượt | `run_id`, `number`, `score` (điểm 0–100), `objective`, `optimal`, `report` (từng điều kiện: % đạt, vi phạm ở GV/lớp/ô nào), `entries` (các tiết đã xếp), `draft_group_id` |
| `base_timetables` (thêm cột) | Bản nháp TKB tạo từ phương án | `group_id` (bản TH + THCS tạo cùng lúc chung một nhóm), `source_run_id` |
| `base_timetable_entries` (thêm cột) | Ô đã khóa | `is_locked` (xếp lại một phần thì giữ nguyên ô này) |

Bản chụp điều kiện giúp xem lại lượt cũ đúng như lúc chạy, kể cả khi bộ điều kiện đã sửa sau đó.
Bản nháp có trạng thái *Nháp* nên không ảnh hưởng TKB đã ban hành (trình duyệt, ban hành làm ở bước C).

## 12. Cơ sở dữ liệu – Giai đoạn 2, bước C

Migration `0005` (`backend/alembic/versions/0005_gd2_duyet_tkb_thong_bao.py`). `dev.ps1` tự nâng CSDL; làm tay:
`cd backend; uv run alembic upgrade head; cd ..`

| Bảng | Mục đích | Cột chính |
|---|---|---|
| `base_timetables` (thêm cột) | Quy trình duyệt TKB gốc | `constraint_set_id` (bộ điều kiện dùng để chấm bản nháp, tô ô đỏ/vàng, chặn trình/ban hành khi còn vi phạm bắt buộc), `review_requested_at` (PHT đã mời Tổ trưởng góp ý), `submitted_at`, `submitted_by` (trình duyệt), `return_reason` (lý do HT trả lại) |
| `timetable_comments` | Góp ý trên bản nháp / bản chờ duyệt | `group_id`, `author_id`, `body`, ô được góp ý (`class_id`, `day_of_week`, `period_id`, không bắt buộc), `created_at`, `resolved_at`, `resolved_by` (PHT/HT đánh dấu đã xử lý) |
| `timetable_status_history` | Lịch sử trạng thái | `group_id`, `action` (tạo, nhập Excel, mời góp ý, trình, trả lại, duyệt, hết hiệu lực), `from_status`, `to_status`, `actor_id`, `reason` (lý do trả lại, ghi chú), `created_at` |
| `notifications` | Thông báo trong app (chuông) | `user_id`, `kind`, `title`, `body`, `link` (trang mở khi bấm), `created_at`, `read_at` |

Khi nâng CSDL, migration tự điền: bản nháp có sẵn từ bước B lấy bộ điều kiện của lượt xếp đã tạo ra nó; TKB nhập từ Excel
(GĐ1) mỗi TKB thành một nhóm riêng (`group_id = id`) để mở xem và tạo bản nháp điều chỉnh được.
Góp ý và lịch sử gắn với nhóm (khóa ngoại tới TKB đầu nhóm): xóa bản nháp thì góp ý, lịch sử của nó mất theo.
Trạng thái TKB gốc: `draft` (Nháp) → `pending` (Chờ duyệt) → `published` (Đã ban hành) → `expired` (Hết hiệu lực);
mỗi cấp chỉ có một TKB *Đã ban hành* trong một năm học (ràng buộc có từ GĐ1).

## 13. Cơ sở dữ liệu – Giai đoạn 2, bước D

Migration `0006` (`backend/alembic/versions/0006_gd2_tkb_tuan_doi_gio_xuat_vnedu.py`). `dev.ps1` tự nâng CSDL; làm tay:
`cd backend; uv run alembic upgrade head; cd ..`

| Bảng | Mục đích | Cột chính |
|---|---|---|
| `weekly_timetables` | TKB tuần (lớp lịch thứ hai, sau TKB gốc) của **một cấp** trong **một tuần** | `school_year_id`, `school_level`, `week_start` (luôn là thứ Hai), `status` (`draft` Nháp / `published` Đã chốt), `base_by_day` (số hiệu TKB gốc áp dụng cho từng thứ — TKB mới có thể áp dụng từ giữa tuần), `constraint_set_id` (bộ điều kiện dùng để chấm), `generated_at`, `generated_by` (trống = hệ thống tự tạo), `generation` (tóm tắt lúc tạo: số tiết tự đổi, cần dạy thay, nghỉ do sự kiện, đề nghị đổi giờ không áp được), `published_at`, `published_by`, `changed_after_publish_at`. Mỗi cấp mỗi tuần một bản (khóa `uq_weekly_timetables_week`) |
| `weekly_timetable_entries` | Các tiết của TKB tuần | `weekly_id`, `class_id`, `day_of_week` (1–6), `period_id`, `subject_id`, `teacher_id` (GV dạy tuần này; trống = cần dạy thay), `room_id`, `base_entry_id` (tiết gốc), `from_day`, `from_period_id` (ô gốc nếu tiết bị đổi), `original_teacher_id` (GV theo TKB gốc khi có người dạy thay), `is_cancelled` (nghỉ), `source` (`base` theo TKB gốc, `auto` hệ thống tự đổi, `event` nghỉ do sự kiện, `manual` PHT sửa/dạy bù, `swap_request` theo đề nghị đổi giờ), `note` (ghi chú công khai, **không** chứa lý do vắng), `swap_request_id`. Mỗi ô lớp–thứ–tiết chỉ một tiết đang học (chỉ mục duy nhất bỏ qua tiết nghỉ) |
| `swap_requests` | GV đề nghị đổi giờ cho một tuần | `school_year_id`, `school_level`, `week_start`, `teacher_id` (GV đề nghị), `status` (`draft` Nháp / `submitted` Chờ PHT duyệt / `approved` Đã duyệt / `returned` Bị trả lại), `note` (GV ghi), `ops` (các lần đổi: lớp, ô cũ → ô mới, môn, GV), `submitted_at`, `reviewed_by`, `reviewed_at`, `return_reason`, `applied_at` (lúc áp vào TKB tuần) |
| `export_profiles` | Cấu hình xuất Excel cho vnEdu (dùng chung mọi năm học) | `name` (duy nhất), `is_default`, `sheet_name`, `include_header`, `columns` (danh sách `{field, header}` theo thứ tự cột), `day_format`, `period_format`, `date_format`, `include_cancelled`, `class_codes`, `teacher_codes`, `subject_codes` (bảng đổi mã hệ thống → mã vnEdu), `created_by` |

Ba lớp lịch: `base_timetables` (TKB gốc, **không bao giờ bị sửa** bởi TKB tuần hay đề nghị đổi giờ) →
`weekly_timetables` (TKB tuần) → biến động ngày (giai đoạn sau). Trang *TKB của tôi*, *Tra cứu TKB*, link lớp
công khai hiện TKB tuần **đã chốt**; tuần chưa chốt thì hiện TKB gốc áp dụng từng ngày.
Quyền mới: `weekly.view` (HT, PHT, Quản trị: xem TKB tuần kể cả bản nháp, in toàn trường), `weekly.manage`
(PHT cấp mình, Quản trị: tạo, sửa, chốt TKB tuần, duyệt đề nghị đổi giờ), `swap.request` (GV), `export.manage`
(HT, PHT, Quản trị: cấu hình và xuất vnEdu). Quyền gắn theo vai trò trong mã (`app/core/permissions.py`), không có bảng mới.
Lần đầu mở trang *Xuất vnEdu* hệ thống tự tạo cấu hình mặc định *"Mẫu mặc định (chờ mẫu vnEdu thật)"*.

## 14. Biến môi trường (.env)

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
| `SOLVER_TIME_LIMIT` | Thời gian mặc định cho một lượt xếp, giây (180) |
| `SOLVER_MAX_TIME_LIMIT` | Thời gian tối đa người dùng được chọn, giây (1800) |
| `SOLVER_WORKERS` | Số luồng OR-Tools dùng khi xếp (8; nên bằng số nhân CPU máy chủ) |
| `SOLVER_POLL_SECONDS` | Worker hỏi lượt xếp mới sau mỗi chừng này giây (2) |
| `WEEKLY_AUTO_ENABLED` | Worker tự tạo TKB tuần sau (`true`); `false` thì PHT tự bấm *Tạo TKB tuần* |
| `WEEKLY_AUTO_WEEKDAY` | Thứ tự tạo, tính từ thứ Hai = 0 (4 = thứ Sáu) |
| `WEEKLY_AUTO_TIME` | Giờ tự tạo, dạng `HH:MM` theo `APP_TZ` (`08:00`) |

Đổi `POSTGRES_PORT` thì sửa cả cổng trong `DATABASE_URL` và `TEST_DATABASE_URL`.

## 15. Lỗi thường gặp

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
| Lượt xếp đứng mãi ở *Đang chờ* | Worker chưa chạy: mở lại bằng `.\scripts\dev.ps1` hoặc `cd backend; uv run python -m app.worker` |
| Lượt xếp báo *Lỗi – Bộ xếp bị dừng giữa chừng* | Worker bị tắt khi đang xếp. Bấm *Bắt đầu xếp* lại |
| Lệnh `alembic`/`pytest` đứng im không báo gì | Docker Desktop chưa bật: mở Docker Desktop, đợi "Engine running" rồi chạy lại |
| Qua 8h thứ Sáu mà TKB tuần sau chưa tự tạo | Worker chưa chạy (mở lại như trên), hoặc `WEEKLY_AUTO_ENABLED=false`, hoặc cấp đó chưa có TKB gốc đã ban hành, hoặc tuần sau nằm ngoài năm học. PHT vẫn bấm *Tạo TKB tuần* được |
| *Thử xuất* có cảnh báo *"TKB tuần … chưa chốt: đang xuất bản nháp"* hoặc *"Chưa tạo TKB tuần …: đang xuất TKB gốc"* | Tuần đó chưa chốt nên file lấy bản nháp hoặc TKB gốc. Chốt TKB tuần trước khi xuất file gửi vnEdu |
| File cấu hình tải lên báo *"Sheet «Cột», dòng …"* | Sửa đúng ô được nêu trong file rồi tải lên lại; tên trường hợp lệ ở sheet *Danh sách trường* |

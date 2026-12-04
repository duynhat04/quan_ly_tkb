Hệ thống quản lý Thời khóa biểu – Trường TH&THCS Điềm He
Dự án là gì

Web app nội bộ để lập, duyệt, công bố và điều chỉnh thời khóa biểu (TKB) cho trường liên cấp Tiểu học + THCS. Hai tính năng cốt lõi:

Xếp TKB tự động dựa trên lịch khả dụng của giáo viên (công tác, kiêm nhiệm, nguyện vọng, chế độ ưu tiên).
Khi GV báo bận đột xuất, hệ thống tự tìm phương án đổi tiết / dạy thay, hỏi ý GV liên quan theo thứ hạng, rồi tự cập nhật lịch. Tài liệu nghiệp vụ đầy đủ: docs/ke_hoach.docx (đọc mục 4, 5, 7 trước khi làm phần liên quan).
Người dùng

Quản trị (nhân viên IT), Hiệu trưởng, Phó Hiệu trưởng (theo cấp TH/THCS), Tổ trưởng, Giáo viên, GVCN, Học sinh/Phụ huynh (chỉ xem, không đăng nhập). Phần lớn người dùng không rành công nghệ và dùng điện thoại.

Công nghệ (không tự ý đổi)
Backend: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, quản lý gói bằng uv.
Solver: Google OR-Tools CP-SAT, đặt trong backend/app/solver, tách biệt khỏi API.
CSDL: PostgreSQL 16 qua Docker. Test dùng PostgreSQL riêng (testcontainers hoặc DB test).
Frontend: React 18 + TypeScript + Vite + Tailwind + TanStack Query; PWA; pnpm.
Triển khai: Docker Compose + Nginx trên Ubuntu 24.04.
Máy phát triển: Windows 11, PowerShell. Lệnh hướng dẫn phải chạy được trên PowerShell.
Quy ước
Giao diện, thông báo lỗi, tài liệu: tiếng Việt có dấu. Tên biến, bảng, hàm: tiếng Anh.
Múi giờ Asia/Ho_Chi_Minh; ngày hiển thị dd/mm/yyyy; tuần bắt đầu thứ Hai.
Ba lớp lịch: base_timetable (TKB gốc), weekly_timetable (TKB tuần), daily_change (biến động ngày). Không bao giờ sửa TKB gốc đã ban hành do biến động.
Mọi thay đổi dữ liệu nghiệp vụ ghi audit_log (ai, lúc nào, trước/sau).
Phân quyền kiểm tra ở backend, không chỉ ẩn nút ở frontend.
Lý do vắng cá nhân chỉ PHT/HT xem được; người khác chỉ thấy "bận".
Không ghi mật khẩu/API key vào mã; dùng .env, cập nhật .env.example khi thêm biến.
Dữ liệu mẫu dùng tên giả.
Cách làm việc
Làm đúng phạm vi giai đoạn được giao; không làm trước tính năng của giai đoạn sau.
Trước khi code: nêu kế hoạch ngắn (file sẽ tạo/sửa, bảng CSDL, API) và chờ tôi đồng ý nếu thay đổi lớn.
Viết test (pytest) cho nghiệp vụ và solver; chạy test trước khi báo xong.
Không báo "đã chạy được" nếu chưa thực sự chạy lệnh và thấy kết quả.
Cuối mỗi giai đoạn: cập nhật docs/ (cách chạy, thay đổi CSDL), liệt kê việc còn dở và hướng dẫn tôi tự kiểm tra từng tiêu chí nghiệm thu.
Trả lời tôi bằng tiếng Việt.
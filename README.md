# Hệ thống quản lý Thời khóa biểu – Trường TH&THCS Điềm He

Web app nội bộ để lập, duyệt, công bố và điều chỉnh thời khóa biểu cho trường liên cấp Tiểu học + THCS.

- Kế hoạch nghiệp vụ: `docs/ke_hoach.docx` (file Word)
- Cài đặt, chạy, dừng, reset CSDL: [docs/van-hanh.md](docs/van-hanh.md)
- Giai đoạn 1 (tài khoản, danh mục, nhập Excel, tra cứu TKB, link lớp): [docs/giai-doan-1.md](docs/giai-doan-1.md)
- Giai đoạn 2 (lịch bận GV, bộ điều kiện xếp, xếp TKB, duyệt, TKB tuần, đổi giờ, in, xuất vnEdu): [docs/giai-doan-2.md](docs/giai-doan-2.md)

Chạy nhanh (Windows PowerShell, sau khi cài đủ phần mềm theo docs/van-hanh.md):

```powershell
.\scripts\dev.ps1    # chạy tất cả, mở http://localhost:5173
.\scripts\stop.ps1   # dừng
```

"""Bộ xếp TKB (Google OR-Tools CP-SAT) và các loại điều kiện.

Gói này tách biệt khỏi API và CSDL: chỉ nhận dữ liệu thuần Python và trả kết quả thuần Python.
Không có điều kiện xếp nào được viết cứng ở đây: mọi điều kiện là một plugin trong
app/solver/constraints và chỉ được dùng khi có trong bộ điều kiện người dùng chọn.
"""

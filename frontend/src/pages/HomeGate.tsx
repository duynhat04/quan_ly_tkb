import { Navigate, useLocation } from 'react-router-dom';

import { isManager, useMe } from '../api/auth.ts';
import { Spinner } from '../components/ui.tsx';
import { lastClassSlug } from '../lib/publicClass.ts';

/**
 * Trang "/": chuyển người dùng tới đúng chỗ.
 * - GV: vào thẳng TKB của mình
 * - Quản trị / HT / PHT: trang chủ quản lý
 * - Chưa đăng nhập nhưng điện thoại đã lưu link lớp (phụ huynh mở từ màn hình chính): TKB lớp đó
 */
export default function HomeGate() {
  const { data: me, isPending, isError } = useMe();
  // Giữ thông tin kèm theo (ví dụ "vừa đổi mật khẩu") khi chuyển tiếp
  const { state } = useLocation();
  if (isPending) return <Spinner />;
  if (isError || !me) {
    const slug = lastClassSlug();
    return <Navigate to={slug ? `/lop/${slug}` : '/dang-nhap'} replace />;
  }
  if (me.must_change_password) return <Navigate to="/doi-mat-khau" replace />;
  if (me.teacher && !isManager(me)) return <Navigate to="/tkb/cua-toi" replace state={state} />;
  return <Navigate to="/tong-quan" replace state={state} />;
}

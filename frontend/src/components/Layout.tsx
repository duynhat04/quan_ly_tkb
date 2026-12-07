import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { ME_KEY, PERM, can, isManager, roleText, useMe } from '../api/auth.ts';
import { api, errorMessage } from '../api/client.ts';
import type { Me } from '../api/types.ts';
import { cx } from '../lib/cx.ts';
import { NotificationBell } from './NotificationBell.tsx';
import { Alert, Button, Spinner } from './ui.tsx';

interface NavItem {
  to: string;
  label: string;
  end?: boolean;
}

function navItems(me: Me): NavItem[] {
  const items: NavItem[] = [];
  if (isManager(me)) items.push({ to: '/tong-quan', label: 'Trang chủ' });
  if (me.teacher) items.push({ to: '/tkb/cua-toi', label: 'TKB của tôi' });
  items.push({ to: '/tkb', label: 'Tra cứu TKB', end: true });
  if (me.teacher) items.push({ to: '/lich-ban', label: 'Lịch bận của tôi', end: true });
  if (can(me, PERM.availabilityReview) || can(me, PERM.constraintsView)) {
    items.push({ to: '/lich-ban/duyet', label: 'Lịch bận GV' });
  }
  if (can(me, PERM.eventsManage)) items.push({ to: '/su-kien', label: 'Sự kiện' });
  if (can(me, PERM.constraintsView)) items.push({ to: '/dieu-kien', label: 'Điều kiện xếp' });
  if (can(me, PERM.timetableSolve)) items.push({ to: '/xep-tkb', label: 'Xếp TKB' });
  if (can(me, PERM.timetableReview) || can(me, PERM.timetableApprove)) {
    items.push({ to: '/duyet-tkb', label: 'Duyệt TKB' });
  }
  const weekly = can(me, PERM.weeklyView) || can(me, PERM.weeklyManage);
  if (weekly) items.push({ to: '/tkb-tuan', label: 'TKB tuần' });
  if (weekly || (me.teacher && can(me, PERM.swapRequest))) {
    items.push({ to: '/doi-gio', label: 'Đổi giờ' });
  }
  if (weekly || can(me, PERM.exportManage)) items.push({ to: '/in-tkb', label: 'In TKB' });
  if (can(me, PERM.exportManage)) items.push({ to: '/xuat-vnedu', label: 'Xuất vnEdu' });
  if (can(me, PERM.catalogWrite) || can(me, PERM.contactView) || can(me, PERM.usersManage)) {
    items.push({ to: '/danh-muc', label: 'Danh mục' });
  }
  if (can(me, PERM.importRun) || can(me, PERM.timetableImport)) {
    items.push({ to: '/nhap-excel', label: 'Nhập Excel' });
  }
  if (can(me, PERM.usersManage)) items.push({ to: '/quan-tri/tai-khoan', label: 'Tài khoản' });
  if (can(me, PERM.classLinksView)) items.push({ to: '/quan-tri/link-lop', label: 'Link lớp' });
  if (can(me, PERM.auditView)) items.push({ to: '/quan-tri/nhat-ky', label: 'Nhật ký' });
  return items;
}

/** Khung trang cho người đã đăng nhập: kiểm tra phiên, bắt đổi mật khẩu lần đầu. */
export function ProtectedLayout() {
  const { data: me, isPending, isError, error, refetch } = useMe();
  const location = useLocation();

  if (isPending) return <Spinner />;
  if (isError) {
    return (
      <div className="mx-auto max-w-md p-4">
        <Alert tone="error" title="Không tải được thông tin đăng nhập">
          {errorMessage(error)}
        </Alert>
        <Button className="mt-3 w-full" onClick={() => void refetch()}>
          Thử lại
        </Button>
      </div>
    );
  }
  if (!me) {
    const next = location.pathname + location.search;
    return <Navigate to={`/dang-nhap?next=${encodeURIComponent(next)}`} replace />;
  }
  if (me.must_change_password && location.pathname !== '/doi-mat-khau') {
    return <Navigate to="/doi-mat-khau" replace />;
  }
  return <Shell me={me} />;
}

function Shell({ me }: { me: Me }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const items = me.must_change_password ? [] : navItems(me);

  const logout = useMutation({
    mutationFn: () => api.post('/api/auth/logout'),
    onSettled: () => {
      queryClient.clear();
      queryClient.setQueryData(ME_KEY, null);
      navigate('/dang-nhap', { replace: true });
    },
  });

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    cx(
      'block rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap',
      isActive ? 'bg-white/20 text-white' : 'text-blue-100 hover:bg-white/10 hover:text-white',
    );

  return (
    <div className="min-h-dvh bg-slate-100 text-slate-900 print:bg-white">
      <header className="sticky top-0 z-20 bg-blue-700 text-white shadow print:hidden">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-2.5">
          <Link to="/" className="min-w-0 shrink-0" onClick={() => setMenuOpen(false)}>
            <p className="text-[11px] leading-tight text-blue-100">Trường TH&amp;THCS Điềm He</p>
            <p className="text-base leading-tight font-semibold">Thời khóa biểu</p>
          </Link>
          <nav className="ml-4 hidden flex-1 gap-1 overflow-x-auto lg:flex">
            {items.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end} className={linkClass}>
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-2 lg:ml-0">
            {!me.must_change_password && <NotificationBell />}
            <div className="hidden text-right sm:block">
              <p className="text-sm leading-tight font-medium">{me.full_name}</p>
              <p className="text-[11px] leading-tight text-blue-100">{roleText(me)}</p>
            </div>
            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              className="rounded-lg bg-white/10 px-3 py-2 text-sm font-medium hover:bg-white/20"
              aria-expanded={menuOpen}
            >
              {menuOpen ? 'Đóng' : 'Menu'}
            </button>
          </div>
        </div>
        {menuOpen && (
          <div className="border-t border-white/15 bg-blue-800">
            <div className="mx-auto max-w-6xl px-4 py-3">
              <div className="mb-3 sm:hidden">
                <p className="font-medium">{me.full_name}</p>
                <p className="text-xs text-blue-100">
                  {me.username} · {roleText(me)}
                </p>
              </div>
              <nav className="grid gap-1 sm:grid-cols-3 lg:hidden">
                {items.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    className={linkClass}
                    onClick={() => setMenuOpen(false)}
                  >
                    {item.label}
                  </NavLink>
                ))}
              </nav>
              <div className="mt-2 flex flex-wrap gap-2 border-t border-white/15 pt-3 lg:mt-0 lg:border-0 lg:pt-0">
                {!me.must_change_password && (
                  <NavLink
                    to="/doi-mat-khau"
                    className={linkClass}
                    onClick={() => setMenuOpen(false)}
                  >
                    Đổi mật khẩu
                  </NavLink>
                )}
                <button
                  type="button"
                  onClick={() => logout.mutate()}
                  disabled={logout.isPending}
                  className="rounded-lg px-3 py-2 text-sm font-medium text-blue-100 hover:bg-white/10 hover:text-white"
                >
                  {logout.isPending ? 'Đang đăng xuất…' : 'Đăng xuất'}
                </button>
              </div>
            </div>
          </div>
        )}
      </header>
      <main className="mx-auto max-w-6xl px-3 py-4 sm:px-4 sm:py-6 print:max-w-none print:p-0">
        <Outlet />
      </main>
    </div>
  );
}

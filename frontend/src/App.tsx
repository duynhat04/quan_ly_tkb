import { Suspense, lazy, type ReactNode } from 'react';
import { Link, Navigate, Route, Routes } from 'react-router-dom';

import { can, useMe } from './api/auth.ts';
import { ProtectedLayout } from './components/Layout.tsx';
import { Alert, Spinner } from './components/ui.tsx';
import HomeGate from './pages/HomeGate.tsx';
import LoginPage from './pages/LoginPage.tsx';

// Tải theo trang: phụ huynh mở link lớp không phải tải mã của trang quản trị
const PublicClassPage = lazy(() => import('./pages/PublicClassPage.tsx'));
const ChangePasswordPage = lazy(() => import('./pages/ChangePasswordPage.tsx'));
const DashboardPage = lazy(() => import('./pages/DashboardPage.tsx'));
const MyTimetablePage = lazy(() => import('./pages/MyTimetablePage.tsx'));
const LookupPage = lazy(() => import('./pages/LookupPage.tsx'));
const CatalogLayout = lazy(() => import('./pages/catalog/CatalogLayout.tsx'));
const CatalogEntityPage = lazy(() => import('./pages/catalog/CatalogEntityPage.tsx'));
const WorkloadPage = lazy(() => import('./pages/catalog/WorkloadPage.tsx'));
const SchoolYearsPage = lazy(() => import('./pages/catalog/SchoolYearsPage.tsx'));
const ImportPage = lazy(() => import('./pages/ImportPage.tsx'));
const AccountsPage = lazy(() => import('./pages/admin/AccountsPage.tsx'));
const ClassLinksPage = lazy(() => import('./pages/admin/ClassLinksPage.tsx'));
const AuditLogPage = lazy(() => import('./pages/admin/AuditLogPage.tsx'));
const MyAvailabilityPage = lazy(() => import('./pages/availability/MyAvailabilityPage.tsx'));
const AvailabilityReviewPage = lazy(
  () => import('./pages/availability/AvailabilityReviewPage.tsx'),
);
const EventsPage = lazy(() => import('./pages/EventsPage.tsx'));
const ConstraintSetsPage = lazy(() => import('./pages/constraints/ConstraintSetsPage.tsx'));
const ConstraintSetPage = lazy(() => import('./pages/constraints/ConstraintSetPage.tsx'));
const SolverPage = lazy(() => import('./pages/solver/SolverPage.tsx'));
const SolverRunPage = lazy(() => import('./pages/solver/SolverRunPage.tsx'));
const TimetableEditorPage = lazy(() => import('./pages/workflow/TimetableEditorPage.tsx'));
const ReviewListPage = lazy(() => import('./pages/workflow/ReviewListPage.tsx'));
const WeeklyPage = lazy(() => import('./pages/weekly/WeeklyPage.tsx'));
const SwapListPage = lazy(() => import('./pages/swap/SwapListPage.tsx'));
const SwapRequestPage = lazy(() => import('./pages/swap/SwapRequestPage.tsx'));
const PrintPage = lazy(() => import('./pages/print/PrintPage.tsx'));
const ExportPage = lazy(() => import('./pages/export/ExportPage.tsx'));

/** Ẩn trang khi thiếu quyền (backend vẫn tự chặn API, đây chỉ để giao diện gọn). */
function RequirePerm({ any, children }: { any: string[]; children: ReactNode }) {
  const { data: me } = useMe();
  if (!any.some((perm) => can(me, perm))) {
    return (
      <Alert tone="warning" title="Bạn không có quyền xem trang này">
        Quay lại{' '}
        <Link to="/" className="underline">
          trang chủ
        </Link>
        .
      </Alert>
    );
  }
  return children;
}

function NotFound() {
  return (
    <div className="mx-auto max-w-md p-6">
      <Alert tone="warning" title="Không tìm thấy trang">
        Đường dẫn không đúng.{' '}
        <Link to="/" className="underline">
          Về trang chủ
        </Link>
      </Alert>
    </div>
  );
}

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/" element={<HomeGate />} />
        <Route path="/dang-nhap" element={<LoginPage />} />
        <Route path="/lop/:slug" element={<PublicClassPage />} />
        <Route element={<ProtectedLayout />}>
          <Route path="/doi-mat-khau" element={<ChangePasswordPage />} />
          <Route path="/tong-quan" element={<DashboardPage />} />
          <Route path="/tkb/cua-toi" element={<MyTimetablePage />} />
          <Route path="/tkb" element={<LookupPage />} />
          <Route path="/lich-ban" element={<MyAvailabilityPage />} />
          <Route
            path="/lich-ban/duyet"
            element={
              <RequirePerm any={['availability.review', 'constraints.view']}>
                <AvailabilityReviewPage />
              </RequirePerm>
            }
          />
          <Route path="/su-kien" element={<EventsPage />} />
          <Route
            path="/dieu-kien"
            element={
              <RequirePerm any={['constraints.view']}>
                <ConstraintSetsPage />
              </RequirePerm>
            }
          />
          <Route
            path="/dieu-kien/:setId"
            element={
              <RequirePerm any={['constraints.view']}>
                <ConstraintSetPage />
              </RequirePerm>
            }
          />
          <Route
            path="/xep-tkb"
            element={
              <RequirePerm any={['timetable.solve']}>
                <SolverPage />
              </RequirePerm>
            }
          />
          <Route
            path="/xep-tkb/:runId"
            element={
              <RequirePerm any={['timetable.solve']}>
                <SolverRunPage />
              </RequirePerm>
            }
          />
          <Route
            path="/ban-nhap/:groupId"
            element={
              <RequirePerm any={['timetable.solve', 'timetable.review', 'timetable.approve']}>
                <TimetableEditorPage />
              </RequirePerm>
            }
          />
          <Route
            path="/duyet-tkb"
            element={
              <RequirePerm any={['timetable.solve', 'timetable.review', 'timetable.approve']}>
                <ReviewListPage />
              </RequirePerm>
            }
          />
          <Route
            path="/tkb-tuan"
            element={
              <RequirePerm any={['weekly.view', 'weekly.manage']}>
                <WeeklyPage />
              </RequirePerm>
            }
          />
          <Route
            path="/doi-gio"
            element={
              <RequirePerm any={['swap.request', 'weekly.view', 'weekly.manage']}>
                <SwapListPage />
              </RequirePerm>
            }
          />
          <Route
            path="/doi-gio/:id"
            element={
              <RequirePerm any={['swap.request', 'weekly.view', 'weekly.manage']}>
                <SwapRequestPage />
              </RequirePerm>
            }
          />
          <Route
            path="/in-tkb"
            element={
              <RequirePerm any={['weekly.view', 'weekly.manage', 'export.manage']}>
                <PrintPage />
              </RequirePerm>
            }
          />
          <Route
            path="/xuat-vnedu"
            element={
              <RequirePerm any={['export.manage']}>
                <ExportPage />
              </RequirePerm>
            }
          />
          <Route
            path="/danh-muc"
            element={
              <RequirePerm any={['catalog.write', 'contact.view', 'users.manage']}>
                <CatalogLayout />
              </RequirePerm>
            }
          >
            <Route index element={<Navigate to="khung-tiet" replace />} />
            <Route path="dinh-muc" element={<WorkloadPage />} />
            <Route path="nam-hoc" element={<SchoolYearsPage />} />
            <Route path=":entity" element={<CatalogEntityPage />} />
          </Route>
          <Route
            path="/nhap-excel"
            element={
              <RequirePerm any={['import.run', 'timetable.import']}>
                <ImportPage />
              </RequirePerm>
            }
          />
          <Route
            path="/quan-tri/tai-khoan"
            element={
              <RequirePerm any={['users.manage']}>
                <AccountsPage />
              </RequirePerm>
            }
          />
          <Route
            path="/quan-tri/link-lop"
            element={
              <RequirePerm any={['class_links.view']}>
                <ClassLinksPage />
              </RequirePerm>
            }
          />
          <Route
            path="/quan-tri/nhat-ky"
            element={
              <RequirePerm any={['audit.view']}>
                <AuditLogPage />
              </RequirePerm>
            }
          />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}

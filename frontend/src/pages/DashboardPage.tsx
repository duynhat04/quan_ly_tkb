import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { PERM, can, roleText, useMe } from '../api/auth.ts';
import { api } from '../api/client.ts';
import type { AssignmentWarnings, BaseTimetable } from '../api/types.ts';
import { HealthBadge } from '../components/HealthBadge.tsx';
import { Alert, Badge, Card, PageHeader } from '../components/ui.tsx';
import { formatDate } from '../lib/datetime.ts';
import { LEVEL_LABELS, TIMETABLE_STATUS_LABELS } from '../lib/labels.ts';

interface Tile {
  to: string;
  title: string;
  text: string;
  show: boolean;
}

export default function DashboardPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const timetables = useQuery({
    queryKey: ['timetables', yearId],
    queryFn: () => api.get<BaseTimetable[]>(`/api/school-years/${yearId}/timetables`),
    enabled: Boolean(yearId),
  });
  const warnings = useQuery({
    queryKey: ['assignment-warnings', yearId],
    queryFn: () => api.get<AssignmentWarnings>(`/api/school-years/${yearId}/assignment-warnings`),
    enabled: Boolean(yearId) && can(me, PERM.catalogWrite),
  });
  if (!me) return null;

  const tiles: Tile[] = [
    {
      to: '/tkb/cua-toi',
      title: 'TKB của tôi',
      text: 'Lịch dạy của bạn theo ngày và cả tuần.',
      show: Boolean(me.teacher),
    },
    { to: '/tkb', title: 'Tra cứu TKB', text: 'Xem TKB theo lớp, giáo viên, phòng.', show: true },
    {
      to: '/danh-muc',
      title: 'Danh mục',
      text: 'Khung tiết, lớp, GV, môn, phòng, kế hoạch tiết, phân công.',
      show: can(me, PERM.catalogWrite) || can(me, PERM.contactView) || can(me, PERM.usersManage),
    },
    {
      to: '/nhap-excel',
      title: 'Nhập Excel',
      text: 'Nhập danh mục và TKB đang dùng từ file Excel.',
      show: can(me, PERM.importRun) || can(me, PERM.timetableImport),
    },
    {
      to: '/quan-tri/tai-khoan',
      title: 'Tài khoản',
      text: 'Tạo tài khoản hàng loạt, khóa/mở, đặt lại mật khẩu.',
      show: can(me, PERM.usersManage),
    },
    {
      to: '/quan-tri/link-lop',
      title: 'Link lớp & mã QR',
      text: 'In phiếu QR dán cửa lớp, đổi link.',
      show: can(me, PERM.classLinksView),
    },
    {
      to: '/quan-tri/nhat-ky',
      title: 'Nhật ký thay đổi',
      text: 'Ai sửa gì, lúc nào.',
      show: can(me, PERM.auditView),
    },
  ];

  const active = (timetables.data ?? []).filter((t) => t.status === 'published');
  const loadIssues = (warnings.data?.teachers ?? []).filter((t) => t.status !== 'ok').length;

  return (
    <div>
      <PageHeader
        title={`Xin chào, ${me.full_name}`}
        subtitle={`${roleText(me)}${me.school_year ? ` · Năm học ${me.school_year.name}` : ''}`}
      />
      {!me.school_year && (
        <Alert tone="warning" title="Chưa có năm học hiện hành" className="mb-4">
          {can(me, PERM.schoolYearsManage) ? (
            <>
              Hãy tạo năm học ở{' '}
              <Link to="/danh-muc/nam-hoc" className="font-medium underline">
                Danh mục → Năm học
              </Link>{' '}
              rồi nhập danh mục từ Excel.
            </>
          ) : (
            'Hãy nhờ quản trị tạo năm học.'
          )}
        </Alert>
      )}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {tiles
          .filter((t) => t.show)
          .map((tile) => (
            <Link
              key={tile.to}
              to={tile.to}
              className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-blue-300 hover:shadow"
            >
              <p className="font-semibold text-blue-800">{tile.title}</p>
              <p className="mt-1 text-sm text-slate-600">{tile.text}</p>
            </Link>
          ))}
      </div>

      {me.school_year && (
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          <Card>
            <h2 className="mb-2 font-semibold">TKB đang ban hành</h2>
            {active.length === 0 ? (
              <p className="text-sm text-slate-500">Chưa có TKB nào được ban hành.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {active.map((t) => (
                  <li key={t.id} className="flex flex-wrap items-center gap-2">
                    <Badge tone="green">{TIMETABLE_STATUS_LABELS[t.status]}</Badge>
                    <span className="font-medium">{LEVEL_LABELS[t.school_level]}</span>
                    <span className="text-slate-600">
                      số {t.code}, áp dụng từ {formatDate(t.effective_from)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {can(me, PERM.catalogWrite) && (
            <Card>
              <h2 className="mb-2 font-semibold">Định mức tiết dạy</h2>
              {warnings.isPending ? (
                <p className="text-sm text-slate-500">Đang tính…</p>
              ) : loadIssues === 0 ? (
                <p className="text-sm text-green-700">Mọi GV đều đúng định mức.</p>
              ) : (
                <p className="text-sm">
                  <span className="font-semibold text-amber-700">{loadIssues} GV</span> thiếu hoặc
                  vượt định mức.{' '}
                  <Link to="/danh-muc/dinh-muc" className="font-medium text-blue-700 underline">
                    Xem chi tiết
                  </Link>
                </p>
              )}
            </Card>
          )}
        </div>
      )}

      <HealthBadge className="mt-6" />
    </div>
  );
}

/** Danh sách TKB gốc theo trạng thái: Chờ duyệt (HT), bản nháp (PHT; Tổ trưởng: bản được mời
 * góp ý), Đã ban hành, Hết hiệu lực. Bấm một dòng để mở. */
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';

import { PERM, can, useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { ReviewGroup, TimetableStatus } from '../../api/types.ts';
import { Alert, Badge, Card, EmptyState, PageHeader, Spinner } from '../../components/ui.tsx';
import { formatDate, formatDateTimeShort } from '../../lib/datetime.ts';
import { LEVEL_SHORT, TIMETABLE_STATUS_TONE } from '../../lib/labels.ts';

const SECTIONS: { status: TimetableStatus; title: string }[] = [
  { status: 'pending', title: 'Chờ duyệt' },
  { status: 'draft', title: 'Bản nháp' },
  { status: 'published', title: 'Đang ban hành' },
  { status: 'expired', title: 'Hết hiệu lực (gần đây)' },
];

function Row({ g }: { g: ReviewGroup }) {
  return (
    <li>
      <Link
        to={`/ban-nhap/${g.group_id}`}
        className="block rounded-xl border border-slate-200 px-4 py-3 hover:border-blue-300 hover:bg-blue-50/40"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-semibold text-slate-900">
            {g.levels.map((l) => LEVEL_SHORT[l]).join(' + ')} · {g.codes.join(' + ')}
          </p>
          <div className="flex flex-wrap gap-1.5">
            <Badge tone={TIMETABLE_STATUS_TONE[g.status]}>{g.status_label}</Badge>
            {g.status === 'draft' && g.review_requested_at && (
              <Badge tone="blue">Đã mời góp ý</Badge>
            )}
            {g.status === 'draft' && g.return_reason && <Badge tone="red">Bị trả lại</Badge>}
            {g.open_comments > 0 && <Badge tone="amber">💬 {g.open_comments} góp ý</Badge>}
          </div>
        </div>
        <p className="mt-1 text-sm text-slate-600">
          Áp dụng từ {formatDate(g.effective_from)}
          {g.created_by_name && ` · tạo bởi ${g.created_by_name}`}
          {g.submitted_at &&
            g.status === 'pending' &&
            ` · ${g.submitted_by_name ?? ''} trình lúc ${formatDateTimeShort(g.submitted_at)}`}
          {g.published_at &&
            g.status !== 'draft' &&
            g.status !== 'pending' &&
            ` · ban hành ${formatDateTimeShort(g.published_at)}`}
        </p>
        {g.status === 'draft' && g.return_reason && (
          <p className="mt-1 text-sm text-red-800">Lý do trả lại: {g.return_reason}</p>
        )}
      </Link>
    </li>
  );
}

export default function ReviewListPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const groups = useQuery({
    queryKey: ['timetable-reviews', yearId],
    queryFn: () => api.get<ReviewGroup[]>(`/api/school-years/${yearId}/timetable-reviews`),
    enabled: Boolean(yearId),
  });
  const approver = can(me, PERM.timetableApprove);
  const solver = can(me, PERM.timetableSolve);

  const intro = approver
    ? 'Bản chờ duyệt cần Hiệu trưởng xem, rồi duyệt và ban hành (gán số hiệu, ngày áp dụng) hoặc trả lại kèm lý do.'
    : solver
      ? 'Bản nháp tạo từ trang Xếp TKB. Sửa bản nháp (kéo-thả, khóa ô), mời Tổ trưởng góp ý rồi trình Hiệu trưởng duyệt.'
      : 'Bản nháp Phó Hiệu trưởng mời góp ý và bản đang chờ duyệt. Bạn xem và góp ý, không sửa được.';

  return (
    <div className="space-y-4">
      <PageHeader title="Duyệt TKB gốc" subtitle={intro} />
      {!yearId && <Alert tone="warning">Chưa có năm học hiện hành.</Alert>}
      {groups.isPending && yearId && <Spinner />}
      {groups.isError && <Alert tone="error">{errorMessage(groups.error)}</Alert>}
      {groups.data &&
        (groups.data.length === 0 ? (
          <EmptyState>
            {solver
              ? 'Chưa có bản nháp nào. Vào «Xếp TKB» để xếp và tạo bản nháp.'
              : 'Chưa có bản TKB nào cần bạn xem.'}
          </EmptyState>
        ) : (
          SECTIONS.map(({ status, title }) => {
            const items = groups.data.filter((g) => g.status === status);
            if (items.length === 0) return null;
            return (
              <Card key={status}>
                <h2 className="text-lg font-semibold">
                  {title}{' '}
                  <span className="text-sm font-normal text-slate-500">({items.length})</span>
                </h2>
                {status === 'pending' && approver && (
                  <p className="mt-1 text-sm text-amber-800">Cần bạn duyệt.</p>
                )}
                <ul className="mt-3 space-y-2">
                  {items.map((g) => (
                    <Row key={g.group_id} g={g} />
                  ))}
                </ul>
              </Card>
            );
          })
        ))}
    </div>
  );
}

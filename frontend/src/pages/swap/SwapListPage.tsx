/** Đổi giờ: GV tạo đề nghị đổi giờ cho một tuần (sau khi đã trao đổi với GV khác), xem các đề
 * nghị của mình; PHT/HT xem các đề nghị đã gửi để duyệt. */
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { PERM, can, useMe } from '../../api/auth.ts';
import { ApiError, api, errorMessage } from '../../api/client.ts';
import type { SwapBrief, SwapDetail } from '../../api/types.ts';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { formatDateTimeShort } from '../../lib/datetime.ts';
import { LEVEL_SHORT } from '../../lib/labels.ts';
import { addDays, todayIso, weekStartOf, weekText } from '../../lib/week.ts';

const STATUS_TONE = {
  draft: 'slate',
  submitted: 'amber',
  approved: 'green',
  returned: 'red',
} as const;

function RequestList({ items, showTeacher }: { items: SwapBrief[]; showTeacher: boolean }) {
  if (items.length === 0) return <EmptyState>Chưa có đề nghị nào.</EmptyState>;
  return (
    <ul className="divide-y divide-slate-100">
      {items.map((r) => (
        <li key={r.id}>
          <Link
            to={`/doi-gio/${r.id}`}
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg px-2 py-3 hover:bg-blue-50"
          >
            <span>
              <span className="font-medium">
                {showTeacher && `${r.teacher_name} · `}Tuần {r.week_label}
              </span>{' '}
              <span className="text-sm text-slate-500">
                ({LEVEL_SHORT[r.school_level]}) · {r.ops_count} lần đổi
                {r.submitted_at && ` · gửi lúc ${formatDateTimeShort(r.submitted_at)}`}
              </span>
              {r.status === 'returned' && r.return_reason && (
                <span className="block text-sm text-red-700">Lý do trả lại: {r.return_reason}</span>
              )}
            </span>
            <Badge tone={STATUS_TONE[r.status]}>{r.status_label}</Badge>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default function SwapListPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const navigate = useNavigate();
  const isTeacher = Boolean(me?.teacher) && can(me, PERM.swapRequest);
  const isReviewer = can(me, PERM.weeklyView) || can(me, PERM.weeklyManage);
  const thisWeek = weekStartOf(todayIso());
  const weeks = [0, 7, 14, 21].map((d) => addDays(thisWeek, d));
  const [week, setWeek] = useState(weeks[1]);
  const [level, setLevel] = useState('');

  const mine = useQuery({
    queryKey: ['swap-requests', yearId, 'mine'],
    queryFn: () =>
      api.get<SwapBrief[]>(`/api/school-years/${yearId}/swap-requests`, { scope: 'mine' }),
    enabled: Boolean(yearId) && isTeacher,
  });
  const review = useQuery({
    queryKey: ['swap-requests', yearId, 'review'],
    queryFn: () =>
      api.get<SwapBrief[]>(`/api/school-years/${yearId}/swap-requests`, { scope: 'review' }),
    enabled: Boolean(yearId) && isReviewer,
  });
  const create = useMutation({
    mutationFn: () =>
      api.post<SwapDetail>(`/api/school-years/${yearId}/swap-requests`, {
        week_start: week,
        ...(level ? { school_level: level } : {}),
      }),
    onSuccess: (req) => navigate(`/doi-gio/${req.id}`),
    onError: (error) => {
      // Đã có đề nghị cho tuần này: mở đề nghị đó
      if (error instanceof ApiError && error.code?.startsWith('exists:')) {
        navigate(`/doi-gio/${error.code.slice('exists:'.length)}`);
      }
    },
  });

  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Đổi giờ"
        subtitle={
          isTeacher
            ? 'Đã trao đổi với GV khác để đổi giờ trong một tuần? Lập đề nghị rồi gửi PHT duyệt.'
            : 'Đề nghị đổi giờ của GV gửi PHT duyệt.'
        }
      />
      {isTeacher && (
        <Card>
          <h2 className="text-lg font-semibold">Lập đề nghị đổi giờ</h2>
          <p className="mt-1 text-sm text-slate-600">
            Chọn tuần cần đổi. Trên lưới TKB của tuần đó, kéo tiết <strong>của bạn</strong> sang ô
            khác; thả vào ô có tiết của GV khác thì hai tiết đổi chỗ. Lưu nháp tự động; xong thì bấm
            «Gửi PHT duyệt». GV bị đổi tiết chỉ nhận thông báo, không phải bấm xác nhận.
          </p>
          <form
            className="mt-3 flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              create.mutate();
            }}
          >
            <Field label="Tuần">
              <select className={inputClass} value={week} onChange={(e) => setWeek(e.target.value)}>
                {weeks.map((w, i) => (
                  <option key={w} value={w}>
                    {weekText(w)}
                    {i === 0 ? ' (tuần này)' : i === 1 ? ' (tuần sau)' : ''}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Cấp">
              <select
                className={inputClass}
                value={level}
                onChange={(e) => setLevel(e.target.value)}
              >
                <option value="">Theo cấp tôi dạy</option>
                <option value="primary">Tiểu học</option>
                <option value="secondary">THCS</option>
              </select>
            </Field>
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? 'Đang tạo…' : 'Lập đề nghị'}
            </Button>
          </form>
          {create.isError &&
            !(create.error instanceof ApiError && create.error.code?.startsWith('exists:')) && (
              <Alert tone="error" className="mt-3">
                {errorMessage(create.error)}
              </Alert>
            )}
        </Card>
      )}
      {isTeacher && (
        <Card>
          <h2 className="mb-2 text-lg font-semibold">Đề nghị của tôi</h2>
          {mine.isPending ? (
            <Spinner />
          ) : mine.isError ? (
            <Alert tone="error">{errorMessage(mine.error)}</Alert>
          ) : (
            <RequestList items={mine.data} showTeacher={false} />
          )}
        </Card>
      )}
      {isReviewer && (
        <Card>
          <h2 className="mb-2 text-lg font-semibold">Đề nghị GV đã gửi</h2>
          {review.isPending ? (
            <Spinner />
          ) : review.isError ? (
            <Alert tone="error">{errorMessage(review.error)}</Alert>
          ) : (
            <RequestList items={review.data} showTeacher />
          )}
        </Card>
      )}
    </div>
  );
}

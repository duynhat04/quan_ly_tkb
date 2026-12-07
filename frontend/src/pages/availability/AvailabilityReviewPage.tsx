/** PHT, HT duyệt lịch bận GV; nhập hộ. Quản trị, Tổ trưởng chỉ xem (lý do hiện "bận"). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { PERM, can, useMe } from '../../api/auth.ts';
import { useCatalog } from '../../api/catalog.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { Availability, Strength, Teacher } from '../../api/types.ts';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import {
  APPROVAL_LABELS,
  APPROVAL_TONE,
  DEFAULT_WEIGHTS,
  STRENGTH_LABELS,
} from '../../lib/labels.ts';
import { AvailabilityForm } from './AvailabilityForm.tsx';

const FILTERS = [
  ['pending', 'Chờ duyệt'],
  ['approved', 'Đã duyệt'],
  ['rejected', 'Từ chối'],
  ['', 'Tất cả'],
] as const;

export default function AvailabilityReviewPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<string>('pending');
  const [teacherId, setTeacherId] = useState('');
  const [editing, setEditing] = useState<Availability | 'new' | null>(null);
  const [reviewing, setReviewing] = useState<Availability | null>(null);
  const reviewer = can(me, PERM.availabilityReview);

  const teachers = useCatalog<Teacher>(yearId, 'teachers');
  const items = useQuery({
    queryKey: ['availability', yearId, 'all', status, teacherId],
    queryFn: () =>
      api.get<Availability[]>(`/api/school-years/${yearId}/availability`, {
        status,
        teacher_id: teacherId,
      }),
    enabled: Boolean(yearId),
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['availability', yearId] });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/api/availability/${id}`),
    onSuccess: refresh,
  });

  if (!me) return null;
  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;
  const sortedTeachers = [...(teachers.data ?? [])].sort((a, b) =>
    a.code.localeCompare(b.code, 'vi', { numeric: true }),
  );

  return (
    <div>
      <PageHeader
        title="Lịch bận giáo viên"
        subtitle={
          reviewer
            ? 'Duyệt lịch bận, nguyện vọng GV gửi lên. Mục đã duyệt tự vào các bộ điều kiện xếp TKB.'
            : 'Chỉ xem. Lý do bận cá nhân chỉ Phó Hiệu trưởng, Hiệu trưởng xem được.'
        }
        actions={reviewer && <Button onClick={() => setEditing('new')}>+ Nhập hộ GV</Button>}
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="inline-flex rounded-xl bg-slate-200 p-1">
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => setStatus(value)}
              className={cx(
                'rounded-lg px-3 py-1.5 text-sm font-medium',
                status === value ? 'bg-white text-blue-800 shadow-sm' : 'text-slate-600',
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <select
          className={cx(inputClass, 'w-auto py-1.5')}
          value={teacherId}
          onChange={(e) => setTeacherId(e.target.value)}
          aria-label="Lọc theo GV"
        >
          <option value="">Mọi GV</option>
          {sortedTeachers.map((t) => (
            <option key={t.id} value={t.id}>
              {t.code} – {t.full_name}
            </option>
          ))}
        </select>
      </div>
      {remove.isError && <Alert tone="error">{errorMessage(remove.error)}</Alert>}
      {items.isPending ? (
        <Spinner />
      ) : items.isError ? (
        <Alert tone="error">{errorMessage(items.error)}</Alert>
      ) : items.data.length === 0 ? (
        <EmptyState>Không có mục nào.</EmptyState>
      ) : (
        <div className="grid gap-2 lg:grid-cols-2">
          {items.data.map((item) => (
            <Card key={item.id} className="p-3 sm:p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm text-slate-600">
                    {item.teacher_name} ({item.teacher_code})
                  </p>
                  <p className="font-medium">{item.summary}</p>
                  <p className="text-sm text-slate-600">
                    {item.source_label}
                    {item.status === 'approved' && ` · ${STRENGTH_LABELS[item.strength]}`}
                    {item.status === 'approved' && item.weight > 0 && ` (trọng số ${item.weight})`}
                  </p>
                  {item.reason && <p className="mt-1 text-sm">Lý do: {item.reason}</p>}
                  {item.reason_hidden && (
                    <p className="mt-1 text-sm text-slate-500">Lý do: (ẩn – chỉ PHT, HT xem)</p>
                  )}
                  {item.review_note && (
                    <p className="mt-1 text-sm text-slate-700">Ghi chú duyệt: {item.review_note}</p>
                  )}
                </div>
                <Badge tone={APPROVAL_TONE[item.status]}>{APPROVAL_LABELS[item.status]}</Badge>
              </div>
              {(item.can_review || item.can_edit) && (
                <div className="mt-2 flex flex-wrap gap-2">
                  {item.can_review && item.status !== 'approved' && (
                    <Button size="sm" onClick={() => setReviewing(item)}>
                      Duyệt / Từ chối
                    </Button>
                  )}
                  {item.can_review && item.status === 'approved' && (
                    <Button size="sm" variant="secondary" onClick={() => setReviewing(item)}>
                      Đổi mức / Từ chối
                    </Button>
                  )}
                  {item.can_edit && (
                    <Button size="sm" variant="secondary" onClick={() => setEditing(item)}>
                      Sửa
                    </Button>
                  )}
                  {item.can_edit && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        if (window.confirm('Xóa mục lịch bận này?')) remove.mutate(item.id);
                      }}
                    >
                      Xóa
                    </Button>
                  )}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
      {editing && (
        <AvailabilityForm
          yearId={yearId}
          item={editing === 'new' ? undefined : editing}
          teachers={sortedTeachers}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            refresh();
          }}
        />
      )}
      {reviewing && (
        <ReviewDialog
          item={reviewing}
          onClose={() => setReviewing(null)}
          onDone={() => {
            setReviewing(null);
            refresh();
          }}
        />
      )}
    </div>
  );
}

function ReviewDialog({
  item,
  onClose,
  onDone,
}: {
  item: Availability;
  onClose: () => void;
  onDone: () => void;
}) {
  const [strength, setStrength] = useState<Strength>(item.strength);
  const [weight, setWeight] = useState(item.weight ? String(item.weight) : '');
  const [note, setNote] = useState(item.review_note ?? '');
  const review = useMutation({
    mutationFn: (decision: 'approve' | 'reject') =>
      api.post(`/api/availability/${item.id}/review`, {
        decision,
        strength,
        weight: strength === 'required' ? null : Number(weight) || null,
        note: note.trim() || null,
      }),
    onSuccess: onDone,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    review.mutate('approve');
  };
  return (
    <Modal open title="Duyệt lịch bận" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <p className="text-sm">
          <span className="font-medium">{item.teacher_name}</span>: {item.summary}
        </p>
        {item.reason && <p className="text-sm text-slate-700">Lý do: {item.reason}</p>}
        {review.isError && <Alert tone="error">{errorMessage(review.error)}</Alert>}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Mức khi xếp TKB" hint="Bắt buộc: không bao giờ xếp vào giờ bận.">
            <select
              className={inputClass}
              value={strength}
              onChange={(e) => setStrength(e.target.value as Strength)}
            >
              {Object.entries(STRENGTH_LABELS).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          {strength !== 'required' && (
            <Field label="Trọng số" hint="1–1000, càng lớn càng được ưu tiên">
              <input
                type="number"
                className={inputClass}
                min={1}
                max={1000}
                value={weight}
                placeholder={String(DEFAULT_WEIGHTS[strength])}
                onChange={(e) => setWeight(e.target.value)}
              />
            </Field>
          )}
        </div>
        <Field label="Ghi chú cho GV">
          <textarea
            className={inputClass}
            rows={2}
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </Field>
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            variant="danger"
            disabled={review.isPending}
            onClick={() => review.mutate('reject')}
          >
            Từ chối
          </Button>
          <Button type="submit" disabled={review.isPending}>
            Duyệt
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/** GV tự đăng ký lịch bận, nguyện vọng (dùng chủ yếu trên điện thoại). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { Availability } from '../../api/types.ts';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Spinner,
} from '../../components/ui.tsx';
import { APPROVAL_LABELS, APPROVAL_TONE } from '../../lib/labels.ts';
import { AvailabilityForm } from './AvailabilityForm.tsx';

const MAX_PREFERENCES = 3;

export default function MyAvailabilityPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Availability | 'new' | null>(null);
  const key = ['availability', yearId, 'mine'];

  const items = useQuery({
    queryKey: key,
    queryFn: () =>
      api.get<Availability[]>(`/api/school-years/${yearId}/availability`, { mine: true }),
    enabled: Boolean(yearId && me?.teacher),
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/api/availability/${id}`),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['availability', yearId] }),
  });

  if (!me) return null;
  if (!yearId || !me.teacher) {
    return (
      <Alert tone="warning" title="Tài khoản chưa gắn với giáo viên">
        Liên hệ Quản trị để gắn tài khoản với hồ sơ GV của năm học hiện hành.
      </Alert>
    );
  }

  const preferences = (items.data ?? []).filter(
    (i) => i.source === 'preference' && i.status !== 'rejected',
  ).length;

  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title="Lịch bận của tôi"
        subtitle="Khai báo lịch bận, nguyện vọng để Ban giám hiệu xếp TKB phù hợp."
      />
      <Button className="mb-3 w-full sm:w-auto" onClick={() => setEditing('new')}>
        + Đăng ký lịch bận / nguyện vọng
      </Button>
      <p className="mb-3 text-sm text-slate-600">
        Nguyện vọng cá nhân: {preferences}/{MAX_PREFERENCES}
      </p>
      {remove.isError && <Alert tone="error">{errorMessage(remove.error)}</Alert>}
      {items.isPending ? (
        <Spinner />
      ) : items.isError ? (
        <Alert tone="error">{errorMessage(items.error)}</Alert>
      ) : items.data.length === 0 ? (
        <EmptyState>Bạn chưa đăng ký lịch bận nào.</EmptyState>
      ) : (
        <div className="space-y-2">
          {items.data.map((item) => (
            <Card key={item.id} className="p-3 sm:p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-medium">{item.summary}</p>
                  <p className="text-sm text-slate-600">{item.source_label}</p>
                  {item.reason && <p className="mt-1 text-sm">Lý do: {item.reason}</p>}
                  {item.review_note && (
                    <p className="mt-1 text-sm text-slate-700">Ghi chú duyệt: {item.review_note}</p>
                  )}
                </div>
                <Badge tone={APPROVAL_TONE[item.status]}>{APPROVAL_LABELS[item.status]}</Badge>
              </div>
              {item.can_edit && (
                <div className="mt-2 flex gap-2">
                  <Button size="sm" variant="secondary" onClick={() => setEditing(item)}>
                    Sửa
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={remove.isPending}
                    onClick={() => {
                      if (window.confirm('Xóa mục lịch bận này?')) remove.mutate(item.id);
                    }}
                  >
                    Xóa
                  </Button>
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
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            void queryClient.invalidateQueries({ queryKey: ['availability', yearId] });
          }}
        />
      )}
    </div>
  );
}

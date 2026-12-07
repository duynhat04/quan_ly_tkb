/** Sự kiện của trường: GV tham gia được tính là bận trong thời gian sự kiện. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { PERM, can, useMe } from '../api/auth.ts';
import { api, errorMessage } from '../api/client.ts';
import type { SchoolEvent, ScopeSpec, TimeSpec } from '../api/types.ts';
import { ScopePicker, TimePicker } from '../components/pickers.tsx';
import { cleanScope, cleanTime } from '../lib/spec.ts';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  Spinner,
  inputClass,
} from '../components/ui.tsx';
import { formatDate, parseDateInput } from '../lib/datetime.ts';

export default function EventsPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<SchoolEvent | 'new' | null>(null);
  const canManage = can(me, PERM.eventsManage);

  const events = useQuery({
    queryKey: ['events', yearId],
    queryFn: () => api.get<SchoolEvent[]>(`/api/school-years/${yearId}/events`),
    enabled: Boolean(yearId),
  });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['events', yearId] });
    void queryClient.invalidateQueries({ queryKey: ['availability', yearId] });
  };
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/api/events/${id}`),
    onSuccess: refresh,
  });

  if (!me) return null;
  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;

  return (
    <div>
      <PageHeader
        title="Sự kiện của trường"
        subtitle="Hội diễn, ngoại khóa, kiểm tra… GV tham gia tự được tính là bận trong thời gian sự kiện."
        actions={canManage && <Button onClick={() => setEditing('new')}>+ Thêm sự kiện</Button>}
      />
      {remove.isError && <Alert tone="error">{errorMessage(remove.error)}</Alert>}
      {events.isPending ? (
        <Spinner />
      ) : events.isError ? (
        <Alert tone="error">{errorMessage(events.error)}</Alert>
      ) : events.data.length === 0 ? (
        <EmptyState>Chưa có sự kiện nào.</EmptyState>
      ) : (
        <div className="grid gap-2 lg:grid-cols-2">
          {events.data.map((event) => (
            <Card key={event.id} className="p-3 sm:p-4">
              <p className="font-medium">{event.summary}</p>
              <p className="text-sm text-slate-600">Lớp nghỉ học: {event.classes_text}</p>
              <p className="text-sm text-slate-600">
                GV tham gia:{' '}
                {event.teacher_names.length ? event.teacher_names.join(', ') : 'chưa chọn'}
              </p>
              {event.note && <p className="mt-1 text-sm">{event.note}</p>}
              {event.can_edit && (
                <div className="mt-2 flex gap-2">
                  <Button size="sm" variant="secondary" onClick={() => setEditing(event)}>
                    Sửa
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      if (window.confirm(`Xóa sự kiện “${event.title}”?`)) remove.mutate(event.id);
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
        <EventForm
          yearId={yearId}
          event={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            refresh();
          }}
        />
      )}
    </div>
  );
}

function EventForm({
  yearId,
  event,
  onClose,
  onSaved,
}: {
  yearId: number;
  event?: SchoolEvent;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [title, setTitle] = useState(event?.title ?? '');
  const [dateFrom, setDateFrom] = useState(formatDate(event?.date_from));
  const [dateTo, setDateTo] = useState(formatDate(event?.date_to));
  const [time, setTime] = useState<TimeSpec>(event?.time ?? {});
  const [scope, setScope] = useState<ScopeSpec>(event?.scope ?? {});
  const [teachers, setTeachers] = useState<ScopeSpec>({ teacher_ids: event?.teacher_ids ?? [] });
  const [note, setNote] = useState(event?.note ?? '');
  const [localError, setLocalError] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      event
        ? api.put(`/api/events/${event.id}`, body)
        : api.post(`/api/school-years/${yearId}/events`, body),
    onSuccess: onSaved,
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const start = parseDateInput(dateFrom);
    const end = dateTo.trim() ? parseDateInput(dateTo) : start;
    if (!start || !end) return setLocalError('Ngày phải có dạng dd/mm/yyyy.');
    setLocalError(null);
    save.mutate({
      title: title.trim(),
      date_from: start,
      date_to: end,
      time: cleanTime({ ...time, days: [] }),
      scope: cleanScope(scope),
      teacher_ids: teachers.teacher_ids ?? [],
      note: note.trim() || null,
    });
  };

  return (
    <Modal open wide title={event ? 'Sửa sự kiện' : 'Thêm sự kiện'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {(localError || save.isError) && (
          <Alert tone="error">{localError ?? errorMessage(save.error)}</Alert>
        )}
        <Field label="Tên sự kiện *">
          <input
            className={inputClass}
            value={title}
            maxLength={200}
            required
            onChange={(e) => setTitle(e.target.value)}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Từ ngày *" hint="dd/mm/yyyy">
            <input
              className={inputClass}
              inputMode="numeric"
              required
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
            />
          </Field>
          <Field label="Đến ngày" hint="Trống = cùng ngày">
            <input
              className={inputClass}
              inputMode="numeric"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
            />
          </Field>
        </div>
        <div>
          <p className="mb-1 text-sm font-medium text-slate-700">Thời gian trong ngày</p>
          <TimePicker
            value={time}
            onChange={setTime}
            showDays={false}
            emptyText="Không chọn = cả ngày."
          />
        </div>
        <div>
          <p className="mb-1 text-sm font-medium text-slate-700">Lớp tham gia (nghỉ học)</p>
          <ScopePicker
            yearId={yearId}
            kinds={['levels', 'grades', 'class_ids']}
            value={scope}
            onChange={setScope}
            emptyText="Không chọn = không lớp nào nghỉ học."
          />
        </div>
        <div>
          <p className="mb-1 text-sm font-medium text-slate-700">GV tham gia (tính là bận)</p>
          <ScopePicker
            yearId={yearId}
            kinds={['teacher_ids']}
            value={teachers}
            onChange={setTeachers}
            emptyText="GV được chọn tự có lịch bận đã duyệt trong thời gian sự kiện."
          />
        </div>
        <Field label="Ghi chú">
          <textarea
            className={inputClass}
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? 'Đang lưu…' : 'Lưu'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

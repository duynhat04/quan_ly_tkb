/** Hộp thoại của trang TKB tuần: dạy thay / đổi phòng, thêm tiết dạy bù, chốt và công bố. */
import { useMemo, useState } from 'react';

import type { WeeklyData, WeeklyEntry } from '../../api/types.ts';
import { Alert, Button, Field, Modal, inputClass } from '../../components/ui.tsx';
import { cellText } from '../../lib/gridModel.ts';
import { DAYS, DAY_LABELS, SESSION_LABELS } from '../../lib/labels.ts';
import { dayDateShort } from '../../lib/week.ts';

function Actions({
  onClose,
  busy,
  label,
  disabled,
}: {
  onClose: () => void;
  busy: boolean;
  label: string;
  disabled?: boolean;
}) {
  return (
    <div className="mt-4 flex flex-wrap justify-end gap-2">
      <Button variant="secondary" onClick={onClose}>
        Hủy
      </Button>
      <Button type="submit" disabled={busy || disabled}>
        {busy ? 'Đang lưu…' : label}
      </Button>
    </div>
  );
}

/** GV đang có tiết (cùng cấp) ở ô thứ–tiết này, trừ chính tiết đang sửa. */
function busyTeachers(data: WeeklyData, day: number, periodId: number, except?: number) {
  return new Set(
    data.entries
      .filter(
        (e) =>
          e.day === day &&
          e.period_id === periodId &&
          !e.cancelled &&
          e.id !== except &&
          e.teacher_id,
      )
      .map((e) => e.teacher_id!),
  );
}

export function EntryDialog({
  entry,
  data,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  entry: WeeklyEntry;
  data: WeeklyData;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (body: Record<string, unknown>) => void;
}) {
  const [teacher, setTeacher] = useState(entry.teacher_id ? String(entry.teacher_id) : '');
  const [room, setRoom] = useState(entry.room_id ? String(entry.room_id) : '');
  const occupied = useMemo(
    () => busyTeachers(data, entry.day, entry.period_id, entry.id),
    [data, entry],
  );
  const original = entry.original_teacher_id ?? entry.teacher_id;
  const originalName = data.lookup.teachers.find((t) => t.id === original)?.name;
  const subject = data.lookup.subjects.find((s) => s.id === entry.subject_id)?.name;

  return (
    <Modal open title="Dạy thay / đổi phòng" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const body: Record<string, unknown> = {};
          const teacherId = teacher ? Number(teacher) : null;
          const roomId = room ? Number(room) : null;
          if (teacherId !== entry.teacher_id) body.teacher_id = teacherId;
          if (roomId !== entry.room_id) body.room_id = roomId;
          if (Object.keys(body).length === 0) return onClose();
          onSubmit(body);
        }}
      >
        <p className="text-sm text-slate-700">
          {cellText(data.lookup, entry)} ({dayDateShort(data.week_start, entry.day)}) – {subject}.
          GV theo TKB gốc: <strong>{originalName ?? 'chưa phân công'}</strong>.
        </p>
        <Field
          label="GV dạy tiết này"
          className="mt-3"
          hint="Chọn GV khác để phân công dạy thay; chọn lại GV theo TKB gốc để bỏ dạy thay. GV đang có tiết ở giờ này được đánh dấu."
        >
          <select
            className={inputClass}
            value={teacher}
            onChange={(e) => setTeacher(e.target.value)}
          >
            <option value="">— Chưa có người dạy (cần dạy thay) —</option>
            {data.lookup.teachers.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.code}){t.id === original ? ' – GV theo TKB gốc' : ''}
                {occupied.has(t.id) ? ' – đang có tiết giờ này' : ''}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Phòng" className="mt-3">
          <select className={inputClass} value={room} onChange={(e) => setRoom(e.target.value)}>
            <option value="">— Không ghi phòng —</option>
            {data.lookup.rooms.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} ({r.code})
              </option>
            ))}
          </select>
        </Field>
        {teacher && occupied.has(Number(teacher)) && (
          <Alert tone="warning" className="mt-3">
            GV này đang có tiết khác ở cùng giờ: lưu vẫn được nhưng sẽ báo vi phạm (ô đỏ).
          </Alert>
        )}
        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}
        <Actions onClose={onClose} busy={busy} label="Lưu" />
      </form>
    </Modal>
  );
}

export function MakeupDialog({
  data,
  classId,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  data: WeeklyData;
  classId: number | null;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (body: Record<string, unknown>) => void;
}) {
  const [cls, setCls] = useState(String(classId ?? data.lookup.classes[0]?.id ?? ''));
  const [day, setDay] = useState(String(data.editable_days[0] ?? 1));
  const [period, setPeriod] = useState('');
  const [subject, setSubject] = useState('');
  const [teacher, setTeacher] = useState('');
  const [note, setNote] = useState('Dạy bù');
  const used = new Set(
    data.entries
      .filter((e) => e.class_id === Number(cls) && e.day === Number(day) && !e.cancelled)
      .map((e) => e.period_id),
  );
  const free = data.lookup.periods.filter((p) => !used.has(p.id));
  const occupied = period ? busyTeachers(data, Number(day), Number(period)) : new Set<number>();

  return (
    <Modal open title="Thêm tiết dạy bù" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit({
            class_id: Number(cls),
            day: Number(day),
            period_id: Number(period),
            subject_id: Number(subject),
            teacher_id: teacher ? Number(teacher) : null,
            note: note.trim() || null,
          });
        }}
      >
        <p className="text-sm text-slate-700">
          Thêm một tiết vào ô trống của lớp trong tuần này (không đổi TKB gốc).
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label="Lớp">
            <select className={inputClass} value={cls} onChange={(e) => setCls(e.target.value)}>
              {data.lookup.classes.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Thứ">
            <select className={inputClass} value={day} onChange={(e) => setDay(e.target.value)}>
              {DAYS.filter((d) => data.editable_days.includes(d)).map((d) => (
                <option key={d} value={d}>
                  {DAY_LABELS[d]} ({dayDateShort(data.week_start, d)})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Tiết (ô trống của lớp)">
            <select
              className={inputClass}
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              required
            >
              <option value="">— Chọn tiết —</option>
              {free.map((p) => (
                <option key={p.id} value={p.id}>
                  {SESSION_LABELS[p.session]} tiết {p.period_number} ({p.start_time})
                </option>
              ))}
            </select>
          </Field>
          <Field label="Môn">
            <select
              className={inputClass}
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              required
            >
              <option value="">— Chọn môn —</option>
              {data.lookup.subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="GV dạy">
            <select
              className={inputClass}
              value={teacher}
              onChange={(e) => setTeacher(e.target.value)}
            >
              <option value="">— Chưa phân công —</option>
              {data.lookup.teachers.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} ({t.code}){occupied.has(t.id) ? ' – đang có tiết giờ này' : ''}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Ghi chú">
            <input
              className={inputClass}
              value={note}
              maxLength={300}
              onChange={(e) => setNote(e.target.value)}
            />
          </Field>
        </div>
        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}
        <Actions onClose={onClose} busy={busy} label="Thêm tiết" disabled={!period || !subject} />
      </form>
    </Modal>
  );
}

export function PublishDialog({
  data,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  data: WeeklyData;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: () => void;
}) {
  const needs = data.changes.filter((c) => c.kind === 'needs_substitute').length;
  const pending = data.swap_requests.filter((r) => r.status === 'submitted').length;
  return (
    <Modal open title="Chốt và công bố TKB tuần" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit();
        }}
      >
        <div className="space-y-2 text-sm text-slate-700">
          <p>
            TKB tuần {data.week_label} có <strong>{data.changes.length}</strong> tiết thay đổi so
            với TKB gốc. Sau khi chốt, GV có tiết trong tuần nhận thông báo trong app; trang TKB của
            GV, trang tra cứu và link lớp hiện TKB tuần này.
          </p>
          {needs > 0 && (
            <Alert tone="warning">
              Còn {needs} tiết chưa có người dạy thay (vẫn chốt được, sửa sau cũng được).
            </Alert>
          )}
          {data.check && !data.check.hard_ok && (
            <Alert tone="warning">
              Còn {data.check.hard_violations} vi phạm điều kiện bắt buộc (ô đỏ).
            </Alert>
          )}
          {pending > 0 && (
            <Alert tone="info">
              Còn {pending} đề nghị đổi giờ chờ duyệt; duyệt sau khi chốt thì áp ngay vào TKB tuần.
            </Alert>
          )}
        </div>
        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}
        <Actions onClose={onClose} busy={busy} label="Chốt và công bố" />
      </form>
    </Modal>
  );
}

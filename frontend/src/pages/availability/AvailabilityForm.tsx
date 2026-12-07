/** Biểu mẫu đăng ký lịch bận: GV tự đăng ký (chờ duyệt) hoặc PHT/HT nhập hộ (có hiệu lực ngay). */
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { api, errorMessage } from '../../api/client.ts';
import type { Availability, Strength, Teacher, TimeSpec } from '../../api/types.ts';
import { TimePicker } from '../../components/pickers.tsx';
import { cleanTime } from '../../lib/spec.ts';
import { Alert, Button, Field, Modal, inputClass } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDate, parseDateInput } from '../../lib/datetime.ts';
import { AVAILABILITY_SOURCE_LABELS, DEFAULT_WEIGHTS, STRENGTH_LABELS } from '../../lib/labels.ts';
import { useDebounced } from '../../lib/useDebounced.ts';

const SOURCES = ['fixed_duty', 'official_trip', 'preference', 'priority_regime'] as const;

export function AvailabilityForm({
  yearId,
  item,
  teachers,
  onClose,
  onSaved,
}: {
  yearId: number;
  item?: Availability;
  /** Có danh sách GV: người duyệt nhập hộ (chọn GV, chọn mức) */
  teachers?: Teacher[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const reviewer = Boolean(teachers);
  const [teacherId, setTeacherId] = useState(item ? String(item.teacher_id) : '');
  const [source, setSource] = useState(item?.source ?? 'fixed_duty');
  const [recurrence, setRecurrence] = useState<'weekly' | 'dated'>(item?.recurrence ?? 'weekly');
  const [time, setTime] = useState<TimeSpec>(item?.time ?? {});
  const [dateFrom, setDateFrom] = useState(formatDate(item?.date_from));
  const [dateTo, setDateTo] = useState(formatDate(item?.date_to));
  const [reason, setReason] = useState(item?.reason ?? '');
  const [strength, setStrength] = useState<Strength>(item?.strength ?? 'required');
  const [weight, setWeight] = useState(item?.weight ? String(item.weight) : '');
  const [localError, setLocalError] = useState<string | null>(null);

  const start = dateFrom.trim() ? parseDateInput(dateFrom) : null;
  const end = dateTo.trim() ? parseDateInput(dateTo) : null;
  const preview = useDebounced({
    source,
    recurrence,
    time: cleanTime(time),
    date_from: start,
    date_to: end ?? start,
  });
  const sentence = useQuery({
    queryKey: ['availability-describe', yearId, preview],
    queryFn: () =>
      api.post<{ text: string }>(`/api/school-years/${yearId}/availability/describe`, preview),
    staleTime: 60_000,
  });

  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      item
        ? api.put(`/api/availability/${item.id}`, body)
        : api.post(`/api/school-years/${yearId}/availability`, body),
    onSuccess: onSaved,
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if ((dateFrom.trim() && !start) || (dateTo.trim() && !end)) {
      return setLocalError('Ngày phải có dạng dd/mm/yyyy.');
    }
    if (recurrence === 'dated' && !start) return setLocalError('Chọn ngày bận.');
    if (reviewer && !item && !teacherId) return setLocalError('Chọn giáo viên.');
    setLocalError(null);
    save.mutate({
      teacher_id: teacherId ? Number(teacherId) : null,
      source,
      recurrence,
      time: cleanTime(time),
      date_from: start,
      date_to: recurrence === 'dated' ? (end ?? start) : end,
      reason: reason.trim() || null,
      ...(reviewer
        ? { strength, weight: strength === 'required' ? null : Number(weight) || null }
        : {}),
    });
  };

  return (
    <Modal open title={item ? 'Sửa lịch bận' : 'Đăng ký lịch bận'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {(localError || save.isError) && (
          <Alert tone="error">{localError ?? errorMessage(save.error)}</Alert>
        )}
        {reviewer && (
          <Field label="Giáo viên *">
            <select
              className={inputClass}
              value={teacherId}
              disabled={Boolean(item)}
              onChange={(e) => setTeacherId(e.target.value)}
            >
              <option value="">— Chọn GV —</option>
              {teachers!.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.code} – {t.full_name}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Loại">
          <select
            className={inputClass}
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              if (reviewer) setStrength(e.target.value === 'preference' ? 'medium' : 'required');
            }}
          >
            {SOURCES.map((s) => (
              <option key={s} value={s}>
                {AVAILABILITY_SOURCE_LABELS[s]}
              </option>
            ))}
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-2" role="radiogroup">
          {(
            [
              ['weekly', 'Hằng tuần'],
              ['dated', 'Ngày cụ thể'],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={recurrence === value}
              onClick={() => setRecurrence(value)}
              className={cx(
                'rounded-xl border px-3 py-2 text-sm font-medium',
                recurrence === value
                  ? 'border-blue-700 bg-blue-50 text-blue-800'
                  : 'border-slate-300 bg-white',
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <TimePicker
          value={time}
          onChange={setTime}
          showDays={recurrence === 'weekly'}
          emptyText={
            recurrence === 'weekly'
              ? 'Chọn thứ và buổi bận. Chỉ chọn thứ = bận cả ngày đó.'
              : 'Không chọn buổi = bận cả ngày.'
          }
        />
        <div className="grid grid-cols-2 gap-3">
          <Field label={recurrence === 'dated' ? 'Từ ngày *' : 'Áp dụng từ ngày'} hint="dd/mm/yyyy">
            <input
              className={inputClass}
              inputMode="numeric"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              placeholder={recurrence === 'weekly' ? 'Đầu năm học' : ''}
            />
          </Field>
          <Field label="Đến ngày" hint="dd/mm/yyyy">
            <input
              className={inputClass}
              inputMode="numeric"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              placeholder={recurrence === 'weekly' ? 'Cuối năm học' : 'Cùng ngày'}
            />
          </Field>
        </div>
        <Field label="Lý do" hint="Chỉ Phó Hiệu trưởng, Hiệu trưởng và bạn xem được lý do.">
          <textarea
            className={inputClass}
            rows={2}
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </Field>
        {reviewer && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Mức">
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
              <Field label="Trọng số" hint="1–1000">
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
        )}
        <div className="rounded-xl bg-slate-50 px-3 py-2 text-sm">
          <span className="text-slate-500">Hệ thống hiểu là: </span>
          <span className="font-medium">{sentence.data?.text ?? '…'}</span>
        </div>
        {!reviewer && (
          <p className="text-xs text-slate-500">
            Sau khi gửi, Phó Hiệu trưởng xem và duyệt. Sửa lịch đã duyệt thì phải duyệt lại.
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? 'Đang gửi…' : reviewer ? 'Lưu' : 'Gửi'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

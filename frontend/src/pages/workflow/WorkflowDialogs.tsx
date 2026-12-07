/** Hộp thoại của quy trình duyệt: mời góp ý, trình duyệt, duyệt và ban hành, trả lại,
 * tạo bản nháp điều chỉnh từ TKB đã ban hành. */
import { useState, type ReactNode } from 'react';

import type { ConstraintSetSummary, TimetableEditor } from '../../api/types.ts';
import { Alert, Button, Field, Modal, inputClass } from '../../components/ui.tsx';
import { formatDate, parseDateInput, todayText } from '../../lib/datetime.ts';
import { LEVEL_LABELS, LEVEL_SHORT } from '../../lib/labels.ts';

function Actions({
  onClose,
  busy,
  label,
  disabled,
  variant = 'primary',
}: {
  onClose: () => void;
  busy: boolean;
  label: string;
  disabled?: boolean;
  variant?: 'primary' | 'danger';
}) {
  return (
    <div className="mt-4 flex flex-wrap justify-end gap-2">
      <Button variant="secondary" onClick={onClose}>
        Hủy
      </Button>
      <Button type="submit" variant={variant} disabled={busy || disabled}>
        {busy ? 'Đang gửi…' : label}
      </Button>
    </div>
  );
}

export function NoteDialog({
  open,
  title,
  intro,
  label,
  busy,
  error,
  blocked,
  onClose,
  onSubmit,
}: {
  open: boolean;
  title: string;
  intro: ReactNode;
  label: string;
  busy: boolean;
  error: string | null;
  blocked?: string | null;
  onClose: () => void;
  onSubmit: (note: string) => void;
}) {
  const [note, setNote] = useState('');
  return (
    <Modal open={open} title={title} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(note.trim());
        }}
      >
        <div className="space-y-3 text-sm text-slate-700">{intro}</div>
        {blocked && (
          <Alert tone="error" className="mt-3">
            {blocked}
          </Alert>
        )}
        <Field label="Ghi chú (không bắt buộc)" className="mt-3">
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={3}
            maxLength={1000}
            className={inputClass}
          />
        </Field>
        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}
        <Actions onClose={onClose} busy={busy} label={label} disabled={Boolean(blocked)} />
      </form>
    </Modal>
  );
}

export function ReturnDialog({
  open,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  open: boolean;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (reason: string) => void;
}) {
  const [reason, setReason] = useState('');
  return (
    <Modal open={open} title="Trả lại bản TKB" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(reason.trim());
        }}
      >
        <p className="text-sm text-slate-700">
          Bản TKB quay về <strong>Nháp</strong> để PHT sửa. PHT nhận thông báo kèm lý do.
        </p>
        <Field label="Lý do trả lại" className="mt-3">
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={4}
            maxLength={2000}
            required
            className={inputClass}
            placeholder="Ví dụ: Thầy Nam xin tránh chiều thứ Hai; lớp 6A có 3 tiết Toán liền nhau"
          />
        </Field>
        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}
        <Actions
          onClose={onClose}
          busy={busy}
          label="Trả lại"
          variant="danger"
          disabled={reason.trim().length < 3}
        />
      </form>
    </Modal>
  );
}

export interface PublishInput {
  timetable_id: number;
  code: string;
  effective_from: string;
}

export function ApproveDialog({
  open,
  editor,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  open: boolean;
  editor: TimetableEditor;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (items: PublishInput[]) => void;
}) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(
      editor.timetables.map((t) => [
        t.id,
        { code: t.suggested_code ?? '', date: formatDate(t.effective_from) },
      ]),
    ),
  );
  const parsed = editor.timetables.map((t) => ({
    timetable_id: t.id,
    code: values[t.id]?.code.trim() ?? '',
    effective_from: parseDateInput(values[t.id]?.date ?? ''),
  }));
  const invalid = parsed.some((p) => !p.code || !p.effective_from);
  const hardBlocked = editor.check ? !editor.check.hard_ok : true;

  return (
    <Modal open={open} title="Duyệt và ban hành TKB gốc" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (invalid) return;
          onSubmit(parsed.map((p) => ({ ...p, effective_from: p.effective_from! })));
        }}
      >
        <p className="text-sm text-slate-700">
          Sau khi ban hành, TKB <strong>không sửa được nữa</strong>. TKB đang ban hành của cùng cấp
          tự chuyển <strong>Hết hiệu lực</strong>. GV có tiết trong TKB nhận thông báo.
        </p>
        {hardBlocked && (
          <Alert tone="error" className="mt-3">
            {editor.check
              ? `Còn ${editor.check.hard_violations} vi phạm điều kiện bắt buộc: không ban hành được. Hãy trả lại để PHT sửa.`
              : 'Bản này chưa có bộ điều kiện để kiểm tra: không ban hành được.'}
          </Alert>
        )}
        <div className="mt-3 space-y-3">
          {editor.timetables.map((t) => (
            <fieldset key={t.id} className="rounded-xl border border-slate-200 p-3">
              <legend className="px-1 text-sm font-semibold">{LEVEL_LABELS[t.school_level]}</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Số hiệu" hint={`Ví dụ 02/TKB-${LEVEL_SHORT[t.school_level]}`}>
                  <input
                    value={values[t.id]?.code ?? ''}
                    onChange={(e) =>
                      setValues((v) => ({ ...v, [t.id]: { ...v[t.id], code: e.target.value } }))
                    }
                    maxLength={50}
                    required
                    className={inputClass}
                  />
                </Field>
                <Field
                  label="Ngày áp dụng"
                  hint="dd/mm/yyyy"
                  error={
                    values[t.id]?.date && !parseDateInput(values[t.id].date)
                      ? 'Ngày không hợp lệ'
                      : null
                  }
                >
                  <input
                    value={values[t.id]?.date ?? ''}
                    onChange={(e) =>
                      setValues((v) => ({ ...v, [t.id]: { ...v[t.id], date: e.target.value } }))
                    }
                    inputMode="numeric"
                    placeholder={todayText()}
                    required
                    className={inputClass}
                  />
                </Field>
              </div>
            </fieldset>
          ))}
        </div>
        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}
        <Actions
          onClose={onClose}
          busy={busy}
          label="Duyệt và ban hành"
          disabled={invalid || hardBlocked}
        />
      </form>
    </Modal>
  );
}

export function CopyDialog({
  open,
  editor,
  sets,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  open: boolean;
  editor: TimetableEditor;
  sets: ConstraintSetSummary[];
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (
    timetableId: number,
    body: { constraint_set_id: number | null; effective_from: string },
  ) => void;
}) {
  const [timetableId, setTimetableId] = useState(editor.timetables[0].id);
  const level = editor.timetables.find((t) => t.id === timetableId)?.school_level;
  const usable = sets.filter((s) => !s.school_level || s.school_level === level);
  const [setId, setSetId] = useState<number | ''>(
    usable.find((s) => s.id === editor.constraint_set_id)?.id ?? usable[0]?.id ?? '',
  );
  const [date, setDate] = useState(todayText());
  const parsedDate = parseDateInput(date);
  return (
    <Modal open={open} title="Tạo bản nháp để điều chỉnh" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!parsedDate) return;
          onSubmit(timetableId, {
            constraint_set_id: setId === '' ? null : setId,
            effective_from: parsedDate,
          });
        }}
      >
        <p className="text-sm text-slate-700">
          Chép TKB thành một bản nháp mới. Bản đang dùng giữ nguyên; khi bản mới được ban hành thì
          bản này tự hết hiệu lực.
        </p>
        {editor.timetables.length > 1 && (
          <Field label="Điều chỉnh TKB cấp" className="mt-3">
            <select
              value={timetableId}
              onChange={(e) => setTimetableId(Number(e.target.value))}
              className={inputClass}
            >
              {editor.timetables.map((t) => (
                <option key={t.id} value={t.id}>
                  {LEVEL_LABELS[t.school_level]} – {t.code}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Bộ điều kiện để kiểm tra" className="mt-3">
          <select
            value={setId}
            onChange={(e) => setSetId(e.target.value ? Number(e.target.value) : '')}
            className={inputClass}
          >
            <option value="">— Chọn sau —</option>
            {usable.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label="Ngày dự kiến áp dụng"
          hint="dd/mm/yyyy"
          error={date && !parsedDate ? 'Ngày không hợp lệ' : null}
          className="mt-3"
        >
          <input
            value={date}
            onChange={(e) => setDate(e.target.value)}
            inputMode="numeric"
            className={inputClass}
          />
        </Field>
        {error && (
          <Alert tone="error" className="mt-3">
            {error}
          </Alert>
        )}
        <Actions onClose={onClose} busy={busy} label="Tạo bản nháp" disabled={!parsedDate} />
      </form>
    </Modal>
  );
}

/** Một đề nghị đổi giờ: GV kéo-thả tiết của mình trên TKB tuần (mỗi lần kéo lưu ngay, hoàn tác
 * được), xem ô đỏ/vàng theo bộ điều kiện, ghi chú, gửi PHT. PHT cấp đó duyệt hoặc trả lại kèm lý
 * do; GV bị đổi tiết xem (chỉ đọc). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { api, errorMessage } from '../../api/client.ts';
import type { PlacedEntry, SwapDetail } from '../../api/types.ts';
import { EditorGrid } from '../../components/EditorGrid.tsx';
import { GridPicker } from '../../components/SolverGrid.tsx';
import {
  Alert,
  Badge,
  Button,
  Card,
  Field,
  Modal,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDateTimeShort } from '../../lib/datetime.ts';
import type { GridTarget } from '../../lib/gridModel.ts';
import { DAY_LABELS, LEVEL_SHORT } from '../../lib/labels.ts';
import { buildMarks } from '../../lib/violations.ts';
import { CHANGE_LABELS, dayDateShort } from '../../lib/week.ts';

const STATUS_TONE = {
  draft: 'slate',
  submitted: 'amber',
  approved: 'green',
  returned: 'red',
} as const;

function toPlaced(detail: SwapDetail): PlacedEntry[] {
  return detail.entries.map((e) => ({
    id: e.id,
    class_id: e.class_id,
    subject_id: e.subject_id,
    teacher_id: e.teacher_id,
    room_id: e.room_id,
    day: e.day,
    period_id: e.period_id,
    locked: false,
    cancelled: e.cancelled,
    change: e.by_request ? 'moved' : e.change === 'none' ? null : e.change,
    changeLabel: e.by_request
      ? 'Đổi giờ (đề nghị này)'
      : e.change === 'none'
        ? null
        : CHANGE_LABELS[e.change],
  }));
}

export default function SwapRequestPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const key = ['swap-request', id];
  const query = useQuery({
    queryKey: key,
    queryFn: () => api.get<SwapDetail>(`/api/swap-requests/${id}`),
  });
  const [target, setTarget] = useState<GridTarget | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [moveMode, setMoveMode] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [message, setMessage] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [returning, setReturning] = useState(false);
  const [reason, setReason] = useState('');

  const d = query.data;
  const entries = useMemo(() => (d ? toPlaced(d) : []), [d]);
  const marks = useMemo(() => buildMarks(d?.check), [d?.check]);
  // Ghi chú đang gõ; null = như đã lưu
  const noteValue = note ?? d?.note ?? '';

  const setData = (next: SwapDetail) => queryClient.setQueryData(key, next);
  const refreshLists = () => {
    void queryClient.invalidateQueries({ queryKey: ['swap-requests'] });
    void queryClient.invalidateQueries({ queryKey: ['weekly'] });
    void queryClient.invalidateQueries({ queryKey: ['timetable'] });
  };
  const fail = (error: unknown) => setMessage({ tone: 'error', text: errorMessage(error) });

  const addOp = useMutation({
    mutationFn: (body: Record<string, number>) =>
      api.post<{ request: SwapDetail }>(`/api/swap-requests/${id}/ops`, body),
    onSuccess: (result) => {
      setData(result.request);
      setSelectedId(null);
      setMoveMode(false);
      const last = result.request.ops[result.request.ops.length - 1];
      setMessage({
        tone: result.request.new_hard.length ? 'error' : 'success',
        text: result.request.new_hard.length
          ? `Đã đổi: ${last?.text}. Nhưng phát sinh vi phạm bắt buộc (ô đỏ) — hoàn tác hoặc chọn ô khác.`
          : `Đã đổi: ${last?.text}.`,
      });
    },
    onError: fail,
  });
  const undo = useMutation({
    mutationFn: () => api.post<SwapDetail>(`/api/swap-requests/${id}/undo`),
    onSuccess: (next) => {
      setData(next);
      setMessage({ tone: 'success', text: 'Đã hoàn tác lần đổi gần nhất.' });
    },
    onError: fail,
  });
  const saveNote = useMutation({
    mutationFn: () => api.put<SwapDetail>(`/api/swap-requests/${id}`, { note: noteValue }),
    onSuccess: (next) => {
      setData(next);
      setNote(null);
      setMessage({ tone: 'success', text: 'Đã lưu ghi chú.' });
    },
    onError: fail,
  });
  const submit = useMutation({
    mutationFn: () => api.post<SwapDetail>(`/api/swap-requests/${id}/submit`, { note: noteValue }),
    onSuccess: (next) => {
      setData(next);
      refreshLists();
      setMessage({
        tone: 'success',
        text: 'Đã gửi PHT duyệt. PHT và GV bị đổi tiết đã nhận thông báo trong app.',
      });
    },
    onError: fail,
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`/api/swap-requests/${id}`),
    onSuccess: () => {
      refreshLists();
      navigate('/doi-gio');
    },
    onError: fail,
  });
  const approve = useMutation({
    mutationFn: () =>
      api.post<{ request: SwapDetail; applied: boolean }>(`/api/swap-requests/${id}/approve`),
    onSuccess: (result) => {
      setData(result.request);
      refreshLists();
      setMessage({
        tone: 'success',
        text: result.applied
          ? 'Đã duyệt và cập nhật vào TKB tuần. GV liên quan đã nhận thông báo.'
          : 'Đã duyệt. Đề nghị sẽ được áp khi tạo TKB tuần đó.',
      });
    },
    onError: fail,
  });
  const giveBack = useMutation({
    mutationFn: () =>
      api.post<SwapDetail>(`/api/swap-requests/${id}/return`, { reason: reason.trim() }),
    onSuccess: (next) => {
      setData(next);
      refreshLists();
      setReturning(false);
      setMessage({ tone: 'success', text: 'Đã trả lại đề nghị; GV nhận thông báo kèm lý do.' });
    },
  });

  if (query.isPending) return <Spinner />;
  if (query.isError) return <Alert tone="error">{errorMessage(query.error)}</Alert>;
  const r = query.data;
  const current: GridTarget = target ?? { kind: 'teacher', id: r.teacher_id };
  const selected = entries.find((e) => e.id === selectedId) ?? null;
  const busy = addOp.isPending || undo.isPending;
  const noteChanged = noteValue !== (r.note ?? '');

  return (
    <div className="space-y-4">
      <PageHeader
        title={`Đổi giờ tuần ${r.week_label}`}
        subtitle={
          <>
            <Badge tone={STATUS_TONE[r.status]}>{r.status_label}</Badge> · {r.teacher_name} · TKB{' '}
            {LEVEL_SHORT[r.school_level]} · {r.weekly_status_label}
            {r.submitted_at && ` · gửi lúc ${formatDateTimeShort(r.submitted_at)}`}
            {r.reviewed_by_name && ` · ${r.reviewed_by_name} xử lý`}
          </>
        }
        actions={
          <Link
            to="/doi-gio"
            className="rounded-xl border border-slate-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-slate-50"
          >
            ← Danh sách
          </Link>
        }
      />

      {r.status === 'returned' && r.return_reason && (
        <Alert tone="warning" title="PHT đã trả lại đề nghị">
          Lý do: {r.return_reason}. Sửa rồi gửi lại.
        </Alert>
      )}
      {r.status === 'approved' && (
        <Alert tone="success" title="Đã duyệt">
          {r.applied_at
            ? 'Đã cập nhật vào TKB tuần.'
            : 'Sẽ được đưa vào khi tạo TKB tuần đó (8h sáng thứ Sáu tuần trước).'}
        </Alert>
      )}
      {message && (
        <div
          role="status"
          className={cx(
            'flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-3 text-sm',
            message.tone === 'error'
              ? 'border-red-300 bg-red-50 text-red-900'
              : 'border-green-200 bg-green-50 text-green-900',
          )}
        >
          <p className="font-medium">{message.text}</p>
          <Button size="sm" variant="ghost" onClick={() => setMessage(null)}>
            Ẩn
          </Button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="text-lg font-semibold">Các lần đổi ({r.ops.length})</h2>
          {r.ops.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600">
              {r.can.edit
                ? 'Chưa đổi gì. Kéo tiết của bạn trên lưới bên dưới sang ô muốn đổi.'
                : 'Không có lần đổi nào.'}
            </p>
          ) : (
            <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm">
              {r.ops.map((op) => (
                <li key={op.index}>
                  {op.text}
                  {op.error && (
                    <span className="block text-red-700">Không áp được: {op.error}</span>
                  )}
                </li>
              ))}
            </ol>
          )}
          {r.partners.length > 0 && (
            <p className="mt-3 text-sm text-slate-700">
              GV có tiết bị đổi chỗ (nhận thông báo khi gửi và khi duyệt):{' '}
              <strong>{r.partners.join(', ')}</strong>
            </p>
          )}
          {r.new_hard.length > 0 && (
            <Alert tone="error" className="mt-3" title="Phát sinh vi phạm bắt buộc (chưa gửi được)">
              <ul className="list-disc pl-4">
                {r.new_hard.slice(0, 5).map((v, i) => (
                  <li key={i}>{v}</li>
                ))}
              </ul>
            </Alert>
          )}
          {r.can.edit && r.ops.length > 0 && (
            <Button
              className="mt-3"
              size="sm"
              variant="secondary"
              disabled={busy}
              onClick={() => undo.mutate()}
            >
              Hoàn tác lần đổi gần nhất
            </Button>
          )}
        </Card>

        <Card>
          <h2 className="text-lg font-semibold">Ghi chú gửi PHT</h2>
          {r.can.edit ? (
            <>
              <textarea
                className={cx(inputClass, 'mt-2')}
                rows={3}
                maxLength={2000}
                value={noteValue}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Ví dụ: Đã trao đổi với cô Mai, thứ Hai tôi đi họp chuyên môn."
              />
              <div className="mt-3 flex flex-wrap gap-2">
                {noteChanged && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={saveNote.isPending}
                    onClick={() => saveNote.mutate()}
                  >
                    Lưu ghi chú
                  </Button>
                )}
                <Button
                  disabled={!r.can.submit || submit.isPending}
                  onClick={() => submit.mutate()}
                >
                  {submit.isPending ? 'Đang gửi…' : 'Gửi PHT duyệt'}
                </Button>
                {r.can.delete && (
                  <Button
                    variant="ghost"
                    disabled={remove.isPending}
                    onClick={() => window.confirm('Xóa đề nghị này?') && remove.mutate()}
                  >
                    Xóa đề nghị
                  </Button>
                )}
              </div>
              {!r.can.submit && r.ops.length > 0 && r.new_hard.length === 0 && (
                <p className="mt-2 text-xs text-slate-500">
                  Có lần đổi không áp được nữa: hoàn tác lần đó rồi làm lại.
                </p>
              )}
            </>
          ) : (
            <p className="mt-2 text-sm text-slate-700">{r.note || 'Không có ghi chú.'}</p>
          )}
          {r.can.review && (
            <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
              <Button disabled={approve.isPending} onClick={() => approve.mutate()}>
                {approve.isPending ? 'Đang duyệt…' : 'Duyệt'}
              </Button>
              <Button
                variant="danger"
                onClick={() => {
                  giveBack.reset();
                  setReturning(true);
                }}
              >
                Trả lại
              </Button>
            </div>
          )}
        </Card>
      </div>

      <Card>
        <div className="mb-3">
          <GridPicker
            lookup={r.lookup}
            entries={entries}
            target={current}
            onChange={(t) => {
              setTarget(t);
              setMoveMode(false);
            }}
          />
        </div>
        {selected && (
          <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 text-sm">
            <span className="font-medium text-blue-900">
              {r.lookup.classes.find((c) => c.id === selected.class_id)?.code} –{' '}
              {r.lookup.subjects.find((s) => s.id === selected.subject_id)?.name} ·{' '}
              {DAY_LABELS[selected.day]}
            </span>
            {moveMode ? (
              <>
                <span className="text-blue-800">Chạm ô muốn chuyển tới (ô viền xanh).</span>
                <Button size="sm" variant="secondary" onClick={() => setMoveMode(false)}>
                  Hủy
                </Button>
              </>
            ) : (
              r.can.edit &&
              selected.teacher_id === r.teacher_id &&
              r.editable_days.includes(selected.day) && (
                <Button size="sm" onClick={() => setMoveMode(true)}>
                  Chuyển tiết này…
                </Button>
              )
            )}
            <Button size="sm" variant="ghost" onClick={() => setSelectedId(null)}>
              Bỏ chọn
            </Button>
          </div>
        )}
        <EditorGrid
          lookup={r.lookup}
          entries={entries}
          target={current}
          marks={marks}
          focus={new Set()}
          commented={new Set()}
          selectedId={selectedId}
          moveMode={moveMode}
          editable={r.can.edit}
          busy={busy}
          dayLabel={(day) => `${DAY_LABELS[day]} ${dayDateShort(r.week_start, day)}`}
          canDragEntry={(e) => e.teacher_id === r.teacher_id && r.editable_days.includes(e.day)}
          onSelect={(e) => {
            setSelectedId((cur) => (e && cur !== e.id ? (e.id ?? null) : null));
            setMoveMode(false);
          }}
          onMove={(e, day, periodId) => {
            if (busy) return;
            addOp.mutate({
              class_id: e.class_id,
              day: e.day,
              period_id: e.period_id,
              to_day: day,
              to_period_id: periodId,
            });
          }}
        />
        <p className="mt-2 text-xs text-slate-500">
          {r.can.edit
            ? 'Chỉ kéo được tiết của bạn (ngày chưa qua). Thả vào ô trống của lớp: chuyển tiết; thả vào ô có tiết của GV khác: hai tiết đổi chỗ. '
            : ''}
          Ô đỏ: vi phạm điều kiện bắt buộc · ô vàng: vi phạm điều kiện ưu tiên
          {r.check ? ` (bộ «${r.check.constraint_set_name}»)` : ''}.
        </p>
      </Card>

      <Modal open={returning} title="Trả lại đề nghị đổi giờ" onClose={() => setReturning(false)}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            giveBack.mutate();
          }}
        >
          <p className="text-sm text-slate-700">
            GV nhận thông báo kèm lý do, sửa rồi gửi lại. TKB tuần không thay đổi.
          </p>
          <Field label="Lý do trả lại" className="mt-3">
            <textarea
              className={inputClass}
              rows={3}
              maxLength={2000}
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ví dụ: Thứ Hai cô Mai đi tập huấn, không đổi được."
            />
          </Field>
          {giveBack.isError && (
            <Alert tone="error" className="mt-3">
              {errorMessage(giveBack.error)}
            </Alert>
          )}
          <div className="mt-4 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setReturning(false)}>
              Hủy
            </Button>
            <Button
              type="submit"
              variant="danger"
              disabled={giveBack.isPending || reason.trim().length < 3}
            >
              Trả lại
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

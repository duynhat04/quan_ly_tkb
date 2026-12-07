/** Các khối bên dưới lưới bản nháp: vi phạm (bấm để nhảy tới ô), góp ý, lịch sử duyệt. */
import { useState } from 'react';

import type {
  ReportItem,
  SolverLookup,
  TimetableCheck,
  TimetableComment,
  TimetableHistoryItem,
  Violation,
} from '../../api/types.ts';
import { Badge, Button, Card, inputClass } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDateTimeShort } from '../../lib/datetime.ts';
import { cellText, type CellRef } from '../../lib/gridModel.ts';
import { STRENGTH_LABELS, TIMETABLE_STATUS_LABELS } from '../../lib/labels.ts';
import { severityOf } from '../../lib/violations.ts';
import { PercentBar } from '../solver/SolverParts.tsx';

// ---------- Vi phạm ----------

function ReportBlock({
  item,
  onPick,
}: {
  item: ReportItem;
  onPick: (violation: Violation) => void;
}) {
  const [open, setOpen] = useState(item.strength === 'required');
  const hard = severityOf(item) === 'hard';
  return (
    <li
      className={cx(
        'rounded-xl border p-3',
        hard ? 'border-red-200 bg-red-50/60' : 'border-yellow-200 bg-yellow-50/60',
      )}
    >
      <button
        type="button"
        className="flex w-full items-start justify-between gap-2 text-left"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <span className="min-w-0">
          <span className="mr-2 inline-block">
            <Badge tone={hard ? 'red' : 'amber'}>{STRENGTH_LABELS[item.strength]}</Badge>
          </span>
          <span className="text-sm font-medium text-slate-800">{item.text}</span>
        </span>
        <span className="shrink-0 text-sm font-semibold text-slate-700">
          {item.violated} vi phạm {open ? '▴' : '▾'}
        </span>
      </button>
      {open && (
        <ul className="mt-2 space-y-1 text-sm">
          {item.violations.map((v, index) => (
            <li key={index}>
              <button
                type="button"
                onClick={() => onPick(v)}
                className="w-full rounded-lg px-2 py-1 text-left text-slate-700 hover:bg-white"
              >
                • {v.message}
              </button>
            </li>
          ))}
          {item.violated > item.violations.length && (
            <li className="px-2 text-xs text-slate-500">
              … và {item.violated - item.violations.length} vi phạm khác
            </li>
          )}
        </ul>
      )}
    </li>
  );
}

export function CheckPanel({
  check,
  onPick,
}: {
  check: TimetableCheck | null;
  onPick: (violation: Violation) => void;
}) {
  if (!check) {
    return (
      <Card>
        <h2 className="text-lg font-semibold">Vi phạm</h2>
        <p className="mt-2 text-sm text-slate-600">
          Chưa chọn bộ điều kiện nên chưa kiểm tra được. Chọn bộ điều kiện ở trên để thấy ô đỏ / ô
          vàng.
        </p>
      </Card>
    );
  }
  const items = check.report.filter((r) => r.violated > 0);
  const hard = items.filter((r) => severityOf(r) === 'hard');
  const soft = items.filter((r) => severityOf(r) === 'soft');
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">Vi phạm</h2>
        <p className="text-sm text-slate-600">Kiểm tra theo bộ «{check.constraint_set_name}»</p>
      </div>
      <div className="mt-3 grid gap-2 sm:grid-cols-3">
        <div className="rounded-xl bg-red-50 px-3 py-2">
          <p className="text-xs text-red-800">Bắt buộc (ô đỏ)</p>
          <p className="text-xl font-semibold text-red-700">{check.hard_violations}</p>
        </div>
        <div className="rounded-xl bg-yellow-50 px-3 py-2">
          <p className="text-xs text-yellow-800">Ưu tiên (ô vàng)</p>
          <p className="text-xl font-semibold text-yellow-700">{check.soft_violations}</p>
        </div>
        <div className="rounded-xl bg-slate-50 px-3 py-2">
          <p className="text-xs text-slate-600">Điểm điều kiện ưu tiên</p>
          <p className="text-xl font-semibold text-slate-800">{check.score}</p>
          <PercentBar value={check.score} label="Điểm điều kiện ưu tiên" />
        </div>
      </div>
      {check.skipped.length > 0 && (
        <p className="mt-2 text-xs text-amber-800">
          Bỏ qua {check.skipped.length} điều kiện không đọc được: {check.skipped.join('; ')}
        </p>
      )}
      {items.length === 0 ? (
        <p className="mt-3 rounded-xl bg-green-50 px-3 py-2 text-sm text-green-800">
          ✓ Đạt mọi điều kiện của bộ này.
        </p>
      ) : (
        <>
          <p className="mt-3 text-xs text-slate-500">Bấm một vi phạm để nhảy tới ô đó trên lưới.</p>
          <ul className="mt-2 space-y-2">
            {[...hard, ...soft].map((item) => (
              <ReportBlock key={`${item.constraint_id}-${item.text}`} item={item} onPick={onPick} />
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

// ---------- Góp ý ----------

export function CommentsPanel({
  comments,
  lookup,
  selectedCell,
  canComment,
  canResolve,
  busy,
  onAdd,
  onResolve,
  onPick,
}: {
  comments: TimetableComment[];
  lookup: SolverLookup;
  selectedCell: CellRef | null;
  canComment: boolean;
  canResolve: boolean;
  busy: boolean;
  onAdd: (body: string, cell: CellRef | null) => Promise<unknown>;
  onResolve: (id: number, resolved: boolean) => void;
  onPick: (cell: CellRef) => void;
}) {
  const [body, setBody] = useState('');
  const [attach, setAttach] = useState(true);
  const open = comments.filter((c) => !c.resolved_at).length;

  const submit = async () => {
    if (!body.trim()) return;
    await onAdd(body.trim(), attach ? selectedCell : null);
    setBody('');
  };

  return (
    <Card>
      <h2 className="text-lg font-semibold">
        Góp ý{' '}
        {comments.length > 0 && (
          <span className="text-sm font-normal text-slate-500">({open} chưa xử lý)</span>
        )}
      </h2>
      {comments.length === 0 ? (
        <p className="mt-2 text-sm text-slate-500">Chưa có góp ý nào.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {comments.map((c) => {
            const cell =
              c.class_id && c.day && c.period_id
                ? { class_id: c.class_id, day: c.day, period_id: c.period_id }
                : null;
            return (
              <li
                key={c.id}
                className={cx(
                  'rounded-xl border px-3 py-2',
                  c.resolved_at ? 'border-slate-200 bg-slate-50' : 'border-blue-200 bg-blue-50/50',
                )}
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs text-slate-500">
                  <span>
                    <span className="font-semibold text-slate-700">{c.author_name ?? '—'}</span> ·{' '}
                    {formatDateTimeShort(c.created_at)}
                  </span>
                  {c.resolved_at && (
                    <Badge tone="green">
                      Đã xử lý{c.resolved_by_name && ` – ${c.resolved_by_name}`}
                    </Badge>
                  )}
                </div>
                {cell && (
                  <button
                    type="button"
                    onClick={() => onPick(cell)}
                    className="mt-1 text-xs font-medium text-blue-700 hover:underline"
                  >
                    💬 {cellText(lookup, cell)}
                  </button>
                )}
                <p className="mt-1 text-sm whitespace-pre-line text-slate-800">{c.body}</p>
                {canResolve && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onResolve(c.id, !c.resolved_at)}
                    className="mt-1 text-xs font-medium text-blue-700 hover:underline"
                  >
                    {c.resolved_at ? 'Mở lại' : 'Đánh dấu đã xử lý'}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {canComment && (
        <form
          className="mt-3 space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Viết góp ý</span>
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={3}
              maxLength={2000}
              className={inputClass}
              placeholder="Ví dụ: Toán 6A nên để tiết đầu buổi sáng"
            />
          </label>
          {selectedCell && (
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={attach}
                onChange={(e) => setAttach(e.target.checked)}
                className="h-4 w-4"
              />
              Gắn vào ô đang chọn: {cellText(lookup, selectedCell)}
            </label>
          )}
          <Button type="submit" size="sm" disabled={busy || !body.trim()}>
            Gửi góp ý
          </Button>
        </form>
      )}
    </Card>
  );
}

// ---------- Lịch sử ----------

export function HistoryPanel({ history }: { history: TimetableHistoryItem[] }) {
  return (
    <Card>
      <h2 className="text-lg font-semibold">Lịch sử</h2>
      {history.length === 0 ? (
        <p className="mt-2 text-sm text-slate-500">Chưa có.</p>
      ) : (
        <ol className="mt-3 space-y-3 border-l-2 border-slate-200 pl-4">
          {history.map((h) => (
            <li key={h.id} className="text-sm">
              <p className="font-medium text-slate-800">
                {h.action_label}
                {h.from_status && h.from_status !== h.to_status && (
                  <span className="font-normal text-slate-500">
                    {' '}
                    ({TIMETABLE_STATUS_LABELS[h.from_status]} →{' '}
                    {TIMETABLE_STATUS_LABELS[h.to_status]})
                  </span>
                )}
              </p>
              <p className="text-xs text-slate-500">
                {h.actor_name ?? 'Hệ thống'} · {formatDateTimeShort(h.created_at)}
              </p>
              {h.reason && (
                <p
                  className={cx(
                    'mt-1 rounded-lg px-2 py-1 text-sm',
                    h.action === 'return'
                      ? 'bg-amber-50 text-amber-900'
                      : 'bg-slate-50 text-slate-700',
                  )}
                >
                  {h.action === 'return' ? 'Lý do: ' : ''}
                  {h.reason}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

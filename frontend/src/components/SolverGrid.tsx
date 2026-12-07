/** Lưới TKB cả tuần cho phương án của bộ xếp và bản nháp: xem theo lớp, GV hoặc phòng;
 * tô ô vi phạm, đánh dấu ô đã khóa, bấm ô để khóa/mở (bản nháp). */
import { useMemo } from 'react';

import type { PlacedEntry, SolverLookup } from '../api/types.ts';
import { cx } from '../lib/cx.ts';
import {
  buildGridModel,
  sessionRowCount,
  type GridKind,
  type GridTarget,
} from '../lib/gridModel.ts';
import { DAYS, DAY_LABELS, LEVEL_SHORT, SESSION_LABELS } from '../lib/labels.ts';
import { inputClass } from './ui.tsx';

export type { GridKind, GridTarget } from '../lib/gridModel.ts';

const KIND_LABELS: Record<GridKind, string> = { class: 'Lớp', teacher: 'Giáo viên', room: 'Phòng' };

/** Chọn xem theo lớp / GV / phòng (chỉ liệt kê đối tượng có tiết). */
export function GridPicker({
  lookup,
  entries,
  target,
  onChange,
}: {
  lookup: SolverLookup;
  entries: PlacedEntry[];
  target: GridTarget | null;
  onChange: (target: GridTarget) => void;
}) {
  const options = useMemo(() => {
    const used = {
      class: new Set(entries.map((e) => e.class_id)),
      teacher: new Set(entries.map((e) => e.teacher_id)),
      room: new Set(entries.map((e) => e.room_id)),
    };
    return {
      class: lookup.classes.filter((c) => used.class.has(c.id)).map((c) => [c.id, c.code] as const),
      teacher: lookup.teachers
        .filter((t) => used.teacher.has(t.id))
        .map((t) => [t.id, `${t.name} (${t.code})`] as const),
      room: lookup.rooms.filter((r) => used.room.has(r.id)).map((r) => [r.id, r.name] as const),
    };
  }, [lookup, entries]);
  const kind = target?.kind ?? 'class';

  return (
    <div className="flex flex-wrap items-center gap-2 print:hidden">
      <div className="inline-flex rounded-xl bg-slate-200 p-1" role="tablist">
        {(Object.keys(KIND_LABELS) as GridKind[]).map((k) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={kind === k}
            disabled={options[k].length === 0}
            onClick={() => onChange({ kind: k, id: options[k][0][0] })}
            className={cx(
              'rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-40',
              kind === k ? 'bg-white text-blue-800 shadow-sm' : 'text-slate-600',
            )}
          >
            {KIND_LABELS[k]}
          </button>
        ))}
      </div>
      <select
        aria-label={`Chọn ${KIND_LABELS[kind].toLowerCase()}`}
        className={cx(inputClass, 'w-auto min-w-40 py-1.5')}
        value={target?.id ?? ''}
        onChange={(e) => onChange({ kind, id: Number(e.target.value) })}
      >
        {options[kind].map(([id, label]) => (
          <option key={id} value={id}>
            {label}
          </option>
        ))}
      </select>
    </div>
  );
}

export function SolverGrid({
  lookup,
  entries,
  target,
  highlight,
  changed,
  compact = false,
  onCellClick,
}: {
  lookup: SolverLookup;
  entries: PlacedEntry[];
  target: GridTarget;
  /** Ô cần tô đỏ: `${class_id}|${day}|${period_id}` */
  highlight?: Set<string>;
  /** Tiết khác phương án đang so sánh (tô xanh):
   * `${class_id}|${subject_id}|${teacher_id}|${day}|${period_id}` */
  changed?: Set<string>;
  /** Lưới hẹp hơn để đặt hai lưới cạnh nhau */
  compact?: boolean;
  /** Bấm vào một tiết (để khóa/mở). Không có thì lưới chỉ xem. */
  onCellClick?: (entry: PlacedEntry) => void;
}) {
  const model = useMemo(() => buildGridModel(lookup, entries, target), [lookup, entries, target]);
  const sessionCount = (session: string) => sessionRowCount(model.rows, session);

  return (
    <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
      <table
        className={cx(
          'w-full border-collapse text-center',
          compact ? 'min-w-[560px] text-xs' : 'min-w-[720px] text-sm',
        )}
      >
        <thead>
          <tr className="bg-slate-50">
            <th className="w-16 border border-slate-300 px-1 py-1.5">Buổi</th>
            <th className="w-28 border border-slate-300 px-1 py-1.5">Tiết</th>
            {DAYS.map((d) => (
              <th key={d} className="border border-slate-300 px-1 py-1.5">
                {DAY_LABELS[d]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {model.rows.map((row, index) => {
            const first = index === 0 || model.rows[index - 1].session !== row.session;
            return (
              <tr
                key={row.key}
                className={cx(first && index > 0 && 'border-t-2 border-t-slate-500')}
              >
                {first && (
                  <th
                    rowSpan={sessionCount(row.session)}
                    className="border border-slate-300 bg-slate-50 px-1 font-semibold"
                  >
                    {SESSION_LABELS[row.session]}
                  </th>
                )}
                <th className="border border-slate-300 px-1 py-1 font-normal">
                  <span className="font-semibold">Tiết {row.number}</span>
                  {row.periods.map((p) => (
                    <span key={p.id} className="block text-[0.8em] text-slate-500">
                      {model.multiLevel && `${LEVEL_SHORT[p.school_level]} `}
                      {p.start_time}–{p.end_time}
                    </span>
                  ))}
                </th>
                {DAYS.map((d) => {
                  const cell = model.byCell.get(`${d}|${row.key}`) ?? [];
                  return (
                    <td key={d} className="border border-slate-300 p-0.5 align-middle">
                      {cell.map((e, i) => {
                        const bad = highlight?.has(`${e.class_id}|${e.day}|${e.period_id}`);
                        const differs = changed?.has(
                          `${e.class_id}|${e.subject_id}|${e.teacher_id}|${e.day}|${e.period_id}`,
                        );
                        const level = model.multiLevel
                          ? model.periodById.get(e.period_id)?.school_level
                          : undefined;
                        const body = (
                          <>
                            <span className="block font-semibold">
                              {e.locked && (
                                <span aria-label="Đã khóa" title="Đã khóa">
                                  🔒{' '}
                                </span>
                              )}
                              {target.kind !== 'class' && `${model.names.class.get(e.class_id)} – `}
                              {model.names.subject.get(e.subject_id)}
                              {level && (
                                <span className="ml-1 text-[0.8em] font-normal text-slate-500">
                                  ({LEVEL_SHORT[level]})
                                </span>
                              )}
                            </span>
                            {target.kind !== 'teacher' && e.teacher_id && (
                              <span className="block text-[0.85em] text-slate-600">
                                {model.names.teacher.get(e.teacher_id)}
                              </span>
                            )}
                            {target.kind !== 'room' && e.room_id && (
                              <span className="block text-[0.8em] text-slate-500">
                                {model.names.room.get(e.room_id)}
                              </span>
                            )}
                          </>
                        );
                        const className = cx(
                          'block w-full rounded-md px-1 py-1',
                          e.locked && 'bg-slate-200',
                          bad && 'ring-2 ring-red-500 ring-inset',
                          differs && !bad && 'bg-sky-100 ring-1 ring-sky-500 ring-inset',
                        );
                        return onCellClick ? (
                          <button
                            key={i}
                            type="button"
                            onClick={() => onCellClick(e)}
                            aria-pressed={e.locked}
                            className={cx(
                              className,
                              e.locked ? 'hover:bg-slate-300' : 'hover:bg-blue-50',
                            )}
                          >
                            {body}
                          </button>
                        ) : (
                          <div key={i} className={className}>
                            {body}
                          </div>
                        );
                      })}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

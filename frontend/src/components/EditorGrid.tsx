/** Lưới sửa bản nháp TKB: kéo-thả một tiết sang ô khác (ô có tiết thì đổi chỗ), hoặc trên điện
 * thoại: chạm chọn tiết → "Chuyển tiết này" → chạm ô muốn tới. Ô đỏ: vi phạm bắt buộc; ô vàng:
 * vi phạm ưu tiên; 🔒: ô đã khóa (không kéo được); 💬: ô có góp ý chưa xử lý. */
import {
  DndContext,
  DragOverlay,
  MouseSensor,
  TouchSensor,
  pointerWithin,
  rectIntersection,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
  type DragStartEvent,
} from '@dnd-kit/core';
import { useEffect, useMemo, useRef, useState } from 'react';

import type { PeriodView, PlacedEntry, SolverLookup } from '../api/types.ts';
import { cx } from '../lib/cx.ts';
import {
  buildGridModel,
  cellKey,
  sessionRowCount,
  type GridModel,
  type GridRow,
  type GridTarget,
} from '../lib/gridModel.ts';
import { DAYS, DAY_LABELS, LEVEL_SHORT, SESSION_LABELS } from '../lib/labels.ts';
import type { Severity } from '../lib/violations.ts';
import { CHANGE_STYLE } from '../lib/week.ts';

interface Props {
  lookup: SolverLookup;
  entries: PlacedEntry[];
  target: GridTarget;
  marks: Map<string, Severity>;
  /** Ô cần làm nổi (vừa đổi, vừa bấm vào vi phạm / góp ý) */
  focus: Set<string>;
  commented: Set<string>;
  selectedId: number | null;
  /** Đang chọn nơi chuyển tới cho tiết đã chọn (cách dùng trên điện thoại) */
  moveMode: boolean;
  editable: boolean;
  busy: boolean;
  onSelect: (entry: PlacedEntry | null) => void;
  onMove: (entry: PlacedEntry, day: number, periodId: number) => void;
  /** Tiết nào được kéo (mặc định: mọi tiết chưa khóa, chưa nghỉ) */
  canDragEntry?: (entry: PlacedEntry) => boolean;
  /** Tiêu đề cột thứ (vd thêm ngày của tuần) */
  dayLabel?: (day: number) => string;
}

/** Ô đích là ô nằm dưới ngón tay / con trỏ (không theo khung "bóng" đang kéo, vốn nhỏ hơn ô gốc
 * và lệch lên trên nên dễ rơi nhầm sang ô liền kề); con trỏ ở ngoài mọi ô thì theo khung kéo. */
const underPointer: CollisionDetection = (args) => {
  const hits = pointerWithin(args);
  return hits.length > 0 ? hits : rectIntersection(args);
};

function periodFor(row: GridRow, level: string | undefined): PeriodView | undefined {
  return row.periods.find((p) => p.school_level === level);
}

export function EditorGrid(props: Props) {
  const { lookup, entries, target, focus, editable, busy, onMove, selectedId, moveMode } = props;
  const dayLabel = props.dayLabel ?? ((d: number) => DAY_LABELS[d]);
  const model = useMemo(() => buildGridModel(lookup, entries, target), [lookup, entries, target]);
  const [dragging, setDragging] = useState<PlacedEntry | null>(null);
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 6 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 300, tolerance: 6 } }),
  );
  const wrapper = useRef<HTMLDivElement>(null);

  // Nhảy tới ô được làm nổi
  useEffect(() => {
    const first = [...focus][0];
    if (!first || !wrapper.current) return;
    const el = wrapper.current.querySelector(`[data-cell="${first}"]`);
    el?.scrollIntoView({ block: 'center', inline: 'center', behavior: 'smooth' });
  }, [focus, target]);

  const selected = selectedId != null ? entries.find((e) => e.id === selectedId) : undefined;
  const moving = dragging ?? (moveMode ? selected : undefined);

  const drop = (entry: PlacedEntry, day: number, row: GridRow) => {
    const period = periodFor(row, model.classLevel.get(entry.class_id));
    if (!period || (period.id === entry.period_id && day === entry.day)) return;
    onMove(entry, day, period.id);
  };

  const onDragStart = (event: DragStartEvent) => {
    setDragging((event.active.data.current?.entry as PlacedEntry) ?? null);
  };
  const onDragEnd = (event: DragEndEvent) => {
    const entry = event.active.data.current?.entry as PlacedEntry | undefined;
    const over = event.over?.data.current as { day: number; row: GridRow } | undefined;
    setDragging(null);
    if (entry && over) drop(entry, over.day, over.row);
  };

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={underPointer}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragCancel={() => setDragging(null)}
    >
      <div
        ref={wrapper}
        className="overflow-x-auto rounded-2xl border border-slate-200 bg-white"
        aria-busy={busy}
      >
        <table className="w-full min-w-[720px] border-collapse text-center text-sm">
          <thead>
            <tr className="bg-slate-50">
              <th className="w-16 border border-slate-300 px-1 py-1.5">Buổi</th>
              <th className="w-28 border border-slate-300 px-1 py-1.5">Tiết</th>
              {DAYS.map((d) => (
                <th key={d} className="border border-slate-300 px-1 py-1.5">
                  {dayLabel(d)}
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
                      rowSpan={sessionRowCount(model.rows, row.session)}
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
                  {DAYS.map((day) => (
                    <Cell
                      key={day}
                      {...props}
                      model={model}
                      day={day}
                      row={row}
                      moving={moving}
                      onTarget={() => moving && drop(moving, day, row)}
                      canDrag={editable && !busy}
                    />
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <DragOverlay dropAnimation={null}>
        {dragging && (
          <div className="rounded-md bg-blue-700 px-2 py-1 text-sm font-semibold text-white shadow-lg">
            {model.names.class.get(dragging.class_id)} –{' '}
            {model.names.subject.get(dragging.subject_id)}
          </div>
        )}
      </DragOverlay>
    </DndContext>
  );
}

function Cell({
  model,
  day,
  row,
  target,
  marks,
  focus,
  commented,
  selectedId,
  moveMode,
  moving,
  canDrag,
  canDragEntry,
  onSelect,
  onTarget,
}: Props & {
  model: GridModel;
  day: number;
  row: GridRow;
  moving: PlacedEntry | undefined;
  canDrag: boolean;
  onTarget: () => void;
}) {
  const items = model.byCell.get(`${day}|${row.key}`) ?? [];
  const level = moving ? model.classLevel.get(moving.class_id) : undefined;
  const period = moving ? periodFor(row, level) : undefined;
  const isSource = moving && period?.id === moving.period_id && day === moving.day;
  const accepts = Boolean(moving && period && !isSource);
  const { setNodeRef, isOver } = useDroppable({
    id: `${day}|${row.key}`,
    data: { day, row },
    disabled: !accepts,
  });
  // Ô trống của lớp đang xem: vẫn có thể được làm nổi (góp ý gắn vào ô trống)
  const emptyKey =
    target.kind === 'class' && row.periods[0] ? cellKey(target.id, day, row.periods[0].id) : null;

  return (
    <td
      ref={setNodeRef}
      data-cell={items.length === 0 && emptyKey ? emptyKey : undefined}
      className={cx(
        'relative h-14 border border-slate-300 p-0.5 align-middle',
        accepts && 'bg-blue-50/60',
        isOver && 'bg-blue-200',
        items.length === 0 && emptyKey && focus.has(emptyKey) && 'ring-4 ring-blue-500 ring-inset',
      )}
    >
      {items.map((e) => (
        <EntryChip
          key={e.id ?? `${e.class_id}-${e.subject_id}`}
          entry={e}
          model={model}
          target={target}
          mark={marks.get(cellKey(e.class_id, e.day, e.period_id))}
          focused={focus.has(cellKey(e.class_id, e.day, e.period_id))}
          commented={commented.has(cellKey(e.class_id, e.day, e.period_id))}
          selected={selectedId === e.id}
          canDrag={canDrag && !e.locked && !e.cancelled && (canDragEntry?.(e) ?? true)}
          onClick={() => (moveMode && accepts ? onTarget() : onSelect(e))}
        />
      ))}
      {moveMode && accepts && (
        <button
          type="button"
          onClick={onTarget}
          className={cx(
            'block w-full rounded-md border-2 border-dashed border-blue-500 px-1 py-1 text-xs font-medium text-blue-800 hover:bg-blue-100',
            items.length > 0 && 'mt-0.5',
          )}
        >
          {items.length > 0 ? 'Đổi chỗ' : 'Đặt vào đây'}
        </button>
      )}
    </td>
  );
}

function EntryChip({
  entry: e,
  model,
  target,
  mark,
  focused,
  commented,
  selected,
  canDrag,
  onClick,
}: {
  entry: PlacedEntry;
  model: GridModel;
  target: GridTarget;
  mark: Severity | undefined;
  focused: boolean;
  commented: boolean;
  selected: boolean;
  canDrag: boolean;
  onClick: () => void;
}) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({
    id: e.id ?? `${e.class_id}-${e.day}-${e.period_id}`,
    data: { entry: e },
    disabled: !canDrag,
  });
  const level = model.multiLevel ? model.periodById.get(e.period_id)?.school_level : undefined;
  const label = [
    model.names.class.get(e.class_id),
    model.names.subject.get(e.subject_id),
    DAY_LABELS[e.day],
    mark === 'hard' ? 'vi phạm bắt buộc' : mark === 'soft' ? 'vi phạm ưu tiên' : '',
    e.locked ? 'đã khóa' : '',
    e.changeLabel ?? '',
  ]
    .filter(Boolean)
    .join(', ');
  return (
    <button
      ref={setNodeRef}
      type="button"
      data-cell={cellKey(e.class_id, e.day, e.period_id)}
      // Chỉ gắn thuộc tính kéo-thả khi kéo được: tiết đã khóa / người chỉ xem vẫn bấm chọn được
      // (thư viện đặt aria-disabled khi tắt kéo, làm trình đọc màn hình báo nút bị vô hiệu)
      {...(canDrag ? attributes : {})}
      {...(canDrag ? listeners : {})}
      onClick={onClick}
      aria-pressed={selected}
      aria-label={label}
      style={{ touchAction: 'manipulation' }}
      className={cx(
        'block w-full rounded-md px-1 py-1 transition-shadow',
        (e.locked || e.cancelled) && !mark && 'bg-slate-200',
        mark === 'hard' && 'bg-red-100 ring-2 ring-red-500 ring-inset',
        mark === 'soft' && 'bg-yellow-100 ring-2 ring-yellow-400 ring-inset',
        !mark && !e.locked && 'hover:bg-blue-50',
        canDrag && 'cursor-grab active:cursor-grabbing',
        selected && 'outline-3 outline-offset-1 outline-blue-700',
        focused && !selected && 'outline-4 outline-offset-1 outline-blue-500',
        isDragging && 'opacity-40',
      )}
    >
      {e.changeLabel && (
        <span
          className={cx(
            'inline-block rounded px-1 text-[0.7em] leading-tight font-semibold',
            CHANGE_STYLE[e.change ?? ''] ?? 'bg-slate-100',
          )}
        >
          {e.changeLabel}
        </span>
      )}
      <span className={cx('block font-semibold', e.cancelled && 'text-slate-500 line-through')}>
        {e.locked && <span aria-hidden>🔒 </span>}
        {commented && <span aria-hidden>💬 </span>}
        {target.kind !== 'class' && `${model.names.class.get(e.class_id)} – `}
        {model.names.subject.get(e.subject_id)}
        {level && (
          <span className="ml-1 text-[0.8em] font-normal text-slate-500">
            ({LEVEL_SHORT[level as keyof typeof LEVEL_SHORT]})
          </span>
        )}
      </span>
      {target.kind !== 'teacher' && e.teacher_id && (
        <span className="block text-[0.85em] text-slate-600">
          {model.names.teacher.get(e.teacher_id)}
        </span>
      )}
      {target.kind !== 'room' && e.room_id && (
        <span className="block text-[0.8em] text-slate-500">{model.names.room.get(e.room_id)}</span>
      )}
    </button>
  );
}

import { useMemo, useRef, useState, type ReactNode } from 'react';

import type { EntryView, PeriodView, TimetableView } from '../api/types.ts';
import { cx } from '../lib/cx.ts';
import { formatDate, todayText, todayWeekday } from '../lib/datetime.ts';
import { DAYS, DAY_LABELS, DAY_SHORT, LEVEL_SHORT, SESSION_LABELS } from '../lib/labels.ts';
import { CHANGE_STYLE, dayDateShort } from '../lib/week.ts';
import { WeekNav } from './WeekNav.tsx';

const SESSIONS = ['morning', 'afternoon'] as const;

interface Slot {
  key: string;
  session: string;
  periodNumber: number;
  periods: PeriodView[];
}

/** Gom dữ liệu một lần: tiết theo id, ô (buổi + số tiết), tiết học theo ngày. */
function useModel(view: TimetableView) {
  return useMemo(() => {
    const periodById = new Map(view.periods.map((p) => [p.id, p]));
    const multiLevel = new Set(view.periods.map((p) => p.school_level)).size > 1;

    const slots = new Map<string, Slot>();
    for (const period of view.periods) {
      const key = `${period.session}-${period.period_number}`;
      const slot = slots.get(key) ?? {
        key,
        session: period.session,
        periodNumber: period.period_number,
        periods: [],
      };
      slot.periods.push(period);
      slots.set(key, slot);
    }
    const sortedSlots = [...slots.values()].sort(
      (a, b) =>
        SESSIONS.indexOf(a.session as (typeof SESSIONS)[number]) -
          SESSIONS.indexOf(b.session as (typeof SESSIONS)[number]) ||
        a.periodNumber - b.periodNumber,
    );

    const byCell = new Map<string, EntryView[]>(); // `${day}|${slotKey}`
    const byDayPeriod = new Map<string, EntryView[]>(); // `${day}|${periodId}`
    const busySessions = new Set<string>();
    for (const entry of view.entries) {
      const period = periodById.get(entry.period_id);
      if (!period) continue;
      busySessions.add(period.session);
      const cellKey = `${entry.day}|${period.session}-${period.period_number}`;
      byCell.set(cellKey, [...(byCell.get(cellKey) ?? []), entry]);
      const dpKey = `${entry.day}|${period.id}`;
      byDayPeriod.set(dpKey, [...(byDayPeriod.get(dpKey) ?? []), entry]);
    }
    return { periodById, multiLevel, slots: sortedSlots, byCell, byDayPeriod, busySessions };
  }, [view]);
}

/** Thứ đang là hôm nay trong tuần đang xem (0 nếu tuần đang xem không phải tuần này). */
function todayIn(view: TimetableView): number {
  if (view.week && !view.week.is_current) return 0;
  return todayWeekday();
}

function initialDay(view: TimetableView): number {
  const today = todayIn(view);
  return today >= 1 && today <= 6 ? today : 1;
}

function dayHeader(view: TimetableView, day: number): string {
  return view.week
    ? `${DAY_LABELS[day]} (${dayDateShort(view.week.week_start, day)})`
    : DAY_LABELS[day];
}

export function TimetableDisplay({
  view,
  printHeader,
  printable = true,
  onWeekChange,
}: {
  view: TimetableView;
  /** Dòng tiêu đề trên bản in (tên trường…) */
  printHeader?: ReactNode;
  /** false khi trang đang in thứ khác (ví dụ phiếu QR) */
  printable?: boolean;
  /** Có thì hiện thanh chọn tuần (xem TKB tuần trước / tuần sau) */
  onWeekChange?: (week: string) => void;
}) {
  const model = useModel(view);
  const [mode, setMode] = useState<'day' | 'week'>(() =>
    window.matchMedia('(min-width: 768px)').matches ? 'week' : 'day',
  );

  const week = view.week;
  const changed = view.entries.filter((e) => e.change).length;
  return (
    <div>
      {week && onWeekChange && (
        <WeekNav
          className="mb-3 print:hidden"
          label={week.label}
          prev={week.prev_week}
          next={week.next_week}
          isCurrent={week.is_current}
          onChange={onWeekChange}
        />
      )}
      {changed > 0 && (
        <p className="mb-3 rounded-xl border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-900 print:hidden">
          Tuần này có {changed} tiết thay đổi so với TKB gốc (có nhãn màu trên từng tiết).
        </p>
      )}
      <div className="mb-3 flex items-center justify-between gap-2 print:hidden">
        <div className="inline-flex rounded-xl bg-slate-200 p-1" role="tablist">
          {(
            [
              ['day', 'Theo ngày'],
              ['week', 'Cả tuần'],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={mode === value}
              onClick={() => setMode(value)}
              className={cx(
                'rounded-lg px-4 py-1.5 text-sm font-medium',
                mode === value ? 'bg-white text-blue-800 shadow-sm' : 'text-slate-600',
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="rounded-xl px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-50"
        >
          In TKB
        </button>
      </div>

      {view.entries.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-8 text-center text-slate-500 print:hidden">
          Chưa có TKB đã ban hành.
        </div>
      ) : (
        <div className="print:hidden">
          {mode === 'day' ? (
            <DayView view={view} model={model} />
          ) : (
            <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
              <WeekGrid view={view} model={model} />
            </div>
          )}
        </div>
      )}

      <EffectiveNote view={view} />

      {/* Bản in: luôn là lưới cả tuần, khổ A4 ngang */}
      <div className={cx('hidden', printable && 'print:block')}>
        <div className="mb-2 flex items-end justify-between border-b border-slate-400 pb-1">
          <div>
            {printHeader && <p className="text-xs">{printHeader}</p>}
            <p className="text-lg font-bold">Thời khóa biểu – {view.title}</p>
            {view.subtitle && <p className="text-xs">{view.subtitle}</p>}
          </div>
          <p className="text-right text-xs">
            {week && (
              <>
                <strong>Tuần {week.label}</strong>
                <br />
              </>
            )}
            Năm học {view.school_year_name}
            <br />
            In ngày {todayText()}
          </p>
        </div>
        <WeekGrid view={view} model={model} print />
      </div>
    </div>
  );
}

function EffectiveNote({ view }: { view: TimetableView }) {
  if (view.week && view.week.sources.length > 0) {
    return (
      <p className="mt-3 text-xs text-slate-500 print:mt-1 print:text-[9px]">
        {view.week.sources.map((s) => s.label).join(' · ')}
      </p>
    );
  }
  if (view.timetables.length === 0) return null;
  return (
    <p className="mt-3 text-xs text-slate-500 print:mt-1 print:text-[9px]">
      {view.timetables
        .map(
          (t) =>
            `TKB ${LEVEL_SHORT[t.school_level]} số ${t.code}, áp dụng từ ${formatDate(t.effective_from)}`,
        )
        .join(' · ')}
    </p>
  );
}

type Model = ReturnType<typeof useModel>;

// ---------- Xem theo ngày (điện thoại) ----------

function DayView({ view, model }: { view: TimetableView; model: Model }) {
  const [day, setDay] = useState(() => initialDay(view));
  const [direction, setDirection] = useState<'left' | 'right' | null>(null);
  const touch = useRef<{ x: number; y: number } | null>(null);
  const today = todayIn(view);

  const go = (next: number) => {
    if (next < 1 || next > 6 || next === day) return;
    setDirection(next > day ? 'left' : 'right');
    setDay(next);
  };

  const sessions = SESSIONS.map((session) => {
    const rows = model.slots
      .filter((slot) => slot.session === session)
      .flatMap((slot) =>
        slot.periods.map((period) => ({
          period,
          entries: model.byDayPeriod.get(`${day}|${period.id}`) ?? [],
        })),
      )
      // Nhiều cấp (GV dạy cả TH và THCS, phòng dùng chung): chỉ hiện tiết có dạy
      .filter((row) => !model.multiLevel || row.entries.length > 0)
      .sort((a, b) => a.period.start_time.localeCompare(b.period.start_time));
    return { session, rows, busy: rows.some((r) => r.entries.length > 0) };
  }).filter((s) => s.busy);

  return (
    <div>
      <div className="mb-3 flex items-center gap-1">
        <button
          type="button"
          onClick={() => go(day - 1)}
          disabled={day === 1}
          className="rounded-lg px-2 py-2 text-xl text-slate-600 disabled:opacity-30"
          aria-label="Ngày trước"
        >
          ‹
        </button>
        <div className="grid flex-1 grid-cols-6 gap-1">
          {DAYS.map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => go(d)}
              aria-current={d === day ? 'date' : undefined}
              className={cx(
                'relative rounded-lg py-2 text-sm font-semibold',
                d === day ? 'bg-blue-700 text-white' : 'bg-white text-slate-700',
              )}
            >
              {DAY_SHORT[d]}
              {d === today && (
                <span
                  className={cx(
                    'absolute top-1 right-1 h-1.5 w-1.5 rounded-full',
                    d === day ? 'bg-white' : 'bg-blue-600',
                  )}
                  title="Hôm nay"
                />
              )}
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={() => go(day + 1)}
          disabled={day === 6}
          className="rounded-lg px-2 py-2 text-xl text-slate-600 disabled:opacity-30"
          aria-label="Ngày sau"
        >
          ›
        </button>
      </div>

      <div
        className="min-h-[50dvh] touch-pan-y"
        onTouchStart={(e) => {
          touch.current = { x: e.touches[0].clientX, y: e.touches[0].clientY };
        }}
        onTouchEnd={(e) => {
          const start = touch.current;
          touch.current = null;
          if (!start) return;
          const dx = e.changedTouches[0].clientX - start.x;
          const dy = e.changedTouches[0].clientY - start.y;
          if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5)
            go(dx < 0 ? day + 1 : day - 1);
        }}
      >
        <div
          key={day}
          className={cx(
            direction === 'left' && 'animate-slide-from-right',
            direction === 'right' && 'animate-slide-from-left',
          )}
        >
          <h2 className="mb-2 text-lg font-semibold">
            {dayHeader(view, day)}
            {day === today && (
              <span className="ml-2 text-sm font-normal text-blue-700">(hôm nay)</span>
            )}
          </h2>
          {sessions.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-8 text-center text-slate-500">
              Không có tiết nào trong ngày này.
            </div>
          ) : (
            <div className="space-y-4">
              {sessions.map(({ session, rows }) => (
                <section key={session}>
                  <h3 className="mb-1.5 text-sm font-semibold tracking-wide text-slate-500 uppercase">
                    Buổi {SESSION_LABELS[session].toLowerCase()}
                  </h3>
                  <ol className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white">
                    {rows.map(({ period, entries }) => (
                      <li key={period.id} className="flex gap-3 px-3 py-3">
                        <div className="w-16 shrink-0 text-center">
                          <p className="text-sm font-semibold text-slate-800">
                            Tiết {period.period_number}
                          </p>
                          <p className="text-xs text-slate-500">
                            {period.start_time}
                            <br />
                            {period.end_time}
                          </p>
                          {model.multiLevel && (
                            <p className="mt-0.5 text-[10px] font-medium text-slate-400">
                              {LEVEL_SHORT[period.school_level]}
                            </p>
                          )}
                        </div>
                        <div className="min-w-0 flex-1 space-y-2">
                          {entries.length === 0 ? (
                            <p className="py-2 text-slate-400">—</p>
                          ) : (
                            entries.map((entry, index) => (
                              <EntryLines key={index} entry={entry} kind={view.kind} />
                            ))
                          )}
                        </div>
                      </li>
                    ))}
                  </ol>
                </section>
              ))}
            </div>
          )}
        </div>
        <p className="mt-3 text-center text-xs text-slate-400">Vuốt sang trái/phải để đổi ngày</p>
      </div>
    </div>
  );
}

function EntryLines({ entry, kind }: { entry: EntryView; kind: TimetableView['kind'] }) {
  const details: string[] = [];
  if (kind === 'room' && entry.class_code) details.push(`Lớp ${entry.class_code}`);
  if (kind !== 'teacher' && entry.teacher_name) details.push(entry.teacher_name);
  if (kind !== 'room' && entry.room_name) details.push(entry.room_name);
  const off = entry.change === 'cancelled' || entry.change === 'away';
  return (
    <div>
      {entry.change && <ChangeTag entry={entry} />}
      <p
        className={cx(
          'text-base leading-snug font-semibold text-slate-900',
          off && 'text-slate-500 line-through',
        )}
      >
        {kind === 'teacher' && entry.class_code ? (
          <>
            <span className="mr-2 rounded-md bg-blue-100 px-1.5 py-0.5 text-sm text-blue-800">
              {entry.class_code}
            </span>
            {entry.subject_name}
          </>
        ) : (
          entry.subject_name
        )}
      </p>
      {details.length > 0 && <p className="text-sm text-slate-600">{details.join(' · ')}</p>}
      {entry.change_note && <p className="text-xs text-slate-600">{entry.change_note}</p>}
    </div>
  );
}

function ChangeTag({ entry, small = false }: { entry: EntryView; small?: boolean }) {
  return (
    <span
      className={cx(
        'inline-block rounded px-1 font-semibold',
        small ? 'text-[0.75em] leading-tight' : 'mb-0.5 text-xs',
        CHANGE_STYLE[entry.change ?? ''] ?? 'bg-slate-100',
      )}
      title={entry.change_note ?? undefined}
    >
      {entry.change_label}
    </span>
  );
}

// ---------- Lưới cả tuần (máy tính, bản in) ----------

function WeekGrid({
  view,
  model,
  print = false,
}: {
  view: TimetableView;
  model: Model;
  print?: boolean;
}) {
  const slots = model.slots.filter((slot) => model.busySessions.has(slot.session));
  const sessionCount = (session: string) => slots.filter((s) => s.session === session).length;
  const today = todayIn(view);

  return (
    <table
      className={cx(
        'w-full border-collapse text-center',
        print ? 'table-fixed text-[10px] leading-tight' : 'min-w-[720px] text-sm',
      )}
    >
      <thead>
        <tr className={cx(print ? 'bg-slate-100' : 'bg-slate-50')}>
          <th className={cx('border border-slate-300 px-1 py-1.5', print ? 'w-[7%]' : 'w-24')}>
            Buổi
          </th>
          <th className={cx('border border-slate-300 px-1 py-1.5', print ? 'w-[9%]' : 'w-28')}>
            Tiết
          </th>
          {DAYS.map((d) => (
            <th
              key={d}
              className={cx(
                'border border-slate-300 px-1 py-1.5',
                !print && d === today && 'bg-blue-50 text-blue-800',
              )}
            >
              {dayHeader(view, d)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {slots.map((slot, index) => {
          const firstOfSession = index === 0 || slots[index - 1].session !== slot.session;
          return (
            <tr
              key={slot.key}
              className={cx(firstOfSession && index > 0 && 'border-t-2 border-t-slate-500')}
            >
              {firstOfSession && (
                <th
                  rowSpan={sessionCount(slot.session)}
                  className="border border-slate-300 bg-slate-50 px-1 font-semibold"
                >
                  {SESSION_LABELS[slot.session]}
                </th>
              )}
              <th className="border border-slate-300 px-1 py-1 font-normal">
                <span className="font-semibold">Tiết {slot.periodNumber}</span>
                {slot.periods.map((p) => (
                  <span key={p.id} className="block text-[0.8em] text-slate-500">
                    {model.multiLevel && `${LEVEL_SHORT[p.school_level]} `}
                    {p.start_time}–{p.end_time}
                  </span>
                ))}
              </th>
              {DAYS.map((d) => {
                const entries = model.byCell.get(`${d}|${slot.key}`) ?? [];
                return (
                  <td
                    key={d}
                    className={cx(
                      'border border-slate-300 px-1 py-1 align-middle',
                      !print && d === today && 'bg-blue-50/40',
                    )}
                  >
                    {entries.map((entry, i) => (
                      <GridCell
                        key={i}
                        entry={entry}
                        kind={view.kind}
                        level={
                          model.multiLevel
                            ? model.periodById.get(entry.period_id)?.school_level
                            : undefined
                        }
                      />
                    ))}
                  </td>
                );
              })}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function GridCell({
  entry,
  kind,
  level,
}: {
  entry: EntryView;
  kind: TimetableView['kind'];
  level?: string;
}) {
  const second =
    kind === 'class' ? entry.teacher_name : kind === 'teacher' ? null : entry.teacher_name;
  const off = entry.change === 'cancelled' || entry.change === 'away';
  return (
    <div className="py-0.5">
      {entry.change && <ChangeTag entry={entry} small />}
      <p className={cx('font-semibold', off && 'text-slate-500 line-through')}>
        {kind !== 'class' && entry.class_code && <span>{entry.class_code} – </span>}
        {entry.subject_short || entry.subject_name}
        {level && (
          <span className="ml-1 text-[0.8em] font-normal text-slate-500">
            ({LEVEL_SHORT[level as 'primary' | 'secondary']})
          </span>
        )}
      </p>
      {second && <p className="text-[0.85em] text-slate-600">{second}</p>}
      {entry.room_code && kind !== 'room' && (
        <p className="text-[0.8em] text-slate-500">{entry.room_code}</p>
      )}
      {entry.change_note && entry.change !== 'cancelled' && (
        <p className="text-[0.75em] text-slate-500">{entry.change_note}</p>
      )}
    </div>
  );
}

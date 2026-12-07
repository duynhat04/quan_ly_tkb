/** Dựng lưới TKB cả tuần (dòng = buổi + tiết, cột = thứ) cho một lớp / GV / phòng.
 * Dùng chung cho lưới xem phương án và lưới sửa bản nháp. */
import type { PeriodView, PlacedEntry, SolverLookup } from '../api/types.ts';
import { DAY_LABELS } from './labels.ts';

export type GridKind = 'class' | 'teacher' | 'room';
export interface GridTarget {
  kind: GridKind;
  id: number;
}

export interface GridRow {
  key: string; // `${session}-${period_number}`
  session: string;
  number: number;
  periods: PeriodView[]; // TH và THCS cùng số tiết thì chung một dòng
}

export interface GridModel {
  names: {
    subject: Map<number, string>;
    teacher: Map<number, string>;
    room: Map<number, string>;
    class: Map<number, string>;
  };
  rows: GridRow[];
  byCell: Map<string, PlacedEntry[]>; // `${day}|${row.key}`
  periodById: Map<number, PeriodView>;
  classLevel: Map<number, string>;
  multiLevel: boolean;
}

const SESSIONS = ['morning', 'afternoon'];

/** Khóa một ô lớp–thứ–tiết (dùng cho tô vi phạm, góp ý, nhảy tới ô). */
export function cellKey(classId: number | null, day: number, periodId: number): string {
  return `${classId}|${day}|${periodId}`;
}

export function entryOwner(kind: GridKind, entry: PlacedEntry): number | null {
  return kind === 'class' ? entry.class_id : kind === 'teacher' ? entry.teacher_id : entry.room_id;
}

export function buildGridModel(
  lookup: SolverLookup,
  entries: PlacedEntry[],
  target: GridTarget,
): GridModel {
  const names = {
    subject: new Map(lookup.subjects.map((s) => [s.id, s.short_name || s.name])),
    teacher: new Map(lookup.teachers.map((t) => [t.id, t.name])),
    room: new Map(lookup.rooms.map((r) => [r.id, r.code])),
    class: new Map(lookup.classes.map((c) => [c.id, c.code])),
  };
  const classLevel = new Map<number, string>(lookup.classes.map((c) => [c.id, c.school_level]));
  const mine = entries.filter((e) => entryOwner(target.kind, e) === target.id);
  let levels = new Set<string>(lookup.periods.map((p) => p.school_level));
  if (target.kind === 'class') {
    const level = classLevel.get(target.id);
    if (level) levels = new Set([level]);
  }
  const periodById = new Map(lookup.periods.map((p) => [p.id, p]));
  const used = new Set(mine.map((e) => periodById.get(e.period_id)?.session));
  const rows = new Map<string, GridRow>();
  for (const p of lookup.periods) {
    if (!levels.has(p.school_level)) continue;
    if (target.kind !== 'class' && !used.has(p.session)) continue;
    const key = `${p.session}-${p.period_number}`;
    const row = rows.get(key) ?? { key, session: p.session, number: p.period_number, periods: [] };
    row.periods.push(p);
    rows.set(key, row);
  }
  const sorted = [...rows.values()].sort(
    (a, b) => SESSIONS.indexOf(a.session) - SESSIONS.indexOf(b.session) || a.number - b.number,
  );
  const byCell = new Map<string, PlacedEntry[]>();
  for (const e of mine) {
    const p = periodById.get(e.period_id);
    if (!p) continue;
    const key = `${e.day}|${p.session}-${p.period_number}`;
    byCell.set(key, [...(byCell.get(key) ?? []), e]);
  }
  return { names, rows: sorted, byCell, periodById, classLevel, multiLevel: levels.size > 1 };
}

/** Số dòng của một buổi (để gộp ô "Buổi"). */
export function sessionRowCount(rows: GridRow[], session: string): number {
  return rows.filter((r) => r.session === session).length;
}

export interface CellRef {
  class_id: number;
  day: number;
  period_id: number;
}

/** "6A · Thứ 3 · tiết 2" (thêm "chiều" với tiết buổi chiều). */
export function cellText(lookup: SolverLookup, cell: CellRef): string {
  const cls = lookup.classes.find((c) => c.id === cell.class_id)?.code ?? '?';
  const period = lookup.periods.find((p) => p.id === cell.period_id);
  const session = period?.session === 'afternoon' ? ' chiều' : '';
  return `${cls} · ${DAY_LABELS[cell.day]} · tiết ${period?.period_number ?? '?'}${session}`;
}

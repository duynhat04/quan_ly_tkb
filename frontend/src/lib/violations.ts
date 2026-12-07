/** Tô ô vi phạm trên lưới bản nháp và so sánh vi phạm trước/sau khi đổi ô.
 * Đỏ: vi phạm điều kiện bắt buộc. Vàng: vi phạm điều kiện ưu tiên. */
import type { ReportItem, TimetableCheck, Violation } from '../api/types.ts';
import { cellKey } from './gridModel.ts';

export type Severity = 'hard' | 'soft';

/** Vi phạm ưu tiên dính tới nhiều tiết (vd số buổi nghỉ của GV) không tô vàng cả loạt ô,
 * chỉ hiện trong danh sách; bấm vào thì lưới làm nổi các ô đó. */
const SOFT_MARK_LIMIT = 4;

export function severityOf(item: ReportItem): Severity {
  return item.strength === 'required' ? 'hard' : 'soft';
}

/** Ô lớp–thứ–tiết → mức vi phạm nặng nhất (đỏ thắng vàng). */
export function buildMarks(check: TimetableCheck | null | undefined): Map<string, Severity> {
  const marks = new Map<string, Severity>();
  for (const item of check?.report ?? []) {
    if (item.violated === 0) continue;
    const severity = severityOf(item);
    for (const v of item.violations) {
      if (severity === 'soft' && v.cells.length > SOFT_MARK_LIMIT) continue;
      for (const c of v.cells) {
        const key = cellKey(c.class_id, c.day, c.period_id);
        if (severity === 'hard' || !marks.has(key)) marks.set(key, severity);
      }
    }
  }
  return marks;
}

export interface ViolationLine {
  severity: Severity;
  constraint: string;
  violation: Violation;
}

export function violationLines(check: TimetableCheck | null | undefined): ViolationLine[] {
  const lines: ViolationLine[] = [];
  for (const item of check?.report ?? []) {
    for (const v of item.violations) {
      lines.push({ severity: severityOf(item), constraint: item.text, violation: v });
    }
  }
  return lines;
}

function lineKey(line: ViolationLine): string {
  return `${line.severity}|${line.constraint}|${line.violation.message}`;
}

/** Vi phạm phát sinh và vi phạm đã hết sau một lần đổi ô. */
export function diffViolations(
  before: TimetableCheck | null | undefined,
  after: TimetableCheck | null | undefined,
): { added: ViolationLine[]; removed: ViolationLine[] } {
  const old = violationLines(before);
  const now = violationLines(after);
  const oldKeys = new Set(old.map(lineKey));
  const nowKeys = new Set(now.map(lineKey));
  return {
    added: now.filter((l) => !oldKeys.has(lineKey(l))),
    removed: old.filter((l) => !nowKeys.has(lineKey(l))),
  };
}

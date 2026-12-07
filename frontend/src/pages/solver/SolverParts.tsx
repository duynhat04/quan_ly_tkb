/** Thành phần dùng chung cho các trang bộ xếp TKB. */
import type { SolverIssue, Violation } from '../../api/types.ts';
import { Alert } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';

/** Lỗi/lưu ý của bước kiểm tra trước, kèm gợi ý nên nới điều kiện nào. */
export function IssueList({ issues }: { issues: SolverIssue[] }) {
  if (issues.length === 0) return null;
  return (
    <ul className="space-y-2">
      {issues.map((issue, index) => (
        <li key={index}>
          <Alert
            tone={issue.severity === 'error' ? 'error' : 'warning'}
            title={issue.severity === 'error' ? 'Lỗi – phải sửa trước khi xếp' : 'Lưu ý'}
          >
            <p>{issue.message}</p>
            {issue.suggestion && <p className="mt-1 font-medium">Gợi ý: {issue.suggestion}</p>}
          </Alert>
        </li>
      ))}
    </ul>
  );
}

/** Thanh phần trăm (đạt bao nhiêu % điều kiện ưu tiên, tiến độ). */
export function PercentBar({ value, label }: { value: number; label?: string }) {
  const tone = value >= 99.95 ? 'bg-green-600' : value >= 80 ? 'bg-amber-500' : 'bg-red-500';
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
      role="progressbar"
      aria-valuenow={Math.round(value)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      <div className={cx('h-full rounded-full', tone)} style={{ width: `${value}%` }} />
    </div>
  );
}

/** Danh sách vi phạm; bấm một dòng để xem ô đó trên lưới. */
export function ViolationList({
  violations,
  total,
  onPick,
}: {
  violations: Violation[];
  total: number;
  onPick?: (violation: Violation) => void;
}) {
  return (
    <ul className="mt-2 space-y-1 text-sm">
      {violations.map((v, index) => (
        <li key={index}>
          {onPick ? (
            <button
              type="button"
              onClick={() => onPick(v)}
              className="w-full rounded-lg px-2 py-1 text-left text-slate-700 hover:bg-red-50"
            >
              • {v.message}
            </button>
          ) : (
            <span className="px-2 text-slate-700">• {v.message}</span>
          )}
        </li>
      ))}
      {total > violations.length && (
        <li className="px-2 text-xs text-slate-500">
          … và {total - violations.length} vi phạm khác
        </li>
      )}
    </ul>
  );
}

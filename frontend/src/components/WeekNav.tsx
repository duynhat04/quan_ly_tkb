/** Thanh chọn tuần: ‹ Tuần trước · 14/12 – 19/12/2026 · Tuần sau ›. */
import { cx } from '../lib/cx.ts';

export function WeekNav({
  label,
  prev,
  next,
  isCurrent,
  onChange,
  className,
}: {
  label: string;
  prev: string | null;
  next: string | null;
  isCurrent?: boolean;
  onChange: (week: string) => void;
  className?: string;
}) {
  const button =
    'rounded-lg px-3 py-2 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:text-slate-300 disabled:hover:bg-transparent';
  return (
    <div
      className={cx(
        'flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-1 py-1',
        className,
      )}
    >
      <button
        type="button"
        className={button}
        disabled={!prev}
        onClick={() => prev && onChange(prev)}
        aria-label="Tuần trước"
      >
        ‹ <span className="hidden sm:inline">Tuần trước</span>
      </button>
      <p className="text-center text-sm font-semibold text-slate-800 sm:text-base">
        Tuần {label}
        {isCurrent && <span className="ml-1 font-normal text-blue-700">(tuần này)</span>}
      </p>
      <button
        type="button"
        className={button}
        disabled={!next}
        onClick={() => next && onChange(next)}
        aria-label="Tuần sau"
      >
        <span className="hidden sm:inline">Tuần sau</span> ›
      </button>
    </div>
  );
}

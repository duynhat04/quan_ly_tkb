import { useQuery } from '@tanstack/react-query';

import { fetchHealth } from '../api/health.ts';
import { cx } from '../lib/cx.ts';

/** Đèn trạng thái máy chủ: "Kết nối CSDL: OK" / "LỖI" (tự kiểm tra lại mỗi 60 giây). */
export function HealthBadge({ className }: { className?: string }) {
  const { data, isPending, isError, error } = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    refetchInterval: 60_000,
    retry: 1,
  });

  let tone: 'checking' | 'ok' | 'error';
  let label: string;
  let hint: string | null = null;
  if (isPending) {
    tone = 'checking';
    label = 'Đang kiểm tra kết nối…';
  } else if (isError) {
    tone = 'error';
    label = 'Kết nối CSDL: LỖI';
    hint = error.message;
  } else if (data.database.status === 'ok') {
    tone = 'ok';
    label = 'Kết nối CSDL: OK';
  } else {
    tone = 'error';
    label = 'Kết nối CSDL: LỖI';
    hint = data.database.detail ?? 'Không kết nối được cơ sở dữ liệu.';
  }

  return (
    <div className={cx('text-sm', className)} aria-live="polite">
      <span className="inline-flex items-center gap-2">
        <span
          className={cx(
            'h-2.5 w-2.5 rounded-full',
            tone === 'checking' && 'animate-pulse bg-slate-400',
            tone === 'ok' && 'bg-green-500',
            tone === 'error' && 'bg-red-500',
          )}
        />
        <span className={cx(tone === 'error' ? 'text-red-700' : 'text-slate-600')}>{label}</span>
        {data?.version && <span className="text-slate-400">· phiên bản {data.version}</span>}
      </span>
      {hint && <span className="mt-1 block text-xs text-red-700">{hint}</span>}
    </div>
  );
}

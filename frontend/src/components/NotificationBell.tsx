/** Chuông thông báo trong app: tự tải lại mỗi 60 giây, bấm một thông báo để mở trang liên quan. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { api } from '../api/client.ts';
import type { NotificationItem, NotificationList } from '../api/types.ts';
import { cx } from '../lib/cx.ts';
import { formatDateTimeShort } from '../lib/datetime.ts';

const KEY = ['notifications'] as const;

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: KEY,
    queryFn: () => api.get<NotificationList>('/api/notifications'),
    refetchInterval: 60_000,
  });
  const read = useMutation({
    mutationFn: (ids: number[] | null) =>
      api.post<{ changed: number; unread: number }>('/api/notifications/read', { ids }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });

  const unread = list.data?.unread ?? 0;
  const items = list.data?.items ?? [];

  const openItem = (item: NotificationItem) => {
    if (!item.read) read.mutate([item.id]);
    setOpen(false);
    if (item.link) navigate(item.link);
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => {
          setOpen((v) => !v);
          if (!open) void list.refetch();
        }}
        className="relative rounded-lg bg-white/10 px-2.5 py-2 text-lg leading-none hover:bg-white/20"
        aria-label={unread ? `Thông báo, ${unread} chưa đọc` : 'Thông báo'}
        aria-expanded={open}
      >
        <span aria-hidden>🔔</span>
        {unread > 0 && (
          <span className="absolute -top-1 -right-1 min-w-5 rounded-full bg-red-600 px-1 text-center text-[11px] leading-5 font-semibold text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>
      {open && (
        <>
          <button
            type="button"
            className="fixed inset-0 z-30 cursor-default"
            aria-label="Đóng thông báo"
            onClick={() => setOpen(false)}
          />
          <div
            className="fixed inset-x-2 top-14 z-40 max-h-[75dvh] overflow-y-auto rounded-2xl border border-slate-200 bg-white text-slate-900 shadow-xl sm:absolute sm:inset-x-auto sm:top-11 sm:right-0 sm:w-96"
            role="dialog"
            aria-label="Thông báo"
          >
            <div className="sticky top-0 flex items-center justify-between border-b border-slate-100 bg-white px-4 py-3">
              <p className="font-semibold">Thông báo</p>
              {unread > 0 && (
                <button
                  type="button"
                  onClick={() => read.mutate(null)}
                  disabled={read.isPending}
                  className="text-sm font-medium text-blue-700 hover:underline"
                >
                  Đánh dấu đã đọc hết
                </button>
              )}
            </div>
            {items.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-slate-500">Chưa có thông báo nào.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {items.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => openItem(item)}
                      className={cx(
                        'block w-full px-4 py-3 text-left hover:bg-slate-50',
                        !item.read && 'bg-blue-50/60',
                      )}
                    >
                      <span className="flex items-start gap-2">
                        {!item.read && (
                          <span
                            className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-blue-600"
                            aria-label="Chưa đọc"
                          />
                        )}
                        <span className="min-w-0">
                          <span className={cx('block text-sm', !item.read && 'font-semibold')}>
                            {item.title}
                          </span>
                          {item.body && (
                            <span className="mt-0.5 block text-sm text-slate-600">{item.body}</span>
                          )}
                          <span className="mt-1 block text-xs text-slate-400">
                            {formatDateTimeShort(item.created_at)}
                          </span>
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
}

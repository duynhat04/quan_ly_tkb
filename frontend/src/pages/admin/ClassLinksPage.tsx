import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { flushSync } from 'react-dom';

import { PERM, can, useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { ClassLink } from '../../api/types.ts';
import { DoorSheet } from '../../components/DoorSheet.tsx';
import { QrCode } from '../../components/QrCode.tsx';
import { Alert, Button, Card, PageHeader, Spinner } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDateTimeShort } from '../../lib/datetime.ts';
import { LEVEL_LABELS } from '../../lib/labels.ts';
import { publicUrl, usePrintPageSize } from '../../lib/print.ts';

export default function ClassLinksPage() {
  usePrintPageSize('A4 portrait', '8mm');
  const { data: me } = useMe();
  const canManage = can(me, PERM.classLinksManage);
  const yearId = me?.school_year?.id;
  const queryClient = useQueryClient();
  const key = ['class-links', yearId];
  const links = useQuery({
    queryKey: key,
    queryFn: () => api.get<ClassLink[]>('/api/class-links', { school_year_id: yearId }),
    enabled: Boolean(yearId),
  });
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [printIds, setPrintIds] = useState<number[]>([]);
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [copied, setCopied] = useState<number | null>(null);

  useEffect(() => {
    const reset = () => setPrintIds([]);
    window.addEventListener('afterprint', reset);
    return () => window.removeEventListener('afterprint', reset);
  }, []);

  const rotate = useMutation({
    mutationFn: (link: ClassLink) =>
      api.post<ClassLink>(`/api/classes/${link.class_id}/public-link/rotate`),
    onSuccess: (link) => {
      void queryClient.invalidateQueries({ queryKey: key });
      void queryClient.invalidateQueries({ queryKey: ['timetable'] });
      setNotice({
        tone: 'success',
        text: `Đã đổi link lớp ${link.class_code}. Link và mã QR cũ không còn dùng được – hãy in phiếu mới.`,
      });
    },
    onError: (error) => setNotice({ tone: 'error', text: errorMessage(error) }),
  });

  const groups = useMemo(() => {
    const byGrade = new Map<number, ClassLink[]>();
    for (const link of links.data ?? []) {
      byGrade.set(link.grade, [...(byGrade.get(link.grade) ?? []), link]);
    }
    return [...byGrade.entries()].sort(([a], [b]) => a - b);
  }, [links.data]);

  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;

  const all = links.data ?? [];
  const printSheets = (ids: number[]) => {
    flushSync(() => setPrintIds(ids));
    window.print();
  };

  const copy = async (link: ClassLink) => {
    if (!link.path) return;
    try {
      await navigator.clipboard.writeText(publicUrl(link.path));
      setCopied(link.class_id);
      setTimeout(() => setCopied(null), 2000);
    } catch {
      window.prompt('Sao chép link này:', publicUrl(link.path));
    }
  };

  const toggle = (id: number, on: boolean) => {
    const next = new Set(selected);
    if (on) next.add(id);
    else next.delete(id);
    setSelected(next);
  };

  return (
    <div>
      <div className="print:hidden">
        <PageHeader
          title="Link lớp & mã QR"
          subtitle="Mỗi lớp một link công khai để học sinh/phụ huynh xem TKB không cần đăng nhập."
          actions={
            <>
              <Button
                variant="secondary"
                disabled={selected.size === 0}
                onClick={() => printSheets([...selected])}
              >
                In phiếu lớp đã chọn ({selected.size})
              </Button>
              <Button
                disabled={all.length === 0}
                onClick={() => printSheets(all.filter((l) => l.path).map((l) => l.class_id))}
              >
                In phiếu tất cả lớp
              </Button>
            </>
          }
        />
        <p className="mb-3 text-sm text-slate-600">
          Phiếu in khổ A4 dọc, mỗi lớp một trang, dán ở cửa lớp. Nếu link bị lộ ra ngoài, bấm{' '}
          <strong>Đổi link</strong>: link và mã QR cũ hết hiệu lực ngay, cần in phiếu mới.
        </p>
        {notice && (
          <Alert tone={notice.tone} className="mb-3">
            {notice.text}
          </Alert>
        )}
        {links.isPending ? (
          <Spinner />
        ) : links.isError ? (
          <Alert tone="error">{errorMessage(links.error)}</Alert>
        ) : all.length === 0 ? (
          <Alert tone="info">Chưa có lớp nào. Hãy nhập danh mục lớp trước.</Alert>
        ) : (
          <div className="space-y-4">
            {groups.map(([grade, items]) => (
              <section key={grade}>
                <h2 className="mb-2 text-sm font-semibold tracking-wide text-slate-500 uppercase">
                  Khối {grade} · {LEVEL_LABELS[items[0].school_level]}
                </h2>
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                  {items.map((link) => (
                    <Card
                      key={link.class_id}
                      className={cx(
                        'flex gap-3',
                        selected.has(link.class_id) && 'ring-2 ring-blue-400',
                      )}
                    >
                      {link.path ? (
                        <QrCode value={publicUrl(link.path)} size={96} className="shrink-0" />
                      ) : (
                        <div className="h-24 w-24 shrink-0 bg-slate-100" />
                      )}
                      <div className="min-w-0 flex-1">
                        <label className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            className="h-4 w-4"
                            checked={selected.has(link.class_id)}
                            onChange={(e) => toggle(link.class_id, e.target.checked)}
                          />
                          <span className="text-lg font-semibold">{link.class_code}</span>
                        </label>
                        <p className="truncate text-sm text-slate-600">
                          GVCN: {link.homeroom_name ?? '—'}
                        </p>
                        {link.path ? (
                          <a
                            href={link.path}
                            target="_blank"
                            rel="noreferrer"
                            className="block truncate text-xs text-blue-700 underline"
                          >
                            {publicUrl(link.path)}
                          </a>
                        ) : (
                          <p className="text-xs text-slate-500">Chưa có link</p>
                        )}
                        {link.created_at && (
                          <p className="text-xs text-slate-400">
                            Tạo lúc {formatDateTimeShort(link.created_at)}
                          </p>
                        )}
                        <div className="mt-2 flex flex-wrap gap-1">
                          <Button size="sm" variant="ghost" onClick={() => void copy(link)}>
                            {copied === link.class_id ? 'Đã chép ✓' : 'Sao chép'}
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => printSheets([link.class_id])}
                          >
                            In phiếu
                          </Button>
                          {canManage && (
                            <Button
                              size="sm"
                              variant="ghost"
                              className="text-red-700 hover:bg-red-50"
                              disabled={rotate.isPending}
                              onClick={() => {
                                const ok = window.confirm(
                                  `Đổi link lớp ${link.class_code}?\n\nLink và mã QR cũ (kể cả phiếu đã dán) sẽ KHÔNG dùng được nữa. Cần in phiếu mới.`,
                                );
                                if (ok) {
                                  setNotice(null);
                                  rotate.mutate(link);
                                }
                              }}
                            >
                              Đổi link
                            </Button>
                          )}
                        </div>
                      </div>
                    </Card>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>

      <div className="hidden print:block">
        {all
          .filter((l) => printIds.includes(l.class_id) && l.path)
          .map((l) => (
            <DoorSheet
              key={l.class_id}
              classCode={l.class_code}
              homeroomName={l.homeroom_name}
              schoolYearName={me?.school_year?.name}
              path={l.path!}
            />
          ))}
      </div>
    </div>
  );
}

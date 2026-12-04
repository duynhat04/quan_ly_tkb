import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Fragment, useState, type FormEvent } from 'react';

import { api, errorMessage } from '../../api/client.ts';
import type { AuditItem, AuditPage } from '../../api/types.ts';
import {
  Alert,
  Button,
  Card,
  Field,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDateTime, parseDateInput } from '../../lib/datetime.ts';
import { AUDIT_ACTION_LABELS, ENTITY_LABELS } from '../../lib/labels.ts';

const PAGE_SIZE = 50;

interface Filters {
  action: string;
  entity_type: string;
  date_from: string;
  date_to: string;
  q: string;
}

const EMPTY: Filters = { action: '', entity_type: '', date_from: '', date_to: '', q: '' };

export default function AuditLogPage() {
  const [draft, setDraft] = useState<Filters>(EMPTY);
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useState<number | null>(null);
  const [dateError, setDateError] = useState<string | null>(null);

  const facets = useQuery({
    queryKey: ['audit-facets'],
    queryFn: () => api.get<{ actions: string[]; entity_types: string[] }>('/api/audit-logs/facets'),
  });
  const logs = useQuery({
    queryKey: ['audit-logs', filters, page],
    queryFn: () =>
      api.get<AuditPage>('/api/audit-logs', {
        page,
        page_size: PAGE_SIZE,
        action: filters.action,
        entity_type: filters.entity_type,
        date_from: filters.date_from,
        date_to: filters.date_to,
        q: filters.q,
      }),
    placeholderData: keepPreviousData,
  });

  const apply = (event: FormEvent) => {
    event.preventDefault();
    const from = draft.date_from.trim() ? parseDateInput(draft.date_from) : '';
    const to = draft.date_to.trim() ? parseDateInput(draft.date_to) : '';
    if (from === null || to === null) return setDateError('Ngày phải có dạng dd/mm/yyyy.');
    setDateError(null);
    setPage(1);
    setFilters({ ...draft, date_from: from, date_to: to, q: draft.q.trim() });
  };

  const totalPages = logs.data ? Math.max(1, Math.ceil(logs.data.total / PAGE_SIZE)) : 1;

  return (
    <div>
      <PageHeader
        title="Nhật ký thay đổi"
        subtitle="Ai đã làm gì, lúc nào, dữ liệu trước và sau."
      />
      <Card className="mb-4">
        <form onSubmit={apply} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <Field label="Thao tác">
            <select
              className={inputClass}
              value={draft.action}
              onChange={(e) => setDraft({ ...draft, action: e.target.value })}
            >
              <option value="">Tất cả</option>
              {facets.data?.actions.map((a) => (
                <option key={a} value={a}>
                  {AUDIT_ACTION_LABELS[a] ?? a}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Đối tượng">
            <select
              className={inputClass}
              value={draft.entity_type}
              onChange={(e) => setDraft({ ...draft, entity_type: e.target.value })}
            >
              <option value="">Tất cả</option>
              {facets.data?.entity_types.map((t) => (
                <option key={t} value={t}>
                  {ENTITY_LABELS[t] ?? t}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Từ ngày">
            <input
              className={inputClass}
              placeholder="dd/mm/yyyy"
              inputMode="numeric"
              value={draft.date_from}
              onChange={(e) => setDraft({ ...draft, date_from: e.target.value })}
            />
          </Field>
          <Field label="Đến ngày">
            <input
              className={inputClass}
              placeholder="dd/mm/yyyy"
              inputMode="numeric"
              value={draft.date_to}
              onChange={(e) => setDraft({ ...draft, date_to: e.target.value })}
            />
          </Field>
          <Field label="Tìm (người, mã, ghi chú)">
            <input
              className={inputClass}
              value={draft.q}
              onChange={(e) => setDraft({ ...draft, q: e.target.value })}
            />
          </Field>
          <div className="flex items-end gap-2">
            <Button type="submit" className="flex-1">
              Lọc
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                setDraft(EMPTY);
                setFilters(EMPTY);
                setPage(1);
              }}
            >
              Xóa lọc
            </Button>
          </div>
        </form>
        {dateError && (
          <Alert tone="error" className="mt-3">
            {dateError}
          </Alert>
        )}
      </Card>

      {logs.isPending ? (
        <Spinner />
      ) : logs.isError ? (
        <Alert tone="error">{errorMessage(logs.error)}</Alert>
      ) : (
        <>
          <p className="mb-2 text-sm text-slate-600">{logs.data.total} dòng nhật ký</p>
          <Card className={cx('overflow-x-auto p-0 sm:p-0', logs.isFetching && 'opacity-60')}>
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-600 uppercase">
                <tr>
                  <th className="px-3 py-2">Thời điểm</th>
                  <th className="px-3 py-2">Người thực hiện</th>
                  <th className="px-3 py-2">Thao tác</th>
                  <th className="px-3 py-2">Đối tượng</th>
                  <th className="px-3 py-2">Ghi chú</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.data.items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-3 py-6 text-center text-slate-500">
                      Không có dòng nào.
                    </td>
                  </tr>
                )}
                {logs.data.items.map((item) => (
                  <Fragment key={item.id}>
                    <tr className="align-top">
                      <td className="px-3 py-2 whitespace-nowrap">
                        {formatDateTime(item.occurred_at)}
                      </td>
                      <td className="px-3 py-2">
                        {item.actor_name ?? '—'}
                        {item.actor_username && (
                          <span className="block text-xs text-slate-500">
                            {item.actor_username}
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        {AUDIT_ACTION_LABELS[item.action] ?? item.action}
                      </td>
                      <td className="px-3 py-2">
                        {ENTITY_LABELS[item.entity_type] ?? item.entity_type}
                        {item.entity_id && (
                          <span className="text-slate-500"> #{item.entity_id}</span>
                        )}
                      </td>
                      <td className="px-3 py-2">{item.note}</td>
                      <td className="px-3 py-2 text-right">
                        {(item.before || item.after) && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setOpenId(openId === item.id ? null : item.id)}
                          >
                            {openId === item.id ? 'Ẩn' : 'Chi tiết'}
                          </Button>
                        )}
                      </td>
                    </tr>
                    {openId === item.id && (
                      <tr>
                        <td colSpan={6} className="bg-slate-50 px-3 py-3">
                          <ChangeDetail item={item} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </Card>
          <div className="mt-3 flex items-center justify-center gap-3">
            <Button
              variant="secondary"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              ‹ Trang trước
            </Button>
            <span className="text-sm">
              Trang {page}/{totalPages}
            </span>
            <Button
              variant="secondary"
              size="sm"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Trang sau ›
            </Button>
          </div>
        </>
      )}
    </div>
  );
}

function show(value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

/** Bảng trước/sau: chỉ các trường có trong nhật ký, trường thay đổi tô đậm. */
function ChangeDetail({ item }: { item: AuditItem }) {
  const keys = [...new Set([...Object.keys(item.before ?? {}), ...Object.keys(item.after ?? {})])];
  return (
    <div className="overflow-x-auto">
      <table className="text-left text-xs">
        <thead className="text-slate-500">
          <tr>
            <th className="py-1 pr-4">Trường</th>
            {item.before && <th className="py-1 pr-4">Trước</th>}
            {item.after && <th className="py-1">Sau</th>}
          </tr>
        </thead>
        <tbody>
          {keys.map((key) => {
            const before = item.before?.[key];
            const after = item.after?.[key];
            const changed = item.before && item.after && show(before) !== show(after);
            return (
              <tr key={key} className={cx(changed && 'font-semibold text-blue-900')}>
                <td className="py-0.5 pr-4 font-mono">{key}</td>
                {item.before && <td className="py-0.5 pr-4 break-all">{show(before)}</td>}
                {item.after && <td className="py-0.5 break-all">{show(after)}</td>}
              </tr>
            );
          })}
        </tbody>
      </table>
      {item.ip_address && (
        <p className="mt-2 text-xs text-slate-500">Địa chỉ IP: {item.ip_address}</p>
      )}
    </div>
  );
}

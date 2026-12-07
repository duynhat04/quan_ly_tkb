/** Một bộ điều kiện: danh sách điều kiện dạng câu, bật/tắt, thêm/sửa, duyệt đề xuất, Excel. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

import { PERM, can, useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type {
  ConstraintItem,
  ConstraintSetDetail,
  ConstraintType,
  ImportPreview,
} from '../../api/types.ts';
import { PreviewPanel } from '../../components/ImportPreview.tsx';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDate } from '../../lib/datetime.ts';
import { APPROVAL_LABELS, APPROVAL_TONE, levelLabel } from '../../lib/labels.ts';
import { ConstraintForm } from './ConstraintForm.tsx';

type Filter = 'all' | 'required' | 'soft' | 'off' | 'pending' | 'availability';

const FILTERS: [Filter, string][] = [
  ['all', 'Tất cả'],
  ['required', 'Bắt buộc'],
  ['soft', 'Ưu tiên'],
  ['off', 'Đang tắt'],
  ['pending', 'Đề xuất'],
  ['availability', 'Lịch bận GV'],
];

function matches(c: ConstraintItem, filter: Filter): boolean {
  switch (filter) {
    case 'required':
      return c.strength === 'required' && c.approval_status === 'approved';
    case 'soft':
      return c.strength !== 'required' && c.approval_status === 'approved';
    case 'off':
      return !c.is_enabled;
    case 'pending':
      return c.approval_status !== 'approved';
    case 'availability':
      return c.availability_id !== null;
    default:
      return true;
  }
}

export default function ConstraintSetPage() {
  const { setId } = useParams();
  const id = Number(setId);
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<Filter>('all');
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState<ConstraintItem | 'new' | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);

  const detail = useQuery({
    queryKey: ['constraint-set', id],
    queryFn: () => api.get<ConstraintSetDetail>(`/api/constraint-sets/${id}`),
    enabled: Number.isFinite(id),
  });
  const types = useQuery({
    queryKey: ['constraint-types'],
    queryFn: () => api.get<ConstraintType[]>('/api/constraint-types'),
    staleTime: 10 * 60_000,
  });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['constraint-set', id] });
    void queryClient.invalidateQueries({ queryKey: ['constraint-sets'] });
  };
  // Bật/tắt đổi ngay trên màn hình; máy chủ báo lỗi thì trả lại như cũ
  const toggle = useMutation({
    mutationFn: (c: ConstraintItem) =>
      api.patch(`/api/constraints/${c.id}/enabled`, { is_enabled: !c.is_enabled }),
    onMutate: async (c) => {
      const key = ['constraint-set', id];
      await queryClient.cancelQueries({ queryKey: key });
      const before = queryClient.getQueryData<ConstraintSetDetail>(key);
      if (before) {
        queryClient.setQueryData<ConstraintSetDetail>(key, {
          ...before,
          constraints: before.constraints.map((x) =>
            x.id === c.id ? { ...x, is_enabled: !c.is_enabled } : x,
          ),
        });
      }
      return { before };
    },
    onError: (_error, _c, context) => {
      if (context?.before) queryClient.setQueryData(['constraint-set', id], context.before);
    },
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (c: ConstraintItem) => api.delete(`/api/constraints/${c.id}`),
    onSuccess: refresh,
  });
  const review = useMutation({
    mutationFn: ({ c, decision, note }: { c: ConstraintItem; decision: string; note?: string }) =>
      api.post(`/api/constraints/${c.id}/review`, { decision, note: note ?? null }),
    onSuccess: refresh,
  });

  const shown = useMemo(() => {
    const key = search.trim().toLowerCase();
    return (detail.data?.constraints ?? []).filter(
      (c) => matches(c, filter) && (!key || c.text.toLowerCase().includes(key)),
    );
  }, [detail.data, filter, search]);

  if (!me) return null;
  if (detail.isPending || types.isPending) return <Spinner />;
  if (detail.isError) return <Alert tone="error">{errorMessage(detail.error)}</Alert>;
  if (types.isError) return <Alert tone="error">{errorMessage(types.error)}</Alert>;

  const cset = detail.data;
  const canWrite = can(me, PERM.constraintsWrite);
  const canPropose = !canWrite && can(me, PERM.constraintsPropose);
  const actionError = toggle.error ?? remove.error ?? review.error;

  return (
    <div>
      <p className="mb-2 text-sm">
        <Link to="/dieu-kien" className="text-blue-700 underline">
          ← Các bộ điều kiện
        </Link>
      </p>
      <PageHeader
        title={cset.name}
        subtitle={
          <>
            {levelLabel(cset.school_level)} · {cset.enabled_count}/{cset.constraint_count} điều kiện
            đang bật
            {cset.pending_count > 0 && ` · ${cset.pending_count} đề xuất chờ duyệt`}
            {cset.include_availability && ' · Tự lấy lịch bận GV đã duyệt'}
          </>
        }
        actions={
          <>
            {(cset.can_edit || canPropose) && (
              <Button onClick={() => setEditing('new')}>
                {canPropose ? '+ Đề xuất điều kiện' : '+ Thêm điều kiện'}
              </Button>
            )}
            {can(me, PERM.timetableSolve) && (
              <Link
                to={`/xep-tkb?bo=${cset.id}&kiem-tra=1${cset.school_level ? `&cap=${cset.school_level}` : ''}`}
                className="inline-flex items-center justify-center rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-base font-medium text-slate-800 hover:bg-slate-50"
              >
                Kiểm tra trước
              </Link>
            )}
            <a
              href={`/api/constraint-sets/${cset.id}/export.xlsx`}
              className="inline-flex items-center justify-center rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-base font-medium text-slate-800 hover:bg-slate-50"
            >
              Xuất Excel
            </a>
            {cset.can_edit && (
              <>
                <Button variant="secondary" onClick={() => setImportOpen(true)}>
                  Nhập Excel
                </Button>
                <Button variant="ghost" onClick={() => setSettingsOpen(true)}>
                  Thông tin bộ
                </Button>
              </>
            )}
          </>
        }
      />
      {cset.description && (
        <p className="mb-3 text-sm whitespace-pre-line text-slate-700">{cset.description}</p>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="inline-flex flex-wrap rounded-xl bg-slate-200 p-1">
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => setFilter(value)}
              className={cx(
                'rounded-lg px-3 py-1.5 text-sm font-medium',
                filter === value ? 'bg-white text-blue-800 shadow-sm' : 'text-slate-600',
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <input
          className={cx(inputClass, 'w-auto min-w-48 flex-1 py-1.5')}
          placeholder="Tìm trong câu mô tả (tên GV, lớp, môn…)"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>
      {actionError && (
        <Alert tone="error" className="mb-3">
          {errorMessage(actionError)}
        </Alert>
      )}

      {shown.length === 0 ? (
        <EmptyState>Không có điều kiện nào.</EmptyState>
      ) : (
        <Card className="divide-y divide-slate-100 p-0 sm:p-0">
          {shown.map((c) => (
            <div
              key={c.id}
              className={cx(
                'flex flex-wrap items-start gap-3 px-3 py-3 sm:px-4',
                !c.is_enabled && 'opacity-60',
              )}
            >
              <div className="min-w-0 flex-1">
                <p className={cx('font-medium', c.strength === 'required' && 'text-slate-900')}>
                  {c.text}
                </p>
                <div className="mt-1 flex flex-wrap gap-1.5 text-xs">
                  <Badge tone={c.strength === 'required' ? 'red' : 'blue'}>
                    {c.strength_label}
                  </Badge>
                  {c.is_locked && <Badge tone="slate">🔒 Quy định Bộ</Badge>}
                  {c.availability_id !== null && <Badge tone="slate">Lịch bận GV</Badge>}
                  {c.approval_status !== 'approved' && (
                    <Badge tone={APPROVAL_TONE[c.approval_status]}>
                      {APPROVAL_LABELS[c.approval_status]}
                    </Badge>
                  )}
                  {!c.is_enabled && <Badge tone="amber">Đang tắt</Badge>}
                  {c.valid_kind !== 'year' && (
                    <Badge tone="slate">
                      {c.valid_kind === 'range'
                        ? `${formatDate(c.valid_from)} – ${formatDate(c.valid_to)}`
                        : c.valid_label}
                    </Badge>
                  )}
                </div>
                {(c.reason || c.reason_hidden) && (
                  <p className="mt-1 text-sm text-slate-600">
                    Lý do: {c.reason_hidden ? '(ẩn – chỉ PHT, HT xem)' : c.reason}
                  </p>
                )}
                {c.proposed_by_name && (
                  <p className="mt-1 text-xs text-slate-500">
                    Đề xuất: {c.proposed_by_name}
                    {c.review_note && ` · Ghi chú duyệt: ${c.review_note}`}
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-1">
                {c.can_review && (
                  <>
                    <Button
                      size="sm"
                      disabled={review.isPending}
                      onClick={() => review.mutate({ c, decision: 'approve' })}
                    >
                      Duyệt
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={review.isPending}
                      onClick={() => {
                        const note = window.prompt('Lý do từ chối (không bắt buộc):') ?? undefined;
                        review.mutate({ c, decision: 'reject', note });
                      }}
                    >
                      Từ chối
                    </Button>
                  </>
                )}
                {c.can_toggle && (
                  <label className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-sm hover:bg-slate-50">
                    <input
                      type="checkbox"
                      className="h-4 w-4"
                      checked={c.is_enabled}
                      disabled={toggle.isPending}
                      onChange={() => toggle.mutate(c)}
                    />
                    Bật
                  </label>
                )}
                {c.can_edit && (
                  <Button size="sm" variant="secondary" onClick={() => setEditing(c)}>
                    Sửa
                  </Button>
                )}
                {c.can_edit && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      if (window.confirm('Xóa điều kiện này?')) remove.mutate(c);
                    }}
                  >
                    Xóa
                  </Button>
                )}
              </div>
            </div>
          ))}
        </Card>
      )}

      {editing && (
        <ConstraintForm
          yearId={cset.school_year_id}
          setId={cset.id}
          types={types.data}
          item={editing === 'new' ? undefined : editing}
          canLock={can(me, PERM.constraintsLocked)}
          proposal={canPropose}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            refresh();
          }}
        />
      )}
      {settingsOpen && (
        <SetSettings
          cset={cset}
          onClose={() => setSettingsOpen(false)}
          onSaved={() => {
            setSettingsOpen(false);
            refresh();
          }}
        />
      )}
      {importOpen && (
        <ImportDialog setId={cset.id} onClose={() => setImportOpen(false)} onCommitted={refresh} />
      )}
    </div>
  );
}

function SetSettings({
  cset,
  onClose,
  onSaved,
}: {
  cset: ConstraintSetDetail;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(cset.name);
  const [description, setDescription] = useState(cset.description ?? '');
  const [includeAvailability, setIncludeAvailability] = useState(cset.include_availability);
  const save = useMutation({
    mutationFn: () =>
      api.put(`/api/constraint-sets/${cset.id}`, {
        name: name.trim(),
        description: description.trim() || null,
        include_availability: includeAvailability,
      }),
    onSuccess: onSaved,
  });
  return (
    <Modal open title="Thông tin bộ điều kiện" onClose={onClose}>
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
        <Field label="Tên bộ *">
          <input
            className={inputClass}
            value={name}
            required
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field label="Mô tả">
          <textarea
            className={inputClass}
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="h-4 w-4"
            checked={includeAvailability}
            onChange={(e) => setIncludeAvailability(e.target.checked)}
          />
          Tự lấy lịch bận, nguyện vọng GV đã duyệt vào bộ
        </label>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={save.isPending}>
            Lưu
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function ImportDialog({
  setId,
  onClose,
  onCommitted,
}: {
  setId: number;
  onClose: () => void;
  onCommitted: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const preview = useMutation({
    mutationFn: (selected: File) => {
      const form = new FormData();
      form.append('file', selected);
      return api.post<ImportPreview>(`/api/constraint-sets/${setId}/import/preview`, form);
    },
  });
  const reset = () => {
    preview.reset();
    setFile(null);
    if (fileRef.current) fileRef.current.value = '';
  };
  return (
    <Modal open wide title="Nhập bộ điều kiện từ Excel" onClose={onClose}>
      <div className="space-y-4">
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>
            Tải{' '}
            <a
              href="/api/constraint-types/template.xlsx"
              className="font-medium text-blue-700 underline"
            >
              file mẫu
            </a>{' '}
            hoặc bấm “Xuất Excel” để sửa trên bộ hiện có (giữ cột Mã điều kiện để cập nhật).
          </li>
          <li>Mỗi dòng một điều kiện; xem trang “Loại điều kiện” trong file để biết cách ghi.</li>
          <li>Hệ thống kiểm tra từng dòng, chỉ ghi khi mọi dòng hợp lệ.</li>
        </ol>
        {!preview.data && (
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (file) preview.mutate(file);
            }}
          >
            <Field label="File Excel (.xlsx)" className="min-w-0 flex-1">
              <input
                ref={fileRef}
                type="file"
                accept=".xlsx"
                className={cx(inputClass, 'py-2')}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </Field>
            <Button type="submit" disabled={!file || preview.isPending}>
              {preview.isPending ? 'Đang kiểm tra…' : 'Xem trước'}
            </Button>
          </form>
        )}
        {preview.isError && <Alert tone="error">{errorMessage(preview.error)}</Alert>}
        {preview.data && (
          <PreviewPanel
            key={preview.data.batch_id}
            preview={preview.data}
            commitUrl={`/api/constraint-sets/${setId}/import/${preview.data.batch_id}/commit`}
            onCommitted={onCommitted}
            onReset={reset}
          />
        )}
      </div>
    </Modal>
  );
}

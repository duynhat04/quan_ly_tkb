import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';

import { ME_KEY, PERM, can, useMe } from '../api/auth.ts';
import { api, errorMessage } from '../api/client.ts';
import type { BaseTimetable, ImportCommit, ImportPreview, Me } from '../api/types.ts';
import {
  Alert,
  Badge,
  Button,
  Card,
  Field,
  PageHeader,
  Spinner,
  inputClass,
} from '../components/ui.tsx';
import { cx } from '../lib/cx.ts';
import { formatDate, formatDateTimeShort, parseDateInput, todayText } from '../lib/datetime.ts';
import { LEVEL_LABELS, LEVEL_SHORT, TIMETABLE_STATUS_LABELS } from '../lib/labels.ts';

type Tab = 'catalog' | 'timetable';

const COUNT_LABELS: Record<string, string> = {
  created: 'thêm mới',
  updated: 'cập nhật',
  unchanged: 'giữ nguyên',
};

export default function ImportPage() {
  const { data: me } = useMe();
  const canCatalog = can(me, PERM.importRun);
  const canTimetable = can(me, PERM.timetableImport);
  const [tab, setTab] = useState<Tab>(canCatalog ? 'catalog' : 'timetable');
  if (!me) return null;

  if (!me.school_year) {
    return (
      <Alert tone="warning" title="Chưa có năm học hiện hành">
        Hãy tạo năm học ở{' '}
        <Link to="/danh-muc/nam-hoc" className="underline">
          Danh mục → Năm học
        </Link>{' '}
        trước khi nhập Excel.
      </Alert>
    );
  }

  return (
    <div>
      <PageHeader
        title="Nhập từ Excel"
        subtitle={`Năm học ${me.school_year.name}. Hệ thống kiểm tra toàn bộ file trước; có lỗi thì chưa ghi gì vào CSDL.`}
      />
      <div className="mb-4 inline-flex rounded-xl bg-slate-200 p-1" role="tablist">
        {canCatalog && (
          <TabButton active={tab === 'catalog'} onClick={() => setTab('catalog')}>
            Danh mục
          </TabButton>
        )}
        {canTimetable && (
          <TabButton active={tab === 'timetable'} onClick={() => setTab('timetable')}>
            TKB đang dùng
          </TabButton>
        )}
      </div>
      {tab === 'catalog' ? <CatalogImport me={me} /> : <TimetableImport me={me} />}
    </div>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={cx(
        'rounded-lg px-4 py-1.5 text-sm font-medium',
        active ? 'bg-white text-blue-800 shadow-sm' : 'text-slate-600',
      )}
    >
      {children}
    </button>
  );
}

// ---------- Nhập danh mục ----------

function CatalogImport({ me }: { me: Me }) {
  const yearId = me.school_year!.id;
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);

  const preview = useMutation({
    mutationFn: (selected: File) => {
      const form = new FormData();
      form.append('file', selected);
      return api.post<ImportPreview>(`/api/school-years/${yearId}/imports/catalog/preview`, form);
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (file) preview.mutate(file);
  };

  return (
    <div className="space-y-4">
      <Card>
        <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm text-slate-700">
          <li>
            Tải{' '}
            <a
              href="/api/imports/catalog-template.xlsx"
              className="font-medium text-blue-700 underline"
            >
              file Excel mẫu trống
            </a>{' '}
            (có trang “Hướng dẫn”, cột có dấu * là bắt buộc).
          </li>
          <li>
            Điền các trang: Khung tiết, Tổ, Giáo viên, Môn, Phòng, Lớp, Kế hoạch tiết, Phân công.
          </li>
          <li>Chọn file, bấm “Xem trước”. Dòng lỗi tô đỏ; sửa file rồi chọn lại.</li>
          <li>
            Không còn lỗi thì bấm “Ghi vào CSDL”. Mã đã có sẽ được cập nhật, mã mới được thêm.
          </li>
        </ol>
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <Field label="File Excel (.xlsx)" className="min-w-0 flex-1">
            <input
              ref={fileRef}
              type="file"
              accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              className={cx(inputClass, 'py-2')}
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                preview.reset();
              }}
            />
          </Field>
          <Button type="submit" disabled={!file || preview.isPending}>
            {preview.isPending ? 'Đang kiểm tra…' : 'Xem trước'}
          </Button>
        </form>
      </Card>
      {preview.isError && <Alert tone="error">{errorMessage(preview.error)}</Alert>}
      {preview.data && (
        <PreviewPanel
          key={preview.data.batch_id}
          preview={preview.data}
          yearId={yearId}
          onReset={() => {
            preview.reset();
            setFile(null);
            if (fileRef.current) fileRef.current.value = '';
          }}
        />
      )}
    </div>
  );
}

// ---------- Nhập TKB đang dùng ----------

function TimetableImport({ me }: { me: Me }) {
  const yearId = me.school_year!.id;
  const levels = me.writable_levels;
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [level, setLevel] = useState(levels[0] ?? 'primary');
  const [code, setCode] = useState('');
  const [effective, setEffective] = useState(todayText());
  const [note, setNote] = useState('');
  const [localError, setLocalError] = useState<string | null>(null);

  const timetables = useQuery({
    queryKey: ['timetables', yearId],
    queryFn: () => api.get<BaseTimetable[]>(`/api/school-years/${yearId}/timetables`),
  });

  const preview = useMutation({
    mutationFn: (form: FormData) =>
      api.post<ImportPreview>(`/api/school-years/${yearId}/imports/timetable/preview`, form),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const date = parseDateInput(effective);
    if (!date) return setLocalError('Ngày áp dụng phải có dạng dd/mm/yyyy.');
    if (!file) return setLocalError('Hãy chọn file Excel.');
    if (!code.trim()) return setLocalError('Hãy nhập số hiệu TKB.');
    setLocalError(null);
    const form = new FormData();
    form.append('file', file);
    form.append('school_level', level);
    form.append('code', code.trim());
    form.append('effective_from', date);
    if (note.trim()) form.append('note', note.trim());
    preview.mutate(form);
  };

  return (
    <div className="space-y-4">
      <Card>
        <p className="mb-3 text-sm text-slate-700">
          Nhập TKB nhà trường đang dùng, mỗi cấp một file. TKB nhập vào ở trạng thái{' '}
          <strong>Đã ban hành</strong>; TKB cũ cùng cấp (nếu có) chuyển sang “Hết hiệu lực”. Mỗi
          dòng trong file là một tiết: Lớp | Thứ | Buổi | Tiết | Môn | Mã GV | Phòng.{' '}
          <a
            href="/api/imports/timetable-template.xlsx"
            className="font-medium text-blue-700 underline"
          >
            Tải file mẫu trống
          </a>
          .
        </p>
        <form onSubmit={submit} className="space-y-3">
          {localError && <Alert tone="error">{localError}</Alert>}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Cấp *">
              <select
                className={inputClass}
                value={level}
                onChange={(e) => {
                  setLevel(e.target.value as typeof level);
                  preview.reset();
                }}
              >
                {levels.map((l) => (
                  <option key={l} value={l}>
                    {LEVEL_LABELS[l]}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Số hiệu TKB *" hint={`Ví dụ 01/TKB-${LEVEL_SHORT[level]}`}>
              <input
                className={inputClass}
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
            </Field>
            <Field label="Áp dụng từ ngày *" hint="dd/mm/yyyy">
              <input
                className={inputClass}
                value={effective}
                inputMode="numeric"
                onChange={(e) => setEffective(e.target.value)}
              />
            </Field>
            <Field label="Ghi chú">
              <input
                className={inputClass}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </Field>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <Field label="File Excel (.xlsx)" className="min-w-0 flex-1">
              <input
                ref={fileRef}
                type="file"
                accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className={cx(inputClass, 'py-2')}
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  preview.reset();
                }}
              />
            </Field>
            <Button type="submit" disabled={preview.isPending}>
              {preview.isPending ? 'Đang kiểm tra…' : 'Xem trước'}
            </Button>
          </div>
        </form>
      </Card>
      {preview.isError && <Alert tone="error">{errorMessage(preview.error)}</Alert>}
      {preview.data && (
        <PreviewPanel
          key={preview.data.batch_id}
          preview={preview.data}
          yearId={yearId}
          commitLabel="Ban hành TKB này"
          onReset={() => {
            preview.reset();
            setFile(null);
            if (fileRef.current) fileRef.current.value = '';
          }}
        />
      )}

      <Card>
        <h2 className="mb-2 font-semibold">TKB gốc của năm học</h2>
        {timetables.isPending ? (
          <Spinner />
        ) : (timetables.data ?? []).length === 0 ? (
          <p className="text-sm text-slate-500">Chưa có TKB nào.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-600 uppercase">
                <tr>
                  <th className="py-2 pr-3">Cấp</th>
                  <th className="py-2 pr-3">Số hiệu</th>
                  <th className="py-2 pr-3">Áp dụng từ</th>
                  <th className="py-2 pr-3">Trạng thái</th>
                  <th className="py-2 pr-3">Ban hành lúc</th>
                  <th className="py-2">Ghi chú</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {timetables.data!.map((t) => (
                  <tr key={t.id}>
                    <td className="py-2 pr-3">{LEVEL_LABELS[t.school_level]}</td>
                    <td className="py-2 pr-3 font-medium">{t.code}</td>
                    <td className="py-2 pr-3">{formatDate(t.effective_from)}</td>
                    <td className="py-2 pr-3">
                      <Badge tone={t.status === 'published' ? 'green' : 'slate'}>
                        {TIMETABLE_STATUS_LABELS[t.status]}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3">{formatDateTimeShort(t.published_at)}</td>
                    <td className="py-2">{t.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

// ---------- Kết quả xem trước (dùng chung) ----------

function PreviewPanel({
  preview,
  yearId,
  onReset,
  commitLabel = 'Ghi vào CSDL',
}: {
  preview: ImportPreview;
  yearId: number;
  onReset: () => void;
  commitLabel?: string;
}) {
  const queryClient = useQueryClient();
  const [sheetName, setSheetName] = useState(
    () => preview.sheets.find((s) => s.error_rows > 0)?.name ?? preview.sheets[0]?.name ?? '',
  );
  const [onlyIssues, setOnlyIssues] = useState(!preview.can_commit);

  const commit = useMutation({
    mutationFn: () => api.post<ImportCommit>(`/api/imports/${preview.batch_id}/commit`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['catalog', yearId] });
      void queryClient.invalidateQueries({ queryKey: ['timetables', yearId] });
      void queryClient.invalidateQueries({ queryKey: ['timetable'] });
      void queryClient.invalidateQueries({ queryKey: ['assignment-warnings', yearId] });
      void queryClient.invalidateQueries({ queryKey: ME_KEY });
    },
  });

  const sheet = preview.sheets.find((s) => s.name === sheetName);
  const createCount = preview.sheets.reduce((n, s) => n + s.create_count, 0);
  const updateCount = preview.sheets.reduce((n, s) => n + s.update_count, 0);
  const rows = (sheet?.rows ?? []).filter(
    (r) => !onlyIssues || r.errors.length > 0 || r.warnings.length > 0,
  );

  if (commit.isSuccess) {
    return (
      <Alert tone="success" title="Đã ghi vào CSDL">
        <p>{commit.data.message}</p>
        <ul className="mt-2 list-disc pl-5">
          {Object.entries(commit.data.counts).map(([name, counts]) => (
            <li key={name}>
              {name}:{' '}
              {Object.entries(counts)
                .filter(([, v]) => v > 0)
                .map(([k, v]) => `${v} ${COUNT_LABELS[k] ?? k}`)
                .join(', ') || 'không thay đổi'}
            </li>
          ))}
        </ul>
        <Button variant="secondary" size="sm" className="mt-3" onClick={onReset}>
          Nhập file khác
        </Button>
      </Alert>
    );
  }

  return (
    <div className="space-y-4">
      {preview.can_commit ? (
        <Alert tone="success" title="Không có lỗi">
          File “{preview.file_name}”: {createCount} dòng thêm mới, {updateCount} dòng cập nhật
          {typeof preview.summary.entry_count === 'number' &&
            ` (${preview.summary.entry_count} tiết)`}
          .
          {preview.warnings.length > 0 &&
            ` Có ${preview.warnings.length} cảnh báo, nên xem trước khi ghi.`}
        </Alert>
      ) : (
        <Alert tone="error" title={`Có ${preview.error_row_count} dòng lỗi – chưa ghi gì vào CSDL`}>
          Sửa các dòng dưới đây trong file Excel rồi chọn lại file và bấm “Xem trước”.
        </Alert>
      )}

      {preview.errors.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold text-red-800">
            Danh sách lỗi ({preview.errors.length})
          </h2>
          <IssueTable issues={preview.errors} />
        </Card>
      )}
      {preview.warnings.length > 0 && (
        <details className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
          <summary className="cursor-pointer font-semibold text-amber-900">
            Cảnh báo ({preview.warnings.length}) – không chặn việc ghi
          </summary>
          <div className="mt-2">
            <IssueTable issues={preview.warnings} />
          </div>
        </details>
      )}

      {preview.sheets.length > 0 && (
        <Card className="p-0 sm:p-0">
          <div className="flex flex-wrap items-center gap-1 border-b border-slate-200 p-2">
            {preview.sheets.map((s) => (
              <button
                key={s.name}
                type="button"
                onClick={() => setSheetName(s.name)}
                className={cx(
                  'rounded-lg px-3 py-1.5 text-sm font-medium',
                  s.name === sheetName ? 'bg-blue-700 text-white' : 'hover:bg-slate-100',
                )}
              >
                {s.name}{' '}
                <span
                  className={cx(
                    'text-xs',
                    s.name === sheetName ? 'text-blue-100' : 'text-slate-500',
                  )}
                >
                  {s.total_rows}
                </span>
                {s.error_rows > 0 && (
                  <span className="ml-1 rounded-full bg-red-600 px-1.5 text-xs text-white">
                    {s.error_rows}
                  </span>
                )}
              </button>
            ))}
            <label className="ml-auto flex items-center gap-2 px-2 text-sm">
              <input
                type="checkbox"
                className="h-4 w-4"
                checked={onlyIssues}
                onChange={(e) => setOnlyIssues(e.target.checked)}
              />
              Chỉ dòng có lỗi/cảnh báo
            </label>
          </div>
          {sheet && sheet.sheet_errors.length > 0 && (
            <Alert tone="error" className="m-3">
              {sheet.sheet_errors.join(' ')}
            </Alert>
          )}
          {sheet && (
            <div className="max-h-[60vh] overflow-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 bg-slate-50 text-xs text-slate-600">
                  <tr>
                    <th className="px-2 py-2">Dòng</th>
                    {sheet.headers.map((h) => (
                      <th key={h} className="px-2 py-2 whitespace-nowrap">
                        {h}
                      </th>
                    ))}
                    <th className="px-2 py-2">Kết quả kiểm tra</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.length === 0 && (
                    <tr>
                      <td
                        colSpan={sheet.headers.length + 2}
                        className="px-2 py-6 text-center text-slate-500"
                      >
                        {onlyIssues ? 'Trang này không có dòng lỗi/cảnh báo.' : 'Trang trống.'}
                      </td>
                    </tr>
                  )}
                  {rows.map((r) => (
                    <tr
                      key={r.row}
                      className={cx(
                        r.errors.length > 0 && 'bg-red-50',
                        r.errors.length === 0 && r.warnings.length > 0 && 'bg-amber-50',
                      )}
                    >
                      <td className="px-2 py-1.5 text-slate-500">{r.row}</td>
                      {r.values.map((v, i) => (
                        <td key={i} className="px-2 py-1.5 whitespace-nowrap">
                          {v}
                        </td>
                      ))}
                      <td className="px-2 py-1.5">
                        {r.errors.map((e, i) => (
                          <p key={i} className="text-red-700">
                            ✗ {e}
                          </p>
                        ))}
                        {r.warnings.map((w, i) => (
                          <p key={i} className="text-amber-800">
                            ⚠ {w}
                          </p>
                        ))}
                        {r.errors.length === 0 && r.warnings.length === 0 && (
                          <span className="text-slate-500">
                            {r.action === 'create'
                              ? 'Thêm mới'
                              : r.action === 'update'
                                ? 'Cập nhật'
                                : 'OK'}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {commit.isError && <Alert tone="error">{errorMessage(commit.error)}</Alert>}
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="secondary" onClick={onReset}>
          Chọn file khác
        </Button>
        <Button
          onClick={() => commit.mutate()}
          disabled={!preview.can_commit || commit.isPending}
          title={preview.can_commit ? undefined : 'Còn lỗi, chưa ghi được'}
        >
          {commit.isPending ? 'Đang ghi…' : commitLabel}
        </Button>
      </div>
    </div>
  );
}

function IssueTable({ issues }: { issues: ImportPreview['errors'] }) {
  return (
    <div className="max-h-80 overflow-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-slate-600">
          <tr>
            <th className="py-1 pr-3">Trang</th>
            <th className="py-1 pr-3">Dòng</th>
            <th className="py-1 pr-3">Cột</th>
            <th className="py-1">Nội dung</th>
          </tr>
        </thead>
        <tbody>
          {issues.map((issue, index) => (
            <tr key={index} className="align-top">
              <td className="py-1 pr-3 whitespace-nowrap">{issue.sheet}</td>
              <td className="py-1 pr-3">{issue.row || '—'}</td>
              <td className="py-1 pr-3 whitespace-nowrap">{issue.column ?? ''}</td>
              <td className="py-1">{issue.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

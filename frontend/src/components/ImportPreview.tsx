import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';

import { api, errorMessage } from '../api/client.ts';
import type { ImportCommit, ImportPreview } from '../api/types.ts';
import { cx } from '../lib/cx.ts';
import { Alert, Button, Card } from './ui.tsx';

const COUNT_LABELS: Record<string, string> = {
  created: 'thêm mới',
  updated: 'cập nhật',
  unchanged: 'giữ nguyên',
  deleted: 'xóa',
};

const ACTION_LABELS: Record<string, string> = {
  create: 'Thêm mới',
  update: 'Cập nhật',
  unchanged: 'Không đổi',
};

/**
 * Kết quả kiểm tra file Excel: danh sách lỗi, cảnh báo, từng dòng; nút ghi vào CSDL.
 * commitUrl: API ghi bản xem trước; onCommitted: làm mới dữ liệu liên quan sau khi ghi.
 */
export function PreviewPanel({
  preview,
  commitUrl,
  onCommitted,
  onReset,
  commitLabel = 'Ghi vào CSDL',
}: {
  preview: ImportPreview;
  commitUrl: string;
  onCommitted?: () => void;
  onReset: () => void;
  commitLabel?: string;
}) {
  const [sheetName, setSheetName] = useState(
    () => preview.sheets.find((s) => s.error_rows > 0)?.name ?? preview.sheets[0]?.name ?? '',
  );
  const [onlyIssues, setOnlyIssues] = useState(!preview.can_commit);

  const commit = useMutation({
    mutationFn: () => api.post<ImportCommit>(commitUrl),
    onSuccess: () => onCommitted?.(),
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
                            {ACTION_LABELS[r.action ?? ''] ?? 'OK'}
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

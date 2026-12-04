import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { api, errorMessage } from '../../api/client.ts';
import type { AssignmentWarnings } from '../../api/types.ts';
import { Alert, Badge, Card, Spinner } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { useCatalogContext } from './context.ts';

/** Cảnh báo GV thiếu/vượt định mức tiết và lớp phân công chưa khớp kế hoạch. */
export default function WorkloadPage() {
  const { yearId } = useCatalogContext();
  const [onlyIssues, setOnlyIssues] = useState(true);
  const { data, isPending, error } = useQuery({
    queryKey: ['assignment-warnings', yearId],
    queryFn: () => api.get<AssignmentWarnings>(`/api/school-years/${yearId}/assignment-warnings`),
    enabled: Boolean(yearId),
  });

  if (!yearId) return <Alert tone="warning">Chưa có năm học.</Alert>;
  if (isPending) return <Spinner />;
  if (error) return <Alert tone="error">{errorMessage(error)}</Alert>;

  const issues = data.teachers.filter((t) => t.status !== 'ok');
  const teachers = onlyIssues ? issues : data.teachers;

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        So sánh tổng số tiết được phân công với định mức của từng GV.{' '}
        {issues.length === 0 ? (
          <span className="font-medium text-green-700">Mọi GV đều đúng định mức.</span>
        ) : (
          <span className="font-medium text-amber-700">
            {issues.length} GV thiếu hoặc vượt định mức.
          </span>
        )}
      </p>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          className="h-4 w-4"
          checked={onlyIssues}
          onChange={(e) => setOnlyIssues(e.target.checked)}
        />
        Chỉ hiện GV thiếu/vượt
      </label>
      <Card className="overflow-x-auto p-0 sm:p-0">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs text-slate-600 uppercase">
            <tr>
              <th className="px-3 py-2">Mã GV</th>
              <th className="px-3 py-2">Họ và tên</th>
              <th className="px-3 py-2 text-right">Định mức</th>
              <th className="px-3 py-2 text-right">Đã phân công</th>
              <th className="px-3 py-2">Tình trạng</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {teachers.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                  Không có GV nào thiếu hoặc vượt định mức.
                </td>
              </tr>
            )}
            {teachers.map((t) => (
              <tr
                key={t.teacher_id}
                className={cx(
                  t.status === 'over' && 'bg-red-50/60',
                  t.status === 'under' && 'bg-amber-50/60',
                )}
              >
                <td className="px-3 py-2">{t.code}</td>
                <td className="px-3 py-2">{t.full_name}</td>
                <td className="px-3 py-2 text-right">{t.quota}</td>
                <td className="px-3 py-2 text-right font-medium">{t.assigned}</td>
                <td className="px-3 py-2">
                  {t.status === 'ok' ? (
                    <Badge tone="green">Đủ</Badge>
                  ) : (
                    <span className="flex flex-wrap items-center gap-2">
                      <Badge tone={t.status === 'over' ? 'red' : 'amber'}>
                        {t.status === 'over' ? 'Vượt' : 'Thiếu'}
                      </Badge>
                      <span className="text-slate-700">{t.message}</span>
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {data.classes.length > 0 && (
        <Card>
          <h2 className="mb-2 font-semibold">Phân công chưa khớp kế hoạch tiết</h2>
          <ul className="space-y-1 text-sm">
            {data.classes.map((c, index) => (
              <li key={index}>
                <span className="font-medium">
                  {c.class_code} – {c.subject_code}:
                </span>{' '}
                {c.message}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

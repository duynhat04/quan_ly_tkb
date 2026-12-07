import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { ME_KEY, PERM, can, useSchoolYears } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { SchoolYear } from '../../api/types.ts';
import {
  Alert,
  Badge,
  Button,
  Card,
  Field,
  Modal,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { formatDate, parseDateInput } from '../../lib/datetime.ts';
import { useCatalogContext } from './context.ts';

export default function SchoolYearsPage() {
  const { me } = useCatalogContext();
  const canManage = can(me, PERM.schoolYearsManage);
  const years = useSchoolYears();
  const queryClient = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<SchoolYear | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['school-years'] });
    void queryClient.invalidateQueries({ queryKey: ME_KEY });
  };

  const setCurrent = useMutation({
    mutationFn: (year: SchoolYear) => api.post(`/api/school-years/${year.id}/set-current`),
    onSuccess: refresh,
    onError: (e) => setError(errorMessage(e)),
  });

  if (years.isPending) return <Spinner />;
  if (years.isError) return <Alert tone="error">{errorMessage(years.error)}</Alert>;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-600">
          Năm học hiện hành là năm GV thấy khi tra cứu TKB và khi tạo tài khoản.
        </p>
        {canManage && <Button onClick={() => setCreating(true)}>+ Thêm năm học</Button>}
      </div>
      {error && <Alert tone="error">{error}</Alert>}
      {years.data.length === 0 ? (
        <Alert tone="info">Chưa có năm học nào.</Alert>
      ) : (
        <Card className="overflow-x-auto p-0 sm:p-0">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs text-slate-600 uppercase">
              <tr>
                <th className="px-3 py-2">Mã</th>
                <th className="px-3 py-2">Tên</th>
                <th className="px-3 py-2">Bắt đầu</th>
                <th className="px-3 py-2">Kết thúc</th>
                <th className="px-3 py-2">Bắt đầu HK II</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {years.data.map((y) => (
                <tr key={y.id}>
                  <td className="px-3 py-2">{y.code}</td>
                  <td className="px-3 py-2">{y.name}</td>
                  <td className="px-3 py-2">{formatDate(y.start_date)}</td>
                  <td className="px-3 py-2">{formatDate(y.end_date)}</td>
                  <td className="px-3 py-2">
                    {y.semester2_start ? (
                      formatDate(y.semester2_start)
                    ) : (
                      <span className="text-slate-400">Chưa khai báo</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    {canManage && (
                      <Button size="sm" variant="ghost" onClick={() => setEditing(y)}>
                        Sửa
                      </Button>
                    )}
                    {y.is_current ? (
                      <Badge tone="green">Hiện hành</Badge>
                    ) : (
                      canManage && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={setCurrent.isPending}
                          onClick={() => {
                            if (window.confirm(`Đặt ${y.name} làm năm học hiện hành?`)) {
                              setError(null);
                              setCurrent.mutate(y);
                            }
                          }}
                        >
                          Đặt làm hiện hành
                        </Button>
                      )
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      {editing && (
        <EditYear
          year={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            refresh();
          }}
        />
      )}
      {creating && (
        <CreateYear
          hasCurrent={years.data.some((y) => y.is_current)}
          onClose={() => setCreating(false)}
          onCreated={() => {
            setCreating(false);
            refresh();
          }}
        />
      )}
    </div>
  );
}

function CreateYear({
  hasCurrent,
  onClose,
  onCreated,
}: {
  hasCurrent: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const startYear =
    new Date().getMonth() >= 6 ? new Date().getFullYear() : new Date().getFullYear() - 1;
  const [code, setCode] = useState(`${startYear}-${startYear + 1}`);
  const [name, setName] = useState(`${startYear}–${startYear + 1}`);
  const [start, setStart] = useState(`05/09/${startYear}`);
  const [end, setEnd] = useState(`31/05/${startYear + 1}`);
  const [semester2, setSemester2] = useState('');
  const [current, setCurrent] = useState(!hasCurrent);
  const [localError, setLocalError] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post('/api/school-years', body),
    onSuccess: onCreated,
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const startDate = parseDateInput(start);
    const endDate = parseDateInput(end);
    if (!startDate || !endDate) return setLocalError('Ngày phải có dạng dd/mm/yyyy.');
    if (endDate <= startDate) return setLocalError('Ngày kết thúc phải sau ngày bắt đầu.');
    const semester2Date = semester2.trim() ? parseDateInput(semester2) : null;
    if (semester2.trim() && !semester2Date)
      return setLocalError('Ngày HK II phải có dạng dd/mm/yyyy.');
    setLocalError(null);
    create.mutate({
      code: code.trim(),
      name: name.trim(),
      start_date: startDate,
      end_date: endDate,
      semester2_start: semester2Date,
      is_current: current,
    });
  };

  return (
    <Modal open title="Thêm năm học" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {(localError || create.isError) && (
          <Alert tone="error">{localError ?? errorMessage(create.error)}</Alert>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Mã năm học *">
            <input
              className={inputClass}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              required
            />
          </Field>
          <Field label="Tên hiển thị *">
            <input
              className={inputClass}
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </Field>
          <Field label="Ngày bắt đầu *" hint="dd/mm/yyyy">
            <input
              className={inputClass}
              value={start}
              onChange={(e) => setStart(e.target.value)}
              inputMode="numeric"
              required
            />
          </Field>
          <Field label="Ngày kết thúc *" hint="dd/mm/yyyy">
            <input
              className={inputClass}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
              inputMode="numeric"
              required
            />
          </Field>
          <Field label="Ngày bắt đầu học kỳ II" hint="dd/mm/yyyy – để chọn hiệu lực theo học kỳ">
            <input
              className={inputClass}
              value={semester2}
              onChange={(e) => setSemester2(e.target.value)}
              inputMode="numeric"
            />
          </Field>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="h-4 w-4"
            checked={current}
            onChange={(e) => setCurrent(e.target.checked)}
          />
          Đặt làm năm học hiện hành
        </label>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? 'Đang lưu…' : 'Lưu'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function EditYear({
  year,
  onClose,
  onSaved,
}: {
  year: SchoolYear;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(year.name);
  const [start, setStart] = useState(formatDate(year.start_date));
  const [end, setEnd] = useState(formatDate(year.end_date));
  const [semester2, setSemester2] = useState(formatDate(year.semester2_start));
  const [localError, setLocalError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch(`/api/school-years/${year.id}`, body),
    onSuccess: onSaved,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const startDate = parseDateInput(start);
    const endDate = parseDateInput(end);
    const semester2Date = semester2.trim() ? parseDateInput(semester2) : null;
    if (!startDate || !endDate || (semester2.trim() && !semester2Date)) {
      return setLocalError('Ngày phải có dạng dd/mm/yyyy.');
    }
    setLocalError(null);
    save.mutate({
      name: name.trim(),
      start_date: startDate,
      end_date: endDate,
      semester2_start: semester2Date,
    });
  };
  return (
    <Modal open title={`Sửa ${year.name}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {(localError || save.isError) && (
          <Alert tone="error">{localError ?? errorMessage(save.error)}</Alert>
        )}
        <Field label="Tên hiển thị *">
          <input
            className={inputClass}
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
        </Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Ngày bắt đầu *" hint="dd/mm/yyyy">
            <input
              className={inputClass}
              value={start}
              onChange={(e) => setStart(e.target.value)}
              inputMode="numeric"
              required
            />
          </Field>
          <Field label="Ngày kết thúc *" hint="dd/mm/yyyy">
            <input
              className={inputClass}
              value={end}
              onChange={(e) => setEnd(e.target.value)}
              inputMode="numeric"
              required
            />
          </Field>
          <Field label="Bắt đầu HK II" hint="Trống = chưa khai báo">
            <input
              className={inputClass}
              value={semester2}
              onChange={(e) => setSemester2(e.target.value)}
              inputMode="numeric"
            />
          </Field>
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? 'Đang lưu…' : 'Lưu'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

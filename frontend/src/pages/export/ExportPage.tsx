/** Xuất TKB tuần ra Excel để tải lên vnEdu. Chưa có mẫu vnEdu thật nên cột, thứ tự cột, định dạng
 * thứ/tiết/ngày và bảng đổi mã lớp/GV/môn đều cấu hình được (lưu trong CSDL): khi có file mẫu vnEdu
 * chỉ cần sửa cấu hình, không sửa mã. «Tải mẫu cấu hình» ra Excel để sửa rồi tải lên lại;
 * «Thử xuất» xem trước 20 dòng đầu. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type {
  ExportColumn,
  ExportMeta,
  ExportPreview,
  ExportProfile,
  ExportProfileData,
} from '../../api/types.ts';
import { WeekNav } from '../../components/WeekNav.tsx';
import {
  Alert,
  Badge,
  Button,
  Card,
  Field,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { addDays, todayIso, useWeekParam, weekStartOf, weekText } from '../../lib/week.ts';

type Form = ExportProfileData;

function toForm(p: ExportProfile): Form {
  return {
    name: p.name,
    sheet_name: p.sheet_name,
    include_header: p.include_header,
    columns: p.columns.map((c) => ({ ...c })),
    day_format: p.day_format,
    period_format: p.period_format,
    date_format: p.date_format,
    include_cancelled: p.include_cancelled,
    class_codes: p.class_codes,
    teacher_codes: p.teacher_codes,
    subject_codes: p.subject_codes,
  };
}

function formProblem(form: Form): string | null {
  if (!form.name.trim()) return 'Đặt tên cho cấu hình.';
  if (!form.sheet_name.trim()) return 'Ghi tên sheet.';
  if (/[[\]:*?/\\]/.test(form.sheet_name))
    return 'Tên sheet không được có các ký tự [ ] : * ? / \\';
  if (form.columns.length === 0) return 'Cần ít nhất một cột.';
  if (form.columns.some((c) => !c.header.trim())) return 'Ghi tên cho mọi cột.';
  return null;
}

export default function ExportPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const [weekParam, setWeek] = useWeekParam();
  // Mặc định: tuần hiện tại (Chủ nhật thì tuần sau), như trang xem TKB
  const today = todayIso();
  const week =
    weekParam ??
    (new Date(`${today}T00:00:00Z`).getUTCDay() === 0
      ? addDays(weekStartOf(today), 7)
      : weekStartOf(today));
  const [level, setLevel] = useState(params.get('cap') ?? 'all');
  const [chosenId, setProfileId] = useState<number | null>(null);
  // Bản đang sửa (chưa lưu) của cấu hình nào; null = đúng như đã lưu
  const [editing, setEditing] = useState<{ id: number; form: Form } | null>(null);
  const [preview, setPreview] = useState<ExportPreview | null>(null);
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const meta = useQuery({
    queryKey: ['export-meta'],
    queryFn: () => api.get<ExportMeta>('/api/export-profiles/meta'),
    staleTime: Infinity,
  });
  const profiles = useQuery({
    queryKey: ['export-profiles'],
    queryFn: () => api.get<ExportProfile[]>('/api/export-profiles'),
  });
  const selected: ExportProfile | undefined =
    profiles.data?.find((p) => p.id === chosenId) ??
    profiles.data?.find((p) => p.is_default) ??
    profiles.data?.[0];

  const profileId: number | null = selected?.id ?? null;
  const saved = useMemo(() => (selected ? toForm(selected) : null), [selected]);
  const form = editing && editing.id === profileId ? editing.form : saved;
  const setForm = (next: Form) => profileId !== null && setEditing({ id: profileId, form: next });

  const refreshProfiles = (next?: ExportProfile) => {
    if (next) {
      // Cập nhật ngay danh sách đang có (không chờ tải lại) để chọn được cấu hình vừa lưu
      queryClient.setQueryData<ExportProfile[]>(['export-profiles'], (old) => {
        const others = (old ?? []).filter((p) => p.id !== next.id);
        const list = next.is_default ? others.map((p) => ({ ...p, is_default: false })) : others;
        return [...list, next];
      });
      setProfileId(next.id);
    }
    setEditing(null);
    void queryClient.invalidateQueries({ queryKey: ['export-profiles'] });
  };
  const fail = (error: unknown) => setNotice({ tone: 'error', text: errorMessage(error) });

  const runPreview = useMutation({
    mutationFn: () =>
      api.post<ExportPreview>(`/api/school-years/${yearId}/export/preview`, {
        profile_id: profileId,
        profile: form as unknown as Record<string, unknown>,
        level,
        week_start: week,
      }),
    onSuccess: (data) => {
      setPreview(data);
      setNotice(null);
    },
    onError: fail,
  });
  const save = useMutation({
    mutationFn: ({ asNew, body }: { asNew: boolean; body: Form }) =>
      asNew
        ? api.post<ExportProfile>(
            '/api/export-profiles',
            body as unknown as Record<string, unknown>,
          )
        : api.put<ExportProfile>(
            `/api/export-profiles/${profileId}`,
            body as unknown as Record<string, unknown>,
          ),
    onSuccess: (p, { asNew }) => {
      refreshProfiles(p);
      setNotice({ tone: 'success', text: asNew ? 'Đã tạo cấu hình mới.' : 'Đã lưu cấu hình.' });
    },
    onError: fail,
  });
  const makeDefault = useMutation({
    mutationFn: () => api.post<ExportProfile>(`/api/export-profiles/${profileId}/default`),
    onSuccess: (p) => {
      refreshProfiles(p);
      setNotice({ tone: 'success', text: `«${p.name}» là cấu hình mặc định.` });
    },
    onError: fail,
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`/api/export-profiles/${profileId}`),
    onSuccess: () => {
      setProfileId(null);
      refreshProfiles();
      setNotice({ tone: 'success', text: 'Đã xóa cấu hình.' });
    },
    onError: fail,
  });
  const upload = useMutation({
    mutationFn: (file: File) => {
      const data = new FormData();
      data.append('file', file);
      return api.post<ExportProfile>(`/api/export-profiles/${profileId}/config`, data);
    },
    onSuccess: (p) => {
      refreshProfiles(p);
      setNotice({ tone: 'success', text: `Đã nạp cấu hình «${p.name}» từ file.` });
    },
    onError: fail,
  });
  const download = useMutation({
    mutationFn: (kind: 'config' | 'export') =>
      kind === 'config'
        ? api.downloadGet(
            `/api/school-years/${yearId}/export-profiles/${profileId}/config.xlsx`,
            undefined,
            'cau-hinh-xuat-vnedu.xlsx',
          )
        : api.downloadGet(
            `/api/school-years/${yearId}/export/vnedu.xlsx`,
            { profile_id: profileId, level, week },
            'tkb-tuan-vnedu.xlsx',
          ),
    onError: fail,
  });

  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;
  if (profiles.isPending || meta.isPending || !form) return <Spinner />;
  if (profiles.isError) return <Alert tone="error">{errorMessage(profiles.error)}</Alert>;
  if (meta.isError) return <Alert tone="error">{errorMessage(meta.error)}</Alert>;

  const m = meta.data;
  const problem = formProblem(form);
  const dirty = JSON.stringify(saved) !== JSON.stringify(form);
  const update = (patch: Partial<Form>) => setForm({ ...form, ...patch });
  const setColumn = (index: number, patch: Partial<ExportColumn>) =>
    update({ columns: form.columns.map((c, i) => (i === index ? { ...c, ...patch } : c)) });
  const moveColumn = (index: number, delta: number) => {
    const columns = [...form.columns];
    const [item] = columns.splice(index, 1);
    columns.splice(index + delta, 0, item);
    update({ columns });
  };
  const fieldLabel = (field: string) => m.fields.find((f) => f.value === field)?.label ?? field;
  const codeCount = (codes: Record<string, string>) => Object.keys(codes).length;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Xuất TKB cho vnEdu"
        subtitle="Xuất TKB tuần ra Excel theo cấu hình ánh xạ cột; có mẫu vnEdu thật thì chỉ cần sửa cấu hình."
      />
      {notice && <Alert tone={notice.tone === 'error' ? 'error' : 'success'}>{notice.text}</Alert>}

      <Card>
        <h2 className="text-lg font-semibold">1. Chọn tuần và thử xuất</h2>
        <div className="mt-3 grid gap-3 md:grid-cols-[1fr_auto_auto] md:items-end">
          <WeekNav
            label={weekText(week)}
            prev={addDays(week, -7)}
            next={addDays(week, 7)}
            isCurrent={week === weekStartOf(today)}
            onChange={(w) => {
              setWeek(w);
              setPreview(null);
            }}
          />
          <Field label="Cấp">
            <select
              className={inputClass}
              value={level}
              onChange={(e) => {
                setLevel(e.target.value);
                setPreview(null);
              }}
            >
              <option value="all">Cả trường</option>
              <option value="primary">Tiểu học</option>
              <option value="secondary">THCS</option>
            </select>
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              disabled={runPreview.isPending || Boolean(problem)}
              onClick={() => runPreview.mutate()}
            >
              {runPreview.isPending ? 'Đang thử…' : 'Thử xuất'}
            </Button>
            <Button
              disabled={download.isPending || dirty}
              title={dirty ? 'Lưu cấu hình trước khi tải file' : undefined}
              onClick={() => download.mutate('export')}
            >
              Tải file Excel
            </Button>
          </div>
        </div>
        {dirty && (
          <p className="mt-2 text-xs text-amber-800">
            Cấu hình đang sửa chưa lưu: «Thử xuất» dùng bản đang sửa; «Tải file Excel» cần lưu
            trước.
          </p>
        )}
        {preview && (
          <div className="mt-4">
            {preview.warnings.map((w) => (
              <Alert key={w} tone="warning" className="mb-2">
                {w}
              </Alert>
            ))}
            <p className="mb-2 text-sm text-slate-700">
              Tuần {preview.week_label}: <strong>{preview.total_rows}</strong> dòng · file{' '}
              <code>{preview.file_name}</code>
              {preview.total_rows > preview.rows.length &&
                ` · xem trước ${preview.rows.length} dòng đầu`}
            </p>
            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    {preview.headers.map((h, i) => (
                      <th
                        key={i}
                        className="border-b border-slate-200 px-2 py-1.5 whitespace-nowrap"
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {preview.rows.map((row, i) => (
                    <tr key={i}>
                      {row.map((v, j) => (
                        <td key={j} className="px-2 py-1 whitespace-nowrap">
                          {v ?? ''}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      <Card>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="text-lg font-semibold">2. Cấu hình ánh xạ cột</h2>
          <label className="flex items-center gap-2 text-sm">
            <span>Cấu hình:</span>
            <select
              className={cx(inputClass, 'w-auto py-1.5')}
              value={profileId ?? ''}
              onChange={(e) => {
                const next = profiles.data.find((p) => p.id === Number(e.target.value));
                if (next && (!dirty || window.confirm('Bỏ các thay đổi chưa lưu?'))) {
                  setProfileId(next.id);
                  setEditing(null);
                  setPreview(null);
                }
              }}
            >
              {profiles.data.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                  {p.is_default ? ' (mặc định)' : ''}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <Field label="Tên cấu hình">
            <input
              className={inputClass}
              value={form.name}
              maxLength={100}
              onChange={(e) => update({ name: e.target.value })}
            />
          </Field>
          <Field label="Tên sheet trong file xuất">
            <input
              className={inputClass}
              value={form.sheet_name}
              maxLength={31}
              onChange={(e) => update({ sheet_name: e.target.value })}
            />
          </Field>
          <div className="flex flex-col justify-end gap-2 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.include_header}
                onChange={(e) => update({ include_header: e.target.checked })}
              />
              Có dòng tiêu đề cột
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.include_cancelled}
                onChange={(e) => update({ include_cancelled: e.target.checked })}
              />
              Xuất cả tiết nghỉ
            </label>
          </div>
          <Field label="Định dạng thứ">
            <select
              className={inputClass}
              value={form.day_format}
              onChange={(e) => update({ day_format: e.target.value })}
            >
              {m.day_formats.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Định dạng tiết">
            <select
              className={inputClass}
              value={form.period_format}
              onChange={(e) => update({ period_format: e.target.value })}
            >
              {m.period_formats.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Định dạng ngày">
            <select
              className={inputClass}
              value={form.date_format}
              onChange={(e) => update({ date_format: e.target.value })}
            >
              {m.date_formats.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <h3 className="mt-5 font-semibold">Cột trong file xuất (theo thứ tự)</h3>
        <ol className="mt-2 space-y-2">
          {form.columns.map((c, i) => (
            <li
              key={i}
              className="grid grid-cols-[2rem_1fr] items-center gap-2 sm:grid-cols-[2rem_1fr_1fr_auto]"
            >
              <span className="text-center text-sm font-semibold text-slate-500">{i + 1}</span>
              <select
                aria-label={`Dữ liệu cột ${i + 1}`}
                className={cx(inputClass, 'py-1.5')}
                value={c.field}
                onChange={(e) => {
                  const old = fieldLabel(c.field);
                  setColumn(i, {
                    field: e.target.value,
                    header: c.header === old ? fieldLabel(e.target.value) : c.header,
                  });
                }}
              >
                {m.fields.map((f) => (
                  <option key={f.value} value={f.value} title={f.hint ?? undefined}>
                    {f.label} – {f.hint}
                  </option>
                ))}
              </select>
              <input
                aria-label={`Tên cột ${i + 1}`}
                className={cx(inputClass, 'col-start-2 py-1.5 sm:col-start-auto')}
                value={c.header}
                maxLength={100}
                placeholder="Tên cột trong file"
                onChange={(e) => setColumn(i, { header: e.target.value })}
              />
              <span className="col-start-2 flex gap-1 sm:col-start-auto">
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={i === 0}
                  onClick={() => moveColumn(i, -1)}
                  aria-label="Lên"
                >
                  ↑
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={i === form.columns.length - 1}
                  onClick={() => moveColumn(i, 1)}
                  aria-label="Xuống"
                >
                  ↓
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => update({ columns: form.columns.filter((_, j) => j !== i) })}
                  aria-label="Bỏ cột"
                >
                  ✕
                </Button>
              </span>
            </li>
          ))}
        </ol>
        <Button
          size="sm"
          variant="secondary"
          className="mt-2"
          onClick={() =>
            update({ columns: [...form.columns, { field: 'class_code', header: 'Mã lớp' }] })
          }
        >
          + Thêm cột
        </Button>

        <div className="mt-5 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
          <p className="font-medium">Bảng đổi mã sang mã vnEdu</p>
          <p className="mt-1 flex flex-wrap gap-2">
            <Badge tone="blue">{codeCount(form.class_codes)} mã lớp</Badge>
            <Badge tone="blue">{codeCount(form.teacher_codes)} mã GV</Badge>
            <Badge tone="blue">{codeCount(form.subject_codes)} mã môn</Badge>
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Mã nào chưa khai thì xuất mã trong hệ thống. Khai mã: bấm «Tải mẫu cấu hình», điền cột
            «Mã … vnEdu» trong các sheet Mã lớp / Mã GV / Mã môn, rồi «Tải cấu hình lên».
          </p>
        </div>

        {problem && (
          <Alert tone="warning" className="mt-3">
            {problem}
          </Alert>
        )}
        <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
          <Button
            disabled={!dirty || Boolean(problem) || save.isPending}
            onClick={() => save.mutate({ asNew: false, body: form })}
          >
            Lưu cấu hình
          </Button>
          <Button
            variant="secondary"
            disabled={Boolean(problem) || save.isPending}
            onClick={() => {
              const name = window.prompt('Tên cấu hình mới', `${form.name} (bản sao)`);
              if (name?.trim()) save.mutate({ asNew: true, body: { ...form, name: name.trim() } });
            }}
          >
            Lưu thành cấu hình mới
          </Button>
          {selected && !selected.is_default && (
            <Button
              variant="secondary"
              disabled={makeDefault.isPending}
              onClick={() => makeDefault.mutate()}
            >
              Đặt làm mặc định
            </Button>
          )}
          <Button
            variant="secondary"
            disabled={download.isPending || dirty}
            title={dirty ? 'Lưu cấu hình trước' : undefined}
            onClick={() => download.mutate('config')}
          >
            Tải mẫu cấu hình
          </Button>
          <Button
            variant="secondary"
            disabled={upload.isPending}
            onClick={() => fileInput.current?.click()}
          >
            {upload.isPending ? 'Đang tải lên…' : 'Tải cấu hình lên'}
          </Button>
          <input
            ref={fileInput}
            type="file"
            accept=".xlsx"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = '';
              if (file) upload.mutate(file);
            }}
          />
          {profiles.data.length > 1 && (
            <Button
              variant="ghost"
              disabled={remove.isPending}
              onClick={() => window.confirm(`Xóa cấu hình «${form.name}»?`) && remove.mutate()}
            >
              Xóa cấu hình
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}

/** Xếp TKB tự động: chọn bộ điều kiện, cấp, ngày áp dụng; kiểm tra trước; chạy bộ xếp nền.
 * Cũng là nơi bắt đầu "xếp lại phần chưa khóa" của một bản nháp (?ban-nhap=…). */
import { useMutation, useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';

import { useMe, useSchoolYears } from '../../api/auth.ts';
import { ApiError, api, errorMessage } from '../../api/client.ts';
import type {
  ConstraintSetSummary,
  DraftGroupBrief,
  PrecheckResult,
  SchoolLevel,
  SolverDefaults,
  SolverIssue,
  SolverRun,
  SolverRunInput,
} from '../../api/types.ts';
import { Chips } from '../../components/pickers.tsx';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { formatDate, formatDateTimeShort, parseDateInput, todayText } from '../../lib/datetime.ts';
import { LEVEL_LABELS, LEVEL_SHORT, RUN_STATUS_TONE, levelLabel } from '../../lib/labels.ts';
import { IssueList } from './SolverParts.tsx';

function levelsText(levels: SchoolLevel[]): string {
  return levels.map((l) => LEVEL_SHORT[l]).join(' + ');
}

export default function SolverPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const years = useSchoolYears();
  const year = years.data?.find((y) => y.id === yearId);
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const sourceGroup = params.get('ban-nhap') ? Number(params.get('ban-nhap')) : null;

  const defaults = useQuery({
    queryKey: ['solver-defaults'],
    queryFn: () => api.get<SolverDefaults>('/api/solver/defaults'),
  });
  const sets = useQuery({
    queryKey: ['constraint-sets', yearId],
    queryFn: () => api.get<ConstraintSetSummary[]>(`/api/school-years/${yearId}/constraint-sets`),
    enabled: Boolean(yearId),
  });
  const runs = useQuery({
    queryKey: ['solver-runs', yearId],
    queryFn: () => api.get<SolverRun[]>(`/api/school-years/${yearId}/solver-runs`),
    enabled: Boolean(yearId),
    refetchInterval: (query) => (query.state.data?.some((r) => !r.finished) ? 3000 : false),
  });
  const drafts = useQuery({
    queryKey: ['timetable-groups', yearId],
    queryFn: () => api.get<DraftGroupBrief[]>(`/api/school-years/${yearId}/timetable-groups`),
    enabled: Boolean(yearId),
  });

  const [setId, setSetId] = useState<number | null>(
    params.get('bo') ? Number(params.get('bo')) : null,
  );
  const [levels, setLevels] = useState<SchoolLevel[] | null>(
    params.get('cap') ? (params.get('cap')!.split(',') as SchoolLevel[]) : null,
  );
  const [applyText, setApplyText] = useState(
    params.get('ngay') ? formatDate(params.get('ngay')) : todayText(),
  );
  const [timeLimit, setTimeLimit] = useState<number | null>(null);
  const [variants, setVariants] = useState(3);
  const [checked, setChecked] = useState<PrecheckResult | null>(null);
  const [blocked, setBlocked] = useState<SolverIssue[] | null>(null);

  const allowed = defaults.data?.levels ?? [];
  const chosenLevels = levels ?? allowed;
  const usableSets = useMemo(
    () =>
      (sets.data ?? []).filter(
        (s) =>
          s.school_level === null ||
          (chosenLevels.length === 1 && chosenLevels[0] === s.school_level),
      ),
    [sets.data, chosenLevels],
  );
  const chosenSet = setId ?? usableSets[0]?.id ?? null;
  const applyDate = parseDateInput(applyText);
  const limit = timeLimit ?? defaults.data?.time_limit ?? 180;

  const body = (): SolverRunInput | null => {
    if (!chosenSet || !applyDate || chosenLevels.length === 0) return null;
    return {
      set_id: chosenSet,
      levels: chosenLevels,
      apply_date: applyDate,
      source_group_id: sourceGroup,
      time_limit: limit,
      variants,
    };
  };

  const precheck = useMutation({
    mutationFn: (input: SolverRunInput) =>
      api.post<PrecheckResult>(`/api/school-years/${yearId}/solver/precheck`, { ...input }),
    onSuccess: (result) => {
      setChecked(result);
      setBlocked(null);
    },
  });
  const start = useMutation({
    mutationFn: (input: SolverRunInput) =>
      api.post<SolverRun>(`/api/school-years/${yearId}/solver-runs`, { ...input }),
    onSuccess: (run) => navigate(`/xep-tkb/${run.id}`),
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'precheck_failed') {
        setBlocked((error.data.issues as SolverIssue[]) ?? []);
      }
    },
  });

  // Mở từ nút "Kiểm tra trước" của trang bộ điều kiện: tự kiểm tra một lần khi đủ dữ liệu
  const autoCheck = useRef(params.get('kiem-tra') === '1');
  const ready = body();
  useEffect(() => {
    if (autoCheck.current && ready && yearId) {
      autoCheck.current = false;
      precheck.mutate(ready);
    }
  }, [ready, yearId, precheck]);

  if (!me) return null;
  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;
  if (defaults.isPending || sets.isPending) return <Spinner />;
  if (defaults.isError) return <Alert tone="error">{errorMessage(defaults.error)}</Alert>;

  const input = body();
  const reset = () => {
    setChecked(null);
    setBlocked(null);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (input) precheck.mutate(input);
  };
  const tooLong = limit < 10 || limit > defaults.data.max_time_limit;
  const issues = blocked ?? checked?.issues ?? [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Xếp TKB tự động"
        subtitle="Bộ xếp chỉ dùng các điều kiện trong bộ bạn chọn. Chạy nền: có thể rời trang, quay lại xem sau."
      />
      {sourceGroup && (
        <Alert tone="info" title={`Xếp lại một phần bản nháp #${sourceGroup}`}>
          Các ô đã khóa trong bản nháp được giữ nguyên; bộ xếp chỉ sắp lại các ô chưa khóa.{' '}
          <Link to="/xep-tkb" className="underline">
            Bỏ, xếp mới toàn bộ
          </Link>
        </Alert>
      )}

      <Card>
        <form onSubmit={submit} className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <span className="mb-1 block text-sm font-medium text-slate-700">Cấp cần xếp</span>
              <Chips
                options={allowed.map((l) => ({ value: l, label: LEVEL_LABELS[l] }))}
                value={chosenLevels}
                onChange={(value) => {
                  setLevels(value as SchoolLevel[]);
                  setSetId(null);
                  reset();
                }}
              />
              <span className="mt-1 block text-xs text-slate-500">
                Chọn cả hai cấp để xếp chung khi có GV, phòng, sân dùng chung.
              </span>
            </div>
            <Field label="Bộ điều kiện">
              <select
                className={inputClass}
                value={chosenSet ?? ''}
                onChange={(e) => {
                  setSetId(Number(e.target.value));
                  reset();
                }}
              >
                {usableSets.length === 0 && <option value="">(Chưa có bộ phù hợp)</option>}
                {usableSets.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} – {levelLabel(s.school_level)} ({s.enabled_count} điều kiện bật)
                  </option>
                ))}
              </select>
            </Field>
            <Field
              label="Ngày bắt đầu áp dụng TKB"
              hint={
                year
                  ? `Dùng các điều kiện còn hiệu lực vào ngày này (năm học ${formatDate(year.start_date)} – ${formatDate(year.end_date)}).`
                  : 'dd/mm/yyyy'
              }
              error={applyText && !applyDate ? 'Nhập ngày dạng dd/mm/yyyy' : null}
            >
              <input
                className={inputClass}
                inputMode="numeric"
                placeholder="dd/mm/yyyy"
                value={applyText}
                onChange={(e) => {
                  setApplyText(e.target.value);
                  reset();
                }}
              />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field
                label="Thời gian tối đa (giây)"
                hint={`Mặc định ${defaults.data.time_limit}, tối đa ${defaults.data.max_time_limit}`}
                error={tooLong ? `Từ 10 đến ${defaults.data.max_time_limit} giây` : null}
              >
                <input
                  className={inputClass}
                  type="number"
                  min={10}
                  max={defaults.data.max_time_limit}
                  value={limit}
                  onChange={(e) => setTimeLimit(Number(e.target.value))}
                />
              </Field>
              <Field label="Số phương án">
                <select
                  className={inputClass}
                  value={variants}
                  onChange={(e) => setVariants(Number(e.target.value))}
                >
                  {[1, 2, 3].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="secondary" disabled={!input || precheck.isPending}>
              {precheck.isPending ? 'Đang kiểm tra…' : 'Kiểm tra trước'}
            </Button>
            <Button
              disabled={!input || tooLong || start.isPending || checked?.can_run === false}
              onClick={() => input && start.mutate(input)}
            >
              {start.isPending ? 'Đang gửi…' : 'Bắt đầu xếp'}
            </Button>
          </div>
          {(precheck.isError || (start.isError && !blocked)) && (
            <Alert tone="error">{errorMessage(precheck.error ?? start.error)}</Alert>
          )}
        </form>
      </Card>

      {(checked || blocked) && (
        <Card>
          <h2 className="mb-2 text-lg font-semibold">Kết quả kiểm tra trước</h2>
          {checked && (
            <p className="mb-3 text-sm text-slate-700">
              {checked.summary.lessons} tiết/tuần của {checked.summary.classes} lớp,{' '}
              {checked.summary.teachers} GV; {checked.summary.constraints} điều kiện (
              {checked.summary.required} bắt buộc)
              {checked.summary.locked_cells > 0 &&
                `; giữ nguyên ${checked.summary.locked_cells} ô đã khóa`}
              {checked.summary.background > 0 &&
                `; ${checked.summary.background} tiết của cấp khác giữ nguyên làm nền`}
              .
            </p>
          )}
          {issues.length === 0 ? (
            <Alert tone="success">Không phát hiện mâu thuẫn. Có thể bắt đầu xếp.</Alert>
          ) : (
            <IssueList issues={issues} />
          )}
        </Card>
      )}

      <Card>
        <h2 className="mb-2 text-lg font-semibold">Các lượt xếp gần đây</h2>
        {runs.isPending ? (
          <Spinner />
        ) : runs.isError ? (
          <Alert tone="error">{errorMessage(runs.error)}</Alert>
        ) : runs.data.length === 0 ? (
          <EmptyState>Chưa có lượt xếp nào.</EmptyState>
        ) : (
          <ul className="divide-y divide-slate-100">
            {runs.data.map((run) => (
              <li key={run.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div className="min-w-0">
                  <Link
                    to={`/xep-tkb/${run.id}`}
                    className="font-medium text-blue-800 hover:underline"
                  >
                    Lượt #{run.id} – {run.constraint_set_name}
                  </Link>
                  <p className="text-xs text-slate-500">
                    {levelsText(run.levels)} · áp dụng {formatDate(run.apply_date)}
                    {run.mode === 'partial' && ' · xếp lại một phần'} ·{' '}
                    {formatDateTimeShort(run.created_at)}
                    {run.created_by_name && ` · ${run.created_by_name}`}
                  </p>
                </div>
                <Badge tone={RUN_STATUS_TONE[run.status]}>{run.status_label}</Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <h2 className="mb-2 text-lg font-semibold">Bản nháp</h2>
        {drafts.isPending ? (
          <Spinner />
        ) : drafts.isError ? (
          <Alert tone="error">{errorMessage(drafts.error)}</Alert>
        ) : drafts.data.length === 0 ? (
          <EmptyState>
            Chưa có bản nháp. Mở một lượt xếp xong và bấm “Tạo bản nháp” ở phương án muốn dùng.
          </EmptyState>
        ) : (
          <ul className="divide-y divide-slate-100">
            {drafts.data.map((g) => (
              <li
                key={g.group_id}
                className="flex flex-wrap items-center justify-between gap-2 py-2"
              >
                <div>
                  <Link
                    to={`/ban-nhap/${g.group_id}`}
                    className="font-medium text-blue-800 hover:underline"
                  >
                    {g.timetables.map((t) => t.code).join(' + ')}
                  </Link>
                  <p className="text-xs text-slate-500">
                    {g.entries} tiết · {g.locked} ô đã khóa · tạo{' '}
                    {formatDateTimeShort(g.created_at)}
                  </p>
                </div>
                {g.locked > 0 && <Badge tone="amber">{g.locked} ô khóa</Badge>}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

/** Một lượt xếp: tiến độ (cập nhật mỗi giây), nút Dừng, các phương án với điểm và báo cáo từng
 * điều kiện, lưới TKB xem theo lớp/GV/phòng, tạo bản nháp; khi không xếp được thì giải thích. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { api, errorMessage } from '../../api/client.ts';
import type { ReportItem, SolverRun, VariantDetail, Violation } from '../../api/types.ts';
import { GridPicker, SolverGrid, type GridTarget } from '../../components/SolverGrid.tsx';
import { Alert, Badge, Button, Card, PageHeader, Spinner } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDate, formatDateTimeShort } from '../../lib/datetime.ts';
import { LEVEL_SHORT, RUN_STATUS_TONE } from '../../lib/labels.ts';
import { IssueList, PercentBar, ViolationList } from './SolverParts.tsx';

function seconds(value: number | undefined): string {
  if (value === undefined) return '';
  const s = Math.round(value);
  return s >= 60 ? `${Math.floor(s / 60)} phút ${s % 60} giây` : `${s} giây`;
}

function Progress({ run }: { run: SolverRun }) {
  const p = run.progress;
  const percent = Math.round((p.fraction ?? 0) * 100);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{p.message || run.status_label}</span>
        <span className="text-slate-600">
          {p.elapsed !== undefined && `${seconds(p.elapsed)} / ${seconds(p.time_limit)}`}
        </span>
      </div>
      <div
        className="h-3 w-full overflow-hidden rounded-full bg-slate-200"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Tiến độ xếp"
      >
        <div
          className="h-full rounded-full bg-blue-600 transition-[width] duration-700"
          style={{ width: `${Math.max(percent, run.status === 'running' ? 3 : 0)}%` }}
        />
      </div>
      <p className="text-xs text-slate-500">
        {run.status === 'queued'
          ? 'Đang chờ bộ xếp nhận việc. Nếu chờ lâu, kiểm tra cửa sổ worker bộ xếp đã mở chưa.'
          : `Đã tìm ${p.variants_done ?? 0}/${p.variants ?? run.options.variants ?? 3} phương án` +
            (p.solutions ? ` · ${p.solutions} lời giải đang xét` : '')}
      </p>
    </div>
  );
}

function ReportRow({ item, onPick }: { item: ReportItem; onPick: (violation: Violation) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="py-2">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-sm">{item.text}</p>
          <div className="mt-1 flex items-center gap-2">
            <div className="w-32 shrink-0">
              <PercentBar value={item.percent} label={item.text} />
            </div>
            <span className="text-xs text-slate-600">
              {item.percent}% ({item.total - item.violated}/{item.total})
            </span>
          </div>
        </div>
        {item.violated > 0 && (
          <Button variant="ghost" size="sm" onClick={() => setOpen(!open)}>
            {open ? 'Ẩn' : `Xem ${item.violated} vi phạm`}
          </Button>
        )}
      </div>
      {open && <ViolationList violations={item.violations} total={item.violated} onPick={onPick} />}
    </li>
  );
}

function VariantView({ run, number }: { run: SolverRun; number: number }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const detail = useQuery({
    queryKey: ['solver-variant', run.id, number],
    queryFn: () => api.get<VariantDetail>(`/api/solver-runs/${run.id}/variants/${number}`),
  });
  const [target, setTarget] = useState<GridTarget | null>(null);
  const [focus, setFocus] = useState<Violation | null>(null);
  const [compareWith, setCompareWith] = useState<number | null>(null);
  const other = useQuery({
    queryKey: ['solver-variant', run.id, compareWith],
    queryFn: () => api.get<VariantDetail>(`/api/solver-runs/${run.id}/variants/${compareWith}`),
    enabled: compareWith !== null,
  });
  const draft = useMutation({
    mutationFn: () =>
      api.post<{ group_id: number }>(`/api/solver-runs/${run.id}/variants/${number}/draft`),
    onSuccess: ({ group_id }) => {
      void queryClient.invalidateQueries({ queryKey: ['solver-run', run.id] });
      void queryClient.invalidateQueries({ queryKey: ['timetable-groups'] });
      navigate(`/ban-nhap/${group_id}`);
    },
  });

  const entries = useMemo(
    () => (detail.data?.entries ?? []).map((e) => ({ ...e, locked: e.locked ?? false })),
    [detail.data],
  );
  const highlight = useMemo(
    () => new Set((focus?.cells ?? []).map((c) => `${c.class_id}|${c.day}|${c.period_id}`)),
    [focus],
  );
  const otherEntries = useMemo(
    () => (other.data?.entries ?? []).map((e) => ({ ...e, locked: e.locked ?? false })),
    [other.data],
  );
  const diff = useMemo(() => {
    if (compareWith === null || !other.data) return null;
    const key = (e: {
      class_id: number;
      subject_id: number;
      teacher_id: number | null;
      day: number;
      period_id: number;
    }) => `${e.class_id}|${e.subject_id}|${e.teacher_id}|${e.day}|${e.period_id}`;
    const mine = new Set(entries.map(key));
    const theirs = new Set(otherEntries.map(key));
    return {
      mine: new Set([...mine].filter((k) => !theirs.has(k))),
      theirs: new Set([...theirs].filter((k) => !mine.has(k))),
    };
  }, [compareWith, other.data, entries, otherEntries]);

  if (detail.isPending) return <Spinner />;
  if (detail.isError) return <Alert tone="error">{errorMessage(detail.error)}</Alert>;
  const v = detail.data;
  const brief = run.variants.find((x) => x.number === number);
  const required = v.report.filter((r) => r.strength === 'required');
  const requiredBad = required.filter((r) => r.violated > 0);
  const soft = v.report.filter((r) => r.strength !== 'required' && r.total > 0);
  const current: GridTarget = target ?? {
    kind: 'class',
    id: v.lookup.classes.find((c) => entries.some((e) => e.class_id === c.id))?.id ?? 0,
  };

  const pick = (violation: Violation) => {
    setFocus(violation);
    if (violation.class_id) setTarget({ kind: 'class', id: violation.class_id });
    else if (violation.teacher_id) setTarget({ kind: 'teacher', id: violation.teacher_id });
    else if (violation.room_id) setTarget({ kind: 'room', id: violation.room_id });
    else if (violation.cells[0]) setTarget({ kind: 'class', id: violation.cells[0].class_id });
    document.getElementById('luoi-tkb')?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">
              Phương án {number}: {v.score} điểm
            </h2>
            <p className="text-sm text-slate-600">
              {requiredBad.length === 0
                ? `Đạt 100% ${required.length} điều kiện bắt buộc.`
                : `Còn ${requiredBad.length} điều kiện bắt buộc bị vi phạm.`}{' '}
              Điểm = trung bình có trọng số % đạt của {soft.length} điều kiện ưu tiên.
              {v.optimal && ' Bộ xếp đã chứng minh đây là phương án tốt nhất.'}
            </p>
          </div>
          {run.can_manage &&
            (brief?.draft_group_id ? (
              <Link
                to={`/ban-nhap/${brief.draft_group_id}`}
                className="rounded-xl border border-slate-300 px-4 py-2 font-medium text-blue-800 hover:bg-slate-50"
              >
                Mở bản nháp
              </Link>
            ) : (
              <Button
                disabled={requiredBad.length > 0 || draft.isPending}
                onClick={() => draft.mutate()}
              >
                {draft.isPending ? 'Đang tạo…' : 'Tạo bản nháp từ phương án này'}
              </Button>
            ))}
        </div>
        {draft.isError && (
          <Alert tone="error" className="mt-3">
            {errorMessage(draft.error)}
          </Alert>
        )}
      </Card>

      {requiredBad.length > 0 && (
        <Card>
          <h3 className="mb-1 font-semibold text-red-800">Điều kiện bắt buộc bị vi phạm</h3>
          <ul className="divide-y divide-slate-100">
            {requiredBad.map((item, i) => (
              <ReportRow key={i} item={item} onPick={pick} />
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <h3 className="font-semibold">Điều kiện ưu tiên</h3>
        {soft.length === 0 ? (
          <p className="mt-1 text-sm text-slate-600">
            Bộ điều kiện không có điều kiện ưu tiên nào.
          </p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {soft.map((item, i) => (
              <ReportRow key={i} item={item} onPick={pick} />
            ))}
          </ul>
        )}
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-slate-600">
            {required.length} điều kiện bắt buộc
          </summary>
          <ul className="mt-2 space-y-1">
            {required.map((r, i) => (
              <li key={i} className={cx(r.violated ? 'text-red-700' : 'text-slate-700')}>
                {r.violated ? '✗' : '✓'} {r.text}
              </li>
            ))}
          </ul>
        </details>
      </Card>

      <Card>
        <div id="luoi-tkb" className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold">TKB phương án {number}</h3>
            {run.variants.length > 1 && (
              <select
                aria-label="So sánh với phương án"
                className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm"
                value={compareWith ?? ''}
                onChange={(e) => setCompareWith(e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">Không so sánh</option>
                {run.variants
                  .filter((x) => x.number !== number)
                  .map((x) => (
                    <option key={x.number} value={x.number}>
                      So sánh với phương án {x.number}
                    </option>
                  ))}
              </select>
            )}
          </div>
          <GridPicker
            lookup={v.lookup}
            entries={entries}
            target={current}
            onChange={(t) => {
              setTarget(t);
              setFocus(null);
            }}
          />
        </div>
        {focus && (
          <Alert tone="error" className="mb-3">
            Ô viền đỏ: {focus.message}{' '}
            <button type="button" className="underline" onClick={() => setFocus(null)}>
              Bỏ tô
            </button>
          </Alert>
        )}
        {compareWith !== null && other.isPending && <Spinner label="Đang tải phương án so sánh…" />}
        {compareWith !== null && other.isError && (
          <Alert tone="error">{errorMessage(other.error)}</Alert>
        )}
        {diff && other.data ? (
          <>
            <p className="mb-2 text-sm text-slate-700">
              Ô nền xanh: tiết đặt khác nhau giữa hai phương án. Cả trường khác{' '}
              <strong>{diff.mine.size}</strong>/{entries.length} tiết.
            </p>
            <div className="grid gap-3 lg:grid-cols-2">
              <div className="min-w-0">
                <p className="mb-1 text-sm font-semibold">Phương án {number}</p>
                <SolverGrid
                  lookup={v.lookup}
                  entries={entries}
                  target={current}
                  highlight={highlight}
                  changed={diff.mine}
                  compact
                />
              </div>
              <div className="min-w-0">
                <p className="mb-1 text-sm font-semibold">Phương án {compareWith}</p>
                <SolverGrid
                  lookup={other.data.lookup}
                  entries={otherEntries}
                  target={current}
                  changed={diff.theirs}
                  compact
                />
              </div>
            </div>
          </>
        ) : (
          <SolverGrid lookup={v.lookup} entries={entries} target={current} highlight={highlight} />
        )}
      </Card>
    </div>
  );
}

export default function SolverRunPage() {
  const runId = Number(useParams().runId);
  const queryClient = useQueryClient();
  const run = useQuery({
    queryKey: ['solver-run', runId],
    queryFn: () => api.get<SolverRun>(`/api/solver-runs/${runId}`),
    refetchInterval: (query) => (query.state.data && !query.state.data.finished ? 1000 : false),
  });
  const [chosen, setChosen] = useState<number | null>(null);
  const cancel = useMutation({
    mutationFn: () => api.post<SolverRun>(`/api/solver-runs/${runId}/cancel`),
    onSuccess: (data) => queryClient.setQueryData(['solver-run', runId], data),
  });

  if (run.isPending) return <Spinner />;
  if (run.isError) return <Alert tone="error">{errorMessage(run.error)}</Alert>;
  const r = run.data;
  const diagnosis = r.result.diagnosis;
  const number = chosen ?? r.variants[0]?.number ?? null;
  const warnings = r.precheck.filter((i) => i.severity === 'warning');

  return (
    <div className="space-y-4">
      <PageHeader
        title={`Lượt xếp #${r.id}`}
        subtitle={
          <>
            {r.constraint_set_name} · {r.levels.map((l) => LEVEL_SHORT[l]).join(' + ')} · áp dụng từ{' '}
            {formatDate(r.apply_date)}
            {r.mode === 'partial' && ` · xếp lại phần chưa khóa của bản nháp #${r.source_group_id}`}
            <br />
            Tạo {formatDateTimeShort(r.created_at)}
            {r.created_by_name && ` bởi ${r.created_by_name}`}
          </>
        }
        actions={
          <Link
            to="/xep-tkb"
            className="rounded-xl border border-slate-300 px-4 py-2 font-medium text-slate-700 hover:bg-slate-50"
          >
            ← Xếp TKB
          </Link>
        }
      />

      <Card>
        <div className="mb-3 flex items-center justify-between gap-2">
          <Badge tone={RUN_STATUS_TONE[r.status]}>{r.status_label}</Badge>
          {!r.finished && r.can_manage && (
            <Button
              variant="danger"
              size="sm"
              disabled={r.cancel_requested || cancel.isPending}
              onClick={() => cancel.mutate()}
            >
              {r.cancel_requested ? 'Đang dừng…' : 'Dừng'}
            </Button>
          )}
        </div>
        {!r.finished ? (
          <Progress run={r} />
        ) : (
          <>
            {r.result.message && <p className="text-sm">{r.result.message}</p>}
            {r.status === 'succeeded' && !r.result.message && (
              <p className="text-sm">
                Đã xong sau {seconds(r.progress.elapsed)}: {r.variants.length} phương án.
              </p>
            )}
            {r.error && (
              <Alert tone="error" className="mt-2" title="Lỗi hệ thống">
                {r.error}
              </Alert>
            )}
          </>
        )}
        {cancel.isError && (
          <Alert tone="error" className="mt-2">
            {errorMessage(cancel.error)}
          </Alert>
        )}
      </Card>

      {diagnosis && (
        <Card>
          <h2 className="mb-2 text-lg font-semibold text-red-800">Vì sao không xếp được</h2>
          {diagnosis.items.length === 0 ? (
            <p className="text-sm text-slate-700">
              {diagnosis.found
                ? 'Không tìm thấy điều kiện bắt buộc nào bị vi phạm khi nới lỏng: bài toán có thể xếp được nhưng cần nhiều thời gian hơn. Hãy tăng thời gian tối đa rồi chạy lại.'
                : 'Không tìm được nguyên nhân trong thời gian cho phép. Hãy kiểm tra lại các điều kiện bắt buộc mới thêm.'}
            </p>
          ) : (
            <>
              <p className="mb-2 text-sm text-slate-700">
                Khi thử nới các điều kiện bắt buộc, những điều kiện sau vẫn phải vi phạm. Nên xem
                lại hoặc nới bớt một trong số chúng:
              </p>
              <ul className="space-y-3">
                {diagnosis.items.map((item, i) => (
                  <li key={i} className="rounded-xl border border-red-200 bg-red-50 p-3">
                    <p className="font-medium">
                      {item.text}
                      {item.locked && ' (ô đã khóa)'}
                    </p>
                    <ViolationList violations={item.violations} total={item.violated} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </Card>
      )}

      {warnings.length > 0 && (
        <details className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm">
          <summary className="cursor-pointer font-medium text-amber-900">
            {warnings.length} lưu ý khi kiểm tra trước
          </summary>
          <div className="mt-3">
            <IssueList issues={warnings} />
          </div>
        </details>
      )}

      {r.variants.length > 0 && number !== null && (
        <>
          <div className="grid gap-3 md:grid-cols-3" role="tablist" aria-label="Phương án">
            {r.variants.map((v) => (
              <button
                key={v.number}
                type="button"
                role="tab"
                aria-selected={v.number === number}
                onClick={() => setChosen(v.number)}
                className={cx(
                  'min-w-0 rounded-2xl border bg-white p-4 text-left shadow-sm',
                  v.number === number ? 'border-blue-600 ring-2 ring-blue-200' : 'border-slate-200',
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold">Phương án {v.number}</span>
                  <span className="text-2xl font-bold text-blue-800">{v.score}</span>
                </div>
                <p className="text-xs text-slate-600">
                  {v.hard_ok ? 'Đạt mọi điều kiện bắt buộc' : 'Còn vi phạm điều kiện bắt buộc'}
                  {v.draft_group_id && ' · đã có bản nháp'}
                </p>
                <ul className="mt-2 space-y-1.5">
                  {v.soft.slice(0, 4).map((s, i) => (
                    <li key={i} className="text-xs">
                      <div className="flex justify-between gap-2">
                        <span className="min-w-0 truncate" title={s.text}>
                          {s.text.split(' – ')[0]}
                        </span>
                        <span className="shrink-0 text-slate-500">{s.percent}%</span>
                      </div>
                      <PercentBar value={s.percent} label={s.text} />
                    </li>
                  ))}
                  {v.soft.length > 4 && (
                    <li className="text-xs text-slate-500">
                      + {v.soft.length - 4} điều kiện ưu tiên khác
                    </li>
                  )}
                </ul>
              </button>
            ))}
          </div>
          <VariantView key={number} run={r} number={number} />
        </>
      )}
    </div>
  );
}

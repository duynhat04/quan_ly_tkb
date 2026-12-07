/** TKB tuần: hệ thống tạo từ TKB gốc + lịch bận đã duyệt + sự kiện + đề nghị đổi giờ đã duyệt
 * (tự tạo 8h sáng thứ Sáu, PHT tạo lại được khi còn là bản nháp). PHT xem danh sách thay đổi so với
 * TKB gốc, sửa (kéo-thả đổi tiết, phân công dạy thay, cho nghỉ, thêm tiết dạy bù) rồi bấm «Chốt» để
 * công bố: GV nhận thông báo trong app. HT, PHT cấp khác chỉ xem. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';

import { PERM, can, useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type {
  PlacedEntry,
  SchoolLevel,
  WeeklyData,
  WeeklyEntry,
  WeeklyMoveResult,
} from '../../api/types.ts';
import { EditorGrid } from '../../components/EditorGrid.tsx';
import { GridPicker } from '../../components/SolverGrid.tsx';
import { WeekNav } from '../../components/WeekNav.tsx';
import { Alert, Badge, Button, Card, PageHeader, Spinner } from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDateTimeShort } from '../../lib/datetime.ts';
import { cellKey, cellText, type GridTarget } from '../../lib/gridModel.ts';
import { DAY_LABELS, LEVEL_LABELS, LEVEL_SHORT } from '../../lib/labels.ts';
import { buildMarks } from '../../lib/violations.ts';
import { CHANGE_STYLE, dayDateShort, useWeekParam } from '../../lib/week.ts';
import { CheckPanel } from '../workflow/EditorPanels.tsx';
import { EntryDialog, MakeupDialog, PublishDialog } from './WeeklyDialogs.tsx';

const LEVELS: SchoolLevel[] = ['primary', 'secondary'];
const STATUS_TONE = { none: 'slate', draft: 'amber', published: 'green' } as const;

function toPlaced(entries: WeeklyEntry[]): PlacedEntry[] {
  return entries.map((e) => ({
    id: e.id,
    class_id: e.class_id,
    subject_id: e.subject_id,
    teacher_id: e.teacher_id ?? e.original_teacher_id,
    room_id: e.room_id,
    day: e.day,
    period_id: e.period_id,
    locked: false,
    cancelled: e.cancelled,
    change: e.change === 'none' ? null : e.change,
    changeLabel: e.change === 'none' ? null : e.change_label,
  }));
}

interface Feedback {
  text: string;
  tone: 'success' | 'error';
  undo?: WeeklyMoveResult['undo'];
}

export default function WeeklyPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const [params, setParams] = useSearchParams();
  const [week, setWeek] = useWeekParam();
  const managed = (me?.writable_levels ?? []).filter((l) => LEVELS.includes(l));
  const levelParam = params.get('cap') as SchoolLevel | null;
  const level: SchoolLevel =
    levelParam && LEVELS.includes(levelParam) ? levelParam : (managed[0] ?? 'secondary');
  const queryClient = useQueryClient();
  const key = ['weekly', yearId, level, week];
  const weekly = useQuery({
    queryKey: key,
    queryFn: () =>
      api.get<WeeklyData>(`/api/school-years/${yearId}/weekly`, {
        level,
        ...(week ? { week } : {}),
      }),
    enabled: Boolean(yearId),
    placeholderData: (previous, query) => (query?.queryKey[2] === level ? previous : undefined),
  });

  const [target, setTarget] = useState<GridTarget | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [moveMode, setMoveMode] = useState(false);
  const [focus, setFocus] = useState<Set<string>>(new Set());
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [dialog, setDialog] = useState<'entry' | 'makeup' | 'publish' | null>(null);

  const data = weekly.data;
  const entries = useMemo(() => (data ? toPlaced(data.entries) : []), [data]);
  const marks = useMemo(() => buildMarks(data?.check), [data?.check]);

  const setData = (next: WeeklyData) => queryClient.setQueryData(key, next);
  const afterChange = () => {
    void queryClient.invalidateQueries({ queryKey: ['timetable'] });
    void queryClient.invalidateQueries({ queryKey: ['notifications'] });
  };

  const generate = useMutation({
    mutationFn: () =>
      api.post<WeeklyData>(`/api/school-years/${yearId}/weekly/generate`, {
        school_level: level,
        week_start: data!.week_start,
      }),
    onSuccess: (next) => {
      setData(next);
      const g = next.generation;
      setFeedback({
        tone: 'success',
        text: `Đã tạo bản nháp TKB tuần: ${g.moved ?? 0} tiết tự đổi trong tuần, ${
          g.needs_substitute ?? 0
        } tiết cần dạy thay, ${g.cancelled ?? 0} tiết nghỉ do sự kiện.`,
      });
      setSelectedId(null);
    },
    onError: (error) => setFeedback({ tone: 'error', text: errorMessage(error) }),
  });

  const move = useMutation({
    mutationFn: (body: { entry_id: number; day: number; period_id: number; undo?: boolean }) =>
      api.post<WeeklyMoveResult>(`/api/weekly-timetables/${data!.weekly_id}/moves`, {
        entry_id: body.entry_id,
        day: body.day,
        period_id: body.period_id,
      }),
    onSuccess: (result, body) => {
      setData(result.weekly);
      afterChange();
      const to = result.moved_to;
      setFeedback({
        tone: 'success',
        text: body.undo
          ? 'Đã hoàn tác.'
          : `Đã chuyển tiết${result.swapped ? ' (đổi chỗ hai tiết)' : ''}.` +
            (result.weekly.check && !result.weekly.check.hard_ok
              ? ` Còn ${result.weekly.check.hard_violations} vi phạm bắt buộc (ô đỏ).`
              : ''),
        undo: body.undo ? null : result.undo,
      });
      if (to) setFocus(new Set([cellKey(to.class_id, to.day, to.period_id)]));
      setSelectedId(null);
      setMoveMode(false);
    },
    onError: (error) => setFeedback({ tone: 'error', text: errorMessage(error) }),
  });

  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) =>
      api.patch<WeeklyData>(`/api/weekly-timetables/${data!.weekly_id}/entries/${id}`, body),
    onSuccess: (next) => {
      setData(next);
      afterChange();
      setDialog(null);
      setFeedback({ tone: 'success', text: 'Đã lưu thay đổi.' });
    },
  });
  const addEntry = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api.post<WeeklyData>(`/api/weekly-timetables/${data!.weekly_id}/entries`, body),
    onSuccess: (next) => {
      setData(next);
      afterChange();
      setDialog(null);
      setFeedback({ tone: 'success', text: 'Đã thêm tiết dạy bù.' });
    },
  });
  const removeEntry = useMutation({
    mutationFn: (id: number) =>
      api.delete(`/api/weekly-timetables/${data!.weekly_id}/entries/${id}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: key });
      afterChange();
      setSelectedId(null);
      setFeedback({ tone: 'success', text: 'Đã xóa tiết dạy bù.' });
    },
    onError: (error) => setFeedback({ tone: 'error', text: errorMessage(error) }),
  });
  const publish = useMutation({
    mutationFn: () =>
      api.post<{ weekly: WeeklyData; notified: number }>(
        `/api/weekly-timetables/${data!.weekly_id}/publish`,
      ),
    onSuccess: (result) => {
      setData(result.weekly);
      afterChange();
      setDialog(null);
      setFeedback({
        tone: 'success',
        text: `Đã chốt và công bố TKB tuần. ${result.notified} GV nhận thông báo trong app.`,
      });
    },
  });

  if (!yearId) {
    return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;
  }
  if (weekly.isPending) return <Spinner />;
  if (weekly.isError) return <Alert tone="error">{errorMessage(weekly.error)}</Alert>;
  const w = weekly.data;
  const firstClass = w.lookup.classes.find((c) => entries.some((e) => e.class_id === c.id));
  const current: GridTarget =
    target && (target.kind !== 'class' || w.lookup.classes.some((c) => c.id === target.id))
      ? target
      : { kind: 'class', id: firstClass?.id ?? 0 };
  const selected = data?.entries.find((e) => e.id === selectedId) ?? null;
  const selectedPlaced = entries.find((e) => e.id === selectedId) ?? null;
  const g = w.generation;
  const changeCount = w.changes.length;
  const setLevel = (next: SchoolLevel) => {
    const copy = new URLSearchParams(params);
    copy.set('cap', next);
    setParams(copy, { replace: true });
    setTarget(null);
    setSelectedId(null);
    setFeedback(null);
  };
  const jump = (classId: number, day: number, periodId: number) => {
    setTarget({ kind: 'class', id: classId });
    setFocus(new Set([cellKey(classId, day, periodId)]));
    document.getElementById('luoi-tkb-tuan')?.scrollIntoView({ behavior: 'smooth' });
  };
  const dayLabel = (d: number) => `${DAY_LABELS[d]} ${dayDateShort(w.week_start, d)}`;
  const busy = move.isPending || patch.isPending || removeEntry.isPending;

  return (
    <div className="space-y-4">
      <PageHeader
        title="TKB tuần"
        subtitle="TKB gốc + lịch bận đã duyệt + sự kiện + đổi giờ đã duyệt; chỉ các tiết bị ảnh hưởng thay đổi."
        actions={
          <div className="flex flex-wrap gap-2">
            <Link
              to={`/in-tkb?cap=${level}&tuan=${w.week_start}`}
              className="rounded-xl border border-slate-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-slate-50"
            >
              In TKB
            </Link>
            {can(me, PERM.exportManage) && (
              <Link
                to={`/xuat-vnedu?cap=${level}&tuan=${w.week_start}`}
                className="rounded-xl border border-slate-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-slate-50"
              >
                Xuất vnEdu
              </Link>
            )}
          </div>
        }
      />

      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-xl bg-slate-200 p-1" role="tablist">
          {LEVELS.map((l) => (
            <button
              key={l}
              type="button"
              role="tab"
              aria-selected={level === l}
              onClick={() => setLevel(l)}
              className={cx(
                'rounded-lg px-4 py-1.5 text-sm font-medium',
                level === l ? 'bg-white text-blue-800 shadow-sm' : 'text-slate-600',
              )}
            >
              {LEVEL_LABELS[l]}
            </button>
          ))}
        </div>
        <WeekNav
          className="min-w-72 flex-1"
          label={w.week_label}
          prev={w.prev_week}
          next={w.next_week}
          onChange={(next) => {
            setWeek(next);
            setSelectedId(null);
            setFeedback(null);
          }}
        />
      </div>

      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 text-sm text-slate-700">
            <p className="flex flex-wrap items-center gap-2">
              <Badge tone={STATUS_TONE[w.status]}>{w.status_label}</Badge>
              <span>
                TKB {LEVEL_SHORT[level]} tuần {w.week_label}
              </span>
              {w.check &&
                (w.check.hard_ok ? (
                  <Badge tone="green">Đạt mọi điều kiện bắt buộc</Badge>
                ) : (
                  <Badge tone="red">{w.check.hard_violations} vi phạm bắt buộc</Badge>
                ))}
              {w.check && w.check.soft_violations > 0 && (
                <Badge tone="amber">{w.check.soft_violations} vi phạm ưu tiên</Badge>
              )}
            </p>
            <p>
              TKB gốc:{' '}
              {Object.keys(w.bases).length === 0
                ? 'chưa có TKB gốc nào áp dụng cho tuần này'
                : [...new Set(Object.values(w.bases))].join(', ')}
              {new Set(Object.values(w.bases)).size > 1 &&
                ` (${Object.entries(w.bases)
                  .map(([d, code]) => `${DAY_LABELS[Number(d)]}: ${code}`)
                  .join('; ')})`}
            </p>
            {w.status !== 'none' && (
              <p>
                {g.auto ? 'Hệ thống tự tạo' : `Tạo bởi ${w.generated_by_name}`} lúc{' '}
                {formatDateTimeShort(w.generated_at)}: {g.moved ?? 0} tiết tự đổi,{' '}
                {g.needs_substitute ?? 0} tiết cần dạy thay, {g.cancelled ?? 0} tiết nghỉ do sự kiện
                {g.swap_requests?.length
                  ? `, ${g.swap_requests.length} đề nghị đổi giờ đã duyệt`
                  : ''}
                {g.constraint_set ? ` · kiểm tra theo bộ «${g.constraint_set}»` : ''}.
              </p>
            )}
            {w.status === 'published' && (
              <p>
                Chốt bởi {w.published_by_name} lúc {formatDateTimeShort(w.published_at)}
                {w.changed_after_publish_at &&
                  ` · sửa thêm lúc ${formatDateTimeShort(w.changed_after_publish_at)} (GV liên quan đã nhận thông báo)`}
                .
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {w.can.generate && (
              <Button
                variant={w.status === 'none' ? 'primary' : 'secondary'}
                disabled={generate.isPending}
                onClick={() => {
                  if (
                    w.status === 'draft' &&
                    !window.confirm(
                      'Tạo lại bản nháp từ TKB gốc? Các chỉnh sửa tay trên bản nháp sẽ mất (đề nghị đổi giờ đã duyệt vẫn được áp lại).',
                    )
                  )
                    return;
                  generate.mutate();
                }}
              >
                {generate.isPending
                  ? 'Đang tạo…'
                  : w.status === 'none'
                    ? 'Tạo TKB tuần'
                    : 'Tạo lại bản nháp'}
              </Button>
            )}
            {w.can.publish && <Button onClick={() => setDialog('publish')}>Chốt và công bố</Button>}
          </div>
        </div>
        {g.swap_conflicts && g.swap_conflicts.length > 0 && (
          <Alert tone="warning" className="mt-3" title="Đề nghị đổi giờ không áp được">
            {g.swap_conflicts.join(' · ')}
          </Alert>
        )}
        {w.status === 'none' && Object.keys(w.bases).length > 0 && (
          <Alert tone="info" className="mt-3">
            Chưa tạo TKB tuần này. Lưới dưới đây là TKB gốc (chỉ xem).{' '}
            {w.can.generate
              ? 'Bấm «Tạo TKB tuần» để hệ thống áp lịch bận, sự kiện và đổi giờ đã duyệt.'
              : 'Hệ thống tự tạo lúc 8h sáng thứ Sáu tuần trước.'}
          </Alert>
        )}
        {w.status === 'published' && w.can.edit && (
          <p className="mt-3 text-sm text-slate-600">
            TKB tuần đã chốt vẫn sửa được; mỗi lần sửa, GV liên quan và GVCN lớp đó nhận thông báo.
          </p>
        )}
      </Card>

      {feedback && (
        <div
          role="status"
          className={cx(
            'flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-3 text-sm',
            feedback.tone === 'error'
              ? 'border-red-300 bg-red-50 text-red-900'
              : 'border-green-200 bg-green-50 text-green-900',
          )}
        >
          <p className="font-medium">{feedback.text}</p>
          <div className="flex gap-2">
            {feedback.undo && w.can.edit && (
              <Button
                size="sm"
                variant="secondary"
                disabled={move.isPending}
                onClick={() => move.mutate({ ...feedback.undo!, undo: true })}
              >
                Hoàn tác
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => setFeedback(null)}>
              Ẩn
            </Button>
          </div>
        </div>
      )}

      {w.status !== 'none' && (
        <Card>
          <h2 className="text-lg font-semibold">Thay đổi so với TKB gốc ({changeCount})</h2>
          {changeCount === 0 ? (
            <p className="mt-2 text-sm text-slate-600">Tuần này giữ nguyên TKB gốc.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="text-xs text-slate-500">
                  <tr>
                    <th className="py-1 pr-2">Tiết</th>
                    <th className="py-1 pr-2">Lớp – Môn</th>
                    <th className="py-1 pr-2">Thay đổi</th>
                    <th className="py-1 pr-2">Chi tiết</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {w.changes.map((c, i) => (
                    <tr
                      key={`${c.entry_id}-${i}`}
                      className="cursor-pointer hover:bg-blue-50"
                      onClick={() => jump(c.class_id, c.day, c.period_id)}
                    >
                      <td className="py-1.5 pr-2 whitespace-nowrap">
                        {c.slot} ({dayDateShort(w.week_start, c.day)})
                      </td>
                      <td className="py-1.5 pr-2">
                        <span className="font-medium">{c.class_code}</span> – {c.subject_name}
                      </td>
                      <td className="py-1.5 pr-2">
                        <span
                          className={cx(
                            'rounded px-1.5 py-0.5 text-xs font-semibold',
                            CHANGE_STYLE[c.kind],
                          )}
                        >
                          {c.label}
                        </span>
                      </td>
                      <td className="py-1.5 pr-2 text-slate-600">
                        {[
                          c.from_slot && `từ ${c.from_slot}`,
                          c.kind === 'substitute' &&
                            `${c.teacher_name} dạy thay ${c.original_teacher_name}`,
                          c.kind === 'needs_substitute' &&
                            `${c.original_teacher_name} vắng – chưa có người dạy thay`,
                          c.kind === 'makeup' && c.teacher_name,
                          c.note,
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {w.swap_requests.length > 0 && (
        <Card>
          <h2 className="text-lg font-semibold">Đề nghị đổi giờ của GV trong tuần</h2>
          <ul className="mt-2 divide-y divide-slate-100">
            {w.swap_requests.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>
                  <span className="font-medium">{r.teacher_name}</span> · {r.ops_count} lần đổi
                  {r.note && <span className="text-slate-500"> · {r.note}</span>}
                </span>
                <span className="flex items-center gap-2">
                  <Badge
                    tone={
                      r.status === 'submitted' ? 'amber' : r.status === 'approved' ? 'green' : 'red'
                    }
                  >
                    {r.status_label}
                    {r.status === 'approved' && !r.applied_at && ' (chưa áp)'}
                  </Badge>
                  <Link to={`/doi-gio/${r.id}`} className="text-sm font-medium text-blue-700">
                    {r.status === 'submitted' && w.can.edit ? 'Xem và duyệt' : 'Xem'}
                  </Link>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <div id="luoi-tkb-tuan" className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <GridPicker
            lookup={w.lookup}
            entries={entries}
            target={current}
            onChange={(t) => {
              setTarget(t);
              setMoveMode(false);
            }}
          />
          {w.can.edit && (
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                addEntry.reset();
                setDialog('makeup');
              }}
            >
              + Thêm tiết dạy bù
            </Button>
          )}
        </div>

        {selected && selectedPlaced && (
          <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 text-sm">
            <span className="font-medium text-blue-900">
              {cellText(w.lookup, selected)} –{' '}
              {w.lookup.subjects.find((s) => s.id === selected.subject_id)?.name}
              {selected.change !== 'none' && ` (${selected.change_label})`}
            </span>
            {moveMode ? (
              <>
                <span className="text-blue-800">Chạm ô muốn chuyển tới (ô viền xanh).</span>
                <Button size="sm" variant="secondary" onClick={() => setMoveMode(false)}>
                  Hủy chuyển
                </Button>
              </>
            ) : (
              w.can.edit && (
                <>
                  {!selected.cancelled && (
                    <Button size="sm" onClick={() => setMoveMode(true)}>
                      Chuyển tiết này…
                    </Button>
                  )}
                  {!selected.cancelled && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        patch.reset();
                        setDialog('entry');
                      }}
                    >
                      Dạy thay / đổi phòng…
                    </Button>
                  )}
                  {selected.change === 'makeup' ? (
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={busy}
                      onClick={() => {
                        if (window.confirm('Xóa tiết dạy bù này?')) removeEntry.mutate(selected.id);
                      }}
                    >
                      Xóa tiết dạy bù
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={busy}
                      onClick={() =>
                        patch.mutate(
                          { id: selected.id, body: { cancelled: !selected.cancelled } },
                          {
                            onError: (error) =>
                              setFeedback({ tone: 'error', text: errorMessage(error) }),
                          },
                        )
                      }
                    >
                      {selected.cancelled ? 'Bỏ nghỉ' : 'Cho nghỉ'}
                    </Button>
                  )}
                </>
              )
            )}
            {!moveMode && (
              <Button size="sm" variant="ghost" onClick={() => setSelectedId(null)}>
                Bỏ chọn
              </Button>
            )}
          </div>
        )}

        <EditorGrid
          lookup={w.lookup}
          entries={entries}
          target={current}
          marks={marks}
          focus={focus}
          commented={new Set()}
          selectedId={selectedId}
          moveMode={moveMode}
          editable={w.can.edit}
          busy={busy}
          dayLabel={dayLabel}
          canDragEntry={(e) => w.editable_days.includes(e.day)}
          onSelect={(e) => {
            if (w.status === 'none') return;
            setSelectedId((id) => (e && id !== e.id ? (e.id ?? null) : null));
            setMoveMode(false);
          }}
          onMove={(e, day, periodId) => {
            if (e.id == null || move.isPending) return;
            move.mutate({ entry_id: e.id, day, period_id: periodId });
          }}
        />
        <p className="mt-2 text-xs text-slate-500">
          {Object.entries({
            moved: 'Đổi tiết',
            substitute: 'Dạy thay',
            needs_substitute: 'Cần dạy thay',
            makeup: 'Dạy bù',
            cancelled: 'Nghỉ',
          }).map(([k, label]) => (
            <span key={k} className={cx('mr-1 inline-block rounded px-1', CHANGE_STYLE[k])}>
              {label}
            </span>
          ))}
          · ô đỏ / vàng: vi phạm điều kiện bắt buộc / ưu tiên.
          {w.can.edit &&
            ' Kéo một tiết sang ô khác để đổi (thả vào ô có tiết thì hai tiết đổi chỗ); trên điện thoại chạm tiết rồi chọn «Chuyển tiết này».'}
        </p>
      </Card>

      {w.check && w.status !== 'none' && (
        <CheckPanel
          check={w.check}
          onPick={(v) =>
            v.cells[0] && jump(v.cells[0].class_id, v.cells[0].day, v.cells[0].period_id)
          }
        />
      )}

      {dialog === 'entry' && selected && (
        <EntryDialog
          entry={selected}
          data={w}
          busy={patch.isPending}
          error={patch.isError ? errorMessage(patch.error) : null}
          onClose={() => setDialog(null)}
          onSubmit={(body) => patch.mutate({ id: selected.id, body })}
        />
      )}
      {dialog === 'makeup' && (
        <MakeupDialog
          data={w}
          classId={current.kind === 'class' ? current.id : null}
          busy={addEntry.isPending}
          error={addEntry.isError ? errorMessage(addEntry.error) : null}
          onClose={() => setDialog(null)}
          onSubmit={(body) => addEntry.mutate(body)}
        />
      )}
      {dialog === 'publish' && (
        <PublishDialog
          data={w}
          busy={publish.isPending}
          error={publish.isError ? errorMessage(publish.error) : null}
          onClose={() => setDialog(null)}
          onSubmit={() => publish.mutate()}
        />
      )}
    </div>
  );
}

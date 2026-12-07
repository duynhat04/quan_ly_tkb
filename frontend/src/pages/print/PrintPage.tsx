/** In TKB tuần (hộp thoại in của trình duyệt → chọn «Lưu thành PDF» để ra file PDF): toàn trường
 * (mỗi cấp một bảng, cột là các lớp), từng lớp hoặc từng GV (mỗi tờ một lớp / một GV), khổ A4
 * hoặc A3 ngang. Tuần chưa chốt thì in TKB gốc; PHT in thử được bản nháp TKB tuần. */
import { useQuery } from '@tanstack/react-query';
import { useMemo, useState, type ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';

import { PERM, can, useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { PeriodView, PrintData, PrintEntry, SchoolLevel } from '../../api/types.ts';
import { WeekNav } from '../../components/WeekNav.tsx';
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
import { todayText } from '../../lib/datetime.ts';
import { DAYS, DAY_LABELS, LEVEL_LABELS, LEVEL_SHORT, SESSION_LABELS } from '../../lib/labels.ts';
import { usePrintPageSize } from '../../lib/print.ts';
import { CHANGE_STYLE, dayDateShort, useWeekParam } from '../../lib/week.ts';

type Mode = 'school' | 'class' | 'teacher';
const SCHOOL = 'Trường TH&THCS Điềm He';
const MODES: { value: Mode; label: string }[] = [
  { value: 'school', label: 'Toàn trường' },
  { value: 'class', label: 'Từng lớp' },
  { value: 'teacher', label: 'Từng GV' },
];

function periodOrder(a: PeriodView, b: PeriodView): number {
  return (
    (a.session === b.session ? 0 : a.session === 'morning' ? -1 : 1) ||
    a.start_time.localeCompare(b.start_time)
  );
}

interface Names {
  subject: Map<number, string>;
  teacher: Map<number, string>;
  room: Map<number, string>;
  cls: Map<number, string>;
}

function ChangeMark({ entry }: { entry: PrintEntry }) {
  if (!entry.change) return null;
  return (
    <span
      className={cx(
        'mb-0.5 inline-block rounded px-0.5 text-[0.75em] leading-tight font-semibold print:border print:border-slate-500',
        CHANGE_STYLE[entry.change],
      )}
    >
      {entry.change_label}
    </span>
  );
}

function SheetHeader({
  title,
  subtitle,
  data,
}: {
  title: string;
  subtitle?: string | null;
  data: PrintData;
}) {
  return (
    <div className="mb-2 flex items-end justify-between border-b border-slate-400 pb-1">
      <div>
        <p className="text-xs">{SCHOOL}</p>
        <p className="text-lg font-bold">{title}</p>
        {subtitle && <p className="text-xs">{subtitle}</p>}
      </div>
      <p className="text-right text-xs">
        <strong>Tuần {data.week.label}</strong>
        {data.draft && ' (BẢN NHÁP)'}
        <br />
        Năm học {data.school_year_name} · In ngày {todayText()}
      </p>
    </div>
  );
}

function Sources({ data }: { data: PrintData }) {
  return (
    <p className="mt-1 text-[9px] text-slate-500">
      {data.week.sources.map((s) => s.label).join(' · ')}
    </p>
  );
}

/** Lưới một tờ: dòng = tiết, cột = thứ (kèm ngày). */
function WeekSheet({
  data,
  periods,
  entries,
  render,
}: {
  data: PrintData;
  periods: PeriodView[];
  entries: PrintEntry[];
  render: (entry: PrintEntry) => ReactNode;
}) {
  const multiLevel = new Set(periods.map((p) => p.school_level)).size > 1;
  const byCell = new Map<string, PrintEntry[]>();
  for (const e of entries) {
    const key = `${e.day}|${e.period_id}`;
    byCell.set(key, [...(byCell.get(key) ?? []), e]);
  }
  const sessions = [...new Set(periods.map((p) => p.session))];
  return (
    <table className="w-full table-fixed border-collapse text-center text-[11px] leading-tight">
      <thead>
        <tr className="bg-slate-100">
          <th className="w-[6%] border border-slate-400 px-1 py-1">Buổi</th>
          <th className="w-[10%] border border-slate-400 px-1 py-1">Tiết</th>
          {DAYS.map((d) => (
            <th key={d} className="border border-slate-400 px-1 py-1">
              {DAY_LABELS[d]} ({dayDateShort(data.week.week_start, d)})
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {sessions.flatMap((session) => {
          const rows = periods.filter((p) => p.session === session);
          return rows.map((p, i) => (
            <tr key={p.id} className={cx(i === 0 && 'border-t-2 border-t-slate-600')}>
              {i === 0 && (
                <th rowSpan={rows.length} className="border border-slate-400 bg-slate-50 px-1">
                  {SESSION_LABELS[session]}
                </th>
              )}
              <th className="border border-slate-400 px-1 py-1 font-normal">
                <span className="font-semibold">
                  {multiLevel && `${LEVEL_SHORT[p.school_level]} `}Tiết {p.period_number}
                </span>
                <span className="block text-[0.85em] text-slate-500">
                  {p.start_time}–{p.end_time}
                </span>
              </th>
              {DAYS.map((d) => (
                <td key={d} className="h-10 border border-slate-400 px-0.5 py-0.5 align-middle">
                  {(byCell.get(`${d}|${p.id}`) ?? []).map((e, k) => (
                    <div key={k}>{render(e)}</div>
                  ))}
                </td>
              ))}
            </tr>
          ));
        })}
      </tbody>
    </table>
  );
}

/** Bảng toàn trường một cấp: dòng = thứ × tiết, cột = các lớp. */
function SchoolSheet({
  data,
  level,
  names,
}: {
  data: PrintData;
  level: SchoolLevel;
  names: Names;
}) {
  const classes = data.classes.filter((c) => c.school_level === level);
  const periods = data.lookup.periods.filter((p) => p.school_level === level).sort(periodOrder);
  const byCell = new Map<string, PrintEntry>();
  for (const e of data.entries) {
    if (e.change === 'cancelled' && byCell.has(`${e.class_id}|${e.day}|${e.period_id}`)) continue;
    byCell.set(`${e.class_id}|${e.day}|${e.period_id}`, e);
  }
  return (
    <section className="print:break-after-page">
      <SheetHeader title={`Thời khóa biểu toàn trường – ${LEVEL_LABELS[level]}`} data={data} />
      <table className="w-full table-fixed border-collapse text-center text-[9px] leading-tight">
        <thead>
          <tr className="bg-slate-100">
            <th className="w-12 border border-slate-400 px-0.5 py-1">Thứ</th>
            <th className="w-10 border border-slate-400 px-0.5 py-1">Tiết</th>
            {classes.map((c) => (
              <th key={c.id} className="border border-slate-400 px-0.5 py-1">
                {c.code}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {DAYS.flatMap((d) =>
            periods.map((p, i) => (
              <tr key={`${d}-${p.id}`} className={cx(i === 0 && 'border-t-2 border-t-slate-700')}>
                {i === 0 && (
                  <th
                    rowSpan={periods.length}
                    className="border border-slate-400 bg-slate-50 px-0.5"
                  >
                    {DAY_LABELS[d]}
                    <span className="block font-normal">
                      {dayDateShort(data.week.week_start, d)}
                    </span>
                  </th>
                )}
                <th className="border border-slate-400 px-0.5 font-normal">
                  {p.session === 'afternoon' ? 'C' : 'S'}
                  {p.period_number}
                </th>
                {classes.map((c) => {
                  const e = byCell.get(`${c.id}|${d}|${p.id}`);
                  return (
                    <td key={c.id} className="border border-slate-400 px-0.5 py-0.5">
                      {e && (
                        <>
                          <ChangeMark entry={e} />
                          <span
                            className={cx(
                              'block font-semibold',
                              e.change === 'cancelled' && 'text-slate-500 line-through',
                            )}
                          >
                            {names.subject.get(e.subject_id)}
                          </span>
                          {e.teacher_id && (
                            <span className="block text-[0.9em] text-slate-600">
                              {shortName(names.teacher.get(e.teacher_id))}
                            </span>
                          )}
                        </>
                      )}
                    </td>
                  );
                })}
              </tr>
            )),
          )}
        </tbody>
      </table>
      <Sources data={data} />
    </section>
  );
}

/** "Lê Văn Nam" → "Nam" (bảng toàn trường chật). */
function shortName(name: string | undefined): string {
  if (!name) return '';
  const parts = name.trim().split(/\s+/);
  return parts.length > 1 ? `${parts[parts.length - 2][0]}.${parts[parts.length - 1]}` : name;
}

export default function PrintPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const [params, setParams] = useSearchParams();
  const [week, setWeek] = useWeekParam();
  const levelParam = params.get('cap');
  const level = levelParam === 'primary' || levelParam === 'secondary' ? levelParam : 'all';
  const [mode, setMode] = useState<Mode>('school');
  const [paper, setPaper] = useState<'A4' | 'A3'>('A4');
  const [only, setOnly] = useState<string>('');
  const [draft, setDraft] = useState(false);
  usePrintPageSize(`${paper} landscape`, '8mm');
  const canDraft = can(me, PERM.weeklyManage);

  const query = useQuery({
    queryKey: ['print-data', yearId, level, week, draft],
    queryFn: () =>
      api.get<PrintData>(`/api/school-years/${yearId}/print-data`, {
        level,
        week,
        draft: draft || undefined,
      }),
    enabled: Boolean(yearId),
    placeholderData: (previous) => previous,
  });
  const data = query.data;

  const names: Names | null = useMemo(
    () =>
      data
        ? {
            subject: new Map(data.lookup.subjects.map((s) => [s.id, s.short_name || s.name])),
            teacher: new Map(data.lookup.teachers.map((t) => [t.id, t.name])),
            room: new Map(data.lookup.rooms.map((r) => [r.id, r.code])),
            cls: new Map(data.classes.map((c) => [c.id, c.code])),
          }
        : null,
    [data],
  );
  const teachers = useMemo(() => {
    if (!data) return [];
    const ids = new Set<number>();
    for (const e of data.entries) {
      if (e.teacher_id) ids.add(e.teacher_id);
      if (e.original_teacher_id) ids.add(e.original_teacher_id);
    }
    return data.lookup.teachers
      .filter((t) => ids.has(t.id))
      .sort((a, b) => a.name.split(' ').pop()!.localeCompare(b.name.split(' ').pop()!, 'vi'));
  }, [data]);

  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;

  const setLevel = (next: string) => {
    const copy = new URLSearchParams(params);
    if (next === 'all') copy.delete('cap');
    else copy.set('cap', next);
    setParams(copy, { replace: true });
    setOnly('');
  };

  const classSheets = () =>
    data!.classes
      .filter((c) => !only || String(c.id) === only)
      .map((c) => (
        <section key={c.id} className="mb-8 print:mb-0 print:break-after-page">
          <SheetHeader
            title={`Thời khóa biểu lớp ${c.code}`}
            subtitle={c.homeroom_name ? `GVCN: ${c.homeroom_name}` : null}
            data={data!}
          />
          <WeekSheet
            data={data!}
            periods={data!.lookup.periods
              .filter((p) => p.school_level === c.school_level)
              .sort(periodOrder)}
            entries={data!.entries.filter((e) => e.class_id === c.id)}
            render={(e) => (
              <>
                <ChangeMark entry={e} />
                <span
                  className={cx(
                    'block font-semibold',
                    e.change === 'cancelled' && 'text-slate-500 line-through',
                  )}
                >
                  {names!.subject.get(e.subject_id)}
                </span>
                {e.teacher_id && (
                  <span className="block text-slate-600">{names!.teacher.get(e.teacher_id)}</span>
                )}
                {e.change_note && e.change !== 'cancelled' && (
                  <span className="block text-[0.85em] text-slate-500">{e.change_note}</span>
                )}
              </>
            )}
          />
          <Sources data={data!} />
        </section>
      ));

  const teacherSheets = () =>
    teachers
      .filter((t) => !only || String(t.id) === only)
      .map((t) => {
        const mine = data!.entries.filter(
          (e) =>
            e.teacher_id === t.id || (e.original_teacher_id === t.id && e.change !== 'cancelled'),
        );
        const levels = new Set(mine.map((e) => e.school_level));
        return (
          <section key={t.id} className="mb-8 print:mb-0 print:break-after-page">
            <SheetHeader
              title={`Thời khóa biểu – ${t.name}`}
              subtitle={`Mã GV: ${t.code}`}
              data={data!}
            />
            <WeekSheet
              data={data!}
              periods={data!.lookup.periods
                .filter((p) => levels.has(p.school_level))
                .sort(periodOrder)}
              entries={mine}
              render={(e) => {
                const away = e.teacher_id !== t.id;
                return (
                  <>
                    {away ? (
                      <span
                        className={cx(
                          'inline-block rounded px-0.5 text-[0.75em] font-semibold',
                          CHANGE_STYLE.away,
                        )}
                      >
                        Vắng
                      </span>
                    ) : (
                      <ChangeMark entry={e} />
                    )}
                    <span
                      className={cx(
                        'block font-semibold',
                        (away || e.change === 'cancelled') && 'text-slate-500 line-through',
                      )}
                    >
                      {names!.cls.get(e.class_id)} – {names!.subject.get(e.subject_id)}
                    </span>
                    {away && (
                      <span className="block text-[0.85em] text-slate-500">
                        {e.teacher_id
                          ? `${names!.teacher.get(e.teacher_id)} dạy thay`
                          : 'Đang phân công dạy thay'}
                      </span>
                    )}
                    {!away && e.room_id && (
                      <span className="block text-slate-500">{names!.room.get(e.room_id)}</span>
                    )}
                  </>
                );
              }}
            />
            <Sources data={data!} />
          </section>
        );
      });

  return (
    <div>
      <div className="space-y-4 print:hidden">
        <PageHeader
          title="In TKB"
          subtitle="In ra giấy hoặc chọn «Lưu thành PDF» trong hộp thoại in của trình duyệt."
        />
        <Card>
          <div className="grid gap-3 md:grid-cols-4">
            <Field label="Cấp">
              <select
                className={inputClass}
                value={level}
                onChange={(e) => setLevel(e.target.value)}
              >
                <option value="all">Cả trường</option>
                <option value="primary">Tiểu học</option>
                <option value="secondary">THCS</option>
              </select>
            </Field>
            <Field label="In theo">
              <select
                className={inputClass}
                value={mode}
                onChange={(e) => {
                  setMode(e.target.value as Mode);
                  setOnly('');
                }}
              >
                {MODES.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </Field>
            {mode !== 'school' && data && (
              <Field label={mode === 'class' ? 'Lớp' : 'Giáo viên'}>
                <select
                  className={inputClass}
                  value={only}
                  onChange={(e) => setOnly(e.target.value)}
                >
                  <option value="">{mode === 'class' ? 'Tất cả các lớp' : 'Tất cả GV'}</option>
                  {mode === 'class'
                    ? data.classes.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.code}
                        </option>
                      ))
                    : teachers.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} ({t.code})
                        </option>
                      ))}
                </select>
              </Field>
            )}
            <Field label="Khổ giấy">
              <select
                className={inputClass}
                value={paper}
                onChange={(e) => setPaper(e.target.value as 'A4' | 'A3')}
              >
                <option value="A4">A4 ngang</option>
                <option value="A3">A3 ngang</option>
              </select>
            </Field>
          </div>
          {data && (
            <WeekNav
              className="mt-3"
              label={data.week.label}
              prev={data.week.prev_week}
              next={data.week.next_week}
              isCurrent={data.week.is_current}
              onChange={setWeek}
            />
          )}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            {canDraft ? (
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={draft}
                  onChange={(e) => setDraft(e.target.checked)}
                />
                In thử bản nháp TKB tuần (chưa chốt)
              </label>
            ) : (
              <span />
            )}
            <Button disabled={!data} onClick={() => window.print()}>
              In / Lưu PDF
            </Button>
          </div>
          {data && (
            <p className="mt-2 text-xs text-slate-500">
              {data.week.sources.map((s) => s.label).join(' · ')}
              {mode === 'school' &&
                paper === 'A4' &&
                data.classes.length > 12 &&
                ' · Nhiều lớp: nên chọn khổ A3 cho bảng toàn trường.'}
            </p>
          )}
        </Card>
        {query.isError && <Alert tone="error">{errorMessage(query.error)}</Alert>}
      </div>

      {query.isPending ? (
        <Spinner />
      ) : data && names ? (
        <div className="mt-4 overflow-x-auto rounded-2xl border border-slate-200 bg-white p-3 print:mt-0 print:overflow-visible print:border-0 print:p-0">
          {data.entries.length === 0 ? (
            <p className="py-8 text-center text-slate-500">Tuần này chưa có TKB nào.</p>
          ) : mode === 'school' ? (
            data.levels.map((l) => <SchoolSheet key={l} data={data} level={l} names={names} />)
          ) : mode === 'class' ? (
            classSheets()
          ) : (
            teacherSheets()
          )}
        </div>
      ) : null}
    </div>
  );
}

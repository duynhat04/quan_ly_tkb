/**
 * Ô chọn dùng cho lịch bận, sự kiện và bộ điều kiện: chọn nhiều bằng nút bấm (dễ bấm trên
 * điện thoại), chọn thời gian (thứ, buổi, tiết, giờ), chọn phạm vi áp dụng, nhập tham số theo
 * JSON Schema của loại điều kiện.
 */
import { useMemo, useState, type ReactNode } from 'react';

import { useCatalog } from '../api/catalog.ts';
import type {
  Department,
  ParamProperty,
  Room,
  SchoolClass,
  ScopeKind,
  ScopeSpec,
  Subject,
  Teacher,
  TimeSpec,
} from '../api/types.ts';
import { cx } from '../lib/cx.ts';
import { DAY_SHORT, LEVEL_LABELS, SCOPE_KIND_LABELS, SESSION_LABELS } from '../lib/labels.ts';
import { inputClass } from './ui.tsx';

export interface ChipOption<T extends string | number> {
  value: T;
  label: string;
  hint?: string;
}

/** Nhóm nút bật/tắt: chọn nhiều giá trị. */
export function Chips<T extends string | number>({
  options,
  value,
  onChange,
  disabled,
}: {
  options: ChipOption<T>[];
  value: T[];
  onChange: (next: T[]) => void;
  disabled?: boolean;
}) {
  const toggle = (item: T) =>
    onChange(value.includes(item) ? value.filter((v) => v !== item) : [...value, item]);
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((option) => {
        const active = value.includes(option.value);
        return (
          <button
            key={String(option.value)}
            type="button"
            disabled={disabled}
            title={option.hint}
            aria-pressed={active}
            onClick={() => toggle(option.value)}
            className={cx(
              'min-w-11 rounded-lg border px-3 py-1.5 text-sm font-medium transition-colors',
              active
                ? 'border-blue-700 bg-blue-700 text-white'
                : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50',
              disabled && 'opacity-60',
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[6rem_1fr] sm:items-start">
      <span className="pt-1.5 text-sm font-medium text-slate-700">{label}</span>
      <div>{children}</div>
    </div>
  );
}

const DAY_OPTIONS: ChipOption<number>[] = [1, 2, 3, 4, 5, 6].map((d) => ({
  value: d,
  label: DAY_SHORT[d],
}));
const SESSION_OPTIONS: ChipOption<'morning' | 'afternoon'>[] = [
  { value: 'morning', label: SESSION_LABELS.morning },
  { value: 'afternoon', label: SESSION_LABELS.afternoon },
];

export function TimePicker({
  value,
  onChange,
  periods = 5,
  showDays = true,
  showPeriods = true,
  showClock = true,
  emptyText = 'Không chọn gì = mọi tiết',
}: {
  value: TimeSpec;
  onChange: (next: TimeSpec) => void;
  periods?: number;
  showDays?: boolean;
  showPeriods?: boolean;
  showClock?: boolean;
  emptyText?: string;
}) {
  const [clockOpen, setClockOpen] = useState(Boolean(value.clock_from));
  const periodOptions = Array.from({ length: periods }, (_, i) => ({
    value: i + 1,
    label: `Tiết ${i + 1}`,
  }));
  return (
    <div className="space-y-2">
      {showDays && (
        <Row label="Thứ">
          <Chips
            options={DAY_OPTIONS}
            value={value.days ?? []}
            onChange={(days) => onChange({ ...value, days })}
          />
        </Row>
      )}
      <Row label="Buổi">
        <Chips
          options={SESSION_OPTIONS}
          value={value.sessions ?? []}
          onChange={(sessions) => onChange({ ...value, sessions })}
        />
      </Row>
      {showPeriods && (
        <Row label="Tiết">
          <Chips
            options={periodOptions}
            value={value.periods ?? []}
            onChange={(list) => onChange({ ...value, periods: list })}
          />
        </Row>
      )}
      {showClock && (
        <Row label="Giờ">
          {clockOpen ? (
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="time"
                className={cx(inputClass, 'w-32 py-1.5')}
                value={value.clock_from ?? ''}
                onChange={(e) => onChange({ ...value, clock_from: e.target.value || null })}
                aria-label="Từ giờ"
              />
              <span>đến</span>
              <input
                type="time"
                className={cx(inputClass, 'w-32 py-1.5')}
                value={value.clock_to ?? ''}
                onChange={(e) => onChange({ ...value, clock_to: e.target.value || null })}
                aria-label="Đến giờ"
              />
              <button
                type="button"
                className="text-sm text-blue-700 underline"
                onClick={() => {
                  setClockOpen(false);
                  onChange({ ...value, clock_from: null, clock_to: null });
                }}
              >
                Bỏ giờ
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="pt-1.5 text-sm text-blue-700 underline"
              onClick={() => setClockOpen(true)}
            >
              Chọn theo giờ đồng hồ (dùng cho GV dạy cả hai cấp)
            </button>
          )}
        </Row>
      )}
      <p className="text-xs text-slate-500">{emptyText}</p>
    </div>
  );
}

// ---------- Phạm vi áp dụng ----------

interface Pickable {
  id: number;
  label: string;
  group?: string;
}

function usePickables(yearId: number, kinds: ScopeKind[]) {
  const has = (k: ScopeKind) => kinds.includes(k);
  const teachers = useCatalog<Teacher>(yearId, 'teachers', has('teacher_ids'));
  const classes = useCatalog<SchoolClass>(yearId, 'classes', has('class_ids'));
  const subjects = useCatalog<Subject>(yearId, 'subjects', has('subject_ids'));
  const departments = useCatalog<Department>(yearId, 'departments', has('department_ids'));
  const rooms = useCatalog<Room>(yearId, 'rooms', has('room_ids'));
  return useMemo(() => {
    const byCode = <T extends { code: string }>(list: T[] | undefined) =>
      [...(list ?? [])].sort((a, b) => a.code.localeCompare(b.code, 'vi', { numeric: true }));
    const lists: Partial<Record<ScopeKind, Pickable[]>> = {
      teacher_ids: byCode(teachers.data).map((t) => ({
        id: t.id,
        label: `${t.full_name} (${t.code})`,
      })),
      class_ids: byCode(classes.data).map((c) => ({
        id: c.id,
        label: c.code,
        group: `Khối ${c.grade}`,
      })),
      subject_ids: byCode(subjects.data).map((s) => ({
        id: s.id,
        label: s.name,
        group: s.school_level ? LEVEL_LABELS[s.school_level] : 'Hai cấp',
      })),
      department_ids: byCode(departments.data).map((d) => ({ id: d.id, label: d.name })),
      room_ids: byCode(rooms.data).map((r) => ({ id: r.id, label: r.name })),
    };
    return lists;
  }, [teachers.data, classes.data, subjects.data, departments.data, rooms.data]);
}

function IdList({
  items,
  value,
  onChange,
}: {
  items: Pickable[];
  value: number[];
  onChange: (next: number[]) => void;
}) {
  const [search, setSearch] = useState('');
  const key = (text: string) =>
    text.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  const shown = items.filter((i) => !search || key(i.label).includes(key(search)));
  const groups = [...new Set(shown.map((i) => i.group ?? ''))];
  return (
    <div className="space-y-2">
      {items.length > 12 && (
        <input
          className={cx(inputClass, 'py-1.5')}
          placeholder="Tìm…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      )}
      <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
        {groups.map((group) => (
          <div key={group}>
            {group && <p className="mb-1 text-xs font-medium text-slate-500">{group}</p>}
            <Chips
              options={shown
                .filter((i) => (i.group ?? '') === group)
                .map((i) => ({ value: i.id, label: i.label }))}
              value={value}
              onChange={onChange}
            />
          </div>
        ))}
        {shown.length === 0 && <p className="text-sm text-slate-500">Không có mục nào.</p>}
      </div>
    </div>
  );
}

export function ScopePicker({
  yearId,
  kinds,
  value,
  onChange,
  emptyText = 'Không chọn gì = toàn trường',
}: {
  yearId: number;
  kinds: ScopeKind[];
  value: ScopeSpec;
  onChange: (next: ScopeSpec) => void;
  emptyText?: string;
}) {
  const lists = usePickables(yearId, kinds);
  const order: ScopeKind[] = [
    'teacher_ids',
    'department_ids',
    'subject_ids',
    'class_ids',
    'grades',
    'levels',
    'room_ids',
  ];
  return (
    <div className="space-y-2">
      {order
        .filter((kind) => kinds.includes(kind))
        .map((kind) => {
          const selected = (value[kind] ?? []) as (number | string)[];
          return (
            <details
              key={kind}
              open={selected.length > 0 || kinds.length <= 2}
              className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2"
            >
              <summary className="cursor-pointer text-sm font-medium">
                {SCOPE_KIND_LABELS[kind]}
                {selected.length > 0 && (
                  <span className="ml-2 rounded-full bg-blue-700 px-2 text-xs text-white">
                    {selected.length}
                  </span>
                )}
              </summary>
              <div className="mt-2">
                {kind === 'levels' ? (
                  <Chips
                    options={[
                      { value: 'primary', label: LEVEL_LABELS.primary },
                      { value: 'secondary', label: LEVEL_LABELS.secondary },
                    ]}
                    value={value.levels ?? []}
                    onChange={(levels) => onChange({ ...value, levels })}
                  />
                ) : kind === 'grades' ? (
                  <Chips
                    options={[1, 2, 3, 4, 5, 6, 7, 8, 9].map((g) => ({
                      value: g,
                      label: `Khối ${g}`,
                    }))}
                    value={value.grades ?? []}
                    onChange={(grades) => onChange({ ...value, grades })}
                  />
                ) : (
                  <IdList
                    items={lists[kind] ?? []}
                    value={(value[kind] ?? []) as number[]}
                    onChange={(ids) => onChange({ ...value, [kind]: ids })}
                  />
                )}
              </div>
            </details>
          );
        })}
      <p className="text-xs text-slate-500">{emptyText}</p>
    </div>
  );
}

// ---------- Tham số theo JSON Schema ----------

export function ParamsForm({
  properties,
  value,
  onChange,
}: {
  properties: Record<string, ParamProperty>;
  value: Record<string, unknown>;
  onChange: (next: Record<string, unknown>) => void;
}) {
  const entries = Object.entries(properties);
  if (entries.length === 0) return null;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {entries.map(([name, prop]) => {
        const current = value[name] ?? prop.default;
        const labels = prop['x-labels'];
        return (
          <label key={name} className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">
              {prop.title ?? name}
            </span>
            {labels ? (
              <select
                className={inputClass}
                value={String(current ?? '')}
                onChange={(e) => onChange({ ...value, [name]: e.target.value })}
              >
                {Object.entries(labels).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="number"
                inputMode="numeric"
                className={inputClass}
                min={prop.minimum}
                max={prop.maximum}
                value={current === undefined || current === null ? '' : String(current)}
                onChange={(e) =>
                  onChange({
                    ...value,
                    [name]: e.target.value === '' ? undefined : Number(e.target.value),
                  })
                }
              />
            )}
            {prop.minimum !== undefined && prop.maximum !== undefined && (
              <span className="mt-1 block text-xs text-slate-500">
                Từ {prop.minimum} đến {prop.maximum}
              </span>
            )}
          </label>
        );
      })}
    </div>
  );
}

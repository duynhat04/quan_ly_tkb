import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState, type FormEvent } from 'react';
import { useParams } from 'react-router-dom';

import { PERM, can } from '../../api/auth.ts';
import { useCatalog } from '../../api/catalog.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { Department, Room, SchoolClass, Subject, Teacher } from '../../api/types.ts';
import {
  Alert,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { useCatalogContext } from './context.ts';
import { ENTITIES, type EntityDef, type FieldDef, type Refs, type Row } from './entities.ts';

type FormValues = Record<string, string | boolean>;

export default function CatalogEntityPage() {
  const { entity } = useParams();
  const def = ENTITIES.find((e) => e.slug === entity);
  if (!def) return <Alert tone="error">Không có danh mục này.</Alert>;
  return <EntityPage key={def.slug} def={def} />;
}

function useRefs(yearId: number | null, def: EntityDef): { refs: Refs; loading: boolean } {
  const need = (name: string) => def.refs.includes(name as never);
  const departments = useCatalog<Department>(yearId, 'departments', need('departments'));
  const teachers = useCatalog<Teacher>(yearId, 'teachers', need('teachers'));
  const subjects = useCatalog<Subject>(yearId, 'subjects', need('subjects'));
  const rooms = useCatalog<Room>(yearId, 'rooms', need('rooms'));
  const classes = useCatalog<SchoolClass>(yearId, 'classes', need('classes'));
  const all = { departments, teachers, subjects, rooms, classes };
  const loading = def.refs.some((name) => all[name].isPending);
  return {
    refs: {
      departments: departments.data ?? [],
      teachers: teachers.data ?? [],
      subjects: subjects.data ?? [],
      rooms: rooms.data ?? [],
      classes: classes.data ?? [],
    },
    loading,
  };
}

function display(def: EntityDef, field: FieldDef, row: Row, refs: Refs): string {
  const custom = def.cell?.(field.key, row, refs);
  if (custom !== undefined && custom !== null) return custom;
  const value = row[field.key];
  if (field.type === 'bool') return value ? '✓' : '';
  if (value === null || value === undefined) return '';
  if (field.type === 'select' && field.options) {
    return field.options(refs).find((o) => o.value === String(value))?.label ?? String(value);
  }
  return String(value);
}

function EntityPage({ def }: { def: EntityDef }) {
  const { me, yearId } = useCatalogContext();
  const canWrite = can(me, PERM.catalogWrite);
  const list = useCatalog<Row>(yearId, def.path);
  const { refs, loading: refsLoading } = useRefs(yearId, def);
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState<Row | 'new' | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const tableFields = useMemo(() => def.fields.filter((f) => !f.hideInTable), [def]);

  const rows = useMemo(() => {
    const items = [...(list.data ?? [])].sort((a, b) => def.sort(a, b, refs));
    const term = search.trim().toLowerCase();
    if (!term) return items;
    return items.filter((row) =>
      tableFields.some((f) => display(def, f, row, refs).toLowerCase().includes(term)),
    );
  }, [list.data, search, refs, def, tableFields]);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['catalog', yearId] });
    void queryClient.invalidateQueries({ queryKey: ['assignment-warnings', yearId] });
  };

  const remove = useMutation({
    mutationFn: (row: Row) => api.delete(`/api/school-years/${yearId}/${def.path}/${row.id}`),
    onSuccess: () => {
      setNotice(`Đã xóa ${def.singular}.`);
      refresh();
    },
    onError: (error) => setPageError(errorMessage(error)),
  });

  if (!yearId) {
    return (
      <Alert tone="warning" title="Chưa có năm học">
        Hãy tạo năm học ở mục “Năm học” trước.
      </Alert>
    );
  }

  const confirmDelete = (row: Row) => {
    const label = tableFields
      .slice(0, 2)
      .map((f) => display(def, f, row, refs))
      .filter(Boolean)
      .join(' – ');
    if (window.confirm(`Xóa ${def.singular} “${label}”?`)) {
      setPageError(null);
      setNotice(null);
      remove.mutate(row);
    }
  };

  return (
    <div>
      {def.note && <p className="mb-3 text-sm text-slate-600">{def.note}</p>}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <input
          type="search"
          className={`${inputClass} max-w-xs py-2`}
          placeholder="Tìm…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label={`Tìm ${def.singular}`}
        />
        <span className="text-sm text-slate-500">
          {rows.length}
          {search && list.data ? `/${list.data.length}` : ''} dòng
        </span>
        {canWrite && (
          <Button
            className="ml-auto"
            onClick={() => {
              setNotice(null);
              setEditing('new');
            }}
          >
            + Thêm {def.singular}
          </Button>
        )}
      </div>
      {pageError && (
        <Alert tone="error" className="mb-3">
          {pageError}
        </Alert>
      )}
      {notice && (
        <Alert tone="success" className="mb-3">
          {notice}
        </Alert>
      )}

      {list.isPending || refsLoading ? (
        <Spinner />
      ) : list.isError ? (
        <Alert tone="error">{errorMessage(list.error)}</Alert>
      ) : rows.length === 0 ? (
        <EmptyState>
          {search
            ? 'Không có dòng nào khớp.'
            : `Chưa có ${def.singular} nào. Có thể nhập nhanh từ Excel.`}
        </EmptyState>
      ) : (
        <Card className="overflow-x-auto p-0 sm:p-0">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs text-slate-600 uppercase">
              <tr>
                {tableFields.map((f) => (
                  <th key={f.key} className="px-3 py-2 font-semibold whitespace-nowrap">
                    {f.label}
                  </th>
                ))}
                {def.extraColumns?.map((c) => (
                  <th key={c.key} className="px-3 py-2 font-semibold whitespace-nowrap">
                    {c.label}
                  </th>
                ))}
                {def.rowWarning && <th className="px-3 py-2 font-semibold">Ghi chú</th>}
                {canWrite && <th className="px-3 py-2" />}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((row) => {
                const warning = def.rowWarning?.(row);
                return (
                  <tr key={row.id} className="hover:bg-slate-50">
                    {tableFields.map((f) => (
                      <td key={f.key} className="px-3 py-2">
                        {display(def, f, row, refs)}
                      </td>
                    ))}
                    {def.extraColumns?.map((c) => (
                      <td key={c.key} className="px-3 py-2 whitespace-nowrap">
                        {c.value(row, refs)}
                      </td>
                    ))}
                    {def.rowWarning && (
                      <td className="px-3 py-2 text-amber-700">{warning ? `⚠ ${warning}` : ''}</td>
                    )}
                    {canWrite && (
                      <td className="px-3 py-1 text-right whitespace-nowrap">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setNotice(null);
                            setEditing(row);
                          }}
                        >
                          Sửa
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-red-700 hover:bg-red-50"
                          onClick={() => confirmDelete(row)}
                          disabled={remove.isPending}
                        >
                          Xóa
                        </Button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}

      {editing !== null && (
        <EntityForm
          def={def}
          refs={refs}
          yearId={yearId}
          row={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(created) => {
            setEditing(null);
            setNotice(created ? `Đã thêm ${def.singular}.` : 'Đã lưu thay đổi.');
            refresh();
          }}
        />
      )}
    </div>
  );
}

function initialValues(def: EntityDef, row: Row | null): FormValues {
  const values: FormValues = {};
  for (const field of def.fields) {
    const raw = row ? row[field.key] : undefined;
    if (field.type === 'bool') {
      values[field.key] = row ? Boolean(raw) : Boolean(field.defaultValue);
    } else if (raw === null || raw === undefined) {
      values[field.key] = row ? '' : String(field.defaultValue ?? '');
    } else if (field.type === 'time') {
      values[field.key] = String(raw).slice(0, 5);
    } else {
      values[field.key] = String(raw);
    }
  }
  return values;
}

function toBody(def: EntityDef, values: FormValues): Record<string, unknown> {
  const body: Record<string, unknown> = {};
  for (const field of def.fields) {
    const value = values[field.key];
    if (field.type === 'bool') {
      body[field.key] = Boolean(value);
      continue;
    }
    const text = String(value ?? '').trim();
    if (text === '') {
      body[field.key] = null;
    } else if (field.type === 'number' || (field.type === 'select' && field.key.endsWith('_id'))) {
      body[field.key] = Number(text);
    } else {
      body[field.key] = text;
    }
  }
  return body;
}

function EntityForm({
  def,
  refs,
  yearId,
  row,
  onClose,
  onSaved,
}: {
  def: EntityDef;
  refs: Refs;
  yearId: number;
  row: Row | null;
  onClose: () => void;
  onSaved: (created: boolean) => void;
}) {
  const [values, setValues] = useState<FormValues>(() => initialValues(def, row));
  const save = useMutation({
    mutationFn: () => {
      const base = `/api/school-years/${yearId}/${def.path}`;
      const body = toBody(def, values);
      return row ? api.put(`${base}/${row.id}`, body) : api.post(base, body);
    },
    onSuccess: () => onSaved(row === null),
  });

  const set = (key: string, value: string | boolean) =>
    setValues((current) => ({ ...current, [key]: value }));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <Modal open title={row ? `Sửa ${def.singular}` : `Thêm ${def.singular}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
        <div className="grid gap-3 sm:grid-cols-2">
          {def.fields.map((field) =>
            field.type === 'bool' ? (
              <label key={field.key} className="flex items-center gap-2 self-end py-2 text-sm">
                <input
                  type="checkbox"
                  className="h-5 w-5"
                  checked={Boolean(values[field.key])}
                  onChange={(e) => set(field.key, e.target.checked)}
                />
                {field.label}
              </label>
            ) : (
              <Field
                key={field.key}
                label={`${field.label}${field.required ? ' *' : ''}`}
                hint={field.hint}
              >
                {field.type === 'select' ? (
                  <select
                    className={inputClass}
                    value={String(values[field.key] ?? '')}
                    onChange={(e) => set(field.key, e.target.value)}
                    required={field.required}
                  >
                    {(!field.required || values[field.key] === '') && (
                      <option value="">{field.emptyLabel ?? '— Chọn —'}</option>
                    )}
                    {field.options?.(refs).map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    className={inputClass}
                    type={
                      field.type === 'number' ? 'number' : field.type === 'time' ? 'time' : 'text'
                    }
                    inputMode={field.type === 'number' ? 'numeric' : undefined}
                    min={field.min}
                    max={field.max}
                    value={String(values[field.key] ?? '')}
                    onChange={(e) => set(field.key, e.target.value)}
                    required={field.required}
                  />
                )}
              </Field>
            ),
          )}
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

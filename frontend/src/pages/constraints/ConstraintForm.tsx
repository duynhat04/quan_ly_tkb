/**
 * Thêm / sửa một điều kiện: chọn loại, phạm vi, thời gian, tham số, mức, hiệu lực, lý do.
 * Không phải gõ công thức: mọi trường đều chọn; câu tiếng Việt hiện ngay bên dưới để kiểm tra.
 */
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { api, errorMessage } from '../../api/client.ts';
import type {
  ConstraintInput,
  ConstraintItem,
  ConstraintType,
  DescribeResult,
  ScopeSpec,
  Strength,
  TimeSpec,
} from '../../api/types.ts';
import { ParamsForm, ScopePicker, TimePicker } from '../../components/pickers.tsx';
import { cleanScope, cleanTime } from '../../lib/spec.ts';
import { Alert, Button, Field, Modal, inputClass } from '../../components/ui.tsx';
import { formatDate, parseDateInput } from '../../lib/datetime.ts';
import { DEFAULT_WEIGHTS, STRENGTH_LABELS, VALIDITY_LABELS } from '../../lib/labels.ts';
import { useDebounced } from '../../lib/useDebounced.ts';

function defaults(type: ConstraintType | undefined): Record<string, unknown> {
  const result: Record<string, unknown> = {};
  for (const [name, prop] of Object.entries(type?.params_schema.properties ?? {})) {
    if (prop.default !== undefined) result[name] = prop.default;
  }
  return result;
}

export function ConstraintForm({
  yearId,
  setId,
  types,
  item,
  canLock,
  proposal,
  onClose,
  onSaved,
}: {
  yearId: number;
  setId: number;
  types: ConstraintType[];
  item?: ConstraintItem;
  canLock: boolean;
  /** Tổ trưởng đề xuất: chờ PHT duyệt */
  proposal: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [typeCode, setTypeCode] = useState(item?.type_code ?? 'forbid_slots');
  const type = types.find((t) => t.code === typeCode);
  const [scope, setScope] = useState<ScopeSpec>(item?.scope ?? {});
  const [time, setTime] = useState<TimeSpec>(item?.time ?? {});
  const [params, setParams] = useState<Record<string, unknown>>(item?.params ?? defaults(type));
  const [strength, setStrength] = useState<Strength>(item?.strength ?? 'required');
  const [weight, setWeight] = useState(item?.weight ? String(item.weight) : '');
  const [validKind, setValidKind] = useState<ConstraintInput['valid_kind']>(
    item?.valid_kind ?? 'year',
  );
  const [validFrom, setValidFrom] = useState(formatDate(item?.valid_from));
  const [validTo, setValidTo] = useState(formatDate(item?.valid_to));
  const [reason, setReason] = useState(item?.reason ?? '');
  const [visibility, setVisibility] = useState<'all' | 'managers'>(
    item?.reason_visibility ?? 'all',
  );
  const [enabled, setEnabled] = useState(item?.is_enabled ?? true);
  const [locked, setLocked] = useState(item?.is_locked ?? false);

  const changeType = (code: string) => {
    const next = types.find((t) => t.code === code);
    setTypeCode(code);
    setParams(defaults(next));
    if (next?.time_mode === 'none') setTime({});
    if (next) {
      setScope((current) =>
        cleanScope(
          Object.fromEntries(
            Object.entries(current).filter(([k]) => next.scope_kinds.includes(k as never)),
          ),
        ),
      );
      if (!next.strengths.includes(strength)) setStrength(next.strengths[0]);
    }
  };

  const body: ConstraintInput = {
    type_code: typeCode,
    scope: cleanScope(scope),
    time: type?.time_mode === 'none' ? {} : cleanTime(time),
    params: Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined)),
    strength,
    weight: strength === 'required' ? null : Number(weight) || null,
    valid_kind: validKind,
    valid_from: validKind === 'range' ? parseDateInput(validFrom) : null,
    valid_to: validKind === 'range' ? parseDateInput(validTo) : null,
    reason: reason.trim() || null,
    reason_visibility: visibility,
    is_enabled: enabled,
    is_locked: locked,
  };
  const preview = useDebounced(body, 350);
  const described = useQuery({
    queryKey: ['constraint-describe', yearId, setId, preview],
    queryFn: () =>
      api.post<DescribeResult>(`/api/school-years/${yearId}/constraints/describe`, {
        ...preview,
        set_id: setId,
      }),
    staleTime: 60_000,
  });

  const save = useMutation({
    mutationFn: () =>
      item
        ? api.put(`/api/constraints/${item.id}`, body as unknown as Record<string, unknown>)
        : api.post(
            `/api/constraint-sets/${setId}/constraints`,
            body as unknown as Record<string, unknown>,
          ),
    onSuccess: onSaved,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  const serverErrors = (save.error as { data?: { errors?: string[] } } | null)?.data?.errors;

  return (
    <Modal open wide title={item ? 'Sửa điều kiện' : 'Thêm điều kiện'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Loại điều kiện">
          <select
            className={inputClass}
            value={typeCode}
            disabled={Boolean(item)}
            onChange={(e) => changeType(e.target.value)}
          >
            {types.map((t) => (
              <option key={t.code} value={t.code}>
                {t.name}
              </option>
            ))}
          </select>
        </Field>
        {type && (
          <p className="-mt-2 text-sm text-slate-600">
            {type.description}
            {type.example && <span className="block text-slate-500">Ví dụ: {type.example}</span>}
          </p>
        )}

        {type && type.scope_kinds.length > 0 && (
          <section>
            <h3 className="mb-1 text-sm font-semibold">Áp dụng cho</h3>
            <ScopePicker
              key={typeCode}
              yearId={yearId}
              kinds={type.scope_kinds}
              value={scope}
              onChange={setScope}
              emptyText={
                proposal
                  ? 'Tổ trưởng chọn tổ mình hoặc GV trong tổ.'
                  : 'Khác loại thì hiểu là "và" (vd môn GDTC và cấp THCS); không chọn gì = toàn trường.'
              }
            />
          </section>
        )}

        {type && type.time_mode !== 'none' && (
          <section>
            <h3 className="mb-1 text-sm font-semibold">
              Thời gian{type.time_mode === 'required' ? ' *' : ''}
            </h3>
            <TimePicker
              value={time}
              onChange={setTime}
              emptyText={
                type.time_mode === 'required'
                  ? 'Phải chọn ít nhất thứ, buổi, tiết hoặc giờ.'
                  : 'Không chọn gì = mọi tiết.'
              }
            />
          </section>
        )}

        {type && Object.keys(type.params_schema.properties ?? {}).length > 0 && (
          <section>
            <h3 className="mb-1 text-sm font-semibold">Tham số</h3>
            <ParamsForm
              properties={type.params_schema.properties ?? {}}
              value={params}
              onChange={setParams}
            />
          </section>
        )}

        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Mức">
            <select
              className={inputClass}
              value={strength}
              onChange={(e) => setStrength(e.target.value as Strength)}
            >
              {(type?.strengths ?? []).map((s) => (
                <option key={s} value={s}>
                  {STRENGTH_LABELS[s]}
                </option>
              ))}
            </select>
          </Field>
          {strength !== 'required' && (
            <Field label="Trọng số" hint="1–1000, càng lớn càng được ưu tiên">
              <input
                type="number"
                className={inputClass}
                min={1}
                max={1000}
                value={weight}
                placeholder={String(DEFAULT_WEIGHTS[strength])}
                onChange={(e) => setWeight(e.target.value)}
              />
            </Field>
          )}
          <Field label="Hiệu lực">
            <select
              className={inputClass}
              value={validKind}
              onChange={(e) => setValidKind(e.target.value as ConstraintInput['valid_kind'])}
            >
              {Object.entries(VALIDITY_LABELS).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        {validKind === 'range' && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Từ ngày" hint="dd/mm/yyyy">
              <input
                className={inputClass}
                inputMode="numeric"
                value={validFrom}
                onChange={(e) => setValidFrom(e.target.value)}
              />
            </Field>
            <Field label="Đến ngày" hint="dd/mm/yyyy">
              <input
                className={inputClass}
                inputMode="numeric"
                value={validTo}
                onChange={(e) => setValidTo(e.target.value)}
              />
            </Field>
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
          <Field label="Lý do">
            <input
              className={inputClass}
              value={reason}
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
            />
          </Field>
          <Field label="Ai xem lý do">
            <select
              className={inputClass}
              value={visibility}
              onChange={(e) => setVisibility(e.target.value as 'all' | 'managers')}
            >
              <option value="all">Mọi người</option>
              <option value="managers">Chỉ PHT, HT</option>
            </select>
          </Field>
        </div>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="h-4 w-4"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            Bật điều kiện
          </label>
          {canLock && (
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                className="h-4 w-4"
                checked={locked}
                onChange={(e) => setLocked(e.target.checked)}
              />
              Khóa (quy định của Bộ – chỉ HT, Quản trị sửa)
            </label>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm">
          {described.data?.text ? (
            <p>
              <span className="text-slate-500">Điều kiện: </span>
              <span className="font-medium">{described.data.text}</span>
            </p>
          ) : (
            <p className="text-slate-500">Chọn đủ thông tin để xem câu mô tả.</p>
          )}
          {(described.data?.errors ?? []).map((e) => (
            <p key={e} className="text-red-700">
              ✗ {e}
            </p>
          ))}
        </div>

        {save.isError && (
          <Alert tone="error">
            {errorMessage(save.error)}
            {serverErrors && serverErrors.length > 1 && (
              <ul className="mt-1 list-disc pl-5">
                {serverErrors.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            )}
          </Alert>
        )}
        {proposal && (
          <p className="text-xs text-slate-500">
            Đề xuất của Tổ trưởng có hiệu lực sau khi Phó Hiệu trưởng duyệt.
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? 'Đang lưu…' : proposal && !item ? 'Gửi đề xuất' : 'Lưu'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

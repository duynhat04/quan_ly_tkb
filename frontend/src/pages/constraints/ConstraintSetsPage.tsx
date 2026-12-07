/** Danh sách bộ điều kiện xếp TKB của năm học: tạo bộ trống, tạo bộ mẫu, sao chép, xóa. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import { PERM, can, useMe, useSchoolYears } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type { ConstraintSetDetail, ConstraintSetSummary } from '../../api/types.ts';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { formatDateTimeShort } from '../../lib/datetime.ts';
import { levelLabel } from '../../lib/labels.ts';

export default function ConstraintSetsPage() {
  const { data: me } = useMe();
  const yearId = me?.school_year?.id;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const canWrite = can(me, PERM.constraintsWrite);
  const [creating, setCreating] = useState(false);
  const [copying, setCopying] = useState<ConstraintSetSummary | null>(null);

  const sets = useQuery({
    queryKey: ['constraint-sets', yearId],
    queryFn: () => api.get<ConstraintSetSummary[]>(`/api/school-years/${yearId}/constraint-sets`),
    enabled: Boolean(yearId),
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['constraint-sets'] });
  const template = useMutation({
    mutationFn: () =>
      api.post<ConstraintSetDetail>(`/api/school-years/${yearId}/constraint-sets/template`),
    onSuccess: (created) => {
      refresh();
      navigate(`/dieu-kien/${created.id}`);
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/api/constraint-sets/${id}`),
    onSuccess: refresh,
  });

  if (!me) return null;
  if (!yearId) return <Alert tone="warning">Chưa có năm học hiện hành.</Alert>;
  const hasTemplate = sets.data?.some((s) => s.name === 'Mẫu theo quy định');

  return (
    <div>
      <PageHeader
        title="Bộ điều kiện xếp TKB"
        subtitle="Mỗi lần xếp TKB chọn một bộ. Bộ xếp không tự đặt điều kiện nào: mọi điều kiện đều nằm ở đây."
        actions={
          canWrite && (
            <>
              {!hasTemplate && (
                <Button
                  variant="secondary"
                  disabled={template.isPending}
                  onClick={() => template.mutate()}
                >
                  {template.isPending ? 'Đang tạo…' : 'Tạo bộ “Mẫu theo quy định”'}
                </Button>
              )}
              <Button onClick={() => setCreating(true)}>+ Bộ mới</Button>
            </>
          )
        }
      />
      {(template.isError || remove.isError) && (
        <Alert tone="error" className="mb-3">
          {errorMessage(template.error ?? remove.error)}
        </Alert>
      )}
      {sets.isPending ? (
        <Spinner />
      ) : sets.isError ? (
        <Alert tone="error">{errorMessage(sets.error)}</Alert>
      ) : sets.data.length === 0 ? (
        <EmptyState>
          Chưa có bộ điều kiện nào.
          {canWrite && ' Bấm “Tạo bộ Mẫu theo quy định” để bắt đầu từ bộ mẫu theo quy định của Bộ.'}
        </EmptyState>
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {sets.data.map((s) => (
            <Card key={s.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <Link
                    to={`/dieu-kien/${s.id}`}
                    className="text-lg font-semibold text-blue-800 hover:underline"
                  >
                    {s.name}
                  </Link>
                  <p className="text-sm text-slate-600">
                    {levelLabel(s.school_level)} · {s.enabled_count}/{s.constraint_count} điều kiện
                    đang bật
                  </p>
                </div>
                <div className="flex flex-col items-end gap-1">
                  {s.is_template && <Badge tone="blue">Bộ mẫu</Badge>}
                  {s.pending_count > 0 && (
                    <Badge tone="amber">{s.pending_count} đề xuất chờ duyệt</Badge>
                  )}
                </div>
              </div>
              {s.description && (
                <p className="mt-2 text-sm whitespace-pre-line text-slate-700">{s.description}</p>
              )}
              <p className="mt-2 text-xs text-slate-500">
                Cập nhật {formatDateTimeShort(s.updated_at)}
                {s.include_availability && ' · Tự lấy lịch bận GV đã duyệt'}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => navigate(`/dieu-kien/${s.id}`)}
                >
                  Mở
                </Button>
                {canWrite && (
                  <Button size="sm" variant="ghost" onClick={() => setCopying(s)}>
                    Sao chép
                  </Button>
                )}
                {s.can_edit && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      if (window.confirm(`Xóa bộ “${s.name}” cùng mọi điều kiện trong bộ?`)) {
                        remove.mutate(s.id);
                      }
                    }}
                  >
                    Xóa
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
      {creating && (
        <CreateSet
          yearId={yearId}
          onClose={() => setCreating(false)}
          onCreated={(created) => {
            setCreating(false);
            refresh();
            navigate(`/dieu-kien/${created.id}`);
          }}
        />
      )}
      {copying && (
        <CopySet
          source={copying}
          onClose={() => setCopying(null)}
          onCopied={(created) => {
            setCopying(null);
            refresh();
            navigate(`/dieu-kien/${created.id}`);
          }}
        />
      )}
    </div>
  );
}

function CreateSet({
  yearId,
  onClose,
  onCreated,
}: {
  yearId: number;
  onClose: () => void;
  onCreated: (created: ConstraintSetDetail) => void;
}) {
  const [name, setName] = useState('');
  const [level, setLevel] = useState('');
  const [description, setDescription] = useState('');
  const [includeAvailability, setIncludeAvailability] = useState(true);
  const create = useMutation({
    mutationFn: () =>
      api.post<ConstraintSetDetail>(`/api/school-years/${yearId}/constraint-sets`, {
        name: name.trim(),
        school_level: level || null,
        description: description.trim() || null,
        include_availability: includeAvailability,
      }),
    onSuccess: onCreated,
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    create.mutate();
  };
  return (
    <Modal open title="Tạo bộ điều kiện" onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        <Field label="Tên bộ *">
          <input
            className={inputClass}
            value={name}
            required
            maxLength={150}
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field label="Áp dụng cho" hint="Cả trường: xếp chung Tiểu học và THCS trong một lần.">
          <select className={inputClass} value={level} onChange={(e) => setLevel(e.target.value)}>
            <option value="">Cả trường</option>
            <option value="primary">Tiểu học</option>
            <option value="secondary">THCS</option>
          </select>
        </Field>
        <Field label="Mô tả">
          <textarea
            className={inputClass}
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="h-4 w-4"
            checked={includeAvailability}
            onChange={(e) => setIncludeAvailability(e.target.checked)}
          />
          Tự lấy lịch bận, nguyện vọng GV đã duyệt vào bộ
        </label>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={create.isPending}>
            Tạo
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function CopySet({
  source,
  onClose,
  onCopied,
}: {
  source: ConstraintSetSummary;
  onClose: () => void;
  onCopied: (created: ConstraintSetDetail) => void;
}) {
  const years = useSchoolYears();
  const [name, setName] = useState(`${source.name} (bản sao)`);
  const [yearId, setYearId] = useState(String(source.school_year_id));
  const copy = useMutation({
    mutationFn: () =>
      api.post<ConstraintSetDetail>(`/api/constraint-sets/${source.id}/copy`, {
        name: name.trim(),
        school_year_id: Number(yearId),
      }),
    onSuccess: onCopied,
  });
  return (
    <Modal open title={`Sao chép “${source.name}”`} onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          copy.mutate();
        }}
        className="space-y-3"
      >
        {copy.isError && <Alert tone="error">{errorMessage(copy.error)}</Alert>}
        <Field label="Tên bộ mới *">
          <input
            className={inputClass}
            value={name}
            required
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field
          label="Sang năm học"
          hint="Sang năm khác: GV, lớp, môn… được đổi theo mã; mục không còn thì điều kiện bị tắt để xem lại."
        >
          <select className={inputClass} value={yearId} onChange={(e) => setYearId(e.target.value)}>
            {(years.data ?? []).map((y) => (
              <option key={y.id} value={y.id}>
                {y.name}
              </option>
            ))}
          </select>
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={copy.isPending}>
            Sao chép
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/** Một TKB gốc (nhóm TH + THCS): PHT sửa bản nháp (kéo-thả, khóa ô, ô đỏ/vàng), mời Tổ trưởng
 * góp ý, trình duyệt; Tổ trưởng xem và góp ý; HT duyệt và ban hành hoặc trả lại kèm lý do. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { PERM, can, useMe } from '../../api/auth.ts';
import { api, errorMessage } from '../../api/client.ts';
import type {
  ConstraintSetSummary,
  MoveResult,
  PlacedEntry,
  TimetableCheck,
  TimetableEditor,
  Violation,
} from '../../api/types.ts';
import { EditorGrid } from '../../components/EditorGrid.tsx';
import { GridPicker } from '../../components/SolverGrid.tsx';
import {
  Alert,
  Badge,
  Button,
  Card,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDate, formatDateTimeShort } from '../../lib/datetime.ts';
import { cellKey, cellText, type CellRef, type GridTarget } from '../../lib/gridModel.ts';
import { LEVEL_SHORT, TIMETABLE_STATUS_TONE } from '../../lib/labels.ts';
import { buildMarks, diffViolations, type ViolationLine } from '../../lib/violations.ts';
import { CheckPanel, CommentsPanel, HistoryPanel } from './EditorPanels.tsx';
import {
  ApproveDialog,
  CopyDialog,
  NoteDialog,
  ReturnDialog,
  type PublishInput,
} from './WorkflowDialogs.tsx';

type Json = Record<string, unknown>;
type Dialog = 'review' | 'submit' | 'approve' | 'return' | 'copy' | null;

interface Feedback {
  text: string;
  added: ViolationLine[];
  removed: ViolationLine[];
  undo: MoveResult['undo'] | null;
}

function toPlaced(editor: TimetableEditor): PlacedEntry[] {
  return editor.entries.map((e) => ({
    id: e.id,
    class_id: e.class_id,
    subject_id: e.subject_id,
    teacher_id: e.teacher_id,
    room_id: e.room_id,
    day: e.day,
    period_id: e.period_id,
    locked: e.is_locked,
  }));
}

function LineList({ lines, tone }: { lines: ViolationLine[]; tone: 'red' | 'amber' | 'green' }) {
  return (
    <ul className="mt-1 space-y-0.5">
      {lines.slice(0, 5).map((l, i) => (
        <li key={i} className="flex items-start gap-2">
          <span className="shrink-0">
            <Badge tone={tone}>{l.severity === 'hard' ? 'Bắt buộc' : 'Ưu tiên'}</Badge>
          </span>
          <span className="min-w-0">{l.violation.message}</span>
        </li>
      ))}
      {lines.length > 5 && <li className="text-xs">… và {lines.length - 5} vi phạm khác</li>}
    </ul>
  );
}

export default function TimetableEditorPage() {
  const groupId = Number(useParams().groupId);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const key = ['timetable-editor', groupId];
  const editor = useQuery({
    queryKey: key,
    queryFn: () => api.get<TimetableEditor>(`/api/timetable-groups/${groupId}/editor`),
  });
  const yearId = editor.data?.school_year_id;
  const canSolve = can(me, PERM.timetableSolve);
  const sets = useQuery({
    queryKey: ['constraint-sets', yearId],
    queryFn: () => api.get<ConstraintSetSummary[]>(`/api/school-years/${yearId}/constraint-sets`),
    enabled: Boolean(yearId) && canSolve,
  });

  const [target, setTarget] = useState<GridTarget | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [moveMode, setMoveMode] = useState(false);
  const [focus, setFocus] = useState<Set<string>>(new Set());
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: key });
    void queryClient.invalidateQueries({ queryKey: ['timetable-reviews'] });
    void queryClient.invalidateQueries({ queryKey: ['timetable-groups'] });
  };

  const entries = useMemo(() => (editor.data ? toPlaced(editor.data) : []), [editor.data]);
  const marks = useMemo(() => buildMarks(editor.data?.check), [editor.data?.check]);
  const commented = useMemo(
    () =>
      new Set(
        (editor.data?.comments ?? [])
          .filter((c) => !c.resolved_at && c.class_id && c.day && c.period_id)
          .map((c) => cellKey(c.class_id, c.day!, c.period_id!)),
      ),
    [editor.data?.comments],
  );

  // ----- Đổi ô -----
  const move = useMutation({
    mutationFn: (body: { entry_id: number; day: number; period_id: number; text: string }) =>
      api.post<MoveResult>(`/api/timetable-groups/${groupId}/moves`, {
        entry_id: body.entry_id,
        day: body.day,
        period_id: body.period_id,
      }),
    onSuccess: (result, body) => {
      const before = queryClient.getQueryData<TimetableEditor>(key)?.check;
      queryClient.setQueryData<TimetableEditor>(key, (old) =>
        old ? { ...old, entries: result.entries, check: result.check } : old,
      );
      const diff = diffViolations(before, result.check);
      const isUndo = body.text === 'undo';
      setFeedback({
        text: isUndo ? 'Đã hoàn tác.' : body.text + (result.swapped ? ' (đổi chỗ hai tiết)' : '.'),
        ...diff,
        undo: isUndo ? null : result.undo,
      });
      setFocus(
        new Set([
          cellKey(result.moved_to.class_id, result.moved_to.day, result.moved_to.period_id),
        ]),
      );
      setSelectedId(null);
      setMoveMode(false);
    },
    onError: (error) =>
      setFeedback({ text: errorMessage(error), added: [], removed: [], undo: null }),
  });

  const describeMove = (entry: PlacedEntry, day: number, periodId: number): string => {
    const g = editor.data!;
    const subject = g.lookup.subjects.find((s) => s.id === entry.subject_id);
    return `Đã chuyển ${cellText(g.lookup, entry).split(' · ')[0]} – ${
      subject?.short_name || subject?.name
    } sang ${cellText(g.lookup, { class_id: entry.class_id, day, period_id: periodId })
      .split(' · ')
      .slice(1)
      .join(', ')}`;
  };

  const onMove = (entry: PlacedEntry, day: number, periodId: number) => {
    if (entry.id == null || move.isPending) return;
    move.mutate({
      entry_id: entry.id,
      day,
      period_id: periodId,
      text: describeMove(entry, day, periodId),
    });
  };

  // ----- Khóa ô -----
  const locks = useMutation({
    mutationFn: (body: { entry_ids: number[]; locked: boolean }) =>
      api.post(`/api/timetable-groups/${groupId}/locks`, body),
    onSuccess: refresh,
  });

  // ----- Bộ điều kiện -----
  const changeSet = useMutation({
    mutationFn: (setId: number) =>
      api.put<TimetableEditor>(`/api/timetable-groups/${groupId}/constraint-set`, {
        set_id: setId,
      }),
    onSuccess: (data) => queryClient.setQueryData(key, data),
  });

  // ----- Quy trình -----
  const workflow = useMutation({
    mutationFn: ({ path, body }: { path: string; body: Json }) =>
      api.post<unknown>(`/api/timetable-groups/${groupId}/${path}`, body),
    onSuccess: (data, vars) => {
      if (vars.path === 'request-review') {
        const n = (data as { notified: number }).notified;
        setFeedback({
          text:
            n > 0
              ? `Đã mời ${n} Tổ trưởng góp ý (họ nhận thông báo trong app).`
              : 'Đã mở bản nháp cho Tổ trưởng góp ý, nhưng chưa có Tổ trưởng nào của cấp này có tài khoản.',
          added: [],
          removed: [],
          undo: null,
        });
      }
      setDialog(null);
      refresh();
    },
  });
  const copy = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Json }) =>
      api.post<{ group_id: number }>(`/api/timetables/${id}/copy-to-draft`, body),
    onSuccess: (data) => {
      setDialog(null);
      refresh();
      navigate(`/ban-nhap/${data.group_id}`);
    },
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`/api/timetable-groups/${groupId}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['timetable-groups'] });
      void queryClient.invalidateQueries({ queryKey: ['timetable-reviews'] });
      navigate('/xep-tkb');
    },
  });

  // ----- Góp ý -----
  const comment = useMutation({
    mutationFn: (body: { body: string; cell: CellRef | null }) =>
      api.post(`/api/timetable-groups/${groupId}/comments`, {
        body: body.body,
        ...(body.cell ?? {}),
      }),
    onSuccess: refresh,
  });
  const resolve = useMutation({
    mutationFn: ({ id, resolved }: { id: number; resolved: boolean }) =>
      api.post(`/api/timetable-comments/${id}/resolve`, { resolved }),
    onSuccess: refresh,
  });

  if (editor.isPending) return <Spinner />;
  if (editor.isError) return <Alert tone="error">{errorMessage(editor.error)}</Alert>;
  const g = editor.data;
  const firstClass = g.lookup.classes.find((c) => entries.some((e) => e.class_id === c.id));
  const current: GridTarget = target ?? { kind: 'class', id: firstClass?.id ?? 0 };
  const ownerKey =
    current.kind === 'class' ? 'class_id' : current.kind === 'teacher' ? 'teacher_id' : 'room_id';
  const visible = entries.filter((e) => e[ownerKey] === current.id);
  const selected = entries.find((e) => e.id === selectedId) ?? null;
  const check: TimetableCheck | null = g.check;
  const tone = TIMETABLE_STATUS_TONE[g.status];
  const levelsText = g.levels.map((l) => LEVEL_SHORT[l]).join(' + ');

  const jumpTo = (cells: CellRef[], v?: Violation) => {
    if (cells.length === 0) return;
    const classes = new Set(cells.map((c) => c.class_id));
    const known = (id: number | null, list: { id: number }[]) =>
      id != null && list.some((x) => x.id === id);
    if (classes.size === 1 && known(cells[0].class_id, g.lookup.classes)) {
      setTarget({ kind: 'class', id: cells[0].class_id });
    } else if (v?.teacher_id && known(v.teacher_id, g.lookup.teachers)) {
      setTarget({ kind: 'teacher', id: v.teacher_id });
    } else if (v?.room_id && known(v.room_id, g.lookup.rooms)) {
      setTarget({ kind: 'room', id: v.room_id });
    } else if (known(cells[0].class_id, g.lookup.classes)) {
      setTarget({ kind: 'class', id: cells[0].class_id });
    }
    setFocus(new Set(cells.map((c) => cellKey(c.class_id, c.day, c.period_id))));
  };

  const resolveUrl = () => {
    const params = new URLSearchParams({ 'ban-nhap': String(groupId), cap: g.levels.join(',') });
    if (g.constraint_set_id) params.set('bo', String(g.constraint_set_id));
    params.set('ngay', g.timetables[0].effective_from);
    return `/xep-tkb?${params.toString()}`;
  };

  const openDialog = (next: Dialog) => {
    workflow.reset();
    copy.reset();
    setDialog(next);
  };

  const workflowError = workflow.isError && dialog !== null ? errorMessage(workflow.error) : null;
  const submitBlocked = !check
    ? 'Chưa chọn bộ điều kiện để kiểm tra bản nháp.'
    : !check.hard_ok
      ? `Còn ${check.hard_violations} vi phạm điều kiện bắt buộc (ô đỏ). Sửa hết rồi mới trình được.`
      : null;

  return (
    <div className="space-y-4">
      <PageHeader
        title={`TKB ${levelsText} · ${g.timetables.map((t) => t.code).join(' + ')}`}
        subtitle={
          <>
            <Badge tone={tone}>{g.status_label}</Badge> · áp dụng từ{' '}
            {g.timetables.map((t) => formatDate(t.effective_from)).join(' / ')}
            {g.created_by_name && <> · tạo bởi {g.created_by_name}</>}
            {g.source_run_id && canSolve && (
              <>
                {' · từ '}
                <Link to={`/xep-tkb/${g.source_run_id}`} className="underline">
                  lượt xếp #{g.source_run_id}
                </Link>
              </>
            )}
          </>
        }
        actions={
          <Link
            to="/duyet-tkb"
            className="rounded-xl border border-slate-300 px-4 py-2 font-medium text-slate-700 hover:bg-slate-50"
          >
            ← Danh sách TKB
          </Link>
        }
      />

      {/* Trạng thái và việc cần làm */}
      {g.status === 'draft' && g.return_reason && (
        <Alert tone="warning" title="HT đã trả lại bản này">
          Lý do: {g.return_reason}
        </Alert>
      )}
      {g.status === 'pending' && (
        <Alert tone="info" title="Đang chờ Hiệu trưởng duyệt">
          {g.submitted_by_name} trình lúc {formatDateTimeShort(g.submitted_at)}. Bản này không sửa
          được cho tới khi HT duyệt hoặc trả lại.
        </Alert>
      )}
      {g.status === 'published' && (
        <Alert tone="success" title="Đã ban hành">
          {g.timetables
            .map(
              (t) =>
                `${t.code} (${LEVEL_SHORT[t.school_level]}) áp dụng từ ${formatDate(t.effective_from)}`,
            )
            .join('; ')}
          {g.timetables[0].approved_by_name && ` · duyệt bởi ${g.timetables[0].approved_by_name}`}.
          TKB đã ban hành không sửa được; muốn điều chỉnh, tạo bản nháp mới.
        </Alert>
      )}
      {g.status === 'expired' && (
        <Alert tone="warning" title="Hết hiệu lực">
          Hết hiệu lực từ {formatDateTimeShort(g.timetables[0].expired_at)}.
        </Alert>
      )}

      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="text-sm text-slate-700">
            <p>
              {g.entries.length} tiết ·{' '}
              {check ? (
                check.hard_ok ? (
                  <Badge tone="green">Đạt mọi điều kiện bắt buộc</Badge>
                ) : (
                  <Badge tone="red">{check.hard_violations} vi phạm bắt buộc</Badge>
                )
              ) : (
                <Badge>Chưa kiểm tra</Badge>
              )}{' '}
              {check && check.soft_violations > 0 && (
                <Badge tone="amber">{check.soft_violations} vi phạm ưu tiên</Badge>
              )}
            </p>
            {g.can.edit && sets.data ? (
              <label className="mt-2 flex flex-wrap items-center gap-2">
                <span>Kiểm tra theo bộ điều kiện:</span>
                <select
                  className={cx(inputClass, 'w-auto py-1.5')}
                  value={g.constraint_set_id ?? ''}
                  disabled={changeSet.isPending}
                  onChange={(e) => e.target.value && changeSet.mutate(Number(e.target.value))}
                >
                  {!g.constraint_set_id && <option value="">— Chọn bộ điều kiện —</option>}
                  {sets.data
                    .filter(
                      (s) =>
                        !s.school_level ||
                        (g.levels.length === 1 && s.school_level === g.levels[0]),
                    )
                    .map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                </select>
              </label>
            ) : (
              check && (
                <p className="mt-1 text-xs text-slate-500">
                  Kiểm tra theo bộ «{check.constraint_set_name}».
                </p>
              )
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {g.can.request_review && (
              <Button variant="secondary" onClick={() => openDialog('review')}>
                Mời Tổ trưởng góp ý
              </Button>
            )}
            {g.can.submit && <Button onClick={() => openDialog('submit')}>Trình duyệt</Button>}
            {g.can.approve && (
              <>
                <Button onClick={() => openDialog('approve')}>Duyệt và ban hành</Button>
                <Button variant="danger" onClick={() => openDialog('return')}>
                  Trả lại
                </Button>
              </>
            )}
            {g.can.copy_to_draft && (
              <Button onClick={() => openDialog('copy')}>Tạo bản nháp để điều chỉnh</Button>
            )}
          </div>
        </div>
        {g.can.edit && (
          <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
            {canSolve && (
              <Button variant="secondary" size="sm" onClick={() => navigate(resolveUrl())}>
                Xếp lại phần chưa khóa
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              disabled={remove.isPending}
              onClick={() => {
                if (window.confirm('Xóa bản nháp này? Không khôi phục được.')) remove.mutate();
              }}
            >
              Xóa bản nháp
            </Button>
          </div>
        )}
        {(changeSet.isError || remove.isError || locks.isError) && (
          <Alert tone="error" className="mt-3">
            {errorMessage(changeSet.error ?? remove.error ?? locks.error)}
          </Alert>
        )}
      </Card>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <GridPicker
            lookup={g.lookup}
            entries={entries}
            target={current}
            onChange={(t) => {
              setTarget(t);
              setMoveMode(false);
            }}
          />
          {g.can.edit && visible.length > 0 && (
            <div className="flex gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={locks.isPending}
                onClick={() => locks.mutate({ entry_ids: visible.map((e) => e.id!), locked: true })}
              >
                Khóa cả lưới này
              </Button>
              <Button
                variant="ghost"
                size="sm"
                disabled={locks.isPending}
                onClick={() =>
                  locks.mutate({ entry_ids: visible.map((e) => e.id!), locked: false })
                }
              >
                Mở cả lưới này
              </Button>
            </div>
          )}
        </div>

        {feedback && (
          <div
            role="status"
            className={cx(
              'mb-3 rounded-xl border px-4 py-3 text-sm',
              feedback.added.some((l) => l.severity === 'hard')
                ? 'border-red-300 bg-red-50 text-red-900'
                : feedback.added.length > 0
                  ? 'border-yellow-300 bg-yellow-50 text-yellow-900'
                  : 'border-green-200 bg-green-50 text-green-900',
            )}
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p className="font-semibold">{feedback.text}</p>
              <div className="flex gap-2">
                {feedback.undo && g.can.edit && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={move.isPending}
                    onClick={() => move.mutate({ ...feedback.undo!, text: 'undo' })}
                  >
                    Hoàn tác
                  </Button>
                )}
                <Button size="sm" variant="ghost" onClick={() => setFeedback(null)}>
                  Ẩn
                </Button>
              </div>
            </div>
            {feedback.added.length > 0 && (
              <div className="mt-2">
                <p className="font-medium">Phát sinh vi phạm:</p>
                <LineList
                  lines={feedback.added}
                  tone={feedback.added.some((l) => l.severity === 'hard') ? 'red' : 'amber'}
                />
              </div>
            )}
            {feedback.removed.length > 0 && (
              <div className="mt-2">
                <p className="font-medium">Đã hết vi phạm:</p>
                <LineList lines={feedback.removed} tone="green" />
              </div>
            )}
            {feedback.undo && feedback.added.length === 0 && feedback.removed.length === 0 && (
              <p className="mt-1">Không phát sinh vi phạm mới.</p>
            )}
          </div>
        )}

        {selected && (
          <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 text-sm">
            <span className="font-medium text-blue-900">
              Đang chọn: {cellText(g.lookup, selected)} –{' '}
              {g.lookup.subjects.find((s) => s.id === selected.subject_id)?.name}
              {selected.locked && ' 🔒'}
            </span>
            {moveMode ? (
              <>
                <span className="text-blue-800">Chạm ô muốn chuyển tới (ô viền xanh).</span>
                <Button size="sm" variant="secondary" onClick={() => setMoveMode(false)}>
                  Hủy chuyển
                </Button>
              </>
            ) : (
              <>
                {g.can.edit && !selected.locked && (
                  <Button size="sm" onClick={() => setMoveMode(true)}>
                    Chuyển tiết này…
                  </Button>
                )}
                {g.can.edit && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={locks.isPending}
                    onClick={() =>
                      locks.mutate({ entry_ids: [selected.id!], locked: !selected.locked })
                    }
                  >
                    {selected.locked ? 'Mở khóa ô' : '🔒 Khóa ô'}
                  </Button>
                )}
                <Button size="sm" variant="ghost" onClick={() => setSelectedId(null)}>
                  Bỏ chọn
                </Button>
              </>
            )}
          </div>
        )}

        <EditorGrid
          lookup={g.lookup}
          entries={entries}
          target={current}
          marks={marks}
          focus={focus}
          commented={commented}
          selectedId={selectedId}
          moveMode={moveMode}
          editable={g.can.edit}
          busy={move.isPending}
          onSelect={(e) => {
            setSelectedId((id) => (e && id !== e.id ? (e.id ?? null) : null));
            setMoveMode(false);
          }}
          onMove={onMove}
        />
        <p className="mt-2 text-xs text-slate-500">
          <span className="mr-3 inline-block rounded bg-red-100 px-1 ring-2 ring-red-500 ring-inset">
            Ô đỏ
          </span>
          vi phạm bắt buộc ·{' '}
          <span className="mx-1 inline-block rounded bg-yellow-100 px-1 ring-2 ring-yellow-400 ring-inset">
            Ô vàng
          </span>
          vi phạm ưu tiên · 🔒 ô đã khóa (giữ nguyên khi xếp lại) · 💬 có góp ý chưa xử lý.
          {g.can.edit &&
            ' Kéo một tiết sang ô khác để đổi (thả vào ô có tiết thì hai tiết đổi chỗ); trên điện thoại chạm tiết rồi chọn «Chuyển tiết này».'}
        </p>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <CheckPanel check={check} onPick={(v) => jumpTo(v.cells, v)} />
        <div className="space-y-4">
          <CommentsPanel
            comments={g.comments}
            lookup={g.lookup}
            selectedCell={selected}
            canComment={g.can.comment}
            canResolve={g.can.resolve}
            busy={comment.isPending || resolve.isPending}
            onAdd={(body, cell) => comment.mutateAsync({ body, cell })}
            onResolve={(id, resolved) => resolve.mutate({ id, resolved })}
            onPick={(cell) => jumpTo([cell])}
          />
          {(comment.isError || resolve.isError) && (
            <Alert tone="error">{errorMessage(comment.error ?? resolve.error)}</Alert>
          )}
          <HistoryPanel history={g.history} />
        </div>
      </div>

      {dialog === 'review' && (
        <NoteDialog
          open
          title="Mời Tổ trưởng góp ý"
          intro={
            <p>
              Các Tổ trưởng dạy cấp {levelsText} nhận thông báo và xem được bản nháp này (chỉ đọc),
              góp ý vào từng ô. Bạn vẫn sửa bản nháp bình thường.
            </p>
          }
          label="Gửi lời mời"
          busy={workflow.isPending}
          error={workflowError}
          onClose={() => setDialog(null)}
          onSubmit={(note) => workflow.mutate({ path: 'request-review', body: { note } })}
        />
      )}
      {dialog === 'submit' && (
        <NoteDialog
          open
          title="Trình Hiệu trưởng duyệt"
          intro={
            <>
              <p>
                Bản nháp chuyển sang <strong>Chờ duyệt</strong>: không sửa được cho tới khi HT duyệt
                hoặc trả lại. HT nhận thông báo.
              </p>
              {check && check.soft_violations > 0 && (
                <p>
                  Còn {check.soft_violations} vi phạm điều kiện ưu tiên (ô vàng) — vẫn trình được.
                </p>
              )}
              {g.comments.some((c) => !c.resolved_at) && (
                <p>Còn {g.comments.filter((c) => !c.resolved_at).length} góp ý chưa xử lý.</p>
              )}
            </>
          }
          label="Trình duyệt"
          busy={workflow.isPending}
          error={workflowError}
          blocked={submitBlocked}
          onClose={() => setDialog(null)}
          onSubmit={(note) => workflow.mutate({ path: 'submit', body: { note } })}
        />
      )}
      {dialog === 'approve' && (
        <ApproveDialog
          open
          editor={g}
          busy={workflow.isPending}
          error={workflowError}
          onClose={() => setDialog(null)}
          onSubmit={(items: PublishInput[]) =>
            workflow.mutate({ path: 'approve', body: { items } })
          }
        />
      )}
      {dialog === 'return' && (
        <ReturnDialog
          open
          busy={workflow.isPending}
          error={workflowError}
          onClose={() => setDialog(null)}
          onSubmit={(reason) => workflow.mutate({ path: 'return', body: { reason } })}
        />
      )}
      {dialog === 'copy' && (
        <CopyDialog
          open
          editor={g}
          sets={sets.data ?? []}
          busy={copy.isPending}
          error={copy.isError ? errorMessage(copy.error) : null}
          onClose={() => setDialog(null)}
          onSubmit={(id, body) => copy.mutate({ id, body })}
        />
      )}
    </div>
  );
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState, type FormEvent } from 'react';

import { useMe } from '../../api/auth.ts';
import { ApiError, api, errorMessage } from '../../api/client.ts';
import type { BulkItem, Credential, RoleAssign, UserOut } from '../../api/types.ts';
import {
  Alert,
  Badge,
  Button,
  Card,
  Field,
  Modal,
  PageHeader,
  Spinner,
  inputClass,
} from '../../components/ui.tsx';
import { cx } from '../../lib/cx.ts';
import { formatDateTimeShort, todayText } from '../../lib/datetime.ts';
import { publicUrl, usePrintPageSize } from '../../lib/print.ts';

const USERS_KEY = ['users'] as const;

const ROLE_CHOICES: { key: string; label: string; role: RoleAssign }[] = [
  { key: 'admin', label: 'Quản trị', role: { code: 'admin', school_level: null } },
  { key: 'principal', label: 'Hiệu trưởng', role: { code: 'principal', school_level: null } },
  {
    key: 'vp-primary',
    label: 'Phó HT phụ trách Tiểu học',
    role: { code: 'vice_principal', school_level: 'primary' },
  },
  {
    key: 'vp-secondary',
    label: 'Phó HT phụ trách THCS',
    role: { code: 'vice_principal', school_level: 'secondary' },
  },
];

function roleKey(role: RoleAssign): string {
  if (role.code === 'vice_principal') return `vp-${role.school_level}`;
  return role.code;
}

function roleLabels(roles: RoleAssign[]): string[] {
  return roles.map((r) => ROLE_CHOICES.find((c) => c.key === roleKey(r))?.label ?? r.code);
}

export default function AccountsPage() {
  usePrintPageSize('A4 portrait');
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const users = useQuery({ queryKey: USERS_KEY, queryFn: () => api.get<UserOut[]>('/api/users') });
  const [search, setSearch] = useState('');
  const [dialog, setDialog] = useState<'bulk' | 'create' | UserOut | null>(null);
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [message, setMessage] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: USERS_KEY });
    void queryClient.invalidateQueries({ queryKey: ['catalog'] });
  };

  const showCredentials = (items: Credential[]) => {
    setCredentials(items);
    setMessage(null);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const action = useMutation({
    mutationFn: async ({ kind, user }: { kind: 'reset' | 'unlock' | 'toggle'; user: UserOut }) => {
      if (kind === 'reset') return api.post<Credential>(`/api/users/${user.id}/reset-password`);
      if (kind === 'unlock') return api.post<UserOut>(`/api/users/${user.id}/unlock`);
      return api.patch<UserOut>(`/api/users/${user.id}`, { is_active: !user.is_active });
    },
    onSuccess: (result, { kind, user }) => {
      refresh();
      if (kind === 'reset') {
        showCredentials([result as Credential]);
      } else {
        setMessage({
          tone: 'success',
          text:
            kind === 'unlock'
              ? `Đã mở khóa đăng nhập cho ${user.username}.`
              : user.is_active
                ? `Đã khóa tài khoản ${user.username}.`
                : `Đã mở lại tài khoản ${user.username}.`,
        });
      }
    },
    onError: (error) => setMessage({ tone: 'error', text: errorMessage(error) }),
  });

  const rows = useMemo(() => {
    const term = search.trim().toLowerCase();
    const list = users.data ?? [];
    if (!term) return list;
    return list.filter((u) =>
      [u.username, u.full_name, u.teacher?.code ?? ''].some((v) => v.toLowerCase().includes(term)),
    );
  }, [users.data, search]);

  const confirmAction = (kind: 'reset' | 'unlock' | 'toggle', user: UserOut) => {
    const question =
      kind === 'reset'
        ? `Đặt lại mật khẩu cho ${user.full_name} (${user.username})? Mật khẩu cũ sẽ không dùng được nữa.`
        : kind === 'toggle' && user.is_active
          ? `Khóa tài khoản ${user.username}? Người này sẽ bị đăng xuất và không đăng nhập được.`
          : null;
    if (question && !window.confirm(question)) return;
    setMessage(null);
    action.mutate({ kind, user });
  };

  return (
    <div>
      <div className="print:hidden">
        <PageHeader
          title="Quản lý tài khoản"
          subtitle="Tên đăng nhập + mật khẩu. GV phải đổi mật khẩu tạm ở lần đăng nhập đầu."
          actions={
            <>
              <Button onClick={() => setDialog('bulk')}>Tạo tài khoản cho GV</Button>
              <Button variant="secondary" onClick={() => setDialog('create')}>
                Thêm tài khoản BGH/khác
              </Button>
              <a
                href="/api/users/export.xlsx"
                className="inline-flex items-center rounded-xl border border-slate-300 bg-white px-4 py-2.5 font-medium hover:bg-slate-50"
              >
                Xuất danh sách Excel
              </a>
            </>
          }
        />

        {credentials.length > 0 && (
          <CredentialsPanel items={credentials} onDone={() => setCredentials([])} />
        )}
        {message && (
          <Alert tone={message.tone} className="mb-3">
            {message.text}
          </Alert>
        )}

        <div className="mb-3 flex flex-wrap items-center gap-2">
          <input
            type="search"
            className={cx(inputClass, 'max-w-xs py-2')}
            placeholder="Tìm tên, tên đăng nhập, mã GV…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {users.data && (
            <span className="text-sm text-slate-500">{users.data.length} tài khoản</span>
          )}
        </div>

        {users.isPending ? (
          <Spinner />
        ) : users.isError ? (
          <Alert tone="error">{errorMessage(users.error)}</Alert>
        ) : (
          <Card className="overflow-x-auto p-0 sm:p-0">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs text-slate-600 uppercase">
                <tr>
                  <th className="px-3 py-2">Tên đăng nhập</th>
                  <th className="px-3 py-2">Họ và tên</th>
                  <th className="px-3 py-2">Mã GV</th>
                  <th className="px-3 py-2">Vai trò gán</th>
                  <th className="px-3 py-2">Trạng thái</th>
                  <th className="px-3 py-2">Đăng nhập gần nhất</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((u) => (
                  <tr key={u.id} className={cx(!u.is_active && 'bg-slate-50 text-slate-500')}>
                    <td className="px-3 py-2 font-mono">{u.username}</td>
                    <td className="px-3 py-2">{u.full_name}</td>
                    <td className="px-3 py-2">{u.teacher?.code ?? ''}</td>
                    <td className="px-3 py-2">{roleLabels(u.roles).join(', ')}</td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        {!u.is_active ? (
                          <Badge tone="red">Đã khóa</Badge>
                        ) : (
                          <Badge tone="green">Đang dùng</Badge>
                        )}
                        {u.is_locked && (
                          <Badge tone="amber">
                            Tạm khóa đến {formatDateTimeShort(u.locked_until).slice(11)}
                          </Badge>
                        )}
                        {u.must_change_password && <Badge tone="blue">Chưa đổi MK tạm</Badge>}
                      </div>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {formatDateTimeShort(u.last_login_at) || '—'}
                    </td>
                    <td className="px-2 py-1 text-right whitespace-nowrap">
                      <Button size="sm" variant="ghost" onClick={() => setDialog(u)}>
                        Sửa
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => confirmAction('reset', u)}
                        disabled={action.isPending}
                      >
                        Đặt lại MK
                      </Button>
                      {u.is_locked && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => confirmAction('unlock', u)}
                          disabled={action.isPending}
                        >
                          Mở khóa
                        </Button>
                      )}
                      {u.id !== me?.id && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className={u.is_active ? 'text-red-700 hover:bg-red-50' : undefined}
                          onClick={() => confirmAction('toggle', u)}
                          disabled={action.isPending}
                        >
                          {u.is_active ? 'Khóa' : 'Mở lại'}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </div>

      {/* Bản in: phiếu tài khoản cắt ra phát cho từng người */}
      {credentials.length > 0 && <CredentialSlips items={credentials} />}

      {dialog === 'bulk' && (
        <BulkDialog
          onClose={() => setDialog(null)}
          onCreated={(items) => {
            setDialog(null);
            refresh();
            showCredentials(items);
          }}
        />
      )}
      {dialog === 'create' && (
        <UserDialog
          user={null}
          onClose={() => setDialog(null)}
          onSaved={(result) => {
            setDialog(null);
            refresh();
            if (result) showCredentials([result]);
          }}
        />
      )}
      {dialog !== null && typeof dialog === 'object' && (
        <UserDialog
          user={dialog}
          onClose={() => setDialog(null)}
          onSaved={() => {
            setDialog(null);
            refresh();
            setMessage({ tone: 'success', text: 'Đã lưu thay đổi tài khoản.' });
          }}
        />
      )}
    </div>
  );
}

// ---------- Mật khẩu tạm vừa cấp ----------

function CredentialsPanel({ items, onDone }: { items: Credential[]; onDone: () => void }) {
  const download = useMutation({
    mutationFn: () =>
      api.download(
        '/api/users/credentials.xlsx',
        { items, login_url: publicUrl('/') },
        'tai-khoan.xlsx',
      ),
  });
  return (
    <Card className="mb-4 border-blue-300 bg-blue-50/60">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold text-blue-900">
            Đã cấp {items.length} tài khoản / mật khẩu tạm
          </h2>
          <p className="text-sm text-blue-900">
            Mật khẩu tạm <strong>chỉ hiện một lần</strong> (máy chủ không lưu bản đọc được). Hãy tải
            file Excel hoặc in phiếu ngay để phát cho từng người.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={() => download.mutate()} disabled={download.isPending}>
            {download.isPending ? 'Đang tạo file…' : 'Tải Excel'}
          </Button>
          <Button size="sm" variant="secondary" onClick={() => window.print()}>
            In phiếu / Lưu PDF
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              if (window.confirm('Ẩn danh sách mật khẩu tạm? Sau khi ẩn sẽ không xem lại được.')) {
                onDone();
              }
            }}
          >
            Đã phát xong, ẩn đi
          </Button>
        </div>
      </div>
      {download.isError && (
        <Alert tone="error" className="mt-2">
          {errorMessage(download.error)}
        </Alert>
      )}
      <div className="mt-3 max-h-72 overflow-auto rounded-xl bg-white">
        <table className="w-full text-left text-sm">
          <thead className="sticky top-0 bg-slate-50 text-xs text-slate-600">
            <tr>
              <th className="px-3 py-2">Mã GV</th>
              <th className="px-3 py-2">Họ và tên</th>
              <th className="px-3 py-2">Tên đăng nhập</th>
              <th className="px-3 py-2">Mật khẩu tạm</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((c) => (
              <tr key={c.user_id}>
                <td className="px-3 py-1.5">{c.teacher_code ?? ''}</td>
                <td className="px-3 py-1.5">{c.full_name}</td>
                <td className="px-3 py-1.5 font-mono">{c.username}</td>
                <td className="px-3 py-1.5 font-mono font-semibold">{c.temp_password}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function CredentialSlips({ items }: { items: Credential[] }) {
  const url = publicUrl('/');
  return (
    <div className="hidden print:block">
      <div className="grid grid-cols-2 gap-0">
        {items.map((c) => (
          <div
            key={c.user_id}
            className="break-inside-avoid border border-dashed border-slate-400 p-4 text-[11pt] leading-snug"
          >
            <p className="text-[9pt] text-slate-600">
              Trường TH&amp;THCS Điềm He – Tài khoản xem TKB
            </p>
            <p className="mt-1 text-[13pt] font-semibold">{c.full_name}</p>
            {c.teacher_code && <p className="text-[9pt]">Mã GV: {c.teacher_code}</p>}
            <table className="mt-2">
              <tbody>
                <tr>
                  <td className="pr-3">Tên đăng nhập:</td>
                  <td className="font-mono font-semibold">{c.username}</td>
                </tr>
                <tr>
                  <td className="pr-3">Mật khẩu tạm:</td>
                  <td className="font-mono font-semibold">{c.temp_password}</td>
                </tr>
              </tbody>
            </table>
            <p className="mt-2 text-[9pt]">
              Vào <strong>{url}</strong>, đăng nhập rồi đặt mật khẩu riêng. Không đưa phiếu này cho
              người khác.
            </p>
            <p className="mt-1 text-right text-[8pt] text-slate-500">Cấp ngày {todayText()}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------- Tạo hàng loạt cho GV ----------

interface BulkRow extends BulkItem {
  selected: boolean;
  error: string | null;
}

function BulkDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (items: Credential[]) => void;
}) {
  const [mode, setMode] = useState<'code' | 'name'>('code');
  const [rows, setRows] = useState<BulkRow[] | null>(null);

  const preview = useMutation({
    mutationFn: (m: 'code' | 'name') =>
      api.post<BulkItem[]>('/api/users/bulk/preview', { mode: m }),
    onSuccess: (items) =>
      setRows(items.map((item) => ({ ...item, selected: true, error: item.problem }))),
  });

  const create = useMutation({
    mutationFn: (selected: BulkRow[]) =>
      api.post<Credential[]>('/api/users/bulk', {
        items: selected.map((r) => ({ teacher_id: r.teacher_id, username: r.username.trim() })),
      }),
    onSuccess: onCreated,
    onError: (error, selected) => {
      if (!(error instanceof ApiError) || !Array.isArray(error.data.errors)) return;
      const byTeacher = new Map<number, string>();
      for (const e of error.data.errors as { teacher_id: number; message: string }[]) {
        byTeacher.set(e.teacher_id, e.message);
      }
      const chosen = new Set(selected.map((r) => r.teacher_id));
      setRows((current) =>
        (current ?? []).map((r) => ({
          ...r,
          error: chosen.has(r.teacher_id) ? (byTeacher.get(r.teacher_id) ?? null) : r.error,
        })),
      );
    },
  });

  const load = (m: 'code' | 'name') => {
    setMode(m);
    create.reset();
    preview.mutate(m);
  };

  const selected = (rows ?? []).filter((r) => r.selected);
  const update = (teacherId: number, patch: Partial<BulkRow>) =>
    setRows((current) =>
      (current ?? []).map((r) => (r.teacher_id === teacherId ? { ...r, ...patch } : r)),
    );

  return (
    <Modal open wide title="Tạo tài khoản hàng loạt cho giáo viên" onClose={onClose}>
      <div className="space-y-3">
        <p className="text-sm text-slate-600">
          Chỉ liệt kê GV của năm học hiện hành chưa có tài khoản. Tên đăng nhập sửa được; mật khẩu
          tạm do hệ thống sinh ngẫu nhiên.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm font-medium">Tên đăng nhập theo:</span>
          {(
            [
              ['code', 'Mã GV (ví dụ gv21)'],
              ['name', 'Tên không dấu (ví dụ lannt)'],
            ] as const
          ).map(([value, label]) => (
            <label key={value} className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name="mode"
                checked={mode === value && rows !== null}
                onChange={() => load(value)}
                className="h-4 w-4"
              />
              {label}
            </label>
          ))}
          {rows === null && (
            <Button size="sm" onClick={() => load(mode)} disabled={preview.isPending}>
              {preview.isPending ? 'Đang tải…' : 'Lấy danh sách GV'}
            </Button>
          )}
        </div>
        {preview.isError && <Alert tone="error">{errorMessage(preview.error)}</Alert>}
        {create.isError && <Alert tone="error">{errorMessage(create.error)}</Alert>}
        {preview.isPending && <Spinner />}
        {rows !== null && !preview.isPending && (
          <>
            {rows.length === 0 ? (
              <Alert tone="info">Mọi GV của năm học hiện hành đều đã có tài khoản.</Alert>
            ) : (
              <div className="max-h-[50vh] overflow-auto rounded-xl border border-slate-200">
                <table className="w-full text-left text-sm">
                  <thead className="sticky top-0 bg-slate-50 text-xs text-slate-600">
                    <tr>
                      <th className="px-2 py-2">
                        <input
                          type="checkbox"
                          className="h-4 w-4"
                          aria-label="Chọn tất cả"
                          checked={selected.length === rows.length}
                          onChange={(e) =>
                            setRows(rows.map((r) => ({ ...r, selected: e.target.checked })))
                          }
                        />
                      </th>
                      <th className="px-2 py-2">Mã GV</th>
                      <th className="px-2 py-2">Họ và tên</th>
                      <th className="px-2 py-2">Tên đăng nhập</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {rows.map((r) => (
                      <tr key={r.teacher_id} className={cx(r.error && r.selected && 'bg-red-50')}>
                        <td className="px-2 py-1">
                          <input
                            type="checkbox"
                            className="h-4 w-4"
                            checked={r.selected}
                            onChange={(e) => update(r.teacher_id, { selected: e.target.checked })}
                            aria-label={`Chọn ${r.full_name}`}
                          />
                        </td>
                        <td className="px-2 py-1">{r.teacher_code}</td>
                        <td className="px-2 py-1">{r.full_name}</td>
                        <td className="px-2 py-1">
                          <input
                            className={cx(inputClass, 'py-1 font-mono text-sm')}
                            value={r.username}
                            onChange={(e) =>
                              update(r.teacher_id, { username: e.target.value, error: null })
                            }
                            autoCapitalize="none"
                            spellCheck={false}
                          />
                          {r.error && <p className="mt-0.5 text-xs text-red-700">{r.error}</p>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="flex flex-wrap items-center justify-end gap-2">
              <span className="mr-auto text-sm text-slate-600">Đã chọn {selected.length} GV</span>
              <Button variant="secondary" onClick={onClose}>
                Hủy
              </Button>
              <Button
                disabled={selected.length === 0 || create.isPending}
                onClick={() => create.mutate(selected)}
              >
                {create.isPending ? 'Đang tạo…' : `Tạo ${selected.length} tài khoản`}
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}

// ---------- Thêm / sửa một tài khoản ----------

function UserDialog({
  user,
  onClose,
  onSaved,
}: {
  user: UserOut | null;
  onClose: () => void;
  onSaved: (credential: Credential | null) => void;
}) {
  const [username, setUsername] = useState(user?.username ?? '');
  const [fullName, setFullName] = useState(user?.full_name ?? '');
  const [roles, setRoles] = useState<Set<string>>(() => new Set((user?.roles ?? []).map(roleKey)));

  const save = useMutation({
    mutationFn: async () => {
      const body = {
        username: username.trim(),
        full_name: fullName.trim(),
        roles: ROLE_CHOICES.filter((c) => roles.has(c.key)).map((c) => c.role),
      };
      if (user) {
        await api.patch<UserOut>(`/api/users/${user.id}`, body);
        return null;
      }
      return api.post<Credential>('/api/users', body);
    },
    onSuccess: onSaved,
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };

  return (
    <Modal
      open
      title={user ? `Sửa tài khoản ${user.username}` : 'Thêm tài khoản'}
      onClose={onClose}
    >
      <form onSubmit={submit} className="space-y-3">
        {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
        <Field label="Tên đăng nhập *" hint="Chữ thường không dấu, số, dấu chấm/gạch; 3–50 ký tự.">
          <input
            className={cx(inputClass, 'font-mono')}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoCapitalize="none"
            spellCheck={false}
            required
          />
        </Field>
        <Field label="Họ và tên *">
          <input
            className={inputClass}
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            required
          />
        </Field>
        <fieldset>
          <legend className="mb-1 text-sm font-medium text-slate-700">Vai trò quản lý</legend>
          <div className="grid gap-1 sm:grid-cols-2">
            {ROLE_CHOICES.map((choice) => (
              <label key={choice.key} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="h-4 w-4"
                  checked={roles.has(choice.key)}
                  onChange={(e) => {
                    const next = new Set(roles);
                    if (e.target.checked) next.add(choice.key);
                    else next.delete(choice.key);
                    setRoles(next);
                  }}
                />
                {choice.label}
              </label>
            ))}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Vai trò Giáo viên, Tổ trưởng, GVCN tự xác định từ danh mục GV và lớp, không cần gán.
          </p>
        </fieldset>
        {!user && (
          <p className="text-xs text-slate-500">
            Tài khoản giáo viên nên tạo bằng nút “Tạo tài khoản cho GV” để gắn với hồ sơ GV.
          </p>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Hủy
          </Button>
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? 'Đang lưu…' : user ? 'Lưu' : 'Tạo tài khoản'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

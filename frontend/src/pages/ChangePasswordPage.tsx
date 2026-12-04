import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';

import { ME_KEY, useMe } from '../api/auth.ts';
import { api, errorMessage } from '../api/client.ts';
import type { Me } from '../api/types.ts';
import { Alert, Button, Card, Field, PageHeader, inputClass } from '../components/ui.tsx';

/** Kiểm tra nhanh ở trình duyệt; backend vẫn kiểm tra lại. */
function passwordHint(password: string, username: string): string | null {
  if (password.length < 8) return 'Mật khẩu cần ít nhất 8 ký tự.';
  if (!/[A-Za-z]/.test(password) || !/[0-9]/.test(password)) {
    return 'Mật khẩu cần có cả chữ và số.';
  }
  if (password.toLowerCase() === username.toLowerCase()) {
    return 'Mật khẩu không được trùng tên đăng nhập.';
  }
  return null;
}

export default function ChangePasswordPage() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [show, setShow] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const change = useMutation({
    mutationFn: () =>
      api.post<Me>('/api/auth/change-password', {
        current_password: current,
        new_password: next,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(ME_KEY, data);
      navigate('/', { replace: true, state: { passwordChanged: true } });
    },
  });

  if (!me) return null;
  const forced = me.must_change_password;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const problem = passwordHint(next, me.username);
    if (problem) return setLocalError(problem);
    if (next !== confirm) return setLocalError('Hai lần nhập mật khẩu mới không khớp.');
    setLocalError(null);
    change.mutate();
  };

  const type = show ? 'text' : 'password';
  return (
    <div className="mx-auto max-w-md">
      <PageHeader title="Đổi mật khẩu" />
      {forced && (
        <Alert tone="warning" title="Bạn đang dùng mật khẩu tạm" className="mb-4">
          Lần đầu đăng nhập, hãy đặt mật khẩu riêng để tiếp tục. Mật khẩu tạm là mật khẩu ghi trên
          phiếu quản trị phát cho bạn.
        </Alert>
      )}
      <Card>
        <form onSubmit={submit} className="space-y-4">
          {(localError || change.isError) && (
            <Alert tone="error">{localError ?? errorMessage(change.error)}</Alert>
          )}
          <Field label={forced ? 'Mật khẩu tạm' : 'Mật khẩu hiện tại'}>
            <input
              className={inputClass}
              type={type}
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              autoComplete="current-password"
              required
            />
          </Field>
          <Field label="Mật khẩu mới" hint="Ít nhất 8 ký tự, có cả chữ và số.">
            <input
              className={inputClass}
              type={type}
              value={next}
              onChange={(e) => setNext(e.target.value)}
              autoComplete="new-password"
              required
            />
          </Field>
          <Field label="Nhập lại mật khẩu mới">
            <input
              className={inputClass}
              type={type}
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              autoComplete="new-password"
              required
            />
          </Field>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={show}
              onChange={(e) => setShow(e.target.checked)}
              className="h-4 w-4"
            />
            Hiện mật khẩu
          </label>
          <Button type="submit" size="lg" className="w-full" disabled={change.isPending}>
            {change.isPending ? 'Đang lưu…' : 'Lưu mật khẩu mới'}
          </Button>
          {!forced && (
            <p className="text-xs text-slate-500">
              Sau khi đổi, các máy khác đang đăng nhập tài khoản này sẽ bị đăng xuất.
            </p>
          )}
        </form>
      </Card>
    </div>
  );
}

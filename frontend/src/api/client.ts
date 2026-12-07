/**
 * Gọi API backend cùng nguồn (cookie phiên httpOnly tự gửi kèm).
 * Mọi yêu cầu ghi phải có header X-Requested-With: tkb (backend chặn CSRF nếu thiếu).
 */

export class ApiError extends Error {
  status: number;
  code: string | null;
  data: Record<string, unknown>;

  constructor(status: number, message: string, code: string | null, data: Record<string, unknown>) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.data = data;
  }
}

type Json = Record<string, unknown> | unknown[] | null;

interface RequestOptions {
  method?: string;
  body?: Json | FormData;
  params?: Record<string, string | number | boolean | null | undefined>;
  signal?: AbortSignal;
}

function buildUrl(path: string, params?: RequestOptions['params']): string {
  const url = path.startsWith('/') ? path : `/api/${path}`;
  if (!params) return url;
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '') continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `${url}?${query}` : url;
}

async function send(path: string, options: RequestOptions = {}): Promise<Response> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'X-Requested-With': 'tkb',
  };
  let body: BodyInit | undefined;
  if (options.body instanceof FormData) {
    body = options.body;
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(options.body);
  }

  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.params), {
      method: options.method ?? (body === undefined ? 'GET' : 'POST'),
      headers,
      body,
      credentials: 'same-origin',
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError(0, 'Không kết nối được máy chủ. Hãy kiểm tra mạng rồi thử lại.', null, {});
  }

  if (!response.ok) {
    let data: Record<string, unknown> = {};
    try {
      data = (await response.json()) as Record<string, unknown>;
    } catch {
      // Máy chủ trả trang lỗi không phải JSON
    }
    const detail = typeof data.detail === 'string' ? data.detail : null;
    const message =
      detail ??
      (response.status >= 500
        ? 'Máy chủ đang gặp lỗi. Hãy thử lại sau ít phút.'
        : `Yêu cầu không thành công (mã ${response.status}).`);
    const code = typeof data.code === 'string' ? data.code : null;
    throw new ApiError(response.status, message, code, data);
  }
  return response;
}

export const api = {
  async get<T>(path: string, params?: RequestOptions['params']): Promise<T> {
    const response = await send(path, { params });
    return (await response.json()) as T;
  },

  async post<T>(path: string, body?: Json | FormData): Promise<T> {
    const response = await send(path, { method: 'POST', body: body ?? null });
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  },

  async put<T>(path: string, body: Json): Promise<T> {
    const response = await send(path, { method: 'PUT', body });
    return (await response.json()) as T;
  },

  async patch<T>(path: string, body: Json): Promise<T> {
    const response = await send(path, { method: 'PATCH', body });
    return (await response.json()) as T;
  },

  async delete(path: string): Promise<void> {
    await send(path, { method: 'DELETE' });
  },

  /** Tải file (Excel) bằng GET; lỗi thì báo bằng thông báo của máy chủ. */
  async downloadGet(
    path: string,
    params: RequestOptions['params'],
    fallbackName: string,
  ): Promise<void> {
    const response = await send(path, { params });
    saveBlob(await response.blob(), fileNameFrom(response) ?? fallbackName);
  },

  /** Gửi POST rồi tải file (Excel) trả về. */
  async download(path: string, body: Json, fallbackName: string): Promise<void> {
    const response = await send(path, { method: 'POST', body });
    saveBlob(await response.blob(), fileNameFrom(response) ?? fallbackName);
  },
};

function fileNameFrom(response: Response): string | null {
  const header = response.headers.get('content-disposition') ?? '';
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8) return decodeURIComponent(utf8[1]);
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain ? plain[1] : null;
}

export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return 'Đã có lỗi xảy ra.';
}

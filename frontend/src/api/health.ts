export interface HealthResponse {
  status: 'ok' | 'degraded';
  version: string;
  database: {
    status: 'ok' | 'error';
    detail?: string | null;
  };
  time: string;
}

/**
 * Gọi /health. Backend trả 200 khi CSDL OK, 503 khi CSDL lỗi (vẫn có nội dung JSON).
 * Không gọi được backend (tắt, sai cổng) thì ném lỗi.
 */
export async function fetchHealth(): Promise<HealthResponse> {
  let response: Response;
  try {
    response = await fetch('/health', { headers: { Accept: 'application/json' } });
  } catch {
    throw new Error('Không gọi được máy chủ backend.');
  }

  const contentType = response.headers.get('content-type') ?? '';
  if (!contentType.includes('application/json')) {
    throw new Error(`Máy chủ backend không phản hồi đúng (mã ${response.status}).`);
  }
  return (await response.json()) as HealthResponse;
}

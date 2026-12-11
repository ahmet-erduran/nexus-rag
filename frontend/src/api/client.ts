import type { ChatEvent, Session } from "./types";

const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

// The access token lives only in memory. An XSS flaw could not read it from storage, and the
// refresh token is an HttpOnly cookie that scripts never see.
let accessToken: string | null = null;
let onSignedOut: () => void = () => {};
let refreshing: Promise<Session> | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function onSessionEnd(callback: () => void): void {
  onSignedOut = callback;
}

async function toError(response: Response): Promise<ApiError> {
  const body = (await response.json().catch(() => null)) as {
    error?: { code: string; message: string };
  } | null;
  return new ApiError(
    response.status,
    body?.error?.code ?? "http_error",
    body?.error?.message ?? `The server answered with status ${response.status}.`,
  );
}

async function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  try {
    return await fetch(BASE + path, { ...init, headers });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error", "The server cannot be reached. Check the connection.");
  }
}

/**
 * Refresh tokens work once, and the server treats a second use as theft. Requests in this tab
 * share one refresh, and a lock serializes tabs, which share the cookie.
 */
export function refreshSession(): Promise<Session> {
  const run = async (): Promise<Session> => {
    const response = await send("/auth/refresh", { method: "POST" });
    if (!response.ok) throw await toError(response);
    const session = (await response.json()) as Session;
    accessToken = session.access_token;
    return session;
  };
  refreshing ??= (navigator.locks ? navigator.locks.request("nexus-refresh", run) : run()).finally(
    () => {
      refreshing = null;
    },
  ) as Promise<Session>;
  return refreshing;
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  let response = await send(path, init);
  if (response.status === 401 && accessToken) {
    try {
      await refreshSession();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        accessToken = null;
        onSignedOut();
      }
      throw error;
    }
    response = await send(path, init);
  }
  if (!response.ok) throw await toError(response);
  return response;
}

async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await request(path, {
    method,
    ...(body === undefined
      ? {}
      : { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
  });
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const api = {
  get: <T>(path: string) => json<T>("GET", path),
  post: <T>(path: string, body?: unknown) => json<T>("POST", path, body),
  put: <T>(path: string, body?: unknown) => json<T>("PUT", path, body),
  patch: <T>(path: string, body?: unknown) => json<T>("PATCH", path, body),
  delete: (path: string) => json<void>("DELETE", path),
  async upload<T>(method: "POST" | "PUT", path: string, form: FormData): Promise<T> {
    return (await (await request(path, { method, body: form })).json()) as T;
  },
  async download(path: string, filename: string): Promise<void> {
    const url = URL.createObjectURL(await (await request(path)).blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  },
  async *chat(path: string, body: unknown, signal: AbortSignal): AsyncGenerator<ChatEvent> {
    const response = await request(path, {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Content-Type": "application/json" },
      signal,
    });
    if (!response.body) throw new ApiError(0, "no_stream", "The answer could not be streamed.");
    yield* parseEvents(response.body);
  },
};

/** Minimal server-sent events parser; EventSource cannot send a POST body or headers. */
export async function* parseEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = body.getReader();
  // One decoder for the whole stream: a character can be split between two chunks.
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let end: number;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        const lines = buffer.slice(0, end).split("\n");
        buffer = buffer.slice(end + 2);
        const event = lines.find((line) => line.startsWith("event: "))?.slice(7);
        const data = lines.find((line) => line.startsWith("data: "))?.slice(6);
        if (event && data) yield { event, data: JSON.parse(data) } as ChatEvent;
      }
      if (done) return;
    }
  } finally {
    reader.cancel().catch(() => {});
  }
}

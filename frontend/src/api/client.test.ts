import { beforeEach, expect, test, vi } from "vitest";

import { api, ApiError, onSessionEnd, parseEvents, setAccessToken } from "./client";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => setAccessToken("old"));

test("events survive any split of the byte stream", async () => {
  const text =
    'event: token\ndata: {"text":"Größe 😀"}\n\nevent: done\ndata: {"text":"Größe 😀"}\n\n';
  const bytes = new TextEncoder().encode(text);
  for (const size of [1, 3, 7, bytes.length]) {
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        for (let i = 0; i < bytes.length; i += size) controller.enqueue(bytes.slice(i, i + size));
        controller.close();
      },
    });
    const events = [];
    for await (const event of parseEvents(stream)) events.push(event);
    expect(events).toEqual([
      { event: "token", data: { text: "Größe 😀" } },
      { event: "done", data: { text: "Größe 😀" } },
    ]);
  }
});

test("parallel requests with an expired token share one refresh", async () => {
  let refreshes = 0;
  const fetch = vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    if (String(url).endsWith("/auth/refresh")) {
      refreshes += 1;
      return json({ access_token: "new", user: {} });
    }
    const authorization = new Headers(init?.headers).get("Authorization");
    return authorization === "Bearer new" ? json({ ok: true }) : json({}, 401);
  });
  expect(await Promise.all([api.get("/a"), api.get("/b")])).toEqual([{ ok: true }, { ok: true }]);
  expect(refreshes).toBe(1);
  expect(fetch).toHaveBeenCalledTimes(5);
});

test("a rejected refresh ends the session", async () => {
  const ended = vi.fn();
  onSessionEnd(ended);
  vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    json({ error: { code: "authentication_failed", message: "The session has expired" } }, 401),
  );
  await expect(api.get("/a")).rejects.toThrow("The session has expired");
  expect(ended).toHaveBeenCalledOnce();
});

test("errors carry the server's message", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    json({ error: { code: "conflict", message: "Already exists" } }, 409),
  );
  const error = await api.post("/a", {}).catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect(error).toMatchObject({ status: 409, code: "conflict", message: "Already exists" });
});

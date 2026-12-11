import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router-dom";
import { expect, test, vi } from "vitest";

import { ChatPage } from "./ChatPage";

const kb = { id: "kb1", name: "Handbook", document_count: 1 };
const citation = {
  number: 1,
  chunk_id: "c1",
  document_id: "d1",
  filename: "leave.md",
  location: "",
  section: "Annual leave",
  snippet: "26 days",
  injection_flags: [],
};
const event = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;

function setup(stream: string, citations = [citation]) {
  const requests: unknown[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/chat")) {
      requests.push(JSON.parse(String(init?.body)));
      return new Response(stream);
    }
    if (url.endsWith("/conversations/conv1"))
      return Response.json({
        id: "conv1",
        title: "How many?",
        messages: [
          { id: "m1", role: "user", content: "How many?", citations: [], metrics: {} },
          {
            id: "m2",
            role: "assistant",
            content: "26 days [1].",
            citations,
            metrics: {},
          },
        ],
      });
    return Response.json([]);
  });
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={["/kb/kb1/chat"]}>
        <Routes>
          <Route path="kb/:kbId" element={<Outlet context={kb} />}>
            <Route path="chat/:conversationId?" element={<ChatPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const input = screen.getByLabelText<HTMLTextAreaElement>("Question");
  fireEvent.change(input, { target: { value: "How many?" } });
  fireEvent.keyDown(input, { key: "Enter" });
  return { input, requests };
}

test("a streamed answer ends as a saved conversation with sources", async () => {
  const { input, requests } = setup(
    event("sources", { query: "How many?", sources: [citation] }) +
      event("token", { text: "26 days " }) +
      event("token", { text: "[1]." }) +
      event("done", { conversation_id: "conv1" }),
  );
  expect(await screen.findByRole("list", { name: "Sources" })).toHaveTextContent("leave.md");
  expect(screen.getAllByText("How many?")).toHaveLength(1);
  expect(input.value).toBe("");
  expect(requests).toEqual([
    { question: "How many?", conversation_id: null, model_config_id: null },
  ]);
});

test("an answer without sources carries a warning", async () => {
  setup(event("done", { conversation_id: "conv1" }), []);
  expect(await screen.findByText(/names no source/)).toBeInTheDocument();
});

test("a failed answer shows the reason and returns the question", async () => {
  const { input } = setup(
    event("token", { text: "26" }) +
      event("error", { code: "provider_error", message: "Model down" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("Model down");
  expect(input.value).toBe("How many?");
});

test("a truncated stream is not presented as a complete answer", async () => {
  const { input } = setup(event("token", { text: "26 days" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("connection was lost");
  await waitFor(() => expect(screen.queryByText("26 days")).toBeNull());
  expect(input.value).toBe("How many?");
});

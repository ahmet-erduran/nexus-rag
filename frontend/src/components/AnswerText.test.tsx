import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import type { Source } from "../api/types";
import { AnswerText } from "./AnswerText";

const source = (number: number): Source => ({
  number,
  chunk_id: `c${number}`,
  document_id: "d",
  filename: `file${number}.md`,
  location: "",
  section: null,
  snippet: "",
  injection_flags: [],
});

test("citations open their source, also when grouped", () => {
  const onCite = vi.fn();
  render(
    <AnswerText text="Yes [1], see [1, 2]." sources={[source(1), source(2)]} onCite={onCite} />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Source 2: file2.md" }));
  expect(onCite).toHaveBeenCalledWith(expect.objectContaining({ chunk_id: "c2" }));
  expect(screen.getAllByRole("button")).toHaveLength(3);
});

test("a citation without a source stays plain text", () => {
  render(<AnswerText text="Maybe [7]." sources={[source(1)]} onCite={vi.fn()} />);
  expect(screen.getByText("Maybe [7].")).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
});

test("links, images and HTML from a model are never rendered", () => {
  const text =
    '![x](https://evil.example/?q=secret) [click](https://evil.example) <img src="https://evil.example/a">';
  const { container } = render(<AnswerText text={text} sources={[]} onCite={vi.fn()} />);
  expect(container.querySelector("a, img, script, iframe")).toBeNull();
  expect(container).toHaveTextContent(text);
});

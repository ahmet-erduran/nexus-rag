import type { ReactNode } from "react";

import type { Source } from "../api/types";

const TOKENS = /\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]|\*\*([^*\n]+)\*\*|`([^`\n]+)`/g;

/**
 * Renders model output. Only bold, inline code and citations are recognized; everything else,
 * including links, images and HTML, stays plain text. A prompt injection therefore cannot make
 * the browser load an address that leaks data.
 */
export function AnswerText({
  text,
  sources,
  onCite,
}: {
  text: string;
  sources: Source[];
  onCite: (source: Source) => void;
}) {
  const parts: ReactNode[] = [];
  let position = 0;
  for (const match of text.matchAll(TOKENS)) {
    const [whole, citation, bold, code] = match;
    parts.push(text.slice(position, match.index));
    position = match.index + whole.length;
    if (bold) parts.push(<strong key={match.index}>{bold}</strong>);
    else if (code) parts.push(<code key={match.index}>{code}</code>);
    else if (citation) {
      const numbers = citation.split(",").map(Number);
      const cited = numbers.map((n) => sources.find((source) => source.number === n));
      // Until the server has checked them, unknown numbers are shown as written.
      if (cited.includes(undefined)) parts.push(whole);
      else
        for (const source of cited as Source[])
          parts.push(
            <button
              key={`${match.index}-${source.number}`}
              className="cite"
              title={`${source.filename}, ${source.location}`}
              aria-label={`Source ${source.number}: ${source.filename}`}
              onClick={() => onCite(source)}
            >
              {source.number}
            </button>,
          );
    }
  }
  parts.push(text.slice(position));
  return <div className="answer-text">{parts}</div>;
}

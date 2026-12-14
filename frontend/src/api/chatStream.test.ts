import { describe, expect, it } from "vitest";
import { createSseParser } from "./chatStream";

describe("createSseParser", () => {
  it("parses events split across arbitrary chunk boundaries", () => {
    const parse = createSseParser();
    const wire =
      'event: delta\ndata: {"text":"Hel"}\n\n' +
      'event: delta\ndata: {"text":"lo"}\n\n' +
      "event: done\ndata: {}\n\n";
    const out = [];
    for (let i = 0; i < wire.length; i += 7) out.push(...parse(wire.slice(i, i + 7)));
    expect(out).toEqual([
      { event: "delta", data: { text: "Hel" } },
      { event: "delta", data: { text: "lo" } },
      { event: "done", data: {} },
    ]);
  });

  it("handles CRLF line endings", () => {
    const parse = createSseParser();
    expect(parse('event: delta\r\ndata: {"text":"x"}\r\n\r\n')).toEqual([
      { event: "delta", data: { text: "x" } },
    ]);
  });
});

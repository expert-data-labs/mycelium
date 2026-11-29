import { describe, expect, it } from "vitest";

import { createSseParser } from "./sse";

describe("createSseParser", () => {
  it("returns complete events", () => {
    const parse = createSseParser();
    expect(parse('data: {"a":1}\n\ndata: {"b":2}\n\n')).toEqual(['{"a":1}', '{"b":2}']);
  });

  it("keeps a partial event until the rest arrives", () => {
    const parse = createSseParser();
    expect(parse('data: {"te')).toEqual([]);
    expect(parse('xt":"hi"}\n')).toEqual([]);
    expect(parse("\ndata: x\n\n")).toEqual(['{"text":"hi"}', "x"]);
  });

  it("handles CRLF line endings and ignores comments and other fields", () => {
    const parse = createSseParser();
    expect(parse(": keep-alive\r\n\r\nevent: token\r\ndata: y\r\n\r\n")).toEqual(["y"]);
  });

  it("joins multi-line data with newlines", () => {
    const parse = createSseParser();
    expect(parse("data: one\ndata: two\n\n")).toEqual(["one\ntwo"]);
  });
});

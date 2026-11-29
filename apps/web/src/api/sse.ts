/**
 * Incremental parser for a server-sent event stream. Feed it text as it arrives; it returns the
 * `data` of every event completed so far and keeps any partial event for the next chunk.
 * Only `data:` fields are used (the server tags each payload with `type`; ADR 0003 §6).
 */
export function createSseParser(): (chunk: string) => string[] {
  let buffer = "";
  return (chunk) => {
    buffer += chunk.replace(/\r\n?/g, "\n");
    const events: string[] = [];
    let end = buffer.indexOf("\n\n");
    while (end !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const data = block
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).replace(/^ /, ""))
        .join("\n");
      if (data) events.push(data);
      end = buffer.indexOf("\n\n");
    }
    return events;
  };
}

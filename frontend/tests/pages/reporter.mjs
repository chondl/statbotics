// The page suite's test reporter: quiet when tests pass. It prints each failure with its
// message, then one line of counts and the total time, and the slowest tests.
import { inspect } from "node:util";

const SLOWEST = 5;

export default async function* reporter(source) {
  const started = Date.now();
  const done = [];
  let pass = 0;
  let fail = 0;
  for await (const event of source) {
    if (event.type === "test:pass" && event.data.details.type !== "suite") {
      pass += 1;
      done.push({ name: event.data.name, ms: event.data.details.duration_ms });
    } else if (event.type === "test:fail" && event.data.details.type !== "suite") {
      fail += 1;
      done.push({ name: event.data.name, ms: event.data.details.duration_ms });
      const err = event.data.details.error;
      const cause = err?.cause ?? err;
      const where = event.data.file
        ? ` (${event.data.file.split("/tests/")[1] ?? event.data.file})`
        : "";
      yield `\nFAIL ${event.data.name}${where}\n${cause?.message ?? inspect(cause)}\n`;
    } else if (event.type === "test:stderr" || event.type === "test:stdout") {
      yield event.data.message;
    }
  }
  const secs = ((Date.now() - started) / 1000).toFixed(1);
  yield `\npages: ${pass + fail} tests, ${pass} pass, ${fail} fail, ${secs} s\n`;
  const slow = done.sort((a, b) => b.ms - a.ms).slice(0, SLOWEST);
  yield `slowest: ${slow.map((t) => `${t.name} ${(t.ms / 1000).toFixed(1)} s`).join("; ")}\n`;
}

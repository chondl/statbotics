// A model of Cloudflare's `_headers` matching for Workers static assets, used by the
// hosting test and the page suite's fake site address. Documented by Cloudflare, not yet
// seen on this account, except the default (seen): rules apply in file order; a pattern
// may hold `*` (any characters); a header set by several matching rules is joined with
// ", "; a line `! Name` removes what the default or earlier rules set; a rule that sets
// Cache-Control replaces the default "public, max-age=0, must-revalidate".
export const DEFAULT_CACHE_CONTROL = "public, max-age=0, must-revalidate";

export function parseRules(text) {
  const rules = [];
  let current = null;
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\s+$/, "");
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    if (!/^\s/.test(line)) {
      current = { pattern: trimmed, ops: [] };
      rules.push(current);
      continue;
    }
    if (!current) throw new Error(`header line before any path: ${line}`);
    if (trimmed.startsWith("!")) {
      current.ops.push({ remove: trimmed.slice(1).trim().toLowerCase() });
    } else {
      const i = trimmed.indexOf(":");
      current.ops.push({ name: trimmed.slice(0, i).trim().toLowerCase(), value: trimmed.slice(i + 1).trim() });
    }
  }
  return rules;
}

function matches(pattern, path) {
  const esc = pattern.split("*").map((s) => s.replace(/[.+?^${}()|[\]\\]/g, "\\$&"));
  return new RegExp("^" + esc.join(".*") + "$").test(path);
}

export function headersFor(text, path) {
  const out = { "cache-control": DEFAULT_CACHE_CONTROL };
  let isDefault = true;
  for (const rule of parseRules(text)) {
    if (!matches(rule.pattern, path)) continue;
    for (const op of rule.ops) {
      if (op.remove) {
        delete out[op.remove];
        if (op.remove === "cache-control") isDefault = false;
      } else if (op.name === "cache-control" && isDefault) {
        out[op.name] = op.value;
        isDefault = false;
      } else {
        out[op.name] = out[op.name] ? `${out[op.name]}, ${op.value}` : op.value;
      }
    }
  }
  return out;
}

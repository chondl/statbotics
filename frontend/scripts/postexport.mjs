// Run after `next build` (see the `export` script in package.json). Copies each
// dynamic page's HTML to a path without square brackets: Cloudflare answers a
// rewrite whose target holds brackets with a 307, so public/_redirects rewrites
// to these copies instead.
import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

// [exported page, shell copy], both relative to out/.
export const SHELLS = [
  ["event/[event_id].html", "_shell/event.html"],
  ["match/[match_id].html", "_shell/match.html"],
  ["team/[team].html", "_shell/team.html"],
  ["team/[team]/[year].html", "_shell/team-year.html"],
  ["records/[board].html", "_shell/records-board.html"],
];

export function copyShells(outDir) {
  for (const [from, to] of SHELLS) {
    const src = join(outDir, from);
    if (!existsSync(src)) {
      throw new Error(`postexport: ${src} is missing; did next build run with output: "export"?`);
    }
    const dest = join(outDir, to);
    mkdirSync(dirname(dest), { recursive: true });
    copyFileSync(src, dest);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const outDir = join(dirname(fileURLToPath(import.meta.url)), "..", "out");
  copyShells(outDir);
  console.log(`postexport: ${SHELLS.length} shells written under ${join(outDir, "_shell")}`);
}

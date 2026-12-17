// The synthetic test's runner
// (docs/superpowers/plans/2026-12-17-server-on-cloudflare-synthetic-test.md, "The Makefile
// target and its output").
//
//   node --import tsx api-worker/scripts/synthetic-test.ts --server <the server's own address> \
//       --public <primary API address> --legacy <legacy API address> --worker <test address> \
//       --catalogue <file> --window <HH-HH> [--part <part>] [--resume <run file>]
//
// Written as a skeleton at phase 3's step 0; unit S1 builds it. It asks the server one
// request at a time, paced, and never sends a pipeline path to the server.

export type RunnerIo = {
  readFile: (name: string) => Promise<string>;
  fetch: (input: string, init?: RequestInit) => Promise<Response>;
  print: (line: string) => void;
  now: () => number;
  sleep: (ms: number) => Promise<void>;
};

/** The run's exit status: 0 when the verdict is pass, 1 otherwise. */
export async function run(argv: string[], io: RunnerIo): Promise<number> {
  void argv;
  void io;
  throw new Error("not built");
}

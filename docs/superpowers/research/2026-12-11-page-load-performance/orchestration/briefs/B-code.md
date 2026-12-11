# Brief: B, what each page does before it can draw

Read [common.md](common.md) first.

- **Deliverable (REQUIRED):** `orchestration/results/B-code-paths.md`: for every page
  kind, what the code does between navigation and content drawn, read from the source and
  the built export, with file and line references.
- **Stop condition (REQUIRED):** every page kind has its request chain derived from the
  code, the scripts it must load with their sizes, and a list of everything in the code
  that delays content drawn, each with its reference; the focus page kinds (home, teams,
  team, event, match) are covered scenario by scenario.
- **Budget (REQUIRED):** no cloud spend.
- **Where this fits:** this is the "why, in the code" half of the report; strand A measures
  the same pages in a browser at the same time and strand C examines delivery. You do not
  need their results.

## What to find out

For each page kind (`frontend/src/pages/…`, `frontend/src/pagesContent/…`,
`frontend/src/api/…`, `frontend/src/layouts/…`, `frontend/src/pages/_app.tsx`):

1. **What the exported HTML already holds.** Open the page's file in `frontend/out`: what
   is in the HTML before any script runs (header only, a skeleton, nothing)? Which
   scripts and styles does it reference, in what order, with what loading attributes
   (`defer`, `async`, preload)? Is any data address or any connection to the data address
   hinted (`preconnect`, `preload`)? Fonts and images that block or shift the first draw?
2. **The scripts.** From `frontend/out/_next/static` and the build manifest: which chunks
   each page kind loads, their sizes raw and compressed, what the large ones contain (the
   chart libraries Nivo and Highcharts, TanStack Table, pako, DaisyUI, markdown rendering,
   and so on), and whether a page loads code it does not need to draw its first content
   (a chart library on a page whose first view is a table; every tab's code for the first
   tab). Whether anything is loaded with `next/dynamic`. A bundle analysis by reading the
   chunk contents and the source imports is enough; do not change the build
   configuration. If a build with an analyzer is wanted, copy the frontend to the scratch
   folder and build there, never in `frontend/`.
3. **The request chain in the code.** From the page component down through the fetchers
   and `readPrepared` to the reader: which reads start when (on mount, after
   `router.isReady`, after another read returns, after a state change), which are
   sequential that could be parallel, which reads are needed for the first view and which
   are for other tabs but requested at once, the index `manifest.bin` (fetched
   `no-cache`, held 60 seconds in memory) and `team_parts` steps, and the IndexedDB check
   in front of each read (it is asynchronous: what does it cost before the first network
   request can start?). Draw the chain for each focus scenario as a `mermaid` flowchart.
   Note every waterfall depth: how many requests in sequence stand between the document
   and content drawn.
4. **What happens to the data.** Inflate (pako on the main thread?), JSON parse, any
   reshaping, sorting or computing over the whole set before the first draw, then the
   render: how many rows and cells are put in the DOM on first draw (Teams lists
   thousands of teams: is the table paged or virtualised?), what charts are drawn at
   once, any effect that sets state repeatedly and renders several times, any deliberate
   delay (`setTimeout`, debounce, a loading state with a minimum time), any layout work.
5. **Repeat and in-site loads.** What a second visit reuses (HTTP cache by the files'
   cache headers as the code requests them, IndexedDB with which lifetimes, the in-memory
   index) and what it asks again. For a client-side route change: which chunks and reads
   are needed, whether links prefetch (`next/link` prefetch behaviour under a static
   export and the `_shell` rewrites: does the prefetch of a dynamic page's chunk or data
   work, or does it miss?).
6. **The Teams page in depth**, since the owner names it as slow: the size of what it
   reads, everything it computes, how much it renders, per season.
7. **What bounds the best case.** Given this architecture (an HTML shell with no data, then
   scripts, then the index, then data, then render), state for each focus page kind the
   smallest number of sequential network round trips before content drawn, as the code
   stands, and which steps are inherent to a client-rendered page and which are
   incidental to how this one is written.

## The result's shape

One section per page kind, focus kinds first and in depth, then a section "Common to all
pages" (the app wrapper, the layout, the reader, the cache), then "Bounds". Every claim
about the code carries `path:line`. Sizes carry units and say raw or compressed. Where
something could only be settled by running the page, say so in a list "For strand A's
figures to settle" at the end, not by guessing.

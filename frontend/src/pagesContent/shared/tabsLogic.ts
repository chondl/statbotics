// The tab row's rules (contract 5.7). Import-free, erasable TypeScript.

export function tabSlug(title: string): string {
  return title.toLowerCase().replace(/ /g, "-");
}

// The tab a hash selects: its own slug or one of its aliases; the first tab otherwise.
export function tabIndex(tabs: { title: string; aliases?: string[] }[], hash: string | null | undefined): number {
  const h = (hash || "").replace(/^#/, "");
  if (!h) return 0;
  const i = tabs.findIndex((t) => tabSlug(t.title) === h || (t.aliases || []).includes(h));
  return i >= 0 ? i : 0;
}

// Which tabs are mounted: the one shown and every one opened before. A tab is mounted
// only once it is opened, so a hidden tab's code and work wait for the visitor; once
// opened it stays mounted (hidden) so returning to it is instant and keeps its state.
export function mountedTabs(count: number, current: number, opened: Set<number>): boolean[] {
  const out: boolean[] = [];
  for (let i = 0; i < count; i++) out.push(i === current || opened.has(i));
  return out;
}

// Whether the tab row is drawn. A page that asks for it hides a row with a single tab,
// which has nothing to switch to; while loading the row stays, since the tabs are not
// known yet and most pages gain a second one.
// "always" is for a page whose tabs never change (a team's all-years view): no row even
// while loading, so nothing jumps.
export function showTabRow(
  tabCount: number,
  loading: boolean,
  hideLoneTab: boolean | "always"
): boolean {
  if (!hideLoneTab) return true;
  if (loading && hideLoneTab !== "always") return true;
  return tabCount !== 1;
}

// Which edges of a sideways-scrolling row have tabs cut off.
export function fadeEdges(
  scrollLeft: number,
  scrollWidth: number,
  clientWidth: number
): { left: boolean; right: boolean } {
  const max = scrollWidth - clientWidth;
  if (max <= 1) return { left: false, right: false };
  return { left: scrollLeft > 1, right: scrollLeft < max - 1 };
}

// The scroll position that brings the selected tab into view, centered; null when it is
// already fully in view.
export function scrollToShow(
  itemLeft: number,
  itemWidth: number,
  scrollLeft: number,
  clientWidth: number
): number | null {
  const right = itemLeft + itemWidth;
  if (itemLeft >= scrollLeft && right <= scrollLeft + clientWidth) return null;
  return Math.max(0, Math.round(itemLeft - (clientWidth - itemWidth) / 2));
}

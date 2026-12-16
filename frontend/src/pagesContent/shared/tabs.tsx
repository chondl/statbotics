"use client";

import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { useRouter } from "next/navigation";

import ContentDrawn from "../../components/ContentDrawn";
import HelpButton from "../../components/Help/HelpButton";
import { HelpPanelKey } from "../../help/panels";
import { classnames } from "../../utils";
import { fadeEdges, mountedTabs, scrollToShow, showTabRow, tabIndex, tabSlug } from "./tabsLogic";

// The address's hash is read before the first paint in the browser, so the tab it names
// is the first one mounted; the static export's prerender has no window and no hash.
const useBrowserLayoutEffect = typeof window === "undefined" ? useEffect : useLayoutEffect;

// `panel` is the tab's help panel when its help button belongs on the tab row: the button
// sits at the row's right end and follows the selected tab.
export type TabItem = {
  title: string;
  content: React.ReactNode;
  aliases?: string[];
  panel?: HelpPanelKey;
};

// The tab row. On a computer each tab is 128 px wide. Below 768 px each tab is as wide as
// its words, the row scrolls sideways and fades at an edge where tabs are cut off, and the
// selected tab is scrolled into view when the page opens and when the hash changes.
// With `hideLoneTab` a single tab gets no row; its help button then sits at the right of
// the first line of its contents.
// Only the shown tab and tabs opened before are mounted (`mountedTabs`); `onShow` hears
// the title of each tab when its contents are shown.
// The shown tab, or the error line, is the page's content (ContentDrawn), unless
// `contentInTabs`: each tab then loads its own data and marks its content itself.
const TabsSection = ({
  tabs,
  loading,
  error,
  hideLoneTab = false,
  onShow,
  contentInTabs = false,
}: {
  tabs: TabItem[];
  loading: boolean;
  error: boolean;
  hideLoneTab?: boolean | "always";
  onShow?: (title: string) => void;
  contentInTabs?: boolean;
}) => {
  const router = useRouter();
  const rowRef = useRef<HTMLDivElement>(null);

  // null until the address's hash has been read: no tab's contents mount before then.
  const [hash, setHash] = useState<string | null>(null);
  const [fade, setFade] = useState({ left: false, right: false });

  useBrowserLayoutEffect(() => {
    const read = () => setHash(window.location.hash.slice(1));
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);

  const setActiveTab = (title: string) => {
    const slug = tabSlug(title);
    setHash(slug);
    router.replace(window.location.href.split("#")[0] + "#" + slug);
  };

  const currIndex = tabIndex(tabs, hash);

  // Tabs opened so far, by index, for the tabs as they are now; a change in the tabs
  // themselves (a season with other tabs) starts again from the shown one.
  const titles = tabs.map((t) => t.title).join("\n");
  const [opened, setOpened] = useState<{ titles: string; set: Set<number> }>({
    titles,
    set: new Set(),
  });
  const showing = hash !== null && !loading && !error;
  const shownTitle = showing ? tabs[currIndex]?.title : undefined;

  useEffect(() => {
    if (!showing) return;
    setOpened((prev) => {
      if (prev.titles === titles && prev.set.has(currIndex)) return prev;
      const set = prev.titles === titles ? new Set(prev.set) : new Set<number>();
      set.add(currIndex);
      return { titles, set };
    });
  }, [showing, titles, currIndex]);

  const onShowRef = useRef(onShow);
  onShowRef.current = onShow;
  useEffect(() => {
    if (shownTitle !== undefined) onShowRef.current?.(shownTitle);
  }, [shownTitle]);

  const mounted = mountedTabs(
    tabs.length,
    currIndex,
    opened.titles === titles ? opened.set : new Set()
  );

  const updateFade = useCallback(() => {
    const row = rowRef.current;
    if (!row) return;
    const next = fadeEdges(row.scrollLeft, row.scrollWidth, row.clientWidth);
    setFade((prev) => (prev.left === next.left && prev.right === next.right ? prev : next));
  }, []);

  useEffect(() => {
    const row = rowRef.current;
    if (!row) return;
    updateFade();
    row.addEventListener("scroll", updateFade, { passive: true });
    window.addEventListener("resize", updateFade);
    return () => {
      row.removeEventListener("scroll", updateFade);
      window.removeEventListener("resize", updateFade);
    };
  }, [updateFade, tabs.length]);

  // Bring the selected tab into view on a phone.
  useEffect(() => {
    const row = rowRef.current;
    if (!row || window.innerWidth >= 768) return;
    const button = row.querySelectorAll<HTMLElement>("[data-tab]")[currIndex];
    if (!button) return;
    const left = button.offsetLeft - row.offsetLeft;
    const target = scrollToShow(left, button.offsetWidth, row.scrollLeft, row.clientWidth);
    if (target !== null) row.scrollLeft = target;
    updateFade();
  }, [currIndex, updateFade, tabs.length]);

  const fadeStyle = (side: "left" | "right"): React.CSSProperties => ({
    background: `linear-gradient(to ${
      side === "left" ? "left" : "right"
    }, rgba(255,255,255,0), #fff)`,
  });

  const showRow = showTabRow(tabs.length, loading, hideLoneTab);
  const panel = tabs[currIndex]?.panel;

  return (
    <div className="w-full min-w-0 flex-grow flex flex-col">
      <div className={showRow ? "w-full min-w-0 flex items-stretch" : "hidden"}>
        <div className="relative flex-1 min-w-0">
          <div
            ref={rowRef}
            className="w-full flex flex-row text-sm md:text-base overflow-x-auto scrollbar-hide"
          >
            {tabs.map((tab, index) => (
              <div
                key={`tab-${tab.title}`}
                className={classnames(
                  "flex-none",
                  currIndex === index ? "" : "border-b-[1px] border-gray-200"
                )}
              >
                <button
                  data-tab
                  className={classnames(
                    "px-3 md:px-0 md:w-32 whitespace-nowrap border-t-[1px] border-x-[1px] py-2 rounded-t",
                    currIndex === index
                      ? "text-gray-800 border-gray-200"
                      : "text-blue-500 hover:text-blue-600 border-white hover:border-gray-200"
                  )}
                  onClick={() => setActiveTab(tab.title)}
                >
                  {tab.title}
                </button>
              </div>
            ))}
            <div className="flex-grow border-b-[1px] border-gray-200" />
          </div>
          {fade.left && (
            <div
              aria-hidden="true"
              className="md:hidden pointer-events-none absolute left-0 top-0 bottom-[1px] w-6"
              style={fadeStyle("left")}
            />
          )}
          {fade.right && (
            <div
              aria-hidden="true"
              className="md:hidden pointer-events-none absolute right-0 top-0 bottom-[1px] w-6"
              style={fadeStyle("right")}
            />
          )}
        </div>
        {panel && (
          <div
            key={panel}
            className="flex-none flex items-center pl-1 border-b-[1px] border-gray-200 [&>button]:w-9 [&>button]:h-9"
          >
            <HelpButton panel={panel} />
          </div>
        )}
      </div>
      <div className="relative w-full flex-grow pt-4 px-4 shadow">
        {!showRow && panel && !loading && !error && (
          <div key={panel} className="absolute right-2.5 top-2 z-10">
            <HelpButton panel={panel} />
          </div>
        )}
        {(error || showing) && !contentInTabs && <ContentDrawn />}
        {error ? (
          <div className="w-full flex-grow flex flex-col items-center justify-center">
            <div className="text-gray-700 mt-4">An error occurred, please try again later.</div>
          </div>
        ) : loading ? (
          <div className="w-full flex-grow flex flex-col items-center justify-center">
            <div className="text-gray-700 mt-4">Loading data, please wait...</div>
          </div>
        ) : hash === null ? null : (
          <>
            {tabs.map((tab, index) =>
              mounted[index] ? (
                <div key={`tab-${tab.title}`} className={currIndex === index ? "w-full" : "hidden"}>
                  {tab.content}
                </div>
              ) : null
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default TabsSection;

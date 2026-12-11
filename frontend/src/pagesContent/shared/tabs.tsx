"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

import { useRouter } from "next/navigation";

import { classnames } from "../../utils";
import { fadeEdges, scrollToShow, tabIndex, tabSlug } from "./tabsLogic";

export type TabItem = { title: string; content: React.ReactNode; aliases?: string[] };

// The tab row. On a computer each tab is 128 px wide. Below 768 px each tab is as wide as
// its words, the row scrolls sideways and fades at an edge where tabs are cut off, and the
// selected tab is scrolled into view when the page opens and when the hash changes.
const TabsSection = ({
  tabs,
  loading,
  error,
}: {
  tabs: TabItem[];
  loading: boolean;
  error: boolean;
}) => {
  const router = useRouter();
  const rowRef = useRef<HTMLDivElement>(null);

  const [hash, setHash] = useState("");
  const [fade, setFade] = useState({ left: false, right: false });

  useEffect(() => {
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
    background: `linear-gradient(to ${side === "left" ? "left" : "right"}, rgba(255,255,255,0), #fff)`,
  });

  return (
    <div className="w-full min-w-0 flex-grow flex flex-col">
      <div className="relative w-full min-w-0">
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
      <div className="w-full flex-grow pt-4 px-4 shadow">
        {error ? (
          <div className="w-full flex-grow flex flex-col items-center justify-center">
            <div className="text-gray-700 mt-4">An error occurred, please try again later.</div>
          </div>
        ) : loading ? (
          <div className="w-full flex-grow flex flex-col items-center justify-center">
            <div className="text-gray-700 mt-4">Loading data, please wait...</div>
          </div>
        ) : (
          <>
            {tabs.map((tab, index) => (
              <div key={`tab-${tab.title}`} className={currIndex === index ? "w-full" : "hidden"}>
                {tab.content}
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
};

export default TabsSection;

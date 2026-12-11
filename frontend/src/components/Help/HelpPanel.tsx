"use client";

import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { MdClose } from "react-icons/md";

import Link from "next/link";

import { RP_NAMES } from "../../constants";
import { parseInline } from "../../help/inline";
import { HelpPanelKey, PanelSection, fillSeason, getPanel } from "../../help/panels";
import { classnames } from "../../utils";
import { CONDITIONAL_COLORS } from "../Table/shared";
import { useHelpContext } from "./helpContext";

// Chips drawn as the site's color chips.
const CHIP_COLORS: { [text: string]: string } = {
  "bottom 25%": CONDITIONAL_COLORS[0],
  "top 25%": CONDITIONAL_COLORS[2],
  "top 10%": CONDITIONAL_COLORS[3],
  "top 1%": CONDITIONAL_COLORS[4],
  "0.5 and up": CONDITIONAL_COLORS[2],
  "0.75 and up": CONDITIONAL_COLORS[3],
  "above 1": CONDITIONAL_COLORS[4],
  "above 0.67": CONDITIONAL_COLORS[0],
  "below 0.33": CONDITIONAL_COLORS[3],
};

function Inline({ source }: { source: string }) {
  return (
    <>
      {parseInline(source).map((t, i) => {
        if (t.kind === "bold")
          return (
            <b key={i} className="font-semibold text-gray-800">
              {t.text}
            </b>
          );
        if (t.kind === "link")
          return (
            <Link key={i} href={t.href} className="text-blue-600 hover:underline whitespace-nowrap">
              {t.text}
            </Link>
          );
        if (t.kind === "chip")
          return (
            <span
              key={i}
              className={classnames(
                CHIP_COLORS[t.text] ?? "",
                "inline-block px-1.5 rounded-md text-[13px] leading-5 whitespace-nowrap"
              )}
            >
              {t.text}
            </span>
          );
        return <React.Fragment key={i}>{t.text}</React.Fragment>;
      })}
    </>
  );
}

function Section({ section }: { section: PanelSection }) {
  if (Array.isArray(section)) {
    return (
      <ul className="mt-3 list-disc pl-5 space-y-1">
        {section.map((s, i) => (
          <li key={i}>
            <Inline source={s} />
          </li>
        ))}
      </ul>
    );
  }
  return (
    <p className="mt-3">
      <Inline source={section} />
    </p>
  );
}

// The help panel: at the right edge of the window on a computer, over the lower part of
// the screen on a phone. It appears and disappears at once, with no transition. It closes
// with its ×, by clicking the dimmed page, or with Escape.
export function HelpPanel({
  panel,
  open,
  onClose,
}: {
  panel: HelpPanelKey;
  open: boolean;
  onClose: () => void;
}) {
  const ctx = useHelpContext();
  const closeRef = useRef<HTMLButtonElement>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    closeRef.current?.focus();
    const overflow = document.body.style.overflow;
    if (window.innerWidth < 768) document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
    };
  }, [open, onClose]);

  if (!open || !mounted) return null;

  const content = fillSeason(getPanel(panel, ctx), RP_NAMES[ctx.year] ?? []);
  const titleId = `help-title-${panel.replace(/\./g, "-")}`;

  return createPortal(
    <>
      <div className="fixed inset-0 z-[60] bg-gray-900/[.35]" onClick={onClose} aria-hidden="true" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={classnames(
          "fixed z-[61] flex flex-col bg-white text-gray-800 shadow-2xl text-left",
          "left-0 right-0 bottom-0 max-h-[85vh] rounded-t-2xl",
          "md:left-auto md:top-0 md:w-[420px] md:max-h-screen md:rounded-none md:border-l md:border-gray-200"
        )}
      >
        <div className="md:hidden w-10 h-1 rounded bg-gray-300 mx-auto mt-2" />
        <header className="flex items-start pl-5 pr-2 pt-3 pb-2.5 border-b border-gray-200">
          <div className="flex-1 min-w-0">
            <div className="text-xs tracking-wider uppercase text-gray-500">Help</div>
            <h2 id={titleId} className="mt-0.5 text-xl leading-7 font-semibold">
              {content.title}
            </h2>
          </div>
          <button
            ref={closeRef}
            type="button"
            aria-label="Close help"
            title="Close"
            onClick={onClose}
            className="w-11 h-11 flex-none flex items-center justify-center rounded-lg text-gray-600 hover:bg-gray-100"
          >
            <MdClose className="w-6 h-6" />
          </button>
        </header>
        <div className="overflow-y-auto px-5 pt-1 pb-4 text-sm leading-[22px] text-gray-700">
          {content.sections.map((s, i) => (
            <Section key={i} section={s} />
          ))}
        </div>
        <footer className="border-t border-gray-200 px-5 pt-3 pb-5 md:pb-3 text-sm text-gray-700">
          <Inline source={content.footer} />
        </footer>
      </aside>
    </>,
    document.body
  );
}

export default HelpPanel;

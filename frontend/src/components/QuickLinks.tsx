import React from "react";

// The ".ts" path keeps "./quickLinks" from resolving to this file on a case-insensitive disk.
// @ts-ignore TS2691
import { eventLinks, teamLinks } from "./quickLinks.ts";
import type { QuickLink } from "./quickLinks";

export { eventLinks, teamLinks };
export type { QuickLink };

const NAMES: { [kind in QuickLink["kind"]]: string } = {
  tba: "The Blue Alliance",
  first: "FIRST",
  webcast: "Webcast",
};

const WebcastIcon = () => (
  <svg viewBox="0 0 20 20" width={20} height={20} aria-hidden="true">
    <rect x="1.5" y="5" width="12" height="10" rx="2" fill="none" stroke="var(--icon)" strokeWidth="1.6" />
    <path
      d="M13.5 9l5-3v8l-5-3z"
      fill="none"
      stroke="var(--icon)"
      strokeWidth="1.6"
      strokeLinejoin="round"
    />
  </svg>
);

// Icon links with no words: each names itself on hover and to a screen reader (spec item 9).
// On a phone the row takes its own line under the title.
export function QuickLinks({ links }: { links: QuickLink[] }) {
  return (
    <div className="flex flex-wrap justify-center gap-2 basis-full md:basis-auto">
      {links.map((link) => (
        <a
          key={link.kind}
          href={link.href}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={NAMES[link.kind]}
          title={NAMES[link.kind]}
          className="relative inline-flex items-center justify-center w-9 h-9 rounded-full border border-gray-300 hover:border-gray-400 bg-white"
        >
          {link.kind === "tba" && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src="/tba.png" alt="" width={20} height={20} />
          )}
          {link.kind === "first" && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src="/first-mark.svg" alt="" width={24} height={15} />
          )}
          {link.kind === "webcast" && <WebcastIcon />}
          {link.live && (
            <span
              aria-hidden="true"
              className="absolute w-2.5 h-2.5 rounded-full border-2 border-white"
              style={{ top: 1, right: 1, backgroundColor: "#16a34a" }}
            />
          )}
        </a>
      ))}
    </div>
  );
}

export default QuickLinks;

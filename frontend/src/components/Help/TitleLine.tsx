"use client";

import React from "react";

import { HelpPanelKey } from "../../help/panels";
import { classnames } from "../../utils";
import HelpButton from "./HelpButton";

// A tab's first title line with the help button at its right end. With an empty title it
// is the slim title line of a tab that has no title. `centered` keeps the title centered
// (the match page) with the button in the right column.
export function TitleLine({
  title,
  panel,
  centered,
}: {
  title: React.ReactNode;
  panel: HelpPanelKey;
  centered?: boolean;
}) {
  if (centered) {
    return (
      <div className="w-full grid grid-cols-[40px_1fr_40px] items-center">
        <div />
        <div className="min-w-0 text-center">{title}</div>
        <HelpButton panel={panel} />
      </div>
    );
  }
  // A plain string (or nothing) is the slim title line of a tab with no title of its own.
  const slim = !title || typeof title === "string";
  return (
    <div
      className={classnames(
        "w-full flex items-center",
        slim ? "pl-2 mb-2 border-b border-gray-100" : ""
      )}
    >
      <div className="flex-grow min-w-0 text-lg leading-7 text-gray-800">{title}</div>
      <HelpButton panel={panel} />
    </div>
  );
}

export default TitleLine;

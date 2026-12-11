"use client";

import React from "react";

import { followActions, useFollow } from "../home/useFollow";
import { classnames } from "../utils";

// Follow an event (its home page row) or a team (its page). Kept in this browser only.
export function FollowButton({
  kind,
  id,
  compact,
}: {
  kind: "event" | "team";
  id: string | number;
  compact?: boolean;
}) {
  const { follow } = useFollow();
  const on =
    kind === "event" ? follow.events.includes(String(id)) : follow.teams.includes(Number(id));
  const label = on ? "Following" : "Follow";
  const toggle = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (kind === "event") followActions.toggleEvent(String(id));
    else followActions.toggleTeam(Number(id));
  };
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={kind === "event" ? "Follow event" : "Follow team"}
      title={label}
      onClick={toggle}
      className={classnames(
        "flex-none inline-flex items-center justify-center gap-1.5 rounded border text-sm",
        compact ? "w-10 h-10 md:w-9 md:h-9" : "h-9 px-3",
        on
          ? "bg-yellow-50 border-yellow-500 text-yellow-900"
          : "bg-white border-gray-300 text-gray-700 hover:bg-gray-50"
      )}
    >
      <span className={classnames("text-lg leading-none", on ? "text-yellow-600" : "text-gray-400")}>
        {on ? "★" : "☆"}
      </span>
      {!compact && <span>{label}</span>}
    </button>
  );
}

export default FollowButton;

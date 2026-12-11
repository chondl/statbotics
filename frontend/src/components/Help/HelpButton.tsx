"use client";

import React, { useCallback, useRef, useState } from "react";
import { MdHelpOutline } from "react-icons/md";

import { HelpPanelKey } from "../../help/panels";
import HelpPanel from "./HelpPanel";

// The help button: the blue question-mark icon alone. Opens its tab's help panel and
// returns focus to itself when the panel closes.
export function HelpButton({ panel }: { panel: HelpPanelKey }) {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const onClose = useCallback(() => {
    setOpen(false);
    buttonRef.current?.focus();
  }, []);

  return (
    <>
      <button
        ref={buttonRef}
        type="button"
        aria-label="Help"
        title="Help"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(true)}
        className="w-10 h-10 flex-none inline-flex items-center justify-center rounded-lg text-blue-600 hover:bg-blue-50"
      >
        <MdHelpOutline className="w-6 h-6" />
      </button>
      <HelpPanel panel={panel} open={open} onClose={onClose} />
    </>
  );
}

export default HelpButton;

import React from "react";

import { EpaChangeText, formatEpaChange } from "./epaChange";

// Gains green and losses amber, always with a sign: red means the red alliance on this site.
const TREND_COLORS = { up: "var(--up)", down: "var(--down)", flat: "var(--flat)" };

export function EpaChangeValue({ change }: { change: number | null }) {
  return <EpaChangeSpan text={formatEpaChange(change)} />;
}

export function EpaChangeSpan({ text }: { text: EpaChangeText }) {
  return (
    <span style={{ color: TREND_COLORS[text.trend ?? "flat"], fontVariantNumeric: "tabular-nums" }}>
      {text.text}
    </span>
  );
}

export default EpaChangeValue;

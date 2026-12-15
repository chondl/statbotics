"use client";

import React from "react";

import { reportCaughtError } from "../../api/errorReports";
import { MissingLine } from "./parts";

// Keeps a part of the home page that cannot be drawn from its data (a value of a shape the
// page does not expect) from blanking the whole page. Rows the reader opened are remembered,
// so without this one bad card would blank the page on every later visit. The part shows
// the status line in its place, and is drawn again when `resetKey` changes (a new file).
type Props = { resetKey: string; children: React.ReactNode };
type State = { failedKey: string | null };

export class Contain extends React.Component<Props, State> {
  state: State = { failedKey: null };

  static getDerivedStateFromError(): Partial<State> {
    return { failedKey: "" };
  }

  componentDidCatch(error: unknown) {
    this.setState({ failedKey: this.props.resetKey });
    // eslint-disable-next-line no-console
    console.error(error);
    // The keeper never sees an error React caught: it is reported here (F13.6).
    reportCaughtError(error);
  }

  render() {
    const { failedKey } = this.state;
    if (failedKey !== null && (failedKey === "" || failedKey === this.props.resetKey)) {
      return <MissingLine />;
    }
    return this.props.children;
  }
}

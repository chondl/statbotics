import React from "react";

import { Head, Html, Main, NextScript } from "next/document";

import { keeperScript } from "../api/errorReports";
import { earlyHead } from "../api/storage";
import { THEME_SCRIPT } from "../components/ThemeButton";
import { RELEASE_COMMIT } from "../constants";

// Every page's HTML names its release, keeps uncaught errors for the page collector (the
// keeper, requirements F13.6), and starts its first data requests while the page's scripts
// load: a connection hint to the data address and the head script of early reads (contract
// 4.5). The keeper and the head script come before Next's scripts, the keeper first. The theme script sets
// dark mode, when the visitor chose it, before anything is painted.
export default function Document() {
  const { preconnect, script } = earlyHead();
  return (
    <Html lang="en">
      <Head>
        <meta name="statbotics-release" content={RELEASE_COMMIT} />
        <script dangerouslySetInnerHTML={{ __html: keeperScript() }} />
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <link rel="preconnect" href={preconnect} crossOrigin="anonymous" />
        <script dangerouslySetInnerHTML={{ __html: script }} />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}

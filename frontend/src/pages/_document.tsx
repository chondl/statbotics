import React from "react";

import { Head, Html, Main, NextScript } from "next/document";

import { earlyHead } from "../api/storage";

// Every page's HTML starts its first data requests while the page's scripts load: a
// connection hint to the data address and the head script of early reads (contract 4.5),
// both placed before Next's scripts.
export default function Document() {
  const { preconnect, script } = earlyHead();
  return (
    <Html lang="en">
      <Head>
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

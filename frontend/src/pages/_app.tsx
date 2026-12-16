"use client";

import React, { useEffect } from "react";

import type { AppProps } from "next/app";
import Head from "next/head";
import Image from "next/image";
import Link from "next/link";

import { startErrorReports } from "../api/errorReports";
import { installIdleSet } from "../api/idleSet";
import { installIntentReads } from "../api/intentReads";
import { whenContentDrawn } from "../components/ContentDrawn";
import { RELEASE_COMMIT } from "../constants";
import Navbar from "../pagesContent/navbar";
import "../styles/globals.css";

export default function RootLayout({ Component, pageProps }: AppProps) {
  // Intent reads: a link the visitor is about to follow starts its page's first reads.
  useEffect(() => installIntentReads(), []);
  // The idle set: once the first page's content is drawn and the browser is idle, the
  // header pages' first files (src/api/core/idleSet.ts).
  useEffect(() => installIdleSet(), []);

  // The page collector starts once the content is drawn (requirements F13.6): after the
  // window's load event, once the part of the page that shows its content has been drawn
  // and painted (ContentDrawn), or at the bound for a page whose content never draws. Which of
  // the two started it is recorded on the page (`data-collector-start` on the root element:
  // "drawn" or "bound"), where the page suite and a person in the browser's tools read it.
  useEffect(() => {
    const start = () =>
      whenContentDrawn((reason) => {
        document.documentElement.dataset.collectorStart = reason;
        startErrorReports();
      });
    if (document.readyState === "complete") start();
    else window.addEventListener("load", start, { once: true });
    return () => window.removeEventListener("load", start);
  }, []);

  return (
    <div>
      <Head>
        <title>Statbotics</title>
        <meta name="description" content="Modernizing FRC Data Analytics" />

        {/* Open Graph Tags */}
        <meta property="og:title" content="Statbotics" />
        <meta property="og:description" content="Modernizing FRC Data Analytics" />
        <meta property="og:type" content="website" />
        <meta property="og:url" content="https://www.statbotics.io" />
        <meta property="og:image" content="https://www.statbotics.io/og_spline.png" />
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta property="og:logo" content="https://www.statbotics.io/circ_favicon.ico" />

        {/* Favicon */}
        <link rel="icon" href="/favicon.ico" />
      </Head>
      <div className="min-h-screen flex flex-col bg-white text-gray-800">
        <Navbar />
        <Component {...pageProps} />
        <footer className="w-full border-t border-gray-300 text-gray-600 text-center pt-3 pb-2">
          <div className="h-4 sm:h-5 lg:h-6 flex justify-center items-center gap-1 text-xs sm:text-sm lg:text-base">
            Powered by{" "}
            <Link
              href="https://www.thebluealliance.com/"
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-500 hover:underline"
            >
              The Blue Alliance
            </Link>
            <Link
              href="https://www.thebluealliance.com/"
              target="_blank"
              rel="noopener noreferrer"
              className="relative h-4 sm:h-5 lg:h-6 w-4 sm:h-5 lg:w-6 mx-1"
            >
              <Image src="/tba.png" alt="TBA" unoptimized fill className="object-contain" />
            </Link>
            | Sponsored by{" "}
            <Link
              href="https://wcproducts.com/"
              target="_blank"
              rel="noopener noreferrer"
              className="relative ml-1 h-4 w-10 sm:h-5 sm:w-12 lg:h-6 lg:w-16"
            >
              <Image src="/wcp.png" alt="WCP" unoptimized fill className="object-contain" />
            </Link>
            | <span className="text-xs">Release {RELEASE_COMMIT.slice(0, 12)}</span>
          </div>
        </footer>
      </div>
    </div>
  );
}

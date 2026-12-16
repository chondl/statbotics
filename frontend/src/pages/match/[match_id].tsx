"use client";

import React, { useEffect, useState } from "react";

import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { Keyed, resultFor } from "../../api/core/keyed";
import { getMatch } from "../../api/match";
import ContentDrawn from "../../components/ContentDrawn";
import DataStatus from "../../components/DataStatus";
import { matchPageTitle } from "../../components/matchNames";
import SiteLayout from "../../layouts/siteLayout";
import EpaChangeSection from "../../pagesContent/match/[match_id]/epaChangeSection";
import { useEventFile } from "../../pagesContent/match/[match_id]/eventContext";
import MatchHeader from "../../pagesContent/match/[match_id]/header";
import ImageRow from "../../pagesContent/match/[match_id]/imageRow";
import Summary from "../../pagesContent/match/[match_id]/summary";
import MatchTable from "../../pagesContent/match/[match_id]/table";
import Video from "../../pagesContent/match/[match_id]/video";
import NotFound from "../../pagesContent/shared/notFound";
import { MatchData } from "../../types/data";

const InnerPage = () => {
  const router = useRouter();
  const { match_id } = router.query;
  const [result, setResult] = useState<Keyed<Fetched<MatchData>> | null>(null);

  useEffect(() => {
    if (!router.isReady || !match_id || result?.key === match_id) return;
    const key = match_id as string;
    getMatch(key).then((fetched) => setResult({ key, fetched }));
  }, [router.isReady, match_id, result]);

  const fetched = resultFor(result, match_id);
  const loaded = fetched?.status === "ok" ? fetched.data : null;
  const eventData = useEventFile(loaded?.match?.event);

  useEffect(() => {
    if (loaded?.match && loaded.match.key === match_id) {
      document.title = matchPageTitle(loaded.match, `${loaded.year.year} ${loaded.event.name}`);
    } else if (match_id) {
      document.title = `${match_id} - Statbotics`;
    }
  }, [match_id, loaded]);

  if (fetched?.status === "missing") {
    return <DataStatus result={fetched} />;
  }
  if (fetched?.status !== "ok") {
    // Shown while the match is read too; only a known answer is the page's content.
    return (
      <>
        {fetched?.status === "not_found" && <ContentDrawn />}
        <NotFound type="Match" />
      </>
    );
  }
  const data = fetched.data;

  return (
    <div className="w-full h-full p-4">
      <ContentDrawn />
      <div className="container mx-auto">
        <MatchHeader data={data} eventData={eventData} />
        <div className="w-full flex flex-row flex-wrap justify-center">
          <Summary data={data} />
          <EpaChangeSection data={data} alliances={eventData?.alliances} />
          <MatchTable data={data} />
          <ImageRow data={data} />
          <Video video={data.match.video} />
        </div>
      </div>
    </div>
  );
};

const Page = () => {
  return (
    <SiteLayout>
      <InnerPage />
    </SiteLayout>
  );
};

export default Page;

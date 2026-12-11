"use client";

import React, { useEffect, useState } from "react";

import { useRouter } from "next/router";

import { getMatch } from "../../api/match";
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
  const [data, setData] = useState<MatchData | undefined>();

  useEffect(() => {
    const fetchMatchData = async () => {
      if (!match_id || data?.match?.key == match_id) return;

      try {
        const matchData = await getMatch(match_id as string);
        setData(matchData);
      } catch (error) {
        console.error("Error fetching match data:", error);
      }
    };

    fetchMatchData();
  }, [match_id, data]);

  const eventData = useEventFile(data?.match?.event);

  useEffect(() => {
    if (data?.match && data.match.key === match_id) {
      document.title = matchPageTitle(data.match, `${data.year.year} ${data.event.name}`);
    } else if (match_id) {
      document.title = `${match_id} - Statbotics`;
    }
  }, [match_id, data]);

  if (!data) {
    return <NotFound type="Match" />;
  }

  return (
    <div className="w-full h-full p-4">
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

"use client";

import { useEffect, useState } from "react";
import { BsTwitch } from "react-icons/bs";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { Keyed, resultFor } from "../../api/core/keyed";
import { getEvent } from "../../api/event";
import DataStatus from "../../components/DataStatus";
import SiteLayout from "../../layouts/siteLayout";
import Tabs from "../../pagesContent/event/[event_id]/tabs";
import NotFound from "../../pagesContent/shared/notFound";
import { EventData } from "../../types/data";
import { formatEventName } from "../../utils";

const InnerPage = () => {
  const router = useRouter();
  const { event_id } = router.query;

  const [result, setResult] = useState<Keyed<Fetched<EventData>> | null>(null);

  useEffect(() => {
    if (!router.isReady || !event_id || result?.key === event_id) return;
    const key = event_id as string;
    getEvent(key).then((fetched) => setResult({ key, fetched }));
  }, [router.isReady, event_id, result]);

  useEffect(() => {
    if (event_id) {
      document.title = `${event_id} - Statbotics`;
    }
  }, [event_id]);

  const fetched = resultFor(result, event_id);
  if (fetched?.status === "missing") {
    return <DataStatus result={fetched} />;
  }
  if (fetched?.status !== "ok") {
    return <NotFound type="Event" />;
  }
  const data = fetched.data;

  const truncatedEventName = formatEventName(data.event.name, 30);
  const status = data.event.status;

  return (
    <div className="w-full h-full flex-grow flex flex-col pt-4 md:pt-8 md:pb-4 md:px-4">
      <div className="w-full flex flex-wrap items-center justify-center mb-4 gap-4">
        <p className="text-2xl lg:text-3xl max-w-full">
          {data.year.year} {truncatedEventName}
        </p>
        <div className="flex">
          <Link
            href={`https://www.thebluealliance.com/event/${event_id}`}
            rel="noopener noreferrer"
            target="_blank"
          >
            <Image src="/tba.png" alt="TBA" height={28} width={28} />
          </Link>

          {status === "Ongoing" && (
            <Link
              href={`https://www.thebluealliance.com/gameday/${event_id}`}
              rel="noopener noreferrer"
              target="_blank"
              className="ml-2 text-sm"
              style={{ color: "#9146FD" }}
            >
              <BsTwitch className="text-2xl" size={28} />
            </Link>
          )}
        </div>
      </div>
      <Tabs eventId={event_id as string} year={data.year.year} data={data} />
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

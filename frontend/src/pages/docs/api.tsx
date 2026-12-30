import React, { useEffect } from "react";

import Link from "next/link";

import { PUBLIC_API_URL, REPO_URL } from "../../constants";
import PageLayout from "../../layouts/blogLayout";

// The API page: documentation for people who build apps on the public API.
// Static text, no data reads.

const requestStyle: React.CSSProperties = { whiteSpace: "pre-wrap", overflowWrap: "anywhere" };

const Request = ({ children }: { children: React.ReactNode }) => (
  <pre style={requestStyle}>{children}</pre>
);

const TEAM_EVENT_EXAMPLE = `{
  "team": 4414,
  "team_name": "HighTide",
  "event": "2026cascmp",
  "epa": {
    "total_points": 340.65,
    "breakdown": {
      "auto_points": 72.65,
      "teleop_points": 192.77,
      "endgame_points": 75.23,
      ...
    }
  },
  "record": { "qual": { "wins": 12, "losses": 0, "rank": 1, ... } },
  ...
}`;

const MIGRATION_EXAMPLE = `epa = team["epa"]["total_points"]["mean"]   # before June 2026
epa = team["epa"]["total_points"]           # now`;

const PYTHON_EXAMPLE = `import statbotics

sb = statbotics.Statbotics()
sb.BASE_URL = "${PUBLIC_API_URL}"
teams = sb.get_team_events(event="2026cascmp", limit=1000)`;

// Changes to fields and values, newest first.
const CHANGES: { date: string; items: React.ReactNode[] }[] = [
  {
    date: "December 2026",
    items: [
      <>
        <code>district=norcal</code> and <code>district=socal</code> are accepted by{" "}
        <code>/v3/teams</code>, <code>/v3/team_years</code>, <code>/v3/events</code>,{" "}
        <code>/v3/team_events</code> and <code>/v3/matches</code>: California teams and events in
        the northern or southern half.
      </>,
      <>
        Teams gain <code>city</code>, <code>postal_code</code> and <code>ca_half</code>; team
        seasons gain <code>ca_half</code> and, for California teams, <code>epa.ranks.ca_half</code>;
        events gain <code>ca_half</code>. Its values are <code>&quot;norcal&quot;</code>,{" "}
        <code>&quot;socal&quot;</code> and <code>null</code>.
      </>,
      <>
        Events gain <code>timezone</code>, <code>playoff_type</code>, <code>first_event_code</code>,{" "}
        <code>webcasts</code>, <code>city</code> and <code>display_status_str</code>.
      </>,
      <>
        Matches gain <code>display_name</code> (&quot;Playoff Match 4&quot;),{" "}
        <code>playoff_round</code>, <code>bracket</code>, <code>red_alliance</code> and{" "}
        <code>blue_alliance</code>. <code>match_name</code> is unchanged.
      </>,
      <>
        Team events: <code>record.elim.alliance</code> and <code>record.elim.is_captain</code> are
        filled in for every team on a playoff alliance.
      </>,
    ],
  },
];

const Page = () => {
  useEffect(() => {
    document.title = "API - Statbotics";
  }, []);

  return (
    <PageLayout
      title="Statbotics API"
      lead="The Statbotics API is free and needs no key. Send an ordinary HTTPS GET request; every answer is JSON."
    >
      <h3>Base address</h3>
      <Request>{PUBLIC_API_URL}</Request>
      <p>
        The <Link href="/docs/rest">API reference</Link> lists every request and every field, and
        lets you try each request in the browser.
      </p>

      <h3>All teams at an event, in one request</h3>
      <Request>GET /v3/team_events?event=2026cascmp&amp;limit=1000</Request>
      <p>
        This returns one record per team at the event: its EPA, the EPA breakdown into auto, teleop,
        endgame and the season&apos;s scoring parts, its win-loss record and its rank at the event.
        It replaces one request per team. For the 60 teams at the 2026 FIRST California Southern
        State Championship the answer is 71 KB, or 10 KB compressed.
      </p>
      <pre>{TEAM_EVENT_EXAMPLE}</pre>

      <h3>All matches at an event, in one request</h3>
      <Request>GET /v3/matches?event=2026cascmp&amp;limit=1000</Request>
      <p>
        This returns one record per match: the teams on each alliance, the prediction made before
        the match, the final score, and each alliance&apos;s score breakdown into auto, teleop,
        endgame, ranking points and the season&apos;s scoring parts. Use it to check your
        scouts&apos; totals against the official ones. For the same event the answer holds 135
        matches: 776 KB, or 95 KB compressed.
      </p>
      <p>
        Results for single robots, such as which robot climbed, are not in it. The Blue Alliance has
        them.
      </p>
      <p>
        Use any event key in place of <code>2026cascmp</code>. The key is the last part of the
        address of every event page on this site. A request returns at most 1000 records; to get
        more, repeat it with <code>offset=1000</code>, then <code>offset=2000</code>, and so on.
      </p>

      <h3>Please use it considerately</h3>
      <p>
        Each client can have 4 requests in progress at once and make 600 requests a minute. More
        than 4 at once wait their turn for up to 30 seconds. A request over either limit is
        answered with status 429; if the answer has a <code>Retry-After</code> header, wait that
        many seconds before you try again. The rate limit is subject to change in the future.
      </p>
      <p>The API runs on one small server that a team pays for. Please:</p>
      <ul>
        <li>use the event-wide requests above instead of one request per team or per match;</li>
        <li>
          keep a copy of what you fetched. Older seasons do not change, so fetch them once and keep
          the answer;
        </li>
        <li>
          accept compressed answers. Most HTTP libraries do this by default, and it makes match data
          eight times smaller;
        </li>
        <li>make large downloads one request at a time, not many at once;</li>
        <li>
          send a <code>User-Agent</code> header that names your app.
        </li>
      </ul>

      <h3>The mirror is staying</h3>
      <p>
        The original Statbotics site, statbotics.io, has been down or showing errors since
        summer 2026. FRC Team 6238, the Popcorn Penguins, runs this copy of Statbotics. 6238 intends to keep the site and this API running
        at these addresses in future seasons. If an address or a field has to change, this page will
        say so first.
      </p>

      <h3>Moving from api.statbotics.io</h3>
      <p>
        Change the base address. The original API changed its answers in June 2026, and the mirror
        answers exactly as the original API does today.
      </p>
      <p>
        If your app was written before June 2026, <code>epa.total_points</code> is now a number
        where it used to be an object with <code>mean</code> and <code>sd</code>, so read{" "}
        <code>total_points</code> where you read <code>total_points.mean</code>.{" "}
        <code>epa.conf</code> is gone.
      </p>
      <pre>{MIGRATION_EXAMPLE}</pre>
      <p>
        With the Python package <code>statbotics</code>, set the address once after creating the
        client:
      </p>
      <pre>{PYTHON_EXAMPLE}</pre>

      <h3>What changes</h3>
      {CHANGES.map((change) => (
        <div key={change.date}>
          <h4>{change.date}</h4>
          <ul>
            {change.items.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </div>
      ))}

      <h3>Questions and problems</h3>
      <p>
        GitHub issues are the best way to reach the maintainers:{" "}
        <Link href={`${REPO_URL}/issues`}>{REPO_URL.replace("https://", "")}/issues</Link>.
      </p>
    </PageLayout>
  );
};

export default Page;

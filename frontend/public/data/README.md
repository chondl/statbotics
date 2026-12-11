# Static data files

## colos.json

Cloudflare data center codes (the `colo` value of `/cdn-cgi/trace`, an airport code) to
`[latitude, longitude]`, rounded to two decimals. The home page reads it once to place a
visitor at the city of the data center serving them, for its "nearest events" rule.

- Source: Cloudflare's public list of its data centers, `https://speed.cloudflare.com/locations`
  (fields `iata`, `lat`, `lon`). That address answers 403 to a request without a browser
  user agent; it answered with a browser user agent.
- Fetched: Fri 2026-12-11 07:53 UTC (Thu 2026-12-10 23:53 PT). 311 data centers.
- Remake it when a visitor's data center is missing from the table (the page then opens
  rows for follows only): fetch the list again and keep `{iata: [lat, lon]}`, keys sorted.

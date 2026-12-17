# The server's own latency lines, Tue 12-15 to Wed 12-16

Output of `make api-latency` (from the deploy rig), read Wed 2026-12-16 10:45 PT. The
latency lines began Tue 12-15 about 17:50 PT, so the period holds 32,206 public API
requests. Times are Pacific. It backs the as-built figures of
[the design](../../specs/2026-12-16-server-on-cloudflare-design.md).

```
API latency, last 24 h:
Durations are the server's: from when it first saw each request to its answer's last byte; a request read after a loop stall counts the whole stall (an upper bound).
Left out: time before the request reached the process and requests never answered. Cloud Run's request log remains the measure of what the client saw.
family                requests    median       90%       99%       max    4xx    5xx    429 after stall
public API              32,206    0.13 s    0.40 s    19.1 s    39.2 s   0.0%   1.0%   0.0%       2,293
team                        36    0.03 s     6.0 s    30.7 s    31.1 s   2.8%   0.0%   0.0%           8
teams                        2    0.00 s    0.01 s    0.01 s    0.01 s  50.0%   0.0%   0.0%           0
team_year               13,851    0.13 s    0.30 s     3.8 s    32.6 s   0.0%   0.4%   0.0%         805
event                      127    0.04 s    10.5 s    29.6 s    34.4 s   1.6%   3.1%   0.0%          16
team_event               7,833    0.04 s    0.26 s    17.8 s    38.5 s   0.0%   0.0%   0.0%         682
match                   10,192    0.19 s    0.50 s    24.9 s    39.2 s   0.0%   1.9%   0.0%         772
year                       165    0.03 s    0.23 s     8.4 s    13.1 s   1.8%  28.5%   0.0%          10
noteworthy                   6    0.05 s     3.0 s     3.4 s     3.4 s  16.7%  16.7%   0.0%           0
upcoming                     6    0.02 s    0.03 s    0.04 s    0.04 s  66.7%  16.7%   0.0%           0
info                        24     1.7 s    18.2 s    23.1 s    23.7 s   0.0%   0.0%   0.0%           5
failure_check              243     1.5 s     1.9 s     4.8 s    18.7 s   0.0%   0.0%   0.0%           8
pipeline                   195    0.87 s    14.4 s     156 s     218 s   0.0%   0.0%   0.0%           6
docs                        45    0.03 s    0.05 s    0.13 s    0.15 s   0.0%   0.0%   0.0%           1
other                       27    0.03 s    0.05 s    0.20 s    0.24 s 100.0%   0.0%   0.0%           1
by state (open: a pipeline run open on the instance when the request arrived):
family                requests    median       90%       99%       max    4xx    5xx    429 after stall
public API open            746    0.17 s    0.72 s    12.9 s    19.1 s   0.0%   3.6%   0.0%          74
public API none         31,460    0.13 s    0.40 s    19.1 s    39.2 s   0.0%   0.9%   0.0%       2,219
team open                    1    0.01 s    0.01 s    0.01 s    0.01 s   0.0%   0.0%   0.0%           0
team none                   35    0.04 s     6.2 s    30.7 s    31.1 s   2.9%   0.0%   0.0%           8
teams none                   2    0.00 s    0.01 s    0.01 s    0.01 s  50.0%   0.0%   0.0%           0
team_year open             295    0.16 s    0.49 s    16.1 s    19.1 s   0.0%   0.0%   0.0%          32
team_year none          13,556    0.13 s    0.29 s     3.6 s    32.6 s   0.0%   0.4%   0.0%         773
event open                   1    0.01 s    0.02 s    0.03 s    0.03 s   0.0%   0.0%   0.0%           0
event none                 126    0.04 s    10.7 s    29.6 s    34.4 s   1.6%   3.2%   0.0%          16
team_event open            190    0.11 s    0.48 s     2.3 s     2.9 s   0.0%   0.0%   0.0%          20
team_event none          7,643    0.04 s    0.25 s    18.1 s    38.5 s   0.0%   0.0%   0.0%         662
match open                 255    0.22 s     1.2 s     4.4 s    18.3 s   0.0%  10.2%   0.0%          22
match none               9,937    0.19 s    0.50 s    25.0 s    39.2 s   0.0%   1.7%   0.0%         750
year open                    4    0.03 s    0.37 s    0.44 s    0.44 s   0.0%  25.0%   0.0%           0
year none                  161    0.03 s    0.23 s     8.5 s    13.1 s   1.9%  28.6%   0.0%          10
noteworthy none              6    0.05 s     3.0 s     3.4 s     3.4 s  16.7%  16.7%   0.0%           0
upcoming none                6    0.02 s    0.03 s    0.04 s    0.04 s  66.7%  16.7%   0.0%           0
info open                    2     1.2 s     1.3 s     1.3 s     1.3 s   0.0%   0.0%   0.0%           0
info none                   22     1.8 s    18.7 s    23.2 s    23.7 s   0.0%   0.0%   0.0%           5
failure_check open           3     1.8 s     2.9 s     3.3 s     3.3 s   0.0%   0.0%   0.0%           1
failure_check none         240     1.5 s     1.9 s     4.8 s    18.7 s   0.0%   0.0%   0.0%           7
pipeline open                4    0.05 s    0.56 s    0.60 s    0.61 s   0.0%   0.0%   0.0%           0
pipeline none              191    0.87 s    14.9 s     158 s     218 s   0.0%   0.0%   0.0%           6
docs open                    1    0.00 s    0.00 s    0.00 s    0.00 s   0.0%   0.0%   0.0%           0
docs none                   44    0.03 s    0.05 s    0.13 s    0.15 s   0.0%   0.0%   0.0%           1
other open                   3    0.00 s    0.00 s    0.00 s    0.00 s 100.0%   0.0%   0.0%           0
other none                  24    0.03 s    0.05 s    0.21 s    0.24 s 100.0%   0.0%   0.0%           1
loop stalled: 1,483 s in 4,443 stalls (the heartbeat late by 0.1 s or more)
slowest requests (at most 20):
  Wed 12-16 06:51 PT    39.2 s  200  /v3/matches?year=2026&limit=1000&offset=21000  32 in flight
  Wed 12-16 06:51 PT    38.5 s  200  /v3/team_events?year=2026&limit=1000&offset=1000  31 in flight
  Wed 12-16 06:51 PT    38.1 s  200  /v3/matches?year=2026&limit=1000&offset=2000  30 in flight
  Wed 12-16 06:51 PT    37.5 s  200  /v3/team_events?year=2026&limit=1000&offset=11000  29 in flight
  Wed 12-16 06:51 PT    37.3 s  200  /v3/team_events?year=2026&limit=1000&offset=10000  28 in flight
  Wed 12-16 06:51 PT    37.2 s  200  /v3/matches?year=2026&limit=1000&offset=17000  27 in flight
  Wed 12-16 06:51 PT    36.3 s  200  /v3/matches?year=2026&limit=1000&offset=15000  26 in flight
  Wed 12-16 06:51 PT    35.5 s  200  /v3/team_events?year=2026&limit=1000&offset=5000  25 in flight
  Wed 12-16 06:51 PT    35.4 s  200  /v3/matches?year=2026&limit=1000&offset=20000  24 in flight
  Wed 12-16 06:51 PT  up to 34.8 s (33.0 s behind a stall)  200  /v3/team_events?team=9985&year=2026  4 in flight
  Wed 12-16 06:51 PT  up to 34.8 s (33.0 s behind a stall)  200  /v3/matches?year=2026&limit=1000&offset=13000  3 in flight
  Wed 12-16 06:51 PT    34.4 s  200  /v3/events?year=2026&limit=1000&offset=0  23 in flight
  Wed 12-16 06:51 PT    34.3 s  200  /v3/matches?year=2026&limit=1000&offset=23000  22 in flight
  Wed 12-16 06:51 PT  up to 34.1 s (33.0 s behind a stall)  200  /v3/matches?year=2026&limit=1000&offset=23000  2 in flight
  Wed 12-16 06:51 PT  up to 33.7 s (33.0 s behind a stall)  200  /v3/team_events?year=2026&limit=1000&offset=11000  1 in flight
  Wed 12-16 06:51 PT    33.6 s  200  /v3/matches?year=2026&limit=1000&offset=8000  21 in flight
  Wed 12-16 06:51 PT  up to 33.4 s (33.0 s behind a stall)  200  /v3/matches?year=2026&limit=1000&offset=16000  0 in flight
  Wed 12-16 06:51 PT    32.7 s  200  /v3/team_events?year=2026&limit=1000&offset=7000  20 in flight
  Wed 12-16 05:34 PT  up to 32.6 s (12.4 s behind a stall)  200  /v3/team_years?team=10587&year=2026  0 in flight
  Wed 12-16 06:51 PT    32.5 s  200  /v3/matches?year=2026&limit=1000&offset=16000  19 in flight
stalls:
  Tue 12-15 17:53 PT  19 s  no run  [Filtered]
  Tue 12-15 18:10 PT  11 s  no run  src/db_duckdb/main.py:143 _execute_read | src/db_duckdb/main.py:180 _query | src/db_duckdb/main.py:448 get_matches
  Tue 12-15 18:33 PT  13 s  no run  enum.py:193 __get__ | pydantic/type_adapter.py:572 dump_python | fastapi/_compat.py:141 serialize
  Tue 12-15 18:38 PT  19 s  no run  [Filtered]
  Tue 12-15 18:39 PT  20 s  no run  [Filtered]
  Tue 12-15 18:43 PT  10 s  no run  src/db_duckdb/main.py:143 _execute_read | src/db_duckdb/main.py:180 _query | src/db_duckdb/main.py:448 get_matches
  Tue 12-15 18:51 PT  16 s  no run  src/db_duckdb/main.py:143 _execute_read | src/db_duckdb/main.py:180 _query | src/db_duckdb/main.py:448 get_matches
  Tue 12-15 18:51 PT  19 s  no run  [Filtered]
  Tue 12-15 19:26 PT  18 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Tue 12-15 19:56 PT  19 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Tue 12-15 21:44 PT  16 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Tue 12-15 22:02 PT  20 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Tue 12-15 22:46 PT  15 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Wed 12-16 01:50 PT  18 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Wed 12-16 01:54 PT  17 s  no run  ssl.py:1395 do_handshake | ssl.py:1117 _create | ssl.py:517 wrap_socket
  Wed 12-16 05:33 PT  14 s  no run  enum.py:193 __get__ | pydantic/type_adapter.py:572 dump_python | fastapi/_compat.py:141 serialize
  Wed 12-16 05:33 PT  26 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Wed 12-16 05:34 PT  9 s  no run  json/decoder.py:353 raw_decode | json/decoder.py:337 decode | json/__init__.py:346 loads
  Wed 12-16 06:01 PT  8 s  no run  src/db/models/main.py:17 from_dict | src/db_duckdb/schema.py:79 from_row | src/db_duckdb/main.py:189 <listcomp>
  Wed 12-16 06:02 PT  7 s  no run  enum.py:193 __get__ | pydantic/type_adapter.py:572 dump_python | fastapi/_compat.py:141 serialize
  Wed 12-16 06:17 PT  7 s  no run  src/db_duckdb/main.py:148 _execute_read | src/db_duckdb/main.py:185 _query | src/db_duckdb/main.py:453 get_matches
  Wed 12-16 06:17 PT  21 s  no run  socket.py:718 readinto | http/client.py:298 _read_status | http/client.py:337 begin
  Wed 12-16 06:47 PT  8 s  no run  src/db_duckdb/main.py:189 _query | src/db_duckdb/main.py:289 get_team_years | src/api/team_year.py:55 get_team_years_cached
  Wed 12-16 06:50 PT  6 s  no run  src/db_duckdb/main.py:189 <listcomp> | src/db_duckdb/main.py:188 _query | src/db_duckdb/main.py:390 get_team_events
  Wed 12-16 06:51 PT  33 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Wed 12-16 08:33 PT  17 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Wed 12-16 09:16 PT  18 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
  Wed 12-16 10:01 PT  17 s  no run  src/db_duckdb/main.py:183 _execute_read | src/db_duckdb/main.py:220 _query | src/db_duckdb/main.py:488 get_matches
  Wed 12-16 10:02 PT  25 s  no run  ssl.py:1179 read | ssl.py:1327 recv_into | socket.py:718 readinto
gaps (no summary line from any instance):
  Tue 12-15 10:50 PT, 84 intervals (420 min)
```

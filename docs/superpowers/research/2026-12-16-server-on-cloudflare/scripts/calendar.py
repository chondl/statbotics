"""Count 2026's match days (days within an event's dates) and days on which an event is live.
Usage: python3 calendar.py SEASON_DIR  (SEASON_DIR holds 2026's events.parquet and matches.parquet)."""
import sys
import duckdb

SEASON_DIR = sys.argv[1]
p = SEASON_DIR.rstrip('/') + '/'
c=duckdb.connect()
c.sql(f"""create table d as select key, type='offseason' as off, num_teams, unnest(generate_series(cast(start_date as date), cast(end_date as date), interval 1 day)) as dy from read_parquet('{p}events.parquet')""")
print(c.sql("select off, count(distinct dy) days_with_an_event, count(*) event_days from d group by off").fetchall())
print(c.sql("select off, max(n), median(n) from (select off, dy, count(*) n from d group by off, dy) group by off").fetchall())
print(c.sql("select off, dayname(dy) wd, count(*) from d group by all order by 1,3 desc").fetchall())
print(c.sql("select off, count(distinct date_trunc('week', dy)) as n_weeks from d group by off").fetchall())
print(c.sql(f"select count(*) from read_parquet('{p}matches.parquet')").fetchall())
print(c.sql(f"select e.type='offseason' off, count(*) from read_parquet('{p}matches.parquet') m, read_parquet('{p}events.parquet') e where m.event=e.key group by 1").fetchall())
# Days on which an event is live: the live window runs from 14 h before the first day to 84 h
# after the last (UTC), so each event's dates are widened by one day before and four after.
c.sql(f"""create table live as select key, type='offseason' as off, unnest(generate_series(cast(start_date as date) - interval 1 day, cast(end_date as date) + interval 4 day, interval 1 day)) as dy from read_parquet('{p}events.parquet')""")
print("live days, all events:", c.sql("select count(distinct dy) from live").fetchall())
print("live days by part:", c.sql("select off, count(distinct dy) from live group by off order by off").fetchall())

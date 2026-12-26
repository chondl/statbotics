"""`python -m matchday.stand_in`: the stand-in for TBA as a service (Cloud Run service
`statbotics-matchday-tba`, from production's image).

Its settings, every one required (a missing or empty one stops it naming it):

- `STAND_IN_KEY`: the key a request must carry in `X-TBA-Auth-Key` (the secret
  `matchday-tba-key`);
- `STAND_IN_RECORDING`: the main recording's location, `gs://statbotics-matchday-inputs/recordings/2026/`;
- `STAND_IN_PAST_RECORDINGS`: the past seasons' recordings, comma-separated locations
  (`gs://statbotics-matchday/recordings/2025/`), or `none` for none (`past_locations`);
- `STAND_IN_DISTURBANCES`: the run's disturbances (JSON, `timeline.parse_disturbances`);
- `CLOCK_PLAN`: the run's clock plan (JSON, `src.clock.parse_plan`);
- `PORT`: the port to listen on (Cloud Run sets it).
"""
import os
import sys
from typing import Tuple

from src.settings import BadSetting, MissingSetting

NAMES = ("STAND_IN_KEY", "STAND_IN_RECORDING", "STAND_IN_PAST_RECORDINGS", "STAND_IN_DISTURBANCES", "CLOCK_PLAN",
         "PORT")
NONE = "none"


def past_locations(text: str) -> Tuple[str, ...]:
    """`STAND_IN_PAST_RECORDINGS` read: `none` is no past recording; otherwise each
    comma-separated location, none of them empty."""
    if text == NONE:
        return ()
    locations = tuple(part.strip() for part in text.split(","))
    # `none` beside a location, or spelt otherwise, is a mistake, not a folder of that name.
    if any(loc == "" or loc.lower() == NONE for loc in locations):
        raise BadSetting(f"STAND_IN_PAST_RECORDINGS: {text!r} is not `none` nor locations separated by commas")
    return locations


def main() -> int:
    missing = [n for n in NAMES if n not in os.environ or os.environ[n] == ""]
    if missing:
        raise MissingSetting(f"the stand-in needs {', '.join(missing)}")
    import uvicorn

    from matchday.recording import Recording
    from matchday.stand_in.app import StandIn, make_app
    from matchday.stand_in.timeline import parse_disturbances
    from src.clock import parse_plan

    location = os.environ["STAND_IN_RECORDING"]
    past = past_locations(os.environ["STAND_IN_PAST_RECORDINGS"])
    stand_in = StandIn(os.environ["STAND_IN_KEY"], parse_plan(os.environ["CLOCK_PLAN"]),
                       parse_disturbances(os.environ["STAND_IN_DISTURBANCES"]),
                       opener=lambda: Recording.open(location),
                       past_opener=lambda: tuple(Recording.open(p) for p in past))
    print(f"stand-in: opening {location}; past seasons: {', '.join(past) if past else NONE}",
          file=sys.stderr, flush=True)
    uvicorn.run(make_app(stand_in), host="0.0.0.0", port=int(os.environ["PORT"]), log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

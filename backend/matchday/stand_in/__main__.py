"""`python -m matchday.stand_in`: the stand-in for TBA as a service (Cloud Run service
`statbotics-matchday-tba`, from production's image).

Its settings, every one required (a missing one stops it naming it):

- `STAND_IN_KEY`: the key a request must carry in `X-TBA-Auth-Key` (the secret
  `matchday-tba-key`);
- `STAND_IN_RECORDING`: the recording's location, `gs://statbotics-matchday-inputs/recordings/2026/`;
- `STAND_IN_DISTURBANCES`: the run's disturbances (JSON, `timeline.parse_disturbances`);
- `CLOCK_PLAN`: the run's clock plan (JSON, `src.clock.parse_plan`);
- `PORT`: the port to listen on (Cloud Run sets it).
"""
import os
import sys

from src.settings import MissingSetting

NAMES = ("STAND_IN_KEY", "STAND_IN_RECORDING", "STAND_IN_DISTURBANCES", "CLOCK_PLAN", "PORT")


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
    stand_in = StandIn(os.environ["STAND_IN_KEY"], parse_plan(os.environ["CLOCK_PLAN"]),
                       parse_disturbances(os.environ["STAND_IN_DISTURBANCES"]),
                       opener=lambda: Recording.open(location))
    print(f"stand-in: opening {location}", file=sys.stderr, flush=True)
    uvicorn.run(make_app(stand_in), host="0.0.0.0", port=int(os.environ["PORT"]), log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

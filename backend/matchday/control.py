"""How the conductor stops and starts the watcher in a watcher run (the watcher's design
details, "The stand-in's posting scenario" and "The rehearsal's rules for the watcher", rule
7): `stop` and `start` around the stopped stretch, and one deliberate `restart`
mid-afternoon. Each control answers `(status, detail)`: the HTTP status of the call that did
it (None when no answer came, or when no call is made) and what was asked.

- `JobControl` (`PIPELINE=watcher`, the watcher a Cloud Run job of the rehearsal): `stop`
  cancels the job's running executions, `start` runs the job, `restart` does both, through
  Cloud Run's interface (`run.googleapis.com/v2`) with the conductor's own account's token
  from the metadata server. With no starter, nothing asks TBA while the job is stopped.
- `StarterControl` (`PIPELINE=watcher-cloudflare`, the rehearsal's containers through the
  starter): `POST {starter}/rehearsal/{action}` with the starter's rehearsal token. The
  stopped stretch is the grant's calendar for the rehearsal (`WITHOUT_PLAY`): `stop`, sent
  once the stretch has begun, answers 200 when the grant has asked the watcher kept for the
  watch day to stop (or none runs), and `start`, sent once it has ended, 200 when a watcher
  runs again; either answers 409 when the grant's calendar is not yet past the edge.
  `restart` stops the running instance at once, and the grant starts a new one as after a
  host restart. The requests and answers are settled in
  `backend/tests/data/watcher_grant_contract.json` ("rehearsal_controls").

Every name is the rehearsal's own: a job not named `statbotics-matchday…` is refused before
any call.
"""
import json
from typing import Callable, Optional, Tuple

RUN_API = "https://run.googleapis.com/v2"
TOKEN_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-account/token"
TIMEOUT_S = 30.0
ACTIONS = ("stop", "start", "restart")

Result = Tuple[Optional[int], str]


def rehearsal_job(name: str) -> str:
    if not (name == "statbotics-matchday" or name.startswith("statbotics-matchday-")):
        raise ValueError(f"control: {name!r} is not a rehearsal job (statbotics-matchday…)")
    return name


class JobControl:
    """The watcher as a Cloud Run job. `http` is the conductor's transport
    (`(method, url, headers, timeout) -> Answer`)."""

    def __init__(self, project: str, region: str, job: str, http: Callable, user_agent: str) -> None:
        self.base = f"{RUN_API}/projects/{project}/locations/{region}/jobs/{rehearsal_job(job)}"
        self.http, self.user_agent = http, user_agent

    def _headers(self) -> dict:
        answer = self.http("GET", TOKEN_URL, {"metadata-flavor": "Google"}, TIMEOUT_S)
        if answer.status != 200:
            raise RuntimeError(f"control: the metadata server answered {answer.status} for a token")
        return {"authorization": f"Bearer {json.loads(answer.body)['access_token']}", "user-agent": self.user_agent}

    def _stop(self) -> Result:
        headers = self._headers()
        listed = self.http("GET", f"{self.base}/executions", headers, TIMEOUT_S)
        if listed.status != 200:
            return listed.status, "the job's executions could not be listed"
        running = [e["name"] for e in json.loads(listed.body).get("executions", []) if not e.get("completionTime")]
        status: Optional[int] = 200
        for name in running:
            cancelled = self.http("POST", f"{RUN_API}/{name}:cancel", headers, TIMEOUT_S)
            if cancelled.status != 200:
                status = cancelled.status
        return status, f"cancelled {len(running)} running execution(s) of {self.base.rsplit('/', 1)[1]}"

    def _start(self) -> Result:
        answer = self.http("POST", f"{self.base}:run", self._headers(), TIMEOUT_S)
        return answer.status, f"ran {self.base.rsplit('/', 1)[1]}"

    def __call__(self, action: str) -> Result:
        if action == "stop":
            return self._stop()
        if action == "start":
            return self._start()
        if action == "restart":
            stopped, said = self._stop()
            if stopped != 200:
                return stopped, said
            started, ran = self._start()
            return started, f"{said}; {ran}"
        raise ValueError(f"control: no action {action!r}; the actions are {ACTIONS}")


class StarterControl:
    """The watcher in the rehearsal's containers, through the starter at `url`."""

    def __init__(self, url: str, token: str, http: Callable, user_agent: str) -> None:
        self.url, self.token, self.http, self.user_agent = url.rstrip("/"), token, http, user_agent

    SAID = {
        "stop": "the starter asked to stop the watcher kept for the watch day (its calendar in the stretch without play)",
        "start": "the starter asked to keep a watcher running (its calendar a watch day again)",
        "restart": "the starter asked to stop the running instance",
    }

    def __call__(self, action: str) -> Result:
        if action not in ACTIONS:
            raise ValueError(f"control: no action {action!r}; the actions are {ACTIONS}")
        answer = self.http("POST", f"{self.url}/rehearsal/{action}",
                           {"authorization": f"Bearer {self.token}", "user-agent": self.user_agent}, TIMEOUT_S)
        return answer.status, self.SAID[action]

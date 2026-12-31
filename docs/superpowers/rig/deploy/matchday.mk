# ------------------------------ THE MATCH-DAY REHEARSAL ------------------------------
# The rehearsal's targets (docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md;
# the units in docs/superpowers/plans/2026-12-21-match-day-rehearsal-plan.md), included by
# the Makefile. Each target calls the script its unit owns. Its names are in
# backend/matchday/matchday.env, inside the image, so the rehearsal's jobs read the same file;
# the Makefile includes it, as the rehearsal Worker's ship steps read it too.

# The rehearsal's backend code (backend/matchday), run with the backend's packages.
MATCHDAY_PY = uv run --directory $(MAIN_DIR)/backend --no-project --python 3.11 --with-requirements requirements.txt python -m
MATCHDAY_INPUTS = gs://$(MATCHDAY_INPUTS_BUCKET)
# matchday-fetch's local folder, which matchday-local reads (matchday.contained.LOCAL_ROOT).
MATCHDAY_LOCAL ?= $(HOME)/.cache/statbotics-matchday
# Every target that reaches Google is given the rig's project (--project $(PROJECT_ID)) and runs
# this first, so none runs without it and none leaves Google's client to guess it
# (test_matchday_rig.py holds every such target to both).
NEED_PROJECT = test -n "$(PROJECT_ID)" || { echo "ERROR: PROJECT_ID is not set (the Google project the rehearsal's buckets are read in)" >&2; exit 1; }

# Run from backend/, so the shell expands the test files' patterns there.
TEST_MATCHDAY_BACKEND = cd $(MAIN_DIR)/backend && uv run --no-project --python 3.11 --with-requirements requirements.txt \
  --with pytest --with httpx==0.28.1 python -m pytest -q tests/test_matchday_*.py tests/test_clock*.py tests/test_settings.py \
  tests/test_rehearsal_guards.py tests/test_r2_openers.py
TEST_MATCHDAY_API_WORKER = cd $(MAIN_DIR)/api-worker && yarn -s install --frozen-lockfile --non-interactive \
  && yarn -s vitest run test/matchday
TEST_MATCHDAY_RIG = python3 -m unittest discover -s $(RIG_DIR) -p "test_matchday_*.py"

.PHONY: matchday-watcher
.PHONY: test-matchday matchday-traffic matchday-record matchday-record-past matchday-local matchday-fetch \
  matchday-report matchday matchday-isolation matchday-calibrate watcher-measure watcher-measure-remove host-check

# The watcher's size and speed in a Cloudflare container (the watcher plan's unit 1): the figures'
# raw runs land here, read by docs/superpowers/research/2026-12-23-match-day-watcher/measurements.md.
# The recorded Saturday whose busy stretch the entry measures (backend/watcher_measure/settings.py).
WATCHER_MEASURE_DAY = 2026-03-21
WATCHER_MEASURE_OUT ?=$(MAIN_DIR)/docs/superpowers/research/2026-12-23-match-day-watcher/runs

test-matchday: ## The rehearsal's tests: the backend's, the API Worker's and the rig's; prints each one's time
	@fail=0; \
	$(call timed,test-matchday-backend,$(TEST_MATCHDAY_BACKEND)) || fail=1; \
	$(call timed,test-matchday-api-worker,$(TEST_MATCHDAY_API_WORKER)) || fail=1; \
	$(call timed,test-matchday-rig,$(TEST_MATCHDAY_RIG)) || fail=1; \
	exit $$fail

matchday-traffic: ## Export the server's public API requests of FIRST..LAST (UTC days) into the inputs bucket's traffic/ (step 0). Usage: make matchday-traffic FIRST=<day> LAST=<day>
	@test -n "$(FIRST)" -a -n "$(LAST)" || { echo "ERROR: set FIRST=<YYYY-MM-DD> LAST=<YYYY-MM-DD>" >&2; exit 1; }
	@$(NEED_PROJECT)
	$(MATCHDAY_PY) matchday.traffic export --project $(PROJECT_ID) --service $(API_SERVICE) --region $(REGION) \
	  --bucket $(MATCHDAY_INPUTS_BUCKET) --first $(FIRST) --last $(LAST)

matchday-record: ## Record TBA's answers for every path a cycle of SEASON asks into the inputs bucket (unit S). Usage: make matchday-record SEASON=2026
	@test -n "$(SEASON)" || { echo "ERROR: set SEASON=<year>" >&2; exit 1; }
	@$(NEED_PROJECT)
	$(MATCHDAY_PY) matchday.record --season $(SEASON) --project $(PROJECT_ID) --into $(MATCHDAY_INPUTS)/$(MATCHDAY_RECORDINGS_PREFIX)/$(SEASON)/

matchday-record-past: ## Make a past season's recording from production's TBA cache archive tba-cache/SEASON.tar.gz (read only) into the rehearsal bucket's recordings/SEASON/, which the stand-in serves beside the run's (MATCHDAY_PAST_SEASONS); the paths a past-season run asks that the archive lacks are asked of TBA (needs TBA_AUTH_KEY). Usage: make matchday-record-past SEASON=2025
	@test -n "$(SEASON)" || { echo "ERROR: set SEASON=<year>" >&2; exit 1; }
	@$(NEED_PROJECT)
	$(MATCHDAY_PY) matchday.record_past --season $(SEASON) --production $(BUCKET_NAME) --project $(PROJECT_ID) \
	  --into gs://$(MATCHDAY_GCS_BUCKET)/$(MATCHDAY_RECORDINGS_PREFIX)/$(SEASON)/

matchday-fetch: ## Copy the recording and production's past seasons' tables into a local folder, read-only (unit H). Usage: make matchday-fetch DAY=<day>
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	@$(NEED_PROJECT)
	$(MATCHDAY_PY) matchday.fetch --day $(DAY) --project $(PROJECT_ID) \
	  --recordings $(MATCHDAY_INPUTS)/$(MATCHDAY_RECORDINGS_PREFIX)/ \
	  --production gs://$(BUCKET_NAME) --into $(MATCHDAY_LOCAL)/$(DAY)

matchday-local: ## The whole day contained, from matchday-fetch's folder: the tick's volume figures against their bounds, or with PIPELINE=watcher the real watcher (the shortened plan) judged by the watcher's rules and compared with the tick's publish every hour and at the day's end, with PIPELINE=watcher-cloudflare the stub behind the stand-in starter (unit H; the watcher plan's unit 5). Usage: make matchday-local DAY=<day> [PIPELINE=google] [SEASON_WIDE_FIELDS=embedded|left_out, with PIPELINE=watcher]
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	@test -z "$(SEASON_WIDE_FIELDS)" -o "$(PIPELINE)" = watcher || { echo "ERROR: SEASON_WIDE_FIELDS is the real watcher's: give PIPELINE=watcher" >&2; exit 1; }
	@case "$(or $(PIPELINE),google)" in \
	  google) $(MATCHDAY_PY) matchday.contained --day $(DAY) --recording $(MATCHDAY_LOCAL)/$(DAY)/recording/ \
	    --production $(MATCHDAY_LOCAL)/$(DAY)/production/ --release $$(git -C $(MAIN_DIR) rev-parse HEAD) --no-second-run ;; \
	  watcher) $(MATCHDAY_PY) matchday.contained_watcher --day $(DAY) --fast \
	    --recording $(MATCHDAY_LOCAL)/$(DAY)/recording/ --production $(MATCHDAY_LOCAL)/$(DAY)/production/ \
	    --pipeline watcher --out $(MATCHDAY_LOCAL)/$(DAY)/watcher-run $(if $(SEASON_WIDE_FIELDS),--season-wide-fields $(SEASON_WIDE_FIELDS)) \
	  && $(MATCHDAY_PY) matchday.contained_watcher --day $(DAY) --compare $(MATCHDAY_LOCAL)/$(DAY)/watcher-run ;; \
	  watcher-cloudflare) $(MATCHDAY_PY) matchday.contained_watcher --day $(DAY) \
	    --recording $(MATCHDAY_LOCAL)/$(DAY)/recording/ --pipeline $(PIPELINE) ;; \
	  *) echo "ERROR: PIPELINE=$(PIPELINE) is not google, watcher or watcher-cloudflare" >&2; exit 1 ;; \
	esac

.PHONY: season-file-volume
season-file-volume: ## The season-file design's four write counts on matchday-fetch's folder: the real watcher under SEASON_WIDE_FIELDS=left_out, a process a case, each case's files and writes against the design's; with SEASON_WIDE_FIELDS=embedded the same cases measured under production's writers before season-file ship 3, with purges and rows. Usage: make season-file-volume DAY=2026-03-21 [SEASON_WIDE_FIELDS=embedded]
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	$(MATCHDAY_PY) matchday.season_file_volume --recording $(MATCHDAY_LOCAL)/$(DAY)/recording/ \
	  --production $(MATCHDAY_LOCAL)/$(DAY)/production/ --out $(MATCHDAY_LOCAL)/$(DAY)/season-file-volume \
	  $(if $(SEASON_WIDE_FIELDS),--value $(SEASON_WIDE_FIELDS))

.PHONY: freeze-measure matchday-past-request
freeze-measure: ## The freeze before the nightly pass over the whole 2026 season on matchday-fetch's folder: the real watcher rebuilt, cycled, the freeze asked, done and read back; its seconds, parts and bytes, and how long a call held open for it would wait. Usage: make freeze-measure DAY=2026-03-21
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	$(MATCHDAY_PY) matchday.freeze_measure --recording $(MATCHDAY_LOCAL)/$(DAY)/recording/ \
	  --production $(MATCHDAY_LOCAL)/$(DAY)/production/ --out $(MATCHDAY_LOCAL)/$(DAY)/freeze-measure

matchday-past-request: ## A past-season run asked of the rehearsal's grant (its request list in the rehearsal's private bucket), so a rehearsal can show a watcher, a nightly pass and a past-season run at once. Usage: make matchday-past-request YEAR=2025
	@test -n "$(YEAR)" || { echo "ERROR: set YEAR=<past season>" >&2; exit 1; }
	python3 $(RIG_DIR)/matchday_watcher.py past-request --year $(YEAR)

matchday-report: ## Each pass rule's verdict and the reported figure of a run (unit R). Usage: make matchday-report RUN=<run>
	@test -n "$(RUN)" || { echo "ERROR: set RUN=<run>, e.g. 2026-03-21-20270105T1600Z" >&2; exit 1; }
	@$(NEED_PROJECT)
	$(MATCHDAY_PY) matchday.report --run $(RUN) --inputs $(MATCHDAY_INPUTS) --sentry-project $(MATCHDAY_SENTRY_PROJECT) \
	  --project $(PROJECT_ID)

matchday: ## The match-day rehearsal on the real infrastructure: checks, isolation, empty state, the day, the report (unit I; the watcher's with PIPELINE=watcher or watcher-cloudflare). Usage: make matchday DAY=<day> [PIPELINE=google]
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	@$(NEED_PROJECT)
	python3 $(RIG_DIR)/matchday_command.py --day $(DAY) --pipeline $(or $(PIPELINE),google) --project $(PROJECT_ID) \
	  --region $(REGION) --production-service $(API_SERVICE) \
	  $(if $(SHORT),--short $(SHORT)) $(if $(WATCHER_COMMIT),--watcher-commit $(WATCHER_COMMIT))

matchday-watcher: ## The rehearsal's watcher in its containers deployed alone (image at COMMIT, data address, starter) and waited for until ready; no run (watcher plan, unit 7). Usage: make matchday-watcher DAY=<day> COMMIT=<full commit>
	@test -n "$(DAY)" -a -n "$(COMMIT)" || { echo "ERROR: set DAY=<YYYY-MM-DD> COMMIT=<full commit>" >&2; exit 1; }
	@$(NEED_PROJECT)
	python3 $(RIG_DIR)/matchday_command.py --day $(DAY) --pipeline watcher-cloudflare --project $(PROJECT_ID) \
	  --region $(REGION) --production-service $(API_SERVICE) --watcher-only --watcher-commit $(COMMIT)

.PHONY: matchday-switch-rehearsal
matchday-switch-rehearsal: ## The writer switch's own code on the rehearsal's names only: the tick's publish, the adoption, the first cycles, a hand-over, the way back and the next tick, each step checked; everything it made removed after (DEPLOY.md §12, "The switch rehearsal"). Usage: make matchday-switch-rehearsal DAY=2026-03-21 [COMMIT=<watcher commit>] [HANDOVER_COMMIT=<commit, same backend/>]
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	@$(NEED_PROJECT)
	python3 -u $(RIG_DIR)/switch_rehearsal.py --day $(DAY) --project $(PROJECT_ID) --region $(REGION) \
	  --production-service $(API_SERVICE) --cf-api $(CF_API) --s3 $(R2_S3) \
	  $(if $(COMMIT),--commit $(COMMIT)) $(if $(HANDOVER_COMMIT),--handover-commit $(HANDOVER_COMMIT)) \
	  $(if $(WITHOUT_PLAY_AT),--without-play-at $(WITHOUT_PLAY_AT))

.PHONY: matchday-switch-rehearsal-end
matchday-switch-rehearsal-end: ## The end alone of a switch rehearsal that stopped before its own (network lost, process killed): running executions cancelled, the tick put back with the rehearsal pipeline's clock, the stand-in scaled to zero, the jobs deleted, the run's image tags deleted; nothing deployed. Usage: make matchday-switch-rehearsal-end DAY=2026-03-21 TAGS=<tag,tag> [COMMIT=…] [HANDOVER_COMMIT=…]
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	@$(NEED_PROJECT)
	python3 -u $(RIG_DIR)/switch_rehearsal.py --end --day $(DAY) --project $(PROJECT_ID) --region $(REGION) \
	  --production-service $(API_SERVICE) --cf-api $(CF_API) --s3 $(R2_S3) --tags "$(TAGS)" \
	  $(if $(COMMIT),--commit $(COMMIT)) $(if $(HANDOVER_COMMIT),--handover-commit $(HANDOVER_COMMIT))

matchday-isolation: ## Ask every forbidden write with the rehearsal's credentials and drive the live release's R2 guards with production's names; stop unless each is refused (unit I)
	@$(NEED_PROJECT)
	python3 $(RIG_DIR)/matchday_isolation.py --project $(PROJECT_ID) --region $(REGION) \
	  --production-service $(API_SERVICE)

watcher-measure: ## The watcher's peak memory and step times in Cloudflare containers of each size, then everything it made removed (watcher plan, unit 1). Usage: make watcher-measure [SIZES=1x2048,1x4096] [RESTART_ONLY=1x8192] [ROWS=fake]
	@test -d "$(MATCHDAY_LOCAL)/$(WATCHER_MEASURE_DAY)/recording" || { echo "ERROR: no recording at $(MATCHDAY_LOCAL)/$(WATCHER_MEASURE_DAY); run make matchday-fetch DAY=$(WATCHER_MEASURE_DAY)" >&2; exit 1; }
	@$(NEED_PROJECT)
	@command -v crane >/dev/null || { echo "ERROR: crane is not on the path (the image is pushed with it)" >&2; exit 1; }
	MEASURE_OUT=$(WATCHER_MEASURE_OUT) MEASURE_DATA=$(MATCHDAY_LOCAL)/$(WATCHER_MEASURE_DAY) MEASURE_SIZES=$(SIZES) MEASURE_RESTART_ONLY=$(RESTART_ONLY) MEASURE_ROWS=$(ROWS) \
	  PROJECT_ID=$(PROJECT_ID) $(RIG_DIR)/deploy.sh matchday-measure

HOST_CHECK_OUT ?= $(MATCHDAY_LOCAL)/host-check
host-check: ## The bits of every value computed with an exponential, a logarithm, the normal distribution or the normalised-EPA fit, on this machine, an x86 Google host (one execution of the rehearsal's fill job, deleted after) and STARTS (3) Cloudflare container starts (the measurement Worker, removed after), compared. Usage: make host-check [STARTS=3]
	@test -d "$(MATCHDAY_LOCAL)/$(WATCHER_MEASURE_DAY)/production" || { echo "ERROR: no production tables at $(MATCHDAY_LOCAL)/$(WATCHER_MEASURE_DAY); run make matchday-fetch DAY=$(WATCHER_MEASURE_DAY)" >&2; exit 1; }
	@$(NEED_PROJECT)
	@command -v crane >/dev/null || { echo "ERROR: crane is not on the path (the image is pushed with it)" >&2; exit 1; }
	mkdir -p $(HOST_CHECK_OUT)
	PROD=False $(MATCHDAY_PY) watcher_measure.hostcheck --data $(MATCHDAY_LOCAL)/$(WATCHER_MEASURE_DAY) \
	  | sed -n 's/^HOSTCHECK //p' | python3 -c 'import json, sys; print(json.dumps({"digests": json.load(sys.stdin)}))' > $(HOST_CHECK_OUT)/local.json
	python3 $(RIG_DIR)/measure_watcher.py hostcheck-google --out $(HOST_CHECK_OUT) --project $(PROJECT_ID)
	python3 $(RIG_DIR)/measure_watcher.py hostcheck --out $(HOST_CHECK_OUT) --project $(PROJECT_ID) \
	  --data $(MATCHDAY_LOCAL)/$(WATCHER_MEASURE_DAY) --starts $(or $(STARTS),3)
	python3 $(RIG_DIR)/measure_watcher.py hostcheck-compare --out $(HOST_CHECK_OUT)

watcher-measure-remove: ## Remove whatever watcher-measure left: its Worker, container application, image and measure/ objects
	$(RIG_DIR)/deploy.sh matchday-measure-remove

matchday-calibrate: ## Fetch a sample of 50 recorded paths from TBA again and compare each with the stand-in's answer after the day (unit I). Usage: make matchday-calibrate DAY=<day>
	@test -n "$(DAY)" || { echo "ERROR: set DAY=<YYYY-MM-DD>" >&2; exit 1; }
	@$(NEED_PROJECT)
	$(MATCHDAY_PY) matchday.calibrate --day $(DAY) --project $(PROJECT_ID) \
	  --recordings $(MATCHDAY_INPUTS)/$(MATCHDAY_RECORDINGS_PREFIX)/

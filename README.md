# k6 performance testing

[![CI](https://github.com/yhtyyar/k6-performance-testing/actions/workflows/ci.yml/badge.svg)](https://github.com/yhtyyar/k6-performance-testing/actions/workflows/ci.yml)

Load, stress, spike, soak and breakpoint tests written in **k6 + TypeScript** for a small shop API
that lives in this repository, so every run is reproducible and nobody's production gets hammered.

The first version of the service ships with a **deliberately planted** performance bug in order
history (an N+1 query plus a missing index). Smoke and a short load test stay green; a 20-minute
load run on CI shows p95 of `GET /orders` climbing to 2.8 s and dragging the other endpoints with
it. How it was found, the fix, and before/after numbers that separate the effect of the index from
the effect of pagination: **[docs/REPORT.md](docs/REPORT.md)**.

## What is inside

| Part | Details |
|---|---|
| System under test | [`sut/`](sut): FastAPI + SQLite shop: catalog, search, login, orders. 13 pytest API tests, mypy strict, ruff. Runs in Docker capped at 1 CPU / 512 MB so results are comparable between runs |
| Scenarios | [`tests/scenarios/`](tests/scenarios): `smoke`, `load`, `stress`, `spike`, `soak`, `breakpoint` |
| User flows | [`tests/lib/api.ts`](tests/lib/api.ts): anonymous browsing (catalog page, search, product card) and buying (login once per VU, create order, read history), every response checked |
| SLOs | [`tests/lib/thresholds.ts`](tests/lib/thresholds.ts): error rate < 1 %, checks > 99 %, p95 budget **per endpoint** via `name` tags |
| Reporting | [`tests/lib/summary.ts`](tests/lib/summary.ts): Markdown table in the GitHub job summary, JUnit XML and raw JSON in the run artifacts; [`scripts/plot_latency.py`](scripts/plot_latency.py) draws p95 over time from k6 CSV output |
| Data integrity | [`scripts/check_data_integrity.py`](scripts/check_data_integrity.py): after every run, SQL invariants on the service's database (no orphaned items, totals equal the sum of their items, no negative stock, stock sold matches stock removed) plus a cross-check that the number of orders k6 says it created is the number the database holds |
| CI | [`ci.yml`](.github/workflows/ci.yml): typecheck, Prettier, ruff, mypy, pytest, then a k6 smoke against the Docker container and the integrity checks as a gate on every PR. [`performance.yml`](.github/workflows/performance.yml): any scenario on demand with duration and scale inputs |

## Design decisions

- **Open workload model.** Load, stress, spike and soak use `constant-arrival-rate` and
  `ramping-arrival-rate`. With a fixed VU count a slow server quietly receives fewer requests and the
  test looks better than reality; with a fixed arrival rate slowness shows up as latency and
  `dropped_iterations`, which is a threshold too.
- **Per-endpoint SLOs.** A single global p95 lets one slow endpoint hide behind many fast ones.
  Requests are tagged with a URL template (`GET /products/:id`), so thresholds and reports are per
  endpoint and per-id URLs do not explode metric cardinality.
- **Two traffic mixes.** Browsers and buyers are separate scenarios with their own rates (70/30),
  closer to real traffic than one script doing everything in sequence.
- **Typed scripts.** k6 runs TypeScript natively; `tsc --noEmit` with `@types/k6` and `strict`
  catches mistakes before a 30-minute run does.
- **No network dependencies at test time.** No remote jslib imports; the summary and random helpers
  are local.
- **Heavy runs are manual.** Shared CI runners are noisy and long runs cost minutes; PRs get the
  smoke gate, everything else is `workflow_dispatch`.
- **Speed is not the only question.** A load test that leaves the database inconsistent has found
  a worse bug than a slow one, so every run ends with SQL invariant checks against the real data the
  test produced; they fail the job.
- **Scenario sizes come from a measurement, not a guess.** A breakpoint run put the capacity of the
  1-CPU container at about 500 req/s, so stress goes to ~320 req/s rather than the 160 req/s of the
  first version, which never made the service bend ([docs/REPORT.md](docs/REPORT.md)).

## Run locally

```bash
# the service
docker compose up -d --wait sut          # or: cd sut && pip install -r requirements.txt && uvicorn app.main:app

# k6 (https://grafana.com/docs/k6/latest/set-up/install-k6/)
mkdir -p results                         # reports and CSV land here
k6 run tests/scenarios/smoke.ts
DURATION=2m SCALE=0.5 k6 run tests/scenarios/load.ts
k6 run --out csv=results/metrics.csv tests/scenarios/soak.ts
python scripts/plot_latency.py results/metrics.csv results/latency.png

# did the run leave the data consistent?
docker compose cp sut:/srv/shop.db results/shop.db
python scripts/check_data_integrity.py results/shop.db results/summary.json

# or k6 in Docker (on Linux run it as yourself so it can write to ./results)
docker compose run --rm -u "$(id -u)" k6 run tests/scenarios/smoke.ts
```

Environment: `BASE_URL` (default `http://localhost:8000`), `DURATION` for load and soak,
`SCALE` multiplies every rate and VU count.

| Scenario | Shape | Fails the run when |
|---|---|---|
| smoke | 1 VU per flow, 30 s | any SLO is crossed |
| load | 14 browse + 6 buy iterations/s (~54 req/s), 5 min | any SLO is crossed or any iteration is dropped (strict on purpose: a dropped iteration means the service could not keep up) |
| stress | x1 → x2 → x4 → x6 of load (to ~320 req/s), then back to x1 | errors > 5 % (SLO breaks are expected and reported per endpoint) |
| spike | x5 burst for 1 min, then recovery | errors > 5 % |
| soak | 70 % of load for 1 h | any SLO is crossed |
| breakpoint | browse rate ramps to 300/s over 10 min | aborts (exit code 99, expected) when errors ≥ 1 % or p95 ≥ 300 ms. Thresholds are cumulative and lag the current load, so the reported rate at stop is an upper bound; the knee is read from the latency chart |

## Development

```bash
npm ci && npm run typecheck && npm run format:check
pip install -r sut/requirements-dev.txt && ruff check . && (cd sut && mypy && pytest -q)
```

## License

MIT

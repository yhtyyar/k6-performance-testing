# Report: order history slows down as data grows

**Summary.** `GET /orders` in the first version of the service had a planted N+1 query and no index
on `order_items.order_id`. Smoke and short load tests pass. Under a steady 54 req/s for 20 minutes
its p95 grows from 5 ms to 244 ms, then the single CPU saturates and it jumps to 3–4 s, taking the
other endpoints from ~2 ms to ~100 ms with it. The index alone removes 99.7 % of the latency but the
endpoint still slows down linearly; pagination plus a single query makes it flat at 3 ms.

## Setup

| | |
|---|---|
| Service | [`sut/`](../sut): FastAPI + SQLite in Docker, limited to 1 CPU and 512 MB |
| Load | [`load.ts`](../tests/scenarios/load.ts), open model: 14 browse + 6 buy iterations/s, about 54 req/s, 20 minutes |
| Where | GitHub-hosted `ubuntu-latest`, [`performance.yml`](../.github/workflows/performance.yml), k6 2.4.0, same inputs for every run |
| Data growth | each buy iteration creates an order, so about 7,200 orders are added during a run |

Three runs, one variable each:

| Run | Code | CI run |
|---|---|---|
| before | `main` at 6fbebc8: one query per order, no index, the whole history in every response | [51578903136](https://github.com/yhtyyar/k6-performance-testing/actions/runs/51578903136) |
| index only | `before` + `CREATE INDEX ... ON order_items(order_id)` ([branch `experiment/index-only`](https://github.com/yhtyyar/k6-performance-testing/tree/experiment/index-only)) | [51608643475](https://github.com/yhtyyar/k6-performance-testing/actions/runs/51608643475) |
| after | [PR #1](https://github.com/yhtyyar/k6-performance-testing/pull/1): index, orders and items in one statement, keyset pagination (20 per page) | [51606802164](https://github.com/yhtyyar/k6-performance-testing/actions/runs/51606802164) |

## Results

![p95 of GET /orders over time, log scale](img/orders-before-after.png)

p95 of `GET /orders`, ms, per 2-minute window:

| Minutes | 0–2 | 2–4 | 4–6 | 6–8 | 8–10 | 10–12 | 12–14 | 14–16 | 16–18 | 18–20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| before | 5.1 | 12 | 24 | 40 | 61 | 86 | 117 | 244 | 3094 | 3998 |
| index only | 3.1 | 3.7 | 4.5 | 5.3 | 6.0 | 6.8 | 7.7 | 8.3 | 9.2 | 11 |
| after | 2.9 | 3.2 | 3.0 | 3.1 | 3.1 | 3.0 | 3.0 | 2.8 | 3.0 | 2.9 |

Whole run:

| | before | index only | after |
|---|---:|---:|---:|
| p95 `GET /orders`, ms | 2787 | 8.7 | **3.0** |
| p99 `GET /orders`, ms | 3817 | 17.7 | **3.8** |
| p95 `GET /products/:id` (code unchanged), ms | 89.9 | 1.4 | 1.3 |
| p95 `POST /orders`, ms | 141 | 5.8 | 4.9 |
| dropped iterations | 7 | 0 | 0 |
| SLO verdict | ❌ 2 thresholds | ✅ | ✅ |
| container CPU, average | not sampled¹ | not sampled¹ | 9 % of one core |

¹ CPU sampling during the run was added to the workflow by PR #1; the earlier runs used the
version without it.

Before, every endpoint: the knee at minute 16 is where the CPU runs out and requests start to queue.

![before: all endpoints](img/ci-before-all.png)

After, every endpoint:

![after: all endpoints](img/ci-after-all.png)

## Reading the numbers

1. **Why short tests miss it.** Latency depends on how many orders a user has, not on the request
   rate. The 30-second smoke and the first minutes of a load run look healthy (5 ms). Only a test
   long enough to accumulate data (soak) shows the trend. The first 5 minutes of this very run have
   p95 = 16 ms, well inside the 250 ms SLO: a 5-minute load test would have passed and hidden a problem that degrades the whole service after 16 minutes.
2. **Cause.** For each order on the page the endpoint ran a separate query for its items, and with no
   index each of those queries scanned the whole `order_items` table. Work per request was
   orders × table size, both growing with every purchase.
3. **Index vs pagination.** The index is the main fix (p95 2787 → 8.7 ms), but the "index only" line
   still climbs steadily, 3 → 11 ms, because the response still carries the full history. Pagination
   makes the work per request constant; the single statement also removes a race between two queries
   that a code review found in the first fix attempt (a concurrent order by the same user could cause
   a 500).
4. **Noisy neighbours.** One slow endpoint on a shared CPU degrades the rest: `GET /products/:id`,
   whose code never changed, went from 1.3 to 89.9 ms p95. Per-endpoint thresholds point straight at
   the culprit; a single global p95 would not.

## Capacity of the fixed service

With the fix in place, [a breakpoint run](https://github.com/yhtyyar/k6-performance-testing/actions/runs/51633854062)
ramped browsing from 5 to 300 iterations/s and stopped at **~169 iterations/s, about 500 req/s**, when
p95 of `GET /products` crossed 300 ms. Errors stayed at 0 %: the container does not fail, it queues
(493 iterations were dropped because no VU was free in time). Averaged over the run that is 253 req/s
on one CPU core.

Two things follow:

- The thresholds are cumulative, so the stop comes after the real knee. In the CSV, p99 of
  `GET /products/:id` is still 2 ms at 150 req/s and 1164 ms over the whole run, so the knee is close
  to the end of the ramp; treat 500 req/s as an upper bound.
- The original `stress` scenario topped out at 3 × the expected peak, about 160 req/s, well inside
  capacity, and so proved nothing. It now goes to 6 × (~320 req/s) and back, which is where the
  service actually bends.

## What the stress run shows

![stress: p95 per endpoint](img/stress.png)

[Stress run 51639861976](https://github.com/yhtyyar/k6-performance-testing/actions/runs/51639861976),
15 minutes, x1 → x2 → x4 → x6 of the expected peak and back:

| Minute | 1–10 (x1…x4) | 11–13 (x6, ~320 req/s) | 14–15 (back to x1) |
|---|---:|---:|---:|
| p95, all endpoints, ms | 4–6 | 5392–5995 | 5 |

- **Up to 4 × the peak nothing moves.** p95 stays at 4–6 ms; the queue absorbs it.
- **At 6 × the service collapses into a queue**, not into errors: p95 goes to ~6 s, `POST /orders`
  peaks above 10 s, and 5,066 iterations are dropped because no VU was free in time. A closed-model
  test with a fixed VU count would have shown a lower request rate instead and looked healthier than
  reality.
- **Recovery is immediate.** One minute after the load drops back, p95 is 5 ms again. Nothing had to
  be restarted, and the data integrity checks passed afterwards.
- **27 requests out of 121,068 returned 500** (0.02 %), all of them `POST /orders` in minutes 11–13.
  Under overload the service should shed load deliberately (503 with `Retry-After`), not raise.
  Being measured in the service log; see the repository issues.

## Limits of this measurement

- One run per variant on shared GitHub runners. The differences here are 3 orders of magnitude, far
  above runner noise, but small differences (say, 2.9 vs 3.0 ms) mean nothing.
- Local runs on a laptop were used for the first look only: another process on the machine pushed an
  unchanged endpoint from 4 to 175 ms in one of them, so local numbers are not quoted here.
- SQLite with one uvicorn worker: absolute numbers do not transfer to a production database; the
  shape of the curves does.

## Reproduce

Actions → Performance → Run workflow: scenario `load`, duration `20m`, on `main` (before),
`experiment/index-only` or the PR branch. Charts from the downloaded artifacts:

```bash
python scripts/plot_latency.py before/metrics.csv.gz index/metrics.csv.gz after/metrics.csv.gz \
  orders.png --endpoint "GET /orders" --labels before "index only" after --log
```

// Stress: ramp past the expected peak (x1 -> x2 -> x4 -> x6) to see how the service degrades
// and whether it recovers when traffic drops back. x6 is about 320 req/s, beyond the ~500 req/s
// the breakpoint run measured for a 1-CPU container once queueing is counted in (docs/REPORT.md).
import { browseCatalog, placeOrder } from '../lib/api.ts';
import { scaled } from '../lib/config.ts';
import { summaryTrendStats } from '../lib/options.ts';
import { OBSERVE_ENDPOINTS } from '../lib/thresholds.ts';
export { handleSummary } from '../lib/summary.ts';

const stages = (peak: number) => [
  { target: peak, duration: '1m' },
  { target: peak, duration: '2m' },
  { target: peak * 2, duration: '1m' },
  { target: peak * 2, duration: '2m' },
  { target: peak * 4, duration: '1m' },
  { target: peak * 4, duration: '2m' },
  { target: peak * 6, duration: '1m' },
  { target: peak * 6, duration: '2m' },
  { target: peak, duration: '1m' }, // recovery: does it come back, and how fast?
  { target: peak, duration: '2m' },
];

export const options = {
  scenarios: {
    browsers: {
      executor: 'ramping-arrival-rate',
      exec: 'browse',
      startRate: 1,
      timeUnit: '1s',
      stages: stages(scaled(14)),
      preAllocatedVUs: scaled(30),
      maxVUs: scaled(600),
    },
    buyers: {
      executor: 'ramping-arrival-rate',
      exec: 'buy',
      startRate: 1,
      timeUnit: '1s',
      stages: stages(scaled(6)),
      preAllocatedVUs: scaled(15),
      maxVUs: scaled(300),
    },
  },
  // Stress is expected to break SLOs at x3; the report shows where. Only errors fail the run.
  thresholds: { ...OBSERVE_ENDPOINTS, http_req_failed: ['rate<0.05'] },
  summaryTrendStats,
};

export const browse = browseCatalog;
export const buy = placeOrder;

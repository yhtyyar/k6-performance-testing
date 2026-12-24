// Breakpoint: raise the arrival rate until the SLO breaks, then stop (abortOnFail).
// The rate at abort is the service's capacity on this hardware.
import { browseCatalog } from '../lib/api.ts';
import { scaled } from '../lib/config.ts';
import { summaryTrendStats } from '../lib/options.ts';
export { handleSummary } from '../lib/summary.ts';

export const options = {
  scenarios: {
    browsers: {
      executor: 'ramping-arrival-rate',
      exec: 'browse',
      startRate: scaled(5),
      timeUnit: '1s',
      stages: [{ target: scaled(300), duration: '10m' }],
      preAllocatedVUs: scaled(50),
      maxVUs: scaled(1000),
    },
  },
  thresholds: {
    http_req_failed: [{ threshold: 'rate<0.01', abortOnFail: true, delayAbortEval: '10s' }],
    'http_req_duration{name:GET /products}': [
      { threshold: 'p(95)<300', abortOnFail: true, delayAbortEval: '10s' },
    ],
  },
  summaryTrendStats,
};

export const browse = browseCatalog;

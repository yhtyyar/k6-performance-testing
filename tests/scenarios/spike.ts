// Spike: sudden x5 burst for 1 minute (a promo e-mail goes out), then back to normal.
import { browseCatalog, placeOrder } from '../lib/api.ts';
import { scaled } from '../lib/config.ts';
import { summaryTrendStats } from '../lib/options.ts';
import { OBSERVE_ENDPOINTS } from '../lib/thresholds.ts';
export { handleSummary } from '../lib/summary.ts';

const spike = (base: number) => [
  { target: base, duration: '30s' },
  { target: base * 5, duration: '10s' },
  { target: base * 5, duration: '1m' },
  { target: base, duration: '10s' },
  { target: base, duration: '1m' },
];

export const options = {
  scenarios: {
    browsers: {
      executor: 'ramping-arrival-rate',
      exec: 'browse',
      startRate: scaled(14),
      timeUnit: '1s',
      stages: spike(scaled(14)),
      preAllocatedVUs: scaled(50),
      maxVUs: scaled(400),
    },
    buyers: {
      executor: 'ramping-arrival-rate',
      exec: 'buy',
      startRate: scaled(6),
      timeUnit: '1s',
      stages: spike(scaled(6)),
      preAllocatedVUs: scaled(20),
      maxVUs: scaled(200),
    },
  },
  thresholds: { ...OBSERVE_ENDPOINTS, http_req_failed: ['rate<0.05'] },
  summaryTrendStats,
};

export const browse = browseCatalog;
export const buy = placeOrder;

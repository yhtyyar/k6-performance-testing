// Load: expected peak traffic for 5 minutes, open model.
// Arrival rate is fixed, so a slow server shows up as latency and dropped iterations
// instead of quietly lowering the request rate (the closed-model trap).
import { browseCatalog, placeOrder } from '../lib/api.ts';
import { scaled } from '../lib/config.ts';
import { summaryTrendStats } from '../lib/options.ts';
import { SLO } from '../lib/thresholds.ts';
export { handleSummary } from '../lib/summary.ts';

const DURATION = __ENV.DURATION || '5m';

export const options = {
  scenarios: {
    browsers: {
      executor: 'constant-arrival-rate',
      exec: 'browse',
      rate: scaled(14), // iterations/s, 3 requests each
      timeUnit: '1s',
      duration: DURATION,
      preAllocatedVUs: scaled(20),
      maxVUs: scaled(100),
    },
    buyers: {
      executor: 'constant-arrival-rate',
      exec: 'buy',
      rate: scaled(6), // iterations/s, 2 requests each
      timeUnit: '1s',
      duration: DURATION,
      preAllocatedVUs: scaled(10),
      maxVUs: scaled(50),
    },
  },
  thresholds: { ...SLO, dropped_iterations: ['count==0'] },
  summaryTrendStats,
};

export const browse = browseCatalog;
export const buy = placeOrder;

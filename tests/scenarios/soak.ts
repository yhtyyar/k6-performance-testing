// Soak: 70 % of peak for an hour (DURATION to change). Finds leaks and slow growth:
// latency that climbs with data volume rather than with traffic.
import { browseCatalog, placeOrder } from '../lib/api.ts';
import { scaled } from '../lib/config.ts';
import { summaryTrendStats } from '../lib/options.ts';
import { SLO } from '../lib/thresholds.ts';
export { handleSummary } from '../lib/summary.ts';

const DURATION = __ENV.DURATION || '1h';

export const options = {
  scenarios: {
    browsers: {
      executor: 'constant-arrival-rate',
      exec: 'browse',
      rate: scaled(10),
      timeUnit: '1s',
      duration: DURATION,
      preAllocatedVUs: scaled(20),
      maxVUs: scaled(100),
    },
    buyers: {
      executor: 'constant-arrival-rate',
      exec: 'buy',
      rate: scaled(4),
      timeUnit: '1s',
      duration: DURATION,
      preAllocatedVUs: scaled(10),
      maxVUs: scaled(50),
    },
  },
  thresholds: SLO,
  summaryTrendStats,
};

export const browse = browseCatalog;
export const buy = placeOrder;

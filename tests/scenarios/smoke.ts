// Smoke: one user per flow for 30 s. Proves the script and the service work before real load.
import { sleep } from 'k6';
import { browseCatalog, placeOrder } from '../lib/api.ts';
import { summaryTrendStats } from '../lib/options.ts';
import { SLO } from '../lib/thresholds.ts';
export { handleSummary } from '../lib/summary.ts';

export const options = {
  scenarios: {
    browsers: { executor: 'constant-vus', vus: 1, duration: '30s', exec: 'browse' },
    buyers: { executor: 'constant-vus', vus: 1, duration: '30s', exec: 'buy' },
  },
  thresholds: SLO,
  summaryTrendStats,
};

export function browse(): void {
  browseCatalog();
  sleep(1);
}

export function buy(): void {
  placeOrder();
  sleep(1);
}

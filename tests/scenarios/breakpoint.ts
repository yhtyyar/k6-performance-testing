// Breakpoint: raise the arrival rate until an SLO breaks, then stop (abortOnFail).
//
// Thresholds are evaluated on everything collected since the start, so they lag behind the current
// load: the run stops somewhat after the real knee. Treat the rate at stop as an upper bound and
// find the knee on the latency chart (scripts/plot_latency.py). k6 exits with code 99 on abort;
// that is the expected outcome of this scenario.
import { browseCatalog } from '../lib/api.ts';
import { scaled } from '../lib/config.ts';
import { summaryTrendStats } from '../lib/options.ts';
import { handleSummary as report, type SummaryData } from '../lib/summary.ts';
import { OBSERVE_ENDPOINTS } from '../lib/thresholds.ts';

const START = scaled(5);
const TARGET = scaled(300);
const RAMP_S = 600;

export const options = {
  scenarios: {
    browsers: {
      executor: 'ramping-arrival-rate',
      exec: 'browse',
      startRate: START,
      timeUnit: '1s',
      stages: [{ target: TARGET, duration: `${RAMP_S}s` }],
      preAllocatedVUs: scaled(50),
      maxVUs: scaled(1000),
    },
  },
  thresholds: {
    ...OBSERVE_ENDPOINTS,
    http_req_failed: [{ threshold: 'rate<0.01', abortOnFail: true, delayAbortEval: '10s' }],
    'http_req_duration{name:GET /products}': [
      { threshold: 'p(95)<300', abortOnFail: true, delayAbortEval: '10s' },
    ],
  },
  summaryTrendStats,
};

export const browse = browseCatalog;

export function handleSummary(data: SummaryData) {
  const t = Math.min(data.state.testRunDurationMs / 1000, RAMP_S);
  const rate = START + ((TARGET - START) * t) / RAMP_S;
  const note =
    `\nArrival rate when the run stopped: ~${rate.toFixed(0)} browse iterations/s ` +
    `(${(rate * 3).toFixed(0)} req/s), an upper bound for capacity.\n`;
  const out = report(data);
  return { ...out, stdout: out.stdout + note, 'results/summary.md': out.stdout + note };
}

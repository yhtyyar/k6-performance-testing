// Service-level objectives, one place for all scenarios.
// p(95) budgets are per endpoint (name tag), so one slow endpoint cannot hide behind fast ones.
const P95_BUDGET_MS: Record<string, number> = {
  'GET /products': 150,
  'GET /products?q': 200,
  'GET /products/:id': 100,
  'POST /orders': 250,
  'GET /orders': 250,
};

const perEndpoint = (rule: (budget: number) => string) =>
  Object.fromEntries(
    Object.entries(P95_BUDGET_MS).map(([name, ms]) => [
      `http_req_duration{name:${name}}`,
      [rule(ms)],
    ]),
  );

export const SLO: Record<string, string[]> = {
  http_req_failed: ['rate<0.01'],
  checks: ['rate>0.99'],
  ...perEndpoint((ms) => `p(95)<${ms}`),
};

// k6 only keeps a per-tag sub-metric when a threshold names it. Stress, spike and breakpoint are
// expected to break SLOs, so they get always-true thresholds: the report still has a row per
// endpoint, but only the scenario's own limits decide pass or fail.
export const OBSERVE_ENDPOINTS: Record<string, string[]> = perEndpoint(() => 'p(95)>=0');

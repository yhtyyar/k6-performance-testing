// Service-level objectives, one place for all scenarios.
// p(95) budgets are per endpoint (name tag), so one slow endpoint cannot hide behind fast ones.
export const SLO = {
  http_req_failed: ['rate<0.01'],
  checks: ['rate>0.99'],
  'http_req_duration{name:GET /products}': ['p(95)<150'],
  'http_req_duration{name:GET /products?q}': ['p(95)<200'],
  'http_req_duration{name:GET /products/:id}': ['p(95)<100'],
  'http_req_duration{name:POST /orders}': ['p(95)<250'],
  'http_req_duration{name:GET /orders}': ['p(95)<250'],
};

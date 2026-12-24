import http from 'k6/http';
import { check, fail } from 'k6';
import { randomIntBetween, randomItem } from './random.ts';
import { BASE_URL, PASSWORD, PRODUCT_COUNT, USER_COUNT } from './config.ts';

const JSON_HEADERS = { 'Content-Type': 'application/json' };
const SEARCH_TERMS = ['red', 'blue', 'smart', 'classic', 'mini', 'pro', 'eco', 'retro'];
const CATEGORIES = ['books', 'games', 'music', 'toys', 'tools', 'garden', 'kitchen', 'sports'];

// Each name tag groups a URL template so thresholds and reports stay per endpoint,
// not per product id.
const tag = (name: string) => ({ tags: { name } });

let token: string | undefined; // per VU: module state is not shared between VUs

export function login(username: string): string {
  const res = http.post(
    `${BASE_URL}/auth/login`,
    JSON.stringify({ username, password: PASSWORD }),
    { headers: JSON_HEADERS, ...tag('POST /auth/login') },
  );
  const ok = check(res, {
    'login: status 200': (r) => r.status === 200,
    'login: token present': (r) => r.status === 200 && typeof r.json('token') === 'string',
  });
  if (!ok) fail(`login failed for ${username}: HTTP ${res.status}`);
  return res.json('token') as string;
}

function authHeaders(): Record<string, string> {
  token ??= login(`user${((__VU - 1) % USER_COUNT) + 1}`);
  return { ...JSON_HEADERS, Authorization: `Bearer ${token}` };
}

export function browseCatalog(): void {
  const page = http.get(
    `${BASE_URL}/products?limit=20&offset=${randomIntBetween(0, 50) * 20}`,
    tag('GET /products'),
  );
  check(page, {
    'catalog: status 200': (r) => r.status === 200,
    'catalog: 20 items': (r) => r.status === 200 && (r.json() as unknown[]).length === 20,
  });

  const search = http.get(
    `${BASE_URL}/products?q=${randomItem(SEARCH_TERMS)}&category=${randomItem(CATEGORIES)}`,
    tag('GET /products?q'),
  );
  check(search, { 'search: status 200': (r) => r.status === 200 });

  const id = randomIntBetween(1, PRODUCT_COUNT);
  const product = http.get(`${BASE_URL}/products/${id}`, tag('GET /products/:id'));
  check(product, {
    'product: status 200': (r) => r.status === 200,
    'product: right id': (r) => r.status === 200 && r.json('id') === id,
  });
}

export function placeOrder(): void {
  const headers = authHeaders();
  const items = Array.from({ length: randomIntBetween(1, 3) }, () => ({
    product_id: randomIntBetween(1, PRODUCT_COUNT),
    quantity: randomIntBetween(1, 3),
  }));
  const created = http.post(`${BASE_URL}/orders`, JSON.stringify({ items }), {
    headers,
    ...tag('POST /orders'),
  });
  check(created, {
    'order: status 201': (r) => r.status === 201,
    'order: positive total': (r) => r.status === 201 && (r.json('total_cents') as number) > 0,
  });

  const history = http.get(`${BASE_URL}/orders`, { headers, ...tag('GET /orders') });
  check(history, {
    'history: status 200': (r) => r.status === 200,
    'history: has the new order': (r) =>
      r.status === 200 &&
      (created.status !== 201 ||
        (r.json() as { id: number }[]).some((o) => o.id === created.json('id'))),
  });
}

export const BASE_URL = (__ENV.BASE_URL || 'http://localhost:8000').replace(/\/$/, '');

// Seeded by the system under test (sut/app/db.py).
export const USER_COUNT = 100;
export const PRODUCT_COUNT = 2000;
export const PASSWORD = __ENV.SHOP_PASSWORD || 'secret-pass';

const SCALE = Number(__ENV.SCALE || '1');
if (!(SCALE > 0)) throw new Error(`SCALE must be a positive number, got "${__ENV.SCALE}"`);

/** Multiply a rate or VU count by SCALE so one script fits a laptop and a CI runner. */
export const scaled = (n: number): number => Math.max(1, Math.round(n * SCALE));

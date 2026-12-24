// Tiny local copies of jslib helpers: no network fetch at test start.
export const randomIntBetween = (min: number, max: number): number =>
  Math.floor(Math.random() * (max - min + 1)) + min;

export const randomItem = <T>(items: readonly T[]): T =>
  items[randomIntBetween(0, items.length - 1)];

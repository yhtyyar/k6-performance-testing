// End-of-test report: Markdown for humans and the GitHub job summary, JUnit for CI, raw JSON.
// No remote jslib import, so a run needs no network beyond the system under test.

type Thresholds = Record<string, { ok: boolean }>;
type Metric = { type: string; values: Record<string, number>; thresholds?: Thresholds };
const ENDPOINT_PREFIX = 'http_req_duration{name:';
type Check = { name: string; passes: number; fails: number };
type Group = { checks: Check[]; groups: Group[] };
export type SummaryData = {
  metrics: Record<string, Metric>;
  root_group: Group;
  state: { testRunDurationMs: number };
};

const ms = (v: number | undefined) => (v === undefined ? '–' : v.toFixed(1));
const pct = (v: number | undefined) => (v === undefined ? '–' : `${(v * 100).toFixed(2)} %`);
const xml = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

function allChecks(g: Group): Check[] {
  return [...g.checks, ...g.groups.flatMap(allChecks)];
}

function thresholdRows(data: SummaryData) {
  return Object.entries(data.metrics).flatMap(([metric, m]) =>
    Object.entries(m.thresholds ?? {}).map(([expr, t]) => ({ metric, expr, ok: t.ok })),
  );
}

export function markdown(data: SummaryData): string {
  const m = data.metrics;
  const rows = thresholdRows(data);
  const failed = rows.filter((r) => !r.ok);
  const endpoints = Object.keys(m)
    .filter((k) => k.startsWith(ENDPOINT_PREFIX))
    // A scenario that never calls an endpoint still has its sub-metric, all zeros: leave it out.
    .filter((k) => m[k].values.max > 0)
    .sort();
  const badChecks = allChecks(data.root_group).filter((c) => c.fails > 0);

  const out = [
    `## ${failed.length === 0 ? '✅ All thresholds passed' : `❌ ${failed.length} threshold(s) failed`}`,
    '',
    `Duration ${(data.state.testRunDurationMs / 1000).toFixed(0)} s · ` +
      `${m.http_reqs?.values.count ?? 0} requests (${ms(m.http_reqs?.values.rate)}/s) · ` +
      `errors ${pct(m.http_req_failed?.values.rate)} · ` +
      `checks ${pct(m.checks?.values.rate)}` +
      (m.dropped_iterations ? ` · dropped iterations ${m.dropped_iterations.values.count}` : ''),
    '',
    '| Endpoint | p50, ms | p95, ms | p99, ms | max, ms | SLO |',
    '|---|---:|---:|---:|---:|---|',
    ...endpoints.map((k) => {
      const v = m[k].values;
      const slo = Object.entries(m[k].thresholds ?? {})
        .map(([e, t]) => `${t.ok ? '✅' : '❌'} ${e}`)
        .join(', ');
      return `| \`${k.slice(ENDPOINT_PREFIX.length, -1)}\` | ${ms(v.med)} | ${ms(v['p(95)'])} | ${ms(v['p(99)'])} | ${ms(v.max)} | ${slo || '–'} |`;
    }),
  ];
  if (failed.length) {
    out.push(
      '',
      '**Failed thresholds**',
      '',
      ...failed.map((r) => `- \`${r.metric}\`: \`${r.expr}\``),
    );
  }
  if (badChecks.length) {
    out.push(
      '',
      '**Failed checks**',
      '',
      ...badChecks.map((c) => `- ${c.name}: ${c.fails} of ${c.passes + c.fails}`),
    );
  }
  return out.join('\n') + '\n';
}

export function junit(data: SummaryData): string {
  const rows = thresholdRows(data);
  const cases = rows.map(({ metric, expr, ok }) => {
    const name = xml(`${metric} ${expr}`);
    return ok
      ? `    <testcase classname="k6.thresholds" name="${name}"/>`
      : `    <testcase classname="k6.thresholds" name="${name}"><failure message="threshold crossed"/></testcase>`;
  });
  const failures = rows.filter((r) => !r.ok).length;
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    `<testsuites><testsuite name="k6" tests="${rows.length}" failures="${failures}">`,
    ...cases,
    '</testsuite></testsuites>',
    '',
  ].join('\n');
}

export function handleSummary(data: SummaryData) {
  const md = markdown(data);
  return {
    stdout: md,
    'results/summary.md': md,
    'results/summary.json': JSON.stringify(data, null, 2),
    'results/junit.xml': junit(data),
  };
}

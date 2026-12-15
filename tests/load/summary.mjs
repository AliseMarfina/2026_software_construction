export function compactSummary(report, source) {
  const values = report.samples.map(row => row.ms).sort((a, b) => a - b)
  const round = n => n == null ? null : Math.round(n * 100) / 100
  const percentile = p => values.length ? round(values[Math.ceil(values.length * p) - 1]) : null
  return {
    run: report.run, source_result: source, base_url: report.base_url,
    virtual_users: report.users, iterations_per_user: report.iterations_per_user,
    pause_between_iterations_ms: report.pause_ms,
    total_requests: report.overall.requests, failures: report.overall.failures,
    failed_journeys: report.failed_journeys,
    success_rate_percent: values.length ? round(100 * (values.length - report.overall.failures) / values.length) : null,
    total_duration_sec: round(report.measured_duration_seconds), throughput_rps: round(report.throughput_rps),
    latency_ms: { avg: round(report.overall.avg_ms), min: round(values[0]), max: round(values.at(-1)),
      p50: percentile(.5), p90: percentile(.9), p95: percentile(.95), p99: percentile(.99) }
  }
}

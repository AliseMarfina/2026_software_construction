import { compactSummary } from './summary.mjs'
import { performance } from 'node:perf_hooks'
import { mkdir, writeFile } from 'node:fs/promises'

const base = (process.env.BASE_URL || 'http://127.0.0.1:8080').replace(/\/$/, '')
const users = Number(process.env.USERS || 5)
const iterations = Number(process.env.ITERATIONS || 20)
const pause = Number(process.env.PAUSE_MS || 200)
if (![users, iterations].every(n => Number.isInteger(n) && n > 0) || users > 100 || !Number.isFinite(pause) || pause < 0) throw Error('USERS: 1..100, ITERATIONS: positive integer, PAUSE_MS: nonnegative')
if (!['localhost', '127.0.0.1', '[::1]'].includes(new URL(base).hostname) && process.env.ALLOW_REMOTE !== 'yes') throw Error('Remote run requires ALLOW_REMOTE=yes and permission from the stand owner')
const run = new Date().toISOString().replace(/[:.]/g, '-')
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Moscow', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date())
const from = new Date(`${today}T12:00:00Z`); from.setUTCDate(from.getUTCDate() - 6)
const samples = []
async function call(path, { method = 'GET', body, token, expected = 200, metric } = {}) {
  const start = performance.now()
  let status = 0, ok = false
  try {
    const response = await fetch(base + path, { method, headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(10000) })
    status = response.status
    const text = await response.text()
    if (status !== expected) throw Error(`HTTP ${status}`)
    const value = text ? JSON.parse(text) : null
    ok = true
    return value
  } finally { if (metric) samples.push({ operation: metric, ms: performance.now() - start, status, ok }) }
}
// Setup is sequential and excluded from measured traffic.
const accounts = []
for (let i = 0; i < users; i++) {
  const email = `load-${run}-${i}@example.test`, password = `Load-${run}-password`
  await call('/api/auth/register', { method: 'POST', body: { email, password }, expected: 201 })
  const session = await call('/api/auth/login', { method: 'POST', body: { email, password } })
  if (!session.accessToken) throw Error('Missing access token')
  const token = session.accessToken
  const query = `load-${run}-${i}`
  const products = []
  // Five local matches satisfy the default min-db-results=5, avoiding OFF.
  for (let n = 0; n < 5; n++) products.push(await call('/api/products/custom', { method: 'POST', token, expected: 201, body: { name: `${query}-${n}`, kcalPer100g: 100, proteinPer100g: 10, fatPer100g: 4, carbsPer100g: 6 } }))
  if (!products[0]?.id) throw Error('Missing product id')
  accounts.push({ token, query, productId: products[0].id })
}
const started = performance.now()
let failedJourneys = 0
await Promise.all(accounts.map(async ({ token, query, productId }) => {
  for (let i = 0; i < iterations; i++) {
    let entry
    try {
      await call(`/api/products/search?q=${encodeURIComponent(query)}`, { token, metric: 'search_local' })
      await call(`/api/diary/day?date=${today}`, { token, metric: 'day' })
      await call(`/api/diary/stats?from=${from.toISOString().slice(0, 10)}&to=${today}`, { token, metric: 'stats_7_days' })
      entry = await call('/api/diary', { method: 'POST', token, expected: 201, metric: 'add', body: { productId, grams: 100, mealType: 'lunch', eatenAt: new Date().toISOString() } })
      if (!entry?.id) throw Error('Missing diary entry id')
    } catch { failedJourneys++ }
    finally {
      if (entry?.id) {
        try { await call(`/api/diary/${entry.id}`, { method: 'DELETE', token, expected: 204, metric: 'delete' }) }
        catch { failedJourneys++ }
      }
    }
    await new Promise(resolve => setTimeout(resolve, pause))
  }
}))
const elapsed = (performance.now() - started) / 1000
function summary(rows) {
  const sorted = rows.map(r => r.ms).sort((a, b) => a - b)
  const percentile = p => sorted.length ? sorted[Math.ceil(sorted.length * p) - 1] : null
  return { requests: rows.length, failures: rows.filter(r => !r.ok).length, avg_ms: rows.length ? sorted.reduce((a, b) => a + b, 0) / rows.length : null, p50_ms: percentile(.5), p95_ms: percentile(.95), p99_ms: percentile(.99), max_ms: sorted.at(-1) ?? null }
}
const report = { run, base_url: base, model: 'closed loop; sequential requests per user', users, iterations_per_user: iterations, pause_ms: pause, measured_duration_seconds: elapsed, throughput_rps: samples.length / elapsed, failed_journeys: failedJourneys, overall: summary(samples), operations: Object.fromEntries([...new Set(samples.map(r => r.operation))].map(op => [op, summary(samples.filter(r => r.operation === op))])), samples }
await mkdir('tests/load/results', { recursive: true })
const output = `tests/load/results/${run}.json`
await writeFile(output, JSON.stringify(report, null, 2))
await writeFile('tests/load/results/latest-summary.json', JSON.stringify(compactSummary(report, output), null, 2) + '\n')
console.log(JSON.stringify({ output, ...report.overall, throughput_rps: report.throughput_rps }, null, 2))
if (samples.some(r => !r.ok) || failedJourneys) process.exitCode = 1

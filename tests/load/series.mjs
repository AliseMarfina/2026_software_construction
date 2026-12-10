import { spawn } from 'node:child_process'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
const directory = 'tests/load/results'
const series = { started_at: new Date().toISOString(), status: 'running', stages: [] }
const name = `${directory}/series-${series.started_at.replace(/[:.]/g, '-')}.json`
await mkdir(directory, { recursive: true })
async function save() {
  const text = JSON.stringify(series, null, 2) + '\n'
  await writeFile(name, text)
  await writeFile(`${directory}/latest-series.json`, text)
}
await save()
for (const [users, iterations] of [[5, 100], [10, 100], [20, 100], [50, 100], [50, 500]]) {
  console.log(`\nStage: ${users} users, ${iterations} iterations each`)
  const code = await new Promise((resolve, reject) => {
    const child = spawn(process.execPath, ['tests/load/benchmark.mjs'], {
      stdio: 'inherit', env: { ...process.env, USERS: String(users), ITERATIONS: String(iterations), PAUSE_MS: '200' }
    })
    child.on('error', reject)
    child.on('exit', (value, signal) => resolve(signal ? 1 : value))
  })
  if (code !== 0) {
    series.status = 'failed'; series.failed_stage = { users, iterations, exit_code: code }
    await save(); process.exitCode = 1; break
  }
  series.stages.push(JSON.parse(await readFile(`${directory}/latest-summary.json`, 'utf8')))
  await save()
}
if (series.status === 'running') series.status = 'passed'
series.finished_at = new Date().toISOString()
await save()
console.table(series.stages.map(s => ({ users: s.virtual_users, iterations: s.iterations_per_user,
  requests: s.total_requests, rps: s.throughput_rps, p95_ms: s.latency_ms.p95, failures: s.failures })))
console.log(`Series report: ${name}`)

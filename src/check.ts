/**
 * Solana RPC endpoint checker: latency, slot lag, WebSocket and method support.
 * No dependencies: Node 22+ (built-in fetch and WebSocket).
 *
 *   npx tsx src/check.ts                        every mainnet endpoint in endpoints.json
 *   npx tsx src/check.ts --network all          mainnet, devnet and testnet
 *   npx tsx src/check.ts --url https://...      your own endpoint(s)
 *   npx tsx src/check.ts --markdown RESULTS.md  write the results table
 */
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const USER_AGENT = 'solana-rpc-endpoints/1.0'
const TIMEOUT_MS = 15_000

const USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'
const TOKEN_PROGRAM = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'
const TOKEN_2022 = 'TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb'
const SMALL_MINT = '7xeCGuvvBwYNU3ybpzLvmMM89qzzfdt2EgDKE79Wpump' // a Token-2022 mint with a few hundred holders

export const METHODS: Record<string, [string, unknown[]]> = {
  getProgramAccounts: ['getProgramAccounts', [TOKEN_2022, {
    encoding: 'base64', dataSlice: { offset: 0, length: 0 },
    filters: [{ memcmp: { offset: 0, bytes: SMALL_MINT } }] }]],
  getTokenLargestAccounts: ['getTokenLargestAccounts', [USDC]],
  getSignaturesForAddress: ['getSignaturesForAddress', [TOKEN_PROGRAM, { limit: 1 }]],
  getRecentPrioritizationFees: ['getRecentPrioritizationFees', [[TOKEN_PROGRAM]]],
}
const MAINNET_ONLY = new Set(['getProgramAccounts', 'getTokenLargestAccounts'])

export type Auth = { type: 'header' | 'query'; name: string; env: string } | null
export type Endpoint = { id: string; name: string; network: string; http: string; ws?: string | null; auth?: Auth }
export type Kind = 'rate-limited' | 'blocked' | 'not-allowed' | 'unreachable' | 'error'
export type Result = {
  id: string; name: string; network: string; http: string; status: 'ok' | 'needs-key' | Kind
  error: string | null; latency_ms: number | null; min_ms: number | null; version: string | null
  health: string | null; slot: number | null; ws: string | null; ws_ms: number | null
  methods: Record<string, string>; details?: Record<string, string>; slot_lag?: number
}

/* ---------------------------------------------------------------- endpoints */

export function loadEndpoints(path = join(ROOT, 'endpoints.json')): Endpoint[] {
  return JSON.parse(readFileSync(path, 'utf8')).endpoints
}

export function addQuery(url: string, name: string, value: string): string {
  const u = new URL(url)
  u.searchParams.append(name, value)
  return u.toString()
}

/** [httpUrl, wsUrl, headers] with the key applied, or null when the key is not set. */
export function resolve(ep: Endpoint, env: Record<string, string | undefined> = process.env):
  [string, string | null, Record<string, string>] | null {
  const auth = ep.auth
  if (!auth) return [ep.http, ep.ws ?? null, {}]
  const key = env[auth.env]
  if (!key) return null
  if (auth.type === 'header') return [ep.http, ep.ws ?? null, { [auth.name]: key }]
  return [addQuery(ep.http, auth.name, key), ep.ws ? addQuery(ep.ws, auth.name, key) : null, {}]
}

/** Hide keys in URLs before printing them. */
export function redact(url: string): string {
  if (!url.includes('?')) return url
  const u = new URL(url)
  for (const [k, v] of [...u.searchParams]) {
    if (['api-key', 'api_key', 'apikey', 'key', 'token'].includes(k.toLowerCase()) && v !== 'FREE') u.searchParams.set(k, '***')
  }
  return u.toString().replace(/%2A/g, '*')
}

/* ---------------------------------------------------------------- JSON-RPC */

export class RpcError extends Error {
  constructor(public kind: Kind, public detail: string) { super(`${kind}: ${detail}`) }
}

/** Name the failure the way a developer would describe it. */
export function classify(status: number | null, body = ''): Kind {
  const b = body.toLowerCase()
  if (status === 429 || b.includes('too many requests') || b.includes('rate limit')) return 'rate-limited'
  if (status === 401 || status === 403 || b.includes('unauthorized') || b.includes('api key') || b.includes('forbidden')) return 'blocked'
  if (['paid plan', 'upgrade', 'not available', 'disabled', 'not supported', 'method not found', 'too many accounts',
    'excluded from account secondary indexes'].some((s) => b.includes(s))) return 'not-allowed'
  if (status === null) return 'unreachable'
  return 'error'
}

export async function rpc(url: string, method: string, params: unknown[] = [], headers: Record<string, string> = {},
  timeoutMs = TIMEOUT_MS): Promise<[unknown, number]> {
  const t0 = performance.now()
  let res: Response
  try {
    res = await fetch(url, {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'user-agent': USER_AGENT, ...headers },
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }),
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch (e) {
    throw new RpcError('unreachable', String((e as Error).cause ?? (e as Error).message).slice(0, 200))
  }
  const text = await res.text()
  const ms = performance.now() - t0
  if (!res.ok) throw new RpcError(classify(res.status, text), `HTTP ${res.status} ${text.slice(0, 300).trim()}`)
  let data: { result?: unknown; error?: { message?: string } | string }
  try { data = JSON.parse(text) } catch { throw new RpcError('error', `not JSON: ${text.slice(0, 120)}`) }
  if (data.error !== undefined) {
    const msg = typeof data.error === 'object' ? data.error.message ?? JSON.stringify(data.error) : String(data.error)
    throw new RpcError(classify(200, msg), msg.slice(0, 200))
  }
  return [data.result, ms]
}

/* ---------------------------------------------------------------- WebSocket */

/** Connect, send slotSubscribe, resolve with ms until the first slotNotification. */
export function wsFirstSlot(url: string, headers: Record<string, string> = {}, timeoutMs = 10_000): Promise<number> {
  return new Promise((ok, fail) => {
    const t0 = performance.now()
    const Ws = WebSocket as unknown as new (u: string, o?: unknown) => WebSocket
    const ws = Object.keys(headers).length ? new Ws(url, { headers }) : new Ws(url)
    const done = (f: () => void) => { clearTimeout(timer); try { ws.close() } catch { /* already closed */ } f() }
    const timer = setTimeout(() => done(() => fail(new RpcError('error', 'no slot notification within timeout'))), timeoutMs)
    ws.onopen = () => ws.send(JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'slotSubscribe' }))
    ws.onmessage = (ev) => {
      const msg = JSON.parse(String(ev.data))
      if (msg.error) done(() => fail(new RpcError(classify(200, JSON.stringify(msg.error)), JSON.stringify(msg.error).slice(0, 200))))
      else if (msg.method === 'slotNotification') done(() => ok(performance.now() - t0))
    }
    ws.onerror = (ev) => {
      const m = String((ev as ErrorEvent).message ?? 'connection failed')
      const code = Number(m.match(/\b([45]\d\d)\b/)?.[1] ?? NaN)
      done(() => fail(new RpcError(Number.isNaN(code) ? 'unreachable' : classify(code, m), m.slice(0, 200))))
    }
  })
}

/* ---------------------------------------------------------------- checks */

export function median(xs: number[]): number | null {
  if (!xs.length) return null
  const s = [...xs].sort((a, b) => a - b)
  const m = s.length >> 1
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

export async function checkEndpoint(ep: Endpoint, samples = 5, doWs = true): Promise<Result> {
  const r: Result = { id: ep.id, name: ep.name, network: ep.network, http: ep.http, status: 'ok', error: null,
    latency_ms: null, min_ms: null, version: null, health: null, slot: null, ws: null, ws_ms: null, methods: {} }
  const res = resolve(ep)
  if (!res) return { ...r, status: 'needs-key', error: `set ${ep.auth!.env} to check` }
  const [http, ws, headers] = res
  const times: number[] = []
  for (let i = 0; i < samples; i++) {
    try {
      const [slot, ms] = await rpc(http, 'getSlot', [{ commitment: 'confirmed' }], headers)
      times.push(ms)
      r.slot = slot as number
    } catch (e) {
      const err = e as RpcError
      return { ...r, status: err.kind, error: err.detail }
    }
    await sleep(150)
  }
  r.latency_ms = Math.round(median(times)!)
  r.min_ms = Math.round(Math.min(...times))
  for (const [key, method] of [['version', 'getVersion'], ['health', 'getHealth']] as const) {
    try {
      const [v] = await rpc(http, method, [], headers)
      r[key] = typeof v === 'object' && v ? (v as Record<string, string>)['solana-core'] : String(v)
    } catch (e) { r[key] = (e as RpcError).kind }
  }
  for (const [name, [method, params]] of Object.entries(METHODS)) {
    if (MAINNET_ONLY.has(name) && ep.network !== 'mainnet') continue
    try {
      await rpc(http, method, params, headers, 30_000)
      r.methods[name] = 'ok'
    } catch (e) {
      r.methods[name] = (e as RpcError).kind
      ;(r.details ??= {})[name] = (e as RpcError).detail
    }
    await sleep(150)
  }
  if (doWs) {
    if (!ws) r.ws = 'none'
    else {
      try { r.ws_ms = Math.round(await wsFirstSlot(ws, headers)); r.ws = 'ok' } catch (e) {
        r.ws = (e as RpcError).kind ?? 'error'
        ;(r.details ??= {}).ws = (e as RpcError).detail ?? String(e)
      }
    }
  }
  return r
}

/** Read every live endpoint's slot at the same moment and compare it with the highest on its network. */
export function applySlotLag(results: Result[], slots: (number | null)[]): void {
  const live = results.filter((r) => r.status === 'ok')
  live.forEach((r, i) => { if (slots[i] != null) (r as Result & { _s?: number })._s = slots[i]! })
  for (const net of new Set(live.map((r) => r.network))) {
    const same = live.filter((r) => r.network === net && (r as Result & { _s?: number })._s != null) as (Result & { _s: number })[]
    const top = Math.max(...same.map((r) => r._s))
    for (const r of same) { r.slot_lag = top - r._s; delete (r as Partial<typeof r>)._s }
  }
}

export async function run(endpoints: Endpoint[], samples: number, doWs: boolean): Promise<Result[]> {
  const results = await Promise.all(endpoints.map((ep) => checkEndpoint(ep, samples, doWs)))
  const live = endpoints.filter((_, i) => results[i].status === 'ok')
  const slots = await Promise.all(live.map(async (ep) => {
    const [http, , headers] = resolve(ep)!
    try { return (await rpc(http, 'getSlot', [{ commitment: 'processed' }], headers))[0] as number } catch { return null }
  }))
  applySlotLag(results, slots)
  return results
}

/* ---------------------------------------------------------------- output */

const mark = (v?: string | null) => (v === 'ok' ? 'yes' : v == null || v === 'none' ? '-' : v)

export function toMarkdown(results: Result[], when: string): string {
  const cols = ['Endpoint', 'Network', 'Status', 'Median ms', 'Slot lag', 'WebSocket', ...Object.keys(METHODS), 'Version']
  const rows = results.map((r) => {
    const ws = r.ws === 'ok' ? `yes (${r.ws_ms} ms)` : mark(r.ws)
    return [`\`${redact(r.http)}\``, r.network, r.status === 'ok' ? 'up' : r.status, String(r.latency_ms ?? '-'),
      String(r.slot_lag ?? '-'), ws, ...Object.keys(METHODS).map((m) => mark(r.methods[m])), String(r.version ?? '-')]
  })
  return [`Measured ${when} from one machine. Latency depends on where you run it, so run the checker yourself.`, '',
    `| ${cols.join(' | ')} |`, `|${'---|'.repeat(cols.length)}`, ...rows.map((r) => `| ${r.join(' | ')} |`)].join('\n') + '\n'
}

export function toText(results: Result[]): string {
  return results.map((r) => {
    if (r.status !== 'ok') return `${r.status.padEnd(12)} ${redact(r.http)}  ${r.error ?? ''}`
    const m = Object.entries(r.methods).map(([k, v]) => `${k}=${mark(v)}`).join(' ')
    const ws = r.ws === 'ok' ? `${r.ws_ms}ms` : mark(r.ws)
    return `${'up'.padEnd(12)} ${redact(r.http)}\n             median ${r.latency_ms} ms, min ${r.min_ms} ms, ` +
      `slot lag ${r.slot_lag ?? '-'}, ws ${ws}, v${r.version}\n             ${m}`
  }).join('\n')
}

/* ---------------------------------------------------------------- CLI */

function parseArgs(argv: string[]) {
  const a = { network: 'mainnet', urls: [] as string[], ws: null as string | null, samples: 5, noWs: false,
    json: false, markdown: null as string | null }
  for (let i = 0; i < argv.length; i++) {
    const f = argv[i]
    if (f === '--network') a.network = argv[++i]
    else if (f === '--url') a.urls.push(argv[++i])
    else if (f === '--ws') a.ws = argv[++i]
    else if (f === '--samples') a.samples = Number(argv[++i])
    else if (f === '--no-ws') a.noWs = true
    else if (f === '--json') a.json = true
    else if (f === '--markdown') a.markdown = argv[++i]
    else throw new Error(`unknown flag ${f}`)
  }
  return a
}

async function main() {
  const a = parseArgs(process.argv.slice(2))
  const eps: Endpoint[] = a.urls.length
    ? a.urls.map((u, i) => ({ id: `url${i}`, name: u, network: 'mainnet', http: u, ws: a.urls.length === 1 ? a.ws : null, auth: null }))
    : loadEndpoints().filter((e) => a.network === 'all' || e.network === a.network)
  const results = await run(eps, a.samples, !a.noWs)
  const when = new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC'
  if (a.markdown) writeFileSync(a.markdown, toMarkdown(results, when))
  console.log(a.json ? JSON.stringify(results, null, 2) : toText(results))
  process.exitCode = results.some((r) => r.status === 'ok') ? 0 : 1
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main()

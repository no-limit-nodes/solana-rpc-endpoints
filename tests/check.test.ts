import { test, before, after } from 'node:test'
import assert from 'node:assert/strict'
import { createServer, type Server } from 'node:http'
import type { AddressInfo } from 'node:net'
import {
  RpcError, addQuery, applySlotLag, checkEndpoint, classify, loadEndpoints, median, redact, resolve, rpc, toMarkdown,
  type Result,
} from '../src/check.ts'

let server: Server
let url = ''

before(async () => {
  server = createServer((req, res) => {
    let body = ''
    req.on('data', (c) => (body += c))
    req.on('end', () => {
      const { method } = JSON.parse(body)
      const reply = (code: number, obj: unknown) => { res.writeHead(code, { 'content-type': 'application/json' }); res.end(JSON.stringify(obj)) }
      if (method === 'getSlot') reply(200, { jsonrpc: '2.0', id: 1, result: 123 })
      else if (method === 'limited') reply(429, { error: 'Too many requests' })
      else if (method === 'paid') reply(200, { jsonrpc: '2.0', id: 1, error: { code: -1, message: 'available for paid plans only' } })
      else if (method === 'key') reply(200, { jsonrpc: '2.0', id: 1, result: req.headers['x-api-key'] })
      else reply(401, { error: 'Unauthorized' })
    })
  })
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r))
  url = `http://127.0.0.1:${(server.address() as AddressInfo).port}/`
})
after(() => server.close())

test('classify names failures', () => {
  assert.equal(classify(429), 'rate-limited')
  assert.equal(classify(200, 'Too many requests for a specific RPC call'), 'rate-limited')
  assert.equal(classify(403), 'blocked')
  assert.equal(classify(401, 'Unauthorized'), 'blocked')
  assert.equal(classify(200, "Method 'getProgramAccounts' is available for paid plans only"), 'not-allowed')
  assert.equal(classify(200, 'Too many accounts requested'), 'not-allowed')
  assert.equal(classify(null, 'timed out'), 'unreachable')
  assert.equal(classify(500, 'boom'), 'error')
})

test('resolve applies header and query keys, or skips without one', () => {
  const h = { id: 'a', name: 'a', network: 'mainnet', http: 'https://a.example', ws: 'wss://a.example',
    auth: { type: 'header' as const, name: 'x-api-key', env: 'K' } }
  assert.equal(resolve(h, {}), null)
  assert.deepEqual(resolve(h, { K: 's' }), ['https://a.example', 'wss://a.example', { 'x-api-key': 's' }])
  const q = { ...h, http: 'https://b.example/', ws: 'wss://b.example/', auth: { type: 'query' as const, name: 'api-key', env: 'K' } }
  assert.deepEqual(resolve(q, { K: 's' }), ['https://b.example/?api-key=s', 'wss://b.example/?api-key=s', {}])
  assert.equal(addQuery('https://c.example/?a=1', 'b', '2'), 'https://c.example/?a=1&b=2')
})

test('redact hides keys but keeps the shared FREE key', () => {
  assert.equal(redact('https://x.example/?api-key=secret'), 'https://x.example/?api-key=***')
  assert.equal(redact('https://x.example/?api_key=FREE'), 'https://x.example/?api_key=FREE')
  assert.equal(redact('https://x.example'), 'https://x.example')
})

test('median', () => {
  assert.equal(median([3, 1, 2]), 2)
  assert.equal(median([4, 1, 2, 3]), 2.5)
  assert.equal(median([]), null)
})

test('applySlotLag compares within each network', () => {
  const base = { methods: {} } as unknown as Result
  const rs = [
    { ...base, status: 'ok', network: 'mainnet' }, { ...base, status: 'ok', network: 'mainnet' },
    { ...base, status: 'blocked', network: 'mainnet' }, { ...base, status: 'ok', network: 'devnet' },
  ] as Result[]
  applySlotLag(rs, [100, 97, 5000])
  assert.deepEqual(rs.map((r) => r.slot_lag), [0, 3, undefined, 0])
})

test('rpc against a mock server', async () => {
  assert.equal((await rpc(url, 'getSlot'))[0], 123)
  assert.equal((await rpc(url, 'key', [], { 'x-api-key': 'abc' }))[0], 'abc')
  for (const [method, kind] of [['limited', 'rate-limited'], ['paid', 'not-allowed'], ['nope', 'blocked']]) {
    await assert.rejects(rpc(url, method), (e: RpcError) => e.kind === kind)
  }
  await assert.rejects(rpc('http://127.0.0.1:9/', 'getSlot', [], {}, 2000), (e: RpcError) => e.kind === 'unreachable')
})

test('an endpoint without its key is skipped, not called', async () => {
  const r = await checkEndpoint({ id: 'x', name: 'x', network: 'mainnet', http: 'https://x',
    auth: { type: 'header', name: 'x-api-key', env: 'NO_SUCH_KEY_SET' } })
  assert.equal(r.status, 'needs-key')
})

test('markdown table row', () => {
  const r = { http: 'https://x.example/?api-key=s', network: 'mainnet', status: 'ok', latency_ms: 50, slot_lag: 0, ws: 'ok',
    ws_ms: 300, methods: { getProgramAccounts: 'blocked' }, version: '4.4.2' } as unknown as Result
  const md = toMarkdown([r], '2026-12-04 06:00 UTC')
  assert.ok(md.includes('| `https://x.example/?api-key=***` | mainnet | up | 50 | 0 | yes (300 ms) | blocked |'))
})

test('endpoints.json is valid', () => {
  const eps = loadEndpoints()
  assert.equal(new Set(eps.map((e) => e.id)).size, eps.length)
  for (const e of eps) {
    assert.ok(['mainnet', 'devnet', 'testnet'].includes(e.network))
    assert.ok(e.http.startsWith('https://'))
    assert.ok(e.ws == null || e.ws.startsWith('wss://'))
  }
})

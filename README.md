<h1 align="center">Free Solana RPC Endpoints, Tested: Public Mainnet, Devnet and Testnet URLs with a Checker</h1>

<p align="center">
  <b>Every free Solana RPC URL that still answers, what each one blocks, and a checker to test any endpoint yourself.</b><br>
  <sub>A maintained list of public Solana RPC and WebSocket endpoints with measured latency, slot lag, WebSocket support and method support (<code>getProgramAccounts</code>, <code>getTokenLargestAccounts</code>, <code>getSignaturesForAddress</code>, <code>getRecentPrioritizationFees</code>). The checker has no dependencies, in Python and TypeScript. Companion code for <a href="https://nolimitnodes.com/academy/what-is-a-solana-rpc-node">What is a Solana RPC node?</a> on NoLimitNodes Academy.</sub>
</p>

<p align="center">
  <a href="./LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-lightgrey?style=flat-square"></a>
  <a href="#quickstart-python"><img alt="Python" src="https://img.shields.io/badge/language-Python-blue?style=flat-square"></a>
  <a href="#quickstart-typescript"><img alt="TypeScript" src="https://img.shields.io/badge/language-TypeScript-3178C6?style=flat-square"></a>
  <a href="#run-the-tests"><img alt="21 tests" src="https://img.shields.io/badge/tests-21-green?style=flat-square"></a>
  <a href="#the-list"><img alt="Last tested 2026-12-04" src="https://img.shields.io/badge/last%20tested-2026--12--04-green?style=flat-square"></a>
  <a href="https://nolimitnodes.com"><img alt="Powered by NoLimitNodes" src="https://img.shields.io/badge/powered%20by-NoLimitNodes-FBDE00?style=flat-square&labelColor=000000"></a>
  <a href="https://solana.com"><img alt="Solana" src="https://img.shields.io/badge/chain-solana-9945FF?style=flat-square"></a>
</p>

<p align="center">
  <a href="#the-list">The list</a> ·
  <a href="#quickstart-python">Quickstart</a> ·
  <a href="#what-the-checker-measures">What it measures</a> ·
  <a href="#rate-limits-of-the-official-public-endpoints">Rate limits</a> ·
  <a href="#errors-you-will-see">Errors</a> ·
  <a href="#faq">FAQ</a>
</p>

---

## What this is

Most "free Solana RPC" lists online are copied from each other, and half the URLs on them are dead. This repo tests every endpoint before listing it. It answers three questions for each one:

1. **Does it answer?** Measured with `getSlot`, `getVersion` and `getHealth`.
2. **How fast and how fresh?** Median latency over five calls, and how many slots it trails the fastest endpoint.
3. **What does it refuse?** The methods free endpoints most often block: `getProgramAccounts`, `getTokenLargestAccounts`, `getSignaturesForAddress` and `getRecentPrioritizationFees`, plus a WebSocket `slotSubscribe`.

The list lives in [`endpoints.json`](./endpoints.json). The checker reads it, so `python3 python/check.py` tests the whole list from your own machine in about 20 seconds.

**If you've been looking for any of these, you're in the right place:**

- A **free Solana RPC URL** or **public Solana RPC endpoint** that still works
- The **Solana mainnet RPC URL** (`https://api.mainnet.solana.com`) and its **WebSocket URL**
- The **Solana devnet RPC URL** and **testnet RPC URL**
- **Solana RPC rate limits** on the public endpoints
- Why **`getProgramAccounts` returns 403** or "Indexed requests require a personal token"
- A **Solana RPC latency test** or **RPC health check** you can run on any endpoint

## The list

Tested on 2026-12-04. Latency is a median of five `getSlot` calls over a kept-alive connection, from one machine. Yours will differ, so run the checker.

### Free, no sign-up

| Endpoint | Network | WebSocket | Latency | Blocks or limits | Notes |
|---|---|---|---|---|---|
| `https://api.mainnet.solana.com` | mainnet | `wss://api.mainnet.solana.com` | 46 ms | `getTokenLargestAccounts` (429 for that method) | Official. The URL Solana's docs now use |
| `https://api.mainnet-beta.solana.com` | mainnet | `wss://api.mainnet-beta.solana.com` | 50 ms | `getTokenLargestAccounts` (429 for that method) | Official, older hostname. Still answers |
| `https://solana-rpc.publicnode.com` | mainnet | `wss://solana-rpc.publicnode.com` | 148 ms | `getProgramAccounts`, `getTokenLargestAccounts` (403) | PublicNode by Allnodes. Trailed by 4–6 slots |
| `https://solana-mainnet.gateway.tatum.io` | mainnet | none listed | 51 ms | Everything after 5 requests per minute; `getProgramAccounts` is paid-only | Tatum. Fine for a single lookup, not for an app |
| `https://solana.leorpc.com/?api_key=FREE` | mainnet | none listed | 575 ms | `getProgramAccounts` ("Too many accounts requested"); history and index calls returned errors | LeoRPC shared key. Rate-limits quickly |
| `https://api.devnet.solana.com` | devnet | `wss://api.devnet.solana.com` | 50 ms | none of the tested methods | Official. Free test SOL at [faucet.solana.com](https://faucet.solana.com) |
| `https://api.testnet.solana.com` | testnet | `wss://api.testnet.solana.com` | 49 ms | none of the tested methods | Official. For validator and stress testing; can be reset |

`getProgramAccounts` and `getTokenLargestAccounts` are mainnet-only probes, so they are not run on devnet and testnet.

### Tested and not usable without a key (2026-12-04)

| URL | What it returned |
|---|---|
| `https://solana.drpc.org` | "chain is not available on free plan" |
| `https://solana.api.onfinality.io/public` | 429, "Please apply an OnFinality API key" |
| `https://rpc.ankr.com/solana` | 403 |
| `https://mainnet.rpcpool.com` | 403 |
| `https://solana.blockpi.network/v1/rpc/public` | 503 |
| `https://endpoints.omniatech.io/v1/sol/mainnet/public` | 521 |
| `https://solana-api.projectserum.com` | timed out |
| `https://api.metaplex.solana.com`, `https://solana-mainnet.public.blastapi.io`, `https://solana-mainnet.rpc.extrnode.com` | domain no longer resolves |

The raw output of the last full run is in [`RESULTS.md`](./RESULTS.md).

### Private endpoints (API key)

Free endpoints are shared by everyone and blocked or throttled without notice. Solana's own docs say the public endpoints ["are not intended for production applications"](https://solana.com/docs/references/clusters). For a bot, backend or wallet you want your own key. The checker tests these when the key is set:

| Provider | HTTP | WebSocket | Key |
|---|---|---|---|
| **NoLimitNodes** | `https://rpc.mainnet.solana.nolimitnodes.com` | `wss://ws.mainnet.solana.nolimitnodes.com` | `x-api-key` header, `NLN_API_KEY` |
| Helius | `https://mainnet.helius-rpc.com/` | `wss://mainnet.helius-rpc.com/` | `?api-key=` in the URL, `HELIUS_API_KEY` |
| Holosol SuperRPC | `https://holosol.xyz/rpc` | `wss://rpc.holosol.xyz/ws` | `x-holosol-session` header, `HOLOSOL_SESSION` (zero-signup `/x402/claim`) |

NoLimitNodes serves the full Solana RPC API, including `getProgramAccounts` and `getTokenLargestAccounts`, plus WebSockets and Yellowstone gRPC streams. [Register for a 5-day free Pro trial](https://app.nolimitnodes.com/register), no credit card needed. For any other provider, pass its URL with `--url`.

## Who this is for

- **Developers starting on Solana** who need a working RPC URL right now
- **Anyone whose app suddenly gets 403 or 429** from a free endpoint and wants to know why
- **Teams comparing providers** who want numbers from their own region, not a vendor's benchmark
- **Tooling and CI** that needs a health check before using an endpoint

## Quickstart: Python

Python 3.9+, standard library only.

```bash
git clone https://github.com/no-limit-nodes/solana-rpc-endpoints.git
cd solana-rpc-endpoints

python3 python/check.py                          # every mainnet endpoint in the list
python3 python/check.py --network all            # mainnet, devnet and testnet
python3 python/check.py --url https://your-rpc   # any endpoint
python3 python/check.py --markdown RESULTS.md    # write the table
```

Sample output:

```
up           https://api.mainnet.solana.com
             median 46 ms, min 44 ms, slot lag 0, ws 417ms, v4.4.2
             getProgramAccounts=yes getTokenLargestAccounts=rate-limited getSignaturesForAddress=yes getRecentPrioritizationFees=yes
up           https://solana-rpc.publicnode.com
             median 148 ms, min 122 ms, slot lag 4, ws 770ms, v4.5.0-rc.1
             getProgramAccounts=blocked getTokenLargestAccounts=blocked getSignaturesForAddress=yes getRecentPrioritizationFees=yes
needs-key    https://rpc.mainnet.solana.nolimitnodes.com  set NLN_API_KEY to check
```

To include a private endpoint, set its key first:

```bash
export NLN_API_KEY=your-api-key      # from app.nolimitnodes.com
python3 python/check.py
```

## Quickstart: TypeScript

Node 22+, no runtime dependencies (built-in `fetch` and `WebSocket`).

```bash
npm install                       # dev tools only: tsx and typescript
npx tsx src/check.ts
npx tsx src/check.ts --network all --markdown RESULTS.md
npx tsx src/check.ts --url https://your-rpc --ws wss://your-rpc
```

Same flags, same checks, same output as the Python version. Add `--json` to either for machine-readable results, or `--no-ws` to skip the WebSocket test.

## What the checker measures

| Column | How | Why it matters |
|---|---|---|
| Status | `getSlot` at `confirmed` | `up`, `rate-limited`, `blocked`, `not-allowed`, `unreachable` or `needs-key` |
| Median ms | Median of 5 `getSlot` calls on one kept-alive connection | Excludes the TLS handshake, like a real client |
| Slot lag | `getSlot` at `processed` on every endpoint at the same moment, minus the highest | An endpoint a few slots behind serves stale balances and blockhashes |
| WebSocket | `slotSubscribe`, time to the first `slotNotification` | Subscriptions are how apps get pushed updates |
| `getProgramAccounts` | Token-2022 accounts of one small mint | Needed to list token holders and program accounts. Free endpoints often block it |
| `getTokenLargestAccounts` | The largest USDC accounts | Needs a secondary index. Often refused |
| `getSignaturesForAddress` | One signature of the Token program | Wallet and transaction history |
| `getRecentPrioritizationFees` | Recent fees on the Token program | Priority fees for transactions that land |
| Version | `getVersion` | The `solana-core` (Agave) version the endpoint runs |

The whole run makes about 12 requests per endpoint, well inside the official 100 requests per 10 seconds.

## Rate limits of the official public endpoints

From [Solana's cluster documentation](https://solana.com/docs/references/clusters), the same for mainnet, devnet and testnet:

| Limit | Value |
|---|---|
| Requests per 10 seconds per IP | 100 |
| Requests per 10 seconds per IP for a single RPC method | 40 |
| Concurrent connections per IP | 40 |
| New connections per 10 seconds per IP | 40 |
| Data per 30 seconds | 100 MB |

Some heavy methods have tighter limits of their own. In our runs, `getTokenLargestAccounts` returned "Too many requests for a specific RPC call" on the first call.

## Errors you will see

| Error | Where | What it means | What to do |
|---|---|---|---|
| `429 Too Many Requests` | Any public endpoint | You passed the rate limit | Back off using the `Retry-After` header, or use your own key. See [Solana RPC 429 rate limits](https://nolimitnodes.com/academy/solana-rpc-429-rate-limits) |
| `429 Too many requests for a specific RPC call` | `api.mainnet.solana.com` | That method has its own, tighter limit | Use a private endpoint for that method |
| `403 Indexed requests require a personal token` | PublicNode | `getProgramAccounts` needs a key there | Use an endpoint that serves it |
| `403` with no message | Any | Your IP or site is blocked | Solana's docs: "run your own RPC server(s) or find a private service" |
| `Method ... is available for paid plans only` | Tatum | Free tier excludes the method | Use another endpoint |
| `Too many accounts requested` | LeoRPC | `getProgramAccounts` is capped | Use another endpoint |
| `chain is not available on free plan` | dRPC | Solana needs a paid plan there | Use another endpoint |

## Add or fix an endpoint

1. Add an entry to [`endpoints.json`](./endpoints.json): `id`, `name`, `provider`, `network`, `http`, `ws` (or `null`), `auth` (or `null`), `docs`, `notes`.
2. Run `python3 python/check.py --url <your-url>` and paste the output in your pull request.
3. Run the tests.

An endpoint stays on the free list only while it answers `getSlot` without a key.

## Run the tests

Both suites run offline against a local mock RPC server.

```bash
python3 -m unittest discover -s python   # 12 tests
npm test                                 # 9 tests
```

## Repo layout

```
solana-rpc-endpoints/
├── endpoints.json        The list: URLs, WebSocket URLs, auth, notes
├── RESULTS.md            Raw output of the last full run
├── python/
│   ├── check.py          Checker, standard library only
│   └── test_check.py     Offline tests
├── src/check.ts          Checker for Node 22+, no dependencies
└── tests/check.test.ts   Offline tests
```

## FAQ

<details>
<summary><b>What is the Solana mainnet RPC URL?</b></summary>

`https://api.mainnet.solana.com`, with WebSocket `wss://api.mainnet.solana.com`. The older `https://api.mainnet-beta.solana.com` still works and returned the same version in our tests. Both are rate-limited and meant for development, not production.
</details>

<details>
<summary><b>Is there a free Solana RPC for production?</b></summary>

Not one you can rely on. Free endpoints are shared, limited per IP, and can block heavy methods or whole sites without notice. Use a private endpoint with your own key. NoLimitNodes has a [5-day free Pro trial](https://app.nolimitnodes.com/register).
</details>

<details>
<summary><b>Which free Solana RPC supports <code>getProgramAccounts</code>?</b></summary>

In our tests, only the official `api.mainnet.solana.com` (and `api.mainnet-beta.solana.com`) answered it, for a small token. PublicNode returned 403, Tatum said paid plans only, and LeoRPC said "Too many accounts requested". Large queries can still hit the official data limit of 100 MB per 30 seconds.
</details>

<details>
<summary><b>What are the Solana devnet and testnet RPC URLs?</b></summary>

Devnet: `https://api.devnet.solana.com` (WebSocket `wss://api.devnet.solana.com`). Testnet: `https://api.testnet.solana.com` (WebSocket `wss://api.testnet.solana.com`). Get devnet SOL from [faucet.solana.com](https://faucet.solana.com).
</details>

<details>
<summary><b>Why is my latency different from the table?</b></summary>

Latency depends mostly on the distance between you and the endpoint's nearest server. The table comes from one machine. Run the checker where your app runs.
</details>

<details>
<summary><b>What is slot lag?</b></summary>

How many slots an endpoint is behind the most up-to-date endpoint at the same moment. A slot is about 400 ms. An endpoint a few slots behind returns slightly stale balances and blockhashes. See [Slots, blocks and commitment levels, explained](https://nolimitnodes.com/academy/solana-slots-blocks-commitment-explained).
</details>

<details>
<summary><b>How do I set the RPC URL in the Solana CLI?</b></summary>

`solana config set --url https://api.mainnet.solana.com`, or `--url devnet` / `--url testnet`. For a private endpoint, put its full URL there.
</details>

## Learn more on NoLimitNodes Academy

- [What is a Solana RPC node?](https://nolimitnodes.com/academy/what-is-a-solana-rpc-node). What an RPC node does and public versus private endpoints.
- [Solana RPC 429 rate limits](https://nolimitnodes.com/academy/solana-rpc-429-rate-limits). Why you get 429s and how to stay under the limit.
- [Slots, blocks and commitment levels, explained](https://nolimitnodes.com/academy/solana-slots-blocks-commitment-explained). Background for slot lag.
- [Ways to get real-time Solana data, compared](https://nolimitnodes.com/academy/ways-to-get-real-time-solana-data-compared). RPC, WebSocket, gRPC and shreds.
- [NoLimitNodes Academy](https://nolimitnodes.com/academy). The full set of guides and workbooks.

## Contributing

Issues and pull requests are welcome, especially new endpoints and dead ones. Include checker output, and keep the Python and TypeScript checkers behaving the same.

## License

Released under the [MIT License](./LICENSE).

## Related resources

- [NoLimitNodes Solana RPC nodes](https://nolimitnodes.com/products/rpc-nodes), the [RPC quickstart](https://nolimitnodes.com/docs/quickstarts/rpc) and the [WebSocket quickstart](https://nolimitnodes.com/docs/quickstarts/websocket)
- [solana-rpc-snippets](https://github.com/no-limit-nodes/solana-rpc-snippets): copy-paste Solana RPC calls in four languages
- [solana-token-holders](https://github.com/no-limit-nodes/solana-token-holders): list every holder of a token with `getProgramAccounts`
- [send-solana-transactions-that-land](https://github.com/no-limit-nodes/send-solana-transactions-that-land): a sender with simulation, priority fees and safe rebroadcast
- [Solana clusters and public RPC endpoints (official docs)](https://solana.com/docs/references/clusters)
- [Solana RPC API reference (official docs)](https://solana.com/docs/rpc)

## Related repositories

More open-source tools from NoLimitNodes:

- [solana-rpc-snippets](https://github.com/no-limit-nodes/solana-rpc-snippets): Copy-paste Solana RPC API snippets in curl, TypeScript, JavaScript and Python
- [solana-rpc-benchmark](https://github.com/no-limit-nodes/solana-rpc-benchmark): Benchmark latency, error rate and slot lag across Solana RPC endpoints
- [helius-rpc-alternative](https://github.com/no-limit-nodes/helius-rpc-alternative): Migration kit for moving a codebase to another Solana RPC endpoint
- [send-solana-transactions-that-land](https://github.com/no-limit-nodes/send-solana-transactions-that-land): Send Solana transactions with the right blockhash, compute limit and priority fee
- [solana-priority-fee-api](https://github.com/no-limit-nodes/solana-priority-fee-api): Live Solana priority fee and tip estimates
- [solana-token-holders](https://github.com/no-limit-nodes/solana-token-holders): Get every holder of an SPL or Token-2022 token with one RPC call
- [rpcx-examples](https://github.com/no-limit-nodes/rpcx-examples): Custom read-only Solana RPC methods for many wallets in one call

See [all NoLimitNodes repositories](https://github.com/no-limit-nodes).

---

<p align="center">
  <b>Outgrown the free endpoints?</b><br>
  <a href="https://app.nolimitnodes.com/register">Register, get a 5-day free Pro trial, grab your API key →</a>
</p>

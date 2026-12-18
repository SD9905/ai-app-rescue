# Proof of work

These are real, public repos and contributions. None of them is a mockup. Links open on GitHub.

## 1. OrbitMeter — live smart-contract system

**Repo:** [SD9905/orbit-meter](https://github.com/SD9905/orbit-meter)

- Policy-scoped AI-agent payment and x402 allowance vault on Stellar Soroban.
- Live on Stellar Testnet with a verified contract ID and 9 real transactions (deploy, create policy, charge, top-up, revoke).
- 8 Rust contract tests; optimized WASM build; zero-backend static console that reads live RPC state.
- Designed and shipped for Stellar Hacks: Full Orbit (December 2026).

**What it proves for a rescue client:** I can work with unfamiliar protocols, produce verifiable on-chain evidence, and document what is live versus what is optional.

## 2. BYTEX — careful contribution to a large codebase

**Repo:** [BYTEX-TRADE/bytex](https://github.com/BYTEX-TRADE/bytex) · **PR:** [#2326](https://github.com/BYTEX-TRADE/bytex/pull/2326) · **Run report:** [#2328](https://github.com/BYTEX-TRADE/bytex/issues/2328)

- Added a community strategy document for a large .NET 10 trading engine, with reproducible backtest artifacts and an explicit note that the 2025 result was a loss.
- Ran a clean Debian build and a full live-venue verification pass: 65/65 tests passed; found and reported two unrelated documentation/test-selection issues instead of hiding them.
- Reproduced the deterministic backtest twice and documented the exact environment and commands.

**What it proves for a rescue client:** I read the actual code and tests, reproduce results, and report what really happened — including the ugly parts.

## 3. Open Grants Desk — zero-backend web app

**Repo:** [SD9905/open-grants-desk](https://github.com/SD9905/open-grants-desk)

- Two linked, browser-native Open Agentic Web (MVP 0.3) sites.
- 100% static HTML/CSS/ES modules, no build step, no backend.
- Includes a zero-dependency manifest validator and a conformance test suite.
- Built for the Cognizant Open Agentic Web Challenge.

**What it proves for a rescue client:** I can ship a complete web UI with a small surface area, clear run instructions, and tests that can be run without paid services.

## 4. C9 Draft Room — fast product build

**Repo:** [SD9905/c9-draft-room](https://github.com/SD9905/c9-draft-room)

- League of Legends macro scouting and Fearless Draft simulator built for the Cloud9 × JetBrains: Sky’s The Limit Hackathon 2026.
- A user-facing product with a specific audience and fast turnaround.

## A note on how I work

I use AI tools, automated checks, and a lot of reading. I also state clearly what was tested, what was not, and what I could not verify. That is the standard I would want from anyone touching my own repo.

---

Want the same treatment on your codebase? [Open a free scope check](https://github.com/SD9905/ai-app-rescue/issues/new?template=rescue-request.yml).

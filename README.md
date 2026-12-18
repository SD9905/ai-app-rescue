# AI App Rescue

**Your AI-built app almost works. I make it work.**

Fixed-scope bug fixes, build repairs, and CI rescue for founders and small teams shipping with Lovable, Bolt, Cursor, Replit, Claude Code — or by hand.

[Live site](https://sd9905.github.io/ai-app-rescue/) · [Hire on Fiverr](https://www.fiverr.com/sara9905/fix-your-ai-app-bugs-and-build-errors-and-failing-ci) · [Request a free scope check](https://github.com/SD9905/ai-app-rescue/issues/new?template=rescue-request.yml) · [Proof](#proof)

---

## What this is

AI coding tools get a project to 80% fast. The last 20% is where deploys go red, checkout loops, and the error messages stop making sense.

I find the actual cause, make the smallest clean fix, and hand you evidence: a pull request (or patch), the commands I ran, and before/after results.

AI-assisted, human-reviewed. Scope agreed before you order. No fake tests, no hidden failures, no endless hourly billing.

## Services

| Package | Launch price | Best for | What you get |
|---|---:|---|---|
| **Quick Fix** | **$40** | One clear failure | One confirmed bug **or** one failing GitHub Actions workflow fixed and verified; PR or patch; short root-cause note; 1 revision; 48h target |
| **Rescue** | **$100** | A broken flow or a cluster of bugs | Up to 3 related bugs or 1 broken user flow; regression test; build + CI check; verification notes; 2 revisions; 7-day fix warranty; 72h target |
| **Full Rescue** | **$250** | A release that needs to ship | Up to 6 bugs or 2 broken flows; build, CI & deploy-config fixes; regression tests; deployment checklist; handover doc; 3 revisions; 7-day warranty; 5-day target |

Need something recurring? Monthly maintenance retainers start at $199/month. Ask first.

> Launch prices apply to the first clients. Fiverr buyer fees may apply when ordering there.

## Is it a fit?

**Good fit**

- TypeScript / JavaScript: Next.js, React, Node, Vite, Express
- Python: FastAPI, Flask, scripts and data pipelines
- GitHub Actions, Vercel / Netlify / Railway build failures
- Reproducible bugs in AI-generated or hand-written codebases
- Repos that need a careful rescue, not a rewrite

**Not a fit**

- Full product builds or redesigns
- Work on systems you do not own or are not authorized to change
- Malware, CAPTCHA bypass, credential theft, paywall bypass, academic cheating
- Sharing production passwords or long-lived secrets
- “Rewrite everything” or guaranteed outcomes on undocumented third-party services

If your case is borderline, ask. I would rather say “not a fit” than waste your time.

## How it works

1. **Send the failing thing.** Repo link, the exact command or user flow, the error text (redact secrets), and what “fixed” should mean.
2. **I reproduce it and confirm scope.** You get a clear yes/no, the price, what will be delivered, and an ETA before you pay.
3. **Order / approve.** On Fiverr, the package is purchased after we agree on scope. From a GitHub request, I will tell you the next step.
4. **I fix, verify, and deliver.** You receive a PR or patch, the diff summary, the commands I ran, before/after output, and any regression test added.
5. **Merge with a safety net.** Every Rescue and Full Rescue includes a 7-day warranty on the delivered fix. If it regresses under the same conditions, I’ll take another look.

## Proof

I would rather show receipts than adjectives. Here is recent work:

- **[OrbitMeter](https://github.com/SD9905/orbit-meter)** — Rust / Soroban smart contract for policy-scoped AI-agent payments on Stellar. Live on Stellar Testnet, 9 verified on-chain transactions, 8 passing contract tests, and a zero-backend RPC console.
- **[BYTEX upstream contribution](https://github.com/BYTEX-TRADE/bytex/pull/2326)** — community strategy PR plus a [full run report](https://github.com/BYTEX-TRADE/bytex/issues/2328): clean Debian build, deterministic backtest reproduced twice, 65/65 live venue tests observed.
- **[Open Grants Desk](https://github.com/SD9905/open-grants-desk)** — two linked static multi-agent sites built to the Open Agentic Web MVP 0.3 profile, with a zero-dependency conformance test suite.
- **[C9 Draft Room](https://github.com/SD9905/c9-draft-room)** — League of Legends macro scouting and Fearless Draft simulator built for the Cloud9 × JetBrains 2026 hackathon.

Most of these were built inside hackathon timeboxes. That is the pace I bring to a rescue.

## Frequently asked questions

**What exactly is “one bug”?**
One reproducible defect with a clear expected result. If a single root cause causes three visible symptoms, that is one bug. If it turns into an open-ended investigation, I will tell you before doing billable work.

**Do I need to share secrets?**
No. Never share production passwords, private keys, or `.env` values. For private repos, add `SD9905` as a collaborator temporarily, or send a clean archive with no secrets. I use test data or redacted logs.

**How do you work on a private repo?**
Invite [@SD9905](https://github.com/SD9905) with the least access needed, or share an archive. I can open a branch and PR on the repo, or send a patch. Access is removed after delivery.

**Do you use AI?**
Yes. I use AI tools for speed, then review and verify everything against the actual build, tests, and runtime evidence. The deliverable is tested work, not raw AI output.

**What if you can’t fix it?**
If I cannot reproduce or scope the problem, I tell you before you order. If an accepted fix turns out to be impossible, we handle it through the platform’s resolution process — I do not keep money for work I didn’t deliver.

**Can you deploy it too?**
Build, CI, and deployment configuration are in scope. I can help with a deployment only when credentials can be used safely. I never need your long-lived production secrets.

**Is rush delivery available?**
Often, yes. Ask first; when I can fit it in, a 24-hour jump is +$30.

**I’m not sure this is the right package.**
Send the error. A scope check is free, and “not a fit” is a valid answer.

## Run the free triage scanner

This repo includes a read-only, zero-dependency Python scanner that gives a first-pass look at a local repository:

```bash
python tools/rescue_scan.py /path/to/repo
python tools/rescue_scan.py https://github.com/owner/repo
```

It checks manifests, scripts, lockfiles, CI workflows, tests, and basic secret-hygiene signals. It does not run your code and does not prove the absence of bugs. A [sample report](docs/sample-triage.md) is included.

## Contact

- **GitHub:** [Open a rescue request](https://github.com/SD9905/ai-app-rescue/issues/new?template=rescue-request.yml) (public info only — no secrets)
- **Fiverr:** [Hire AI App Rescue on Fiverr](https://www.fiverr.com/sara9905/fix-your-ai-app-bugs-and-build-errors-and-failing-ci) — short link: [fiverr.com/s/vb85daD](https://www.fiverr.com/s/vb85daD)
- **More work:** [github.com/SD9905](https://github.com/SD9905)

---

AI App Rescue is an independent service by Sara ([@SD9905](https://github.com/SD9905)). It is not affiliated with or endorsed by Lovable, Bolt, Replit, Cursor, GitHub, Fiverr, or any other product named above. All trademarks belong to their respective owners.

The scanner in `tools/` is MIT licensed — see [LICENSE](LICENSE).
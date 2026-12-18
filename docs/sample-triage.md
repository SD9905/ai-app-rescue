# Rescue Triage — open-grants-desk

> Read-only first pass. **No repository code was executed.** This is a map of signals, not a full audit.

- **Generated:** 2026-12-18T17:42:18+00:00 · rescue_scan v1.0.0
- **Commit:** `2d2ac8b` (2026-12-18) — Add files via upload
- **Branch:** `main`
- **Files scanned:** 27 · **Manifests:** `package.json`
- **Languages by file count:** JavaScript (8), HTML (2), CSS (1)
- **CI workflows:** none detected

## Quick read

**No high-priority signals found.** 1 warning(s) and 5 note(s) to look at.

## Worth a look

- **[WARN]** _(Dependencies)_ package.json exists but no JavaScript lockfile was found. Installs may resolve differently on every machine.

## Notes & context

- **[INFO]** _(Build)_ Scripts: `serve`, `test`.
- **[INFO]** _(Build)_ No `build` script in package.json (may not need one).
- **[INFO]** _(Build)_ No Node version pinned (.nvmrc / .node-version / engines). Local-vs-CI drift is more likely.
- **[INFO]** _(CI)_ No GitHub Actions workflow found under .github/workflows. If CI lives elsewhere, ignore this.
- **[INFO]** _(Code health)_ 1 TODO/FIXME/HACK marker(s) in source. Not a bug by itself; useful review map.

## Quick checks that passed

- **[OK]** _(Secrets)_ No common secret patterns found in 17 source/config file(s). This is not a guarantee.
- **[OK]** _(Tests)_ package.json declares test script(s): `test` → `node --test tests/conformance.test.mjs`.
- **[OK]** _(Tests)_ 1 test file(s) detected by name/location.

## Suggested next checks

1. Choose one package manager and lockfile; run a clean install from the lockfile, not from floating ranges.
2. If you want a human-reviewed scope: open the repo's 'Free scope check' issue with the exact failing command and the redacted error.

## Limits

- This is a read-only signal map. No repository code was executed and no dependencies were installed.
- A clean scanner result does not mean the app has no bugs; a finding here is a lead, not a verdict.
- Never paste real secrets into a public issue or a bug report. Rotate anything that may have leaked.

---

Built by [AI App Rescue](https://github.com/SD9905/ai-app-rescue) · free to run · share the report, not your secrets.

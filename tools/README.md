# Rescue Triage Scanner

A read-only, zero-dependency Python 3.10+ tool that gives a first-pass map of a repository before a rescue.

It does **not** execute repository code, install dependencies, or contact any service. It checks:

- root manifests and package-manager scripts
- lockfiles and obvious dependency drift
- test files and whether a test script is wired
- GitHub Actions workflow signals (hidden failures, `npm install` vs `npm ci`, pull_request_target, token permissions, missing test commands)
- environment-file handling and common secret patterns (values are always redacted)
- README presence, TODO/FIXME markers, and AI-tool signals

## Run

From the repo root:

```bash
python tools/rescue_scan.py /path/to/repo
python tools/rescue_scan.py https://github.com/owner/repo
python tools/rescue_scan.py . --output triage.md
python tools/rescue_scan.py . --json
```

Cloning public URLs requires `git`; only public HTTPS URLs are supported. No credentials are used or requested.

## What it is not

It is not a vulnerability scanner, a test runner, or a guarantee that the app is healthy. A finding is a lead. The value is in reading the code with context and verifying a reproduction.

## Test

```bash
python -m unittest discover -s tools -p "test_*.py"
```

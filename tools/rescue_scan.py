#!/usr/bin/env python3
"""Rescue Triage Scanner — a read-only, first-pass map of a repository.

Zero third-party dependencies. It never runs code from the scanned repository.
It inspects manifests, scripts, lockfiles, CI workflows, tests, and basic
secret-hygiene signals, then prints a Markdown report (or JSON).

Usage:
    python tools/rescue_scan.py /path/to/repo
    python tools/rescue_scan.py https://github.com/owner/repo
    python tools/rescue_scan.py . --output triage.md
    python tools/rescue_scan.py . --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
MAX_TEXT_BYTES = 512 * 1024
MAX_SECRET_HITS = 25

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "bower_components",
    "vendor",
    "dist",
    "build",
    "out",
    ".next",
    ".nuxt",
    ".output",
    ".svelte-kit",
    ".turbo",
    ".cache",
    ".parcel-cache",
    "coverage",
    ".nyc_output",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    "target",
    ".idea",
    ".vscode",
}

LANGUAGE_BY_EXT = {
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".py": "Python",
    ".rs": "Rust",
    ".cs": "C#",
    ".go": "Go",
    ".java": "Java",
    ".kt": "Kotlin",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".sql": "SQL",
    ".sh": "Shell",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
}

CODE_EXTENSIONS = set(LANGUAGE_BY_EXT) - {".html", ".css", ".scss", ".sql", ".sh"}

MANIFEST_NAMES = {
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "Pipfile",
    "Cargo.toml",
    "go.mod",
    "composer.json",
    "Gemfile",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "deno.json",
    "deno.jsonc",
}
MANIFEST_SUFFIXES = (".csproj", ".fsproj", ".vbproj", ".sln")

LOCKFILES = [
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lockb",
    "bun.lock",
    "uv.lock",
    "poetry.lock",
    "Pipfile.lock",
    "Cargo.lock",
    "go.sum",
    "composer.lock",
    "Gemfile.lock",
    "packages.lock.json",
]

JS_MANAGER_LOCKS = ["package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "bun.lock"]

ENV_EXAMPLES = {".env.example", ".env.sample", ".env.template", ".env.dist", ".env.defaults"}

SECRET_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|gho_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{24,}\b")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    (
        "database URL with a password",
        re.compile(r"(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^/\s:@\"']+:[^/\s@\"']+@"),
    ),
]

TEST_FILE_PATTERNS = [
    re.compile(r"(?:^|/)test_[^/]+\.py$"),
    re.compile(r"(?:^|/)[^/]+_test\.py$"),
    re.compile(r"(?:^|/)[^/]+\.(?:test|spec)\.[cm]?[jt]sx?$"),
    re.compile(r"(?:^|/)[^/]+Tests?\.(?:cs|java|kt)$"),
]

INLINE_TEST_PATTERNS = [
    ("Rust", re.compile(r"#\[(?:cfg\(test\)|test)\]")),
    ("Go", re.compile(r"(?m)^func\s+Test\w+\s*\(")),
    (".NET", re.compile(r"\[(?:Fact|Theory|Test|TestMethod)\]")),
    ("Java/Kotlin", re.compile(r"@Test\b")),
]

TODO_RE = re.compile(r"\b(?:TODO|FIXME|HACK|XXX)\b")


def rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def run_git(args: list[str], cwd: Path, timeout: int = 30) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "", str(exc)


def clone_public_repo(url: str, dest: Path) -> tuple[bool, str]:
    """Clone a public URL. Never prompts for credentials."""
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    base = ["clone", "--depth", "1", "--quiet", "--no-tags", url, str(dest)]
    attempts = [base]
    if os.name == "nt":
        # Some Windows machines have a broken Schannel setup in restricted shells.
        attempts.append(["-c", "http.sslBackend=openssl", *base])
    last_error = ""
    for args in attempts:
        try:
            proc = subprocess.run(
                ["git", *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
                env=env,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            last_error = str(exc)
            continue
        if proc.returncode == 0:
            return True, ""
        last_error = (proc.stderr or proc.stdout or "git clone failed").strip()
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
    return False, last_error


def make_work_dir() -> Path:
    """Create a clean working directory for a URL clone.

    RESCUE_SCAN_TMPDIR lets constrained environments (for example a sandboxed
    workspace or a CI job) choose a known writable parent directory.
    """
    base = os.environ.get("RESCUE_SCAN_TMPDIR")
    if base:
        parent = Path(base).expanduser()
        parent.mkdir(parents=True, exist_ok=True)
        return parent / f"rescue-scan-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    return Path(tempfile.mkdtemp(prefix="rescue-scan-"))


def read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_TEXT_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def walk_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            try:
                if path.is_symlink() or not path.is_file():
                    continue
            except OSError:
                continue
            yield path


class Triage:
    def __init__(self, root: Path, label: str):
        self.root = root
        self.label = label
        self.findings: list[dict[str, str]] = []
        self.meta: dict[str, object] = {}
        self.notes: list[str] = []

    def add(self, severity: str, area: str, message: str) -> None:
        self.findings.append({"severity": severity, "area": area, "message": message})

    def to_dict(self) -> dict:
        ordered = []
        rank = {"high": 0, "warn": 1, "info": 2, "ok": 3}
        for finding in sorted(self.findings, key=lambda f: (rank.get(f["severity"], 9), f["area"])):
            ordered.append(finding)
        counts = Counter(f["severity"] for f in self.findings)
        return {
            "tool": "rescue_scan",
            "version": VERSION,
            "generated_at": self.meta.get("generated_at"),
            "label": self.label,
            "meta": self.meta,
            "counts": {key: counts.get(key, 0) for key in ("high", "warn", "info", "ok")},
            "findings": ordered,
            "notes": self.notes,
        }


def scan_repository(root: Path, label: str) -> Triage:
    t = Triage(root, label)
    t.meta["generated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    t.meta["scanner_version"] = VERSION

    # --- git metadata -----------------------------------------------------
    is_git = (root / ".git").exists() or (root / ".git").is_file()
    tracked: set[str] = set()
    if is_git:
        rc, out, _ = run_git(["rev-parse", "--is-inside-work-tree"], root)
        is_git = rc == 0 and out.strip() == "true"
    if is_git:
        rc, out, _ = run_git(["ls-files"], root)
        if rc == 0:
            tracked = {line.strip() for line in out.splitlines() if line.strip()}
        rc, branch, _ = run_git(["rev-parse", "--abbrev-ref", "HEAD"], root)
        if rc == 0:
            t.meta["branch"] = branch.strip()
        rc, log, _ = run_git(["log", "-1", "--format=%h%x09%cs%x09%s"], root)
        if rc == 0 and log:
            bits = log.split("\t", 2)
            if len(bits) == 3:
                t.meta["commit"], t.meta["commit_date"], t.meta["commit_subject"] = bits
        rc, status, _ = run_git(["status", "--porcelain"], root)
        if rc == 0:
            dirty = len([line for line in status.splitlines() if line.strip()])
            t.meta["dirty_files"] = dirty
            if dirty:
                t.add("info", "Git", f"Working tree has {dirty} uncommitted change(s); scan may include local state.")
    t.meta["is_git_repo"] = bool(is_git)

    # --- inventory --------------------------------------------------------
    files = list(walk_files(root))
    t.meta["files_scanned"] = len(files)
    languages = Counter()
    total_bytes = 0
    for path in files:
        try:
            total_bytes += path.stat().st_size
        except OSError:
            pass
        lang = LANGUAGE_BY_EXT.get(path.suffix.lower())
        if lang:
            languages[lang] += 1
    t.meta["languages"] = dict(languages.most_common(8))
    t.meta["bytes_scanned"] = total_bytes

    rels = {rel(p, root) for p in files}
    manifest_hits = sorted(
        r for r in rels if Path(r).name in MANIFEST_NAMES or Path(r).name.endswith(MANIFEST_SUFFIXES)
    )
    t.meta["manifests"] = manifest_hits[:12]
    t.meta["lockfiles"] = sorted([r for r in rels if Path(r).name in LOCKFILES])

    # --- root package.json ------------------------------------------------
    scripts: dict[str, str] = {}
    dependencies: set[str] = set()
    pkg: dict = {}
    pkg_path = root / "package.json"
    if pkg_path.exists():
        raw = read_text(pkg_path)
        if raw:
            try:
                pkg = json.loads(raw)
                if not isinstance(pkg, dict):
                    pkg = {}
            except json.JSONDecodeError as exc:
                t.add("warn", "Build", f"Root package.json is not valid JSON: {exc.msg} (line {exc.lineno}).")
                pkg = {}
    if pkg:
        scripts = pkg.get("scripts") or {}
        if not isinstance(scripts, dict):
            scripts = {}
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            deps = pkg.get(key) or {}
            if isinstance(deps, dict):
                dependencies.update(deps.keys())
        t.meta["package_manager"] = (
            "pnpm" if "pnpm-lock.yaml" in rels else
            "yarn" if "yarn.lock" in rels else
            "bun" if ("bun.lockb" in rels or "bun.lock" in rels) else
            "npm" if "package-lock.json" in rels else
            "unknown"
        )
        t.add("info", "Build", "Scripts: " + (", ".join(f"`{k}`" for k in scripts) if scripts else "none declared in package.json") + ".")
        test_keys = [k for k in scripts if k == "test" or k.startswith("test:") or k.startswith("test-")]
        if test_keys:
            rendered = "; ".join(f"`{k}` → `{scripts[k]}`" for k in test_keys)
            t.add("ok", "Tests", f"package.json declares test script(s): {rendered}.")
        else:
            t.add("warn", "Tests", "Root package.json has no `test` script. Tests may exist but are not wired to the standard command.")
        if scripts.get("build"):
            t.add("ok", "Build", f"package.json declares a build script: `{scripts['build']}`.")
        else:
            frontend = dependencies.intersection(
                {"next", "react", "react-dom", "vite", "vue", "svelte", "nuxt", "@angular/core", "astro"}
            )
            if frontend:
                t.add("warn", "Build", "A frontend framework is present but package.json has no `build` script.")
            else:
                t.add("info", "Build", "No `build` script in package.json (may not need one).")
        if "packageManager" in pkg:
            t.add("info", "Build", f"package.json pins packageManager: `{pkg['packageManager']}`.")
        if pkg.get("engines"):
            t.add("info", "Build", "Node engines field: " + json.dumps(pkg.get("engines"), ensure_ascii=False) + ".")
        elif not any((root / n).exists() for n in (".nvmrc", ".node-version", ".tool-versions")):
            t.add("info", "Build", "No Node version pinned (.nvmrc / .node-version / engines). Local-vs-CI drift is more likely.")

    # --- lockfile sanity ---------------------------------------------------
    js_locks = [name for name in JS_MANAGER_LOCKS if name in rels]
    if len(js_locks) > 1:
        t.add("warn", "Dependencies", "Multiple JavaScript lockfiles found: " + ", ".join(f"`{x}`" for x in js_locks) + ". Pick one package manager to avoid drift.")
    elif js_locks:
        t.add("ok", "Dependencies", f"JavaScript lockfile present: `{js_locks[0]}`.")
    elif pkg:
        t.add("warn", "Dependencies", "package.json exists but no JavaScript lockfile was found. Installs may resolve differently on every machine.")

    # --- tests -------------------------------------------------------------
    test_files = []
    inline_test_files: Counter = Counter()
    for path in files:
        r = rel(path, root)
        if path.suffix.lower() not in CODE_EXTENSIONS:
            continue
        if any(p.search(r) for p in TEST_FILE_PATTERNS):
            test_files.append(r)
            continue
        parts = r.lower().split("/")
        if any(part in {"test", "tests", "__tests__", "spec", "specs"} for part in parts[:-1]):
            test_files.append(r)
            continue
        text = read_text(path)
        if text:
            for lang, pattern in INLINE_TEST_PATTERNS:
                if pattern.search(text):
                    inline_test_files[lang] += 1
                    break
    t.meta["test_file_count"] = len(test_files)
    t.meta["inline_test_file_count"] = sum(inline_test_files.values())
    if test_files and inline_test_files:
        t.add("ok", "Tests", f"{len(test_files)} test file(s) detected; inline tests also found in {sum(inline_test_files.values())} file(s).")
    elif test_files:
        t.add("ok", "Tests", f"{len(test_files)} test file(s) detected by name/location.")
    elif inline_test_files:
        details = ", ".join(f"{lang}: {count}" for lang, count in inline_test_files.items())
        t.add("ok", "Tests", f"Inline test blocks detected ({details} file(s)). Run the project's native test command to confirm.")
    else:
        t.add("warn", "Tests", "No test files detected by common naming conventions. Regression protection may be missing.")

    # --- CI workflows ------------------------------------------------------
    wf_dir = root / ".github" / "workflows"
    workflows = sorted(
        p for p in wf_dir.glob("*") if p.is_file() and p.suffix.lower() in {".yml", ".yaml"}
    ) if wf_dir.is_dir() else []
    t.meta["ci_workflows"] = [rel(p, root) for p in workflows]
    if not workflows:
        t.add("info", "CI", "No GitHub Actions workflow found under .github/workflows. If CI lives elsewhere, ignore this.")
    else:
        t.add("ok", "CI", f"{len(workflows)} GitHub Actions workflow file(s) found.")
        for wf in workflows:
            name = rel(wf, root)
            text = read_text(wf) or ""
            if not re.search(r"(?m)^\s*on\s*:", text):
                t.add("warn", "CI", f"`{name}` has no recognizable `on:` trigger.")
            if not re.search(r"(?m)^permissions\s*:", text):
                t.add("info", "CI", f"`{name}` has no top-level `permissions:` block; consider least-privilege tokens.")
            if "continue-on-error: true" in text:
                t.add("warn", "CI", f"`{name}` uses `continue-on-error: true`; a failing step may be hidden.")
            if "pull_request_target" in text:
                t.add("warn", "CI", f"`{name}` uses `pull_request_target`; review whether untrusted PR code can reach secrets.")
            if re.search(r"\bnpm\s+install\b", text) and "package-lock.json" in rels:
                t.add("warn", "CI", f"`{name}` runs `npm install` although package-lock.json exists. Prefer `npm ci` for reproducible CI.")
            if re.search(r"\byarn\s+install\b", text) and not re.search(r"frozen-lockfile|immutable", text) and "yarn.lock" in rels:
                t.add("info", "CI", f"`{name}` runs `yarn install` without `--frozen-lockfile`; the lockfile may be silently updated.")
            if re.search(r"\bpnpm\s+install\b", text) and not re.search(r"frozen-lockfile", text) and "pnpm-lock.yaml" in rels:
                t.add("info", "CI", f"`{name}` runs `pnpm install` without `--frozen-lockfile`.")
            if not re.search(r"(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test|pytest|vitest|jest|go\s+test|dotnet\s+test|cargo\s+test|mvn\s+test|gradlew?\s+test", text):
                t.add("info", "CI", f"`{name}` has no obvious test command. If tests run elsewhere, ignore this.")

    # --- environment files & secret hygiene -------------------------------
    env_like = sorted(
        r for r in rels
        if Path(r).name == ".env" or (Path(r).name.startswith(".env.") and Path(r).name not in ENV_EXAMPLES)
    )
    gitignore = root / ".gitignore"
    gitignore_text = read_text(gitignore) if gitignore.exists() else ""
    has_gitignore = gitignore.exists()
    if any(Path(r).name in ENV_EXAMPLES for r in rels):
        t.add("ok", "Secrets", "An .env example/template exists (good for documenting required variables).")
    for env_rel in env_like:
        is_tracked = env_rel in tracked if is_git else True
        if is_tracked:
            t.add("high", "Secrets", f"Environment file appears to be committed/shared: `{env_rel}`. Remove it from git, rotate real values, and keep a `.env.example` instead.")
        else:
            t.add("info", "Secrets", f"Untracked environment file present: `{env_rel}`. Fine if it stays ignored.")
    if not has_gitignore:
        t.add("warn", "Secrets", "No .gitignore found. Add one that excludes .env files, keys, and build output.")
    elif not re.search(r"(?m)^\s*\.env(?:\.\*)?\s*$|^\s*\*\.env\b|\b\.env\b", gitignore_text):
        t.add("info", "Secrets", ".gitignore does not obviously exclude `.env`. Double-check before committing.")

    # Secret-pattern scan over source/config files only. Never print the value.
    scan_candidates = []
    for path in files:
        r = rel(path, root)
        if path.suffix.lower() in {".md", ".mdx", ".rst", ".txt", ".lock", ".sum", ".svg", ".map"}:
            continue
        if path.name in ENV_EXAMPLES:
            continue
        if path.name in LOCKFILES:
            continue
        if path.suffix.lower() not in CODE_EXTENSIONS and path.name not in {".env"} and not path.name.startswith(".env.") and path.suffix.lower() not in {".json", ".yaml", ".yml", ".toml", ".ini", ".conf", ".properties"}:
            continue
        scan_candidates.append(path)

    hits: list[tuple[str, str, int]] = []
    for path in scan_candidates:
        text = read_text(path)
        if text is None:
            continue
        r = rel(path, root)
        for label, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(text):
                line_no = text.count("\n", 0, match.start()) + 1
                hits.append((label, r, line_no))
                if len(hits) >= MAX_SECRET_HITS:
                    break
            if len(hits) >= MAX_SECRET_HITS:
                break
        if len(hits) >= MAX_SECRET_HITS:
            break
    if hits:
        seen = set()
        for label, r, line_no in hits:
            key = (label, r, line_no)
            if key in seen:
                continue
            seen.add(key)
            t.add("high", "Secrets", f"Possible {label} in `{r}:{line_no}` (value redacted). Verify and rotate if real.")
        if len(hits) >= MAX_SECRET_HITS:
            t.notes.append(f"Secret scan stopped after {MAX_SECRET_HITS} hits. Review manually.")
    elif scan_candidates:
        t.add("ok", "Secrets", f"No common secret patterns found in {len(scan_candidates)} source/config file(s). This is not a guarantee.")

    # --- docs, markers, AI-tool signals ------------------------------------
    if "README.md" not in rels and "readme.md" not in rels:
        t.add("info", "Docs", "No README.md at the repo root; setup and run steps may be undocumented.")
    todo_count = 0
    for path in files:
        if path.suffix.lower() not in CODE_EXTENSIONS:
            continue
        text = read_text(path)
        if text:
            todo_count += len(TODO_RE.findall(text))
    if todo_count:
        t.add("info", "Code health", f"{todo_count} TODO/FIXME/HACK marker(s) in source. Not a bug by itself; useful review map.")

    ai_signals = []
    for dep in ("lovable-tagger", "@lovable.dev/tagger", "bolt", "vite"):
        if dep in dependencies:
            if dep == "vite":
                continue
            ai_signals.append(dep)
    for marker in (".lovable", ".bolt", ".replit", ".cursor", ".claude", "replit.nix", "CLAUDE.md", "AGENTS.md", "components.json"):
        if (root / marker).exists():
            ai_signals.append(marker)
    if ai_signals:
        t.add("info", "Context", "AI/dev-tool signals: " + ", ".join(f"`{x}`" for x in sorted(set(ai_signals))) + ".")

    # --- what this report cannot say --------------------------------------
    t.notes.extend(
        [
            "This is a read-only signal map. No repository code was executed and no dependencies were installed.",
            "A clean scanner result does not mean the app has no bugs; a finding here is a lead, not a verdict.",
            "Never paste real secrets into a public issue or a bug report. Rotate anything that may have leaked.",
        ]
    )
    return t


SEVERITY_LABELS = {"high": "HIGH", "warn": "WARN", "info": "INFO", "ok": "OK"}


def render_markdown(result: dict) -> str:
    meta = result["meta"]
    lines = [f"# Rescue Triage — {result['label']}", ""]
    lines.append("> Read-only first pass. **No repository code was executed.** This is a map of signals, not a full audit.")
    lines.append("")
    lines.append(f"- **Generated:** {meta.get('generated_at', '')} · rescue_scan v{result['version']}")
    if meta.get("commit"):
        lines.append(f"- **Commit:** `{meta['commit']}` ({meta.get('commit_date', 'unknown date')}) — {meta.get('commit_subject', '')}")
    if meta.get("branch"):
        lines.append(f"- **Branch:** `{meta['branch']}`")
    lines.append(f"- **Files scanned:** {meta.get('files_scanned', 0)} · **Manifests:** {', '.join(f'`{m}`' for m in meta.get('manifests', [])) or 'none detected'}")
    langs = meta.get("languages") or {}
    if langs:
        lines.append("- **Languages by file count:** " + ", ".join(f"{name} ({count})" for name, count in langs.items()))
    lines.append(f"- **CI workflows:** {', '.join(f'`{w}`' for w in meta.get('ci_workflows', [])) or 'none detected'}")
    lines.append("")

    counts = result["counts"]
    lines.append("## Quick read")
    lines.append("")
    if counts["high"]:
        lines.append(f"**{counts['high']} high-priority signal(s)**, {counts['warn']} warning(s), {counts['info']} note(s). Address the HIGH items before sharing the repo publicly.")
    elif counts["warn"]:
        lines.append(f"**No high-priority signals found.** {counts['warn']} warning(s) and {counts['info']} note(s) to look at.")
    else:
        lines.append(f"**No high-priority or warning signals found** in the static checks. {counts['info']} informational note(s). The app still needs real testing.")
    lines.append("")

    sections = [
        ("high", "High priority"),
        ("warn", "Worth a look"),
        ("info", "Notes & context"),
        ("ok", "Quick checks that passed"),
    ]
    for severity, title in sections:
        items = [f for f in result["findings"] if f["severity"] == severity]
        if not items:
            continue
        lines.append(f"## {title}")
        lines.append("")
        for finding in items:
            lines.append(f"- **[{SEVERITY_LABELS[severity]}]** _({finding['area']})_ {finding['message']}")
        lines.append("")

    lines.append("## Suggested next checks")
    lines.append("")
    suggestions = []
    if counts["high"]:
        suggestions.append("Handle HIGH findings first. Do not share the repo or logs publicly until possible secrets are removed and rotated.")
    if any(f["area"] == "Build" and f["severity"] == "warn" for f in result["findings"]):
        suggestions.append("Run the documented build command in a clean environment and capture the first real error. Compare the Node/Python version with the failing environment.")
    if any(f["area"] == "Tests" for f in result["findings"] if f["severity"] == "warn"):
        suggestions.append("Add or wire a minimal test that reproduces the bug before changing code. A failing test is the acceptance criterion.")
    if any(f["area"] == "CI" and f["severity"] == "warn" for f in result["findings"]):
        suggestions.append("Reproduce the CI workflow locally with the same install command, versions, and environment variables (use dummy values locally).")
    if any(f["area"] == "Dependencies" and f["severity"] == "warn" for f in result["findings"]):
        suggestions.append("Choose one package manager and lockfile; run a clean install from the lockfile, not from floating ranges.")
    if not suggestions:
        suggestions.append("Run the build and test commands in a clean checkout; capture the exact command, expected result, actual result, and shortest useful log.")
    suggestions.append("If you want a human-reviewed scope: open the repo's 'Free scope check' issue with the exact failing command and the redacted error.")
    for index, suggestion in enumerate(suggestions, 1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    lines.append("## Limits")
    lines.append("")
    for note in result["notes"]:
        lines.append(f"- {note}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("Built by [AI App Rescue](https://github.com/SD9905/ai-app-rescue) · free to run · share the report, not your secrets.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rescue_scan",
        description="Read-only first-pass triage of a repository. Never executes repository code.",
    )
    parser.add_argument("target", help="Local repository path or public https Git URL")
    parser.add_argument("--output", "-o", help="Write the Markdown report to this file")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown")
    parser.add_argument("--version", action="version", version=f"rescue_scan {VERSION}")
    args = parser.parse_args(argv)

    target = args.target
    work_dir: Path | None = None
    if re.match(r"^https?://", target):
        work_dir = make_work_dir()
        clone_root = work_dir / "repo"
        ok, error = clone_public_repo(target, clone_root)
        if not ok:
            sys.stderr.write("Could not clone the repository (only public repos are supported; no credentials are used).\n")
            sys.stderr.write((error or "unknown clone error")[:600] + "\n")
            shutil.rmtree(work_dir, ignore_errors=True)
            return 2
        root = clone_root
        label = target.rstrip("/").removesuffix(".git").split("/")[-1] or "repository"
    else:
        root = Path(target).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            sys.stderr.write(f"Not a directory: {target}\n")
            return 2
        label = root.name

    try:
        triage = scan_repository(root, label)
        result = triage.to_dict()
        result["source"] = target if re.match(r"^https?://", target) else "local directory"
        if args.json:
            payload = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
            if args.output:
                Path(args.output).write_text(payload, encoding="utf-8")
                print(f"Wrote {args.output}")
            else:
                print(payload, end="")
        else:
            markdown = render_markdown(result)
            if args.output:
                Path(args.output).write_text(markdown, encoding="utf-8")
                print(f"Wrote {args.output}")
            else:
                print(markdown)
        return 0
    finally:
        if work_dir:
            shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())

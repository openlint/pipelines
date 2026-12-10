#!/usr/bin/env python3
"""
expand_corpus.py — SCALE expansion of the Spectral-pipeline corpus via the
byte-size-partition method (beats GitHub code search's 1,000-results/query cap).

The bare keyword query `spectral path:.github/workflows` reports ~1,280 total but
only the first 1,000 are pageable. We partition by matched-file byte size (`size:`
qualifier) into bands each < the cap, page each band fully, and union the repos.
Adaptive: any band whose total_count >= SPLIT_AT is bisected recursively.

Phases (each checkpointed so a rate-limit stall never loses work):
  1 collect    -> expansion/candidates.json   {repo: [paths]}   (NEW vs corpus)
  2 fetch      -> expansion/wf/<safe>.yml      raw workflow YAML
  3 classify   -> expansion/kept.json / dropped.json  (content-verify)
  4 characterize+merge  (run separately: --merge)

Usage:
  python3 expand_corpus.py --collect
  python3 expand_corpus.py --fetch
  python3 expand_corpus.py --classify
  python3 expand_corpus.py --merge     # characterize kept + fold into corpus.*
"""
import json, subprocess, time, pathlib, sys, re, os, base64
from collections import Counter

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent                      # research/spectral-research/pipelines
EXP = HERE / "expansion"
WF = EXP / "wf"
EXP.mkdir(exist_ok=True); WF.mkdir(exist_ok=True)

CORPUS_PATH = ROOT / "corpus.json"
CAND_PATH = EXP / "candidates.json"
KEPT_PATH = EXP / "kept.json"
DROPPED_PATH = EXP / "dropped.json"

SPLIT_AT = 900          # bisect a size band if total_count >= this
PER_PAGE = 100
MAX_PAGES = 10          # GitHub hard cap: 1000 results/query

BARE_QUERY = "spectral path:.github/workflows"


def safe(repo): return repo.replace("/", "__")


# ---------------------------------------------------------------- rate limiting
def wait_for_search_budget(min_remaining=2):
    while True:
        r = subprocess.run(["gh", "api", "rate_limit", "--jq", ".resources.code_search"],
                           capture_output=True, text=True)
        try:
            cs = json.loads(r.stdout)
        except Exception:
            time.sleep(5); continue
        if cs.get("remaining", 0) >= min_remaining:
            return
        wait = max(cs.get("reset", 0) - int(time.time()), 3) + 2
        print(f"    [rate] code_search exhausted; sleeping {min(wait,65)}s", flush=True)
        time.sleep(min(wait, 65))


def code_search(q, page=1):
    """Return (total_count, [(repo, path), ...]) for one page."""
    wait_for_search_budget()
    r = subprocess.run(
        ["gh", "api", "-X", "GET", "search/code",
         "-f", f"q={q}", "-f", f"per_page={PER_PAGE}", "-f", f"page={page}"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        # transient (secondary rate limit etc.) — back off and retry once
        time.sleep(8)
        wait_for_search_budget()
        r = subprocess.run(
            ["gh", "api", "-X", "GET", "search/code",
             "-f", f"q={q}", "-f", f"per_page={PER_PAGE}", "-f", f"page={page}"],
            capture_output=True, text=True,
        )
    try:
        data = json.loads(r.stdout)
    except Exception:
        print(f"    [warn] unparseable response for {q!r} p{page}: {r.stdout[:120]} {r.stderr[:120]}", flush=True)
        return 0, []
    total = data.get("total_count", 0)
    items = [(it["repository"]["full_name"], it.get("path", "")) for it in data.get("items", [])]
    return total, items


# ------------------------------------------------------------------- phase 1
def sweep_band(lo, hi, acc, depth=0):
    """Sweep one size band [lo,hi]; recursively bisect if it hits the cap."""
    q = f"{BARE_QUERY} size:{lo}..{hi}"
    total, first = code_search(q, page=1)
    ind = "  " * depth
    print(f"{ind}band {lo}..{hi}: total={total}", flush=True)
    if total >= SPLIT_AT and hi - lo > 1:
        mid = (lo + hi) // 2
        sweep_band(lo, mid, acc, depth + 1)
        sweep_band(mid + 1, hi, acc, depth + 1)
        return
    for r, p in first:
        acc.setdefault(r, set()).add(p)
    pages = min(MAX_PAGES, (min(total, 1000) + PER_PAGE - 1) // PER_PAGE)
    for page in range(2, pages + 1):
        _, items = code_search(q, page=page)
        if not items:
            break
        for r, p in items:
            acc.setdefault(r, set()).add(p)
    print(f"{ind}  -> collected {sum(1 for _ in first)}+ (running repos={len(acc)})", flush=True)


def phase_collect():
    corpus = json.load(open(CORPUS_PATH))
    known = {c["repo"].lower() for c in corpus}
    acc = {}
    # top-level bands; sweep_band bisects any that hit the cap
    bands = [(0, 400), (401, 700), (701, 1000), (1001, 1500),
             (1501, 2200), (2201, 3500), (3501, 6000), (6001, 380000)]
    for lo, hi in bands:
        sweep_band(lo, hi, acc)
    # fold in the 42 already collected by collect_new.py (with their paths unknown -> discover on fetch)
    prev = EXP / "new_candidates.txt"
    if prev.exists():
        for line in prev.read_text().splitlines():
            line = line.strip()
            if line and "/" in line:
                acc.setdefault(line, set())
    new = {r: sorted(p) for r, p in acc.items() if r.lower() not in known}
    json.dump(new, open(CAND_PATH, "w"), indent=2)
    print(f"\nCOLLECT DONE: {len(acc)} repos matched, {len(new)} NEW (not in {len(known)}-repo corpus).")
    print(f"  -> {CAND_PATH}")


# ------------------------------------------------------------------- phase 2
def gh_contents_raw(repo, path):
    r = subprocess.run(
        ["gh", "api", "-H", "Accept: application/vnd.github.raw",
         f"repos/{repo}/contents/{path}"],
        capture_output=True, text=True,
    )
    if r.returncode == 0 and r.stdout:
        return r.stdout
    return None


def list_workflow_files(repo):
    """When we have no path (the 42), enumerate .github/workflows on default branch."""
    r = subprocess.run(["gh", "api", f"repos/{repo}/contents/.github/workflows",
                        "--jq", ".[].path"], capture_output=True, text=True)
    if r.returncode != 0:
        return []
    return [l for l in r.stdout.splitlines() if l.strip().endswith((".yml", ".yaml"))]


def phase_fetch():
    cands = json.load(open(CAND_PATH))
    repos = sorted(cands)
    done = 0
    for i, repo in enumerate(repos, 1):
        out = WF / f"{safe(repo)}.yml"
        if out.exists() and out.stat().st_size > 0:
            done += 1
            continue
        paths = cands[repo] or list_workflow_files(repo)
        blob = []
        for p in paths[:6]:
            c = gh_contents_raw(repo, p)
            if c:
                blob.append(f"### {p}\n{c}")
        out.write_text("\n\n".join(blob), encoding="utf-8")
        done += 1
        if i % 25 == 0:
            print(f"  fetched {i}/{len(repos)} (last: {repo})", flush=True)
    print(f"FETCH DONE: {done}/{len(repos)} workflow blobs -> {WF}")


# ------------------------------------------------------------------- phase 3
NEGATIVE = re.compile(r"spectralops|spectral_dsn|get\.spectralops\.io|sigs\.spectralops\.io", re.I)
STRONG_POSITIVE = re.compile(
    r"stoplight|@stoplight/spectral|spectral-cli|spectral[-_ ]?action|"
    r"spectral\s+lint|lint[:\-]spectral|npx\s+spectral|spectral\.ya?ml|"
    r"spectral[-_]?ruleset|spectral:oas|spectral:asyncapi|spectral-owasp|"
    r"spectral[-_]?version|install\s+spectral", re.I)
WEAK_SPECTRAL = re.compile(r"(?<![a-zA-Z])spectral(?![a-zA-Z])", re.I)
API_CONTEXT = re.compile(r"openapi|asyncapi|swagger|\boas\b|\boas3\b|api[-_ ]?spec|arazzo", re.I)


def phase_classify():
    cands = json.load(open(CAND_PATH))
    kept, dropped, missing = [], [], []
    for repo in sorted(cands):
        path = WF / f"{safe(repo)}.yml"
        if not path.exists() or path.stat().st_size == 0:
            missing.append(repo); continue
        t = path.read_text(encoding="utf-8", errors="replace")
        if NEGATIVE.search(t) and not STRONG_POSITIVE.search(t):
            dropped.append({"repo": repo, "reason": "spectralops-negative"}); continue
        if not (STRONG_POSITIVE.search(t) or (WEAK_SPECTRAL.search(t) and API_CONTEXT.search(t))):
            dropped.append({"repo": repo, "reason": "no-stoplight-signal"}); continue
        # record matched workflow paths from the fetched blob
        paths = re.findall(r"^### (.+)$", t, re.M) or cands.get(repo, [])
        kept.append({"repo": repo, "url": f"https://github.com/{repo}", "paths": paths})
    json.dump(kept, open(KEPT_PATH, "w"), indent=2)
    json.dump(dropped, open(DROPPED_PATH, "w"), indent=2)
    print(f"CLASSIFY DONE: kept={len(kept)} dropped={len(dropped)} missing={len(missing)}")
    print("  drop reasons:", dict(Counter(d["reason"] for d in dropped)))
    if missing:
        print(f"  missing (fetch failed, re-run --fetch): {len(missing)}")


# ------------------------------------------------------------------- phase 4
def characterize_one(repo, url, paths, text):
    t = text; low = t.lower()
    invoke = []
    if "stoplightio/spectral-action" in low: invoke.append("spectral-action")
    if re.search(r"npx\s+@?stoplight/spectral|npx\s+spectral", low): invoke.append("npx-cli")
    if re.search(r"npm\s+i(nstall)?\s+.*spectral|@stoplight/spectral-cli", low):
        if "spectral-action" not in low or "spectral-cli" in low: invoke.append("global-cli")
    if re.search(r"docker.*stoplight/spectral|stoplight/spectral.*docker", low): invoke.append("docker")
    if not invoke:
        invoke.append("cli-bare" if "spectral lint" in low else "other")
    invoke = sorted(set(invoke))
    pin = "n/a"
    m = re.search(r"stoplightio/spectral-action@([^\s'\"]+)", t)
    if m:
        ref = m.group(1)
        pin = ("latest (floating)" if ref == "latest"
               else "sha (pinned)" if re.fullmatch(r"[0-9a-f]{40}", ref)
               else "version tag" if re.match(r"v?\d", ref) else ref)
    triggers = [kw for kw in ("pull_request", "push", "workflow_dispatch", "schedule", "workflow_call", "release")
                if re.search(r"\b" + kw + r"\b", t)]
    has_pr = "pull_request" in triggers
    path_filtered = bool(re.search(r"^\s*paths:", t, re.M))
    changed_only = "changed-files" in low
    ruleset = "default/implicit"
    if re.search(r"spectral_ruleset:|--ruleset|-r\s+\.?spectral|ruleset:", t): ruleset = "explicit ruleset"
    if re.search(r"curl\s+http.*spectral|wget\s+http.*spectral", low) or re.search(r"extends:\s*\n?\s*-?\s*https?://", low):
        ruleset = "remote/shared ruleset"
    if re.search(r"\.config/spectral|tools/spectral|rulesets?/", low) and ruleset == "explicit ruleset":
        ruleset = "dedicated ruleset dir"
    security = bool(re.search(r"owasp|spectral-owasp|security", low))
    advisory = bool(re.search(r"continue-on-error:\s*true", low))
    fail_sev = bool(re.search(r"fail-severity|fail_severity", low))
    sarif = "sarif" in low; reviewdog = "reviewdog" in low
    pr_comment = bool(re.search(r"add-pr-comment|pull-request-comment|github_step_summary|step_summary|create-comment", low))
    n_action = len(re.findall(r"stoplightio/spectral-action", t)); n_lint = len(re.findall(r"spectral lint", low))
    score = sum([has_pr, path_filtered, ruleset != "default/implicit",
                 ruleset in ("remote/shared ruleset", "dedicated ruleset dir"),
                 pin == "sha (pinned)", not advisory, security,
                 (sarif or reviewdog or pr_comment)])
    return {
        "repo": repo, "url": url, "workflow": paths[0] if paths else "",
        "n_workflows_matched": len(paths), "invoke": invoke, "action_pin": pin,
        "triggers": triggers, "has_pr": has_pr, "path_filtered": path_filtered,
        "changed_files_only": changed_only, "ruleset": ruleset, "security_rules": security,
        "advisory_only": advisory, "fail_severity_set": fail_sev, "sarif": sarif,
        "reviewdog": reviewdog, "pr_comment_or_summary": pr_comment,
        "n_spectral_steps": n_action + n_lint, "maturity": score,
    }


def phase_merge():
    kept = json.load(open(KEPT_PATH))
    corpus = json.load(open(CORPUS_PATH))
    known = {c["repo"].lower() for c in corpus}
    dataset = json.load(open(ROOT / "dataset.json"))

    added = 0
    new_rows = []
    for k in kept:
        repo = k["repo"]
        if repo.lower() in known:
            continue
        # strip the "### path" headers back out to get raw yaml text for characterize
        blob = (WF / f"{safe(repo)}.yml").read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"^### .+$", "", blob, flags=re.M)
        corpus.append({"repo": repo, "url": k["url"], "paths": k["paths"]})
        known.add(repo.lower())
        new_rows.append(characterize_one(repo, k["url"], k["paths"], text))
        # persist raw workflow into the canonical workflows/ dir
        (ROOT / "workflows" / f"{safe(repo)}.yml").write_text(blob, encoding="utf-8")
        added += 1

    corpus.sort(key=lambda c: c["repo"].lower())
    json.dump(corpus, open(CORPUS_PATH, "w"), indent=2)

    dataset.extend(new_rows)
    dataset.sort(key=lambda r: (-r["maturity"], r["repo"].lower()))
    json.dump(dataset, open(ROOT / "dataset.json", "w"), indent=2)

    # refresh corpus.md (simple listing) + stats
    lines = [f"# Spectral-in-pipelines corpus ({len(corpus)} content-verified repos)", ""]
    for c in corpus:
        lines.append(f"- [{c['repo']}]({c['url']}) — {', '.join(c['paths']) or '.github/workflows'}")
    (ROOT / "corpus.md").write_text("\n".join(lines) + "\n")

    mh = Counter(r["maturity"] for r in dataset)
    print(f"MERGE DONE: +{added} repos -> corpus now {len(corpus)}")
    print(f"  dataset now {len(dataset)} rows; maturity hist: {dict(sorted(mh.items()))}")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--collect": phase_collect()
    elif arg == "--fetch": phase_fetch()
    elif arg == "--classify": phase_classify()
    elif arg == "--merge": phase_merge()
    else:
        print(__doc__)
        sys.exit(1)

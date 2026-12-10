#!/usr/bin/env python3
import json, os, re, glob

B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the census directory
corpus = {c["repo"]: c for c in json.load(open(f"{B}/corpus.json"))}

def safe(repo): return repo.replace("/", "__")

rows = []
for repo, c in corpus.items():
    path = f"{B}/wf_all/{safe(repo)}.yml"
    if not os.path.exists(path):
        continue
    t = open(path, encoding="utf-8", errors="replace").read()
    low = t.lower()

    # --- Invocation method ---
    invoke = []
    if "stoplightio/spectral-action" in low:
        invoke.append("spectral-action")
    if re.search(r"npx\s+@?stoplight/spectral|npx\s+spectral", low):
        invoke.append("npx-cli")
    if re.search(r"npm\s+i(nstall)?\s+.*spectral|@stoplight/spectral-cli", low):
        if "spectral-action" not in low or "spectral-cli" in low:
            invoke.append("global-cli")
    if re.search(r"docker.*stoplight/spectral|stoplight/spectral.*docker", low):
        invoke.append("docker")
    if not invoke:
        if "spectral lint" in low:
            invoke.append("cli-bare")
        else:
            invoke.append("other")
    invoke = sorted(set(invoke))

    # --- Action version pinning ---
    pin = "n/a"
    m = re.search(r"stoplightio/spectral-action@([^\s'\"]+)", t)
    if m:
        ref = m.group(1)
        if ref == "latest":
            pin = "latest (floating)"
        elif re.fullmatch(r"[0-9a-f]{40}", ref):
            pin = "sha (pinned)"
        elif re.match(r"v?\d", ref):
            pin = "version tag"
        else:
            pin = ref

    # --- Triggers ---
    triggers = []
    for kw in ("pull_request", "push", "workflow_dispatch", "schedule", "workflow_call", "release"):
        if re.search(r"\b" + kw + r"\b", t):
            triggers.append(kw)
    has_pr = "pull_request" in triggers

    # --- Path filtering ---
    path_filtered = bool(re.search(r"^\s*paths:", t, re.M))

    # --- Changed-files-only ---
    changed_only = "changed-files" in low or "tj-actions/changed-files" in low

    # --- Ruleset source ---
    ruleset = "default/implicit"
    if re.search(r"spectral_ruleset:|--ruleset|-r\s+\.?spectral|ruleset:", t):
        ruleset = "explicit ruleset"
    if re.search(r"curl\s+http.*spectral|wget\s+http.*spectral", low) or re.search(r"extends:\s*\n?\s*-?\s*https?://", low):
        ruleset = "remote/shared ruleset"
    if re.search(r"\.config/spectral|tools/spectral|rulesets?/", low):
        if ruleset == "explicit ruleset":
            ruleset = "dedicated ruleset dir"

    # --- Security ruleset? ---
    security = bool(re.search(r"owasp|spectral-owasp|security", low))

    # --- Fail behavior ---
    advisory = "continue-on-error: true" in low.replace(" ", " ")
    advisory = bool(re.search(r"continue-on-error:\s*true", low))
    fail_sev = bool(re.search(r"fail-severity|fail_severity", low))

    # --- Output integrations ---
    sarif = "sarif" in low
    reviewdog = "reviewdog" in low
    pr_comment = bool(re.search(r"add-pr-comment|pull-request-comment|github_step_summary|step_summary|create-comment", low))

    # --- Multiple spectral jobs/steps ---
    n_action = len(re.findall(r"stoplightio/spectral-action", t))
    n_lint = len(re.findall(r"spectral lint", low))

    # --- Maturity score (heuristic, 0-8) ---
    score = 0
    if has_pr: score += 1
    if path_filtered: score += 1
    if ruleset != "default/implicit": score += 1
    if ruleset in ("remote/shared ruleset", "dedicated ruleset dir"): score += 1
    if pin == "sha (pinned)": score += 1
    if not advisory: score += 1   # actually gates
    if security: score += 1
    if sarif or reviewdog or pr_comment: score += 1

    rows.append({
        "repo": repo,
        "url": c["url"],
        "workflow": c["paths"][0],
        "n_workflows_matched": len(c["paths"]),
        "invoke": invoke,
        "action_pin": pin,
        "triggers": triggers,
        "has_pr": has_pr,
        "path_filtered": path_filtered,
        "changed_files_only": changed_only,
        "ruleset": ruleset,
        "security_rules": security,
        "advisory_only": advisory,
        "fail_severity_set": fail_sev,
        "sarif": sarif,
        "reviewdog": reviewdog,
        "pr_comment_or_summary": pr_comment,
        "n_spectral_steps": n_action + n_lint,
        "maturity": score,
    })

rows.sort(key=lambda r: (-r["maturity"], r["repo"].lower()))
json.dump(rows, open(f"{B}/dataset.json", "w"), indent=2)

# --- Aggregate stats ---
def freq(key, listval=False):
    d = {}
    for r in rows:
        vals = r[key] if listval else [r[key]]
        for v in vals:
            v = str(v)
            d[v] = d.get(v, 0) + 1
    return dict(sorted(d.items(), key=lambda x: -x[1]))

def count(pred):
    return sum(1 for r in rows if pred(r))

N = len(rows)
stats = {
    "total": N,
    "invoke": freq("invoke", True),
    "action_pin": freq("action_pin"),
    "ruleset": freq("ruleset"),
    "has_pr_trigger": count(lambda r: r["has_pr"]),
    "path_filtered": count(lambda r: r["path_filtered"]),
    "changed_files_only": count(lambda r: r["changed_files_only"]),
    "security_rules": count(lambda r: r["security_rules"]),
    "advisory_only": count(lambda r: r["advisory_only"]),
    "sarif": count(lambda r: r["sarif"]),
    "reviewdog": count(lambda r: r["reviewdog"]),
    "pr_comment_or_summary": count(lambda r: r["pr_comment_or_summary"]),
    "action_latest_floating": count(lambda r: r["action_pin"] == "latest (floating)"),
    "action_sha_pinned": count(lambda r: r["action_pin"] == "sha (pinned)"),
    "maturity_hist": freq("maturity"),
}
json.dump(stats, open(f"{B}/stats_out.json", "w"), indent=2)

print(f"Characterized {N} repos")
print(json.dumps(stats, indent=2))

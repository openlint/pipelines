#!/usr/bin/env python3
"""
assess_pipeline.py — automated governance assessment of a public GitHub repo's
Spectral CI, grounded in the API Evangelist "State of Spectral in API Pipelines"
paper (a census of 1,005 real pipelines) and the API Commons tool family.

For any owner/repo it:
  1. resolves the default branch,
  2. downloads .github/workflows/* and any Spectral rulesets into a temp tree,
  3. runs @api-common/governance-pipeline-auditor (the 8-point maturity rubric),
  4. cross-references the corpus dataset for percentile context, and
  5. emits a per-repo report (JSON + HTML) and a ready-to-file GitHub issue.

Reusable across the whole corpus — no target is hard-coded.

Usage:
  assess_pipeline.py <owner/repo> [--out DIR] [--issue] [--branch BRANCH]
  assess_pipeline.py --corpus-top N        # assess the N highest-maturity corpus repos

Requires: gh (authenticated), node, the auditor at ../../../../commons/governance-pipeline-auditor
"""
import argparse, json, os, subprocess, sys, tempfile, base64, pathlib

HERE = pathlib.Path(__file__).resolve().parent
CORPUS = HERE.parent / "dataset.json"
AUDITOR = HERE.parents[3] / "commons" / "governance-pipeline-auditor" / "bin" / "cli.js"

# Ruleset locations the auditor's collect.js knows about (mirror them when fetching).
RULESET_FILES = [".spectral.yaml", ".spectral.yml", ".spectral.json", ".spectral.js"]
RULESET_DIRS = [".config/spectral", "tools/spectral", "rulesets", "ruleset", ".spectral"]


def gh_json(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return json.loads(r.stdout)


def default_branch(repo):
    meta = gh_json(f"repos/{repo}")
    return meta.get("default_branch", "main") if meta else "main"


def fetch_dir(repo, branch, path, dest_root):
    """Download every file in a repo directory into dest_root/path."""
    listing = gh_json(f"repos/{repo}/contents/{path}?ref={branch}")
    if not isinstance(listing, list):
        return 0
    n = 0
    for item in listing:
        if item.get("type") != "file":
            continue
        blob = gh_json(f"repos/{repo}/contents/{item['path']}?ref={branch}")
        if not blob or "content" not in blob:
            continue
        content = base64.b64decode(blob["content"])
        out = dest_root / item["path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(content)
        n += 1
    return n


def fetch_file(repo, branch, path, dest_root):
    blob = gh_json(f"repos/{repo}/contents/{path}?ref={branch}")
    if not blob or "content" not in blob:
        return False
    out = dest_root / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(blob["content"]))
    return True


def materialize(repo, branch, dest_root):
    """Recreate the parts of the repo the auditor inspects."""
    counts = {"workflows": 0, "rulesets": 0}
    counts["workflows"] = fetch_dir(repo, branch, ".github/workflows", dest_root)
    for f in RULESET_FILES:
        if fetch_file(repo, branch, f, dest_root):
            counts["rulesets"] += 1
    for d in RULESET_DIRS:
        counts["rulesets"] += fetch_dir(repo, branch, d, dest_root)
    return counts


def run_auditor(repo_root, html_out):
    r = subprocess.run(
        ["node", str(AUDITOR), str(repo_root), "--json", "--html", str(html_out)],
        capture_output=True, text=True,
    )
    # cli prints JSON to stdout with --json; HTML written to file.
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        sys.stderr.write(r.stdout + "\n" + r.stderr + "\n")
        return None


def corpus_context(repo):
    if not CORPUS.exists():
        return None
    data = json.load(open(CORPUS))
    total = len(data)
    scores = sorted(x["maturity"] for x in data)
    row = next((x for x in data if x["repo"].lower() == repo.lower()), None)
    return {"total": total, "row": row, "scores": scores}


def percentile_at_or_below(scores, s):
    below = sum(1 for x in scores if x <= s)
    return round(100 * below / len(scores))


def assess(repo, out_dir, branch=None):
    branch = branch or default_branch(repo)
    slug = repo.replace("/", "__")
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp) / slug
        root.mkdir()
        counts = materialize(repo, branch, root)
        html_out = out_dir / f"{slug}.audit.html"
        audit = run_auditor(root, html_out)
    if audit is None:
        return None
    ctx = corpus_context(repo)
    result = {
        "repo": repo, "branch": branch, "fetched": counts,
        "audit": audit, "corpus": None,
    }
    if ctx:
        s = audit.get("score", audit.get("maturity"))
        result["corpus"] = {
            "total": ctx["total"],
            "in_corpus": ctx["row"] is not None,
            "corpus_maturity": ctx["row"]["maturity"] if ctx["row"] else None,
            "percentile": percentile_at_or_below(ctx["scores"], s) if s is not None else None,
        }
    (out_dir / f"{slug}.audit.json").write_text(json.dumps(result, indent=2))
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", nargs="?", help="owner/repo")
    ap.add_argument("--out", default=str(HERE / "reports"))
    ap.add_argument("--branch")
    ap.add_argument("--corpus-top", type=int)
    args = ap.parse_args()

    targets = []
    if args.corpus_top:
        data = json.load(open(CORPUS))
        targets = [x["repo"] for x in sorted(data, key=lambda r: -r["maturity"])[: args.corpus_top]]
    elif args.repo:
        targets = [args.repo]
    else:
        ap.error("give a repo or --corpus-top N")

    for repo in targets:
        print(f"\n=== assessing {repo} ===")
        res = assess(repo, args.out, args.branch)
        if not res:
            print("  FAILED")
            continue
        a = res["audit"]
        c = res["corpus"] or {}
        band = (a.get("maturity") or {}).get("label", "")
        print(f"  score {a.get('score')}/8  {band}  "
              f"| fetched {res['fetched']}  | percentile {c.get('percentile')}")


if __name__ == "__main__":
    main()

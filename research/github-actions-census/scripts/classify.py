#!/usr/bin/env python3
"""Filter the raw corpus down to genuine Stoplight-Spectral API-linting usage,
excluding false positives (SpectralOps secrets-scanning, incidental org-name
matches, unrelated 'spectral' tools with no Stoplight/API-lint signal)."""
import json, os, re

B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the census directory
corpus = json.load(open(f"{B}/corpus_master.json"))

def safe(repo): return repo.replace("/", "__")

NEGATIVE = re.compile(r"spectralops|spectral_dsn|get\.spectralops\.io|sigs\.spectralops\.io", re.I)

# Strong positive: unambiguous Stoplight Spectral signal on its own.
STRONG_POSITIVE = re.compile(
    r"stoplight|@stoplight/spectral|spectral-cli|spectral[-_ ]?action|"
    r"spectral\s+lint|lint[:\-]spectral|npx\s+spectral|spectral\.ya?ml|"
    r"spectral[-_]?ruleset|spectral:oas|spectral:asyncapi|spectral-owasp|"
    r"spectral[-_]?version|install\s+spectral",
    re.I,
)

# Weak positive: bare word "spectral" (word boundary) needs API-linting context
# nearby to disambiguate from astronomy/chemistry/unrelated "spectral" repos.
WEAK_SPECTRAL = re.compile(r"(?<![a-zA-Z])spectral(?![a-zA-Z])", re.I)
API_CONTEXT = re.compile(r"openapi|asyncapi|swagger|\boas\b|\boas3\b|api[-_ ]?spec|arazzo", re.I)

kept, dropped, missing = [], [], []
for c in corpus:
    repo = c["repo"]
    path = f"{B}/wf_all/{safe(repo)}.yml"
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        missing.append(repo)
        continue
    t = open(path, encoding="utf-8", errors="replace").read()

    if NEGATIVE.search(t) and not STRONG_POSITIVE.search(t):
        dropped.append({"repo": repo, "reason": "spectralops-negative-no-positive"})
        continue

    is_positive = STRONG_POSITIVE.search(t) or (WEAK_SPECTRAL.search(t) and API_CONTEXT.search(t))
    if not is_positive:
        dropped.append({"repo": repo, "reason": "no-stoplight-signal"})
        continue
    kept.append(c)

json.dump(kept, open(f"{B}/corpus_final.json", "w"), indent=2)
json.dump(dropped, open(f"{B}/dropped.json", "w"), indent=2)
json.dump(missing, open(f"{B}/missing.json", "w"), indent=2)

print(f"kept: {len(kept)}")
print(f"dropped (false positive): {len(dropped)}")
print(f"missing (fetch failed): {len(missing)}")
print("\nDrop reasons:")
from collections import Counter
print(Counter(d["reason"] for d in dropped))
print("\nSample drops:")
for d in dropped[:15]:
    print(" ", d["repo"], d["reason"])

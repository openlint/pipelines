# OpenLint Pipelines

Linting API artifacts belongs in CI/CD, not just on a laptop. This repository is the OpenLint work stream for **pipelines**: research on how teams run API linting in CI today, guidance on how to do it well, and the integrations that make the good way the easy way.

Status: **starting out.** What's here is the research that started it. Next steps are in [ROADMAP.md](ROADMAP.md). It's open for discussion at the weekly [office hours](https://github.com/openlint/community) and in the OpenLint Slack.

## What's here

| Path | What it is |
|---|---|
| [research/github-actions-census/](research/github-actions-census/) | A census of **1,087 public GitHub repositories** that run Spectral in a GitHub Actions workflow (collected July 2026). Each repository is characterized across 18 dimensions, with the raw workflow files and the scripts that built it. |
| [guidance/](guidance/) | What good looks like, and the existing API Commons blueprints, auditor and CI templates this work builds on. |
| [ROADMAP.md](ROADMAP.md) | The proposed work, for discussion. |

## What the census found

These numbers are from the first 1,005 repositories. The 82 added later haven't been re-analysed yet.

- **63% run only the default rules** (`spectral:oas` or `spectral:asyncapi`) and supply no ruleset of their own. Only 8 pull a shared organization ruleset.
- **A third lint after the merge:** 67% lint on pull requests, so the rest gate nothing.
- **13% are advisory only** (`continue-on-error: true`).
- **Versions float:** of 215 repositories using `spectral-action`, 101 run `@latest` and 14 pin a commit SHA.
- **Security and reporting are rare:** 14% use OWASP rules, and 3.4% upload SARIF to code scanning.
- **No one has assembled the whole picture:** on an 8-point maturity score, the best is 6, reached by 2 repositories. Most score 2 or 3.

Full method, caveats and pattern examples: [research/github-actions-census/METHOD.md](research/github-actions-census/METHOD.md).

## Scope

1. **Guidance:** how to run OpenLint in CI, covering triggers, path filters, pinning, shared rulesets, severity gates, SARIF and PR feedback, and the same for GitLab, Azure, Bitbucket and AWS.
2. **Integrations:** an OpenLint GitHub Action and CI templates that do the above by default.
3. **Pipeline auditing:** score a repository's pipeline and suggest fixes ("lint your linting").
4. **Linting pipelines as a format:** rulesets for GitHub Actions workflow files themselves.

## License

[Apache-2.0](LICENSE), code and data.

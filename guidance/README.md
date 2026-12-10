# Guidance

What a good API-linting pipeline looks like, drawn from the [census](../research/github-actions-census/). Nobody in the census does all of it.

| Practice | Why | Seen in the census |
|---|---|---|
| Lint on `pull_request`, plus `push` for a baseline | A third of pipelines lint only after the merge | 67% lint on pull requests |
| Path-filter to the API descriptions **and the ruleset**, in a workflow of its own | Don't re-lint on unrelated changes; do re-lint when the rules change. A `paths:` filter skips the whole workflow, and a skipped workflow doesn't report at all, so a required status check in it would leave pull requests waiting forever. Put the lint in its own workflow before filtering it, or filter inside the job instead (for example with a changed-files step). | 22% path-filter |
| Own a ruleset, ideally a shared organization one | Defaults alone aren't governance | 63% use defaults only; 8 use a remote shared ruleset (Italy's `api-oas-checker` is the model) |
| Pin the linter and action versions (by SHA for actions) | Governance tooling is supply chain too | 14 of 215 `spectral-action` users pin by SHA |
| Fail on a chosen severity; no `continue-on-error` | Advisory runs don't gate anything | 13% advisory only |
| Separate jobs per concern (style, security) | Security rules are rarely run at all | 14% use OWASP rules |
| Report where people look: SARIF to code scanning, PR comments or the step summary | Results nobody sees don't change anything | 3.4% upload SARIF |
| Lint only changed files on large repositories | Keeps feedback fast | `vtex/openapi-schemas` with `tj-actions/changed-files` |

## Existing work this builds on

These live in [API Commons](https://apicommons.org) today and are the starting point. What moves here, and in what form, is on the [roadmap](../ROADMAP.md).

| Repository | What it is |
|---|---|
| [api-commons/governance-pipeline](https://github.com/api-commons/governance-pipeline) | A reference blueprint: forkable GitHub Actions, a composite action and a starter ruleset, one finding per piece. Written for Spectral. |
| [api-commons/governance-pipeline-auditor](https://github.com/api-commons/governance-pipeline-auditor) | A CLI and GitHub Action that scores a pipeline on the 8-point rubric and returns a punch list ([demo](https://auditor.apicommons.org)). |
| [api-commons/common-openlint-pipeline](https://github.com/api-commons/common-openlint-pipeline) | Thin CI integrations running `npx openlint` the same way on GitHub Actions, GitLab, Azure Pipelines, Bitbucket and AWS CodeBuild. |

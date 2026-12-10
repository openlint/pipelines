# Roadmap (proposed, for discussion)

The order follows the rest of OpenLint: the spec and conformance pipeline come first (openlint/community discussion #53), and this work stream picks up in January 2027 alongside the toolbox roadmap.

## 1. Research, refreshed
- [ ] Re-run the census so all 1,087 repositories are characterized, and add GitLab CI, Azure Pipelines and Bitbucket where code search allows.
- [ ] Count OpenLint and vacuum in workflows, not only Spectral.
- [ ] Publish the dataset with a short write-up on openlint.org.

## 2. Guidance
- [ ] A "running OpenLint in CI" guide on the docs site, built from [guidance/](guidance/).
- [ ] Decide the recommended defaults: triggers, path filters, pinning, fail severity and reporting.

## 3. An OpenLint GitHub Action
- [ ] One official action (`openlint/action`?) with good defaults: pinned versions, severity gate, SARIF upload, step summary, and changed-files mode.
- [ ] CI templates for GitLab, Azure, Bitbucket and AWS, moved over from `api-commons/common-openlint-pipeline`.
- [ ] A migration note for `spectral-action` users.

## 4. Pipeline auditing
- [ ] Bring the 8-point rubric and auditor over from `api-commons/governance-pipeline-auditor`, targeting OpenLint as well as Spectral.

## 5. Linting pipelines as a format
- [ ] A ruleset for GitHub Actions workflow files that checks the practices above in the workflow itself.
- [ ] Decide whether workflow files become a document format in the spec.

## Open questions
- Is this one repository, or a research/guidance repository plus a separate action repository?
- Who leads, and who reviews?
- Should the census data stay here, or go in its own data repository?

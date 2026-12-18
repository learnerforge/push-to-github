# Contributing to URGithub

Thank you for helping improve URGithub. This project handles Git mutations, so correctness and security take priority over convenience or feature count.

## Development environment

- Python 3.11 or newer (CI currently tests 3.11–3.15).
- Git CLI.
- GitHub CLI is only required for GitHub-specific integration paths; most unit/integration tests use local repositories.
- No third-party Python runtime dependency is required.

Clone the repository and create a branch:

```bash
git clone https://github.com/learnerforge/push-to-github.git
cd push-to-github
git switch -c fix/short-description
```

## Run checks

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

Tests must use temporary directories and local bare Git remotes. Never run automated tests against a personal repository or a real GitHub remote.

## Safety requirements

A contribution that changes Git behavior must:

1. Describe the threat/failure mode and the invariant being preserved.
2. Add a regression test that fails before the change.
3. Revalidate repository state immediately before mutation.
4. Push only an exact, validated commit SHA.
5. Fail closed when scan output is incomplete, truncated or ambiguous.
6. Avoid force push, reset, clean, hard checkout, automatic deletion or destructive recovery.
7. Never include credential values in logs, reports, tests or fixtures.
8. Update the engineering contract and implementation status.

Do not remove the guards that disable dirty-worktree auto-commit, push-all-branches or shutdown pushing. Those features require their own staged-index/per-branch/deadline-aware validation designs and tests.

## Pull request checklist

- [ ] Scope and expected behavior are clear.
- [ ] Tests cover success, failure and unsafe/incomplete states.
- [ ] Compile and unittest commands pass locally.
- [ ] No real credentials, tokens or private repository data are included.
- [ ] Documentation and migration notes are updated.
- [ ] Platform limitations and manual verification are stated.
- [ ] No claim of production readiness is made without release-gate evidence.

## Reporting a security issue

Do not open a public issue containing credentials, exploit details or private repository data. Use GitHub's private vulnerability reporting for this repository when available. Include the affected version/commit, impact, reproduction steps using synthetic data, and any mitigations. Do not attach real secrets.

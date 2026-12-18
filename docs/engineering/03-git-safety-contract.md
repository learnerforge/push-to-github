# Git Mutation and Push Safety Contract

## 1. Threat model

URGithub can publish repository content to a remote. Primary hazards:
- secrets or credentials are pushed;
- unreviewed/unintended working-tree changes are committed;
- scan results become stale before push;
- wrong repository, branch, remote or account is targeted;
- concurrent runs mutate the same repository;
- legacy shutdown shortcut (now disabled) would bypass checks;
- partial Git failures are reported as success;
- user changes are overwritten or discarded.

The application must optimize for preventing unsafe pushes, even when that means skipping automation.

## 2. Prohibited operations

The application must never invoke these automatically:
- `git reset` (any mode);
- `git clean`;
- `git push --force` or `--force-with-lease`;
- `git rebase`;
- destructive checkout/restore that discards user changes;
- branch deletion;
- remote deletion or rewriting;
- permanent filesystem deletion of repositories or user files.

A future explicit user-directed feature may be considered separately, but it is outside this automated engine contract.

## 3. Safe push preconditions

A push is allowed only if all conditions hold:

1. Repository identity is verified: canonical Git worktree root matches the registry entry, is contained inside the managed workspace, and is not a symlink path.
2. Remote identity is explicit and matches the intended configured origin. Embedded credentials in remote URLs are rejected/redacted.
3. Branch/ref is explicit; detached HEAD is not pushed automatically. The tracking ref must be exactly `origin/<current-branch>`; tracking another remote or branch is blocked.
4. Current HEAD is a full object ID and equals the HEAD validated by the current operation plan.
5. The scan completed successfully and was not truncated in any security-relevant way.
6. Working tree and index match the validated snapshot, unless a policy-authorized commit was created from the exact scanned state.
7. Secret scan completed under configured byte/file limits; any skipped/truncated candidate that could affect the commit blocks push by default.
8. Oversize policy and repository policy pass.
9. Remote is reachable and authentication is non-interactive.
10. Permission is confirmed where provider API supports it; unknown permission is not proof of authorization. A real Git push may still be the final authorization check, but it must not be attempted if policy requires explicit permission.
11. No concurrent URGithub run owns the repository operation lock.
12. The exact commit/ref to be pushed is known and recorded.

If any condition is unknown, stale or false, fail closed.

## 4. Exact-SHA invariant

A scan validates a specific local state. The push must target the exact commit SHA derived from that validated state.

Recommended sequence:
1. Acquire global and per-repository locks.
2. Record initial full HEAD SHA, branch, remote and worktree/index fingerprint.
3. Scan candidate files and Git state.
4. Validate policy.
5. If auto-commit is enabled, stage only the intended changes after rechecking that the worktree matches the scan snapshot; then create commit.
6. Record the resulting full commit SHA.
7. Revalidate that commit's tree and staged content against secret/size policy.
8. Push an explicit refspec whose source is the approved full SHA and whose destination is the approved branch, not an ambiguous `HEAD`.
9. Verify remote ref now points to the pushed SHA (or a documented fast-forward descendant if concurrency policy permits).
10. Journal exact before/after/pushed SHA and terminal status.

The current implementation binds scan evidence to the canonical worktree path, requires the Git top-level to match that path and the path to remain inside the managed workspace, revalidates HEAD, branch, origin, upstream ref/SHA and clean worktree immediately before push, then pushes an explicit full-SHA refspec and verifies the remote ref. If the push response is ambiguous, it queries the remote before deciding whether the exact SHA landed. Push-all-branches is blocked because each branch requires independent validation. The shutdown path is a safe skip and runs no Git push.

## 5. Pull and merge policy

Current intended pull strategy is fetch followed by fast-forward-only merge. Preserve user work:
- before merge, verify the worktree is clean or use a separately proven safe strategy;
- if the local branch and upstream diverge, block and request user resolution;
- do not auto-rebase or auto-resolve conflicts;
- if fast-forward fails, leave the repository intact and report exact reason;
- after fetch, recompute upstream and ahead/behind from the fetched state.

Do not run a merge against a symbolic upstream that changed after validation without checking it.

## 6. Auto-commit policy

Dirty-worktree auto-commit is currently blocked even if enabled in configuration. The staged index is not yet independently scanned. Future implementation requirements:
- show the user that local changes may be staged and committed;
- do not stage ignored files, secrets, or files excluded by policy;
- do not blindly use `git add -A` until the exact candidate set has been validated;
- check commit identity and hooks behavior;
- if commit fails, preserve index/worktree and report it;
- after commit, scan the commit tree (not just the mutable working tree) before push.

The existing `git add -A` path is a high-risk point and requires tests for ignored files, deleted files, symlinks, nested repos, and concurrent edits.

## 7. Shutdown mode

Shutdown-triggered pushing is currently disabled. The manual shutdown trigger records a safe skip and performs no Git operation. A future implementation may:
- use only a previously persisted validation record if it proves exact SHA, repo identity, policy version, and age within a strict configured TTL; or
- perform a bounded fresh scan and validation before pushing.

Otherwise it must skip. It must never push merely because a registry entry says `active`.

The existing quick-push path is disabled in code; the scheduler installer removes any legacy shutdown task.

## 8. Git command construction

- Use argument arrays and no shell.
- Validate branch/ref names using Git's own `check-ref-format`.
- Use full SHA internally; short SHA only for display.
- Explicitly set remote and refspec.
- Do not pass untrusted repository names as command options; use `--` where Git command supports it.
- Ensure remote URL does not contain credentials or unexpected protocol handlers.
- Enforce per-command timeout and bounded output.
- Do not use global mutable Git config to infer per-repo safety.

## 9. Repository locking

Global lock prevents overlapping app runs. Per-repository lock prevents future parallel workers or other trigger paths from mutating one repository concurrently. Locks must be acquired atomically and released only by their owner. A lock is stale only when its owner is proven dead or an explicit lease protocol safely expires; file age alone is not proof.

## 10. Required safety tests

- Secret introduced after scan but before push => push blocked.
- HEAD changed after scan => plan invalidated.
- Branch or origin changed after scan => plan invalidated.
- Detached HEAD => no automatic push.
- Divergence => no force/rebase; worktree preserved.
- Dirty tree with auto_commit disabled => skipped, no mutation.
- Dirty tree with auto_commit enabled => blocked, no mutation.
- Push-all-branches => blocked.
- Shutdown trigger => skipped, no Git command or push.
- Unknown GitHub push permission => blocked.
- Push failure/timeout => no false success.
- Two simultaneous runs => only one lock owner.
- Worktree and submodule edge cases => no path escape or accidental traversal.

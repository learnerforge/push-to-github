# Historical Specifications — Read Before Using

The files in this directory record earlier URGithub design iterations. They are retained for historical context and migration traceability; **they are not the current implementation contract**. Some sections describe behavior that has since been disabled or hardened. Do not implement directly from an individual historical section without checking the current engineering contracts.

The authoritative current documents are:

1. [Product and Logic Contract](../engineering/00-product-logic-contract.md) — product boundary, invariants, state machines, push authorization, failure/recovery semantics and verification gates.
2. [Engineering Contract](../engineering/README.md) — authority, non-negotiable principles and current implementation facts.
3. [System Architecture](../engineering/01-system-architecture.md)
4. [Runtime Lifecycle](../engineering/02-runtime-lifecycle.md)
5. [Git Mutation and Push Safety](../engineering/03-git-safety-contract.md)
6. [Security Scanning](../engineering/04-security-scanning-contract.md)
7. [State Storage and Recovery](../engineering/05-state-storage-recovery.md)
8. [Concurrency and Performance](../engineering/06-concurrency-performance.md)
9. [Testing and Verification](../engineering/07-testing-verification.md)
10. [Implementation Plan](../engineering/08-implementation-plan.md)
11. [Implementation Status](../engineering/IMPLEMENTATION-STATUS.md)

## Important current overrides

- Shutdown pushing is disabled. The shutdown trigger is a safe skip and does not invoke Git/GitHub CLI operations.
- Dirty-worktree auto-commit and push-all-branches are blocked until their own staged-index/per-branch validation exists.
- GitHub remotes require confirmed push permission; unknown permission fails closed.
- Push authorization is bound to the scanned repository path, branch, full HEAD SHA, origin identity, upstream ref/SHA and clean worktree state.
- Pushes use an explicit full-SHA refspec and verify the remote branch after the attempt.
- Outgoing history is scanned under strict commit/blob/byte/time budgets. Incomplete scans, oversized outgoing blobs, Git LFS pointers and uninspectable objects block push.
- Binary files are not currently content-scanned.
- Config and registry files have explicit size caps and corrupt state is not silently replaced with defaults.
- The global lock is OS-managed; file age is never used to steal a live lock.
- The polling watcher is bounded. Incomplete snapshots suppress automatic triggers.
- The scheduler adapter is Windows-only; core CI tests do not prove a complete GUI or installer on all operating systems.

For current facts and verified commit/check status, always read [Implementation Status](../engineering/IMPLEMENTATION-STATUS.md).

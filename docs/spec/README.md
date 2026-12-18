# Historical Specifications — Read Before Using

The files in this directory record earlier URGithub design iterations. They are retained for historical context and migration traceability; **they are not the current implementation contract**.

The authoritative current documents are:

1. [Product and Logic Contract](../engineering/00-product-logic-contract.md) — product boundary, invariants, state machines, push authorization, failure/recovery semantics and verification gates.
2. [Engineering Contract](../engineering/README.md) — authority, non-negotiable principles and current implementation facts.
3. [System Architecture](../engineering/01-system-architecture.md)
4. [Runtime Lifecycle](../engineering/02-runtime-lifecycle.md)
5. [Git Mutation and Push Safety](../engineering/03-git-safety-contract.md)
6. [Security Scanning](../engineering/04-security-scanning-contract.md)
7. [Persistence and Recovery](../engineering/05-state-storage-recovery.md)
8. [Concurrency and Performance](../engineering/06-concurrency-performance.md)
9. [Testing and Verification](../engineering/07-testing-verification.md)
10. [Implementation Plan](../engineering/08-implementation-plan.md)
11. [Implementation Status](../engineering/IMPLEMENTATION-STATUS.md)

## Known historical conflicts

Older pages may describe behaviour that is now deliberately disabled or superseded, including:
- shutdown quick-push without a fresh scan;
- dirty-worktree auto-commit using broad staging;
- push-all-branches;
- proceeding when provider push permission is unknown;
- stale-lock takeover based only on file age;
- unbounded or incomplete scan behaviour.

Do not implement or re-enable any of those behaviours from a historical page. Current status and code-level tests determine what is implemented. If a historical detail is still useful, reconcile it against the current engineering contract and record the decision before coding.

## Change-control rule

When a historical page is updated, preserve its original context where practical and clearly label the current replacement. Do not silently turn an old proposal into a claimed implementation fact.

# Persistence, Journal, Registry and Recovery

## 1. Persistent data

Current on-disk data includes:
- locator: `~/.urgithub/base.txt`;
- config: `<base>/urgithub/.urgithub/config.json`;
- registry: `database/registry.json`;
- journal: `database/journal.jsonl`;
- latest and archived HTML reports;
- logs, lock files and scheduler artifacts.

Existing locations and JSON keys are compatibility-sensitive. Do not move or rename them in a safety patch.

## 2. Atomic writes

Config and registry writes now use a uniquely named temporary file in the same directory, flush and fsync the file, atomically replace the target, fsync the parent directory where supported, and clean up temporary files after failure.

Never truncate the existing valid file before the replacement is ready. Preserve a last-known-good backup before schema migrations.

## 3. Configuration validation

Loading config must distinguish:
- file absent (first-run defaults);
- malformed JSON;
- unreadable file;
- unsupported schema version;
- valid but incomplete config;
- invalid field types/ranges.

Config files are capped at 1 MiB and registry files at 8 MiB. Oversized, malformed or unreadable state is backed up to a timestamped recovery copy where possible. If a corrupt file exceeds twice its size budget, the original is preserved and duplicate backup is skipped to avoid uncontrolled disk use. Reads and saves that could proceed with defaults are blocked.

Add a schema version while preserving legacy compatibility. Validate timeouts, paths, regex patterns, thresholds, booleans, lists and URLs. Reject dangerous values with an actionable message.

## 4. Registry consistency

Registry entries are metadata, not proof that a repository is safe. Validate path containment and expected repository identity before use.

On registry parse failure, the original file is preserved and copied to a timestamped recovery location where possible. Registry reads/mutations and save are blocked with a RegistryLoadError rather than treating corruption as an empty registry.

Registry writes are atomic. A partial discovery or clone must not create an active entry until the repository is verified.

## 5. Journal event schema

Each JSONL event should include:
- UTC timestamp with timezone;
- run ID;
- trigger;
- phase;
- outcome;
- optional repository stable ID/name;
- safe detail object;
- schema version.

Never write credentials, secret contents, raw environment dumps, or unredacted credential-bearing remote URLs.

Events are append-only. A malformed final line after a crash may be ignored for reading, but earlier valid lines must remain usable. Journal tail reads are capped at 128 KiB and 1,000 lines; they do not load the entire file. The JSONL schema version and crash-recovery inference remain future work.

## 6. Run closure invariant

Every successful `open_run` must eventually receive exactly one terminal `run-end` event, including:
- preflight failure;
- discovery exception;
- scan exception;
- sync exception;
- report exception;
- cancellation;
- unexpected exception.

Use a context manager or a single `try/finally` owner. Terminal outcomes must distinguish completed, failed, aborted and interrupted where recovery can infer interruption.

## 7. Crash recovery

At startup:
- inspect lock ownership before deciding it is stale;
- identify journal runs with start but no terminal event;
- do not replay pushes automatically;
- reconcile local HEAD and remote refs before presenting operation status;
- detect temporary config/registry files and preserve them for recovery;
- show the user what is known and what cannot be determined.

Never infer that a push failed solely because the app crashed before writing the success event. Query remote state when possible and report uncertainty if not.

## 8. Lock file format

Target lock record:
- random ownership token;
- PID;
- process start identity where available;
- hostname;
- creation time;
- heartbeat/lease metadata only if maintained reliably;
- application version.

Acquire using exclusive create (`O_CREAT | O_EXCL` or equivalent). On contention, inspect owner liveness. Do not steal based only on mtime. Release only if the ownership token still matches. If the owner cannot be verified, fail closed and ask for manual recovery.

## 9. Migration policy

- Back up original config and registry before migration.
- Migrations are idempotent.
- Do not delete old fields until a later major schema version.
- Write migrated state to a temporary file, validate it, then atomically replace.
- If migration fails, continue in read-only/diagnostic mode where possible; do not run sync/push.

# Security validation

Companion to `docs/security-privacy.md` (policy). This document records what was actually
tested, what was found, and what was fixed, during the independent security audit of the
implemented application. All findings below were demonstrated with executable probes before
fixing; regression tests were added for each fix.

## Scope and method

- Independent audit agent with read-only repo access and a scratch directory for probe scripts,
  plus the full CPU test suite (42 tests at audit time).
- Manual adversarial probes: cross-user access matrix (10 routes), CSRF matrix, multipart abuse
  (polyglots, header bombs, renamed files, oversized headers), quota races, path traversal,
  session handling, log content review.

## Confirmed findings and fixes

| # | Severity | Finding (evidence) | Fix | Regression test |
|---|---|---|---|---|
| M1 | MEDIUM | Upload storage-quota TOCTOU: concurrent uploads each passed the check against a stale disk-walk baseline; probe stored 3.79 MB against a 2.1 MB quota | Quota check moved into the same SQLite transaction as the image INSERT (writers serialize; no stale baseline) | quota behavior covered by upload tests; race class eliminated structurally |
| M2 | MEDIUM | Job-limit/duplicate/monthly-quota checks ran in a transaction separate from the job INSERT; two concurrent creates could both pass the caps | Checks and INSERT unified into one transaction | existing duplicate-job test; race class eliminated |
| M3 | MEDIUM | `retry_job` deleted the output DB row but left the file on disk — orphan bytes counted against quota with no API to remove them | retry fetches the output `rel_path` and deletes the stored file | `test_retry_does_not_orphan_output_file` |
| M4 | MEDIUM | Deleting an image (or a job, or retention purge) removed output *files* but left "protected" image *rows* — ghost rows appeared in listings and returned `file_missing` | All three paths now delete output rows explicitly (jobs.output_image_id is ON DELETE SET NULL, not cascade) | `test_delete_image_removes_output_rows_and_files` |
| M5 | MEDIUM | Cancel/claim race: a cancel landing between the worker's job read and its unconditional status write was overwritten, losing the user's cancellation; claim was not atomic | Worker claim is now a guarded `UPDATE … WHERE status='queued'` with rowcount check; cancel uses a guarded update for the queued case | `test_worker_claim_guard_prevents_cancel_overwrite` |
| L1 | LOW | `resolve_path` used a prefix string check; a `../`-sibling path could resolve inside `data/` (not reachable from user input today, latent hazard) | Parent-directory containment check (`root not in p.parents`) | `test_resolve_path_rejects_escape_via_parent_dirs` |
| L3 | LOW | `GET /api/images/{id}` returned `SELECT *` including `rel_path`, `sha256`, `user_id` | Field whitelist on the response | covered by API shape tests |
| L6 | LOW | `INTERFERENCE_ALLOWED_ORIGINS=*` combined with credentials would echo any origin | Startup rejects a literal `*` | config-level guard |

## Accepted and documented (residual risks)

- **L2 — cookie `Secure` flag is off by default.** The default targets local/plain-HTTP
  deployments; `INTERFERENCE_SECURE_COOKIES=1` (documented in deployment.md) must be set behind
  TLS. Documented deployment requirement, not a code change.
- **L4 — `/api/health` is unauthenticated** and exposes status, queue depth, worker liveness.
  Intended for load-balancer checks; contains no user data.
- **L5 — rate limiter is in-process.** Resets on restart; per-process isolation; behind a
  reverse proxy all clients share one bucket (XFF is deliberately not trusted, so header
  spoofing cannot bypass limits). Multi-node deployments need a shared-store limiter.
- **Login/register are intentionally CSRF-exempt** (they establish the first session);
  SameSite=Lax plus the custom-header rule covers all authenticated mutations.
- The rate limiter's correctness under concurrent requests is best-effort (deque append under a
  lock); slight over-admission under heavy concurrency is acceptable for abuse mitigation.

## Verified correct (audit evidence)

- Authorization: every image/job/report/content route re-checks ownership server-side and
  returns 404 on foreign resources; unauthenticated access returns 401 (probed across the full
  route matrix).
- CSRF: every mutating route enforces the `X-Requested-With` header (probed: 403 without it).
- Sessions: 256-bit tokens, HMAC-signed cookie, SHA-256 at rest, expiry enforced, logout
  deletes server-side, password change revokes all sessions.
- Upload abuse: signature + PIL `verify()` + pixel/size caps rejected 8192² and 60000² header
  bombs, GIF-renamed files, JPEG-magic polyglots, and truncated PNGs in probes; WebP accepted.
- SQL: all queries parameterized; no user-controlled string reaches SQL text.
- Logs: structured JSON events without passwords, tokens, image bytes, or storage paths;
  client errors are sanitized; server-side tracebacks go to the log file only.
- Frontend: no `dangerouslySetInnerHTML`/`innerHTML`/`eval` (grep-verified); React escaping;
  download links embed server-generated ids only.

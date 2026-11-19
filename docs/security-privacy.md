# Security and privacy

## Upload handling

- Files are validated by **content signature** (JPEG/PNG/WebP magic bytes), never by filename
  or extension; PIL structural verification rejects truncated/corrupt files; EXIF blocks and
  decompression bombs are bounded by configurable pixel limits (default 36 MP) and a 20 MB
  per-file cap; uploads carry no executable context.
- Filenames are reduced to a sanitized display string; storage keys are server-generated
  (`<user_id>/<uuid>` with no extension); path resolution rejects anything escaping the storage
  root. The original file is never modified; protected output is a separate artifact.

## Accounts and sessions

- Passwords: scrypt (n=2^14, r=8, p=1) with per-user salt; constant-time comparison.
- Sessions: 256-bit random tokens; only the SHA-256 hash is stored; the cookie value is
  HMAC-signed (server secret) so tampered tokens never reach a lookup; HttpOnly + SameSite=Lax;
  `Secure` flag when `INTERFERENCE_SECURE_COOKIES=1`. Password change invalidates all sessions.
- CSRF: SameSite=Lax plus a required `X-Requested-With` header on every mutating request
  (SPA-only API; no cross-site form posts).
- Rate limits (sliding window, per account/IP): registration 5/h, login 10/5min, uploads
  24/5min, job creation 24/5min. Server-side quotas: monthly jobs, storage bytes, active jobs.
- Authorization: every image/job/report/content route re-checks ownership server-side and
  returns 404 (not 403) on foreign resources to avoid enumeration.

## Image privacy

- Storage is private by default; images are only reachable through authenticated,
  ownership-checked endpoints. There are no public URLs and no signed-URL leaks to logs.
- Uploaded images are **never** sent to third-party AI services. All model computation (both
  protection and evaluation) uses locally-hosted weights on the deployment's own GPU.
- Uploaded images are **never** used for training. There is no training pipeline.
- Raw image bytes, image content, and image URLs are excluded from logs and error messages by
  construction (structured JSON events carry ids, formats, pixel counts, error codes only).
  Stack traces and storage paths never reach clients (sanitized error mapping).
- Account deletion removes the user row (cascading sessions/images/jobs), all stored files, and
  is confirmed by password. Retention (default 30 days) purges originals, outputs, job records,
  and files automatically; a worker sweep runs hourly.

## Application hardening

- CORS is disabled by default (same-origin SPA); if enabled via env, it is a narrow allow-list.
- No dynamic SQL (all queries parameterized); no user-controlled file paths; no server-side
  request forgery surface (no outbound fetch based on user input); no `eval`/`pickle` of
  untrusted data; cloned research repositories are treated as untrusted data and were only read,
  never executed.
- Errors: structured `{"error": {"code", "message"}}` with stable codes; unexpected exceptions
  are logged with a request id and returned as a generic 500.
- Health endpoint exposes operational status only (database/storage/worker/queue depth).

## Known limitations

- SQLite + local disk storage is single-node; the storage adapter boundary is where an object
  store would plug in for multi-node deployment.
- The rate limiter is in-process (resets on restart); for multi-node, move it to shared storage.
- Session revocation on password change is immediate, but cookie expiry relies on the stored
  session TTL (14 days default).
- Email-based password reset is not implemented (requires mail infrastructure and is out of
  scope for the research preview); password change and account deletion are implemented.

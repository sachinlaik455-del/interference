# Mobile readiness (preparation stage — no mobile app built yet)

Audit of what the existing backend can serve to future Android/iOS clients, the gaps, the
minimal API contract that closes them, and the recommended approach. **Documentation only at
this stage**: nothing here has been implemented and no working functionality was changed.
Companion: `docs/architecture.md`, `docs/benchmark-report.md`.

## 1. Backend audit — endpoint-by-endpoint browser coupling

All 20 endpoints (verified against the routers). "Browser-coupled" = depends on a mechanism
only browsers provide or expect.

| Endpoint | Auth | Browser coupling | Mobile-ready |
|---|---|---|---|
| `GET /api/public-config` | none | none | ✅ as-is |
| `GET /api/health` | none | none | ✅ as-is |
| `POST /api/contact` | none | `X-Requested-With` header required | ✅ with the same header (or exempt under Bearer, §3) |
| `POST /api/auth/guest` | none | none (rate-limited by IP) | ✅ as-is |
| `POST /api/auth/register`, `/login` | none | none | ✅ as-is |
| `POST /api/auth/logout`, `PUT /api/auth/password`, `DELETE /api/auth/account` | session cookie | cookie + CSRF header | ⚠️ via token (§3) |
| `GET /api/auth/me` | session cookie | cookie | ⚠️ via token |
| `POST /api/images` (multipart upload) | session cookie | cookie + CSRF | ⚠️ via token; multipart itself is universal |
| `GET /api/images`, `GET /api/images/{id}` | session cookie | cookie | ⚠️ via token |
| `GET /api/images/{id}/content` (original + protected download) | session cookie | cookie | ⚠️ via token; `Content-Disposition` download is universal |
| `DELETE /api/images/{id}` | session cookie | cookie + CSRF | ⚠️ via token |
| `POST /api/jobs`, `GET /api/jobs`, `GET /api/jobs/{id}`, `cancel`, `retry`, `DELETE /api/jobs/{id}`, `GET /api/jobs/{id}/report` | session cookie | cookie (+ CSRF on mutations) | ⚠️ via token |
| `GET /api/stats`, `GET /api/config` | session cookie | cookie | ⚠️ via token |

**Engine/worker/storage: zero browser coupling** (verified by import graph — no HTTP or DOM
dependencies below `interference/server/`). File processing (validate → optimize → evaluate →
save), cancellation, stale-job recovery, retention, and quotas are entirely client-agnostic.

**The single gap is session transport**: authentication is an HttpOnly cookie plus a CSRF
header — browser idioms. Everything else works for a native client today.

## 2. Minimal API contract for mobile clients (designed, not yet implemented)

Additive only; the web's cookie flow keeps working untouched. Two additions to
`interference/server/auth.py` plus four documented headers/behaviors:

### 2.1 Token endpoints (new)

```
POST /api/auth/token
  body: {"email": "...", "password": "..."}
  200 -> {"access_token": "<urlsafe-256>", "token_type": "bearer",
          "expires_at": "<iso-utc>", "is_guest": false}
  401 {"error": {"code": "invalid_credentials", ...}}

POST /api/auth/guest-token
  none  -> 201 {"access_token": ..., "token_type": "bearer",
                "expires_at": "<iso-utc>", "is_guest": true}
```

Tokens are the existing 256-bit session records (`sessions` table, server-side revocation on
password change and account deletion) issued in the body instead of a cookie. Rate limits
apply identically (`register`/`login`/`guest_create` buckets).

### 2.2 Authenticated requests (both modes, forever)

```
Authorization: Bearer <access_token>
```

Accepted on every `/api` route in addition to the session cookie. Under Bearer auth the CSRF
header requirement is dropped (Bearer tokens are not auto-attached by browsers, so CSRF does
not apply); cookie-auth mutations keep requiring `X-Requested-With`. Implementation is a
fallback inside `get_current_user` — one function, no route changes.

### 2.3 Client journey (identical to the web flow)

```
1. POST /api/auth/guest-token            -> token            (or /api/auth/token for accounts)
2. POST /api/images                      multipart "files"   (≤ batch cap from /api/public-config)
3. POST /api/jobs  {"image_id", "profile"}                   (duplicate -> 409; caps -> 429)
4. GET  /api/jobs/{id} every 2–3 s                           (status, stage, progress 0..1,
                                                              queue_position; terminal states
                                                              completed | failed | cancelled)
5. GET  /api/images/{output_id}/content                       (protected PNG; verify hash vs
                                                              report quality_metrics.output_sha256)
6. GET  /api/jobs/{id}/report                                (JSON report)
7. DELETE /api/images/{id}                                   (cascades outputs + jobs)
```

Error shape everywhere: `{"error": {"code": "...", "message": "..."}}` with stable codes
(`file_too_large`, `unsupported_format`, `guest_daily_limit`, `active_job_limit`,
`monthly_quota`, `duplicate_job`, `timeout`, `rate_limited`, ...). Limits and formats come
from `GET /api/public-config` — clients must not hardcode them.

### 2.4 Explicit non-goals for v1

Push notifications (needs a new backend component), refresh tokens (14-day session TTL
already matches the web), separate mobile API versioning (the contract is additive; version
only if a breaking change ever becomes necessary).

## 3. Server-side vs on-device processing

Server-side stays. The encoder attack needs the SD-1.5 VAE (~335 MB fp16) plus 250–2000
checkpointed backward passes at 512² — measured at ~0.8 s/iteration on a desktop RTX 3050;
phone SoCs are one to two orders of magnitude slower with severe thermal and battery costs,
and a quantized on-device surrogate would be a different, weaker, unvalidated algorithm.
Recommendation: all protection stays server-side; the mobile app is a pure API client.
Revisit only if a future model becomes small enough to quantize below ~50 MB with preserved
transfer behavior — which the current evidence does not support.

## 4. Tradeoffs for the mobile design

| Concern | Decision for mobile v1 |
|---|---|
| Privacy | Identical to web: private per-user storage, ownership-checked endpoints, 24 h guest / 30-day account retention, no third-party transfer, no training use. Tokens are revoked on password change/account deletion. |
| Performance | Wi-Fi recommended for >5 MB uploads; poll `GET /api/jobs/{id}` every 2–3 s (server cost ≈ one indexed read); progress is real optimizer fraction |
| Storage | Server-side only; client may cache downloads locally (v2). Server retention identical to web |
| Offline | Upload/protect/status require connectivity; completed results can be viewed offline from the local cache (v2) |
| Battery | No on-device compute; polling is negligible; no wake-locks needed |
| Compatibility | iOS 15+ / Android 8+ (any modern HTTP stack); no native modules required for v1 |

## 5. Cross-platform recommendation

**React Native (Expo)** — one TypeScript codebase for Android and iOS. Justification: the
team already ships React + TypeScript for the web; the API is plain JSON + multipart, so v1
needs zero native modules; Expo gives camera-roll upload, secure token storage
(Expo SecureStore), and OTA updates without leaving the JS ecosystem. Flutter is the
acceptable alternative; two native codebases are not justified for an API-only client.

## 6. Shared-code strategy

- **The API contract is the shared surface** — no UI code is shared between web and mobile.
- Limits/formats/profiles are **fetched** from `/api/public-config` and `/api/config` rather
  than duplicated, so server changes propagate without client releases.
- Small duplicated client logic is accepted: multipart upload + polling loop + token storage
  are ~200 lines per client and simpler to keep separate than to abstract into a package.
- The backend gains no mobile dependencies; `auth.py` gains a Bearer fallback (~40 lines) and
  two token endpoints when the mobile milestone starts — web behavior is regression-covered by
  the existing suite.

## 7. Roadmap

| Stage | Scope | Effort |
|---|---|---|
| M1 | Backend: Bearer fallback in `get_current_user`, `/api/auth/token`, `/api/auth/guest-token`, CSRF exemption for Bearer, pytest coverage (token flow end-to-end + cookie regression) | ~1 day |
| M2 | Mobile client v1: guest/account auth, camera-roll upload, profile select, job progress, comparison view, download/share, delete | 2–4 weeks |
| M3 | Local result cache; batch upload aligned with the future paid tier; push notifications (new backend component — deferred) | later |

## 8. Acceptance criteria for the mobile milestone

1. Web suite passes unchanged; cookie flow byte-for-byte identical (no regression).
2. A scripted token-only flow proves guest → upload → job → completed → download with no
   cookie ever sent; downloaded bytes match the report hash.
3. Guest quotas, retention (24 h purge), and rate limits apply identically to token sessions
   (tested).
4. Revocation: password change and account deletion invalidate issued tokens (tested).
5. No image bytes or tokens in logs (grep-verified).

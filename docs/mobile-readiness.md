# Mobile readiness (preparation stage — no mobile app built yet)

What the existing backend can serve to future Android/iOS clients, what must change, and the
recommended approach. The web application is untouched by this document.

## 1. What is already reusable

- **The whole processing path.** Upload → job queue → GPU worker → metrics → report is
  client-agnostic HTTP: multipart upload (`POST /api/images`), job lifecycle
  (`POST /api/jobs`, `GET /api/jobs/{id}`, cancel/retry), binary content endpoints with
  ownership checks (`GET /api/images/{id}/content`), JSON report (`GET /api/jobs/{id}/report`).
  Mobile clients would call exactly these.
- **The engine, worker, storage, quotas, retention.** No web-specific logic anywhere in
  `interference/engine/` or `interference/worker/`.
- **Validation and limits** (signature checks, pixel caps, quotas, rate limits) apply to any
  client automatically.

## 2. The one real gap: session auth is cookie-based

`auth.py` issues an HttpOnly cookie and requires the `X-Requested-With` header on mutations —
both browser idioms. Native apps do not (and should not) manage cookies.

Minimal contract addition (backend-only, additive, no breaking change):

```
POST /api/auth/token            {email, password} -> {access_token, expires_at, is_guest}
POST /api/auth/guest-token      -> {access_token, expires_at}        # anonymous use, same quotas
Authorization: Bearer <access_token>   accepted on every /api route in addition to cookies
```

Implementation sketch: issue the same session token in the JSON body (cookie stays for the
web); accept `Authorization: Bearer` in `get_current_user` as an alternative to the cookie;
drop the CSRF header requirement for Bearer-authenticated requests (Bearer tokens are not
auto-sent by browsers, so CSRF does not apply). Effort: small, isolated in `auth.py`.

Everything else needs **no changes**: jobs/uploads are already identified by server-side
ownership, not by client type.

## 3. Server-side vs on-device processing

Server-side stays. The encoder attack requires the SD 1.5 VAE (~335 MB fp16) plus 250–2000
backward passes at 512²; on phone SoCs that is minutes-to-tens-of-minutes per image with
severe thermal and battery cost, and the adversarial transfer would still be model-dependent.
A quantized on-device surrogate would be a different, weaker algorithm — speculative and not
approved. Recommendation: all protection stays server-side; the mobile app is a client.

## 4. Tradeoffs to carry into the mobile design

| Concern | Decision for mobile v1 |
|---|---|
| Privacy | Identical to web: private storage, per-user isolation, 24 h guest / 30-day account retention, no third-party transfer |
| Performance | Upload on Wi-Fi recommended for >5 MB files; progress polling every 2 s, push notifications deferred |
| Offline | Upload requires connectivity; viewing a completed result could cache locally (v2) |
| Battery | No on-device compute; polling is negligible |
| Compatibility | Any device with a modern HTTP stack; minimum targets iOS 15 / Android 8 |

## 5. Recommended approach

One cross-platform client: **React Native (Expo)**. The team already ships React + TypeScript;
the API is plain JSON + multipart, so no native modules are needed for v1. Flutter is an
acceptable alternative; a native pair is not justified for an API-only client.

## 6. Roadmap

1. **Auth tokens** (backend, ~1 day + tests): Bearer support, `/api/auth/token`,
   `/api/auth/guest-token`; keep cookies working for the web.
2. **Client v1**: login/guest, upload (camera roll), profile select, job progress, comparison
   view (original/protected toggle + slider), download/share, delete.
3. **Client v2**: local result cache, push on completion (needs a notification service —
   new backend component, defer), batch upload for future paid tier.

## 7. Acceptance criteria for the future mobile milestone

- All web tests still pass; no web behavior change (cookie flow intact).
- A scripted token-flow test proves upload → job → completed → download with Bearer auth only.
- Guest quotas and retention apply identically to mobile sessions (tested).
- No image bytes in logs; downloads verified byte-identical to stored outputs (same checks as
  the web E2E).

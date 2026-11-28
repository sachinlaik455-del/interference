# Commercial and IP review

Position: **proprietary commercial SaaS**. The repository is private; the LICENSE is
all-rights-reserved; there is no open-source license and none may be added. This document
records the licensing review, the intellectual-property risks, the billing-ready
architecture, and the disclosure audit. Review companion: `docs/algorithm-parity-report.md`
(§5–7), `THIRD-PARTY-NOTICES.md`.

## 1. Repository and IP posture

- GitHub `sachinlaik455-del/interference` — **private** (verified; see incident below).
- `LICENSE` — all rights reserved, no usage grant; proprietary notice.
- `THIRD-PARTY-NOTICES.md` — required attributions and third-party license facts.
- Research repositories are attached as **git submodules** (pointers, no code redistribution):
  PhotoGuard (MIT), robust-style-mimicry (MIT) are permissive; Mist (GPL-3.0) and Mist-v2
  (Apache-2.0 + non-commercial README restriction) are **reference-only and must never be
  incorporated into the product**.

## 2. Incident record: public exposure window

The repository was created **public** with an MIT license by a parallel session and was
publicly reachable from **2026-11-22 until 2026-11-28**, when it was flipped to private and
the license replaced (commits `c93f191`, `0e915c3`).

Residual risk, stated plainly: anyone who cloned or forked during that window holds an
MIT-licensed snapshot and could lawfully use that snapshot under MIT. Mitigations completed:
visibility flipped, license replaced on the canonical repo. Recommended follow-ups: review
GitHub Insights → Traffic/forks for clone volume; treat unique differentiators (the
benchmark data, deployment configs) as rotated where practical; seek legal advice on the
snapshot if the concern is material.

## 3. Licensing review summary (full matrix: algorithm-parity-report §6)

| Component | License | Commercial use | Notes |
|---|---|---|---|
| Image Card source | proprietary (all rights reserved) | internal only | no open-source license permitted |
| PhotoGuard **method** (reimplemented) | research, arXiv:2302.06588 | ✅ | independent reimplementation; no reference code in the product; MIT reference used only in the attributed parity harness |
| PhotoGuard **reference repo** | MIT | ✅ (submodule pointer only) | must keep attribution |
| SD 1.5 weights (community re-host) | CreativeML Open RAIL-M | ✅ with use restrictions | honest-disclosure obligations met by our claims pages |
| CLIP ViT-B/32 (evaluation only) | MIT (code) / OpenAI model terms | ✅ eval-only | not part of the customer path |
| LPIPS VGG (evaluation only) | BSD-3 (weights) | ✅ eval-only | |
| FastAPI/Starlette/uvicorn/pydantic, torch, diffusers/transformers/accelerate, torchmetrics, lpips, numpy, Pillow, react/react-router | MIT / BSD / Apache-2.0 | ✅ | pip-audit clean; npm audit 0 (react-router upgraded) |
| Mist v1 | GPL-3.0 | ⛔ not used | copyleft would force source disclosure |
| Mist v2 | Apache-2.0 **+ non-commercial README restriction** | ⛔ not used | restriction conflicts with SaaS use; written authorization required before any use |
| Anti-DreamBooth | AGPL-3.0 | ⛔ not used | network copyleft |
| Glaze / Nightshade | closed-source | ⛔ not used | no reusable license |

## 4. Open items requiring legal review (flagged, not resolved)

1. **Patent review has not been performed.** The encoder-attack method is published
   academic research; no patent search was conducted. Recommend a professional search before
   charging customers.
2. **Trademark: "Image Card" has not been verified** for availability/conflicts in target
   markets. A name check is cheap before public launch.
3. **Exposure-window snapshots** (§2) — legal assessment of the MIT-licensed clones.
4. **Mist-v2 authorization** — only relevant if its techniques are ever wanted; currently not
   used and not planned.
5. **Privacy counsel** for a public launch handling user photos (GDPR-style obligations if
   serving the EU; the retention/deletion/no-training posture is implemented but a privacy
   policy review by counsel is prudent).

## 5. Billing-ready architecture (no payment processing implemented)

- `interference/server/plans.py` — the single entitlement lookup: `limits_for(user)` returns
  batch caps, storage, active-job caps, and the daily/monthly quota plus retention windows
  for each plan. Guest, free, and a placeholder `pro` plan are declared; `pro` limits are
  placeholders and must be reviewed before enabling.
- All quota checks (upload batch/storage/daily, job creation caps, monthly quota) read
  exclusively through `limits_for`; **a future billing integration only flips
  `users.plan`** (payment-provider webhook → one SQL update). No other code changes.
- Usage metering already exists implicitly (`jobs` table counts by month/status; `GET
  /api/stats` exposes usage), which is what a billing provider needs for seat/usage checks.
- Explicitly NOT implemented: payment gateways, checkout, subscription webhooks, tax/invoicing.

## 6. Disclosure audit (website, docs, metadata, deployment, GitHub)

- GitHub: repo **private**; no public forks observed; collaborators should be added with
  least privilege (write for the co-founder, no admin transfer without agreement).
- Tracked files (110): no secrets (`gho_*`/`glpat-`/private keys absent), no `data/`, no
  `.venv`, no logs, no databases. Test files contain fixture passwords (`longpassword1`)
  used only against throwaway local databases — standard practice, gates nothing.
- `.env` is git-ignored; `.env.example` contains placeholders only. `deploy/` configs contain
  `YOUR_DOMAIN` placeholders, no credentials.
- Website/docs claims are honesty-audited: no "AI-proof"/"100% protected" language anywhere;
  limitations from `docs/benchmark-report.md` are reflected on the landing page and FAQ.
- No analytics/trackers are included (privacy-first; add only with a consent notice).

## 7. Commercial-use permissions of datasets

- Evaluation/test images are **generated locally by the product's own SD model**
  (`scripts/make_audit_images.py`, `scripts/make_test_images.py`) — no scraped or copyrighted
  material, no licensing exposure. No customer images are committed anywhere.

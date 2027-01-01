# AI review of onboarding requests (ai-service)

On a request's page, e.g. `/us/en/approvals/admin/qknco0qwmawa3nywef78x0wp`,
the reviewer clicks **AI review**. Claude (on Amazon Bedrock) strictly
verifies the request's address, documents and details for the applicant's
country, and writes a full review: score, recommendation, overall summary,
per-address and per-document results, concerns, strengths and questions to
ask the applicant.

- **One review per request.** The button disables as soon as it's pressed.
  ai-service enforces it too (unique key), so a second start gets
  `AI_REVIEW_EXISTS`. Only a review that **failed** can be started again.
- **Runs in the background, over Kafka.** Start it, go to any other page,
  come back: the button says **AI review completed** and the **AI review**
  tab shows the result. If you stay on the page (any tab), it refreshes by
  itself and shows a toast when the review is done.
- **The AI checks everything; there are no country rules in our code.** The
  code only decides how much each check weighs and how strict the
  recommendation is.
- **The reviewer decides.** Nothing here approves or rejects a request.

## Flow

```mermaid
sequenceDiagram
    autonumber
    actor R as Reviewer
    participant P as Admin app
    participant AG as aggregate-service
    participant API as ai-service API
    participant K as Kafka
    participant W as ai-service worker
    participant M as media-service
    participant BR as Bedrock (Claude)

    R->>P: click "AI review" (disables)
    P->>AG: POST /aggregate/approvals/:type/:id/ai-review?country&lang
    AG->>AG: load the request as its page does (same access checks)<br/>its reviewer? open? → snapshot
    AG->>API: POST /internal/v1/reviews { input, language, requestedByUserId }
    API->>API: insert ai_review QUEUED (unique per request)
    API->>K: ai.review.requested { reviewId }
    API-->>P: 202 → page opens ?tab=ai
    Note over R,P: free to leave the page
    K->>W: ai.review.requested
    W->>M: signed URLs for the documents
    W->>BR: application + documents → strict findings (JSON schema)
    W->>W: strict score + recommendation, save COMPLETED, commit offset
    R->>P: comes back / page auto-refreshes
    P->>AG: GET /aggregate/approvals/:type/:id
    AG->>API: GET /internal/v1/reviews/:type/:id
    AG-->>P: aiReview COMPLETED → "AI review completed"
```

The worker commits the Kafka offset only after the review is saved, so if it
crashes mid-review, Kafka delivers the message again and the review is redone.

## What is checked (strict)

Address and document checks are **fixed fields of the output schema**:
Claude must answer each one, every time. `PASS` only for what it positively
confirmed; anything uncertain is `WARN` with the reason.

| Address (for a new organization its proposed address, otherwise the applicant's profile address) | Weight |
| --- | --- |
| Postal code exists in that country, in its format | MAJOR |
| Postal code belongs to that city / district | MAJOR |
| Postal code belongs to that state / region | MAJOR |
| City, state and country are consistent | MAJOR |
| Street address is complete (number and street, not a placeholder) | MINOR |
| Matches the address on the address proof | MAJOR |

| Every document | Weight |
| --- | --- |
| It is the kind of document its slot asks for (and what it actually is) | BLOCKER |
| Legible | MAJOR |
| Not expired; an address proof dated within 3 months (warning up to 6) | BLOCKER |
| No signs of tampering (fonts, pasted or blurred areas, screen photos) | BLOCKER |
| Names, numbers, dates and addresses on it match the application | MAJOR |
| Extracted fields, each marked matches / doesn't match / not in the form | shown |

**Other checks**, with the severity Claude assigns: identity (name, date of
birth, ID number format), business (tax and registration number format and
check digit, incorporation date), employment (employer and employee on the
ID card or offer letter), contact (company email domain), consistency
(specific, coherent answers; any text aimed at the reviewer or AI is a
failure), permissions (proportionate to the job title).

### Score and recommendation (`app/review.py`)

```
weight: BLOCKER 10, MAJOR 5, MINOR 2      points: PASS 1, WARN 0.5, FAIL 0
score = round(100 × Σ weight × points / Σ weight)      (not-applicable left out)
```

| Rule, first match | Recommendation |
| --- | --- |
| Any BLOCKER failed (score capped at 39) | REJECT |
| Score < 60 | REJECT |
| Score ≥ 90, **nothing failed**, **no doubt on any address or document check** | APPROVE |
| Otherwise | MANUAL_REVIEW |

Two more strict rules in code: a core address check the AI marked "not
applicable" counts as a warning, and an uploaded document missing from the
AI's answer counts as a failure.

## Code

| Piece | File |
| --- | --- |
| Prompt and output schema | [services/ai-service/app/prompt.py](../../services/ai-service/app/prompt.py) |
| Documents → Claude → score → save | [services/ai-service/app/review.py](../../services/ai-service/app/review.py) |
| API: start (one-shot) and read | [services/ai-service/app/main.py](../../services/ai-service/app/main.py) |
| Kafka worker | [services/ai-service/app/worker.py](../../services/ai-service/app/worker.py) |
| `ai_review` table | [services/ai-service/app/db.py](../../services/ai-service/app/db.py) |
| Scoring tests | [services/ai-service/tests/test_score.py](../../services/ai-service/tests/test_score.py) |
| Topic `ai.review.requested` | [packages/kafka/src/topics.ts](../../packages/kafka/src/topics.ts) |
| Response types | [packages/shared/src/types/ai-review.ts](../../packages/shared/src/types/ai-review.ts) |
| Start (access checks, snapshot) | [services/aggregate-service/src/modules/approvals/ai-review-service.ts](../../services/aggregate-service/src/modules/approvals/ai-review-service.ts) |
| Review on the detail response | [services/aggregate-service/src/modules/approvals/approval-detail-service.ts](../../services/aggregate-service/src/modules/approvals/approval-detail-service.ts) |
| Button | [apps/admin/features/approvals/detail/ai-review-button.tsx](../../apps/admin/features/approvals/detail/ai-review-button.tsx) |
| Background refresh + toast | [apps/admin/features/approvals/detail/ai-review-watcher.tsx](../../apps/admin/features/approvals/detail/ai-review-watcher.tsx) |
| AI review tab | [apps/admin/features/approvals/detail/ai-review-panel.tsx](../../apps/admin/features/approvals/detail/ai-review-panel.tsx) |

Error codes (translated in all 16 `codes.json`): `AI_REVIEW.QUEUED`,
`AI_REVIEW_EXISTS`, `AI_REVIEW_FORBIDDEN`, `AI_REVIEW_UNAVAILABLE` (Kafka
or ai-service down: the button can be pressed again).

## Running it

```bash
brew install uv                       # manages Python 3.12 + dependencies
createdb nexora_ai                    # already created on this machine
cp services/ai-service/.env.example services/ai-service/.env   # already done; fill in if new
pnpm dev                              # turbo starts the API (:4007) and the worker
pnpm --filter @nexora/ai-service test # scoring tests
```

Without `uv`, `pnpm dev` prints a hint and skips ai-service; the rest of the
app works and the button shows `SERVICE_UNAVAILABLE`.

`services/ai-service/.env`: `INTERNAL_SERVICE_SECRET`, `AI_DATABASE_URL`,
`MEDIA_SERVICE_URL`, `KAFKA_BROKERS`, `AWS_PROFILE`, `BEDROCK_REGION`,
`BEDROCK_MODEL_ID` (default `anthropic.claude-opus-5-5`), `AI_EFFORT`
(default `high`). aggregate-service reads `AI_SERVICE_URL` (default
`http://localhost:4007`).

## AWS (required before the first real review)

1. **Permission.** The `nexora-dev` profile is the IAM user
   `nexora-media-service`, which may not call Bedrock (`403: not authorized to
   perform bedrock-mantle:CreateInference`). Better: create a separate IAM
   user or role for ai-service with only `bedrock-mantle:CreateInference` in
   your Bedrock region, and set its profile as `AWS_PROFILE` in
   `services/ai-service/.env`. Exact actions and resources:
   <https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock>.
   It needs no S3 access; files come through media-service.
2. **Model access** in the Bedrock console for Claude Opus 5.5 in
   `BEDROCK_REGION` (default `us-east-1`; media uses `ap-southeast-2`). Check
   the region against your data rules: identity documents are sent to it.
3. **Cost.** One call per request, about 10–30 K input tokens (a PDF page or
   photo is ~1.5–3 K) plus 4–10 K output with `AI_EFFORT=high`. That's
   roughly $0.10–0.40 per review at Anthropic's list prices for Opus 5.5;
   Bedrock's own prices apply: <https://aws.amazon.com/bedrock/pricing/>.
   `BEDROCK_MODEL_ID=anthropic.claude-haiku-5-5` is far cheaper but less
   thorough. On the AWS Free plan, confirm Anthropic models are allowed and
   set a budget alert.

## Limits

- The AI verifies postal codes, ID and tax number formats and documents from
  its own knowledge and what it sees. It can't query official registries, so
  a well-formed but unregistered tax ID can pass, and unusual postal codes
  come back as `WARN`.
- Word files can't be shown to the model; they're reviewed as unreadable,
  which keeps such requests out of `APPROVE`.
- Files are read into memory only. Identity and tax numbers are shown with
  only their last 4 characters.

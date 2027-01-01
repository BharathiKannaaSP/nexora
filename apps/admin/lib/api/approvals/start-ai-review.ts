"use server"

import type {
  AiReviewQuery,
  ApprovalRequestParams,
} from "@nexora/schemas/onboarding/approvals"
import type { AiReviewResponseData } from "@nexora/shared/types/ai-review"

import { apiResult, type ApiResult } from "../result"

/**
 * The AI review button: starts the request's one AI review, which then runs
 * in the background. Only its reviewer, while it's open (AI_REVIEW_FORBIDDEN
 * otherwise); a second start gets AI_REVIEW_EXISTS.
 */
export async function startAiReview(
  { type, id }: ApprovalRequestParams,
  query: AiReviewQuery
): Promise<ApiResult<AiReviewResponseData>> {
  return apiResult.post<AiReviewResponseData>(
    `/aggregate/approvals/${type}/${encodeURIComponent(id)}/ai-review`,
    {},
    { query }
  )
}

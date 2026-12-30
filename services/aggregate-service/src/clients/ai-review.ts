import type { ApprovalRequestParams } from "@nexora/schemas/onboarding/approvals"
import { AppError } from "@nexora/shared/express/app-error"
import type {
  AiReview,
  AiReviewResponseData,
} from "@nexora/shared/types/ai-review"

import { fetchFromService } from "./service-client"

/**
 * A request's AI review, for its page. null when none was started yet, or
 * when ai-service is down: the page still loads without it.
 */
export const fetchAiReview = (
  callerId: string,
  { type, id }: ApprovalRequestParams
): Promise<AiReview | null> =>
  fetchFromService<AiReviewResponseData>(
    "ai",
    `/internal/v1/reviews/${type}/${encodeURIComponent(id)}`,
    callerId
  )
    .then(({ review }) => review)
    .catch((error: unknown) => {
      if (!(error instanceof AppError && error.statusCode === 404)) {
        console.error("Aggregate service: AI review lookup failed", error)
      }
      return null
    })

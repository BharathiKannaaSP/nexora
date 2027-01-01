import type {
  AiReviewQuery,
  ApprovalRequestParams,
} from "@nexora/schemas/onboarding/approvals"
import { AppError } from "@nexora/shared/express/app-error"
import type { AiReviewResponseData } from "@nexora/shared/types/ai-review"

import { fetchFromService } from "../../clients/service-client"
import { getApprovalDetail } from "./approval-detail-service"
import { lookupUsers } from "./approval-enrichment"

/**
 * The AI review button. Loads the request exactly as its page does, so the
 * page's checks apply (the caller's request, else 404; under this country,
 * else 403), then requires that the caller may start it, and hands
 * ai-service everything the page shows. ai-service queues it on Kafka and
 * answers at once: the review runs in the background. A second start gets
 * AI_REVIEW_EXISTS from ai-service.
 */
export const startAiReview = async (
  userId: string,
  params: ApprovalRequestParams,
  { lang, ...query }: AiReviewQuery
): Promise<AiReviewResponseData> => {
  const { approval } = await getApprovalDetail(userId, params, query)

  if (!approval.canStartAiReview) {
    throw new AppError(
      "Only the request's reviewer can start an AI review, while it's open",
      403,
      "AI_REVIEW_FORBIDDEN"
    )
  }

  const { request } = approval
  const record =
    request.type === "ADMIN_ACCESS"
      ? request.adminAccessRequest
      : request.organizationRequest
  // First and last name separately, and the account email.
  const users = await lookupUsers(userId, [approval.submittedBy.userId])

  return fetchFromService<AiReviewResponseData>(
    "ai",
    "/internal/v1/reviews",
    userId,
    {
      method: "POST",
      body: {
        requestedByUserId: userId,
        language: lang,
        input: {
          requestType: approval.type,
          requestId: approval.id,
          userId: approval.submittedBy.userId,
          // The request's countries: CREATE the new organization's, JOIN
          // the organization's, ADMIN_ACCESS the ones asked for.
          countryCodes: approval.countryCodes,
          request: record,
          applicant: users.get(approval.submittedBy.userId) ?? null,
          profile: approval.applicant,
          organization: approval.organization,
        },
      },
    }
  )
}

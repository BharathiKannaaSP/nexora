import type { Request, RequestHandler, Response } from "express"

import {
  aiReviewQuerySchema,
  approvalDetailQuerySchema,
  approvalRequestParamsSchema,
  approvalSummaryQuerySchema,
  listApprovalsQuerySchema,
} from "@nexora/schemas/onboarding/approvals"
import { sendSuccess } from "@nexora/shared/express/api-response"
import { asyncHandler } from "@nexora/shared/express/async-handler"
import {
  ACCESS_TOKEN_REQUIRED,
  requireUserId,
} from "@nexora/shared/express/require-user-id"

import { startAiReview } from "./ai-review-service"
import { getApprovalDetail } from "./approval-detail-service"
import { getApprovalSummary, listApprovals } from "./approvals-service"

export const getApprovals: RequestHandler = asyncHandler(
  async (req: Request, res: Response) => {
    const userId = requireUserId(req, ACCESS_TOKEN_REQUIRED)

    const query = listApprovalsQuerySchema.parse(req.query)
    const data = await listApprovals(userId, query)

    return sendSuccess(
      res,
      200,
      "Approvals fetched",
      "AGGREGATE.APPROVALS.SUCCESS",
      data
    )
  }
)

export const getApprovalsSummary: RequestHandler = asyncHandler(
  async (req: Request, res: Response) => {
    const userId = requireUserId(req, ACCESS_TOKEN_REQUIRED)

    const query = approvalSummaryQuerySchema.parse(req.query)
    const data = await getApprovalSummary(userId, query)

    return sendSuccess(
      res,
      200,
      "Approvals summary fetched",
      "AGGREGATE.APPROVALS_SUMMARY.SUCCESS",
      data
    )
  }
)

export const getApproval: RequestHandler = asyncHandler(
  async (req: Request, res: Response) => {
    const userId = requireUserId(req, ACCESS_TOKEN_REQUIRED)

    const params = approvalRequestParamsSchema.parse(req.params)
    const query = approvalDetailQuerySchema.parse(req.query)
    const data = await getApprovalDetail(userId, params, query)

    return sendSuccess(
      res,
      200,
      "Approval fetched",
      "AGGREGATE.APPROVAL.SUCCESS",
      data
    )
  }
)

/** The AI review button: queues the review; it runs in the background. */
export const postAiReview: RequestHandler = asyncHandler(
  async (req: Request, res: Response) => {
    const userId = requireUserId(req, ACCESS_TOKEN_REQUIRED)

    const params = approvalRequestParamsSchema.parse(req.params)
    const query = aiReviewQuerySchema.parse(req.query)
    const data = await startAiReview(userId, params, query)

    return sendSuccess(res, 202, "AI review started", "AI_REVIEW.QUEUED", data)
  }
)

/** QUEUED and RUNNING happen in the background (ai-service worker). */
export type AiReviewStatus = "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED"
export type AiRecommendation = "APPROVE" | "MANUAL_REVIEW" | "REJECT"
export type AiVerdictStatus = "PASS" | "WARN" | "FAIL" | "NOT_APPLICABLE"

/** One verified point. Text is written by the AI in the reviewer's language. */
export interface AiVerdict {
  status: AiVerdictStatus
  detail: string
}

export const AI_ADDRESS_CHECKS = [
  "postalCodeExists",
  "postalCodeMatchesCity",
  "postalCodeMatchesState",
  "cityStateCountryConsistent",
  "streetAddressComplete",
  "matchesAddressProof",
] as const
export type AiAddressCheck = (typeof AI_ADDRESS_CHECKS)[number]

export type AiAddressReview = Record<AiAddressCheck, AiVerdict> & {
  /** The address that was checked, on one line; null if none was given. */
  addressChecked: string | null
  summary: string
}

export const AI_DOCUMENT_CHECKS = [
  "rightDocumentType",
  "legible",
  "notExpired",
  "noSignsOfTampering",
  "detailsMatchApplication",
] as const
export type AiDocumentCheck = (typeof AI_DOCUMENT_CHECKS)[number]

export type AiDocumentReview = Record<AiDocumentCheck, AiVerdict> & {
  fileName: string
  /** The slot's OrganizationDocumentType. */
  uploadedAs: string
  /** What the document actually is. */
  detectedType: string
  extractedFields: {
    label: string
    /** As printed; identity and tax numbers show only their last 4. */
    value: string
    matchesApplication: "YES" | "NO" | "NOT_IN_FORM"
  }[]
  summary: string
}

export interface AiOtherCheck {
  category:
    | "IDENTITY"
    | "BUSINESS"
    | "EMPLOYMENT"
    | "CONTACT"
    | "CONSISTENCY"
    | "PERMISSIONS"
  title: string
  status: "PASS" | "WARN" | "FAIL"
  severity: "MINOR" | "MAJOR" | "BLOCKER"
  detail: string
}

export interface AiReview {
  status: AiReviewStatus
  /** 0–100; null until COMPLETED. */
  score: number | null
  recommendation: AiRecommendation | null
  /** Checks that passed, need a look, failed. */
  counts: { pass: number; warn: number; fail: number }
  overallSummary: string | null
  strengths: string[]
  concerns: string[]
  questionsForApplicant: string[]
  address: AiAddressReview | null
  documents: AiDocumentReview[]
  otherChecks: AiOtherCheck[]
  requestedByUserId: string
  modelId: string | null
  createdAt: string
  completedAt: string | null
}

/**
 * ai-service GET /internal/v1/reviews/:type/:id, and the 202 of
 * POST /aggregate/approvals/:type/:id/ai-review.
 */
export interface AiReviewResponseData {
  review: AiReview
}

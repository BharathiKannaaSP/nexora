"use client"

import { Bot, CircleAlert, Loader } from "lucide-react"
import { useTranslations } from "next-intl"
import type { ReactNode } from "react"

import {
  AI_ADDRESS_CHECKS,
  AI_DOCUMENT_CHECKS,
  type AiDocumentReview,
  type AiReview,
  type AiVerdict,
  type AiVerdictStatus,
} from "@nexora/shared/types/ai-review"

import { ToneBadge } from "@/components/common/badges/tone-badge"
import { EmptyState } from "@/components/common/page/empty-state"
import type { Tone } from "@/components/common/tones"
import { useFormatDateTime } from "@/hooks/use-format-date-time"

const VERDICT_TONE: Record<AiVerdictStatus, Tone> = {
  PASS: "success",
  WARN: "warning",
  FAIL: "danger",
  NOT_APPLICABLE: "neutral",
}
const RECOMMENDATION_TONE = {
  APPROVE: "success",
  MANUAL_REVIEW: "warning",
  REJECT: "danger",
} as const
const MATCH_TONE = {
  YES: "success",
  NO: "danger",
  NOT_IN_FORM: "neutral",
} as const

/** "BUSINESS_REGISTRATION" → "Business registration". */
const humanize = (code: string) =>
  code.charAt(0) + code.slice(1).toLowerCase().replaceAll("_", " ")

const Section = ({
  title,
  children,
}: {
  title: string
  children: ReactNode
}) => (
  <section className="flex flex-col gap-3">
    <h3 className="text-sm font-semibold">{title}</h3>
    {children}
  </section>
)

const VerdictRow = ({
  label,
  verdict,
}: {
  label: string
  verdict: AiVerdict
}) => {
  const t = useTranslations("approvals.aiReview")
  return (
    <li className="flex items-start gap-3 p-3">
      <ToneBadge
        tone={VERDICT_TONE[verdict.status]}
        className="mt-0.5 shrink-0"
      >
        {t(`verdict.${verdict.status}`)}
      </ToneBadge>
      <div className="flex min-w-0 flex-col">
        <span className="text-sm font-medium">{label}</span>
        <span className="text-xs wrap-break-word text-muted-foreground">
          {verdict.detail}
        </span>
      </div>
    </li>
  )
}

const BulletList = ({ title, items }: { title: string; items: string[] }) =>
  items.length > 0 && (
    <div className="flex flex-col gap-1">
      <h4 className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
        {title}
      </h4>
      <ul className="list-disc space-y-1 ps-5 text-sm">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  )

const DocumentCard = ({ document }: { document: AiDocumentReview }) => {
  const t = useTranslations("approvals.aiReview")
  return (
    <div className="flex flex-col gap-3 rounded-lg border p-3">
      <div className="flex flex-col gap-0.5">
        <span className="text-sm font-medium wrap-break-word">
          {document.fileName}
        </span>
        <span className="text-xs text-muted-foreground">
          {t("document.uploadedAs", { slot: humanize(document.uploadedAs) })} ·{" "}
          {t("document.detectedAs", { type: document.detectedType })}
        </span>
      </div>
      <ul className="flex flex-col divide-y rounded-md border">
        {AI_DOCUMENT_CHECKS.map((key) => (
          <VerdictRow
            key={key}
            label={t(`document.${key}`)}
            verdict={document[key]}
          />
        ))}
      </ul>
      {document.extractedFields.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="pb-1 text-start text-xs font-medium text-muted-foreground">
              {t("document.extracted")}
            </caption>
            <thead className="sr-only">
              <tr>
                <th>{t("document.field")}</th>
                <th>{t("document.value")}</th>
                <th>{t("document.match")}</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {document.extractedFields.map((field) => (
                <tr key={`${field.label}-${field.value}`}>
                  <td className="py-1.5 pe-3 align-top text-muted-foreground">
                    {field.label}
                  </td>
                  <td className="py-1.5 pe-3 align-top wrap-break-word">
                    {field.value}
                  </td>
                  <td className="py-1.5 text-end align-top">
                    <ToneBadge tone={MATCH_TONE[field.matchesApplication]}>
                      {t(`match.${field.matchesApplication}`)}
                    </ToneBadge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-sm text-muted-foreground">{document.summary}</p>
    </div>
  )
}

/** The AI review tab: what was checked, what the AI concluded, and why. */
export const AiReviewPanel = ({ review }: { review: AiReview | null }) => {
  const t = useTranslations("approvals.aiReview")
  const formatDateTime = useFormatDateTime()

  if (!review) {
    return (
      <EmptyState
        icon={Bot}
        title={t("empty.title")}
        description={t("empty.description")}
      />
    )
  }
  if (review.status === "QUEUED" || review.status === "RUNNING") {
    return (
      <EmptyState
        icon={Loader}
        title={t("running.title")}
        description={t("running.description")}
      />
    )
  }
  if (review.status === "FAILED") {
    return (
      <EmptyState
        icon={CircleAlert}
        title={t("failed.title")}
        description={t("failed.description")}
      />
    )
  }

  const { address } = review

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-4">
        <span className="text-4xl font-semibold tabular-nums">
          {review.score}%
        </span>
        <div className="flex flex-col gap-1">
          {review.recommendation && (
            <ToneBadge
              tone={RECOMMENDATION_TONE[review.recommendation]}
              className="self-start"
            >
              {t(`recommendation.${review.recommendation}`)}
            </ToneBadge>
          )}
          <span className="text-xs text-muted-foreground">
            {t("counts", {
              pass: String(review.counts.pass),
              warn: String(review.counts.warn),
              fail: String(review.counts.fail),
            })}
            {review.completedAt &&
              ` · ${t("completedAt", { date: formatDateTime(review.completedAt) })}`}
          </span>
        </div>
      </div>

      <Section title={t("sections.summary")}>
        <p className="text-sm leading-relaxed whitespace-pre-line">
          {review.overallSummary}
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          <BulletList title={t("sections.concerns")} items={review.concerns} />
          <BulletList
            title={t("sections.strengths")}
            items={review.strengths}
          />
        </div>
        <BulletList
          title={t("sections.questions")}
          items={review.questionsForApplicant}
        />
        <p className="text-xs text-muted-foreground">{t("disclaimer")}</p>
      </Section>

      {address && (
        <Section title={t("sections.address")}>
          <p className="text-sm">
            {address.addressChecked ?? t("address.none")}
          </p>
          <ul className="flex flex-col divide-y rounded-lg border">
            {AI_ADDRESS_CHECKS.map((key) => (
              <VerdictRow
                key={key}
                label={t(`address.${key}`)}
                verdict={address[key]}
              />
            ))}
          </ul>
          <p className="text-sm text-muted-foreground">{address.summary}</p>
        </Section>
      )}

      {review.documents.length > 0 && (
        <Section title={t("sections.documents")}>
          {review.documents.map((document) => (
            <DocumentCard key={document.fileName} document={document} />
          ))}
        </Section>
      )}

      {review.otherChecks.length > 0 && (
        <Section title={t("sections.otherChecks")}>
          <ul className="flex flex-col divide-y rounded-lg border">
            {review.otherChecks.map((check, i) => (
              <VerdictRow
                key={`${check.title}-${i}`}
                label={`${t(`category.${check.category}`)}: ${check.title}`}
                verdict={check}
              />
            ))}
          </ul>
        </Section>
      )}
    </div>
  )
}

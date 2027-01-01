"use client"

import { Bot, CircleCheck, RotateCcw } from "lucide-react"
import { useTranslations } from "next-intl"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { useState } from "react"

import type { ApprovalDetail } from "@nexora/shared/types/approvals"
import { Button, buttonVariants } from "@nexora/ui/components/button"
import { Spinner } from "@nexora/ui/components/spinner"
import { cn } from "@nexora/ui/lib/utils"

import { useApiToast } from "@/hooks/use-api-toast"
import { useLocaleParams } from "@/hooks/use-locale-params"
import { startAiReview } from "@/lib/api/approvals/start-ai-review"

import { APPROVAL_TAB_PARAM } from "./approval-detail-config"

/**
 * Starts the request's one AI review. Disabled as soon as it's pressed;
 * while the review runs in the background it shows that, and once it's done
 * it only opens the result. Only a failed review can be started again.
 */
export const AiReviewButton = ({ approval }: { approval: ApprovalDetail }) => {
  const t = useTranslations("approvals.aiReview.button")
  const router = useRouter()
  const pathname = usePathname()
  const { country, lang } = useLocaleParams()
  const showApiToast = useApiToast()
  // Never reset after a successful start: one press only.
  const [pressed, setPressed] = useState(false)

  const review = approval.aiReview
  const tabHref = `${pathname}?${APPROVAL_TAB_PARAM}=ai`
  const canStart =
    approval.canStartAiReview && (!review || review.status === "FAILED")

  if (review?.status === "COMPLETED") {
    return (
      <Link
        href={tabHref}
        className={cn(buttonVariants({ variant: "outline" }))}
      >
        <CircleCheck className="text-success" aria-hidden="true" />
        {t("completed")}
      </Link>
    )
  }

  if (review && (review.status === "QUEUED" || review.status === "RUNNING")) {
    return (
      <Button variant="outline" disabled>
        <Spinner />
        {t("running")}
      </Button>
    )
  }

  if (!canStart) return null

  const start = async () => {
    setPressed(true)
    const result = await startAiReview(
      { type: approval.type, id: approval.id },
      { country, lang }
    )
    if (!result.success && result.code !== "AI_REVIEW_EXISTS") {
      showApiToast(result)
      // It never started (e.g. ai-service is down): it may be pressed again.
      setPressed(false)
      return
    }
    showApiToast(result)
    router.push(tabHref)
    router.refresh()
  }

  return (
    <Button onClick={start} disabled={pressed}>
      {pressed ? (
        <Spinner />
      ) : review?.status === "FAILED" ? (
        <RotateCcw aria-hidden="true" />
      ) : (
        <Bot aria-hidden="true" />
      )}
      {pressed
        ? t("starting")
        : review?.status === "FAILED"
          ? t("retry")
          : t("start")}
    </Button>
  )
}

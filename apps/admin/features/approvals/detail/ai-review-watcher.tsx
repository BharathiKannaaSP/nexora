"use client"

import { useTranslations } from "next-intl"
import { useRouter } from "next/navigation"
import { useEffect, useRef } from "react"

import type { AiReviewStatus } from "@nexora/shared/types/ai-review"
import { toast } from "@nexora/ui/components/toast"

const POLL_INTERVAL_MS = 4000

const isRunning = (status: AiReviewStatus | undefined) =>
  status === "QUEUED" || status === "RUNNING"

/**
 * The review runs in the background (ai-service worker). While it does and
 * this page is open, on any tab, re-fetch the page every few seconds, and
 * say so when it finishes. Coming back later just shows the result: the page
 * loads it from the server.
 */
export const AiReviewWatcher = ({
  status,
}: {
  status: AiReviewStatus | undefined
}) => {
  const t = useTranslations("approvals.aiReview.toast")
  const router = useRouter()
  const previous = useRef(status)

  useEffect(() => {
    if (isRunning(previous.current) && status === "COMPLETED") {
      toast.add({ title: t("completed"), type: "success" })
    } else if (isRunning(previous.current) && status === "FAILED") {
      toast.add({ title: t("failed"), type: "error" })
    }
    previous.current = status
  }, [status, t])

  useEffect(() => {
    if (!isRunning(status)) return
    const timer = setInterval(() => router.refresh(), POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [status, router])

  return null
}

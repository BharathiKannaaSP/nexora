"use client"

import { useLocaleParams } from "@/hooks/use-locale-params"
import { getDirection, isLocale } from "@/lib/i18n/config"

/** The text direction of the current language, for Client Components. */
export const useDirection = () => {
  const { lang } = useLocaleParams()
  return isLocale(lang) ? getDirection(lang) : "ltr"
}

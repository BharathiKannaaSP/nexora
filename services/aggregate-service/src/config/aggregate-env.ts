import { z } from "zod"

import {
  internalSecretSchema,
  nodeEnvSchema,
  portSchema,
} from "@nexora/shared/config/env"

import "dotenv/config"

const envSchema = z.object({
  NODE_ENV: nodeEnvSchema,
  PORT: portSchema(4005),
  // Sent to downstream services too, which check the same secret.
  INTERNAL_SERVICE_SECRET: internalSecretSchema,
  AUTH_SERVICE_URL: z.url(),
  ONBOARDING_SERVICE_URL: z.url(),
  USER_SERVICE_URL: z.url(),
  ORGANIZATION_SERVICE_URL: z.url(),
  // Signs CloudFront URLs for private S3 files, e.g. avatars.
  MEDIA_SERVICE_URL: z.url(),
  // AI review of onboarding requests (Python).
  AI_SERVICE_URL: z.url().default("http://localhost:4007"),

  // Per downstream call, so one slow service can't hold the whole response.
  SERVICE_TIMEOUT_MS: z.coerce.number().int().positive().default(3000),
})

export const env = envSchema.parse(process.env)

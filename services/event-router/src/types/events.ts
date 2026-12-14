import { z } from "zod";

export const AppIdSchema = z.enum(["photo_pulse", "lingua_ai", "fit_mind"]);
export type AppId = z.infer<typeof AppIdSchema>;

export const PlatformSchema = z.enum(["ios", "android", "web"]);
export type Platform = z.infer<typeof PlatformSchema>;

export const AppEventSchema = z.object({
  event_id: z.string().min(1),
  app_id: AppIdSchema,
  user_id: z.string().min(1),
  session_id: z.string().min(1),
  event_name: z.string().min(1),
  event_ts: z.string().datetime({ offset: true }),
  received_ts: z.string().datetime({ offset: true }),
  country_code: z.string().length(2).toUpperCase(),
  platform: PlatformSchema,
  click_id: z.string().min(1).optional(),
  campaign_id: z.string().min(1).optional(),
  channel: z.enum(["meta_ads", "tiktok_ads", "google_ads", "organic"]).optional(),
});
export type AppEvent = z.infer<typeof AppEventSchema>;

export const ReceiptEventTypeSchema = z.enum([
  "trial_started",
  "converted",
  "renewed",
  "billing_retry",
  "grace_period",
  "cancelled",
  "refunded",
]);
export type ReceiptEventType = z.infer<typeof ReceiptEventTypeSchema>;

export const IapReceiptEventSchema = z.object({
  transaction_id: z.string().min(1),
  original_transaction_id: z.string().min(1),
  app_id: AppIdSchema,
  user_id: z.string().min(1),
  store: z.enum(["apple", "google"]),
  event_type: ReceiptEventTypeSchema,
  gross_amount_usd: z.number().nonnegative(),
  store_fee_pct: z.number().min(0).max(0.5),
  event_ts: z.string().datetime({ offset: true }),
});
export type IapReceiptEvent = z.infer<typeof IapReceiptEventSchema>;

export type SubscriptionState =
  | "trial"
  | "active"
  | "grace_period"
  | "billing_retry"
  | "cancelled"
  | "refunded";

export interface DeadLetterRecord {
  rawPayload: unknown;
  errors: string[];
  rejectedAt: string;
}

export interface MarketingTouch {
  touch_id: string;
  user_id: string;
  app_id: AppId;
  touch_type: "click" | "view";
  channel: "meta_ads" | "tiktok_ads" | "google_ads";
  campaign_id: string;
  touch_ts: string;
}

export interface AttributionResult {
  user_id: string;
  app_id: AppId;
  attributed_channel: "meta_ads" | "tiktok_ads" | "google_ads" | "organic";
  campaign_id: string | null;
  touch_type: "click" | "view" | "organic";
  attributed_touch_id: string | null;
}

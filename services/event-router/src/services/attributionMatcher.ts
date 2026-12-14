import { AppId, AttributionResult, MarketingTouch } from "../types/events.js";

const SEVEN_DAYS_MS = 7 * 24 * 60 * 60 * 1000;
const TWENTY_FOUR_HOURS_MS = 24 * 60 * 60 * 1000;

/**
 * Matches an app install or conversion timestamp against prior marketing touches
 * using industry-standard mobile attribution rules:
 *   1. Click-through window: 7 days (takes precedence over view-through)
 *   2. View-through window: 24 hours
 *   3. Last-touch tie-breaking within the winning touch type
 *   4. Deterministic "organic" fallback when no touch falls inside the window
 */
export class AttributionMatcher {
  private readonly clickWindowMs: number;
  private readonly viewWindowMs: number;

  constructor(options?: { clickWindowMs?: number; viewWindowMs?: number }) {
    this.clickWindowMs = options?.clickWindowMs ?? SEVEN_DAYS_MS;
    this.viewWindowMs = options?.viewWindowMs ?? TWENTY_FOUR_HOURS_MS;
  }

  attribute(
    userId: string,
    appId: AppId,
    conversionTsIso: string,
    touches: MarketingTouch[],
  ): AttributionResult {
    const conversionMs = Date.parse(conversionTsIso);

    const eligible = touches.filter((t) => {
      if (t.user_id !== userId || t.app_id !== appId) {
        return false;
      }
      const touchMs = Date.parse(t.touch_ts);
      if (touchMs > conversionMs) {
        return false;
      }
      const ageMs = conversionMs - touchMs;
      return t.touch_type === "click"
        ? ageMs <= this.clickWindowMs
        : ageMs <= this.viewWindowMs;
    });

    const clicks = eligible.filter((t) => t.touch_type === "click");
    const candidates = clicks.length > 0 ? clicks : eligible;

    if (candidates.length === 0) {
      return {
        user_id: userId,
        app_id: appId,
        attributed_channel: "organic",
        campaign_id: null,
        touch_type: "organic",
        attributed_touch_id: null,
      };
    }

    candidates.sort((a, b) => Date.parse(b.touch_ts) - Date.parse(a.touch_ts));
    const winner = candidates[0]!;

    return {
      user_id: userId,
      app_id: appId,
      attributed_channel: winner.channel,
      campaign_id: winner.campaign_id,
      touch_type: winner.touch_type,
      attributed_touch_id: winner.touch_id,
    };
  }
}

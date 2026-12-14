import { describe, expect, it } from "vitest";
import { AttributionMatcher } from "../services/attributionMatcher.js";
import { MarketingTouch } from "../types/events.js";

describe("AttributionMatcher", () => {
  const matcher = new AttributionMatcher();

  const touches: MarketingTouch[] = [
    {
      touch_id: "view_old",
      user_id: "u1",
      app_id: "fit_mind",
      touch_type: "view",
      channel: "tiktok_ads",
      campaign_id: "tt_camp_1",
      touch_ts: "2026-12-09T10:00:00Z",
    },
    {
      touch_id: "click_first",
      user_id: "u1",
      app_id: "fit_mind",
      touch_type: "click",
      channel: "meta_ads",
      campaign_id: "meta_camp_1",
      touch_ts: "2026-12-06T10:00:00Z",
    },
    {
      touch_id: "click_last",
      user_id: "u1",
      app_id: "fit_mind",
      touch_type: "click",
      channel: "google_ads",
      campaign_id: "goog_camp_2",
      touch_ts: "2026-12-08T10:00:00Z",
    },
  ];

  it("prefers click over more recent view and picks last click inside 7-day window", () => {
    const result = matcher.attribute("u1", "fit_mind", "2026-12-10T09:00:00Z", touches);
    expect(result.attributed_channel).toBe("google_ads");
    expect(result.campaign_id).toBe("goog_camp_2");
    expect(result.touch_type).toBe("click");
    expect(result.attributed_touch_id).toBe("click_last");
  });

  it("falls back to organic when all touches are outside attribution windows", () => {
    const result = matcher.attribute("u1", "fit_mind", "2026-12-20T10:00:00Z", touches);
    expect(result.attributed_channel).toBe("organic");
    expect(result.campaign_id).toBeNull();
    expect(result.touch_type).toBe("organic");
  });
});

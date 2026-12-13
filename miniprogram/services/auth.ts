import { QuotaRemaining, UserProfile, WxLoginResponse } from "./api";
import { STORAGE_KEYS } from "./config";
import { request, setReloginHandler } from "./request";

function getWxCode(): Promise<string> {
  return new Promise((resolve) => {
    if (typeof wx !== "undefined" && typeof wx.login === "function") {
      wx.login({
        success(res) {
          resolve(res.code || "dev_local_user");
        },
        fail() {
          resolve("dev_local_user");
        },
      });
    } else {
      resolve("dev_local_user");
    }
  });
}

export async function loginWithWx(): Promise<WxLoginResponse> {
  const code = await getWxCode();
  const data = await request<WxLoginResponse>({
    url: "/auth/wx-login",
    method: "POST",
    data: { code },
    skipAuthRetry: true,
  });
  wx.setStorageSync(STORAGE_KEYS.ACCESS_TOKEN, data.access_token);
  wx.setStorageSync(STORAGE_KEYS.USER_PROFILE, data.user);
  wx.setStorageSync(STORAGE_KEYS.DAILY_QUOTA, data.daily_quota_remaining);
  return data;
}

setReloginHandler(async () => {
  const res = await loginWithWx();
  return res.access_token;
});

export async function ensureLogin(): Promise<UserProfile> {
  const token = wx.getStorageSync(STORAGE_KEYS.ACCESS_TOKEN);
  const cachedUser = wx.getStorageSync(STORAGE_KEYS.USER_PROFILE) as UserProfile | undefined;
  if (token && cachedUser && cachedUser.id) {
    return cachedUser;
  }
  const loginRes = await loginWithWx();
  return loginRes.user;
}

export async function fetchMe(): Promise<{ user: UserProfile; daily_quota_remaining: QuotaRemaining }> {
  const data = await request<{ user: UserProfile; daily_quota_remaining: QuotaRemaining }>({
    url: "/users/me",
  });
  wx.setStorageSync(STORAGE_KEYS.USER_PROFILE, data.user);
  wx.setStorageSync(STORAGE_KEYS.DAILY_QUOTA, data.daily_quota_remaining);
  return data;
}

export async function updatePreferences(payload: {
  nickname?: string;
  default_servings?: number;
  default_stove_count?: number;
  has_rice_cooker?: boolean;
  allergen_tags?: string[];
  disliked_ingredients?: number[];
}): Promise<UserProfile> {
  const data = await request<{ user: UserProfile }>({
    url: "/users/me/preferences",
    method: "PUT",
    data: payload as unknown as Record<string, unknown>,
  });
  wx.setStorageSync(STORAGE_KEYS.USER_PROFILE, data.user);
  return data.user;
}

export function getCachedUser(): UserProfile | null {
  const val = wx.getStorageSync(STORAGE_KEYS.USER_PROFILE) as UserProfile | undefined;
  return val && val.id ? val : null;
}

export function getCachedQuota(): QuotaRemaining {
  const val = wx.getStorageSync(STORAGE_KEYS.DAILY_QUOTA) as QuotaRemaining | undefined;
  return (
    val || {
      ai_meal_recommend: 3,
      cooking_schedule: 3,
      rag_ask: 5,
    }
  );
}

export function setCachedQuota(partial: Partial<QuotaRemaining>): void {
  const current = getCachedQuota();
  wx.setStorageSync(STORAGE_KEYS.DAILY_QUOTA, { ...current, ...partial });
}

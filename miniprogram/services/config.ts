export type MiniProgramEnvVersion = "develop" | "trial" | "release";

export interface CloudRunConfig {
  enabledEnvs: MiniProgramEnvVersion[];
  envId: string;
  serviceName: string;
}

// 在微信云托管控制台创建环境后填入 envId（如 "prod-xxxxxx"），体验版与正式版将自动走 wx.cloud.callContainer 免备案内网专线
export const CLOUDRUN_CONFIG: CloudRunConfig = {
  enabledEnvs: ["trial", "release"],
  envId: "prod-d3gap3kqq92afbf0d",
  serviceName: "aifood-backend",
};

// 若不使用微信云托管、改用自建 Linux HTTPS 域名，将对应地址替换为已备案域名
export const API_BASE_URLS: Record<MiniProgramEnvVersion, string> = {
  develop: "http://127.0.0.1:8000/api/v1",
  trial: "https://trial-api.shizhifang.cn/api/v1",
  release: "https://api.shizhifang.cn/api/v1",
};

export const STORAGE_KEYS = {
  ACCESS_TOKEN: "syf_access_token",
  USER_PROFILE: "syf_user_profile",
  DAILY_QUOTA: "syf_daily_quota",
  TIMERS: "syf_active_timers",
  SESSION_ID: "syf_session_id",
  API_BASE_OVERRIDE: "syf_api_base_override",
} as const;

interface MinimalWx {
  getAccountInfoSync?: () => { miniProgram?: { envVersion?: string } };
  getStorageSync?: (key: string) => unknown;
}

function getWxRuntime(): MinimalWx | undefined {
  const g = globalThis as { wx?: MinimalWx };
  return g.wx;
}

export function detectEnvVersion(): MiniProgramEnvVersion {
  try {
    const wxRuntime = getWxRuntime();
    const env = wxRuntime?.getAccountInfoSync?.().miniProgram?.envVersion;
    if (env === "trial" || env === "release" || env === "develop") {
      return env;
    }
  } catch {
    // Fallback cleanly in non-WeChat test environments
  }
  return "develop";
}

export function resolveApiBaseUrl(
  envVersion: MiniProgramEnvVersion = detectEnvVersion(),
  overrideUrl?: string | null
): string {
  // 正式版严禁读取本地 storage 覆写地址，防止接口被篡改
  if (envVersion !== "release" && typeof overrideUrl === "string") {
    const trimmed = overrideUrl.trim().replace(/\/+$/, "");
    if (/^https?:\/\/\S+$/i.test(trimmed)) {
      return trimmed;
    }
  }
  return API_BASE_URLS[envVersion] || API_BASE_URLS.develop;
}

export function shouldUseCloudContainer(
  envVersion: MiniProgramEnvVersion = detectEnvVersion(),
  overrideUrl?: string | null,
  cloudConfig: CloudRunConfig = CLOUDRUN_CONFIG
): boolean {
  if (!cloudConfig.envId.trim() || !cloudConfig.serviceName.trim()) {
    return false;
  }
  if (!cloudConfig.enabledEnvs.includes(envVersion)) {
    return false;
  }
  if (envVersion !== "release" && typeof overrideUrl === "string") {
    const trimmed = overrideUrl.trim();
    if (/^https?:\/\/\S+$/i.test(trimmed)) {
      return false;
    }
  }
  return true;
}

export function getApiBaseUrl(): string {
  const env = detectEnvVersion();
  if (env === "release") {
    return API_BASE_URLS.release;
  }
  try {
    const wxRuntime = getWxRuntime();
    const rawOverride = wxRuntime?.getStorageSync?.(STORAGE_KEYS.API_BASE_OVERRIDE);
    const override = typeof rawOverride === "string" ? rawOverride : null;
    return resolveApiBaseUrl(env, override);
  } catch {
    return API_BASE_URLS[env];
  }
}

export const API_BASE_URL = getApiBaseUrl();

export const ERR_CODES = {
  OK: 0,
  VALIDATION: 40001,
  CONTENT_SAFETY: 40003,
  UNAUTHORIZED: 40101,
  NOT_FOUND: 40401,
  ALLERGEN_CONFLICT: 42201,
  QUOTA_EXCEEDED: 42901,
} as const;

export interface OptionItem {
  code: string;
  label: string;
  sub?: string;
}

export const ALLERGEN_OPTIONS: OptionItem[] = [
  { code: "peanut", label: "花生" },
  { code: "shellfish", label: "海鲜贝类" },
  { code: "egg", label: "鸡蛋" },
  { code: "milk", label: "乳制品" },
  { code: "soy", label: "大豆/豆制品" },
  { code: "wheat", label: "小麦/麸质" },
  { code: "fish", label: "鱼类" },
  { code: "sesame", label: "芝麻" },
  { code: "celery", label: "芹菜" },
];

export const ALLERGEN_LABEL_MAP: Record<string, string> = ALLERGEN_OPTIONS.reduce(
  (acc, item) => {
    acc[item.code] = item.label;
    return acc;
  },
  {} as Record<string, string>
);

export const SCENE_LIST: OptionItem[] = [
  { code: "quick_10m", label: "10分钟快手菜", sub: "下锅就熟" },
  { code: "dinner_30m", label: "下班回家做饭", sub: "30分钟两菜一汤" },
  { code: "solo_meal", label: "一个人吃饭", sub: "不浪费刚刚好" },
  { code: "family_three", label: "一家三口", sub: "均衡两菜一汤" },
  { code: "weekend_feast", label: "周末改善生活", sub: "丰盛硬菜一桌" },
  { code: "meatless", label: "今天不想吃肉", sub: "清爽全素搭配" },
  { code: "budget_20", label: "经济实惠晚餐", sub: "高性价比家常" },
  { code: "fridge_clear", label: "冰箱清库存", sub: "百搭消耗余料" },
  { code: "kids_fav", label: "孩子喜欢吃", sub: "营养不辣" },
  { code: "light_diet", label: "清淡少油盐", sub: "温和好消化" },
];

export const DISH_ROLE_LABELS: Record<string, string> = {
  meat_main: "荤菜",
  veg_side: "素菜",
  soup: "汤羹",
  staple: "主食",
  cold_dish: "凉拌",
};

export const INGREDIENT_CATEGORIES: OptionItem[] = [
  { code: "", label: "全部" },
  { code: "vegetable", label: "蔬菜" },
  { code: "meat", label: "肉禽" },
  { code: "seafood", label: "水产" },
  { code: "egg_dairy", label: "蛋奶" },
  { code: "soy", label: "豆制品" },
  { code: "mushroom", label: "菌菇" },
  { code: "staple", label: "主食谷物" },
  { code: "seasoning", label: "调味料" },
  { code: "fruit", label: "水果" },
];

export const CATEGORY_LABELS: Record<string, string> = INGREDIENT_CATEGORIES.reduce(
  (acc, item) => {
    if (item.code) acc[item.code] = item.label;
    return acc;
  },
  {} as Record<string, string>
);

export const SCIENCE_LIBRARY_TYPES: OptionItem[] = [
  { code: "", label: "全部" },
  { code: "cooking_science", label: "烹饪科学" },
  { code: "pairing_science", label: "搭配科学" },
  { code: "ingredient_science", label: "食材科学" },
  { code: "kitchen_myth", label: "厨房误区" },
  { code: "storage_safety", label: "储存保鲜" },
  { code: "kitchen_lab", label: "厨房实验" },
];

export const LIBRARY_TYPE_LABELS: Record<string, string> = SCIENCE_LIBRARY_TYPES.reduce(
  (acc, item) => {
    if (item.code) acc[item.code] = item.label;
    return acc;
  },
  {} as Record<string, string>
);

export const RATING_TAGS: OptionItem[] = [
  { code: "loved", label: "👍 全家喜欢" },
  { code: "make_again", label: "🔁 下次再做" },
  { code: "okay", label: "😐 味道一般" },
  { code: "too_slow", label: "⏱ 耗时比预期久" },
  { code: "too_complex", label: "🥵 步骤有点复杂" },
  { code: "disliked", label: "👎 不太合口味" },
];

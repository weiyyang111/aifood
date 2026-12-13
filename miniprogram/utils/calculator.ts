/**
 * L0 pure-TypeScript kitchen calculators & recipe serving scaler (zero LLM calls, zero wx dependency).
 */

export interface ScalableIngredient {
  ingredient_id: number;
  name: string;
  role: "main" | "sub" | "seasoning";
  amount_value: number | null;
  amount_unit: string | null;
  amount_text: string;
  is_optional: boolean;
}

export interface FormulaItemInput {
  name: string;
  ratio_per_base: number;
  unit: string;
  spoon_hint?: string;
}

export interface SauceFormulaInput {
  formula_code: string;
  title: string;
  base_weight_g: number;
  items_json: FormulaItemInput[];
}

export interface ScaledFormulaItem {
  name: string;
  amount: number;
  unit: string;
  spoon_hint: string;
}

const PIECE_UNITS = new Set(["个", "颗", "只", "根", "片", "瓣"]);

export function roundKitchenAmount(value: number, unit: string | null, role: string): number {
  if (unit && PIECE_UNITS.has(unit)) {
    return Math.max(0.5, Math.round(value * 2) / 2);
  }
  if (value >= 20 && (role === "main" || role === "sub")) {
    return Math.max(5, Math.round(value / 5) * 5);
  }
  return Math.round(value * 10) / 10;
}

export function scaleIngredientAmount(
  amountValue: number | null,
  unit: string | null,
  role: "main" | "sub" | "seasoning",
  baseServings: number,
  targetServings: number
): number | null {
  if (amountValue === null || amountValue === undefined) {
    return null;
  }
  const safeBase = Math.max(1, baseServings);
  const safeTarget = Math.max(1, targetServings);
  if (safeBase === safeTarget) {
    return amountValue;
  }
  const ratio = safeTarget / safeBase;
  const factor = role === "seasoning" ? Math.pow(ratio, 0.85) : ratio;
  return roundKitchenAmount(amountValue * factor, unit, role);
}

export function formatAmountText(
  amountValue: number | null,
  unit: string | null,
  fallbackText: string
): string {
  if (amountValue === null || !unit) {
    return fallbackText;
  }
  const numStr =
    Math.abs(amountValue - Math.round(amountValue)) < 1e-6
      ? String(Math.round(amountValue))
      : String(Number(amountValue.toFixed(1)));
  return `${numStr}${unit}`;
}

export function scaleRecipeIngredients(
  items: ScalableIngredient[],
  baseServings: number,
  targetServings: number
): ScalableIngredient[] {
  return items.map((item) => {
    const scaledVal = scaleIngredientAmount(
      item.amount_value,
      item.amount_unit,
      item.role,
      baseServings,
      targetServings
    );
    return {
      ...item,
      amount_value: scaledVal,
      amount_text:
        targetServings === baseServings
          ? item.amount_text
          : formatAmountText(scaledVal, item.amount_unit, item.amount_text),
    };
  });
}

export function calculateSauce(formula: SauceFormulaInput, targetWeightG: number): ScaledFormulaItem[] {
  const safeBase = Math.max(1, formula.base_weight_g || 250);
  const safeWeight = Math.max(50, targetWeightG);
  const ratio = safeWeight / safeBase;

  return formula.items_json.map((row) => {
    const scaled = Math.round(row.ratio_per_base * ratio * 10) / 10;
    const spoons = row.unit === "ml" || row.unit === "g" ? Math.round((scaled / 15) * 10) / 10 : null;
    const spoonHint =
      spoons !== null && spoons > 0
        ? `约 ${spoons} 瓷勺`
        : row.spoon_hint || "适量";
    return {
      name: row.name,
      amount: scaled,
      unit: row.unit,
      spoon_hint: spoonHint,
    };
  });
}

export interface MarinadeResult {
  meat_label: string;
  weight_g: number;
  method_label: string;
  marinate_minutes: number;
  ingredients: Array<{ name: string; amount: string; purpose: string }>;
  tips: string;
}

export function calculateMarinade(
  meatType: "pork" | "chicken" | "beef",
  weightG: number,
  method: "stir_fry" | "pan_sear"
): MarinadeResult {
  const safeWeight = Math.max(50, Math.min(2000, weightG));
  const factor = safeWeight / 250;

  const meatLabels = {
    pork: "猪里脊/瘦肉丝",
    chicken: "鸡胸肉/鸡腿肉",
    beef: "牛里脊/牛肉片",
  };
  const methodLabels = {
    stir_fry: "中温滑炒（嫩滑多汁）",
    pan_sear: "香煎/烤制（外焦里嫩）",
  };

  const saltG = Math.round(2.5 * factor * 10) / 10;
  const soyMl = Math.round((meatType === "beef" ? 12 : 10) * factor);
  const wineMl = Math.round(10 * factor);
  const waterMl = Math.round((meatType === "beef" ? 25 : 15) * factor);
  const starchG = Math.round((method === "stir_fry" ? 8 : 4) * factor);
  const oilMl = Math.round((method === "stir_fry" ? 8 : 10) * factor);

  const items: Array<{ name: string; amount: string; purpose: string }> = [
    { name: "食盐", amount: `${saltG} 克`, purpose: "提高肌纤维持水力" },
    { name: "生抽", amount: `${soyMl} ml`, purpose: "底味提鲜上色" },
    { name: "料酒 / 葱姜水", amount: `${wineMl} ml`, purpose: "去腥增香" },
  ];

  if (method === "stir_fry") {
    items.push({ name: "葱姜水 / 清水", amount: `${waterMl} ml`, purpose: "分次抓揉打水锁汁" });
  }
  items.push({
    name: "玉米淀粉",
    amount: `${starchG} 克`,
    purpose: method === "stir_fry" ? "上浆隔热防老柴" : "薄层锁住内部肉汁",
  });
  items.push({
    name: "食用油（最后放）",
    amount: `${oilMl} ml`,
    purpose: "封油防下锅粘连与脱浆",
  });

  return {
    meat_label: meatLabels[meatType],
    weight_g: safeWeight,
    method_label: methodLabels[method],
    marinate_minutes: meatType === "beef" ? 15 : 10,
    ingredients: items,
    tips:
      method === "stir_fry"
        ? "顺序口诀：先放盐/水抓揉至黏手吸收，再加淀粉抓匀，最后淋食用油封浆。"
        : "煎烤前可用厨房纸轻沾表面多余水分，中大火单面定型后再翻面。",
  };
}

export interface SteamedEggResult {
  egg_count: number;
  egg_liquid_g: number;
  warm_water_ml: number;
  water_temp_hint: string;
  salt_g: number;
  steam_minutes: number;
  tips: string;
}

export function calculateSteamedEgg(
  value: number,
  mode: "count" | "grams",
  texture: "silky" | "firm"
): SteamedEggResult {
  const safeVal = Math.max(mode === "count" ? 1 : 40, value);
  const eggCount = mode === "count" ? Math.round(safeVal) : Math.max(1, Math.round(safeVal / 50));
  const eggLiquidG = mode === "count" ? eggCount * 50 : Math.round(safeVal);
  const waterRatio = texture === "silky" ? 1.5 : 1.2;
  const warmWaterMl = Math.round(eggLiquidG * waterRatio);
  const saltG = Math.round((eggLiquidG / 100) * 1.0 * 10) / 10;
  const steamMinutes = eggLiquidG >= 200 ? 12 : 9;

  return {
    egg_count: eggCount,
    egg_liquid_g: eggLiquidG,
    warm_water_ml: warmWaterMl,
    water_temp_hint: "约 40°C 温水（手感微温不烫手，避免沸水直接冲熟蛋白）",
    salt_g: saltG,
    steam_minutes: steamMinutes,
    tips: `水开上锅，转中小火盖盖（留一条缝防汽水回滴或封耐热保鲜膜扎小孔）蒸 ${steamMinutes} 分钟，关火焖 2 分钟口感最像布丁。`,
  };
}

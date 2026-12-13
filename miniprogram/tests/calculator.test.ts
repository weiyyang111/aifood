import assert from "node:assert/strict";
import test from "node:test";
import {
  calculateMarinade,
  calculateSauce,
  calculateSteamedEgg,
  ScalableIngredient,
  scaleRecipeIngredients,
} from "../utils/calculator";

test("scaleRecipeIngredients scales main linearly and seasoning sub-linearly (r^0.85)", () => {
  const baseItems: ScalableIngredient[] = [
    {
      ingredient_id: 1,
      name: "猪里脊",
      role: "main",
      amount_value: 200,
      amount_unit: "克",
      amount_text: "200克",
      is_optional: false,
    },
    {
      ingredient_id: 2,
      name: "鸡蛋",
      role: "main",
      amount_value: 3,
      amount_unit: "个",
      amount_text: "3个",
      is_optional: false,
    },
    {
      ingredient_id: 3,
      name: "食盐",
      role: "seasoning",
      amount_value: 4,
      amount_unit: "克",
      amount_text: "4克",
      is_optional: false,
    },
  ];

  const doubled = scaleRecipeIngredients(baseItems, 2, 4);
  assert.equal(doubled[0].amount_value, 400);
  assert.equal(doubled[1].amount_value, 6);
  // 4 * (2 ** 0.85) ~= 7.21 -> 7.2 (< 8.0)
  assert.ok(doubled[2].amount_value !== null && doubled[2].amount_value < 8);
  assert.equal(doubled[2].amount_value, 7.2);
});

test("calculateSauce scales formula ingredients proportionally with spoon hints", () => {
  const formula = {
    formula_code: "sweet_sour_sauce",
    title: "糖醋汁",
    base_weight_g: 400,
    items_json: [
      { name: "料酒", ratio_per_base: 15, unit: "ml" },
      { name: "白糖", ratio_per_base: 45, unit: "g" },
    ],
  };

  const res = calculateSauce(formula, 800);
  assert.equal(res[0].amount, 30);
  assert.equal(res[0].spoon_hint, "约 2 瓷勺");
  assert.equal(res[1].amount, 90);
});

test("calculateMarinade returns structured marinade proportions and sealing oil last", () => {
  const res = calculateMarinade("pork", 500, "stir_fry");
  assert.equal(res.weight_g, 500);
  assert.equal(res.marinate_minutes, 10);
  const salt = res.ingredients.find((i) => i.name === "食盐");
  assert.equal(salt?.amount, "5 克");
  assert.ok(res.ingredients[res.ingredients.length - 1].name.includes("食用油"));
});

test("calculateSteamedEgg uses 1:1.5 warm water for silky and 1:1.2 for firm", () => {
  const silky = calculateSteamedEgg(3, "count", "silky");
  assert.equal(silky.egg_liquid_g, 150);
  assert.equal(silky.warm_water_ml, 225);

  const firm = calculateSteamedEgg(150, "grams", "firm");
  assert.equal(firm.warm_water_ml, 180);
});

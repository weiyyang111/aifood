import { request } from "./request";

const AI_REQUEST_TIMEOUT_MS = 55000;

export interface UserProfile {
  id: number;
  nickname: string;
  membership_tier: string;
  default_servings: number;
  default_stove_count: number;
  has_rice_cooker: boolean;
  allergen_tags: string[];
  disliked_ingredients: number[];
}

export interface QuotaRemaining {
  ai_meal_recommend: number | null;
  cooking_schedule: number | null;
  rag_ask: number | null;
}

export interface WxLoginResponse {
  access_token: string;
  expires_in: number;
  is_new_user: boolean;
  user: UserProfile;
  daily_quota_remaining: QuotaRemaining;
}

export interface IngredientSuggestItem {
  id: number;
  name: string;
  aliases: string[];
  pinyin_abbr: string | null;
  category: string;
  is_common_pantry: boolean;
  is_quick_pill: boolean;
  allergen_tag: string | null;
}

export interface IngredientDetail {
  id: number;
  name: string;
  aliases: string[];
  category: string;
  allergen_tag: string | null;
  avg_price_per_500g: number | null;
  review_status: string;
  profile: {
    characteristics: string | null;
    selection_tips: string | null;
    storage_guide: {
      room_days?: number;
      fridge_days?: number;
      freezer_days?: number;
      tips?: string;
    };
    prep_guide: string | null;
    cooking_science: string | null;
    common_pitfalls: string | null;
    safety_notes: string | null;
  };
  recommended_methods: string[];
  top_pairings: Array<{
    ingredient_id: number;
    name: string;
    pairing_score: number;
    synergy_type: string;
    reason_summary: string;
    science_basis: string | null;
  }>;
  substitutions: Array<{
    name: string;
    applicable_context: string;
    ratio_hint: string;
    flavor_impact: string;
  }>;
  related_recipes: Array<{
    recipe_id: number;
    title: string;
    dish_role: string;
    cook_time_min: number;
  }>;
  evidence_sources?: Array<{
    external_id: string;
    book: string;
    chapter?: string;
  }>;
  knowledge_highlights?: Array<{
    title: string;
    snippet: string;
    item_type?: string;
    temperature?: string | null;
    duration?: string | null;
    source_type?: string;
  }>;
}

export interface PlanRecipeSummary {
  recipe_id: number;
  title: string;
  dish_role: string;
  cook_time_min: number;
  total_time_min: number;
  cover_image_url: string | null;
}

export interface ExtraIngredientNeeded {
  ingredient_id: number | null;
  name: string;
  reason: string;
}

export interface MealPlanCard {
  plan_key: "direct_make" | "add_few" | "creative";
  plan_title: string;
  estimated_total_minutes: number;
  extra_ingredients_needed: ExtraIngredientNeeded[];
  pairing_reason: string;
  recipes: PlanRecipeSummary[];
}

export interface RecommendByIngredientsResponse {
  meal_plan_id: number;
  degraded: boolean;
  cache_hit: boolean;
  quota_remaining: number | null;
  plans: MealPlanCard[];
}

export interface TimelineStep {
  step_id: number;
  start_min: number;
  end_min: number;
  station: string;
  station_label: string;
  recipe_id: number;
  recipe_title: string;
  instruction: string;
  duration_sec: number;
  need_timer: boolean;
}

export interface CookingScheduleResponse {
  schedule_id: number;
  serial_total_minutes: number;
  parallel_total_minutes: number;
  saved_minutes: number;
  stations_used: string[];
  timeline_steps: TimelineStep[];
  quota_remaining: number | null;
}

export interface RecommendBySceneResponse {
  meal_plan_id: number;
  scene_code: string;
  scene_title: string;
  estimated_total_minutes: number;
  recipes: PlanRecipeSummary[];
}

export interface RecipeIngredientItem {
  ingredient_id: number;
  name: string;
  role: "main" | "sub" | "seasoning";
  amount_value: number | null;
  amount_unit: string | null;
  amount_text: string;
  is_optional: boolean;
}

export interface RecipeStepItem {
  step_no: number;
  action: string;
  duration_min: number;
  resource_type: string;
  heat?: string | null;
  is_parallelizable?: boolean;
}

export interface RecipeDetail {
  id: number;
  title: string;
  subtitle: string | null;
  cuisine_type: string | null;
  dish_role: string;
  base_servings: number;
  target_servings: number;
  prep_time_min: number;
  cook_time_min: number;
  total_time_min: number;
  difficulty: number;
  estimated_cost_yuan: number | null;
  spice_level: number;
  taste_tags: string[];
  scene_tags: string[];
  required_appliances: string[];
  allergen_tags: string[];
  ingredients: RecipeIngredientItem[];
  steps: RecipeStepItem[];
  seasoning_summary: string | null;
  success_keys: string[];
  pitfalls: string[];
  pairing_explanation: string | null;
  cover_image_url: string | null;
}

export interface CitationItem {
  source_type: string;
  source_id: number;
  title: string;
  snippet: string;
}

export interface RecipeAskResponse {
  action: string;
  source: "db" | "rag_llm" | "rag_fallback";
  quota_deducted: boolean;
  answer_title: string;
  answer_markdown: string;
  substitutions: Array<{
    name: string;
    applicable_context: string;
    ratio_hint: string;
    flavor_impact: string;
  }>;
  citations: CitationItem[];
}

export interface ScienceArticleSummary {
  id: number;
  title: string;
  library_type: string;
  one_line_conclusion: string;
  safety_level: string;
  review_status: string;
  reviewed_by: string | null;
  view_count: number;
}

export interface ScienceArticleDetail extends ScienceArticleSummary {
  comparison_media: Array<Record<string, unknown>>;
  scientific_principle: string;
  correct_method: string;
  exceptions_and_limits: string | null;
  related_ingredients: Array<{ id: number; name: string }>;
  related_recipes: Array<{ recipe_id: number; title: string; cook_time_min: number }>;
  source_reference: string | null;
  reviewed_at: string | null;
}

export interface FormulaItemRow {
  name: string;
  ratio_per_base: number;
  unit: string;
  spoon_hint?: string;
}

export interface SeasoningFormula {
  id: number;
  formula_code: string;
  title: string;
  category: string;
  base_weight_g: number;
  items_json: FormulaItemRow[];
  usage_tips: string | null;
}

export interface SubstitutionItem {
  id: number;
  original_ingredient_id: number;
  original_name: string;
  substitute_ingredient_id: number | null;
  substitute_name: string;
  applicable_context: string;
  ratio_hint: string;
  flavor_impact: string;
}

export interface FavoriteItem {
  id: number;
  target_type: "recipe" | "science_article" | "meal_plan";
  target_id: number;
  title: string | null;
  created_at: string;
}

export interface FeedbackItem {
  id: number;
  meal_plan_id: number | null;
  recipe_id: number | null;
  rating_tag: string;
  actual_minutes: number | null;
  note: string | null;
  created_at: string;
}

export function suggestIngredients(q = "", category = "", limit = 30) {
  const params: string[] = [`limit=${limit}`];
  if (q) params.push(`q=${encodeURIComponent(q)}`);
  if (category) params.push(`category=${encodeURIComponent(category)}`);
  return request<{ items: IngredientSuggestItem[]; quick_pills: IngredientSuggestItem[] }>({
    url: `/ingredients/suggest?${params.join("&")}`,
  });
}

export function getIngredientDetail(ingredientId: number) {
  return request<IngredientDetail>({
    url: `/ingredients/${ingredientId}`,
  });
}

export function recommendByIngredients(payload: {
  ingredient_ids: number[];
  servings: number;
  max_minutes: number | null;
  stove_count: number;
  assume_common_pantry: boolean;
  extra_exclude_allergens?: string[];
  use_rule_only?: boolean;
}) {
  return request<RecommendByIngredientsResponse>({
    url: "/meals/recommend-by-ingredients",
    method: "POST",
    data: payload as unknown as Record<string, unknown>,
    timeout: AI_REQUEST_TIMEOUT_MS,
  });
}

export function generateCookingSchedule(
  planId: number,
  payload: {
    plan_key: string;
    recipe_ids: number[];
    appliances: {
      stove_count: number;
      has_rice_cooker: boolean;
      cook_rice: boolean;
    };
  }
) {
  return request<CookingScheduleResponse>({
    url: `/meals/${planId}/cooking-schedule`,
    method: "POST",
    data: payload as unknown as Record<string, unknown>,
    timeout: AI_REQUEST_TIMEOUT_MS,
  });
}

export function recommendByScene(payload: {
  scene_code: string;
  servings: number;
  exclude_ingredient_ids?: number[];
  replace_recipe_id?: number | null;
  current_recipe_ids?: number[];
}) {
  return request<RecommendBySceneResponse>({
    url: "/meals/recommend-by-scene",
    method: "POST",
    data: payload as unknown as Record<string, unknown>,
  });
}

export function getRecipeDetail(recipeId: number, servings?: number) {
  const qs = servings ? `?servings=${servings}` : "";
  return request<RecipeDetail>({
    url: `/recipes/${recipeId}${qs}`,
  });
}

export function askRecipe(
  recipeId: number,
  payload: {
    action: "why_pairing" | "missing_ingredient" | "how_better";
    missing_ingredient_id?: number | null;
    user_question?: string | null;
  }
) {
  return request<RecipeAskResponse>({
    url: `/recipes/${recipeId}/ask`,
    method: "POST",
    data: payload as unknown as Record<string, unknown>,
    timeout: AI_REQUEST_TIMEOUT_MS,
  });
}

export function listScienceArticles(libraryType = "", page = 1, pageSize = 50) {
  const params = [`page=${page}`, `page_size=${pageSize}`];
  if (libraryType) params.push(`library_type=${encodeURIComponent(libraryType)}`);
  return request<{ total: number; page: number; page_size: number; items: ScienceArticleSummary[] }>({
    url: `/science/articles?${params.join("&")}`,
  });
}

export function getScienceArticleDetail(articleId: number) {
  return request<ScienceArticleDetail>({
    url: `/science/articles/${articleId}`,
  });
}

export function askScienceArticle(articleId: number, question: string) {
  return request<{
    source: string;
    quota_deducted: boolean;
    answer_markdown: string;
    citations: CitationItem[];
  }>({
    url: `/science/articles/${articleId}/ask`,
    method: "POST",
    data: { question },
    timeout: AI_REQUEST_TIMEOUT_MS,
  });
}

export function listFormulas(category = "") {
  const qs = category ? `?category=${encodeURIComponent(category)}` : "";
  return request<{ items: SeasoningFormula[] }>({
    url: `/tools/formulas${qs}`,
  });
}

export function searchSubstitutions(q = "", ingredientId?: number) {
  const params: string[] = [];
  if (ingredientId) params.push(`ingredient_id=${ingredientId}`);
  if (q) params.push(`q=${encodeURIComponent(q)}`);
  const qs = params.length ? `?${params.join("&")}` : "";
  return request<{ items: SubstitutionItem[] }>({
    url: `/tools/substitutions${qs}`,
  });
}

export function listFavorites() {
  return request<{ items: FavoriteItem[] }>({ url: "/favorites" });
}

export function addFavorite(target_type: "recipe" | "science_article" | "meal_plan", target_id: number) {
  return request<{ id: number; target_type: string; target_id: number; favorited: boolean }>({
    url: "/favorites",
    method: "POST",
    data: { target_type, target_id },
  });
}

export function removeFavorite(target_type: "recipe" | "science_article" | "meal_plan", target_id: number) {
  return request<{ target_type: string; target_id: number; favorited: boolean }>({
    url: "/favorites",
    method: "DELETE",
    data: { target_type, target_id },
  });
}

export function listFeedbacks() {
  return request<{ items: FeedbackItem[] }>({ url: "/feedbacks" });
}

export function submitFeedback(payload: {
  meal_plan_id?: number | null;
  recipe_id?: number | null;
  rating_tag: string;
  actual_minutes?: number | null;
  note?: string | null;
}) {
  return request<FeedbackItem>({
    url: "/feedbacks",
    method: "POST",
    data: payload as unknown as Record<string, unknown>,
  });
}

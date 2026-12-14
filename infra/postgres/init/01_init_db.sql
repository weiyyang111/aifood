-- ============================================================
-- 「食知方」PostgreSQL 16 + pgvector + pg_trgm 初始化 DDL
-- 与 backend/app/scripts/init_db.sql 保持一致，供 Docker Compose 自动初始化
-- ============================================================

-- 0. 启用核心扩展
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ============================================================
-- 1. 用户、家庭与配额域（含 Phase 2/3 预留）
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    id                   BIGSERIAL PRIMARY KEY,
    wx_openid            VARCHAR(64) NOT NULL UNIQUE,
    wx_unionid           VARCHAR(64),
    nickname             VARCHAR(64) NOT NULL DEFAULT '厨房新朋友',
    avatar_url           TEXT,
    membership_tier      VARCHAR(16) NOT NULL DEFAULT 'free'
                         CHECK (membership_tier IN ('free', 'pro', 'family')),
    membership_expire_at TIMESTAMPTZ,
    default_servings     SMALLINT NOT NULL DEFAULT 2 CHECK (default_servings BETWEEN 1 AND 12),
    default_stove_count  SMALLINT NOT NULL DEFAULT 2 CHECK (default_stove_count IN (1, 2)),
    has_rice_cooker      BOOLEAN NOT NULL DEFAULT TRUE,
    allergen_tags        TEXT[] NOT NULL DEFAULT '{}',
    disliked_ingredients BIGINT[] NOT NULL DEFAULT '{}',
    status               SMALLINT NOT NULL DEFAULT 1,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS families (
    id                  BIGSERIAL PRIMARY KEY,
    owner_user_id       BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_name         VARCHAR(64) NOT NULL DEFAULT '我的家庭厨房',
    city_code           VARCHAR(32),
    monthly_budget_yuan INTEGER CHECK (monthly_budget_yuan IS NULL OR monthly_budget_yuan > 0),
    cooking_skill_level VARCHAR(16) NOT NULL DEFAULT 'beginner'
                        CHECK (cooking_skill_level IN ('beginner', 'home_cook', 'advanced')),
    kitchen_appliances  JSONB NOT NULL DEFAULT '{"stove_count": 2, "rice_cooker": true, "microwave": false, "oven": false}'::jsonb,
    pantry_seasonings   TEXT[] NOT NULL DEFAULT '{"盐","生抽","食用油","葱","姜","蒜"}',
    diet_mode           VARCHAR(32) NOT NULL DEFAULT 'daily_family',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS family_members (
    id                 BIGSERIAL PRIMARY KEY,
    family_id          BIGINT NOT NULL REFERENCES families(id) ON DELETE CASCADE,
    relation_label     VARCHAR(32) NOT NULL,
    age_group          VARCHAR(16) CHECK (age_group IN ('child', 'teen', 'adult', 'elder')),
    is_minor           BOOLEAN NOT NULL DEFAULT FALSE,
    spice_tolerance    VARCHAR(16) NOT NULL DEFAULT 'mild' CHECK (spice_tolerance IN ('none', 'mild', 'medium', 'hot')),
    texture_preference VARCHAR(16) NOT NULL DEFAULT 'normal' CHECK (texture_preference IN ('normal', 'soft', 'crispy')),
    allergen_tags      TEXT[] NOT NULL DEFAULT '{}',
    disliked_foods     TEXT[] NOT NULL DEFAULT '{}',
    favorite_foods     TEXT[] NOT NULL DEFAULT '{}',
    diet_goal          VARCHAR(64),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_family_members_family ON family_members(family_id);

CREATE TABLE IF NOT EXISTS user_quota_logs (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    quota_type         VARCHAR(32) NOT NULL
                       CHECK (quota_type IN ('ai_meal_recommend', 'cooking_schedule', 'rag_ask', 'photo_recognize')),
    used_date          DATE NOT NULL DEFAULT CURRENT_DATE,
    tokens_input       INTEGER NOT NULL DEFAULT 0,
    tokens_output      INTEGER NOT NULL DEFAULT 0,
    estimated_cost_fen NUMERIC(10,4) NOT NULL DEFAULT 0,
    is_degraded        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_quota_user_type_date
    ON user_quota_logs(user_id, quota_type, used_date) WHERE is_degraded = FALSE;

-- ============================================================
-- 2. 八大知识库核心域
-- ============================================================

CREATE TABLE IF NOT EXISTS ingredients (
    id                  BIGSERIAL PRIMARY KEY,
    name                VARCHAR(64) NOT NULL UNIQUE,
    aliases             TEXT[] NOT NULL DEFAULT '{}',
    pinyin_abbr         VARCHAR(32),
    category            VARCHAR(32) NOT NULL
                        CHECK (category IN ('vegetable','meat','seafood','egg_dairy','soy','mushroom','staple','seasoning','fruit')),
    is_common_pantry    BOOLEAN NOT NULL DEFAULT FALSE,
    is_quick_pill       BOOLEAN NOT NULL DEFAULT FALSE,
    allergen_tag        VARCHAR(32),
    avg_price_per_500g  NUMERIC(8,2),
    characteristics     TEXT,
    selection_tips      TEXT,
    storage_guide       JSONB NOT NULL DEFAULT '{}'::jsonb,
    prep_guide          TEXT,
    cooking_science     TEXT,
    common_pitfalls     TEXT,
    safety_notes        TEXT,
    evidence_sources    JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommended_methods TEXT[] NOT NULL DEFAULT '{}',
    image_url           TEXT,
    review_status       VARCHAR(16) NOT NULL DEFAULT 'draft' CHECK (review_status IN ('draft', 'approved', 'archived')),
    reviewed_by         VARCHAR(64),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ingredients_name_trgm ON ingredients USING GIN (name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_ingredients_aliases ON ingredients USING GIN (aliases);
CREATE INDEX IF NOT EXISTS idx_ingredients_category_status ON ingredients(category, review_status);

CREATE TABLE IF NOT EXISTS recipes (
    id                  BIGSERIAL PRIMARY KEY,
    title               VARCHAR(100) NOT NULL UNIQUE,
    subtitle            VARCHAR(160),
    cuisine_type        VARCHAR(32) DEFAULT '家常菜',
    dish_role           VARCHAR(16) NOT NULL DEFAULT 'main'
                        CHECK (dish_role IN ('meat_main', 'veg_side', 'soup', 'staple', 'cold_dish')),
    base_servings       SMALLINT NOT NULL DEFAULT 2 CHECK (base_servings BETWEEN 1 AND 8),
    prep_time_min       SMALLINT NOT NULL DEFAULT 10,
    cook_time_min       SMALLINT NOT NULL DEFAULT 15,
    total_time_min      SMALLINT GENERATED ALWAYS AS (prep_time_min + cook_time_min) STORED,
    difficulty          SMALLINT NOT NULL DEFAULT 1 CHECK (difficulty BETWEEN 1 AND 5),
    estimated_cost_yuan NUMERIC(8,2) DEFAULT 15.00,
    spice_level         SMALLINT NOT NULL DEFAULT 0 CHECK (spice_level BETWEEN 0 AND 3),
    taste_tags          TEXT[] NOT NULL DEFAULT '{}',
    scene_tags          TEXT[] NOT NULL DEFAULT '{}',
    required_appliances TEXT[] NOT NULL DEFAULT '{"stove"}',
    allergen_tags       TEXT[] NOT NULL DEFAULT '{}',
    steps_json          JSONB NOT NULL,
    seasoning_summary   TEXT,
    success_keys        TEXT[] NOT NULL DEFAULT '{}',
    pitfalls            TEXT[] NOT NULL DEFAULT '{}',
    pairing_explanation TEXT,
    family_adapt_tips   JSONB DEFAULT '{}'::jsonb,
    cover_image_url     TEXT,
    review_status       VARCHAR(16) NOT NULL DEFAULT 'draft' CHECK (review_status IN ('draft', 'approved', 'archived')),
    reviewed_by         VARCHAR(64),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_recipes_approved ON recipes(review_status, total_time_min, dish_role);
CREATE INDEX IF NOT EXISTS idx_recipes_allergens ON recipes USING GIN (allergen_tags);
CREATE INDEX IF NOT EXISTS idx_recipes_scenes ON recipes USING GIN (scene_tags);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
    id            BIGSERIAL PRIMARY KEY,
    recipe_id     BIGINT NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    ingredient_id BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE RESTRICT,
    role          VARCHAR(16) NOT NULL CHECK (role IN ('main', 'sub', 'seasoning')),
    amount_value  NUMERIC(8,2),
    amount_unit   VARCHAR(16),
    amount_text   VARCHAR(32) NOT NULL,
    is_optional   BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (recipe_id, ingredient_id, role)
);
CREATE INDEX IF NOT EXISTS idx_ri_ingredient ON recipe_ingredients(ingredient_id, role, recipe_id);

CREATE TABLE IF NOT EXISTS ingredient_pairings (
    id               BIGSERIAL PRIMARY KEY,
    ingredient_a_id  BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    ingredient_b_id  BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    pairing_score    SMALLINT NOT NULL DEFAULT 80 CHECK (pairing_score BETWEEN 1 AND 100),
    synergy_type     VARCHAR(32) NOT NULL DEFAULT 'flavor'
                     CHECK (synergy_type IN ('flavor', 'texture', 'nutrition', 'color', 'caution')),
    reason_summary   TEXT NOT NULL,
    science_basis    TEXT,
    suitable_methods TEXT[] NOT NULL DEFAULT '{}',
    review_status    VARCHAR(16) NOT NULL DEFAULT 'approved',
    CHECK (ingredient_a_id < ingredient_b_id),
    UNIQUE (ingredient_a_id, ingredient_b_id)
);
CREATE INDEX IF NOT EXISTS idx_pairings_a ON ingredient_pairings(ingredient_a_id);
CREATE INDEX IF NOT EXISTS idx_pairings_b ON ingredient_pairings(ingredient_b_id);

CREATE TABLE IF NOT EXISTS ingredient_substitutions (
    id                       BIGSERIAL PRIMARY KEY,
    original_ingredient_id   BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    substitute_ingredient_id BIGINT REFERENCES ingredients(id) ON DELETE SET NULL,
    substitute_name_fallback VARCHAR(64),
    applicable_context       VARCHAR(64) NOT NULL DEFAULT '通用',
    ratio_hint               VARCHAR(64) NOT NULL,
    flavor_impact            TEXT NOT NULL,
    review_status            VARCHAR(16) NOT NULL DEFAULT 'approved',
    created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_subs_orig ON ingredient_substitutions(original_ingredient_id);

CREATE TABLE IF NOT EXISTS science_articles (
    id                     BIGSERIAL PRIMARY KEY,
    title                  VARCHAR(120) NOT NULL,
    library_type           VARCHAR(24) NOT NULL
                           CHECK (library_type IN ('cooking_science', 'pairing_science', 'ingredient_science', 'kitchen_myth', 'storage_safety', 'kitchen_lab')),
    one_line_conclusion    VARCHAR(200) NOT NULL,
    comparison_media       JSONB DEFAULT '[]'::jsonb,
    scientific_principle   TEXT NOT NULL,
    correct_method         TEXT NOT NULL,
    exceptions_and_limits  TEXT,
    related_ingredient_ids BIGINT[] NOT NULL DEFAULT '{}',
    related_recipe_ids     BIGINT[] NOT NULL DEFAULT '{}',
    source_reference       VARCHAR(200),
    safety_level           VARCHAR(16) NOT NULL DEFAULT 'normal' CHECK (safety_level IN ('normal', 'food_safety_critical')),
    review_status          VARCHAR(16) NOT NULL DEFAULT 'draft' CHECK (review_status IN ('draft', 'approved', 'archived')),
    reviewed_by            VARCHAR(64),
    reviewed_at            TIMESTAMPTZ,
    view_count             INTEGER NOT NULL DEFAULT 0,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_science_type_status ON science_articles(library_type, review_status);

CREATE TABLE IF NOT EXISTS seasoning_formulas (
    id            BIGSERIAL PRIMARY KEY,
    formula_code  VARCHAR(32) NOT NULL UNIQUE,
    title         VARCHAR(64) NOT NULL,
    category      VARCHAR(24) NOT NULL CHECK (category IN ('sauce', 'marinade', 'steamed_egg')),
    base_weight_g INTEGER NOT NULL DEFAULT 250,
    items_json    JSONB NOT NULL,
    usage_tips    TEXT,
    review_status VARCHAR(16) NOT NULL DEFAULT 'approved'
);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id            BIGSERIAL PRIMARY KEY,
    source_type   VARCHAR(24) NOT NULL
                  CHECK (source_type IN ('ingredient', 'recipe', 'science_article', 'pairing', 'food_safety')),
    source_id     BIGINT NOT NULL,
    title         VARCHAR(160) NOT NULL,
    chunk_text    TEXT NOT NULL,
    metadata      JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding     vector(1024) NOT NULL,
    search_tsv    tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(title,'') || ' ' || chunk_text)) STORED,
    review_status VARCHAR(16) NOT NULL DEFAULT 'approved',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kc_embedding_hnsw
    ON knowledge_chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX IF NOT EXISTS idx_kc_tsv ON knowledge_chunks USING GIN (search_tsv);
CREATE INDEX IF NOT EXISTS idx_kc_source ON knowledge_chunks(source_type, source_id);

-- ============================================================
-- 3. 业务方案、做饭顺序、反馈与二三期预留域
-- ============================================================

CREATE TABLE IF NOT EXISTS meal_plans (
    id                   BIGSERIAL PRIMARY KEY,
    user_id              BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_entry         VARCHAR(24) NOT NULL CHECK (source_entry IN ('have_ingredients', 'today_what', 'weekly_plan')),
    input_ingredient_ids BIGINT[] NOT NULL DEFAULT '{}',
    constraints_json     JSONB NOT NULL DEFAULT '{}'::jsonb,
    plans_payload        JSONB NOT NULL,
    is_degraded          BOOLEAN NOT NULL DEFAULT FALSE,
    ai_trace_id          VARCHAR(64),
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_meal_plans_user ON meal_plans(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS cooking_schedules (
    id               BIGSERIAL PRIMARY KEY,
    user_id          BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    meal_plan_id     BIGINT REFERENCES meal_plans(id) ON DELETE SET NULL,
    recipe_ids       BIGINT[] NOT NULL,
    appliance_config JSONB NOT NULL,
    serial_minutes   SMALLINT NOT NULL,
    parallel_minutes SMALLINT NOT NULL,
    timeline_steps   JSONB NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_schedules_user ON cooking_schedules(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS user_favorites (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_type VARCHAR(24) NOT NULL CHECK (target_type IN ('recipe', 'science_article', 'meal_plan')),
    target_id   BIGINT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, target_type, target_id)
);

CREATE TABLE IF NOT EXISTS cooking_feedbacks (
    id             BIGSERIAL PRIMARY KEY,
    user_id        BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_id      BIGINT REFERENCES families(id) ON DELETE SET NULL,
    meal_plan_id   BIGINT REFERENCES meal_plans(id) ON DELETE SET NULL,
    recipe_id      BIGINT REFERENCES recipes(id) ON DELETE SET NULL,
    rating_tag     VARCHAR(24) NOT NULL
                   CHECK (rating_tag IN ('loved', 'okay', 'disliked', 'too_complex', 'too_expensive', 'too_slow', 'make_again')),
    actual_minutes SMALLINT,
    note           VARCHAR(240),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_feedback_user ON cooking_feedbacks(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS fridge_items (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_id           BIGINT REFERENCES families(id) ON DELETE SET NULL,
    ingredient_id       BIGINT REFERENCES ingredients(id) ON DELETE SET NULL,
    custom_name         VARCHAR(64) NOT NULL,
    quantity_level      VARCHAR(16) NOT NULL DEFAULT 'normal' CHECK (quantity_level IN ('little', 'normal', 'plenty')),
    quantity_text       VARCHAR(32),
    storage_zone        VARCHAR(16) NOT NULL DEFAULT 'fridge' CHECK (storage_zone IN ('fridge', 'freezer', 'room')),
    added_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    estimated_expire_at TIMESTAMPTZ,
    status              VARCHAR(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'consumed', 'discarded'))
);
CREATE INDEX IF NOT EXISTS idx_fridge_user_active ON fridge_items(user_id, status) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS analytics_events (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT REFERENCES users(id) ON DELETE SET NULL,
    session_id  VARCHAR(64) NOT NULL,
    event_name  VARCHAR(48) NOT NULL,
    event_props JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_analytics_name_time ON analytics_events(event_name, created_at DESC);

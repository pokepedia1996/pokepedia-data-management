-- Pokemon TCG Database Schema
-- Merges data from asiapokemon (Indonesian) and bulbapedia (English)

BEGIN;

-- Drop existing tables (safe re-run / migration reset)
DROP TABLE IF EXISTS cards CASCADE;
DROP TABLE IF EXISTS expansions CASCADE;

-- Expansions: each booster pack / starter deck
CREATE TABLE expansions (
    id SERIAL PRIMARY KEY,
    code VARCHAR(20) UNIQUE NOT NULL,
    name_id VARCHAR(200),
    name_en VARCHAR(200),
    product_type VARCHAR(50),
    total_cards INT,
    released_at DATE,
    series VARCHAR(50),
    pack_image_url TEXT,
    set_symbol_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Cards: unified card data from both sources
-- Common columns apply to all categories (Pokemon, Trainer, Energy).
-- Category-specific fields live in `details` JSONB to avoid sparse NULLs:
--   Pokemon: {hp, card_type, evolution_stage, evolves_from, weakness,
--             resistance, retreat_cost, pokedex, attacks}
--   Trainer: {trainer_subtype}
--   Energy:  {}
CREATE TABLE cards (
    id SERIAL PRIMARY KEY,
    category VARCHAR(20) NOT NULL,
    name_id VARCHAR(200),
    name_en VARCHAR(200),
    expansion_code VARCHAR(20) NOT NULL REFERENCES expansions(code),
    collector_number VARCHAR(100) NOT NULL,
    regulation_mark VARCHAR(10),
    rarity VARCHAR(50),
    illustrator VARCHAR(100),
    image_url VARCHAR(500),
    details JSONB DEFAULT '{}'::JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (expansion_code, collector_number)
);

-- Indexes
CREATE INDEX idx_cards_category ON cards(category);
CREATE INDEX idx_cards_rarity ON cards(rarity);
CREATE INDEX idx_cards_regulation_mark ON cards(regulation_mark);
CREATE INDEX idx_cards_expansion_code ON cards(expansion_code);
CREATE INDEX idx_cards_details ON cards USING GIN (details);

COMMIT;

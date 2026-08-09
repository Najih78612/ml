-- Creates the img_classifier schema.
--
-- Run once before `alembic upgrade head`:
--   mysql -u root -p < scripts/create_schema.sql
--
-- Table definitions are NOT here. Constitution governance requires schema changes
-- to ship as ordered, re-runnable Alembic migrations (backend/migrations/versions),
-- not as hand-applied SQL. This file only creates the empty database.

CREATE DATABASE IF NOT EXISTS img_classifier
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

-- One-time database setup. Run this as a MySQL account that already works
-- (typically root, from a shell where you know the password):
--
--   mysql -u root -p < scripts/setup_database.sql
--
-- It does two things:
--   1. creates the img_classifier schema
--   2. creates a dedicated application user limited to that schema
--
-- Using a scoped application user rather than root means the credential stored
-- in .env cannot drop unrelated databases if it ever leaks. Constitution
-- Principle V keeps that credential out of version control.
--
-- CHANGE THE PASSWORD BELOW before running, then tell Claude what you chose so
-- it can be written into .env.

CREATE DATABASE IF NOT EXISTS img_classifier
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

CREATE USER IF NOT EXISTS 'imgclf'@'localhost'
  IDENTIFIED BY 'change_this_password';

ALTER USER 'imgclf'@'localhost'
  IDENTIFIED BY 'change_this_password';

-- Scoped to this schema only -- no access to any other database on the server.
GRANT ALL PRIVILEGES ON img_classifier.* TO 'imgclf'@'localhost';

FLUSH PRIVILEGES;

SELECT 'img_classifier schema and imgclf user are ready' AS status;

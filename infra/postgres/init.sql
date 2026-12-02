-- YADUNEX database bootstrap (run once per cluster as a superuser).
-- yadunex_owner: owns tables, runs migrations. yadunex_app: runtime role, NOT owner, NO BYPASSRLS.
-- Passwords here are for local development / CI only; production uses secrets-manager credentials.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'yadunex_owner') THEN
    CREATE ROLE yadunex_owner LOGIN CREATEDB PASSWORD 'yadunex_owner_dev';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'yadunex_app') THEN
    CREATE ROLE yadunex_app LOGIN NOBYPASSRLS PASSWORD 'yadunex_app_dev';
  END IF;
END $$;

SELECT 'CREATE DATABASE yadunex OWNER yadunex_owner'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'yadunex')\gexec

\connect yadunex
SET ROLE yadunex_owner;
GRANT USAGE ON SCHEMA public TO yadunex_app;
ALTER DEFAULT PRIVILEGES FOR ROLE yadunex_owner IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO yadunex_app;
ALTER DEFAULT PRIVILEGES FOR ROLE yadunex_owner IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO yadunex_app;

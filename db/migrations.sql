-- Which migrations the database has, by the version each came with. Included by
-- db/build_schema.sql, and run by install/migrate.sh before anything else, with
-- the app role's name as the psql variable app_user. It leaves what is there as
-- it is, so it can run any number of times.
--
-- A migration is a file in db/migrations/, named by its version, such as
-- 0.0.2.sql. A new database is built with all of them recorded, being part of
-- its schema already.

CREATE TABLE IF NOT EXISTS migrations (
  version text PRIMARY KEY,
  applied_at timestamptz NOT NULL DEFAULT now()
);

-- The versions whose migrations the database has.
CREATE OR REPLACE FUNCTION applied_migrations() RETURNS TABLE (version text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT m.version FROM migrations m
$$;
REVOKE ALL ON FUNCTION applied_migrations() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION applied_migrations() TO :"app_user";

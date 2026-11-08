\set ON_ERROR_STOP on

SELECT format(
  'CREATE ROLE verba_app LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS',
  :'app_pw'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'verba_app')
\gexec

SELECT format('GRANT CONNECT ON DATABASE %I TO verba_app', current_database())
\gexec

GRANT USAGE ON SCHEMA public TO verba_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO verba_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO verba_app;

ALTER DEFAULT PRIVILEGES FOR ROLE current_user IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO verba_app;
ALTER DEFAULT PRIVILEGES FOR ROLE current_user IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO verba_app;

SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls
FROM pg_roles WHERE rolname = 'verba_app';

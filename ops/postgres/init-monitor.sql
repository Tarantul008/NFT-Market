CREATE USER monitor WITH PASSWORD 'monitor_lab';
GRANT pg_monitor TO monitor;
-- Tables are created by the DB owner when the API/worker starts.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO monitor;

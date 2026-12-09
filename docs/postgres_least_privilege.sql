-- Optional PostgreSQL least-privilege hardening for production deployments.
-- Run as a PostgreSQL superuser / database owner after running Alembic migrations.
-- Replace '<STRONG_PASSWORD>' with a strong random password before executing.

CREATE ROLE trustvault_app WITH LOGIN PASSWORD '<STRONG_PASSWORD>';

GRANT USAGE ON SCHEMA public TO trustvault_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON users, documents, document_shares, sessions TO trustvault_app;

-- Append-only permissions on audit_logs: INSERT and SELECT only (never UPDATE or DELETE)
GRANT SELECT, INSERT ON audit_logs TO trustvault_app;
GRANT USAGE, SELECT ON SEQUENCE audit_logs_id_seq TO trustvault_app;
REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM trustvault_app;

-- After python -m engwatch.init_db, as owner of a dedicated EngWatch database.
-- Provision login/password externally; service role must NOT inherit the owner.
-- Substitute your non-owner runtime role for engwatch_app if necessary.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO engwatch_app;
GRANT SELECT, INSERT ON TABLE audit_log TO engwatch_app;
REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_log FROM engwatch_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE previews, delivery_locks,
    cached_verdicts, user_prefs, release_map TO engwatch_app;
GRANT USAGE, SELECT ON SEQUENCE audit_log_id_seq TO engwatch_app;
-- Do not grant ownership, DDL, BYPASSRLS, superuser or role administration.

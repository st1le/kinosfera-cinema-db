DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'cinema_app') THEN
        CREATE ROLE cinema_app LOGIN PASSWORD 'change_me_app_pass';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'cinema_analyst') THEN
        CREATE ROLE cinema_analyst LOGIN PASSWORD 'change_me_analyst_pass';
    END IF;
END
$$;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO cinema_app, cinema_analyst;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cinema_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO cinema_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO cinema_app;

GRANT SELECT ON ALL TABLES IN SCHEMA public TO cinema_analyst;
GRANT SELECT ON mv_cinema_daily_analytics TO cinema_analyst;
GRANT EXECUTE ON FUNCTION fn_distributor_settlement(DATE, DATE) TO cinema_analyst;

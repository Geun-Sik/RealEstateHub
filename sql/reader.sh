#!/bin/sh
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=reader_password="$ESTATE_READ_PASSWORD" <<'SQL'
CREATE ROLE estate_reader LOGIN PASSWORD :'reader_password';
GRANT CONNECT ON DATABASE estate TO estate_reader;
GRANT USAGE ON SCHEMA audit,silver,mart TO estate_reader;
GRANT SELECT ON audit.partition,silver.region,mart.region_month TO estate_reader;
SQL

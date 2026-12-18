#!/usr/bin/env bash
# Local development only: one role + one primary database per service.
# Extra per-purpose datastores follow the same <service>_<purpose>_db naming
# and are owned by the same service role.
set -euo pipefail

SERVICES=(auth organization academic admission billing classroom learning media discovery notification)
GIS_DATABASES=(organization_db discovery_db)
PASSWORD="${SERVICE_DB_PASSWORD:?SERVICE_DB_PASSWORD is required}"

psql_admin() {
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" "$@"
}

for svc in "${SERVICES[@]}"; do
  role="${svc}_service"
  db="${svc}_db"
  # CREATEDB lets the service's test runner create test databases locally.
  psql_admin --dbname postgres <<SQL
CREATE ROLE ${role} LOGIN CREATEDB PASSWORD '${PASSWORD}';
CREATE DATABASE ${db} OWNER ${role};
REVOKE ALL ON DATABASE ${db} FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE ${db} TO ${role};
SQL
done

for db in "${GIS_DATABASES[@]}"; do
  psql_admin --dbname "$db" -c "CREATE EXTENSION IF NOT EXISTS postgis;"
done

# Test databases are cloned from template1; PostGIS must exist there for GIS services.
psql_admin --dbname template1 -c "CREATE EXTENSION IF NOT EXISTS postgis;"

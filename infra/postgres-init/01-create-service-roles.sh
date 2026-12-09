#!/bin/sh
set -eu

create_service_role() {
  role_name=$1
  role_password=$2
  schema_name=$3

  if [ -z "$role_name" ] || [ -z "$role_password" ]; then
    echo "Missing database credentials for schema $schema_name" >&2
    exit 1
  fi

  psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=service_role="$role_name" \
    --set=service_password="$role_password" \
    --set=service_schema="$schema_name" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'service_role', :'service_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'service_role')
\gexec

SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', :'service_role', :'service_password')
\gexec

SELECT format('CREATE SCHEMA IF NOT EXISTS %I AUTHORIZATION %I', :'service_schema', :'service_role')
\gexec
SQL
}

create_service_role "$AUTH_DB_USER" "$AUTH_DB_PASSWORD" auth_service
create_service_role "$TRIP_DB_USER" "$TRIP_DB_PASSWORD" trip_service
create_service_role "$BOOKING_DB_USER" "$BOOKING_DB_PASSWORD" booking_service
create_service_role "$MESSAGING_DB_USER" "$MESSAGING_DB_PASSWORD" messaging_service
create_service_role "$USER_DB_USER" "$USER_DB_PASSWORD" user_service

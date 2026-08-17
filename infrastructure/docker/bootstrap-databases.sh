#!/bin/sh

# Idempotent database/user bootstrap.
# PostgreSQL runs in the separate "postgres" Docker Compose service.

set -e

PGHOST="${PGHOST:-postgres}"
PGPORT="${PGPORT:-5432}"

SERVICES="auth:auth_user:auth_pass medicine:medicine_user:medicine_pass cart:cart_user:cart_pass inventory:inventory_user:inventory_pass order:order_user:order_pass prescription:prescription_user:prescription_pass payment:payment_user:payment_pass delivery:delivery_user:delivery_pass"

for entry in $SERVICES; do
  db=$(echo "$entry" | cut -d: -f1)_db
  user=$(echo "$entry" | cut -d: -f2)
  pass=$(echo "$entry" | cut -d: -f3)

  echo "Ensuring role '$user' exists..."

  psql \
    -h "$PGHOST" \
    -p "$PGPORT" \
    -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" <<-SQL
    DO \$\$
    BEGIN
      IF NOT EXISTS (
        SELECT FROM pg_catalog.pg_roles
        WHERE rolname = '$user'
      ) THEN
        CREATE USER $user WITH PASSWORD '$pass';
      END IF;
    END
    \$\$;
SQL

  echo "Ensuring database '$db' exists..."

  DB_EXISTS=$(psql \
    -h "$PGHOST" \
    -p "$PGPORT" \
    -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    -tAc "SELECT 1 FROM pg_database WHERE datname = '$db'")

  if [ "$DB_EXISTS" != "1" ]; then
    psql \
      -h "$PGHOST" \
      -p "$PGPORT" \
      -v ON_ERROR_STOP=1 \
      --username "$POSTGRES_USER" \
      --dbname "$POSTGRES_DB" \
      -c "CREATE DATABASE $db OWNER $user"
  else
    echo "Database '$db' already exists."
  fi
done

echo "Database bootstrap complete: all service databases/users present."
-- RDS Database Initialization Script
-- Run this ONCE after RDS instance is created to set up dual-database architecture
--
-- Connect to RDS with master credentials:
-- psql -h <RDS_ENDPOINT> -U dbadmin -d postgres
--
-- Then run: \i rds-init.sql

-- Create patient_data database (clinical records)
CREATE DATABASE patient_data
  WITH
  OWNER = dbadmin
  ENCODING = 'UTF8'
  LC_COLLATE = 'en_US.UTF-8'
  LC_CTYPE = 'en_US.UTF-8'
  TEMPLATE = template0;

COMMENT ON DATABASE patient_data IS 'Clinical patient records and healthcare data';

-- Create user_data database (application users, auth, chat history)
CREATE DATABASE user_data
  WITH
  OWNER = dbadmin
  ENCODING = 'UTF8'
  LC_COLLATE = 'en_US.UTF-8'
  LC_CTYPE = 'en_US.UTF-8'
  TEMPLATE = template0;

COMMENT ON DATABASE user_data IS 'Application user accounts, authentication, and chat history';

-- Grant connection privileges
GRANT CONNECT ON DATABASE patient_data TO dbadmin;
GRANT CONNECT ON DATABASE user_data TO dbadmin;

\echo 'Databases created successfully!'
\echo 'Next steps:'
\echo '1. Connect to patient_data: \c patient_data'
\echo '2. Run schema scripts: infra/docker/init/01-schema-patients.sql'
\echo '3. Run seed data: infra/docker/init/02-seed-patients.sql'
\echo '4. Connect to user_data: \c user_data'
\echo '5. Run schema script: infra/docker/init/03-schema-users.sql'

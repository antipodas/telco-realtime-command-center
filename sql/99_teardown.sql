-- Drops the demo schema (and all managed tables/volumes within it). Destructive.
DROP SCHEMA IF EXISTS ${catalog}.${schema} CASCADE;

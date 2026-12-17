-- Exercice 2 : suivi des paiements des e-services
-- Creation des schemas PostgreSQL

BEGIN;

CREATE SCHEMA IF NOT EXISTS staging;

CREATE SCHEMA IF NOT EXISTS core;

CREATE SCHEMA IF NOT EXISTS quarantaine;

CREATE SCHEMA IF NOT EXISTS analytics;

COMMIT;
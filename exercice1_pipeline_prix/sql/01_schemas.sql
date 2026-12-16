-- Stockage des données brutes
CREATE SCHEMA IF NOT EXISTS staging;

-- Stockage des données validées
CREATE SCHEMA IF NOT EXISTS core;

-- Stockage des données rejetées
CREATE SCHEMA IF NOT EXISTS quarantaine;
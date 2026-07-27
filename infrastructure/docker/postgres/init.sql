-- ShopWave PostgreSQL initialization script
-- Creates a separate schema (logical DB) per microservice

CREATE DATABASE shopwave_auth;
CREATE DATABASE shopwave_users;
CREATE DATABASE shopwave_products;
CREATE DATABASE shopwave_orders;
CREATE DATABASE shopwave_payments;
CREATE DATABASE shopwave_notifications;

-- Grant all privileges to the shopwave user
GRANT ALL PRIVILEGES ON DATABASE shopwave_auth TO shopwave;
GRANT ALL PRIVILEGES ON DATABASE shopwave_users TO shopwave;
GRANT ALL PRIVILEGES ON DATABASE shopwave_products TO shopwave;
GRANT ALL PRIVILEGES ON DATABASE shopwave_orders TO shopwave;
GRANT ALL PRIVILEGES ON DATABASE shopwave_payments TO shopwave;
GRANT ALL PRIVILEGES ON DATABASE shopwave_notifications TO shopwave;

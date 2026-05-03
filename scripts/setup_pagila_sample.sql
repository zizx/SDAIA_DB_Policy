\set ON_ERROR_STOP on

SELECT 'CREATE DATABASE pagila'
WHERE NOT EXISTS (
  SELECT 1 FROM pg_database WHERE datname = 'pagila'
)\gexec

\connect pagila

CREATE TABLE IF NOT EXISTS country (
  country_id integer PRIMARY KEY,
  country varchar(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS city (
  city_id integer PRIMARY KEY,
  city varchar(50) NOT NULL,
  country_id integer NOT NULL REFERENCES country(country_id)
);

CREATE TABLE IF NOT EXISTS address (
  address_id integer PRIMARY KEY,
  address varchar(100) NOT NULL,
  address2 varchar(100),
  district varchar(50) NOT NULL,
  city_id integer NOT NULL REFERENCES city(city_id),
  postal_code varchar(12),
  phone varchar(25) NOT NULL
);

CREATE TABLE IF NOT EXISTS store (
  store_id integer PRIMARY KEY,
  manager_staff_id integer,
  address_id integer REFERENCES address(address_id)
);

CREATE TABLE IF NOT EXISTS staff (
  staff_id integer PRIMARY KEY,
  first_name varchar(45) NOT NULL,
  last_name varchar(45) NOT NULL,
  address_id integer NOT NULL REFERENCES address(address_id),
  email varchar(80),
  store_id integer REFERENCES store(store_id),
  active boolean NOT NULL DEFAULT true,
  username varchar(16) NOT NULL,
  password_hash varchar(128),
  last_update timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customer (
  customer_id integer PRIMARY KEY,
  store_id integer NOT NULL REFERENCES store(store_id),
  first_name varchar(45) NOT NULL,
  last_name varchar(45) NOT NULL,
  email varchar(80),
  address_id integer NOT NULL REFERENCES address(address_id),
  activebool boolean NOT NULL DEFAULT true,
  create_date date NOT NULL,
  last_update timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS film (
  film_id integer PRIMARY KEY,
  title varchar(255) NOT NULL,
  description text,
  release_year integer,
  rental_rate numeric(4,2) NOT NULL,
  rating varchar(10)
);

CREATE TABLE IF NOT EXISTS inventory (
  inventory_id integer PRIMARY KEY,
  film_id integer NOT NULL REFERENCES film(film_id),
  store_id integer NOT NULL REFERENCES store(store_id)
);

CREATE TABLE IF NOT EXISTS rental (
  rental_id integer PRIMARY KEY,
  rental_date timestamp NOT NULL,
  inventory_id integer NOT NULL REFERENCES inventory(inventory_id),
  customer_id integer NOT NULL REFERENCES customer(customer_id),
  return_date timestamp,
  staff_id integer NOT NULL REFERENCES staff(staff_id)
);

CREATE TABLE IF NOT EXISTS payment (
  payment_id integer PRIMARY KEY,
  customer_id integer NOT NULL REFERENCES customer(customer_id),
  staff_id integer NOT NULL REFERENCES staff(staff_id),
  rental_id integer REFERENCES rental(rental_id),
  amount numeric(5,2) NOT NULL,
  payment_date timestamp NOT NULL
);

INSERT INTO country(country_id, country) VALUES
  (1, 'Saudi Arabia'),
  (2, 'United States'),
  (3, 'United Kingdom')
ON CONFLICT (country_id) DO NOTHING;

INSERT INTO city(city_id, city, country_id) VALUES
  (1, 'Riyadh', 1),
  (2, 'Jeddah', 1),
  (3, 'Seattle', 2),
  (4, 'London', 3)
ON CONFLICT (city_id) DO NOTHING;

INSERT INTO address(address_id, address, address2, district, city_id, postal_code, phone) VALUES
  (1, '742 King Fahd Road', NULL, 'Olaya', 1, '12212', '+966501234567'),
  (2, '18 Tahlia Street', 'Suite 4', 'Al Andalus', 2, '23326', '+966551111222'),
  (3, '507 20th Ave E', NULL, 'WA', 3, '98122', '(206) 555-0171'),
  (4, '221B Baker Street', NULL, 'Greater London', 4, 'NW1 6XE', '+44 20 7946 0958')
ON CONFLICT (address_id) DO NOTHING;

INSERT INTO store(store_id, manager_staff_id, address_id) VALUES
  (1, 1, 1),
  (2, 2, 3)
ON CONFLICT (store_id) DO NOTHING;

INSERT INTO staff(staff_id, first_name, last_name, address_id, email, store_id, active, username, password_hash) VALUES
  (1, 'Aisha', 'Alqahtani', 1, 'aisha.alqahtani@example.test', 1, true, 'aisha', 'hash-demo-1'),
  (2, 'Michael', 'Stone', 3, 'michael.stone@example.test', 2, true, 'mstone', 'hash-demo-2')
ON CONFLICT (staff_id) DO NOTHING;

INSERT INTO customer(customer_id, store_id, first_name, last_name, email, address_id, activebool, create_date) VALUES
  (1, 1, 'Noura', 'Alharbi', 'noura.alharbi@example.test', 2, true, '2024-01-08'),
  (2, 1, 'Omar', 'Khan', 'omar.khan@example.test', 1, true, '2024-01-12'),
  (3, 2, 'Emma', 'Wilson', 'emma.wilson@example.test', 4, true, '2024-02-01')
ON CONFLICT (customer_id) DO NOTHING;

INSERT INTO film(film_id, title, description, release_year, rental_rate, rating) VALUES
  (1, 'Desert Journey', 'A documentary about desert landscapes.', 2021, 2.99, 'PG'),
  (2, 'City Lights', 'A drama set in a busy city.', 2020, 3.99, 'PG-13'),
  (3, 'Archive Mystery', 'A thriller involving archived records.', 2019, 4.99, 'R')
ON CONFLICT (film_id) DO NOTHING;

INSERT INTO inventory(inventory_id, film_id, store_id) VALUES
  (1, 1, 1),
  (2, 2, 1),
  (3, 3, 2)
ON CONFLICT (inventory_id) DO NOTHING;

INSERT INTO rental(rental_id, rental_date, inventory_id, customer_id, return_date, staff_id) VALUES
  (1, '2025-01-10 10:30:00', 1, 1, '2025-01-12 14:00:00', 1),
  (2, '2025-01-11 16:45:00', 2, 2, NULL, 1),
  (3, '2025-01-12 09:15:00', 3, 3, '2025-01-15 11:20:00', 2)
ON CONFLICT (rental_id) DO NOTHING;

INSERT INTO payment(payment_id, customer_id, staff_id, rental_id, amount, payment_date) VALUES
  (1, 1, 1, 1, 2.99, '2025-01-10 10:35:00'),
  (2, 2, 1, 2, 3.99, '2025-01-11 16:50:00'),
  (3, 3, 2, 3, 4.99, '2025-01-12 09:20:00')
ON CONFLICT (payment_id) DO NOTHING;

-- =============================================================================
-- DDL-скрипт базы данных «Сеть кинотеатров» (КиноСфера)
-- СУБД: PostgreSQL 16 | Нормальная форма: 3НФ
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Служебные таблицы ролей и пользователей (Базовое задание 1)
CREATE TABLE roles (
    role_id     SERIAL PRIMARY KEY,
    role_code   VARCHAR(30) NOT NULL UNIQUE,
    role_name   VARCHAR(100) NOT NULL,
    description TEXT
);

CREATE TABLE users (
    user_id       SERIAL PRIMARY KEY,
    role_id       INTEGER NOT NULL REFERENCES roles(role_id) ON DELETE RESTRICT,
    email         VARCHAR(150) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name     VARCHAR(150) NOT NULL,
    phone         VARCHAR(25),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);

-- 2. Кинотеатры (филиалы сети)
CREATE TABLE cinemas (
    cinema_id   SERIAL PRIMARY KEY,
    name        VARCHAR(120) NOT NULL UNIQUE,
    city        VARCHAR(80) NOT NULL DEFAULT 'Белгород',
    address     VARCHAR(255) NOT NULL,
    phone       VARCHAR(25) NOT NULL,
    open_time   TIME NOT NULL DEFAULT '09:00',
    close_time  TIME NOT NULL DEFAULT '02:00',
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);

-- 3. Залы кинотеатров (1:N к cinemas)
CREATE TABLE halls (
    hall_id      SERIAL PRIMARY KEY,
    cinema_id    INTEGER NOT NULL REFERENCES cinemas(cinema_id) ON DELETE CASCADE,
    hall_number  SMALLINT NOT NULL CHECK (hall_number > 0),
    name         VARCHAR(80) NOT NULL,
    format_type  VARCHAR(20) NOT NULL CHECK (format_type IN ('2D', '3D', 'IMAX', 'VIP', 'Dolby Atmos')),
    capacity     INTEGER NOT NULL CHECK (capacity > 0),
    price_factor NUMERIC(4,2) NOT NULL DEFAULT 1.00 CHECK (price_factor >= 0.50 AND price_factor <= 3.00),
    UNIQUE (cinema_id, hall_number)
);

-- 4. Ценовые категории мест
CREATE TABLE seat_categories (
    category_id  SERIAL PRIMARY KEY,
    name         VARCHAR(50) NOT NULL UNIQUE,
    price_factor NUMERIC(4,2) NOT NULL CHECK (price_factor >= 0.50 AND price_factor <= 3.00),
    color_hex    CHAR(7) NOT NULL DEFAULT '#3B82F6'
);

-- 5. Ряды залов (1:N к halls)
CREATE TABLE hall_rows (
    row_id      SERIAL PRIMARY KEY,
    hall_id     INTEGER NOT NULL REFERENCES halls(hall_id) ON DELETE CASCADE,
    row_number  SMALLINT NOT NULL CHECK (row_number > 0),
    UNIQUE (hall_id, row_number)
);

-- 6. Места в рядах (1:N к hall_rows, N:1 к seat_categories)
CREATE TABLE seats (
    seat_id     SERIAL PRIMARY KEY,
    row_id      INTEGER NOT NULL REFERENCES hall_rows(row_id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES seat_categories(category_id) ON DELETE RESTRICT,
    seat_number SMALLINT NOT NULL CHECK (seat_number > 0),
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (row_id, seat_number)
);

-- 7. Возрастные рейтинги
CREATE TABLE age_ratings (
    rating_id   SERIAL PRIMARY KEY,
    code        VARCHAR(10) NOT NULL UNIQUE,
    min_age     SMALLINT NOT NULL CHECK (min_age >= 0 AND min_age <= 21),
    description VARCHAR(255) NOT NULL
);

-- 8. Жанры фильмов
CREATE TABLE genres (
    genre_id SERIAL PRIMARY KEY,
    name     VARCHAR(60) NOT NULL UNIQUE
);

-- 9. Фильмы
CREATE TABLE movies (
    movie_id         SERIAL PRIMARY KEY,
    rating_id        INTEGER NOT NULL REFERENCES age_ratings(rating_id) ON DELETE RESTRICT,
    title            VARCHAR(200) NOT NULL,
    original_title   VARCHAR(200),
    duration_minutes SMALLINT NOT NULL CHECK (duration_minutes BETWEEN 15 AND 400),
    release_year     SMALLINT NOT NULL CHECK (release_year BETWEEN 1900 AND 2100),
    country          VARCHAR(100) NOT NULL,
    director         VARCHAR(150) NOT NULL,
    synopsis         TEXT,
    poster_url       TEXT,
    imdb_rating      NUMERIC(3,1) CHECK (imdb_rating >= 0 AND imdb_rating <= 10),
    is_in_repertoire BOOLEAN NOT NULL DEFAULT TRUE
);

-- Связка M:N: Фильмы <-> Жанры
CREATE TABLE movie_genres (
    movie_id INTEGER NOT NULL REFERENCES movies(movie_id) ON DELETE CASCADE,
    genre_id INTEGER NOT NULL REFERENCES genres(genre_id) ON DELETE CASCADE,
    PRIMARY KEY (movie_id, genre_id)
);

-- 10. Прокатчики (дистрибьюторы)
CREATE TABLE distributors (
    distributor_id SERIAL PRIMARY KEY,
    name           VARCHAR(150) NOT NULL UNIQUE,
    inn            VARCHAR(12) NOT NULL UNIQUE CHECK (LENGTH(inn) IN (10, 12)),
    contact_email  VARCHAR(150) NOT NULL,
    phone          VARCHAR(25)
);

-- 11. Договоры проката
CREATE TABLE distribution_contracts (
    contract_id     SERIAL PRIMARY KEY,
    distributor_id  INTEGER NOT NULL REFERENCES distributors(distributor_id) ON DELETE RESTRICT,
    movie_id        INTEGER NOT NULL REFERENCES movies(movie_id) ON DELETE RESTRICT,
    contract_number VARCHAR(50) NOT NULL UNIQUE,
    start_date      DATE NOT NULL,
    end_date        DATE NOT NULL,
    royalty_percent NUMERIC(5,2) NOT NULL CHECK (royalty_percent >= 0 AND royalty_percent <= 100),
    min_guarantee   NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (min_guarantee >= 0),
    CHECK (end_date >= start_date)
);

-- 12. Сеансы
CREATE TABLE screenings (
    screening_id SERIAL PRIMARY KEY,
    movie_id     INTEGER NOT NULL REFERENCES movies(movie_id) ON DELETE RESTRICT,
    hall_id      INTEGER NOT NULL REFERENCES halls(hall_id) ON DELETE RESTRICT,
    start_time   TIMESTAMPTZ NOT NULL,
    end_time     TIMESTAMPTZ NOT NULL,
    base_price   NUMERIC(10,2) NOT NULL CHECK (base_price > 0),
    status       VARCHAR(20) NOT NULL DEFAULT 'scheduled'
                 CHECK (status IN ('scheduled', 'cancelled', 'completed')),
    CHECK (end_time > start_time)
);

-- 13. Покупатели (связь 1:1 с users, необязательная для оффлайн-покупателей в кассе)
CREATE TABLE customers (
    customer_id SERIAL PRIMARY KEY,
    user_id     INTEGER UNIQUE REFERENCES users(user_id) ON DELETE SET NULL,
    full_name   VARCHAR(150) NOT NULL,
    email       VARCHAR(150) UNIQUE,
    phone       VARCHAR(25) NOT NULL,
    birth_date  DATE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 14. Карты лояльности (строгая связь 1:1 к customers)
CREATE TABLE loyalty_cards (
    card_id      SERIAL PRIMARY KEY,
    customer_id  INTEGER NOT NULL UNIQUE REFERENCES customers(customer_id) ON DELETE CASCADE,
    card_number  VARCHAR(20) NOT NULL UNIQUE,
    tier         VARCHAR(20) NOT NULL DEFAULT 'Bronze'
                 CHECK (tier IN ('Bronze', 'Silver', 'Gold', 'Platinum')),
    points       INTEGER NOT NULL DEFAULT 0 CHECK (points >= 0),
    total_spent  NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (total_spent >= 0),
    issued_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 15. Бронирования / Заказы билетов
CREATE TABLE bookings (
    booking_id     SERIAL PRIMARY KEY,
    customer_id    INTEGER NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    screening_id   INTEGER NOT NULL REFERENCES screenings(screening_id) ON DELETE RESTRICT,
    booking_code   VARCHAR(16) NOT NULL UNIQUE,
    status         VARCHAR(20) NOT NULL DEFAULT 'reserved'
                   CHECK (status IN ('reserved', 'paid', 'cancelled', 'expired')),
    payment_method VARCHAR(20) CHECK (payment_method IN ('card', 'sbp', 'cash', 'bonus')),
    total_amount   NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at     TIMESTAMPTZ
);

-- 16. Билеты (UNIQUE(screening_id, seat_id) исключает двойную продажу одного места)
CREATE TABLE tickets (
    ticket_id    SERIAL PRIMARY KEY,
    booking_id   INTEGER NOT NULL REFERENCES bookings(booking_id) ON DELETE CASCADE,
    screening_id INTEGER NOT NULL REFERENCES screenings(screening_id) ON DELETE RESTRICT,
    seat_id      INTEGER NOT NULL REFERENCES seats(seat_id) ON DELETE RESTRICT,
    final_price  NUMERIC(10,2) NOT NULL CHECK (final_price > 0),
    status       VARCHAR(20) NOT NULL DEFAULT 'active'
                 CHECK (status IN ('active', 'used', 'refunded')),
    issued_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (screening_id, seat_id)
);

-- 17. Иерархические категории товаров кинобара (для рекурсивного CTE — Задание 10)
CREATE TABLE bar_categories (
    bar_category_id SERIAL PRIMARY KEY,
    parent_id       INTEGER REFERENCES bar_categories(bar_category_id) ON DELETE SET NULL,
    name            VARCHAR(100) NOT NULL UNIQUE
);

-- 18. Товары кинобара
CREATE TABLE bar_products (
    product_id      SERIAL PRIMARY KEY,
    bar_category_id INTEGER NOT NULL REFERENCES bar_categories(bar_category_id) ON DELETE RESTRICT,
    name            VARCHAR(120) NOT NULL,
    sku             VARCHAR(40) NOT NULL UNIQUE,
    price           NUMERIC(10,2) NOT NULL CHECK (price > 0),
    stock_qty       INTEGER NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    is_available    BOOLEAN NOT NULL DEFAULT TRUE
);

-- 19. Продажи кинобара
CREATE TABLE bar_sales (
    sale_id      SERIAL PRIMARY KEY,
    cinema_id    INTEGER NOT NULL REFERENCES cinemas(cinema_id) ON DELETE RESTRICT,
    customer_id  INTEGER REFERENCES customers(customer_id) ON DELETE SET NULL,
    cashier_id   INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    sale_time    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    total_amount NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0)
);

-- Позиции чека бара (M:N с атрибутами)
CREATE TABLE bar_sale_items (
    sale_item_id SERIAL PRIMARY KEY,
    sale_id      INTEGER NOT NULL REFERENCES bar_sales(sale_id) ON DELETE CASCADE,
    product_id   INTEGER NOT NULL REFERENCES bar_products(product_id) ON DELETE RESTRICT,
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   NUMERIC(10,2) NOT NULL CHECK (unit_price > 0)
);

-- Служебная таблица журнала резервного копирования (Базовое задание 3)
CREATE TABLE backup_logs (
    backup_id     SERIAL PRIMARY KEY,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at   TIMESTAMPTZ,
    file_name     VARCHAR(255) NOT NULL,
    remote_path   TEXT,
    file_size_kb  INTEGER,
    trigger_type  VARCHAR(20) NOT NULL CHECK (trigger_type IN ('scheduled', 'manual')),
    initiated_by  INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    status        VARCHAR(20) NOT NULL CHECK (status IN ('success', 'failed')),
    error_message TEXT
);

-- =============================================================================
-- ИНДЕКСЫ (обоснованы в пояснительной записке)
-- =============================================================================
CREATE INDEX idx_halls_cinema_id ON halls(cinema_id);
CREATE INDEX idx_hall_rows_hall_id ON hall_rows(hall_id);
CREATE INDEX idx_seats_row_id ON seats(row_id);
CREATE INDEX idx_seats_category_id ON seats(category_id);
CREATE INDEX idx_movies_title ON movies(title);
CREATE INDEX idx_movies_repertoire ON movies(is_in_repertoire) WHERE is_in_repertoire = TRUE;
CREATE INDEX idx_screenings_movie_start ON screenings(movie_id, start_time);
CREATE INDEX idx_screenings_hall_time ON screenings(hall_id, start_time, end_time);
CREATE INDEX idx_bookings_customer_created ON bookings(customer_id, created_at DESC);
CREATE INDEX idx_bookings_screening_status ON bookings(screening_id, status);
CREATE INDEX idx_tickets_booking_id ON tickets(booking_id);
CREATE INDEX idx_tickets_screening_status ON tickets(screening_id, status);
CREATE INDEX idx_bar_sales_cinema_time ON bar_sales(cinema_id, sale_time DESC);
CREATE INDEX idx_bar_sale_items_sale_id ON bar_sale_items(sale_id);
CREATE INDEX idx_bar_sale_items_product_id ON bar_sale_items(product_id);
CREATE INDEX idx_contracts_movie_dates ON distribution_contracts(movie_id, start_date, end_date);

-- =============================================================================
-- ВАРИАТИВНОЕ ЗАДАНИЕ 6: Хранимые функции, процедуры и триггеры
-- ВАРИАТИВНОЕ ЗАДАНИЕ 10: Материализованные представления для аналитики
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_calculate_ticket_price(
    p_screening_id INTEGER,
    p_seat_id INTEGER
) RETURNS NUMERIC(10,2)
LANGUAGE plpgsql
AS $$
DECLARE
    v_base_price   NUMERIC(10,2);
    v_hall_factor  NUMERIC(4,2);
    v_seat_factor  NUMERIC(4,2);
    v_final_price  NUMERIC(10,2);
BEGIN
    SELECT s.base_price, h.price_factor
      INTO v_base_price, v_hall_factor
      FROM screenings s
      JOIN halls h ON h.hall_id = s.hall_id
     WHERE s.screening_id = p_screening_id;

    IF v_base_price IS NULL THEN
        RAISE EXCEPTION 'Сеанс с ID % не найден', p_screening_id;
    END IF;

    SELECT sc.price_factor
      INTO v_seat_factor
      FROM seats st
      JOIN seat_categories sc ON sc.category_id = st.category_id
     WHERE st.seat_id = p_seat_id;

    IF v_seat_factor IS NULL THEN
        RAISE EXCEPTION 'Место с ID % не найдено', p_seat_id;
    END IF;

    v_final_price := ROUND(v_base_price * v_hall_factor * v_seat_factor, 2);
    RETURN v_final_price;
END;
$$;

CREATE OR REPLACE FUNCTION sp_create_booking_with_tickets(
    p_customer_id    INTEGER,
    p_screening_id   INTEGER,
    p_seat_ids       INTEGER[],
    p_payment_method VARCHAR(20) DEFAULT 'card',
    p_pay_now        BOOLEAN DEFAULT TRUE
) RETURNS INTEGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_booking_id   INTEGER;
    v_booking_code VARCHAR(16);
    v_seat_id      INTEGER;
    v_ticket_price NUMERIC(10,2);
    v_total        NUMERIC(10,2) := 0;
    v_status       VARCHAR(20);
BEGIN
    IF array_length(p_seat_ids, 1) IS NULL THEN
        RAISE EXCEPTION 'Не выбрано ни одного места для бронирования';
    END IF;

    v_status := CASE WHEN p_pay_now THEN 'paid' ELSE 'reserved' END;
    v_booking_code := 'KS-' || UPPER(SUBSTR(MD5(RANDOM()::TEXT || CLOCK_TIMESTAMP()::TEXT), 1, 8));

    INSERT INTO bookings (customer_id, screening_id, booking_code, status, payment_method, total_amount, expires_at)
    VALUES (
        p_customer_id,
        p_screening_id,
        v_booking_code,
        v_status,
        CASE WHEN p_pay_now THEN p_payment_method ELSE NULL END,
        0,
        CASE WHEN p_pay_now THEN NULL ELSE NOW() + INTERVAL '20 minutes' END
    )
    RETURNING booking_id INTO v_booking_id;

    FOREACH v_seat_id IN ARRAY p_seat_ids LOOP
        v_ticket_price := fn_calculate_ticket_price(p_screening_id, v_seat_id);

        INSERT INTO tickets (booking_id, screening_id, seat_id, final_price, status)
        VALUES (v_booking_id, p_screening_id, v_seat_id, v_ticket_price, 'active');

        v_total := v_total + v_ticket_price;
    END LOOP;

    UPDATE bookings
       SET total_amount = v_total
     WHERE booking_id = v_booking_id;

    RETURN v_booking_id;
END;
$$;

CREATE OR REPLACE FUNCTION fn_distributor_settlement(
    p_start_date DATE,
    p_end_date   DATE
) RETURNS TABLE (
    distributor_name VARCHAR(150),
    movie_title      VARCHAR(200),
    contract_number  VARCHAR(50),
    tickets_sold     BIGINT,
    gross_revenue    NUMERIC(12,2),
    royalty_percent  NUMERIC(5,2),
    royalty_due      NUMERIC(12,2),
    cinema_net       NUMERIC(12,2)
)
LANGUAGE sql
AS $$
    SELECT
        d.name AS distributor_name,
        m.title AS movie_title,
        dc.contract_number,
        COUNT(t.ticket_id) AS tickets_sold,
        COALESCE(SUM(t.final_price), 0)::NUMERIC(12,2) AS gross_revenue,
        dc.royalty_percent,
        ROUND(COALESCE(SUM(t.final_price), 0) * dc.royalty_percent / 100.0, 2)::NUMERIC(12,2) AS royalty_due,
        ROUND(COALESCE(SUM(t.final_price), 0) * (100.0 - dc.royalty_percent) / 100.0, 2)::NUMERIC(12,2) AS cinema_net
    FROM distribution_contracts dc
    JOIN distributors d ON d.distributor_id = dc.distributor_id
    JOIN movies m ON m.movie_id = dc.movie_id
    JOIN screenings s ON s.movie_id = m.movie_id
    JOIN tickets t ON t.screening_id = s.screening_id AND t.status IN ('active', 'used')
    JOIN bookings b ON b.booking_id = t.booking_id AND b.status = 'paid'
    WHERE s.start_time::DATE BETWEEN p_start_date AND p_end_date
    GROUP BY d.name, m.title, dc.contract_number, dc.royalty_percent
    HAVING COUNT(t.ticket_id) > 0
    ORDER BY gross_revenue DESC;
$$;

CREATE OR REPLACE FUNCTION fn_trg_check_screening_overlap()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_conflict_id INTEGER;
BEGIN
    IF NEW.status = 'cancelled' THEN
        RETURN NEW;
    END IF;

    SELECT s.screening_id
      INTO v_conflict_id
      FROM screenings s
     WHERE s.hall_id = NEW.hall_id
       AND s.status <> 'cancelled'
       AND s.screening_id <> COALESCE(NEW.screening_id, -1)
       AND (NEW.start_time < s.end_time + INTERVAL '20 minutes')
       AND (NEW.end_time + INTERVAL '20 minutes' > s.start_time)
     LIMIT 1;

    IF v_conflict_id IS NOT NULL THEN
        RAISE EXCEPTION 'Конфликт расписания: в зале % уже запланирован пересекающийся сеанс (ID=%) с учётом 20 мин уборки',
            NEW.hall_id, v_conflict_id;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_check_screening_overlap
BEFORE INSERT OR UPDATE ON screenings
FOR EACH ROW
EXECUTE FUNCTION fn_trg_check_screening_overlap();

CREATE OR REPLACE FUNCTION fn_trg_update_loyalty_on_booking()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_delta NUMERIC(10,2);
    v_new_total NUMERIC(12,2);
    v_new_tier VARCHAR(20);
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.status = 'paid' AND OLD.status <> 'paid' THEN
        v_delta := NEW.total_amount;
    ELSIF TG_OP = 'INSERT' AND NEW.status = 'paid' AND NEW.total_amount > 0 THEN
        v_delta := NEW.total_amount;
    ELSIF TG_OP = 'UPDATE' AND NEW.status = 'paid' AND OLD.status = 'paid' AND NEW.total_amount <> OLD.total_amount THEN
        v_delta := NEW.total_amount - OLD.total_amount;
    ELSE
        RETURN NEW;
    END IF;

    UPDATE loyalty_cards
       SET total_spent = GREATEST(0, total_spent + v_delta),
           points = GREATEST(0, points + FLOOR(v_delta * 0.05)::INTEGER)
     WHERE customer_id = NEW.customer_id
    RETURNING total_spent INTO v_new_total;

    IF v_new_total IS NOT NULL THEN
        v_new_tier := CASE
            WHEN v_new_total >= 30000 THEN 'Platinum'
            WHEN v_new_total >= 15000 THEN 'Gold'
            WHEN v_new_total >= 5000  THEN 'Silver'
            ELSE 'Bronze'
        END;

        UPDATE loyalty_cards
           SET tier = v_new_tier
         WHERE customer_id = NEW.customer_id;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_update_loyalty_on_booking
AFTER INSERT OR UPDATE ON bookings
FOR EACH ROW
EXECUTE FUNCTION fn_trg_update_loyalty_on_booking();

CREATE OR REPLACE FUNCTION fn_trg_check_bar_stock()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_stock INTEGER;
BEGIN
    SELECT stock_qty INTO v_stock
      FROM bar_products
     WHERE product_id = NEW.product_id
     FOR UPDATE;

    IF v_stock < NEW.quantity THEN
        RAISE EXCEPTION 'Недостаточно товара (ID=%) на складе: доступно %, запрошено %',
            NEW.product_id, v_stock, NEW.quantity;
    END IF;

    UPDATE bar_products
       SET stock_qty = stock_qty - NEW.quantity
     WHERE product_id = NEW.product_id;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_check_bar_stock
BEFORE INSERT ON bar_sale_items
FOR EACH ROW
EXECUTE FUNCTION fn_trg_check_bar_stock();

CREATE MATERIALIZED VIEW mv_cinema_daily_analytics AS
SELECT
    c.cinema_id,
    c.name AS cinema_name,
    s.start_time::DATE AS report_date,
    COUNT(DISTINCT s.screening_id) AS screenings_count,
    COUNT(t.ticket_id) FILTER (WHERE t.status IN ('active', 'used') AND b.status = 'paid') AS tickets_sold,
    COALESCE(SUM(t.final_price) FILTER (WHERE t.status IN ('active', 'used') AND b.status = 'paid'), 0)::NUMERIC(12,2) AS box_office_revenue,
    COALESCE(SUM(DISTINCT h.capacity), 0) AS avg_hall_capacity,
    ROUND(
        COUNT(t.ticket_id) FILTER (WHERE t.status IN ('active', 'used') AND b.status = 'paid') * 100.0
        / NULLIF(COUNT(DISTINCT s.screening_id) * COALESCE(AVG(h.capacity), 1), 0), 2
    ) AS avg_occupancy_pct
FROM cinemas c
JOIN halls h ON h.cinema_id = c.cinema_id
JOIN screenings s ON s.hall_id = h.hall_id AND s.status <> 'cancelled'
LEFT JOIN tickets t ON t.screening_id = s.screening_id
LEFT JOIN bookings b ON b.booking_id = t.booking_id
GROUP BY c.cinema_id, c.name, s.start_time::DATE
WITH DATA;

CREATE UNIQUE INDEX idx_mv_cinema_daily_pk
    ON mv_cinema_daily_analytics (cinema_id, report_date);

import csv
import io
from datetime import date, datetime
from sqlalchemy import text
from sqlalchemy.orm import Session
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

REPORT_QUERIES = {
    "occupancy": {
        "title": "Заполняемость сеансов по филиалам и залам",
        "sql": """
            SELECT
                c.name AS "Кинотеатр",
                h.name AS "Зал",
                h.format_type AS "Формат",
                COUNT(DISTINCT s.screening_id) AS "Кол-во сеансов",
                COUNT(t.ticket_id) AS "Продано билетов",
                ROUND(AVG(h.capacity), 0) AS "Вместимость зала",
                ROUND(
                    COUNT(t.ticket_id) * 100.0 / NULLIF(COUNT(DISTINCT s.screening_id) * AVG(h.capacity), 0),
                    2
                ) AS "Заполняемость (%)"
            FROM cinemas c
            JOIN halls h ON h.cinema_id = c.cinema_id
            JOIN screenings s ON s.hall_id = h.hall_id
            LEFT JOIN tickets t ON t.screening_id = s.screening_id AND t.status IN ('active', 'used')
            WHERE s.start_time::DATE BETWEEN :date_from AND :date_to
              AND (:cinema_id IS NULL OR c.cinema_id = :cinema_id)
            GROUP BY c.name, h.name, h.format_type
            HAVING COUNT(DISTINCT s.screening_id) > 0
            ORDER BY "Заполняемость (%)" DESC NULLS LAST;
        """
    },
    "distributors": {
        "title": "Кассовые сборы по фильмам и отчисления прокатчикам",
        "sql": """
            SELECT
                distributor_name AS "Прокатчик",
                movie_title AS "Фильм",
                contract_number AS "№ договора",
                tickets_sold AS "Продано билетов",
                gross_revenue AS "Валовый сбор (руб.)",
                royalty_percent AS "Ставка (%)",
                royalty_due AS "К перечислению (руб.)",
                cinema_net AS "Доля сети (руб.)"
            FROM fn_distributor_settlement(:date_from, :date_to);
        """
    },
    "time_slots": {
        "title": "Распределение продаж по времени начала сеансов",
        "sql": """
            SELECT
                CASE
                    WHEN EXTRACT(HOUR FROM s.start_time) < 12 THEN 'Утро (09:00-11:59)'
                    WHEN EXTRACT(HOUR FROM s.start_time) < 17 THEN 'День (12:00-16:59)'
                    WHEN EXTRACT(HOUR FROM s.start_time) < 22 THEN 'Вечер (17:00-21:59)'
                    ELSE 'Ночь (22:00-02:00)'
                END AS "Временной слот",
                COUNT(DISTINCT s.screening_id) AS "Сеансов",
                COUNT(t.ticket_id) AS "Продано билетов",
                COALESCE(SUM(t.final_price), 0) AS "Выручка (руб.)",
                ROUND(COALESCE(AVG(t.final_price), 0), 2) AS "Средняя цена билета"
            FROM screenings s
            JOIN halls h ON h.hall_id = s.hall_id
            JOIN tickets t ON t.screening_id = s.screening_id AND t.status IN ('active', 'used')
            JOIN bookings b ON b.booking_id = t.booking_id AND b.status = 'paid'
            WHERE s.start_time::DATE BETWEEN :date_from AND :date_to
              AND (:cinema_id IS NULL OR h.cinema_id = :cinema_id)
            GROUP BY 1
            HAVING COUNT(t.ticket_id) > 0
            ORDER BY "Выручка (руб.)" DESC;
        """
    },
    "bar_hierarchy": {
        "title": "Выручка кинобара по иерархии категорий (Рекурсивный CTE)",
        "sql": """
            WITH RECURSIVE cat_tree AS (
                SELECT bar_category_id, parent_id, name, name::TEXT AS full_path, 1 AS level
                FROM bar_categories
                WHERE parent_id IS NULL
                UNION ALL
                SELECT bc.bar_category_id, bc.parent_id, bc.name,
                       ct.full_path || ' / ' || bc.name, ct.level + 1
                FROM bar_categories bc
                JOIN cat_tree ct ON bc.parent_id = ct.bar_category_id
            )
            SELECT
                ct.full_path AS "Категория",
                ct.level AS "Уровень",
                COUNT(bsi.sale_item_id) AS "Строк в чеках",
                COALESCE(SUM(bsi.quantity), 0) AS "Продано ед.",
                COALESCE(SUM(bsi.quantity * bsi.unit_price), 0) AS "Выручка бара (руб.)"
            FROM cat_tree ct
            LEFT JOIN bar_products bp ON bp.bar_category_id = ct.bar_category_id
            LEFT JOIN bar_sale_items bsi ON bsi.product_id = bp.product_id
            LEFT JOIN bar_sales bs ON bs.sale_id = bsi.sale_id
                AND bs.sale_time::DATE BETWEEN :date_from AND :date_to
                AND (:cinema_id IS NULL OR bs.cinema_id = :cinema_id)
            GROUP BY ct.full_path, ct.level
            HAVING COALESCE(SUM(bsi.quantity), 0) > 0
            ORDER BY "Выручка бара (руб.)" DESC;
        """
    },
    "loyalty_top": {
        "title": "Рейтинг покупателей и программа лояльности",
        "sql": """
            SELECT
                c.full_name AS "Покупатель",
                lc.card_number AS "Карта лояльности",
                lc.tier AS "Уровень",
                COUNT(DISTINCT b.booking_id) AS "Заказов",
                COUNT(t.ticket_id) AS "Куплено билетов",
                COALESCE(SUM(t.final_price), 0) AS "Сумма за период (руб.)",
                lc.points AS "Бонусные баллы"
            FROM customers c
            JOIN loyalty_cards lc ON lc.customer_id = c.customer_id
            JOIN bookings b ON b.customer_id = c.customer_id AND b.status = 'paid'
            JOIN tickets t ON t.booking_id = b.booking_id AND t.status IN ('active', 'used')
            WHERE b.created_at::DATE BETWEEN :date_from AND :date_to
            GROUP BY c.full_name, lc.card_number, lc.tier, lc.points
            HAVING COUNT(t.ticket_id) >= 1
            ORDER BY "Сумма за период (руб.)" DESC
            LIMIT 50;
        """
    }
}

def execute_report(db: Session, report_key: str, date_from: date, date_to: date, cinema_id: int | None = None):
    if report_key not in REPORT_QUERIES:
        raise ValueError(f"Неизвестный отчёт: {report_key}")
    meta = REPORT_QUERIES[report_key]
    params = {"date_from": date_from, "date_to": date_to, "cinema_id": cinema_id}
    res = db.execute(text(meta["sql"]), params)
    columns = list(res.keys())
    rows = [dict(r._mapping) for r in res.fetchall()]
    return meta["title"], columns, rows

def export_csv(title: str, columns: list[str], rows: list[dict], params_str: str, author: str) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow([f"Отчёт: {title}"])
    writer.writerow([f"Параметры: {params_str}"])
    writer.writerow([f"Дата формирования: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"])
    writer.writerow([f"Сформировал: {author}"])
    writer.writerow([])
    writer.writerow(columns)
    for r in rows:
        writer.writerow([r[col] for col in columns])
    return ("﻿" + buf.getvalue()).encode("utf-8")

def export_xlsx(title: str, columns: list[str], rows: list[dict], params_str: str, author: str) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Отчёт"

    ws["A1"] = title
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="1E293B")
    ws["A2"] = f"Параметры: {params_str}"
    ws["A3"] = f"Дата формирования: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')} | Пользователь: {author}"

    header_row = 5
    fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    font_hdr = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

    for col_idx, col_name in enumerate(columns, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=col_name)
        cell.fill = fill
        cell.font = font_hdr
        cell.alignment = Alignment(horizontal="center")

    for row_idx, r in enumerate(rows, start=header_row + 1):
        for col_idx, col_name in enumerate(columns, start=1):
            val = r[col_name]
            ws.cell(row=row_idx, column=col_idx, value=float(val) if hasattr(val, "as_tuple") else val)

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 42)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

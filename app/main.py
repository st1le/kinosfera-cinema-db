from datetime import date, datetime, timezone
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, DBAPIError
from sqlalchemy.orm import Session, joinedload
from apscheduler.schedulers.background import BackgroundScheduler

from app.database import get_db, SessionLocal
from app.models import (
    BackupLog, Cinema, Customer, Hall, Movie, Screening, User
)
from app.security import (
    create_access_token, get_current_user, hash_password, require_roles, verify_password
)
from app.services.reports import execute_report, export_csv, export_xlsx
from app.services.backup import run_backup

app = FastAPI(title="КиноСфера API — Сеть кинотеатров", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

scheduler = BackgroundScheduler()

def scheduled_backup_job():
    db = SessionLocal()
    try:
        run_backup(db, trigger_type="scheduled", user_id=None)
    finally:
        db.close()

@app.on_event("startup")
def on_startup():
    scheduler.add_job(scheduled_backup_job, "cron", hour=3, minute=0, id="daily_db_backup", replace_existing=True)
    scheduler.start()

@app.on_event("shutdown")
def on_shutdown():
    scheduler.shutdown(wait=False)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str

class BookingCreateRequest(BaseModel):
    screening_id: int
    seat_ids: list[int]
    payment_method: str = "card"
    pay_now: bool = True

@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "cinema-network-api"}

@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.email == payload.email)
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Неверный email или пароль")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Учётная запись заблокирована администратором")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    token = create_access_token({"sub": str(user.user_id), "role": user.role.role_code})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "user_id": user.user_id,
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role.role_code,
            "role_name": user.role.role_name,
        },
    }

@app.post("/api/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")
    current_user.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Пароль успешно изменён"}

@app.patch("/api/admin/users/{user_id}/toggle-block")
def toggle_user_block(
    user_id: int,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    target.is_active = not target.is_active
    db.commit()
    return {"user_id": target.user_id, "is_active": target.is_active}

@app.get("/api/cinemas")
def list_cinemas(db: Session = Depends(get_db)):
    return db.query(Cinema).filter(Cinema.is_active == True).order_by(Cinema.cinema_id).all()

@app.get("/api/movies")
def list_movies(
    search: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(Movie).options(joinedload(Movie.age_rating), joinedload(Movie.genres))
    if search:
        q = q.filter(Movie.title.ilike(f"%{search}%"))
    total = q.count()
    items = q.order_by(Movie.imdb_rating.desc().nullslast()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": items}

@app.get("/api/screenings")
def list_screenings(
    cinema_id: int | None = None,
    movie_id: int | None = None,
    db: Session = Depends(get_db),
):
    q = (
        db.query(Screening)
        .options(joinedload(Screening.movie), joinedload(Screening.hall).joinedload(Hall.cinema))
        .filter(Screening.status == "scheduled")
    )
    if movie_id:
        q = q.filter(Screening.movie_id == movie_id)
    if cinema_id:
        q = q.join(Hall).filter(Hall.cinema_id == cinema_id)
    return q.order_by(Screening.start_time).limit(100).all()

@app.get("/api/screenings/{screening_id}/seats")
def get_screening_seats(screening_id: int, db: Session = Depends(get_db)):
    screening = db.query(Screening).filter(Screening.screening_id == screening_id).first()
    if not screening:
        raise HTTPException(status_code=404, detail="Сеанс не найден")

    sql = text("""
        SELECT
            st.seat_id,
            hr.row_number,
            st.seat_number,
            sc.name AS category_name,
            sc.color_hex,
            fn_calculate_ticket_price(:screening_id, st.seat_id) AS price,
            EXISTS (
                SELECT 1 FROM tickets t
                WHERE t.screening_id = :screening_id
                  AND t.seat_id = st.seat_id
                  AND t.status IN ('active', 'used')
            ) AS is_occupied
        FROM hall_rows hr
        JOIN seats st ON st.row_id = hr.row_id
        JOIN seat_categories sc ON sc.category_id = st.category_id
        WHERE hr.hall_id = :hall_id AND st.is_active = TRUE
        ORDER BY hr.row_number, st.seat_number;
    """)
    rows = db.execute(sql, {"screening_id": screening_id, "hall_id": screening.hall_id}).mappings().all()
    return {"screening_id": screening_id, "seats": list(rows)}

@app.post("/api/bookings")
def create_booking(
    payload: BookingCreateRequest,
    current_user: User = Depends(require_roles("customer", "cashier", "admin")),
    db: Session = Depends(get_db),
):
    customer = db.query(Customer).filter(Customer.user_id == current_user.user_id).first()
    if not customer:
        customer = db.query(Customer).first()
    try:
        res = db.execute(
            text("SELECT sp_create_booking_with_tickets(:cid, :sid, :seats, :pm, :pay_now)"),
            {
                "cid": customer.customer_id,
                "sid": payload.screening_id,
                "seats": payload.seat_ids,
                "pm": payload.payment_method,
                "pay_now": payload.pay_now,
            },
        )
        booking_id = res.scalar_one()
        db.commit()
        return {"booking_id": booking_id, "status": "paid" if payload.pay_now else "reserved"}
    except (IntegrityError, DBAPIError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Ошибка бронирования (возможно, место уже занято): {exc.orig}")

@app.get("/api/reports/{report_key}")
def get_report(
    report_key: str,
    date_from: date = Query(default=date(2026, 1, 1)),
    date_to: date = Query(default=date(2026, 12, 31)),
    cinema_id: int | None = None,
    fmt: str = Query("json", pattern="^(json|csv|xlsx)$"),
    current_user: User = Depends(require_roles("admin", "cashier")),
    db: Session = Depends(get_db),
):
    title, columns, rows = execute_report(db, report_key, date_from, date_to, cinema_id)
    params_str = f"Период: {date_from} — {date_to}, Филиал ID: {cinema_id or 'Все'}"
    if fmt == "json":
        return {"title": title, "columns": columns, "rows": rows, "params": params_str}
    if fmt == "csv":
        data = export_csv(title, columns, rows, params_str, current_user.full_name)
        return Response(
            content=data,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={report_key}.csv"},
        )
    data = export_xlsx(title, columns, rows, params_str, current_user.full_name)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={report_key}.xlsx"},
    )

@app.get("/api/analytics/dashboard")
def analytics_dashboard(
    current_user: User = Depends(require_roles("admin", "cashier")),
    db: Session = Depends(get_db),
):
    window_sql = text("""
        SELECT
            cinema_name,
            SUM(box_office_revenue) AS total_revenue,
            SUM(tickets_sold) AS total_tickets,
            ROUND(AVG(avg_occupancy_pct), 2) AS avg_occupancy,
            DENSE_RANK() OVER (ORDER BY SUM(box_office_revenue) DESC) AS revenue_rank,
            ROUND(
                SUM(box_office_revenue) * 100.0 / NULLIF(SUM(SUM(box_office_revenue)) OVER (), 0),
                2
            ) AS share_pct
        FROM mv_cinema_daily_analytics
        GROUP BY cinema_name
        ORDER BY revenue_rank;
    """)
    cinemas_rank = list(db.execute(window_sql).mappings().all())

    rolling_sql = text("""
        SELECT
            report_date,
            SUM(box_office_revenue) AS daily_revenue,
            ROUND(AVG(SUM(box_office_revenue)) OVER (
                ORDER BY report_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            ), 2) AS rolling_7d_avg
        FROM mv_cinema_daily_analytics
        GROUP BY report_date
        ORDER BY report_date DESC
        LIMIT 30;
    """)
    daily_trend = list(db.execute(rolling_sql).mappings().all())
    return {"cinemas_rank": cinemas_rank, "daily_trend": daily_trend}

@app.post("/api/analytics/refresh")
def refresh_analytics(
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    db.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY mv_cinema_daily_analytics;"))
    db.commit()
    return {"message": "Материализованное представление обновлено"}

@app.post("/api/admin/backups/run")
def trigger_manual_backup(
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    log = run_backup(db, trigger_type="manual", user_id=admin.user_id)
    return {
        "backup_id": log.backup_id,
        "file_name": log.file_name,
        "status": log.status,
        "remote_path": log.remote_path,
        "error": log.error_message,
    }

@app.get("/api/admin/backups")
def list_backups(
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return db.query(BackupLog).order_by(BackupLog.started_at.desc()).limit(50).all()

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")

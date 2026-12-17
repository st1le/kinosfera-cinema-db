from datetime import datetime, date, time
from decimal import Decimal
from sqlalchemy import (
    Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric,
    SmallInteger, String, Table, Text, Time, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

movie_genres = Table(
    "movie_genres",
    Base.metadata,
    Column("movie_id", Integer, ForeignKey("movies.movie_id", ondelete="CASCADE"), primary_key=True),
    Column("genre_id", Integer, ForeignKey("genres.genre_id", ondelete="CASCADE"), primary_key=True),
)

class Role(Base):
    __tablename__ = "roles"
    role_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    role_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

class User(Base):
    __tablename__ = "users"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.role_id"), nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(25))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped["Role"] = relationship("Role")

class Cinema(Base):
    __tablename__ = "cinemas"
    cinema_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(25), nullable=False)
    open_time: Mapped[time] = mapped_column(Time, nullable=False)
    close_time: Mapped[time] = mapped_column(Time, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    halls: Mapped[list["Hall"]] = relationship("Hall", back_populates="cinema", cascade="all, delete-orphan")

class Hall(Base):
    __tablename__ = "halls"
    hall_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cinema_id: Mapped[int] = mapped_column(ForeignKey("cinemas.cinema_id", ondelete="CASCADE"), nullable=False)
    hall_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    format_type: Mapped[str] = mapped_column(String(20), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    price_factor: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("1.00"))
    cinema: Mapped["Cinema"] = relationship("Cinema", back_populates="halls")
    rows: Mapped[list["HallRow"]] = relationship("HallRow", back_populates="hall", cascade="all, delete-orphan")

class SeatCategory(Base):
    __tablename__ = "seat_categories"
    category_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    price_factor: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    color_hex: Mapped[str] = mapped_column(String(7), default="#3B82F6")

class HallRow(Base):
    __tablename__ = "hall_rows"
    row_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hall_id: Mapped[int] = mapped_column(ForeignKey("halls.hall_id", ondelete="CASCADE"), nullable=False)
    row_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    hall: Mapped["Hall"] = relationship("Hall", back_populates="rows")
    seats: Mapped[list["Seat"]] = relationship("Seat", back_populates="row", cascade="all, delete-orphan")

class Seat(Base):
    __tablename__ = "seats"
    seat_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    row_id: Mapped[int] = mapped_column(ForeignKey("hall_rows.row_id", ondelete="CASCADE"), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("seat_categories.category_id"), nullable=False)
    seat_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    row: Mapped["HallRow"] = relationship("HallRow", back_populates="seats")
    category: Mapped["SeatCategory"] = relationship("SeatCategory")

class AgeRating(Base):
    __tablename__ = "age_ratings"
    rating_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    min_age: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)

class Genre(Base):
    __tablename__ = "genres"
    genre_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)

class Movie(Base):
    __tablename__ = "movies"
    movie_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rating_id: Mapped[int] = mapped_column(ForeignKey("age_ratings.rating_id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    original_title: Mapped[str | None] = mapped_column(String(200))
    duration_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    release_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    director: Mapped[str] = mapped_column(String(150), nullable=False)
    synopsis: Mapped[str | None] = mapped_column(Text)
    poster_url: Mapped[str | None] = mapped_column(Text)
    imdb_rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    is_in_repertoire: Mapped[bool] = mapped_column(Boolean, default=True)
    age_rating: Mapped["AgeRating"] = relationship("AgeRating")
    genres: Mapped[list["Genre"]] = relationship("Genre", secondary=movie_genres)

class Distributor(Base):
    __tablename__ = "distributors"
    distributor_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    inn: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    contact_email: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(25))

class DistributionContract(Base):
    __tablename__ = "distribution_contracts"
    contract_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    distributor_id: Mapped[int] = mapped_column(ForeignKey("distributors.distributor_id"), nullable=False)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.movie_id"), nullable=False)
    contract_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    royalty_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    min_guarantee: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))

class Screening(Base):
    __tablename__ = "screenings"
    screening_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.movie_id"), nullable=False)
    hall_id: Mapped[int] = mapped_column(ForeignKey("halls.hall_id"), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    base_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="scheduled")
    movie: Mapped["Movie"] = relationship("Movie")
    hall: Mapped["Hall"] = relationship("Hall")

class Customer(Base):
    __tablename__ = "customers"
    customer_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"), unique=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(150), unique=True)
    phone: Mapped[str] = mapped_column(String(25), nullable=False)
    birth_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    loyalty_card: Mapped["LoyaltyCard | None"] = relationship(
        "LoyaltyCard", back_populates="customer", uselist=False, cascade="all, delete-orphan"
    )

class LoyaltyCard(Base):
    __tablename__ = "loyalty_cards"
    card_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id", ondelete="CASCADE"), unique=True, nullable=False)
    card_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    tier: Mapped[str] = mapped_column(String(20), default="Bronze")
    points: Mapped[int] = mapped_column(Integer, default=0)
    total_spent: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    customer: Mapped["Customer"] = relationship("Customer", back_populates="loyalty_card")

class Booking(Base):
    __tablename__ = "bookings"
    booking_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    screening_id: Mapped[int] = mapped_column(ForeignKey("screenings.screening_id"), nullable=False)
    booking_code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="reserved")
    payment_method: Mapped[str | None] = mapped_column(String(20))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tickets: Mapped[list["Ticket"]] = relationship("Ticket", back_populates="booking", cascade="all, delete-orphan")

class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (UniqueConstraint("screening_id", "seat_id", name="uq_screening_seat"),)
    ticket_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.booking_id", ondelete="CASCADE"), nullable=False)
    screening_id: Mapped[int] = mapped_column(ForeignKey("screenings.screening_id"), nullable=False)
    seat_id: Mapped[int] = mapped_column(ForeignKey("seats.seat_id"), nullable=False)
    final_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    booking: Mapped["Booking"] = relationship("Booking", back_populates="tickets")

class BarCategory(Base):
    __tablename__ = "bar_categories"
    bar_category_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("bar_categories.bar_category_id"))
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

class BarProduct(Base):
    __tablename__ = "bar_products"
    product_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bar_category_id: Mapped[int] = mapped_column(ForeignKey("bar_categories.bar_category_id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sku: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock_qty: Mapped[int] = mapped_column(Integer, default=0)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)

class BarSale(Base):
    __tablename__ = "bar_sales"
    sale_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cinema_id: Mapped[int] = mapped_column(ForeignKey("cinemas.cinema_id"), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.customer_id"))
    cashier_id: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"))
    sale_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))

class BarSaleItem(Base):
    __tablename__ = "bar_sale_items"
    sale_item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("bar_sales.sale_id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("bar_products.product_id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

class BackupLog(Base):
    __tablename__ = "backup_logs"
    backup_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    remote_path: Mapped[str | None] = mapped_column(Text)
    file_size_kb: Mapped[int | None] = mapped_column(Integer)
    trigger_type: Mapped[str] = mapped_column(String(20), nullable=False)
    initiated_by: Mapped[int | None] = mapped_column(ForeignKey("users.user_id"))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)

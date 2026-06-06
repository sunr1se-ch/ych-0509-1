from sqlalchemy import create_engine, Column, Integer, String, Float, Date, Boolean, ForeignKey
from sqlalchemy.orm import sessionmaker, declarative_base, relationship
from datetime import date

SQLALCHEMY_DATABASE_URL = "sqlite:///./data/vinegar.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


class VinegarJar(Base):
    __tablename__ = "vinegar_jars"

    id = Column(Integer, primary_key=True, index=True)
    jar_number = Column(String(50), unique=True, index=True, nullable=False)
    planned_interval_days = Column(Integer, nullable=False)
    start_date = Column(Date, nullable=False)
    status = Column(String(20), default="fermenting")
    is_stagnant = Column(Boolean, default=False)
    stagnant_reason = Column(String(500), nullable=True)
    is_bottled = Column(Boolean, default=False)
    bottle_date = Column(Date, nullable=True)
    notes = Column(String(1000), nullable=True)

    turnings = relationship("TurningRecord", back_populates="jar", cascade="all, delete-orphan")


class TurningRecord(Base):
    __tablename__ = "turning_records"

    id = Column(Integer, primary_key=True, index=True)
    jar_id = Column(Integer, ForeignKey("vinegar_jars.id"), nullable=False)
    turning_date = Column(Date, nullable=False)
    total_acid = Column(Float, nullable=False)
    actual_interval_days = Column(Integer, nullable=True)
    acid_drop = Column(Float, nullable=True)
    is_stagnant_triggered = Column(Boolean, default=False)
    stagnant_resolved = Column(Boolean, default=False)
    notes = Column(String(500), nullable=True)

    jar = relationship("VinegarJar", back_populates="turnings")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import date, datetime
from database import get_db, init_db, VinegarJar, TurningRecord

app = FastAPI(title="老醋坊翻醅台账系统", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class VinegarJarCreate(BaseModel):
    jar_number: str
    planned_interval_days: int = Field(..., gt=0)
    start_date: date
    notes: Optional[str] = None


class VinegarJarResponse(BaseModel):
    id: int
    jar_number: str
    planned_interval_days: int
    start_date: date
    status: str
    is_stagnant: bool
    stagnant_reason: Optional[str]
    is_bottled: bool
    bottle_date: Optional[date]
    notes: Optional[str]
    turning_count: int
    last_turning_date: Optional[date]
    last_total_acid: Optional[float]
    days_since_last_turning: Optional[int]

    class Config:
        from_attributes = True


class TurningRecordCreate(BaseModel):
    jar_id: int
    turning_date: date
    total_acid: float = Field(..., gt=0)
    notes: Optional[str] = None


class TurningRecordResponse(BaseModel):
    id: int
    jar_id: int
    jar_number: str
    turning_date: date
    total_acid: float
    actual_interval_days: Optional[int]
    acid_drop: Optional[float]
    is_stagnant_triggered: bool
    stagnant_resolved: bool
    notes: Optional[str]

    class Config:
        from_attributes = True


class BottleRequest(BaseModel):
    jar_id: int
    bottle_date: date
    notes: Optional[str] = None


class StagnantResolveRequest(BaseModel):
    record_id: int
    notes: str


class JarTimelineResponse(BaseModel):
    jar: VinegarJarResponse
    turnings: List[TurningRecordResponse]


@app.on_event("startup")
def startup_event():
    init_db()


def check_stagnation(
    actual_interval: int, planned_interval: int, acid_drop: float
) -> tuple[bool, str]:
    is_stagnant = False
    reason = ""
    interval_exceeded = actual_interval - planned_interval

    if interval_exceeded >= 2 and acid_drop < 0.3:
        is_stagnant = True
        reason = (
            f"实际间隔({actual_interval}天)超出计划({planned_interval}天) {interval_exceeded}天，"
            f"总酸仅下降{acid_drop:.2f}个百分点，判定为发酵停滞"
        )
    return is_stagnant, reason


def calculate_jar_metrics(jar: VinegarJar) -> dict:
    turnings = sorted(jar.turnings, key=lambda t: t.turning_date)
    turning_count = len(turnings)
    last_turning_date = turnings[-1].turning_date if turning_count > 0 else None
    last_total_acid = turnings[-1].total_acid if turning_count > 0 else None

    days_since_last = None
    if last_turning_date:
        days_since_last = (date.today() - last_turning_date).days
        if days_since_last < 0:
            days_since_last = 0

    return {
        "turning_count": turning_count,
        "last_turning_date": last_turning_date,
        "last_total_acid": last_total_acid,
        "days_since_last_turning": days_since_last,
    }


@app.get("/api/jars", response_model=List[VinegarJarResponse])
def list_jars(db: Session = Depends(get_db)):
    jars = db.query(VinegarJar).order_by(VinegarJar.jar_number).all()
    result = []
    for jar in jars:
        metrics = calculate_jar_metrics(jar)
        jar_dict = {c.name: getattr(jar, c.name) for c in jar.__table__.columns}
        jar_dict.update(metrics)
        result.append(VinegarJarResponse(**jar_dict))
    return result


@app.get("/api/jars/{jar_id}", response_model=VinegarJarResponse)
def get_jar(jar_id: int, db: Session = Depends(get_db)):
    jar = db.query(VinegarJar).filter(VinegarJar.id == jar_id).first()
    if not jar:
        raise HTTPException(status_code=404, detail="缸号不存在")
    metrics = calculate_jar_metrics(jar)
    jar_dict = {c.name: getattr(jar, c.name) for c in jar.__table__.columns}
    jar_dict.update(metrics)
    return VinegarJarResponse(**jar_dict)


@app.get("/api/jars/{jar_id}/timeline", response_model=JarTimelineResponse)
def get_jar_timeline(jar_id: int, db: Session = Depends(get_db)):
    jar = db.query(VinegarJar).filter(VinegarJar.id == jar_id).first()
    if not jar:
        raise HTTPException(status_code=404, detail="缸号不存在")

    metrics = calculate_jar_metrics(jar)
    jar_dict = {c.name: getattr(jar, c.name) for c in jar.__table__.columns}
    jar_dict.update(metrics)
    jar_resp = VinegarJarResponse(**jar_dict)

    turnings = sorted(jar.turnings, key=lambda t: t.turning_date)
    turning_responses = []
    for t in turnings:
        t_dict = {c.name: getattr(t, c.name) for c in t.__table__.columns}
        t_dict["jar_number"] = jar.jar_number
        turning_responses.append(TurningRecordResponse(**t_dict))

    return JarTimelineResponse(jar=jar_resp, turnings=turning_responses)


@app.post("/api/jars", response_model=VinegarJarResponse)
def create_jar(jar_data: VinegarJarCreate, db: Session = Depends(get_db)):
    existing = db.query(VinegarJar).filter(VinegarJar.jar_number == jar_data.jar_number).first()
    if existing:
        raise HTTPException(status_code=400, detail="缸号已存在")

    jar = VinegarJar(
        jar_number=jar_data.jar_number,
        planned_interval_days=jar_data.planned_interval_days,
        start_date=jar_data.start_date,
        notes=jar_data.notes,
    )
    db.add(jar)
    db.commit()
    db.refresh(jar)

    metrics = calculate_jar_metrics(jar)
    jar_dict = {c.name: getattr(jar, c.name) for c in jar.__table__.columns}
    jar_dict.update(metrics)
    return VinegarJarResponse(**jar_dict)


@app.post("/api/turnings", response_model=TurningRecordResponse)
def create_turning(turning_data: TurningRecordCreate, db: Session = Depends(get_db)):
    jar = db.query(VinegarJar).filter(VinegarJar.id == turning_data.jar_id).first()
    if not jar:
        raise HTTPException(status_code=404, detail="缸号不存在")

    if jar.is_bottled:
        raise HTTPException(status_code=400, detail="该坛已装瓶，无法继续翻醅")

    previous_turnings = sorted(jar.turnings, key=lambda t: t.turning_date)
    last_turning = previous_turnings[-1] if previous_turnings else None

    actual_interval = None
    acid_drop = None
    is_stagnant_triggered = False

    if last_turning:
        actual_interval = (turning_data.turning_date - last_turning.turning_date).days
        if actual_interval <= 0:
            raise HTTPException(status_code=400, detail="翻醅日期必须晚于上次翻醅日期")

        acid_drop = last_turning.total_acid - turning_data.total_acid
        if acid_drop < 0:
            acid_drop = 0
        acid_drop = round(acid_drop, 2)

        is_stagnant_triggered, reason = check_stagnation(
            actual_interval, jar.planned_interval_days, acid_drop
        )

    record = TurningRecord(
        jar_id=turning_data.jar_id,
        turning_date=turning_data.turning_date,
        total_acid=turning_data.total_acid,
        actual_interval_days=actual_interval,
        acid_drop=acid_drop,
        is_stagnant_triggered=is_stagnant_triggered,
        notes=turning_data.notes,
    )

    db.add(record)

    if is_stagnant_triggered:
        jar.is_stagnant = True
        jar.stagnant_reason = reason
        jar.status = "stagnant"

    db.commit()
    db.refresh(record)

    t_dict = {c.name: getattr(record, c.name) for c in record.__table__.columns}
    t_dict["jar_number"] = jar.jar_number
    return TurningRecordResponse(**t_dict)


@app.get("/api/stagnant", response_model=List[VinegarJarResponse])
def list_stagnant_jars(db: Session = Depends(get_db)):
    jars = db.query(VinegarJar).filter(VinegarJar.is_stagnant == True, VinegarJar.is_bottled == False).all()
    result = []
    for jar in jars:
        metrics = calculate_jar_metrics(jar)
        jar_dict = {c.name: getattr(jar, c.name) for c in jar.__table__.columns}
        jar_dict.update(metrics)
        result.append(VinegarJarResponse(**jar_dict))
    return result


@app.post("/api/stagnant/resolve", response_model=TurningRecordResponse)
def resolve_stagnant(resolve_data: StagnantResolveRequest, db: Session = Depends(get_db)):
    record = db.query(TurningRecord).filter(TurningRecord.id == resolve_data.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="翻醅记录不存在")

    if not record.is_stagnant_triggered:
        raise HTTPException(status_code=400, detail="该记录未触发酵停滞")

    if record.stagnant_resolved:
        raise HTTPException(status_code=400, detail="该停滞已解除")

    if not resolve_data.notes or not resolve_data.notes.strip():
        raise HTTPException(status_code=400, detail="解除停滞必须填写处理说明")

    record.stagnant_resolved = True
    record.notes = (record.notes or "") + f" [停滞解除: {resolve_data.notes}]"

    db.flush()

    jar = record.jar
    unresolved = db.query(TurningRecord).filter(
        TurningRecord.jar_id == jar.id,
        TurningRecord.is_stagnant_triggered == True,
        TurningRecord.stagnant_resolved == False
    ).count()

    if unresolved == 0:
        jar.is_stagnant = False
        jar.stagnant_reason = None
        jar.status = "fermenting"

    db.commit()
    db.refresh(record)

    t_dict = {c.name: getattr(record, c.name) for c in record.__table__.columns}
    t_dict["jar_number"] = jar.jar_number
    return TurningRecordResponse(**t_dict)


@app.post("/api/bottle", response_model=VinegarJarResponse)
def bottle_jar(bottle_data: BottleRequest, db: Session = Depends(get_db)):
    jar = db.query(VinegarJar).filter(VinegarJar.id == bottle_data.jar_id).first()
    if not jar:
        raise HTTPException(status_code=404, detail="缸号不存在")

    if jar.is_bottled:
        raise HTTPException(status_code=400, detail="该坛已装瓶")

    if jar.is_stagnant:
        raise HTTPException(status_code=400, detail="发酵停滞未解除，无法装瓶出醋")

    if len(jar.turnings) == 0:
        raise HTTPException(status_code=400, detail="该坛未有翻醅记录，无法装瓶")

    jar.is_bottled = True
    jar.bottle_date = bottle_data.bottle_date
    jar.status = "bottled"
    if bottle_data.notes:
        jar.notes = (jar.notes or "") + f" [装瓶备注: {bottle_data.notes}]"

    db.commit()
    db.refresh(jar)

    metrics = calculate_jar_metrics(jar)
    jar_dict = {c.name: getattr(jar, c.name) for c in jar.__table__.columns}
    jar_dict.update(metrics)
    return VinegarJarResponse(**jar_dict)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "date": date.today().isoformat()}

from sqlalchemy.orm import Session
from database import engine, VinegarJar, TurningRecord, init_db
from datetime import date, timedelta
import random

def seed_demo_data():
    init_db()
    db = Session(bind=engine)

    if db.query(VinegarJar).count() > 0:
        print("数据库已有数据，跳过初始化")
        db.close()
        return

    print("正在创建演示数据...")

    today = date.today()
    jars_data = [
        {"jar_number": "A-001", "planned_interval_days": 7, "start_date": today - timedelta(days=100)},
        {"jar_number": "A-002", "planned_interval_days": 7, "start_date": today - timedelta(days=95)},
        {"jar_number": "A-003", "planned_interval_days": 5, "start_date": today - timedelta(days=85)},
        {"jar_number": "B-001", "planned_interval_days": 7, "start_date": today - timedelta(days=65)},
        {"jar_number": "B-002", "planned_interval_days": 5, "start_date": today - timedelta(days=50)},
        {"jar_number": "C-001", "planned_interval_days": 7, "start_date": today - timedelta(days=35)},
    ]

    jars = []
    for jd in jars_data:
        jar = VinegarJar(**jd)
        db.add(jar)
        jars.append(jar)
    db.commit()

    today = date.today()
    for jar in jars:
        current_date = jar.start_date + timedelta(days=jar.planned_interval_days)
        current_acid = round(random.uniform(8.5, 9.5), 2)
        stagnant_triggered = False
        stagnant_interval = 0
        stagnant_acid_drop = 0

        for i in range(5):
            if current_date > today:
                break

            interval = jar.planned_interval_days
            acid_change = round(random.uniform(0.3, 0.8), 2)

            is_stagnant = False
            if jar.jar_number == "A-002" and i == 3:
                interval = jar.planned_interval_days + 3
                acid_change = 0.15
                is_stagnant = True
                stagnant_interval = interval
                stagnant_acid_drop = acid_change
                stagnant_triggered = True

            if jar.jar_number == "B-002" and i == 2:
                interval = jar.planned_interval_days + 2
                acid_change = 0.18
                is_stagnant = True
                stagnant_interval = interval
                stagnant_acid_drop = acid_change
                stagnant_triggered = True

            if i > 0:
                current_date += timedelta(days=interval)
                if current_date > today:
                    break

            current_acid = round(max(current_acid - acid_change, 3.5), 2)

            record = TurningRecord(
                jar_id=jar.id,
                turning_date=current_date,
                total_acid=current_acid,
                actual_interval_days=interval if i > 0 else None,
                acid_drop=acid_change if i > 0 else None,
                is_stagnant_triggered=is_stagnant,
            )
            db.add(record)

        if stagnant_triggered:
            jar.is_stagnant = True
            jar.status = "stagnant"
            exceed_days = stagnant_interval - jar.planned_interval_days
            jar.stagnant_reason = (
                f"实际间隔({stagnant_interval}天)超出计划({jar.planned_interval_days}天) {exceed_days}天，"
                f"总酸仅下降{stagnant_acid_drop:.2f}个百分点，判定为发酵停滞"
            )

    db.commit()
    print(f"已创建 {len(jars)} 缸醋醅及翻醅记录")
    print("演示数据包含：")
    print("  - A-001: 正常发酵中")
    print("  - A-002: 发酵停滞（第4次翻醅触发）")
    print("  - A-003: 正常发酵中")
    print("  - B-001: 正常发酵中")
    print("  - B-002: 发酵停滞（第3次翻醅触发）")
    print("  - C-001: 发酵初期")
    db.close()

if __name__ == "__main__":
    seed_demo_data()

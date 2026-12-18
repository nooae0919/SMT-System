from sqlalchemy import Column, Integer, String, text
from sqlalchemy.orm import declarative_base
from core.database import engine

Base = declarative_base()

class SystemConfig(Base):
    __tablename__ = 'system_config'
    key = Column(String, primary_key=True)
    value = Column(String)

class Part(Base):
    __tablename__ = 'part'
    id = Column(Integer, primary_key=True)
    part_number = Column(String, unique=True, index=True)
    part_name = Column(String)
    spec = Column(String)
    pitch = Column(String)
    msl = Column(String)

class WorkOrder(Base):
    __tablename__ = 'wo'
    id = Column(Integer, primary_key=True)
    wo_number = Column(String, unique=True, index=True)
    line = Column(String)
    product_number = Column(String)
    product_name = Column(String)
    plan_qty = Column(Integer)
    produce_date = Column(String)
    status = Column(String, default='待生产')

class FinishRecord(Base):
    __tablename__ = 'finish_record'
    id = Column(Integer, primary_key=True)
    finish_no = Column(String, unique=True, index=True)
    wo_number = Column(String, index=True)
    line = Column(String)
    product_number = Column(String)
    product_name = Column(String)
    finish_qty = Column(Integer)
    operator = Column(String)
    biz_date = Column(String)
    created_at = Column(String)

class Inventory(Base):
    __tablename__ = 'inventory'
    id = Column(Integer, primary_key=True)
    line = Column(String, index=True, default='1线')
    part_number = Column(String, index=True)
    part_name = Column(String)
    quantity = Column(Integer, default=0)
    location = Column(String)

class MaterialLedger(Base):
    __tablename__ = 'material_ledger'
    id = Column(Integer, primary_key=True)
    line = Column(String, index=True)
    year_month = Column(String, index=True)
    part_number = Column(String, index=True)
    part_name = Column(String)
    last_balance = Column(Integer, default=0)
    total_in = Column(Integer, default=0)
    total_out = Column(Integer, default=0)
    total_return = Column(Integer, default=0)
    total_loss = Column(Integer, default=0)
    closing_qty = Column(Integer, default=0)

class MaterialLedgerDetail(Base):
    __tablename__ = 'material_ledger_detail'
    id = Column(Integer, primary_key=True)
    ledger_id = Column(Integer, index=True)
    year_month = Column(String, index=True)
    action_type = Column(String)
    qty = Column(Integer)
    remark = Column(String)
    updated_at = Column(String)

Base.metadata.create_all(engine)

# 兼容旧库自动补列 + 初始化/更新统一删除密码
with engine.begin() as conn:
    pcols = {r[1] for r in conn.execute(text("PRAGMA table_info(part)"))}
    if "spec" not in pcols:
        conn.execute(text("ALTER TABLE part ADD COLUMN spec VARCHAR"))
    if "pitch" not in pcols:
        conn.execute(text("ALTER TABLE part ADD COLUMN pitch VARCHAR"))
    if "msl" not in pcols:
        conn.execute(text("ALTER TABLE part ADD COLUMN msl VARCHAR"))

    dcols = {r[1] for r in conn.execute(text("PRAGMA table_info(material_ledger_detail)"))}
    if "updated_at" not in dcols:
        conn.execute(text("ALTER TABLE material_ledger_detail ADD COLUMN updated_at VARCHAR"))
    if "year_month" not in dcols:
        conn.execute(text("ALTER TABLE material_ledger_detail ADD COLUMN year_month VARCHAR"))
        conn.execute(text("""
            UPDATE material_ledger_detail
            SET year_month = (
                SELECT ml.year_month FROM material_ledger ml
                WHERE ml.id = material_ledger_detail.ledger_id
            )
            WHERE year_month IS NULL
        """))

    icols = {r[1] for r in conn.execute(text("PRAGMA table_info(inventory)"))}
    if "line" not in icols:
        conn.execute(text("ALTER TABLE inventory ADD COLUMN line VARCHAR DEFAULT '1线'"))
        conn.execute(text("UPDATE inventory SET line = '1线' WHERE line IS NULL"))

    # 初始化/更新统一删除密码为 050108
    conn.execute(text("""
        INSERT INTO system_config (key, value) VALUES ('delete_password', '050108')
        ON CONFLICT(key) DO UPDATE SET value = '050108'
    """))
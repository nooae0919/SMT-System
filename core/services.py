import io
import csv
import re
from contextlib import contextmanager
from datetime import datetime
from collections import defaultdict

from core.database import SessionLocal
from core.models import *

PAGE_SIZE = 25

@contextmanager
def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def get_delete_password() -> str:
    with get_db() as db:
        cfg = db.query(SystemConfig).filter_by(key="delete_password").first()
        return cfg.value if cfg and cfg.value else "050108"

def verify_delete_password(password: str) -> bool:
    return (password or "").strip() == get_delete_password()

def to_int(v) -> int:
    if v is None: return 0
    s = str(v).strip()
    if not s or s.lower() == 'nan': return 0
    try:
        return int(float(s))
    except Exception:
        return 0

def prev_year_month(ym: str) -> str:
    y, m = map(int, ym.split('-'))
    return f"{y-1}-12" if m == 1 else f"{y}-{m-1:02d}"

def parse_csv_rows(csv_text: str):
    csv_text = csv_text.lstrip('\ufeff')
    reader = csv.DictReader(io.StringIO(csv_text))
    rows = []
    for r in reader:
        clean_r = {(k.strip() if k else ''): (v.strip() if isinstance(v, str) else v) for k, v in r.items()}
        rows.append(clean_r)
    return rows

def paginate(records, page, size=PAGE_SIZE):
    total = len(records)
    max_page = max(1, (total + size - 1) // size)
    page = max(1, min(page, max_page))
    start = (page - 1) * size
    return records[start:start + size], total, page, max_page

# ---- 物料台账 ----
def recalculate_ledgers(line, year_month):
    with get_db() as db:
        prev_ym = prev_year_month(year_month)
        records = db.query(MaterialLedger).filter_by(line=line, year_month=year_month).all()
        for rec in records:
            prev = db.query(MaterialLedger).filter_by(
                line=line, year_month=prev_ym, part_number=rec.part_number
            ).first()
            rec.last_balance = prev.closing_qty if prev else 0
            rec.closing_qty = (
                (rec.last_balance or 0)
                + (rec.total_in or 0)
                - (rec.total_out or 0)
                - (rec.total_return or 0)
                - (rec.total_loss or 0)
            )
        db.commit()

def import_ledger_csv(default_line, year_month, csv_text):
    rows = parse_csv_rows(csv_text)
    if not rows:
        raise ValueError("CSV 文件内容为空")

    headers = list(rows[0].keys())
    is_issue = ("收料数量" in headers) or ("发料数量" in headers)
    is_return = ("退料数量" in headers) or ("损耗数量" in headers)

    if is_issue and is_return:
        raise ValueError("表头同时包含领料和退料列，无法识别")
    if not is_issue and not is_return:
        raise ValueError(f"无法识别表头：{headers}。领料表应含 收料数量/发料数量；退料表应含 退料数量/损耗数量")

    real_type = 'issue' if is_issue else 'return'
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    touched_pairs = set()

    with get_db() as db:
        for row in rows:
            pn = str(row.get('物料料号', '')).strip()
            if not pn or pn == 'nan':
                continue
            row_line = str(row.get('线体', '')).strip()
            line = row_line if row_line and row_line != 'nan' else default_line
            touched_pairs.add((line, year_month))

            part = db.query(Part).filter_by(part_number=pn).first()
            if not part:
                db.add(Part(part_number=pn, part_name="")); db.flush()
                p_name = ""
            else:
                p_name = part.part_name or ""

            ledger = db.query(MaterialLedger).filter_by(
                line=line, year_month=year_month, part_number=pn
            ).first()
            if not ledger:
                ledger = MaterialLedger(line=line, year_month=year_month, part_number=pn, part_name=p_name)
                db.add(ledger); db.flush()

            if real_type == 'issue':
                in_q = to_int(row.get('收料数量', 0))
                out_q = to_int(row.get('发料数量', 0))
                remark = str(row.get('备注', ''))
                ledger.total_in += in_q
                ledger.total_out += out_q
                if in_q:
                    db.add(MaterialLedgerDetail(
                        ledger_id=ledger.id, year_month=year_month,
                        action_type='收', qty=in_q, remark=remark, updated_at=now_str
                    ))
                if out_q:
                    db.add(MaterialLedgerDetail(
                        ledger_id=ledger.id, year_month=year_month,
                        action_type='发', qty=out_q, remark=remark, updated_at=now_str
                    ))
            else:
                ret_q = to_int(row.get('退料数量', 0))
                loss_q = to_int(row.get('损耗数量', 0))
                remark = str(row.get('备注', ''))
                ledger.total_return += ret_q
                ledger.total_loss += loss_q
                if ret_q:
                    db.add(MaterialLedgerDetail(
                        ledger_id=ledger.id, year_month=year_month,
                        action_type='退', qty=ret_q, remark=remark, updated_at=now_str
                    ))
                if loss_q:
                    db.add(MaterialLedgerDetail(
                        ledger_id=ledger.id, year_month=year_month,
                        action_type='损', qty=loss_q, remark=remark, updated_at=now_str
                    ))
        db.commit()

    for l, ym in touched_pairs:
        recalculate_ledgers(l, ym)

def delete_ledger_details_by_condition(year_month, remark, updated_at, password, part_number=""):
    if not verify_delete_password(password):
        raise ValueError("删除密码错误")
    remark = (remark or "").strip()
    updated_at = (updated_at or "").strip()
    if not remark:
        raise ValueError("必须录入备注")
    if not updated_at:
        raise ValueError("必须录入更新时间")

    with get_db() as db:
        q = db.query(MaterialLedger).filter_by(year_month=year_month)
        if part_number:
            q = q.filter(MaterialLedger.part_number == part_number.strip())
        ledgers = q.all()
        if not ledgers:
            raise ValueError("当前年月下没有匹配的台账记录")

        ledger_ids = [l.id for l in ledgers]
        details = (
            db.query(MaterialLedgerDetail)
            .filter(
                MaterialLedgerDetail.ledger_id.in_(ledger_ids),
                MaterialLedgerDetail.year_month == year_month,
                MaterialLedgerDetail.remark == remark,
                MaterialLedgerDetail.updated_at == updated_at,
            )
            .all()
        )
        if not details:
            raise ValueError("未找到同时匹配该备注和更新时间的明细记录")

        affected_ids = {d.ledger_id for d in details}
        for d in details:
            db.delete(d)
        db.flush()

        lines_to_recalc = set()
        for lid in affected_ids:
            rec = db.query(MaterialLedger).filter_by(id=lid).first()
            if not rec: continue
            lines_to_recalc.add(rec.line)
            remain = db.query(MaterialLedgerDetail).filter_by(ledger_id=lid, year_month=year_month).all()
            rec.total_in = sum(x.qty or 0 for x in remain if x.action_type == '收')
            rec.total_out = sum(x.qty or 0 for x in remain if x.action_type == '发')
            rec.total_return = sum(x.qty or 0 for x in remain if x.action_type == '退')
            rec.total_loss = sum(x.qty or 0 for x in remain if x.action_type == '损')

        db.commit()

    for l in lines_to_recalc:
        recalculate_ledgers(l, year_month)
    return len(details)

def get_ledger_records(line, year_month, keyword=""):
    """
    合并当月台账 + 上月有结余但本月无流水的料号。
    确保 12 月无领/发/退/损记录的物料也能显示上月结余并导出。
    """
    with get_db() as db:
        curr_q = db.query(MaterialLedger).filter_by(line=line, year_month=year_month)
        if keyword:
            curr_q = curr_q.filter(MaterialLedger.part_number.contains(keyword))
        curr_records = curr_q.order_by(MaterialLedger.id.asc()).all()
        curr_map = {r.part_number: r for r in curr_records}

        prev_ym = prev_year_month(year_month)
        prev_q = db.query(MaterialLedger).filter_by(line=line, year_month=prev_ym)
        if keyword:
            prev_q = prev_q.filter(MaterialLedger.part_number.contains(keyword))
        prev_records = prev_q.order_by(MaterialLedger.id.asc()).all()

        # 名称按料号优先取 Part
        def get_name(pn, fallback=""):
            p = db.query(Part).filter_by(part_number=pn).first()
            return (p.part_name if p and p.part_name else fallback)

        rows = []
        seen = set()

        # 先放当月有记录的
        for r in curr_records:
            seen.add(r.part_number)
            name = get_name(r.part_number, r.part_name or "")
            rows.append({
                "seq": 0, "line_name": r.line, "id": r.id,
                "pn": r.part_number, "name": name,
                "last": r.last_balance or 0, "out": r.total_out or 0,
                "in": r.total_in or 0, "ret": r.total_return or 0,
                "loss": r.total_loss or 0, "close": r.closing_qty or 0,
            })

        # 再补上月有、当月无记录的（结转期初）
        for r in prev_records:
            if r.part_number in seen:
                continue
            seen.add(r.part_number)
            name = get_name(r.part_number, r.part_name or "")
            close = r.closing_qty or 0
            rows.append({
                "seq": 0, "line_name": r.line, "id": f"carry_{r.id}",
                "pn": r.part_number, "name": name,
                "last": close, "out": 0, "in": 0,
                "ret": 0, "loss": 0, "close": close,
            })

        # 重新编号
        for idx, row in enumerate(rows, start=1):
            row["seq"] = idx
        return rows

def get_ledger_all_records(line, year_month, keyword=""):
    return get_ledger_records(line, year_month, keyword)

def get_ledger_records_page(line, year_month, keyword="", page=1, size=PAGE_SIZE):
    rows = get_ledger_records(line, year_month, keyword)
    cur, total, cur_page, max_page = paginate(rows, page, size)
    return cur, total, cur_page, max_page

def get_ledger_details(ledger_id, year_month):
    with get_db() as db:
        return (
            db.query(MaterialLedgerDetail)
            .filter_by(ledger_id=ledger_id, year_month=year_month)
            .order_by(MaterialLedgerDetail.id.asc())
            .all()
        )

def get_carry_source(prev_id):
    with get_db() as db:
        return db.query(MaterialLedger).filter_by(id=prev_id).first()

# ---- 工单 ----
def get_wo_records(page=1, size=PAGE_SIZE):
    with get_db() as db:
        records = db.query(WorkOrder).order_by(WorkOrder.id.desc()).all()
        finished_map = defaultdict(int)
        for fr in db.query(FinishRecord).all():
            finished_map[fr.wo_number] += (fr.finish_qty or 0)

        rows = []
        for r in records:
            done = finished_map.get(r.wo_number, 0)
            plan = r.plan_qty or 0
            rows.append({
                "id": r.id, "wo": r.wo_number, "line": r.line,
                "prod": r.product_number, "name": r.product_name,
                "qty": plan, "not_in_qty": plan - done,
                "date": r.produce_date, "status": r.status,
            })
        cur, total, cur_page, max_page = paginate(rows, page, size)
        return cur, total, cur_page, max_page

# ---- 成品入库 ----
def get_unfinished_wo_options():
    with get_db() as db:
        records = (
            db.query(WorkOrder)
            .filter(WorkOrder.status != "已完成")
            .order_by(WorkOrder.id.desc())
            .all()
        )
        return {
            f"{r.product_name or ''} ({r.wo_number})": {
                "wo_number": r.wo_number,
                "line": r.line,
                "product_number": r.product_number,
                "product_name": r.product_name,
            }
            for r in records
        }

def get_finish_records(page=1, size=PAGE_SIZE):
    with get_db() as db:
        records = db.query(FinishRecord).order_by(FinishRecord.id.desc()).all()
        rows = [{
            "id": r.id, "no": r.finish_no, "wo": r.wo_number, "line": r.line,
            "prod": r.product_number, "name": r.product_name,
            "qty": r.finish_qty, "op": r.operator, "date": r.biz_date,
        } for r in records]
        cur, total, cur_page, max_page = paginate(rows, page, size)
        return cur, total, cur_page, max_page

# ---- 库存 ----
_LOC_RE = re.compile(r'^(.*?)(\d+)$')

def parse_location_prefix(loc: str):
    if not loc:
        return None, None
    m = _LOC_RE.match(loc.strip())
    if not m:
        return loc.strip(), None
    return m.group(1), int(m.group(2))

def renumber_locations(db, line: str):
    records = db.query(Inventory).filter(Inventory.line == line).all()
    groups = defaultdict(list)
    for r in records:
        prefix, seq = parse_location_prefix(r.location or "")
        if prefix is not None and seq is not None:
            groups[prefix].append((r, seq))
    for prefix, items in groups.items():
        items.sort(key=lambda x: (x[1], x[0].id))
        for new_idx, (rec, _) in enumerate(items, start=1):
            rec.location = f"{prefix}{new_idx}"

def import_inventory_csv(csv_text):
    rows = parse_csv_rows(csv_text)
    if not rows: raise ValueError("CSV 文件内容为空")
    headers = list(rows[0].keys())
    required = ["物料编码", "库位"]
    missing = [c for c in required if c not in headers]
    if missing:
        raise ValueError(f"缺少列：{missing}。当前表头：{headers}")

    with get_db() as db:
        touched_lines = set()
        for row in rows:
            pn = str(row.get('物料编码', '')).strip()
            if not pn or pn == 'nan': continue
            line = str(row.get('线体', '1线')).strip() or '1线'
            touched_lines.add(line)
            loc = str(row.get('库位', '')).strip()

            part = db.query(Part).filter_by(part_number=pn).first()
            name = (part.part_name if part and part.part_name else "").strip()
            if not name and '名称' in headers:
                name = str(row.get('名称', '')).strip()
            qty = to_int(row.get('数量', 0)) if '数量' in headers else 0

            inv = db.query(Inventory).filter_by(line=line, part_number=pn).first()
            if inv:
                inv.quantity = qty
                inv.location = loc
                inv.part_name = name
            else:
                db.add(Inventory(line=line, part_number=pn, part_name=name, quantity=qty, location=loc))
        for l in touched_lines:
            renumber_locations(db, l)
        db.commit()

def delete_inventory_and_renumber(ids, line=None):
    if not ids:
        return 0
    with get_db() as db:
        rows = db.query(Inventory).filter(Inventory.id.in_(ids)).all()
        lines = {r.line or "1线" for r in rows}
        if line:
            lines.add(line)
        count = len(rows)
        db.query(Inventory).filter(Inventory.id.in_(ids)).delete(synchronize_session=False)
        db.flush()
        for l in lines:
            renumber_locations(db, l)
        db.commit()
        return count

def get_inventory_page(line="1线", keyword="", search_type="料号", page=1, size=PAGE_SIZE):
    with get_db() as db:
        q = db.query(Inventory).filter(Inventory.line == line)
        if keyword:
            if search_type == "料号":
                q = q.filter(Inventory.part_number.contains(keyword))
            else:
                q = q.filter(Inventory.location.contains(keyword))
        records = q.all()
        rows = []
        for r in records:
            part = db.query(Part).filter_by(part_number=r.part_number).first()
            name = (part.part_name if part and part.part_name else (r.part_name or ""))
            rows.append({
                "id": r.id,
                "line": r.line or "1线",
                "pn": r.part_number,
                "name": name,
                "qty": r.quantity,
                "loc": r.location,
            })
        cur, total, cur_page, max_page = paginate(rows, page, size)
        return cur, total, cur_page, max_page

def get_inventory_details(item_id):
    with get_db() as db:
        r = db.query(Inventory).filter_by(id=item_id).first()
        if not r:
            return []
        part = db.query(Part).filter_by(part_number=r.part_number).first()
        name = (part.part_name if part and part.part_name else (r.part_name or ""))
        return [{
            "seq": 1,
            "line": r.line or "1线",
            "pn": r.part_number,
            "name": name,
            "loc": r.location or "",
        }]

# ---- 物料信息 ----
def import_part_csv(csv_text):
    rows = parse_csv_rows(csv_text)
    if not rows:
        raise ValueError("CSV 文件内容为空")

    headers = list(rows[0].keys())
    required = ["物料料号", "物料名称"]
    missing = [c for c in required if c not in headers]
    if missing:
        raise ValueError(f"缺少列：{missing}。当前表头：{headers}")

    dedup = {}
    order = []
    for row in rows:
        pn = str(row.get('物料料号', '')).strip()
        if not pn or pn == 'nan':
            continue
        if pn not in dedup:
            order.append(pn)
        dedup[pn] = {
            "part_number": pn,
            "part_name": str(row.get('物料名称', '')).strip(),
            "spec": str(row.get('规格', '')).strip() if '规格' in headers else '',
            "pitch": str(row.get('间距', '')).strip() if '间距' in headers else '',
            "msl": str(row.get('MSL', '')).strip() if 'MSL' in headers else '',
        }

    if not dedup:
        raise ValueError("CSV 中没有有效的物料料号")

    with get_db() as db:
        for pn in order:
            data = dedup[pn]
            part = db.query(Part).filter_by(part_number=pn).first()
            if part:
                part.part_name = data["part_name"]
                part.spec = data["spec"]
                part.pitch = data["pitch"]
                part.msl = data["msl"]
            else:
                db.add(Part(**data))
        db.commit()

def get_part_page(keyword="", page=1, size=PAGE_SIZE):
    with get_db() as db:
        q = db.query(Part)
        if keyword:
            q = q.filter(Part.part_number.contains(keyword))
        records = q.order_by(Part.id.asc()).all()
        rows = [{
            "seq": i, "id": r.id, "pn": r.part_number,
            "name": r.part_name or "", "spec": r.spec or "",
            "pitch": r.pitch or "", "msl": r.msl or "",
        } for i, r in enumerate(records, start=1)]
        cur, total, cur_page, max_page = paginate(rows, page, size)
        return cur, total, cur_page, max_page
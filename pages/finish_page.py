from datetime import date, datetime
from nicegui import ui
from core.services import get_db, get_unfinished_wo_options, get_finish_records, verify_delete_password
from core.models import FinishRecord, WorkOrder

def render():
    ui.label("成品入库").classes("text-2xl font-bold text-primary mb-2")
    state = {"page": 1}

    def load_finish():
        rows, total, page, max_page = get_finish_records(state["page"])
        finish_table.rows = rows
        finish_table.update()
        pagination.max = max_page
        pagination.value = page
        pagination.update()
        count_label.set_text(f"共 {total} 条，每页 25 条")

    def add_finish():
        wo_map = get_unfinished_wo_options()
        options = list(wo_map.keys())
        if not options:
            return ui.notify("当前没有未完结工单", type="warning")

        with ui.dialog() as dlg, ui.card().classes("w-[420px]"):
            ui.label("新增成品入库").classes("font-bold text-lg")
            name_sel = ui.select(options, label="成品名称（未完结工单）").classes("w-full")
            prod_disp = ui.input(label="成品料号", value="").props("readonly").classes("w-full")
            wo_disp = ui.input(label="工单号", value="").props("readonly").classes("w-full")
            qty_inp = ui.number(label="数量", value=None, format="%.0f").classes("w-full")
            op_inp = ui.input(label="操作人").classes("w-full")
            date_inp = ui.input(label="入库日期", value=str(date.today())).props("type=date").classes("w-full")

            def on_select(e):
                info = wo_map.get(e.value)
                if info:
                    prod_disp.value = info["product_number"] or ""
                    wo_disp.value = info["wo_number"] or ""

            name_sel.on_value_change(on_select)

            def save():
                if not name_sel.value: return ui.notify("请选择成品名称", type="warning")
                qty_val = qty_inp.value
                if qty_val is None or int(qty_val) <= 0:
                    return ui.notify("请手动填写数量且大于 0", type="warning")

                info = wo_map[name_sel.value]
                wo_no = info["wo_number"]
                qty = int(qty_val)

                with get_db() as db:
                    wo = db.query(WorkOrder).filter_by(wo_number=wo_no).first()
                    if not wo:
                        return ui.notify("找不到对应工单", type="negative")
                    now = datetime.now()
                    finish_no = f"FG{now.strftime('%Y%m%d%H%M%S')}"
                    db.add(FinishRecord(
                        finish_no=finish_no, wo_number=wo.wo_number, line=wo.line,
                        product_number=wo.product_number, product_name=wo.product_name,
                        finish_qty=qty, operator=op_inp.value or "",
                        biz_date=date_inp.value or str(date.today()),
                        created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
                    ))
                    total_finished = sum(
                        r.finish_qty for r in db.query(FinishRecord).filter_by(wo_number=wo.wo_number).all()
                    ) + qty
                    if total_finished >= (wo.plan_qty or 0) and wo.plan_qty:
                        wo.status = "已完成"
                    db.commit()
                ui.notify("入库成功", type="positive")
                state["page"] = 1
                dlg.close(); load_finish()

            ui.button("保存", on_click=save).props("color=primary mt-2")
        dlg.open()

    def ask_delete_password(on_ok):
        with ui.dialog() as dlg, ui.card().classes("w-[360px]"):
            ui.label("请输入删除密码").classes("font-bold text-base")
            pwd_inp = ui.input(label="密码", password=True, password_toggle_button=True).classes("w-full")
            err = ui.label("").classes("text-sm text-red-500")
            def confirm():
                if not verify_delete_password(pwd_inp.value):
                    err.set_text("密码错误")
                    return
                dlg.close()
                on_ok()
            with ui.row().classes("w-full justify-end gap-2 mt-3"):
                ui.button("取消", on_click=dlg.close).props("flat")
                ui.button("确认删除", on_click=confirm).props("color=red")
        dlg.open()

    def del_finish():
        ids = [r["id"] for r in finish_table.selected]
        if not ids:
            return ui.notify("请先勾选要删除的入库记录", type="warning")

        def do_del():
            with get_db() as db:
                db.query(FinishRecord).filter(FinishRecord.id.in_(ids)).delete(synchronize_session=False)
                db.commit()
            ui.notify("删除成功", type="positive")
            load_finish()
        ask_delete_password(do_del)

    with ui.row().classes("items-center gap-3 mb-3"):
        ui.button("新增成品入库", on_click=add_finish).props("dense color=primary")
        ui.button("删除", on_click=del_finish).props("dense color=red")

    finish_table = ui.table(
        columns=[
            {"name":"no","label":"入库单号","field":"no"},
            {"name":"wo","label":"工单号","field":"wo"},
            {"name":"line","label":"线体","field":"line"},
            {"name":"prod","label":"成品编码","field":"prod"},
            {"name":"name","label":"成品名称","field":"name"},
            {"name":"qty","label":"入库数量","field":"qty","align":"right"},
            {"name":"op","label":"操作人","field":"op"},
            {"name":"date","label":"入库日期","field":"date"},
        ],
        rows=[], row_key="id", selection="multiple"
    ).classes("w-full")

    with ui.row().classes("items-center gap-3 mt-3"):
        pagination = ui.pagination(1, 1, direction_links=True).props("max-pages=5")
        pagination.on_value_change(lambda e: (state.update({"page": e.value}), load_finish()))
        count_label = ui.label("").classes("text-xs text-gray-500")

    load_finish()
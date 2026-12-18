from datetime import date
from nicegui import ui
from core.services import get_db, get_wo_records, verify_delete_password
from core.models import WorkOrder

def render():
    ui.label("工单管理").classes("text-2xl font-bold text-primary mb-2")
    state = {"page": 1}

    def load_wo():
        rows, total, page, max_page = get_wo_records(state["page"])
        wo_table.rows = rows
        wo_table.update()
        pagination.max = max_page
        pagination.value = page
        pagination.update()
        count_label.set_text(f"共 {total} 条，每页 25 条")

    def add_wo():
        with ui.dialog() as dlg, ui.card().classes("w-[600px] p-4"):
            ui.label("新增工单").classes("font-bold text-lg mb-2")
            l = ui.select(["1线", "2线"], label="线体", value="1线").classes("w-full")
            w = ui.input(label="工单号").classes("w-full")
            p = ui.input(label="成品编码").classes("w-full")
            n = ui.input(label="成品名称").classes("w-full")
            q = ui.number(label="计划数量", value=1).classes("w-full")
            d = ui.input(label="日期", value=str(date.today())).props("type=date").classes("w-full")

            def save():
                if not w.value:
                    return ui.notify("工单号不能为空", type="warning")
                with get_db() as db:
                    if db.query(WorkOrder).filter_by(wo_number=w.value).first():
                        return ui.notify("工单号已存在", type="negative")
                    db.add(WorkOrder(
                        wo_number=w.value, line=l.value, product_number=p.value,
                        product_name=n.value, plan_qty=int(q.value), produce_date=d.value
                    ))
                    db.commit()
                ui.notify("创建成功")
                dlg.close()
                load_wo()

            with ui.row().classes("w-full justify-end gap-2 mt-4"):
                ui.button("取消", on_click=dlg.close).props("flat")
                ui.button("保存", on_click=save).props("color=primary")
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

    def del_wo():
        ids = [r["id"] for r in wo_table.selected]
        if not ids:
            return ui.notify("请先勾选要删除的工单", type="warning")

        def do_del():
            with get_db() as db:
                db.query(WorkOrder).filter(WorkOrder.id.in_(ids)).delete(synchronize_session=False)
                db.commit()
            ui.notify("删除成功", type="positive")
            load_wo()
        ask_delete_password(do_del)

    with ui.row().classes("items-center gap-3 mb-3"):
        ui.button("新增工单", on_click=add_wo).props("dense color=primary")
        ui.button("删除", on_click=del_wo).props("dense color=red")

    wo_table = ui.table(
        columns=[
            {"name": "wo", "label": "工单号", "field": "wo"},
            {"name": "line", "label": "线体", "field": "line"},
            {"name": "prod", "label": "成品编码", "field": "prod"},
            {"name": "name", "label": "成品名称", "field": "name"},
            {"name": "qty", "label": "数量", "field": "qty", "align": "right"},
            {"name": "not_in_qty", "label": "未入库数量", "field": "not_in_qty", "align": "right"},
            {"name": "date", "label": "日期", "field": "date"},
            {"name": "status", "label": "状态", "field": "status"},
        ],
        rows=[], row_key="id", selection="multiple"
    ).classes("w-full")

    with ui.row().classes("items-center gap-3 mt-3"):
        pagination = ui.pagination(1, 1, direction_links=True).props("max-pages=5")
        pagination.on_value_change(lambda e: (state.update({"page": e.value}), load_wo()))
        count_label = ui.label("").classes("text-xs text-gray-500")

    load_wo()
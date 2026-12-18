from nicegui import ui
import pandas as pd

from core.services import (
    get_db, import_inventory_csv, get_inventory_page,
    get_inventory_details, delete_inventory_and_renumber, verify_delete_password
)
from core.models import Inventory, Part
from utils import export_to_csv, download_template

def render():
    ui.label("库存管理").classes("text-2xl font-bold text-primary mb-2")
    state = {"line": "1线", "page": 1, "search_type": "料号"}

    def load_inv():
        rows, total, page, max_page = get_inventory_page(
            state["line"], inv_search.value or "", state["search_type"], state["page"]
        )
        inv_table.rows = rows
        inv_table.update()
        pagination.max = max_page
        pagination.value = page
        pagination.update()
        count_label.set_text(f"共 {total} 条，每页 25 条")

    def switch_line(line):
        state["line"] = line
        state["page"] = 1
        # 选中：深色实心；未选中：白底描边
        btn1.props("dense color=blue-9 unelevated" if line == "1线" else "outline dense color=grey-8")
        btn2.props("dense color=blue-9 unelevated" if line == "2线" else "outline dense color=grey-8")
        load_inv()

    def on_search_type(e):
        state["search_type"] = e.value or "料号"
        state["page"] = 1
        load_inv()

    def show_details(e):
        rows = get_inventory_details(e.args["id"])
        with ui.dialog() as dlg, ui.card().classes("w-[640px]"):
            ui.label(f"库存详情 - {e.args['pn']}").classes("text-lg font-bold mb-2")
            cols = [
                {"name": "seq", "label": "序号", "field": "seq", "align": "center"},
                {"name": "line", "label": "线体名称", "field": "line", "align": "center"},
                {"name": "pn", "label": "物料料号", "field": "pn"},
                {"name": "name", "label": "名称", "field": "name"},
                {"name": "loc", "label": "库位", "field": "loc"},
            ]
            ui.table(columns=cols, rows=rows).classes("w-full")
            ui.button("关闭", on_click=dlg.close).props("flat")
        dlg.open()

    def up_inv():
        with ui.dialog() as dlg, ui.card().classes("w-[460px]"):
            ui.label("导入库存 CSV").classes("font-bold text-lg")
            with ui.row().classes("items-center gap-2"):
                ui.label("表头：线体, 物料编码, 库位").classes("text-xs text-gray-500")
                ui.button("下载模板", on_click=lambda: download_template('inv')).props("flat dense size=sm color=primary")
            status_label = ui.label("").classes("text-sm text-red-500")
            html_input_id = "csv_upload_inv"
            ui.add_body_html(f'<input type="file" id="{html_input_id}" accept=".csv" style="display:none" />')

            def trigger_file():
                ui.run_javascript(f"document.getElementById('{html_input_id}').click();")

            ui.button("选择 CSV 文件并导入", on_click=trigger_file).props("color=primary icon=upload_file").classes("w-full")

            def on_inv_csv(e):
                try:
                    import_inventory_csv(e.args.get('text', ''))
                    ui.notify("导入成功", type="positive")
                    state["page"] = 1
                    dlg.close(); load_inv()
                except Exception as ex:
                    status_label.set_text(f"导入失败：{ex}")
                    ui.notify(f"导入失败：{ex}", type="negative")

            ui.on('csv_content_inv', on_inv_csv)

            async def bind_inv():
                await ui.context.client.connected()
                ui.run_javascript(f"""
                    const inp = document.getElementById('{html_input_id}');
                    if (inp && !inp._bound) {{
                        inp._bound = true;
                        inp.addEventListener('change', (ev) => {{
                            const file = ev.target.files[0];
                            if (!file) return;
                            const reader = new FileReader();
                            reader.onload = () => {{
                                const buf = new Uint8Array(reader.result);
                                let text = '';
                                try {{ text = new TextDecoder('utf-8', {{ fatal: true }}).decode(buf); }}
                                catch(e) {{ text = new TextDecoder('gbk').decode(buf); }}
                                emitEvent('csv_content_inv', {{ text: text, name: file.name }});
                            }};
                            reader.readAsArrayBuffer(file);
                        }});
                    }}
                """)
            ui.timer(0.3, bind_inv, once=True)
            with ui.row().classes("w-full justify-end mt-2"):
                ui.button("关闭", on_click=dlg.close).props("flat")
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

    def del_inv():
        ids = [r["id"] for r in inv_table.selected]
        if not ids:
            return ui.notify("请先勾选要删除的库存记录", type="warning")

        def do_del():
            cnt = delete_inventory_and_renumber(ids, state["line"])
            ui.notify(f"删除成功（{cnt} 条），库位流水号已自动重排", type="positive")
            load_inv()
        ask_delete_password(do_del)

    def export_inv():
        with get_db() as db:
            records = db.query(Inventory).filter(Inventory.line == state["line"]).all()
            if not records: return ui.notify("无数据", type="warning")
            rows = []
            for r in records:
                part = db.query(Part).filter_by(part_number=r.part_number).first()
                name = (part.part_name if part and part.part_name else (r.part_name or ""))
                rows.append({
                    "线体": r.line or "1线",
                    "物料编码": r.part_number,
                    "名称": name,
                    "库位": r.location,
                })
            df = pd.DataFrame(rows)
            export_to_csv(df, f"{state['line']}_库存数据.csv")

    with ui.row().classes("items-center gap-2 mb-3 flex-wrap"):
        btn1 = ui.button("1线", on_click=lambda: switch_line("1线")).props("outline dense")
        btn2 = ui.button("2线", on_click=lambda: switch_line("2线")).props("outline dense")
        search_type_sel = ui.select(
            ["料号", "库位"], value="料号", label="搜索方式"
        ).props("outlined dense").classes("w-28")
        search_type_sel.on_value_change(on_search_type)
        inv_search = ui.input(placeholder="搜索关键字").props("outlined dense clearable").classes("w-48")
        ui.button("查询", on_click=lambda: (state.update({"page": 1}), load_inv())).props("dense color=primary")
        ui.button("导入", on_click=up_inv).props("dense color=green")
        ui.button("导出", on_click=export_inv).props("dense color=purple")
        ui.button("删除", on_click=del_inv).props("dense color=red")

    inv_table = ui.table(
        columns=[
            {"name": "pn", "label": "料号", "field": "pn"},
            {"name": "name", "label": "名称", "field": "name"},
            {"name": "loc", "label": "库位", "field": "loc"},
            {"name": "actions", "label": "操作", "field": "actions", "align": "center"},
        ],
        rows=[], row_key="id", selection="multiple"
    ).classes("w-full")
    inv_table.add_slot('body-cell-actions', '''
        <q-td :props="props">
            <q-btn size="sm" color="primary" flat label="查看" @click="() => $parent.$emit('view', props.row)" />
        </q-td>
    ''')
    inv_table.on('view', show_details)

    with ui.row().classes("items-center gap-3 mt-3"):
        pagination = ui.pagination(1, 1, direction_links=True).props("max-pages=5")
        pagination.on_value_change(lambda e: (state.update({"page": e.value}), load_inv()))
        count_label = ui.label("").classes("text-xs text-gray-500")

    switch_line("1线")
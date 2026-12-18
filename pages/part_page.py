from nicegui import ui
import pandas as pd

from core.services import get_db, import_part_csv, get_part_page
from core.models import Part
from utils import export_to_csv, download_template

def render():
    ui.label("物料信息").classes("text-2xl font-bold text-primary mb-2")
    state = {"page": 1}

    def load_part():
        rows, total, page, max_page = get_part_page(part_search.value or "", state["page"])
        part_table.rows = rows
        part_table.update()
        pagination.max = max_page
        pagination.value = page
        pagination.update()
        count_label.set_text(f"共 {total} 条，每页 25 条")

    def up_part():
        with ui.dialog() as dlg, ui.card().classes("w-[460px]"):
            ui.label("导入物料信息 CSV").classes("font-bold text-lg")
            with ui.row().classes("items-center gap-2"):
                ui.label("表头：物料料号, 物料名称, 规格, 间距, MSL").classes("text-xs text-gray-500")
                ui.button("下载模板", on_click=lambda: download_template('part')).props("flat dense size=sm color=primary")
            status_label = ui.label("").classes("text-sm text-red-500")
            html_input_id = "csv_upload_part"
            ui.add_body_html(f'<input type="file" id="{html_input_id}" accept=".csv" style="display:none" />')

            def trigger_file():
                ui.run_javascript(f"document.getElementById('{html_input_id}').click();")

            ui.button("选择 CSV 文件并导入", on_click=trigger_file).props("color=primary icon=upload_file").classes("w-full")

            def on_part_csv(e):
                try:
                    import_part_csv(e.args.get('text', ''))
                    ui.notify("物料信息导入成功（重复料号已覆盖）", type="positive")
                    state["page"] = 1
                    dlg.close(); load_part()
                except Exception as ex:
                    status_label.set_text(f"导入失败：{ex}")
                    ui.notify(f"导入失败：{ex}", type="negative")

            ui.on('csv_content_part', on_part_csv)

            async def bind_part():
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
                                emitEvent('csv_content_part', {{ text: text, name: file.name }});
                            }};
                            reader.readAsArrayBuffer(file);
                        }});
                    }}
                """)
            ui.timer(0.3, bind_part, once=True)
            with ui.row().classes("w-full justify-end mt-2"):
                ui.button("关闭", on_click=dlg.close).props("flat")
        dlg.open()

    def export_part():
        with get_db() as db:
            records = db.query(Part).order_by(Part.id.asc()).all()
            if not records: return ui.notify("无数据", type="warning")
            df = pd.DataFrame([{
                "序号": i, "物料料号": r.part_number, "物料名称": r.part_name or "",
                "规格": r.spec or "", "间距": r.pitch or "", "MSL": r.msl or "",
            } for i, r in enumerate(records, start=1)])
            export_to_csv(df, "物料信息导出.csv")

    with ui.row().classes("items-center gap-2 mb-3 flex-wrap"):
        part_search = ui.input(placeholder="搜索料号").props("outlined dense clearable").classes("w-48")
        ui.button("查询", on_click=lambda: (state.update({"page": 1}), load_part())).props("dense color=primary")
        ui.button("导入", on_click=up_part).props("dense color=green")
        ui.button("导出", on_click=export_part).props("dense color=purple")

    part_table = ui.table(
        columns=[
            {"name": "seq", "label": "序号", "field": "seq", "align": "center"},
            {"name": "pn", "label": "物料料号", "field": "pn"},
            {"name": "name", "label": "物料名称", "field": "name"},
            {"name": "spec", "label": "规格", "field": "spec"},
            {"name": "pitch", "label": "间距", "field": "pitch"},
            {"name": "msl", "label": "MSL", "field": "msl"},
        ],
        rows=[], row_key="id"
    ).classes("w-full")

    with ui.row().classes("items-center gap-3 mt-3"):
        pagination = ui.pagination(1, 1, direction_links=True).props("max-pages=5")
        pagination.on_value_change(lambda e: (state.update({"page": e.value}), load_part()))
        count_label = ui.label("").classes("text-xs text-gray-500")

    load_part()
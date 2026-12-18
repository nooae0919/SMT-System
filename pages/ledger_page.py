import time
from datetime import date
from nicegui import ui
import pandas as pd

from core.services import (
    get_db, import_ledger_csv, get_ledger_records_page, get_ledger_details,
    get_carry_source, get_ledger_records, delete_ledger_details_by_condition,
    prev_year_month, get_ledger_all_records
)
from core.models import MaterialLedger
from utils import export_to_csv, download_template

state = {"line": "1线", "ym": date.today().strftime("%Y-%m"), "page": 1}
_upload_busy = {"flag": False, "last_sig": "", "last_ts": 0.0}


def render():
    state["page"] = 1
    ui.label("物料台账").classes("text-2xl font-bold text-primary mb-2")

    def load_ledger():
        rows, total, page, max_page = get_ledger_records_page(
            state["line"], state["ym"], search_inp.value or "", state["page"]
        )
        ledger_table.rows = rows
        ledger_table.update()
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
        load_ledger()

    def show_details(e):
        lid = e.args['id']
        if isinstance(lid, str) and lid.startswith("carry_"):
            prev_id = int(lid.replace("carry_", ""))
            src = get_carry_source(prev_id)
            with ui.dialog() as dlg, ui.card().classes("w-[600px]"):
                ui.label(f"明细流水 - {e.args['pn']}").classes("text-lg font-bold")
                ui.label(
                    f"本月无收发退损记录；上月结余承接自 {src.year_month} 期末库存：{src.closing_qty}"
                ).classes("text-sm text-gray-600 mt-2")
                ui.button("关闭", on_click=dlg.close).props("flat mt-2")
            dlg.open()
            return

        details = get_ledger_details(lid, state["ym"])
        with ui.dialog() as dlg, ui.card().classes("w-[720px]"):
            ui.label(f"明细流水 - {e.args['pn']}（{state['ym']}）").classes("text-lg font-bold mb-2")
            cols = [
                {"name": "seq", "label": "序号", "field": "seq", "align": "center"},
                {"name": "type", "label": "动作", "field": "type", "align": "center"},
                {"name": "qty", "label": "数量", "field": "qty", "align": "right"},
                {"name": "remark", "label": "备注", "field": "remark"},
                {"name": "updated_at", "label": "更新时间", "field": "updated_at"},
            ]
            rows = [{
                "seq": i, "type": d.action_type, "qty": d.qty,
                "remark": d.remark or "", "updated_at": d.updated_at or "",
            } for i, d in enumerate(details, start=1)]
            ui.table(columns=cols, rows=rows).classes("w-full")
            ui.button("关闭", on_click=dlg.close).props("flat")
        dlg.open()

    def open_upload():
        with ui.dialog() as dlg, ui.card().classes("w-[460px]"):
            ui.label("导入 CSV").classes("font-bold text-lg")
            ui.label("自动识别领料/退料；线体以 CSV 中的‘线体’列为准").classes("text-xs text-gray-500")
            up_ym = ui.input(label="年月", value=state["ym"]).props("type=month outlined dense").classes("w-full")
            with ui.row().classes("items-center gap-2"):
                ui.label("下载模板：").classes("text-xs text-gray-500")
                ui.button("领料模板", on_click=lambda: download_template('issue')).props("flat dense size=sm color=primary")
                ui.button("退料模板", on_click=lambda: download_template('return')).props("flat dense size=sm color=primary")

            status_label = ui.label("").classes("text-sm text-red-500")
            input_id = "global_csv_input_ledger"
            event_name = "global_csv_content_ledger"
            ui.add_body_html(f'<input type="file" id="{input_id}" accept=".csv" style="display:none" />')

            btn_upload = ui.button("选择 CSV 文件并导入").props("color=primary icon=upload_file").classes("w-full")

            def trigger_file():
                if _upload_busy["flag"]:
                    return
                ui.run_javascript(f"""
                    const inp = document.getElementById('{input_id}');
                    if (inp) {{
                        inp.value = '';
                        inp.onchange = null;
                        inp.click();
                    }}
                """)

            btn_upload.on_click(trigger_file)

            def on_csv_event(e):
                if _upload_busy["flag"]:
                    return
                try:
                    text = e.args.get('text', '')
                    sig = f"{up_ym.value}|{len(text)}|{hash(text)}"
                    now = time.time()
                    if sig == _upload_busy["last_sig"] and now - _upload_busy["last_ts"] < 2.0:
                        return
                    _upload_busy["flag"] = True
                    _upload_busy["last_sig"] = sig
                    _upload_busy["last_ts"] = now

                    btn_upload.disable()
                    import_ledger_csv(state["line"], up_ym.value, text)
                    state["ym"] = up_ym.value
                    state["page"] = 1
                    ui.notify("导入成功", type="positive")
                    dlg.close()
                    load_ledger()
                except Exception as ex:
                    status_label.set_text(f"导入失败：{ex}")
                    ui.notify(f"导入失败：{ex}", type="negative")
                finally:
                    _upload_busy["flag"] = False
                    try:
                        btn_upload.enable()
                    except Exception:
                        pass

            ui.on(event_name, on_csv_event)

            async def bind_global_listener():
                await ui.context.client.connected()
                ui.run_javascript(f"""
                    (function() {{
                        const inp = document.getElementById('{input_id}');
                        if (!inp) return;
                        if (inp.dataset.bound === '1') return;
                        inp.dataset.bound = '1';
                        inp.addEventListener('change', (ev) => {{
                            const file = ev.target.files[0];
                            if (!file) return;
                            const reader = new FileReader();
                            reader.onload = () => {{
                                const buf = new Uint8Array(reader.result);
                                let text = '';
                                try {{ text = new TextDecoder('utf-8', {{ fatal: true }}).decode(buf); }}
                                catch(e) {{ text = new TextDecoder('gbk').decode(buf); }}
                                emitEvent('{event_name}', {{ text: text, name: file.name }});
                                ev.target.value = '';
                            }};
                            reader.readAsArrayBuffer(file);
                        }});
                    }})();
                """)

            ui.timer(0.2, bind_global_listener, once=True)

            with ui.row().classes("w-full justify-end mt-2"):
                ui.button("关闭", on_click=dlg.close).props("flat")
        dlg.open()

    def export_ledger():
        try:
            rows = get_ledger_all_records(state["line"], state["ym"], "")
            if not rows:
                return ui.notify("无数据可导出", type="warning")
            export_rows = [{
                "序号": r["seq"],
                "线体名称": r["line_name"],
                "物料编码": r["pn"],
                "名称": r["name"],
                "上月结余": r["last"],
                "发出数": r["out"],
                "收入数": r["in"],
                "总退仓": r["ret"],
                "总损耗": r["loss"],
                "库存数量": r["close"],
            } for r in rows]
            df = pd.DataFrame(export_rows)
            export_to_csv(df, f"{state['line']}_{state['ym']}_台账.csv")
        except Exception as ex:
            ui.notify(f"导出失败：{ex}", type="negative")

    def open_delete():
        with ui.dialog() as dlg, ui.card().classes("w-[420px]"):
            ui.label("删除台账数据").classes("font-bold text-lg")
            ui.label(f"当前年月：{state['ym']}（按备注+更新时间匹配，不限制线体）").classes("text-xs text-gray-500")
            remark_inp = ui.input(label="备注（必填）").classes("w-full")
            time_inp = ui.input(label="更新时间（必填，如 2026-12-15 10:30:00）").classes("w-full")
            pwd_inp = ui.input(label="删除密码（必填）", password=True, password_toggle_button=True).classes("w-full")
            err = ui.label("").classes("text-sm text-red-500")

            def confirm():
                try:
                    cnt = delete_ledger_details_by_condition(
                        state["ym"],
                        remark_inp.value, time_inp.value, pwd_inp.value
                    )
                    ui.notify(f"已删除 {cnt} 条匹配明细并重算结余", type="positive")
                    dlg.close()
                    load_ledger()
                except Exception as ex:
                    err.set_text(str(ex))
                    ui.notify(str(ex), type="negative")

            with ui.row().classes("w-full justify-end gap-2 mt-3"):
                ui.button("取消", on_click=dlg.close).props("flat")
                ui.button("确认删除", on_click=confirm).props("color=red")
        dlg.open()

    with ui.row().classes("items-center gap-3 mb-3 flex-wrap"):
        ym_inp = ui.input(label="年月", value=state["ym"]).props("type=month outlined dense").classes("w-40")
        ym_inp.on_value_change(lambda e: (state.update({"ym": e.value, "page": 1}), load_ledger()))
        btn1 = ui.button("1线", on_click=lambda: switch_line("1线")).props("outline dense")
        btn2 = ui.button("2线", on_click=lambda: switch_line("2线")).props("outline dense")
        search_inp = ui.input(placeholder="搜索料号").props("outlined dense clearable").classes("w-48")
        ui.button("查询", on_click=lambda: (state.update({"page": 1}), load_ledger())).props("dense color=primary")
        ui.button("导入", on_click=open_upload).props("dense color=green")
        ui.button("导出", on_click=export_ledger).props("dense color=purple")
        ui.button("删除", on_click=open_delete).props("dense color=red")

    cols = [
        {"name": "seq", "label": "序号", "field": "seq", "align": "center"},
        {"name": "line_name", "label": "线体名称", "field": "line_name", "align": "center"},
        {"name": "pn", "label": "物料编码", "field": "pn"},
        {"name": "name", "label": "名称", "field": "name"},
        {"name": "last", "label": "上月结余", "field": "last", "align": "right"},
        {"name": "out", "label": "发出数", "field": "out", "align": "right"},
        {"name": "in", "label": "收入数", "field": "in", "align": "right"},
        {"name": "ret", "label": "总退仓", "field": "ret", "align": "right"},
        {"name": "loss", "label": "总损耗", "field": "loss", "align": "right"},
        {"name": "close", "label": "库存数量", "field": "close", "align": "right"},
        {"name": "actions", "label": "操作", "field": "actions", "align": "center"},
    ]
    ledger_table = ui.table(columns=cols, rows=[], row_key="id").classes("w-full")
    ledger_table.add_slot('body-cell-actions', '''
        <q-td :props="props">
            <q-btn size="sm" color="primary" flat label="查看" @click="() => $parent.$emit('view', props.row)" />
        </q-td>
    ''')
    ledger_table.on('view', show_details)

    with ui.row().classes("items-center gap-3 mt-3"):
        pagination = ui.pagination(1, 1, direction_links=True).props("max-pages=5")
        pagination.on_value_change(lambda e: (state.update({"page": e.value}), load_ledger()))
        count_label = ui.label("").classes("text-xs text-gray-500")

    switch_line(state["line"])
import sys
import os
from nicegui import ui
from pages.ledger_page import render as render_ledger
from pages.wo_page import render as render_wo
from pages.finish_page import render as render_finish
from pages.inventory_page import render as render_inventory
from pages.part_page import render as render_part

# 修复 PyInstaller --noconsole 模式下 sys.stdout/sys.stderr 为 None 的问题
if sys.stdout is None or sys.stderr is None:
    _devnull = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = _devnull
    if sys.stderr is None:
        sys.stderr = _devnull

@ui.page('/')
def main_page():
    with ui.column().classes("w-full p-4 gap-4"):
        with ui.row().classes("w-full items-center gap-3 bg-gray-100 p-3 rounded"):
            btn_ledger = ui.button("物料台账")
            btn_wo = ui.button("工单管理")
            btn_finish = ui.button("成品入库")
            btn_inv = ui.button("库存管理")
            btn_part = ui.button("物料信息")

        content = ui.column().classes("w-full")

        def highlight(which):
            btn_ledger.props("color=primary" if which == "ledger" else "outline")
            btn_wo.props("color=primary" if which == "wo" else "outline")
            btn_finish.props("color=primary" if which == "finish" else "outline")
            btn_inv.props("color=primary" if which == "inv" else "outline")
            btn_part.props("color=primary" if which == "part" else "outline")

        def switch(which):
            content.clear()
            with content:
                if which == "ledger":
                    render_ledger()
                elif which == "wo":
                    render_wo()
                elif which == "finish":
                    render_finish()
                elif which == "inv":
                    render_inventory()
                elif which == "part":
                    render_part()
            highlight(which)

        btn_ledger.on_click(lambda: switch("ledger"))
        btn_wo.on_click(lambda: switch("wo"))
        btn_finish.on_click(lambda: switch("finish"))
        btn_inv.on_click(lambda: switch("inv"))
        btn_part.on_click(lambda: switch("part"))

        switch("ledger")

ui.run(title="SMT 系统", port=8080, reload=False)
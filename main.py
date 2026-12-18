from nicegui import ui

from pages.ledger_page import render as render_ledger
from pages.wo_page import render as render_wo
from pages.finish_page import render as render_finish
from pages.inventory_page import render as render_inventory
from pages.part_page import render as render_part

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
            # 选中：深色实心；未选中：白底描边
            btn_ledger.props("color=blue-9 unelevated" if which == "ledger" else "outline color=grey-8")
            btn_wo.props("color=blue-9 unelevated" if which == "wo" else "outline color=grey-8")
            btn_finish.props("color=blue-9 unelevated" if which == "finish" else "outline color=grey-8")
            btn_inv.props("color=blue-9 unelevated" if which == "inv" else "outline color=grey-8")
            btn_part.props("color=blue-9 unelevated" if which == "part" else "outline color=grey-8")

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
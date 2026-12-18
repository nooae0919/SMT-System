# app.py
import os
import sys

# 以 exe 所在目录作为项目根目录
BASE_DIR = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, 'frozen', False) \
    else os.path.dirname(os.path.abspath(__file__))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.chdir(BASE_DIR)

# ---- 关键修复：无控制台模式下 sys.stdout/sys.stderr 为 None ----
# Uvicorn 的日志格式器会调用 sys.stdout.isatty()，对 None 调用会崩溃。
if sys.stdout is None or sys.stderr is None:
    _devnull = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = _devnull
    if sys.stderr is None:
        sys.stderr = _devnull

from nicegui import ui

# 直接导入 main.py，触发其内部的 ui.run(...)
import main  # noqa: F401
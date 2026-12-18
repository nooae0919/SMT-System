# app.py
import os
import sys

# 以 exe 所在目录作为项目根目录（pyinstaller 打包后 sys.executable 是 exe 路径）
BASE_DIR = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, 'frozen', False) \
    else os.path.dirname(os.path.abspath(__file__))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.chdir(BASE_DIR)

from nicegui import ui

# 直接导入 main.py，触发其内部的 ui.run(...)
# 注意：main.py 里必须保留 ui.run(...) 这一行
import main  # noqa: F401
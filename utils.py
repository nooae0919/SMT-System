import os
import tempfile
import pandas as pd
from nicegui import ui

def export_to_csv(df: pd.DataFrame, filename: str):
    if not filename.endswith('.csv'):
        filename += '.csv'
    # 生成 CSV 字节流（带 BOM，Excel 打开中文不乱码）
    csv_bytes = df.to_csv(index=False, quoting=1, lineterminator='\n').encode('utf-8-sig')
    ui.download(csv_bytes, filename)
    ui.notify(f'{filename} 导出成功', type='positive')

def download_template(template_type: str):
    if template_type == 'issue':
        # 序号右侧增加线体
        df = pd.DataFrame([
            {"序号": 1, "线体": "1线", "物料料号": "JM0101030002", "发料数量": 50, "收料数量": 100, "备注": "示例数据"}
        ])
        filename = "领料导入模板.csv"
    elif template_type == 'return':
        # 序号右侧增加线体
        df = pd.DataFrame([
            {"序号": 1, "线体": "1线", "物料料号": "JM0101030002", "退料数量": 10, "损耗数量": 2, "备注": "示例数据"}
        ])
        filename = "退料导入模板.csv"
    elif template_type == 'part':
        df = pd.DataFrame([
            {"物料料号": "JM0101030002", "物料名称": "贴片电阻", "规格": "0603", "间距": "2mm", "MSL": "1"}
        ])
        filename = "物料信息导入模板.csv"
    else:
        df = pd.DataFrame([
            {"线体": "1线", "物料编码": "JM0101030002", "库位": "A-01"}
        ])
        filename = "库存导入模板.csv"
    export_to_csv(df, filename)
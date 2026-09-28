# report_config_tool/dialogs/report_content_editor_dialog.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/report_content_editor_dialog.py`
- **类型**: 别名索引（源文件不存在）
- **用途**: 记录 ReportContentEditorDialog 类的实际位置

## 说明
`report_content_editor_dialog.py` 源文件 **不存在**。`ReportContentEditorDialog` 类实际定义在:

- **实际路径**: `Fastapi/report_config_tool/dialogs/report_content_editor.py`

该类通过 `dialogs/__init__.py` 从 `.report_content_editor` 模块导入并导出:

```python
from .report_content_editor import ReportContentEditorDialog
```

## 类引用
请参阅 `Fastapi/report_config_tool/dialogs/report_content_editor_index.md` 获取 `ReportContentEditorDialog` 类的完整文档。

### 类签名
```python
class ReportContentEditorDialog(QDialog):
    def __init__(self, line_name, db_table, config_data, api_server_config=None, parent=None)
```

### 主要功能
- 多页面报表内容编辑
- 列选择（从API动态加载）
- 计算列管理（公式输入）
- 自定义显示名称
- CSV/PDF分离配置

## 依赖
- PyQt6
- `FormulaInputDialog`

*索引更新时间: 2026-03-19*

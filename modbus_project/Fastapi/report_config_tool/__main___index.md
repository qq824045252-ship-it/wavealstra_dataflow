# report_config_tool/__main__.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/__main__.py`
- **类型**: 模块入口文件
- **用途**: 支持 `python -m report_config_tool` 方式运行
- **行数**: 9行

## 功能描述
允许使用 `python -m report_config_tool` 命令直接运行报表配置工具。

## 代码实现
```python
from .main_window import main

if __name__ == "__main__":
    main()
```

## 使用方法

### 命令行运行
```bash
python -m report_config_tool
```

### 等效方式
```bash
python report_config_tool_app.py
```

或

```bash
python -c "from report_config_tool import main; main()"
```

## 依赖
- `.main_window.main`

## 相关文件
- `Fastapi/report_config_tool/main_window.py`
- `report_config_tool_app.py`

*索引更新时间: 2026-03-19*

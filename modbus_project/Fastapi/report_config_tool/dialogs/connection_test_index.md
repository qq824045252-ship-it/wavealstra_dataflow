# report_config_tool/dialogs/connection_test.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/connection_test.py`
- **类型**: 对话框模块
- **用途**: 连接测试结果对话框
- **行数**: 135行

## 功能描述
显示连接测试结果的对话框，包括测试统计、详细结果文本和故障排查提示。

## 类: ConnectionTestDialog(QDialog)

### 初始化
```python
def __init__(self, results: list, success_count: int, total_count: int, test_details: list = None, parent=None)
```

**参数：**
- `results` - 测试结果文本列表
- `success_count` - 成功测试数
- `total_count` - 总测试数
- `test_details` - 测试详情列表（可选），每项包含 `name`, `status`, `response_time`, `critical` 等字段
- `parent` - 父窗口

**窗口属性：**
- 标题: "连接测试结果"
- 位置/尺寸: `(250, 250, 700, 600)`

### 界面组件

#### 状态显示 (QLabel)
根据测试结果显示不同状态：
- **全部通过**: "✓ 所有测试通过"（绿色，18px粗体）
- **部分通过**: "⚠ 部分测试通过 (n/m)"（橙色）
- **全部失败**: "✗ 连接失败"（红色）

#### 统计信息 (QGroupBox "测试统计")
仅当 `test_details` 存在时显示:
- 总测试数 / 成功数 / 失败数 / 警告数
- 关键测试数 / 功能测试数
- 平均响应时间 (ms)

#### 测试详情 (QGroupBox "测试详情")
- QTextEdit 只读文本框，最小高度250px
- 等宽字体显示（优先 Consolas 9pt，备用 Courier New 9pt）

#### 故障排查提示 (QGroupBox "故障排查提示")
常见问题和解决方案：
1. 服务状态：确认FastAPI服务已启动 (python run_fastapi.py)
2. 地址配置：检查服务地址是否正确 (默认: http://127.0.0.1:8000)
3. 网络连接：确认防火墙未阻止连接，端口未被占用
4. 数据库：检查TDengine数据库是否正常运行
5. 权限：验证API认证配置是否正确
6. 日志：查看服务端日志获取详细错误信息

#### 功能按钮
- **复制测试结果** (QPushButton) - 将结果复制到剪贴板
- **确定** (QDialogButtonBox.Ok) - 关闭对话框

### 方法
```python
def copy_results(self)
```
将 `self.results_text` 复制到系统剪贴板，并显示成功提示。

## 使用示例
```python
from report_config_tool.dialogs import ConnectionTestDialog

results = ["[1/5] 正在测试: 服务健康检查", "  状态: ✓ 成功"]
test_details = [{"name": "服务健康检查", "status": "success", "response_time": 12.5, "critical": True}]
dialog = ConnectionTestDialog(results, 1, 1, test_details, parent=self)
dialog.exec()
```

## 依赖
- PyQt6: `QDialog`, `QVBoxLayout`, `QLabel`, `QGroupBox`, `QTextEdit`, `QDialogButtonBox`, `QPushButton`, `Qt`, `QFont`

*索引更新时间: 2026-03-19*

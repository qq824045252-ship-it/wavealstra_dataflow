# dialogs/table_merger.py 功能说明

## 文件定位
数据库表合并功能对话框，提供 GUI 界面将两个 TDengine 子表的数据合并到一个新子表。

## 核心功能

### 1. 表合并工作线程（TableMergeWorker）
- 继承 `QThread`，在后台执行合并操作避免阻塞 UI
- **信号机制**:
  - `progress`: 进度信息（字符串）
  - `finished`: 完成信号 `(成功, 消息)`
  - `error`: 错误信息

### 2. 合并流程
1. 连接 TDengine 数据库（兼容 `taos` 和 `taos.connection.TaosConnection`）
2. 检查源表是否存在
3. 获取源表所属的超级表（STable）
4. 比较两个源表的列结构：
   - 同超级表：直接合并全部列
   - 不同超级表但列结构兼容：合并全部列
   - 不同超级表且列结构不同：取公共列（按源表 1 顺序），忽略差异列
   - 无公共列：报错终止
5. 创建目标子表（`CREATE TABLE ... USING ... TAGS`）
6. 统计源表数据量
7. 复制数据到目标表（支持时间范围过滤）

### 3. 合并模式
- `append`: 追加模式
- `merge`: 合并模式

### 4. 对话框界面（TableMergeDialog）
- 源表 1 / 源表 2 / 目标表输入
- 合并模式选择
- 时间范围配置（可选）
- 进度条和日志显示
- 执行合并按钮

### 5. 安全特性
- 使用 `validate_sql_identifier()` 验证所有表名，防止 SQL 注入
- 源表存在性检查
- 跨超级表合并时详细报告列差异

## 主要类
- `TableMergeWorker`: 表合并工作线程（QThread 子类）

## 依赖
- PyQt6 (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QLineEdit, QComboBox, QPushButton, QLabel, QMessageBox, QProgressBar, QCheckBox, QTextEdit, QRadioButton, QButtonGroup)
- PyQt6.QtCore (Qt, QThread, pyqtSignal)
- PyQt6.QtGui (QFont)
- taos
- modbus_collector.utils.validate_sql_identifier

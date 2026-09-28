# table_merger.py 功能说明

## 文件定位
持续表合并器，用于持续监控并合并 TDengine 数据库中的两个子表数据到一个新子表。

## 核心功能

### 1. 配置管理
- 从 `modbus_config.json` 的 `table_merger` 字段读取配置
- 支持热加载：`update_config()` 线程安全地更新配置
- 默认配置：启用、合并间隔 1 秒、时间窗口 100ms

### 2. 数据库连接
- 支持 `taos` 和 `taos.connection.TaosConnection` 两种连接方式
- 自动执行 `USE database` 切换数据库
- 连接异常使用 `MERGER_DB_EXCEPTIONS` 统一捕获

### 3. 表结构获取
- `get_table_columns()`: 获取表的所有列名（排除 ts）
- `get_table_structure()`: 获取列名和完整类型定义（含长度）
- `check_table_exists()`: 检查表是否存在

### 4. 目标表创建
- `create_merged_table()`:
  - 查找源表所属的超级表（STable）
  - 提取 TAG 定义和默认值
  - 使用 `CREATE TABLE ... USING ... TAGS` 创建目标子表

### 5. 数据合并
- `merge_tables()`:
  - 支持同超级表和跨超级表合并
  - 跨超级表时自动取公共列（按源表 1 的顺序保留）
  - 列结构不兼容时报告差异并终止
  - 支持按时间范围过滤

### 6. 持续合并循环（run_continuous_merge）
- 异步循环，按配置的 `merge_interval_seconds` 执行合并
- 记录每个合并任务的最后处理时间戳，避免重复处理
- 支持优雅停止

## 主要类
- `ContinuousTableMerger`: 持续表合并器

## 依赖
- taos, threading, asyncio, datetime, json, os

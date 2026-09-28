# run_collector.py 功能说明

## 文件定位
Modbus 数据采集和表合并的独立运行脚本，用于命令行/后台方式启动采集器。

## 核心功能

### 1. 采集服务启动
- 从 `modbus_config.json` 加载配置
- 启动异步 Modbus 数据采集主循环
- 自动运行表合并功能（默认启用）

### 2. 表合并（默认启用）
- 读取配置中的 `table_merger` 字段
- 如需禁用，设置 `table_merger.enabled = false`

### 3. 异常处理
- 捕获 `KeyboardInterrupt`，优雅退出并提示"程序被用户中断"
- 捕获其他异常，打印错误信息

## 使用方式
```bash
python run_collector.py
```

## 依赖
- `modbus_collector.main` 中的 `main()` 函数

## 与 Modbus_Tool.py 的关系
- `Modbus_Tool.py` 是 GUI 控制台，可以在界面上启动采集
- `run_collector.py` 是纯命令行入口，适合后台/服务化部署

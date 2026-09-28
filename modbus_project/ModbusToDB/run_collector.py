"""
Modbus数据采集和表合并运行脚本

功能：
1. 从Modbus设备采集数据并存储到TDengine
2. 自动运行表合并（默认启用）

配置文件：modbus_config.json
- 表合并配置在 table_merger 字段中
- 合并功能默认启用，如需禁用请设置 table_merger.enabled = false
"""
import sys
import os
import asyncio

# Ensure the current directory is in the python path
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from modbus_collector.main import main

if __name__ == "__main__":
    print("=" * 60)
    print(" " * 12 + "Modbus采集 + 表合并系统")
    print("=" * 60)
    print("功能:")
    print("  1. Modbus设备数据采集")
    print("  2. 表合并（默认启用）")
    print("=" * 60)
    print()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"程序运行出错: {e}")

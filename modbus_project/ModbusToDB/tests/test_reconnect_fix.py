"""验证 Modbus 设备夜间关机后重连修复的测试脚本"""
import asyncio
import sys
import types
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# --- 安装依赖桩 ---
pymodbus_module = types.ModuleType("pymodbus")
pymodbus_client_module = types.ModuleType("pymodbus.client")

class FakeResponse:
    def __init__(self, registers=None, is_error=False):
        self._registers = registers or []
        self._is_error = is_error

    def isError(self):
        return self._is_error

    @property
    def registers(self):
        return self._registers

class FakeAsyncModbusTcpClient:
    """模拟设备开机后 TCP 连接成功但 Modbus 服务未就绪的场景"""
    
    _call_count = 0
    
    # 类属性：控制 read_holding_registers 是否失败
    _read_should_fail = False
    
    def __init__(self, ip, port=502, timeout=1.0, retries=1, reconnect_delay=0, reconnect_delay_max=0):
        self.ip = ip
        self.port = port
        self.connected = False
        self.transport = types.SimpleNamespace()
        self.transport.close = lambda: None
        
    async def connect(self):
        # 模拟 TCP 握手成功（操作系统网络栈就绪）
        self.connected = True
        return True
        
    async def read_holding_registers(self, address, count=1, device_id=1):
        FakeAsyncModbusTcpClient._call_count += 1
        if address == 0:
            # 健康检查地址（get_connection 中硬编码为 0）：始终通过
            return FakeResponse(registers=[0])
        if self._read_should_fail:
            # 模拟 Modbus 服务未就绪：抛出异常
            raise ConnectionResetError("模拟设备 Modbus 服务未就绪")
        # 正常响应
        return FakeResponse(registers=[42])
        
    def close(self):
        self.connected = False

pymodbus_client_module.AsyncModbusTcpClient = FakeAsyncModbusTcpClient
sys.modules["pymodbus"] = pymodbus_module
sys.modules["pymodbus.client"] = pymodbus_client_module

# 还需要 taos 桩
taos_module = types.ModuleType("taos")
taos_module.Error = Exception
taos_module.connect = lambda **kwargs: None
sys.modules["taos"] = taos_module
sys.modules["taos.connection"] = types.ModuleType("taos.connection")

# --- 导入被测模块 ---
from modbus_collector.modbus_client import ModbusConnectionPool, read_modbus_device
from modbus_collector.processing.deduplication import DeduplicationManager


async def test_fix_a_dead_connection_released():
    """
    测试修复 A：设备开机后 TCP 成功但 Modbus 读取失败时，
    死连接是否被正确关闭（而非放回池中）
    """
    print("=" * 60)
    print("测试修复 A：设备开机后 Modbus 服务未就绪场景")
    print("=" * 60)
    
    pool = ModbusConnectionPool()
    pool._connections.clear()  # 清空之前的状态
    
    # 模拟设备配置
    device_config = {
        'ip': '192.0.2.100',
        'port': 502,
        'registers': [
            {'address': 43001, 'name': 'test_reg', 'type': 'INT16'}
        ],
        'global_deduplication': {'enabled': False},
        'batch_number_generator': {'enabled': False}
    }
    
    dedup_mgr = DeduplicationManager()
    
    # ========== 第 1 轮：模拟设备刚开机，Modbus 服务未就绪 ==========
    print("\n[第 1 轮] 模拟设备开机，TCP 连接成功但 Modbus 读取失败...")
    FakeAsyncModbusTcpClient._call_count = 0
    
    # 让 read_holding_registers 失败
    FakeAsyncModbusTcpClient._read_should_fail = True
    
    points, error = await read_modbus_device(
        device_config, dedup_mgr, 
        global_dedup_manager=None,
        batch_number_generator=None,
        timeout=1.0,
        quiet_mode=True
    )
    
    print(f"  读取结果: points={points}, error={error}")
    print(f"  read_holding_registers 调用次数: {FakeAsyncModbusTcpClient._call_count}")
    
    # 验证：连接池应为空（死连接已被关闭移除）
    key = ('192.0.2.100', 502)
    conn_in_pool = key in pool._connections
    print(f"  连接池中是否残留连接: {conn_in_pool}")
    
    if conn_in_pool:
        print("  ❌ FAIL: 死连接被放回池中（修复 A 未生效！）")
        return False
    else:
        print("  ✅ PASS: 死连接已被正确关闭并移除")
    
    # ========== 第 2 轮：模拟 Modbus 服务已就绪，重新连接 ==========
    print("\n[第 2 轮] 模拟 Modbus 服务已就绪...")
    FakeAsyncModbusTcpClient._read_should_fail = False
    FakeAsyncModbusTcpClient._call_count = 0
    
    points, error = await read_modbus_device(
        device_config, dedup_mgr,
        global_dedup_manager=None,
        batch_number_generator=None,
        timeout=1.0,
        quiet_mode=True
    )
    
    print(f"  读取结果: points={points}, error={error}")
    print(f"  read_holding_registers 调用次数: {FakeAsyncModbusTcpClient._call_count}")
    
    # 验证：应该有数据点返回
    if error:
        print(f"  ❌ FAIL: 仍有错误: {error}")
        return False
    if not points:
        print("  ❌ FAIL: 无数据点")
        return False
    
    print(f"  ✅ PASS: 成功读取 {len(points)} 个数据点")
    print(f"  ✅ PASS: 修复生效——死连接被关闭，Modbus 服务就绪后能重建新连接")
    return True


async def test_fix_b_safe_close_transport():
    """
    测试修复 B：_safe_close 是否正确关闭 transport
    """
    print("\n" + "=" * 60)
    print("测试修复 B：_safe_close transport 关闭")
    print("=" * 60)
    
    pool = ModbusConnectionPool()
    
    # 创建一个带 transport 的 mock client
    client = FakeAsyncModbusTcpClient('192.0.2.100')
    client.connected = True
    transport_closed = [False]
    
    def mock_transport_close():
        transport_closed[0] = True
        
    client.transport = types.SimpleNamespace()
    client.transport.close = mock_transport_close
    
    await pool._safe_close(client)
    
    if transport_closed[0]:
        print("  ✅ PASS: transport.close() 被调用")
    else:
        print("  ❌ FAIL: transport.close() 未被调用")
        return False
        
    if not client.connected:
        print("  ✅ PASS: client.connected 已变为 False")
    else:
        print("  ⚠️ WARN: client.connected 仍为 True（可能不影响功能）")
    
    return True


async def main():
    print("\n" + "=" * 60)
    print("Modbus 夜间关机重连修复验证")
    print("=" * 60)
    
    results = []
    results.append(await test_fix_a_dead_connection_released())
    results.append(await test_fix_b_safe_close_transport())
    
    print("\n" + "=" * 60)
    if all(results):
        print("所有测试通过 ✅ 修复已生效")
    else:
        print("部分测试失败 ❌ 请检查修复")
    print("=" * 60)


if __name__ == '__main__':
    asyncio.run(main())

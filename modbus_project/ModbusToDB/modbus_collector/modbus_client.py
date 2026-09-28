import asyncio
import time
import struct
import math
import socket
import threading
import logging
from collections import defaultdict
from pymodbus.client import AsyncModbusTcpClient

from .utils import get_register_span, decode_modbus_string

logger = logging.getLogger("ModbusTool.modbus_client")

# ========================
# Modbus 连接池管理器（解决连接泄漏问题）
# ========================
class ModbusConnectionPool:
    """Modbus TCP 连接池管理器
    
    解决的问题：
    1. 避免每次采集都创建新连接
    2. 确保连接正确关闭（异步安全）
    3. 连接复用提高性能
    """
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._connections = {}  # {(ip, port): {'client': client, 'last_used': timestamp}}
        self._pool_lock = None  # 延迟初始化 asyncio.Lock
        self._sync_lock = threading.Lock()  # 用于非异步方法的同步锁
        self._max_idle_time = 300  # 最大空闲时间（秒）
        self._cleanup_interval = 60  # 清理间隔（秒）
        self._last_cleanup = time.time()
        self._last_print_times = {}  # 控制台 print 冷却期记录

    def _should_print(self, key: str, cooldown: int = 60) -> bool:
        """检查是否允许打印（同一 key 在 cooldown 秒内只打印一次）"""
        now = time.time()
        if now - self._last_print_times.get(key, 0) > cooldown:
            self._last_print_times[key] = now
            return True
        return False
    
    def _get_async_lock(self):
        """获取或创建异步锁（延迟初始化，确保在事件循环中创建）"""
        if self._pool_lock is None:
            try:
                asyncio.get_running_loop()
                self._pool_lock = asyncio.Lock()
            except RuntimeError:
                # 没有运行中的事件循环，使用同步锁作为回退
                pass
        return self._pool_lock
    
    def _get_key(self, ip, port):
        return (ip, port)
    
    async def get_connection(self, ip, port, timeout=1.0):
        """获取或创建连接"""
        key = self._get_key(ip, port)
        
        # ✅ 修复：使用 async with 替代 with，确保异步安全
        async with self._get_async_lock():
            # ✅ 修复：在锁内清理空闲连接，消除竞态条件
            self._auto_cleanup()
            
            # 检查是否有可用连接
            if key in self._connections:
                conn_info = self._connections[key]
                client = conn_info['client']
                # ✅ 修复：增加连接有效性检查，防止使用已关闭的连接
                if client and client.connected:
                    # ✅ 修复：检查错误计数，近期错误过多则强制淘汰
                    error_count = conn_info.get('error_count', 0)
                    last_error_time = conn_info.get('last_error_time', 0)
                    if error_count >= 3 and (time.time() - last_error_time < 60):
                        msg = f"[连接池] 连接 {key} 近期错误{error_count}次，强制重建"
                        if self._should_print(f"rebuild_{key}"):
                            print(msg)
                            logger.warning(msg)
                        else:
                            logger.debug(msg)
                        try:
                            await self._safe_close(client)
                        except Exception:
                            pass
                        del self._connections[key]
                    else:
                        # ✅ 修复：每次复用都做快速健康检查（0.5s超时），防止使用僵死连接
                        try:
                            test_task = asyncio.create_task(client.read_holding_registers(0, count=1, device_id=1))
                            await asyncio.wait_for(test_task, timeout=0.5)
                            conn_info['last_used'] = time.time()
                            # 健康检查成功，清零错误计数
                            conn_info['error_count'] = 0
                            msg = f"[连接池] 复用连接 {key} (健康检查通过)"
                            if self._should_print(f"reuse_{key}"):
                                print(msg)
                            logger.debug(msg)
                            return client, False  # 返回复用的连接
                        except (asyncio.TimeoutError, Exception):
                            # 连接测试失败，移除失效连接
                            msg = f"[连接池] 健康检查失败 {key}，重建连接"
                            if self._should_print(f"health_fail_{key}"):
                                print(msg)
                                logger.warning(msg)
                            else:
                                logger.debug(msg)
                            try:
                                await self._safe_close(client)
                            except Exception:
                                pass
                            del self._connections[key]
                else:
                    # 连接已断开，移除
                    del self._connections[key]
        
        # 创建新连接
        client = AsyncModbusTcpClient(
            ip, port=port,
            timeout=timeout,
            retries=1,
            reconnect_delay=0,
            reconnect_delay_max=0
        )
        
        try:
            await asyncio.wait_for(client.connect(), timeout=timeout)
            if client.connected:
                # ✅ 修复：配置 TCP Keepalive 防止防火墙/网络设备断开空闲连接
                try:
                    sock = None
                    if hasattr(client, 'transport') and client.transport:
                        sock = client.transport.get_extra_info('socket')
                    if sock:
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                        if hasattr(socket, 'TCP_KEEPIDLE'):
                            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)
                        if hasattr(socket, 'TCP_KEEPINTVL'):
                            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
                        if hasattr(socket, 'TCP_KEEPCNT'):
                            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
                        msg = f"[连接池] TCP Keepalive 已启用: {key}"
                        if self._should_print(f"keepalive_{key}"):
                            print(msg)
                        logger.info(msg)
                except (AttributeError, OSError) as e:
                    msg = f"[连接池] 配置 TCP Keepalive 失败 ({key}): {e}"
                    if self._should_print(f"keepalive_fail_{key}"):
                        print(msg)
                    logger.warning(msg)
                async with self._get_async_lock():
                    self._connections[key] = {
                        'client': client,
                        'last_used': time.time(),
                        'error_count': 0,
                        'last_error_time': 0
                    }
                msg = f"[连接池] 成功创建新连接: {key}"
                if self._should_print(f"new_conn_{key}"):
                    print(msg)
                logger.info(msg)
                return client, True  # 返回新连接
            else:
                msg = f"[连接池] 连接创建失败: {key} (connected=False)"
                if self._should_print(f"conn_fail_{key}"):
                    print(msg)
                    logger.warning(msg)
                else:
                    logger.debug(msg)
                return None, True
        except Exception as e:
            # 确保创建失败的连接被清理
            msg = f"[连接池] 连接创建异常: {key} - {e}"
            # 控制台 + 日志 去重：同一设备 60 秒内首次输出，后续静默
            now = time.time()
            last_error_key = f"_last_error_{key}"
            last_time = getattr(self, last_error_key, 0)
            if now - last_time > 60:
                print(msg)
                logger.error(msg)
                setattr(self, last_error_key, now)
            else:
                logger.debug(msg)
            if client:
                try:
                    client.close()
                except Exception:
                    pass
            return None, True
    
    async def release_connection(self, ip, port, client, should_close=False):
        """释放连接
        
        Args:
            ip: 设备IP
            port: 设备端口
            client: Modbus客户端
            should_close: 是否应该关闭连接（发生错误时为True）
        """
        key = self._get_key(ip, port)
        
        if should_close or not client or not client.connected:
            # 需要关闭连接
            async with self._get_async_lock():
                if key in self._connections:
                    conn = self._connections[key]
                    if should_close:
                        conn['error_count'] = conn.get('error_count', 0) + 1
                        conn['last_error_time'] = time.time()
                    del self._connections[key]
                    pool_size = len(self._connections)
                    reason = '错误标记' if should_close else '连接断开'
                    msg = f"[连接池] 关闭连接 {key} (原因: {reason}, 当前池大小: {pool_size})"
                    print(msg)
                    logger.info(msg)
            
            if client:
                await self._safe_close(client)
        else:
            # 更新最后使用时间
            async with self._get_async_lock():
                if key in self._connections:
                    self._connections[key]['last_used'] = time.time()
    
    async def _safe_close(self, client):
        """安全关闭连接（异步方式）

        修复：Windows 上通过 run_in_executor 调用 client.close() 时，
        asyncio transport 可能未完全关闭，导致 socket 残留和 IOCP 状态损坏。
        现在先显式关闭 transport，再调用 client.close()。
        """
        if client is None:
            return

        # 第一步：直接关闭底层 asyncio transport（如果存在）
        # transport.close() 会立即取消所有 pending I/O，
        # 避免 Windows IOCP 的半开状态累积
        try:
            if hasattr(client, 'transport') and client.transport:
                client.transport.close()
        except Exception:
            pass

        # 第二步：让出事件循环，让 transport 的关闭回调有机会执行
        try:
            await asyncio.sleep(0)
        except Exception:
            pass

        # 第三步：调用 client.close() 完成高层清理
        try:
            client.close()
        except Exception as e:
            # 关闭失败只记录日志，不抛出异常
            msg = f"[连接池] 关闭连接时出错: {e}"
            print(msg)
            logger.error(msg)
    
    def _safe_close_sync(self, client):
        """安全关闭连接（同步方式，供GUI线程使用）"""
        if client is None:
            return
        try:
            client.close()
        except Exception as e:
            msg = f"[连接池] 同步关闭连接时出错: {e}"
            print(msg)
            logger.error(msg)
    
    def _auto_cleanup(self):
        """自动清理空闲连接（内部方法，在get_connection时调用）"""
        current_time = time.time()
        
        # 检查是否需要清理
        if current_time - self._last_cleanup < self._cleanup_interval:
            return
        
        self._last_cleanup = current_time
        keys_to_remove = []
        
        # ✅ 修复：同步方法使用同步锁
        with self._sync_lock:
            for key, conn_info in self._connections.items():
                if current_time - conn_info['last_used'] > self._max_idle_time:
                    keys_to_remove.append(key)
            
            for key in keys_to_remove:
                conn_info = self._connections.pop(key, None)
                if conn_info and conn_info['client']:
                    try:
                        conn_info['client'].close()
                        msg = f"[连接池] 自动清理空闲连接: {key} (空闲超过{self._max_idle_time}秒)"
                        print(msg)
                        logger.info(msg)
                    except Exception as e:
                        msg = f"[连接池] 清理连接时出错: {e}"
                        print(msg)
                        logger.error(msg)
    
    def cleanup_idle_connections(self):
        """清理空闲连接（公开方法，可手动调用）"""
        self._auto_cleanup()
    
    async def close_all(self):
        """关闭所有连接"""
        # ✅ 修复：异步方法使用 async with
        async with self._get_async_lock():
            for key, conn_info in self._connections.items():
                if conn_info['client']:
                    await self._safe_close(conn_info['client'])
            self._connections.clear()
            msg = "[连接池] 已关闭所有连接"
            print(msg)
            logger.info(msg)

    def close_all_sync(self):
        """同步关闭所有连接（供非事件循环上下文使用，如GUI关闭）"""
        with self._sync_lock:
            for key, conn_info in list(self._connections.items()):
                client = conn_info.get('client')
                if client:
                    try:
                        client.close()
                    except Exception as e:
                        msg = f"[连接池] 同步关闭连接 {key} 时出错: {e}"
                        print(msg)
                        logger.error(msg)
            self._connections.clear()
            msg = "[连接池] 已同步关闭所有连接"
            print(msg)
            logger.info(msg)


# 全局连接池实例
_connection_pool = None
_pool_lock = threading.Lock()

def get_connection_pool():
    """获取全局连接池实例"""
    global _connection_pool
    if _connection_pool is None:
        with _pool_lock:
            if _connection_pool is None:
                _connection_pool = ModbusConnectionPool()
    return _connection_pool


async def test_device_connectivity(ip, port, timeout=2.0):
    """
    测试单个设备的 Modbus TCP 连通性（启动时预检用）

    使用独立连接（不经过连接池），超时后快速失败并清理资源。

    Args:
        ip: 设备 IP
        port: 设备端口（默认 502）
        timeout: 连接和读取超时（秒）

    Returns:
        (success: bool, message: str)
    """
    client = AsyncModbusTcpClient(
        ip, port=port,
        timeout=timeout,
        retries=0,  # 不重试，快速失败
        reconnect_delay=0,
        reconnect_delay_max=0
    )
    try:
        await asyncio.wait_for(client.connect(), timeout=timeout)
        if not client.connected:
            return False, "TCP 连接建立失败（connected=False）"

        # 尝试读取第一个保持寄存器，验证 Modbus 服务层是否就绪
        resp = await asyncio.wait_for(
            client.read_holding_registers(0, count=1, device_id=1),
            timeout=timeout
        )
        if resp.isError():
            return False, f"Modbus 响应错误: {resp}"

        return True, "TCP + Modbus 服务均正常"

    except asyncio.TimeoutError:
        return False, "连接超时"
    except ConnectionRefusedError:
        return False, "TCP 连接被拒绝"
    except OSError as e:
        # 包含 WinError 10060/10061 等网络错误
        return False, f"网络错误: {type(e).__name__}: {e}"
    except Exception as e:
        return False, f"异常: {type(e).__name__}: {e}"
    finally:
        try:
            client.close()
        except Exception:
            pass


async def read_modbus_device(device_config, deduplication_manager, global_dedup_manager=None, batch_number_generator=None, timeout=1.0, quiet_mode=False, use_pool=True, warmup_mode=False):
    """
    使用连接池读取 Modbus 设备（修复连接泄漏问题）
    
    Args:
        device_config: 设备配置
        deduplication_manager: 去重管理器
        global_dedup_manager: 全局去重管理器（可选）
        batch_number_generator: 批号生成器（可选）
        timeout: 连接超时时间
        quiet_mode: 安静模式
        use_pool: 是否使用连接池（默认True）
        warmup_mode: 预热模式，只读取原始点位，不触发批号和去重状态变更
    """
    ip = device_config.get('ip')
    port = device_config.get('port')
    registers = device_config.get('registers', [])
    
    if not ip or not port:
        return [], "设备配置缺少IP或端口"
    if not registers:
        return [], "设备配置缺少寄存器列表"
    global_dedup_config = device_config.get('global_deduplication', {})
    batch_config = device_config.get('batch_number_generator', {})
    client = None
    is_reused = False
    max_retries = 2  # 最大重试次数
    retry_count = 0
    _released = False  # ✅ 修复：防止 finally 中双重释放连接
    
    try:
        # 使用连接池获取连接
        if use_pool:
            pool = get_connection_pool()
            while retry_count < max_retries:
                client, is_reused = await pool.get_connection(ip, port, timeout)
                if client is None:
                    retry_count += 1
                    if retry_count < max_retries:
                        if not quiet_mode:
                            msg = f"设备 {ip}:{port} 连接失败，正在重试 ({retry_count}/{max_retries})..."
                            print(msg)
                            logger.warning(msg)
                        await asyncio.sleep(0.5)  # 短暂等待后重试
                        continue
                    else:
                        return [], "连接失败（已重试）"
                else:
                    break  # 连接成功，退出重试循环
        else:
            # 不使用连接池，创建新连接
            client = AsyncModbusTcpClient(
                ip, port=port,
                timeout=timeout,
                retries=1,
                reconnect_delay=0,
                reconnect_delay_max=0
            )
            await asyncio.wait_for(client.connect(), timeout=timeout)
            
            if not client.connected:
                msg = f"设备 {ip}:{port} 连接失败"
                print(msg)
                logger.warning(msg)
                return [], "连接失败"
        
        now_ts = int(time.time() * 1000)
        results = {}
        deduplication_stats = defaultdict(int)  # 统计去重情况
        
        # ✅ 逐个寄存器读取
        for r in registers:
            try:
                addr_ui = int(r['address'])
            except (KeyError, TypeError, ValueError):
                print(f"设备 {ip}:{port} 寄存器配置地址无效: {r.get('address')}")
                continue
            rtype = r.get('type', '').upper()
            try:
                length = int(r.get('length', 1))
            except (TypeError, ValueError):
                length = 1
            count = get_register_span(rtype, length)
            if addr_ui < 40001:
                print(f"设备 {ip}:{port} 寄存器 {addr_ui} 地址小于40001，跳过读取")
                continue
            if count <= 0:
                print(f"设备 {ip}:{port} 寄存器 {addr_ui} 读取长度无效: {count}")
                continue
            modbus_addr = addr_ui - 40001
            
            # 对于BOOL类型特殊处理（只需要1位）
            if rtype == 'BOOL':
                count = 1
            
            try:
                resp = await client.read_holding_registers(modbus_addr, count=count, device_id=1)
                if resp.isError():
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} 读取错误")
                    continue
                
                raw_regs = resp.registers
                if not raw_regs:
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} 返回空数据")
                    continue
                    
            except Exception as e:
                msg = f"设备 {ip}:{port} 寄存器 {addr_ui} 读取异常: {e}"
                print(msg)
                logger.error(msg)
                continue

            # BOOL
            if rtype == 'BOOL':
                if raw_regs:
                    val = bool(raw_regs[0] & 0x0001)
                    results[addr_ui] = val
                else:
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} BOOL空数据，写入NULL")
                    results[addr_ui] = None
                    
            # INT16/UINT16
            elif rtype in ('INT16', 'UINT16'):
                if raw_regs:
                    val = raw_regs[0]
                    if rtype == 'INT16' and val >= 32768:
                        val -= 65536
                    results[addr_ui] = val
                else:
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} {rtype}空数据，写入NULL")
                    results[addr_ui] = None
                    
            # INT32/UINT32/FLOAT32
            elif rtype in ('INT32', 'UINT32', 'FLOAT32'):
                if len(raw_regs) >= 2:
                    reg0, reg1 = raw_regs[0], raw_regs[1]
                    combined = (reg0 << 16) | reg1
                    
                    if rtype == 'UINT32':
                        results[addr_ui] = combined
                    elif rtype == 'INT32':
                        if combined >= 0x80000000:
                            combined -= 0x100000000
                        results[addr_ui] = combined
                    elif rtype == 'FLOAT32':
                        try:
                            b = struct.pack('>HH', reg0, reg1)
                            fval = struct.unpack('>f', b)[0]
                            if not math.isfinite(fval):
                                print(f"设备 {ip}:{port} 寄存器 {addr_ui} FLOAT32非有限值，写入NULL")
                                fval = None
                            results[addr_ui] = fval
                        except Exception as e:
                            print(f"设备 {ip}:{port} 寄存器 {addr_ui} FLOAT32解码失败: {e}，写入NULL")
                            results[addr_ui] = None
                else:
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} {rtype}数据不足，写入NULL")
                    results[addr_ui] = None
                    
            # ✅ 修复的STRING处理（单/双寄存器都支持）
            elif rtype == 'STRING':
                length = max(1, length)
                if raw_regs:
                    try:
                        decoded = decode_modbus_string(raw_regs, length)
                        results[addr_ui] = decoded
                    except Exception as e:
                        print(f"设备 {ip}:{port} 寄存器 {addr_ui} STRING解码失败: {e}，写入NULL")
                        results[addr_ui] = None
                else:
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} STRING空数据，写入NULL")
                    results[addr_ui] = None
                    
            # FLOAT64
            elif rtype == 'FLOAT64':
                if len(raw_regs) >= 4:
                    try:
                        b = struct.pack('>HHHH', raw_regs[0], raw_regs[1], raw_regs[2], raw_regs[3])
                        dval = struct.unpack('>d', b)[0]
                        if not math.isfinite(dval):
                            print(f"设备 {ip}:{port} 寄存器 {addr_ui} FLOAT64非有限值，写入NULL")
                            dval = None
                        results[addr_ui] = dval
                    except Exception as e:
                        print(f"设备 {ip}:{port} 寄存器 {addr_ui} FLOAT64解码失败: {e}，写入NULL")
                        results[addr_ui] = None
                else:
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} FLOAT64数据不足，写入NULL")
                    results[addr_ui] = None
                    
            # RAW_BYTES
            elif rtype == 'RAW_BYTES':
                length = max(1, length)
                if raw_regs:
                    try:
                        bytes_data = bytearray()
                        for i in range(min(length, len(raw_regs))):
                            reg = raw_regs[i]
                            bytes_data.append((reg >> 8) & 0xFF)
                            bytes_data.append(reg & 0xFF)
                        results[addr_ui] = bytes_data.hex()
                    except Exception as e:
                        print(f"设备 {ip}:{port} 寄存器 {addr_ui} RAW_BYTES解码失败: {e}，写入NULL")
                        results[addr_ui] = None
                else:
                    print(f"设备 {ip}:{port} 寄存器 {addr_ui} RAW_BYTES空数据，写入NULL")
                    results[addr_ui] = None
                    
            else:
                print(f"设备 {ip}:{port} 寄存器 {addr_ui} 未知类型: {rtype}")
        
        if not results:
            return [], "所有寄存器读取失败"

        def _get_register_config(addr):
            for reg in registers:
                try:
                    if int(reg.get('address')) == addr:
                        return reg
                except (TypeError, ValueError):
                    continue
            return None

        if warmup_mode:
            warmup_points = []
            for addr, value in results.items():
                reg_config = _get_register_config(addr)
                if reg_config:
                    warmup_points.append({
                        'ts': now_ts,
                        'reg_address': addr,
                        'value': value,
                        'reg_config': reg_config
                    })
            return warmup_points, None if warmup_points else "所有寄存器读取失败"

        # 应用去重逻辑
        points_to_store = []

        # ========== 批号生成（最先进行，独立于去重逻辑） ==========
        current_batch_number = None
        if batch_config and batch_config.get('enabled', False) and batch_number_generator:
            trigger_register_addr = batch_config.get('trigger_register')
            try:
                trigger_register_addr = int(trigger_register_addr) if trigger_register_addr is not None else None
            except (TypeError, ValueError):
                trigger_register_addr = None
            if trigger_register_addr and trigger_register_addr in results:
                trigger_value = results[trigger_register_addr]
                batch_number, is_new = batch_number_generator.generate_batch_number(
                    (ip, port), batch_config, trigger_value, now_ts
                )
                
                if batch_number:
                    current_batch_number = batch_number
                    if not quiet_mode:
                        if is_new:
                            print(f"设备 {ip}:{port} 生成新批号: {batch_number}")
                        else:
                            print(f"设备 {ip}:{port} 继续使用批号: {batch_number}")

        # 如果启用了全局去重，首先检查全局条件
        if global_dedup_config and global_dedup_config.get('enabled', False):
            if global_dedup_manager:
                # 检查是否需要存储第一组数据
                first_store, reason = global_dedup_manager.check_first_store((ip, port), global_dedup_config)
                if first_store:
                    if not quiet_mode:
                        print(f"设备 {ip}:{port} {reason}")
                    # 存储所有数据点
                    for addr, value in results.items():
                        reg_config = _get_register_config(addr)
                        if reg_config:
                            point = {
                                'ts': now_ts, 
                                'reg_address': addr, 
                                'value': value, 
                                'reg_config': reg_config
                            }
                            # 添加批号信息
                            if current_batch_number:
                                batch_field_name = batch_config.get('batch_field_name', 'batch_number')
                                point['batch_number'] = current_batch_number
                                point['batch_field_name'] = batch_field_name
                            
                            points_to_store.append(point)
                    deduplication_stats["全局:存储第一组数据"] = len(results)
                    
                    if points_to_store and not quiet_mode:
                        print(f"设备 {ip}:{port} 成功读取 {len(points_to_store)}/{len(results)} 个数据点（第一组数据）")
                    return points_to_store, None
            
            # 检查全局条件
            if global_dedup_manager:
                should_store_global, reason = global_dedup_manager.evaluate_conditions(
                    (ip, port), results, global_dedup_config)

                if should_store_global:
                    deduplication_stats[f"全局:满足({reason})"] = len(results)
                    # ✅ 修复：全局条件满足，存储所有数据点
                    for addr, value in results.items():
                        reg_config = _get_register_config(addr)
                        if reg_config:
                            point = {
                                'ts': now_ts,
                                'reg_address': addr,
                                'value': value,
                                'reg_config': reg_config
                            }
                            # 添加批号信息
                            if current_batch_number:
                                batch_field_name = batch_config.get('batch_field_name', 'batch_number')
                                point['batch_number'] = current_batch_number
                                point['batch_field_name'] = batch_field_name

                            points_to_store.append(point)

                    # 输出去重统计
                    if not quiet_mode and deduplication_stats:
                        print(f"设备 {ip}:{port} 去重统计:")
                        for reason, count in deduplication_stats.items():
                            print(f"  {reason}: {count}个寄存器")

                    if not quiet_mode:
                        if points_to_store:
                            print(f"设备 {ip}:{port} 成功读取 {len(points_to_store)}/{len(results)} 个数据点")
                        else:
                            print(f"设备 {ip}:{port} 未读取到需要存储的数据")

                    return points_to_store, None
                else:
                    deduplication_stats[f"全局:跳过({reason})"] = len(results)
                    # 继续执行下面的单个寄存器去重逻辑

        # 逐个寄存器应用去重（只有当全局条件不满足时才执行）
        for addr, value in results.items():
            reg_config = _get_register_config(addr)
            if not reg_config:
                continue
                
            # 检查是否配置了去重
            dedup_config = reg_config.get('deduplication', {})
            
            # 判断是否应该存储
            device_key = (ip, port)
            should_store, reason = deduplication_manager.should_store_value(
                device_key, addr, value, dedup_config, reg_config,
                global_dedup_config, results  # 传递全局去重配置和所有寄存器值
            )
            
            deduplication_stats[reason] += 1
            
            if should_store:
                point = {
                    'ts': now_ts, 
                    'reg_address': addr, 
                    'value': value, 
                    'reg_config': reg_config
                }
                # 添加批号信息
                if current_batch_number:
                    batch_field_name = batch_config.get('batch_field_name', 'batch_number')
                    point['batch_number'] = current_batch_number
                    point['batch_field_name'] = batch_field_name
                
                points_to_store.append(point)
            
        # 输出去重统计
        if not quiet_mode and deduplication_stats:
            print(f"设备 {ip}:{port} 去重统计:")
            for reason, count in deduplication_stats.items():
                print(f"  {reason}: {count}个寄存器")
        
        if not quiet_mode:
            if points_to_store:
                print(f"设备 {ip}:{port} 成功读取 {len(points_to_store)}/{len(results)} 个数据点")
            else:
                print(f"设备 {ip}:{port} 未读取到需要存储的数据")
            
        return points_to_store, None
        
    except asyncio.TimeoutError:
        msg = f"设备 {ip}:{port} 连接超时"
        print(msg)
        logger.warning(msg)
        # 检查错误时是否存储最后有效数据
        if global_dedup_config and global_dedup_config.get('enabled', False):
            if global_dedup_manager:
                error_store, reason = global_dedup_manager.check_error_store((ip, port), global_dedup_config)
                if error_store:
                    print(f"设备 {ip}:{port} {reason}")
        # 使用连接池时，标记连接需要关闭
        if use_pool and client:
            pool = get_connection_pool()
            await pool.release_connection(ip, port, client, should_close=True)
            _released = True  # ✅ 修复：标记已释放，防止 finally 重复释放
        return [], "连接超时"
    except Exception as e:
        msg = f"设备 {ip}:{port} 异常: {e}"
        print(msg)
        logger.error(msg)
        # 检查错误时是否存储最后有效数据
        if global_dedup_config and global_dedup_config.get('enabled', False):
            if global_dedup_manager:
                error_store, reason = global_dedup_manager.check_error_store((ip, port), global_dedup_config)
                if error_store:
                    print(f"设备 {ip}:{port} {reason}")
        # 使用连接池时，标记连接需要关闭
        if use_pool and client:
            pool = get_connection_pool()
            await pool.release_connection(ip, port, client, should_close=True)
            _released = True  # ✅ 修复：标记已释放，防止 finally 重复释放
        return [], f"异常: {e}"
    finally:
        # 使用连接池时，释放连接（仅当未在异常处理中释放时）
        if use_pool and client and not _released:
            pool = get_connection_pool()
            # 修复：当读取结果为空时（设备离线/Modbus服务未就绪），强制关闭连接
            # 原因：设备开机后操作系统网络栈先就绪（ping通），但Modbus服务有启动延迟。
            # 此时TCP握手可能成功，client.connected=True，但read_holding_registers全部失败。
            # 仅检查 connected 会导致死连接被放回池中无限复用，必须重启程序才能恢复。
            should_close = (
                not client
                or not client.connected
                or len(results) == 0  # 读取结果为空时强制关闭
            )
            await pool.release_connection(ip, port, client, should_close)
        elif not use_pool and client:
            # 不使用连接池时，安全关闭连接
            try:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, client.close)
            except Exception as e:
                print(f"设备 {ip}:{port} 关闭连接时出错: {e}")

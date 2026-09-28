import re
import os
import json
import shutil
import time
import logging
from datetime import datetime
from typing import List, Tuple

logger = logging.getLogger("ModbusTool.utils")

_SQL_IDENTIFIER_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')

# TDengine 时间戳格式验证正则
_TDENGINE_TS_PATTERN = re.compile(
    r'^(\d{4})-(\d{2})-(\d{2})'  # 日期部分 YYYY-MM-DD
    r'[ T]'  # 分隔符（空格或T）
    r'(\d{2}):(\d{2}):(\d{2})'  # 时间部分 HH:MM:SS
    r'(\.(\d{1,6}))?'  # 可选的毫秒部分
    r'$'
)


def validate_sql_identifier(name: str, max_length: int = 192) -> str:
    """验证SQL标识符（数据库名/表名/字段名），防止SQL注入。
    仅允许字母、数字、下划线，且必须以字母或下划线开头。
    返回验证通过的名称，否则抛出 ValueError。"""
    if not name or not isinstance(name, str):
        raise ValueError("SQL标识符不能为空")
    if len(name) > max_length:
        raise ValueError(f"SQL标识符过长: {len(name)} > {max_length}")
    if not _SQL_IDENTIFIER_RE.match(name):
        raise ValueError(f"SQL标识符包含非法字符: {name!r}")
    return name


def validate_timestamps(timestamps: List[str]) -> Tuple[List[str], List[str]]:
    """验证时间戳列表，返回 (有效时间戳列表, 无效时间戳列表)
    
    验证规则：
    1. 时间戳必须符合 TDengine 支持的格式：YYYY-MM-DD HH:MM:SS[.mmm]
    2. 日期部分必须有效（如不能是 2023-13-45）
    3. 时间部分必须有效（如不能是 25:70:80）
    
    Args:
        timestamps: 时间戳字符串列表
        
    Returns:
        (valid_timestamps, invalid_timestamps)
    """
    valid = []
    invalid = []
    
    for ts in timestamps:
        if not isinstance(ts, str):
            invalid.append(str(ts))
            continue
            
        ts = ts.strip()
        match = _TDENGINE_TS_PATTERN.match(ts)
        if not match:
            invalid.append(ts)
            continue
            
        # 提取日期时间组件
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        hour, minute, second = int(match.group(4)), int(match.group(5)), int(match.group(6))
        
        # 验证日期时间有效性
        try:
            datetime(year, month, day, hour, minute, second)
            valid.append(ts)
        except ValueError:
            invalid.append(ts)
            
    return valid, invalid


def _parse_tdengine_timestamp(timestamp: str) -> datetime:
    """Parse validated TDengine timestamps for range planning."""
    normalized = timestamp.strip().replace("T", " ")
    if "." in normalized:
        base, fraction = normalized.split(".", 1)
        padded_fraction = (fraction + "000000")[:6]
        return datetime.strptime(
            f"{base}.{padded_fraction}", "%Y-%m-%d %H:%M:%S.%f"
        )
    return datetime.strptime(normalized, "%Y-%m-%d %H:%M:%S")


def _legacy_build_delete_time_window(timestamps: List[str]) -> Tuple[str, str]:
    if not timestamps:
        raise ValueError("时间戳列表不能为空")
    """Build one definite delete time window from validated timestamps."""
    if not timestamps:
        raise ValueError("时间戳列表不能为空")

    unique_timestamps = list(dict.fromkeys(timestamps))
    sorted_timestamps = sorted(unique_timestamps, key=_parse_tdengine_timestamp)
    return sorted_timestamps[0], sorted_timestamps[-1]


def _legacy_build_bulk_delete_sql(database: str, table: str, timestamps: List[str]) -> str:
    if not timestamps:
        raise ValueError("时间戳列表不能为空")
    """构建安全的批量删除 SQL
    
    使用 TDengine 支持的 IN 子句一次性删除多条记录：
    DELETE FROM db.table WHERE ts IN ('ts1', 'ts2', ...)
    
    Args:
        database: 数据库名（已验证）
        table: 表名（已验证）
        timestamps: 已验证的时间戳列表
        
    Returns:
        完整的 DELETE SQL 语句
        
    Raises:
        ValueError: 如果时间戳列表为空
    """
    if not timestamps:
        raise ValueError("时间戳列表不能为空")
        
    # 转义时间戳中的单引号（防御性编程）
    start_ts, end_ts = build_delete_time_window(timestamps)
    escaped_start = start_ts.replace("'", "''")
    escaped_end = end_ts.replace("'", "''")

    return (
        f"DELETE FROM `{database}`.`{table}` "
        f"WHERE ts >= '{escaped_start}' AND ts <= '{escaped_end}'"
    )

def build_delete_time_window(timestamps: List[str]) -> Tuple[str, str]:
    """Build one definite delete time window from validated timestamps."""
    if not timestamps:
        raise ValueError("时间戳列表不能为空")

    unique_timestamps = list(dict.fromkeys(timestamps))
    sorted_timestamps = sorted(unique_timestamps, key=_parse_tdengine_timestamp)
    return sorted_timestamps[0], sorted_timestamps[-1]


def build_bulk_delete_sql(database: str, table: str, timestamps: List[str]) -> str:
    """Build one TDengine-compatible DELETE statement for a time window."""
    start_ts, end_ts = build_delete_time_window(timestamps)
    escaped_start = start_ts.replace("'", "''")
    escaped_end = end_ts.replace("'", "''")

    return (
        f"DELETE FROM `{database}`.`{table}` "
        f"WHERE ts >= '{escaped_start}' AND ts <= '{escaped_end}'"
    )


def clean_field_name(name):
    """清理字段名，使其符合数据库命名规范"""
    name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
    if name and name[0].isdigit():
        name = 'f_' + name
    return name.lower()

def get_register_span(data_type, length=10):
    """获取寄存器跨度"""
    if data_type in ("BOOL", "UINT16", "INT16"):
        return 1
    elif data_type in ("UINT32", "INT32", "FLOAT32"):
        return 2
    elif data_type == "FLOAT64":
        return 4
    elif data_type in ("STRING", "RAW_BYTES"):
        try:
            safe_length = max(1, int(length))
        except (TypeError, ValueError):
            safe_length = 1
        return (safe_length + 1) // 2
    else:
        return 1

def decode_modbus_string(registers, length, encoding='auto'):
    """
    解码Modbus寄存器为字符串（支持中文编码）
    
    Args:
        registers: 寄存器值列表
        length: 期望的寄存器数量
        encoding: 编码方式，可选 'auto'（自动检测）、'gbk'、'utf-8'、'ascii'
    
    Returns:
        解码后的字符串
    
    工业设备常用编码：
    - GBK/GB2312: 中文工业设备最常用
    - UTF-8: 现代设备
    - ASCII: 基础设备
    """
    if not registers or length == 0:
        return ""

    # 将寄存器转换为字节数组（大端序：高字节在前）
    byte_array = bytearray()
    regs_to_process = min(length, len(registers))

    for i in range(regs_to_process):
        reg = registers[i]
        # 大端序：高字节在前，低字节在后
        byte1 = (reg >> 8) & 0xFF  # 高字节
        byte2 = reg & 0xFF        # 低字节
        byte_array.append(byte1)
        byte_array.append(byte2)

    # 移除尾随的空字节
    while byte_array and byte_array[-1] == 0:
        byte_array.pop()

    if not byte_array:
        return ""

    # 尝试多种编码解码
    decoded = None
    
    if encoding == 'auto':
        # 按优先级尝试不同编码
        encodings_to_try = ['gbk', 'gb2312', 'utf-8', 'latin-1']
        
        for enc in encodings_to_try:
            try:
                decoded = byte_array.decode(enc)
                # 检查解码结果是否合理（没有乱码控制字符）
                if _is_valid_text(decoded):
                    break
                else:
                    decoded = None
            except (UnicodeDecodeError, LookupError):
                decoded = None
        
        # 如果所有编码都失败，使用 latin-1（永远不会失败）
        if decoded is None:
            decoded = byte_array.decode('latin-1', errors='replace')
    else:
        # 使用指定编码
        try:
            decoded = byte_array.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            # 回退到 latin-1
            decoded = byte_array.decode('latin-1', errors='replace')

    # 移除尾随空格和不可见字符
    decoded = decoded.rstrip()
    
    # 移除字符串中间的 null 字符
    decoded = decoded.replace('\x00', '')
    
    return decoded


def _is_valid_text(text):
    """
    检查解码后的文本是否有效（没有异常控制字符）
    
    Args:
        text: 待检查的文本
    
    Returns:
        bool: 文本是否有效
    """
    if not text:
        return True
    
    # 检查是否有异常控制字符（除了常见的空白字符）
    invalid_chars = set(range(0, 9)) | set(range(14, 32))  # 排除 \t\n\r 等
    
    for char in text:
        code = ord(char)
        if code in invalid_chars:
            return False
    
    return True


def atomic_save_json(file_path: str, data: dict) -> None:
    """原子保存 JSON 配置文件

    流程：同目录临时文件写入 -> flush/fsync -> 重新解析校验 -> os.replace() 原子替换
          -> 保留最近一次备份

    Raises:
        任何步骤失败均抛出异常，原文件保持不变。
    """
    file_path = os.path.abspath(file_path)
    dir_path = os.path.dirname(file_path)
    temp_file = os.path.join(dir_path, f".tmp_{os.path.basename(file_path)}_{int(time.time() * 1000)}")
    backup_file = file_path + ".backup"

    try:
        # 1. 写入临时文件 + fsync
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())

        # 2. 重新读取并解析校验
        with open(temp_file, 'r', encoding='utf-8') as f:
            verified = json.load(f)
        if not isinstance(verified, dict):
            raise ValueError("JSON 校验失败：根对象不是字典")

        # 3. 备份当前文件（覆盖上一次备份）
        if os.path.exists(file_path):
            try:
                shutil.copy2(file_path, backup_file)
            except OSError as e:
                logger.warning(f"【工具】备份失败 (继续保存): {e}")

        # 4. 原子替换（Windows 上 os.replace 也是原子操作）
        os.replace(temp_file, file_path)

    except BaseException:
        # 清理临时文件，保持原文件不变
        if os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except OSError:
                pass
        raise

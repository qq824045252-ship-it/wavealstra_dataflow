# utils.py - 工具函数
"""Modbus配置工具通用函数"""
import re
from PyQt6.QtWidgets import QMessageBox
from .constants import STYLE_SUCCESS


def find_register_by_address(registers, addr):
    """根据地址查找寄存器"""
    for reg in registers:
        if reg.get("address") == addr:
            return reg
    return None


def confirm_dialog(parent, title, message):
    """显示确认对话框，返回用户是否确认"""
    return QMessageBox.question(parent, title, message,
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes


def update_button_style(btn, is_configured, configured_text="已配置", default_text="配置", 
                        configured_style=None, default_style=""):
    """更新按钮样式"""
    if configured_style is None:
        configured_style = STYLE_SUCCESS
    if is_configured:
        btn.setStyleSheet(configured_style)
        btn.setText(configured_text)
    else:
        btn.setStyleSheet(default_style)
        btn.setText(default_text)


def get_register_span(data_type, length=10):
    """计算寄存器占用数量"""
    if data_type in ("BOOL", "UINT16", "INT16"):
        return 1
    elif data_type in ("UINT32", "INT32", "FLOAT32"):
        return 2
    elif data_type == "FLOAT64":
        return 4
    elif data_type in ("STRING", "RAW_BYTES"):
        return (length + 1) // 2
    else:
        return 1


def clean_field_name(name):
    """清理字段名，确保符合TDengine命名规范"""
    if not name:
        return ""
    name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
    if name and name[0].isdigit():
        name = 'f_' + name
    return name


def check_register_overlap(registers):
    """检查寄存器地址是否重叠"""
    intervals = []
    for reg in registers:
        addr = reg["address"]
        if not (40001 <= addr <= 49999):
            return True, f"地址 {addr} 超出范围 [40001, 49999]"
        count = get_register_span(reg["type"], reg.get("length", 10))
        end = addr + count - 1
        intervals.append((addr, end))
    
    intervals.sort()
    for i in range(1, len(intervals)):
        if intervals[i][0] <= intervals[i-1][1]:
            prev = intervals[i-1]
            curr = intervals[i]
            return True, f"寄存器 {curr[0]} 与 {prev[0]}~{prev[1]} 冲突！"
    return False, ""

"""四则运算处理模块"""

import logging
import math
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


def apply_calculation(
    data_point: Dict[str, Any],
    register_config: Dict[str, Any],
    all_register_configs: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """
    应用四则运算配置
    
    Args:
        data_point: 当前数据点
        register_config: 当前寄存器配置（包含calculation配置）
        all_register_configs: 所有寄存器配置列表，用于查找其他寄存器的值
    
    Returns:
        包含运算结果的字典，如果运算失败则返回None
    """
    try:
        calculation_config = register_config.get("calculation", {})
        if not calculation_config or not calculation_config.get("operations"):
            return None
        
        operations = calculation_config["operations"]
        result_field = calculation_config.get("result_field")
        decimals = calculation_config.get("decimals", 2)
        
        if not result_field:
            logger.warning(f"寄存器 {register_config.get('name')} 的四则运算配置缺少结果字段名")
            return None
        
        # 获取当前寄存器的值作为初始值
        current_field = register_config.get("name")
        if current_field not in data_point:
            logger.warning(f"数据点中找不到字段 {current_field}")
            return None
        
        try:
            result = float(data_point[current_field])
            if not math.isfinite(result):
                logger.warning(f"字段 {current_field} 的值不是有限数值: {data_point[current_field]}")
                return None
        except (ValueError, TypeError):
            logger.warning(f"字段 {current_field} 的值无法转换为数值: {data_point[current_field]}")
            return None
        
        # 逐步应用每个运算
        for op in operations:
            operator = op.get("operator")
            operand_type = op.get("operand_type")
            operand = op.get("operand")
            
            if not operator or operand is None:
                logger.warning("运算配置不完整，跳过")
                continue
            
            # 获取操作数值
            if operand_type == "寄存器":
                # 从数据点中获取另一个寄存器的值
                if operand not in data_point:
                    logger.warning(f"数据点中找不到寄存器字段 {operand}，跳过此运算")
                    continue
                try:
                    operand_value = float(data_point[operand])
                    if not math.isfinite(operand_value):
                        logger.warning(f"寄存器 {operand} 的值不是有限数值: {data_point[operand]}")
                        return None
                except (ValueError, TypeError):
                    logger.warning(f"寄存器 {operand} 的值无法转换为数值: {data_point[operand]}")
                    continue
            else:  # 常量
                try:
                    operand_value = float(operand)
                    if not math.isfinite(operand_value):
                        logger.warning(f"常量值不是有限数值: {operand}")
                        return None
                except (ValueError, TypeError):
                    logger.warning(f"常量值无法转换为数值: {operand}")
                    continue
            
            # 执行运算
            if operator == "+":
                result += operand_value
            elif operator == "-":
                result -= operand_value
            elif operator == "*":
                result *= operand_value
            elif operator == "/":
                if operand_value == 0:
                    logger.warning("除数为0，运算失败")
                    return None
                result /= operand_value
            else:
                logger.warning(f"未知的运算符: {operator}")
                continue
        
        if not math.isfinite(result):
            logger.warning(f"运算结果不是有限数值: {result}")
            return None

        # 格式化结果
        result = round(result, decimals)
        
        # 返回结果
        calc_result = {
            result_field: result
        }
        
        # 如果配置了单位，添加单位信息（可选）
        unit = calculation_config.get("unit")
        if unit:
            calc_result[f"{result_field}_unit"] = unit
        
        logger.debug(f"四则运算完成: {current_field} -> {result_field} = {result}")
        
        return calc_result
    
    except Exception as e:
        logger.error(f"应用四则运算时出错: {e}", exc_info=True)
        return None


def get_calculation_columns(register_configs: List[Dict[str, Any]]) -> List[str]:
    """
    获取所有四则运算结果字段的列名
    
    Args:
        register_configs: 寄存器配置列表
    
    Returns:
        运算结果字段名列表
    """
    columns = []
    for reg in register_configs:
        calc_config = reg.get("calculation", {})
        if calc_config and calc_config.get("operations"):
            result_field = calc_config.get("result_field")
            if result_field and result_field not in columns:
                columns.append(result_field)
    
    return columns

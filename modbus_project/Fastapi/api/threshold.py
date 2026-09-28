"""阈值配置 API"""

import json
import logging
from datetime import datetime
from typing import List
from fastapi import HTTPException

from api import threshold_router
from models.config import ThresholdConfig
from services.config import THRESHOLD_CONFIG_DIR

logger = logging.getLogger(__name__)


@threshold_router.get("/config/{device_id}")
async def get_threshold_config(device_id: str):
    """获取设备的阈值配置"""
    config_file = THRESHOLD_CONFIG_DIR / f"{device_id}_threshold.json"
    
    if not config_file.exists():
        return {"configs": []}
    
    try:
        with open(config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data
    except Exception as e:
        logger.error(f"Error loading threshold config for {device_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to load configuration: {str(e)}")


@threshold_router.post("/config/{device_id}")
async def save_threshold_config(device_id: str, configs: List[ThresholdConfig]):
    """保存设备的阈值配置"""
    config_file = THRESHOLD_CONFIG_DIR / f"{device_id}_threshold.json"
    
    try:
        # 转换配置为字典
        updated_at = datetime.now().isoformat()
        data = {
            "device_id": device_id,
            "configs": [config.model_dump() for config in configs],
            "updated_at": updated_at
        }
        
        with open(config_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Saved threshold config for {device_id} with {len(configs)} items")
        return {
            "success": True,
            "message": "Configuration saved successfully",
            "file": str(config_file),
            "count": len(configs),
            "updated_at": updated_at
        }
    except Exception as e:
        logger.error(f"Error saving threshold config for {device_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to save configuration: {str(e)}")

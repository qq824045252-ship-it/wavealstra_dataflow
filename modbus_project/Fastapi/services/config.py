"""配置管理服务"""

import json
import logging
import pathlib
import sys

from models.config import AppConfig


def get_app_dir() -> pathlib.Path:
    if getattr(sys, "frozen", False):
        return pathlib.Path(sys.executable).parent
    return pathlib.Path(__file__).resolve().parent.parent


BASE_DIR = get_app_dir()
CONFIG_PATH = BASE_DIR / "db_query_config.json"
THRESHOLD_CONFIG_DIR = BASE_DIR / "threshold_configs"
logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "version": "2.0",
    "last_modified": "",
    "api_server": {
        "ip": "127.0.0.1",
        "port": 8000,
    },
    "database": {
        "ip": "192.0.2.50",
        "port": 6030,
        "database_name": "modbusdb",
    },
    "tables": [],
    "merged_tables": [],
    "line_to_sub_table_mapping": {
        "d_127_0_0_1_5020": "cp5_1",
        "d_127_0_0_1_5021": "cp5_2",
        "d_127_0_0_1_5022": "cp5_3",
        "d_127_0_0_1_5023": "cp3",
        "d_127_0_0_1_5024": "ssp1",
        "d_127_0_0_1_5025": "ssp2",
        "d_127_0_0_1_5026": "pbp",
        "d_127_0_0_1_5027": "thf",
    },
}

THRESHOLD_CONFIG_DIR.mkdir(exist_ok=True)


def ensure_default_config_exists() -> None:
    """Create a minimal config on first run so packaged apps can start cleanly."""
    if CONFIG_PATH.exists():
        return

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
    logger.warning("Config file was missing; created default config at %s", CONFIG_PATH)


def load_config() -> AppConfig:
    """加载应用配置"""
    ensure_default_config_exists()
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return AppConfig(**raw)


def reload_config_with_cache_invalidation() -> AppConfig:
    """重新加载配置并清除表存在性缓存。"""
    cfg = load_config()

    try:
        from services.alert_monitor import invalidate_table_cache

        invalidate_table_cache()
    except ImportError:
        pass

    return cfg

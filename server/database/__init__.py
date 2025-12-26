"""数据库模块"""
from .db import (
    init_db,
    save_news,
    save_news_batch,
    get_news_list,
    get_news_by_id,
    get_sources_stats,
    delete_old_news,
    search_news
)

__all__ = [
    "init_db",
    "save_news",
    "save_news_batch",
    "get_news_list",
    "get_news_by_id",
    "get_sources_stats",
    "delete_old_news",
    "search_news"
]

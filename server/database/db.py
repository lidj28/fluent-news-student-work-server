"""
数据库模块 - 使用 SQLite 管理爬取的新闻内容
支持: 去重、更新、查询、分页
"""

import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional
from contextlib import contextmanager
import os

# 数据库文件路径
DB_PATH = os.path.join(os.path.dirname(__file__), "news.db")


def get_connection():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # 支持字典式访问
    return conn


@contextmanager
def get_db():
    """数据库上下文管理器"""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


def init_db():
    """初始化数据库表"""
    with get_db() as conn:
        cursor = conn.cursor()

        # 新闻主表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                news_id TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                content TEXT,
                summary TEXT,
                source TEXT NOT NULL,
                news_url TEXT,
                news_image TEXT,
                news_images TEXT,
                publish_time TEXT,
                word_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 创建索引加速查询
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_source ON news(source)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_created ON news(created_at DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_news_id ON news(news_id)")

        print("数据库初始化完成")


def save_news(news_item: Dict) -> bool:
    """
    保存新闻到数据库
    - 如果已存在则更新
    - 返回是否为新增
    """
    with get_db() as conn:
        cursor = conn.cursor()

        news_id = news_item.get("newsId", "")
        if not news_id:
            return False

        # 检查是否已存在
        cursor.execute("SELECT id FROM news WHERE news_id = ?", (news_id,))
        existing = cursor.fetchone()

        # 序列化图片列表
        images_json = json.dumps(news_item.get("newsImages", []))

        if existing:
            # 更新现有记录
            cursor.execute("""
                UPDATE news SET
                    title = ?,
                    content = ?,
                    summary = ?,
                    news_url = ?,
                    news_image = ?,
                    news_images = ?,
                    publish_time = ?,
                    word_count = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE news_id = ?
            """, (
                news_item.get("newsTitle", ""),
                news_item.get("newsContent", ""),
                news_item.get("summary", ""),
                news_item.get("newsUrl", ""),
                news_item.get("newsImage", ""),
                images_json,
                news_item.get("publishTime", ""),
                news_item.get("wordCount", 0),
                news_id
            ))
            return False  # 不是新增
        else:
            # 插入新记录
            cursor.execute("""
                INSERT INTO news (news_id, title, content, summary, source, news_url,
                                  news_image, news_images, publish_time, word_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                news_id,
                news_item.get("newsTitle", ""),
                news_item.get("newsContent", ""),
                news_item.get("summary", ""),
                news_item.get("source", ""),
                news_item.get("newsUrl", ""),
                news_item.get("newsImage", ""),
                images_json,
                news_item.get("publishTime", ""),
                news_item.get("wordCount", 0)
            ))
            return True  # 新增


def save_news_batch(news_list: List[Dict]) -> Dict:
    """
    批量保存新闻
    返回: {"added": 新增数量, "updated": 更新数量}
    """
    added = 0
    updated = 0

    for item in news_list:
        is_new = save_news(item)
        if is_new:
            added += 1
        else:
            updated += 1

    return {"added": added, "updated": updated}


def get_news_list(
    page: int = 1,
    size: int = 20,
    source: Optional[str] = None
) -> Dict:
    """
    获取新闻列表（分页）
    """
    with get_db() as conn:
        cursor = conn.cursor()

        # 构建查询
        where_clause = ""
        params = []

        if source:
            where_clause = "WHERE source = ?"
            params.append(source)

        # 获取总数
        cursor.execute(f"SELECT COUNT(*) FROM news {where_clause}", params)
        total = cursor.fetchone()[0]

        # 分页查询
        offset = (page - 1) * size
        cursor.execute(f"""
            SELECT * FROM news {where_clause}
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
        """, params + [size, offset])

        rows = cursor.fetchall()

        # 转换为字典列表
        news_list = []
        for row in rows:
            item = dict(row)
            # 反序列化图片列表
            item["news_images"] = json.loads(item.get("news_images") or "[]")
            news_list.append(_row_to_news_item(item))

        return {
            "total": total,
            "page": page,
            "size": size,
            "data": news_list
        }


def get_news_by_id(news_id: str) -> Optional[Dict]:
    """根据ID获取单条新闻"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM news WHERE news_id = ?", (news_id,))
        row = cursor.fetchone()

        if row:
            item = dict(row)
            item["news_images"] = json.loads(item.get("news_images") or "[]")
            return _row_to_news_item(item)

        return None


def get_sources_stats() -> List[Dict]:
    """获取各来源新闻统计"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT source, COUNT(*) as count,
                   MAX(created_at) as last_update
            FROM news
            GROUP BY source
            ORDER BY count DESC
        """)

        return [
            {"source": row["source"], "count": row["count"], "lastUpdate": row["last_update"]}
            for row in cursor.fetchall()
        ]


def delete_old_news(days: int = 7) -> int:
    """删除N天前的旧新闻"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM news
            WHERE created_at < datetime('now', ?)
        """, (f"-{days} days",))
        return cursor.rowcount


def search_news(keyword: str, limit: int = 20) -> List[Dict]:
    """搜索新闻（标题和内容）"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM news
            WHERE title LIKE ? OR content LIKE ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (f"%{keyword}%", f"%{keyword}%", limit))

        news_list = []
        for row in cursor.fetchall():
            item = dict(row)
            item["news_images"] = json.loads(item.get("news_images") or "[]")
            news_list.append(_row_to_news_item(item))

        return news_list


def _row_to_news_item(row: Dict) -> Dict:
    """将数据库行转换为API格式"""
    content = row.get("content", "")
    paragraphs = [p.strip() for p in content.split("\n") if p.strip()]

    return {
        "newsId": row.get("news_id", ""),
        "newsTitle": row.get("title", ""),
        "newsContent": content,
        "summary": row.get("summary", ""),
        "paragraphs": paragraphs,
        "source": row.get("source", ""),
        "newsUrl": row.get("news_url", ""),
        "newsImage": row.get("news_image", ""),
        "newsImages": row.get("news_images", []),
        "publishTime": row.get("publish_time", ""),
        "newsTime": row.get("publish_time", ""),
        "wordCount": row.get("word_count", 0),
        "readTime": f"{max(1, row.get('word_count', 0) // 400)}分钟"
    }


# 初始化数据库（导入时自动执行）
if not os.path.exists(DB_PATH):
    init_db()

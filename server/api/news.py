"""
新闻 API 路由
"""
from fastapi import APIRouter, Query, HTTPException
from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime
import re

from crawler.news_spider import news_aggregator


router = APIRouter()


def format_content(raw_content: str) -> dict:
    """
    格式化正文内容，使其更适合阅读
    返回：摘要、段落列表、阅读时间
    """
    if not raw_content:
        return {
            "summary": "",
            "paragraphs": [],
            "readTime": "1分钟",
            "wordCount": 0
        }

    # 清理内容
    content = raw_content.strip()

    # 垃圾内容过滤模式
    garbage_patterns = [
        r'^@@\w+@@$', r'^热点栏目$', r'^热门推荐$', r'^相关新闻$',
        r'^自选股$', r'^数据中心$', r'^行情中心$', r'^资金流向$',
        r'^模拟交易$', r'^客户端$', r'^VIP课程推荐$', r'^加载中',
        r'^\d+\s*/\s*\d+$', r'^上一页$', r'^下一页$', r'^收起$',
        r'^APP专享', r'^扫描二维码', r'^24小时滚动播报',
        r'^海量资讯.*尽在', r'^百位牛人.*解读', r'^新浪直播$',
        r'^文章关键词', r'^股市直播$', r'^最近访问$', r'^我的自选$',
        r'^财经头条作者库$', r'^7X24小时$', r'^图文直播间$',
        # 页脚信息过滤
        r'.*主办单位.*', r'.*ICP备案.*', r'.*备案号.*',
        r'.*技术支持.*湖南红网.*', r'.*湘ICP.*',
        r'.*欢迎.*联系我们.*', r'.*版权所有.*',
    ]

    def is_garbage(line: str) -> bool:
        """判断是否为垃圾行"""
        line = line.strip()
        if len(line) < 5:
            return True
        for pattern in garbage_patterns:
            if re.match(pattern, line):
                return True
        # 过滤纯导航链接（如 "01 / 牛弹琴：xxx"）
        if re.match(r'^\d{2}\s*/\s*', line):
            return True
        
        return False

    # 按换行分段，过滤垃圾段落
    paragraphs = []
    for p in content.split('\n'):
        p = p.strip()
        if p and not is_garbage(p) and len(p) > 10:
            paragraphs.append(p)

    # 如果没有有效段落，尝试按句号分段
    if len(paragraphs) <= 1 and len(content) > 200:
        sentences = re.split(r'[。！？]', content)
        paragraphs = []
        current = ""
        for s in sentences:
            s = s.strip()
            if not s or is_garbage(s):
                continue
            current += s + "。"
            if len(current) > 100:
                paragraphs.append(current)
                current = ""
        if current and len(current) > 20:
            paragraphs.append(current)

    # 限制段落数量
    paragraphs = paragraphs[:100]

    # 生成摘要（前150字）
    full_text = ''.join(paragraphs)
    summary = full_text[:150] + "..." if len(full_text) > 150 else full_text

    # 估算阅读时间（中文约300字/分钟）
    word_count = len(full_text)
    read_minutes = max(1, round(word_count / 300))
    read_time = f"{read_minutes}分钟"

    return {
        "summary": summary,
        "paragraphs": paragraphs,
        "readTime": read_time,
        "wordCount": word_count
    }


class NewsItem(BaseModel):
    """新闻数据模型 - 适合人类阅读"""
    newsId: str
    newsTitle: str
    # 摘要 - 用于列表展示
    summary: str = ""
    # 完整正文 - 分段后的数组，方便渲染
    paragraphs: List[str] = []
    # 原始正文 - 保留用于搜索等
    newsContent: str = ""
    # 时间信息
    newsTime: str = ""
    publishTime: str = ""  # 友好的时间显示
    # 媒体 - 支持多图片
    newsImage: str = ""       # 首图（封面）
    newsImages: List[str] = []  # 所有图片
    newsUrl: str = ""
    # 来源与元数据
    source: str = ""
    readTime: str = ""  # 预计阅读时间
    wordCount: int = 0  # 字数


class NewsResponse(BaseModel):
    """新闻列表响应"""
    code: int = 200
    message: str = "success"
    data: List[NewsItem]
    total: int
    lastUpdate: Optional[str] = None


class NewsDetailResponse(BaseModel):
    """新闻详情响应"""
    code: int = 200
    message: str = "success"
    data: Optional[NewsItem] = None


def transform_news_item(raw: dict) -> dict:
    """将爬虫原始数据转换为适合阅读的格式"""
    content_info = format_content(raw.get("newsContent", ""))

    return {
        "newsId": raw.get("newsId", ""),
        "newsTitle": raw.get("newsTitle", ""),
        "summary": content_info["summary"],
        "paragraphs": content_info["paragraphs"],
        "newsContent": raw.get("newsContent", ""),
        "newsTime": raw.get("newsTime", ""),
        "publishTime": raw.get("newsTime", ""),
        "newsImage": raw.get("newsImage", ""),
        "newsImages": raw.get("newsImages", []),
        "newsUrl": raw.get("newsUrl", ""),
        "source": raw.get("source", ""),
        "readTime": content_info["readTime"],
        "wordCount": content_info["wordCount"]
    }


@router.get("/news", response_model=NewsResponse)
async def get_news_list(
    page: int = Query(1, ge=1, description="页码"),
    size: int = Query(10, ge=1, le=50, description="每页数量"),
    source: Optional[str] = Query(None, description="新闻来源筛选（新浪/澎湃/网易/百度）")
):
    """
    获取新闻列表

    返回格式化后的新闻数据，包含：
    - **summary**: 摘要（150字以内）
    - **paragraphs**: 分段正文（数组）
    - **readTime**: 预计阅读时间
    - **wordCount**: 字数统计
    """
    all_news = news_aggregator.get_cached_news()

    # 按来源筛选
    if source:
        all_news = [n for n in all_news if n.get("source") == source]

    # 分页
    total = len(all_news)
    start = (page - 1) * size
    end = start + size
    paginated_news = all_news[start:end]

    # 转换为适合阅读的格式
    formatted_news = [transform_news_item(n) for n in paginated_news]

    last_update = news_aggregator.last_update
    return NewsResponse(
        data=formatted_news,
        total=total,
        lastUpdate=last_update.strftime("%Y-%m-%d %H:%M:%S") if last_update else None
    )


@router.get("/news/{news_id}", response_model=NewsDetailResponse)
async def get_news_detail(news_id: str):
    """
    获取单条新闻详情

    根据 newsId 获取完整的新闻内容
    """
    all_news = news_aggregator.get_cached_news()

    for news in all_news:
        if news.get("newsId") == news_id:
            return NewsDetailResponse(
                data=transform_news_item(news)
            )

    raise HTTPException(status_code=404, detail="新闻不存在")


@router.get("/news/refresh/all", response_model=NewsResponse)
async def refresh_news():
    """
    手动刷新新闻（重新爬取所有来源）
    """
    await news_aggregator.fetch_all_news()
    all_news = news_aggregator.get_cached_news()

    formatted_news = [transform_news_item(n) for n in all_news]

    last_update = news_aggregator.last_update
    return NewsResponse(
        data=formatted_news,
        total=len(formatted_news),
        lastUpdate=last_update.strftime("%Y-%m-%d %H:%M:%S") if last_update else None
    )


@router.get("/sources")
async def get_sources():
    """获取所有新闻来源"""
    return {
        "code": 200,
        "data": [
            {"id": "人民日报", "name": "人民日报", "description": "官方权威媒体"},
            {"id": "央视新闻", "name": "央视新闻", "description": "国家电视台"},
            {"id": "新浪", "name": "新浪新闻", "description": "综合新闻"},
            {"id": "网易", "name": "网易新闻", "description": "热点资讯"},
            {"id": "南方周末", "name": "南方周末", "description": "深度报道"},
            {"id": "光明日报", "name": "光明日报", "description": "官方媒体"},
            {"id": "红星网", "name": "红星网", "description": "湖南省委组织部"},
            {"id": "大象新闻", "name": "大象新闻", "description": "河南广电"},
            {"id": "微博", "name": "微博热搜", "description": "社交热点"},
        ]
    }


# ============ 数据库相关 API ============

from database import (
    get_news_list as db_get_news_list,
    get_news_by_id as db_get_news_by_id,
    get_sources_stats,
    search_news as db_search_news,
    delete_old_news
)


@router.get("/db/news")
async def get_db_news(
    page: int = Query(1, ge=1, description="页码"),
    size: int = Query(20, ge=1, le=100, description="每页数量"),
    source: Optional[str] = Query(None, description="来源筛选")
):
    """
    从数据库获取新闻列表（持久化存储）

    与 /news 接口的区别：
    - /news: 从内存缓存获取，重启后丢失
    - /db/news: 从数据库获取，持久化存储
    """
    result = db_get_news_list(page=page, size=size, source=source)
    return {
        "code": 200,
        "message": "success",
        **result
    }


@router.get("/db/news/{news_id}")
async def get_db_news_detail(news_id: str):
    """从数据库获取单条新闻详情"""
    news = db_get_news_by_id(news_id)
    if not news:
        raise HTTPException(status_code=404, detail="新闻不存在")

    return {
        "code": 200,
        "message": "success",
        "data": news
    }


@router.get("/db/stats")
async def get_db_stats():
    """
    获取数据库统计信息

    返回各来源的新闻数量和最后更新时间
    """
    stats = get_sources_stats()
    total = sum(s["count"] for s in stats)

    return {
        "code": 200,
        "data": {
            "total": total,
            "sources": stats
        }
    }


@router.get("/db/search")
async def search_db_news(
    q: str = Query(..., min_length=1, description="搜索关键词"),
    limit: int = Query(20, ge=1, le=50, description="返回数量")
):
    """
    搜索新闻（标题和内容）

    支持关键词搜索，返回匹配的新闻列表
    """
    results = db_search_news(keyword=q, limit=limit)
    return {
        "code": 200,
        "data": results,
        "total": len(results),
        "keyword": q
    }


@router.delete("/db/cleanup")
async def cleanup_old_news(days: int = Query(7, ge=1, le=30, description="删除N天前的新闻")):
    """
    清理旧新闻

    删除指定天数之前的新闻，释放存储空间
    """
    deleted = delete_old_news(days=days)
    return {
        "code": 200,
        "message": f"已删除 {deleted} 条 {days} 天前的新闻"
    }

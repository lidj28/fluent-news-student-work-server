"""
新闻爬虫服务 - FastAPI 入口
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from contextlib import asynccontextmanager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import os

from api.news import router as news_router, transform_news_item
from crawler.news_spider import news_aggregator
from database import init_db, save_news_batch


# 定时任务调度器
scheduler = AsyncIOScheduler()


async def scheduled_crawl():
    """定时爬取任务"""
    print("执行定时爬取...")
    await news_aggregator.fetch_all_news()

    # 保存到数据库
    cached = news_aggregator.get_cached_news()
    formatted = [transform_news_item(item) for item in cached]
    result = save_news_batch(formatted)
    print(f"爬取完成: 新增 {result['added']} 条, 更新 {result['updated']} 条")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 初始化数据库
    init_db()

    # 启动时执行一次爬取
    await news_aggregator.fetch_all_news()

    # 保存到数据库
    cached = news_aggregator.get_cached_news()
    formatted = [transform_news_item(item) for item in cached]
    result = save_news_batch(formatted)
    print(f"启动爬取完成: 新增 {result['added']} 条, 更新 {result['updated']} 条")

    # 设置定时任务：每30分钟爬取一次
    scheduler.add_job(scheduled_crawl, "interval", minutes=30)
    scheduler.start()

    yield

    # 关闭时清理
    scheduler.shutdown()


# 创建 FastAPI 应用
app = FastAPI(
    title="Fluent News API",
    description="新闻爬虫聚合服务",
    version="1.0.0",
    lifespan=lifespan
)

# 配置 CORS（允许鸿蒙App访问）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(news_router, prefix="/api", tags=["news"])

# 静态文件目录
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


@app.get("/")
async def root():
    """根路径 - 返回前端页面"""
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy"}


# 挂载静态文件（放在最后，避免覆盖其他路由）
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

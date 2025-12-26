# Fluent News 爬虫服务

新闻聚合爬虫 API 服务，支持多个权威新闻源的实时爬取。

## 快速开始

### 安装依赖

```bash
cd server
pip install -r requirements.txt
```

### 启动服务

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 9000
```

服务启动后访问：
- API 文档: http://localhost:9000/docs
- ReDoc 文档: http://localhost:9000/redoc

---

## 新闻来源

| 来源 | ID前缀 | 说明 |
|------|--------|------|
| 人民日报 | rmrb_ | 官方权威媒体 |
| 央视新闻 | cctv_ | 国家电视台 |
| 新浪新闻 | sina_ | 综合新闻 |
| 网易新闻 | wangyi_ | 热点资讯 |
| 光明日报 | gmw_ | 官方媒体 |
| 红星网 | hxw_ | 湖南省委组织部 |
| 微博热搜 | weibo_ | 社交热点 |

---

## API 接口

### 内存缓存接口（实时数据）

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/news` | GET | 获取新闻列表 |
| `/api/news/{news_id}` | GET | 获取新闻详情 |
| `/api/news/refresh/all` | GET | 刷新所有新闻 |
| `/api/sources` | GET | 获取来源列表 |

### 数据库接口（持久化）

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/db/news` | GET | 数据库新闻列表 |
| `/api/db/news/{news_id}` | GET | 数据库新闻详情 |
| `/api/db/search` | GET | 搜索新闻 |
| `/api/db/stats` | GET | 统计信息 |
| `/api/db/cleanup` | DELETE | 清理旧数据 |

---

## 接口参数

### GET /api/news

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| page | int | 1 | 页码 |
| size | int | 10 | 每页数量(1-50) |
| source | string | - | 按来源筛选 |

**示例请求:**

```bash
# 获取第1页新闻
curl "http://localhost:9000/api/news?page=1&size=10"

# 筛选光明日报
curl "http://localhost:9000/api/news?source=光明日报"
```

### GET /api/db/search

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| q | string | 是 | 搜索关键词 |
| limit | int | 否 | 返回数量(默认20) |

**示例请求:**

```bash
curl "http://localhost:9000/api/db/search?q=科技&limit=10"
```

---

## 数据结构

### NewsItem

```typescript
interface NewsItem {
  newsId: string;        // 唯一标识
  newsTitle: string;     // 标题
  summary: string;       // 摘要(≤150字)
  paragraphs: string[];  // 正文段落数组
  newsContent: string;   // 原始正文
  newsTime: string;      // 发布时间
  publishTime: string;   // 友好时间
  newsImage: string;     // 封面图URL
  newsImages: string[];  // 所有图片
  newsUrl: string;       // 原文链接
  source: string;        // 来源
  readTime: string;      // 阅读时间
  wordCount: number;     // 字数
}
```

### 响应格式

```json
{
  "code": 200,
  "message": "success",
  "data": [...],
  "total": 35,
  "lastUpdate": "2025-12-20 11:03:58"
}
```

---

## 项目结构

```
server/
├── main.py              # FastAPI 入口
├── database.py          # 数据库操作
├── requirements.txt     # Python依赖
├── api/
│   └── news.py          # 新闻API路由
├── crawler/
│   └── news_spider.py   # 爬虫实现
└── static/
    └── index.html       # 前端页面
```

---

## 爬虫架构

```
NewsAggregator (聚合器)
    ├── PeoplesDailySpider  # 人民日报
    ├── CCTVSpider          # 央视新闻
    ├── SinaNewsSpider      # 新浪
    ├── WangyiSpider        # 网易
    ├── GuangmingSpider     # 光明日报
    ├── RedStarSpider       # 红星网
    └── WeiboSpider         # 微博
```

每个爬虫继承自 `NewsSpider` 基类，实现：
- `get_hot_news()` - 获取热点新闻列表
- `_fetch_detail()` - 获取文章详情

---

## 部署

### Railway 部署

1. 注册 [Railway](https://railway.app)
2. 连接 GitHub 仓库
3. 设置根目录为 `server`
4. 环境变量: `PORT=9000`
5. 自动部署完成

### Docker 部署

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "9000"]
```

---

## 注意事项

1. **爬取频率**: 建议刷新间隔 ≥ 5分钟
2. **内存缓存**: 服务重启后数据丢失，使用 `/api/db/*` 访问持久化数据
3. **图片访问**: 部分图片需要正确的 Referer 头
4. **编码**: 所有接口返回 UTF-8 编码的 JSON

---

## 更新日志

### 2025-12-20
- 移除 3000 字符内容限制，支持完整文章
- 修复红星网页脚误爬问题
- 移除南方周末、大象新闻爬虫
- 端口更改为 9000

---

*详细 API 文档请查看 [docs/API_DOCUMENTATION.md](../docs/API_DOCUMENTATION.md)*

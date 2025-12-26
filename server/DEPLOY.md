# 部署指南

本文档介绍如何将新闻聚合API部署到各个免费平台。

## 平台对比

| 平台 | 免费额度 | 冷启动 | 推荐指数 |
|------|----------|--------|----------|
| Render | 750小时/月 | 有(15min休眠) | ⭐⭐⭐⭐ |
| Railway | $5/月 | 无 | ⭐⭐⭐⭐⭐ |
| Fly.io | 3个共享VM | 可配置 | ⭐⭐⭐⭐ |

---

## 方式一：Render 部署（推荐新手）

### 步骤

1. 注册 [Render](https://render.com) 账号

2. 点击 **New > Web Service**

3. 连接你的 GitHub 仓库

4. 配置：
   - **Name**: `fluent-news-api`
   - **Root Directory**: `server`
   - **Runtime**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`

5. 点击 **Create Web Service**

### 或者使用 Blueprint（自动配置）

将 `render.yaml` 放在仓库根目录，然后在 Render 选择 **New > Blueprint**，会自动读取配置。

---

## 方式二：Railway 部署（推荐）

### 步骤

1. 注册 [Railway](https://railway.app) 账号

2. 点击 **New Project > Deploy from GitHub repo**

3. 选择你的仓库

4. 配置根目录为 `server`

5. Railway 会自动检测 `Procfile` 和 `requirements.txt`

6. 添加环境变量（可选）：
   ```
   TZ=Asia/Shanghai
   ```

7. 部署完成后会获得一个 `.railway.app` 域名

---

## 方式三：Fly.io 部署

### 前置条件

安装 flyctl CLI：
```bash
# macOS
brew install flyctl

# Windows
powershell -Command "iwr https://fly.io/install.ps1 -useb | iex"

# Linux
curl -L https://fly.io/install.sh | sh
```

### 步骤

1. 登录 Fly.io
   ```bash
   fly auth login
   ```

2. 进入 server 目录
   ```bash
   cd server
   ```

3. 创建应用（首次）
   ```bash
   fly launch --no-deploy
   ```
   会提示你确认 `fly.toml` 配置

4. 部署
   ```bash
   fly deploy
   ```

5. 查看状态
   ```bash
   fly status
   ```

---

## 方式四：Docker 部署（通用）

适用于任何支持 Docker 的平台（阿里云、腾讯云、自建服务器等）。

### 本地测试

```bash
cd server

# 构建镜像
docker build -t fluent-news-api .

# 运行容器
docker run -d -p 9000:9000 --name news-api fluent-news-api

# 查看日志
docker logs -f news-api
```

### 访问

- API文档: http://localhost:9000/docs
- 新闻列表: http://localhost:9000/api/news

---

## 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| PORT | 服务端口 | 9000 |
| TZ | 时区 | UTC |

---

## 注意事项

1. **冷启动**: 免费版可能有冷启动延迟（15-30秒），首次请求会较慢

2. **数据库**: 使用 SQLite，数据存储在容器内。如需持久化，考虑：
   - 使用外部数据库（PostgreSQL/MySQL）
   - 挂载持久卷

3. **定时任务**: 项目使用 APScheduler 每30分钟自动爬取，需要服务保持运行

4. **CORS**: 已配置允许所有来源，如需限制请修改 `main.py`

---

## 常见问题

### Q: 部署后报错 "ModuleNotFoundError"
A: 检查 `requirements.txt` 是否完整，确保所有依赖都已列出

### Q: 爬虫不工作
A: 部分平台可能限制出站请求，尝试换用其他平台

### Q: 数据库丢失
A: 免费平台通常不保证持久存储，建议使用外部数据库服务

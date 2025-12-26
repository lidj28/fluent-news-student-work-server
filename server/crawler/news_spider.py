"""
新闻爬虫模块
支持多个新闻源的爬取，包含正文内容和图片
针对每个网站做专门适配
"""
import httpx
from bs4 import BeautifulSoup
from datetime import datetime
from typing import List, Dict, Optional
import asyncio
import re
import json


class NewsSpider:
    """新闻爬虫基类"""

    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Cache-Control": "max-age=0",
        }
        self.timeout = 20.0

    async def fetch_page(self, url: str, headers: Optional[dict] = None) -> Optional[str]:
        """异步获取页面内容"""
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.get(url, headers=headers if headers else self.headers)
                response.raise_for_status()
                response.encoding = response.charset_encoding or 'utf-8'
                return response.text
        except Exception as e:
            print(f"获取页面失败 {url}: {e}")
            return None

    async def fetch_json(self, url: str, headers: Optional[dict] = None) -> Optional[dict]:
        """异步获取 JSON 数据"""
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.get(url, headers=headers if headers else self.headers)
                response.raise_for_status()
                return response.json()
        except Exception as e:
            print(f"获取JSON失败 {url}: {e}")
            return None

    def extract_images(self, soup: BeautifulSoup, base_url: str = "") -> List[str]:
        """提取所有图片，过滤无效图片"""
        images = []

        # 无效图片关键词
        invalid_keywords = [
            # 图标和logo
            'icon', 'logo', 'avatar', 'emoji', 'loading', 'placeholder',
            # 二维码（通用 + 人民网官方二维码）
            'qr', 'qrcode', 'weixin', 'wechat', 'erweima', '2weima', 'ewm',
            'mp.weixin', 'open.weixin', 'wxcode', 'appcode',
            # 广告和追踪
            'ad/', '/ad', 'ads/', 'advert', 'banner', 'track', 'pixel',
            'beacon', 'analytics', 'stat', 'cnzz', 'bdimg', 'bdstatic',
            # 社交分享
            'share', 'weibo.com', 'qq.com/favicon', 'twitter', 'facebook',
            # 无效图片
            '.gif', '.svg', 'blank', 'spacer', 'transparent', 'default',
            'thumb_', '_thumb', '_small', 'mini_', 'w_20', 'h_20',
            # 人民网特有无效图片
            'jctp', 'icon_', 'bg_', 'btn_', 'rmrb_', 'dangjian',
            # 新浪广告图片特征
            'w880h180', 'w640h130', 'w760h100', 'w600h100',  # 横幅广告尺寸
            '655959900', 'cece9e13',  # 新浪广告图片标识
            'transform/260', '/260/w',  # 新浪广告变换路径
            'fyqnici', 'fysqfnf', 'iafwsqp', 'fynfvfi',  # 新浪广告随机后缀
        ]

        for img in soup.find_all("img", src=True):
            src = img.get("src", "")
            src_lower = src.lower()

            # 跳过 data URI
            if src.startswith("data:"):
                continue

            # 检查无效关键词
            if any(kw in src_lower for kw in invalid_keywords):
                continue

            # 检查尺寸属性
            width = img.get("width", "")
            height = img.get("height", "")
            try:
                if width and int(str(width).replace("px", "")) < 150:
                    continue
                if height and int(str(height).replace("px", "")) < 100:
                    continue
            except ValueError:
                pass

            # 检查 class/id 属性
            img_class = " ".join(img.get("class", []) if isinstance(img.get("class"), list) else [str(img.get("class", ""))])
            img_id = img.get("id", "")
            if any(x in (img_class + img_id).lower() for x in ['ad', 'logo', 'icon', 'qr', 'share', 'code', 'ewm']):
                continue

            # 检查父元素是否包含二维码相关文字
            parent = img.parent
            if parent:
                parent_text = parent.get_text(strip=True)
                if any(kw in parent_text for kw in ['扫码', '关注', '微信', '公众号', '二维码', '扫一扫']):
                    continue
                # 检查父元素的class
                parent_class = " ".join(parent.get("class", []) if isinstance(parent.get("class"), list) else [])
                if any(x in parent_class.lower() for x in ['qr', 'code', 'ewm', 'follow', 'share']):
                    continue

            # 格式化 URL
            if src.startswith("//"):
                src = "https:" + src
            elif src.startswith("/"):
                src = base_url.rstrip("/") + src
            elif not src.startswith("http"):
                continue

            if src not in images:
                images.append(src)

        return images[:5]

    def clean_text(self, text: str) -> str:
        """清理文本"""
        if not text:
            return ""
        # 清理多余空白
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r' {2,}', ' ', text)
        text = re.sub(r'\t+', ' ', text)
        return text.strip()


class PeoplesDailySpider(NewsSpider):
    """人民日报爬虫 - 官方媒体"""

    def __init__(self):
        super().__init__()
        self.source = "人民日报"
        self.base_url = "http://www.people.com.cn"
        self.headers["Referer"] = "http://www.people.com.cn/"

    async def get_hot_news(self) -> List[Dict]:
        """获取人民日报新闻"""
        news_list = []

        # 直接爬取时政频道
        urls_to_try = [
            "http://politics.people.com.cn/",
            "http://www.people.com.cn/",
        ]

        html = None
        for url in urls_to_try:
            html = await self.fetch_page(url)
            if html:
                break

        if not html:
            return news_list

        try:
            soup = BeautifulSoup(html, "html.parser")

            # 查找新闻链接
            links = soup.select("a[href*='/n1/']")[:15]
            seen_titles = set()
            tasks = []

            for a in links:
                title = a.get_text(strip=True)
                href = a.get("href", "")
                if title and len(title) > 8 and title not in seen_titles and "人民网" not in title:
                    seen_titles.add(title)
                    url = href if href.startswith("http") else self.base_url + href
                    tasks.append(self._fetch_detail(url, title))
                    if len(tasks) >= 6:
                        break

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsContent"):
                        news_list.append(result)

        except Exception as e:
            print(f"人民日报解析失败: {e}")

        return news_list[:5]

    async def _fetch_detail(self, url: str, title: str) -> Optional[Dict]:
        """获取人民日报文章详情"""
        html = await self.fetch_page(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "html.parser")

            # 正文选择器
            article = (
                soup.select_one(".rm_txt_con") or
                soup.select_one(".text_con") or
                soup.select_one("#rwb_zw") or
                soup.select_one(".article")
            )

            if not article:
                return None

            # 移除二维码和无关元素
            for selector in [
                "[class*='qr']", "[class*='code']", "[class*='erweima']",
                "[class*='ewm']", "[class*='share']", "[class*='follow']",
                "[id*='qr']", "[id*='code']", "[id*='ewm']",
                ".rm_txt_con_bottom", ".channel", ".edit", ".source",
                "script", "style", "iframe",
            ]:
                for elem in article.select(selector):
                    elem.decompose()

            # 移除文章末尾的图片（通常是二维码）
            all_imgs = article.find_all("img")
            if len(all_imgs) > 1:
                last_img = all_imgs[-1]
                # 检查最后一张图片是否可能是二维码
                parent = last_img.parent
                if parent:
                    parent_text = parent.get_text(strip=True)
                    if any(kw in parent_text for kw in ['扫码', '关注', '微信', '公众号', '二维码']):
                        last_img.decompose()

            # 提取正文段落
            paragraphs = []
            for p in article.find_all(["p", "div"], recursive=False):
                text = p.get_text(strip=True)
                if text and len(text) > 10:
                    paragraphs.append(text)

            if not paragraphs:
                paragraphs = [article.get_text(strip=True)]

            content = "\n".join(paragraphs)

            # 提取图片（二维码元素已移除）
            images = self.extract_images(article, self.base_url)

            # 提取时间
            time_elem = soup.select_one(".col-1-1") or soup.select_one(".time")
            pub_time = time_elem.get_text(strip=True)[:20] if time_elem else datetime.now().strftime("%Y年%m月%d日")

            news_id = re.search(r'/n\d+/c(\d+)', url)
            news_id = news_id.group(1) if news_id else str(hash(url))[-8:]

            return {
                "newsId": f"people_{news_id}",
                "newsTitle": title[:50],
                "newsContent": self.clean_text(content),
                "newsTime": pub_time,
                "newsImage": images[0] if images else "",
                "newsImages": images,
                "newsUrl": url,
                "source": self.source
            }
        except Exception as e:
            print(f"人民日报详情解析失败: {e}")
            return None


class CCTVSpider(NewsSpider):
    """央视新闻爬虫 - 官方媒体"""

    def __init__(self):
        super().__init__()
        self.source = "央视新闻"
        self.base_url = "https://news.cctv.com"
        self.headers["Referer"] = "https://news.cctv.com/"

    async def get_hot_news(self) -> List[Dict]:
        """获取央视新闻"""
        news_list = []

        # 直接爬取页面
        urls_to_try = [
            "https://news.cctv.com/china/",
            "https://news.cctv.com/",
        ]

        html = None
        for url in urls_to_try:
            html = await self.fetch_page(url)
            if html:
                break

        if not html:
            return news_list

        try:
            soup = BeautifulSoup(html, "html.parser")

            # 查找新闻链接
            links = soup.select("a[href*='.shtml']")[:15]
            seen_titles = set()
            tasks = []

            for a in links:
                title = a.get_text(strip=True)
                href = a.get("href", "")
                if title and len(title) > 6 and title not in seen_titles:
                    seen_titles.add(title)
                    url = href if href.startswith("http") else self.base_url + href
                    tasks.append(self._fetch_detail(url, title))
                    if len(tasks) >= 6:
                        break

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsContent"):
                        news_list.append(result)

        except Exception as e:
            print(f"央视新闻解析失败: {e}")

        return news_list[:5]

    async def _fetch_detail(self, url: str, title: str) -> Optional[Dict]:
        """获取央视新闻详情"""
        html = await self.fetch_page(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "html.parser")

            article = (
                soup.select_one(".content_area") or
                soup.select_one("#content_body") or
                soup.select_one(".cnt_bd")
            )

            if not article:
                return None

            paragraphs = []
            for p in article.find_all("p"):
                text = p.get_text(strip=True)
                if text and len(text) > 5:
                    paragraphs.append(text)

            content = "\n".join(paragraphs)
            images = self.extract_images(article, self.base_url)

            news_id = re.search(r'/(\w+)\.shtml', url)
            news_id = news_id.group(1) if news_id else str(hash(url))[-8:]

            return {
                "newsId": f"cctv_{news_id}",
                "newsTitle": title[:50],
                "newsContent": self.clean_text(content),
                "newsTime": datetime.now().strftime("%Y年%m月%d日"),
                "newsImage": images[0] if images else "",
                "newsImages": images,
                "newsUrl": url,
                "source": self.source
            }
        except Exception as e:
            print(f"央视详情解析失败: {e}")
            return None


class SinaNewsSpider(NewsSpider):
    """新浪新闻爬虫 - 优化版，精准提取正文"""

    def __init__(self):
        super().__init__()
        self.source = "新浪"
        self.headers["Referer"] = "https://news.sina.com.cn/"

    async def get_hot_news(self) -> List[Dict]:
        """获取新浪新闻"""
        news_list = []

        # 尝试多个API接口
        apis = [
            "https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid=2509&k=&num=10&page=1",
            "https://interface.sina.cn/news/get_news_0701.d.json?channel=news_china&num=10&page=1",
        ]

        data = None
        for api_url in apis:
            data = await self.fetch_json(api_url)
            if data:
                break

        if not data:
            # 备用：直接返回空列表
            return news_list

        # 解析API返回数据
        items = []
        if data.get("result", {}).get("data"):
            items = data.get("result", {}).get("data", [])[:6]
        elif data.get("data"):
            items = data.get("data", [])[:6]

        if not items:
            # 备用：爬取页面
            html = await self.fetch_page("https://news.sina.com.cn/")
            if html:
                soup = BeautifulSoup(html, "html.parser")
                links = soup.select("a[href*='sina.com.cn']")[:15]
                seen = set()
                for a in links:
                    title = a.get_text(strip=True)
                    href = a.get("href", "")
                    if title and len(title) > 8 and title not in seen and "doc-" in href:
                        seen.add(title)
                        detail = await self._fetch_detail(href, title, "", "")
                        if detail and detail.get("newsContent"):
                            news_list.append(detail)
                        if len(news_list) >= 5:
                            break
            return news_list

        try:
            tasks = []
            for item in items:
                title = item.get("title", "")
                news_url = item.get("url", "")
                pub_time = item.get("ctime", "")
                intro = item.get("intro", "")

                if title and news_url:
                    tasks.append(self._fetch_detail(news_url, title, pub_time, intro))

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsTitle"):
                        news_list.append(result)

        except Exception as e:
            print(f"新浪新闻解析失败: {e}")

        return news_list[:5]

    async def _fetch_detail(self, url: str, title: str, pub_time: str, intro: str) -> Dict:
        """获取新浪新闻详情 - 精准提取"""
        news_id = re.search(r'/doc-([^.]+)', url) or re.search(r'/(\d+)\.s?html', url)
        news_id = news_id.group(1) if news_id else str(hash(url))[-8:]

        html = await self.fetch_page(url)
        content = intro
        images = []

        if html:
            try:
                soup = BeautifulSoup(html, "html.parser")

                # 新浪新闻精准正文选择器
                article = (
                    soup.select_one("#article") or
                    soup.select_one(".article-content-left") or
                    soup.select_one(".art_content") or
                    soup.select_one("[class*='article']")
                )

                if article:
                    # 移除新浪特有的垃圾元素
                    for selector in [
                        ".article-editor", ".article-source", ".sina-fr",
                        "script", "style", ".sinaads", "[class*='recommend']",
                        "[class*='related']", "[class*='share']",
                        ".article_info", ".hot-list", ".news-link",
                        "[id*='ad']", ".blk_list"
                    ]:
                        for tag in article.select(selector):
                            tag.decompose()

                    # 只提取 p 标签内的正文
                    paragraphs = []
                    for p in article.find_all("p"):
                        text = p.get_text(strip=True)
                        # 过滤垃圾内容
                        if self._is_garbage(text):
                            continue
                        if text and len(text) > 10:
                            paragraphs.append(text)

                    if paragraphs:
                        content = "\n".join(paragraphs)

                    images = self.extract_images(article, "https://www.sina.com.cn")

            except Exception as e:
                print(f"新浪详情解析失败: {e}")

        return {
            "newsId": f"sina_{news_id}",
            "newsTitle": title[:50],
            "newsContent": self.clean_text(content),
            "newsTime": pub_time or datetime.now().strftime("%Y年%m月%d日"),
            "newsImage": images[0] if images else "",
            "newsImages": images,
            "newsUrl": url,
            "source": self.source
        }

    def _is_garbage(self, text: str) -> bool:
        """判断是否为垃圾内容"""
        if not text or len(text) < 5:
            return True
        garbage_keywords = [
            "海量资讯", "精准解读", "新浪财经APP", "VIP课程",
            "百位牛人", "板块龙头", "本报告", "免责声明",
            "投资咨询业务资格", "证监许可", "华泰期货",
            "期货开户", "扫描二维码", "24小时滚动播报",
            "版权所有", "未经许可", "本公司保留"
        ]
        for kw in garbage_keywords:
            if kw in text:
                return True
        # 过滤推荐新闻标题（通常很短）
        if re.match(r'^.{5,20}[:：]', text) and len(text) < 50:
            return True
        return False


class ThePaperSpider(NewsSpider):
    """澎湃新闻爬虫 - 使用内容API"""

    def __init__(self):
        super().__init__()
        self.source = "澎湃"
        self.base_url = "https://www.thepaper.cn"

    async def get_hot_news(self) -> List[Dict]:
        """获取澎湃新闻 - 使用多个API尝试"""
        news_list = []

        # API列表（按优先级）
        apis = [
            # 频道新闻列表API
            "https://cache.thepaper.cn/contentapi/channel/v2/list?channelId=25950&pageNo=1&pageSize=10",
            # 首页热门
            "https://cache.thepaper.cn/contentapi/wwwIndex/rightSidebar",
            # 时事频道
            "https://cache.thepaper.cn/contentapi/channel/v2/list?channelId=25951&pageNo=1&pageSize=10",
        ]

        for api_url in apis:
            try:
                data = await self.fetch_json(api_url)
                if not data:
                    continue

                items = []
                # 解析不同API格式
                if data.get("data", {}).get("list"):
                    items = data["data"]["list"][:6]
                elif data.get("data", {}).get("hotNews"):
                    items = data["data"]["hotNews"][:6]

                if not items:
                    continue

                for item in items:
                    title = item.get("name", "") or item.get("title", "")
                    cont_id = item.get("contId", "") or item.get("id", "")
                    pub_time = item.get("pubTimeLong", "") or item.get("pubTime", "")
                    image = item.get("pic", "") or item.get("smallPic", "")

                    if title and cont_id:
                        news_item = await self._fetch_content_api(cont_id, title, pub_time, image)
                        if news_item and news_item.get("newsContent"):
                            news_list.append(news_item)
                            if len(news_list) >= 5:
                                return news_list

                if news_list:
                    return news_list[:5]

            except Exception as e:
                print(f"澎湃API {api_url} 失败: {e}")
                continue

        return news_list[:5]

    async def _fetch_content_api(self, cont_id: str, title: str, pub_time: str, image: str) -> Optional[Dict]:
        """通过内容API获取文章详情"""
        # 使用内容详情API
        detail_api = f"https://cache.thepaper.cn/contentapi/wwwDetail/shareDetail?contId={cont_id}"

        try:
            data = await self.fetch_json(detail_api)
            if not data or not data.get("data"):
                return None

            detail = data["data"]
            content_html = detail.get("content", "") or detail.get("txt", "")
            images = []

            # 解析HTML内容
            if content_html:
                soup = BeautifulSoup(content_html, "html.parser")
                # 移除脚本和样式
                for tag in soup.find_all(["script", "style"]):
                    tag.decompose()

                paragraphs = []
                for p in soup.find_all(["p", "div"]):
                    text = p.get_text(strip=True)
                    if text and len(text) > 10:
                        paragraphs.append(text)

                content = "\n".join(paragraphs)
                images = self.extract_images(soup, self.base_url)
            else:
                content = detail.get("summary", "")

            # 获取图片
            if not images and image:
                images = [image]
            if detail.get("pics"):
                for pic in detail["pics"][:5]:
                    if isinstance(pic, dict) and pic.get("url"):
                        images.append(pic["url"])
                    elif isinstance(pic, str):
                        images.append(pic)

            return {
                "newsId": f"pengpai_{cont_id}",
                "newsTitle": title[:50],
                "newsContent": self.clean_text(content),
                "newsTime": pub_time or datetime.now().strftime("%Y年%m月%d日"),
                "newsImage": images[0] if images else "",
                "newsImages": images[:5],
                "newsUrl": f"{self.base_url}/newsDetail_forward_{cont_id}",
                "source": self.source
            }

        except Exception as e:
            print(f"澎湃详情API失败 {cont_id}: {e}")
            return None

    async def _fetch_detail(self, url: str, title: str) -> Optional[Dict]:
        """备用：直接爬取页面获取澎湃新闻详情"""
        html = await self.fetch_page(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "html.parser")

            article = (
                soup.select_one(".newsdetail_content") or
                soup.select_one(".news_txt") or
                soup.select_one("article")
            )

            if not article:
                return None

            paragraphs = []
            for p in article.find_all("p"):
                text = p.get_text(strip=True)
                if text and len(text) > 5:
                    paragraphs.append(text)

            content = "\n".join(paragraphs)
            images = self.extract_images(article, self.base_url)

            time_elem = soup.select_one(".news_about time")
            pub_time = time_elem.get_text(strip=True)[:20] if time_elem else datetime.now().strftime("%Y年%m月%d日")

            news_id = re.search(r'newsDetail_(\d+)', url)
            news_id = news_id.group(1) if news_id else str(hash(url))[-8:]

            return {
                "newsId": f"thepaper_{news_id}",
                "newsTitle": title[:50],
                "newsContent": self.clean_text(content),
                "newsTime": pub_time,
                "newsImage": images[0] if images else "",
                "newsImages": images,
                "newsUrl": url,
                "source": self.source
            }
        except Exception as e:
            print(f"澎湃详情解析失败: {e}")
            return None


class WangyiSpider(NewsSpider):
    """网易新闻爬虫"""

    def __init__(self):
        super().__init__()
        self.source = "网易"

    async def get_hot_news(self) -> List[Dict]:
        """获取网易新闻"""
        news_list = []

        api_url = "https://news.163.com/special/cm_guonei_03/?callback=data_callback"
        html = await self.fetch_page(api_url)

        if not html:
            return news_list

        try:
            json_str = re.search(r'data_callback\((.*)\)', html, re.DOTALL)
            if not json_str:
                return news_list

            data = json.loads(json_str.group(1))
            items = data[:6] if isinstance(data, list) else []

            tasks = []
            for item in items:
                title = item.get("title", "")
                news_url = item.get("docurl", "") or item.get("url", "")
                pub_time = item.get("time", "")
                image = item.get("imgurl", "") or item.get("imgsrc", "")

                if title and news_url:
                    tasks.append(self._fetch_detail(news_url, title, pub_time, image))

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsTitle"):
                        news_list.append(result)

        except Exception as e:
            print(f"网易新闻解析失败: {e}")

        return news_list[:5]

    async def _fetch_detail(self, url: str, title: str, pub_time: str, image: str) -> Dict:
        """获取网易新闻详情"""
        news_id = re.search(r'/(\w+)\.html', url)
        news_id = news_id.group(1) if news_id else str(hash(url))[-8:]

        html = await self.fetch_page(url)
        content = ""
        images = [image] if image else []

        if html:
            try:
                soup = BeautifulSoup(html, "html.parser")

                article = (
                    soup.select_one(".post_body") or
                    soup.select_one("#content") or
                    soup.select_one(".article-body")
                )

                if article:
                    for tag in article.select("script, style, .post_statement, .ep-source"):
                        tag.decompose()

                    paragraphs = []
                    for p in article.find_all("p"):
                        text = p.get_text(strip=True)
                        if text and len(text) > 5:
                            paragraphs.append(text)

                    content = "\n".join(paragraphs)
                    article_images = self.extract_images(article, "https://www.163.com")
                    if article_images:
                        images = article_images

            except Exception as e:
                print(f"网易详情解析失败: {e}")

        return {
            "newsId": f"wangyi_{news_id}",
            "newsTitle": title[:50],
            "newsContent": self.clean_text(content),
            "newsTime": pub_time or datetime.now().strftime("%Y年%m月%d日"),
            "newsImage": images[0] if images else "",
            "newsImages": images,
            "newsUrl": url,
            "source": self.source
        }


class BaiduSpider(NewsSpider):
    """百度热搜爬虫 - 获取完整内容"""

    def __init__(self):
        super().__init__()
        self.source = "百度热搜"
        self.hot_url = "https://top.baidu.com/board?tab=realtime"

    async def get_hot_news(self) -> List[Dict]:
        """获取百度热搜"""
        news_list = []

        html = await self.fetch_page(self.hot_url)
        if not html:
            return news_list

        try:
            soup = BeautifulSoup(html, "html.parser")
            items = soup.select(".category-wrap_iQLoo")[:6]

            tasks = []
            for idx, item in enumerate(items):
                title_elem = item.select_one(".c-single-text-ellipsis")
                # 获取完整描述的链接
                detail_link = item.select_one("a.title_dIF3B")

                if title_elem:
                    title = title_elem.get_text(strip=True)
                    # 获取热搜详情页链接
                    link = detail_link.get("href") if detail_link else ""
                    tasks.append(self._fetch_baidu_detail(idx, title, link))

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsTitle"):
                        news_list.append(result)

        except Exception as e:
            print(f"百度热搜解析失败: {e}")

        return news_list[:5]

    async def _fetch_baidu_detail(self, idx: int, title: str, detail_url: str) -> Dict:
        """获取百度热搜详情"""
        content = ""
        images = []
        news_url = detail_url

        # 访问百度热搜详情页获取完整内容
        if detail_url:
            html = await self.fetch_page(detail_url)
            if html:
                try:
                    soup = BeautifulSoup(html, "html.parser")

                    # 尝试从搜索结果页找到真实新闻链接
                    news_links = []

                    # 百度搜索结果中的新闻链接
                    for container in soup.select(".c-container, .result-op, .result"):
                        link = container.select_one("a[href]")
                        if link:
                            href = link.get("href", "")
                            # 跳过百度内部链接
                            if href and not href.startswith("/s?") and "baidu.com/link" in href:
                                news_links.append(href)
                            elif href and href.startswith("http") and "baidu.com" not in href:
                                news_links.append(href)

                    # 尝试访问找到的新闻链接获取完整内容
                    for link in news_links[:3]:
                        news_content = await self._fetch_news_content(link)
                        if news_content and len(news_content.get("content", "")) > 200:
                            content = news_content.get("content", "")
                            images = news_content.get("images", [])
                            news_url = link
                            break

                    # 如果还没有内容，尝试从热搜详情页本身获取
                    if len(content) < 100:
                        content_area = (
                            soup.select_one(".c-span-last") or
                            soup.select_one("[class*='content']") or
                            soup.select_one(".news-content")
                        )
                        if content_area:
                            paragraphs = []
                            for elem in content_area.find_all(["p", "span", "div"]):
                                text = elem.get_text(strip=True)
                                if text and len(text) > 20 and "查看更多" not in text and "百度" not in text:
                                    paragraphs.append(text)
                            if paragraphs:
                                content = "\n".join(paragraphs[:10])

                except Exception as e:
                    print(f"百度详情解析失败: {e}")

        return {
            "newsId": f"baidu_{datetime.now().strftime('%Y%m%d')}_{idx}",
            "newsTitle": title[:50],
            "newsContent": self.clean_text(content)[:3000] if content else f"热搜话题：{title}",
            "newsTime": datetime.now().strftime("%Y年%m月%d日"),
            "newsImage": images[0] if images else "",
            "newsImages": images,
            "newsUrl": news_url,
            "source": self.source
        }

    async def _fetch_news_content(self, url: str) -> Optional[Dict]:
        """从新闻页面获取内容"""
        html = await self.fetch_page(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "html.parser")

            # 通用正文选择器
            article = (
                soup.select_one("article") or
                soup.select_one("[class*='content']") or
                soup.select_one("[class*='article']") or
                soup.select_one(".post-content") or
                soup.select_one("#content")
            )

            if article:
                paragraphs = []
                for p in article.find_all("p"):
                    text = p.get_text(strip=True)
                    if text and len(text) > 10:
                        paragraphs.append(text)

                return {
                    "content": "\n".join(paragraphs[:15]),
                    "images": self.extract_images(article, "")
                }
        except:
            pass
        return None


class SouthernWeekendSpider(NewsSpider):
    """南方周末爬虫 - 深度报道"""

    def __init__(self):
        super().__init__()
        self.source = "南方周末"
        self.base_url = "https://www.infzm.com"
        self.headers["Referer"] = "https://www.infzm.com/"

    async def get_hot_news(self) -> List[Dict]:
        """获取南方周末新闻"""
        news_list = []

        # 尝试API和页面
        api_url = "https://www.infzm.com/contents?format=json&page=1&page_size=10"
        data = await self.fetch_json(api_url)

        if data and data.get("data", {}).get("contents"):
            items = data["data"]["contents"][:6]
            tasks = []
            for item in items:
                title = item.get("subject", "")
                cont_id = item.get("id", "")
                pub_time = item.get("publish_time", "")
                image = item.get("cover", "")

                if title and cont_id:
                    tasks.append(self._fetch_detail(cont_id, title, pub_time, image))

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsContent"):
                        news_list.append(result)
        else:
            # 备用：爬取页面
            html = await self.fetch_page(self.base_url)
            if html:
                soup = BeautifulSoup(html, "html.parser")
                links = soup.select("a[href*='/contents/']")[:10]
                seen = set()
                for a in links:
                    title = a.get_text(strip=True)
                    href = a.get("href", "")
                    if title and len(title) > 8 and title not in seen:
                        seen.add(title)
                        cont_id = re.search(r'/contents/(\d+)', href)
                        if cont_id:
                            result = await self._fetch_detail(cont_id.group(1), title, "", "")
                            if result and result.get("newsContent"):
                                news_list.append(result)
                        if len(news_list) >= 5:
                            break

        return news_list[:5]

    async def _fetch_detail(self, cont_id: str, title: str, pub_time: str, image: str) -> Optional[Dict]:
        """获取南方周末文章详情"""
        url = f"{self.base_url}/contents/{cont_id}"
        html = await self.fetch_page(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "html.parser")

            article = (
                soup.select_one(".nfzm-content__content") or
                soup.select_one(".article-content") or
                soup.select_one("article")
            )

            if not article:
                return None

            # 移除无关元素
            for tag in article.select("script, style, .share, .comment"):
                tag.decompose()

            paragraphs = []
            for p in article.find_all(["p", "section"]):
                text = p.get_text(strip=True)
                # 过滤太短的内容和作者署名行
                if text and len(text) > 10:
                    # 跳过纯作者行（如"南方周末记者 xxx"）
                    if text.startswith("南方周末记者") or text.startswith("南方周末实习生"):
                        continue
                    # 清理作者信息（保留内容但移除署名部分）
                    if "南方周末记者" in text or "南方周末实习生" in text:
                        # 如果是开头，尝试提取后面的内容
                        parts = text.split("南方周末实习生")
                        if len(parts) > 1 and len(parts[-1].strip()) > 20:
                            text = parts[-1].strip()
                        else:
                            parts = text.split("南方周末记者")
                            if len(parts) > 1 and len(parts[-1].strip()) > 20:
                                text = parts[-1].strip()
                    paragraphs.append(text)

            content = "\n".join(paragraphs)
            images = self.extract_images(article, self.base_url)
            # 过滤南方周末模板图片
            images = [img for img in images if "wrTAfMW10qIbFlTiBm8w49Pe2JsxFOtqbO2kNT4g" not in img]
            if image and image not in images and "wrTAfMW10qIbFlTiBm8w49Pe2JsxFOtqbO2kNT4g" not in image:
                images.insert(0, image)

            return {
                "newsId": f"nfzm_{cont_id}",
                "newsTitle": title[:50],
                "newsContent": self.clean_text(content),
                "newsTime": pub_time or datetime.now().strftime("%Y年%m月%d日"),
                "newsImage": images[0] if images else "",
                "newsImages": images[:5],
                "newsUrl": url,
                "source": self.source
            }
        except Exception as e:
            print(f"南方周末详情解析失败: {e}")
            return None


class GuangmingSpider(NewsSpider):
    """光明日报爬虫 - 官方媒体"""

    def __init__(self):
        super().__init__()
        self.source = "光明日报"
        self.base_url = "https://www.gmw.cn"
        self.headers["Referer"] = "https://www.gmw.cn/"

    async def get_hot_news(self) -> List[Dict]:
        """获取光明日报新闻"""
        news_list = []

        # 直接爬取光明网首页
        html = await self.fetch_page(self.base_url)
        if not html:
            return news_list

        try:
            soup = BeautifulSoup(html, "html.parser")

            # 查找新闻链接 - 光明网链接格式: content_xxx.htm
            links = soup.select("a[href*='content_'][href$='.htm']")[:20]
            seen_titles = set()
            tasks = []

            for a in links:
                title = a.get_text(strip=True)
                href = a.get("href", "")
                if title and len(title) > 8 and title not in seen_titles and "光明网" not in title:
                    url = href if href.startswith("http") else ("https:" + href if href.startswith("//") else self.base_url + href)
                    seen_titles.add(title)
                    tasks.append(self._fetch_detail(url, title))
                    if len(tasks) >= 6:
                        break

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsContent"):
                        news_list.append(result)

        except Exception as e:
            print(f"光明日报解析失败: {e}")

        return news_list[:5]

    async def _fetch_detail(self, url: str, title: str) -> Optional[Dict]:
        """获取光明日报文章详情"""
        html = await self.fetch_page(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "html.parser")

            # 改进的文章选择器（按优先级）
            article = (
                soup.select_one(".u-mainText") or           # 主要正文选择器
                soup.select_one(".article-content") or      # 文章内容
                soup.select_one("#contentMain") or          # 主内容区域
                soup.select_one(".content") or              # 通用内容选择器
                soup.select_one("article") or               # HTML5 article 标签
                soup.select_one("#articleContent") or       # 文章内容ID
                soup.select_one(".article_content")         # 文章内容类名
            )

            if not article:
                return None

            # 移除无关元素
            for tag in article.select("script, style, .share, .source, .editor, .related, [class*='qr'], [class*='code']"):
                tag.decompose()

            paragraphs = []
            for p in article.find_all("p"):
                text = p.get_text(strip=True)
                if text and len(text) > 10:
                    paragraphs.append(text)

            # 如果没有找到足够的段落，尝试提取所有文本
            if len(paragraphs) < 2:
                all_text = article.get_text(strip=True)
                if all_text and len(all_text) > 50:
                    paragraphs = [all_text]

            content = "\n".join(paragraphs)
            images = self.extract_images(article, self.base_url)

            news_id = re.search(r'/content_(\d+)', url) or re.search(r'/(\d+)\.htm', url)
            news_id = news_id.group(1) if news_id else str(hash(url))[-8:]

            return {
                "newsId": f"gmw_{news_id}",
                "newsTitle": title[:50],
                "newsContent": self.clean_text(content),
                "newsTime": datetime.now().strftime("%Y年%m月%d日"),
                "newsImage": images[0] if images else "",
                "newsImages": images,
                "newsUrl": url,
                "source": self.source
            }
        except Exception as e:
            print(f"光明日报详情解析失败: {e}")
            return None


class RedStarSpider(NewsSpider):
    """红星网爬虫 - 湖南省委组织部"""

    def __init__(self):
        super().__init__()
        self.source = "红星网"
        self.base_url = "https://www.hxw.gov.cn"
        self.headers["Referer"] = "https://www.hxw.gov.cn/"

    async def get_hot_news(self) -> List[Dict]:
        """获取红星网内容"""
        news_list = []

        # 直接爬取页面
        html = await self.fetch_page(self.base_url)
        if html:
            soup = BeautifulSoup(html, "html.parser")
            # 红星网链接格式: /content/xxx.html
            links = soup.select("a[href*='/content/'][href$='.html']")[:15]
            seen = set()
            tasks = []

            for a in links:
                title = a.get_text(strip=True)
                href = a.get("href", "")
                if title and len(title) > 8 and title not in seen:
                    seen.add(title)
                    url = href if href.startswith("http") else self.base_url + href
                    tasks.append(self._fetch_detail(url, title))
                    if len(tasks) >= 6:
                        break

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsContent"):
                        news_list.append(result)

        return news_list[:5]

    async def _fetch_detail(self, url: str, title: str) -> Optional[Dict]:
        """获取红星网文章详情"""
        html = await self.fetch_page(url)
        if not html:
            return None

        try:
            soup = BeautifulSoup(html, "html.parser")

            # 从 div.nev 容器中提取正文内容（避免误爬页脚等内容）
            content_container = soup.select_one("div.nev")
            if not content_container:
                content_container = soup.select_one("div.xituw")

            if not content_container:
                return None

            paragraphs = []
            for p in content_container.find_all("p"):
                text = p.get_text(strip=True)
                # 过滤掉太短的内容和无关内容
                if text and len(text) > 15:
                    # 过滤页脚特征文本（组合判断，避免误过滤正文）
                    is_footer = False
                    if "主办单位" in text or "ICP备案" in text or "备案号" in text:
                        is_footer = True
                    if "技术支持" in text and "红网" in text:
                        is_footer = True
                    if "搜索" in text or "登录" in text:
                        is_footer = True

                    if not is_footer:
                        paragraphs.append(text)

            if not paragraphs:
                return None

            content = "\n".join(paragraphs)

            # 提取发布时间
            pub_time = ""
            time_elem = soup.select_one("div.xituw i")
            if time_elem:
                time_text = time_elem.get_text(strip=True)
                # 提取日期 格式如：2025-12-19
                time_match = re.search(r'(\d{4}-\d{2}-\d{2})', time_text)
                if time_match:
                    pub_time = time_match.group(1)
            if not pub_time:
                pub_time = datetime.now().strftime("%Y-%m-%d")

            # 提取图片 - 过滤红星网模板图片
            images = []
            invalid_patterns = [
                "logo", "icon", "qr", "banner", "ewm",  # 通用
                "/images/fw-", "/images/admin", "/images/btn",  # 红星网模板
                "51.la", ".asp", "cnzz",  # 跟踪像素
            ]
            for img in content_container.find_all("img", src=True):
                src = img.get("src", "")
                if src and not any(x in src.lower() for x in invalid_patterns):
                    if src.startswith("//"):
                        src = "https:" + src
                    elif not src.startswith("http"):
                        src = self.base_url + src
                    images.append(src)

            news_id = re.search(r'/(\d+)\.html', url)
            news_id = news_id.group(1) if news_id else str(hash(url))[-8:]

            return {
                "newsId": f"hxw_{news_id}",
                "newsTitle": title[:50],
                "newsContent": self.clean_text(content),
                "newsTime": pub_time,
                "newsImage": images[0] if images else "",
                "newsImages": images[:5],
                "newsUrl": url,
                "source": self.source
            }
        except Exception as e:
            print(f"红星网详情解析失败: {e}")
            return None


class ElephantSpider(NewsSpider):
    """大象新闻爬虫 - 河南广播电视台"""

    def __init__(self):
        super().__init__()
        self.source = "大象新闻"
        self.base_url = "https://www.hntv.tv"
        self.headers["Referer"] = "https://www.hntv.tv/"

    async def get_hot_news(self) -> List[Dict]:
        """获取大象新闻"""
        news_list = []

        # 直接爬取 hntv.tv 页面
        html = await self.fetch_page(self.base_url)
        if html:
            soup = BeautifulSoup(html, "html.parser")
            # 大象网链接格式: /news/0/xxx
            links = soup.select("a[href*='/news/0/']")[:15]
            seen = set()

            for a in links:
                title = a.get_text(strip=True)
                href = a.get("href", "")
                # 过滤掉太短的标题和非新闻链接
                if title and len(title) > 10 and title not in seen and "直播" not in title:
                    seen.add(title)
                    url = href if href.startswith("http") else self.base_url + href

                    # 从URL提取新闻ID
                    news_id_match = re.search(r'/news/\d+/(\d+)', url)
                    news_id = news_id_match.group(1) if news_id_match else str(hash(url))[-8:]

                    # 大象网详情页有反爬保护，直接使用标题作为内容
                    news_list.append({
                        "newsId": f"elephant_{news_id}",
                        "newsTitle": title[:50],
                        "newsContent": title,  # 详情页无法访问，使用标题
                        "newsTime": datetime.now().strftime("%Y年%m月%d日"),
                        "newsImage": "",
                        "newsImages": [],
                        "newsUrl": url,
                        "source": self.source
                    })

                    if len(news_list) >= 5:
                        break

        return news_list[:5]

    async def _fetch_detail(self, url: str, title: str) -> Optional[Dict]:
        """获取大象新闻详情 - 备用方法"""
        # 大象网详情页有反爬保护，此方法仅作备用
        return None


class WeiboSpider(NewsSpider):
    """微博热搜爬虫"""

    def __init__(self):
        super().__init__()
        self.source = "微博"
        self.headers["Referer"] = "https://weibo.com/"
        self.headers["Cookie"] = ""  # 无需登录cookie

    async def get_hot_news(self) -> List[Dict]:
        """获取微博热搜"""
        news_list = []

        # 微博热搜API
        api_url = "https://weibo.com/ajax/side/hotSearch"
        data = await self.fetch_json(api_url)

        if data and data.get("data", {}).get("realtime"):
            items = data["data"]["realtime"][:8]

            tasks = []
            for idx, item in enumerate(items):
                title = item.get("word", "") or item.get("note", "")
                hot_value = item.get("num", 0) or item.get("raw_hot", 0)
                label = item.get("label_name", "")

                if title:
                    tasks.append(self._fetch_weibo_detail(idx, title, hot_value, label))

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, dict) and result.get("newsTitle"):
                        news_list.append(result)

        return news_list[:5]

    async def _fetch_weibo_detail(self, idx: int, title: str, hot_value: int, label: str) -> Dict:
        """获取微博话题详情"""
        # 搜索该话题获取相关内容
        search_url = f"https://weibo.com/ajax/statuses/hot_band_topic?keyword={title}"
        content = f"热搜话题：{title}"
        images = []

        try:
            data = await self.fetch_json(search_url)
            if data and data.get("data", {}).get("statuses"):
                statuses = data["data"]["statuses"][:3]
                texts = []
                for status in statuses:
                    text = status.get("text_raw", "") or status.get("text", "")
                    # 清理HTML标签
                    text = re.sub(r'<[^>]+>', '', text)
                    if text and len(text) > 20:
                        texts.append(text)
                    # 获取图片
                    pics = status.get("pic_ids", [])
                    if pics:
                        for pic_id in pics[:2]:
                            images.append(f"https://wx1.sinaimg.cn/orj360/{pic_id}.jpg")

                if texts:
                    content = "\n\n".join(texts)
        except Exception as e:
            print(f"微博详情获取失败: {e}")

        hot_str = f"热度: {hot_value}" if hot_value else ""
        label_str = f"[{label}]" if label else ""

        return {
            "newsId": f"weibo_{datetime.now().strftime('%Y%m%d')}_{idx}",
            "newsTitle": f"{label_str}{title}"[:50] if label_str else title[:50],
            "newsContent": self.clean_text(content),
            "newsTime": datetime.now().strftime("%Y年%m月%d日"),
            "newsImage": images[0] if images else "",
            "newsImages": images[:5],
            "newsUrl": f"https://s.weibo.com/weibo?q={title}",
            "source": self.source,
            "extra": hot_str
        }


class NewsAggregator:
    """新闻聚合器 - 整合多个爬虫源"""

    def __init__(self):
        self.spiders = [
            PeoplesDailySpider(),  # 人民日报
            CCTVSpider(),          # 央视新闻
            SinaNewsSpider(),      # 新浪
            WangyiSpider(),        # 网易
            GuangmingSpider(),     # 光明日报
            RedStarSpider(),       # 红星网
            WeiboSpider(),         # 微博
        ]
        self._cache: List[Dict] = []
        self._last_update: Optional[datetime] = None

    async def fetch_all_news(self) -> List[Dict]:
        """并发获取所有新闻源"""
        print(f"开始爬取新闻... {datetime.now()}")

        tasks = [spider.get_hot_news() for spider in self.spiders]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_news = []
        for idx, result in enumerate(results):
            if isinstance(result, list):
                print(f"  {self.spiders[idx].source}: 获取 {len(result)} 条")
                all_news.extend(result)
            else:
                print(f"  {self.spiders[idx].source}: 失败 - {result}")

        self._cache = all_news
        self._last_update = datetime.now()

        print(f"爬取完成，共 {len(all_news)} 条新闻")
        return all_news

    def get_cached_news(self) -> List[Dict]:
        """获取缓存的新闻"""
        return self._cache

    @property
    def last_update(self) -> Optional[datetime]:
        return self._last_update


# 全局聚合器实例
news_aggregator = NewsAggregator()

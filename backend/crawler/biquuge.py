import re
import time
from dataclasses import asdict, dataclass
from typing import Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


@dataclass
class Novel:
    title: str
    author: str
    category: str
    intro: str
    cover_url: str
    detail_url: str


def request_text_with_retry(
    session: requests.Session,
    url: str,
    timeout: int = 20,
    retries: int = 3,
    backoff: float = 0.8,
) -> str:
    last = None
    for i in range(retries):
        try:
            r = session.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
            r.raise_for_status()
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception as e:
            last = e
            time.sleep(backoff * (2**i))
    raise RuntimeError(f"fetch failed after {retries} retries: {url} -> {last}")


def parse_list_page(html: str, base_url: str, category: str) -> list[Novel]:
    soup = BeautifulSoup(html, "lxml")
    novels: list[Novel] = []

    for dl in soup.select("dl"):
        a_title = dl.select_one("h3 a[href]")
        if not a_title:
            continue

        title = a_title.get_text(strip=True)
        detail_url = urljoin(base_url, (a_title.get("href") or "").strip())
        if not title or not detail_url:
            continue

        cover_url = ""
        img = dl.select_one("img[src]")
        if img:
            src = (img.get("src") or "").strip()
            abs_src = urljoin(base_url, src)
            if abs_src and not abs_src.endswith("/images/nocover.jpg"):
                cover_url = abs_src

        author = ""
        for dd in dl.select("dd.book_other"):
            text = dd.get_text(" ", strip=True)
            if "作者" in text:
                author = re.sub(r"^作者[:：]\s*", "", text).strip()
                break

        novels.append(
            Novel(
                title=title,
                author=author,
                category=category,
                intro="",
                cover_url=cover_url,
                detail_url=detail_url,
            )
        )

    return novels


def parse_detail_intro(detail_html: str) -> str:
    """
    根据你截图：简介在 div#intro_pc.intro 内，包含 <strong>简介：</strong> 和 <br>
    """
    soup = BeautifulSoup(detail_html, "lxml")

    intro_el = soup.select_one("#intro_pc")
    if not intro_el:
        # 兜底（不同页面/移动端）
        intro_el = soup.select_one("#intro") or soup.select_one(".intro")

    if not intro_el:
        return ""

    # 获取文本（保留换行）
    text = intro_el.get_text("\n", strip=True)

    # 去掉开头的“简介：”
    text = re.sub(r"^\s*简介[:：]\s*", "", text).strip()

    # 有些页面会在简介里重复书名等，轻微清洗：合并多余空行
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def parse_detail_cover(detail_html: str, base_url: str) -> str:
    """
    可选：从详情页拿更准封面。很多站详情页封面在 .book_info img 或类似位置。
    拿不到就返回空（仍保留列表页 cover_url）。
    """
    soup = BeautifulSoup(detail_html, "lxml")
    img = soup.select_one(".book_info img[src]") or soup.select_one(".info img[src]") or soup.select_one("img[src]")
    if not img:
        return ""
    src = (img.get("src") or "").strip()
    if not src:
        return ""
    abs_src = urljoin(base_url, src)
    if abs_src.endswith("/images/nocover.jpg"):
        return ""
    return abs_src


def build_list_page_url(list_url: str, page: int) -> str:
    if not list_url.endswith("/"):
        list_url += "/"
    return urljoin(list_url, f"{page}.html")


def guess_category_from_list_url(list_url: str) -> str:
    m = re.search(r"/list(\d+)/", list_url)
    if not m:
        return "未知"
    n = int(m.group(1))
    mapping = {
        1: "玄幻小说",
        2: "武侠小说",
        3: "都市小说",
        4: "历史小说",
        5: "网游小说",
        6: "科幻小说",
        7: "言情小说",
        8: "其它小说",
    }
    return mapping.get(n, f"分类{n}")


def enrich_from_detail(
    session: requests.Session,
    novel: Novel,
    delay_detail_sec: float = 0.3,
) -> Novel:
    html = request_text_with_retry(session, novel.detail_url, retries=3)
    novel.intro = parse_detail_intro(html) or novel.intro

    # 可选增强：详情页封面更准则覆盖
    detail_cover = parse_detail_cover(html, base_url=novel.detail_url)
    if detail_cover:
        novel.cover_url = detail_cover

    time.sleep(delay_detail_sec)
    return novel


def novel_to_row(n: Novel) -> dict:
    return asdict(n)
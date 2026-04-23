import argparse
import time
from collections import defaultdict
from pathlib import Path

import pandas as pd
import requests

from backend.crawler.biquuge import (
    Novel,
    build_list_page_url,
    guess_category_from_list_url,
    parse_list_page,
    enrich_from_detail,
    request_text_with_retry,
)

COLS = ["title", "author", "category", "intro", "cover_url", "detail_url"]


def crawl_category(
    session: requests.Session,
    list_url: str,
    per_category: int,
    delay_list_sec: float,
    delay_detail_sec: float,
    max_pages: int = 9999,
) -> list[dict]:
    category = guess_category_from_list_url(list_url)
    results = []
    seen = set()

    for page in range(1, max_pages + 1):
        if len(results) >= per_category:
            break

        page_url = build_list_page_url(list_url, page)
        print(f"[biquuge] {category} list page {page}: {page_url}")

        html = request_text_with_retry(session, page_url, retries=3)
        items = parse_list_page(html, base_url=page_url, category=category)

        if not items:
            print(f"[biquuge] {category} no items parsed, stop at page {page}")
            break

        for it in items:
            if len(results) >= per_category:
                break
            if it.detail_url in seen:
                continue
            seen.add(it.detail_url)

            try:
                enrich_from_detail(session, it, delay_detail_sec=delay_detail_sec)
            except Exception as e:
                # 简介必爬：失败则跳过这本（保证结果里都有 intro 尽量不为空）
                print(f"[biquuge] detail failed, skip: {it.detail_url} -> {e}")
                continue

            # 若简介仍为空，说明解析规则不匹配或页面无简介；这里按“你的需求”选择跳过
            if not (it.intro or "").strip():
                print(f"[biquuge] intro empty, skip: {it.detail_url}")
                continue

            results.append(
                {
                    "title": it.title,
                    "author": it.author,
                    "category": it.category,
                    "intro": it.intro,
                    "cover_url": it.cover_url,
                    "detail_url": it.detail_url,
                }
            )

        time.sleep(delay_list_sec)

    print(f"[biquuge] {category} done, got {len(results)}")
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="https://www.biquuge.com")
    p.add_argument("--lists", default="1,2,3,4,5,6,7,8")
    p.add_argument("--per-category", type=int, default=200)
    p.add_argument("--delay-list", type=float, default=0.6)
    p.add_argument("--delay-detail", type=float, default=0.3)
    p.add_argument("--out", default="data/novels.csv")
    args = p.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    session = requests.Session()

    all_rows = []
    counts = defaultdict(int)

    for n in [int(x.strip()) for x in args.lists.split(",") if x.strip()]:
        list_url = f"{args.base}/list{n}/"
        cat = guess_category_from_list_url(list_url)
        rows = crawl_category(
            session=session,
            list_url=list_url,
            per_category=args.per_category,
            delay_list_sec=args.delay_list,
            delay_detail_sec=args.delay_detail,
        )
        all_rows.extend(rows)
        counts[cat] = len(rows)

    df = pd.DataFrame(all_rows, columns=COLS)
    df = df.drop_duplicates(subset=["detail_url"]).reset_index(drop=True)
    df.to_csv(out_path, index=False, encoding="utf-8-sig")

    print("[biquuge] saved:", out_path)
    print("[biquuge] per-category counts:")
    for k, v in counts.items():
        print(" -", k, v)
    print("[biquuge] total rows:", len(df))


if __name__ == "__main__":
    main()
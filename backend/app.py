from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.recommender.content_based import ContentBasedRecommender

import time
from collections import Counter

app = FastAPI(title="Novel Recommender (CSV + TF-IDF)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

rec = ContentBasedRecommender()


class RecommendRequest(BaseModel):
    liked_ids: list[int] = Field(default_factory=list)
    top_k: int = 10


@app.on_event("startup")
def load_model():
    t0 = time.time()
    rec.fit_from_csv("data/novels.csv")
    print(f"[startup] model fitted. time_ms={(time.time() - t0) * 1000:.1f}")


@app.get("/api/novels")
def list_or_search(query: str = "", category: str = "", page: int = 1, page_size: int = 30):
    items, total = rec.list_page(query=query, category=category, page=page, page_size=page_size)
    return {"data": items, "total": total, "page": page, "page_size": page_size}


@app.get("/api/categories")
def list_categories():
    return {"data": rec.categories()}


@app.post("/api/recommend")
def recommend(req: RecommendRequest):
    t0 = time.time()

    # 输入信息
    liked_ids_raw = list(req.liked_ids or [])
    liked_ids = list(dict.fromkeys([int(x) for x in liked_ids_raw if isinstance(x, int) or str(x).isdigit()]))
    top_k = int(req.top_k or 20)

    print(
        f"[recommend] start liked_ids_raw={len(liked_ids_raw)} "
        f"liked_ids_dedup={len(liked_ids)} top_k={top_k}"
    )

    # 打印喜欢的书（最多 5 本，避免刷屏）
    try:
        if rec.df is not None:
            liked_preview = []
            for i in liked_ids[:5]:
                if 0 <= i < len(rec.df):
                    row = rec.df.iloc[i]
                    liked_preview.append(f"{row.get('title','')}|{row.get('author','')}|{row.get('category','')}")
            if liked_preview:
                print(f"[recommend] liked_preview={liked_preview}")
    except Exception as e:
        print(f"[recommend] liked_preview_error={e!r}")

    # 调用推荐（你现在的 v2）
    t1 = time.time()
    results = rec.recommend_by_liked_ids_v2(liked_ids, top_k=top_k)
    t2 = time.time()

    # 统计信息
    scores = [float(r.score) for r in results] if results else []
    min_s = min(scores) if scores else 0.0
    max_s = max(scores) if scores else 0.0

    author_counter = Counter([(r.author or "").strip() for r in results if (r.author or "").strip()])
    cat_counter = Counter([(r.category or "").strip() for r in results if (r.category or "").strip()])

    # top3 预览
    top_preview = []
    for r in results[:3]:
        top_preview.append(
            f"{r.title} | {r.author} | {r.category} | score={float(r.score):.6f}"
        )

    print(f"[recommend] recommend_time_ms={(t2 - t1) * 1000:.1f} total_time_ms={(t2 - t0) * 1000:.1f}")
    print(f"[recommend] results={len(results)} score_range=[{min_s:.6f}, {max_s:.6f}]")
    if top_preview:
        print(f"[recommend] top3={top_preview}")

    # 多样性概览（只打印前几个）
    if author_counter:
        print(f"[recommend] authors_top={author_counter.most_common(5)}")
    if cat_counter:
        print(f"[recommend] categories_top={cat_counter.most_common(5)}")

    return {"data": [r.__dict__ for r in results]}
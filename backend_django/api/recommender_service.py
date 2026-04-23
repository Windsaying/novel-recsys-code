from __future__ import annotations

from dataclasses import asdict
from typing import Dict, List, Optional

import pandas as pd

from .models import (Novel)

from django.db.models import Q
# 复用你原 FastAPI 后端里的推荐器实现
# 路径：<repo_root>/backend/recommender/content_based.py
from .recommender.content_based import ContentBasedRecommender, RecommendResultV2


class RecommenderService:
    """
    - 启动/重载时从 MySQL 拉全量 novels -> DataFrame -> fit
    - 维护 db_id <-> idx 的映射，保证前端 liked_ids 传 DB id 就能用
    """

    def __init__(self):
        self.rec = ContentBasedRecommender()
        self.df: Optional[pd.DataFrame] = None
        self.id_to_idx: Dict[int, int] = {}
        self.idx_to_id: List[int] = []

    def reload_from_db(self) -> None:
        qs = Novel.objects.all().values(
            "id", "title", "author", "category", "intro", "cover_url", "detail_url"
        )
        rows = list(qs)
        if not rows:
            raise RuntimeError("Novel table is empty. Import CSV first.")

        df = pd.DataFrame(rows).fillna("")
        # 建立映射：DataFrame 行号 idx -> db id
        self.idx_to_id = df["id"].astype(int).tolist()
        self.id_to_idx = {int(dbid): int(i) for i, dbid in enumerate(self.idx_to_id)}

        # 推荐器期望 df 里有这些列（不含 id）
        fit_df = df.drop(columns=["id"])
        self.rec.df = None
        self.rec.vectorizer = None
        self.rec.X = None

        # 这里复用 rec.fit_from_csv 的逻辑：我们直接走内部 fit 流程
        # 简单做法：临时把 df 塞给 rec（用 rec._build_text / vectorizer）
        fit_df = fit_df.copy()
        fit_df["text"] = fit_df.apply(self.rec._build_text, axis=1)
        self.rec.vectorizer = self.rec.vectorizer or None

        # 重新创建 vectorizer（确保 tokenizer/权重等使用你最新版代码）
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize

        self.rec.vectorizer = TfidfVectorizer(
            max_features=50000,
            ngram_range=(1, 2),
            tokenizer=self.rec._tokenize_zh,
            token_pattern=None,
            lowercase=False,
        )
        X = self.rec.vectorizer.fit_transform(fit_df["text"].tolist())
        self.rec.X = normalize(X)
        self.rec.df = fit_df.reset_index(drop=True)

        self.df = df

    def list_page(self, query: str = "", category: str = "", page: int = 1, page_size: int = 30):
        # 直接用 ORM 做分页查询（比 DataFrame 过滤更规范）
        qs = Novel.objects.all()

        if category:
            qs = qs.filter(category=category)

        if query:
            # 简单 contains：title/author/category
            qs = qs.filter(
                # OR 查询
                Q(title__icontains=query) |
                Q(author__icontains=query) |
                Q(category__icontains=query)
            )

        total = qs.count()
        page = max(int(page), 1)
        page_size = min(max(int(page_size), 1), 200)
        offset = (page - 1) * page_size

        data = list(
            qs.order_by("id")[offset: offset + page_size].values(
                "id", "title", "author", "category", "intro", "cover_url", "detail_url"
            )
        )
        return data, total

    def categories(self):
        # ORM 统计
        from django.db.models import Count

        qs = (
            Novel.objects.values("category")
            .exclude(category="")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        return [{"category": r["category"], "count": int(r["count"])} for r in qs]

    def recommend(self, liked_ids: List[int], top_k: int = 10) -> List[dict]:
        if not self.id_to_idx:
            self.reload_from_db()

        liked_idx = []
        for dbid in liked_ids:
            dbid = int(dbid)
            if dbid in self.id_to_idx:
                liked_idx.append(self.id_to_idx[dbid])

        recs: List[RecommendResultV2] = self.rec.recommend_by_liked_ids_v2(liked_idx, top_k=int(top_k))

        # 把内部 idx -> db id
        out = []
        for r in recs:
            dbid = self.idx_to_id[int(r.id)]
            d = asdict(r)
            d["id"] = int(dbid)
            out.append(d)
        return out


service = RecommenderService()
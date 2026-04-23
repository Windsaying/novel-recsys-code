from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

import jieba
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize


@dataclass
class RecommendResult:
    id: int
    title: str
    author: str
    category: str
    intro: str
    cover_url: str
    detail_url: str
    score: float


@dataclass
class RecommendResultV2(RecommendResult):
    reasons: List[str]


class ContentBasedRecommender:
    """
    内容推荐（TF-IDF + 余弦相似度）

    ✅ 评分提升 + 性能优化：
    - 字段加权：title*3, category*2, author*1, intro*1（提升相似度区分度/更“像”）
    - 分词优化：保留“关键单字”、保留数字，过滤标点/空白/停用词
    - V2 两阶段：只对最终 top_k 生成 reasons（大幅提速）
    - top_terms：稀疏向量直接取 top（不 densify）
    - 类别偏好：向量化 mask
    - 展示分数：top_k 内 softmax（不改变排序，让分数更像“置信度”，避免出现很多接近 1 的高分）
    """

    def __init__(self):
        self.df: Optional[pd.DataFrame] = None
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.X = None  # normalized tf-idf matrix (scipy sparse)

        self.stopwords = {
            "的", "了", "和", "与", "及", "在", "对", "就", "都", "而", "是",
            "我", "你", "他", "她", "它", "我们", "你们", "他们", "她们",
            "一个", "一种", "不会", "没有", "开始", "然后", "自己",
            "小说", "作者", "简介", "作品",
        }

        self.keep_single_chars = {
            "仙", "魔", "神", "佛", "妖", "鬼", "剑", "刀", "枪", "弓",
            "龙", "凤", "凰", "帝", "皇", "王", "圣", "尊", "宗",
            "星", "海", "天", "地", "火", "雷", "风", "冰",
        }

        import re as _re
        self._only_punct = _re.compile(r"^[\W_]+$", flags=_re.UNICODE)

    # -------------------------
    # tokenizer
    # -------------------------
    def _tokenize_zh(self, text: str) -> List[str]:
        text = str(text or "").strip()
        if not text:
            return []

        tokens = jieba.lcut(text, cut_all=False)

        out: List[str] = []
        for t in tokens:
            t = (t or "").strip().lower()
            if not t:
                continue

            if self._only_punct.match(t):
                continue

            if t in self.stopwords:
                continue

            if len(t) == 1:
                if t.isdigit() or ("a" <= t <= "z") or (t in self.keep_single_chars):
                    out.append(t)
                continue

            out.append(t)

        return out

    @staticmethod
    def _rep(s: str, k: int) -> str:
        s = str(s or "").strip()
        if not s or k <= 0:
            return ""
        return (" " + s) * k

    def _build_text(self, row: pd.Series) -> str:
        title = str(row.get("title", "") or "")
        author = str(row.get("author", "") or "")
        category = str(row.get("category", "") or "")
        intro = str(row.get("intro", "") or "")

        # 字段加权
        text = (
            self._rep(title, 3)
            + self._rep(category, 2)
            + self._rep(author, 1)
            + self._rep(intro, 1)
        )
        return text.strip()

    def fit_from_csv(self, csv_path: str) -> None:
        df = pd.read_csv(csv_path)

        if df.empty:
            raise ValueError("CSV is empty, cannot fit recommender.")

        for col in ["title", "author", "category", "intro", "cover_url", "detail_url"]:
            if col not in df.columns:
                df[col] = ""

        df = df.fillna("")
        df = df.sample(frac=1, random_state=42).reset_index(drop=True)
        df["text"] = df.apply(self._build_text, axis=1)

        self.vectorizer = TfidfVectorizer(
            max_features=50000,
            ngram_range=(1, 2),
            tokenizer=self._tokenize_zh,
            token_pattern=None,
            lowercase=False,
        )

        X = self.vectorizer.fit_transform(df["text"].tolist())
        X = normalize(X)

        self.df = df.reset_index(drop=True)
        self.X = X

    # -------------------------
    # V1
    # -------------------------
    def recommend_by_liked_ids(self, liked_ids: List[int], top_k: int = 20) -> List[RecommendResult]:
        if self.df is None or self.X is None:
            raise RuntimeError("Recommender not fitted. Call fit_from_csv first.")

        n = len(self.df)
        liked_ids = [i for i in liked_ids if 0 <= int(i) < n]
        if not liked_ids:
            return []

        user_vec = self.X[liked_ids].mean(axis=0)
        scores = (self.X @ user_vec.T).A.ravel()
        for i in liked_ids:
            scores[i] = -1.0

        idx = scores.argsort()[::-1][:top_k]
        results: List[RecommendResult] = []
        for i in idx:
            row = self.df.iloc[int(i)]
            results.append(
                RecommendResult(
                    id=int(i),
                    title=str(row.get("title", "")),
                    author=str(row.get("author", "")),
                    category=str(row.get("category", "")),
                    intro=str(row.get("intro", "")),
                    cover_url=str(row.get("cover_url", "")),
                    detail_url=str(row.get("detail_url", "")),
                    score=float(scores[int(i)]),
                )
            )
        return results

    # -------------------------
    # helpers
    # -------------------------
    def _top_terms_from_vec(self, vec, top_n: int = 8) -> List[str]:
        if self.vectorizer is None or vec is None:
            return []
        names = self.vectorizer.get_feature_names_out()

        if hasattr(vec, "indices") and hasattr(vec, "data"):
            idx = vec.indices
            data = vec.data
            if data is None or len(data) == 0:
                return []

            k = min(top_n, len(data))
            top_pos = np.argpartition(data, -k)[-k:]
            top_pos = top_pos[np.argsort(data[top_pos])[::-1]]

            terms: List[str] = []
            for p in top_pos:
                t = str(names[int(idx[p])])
                if t and t not in terms:
                    terms.append(t)
            return terms[:top_n]

        v = np.asarray(vec).reshape(-1)
        if v.size == 0:
            return []
        top_idx = np.argsort(v)[::-1]
        terms: List[str] = []
        for i in top_idx:
            if v[i] <= 0:
                break
            t = str(names[int(i)])
            if t and t not in terms:
                terms.append(t)
            if len(terms) >= top_n:
                break
        return terms

    def _make_reasons(self, user_terms: List[str], item_terms: List[str], liked_titles: List[str]) -> List[str]:
        user_set = set(user_terms)
        common = [t for t in item_terms if t in user_set][:4]
        reasons: List[str] = []
        if common:
            reasons.append("关键词：" + "、".join(common))
        if liked_titles:
            reasons.append(f"与你喜欢的《{liked_titles[0]}》等相似")
        return reasons

    def _diversify(
        self,
        candidates: List[Dict[str, Any]],
        top_k: int,
        max_per_author: int = 2,
        max_per_category: int = 8,
    ) -> List[Dict[str, Any]]:
        author_cnt = defaultdict(int)
        cat_cnt = defaultdict(int)
        picked: List[Dict[str, Any]] = []

        for c in candidates:
            if len(picked) >= top_k:
                break
            author = (c.get("author") or "").strip()
            cat = (c.get("category") or "").strip()

            if author and author_cnt[author] >= max_per_author:
                continue
            if cat and cat_cnt[cat] >= max_per_category:
                continue

            picked.append(c)
            if author:
                author_cnt[author] += 1
            if cat:
                cat_cnt[cat] += 1

        return picked

    @staticmethod
    def _softmax_display(scores: np.ndarray, temperature: float = 0.25) -> np.ndarray:
        """
        ✅ 展示分数 Softmax（不改排序）：
        - temperature 越小：第一名越突出
        - temperature 越大：更均匀（更不容易出现“过高分”）
        返回值和为 1，适合作为“置信度”展示
        """
        t = max(float(temperature), 1e-9)
        x = scores / t
        x = x - np.max(x)  # 数值稳定
        p = np.exp(x)
        s = float(np.sum(p))
        if s <= 0:
            return np.zeros_like(scores)
        return p / s

    # -------------------------
    # V2
    # -------------------------
    def recommend_by_liked_ids_v2(
        self,
        liked_ids: List[int],
        top_k: int = 20,
        alpha_same_cat: float = 0.18,
        beta_other_cat: float = 0.06,
        explore_ratio: float = 0.2,
        max_per_author: int = 2,
        max_per_category: int = 8,
        pool_size: int = 0,
        display_temperature: float = 0.25,  # ✅ 你可调这个让分数更“平滑”
    ) -> List[RecommendResultV2]:
        if self.df is None or self.X is None or self.vectorizer is None:
            raise RuntimeError("Recommender not fitted. Call fit_from_csv first.")

        n = len(self.df)
        liked_ids = [int(i) for i in dict.fromkeys(liked_ids) if 0 <= int(i) < n]
        if not liked_ids:
            return []

        top_k = max(1, min(int(top_k), 50))

        if not pool_size or pool_size <= 0:
            pool_size = max(200, top_k * 20)
        pool_size = min(int(pool_size), n)

        user_vec = self.X[liked_ids].mean(axis=0)
        scores = (self.X @ user_vec.T).A.ravel()
        for i in liked_ids:
            scores[i] = -1.0

        liked_titles = [str(self.df.iloc[i].get("title", "")) for i in liked_ids]
        liked_cats = [str(self.df.iloc[i].get("category", "")) for i in liked_ids]
        cat_counter = Counter([c for c in liked_cats if c and c != "nan"])
        preferred_cats = set([c for c, _ in cat_counter.most_common(3)])
        if not preferred_cats and liked_cats:
            preferred_cats = {liked_cats[0]}

        if preferred_cats:
            cats = self.df["category"].astype(str).to_numpy()
            scores = scores.copy()
            pref_mask = np.isin(cats, list(preferred_cats))
            valid = scores > 0
            scores[valid & pref_mask] *= (1.0 + alpha_same_cat)
            scores[valid & (~pref_mask)] *= (1.0 - beta_other_cat)

        cand_idx = np.argsort(scores)[::-1][:pool_size]

        candidates: List[Dict[str, Any]] = []
        for i in cand_idx:
            s = float(scores[int(i)])
            if s <= 0:
                continue
            row = self.df.iloc[int(i)]
            candidates.append(
                {
                    "id": int(i),
                    "title": str(row.get("title", "")),
                    "author": str(row.get("author", "")),
                    "category": str(row.get("category", "")),
                    "intro": str(row.get("intro", "")),
                    "cover_url": str(row.get("cover_url", "")),
                    "detail_url": str(row.get("detail_url", "")),
                    "score": s,  # raw
                }
            )

        explore_k = int(round(top_k * float(explore_ratio)))
        exploit_k = top_k - explore_k

        exploit: List[Dict[str, Any]] = []
        explore: List[Dict[str, Any]] = []
        for c in candidates:
            cat = (c.get("category") or "").strip()
            if preferred_cats and cat not in preferred_cats:
                explore.append(c)
            else:
                exploit.append(c)

        exploit = self._diversify(exploit, top_k=exploit_k, max_per_author=max_per_author, max_per_category=max_per_category)
        explore = self._diversify(explore, top_k=explore_k, max_per_author=max_per_author, max_per_category=max_per_category)

        merged = exploit + explore
        if len(merged) < top_k:
            used = {x["id"] for x in merged}
            rest = [c for c in candidates if c["id"] not in used]
            rest = self._diversify(rest, top_k=top_k - len(merged), max_per_author=max_per_author, max_per_category=max_per_category)
            merged += rest
        merged = merged[:top_k]

        user_terms = self._top_terms_from_vec(user_vec, top_n=8)

        results: List[RecommendResultV2] = []
        for c in merged:
            i = int(c["id"])
            item_terms = self._top_terms_from_vec(self.X[i], top_n=6)
            reasons = self._make_reasons(user_terms, item_terms, liked_titles)

            results.append(
                RecommendResultV2(
                    id=i,
                    title=str(c["title"]),
                    author=str(c["author"]),
                    category=str(c["category"]),
                    intro=str(c["intro"]),
                    cover_url=str(c["cover_url"]),
                    detail_url=str(c["detail_url"]),
                    score=float(c["score"]),  # raw for now
                    reasons=list(reasons),
                )
            )

        # ✅ 展示分数：softmax（不改排序）
        if results:
            raw = np.array([r.score for r in results], dtype=float)
            display = self._softmax_display(raw, temperature=display_temperature)
            for r, ds in zip(results, display):
                r.score = float(ds)

        return results

    # -------------------------
    # list/search/categories for frontend
    # -------------------------
    def search(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        if self.df is None:
            return []
        q = (query or "").strip().lower()
        if not q:
            df = self.df.head(limit)
        else:
            mask = (
                self.df["title"].astype(str).str.lower().str.contains(q, na=False)
                | self.df["author"].astype(str).str.lower().str.contains(q, na=False)
                | self.df["category"].astype(str).str.lower().str.contains(q, na=False)
            )
            df = self.df[mask].head(limit)

        out = []
        for i, row in df.iterrows():
            out.append(
                {
                    "id": int(i),
                    "title": str(row.get("title", "")),
                    "author": str(row.get("author", "")),
                    "category": str(row.get("category", "")),
                    "intro": str(row.get("intro", "")),
                    "cover_url": str(row.get("cover_url", "")),
                    "detail_url": str(row.get("detail_url", "")),
                }
            )
        return out

    def list_page(self, query: str = "", category: str = "", page: int = 1, page_size: int = 30):
        if self.df is None:
            return [], 0

        q = (query or "").strip().lower()
        cat = (category or "").strip()

        df = self.df
        if cat:
            df = df[df["category"] == cat]

        if q:
            mask = (
                df["title"].astype(str).str.lower().str.contains(q, na=False)
                | df["author"].astype(str).str.lower().str.contains(q, na=False)
                | df["category"].astype(str).str.lower().str.contains(q, na=False)
            )
            df = df[mask]

        total = int(len(df))

        page = max(int(page), 1)
        page_size = int(page_size)
        page_size = min(max(page_size, 1), 200)

        start = (page - 1) * page_size
        end = start + page_size
        df_page = df.iloc[start:end]

        items = []
        for i, row in df_page.iterrows():
            items.append(
                {
                    "id": int(i),
                    "title": str(row.get("title", "")),
                    "author": str(row.get("author", "")),
                    "category": str(row.get("category", "")),
                    "intro": str(row.get("intro", "")),
                    "cover_url": str(row.get("cover_url", "")),
                    "detail_url": str(row.get("detail_url", "")),
                }
            )

        return items, total

    def categories(self):
        if self.df is None:
            return []
        vc = self.df["category"].fillna("").astype(str).value_counts()
        data = []
        for cat, cnt in vc.items():
            if not cat:
                continue
            data.append({"category": cat, "count": int(cnt)})
        return data
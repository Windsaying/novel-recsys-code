import http from "./http";

export async function fetchCategories() {
  const res = await http.get("/api/categories");
  return res.data; // {data:[{category,count}]}
}

export async function fetchNovels(params) {
  const res = await http.get("/api/novels", { params });
  return res.data; // {data:[...], total:n}
}

export async function recommend(top_k = 10, liked_ids = null) {
  // liked_ids 传 null：让后端从当前登录用户 likes 读取
  const body = liked_ids ? { liked_ids, top_k } : { top_k };
  const res = await http.post("/api/recommend", body);
  return res.data; // {data:[...]}
}
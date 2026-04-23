import http from "./http";

export async function changePassword(current_password, new_password, new_password2) {
  const res = await http.post("/api/auth/change_password", {
    current_password,
    new_password,
    new_password2,
  });
  return res.data;
}

export async function login(username, password) {
  const res = await http.post("/api/auth/login", { username, password });
  return res.data;
}

export async function register(username, password, password2) {
  const res = await http.post("/api/auth/register", { username, password, password2 });
  return res.data;
}

export async function logout() {
  const res = await http.post("/api/auth/logout", {});
  return res.data;
}

export async function getLikes() {
  const res = await http.get("/api/likes");
  return res.data; // { data: [novelObj,...] }
}

export async function toggleLike(novel_id, liked = null) {
  const payload = liked === null ? { novel_id } : { novel_id, liked };
  const res = await http.post("/api/likes/toggle", payload);
  return res.data;
}
import axios from "axios";

function getCookie(name) {
  const m = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
  return m ? decodeURIComponent(m[2]) : null;
}

const http = axios.create({
  baseURL: "http://localhost:8000",
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

http.interceptors.request.use((config) => {
  const token = getCookie("csrftoken"); // Django default
  if (token) {
    config.headers = config.headers || {};
    config.headers["X-CSRFToken"] = token;
  }
  return config;
});

export async function initCsrf() {
  // Trigger backend to set csrftoken cookie
  await http.get("/api/csrf");
}

export default http;
# 互联网小说推荐系统（Django + Vue）

## 1、项目简介

一个前后端分离的互联网小说推荐系统：

- 前端：Vue 3 + Vite + Element Plus
- 后端：Django + Django REST Framework（DRF）
- 数据库：MySQL
- 认证方式：Django Session（Cookie）+ CSRF 防护
- 功能：
  - 小说列表（分页 / 搜索 / 分类筛选）
  - 喜欢/取消喜欢（能够落库到数据库，按用户）
  - 推荐结果生成（基于内容/相似度的推荐逻辑，在后端计算）
  - 用户：注册 / 登录 / 退出 / 修改密码

---

## 2、前/后端目录结构

```
.
├── backend_django/
│   ├── manage.py
│   ├── novel_recsys/
│   │   └── settings.py
│   └── api/
│       ├── urls.py
│       ├── views.py
│       └── models.py
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.vue
        └── api/
            ├── http.js
            ├── auth.js
            └── novels.js
```

---

## 3、环境要求

- Python 3.9+（推荐 3.10/3.11）
- Node.js 18+（推荐 18/20）
- npm（或 pnpm/yarn 均可，这里以 npm 为例）

---

## 4、后端安装与启动（Django框架）

### 1) 创建虚拟环境并安装依赖

```bash
cd backend_django

python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2) 创建 MySQL 数据库与用户
登录 MySQL（或用 Workbench）执行：

```sql
CREATE DATABASE novel_recsys DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER 'novel_user'@'localhost' IDENTIFIED BY 'novel_password';
GRANT ALL PRIVILEGES ON novel_recsys.* TO 'novel_user'@'localhost';
FLUSH PRIVILEGES;
```

> 注：如果你打算连接的 MySQL 不在本机，把 `'localhost'` 换成 `'%'` 或你的服务器 IP，并同步修改 settings.py 的 HOST（见下一条）。

### 3) 配置后端 MySQL 连接（settings.py）
打开 `backend_django/novel_recsys/settings.py`，确保各字段的内容与你的 MySQL 配置一致：

```python
DATABASES = {
  "default": {
    "ENGINE": "django.db.backends.mysql",
    "NAME": "novel_recsys",
    "USER": "novel_user",
    "PASSWORD": "novel_password",
    "HOST": "127.0.0.1",
    "PORT": "3306",
    "OPTIONS": {"charset": "utf8mb4"},
  }
}
```



### 4) 迁移数据库（第一次配置时必须做）
```bash
python manage.py migrate
```

迁移完成后，MySQL 的 `novel_recsys` 库里会出现：
- 用户表：`auth_user`
- 业务表：`django_session`
- 业务表：`api_novel`、`api_like` 等

### 5) 导入小说数据（关键步骤：否则前端列表为空）
该项目已提供我们爬取的数据文件，数据文件路径为`data/novels.csv`。 

然后执行：
```bash
python manage.py import_novels --path data/novels.csv --update
```

参数说明：
- `--path`：数据文件路径
- `--update`：按 `title+author` 去重并更新字段
- `--truncate`：导入前清空小说表（在重导时可用）

> 导入命令会自动匹配字段名：title/书名，author/作者，category/类别，intro/简介，cover_url/封面，detail_url/小说详情页。

### 6) 启动后端
```bash
python manage.py runserver 127.0.0.1:8000
```

后端默认地址：

- http://127.0.0.1:8000

---

## 5、前端安装与启动（Vite + Vue）
进入前端目录并安装依赖，执行：

```bash
cd frontend
npm install
npm run dev
```

前端默认地址：

- http://localhost:5173

---

## 6、关键配置说明（CORS + CSRF + Session）

### 1) 为什么需要这些配置？
由于我们采用了典型的 **SPA（localhost:5173）调用后端（localhost:8000）**，且使用 **Django Session Cookie** 来登录。  
这种模式必须同时满足：

- 前端请求带 cookie：`withCredentials: true`
- 后端允许跨域携带 cookie：`CORS_ALLOW_CREDENTIALS = True`
- Django CSRF 校验通过：
  - `CSRF_TRUSTED_ORIGINS` 必须包含前端 origin
  - 前端 POST/PUT/DELETE 必须带 `X-CSRFToken`

### 2) settings.py（后端）开发环境
确保 `backend_django/novel_recsys/settings.py` 有类似配置：

```python
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
```

### 3) 前端 http.js（axios）开发环境
- `withCredentials: true`
- 自动读取 `csrftoken` cookie 并设置请求头 `X-CSRFToken`
- 启动时先 `GET /api/csrf`，让后端下发 csrftoken cookie

---

## 7、API 约定（主要接口）

### 1) CSRF
- `GET /api/csrf`
  - 用途：让后端响应 `Set-Cookie: csrftoken=...`

### 2) 认证相关（Session）
- `POST /api/auth/register`
  - body: `{ username, password, password2 }`
  - 注册后自动登录（建立 session）
- `POST /api/auth/login`
  - body: `{ username, password }`
- `POST /api/auth/logout`
- `POST /api/auth/change_password`
  - body: `{ current_password, new_password, new_password2 }`
  - 验证旧密码后修改密码，并保持当前 session（不强制下线）

### 3) 喜欢（可同步到数据库）
- `GET /api/likes`
  - 返回：`{ data: [novelObj, ...] }`（直接返回小说对象数组）
- `POST /api/likes/toggle`
  - body: `{ novel_id, liked }`
  - liked=true：设置喜欢；liked=false：取消喜欢

### 4) 小说与推荐
- `GET /api/novels`
  - query params: `query, category, page, page_size`
- `GET /api/categories`
- `POST /api/recommend`
  - 推荐接口（具体参数按你的后端实现）

---

## 8、前端功能说明

### 1) 喜欢/取消喜欢
- 左侧小说列表可“喜欢/取消喜欢”
- 登录后喜欢数据会保存到数据库，刷新不丢失
- 右侧“我的偏好”支持 tag 关闭取消喜欢、清空全部

### 2) 推荐结果
- 选择一定数量的喜欢小说后点击“生成推荐”
- 推荐结果展示：封面、标题、作者、类别、简介、（可选）推荐理由

### 3) 修改密码
- 登录后，在页面顶部“退出”旁边有 **修改密码** 按钮
- 弹窗中需要：
  - 当前密码
  - 新密码
  - 确认新密码

---

## 9、搭建项目时遇到的常见问题排查

### 1) CSRF Failed: Origin checking failed
原因：前端 origin 不在 `CSRF_TRUSTED_ORIGINS`

解决：在 `settings.py` 加入：
```python
CSRF_TRUSTED_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
```
并重启后端。

### 2) CSRF Failed: CSRF token missing
原因：前端 POST 没带 `X-CSRFToken` 或未先获取 csrftoken cookie。

解决：
- 后端提供 `GET /api/csrf`
- 前端启动时调用一次并在 axios 拦截器设置 `X-CSRFToken`

### 3) 登录后点击“喜欢”仍然提示未认证
检查：
- axios 是否设置 `withCredentials: true`
- 后端是否设置 `CORS_ALLOW_CREDENTIALS = True`
- 浏览器中是否有 `sessionid` cookie

---

## 10、项目部署建议
- 前端打包：`npm run build`（产物在 `frontend/dist`）
- 后端：
  - `DEBUG=False`
  - 配置允许的域名（CORS/CSRF/ALLOWED_HOSTS）
  - 使用 nginx + gunicorn/uwsgi
- Cookie 安全：
  - HTTPS 下建议：`CSRF_COOKIE_SECURE=True`、`SESSION_COOKIE_SECURE=True`
  - 正式域名下配置 `CSRF_TRUSTED_ORIGINS` 为你的线上域名

---

## 11、版本说明
项目依赖版本见 `requirements.txt` 与 `frontend/package.json`。

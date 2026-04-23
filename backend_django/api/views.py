from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.db.models import Count, Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Like, Novel
from .recommender_service import service

from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie

from django.contrib.auth.models import User

from django.contrib.auth import update_session_auth_hash


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_change_password(request):
    """
    body: { current_password, new_password, new_password2 }
    - 验证当前密码
    - 设置新密码
    - update_session_auth_hash: 修改密码后不让 session 失效（无需重新登录）
    """
    body = request.data or {}
    current_password = body.get("current_password") or ""
    new_password = body.get("new_password") or ""
    new_password2 = body.get("new_password2") or ""

    if not current_password:
        return Response({"detail": "请输入当前密码"}, status=400)
    if not new_password:
        return Response({"detail": "请输入新密码"}, status=400)
    if len(new_password) < 4:
        return Response({"detail": "新密码至少 4 位"}, status=400)
    if new_password != new_password2:
        return Response({"detail": "两次新密码不一致"}, status=400)

    # 验证旧密码
    user = authenticate(username=request.user.username, password=current_password)
    if user is None:
        return Response({"detail": "当前密码不正确"}, status=400)

    # 设置新密码
    request.user.set_password(new_password)
    request.user.save()

    # 保持当前登录态
    update_session_auth_hash(request, request.user)

    return Response({"data": "ok"})

@ensure_csrf_cookie
def csrf(request):
    """
    前端首次访问调用它，用于下发 csrftoken cookie。
    """
    return JsonResponse({"data": "ok"})

@api_view(["POST"])
def auth_register(request):
    """
    body: { "username": "...", "password": "...", "password2": "..."(optional) }
    创建用户并自动登录（返回 session cookie）
    """
    body = request.data or {}
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    password2 = body.get("password2", None)

    if not username:
        return Response({"detail": "用户名不能为空"}, status=400)
    if len(username) < 3:
        return Response({"detail": "用户名至少 3 个字符"}, status=400)

    if not password:
        return Response({"detail": "密码不能为空"}, status=400)
    if len(password) < 4:
        return Response({"detail": "密码至少 4 个字符"}, status=400)

    if password2 is not None and password != password2:
        return Response({"detail": "两次密码不一致"}, status=400)

    if User.objects.filter(username=username).exists():
        return Response({"detail": "用户名已存在"}, status=400)

    user = User.objects.create_user(username=username, password=password)

    # 注册后自动登录（建立 session）
    django_login(request, user)

    return Response({"data": {"id": user.id, "username": user.username}})

@api_view(["POST"])
def auth_login(request):
    """
    body: { "username": "...", "password": "..." }
    sets session cookie if success
    """
    body = request.data or {}
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""

    user = authenticate(request, username=username, password=password)
    if user is None:
        return Response({"detail": "用户名或密码错误"}, status=400)

    django_login(request, user)
    return Response({"data": {"id": user.id, "username": user.username}})


@api_view(["POST"])
def auth_logout(request):
    django_logout(request)
    return Response({"data": True})


@api_view(["GET"])
def novels(request):
    query = (request.GET.get("query") or "").strip()
    category = (request.GET.get("category") or "").strip()
    page = int(request.GET.get("page") or 1)
    page_size = int(request.GET.get("page_size") or 30)

    qs = Novel.objects.all()
    if category:
        qs = qs.filter(category=category)

    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(author__icontains=query) | Q(category__icontains=query))

    total = qs.count()
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    offset = (page - 1) * page_size

    data = list(
        qs.order_by("id")[offset: offset + page_size].values(
            "id", "title", "author", "category", "intro", "cover_url", "detail_url"
        )
    )
    return Response({"data": data, "total": total})


@api_view(["GET"])
def categories(request):
    qs = (
        Novel.objects.values("category")
        .exclude(category="")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    data = [{"category": r["category"], "count": int(r["count"])} for r in qs]
    return Response({"data": data})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def likes_list(request):
    """
    returns: { data: [ {id,title,author,category,intro,cover_url,detail_url}, ... ] }
    """
    qs = (
        Like.objects
        .filter(user=request.user)
        .select_related("novel")
        .order_by("-created_at")
    )

    data = []
    for like in qs:
        n = like.novel
        data.append({
            "id": n.id,
            "title": n.title,
            "author": n.author,
            "category": n.category,
            "intro": n.intro,
            "cover_url": n.cover_url,
            "detail_url": n.detail_url,
        })

    return Response({"data": data})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def likes_toggle(request):
    """
    body: { "novel_id": 123, "liked": true/false(optional) }
    - if liked is omitted: toggle
    - if liked=true: ensure like exists
    - if liked=false: ensure like removed
    """
    body = request.data or {}
    novel_id = body.get("novel_id")
    if not novel_id:
        return Response({"detail": "novel_id is required"}, status=400)

    novel = Novel.objects.filter(id=novel_id).first()
    if not novel:
        return Response({"detail": "novel not found"}, status=404)

    liked = body.get("liked", None)

    qs = Like.objects.filter(user=request.user, novel=novel)
    exists = qs.exists()

    if liked is None:
        # toggle
        if exists:
            qs.delete()
            return Response({"data": {"novel_id": novel.id, "liked": False}})
        Like.objects.create(user=request.user, novel=novel)
        return Response({"data": {"novel_id": novel.id, "liked": True}})

    liked = bool(liked)
    if liked and not exists:
        Like.objects.create(user=request.user, novel=novel)
    if (not liked) and exists:
        qs.delete()

    return Response({"data": {"novel_id": novel.id, "liked": liked}})


@api_view(["POST"])
def recommend(request):
    """
    body:
    - { liked_ids: [1,2,3], top_k: 10 }  # 兼容旧前端
    or
    - { top_k: 10 }                      # 登录后自动用 DB likes
    """
    body = request.data or {}
    top_k = int(body.get("top_k") or 10)

    liked_ids = body.get("liked_ids", None)
    if liked_ids is None:
        # 如果没传 liked_ids，尝试从当前用户 likes 读取（未登录则为空）
        if request.user and request.user.is_authenticated:
            liked_ids = list(Like.objects.filter(user=request.user).values_list("novel_id", flat=True))
        else:
            liked_ids = []

    data = service.recommend(liked_ids=liked_ids, top_k=top_k)
    return Response({"data": data})
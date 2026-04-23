<template>
  <div class="page">
    <div class="container">
      <!-- 顶部横幅 -->
      <div class="banner">
        <div class="banner__left">
          <div class="banner__title">互联网小说推荐系统</div>
          <div class="banner__subtitle">基于内容的推荐 · 分类筛选 · 分页浏览</div>
        </div>

        <div class="banner__right">
          <div v-if="currentUser" class="user-pill">
            已登录：<b>{{ currentUser.username }}</b>
          </div>

          <el-button v-if="!currentUser" type="primary" @click="openAuth('login')">登录</el-button>

          <template v-else>
            <el-button @click="openChangePwd">修改密码</el-button>
            <el-button @click="doLogout">退出</el-button>
          </template>
        </div>
      </div>

      <el-row :gutter="16" class="layout-row">
        <!-- ✅ 风格A：左边更宽 -->
        <el-col :span="15" class="layout-col">
          <el-card class="panel">
            <template #header>
              <div style="display:flex; gap:12px; align-items:center; flex-wrap: wrap;">
                <div style="font-weight:600;">小说列表</div>

                <el-input
                  v-model="query"
                  placeholder="搜索：书名 / 作者 / 类别"
                  clearable
                  @keyup.enter="onSearch"
                  style="max-width: 360px;"
                />

                <el-select
                  v-model="selectedCategory"
                  placeholder="选择类别"
                  clearable
                  style="width: 180px;"
                  @change="onCategoryChange"
                >
                  <el-option
                    v-for="c in categories"
                    :key="c.category"
                    :label="`${c.category} (${c.count})`"
                    :value="c.category"
                  />
                </el-select>

                <el-button type="primary" @click="onSearch">搜索</el-button>
                <el-button @click="reset">重置</el-button>
              </div>
            </template>

            <div class="panel__body panel__body--scroll">
              <!-- ✅ 避免挤压：fixed table layout -->
              <el-table :data="novels" stripe table-layout="fixed">
                <el-table-column label="封面" width="84">
                  <template #default="{ row }">
                    <el-image
                      v-if="row.cover_url"
                      :src="row.cover_url"
                      style="width:56px;height:76px; border-radius:6px;"
                      fit="cover"
                    />
                    <div v-else style="width:56px;height:76px;background:#f2f2f2;border-radius:6px;"></div>
                  </template>
                </el-table-column>

                <!-- ✅ 书名更宽，减少遮挡 -->
                <el-table-column prop="title" label="书名" min-width="220" />
                <el-table-column prop="author" label="作者" width="120" />
                <el-table-column prop="category" label="类别" width="110" />

                <el-table-column label="操作" width="190">
                  <template #default="{ row }">
                    <el-button
                      size="small"
                      :type="likedMap[row.id] ? 'danger' : 'success'"
                      @click="toggleLikeUi(row)"
                    >
                      {{ likedMap[row.id] ? '取消喜欢' : '喜欢' }}
                    </el-button>
                    <el-button size="small" @click="openDetail(row)">详情</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>

            <!-- 分页 -->
            <div class="panel__footer panel__footer--pagination">
              <el-pagination
                v-model:current-page="page"
                v-model:page-size="limit"
                :total="total"
                layout="prev, pager, next, jumper"
                :pager-count="7"
                :small="false"
                background
                @current-change="onPageChange"
                @size-change="onPageSizeChange"
              />
            </div>
          </el-card>
        </el-col>

        <!-- ✅ 风格A：右边稍窄但仍更“占屏” -->
        <el-col :span="9" class="layout-col">
          <el-card class="panel">
            <template #header>
              <div style="display:flex; justify-content:space-between; align-items:center; gap:12px;">
                <div style="font-weight:600;">我喜欢的小说</div>

                <div style="display:flex; gap:8px; align-items:center;">
                  <el-button @click="clearLiked" :disabled="liked.length===0">
                    清空
                  </el-button>

                  <el-button
                    type="primary"
                    @click="recommendNow"
                    :disabled="liked.length===0 || loadingRec"
                  >
                    {{ loadingRec ? '生成中...' : '生成推荐' }}
                  </el-button>
                </div>
              </div>
            </template>

            <div class="panel__body panel__body--scroll">
              <div v-if="!currentUser" style="color:#666;">
                你还未登录。登录后“喜欢”列表会同步到账号，请先登录/注册。
                <el-button link type="primary" @click="openAuth('login')">去登录</el-button>
                <span style="margin: 0 6px; color:#bbb;">/</span>
                <el-button link type="primary" @click="openAuth('register')">去注册</el-button>
              </div>

              <div v-if="liked.length===0" style="color:#666; margin-top: 8px;">
                从左侧列表点“喜欢”添加偏好。
              </div>

              <el-tag
                v-for="item in liked"
                :key="item.id"
                closable
                @close="unlike(item)"
                style="margin: 0 8px 8px 0;"
              >
                {{ item.title }}
              </el-tag>

              <el-divider />

              <div style="font-weight:600; margin-bottom:8px;">推荐结果</div>

              <div v-if="recommendations.length===0" style="color:#666;">
                还没有推荐结果。请先选择喜欢的小说，再点击“生成推荐”。
              </div>

              <div class="rec-list">
                <el-card v-for="r in recommendations" :key="r.id" class="rec-card">
                  <div class="rec-card__row">
                    <el-image
                      v-if="r.cover_url"
                      :src="r.cover_url"
                      class="rec-card__cover"
                      fit="cover"
                    />
                    <div class="rec-card__content">
                      <div class="rec-card__top">
                        <div class="rec-card__title">{{ r.title }}</div>
                      </div>

                      <div class="rec-card__meta">{{ r.author }} · {{ r.category }}</div>

                      <div class="rec-card__intro">
                        {{ r.intro }}
                      </div>

                      <div
                        v-if="r.reasons && r.reasons.length"
                        class="rec-card__reasons"
                      >
                        <div
                          v-for="(t, idx) in r.reasons"
                          :key="idx"
                          v-show="!String(t).startsWith('关键词：')"
                        >
                          · {{ t }}
                        </div>
                      </div>

                      <div class="rec-card__actions">
                        <el-button size="small" @click="openDetail(r)">详情</el-button>
                        <el-button
                          size="small"
                          :type="likedMap[r.id] ? 'danger' : 'success'"
                          @click="toggleLikeUi(r)"
                        >
                          {{ likedMap[r.id] ? '取消喜欢' : '加入偏好' }}
                        </el-button>
                      </div>
                    </div>
                  </div>
                </el-card>
              </div>
            </div>
          </el-card>
        </el-col>
      </el-row>

      <!-- 详情弹窗 -->
      <el-dialog
        v-model="detailDialogVisible"
        width="720px"
        :append-to-body="true"
        :close-on-click-modal="true"
      >
        <template #header>
          <div style="display:flex; align-items:center; gap:10px;">
            <div style="font-weight:800;">小说详情</div>
            <div style="color:#999; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">
              {{ detailItem?.title || '' }}
            </div>
          </div>
        </template>

        <div v-if="detailItem" class="detail">
          <div class="detail__left">
            <el-image
              v-if="detailItem.cover_url"
              :src="detailItem.cover_url"
              class="detail__cover"
              fit="cover"
            />
            <div v-else class="detail__cover detail__cover--empty"></div>
          </div>

          <div class="detail__right">
            <div class="detail__title">{{ detailItem.title }}</div>
            <div class="detail__meta">
              {{ detailItem.author || '未知作者' }} · {{ detailItem.category || '未知类别' }}
            </div>

            <div class="detail__intro-label">简介</div>
            <div class="detail__intro">
              {{ detailItem.intro || '暂无简介' }}
            </div>
          </div>
        </div>

        <template #footer>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:12px;">
            <div style="color:#999; font-size:12px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">
              {{ detailItem?.detail_url || '' }}
            </div>
            <div style="display:flex; gap:8px;">
              <el-button @click="detailDialogVisible=false">关闭</el-button>
              <el-button type="primary" :disabled="!detailItem?.detail_url" @click="readNow">
                阅读
              </el-button>
            </div>
          </div>
        </template>
      </el-dialog>

      <!-- 登录/注册弹窗 -->
      <el-dialog v-model="authDialogVisible" title="登录/注册" width="460px" :close-on-click-modal="false">
        <el-tabs v-model="authTab" stretch>
          <el-tab-pane label="登录" name="login">
            <el-form :model="loginForm" label-width="80px" @submit.prevent>
              <el-form-item label="用户名">
                <el-input v-model="loginForm.username" autocomplete="username" />
              </el-form-item>
              <el-form-item label="密码">
                <el-input v-model="loginForm.password" type="password" show-password autocomplete="current-password" />
              </el-form-item>
            </el-form>

            <div style="display:flex; justify-content:flex-end; gap:8px;">
              <el-button @click="authDialogVisible=false">取消</el-button>
              <el-button type="primary" :loading="authLoading" @click="doLogin">登录</el-button>
            </div>
          </el-tab-pane>

          <el-tab-pane label="注册" name="register">
            <el-form :model="registerForm" label-width="80px" @submit.prevent>
              <el-form-item label="用户名">
                <el-input v-model="registerForm.username" autocomplete="username" />
              </el-form-item>
              <el-form-item label="密码">
                <el-input v-model="registerForm.password" type="password" show-password autocomplete="new-password" />
              </el-form-item>
              <el-form-item label="确认密码">
                <el-input v-model="registerForm.password2" type="password" show-password autocomplete="new-password" />
              </el-form-item>
            </el-form>

            <div style="display:flex; justify-content:flex-end; gap:8px;">
              <el-button @click="authDialogVisible=false">取消</el-button>
              <el-button type="primary" :loading="authLoading" @click="doRegister">注册并登录</el-button>
            </div>
          </el-tab-pane>
        </el-tabs>
      </el-dialog>

      <!-- ✅ 修改密码弹窗 -->
      <el-dialog
        v-model="changePwdVisible"
        title="修改密码"
        width="460px"
        :close-on-click-modal="false"
      >
        <el-form :model="changePwdForm" label-width="100px" @submit.prevent>
          <el-form-item label="当前密码">
            <el-input v-model="changePwdForm.current" type="password" show-password autocomplete="current-password" />
          </el-form-item>

          <el-form-item label="新密码">
            <el-input v-model="changePwdForm.new1" type="password" show-password autocomplete="new-password" />
          </el-form-item>

          <el-form-item label="确认新密码">
            <el-input v-model="changePwdForm.new2" type="password" show-password autocomplete="new-password" />
          </el-form-item>
        </el-form>

        <template #footer>
          <div style="display:flex; justify-content:flex-end; gap:8px;">
            <el-button @click="changePwdVisible=false">取消</el-button>
            <el-button type="primary" :loading="changePwdLoading" @click="submitChangePwd">
              确认修改
            </el-button>
          </div>
        </template>
      </el-dialog>

    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { initCsrf } from './api/http'
import { fetchCategories, fetchNovels, recommend } from './api/novels'
import { login, register, logout, getLikes, toggleLike, changePassword } from './api/auth'

const query = ref('')
const selectedCategory = ref('')
const categories = ref([])

const limit = ref(30)
const page = ref(1)
const total = ref(0)

const novels = ref([])
const liked = ref([])
const likedMap = reactive({})

const recommendations = ref([])
const loadingRec = ref(false)

/** 登录状态 */
const currentUser = ref(null)
const authDialogVisible = ref(false)
const authTab = ref('login')
const authLoading = ref(false)

const loginForm = reactive({ username: '', password: '' })
const registerForm = reactive({ username: '', password: '', password2: '' })

/** ✅ 修改密码弹窗状态 */
const changePwdVisible = ref(false)
const changePwdLoading = ref(false)
const changePwdForm = reactive({
  current: '',
  new1: '',
  new2: ''
})

/** 详情弹窗 */
const detailDialogVisible = ref(false)
const detailItem = ref(null)

function openAuth(tab) {
  authTab.value = tab || 'login'
  authDialogVisible.value = true
}

function openDetail(row) {
  detailItem.value = row
  detailDialogVisible.value = true
}

function readNow() {
  if (detailItem.value?.detail_url) window.open(detailItem.value.detail_url, '_blank')
}

function ensureLoggedIn() {
  if (currentUser.value) return true
  ElMessage.warning('您还未登录，请先登录/注册')
  openAuth('login')
  return false
}

/** ✅ 打开修改密码弹窗 */
function openChangePwd() {
  changePwdForm.current = ''
  changePwdForm.new1 = ''
  changePwdForm.new2 = ''
  changePwdVisible.value = true
}

/** ✅ 提交修改密码 */
async function submitChangePwd() {
  if (!ensureLoggedIn()) return

  if (!changePwdForm.current || !changePwdForm.new1 || !changePwdForm.new2) {
    ElMessage.warning('请完整填写')
    return
  }
  if (changePwdForm.new1 !== changePwdForm.new2) {
    ElMessage.warning('两次新密码不一致')
    return
  }
  if (changePwdForm.new1.length < 4) {
    ElMessage.warning('新密码至少 4 位')
    return
  }

  changePwdLoading.value = true
  try {
    await changePassword(changePwdForm.current, changePwdForm.new1, changePwdForm.new2)
    ElMessage.success('密码修改成功')
    changePwdVisible.value = false
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '修改失败')
  } finally {
    changePwdLoading.value = false
  }
}

/** 添加喜欢 */
async function addLike(row) {
  if (likedMap[row.id]) return
  if (!ensureLoggedIn()) return

  try {
    await toggleLike(row.id, true)
    liked.value.push(row)
    likedMap[row.id] = true
    ElMessage.success('已添加到偏好')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '操作失败')
  }
}

/** 取消喜欢 */
async function removeLike(row) {
  if (!ensureLoggedIn()) return

  try {
    await toggleLike(row.id, false)
    liked.value = liked.value.filter(x => x.id !== row.id)
    delete likedMap[row.id]
    ElMessage.success('已取消喜欢')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '取消失败')
  }
}

/** UI 统一切换 */
async function toggleLikeUi(row) {
  if (likedMap[row.id]) {
    await removeLike(row)
  } else {
    await addLike(row)
  }
}

/** tag 关闭 */
async function unlike(row) {
  await removeLike(row)
}

/** 清空偏好（逐个取消，保证 DB 一致） */
async function clearLiked() {
  if (liked.value.length === 0) return

  try {
    await ElMessageBox.confirm(
      `确认清空当前已选择的 ${liked.value.length} 本小说吗？`,
      '清空',
      { type: 'warning', confirmButtonText: '清空', cancelButtonText: '取消' }
    )
  } catch {
    return
  }

  if (!ensureLoggedIn()) return

  const ids = liked.value.map(x => x.id)
  for (const id of ids) {
    try {
      await toggleLike(id, false)
    } catch {
      // ignore
    }
  }

  liked.value = []
  for (const k of Object.keys(likedMap)) delete likedMap[k]
  recommendations.value = []
  ElMessage.success('已清空')
}

async function loadCategories() {
  const res = await fetchCategories()
  categories.value = res.data || []
}

async function loadNovels() {
  const res = await fetchNovels({
    query: query.value,
    category: selectedCategory.value,
    page: page.value,
    page_size: limit.value
  })
  novels.value = res.data || []
  total.value = res.total ?? 0
}

function onSearch() {
  page.value = 1
  loadNovels()
}

function onCategoryChange() {
  page.value = 1
  loadNovels()
}

function reset() {
  query.value = ''
  selectedCategory.value = ''
  page.value = 1
  loadNovels()
}

function onPageChange(p) {
  page.value = p
  loadNovels()
}

function onPageSizeChange(size) {
  limit.value = size
  page.value = 1
  loadNovels()
}

async function recommendNow() {
  if (liked.value.length === 0) return
  loadingRec.value = true
  try {
    // 不传 liked_ids：让后端从 DB likes 获取
    const res = await recommend(10, null)
    recommendations.value = res.data || []
    ElMessage.success('推荐已生成')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '推荐失败：请确认已登录且后端可访问')
  } finally {
    loadingRec.value = false
  }
}

async function doLogin() {
  if (!loginForm.username || !loginForm.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }

  authLoading.value = true
  try {
    const res = await login(loginForm.username, loginForm.password)
    currentUser.value = res.data
    ElMessage.success('登录成功')
    authDialogVisible.value = false

    loginForm.username = ''
    loginForm.password = ''

    await loadLikesFromDb()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '登录失败')
  } finally {
    authLoading.value = false
  }
}

async function doRegister() {
  if (!registerForm.username || !registerForm.password || !registerForm.password2) {
    ElMessage.warning('请完整填写注册信息')
    return
  }
  if (registerForm.password !== registerForm.password2) {
    ElMessage.warning('两次密码不一致')
    return
  }

  authLoading.value = true
  try {
    const res = await register(registerForm.username, registerForm.password, registerForm.password2)
    currentUser.value = res.data
    ElMessage.success('注册成功，已登录')
    authDialogVisible.value = false

    registerForm.username = ''
    registerForm.password = ''
    registerForm.password2 = ''

    await loadLikesFromDb()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '注册失败')
  } finally {
    authLoading.value = false
  }
}

async function doLogout() {
  try {
    await logout()
  } catch {
    // ignore
  }
  currentUser.value = null
  liked.value = []
  for (const k of Object.keys(likedMap)) delete likedMap[k]
  recommendations.value = []
  ElMessage.success('已退出')
}

async function loadLikesFromDb() {
  try {
    const res = await getLikes()
    const items = res.data || []

    liked.value = items
    for (const k of Object.keys(likedMap)) delete likedMap[k]
    for (const n of items) likedMap[n.id] = true
  } catch {
    // 未登录时 401/403，忽略
  }
}

async function init() {
  await initCsrf()
  await loadCategories()
  await loadNovels()
  await loadLikesFromDb()
}
init()
</script>

<style scoped>
.page {
  height: 100vh;
  overflow: hidden;
}

.container {
  height: 100%;
  padding: 16px;
  /* ✅ 更宽：减少留白 */
  max-width: 1500px;
  margin: 0 auto;
  box-sizing: border-box;

  display: flex;
  flex-direction: column;
}

.banner {
  flex: 0 0 auto;
  height: 84px;
  margin-bottom: 14px;
  border-radius: 14px;
  padding: 18px 22px;
  color: #fff;
  background: linear-gradient(135deg, #2a6df4 0%, #00b4a6 100%);
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.12);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.banner__left {
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.banner__right {
  display: flex;
  gap: 10px;
  align-items: center;
}

.user-pill {
  background: rgba(255, 255, 255, 0.18);
  padding: 6px 10px;
  border-radius: 999px;
  font-size: 12px;
}

.banner__title {
  font-size: 24px;
  font-weight: 800;
  letter-spacing: 1px;
  line-height: 1.1;
}

.banner__subtitle {
  margin-top: 6px;
  font-size: 13px;
  opacity: 0.92;
}

.layout-row {
  flex: 1 1 auto;
  min-height: 0;
}

.layout-col {
  height: 100%;
  min-height: 0;
}

.panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel__body {
  flex: 1 1 auto;
  min-height: 0;
}

.panel__body--scroll {
  overflow-y: auto;
  padding-right: 6px;
}

.panel__footer {
  flex: 0 0 auto;
  margin-top: 12px;
}

.panel__footer--pagination :deep(.el-pagination) {
  justify-content: center;
}

.rec-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.rec-card {
  width: 100%;
}

.rec-card__row {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}

.rec-card__cover {
  width: 72px;
  height: 96px;
  border-radius: 8px;
  flex: 0 0 auto;
  display: block;
}

.rec-card__content {
  min-width: 0;
  flex: 1 1 auto;
}

.rec-card__top {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}

.rec-card__title {
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.rec-card__score {
  color: #999;
  flex: 0 0 auto;
}

.rec-card__meta {
  color: #666;
  margin: 4px 0;
}

.rec-card__intro {
  color: #444;
  line-height: 1.4;
  max-height: 4.2em;
  overflow: hidden;
}

.rec-card__reasons {
  color: #2a6df4;
  margin-top: 6px;
  font-size: 12px;
}

.rec-card__actions {
  margin-top: 8px;
}

.detail {
  display: flex;
  gap: 16px;
  align-items: flex-start;
}

.detail__left {
  flex: 0 0 auto;
}

.detail__cover {
  width: 140px;
  height: 190px;
  border-radius: 10px;
  display: block;
}

.detail__cover--empty {
  background: #f2f2f2;
}

.detail__right {
  min-width: 0;
  flex: 1 1 auto;
}

.detail__title {
  font-size: 18px;
  font-weight: 800;
  line-height: 1.2;
}

.detail__meta {
  margin-top: 6px;
  color: #666;
}

.detail__intro-label {
  margin-top: 12px;
  font-weight: 700;
}

.detail__intro {
  margin-top: 6px;
  color: #444;
  line-height: 1.6;
  max-height: 320px;
  overflow-y: auto;
  padding-right: 6px;
  white-space: pre-wrap;
}
</style>
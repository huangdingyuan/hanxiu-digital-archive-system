<script setup>
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const navs = [
  { path: '/', label: '首页' },
  { path: '/archives', label: '档案浏览' },
  { path: '/visualization', label: '可视化看板' },
  { path: '/media', label: '多媒体预览' },
  { path: '/qa', label: '智能问答' }
]

const displayName = computed(
  () => (auth.user && (auth.user.real_name || auth.user.username)) || '用户'
)

function handleCommand(cmd) {
  if (cmd === 'logout') {
    auth.logout()
    ElMessage.success('已退出登录')
    router.push('/login')
  } else if (cmd === 'admin') {
    router.push('/admin/dashboard')
  }
}
</script>

<template>
  <div class="portal">
    <header class="portal-header">
      <div class="header-inner">
        <div class="logo" @click="router.push('/')">
          <span class="logo-mark">绣</span>
          <div class="logo-text">
            <strong>汉绣工序数字档案与可视化展示平台</strong>
            <small>HAN EMBROIDERY DIGITAL ARCHIVE</small>
          </div>
        </div>
        <nav class="nav">
          <router-link
            v-for="n in navs"
            :key="n.path"
            :to="n.path"
            class="nav-link"
            :class="{ active: route.path === n.path }"
          >
            {{ n.label }}
          </router-link>
        </nav>
        <el-dropdown @command="handleCommand">
          <span class="user-entry">
            <el-icon><UserFilled /></el-icon>
            {{ displayName }}
            <el-icon><ArrowDown /></el-icon>
          </span>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item v-if="auth.isAdmin" command="admin">管理后台</el-dropdown-item>
              <el-dropdown-item divided command="logout">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </header>
    <main class="portal-main">
      <router-view v-slot="{ Component }">
        <transition name="page-fade" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
    <footer class="portal-footer">汉绣工序数字档案与可视化展示平台 · 传统工艺数字传承 · 毕业设计作品</footer>
  </div>
</template>

<style scoped>
.portal {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.portal-header {
  background: linear-gradient(90deg, #3f4944 0%, #4a554f 50%, #56625a 100%);
  color: #f5efe1;
  position: sticky;
  top: 0;
  z-index: 100;
  box-shadow: 0 2px 6px rgba(63, 73, 68, 0.18);
  border-bottom: 1px solid rgba(201, 173, 111, 0.25);
}

.header-inner {
  max-width: 1280px;
  margin: 0 auto;
  padding: 0 24px;
  height: 64px;
  display: flex;
  align-items: center;
  gap: 32px;
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  flex-shrink: 0;
}

.logo-mark {
  width: 38px;
  height: 38px;
  border-radius: 2px;
  background: #2f3834;
  color: #c9ad6f;
  font-size: 20px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: 'Noto Serif SC', serif;
  box-shadow: inset 0 0 0 1px rgba(201, 173, 111, 0.55);
}

.logo-text strong {
  display: block;
  font-size: 14px;
  letter-spacing: 1px;
  white-space: nowrap;
}

.logo-text small {
  color: rgba(245, 239, 225, 0.55);
  font-size: 10px;
  letter-spacing: 3px;
}

.nav {
  display: flex;
  gap: 2px;
  flex: 1;
}

.nav-link {
  color: rgba(245, 239, 225, 0.75);
  padding: 8px 16px;
  border-radius: 4px;
  font-size: 14px;
  transition: color .2s var(--hx-ease), background-color .2s var(--hx-ease);
  white-space: nowrap;
  letter-spacing: 1px;
}

.nav-link:hover {
  color: #c9ad6f;
  background: rgba(201, 173, 111, 0.10);
}

.nav-link.active {
  color: #c9ad6f;
  background: rgba(201, 173, 111, 0.15);
  font-weight: 500;
  box-shadow: inset 0 -2px 0 #b59454;
}

.user-entry {
  color: rgba(245, 239, 225, 0.9);
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  outline: none;
  white-space: nowrap;
}

.portal-main {
  flex: 1;
}

.portal-footer {
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #8a8a82;
  font-size: 12px;
  letter-spacing: 2px;
  background: #ede5d1;
  border-top: 1px solid var(--hx-line);
  position: relative;
}

/* 页脚顶部古铜金细线，收束页面 */
.portal-footer::before {
  content: '';
  position: absolute;
  top: -1px;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--hx-line-gold) 50%, transparent);
}

/* —— 响应式：窄屏优先保证导航可用，不换行挤压 —— */
@media (max-width: 1080px) {
  .header-inner { gap: 20px; }
  .logo-text small { display: none; }
}

@media (max-width: 920px) {
  .header-inner { padding: 0 16px; }
  .logo-text { display: none; }
  .nav {
    overflow-x: auto;
    scrollbar-width: none;
    -ms-overflow-style: none;
  }
  .nav::-webkit-scrollbar { display: none; }
}

@media (max-width: 640px) {
  .header-inner { height: 56px; gap: 8px; }
  .logo-mark { width: 32px; height: 32px; font-size: 17px; }
  .nav {
    /* 可横向滑动，右侧渐隐提示还有内容 */
    mask-image: linear-gradient(90deg, #000 86%, transparent 100%);
    -webkit-mask-image: linear-gradient(90deg, #000 86%, transparent 100%);
  }
  .nav-link { padding: 6px 8px; font-size: 12.5px; letter-spacing: .5px; }
  .user-entry { font-size: 12.5px; padding: 4px 6px; white-space: nowrap; }
  .portal-footer { font-size: 11px; letter-spacing: 1px; }
}

</style>

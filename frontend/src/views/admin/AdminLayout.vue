<script setup>
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../../stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const menus = [
  { path: '/admin/dashboard', label: '数据看板', icon: 'Odometer', roles: ['admin', 'editor'] },
  { path: '/admin/processes', label: '工序档案', icon: 'Notebook', roles: ['admin', 'editor'] },
  { path: '/admin/needles', label: '针法档案', icon: 'Collection', roles: ['admin', 'editor'] },
  { path: '/admin/patterns', label: '纹样档案', icon: 'Picture', roles: ['admin', 'editor'] },
  { path: '/admin/inheritors', label: '传承人档案', icon: 'User', roles: ['admin', 'editor'] },
  { path: '/admin/media', label: '多媒体资源', icon: 'VideoCamera', roles: ['admin', 'editor'] },
  { path: '/admin/specs', label: '著录规范', icon: 'Document', roles: ['admin'] },
  { path: '/admin/settings', label: '系统设置', icon: 'Setting', roles: ['admin'] }
]

const visibleMenus = computed(() =>
  menus.filter((m) => !m.roles || m.roles.includes(auth.user && auth.user.role))
)

const activeMenu = computed(() => route.path)
const displayName = computed(
  () => (auth.user && (auth.user.real_name || auth.user.username)) || '管理员'
)

function logout() {
  auth.logout()
  ElMessage.success('已退出登录')
  router.push('/login')
}
</script>

<template>
  <div class="admin-layout">
    <aside class="admin-aside">
      <div class="admin-logo" @click="router.push('/')">
        <span class="logo-mark">绣</span>
        <div class="logo-text">
          <strong>汉绣数字档案</strong>
          <small>管理后台</small>
        </div>
      </div>
      <el-menu :default-active="activeMenu" router class="admin-menu">
        <el-menu-item v-for="m in visibleMenus" :key="m.path" :index="m.path">
          <el-icon><component :is="m.icon" /></el-icon>
          <span>{{ m.label }}</span>
        </el-menu-item>
      </el-menu>
    </aside>

    <div class="admin-body">
      <header class="admin-header">
        <div class="header-left">{{ route.meta.title || '管理后台' }}</div>
        <div class="header-right">
          <el-button text @click="router.push('/')">
            <el-icon style="margin-right: 4px"><Back /></el-icon>返回门户
          </el-button>
          <el-divider direction="vertical" />
          <span class="admin-user">
            <el-icon><UserFilled /></el-icon>
            {{ displayName }}
          </span>
          <el-button text type="danger" @click="logout">退出登录</el-button>
        </div>
      </header>
      <main class="admin-main">
        <router-view v-slot="{ Component }">
          <transition name="page-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </main>
    </div>
  </div>
</template>

<style scoped>
/* 右固定操作列：按钮单行横排，不换行堆叠 */
:global(.el-table .el-table-fixed-column--right .cell) {
  white-space: nowrap;
}

.admin-layout {
  height: 100vh;
  display: flex;
  overflow: hidden;
}

.admin-aside {
  width: 220px;
  flex-shrink: 0;
  background: linear-gradient(180deg, #3f4944 0%, #333c38 60%, #2b3330 100%);
  display: flex;
  flex-direction: column;
  border-right: 1px solid rgba(201, 173, 111, 0.22);
}

.admin-logo {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 18px 16px;
  cursor: pointer;
  border-bottom: 1px solid rgba(201, 173, 111, 0.16);
}

.logo-mark {
  width: 38px;
  height: 38px;
  border-radius: 6px;
  background: rgba(181, 148, 84, 0.16);
  color: #c9ad6f;
  font-size: 20px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: inset 0 0 0 1px rgba(201, 173, 111, 0.5);
  font-family: 'Noto Serif SC', serif;
}

.logo-text strong {
  display: block;
  color: #f0ece1;
  font-size: 15px;
  letter-spacing: 1px;
}

.logo-text small {
  color: rgba(201, 173, 111, 0.7);
  font-size: 11px;
  letter-spacing: 3px;
}

.admin-menu {
  flex: 1;
  border-right: none;
  padding: 8px 0;
  --el-menu-bg-color: transparent;
  --el-menu-text-color: rgba(232, 229, 220, 0.72);
  --el-menu-active-color: #c9ad6f;
  --el-menu-hover-bg-color: rgba(201, 173, 111, 0.10);
  --el-menu-hover-text-color: #f0ece1;
}

.admin-menu :deep(.el-menu-item) {
  height: 46px;
  margin: 2px 8px;
  border-radius: 6px;
  transition: background-color .2s var(--hx-ease), color .2s var(--hx-ease);
}

.admin-menu :deep(.el-menu-item.is-active) {
  background: rgba(200, 162, 83, 0.16);
  box-shadow: inset 2px 0 0 #b59454;
  font-weight: 500;
}

.admin-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.admin-header {
  height: 56px;
  background: var(--hx-bg-paper);
  border-bottom: 1px solid var(--hx-line-soft);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  flex-shrink: 0;
  box-shadow: 0 1px 0 rgba(63, 73, 68, 0.04);
}

.header-left {
  font-size: 16px;
  font-weight: 600;
  color: var(--hx-text);
  letter-spacing: 1px;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.admin-user {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--hx-text-2);
  font-size: 14px;
}

.admin-main {
  flex: 1;
  overflow-y: auto;
  background: var(--hx-bg);
  padding: 20px;
}
</style>

import { createRouter, createWebHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import PortalLayout from '../layout/PortalLayout.vue'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/Login.vue'),
    meta: { title: '登录' }
  },
  {
    path: '/',
    component: PortalLayout,
    children: [
      { path: '', name: 'Home', component: () => import('../views/portal/Home.vue'), meta: { title: '首页' } },
      { path: 'archives', name: 'Archives', component: () => import('../views/portal/Archives.vue'), meta: { title: '档案浏览' } },
      { path: 'visualization', name: 'Visualization', component: () => import('../views/portal/Visualization.vue'), meta: { title: '可视化看板' } },
      { path: 'media', name: 'MediaPreview', component: () => import('../views/portal/MediaPreview.vue'), meta: { title: '多媒体预览' } },
      { path: 'qa', name: 'QA', component: () => import('../views/portal/QA.vue'), meta: { title: '智能问答' } }
    ]
  },
  {
    path: '/admin',
    component: () => import('../views/admin/AdminLayout.vue'),
    redirect: '/admin/dashboard',
    children: [
      { path: 'dashboard', component: () => import('../views/admin/Dashboard.vue'), meta: { title: '数据看板', roles: ['admin', 'editor'] } },
      { path: 'processes', component: () => import('../views/admin/ProcessManage.vue'), meta: { title: '工序档案', roles: ['admin', 'editor'] } },
      { path: 'needles', component: () => import('../views/admin/NeedleManage.vue'), meta: { title: '针法档案', roles: ['admin', 'editor'] } },
      { path: 'patterns', component: () => import('../views/admin/PatternManage.vue'), meta: { title: '纹样档案', roles: ['admin', 'editor'] } },
      { path: 'inheritors', component: () => import('../views/admin/InheritorManage.vue'), meta: { title: '传承人档案', roles: ['admin', 'editor'] } },
      { path: 'media', component: () => import('../views/admin/MediaManage.vue'), meta: { title: '多媒体资源', roles: ['admin', 'editor'] } },
      { path: 'specs', component: () => import('../views/admin/SpecManage.vue'), meta: { title: '著录规范', roles: ['admin'] } },
      { path: 'settings', component: () => import('../views/admin/SystemSettings.vue'), meta: { title: '系统设置', roles: ['admin'] } }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to) => {
  const token = localStorage.getItem('hanxiu_token')
  if (!token && to.path !== '/login') {
    return { path: '/login', query: to.path === '/' ? {} : { redirect: to.fullPath } }
  }
  if (token && to.path === '/login') {
    return { path: '/' }
  }
  // 角色校验：仅前端拦截用于隐藏入口，真正的权限仍由后端接口控制
  const roles = to.meta.roles
  if (roles) {
    let user = null
    try {
      user = JSON.parse(localStorage.getItem('hanxiu_user') || 'null')
    } catch (e) {
      user = null
    }
    if (!user || !roles.includes(user.role)) {
      ElMessage.warning('无权限访问该页面')
      return { path: '/' }
    }
  }
  document.title = to.meta.title
    ? `${to.meta.title} - 汉绣工序数字档案与可视化展示平台`
    : '汉绣工序数字档案与可视化展示平台'
})

export default router

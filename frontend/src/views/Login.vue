<script setup>
import { reactive, ref, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const formRef = ref()
const loading = ref(false)
const form = reactive({ username: '', password: '' })

// 登录页背景图（系统设置可上传覆盖）
const bgImage = ref('')
const bgEnabled = ref(false)
const showAccounts = ref(false)

onMounted(async () => {
  try {
    const res = await fetch('/api/system/public-config').then(r => r.json())
    if (res && res.code === 0 && res.data) {
      bgEnabled.value = (res.data.login_bg_enabled || '0') === '1'
      bgImage.value = res.data.login_bg_image || ''
    }
  } catch (e) {
    // 忽略
  }
})

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }]
}

// 测试账号（答辩演示用，点击一键填入）
const TEST_ACCOUNTS = [
  { role: '管理员', desc: '全部权限 · 含删除与用户管理', username: 'admin', password: 'admin123' },
  { role: '著录员', desc: '档案著录 · 无删除权限', username: 'editor', password: 'editor123' },
  { role: '访客', desc: '只读浏览 · 门户功能', username: 'viewer', password: 'viewer123' }
]

function fillAccount(acc) {
  form.username = acc.username
  form.password = acc.password
  showAccounts.value = false
}

async function handleLogin() {
  await formRef.value.validate()
  loading.value = true
  try {
    await auth.login(form.username, form.password)
    ElMessage.success('登录成功')
    router.push(route.query.redirect || '/')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page"
       :class="{ 'has-bg': bgEnabled && bgImage }"
       :style="bgEnabled && bgImage ? { backgroundImage: `url(/uploads/${bgImage})` } : {}">
    <div class="login-card">
      <!-- 卡片顶部细线 + 印章 -->
      <div class="card-deco-top">
        <span class="deco-line"></span>
        <span class="deco-seal">汉</span>
        <span class="deco-line"></span>
      </div>

      <div class="login-head">
        <div class="login-logo">绣</div>
        <h1>汉绣工序数字档案与可视化展示平台</h1>
        <p>荆楚汉韵 · 针黹传薪</p>
      </div>

      <el-form ref="formRef" :model="form" :rules="rules" size="large" @keyup.enter="handleLogin">
        <el-form-item prop="username">
          <el-input v-model="form.username" placeholder="用户名" :prefix-icon="User" />
        </el-form-item>
        <el-form-item prop="password">
          <el-input v-model="form.password" type="password" show-password placeholder="密码" :prefix-icon="Lock" />
        </el-form-item>
        <el-form-item>
          <el-button class="login-btn" type="primary" size="large" :loading="loading" @click="handleLogin">
            登 录
          </el-button>
        </el-form-item>
      </el-form>

      <div class="login-tip" @click="showAccounts = !showAccounts">
        演示账号{{ showAccounts ? ' · 点击收起' : ' · 点击展开' }}
      </div>

      <div v-show="showAccounts" class="test-accounts">
        <div v-for="acc in TEST_ACCOUNTS" :key="acc.username" class="ta-item" @click="fillAccount(acc)">
          <span class="ta-role">{{ acc.role }}</span>
          <span class="ta-user">{{ acc.username }} / {{ acc.password }}</span>
          <span class="ta-desc">{{ acc.desc }}</span>
        </div>
      </div>

      <div class="card-deco-bottom">
        <span class="deco-line"></span>
        <span class="deco-dot">◆</span>
        <span class="deco-line"></span>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* —— 宣纸纹理背景图 + 米黄调蒙版，保持低对比纸感 —— */
.login-page {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  position: relative;
  overflow: hidden;
  padding: 40px 24px;
  background:
    radial-gradient(ellipse at top left,    rgba(74, 85, 79, 0.05) 0%, transparent 55%),
    radial-gradient(ellipse at bottom right, rgba(74, 85, 79, 0.04) 0%, transparent 60%),
    linear-gradient(180deg, rgba(248, 242, 228, 0.50) 0%, rgba(245, 239, 225, 0.30) 40%, rgba(237, 229, 209, 0.50) 100%),
    url('../assets/login-bg.jpg') center / cover no-repeat;
}

/* 背景图模式下叠一层米白墨绿蒙版，保证纸感不丢 */
.login-page.has-bg::before {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(135deg,
    rgba(63, 73, 68, 0.55) 0%,
    rgba(74, 85, 79, 0.45) 50%,
    rgba(90, 100, 92, 0.50) 100%);
  z-index: 0;
}

/* —— 登录卡片 —— */
.login-card {
  position: relative;
  z-index: 1;
  width: 420px;
  max-width: 100%;
  background: #fffdf7;
  border-radius: 6px;
  padding: 32px 40px 26px;
  border: 1px solid #dcd3c0;
  box-shadow:
    0 2px 0 rgba(181, 148, 84, 0.35),   /* 极浅古铜金边底部阴影 */
    0 18px 40px rgba(63, 73, 68, 0.12);
}

/* —— 卡片顶部 / 底部 细线装饰 —— */
.card-deco-top,
.card-deco-bottom {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 22px;
}
.card-deco-bottom {
  margin-top: 20px;
  margin-bottom: 0;
}
.deco-line {
  flex: 1;
  height: 1px;
  background: linear-gradient(90deg, transparent, #c9ad6f 50%, transparent);
}
.deco-seal {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #3f4944;          /* 暗墨绿 */
  color: #c9ad6f;               /* 浅古铜 */
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 0;
  border-radius: 2px;
  box-shadow: inset 0 0 0 1px rgba(201, 173, 111, 0.6);
  font-family: 'Noto Serif SC', 'Source Han Serif SC', serif;
}
.deco-dot {
  color: #b59454;
  font-size: 10px;
}

/* —— 头部 标题区 —— */
.login-head {
  text-align: center;
  margin-bottom: 24px;
}
.login-logo {
  width: 52px;
  height: 52px;
  margin: 0 auto 16px;
  border-radius: 2px;
  background: #3f4944;          /* 暗墨绿 */
  color: #c9ad6f;               /* 浅古铜 */
  font-size: 28px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: 'Noto Serif SC', 'Source Han Serif SC', serif;
  box-shadow: inset 0 0 0 1px rgba(201, 173, 111, 0.5);
  letter-spacing: 0;
}
.login-head h1 {
  font-size: 18px;
  color: #2c2c2c;               /* 炭灰 */
  margin: 0 0 6px;
  letter-spacing: 3px;
  font-family: 'Noto Serif SC', 'Source Han Serif SC', serif;
}
.login-head p {
  font-size: 12px;
  color: #8a8a82;               /* 弱炭灰 */
  margin: 0;
  letter-spacing: 6px;
}

/* —— 登录按钮 —— */
.login-btn {
  width: 100%;
  letter-spacing: 8px;
  background: #3f4944;
  border-color: #3f4944;
  color: #f5efe1;
  border-radius: 4px;
  font-weight: 500;
}
.login-btn:hover {
  background: #4a554f;
  border-color: #4a554f;
  color: #fff;
}

/* —— 印章式提示条（可点击展开演示账号） —— */
.login-tip {
  text-align: center;
  font-size: 12px;
  color: #b59454;               /* 古铜金 */
  background: rgba(181, 148, 84, 0.06);
  border: 1px solid rgba(181, 148, 84, 0.35);
  border-radius: 2px;
  padding: 8px;
  letter-spacing: 2px;
  cursor: pointer;
  transition: background 0.2s;
  user-select: none;
}
.login-tip:hover {
  background: rgba(181, 148, 84, 0.12);
}

/* —— 测试账号快捷填充区（默认折叠） —— */
.test-accounts {
  margin-top: 10px;
  padding: 4px 0 2px;
}
.ta-item {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 2px;
  cursor: pointer;
  transition: background 0.2s;
}
.ta-item:hover {
  background: rgba(181, 148, 84, 0.08);
}
.ta-item:hover .ta-user {
  color: #b59454;
}
.ta-role {
  font-size: 12px;
  font-weight: 600;
  color: #3f4944;               /* 暗墨绿 */
  flex-shrink: 0;
  width: 48px;
}
.ta-user {
  font-size: 12px;
  color: #5a5a54;
  font-family: Consolas, monospace;
  transition: color 0.2s;
  white-space: nowrap;
}
.ta-desc {
  font-size: 11px;
  color: #8a8a82;
  margin-left: auto;
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>

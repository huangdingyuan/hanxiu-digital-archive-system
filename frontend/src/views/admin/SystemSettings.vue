<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../api'

// ===== 用户管理 =====
const userLoading = ref(false)
const users = ref([])
const userDialogVisible = ref(false)
const userSaving = ref(false)
const userFormRef = ref()
const userForm = reactive({ id: null, username: '', password: '', real_name: '', role: 'viewer' })

const roleOptions = [
  { label: '管理员', value: 'admin' },
  { label: '著录员', value: 'editor' },
  { label: '访客', value: 'viewer' }
]
const roleTag = { admin: 'danger', editor: 'warning', viewer: 'info' }

const userRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }]
}

async function loadUsers() {
  userLoading.value = true
  try {
    const res = await request.get('/users')
    const d = res.data
    users.value = Array.isArray(d) ? d : (d && d.items) || []
  } finally {
    userLoading.value = false
  }
}

function openUserCreate() {
  Object.assign(userForm, { id: null, username: '', password: '', real_name: '', role: 'viewer' })
  userDialogVisible.value = true
}

function openUserEdit(row) {
  Object.assign(userForm, {
    id: row.id,
    username: row.username,
    password: '',
    real_name: row.real_name || '',
    role: row.role || 'viewer'
  })
  userDialogVisible.value = true
}

async function saveUser() {
  await userFormRef.value.validate()
  userSaving.value = true
  try {
    if (userForm.id) {
      const payload = { username: userForm.username, real_name: userForm.real_name, role: userForm.role }
      if (userForm.password) payload.password = userForm.password
      await request.put(`/users/${userForm.id}`, payload)
    } else {
      await request.post('/users', {
        username: userForm.username,
        password: userForm.password,
        real_name: userForm.real_name,
        role: userForm.role
      })
    }
    ElMessage.success('保存成功')
    userDialogVisible.value = false
    loadUsers()
  } finally {
    userSaving.value = false
  }
}

async function removeUser(row) {
  await ElMessageBox.confirm(`确认删除用户「${row.username}」？`, '删除确认', { type: 'warning' })
  await request.delete(`/users/${row.id}`)
  ElMessage.success('删除成功')
  loadUsers()
}

// ===== 操作日志 =====
const logLoading = ref(false)
const logs = ref([])
const logTotal = ref(0)
const logQuery = reactive({ page: 1, page_size: 10 })

async function loadLogs() {
  logLoading.value = true
  try {
    const res = await request.get('/system/logs', {
      params: { page: logQuery.page, page_size: logQuery.page_size }
    })
    const d = res.data || {}
    logs.value = (Array.isArray(d) ? d : d.items) || []
    logTotal.value = d.total || logs.value.length
  } finally {
    logLoading.value = false
  }
}

// ===== 统计报表导出 =====
const exporting = ref(false)

function parseFilename(disposition) {
  if (!disposition) return ''
  const star = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (star) {
    try {
      return decodeURIComponent(star[1])
    } catch {
      return ''
    }
  }
  const plain = disposition.match(/filename="?([^";]+)"?/i)
  return plain ? plain[1] : ''
}

async function exportReport() {
  exporting.value = true
  try {
    const token = localStorage.getItem('hanxiu_token')
    const resp = await fetch('/api/stats/export', {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    })
    if (!resp.ok) {
      let msg = `导出失败（HTTP ${resp.status}）`
      try {
        const j = await resp.json()
        msg = j.message || j.detail || msg
      } catch {
        // 非 JSON 响应，保留默认提示
      }
      throw new Error(msg)
    }
    const blob = await resp.blob()
    const now = new Date()
    const pad = (n) => String(n).padStart(2, '0')
    const fallback = `档案统计报表_${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}.xlsx`
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = parseFilename(resp.headers.get('Content-Disposition')) || fallback
    a.click()
    URL.revokeObjectURL(url)
    ElMessage.success('导出成功')
  } catch (e) {
    ElMessage.error((e && e.message) || '导出失败')
  } finally {
    exporting.value = false
  }
}

function fmtRole(role) {
  const found = roleOptions.find((r) => r.value === role)
  return found ? found.label : role || '-'
}

onMounted(() => {
  loadUsers()
  loadLogs()
})
</script>

<template>
  <div class="settings-page">
    <div class="panel">
      <div class="panel-head">
        <h3>用户管理</h3>
        <div>
          <el-button :loading="exporting" @click="exportReport">
            <el-icon style="margin-right: 4px"><Download /></el-icon>导出统计报表
          </el-button>
          <el-button type="primary" @click="openUserCreate">
            <el-icon style="margin-right: 4px"><Plus /></el-icon>新增用户
          </el-button>
        </div>
      </div>
      <el-table :data="users" v-loading="userLoading" border stripe>
        <el-table-column prop="id" label="ID" width="70" align="center" />
        <el-table-column prop="username" label="用户名" min-width="120" />
        <el-table-column prop="real_name" label="姓名" min-width="110">
          <template #default="{ row }">{{ row.real_name || '-' }}</template>
        </el-table-column>
        <el-table-column label="角色" width="110" align="center">
          <template #default="{ row }">
            <el-tag :type="roleTag[row.role] || 'info'" size="small">{{ fmtRole(row.role) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button size="small" text type="primary" @click="openUserEdit(row)">编辑</el-button>
            <el-button size="small" text type="danger" @click="removeUser(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div class="panel">
      <div class="panel-head">
        <h3>操作日志</h3>
      </div>
      <el-table :data="logs" v-loading="logLoading" border stripe>
        <el-table-column prop="id" label="ID" width="80" align="center" />
        <el-table-column label="用户" width="130">
          <template #default="{ row }">{{ row.username || row.user_name || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="180">
          <template #default="{ row }">{{ row.action || row.operation || '-' }}</template>
        </el-table-column>
        <el-table-column label="详情" min-width="240">
          <template #default="{ row }">{{ row.detail || row.description || '-' }}</template>
        </el-table-column>
        <el-table-column label="时间" width="180">
          <template #default="{ row }">{{ row.created_at || row.time || '-' }}</template>
        </el-table-column>
      </el-table>
      <el-pagination
        class="pager"
        background
        layout="total, sizes, prev, pager, next"
        :total="logTotal"
        :current-page="logQuery.page"
        :page-size="logQuery.page_size"
        :page-sizes="[10, 20, 50]"
        @current-change="(p) => { logQuery.page = p; loadLogs() }"
        @size-change="(s) => { logQuery.page_size = s; logQuery.page = 1; loadLogs() }"
      />
    </div>

    <el-dialog v-model="userDialogVisible" :title="userForm.id ? '编辑用户' : '新增用户'" width="460px">
      <el-form ref="userFormRef" :model="userForm" :rules="userRules" label-width="80px">
        <el-form-item label="用户名" prop="username">
          <el-input v-model="userForm.username" :disabled="!!userForm.id" placeholder="登录用户名" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="userForm.password" type="password" show-password :placeholder="userForm.id ? '留空则不修改密码' : '登录密码'" />
        </el-form-item>
        <el-form-item label="姓名">
          <el-input v-model="userForm.real_name" placeholder="真实姓名（可选）" />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="userForm.role" style="width: 100%">
            <el-option v-for="r in roleOptions" :key="r.value" :label="r.label" :value="r.value" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="userDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="userSaving" @click="saveUser">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.panel {
  background: #fff;
  border-radius: 10px;
  padding: 18px 20px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  margin-bottom: 16px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.panel-head h3 {
  margin: 0;
  color: #2c2c2c;
}

.pager {
  margin-top: 14px;
  justify-content: flex-end;
}
</style>

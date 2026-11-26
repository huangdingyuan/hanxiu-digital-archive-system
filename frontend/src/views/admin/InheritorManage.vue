<script setup>
import { ref, reactive, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 10, keyword: '' })

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref()
const form = reactive({
  id: null,
  code: '',
  name: '',
  gender: '',
  lineage: '',
  title: '',
  bio: '',
  photo_url: ''
})

// ===== 照片上传 =====
const photoUploading = ref(false)
const photoUploadAction = '/api/system/upload-photo'

function getUploadHeaders() {
  const token = localStorage.getItem('hanxiu_token')
  return token ? { Authorization: `Bearer ${token}` } : {}
}

function photoFullUrl() {
  const u = form.photo_url
  if (!u) return ''
  return u.startsWith('http') ? u : u
}

function handlePhotoUploadSuccess(response) {
  if (response && response.code === 0 && response.data) {
    form.photo_url = response.data.url  // 直接存 /uploads/xxx.jpg
    ElMessage.success('照片上传成功')
  } else {
    ElMessage.error(response?.message || '上传失败')
  }
}

function handlePhotoUploadError(err) {
  ElMessage.error('上传失败：' + (err?.response?.data?.message || err?.message || '未知错误'))
}

function removePhoto() {
  form.photo_url = ''
}

const rules = {
  code: [{ required: true, message: '请输入编号', trigger: 'blur' }],
  name: [{ required: true, message: '请输入姓名', trigger: 'blur' }]
}

async function load() {
  loading.value = true
  try {
    const params = { page: query.page, page_size: query.page_size }
    if (query.keyword) params.keyword = query.keyword
    const res = await request.get('/inheritors', { params })
    items.value = (res.data && res.data.items) || []
    total.value = (res.data && res.data.total) || 0
  } finally {
    loading.value = false
  }
}

function search() {
  query.page = 1
  load()
}

function openCreate() {
  Object.assign(form, { id: null, code: '', name: '', gender: '', lineage: '', title: '', bio: '', photo_url: '' })
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    code: row.code,
    name: row.name,
    gender: row.gender != null ? String(row.gender) : '',
    lineage: row.lineage || '',
    title: row.title || '',
    bio: row.bio || '',
    photo_url: row.photo_url || ''
  })
  dialogVisible.value = true
}

async function save() {
  await formRef.value.validate()
  saving.value = true
  try {
    const payload = { ...form }
    delete payload.id
    if (form.id) await request.put(`/inheritors/${form.id}`, payload)
    else await request.post('/inheritors', payload)
    ElMessage.success('保存成功')
    dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除传承人「${row.name}」？`, '删除确认', { type: 'warning' })
  await request.delete(`/inheritors/${row.id}`)
  ElMessage.success('删除成功')
  load()
}

onMounted(load)
</script>

<template>
  <div class="manage-page">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="姓名/编号/流派" clearable style="width: 220px" @keyup.enter="search" @clear="search" />
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="query.keyword = ''; search()">重置</el-button>
      <div class="toolbar-right">
        <el-button type="primary" @click="openCreate">
          <el-icon style="margin-right: 4px"><Plus /></el-icon>新建传承人
        </el-button>
      </div>
    </div>

    <div class="table-wrap">
      <el-table :data="items" v-loading="loading" border stripe height="100%">
      <el-table-column label="照片" width="90" align="center">
        <template #default="{ row }">
          <el-image
            v-if="row.photo_url"
            :src="row.photo_url.startsWith('http') ? row.photo_url : row.photo_url"
            :preview-src-list="[row.photo_url.startsWith('http') ? row.photo_url : row.photo_url]"
            preview-teleported
            fit="cover"
            style="width: 56px; height: 56px; border-radius: 50%; border: 1px solid var(--hx-line-soft)"
          />
          <span v-else class="muted">无图</span>
        </template>
      </el-table-column>
      <el-table-column prop="code" label="编号" width="110" />
      <el-table-column prop="name" label="姓名" width="110" />
      <el-table-column prop="gender" label="性别" width="70" align="center">
        <template #default="{ row }">
          {{ row.gender === 1 ? '男' : row.gender === 0 ? '女' : (row.gender || '-') }}
        </template>
      </el-table-column>
      <el-table-column prop="lineage" label="流派师承" min-width="150" show-overflow-tooltip />
      <el-table-column prop="title" label="称号" min-width="150" show-overflow-tooltip />
      <el-table-column prop="bio" label="简介" min-width="240" show-overflow-tooltip />
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button size="small" text type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button size="small" text type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
      </el-table>
    </div>

    <el-pagination
      class="pager"
      background
      layout="total, prev, pager, next, sizes"
      :total="total"
      :current-page="query.page"
      :page-size="query.page_size"
      :page-sizes="[10, 20, 50]"
      @current-change="(p) => { query.page = p; load() }"
      @size-change="(s) => { query.page_size = s; query.page = 1; load() }"
    />

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑传承人档案' : '新建传承人档案'" width="560px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="编号" prop="code">
              <el-input v-model="form.code" placeholder="如 CHR-01" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="姓名" prop="name">
              <el-input v-model="form.name" placeholder="传承人姓名" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="性别">
              <el-select v-model="form.gender" clearable placeholder="性别" style="width: 100%">
                <el-option label="男" value="男" />
                <el-option label="女" value="女" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="称号">
              <el-input v-model="form.title" placeholder="如：省级代表性传承人" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="流派师承">
          <el-input v-model="form.lineage" placeholder="师承脉络 / 所属流派" />
        </el-form-item>
        <el-form-item label="照片">
          <div class="photo-upload-wrap">
            <!-- 已有照片：显示预览 + 重传/删除 -->
            <div v-if="form.photo_url" class="photo-preview">
              <el-image
                :src="form.photo_url"
                :preview-src-list="[form.photo_url]"
                preview-teleported
                fit="cover"
                class="photo-img"
              />
              <div class="photo-actions">
                <el-upload
                  :action="photoUploadAction"
                  :headers="getUploadHeaders()"
                  name="file"
                  :data="{ prefix: 'inheritor' }"
                  :show-file-list="false"
                  accept=".jpg,.jpeg,.png,.webp,.gif"
                  :disabled="photoUploading"
                  @success="handlePhotoUploadSuccess"
                  @error="handlePhotoUploadError"
                >
                  <el-button size="small" :loading="photoUploading">重新上传</el-button>
                </el-upload>
                <el-button size="small" text type="danger" @click="removePhoto">移除</el-button>
              </div>
            </div>
            <!-- 无照片：显示上传占位 -->
            <el-upload
              v-else
              :action="photoUploadAction"
              :headers="getUploadHeaders()"
              name="file"
              :data="{ prefix: 'inheritor' }"
              :show-file-list="false"
              accept=".jpg,.jpeg,.png,.webp,.gif"
              :disabled="photoUploading"
              class="photo-uploader"
              @success="handlePhotoUploadSuccess"
              @error="handlePhotoUploadError"
            >
              <div class="photo-placeholder">
                <el-icon class="photo-icon"><Plus /></el-icon>
                <span>点击上传传承人照片</span>
              </div>
            </el-upload>
            <el-input v-model="form.photo_url" placeholder="或手动填写图片地址 /uploads/xxx.jpg" size="small" style="margin-top: 8px" />
            <div class="photo-tip">支持 JPG/PNG/WebP/GIF，最大 5MB</div>
          </div>
        </el-form-item>
        <el-form-item label="简介">
          <el-input v-model="form.bio" type="textarea" :rows="4" placeholder="从艺经历、代表作品等" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  gap: 10px;
  align-items: center;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.toolbar-right {
  margin-left: auto;
}

.pager {
  margin-top: 14px;
  justify-content: flex-end;
  flex-shrink: 0;
}

/* 视口高度固定布局：表格区弹性填充并内部滚动，分页器固定在底部，
   翻页/末页行数变化时表格高度不再改变，分页器不跳动 */
.manage-page {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 88px); /* 顶部头部 56px + 主区上下内边距 32px */
}

.table-wrap {
  flex: 1;
  min-height: 0;
}

/* —— 照片上传区（与纹样图例上传布局一致） —— */
.photo-upload-wrap {
  width: 100%;
}

.photo-uploader :deep(.el-upload) {
  width: 100%;
}

.photo-placeholder {
  width: 100%;
  padding: 18px 0;
  border: 1px dashed var(--hx-gold);
  border-radius: 4px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
  color: var(--hx-text-3);
  transition: all 0.2s;
  background: var(--hx-bg-paper);
}
.photo-placeholder:hover {
  border-color: var(--hx-gold);
  color: var(--hx-gold);
}
.photo-icon {
  font-size: 22px;
  color: var(--hx-gold);
}
.photo-placeholder span {
  font-size: 13px;
}

.photo-preview {
  display: flex;
  align-items: center;
  gap: 10px;
}
.photo-img {
  width: 64px;
  height: 64px;
  border-radius: 4px;
  border: 1px solid var(--hx-line);
  background: var(--hx-bg-paper);
}
.photo-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.photo-tip {
  margin-top: 6px;
  font-size: 12px;
  color: var(--hx-text-3);
}
</style>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 10, keyword: '', era: '' })

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref()
const form = reactive({
  id: null,
  code: '',
  name: '',
  motif: '',
  era: '',
  size_spec: '',
  color_scheme: '',
  image_url: '',
  status: 0
})
const eraOptions = ref([])

// 纹样图例本地上传（复用通用图片上传接口，魔数校验 + 5MB 限制）
const imgUploadAction = '/api/system/upload-photo'

function getUploadHeaders() {
  const token = localStorage.getItem('hanxiu_token')
  return token ? { Authorization: `Bearer ${token}` } : {}
}

function handleImgUploadSuccess(response) {
  if (response && response.code === 0 && response.data) {
    form.image_url = response.data.url  // 直接存 /uploads/xxx.jpg
    ElMessage.success('图例上传成功')
  } else {
    ElMessage.error(response?.message || '上传失败')
  }
}

function handleImgUploadError(err) {
  ElMessage.error('上传失败：' + (err?.response?.data?.message || err?.message || '未知错误'))
}

const statusText = { 0: '草稿', 1: '待校验', 2: '已校验' }
const statusTag = { 0: 'info', 1: 'warning', 2: 'success' }
const statusOptions = [
  { label: '草稿', value: 0 },
  { label: '待校验', value: 1 },
  { label: '已校验', value: 2 }
]

const rules = {
  code: [{ required: true, message: '请输入纹样编号', trigger: 'blur' }],
  name: [{ required: true, message: '请输入纹样名称', trigger: 'blur' }]
}

async function load() {
  loading.value = true
  try {
    const params = { page: query.page, page_size: query.page_size }
    if (query.keyword) params.keyword = query.keyword
    if (query.era) params.era = query.era
    const res = await request.get('/patterns', { params })
    items.value = (res.data && res.data.items) || []
    total.value = (res.data && res.data.total) || 0
  } finally {
    loading.value = false
  }
}

async function loadEras() {
  try {
    const res = await request.get('/patterns/eras')
    const arr = res.data || []
    eraOptions.value = arr.map((t) => (typeof t === 'string' ? t : t.era || t.name || String(t.value ?? t)))
  } catch (e) {
    eraOptions.value = []
  }
}

function search() {
  query.page = 1
  load()
}

function openCreate() {
  Object.assign(form, { id: null, code: '', name: '', motif: '', era: '', size_spec: '', color_scheme: '', image_url: '', status: 0 })
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    code: row.code,
    name: row.name,
    motif: row.motif || '',
    era: row.era || '',
    size_spec: row.size_spec || '',
    color_scheme: row.color_scheme || '',
    image_url: row.image_url || '',
    status: row.status ?? 0
  })
  dialogVisible.value = true
}

async function save() {
  await formRef.value.validate()
  saving.value = true
  try {
    const payload = { ...form }
    delete payload.id
    if (form.id) await request.put(`/patterns/${form.id}`, payload)
    else await request.post('/patterns', payload)
    ElMessage.success('保存成功')
    dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除纹样「${row.name}」？`, '删除确认', { type: 'warning' })
  await request.delete(`/patterns/${row.id}`)
  ElMessage.success('删除成功')
  load()
}

onMounted(() => {
  load()
  loadEras()
})
</script>

<template>
  <div class="manage-page">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="纹样名称/编号/母题" clearable style="width: 220px" @keyup.enter="search" @clear="search" />
      <el-select v-model="query.era" placeholder="年代" clearable filterable allow-create style="width: 150px" @change="search">
        <el-option v-for="e in eraOptions" :key="e" :label="e" :value="e" />
      </el-select>
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="query.keyword = ''; query.era = ''; search()">重置</el-button>
      <div class="toolbar-right">
        <el-button type="primary" @click="openCreate">
          <el-icon style="margin-right: 4px"><Plus /></el-icon>新建纹样
        </el-button>
      </div>
    </div>

    <div class="table-wrap">
      <el-table :data="items" v-loading="loading" border stripe height="100%">
      <el-table-column label="图例" width="90" align="center">
        <template #default="{ row }">
          <el-image
            v-if="row.image_url"
            :src="row.image_url"
            :preview-src-list="[row.image_url]"
            preview-teleported
            fit="cover"
            style="width: 56px; height: 56px; border-radius: 4px"
          />
          <span v-else class="muted">无图</span>
        </template>
      </el-table-column>
      <el-table-column prop="code" label="编号" width="110" />
      <el-table-column prop="name" label="纹样名称" min-width="130" />
      <el-table-column prop="motif" label="题材母题" min-width="120" />
      <el-table-column prop="era" label="年代" width="110" />
      <el-table-column prop="size_spec" label="尺寸规格" min-width="150" show-overflow-tooltip />
      <el-table-column prop="color_scheme" label="配色方案" min-width="130" show-overflow-tooltip />
      <el-table-column label="著录状态" width="90" align="center">
        <template #default="{ row }">
          <el-tag :type="statusTag[row.status] || 'info'" size="small">{{ statusText[row.status] || '未知' }}</el-tag>
        </template>
      </el-table-column>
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

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑纹样档案' : '新建纹样档案'" width="560px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="编号" prop="code">
              <el-input v-model="form.code" placeholder="如 WY-001" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="名称" prop="name">
              <el-input v-model="form.name" placeholder="纹样名称" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="题材母题">
              <el-input v-model="form.motif" placeholder="如：龙凤、花卉" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="年代">
              <el-select v-model="form.era" filterable allow-create default-first-option clearable placeholder="年代" style="width: 100%">
                <el-option v-for="e in eraOptions" :key="e" :label="e" :value="e" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="尺寸规格">
              <el-input v-model="form.size_spec" placeholder="如：120cm × 80cm" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="著录状态">
              <el-select v-model="form.status" style="width: 100%">
                <el-option v-for="s in statusOptions" :key="s.value" :label="s.label" :value="s.value" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="配色方案">
          <el-input v-model="form.color_scheme" placeholder="如：朱红底配金线" />
        </el-form-item>
        <el-form-item label="纹样图例">
          <div class="img-uploader-wrap">
            <div v-if="form.image_url" class="img-preview-row">
              <el-image
                :src="form.image_url"
                fit="cover"
                class="img-thumb"
                :preview-src-list="[form.image_url]"
                preview-teleported
              />
              <el-upload
                :action="imgUploadAction"
                :headers="getUploadHeaders()"
                name="file"
                :data="{ prefix: 'pattern' }"
                :show-file-list="false"
                accept=".jpg,.jpeg,.png,.webp,.gif"
                @success="handleImgUploadSuccess"
                @error="handleImgUploadError"
              >
                <el-button size="small">重新上传</el-button>
              </el-upload>
              <el-button size="small" text type="danger" @click="form.image_url = ''">移除</el-button>
            </div>
            <el-upload
              v-else
              :action="imgUploadAction"
              :headers="getUploadHeaders()"
              name="file"
              :data="{ prefix: 'pattern' }"
              :show-file-list="false"
              accept=".jpg,.jpeg,.png,.webp,.gif"
              class="img-uploader"
              @success="handleImgUploadSuccess"
              @error="handleImgUploadError"
            >
              <div class="img-placeholder">
                <el-icon class="img-icon"><Plus /></el-icon>
                <span>点击上传纹样图例</span>
              </div>
            </el-upload>
            <el-input v-model="form.image_url" placeholder="或手动填写图片地址 /uploads/xxx.jpg" size="small" style="margin-top: 8px" />
            <div class="img-tip">支持 JPG/PNG/WebP/GIF，最大 5MB</div>
          </div>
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
/* 纹样图例上传 */
.img-uploader-wrap {
  width: 100%;
}

.img-uploader :deep(.el-upload) {
  width: 100%;
}

.img-placeholder {
  width: 100%;
  padding: 18px 0;
  border: 1px dashed #c9ad6f;
  border-radius: 4px;
  background: #faf6ea;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  color: #8a8a82;
  font-size: 13px;
  transition: border-color 0.2s;
  cursor: pointer;
}

.img-placeholder:hover {
  border-color: #b59454;
  color: #6d6d64;
}

.img-icon {
  font-size: 22px;
  color: #b59454;
}

.img-preview-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.img-thumb {
  width: 64px;
  height: 64px;
  border-radius: 4px;
  border: 1px solid #dcd3c0;
}

.img-tip {
  margin-top: 6px;
  font-size: 12px;
  color: #a09a8a;
}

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
</style>

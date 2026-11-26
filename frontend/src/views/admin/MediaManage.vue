<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 10, media_type: '', process_id: '' })

const uploadVisible = ref(false)
const uploading = ref(false)
const uploadRef = ref()
const uploadForm = reactive({ title: '', media_type: 'video', process_id: '', tags: '' })
const fileList = ref([])
const processOptions = ref([])

const previewVisible = ref(false)
const previewItem = ref(null)

const typeText = { video: '视频', image: '图像', audio: '音频', oral: '口述' }
const typeTag = { video: 'danger', image: 'success', audio: 'warning', oral: 'info' }
const typeOptions = ['video', 'image', 'audio', 'oral']

const statusText = { 0: '待校验', 2: '已校验' }
const statusTag = { 0: 'warning', 2: 'success' }

async function load() {
  loading.value = true
  try {
    const params = { page: query.page, page_size: query.page_size }
    if (query.media_type) params.media_type = query.media_type
    if (query.process_id) params.process_id = query.process_id
    const res = await request.get('/media', { params })
    items.value = (res.data && res.data.items) || []
    total.value = (res.data && res.data.total) || 0
  } finally {
    loading.value = false
  }
}

async function loadProcesses() {
  try {
    const res = await request.get('/processes', { params: { page: 1, page_size: 1000 } })
    processOptions.value = ((res.data && res.data.items) || []).map((p) => ({ value: p.id, label: `${p.code} ${p.name}` }))
  } catch (e) {
    processOptions.value = []
  }
}

function search() {
  query.page = 1
  load()
}

function openUpload() {
  Object.assign(uploadForm, { title: '', media_type: 'video', process_id: '', tags: '' })
  fileList.value = []
  uploadVisible.value = true
}

function onFileChange(file) {
  fileList.value = file ? [file] : []
  if (file && !uploadForm.title) {
    uploadForm.title = file.name.replace(/\.[^.]+$/, '')
  }
}

async function doUpload() {
  if (!fileList.value.length) {
    ElMessage.warning('请先选择要上传的文件')
    return
  }
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', fileList.value[0].raw)
    fd.append('title', uploadForm.title || fileList.value[0].name)
    fd.append('media_type', uploadForm.media_type)
    if (uploadForm.process_id) fd.append('process_id', uploadForm.process_id)
    if (uploadForm.tags) fd.append('tags', uploadForm.tags)
    await request.post('/media/upload', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    ElMessage.success('上传成功')
    uploadVisible.value = false
    load()
  } finally {
    uploading.value = false
  }
}

async function verify(row) {
  await ElMessageBox.confirm(`确认将「${row.title}」标记为已校验？`, '校验确认', { type: 'warning' })
  await request.patch(`/media/${row.id}`, { status: 2 })
  ElMessage.success('已标记为已校验')
  load()
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除多媒体资源「${row.title}」？删除后不可恢复。`, '删除确认', { type: 'warning' })
  await request.delete(`/media/${row.id}`)
  ElMessage.success('删除成功')
  load()
}

function openPreview(row) {
  previewItem.value = row
  previewVisible.value = true
}

function streamUrl(item) {
  return `/api/media/${item.id}/stream?token=${encodeURIComponent(localStorage.getItem('hanxiu_token') || '')}`
}

function fmtSize(v) {
  if (v === null || v === undefined || v === '' || Number(v) === 0) return '-'
  const n = Number(v)
  if (isNaN(n)) return String(v)
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB'
  return (n / 1024 / 1024).toFixed(2) + ' MB'
}

function fmtDuration(v) {
  if (v === null || v === undefined || v === '' || Number(v) === 0) return '-'
  const s = Number(v)
  if (isNaN(s)) return String(v)
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)   // 与播放器一致向下取整
  return `${m}:${String(sec).padStart(2, '0')}`
}

onMounted(() => {
  load()
  loadProcesses()
})
</script>

<template>
  <div class="manage-page">
    <div class="toolbar">
      <el-select v-model="query.media_type" placeholder="资源类型" clearable style="width: 130px" @change="search">
        <el-option v-for="t in typeOptions" :key="t" :label="typeText[t]" :value="t" />
      </el-select>
      <el-select v-model="query.process_id" placeholder="关联工序" clearable filterable style="width: 200px" @change="search">
        <el-option v-for="p in processOptions" :key="p.value" :label="p.label" :value="p.value" />
      </el-select>
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="query.media_type = ''; query.process_id = ''; search()">重置</el-button>
      <div class="toolbar-right">
        <el-button type="primary" @click="openUpload">
          <el-icon style="margin-right: 4px"><Upload /></el-icon>上传资源
        </el-button>
      </div>
    </div>

    <div class="table-wrap">
      <el-table :data="items" v-loading="loading" border stripe height="100%">
      <el-table-column prop="code" label="编号" width="110" />
      <el-table-column prop="title" label="标题" min-width="150" show-overflow-tooltip />
      <el-table-column label="类型" width="80" align="center">
        <template #default="{ row }">
          <el-tag :type="typeTag[row.media_type] || 'info'" size="small">{{ typeText[row.media_type] || row.media_type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="filename" label="文件名" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">{{ row.filename || '-' }}</template>
      </el-table-column>
      <el-table-column label="大小" width="90" align="center">
        <template #default="{ row }">{{ row.filesize > 0 ? fmtSize(row.filesize) : '-' }}</template>
      </el-table-column>
      <el-table-column label="时长" width="70" align="center">
        <template #default="{ row }">{{ row.duration > 0 ? fmtDuration(row.duration) : '-' }}</template>
      </el-table-column>
      <el-table-column prop="resolution" label="分辨率" width="110" class-name="res-cell">
        <template #default="{ row }">{{ row.resolution || '-' }}</template>
      </el-table-column>
      <el-table-column prop="process_name" label="关联工序" min-width="120" />
      <el-table-column label="状态" width="90" align="center">
        <template #default="{ row }">
          <el-tag :type="statusTag[row.status] || 'info'" size="small">{{ statusText[row.status] || row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="240" fixed="right" align="center">
        <template #default="{ row }">
          <div class="ops">
            <el-button size="small" text type="primary" @click="openPreview(row)">预览</el-button>
            <el-button v-if="row.status !== 2" size="small" text type="success" @click="verify(row)">校验通过</el-button>
            <el-button size="small" text type="danger" @click="remove(row)">删除</el-button>
          </div>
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

    <el-dialog v-model="uploadVisible" title="上传多媒体资源" width="520px">
      <el-form label-width="90px">
        <el-form-item label="资源文件">
          <el-upload
            ref="uploadRef"
            drag
            :auto-upload="false"
            :show-file-list="false"
            :on-change="onFileChange"
            style="width: 100%"
          >
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">拖拽文件到此处，或<em>点击选择文件</em></div>
          </el-upload>
          <div v-if="fileList.length" class="upload-file">
            已选择：{{ fileList[0].name }}
          </div>
        </el-form-item>
        <el-form-item label="标题">
          <el-input v-model="uploadForm.title" placeholder="资源标题" />
        </el-form-item>
        <el-form-item label="资源类型">
          <el-select v-model="uploadForm.media_type" style="width: 100%">
            <el-option v-for="t in typeOptions" :key="t" :label="typeText[t]" :value="t" />
          </el-select>
        </el-form-item>
        <el-form-item label="关联工序">
          <el-select v-model="uploadForm.process_id" clearable filterable placeholder="选择关联工序（可选）" style="width: 100%">
            <el-option v-for="p in processOptions" :key="p.value" :label="p.label" :value="p.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="标签">
          <el-input v-model="uploadForm.tags" placeholder="多个标签用英文逗号分隔（可选）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadVisible = false">取消</el-button>
        <el-button type="primary" :loading="uploading" @click="doUpload">上传</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="previewVisible" :title="previewItem ? previewItem.title : '资源预览'" width="640px">
      <template v-if="previewItem">
        <div class="preview-wrap">
          <video v-if="previewItem.media_type === 'video'" :key="'v' + previewItem.id" :src="streamUrl(previewItem)" controls class="preview-player" />
          <img v-else-if="previewItem.media_type === 'image'" :key="'i' + previewItem.id" :src="streamUrl(previewItem)" class="preview-img" />
          <audio v-else-if="previewItem.media_type === 'audio'" :key="'a' + previewItem.id" :src="streamUrl(previewItem)" controls style="width: 100%" />
          <div v-else class="preview-oral">{{ previewItem.oral_text || '暂无口述文本' }}</div>
        </div>
        <el-descriptions :column="2" border size="small" style="margin-top: 14px">
          <el-descriptions-item label="编号">{{ previewItem.code || '-' }}</el-descriptions-item>
          <el-descriptions-item label="关联工序">{{ previewItem.process_name || '未关联' }}</el-descriptions-item>
          <el-descriptions-item label="记录设备">{{ previewItem.device || '-' }}</el-descriptions-item>
          <el-descriptions-item label="拍摄日期">{{ previewItem.shot_date || '-' }}</el-descriptions-item>
          <el-descriptions-item label="时长">{{ fmtDuration(previewItem.duration) }}</el-descriptions-item>
          <el-descriptions-item label="分辨率">{{ previewItem.resolution || '-' }}</el-descriptions-item>
        </el-descriptions>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
/* 操作列按钮 flex 横排，避免换行或被截断成省略号 */
.ops {
  display: flex;
  align-items: center;
  justify-content: center;
}

.ops .el-button {
  margin-left: 0;
  padding: 5px 6px;
}

.ops .el-button + .el-button {
  margin-left: 4px;
}

/* 分辨率列不换行，避免 6000×4000 之类的数值折行错位 */
:deep(.res-cell .cell) {
  white-space: nowrap;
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

.upload-file {
  margin-top: 8px;
  color: #555;
  font-size: 13px;
}

.preview-wrap {
  background: #1a120e;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 200px;
  overflow: hidden;
}

.preview-player,
.preview-img {
  max-width: 100%;
  max-height: 360px;
}

.preview-oral {
  background: #fff;
  padding: 20px;
  width: 100%;
  line-height: 2;
  color: #444;
  white-space: pre-wrap;
}
</style>

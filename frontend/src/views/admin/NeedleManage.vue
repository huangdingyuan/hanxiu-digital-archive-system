<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 10, keyword: '', type: '' })

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref()
const form = reactive({
  id: null,
  code: '',
  name: '',
  type: '',
  stitch_desc: '',
  difficulty: '',
  status: 0,
  pattern_ids: []
})
const patternOptions = ref([])
const typeOptions = ref([])

const statusText = { 0: '草稿', 1: '待校验', 2: '已校验' }
const statusTag = { 0: 'info', 1: 'warning', 2: 'success' }
const statusOptions = [
  { label: '草稿', value: 0 },
  { label: '待校验', value: 1 },
  { label: '已校验', value: 2 }
]

const rules = {
  code: [{ required: true, message: '请输入针法编号', trigger: 'blur' }],
  name: [{ required: true, message: '请输入针法名称', trigger: 'blur' }]
}

async function load() {
  loading.value = true
  try {
    const params = { page: query.page, page_size: query.page_size }
    if (query.keyword) params.keyword = query.keyword
    if (query.type) params.type = query.type
    const res = await request.get('/needles', { params })
    items.value = (res.data && res.data.items) || []
    total.value = (res.data && res.data.total) || 0
  } finally {
    loading.value = false
  }
}

async function loadOptions() {
  try {
    const [tp, pt] = await Promise.all([
      request.get('/needles/types'),
      request.get('/patterns', { params: { page: 1, page_size: 1000 } })
    ])
    const tArr = tp.data || []
    typeOptions.value = tArr.map((t) => (typeof t === 'string' ? t : t.name || t.type || String(t.value ?? t)))
    patternOptions.value = ((pt.data && pt.data.items) || []).map((p) => ({ value: p.id, label: p.name }))
  } catch (e) {
    typeOptions.value = []
    patternOptions.value = []
  }
}

function search() {
  query.page = 1
  load()
}

function openCreate() {
  Object.assign(form, { id: null, code: '', name: '', type: '', stitch_desc: '', difficulty: '', status: 0, pattern_ids: [] })
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    code: row.code,
    name: row.name,
    type: row.type || '',
    stitch_desc: row.stitch_desc || '',
    difficulty: row.difficulty ?? '',
    status: row.status ?? 0,
    pattern_ids: (row.pattern_ids || []).map(Number)
  })
  dialogVisible.value = true
}

async function save() {
  await formRef.value.validate()
  saving.value = true
  try {
    const payload = {
      code: form.code,
      name: form.name,
      type: form.type,
      stitch_desc: form.stitch_desc,
      difficulty: form.difficulty,
      status: form.status,
      pattern_ids: form.pattern_ids
    }
    if (form.id) await request.put(`/needles/${form.id}`, payload)
    else await request.post('/needles', payload)
    ElMessage.success('保存成功')
    dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除针法「${row.name}」？`, '删除确认', { type: 'warning' })
  await request.delete(`/needles/${row.id}`)
  ElMessage.success('删除成功')
  // 末页唯一一行被删除后当前页会超出总页数：回退一页，避免出现空表格
  if (items.value.length === 1 && query.page > 1) query.page -= 1
  load()
}

onMounted(() => {
  load()
  loadOptions()
})
</script>

<template>
  <div class="manage-page">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="针法名称/编号" clearable style="width: 200px" @keyup.enter="search" @clear="search" />
      <el-select v-model="query.type" placeholder="针法类型" clearable style="width: 150px" @change="search">
        <el-option v-for="t in typeOptions" :key="t" :label="t" :value="t" />
      </el-select>
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="query.keyword = ''; query.type = ''; search()">重置</el-button>
      <div class="toolbar-right">
        <el-button type="primary" @click="openCreate">
          <el-icon style="margin-right: 4px"><Plus /></el-icon>新建针法
        </el-button>
      </div>
    </div>

    <div class="table-wrap">
      <el-table :data="items" v-loading="loading" border stripe height="100%">
      <el-table-column prop="code" label="编号" width="110" />
      <el-table-column prop="name" label="针法名称" min-width="130" />
      <el-table-column prop="type" label="类型" width="110" />
      <el-table-column prop="difficulty" label="难度" width="80" align="center" />
      <el-table-column prop="stitch_desc" label="针法说明" min-width="220" show-overflow-tooltip />
      <el-table-column label="关联纹样" min-width="160">
        <template #default="{ row }">
          <el-tag v-for="n in (row.pattern_names || []).slice(0, 3)" :key="n" size="small" effect="plain" style="margin-right: 4px">{{ n }}</el-tag>
          <el-tooltip
            v-if="(row.pattern_names || []).length > 3"
            effect="dark"
            placement="top"
            :content="(row.pattern_names || []).slice(3).join('、')"
          >
            <span class="more-tip">+{{ row.pattern_names.length - 3 }}</span>
          </el-tooltip>
        </template>
      </el-table-column>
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

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑针法档案' : '新建针法档案'" width="560px">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="编号" prop="code">
              <el-input v-model="form.code" placeholder="如 ZF-01" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="名称" prop="name">
              <el-input v-model="form.name" placeholder="针法名称" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="类型">
              <el-select v-model="form.type" filterable allow-create default-first-option clearable placeholder="针法类型" style="width: 100%">
                <el-option v-for="t in typeOptions" :key="t" :label="t" :value="t" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="难度">
              <el-input v-model="form.difficulty" placeholder="如：中等 / ★★★" />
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
        <el-form-item label="关联纹样">
          <el-select v-model="form.pattern_ids" multiple filterable placeholder="选择关联纹样" style="width: 100%">
            <el-option v-for="p in patternOptions" :key="p.value" :label="p.label" :value="p.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="针法说明">
          <el-input v-model="form.stitch_desc" type="textarea" :rows="4" placeholder="针法运针方式、效果特点等著录内容" />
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
/* 关联纹样 +N 省略标记：悬停显示全部 */
.more-tip {
  cursor: help;
  color: #8a8a82;
  font-size: 12px;
}

.more-tip:hover {
  color: #b59454;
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

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const query = reactive({ page: 1, page_size: 10, keyword: '', category: '', status: '' })

const dialogVisible = ref(false)
const saving = ref(false)
const formRef = ref()
const form = reactive({
  id: null,
  code: '',
  name: '',
  category: '',
  branch: '',
  seq_order: 1,
  est_hours: 1,
  description: '',
  tools_materials: '',
  operation_points: '',
  notes: '',
  status: 0,
  recorder_id: null,
  needle_ids: []
})
const needleOptions = ref([])
const recorderOptions = ref([])

const statusText = { 0: '草稿', 1: '待校验', 2: '已校验' }
const statusTag = { 0: 'info', 1: 'warning', 2: 'success' }
const statusOptions = [
  { label: '草稿', value: 0 },
  { label: '待校验', value: 1 },
  { label: '已校验', value: 2 }
]

const categoryOptions = computed(() => [...new Set(items.value.map((i) => i.category).filter(Boolean))])
const branchOptions = computed(() => [...new Set(['通用', '服饰', '人物', '双面绣', ...items.value.map((i) => i.branch).filter(Boolean)])])

const rules = {
  code: [{ required: true, message: '请输入工序编号', trigger: 'blur' }],
  name: [{ required: true, message: '请输入工序名称', trigger: 'blur' }]
}

async function load() {
  loading.value = true
  try {
    const params = { page: query.page, page_size: query.page_size }
    if (query.keyword) params.keyword = query.keyword
    if (query.category) params.category = query.category
    if (query.status !== '') params.status = query.status
    const res = await request.get('/processes', { params })
    items.value = (res.data && res.data.items) || []
    total.value = (res.data && res.data.total) || 0
  } finally {
    loading.value = false
  }
}

async function loadNeedles() {
  try {
    const res = await request.get('/needles', { params: { page: 1, page_size: 1000 } })
    needleOptions.value = ((res.data && res.data.items) || []).map((n) => ({ value: n.id, label: n.name }))
  } catch (e) {
    needleOptions.value = []
  }
}

// 著录人选项：来自传承人档案
async function loadRecorders() {
  try {
    const res = await request.get('/inheritors', { params: { page: 1, page_size: 1000 } })
    recorderOptions.value = ((res.data && res.data.items) || []).map((i) => ({ value: i.id, label: i.name }))
  } catch (e) {
    recorderOptions.value = []
  }
}

function search() {
  query.page = 1
  load()
}

function reset() {
  query.keyword = ''
  query.category = ''
  query.status = ''
  search()
}

function openCreate() {
  Object.assign(form, {
    id: null,
    code: '',
    name: '',
    category: '',
    branch: '',
    seq_order: items.value.length + 1,
    est_hours: 1,
    description: '',
    tools_materials: '',
    operation_points: '',
    notes: '',
    status: 0,
    recorder_id: null,
    needle_ids: []
  })
  dialogVisible.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    code: row.code,
    name: row.name,
    category: row.category || '',
    branch: row.branch || '',
    seq_order: row.seq_order ?? 1,
    est_hours: row.est_hours ?? 1,
    description: row.description || '',
    tools_materials: row.tools_materials || '',
    operation_points: row.operation_points || '',
    notes: row.notes || '',
    status: row.status ?? 0,
    recorder_id: row.recorder_id ?? null,
    needle_ids: (row.needle_ids || []).map(Number)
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
      category: form.category,
      branch: form.branch,
      seq_order: form.seq_order,
      est_hours: form.est_hours,
      description: form.description,
      tools_materials: form.tools_materials,
      operation_points: form.operation_points,
      notes: form.notes,
      status: form.status,
      recorder_id: form.recorder_id,
      needle_ids: form.needle_ids
    }
    if (form.id) await request.put(`/processes/${form.id}`, payload)
    else await request.post('/processes', payload)
    ElMessage.success('保存成功')
    dialogVisible.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确认删除工序「${row.name}」？删除后不可恢复。`, '删除确认', { type: 'warning' })
  await request.delete(`/processes/${row.id}`)
  ElMessage.success('删除成功')
  load()
}

async function exportCsv() {
  const res = await request.get('/processes/export', { params: { format: 'csv' }, responseType: 'blob' })
  const url = window.URL.createObjectURL(new Blob([res]))
  const a = document.createElement('a')
  a.href = url
  a.download = '汉绣工序档案.csv'
  a.click()
  window.URL.revokeObjectURL(url)
  ElMessage.success('导出成功')
}

onMounted(() => {
  load()
  loadNeedles()
  loadRecorders()
})
</script>

<template>
  <div class="manage-page">
    <div class="toolbar">
      <el-input v-model="query.keyword" placeholder="工序名称/编号" clearable style="width: 200px" @keyup.enter="search" @clear="search" />
      <el-select v-model="query.category" placeholder="分类" clearable style="width: 130px" @change="search">
        <el-option v-for="c in categoryOptions" :key="c" :label="c" :value="c" />
      </el-select>
      <el-select v-model="query.status" placeholder="著录状态" clearable style="width: 130px" @change="search">
        <el-option v-for="s in statusOptions" :key="s.value" :label="s.label" :value="s.value" />
      </el-select>
      <el-button type="primary" @click="search">查询</el-button>
      <el-button @click="reset">重置</el-button>
      <div class="toolbar-right">
        <el-button type="success" plain @click="exportCsv">
          <el-icon style="margin-right: 4px"><Download /></el-icon>导出 CSV
        </el-button>
        <el-button type="primary" @click="openCreate">
          <el-icon style="margin-right: 4px"><Plus /></el-icon>新建工序
        </el-button>
      </div>
    </div>

    <div class="table-wrap">
      <el-table :data="items" v-loading="loading" border stripe height="100%">
      <el-table-column prop="code" label="编号" width="110" />
      <el-table-column prop="name" label="工序名称" min-width="130" />
      <el-table-column prop="category" label="分类" width="90" />
      <el-table-column prop="branch" label="分支" width="90" />
      <el-table-column prop="seq_display" label="顺序" width="80" align="center" />
      <el-table-column prop="est_hours" label="工时(h)" width="85" align="center" />
      <el-table-column label="关联针法" min-width="160">
        <template #default="{ row }">
          <el-tag v-for="n in (row.needle_names || []).slice(0, 3)" :key="n" size="small" effect="plain" style="margin-right: 4px">{{ n }}</el-tag>
          <el-tooltip
            v-if="(row.needle_names || []).length > 3"
            effect="dark"
            placement="top"
            :content="(row.needle_names || []).slice(3).join('、')"
          >
            <span class="more-tip">+{{ row.needle_names.length - 3 }}</span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column prop="recorder_name" label="著录人" width="100" />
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

    <el-dialog v-model="dialogVisible" :title="form.id ? '编辑工序档案' : '新建工序档案'" width="680px" top="5vh">
      <el-form ref="formRef" :model="form" :rules="rules" label-width="90px">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="编号" prop="code">
              <el-input v-model="form.code" placeholder="如 GX-01" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="名称" prop="name">
              <el-input v-model="form.name" placeholder="工序名称" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="分类">
              <el-select v-model="form.category" filterable allow-create default-first-option clearable placeholder="分类">
                <el-option v-for="c in categoryOptions" :key="c" :label="c" :value="c" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="分支">
              <el-select v-model="form.branch" filterable allow-create default-first-option clearable placeholder="工艺分支">
                <el-option v-for="b in branchOptions" :key="b" :label="b" :value="b" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="流程顺序">
              <el-input-number v-model="form.seq_order" :min="1" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="预计工时">
              <el-input-number v-model="form.est_hours" :min="0" :precision="1" style="width: 100%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="著录状态">
              <el-select v-model="form.status" style="width: 100%">
                <el-option v-for="s in statusOptions" :key="s.value" :label="s.label" :value="s.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="著录人">
              <el-select v-model="form.recorder_id" filterable clearable placeholder="选择著录人" style="width: 100%">
                <el-option v-for="r in recorderOptions" :key="r.value" :label="r.label" :value="r.value" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="关联针法">
          <el-select v-model="form.needle_ids" multiple filterable placeholder="选择关联针法" style="width: 100%">
            <el-option v-for="n in needleOptions" :key="n.value" :label="n.label" :value="n.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="著录描述">
          <el-input v-model="form.description" type="textarea" :rows="3" placeholder="工序概述、工艺细节等著录内容" />
        </el-form-item>
        <el-form-item label="工具与材料">
          <el-input v-model="form.tools_materials" type="textarea" :rows="2" placeholder="绷架、绣针、丝线、底料等使用工具与材料" />
        </el-form-item>
        <el-form-item label="操作要领">
          <el-input v-model="form.operation_points" type="textarea" :rows="2" placeholder="关键操作步骤、针法与技法要领" />
        </el-form-item>
        <el-form-item label="注意事项">
          <el-input v-model="form.notes" type="textarea" :rows="2" placeholder="质量风险、易错点与防护注意事项" />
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
/* 关联针法 +N 省略标记：悬停显示全部 */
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
  display: flex;
  gap: 10px;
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

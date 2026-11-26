<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import request from '../../api'

const route = useRoute()

const activeTab = ref(['process', 'needle', 'pattern', 'inheritor'].includes(route.query.tab) ? route.query.tab : 'process')
const loading = ref(false)

const processKeyword = ref('')
const needleKeyword = ref('')
const patternKeyword = ref('')
const inheritorKeyword = ref('')

const processList = ref([])
const needleList = ref([])
const patternList = ref([])
const inheritorList = ref([])

// 服务端分页状态
const processPage = ref({ page: 1, pageSize: 10, total: 0 })
const needlePage = ref({ page: 1, pageSize: 10, total: 0 })
const patternPage = ref({ page: 1, pageSize: 12, total: 0 })
const inheritorPage = ref({ page: 1, pageSize: 10, total: 0 })

const statusText = { 0: '草稿', 1: '待校验', 2: '已校验' }
const statusTag = { 0: 'info', 1: 'warning', 2: 'success' }

async function loadProcesses() {
  const res = await request.get('/processes', {
    params: { page: processPage.value.page, page_size: processPage.value.pageSize, keyword: processKeyword.value.trim() || undefined }
  })
  processList.value = (res.data && res.data.items) || []
  processPage.value.total = (res.data && res.data.total) || 0
}

async function loadNeedles() {
  const res = await request.get('/needles', {
    params: { page: needlePage.value.page, page_size: needlePage.value.pageSize, keyword: needleKeyword.value.trim() || undefined }
  })
  needleList.value = (res.data && res.data.items) || []
  needlePage.value.total = (res.data && res.data.total) || 0
}

async function loadPatterns() {
  const res = await request.get('/patterns', {
    params: { page: patternPage.value.page, page_size: patternPage.value.pageSize, keyword: patternKeyword.value.trim() || undefined }
  })
  patternList.value = (res.data && res.data.items) || []
  patternPage.value.total = (res.data && res.data.total) || 0
}

async function loadInheritors() {
  const res = await request.get('/inheritors', {
    params: { page: inheritorPage.value.page, page_size: inheritorPage.value.pageSize, keyword: inheritorKeyword.value.trim() || undefined }
  })
  inheritorList.value = (res.data && res.data.items) || []
  inheritorPage.value.total = (res.data && res.data.total) || 0
}

// 搜索回到第一页
function searchProcesses() { processPage.value.page = 1; loadProcesses() }
function searchNeedles() { needlePage.value.page = 1; loadNeedles() }
function searchPatterns() { patternPage.value.page = 1; loadPatterns() }
function searchInheritors() { inheritorPage.value.page = 1; loadInheritors() }

async function reloadCurrent() {
  loading.value = true
  try {
    if (activeTab.value === 'process') await loadProcesses()
    else if (activeTab.value === 'needle') await loadNeedles()
    else if (activeTab.value === 'pattern') await loadPatterns()
    else await loadInheritors()
  } finally {
    loading.value = false
  }
}

function onTabChange() {
  processKeyword.value = ''
  needleKeyword.value = ''
  patternKeyword.value = ''
  inheritorKeyword.value = ''
  reloadCurrent()
}

onMounted(reloadCurrent)
</script>

<template>
  <div class="archives-page">
    <div class="page-card">
      <el-tabs v-model="activeTab" @tab-change="onTabChange">
        <el-tab-pane label="工序档案" name="process">
          <div class="filter-bar">
            <el-input
              v-model="processKeyword"
              placeholder="按工序名称/编号搜索"
              clearable
              style="width: 260px"
              @keyup.enter="searchProcesses"
              @clear="searchProcesses"
            >
              <template #append>
                <el-button @click="searchProcesses">搜索</el-button>
              </template>
            </el-input>
          </div>
          <el-table :data="processList" v-loading="loading" border stripe>
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="expand-body">
                  <p class="expand-desc">{{ row.description || '暂无著录描述' }}</p>
                  <p class="expand-desc"><strong>工具与材料：</strong>{{ row.tools_materials || '暂无' }}</p>
                  <p class="expand-desc"><strong>操作要领：</strong>{{ row.operation_points || '暂无' }}</p>
                  <p class="expand-desc"><strong>注意事项：</strong>{{ row.notes || '暂无' }}</p>
                  <div class="expand-needles">
                    <span class="expand-label">关联针法：</span>
                    <el-tag v-for="n in row.needle_names || []" :key="n" size="small" effect="plain" class="needle-tag">{{ n }}</el-tag>
                    <span v-if="!(row.needle_names || []).length" class="muted">暂无</span>
                  </div>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="code" label="编号" width="120" />
            <el-table-column prop="name" label="工序名称" min-width="140" />
            <el-table-column prop="category" label="分类" width="100" />
            <el-table-column prop="branch" label="分支" width="100" />
            <el-table-column prop="seq_display" label="顺序" width="80" align="center" />
            <el-table-column prop="est_hours" label="预计工时(h)" width="110" align="center" />
            <el-table-column prop="recorder_name" label="著录人" width="100" />
            <el-table-column label="著录状态" width="100" align="center">
              <template #default="{ row }">
                <el-tag :type="statusTag[row.status] || 'info'" size="small">{{ statusText[row.status] || '未知' }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
          <div class="pager">
            <el-pagination
              v-model:current-page="processPage.page"
              v-model:page-size="processPage.pageSize"
              :total="processPage.total"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next, jumper"
              background
              @current-change="loadProcesses"
              @size-change="processPage.page = 1; loadProcesses()"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="针法档案" name="needle">
          <div class="filter-bar">
            <el-input
              v-model="needleKeyword"
              placeholder="按针法名称/编号搜索"
              clearable
              style="width: 260px"
              @keyup.enter="searchNeedles"
              @clear="searchNeedles"
            >
              <template #append>
                <el-button @click="searchNeedles">搜索</el-button>
              </template>
            </el-input>
          </div>
          <el-table :data="needleList" v-loading="loading" border stripe>
            <el-table-column prop="code" label="编号" width="120" />
            <el-table-column prop="name" label="针法名称" min-width="130" />
            <el-table-column prop="type" label="类型" width="110" />
            <el-table-column prop="difficulty" label="难度" width="90" align="center" />
            <el-table-column prop="stitch_desc" label="针法说明" min-width="220" show-overflow-tooltip />
            <el-table-column label="关联纹样" min-width="180">
              <template #default="{ row }">
                <el-tag v-for="n in row.pattern_names || []" :key="n" size="small" effect="plain" class="needle-tag">{{ n }}</el-tag>
                <span v-if="!(row.pattern_names || []).length" class="muted">暂无</span>
              </template>
            </el-table-column>
            <el-table-column label="著录状态" width="100" align="center">
              <template #default="{ row }">
                <el-tag :type="statusTag[row.status] || 'info'" size="small">{{ statusText[row.status] || '未知' }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
          <div class="pager">
            <el-pagination
              v-model:current-page="needlePage.page"
              v-model:page-size="needlePage.pageSize"
              :total="needlePage.total"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next, jumper"
              background
              @current-change="loadNeedles"
              @size-change="needlePage.page = 1; loadNeedles()"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="纹样档案" name="pattern">
          <div class="filter-bar">
            <el-input
              v-model="patternKeyword"
              placeholder="按纹样名称/编号搜索"
              clearable
              style="width: 260px"
              @keyup.enter="searchPatterns"
              @clear="searchPatterns"
            >
              <template #append>
                <el-button @click="searchPatterns">搜索</el-button>
              </template>
            </el-input>
          </div>
          <el-table :data="patternList" v-loading="loading" border stripe>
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
            <el-table-column prop="code" label="编号" width="120" />
            <el-table-column prop="name" label="纹样名称" min-width="130" />
            <el-table-column prop="motif" label="题材母题" min-width="120" />
            <el-table-column prop="era" label="年代" width="110" />
            <el-table-column prop="size_spec" label="尺寸规格" min-width="150" show-overflow-tooltip />
            <el-table-column prop="color_scheme" label="配色方案" min-width="140" show-overflow-tooltip />
            <el-table-column label="著录状态" width="100" align="center">
              <template #default="{ row }">
                <el-tag :type="statusTag[row.status] || 'info'" size="small">{{ statusText[row.status] || '未知' }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
          <div class="pager">
            <el-pagination
              v-model:current-page="patternPage.page"
              v-model:page-size="patternPage.pageSize"
              :total="patternPage.total"
              :page-sizes="[12, 24, 48]"
              layout="total, sizes, prev, pager, next, jumper"
              background
              @current-change="loadPatterns"
              @size-change="patternPage.page = 1; loadPatterns()"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="传承人档案" name="inheritor">
          <div class="filter-bar">
            <el-input
              v-model="inheritorKeyword"
              placeholder="按姓名/流派/称号筛选"
              clearable
              style="width: 260px"
              @keyup.enter="searchInheritors"
              @clear="searchInheritors"
            >
              <template #append>
                <el-button @click="searchInheritors">搜索</el-button>
              </template>
            </el-input>
          </div>
          <el-table :data="inheritorList" v-loading="loading" border stripe>
            <el-table-column label="照片" width="90" align="center">
              <template #default="{ row }">
                <el-image
                  v-if="row.photo_url"
                  :src="row.photo_url"
                  :preview-src-list="[row.photo_url]"
                  preview-teleported
                  fit="cover"
                  style="width: 56px; height: 56px; border-radius: 50%"
                />
                <span v-else class="muted">无图</span>
              </template>
            </el-table-column>
            <el-table-column prop="code" label="编号" width="120" />
            <el-table-column prop="name" label="姓名" width="110" />
            <el-table-column prop="gender" label="性别" width="70" align="center" />
            <el-table-column prop="lineage" label="流派师承" min-width="140" />
            <el-table-column prop="title" label="称号" min-width="140" />
            <el-table-column prop="bio" label="简介" min-width="240" show-overflow-tooltip />
          </el-table>
          <div class="pager">
            <el-pagination
              v-model:current-page="inheritorPage.page"
              v-model:page-size="inheritorPage.pageSize"
              :total="inheritorPage.total"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next, jumper"
              background
              @current-change="loadInheritors"
              @size-change="inheritorPage.page = 1; loadInheritors()"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<style scoped>
.archives-page {
  max-width: 1200px;
  margin: 24px auto;
  padding: 0 24px;
}

.filter-bar {
  margin-bottom: 14px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}

.expand-body {
  padding: 8px 16px 12px 48px;
}

.expand-desc {
  margin: 0 0 10px;
  color: #555;
  line-height: 1.7;
}

.expand-needles {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.expand-label {
  color: #999;
  font-size: 13px;
}

.needle-tag {
  margin-right: 4px;
  margin-bottom: 4px;
}
</style>

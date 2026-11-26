<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import request from '../../api'

const loading = ref(false)
const saving = ref(false)
const configs = ref(null)
// 仅管理员可编辑；编辑中的草稿值
const drafts = ref({})

const labelMap = {
  code_rule: '编号规则',
  process_categories: '工序分类',
  status_flow: '著录状态流转',
  standard: '著录标准依据',
  rag_topk: '问答检索条数',
  process_code_rule: '工序编号规则',
  needle_code_rule: '针法编号规则',
  pattern_code_rule: '纹样编号规则',
  inheritor_code_rule: '传承人编号规则',
  media_code_rule: '多媒体编号规则',
  catalog_standard: '著录标准依据',
  qa_top_k: '问答检索条数',
  kb_chunk_size: '知识库分块大小'
}

const descMap = {
  code_rule: '五类档案编号前缀，格式 HX-XX-xxx（三位序号）',
  process_categories: '工序档案可选分类，逗号分隔',
  status_flow: '草稿（0）→ 待校验（1）→ 已校验（2），单向流转，需著录人提交、校验人确认',
  standard: '著录字段组织依据的行业标准',
  rag_topk: '智能问答每次检索的知识库片段条数（Top-K）'
}

const configPairs = computed(() => {
  const d = configs.value
  if (!d) return []
  if (Array.isArray(d)) {
    return d.map((it) => {
      const key = it.key || it.name || it.code || ''
      return {
        key,
        label: labelMap[key] || key,
        desc: it.description || descMap[key] || '',
        value: typeof it.value === 'object' ? JSON.stringify(it.value, null, 2) : String(it.value ?? '')
      }
    })
  }
  if (typeof d === 'object') {
    return Object.entries(d).map(([k, v]) => ({
      key: k,
      label: labelMap[k] || k,
      desc: descMap[k] || '',
      value: typeof v === 'object' ? JSON.stringify(v, null, 2) : String(v ?? '')
    }))
  }
  return []
})

function draftOf(c) {
  return drafts.value[c.key] ?? c.value
}

function dirty(c) {
  return draftOf(c) !== c.value
}

async function saveOne(c) {
  saving.value = true
  try {
    await request.put('/system/configs', {
      config_key: c.key,
      config_value: draftOf(c),
      description: c.desc || null
    })
    configs.value = { ...configs.value, [c.key]: draftOf(c) }
    delete drafts.value[c.key]
    ElMessage.success(`「${c.label || c.key}」已保存`)
  } finally {
    saving.value = false
  }
}

async function resetAll() {
  loading.value = true
  try {
    const res = await request.get('/system/configs')
    configs.value = res.data
    drafts.value = {}
    ElMessage.info('已还原为当前保存值')
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  loading.value = true
  try {
    const res = await request.get('/system/configs')
    configs.value = res.data
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="spec-page" v-loading="loading">
    <div class="spec-intro">
      <div>
        <h3>著录规范说明</h3>
        <p>
          本平台遵循统一的数字著录标准：所有档案记录均采用「编号规则 + 著录字段 + 状态流转」三段式管理，
          由著录人录入形成草稿，提交后进入待校验队列，校验通过后方可对门户展示与智能问答生效。
        </p>
      </div>
      <el-tag type="warning" effect="plain">管理员可编辑，修改即时生效</el-tag>
    </div>

    <el-row :gutter="16">
      <el-col v-for="c in configPairs" :key="c.key" :md="12" :xs="24" style="margin-bottom: 16px">
        <div class="spec-card">
          <div class="spec-card-head">
            <h4>{{ c.label || c.key }}</h4>
            <el-button
              size="small"
              type="primary"
              :disabled="!dirty(c)"
              :loading="saving"
              @click="saveOne(c)"
            >保存</el-button>
          </div>
          <p v-if="c.desc" class="spec-desc">{{ c.desc }}</p>
          <el-input
            :model-value="draftOf(c)"
            type="textarea"
            :rows="c.value.length > 60 ? 3 : 1"
            :autosize="{ minRows: 1, maxRows: 6 }"
            @update:model-value="drafts[c.key] = $event"
          />
        </div>
      </el-col>
    </el-row>
    <el-empty v-if="!loading && !configPairs.length" description="暂无著录规范配置" />
  </div>
</template>

<style scoped>
.spec-intro {
  background: #fff;
  border-left: 4px solid #b59454;
  border-radius: 10px;
  padding: 18px 22px;
  margin-bottom: 16px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
}

.spec-intro h3 {
  margin: 0 0 10px;
  color: #2c2c2c;
}

.spec-intro p {
  margin: 0;
  color: #777;
  line-height: 1.8;
  font-size: 14px;
}

.spec-card {
  background: #fff;
  border-radius: 10px;
  padding: 18px 20px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  height: 100%;
}

.spec-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.spec-card h4 {
  margin: 0;
  color: #4a554f;
}

.spec-desc {
  color: #999;
  font-size: 13px;
  margin: 0 0 10px;
  line-height: 1.6;
}
</style>

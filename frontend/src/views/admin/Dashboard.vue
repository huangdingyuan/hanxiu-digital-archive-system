<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import * as echarts from 'echarts'
import request from '../../api'

const overview = ref({})
const completion = ref(null)
const chartRef = ref()
let chart = null

const cards = computed(() => [
  { label: '工序总数', value: overview.value.process_count ?? 0, color: '#4a554f' },
  { label: '已完成校验', value: overview.value.verified_count ?? 0, color: '#3b7a4b' },
  { label: '待校验著录', value: overview.value.pending_count ?? 0, color: '#b59454' },
  { label: '多媒体资源', value: overview.value.media_count ?? 0, color: '#6a7a6f' }
])

const progressRows = computed(() => {
  const c = completion.value
  if (!c) return []
  const rows = []
  if (c.process) rows.push({ label: '工序著录', rate: Math.round(c.process.rate || 0), detail: `${c.process.verified ?? 0}/${c.process.total ?? 0}`, color: '#4a554f' })
  if (c.needle) rows.push({ label: '针法著录', rate: Math.round(c.needle.rate || 0), detail: `${c.needle.verified ?? 0}/${c.needle.total ?? 0}`, color: '#b59454' })
  if (c.pattern) rows.push({ label: '纹样著录', rate: Math.round(c.pattern.rate || 0), detail: `${c.pattern.verified ?? 0}/${c.pattern.total ?? 0}`, color: '#6a7a6f' })
  if (c.media) rows.push({ label: '多媒体校验', rate: Math.round(c.media.rate || 0), detail: `${c.media.verified ?? 0}/${c.media.total ?? 0}`, color: '#768a7f' })
  return rows
})

function resize() {
  chart && chart.resize()
}

onMounted(async () => {
  const [ov, comp, ts] = await Promise.all([
    request.get('/stats/overview'),
    request.get('/stats/completion'),
    request.get('/stats/time-series')
  ])
  overview.value = ov.data || {}
  completion.value = comp.data || null

  await nextTick()
  chart = echarts.init(chartRef.value)
  const cats = Object.entries((ts.data && ts.data.category_hours) || {})
  chart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 60, right: 24, top: 36, bottom: 56 },
    xAxis: {
      type: 'category',
      data: cats.map((c) => c[0]),
      axisLabel: { rotate: 20, color: '#555' }
    },
    yAxis: { type: 'value', name: '小时', axisLabel: { color: '#666' } },
    series: [
      {
        type: 'bar',
        name: '累计工时',
        data: cats.map((c) => c[1]),
        barWidth: 32,
        itemStyle: { color: '#4a554f', borderRadius: [6, 6, 0, 0] }
      }
    ]
  })
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  chart && chart.dispose()
})
</script>

<template>
  <div class="dashboard">
    <div class="stat-cards">
      <div v-for="c in cards" :key="c.label" class="stat-card" :style="{ borderLeftColor: c.color }">
        <strong :style="{ color: c.color }">{{ c.value }}</strong>
        <span>{{ c.label }}</span>
      </div>
    </div>

    <el-row :gutter="16">
      <el-col :md="12" :xs="24">
        <div class="panel">
          <h3>著录完成度</h3>
          <div v-for="row in progressRows" :key="row.label" class="progress-row">
            <span class="progress-label">{{ row.label }}</span>
            <el-progress :percentage="Math.min(row.rate, 100)" :stroke-width="14" :color="row.color" />
            <span class="progress-detail">{{ row.detail }}</span>
          </div>
          <el-empty v-if="!progressRows.length" description="暂无数据" :image-size="70" />
        </div>
      </el-col>
      <el-col :md="12" :xs="24">
        <div class="panel">
          <h3>分类累计工时</h3>
          <div ref="chartRef" class="chart"></div>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<style scoped>
.stat-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.stat-card {
  background: #fff;
  border-radius: 10px;
  padding: 18px 22px;
  border-left: 4px solid #4a554f;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
}

.stat-card strong {
  display: block;
  font-size: 28px;
}

.stat-card span {
  color: #888;
  font-size: 13px;
}

.panel {
  background: #fff;
  border-radius: 10px;
  padding: 18px 20px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
  margin-bottom: 16px;
}

.panel h3 {
  margin: 0 0 20px;
  color: #2c2c2c;
}

.progress-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 26px;
}

.progress-label {
  width: 90px;
  color: #555;
  flex-shrink: 0;
}

.progress-row .el-progress {
  flex: 1;
}

.progress-detail {
  width: 70px;
  text-align: right;
  color: #999;
  font-size: 13px;
  flex-shrink: 0;
}

.chart {
  width: 100%;
  height: 320px;
}
</style>

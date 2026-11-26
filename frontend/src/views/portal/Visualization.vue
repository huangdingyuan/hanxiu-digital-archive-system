﻿﻿﻿﻿﻿<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import * as echarts from 'echarts'
import request from '../../api'

const overview = ref({})
const completion = ref(null)
const flowData = ref({ nodes: [], edges: [] })
const timeData = ref({ names: [], hours: [] })
const relData = ref({ nodes: [], links: [] })
const needleData = ref([])
const lineageData = ref({ nodes: [], links: [] })
const insights = ref([])
const loading = ref(true)

const flowRef = ref()
const barRef = ref()
const relRef = ref()
const needleRef = ref()
const lineageRef = ref()
let flowChart = null
let barChart = null
let relChart = null
let needleChart = null
let lineageChart = null

const branchColors = { 通用: '#b59454', 服饰: '#4a554f', 人物: '#6a7a6f', 双面绣: '#7b5b6b' }
function branchColor(b) {
  return branchColors[b] || '#8a6d5c'
}

const catColors = { 工序: '#4a554f', 针法: '#b59454', 纹样: '#6a7a6f' }

const topCards = computed(() => [
  { label: '累计工时（小时）', value: overview.value.total_hours ?? 0 },
  { label: '工序（道）', value: overview.value.process_count ?? 0 },
  { label: '针法（种）', value: overview.value.needle_count ?? 0 },
  { label: '纹样（组）', value: overview.value.pattern_count ?? 0 }
])

const progressRows = computed(() => {
  const c = completion.value
  if (!c) return []
  const rows = []
  if (c.process) rows.push({ label: '工序著录', rate: Math.round(c.process.rate || 0), detail: `${c.process.verified ?? 0}/${c.process.total ?? 0}`, color: '#4a554f' })
  if (c.needle) rows.push({ label: '针法著录', rate: Math.round(c.needle.rate || 0), detail: `${c.needle.verified ?? 0}/${c.needle.total ?? 0}`, color: '#b59454' })
  if (c.pattern) rows.push({ label: '纹样著录', rate: Math.round(c.pattern.rate || 0), detail: `${c.pattern.verified ?? 0}/${c.pattern.total ?? 0}`, color: '#6a7a6f' })
  if (c.media) rows.push({ label: '多媒体校验', rate: Math.round(c.media.rate || 0), detail: `${c.media.verified ?? 0}/${c.media.total ?? 0}`, color: '#7b5b6b' })
  return rows
})

function renderFlow() {
  if (!flowRef.value) return
  flowChart = echarts.init(flowRef.value)
  // 固定坐标流程布局：横轴 = 工序顺序，纵轴 = 分支行（通用/服饰/人物/双面绣）
  const branchRows = ['通用', '服饰', '人物', '双面绣']
  const nodesRaw = flowData.value.nodes || []
  const seqs = [...new Set(nodesRaw.map((n) => n.seq_order))].sort((a, b) => a - b)
  const usedBranches = [...new Set(nodesRaw.map((n) => n.branch || '通用'))]
  const cats = branchRows.filter((b) => usedBranches.includes(b))
  const width = flowRef.value.clientWidth || 800
  const step = seqs.length > 1 ? (width - 200) / (seqs.length - 1) : 0

  const nodes = nodesRaw.map((n) => {
    const branch = n.branch || '通用'
    return {
      id: String(n.id),
      name: n.name,
      branch,
      seq: n.seq_order,
      seqDisplay: n.seq_display || n.seq_order,
      hours: n.est_hours,
      category: Math.max(cats.indexOf(branch), 0),
      x: 100 + seqs.indexOf(n.seq_order) * step,
      y: 52 + cats.indexOf(branch) * 94,
      symbolSize: Math.min(50, 22 + (n.est_hours || 0) * 0.6),
      label: { show: true, position: 'bottom', fontSize: 11, color: '#555' }
    }
  })

  flowChart.setOption({
    tooltip: {
      formatter: (p) =>
        p.dataType === 'node'
          ? `${p.name}<br/>分支：${p.data.branch}<br/>顺序：第 ${p.data.seqDisplay || p.data.seq} 道<br/>预计工时：${p.data.hours ?? '-'} 小时`
          : ''
    },
    legend: { data: cats, bottom: 0, textStyle: { color: '#666' } },
    series: [
      {
        type: 'graph',
        layout: 'none',
        roam: true,
        draggable: true,
        categories: cats.map((b) => ({ name: b, itemStyle: { color: branchColor(b) } })),
        data: nodes,
        links: (flowData.value.edges || []).map((e) => ({ source: String(e.source), target: String(e.target) })),
        lineStyle: { color: '#c9b8a6', width: 2, curveness: 0.12 },
        edgeSymbol: ['none', 'arrow'],
        edgeSymbolSize: 8,
        emphasis: { focus: 'adjacency', itemStyle: { shadowBlur: 12, shadowColor: 'rgba(158,43,37,.4)' } }
      }
    ]
  })
}

function renderBar() {
  if (!barRef.value) return
  barChart = echarts.init(barRef.value)
  const names = timeData.value.names || []
  const hours = timeData.value.hours || []
  barChart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: '{b}<br/>累计工时：{c} 小时' },
    grid: { left: 110, right: 40, top: 16, bottom: 30 },
    xAxis: { type: 'value', name: '小时', axisLabel: { color: '#666' } },
    yAxis: { type: 'category', data: names, inverse: true, axisLabel: { color: '#444' } },
    series: [
      {
        type: 'bar',
        data: hours,
        barWidth: 14,
        itemStyle: {
          borderRadius: [0, 7, 7, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
            { offset: 0, color: '#b59454' },
            { offset: 1, color: '#4a554f' }
          ])
        },
        label: { show: true, position: 'right', color: '#888' }
      }
    ]
  })
}

function renderRel() {
  if (!relRef.value) return
  relChart = echarts.init(relRef.value)
  const categories = [
    { name: '工序', itemStyle: { color: catColors['工序'] } },
    { name: '针法', itemStyle: { color: catColors['针法'] } },
    { name: '纹样', itemStyle: { color: catColors['纹样'] } }
  ]
  const nodes = (relData.value.nodes || []).map((n) => ({
    id: String(n.id),
    name: n.name,
    category: categories.findIndex((c) => c.name === n.category) >= 0 ? categories.findIndex((c) => c.name === n.category) : 0,
    symbolSize: Math.min(n.symbolSize || 20, 32),
    itemStyle: { color: catColors[n.category] || '#999' },
    label: { show: false }
  }))
  relChart.setOption({
    tooltip: {
      formatter: (p) => (p.dataType === 'edge' ? '' : `${p.name}（${categories[p.data.category]?.name || ''}）`)
    },
    legend: [{ data: categories.map((c) => c.name), bottom: 0, textStyle: { color: '#666' } }],
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        draggable: true,
        force: { repulsion: 320, edgeLength: 90, gravity: 0.08 },
        categories,
        data: nodes,
        links: (relData.value.links || []).map((e) => ({ source: String(e.source), target: String(e.target) })),
        lineStyle: { color: '#cbc4b8', width: 1.5, curveness: 0.1 },
        emphasis: {
          focus: 'adjacency',
          label: { show: true, fontSize: 12, fontWeight: 'bold', color: '#2c2c2c' }
        }
      }
    ]
  })
}

function renderNeedle() {
  if (!needleRef.value) return
  needleChart = echarts.init(needleRef.value)
  const palette = ['#4a554f', '#b59454', '#6a7a6f', '#7b5b6b', '#9e2b25', '#8a6d5c', '#c9b8a6']
  const items = needleData.value || []
  needleChart.setOption({
    color: palette,
    tooltip: {
      trigger: 'item',
      formatter: (p) => `${p.name}<br/>${p.value} 种（占比 ${p.percent}%）`
    },
    legend: { bottom: 0, textStyle: { color: '#666' } },
    series: [
      {
        type: 'pie',
        radius: ['38%', '64%'],
        center: ['50%', '44%'],
        avoidLabelOverlap: true,
        itemStyle: { borderColor: '#f5efe1', borderWidth: 2 },
        label: { formatter: '{b}\n{c} 种', color: '#555', fontSize: 11 },
        labelLine: { length: 10, length2: 8 },
        data: items.map((i) => ({ name: i.type, value: i.count }))
      }
    ]
  })
}

function renderLineage() {
  if (!lineageRef.value) return
  lineageChart = echarts.init(lineageRef.value)
  const catColor = { 谱系: '#9e2b25', 流派: '#4a554f', 代际: '#b59454', 传承人: '#6a7a6f' }
  const depthX = { 谱系: 70, 流派: 230, 代际: 400, 传承人: 590 }
  const raw = lineageData.value || { nodes: [], links: [] }
  const rawNodes = raw.nodes || []
  const links = raw.links || []
  const height = lineageRef.value.clientHeight || 420
  const pos = {}

  // 传承人纵向均分，流派/代际/根节点取子节点纵坐标均值，形成层次布局
  const inhNodes = rawNodes.filter((n) => n.category === '传承人')
  const gap = inhNodes.length > 1 ? (height - 90) / (inhNodes.length - 1) : 0
  inhNodes.forEach((n, i) => { pos[n.id] = { x: depthX['传承人'], y: 50 + i * gap } })
  const childrenOf = {}
  links.forEach((l) => { (childrenOf[l.source] = childrenOf[l.source] || []).push(l.target) })
  ;['代际', '流派', '谱系'].forEach((cat) => {
    rawNodes.filter((n) => n.category === cat).forEach((n) => {
      const kids = (childrenOf[n.id] || []).map((id) => pos[id]).filter(Boolean)
      pos[n.id] = {
        x: depthX[cat] || 300,
        y: kids.length ? kids.reduce((a, b) => a + b.y, 0) / kids.length : height / 2
      }
    })
  })

  const categories = ['谱系', '流派', '代际', '传承人'].map((name) => ({
    name, itemStyle: { color: catColor[name] }
  }))
  const nodes = rawNodes.map((n) => ({
    id: n.id,
    name: n.name,
    value: n.value || '',
    x: (pos[n.id] || {}).x ?? 300,
    y: (pos[n.id] || {}).y ?? height / 2,
    category: Math.max(categories.findIndex((c) => c.name === n.category), 0),
    symbolSize: n.category === '谱系' ? 46 : n.category === '传承人' ? 30 : 36,
    label: { show: true, position: n.category === '传承人' ? 'right' : 'top', fontSize: 11, color: '#555' }
  }))

  lineageChart.setOption({
    tooltip: {
      formatter: (p) => (p.dataType === 'edge' ? ''
        : `${p.name}${p.data.value ? '<br/>' + p.data.value : ''}`)
    },
    legend: { data: categories.map((c) => c.name), bottom: 0, textStyle: { color: '#666' } },
    series: [
      {
        type: 'graph',
        layout: 'none',
        roam: true,
        categories,
        data: nodes,
        links: links.map((e) => ({ source: e.source, target: e.target })),
        lineStyle: { color: '#c9b8a6', width: 1.6, curveness: 0.08 },
        edgeSymbol: ['none', 'arrow'],
        edgeSymbolSize: 7,
        emphasis: { focus: 'adjacency', itemStyle: { shadowBlur: 12, shadowColor: 'rgba(158,43,37,.4)' } }
      }
    ]
  })
}

function buildInsights() {
  const nodes = flowData.value.nodes || []
  const names = timeData.value.names || []
  const hours = timeData.value.hours || []
  const maxIdx = hours.length ? hours.indexOf(Math.max(...hours.map((h) => Number(h) || 0))) : -1
  const total = Number(overview.value.total_hours) || hours.reduce((a, b) => a + (Number(b) || 0), 0)
  const rate = completion.value
    ? Math.round(((completion.value.process?.rate || 0) + (completion.value.needle?.rate || 0) + (completion.value.pattern?.rate || 0)) / 3)
    : 0
  insights.value = [
    { label: '工时最高的工序', value: maxIdx >= 0 ? names[maxIdx] : '-', desc: maxIdx >= 0 ? `累计 ${hours[maxIdx]} 小时` : '' },
    { label: '平均单工序工时', value: nodes.length ? (total / nodes.length).toFixed(1) + ' 小时' : '-', desc: `共 ${nodes.length} 道工序` },
    { label: '关联关系总数', value: (relData.value.links || []).length, desc: '工序—针法—纹样网络边数' },
    { label: '著录总体完成率', value: rate + '%', desc: '工序/针法/纹样完成度均值' }
  ]
}

function resizeAll() {
  ;[flowChart, barChart, relChart, needleChart, lineageChart].forEach((c) => c && c.resize())
}

onMounted(async () => {
  try {
    const [ov, flow, ts, rel, comp, nt, lg] = await Promise.all([
      request.get('/stats/overview'),
      request.get('/stats/process-flow'),
      request.get('/stats/time-series'),
      request.get('/stats/relation-graph'),
      request.get('/stats/completion'),
      request.get('/stats/needle-types'),
      request.get('/stats/inheritor-lineage')
    ])
    overview.value = ov.data || {}
    flowData.value = flow.data || { nodes: [], edges: [] }
    // 后端返回 { process_hours: { names, hours }, category_hours, total_hours }
    const tsRaw = ts.data || {}
    timeData.value = tsRaw.process_hours || { names: tsRaw.names || [], hours: tsRaw.hours || [] }
    relData.value = rel.data || { nodes: [], links: [] }
    completion.value = comp.data || null
    needleData.value = (nt.data || {}).items || []
    lineageData.value = lg.data || { nodes: [], links: [] }
  } catch (e) {
    /* 接口异常时保持空数据，由空态提示兜底 */
  } finally {
    loading.value = false
    await nextTick()
    renderFlow()
    renderBar()
    renderRel()
    renderNeedle()
    renderLineage()
    buildInsights()
    window.addEventListener('resize', resizeAll)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeAll)
  ;[flowChart, barChart, relChart, needleChart, lineageChart].forEach((c) => c && c.dispose())
})
</script>

<template>
  <div
    class="viz-page"
    v-loading="loading"
    element-loading-background="rgba(245, 239, 225, 0.65)"
  >
    <div class="stat-cards">
      <div v-for="c in topCards" :key="c.label" class="stat-card">
        <strong>{{ c.value }}</strong>
        <span>{{ c.label }}</span>
      </div>
    </div>

    <div class="viz-grid">
      <div class="viz-card wide">
        <h3>十二道工序流程节点图</h3>
        <p class="viz-sub">按工艺分支着色：通用 · 古铜金 ／ 服饰 · 墨绿 ／ 人物 · 灰绿 ／ 双面绣 · 紫檀（节点大小与预计工时相关，可拖拽缩放）</p>
        <div class="chart-wrap chart-lg">
          <div ref="flowRef" class="chart"></div>
          <div v-if="!loading && !(flowData.nodes || []).length" class="chart-empty">
            <el-empty description="暂无工序流程数据" :image-size="70" />
          </div>
        </div>
      </div>
      <div class="viz-card">
        <h3>工艺时序 · 各工序累计工时</h3>
        <div class="chart-wrap chart-lg">
          <div ref="barRef" class="chart"></div>
          <div v-if="!loading && !(timeData.names || []).length" class="chart-empty">
            <el-empty description="暂无工时数据" :image-size="70" />
          </div>
        </div>
      </div>
      <div class="viz-card wide">
        <h3>工序 — 针法 — 纹样 关系网络</h3>
        <p class="viz-sub">墨绿 · 工序 ／ 古铜金 · 针法 ／ 灰绿 · 纹样，展示三类档案实体之间的著录关联（悬停节点可查看名称）</p>
        <div class="chart-wrap chart-lg">
          <div ref="relRef" class="chart"></div>
          <div v-if="!loading && !(relData.nodes || []).length" class="chart-empty">
            <el-empty description="暂无关联关系数据" :image-size="70" />
          </div>
        </div>
      </div>
      <div class="viz-card">
        <h3>著录完成度</h3>
        <div class="completion-list">
          <div v-for="row in progressRows" :key="row.label" class="progress-row">
            <span class="progress-label">{{ row.label }}</span>
            <el-progress :percentage="Math.min(row.rate, 100)" :stroke-width="14" :color="row.color" />
            <span class="progress-detail">{{ row.detail }}</span>
          </div>
          <el-empty v-if="!loading && !progressRows.length" description="暂无著录数据" :image-size="60" />
        </div>
      </div>
      <div class="viz-card">
        <h3>针法类型分布</h3>
        <p class="viz-sub">按针法类型统计在册针法数量，反映汉绣针法体系的构成比例（悬停查看数量与占比）</p>
        <div class="chart-wrap chart-lg">
          <div ref="needleRef" class="chart"></div>
          <div v-if="!loading && !needleData.length" class="chart-empty">
            <el-empty description="暂无针法类型数据" :image-size="70" />
          </div>
        </div>
      </div>
      <div class="viz-card wide">
        <h3>传承谱系关系图</h3>
        <p class="viz-sub">汉绣 → 流派（任氏一脉 / 沈氏一脉）→ 代际 → 传承人，依据传承人档案中的谱系信息自动生成（可拖拽缩放）</p>
        <div class="chart-wrap chart-lg">
          <div ref="lineageRef" class="chart"></div>
          <div v-if="!loading && !(lineageData.nodes || []).length" class="chart-empty">
            <el-empty description="暂无传承谱系数据" :image-size="70" />
          </div>
        </div>
      </div>
    </div>

    <div class="insight-grid">
      <div v-for="i in insights" :key="i.label" class="insight-card">
        <span class="insight-label">{{ i.label }}</span>
        <strong>{{ i.value }}</strong>
        <small>{{ i.desc }}</small>
      </div>
    </div>
  </div>
</template>

<style scoped>
.viz-page {
  max-width: 1200px;
  margin: 24px auto;
  padding: 0 24px;
}

.stat-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 16px;
  margin-bottom: 16px;
}

.stat-card {
  background: linear-gradient(135deg, var(--hx-bg-paper) 60%, #faf3e8 100%);
  border-left: 4px solid var(--hx-ink);
  border-radius: var(--hx-radius-lg);
  padding: 18px 22px;
  box-shadow: var(--hx-shadow-sm);
}

.stat-card strong {
  display: block;
  font-size: 28px;
  color: var(--hx-ink);
  font-family: 'Noto Serif SC', serif;
}

.stat-card span {
  color: var(--hx-text-3);
  font-size: 13px;
}

.viz-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.viz-card {
  background: var(--hx-bg-paper);
  border: 1px solid var(--hx-line-soft);
  border-radius: var(--hx-radius-lg);
  padding: 18px 20px;
  box-shadow: var(--hx-shadow-sm);
}

.viz-card.wide {
  grid-column: span 2;
}

.viz-card h3 {
  margin: 0;
  color: var(--hx-text);
  font-size: 17px;
  font-family: 'Noto Serif SC', serif;
}

.viz-sub {
  color: var(--hx-text-3);
  font-size: 12px;
  margin: 6px 0 0;
}

.chart-wrap {
  position: relative;
  width: 100%;
}

.chart-wrap.chart-lg {
  height: 420px;
}

.chart-wrap .chart {
  width: 100%;
  height: 100%;
}

.chart-empty {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--hx-bg-paper);
  border-radius: var(--hx-radius-md);
}

.completion-list {
  padding-top: 10px;
}

.progress-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 26px;
}

.progress-label {
  width: 90px;
  color: var(--hx-text-2);
  font-size: 14px;
  flex-shrink: 0;
}

.progress-row .el-progress {
  flex: 1;
}

.progress-detail {
  width: 70px;
  text-align: right;
  color: var(--hx-text-3);
  font-size: 13px;
  flex-shrink: 0;
}

.insight-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 16px;
  margin: 16px 0 32px;
}

.insight-card {
  background: var(--hx-bg-paper);
  border: 1px solid var(--hx-line-soft);
  border-radius: var(--hx-radius-lg);
  padding: 18px 20px;
  box-shadow: var(--hx-shadow-sm);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.insight-label {
  color: var(--hx-text-3);
  font-size: 13px;
}

.insight-card strong {
  font-size: 22px;
  color: var(--hx-text);
  font-family: 'Noto Serif SC', serif;
}

.insight-card small {
  color: var(--hx-text-3);
}

@media (max-width: 900px) {
  .viz-grid {
    grid-template-columns: 1fr;
  }

  .viz-card.wide {
    grid-column: span 1;
  }

  .chart-wrap.chart-lg {
    height: 320px;
  }
}
</style>

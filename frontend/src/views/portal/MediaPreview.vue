<script setup>
import { ref, reactive, onMounted, computed, watch, nextTick } from 'vue'
import request from '../../api'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()

const typeTab = ref('')
const query = reactive({ page: 1, page_size: 8 })
const items = ref([])
const total = ref(0)
const loading = ref(false)
const current = ref(null)
const currentTranscripts = ref([])
const related = ref([])

// oral 音频播放器
const oralAudioRef = ref(null)
const audioCurrentSec = ref(0)
const activeTranscriptIdx = ref(-1)

const typeTabs = [
  { label: '全部', value: '' },
  { label: '视频', value: 'video' },
  { label: '图像', value: 'image' },
  { label: '口述', value: 'oral' }
]

const typeText = { video: '视频', image: '图像', audio: '音频', oral: '口述' }
const typeTag = { video: '', image: 'success', audio: 'warning', oral: 'info' }

function streamUrl(item) {
  return `/api/media/${item.id}/stream?token=${encodeURIComponent(auth.token)}`
}

async function load() {
  loading.value = true
  try {
    const params = { page: query.page, page_size: query.page_size }
    if (typeTab.value) params.media_type = typeTab.value
    const res = await request.get('/media', { params })
    items.value = (res.data && res.data.items) || []
    total.value = (res.data && res.data.total) || 0
  } finally {
    loading.value = false
  }
}

function onTabChange() {
  query.page = 1
  current.value = null
  currentTranscripts.value = []
  related.value = []
  activeTranscriptIdx.value = -1
  load()
}

function onPageChange(page) {
  query.page = page
  load()
}

async function select(item) {
  // 清空旧分句
  currentTranscripts.value = []
  activeTranscriptIdx.value = -1
  try {
    // 调详情拿分句
    const detail = await request.get(`/media/${item.id}`, { params: { transcripts: true } })
    current.value = detail.data
    currentTranscripts.value = detail.data.transcripts || []
  } catch (e) {
    current.value = item
  }
  loadRelated(item)
  // 等 DOM 更新后绑定 audio timeupdate 监听
  await nextTick()
  if (current.value?.media_type === 'oral' && oralAudioRef.value) {
    oralAudioRef.value.currentTime = 0
  }
}

async function loadRelated(item) {
  related.value = []
  if (!item.process_id) return
  try {
    const res = await request.get('/media', {
      params: { page: 1, page_size: 20, process_id: item.process_id }
    })
    related.value = ((res.data && res.data.items) || []).filter((m) => m.id !== item.id)
  } catch (e) { /* 忽略 */ }
}

// ---------- 口述分句点击跳转 ----------
function seekToTranscript(idx) {
  if (!oralAudioRef.value || !currentTranscripts.value[idx]) return
  const start = currentTranscripts.value[idx].start_sec
  oralAudioRef.value.currentTime = start
  oralAudioRef.value.play?.()
}

function onAudioTimeUpdate() {
  const sec = oralAudioRef.value?.currentTime ?? 0
  audioCurrentSec.value = sec
  // 找当前分句
  let idx = -1
  for (let i = 0; i < currentTranscripts.value.length; i++) {
    const t = currentTranscripts.value[i]
    if (sec >= t.start_sec && sec < t.end_sec) { idx = i; break }
  }
  activeTranscriptIdx.value = idx
}

function fmtSec(v) {
  const s = Number(v) || 0
  const m = Math.floor(s / 60); const sec = Math.floor(s % 60)   // 与播放器一致向下取整
  return `${m.toString().padStart(2, '0')}:${sec.toString().padStart(2, '0')}`
}

// ---------- 导出转录 ----------
function exportTranscript() {
  if (!current.value) return
  const url = `/api/media/${current.value.id}/export?token=${encodeURIComponent(auth.token)}`
  window.open(url, '_blank')
}

function fmtSize(v) {
  if (v === null || v === undefined || v === '') return '-'
  const n = Number(v)
  if (isNaN(n)) return String(v)
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB'
  return (n / 1024 / 1024).toFixed(2) + ' MB'
}

function fmtDuration(v) {
  if (v === null || v === undefined || v === '') return '-'
  const s = Number(v)
  if (isNaN(s)) return String(v)
  const m = Math.floor(s / 60); const sec = Math.floor(s % 60)   // 与播放器一致向下取整
  return `${m}:${String(sec).padStart(2, '0')}`
}

onMounted(load)
</script>

<template>
  <div class="media-page">
    <aside class="media-side">
      <el-tabs v-model="typeTab" @tab-change="onTabChange">
        <el-tab-pane v-for="t in typeTabs" :key="t.value" :label="t.label" :name="t.value" />
      </el-tabs>
      <div class="media-list" v-loading="loading">
        <div
          v-for="m in items"
          :key="m.id"
          class="media-item"
          :class="{ active: current && current.id === m.id }"
          @click="select(m)"
        >
          <div class="media-item-head">
            <el-tag v-if="m.media_type === 'oral'" type="info" size="small">口述</el-tag>
            <el-tag v-else-if="m.media_type === 'video'" type="" size="small">视频</el-tag>
            <el-tag v-else type="success" size="small">图像</el-tag>
            <span class="media-item-title">{{ m.title || m.filename }}</span>
          </div>
          <div class="media-item-sub">
            <span v-if="m.process_name">{{ m.process_name }}</span>
            <span v-if="m.media_type !== 'image'">{{ fmtDuration(m.duration) }}</span>
          </div>
        </div>
        <el-empty v-if="!items.length" description="暂无资源" :image-size="70" />
      </div>
      <el-pagination
        layout="prev, pager, next"
        :total="total"
        :page-size="query.page_size"
        :current-page="query.page"
        class="media-pager"
        @current-change="onPageChange"
      />
    </aside>

    <section class="media-main">
      <template v-if="current">
        <div class="player-wrap">
          <video
            v-if="current.media_type === 'video'"
            :key="'v' + current.id"
            :src="streamUrl(current)"
            controls
            class="player"
          ></video>
          <img v-else-if="current.media_type === 'image'" :key="'i' + current.id" :src="streamUrl(current)" class="player-img" />
          <template v-else-if="current.media_type === 'oral'">
            <!-- 口述音频播放器 -->
            <div class="oral-player-wrap">
              <div class="oral-player-top">
                <div class="oral-seal">口</div>
                <div class="oral-player-info">
                  <div class="oral-player-title">{{ current.title }}</div>
                  <div class="oral-player-sub">
                    总时长 {{ fmtSec(current.duration) }} ·
                    {{ currentTranscripts.length }} 段分句 ·
                    <button class="export-btn" @click="exportTranscript">导出实录</button>
                  </div>
                </div>
              </div>
              <audio
                ref="oralAudioRef"
                :key="'a' + current.id"
                :src="streamUrl(current)"
                controls
                class="oral-audio"
                @timeupdate="onAudioTimeUpdate"
                @loadedmetadata="() => { activeTranscriptIdx = -1 }"
              ></audio>
              <!-- 分句列表（音文联动） -->
              <div class="transcript-list" v-if="currentTranscripts.length">
                <div
                  v-for="(t, idx) in currentTranscripts"
                  :key="idx"
                  class="transcript-item"
                  :class="{ active: idx === activeTranscriptIdx }"
                  @click="seekToTranscript(idx)"
                >
                  <span class="transcript-time">[{{ fmtSec(t.start_sec) }} - {{ fmtSec(t.end_sec) }}]</span>
                  <span class="transcript-text">{{ t.text }}</span>
                </div>
              </div>
              <div v-else class="oral-text-fallback">
                <p>{{ current.oral_text || '暂无口述文本' }}</p>
              </div>
            </div>
          </template>
        </div>

        <div class="meta-card">
          <h3>{{ current.title }}</h3>
          <el-descriptions :column="3" border size="small" class="meta-desc">
            <el-descriptions-item label="资源编号">{{ current.code || '-' }}</el-descriptions-item>
            <el-descriptions-item label="类型">{{ typeText[current.media_type] || current.media_type }}</el-descriptions-item>
            <el-descriptions-item label="关联工序">{{ current.process_name || '未关联' }}</el-descriptions-item>
            <el-descriptions-item label="记录设备">{{ current.device || '-' }}</el-descriptions-item>
            <el-descriptions-item label="采集地点">{{ current.shot_place || '-' }}</el-descriptions-item>
            <el-descriptions-item label="采集日期">{{ current.shot_date || '-' }}</el-descriptions-item>
            <el-descriptions-item v-if="current.media_type !== 'image'" label="时长">{{ fmtDuration(current.duration) }}</el-descriptions-item>
            <el-descriptions-item label="分辨率">{{ current.resolution || '-' }}</el-descriptions-item>
            <el-descriptions-item label="文件大小">{{ fmtSize(current.filesize) }}</el-descriptions-item>
            <el-descriptions-item label="文件名">{{ current.filename || '-' }}</el-descriptions-item>
            <el-descriptions-item label="传承人">{{ current.inheritor_name || '未关联' }}</el-descriptions-item>
            <el-descriptions-item label="分句数">{{ currentTranscripts.length }}</el-descriptions-item>
            <el-descriptions-item label="标签" :span="3">
              <el-tag v-for="t in (current.tags ? String(current.tags).split(',') : [])" :key="t" size="small" effect="plain" style="margin-right: 6px">
                {{ t.trim() }}
              </el-tag>
              <span v-if="!current.tags" class="muted">无</span>
            </el-descriptions-item>
          </el-descriptions>
        </div>

        <div v-if="related.length" class="related-card">
          <h4>同工序关联资源（{{ related.length }}）</h4>
          <div class="related-list">
            <div v-for="r in related" :key="r.id" class="related-item" @click="select(r)">
              <el-tag :type="typeTag[r.media_type] || 'info'" size="small">{{ typeText[r.media_type] || r.media_type }}</el-tag>
              <span>{{ r.title || r.filename }}</span>
            </div>
          </div>
        </div>
      </template>
      <el-empty v-else description="从左侧选择一个多媒体资源开始预览" :image-size="120" class="media-empty" />
    </section>
  </div>
</template>

<style scoped>
.media-page {
  max-width: 1200px;
  margin: 24px auto;
  padding: 0 24px;
  display: flex;
  gap: 16px;
  align-items: flex-start;
}
.media-side {
  width: 360px;
  flex-shrink: 0;
  background: var(--hx-bg-paper);
  border-radius: 6px;
  padding: 8px 14px 14px;
  box-shadow: var(--hx-shadow-sm);
  border: 1px solid var(--hx-line-soft);
}
.media-list { min-height: 300px; max-height: 560px; overflow-y: auto; }
.media-item {
  padding: 10px 12px; border-radius: 4px; cursor: pointer;
  transition: background 0.2s; border: 1px solid transparent;
}
.media-item:hover { background: var(--hx-bg); }
.media-item.active {
  background: rgba(181, 148, 84, 0.10);
  border-color: var(--hx-gold-light);
}
.media-item-head { display: flex; align-items: center; gap: 8px; }
.media-item-title {
  font-size: 14px; color: var(--hx-text);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.media-item-sub {
  margin-top: 6px; display: flex; gap: 10px;
  color: var(--hx-text-3); font-size: 12px;
}
.media-pager { margin-top: 10px; justify-content: center; }
.media-main { flex: 1; min-width: 0; }
.player-wrap {
  background: var(--hx-bg-paper);
  border: 1px solid var(--hx-line-soft);
  border-radius: 6px;
  display: flex; align-items: center; justify-content: center;
  min-height: 320px; overflow: hidden;
}
.player { width: 100%; max-height: 480px; }
.player-img { max-width: 100%; max-height: 480px; object-fit: contain; }
.audio-player { width: 80%; margin: 40px 0; }

/* ========== 口述专用 ========== */
.oral-player-wrap {
  width: 100%; padding: 24px 28px; display: flex; flex-direction: column; gap: 20px;
}
.oral-player-top {
  display: flex; align-items: center; gap: 16px; padding-bottom: 16px;
  border-bottom: 1px solid var(--hx-line-soft);
}
.oral-seal {
  width: 52px; height: 52px; border-radius: 2px;
  background: var(--hx-ink-deep); color: var(--hx-gold-light);
  font-size: 24px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  box-shadow: inset 0 0 0 1px rgba(201, 173, 111, 0.5);
  font-family: 'Noto Serif SC', 'Source Han Serif SC', serif;
}
.oral-player-info { flex: 1; }
.oral-player-title {
  font-size: 20px; color: var(--hx-text); letter-spacing: 2px;
  font-family: 'Noto Serif SC', 'Source Han Serif SC', serif;
}
.oral-player-sub {
  margin-top: 4px; color: var(--hx-text-3); font-size: 12px; letter-spacing: 1px;
}
.export-btn {
  background: none; border: none; color: var(--hx-gold);
  cursor: pointer; font-size: 12px; letter-spacing: 2px; padding: 2px 0;
  border-bottom: 1px solid var(--hx-gold-light);
}
.export-btn:hover { color: var(--hx-ink); }
.oral-audio { width: 100%; }

.transcript-list {
  display: flex; flex-direction: column; gap: 2px;
  max-height: 360px; overflow-y: auto;
}
.transcript-item {
  padding: 8px 12px; border-radius: 4px; cursor: pointer;
  transition: all 0.2s; border-left: 2px solid transparent;
  line-height: 1.8;
}
.transcript-item:hover {
  background: var(--hx-bg); border-left-color: var(--hx-gold-light);
}
.transcript-item.active {
  background: rgba(74, 85, 79, 0.06);
  border-left-color: var(--hx-ink);
  box-shadow: inset 0 0 0 1px rgba(74, 85, 79, 0.12);
}
.transcript-time {
  color: var(--hx-gold); font-size: 12px; margin-right: 8px;
  font-family: 'Menlo', 'SF Mono', monospace; letter-spacing: 0;
}
.transcript-text {
  color: var(--hx-text); font-size: 14px;
}
.oral-text-fallback p {
  line-height: 2; color: var(--hx-text-2); white-space: pre-wrap; margin: 0;
}

.meta-card, .related-card {
  background: var(--hx-bg-paper); border-radius: 6px;
  padding: 18px 20px; margin-top: 16px;
  box-shadow: var(--hx-shadow-sm); border: 1px solid var(--hx-line-soft);
}
.meta-card h3 { margin: 0 0 14px; color: var(--hx-text); letter-spacing: 1px; }
.related-card h4 { margin: 0 0 12px; color: var(--hx-text); }
.related-list { display: flex; flex-wrap: wrap; gap: 10px; }
.related-item {
  display: flex; align-items: center; gap: 8px;
  padding: 8px 12px; border: 1px solid var(--hx-line-soft);
  border-radius: 4px; cursor: pointer; font-size: 13px;
  color: var(--hx-text-2); transition: all 0.2s;
}
.related-item:hover {
  background: var(--hx-bg-paper);
  border-color: var(--hx-gold-light); color: var(--hx-ink);
}
.media-empty { background: var(--hx-bg-paper); border-radius: 6px; padding: 60px 0; }

@media (max-width: 900px) {
  .media-page { flex-direction: column; }
  .media-side { width: 100%; }
}
</style>


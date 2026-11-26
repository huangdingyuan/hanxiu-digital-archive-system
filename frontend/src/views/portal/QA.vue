﻿<script setup>
import { ref, nextTick, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '../../api'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()

const sessions = ref([])
const currentSessionId = ref(null)
const messages = ref([])
const input = ref('')
const sending = ref(false)
const loadingMsg = ref(false)
const kbStatus = ref(null)
const chatBodyRef = ref()

const recommendQuestions = [
  '汉绣有多少道核心工序？各自需要多长时间？',
  '汉绣有哪些代表性针法？各有什么特点？',
  '汉绣纹样有什么文化寓意？',
  '汉绣的传承谱系是怎样的？'
]

function mdCells(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((s) => s.trim())
}

function renderMd(text) {
  if (!text) return ''
  let src = String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  // Markdown 表格块解析：| 表头 | / |---| 分隔行 / 数据行… → <table>
  const lines = src.split('\n')
  const isRow = (l) => /^\s*\|.*\|\s*$/.test(l)
  const isSep = (l) => /^\s*\|[\s:|-]+\|\s*$/.test(l)
  const out = []
  let i = 0
  while (i < lines.length) {
    if (isRow(lines[i]) && i + 1 < lines.length && isSep(lines[i + 1])) {
      const head = mdCells(lines[i])
      i += 2
      const rows = []
      while (i < lines.length && isRow(lines[i])) { rows.push(mdCells(lines[i])); i++ }
      out.push(
        '<table class="md-table"><thead><tr>' +
        head.map((h) => `<th>${h}</th>`).join('') +
        '</tr></thead><tbody>' +
        rows.map((r) => '<tr>' + r.map((c) => `<td>${c}</td>`).join('') + '</tr>').join('') +
        '</tbody></table>'
      )
    } else {
      out.push(lines[i])
      i++
    }
  }
  let t = out.join('\n')
  t = t
    .replace(/^### (.*)$/gm, '<h4>$1</h4>')
    .replace(/^## (.*)$/gm, '<h3>$1</h3>')
    .replace(/^# (.*)$/gm, '<h3>$1</h3>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br>')
  return t
}

// 气泡 HTML 双层缓存：流式消息按对象缓存（WeakMap）；历史消息按消息 ID 缓存（Map，LRU 上限 300），
// 内容未变化直接命中缓存——避免切换会话、重渲染时对全部消息（含长表格）重新做正则解析
const msgHtmlCache = new WeakMap()
const historyHtmlCache = new Map()

function bubbleHtml(m) {
  let html
  if (m.id) {
    const hit = historyHtmlCache.get(m.id)
    if (hit && hit.content === m.content) {
      html = hit.html
      historyHtmlCache.delete(m.id) // LRU：触达前移
      historyHtmlCache.set(m.id, hit)
    } else {
      html = renderMd(m.content)
      historyHtmlCache.set(m.id, { content: m.content, html })
      if (historyHtmlCache.size > 300) {
        historyHtmlCache.delete(historyHtmlCache.keys().next().value)
      }
    }
  } else {
    const hit = msgHtmlCache.get(m)
    if (!hit || hit.content !== m.content) {
      msgHtmlCache.set(m, { content: m.content, html: renderMd(m.content) })
    }
    html = msgHtmlCache.get(m).html
  }
  if (m.content && !m.done) return html + CURSOR
  return m.content ? html : (m.done ? '' : THINKING_TIP)
}

function fmtRelevance(r) {
  const n = Number(r)
  if (isNaN(n)) return '-'
  return Math.round(n <= 1 ? n * 100 : n) + '%'
}

async function loadSessions() {
  try {
    const res = await request.get('/qa/sessions')
    const d = res.data
    sessions.value = Array.isArray(d) ? d : (d && d.items) || []
    prefetchHistory()
  } catch (e) {
    /* 忽略会话列表加载失败 */
  }
}

// —— 历史消息预取缓存：会话列表加载后静默预取最近 5 个会话的消息，
//    点击切换时直接命中缓存秒开；有新消息时对应条目失效，下次进入重新拉取 ——
const historyCache = new Map()
const historyInflight = new Map()

function fetchMessages(sid) {
  if (historyCache.has(sid) || historyInflight.has(sid)) {
    return historyInflight.has(sid) ? historyInflight.get(sid) : Promise.resolve(historyCache.get(sid))
  }
  const p = request.get(`/qa/sessions/${sid}/messages`).then((res) => {
    const list = Array.isArray(res.data) ? res.data : (res.data && res.data.items) || []
    const mapped = list.map((m) => ({ id: m.id, role: m.role, content: m.content, citations: m.citations || [], done: true }))
    historyCache.set(sid, mapped)
    return mapped
  }).catch(() => null).finally(() => historyInflight.delete(sid))
  historyInflight.set(sid, p)
  return p
}

function prefetchHistory() {
  sessions.value.slice(0, 5).forEach((s) => fetchMessages(s.id))
}

async function newSession() {
  try {
    const res = await request.post('/qa/sessions', { title: '新会话' })
    await loadSessions()
    const created = (res.data && res.data.id) || null
    if (created) {
      const found = sessions.value.find((s) => s.id === created)
      switchSession(found || { id: created, title: '新会话' })
    }
  } catch (e) {
    /* 创建失败提示已由拦截器处理 */
  }
}

async function switchSession(s) {
  currentSessionId.value = s.id
  // 立即清空旧会话内容，让加载指示即刻可见，避免旧内容滞留造成的延迟感
  messages.value = []
  await loadMessages()
}

async function loadMessages() {
  const sid = currentSessionId.value
  if (!sid) return
  const cached = historyCache.get(sid)
  if (cached) {
    // 缓存命中：直接渲染，零延迟
    messages.value = cached
    stickBottom.value = true
    scrollToBottom(true)
    return
  }
  loadingMsg.value = true
  try {
    await fetchMessages(sid)
    const mapped = historyCache.get(sid) || []
    messages.value = mapped
    stickBottom.value = true
    scrollToBottom(true)
  } finally {
    loadingMsg.value = false
  }
}

async function removeSession(s) {
  await ElMessageBox.confirm(`确认删除会话「${s.title || s.id}」？`, '提示', { type: 'warning' })
  await request.delete(`/qa/sessions/${s.id}`)
  if (currentSessionId.value === s.id) {
    currentSessionId.value = null
    messages.value = []
  }
  loadSessions()
  ElMessage.success('会话已删除')
}

// —— 批量删除历史会话 ——
const batchMode = ref(false)
const checkedIds = ref([])
const batchDeleting = ref(false)

function toggleBatchMode() {
  batchMode.value = !batchMode.value
  checkedIds.value = []
}

function toggleChecked(s) {
  const i = checkedIds.value.indexOf(s.id)
  if (i >= 0) checkedIds.value.splice(i, 1)
  else checkedIds.value.push(s.id)
}

async function batchDelete() {
  if (!checkedIds.value.length) return
  await ElMessageBox.confirm(
    `确认删除选中的 ${checkedIds.value.length} 个会话？删除后不可恢复。`,
    '批量删除', { type: 'warning' }
  )
  batchDeleting.value = true
  try {
    await request.post('/qa/sessions/batch-delete', { ids: checkedIds.value })
    if (checkedIds.value.includes(currentSessionId.value)) {
      currentSessionId.value = null
      messages.value = []
    }
    checkedIds.value = []
    batchMode.value = false
    await loadSessions()
    ElMessage.success('批量删除成功')
  } finally {
    batchDeleting.value = false
  }
}

// 吸底跟随：AI 流式输出时仅当用户停留在底部才自动滚动；
// 用户向上滚动查看内容即暂停跟随，滚回底部自动恢复
const stickBottom = ref(true)

// 用滚轮方向判断用户意图（而非 scroll 事件），避免平滑滚动动画被误判为用户上翻
function onChatWheel(e) {
  const el = chatBodyRef.value
  if (!el) return
  if (e.deltaY < 0) {
    // 上翻：立即暂停跟随，并终止进行中的缓动动画，否则动画会持续把 scrollTop 拉回去（滚轮"拔河"）
    stickBottom.value = false
    if (scrollRaf) { cancelAnimationFrame(scrollRaf); scrollRaf = null }
  } else if (el.scrollHeight - el.scrollTop - el.clientHeight < 40) {
    stickBottom.value = true
  }
}

// 豆包式平滑跟随：不直接跳到底，而是用 rAF 逐帧向目标位置缓动（追赶效果）
let scrollTarget = 0
let scrollRaf = null

function easeScroll() {
  const el = chatBodyRef.value
  // 用户已上翻（非吸底）时终止动画，避免动画与用户滚轮互相拉扯
  if (!el || !stickBottom.value) { scrollRaf = null; return }
  const target = Math.min(scrollTarget, el.scrollHeight - el.clientHeight)
  const diff = target - el.scrollTop
  if (Math.abs(diff) < 1) {
    el.scrollTop = target
    scrollRaf = null
    return
  }
  el.scrollTop += diff * 0.18
  scrollRaf = requestAnimationFrame(easeScroll)
}

function scrollToBottom(force = false) {
  nextTick(() => {
    const el = chatBodyRef.value
    if (el && (stickBottom.value || force)) {
      scrollTarget = el.scrollHeight
      if (!scrollRaf) scrollRaf = requestAnimationFrame(easeScroll)
    }
  })
}

// 打字机：SSE 增量先入队列，再按固定速率逐字渲染（模型吐字过快，肉眼无法感知流式）
// 注意：必须通过 messages.value[idx]（响应式代理）修改内容，直接改 push 前的对象不会触发渲染
const CURSOR = '<span class="cursor">▍</span>'
const THINKING_TIP = '<span class="typing">💭 思考中…</span>'
let typeQueue = ''
let typeTimer = null

function startTypewriter(idx) {
  if (typeTimer) return
  // 40ms/3字（约75字/秒）为基础节奏；队列积压时自适应加速（豆包长回答越吐越快的效果）
  typeTimer = setInterval(() => {
    const a = messages.value[idx]
    if (!a) return
    if (!typeQueue.length) {
      clearInterval(typeTimer)
      typeTimer = null
      a.done = true
      sending.value = false
      scrollToBottom()
      return
    }
    // 基础 3 字；积压越多每次吐得越多，保证渲染进度始终跟得上模型输出
    const n = Math.max(3, Math.ceil(typeQueue.length / 30))
    a.content += typeQueue.slice(0, n)
    typeQueue = typeQueue.slice(n)
    scrollToBottom()
  }, 40)
}

async function send(preset) {
  const question = (preset || input.value || '').trim()
  if (!question || sending.value) return
  if (!preset) input.value = ''
  // 防御：清空上一轮残留的打字队列
  typeQueue = ''
  if (typeTimer) { clearInterval(typeTimer); typeTimer = null }
  stickBottom.value = true
  historyCache.delete(currentSessionId.value) // 会话内容即将变化，预取缓存失效
  messages.value.push({ role: 'user', content: question })
  messages.value.push({ role: 'assistant', content: '', citations: [], done: false })
  const assistantIdx = messages.value.length - 1
  sending.value = true
  scrollToBottom()
  try {
    const resp = await fetch('/api/qa/ask', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${auth.token}`
      },
      body: JSON.stringify({ question, session_id: currentSessionId.value })
    })
    if (!resp.ok || !resp.body) throw new Error(`HTTP ${resp.status}`)
    const reader = resp.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''
      for (const line of lines) {
        const t = line.trim()
        if (!t.startsWith('data:')) continue
        const payload = t.slice(5).trim()
        if (!payload) continue
        let evt
        try {
          evt = JSON.parse(payload)
        } catch (e) {
          continue
        }
        if (evt.event === 'session') {
          if (!currentSessionId.value) {
            currentSessionId.value = evt.session_id
            loadSessions()
          }
        } else if (evt.event === 'title') {
          // 首轮问答后 LLM 生成的会话标题，实时更新侧栏
          const item = sessions.value.find((x) => x.id === currentSessionId.value)
          if (item) item.title = evt.title
        } else if (evt.event === 'citations') {
          messages.value[assistantIdx].citations = evt.citations || []
        } else if (evt.event === 'thinking' || evt.event === 'thinking_done') {
          // 思考过程不展示，忽略相关事件
        } else if (evt.event === 'answer') {
          typeQueue += evt.delta || ''
          startTypewriter(assistantIdx)
        } else if (evt.event === 'error') {
          typeQueue += `\n\n⚠️ ${evt.message || '服务异常，请稍后重试'}`
          startTypewriter(assistantIdx)
        } else if (evt.event === 'done') {
          // done 由打字机在队列清空后收尾
        }
      }
    }
  } catch (e) {
    typeQueue += `\n\n⚠️ 回答生成失败：${e.message || '网络错误'}`
    startTypewriter(assistantIdx)
  } finally {
    if (!typeTimer) {
      const a = messages.value[assistantIdx]
      if (a) a.done = true
      sending.value = false
      historyCache.delete(currentSessionId.value) // 回答落库后缓存失效，下次进入拉取完整记录
      scrollToBottom()
    }
  }
}

onMounted(() => {
  loadSessions()
  request
    .get('/qa/kb/status')
    .then((res) => {
      kbStatus.value = res.data || null
    })
    .catch(() => {})
})
</script>

<template>
  <div class="qa-page">
    <aside class="qa-side">
      <div class="side-actions">
        <el-button type="primary" class="new-session-btn" @click="newSession">
          <el-icon style="margin-right: 4px"><Plus /></el-icon> 新建会话
        </el-button>
        <el-button class="batch-btn" :type="batchMode ? 'warning' : 'default'" @click="toggleBatchMode">
          {{ batchMode ? '取消管理' : '批量管理' }}
        </el-button>
      </div>
      <div class="session-list">
        <div
          v-for="s in sessions"
          :key="s.id"
          class="session-item"
          :class="{ active: !batchMode && s.id === currentSessionId, checking: batchMode && checkedIds.includes(s.id) }"
          @click="batchMode ? toggleChecked(s) : switchSession(s)"
        >
          <el-checkbox
            v-if="batchMode"
            :model-value="checkedIds.includes(s.id)"
            @change="toggleChecked(s)"
            @click.stop
          />
          <el-icon v-else><ChatDotRound /></el-icon>
          <span class="session-title">{{ s.title || '新会话' }}</span>
          <el-icon v-if="!batchMode" class="session-del" @click.stop="removeSession(s)"><Delete /></el-icon>
        </div>
        <el-empty v-if="!sessions.length" description="暂无会话" :image-size="60" />
      </div>
      <div v-if="batchMode && sessions.length" class="batch-bar">
        <span class="batch-count">已选 {{ checkedIds.length }} / {{ sessions.length }}</span>
        <el-button size="small" text type="primary" @click="checkedIds = sessions.map((s) => s.id)">全选</el-button>
        <el-button
          size="small"
          type="danger"
          :disabled="!checkedIds.length"
          :loading="batchDeleting"
          @click="batchDelete"
        >删除选中</el-button>
      </div>
    </aside>

    <section class="qa-main">
      <div class="qa-head">
        <div class="rag-badge">
          <el-icon><MagicStick /></el-icon> RAG 检索增强
        </div>
        <div v-if="kbStatus" class="kb-status">
          <span>知识块 {{ kbStatus.chunks ?? '-' }}</span>
          <span>向量维度 {{ kbStatus.vector_dim ?? '-' }}</span>
          <span>引擎 {{ kbStatus.engine || '-' }}</span>
          <span>Top-K {{ kbStatus.top_k ?? '-' }}</span>
        </div>
      </div>

      <div ref="chatBodyRef" class="chat-body" v-loading="loadingMsg" @wheel="onChatWheel">
        <div v-if="!messages.length" class="chat-welcome">
          <h2>汉绣知识智能问答</h2>
          <p>基于汉绣工序数字档案库的检索增强问答，支持工序、针法、纹样、传承人等提问</p>
          <div class="recommend-chips">
            <span v-for="q in recommendQuestions" :key="q" class="chip" @click="send(q)">{{ q }}</span>
          </div>
        </div>

        <div v-for="(m, idx) in messages" :key="idx" class="msg-row" :class="m.role">
          <div class="avatar">{{ m.role === 'user' ? '我' : '绣' }}</div>
          <div class="bubble">
            <template v-if="m.role === 'assistant'">
              <div class="bubble-content" v-html="bubbleHtml(m)"></div>
            </template>
            <div v-else class="bubble-content">{{ m.content }}</div>
            <div v-if="m.role === 'assistant' && m.done && m.citations && m.citations.length" class="citations">
              <div class="cite-title">引用来源</div>
              <div v-for="(c, ci) in m.citations" :key="ci" class="cite-item">
                <span class="cite-code">[{{ c.source_code }}]</span>
                <span class="cite-name">{{ c.source_name }}</span>
                <span v-if="c.field_name" class="cite-field">{{ c.field_name }}</span>
                <span class="cite-rel">相关度 {{ fmtRelevance(c.relevance) }}</span>
                <p v-if="c.excerpt" class="cite-excerpt">{{ c.excerpt }}</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="chat-input">
        <el-input
          v-model="input"
          type="textarea"
          :rows="2"
          resize="none"
          placeholder="输入你的问题，Enter 发送，Shift+Enter 换行…"
          @keydown.enter.exact.prevent="send()"
        />
        <el-button type="primary" :loading="sending" class="send-btn" @click="send()">
          {{ sending ? '生成中…' : '发送' }}
        </el-button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.qa-page {
  max-width: 1200px;
  margin: 24px auto;
  padding: 0 24px;
  display: flex;
  gap: 16px;
  height: calc(100vh - 64px - 48px - 48px);
  min-height: 480px;
}

.qa-side {
  width: 260px;
  flex-shrink: 0;
  background: #fff;
  border-radius: 10px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
}

.side-actions {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}

.side-actions .new-session-btn {
  flex: 1;
  margin-left: 0;
}

.side-actions .batch-btn {
  margin-left: 0;
}

.batch-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid #dcd3c0;
}

.batch-count {
  font-size: 12px;
  color: #8a8a82;
  margin-right: auto;
}

.session-list {
  flex: 1;
  overflow-y: auto;
  margin-top: 12px;
}

.session-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px;
  border-radius: 8px;
  cursor: pointer;
  color: #555;
  transition: all 0.2s;
}

.session-item.checking {
  background: #f3ecdd;
}

.session-item:hover {
  background: #fffdf7;
}

.session-item.active {
  background: #f7e9e7;
  color: #4a554f;
}

.session-title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.session-del {
  color: #bbb;
}

.session-del:hover {
  color: #d03050;
}

.qa-main {
  flex: 1;
  min-width: 0;
  background: #fff;
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
}

.qa-head {
  padding: 12px 18px;
  border-bottom: 1px solid #f0e8dc;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

.rag-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: linear-gradient(90deg, #4a554f, #5d6a63);
  color: #fff;
  font-size: 13px;
  padding: 4px 12px;
  border-radius: 14px;
}

.kb-status {
  display: flex;
  gap: 14px;
  color: #999;
  font-size: 12px;
}

.chat-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}

.chat-welcome {
  text-align: center;
  padding: 48px 20px;
}

.chat-welcome h2 {
  color: #2c2c2c;
  margin: 0 0 10px;
}

.chat-welcome p {
  color: #999;
  margin: 0 0 26px;
}

.recommend-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: center;
}

.chip {
  padding: 8px 16px;
  background: #fffdf7;
  border: 1px solid #c9ad6f;
  border-radius: 18px;
  color: #8a6d3b;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.chip:hover {
  background: #f3e7d0;
  border-color: #b59454;
}

.msg-row {
  display: flex;
  gap: 10px;
  margin-bottom: 18px;
  /* 视口外消息跳过渲染与布局，长历史会话首次渲染更快 */
  content-visibility: auto;
  contain-intrinsic-size: auto 100px;
}

.msg-row.user {
  flex-direction: row-reverse;
}

.avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 14px;
}

.msg-row.user .avatar {
  background: #b59454;
}

.msg-row.assistant .avatar {
  background: #4a554f;
}

.bubble {
  max-width: 76%;
  background: #f7f4ee;
  border-radius: 10px;
  padding: 12px 16px;
}

.msg-row.user .bubble {
  background: #f3e2d9;
}

.bubble-content {
  line-height: 1.8;
  font-size: 14px;
  word-break: break-word;
}

.bubble-content :deep(h3),
.bubble-content :deep(h4) {
  margin: 8px 0 4px;
  color: #2c2c2c;
}

/* AI 回答中的 Markdown 表格（博物典藏风） */
.bubble-content :deep(.md-table) {
  width: 100%;
  border-collapse: collapse;
  margin: 8px 0;
  font-size: 13px;
  background: #fffdf7;
}

.bubble-content :deep(.md-table th) {
  background: #f3ecdd;
  color: #3f4944;
  font-weight: 600;
  text-align: left;
  padding: 6px 10px;
  border: 1px solid #dcd3c0;
  white-space: nowrap;
}

.bubble-content :deep(.md-table td) {
  padding: 6px 10px;
  border: 1px solid #e6ddcb;
  color: #2c2c2c;
  line-height: 1.6;
}

.bubble-content :deep(.md-table tbody tr:hover) {
  background: #f9f4e8;
}

/* 思考中…：豆包官方同款流光渐变文字
   注意：内容经 v-html 注入，scoped 样式必须用 :deep() 才能命中，否则动画不生效（表现为静态文字） */
.bubble-content :deep(.typing) {
  font-size: 13px;
  font-weight: 500;
  background: linear-gradient(90deg, #b9a77e 30%, #4d3d1f 50%, #b9a77e 70%);
  background-size: 200% 100%;
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  animation: shimmer 1.8s linear infinite;
}

@keyframes shimmer {
  to { background-position: -200% 0; }
}

/* 思考过程折叠块样式已移除（思考过程不再展示） */

/* 打字光标：豆包式呼吸脉冲（柔和的透明度渐隐，而非生硬闪烁）——v-html 内容需 :deep() */
.bubble-content :deep(.cursor) {
  display: inline-block;
  color: #a0552f;
  animation: blink 1s ease-in-out infinite;
  font-weight: 700;
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}

/* 引用块出现时的淡入上浮（豆包输出元素入场效果） */
.citations {
  animation: blockIn 0.35s ease both;
}

@keyframes blockIn {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.citations {
  margin-top: 12px;
  border-top: 1px dashed #ddd0be;
  padding-top: 10px;
}

.cite-title {
  font-size: 12px;
  color: #999;
  margin-bottom: 8px;
}

.cite-item {
  background: #fff;
  border: 1px solid #eee0d0;
  border-radius: 8px;
  padding: 8px 10px;
  margin-bottom: 8px;
  font-size: 12px;
}

.cite-code {
  color: #4a554f;
  font-weight: 600;
  margin-right: 6px;
}

.cite-name {
  color: #444;
  margin-right: 8px;
}

.cite-field {
  color: #8a6d3b;
  margin-right: 8px;
}

.cite-rel {
  color: #6a7a6f;
}

.cite-excerpt {
  margin: 6px 0 0;
  color: #888;
  line-height: 1.6;
}

.chat-input {
  border-top: 1px solid #f0e8dc;
  padding: 14px 18px;
  display: flex;
  gap: 10px;
  align-items: flex-end;
}

.chat-input .el-input {
  flex: 1;
}

.send-btn {
  height: 42px;
}

@media (max-width: 900px) {
  .qa-page {
    flex-direction: column;
    height: auto;
  }

  .qa-side {
    width: 100%;
  }

  .chat-body {
    height: 400px;
  }
}
</style>

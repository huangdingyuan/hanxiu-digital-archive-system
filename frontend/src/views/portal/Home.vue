<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import request from '../../api'

const router = useRouter()

const overview = ref({})
const featured = ref([])

const entryCards = [
  { title: '工序档案', desc: '十二道核心工序全流程数字著录', icon: 'Notebook', path: '/archives', accent: '#4a554f' },
  { title: '针法图谱', desc: '数十种针法技法与纹样关联图谱', icon: 'Collection', path: '/archives?tab=needle', accent: '#b59454' },
  { title: '纹样库', desc: '历代经典纹样图像与色彩档案', icon: 'Picture', path: '/archives?tab=pattern', accent: '#6a7a6f' },
  { title: '智能问答', desc: '基于 RAG 检索增强的汉绣知识问答', icon: 'ChatDotRound', path: '/qa', accent: '#768a7f' }
]

// 轮播图：与 UI 原型横幅同风格的汉绣主题实景图
const slides = [
  {
    img: 'https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=Close-up%20of%20traditional%20Chinese%20Han%20embroidery%2C%20colorful%20peony%20and%20lotus%20flowers%20embroidered%20with%20glossy%20silk%20threads%20on%20beige%20linen%20fabric%2C%20vivid%20red%20pink%20green%20gold%20colors%2C%20delicate%20satin%20stitch%2C%20soft%20natural%20lighting%2C%20artisan%20handicraft%20photography%2C%20high%20detail&image_size=landscape_16_9',
    kicker: '荆楚汉韵 · 针黹传薪',
    title: '一针一线，织入数字档案',
    sub: '依据 WH/T 99—2023 著录标准，对汉绣十二道工序、针法与纹样进行结构化数字采集与著录',
    btn: '浏览工序档案',
    path: '/archives'
  },
  {
    img: 'https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=Traditional%20Chinese%20Han%20embroidery%20opera%20costume%20detail%2C%20magnificent%20golden%20dragon%20embroidered%20with%20couched%20gold%20thread%20on%20deep%20red%20silk%20fabric%2C%20traditional%20stage%20costume%20close-up%2C%20warm%20lighting%2C%20high%20detail%20photography&image_size=landscape_16_9',
    kicker: '戏服绣制 · 盘金技艺',
    title: '枝上生花，花上生叶',
    sub: '汉绣重色块对比、浓墨重彩，戏服龙纹盘金钉线技艺尽收档案影像之中',
    btn: '观赏多媒体资源',
    path: '/media'
  },
  {
    img: 'https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=Close-up%20of%20hands%20of%20a%20Chinese%20artisan%20embroidering%20double-sided%20embroidery%20on%20a%20wooden%20frame%20hoop%2C%20colorful%20silk%20threads%20and%20fine%20needle%2C%20traditional%20craft%20workshop%2C%20soft%20window%20light%2C%20shallow%20depth%20of%20field%2C%20high%20detail&image_size=landscape_16_9',
    kicker: '口传心授 · 数字传承',
    title: '让千年汉绣在问答中重现',
    sub: '基于 RAG 检索增强的智能问答，档案编号可溯源，传承技艺一问即答',
    btn: '体验智能问答',
    path: '/qa'
  }
]

const statItems = computed(() => [
  { label: '道工序', value: overview.value.process_count ?? 12 },
  { label: '种针法', value: overview.value.needle_count ?? 27 },
  { label: '组纹样', value: overview.value.pattern_count ?? 186 },
  { label: '位传承人', value: overview.value.inheritor_count ?? 14 },
  { label: '累计工时（小时）', value: overview.value.total_hours ?? 466 }
])

onMounted(async () => {
  try {
    const [ov, ps] = await Promise.all([
      request.get('/stats/overview'),
      request.get('/processes', { params: { page: 1, page_size: 6, status: 2 } })
    ])
    overview.value = ov.data || {}
    featured.value = (ps.data && ps.data.items) || []
  } catch (e) {
    /* 接口异常时展示默认值 */
  }
})
</script>

<template>
  <div class="home">
    <section class="hero">
      <el-carousel height="460px" :interval="5000" arrow="hover" indicator-position="">
        <el-carousel-item v-for="s in slides" :key="s.title">
          <div class="slide" :style="{ backgroundImage: `url(${s.img})` }">
            <div class="slide-mask"></div>
            <div class="slide-content">
              <p class="slide-kicker">{{ s.kicker }}</p>
              <h1 class="slide-title">{{ s.title }}</h1>
              <p class="slide-sub">{{ s.sub }}</p>
              <el-button round color="#4a554f" size="large" class="slide-btn" @click="router.push(s.path)">
                {{ s.btn }} →
              </el-button>
            </div>
          </div>
        </el-carousel-item>
      </el-carousel>
      <div class="hero-stats">
        <div v-for="s in statItems" :key="s.label" class="stat-item">
          <strong>{{ s.value }}</strong>
          <span>{{ s.label }}</span>
        </div>
      </div>
    </section>

    <section class="section">
      <h2 class="section-title"><span class="title-bar"></span>核心功能入口</h2>
      <div class="entry-grid">
        <div
          v-for="c in entryCards"
          :key="c.title"
          class="entry-card"
          :style="{ '--accent': c.accent }"
          @click="router.push(c.path)"
        >
          <el-icon :size="30" class="entry-icon"><component :is="c.icon" /></el-icon>
          <h3>{{ c.title }}</h3>
          <p>{{ c.desc }}</p>
          <span class="entry-go">进入 →</span>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title"><span class="title-bar"></span>精选工序档案</h2>
        <el-button text type="primary" @click="router.push('/archives')">查看全部 →</el-button>
      </div>
      <el-row :gutter="16">
        <el-col v-for="p in featured" :key="p.id" :xs="24" :sm="12" :md="8" style="margin-bottom: 16px">
          <div class="feature-card" @click="router.push('/archives')">
            <div class="feature-top">
              <span class="feature-code">{{ p.code }}</span>
              <el-tag v-if="p.status === 2" size="small" type="success">已校验</el-tag>
            </div>
            <h3>{{ p.name }}</h3>
            <p class="feature-meta">{{ p.category }} · {{ p.branch }} · 约 {{ p.est_hours }} 小时</p>
            <div class="feature-needles">
              <el-tag v-for="n in (p.needle_names || []).slice(0, 3)" :key="n" size="small" effect="plain">{{ n }}</el-tag>
              <el-tooltip
                v-if="(p.needle_names || []).length > 3"
                effect="dark"
                placement="top"
                :content="(p.needle_names || []).slice(3).join('、')"
              >
                <span class="more-tip">+{{ p.needle_names.length - 3 }}</span>
              </el-tooltip>
              <span v-if="!(p.needle_names || []).length" class="muted">暂无关联针法</span>
            </div>
          </div>
        </el-col>
      </el-row>
      <el-empty v-if="!featured.length" description="暂无已校验的工序档案" />
    </section>
  </div>
</template>

<style scoped>
.hero {
  background: linear-gradient(135deg, #3f4944 0%, #4a554f 50%, #5d6a63 100%);
  color: #f5efe1;
  overflow: hidden;
}

/* 轮播幻灯片：墨绿暗底 + 古铜金蒙版 */
.slide {
  height: 100%;
  background-size: cover;
  background-position: center;
  background-color: #3f4944;
  position: relative;
  display: flex;
  align-items: center;
}

.slide-mask {
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg,
    rgba(63, 73, 68, 0.82) 0%,
    rgba(74, 85, 79, 0.50) 45%,
    rgba(74, 85, 79, 0.12) 100%);
}

.slide-content {
  position: relative;
  z-index: 1;
  max-width: 1200px;
  width: 100%;
  margin: 0 auto;
  padding: 0 48px;
}

.slide-kicker {
  color: #c9ad6f;
  letter-spacing: 8px;
  font-size: 14px;
  margin: 0 0 14px;
  display: flex;
  align-items: center;
  gap: 12px;
}
.slide-kicker::before {
  content: '';
  width: 34px;
  height: 1px;
  background: linear-gradient(90deg, rgba(201, 173, 111, 0.2), #c9ad6f);
}

.slide-title {
  font-size: clamp(28px, 3.6vw, 44px);
  margin: 0 0 16px;
  letter-spacing: 3px;
  line-height: 1.25;
  font-family: 'Noto Serif SC', 'Source Han Serif SC', serif;
  text-shadow: 0 2px 12px rgba(0, 0, 0, 0.35);
}

.slide-sub {
  color: rgba(245, 239, 225, 0.85);
  margin: 0 0 26px;
  font-size: 15px;
  letter-spacing: 1px;
  max-width: 560px;
  line-height: 1.7;
  text-shadow: 0 1px 6px rgba(0, 0, 0, 0.3);
}

.slide-btn {
  font-weight: 500;
  letter-spacing: 2px;
  border: 1px solid #c9ad6f;
  color: #c9ad6f;
  background: transparent;
}
.slide-btn:hover {
  background: rgba(201, 173, 111, 0.15);
  color: #e3c884;
  border-color: #c9ad6f;
}

/* 印鉴式统计条 */
.hero-stats {
  max-width: 1200px;
  margin: 0 auto;
  background: rgba(63, 73, 68, 0.55);
  border: 1px solid rgba(201, 173, 111, 0.35);
  border-bottom: none;
  border-radius: 4px 4px 0 0;
  display: flex;
  flex-wrap: wrap;
}

.stat-item {
  flex: 1;
  min-width: 140px;
  padding: 18px 0 22px;
  border-right: 1px solid rgba(201, 173, 111, 0.18);
}
.stat-item:last-child { border-right: none; }

.stat-item strong {
  font-size: 30px;
  color: #c9ad6f;
  display: block;
  font-weight: 700;
  font-family: 'Noto Serif SC', serif;
}

.stat-item span {
  font-size: 13px;
  color: rgba(245, 239, 225, 0.82);
  letter-spacing: 2px;
}

.section {
  max-width: 1200px;
  margin: 0 auto;
  padding: 44px 24px 8px;
}

.section:last-child {
  padding-bottom: 52px;
}

.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.section-title {
  font-size: 22px;
  color: #2c2c2c;
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 0 0 20px;
  letter-spacing: 2px;
  font-family: 'Noto Serif SC', 'Source Han Serif SC', serif;
}

.title-bar {
  width: 3px;
  height: 20px;
  background: linear-gradient(#b59454, #c9ad6f);
  border-radius: 2px;
}

.entry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 16px;
}

.entry-card {
  background: #fffdf7;
  border-radius: 6px;
  padding: 24px;
  cursor: pointer;
  border-top: 3px solid var(--accent);
  border: 1px solid var(--hx-line-soft);
  border-top-width: 3px;
  box-shadow: 0 1px 3px rgba(63, 73, 68, 0.06);
  transition: all 0.25s;
}

.entry-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 10px 24px rgba(63, 73, 68, 0.12);
  border-color: var(--hx-gold-light);
}

.entry-icon {
  color: var(--accent);
  width: 46px;
  height: 46px;
  border-radius: 10px;
  background: rgba(181, 148, 84, 0.06);
  box-shadow: inset 0 0 0 1px rgba(181, 148, 84, 0.18);
  transition: transform .25s var(--hx-ease), background-color .25s var(--hx-ease);
}

.entry-card:hover .entry-icon {
  transform: translateY(-2px);
  background: rgba(181, 148, 84, 0.12);
}

.entry-card h3 {
  margin: 12px 0 6px;
  color: #2c2c2c;
  letter-spacing: 1px;
}

.entry-card p {
  color: #8a8a82;
  font-size: 13px;
  margin: 0 0 14px;
  min-height: 18px;
}

.entry-go {
  color: var(--hx-gold);
  font-size: 13px;
  font-weight: 500;
  letter-spacing: 2px;
  transition: letter-spacing .25s var(--hx-ease), color .2s;
}

.entry-card:hover .entry-go {
  letter-spacing: 4px;
  color: var(--hx-ink);
}

.feature-card {
  background: #fffdf7;
  border-radius: 6px;
  padding: 18px;
  cursor: pointer;
  border: 1px solid var(--hx-line-soft);
  box-shadow: 0 1px 3px rgba(63, 73, 68, 0.06);
  transition: all 0.25s;
  height: 100%;
}

.feature-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 10px 24px rgba(63, 73, 68, 0.12);
  border-color: var(--hx-gold-light);
}

.feature-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.feature-code {
  color: #b59454;
  font-size: 13px;
  font-weight: 500;
  letter-spacing: 2px;
}

.feature-card h3 {
  margin: 10px 0 6px;
  color: #2c2c2c;
  letter-spacing: 1px;
}

.feature-meta {
  color: #8a8a82;
  font-size: 13px;
  margin: 0 0 12px;
}

.feature-needles {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

/* 关联针法 +N 省略标记：悬停显示全部 */
.more-tip {
  cursor: help;
  color: #8a8a82;
  font-size: 12px;
  line-height: 20px;
}

.more-tip:hover {
  color: #b59454;
}

/* —— 响应式：窄屏保持信息层级，不出现横向溢出 —— */
@media (max-width: 900px) {
  .slide-content { padding: 0 28px; }
  .section { padding: 32px 16px 8px; }
  .hero-stats { border-radius: 0; }
}

@media (max-width: 640px) {
  :deep(.el-carousel__container) { height: 380px !important; }
  .slide-content { padding: 0 20px; }
  .slide-kicker { letter-spacing: 4px; font-size: 12px; }
  .slide-sub { font-size: 14px; }
  .stat-item { flex: 0 0 33.333%; min-width: 0; padding: 14px 0 16px; }
  .stat-item strong { font-size: 24px; }
  .stat-item span { font-size: 12px; letter-spacing: 1px; }
  .section-title { font-size: 19px; }
}
</style>

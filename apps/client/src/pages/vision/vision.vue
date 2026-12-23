<!--
  pages/vision/vision.vue：AI 拍照识景（多模态）。

  职责：拍照/选图 → Canvas 压缩成 ≤1024px JPEG → POST /api/ai/vision →
  展示匹配到的点位、置信度、线索与介绍；未匹配诚实提示换角度重拍。
  边界：只认当前上架的 16 个候选点位；图片不落盘（仅发送给识别接口）；
  手机需要 HTTPS 才能调用相机；支持相册选择。
-->
<template>
  <view class="page">
    <view class="hero">
      <text class="hero__eyebrow">AI · 拍照识景</text>
      <text class="hero__title">随手拍一张，让 AI 认出这是哪个研学点</text>
      <text class="hero__sub">拍建筑、石碑或现场标志：AI 从 16 个研学点里匹配，给出判断线索和两句话介绍。认不出来也会诚实说。</text>
    </view>

    <view class="shooter">
      <view class="shooter__btn" :class="{ 'shooter__btn--busy': loading }" @click="pickPhoto">
        {{ loading ? 'AI 正在看图…' : '📷 拍照 / 从相册选择' }}
      </view>
      <text class="shooter__hint">照片只会在本地压缩后发送给服务端 AI 识别；每次识别计入 AI 额度（10 次/分钟）。</text>
    </view>

    <view v-if="preview" class="preview">
      <image class="preview__img" :src="preview" mode="aspectFill" />
      <text class="preview__tag">我拍的照片</text>
    </view>

    <view v-if="loading" class="state">
      <text class="state__title">🔍 AI 正在看照片里的建筑、文字与细节…</text>
      <text class="state__sub">通常需要几秒钟，请稍候</text>
    </view>
    <view v-else-if="errorText" class="state state--error">
      <text class="state__title">{{ errorText }}</text>
      <text class="state__retry" @click="pickPhoto">换一张 / 重试</text>
    </view>
    <view v-else-if="result && !result.matched" class="state state--miss">
      <text class="state__title">🤔 没有认出是哪个研学点</text>
      <text class="state__sub">{{ result.message || '换个角度或更清晰的照片再试试。' }}</text>
      <text class="state__tip">小提示：让主体占画面大部分、拍清楚正面与标识，避免逆光或只拍局部。</text>
      <text class="state__retry" @click="pickPhoto">📷 再拍一张</text>
    </view>

    <view v-else-if="result && result.matched" class="match">
      <view class="match__head">
        <text class="match__badge">✅ 认出来了 · 置信度 {{ Math.round((result.confidence || 0) * 100) }}%</text>
        <text class="match__name">{{ result.spot_name }}</text>
        <text class="match__meta">{{ result.spot.district }} · {{ result.spot.category }}</text>
      </view>
      <view class="match__block">
        <text class="match__label">AI 看到的线索</text>
        <text class="match__text">{{ result.evidence }}</text>
      </view>
      <view class="match__block">
        <text class="match__label">给你讲两句</text>
        <text class="match__text">{{ result.intro }}</text>
      </view>
      <view class="match__actions">
        <view class="btn btn--primary" @click="openSpot">查看点位详情 →</view>
        <view class="btn" @click="openMap">🗺 在地图上定位这个点</view>
        <view class="btn" @click="pickPhoto">📷 再拍一张</view>
      </view>
      <text class="match__foot">识别结果仅供研学参考，请以现场标识、讲解牌与老师讲解为准。</text>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onUnload } from '@dcloudio/uni-app'
import { recognizeSpot } from '../../api/index.js'

const preview = ref('')
const loading = ref(false)
const errorText = ref('')
const result = ref(null)
let reqSeq = 0

function compressImage(file) {
  return new Promise((resolve, reject) => {
    if (typeof document === 'undefined' || typeof Image === 'undefined') {
      reject(new Error('当前环境不支持图片处理，请在 H5 中打开'))
      return
    }
    const url = URL.createObjectURL(file)
    const image = new Image()
    image.onload = () => {
      try {
        const sourceW = image.naturalWidth || image.width
        const sourceH = image.naturalHeight || image.height
        if (!sourceW || !sourceH) throw new Error('图片尺寸无效')
        const maxSide = 1024
        const scale = Math.min(1, maxSide / Math.max(sourceW, sourceH))
        const w = Math.max(1, Math.round(sourceW * scale))
        const h = Math.max(1, Math.round(sourceH * scale))
        const canvas = document.createElement('canvas')
        canvas.width = w
        canvas.height = h
        const ctx = canvas.getContext('2d')
        ctx.fillStyle = '#ffffff'
        ctx.fillRect(0, 0, w, h)
        ctx.drawImage(image, 0, 0, w, h)
        const dataUrl = canvas.toDataURL('image/jpeg', 0.82)
        URL.revokeObjectURL(url)
        resolve(dataUrl)
      } catch (error) {
        URL.revokeObjectURL(url)
        reject(error)
      }
    }
    image.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('图片无法读取，请换一张 JPG / PNG 照片'))
    }
    image.src = url
  })
}

async function handleFile(file) {
  if (!file) return
  if (file.type && !file.type.startsWith('image/')) {
    uni.showToast({ title: '请选择一张图片', icon: 'none' })
    return
  }
  if (loading.value) return
  const seq = ++reqSeq
  loading.value = true
  errorText.value = ''
  result.value = null
  try {
    const dataUrl = await compressImage(file)
    if (seq !== reqSeq) return
    preview.value = dataUrl
    const data = await recognizeSpot(dataUrl, { showError: false })
    if (seq !== reqSeq) return
    result.value = data
  } catch (error) {
    if (seq !== reqSeq) return
    errorText.value = error?.message || '识别失败，请稍后再试'
  } finally {
    if (seq === reqSeq) loading.value = false
  }
}

function pickPhoto() {
  if (loading.value) return
  if (typeof document === 'undefined') {
    uni.showToast({ title: '请在 H5 中拍照或选图', icon: 'none' })
    return
  }
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'image/*'
  input.setAttribute('capture', 'environment')
  input.style.display = 'none'
  input.onchange = () => {
    const file = input.files && input.files[0]
    input.remove()
    if (file) handleFile(file)
  }
  document.body.appendChild(input)
  input.click()
}

function openSpot() {
  if (!result.value?.spot_id) return
  uni.navigateTo({ url: `/pages/spots/detail?id=${result.value.spot_id}` })
}

function openMap() {
  if (!result.value?.spot_id) return
  if (typeof window !== 'undefined' && window.location) {
    window.location.href = `/static/map/index.html?spot_id=${result.value.spot_id}`
    return
  }
  uni.showToast({ title: '请在 H5 中打开研学地图', icon: 'none' })
}

onUnload(() => {
  reqSeq += 1
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 18px 16px 44px;
  box-sizing: border-box;
  background: #f7f3ea;
}
.hero {
  padding: 20px 18px;
  border-radius: 18px;
  background: linear-gradient(135deg, #0b3c5d, #1f7a6e);
}
.hero__eyebrow {
  display: block;
  color: #e9c46a;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
.hero__title {
  display: block;
  margin-top: 8px;
  color: #f7f3ea;
  font-size: 24px;
  font-weight: 700;
  line-height: 1.45;
  font-family: "Songti SC", serif;
}
.hero__sub {
  display: block;
  margin-top: 8px;
  color: #cfe3dc;
  font-size: 12px;
  line-height: 1.7;
}
.shooter {
  margin-top: 14px;
  padding: 16px;
  background: #fff;
  border-radius: 16px;
  text-align: center;
}
.shooter__btn {
  padding: 14px 12px;
  border-radius: 13px;
  background: #0b3c5d;
  color: #f7f3ea;
  font-size: 16px;
  font-weight: 700;
}
.shooter__btn--busy {
  opacity: 0.6;
}
.shooter__hint {
  display: block;
  margin-top: 10px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.6;
}
.preview {
  margin-top: 14px;
  background: #fff;
  border-radius: 16px;
  padding: 10px;
  position: relative;
}
.preview__img {
  display: block;
  width: 100%;
  height: 220px;
  border-radius: 12px;
  background: #ece7db;
}
.preview__tag {
  position: absolute;
  left: 20px;
  top: 20px;
  padding: 4px 9px;
  border-radius: 999px;
  background: rgba(11, 60, 93, 0.82);
  color: #fff;
  font-size: 11px;
  font-weight: 700;
}
.state {
  margin-top: 14px;
  padding: 18px 16px;
  background: #fff;
  border-radius: 16px;
  text-align: center;
}
.state--error {
  border: 1px solid #fecaca;
  background: #fff7f5;
}
.state__title {
  display: block;
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.6;
}
.state--error .state__title {
  color: #b91c1c;
}
.state__sub {
  display: block;
  margin-top: 6px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.7;
}
.state__tip {
  display: block;
  margin-top: 8px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.6;
}
.state__retry {
  display: inline-block;
  margin-top: 12px;
  padding: 9px 16px;
  border-radius: 999px;
  background: #eef4f1;
  color: #1f7a6e;
  font-size: 13px;
  font-weight: 700;
}
.match {
  margin-top: 14px;
  padding: 16px;
  background: #fff;
  border-radius: 16px;
}
.match__head {
  padding-bottom: 12px;
  border-bottom: 1px dashed #e5e0d5;
}
.match__badge {
  display: inline-block;
  padding: 4px 9px;
  border-radius: 999px;
  background: #e8f5ee;
  color: #1f7a6e;
  font-size: 11px;
  font-weight: 700;
}
.match__name {
  display: block;
  margin-top: 8px;
  color: #0b3c5d;
  font-size: 26px;
  font-weight: 700;
  font-family: "Songti SC", serif;
}
.match__meta {
  display: block;
  margin-top: 4px;
  color: #1f7a6e;
  font-size: 12px;
}
.match__block {
  margin-top: 12px;
  padding: 11px 12px;
  border-radius: 12px;
  background: #f8f5ee;
}
.match__label {
  display: block;
  color: #9ca3af;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.05em;
}
.match__text {
  display: block;
  margin-top: 5px;
  color: #374151;
  font-size: 14px;
  line-height: 1.75;
}
.match__actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 14px;
}
.btn {
  padding: 12px 14px;
  border-radius: 12px;
  text-align: center;
  background: #f7f3ea;
  color: #0b3c5d;
  font-size: 14px;
  font-weight: 700;
}
.btn--primary {
  background: #0b3c5d;
  color: #f7f3ea;
}
.match__foot {
  display: block;
  margin-top: 10px;
  color: #9ca3af;
  font-size: 11px;
  line-height: 1.6;
}
</style>

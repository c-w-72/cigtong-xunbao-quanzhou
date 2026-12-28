<!--
  pages/checkin/checkin.vue：盖章打卡页。

  职责：拿浏览器/H5 定位（失败可手动填或一键用点位坐标模拟），调 POST /api/checkins；
  成功展示距离与半径，失败把后端返回的「实际距离 + 半径」原样显示。
  依赖：api/index.js 的 fetchSpotDetail/createCheckin/fetchMyCheckins。
  路由参数：id（点位 id）。

  说明：浏览器定位只在 localhost 或 HTTPS 可用，答辩现场用「用点位坐标模拟」兜底。
-->
<template>
  <view class="page">
    <view v-if="state === 'loading'" class="tip">加载中…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text>
      <text class="tip__retry" @click="load">重试</text>
    </view>

    <view v-else-if="spot.id" class="card">
      <image class="card__cover" :src="spot.image" mode="aspectFill" />
      <text class="card__name">{{ spot.name }}</text>
      <text class="card__meta">{{ spot.district }} · 半径 {{ radius }} 米内可盖章</text>

      <view class="coords">
        <view class="coords__row">
          <text class="coords__k">纬度</text>
          <input v-model="lat" class="coords__input" type="digit" placeholder="如 24.957" />
        </view>
        <view class="coords__row">
          <text class="coords__k">经度</text>
          <input v-model="lng" class="coords__input" type="digit" placeholder="如 118.674" />
        </view>
      </view>

      <view class="observe">
        <text class="observe__label">行中观察笔记（可选，会进入报告素材）</text>
        <textarea
          v-model="note"
          class="observe__input"
          maxlength="500"
          placeholder="我看到了什么？发现了什么小细节？"
          :disabled="submitting"
        />
        <view class="observe__row">
          <view class="observe__photo-btn" @click="choosePhoto">📷 {{ photoUrl ? '更换观察照片' : '添加观察照片（可选）' }}</view>
          <text v-if="photoUploading" class="observe__uploading">上传中…</text>
          <view v-if="photoUrl" class="observe__thumb-wrap">
            <image class="observe__thumb" :src="photoUrl" mode="aspectFill" />
            <text class="observe__remove" @click="removePhoto">移除</text>
          </view>
        </view>
        <text v-if="photoError" class="observe__error">{{ photoError }}</text>
      </view>

      <view class="btns">
        <button class="btn btn--ghost" :disabled="locating" @click="locate">
          {{ locating ? '定位中…' : '获取当前位置' }}
        </button>
        <button class="btn btn--ghost" @click="simulate">用点位坐标模拟</button>
      </view>

      <button class="btn btn--primary btn--block" :disabled="submitting" @click="submit">
        {{ submitting ? '盖章中…' : '确认盖章' }}
      </button>

      <view v-if="result" class="result" :class="result.ok ? 'is-ok' : 'is-fail'">
        <text class="result__title">{{ result.ok ? '盖章成功 🎉' : '还没到盖章范围' }}</text>
        <text class="result__text">{{ result.text }}</text>
      </view>
    </view>

    <view class="history">
      <text class="history__title">我盖过的章（{{ history.length }}）</text>
      <view v-for="item in history" :key="item.id" class="history__item">
        <text class="history__spot">{{ item.spot_name }}</text>
        <text class="history__time">{{ item.checkin_time }} · {{ item.distance_m }} m</text>
        <text v-if="item.note" class="history__note">📝 {{ item.note }}</text>
      </view>
      <text v-if="!history.length" class="history__empty">还没有盖章记录，选一个点位试试。</text>
    </view>
  </view>
</template>

<script setup>
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { createCheckin, fetchMyCheckins, fetchSpotDetail } from '../../api/index.js'
import { BASE_URL } from '../../utils/request.js'
import { getDeviceId } from '../../utils/device.js'

const spotId = ref(0)
const spot = ref({})
const lat = ref('')
const lng = ref('')
const radius = ref(500)
const locating = ref(false)
const submitting = ref(false)
const state = ref('loading')
const errorText = ref('')
const result = ref(null)
const history = ref([])
const note = ref('')
const photoUrl = ref('')
const photoUploading = ref(false)
const photoError = ref('')

async function load() {
  state.value = 'loading'
  try {
    const data = await fetchSpotDetail(spotId.value, { showError: false })
    spot.value = data
    lat.value = String(data.lat)
    lng.value = String(data.lng)
    uni.setNavigationBarTitle({ title: `盖章 · ${data.name}` })
    state.value = 'ok'
  } catch (error) {
    state.value = 'error'
    errorText.value = error?.message || '点位加载失败'
  }
}

async function loadHistory() {
  try {
    const data = await fetchMyCheckins({ page_size: 20 })
    history.value = data.list
  } catch {
    // 历史失败不阻塞盖章
  }
}

function locate() {
  locating.value = true
  uni.getLocation({
    // 库内点位坐标与 CSV 均为 WGS84；这里也按 WGS84 取，避免 GCJ02 偏移把 500 米半径算歪
    // （若某个端只返回 GCJ02，应先转换为 WGS84 再提交，后端只认 WGS84）
    type: 'wgs84',
    success(res) {
      lat.value = String(res.latitude.toFixed(6))
      lng.value = String(res.longitude.toFixed(6))
      uni.showToast({ title: '已获取当前位置', icon: 'none' })
    },
    fail() {
      uni.showToast({ title: '定位失败，请手动填写或模拟坐标', icon: 'none' })
      result.value = {
        ok: false,
        text: '定位权限未开启或被拒绝：可在浏览器地址栏/站点设置中允许定位后重试；也可手动填写坐标，或点「用点位坐标模拟」完成现场演示。'
      }
    },
    complete() {
      locating.value = false
    }
  })
}

function simulate() {
  lat.value = String(spot.value.lat)
  lng.value = String(spot.value.lng)
  uni.showToast({ title: '已填入点位坐标', icon: 'none' })
}

function choosePhoto() {
  if (photoUploading.value) return
  photoError.value = ''
  uni.chooseImage({
    count: 1,
    sizeType: ['compressed'],
    sourceType: ['album', 'camera'],
    success(res) {
      const path = res.tempFilePaths?.[0] || res.tempFiles?.[0]?.path
      if (path) uploadPhoto(path)
    },
    fail(error) {
      const message = String(error?.errMsg || '')
      if (/auth|denied|permission/i.test(message)) {
        photoError.value = '相机/相册权限被拒绝：请在浏览器站点设置中允许相机权限，或直接跳过照片继续打卡'
      }
      uni.showToast({ title: '未选择照片，可跳过照片继续打卡', icon: 'none' })
    }
  })
}

function uploadPhoto(filePath) {
  photoUploading.value = true
  uni.uploadFile({
    url: `${BASE_URL}/checkins/photo`,
    filePath,
    name: 'file',
    header: { 'X-Device-Id': getDeviceId() },
    success(res) {
      let body = null
      try {
        body = typeof res.data === 'string' ? JSON.parse(res.data) : res.data
      } catch {
        body = null
      }
      if (body && body.code === 0 && body.data && body.data.url) {
        photoUrl.value = body.data.url
        photoError.value = ''
      } else {
        photoError.value = (body && body.message) || '照片上传失败，可跳过照片继续打卡'
      }
    },
    fail() {
      photoError.value = '照片上传失败，请检查网络；可跳过照片继续打卡'
    },
    complete() {
      photoUploading.value = false
    }
  })
}

function removePhoto() {
  photoUrl.value = ''
  photoError.value = ''
}

async function submit() {
  const latNum = Number(lat.value)
  const lngNum = Number(lng.value)
  if (!Number.isFinite(latNum) || !Number.isFinite(lngNum)) {
    uni.showToast({ title: '请填写有效坐标', icon: 'none' })
    return
  }
  if (photoUploading.value) {
    uni.showToast({ title: '照片正在上传，请稍候', icon: 'none' })
    return
  }
  submitting.value = true
  result.value = null
  try {
    const data = await createCheckin({
      spot_id: spotId.value,
      lat: latNum,
      lng: lngNum,
      note: note.value.trim(),
      photo: photoUrl.value
    })
    radius.value = data.radius_m
    result.value = {
      ok: true,
      text: `距离 ${data.distance_m} 米，在 ${data.radius_m} 米半径内，护照已盖上一枚章。`
    }
    note.value = ''
    photoUrl.value = ''
    await loadHistory()
  } catch (error) {
    if (error?.data && typeof error.data.distance_m === 'number') {
      radius.value = error.data.radius_m
      result.value = {
        ok: false,
        text: `当前距离 ${error.data.distance_m} 米，超出 ${error.data.radius_m} 米半径，再走近一点。`
      }
    } else {
      result.value = { ok: false, text: error?.message || '盖章失败，请稍后重试' }
    }
  } finally {
    submitting.value = false
  }
}

onLoad((query) => {
  spotId.value = Number(query?.id || 0)
  load()
  loadHistory()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 20px 18px 40px;
  box-sizing: border-box;
  background: #f7f3ea;
}

.card {
  background: #fff;
  border-radius: 16px;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card__cover {
  width: 100%;
  height: 150px;
  border-radius: 12px;
  background: #e5e0d5;
}

.card__name {
  color: #0b3c5d;
  font-size: 22px;
  font-weight: 700;
  font-family: "Songti SC", serif;
}

.card__meta {
  color: #2a9d8f;
  font-size: 13px;
}

.coords {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.coords__row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.coords__k {
  width: 48px;
  color: #9ca3af;
  font-size: 13px;
}

.coords__input {
  flex: 1;
  height: 40px;
  padding: 0 12px;
  background: #f7f3ea;
  border-radius: 10px;
  font-size: 14px;
  color: #374151;
}

.btns {
  display: flex;
  gap: 10px;
}

.btn {
  margin: 0;
  padding: 0;
  height: 44px;
  line-height: 44px;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 600;
  border: none;
}

.btn--ghost {
  flex: 1;
  background: #f7f3ea;
  color: #0b3c5d;
  border: 1px solid #e0dacd;
}

.btn--primary {
  background: #0b3c5d;
  color: #f7f3ea;
}

.btn--block {
  width: 100%;
}

.result {
  padding: 12px 14px;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.result.is-ok {
  background: #f0fbf4;
  border: 1px solid #b7e4c7;
}

.result.is-fail {
  background: #fff6f2;
  border: 1px solid #f4c7b5;
}

.result__title {
  font-size: 14px;
  font-weight: 700;
  color: #0b3c5d;
}

.result__text {
  font-size: 13px;
  color: #4b5563;
  line-height: 1.6;
}

.history {
  margin-top: 18px;
  background: #fff;
  border-radius: 16px;
  padding: 16px;
}

.history__title {
  display: block;
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
  margin-bottom: 10px;
}

.history__item {
  padding: 10px 0;
  border-bottom: 1px solid #f1ece1;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.history__spot {
  color: #374151;
  font-size: 14px;
}

.history__time {
  color: #9ca3af;
  font-size: 12px;
}

.history__empty {
  color: #9ca3af;
  font-size: 13px;
}

.tip {
  padding: 16px;
  background: #fff;
  border-radius: 14px;
  color: #4b5563;
  font-size: 14px;
}

.tip--error {
  display: flex;
  justify-content: space-between;
  border: 1px solid #f3b5ad;
  background: #fff5f4;
}

.tip__retry {
  color: #e76f51;
  font-weight: 700;
}
.observe { margin-top: 12px; padding: 12px; border-radius: 13px; background: #fffaf0; border: 1px solid #eadfca; }
.observe__label { display: block; color: #0b3c5d; font-size: 12px; font-weight: 700; margin-bottom: 6px; }
.observe__input { width: 100%; min-height: 72px; padding: 8px 10px; border-radius: 10px; background: #fff; border: 1px solid #e7dfd2; color: #374151; font-size: 13px; line-height: 1.6; box-sizing: border-box; }
.observe__row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
.observe__photo-btn { padding: 7px 11px; border-radius: 999px; background: #fff; border: 1px solid #d9ceb9; color: #8a5a2a; font-size: 12px; font-weight: 600; }
.observe__uploading { font-size: 11px; color: #1f7a6e; }
.observe__thumb-wrap { display: flex; align-items: center; gap: 7px; }
.observe__thumb { width: 52px; height: 52px; border-radius: 8px; }
.observe__remove { color: #b45309; font-size: 11px; text-decoration: underline; }
.observe__error { display: block; margin-top: 6px; color: #b91c1c; font-size: 11px; line-height: 1.5; }
.history__note { display: block; margin-top: 4px; color: #7c5b32; font-size: 11.5px; line-height: 1.55; }
</style>

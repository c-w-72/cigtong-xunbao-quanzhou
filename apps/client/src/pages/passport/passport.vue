<!--
  pages/passport/passport.vue：研学护照。

  职责：改昵称；展示印章墙（已盖章点位）、收藏列表；点印章跳点位详情。
  依赖：api/index.js 的 fetchMe/updateMe/fetchMyCheckins/fetchFavorites。
-->
<template>
  <view class="page">
    <view v-if="state === 'loading'" class="tip">加载中…</view>
    <view v-else-if="state === 'error'" class="tip tip--error">
      <text>{{ errorText }}</text>
      <text class="tip__retry" @click="load">重试</text>
    </view>
    <template v-else>
    <view class="profile">
      <view class="profile__avatar">{{ (me.nickname || '研').slice(0, 1) }}</view>
      <view class="profile__info">
        <text class="profile__name">{{ me.nickname || '研学同学' }}</text>
        <text class="profile__meta">设备号 {{ me.device_id || '—' }} · 加入于 {{ (me.create_time || '').slice(0, 10) }}</text>
      </view>
      <text class="profile__edit" @click="rename">改昵称</text>
    </view>

    <view class="stats">
      <view class="stat">
        <text class="stat__num">{{ stampedCount }}</text>
        <text class="stat__label">已盖章</text>
      </view>
      <view class="stat">
        <text class="stat__num">{{ favorites.length }}</text>
        <text class="stat__label">已收藏</text>
      </view>
      <view class="stat">
        <text class="stat__num">{{ progress }}%</text>
        <text class="stat__label">通关进度</text>
      </view>
    </view>

    <view class="section">
      <text class="section__title">印章墙</text>
      <view v-if="!checkins.length" class="empty">还没有印章。去点位现场，500 米内就能盖一枚。</view>
      <view v-else class="stamps">
        <view
          v-for="item in checkins"
          :key="item.id"
          class="stamp"
          @click="openSpot(item.spot_id)"
        >
          <text class="stamp__seal">泉</text>
          <text class="stamp__name">{{ item.spot_name }}</text>
          <text class="stamp__time">{{ (item.checkin_time || '').slice(5, 16) }}</text>
        </view>
      </view>
    </view>

    <view class="section">
      <text class="section__title">心愿收藏</text>
      <view v-if="!favorites.length" class="empty">还没有收藏，点位详情里点「收藏」即可加入。</view>
      <view v-for="item in favorites" :key="item.spot_id" class="fav" @click="openSpot(item.spot_id)">
        <image class="fav__cover" :src="item.image" mode="aspectFill" />
        <view class="fav__body">
          <text class="fav__name">{{ item.name }}</text>
          <text class="fav__meta">{{ item.district }} · {{ item.category }}</text>
        </view>
        <text class="fav__arrow">›</text>
      </view>
    </view>

    <view class="footer">
      <text class="footer__text">带着护照走完三条路线，就是一份属于你的泉州世遗研学记录。</text>
    </view>
    </template>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { fetchFavorites, fetchMe, fetchMyCheckins, fetchSpots, updateMe } from '../../api/index.js'

const me = reactive({ nickname: '', device_id: '', create_time: '' })
const checkins = ref([])
const favorites = ref([])
const totalSpots = ref(0)
const state = ref('loading')
const errorText = ref('')

// 通关按「去重点位」算：同一点位重复盖章不重复计入进度
const stampedCount = computed(() => new Set(checkins.value.map((item) => item.spot_id)).size)
// 目标点位数取自接口（当前上架点位数），不再写死 10，后台新增点位后自动同步
const progress = computed(() => {
  if (!totalSpots.value) return 0
  return Math.min(100, Math.round((stampedCount.value / totalSpots.value) * 100))
})

async function load() {
  state.value = 'loading'
  errorText.value = ''
  try {
    const [profile, mine, favs, spots] = await Promise.all([
      fetchMe({ showError: false }),
      fetchMyCheckins({ page_size: 50 }, { showError: false }),
      fetchFavorites({ showError: false }),
      fetchSpots({ page_size: 1 }, { showError: false })
    ])
    Object.assign(me, profile)
    checkins.value = mine.list
    favorites.value = favs.list
    totalSpots.value = spots.total || 0
    state.value = 'ready'
  } catch (error) {
    // 失败用页内错误态 + 重试，不弹重复 toast
    state.value = 'error'
    errorText.value = error?.message || '护照加载失败'
  }
}

function rename() {
  uni.showModal({
    title: '修改昵称',
    editable: true,
    placeholderText: '1—50 个字符',
    content: me.nickname || '',
    success: async (res) => {
      if (!res.confirm) return
      const nickname = String(res.content || '').trim()
      if (!nickname) {
        uni.showToast({ title: '昵称不能为空', icon: 'none' })
        return
      }
      try {
        const profile = await updateMe({ nickname })
        Object.assign(me, profile)
        uni.showToast({ title: '昵称已更新', icon: 'none' })
      } catch {
        // 统一错误提示
      }
    }
  })
}

function openSpot(id) {
  uni.navigateTo({ url: `/pages/spots/detail?id=${id}` })
}

onShow(load)
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24px 18px 40px;
  box-sizing: border-box;
  background: #f7f3ea;
}

.tip {
  padding: 18px;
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

.profile {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  background: #0b3c5d;
  border-radius: 16px;
}

.profile__avatar {
  width: 52px;
  height: 52px;
  border-radius: 16px;
  background: #e76f51;
  color: #fff;
  font-size: 22px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.profile__info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.profile__name {
  color: #f7f3ea;
  font-size: 18px;
  font-weight: 700;
}

.profile__meta {
  color: #a9c6d6;
  font-size: 11px;
}

.profile__edit {
  color: #e9c46a;
  font-size: 13px;
  font-weight: 700;
}

.stats {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}

.stat {
  flex: 1;
  padding: 14px 12px;
  background: #fff;
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat__num {
  color: #0b3c5d;
  font-size: 20px;
  font-weight: 700;
}

.stat__label {
  color: #6b7280;
  font-size: 12px;
}

.section {
  margin-top: 20px;
}

.section__title {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
  margin-bottom: 12px;
}

.empty {
  padding: 16px;
  background: #fff;
  border-radius: 12px;
  color: #9ca3af;
  font-size: 13px;
  line-height: 1.7;
}

.stamps {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.stamp {
  width: calc(33.33% - 7px);
  box-sizing: border-box;
  padding: 12px 8px;
  background: #fff;
  border: 1px dashed #c9b48a;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.stamp__seal {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: #c0392b;
  color: #fff;
  font-size: 16px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.stamp__name {
  color: #374151;
  font-size: 12px;
  text-align: center;
}

.stamp__time {
  color: #b8b2a6;
  font-size: 10px;
}

.fav {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px;
  background: #fff;
  border-radius: 12px;
  margin-bottom: 10px;
}

.fav__cover {
  width: 56px;
  height: 56px;
  border-radius: 10px;
  background: #e5e0d5;
}

.fav__body {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.fav__name {
  color: #0b3c5d;
  font-size: 15px;
  font-weight: 700;
}

.fav__meta {
  color: #9ca3af;
  font-size: 12px;
}

.fav__arrow {
  color: #b8b2a6;
  font-size: 22px;
}

.footer {
  margin-top: 26px;
}

.footer__text {
  color: #9ca3af;
  font-size: 12px;
  line-height: 1.7;
}
</style>

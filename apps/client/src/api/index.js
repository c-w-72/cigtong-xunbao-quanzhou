/**
 * 学生端接口封装：所有页面只调这里的函数，不直接写 uni.request。
 *
 * 路径与后端 /api 一一对应；返回值已经是统一结构里的 data。
 * 依赖：utils/request.js（get/post/put/del）。
 */

import { get, post, put, del } from '../utils/request'

// ---------- 点位 ----------

/** 上架点位分页。@param {{page?:number,page_size?:number,keyword?:string,district?:string,category?:string,recommend?:0|1}} params */
export function fetchSpots(params = {}) {
  return get('/spots', { page: 1, page_size: 50, ...params })
}

/** 点位详情（含 guides 与 is_favorite）。@param {number} id */
export function fetchSpotDetail(id) {
  return get(`/spots/${id}`)
}

/** 某点位的讲解词分页。@param {number} id */
export function fetchSpotGuides(id, params = {}) {
  return get(`/spots/${id}/guides`, { page: 1, page_size: 50, ...params })
}

// ---------- 收藏 ----------

export function fetchFavorites() {
  return get('/favorites')
}

export function addFavorite(spotId) {
  return post('/favorites', { spot_id: spotId })
}

export function removeFavorite(spotId) {
  return del(`/favorites/${spotId}`)
}

// ---------- 盖章 ----------

/** 半径内盖章；超半径时后端返回 400，错误里带 data.distance_m。 */
export function createCheckin(payload) {
  return post('/checkins', payload, { showError: false })
}

export function fetchMyCheckins(params = {}) {
  return get('/checkins/mine', { page: 1, page_size: 50, ...params })
}

// ---------- 个人资料 ----------

export function fetchMe() {
  return get('/me')
}

export function updateMe(payload) {
  return put('/me', payload)
}

// ---------- AI 小导游 ----------

export function fetchAiWelcome(spotId) {
  return get('/ai/welcome', spotId ? { spot_id: spotId } : null)
}

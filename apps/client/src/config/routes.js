/**
 * 三条研学路线的静态配置。
 *
 * 为什么放前端：路线是「给学生看的组织方式」，不新增数据库表、不改 36 条接口，
 * 用 sort_order 与区县把现有点位串成主题线路，改文案不需要动后端。
 * 每条线路的 spotIds 必须与 data/scenic_spots.csv 中的点位对应，改点位记得同步这里。
 */

export const ROUTES = [
  {
    id: 'bridge',
    title: '海丝桥梁线',
    subtitle: '看工程智慧：一座桥怎么把江海连接起来',
    color: '#0B3C5D',
    accent: '#2A9D8F',
    keywords: ['桥梁', '码头', '航标'],
    spotIds: [83, 2, 3, 4],
    mission: '找出洛阳桥的筏形基础，数一数桥面石梁的接缝',
    tips: '建议上午去，光线斜照时能看清桥墩与牡蛎附着'
  },
  {
    id: 'faith',
    title: '多元信仰线',
    subtitle: '一条街上的佛教、伊斯兰教与民间信仰',
    color: '#7C3E2D',
    accent: '#E9C46A',
    keywords: ['寺院', '宫庙'],
    spotIds: [8, 9, 5, 6],
    mission: '对比开元寺与清净寺的建筑差异，各记下一个细节',
    tips: '进宗教场所请保持安静，拍摄前先看现场提示'
  },
  {
    id: 'town',
    title: '古城生活线',
    subtitle: '从蟳埔簪花围到九日山祈风石刻',
    color: '#2A6F4E',
    accent: '#E76F51',
    keywords: ['村落', '石刻'],
    spotIds: [7, 10],
    mission: '问一位当地居民：这里的海丝故事，你会怎么讲给外地朋友听',
    tips: '村落里请尊重居民生活，不随意进入私人院落'
  }
]

/**
 * 按路线把点位分好组，供首页渲染。
 * @param {Array<{id:number}>} spots 已上架点位列表
 * @returns {Array} 每条路线带 spots 数组（只保留实际存在的点位）
 */
export function groupSpotsByRoute(spots) {
  const byId = new Map(spots.map((spot) => [spot.id, spot]))
  return ROUTES.map((route) => ({
    ...route,
    spots: route.spotIds.map((id) => byId.get(id)).filter(Boolean)
  }))
}

/**
 * 找某个点位所属的路线（详情页用来显示「属于哪条线」）。
 * @param {number} spotId 点位 id
 * @returns {object|undefined}
 */
export function findRouteBySpot(spotId) {
  return ROUTES.find((route) => route.spotIds.includes(spotId))
}

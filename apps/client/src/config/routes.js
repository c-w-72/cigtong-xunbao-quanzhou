/**
 * 三条研学路线的静态配置。
 *
 * 为什么放前端：路线是「给学生看的组织方式」，不新增数据库表、不改 36 条接口，
 * 用点位名称把现有点位串成主题线路，改文案不需要动后端。
 *
 * 为什么用名称而不是 id：scenic_spot 的主键是自增值，重新导入后 id 会变（本机洛阳桥是 83，
 * 换台机器可能就是 1）。按 name 匹配才可移植；名称与 data/scenic_spots.csv 的 name 列一致。
 */

export const ROUTES = [
  {
    id: 'bridge',
    title: '海丝桥梁线',
    subtitle: '看工程智慧：一座桥怎么把江海连接起来',
    color: '#0B3C5D',
    accent: '#2A9D8F',
    keywords: ['桥梁', '码头', '航标'],
    spotNames: ['洛阳桥', '六胜塔', '江口码头', '石湖码头'],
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
    spotNames: ['开元寺', '清净寺', '天后宫', '真武庙'],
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
    spotNames: ['蟳埔民俗村', '九日山祈风石刻'],
    mission: '问一位当地居民：这里的海丝故事，你会怎么讲给外地朋友听',
    tips: '村落里请尊重居民生活，不随意进入私人院落'
  }
]

/**
 * 未编入三条主题路线的点位，统一收进「更多研学点」分组（例如后台新加的点位/扩展世遗点）。
 * 只在确有剩余点位时才展示，避免空分组。
 */
export const MORE_ROUTE = {
  id: 'more',
  title: '更多研学点',
  subtitle: '还没编入主题线路的世遗点，可自由安排',
  color: '#5B4A3F',
  accent: '#B08968',
  keywords: ['世遗'],
  mission: '从这些点位里选一站，去现场找到它的故事并盖下印章',
  tips: '这些点位暂未编入三条主题线，去之前先查开放时间'
}

/**
 * 按路线把点位分好组，供首页渲染。
 * @param {Array<{id:number,name:string}>} spots 已上架点位列表
 * @returns {Array} 每条路线带 spots 数组（只保留实际存在的点位）
 */
export function groupSpotsByRoute(spots) {
  const byName = new Map(spots.map((spot) => [spot.name, spot]))
  const usedIds = new Set()
  const grouped = ROUTES.map((route) => {
    const routeSpots = route.spotNames.map((name) => byName.get(name)).filter(Boolean)
    routeSpots.forEach((spot) => usedIds.add(spot.id))
    return { ...route, spots: routeSpots }
  })
  const rest = spots.filter((spot) => !usedIds.has(spot.id))
  if (rest.length) {
    grouped.push({ ...MORE_ROUTE, spots: rest })
  }
  return grouped
}

/**
 * 找某个点位所属的路线（详情页用来显示「属于哪条线」）。
 * @param {string} spotName 点位名称
 * @returns {object|undefined}
 */
export function findRouteBySpot(spotName) {
  return ROUTES.find((route) => route.spotNames.includes(spotName))
}

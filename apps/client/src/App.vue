<!--
  App.vue：用户端应用外壳。

  职责：应用启动时确保本机有设备 UUID，并给所有页面一个统一的底色。
  依赖：utils/device.js 的 ensureDeviceId；真正的页面样式在 styles/global.css。
  被谁依赖：main.js 把它挂成根组件；页面里的请求会用到这里提前准备好的设备 ID。
  扩展与跨端：应用级生命周期写在这里（如 onLaunch / onShow）；页面级逻辑不要堆进来，
  否则每个页面都会跟着执行。
-->

<script>
import { ensureDeviceId } from './utils/device.js'

export default {
  // ---------- 生命周期 ----------
  /**
   * 应用启动时执行一次。设备 ID 越早准备好越好：后续请求会把它放进 X-Device-Id，
   * 页面里就不用各自判断 ID 是否存在。
   */
  onLaunch() {
    ensureDeviceId()
  }
}
</script>

<style>
/* 全局页面底色；色值与 global.css 的 --color-paper 保持一致。 */
page {
  background-color: #f7f3ea;
}
</style>

<!--
  App.vue：应用根组件。

  职责：只留一个路由出口，具体页面由 router 决定。
  依赖：vue-router 注册在 main.js 上。
  被谁依赖：main.js 挂载它。

  扩展注意：登录页、后台布局都是独立路由组件，全局性的壳放在 layouts/AdminLayout.vue；
  这里不要堆业务 UI，否则 403/404 这类脱离布局的页面也会被一起包进去。
-->
<template>
  <!-- 出口：登录页、AdminLayout 与错误页都在这里渲染 -->
  <router-view />
</template>

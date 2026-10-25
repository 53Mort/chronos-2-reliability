<template>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">C</div>
        <div>
          <div class="brand-title">Chronos</div>
          <div class="brand-sub">时序预测与可靠性监测</div>
        </div>
      </div>
      <nav>
        <RouterLink to="/" class="nav-item">系统总览</RouterLink>
        <RouterLink to="/datasets" class="nav-item">数据集管理</RouterLink>
        <RouterLink to="/forecast" class="nav-item">预测分析</RouterLink>
        <RouterLink to="/reliability" class="nav-item">区间可靠性</RouterLink>
        <RouterLink to="/monitoring" class="nav-item">漂移监测</RouterLink>
        <RouterLink to="/history" class="nav-item">实验记录</RouterLink>
      </nav>
      <div class="sidebar-foot">v0.4 · W4 最小闭环</div>
    </aside>
    <main class="content">
      <RouterView />
    </main>
  </div>
</template>

<script setup lang="ts"></script>

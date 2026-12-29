<template>
  <footer class="icp">
    <span>备案信息：</span>
    <a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer">
      浙ICP备2026113146号-1
    </a>
  </footer>
</template>

<style scoped>
.icp {
  text-align: right;
  padding-right: max(clamp(14px, 2.3vw, 40px), env(safe-area-inset-right));
  font-size: 13px;
  color: var(--muted);
  padding-bottom: max(12px, env(safe-area-inset-bottom));
}
a {
  display: inline-flex;
  align-items: center;
  min-height: 40px;
  text-underline-offset: 3px;
}
a:hover,
a:focus-visible {
  color: var(--primary);
  text-decoration: underline;
}
</style>

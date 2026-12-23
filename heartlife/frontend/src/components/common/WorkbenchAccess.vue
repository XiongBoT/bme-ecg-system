<script setup lang="ts">
import { useAuthStore } from '../../stores/auth'
const auth = useAuthStore()
</script>

<template>
  <section v-if="auth.safeEcgExternalUrl" class="hl-card row-between" aria-label="心电测量与报告">
    <h2 class="section-title">心电测量与报告</h2>
    <a class="btn btn-primary" :href="auth.safeEcgExternalUrl">查看我的记录</a>
  </section>
</template>

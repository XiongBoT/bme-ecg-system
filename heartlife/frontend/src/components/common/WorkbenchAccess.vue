<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'

defineProps<{ independent?: boolean }>()
const auth = useAuthStore()
const router = useRouter()
async function switchProfile() {
  await auth.logout()
  await router.replace({ path: '/login', query: { redirect: '/ecg' } })
}
</script>

<template>
  <section v-if="auth.localWorkbench && auth.safeEcgExternalUrl" class="hl-card stack-sm" aria-label="心电同步">
    <template v-if="independent">
      <h2 class="section-title">我的心电记录</h2>
      <p class="hl-muted text-sm">当前使用工作台生活档案。已关联的独立心伴档案仍保留，原日记和计划仅在原档案可见。</p>
      <div class="row-wrap">
        <a class="btn btn-primary" :href="auth.safeEcgExternalUrl">测量与报告</a>
        <button class="btn btn-ghost" @click="switchProfile">切换到原心伴账号</button>
      </div>
    </template>
    <div v-else class="row-between">
      <div class="stack-sm">
        <h2 class="section-title">心电测量与报告</h2>
        <p class="hl-muted text-sm">开启同步后，可在心伴查看摘要并选择是否允许发起测量。</p>
      </div>
      <a class="btn btn-primary" :href="auth.safeEcgExternalUrl + '?companion=authorize'">开启心电同步</a>
    </div>
  </section>
</template>

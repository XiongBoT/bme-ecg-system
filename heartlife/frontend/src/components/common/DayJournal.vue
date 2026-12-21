<script setup lang="ts">
import { ref, watch } from 'vue'
import { apiRequest } from '../../api/client'
import type { JournalEntry } from '../../types/api'
import { useAuthStore } from '../../stores/auth'
import { formatMood } from '../../utils/format'

const props = defineProps<{ day: string }>()
const auth = useAuthStore()
const entry = ref<Pick<JournalEntry, 'sleep_minutes' | 'activity_minutes' | 'mood'> | null>(null)
const hint = ref('')
watch(() => [props.day, auth.user?.id], async (_, __, cleanup) => {
  entry.value = null
  hint.value = '正在读取当天日记…'
  const controller = new AbortController()
  cleanup(() => controller.abort())
  const day = props.day
  if (!auth.user) return
  try {
    const result = await apiRequest<{ items: JournalEntry[] } | JournalEntry[]>('/me/journals', {
      signal: controller.signal, params: { from: day, to: day },
    })
    if (controller.signal.aborted) return
    const row = (Array.isArray(result) ? result : result.items || []).find(r => (r.date || r.local_date) === day && r.recorded !== false)
    if (!row) { hint.value = '当天还没有日记，可记录睡眠、活动和心情。'; return }
    entry.value = { sleep_minutes: row.sleep_minutes, activity_minutes: row.activity_minutes, mood: row.mood }
  } catch {
    if (!controller.signal.aborted) hint.value = '当天日记暂时不可用，心电记录可单独查看。'
  }
}, { immediate: true })
</script>

<template>
  <aside class="day-life" aria-label="当天生活记录">
    <strong>{{ day }} · 本人日记</strong>
    <div v-if="entry" class="row-wrap text-sm">
      <span>睡眠 {{ entry.sleep_minutes == null ? '未记录' : entry.sleep_minutes + ' 分钟' }}</span>
      <span>活动 {{ entry.activity_minutes == null ? '未记录' : entry.activity_minutes + ' 分钟' }}</span>
      <span>心情 {{ formatMood(entry.mood) }}</span>
    </div>
    <span v-else class="text-sm hl-muted">{{ hint }}</span>
  </aside>
</template>
<style scoped>
.day-life { display: grid; gap: 8px; padding: 14px 0 2px; border-top: 1px solid var(--hl-border); }
</style>

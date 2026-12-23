<script setup lang="ts">
import { ref } from 'vue'
import { api } from '../api/client'
import { planBody } from '../utils/quickPlan'
import type { PlanItem } from '../types/api'

const emit = defineEmits<{saved:[]}>()
const panel=ref<HTMLDialogElement>()
const title=ref(''), time=ref(''), error=ref(''), id=ref('')
const days=ref<number[]>([])
const busy=ref(false)
const presets=[['每日心电测量','08:00'],['晚饭后散步','19:00'],['健康日记','21:30'],['按时饮水','10:00'],['规律作息','22:00'],['运动锻炼','17:00'],['用药提醒','']]
async function open(planId=''){
  if(busy.value)return
  id.value=planId
  title.value=time.value=error.value=''
  days.value=[1,2,3,4,5,6,7]
  panel.value?.showModal()
  if(!planId)return
  busy.value=true
  try{
    const result=await api.get<{items:PlanItem[]}|PlanItem[]>('/me/plans')
    const item=(Array.isArray(result)?result:result.items).find(p=>(p.plan_id||p.id)===planId)
    if(!item)throw Error('计划已更新，请刷新后再试')
    title.value=item.title
    time.value=item.reminder_enabled?item.reminder_time||'':''
    days.value=item.weekdays||days.value.filter(d=>((item.weekday_mask??127)&(1<<(d-1)))!==0)
  }catch(e){error.value=(e as Error).message}
  finally{busy.value=false}
}
async function save(pause=false){
  if(busy.value)return
  busy.value=true
  try{
    const body=planBody(title.value,time.value,days.value)
    if(id.value)await api.patch('/me/plans/'+id.value,pause?{active:false}:body)
    else await api.post('/me/plans',{...body,template_key:title.value==='健康日记'?'quick-journal':title.value==='每日心电测量'?'quick-ecg':undefined})
    panel.value?.close()
    emit('saved')
  }catch(e){error.value=(e as Error).message}
  finally{busy.value=false}
}
const availablePresets = window.healthShell?.phone ? presets.slice(1) : presets
defineExpose({open})
</script>
<template>
  <dialog ref="panel" aria-labelledby="plan-heading" @cancel="busy && $event.preventDefault()">
    <form class="stack" @submit.prevent="save()">
      <div class="row-between"><h2 id="plan-heading" class="section-title">{{ id?'编辑计划':'添加计划' }}</h2>
        <button class="btn btn-ghost" type="button" :disabled="busy" @click="panel?.close()">取消</button></div>
      <fieldset class="stack" :disabled="busy">
        <div v-if="!id" class="row-wrap">
          <button v-for="p in availablePresets" :key="p[0]" type="button" class="btn btn-sm" :class="title===p[0]?'btn-primary':'btn-soft'" @click="title=p[0];time=p[1]">{{ p[0] }}</button>
        </div>
        <label class="stack-sm">计划名称<input v-model="title" required maxlength="80" class="input" placeholder="选择习惯或自定义名称"></label>
        <details :key="id" :open="!!id" class="stack-sm">
          <summary>执行时间 · {{ days.length===7?'每天':days.length+' 天/周' }} {{ time }}</summary>
        <div class="days" aria-label="执行星期">
          <label v-for="(name,i) in '一二三四五六日'" :key="name"><input type="checkbox" v-model="days" :value="i+1"><span>{{ name }}</span></label>
        </div>
        <label class="stack-sm">提醒时间（可选）<input type="time" v-model="time" class="input"></label>
        </details>
        <small v-if="!id&&title==='健康日记'">保存今天的日记时自动打卡</small>
        <small v-if="!id&&title==='每日心电测量'">完成实采任务时自动打卡，模拟与回放除外</small>
        <p v-if="error" role="alert">{{ error }}</p>
        <button type="submit" class="btn btn-primary">{{ busy?'请稍候…':'保存计划' }}</button>
        <button v-if="id" type="button" class="btn btn-ghost" @click="save(true)">暂停计划</button>
      </fieldset>
    </form>
  </dialog>
</template>
<style scoped>
summary{cursor:pointer;padding:8px 0}
dialog{border:0;color:var(--hl-text);width:min(440px,94vw);max-height:90dvh;padding:22px;border-radius:20px;margin:auto;background:white}
dialog::backdrop{background:#0c292a66}
fieldset{min-width:0;padding:0;border:0}
.days{display:grid;grid-template-columns:repeat(7,1fr);gap:4px}
.days label{position:relative;cursor:pointer}
.days input{position:absolute;opacity:0;width:100%;height:100%;cursor:pointer}
.days span{display:grid;place-items:center;border-radius:10px;background:#f3f6f6;height:40px}
.days input:checked+span{background:#096b62;color:white}
.days input:focus-visible+span{outline:3px solid #5ebfac}
@media(max-width:600px){dialog{width:100%;max-width:100%;margin:auto auto 0;border-radius:22px 22px 0 0;padding-bottom:calc(20px + env(safe-area-inset-bottom))}}
</style>

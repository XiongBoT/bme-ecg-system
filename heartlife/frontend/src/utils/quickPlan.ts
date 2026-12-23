import { api } from '../api/client'
import type { PlanItem } from '../types/api'

export async function completeHabit(key:string, day:string) {
  const today=await api.get<{date:string;items:(PlanItem & {today_completed:boolean})[]}>('/me/today')
  if(today.date!==day)return
  for(const item of today.items||[]){
    if(item.template_key===key&&!item.today_completed)
      await api.put('/me/plans/'+(item.plan_id||item.id)+'/checkins/'+day)
  }
}

export function planBody(title: string, time: string, days: number[]) {
  if (!title.trim()) throw new Error('请填写计划名称')
  if (!days.length) throw new Error('请至少选择一天')
  if (time && !/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) throw new Error('请选择有效时间')
  return {title:title.trim(), weekdays:[...days].sort(), reminder_enabled:!!time, reminder_time:time||null}
}

export function dailyChoices(plans: {title: string}[]) {
  const known = new Set(plans.map(plan => plan.title.trim()))
  return ['晚饭后散步', '健康日记', '按时饮水'].filter(name => !known.has(name))
}

export function sleepParts(minutes: string) {
  if (minutes === '') return ['', '']
  return [String(Math.floor(Number(minutes)/60)), String(Number(minutes)%60)]
}

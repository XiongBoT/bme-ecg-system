import { expect, it } from 'vitest'
import { planBody, dailyChoices, sleepParts } from '../src/utils/quickPlan'

it('creates a daily habit and only enables reminders with a valid time', () => {
  expect(planBody(' 记录心情 ', '', [1,2,3,4,5,6,7])).toEqual({
    title:'记录心情', weekdays:[1,2,3,4,5,6,7], reminder_enabled:false, reminder_time:null
  })
  expect(planBody('散步', '18:20', [2,4]).reminder_time).toBe('18:20')
  expect(() => planBody(' ', '', [2])).toThrow()
  expect(() => planBody('散步', '', [])).toThrow()
})

it('offers one-tap daily starters without duplicating active or paused plans', () => {
  expect(dailyChoices([])).toEqual(['晚饭后散步', '健康日记', '按时饮水'])
  expect(dailyChoices([{title:' 健康日记 '}, {title:'按时饮水'}])).toEqual(['晚饭后散步'])
})

it('keeps missing sleep separate from zero and carries minutes through midnight',()=>{
  expect(sleepParts('')).toEqual(['',''])
  expect(sleepParts('0')).toEqual(['0','0'])
  expect(sleepParts('421')).toEqual(['7','1'])
  expect(sleepParts('1440')).toEqual(['24','0'])
})

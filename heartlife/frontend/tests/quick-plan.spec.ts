import { expect, it } from 'vitest'
import { planBody } from '../src/utils/quickPlan'

it('creates a daily habit and only enables reminders with a valid time', () => {
  expect(planBody(' 记录心情 ', '', [1,2,3,4,5,6,7])).toEqual({
    title:'记录心情', weekdays:[1,2,3,4,5,6,7], reminder_enabled:false, reminder_time:null
  })
  expect(planBody('散步', '18:20', [2,4]).reminder_time).toBe('18:20')
  expect(() => planBody(' ', '', [2])).toThrow()
  expect(() => planBody('散步', '', [])).toThrow()
})

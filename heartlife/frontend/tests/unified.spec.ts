import { expect, test } from 'vitest'
import { embeddedRoute } from '../src/unified'

test('one destination for ECG and identity, no nested home or login', () => {
  expect(embeddedRoute('/ecg')).toBe('records')
  expect(embeddedRoute('/')).toBe('records')
  expect(embeddedRoute('/login')).toBe('expired')
  expect(embeddedRoute('/knowledge/7')).toBe('discover')
  expect(embeddedRoute('/weekly-report')).toBe('journal')
  expect(embeddedRoute('/plans')).toBe('plans')
})

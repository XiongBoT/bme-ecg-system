// A local target is only valid from the explicitly started loopback application.
export function localRoot(raw: string): boolean {
  if (location.origin === 'https://heartlife.invalid') return /^https:\/\/workbench\.invalid\/?$/.test(raw)
  return location.hostname === 'localhost' && location.protocol === 'http:' &&
    /^http:\/\/127\.0\.0\.1:[1-9][0-9]{3,4}\/?$/.test(raw) && Number(raw.split(':')[2].replace('/', '')) <= 65535
}

export function dayFromLink(today: string, requested?: string) {
  const day = requested || new URLSearchParams(location.search).get('date') || ''
  if (!/^20\d{2}-\d{2}-\d{2}$/.test(day) || day > today) return today
  const date = new Date(day + 'T00:00:00Z')
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === day ? day : today
}

export function demoTarget(base: string | null, mode: 'record' | 'live', id: string | null, day = '') {
  if (!base || !id || !(mode === 'record' ? /^play_[0-9a-f]{32}$/ : /^[0-9a-f]{32}$/).test(id)) return null
  try {
    const target = new URL('/', base)
    if ((target.protocol !== 'https:' && !localRoot(base)) || target.username || target.password) return null
    target.searchParams.set(mode, id)
    target.searchParams.set('from', 'heartlife')
    if (day) target.searchParams.set('day', day)
    return target.toString()
  } catch { return null }
}

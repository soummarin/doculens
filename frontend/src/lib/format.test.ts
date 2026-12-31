import { formatBytes, formatDay, formatDuration, formatMoney, formatRelative } from './format'

test('a printed date is never shifted by the time zone', () => {
  expect(formatDay('2026-03-04', 'DD/MM/YYYY')).toBe('04/03/2026')
  expect(formatDay('2026-03-04', 'MM/DD/YYYY')).toBe('03/04/2026')
  expect(formatDay('2026-03-04', 'D MMM YYYY')).toBe('4 Mar 2026')
  expect(formatDay(null, 'DD/MM/YYYY')).toBe('')
})

test('money keeps shared currency symbols apart', () => {
  expect(formatMoney(1571.36, 'USD')).toBe('$1,571.36 USD')
  expect(formatMoney(1571.36, 'CAD')).toBe('$1,571.36 CAD')
  expect(formatMoney(1571.36, 'EUR')).toBe('€1,571.36')
  expect(formatMoney(12, null)).toBe('12.00')
  expect(formatMoney(null, 'EUR')).toBe('')
})

test('sizes and durations use the nearest readable unit', () => {
  expect(formatBytes(16)).toBe('16 B')
  expect(formatBytes(3045)).toBe('3.0 KB')
  expect(formatBytes(999_900)).toBe('1.0 MB')
  expect(formatDuration(49)).toBe('49 ms')
  expect(formatDuration(65_000)).toBe('1 min 5 s')
})

test('recent times are relative, older ones are dates', () => {
  const now = new Date(2026, 4, 10, 12, 0)
  const ago = (minutes: number) => formatRelative(new Date(now.getTime() - minutes * 60_000).toISOString(), 'DD/MM/YYYY', now)
  expect(ago(0.2)).toBe('Just now')
  expect(ago(1)).toBe('1 minute ago')
  expect(ago(120)).toBe('2 hours ago')
  expect(ago(60 * 24)).toBe('Yesterday, 12:00')
  expect(ago(60 * 24 * 30)).toBe('10/04/2026')
})

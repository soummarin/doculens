import { field } from '@/test/data'
import { changesOf, money, toDraft } from './draft'

test('amounts always show decimals, so they cannot be misread when sent back', () => {
  expect(money(1571)).toBe('1,571.00')
  expect(money(0.125)).toBe('0.125')
})

test('only real differences are sent', () => {
  const total = field({ name: 'total', label: 'Total', type: 'amount', value: 1571.36 as never })
  const date = field({ name: 'date', label: 'Date', type: 'date', value: '2026-03-04' as never })
  const shown = toDraft(date, date.value, 'DD/MM/YYYY')
  expect(shown).toBe('04/03/2026')
  expect(changesOf([total, date], { total: '1,571.36', date: shown }, 'DD/MM/YYYY')).toEqual([])
  expect(changesOf([total, date], { total: '1,600.00' }, 'DD/MM/YYYY')).toEqual([{ name: 'total', value: '1,600.00' }])
})

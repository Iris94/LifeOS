import { expect, it } from 'vitest'
import { groupSlices } from './groups'

const slice = (value: number, expected = false) => ({
  key: `${value}`,
  label: `${value}`,
  value,
  color: '',
  expected,
})

it('draws one slice per group and splits off only what is still expected', () => {
  const donut = groupSlices([
    { title: 'Categories', hue: 'gold', slices: [slice(40), slice(2)] },
    { title: 'Monthly', hue: 'steel', slices: [slice(10), slice(18, true), slice(7, true)] },
    { title: 'Yearly', hue: 'slate', slices: [] },
  ])
  expect(donut.map(({ label, value, color }) => [label, value, color])).toEqual([
    ['Categories', 42, 'gold'],
    ['Monthly', 10, 'steel'],
    ['Monthly, expected', 25, 'steel'],
  ])
})

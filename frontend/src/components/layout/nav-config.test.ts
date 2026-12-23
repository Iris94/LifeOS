import { describe, expect, it } from 'vitest'
import { NAV_GROUPS, SETTINGS_NAV_ITEM } from './nav-config'

describe('navigation config', () => {
  it('exposes Overview first and Council last in the main sidebar groups', () => {
    const routes = NAV_GROUPS.flatMap((group) => group.items.map((item) => item.to))

    expect(routes).toEqual([
      '/',
      '/body',
      '/finances',
      '/car',
      '/goals',
      '/schedule',
      '/projects',
      '/hunt',
      '/council',
    ])
  })

  it('keeps Settings outside the main groups as a footer item', () => {
    const routes = NAV_GROUPS.flatMap((group) => group.items.map((item) => item.to))

    expect(SETTINGS_NAV_ITEM.to).toBe('/settings')
    expect(routes).not.toContain(SETTINGS_NAV_ITEM.to)
  })
})

import { NavLink, useLocation } from 'react-router'
import { cn } from '@/lib/utils'
import { SETTINGS_NAV_ITEM } from './nav-config'

const SettingsGlyph = SETTINGS_NAV_ITEM.icon

interface SettingsLinkProps {
  onClick?: () => void
  className?: string
}

/**
 * Icon-only Settings button at the foot of the sidebar and of the phone
 * navigation sheet, next to the clock.
 */
export function SettingsLink({ onClick, className }: SettingsLinkProps) {
  const { pathname } = useLocation()

  return (
    <NavLink
      to={SETTINGS_NAV_ITEM.to}
      aria-label={SETTINGS_NAV_ITEM.label}
      onClick={onClick}
      className={cn(
        'flex size-11 shrink-0 items-center justify-center transition-colors duration-150',
        pathname === SETTINGS_NAV_ITEM.to
          ? 'cut-sm bg-(--gold) text-(--on-gold) shadow-[var(--highlight)]'
          : 'rounded-[6px] text-(--text-muted) hover:bg-(--secondary-hover) hover:text-(--text)',
        className,
      )}
    >
      <SettingsGlyph className="size-[18px]" aria-hidden="true" />
    </NavLink>
  )
}

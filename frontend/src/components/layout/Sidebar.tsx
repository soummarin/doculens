import { HardDrive, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react'
import { NavLink, Link } from 'react-router-dom'
import { useDashboard, useSettings } from '@/api/queries'
import { IconButton } from '@/components/ui/Button'
import { Tooltip } from '@/components/ui/Tooltip'
import { cx } from '@/lib/cx'
import { LogoMark } from './Logo'
import { NAVIGATION } from './navigation'

export function Sidebar({
  collapsed,
  onToggle,
  drawer = false,
  onNavigate,
}: {
  collapsed: boolean
  onToggle: () => void
  drawer?: boolean
  onNavigate?: () => void
}) {
  const waiting = useDashboard().data?.totals.needs_review ?? 0
  const workspace = useSettings().data?.preferences.workspace_name

  return (
    <div className="flex h-full flex-col">
      <div className={cx('flex h-14 items-center', collapsed ? 'justify-center' : 'justify-between pr-2.5 pl-4')}>
        <Link to="/" onClick={onNavigate} className="flex items-center gap-2.5 rounded-sm" aria-label="DocuLens, go to overview">
          <LogoMark className="size-6 shrink-0" />
          {!collapsed && <span className="text-[1.0625rem] font-semibold tracking-[-0.02em]">DocuLens</span>}
        </Link>
        {!collapsed && (
          <IconButton icon={drawer ? X : PanelLeftClose} label={drawer ? 'Close menu' : 'Collapse sidebar'} onClick={onToggle} side="right" />
        )}
      </div>

      <nav aria-label="Main" className={cx('flex-1 pt-2', collapsed ? 'px-2' : 'px-2.5')}>
        <ul className="flex flex-col gap-0.5">
          {NAVIGATION.map(({ to, label, icon: Icon, end }) => {
            const count = to === '/review' ? waiting : 0
            return (
              <li key={to}>
                <Tooltip text={label} side="right" disabled={!collapsed}>
                  <NavLink
                    to={to}
                    end={end}
                    onClick={onNavigate}
                    aria-label={collapsed ? (count ? `${label}, ${count} waiting` : label) : undefined}
                    className={({ isActive }) =>
                      cx(
                        'group relative flex h-9 items-center rounded-md font-medium transition-colors duration-100',
                        collapsed ? 'justify-center' : 'gap-3 px-2.5',
                        isActive ? 'bg-stone text-ink' : 'text-ink-2 hover:bg-stone/60 hover:text-ink',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && <span aria-hidden className={cx('absolute inset-y-2 w-[3px] bg-ember', collapsed ? '-left-2' : '-left-2.5')} />}
                        <Icon aria-hidden className="size-[1.125rem] shrink-0" strokeWidth={1.75} />
                        {!collapsed && <span className="flex-1">{label}</span>}
                        {count > 0 &&
                          (collapsed ? (
                            <span aria-hidden className="absolute top-1.5 right-2 size-2 rounded-full bg-ember ring-2 ring-paper" />
                          ) : (
                            <span className="figures rounded-sm bg-ember-soft px-1.5 text-xs font-semibold text-ember-deep">
                              {count} <span className="sr-only">waiting</span>
                            </span>
                          ))}
                      </>
                    )}
                  </NavLink>
                </Tooltip>
              </li>
            )
          })}
        </ul>
      </nav>

      {collapsed ? (
        <div className="flex justify-center pb-3">
          <IconButton icon={PanelLeftOpen} label="Expand sidebar" onClick={onToggle} side="right" />
        </div>
      ) : (
        <div className="border-t border-rule px-4 py-3.5 text-sm">
          <p className="truncate font-medium">{workspace ?? '\u00a0'}</p>
          <Link to="/settings/privacy" onClick={onNavigate} className="mt-0.5 inline-flex items-center gap-1.5 text-ink-2 hover:text-ink">
            <HardDrive aria-hidden className="size-3.5" strokeWidth={1.75} />
            Stored on this computer
          </Link>
        </div>
      )}
    </div>
  )
}

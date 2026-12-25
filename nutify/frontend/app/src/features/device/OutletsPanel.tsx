/**
 * Outlet groups.
 *
 * State of each outlet and, for administrators, buttons for the commands the UPS offers.
 */

import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { deviceDetailsKey, getCommandNames, type DeviceOutlet } from '../../lib/api/device'
import { useAppStore } from '../../store/appStore'
import { CommandDialog } from './CommandDialog'
import { formatDuration } from './deviceFormat'

type OutletsPanelProps = {
  outlets: DeviceOutlet[]
  targetId: number | null
}

type PendingCommand = { command: string; outlet: DeviceOutlet; turnOn: boolean }

function outletTitle(outlet: DeviceOutlet): string {
  return outlet.name || `${outlet.is_group ? 'Outlet group' : 'Outlet'} ${outlet.number}`
}

function outletRows(outlet: DeviceOutlet): Array<[string, string]> {
  const rows: Array<[string, string]> = []
  if (outlet.realpower !== null) {
    rows.push(['Real Power', `${outlet.realpower.toFixed(1)} W`])
  }
  if (outlet.current !== null) {
    rows.push(['Current', `${outlet.current.toFixed(2)} A`])
  }
  if (outlet.load !== null) {
    rows.push(['Load', `${outlet.load.toFixed(1)}%`])
  }
  if (outlet.delay_shutdown !== null) {
    // 65535 and negative values mean that the outlet is not shut down automatically.
    const disabled = outlet.delay_shutdown < 0 || outlet.delay_shutdown >= 65_535
    rows.push(['Shutdown Delay', disabled ? 'Disabled' : formatDuration(outlet.delay_shutdown)])
  }
  if (outlet.delay_start !== null) {
    rows.push(['Start Delay', outlet.delay_start < 0 ? 'Disabled' : formatDuration(outlet.delay_start)])
  }
  if (outlet.timer_shutdown !== null && outlet.timer_shutdown >= 0) {
    rows.push(['Shuts down in', formatDuration(outlet.timer_shutdown)])
  }
  if (outlet.timer_start !== null && outlet.timer_start >= 0) {
    rows.push(['Starts in', formatDuration(outlet.timer_start)])
  }
  return rows
}

export function OutletsPanel({ outlets, targetId }: OutletsPanelProps) {
  const queryClient = useQueryClient()
  const isAdmin = useAppStore((state) => Boolean(state.bootstrap?.settings?.is_admin))
  const [pending, setPending] = useState<PendingCommand | null>(null)
  const { data: commands } = useQuery({
    queryKey: ['device', 'commands', targetId],
    queryFn: () => getCommandNames(targetId),
    enabled: isAdmin && outlets.length > 0,
    staleTime: 300_000,
  })

  if (outlets.length === 0) {
    return null
  }

  return (
    <>
      <div className="stats_grid">
        {outlets.map((outlet) => {
          const turnOn = outlet.on === false
          const command = `${outlet.key}.load.${turnOn ? 'on' : 'off'}`
          const canSwitch = outlet.on !== null && outlet.switchable !== false && Boolean(commands?.includes(command))
          return (
            <article key={outlet.key} className="stat_card">
              <div className="stat-icon">
                <i className="fas fa-plug" aria-hidden="true" />
              </div>
              <div className="stat-content">
                <div className="stat-header">
                  <span className="stat-label" translate="no">{outletTitle(outlet)}</span>
                  <span className="selected-period">{`${outlet.is_group ? 'Group' : 'Outlet'} ${outlet.number}`}</span>
                </div>
                <span className="stat-value">{outlet.on === null ? outlet.status || 'Unknown' : outlet.on ? 'On' : 'Off'}</span>
                <div className="stat-rows">
                  {outletRows(outlet).map(([label, value]) => (
                    <div key={label} className="stat-row">
                      <span className="stat-row-label">{label}</span>
                      <span className="stat-row-value">{value}</span>
                    </div>
                  ))}
                </div>
                {outlet.switchable === false ? <span className="stat-detail">Not switchable</span> : null}
                {canSwitch ? (
                  <button
                    type="button"
                    className={`upscmd_btn ${turnOn ? 'upscmd_btn-primary' : 'upscmd_btn-danger'}`}
                    onClick={() => setPending({ command, outlet, turnOn })}
                  >
                    {turnOn ? 'Turn on' : 'Turn off'}
                  </button>
                ) : null}
              </div>
            </article>
          )
        })}
      </div>
      {pending ? (
        <CommandDialog
          command={pending.command}
          title={`${pending.turnOn ? 'Turn on' : 'Turn off'}: ${outletTitle(pending.outlet)}`}
          description={pending.turnOn ? 'Restores power to this outlet.' : 'Cuts power to this outlet.'}
          warning={
            pending.turnOn
              ? 'Devices connected to this outlet will start.'
              : 'Devices connected to this outlet will lose power immediately.'
          }
          targetId={targetId}
          onClose={() => setPending(null)}
          onExecuted={() => void queryClient.invalidateQueries({ queryKey: deviceDetailsKey(targetId) })}
        />
      ) : null}
    </>
  )
}

/**
 * App settings.
 *
 * Installation and notifications of the browser in use, plus registered devices.
 */

import { useState, useSyncExternalStore } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { getLanguagePreference, LANGUAGE_OPTIONS, setLanguagePreference } from '../../../i18n/languages'
import { deletePushDevice, getPushStatus, testPushDevice } from '../../../lib/api/settingsNotifications'
import { canInstall, showInstallPrompt, subscribeInstallPrompt } from '../../../lib/webapp/installPrompt'
import {
  currentFingerprint,
  disablePush,
  enablePush,
  getPushSupport,
  isInstalled,
  type PushSupport,
} from '../../../lib/webapp/pushSubscription'
import { useAppStore } from '../../../store/appStore'
import { DateFormatSelect } from './shared/DateFormatSelect'

const PUSH_QUERY = ['settings', 'webpush'] as const

const SUPPORT_HINTS: Record<Exclude<PushSupport, 'supported'>, string> = {
  insecure: 'Browsers allow notifications and installation only over HTTPS. Open Nutify through an HTTPS address.',
  'needs-install': 'On iPhone and iPad, first add Nutify to the Home Screen from the Share menu, then open it from there.',
  unsupported: 'This browser does not support push notifications.',
}

export function AppSection() {
  const queryClient = useQueryClient()
  const timezone = useAppStore((state) => state.bootstrap?.timezone ?? 'UTC')
  const support = getPushSupport()
  const installable = useSyncExternalStore(subscribeInstallPrompt, canInstall)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ failed: boolean; text: string } | null>(null)

  const { data, isError } = useQuery({
    queryKey: PUSH_QUERY,
    queryFn: async () => ({
      ...(await getPushStatus()),
      fingerprint: support === 'supported' ? await currentFingerprint() : null,
    }),
  })
  const devices = data?.devices ?? []
  const thisDevice = devices.find((device) => device.fingerprint === data?.fingerprint)

  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      setMessage({ failed: false, text: success })
    } catch (error) {
      setMessage({ failed: true, text: error instanceof Error ? error.message : 'Operation failed' })
    } finally {
      await queryClient.invalidateQueries({ queryKey: PUSH_QUERY })
      setBusy(false)
    }
  }

  const removeDevice = async (deviceId: number) => {
    await deletePushDevice(deviceId)
    if (deviceId === thisDevice?.id) {
      await disablePush()
    }
  }

  const formatDate = (value: string | null) =>
    value ? new Date(value).toLocaleString(undefined, { timeZone: timezone }) : 'Never'

  return (
    <>
      <div className="options_card">
        <div className="card_header">
          <h2>Language and Dates</h2>
          <p className="card_subtitle">Applies to this browser. Texts without a translation stay in English.</p>
        </div>
        <div className="tariff_rule_fields">
          <div>
            <label className="options_form_label" htmlFor="appLanguage">Language</label>
            <select
              id="appLanguage"
              className="options_input"
              value={getLanguagePreference()}
              onChange={(event) => setLanguagePreference(event.target.value)}
            >
              {LANGUAGE_OPTIONS.map((language) => (
                <option key={language.value} value={language.value}>{language.name}</option>
              ))}
            </select>
          </div>
          <DateFormatSelect id="appDateFormat" />
        </div>
      </div>

      <div className="options_card mt-4">
        <div className="card_header">
          <h2>Install Nutify</h2>
          <p className="card_subtitle">Use Nutify in its own window, or from the Home Screen of a phone.</p>
        </div>
        {isInstalled() ? <p className="card_subtitle">Nutify is running as an installed app.</p> : null}
        {!isInstalled() && installable ? (
          <button type="button" className="options_btn" onClick={() => void showInstallPrompt()}>
            <i className="fas fa-download" /> Install
          </button>
        ) : null}
        {!isInstalled() && !installable ? (
          <p className="card_subtitle">
            {support === 'insecure'
              ? SUPPORT_HINTS.insecure
              : 'Use the browser menu: Install app, or Add to Home Screen on phones.'}
          </p>
        ) : null}
      </div>

      <div className="options_card mt-4">
        <div className="card_header">
          <h2>Browser Notifications</h2>
          <p className="card_subtitle">
            Receive UPS events on this device even when Nutify is closed. Administrators choose the events in the Notify tab.
          </p>
        </div>

        {support !== 'supported' ? <p className="card_subtitle">{SUPPORT_HINTS[support]}</p> : null}
        {support === 'supported' && !thisDevice ? (
          <button
            type="button"
            className="options_btn"
            disabled={busy || !data}
            onClick={() => void run(() => enablePush(data?.public_key ?? ''), 'Notifications are enabled on this device.')}
          >
            <i className="fas fa-bell" /> Enable on this device
          </button>
        ) : null}

        {message ? <div className={`options_alert mt-4 ${message.failed ? 'danger' : ''}`}>{message.text}</div> : null}
        {isError ? <div className="options_alert danger mt-4">Unable to load browser notifications.</div> : null}

        {devices.length ? (
          <div className="users-table-wrapper mt-4">
            <div className="users-table">
              <table>
                <thead>
                  <tr>
                    <th>Device</th>
                    <th>User</th>
                    <th>Last delivery</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {devices.map((device) => (
                    <tr key={device.id}>
                      <td>
                        <span translate="no">{device.label}</span>
                        {device.id === thisDevice?.id ? <strong> (this device)</strong> : null}
                      </td>
                      <td translate="no">{device.username}</td>
                      <td>
                        {formatDate(device.last_success_at)}
                        {device.last_error ? <div className="card_subtitle">{device.last_error}</div> : null}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="options_btn options_btn_secondary"
                          disabled={busy}
                          onClick={() => void run(() => testPushDevice(device.id), 'Test notification sent.')}
                        >
                          Test
                        </button>{' '}
                        <button
                          type="button"
                          className="options_btn options_btn_secondary"
                          disabled={busy}
                          onClick={() => void run(() => removeDevice(device.id), 'Device removed.')}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}
      </div>
    </>
  )
}

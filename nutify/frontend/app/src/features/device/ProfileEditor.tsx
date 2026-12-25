/** Form for device facts that the UPS cannot report correctly. Administrators only. */

import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import { deviceDetailsKey, saveDeviceProfile, type DeviceProfile } from '../../lib/api/device'
import { useAppStore } from '../../store/appStore'

export type ProfileField = {
  name: keyof DeviceProfile
  label: string
  kind: 'text' | 'date' | 'long'
  reported: string
  suggestions?: string[]
}

type ProfileEditorProps = {
  fields: ProfileField[]
  profile: DeviceProfile
  targetId: number | null
}

export function ProfileEditor({ fields, profile, targetId }: ProfileEditorProps) {
  const queryClient = useQueryClient()
  const isAdmin = useAppStore((state) => Boolean(state.bootstrap?.settings?.is_admin))
  const [draft, setDraft] = useState<Partial<DeviceProfile> | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  if (!isAdmin) {
    return null
  }
  if (!draft) {
    return (
      <button
        type="button"
        className="options_btn"
        onClick={() => setDraft(Object.fromEntries(fields.map((field) => [field.name, profile[field.name]])))}
      >
        <i className="fas fa-pen" aria-hidden="true" /> Edit
      </button>
    )
  }

  const save = async () => {
    setBusy(true)
    setError('')
    try {
      const details = await saveDeviceProfile(draft, targetId)
      queryClient.setQueryData(deviceDetailsKey(targetId), details)
      setDraft(null)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Operation failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form
      className="profile_editor"
      onSubmit={(event) => {
        event.preventDefault()
        void save()
      }}
    >
      {fields.map((field) => {
        const id = `profile_${field.name}`
        const shared = {
          id,
          className: 'options_input',
          value: draft[field.name] ?? '',
          onChange: (event: { target: { value: string } }) => setDraft({ ...draft, [field.name]: event.target.value }),
        }
        return (
          <div key={field.name} className="profile_editor_field">
            <label className="options_form_label" htmlFor={id}>{field.label}</label>
            {field.kind === 'long' ? (
              <textarea {...shared} rows={4} maxLength={1000} />
            ) : (
              <input {...shared} type={field.kind} maxLength={100} list={field.suggestions ? `${id}_list` : undefined} />
            )}
            {field.suggestions ? (
              <datalist id={`${id}_list`}>
                {field.suggestions.map((item) => <option key={item} value={item} />)}
              </datalist>
            ) : null}
            <span className="stat-detail">
              <span>Reported by the UPS:</span> <span translate="no">{field.reported || '-'}</span>
            </span>
          </div>
        )
      })}
      <p className="card_subtitle">Leave a field empty to use the value reported by the UPS.</p>
      {error ? <p className="text-danger">{error}</p> : null}
      <div className="profile_editor_actions">
        <button type="submit" className="options_btn" disabled={busy}>Save</button>
        <button type="button" className="options_btn options_btn_secondary" disabled={busy} onClick={() => setDraft(null)}>
          Cancel
        </button>
      </div>
    </form>
  )
}

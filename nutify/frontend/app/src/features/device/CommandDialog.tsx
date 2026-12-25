/** Confirmation dialog for a single UPS command. */

import { useState } from 'react'

import { executeCommand } from '../../lib/api/device'

type CommandDialogProps = {
  command: string
  title: string
  description: string
  warning: string
  targetId: number | null
  onClose: () => void
  onExecuted: () => void
}

export function CommandDialog({
  command,
  title,
  description,
  warning,
  targetId,
  onClose,
  onExecuted,
}: CommandDialogProps) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ failed: boolean; text: string } | null>(null)

  const execute = async () => {
    setBusy(true)
    try {
      setResult({ failed: false, text: await executeCommand(command, targetId) })
      onExecuted()
    } catch (error) {
      setResult({ failed: true, text: error instanceof Error ? error.message : 'Command execution failed' })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal" style={{ display: 'block' }} onClick={(event) => event.target === event.currentTarget && onClose()}>
      <div className="modal-content" role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-header">
          <h3>{title}</h3>
        </div>
        <div className="modal-body">
          {result ? (
            <div className="command-execution-status">
              <div className="mb-2">
                <i className={`fas ${result.failed ? 'fa-times-circle text-danger' : 'fa-check-circle text-success'}`} />{' '}
                {result.failed ? 'Error in execution' : 'Command executed successfully'}
              </div>
              {result.text ? <div className="live-log p-2 bg-light" translate="no">{result.text}</div> : null}
            </div>
          ) : (
            <div className="command-confirmation">
              <p>{description}</p>
              <div className="command-warning">
                <i className="fas fa-exclamation-triangle" />
                <p>{warning}</p>
              </div>
              <p className="command-execute-confirm">Are you sure you want to execute this command?</p>
            </div>
          )}
        </div>
        <div className="modal-footer">
          {!result ? (
            <button type="button" className="upscmd_btn upscmd_btn-primary" disabled={busy} onClick={() => void execute()}>
              {busy ? 'In execution...' : 'Execute'}
            </button>
          ) : null}
          <button type="button" className="upscmd_btn upscmd_btn-secondary modal-close" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  )
}

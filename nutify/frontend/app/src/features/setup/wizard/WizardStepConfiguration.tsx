/**
 * Wizardstepconfiguration.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { useMemo } from 'react'
import { MultiMonitorLocalTargets } from './scenarios/MultiMonitorLocalTargets'
import { MultiMonitorTargets } from './scenarios/MultiMonitorTargets'
import { SingleMonitorNetworkClient } from './scenarios/SingleMonitorNetworkClient'
import { SingleMonitorNetworkServer } from './scenarios/SingleMonitorNetworkServer'
import { SingleMonitorStandalone } from './scenarios/SingleMonitorStandalone'
import { useWizardScenarioStore } from './wizardScenarioStore'

export function WizardStepConfiguration() {
  const scenarioKey = useWizardScenarioStore((state) => state.scenarioKey)

  const activeMultiScenario = useMemo(() => {
    switch (scenarioKey) {
      case 'MultiMonitorRemoteNUTOnly':
      case 'MultiMonitorMixedLocalRemoteStandalone':
      case 'MultiMonitorMixedLocalRemoteNetworkServer':
        return <MultiMonitorTargets key={scenarioKey} />
      case 'MultiMonitorLocalTargetsOnlyStandalone':
      case 'MultiMonitorLocalTargetsOnlyNetworkServer':
        return <MultiMonitorLocalTargets key={scenarioKey} shared={scenarioKey === 'MultiMonitorLocalTargetsOnlyNetworkServer'} />
      default:
        return null
    }
  }, [scenarioKey])

  return (
    <div className="wizard-step-content hidden" id="step-4">
      <SingleMonitorStandalone />
      <SingleMonitorNetworkServer />
      <SingleMonitorNetworkClient />
      <div id="primary-target-workflow" className="hidden" style={{ marginTop: '16px' }}>
        <button
          type="button"
          id="primary-target-test-save-btn"
          className="nav-btn next-btn hidden"
          style={{ display: 'none' }}
        >
          <i className="fas fa-check-circle" /> Test &amp; Save Primary Target
        </button>
        <div id="primary-target-workflow-status" className="form-help hidden" />
      </div>
      {activeMultiScenario}
    </div>
  )
}

/**
 * Usesetupwizardruntime.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { useEffect } from 'react'
import { destroyNutifySetupWizard, initNutifySetupWizard } from './wizardRuntime'

export function useSetupWizardRuntime() {
  useEffect(() => {
    initNutifySetupWizard()
    return destroyNutifySetupWizard
  }, [])
}

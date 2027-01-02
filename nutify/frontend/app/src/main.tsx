/**
 * Main.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import './lib/zodSetup'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { App } from './app/App'
import { initializeTranslations } from './i18n/translate'
import { initializeLegacyNotify } from './lib/legacyNotify'
import { initializeAppearance } from './lib/theme/appearance'
import { initializeInstallPrompt } from './lib/webapp/installPrompt'
import { registerServiceWorker } from './lib/webapp/pushSubscription'
import '@fortawesome/fontawesome-free/css/all.min.css'
import './styles.css'
import './design-system/appearance-controller.css'
import './design-system/foundation.css'
import './design-system/shell.css'
import './design-system/components.css'
import './design-system/feature-surfaces.css'
import './design-system/device-details.css'
import './design-system/console-foundation.css'
import './design-system/console-shell.css'
import './design-system/console-pages.css'
import './design-system/console-charts.css'
import './design-system/console-home.css'

initializeLegacyNotify()
initializeAppearance()
initializeInstallPrompt()
registerServiceWorker()

void initializeTranslations().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
})

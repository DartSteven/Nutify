import { useInterfaceSkin } from '../../lib/theme/useInterfaceSkin'
import { MainPage } from './MainPage'
import { ConsoleHome } from './console/ConsoleHome'

/** Home page of the selected interface skin. */
export function HomePage() {
  return useInterfaceSkin() === 'console' ? <ConsoleHome /> : <MainPage />
}

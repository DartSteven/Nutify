/** Home page of the console skin, with a choice between two versions. */

import { useState } from 'react'
import { Link } from 'react-router-dom'

import { ConsoleEmpty } from './ConsoleCard'
import { DashboardView } from './DashboardView'
import { StatusView } from './StatusView'
import { useConsoleData } from './useConsoleData'

const VIEW_STORAGE_KEY = 'nutify.console.home'
const VIEWS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'status', label: 'Status' },
] as const

type ViewId = (typeof VIEWS)[number]['id']

function storedView(): ViewId {
  return window.localStorage.getItem(VIEW_STORAGE_KEY) === 'status' ? 'status' : 'dashboard'
}

export function ConsoleHome() {
  const data = useConsoleData()
  const [view, setView] = useState<ViewId>(storedView)
  const { overview } = data

  const selectView = (id: ViewId) => {
    window.localStorage.setItem(VIEW_STORAGE_KEY, id)
    setView(id)
  }

  return (
    <div className="page console_home">
      <div className="cs-home-bar">
        <div className="cs-tabs" role="group" aria-label="Home view">
          {VIEWS.map((item) => (
            <button key={item.id} type="button" aria-pressed={view === item.id} onClick={() => selectView(item.id)}>
              {item.label}
            </button>
          ))}
        </div>
        <Link to="/upscmd">Commands</Link>
        <Link to="/reports">Reports</Link>
      </div>
      {overview ? (
        view === 'status'
          ? <StatusView data={data} overview={overview} />
          : <DashboardView data={data} overview={overview} />
      ) : (
        <ConsoleEmpty text={data.overviewFailed ? 'The history could not be loaded' : 'Loading...'} />
      )}
    </div>
  )
}

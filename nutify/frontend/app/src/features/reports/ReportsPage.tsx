import { PageHeader } from '../../components/PageHeader'
import { useAppStore } from '../../store/appStore'
import { ReportGenerator } from './ReportGenerator'
import { ReportSchedules } from './ReportSchedules'

export function ReportsPage() {
  const targetId = useAppStore((state) => state.activeTargetId)

  return (
    <section className="page_stack">
      <PageHeader title="Reports" subtitle="Create, send, and schedule reports." />
      <ReportGenerator targetId={targetId} />
      <ReportSchedules targetId={targetId} />
    </section>
  )
}

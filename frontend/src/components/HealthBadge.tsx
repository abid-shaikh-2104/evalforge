import { useHealth } from '../hooks/useHealth'

export function HealthBadge() {
  const { data, isPending, isError } = useHealth()

  let dot = 'bg-slate-500'
  let label = 'checking'
  let title = 'Checking backend health'

  if (isError) {
    dot = 'bg-rose-500'
    label = 'offline'
    title = 'Backend unreachable'
  } else if (data) {
    if (data.ok) {
      dot = 'bg-emerald-500'
      label = 'healthy'
      title = 'Backend and database healthy'
    } else {
      dot = 'bg-amber-500'
      label = 'degraded'
      title = `Backend reachable, dependency issue: ${data.body.checks.database}`
    }
  }

  return (
    <span
      title={title}
      className="inline-flex items-center gap-2 rounded-full border border-slate-800 bg-slate-900 px-3 py-1 text-xs text-slate-300"
    >
      <span className={['h-2 w-2 rounded-full', dot].join(' ')} />
      {isPending ? 'checking' : label}
    </span>
  )
}

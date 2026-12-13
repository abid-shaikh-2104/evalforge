export function statusClass(status: string): string {
  if (status === 'succeeded') {
    return 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
  }
  if (status === 'failed') {
    return 'border-rose-500/40 bg-rose-500/10 text-rose-300'
  }
  if (status === 'running') {
    return 'border-indigo-500/40 bg-indigo-500/10 text-indigo-300'
  }
  return 'border-slate-700 bg-slate-800/40 text-slate-300'
}

export function executionStatusLabel(status: string): string {
  if (status === 'queued') {
    return 'Queued'
  }
  if (status === 'running') {
    return 'Running'
  }
  if (status === 'succeeded') {
    return 'Succeeded'
  }
  if (status === 'failed') {
    return 'Failed'
  }
  return status
}

export function executionStatusBarClass(status: string): string {
  if (status === 'queued') {
    return 'bg-slate-600'
  }
  if (status === 'running') {
    return 'bg-indigo-500'
  }
  if (status === 'succeeded') {
    return 'bg-emerald-500'
  }
  if (status === 'failed') {
    return 'bg-rose-500'
  }
  return 'bg-slate-600'
}

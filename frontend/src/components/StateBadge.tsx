export function StateBadge({ state, label }: { state: string; label?: string }) {
  const tone = ['online', 'running', 'completed'].includes(state) ? 'good'
    : ['error'].includes(state) ? 'bad' : ['starting', 'stopping'].includes(state) ? 'pending' : 'muted'
  return <span className={`state-badge ${tone}`}><span />{label || state}</span>
}

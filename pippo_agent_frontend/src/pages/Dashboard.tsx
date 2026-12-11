import { Link } from 'react-router-dom'
import { Bot, Calculator, Clock3, Mail, Hotel, Utensils } from 'lucide-react'

export function DashboardPage() {
  return (
    <main className="page">
      <header className="page-header"><div><p className="eyebrow">Overview</p><h1>Good morning</h1></div></header>
      <section className="capability-grid">
        {[
          ['Food', 'Find meals and prepare an order', Utensils],
          ['Email', 'Search, draft and manage mail', Mail],
          ['Hotels', 'Compare stays and availability', Hotel],
        ].map(([title, copy, Icon]) => (
          <article className="capability-card" key={String(title)}>
            <div className="card-icon">{(() => { const CardIcon = Icon as typeof Utensils; return <CardIcon size={20} /> })()}</div>
            <h2>{String(title)}</h2>
            <p>{String(copy)}</p>
          </article>
        ))}
      </section>
      <section className="quick-actions">
        <h2>Try Pippo</h2>
        <Link to="/chat" className="action-row"><Calculator size={18} /><span>Calculate 250 multiplied by 40</span></Link>
        <Link to="/chat" className="action-row"><Clock3 size={18} /><span>What is the current UTC time?</span></Link>
        <Link to="/chat" className="action-row"><Bot size={18} /><span>Plan a productive day</span></Link>
      </section>
    </main>
  )
}

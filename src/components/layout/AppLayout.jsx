import { Link, useNavigate } from 'react-router-dom'

export default function AppLayout({ children, title, backTo, backLabel = 'Back' }) {
  const navigate = useNavigate()

  return (
    <div className="min-h-screen bg-cream">
      <header className="bg-white border-b border-charcoal/10 sticky top-0 z-40">
        <div className="max-w-3xl mx-auto px-4 py-4 flex items-center gap-4">
          {backTo ? (
            <button
              onClick={() => navigate(backTo)}
              className="text-walnut hover:text-walnut-dark font-medium text-sm min-h-[44px] px-3 py-2 -ml-2 rounded-lg border border-transparent hover:shadow-md hover:border-walnut/30 transition-shadow"
            >
              ← {backLabel}
            </button>
          ) : (
            <Link to="/" className="text-xl font-semibold text-walnut hover:text-walnut-dark">
              Piano Studio Manager
            </Link>
          )}
          {title && (
            <h1 className="text-lg font-semibold text-charcoal truncate ml-auto">{title}</h1>
          )}
        </div>
      </header>
      <main className="max-w-3xl mx-auto px-4 py-6">{children}</main>
    </div>
  )
}

export function LoadingState() {
  return (
    <div className="flex items-center justify-center py-16 text-charcoal/50">
      Loading…
    </div>
  )
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="text-center py-16">
      <p className="text-unpaid mb-4">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="text-walnut font-medium hover:underline">
          Try again
        </button>
      )}
    </div>
  )
}

export function EmptyState({ message, action }) {
  return (
    <div className="text-center py-16 text-charcoal/50">
      <p className="mb-4">{message}</p>
      {action}
    </div>
  )
}

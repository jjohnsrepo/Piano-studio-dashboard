export default function Input({ label, id, className = '', ...props }) {
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={id} className="text-sm font-medium text-charcoal/80">
          {label}
        </label>
      )}
      <input
        id={id}
        className={`rounded-lg border border-charcoal/20 bg-white px-3 py-2 text-sm min-h-[44px] focus:outline-none focus:ring-2 focus:ring-walnut/30 focus:border-walnut ${className}`}
        {...props}
      />
    </div>
  )
}

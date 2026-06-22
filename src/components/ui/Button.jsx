const variants = {
  primary: 'bg-walnut text-white hover:bg-walnut-dark',
  secondary: 'bg-white text-charcoal border border-charcoal/20 hover:bg-charcoal/5',
  danger: 'bg-unpaid text-white hover:bg-red-700',
  ghost: 'text-walnut hover:bg-walnut/10',
}

const sizes = {
  sm: 'px-3 py-1.5 text-sm min-h-[36px]',
  md: 'px-4 py-2 text-sm min-h-[44px]',
  lg: 'px-6 py-3 text-base min-h-[48px]',
}

export default function Button({
  children,
  variant = 'primary',
  size = 'md',
  className = '',
  type = 'button',
  ...props
}) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center rounded-lg font-medium transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${variants[variant]} ${sizes[size]} ${className}`}
      {...props}
    >
      {children}
    </button>
  )
}

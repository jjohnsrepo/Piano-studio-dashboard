export default function Card({ children, className = '', onClick, hoverable = false, as: Tag = 'div' }) {
  const isInteractive = onClick || hoverable
  const interactive = isInteractive
    ? 'cursor-pointer hover:shadow-md hover:border-walnut/30'
    : ''
  return (
    <Tag
      onClick={onClick}
      className={`bg-white rounded-xl border border-charcoal/10 shadow-sm p-5 transition-shadow ${interactive} ${className}`}
    >
      {children}
    </Tag>
  )
}

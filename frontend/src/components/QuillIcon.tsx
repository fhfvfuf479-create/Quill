interface Props {
  size?: number
  color?: string
  className?: string
}

export default function QuillIcon({ size = 22, color = '#DF6F2A', className = '' }: Props) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      style={{ objectFit: 'contain', display: 'block' }}
      draggable={false}
    >
      {/* Quill feather pen icon */}
      <path
        d="M24 4C16 6 10 12 8 20C7 24 6 26 4 28L6 28C7 26 8 24 9 22C11 16 14 12 20 8L16 12C18 10 20 8 22 6L24 4Z"
        fill={color}
        opacity="0.9"
      />
      <path
        d="M20 8L28 4L24 12"
        stroke={color}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
      <path
        d="M12 20C14 16 16 14 20 12"
        stroke={color}
        strokeWidth="1"
        strokeLinecap="round"
        opacity="0.6"
      />
      <circle cx="7" cy="25" r="1.5" fill={color} />
    </svg>
  )
}

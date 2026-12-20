export default function BrandMark({ size = 34, className = '' }) {
  return (
    <span
      className={`brand-mark ${className}`.trim()}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <svg viewBox="0 0 32 32" width={size} height={size} fill="none">
        <rect x="1" y="1" width="30" height="30" rx="8.5" fill="#141824" />
        <rect x="6.5" y="8" width="10.5" height="4" rx="2" fill="#FFFFFF" />
        <rect x="11.5" y="14" width="14" height="4" rx="2" fill="#8FA2FF" />
        <rect x="6.5" y="20" width="7.5" height="4" rx="2" fill="#FF7A59" />
        <circle cx="24.5" cy="22" r="1.5" fill="#FFFFFF" fillOpacity="0.82" />
      </svg>
    </span>
  );
}

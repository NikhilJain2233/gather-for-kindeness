export function ZariaMark({
  className = "h-5 w-5",
  topFill = "currentColor",
  bottomFill = "currentColor",
}: {
  className?: string;
  topFill?: string;
  bottomFill?: string;
}) {
  return (
    <svg
      viewBox="8 8 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path d="M10 10H54V20.5L45 29.5H30.5L39.5 20.5H10V10Z" fill={topFill} />
      <path d="M54 54H10V43.5L19 34.5H33.5L24.5 43.5H54V54Z" fill={bottomFill} />
    </svg>
  );
}

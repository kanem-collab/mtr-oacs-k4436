/**
 * Label Studio's logo mark (the bracket square), from HumanSignal's label-studio repository
 * (label_studio/core/static/icons/logo.svg). Drawn inline so it can turn grey when Label Studio
 * is unavailable.
 */
export function LabelStudioMark({ size = 16, muted = false }: { size?: number; muted?: boolean }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 31 30"
      fill="none"
      aria-hidden
      style={{ flex: "none", filter: muted ? "grayscale(1)" : undefined, opacity: muted ? 0.5 : 1 }}
    >
      <rect x="3.57416" y="4.84192" width="22.637" height="21.4456" fill="#FFD6CD" />
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M8.4444 8.42013H0V0H8.4444V8.42013ZM30.025 8.42017H21.5806V3.32022e-05H30.025V8.42017ZM0 29.9385H8.4444V21.5183H0V29.9385ZM30.025 29.9385H21.5806V21.5183H30.025V29.9385ZM2.81439 8.42028H5.62919V21.5183H2.81439V8.42028ZM27.2099 8.42028H24.3951V21.5183H27.2099V8.42028ZM8.44461 2.80693H21.5803V5.61364H8.44461V2.80693ZM21.5803 24.3246H8.44461V27.1313H21.5803V24.3246Z"
        fill="#FF7557"
      />
    </svg>
  );
}

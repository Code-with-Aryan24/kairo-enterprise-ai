function KairoLogo({ compact = false }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg
        viewBox="0 0 48 48"
        className="h-10 w-10 shrink-0"
        fill="none"
        aria-hidden="true"
      >
        <rect
          width="48"
          height="48"
          rx="12"
          fill="#1e40af"
        />

        <path
          d="M13 10V38"
          stroke="#F8FAFC"
          strokeWidth="3.5"
          strokeLinecap="round"
        />

        <path
          d="M13 24L34 10M13 24L34 38"
          stroke="#60A5FA"
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        <circle cx="34" cy="10" r="3" fill="#60A5FA" />
        <circle cx="34" cy="38" r="3" fill="#60A5FA" />
        <circle cx="13" cy="24" r="3" fill="#F8FAFC" />
      </svg>

      {!compact && (
        <div>
          <p className="text-xl font-semibold tracking-[0.14em] text-white">
            KAIRO
          </p>

          <p className="text-[10px] font-medium text-slate-300">
            Enterprise AI
          </p>
        </div>
      )}
    </div>
  );
}

export default KairoLogo;

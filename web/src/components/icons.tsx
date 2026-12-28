/**
 * Inline-SVG icon family for the editor shell, coloured by `currentColor`.
 *
 * One 16px grid: 1.25 stroke on half pixels, a 2.5-13.5 live area, 1px corners,
 * round caps and joins.
 */

type IconProps = {
  size?: number;
  className?: string;
};

function baseProps({ size = 16, className }: IconProps) {
  return {
    width: size,
    height: size,
    viewBox: "0 0 16 16",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.25,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    className,
    "aria-hidden": true,
  };
}

export function FolderIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 11.5v-7a1 1 0 0 1 1-1h2.75l1.5 2h4.75a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1z" />
    </svg>
  );
}

export function StarIcon({ filled, ...props }: IconProps & { filled?: boolean }) {
  return (
    <svg {...baseProps(props)} fill={filled ? "currentColor" : "none"}>
      <path d="m8 2.5 1.7 3.45 3.8.55-2.75 2.7.65 3.8L8 11.2 4.6 13l.65-3.8L2.5 6.5l3.8-.55z" />
    </svg>
  );
}

export function BookIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M3.5 12.5v-9a1 1 0 0 1 1-1h8v11h-8a1 1 0 0 1-1-1 1 1 0 0 1 1-1h8" />
    </svg>
  );
}

export function FolderOpenIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 11.5v-7a1 1 0 0 1 1-1h2.75l1.5 2h3.75a1 1 0 0 1 1 1v1" />
      <path d="M2.5 11.5l1.77-4.36a1 1 0 0 1 .93-.64h8.3a.75.75 0 0 1 .7 1.03l-1.77 4.33a1 1 0 0 1-.93.64h-8a1 1 0 0 1-1-1" />
    </svg>
  );
}

export function FileIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M3.5 3.5a1 1 0 0 1 1-1h5l3 3v7a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1z" />
      <path d="M9.5 2.5v3h3" />
    </svg>
  );
}

export function AlertIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M8 2.5l5.75 10.5H2.25z" />
      <path d="M8 6.5v3M8 11.25v.01" />
    </svg>
  );
}

export function ChevronRightIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M6 4l4 4-4 4" />
    </svg>
  );
}

export function ChevronDownIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M4 6l4 4 4-4" />
    </svg>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M4 4l8 8M12 4l-8 8" />
    </svg>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M8 3v10M3 8h10" />
    </svg>
  );
}

export function SettingsIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 4.5h5.75M12.25 4.5h1.25M2.5 11.5h1.25M7.75 11.5h5.75" />
      <circle cx="10.25" cy="4.5" r="2" />
      <circle cx="5.75" cy="11.5" r="2" />
    </svg>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <circle cx="7" cy="7" r="4.5" />
      <path d="M10.25 10.25l3.25 3.25" />
    </svg>
  );
}

export function SidebarIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <rect x="2.5" y="3.5" width="11" height="9" rx="1" />
      <path d="M6.5 3.5v9" />
    </svg>
  );
}

export function FilePlusIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M7.5 13.5h-3a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h5l3 3v2" />
      <path d="M9.5 2.5v3h3" />
      <path d="M11.5 9.5v4M9.5 11.5h4" />
    </svg>
  );
}

export function FolderPlusIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M7.5 12.5h-4a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1h2.75l1.5 2h4.75a1 1 0 0 1 1 1v1" />
      <path d="M11.5 9.5v4M9.5 11.5h4" />
    </svg>
  );
}

export function RefreshIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M13.5 8a5.5 5.5 0 1 1-1.75-4" />
      <path d="M12.5 1.5v3h-3" />
    </svg>
  );
}

export function UploadIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M8 10V2.5M5 5.5l3-3 3 3" />
      <path d="M2.5 10.5v2a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1v-2" />
    </svg>
  );
}

export function DownloadIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M8 2.5V10M5 7l3 3 3-3" />
      <path d="M2.5 10.5v2a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1v-2" />
    </svg>
  );
}

export function PlayIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M5.5 3.5L12.5 8l-7 4.5z" />
    </svg>
  );
}

export function PageIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <rect x="3.5" y="2.5" width="9" height="11" rx="1" />
      <path d="M5.5 5.5h5M5.5 8h5M5.5 10.5h3" />
    </svg>
  );
}

export function LibraryIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M4.5 2.5h7M3.5 4.5h9" />
      <rect x="2.5" y="6.5" width="11" height="7" rx="1" />
    </svg>
  );
}

export function ClockIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <circle cx="8" cy="8" r="5.5" />
      <path d="M8 5v3l2.25 1.5" />
    </svg>
  );
}

export function LyricsIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 3.5h8M2.5 6.5h11M2.5 9.5h7M2.5 12.5h9" />
    </svg>
  );
}

export function PencilIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.75 13.25l.75-3 7.1-7.1a1.6 1.6 0 0 1 2.25 2.25l-7.1 7.1z" />
      <path d="M9.5 4.25l2.25 2.25" />
    </svg>
  );
}

export function TrashIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 4.5h11M6 4.5v-1a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1" />
      <path d="M4 4.5l.5 8a1 1 0 0 0 1 1h5a1 1 0 0 0 1-1l.5-8" />
      <path d="M6.5 7v4M9.5 7v4" />
    </svg>
  );
}

export function ChevronLeftIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M10 4L6 8l4 4" />
    </svg>
  );
}

export function MinusIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M3 8h10" />
    </svg>
  );
}

export function FitWidthIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 3v10M13.5 3v10M5 8h6M7 6L5 8l2 2M9 6l2 2-2 2" />
    </svg>
  );
}

export function ViewIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 5.5h6M11.5 5.5h2M2.5 10.5h2M7.5 10.5h6" />
      <circle cx="10" cy="5.5" r="1.5" />
      <circle cx="6" cy="10.5" r="1.5" />
    </svg>
  );
}

export function PrintIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M4.5 5.5v-3h7v3M4.5 11.5h-1a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1h-1" />
      <rect x="4.5" y="9.5" width="7" height="4" rx="0.5" />
    </svg>
  );
}

export function FitPageIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M2.5 5.5v-3h3M10.5 2.5h3v3M13.5 10.5v3h-3M5.5 13.5h-3v-3" />
      <rect x="5.5" y="5" width="5" height="6" rx="0.5" />
    </svg>
  );
}

/**
 * The chordc mark: one bar of slash notation closed by a final bar line.
 * Same drawing as public/favicon.svg, without the tile.
 */
/** A chart file name without the routine ".txt"; the text stays for assistive tech. */
export function FileName({ name }: { name: string }) {
  const stem = name.replace(/\.txt$/i, "");
  return (
    <span className="file-name">
      {stem}
      {stem !== name && <span className="sr-only">{name.slice(stem.length)}</span>}
    </span>
  );
}

export function LockIcon(props: IconProps) {
  return (
    <svg {...baseProps(props)}>
      <path d="M3.5 8.5a1 1 0 0 1 1-1h7a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1z" />
      <path d="M5.5 7.5v-2a2.5 2.5 0 0 1 5 0v2" />
    </svg>
  );
}

export function CheckIcon({ size = 16, className = "check-icon" }: IconProps) {
  return (
    <svg {...baseProps({ size, className })} strokeWidth={1.75}>
      <path d="M3 8.5l3.5 3.5L13 4.5" />
    </svg>
  );
}

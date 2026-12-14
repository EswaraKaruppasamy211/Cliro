export type CommandIconName =
  | 'activity'
  | 'agent'
  | 'book'
  | 'chat'
  | 'code'
  | 'eye'
  | 'folder'
  | 'history'
  | 'menu'
  | 'mic'
  | 'new'
  | 'orbit'
  | 'profile'
  | 'settings';

interface Props {
  name: CommandIconName;
  size?: number;
}

export default function CommandIcon({ name, size = 18 }: Props) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {name === 'activity' && <><path d="M3 12h4l3-8 4 16 3-8h4" /><circle cx="12" cy="12" r="10" opacity=".28" /></>}
      {name === 'agent' && <><path d="M12 3v18M3 12h18M5.6 5.6l12.8 12.8m0-12.8L5.6 18.4" /><circle cx="12" cy="12" r="3" /></>}
      {name === 'book' && <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v17H6.5A2.5 2.5 0 0 0 4 22z" /><path d="M4 5.5v14A2.5 2.5 0 0 1 6.5 17H20M8 7h8m-8 4h7" /></>}
      {name === 'chat' && <><path d="M20 11.5a7.5 7.5 0 0 1-8 7.5 8 8 0 0 1-4-.9L3 20l1.5-4A7.3 7.3 0 0 1 4 12c0-4.4 3.6-8 8-8s8 3.1 8 7.5z" /><path d="M8 11h8m-8 3h5" /></>}
      {name === 'code' && <><path d="m8 8-4 4 4 4m8-8 4 4-4 4m-3-11-2 14" /></>}
      {name === 'eye' && <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z" /><circle cx="12" cy="12" r="3" /></>}
      {name === 'folder' && <><path d="M3 6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M3 9h18" /></>}
      {name === 'history' && <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2M4 5v4h4" /></>}
      {name === 'menu' && <><path d="M4 6h16M4 12h16M4 18h16" /></>}
      {name === 'mic' && <><rect x="9" y="2" width="6" height="13" rx="3" /><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8" /></>}
      {name === 'new' && <><path d="M12 5v14M5 12h14" /><circle cx="12" cy="12" r="9" /></>}
      {name === 'orbit' && <><circle cx="12" cy="12" r="3" /><ellipse cx="12" cy="12" rx="10" ry="5" transform="rotate(-28 12 12)" /><path d="M19 4h.01" /></>}
      {name === 'profile' && <><circle cx="12" cy="8" r="3.5" /><path d="M4 21a8 8 0 0 1 16 0" /></>}
      {name === 'settings' && <><circle cx="12" cy="12" r="3" /><path d="m19.4 15 .1.1a2 2 0 0 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2v.2a2 2 0 0 1-4 0V19a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 0 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 12H2.8a2 2 0 0 1 0-4H3a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 0 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9.9 1H10a2 2 0 0 1 4 0v.2a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 0 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21 7.9h.2a2 2 0 0 1 0 4H21a1.7 1.7 0 0 0-1.6 3.1z" /></>}
    </svg>
  );
}

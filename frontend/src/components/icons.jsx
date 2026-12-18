/** Small outline icons (24px grid, 1.6 stroke). Colour follows the surrounding text. */
const base = { viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true }
const make = (children) => (props) => <svg {...base} {...props}>{children}</svg>

export const MailIcon = make(<><rect x="3" y="5" width="18" height="14" rx="2.5" /><path d="m4 7 8 6 8-6" /></>)
export const UserIcon = make(<><circle cx="12" cy="8" r="3.6" /><path d="M5 20c.8-3.6 3.6-5.4 7-5.4s6.2 1.8 7 5.4" /></>)
export const LockIcon = make(<><rect x="4.5" y="10.5" width="15" height="10" rx="2.5" /><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" /></>)
export const EyeIcon = make(<><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" /><circle cx="12" cy="12" r="2.8" /></>)
export const EyeOffIcon = make(<><path d="M4 4l16 16" /><path d="M9.9 6a9 9 0 0 1 2.1-.5c6 0 9.5 6.5 9.5 6.5a16 16 0 0 1-3 3.8M6.2 7.8A16 16 0 0 0 2.5 12S6 18.5 12 18.5a9 9 0 0 0 4-.9" /><path d="M10 10a2.8 2.8 0 0 0 4 4" /></>)
export const ArrowIcon = make(<path d="M5 12h14m-5-5 5 5-5 5" />)
export const BookIcon = make(<><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15Z" /><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5" /></>)
export const PenIcon = make(<><path d="M4 20l4-1 11-11a2.1 2.1 0 0 0-3-3L5 16l-1 4Z" /><path d="m14 7 3 3" /></>)
export const PhoneIcon = make(<><rect x="7" y="2.5" width="10" height="19" rx="2.5" /><path d="M11 18.5h2" /></>)
export const PenNibMark = make(<><path d="M12 3 5 14l7 7 7-7-7-11Z" /><path d="M12 11v10M12 11a1.4 1.4 0 1 0 0-.01" /></>)
export const HeartIcon = make(<path d="M21 8.25c0-2.485-2.099-4.5-4.688-4.5-1.935 0-3.597 1.126-4.312 2.733-.715-1.607-2.377-2.733-4.313-2.733C5.1 3.75 3 5.765 3 8.25c0 7.22 9 12 9 12s9-4.78 9-12Z" />)
export const ChatIcon = make(<path d="M3 12.8c0 1.6 1.1 3 2.7 3.2 1.1.15 2.2.27 3.3.34.3.02.57.17.74.43L12 21l2.26-4.23c.17-.26.44-.41.74-.43 1.1-.07 2.2-.19 3.3-.34 1.6-.22 2.7-1.6 2.7-3.2V6.8c0-1.6-1.1-3-2.7-3.2A48 48 0 0 0 12 3c-2.4 0-4.8.18-7.3.6C3.1 3.8 3 5.2 3 6.8v6Z" />)
export const StarIcon = make(<path d="M12 3.5l2.4 5.2 5.6.5-4.2 3.8 1.2 5.6L12 15.6 7 18.6l1.2-5.6L4 9.2l5.6-.5L12 3.5Z" />)
export const MenuIcon = make(<path d="M4 7h16M4 12h16M4 17h16" />)
export const CloseIcon = make(<path d="M6 6l12 12M18 6 6 18" />)
export const ChevronIcon = make(<path d="m6 9 6 6 6-6" />)

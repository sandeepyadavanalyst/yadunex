import {
  BookOpen,
  Briefcase,
  Building2,
  Calendar,
  CreditCard,
  FileText,
  LayoutDashboard,
  LayoutGrid,
  type LucideIcon,
  type LucideProps,
  MapPin,
  Network,
  Inbox,
  Settings,
  ShieldCheck,
  UserCheck,
  Users,
  Circle,
  CalendarOff,
  ClipboardCheck,
  GraduationCap,
  Megaphone,
} from "lucide-react";


/** Server navigation names its icons (module manifests); unknown names fall back to a neutral dot. */
const NAV_ICONS: Record<string, LucideIcon> = {
  dashboard: LayoutDashboard,
  book: BookOpen,
  calendar: Calendar,
  users: Users,
  sitemap: Network,
  "user-check": UserCheck,
  briefcase: Briefcase,
  inbox: Inbox,
  grid: LayoutGrid,
  building: Building2,
  "map-pin": MapPin,
  shield: ShieldCheck,
  settings: Settings,
  "credit-card": CreditCard,
  file: FileText,
  "clipboard-check": ClipboardCheck,
  "calendar-off": CalendarOff,
  megaphone: Megaphone,
  "graduation-cap": GraduationCap,
};

export function NavIcon({ name, ...props }: LucideProps & { name: string }) {
  const Icon = NAV_ICONS[name] ?? Circle;
  return <Icon aria-hidden size={18} strokeWidth={1.75} {...props} />;
}

import type { NavItem } from "@yadunex/api-client";

/** Order of sidebar sections; groups the server doesn't know about follow alphabetically. */
const GROUP_ORDER = ["", "Academics", "People", "Administration"];

export interface NavGroup {
  label: string;
  items: NavItem[];
}

export function groupNavigation(items: NavItem[]): NavGroup[] {
  const groups = new Map<string, NavItem[]>();
  for (const item of items) {
    const g = item.group ?? "";
    groups.set(g, [...(groups.get(g) ?? []), item]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => {
      const ia = GROUP_ORDER.indexOf(a);
      const ib = GROUP_ORDER.indexOf(b);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
    })
    .map(([label, items]) => ({ label, items }));
}

/** Longest nav path that prefixes the current path ("/academics/sections/x" → Academics). */
export function activeNav(items: NavItem[], pathname: string): NavItem | undefined {
  return items
    .filter((n) => pathname === n.path || pathname.startsWith(n.path + "/"))
    .sort((a, b) => b.path.length - a.path.length)[0];
}

const SEGMENT_LABELS: Record<string, string> = {
  import: "Import",
  promotion: "Promotion",
  calendar: "Calendar",
  sections: "Sections",
  structure: "Structure",
  departments: "Departments",
  modules: "Modules",
  faculty: "Faculty",
  staff: "Staff",
  people: "People",
  profile: "Profile",
  notifications: "Notifications",
  attendance: "Attendance",
  students: "Students",
  take: "Register",
  comms: "Announcements",
  documents: "Documents",
  lms: "Courses",
  leave: "Leave",
  hr: "Staff",
};

const looksLikeId = (s: string) => /^[0-9a-f-]{32,36}$/i.test(s);

/** Breadcrumbs from the URL and the server's navigation labels. */
export function crumbsFor(items: NavItem[], pathname: string, lastLabel: string | null) {
  const crumbs: { label: string; href?: string }[] = [{ label: "Home", href: "/" }];
  if (pathname === "/") return crumbs;
  const segments = pathname.split("/").filter(Boolean);
  let href = "";
  segments.forEach((seg, i) => {
    href += `/${seg}`;
    const nav = items.find((n) => n.path === href);
    const isLast = i === segments.length - 1;
    const label = isLast && lastLabel ? lastLabel : nav?.label ?? SEGMENT_LABELS[seg] ?? (looksLikeId(seg) ? "Details" : seg);
    // Only link segments that are real pages (nav targets); "/people" or "/academics/sections" are not.
    crumbs.push({ label, href: isLast || !nav ? undefined : href });
  });
  return crumbs;
}

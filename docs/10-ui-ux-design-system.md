# YADUNEX — UI/UX Design System (Deliverable #13)

Design system codename: **Yadunex UI ("YUI")**. One token source drives web (Tailwind) and mobile (React Native), from `packages/design-tokens` built with Style Dictionary.

## 1. Design principles
1. **Clarity over density, except where density is the job.** Admin data tables are dense. Student and guardian screens are spacious and mobile-first.
2. **Context is always visible.** The current institute, campus, academic year and role are permanently shown in the shell. Users must always know "where" they are acting, because multi-tenant mistakes are costly.
3. **Progressive disclosure for configuration.** Sensible segment defaults, with "Advanced" sections collapsed.
4. **Consistent patterns for consistent tasks.** Every module uses the same list → detail → form → approval patterns.
5. **Accessible by default:** WCAG 2.2 AA, keyboard-first, screen-reader labelled, colour never the sole signal.
6. **Tenant-branded, system-consistent.** Tenants brand the logo, primary colour and login imagery. Layout, typography and semantic colours stay fixed so the product is supportable.

## 2. Tokens

### 2.1 Colour
| Token | Light | Dark | Use |
|---|---|---|---|
| `color.brand.primary` | Tenant-defined (default `#1D4ED8`) | auto-lightened | Primary actions, active nav |
| `color.brand.on-primary` | auto (white/black by contrast ≥ 4.5:1) | auto | Text on primary |
| `color.neutral.0–950` | Slate scale | inverted | Surfaces, borders, text |
| `color.surface.base / raised / sunken` | `#FFFFFF / #FFFFFF / #F8FAFC` | `#0B1220 / #111A2E / #070D18` | |
| `color.text.primary / secondary / disabled` | `#0F172A / #475569 / #94A3B8` | `#F1F5F9 / #94A3B8 / #475569` | |
| `color.success` | `#15803D` | `#4ADE80` | Present, paid, published |
| `color.warning` | `#B45309` | `#FBBF24` | Due soon, low attendance |
| `color.danger` | `#B91C1C` | `#F87171` | Absent, overdue, destructive |
| `color.info` | `#0369A1` | `#38BDF8` | Notices |

Tenant brand colours are validated on save. If contrast against white is < 4.5:1, the system generates an accessible shade for text/buttons and keeps the raw colour for decorative accents only.

### 2.2 Typography
- Font: **Inter** (Latin), with **Noto Sans** families as fallbacks for Indic, Arabic and other scripts (loaded per locale). Mobile uses system fonts plus Noto fallbacks.
- Scale (rem): `xs 0.75`, `sm 0.875`, `base 1`, `lg 1.125`, `xl 1.25`, `2xl 1.5`, `3xl 1.875`, `4xl 2.25`. Line-height 1.5 body, 1.25 headings.
- Tabular numerals (`font-variant-numeric: tabular-nums`) in tables and amounts.

### 2.3 Spacing, radius, elevation, motion
- 4-pt spacing scale: 0, 2, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64.
- Radius: `sm 4`, `md 8` (default), `lg 12`, `xl 16` (cards on mobile), `full`.
- Elevation: 0 (flat), 1 (cards), 2 (dropdowns), 3 (dialogs). Shadows are subtle; dark mode uses borders instead of shadows.
- Motion: 150 ms (micro), 250 ms (panels). Respects `prefers-reduced-motion`.

### 2.4 Breakpoints
`sm 640`, `md 768`, `lg 1024`, `xl 1280`, `2xl 1536`. Admin layouts are optimized for ≥ 1280 and fully usable down to 360 px (tables collapse to cards).

## 3. Application shell (web)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ [Logo] Institute ▾ │ Campus: North ▾ │ AY: 2026-27 ▾ │ 🔍 Search (⌘K)  🔔 3  👤 ▾ │  ← Top bar (context bar)
├────────────┬─────────────────────────────────────────────────────────────────┤
│ ☰ Nav      │  Breadcrumbs: Students › Directory                              │
│ Dashboard  │  Page header: Title · primary action · secondary actions        │
│ Students ▸ │ ┌───────────────────────────────────────────────────────────┐   │
│ Attendance │ │ Filters bar (saved views) │ Bulk actions │ Export │ Cols   │   │
│ Fees ▸     │ ├───────────────────────────────────────────────────────────┤   │
│ Exams ▸    │ │ Data table / content                                      │   │
│ …          │ └───────────────────────────────────────────────────────────┘   │
│ Settings   │                                                                 │
│ (role hat ▾)│                                                                │
└────────────┴─────────────────────────────────────────────────────────────────┘
```
- Navigation is generated from `/me/context.navigation`, which is built from module manifests ∩ entitlements ∩ permissions.
- Context switchers: changing **institute** performs a full context switch (new session, cache wipe, confirmation dialog naming the target institute). Changing **campus** or **year** applies a filter immediately.
- Persistent banners: read-only/suspended tenant, impersonation ("Support session by X until 14:00"), maintenance window, plan limit reached.

## 4. Component library (web: React + Tailwind + Radix primitives; mobile: RN equivalents)

| Category | Components |
|---|---|
| Inputs | TextField, NumberField, MoneyField (currency-aware), DatePicker (locale/calendar aware), DateRange, Select, Combobox (async search), MultiSelect, Checkbox, Radio, Switch, FileUpload (presigned, progress, AV status), PhoneInput (E.164), RichTextEditor (sanitized) |
| Data display | DataTable (server-side sort/filter/paging, column chooser, saved views, row selection, sticky header, responsive card mode), DescriptionList, Badge/StatusPill (semantic map per entity status), Avatar, Timeline (audit/history), EmptyState, Skeleton |
| Feedback | Toast, InlineAlert, Banner, ConfirmDialog (typed confirmation for destructive actions), ProgressBar, JobProgress (async job tracker) |
| Navigation | AppShell, SideNav, Breadcrumbs, Tabs, Stepper (wizards), CommandPalette (⌘K global search + actions) |
| Domain | ContextSwitcher (institute/campus/year/role), PermissionGate (`<Can permission="fees.invoice.create">`), EntitlementGate (upgrade prompt), ScopePicker (campus/department/section tree), ApprovalPanel (workflow steps, comments, approve/reject), AttendanceGrid (keyboard: P/A/L, bulk all-present), MarksEntryGrid (spreadsheet-like, validation per cell), FeeLedger, KPI StatCard, ChartCard |
| Charts | One chart wrapper (ECharts or Recharts) with the categorical palette from tokens; all charts have a table fallback for accessibility |

## 5. Interaction patterns
- **List → Detail → Edit:** detail in a page (not a modal) for core entities; side-sheet for quick edits.
- **Forms:** schema-driven where tenants can extend them (admission forms, custom fields), using a JSON-schema form renderer. Validation is client-side for UX and server-side for authority. Errors map from the Problem Details `errors[]` array.
- **Approvals:** every approvable entity shows an ApprovalPanel with status, current step, assignee, history and comments. The approval inbox is unified across modules ("My Approvals").
- **Destructive actions:** require confirmation that names the record. Financial reversals need a reason.
- **Async jobs:** show a non-blocking toast "Report is being prepared"; it appears in the notification centre when ready.
- **Empty states** explain what the screen is for and offer the primary action (or say who to contact if the user lacks permission).
- **Errors:** human text from `detail`; `request_id` is shown under "Details" for support.

## 6. Content & localization
- All strings live in ICU MessageFormat catalogs (`packages/i18n`). There are no strings in components.
- Tenant terminology overrides: tenants can rename domain terms ("Class" vs "Grade" vs "Batch", "Semester" vs "Term") via a terminology dictionary layered over the locale.
- Date, number and currency formatting via `Intl`, using the tenant/campus locale and the user's preference.
- RTL support through logical CSS properties (`ms-`, `me-`), mirrored icons where meaningful.

## 7. Accessibility checklist (per component, enforced in Storybook + axe CI)
Focus visible (2 px ring, brand-independent colour); hit targets ≥ 44×44 on mobile and 24×24 on desktop; labels and descriptions linked; live regions for toasts and async results; tables with proper headers and captions; colour contrast ≥ 4.5:1 for text and ≥ 3:1 for UI; and no motion-only cues.

## 8. Mobile design specifics
- Bottom tab bar (max 5) per role. Header with institute logo + switcher.
- Role home screens:
  - **Student:** Today (timetable, attendance status, due assignments), Learn, Results, Fees, Profile.
  - **Guardian:** Children carousel → Today, Attendance, Fees (pay), Results, Messages.
  - **Faculty:** Today (my classes → one-tap attendance), Assignments, Marks, Leave, Messages.
  - **Admin/Director:** KPIs, Approvals, Notices, Search.
- Native capabilities: camera (document upload, profile photo with crop), QR scanner (attendance check-in, library, certificate verify), biometrics (unlock), push deep links (`yadunex://t/{tenant_slug}/fees/invoices/{id}`). Before navigating, the app checks the tenant in the link; if it differs from the active tenant, it asks for a switch, and only if the user has a membership there.
- Offline indicator plus a sync queue screen ("3 attendance submissions waiting").

## 9. Implementation status (web, December 2026)

What is built, where it lives, and what is still open. Checked against the frontend checklist from the product review.

### 9.1 Design system
| Item | Status | Where |
|---|---|---|
| Colour roles, typography, spacing (4 px grid), radius, shadows | Done | `packages/design-tokens/tokens.css` (`@theme static`) |
| Light / dark / system theme | Done. Dark is a set of re-pointed variables, not `dark:` variants. Applied before first paint (no flash), saved to the account (`preferences.theme`) so it follows the user across devices | `tokens.css`, `@yadunex/ui/theme`, user menu, Profile → Preferences |
| Tenant brand colour in both themes | Done. Contrast-checked: darkened for white text (light), lightened against the dark surface (dark) | `@yadunex/ui/brand` |
| Chart palette | Done. Six categorical slots in fixed order, validated with the dataviz palette checker in both themes (adjacent CVD ΔE ≥ 10, normal-vision ΔE ≥ 20). Slots 2–5 are under 3:1 on white, so every chart has direct value labels and a table view | `--color-chart-*` |

### 9.2 Shell and navigation
- **Sidebar:** collapsible to icons (remembered per browser); sections (Academics, People, Administration) come from the server (`NavItem.group`), so menus stay role-based and module-aware. Below `md` the sidebar becomes a drawer.
- **Top bar:** institute switcher (confirmed, full reload), campus switcher, search, notification bell, account menu (profile, theme, sign out). A skip link is the first focusable element.
- **Breadcrumbs:** built from the URL and server nav labels; detail pages name the record (`usePageCrumb`). Segments with no page of their own are not links.
- **Command palette:** Ctrl/⌘+K or `/`. It jumps to pages and actions, and runs global search (`GET /search`: students, applications, sections, faculty, staff). Each module provides its own search through a registry and reuses its list scope rules, so search never shows a record the person couldn't open.

### 9.3 Components (`@yadunex/ui`)
- **Basics:** Button, Field / Input / Select / Textarea / Checkbox, Card, Badge, Banner, PageHeader, Dialog (native `<dialog>`, sizes), Drawer, Popover, Tabs (arrow keys), Breadcrumbs, Avatar, Kbd.
- **StatCard:** icon, trend and drill-down.
- **EmptyState:** icon, title and action.
- **Feedback:** Skeleton / PageSkeleton, ToastProvider / `useToast` (errors stay until dismissed), ConfirmProvider / `useConfirm` (optional type-to-confirm). Every destructive action asks first: disable module, unassign teacher, remove subject, unlink guardian, close cycle, sign out a device.
- **DataTable:** client- or server-side search, sorting (`aria-sort`), pagination, toolbar slots for filters, skeleton rows, columns hidden on small screens, and CSV export of all pages. CSV cells are formula-escaped against injection and carry a UTF-8 BOM so Excel opens Indic names correctly.
- **Charts:** BarList and ColumnChart. One series and one hue each, hover and focus tooltips, selective labels, and a "Show as table" view.
- **Forms:** FormErrors summary (focus moves there on a failed submit), `useDraft` autosave (sessionStorage; used by the public application form and "Add student"; never for secrets).
- **Error handling:** an error boundary per portal page (the shell stays usable), plus a global error page and a 404 page.

### 9.4 Pages
- **Dashboard (role-aware):** KPIs from scoped `students/stats` and `admissions/stats`, a "Waiting for you" approvals list, charts, recent activity, notifications, and "My children" / "My record".
- **Profile & security:** profile in the current institute, password change (signs out other devices), two-step verification setup, signed-in devices with sign-out, and preferences.
- **Forgot / reset password:** no account oracle. The emailed link is single-use, lasts 60 minutes and revokes every session. The token is removed from the address bar.
- **Notifications:** an all / unread inbox. The bell polls every 60 s while the tab is visible.
- **Students:** server paging and sorting, filters, CSV export, and a new **Transfers** tab where approvers decide (separation of duties is shown clearly).

### 9.5 PWA
- Manifest, icons (including maskable) and an offline page.
- The service worker caches only hashed build assets and icons. It never caches `/bff` responses or HTML, so no institute data stays on a shared device.
- It is registered in production builds only.

### 9.6 Accessibility checks
- The E2E runs **axe-core** (WCAG 2.0/2.1 A and AA) on the dashboard, students, transfers, admissions, profile, security, notifications and login pages, in light **and** dark themes. Serious or critical findings fail CI.
- Fixed so far: an accessible name that didn't match its visible label (WCAG 2.5.3).
- Theme variables that Tailwind had dropped, including the focus-ring colour, are now always emitted (`@theme static`).

### 9.7 Not built yet
| Item | Why | Plan |
|---|---|---|
| File management | Built in Phase 6: uploads checked by content, storage quota, owner-decided access, safe downloads through the BFF. Still open: S3 backend, malware scanning, inline previews beyond images/PDF | Phase 6 follow-ups |
| Reports with PDF/Excel export | CSV export and print-to-PDF (print stylesheet hides the chrome) exist; a server-side report engine does not | Reports module (roadmap P8) |
| Real-time notifications | The bell polls; push and SSE wait for the notify delivery worker | With the comms module |
| Density preference (compact tables) | The preference is stored; the UI doesn't use it yet | Follow-up |
| Storybook and visual regression | Components are covered by typecheck, unit tests, E2E and axe | Follow-up |

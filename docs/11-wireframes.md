# YADUNEX — Desktop & Mobile Wireframes (Deliverables #14, #15)

Low-fidelity wireframes that define layout, information hierarchy and the key actions. Visual design follows `10-ui-ux-design-system.md`. Every widget is a **registered dashboard widget** (contributed by a module, gated by entitlement and permission). Tenants can rearrange or hide widgets per role.

---

## A. Desktop wireframes (#14)

### A1. Platform Super Admin — Platform Dashboard (`admin.<domain>`)
```
┌ YADUNEX PLATFORM CONSOLE ─────────────────────── 🔍 Tenants, users…   🔔  SA ▾ ┐
│ Dashboard │ Tenants │ Plans │ Subscriptions │ Billing │ Modules │ Usage │       │
│ Health │ Announcements │ Audit │ Security │ Releases │ Settings                 │
├───────────────────────────────────────────────────────────────────────────────┤
│ ┌Institutes┐┌Active────┐┌Suspended┐┌Campuses┐┌Users────┐┌Active 30d┐            │
│ │  1,248   ││  1,102   ││   37    ││ 3,410  ││ 2.9 M   ││ 1.7 M    │            │
│ └──────────┘└──────────┘└─────────┘└────────┘└─────────┘└──────────┘            │
│ ┌Students──┐┌Faculty───┐┌MRR──────┐┌Expiring 30d┐┌Storage────┐┌API req/min┐    │
│ │ 2.1 M    ││ 96 k     ││ ₹ 1.9 Cr││    54      ││ 38 / 60 TB││  41 k     │    │
│ └──────────┘└──────────┘└─────────┘└────────────┘└───────────┘└───────────┘    │
│ ┌ Revenue & tenant growth (12 mo) ───────────┐ ┌ Platform health ─────────────┐│
│ │ line: MRR · bars: new / churned tenants    │ │ API p95 212ms ● Error 0.08% ● ││
│ └────────────────────────────────────────────┘ │ Queue lag 2s ● DB repl 0.4s ● ││
│ ┌ Module adoption (% tenants enabled) ───────┐ │ Last backup 05:00 ✓ DR test ✓ ││
│ │ Attendance ███████████ 96%                 │ └──────────────────────────────┘│
│ │ Fees       ██████████  91%   LMS ████ 38%  │ ┌ Pending approvals ────────────┐│
│ └────────────────────────────────────────────┘ │ 6 registrations · 2 refunds   ││
│ ┌ Recent platform activity ──────────────────────────────────────────────────┐ │
│ │ 05:31 Tenant "Sunrise Academy" upgraded Standard→Professional  (billing)   │ │
│ │ 05:12 Support grant: R. Singh → "Apex Coaching" read-only 2h (ticket #882) │ │
│ └────────────────────────────────────────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────────────────────────────┘
```

### A2. Platform — Tenant detail
```
Tenants › Sunrise Group of Schools                     [Suspend] [Impersonate*] [⋯]
Status: ● Active   Plan: Professional v3 (annual, renews 2027-04-01)   Region: ap-south
Tabs: Overview │ Subscription │ Modules │ Usage & limits │ Domains │ Campuses │ Audit │ Notes
┌ Usage vs limits ───────────────────────┐ ┌ Modules ───────────────────────────────┐
│ Students   6,420 / 10,000  ███████░░  │ │ ☑ Attendance ☑ Fees ☑ Exams ☑ LMS     │
│ Campuses   4 / 10          ████░░░░░  │ │ ☐ Placement (not in plan) [Add-on]     │
│ Storage    61 / 250 GB     ██░░░░░░░  │ │ Overrides: +2 campuses (exp 2027-03)   │
└────────────────────────────────────────┘ └────────────────────────────────────────┘
*Impersonate opens the "support access grant" dialog: reason, ticket, scope, duration.
```

### A3. Institute Admin — Institute Dashboard
```
┌[Sunrise logo] Sunrise Group ▾│ Campus: All campuses ▾│ AY 2026-27 ▾│🔍 ⌘K │🔔│👤┐
├──────────┬────────────────────────────────────────────────────────────────────┤
│Dashboard │ Good morning, Anita              [+ Admit student] [+ Announcement] │
│Institute │ ┌Students┐┌Today's attendance┐┌Fee collected (MTD)┐┌Outstanding dues┐ │
│Campuses  │ │ 6,420  ││ 92.4% ▲0.6       ││ ₹ 48.2 L / 61 L   ││ ₹ 1.3 Cr       │ │
│Academics │ └────────┘└──────────────────┘└───────────────────┘└────────────────┘ │
│Admissions│ ┌ Campus comparison ─────────────────────────────────────────────────┐ │
│Students  │ │ Campus    Students  Attendance  Collection%  Avg result  Faculty   │ │
│Faculty   │ │ North       2,110      94.1%       82%          71%         96     │ │
│Staff     │ │ South       1,870      90.2% ⚠     67% ⚠        68%         81     │ │
│Attendance│ │ East        1,640      93.0%       79%          73%         74     │ │
│Fees      │ └────────────────────────────────────────────────────────────────────┘ │
│Exams     │ ┌ My approvals (7) ──────────────┐ ┌ Plan & usage ──────────────────┐ │
│Reports   │ │ Concession – R. Das  ₹12,000 ▸ │ │ Professional · renews 01 Apr   │ │
│Users&Roles││ Transfer – 9B→9C  (South)    ▸ │ │ Students 64% · Storage 24%     │ │
│Settings  │ │ Fee structure 2027 (North)   ▸ │ │ [View billing]                 │ │
│Billing   │ └────────────────────────────────┘ └────────────────────────────────┘ │
└──────────┴────────────────────────────────────────────────────────────────────┘
```

### A4. Institute Admin — Roles & Permissions editor
```
Users & Roles › Roles › Coordinator (cloned from template "Coordinator")   [Save] [Clone]
┌ Modules ──────┐ ┌ Permissions: Attendance ────────────────────────────────────────┐
│ Students      │ │ Resource       View Create Update Delete Approve Export Config  │
│▸Attendance    │ │ Records         ☑     ☑      ☑      ☐      –       ☑      –     │
│ Timetable     │ │ Condonation     ☑     –      –      –      ☑       ☐      –     │
│ Fees (locked: │ │ Settings        ☑     –      –      –      –       –      ☑     │
│  not entitled)│ │ Legend: ☑ allow  ☒ deny  ☐ not granted                          │
└───────────────┘ └─────────────────────────────────────────────────────────────────┘
Members with this role (34) — scope column shows Campus / Department / Program
[Preview as user…] shows the effective permissions and nav for a chosen member
```

### A5. Configuration — Institute → Campus inheritance
```
Settings › Attendance                                   Scope: [Institute ▾ | North | South]
┌ Minimum attendance %      [ 75 ]      Campus overrides: ○ Inherit ● Allowed ○ Locked ┐
│   North: inherits (75)   South: 70 (override by P. Rao, 2026-07-01) [view history]   │
├ Attendance mode           (●) Daily ( ) Period-wise ( ) Session   [Locked 🔒]          ┤
├ Edit window (hours)       [ 48 ]                                                       ┤
└ Effective from            [ 2026-06-01 ]   Change reason* [___________________]  [Save]┘
```

### A6. Finance Manager — Fees Dashboard
```
Fees ▸ Dashboard            Campus: North ▾   AY 2026-27 ▾      [+ Collect payment] [Generate invoices]
┌Billed┐┌Collected┐┌Outstanding┐┌Overdue >30d┐┌Online share┐┌Concessions┐
│₹3.2Cr││ ₹2.6 Cr ││ ₹ 0.6 Cr  ││ ₹ 0.21 Cr  ││   46%      ││ ₹ 14 L    │
┌ Collection trend (daily, by method) ──────┐ ┌ Dues by class ──────────────────────┐
│ stacked bars: UPI / Card / Cash / Cheque  │ │ Grade 10  ₹ 8.2 L  ████████         │
└───────────────────────────────────────────┘ │ Grade 9   ₹ 6.9 L  ██████           │
┌ Recent receipts ─────────────────────────────────────────────────────────────────┐
│ RCPT/N/26-27/004512  Aarav M. (10-A)  ₹ 18,500  UPI  05:21  ✓ reconciled   [⋯] │
└──────────────────────────────────────────────────────────────────────────────────┘
```

### A7. Faculty — Web "My Day"
```
My Day — Tue 2 Dec                        Campus: North
┌ Classes today ─────────────────────────────────────────────┐ ┌ To do ─────────────┐
│ 08:00 10-A Mathematics  Room 204  [Mark attendance ✓ done] │ │ 23 submissions to  │
│ 09:00 9-B  Mathematics  Room 112  [Mark attendance]        │ │   grade (10-A HW5) │
│ 11:00 Free                                                 │ │ Marks entry due:   │
│ 12:00 10-C Mathematics  Lab 2     [Mark attendance]        │ │   Unit Test 3 (Fri)│
└────────────────────────────────────────────────────────────┘ └────────────────────┘
Attendance grid (9-B): keys P / A / L, [All present], search; 38 students; [Submit]
```

### A8. Examination Controller — Results pipeline
```
Exams › Term 1 Final (2026-27) — North         Status: Moderation
Stepper: Schedule ✓ → Hall tickets ✓ → Marks entry ✓ → Moderation ● → Compute → Publish
┌ Marks entry completion by paper ──────────────────────────┐ ┌ Actions ──────────────┐
│ 10-A Maths  ██████████ 100% verified                      │ │ [Compute results]     │
│ 10-B Sci    ███████░░░  72% (3 teachers pending) [Remind] │ │ [Preview report cards]│
└───────────────────────────────────────────────────────────┘ │ [Publish] (Director   │
                                                              │  approval required)  │
```

### A9. Student / Guardian — Web portal (responsive)
```
[Logo] Sunrise · Aarav Mehta (10-A) ▾  (guardian: switch child)
┌ Attendance  ┐┌ Fees due      ┐┌ Next exam   ┐┌ Latest result ┐
│ 93% ✓ ≥75%  ││ ₹ 18,500 by   ││ Maths, Fri  ││ Unit Test 2   │
│             ││ 10 Dec [Pay]  ││ 09:00 R-204 ││ 84% (A)       │
Timetable today · Assignments due · Announcements
```

---

## B. Mobile wireframes (#15)

### B1. Login & institute selection
```
┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────┐
│     YADUNEX         │  │ Choose institute    │  │ Switch institute?   │
│ (or tenant logo if  │  │ ┌─────────────────┐ │  │                     │
│  opened via link)   │  │ │[logo] Sunrise   │ │  │ You are switching   │
│ Email / phone       │  │ │ Parent · 2 kids │ │  │ FROM Sunrise Group  │
│ [_______________]   │  │ └─────────────────┘ │  │ TO   Apex Coaching  │
│ Password / OTP      │  │ ┌─────────────────┐ │  │                     │
│ [_______________]   │  │ │[logo] Apex Coach│ │  │ Unsaved offline     │
│ [ Sign in ]         │  │ │ Faculty         │ │  │ data: none ✓        │
│ Use OTP instead     │  │ └─────────────────┘ │  │ [Cancel] [Switch]   │
│ 👆 Unlock with Face │  │ Only institutes you │  └─────────────────────┘
└─────────────────────┘  │ belong to are shown │
                         └─────────────────────┘
```

### B2. Guardian home (multi-child)
```
┌─────────────────────┐
│ [logo] Sunrise   🔔2│
│ ◀ Aarav (10-A) ▶    │  ← swipe between linked children
│ ┌Today────────────┐ │
│ │ ✓ Present 08:02 │ │
│ │ 6 periods today │ │
│ └─────────────────┘ │
│ ┌Fees─────────────┐ │
│ │ ₹18,500 due 10/12│ │
│ │ [ Pay now ]     │ │
│ └─────────────────┘ │
│ ┌Results──────────┐ │
│ │ Unit Test 2: 84%│ │
│ └─────────────────┘ │
│ Notices (3) ›       │
├─────────────────────┤
│ 🏠  📅  💳  💬  👤   │
└─────────────────────┘
```

### B3. Faculty — Mark attendance (offline-capable)
```
┌─────────────────────┐   ┌─────────────────────┐
│ ◀ 9-B Maths · P2    │   │ Sync queue           │
│ 02 Dec · 38 students│   │ ⚠ Offline            │
│ [All present]  🔍   │   │ 9-B P2  waiting ⟳    │
│ ┌─────────────────┐ │   │ 10-C P4 waiting ⟳    │
│ │01 Aarav M.  P A L│ │   │ Last sync 08:41      │
│ │02 Bhavya K. P A L│ │   │ [Retry now]          │
│ │03 Chirag S. P A L│ │   └─────────────────────┘
│ │ …               │ │
│ └─────────────────┘ │
│ P 35 · A 2 · L 1    │
│ [ Submit ] (queued  │
│  if offline)        │
└─────────────────────┘
```

### B4. Student — Today / assignment submission / QR check-in
```
┌─────────────────────┐ ┌─────────────────────┐ ┌─────────────────────┐
│ Hi Aarav    🔔      │ │ ◀ HW5: Quadratics   │ │ ◀ Scan to check in  │
│ Attendance 93% ✓    │ │ Due today 23:59     │ │ ┌─────────────────┐ │
│ ┌Now: Maths R-204─┐ │ │ Instructions…       │ │ │   [ camera ]    │ │
│ │ 09:00–09:45     │ │ │ 📎 Add files        │ │ │   ▢ QR frame    │ │
│ └─────────────────┘ │ │  [📷 Camera][📁 File]│ │ └─────────────────┘ │
│ Due: HW5 (today) ›  │ │ hw5_p1.jpg ✓        │ │ Session code valid  │
│ Next exam: Fri ›    │ │ [ Submit ]          │ │ 60s, geo-checked    │
├─────────────────────┤ └─────────────────────┘ └─────────────────────┘
│ 🏠  📚  📝  💳  👤   │
└─────────────────────┘
```

### B5. Director — Mobile KPIs & approvals
```
┌─────────────────────┐ ┌─────────────────────┐
│ Sunrise · All ▾     │ │ ◀ Concession request │
│ Attendance  92.4%   │ │ R. Das (8-C)         │
│ Collection  79% MTD │ │ ₹12,000 · Sibling    │
│ Approvals (7) ›     │ │ Requested by: Coord. │
│ ⚠ South attendance  │ │ Docs: 📄 sibling.pdf │
│   below 91% ›       │ │ Comment [_________]  │
├─────────────────────┤ │ [Reject]  [Approve]  │
│ 🏠  ✅  📊  🔔  👤   │ └─────────────────────┘
└─────────────────────┘
```

### B6. Payment flow (mobile)
`Fees → Invoice detail → Pay → Gateway sheet (UPI/Card/Netbanking, provider SDK) → Processing (polls server; never trusts the client callback alone) → Success with receipt PDF + share`. If the app is killed mid-payment, the server-side webhook still completes the payment and the receipt arrives via push.

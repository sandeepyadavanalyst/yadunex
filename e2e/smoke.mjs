// Full-stack journey across the platform console and the tenant portal (real backend, real database).
import { createHmac } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const ADMIN = "http://127.0.0.1:3001";
const WEB = "http://127.0.0.1:3000";
const OUT = process.env.YX_OUT;
const MAIL_DIR = process.env.YX_EMAIL_FILE_PATH;

function totp(secret, offset = 0) {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const c of secret.replace(/=+$/, "")) bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + offset));
  const h = createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

function inviteToken(email) {
  for (const f of readdirSync(MAIL_DIR).sort().reverse()) {
    const body = readFileSync(join(MAIL_DIR, f), "utf8").replace(/=\r?\n/g, "");
    if (body.includes(email)) return body.match(/token=([^\s]+)/)[1];
  }
  throw new Error(`no invitation for ${email}`);
}

const step = (msg) => console.log(`  ✓ ${msg}`);
const expect = (cond, msg) => {
  if (!cond) throw new Error(`FAILED: ${msg}`);
};

const browser = await chromium.launch();
try {
  // ---------------- Platform console ----------------
  const admin = await (await browser.newContext({ viewport: { width: 1360, height: 860 } })).newPage();
  await admin.goto(`${ADMIN}/login`);
  await admin.getByLabel("Email").fill("root@yadunex.test");
  await admin.getByLabel("Password").fill("Platform-Admin-Pass-2026!");
  await admin.getByRole("button", { name: "Sign in" }).click();
  await admin.waitForURL(`${ADMIN}/mfa-setup`);
  step("platform console forces MFA enrolment for staff without a second factor");
  await admin.getByRole("button", { name: "Start setup" }).click();
  const secret = (await admin.getByTestId("totp-secret").textContent()).trim();
  await admin.getByLabel("Enter the 6-digit code to confirm").fill(totp(secret));
  await admin.getByRole("button", { name: "Confirm and continue" }).click();
  await admin.getByRole("heading", { name: "Platform dashboard" }).waitFor();
  step("MFA enrolled; console unlocked");

  await admin.getByRole("link", { name: "Institutes" }).click();
  await admin.getByRole("button", { name: "Onboard institute" }).click();
  await admin.getByLabel("Display name").fill("Sunrise Academy");
  await admin.getByLabel("Legal name").fill("Sunrise Education Trust");
  await admin.getByLabel("Subdomain").fill("sunrise");
  await admin.getByLabel("Time zone").fill("Asia/Kolkata");
  await admin.getByLabel("Currency").fill("INR");
  await admin.getByLabel("Plan", { exact: true }).selectOption("standard");
  await admin.getByRole("button", { name: "Add campus" }).click();
  await admin.getByLabel("Campus 2 code").fill("NORTH");
  await admin.getByLabel("Campus 2 name").fill("North Campus");
  await admin.getByLabel("Admin email").fill("principal@sunrise.test");
  await admin.getByLabel("Admin first name").fill("Priya");
  await admin.getByRole("button", { name: "Create institute" }).click();
  await admin.getByRole("link", { name: "Sunrise Academy" }).waitFor();
  await admin.screenshot({ path: `${OUT}/01-console-institutes.png` });
  step("institute onboarded from the console");

  // ---------------- Invitation → portal ----------------
  const web = await (await browser.newContext({ viewport: { width: 1360, height: 860 } })).newPage();
  await web.goto(`${WEB}/accept-invite?token=${encodeURIComponent(inviteToken("principal@sunrise.test"))}`);
  await web.getByLabel("Password").fill("Sunrise-Principal-1!");
  await web.getByRole("button", { name: "Accept invitation" }).click();
  await web.getByText("You're in").waitFor();
  step("invitation accepted via the emailed link");

  await web.goto(`${WEB}/login`);
  await web.getByLabel("Email or phone").fill("principal@sunrise.test");
  await web.getByLabel("Password").fill("Sunrise-Principal-1!");
  await web.getByRole("button", { name: "Sign in" }).click();
  await web.getByRole("heading", { name: /Welcome/ }).waitFor();
  const cookies = await web.context().cookies();
  expect(cookies.every((c) => c.httpOnly && c.sameSite === "Strict"), "auth cookies must be httpOnly + SameSite=Strict");
  expect(!(await web.evaluate(() => document.cookie)).includes("yxw_"), "tokens must not be readable by JavaScript");
  await web.getByText("member.join").waitFor(); // recent activity loaded
  await web.screenshot({ path: `${OUT}/02-portal-dashboard.png` });
  step("signed in to the portal; tokens are httpOnly and invisible to JavaScript");

  await web.getByRole("link", { name: "Campuses" }).click();
  await web.getByRole("link", { name: "North Campus" }).waitFor();
  step("campuses listed from the tenant API");

  await web.getByRole("link", { name: "Settings" }).click();
  const dateRow = web.getByRole("row", { name: /Date display format/ });
  await dateRow.getByRole("button", { name: "Edit" }).click();
  const dialog = web.getByRole("dialog");
  await dialog.getByLabel("Value", { exact: true }).selectOption("YYYY-MM-DD");
  await dialog.getByLabel("Reason for change").fill("ISO dates across the group");
  await dialog.getByRole("button", { name: "Save" }).click();
  await dateRow.getByText("YYYY-MM-DD").waitFor();
  await web.getByLabel("Campus").selectOption({ label: "North Campus" });
  await web.getByText("Showing effective values for: North Campus").waitFor();
  await web.getByRole("row", { name: /Date display format/ }).getByText("institute", { exact: true }).waitFor();
  await web.screenshot({ path: `${OUT}/03-portal-settings-campus.png` });
  step("institute setting changed; campus view shows the inherited value");
  await web.getByLabel("Campus").selectOption({ label: "All my campuses" });

  await web.goto(`${WEB}/settings/modules`);
  await web.getByRole("row", { name: /Student Attendance/ }).getByRole("button", { name: "Enable" }).click();
  await web.getByText(/Enable required modules first/).waitFor();
  await web.getByRole("button", { name: "Enable with dependencies" }).click();
  await web.getByText("Student Attendance enabled.").waitFor();
  step("module enablement enforces dependencies");

  // ---------------- Plan, limits and upgrade (Phase 3) ----------------
  await web.goto(`${WEB}/billing`);
  await web.getByText("Standard", { exact: true }).waitFor();
  await web.getByText("2 of 3").waitFor(); // campuses used vs plan limit
  await web.screenshot({ path: `${OUT}/05-portal-billing.png` });
  step("portal shows plan, usage against limits and the onboarding invoice");

  await web.goto(`${WEB}/settings/modules`);
  const lmsRow = web.getByRole("row", { name: /Learning Management System/ });
  await lmsRow.getByText("not in your plan").waitFor();
  expect((await lmsRow.getByRole("button", { name: "Enable" }).count()) === 0, "un-entitled module cannot be enabled");
  step("modules outside the plan are marked and cannot be enabled");

  await web.goto(`${WEB}/campuses`);
  for (const [code, name] of [["EAST", "East Campus"], ["WEST", "West Campus"]]) {
    await web.getByRole("button", { name: "Add campus" }).click();
    await web.getByLabel("Code").fill(code);
    await web.getByLabel("Name", { exact: true }).fill(name);
    await web.getByRole("button", { name: "Create" }).click();
    if (code === "EAST") await web.getByRole("link", { name: "East Campus" }).waitFor();
  }
  await web.getByText("Your plan allows 3 campuses.", { exact: false }).waitFor();
  await web.screenshot({ path: `${OUT}/06-portal-plan-limit.png` });
  await web.keyboard.press("Escape");
  step("the 4th campus is refused with a clear plan-limit message");

  await web.goto(`${WEB}/billing`);
  await web.getByRole("button", { name: "Request plan change" }).click();
  await web.getByRole("dialog").getByLabel("Plan").selectOption("professional");
  await web.getByRole("button", { name: "Send request" }).click();
  await web.getByText(/Request sent/).waitFor();
  step("institute admin requested an upgrade");

  await admin.getByRole("link", { name: "Billing" }).click();
  await admin.getByText("Open plan-change requests").waitFor();
  await admin.getByRole("button", { name: /^YX\// }).first().click();
  const invoiceDialog = admin.getByRole("dialog");
  await invoiceDialog.getByLabel("Reference").fill("UTR-0001");
  await invoiceDialog.getByRole("button", { name: "Record payment" }).click();
  await invoiceDialog.getByText("paid", { exact: true }).waitFor();
  await admin.screenshot({ path: `${OUT}/07-console-invoice-paid.png` });
  await invoiceDialog.getByRole("button", { name: "Close" }).click();
  await admin.getByRole("button", { name: "Mark done" }).click();
  step("console recorded the payment for the onboarding invoice");

  await admin.getByRole("link", { name: "Institutes" }).click();
  await admin.getByRole("link", { name: "Sunrise Academy" }).click();
  await admin.getByLabel("Change plan").selectOption("professional");
  await admin.getByRole("button", { name: "Apply" }).click();
  await admin.getByText(/Plan changed now/).waitFor();
  await admin.screenshot({ path: `${OUT}/08-console-subscription.png`, fullPage: true });
  step("console upgraded the plan immediately (prorated invoice issued)");

  await web.goto(`${WEB}/settings/modules`);
  await web.getByRole("row", { name: /Learning Management System/ }).getByRole("button", { name: "Enable" }).waitFor();
  step("the upgrade took effect in the portal at once");

  // ---------------- Academic foundation (Phase 4) ----------------
  await web.goto(`${WEB}/academics`);
  await web.getByRole("heading", { name: "K-12 school" }).waitFor();
  await web.screenshot({ path: `${OUT}/09-portal-templates.png` });
  await web.getByRole("button", { name: "Use this template" }).first().click();
  await web.getByText(/Created 3 programs/).waitFor();
  await web.getByRole("link", { name: "Grade 1 A" }).waitFor();
  step("K-12 template built departments, programs, subjects, the current year and sections");

  for (const section of ["Grade 1 A", "Grade 2 A"]) {
    await web.goto(`${WEB}/academics`);
    await web.getByRole("link", { name: section }).click();
    await web.getByLabel("Assign teacher to English").selectOption({ label: "Priya" });
    await web.getByText(/Teacher assigned/).waitFor();
  }
  await web.screenshot({ path: `${OUT}/10-portal-section.png` });
  step("teacher assigned to English in two sections");

  await web.goto(`${WEB}/timetable`);
  await web.getByRole("button", { name: "New timetable" }).click();
  const tt = web.getByRole("dialog");
  await tt.getByLabel("Name").fill("Main timetable");
  await tt.getByLabel("Campus").selectOption({ label: "Main Campus" });
  await tt.getByLabel("Bell schedule").selectOption({ label: "School day" });
  await tt.getByRole("button", { name: "Create draft" }).click();
  await web.getByLabel("Section").selectOption({ label: "Grade 1 A" });
  await web.getByLabel("Mon P1").selectOption({ label: "English" });
  await web.getByLabel("Tue P1").selectOption({ label: "Mathematics" });
  await web.getByRole("button", { name: "Save section" }).click();
  await web.getByText("Saved 2 lessons.").waitFor();
  await web.getByLabel("Section").selectOption({ label: "Grade 2 A" });
  await web.getByLabel("Mon P1").selectOption({ label: "English" }); // same teacher, same period → clash
  await web.getByRole("button", { name: "Save section" }).click();
  await web.getByText(/Teacher already booked in Mon P1 \(Grade 1 A\)/).waitFor();
  await web.screenshot({ path: `${OUT}/11-portal-timetable-clash.png` });
  step("timetable clash is reported per cell and nothing is saved");
  await web.getByLabel("Mon P1").selectOption({ label: "English" });
  await web.getByLabel("Mon P1").selectOption("");
  await web.getByLabel("Wed P2").selectOption({ label: "English" });
  await web.getByRole("button", { name: "Save section" }).click();
  await web.getByText("Saved 1 lessons.").waitFor();
  await web.getByRole("button", { name: "Publish" }).click();
  await web.getByText(/Published/).waitFor();
  await web.getByText("My week").waitFor(); // the admin also teaches, so their week appears
  await web.screenshot({ path: `${OUT}/12-portal-timetable-published.png`, fullPage: true });
  step("timetable published; the teacher's own week is shown");

  // ---------------- People: admission → enrollment → guardian with two children (Phase 5) ----------------
  await web.goto(`${WEB}/settings/modules`);
  await web.getByRole("row", { name: /Admission & Enrollment/ }).getByRole("button", { name: "Enable" }).click();
  await web.getByText("Admission & Enrollment enabled.").waitFor();
  await web.goto(`${WEB}/admissions`);
  await web.getByRole("button", { name: "New admission cycle" }).click();
  const cyc = web.getByRole("dialog");
  await cyc.getByLabel("Cycle name").fill("2027 intake");
  await cyc.getByLabel("Campus").selectOption({ label: "Main Campus" });
  const closes = new Date(Date.now() + 20 * 86400000).toISOString().slice(0, 10);
  await cyc.getByLabel("Closes").fill(closes);
  await cyc.getByLabel("Grade 1", { exact: true }).check();
  await cyc.getByLabel("Extra question (optional)").fill("Previous school");
  await cyc.getByRole("button", { name: "Create" }).click();
  await web.getByRole("row", { name: /2027 intake/ }).getByRole("button", { name: "Open" }).click();
  await web.getByRole("row", { name: /2027 intake/ }).getByText("accepting").waitFor();
  step("admission cycle created and opened");

  const applicant = await (await browser.newContext({ viewport: { width: 1000, height: 900 } })).newPage();
  await applicant.goto(`${WEB}/apply/sunrise`);
  await applicant.getByLabel("Applying for").selectOption({ index: 1 });
  await applicant.getByLabel("Student first name").fill("Kabir");
  await applicant.getByLabel("Student last name").fill("Rao");
  await applicant.getByLabel("Date of birth").fill("2020-04-02");
  await applicant.getByLabel("Guardian first name").fill("Ravi");
  await applicant.getByLabel("Guardian last name").fill("Rao");
  await applicant.getByLabel("Guardian email").fill("ravi@parents.test");
  await applicant.getByLabel("Relationship").selectOption("father");
  await applicant.getByLabel("Previous school").fill("Little Steps");
  await applicant.screenshot({ path: `${OUT}/13-public-application.png`, fullPage: true });
  await applicant.getByRole("button", { name: "Submit application" }).click();
  await applicant.getByText(/Your application number is/).waitFor();
  step("member of the public applied without an account");

  await web.goto(`${WEB}/admissions`);
  await web.getByRole("button", { name: /^APP\// }).first().click();
  const appDialog = web.getByRole("dialog");
  await appDialog.getByRole("button", { name: "Start review" }).click();
  await appDialog.getByLabel("Offer a seat in").selectOption({ label: "Grade 1 A" });
  await appDialog.getByRole("button", { name: "Offer seat" }).click();
  await appDialog.getByRole("button", { name: /Enroll student/ }).click();
  await appDialog.getByRole("link", { name: "Open student record" }).click();
  await web.getByRole("heading", { name: "Kabir Rao" }).waitFor();
  await web.getByText(/Grade 1 A \(/).waitFor();
  await web.screenshot({ path: `${OUT}/14-portal-student.png` });
  step("application reviewed, offered and enrolled: student record created in Grade 1 A");

  await web.goto(`${WEB}/students`);
  await web.getByRole("button", { name: "Add student" }).click();
  const sib = web.getByRole("dialog");
  await sib.getByLabel("First name", { exact: true }).fill("Isha");
  await sib.getByLabel("Last name", { exact: true }).fill("Rao");
  await sib.getByLabel("Section").selectOption({ label: "Grade 2 A" });
  await sib.getByLabel("Guardian first name").fill("Ravi");
  await sib.getByLabel("Guardian email").fill("ravi@parents.test");
  await sib.getByLabel("Relationship").selectOption("father");
  await sib.getByRole("button", { name: "Create" }).click();
  await web.getByText("2 children here").waitFor();
  step("sibling added; the existing guardian is reused");

  const parent = await (await browser.newContext({ viewport: { width: 1360, height: 860 } })).newPage();
  await parent.goto(`${WEB}/accept-invite?token=${encodeURIComponent(inviteToken("ravi@parents.test"))}`);
  await parent.getByLabel("Password").fill("Ravi-Parent-Pass-1!");
  await parent.getByRole("button", { name: "Accept invitation" }).click();
  await parent.getByText("You're in").waitFor();
  await parent.goto(`${WEB}/login`);
  await parent.getByLabel("Email or phone").fill("ravi@parents.test");
  await parent.getByLabel("Password").fill("Ravi-Parent-Pass-1!");
  await parent.getByRole("button", { name: "Sign in" }).click();
  await parent.getByText("My children").waitFor();
  await parent.getByRole("link", { name: "Kabir Rao" }).waitFor();
  await parent.getByRole("link", { name: "Isha Rao" }).waitFor();
  await parent.screenshot({ path: `${OUT}/15-guardian-children.png` });
  const parentStatus = (p) => parent.evaluate(async (u) => (await fetch(u)).status, p);
  expect((await parentStatus("/bff/academics/sections")) === 403, "a guardian is not staff");
  step("guardian signed in and sees exactly their two children");

  // ---------------- Native app token flow (the mobile shell's session client, real backend) ----------------
  const { createSessionClient, memoryStore } = await import("../packages/api-client/src/session.ts");
  const keychain = memoryStore();
  const phone = createSessionClient({ baseUrl: "http://127.0.0.1:8000", store: keychain, clientType: "android", deviceName: "E2E phone" });
  const signed = await phone.login("ravi@parents.test", "Ravi-Parent-Pass-1!");
  expect(signed.kind === "signed_in" && signed.instituteId === null && signed.memberships.length === 1, "one membership, unbound");
  await phone.switchInstitute(signed.memberships[0].institute_id);
  const kids = (await phone.get("students/me")).data.map((s) => s.profile.display_name).sort();
  expect(JSON.stringify(kids) === JSON.stringify(["Isha Rao", "Kabir Rao"]), `phone sees both children: ${kids}`);
  expect((await phone.get("me/context")).client.type === "android", "session labelled as android");
  const firstRefresh = keychain.value.refreshToken;
  await Promise.all([phone.refresh(), phone.refresh(), phone.refresh()]); // one rotation, not three
  expect(keychain.value.refreshToken !== firstRefresh, "refresh token rotated");
  expect((await phone.get("students/me")).data.length === 2, "still signed in after concurrent refreshes");
  await phone.logout();
  expect(keychain.value === null, "logout clears the keychain");
  const replay = await fetch("http://127.0.0.1:8000/api/v1/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: firstRefresh }),
  });
  expect(replay.status === 401, "retired refresh token is dead after logout");
  step("native client: bearer sign-in, institute switch, single-flight refresh rotation, logout revokes");

  // ---------------- UX foundation: dashboard, Ctrl+K, notifications, transfers, theme, mobile, a11y ----------------
  await web.goto(`${WEB}/`);
  await web.getByText("Students by level").waitFor();
  await web.getByText("Applications received").waitFor();
  await web.getByRole("link", { name: /Active students/ }).waitFor();
  await web.screenshot({ path: `${OUT}/16-dashboard.png` });
  step("role-aware dashboard: KPIs, charts, approvals and activity");

  await web.keyboard.press("Control+k");
  const palette = web.getByRole("combobox", { name: "Search or jump to" });
  await palette.fill("kabir");
  await web.getByRole("option", { name: /Kabir Rao/ }).first().waitFor();
  await web.screenshot({ path: `${OUT}/17-command-palette.png` });
  await palette.press("Enter");
  await web.getByRole("heading", { name: "Kabir Rao" }).waitFor();
  const crumbs = web.getByRole("navigation", { name: "Breadcrumb" });
  await crumbs.getByRole("link", { name: "Students" }).waitFor();
  await crumbs.getByText("Kabir Rao").waitFor();
  step("Ctrl+K global search opens the student; breadcrumbs name the record");

  await web.getByRole("button", { name: /^Notifications, \d+ unread$/ }).click();
  await web.getByText("New application: Kabir Rao").waitFor();
  await web.screenshot({ path: `${OUT}/18-notifications.png` });
  await web.keyboard.press("Escape");
  step("notification centre shows the public application to its reviewer");

  await web.getByRole("button", { name: "Transfer" }).click();
  const tr = web.getByRole("dialog");
  await tr.getByLabel("Move to").selectOption({ index: 1 });
  await tr.getByLabel("Reason").fill("Parent asked for the morning batch");
  await tr.getByRole("button", { name: "Request" }).click();
  await web.goto(`${WEB}/students?tab=transfers`);
  await web.getByRole("tab", { name: "Transfers", selected: true }).waitFor();
  const trRow = web.getByRole("row", { name: /Kabir Rao/ });
  await trRow.getByRole("button", { name: "Approve" }).click();
  await web.getByRole("dialog").getByRole("button", { name: "Approve" }).click();
  // Separation of duties: the requester can't approve; the UI says so instead of failing silently.
  await web.getByRole("alert").filter({ hasText: "Couldn't record the decision" }).waitFor();
  step("transfers tab: requester's own approval is refused with a clear message");
  await web.keyboard.press("Escape");

  // Dark theme via the account menu, persisted to the account.
  await web.goto(`${WEB}/`);
  await web.getByRole("button", { name: /Account menu/ }).click();
  await web.getByRole("radio", { name: "Dark" }).click();
  expect((await web.evaluate(() => document.documentElement.dataset.theme)) === "dark", "dark theme applied");
  await web.keyboard.press("Escape");
  await web.getByText("Students by level").waitFor();
  await web.screenshot({ path: `${OUT}/19-dashboard-dark.png` });
  await web.reload();
  expect((await web.evaluate(() => document.documentElement.dataset.theme)) === "dark", "theme survives reload (no flash)");
  step("dark theme applies at once and persists");

  // Accessibility (axe-core, WCAG 2.1 A/AA) in both themes on the busiest pages.
  const axePath = require.resolve("axe-core/axe.min.js");
  async function axe(page, label) {
    await page.addScriptTag({ path: axePath });
    const result = await page.evaluate(() =>
      window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }),
    );
    const bad = result.violations.filter((v) => ["serious", "critical"].includes(v.impact));
    if (bad.length) {
      for (const v of bad) console.log(`    axe ${label}: ${v.id} (${v.impact}) ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
    }
    expect(bad.length === 0, `no serious/critical WCAG violations on ${label}`);
  }
  for (const theme of ["dark", "light"]) {
    await web.evaluate((t) => localStorage.setItem("yx.theme", t), theme);
    for (const path of ["/", "/students", "/students?tab=transfers", "/admissions", "/profile", "/profile?tab=security", "/notifications"]) {
      await web.goto(`${WEB}${path}`);
      await web.getByRole("main").waitFor();
      await web.waitForLoadState("networkidle");
      await axe(web, `${path} (${theme})`);
    }
  }
  step("axe-core: no serious or critical WCAG 2.1 AA issues on key pages, light and dark");

  // Mobile: the sidebar becomes a drawer.
  const phoneCtx = await browser.newContext({ viewport: { width: 390, height: 844 }, storageState: await web.context().storageState() });
  const mobile = await phoneCtx.newPage();
  await mobile.goto(`${WEB}/`);
  await mobile.getByRole("button", { name: "Open navigation" }).click();
  await mobile.getByRole("dialog").getByRole("link", { name: "Students" }).click();
  await mobile.getByRole("heading", { name: "Students", exact: true }).waitFor();
  await mobile.screenshot({ path: `${OUT}/20-mobile-students.png` });
  await phoneCtx.close();
  step("mobile layout: navigation drawer works at 390 px");

  // Forgot / reset password, end to end through the emailed link.
  const resetPage = await (await browser.newContext()).newPage();
  await resetPage.goto(`${WEB}/login`);
  await axe(resetPage, "/login");
  await resetPage.getByRole("link", { name: "Forgot your password?" }).click();
  await resetPage.getByRole("heading", { name: "Reset your password" }).waitFor();
  await resetPage.getByLabel("Email", { exact: true }).fill("ravi@parents.test");
  await resetPage.getByRole("button", { name: "Send reset link" }).click();
  await resetPage.getByText(/we've emailed a link/).waitFor();
  // The reset mail is delivered off the request thread (no timing oracle), so wait for it to arrive.
  const resetToken = await (async () => {
    for (let i = 0; i < 50; i++) {
      for (const f of readdirSync(MAIL_DIR).sort().reverse()) {
        const body = readFileSync(join(MAIL_DIR, f), "utf8").replace(/=\r?\n/g, "");
        const m = body.match(/reset-password\?token=([^\s]+)/);
        if (m && body.includes("ravi@parents.test")) return m[1];
      }
      await new Promise((r) => setTimeout(r, 200));
    }
    throw new Error("no reset mail");
  })();
  await resetPage.goto(`${WEB}/reset-password?token=${encodeURIComponent(resetToken)}`);
  await resetPage.getByLabel("New password", { exact: true }).waitFor();
  await resetPage.waitForURL((u) => !u.search.includes("token="));
  await resetPage.getByLabel("New password", { exact: true }).fill("Ravi-New-Passphrase-2");
  await resetPage.getByLabel("Confirm new password").fill("Ravi-New-Passphrase-2");
  await resetPage.getByRole("button", { name: "Change password" }).click();
  await resetPage.getByText(/Your password was changed/).waitFor();
  await resetPage.getByRole("link", { name: "Sign in" }).click();
  await resetPage.getByLabel("Email or phone").fill("ravi@parents.test");
  await resetPage.getByLabel("Password").fill("Ravi-New-Passphrase-2");
  await resetPage.getByRole("button", { name: "Sign in" }).click();
  await resetPage.getByText("My children").waitFor();
  step("forgot password → emailed single-use link → new password → signed in");

  // ---------------- Phase 6: operational ERP ----------------
  const bff = (page, method, path, body) =>
    page.evaluate(
      async ([m, p, b]) => {
        const r = await fetch(`/bff/${p}`, {
          method: m,
          headers: { "Content-Type": "application/json", "X-YX-Requested": "1" },
          body: b === undefined ? undefined : JSON.stringify(b),
        });
        return { status: r.status, data: await r.json().catch(() => null) };
      },
      [method, path, body],
    );
  await web.goto(`${WEB}/`);
  for (const code of ["attendance", "leave", "hr_attendance", "comms", "documents", "lms"]) {
    const r = await bff(web, "POST", `modules/${code}:enable`, { with_dependencies: true });
    expect(r.status === 200, `enable ${code}: ${r.status} ${JSON.stringify(r.data)}`);
  }
  const cfg = await bff(web, "PUT", "config/settings/attendance.alert_min_sessions", { value: 1, reason: "pilot: alert from the first absence" });
  expect(cfg.status === 200, `config: ${cfg.status}`);
  const sections = (await bff(web, "GET", "academics/sections?page_size=200")).data.data;
  const g1a = sections.find((s) => s.name === "Grade 1 A");
  step("operational modules enabled; alerts from the first recorded session");

  // Take the register: Kabir absent (Isha is in Grade 2 A).
  await web.goto(`${WEB}/attendance/take?section_id=${g1a.id}&date=${new Date().toISOString().slice(0, 10)}`);
  await web.getByRole("radiogroup", { name: "Attendance for Kabir Rao" }).getByRole("radio", { name: "Absent" }).click();
  await web.getByRole("button", { name: "Save register" }).click();
  await web.getByText("Register saved").waitFor();
  await web.screenshot({ path: `${OUT}/21-attendance-register.png` });
  step("register taken on the web (one-tap statuses, saved through the sync endpoint)");

  // The guardian is alerted (in-app; email too) and sees the child's attendance.
  const kabirId = (await bff(resetPage, "GET", "students/me")).data.data.find((s) => s.profile.display_name === "Kabir Rao").id;
  const guardianInbox = (await bff(resetPage, "GET", "me/notifications")).data.data;
  expect(guardianInbox.some((n) => n.kind === "attendance.low" && n.title.includes("Kabir Rao")), "low-attendance alert reached the guardian");
  await resetPage.goto(`${WEB}/attendance/students/${kabirId}`);
  await resetPage.getByText(/below the required 75%/).waitFor();
  await resetPage.screenshot({ path: `${OUT}/22-guardian-attendance.png` });
  step("low-attendance alert reached the guardian, who sees the child's attendance");

  // Announcement to Grade 1 A parents.
  await web.goto(`${WEB}/comms`);
  await web.getByRole("button", { name: "New announcement" }).click();
  const ann = web.getByRole("dialog");
  await ann.getByLabel("Section").selectOption({ label: `Grade 1 A · ${g1a.academic_year}` });
  await ann.getByLabel("Title").fill("Parent-teacher meeting");
  await ann.getByLabel("Message").fill("Saturday 10am in the main hall.");
  await ann.getByText(/1 people/).waitFor(); // live audience preview
  await ann.getByRole("button", { name: /Send to 1/ }).click();
  await web.getByRole("heading", { name: "Parent-teacher meeting" }).waitFor();
  await resetPage.goto(`${WEB}/comms`);
  await resetPage.getByRole("link", { name: /Parent-teacher meeting/ }).click();
  await resetPage.getByText("Saturday 10am in the main hall.").waitFor();
  await web.reload();
  await web.getByText("1 / 1").waitFor(); // read receipt in the sender's report
  step("announcement to one section's parents: preview, in-app delivery, read receipt");

  // Document for everyone, uploaded through the BFF (multipart) and downloaded by the guardian.
  await web.goto(`${WEB}/documents`);
  await web.getByRole("button", { name: "Publish document" }).click();
  const pub = web.getByRole("dialog");
  await pub.getByLabel("File").setInputFiles({ name: "calendar.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7\n%school calendar") });
  await pub.getByLabel("Title").fill("School calendar 2026-27");
  await pub.getByLabel("Who can see it").selectOption("everyone");
  await pub.getByRole("button", { name: "Publish" }).click();
  await web.getByText("Document published").waitFor();
  await resetPage.goto(`${WEB}/documents`);
  const dl = resetPage.getByRole("link", { name: /Download .*School calendar 2026-27/ });
  const href = await dl.getAttribute("href");
  const file = await resetPage.evaluate(async (u) => {
    const r = await fetch(u);
    return { status: r.status, type: r.headers.get("content-type"), nosniff: r.headers.get("x-content-type-options"), body: await r.text() };
  }, href);
  expect(file.status === 200 && file.type === "application/pdf" && file.nosniff === "nosniff" && file.body.startsWith("%PDF"), `download: ${JSON.stringify(file).slice(0, 200)}`);
  step("document uploaded and downloaded through the BFF (bytes intact, nosniff)");

  // LMS: notes for English in Grade 1 A; the guardian reads them.
  const course = (await bff(web, "GET", "lms/courses")).data.data.find((c) => c.section === "Grade 1 A" && c.subject === "English");
  await web.goto(`${WEB}/lms/${course.offering_id}`);
  await web.getByRole("button", { name: "Add content" }).click();
  const add = web.getByRole("dialog");
  await add.getByLabel("Title").fill("Phonics week 1");
  await add.getByLabel("Notes").fill("Practise the short vowel sounds with the worksheet.");
  await add.getByRole("button", { name: "Add", exact: true }).click();
  await web.getByText("Content added").waitFor();
  await resetPage.goto(`${WEB}/lms/${course.offering_id}`);
  await resetPage.getByText("Practise the short vowel sounds").waitFor();
  step("course content published; guardians can follow along");

  // Leave: apply with balances shown.
  await web.goto(`${WEB}/leave`);
  await web.getByRole("button", { name: "Apply for leave" }).click();
  const lv = web.getByRole("dialog");
  const monday = (() => {
    const d = new Date();
    d.setDate(d.getDate() + ((8 - d.getDay()) % 7 || 7));
    return d.toISOString().slice(0, 10);
  })();
  await lv.getByLabel("From").fill(monday);
  await lv.getByLabel("Reason").fill("Family function");
  await lv.getByRole("button", { name: "Send request" }).click();
  await web.getByText("Leave requested").waitFor();
  await web.getByText("1 pending").first().waitFor();
  step("leave applied; balance shows it as pending");

  for (const theme of ["light", "dark"]) {
    await web.evaluate((t) => localStorage.setItem("yx.theme", t), theme);
    for (const path of [
      "/attendance", `/attendance/take?section_id=${g1a.id}&date=${new Date().toISOString().slice(0, 10)}`, "/attendance?tab=registers",
      "/leave", "/hr/attendance", "/comms", "/documents", "/lms", `/lms/${course.offering_id}`,
    ]) {
      await web.goto(`${WEB}${path}`);
      await web.getByRole("main").waitFor();
      await web.waitForLoadState("networkidle");
      await axe(web, `${path} (${theme})`);
    }
  }
  await web.evaluate(() => localStorage.setItem("yx.theme", "light"));
  step("axe-core: Phase 6 pages pass WCAG 2.1 AA checks in both themes");

  // Mobile offline queue against the real API: taken offline, flushed online, a lost response replayed safely.
  const { createAttendanceQueue, memoryQueueStore } = await import("../apps/mobile/src/attendance/queue.ts");
  const teacherPhone = createSessionClient({ baseUrl: "http://127.0.0.1:8000", store: memoryStore(), clientType: "android", deviceName: "Teacher phone" });
  await teacherPhone.login("principal@sunrise.test", "Sunrise-Principal-1!");
  const inst = (await teacherPhone.get("me/context")).memberships[0].institute_id;
  await teacherPhone.switchInstitute(inst);
  const day = new Date().toISOString().slice(0, 10);
  const reg = await teacherPhone.get("attendance/register", { section_id: g1a.id, date: day });
  let network = "down";
  let dropOnce = false;
  const qstore = memoryQueueStore();
  const queue = createAttendanceQueue({
    store: qstore,
    newId: () => crypto.randomUUID(),
    send: async (ops) => {
      if (network === "down") throw new TypeError("Network request failed");
      const res = (await teacherPhone.post("attendance/sync", { ops })).results;
      if (dropOnce) {
        dropOnce = false;
        throw new TypeError("connection reset"); // the server applied it, the phone never heard back
      }
      return res;
    },
  });
  const kabirMark = reg.students.find((s) => s.name === "Kabir Rao").student_id;
  await queue.enqueue({ section_id: g1a.id, date: day, marks: [{ student_id: kabirMark, status: "late" }], base_version: reg.version }, "Grade 1 A");
  expect((await queue.flush()).offline === true && qstore.value.pending.length === 1, "kept on the phone while offline");
  network = "up";
  dropOnce = true;
  expect((await queue.flush()).offline === true, "response lost after the server applied it");
  const afterDrop = await teacherPhone.get("attendance/register", { section_id: g1a.id, date: day });
  const report = await queue.flush();
  const afterReplay = await teacherPhone.get("attendance/register", { section_id: g1a.id, date: day });
  expect(report.applied === 1 && qstore.value.pending.length === 0, "queue drained");
  expect(afterReplay.version === afterDrop.version, "the replay didn't apply twice");
  expect(afterReplay.students.find((s) => s.name === "Kabir Rao").status === "late", "offline mark landed");
  step("mobile offline queue: offline save, lost response, idempotent replay against the real API");

  await web.evaluate(() => localStorage.setItem("yx.theme", "light"));

  // ---------------- Security checks from the browser ----------------
  const status = (path, init) => web.evaluate(async ([p, i]) => (await fetch(p, i)).status, [path, init]);
  expect((await status("/bff/platform/dashboard")) === 404, "portal BFF must not proxy the platform API");
  expect(
    (await status("/bff/campuses", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })) === 403,
    "unsafe request without the CSRF header must be rejected",
  );
  step("portal cannot reach the platform realm; CSRF header enforced");

  // ---------------- Suspension → read-only ----------------
  await admin.getByRole("button", { name: "Suspend" }).click();
  const suspendDialog = admin.getByRole("dialog");
  await suspendDialog.getByLabel(/Reason/).fill("Invoice overdue");
  await suspendDialog.getByRole("button", { name: "Confirm" }).click();
  await admin.getByText("suspended", { exact: true }).waitFor();
  await web.goto(`${WEB}/campuses`);
  await web.getByText(/read-only mode/).waitFor();
  await web.getByRole("link", { name: "North Campus" }).waitFor(); // reads still work while suspended
  expect((await web.getByRole("button", { name: "Add campus" }).count()) === 0, "write actions hidden while read-only");
  await web.screenshot({ path: `${OUT}/04-portal-read-only.png` });
  step("suspension puts the tenant in read-only mode immediately");

  console.log("\nE2E passed");
} catch (err) {
  for (const [i, ctx] of browser.contexts().entries())
    for (const [j, page] of ctx.pages().entries()) await page.screenshot({ path: `${OUT}/failure-${i}-${j}.png` }).catch(() => {});
  throw err;
} finally {
  await browser.close();
}

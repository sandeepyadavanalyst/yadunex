"""/api/v1 — the single tenant API contract shared by web and mobile clients."""

from django.db import transaction
from django.urls import path, re_path
from rest_framework.routers import SimpleRouter

from yadunex.modules.academics import api as academics_api
from yadunex.modules.admissions import api as admissions_api
from yadunex.modules.attendance import api as attendance_api
from yadunex.modules.comms import api as comms_api
from yadunex.modules.department import api as department_api
from yadunex.modules.documents import api as documents_api
from yadunex.modules.faculty import api as faculty_api
from yadunex.modules.hr import api as hr_api
from yadunex.modules.lms import api as lms_api
from yadunex.modules.students import api as students_api
from yadunex.modules.timetable import api as timetable_api
from yadunex.platform_core.audit.api import AuditLogViewSet
from yadunex.platform_core.billing import api as billing_api
from yadunex.platform_core.configuration import api as config_api
from yadunex.platform_core.files import api as files_api
from yadunex.platform_core.identity import api as identity_api
from yadunex.platform_core.modules import api as modules_api
from yadunex.platform_core.notify import api as notify_api
from yadunex.platform_core.rbac import api as rbac_api
from yadunex.platform_core.search import api as search_api
from yadunex.platform_core.tenancy import api as tenancy_api

router = SimpleRouter(trailing_slash=False)
router.register("campuses", tenancy_api.CampusViewSet, basename="campus")
router.register("iam/members", tenancy_api.MemberViewSet, basename="member")
router.register("iam/roles", rbac_api.RoleViewSet, basename="role")
router.register("iam/assignments", rbac_api.AssignmentViewSet, basename="assignment")
router.register("iam/overrides", rbac_api.OverrideViewSet, basename="override")
router.register("audit/logs", AuditLogViewSet, basename="audit-log")
router.register("academics/departments", department_api.OrgUnitViewSet, basename="org-unit")
router.register("academics/years", academics_api.AcademicYearViewSet, basename="academic-year")
router.register("academics/programs", academics_api.ProgramViewSet, basename="program")
router.register("academics/subjects", academics_api.SubjectViewSet, basename="subject")
router.register("academics/rooms", academics_api.RoomViewSet, basename="room")
router.register("academics/sections", academics_api.SectionViewSet, basename="section")
router.register("academics/offerings", academics_api.OfferingViewSet, basename="offering")
router.register("academics/teaching", academics_api.TeachingViewSet, basename="teaching")
router.register("academics/calendar", academics_api.CalendarViewSet, basename="calendar-event")
router.register("timetable/bell-schedules", timetable_api.PeriodTemplateViewSet, basename="period-template")
router.register("timetable/versions", timetable_api.VersionViewSet, basename="timetable-version")
router.register("students/students", students_api.StudentViewSet, basename="student")
router.register("students/guardians", students_api.GuardianViewSet, basename="guardian")
router.register("students/transfers", students_api.TransferViewSet, basename="transfer")
router.register("admissions/cycles", admissions_api.CycleViewSet, basename="admission-cycle")
router.register("admissions/applications", admissions_api.ApplicationViewSet, basename="application")
router.register("people/faculty", faculty_api.FacultyViewSet, basename="faculty")
router.register("people/staff", faculty_api.StaffViewSet, basename="staff")

# Auth endpoints manage their own transactions so failure bookkeeping (lockout counters, token-reuse
# revocation) is committed even when the request returns an error.
non_atomic = transaction.non_atomic_requests

urlpatterns = [
    path("auth/login", non_atomic(identity_api.LoginView.as_view())),
    path("auth/mfa/verify", non_atomic(identity_api.MfaVerifyView.as_view())),
    path("auth/refresh", non_atomic(identity_api.RefreshView.as_view())),
    path("auth/logout", identity_api.LogoutView.as_view()),
    path("auth/switch-institute", identity_api.SwitchInstituteView.as_view()),
    path("auth/accept-invite", identity_api.AcceptInviteView.as_view()),
    path("auth/password/forgot", identity_api.ForgotPasswordView.as_view()),
    path("auth/password/reset", identity_api.ResetPasswordView.as_view()),
    path("me/password", identity_api.ChangePasswordView.as_view()),
    path("me/profile", identity_api.ProfileView.as_view()),
    path("me/notifications", notify_api.NotificationListView.as_view()),
    path("me/notifications:read", notify_api.NotificationReadView.as_view()),
    path("me/devices", notify_api.DeviceView.as_view()),
    path("me/devices:remove", notify_api.DeviceRemoveView.as_view()),
    path("search", search_api.SearchView.as_view()),
    path("files", files_api.FileUploadView.as_view()),
    path("files/<uuid:pk>", files_api.FileDetailView.as_view()),
    path("files/<uuid:pk>/content", files_api.FileContentView.as_view()),
    path("me/context", identity_api.MeContextView.as_view()),
    path("me/sessions", identity_api.SessionsView.as_view()),
    path("me/sessions/<uuid:pk>:revoke", identity_api.RevokeSessionView.as_view()),
    path("me/mfa/totp:enroll", identity_api.TotpEnrollView.as_view()),
    path("me/mfa/totp:confirm", identity_api.TotpConfirmView.as_view()),
    path("institute", tenancy_api.InstituteProfileView.as_view()),
    path("campuses/<uuid:pk>:archive", tenancy_api.CampusArchiveView.as_view()),
    re_path(
        r"^iam/members/(?P<pk>[0-9a-f-]{36}):(?P<status>suspend|reactivate|end)$",
        tenancy_api.MemberStatusView.as_view(),
    ),
    path("iam/assignments/<uuid:pk>:end", rbac_api.EndAssignmentView.as_view()),
    path("config/settings", config_api.SettingsListView.as_view()),
    path("config/settings/<str:key>", config_api.SettingDetailView.as_view()),
    path("config/settings/<str:key>/history", config_api.SettingHistoryView.as_view()),
    path("modules", modules_api.ModuleListView.as_view()),
    path("modules/<slug:code>:enable", modules_api.ModuleEnableView.as_view()),
    path("modules/<slug:code>:disable", modules_api.ModuleDisableView.as_view()),
    path("billing/subscription", billing_api.SubscriptionView.as_view()),
    path("billing/plans", billing_api.AvailablePlansView.as_view()),
    path("billing/invoices", billing_api.InvoiceListView.as_view()),
    path("billing/invoices/<uuid:pk>", billing_api.InvoiceDetailView.as_view()),
    path("billing/plan-change-requests", billing_api.PlanChangeRequestView.as_view()),
    path("academics/departments/<uuid:pk>:archive", department_api.OrgUnitArchiveView.as_view()),
    re_path(
        r"^academics/years/(?P<pk>[0-9a-f-]{36}):(?P<command>make-current|add-term)$",
        academics_api.YearCommandView.as_view(),
    ),
    path("academics/sections/<uuid:pk>/offerings", academics_api.SectionOfferingsView.as_view()),
    path("academics/teaching/<uuid:pk>:end", academics_api.TeachingEndView.as_view()),
    path("academics/me/teaching", academics_api.MyTeachingView.as_view()),
    path("academics/teachers", academics_api.TeacherDirectoryView.as_view()),
    path("academics/templates", academics_api.TemplateListView.as_view()),
    path("academics/templates:apply", academics_api.TemplateApplyView.as_view()),
    re_path(
        r"^timetable/versions/(?P<pk>[0-9a-f-]{36}):(?P<command>publish|copy)$",
        timetable_api.VersionCommandView.as_view(),
    ),
    path("timetable/versions/<uuid:pk>/slots", timetable_api.VersionSlotsView.as_view()),
    path("timetable/me", timetable_api.MyTimetableView.as_view()),
    re_path(
        r"^students/students/(?P<pk>[0-9a-f-]{36}):(?P<command>withdraw|enroll|invite-login)$",
        students_api.StudentCommandView.as_view(),
    ),
    path("students/students/<uuid:pk>/guardians", students_api.StudentGuardiansView.as_view()),
    path("students/guardian-links/<uuid:pk>", students_api.GuardianLinkView.as_view()),
    path("students/guardian-links/<uuid:pk>:remove", students_api.GuardianLinkView.as_view()),
    path("students/guardians/<uuid:pk>:invite-login", students_api.GuardianInviteView.as_view()),
    re_path(
        r"^students/transfers/(?P<pk>[0-9a-f-]{36}):(?P<decision>approve|reject)$",
        students_api.TransferDecisionView.as_view(),
    ),
    path("students/promotions", students_api.PromotionView.as_view()),
    re_path(r"^students/imports:(?P<mode>preview|commit)$", students_api.ImportView.as_view()),
    path("students/me", students_api.MyStudentsView.as_view()),
    path("students/stats", students_api.StudentStatsView.as_view()),
    path("comms/announcements", comms_api.AnnouncementsView.as_view()),
    path("comms/announcements:preview", comms_api.PreviewView.as_view()),
    path("comms/announcements/<uuid:pk>", comms_api.AnnouncementDetailView.as_view()),
    path("documents", documents_api.DocumentsView.as_view()),
    path("documents/<uuid:pk>:archive", documents_api.DocumentArchiveView.as_view()),
    path("lms/courses", lms_api.CoursesView.as_view()),
    path("lms/offerings/<uuid:pk>/items", lms_api.ItemsView.as_view()),
    path("lms/offerings/<uuid:pk>/progress", lms_api.ProgressView.as_view()),
    path("lms/items/<uuid:pk>", lms_api.ItemView.as_view()),
    path("lms/items/<uuid:pk>:complete", lms_api.CompleteView.as_view()),
    path("leave/types", hr_api.LeaveTypesView.as_view()),
    path("leave/balances", hr_api.BalancesView.as_view()),
    path("leave/requests", hr_api.LeaveRequestsView.as_view()),
    re_path(
        r"^leave/requests/(?P<pk>[0-9a-f-]{36}):(?P<action>approve|reject|cancel)$", hr_api.LeaveDecisionView.as_view()
    ),
    re_path(r"^hr/attendance:check-(?P<direction>in|out)$", hr_api.CheckView.as_view()),
    path("hr/attendance/me", hr_api.MyStaffAttendanceView.as_view()),
    path("hr/attendance/day", hr_api.DayRegisterView.as_view()),
    path("attendance/register", attendance_api.RegisterView.as_view()),
    path("attendance/sync", attendance_api.SyncView.as_view()),
    path("attendance/my-classes", attendance_api.MyClassesView.as_view()),
    path("attendance/sections/<uuid:pk>/summary", attendance_api.SectionSummaryView.as_view()),
    path("attendance/students/<uuid:pk>/summary", attendance_api.StudentSummaryView.as_view()),
    path("admissions/stats", admissions_api.ApplicationStatsView.as_view()),
    re_path(
        r"^admissions/cycles/(?P<pk>[0-9a-f-]{36}):(?P<status>open|closed|draft)$",
        admissions_api.CycleStatusView.as_view(),
    ),
    re_path(
        r"^admissions/applications/(?P<pk>[0-9a-f-]{36}):(?P<action>review|offer|accept|reject|withdraw|enroll)$",
        admissions_api.ApplicationActionView.as_view(),
    ),
    path("public/admissions/<slug:slug>", admissions_api.PublicCyclesView.as_view()),
    path("public/admissions/<slug:slug>/cycles/<uuid:cycle_id>/applications", admissions_api.PublicApplyView.as_view()),
    *router.urls,
]

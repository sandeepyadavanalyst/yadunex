import type { Announcement, MeContext, MyClass, StudentDetail } from "@yadunex/api-client";
import { useCallback, useEffect, useState } from "react";
import { Alert, RefreshControl, ScrollView, Text, View } from "react-native";

import { APP_VERSION } from "../config";
import { describeError, useSession } from "../session";
import { colors, safeBrand, space } from "../theme";
import { needsUpdate } from "../version";
import { Button, Card, ErrorText, Muted, Title, styles } from "../ui";
import { needsAttention } from "../attendance/queue";
import { clearAttendanceData } from "../attendance/storage";
import { useAttendanceQueue } from "../attendance/useQueue";
import { AttendanceScreen } from "./AttendanceScreen";
import { ForceUpdateScreen } from "./ForceUpdateScreen";
import { RegisterScreen } from "./RegisterScreen";

type View_ = { name: "home" } | { name: "attendance" } | { name: "register"; cls: MyClass; date: string };

type Ctx = MeContext & { client?: { type: string; min_app_version: string | null } };

export function HomeScreen() {
  const { api, openInstitutePicker, signOut } = useSession();
  const [ctx, setCtx] = useState<Ctx | null>(null);
  const [view, setView] = useState<View_>({ name: "home" });
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const instituteId = ctx?.institute?.id ?? null;
  const { state: queueState } = useAttendanceQueue(api, instituteId);
  const [students, setStudents] = useState<StudentDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const me = await api.get<Ctx>("me/context");
      setCtx(me);
      const canSeeStudents = me.modules?.students?.enabled && me.permissions?.includes("students.student.view");
      setStudents(canSeeStudents ? (await api.get<{ data: StudentDetail[] }>("students/me")).data : []);
      setAnnouncements(me.modules?.comms?.enabled ? (await api.get<{ data: Announcement[] }>("comms/announcements")).data.slice(0, 5) : []);
    } catch (e) {
      setError(describeError(e));
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    void load();
  }, [load]);

  const minimum = ctx?.client?.min_app_version;
  if (minimum && needsUpdate(APP_VERSION, minimum)) return <ForceUpdateScreen minimum={minimum} />;

  if (view.name === "attendance" && instituteId) {
    return <AttendanceScreen instituteId={instituteId} onBack={() => setView({ name: "home" })} onOpen={(cls, date) => setView({ name: "register", cls, date })} />;
  }
  if (view.name === "register" && instituteId) {
    return <RegisterScreen instituteId={instituteId} cls={view.cls} date={view.date} onDone={() => setView({ name: "attendance" })} />;
  }

  const canTake = !!ctx?.modules?.attendance?.enabled && !!ctx.permissions?.includes("attendance.record.create");
  const waiting = needsAttention(queueState);

  function confirmSignOut() {
    const finish = async () => {
      await clearAttendanceData(queueState.pending.length > 0);
      await signOut();
    };
    if (queueState.pending.length) {
      Alert.alert(
        "Registers not synced yet",
        `${queueState.pending.length} register(s) on this phone haven't reached the server. They'll be sent the next time you sign in here, but nobody else can see them until then.`,
        [
          { text: "Stay signed in", style: "cancel" },
          { text: "Sign out anyway", style: "destructive", onPress: () => void finish() },
        ],
      );
    } else void finish();
  }

  const brand = safeBrand(ctx?.institute?.branding?.primary_color);
  const isGuardian = ctx?.roles?.some((r) => r.role_code === "guardian");

  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={[styles.content, { paddingTop: 56 }]}
      refreshControl={<RefreshControl refreshing={loading} onRefresh={load} />}
    >
      <View style={{ gap: space.xs }}>
        <Text style={{ color: brand, fontWeight: "700" }}>{ctx?.institute?.name ?? " "}</Text>
        <Title>{ctx?.profile?.display_name ? `Hello, ${ctx.profile.display_name}` : "Welcome"}</Title>
        {ctx?.institute?.read_only ? <Muted>This institute is in read-only mode.</Muted> : null}
      </View>
      <ErrorText>{error}</ErrorText>

      {canTake ? (
        <Button title={waiting ? `Take attendance (${waiting} waiting to sync)` : "Take attendance"} onPress={() => setView({ name: "attendance" })} brand={brand} />
      ) : null}

      {announcements.length > 0 ? (
        <Card title="Announcements">
          {announcements.map((a) => (
            <View key={a.id} style={{ paddingVertical: space.sm, borderTopWidth: 1, borderTopColor: colors.border }}>
              <Text style={{ fontSize: 15, fontWeight: a.read_at ? "400" : "700", color: colors.text }}>{a.title}</Text>
              <Muted>{a.body.slice(0, 140)}{a.body.length > 140 ? "…" : ""}</Muted>
            </View>
          ))}
        </Card>
      ) : null}

      {students.length > 0 ? (
        <Card title={isGuardian ? "My children" : "My record"}>
          {students.map((s) => (
            <View key={s.id} style={{ paddingVertical: space.sm, borderTopWidth: 1, borderTopColor: colors.border }}>
              <Text style={{ fontSize: 16, fontWeight: "600", color: colors.text }}>{s.profile.display_name}</Text>
              <Muted>
                {s.current ? `${s.current.section} · roll ${s.current.roll_no || "—"} · ${s.current.academic_year}` : "Not enrolled"}
              </Muted>
            </View>
          ))}
        </Card>
      ) : null}

      {ctx?.roles?.length ? (
        <Card title="Your access">
          {ctx.roles.map((r) => (
            <View key={r.assignment_id} style={styles.row}>
              <Text style={{ color: colors.text }}>{r.role}</Text>
              <Muted>{r.scope.name}</Muted>
            </View>
          ))}
        </Card>
      ) : null}

      {ctx && ctx.memberships.length > 1 ? (
        <Button title="Switch institute" variant="secondary" onPress={() => void openInstitutePicker().catch((e) => setError(describeError(e)))} />
      ) : null}
      <Button title="Sign out" variant="secondary" onPress={confirmSignOut} />
      <Muted>Version {APP_VERSION}</Muted>
    </ScrollView>
  );
}

import type { MeContext, StudentDetail } from "@yadunex/api-client";
import { useCallback, useEffect, useState } from "react";
import { RefreshControl, ScrollView, Text, View } from "react-native";

import { APP_VERSION } from "../config";
import { describeError, useSession } from "../session";
import { colors, safeBrand, space } from "../theme";
import { needsUpdate } from "../version";
import { Button, Card, ErrorText, Muted, Title, styles } from "../ui";
import { ForceUpdateScreen } from "./ForceUpdateScreen";

type Ctx = MeContext & { client?: { type: string; min_app_version: string | null } };

export function HomeScreen() {
  const { api, openInstitutePicker, signOut } = useSession();
  const [ctx, setCtx] = useState<Ctx | null>(null);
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
      <Button title="Sign out" variant="secondary" onPress={signOut} />
      <Muted>Version {APP_VERSION}</Muted>
    </ScrollView>
  );
}

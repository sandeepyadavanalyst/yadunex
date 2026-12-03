import type { MyClass } from "@yadunex/api-client";
import { useCallback, useEffect, useState } from "react";
import { Pressable, RefreshControl, ScrollView, Text, View } from "react-native";

import { cacheGet, cacheSet } from "../attendance/storage";
import { useAttendanceQueue } from "../attendance/useQueue";
import { describeError, useSession } from "../session";
import { colors, radius, space } from "../theme";
import { Button, Card, ErrorText, Muted, Title, styles } from "../ui";

const today = () => new Date().toISOString().slice(0, 10);

export function AttendanceScreen({ instituteId, onOpen, onBack }: { instituteId: string; onOpen: (c: MyClass, date: string) => void; onBack: () => void }) {
  const { api } = useSession();
  const { queue, state } = useAttendanceQueue(api, instituteId);
  const [classes, setClasses] = useState<MyClass[] | null>(null);
  const [offline, setOffline] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const date = today();

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const r = await api.get<{ data: MyClass[] }>("attendance/my-classes", { date });
      setClasses(r.data);
      setOffline(false);
      await cacheSet(instituteId, `classes:${date}`, r.data);
    } catch (e) {
      const cached = await cacheGet<MyClass[]>(instituteId, `classes:${date}`);
      if (cached) {
        setClasses(cached);
        setOffline(true);
      } else setError(describeError(e));
    } finally {
      setLoading(false);
    }
  }, [api, instituteId, date]);

  useEffect(() => {
    void load();
  }, [load]);

  async function syncNow() {
    if (!queue) return;
    setSyncing(true);
    const r = await queue.flush();
    setSyncing(false);
    if (!r.offline) void load();
  }

  const queuedSections = new Set(state.pending.map((p) => `${p.op.section_id}|${p.op.offering_id ?? ""}|${p.op.date}`));
  return (
    <ScrollView style={styles.screen} contentContainerStyle={[styles.content, { paddingTop: 56 }]} refreshControl={<RefreshControl refreshing={loading} onRefresh={load} />}>
      <Pressable accessibilityRole="button" onPress={onBack}><Text style={{ color: colors.brand }}>‹ Home</Text></Pressable>
      <Title>Take attendance</Title>
      <Muted>{new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}</Muted>
      {offline ? <Muted>You're offline. Showing the last list saved on this phone.</Muted> : null}
      <ErrorText>{error}</ErrorText>

      {state.pending.length || state.conflicts.length || state.failed.length ? (
        <Card title="Waiting to sync">
          {state.pending.length ? <Muted>{state.pending.length} register(s) saved on this phone, not yet sent.</Muted> : null}
          {state.conflicts.map((c) => (
            <View key={c.item.op.op_id} style={{ gap: space.xs, paddingVertical: space.sm }}>
              <Text style={{ color: colors.text, fontWeight: "600" }}>{c.item.label}: changed by someone else</Text>
              <Muted>{c.result.conflicts?.length ?? 0} mark(s) differ from yours.</Muted>
              <View style={{ flexDirection: "row", gap: space.sm }}>
                <View style={{ flex: 1 }}><Button title="Keep mine" onPress={() => void queue?.keepMine(c.item.op.op_id).then(syncNow)} /></View>
                <View style={{ flex: 1 }}><Button title="Use theirs" variant="secondary" onPress={() => void queue?.discard(c.item.op.op_id)} /></View>
              </View>
            </View>
          ))}
          {state.failed.map((f) => (
            <View key={f.item.op.op_id} style={{ gap: space.xs, paddingVertical: space.sm }}>
              <Text style={{ color: colors.danger, fontWeight: "600" }}>{f.item.label}: not saved</Text>
              <Muted>{f.result.message ?? "The server refused this register."}</Muted>
              <Button title="Dismiss" variant="secondary" onPress={() => void queue?.discard(f.item.op.op_id)} />
            </View>
          ))}
          {state.pending.length ? <Button title={syncing ? "Syncing…" : "Sync now"} busy={syncing} onPress={() => void syncNow()} /> : null}
        </Card>
      ) : state.lastSyncAt ? (
        <Muted>All registers synced.</Muted>
      ) : null}

      {classes && classes.length === 0 ? <Muted>No registers for you today.</Muted> : null}
      {(classes ?? []).map((c) => {
        const queued = queuedSections.has(`${c.section_id}|${c.offering_id ?? ""}|${date}`);
        return (
          <Pressable
            key={`${c.section_id}-${c.offering_id ?? "day"}`}
            accessibilityRole="button"
            accessibilityLabel={`${c.section}${c.subject ? ` ${c.subject}` : ""}, ${c.taken ? "taken" : queued ? "saved on phone" : "to do"}`}
            onPress={() => onOpen(c, date)}
            style={({ pressed }) => ({ backgroundColor: colors.surface, borderColor: colors.border, borderWidth: 1, borderRadius: radius, padding: space.lg, opacity: pressed ? 0.7 : 1 })}
          >
            <View style={styles.row}>
              <View>
                <Text style={{ fontSize: 16, fontWeight: "600", color: colors.text }}>{c.section}{c.subject ? ` · ${c.subject}` : ""}</Text>
                <Muted>{c.student_count} students</Muted>
              </View>
              <Text style={{ color: c.taken ? colors.success : queued ? colors.info : colors.warning, fontWeight: "600" }}>
                {c.taken ? "Taken" : queued ? "On phone" : "To do"}
              </Text>
            </View>
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

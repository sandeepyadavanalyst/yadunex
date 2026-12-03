import type { AttendanceRegister, AttendanceStatus, MyClass } from "@yadunex/api-client";
import { useEffect, useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";

import { cacheGet, cacheSet } from "../attendance/storage";
import { queueFor } from "../attendance/useQueue";
import { describeError, useSession } from "../session";
import { colors, radius, space } from "../theme";
import { Button, Card, ErrorText, Muted, Title, styles } from "../ui";

const OPTIONS: { value: AttendanceStatus; short: string; label: string; color: string }[] = [
  { value: "present", short: "P", label: "Present", color: colors.success },
  { value: "absent", short: "A", label: "Absent", color: colors.danger },
  { value: "late", short: "L", label: "Late", color: colors.warning },
  { value: "excused", short: "E", label: "Excused", color: colors.info },
];

export function RegisterScreen({ instituteId, cls, date, onDone }: { instituteId: string; cls: MyClass; date: string; onDone: () => void }) {
  const { api } = useSession();
  const key = `register:${cls.section_id}:${cls.offering_id ?? "day"}:${date}`;
  const [reg, setReg] = useState<AttendanceRegister | null>(null);
  const [marks, setMarks] = useState<Record<string, AttendanceStatus>>({});
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const r = await api.get<AttendanceRegister>("attendance/register", { section_id: cls.section_id, date, offering_id: cls.offering_id ?? undefined });
        setReg(r);
        await cacheSet(instituteId, key, r);
      } catch (e) {
        const cached = await cacheGet<AttendanceRegister>(instituteId, key);
        if (cached) {
          setReg(cached);
          setOffline(true);
        } else setError(describeError(e));
      }
    })();
  }, [api, instituteId, key, cls.section_id, cls.offering_id, date]);

  useEffect(() => {
    if (!reg) return;
    const m: Record<string, AttendanceStatus> = {};
    for (const s of reg.students) if (s.status) m[s.student_id] = s.status;
    setMarks(m);
  }, [reg]);

  async function save() {
    if (!reg) return;
    setSaving(true);
    setError(null);
    const q = queueFor(api, instituteId);
    await q.enqueue(
      {
        section_id: cls.section_id,
        offering_id: cls.offering_id,
        date,
        marks: Object.entries(marks).map(([student_id, status]) => ({ student_id, status })),
        base_version: reg.version,
      },
      `${cls.section}${cls.subject ? ` · ${cls.subject}` : ""} · ${date}`,
    );
    const r = await q.flush();
    setSaving(false);
    if (r.offline) setNotice("Saved on this phone. It will be sent automatically when you're back online.");
    else if (r.conflicts) setNotice("Someone else changed this register. Review it on the attendance screen.");
    else if (r.rejected) setError("The register wasn't accepted. See the attendance screen for why.");
    else onDone();
  }

  if (!reg) {
    return (
      <View style={[styles.screen, styles.content, { paddingTop: 56 }]}>
        <ErrorText>{error}</ErrorText>
        {!error ? <Muted>Loading register…</Muted> : <Button title="Back" variant="secondary" onPress={onDone} />}
      </View>
    );
  }
  const unmarked = reg.students.filter((s) => !marks[s.student_id]).length;
  return (
    <ScrollView style={styles.screen} contentContainerStyle={[styles.content, { paddingTop: 56 }]}>
      <Pressable accessibilityRole="button" onPress={onDone}><Text style={{ color: colors.brand }}>‹ Today</Text></Pressable>
      <Title>{cls.section}{cls.subject ? ` · ${cls.subject}` : ""}</Title>
      <Muted>{date}{offline ? " · offline copy" : ""}{reg.taken ? " · already taken (you can change it)" : ""}</Muted>
      {!reg.can_mark ? <Muted>This register is read-only for you.</Muted> : null}
      <ErrorText>{error}</ErrorText>
      {notice ? <Card><Text style={{ color: colors.text }}>{notice}</Text><Button title="Done" variant="secondary" onPress={onDone} /></Card> : null}
      <Button title="Everyone else present" variant="secondary" onPress={() => setMarks(Object.fromEntries(reg.students.map((s) => [s.student_id, marks[s.student_id] ?? "present"])))} />
      <Card>
        {reg.students.map((s) => (
          <View key={s.student_id} style={[styles.row, { borderTopWidth: 1, borderTopColor: colors.border }]}>
            <Text style={{ flex: 1, color: colors.text }} numberOfLines={1}>{s.roll_no ? `${s.roll_no}. ` : ""}{s.name}</Text>
            <View accessibilityRole="radiogroup" accessibilityLabel={`Attendance for ${s.name}`} style={{ flexDirection: "row", gap: space.xs }}>
              {OPTIONS.map((o) => {
                const on = marks[s.student_id] === o.value;
                return (
                  <Pressable
                    key={o.value}
                    accessibilityRole="radio"
                    accessibilityState={{ checked: on, disabled: !reg.can_mark }}
                    accessibilityLabel={o.label}
                    disabled={!reg.can_mark}
                    onPress={() => setMarks({ ...marks, [s.student_id]: o.value })}
                    style={{ width: 40, height: 40, borderRadius: radius, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: on ? o.color : colors.border, backgroundColor: on ? o.color : colors.surface }}
                  >
                    <Text style={{ fontWeight: "700", color: on ? colors.surface : colors.muted }}>{o.short}</Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ))}
      </Card>
      <Muted>{unmarked ? `${unmarked} not marked yet` : "Everyone is marked"}</Muted>
      {reg.can_mark ? <Button title={saving ? "Saving…" : "Save register"} busy={saving} onPress={() => void save()} /> : null}
    </ScrollView>
  );
}

import type { MembershipSummary } from "@yadunex/api-client";
import { useState } from "react";
import { Pressable, ScrollView, Text, View } from "react-native";

import { describeError, useSession } from "../session";
import { colors, radius, space } from "../theme";
import { Button, ErrorText, Muted, Title, styles } from "../ui";

const MEMBER_LABEL: Record<string, string> = { staff: "Staff", faculty: "Faculty", student: "Student", guardian: "Parent / guardian" };

export function InstitutePickerScreen({ memberships, current }: { memberships: MembershipSummary[]; current: string | null }) {
  const { chooseInstitute, signOut } = useSession();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function choose(id: string) {
    setBusy(id);
    setError(null);
    try {
      await chooseInstitute(id);
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <ScrollView style={styles.screen} contentContainerStyle={[styles.content, { paddingTop: 64 }]}>
      <Title>Choose an institute</Title>
      <Muted>Your account belongs to more than one institute. Data never mixes between them.</Muted>
      <ErrorText>{error}</ErrorText>
      {memberships.map((m) => (
        <Pressable
          key={m.institute_id}
          accessibilityRole="button"
          accessibilityLabel={`${m.name}, ${MEMBER_LABEL[m.member_type] ?? m.member_type}`}
          disabled={busy !== null}
          onPress={() => choose(m.institute_id)}
          style={({ pressed }) => ({
            backgroundColor: colors.surface,
            borderWidth: m.institute_id === current ? 2 : 1,
            borderColor: m.institute_id === current ? colors.brand : colors.border,
            borderRadius: radius,
            padding: space.lg,
            opacity: pressed || busy === m.institute_id ? 0.6 : 1,
          })}
        >
          <View style={styles.row}>
            <Text style={{ fontSize: 16, fontWeight: "600", color: colors.text }}>{m.name}</Text>
            {m.institute_id === current ? <Text style={{ color: colors.brand }}>Current</Text> : null}
          </View>
          <Muted>{MEMBER_LABEL[m.member_type] ?? m.member_type}</Muted>
        </Pressable>
      ))}
      <Button title="Sign out" variant="secondary" onPress={signOut} />
    </ScrollView>
  );
}

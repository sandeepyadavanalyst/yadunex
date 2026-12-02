import type { ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, type TextInputProps } from "react-native";

import { colors, radius, space } from "./theme";

export function Title({ children }: { children: ReactNode }) {
  return (
    <Text style={styles.title} accessibilityRole="header">
      {children}
    </Text>
  );
}

export function Muted({ children }: { children: ReactNode }) {
  return <Text style={styles.muted}>{children}</Text>;
}

export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <View style={styles.card}>
      {title ? <Text style={styles.cardTitle}>{title}</Text> : null}
      {children}
    </View>
  );
}

export function Field({ label, ...props }: TextInputProps & { label: string }) {
  return (
    <View style={{ marginBottom: space.md }}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={colors.muted}
        style={styles.input}
        autoCorrect={false}
        {...props}
      />
    </View>
  );
}

export function Button({
  title,
  onPress,
  busy,
  variant = "primary",
  brand = colors.brand,
}: {
  title: string;
  onPress: () => void;
  busy?: boolean;
  variant?: "primary" | "secondary";
  brand?: string;
}) {
  const primary = variant === "primary";
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!busy, busy: !!busy }}
      disabled={busy}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        primary ? { backgroundColor: brand } : styles.secondary,
        (pressed || busy) && { opacity: 0.7 },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={primary ? colors.onBrand : colors.text} />
      ) : (
        <Text style={[styles.buttonText, { color: primary ? colors.onBrand : colors.text }]}>{title}</Text>
      )}
    </Pressable>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <Text accessibilityRole="alert" style={styles.error}>
      {children}
    </Text>
  );
}

export const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.sunken },
  content: { padding: space.xl, gap: space.lg },
  title: { fontSize: 24, fontWeight: "700", color: colors.text },
  muted: { fontSize: 14, color: colors.muted },
  card: { backgroundColor: colors.surface, borderColor: colors.border, borderWidth: 1, borderRadius: radius, padding: space.lg, gap: space.sm },
  cardTitle: { fontSize: 16, fontWeight: "600", color: colors.text, marginBottom: space.xs },
  label: { fontSize: 14, fontWeight: "500", color: colors.text, marginBottom: space.xs },
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: radius, paddingHorizontal: space.md, paddingVertical: space.md, fontSize: 16, color: colors.text, backgroundColor: colors.surface },
  button: { borderRadius: radius, paddingVertical: space.md, alignItems: "center", minHeight: 48, justifyContent: "center" },
  secondary: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border },
  buttonText: { fontSize: 16, fontWeight: "600" },
  error: { color: colors.danger, backgroundColor: colors.dangerSoft, padding: space.md, borderRadius: radius },
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingVertical: space.sm },
});

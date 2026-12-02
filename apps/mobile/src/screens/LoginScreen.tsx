import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, Text } from "react-native";

import { describeError, useSession } from "../session";
import { colors } from "../theme";
import { Button, ErrorText, Field, Muted, styles } from "../ui";

export function LoginScreen({ notice }: { notice?: string }) {
  const { signIn } = useSession();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!identifier.trim() || !password) return setError("Enter your email and password.");
    setBusy(true);
    setError(null);
    try {
      await signIn(identifier, password);
    } catch (e) {
      setError(describeError(e, "password"));
    } finally {
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <KeyboardAvoidingView style={styles.screen} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={[styles.content, { paddingTop: 64 }]} keyboardShouldPersistTaps="handled">
        <Text style={{ fontSize: 14, fontWeight: "700", letterSpacing: 2, color: colors.brand }}>YADUNEX</Text>
        <Text style={styles.title} accessibilityRole="header">
          Sign in
        </Text>
        {notice ? <Muted>{notice}</Muted> : null}
        <ErrorText>{error}</ErrorText>
        <Field
          label="Email or phone"
          value={identifier}
          onChangeText={setIdentifier}
          autoCapitalize="none"
          keyboardType="email-address"
          textContentType="username"
          autoComplete="username"
        />
        <Field
          label="Password"
          value={password}
          onChangeText={setPassword}
          secureTextEntry
          textContentType="password"
          autoComplete="current-password"
          onSubmitEditing={submit}
          returnKeyType="go"
        />
        <Button title="Sign in" onPress={submit} busy={busy} />
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

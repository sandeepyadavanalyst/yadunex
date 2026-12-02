import { useState } from "react";
import { ScrollView } from "react-native";

import { describeError, useSession } from "../session";
import { Button, ErrorText, Field, Muted, Title, styles } from "../ui";

export function MfaScreen() {
  const { verifyMfa, cancelMfa } = useSession();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!/^\d{6}$/.test(code)) return setError("Enter the 6-digit code.");
    setBusy(true);
    setError(null);
    try {
      await verifyMfa(code);
    } catch (e) {
      setError(describeError(e, "mfa"));
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView style={styles.screen} contentContainerStyle={[styles.content, { paddingTop: 64 }]} keyboardShouldPersistTaps="handled">
      <Title>Two-step verification</Title>
      <Muted>Enter the 6-digit code from your authenticator app.</Muted>
      <ErrorText>{error}</ErrorText>
      <Field
        label="Code"
        value={code}
        onChangeText={(v) => setCode(v.replace(/\D/g, "").slice(0, 6))}
        keyboardType="number-pad"
        textContentType="oneTimeCode"
        autoComplete="one-time-code"
        maxLength={6}
        onSubmitEditing={submit}
      />
      <Button title="Verify" onPress={submit} busy={busy} />
      <Button title="Start over" variant="secondary" onPress={cancelMfa} />
    </ScrollView>
  );
}

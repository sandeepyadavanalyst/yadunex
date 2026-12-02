import { View } from "react-native";

import { APP_VERSION } from "../config";
import { Muted, Title, styles } from "../ui";

export function ForceUpdateScreen({ minimum }: { minimum: string }) {
  return (
    <View style={[styles.screen, styles.content, { justifyContent: "center" }]}>
      <Title>Update required</Title>
      <Muted>
        This version of YADUNEX ({APP_VERSION}) is no longer supported. Please install version {minimum} or later from
        your app store to continue.
      </Muted>
    </View>
  );
}

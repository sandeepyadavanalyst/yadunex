import { StatusBar } from "expo-status-bar";
import { ActivityIndicator, View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { HomeScreen } from "./src/screens/HomeScreen";
import { InstitutePickerScreen } from "./src/screens/InstitutePickerScreen";
import { LoginScreen } from "./src/screens/LoginScreen";
import { MfaScreen } from "./src/screens/MfaScreen";
import { SessionProvider, useSession } from "./src/session";
import { colors } from "./src/theme";
import { styles } from "./src/ui";

function Router() {
  const { screen } = useSession();
  switch (screen.name) {
    case "boot":
      return (
        <View style={[styles.screen, { justifyContent: "center" }]}>
          <ActivityIndicator color={colors.brand} />
        </View>
      );
    case "login":
      return <LoginScreen notice={screen.notice} />;
    case "mfa":
      return <MfaScreen />;
    case "pick":
      return <InstitutePickerScreen memberships={screen.memberships} current={screen.current} />;
    case "home":
      return <HomeScreen />;
  }
}

export default function App() {
  return (
    <SafeAreaProvider>
      <SessionProvider>
        <StatusBar style="dark" />
        <Router />
      </SessionProvider>
    </SafeAreaProvider>
  );
}

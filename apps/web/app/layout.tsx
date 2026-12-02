import type { Metadata, Viewport } from "next";
import { THEME_BOOT_SCRIPT } from "@yadunex/ui/theme";
import { ServiceWorker } from "./sw-register";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "YADUNEX", template: "%s · YADUNEX" },
  description: "Educational ERP",
  manifest: "/manifest.webmanifest",
  applicationName: "YADUNEX",
  appleWebApp: { capable: true, title: "YADUNEX", statusBarStyle: "default" },
  icons: { icon: "/icons/icon.svg", apple: "/icons/icon-192.png" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#111827" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The theme attribute is set before hydration by the boot script, hence suppressHydrationWarning.
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Static string from @yadunex/ui (no user input): applies the saved theme before first paint. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body>
        {children}
        <ServiceWorker />
      </body>
    </html>
  );
}

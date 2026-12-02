import type { Metadata } from "next";
import { THEME_BOOT_SCRIPT } from "@yadunex/ui/theme";
import "./globals.css";

export const metadata: Metadata = { title: "YADUNEX Platform Console", robots: { index: false, follow: false } };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Static string from @yadunex/ui: applies the saved theme before first paint. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}

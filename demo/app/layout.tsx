import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Alfred × Cognition demo",
  description: "Receipt reconciliation with an accountant in the loop",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

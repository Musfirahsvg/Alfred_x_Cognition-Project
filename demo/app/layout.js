import "./globals.css";

export const metadata = {
  title: "Alfred x Cognition — receipt gaps",
  description: "Accountant review queue for missing receipts",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

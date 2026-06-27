import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "Musclass Studio",
  description: "AI scoring and vocal tuning workspace"
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

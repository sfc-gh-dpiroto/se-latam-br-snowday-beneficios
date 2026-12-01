import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Portal do instrutor · Snowday VR",
  robots: { index: false, follow: false },
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}

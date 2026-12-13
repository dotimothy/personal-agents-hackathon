import type { Metadata } from "next";
import "@fontsource-variable/roboto/wght.css";
import "./styles.css";
export const metadata: Metadata = {
  title: "Recoup · Game Board",
  description: "Your personal financial advocate.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

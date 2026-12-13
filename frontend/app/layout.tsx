import type { Metadata, Viewport } from "next";
import "@fontsource-variable/roboto/wght.css";
import "./styles.css";
import "./workspace-surfaces.css";
export const metadata: Metadata = {
  title: "Recoup · Saving Board",
  description: "Your personal financial advocate.",
};
export const viewport: Viewport = {
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

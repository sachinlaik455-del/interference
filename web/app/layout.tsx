import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import "./styles/tokens.css";

export const metadata: Metadata = {
  title: "Image Card — protect your pictures from AI editing",
  description:
    "Image Card protects your pictures from AI editing: upload a photo, get an invisible protection layer computed by real research-based algorithms. No account needed.",
  icons: { icon: "/favicon.svg" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="topbar">
          <div className="topbar-inner">
            <Link href="/" className="wordmark">
              <span className="mark" aria-hidden="true" />
              Image Card
            </Link>
            <nav className="topnav" aria-label="Main">
              <Link href="/">Protect</Link>
              <Link href="/app/history">History</Link>
              <Link href="/faq">FAQ</Link>
            </nav>
            <div className="topbar-spacer" />
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}

import Link from "next/link";

export const metadata = { title: "Pricing — Image Card" };

export default function Pricing() {
  return (
    <main className="page container">
      <div className="page-head"><h2 style={{ fontSize: "var(--size-5)" }}>Pricing</h2></div>
      <p style={{ color: "var(--text-2)", maxWidth: "60ch" }}>
        Image Card is in a free research preview. Basic protection — upload, protect, download —
        needs no account. Paid plans are planned for batch processing, stronger protection
        methods and API access; this page will change when they exist.
      </p>
      <div className="grid-2" style={{ marginTop: "var(--s-6)" }}>
        <div className="card">
          <h3>Guest</h3>
          <p style={{ fontSize: "var(--size-4)", margin: "var(--s-3) 0" }}>Free</p>
          <ul style={{ color: "var(--text-2)", paddingLeft: "var(--s-5)" }}>
            <li>2 images per upload, 6 per day</li>
            <li>100 MB storage</li>
            <li>Files deleted automatically within 24 hours</li>
            <li>All three protection profiles</li>
          </ul>
        </div>
        <div className="card">
          <h3>Free account</h3>
          <p style={{ fontSize: "var(--size-4)", margin: "var(--s-3) 0" }}>Free</p>
          <ul style={{ color: "var(--text-2)", paddingLeft: "var(--s-5)" }}>
            <li>8 images per upload, 30 jobs per month</li>
            <li>500 MB storage</li>
            <li>Files kept 30 days, deletable anytime</li>
            <li>All three protection profiles</li>
          </ul>
          <Link href="/register" className="btn btn-primary">Create account</Link>
        </div>
      </div>
      <p className="hint" style={{ marginTop: "var(--s-5)" }}>
        Paid tiers (batch processing, advanced methods, API access) are planned but not
        implemented — this page will say so until they exist.
      </p>
    </main>
  );
}

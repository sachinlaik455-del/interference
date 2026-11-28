export const metadata = { title: "Privacy Policy — Image Card" };

export default function Privacy() {
  return (
    <main className="page container" style={{ maxWidth: 800 }}>
      <div className="page-head"><h2 style={{ fontSize: "var(--size-5)" }}>Privacy Policy</h2></div>
      <p className="meta">Research preview — last updated November 2026</p>
      <h3 style={{ marginTop: "var(--s-6)" }}>What we collect</h3>
      <ul style={{ color: "var(--text-2)", paddingLeft: "var(--s-6)" }}>
        <li><strong>Your images.</strong> Uploaded originals and their protected outputs, stored privately under random identifiers.</li>
        <li><strong>Account data</strong> (optional): an email address and a password hash — never the password itself.</li>
        <li><strong>Operational metadata:</strong> file sizes, dimensions, format, hashes, timestamps, coarse error codes. No image content, no analytics trackers.</li>
        <li><strong>Contact messages</strong> if you write to us.</li>
      </ul>
      <h3 style={{ marginTop: "var(--s-6)" }}>What we never do</h3>
      <ul style={{ color: "var(--text-2)", paddingLeft: "var(--s-6)" }}>
        <li>We never send your images to third-party AI services. All processing runs on our own server with locally hosted models.</li>
        <li>We never use your images to train anything.</li>
        <li>We never log image content, tokens, or passwords.</li>
        <li>We never make your uploads public or share them with other users.</li>
        <li>We do not use analytics, advertising, or tracking cookies. Bearer tokens are held by your browser&apos;s local storage for your own session only.</li>
      </ul>
      <h3 style={{ marginTop: "var(--s-6)" }}>How long we keep files</h3>
      <ul style={{ color: "var(--text-2)", paddingLeft: "var(--s-6)" }}>
        <li><strong>Without an account:</strong> everything is deleted automatically within 24 hours.</li>
        <li><strong>With a free account:</strong> files are kept for 30 days, then deleted automatically, or immediately when you delete them.</li>
      </ul>
      <h3 style={{ marginTop: "var(--s-6)" }}>Your choices</h3>
      <p>Delete individual images at any time. Questions or deletion requests: use the contact page.</p>
    </main>
  );
}

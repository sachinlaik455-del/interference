import Link from "next/link";
import { UploadZone } from "./upload-zone";

export default function Landing() {
  return (
    <main>
      <section className="hero">
        <div className="container">
          <h1>Protect your pictures from AI editing.</h1>
          <p className="hero-sub">
            Image Card adds an invisible, research-based protection layer to your photos that
            disrupts common AI image-editing tools — the photo looks the same to people. No
            account needed: upload, protect, download.
          </p>
          <div className="card" style={{ marginTop: "var(--s-6)" }}>
            <UploadZone />
            <p className="hint" style={{ marginTop: "var(--s-4)", marginBottom: 0 }}>
              Files are processed on our own server, never sent to third-party AI services, and
              automatically deleted within 24 hours. <Link href="/privacy">Privacy</Link> ·{" "}
              <Link href="/terms">Terms</Link>
            </p>
          </div>
        </div>
      </section>

      <section className="hero-demo">
        <div className="container">
          <img src="/hero.png" alt="" width={1068} height={384} loading="lazy" />
          <p className="meta" style={{ padding: "var(--s-3) 0" }}>
            Real engine output: the protected photo is visually identical; the amplified
            difference shows the invisible protection layer.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>How it works</h2>
          <div className="grid-2" style={{ marginTop: "var(--s-6)" }}>
            <div className="step">
              <span className="step-n">1</span>
              <div>
                <h3>Upload</h3>
                <p style={{ fontSize: "var(--size-1)", marginTop: "var(--s-1)" }}>
                  Choose a JPEG, PNG, or WebP photo — straight from your phone or computer. The
                  original file is never modified.
                </p>
              </div>
            </div>
            <div className="step">
              <span className="step-n">2</span>
              <div>
                <h3>Protect</h3>
                <p style={{ fontSize: "var(--size-1)", marginTop: "var(--s-1)" }}>
                  Our server computes an invisible adversarial layer against the image encoder of
                  Stable Diffusion — the method published as PhotoGuard. This takes several
                  minutes of real computation.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>What protection does — and does not do</h2>
          <p style={{ marginTop: "var(--s-4)" }}>
            Protection makes popular AI editing pipelines produce degraded or broken results from
            your image. It is a difficulty raise, not a guarantee:
          </p>
          <ul style={{ color: "var(--text-2)", maxWidth: "68ch", paddingLeft: "var(--s-6)", marginTop: "var(--s-3)" }}>
            <li>Edits can still happen — the goal is that common AI editors produce worse results.</li>
            <li>Resizing, recompression, screenshots, and noise-then-upscale tools can weaken or remove the effect.</li>
            <li>Other or future AI models may be unaffected.</li>
          </ul>
          <p style={{ marginTop: "var(--s-4)" }}>
            Measured test results, including the transformations that defeat the protection, are
            published in our <Link href="/faq">evaluation notes</Link>.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>How this differs from other tools</h2>
          <div className="card" style={{ marginTop: "var(--s-5)", padding: 0, overflowX: "auto" }}>
            <table className="compare-table">
              <thead>
                <tr><th>Tool</th><th>Threat model</th><th>Approach</th></tr>
              </thead>
              <tbody>
                <tr><td>Image Card</td><td>Disrupting AI image-to-image editing and inpainting of personal photos</td><td>Adversarial pixel layer optimized against diffusion-model encoders</td></tr>
                <tr><td>Glaze</td><td>Preventing style imitation of artwork</td><td>Cloaking perturbations against style mimicry</td></tr>
                <tr><td>Nightshade</td><td>Poisoning training data</td><td>Prompt-aligned poison samples</td></tr>
                <tr><td>C2PA Content Credentials</td><td>Provenance — recording origin and edits</td><td>Signed metadata; does not alter pixels or block edits</td></tr>
                <tr><td>SynthID</td><td>Detecting AI-generated content</td><td>Generation-time watermarking and detection</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>Frequently asked</h2>
          <p style={{ marginTop: "var(--s-4)" }}>
            The full list is on the <Link href="/faq">FAQ page</Link>. Pricing:{" "}
            <Link href="/pricing">free during the research preview</Link>.
          </p>
        </div>
      </section>

      <footer className="site">
        <div className="container footer-grid">
          <div>
            <strong style={{ color: "var(--text-2)" }}>Image Card</strong>
            <p style={{ marginTop: "var(--s-2)", maxWidth: "52ch" }}>
              Research preview. Protection raises the difficulty of some AI-editing pipelines
              under tested conditions; it is not a guarantee. Method: reimplementation of
              PhotoGuard (arXiv:2302.06588) — credit to MadryLab and the paper&apos;s authors.
            </p>
          </div>
          <nav aria-label="Footer" className="footer-nav">
            <Link href="/faq">FAQ</Link>
            <Link href="/pricing">Pricing</Link>
            <Link href="/contact">Contact</Link>
            <Link href="/terms">Terms</Link>
            <Link href="/privacy">Privacy</Link>
          </nav>
        </div>
      </footer>
    </main>
  );
}

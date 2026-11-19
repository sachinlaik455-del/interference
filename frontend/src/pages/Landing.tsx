import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, PublicConfig } from "../api";
import { useAuth } from "../auth";
import UploadBox from "../components/UploadBox";

export default function Landing() {
  const { user } = useAuth();
  const [config, setConfig] = useState<PublicConfig | null>(null);

  useEffect(() => {
    api.get<PublicConfig>("/api/public-config").then(setConfig).catch(() => {});
  }, []);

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
            <UploadBox config={config} maxFiles={user?.is_guest ? config?.limits.guest_max_files : undefined} />
            <p className="hint" style={{ marginTop: "var(--s-4)", marginBottom: 0 }}>
              Files are processed on our own server, never sent to third-party AI services, and{" "}
              {user?.is_guest ? "automatically deleted within 24 hours" : "deleted after 30 days"}.{" "}
              <Link to="/privacy">Privacy</Link> · <Link to="/terms">Terms</Link>
            </p>
          </div>
        </div>
      </section>

      <section className="hero-demo" aria-hidden="true">
        <img src="/hero.png" alt="" width="1360" height="384" loading="lazy" />
        <p className="meta" style={{ padding: "var(--s-3) var(--s-6)" }}>
          Real engine output: the protected photo is visually identical; the amplified difference
          shows the invisible protection layer.
        </p>
      </section>

      <section className="section">
        <div className="container">
          <h2>How it works</h2>
          <div className="grid-3" style={{ marginTop: "var(--s-6)" }}>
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
            <div className="step">
              <span className="step-n">3</span>
              <div>
                <h3>Compare and download</h3>
                <p style={{ fontSize: "var(--size-1)", marginTop: "var(--s-1)" }}>
                  Inspect the original next to the protected version at full resolution, then
                  download the protected image and post it anywhere.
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
            <li>A determined attacker can reduce its effect with countermeasures.</li>
          </ul>
          <p style={{ marginTop: "var(--s-4)" }}>
            Measured test results, including the transformations that defeat the protection, are
            published in our <Link to="/faq">evaluation notes</Link>.
          </p>
        </div>
      </section>

      {config && (
        <section className="section">
          <div className="container">
            <h2>Formats and limits</h2>
            <div className="grid-2" style={{ marginTop: "var(--s-5)" }}>
              <div className="card">
                <h3 style={{ fontSize: "var(--size-2)" }}>Accepted files</h3>
                <dl className="kv" style={{ marginTop: "var(--s-3)" }}>
                  <dt>Formats</dt>
                  <dd>{config.limits.formats.join(", ")}</dd>
                  <dt>Max file size</dt>
                  <dd className="tabular">{config.limits.max_upload_mb} MB</dd>
                  <dt>Max dimensions</dt>
                  <dd className="tabular">about {Math.round(Math.sqrt(config.limits.max_pixels))}×{Math.round(Math.sqrt(config.limits.max_pixels))} pixels</dd>
                  <dt>Files per upload</dt>
                  <dd className="tabular">{config.limits.guest_max_files} without an account, {config.limits.max_batch_files} with</dd>
                </dl>
              </div>
              <div className="card">
                <h3 style={{ fontSize: "var(--size-2)" }}>Storage</h3>
                <dl className="kv" style={{ marginTop: "var(--s-3)" }}>
                  <dt>Without an account</dt>
                  <dd>deleted automatically within {config.guest.retention_hours} hours</dd>
                  <dt>With a free account</dt>
                  <dd>deleted after {config.account_retention_days} days, or anytime by you</dd>
                  <dt>Processing time</dt>
                  <dd>several minutes per image, depending on profile</dd>
                </dl>
              </div>
            </div>
          </div>
        </section>
      )}

      <section className="section">
        <div className="container">
          <h2>How this differs from other tools</h2>
          <div className="card" style={{ marginTop: "var(--s-5)", padding: 0, overflowX: "auto" }}>
            <table className="compare-table">
              <thead>
                <tr>
                  <th>Tool</th>
                  <th>Threat model</th>
                  <th>Approach</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Image Card</td>
                  <td>Disrupting AI image-to-image editing and inpainting of personal photos</td>
                  <td>Adversarial pixel layer optimized against diffusion-model encoders</td>
                </tr>
                <tr>
                  <td>Glaze</td>
                  <td>Preventing style imitation of artwork</td>
                  <td>Cloaking perturbations against style mimicry</td>
                </tr>
                <tr>
                  <td>Nightshade</td>
                  <td>Poisoning training data</td>
                  <td>Prompt-aligned poison samples</td>
                </tr>
                <tr>
                  <td>C2PA Content Credentials</td>
                  <td>Provenance — recording origin and edits</td>
                  <td>Signed metadata; does not alter pixels or block edits</td>
                </tr>
                <tr>
                  <td>SynthID</td>
                  <td>Detecting AI-generated content</td>
                  <td>Generation-time watermarking and detection</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>Frequently asked</h2>
          <p style={{ marginTop: "var(--s-4)" }}>
            The full list is on the <Link to="/faq">FAQ page</Link>. The short version:
          </p>
          <div style={{ marginTop: "var(--s-3)" }}>
            <details className="faq">
              <summary>Will the protected image look different?</summary>
              <p>
                No — and the workspace shows you real measurements (PSNR, SSIM, maximum pixel
                change) before you download anything.
              </p>
            </details>
            <details className="faq">
              <summary>Does it survive posting to social platforms?</summary>
              <p>
                Often not fully: platforms resize and recompress images, which weakens protection.
                It is strongest for the original file.
              </p>
            </details>
            <details className="faq">
              <summary>Does it stop deepfakes of my face?</summary>
              <p>
                No tool can promise that. This targets diffusion editing pipelines generally and
                provides no face-specific guarantee.
              </p>
            </details>
            <details className="faq">
              <summary>Do I need an account?</summary>
              <p>
                No. Without an account your files are automatically deleted within{" "}
                {config?.guest?.retention_hours ?? 24} hours. A free account keeps them for{" "}
                {config?.account_retention_days ?? 30} days and raises the daily limits.
              </p>
            </details>
          </div>
        </div>
      </section>

      <footer className="site">
        <div className="container footer-grid">
          <div>
            <strong style={{ color: "var(--text-2)" }}>Image Card</strong>
            <p style={{ marginTop: "var(--s-2)", maxWidth: "52ch" }}>
              Research preview. Protection raises the difficulty of some AI-editing pipelines
              under tested conditions; it is not a guarantee. Method: reimplementation of
              PhotoGuard (arXiv:2302.06588) — credit to MadryLab and the paper's authors.
            </p>
          </div>
          <nav aria-label="Footer" className="footer-nav">
            <Link to="/faq">FAQ</Link>
            <Link to="/contact">Contact</Link>
            <Link to="/terms">Terms</Link>
            <Link to="/privacy">Privacy</Link>
          </nav>
        </div>
      </footer>
    </main>
  );
}

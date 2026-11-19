import { Link } from "react-router-dom";
import { useAuth } from "../auth";

export default function Landing() {
  const { user } = useAuth();
  const primary = user ? "/app" : "/register";
  const primaryLabel = user ? "Open workspace" : "Create account";
  return (
    <main>
      <section className="hero">
        <div className="container">
          <h1>Make your photos harder to AI-edit.</h1>
          <p className="hero-sub">
            Interference adds an invisible, research-based adversarial perturbation to your images
            that disrupts common AI image-editing pipelines — while the image looks the same to
            people. It raises the difficulty of unauthorized manipulation; it does not make images
            impossible to edit.
          </p>
          <div className="hero-actions">
            <Link to={primary} className="btn btn-primary">
              {primaryLabel}
            </Link>
            <Link to="/login" className="btn btn-ghost">
              Sign in
            </Link>
          </div>
          <div className="hero-demo" aria-hidden="true">
            <img src="/hero.png" alt="" width="1360" height="340" />
          </div>
        </div>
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
                  Upload an original photo. It stays private to your account and is never sent to
                  third-party AI services.
                </p>
              </div>
            </div>
            <div className="step">
              <span className="step-n">2</span>
              <div>
                <h3>Protect</h3>
                <p style={{ fontSize: "var(--size-1)", marginTop: "var(--s-1)" }}>
                  Our engine computes a bounded, imperceptible pixel perturbation optimized against
                  the image encoder of a Stable Diffusion model — the method published as
                  PhotoGuard.
                </p>
              </div>
            </div>
            <div className="step">
              <span className="step-n">3</span>
              <div>
                <h3>Inspect and export</h3>
                <p style={{ fontSize: "var(--size-1)", marginTop: "var(--s-1)" }}>
                  Compare original and protected versions at full resolution, review a quality
                  report with real measurements, and download the protected image.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>What this is not</h2>
          <p style={{ marginTop: "var(--s-4)" }}>
            Published research on adversarial perturbations — including work by the method's own
            authors — documents real limits. We state them plainly:
          </p>
          <ul style={{ color: "var(--text-2)", maxWidth: "68ch", paddingLeft: "var(--s-6)", marginTop: "var(--s-3)" }}>
            <li>Edits can still happen. Protection aims to make pipeline outputs degraded or useless, not to block access.</li>
            <li>Resizing, recompression, screenshots, blur or denoising, and noise-then-upscale purification can weaken or remove the effect.</li>
            <li>It is tuned against specific model families. Other or future models may be unaffected.</li>
            <li>A determined attacker who knows about the protection can apply countermeasures that reduce its effect substantially.</li>
          </ul>
          <p style={{ marginTop: "var(--s-4)" }}>
            See the evaluation documentation for our measured test results, including the
            transformations that defeat the perturbation.
          </p>
        </div>
      </section>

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
                  <td>Interference</td>
                  <td>Disrupting AI image-to-image editing and inpainting of personal photos</td>
                  <td>Adversarial pixel perturbation optimized against diffusion-model encoders</td>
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
                  <td>Mist</td>
                  <td>Preventing model fine-tuning on artwork</td>
                  <td>Diffusion-gradient perturbations</td>
                </tr>
                <tr>
                  <td>C2PA Content Credentials</td>
                  <td>Provenance — recording origin and edit history</td>
                  <td>Cryptographic signed metadata; does not alter pixels or block edits</td>
                </tr>
                <tr>
                  <td>SynthID</td>
                  <td>Detecting AI-generated content</td>
                  <td>Generation-time watermarking and detection</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="hint" style={{ marginTop: "var(--s-3)" }}>
            These are different problems. A style-protection tool does not stop someone from
            editing your photo; a provenance manifest does not change how an editor behaves.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>Pricing</h2>
          <p style={{ marginTop: "var(--s-4)" }}>
            During the research preview the platform is free: up to 30 protected images per month
            per account. Paid plans are planned but not implemented, and this page will say so
            until they exist.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <h2>Frequently asked</h2>
          <div style={{ marginTop: "var(--s-4)" }}>
            <details className="faq">
              <summary>Will the protected image look different?</summary>
              <p>
                The perturbation is bounded at a maximum of a few pixel values per channel and is
                optimized to stay imperceptible. The workspace shows you real measured deltas —
                PSNR, SSIM, and the actual maximum pixel change — before you download anything.
              </p>
            </details>
            <details className="faq">
              <summary>Does it survive posting to social platforms?</summary>
              <p>
                Often not fully. Platforms resize and recompress images, which is documented to
                weaken adversarial perturbations. Treat protection as strongest for the original
                file and verify against the transformations you expect.
              </p>
            </details>
            <details className="faq">
              <summary>Does it stop deepfakes of my face?</summary>
              <p>
                No tool can promise that. This method targets diffusion editing pipelines
                generally; it is not a face-specific defense, and we do not claim identity
                protection.
              </p>
            </details>
            <details className="faq">
              <summary>What happens to my uploads?</summary>
              <p>
                They are stored privately for your account only, excluded from logs, never used
                for training, and never sent to external AI services. You can delete images and
                outputs at any time; files past the retention window are purged automatically.
              </p>
            </details>
            <details className="faq">
              <summary>Is the method original research?</summary>
              <p>
                No. We reimplement the encoder-attack method from the PhotoGuard paper (Salman et
                al., 2023, MIT-licensed reference code) with production engineering changes that
                are documented openly. Credit belongs to the original authors.
              </p>
            </details>
          </div>
        </div>
      </section>

      <footer className="site">
        <div className="container">
          Research preview. Protection raises difficulty under tested conditions; it is not a
          guarantee. Method: reimplementation of PhotoGuard (arXiv:2302.06588) — credit to MadryLab
          and the paper's authors.
        </div>
      </footer>
    </main>
  );
}

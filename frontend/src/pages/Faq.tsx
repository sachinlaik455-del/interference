import { Link } from "react-router-dom";

export default function Faq() {
  return (
    <main className="page container">
      <div className="page-head">
        <h2 style={{ fontSize: "var(--size-5)" }}>Frequently asked questions</h2>
      </div>

      <details className="faq">
        <summary>Do I need an account?</summary>
        <p>
          No. You can upload and protect images without one. Without an account, your files are
          deleted automatically within 24 hours and the daily limits are smaller. A free account
          keeps files for 30 days, raises the limits, and lets you delete things manually.
        </p>
      </details>
      <details className="faq">
        <summary>What does "protection" actually change in my image?</summary>
        <p>
          It adds a tiny, calculated adjustment to pixel values — at most a few levels out of 255
          per channel, and far less on average. The adjustment is optimized so that image
          encoders inside AI editing systems (Stable Diffusion family) produce corrupted
          representations, which degrades the results of AI edits made from your photo.
        </p>
      </details>
      <details className="faq">
        <summary>Is this the same as a watermark?</summary>
        <p>
          No. A watermark is visible or detectable metadata; it does not change how an AI editor
          behaves. This is an adversarial perturbation — computed against a real model so that
          editing pipelines misprocess the image.
        </p>
      </details>
      <details className="faq">
        <summary>Which AI tools does it affect?</summary>
        <p>
          It targets the image encoder of the Stable Diffusion family, which powers many popular
          open-source and hosted editing tools (image-to-image, inpainting, variations). Tools
          built on entirely different architectures may be unaffected. We only claim what we test
          against; see the evaluation notes below.
        </p>
      </details>
      <details className="faq">
        <summary>What weakens or removes the protection?</summary>
        <p>
          Common transformations: resizing, JPEG/WebP recompression, screenshots, cropping,
          blurring or denoising, and "noise then upscale" purification. Published research
          (Hönig et al., arXiv:2406.12027) shows such preprocessing defeats perturbation-based
          protection generally — ours is not an exception. Protection is strongest for the
          original file, weaker after any transformation.
        </p>
      </details>
      <details className="faq">
        <summary>Does it stop deepfakes of my face?</summary>
        <p>
          No. This method targets diffusion editing pipelines generally. It is not a
          face-specific defense and we do not claim identity protection. Face-specific tools
          (such as Anti-DreamBooth-style methods) address a different threat model.
        </p>
      </details>
      <details className="faq">
        <summary>What are the measured results?</summary>
        <p>
          Our controlled parity experiment against the original PhotoGuard reference code showed
          equivalent behavior (identical perturbation bound of 8/255, PSNR 31.6 dB, SSIM 0.829).
          Robustness testing of protected images against transformations is documented in the
          repository's evaluation notes; cases where transformations defeat the protection are
          reported, not hidden.
        </p>
      </details>
      <details className="faq">
        <summary>How long does processing take?</summary>
        <p>
          Several minutes of real optimization per image on our current hardware — roughly 3-5
          minutes for the Balanced profile and longer for Strong. The progress display reflects
          actual computation, not a timer.
        </p>
      </details>
      <details className="faq">
        <summary>What happens to my uploads?</summary>
        <p>
          They are stored privately on our server, never sent to third-party AI services, never
          used for training, and excluded from logs. Guests' files are deleted automatically
          within 24 hours; account holders' files after 30 days or on request. See{" "}
          <Link to="/privacy">Privacy</Link>.
        </p>
      </details>
      <details className="faq">
        <summary>Is the method original research?</summary>
        <p>
          No. We reimplement the encoder-attack method from the PhotoGuard paper (Salman et al.,
          2023; MIT-licensed reference code by MadryLab) with production engineering changes that
          are documented openly in the repository. Credit belongs to the original authors.
        </p>
      </details>

      <p style={{ marginTop: "var(--s-6)" }}>
        Something unanswered? <Link to="/contact">Contact us</Link>.
      </p>
    </main>
  );
}

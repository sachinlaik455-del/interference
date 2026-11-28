import Link from "next/link";

export const metadata = { title: "FAQ — Image Card" };

export default function Faq() {
  return (
    <main className="page container">
      <div className="page-head"><h2 style={{ fontSize: "var(--size-5)" }}>Frequently asked questions</h2></div>
      <details className="faq"><summary>Do I need an account?</summary><p>No. Without an account your files are deleted automatically within 24 hours and daily limits are smaller. A free account keeps files for 30 days and raises the limits.</p></details>
      <details className="faq"><summary>What does &quot;protection&quot; actually change in my image?</summary><p>A tiny, calculated adjustment to pixel values — at most a few levels out of 255 per channel — optimized so that image encoders inside AI editing systems (Stable Diffusion family) produce corrupted representations, degrading edits made from your photo.</p></details>
      <details className="faq"><summary>Which AI tools does it affect?</summary><p>It targets the image encoder of the Stable Diffusion family, which powers many editing tools (image-to-image, inpainting, variations). Tools built on different architectures may be unaffected. We only claim what we test.</p></details>
      <details className="faq"><summary>What weakens or removes the protection?</summary><p>Resizing, JPEG/WebP recompression, screenshots, cropping, blurring, denoising, and noise-then-upscale purification. Published research (Hönig et al., arXiv:2406.12027) shows such preprocessing defeats perturbation-based protection generally — ours is not an exception. Protection is strongest for the original file.</p></details>
      <details className="faq"><summary>Does it stop deepfakes of my face?</summary><p>No. It targets diffusion editing pipelines generally; it is not a face-specific defense and we do not claim identity protection.</p></details>
      <details className="faq"><summary>What are the measured results?</summary><p>Controlled parity against the original PhotoGuard reference: identical perturbation bound (8/255), PSNR 31.6 dB, SSIM 0.829. Protection changes AI-edit outcomes substantially on untransformed images (edit divergence 0.53-0.72 on our test set) and survives crop, sharpening, brightness changes and metadata removal — but resize, JPEG, blur and social-media style recompression weaken it by one third to one half. Full details in the repository evaluation notes.</p></details>
      <details className="faq"><summary>How long does processing take?</summary><p>Several minutes of real optimization per image on current hardware. The progress display reflects actual computation, not a timer.</p></details>
      <details className="faq"><summary>What happens to my uploads?</summary><p>Stored privately, never sent to third-party AI services, never used for training, excluded from logs. Guests&apos; files are deleted within 24 hours; account holders&apos; after 30 days or on request. See <Link href="/privacy">Privacy</Link>.</p></details>
      <details className="faq"><summary>Is the method original research?</summary><p>No. We reimplement the encoder-attack method from the PhotoGuard paper (Salman et al., 2023; MIT-licensed reference code by MadryLab) with production engineering changes documented openly. Credit belongs to the original authors.</p></details>
      <p style={{ marginTop: "var(--s-6)" }}>Something unanswered? <Link href="/contact">Contact us</Link>.</p>
    </main>
  );
}

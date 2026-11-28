export const metadata = { title: "Terms of Service — Image Card" };

export default function Terms() {
  return (
    <main className="page container" style={{ maxWidth: 800 }}>
      <div className="page-head"><h2 style={{ fontSize: "var(--size-5)" }}>Terms of Service</h2></div>
      <p className="meta">Research preview — last updated November 2026</p>
      <h3 style={{ marginTop: "var(--s-6)" }}>1. What the service does</h3>
      <p>Image Card applies an adversarial pixel perturbation to images you upload, intended to degrade the results of AI-based image editing performed on the protected file. The service is provided as a research preview.</p>
      <h3 style={{ marginTop: "var(--s-6)" }}>2. No guarantee of protection</h3>
      <p>Protection raises the difficulty of some AI-editing pipelines under tested conditions. It does not make images impossible to edit, does not work against every model, and can be weakened or removed by common transformations such as resizing, recompression, screenshots, and denoising. We publish our measured results and their limits. To the maximum extent permitted by law, the service is provided &quot;as is&quot; without warranties of any kind.</p>
      <h3 style={{ marginTop: "var(--s-6)" }}>3. Acceptable use</h3>
      <p>You may only upload images you own or have permission to use. You may not use the service to violate any law or the rights of others. We may suspend abuse.</p>
      <h3 style={{ marginTop: "var(--s-6)" }}>4. Your content</h3>
      <p>You keep all rights to your images. We process them only to provide the service, on our own infrastructure. We do not use them for training, do not send them to third-party AI services, and do not make them public. Without an account, files are deleted automatically within 24 hours; with a free account, after 30 days or immediately when you delete them.</p>
      <h3 style={{ marginTop: "var(--s-6)" }}>5. Attribution</h3>
      <p>The protection method is a reimplementation of PhotoGuard (Salman et al., arXiv:2302.06588, MIT-licensed reference implementation by MadryLab). We make no claim of original research and pass on the required attribution.</p>
      <h3 style={{ marginTop: "var(--s-6)" }}>6. Contact</h3>
      <p>Questions about these terms: use the contact page.</p>
    </main>
  );
}

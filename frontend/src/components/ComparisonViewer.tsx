import { useCallback, useEffect, useRef, useState } from "react";

type Mode = "slider" | "split" | "original" | "protected";

interface Props {
  originalUrl: string;
  protectedUrl: string;
  width: number;
  height: number;
}

/** Loads an image element from a URL (authenticated cookie request). */
function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Image failed to load"));
    img.src = url;
  });
}

export default function ComparisonViewer({ originalUrl, protectedUrl, width, height }: Props) {
  const [mode, setMode] = useState<Mode>("slider");
  const [fitScale, setFitScale] = useState(1);
  const scaleRef = useRef(1);
  const offsetRef = useRef({ x: width / 2, y: height / 2 });
  const [zoomLabel, setZoomLabel] = useState("100%");

  const origImg = useRef<HTMLImageElement | null>(null);
  const protImg = useRef<HTMLImageElement | null>(null);
  const origCanvas = useRef<HTMLCanvasElement>(null);
  const protCanvas = useRef<HTMLCanvasElement>(null);
  const clipCanvas = useRef<HTMLCanvasElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const dividerRef = useRef<HTMLDivElement>(null);
  const [dividerPct, setDividerPct] = useState(50);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [deltaReadout, setDeltaReadout] = useState<string | null>(null);
  const diffSampler = useRef<{ a: ImageData; b: ImageData } | null>(null);

  const clampOffset = useCallback(
    (scale: number, x: number, y: number, paneW: number, paneH: number) => {
      const halfW = paneW / 2 / scale;
      const halfH = paneH / 2 / scale;
      const cx = Math.min(Math.max(x, Math.min(halfW, width - halfW)), Math.max(halfW, width - halfW));
      const cy = Math.min(Math.max(y, Math.min(halfH, height - halfH)), Math.max(halfH, height - halfH));
      return { x: cx, y: cy };
    },
    [width, height]
  );

  const redraw = useCallback(() => {
    const stage = stageRef.current;
    if (!stage || !origImg.current || !protImg.current) return;
    const scale = scaleRef.current;
    const dpr = window.devicePixelRatio || 1;

    const drawPane = (canvas: HTMLCanvasElement | null, img: HTMLImageElement, pane: HTMLElement | null) => {
      if (!canvas || !pane) return;
      const paneW = pane.clientWidth;
      const paneH = pane.clientHeight;
      canvas.width = Math.max(1, Math.round(paneW * dpr));
      canvas.height = Math.max(1, Math.round(paneH * dpr));
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.imageSmoothingEnabled = scale < 2;
      ctx.setTransform(
        dpr * scale, 0, 0, dpr * scale,
        dpr * (paneW / 2 - offsetRef.current.x * scale),
        dpr * (paneH / 2 - offsetRef.current.y * scale),
      );
      ctx.drawImage(img, 0, 0, width, height);
    };

    if (mode === "split") {
      const panes = stage.querySelectorAll<HTMLElement>(".viewer-pane");
      drawPane(origCanvas.current, origImg.current, panes[0]);
      drawPane(protCanvas.current, protImg.current, panes[1]);
    } else {
      drawPane(origCanvas.current, origImg.current, stage);
      drawPane(protCanvas.current, protImg.current, clipCanvas.current);
    }
  }, [mode, width, height]);

  const fit = useCallback(() => {
    const stage = stageRef.current;
    if (!stage) return;
    const paneW = mode === "split" ? stage.clientWidth / 2 : stage.clientWidth;
    const paneH = stage.clientHeight;
    const s = Math.min(paneW / width, paneH / height);
    setFitScale(s);
    scaleRef.current = s;
    offsetRef.current = { x: width / 2, y: height / 2 };
    setZoomLabel(`${Math.round(s * 100)}%`);
    redraw();
  }, [mode, width, height, redraw]);

  const setZoom = useCallback(
    (target: number, about?: { x: number; y: number }) => {
      const stage = stageRef.current;
      if (!stage) return;
      const paneW = mode === "split" ? stage.clientWidth / 2 : stage.clientWidth;
      const paneH = stage.clientHeight;
      const oldScale = scaleRef.current;
      const newScale = Math.min(Math.max(target, Math.min(fitScale, 1) * 0.5), 16);
      const focus = about || offsetRef.current;
      const off = offsetRef.current;
      const nx = focus.x + (off.x - focus.x) * (oldScale / newScale);
      const ny = focus.y + (off.y - focus.y) * (oldScale / newScale);
      scaleRef.current = newScale;
      offsetRef.current = clampOffset(newScale, nx, ny, paneW, paneH);
      setZoomLabel(`${Math.round(newScale * 100)}%`);
      redraw();
    },
    [clampOffset, fitScale, mode, redraw]
  );

  // Load both images once.
  useEffect(() => {
    let alive = true;
    setReady(false);
    setError("");
    diffSampler.current = null;
    Promise.all([loadImage(originalUrl), loadImage(protectedUrl)])
      .then(([a, b]) => {
        if (!alive) return;
        origImg.current = a;
        protImg.current = b;
        // Pixel-level diff sampler for the loupe, built from actual decoded pixels.
        const ca = document.createElement("canvas");
        ca.width = a.naturalWidth;
        ca.height = a.naturalHeight;
        ca.getContext("2d")?.drawImage(a, 0, 0);
        const cb = document.createElement("canvas");
        cb.width = b.naturalWidth;
        cb.height = b.naturalHeight;
        cb.getContext("2d")?.drawImage(b, 0, 0);
        const caCtx = ca.getContext("2d", { willReadFrequently: true });
        const cbCtx = cb.getContext("2d", { willReadFrequently: true });
        if (caCtx && cbCtx) {
          diffSampler.current = { a: caCtx.getImageData(0, 0, ca.width, ca.height), b: cbCtx.getImageData(0, 0, cb.width, cb.height) };
        }
        setReady(true);
      })
      .catch(() => alive && setError("Could not load images."));
    return () => {
      alive = false;
    };
  }, [originalUrl, protectedUrl]);

  useEffect(() => {
    if (!ready) return;
    fit();
  }, [ready, mode, fit]);

  // Redraw on resize.
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !ready) return;
    const ro = new ResizeObserver(() => redraw());
    ro.observe(stage);
    return () => ro.disconnect();
  }, [ready, redraw]);

  // Pointer pan + wheel zoom + loupe sampling.
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !ready) return;
    let dragging = false;
    let last = { x: 0, y: 0 };

    const toImageCoords = (clientX: number, clientY: number) => {
      const rect = stage.getBoundingClientRect();
      const paneW = mode === "split" ? rect.width / 2 : rect.width;
      const px = mode === "split" ? clientX - rect.left - (clientX - rect.left > paneW ? paneW : 0) : clientX - rect.left;
      const py = clientY - rect.top;
      const scale = scaleRef.current;
      return {
        x: offsetRef.current.x + (px - paneW / 2) / scale,
        y: offsetRef.current.y + (py - rect.height / 2) / scale,
      };
    };

    const sample = (clientX: number, clientY: number) => {
      if (!diffSampler.current || mode === "split") {
        setDeltaReadout(null);
        return;
      }
      const p = toImageCoords(clientX, clientY);
      const ix = Math.round(p.x);
      const iy = Math.round(p.y);
      const { a, b } = diffSampler.current;
      if (ix < 0 || iy < 0 || ix >= a.width || iy >= a.height) {
        setDeltaReadout(null);
        return;
      }
      const i = (iy * a.width + ix) * 4;
      const dr = Math.abs(a.data[i] - b.data[i]);
      const dg = Math.abs(a.data[i + 1] - b.data[i + 1]);
      const db = Math.abs(a.data[i + 2] - b.data[i + 2]);
      setDeltaReadout(`x${ix} y${iy}  Δr${dr} Δg${dg} Δb${db}  (of 255)`);
    };

    const onDown = (e: PointerEvent) => {
      // The comparison divider has its own drag handler; don't pan the canvas under it.
      if (dividerRef.current && dividerRef.current.contains(e.target as Node)) return;
      dragging = true;
      last = { x: e.clientX, y: e.clientY };
      (e.target as HTMLElement).classList?.add("dragging");
    };
    const onMove = (e: PointerEvent) => {
      sample(e.clientX, e.clientY);
      if (!dragging) return;
      const dx = e.clientX - last.x;
      const dy = e.clientY - last.y;
      last = { x: e.clientX, y: e.clientY };
      const paneW = mode === "split" ? stage.clientWidth / 2 : stage.clientWidth;
      const rect = stage.getBoundingClientRect();
      const o = offsetRef.current;
      const scale = scaleRef.current;
      offsetRef.current = clampOffset(
        scale,
        o.x - dx / scale,
        o.y - dy / scale,
        mode === "split" ? paneW : rect.width,
        rect.height
      );
      redraw();
    };
    const onUp = (e: PointerEvent) => {
      dragging = false;
      (e.target as HTMLElement).classList?.remove("dragging");
    };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.2 : 1 / 1.2;
      const rect = stage.getBoundingClientRect();
      const paneW = mode === "split" ? rect.width / 2 : rect.width;
      const px = mode === "split" ? e.clientX - rect.left - (e.clientX - rect.left > paneW ? paneW : 0) : e.clientX - rect.left;
      const py = e.clientY - rect.top;
      const scale = scaleRef.current;
      const focus = {
        x: offsetRef.current.x + (px - paneW / 2) / scale,
        y: offsetRef.current.y + (py - rect.height / 2) / scale,
      };
      setZoom(scale * factor, focus);
    };

    stage.addEventListener("pointerdown", onDown);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    stage.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      stage.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      stage.removeEventListener("wheel", onWheel);
    };
  }, [ready, mode, redraw, clampOffset, setZoom]);

  // Divider drag for slider mode.
  useEffect(() => {
    if (mode !== "slider") return;
    const stage = stageRef.current;
    const divider = dividerRef.current;
    if (!stage || !divider) return;
    let dragging = false;
    const onDown = (e: PointerEvent) => {
      if (e.target === divider || divider.contains(e.target as Node)) {
        dragging = true;
        e.preventDefault();
      }
    };
    const onMove = (e: PointerEvent) => {
      if (!dragging) return;
      const rect = stage.getBoundingClientRect();
      const pct = Math.min(Math.max(((e.clientX - rect.left) / rect.width) * 100, 1), 99);
      setDividerPct(pct);
    };
    const onUp = () => (dragging = false);
    stage.addEventListener("pointerdown", onDown);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      stage.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [mode]);

  const zoom100 = () => setZoom(1);
  const zoomFit = () => setZoom(fitScale);

  return (
    <div className="viewer-shell">
      <div className="viewer-toolbar">
        <div className="seg" role="group" aria-label="View mode">
          {(
            [
              ["slider", "Slider"],
              ["split", "Side by side"],
              ["original", "Original"],
              ["protected", "Protected"],
            ] as Array<[Mode, string]>
          ).map(([m, label]) => (
            <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>
              {label}
            </button>
          ))}
        </div>
        <span style={{ flex: 1 }} />
        <span className="meta tabular" aria-live="polite">
          {zoomLabel} · {width}×{height}
        </span>
        <button className="btn btn-ghost btn-sm" onClick={zoomFit}>
          Fit
        </button>
        <button className="btn btn-ghost btn-sm" onClick={zoom100}>
          100%
        </button>
        <button className="btn btn-ghost btn-sm" onClick={() => setZoom(scaleRef.current * 1.25)} aria-label="Zoom in">
          +
        </button>
        <button className="btn btn-ghost btn-sm" onClick={() => setZoom(scaleRef.current / 1.25)} aria-label="Zoom out">
          −
        </button>
      </div>

      {error && <div className="form-error" style={{ margin: "var(--s-4)" }}>{error}</div>}

      <div className={`viewer-stage${mode === "split" ? " split" : ""}`} ref={stageRef} style={{ touchAction: "none" }}>
        {!ready && <div className="skeleton">Loading images…</div>}

        {mode === "split" ? (
          <>
            <div className="viewer-pane">
              <span className="pane-label">Original</span>
              <canvas ref={origCanvas} />
            </div>
            <div className="viewer-pane">
              <span className="pane-label">Protected</span>
              <canvas ref={protCanvas} />
            </div>
          </>
        ) : (
          <>
            <div className="viewer-pane" style={{ position: "absolute", inset: 0 }}>
              <canvas ref={origCanvas} style={mode === "protected" ? { visibility: "hidden" } : undefined} />
              {mode === "original" && (
                <span className="pane-label">Original</span>
              )}
            </div>
            <div className="clip-pane" style={{ clipPath: mode === "slider" ? `inset(0 0 0 ${dividerPct}%)` : (mode === "protected" ? "inset(0)" : "inset(0 0 0 100%)") }}>
              <canvas ref={clipCanvas} style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} />
            </div>
            {mode === "slider" && (
              <div
                className="compare-slider"
                ref={dividerRef}
                style={{ left: `${dividerPct}%` }}
                role="slider"
                aria-label="Comparison divider"
                aria-valuenow={Math.round(dividerPct)}
                aria-valuemin={1}
                aria-valuemax={99}
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "ArrowLeft") setDividerPct((p) => Math.max(1, p - 2));
                  if (e.key === "ArrowRight") setDividerPct((p) => Math.min(99, p + 2));
                }}
              >
                <div className="grip" />
              </div>
            )}
            {mode === "protected" && (
              <span className="pane-label" style={{ zIndex: 7 }}>
                Protected
              </span>
            )}
            {mode !== "original" && mode !== "protected" && deltaReadout && (
              <div className="delta-readout">{deltaReadout}</div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

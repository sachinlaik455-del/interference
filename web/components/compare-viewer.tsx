"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface Props {
  originalUrl: string;
  protectedUrl: string;
  width: number;
  height: number;
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Image failed to load"));
    img.src = url;
  });
}

/** Synchronized zoom/pan comparison viewer with slider + delta readout. */
export function CompareViewer({ originalUrl, protectedUrl, width, height }: Props) {
  const [mode, setMode] = useState<"slider" | "split" | "original" | "protected">("slider");
  const origImg = useRef<HTMLImageElement | null>(null);
  const protImg = useRef<HTMLImageElement | null>(null);
  const origCanvas = useRef<HTMLCanvasElement>(null);
  const protCanvas = useRef<HTMLCanvasElement>(null);
  const clipCanvas = useRef<HTMLCanvasElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const dividerRef = useRef<HTMLDivElement>(null);
  const scaleRef = useRef(1);
  const offsetRef = useRef({ x: width / 2, y: height / 2 });
  const diffSampler = useRef<{ a: ImageData; b: ImageData } | null>(null);
  const [dividerPct, setDividerPct] = useState(50);
  const [ready, setReady] = useState(false);
  const [deltaReadout, setDeltaReadout] = useState<string | null>(null);
  const [zoomLabel, setZoomLabel] = useState("100%");

  const redraw = useCallback(() => {
    const stage = stageRef.current;
    if (!stage || !origImg.current || !protImg.current) return;
    const scale = scaleRef.current;
    const dpr = window.devicePixelRatio || 1;
    const draw = (canvas: HTMLCanvasElement | null, img: HTMLImageElement, pane: HTMLElement | null) => {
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
      draw(origCanvas.current, origImg.current, panes[0]);
      draw(protCanvas.current, protImg.current, panes[1]);
    } else {
      draw(origCanvas.current, origImg.current, stage);
      draw(clipCanvas.current, protImg.current, clipCanvas.current);
    }
  }, [mode, width, height]);

  const fit = useCallback(() => {
    const stage = stageRef.current;
    if (!stage) return;
    const paneW = mode === "split" ? stage.clientWidth / 2 : stage.clientWidth;
    const s = Math.min(paneW / width, stage.clientHeight / height);
    scaleRef.current = s;
    offsetRef.current = { x: width / 2, y: height / 2 };
    setZoomLabel(`${Math.round(s * 100)}%`);
    redraw();
  }, [mode, width, height, redraw]);

  const setZoom = useCallback(
    (target: number, focus?: { x: number; y: number }) => {
      const stage = stageRef.current;
      if (!stage) return;
      const paneW = mode === "split" ? stage.clientWidth / 2 : stage.clientWidth;
      const old = scaleRef.current;
      const next = Math.min(Math.max(target, 0.05), 16);
      const off = offsetRef.current;
      const fx = focus?.x ?? off.x;
      const fy = focus?.y ?? off.y;
      offsetRef.current = {
        x: fx + (off.x - fx) * (old / next),
        y: fy + (off.y - fy) * (old / next),
      };
      scaleRef.current = next;
      setZoomLabel(`${Math.round(next * 100)}%`);
      redraw();
    },
    [mode, redraw],
  );

  useEffect(() => {
    let alive = true;
    setReady(false);
    Promise.all([loadImage(originalUrl), loadImage(protectedUrl)])
      .then(([a, b]) => {
        if (!alive) return;
        origImg.current = a;
        protImg.current = b;
        const ca = document.createElement("canvas");
        ca.width = a.naturalWidth; ca.height = a.naturalHeight;
        ca.getContext("2d")?.drawImage(a, 0, 0);
        const cb = document.createElement("canvas");
        cb.width = b.naturalWidth; cb.height = b.naturalHeight;
        cb.getContext("2d")?.drawImage(b, 0, 0);
        const caCtx = ca.getContext("2d", { willReadFrequently: true });
        const cbCtx = cb.getContext("2d", { willReadFrequently: true });
        if (caCtx && cbCtx) {
          try {
            diffSampler.current = {
              a: caCtx.getImageData(0, 0, ca.width, ca.height),
              b: cbCtx.getImageData(0, 0, cb.width, cb.height),
            };
          } catch {
            // Cross-origin canvas (presigned S3 URL): the delta loupe is
            // unavailable without a CORS policy on the storage endpoint.
            diffSampler.current = null;
          }
        }
        setReady(true);
      })
      .catch(() => alive && setReady(true));
    return () => { alive = false; };
  }, [originalUrl, protectedUrl]);

  useEffect(() => {
    if (ready) fit();
  }, [ready, mode, fit]);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !ready) return;
    const ro = new ResizeObserver(() => redraw());
    ro.observe(stage);
    return () => ro.disconnect();
  }, [ready, redraw]);

  // Pan + wheel zoom + delta loupe.
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || !ready) return;
    let dragging = false;
    let last = { x: 0, y: 0 };
    const toImage = (clientX: number, clientY: number) => {
      const rect = stage.getBoundingClientRect();
      const paneW = mode === "split" ? rect.width / 2 : rect.width;
      const px = mode === "split" ? clientX - rect.left - (clientX - rect.left > paneW ? paneW : 0) : clientX - rect.left;
      return {
        x: offsetRef.current.x + (px - paneW / 2) / scaleRef.current,
        y: offsetRef.current.y + (clientY - rect.top - rect.height / 2) / scaleRef.current,
      };
    };
    const onDown = (e: PointerEvent) => {
      if (dividerRef.current?.contains(e.target as Node)) return;
      dragging = true;
      last = { x: e.clientX, y: e.clientY };
    };
    const onMove = (e: PointerEvent) => {
      if (mode !== "split" && diffSampler.current) {
        try {
        const p = toImage(e.clientX, e.clientY);
        const { a, b } = diffSampler.current;
        const ix = Math.round(p.x), iy = Math.round(p.y);
        if (ix >= 0 && iy >= 0 && ix < a.width && iy < a.height) {
          const i = (iy * a.width + ix) * 4;
          const dr = Math.abs(a.data[i] - b.data[i]);
          const dg = Math.abs(a.data[i + 1] - b.data[i + 1]);
          const db = Math.abs(a.data[i + 2] - b.data[i + 2]);
          setDeltaReadout(`x${ix} y${iy}  Δr${dr} Δg${dg} Δb${db}  (of 255)`);
        } else setDeltaReadout(null);
        } catch {
          setDeltaReadout(null);
        }
      }
      if (!dragging) return;
      const dx = e.clientX - last.x, dy = e.clientY - last.y;
      last = { x: e.clientX, y: e.clientY };
      offsetRef.current = {
        x: offsetRef.current.x - dx / scaleRef.current,
        y: offsetRef.current.y - dy / scaleRef.current,
      };
      redraw();
    };
    const onUp = () => { dragging = false; };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = stage.getBoundingClientRect();
      const paneW = mode === "split" ? rect.width / 2 : rect.width;
      const px = mode === "split" ? e.clientX - rect.left - (e.clientX - rect.left > paneW ? paneW : 0) : e.clientX - rect.left;
      setZoom(
        scaleRef.current * (e.deltaY < 0 ? 1.2 : 1 / 1.2),
        {
          x: offsetRef.current.x + (px - paneW / 2) / scaleRef.current,
          y: offsetRef.current.y + (e.clientY - rect.top - rect.height / 2) / scaleRef.current,
        },
      );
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
  }, [ready, mode, redraw, setZoom]);

  // Divider drag.
  useEffect(() => {
    if (mode !== "slider") return;
    const stage = stageRef.current;
    if (!stage) return;
    let dragging = false;
    const onDown = (e: PointerEvent) => {
      if (dividerRef.current?.contains(e.target as Node)) { dragging = true; e.preventDefault(); }
    };
    const onMove = (e: PointerEvent) => {
      if (!dragging) return;
      const rect = stage.getBoundingClientRect();
      setDividerPct(Math.min(Math.max(((e.clientX - rect.left) / rect.width) * 100, 1), 99));
    };
    const onUp = () => { dragging = false; };
    stage.addEventListener("pointerdown", onDown);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      stage.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [mode]);

  return (
    <div className="viewer-shell">
      <div className="viewer-toolbar">
        <div className="seg" role="group" aria-label="View mode">
          {([["slider", "Slider"], ["split", "Side by side"], ["original", "Original"], ["protected", "Protected"]] as const).map(([m, label]) => (
            <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>{label}</button>
          ))}
        </div>
        <span style={{ flex: 1 }} />
        <span className="meta tabular">{zoomLabel} · {width}×{height}</span>
        <button className="btn btn-ghost btn-sm" onClick={() => {
          const stage = stageRef.current; if (!stage) return;
          const paneW = mode === "split" ? stage.clientWidth / 2 : stage.clientWidth;
          setZoom(Math.min(paneW / width, stage.clientHeight / height));
        }}>Fit</button>
        <button className="btn btn-ghost btn-sm" onClick={() => setZoom(1)}>100%</button>
        <button className="btn btn-ghost btn-sm" onClick={() => setZoom(scaleRef.current * 1.25)} aria-label="Zoom in">+</button>
        <button className="btn btn-ghost btn-sm" onClick={() => setZoom(scaleRef.current / 1.25)} aria-label="Zoom out">−</button>
      </div>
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
            <div style={{ position: "absolute", inset: 0 }}>
              <canvas ref={origCanvas} style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} />
            </div>
            <div className="clip-pane" style={{ clipPath: mode === "slider" ? `inset(0 0 0 ${dividerPct}%)` : mode === "protected" ? "inset(0)" : "inset(0 0 0 100%)" }}>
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
            {deltaReadout && <div className="delta-readout">{deltaReadout}</div>}
          </>
        )}
      </div>
    </div>
  );
}

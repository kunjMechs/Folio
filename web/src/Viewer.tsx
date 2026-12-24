import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

const PATHS: Record<string, string> = {
  arrow: "M2 6h8M7 3l3 3-3 3",
  minus: "M2.5 6h7",
  plus: "M2.5 6h7M6 2.5v7",
  check: "M2 6.5 4.5 9 10 3.5",
  flag: "M3 11V2h6L7.5 4.5 9 7H3",
  pencil: "m2 10 .5-2.5L8 2l2 2-5.5 5.5z",
  caret: "M3 4.5l3 3 3-3",
  x: "M3 3l6 6M9 3l-6 6",
  dots: "M2.5 6h.01M6 6h.01M9.5 6h.01",
  sun: "M4 6a2 2 0 1 0 4 0a2 2 0 1 0-4 0M6 1v1M6 10v1M1 6h1M10 6h1M2.5 2.5l.7.7M8.8 8.8l.7.7M9.5 2.5l-.7.7M3.2 8.8l-.7.7",
  moon: "M10 7.3A4.3 4.3 0 1 1 4.7 2a3.4 3.4 0 0 0 5.3 5.3z",
  dot: "M4 6a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
};
export function I({ n }: { n: string }) {
  return (
    <svg className="i" viewBox="0 0 12 12" aria-hidden="true">
      <path d={PATHS[n]} />
    </svg>
  );
}

const W = 1200;
const same = (p: number[], q: number[]) =>
  p.every((v, i) => Math.abs(v - q[i]) < 1e-6);
const place = (r: number[]) => ({
  left: r[0] * 100 + "%",
  top: r[1] * 100 + "%",
  width: (r[2] - r[0]) * 100 + "%",
  height: (r[3] - r[1]) * 100 + "%",
});

export const Viewer = forwardRef(function Viewer(
  {
    a,
    b,
    solo,
    view,
    diff,
    marks,
    sel,
    onPick,
    onMenu,
    marking,
    onRegion,
    onZoom,
    onCursor,
    children,
  }: any,
  ref,
) {
  const base = view === "a" ? a : b || a;
  const H = Math.round((W * base.h) / base.w);
  const stage = useRef<HTMLElement>(null),
    vp = useRef<HTMLDivElement>(null),
    drag = useRef<number[] | null>(null),
    start = useRef<number[] | null>(null),
    atFit = useRef(true);
  const [[vw, vh], setSize] = useState([0, 0]);
  const [t, setT] = useState({ x: 0, y: 0, k: 1 });
  const [glide, setGlide] = useState(false);
  const [region, setRegion] = useState<number[]>([]);
  const fitK = vw ? Math.min(vw / W, vh / H) * 0.94 : 1;
  const fitted = () => ({
    k: fitK,
    x: (vw - W * fitK) / 2,
    y: (vh - H * fitK) / 2,
  });
  // Event listeners and the imperative handle read the latest geometry from here.
  const live = useRef<any>(null);
  live.current = { fitK, vw, vh, H, marks, view, fitted };

  useEffect(() => {
    const obs = new ResizeObserver(([r]) =>
      setSize([r.contentRect.width, r.contentRect.height]),
    );
    obs.observe(vp.current!);
    return () => obs.disconnect();
  }, []);
  useLayoutEffect(() => {
    if (atFit.current && vw) setT(fitted());
  }, [vw, vh, H]);
  useEffect(() => {
    atFit.current = true;
    setGlide(false);
    if (vw) setT(fitted());
    start.current = null;
    setRegion([]);
  }, [a?.id, b?.id]);
  useEffect(() => {
    start.current = null;
    setRegion([]);
  }, [marking]);
  useEffect(() => onZoom(Math.round((t.k / fitK) * 100)), [t.k, fitK]);

  const fingers = useRef(new Map<number, number[]>());
  // The pointer may already be gone when capture is requested. Panning goes on without it.
  const hold = (el: Element, id: number) => {
    try {
      el.setPointerCapture(id);
    } catch {}
  };
  function lift(e: React.PointerEvent) {
    const p = fingers.current;
    p.delete(e.pointerId);
    // The finger that stays down carries on as a drag.
    const [rest] = [...p.values()];
    drag.current = rest ? [rest[0], rest[1], 1] : null;
  }
  function zoomAt(f: number, px: number, py: number, smooth = false) {
    atFit.current = false;
    setGlide(smooth);
    setT((t) => {
      const fk = live.current.fitK;
      const k = Math.min(fk * 16, Math.max(fk * 0.5, t.k * f));
      return {
        k,
        x: px - ((px - t.x) * k) / t.k,
        y: py - ((py - t.y) * k) / t.k,
      };
    });
  }
  function reveal(key: string, zoom = false) {
    const { marks, view, fitK, vw, vh, H } = live.current;
    const m = marks.find((m: any) => m.key === key);
    const box =
      m && (view === "a" ? m.a : view === "b" ? m.b : m.a || m.b || null);
    if (!box || !vw) return;
    setGlide(true);
    setT((t) => {
      const k = zoom ? Math.max(t.k, fitK * 2.5) : t.k;
      const l = t.x + box[0] * W * k,
        top = t.y + box[1] * H * k,
        r = t.x + box[2] * W * k,
        bot = t.y + box[3] * H * k,
        m = 24;
      if (!zoom && l >= m && top >= m && r <= vw - m && bot <= vh - m) return t;
      atFit.current = false;
      return {
        k,
        x: vw / 2 - ((box[0] + box[2]) / 2) * W * k,
        y: vh / 2 - ((box[1] + box[3]) / 2) * H * k,
      };
    });
  }
  useImperativeHandle(ref, () => ({
    zoom: (f: number) =>
      zoomAt(f, live.current.vw / 2, live.current.vh / 2, true),
    fit: () => {
      atFit.current = true;
      setGlide(true);
      setT(live.current.fitted());
    },
    reveal: (key: string, zoom?: boolean) => {
      reveal(key, zoom);
      if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      // A ring closes on the box as the zoom settles, so the eye lands on it.
      for (const el of stage.current!.querySelectorAll(".pin.sel"))
        el.animate(
          [
            {
              boxShadow: "0 0 0 calc(22px*var(--inv)) rgb(11 92 173 / 0)",
            },
            {
              boxShadow: "0 0 0 calc(12px*var(--inv)) rgb(11 92 173 / .4)",
              offset: 0.4,
            },
            { boxShadow: "0 0 0 0 rgb(11 92 173 / .4)" },
          ],
          { delay: 120, duration: 480 },
        );
    },
  }));
  useEffect(() => {
    if (sel) reveal(sel);
  }, [sel, view]);
  useEffect(() => {
    const el = stage.current!;
    const wheel = (e: WheelEvent) => {
      const v = (e.target as HTMLElement).closest(".vp");
      if (!v) return;
      e.preventDefault();
      const r = v.getBoundingClientRect();
      zoomAt(
        Math.exp(-e.deltaY * 0.0015),
        e.clientX - r.left,
        e.clientY - r.top,
      );
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, []);

  // Compare reports how B maps onto A. Draw A in B's frame with the inverse, so
  // shifted, turned or resized scans coincide and A's pins follow A's ink.
  let frameA: string | undefined;
  if (view === "overlay" && diff) {
    const m = diff.transform || [
        [1, 0],
        [0, 1],
      ],
      [ox, oy] = diff.offset || [0, 0];
    const det = m[0][0] * m[1][1] - m[1][0] * m[0][1] || 1;
    const ia = m[1][1] / det,
      ic = -m[0][1] / det,
      ib = -m[1][0] / det,
      id = m[0][0] / det,
      e = -ox * W,
      f = -oy * H;
    frameA = `matrix(${ia},${ib},${ic},${id},${-(ia * e + ic * f)},${-(ib * e + id * f)})`;
  }

  function tiles(s: any, Hs: number) {
    const px = W * t.k * Math.min(2, window.devicePixelRatio || 1);
    if (px <= 1700 || !vw) return null;
    const z = Math.min(6, Math.ceil(Math.log2(px / 768))),
      n = 2 ** z,
      out = [];
    // One spare tile each way covers A's shifted frame in the overlay.
    for (
      let i = Math.max(0, Math.floor((-t.x / (W * t.k)) * n) - 1);
      i < Math.min(n, Math.ceil(((vw - t.x) / (W * t.k)) * n) + 1);
      i++
    )
      for (
        let j = Math.max(0, Math.floor((-t.y / (Hs * t.k)) * n) - 1);
        j < Math.min(n, Math.ceil(((vh - t.y) / (Hs * t.k)) * n) + 1);
        j++
      )
        out.push(
          <img
            key={[s.id, z, i, j].join("-")}
            className="tile"
            style={{
              left: (i * 100) / n + "%",
              top: (j * 100) / n + "%",
              width: 100 / n + "%",
              height: 100 / n + "%",
            }}
            src={"/api/tiles/" + [s.id, z, i, j].join("/")}
            alt=""
          />,
        );
    return out;
  }
  function position(e: React.PointerEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const clamp = (n: number) => Math.max(0, Math.min(1, n));
    return [
      clamp((e.clientX - rect.x) / rect.width),
      clamp((e.clientY - rect.y) / rect.height),
    ];
  }
  function rectangle(e: React.PointerEvent<HTMLDivElement>) {
    const [x, y] = position(e),
      [l, top] = start.current!;
    return [Math.min(x, l), Math.min(y, top), Math.max(x, l), Math.max(y, top)];
  }
  function pins(side: "a" | "b") {
    return marks.map((m: any) => {
      const r = m[side];
      if (!r || (view === "overlay" && side === "a" && m.b && same(r, m.b)))
        return null;
      return (
        <button
          key={side + m.key}
          className={
            "pin" + (m.review ? " review" : "") + (sel === m.key ? " sel" : "")
          }
          tabIndex={-1}
          title={m.label}
          aria-label={
            "Locate " + m.label + (solo ? "" : " on " + side.toUpperCase())
          }
          style={place(r)}
          onClick={() => onPick(m.key)}
          onContextMenu={(e) => onMenu(e, m.key)}
        >
          <span className="tag">
            {m.tag}
            {m.review && <span aria-hidden="true"> ?</span>}
          </span>
          <i className="h tl" />
          <i className="h tr" />
          <i className="h bl" />
          <i className="h br" />
        </button>
      );
    });
  }
  function ink(s: any, side: "a" | "b", Hs: number) {
    return (
      <div className={"ink " + side} key={side}>
        <img
          src={"/api/image/" + s.id + "?width=1600"}
          alt={"Revision " + side.toUpperCase() + " drawing"}
          draggable={false}
        />
        {tiles(s, Hs)}
      </div>
    );
  }
  function pane(sides: ("a" | "b")[], index: number) {
    const sheet = sides.length > 1 ? base : sides[0] === "a" ? a : b;
    const Hs = Math.round((W * sheet.h) / sheet.w);
    const last = sides[sides.length - 1];
    // Sheets of different proportions stay centred against each other in split view.
    const dy = ((H - Hs) / 2) * t.k;
    return (
      <div className="pane" key={index}>
        <div className="plab">
          {sides.length > 1 ? (
            <>
              <b>Overlay</b> · <i className="sw a" /> A only ·{" "}
              <i className="sw b" /> B only · <i className="sw" /> unchanged
            </>
          ) : (
            <>
              {!solo && (
                <>
                  <b>{sides[0].toUpperCase()}</b> ·{" "}
                </>
              )}
              {sheet.source_name} · page {sheet.page + 1}
            </>
          )}
        </div>
        <div
          className={"vp" + (marking ? " marking" : "")}
          ref={index ? undefined : vp}
          onContextMenu={(e) => onMenu(e, null)}
          onPointerDown={(e) => {
            // On macOS a Ctrl-click opens the menu, so it must not start a drag.
            if (marking || e.button !== 0 || e.ctrlKey) return;
            const p = fingers.current;
            p.set(e.pointerId, [e.clientX, e.clientY]);
            drag.current = p.size === 1 ? [e.clientX, e.clientY, 0] : null;
            // Two fingers pinch. Keep both even when one slides off the pane.
            if (p.size === 2)
              for (const id of p.keys()) hold(e.currentTarget, id);
          }}
          onPointerMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect(),
              x = (e.clientX - r.left - t.x) / t.k / W,
              y = (e.clientY - r.top - t.y - dy) / t.k / Hs;
            onCursor(
              x < 0 || x > 1 || y < 0 || y > 1
                ? "off sheet"
                : "x " + x.toFixed(3) + "  y " + y.toFixed(3),
            );
            const p = fingers.current;
            if (p.size === 2 && p.has(e.pointerId)) {
              const span = () => {
                const [[ax, ay], [bx, by]] = [...p.values()];
                return [
                  Math.hypot(ax - bx, ay - by) || 1,
                  (ax + bx) / 2,
                  (ay + by) / 2,
                ];
              };
              const [d0, x0, y0] = span();
              p.set(e.pointerId, [e.clientX, e.clientY]);
              const [d1, x1, y1] = span();
              zoomAt(d1 / d0, x0 - r.left, y0 - r.top);
              setT((t) => ({ ...t, x: t.x + x1 - x0, y: t.y + y1 - y0 }));
              return;
            }
            if (!drag.current) return;
            const [px, py, moving] = drag.current;
            // A drag may start on a box. Capture only once it moves, so a plain click still selects.
            if (!moving) {
              if (Math.hypot(e.clientX - px, e.clientY - py) < 4) return;
              hold(e.currentTarget, e.pointerId);
            }
            drag.current = [e.clientX, e.clientY, 1];
            atFit.current = false;
            setGlide(false);
            setT((t) => ({
              ...t,
              x: t.x + e.clientX - px,
              y: t.y + e.clientY - py,
            }));
          }}
          onPointerUp={lift}
          onPointerCancel={lift}
          onLostPointerCapture={lift}
        >
          <div
            className={"world" + (glide ? " glide" : "")}
            style={
              {
                width: W,
                height: Hs,
                transform: `translate(${t.x}px,${t.y + dy}px) scale(${t.k})`,
                "--inv": 1 / t.k,
              } as any
            }
          >
            <div className="sheet">
              {sides.map((side) =>
                side === "a" && frameA ? (
                  <div className="frame" key="fa" style={{ transform: frameA }}>
                    {ink(a, "a", Hs)}
                  </div>
                ) : (
                  ink(side === "a" ? a : b, side, Hs)
                ),
              )}
            </div>
            {!marking &&
              sides.map((side) =>
                side === "a" && frameA ? (
                  <div className="frame" key="pa" style={{ transform: frameA }}>
                    {pins("a")}
                  </div>
                ) : (
                  pins(side)
                ),
              )}
            {marking && last === (b ? "b" : "a") && (
              <div
                className="region-pick"
                onPointerDown={(e) => {
                  if (!e.isPrimary || e.button !== 0 || e.ctrlKey) return;
                  e.currentTarget.setPointerCapture(e.pointerId);
                  start.current = position(e);
                }}
                onPointerMove={(e) => {
                  if (e.isPrimary && start.current) setRegion(rectangle(e));
                }}
                onPointerCancel={() => {
                  start.current = null;
                  setRegion([]);
                }}
                onPointerUp={(e) => {
                  if (!e.isPrimary || !start.current) return;
                  const box = rectangle(e);
                  start.current = null;
                  setRegion([]);
                  if (
                    (box[2] - box[0]) * W * t.k >= 4 &&
                    (box[3] - box[1]) * Hs * t.k >= 4
                  )
                    onRegion(box);
                }}
              >
                {region.length === 4 && <span style={place(region)} />}
              </div>
            )}
          </div>
        </div>
      </div>
    );
  }
  return (
    <section
      className="stage"
      data-view={view}
      ref={stage}
      aria-label="Drawing"
    >
      {view === "split"
        ? [pane(["a"], 0), pane(["b"], 1)]
        : [pane(view === "overlay" ? ["a", "b"] : [view], 0)]}
      {children}
    </section>
  );
});

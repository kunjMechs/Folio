import { useEffect, useState, useRef } from "react";
import { Minus, Plus, Scan, Eye, EyeOff } from "lucide-react";
export function Viewer({
  a,
  b,
  mode,
  offset = [0, 0],
  marks,
  selected,
  onPick,
}: any) {
  const el = useRef<HTMLDivElement>(null),
    drag = useRef<any>(null);
  const [[W, H], size] = useState([800, 600]),
    [[z, u, v], move] = useState([1, 0, 0]),
    [visible, show] = useState(true);
  useEffect(() => {
    const obs = new ResizeObserver(([r]) =>
      size([r.contentRect.width, r.contentRect.height]),
    );
    obs.observe(el.current!);
    return () => obs.disconnect();
  }, []);
  const split = mode === "Split",
    wide = split ? W / 2 : W;
  useEffect(() => move([1, 0, 0]), [a?.id, b?.id, mode]);
  useEffect(() => {
    if (!selected) return;
    const box = selected.b || selected.a;
    if (box) {
      move([1.8, 0.5 - (box[0] + box[2]) / 2, 0.5 - (box[1] + box[3]) / 2]);
      show(true);
    }
  }, [selected]);
  function zoom(k: number) {
    move([Math.min(16, Math.max(0.5, z * k)), u, v]);
  }
  function pane(s: any, key: string) {
    if (!s) return null;
    const w = Math.max(40, Math.min(wide - 68, ((H - 115) * s.w) / s.h)) * z,
      h = (w * s.h) / s.w;
    const x = (wide - w) / 2 + u * w,
      y = (H - h) / 2 + v * h - 12;
    const level = Math.min(
        6,
        Math.ceil(Math.log2(Math.max(1, (Math.max(w, h) * 1.4) / 768))),
      ),
      n = 2 ** level;
    const tiles = [];
    for (
      let i = Math.max(0, Math.floor((-x / w) * n));
      i < Math.min(n, Math.ceil(((wide - x) / w) * n));
      i++
    )
      for (
        let j = Math.max(0, Math.floor((-y / h) * n));
        j < Math.min(n, Math.ceil(((H - y) / h) * n));
        j++
      )
        tiles.push(
          <img
            key={level + "-" + i + "-" + j}
            style={{
              left: (i * 100) / n + "%",
              top: (j * 100) / n + "%",
              width: 100 / n + "%",
              height: 100 / n + "%",
            }}
            src={"/api/tiles/" + [s.id, level, i, j].join("/")}
            alt=""
          />,
        );
    return (
      <div
        className="pane"
        key={key}
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest("button")) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = [e.clientX, e.clientY, u, v];
        }}
        onPointerMove={(e) => {
          if (!drag.current) return;
          const [l, t, dx, dy] = drag.current;
          const clamp = (n: number) => Math.max(-0.5, Math.min(0.5, n));
          move([
            z,
            clamp(dx + (e.clientX - l) / w),
            clamp(dy + (e.clientY - t) / h),
          ]);
        }}
        onLostPointerCapture={() => (drag.current = null)}
        onWheel={(e) => zoom(Math.exp(-e.deltaY * 0.002))}
      >
        <div className="paper" style={{ width: w, height: h, left: x, top: y }}>
          <img
            src={"/api/image/" + s.id + "?width=1200"}
            alt={"Drawing " + key}
          />
          {tiles}
          {mode === "Overlay" && a && (
            <img
              style={{
                transform:
                  "translate(" +
                  offset[0] * 100 +
                  "%," +
                  offset[1] * 100 +
                  "%)",
                opacity: 0.38,
                mixBlendMode: "multiply",
              }}
              src={"/api/image/" + a.id}
              alt="Earlier revision"
            />
          )}
          {visible &&
            marks.map((m: any, i: number) => {
              const r =
                m[key] ||
                (mode === "Overlay" && m.a
                  ? m.a.map((n: number, i: number) => n + offset[i % 2])
                  : null);
              if (!r) return null;
              return (
                <button
                  key={i}
                  className={
                    "mark " + (selected === m ? "chosen " : "") + (m.type || "")
                  }
                  title={m.label}
                  aria-label={"Locate " + m.label}
                  onClick={() => onPick(m)}
                  style={{
                    left: r[0] * 100 + "%",
                    top: r[1] * 100 + "%",
                    width: (r[2] - r[0]) * 100 + "%",
                    height: (r[3] - r[1]) * 100 + "%",
                  }}
                >
                  {m.type && <b>{i + 1}</b>}
                </button>
              );
            })}
        </div>
        {split && <span className="tag">Revision {key.toUpperCase()}</span>}
      </div>
    );
  }
  return (
    <div className="stage" ref={el}>
      {(split || mode === "A") && pane(a, "a")}
      {mode !== "A" && pane(b, "b")}
      <div className="zoom">
        <button aria-label="Zoom out" onClick={() => zoom(0.8)}>
          <Minus />
        </button>
        <span>{Math.round(100 * z)}%</span>
        <button aria-label="Zoom in" onClick={() => zoom(1.25)}>
          <Plus />
        </button>
        <button title="Fit drawing" onClick={() => move([1, 0, 0])}>
          <Scan />
        </button>
        <button title="Toggle highlights" onClick={() => show(!visible)}>
          {visible ? <Eye /> : <EyeOff />}
        </button>
      </div>
    </div>
  );
}

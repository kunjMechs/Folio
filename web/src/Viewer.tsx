import { useEffect, useState, useRef } from "react";
import { Minus, Plus, Scan, Sun, Moon, Blend, Eye, EyeOff } from "lucide-react";
export function Viewer({
  a,
  b,
  mode,
  offset = [0, 0],
  marks,
  indices,
  blue,
  setBlue,
  selected,
  onPick,
  marking,
  onRegion,
}: any) {
  const [opacity, setOpacity] = useState(34);
  const [adjusting, setAdjusting] = useState(false);
  const [region, setRegion] = useState<number[]>([]);
  const start = useRef<number[] | null>(null);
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
      [l, t] = start.current!;
    return [Math.min(x, l), Math.min(y, t), Math.max(x, l), Math.max(y, t)];
  }
  useEffect(() => {
    start.current = null;
    setRegion([]);
  }, [marking, a?.id, b?.id]);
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
    stack = split && W < 580 && H > W * 0.92,
    wide = split && !stack ? W / 2 : W,
    height = stack ? H / 2 : H;
  useEffect(() => {
    move([1, 0, 0]);
    setAdjusting(false);
  }, [a?.id, b?.id, mode]);
  useEffect(() => setOpacity(34), [a?.id, b?.id]);
  useEffect(() => {
    if (!selected) {
      move([1, 0, 0]);
      return;
    }
    const box =
      mode === "A"
        ? selected.a
        : selected.b ||
          (mode === "Overlay"
            ? selected.a?.map((v: number, i: number) => v + offset[i % 2])
            : selected.a);
    if (box) {
      move([1.8, 0.5 - (box[0] + box[2]) / 2, 0.5 - (box[1] + box[3]) / 2]);
      show(true);
    }
  }, [selected, mode]);
  function zoom(k: number) {
    move([Math.min(16, Math.max(0.5, z * k)), u, v]);
  }
  function pane(s: any, key: string) {
    if (!s) return null;
    const compact = W < 580 || split;
    const shift = stack ? 4 : compact ? 16 : 10;
    const w =
        Math.max(
          40,
          Math.min(
            wide - (wide < 560 ? 22 : 58),
            ((height - (stack ? 54 : compact ? 62 : 116)) * s.w) / s.h,
          ),
        ) * z,
      h = (w * s.h) / s.w;
    const x = (wide - w) / 2 + u * w,
      y = (height - h) / 2 + v * h - shift;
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
        j < Math.min(n, Math.ceil(((height - y) / h) * n));
        j++
      )
        tiles.push(
          <img
            key={s.id + "-" + level + "-" + i + "-" + j}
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
          if (
            marking ||
            !e.isPrimary ||
            e.button !== 0 ||
            (e.target as HTMLElement).closest("button")
          )
            return;
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = [e.clientX, e.clientY, u, v];
        }}
        onPointerMove={(e) => {
          if (!e.isPrimary || !drag.current) return;
          const [l, t, dx, dy] = drag.current;
          const clamp = (n: number) => Math.max(-0.5, Math.min(0.5, n));
          move([
            z,
            clamp(dx + (e.clientX - l) / w),
            clamp(dy + (e.clientY - t) / h),
          ]);
        }}
        onLostPointerCapture={() => (drag.current = null)}
        onWheel={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const next = Math.min(
            16,
            Math.max(0.5, z * Math.exp(-e.deltaY * 0.002)),
          );
          const limit = (value: number) => Math.max(-0.5, Math.min(0.5, value));
          // Preserve the source point under the cursor while scaling about the center.
          move([
            next,
            limit(
              u + ((e.clientX - rect.left - wide / 2) / w) * (z / next - 1),
            ),
            limit(
              v +
                ((e.clientY - rect.top - height / 2 + shift) / h) *
                  (z / next - 1),
            ),
          ]);
        }}
      >
        <div
          className={"paper" + (w < 540 ? " dense" : "")}
          style={{ width: w, height: h, left: x, top: y }}
        >
          <div className="print">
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
                  opacity: opacity / 100,
                  mixBlendMode: "multiply",
                }}
                src={"/api/image/" + a.id}
                alt="Earlier revision"
              />
            )}
          </div>
          {marking && (
            <div
              className="region-pick"
              onPointerDown={(e) => {
                if (!e.isPrimary || e.button !== 0) return;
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
                if ((box[2] - box[0]) * w >= 4 && (box[3] - box[1]) * h >= 4)
                  onRegion(box);
              }}
            >
              {region.length === 4 && (
                <span
                  style={{
                    left: region[0] * 100 + "%",
                    top: region[1] * 100 + "%",
                    width: (region[2] - region[0]) * 100 + "%",
                    height: (region[3] - region[1]) * 100 + "%",
                  }}
                />
              )}
            </div>
          )}
          {visible &&
            !marking &&
            marks.map((m: any) => {
              const i = indices.get(m);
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
                  aria-label={
                    "Locate " +
                    (m.type ? i + 1 + " · " : "") +
                    m.label +
                    " on " +
                    key.toUpperCase()
                  }
                  onClick={() => onPick(m)}
                  style={{
                    left: r[0] * 100 + "%",
                    top: r[1] * 100 + "%",
                    width: (r[2] - r[0]) * 100 + "%",
                    height: (r[3] - r[1]) * 100 + "%",
                  }}
                >
                  {m.type && (
                    <b className={m.field ? "fieldpin" : ""}>{i + 1}</b>
                  )}
                </button>
              );
            })}
        </div>
        {split && <span className="tag">Revision {key.toUpperCase()}</span>}
      </div>
    );
  }
  return (
    <div
      className={"stage" + (blue ? " blueprint" : "") + (stack ? " stack" : "")}
      ref={el}
    >
      {visible && !split && marks.some((m: any) => m.type) && (
        <div className="legend">
          {["Added", "Removed", "Moved", "Changed"]
            .filter((t) => marks.some((m: any) => m.type === t))
            .map((t) => (
              <span key={t} className={t}>
                <i />
                {t}
              </span>
            ))}
        </div>
      )}
      {mode === "Overlay" && (
        <div className={"opacity" + (adjusting ? " adjusting" : "")}>
          <button
            type="button"
            className="icon"
            title="Adjust overlay"
            aria-expanded={adjusting}
            onClick={() => setAdjusting(!adjusting)}
          >
            <Blend />
          </button>
          <label>
            A opacity{" "}
            <input
              type="range"
              aria-label="Revision A opacity"
              min="0"
              max="100"
              value={opacity}
              onChange={(e) => setOpacity(+e.target.value)}
            />
            <span>{opacity}%</span>
          </label>
        </div>
      )}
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
        <button
          aria-label="Fit drawing"
          title="Fit drawing"
          onClick={() => move([1, 0, 0])}
        >
          <Scan />
        </button>
        <button
          title="Toggle highlights"
          aria-pressed={visible}
          onClick={() => show(!visible)}
        >
          {visible ? <Eye /> : <EyeOff />}
        </button>
      </div>
      <button
        className="theme"
        title={blue ? "Paper view" : "Blueprint view"}
        aria-label={blue ? "Paper view" : "Blueprint view"}
        onClick={() => setBlue(!blue)}
      >
        {blue ? <Sun /> : <Moon />}
        <span>{blue ? "Paper" : "Blueprint"}</span>
      </button>
    </div>
  );
}

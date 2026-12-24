import { useEffect, useLayoutEffect, useRef, useState } from "react";

export type Item = {
  label: string;
  run: () => void;
  off?: boolean;
  hint?: string;
};

/** Pointer menu. Mount it with a new key for each opening. */
export function Menu({
  x,
  y,
  items,
  onClose,
}: {
  x: number;
  y: number;
  items: Item[];
  onClose: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const opener = useRef(document.activeElement as HTMLElement | null);
  const [at, setAt] = useState([x, y]);
  useLayoutEffect(() => {
    // Keep the whole menu inside the window.
    // Layout size, because the opening scale shrinks the bounding rectangle.
    const { offsetWidth: w, offsetHeight: h } = ref.current!;
    setAt([
      Math.max(4, Math.min(x, window.innerWidth - w - 4)),
      Math.max(4, Math.min(y, window.innerHeight - h - 4)),
    ]);
    ref.current!.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    const away = (e: Event) => {
      if (!ref.current?.contains(e.target as Node)) onClose();
    };
    window.addEventListener("pointerdown", away, true);
    window.addEventListener("wheel", away, true);
    window.addEventListener("resize", onClose);
    return () => {
      window.removeEventListener("pointerdown", away, true);
      window.removeEventListener("wheel", away, true);
      window.removeEventListener("resize", onClose);
    };
  }, []);
  const close = () => {
    opener.current?.focus({ preventScroll: true });
    onClose();
  };
  return (
    <div
      ref={ref}
      className="menu"
      role="menu"
      aria-label="Actions"
      tabIndex={-1}
      style={{
        left: at[0],
        top: at[1],
        transformOrigin: `${x - at[0]}px ${y - at[1]}px`,
      }}
      onContextMenu={(e) => e.preventDefault()}
      onKeyDown={(e) => {
        // The page shortcuts stay quiet while the menu is open.
        e.stopPropagation();
        if (e.key === "Escape" || e.key === "Tab") {
          e.preventDefault();
          return close();
        }
        const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
        if (!step) return;
        e.preventDefault();
        const list = Array.from(
          ref.current!.querySelectorAll<HTMLElement>("button:enabled"),
        );
        const i = list.indexOf(document.activeElement as HTMLElement);
        list
          .at(i < 0 ? (step > 0 ? 0 : -1) : (i + step) % list.length)
          ?.focus();
      }}
    >
      {items.map((it) => (
        <button
          key={it.label}
          type="button"
          role="menuitem"
          disabled={it.off}
          onClick={() => {
            close();
            it.run();
          }}
        >
          {it.label}
          {it.hint && <kbd aria-hidden="true">{it.hint}</kbd>}
        </button>
      ))}
    </div>
  );
}

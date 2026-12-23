import React, { useState, useEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  FolderOpen,
  ChevronDown,
  ChevronLeft,
  Maximize,
  Minimize,
  Search,
  History,
  TableProperties,
  FileSearch,
  GitCompare,
  ArrowUp,
  ArrowDown,
  FileUp,
  CircleCheck,
  Sparkles,
  Upload,
  Download,
  ArrowRight,
  ChevronRight,
  Box,
  Columns2,
  ScanLine,
  Check,
  Move,
  Plus,
  Minus,
  X,
  Pencil,
  FileText,
  RefreshCw,
  AlertCircle,
} from "lucide-react";
import "@fontsource-variable/inter/index.css";
import "./style.css";
import { Viewer } from "./Viewer";
const cap = (x: string) => x.charAt(0).toUpperCase() + x.slice(1);
async function api(path: string, opt?: RequestInit) {
  let r = await fetch("/api/" + path, opt);
  if (!r.ok) {
    const error = await r.json().catch(() => ({}));
    throw Error(
      Array.isArray(error.detail)
        ? error.detail.map((v: any) => v.loc.at(-1) + " · " + v.msg).join(" / ")
        : error.detail || r.statusText,
    );
  }
  return r.json();
}
const sheetName = (s: any) =>
  s?.records.find((r: any) => r.fields.sheet)?.fields.sheet;
const blank = { sheets: [], revisions: [], history: [] };
function RevisionInput({ second = false }: { second?: boolean }) {
  const [files, setFiles] = useState<File[]>([]);
  const label = second ? "Second revision (optional)" : "First revision";
  return (
    <div className="upload">
      <label>
        {label}
        <span>
          <FileUp />
          <strong>
            {files.length
              ? files.map((f) => f.name).join(", ")
              : "Drop files or browse"}
          </strong>
          {files.length > 0 && (
            <small>{files.length} selected · Choose again to replace</small>
          )}
          <input
            type="file"
            name={second ? "second" : "first"}
            aria-label={label}
            required={!second}
            accept=".pdf,.jpg,.jpeg,.png"
            multiple
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
          />
        </span>
      </label>
      {files.length > 0 && (
        <button
          type="button"
          onClick={(e) => {
            e.preventDefault();
            const field =
              e.currentTarget.parentElement!.querySelector("input")!;
            field.value = "";
            setFiles([]);
          }}
        >
          Clear files
        </button>
      )}
    </div>
  );
}
function Detail({ box, sheet, large = false }: any) {
  const [l, t, r, b] = box;
  const x = (l + r) / 2,
    y = (t + b) / 2;
  const width =
    100 /
    Math.max(
      0.03,
      (r - l) * (large ? 1.16 : 1.65),
      (((b - t) * sheet.h) / sheet.w) * (large ? 2.75 : 2),
    );
  return (
    <span className="thumb">
      <img
        loading={large ? "eager" : "lazy"}
        alt=""
        src={"/api/image/" + sheet.id + (large ? "?width=2000" : "?width=1200")}
        style={{
          width: width + "%",
          transform: "translate(" + -100 * x + "%," + -100 * y + "%)",
        }}
      />
    </span>
  );
}
// Show both revisions at the same site for geometry. Record boxes follow their own text.
function Evidence({ m, a, b, offset = [0, 0], onReview }: any) {
  const translated = (box: number[], direction: number) =>
    box.map((v, i) => v + direction * offset[i % 2]);
  const original = m.a || translated(m.b, -1);
  const revised = m.b || translated(m.a, 1);
  const second = translated(revised, -1);
  const bounds = original.map((v: number, i: number) =>
    i < 2 ? Math.min(v, second[i]) : Math.max(v, second[i]),
  );
  const cols = m.field ? [m.a, m.b] : [bounds, translated(bounds, 1)];
  return (
    <div
      role="region"
      aria-label="Source comparison"
      className={"evidence" + (m.kind === "bom" ? " parts" : "")}
    >
      {[a, b].map((sheet, index) => (
        <div key={sheet.id}>
          <span>
            {index ? "B" : "A"} · Page {sheet.page + 1}
          </span>
          {cols[index] ? (
            <Detail box={cols[index]} sheet={sheet} large />
          ) : (
            <small>No matching record</small>
          )}
        </div>
      ))}
      {m.record && (
        <button onClick={() => onReview(m.record)}>
          <Pencil /> Review source
        </button>
      )}
    </div>
  );
}
function App() {
  const originRef = React.useRef<HTMLElement | null>(null);
  const rememberFocus = (e: React.FocusEvent) => {
    originRef.current = e.target as HTMLElement;
  };
  const [filter, setFilter] = useState("All changes");
  const [focus, setFocus] = useState(false);
  const [blue, setBlue] = useState(true);
  const [suggestion, setSuggestion] = useState<{
    id: number;
    text: string;
  } | null>(null);
  const [services, setServices] = useState<{
    ocr: boolean;
    vision_configured: boolean;
  } | null>(null);
  useEffect(() => {
    api("health")
      .then(setServices)
      .catch(() => setServices(null));
  }, []);
  const [marking, setMarking] = useState(false);
  const [cloudRows, setRows] = useState<Record<number, Record<string, string>>>(
    {},
  );
  const [reading, setReading] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});

  const [project, setProject] = useState(""),
    [list, setProjects] = useState<string[]>([]),
    [data, setData] = useState<any>(blank),
    [pair, setPair] = useState<number[]>([]),
    [num, setSheetIndex] = useState(0),
    [other, setOtherSheet] = useState(0),
    [mode, setMode] = useState("Overlay"),
    [tab, setTab] = useState("Changes"),
    [diff, setDiff] = useState<any>(null),
    [sel, setSelected] = useState<any>(),
    [modal, setModal] = useState(""),
    [err, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [editing, setEditing] = useState<any>(),
    [query, setQuery] = useState("");
  const fail = (e: any) => {
    setError(String(e.message));
    setBusy(false);
  };
  function open(p: string) {
    localStorage.project = p;
    setFocus(false);
    setFilter("All changes");
    setBlue(/^Fixture plate( [0-9]{8})?$/.test(p));
    setData(blank);
    setMode("Overlay");
    setTab("Changes");
    setQuery("");
    setProject(p);
    setPair([]);
    setOtherSheet(0);
    setSheetIndex(0);
    setSelected(null);
    setDiff(null);
    setModal("");
    setError("");
    setProjects((l) => [p, ...l.filter((x) => x !== p)]);
    load(p);
  }
  async function load(p: string) {
    try {
      const d = await api("projects/" + encodeURIComponent(p));
      if (localStorage.project === p) setData(d);
    } catch (e) {
      fail(e);
      if (localStorage.project === p)
        setData((previous: any) => ({ ...previous }));
    }
  }
  async function demo() {
    let p =
      "Fixture plate " + (list.length ? Date.now().toString().slice(-8) : "");
    p = p.trim();
    await api("demo/" + encodeURIComponent(p), { method: "POST" });
    open(p);
  }
  useEffect(() => {
    api("projects")
      .then((l) => {
        setProjects(l);
        if (!l.length) return demo();
        open(l.includes(localStorage.project) ? localStorage.project : l[0]);
      })
      .catch(fail);
  }, []);
  const { sheets, revisions, history } = data;
  const pending = sheets.filter((s: any) =>
    ["queued", "running"].includes(s.state),
  ).length;
  useEffect(() => {
    if (!pending) return;
    const id = setTimeout(() => load(project), 750);
    return () => clearTimeout(id);
  }, [data, project]);
  const left = pair[0] || revisions.at(-2)?.id,
    right = pair[1] || revisions.at(-1)?.id;
  const A = sheets.filter((s: any) => s.revision === left),
    C = sheets.filter((s: any) => s.revision === right);
  const a = A[num] || A[0],
    b =
      C.find((s: any) => s.id === other) ||
      C.find((s: any) => sheetName(a) && sheetName(s) === sheetName(a)) ||
      C[num] ||
      C[0];
  const current = mode === "A" ? a : b;
  const single = !a;
  const part = (s: any) =>
    s?.records.find((r: any) => r.fields.part)?.fields.part;
  const [confirmation, confirmPair] = useState("");
  const pairKey = [project, a?.id, b?.id, history.length].join(":");
  const verified = confirmation === pairKey;
  const uncertain = !!(
    a &&
    b &&
    (!part(a) ||
      part(a) !== part(b) ||
      !sheetName(a) ||
      sheetName(a) !== sheetName(b) ||
      [A, C].some(
        (group) =>
          group.filter((s: any) => sheetName(s) === sheetName(a)).length !== 1,
      ))
  );
  const blocked = uncertain && !verified;
  const ready = !blocked && a?.state === "done" && b?.state === "done";
  useEffect(() => {
    let active = true;
    setSelected(null);
    setFilter("All changes");
    setDiff(null);
    if (ready)
      api("compare/" + a.id + "/" + b.id + "?confirmed=" + verified)
        .then((d) => {
          if (active) setDiff(d);
        })
        .catch(fail);
    return () => {
      active = false;
    };
  }, [a?.id, b?.id, ready, history.length, verified]);
  const activeTab = single && tab === "Changes" ? "Fields" : tab;
  const records = current?.records || [];
  const marks = useMemo(() => {
    if (activeTab === "Changes")
      return [
        ...(diff?.regions || []).map((r: any) => ({
          ...r,
          label: r.type + " feature",
        })),
        ...(diff?.changes || []).map((r: any) => {
          const row = [...(b?.records || []), ...(a?.records || [])].find(
            (x) => x.id === r.source,
          );
          return {
            ...r,
            record: row,
            label:
              row?.fields.name ||
              ({ text: "Callout", qty: "Quantity" } as any)[r.field] ||
              cap(r.field),
          };
        }),
      ];
    return records
      .filter((r: any) =>
        activeTab === "BOM"
          ? r.kind === "bom"
          : activeTab === "Fields" && r.kind !== "bom",
      )
      .map((r: any) => ({
        r,
        label:
          r.fields.name ||
          (r.kind === "callout" ? "Callout" : cap(Object.keys(r.fields)[0])),
        [mode === "A" ? "a" : "b"]: r.box,
      }));
  }, [
    diff,
    activeTab,
    activeTab === "Changes" ? null : current,
    activeTab === "Changes" ? null : mode,
  ]);
  useEffect(() => setMarking(false), [current?.id, activeTab]);
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape" && !busy) {
        if (!modal && !marking) {
          if (focus) setFocus(false);
          else setSelected(null);
        }
        setModal("");
        setMarking(false);
        setError("");
      }
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [busy, modal, marking, focus]);
  function addRegion(box: number[]) {
    setMarking(false);
    const bom = activeTab === "BOM";
    const fields: Record<string, string> = bom
      ? { item: "", name: "", qty: "", material: "" }
      : { text: "" };
    setEditing({
      fields,
      kind: bom ? "bom" : "callout",
      sheet: current.id,
      box,
    });
    setDraft(fields);
    setSuggestion(null);
    setModal("add");
  }
  function review(record: any) {
    setDraft(record.fields);
    setEditing(record);
    setSuggestion(null);
    setModal("edit");
  }
  function pick(m: any) {
    setSelected(sel === m && !m.r ? null : m);
    if (m.r) {
      review(m.r);
    } else if (mode === "A" && !m.a) setMode("B");
    else if (mode === "B" && !m.b) setMode("A");
  }
  function tabs(t: string) {
    setSelected(null);
    setTab(t);
    setFilter("All changes");
    setQuery("");
  }
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    let f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      if (modal === "edit" || modal === "add") {
        const fields = Object.fromEntries(
          Object.keys(editing.fields).map((k) => [k, f.get(k)]),
        );
        localStorage.engineer = f.get("reviewer");
        await api(
          modal === "add"
            ? "sheets/" + editing.sheet + "/records"
            : "records/" + editing.id,
          {
            method: modal === "add" ? "POST" : "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              ...(modal === "add"
                ? { box: editing.box, kind: editing.kind }
                : { version: editing.version }),
              fields,
              reviewer: f.get("reviewer"),
              reason: f.get("reason"),
            }),
          },
        );
        await load(project);
        setModal("");
        setSelected(null);
      } else {
        let name = String(f.get("project")).trim();
        if (!name || name.includes("/"))
          throw Error("Enter a project name without slashes");
        const body = new FormData();
        for (const side of ["first", "second"]) {
          for (const file of f.getAll(side) as File[]) {
            if (!file.name) continue;
            if (!file.size)
              throw Error(
                "Empty file · " + file.name + ". Select a readable drawing.",
              );
            body.append(side === "first" ? "files" : "second", file);
          }
        }
        await api("projects/" + encodeURIComponent(name) + "/revisions", {
          method: "POST",
          body,
        });
        open(name);
        tabs("Changes");
        setMode("Overlay");
      }
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  }
  const number = (n: number) => String(n).padStart(2, "0");

  const group = single ? C : A;
  const indices = useMemo(
    () => new Map<any, number>(marks.map((m: any, i: number) => [m, i])),
    [marks],
  );
  const shown = marks.filter((m: any) =>
    activeTab === "Changes"
      ? filter === "All changes" ||
        (filter === "Records" ? !!m.field : !m.field)
      : JSON.stringify(m.r.fields)
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
  );
  const actualMode = single
    ? "B"
    : (blocked || diff?.aligned === false) && mode === "Overlay"
      ? "Split"
      : mode;
  const step = (by: number) => {
    if (!shown.length) return;
    const index = shown.indexOf(sel);
    const initial = by > 0 ? 0 : shown.length - 1;
    const next =
      shown[index < 0 ? initial : (index + by + shown.length) % shown.length];
    if (next !== sel) pick(next);
  };
  useEffect(() => {
    if (!modal) return;
    const origin = originRef.current;
    const form = document.querySelector<HTMLFormElement>("form")!;
    form.focus();
    const trap = (e: KeyboardEvent) => {
      if (e.key !== "Tab") return;
      const items = Array.from(
        form.querySelectorAll<HTMLElement>(
          "button:enabled, input:enabled, select:enabled,a[href]",
        ),
      );
      const i = items.indexOf(document.activeElement as HTMLElement);
      if (
        !items.length ||
        i === -1 ||
        (e.shiftKey ? i === 0 : i === items.length - 1)
      ) {
        e.preventDefault();
        (e.shiftKey ? items.at(-1) : items[0])?.focus();
      }
    };
    window.addEventListener("keydown", trap);
    return () => {
      window.removeEventListener("keydown", trap);
      origin?.focus({ preventScroll: true });
      setError("");
    };
  }, [modal]);
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (
        modal ||
        activeTab !== "Changes" ||
        e.altKey ||
        e.metaKey ||
        e.ctrlKey ||
        /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName)
      )
        return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        step(e.key === "ArrowDown" ? 1 : -1);
      }
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });
  useEffect(() => {
    if (sel)
      document
        .querySelector(".evidence, .row.selected:not(:has(+ .evidence))")
        ?.scrollIntoView({ block: "nearest" });
  }, [sel]);
  useEffect(() => {
    document.querySelector(".scroll")?.scrollTo(0, 0);
  }, [activeTab, pairKey, filter]);
  function page(index: number) {
    setSheetIndex(index);
    setOtherSheet(0);
  }
  return (
    <>
      <header onFocusCapture={rememberFocus} inert={!!modal}>
        <h1 className="logo">
          <svg viewBox="0 0 36 36" aria-hidden="true" fill="currentColor">
            <path d="M2 8 14 1h21L23 8z" />
            <path d="M2 11h22v7H10v12l-8 5z" />
            <path fill="#77a1ff" d="m27 11 8-5v7l-8 5zM13 21h11l-11 7z" />
          </svg>
          Folio
        </h1>
        <label className="picker project">
          <FolderOpen />
          <select
            aria-label="Projects"
            value={project}
            onChange={(e) => open(e.target.value)}
          >
            {list.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <ChevronDown />
        </label>
        <div className="push" />
        {services && (
          <span
            className="status"
            title="Drawing files and review data are stored locally"
          >
            Local workspace
          </span>
        )}
        <button
          aria-label="STEP"
          title="Inspect a STEP model"
          onClick={() => setModal("model")}
        >
          <Box />
          <span>STEP</span>
        </button>
        <button
          className="outline"
          aria-label="Export"
          title="Export review"
          disabled={!current || !!pending}
          onClick={() => setModal("export")}
        >
          <Download />
          <span>Export</span>
        </button>
        <button
          className="primary"
          aria-label="Import"
          title="Import drawings"
          onClick={() => setModal("import")}
        >
          <Upload />
          <span>Import</span>
        </button>
      </header>
      <main
        onFocusCapture={rememberFocus}
        inert={!!modal}
        className={focus ? "focus" : ""}
      >
        <section aria-label="Drawing viewer">
          <div className="toolbar">
            <div className="revisions">
              {[left, right].map((id, i) =>
                !id ? null : (
                  <React.Fragment key={i}>
                    {i === 1 && !single && <ArrowRight />}
                    <label
                      className="picker file"
                      title={revisions.find((r: any) => r.id === id)?.name}
                    >
                      <b>{i ? "B" : "A"}</b>
                      <select
                        aria-label={"Revision " + (i ? "B" : "A")}
                        value={id}
                        onChange={(e) => {
                          setPair(
                            i
                              ? [left, +e.target.value]
                              : [+e.target.value, right],
                          );
                          setSheetIndex(0);
                          setOtherSheet(0);
                        }}
                      >
                        {revisions.map((r: any) => (
                          <option
                            key={r.id}
                            value={r.id}
                            disabled={r.id === (i ? left : right)}
                          >
                            {r.name}
                            {revisions.some(
                              (x: any) => x.id !== r.id && x.name === r.name,
                            )
                              ? " · #" + r.id
                              : ""}
                          </option>
                        ))}
                      </select>
                      <ChevronDown />
                    </label>
                  </React.Fragment>
                ),
              )}
            </div>
            {!single && (
              <div className="seg">
                {["Overlay", "Split", "A", "B"].map((t) => (
                  <button
                    key={t}
                    disabled={
                      t === "Overlay" && (blocked || diff?.aligned === false)
                    }
                    aria-pressed={actualMode === t}
                    title={t.length === 1 ? "Revision " + t + " only" : t}
                    onClick={() => {
                      setMarking(false);
                      setMode(t);
                      if (
                        activeTab !== "Changes" ||
                        (t === "A" && !sel?.a) ||
                        (t === "B" && !sel?.b)
                      )
                        setSelected(null);
                    }}
                  >
                    {t === "Overlay" ? (
                      <Layers />
                    ) : t === "Split" ? (
                      <Columns2 />
                    ) : null}
                    {t}
                  </button>
                ))}
              </div>
            )}
            <button
              className="icon focusbtn"
              aria-label={focus ? "Exit focus" : "Focus drawing"}
              title={focus ? "Exit focus (Esc)" : "Focus drawing"}
              onClick={() => setFocus(!focus)}
            >
              {focus ? <Minimize /> : <Maximize />}
            </button>
          </div>
          {blocked && !pending && (
            <div className="warn">
              Check the part and sheet IDs. They differ, repeat or are missing.{" "}
              <button onClick={() => confirmPair(pairKey)}>Confirm pair</button>
            </div>
          )}
          {current ? (
            <Viewer
              a={a}
              b={b}
              mode={actualMode}
              blue={blue}
              setBlue={setBlue}
              indices={indices}
              offset={diff?.offset}
              marks={shown}
              selected={sel}
              onPick={pick}
              marking={marking}
              onRegion={addRegion}
            />
          ) : (
            <div className="stage loading" role="status">
              {err ? "Drawing unavailable" : "Opening workspace…"}
            </div>
          )}
          <footer>
            <button
              className="icon"
              title="Previous sheet"
              disabled={num === 0}
              onClick={() => page(num - 1)}
            >
              <ChevronLeft />
            </button>
            <span className="pagecount">
              {number(num + 1)} <span>/ {number(group.length)}</span>
            </span>
            <button
              className="icon"
              title="Next sheet"
              disabled={num + 1 >= group.length}
              onClick={() => page(num + 1)}
            >
              <ChevronRight />
            </button>
            <div className="sheetgroup">
              {[single ? C : A, ...(single ? [] : [C])].map((ss: any[], i) => (
                <label className="picker" key={i}>
                  <FileText />
                  <select
                    aria-label={"Sheet " + i}
                    value={i ? b?.id : num}
                    onChange={(e) => {
                      if (i) setOtherSheet(+e.target.value);
                      else {
                        setSheetIndex(+e.target.value);
                        setOtherSheet(0);
                      }
                    }}
                  >
                    {ss.map((s, j) => (
                      <option key={s.id} value={i ? s.id : j}>
                        {i || single ? "B" : "A"} · Sheet{" "}
                        {sheetName(s) || number(j + 1)} / p{s.page + 1}
                        {ss.some((x) => x.source_name !== ss[0].source_name)
                          ? " · " + s.source_name
                          : ""}
                      </option>
                    ))}
                  </select>
                  <ChevronDown />
                </label>
              ))}
            </div>
            <div className="push" />
            <span className="part">
              {pending ? pending + " processing" : part(current)}
            </span>
          </footer>
        </section>
        <aside>
          <nav aria-label="Inspector">
            {[...(single ? [] : ["Changes"]), "Fields", "BOM", "History"].map(
              (t) => (
                <button
                  key={t}
                  onClick={() => tabs(t)}
                  aria-pressed={activeTab === t}
                >
                  {t === "Changes" ? (
                    <GitCompare />
                  ) : t === "Fields" ? (
                    <FileSearch />
                  ) : t === "History" ? (
                    <History />
                  ) : (
                    <TableProperties />
                  )}
                  {t}
                </button>
              ),
            )}
          </nav>
          <div
            className="scroll"
            role="region"
            aria-label={activeTab + " list"}
            tabIndex={0}
          >
            {services?.ocr === false && (
              <p role="status" className="warn">
                Install Tesseract with English data for scans. Vector PDFs still
                work.
              </p>
            )}
            {pending > 0 && <p role="status">Processing {pending} sheets…</p>}
            {sheets
              .filter((s: any) => s.state === "failed")
              .map((s: any) => (
                <button
                  className="warn"
                  key={s.id}
                  onClick={() =>
                    api("retry/" + s.id, { method: "POST" })
                      .then(() => load(project))
                      .catch(fail)
                  }
                >
                  Sheet {s.id} · {s.error} <RefreshCw /> Retry
                </button>
              ))}
            {activeTab === "History" ? (
              <>
                <h2>Correction history</h2>
                {!history.length && (
                  <p>
                    No corrections yet. Review a field or BOM item and save a
                    correction to start the history.
                  </p>
                )}
                {history.map((h: any) => (
                  <article key={h.id}>
                    <strong>{h.reviewer}</strong> · {h.at} UTC
                    <div>
                      {h.source_name} · page {h.page + 1} · revision{" "}
                      {h.revision}
                    </div>
                    {Object.entries(JSON.parse(h.new))
                      .filter(([k, v]) => JSON.parse(h.old)[k] !== v)
                      .map(([k, v]: any) => (
                        <div key={k}>
                          {cap(k)} · {JSON.parse(h.old)[k] ?? "Added"} → {v}
                        </div>
                      ))}
                    <p>{h.reason}</p>
                    <button
                      className="source"
                      onClick={() => {
                        const r = sheets
                          .find((s: any) => s.id === h.sheet)
                          ?.records.find((r: any) => r.id === h.record);
                        if (r) {
                          review(r);
                        }
                      }}
                    >
                      <FileText />
                      View source
                    </button>
                  </article>
                ))}
              </>
            ) : (
              <>
                <h2>
                  {activeTab === "Changes"
                    ? "Revision changes"
                    : activeTab === "BOM"
                      ? "Bill of materials"
                      : "Drawing fields"}{" "}
                  <em>{marks.length}</em>
                  {activeTab === "Changes" && !!shown.length && (
                    <span className="step">
                      <button
                        className="icon"
                        title="Previous change (↑)"
                        onClick={() => step(-1)}
                      >
                        <ArrowUp />
                      </button>
                      <button
                        className="icon"
                        title="Next change (↓)"
                        onClick={() => step(1)}
                      >
                        <ArrowDown />
                      </button>
                    </span>
                  )}
                </h2>
                {activeTab === "Changes" ? (
                  <>
                    {diff?.ocr_discrepancies?.length > 0 && (
                      <details>
                        <summary>
                          {diff.ocr_discrepancies.length} OCR differences on
                          unchanged pixels
                        </summary>
                        <p>
                          Excluded from revision counts. Check the source crops
                          below.
                        </p>
                        {diff.ocr_discrepancies.map((c: any) => (
                          <button
                            key={c.source}
                            className="source"
                            onClick={() => {
                              const r = [...a.records, ...b.records].find(
                                (r) => r.id === c.source,
                              );
                              if (r) {
                                setDraft(r.fields);
                                setEditing(r);
                                setSuggestion(null);
                                setModal("edit");
                              }
                            }}
                          >
                            {c.a ? "A" : "B"} · {c.old || c.new}
                          </button>
                        ))}
                      </details>
                    )}
                    {diff && !diff.aligned && (
                      <p className="warn">
                        Alignment uncertain. Visual changes withheld.
                      </p>
                    )}
                    <p>
                      {diff
                        ? diff.regions.length +
                          " visual · " +
                          diff.changes.length +
                          " record changes"
                        : blocked
                          ? "Select and confirm the matching sheets."
                          : "Waiting for comparison…"}
                    </p>
                    {diff && (
                      <div className="filters">
                        {["All changes", "Geometry", "Records"].map((f) => (
                          <button
                            key={f}
                            aria-pressed={filter === f}
                            onClick={() => {
                              setFilter(f);
                              setSelected(null);
                            }}
                          >
                            {f}
                          </button>
                        ))}
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    <p>
                      Revision {mode === "A" ? "A" : "B"} · Select a field to
                      review
                    </p>
                    {current?.state === "done" && (
                      <>
                        <button
                          className="source"
                          aria-pressed={marking}
                          onClick={() => {
                            if (!marking && mode !== "A" && !single)
                              setMode("B");
                            setMarking(!marking);
                          }}
                        >
                          <Plus />
                          {marking
                            ? "Cancel selection"
                            : activeTab === "BOM"
                              ? "Add BOM row"
                              : "Add field"}
                        </button>
                        {marking && (
                          <p role="status">
                            Drag a box around the missing information on the
                            drawing.
                          </p>
                        )}
                      </>
                    )}
                    {activeTab === "BOM" &&
                      services?.vision_configured &&
                      records.some((r: any) => r.method === "Table OCR") && (
                        <button
                          type="button"
                          disabled={reading}
                          onClick={async () => {
                            if (
                              !confirm(
                                "Send only the detected parts-table rows to Gemini? Suggestions remain separate until you save a correction.",
                              )
                            )
                              return;
                            setReading(true);
                            try {
                              const result = await api("table/" + current.id, {
                                method: "POST",
                              });
                              setRows((old) => ({ ...old, ...result }));
                            } catch (e) {
                              fail(e);
                            } finally {
                              setReading(false);
                            }
                          }}
                        >
                          {reading
                            ? "Reading table…"
                            : "Check table with Gemini"}
                        </button>
                      )}
                    <div className="search">
                      <Search />
                      <input
                        type="search"
                        placeholder="Filter records"
                        aria-label="Filter"
                        value={query}
                        onChange={(e) => {
                          setQuery(e.target.value);
                          setSelected(null);
                        }}
                      />
                    </div>
                  </>
                )}
                {shown.map((m: any, index: number) => {
                  const i = indices.get(m)!;
                  const f = m.r?.fields,
                    field = m.field,
                    Icon =
                      m.type === "Added"
                        ? Plus
                        : m.type === "Removed"
                          ? Minus
                          : m.type === "Moved"
                            ? Move
                            : field
                              ? ScanLine
                              : Pencil;
                  const box = m.b || m.a;
                  const location = box
                    ? ["Upper", "Center", "Lower"][
                        Math.min(2, Math.floor((box[1] + box[3]) * 1.5))
                      ] +
                      " " +
                      ["left", "middle", "right"][
                        Math.min(2, Math.floor((box[0] + box[2]) * 1.5))
                      ]
                    : "";
                  return (
                    <React.Fragment key={i}>
                      {activeTab === "Changes" &&
                        (index === 0 || i === diff.regions.length) && (
                          <h3>
                            {field ? "Record changes" : "Geometry"}{" "}
                            <span>
                              {field
                                ? diff.changes.length
                                : diff.regions.length}
                            </span>
                          </h3>
                        )}
                      <button
                        aria-pressed={sel === m}
                        className={
                          "row " +
                          (sel === m ? "selected " : "") +
                          (m.type || "")
                        }
                        onClick={() => pick(m)}
                      >
                        <span className="badge">{f?.item || i + 1}</span>
                        <div>
                          <strong>{m.label}</strong>
                          {field ? (
                            <small>
                              {m.kind === "bom" ? cap(field) + " · " : ""}
                              {m.type !== "Changed" ? m.type + " · " : ""}
                              {m.old || "—"} → {m.new || "—"}
                            </small>
                          ) : f ? (
                            <small>
                              {f.item
                                ? "Qty " + f.qty + " · " + f.material
                                : (Object.values(f)[0] as string)}{" "}
                              ·{" "}
                              {m.r.method === "Manual"
                                ? "Manual"
                                : m.r.version
                                  ? "Edited"
                                  : m.r.method}
                              {m.r.flag ? " · Verify" : ""}
                              {cloudRows[m.r.id] && (
                                <small>
                                  Gemini · {cloudRows[m.r.id].name} · Qty{" "}
                                  {cloudRows[m.r.id].qty}
                                </small>
                              )}
                            </small>
                          ) : (
                            <small>
                              {location.replace("Center middle", "Center")} ·{" "}
                              {m.type === "Moved"
                                ? "A → B"
                                : m.a
                                  ? "Revision A"
                                  : "Revision B"}
                            </small>
                          )}
                        </div>
                        {!field && !f ? (
                          <>
                            <Detail box={m.b || m.a} sheet={m.b ? b : a} />
                            <ChevronRight />
                          </>
                        ) : (
                          <Icon />
                        )}
                      </button>
                      {sel === m && activeTab === "Changes" && (m.a || m.b) && (
                        <Evidence
                          a={a}
                          b={b}
                          offset={diff?.offset}
                          m={m}
                          onReview={review}
                        />
                      )}
                    </React.Fragment>
                  );
                })}
                {!shown.length && !!marks.length && (
                  <p className="empty">No matches. Try a different filter.</p>
                )}
                {diff && activeTab === "Changes" && !marks.length && (
                  <p className="empty">
                    <CircleCheck /> No changes detected
                    {!diff.aligned ? " in records" : ""}.
                  </p>
                )}
                {!marks.length && !pending && activeTab !== "Changes" && (
                  <p>No records detected here. Mark a region to add one.</p>
                )}
              </>
            )}
          </div>
        </aside>
      </main>
      {modal && (
        <div
          className="shade"
          onMouseDown={(e) => {
            if (!busy && e.target === e.currentTarget) setModal("");
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label={
              modal === "import"
                ? "Import drawings"
                : modal === "export"
                  ? "Export review"
                  : modal === "model"
                    ? "STEP inspection"
                    : (modal === "add" ? "Add " : "Review ") +
                      (editing.kind === "bom" ? "item" : "field")
            }
          >
            <form
              onSubmit={
                modal === "model" || modal === "export"
                  ? (e) => e.preventDefault()
                  : submit
              }
              tabIndex={-1}
            >
              <button
                type="button"
                className="close"
                disabled={busy}
                aria-label="Close"
                onClick={() => setModal("")}
              >
                <X />
              </button>
              {modal === "edit" || modal === "add" ? (
                <>
                  <h2>
                    {modal === "add" ? "Add" : "Review"}{" "}
                    {editing.kind === "bom" ? "item" : "field"}
                  </h2>
                  <p>
                    {
                      sheets.find((s: any) => s.id === editing.sheet)
                        ?.source_name
                    }{" "}
                    · page{" "}
                    {1 + sheets.find((s: any) => s.id === editing.sheet)?.page}
                  </p>
                  {modal === "add" && editing.kind !== "bom" && (
                    <label>
                      Field type
                      <select
                        value={Object.keys(editing.fields)[0]}
                        onChange={(e) => {
                          const key = e.target.value;
                          const fields = {
                            [key]: Object.values(draft)[0] || "",
                          };
                          setEditing({
                            ...editing,
                            fields,
                            kind: key === "text" ? "callout" : "title",
                          });
                          setDraft(fields);
                        }}
                      >
                        {[
                          "text",
                          "part",
                          "revision",
                          "material",
                          "scale",
                          "units",
                          "author",
                          "date",
                          "sheet",
                          "drawing",
                        ].map((k) => (
                          <option key={k} value={k}>
                            {k === "text" ? "Dimension or note" : cap(k)}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  {modal === "edit" && (
                    <>
                      <img
                        alt="Original source region"
                        src={"/api/crop/" + editing.id}
                        style={{
                          marginTop: 16,
                          width: "100%",
                          objectFit: "contain",
                          maxHeight: 110,
                          border: "1px solid #dce2e8",
                        }}
                      />
                      <p>
                        {editing.method === "Manual"
                          ? "Manually marked on this sheet"
                          : editing.method +
                            " · Original value · " +
                            Object.values(editing.original).join(" / ")}
                      </p>
                      {cloudRows[editing.id] && (
                        <div className="proposal">
                          <strong>
                            Gemini suggestion · verify against crop
                          </strong>
                          <p>
                            {Object.values(cloudRows[editing.id]).join(" / ")}
                          </p>
                          <button
                            type="button"
                            onClick={() => setDraft(cloudRows[editing.id])}
                          >
                            Copy to draft
                          </button>
                          <button
                            type="button"
                            onClick={() => setDraft(editing.fields)}
                          >
                            Reset
                          </button>
                        </div>
                      )}
                    </>
                  )}
                  {Object.entries(editing.fields).map(([k, v]: any) => (
                    <label key={k}>
                      {cap(k)}
                      <input
                        name={k}
                        value={draft[k] ?? v}
                        onChange={(e) =>
                          setDraft({ ...draft, [k]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                  {modal === "edit" &&
                    services?.vision_configured === false && (
                      <p>
                        Set GEMINI_API_KEY in .env and refresh for optional
                        cloud suggestions.
                      </p>
                    )}
                  {modal === "edit" && services?.vision_configured && (
                    <button
                      type="button"
                      disabled={reading}
                      onClick={() => {
                        if (
                          confirm(
                            "Send only the selected region to Gemini for transcription?",
                          )
                        ) {
                          setReading(true);
                          api("vision/" + editing.id, { method: "POST" })
                            .then((r) =>
                              setSuggestion({ id: editing.id, text: r.text }),
                            )
                            .catch(fail)
                            .finally(() => setReading(false));
                        }
                      }}
                    >
                      <Sparkles />
                      {reading ? "Reading crop…" : "Suggest from crop · cloud"}
                    </button>
                  )}
                  {suggestion && suggestion.id === editing.id && (
                    <p>Unverified · {suggestion.text}</p>
                  )}
                  <label>
                    Reviewer
                    <input
                      required
                      name="reviewer"
                      defaultValue={localStorage.engineer || "Local reviewer"}
                    />
                  </label>
                  <label>
                    Reason
                    <input
                      required
                      name="reason"
                      defaultValue="Checked against source"
                    />
                  </label>
                  <button className="primary" disabled={busy}>
                    <Check />
                    {modal === "add" ? "Save observation" : "Save correction"}
                  </button>
                </>
              ) : modal === "import" ? (
                <>
                  <h2>Import drawings</h2>
                  <p>
                    PDF, PNG or JPEG · up to 50 sheets and 100 MB per revision.
                    Use an existing project name to append revisions.
                  </p>
                  <label>
                    Project
                    <input
                      list="project-options"
                      required
                      name="project"
                      placeholder="New or existing project"
                    />
                  </label>
                  <datalist id="project-options">
                    {list.map((x) => (
                      <option key={x} value={x} />
                    ))}
                  </datalist>
                  <RevisionInput />
                  <RevisionInput second />
                  <button className="primary" disabled={busy}>
                    {busy ? "Uploading…" : "Analyze drawings"} <ArrowRight />
                  </button>
                  <button type="button" onClick={() => demo().catch(fail)}>
                    Load fresh example
                  </button>
                </>
              ) : modal === "export" ? (
                <>
                  <h2>Export review</h2>
                  <p>Includes unverified findings and saved corrections.</p>
                  {blocked ? (
                    <p>Confirm the selected pair before exporting.</p>
                  ) : (
                    ["json", "csv", "html"].map((fmt) => (
                      <a
                        key={fmt}
                        href={
                          "/api/export/" +
                          encodeURIComponent(project) +
                          "/" +
                          fmt +
                          "?a=" +
                          (a?.id || 0) +
                          "&b=" +
                          (b?.id || 0) +
                          "&confirmed=" +
                          verified
                        }
                        download
                      >
                        <Download />
                        {fmt === "csv"
                          ? "Bill of materials"
                          : fmt === "html"
                            ? "Current comparison"
                            : "Project and audit log"}{" "}
                        · {fmt.toUpperCase()}
                      </a>
                    ))
                  )}
                </>
              ) : (
                <React.Suspense fallback="Loading…">
                  <Model />
                </React.Suspense>
              )}
            </form>
          </div>
        </div>
      )}
      {err && (
        <button
          aria-live="assertive"
          className="error"
          onClick={() => setError("")}
        >
          <AlertCircle />
          {err}
          <X />
        </button>
      )}
    </>
  );
}
const Model = React.lazy(() => import("./Model"));
createRoot(document.getElementById("root")!).render(<App />);

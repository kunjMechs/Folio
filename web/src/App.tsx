import React, { useState, useEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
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
function App() {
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
        label: r.fields.name || cap(Object.keys(r.fields)[0]),
        [mode === "A" ? "a" : "b"]: r.box,
      }));
  }, [diff, activeTab, current, mode]);
  useEffect(() => setMarking(false), [current?.id, activeTab]);
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape" && !busy) {
        setModal("");
        setMarking(false);
        setError("");
      }
    }
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [busy]);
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
  function pick(m: any) {
    setSelected(sel === m ? null : m);
    if (m.r) {
      setDraft(m.r.fields);
      setEditing(m.r);
      setSuggestion(null);
      setModal("edit");
    } else if (mode === "A" && !m.a) setMode("B");
    else if (mode === "B" && !m.b) setMode("A");
  }
  function tabs(t: string) {
    setSelected(null);
    setTab(t);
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

  return (
    <>
      <header>
        <div className="logo">
          <Layers />
          Folio
        </div>
        <ChevronRight />
        <select
          aria-label="Projects"
          value={project}
          onChange={(e) => open(e.target.value)}
        >
          {list.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <div className="push" />
        <button aria-label="STEP" onClick={() => setModal("model")}>
          <Box /> <span>STEP</span>
        </button>
        <button aria-label="Export" onClick={() => setModal("export")}>
          <Download /> <span>Export</span>
        </button>
        <button className="primary" onClick={() => setModal("import")}>
          <Upload />
          Import
        </button>
      </header>
      <main>
        <section>
          <div className="toolbar">
            {[left, right].map((id, i) =>
              !id ? null : (
                <React.Fragment key={i}>
                  {i === 1 && !single && <ArrowRight />}
                  <label className="file">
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
                        </option>
                      ))}
                    </select>
                  </label>
                </React.Fragment>
              ),
            )}
            <div className="push" />
            {!single && (
              <div className="seg">
                {["A", "B", "Split", "Overlay"].map((t) => (
                  <button
                    key={t}
                    className={mode === t ? "active" : ""}
                    onClick={() => {
                      setMarking(false);
                      setMode(t);
                      setSelected(null);
                    }}
                  >
                    {t === "Split" ? (
                      <Columns2 />
                    ) : t === "Overlay" ? (
                      <Layers />
                    ) : null}
                    {t}
                  </button>
                ))}
              </div>
            )}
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
              mode={
                single
                  ? "B"
                  : (blocked || diff?.aligned === false) && mode === "Overlay"
                    ? "Split"
                    : mode
              }
              offset={diff?.offset}
              marks={marks}
              selected={sel}
              onPick={pick}
              marking={marking}
              onRegion={addRegion}
            />
          ) : (
            <div className="stage" />
          )}
          <footer>
            <FileText />
            {[single ? C : A, ...(single ? [] : [C])].map((ss: any[], i) => (
              <select
                key={i}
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
            ))}
            <div className="push" />
            <span>
              {pending ? pending + " processing" : sheets.length + " sheets"}
            </span>
            <span className="status">Local</span>
          </footer>
        </section>
        <aside>
          <nav>
            {[...(single ? [] : ["Changes"]), "Fields", "BOM", "History"].map(
              (t) => (
                <button
                  key={t}
                  onClick={() => tabs(t)}
                  className={activeTab === t ? "on" : ""}
                >
                  {t}
                </button>
              ),
            )}
          </nav>
          <div className="scroll">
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
                {!history.length && <p>Saved corrections will appear here.</p>}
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
                          setDraft(r.fields);
                          setEditing(r);
                          setSuggestion(null);
                          setModal("edit");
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
                    <input
                      placeholder="Filter records"
                      aria-label="Filter"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                    />
                  </>
                )}
                {marks.map((m: any, i: number) => {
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
                  if (
                    query &&
                    !JSON.stringify(f || {})
                      .toLowerCase()
                      .includes(query.toLowerCase())
                  )
                    return null;
                  return (
                    <React.Fragment key={i}>
                      {activeTab === "Changes" &&
                        (i === 0 || i === diff.regions.length) && (
                          <h3>{field ? "Source records" : "Geometry"}</h3>
                        )}
                      <button
                        aria-label={m.label + " " + i}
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
                              {m.old || "Unknown"} → {m.new || "Unknown"}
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
                              {m.type === "Moved"
                                ? "A → B"
                                : m.a
                                  ? "Revision A"
                                  : "Revision B"}
                            </small>
                          )}
                        </div>
                        <Icon />
                      </button>
                    </React.Fragment>
                  );
                })}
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
          <form onSubmit={submit} role="dialog">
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
                  {sheets.find((s: any) => s.id === editing.sheet)?.source_name}{" "}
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
                        const fields = { [key]: Object.values(draft)[0] || "" };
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
                        <strong>Gemini suggestion · verify against crop</strong>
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
                {modal === "edit" && services?.vision_configured === false && (
                  <p>
                    Set GEMINI_API_KEY in .env and refresh for optional cloud
                    suggestions.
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
                    required
                    name="project"
                    placeholder="New or existing project"
                  />
                </label>
                <label>
                  First revision
                  <input
                    name="first"
                    type="file"
                    multiple
                    required
                    accept=".pdf,.jpg,.jpeg,.png"
                  />
                </label>
                <label>
                  Second revision (optional)
                  <input
                    name="second"
                    type="file"
                    multiple
                    accept=".pdf,.jpg,.jpeg,.png"
                  />
                </label>
                <button className="primary" disabled={busy}>
                  Analyze drawings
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
      )}
      {err && (
        <button className="error" onClick={() => setError("")}>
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

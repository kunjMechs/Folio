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
  History,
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
  if (!r.ok) throw Error((await r.json()).detail || r.statusText);
  return r.json();
}
const sheetName = (s: any) =>
  s?.records.find((r: any) => r.fields.sheet)?.fields.sheet;
const blank = { sheets: [], revisions: [], history: [] };
function App() {
  const [suggestion, V] = useState("");
  const [cloudRows, setRows] = useState<Record<number, Record<string, string>>>(
    {},
  );
  const [reading, setReading] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});

  const [project, P] = useState(""),
    [list, L] = useState<string[]>([]),
    [data, D] = useState<any>(blank),
    [pair, R] = useState<number[]>([]),
    [num, N] = useState(0),
    [other, O] = useState(0),
    [mode, M] = useState("Overlay"),
    [tab, T] = useState("Changes"),
    [diff, F] = useState<any>(null),
    [sel, S] = useState<any>(),
    [modal, U] = useState(""),
    [err, E] = useState(""),
    [busy, B] = useState(false),
    [editing, I] = useState<any>(),
    [query, Q] = useState("");
  const fail = (e: any) => {
    E(String(e.message));
    B(false);
  };
  function open(p: string) {
    localStorage.project = p;
    D(blank);
    M("Overlay");
    T("Changes");
    Q("");
    P(p);
    R([]);
    O(0);
    N(0);
    S(null);
    F(null);
    U("");
    L((l) => [p, ...l.filter((x) => x !== p)]);
    load(p);
  }
  async function load(p: string) {
    try {
      const d = await api("projects/" + encodeURIComponent(p));
      if (localStorage.project === p) D(d);
    } catch (e) {
      fail(e);
    }
  }
  async function demo() {
    let p =
      "Fixture plate " + (list.length ? Date.now().toString().slice(-4) : "");
    p = p.trim();
    await api("demo/" + encodeURIComponent(p), { method: "POST" });
    open(p);
  }
  useEffect(() => {
    api("projects")
      .then((l) => {
        L(l);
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
    S(null);
    F(null);
    if (ready)
      api("compare/" + a.id + "/" + b.id + "?confirmed=" + verified)
        .then((d) => {
          if (active) F(d);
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
  function pick(m: any) {
    S(sel === m ? null : m);
    if (m.r) {
      setDraft(m.r.fields);
      I(m.r);
      V("");
      U("edit");
    } else if (mode === "A" && !m.a) M("B");
    else if (mode === "B" && !m.b) M("A");
  }
  function tabs(t: string) {
    S(null);
    T(t);
    Q("");
  }
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    let f = new FormData(e.currentTarget);
    B(true);
    try {
      if (modal === "edit") {
        const fields = Object.fromEntries(
          Object.keys(editing.fields).map((k) => [k, f.get(k)]),
        );
        localStorage.engineer = f.get("reviewer");
        await api("records/" + editing.id, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            version: editing.version,
            fields,
            reviewer: f.get("reviewer"),
            reason: f.get("reason"),
          }),
        });
        await load(project);
        U("");
        S(null);
      } else {
        let name = String(f.get("project")).trim();
        if (!name || name.includes("/"))
          throw Error("Enter a project name without slashes");
        for (let side of ["first", "second"]) {
          const body = new FormData();
          for (let file of f.getAll(side) as File[])
            if (file.size) body.append("files", file);
          if (body.has("files"))
            await api("projects/" + encodeURIComponent(name) + "/revisions", {
              method: "POST",
              body,
            });
        }
        open(name);
        tabs("Changes");
        M("Overlay");
      }
    } catch (e) {
      fail(e);
    } finally {
      B(false);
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
        <button onClick={() => U("model")}>
          <Box /> <span>STEP</span>
        </button>
        <button onClick={() => U("export")}>
          <Download /> <span>Export</span>
        </button>
        <button className="primary" onClick={() => U("import")}>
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
                        R(
                          i
                            ? [left, +e.target.value]
                            : [+e.target.value, right],
                        );
                        N(0);
                        O(0);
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
                      M(t);
                      S(null);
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
                single ? "B" : blocked && mode === "Overlay" ? "Split" : mode
              }
              offset={diff?.offset}
              marks={marks}
              selected={sel}
              onPick={pick}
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
                  if (i) O(+e.target.value);
                  else {
                    N(+e.target.value);
                    O(0);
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
                    {Object.entries(JSON.parse(h.new)).map(([k, v]: any) => (
                      <div key={k}>
                        {cap(k)} · {JSON.parse(h.old)[k]} → {v}
                      </div>
                    ))}
                    <p>{h.reason}</p>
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
                        : "Waiting for comparison…"}
                    </p>
                  </>
                ) : (
                  <>
                    <p>
                      Revision {mode === "A" ? "A" : "B"} · Select a field to
                      review
                    </p>
                    {activeTab === "BOM" &&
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
                      onChange={(e) => Q(e.target.value)}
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
                              · {m.r.version ? "Edited" : m.r.method}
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
                {!marks.length && !pending && (
                  <p>No matching results on this sheet.</p>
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
            if (e.target === e.currentTarget) U("");
          }}
        >
          <form onSubmit={submit} role="dialog">
            <button
              type="button"
              className="close"
              aria-label="Close"
              onClick={() => U("")}
            >
              <X />
            </button>
            {modal === "edit" ? (
              <>
                <h2>Review {editing.kind === "bom" ? "item" : "field"}</h2>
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
                  {editing.method} · Original value ·{" "}
                  {Object.values(editing.original).join(" / ")}
                </p>
                {cloudRows[editing.id] && (
                  <div className="proposal">
                    <strong>Gemini suggestion · verify against crop</strong>
                    <p>{Object.values(cloudRows[editing.id]).join(" / ")}</p>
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
                        .then((r) => V(r.text))
                        .catch(fail)
                        .finally(() => setReading(false));
                    }
                  }}
                >
                  {reading ? "Reading crop…" : "Suggest from crop · cloud"}
                </button>
                {suggestion && <p>Unverified · {suggestion}</p>}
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
                  Save correction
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
        <button className="error" onClick={() => E("")}>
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

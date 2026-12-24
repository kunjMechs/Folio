import React, { useState, useEffect, useMemo, useRef } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/ibm-plex-sans-condensed/latin-400.css";
import "@fontsource/ibm-plex-sans-condensed/latin-500.css";
import "@fontsource/ibm-plex-sans-condensed/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./style.css";
import { Viewer, I } from "./Viewer";
import { Menu, type Item } from "./Menu";

const cap = (x: string) => x.charAt(0).toUpperCase() + x.slice(1);
const number = (n: number) => String(n).padStart(2, "0");
const box3 = (b?: number[] | null) =>
  b ? b.map((v) => v.toFixed(3)).join(" ") : null;
const none = <span className="muted">none</span>;
async function api(path: string, opt?: RequestInit) {
  const r = await fetch("/api/" + path, opt);
  if (!r.ok) {
    const error = await r.json().catch(() => ({}));
    throw Error(
      Array.isArray(error.detail)
        ? error.detail.map((v: any) => v.loc.at(-1) + " · " + v.msg).join(" / ")
        : error.detail || r.statusText,
    );
  }
  return r.status === 204 ? null : r.json().catch(() => null);
}
const json = (method: string, body: any) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
const sheetName = (s: any) =>
  s?.records.find((r: any) => r.fields.sheet)?.fields.sheet;
const sheetLabel = (s: any) => sheetName(s) || "p" + (s.page + 1);
// attempt counts tries already started, so a queued sheet is waiting for the next one.
const readState = (s: any) =>
  "Sheet " +
  sheetLabel(s) +
  (s.state === "queued" && s.attempt > 0
    ? " · retrying in " +
      Math.ceil(s.retry_in) +
      " s, attempt " +
      Math.min(3, s.attempt + 1) +
      " of 3"
    : " is being read" +
      (s.attempt > 1 ? ", attempt " + Math.min(3, s.attempt) + " of 3" : ""));
const unread = (s: any, what: string) =>
  s.state === "failed"
    ? "Sheet " + sheetLabel(s) + " could not be read. Retry it from the notice."
    : "Sheet " +
      sheetLabel(s) +
      " is being read. Its " +
      what +
      " are listed here when the read completes.";
// A tolerance stores deviations from the nominal. MAX and MIN store the limit itself.
const limits = (d: any) =>
  (d.type === "dimension"
    ? [d.upper != null ? "max" : d.lower != null && "min", d.symbol, d.nominal]
    : [
        d.symbol,
        d.nominal,
        d.upper != null && (d.upper < 0 ? "" : "+") + d.upper,
        d.lower,
      ]
  )
    .concat(d.unit)
    .filter((v) => v || v === 0)
    .join(" ");
const where = (b: number[]) =>
  (
    ["upper", "center", "lower"][Math.min(2, Math.floor((b[1] + b[3]) * 1.5))] +
    " " +
    ["left", "middle", "right"][Math.min(2, Math.floor((b[0] + b[2]) * 1.5))]
  ).replace("center middle", "center");
const recordLabel = (r: any) =>
  r.kind === "bom"
    ? (r.fields.item + " " + r.fields.name).trim()
    : r.kind === "title"
      ? "Title block"
      : (r.fields.text || "").split(" ")[0] + " callout";
const STATUS: Record<string, [string, string]> = {
  read: ["check", "As read"],
  detected: ["check", "Detected"],
  review: ["flag", "Needs review"],
  confirmed: ["check", "Confirmed"],
  corrected: ["pencil", "Corrected"],
};
// Review forms. Only "edit" and "add" carry a value.
const FORMS: Record<string, { title: string; save: string; hint?: string }> = {
  edit: { title: "Correction", save: "Save correction" },
  add: { title: "Observation", save: "Save observation" },
  confirm: {
    title: "Confirmation",
    save: "Save confirmation",
    hint: "Accept the reading as it stands. The value stays and the check is recorded in History.",
  },
  source: {
    title: "Source region",
    save: "Save source region",
    hint: "Attach the marked region as a further source of this value. History records who added it.",
  },
  unsource: {
    title: "Remove source",
    save: "Remove source region",
    hint: "Detach this source region from the record. History records who removed it.",
  },
};
const ACTIONS: Record<string, string> = {
  confirm: "Confirmed as read",
  source_added: "Source region added",
  source_removed: "Source region removed",
};
const recordStatus = (r: any, confirmed?: Set<number>) =>
  r?.flag
    ? "review"
    : r?.version > 0
      ? "corrected"
      : confirmed?.has(r?.id)
        ? "confirmed"
        : "read";
function Status({ s }: { s: string }) {
  return (
    <span className="st">
      <I n={STATUS[s][0]} />
      {STATUS[s][1]}
    </span>
  );
}
const ORDER = ["item", "name", "qty", "material"];
const keysOf = (fields: Record<string, string>) =>
  Object.keys(fields).sort((x, y) => ORDER.indexOf(x) - ORDER.indexOf(y));
const blank = { sheets: [], revisions: [], history: [], suggestions: [] };
const TITLE_KEYS = [
  "part",
  "revision",
  "material",
  "scale",
  "units",
  "author",
  "date",
  "sheet",
  "drawing",
];

// A readable window of the page around one source box, cut with CSS from the page image.
function Crop({ sheet, box, alt }: any) {
  const w = (box[2] - box[0]) * sheet.w,
    h = (box[3] - box[1]) * sheet.h,
    ratio = Math.min(5, Math.max(1.8, w / h)),
    hh = Math.max(h * 2.6, (w * 1.5) / ratio),
    fw = Math.min(1, (hh * ratio) / sheet.w),
    fh = Math.min(1, hh / sheet.h),
    l = Math.max(0, Math.min(1 - fw, (box[0] + box[2]) / 2 - fw / 2)),
    t = Math.max(0, Math.min(1 - fh, (box[1] + box[3]) / 2 - fh / 2));
  return (
    <div
      className="crop"
      style={{ aspectRatio: (fw * sheet.w) / (fh * sheet.h) }}
    >
      <img
        alt={alt}
        src={"/api/image/" + sheet.id + "?width=2000"}
        style={{
          width: 100 / fw + "%",
          left: (-l / fw) * 100 + "%",
          top: (-t / fh) * 100 + "%",
        }}
      />
      <i
        style={{
          left: ((box[0] - l) / fw) * 100 + "%",
          top: ((box[1] - t) / fh) * 100 + "%",
          width: ((box[2] - box[0]) / fw) * 100 + "%",
          height: ((box[3] - box[1]) / fh) * 100 + "%",
        }}
      />
    </div>
  );
}

function App() {
  const originRef = useRef<HTMLElement | null>(null);
  const viewer = useRef<any>(null);
  const [services, setServices] = useState<any>(null);
  const [project, setProject] = useState(""),
    [list, setProjects] = useState<string[]>([]),
    [data, setData] = useState<any>(blank),
    [pair, setPair] = useState<number[]>([]),
    [rc, setRc] = useState<any>(null),
    [bump, setBump] = useState(0),
    [num, setNum] = useState(0),
    [view, setView] = useState("split"),
    [tab, setTab] = useState("changes"),
    [sel, setSel] = useState<string | null>(null),
    [form, setForm] = useState<any>(null),
    [draft, setDraft] = useState<Record<string, string>>({}),
    [formErr, setFormErr] = useState(""),
    [modal, setModal] = useState(""),
    [ask, setAsk] = useState<{ text: string; run: () => void } | null>(null),
    [err, setError] = useState(""),
    [msg, setMsg] = useState(""),
    [busy, setBusy] = useState(false),
    [marking, setMarking] = useState(false),
    [menu, setMenu] = useState<any>(null),
    [flash, setFlash] = useState<number | null>(null),
    [anchorFor, setAnchorFor] = useState<number | null>(null),
    [pins, setPins] = useState(true),
    [theme, setTheme] = useState(document.documentElement.dataset.theme),
    [query, setQuery] = useState(""),
    [closed, setClosed] = useState<Set<number>>(new Set()),
    [gridh, setGridh] = useState(350),
    [zoom, setZoom] = useState(100),
    [xy, setXY] = useState(""),
    [reading, setReading] = useState(false),
    [cloudRows, setRows] = useState<Record<number, Record<string, string>>>({}),
    [suggestion, setSuggestion] = useState<any>(null);
  const fail = (e: any) => {
    setError(String(e.message));
    setBusy(false);
  };
  useEffect(() => {
    api("health")
      .then(setServices)
      .catch(() => setServices(null));
  }, []);
  function askCloud(text: string, run: () => void) {
    setAsk({ text, run });
    setModal("cloud");
  }
  function reset() {
    setNum(0);
    setSel(null);
    setForm(null);
    setMarking(false);
    setQuery("");
  }
  function open(p: string) {
    localStorage.project = p;
    reset();
    setData(blank);
    setRc(null);
    setView("split");
    setTab("changes");
    setProject(p);
    setPair([]);
    setError("");
    setMsg("");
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
    const p = (
      "Fixture plate " + (list.length ? Date.now().toString().slice(-8) : "")
    ).trim();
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
  const right = pair[1] || revisions.at(-1)?.id,
    left = pair[0] || (revisions.length > 1 ? revisions.at(-2).id : 0);
  const rev = (id: number) => revisions.find((r: any) => r.id === id);
  const states = sheets.map((s: any) => s.id + s.state).join();
  useEffect(() => {
    if (!left || !right) return;
    let active = true;
    api("revisions/" + left + "/" + right + "/changes")
      .then((d) => active && setRc({ ...d, of: left + ":" + right }))
      .catch(() => active && setRc({ of: left + ":" + right }));
    return () => {
      active = false;
    };
  }, [left, right, history.length, states, bump]);
  // One entry per sheet pair. The server pairs sheets; a reviewer can overrule it.
  const entries = useMemo(() => {
    const by = new Map<number, any>(sheets.map((s: any) => [s.id, s]));
    const of = (id: number) => sheets.filter((s: any) => s.revision === id);
    if (!left)
      return of(right).map((s: any) => ({ a: null, b: s, status: "single" }));
    // Until the server answers the pairs are unknown, and a guess could show the wrong sheet.
    if (rc?.of !== left + ":" + right) return [];
    if (rc.pairs)
      return [
        ...rc.pairs.map((p: any) => ({ ...p, a: by.get(p.a), b: by.get(p.b) })),
        ...rc.removed_sheets.map((id: number) => ({
          a: by.get(id),
          b: null,
          status: "removed",
        })),
        ...rc.added_sheets.map((id: number) => ({
          a: null,
          b: by.get(id),
          status: "added",
        })),
      ].filter((e) => e.a || e.b);
    const C = of(right);
    return of(left).map((s: any, i: number) => ({
      a: s,
      b: C[i] || null,
      status: "processing",
    }));
  }, [sheets, rc, left, right]);
  const cur = entries[Math.min(num, entries.length - 1)],
    a = cur?.a,
    b = cur?.b;
  const diff = cur?.status === "compared" ? cur : null;
  const pairing = left > 0 && !cur;
  const single = !pairing && (!a || !b);
  const actual = pairing
    ? view
    : !a
      ? "b"
      : !b
        ? "a"
        : view === "overlay" && !diff?.aligned
          ? "split"
          : view;
  const side = actual === "a" ? "a" : "b";
  const current = cur?.[side];
  // With one revision there is no A or B to name.
  const S = !left ? "" : side.toUpperCase();
  const activeTab = single && tab === "changes" ? "fields" : tab;
  const waiting = [a, b].find((s: any) => s && s.state !== "done");

  const confirmed = useMemo(
    () =>
      new Set<number>(
        history
          .filter((h: any) => h.action === "confirm")
          .map((h: any) => h.record),
      ),
    [history],
  );
  const statusOf = (r: any) => recordStatus(r, confirmed);
  const rows = useMemo(() => {
    if (!diff) return [];
    const recs = [...b.records, ...a.records];
    const at = (r: number[] | null) =>
      r ? r[0].toFixed(3) + ", " + r[1].toFixed(3) : "";
    return [
      ...diff.regions.map((r: any) => ({
        g: true,
        type: r.type,
        kind: "geometry",
        record: "Feature, " + where(r.b || r.a),
        field: r.type === "Moved" ? "position" : "presence",
        old: r.type === "Moved" ? at(r.a) : r.a ? "present" : "absent",
        new: r.type === "Moved" ? at(r.b) : r.b ? "present" : "absent",
        a: r.a,
        b: r.b,
        status: "detected",
      })),
      ...diff.changes.map((c: any) => {
        const src = recs.find((x) => x.id === c.source);
        return {
          ...c,
          src,
          record: src
            ? recordLabel(src)
            : c.record
              ? c.record.item + " " + c.record.name
              : cap(c.kind),
          status: statusOf(src),
        };
      }),
    ].map((r, i) => ({ ...r, key: "c" + i, n: i + 1 }));
  }, [diff, a, b, confirmed]);
  const changeOf = useMemo(() => {
    const m = new Map<number, any[]>();
    for (const r of rows)
      if (r.source) m.set(r.source, [...(m.get(r.source) || []), r]);
    return m;
  }, [rows]);
  const records = useMemo(() => {
    const all = (current?.records || []).filter((r: any) =>
      activeTab === "bom" ? r.kind === "bom" : r.kind !== "bom",
    );
    const q = query.trim().toLowerCase();
    if (q)
      return all
        .filter((r: any) => JSON.stringify(r.fields).toLowerCase().includes(q))
        .map((r: any) => ({ r, depth: 0, kids: false }));
    if (activeTab !== "bom")
      return [
        ...all.filter((r: any) => r.kind === "title"),
        ...all.filter((r: any) => r.kind !== "title"),
      ].map((r: any) => ({ r, depth: 0, kids: false }));
    const ids = new Set(all.map((r: any) => r.id)),
      out: any[] = [];
    const walk = (r: any, depth: number) => {
      const kids = all.filter((x: any) => x.parent === r.id);
      out.push({ r, depth, kids: kids.length > 0 });
      if (!closed.has(r.id)) kids.forEach((k: any) => walk(k, depth + 1));
    };
    all.filter((r: any) => !ids.has(r.parent)).forEach((r: any) => walk(r, 0));
    return out;
  }, [current, activeTab, query, closed]);
  const marks = useMemo(() => {
    if (!pins) return [];
    if (activeTab === "changes")
      return rows.map((r: any) => ({
        key: r.key,
        a: r.a,
        b: r.b,
        review: r.status === "review",
        tag: r.n,
        label: r.n + " · " + r.type + " · " + r.record,
      }));
    if (activeTab === "history") return [];
    return records.map(({ r }: any, i: number) => ({
      key: "r" + r.id,
      [side]: r.box,
      review: !!r.flag,
      tag: r.fields.item || i + 1,
      label: (r.fields.item ? "" : i + 1 + " · ") + recordLabel(r),
    }));
  }, [pins, activeTab, rows, records, side]);
  const nav =
    activeTab === "changes"
      ? rows.map((r: any) => r.key)
      : activeTab === "history"
        ? []
        : records.map(({ r }: any) => "r" + r.id);
  const selRow =
    activeTab === "changes" && rows.find((r: any) => r.key === sel);
  const selRec = sel?.startsWith("r")
    ? current?.records.find((r: any) => "r" + r.id === sel)
    : selRow
      ? selRow.src
      : null;

  const extra = (selRec?.anchors || []).flatMap((x: any, i: number) =>
    pins && x.sheet === current?.id
      ? [
          {
            key: "x" + i,
            [side]: x.box,
            tag: "+" + (i + 2),
            label:
              "+" + (i + 2) + " · further source of " + recordLabel(selRec),
          },
        ]
      : [],
  );
  function pick(key: string) {
    if (key === sel || key.startsWith("x")) return;
    setSel(key);
    setForm(null);
    setMarking(false);
  }
  function tabs(t: string) {
    setTab(t);
    setSel(null);
    setForm(null);
    setMarking(false);
    setQuery("");
  }
  function show(v: string) {
    setView(v);
    setMarking(false);
    if (activeTab !== "changes" && (v === "a") !== (actual === "a")) {
      setSel(null);
      setForm(null);
    }
  }
  function openRecord(id: number) {
    const s = sheets.find((s: any) => s.records.some((r: any) => r.id === id));
    const index = entries.findIndex((e: any) => e.a === s || e.b === s);
    if (!s || index < 0) return setMsg("That source is outside the open pair");
    const r = s.records.find((r: any) => r.id === id);
    setNum(index);
    if (entries[index].a === s && entries[index].b) setView("a");
    else if (view === "a") setView("b");
    setTab(r.kind === "bom" ? "bom" : "fields");
    setQuery("");
    setMarking(false);
    setForm(null);
    setSel("r" + id);
  }
  function edit(mode = "edit", extra = {}, row?: any) {
    const rec = row || selRec;
    if (!rec || (form && !row)) return;
    setDraft(rec.fields);
    setFormErr("");
    setSuggestion(null);
    setMarking(false);
    setForm({
      ...rec,
      mode,
      fields: mode === "edit" ? rec.fields : {},
      ...extra,
    });
  }
  function addRegion(box: number[]) {
    setMarking(false);
    if (anchorFor) return edit("source", { box });
    const bom = activeTab === "bom";
    const fields: Record<string, string> = bom
      ? { item: "", name: "", qty: "", material: "" }
      : { text: "" };
    setDraft(fields);
    setFormErr("");
    setSel(null);
    setForm({
      mode: "add",
      fields,
      kind: bom ? "bom" : "callout",
      sheet: current.id,
      box,
    });
  }
  function move(step: number) {
    const i = nav.indexOf(sel!);
    pick(
      nav[
        i < 0
          ? step > 0
            ? 0
            : nav.length - 1
          : Math.max(0, Math.min(nav.length - 1, i + step))
      ],
    );
  }
  function markSource() {
    const on = !(marking && anchorFor === selRec.id);
    setAnchorFor(on ? selRec.id : null);
    setMarking(on);
    setMsg(on ? "Drag a box around the further source region" : "");
  }
  function markNew() {
    setForm(null);
    setSel(null);
    setAnchorFor(null);
    setMarking(!marking);
  }
  const copy = (text: string) =>
    navigator.clipboard
      .writeText(text)
      .then(() => setMsg("Copied · " + text))
      .catch(() => setError("The browser blocked copying."));
  // A row or box is selected first, so its menu reads the current selection.
  function openMenu(e: React.MouseEvent, key: string | null, past?: any) {
    e.preventDefault();
    e.stopPropagation();
    if (key) pick(key);
    const r = e.currentTarget.getBoundingClientRect();
    const click = e.type === "click";
    setMenu({
      x: click ? r.right : e.clientX,
      y: click ? r.bottom : e.clientY,
      row: !!key,
      past,
      n: Date.now(),
    });
  }
  function menuItems(): Item[] {
    if (menu.past)
      return [
        { label: "Show source", run: () => openRecord(menu.past.record) },
        { label: "Copy value", run: () => copy(menu.past.text) },
      ];
    if (!menu.row)
      return [
        ...(marking
          ? [{ label: "Cancel drawing", run: () => setMarking(false) }]
          : current?.state === "done" &&
              (activeTab === "bom" || activeTab === "fields")
            ? [
                {
                  label: activeTab === "bom" ? "Add BOM row" : "Add field",
                  run: markNew,
                },
              ]
            : []),
        { label: "Zoom in", hint: "+", run: () => viewer.current?.zoom(1.25) },
        { label: "Zoom out", hint: "-", run: () => viewer.current?.zoom(0.8) },
        { label: "Fit drawing", hint: "F", run: () => viewer.current?.fit() },
        {
          label: pins ? "Hide boxes" : "Show boxes",
          run: () => setPins(!pins),
        },
      ];
    return [
      { label: "Show evidence", hint: "Enter", run: evidence },
      {
        label: "Correct value",
        hint: "C",
        off: !selRec || !!form,
        run: () => edit(),
      },
      ...(selRec?.flag
        ? [
            {
              label: "Mark confirmed",
              off: !!form,
              run: () => edit("confirm"),
            },
          ]
        : []),
      ...(selRec && current?.id === selRec.sheet
        ? [
            {
              label: "Add source region",
              off: !!form || marking,
              run: markSource,
            },
          ]
        : []),
      ...(selRec?.anchors || []).map((_: any, i: number) => ({
        label: "Remove source " + (i + 2),
        off: !!form,
        run: () => edit("unsource", { index: i }),
      })),
      ...(selRow?.field || selRec
        ? [
            {
              label: "Copy value",
              run: () =>
                copy(
                  selRow
                    ? (selRow.old || "—") + " → " + (selRow.new || "—")
                    : keysOf(selRec.fields)
                        .map((k) => selRec.fields[k])
                        .filter(Boolean)
                        .join(" / "),
                ),
            },
          ]
        : []),
    ];
  }
  function dismiss() {
    if (busy) return;
    if (modal) setModal("");
    else if (form) {
      setForm(null);
      requestAnimationFrame(() => document.getElementById("bCorr")?.focus());
    } else if (marking) setMarking(false);
    else if (err) setError("");
    else setSel(null);
  }
  function evidence() {
    if (!sel) return;
    viewer.current?.reveal(sel, true);
    const ev = document.getElementById("ev");
    ev?.scrollIntoView({ block: "nearest" });
    ev?.focus({ preventScroll: true });
  }
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const text = (k: string) => String(f.get(k) ?? "").trim();
    const fields = Object.fromEntries(
      Object.keys(form.fields).map((k) => [k, text(k)]),
    );
    const mode: string = form.mode,
      valued = mode === "edit" || mode === "add";
    if (
      !text("reviewer") ||
      !text("reason") ||
      (valued && !Object.values(fields).some(Boolean))
    ) {
      setFormErr(
        valued
          ? "Value, reviewer and reason are all required."
          : "Reviewer and reason are both required.",
      );
      e.currentTarget
        .querySelector<HTMLElement>(
          "input:placeholder-shown,textarea:placeholder-shown",
        )
        ?.focus();
      return;
    }
    setBusy(true);
    setFormErr("");
    try {
      localStorage.engineer = text("reviewer");
      const who = { reviewer: text("reviewer"), reason: text("reason") };
      const [path, method, body] = (
        {
          add: [
            "sheets/" + form.sheet + "/records",
            "POST",
            { box: form.box, kind: form.kind, fields },
          ],
          edit: [
            "records/" + form.id,
            "PATCH",
            { version: form.version, fields },
          ],
          confirm: [
            "records/" + form.id + "/confirm",
            "POST",
            { version: form.version },
          ],
          source: [
            "records/" + form.id + "/anchors",
            "POST",
            { sheet: current.id, box: form.box },
          ],
          unsource: [
            "records/" + form.id + "/anchors/" + form.index,
            "DELETE",
            {},
          ],
        } as Record<string, [string, string, object]>
      )[mode];
      const saved = await api(path, json(method, { ...body, ...who }));
      await load(project);
      setForm(null);
      if (mode === "add") setSel("r" + saved.id);
      setFlash(form.id ?? saved.id);
      setMsg(
        FORMS[mode].title + " saved to History (" + (history.length + 1) + ")",
      );
    } catch (e: any) {
      setFormErr(String(e.message));
    } finally {
      setBusy(false);
    }
  }
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      const name = String(f.get("project")).trim();
      if (!name || name.includes("/"))
        throw Error("Enter a project name without slashes");
      const body = new FormData();
      for (const side of ["first", "second"])
        for (const file of f.getAll(side) as File[]) {
          if (!file.name) continue;
          if (!file.size)
            throw Error(
              "Empty file · " + file.name + ". Select a readable drawing.",
            );
          body.append(side === "first" ? "files" : "second", file);
        }
      await api("projects/" + encodeURIComponent(name) + "/revisions", {
        method: "POST",
        body,
      });
      open(name);
      setModal("");
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  }
  const act = (run: Promise<any>, done?: string) =>
    run
      .then(() => {
        if (done) setMsg(done);
        setBump((n) => n + 1);
        return load(project);
      })
      .catch(fail);

  // Dialog focus: enter the form, keep Tab inside it, return to the opener.
  useEffect(() => {
    if (!modal) return;
    const origin = originRef.current;
    const dialog = document.querySelector<HTMLFormElement>(".dialog form")!;
    dialog.focus();
    const trap = (e: KeyboardEvent) => {
      if (e.key !== "Tab") return;
      const items = Array.from(
        dialog.querySelectorAll<HTMLElement>(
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
      const target = e.target as HTMLElement;
      if (e.key === "Escape") {
        dismiss();
        return;
      }
      if (
        modal ||
        e.altKey ||
        e.metaKey ||
        e.ctrlKey ||
        /INPUT|SELECT|TEXTAREA/.test(target.tagName)
      )
        return;
      const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (step) {
        if (!nav.length) return;
        e.preventDefault();
        move(step);
      } else if (e.key === "Enter" && !target.closest("button,a")) {
        e.preventDefault();
        evidence();
      } else {
        const run: Record<string, () => void> = {
          KeyO: () => !single && show("overlay"),
          KeyS: () => !single && show("split"),
          KeyA: () => !single && show("a"),
          KeyB: () => !single && show("b"),
          KeyF: () => viewer.current?.fit(),
          KeyI: () => setModal("import"),
          KeyE: () => current && !pending && setModal("export"),
          KeyC: () => edit(),
          KeyH: () => document.getElementById("sheet")?.focus(),
          Equal: () => viewer.current?.zoom(1.25),
          Minus: () => viewer.current?.zoom(0.8),
        };
        if (run[e.code]) {
          e.preventDefault();
          originRef.current = document.activeElement as HTMLElement;
          run[e.code]();
        }
      }
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });
  useEffect(() => {
    // Keep the selected row inside the grid viewport only.
    const gw = document.getElementById("gridwrap"),
      row = gw?.querySelector<HTMLElement>("tr.sel");
    if (!gw || !row || gw.scrollHeight <= gw.clientHeight) return;
    const top = row.offsetTop - 24,
      bottom = row.offsetTop + row.offsetHeight;
    if (top < gw.scrollTop) gw.scrollTop = top;
    else if (bottom > gw.scrollTop + gw.clientHeight)
      gw.scrollTop = bottom - gw.clientHeight;
  }, [sel, activeTab]);
  useEffect(() => {
    if (form)
      document
        .querySelector<HTMLInputElement>(
          (selRow?.field ? "#f-" + selRow.field + "," : "") +
            "form.corr input, form.corr select",
        )
        ?.select?.();
    // The form opens below the evidence, which may fill the panel.
    document.getElementById("form")?.scrollIntoView?.({ block: "nearest" });
  }, [form?.mode, form?.id]);

  const trProps = (key: string) => ({
    className:
      "row" +
      (sel === key ? " sel" : "") +
      (flash &&
      (key === "r" + flash ||
        rows.some((r: any) => r.key === key && r.src?.id === flash))
        ? " saved"
        : ""),
    onAnimationEnd: () => setFlash(null),
    "aria-selected": sel === key,
    onClick: () => {
      pick(key);
      // Rows are not focusable. Move focus to the grid so Enter opens the evidence.
      document.getElementById("gridwrap")?.focus({ preventScroll: true });
    },
    onDoubleClick: evidence,
    onContextMenu: (e: React.MouseEvent) => openMenu(e, key),
  });
  const actCell = (key: string, label: string, rec: any) => (
    <td className="act" onDoubleClick={(e) => e.stopPropagation()}>
      {rec && (
        <button
          className="tw"
          title="Correct value"
          aria-label={"Correct " + label}
          onClick={(e) => {
            e.stopPropagation();
            if (form && key === sel) return;
            pick(key);
            edit("edit", {}, rec);
          }}
        >
          <I n="pencil" />
        </button>
      )}
      <button
        className="tw"
        title="More actions"
        aria-haspopup="menu"
        aria-label={"Actions for " + label}
        onClick={(e) => openMenu(e, key)}
      >
        <I n="dots" />
      </button>
    </td>
  );
  const stCell = (s: string) => (
    <td className={s === "review" ? "review" : ""}>
      <Status s={s} />
    </td>
  );
  const changeCell = (cs?: any[]) => (
    <td>
      {cs?.length ? cs.map((c) => c.n + " · " + c.field).join(", ") : none}
    </td>
  );
  function changesGrid() {
    if (!diff)
      return (
        <p className="empty">
          {cur?.status === "confirm"
            ? "Confirm that these two sheets belong together to list their changes."
            : waiting
              ? unread(waiting, "changes")
              : "Waiting for the comparison."}
        </p>
      );
    if (!rows.length && !diff.ocr_discrepancies?.length)
      return (
        <p className="empty">
          No changes detected{!diff.aligned ? " in records" : ""} on this sheet.
        </p>
      );
    const tr = (r: any) => (
      <tr key={r.key} {...trProps(r.key)}>
        <td className="mono">{r.n}</td>
        {stCell(r.status)}
        <td>
          {r.type}
          {r.repeat && <span className="muted"> · repeat</span>}
        </td>
        <td>{r.kind}</td>
        <td>{r.record}</td>
        <td>{r.field}</td>
        <td className="mono l va">{r.old || "—"}</td>
        <td className="mono l vb">{r.new || "—"}</td>
        <td className="mono">{box3(r.a) || none}</td>
        <td className="mono">{box3(r.b) || none}</td>
        {actCell(r.key, r.n + " " + r.record, r.src)}
      </tr>
    );
    const geo = rows.filter((r: any) => r.g),
      rec = rows.filter((r: any) => !r.g),
      noise = diff.ocr_discrepancies || [];
    return (
      <table>
        <thead>
          <tr>
            <th className="r">#</th>
            <th>Status</th>
            <th>Type</th>
            <th>Kind</th>
            <th className="w">Record</th>
            <th>Field</th>
            <th>Rev A</th>
            <th>Rev B</th>
            <th className="r">Box A</th>
            <th className="r">Box B</th>
            <th className="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr className="grp">
            <td colSpan={11}>
              Geometry
              <span>
                {diff.aligned
                  ? geo.length + " changes"
                  : "withheld · alignment uncertain"}
              </span>
            </td>
          </tr>
          {geo.map(tr)}
          <tr className="grp">
            <td colSpan={11}>
              Records<span>{rec.length} changes · old and new values</span>
            </td>
          </tr>
          {rec.map(tr)}
          {noise.length > 0 && (
            <tr className="grp">
              <td colSpan={11}>
                Read differences on unchanged pixels
                <span>{noise.length} · not counted as changes</span>
              </td>
            </tr>
          )}
          {noise.map((c: any) => (
            <tr
              key={"n" + c.source}
              className="row"
              onClick={() => openRecord(c.source)}
            >
              <td />
              <td className="review">
                <Status s="review" />
              </td>
              <td>Read differs</td>
              <td>{c.kind}</td>
              <td>
                <button className="link" onClick={() => openRecord(c.source)}>
                  View source
                </button>
              </td>
              <td>{c.field}</td>
              <td className="mono l">{c.old || "—"}</td>
              <td className="mono l">{c.new || "—"}</td>
              <td className="mono">{box3(c.a) || none}</td>
              <td className="mono">{box3(c.b) || none}</td>
              <td className="act" />
            </tr>
          ))}
        </tbody>
      </table>
    );
  }
  function recordsGrid() {
    if (!current) return null;
    if (current.state !== "done")
      return <p className="empty">{unread(current, "records")}</p>;
    if (!records.length)
      return (
        <p className="empty">
          {query.trim()
            ? "No matches. Try a different filter."
            : "No records detected here. Use Add " +
              (activeTab === "bom" ? "BOM row" : "field") +
              " to mark one on the drawing."}
        </p>
      );
    const was = (cs: any[] | undefined, field?: string) =>
      (cs || [])
        .filter((c) => !field || c.field === field)
        .map((c) => (field ? "" : c.field + " ") + (c.old || "—"))
        .join(", ");
    const method = (r: any) =>
      r.method === "Manual" ? "Manual" : r.version ? "Edited" : r.method;
    if (activeTab === "bom")
      return (
        <table>
          <thead>
            <tr>
              <th>Item</th>
              <th className="w">Name</th>
              <th className="r">Qty</th>
              <th>Material</th>
              <th>Rev A value</th>
              <th>Change</th>
              <th>Status</th>
              <th>Method</th>
              <th className="r">Box {S}</th>
              <th className="act">Actions</th>
            </tr>
          </thead>
          <tbody>
            {records.map(({ r, depth, kids }: any) => {
              const cs = side === "b" ? changeOf.get(r.id) : undefined,
                f = r.fields,
                hit = (k: string) =>
                  cs?.some((c) => c.field === k) ? " vb" : "";
              return (
                <tr key={r.id} {...trProps("r" + r.id)}>
                  <td>
                    <span
                      className={"tree" + (depth ? " child" : "")}
                      style={{ marginLeft: depth * 14 }}
                    >
                      {kids && (
                        <button
                          className="tw"
                          aria-expanded={!closed.has(r.id)}
                          aria-label={"Item " + f.item + " sub-items"}
                          onClick={(e) => {
                            e.stopPropagation();
                            const next = new Set(closed);
                            if (!next.delete(r.id)) next.add(r.id);
                            setClosed(next);
                          }}
                        >
                          <I n="caret" />
                        </button>
                      )}
                      <span className="mono">{f.item}</span>
                    </span>
                  </td>
                  <td>
                    {f.name}
                    {cloudRows[r.id] && (
                      <span className="muted">
                        {" "}
                        · Gemini · {cloudRows[r.id].name} · Qty{" "}
                        {cloudRows[r.id].qty}
                      </span>
                    )}
                  </td>
                  <td className={"mono" + hit("qty")}>{f.qty}</td>
                  <td className={hit("material").trim()}>{f.material}</td>
                  <td className={"mono l" + (cs ? " va" : "")}>{was(cs)}</td>
                  {changeCell(cs)}
                  {stCell(statusOf(r))}
                  <td>{method(r)}</td>
                  <td className="mono">{box3(r.box)}</td>
                  {actCell("r" + r.id, recordLabel(r), r)}
                </tr>
              );
            })}
          </tbody>
        </table>
      );
    const line = ({ r }: any) => {
      const cs = side === "b" ? changeOf.get(r.id) : undefined,
        k = Object.keys(r.fields)[0];
      return (
        <tr key={r.id} {...trProps("r" + r.id)}>
          <td>{k}</td>
          <td>{r.kind === "title" ? "title" : r.detail?.type || "callout"}</td>
          <td className={"mono l" + (cs ? " vb" : "")}>{r.fields[k]}</td>
          <td className={"mono l" + (cs ? " va" : "")}>{was(cs, k)}</td>
          {changeCell(cs)}
          {stCell(statusOf(r))}
          <td>{method(r)}</td>
          <td className="mono">{box3(r.box)}</td>
          {actCell("r" + r.id, recordLabel(r), r)}
        </tr>
      );
    };
    const title = records.filter(({ r }: any) => r.kind === "title"),
      call = records.filter(({ r }: any) => r.kind !== "title");
    return (
      <table>
        <thead>
          <tr>
            <th>Field</th>
            <th>Type</th>
            <th className="w">Value</th>
            <th>Rev A value</th>
            <th>Change</th>
            <th>Status</th>
            <th>Method</th>
            <th className="r">Box {S}</th>
            <th className="act">Actions</th>
          </tr>
        </thead>
        <tbody>
          {title.length > 0 && (
            <tr className="grp">
              <td colSpan={9}>
                Title block<span>{title.length} fields</span>
              </td>
            </tr>
          )}
          {title.map(line)}
          {call.length > 0 && (
            <tr className="grp">
              <td colSpan={9}>
                Callouts<span>{call.length} fields · with type</span>
              </td>
            </tr>
          )}
          {call.map(line)}
        </tbody>
      </table>
    );
  }
  function historyGrid() {
    if (!history.length)
      return (
        <p className="empty">
          No corrections yet. Select a record, choose Correct value and save to
          start the history.
        </p>
      );
    return (
      <table>
        <thead>
          <tr>
            <th>Time (UTC)</th>
            <th>Reviewer</th>
            <th>Source</th>
            <th>Field</th>
            <th>Old</th>
            <th>New</th>
            <th className="w">Reason</th>
            <th>Open</th>
          </tr>
        </thead>
        <tbody>
          {history.flatMap((h: any) => {
            const old = JSON.parse(h.old),
              now = JSON.parse(h.new);
            const changed = Object.keys(now).filter((k) => old[k] !== now[k]);
            // A review step that leaves the value as it is.
            return (h.action === "edit" ? changed : [""]).map((k) => (
              <tr
                key={h.id + k}
                className="row"
                onContextMenu={(e) =>
                  openMenu(e, null, {
                    record: h.record,
                    text: k ? now[k] : Object.values(now).join(" / "),
                  })
                }
              >
                <td className="mono l">{h.at}</td>
                <td>{h.reviewer}</td>
                <td>
                  {h.source_name} · page {h.page + 1} · revision{" "}
                  {rev(h.revision)?.label || h.revision}
                </td>
                <td>{k || keysOf(now).join(", ")}</td>
                <td className={"mono l" + (k ? " va" : "")}>
                  {k ? (old[k] ?? "Added") : Object.values(now).join(" / ")}
                </td>
                {k ? (
                  <td className="mono l vb">{now[k]}</td>
                ) : (
                  <td>{ACTIONS[h.action]}</td>
                )}
                <td className="wrap">{h.reason}</td>
                <td>
                  <button className="link" onClick={() => openRecord(h.record)}>
                    View source
                  </button>
                </td>
              </tr>
            ));
          })}
        </tbody>
      </table>
    );
  }

  function correction() {
    if (form)
      return (
        <>
          <div className="sh">{FORMS[form.mode].title}</div>
          <form
            className="corr"
            id="form"
            key={form.mode + form.id}
            noValidate
            onSubmit={save}
          >
            {form.mode === "add" && form.kind !== "bom" && (
              <>
                <label htmlFor="fType">Field type</label>
                <select
                  id="fType"
                  value={Object.keys(form.fields)[0]}
                  onChange={(e) => {
                    const key = e.target.value,
                      fields = { [key]: Object.values(draft)[0] || "" };
                    setForm({
                      ...form,
                      fields,
                      kind: key === "text" ? "callout" : "title",
                    });
                    setDraft(fields);
                  }}
                >
                  {["text", ...TITLE_KEYS].map((k) => (
                    <option key={k} value={k}>
                      {k === "text" ? "Dimension or note" : cap(k)}
                    </option>
                  ))}
                </select>
              </>
            )}
            {keysOf(form.fields).map((k) => (
              <React.Fragment key={k}>
                <label htmlFor={"f-" + k}>{cap(k)}</label>
                <input
                  id={"f-" + k}
                  name={k}
                  className="mono"
                  autoComplete="off"
                  placeholder={form.mode === "add" ? "As printed" : " "}
                  value={draft[k] ?? ""}
                  onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}
                />
              </React.Fragment>
            ))}
            {cloudRows[form.id] && (
              <p className="hint">
                <b>Gemini suggestion · verify against crop</b>
                <br />
                {Object.values(cloudRows[form.id]).join(" / ")}{" "}
                <button
                  type="button"
                  className="link"
                  onClick={() => setDraft(cloudRows[form.id])}
                >
                  Copy to draft
                </button>{" "}
                <button
                  type="button"
                  className="link"
                  onClick={() => setDraft(form.fields)}
                >
                  Reset
                </button>
              </p>
            )}
            {suggestion && suggestion.id === form.id && (
              <p className="hint" role="status">
                Unverified · {suggestion.text}
              </p>
            )}
            {FORMS[form.mode].hint && (
              <p className="hint">{FORMS[form.mode].hint}</p>
            )}
            <label htmlFor="fRev">Reviewer</label>
            <input
              id="fRev"
              name="reviewer"
              placeholder="Initial and surname"
              autoComplete="off"
              defaultValue={localStorage.engineer || ""}
            />
            <label htmlFor="fWhy">Reason</label>
            <textarea
              id="fWhy"
              name="reason"
              placeholder="What the print shows"
            />
            {formErr && (
              <p className="err" role="alert">
                {formErr}
              </p>
            )}
            <div className="acts">
              <button className="btn primary" disabled={busy}>
                {FORMS[form.mode].save}
              </button>
              <button
                className="btn"
                type="button"
                onClick={() => setForm(null)}
              >
                Cancel
              </button>
            </div>
            {form.mode === "edit" &&
              (services?.vision_configured ? (
                <div className="acts">
                  <button
                    type="button"
                    className="btn"
                    disabled={reading}
                    onClick={() =>
                      askCloud(
                        "Send only the selected region to Gemini for transcription?",
                        () => {
                          setReading(true);
                          api("vision/" + form.id, { method: "POST" })
                            .then((r) => {
                              if (r.state === "done")
                                return setSuggestion({
                                  id: form.id,
                                  text: r.text,
                                });
                              setMsg(
                                "Cloud reading queued, retrying in " +
                                  Math.ceil(r.retry_in) +
                                  " s",
                              );
                              setTimeout(
                                () => load(project),
                                (r.retry_in + 3) * 1000,
                              );
                            })
                            .catch((e) => setFormErr(String(e.message)))
                            .finally(() => setReading(false));
                        },
                      )
                    }
                  >
                    {reading ? "Reading crop…" : "Suggest from crop · cloud"}
                  </button>
                </div>
              ) : (
                services?.vision_configured === false && (
                  <p className="hint">
                    Set GEMINI_API_KEY in .env and refresh for optional cloud
                    suggestions.
                  </p>
                )
              ))}
          </form>
        </>
      );
    if (selRow?.g)
      return (
        <p className="note">Geometry changes carry no read value to correct.</p>
      );
    if (!selRec)
      return <p className="note">No stored record to correct on this side.</p>;
    return (
      <div className="corr">
        <button className="btn" id="bCorr" onClick={() => edit()}>
          <span>
            <u>C</u>orrect value
          </span>
        </button>
        {!!selRec.flag && (
          <button className="btn" onClick={() => edit("confirm")}>
            Mark confirmed
          </button>
        )}
        {current?.id === selRec.sheet && (
          <button
            className="btn"
            aria-pressed={marking && anchorFor === selRec.id}
            title="Drag a box around a further place on this sheet that shows the same value"
            onClick={markSource}
          >
            Add source region
          </button>
        )}
      </div>
    );
  }
  const fig = (s: any, sideName: string, shown: number[], own?: number[]) => (
    <figure key={sideName}>
      <Crop
        sheet={s}
        box={shown}
        alt={"Source region on revision " + sideName}
      />
      <figcaption>
        {sideName && (
          <>
            <b>{sideName}</b> ·{" "}
          </>
        )}
        {s.source_name} · page {s.page + 1}
        <span className="mono">
          {own ? "box " + box3(own) : "no box, shown at box " + box3(shown)}
        </span>
      </figcaption>
    </figure>
  );
  function properties() {
    if (form?.mode === "add")
      return (
        <>
          <div className="ph">
            Properties{" "}
            <span>new {form.kind === "bom" ? "BOM row" : "field"}</span>
          </div>
          <dl>
            <dt>Sheet</dt>
            <dd>
              {S && S + " · "}
              {current.source_name} · page {current.page + 1}
            </dd>
            <dt>Box</dt>
            <dd className="mono">{box3(form.box)}</dd>
          </dl>
          <div className="sh">Evidence</div>
          <div className="ev">{fig(current, S, form.box, form.box)}</div>
          {correction()}
        </>
      );
    if (selRow) {
      const r = selRow;
      // Geometry shows the same site on both revisions. Record boxes follow their own text.
      const off = diff.offset || [0, 0],
        shift = (box: number[], by: number) =>
          box.map((v, i) => v + by * off[i % 2]),
        ea = r.a || shift(r.b, -1),
        eb = r.b || shift(r.a, 1);
      return (
        <>
          <div className="ph">
            Properties{" "}
            <span>
              change {r.n} of {rows.length}
            </span>
          </div>
          <dl>
            <dt>Status</dt>
            <dd className={r.status === "review" ? "review" : ""}>
              <Status s={r.status} />
            </dd>
            <dt>Kind</dt>
            <dd>
              {r.kind} · {r.type.toLowerCase()}
            </dd>
            <dt>Record</dt>
            <dd>{r.record}</dd>
            <dt>Field</dt>
            <dd>{r.field}</dd>
            <dt>Rev A</dt>
            <dd className="mono va">{r.old || "—"}</dd>
            <dt>Rev B</dt>
            <dd className="mono vb">{r.new || "—"}</dd>
            {r.meaning && (
              <>
                <dt>Meaning</dt>
                <dd>{r.meaning}</dd>
              </>
            )}
            <dt>Sheet</dt>
            <dd>{cur.label || sheetLabel(b)}</dd>
          </dl>
          <div className="sh">Evidence</div>
          <div
            className="ev"
            id="ev"
            tabIndex={-1}
            role="region"
            aria-label="Source comparison"
          >
            {fig(a, "A", ea, r.a)}
            {fig(b, "B", eb, r.b)}
          </div>
          {correction()}
        </>
      );
    }
    if (selRec) {
      const r = selRec,
        d = r.detail,
        parent = current.records.find((x: any) => x.id === r.parent)?.fields,
        hint = data.suggestions?.find((g: any) => g.record === r.id),
        s = statusOf(r);
      return (
        <>
          <div className="ph">
            Properties{" "}
            <span>
              {r.kind === "bom" ? "BOM row" : r.kind}
              {S && " · revision " + S}
            </span>
          </div>
          <dl>
            <dt>Status</dt>
            <dd className={s === "review" ? "review" : ""}>
              <Status s={s} />
            </dd>
            {keysOf(r.fields).map((k) => (
              <React.Fragment key={k}>
                <dt>{cap(k)}</dt>
                <dd className="mono">{r.fields[k] || "—"}</dd>
              </React.Fragment>
            ))}
            {d && (
              <>
                <dt>Type</dt>
                <dd>{d.type}</dd>
              </>
            )}
            {d?.nominal != null && (
              <>
                <dt>Limits</dt>
                <dd className="mono">{limits(d)}</dd>
              </>
            )}
            {(parent || r.fields.item?.includes(".")) && (
              <>
                <dt>Parent</dt>
                <dd>
                  {parent
                    ? parent.item + " · " + parent.name
                    : "unresolved · check item number"}
                </dd>
              </>
            )}
            <dt>Method</dt>
            <dd>
              {r.method}
              {r.method !== "Manual" &&
                " · original value · " +
                  keysOf(r.original)
                    .map((k) => r.original[k])
                    .join(" / ")}
            </dd>
            {changeOf.get(r.id) && side === "b" && (
              <>
                <dt>Change</dt>
                <dd>
                  {changeOf
                    .get(r.id)!
                    .map(
                      (c) => c.n + " · " + c.field + " was " + (c.old || "—"),
                    )
                    .join(", ")}
                </dd>
              </>
            )}
            {hint && (
              <>
                <dt>Cloud reading</dt>
                <dd>
                  {hint.state === "done"
                    ? "unverified · " + hint.text
                    : hint.state === "waiting"
                      ? "queued"
                      : hint.error || hint.state}
                </dd>
              </>
            )}
          </dl>
          <div className="sh">Evidence</div>
          <div className="ev" id="ev" tabIndex={-1}>
            <figure>
              <img alt="Original source region" src={"/api/crop/" + r.id} />
              <figcaption>
                {S && (
                  <>
                    <b>{S}</b> ·{" "}
                  </>
                )}
                {current.source_name} · page {current.page + 1}
                <span className="mono">box {box3(r.box)}</span>
              </figcaption>
            </figure>
            {(r.anchors || []).map((x: any, i: number) => {
              const s = sheets.find((s: any) => s.id === x.sheet);
              return (
                s && (
                  <figure key={i}>
                    <Crop
                      sheet={s}
                      box={x.box}
                      alt={"Source region " + (i + 2)}
                    />
                    <figcaption>
                      <b>Source {i + 2}</b> · {s.source_name} · page{" "}
                      {s.page + 1}
                      <span className="mono">box {box3(x.box)}</span>
                      <button
                        className="btn"
                        onClick={() => edit("unsource", { index: i })}
                      >
                        Remove source {i + 2}
                      </button>
                    </figcaption>
                  </figure>
                )
              );
            })}
          </div>
          {correction()}
        </>
      );
    }
    const summary = Object.entries(rc?.summary || {});
    return (
      <>
        <div className="ph">
          Properties <span>{left ? "comparison" : "single revision"}</span>
        </div>
        <dl>
          <dt>Project</dt>
          <dd>{project}</dd>
          {left > 0 && (
            <>
              <dt>Rev A</dt>
              <dd>{rev(left)?.name}</dd>
            </>
          )}
          <dt>Rev {left ? "B" : ""}</dt>
          <dd>{rev(right)?.name}</dd>
          <dt>Imported</dt>
          <dd className="mono">{rev(right)?.created.slice(0, 16)}</dd>
          {cur && (
            <>
              <dt>Sheet</dt>
              <dd>
                {[a && "A page " + (a.page + 1), b && "B page " + (b.page + 1)]
                  .filter(Boolean)
                  .join(" · ")}
              </dd>
            </>
          )}
          {cur?.basis && (
            <>
              <dt>Paired by</dt>
              <dd>{cur.basis}</dd>
            </>
          )}
          {summary.map(([k, v]: any) => (
            <React.Fragment key={k}>
              <dt>{k}</dt>
              <dd className="mono">{v}</dd>
            </React.Fragment>
          ))}
        </dl>
        <p className="note">
          {left
            ? "Counts cover every sheet pair. " +
              (rc && !rc.complete
                ? "Some sheets are not read, paired or aligned yet, so a missing change is not proof of no change. "
                : "")
            : ""}
          Select a row in the grid or a box on the drawing to see its
          properties, evidence and correction form.
        </p>
        {services?.vision_configured && (
          <label className="check">
            <input
              type="checkbox"
              checked={!!data.assist}
              onChange={(e) => {
                const enabled = e.target.checked;
                const apply = () =>
                  act(
                    api(
                      "projects/" + encodeURIComponent(project) + "/assist",
                      json("PUT", { enabled }),
                    ),
                    enabled ? "Cloud readings requested" : "Cloud readings off",
                  );
                if (enabled)
                  askCloud(
                    "Send the crops of uncertain regions in this project to Gemini? Readings stay unverified until you save a correction.",
                    apply,
                  );
                else apply();
              }}
            />
            Cloud readings for regions that need review
          </label>
        )}
      </>
    );
  }

  const done = sheets.filter((s: any) => s.state === "done").length;
  const slow = sheets.find(
    (s: any) => s.state !== "done" && s.state !== "failed",
  );
  const count = (id: string) =>
    id === "changes"
      ? rows.length
      : id === "history"
        ? history.length
        : (current?.records || []).filter((r: any) =>
            id === "bom" ? r.kind === "bom" : r.kind !== "bom",
          ).length;
  const sideSheets = (id: number) =>
    sheets.filter((s: any) => s.revision === id);
  const selText = selRow
    ? "Change " +
      selRow.n +
      " of " +
      rows.length +
      " · " +
      selRow.record +
      " · " +
      selRow.field +
      " · " +
      STATUS[selRow.status][1]
    : selRec
      ? recordLabel(selRec) + " · " + STATUS[statusOf(selRec)][1]
      : "Nothing selected";
  const notices =
    services?.ocr === false ||
    cur?.status === "confirm" ||
    (diff && !diff.aligned) ||
    (rc?.identical && left > 0) ||
    sheets.some((s: any) => s.state === "failed");
  const otherTheme = theme === "dark" ? "light" : "dark";
  const hold = (e: React.FocusEvent) => {
    originRef.current = e.target as HTMLElement;
  };
  return (
    <>
      <div className="app" onFocusCapture={hold} inert={!!modal}>
        <header className="bar">
          <div className="proj">
            <h1>Folio</h1>
            <select
              className="pick name"
              aria-label="Projects"
              value={project}
              onChange={(e) => open(e.target.value)}
            >
              {list.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            {revisions.length > 2 ? (
              [left, right].map((id, i) => (
                <React.Fragment key={i}>
                  {i === 1 && <I n="arrow" />}
                  <select
                    className="pick rev"
                    aria-label={"Revision " + (i ? "B" : "A")}
                    value={id}
                    onChange={(e) => {
                      setPair(
                        i ? [left, +e.target.value] : [+e.target.value, right],
                      );
                      reset();
                    }}
                  >
                    {revisions.map((r: any) => (
                      <option
                        key={r.id}
                        value={r.id}
                        disabled={r.id === (i ? left : right)}
                      >
                        {(i ? "B" : "A") + " · " + r.name}
                        {revisions.some(
                          (x: any) => x.id !== r.id && x.name === r.name,
                        )
                          ? " · #" + r.id
                          : ""}
                      </option>
                    ))}
                  </select>
                </React.Fragment>
              ))
            ) : left ? (
              <span
                className="pair"
                aria-label="Revision A to revision B"
                title={rev(left)?.name + " to " + rev(right)?.name}
              >
                A <I n="arrow" /> B
              </span>
            ) : null}
          </div>
          <button className="btn" onClick={() => setModal("import")}>
            <span>
              <u>I</u>mport
            </span>
          </button>
          <button
            className="btn"
            disabled={!current || !!pending}
            onClick={() => setModal("export")}
          >
            <span>
              <u>E</u>xport report
            </span>
          </button>
          <button
            className="btn"
            title="Inspect a STEP model"
            onClick={() => setModal("model")}
          >
            STEP
          </button>
          <span className="sep" />
          {!single && (
            <div className="seg" role="group" aria-label="View">
              {["overlay", "split", "a", "b"].map((v) => (
                <button
                  key={v}
                  className="btn"
                  disabled={v === "overlay" && !diff?.aligned}
                  aria-pressed={actual === v}
                  aria-label={
                    v.length === 1
                      ? "Revision " + v.toUpperCase() + " only"
                      : undefined
                  }
                  onClick={() => show(v)}
                >
                  <span>
                    <u>{v[0].toUpperCase()}</u>
                    {v.slice(1)}
                  </span>
                </button>
              ))}
            </div>
          )}
          {!single && <span className="sep" />}
          <div className="seg" role="group" aria-label="Zoom">
            <button
              className="btn icon"
              aria-label="Zoom out"
              onClick={() => viewer.current?.zoom(0.8)}
            >
              <I n="minus" />
            </button>
            <span className="zoomv">{zoom}%</span>
            <button
              className="btn icon"
              aria-label="Zoom in"
              onClick={() => viewer.current?.zoom(1.25)}
            >
              <I n="plus" />
            </button>
          </div>
          <button
            className="btn"
            aria-label="Fit drawing"
            onClick={() => viewer.current?.fit()}
          >
            <span>
              <u>F</u>it
            </span>
          </button>
          <button
            className="btn"
            aria-pressed={pins}
            title="Show or hide the numbered boxes"
            onClick={() => setPins(!pins)}
          >
            Boxes
          </button>
          <span className="sep" />
          <label className="lab">
            <span>
              S<u>h</u>eet
            </span>
            <select
              className="pick"
              id="sheet"
              value={Math.min(num, Math.max(0, entries.length - 1))}
              onChange={(e) => {
                reset();
                setNum(+e.target.value);
              }}
            >
              {entries.map((e: any, i: number) => (
                <option key={i} value={i}>
                  {e.label || sheetLabel(e.a || e.b)}
                  {" · "}
                  {e.status === "compared"
                    ? e.regions.length + e.changes.length + " changes"
                    : e.status === "single"
                      ? e.b.source_name + " page " + (e.b.page + 1)
                      : e.status === "confirm"
                        ? "confirm pair"
                        : e.status === "added"
                          ? "only in B"
                          : e.status === "removed"
                            ? "only in A"
                            : e.status === "failed"
                              ? "not read"
                              : "being read"}
                </option>
              ))}
            </select>
          </label>
          {b && !single && sideSheets(right).length > 1 && (
            <label className="lab">
              <span>B page</span>
              <select
                className="pick"
                aria-label="Paired B sheet"
                title="Choose the revision B sheet that belongs with this one. Your choice is kept."
                value={b.id}
                onChange={(e) => {
                  setSel(null);
                  setForm(null);
                  act(
                    api(
                      "pairings",
                      json("PUT", { a: a.id, b: +e.target.value }),
                    ),
                    "Sheet pair saved",
                  );
                }}
              >
                {sideSheets(right).map((s: any) => (
                  <option key={s.id} value={s.id}>
                    {s.page + 1} · sheet {sheetLabel(s)}
                    {sideSheets(right).some(
                      (x: any) => x.source_name !== s.source_name,
                    )
                      ? " · " + s.source_name
                      : ""}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            className="btn icon theme"
            title={"Switch to " + otherTheme + " theme"}
            aria-label={"Switch to " + otherTheme + " theme"}
            onClick={() => {
              document.documentElement.dataset.theme = otherTheme;
              localStorage.theme = otherTheme;
              setTheme(otherTheme);
            }}
          >
            <I n={theme === "dark" ? "sun" : "moon"} />
          </button>
        </header>
        <aside className="notices" aria-label="Notices" hidden={!notices}>
          {services?.ocr === false && (
            <p className="notice" role="status">
              Install Tesseract with English data for scans. Vector PDFs still
              work.
            </p>
          )}
          {cur?.status === "confirm" && (
            <p className="notice">
              Check the part and sheet IDs of this pair. They differ, repeat or
              are missing.
              <button
                className="btn"
                onClick={() =>
                  act(
                    api("pairings", json("PUT", { a: a.id, b: b.id })),
                    "Sheet pair confirmed",
                  )
                }
              >
                Confirm pair
              </button>
            </p>
          )}
          {diff && !diff.aligned && (
            <p className="notice" role="status">
              Alignment uncertain. Visual changes withheld. Record changes are
              still listed.
            </p>
          )}
          {rc?.identical && left > 0 && (
            <p className="notice" role="status">
              Both revisions hold the same files, so nothing can differ.
            </p>
          )}
          {sheets
            .filter((s: any) => s.state === "failed")
            .map((s: any) => (
              <p className="notice" key={s.id}>
                {s.source_name} page {s.page + 1} could not be read after{" "}
                {s.attempt} attempts · {s.error}
                <button
                  className="btn"
                  onClick={() =>
                    act(
                      api("retry/" + s.id, { method: "POST" }),
                      "Reading again",
                    )
                  }
                >
                  Retry
                </button>
              </p>
            ))}
        </aside>
        <main
          className="main"
          style={{ "--gridh": gridh + "px" } as React.CSSProperties}
        >
          {current ? (
            <Viewer
              ref={viewer}
              a={a}
              b={b}
              solo={!left}
              view={actual}
              diff={diff}
              marks={extra.length ? [...marks, ...extra] : marks}
              sel={sel}
              onPick={pick}
              onMenu={openMenu}
              marking={marking}
              onRegion={addRegion}
              onZoom={setZoom}
              onCursor={setXY}
            >
              {waiting && waiting.state !== "failed" && (
                <div className="notready" role="status">
                  <div>
                    <strong>
                      <I n="flag" />
                      {readState(waiting)}
                    </strong>
                    <p>
                      {waiting.source_name} page {waiting.page + 1}. Its records
                      and changes are listed when the read completes.
                    </p>
                  </div>
                </div>
              )}
            </Viewer>
          ) : (
            <section className="stage empty" role="status">
              {err ? "Drawing unavailable" : "Opening workspace…"}
            </section>
          )}
          <aside
            className={"props" + (reading ? " reading" : "")}
            aria-label="Properties"
          >
            {properties()}
          </aside>
          <div
            className="handle"
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize data grid"
            aria-valuenow={gridh}
            tabIndex={0}
            onPointerDown={(e) => {
              e.preventDefault();
              const el = e.currentTarget,
                from = e.clientY,
                h = gridh;
              el.setPointerCapture(e.pointerId);
              el.classList.add("drag");
              const size = (v: number) =>
                Math.max(100, Math.min(innerHeight - 260, v));
              el.onpointermove = (m) => setGridh(size(h + from - m.clientY));
              el.onpointerup = el.onlostpointercapture = () => {
                el.classList.remove("drag");
                el.onpointermove = null;
              };
            }}
            onKeyDown={(e) => {
              if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
              e.preventDefault();
              e.stopPropagation();
              setGridh(
                Math.max(
                  100,
                  Math.min(
                    innerHeight - 260,
                    gridh + (e.key === "ArrowUp" ? 24 : -24),
                  ),
                ),
              );
            }}
          />
          <section className="gridpane" aria-label="Data">
            <div className="tabs">
              <div role="tablist" style={{ display: "contents" }}>
                {[
                  ...(single ? [] : [["changes", "Changes"]]),
                  ["bom", "BOM"],
                  ["fields", "Fields"],
                  ["history", "History"],
                ].map(([id, label]) => (
                  <button
                    key={id}
                    className="tab"
                    role="tab"
                    aria-selected={activeTab === id}
                    onClick={() => tabs(id)}
                  >
                    {label} <span className="mono">{count(id)}</span>
                  </button>
                ))}
              </div>
              {(activeTab === "bom" || activeTab === "fields") && (
                <div className="tools">
                  {S && <span>Revision {S}</span>}
                  {marking && (
                    <span role="status">
                      Drag a box around the missing information on the drawing.
                    </span>
                  )}
                  {activeTab === "bom" &&
                    services?.vision_configured &&
                    current?.records.some(
                      (r: any) => r.method === "Table OCR",
                    ) && (
                      <button
                        className="btn"
                        disabled={reading}
                        onClick={() =>
                          askCloud(
                            "Send only the detected parts-table rows to Gemini? Suggestions remain separate until you save a correction.",
                            async () => {
                              setReading(true);
                              try {
                                const result = await api(
                                  "table/" + current.id,
                                  {
                                    method: "POST",
                                  },
                                );
                                setRows((old) => ({ ...old, ...result }));
                              } catch (e) {
                                fail(e);
                              } finally {
                                setReading(false);
                              }
                            },
                          )
                        }
                      >
                        {reading ? "Reading table…" : "Check table with Gemini"}
                      </button>
                    )}
                  {current?.state === "done" && (
                    <button
                      className="btn"
                      aria-pressed={marking}
                      onClick={markNew}
                    >
                      {marking
                        ? "Cancel selection"
                        : activeTab === "bom"
                          ? "Add BOM row"
                          : "Add field"}
                    </button>
                  )}
                  <input
                    className="field"
                    type="search"
                    placeholder="Filter records"
                    aria-label="Filter"
                    value={query}
                    onChange={(e) => {
                      setQuery(e.target.value);
                      setSel(null);
                      setForm(null);
                    }}
                  />
                </div>
              )}
            </div>
            <div
              className="gridwrap"
              id="gridwrap"
              tabIndex={0}
              role="tabpanel"
              aria-label={cap(activeTab) + " list"}
            >
              {activeTab === "changes"
                ? changesGrid()
                : activeTab === "history"
                  ? historyGrid()
                  : recordsGrid()}
            </div>
          </section>
          {menu && (
            <Menu
              key={menu.n}
              x={menu.x}
              y={menu.y}
              items={menuItems()}
              onClose={() => setMenu(null)}
            />
          )}
        </main>
        <footer className="status">
          <i
            className={"load" + (done < sheets.length ? " on" : "")}
            aria-hidden="true"
            style={{
              transform: `scaleX(${sheets.length ? done / sheets.length : 0})`,
            }}
          />
          <span>
            {done} of {sheets.length} sheets read
          </span>
          {slow && (
            <span className="warn">
              <I n="flag" />
              {readState(slow)}
            </span>
          )}
          <span className="cur" role="status">
            {selText}
          </span>
          {err && !modal ? (
            <span className="grow bad" role="alert">
              {err}
            </span>
          ) : (
            <span className="grow" role="status">
              {msg && (
                <span key={msg} className="msg">
                  {msg}
                </span>
              )}
            </span>
          )}
          <span className="hints" role="group" aria-label="Selection">
            {(
              [
                ["Up", "Previous row", !nav.length, () => move(-1)],
                ["Down", "Next row", !nav.length, () => move(1)],
                ["Enter", "Evidence", !sel, evidence],
                ["C", "Correct", !selRec || !!form, () => edit()],
                [
                  "Esc",
                  form || marking ? "Cancel edit" : "Clear selection",
                  busy || !(form || marking || err || sel),
                  dismiss,
                ],
              ] as [string, string, boolean, () => void][]
            ).map(([key, label, off, run]) => (
              <button key={key} type="button" disabled={off} onClick={run}>
                <kbd aria-hidden="true">{key}</kbd>
                {label}
              </button>
            ))}
          </span>
          <span className="rd xy">{xy || "x 0.000  y 0.000"}</span>
          <span className="rd">{zoom}%</span>
        </footer>
      </div>
      {modal && (
        <div
          className="shade"
          onMouseDown={(e) => {
            if (!busy && e.target === e.currentTarget) setModal("");
          }}
        >
          <div
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-label={
              modal === "import"
                ? "Import drawings"
                : modal === "export"
                  ? "Export report"
                  : modal === "cloud"
                    ? "Send to Gemini"
                    : "STEP inspection"
            }
            aria-describedby={modal === "cloud" ? "ask" : undefined}
          >
            <form
              onSubmit={modal === "import" ? submit : (e) => e.preventDefault()}
              tabIndex={-1}
            >
              <h2 className="ph">
                {modal === "import"
                  ? "Import drawings"
                  : modal === "export"
                    ? "Export report"
                    : modal === "cloud"
                      ? "Send to Gemini"
                      : "STEP inspection"}
                <button
                  type="button"
                  className="btn icon"
                  disabled={busy}
                  aria-label="Close"
                  onClick={() => setModal("")}
                >
                  <I n="x" />
                </button>
              </h2>
              {modal === "import" ? (
                <>
                  <p>
                    PDF, SVG, PNG, JPEG or TIFF · up to 50 sheets and 100 MB per
                    revision. Use an existing project name to append revisions.
                  </p>
                  <label>
                    Project
                    <input
                      type="text"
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
                  {["first", "second"].map((name) => (
                    <label key={name}>
                      {name === "first"
                        ? "First revision"
                        : "Second revision (optional)"}
                      <input
                        type="file"
                        name={name}
                        required={name === "first"}
                        accept=".pdf,.svg,.png,.jpg,.jpeg,.tif,.tiff"
                        multiple
                      />
                    </label>
                  ))}
                  {err && (
                    <p className="err" role="alert">
                      {err}
                    </p>
                  )}
                  <div className="acts">
                    <button className="btn primary" disabled={busy}>
                      {busy ? "Uploading…" : "Analyze drawings"}
                    </button>
                    <button
                      className="btn"
                      type="button"
                      onClick={() =>
                        demo()
                          .then(() => setModal(""))
                          .catch(fail)
                      }
                    >
                      Load fresh example
                    </button>
                  </div>
                </>
              ) : modal === "export" ? (
                <>
                  <p>Includes unverified findings and saved corrections.</p>
                  {cur?.status === "confirm" ? (
                    <p>Confirm the selected pair before exporting.</p>
                  ) : (
                    ["json", "csv", "html"].map((fmt) => (
                      <a
                        className="btn"
                        key={fmt}
                        href={
                          "/api/export/" +
                          encodeURIComponent(project) +
                          "/" +
                          fmt +
                          "?a=" +
                          (a?.id || 0) +
                          "&b=" +
                          (b?.id || 0)
                        }
                        download
                      >
                        {fmt === "csv"
                          ? "Bill of materials"
                          : fmt === "html"
                            ? "Current comparison"
                            : "Project and audit log"}
                        <span className="mono">{fmt.toUpperCase()}</span>
                      </a>
                    ))
                  )}
                </>
              ) : modal === "cloud" ? (
                <>
                  <p id="ask">{ask?.text}</p>
                  <div className="acts">
                    <button
                      type="button"
                      className="btn primary"
                      onClick={() => {
                        setModal("");
                        ask?.run();
                      }}
                    >
                      Send
                    </button>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setModal("")}
                    >
                      Cancel
                    </button>
                  </div>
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
    </>
  );
}
const Model = React.lazy(() => import("./Model"));
createRoot(document.getElementById("root")!).render(<App />);

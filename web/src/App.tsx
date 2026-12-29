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
import { Login } from "./Login";
import { dialog } from "./Dialog";
import { grids } from "./Grids";
import { propertiesPanel } from "./Properties";
import {
  FORMS,
  STATUS,
  api,
  blank,
  cap,
  json,
  keysOf,
  readState,
  recordLabel,
  recordStatus,
  sheetLabel,
  where,
} from "./lib";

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
    if (project) setTab("changes");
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
  const entries = useMemo(() => {
    const by = new Map<number, any>(sheets.map((s: any) => [s.id, s]));
    const of = (id: number) => sheets.filter((s: any) => s.revision === id);
    if (!left)
      return of(right).map((s: any) => ({ a: null, b: s, status: "single" }));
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
    document.getElementById("form")?.scrollIntoView?.({ block: "nearest" });
  }, [form?.mode, form?.id]);

  const shared = {
    history,
    closed,
    S,
    a,
    act,
    activeTab,
    anchorFor,
    ask,
    askCloud,
    b,
    busy,
    changeOf,
    cloudRows,
    cur,
    current,
    data,
    demo,
    diff,
    draft,
    edit,
    err,
    evidence,
    fail,
    flash,
    form,
    formErr,
    left,
    list,
    load,
    markSource,
    marking,
    modal,
    openMenu,
    openRecord,
    pick,
    project,
    query,
    rc,
    reading,
    records,
    rev,
    right,
    rows,
    save,
    sel,
    selRec,
    selRow,
    services,
    setClosed,
    setDraft,
    setFlash,
    setForm,
    setFormErr,
    setModal,
    setMsg,
    setReading,
    setSuggestion,
    sheets,
    side,
    statusOf,
    submit,
    suggestion,
    waiting,
  };
  const { changesGrid, recordsGrid, historyGrid } = grids(shared);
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
            title="Open the 3D model"
            onClick={() => setModal("model")}
          >
            3D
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
            {propertiesPanel(shared)}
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
      {modal && dialog(shared)}
    </>
  );
}
function Gate() {
  const [signed, setSigned] = useState<boolean>();
  useEffect(() => {
    fetch("/api/session").then(
      (r) => setSigned(r.ok),
      () => setSigned(false),
    );
  }, []);
  if (signed === undefined) return null;
  return signed ? <App /> : <Login done={() => setSigned(true)} />;
}
createRoot(document.getElementById("root")!).render(<Gate />);

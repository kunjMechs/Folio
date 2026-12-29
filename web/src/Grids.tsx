import React from "react";
import { I } from "./Viewer";
import {
  ACTIONS,
  Status,
  TITLE_KEYS,
  box3,
  keysOf,
  none,
  recordLabel,
  unread,
} from "./lib";

export function grids(app: any) {
  const {
    S,
    activeTab,
    changeOf,
    closed,
    cloudRows,
    cur,
    current,
    diff,
    edit,
    evidence,
    flash,
    form,
    history,
    openMenu,
    openRecord,
    pick,
    query,
    records,
    rev,
    rows,
    sel,
    setClosed,
    setFlash,
    side,
    statusOf,
    waiting,
  } = app;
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
      {cs?.length ? cs.map((c: any) => c.n + " · " + c.field).join(", ") : none}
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
                  cs?.some((c: any) => c.field === k) ? " vb" : "";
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
                            const next = new Set<number>(closed);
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
      call = records.filter(({ r }: any) => r.kind !== "title"),
      missing = TITLE_KEYS.slice(0, 7).filter(
        (k) => !title.some(({ r }: any) => k in r.fields),
      );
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
          {!query.trim() && title.length > 0 && missing.length > 0 && (
            <tr>
              <td colSpan={9} className="review">
                Not found on this sheet · {missing.join(", ")}
              </td>
            </tr>
          )}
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
            <th>Signed in as</th>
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
                <td>{h.account || none}</td>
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

  return { changesGrid, recordsGrid, historyGrid };
}

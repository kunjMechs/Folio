import React from "react";
import {
  Crop,
  FORMS,
  Status,
  TITLE_KEYS,
  api,
  box3,
  cap,
  json,
  keysOf,
  limits,
  sheetLabel,
} from "./lib";

export function propertiesPanel(app: any) {
  const {
    S,
    a,
    act,
    anchorFor,
    askCloud,
    b,
    busy,
    changeOf,
    cloudRows,
    cur,
    current,
    data,
    diff,
    draft,
    edit,
    form,
    formErr,
    left,
    load,
    markSource,
    marking,
    project,
    rc,
    reading,
    rev,
    right,
    rows,
    save,
    selRec,
    selRow,
    services,
    setDraft,
    setForm,
    setFormErr,
    setMsg,
    setReading,
    setSuggestion,
    sheets,
    side,
    statusOf,
    suggestion,
  } = app;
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
                      (c: any) =>
                        c.n + " · " + c.field + " was " + (c.old || "—"),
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

  return properties();
}

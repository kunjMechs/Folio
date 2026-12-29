import React from "react";
import { I } from "./Viewer";

const Model = React.lazy(() => import("./Model"));

export function dialog(app: any) {
  const {
    a,
    ask,
    b,
    busy,
    cur,
    demo,
    err,
    fail,
    list,
    modal,
    project,
    setModal,
    submit,
  } = app;
  return (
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
                : "3D model"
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
                  : "3D model"}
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
                PDF, SVG, DXF, PNG, JPEG, TIFF or STEP · up to 50 sheets and 100
                MB per revision, 25 MB per STEP model. Use an existing project
                name to append revisions.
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
                {list.map((x: string) => (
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
                    accept=".pdf,.svg,.dxf,.png,.jpg,.jpeg,.tif,.tiff,.step,.stp"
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
              <Model
                sheets={[a, b].flatMap((s: any, i) =>
                  s?.model ? [{ id: s.id, label: "Revision " + "AB"[i] }] : [],
                )}
              />
            </React.Suspense>
          )}
        </form>
      </div>
    </div>
  );
}

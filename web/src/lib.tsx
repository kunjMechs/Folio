import { I } from "./Viewer";

export const cap = (x: string) => x.charAt(0).toUpperCase() + x.slice(1);
export const number = (n: number) => String(n).padStart(2, "0");
export const box3 = (b?: number[] | null) =>
  b ? b.map((v) => v.toFixed(3)).join(" ") : null;
export const none = <span className="muted">none</span>;
export async function api(path: string, opt?: RequestInit) {
  const r = await fetch("/api/" + path, opt);
  if (r.status === 401) location.reload();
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
export const json = (method: string, body: any) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
export const sheetName = (s: any) =>
  s?.records.find((r: any) => r.fields.sheet)?.fields.sheet;
export const sheetLabel = (s: any) => sheetName(s) || "p" + (s.page + 1);
export const readState = (s: any) =>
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
export const unread = (s: any, what: string) =>
  s.state === "failed"
    ? "Sheet " + sheetLabel(s) + " could not be read. Retry it from the notice."
    : "Sheet " +
      sheetLabel(s) +
      " is being read. Its " +
      what +
      " are listed here when the read completes.";
export const limits = (d: any) =>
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
export const where = (b: number[]) =>
  (
    ["upper", "center", "lower"][Math.min(2, Math.floor((b[1] + b[3]) * 1.5))] +
    " " +
    ["left", "middle", "right"][Math.min(2, Math.floor((b[0] + b[2]) * 1.5))]
  ).replace("center middle", "center");
export const recordLabel = (r: any) =>
  r.kind === "bom"
    ? (r.fields.item + " " + r.fields.name).trim()
    : r.kind === "title"
      ? "Title block"
      : (r.fields.text || "").split(" ")[0] + " callout";
export const STATUS: Record<string, [string, string]> = {
  read: ["check", "As read"],
  detected: ["check", "Detected"],
  review: ["flag", "Needs review"],
  confirmed: ["check", "Confirmed"],
  corrected: ["pencil", "Corrected"],
};
export const FORMS: Record<
  string,
  { title: string; save: string; hint?: string }
> = {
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
export const ACTIONS: Record<string, string> = {
  confirm: "Confirmed as read",
  source_added: "Source region added",
  source_removed: "Source region removed",
};
export const recordStatus = (r: any, confirmed?: Set<number>) =>
  r?.flag
    ? "review"
    : r?.version > 0
      ? "corrected"
      : confirmed?.has(r?.id)
        ? "confirmed"
        : "read";
export function Status({ s }: { s: string }) {
  return (
    <span className="st">
      <I n={STATUS[s][0]} />
      {STATUS[s][1]}
    </span>
  );
}
export const ORDER = ["item", "name", "qty", "material"];
export const keysOf = (fields: Record<string, string>) =>
  Object.keys(fields).sort((x, y) => ORDER.indexOf(x) - ORDER.indexOf(y));
export const blank = {
  sheets: [],
  revisions: [],
  history: [],
  suggestions: [],
};
export const TITLE_KEYS = [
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

export function Crop({ sheet, box, alt }: any) {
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

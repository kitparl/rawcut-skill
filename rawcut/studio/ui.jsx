import React, { createContext, useContext, useEffect, useState } from "react";
import { createPortal } from "react-dom";
const icons = STUDIO_ICONS;
export const Studio = createContext(null),
  useStudio = () => useContext(Studio);
// Keep the count beside the page or tab name while filters stay local to each list.
export function ResultCount({ value }) {
  const { countTarget } = useStudio();
  return countTarget && value != null ? createPortal(String(value), countTarget) : null;
}
export function I({ n, size = 17 }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {icons[n]?.map(([k, a], i) => React.createElement(k, { ...a, key: i }))}
    </svg>
  );
}
export function B({ i, t, children, run, cls = "", ...rest }) {
  return (
    <button type="button" className={cls} title={t} aria-label={t} onClick={run} {...rest}>
      {i && <I n={i} />}
      {children}
    </button>
  );
}
export function Row({ children, cls = "" }) {
  return <div className={"row " + cls}>{children}</div>;
}
export function Title({ children, actions }) {
  return (
    <Row cls="between heading">
      <h2>{children}</h2>
      {actions}
    </Row>
  );
}
export const bytes = (x) =>
  x >= 1e9
    ? (x / 1e9).toFixed(1) + " GB"
    : x >= 1e6
      ? (x / 1e6).toFixed(1) + " MB"
      : Math.round(x / 1000) + " KB";
export const date = (x) =>
  x
    ? new Date(typeof x === "number" ? x * 1000 : x).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
export const version = (v) => (v ? "v" + String(v).padStart(3, 0) : "External");
export const dims = (f) => (f?.width ? f.width + " × " + f.height : "");
export const pad = (n) => String(n).padStart(2, "0");
export function stamp(t, short = false) {
  if (t == null) return "General";
  let cs = Math.round(t * 100);
  return (
    pad(Math.floor(cs / 6000)) + ":" + pad(Math.floor(cs / 100) % 60) + (short ? "" : "." + pad(cs % 100))
  );
}
export const label = (f) => version(f.version) + " · " + f.quality;
export const url = (f, mode = "file") => mode + "?id=" + encodeURIComponent(f.id);
export const nav = (...parts) => {
  location.hash = parts.map(encodeURIComponent).join("/");
};
export function readRoute() {
  try {
    return location.hash.slice(1).split("/").map(decodeURIComponent);
  } catch {
    return ["Home"];
  }
}
export const copy = (t) =>
  navigator.clipboard
    .writeText(t)
    .then(() => toast("Copied"))
    .catch(() => toast("Clipboard unavailable"));
export const toast = (t) => window.dispatchEvent(new CustomEvent("toast", { detail: t }));
export async function api(path, b) {
  let res = await fetch(
    path,
    b ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) } : {},
  );
  let r = await res.json();
  if (!res.ok) throw Error(r.error || "Studio unavailable");
  return r;
}
export const fail = (e) => toast(e.message);
export function useLoad(path, b = {}, key = "") {
  let [v, setV] = useState(null);
  useEffect(() => {
    let active = true;
    setV(null);
    api(path, b)
      .then((x) => active && setV(x))
      .catch(fail);
    return () => {
      active = false;
    };
  }, [path, JSON.stringify(b), key]);
  return v;
}
export function Empty({ children }) {
  return <div className="empty">{children || "No matches. Try changing the filters."}</div>;
}
export function Info({ data, title = "Details", open = false }) {
  return (
    <details open={open}>
      <summary>{title}</summary>
      <pre>{typeof data === "string" ? data : JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}
export function Select({ options, value, set, title = "Select", ...props }) {
  return (
    <select aria-label={title} title={title} value={value} onChange={(e) => set(e.target.value)} {...props}>
      {options.map((x) => {
        let [v, l] = Array.isArray(x) ? x : [x, x];
        return (
          <option key={v} value={v}>
            {l}
          </option>
        );
      })}
    </select>
  );
}
export function Thumb({ f, strip = false }) {
  let [hover, setHover] = useState(null);
  if (!f || f.missing || !["video", "audio", "image"].includes(f.kind))
    return (
      <div className="blank">
        <I n={f ? "file" : "clapperboard"} size={32} />
      </div>
    );
  let video = f.kind === "video",
    audio = f.kind === "audio";
  return (
    <div
      className={"thumb " + (audio ? "wave" : "")}
      onPointerMove={(e) => {
        if (video && e.pointerType === "mouse") {
          let r = e.currentTarget.getBoundingClientRect();
          setHover(Math.floor((16 * (e.clientX - r.x)) / r.width));
        }
      }}
      onPointerLeave={() => setHover(null)}
    >
      <img
        alt=""
        loading="lazy"
        src={url(f, audio ? "wave" : video && strip ? "strip" : "thumb")}
        onError={(e) => (e.target.hidden = true)}
      />
      {hover !== null && !strip && (
        <div
          className="scrub"
          style={{
            backgroundImage: "url(" + url(f, "strip") + ")",
            backgroundPosition: (100 * hover) / 15 + "% center",
          }}
        />
      )}
      {f.duration > 0 && <time>{stamp(f.duration, true)}</time>}
    </div>
  );
}
export function FileActions({ f }) {
  const { act, data } = useStudio();
  return (
    !f.missing && (
      <Row>
        <B i="copy" t="Copy path" run={() => copy(data.workspace + "/" + f.path)} />
        <B i="folder-open" t="Reveal in Finder" run={() => act("reveal", { file: f.id })} />
        <a title="Download" href={url(f) + "&download=1"} download={f.name}>
          <I n="download" />
        </a>
      </Row>
    )
  );
}
export function Viewer({ f, at = 0, videoRef, cls = "", auto = false }) {
  let [proxy, setProxy] = useState(false);
  if (f.kind === "image")
    return (
      <img
        className={cls}
        src={url(f)}
        onError={(e) => {
          e.target.onerror = null;
          if (!e.target.src.includes("thumb?")) e.target.src = url(f, "thumb");
        }}
      />
    );
  if (["video", "audio"].includes(f.kind)) {
    let Tag = f.kind;
    return (
      <Tag
        ref={videoRef}
        autoPlay={auto}
        className={cls}
        playsInline
        controls
        preload="metadata"
        src={url(f, proxy ? "proxy" : "file")}
        onLoadedMetadata={(e) => (e.target.currentTime = at)}
        onError={() => (proxy ? toast("Cannot decode preview") : setProxy(true))}
      />
    );
  }
  return <FileText f={f} />;
}
function FileText({ f }) {
  let val = useLoad("fileText", { file: f.id });
  return <pre>{val}</pre>;
}
export function Modal({ title, children, close, wide = false }) {
  let ref = React.useRef();
  useEffect(() => {
    ref.current.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "wide" : ""}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <section>
        <Title actions={<B i="x" t="Close" run={close} />}>{title}</Title>
        {children}
      </section>
    </dialog>
  );
}
export const shortcuts = [
  "Space · Play or pause",
  "J / K / L · Reverse, pause, play",
  "← / → · Step a frame",
  "Shift + arrow · Jump 5 seconds",
  "C · Comment",
  "I / O · Range start and end",
  "M · Mute",
  "F · Fullscreen",
  "⌘ Enter · Submit feedback",
  "⌘ K · Search & commands",
  "Esc · Close",
  "? · Shortcuts",
];

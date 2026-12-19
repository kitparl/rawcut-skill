import React, { useState, useEffect, useRef } from "react";
import {
  useStudio,
  ResultCount,
  toast,
  B,
  I,
  Row,
  Title,
  Select,
  Thumb,
  FileActions,
  Modal,
  Viewer,
  Info,
  Empty,
  date,
  bytes,
  label,
  version,
  dims,
  stamp,
  useLoad,
} from "./ui";
const buckets = ["Footage", "References", "Assets", "Global references", "Music", "SFX", "Stock_Assets"];
function entries(files) {
  return [...files].filter((x) => !x.name.startsWith("."));
}
export async function dropped(items) {
  async function walk(e) {
    if (!e) return [];
    if (e.isFile) return [await new Promise((ok, no) => e.file(ok, no))];
    let reader = e.createReader(),
      out = [];
    while (true) {
      let chunk = await new Promise((ok, no) => reader.readEntries(ok, no));
      if (!chunk.length) return out;
      for (let child of chunk) out.push(...(await walk(child)));
    }
  }
  return (await Promise.all([...items].map((i) => walk(i.webkitGetAsEntry?.())))).flat();
}
export function Upload({ visible, bucket, files }) {
  let { queue, setQueue, active, project, close, refresh, show } = useStudio(),
    [p, setP] = useState(""),
    [target, setTarget] = useState("Footage"),
    [pending, setPending] = useState([]),
    input = useRef(),
    folder = useRef(),
    xhr = useRef();
  useEffect(() => {
    if (visible) {
      setP(project?.name || active[0]?.name || "");
      setTarget(bucket);
      setPending(entries(files));
    }
  }, [visible]);
  let patch = (id, value) => setQueue((list) => list.map((x) => (x.id === id ? { ...x, ...value } : x)));
  useEffect(() => {
    if (xhr.current) return;
    let x = queue.find((x) => x.status === "Queued");
    if (!x) return;
    let r = (xhr.current = new XMLHttpRequest());
    r.open("POST", "upload?" + new URLSearchParams({ project: x.p, bucket: x.target, name: x.file.name }));
    r.responseType = "json";
    r.upload.onprogress = (e) => {
      if (e.lengthComputable)
        patch(x.id, {
          progress: Math.floor((e.loaded * 100) / e.total),
          status: e.loaded === e.total ? "Validating & ingesting" : "Uploading",
        });
    };
    function finish(status, error) {
      xhr.current = null;
      patch(x.id, { status, error });
      toast(x.file.name + " · " + (error || status));
      setTimeout(refresh, 300);
    }
    r.onload = () =>
      r.status === 200
        ? finish(r.response.duplicate ? "Duplicate" : r.response.path)
        : finish("Failed", r.response?.error || "Upload failed");
    r.onerror = () => finish("Failed", "Connection lost");
    r.onabort = () => finish("Cancelled");
    patch(x.id, { status: "Uploading" });
    r.send(x.file);
  }, [queue]);
  let count = queue.filter((x) =>
    ["Uploading", "Queued", "Validating & ingesting"].includes(x.status),
  ).length;
  if (!visible)
    return count ? (
      <B cls="queue" i="upload" run={() => show("upload", { bucket: "Footage", files: [] })}>
        {count} in queue
      </B>
    ) : null;
  const add = (e) => {
    setPending([...pending, ...entries(e.target.files)]);
    e.target.value = "";
  };
  return (
    <Modal title="Import media" close={close}>
      {!p ? (
        <B cls="primary" run={() => show("new")}>
          Create a project first
        </B>
      ) : (
        <>
          <Row>
            <Select
              options={[...new Set([p, ...active.map((x) => x.name)])]}
              value={p}
              set={setP}
              title="Project"
            />
            <Select options={buckets} value={target} set={setTarget} title="Destination" />
          </Row>
          <div
            className="drop"
            onDrop={async (e) => {
              e.preventDefault();
              e.stopPropagation();
              let list = entries(e.dataTransfer.files);
              let children = await dropped(e.dataTransfer.items);
              setPending([...pending, ...entries(children.length ? children : list)]);
            }}
          >
            <I n="upload" size={28} />
            <h3>Drop files or folders here</h3>
            <small>Folders import as individual files. Conflicts get a new name.</small>
            <Row>
              <B run={() => input.current.click()}>Choose files</B>
              <B run={() => folder.current.click()}>Choose folder</B>
            </Row>
            <input type="file" multiple hidden ref={input} onChange={add} />
            <input type="file" multiple webkitdirectory="" hidden ref={folder} onChange={add} />
          </div>
          {target.includes("eference") && (
            <p>Style study only. References stay separate from source footage.</p>
          )}
          {pending.length > 0 && (
            <>
              <small>
                {pending
                  .slice(0, 4)
                  .map((x) => x.name)
                  .join(", ")}
              </small>
              <Row cls="bar">
                <B
                  cls="primary"
                  run={() => {
                    setQueue((q) => [
                      ...q,
                      ...pending.map((file) => ({
                        id: crypto.randomUUID(),
                        p,
                        target,
                        file,
                        status: "Queued",
                        progress: 0,
                      })),
                    ]);
                    setPending([]);
                  }}
                >
                  Import {pending.length} files
                </B>
                <B run={() => setPending([])}>Clear</B>
              </Row>
            </>
          )}
        </>
      )}
      {queue.length > 0 && (
        <Title
          actions={
            <B
              run={() =>
                setQueue((q) =>
                  q.filter((x) =>
                    ["Uploading", "Queued", "Validating & ingesting", "Failed"].includes(x.status),
                  ),
                )
              }
            >
              Clear finished
            </B>
          }
        >
          Upload queue
        </Title>
      )}
      {queue.map((x) => (
        <div key={x.id} className="line">
          <Row cls="between">
            <strong>{x.file.name}</strong>
            {["Uploading", "Queued"].includes(x.status) ? (
              <B
                run={() =>
                  x.status === "Uploading" ? xhr.current.abort() : patch(x.id, { status: "Cancelled" })
                }
              >
                Cancel
              </B>
            ) : (
              ["Failed", "Cancelled"].includes(x.status) && (
                <B run={() => patch(x.id, { status: "Queued", error: "", progress: 0 })}>Retry</B>
              )
            )}
          </Row>
          <small>
            {x.error || x.status} · {x.progress}%
          </small>
          <progress value={x.progress} max="100" />
        </div>
      ))}
    </Modal>
  );
}
export function Library({ bucket, p }) {
  let { data, act, upload, show, watch, latest, open, active } = useStudio(),
    [q, setQ] = useState(""),
    [filter, setFilter] = useState("All"),
    [view, setView] = useState("Grid"),
    [sort, setSort] = useState("Recent"),
    [selected, setSelected] = useState([]),
    [limit, setLimit] = useState(48),
    [proj, setProj] = useState(""),
    [role, setRole] = useState("");
  let versions = bucket === "Versions",
    exports = bucket === "Exports",
    refs = bucket === "References",
    assets = bucket === "Assets",
    name = p?.name || proj;
  let list = data.files.filter(
    (f) =>
      (!name || f.project === name || !f.project || f.tags.selected?.includes(name)) &&
      (versions ? f.render : bucket === "Media Library" ? f.bucket !== "Exports" : f.bucket === bucket),
  );
  let roles = [...new Set(list.map((x) => x.role))].filter(Boolean);
  let checks = {
    All: () => true,
    ...(exports
      ? {
          "Final videos": (f) => f.render && f.quality === "Final",
          Previews: (f) => f.render && f.quality?.toLowerCase().includes("preview"),
          Subtitles: (f) => f.kind === "caption",
          Timelines: (f) => /\.(edl|otio)$/.test(f.name),
          "QC & licenses": (f) => /qc_report|license|credits|sources/i.test(f.name),
        }
      : {}),
    ...(assets
      ? {
          Generated: (f) => f.path.includes("/Generated/"),
          VFX: (f) => f.path.includes("/VFX/"),
          Overlays: (f) => /overlay/i.test(f.path),
        }
      : {}),
    Favourites: (f) => f.tags.favourite,
    Used: (f) => f.used.length,
    Unused: (f) => !f.used.length,
    Duplicates: (f) => f.duplicate,
    Missing: (f) => f.missing,
    ...Object.fromEntries([...new Set(list.map((f) => f.kind))].map((k) => [k, (f) => f.kind === k])),
  };
  list = list.filter(
    (f) =>
      (!role || f.role === role) &&
      (checks[filter] || checks.All)(f) &&
      [f.name, f.path, f.tags.tags, f.tags.title, f.tags.description]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  if (sort !== "Recent")
    list.sort((a, b) =>
      sort === "Name"
        ? a.name.localeCompare(b.name)
        : sort === "Size"
          ? b.size - a.size
          : (b.duration || 0) - (a.duration || 0),
    );
  let marked = data.files.filter((x) => selected.includes(x.id));
  let toggle = (f) =>
      setSelected(selected.includes(f.id) ? selected.filter((x) => x !== f.id) : [...selected, f.id]),
    inspect = (f) => show("file", { f });
  return (
    <>
      <ResultCount value={list.length} />
      {refs && <p>Study style and pacing here. References are never cleared for reuse by importing them.</p>}
      {refs && p?.style && <Info data={p.style} title="Reference analysis" />}
      <Row cls="bar libraryBar">
        <input value={q} placeholder="Search files or tags" onChange={(e) => setQ(e.target.value)} />
        {!p && (
          <Select options={[["", "All projects"], ...active.map((p) => p.name)]} value={proj} set={setProj} />
        )}
        <Select options={Object.keys(checks)} value={filter} set={setFilter} />
        <Select options={[["", "All roles"], ...roles]} value={role} set={setRole} />
        <Select options={["Recent", "Name", "Duration", "Size"]} value={sort} set={setSort} />
        <Row>
          {["Grid", "List", "Filmstrip"].map((v, i) => (
            <B
              i={["grid-2x2", "list", "film"][i]}
              key={v}
              t={v}
              cls={view === v ? "active" : ""}
              run={() => setView(v)}
            />
          ))}
        </Row>
        {!exports && !versions && (
          <Row cls="push">
            {assets && (
              <B i="audio-lines" run={() => show("sound")}>
                Sounds
              </B>
            )}
            {(assets || bucket === "Media Library" || bucket === "Footage") && (
              <B i="search" run={() => show("search")}>
                Stock & CLIP
              </B>
            )}
            {refs && name && (
              <B run={() => act("analyze", { project: name }, "Reference analysis complete")}>
                Analyze references
              </B>
            )}
            <B i="upload" cls="primary" run={() => upload(buckets.includes(bucket) ? bucket : "Footage")}>
              Import
            </B>
          </Row>
        )}
      </Row>
      {marked.length > 0 && (
        <Row cls="panel">
          <b>{marked.length} selected</b>
          <B run={() => setSelected([])}>Clear</B>
          <B
            run={async () => {
              for (let f of marked) await act("media", { file: f.id, favourite: true });
              setSelected([]);
            }}
          >
            Favourite
          </B>
          {marked.length === 2 && marked.every((x) => x.kind === "video") && (
            <B run={() => show("compare", { f: marked[0], render: marked[1] })}>Compare</B>
          )}
        </Row>
      )}
      {!list.length && (
        <Empty>
          {versions || exports
            ? "No matching outputs. Open AI Editor to create a preview."
            : "Import media or adjust filters to get started."}
        </Empty>
      )}
      <div className={view === "Grid" ? "grid mediaGrid" : "list " + (view === "Filmstrip" ? "strip" : "")}>
        {list.slice(0, limit).map((f) => {
          let v = p?.versions.find((x) => x.version === f.version),
            notes = data.comments.filter((c) => c.status !== "deleted" && c.render === f.path);
          return (
            <article
              key={f.id}
              className="card"
              onContextMenu={(e) => {
                e.preventDefault();
                if (!f.missing) inspect(f);
              }}
            >
              <button
                className="cardbtn"
                disabled={f.missing}
                onClick={(e) => (e.shiftKey ? toggle(f) : f.render ? watch(f) : inspect(f))}
              >
                <Thumb f={f} strip={view === "Filmstrip"} />
                <div className="cardbody">
                  <strong>
                    {f.tags.favourite ? "★ " : ""}
                    {f.tags.title || f.name}
                  </strong>
                  <small>
                    {f.missing ? "Missing · " : ""}
                    {f.duplicate ? "Duplicate · " : ""}
                    {f.render ? label(f) : f.role} · {bytes(f.size)} · {dims(f)}
                  </small>
                  <small>
                    {date(f.updated)}{" "}
                    {f.used.length ? "· Used in " + f.used.length : f.render ? "" : "· Unused"}
                  </small>
                  {f.render && (
                    <>
                      <small>
                        {v?.flags.user_approved ? "Approved · " : ""}QC{" "}
                        {f.qc == null ? "—" : f.qc ? "pass" : "fail"} · {notes.length} notes ·{" "}
                        {notes.filter((x) => x.status === "open").length} open
                      </small>
                      {v?.parent && (
                        <small>
                          From {version(v.parent)} · {v.instruction || "Revision"}
                        </small>
                      )}
                    </>
                  )}
                </div>
              </button>
              {!f.missing && (
                <>
                  <input
                    type="checkbox"
                    className="mark"
                    aria-label={"Select " + f.name}
                    checked={selected.includes(f.id)}
                    onChange={() => toggle(f)}
                  />
                  <Row cls="tools">
                    <B i="eye" t="Inspect" run={() => inspect(f)} />
                    {f.render && <B i="git-compare-arrows" t="Compare" run={() => show("compare", { f })} />}
                    <FileActions f={f} />
                  </Row>
                </>
              )}
              {v?.diff && <Info title="Revision details" data={v.diff} />}
            </article>
          );
        })}
      </div>
      {limit < list.length && <B run={() => setLimit(limit + 48)}>Show more</B>}
      {versions &&
        p.versions
          .filter((v) => !v.renders.length)
          .map((v) => (
            <p key={v.version}>
              {version(v.version)} · Timeline only · {date(v.created)} {v.instruction}
            </p>
          ))}
    </>
  );
}
export function Inspector({ f, at }) {
  let { close, active, show, latest, project, act, watch } = useStudio(),
    ref = useRef(),
    [name, setName] = useState(project?.name || f.project || active[0]?.name),
    [note, setNote] = useState(""),
    rights = useLoad("rights", { file: f.id });
  let video = f.kind === "video",
    audio = f.kind === "audio",
    reference = f.bucket === "References",
    preview = latest({ name });
  let save = (b) => act("media", { file: f.id, ...b }, "Saved");
  return (
    <Modal wide title={f.name} close={close}>
      <div className="inspector">
        <div>
          {audio && <Thumb f={f} />}
          {f.kind === "font" || f.name.endsWith(".pdf") ? (
            <p>Download or reveal this file in Finder.</p>
          ) : (
            <Viewer f={f} at={at} videoRef={ref} cls="viewer" />
          )}
          <Row cls="bar">
            <FileActions f={f} />
            {f.kind === "image" && (
              <B
                i="maximize"
                t="Fullscreen"
                run={() => document.querySelector("dialog .viewer").requestFullscreen()}
              />
            )}
            <B
              i="star"
              cls={f.tags.favourite ? "active" : ""}
              t="Favourite"
              run={() => save({ favourite: !f.tags.favourite })}
            />
            {f.render && <B run={() => watch(f)}>Review</B>}
            {reference && video && preview && (
              <B run={() => show("compare", { f: preview, render: f })}>Compare to render</B>
            )}
          </Row>
          <p>{f.path}</p>
          <p>
            {dims(f)}{" "}
            {f.width ? (f.width > f.height ? "Landscape" : f.width === f.height ? "Square" : "Portrait") : ""}{" "}
            {f.fps && f.fps + " fps"} · {f.codec} {f.channels && f.channels + " channels"} · {bytes(f.size)} ·{" "}
            {f.analysis}
          </p>
          <Info data={f.used} title={"Used in " + f.used.length + " versions"} />
          <Info data={rights} title="License & attribution" />
        </div>
        <div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              save(Object.fromEntries(new FormData(e.target)));
            }}
          >
            {["title", "tags", "description", "licenseNote"].map((k) => (
              <label key={k}>
                {k === "licenseNote" ? "License notes (informational)" : k}
                <textarea rows={k === "description" ? 3 : 1} name={k} defaultValue={f.tags[k]} />
              </label>
            ))}
            <B type="submit" cls="primary">
              Save details
            </B>
          </form>
          {reference && (
            <>
              <Title>Style study</Title>
              <Row>
                <Select options={active.map((x) => x.name)} value={name} set={setName} />
                <B
                  run={() =>
                    save({
                      selected: f.tags.selected?.includes(name)
                        ? f.tags.selected.filter((x) => x !== name)
                        : [...(f.tags.selected || []), name],
                    })
                  }
                >
                  {f.tags.selected?.includes(name) ? "Deselect" : "Use as reference"}
                </B>
              </Row>
              <textarea
                placeholder="What works at this moment?"
                value={note}
                onFocus={() => ref.current?.pause()}
                onChange={(e) => setNote(e.target.value)}
              />
              <B
                disabled={!note.trim()}
                run={async () => {
                  if (await save({ note, seconds: ref.current?.currentTime || 0 })) setNote("");
                }}
              >
                Add note at playhead
              </B>
              {f.tags.notes?.map((n, i) => (
                <B
                  key={i}
                  run={() => {
                    if (ref.current) ref.current.currentTime = n.seconds;
                  }}
                >
                  {stamp(n.seconds)} {n.text}
                </B>
              ))}
              <B run={() => act("analyze", { project: name }, "Analysis complete")}>
                Analyze project references
              </B>
              <Info data={active.find((x) => x.name === name)?.style} title="Analysis" />
            </>
          )}
        </div>
      </div>
    </Modal>
  );
}
export function Search() {
  let { project, active, data, act, close, show } = useStudio(),
    [p, setP] = useState(project?.name || active[0]?.name),
    [provider, setProvider] = useState("local"),
    [kind, setKind] = useState("video"),
    [q, setQ] = useState(""),
    [result, setResult] = useState(),
    [busy, setBusy] = useState(false),
    health = useLoad("doctor");
  let b = { project: p, kind, provider, query: q };
  return (
    <Modal title="Stock & semantic search" close={close} wide>
      <Row>
        <Select options={active.map((x) => x.name)} value={p} set={setP} />
        <Select options={["local", "pixabay", "pexels"]} value={provider} set={setProvider} />
        <Select options={["video", "image"]} value={kind} set={setKind} />
      </Row>
      <p>
        {provider === "local"
          ? "Offline CLIP · searches sampled frames"
          : provider + " · queries sent to provider on search"}
      </p>
      {health && !health.capabilities[provider === "local" ? "clip" : provider].available && (
        <p className="error">
          Unavailable ·{" "}
          {provider === "local" ? "Install vision models" : "Configure the API key and restart Studio"}
        </p>
      )}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setResult(await act("search", b));
          setBusy(false);
        }}
      >
        <Row>
          <input
            value={q}
            required
            placeholder="Person working on a laptop"
            onChange={(e) => setQ(e.target.value)}
          />
          <B disabled={busy || !p} type="submit" cls="primary">
            {busy ? "Searching…" : "Search"}
          </B>
        </Row>
      </form>
      {result?.sheet && <img className="full" src={"sheet?id=" + result.sheet} />}
      {result && (
        <p>
          {result.count} matches · {result.credit}
        </p>
      )}
      {result?.candidates.map((c) => (
        <Row cls="line" key={c.number}>
          #{c.number} {c.path || c.author} {c.at != null ? stamp(c.at) : c.tags}
          {c.path ? (
            <B
              run={() => {
                let f = data.files.find((x) => x.path === c.path);
                if (f) show("file", { f, at: c.at });
              }}
            >
              Preview
            </B>
          ) : (
            <B
              run={() =>
                act(
                  "fetch",
                  { ...b, provider: result.source, kind: result.type, asset: c.id },
                  "Added to shared stock",
                )
              }
            >
              Download
            </B>
          )}
        </Row>
      ))}
    </Modal>
  );
}
export function SoundBank() {
  let { close, act } = useStudio(),
    s = useLoad("sounds"),
    [duration, setDuration] = useState(3);
  return (
    <Modal title="Sound library" close={close}>
      {s?.library.map((x) => (
        <Row key={x.id} cls="line">
          {x.title} · {x.license}
          <B run={() => act("sound", { name: x.id }, "Installed in shared assets")}>Add</B>
        </Row>
      ))}
      <Title>Synthesize local sound</Title>
      <label>
        Seconds
        <input
          type="number"
          min=".1"
          max="120"
          step=".1"
          value={duration}
          onChange={(e) => setDuration(+e.target.value)}
        />
      </label>
      <Row>
        {s?.synth.map((name) => (
          <B key={name} run={() => act("sound", { name, synth: true, duration }, "Added to shared SFX")}>
            {name}
          </B>
        ))}
      </Row>
    </Modal>
  );
}

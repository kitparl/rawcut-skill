import React, { useState, useEffect, useRef } from "react";
import {
  useStudio,
  ResultCount,
  api,
  fail,
  toast,
  copy,
  I,
  B,
  Row,
  Title,
  Select,
  FileActions,
  Modal,
  Empty,
  Info,
  Thumb,
  stamp,
  date,
  label,
  version,
  useLoad,
  url,
} from "./ui";
const categories = [
  "General",
  "Typography",
  "Animation",
  "Pacing",
  "Audio",
  "Music",
  "Sound effects",
  "B-roll",
  "Colour",
  "Captions",
  "Transitions",
  "VFX",
  "Technical issue",
];
const priorities = ["Low", "Normal", "High", "Critical"];
const tools = {
  Pen: "pencil",
  Arrow: "move-up-right",
  Rectangle: "square",
  Circle: "circle",
  Text: "type",
  Highlight: "highlighter",
};
const fmt = (c) => stamp(c.seconds) + (c.end != null ? " – " + stamp(c.end) : "");
const md = (c) =>
  "**" +
  fmt(c) +
  " · " +
  c.priority +
  " · " +
  c.category +
  "**\n" +
  c.text +
  c.replies.map((x) => "\n> " + x.text).join("");
function paint(canvas, shapes, video) {
  let ctx = canvas.getContext("2d"),
    w = canvas.width,
    h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (video) ctx.drawImage(video, 0, 0, w, h);
  for (let { tool, color, points, text } of shapes) {
    let pts = points.map(([x, y]) => [x * w, y * h]),
      [x, y] = pts[0],
      [a, b] = pts.at(-1),
      s = Math.max(w, h) / 300;
    ctx.save();
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = s;
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.beginPath();
    if (tool === "Rectangle") ctx.rect(x, y, a - x, b - y);
    else if (tool === "Circle")
      ctx.ellipse((x + a) / 2, (y + b) / 2, Math.abs(x - a) / 2, Math.abs(y - b) / 2, 0, 0, Math.PI * 2);
    else if (tool === "Text") {
      ctx.font = "bold " + s * 9 + "px sans-serif";
      ctx.fillText(text, x, y);
    } else if (tool === "Arrow") {
      ctx.moveTo(x, y);
      ctx.lineTo(a, b);
      let theta = Math.atan2(b - y, a - x);
      for (let d of [-0.5, 0.5]) {
        ctx.moveTo(a, b);
        ctx.lineTo(a - 6 * s * Math.cos(theta + d), b - 6 * s * Math.sin(theta + d));
      }
    } else {
      if (tool === "Highlight") {
        ctx.globalAlpha = 0.45;
        ctx.lineWidth = s * 6;
      }
      ctx.moveTo(x, y);
      for (let pt of pts) ctx.lineTo(...pt);
    }
    ctx.stroke();
    ctx.restore();
  }
}
function Drawing({ video, f, shapes, draw, tool, color }) {
  let ref = useRef(),
    cur = useRef();
  useEffect(() => {
    paint(ref.current, shapes);
  }, [shapes]);
  let point = (e) => {
    let r = ref.current.getBoundingClientRect();
    return [(e.clientX - r.x) / r.width, (e.clientY - r.y) / r.height].map((x) =>
      Math.min(1, Math.max(0, x)),
    );
  };
  return (
    <canvas
      ref={ref}
      width={Math.round((1440 * f.width) / Math.max(f.width, f.height))}
      height={Math.round((1440 * f.height) / Math.max(f.width, f.height))}
      style={{ pointerEvents: tool ? "auto" : "none" }}
      onPointerDown={(e) => {
        video.current.pause();
        ref.current.setPointerCapture(e.pointerId);
        let text = tool === "Text" ? prompt("Label") : "";
        if (tool === "Text" && !text) return;
        cur.current = { tool, color, points: [point(e)], text };
        paint(ref.current, [...shapes, cur.current]);
      }}
      onPointerMove={(e) => {
        if (cur.current) {
          cur.current.points.push(point(e));
          paint(ref.current, [...shapes, cur.current]);
        }
      }}
      onPointerUp={() => {
        if (cur.current) {
          draw([...shapes, cur.current]);
          cur.current = null;
        }
      }}
    />
  );
}
export function Review({ f }) {
  const { data, renders, watch, project, show, act, modal } = useStudio();
  const video = useRef(),
    stage = useRef(),
    note = useRef(),
    reverse = useRef(),
    form = useRef(),
    rail = useRef();
  let [at, setAt] = useState(0),
    [playing, setPlaying] = useState(false),
    [speed, setSpeed] = useState(1),
    [volume, setVolume] = useState(1),
    [mute, setMute] = useState(false),
    [loop, setLoop] = useState(false),
    [theatre, setTheatre] = useState(false),
    [quality, setQuality] = useState("Original"),
    [zoom, setZoom] = useState(1),
    [range, setRange] = useState([]),
    [tool, setTool] = useState(""),
    [shapes, setShapes] = useState([]),
    [redo, setRedo] = useState([]),
    [color, setColor] = useState("#cdff51"),
    [pin, setPin] = useState(null),
    [general, setGeneral] = useState(false),
    [text, setText] = useState(""),
    [priority, setPriority] = useState("Normal"),
    [category, setCategory] = useState("General"),
    [panel, setPanel] = useState("Comments"),
    [saving, setSaving] = useState(false),
    [brief, setBrief] = useState(),
    [ready, setReady] = useState(false),
    [hover, setHover] = useState(),
    [side, setSide] = useState(false);
  const projectName = f.project,
    base = { project: projectName, file: f.id },
    dur = f.duration,
    fps = f.fps || 30,
    options = renders.filter((x) => x.project === f.project),
    comments = data.comments.filter((x) => x.render === f.path),
    qc = useLoad("qc", base, f.qc);
  const issues = Object.entries({
    ...qc?.detections,
    ...Object.fromEntries(
      (qc?.checks || []).filter((c) => c.measured?.ranges).map((c) => [c.name, c.measured.ranges]),
    ),
  }).flatMap(([name, items]) =>
    Array.isArray(items)
      ? items
          .map((v) => ({
            name,
            seconds: Array.isArray(v) ? v[0] : (v.start ?? v.seconds),
            end: Array.isArray(v) ? v[1] : v.end,
          }))
          .filter((v) => Number.isFinite(v.seconds))
      : [],
  );
  const seek = (x) => {
    if (x == null) return;
    video.current.currentTime = Math.max(0, Math.min(x, dur));
    setAt(video.current.currentTime);
  };
  const stop = () => {
    clearInterval(reverse.current);
    video.current.pause();
  };
  const toggle = () => {
    clearInterval(reverse.current);
    let v = video.current;
    v.paused ? v.play().catch(fail) : v.pause();
  };
  const step = (t) => {
    stop();
    seek(video.current.currentTime + t);
  };
  const full = () =>
    document.fullscreenElement ? document.exitFullscreen() : stage.current.requestFullscreen();
  const mark = (i) => {
    stop();
    let next = [...range];
    next[i] = video.current.currentTime;
    if (i === 1 && next[0] == null) next[0] = 0;
    if (next[1] != null && next[0] >= next[1]) {
      if (i === 0) next.length = 1;
      else return toast("Set the end after the range start");
    }
    setRange(next);
    setGeneral(false);
    setPin(null);
  };
  const reset = () => {
    setShapes([]);
    setRedo([]);
    setTool("");
    setPin(null);
    setRange([]);
    setGeneral(false);
    setText("");
    setCategory("General");
    setPriority("Normal");
  };
  const jump = (c) => {
    stop();
    seek(c.seconds);
    if (!text) {
      setShapes(c.drawing || []);
      setGeneral(false);
      setPin(null);
      setRange([]);
      setRedo([]);
    }
  };
  useEffect(() => () => clearInterval(reverse.current), []);
  useEffect(() => {
    const key = (e) => {
      if (modal) return;
      if (e.metaKey && e.key === "Enter" && e.target === note.current) {
        form.current?.requestSubmit();
        return;
      }
      if (e.target.matches("input,textarea,select,[contenteditable]") || e.metaKey || e.ctrlKey || e.altKey)
        return;
      let k = e.key.toLowerCase(),
        actions = {
          " ": toggle,
          k: stop,
          l: () => {
            stop();
            video.current.play().catch(fail);
          },
          j: () => {
            stop();
            reverse.current = setInterval(() => {
              if (video.current.currentTime <= 0) stop();
              else seek(video.current.currentTime - 0.1);
            }, 100);
          },
          arrowleft: () => step(e.shiftKey ? -5 : -1 / fps),
          arrowright: () => step(e.shiftKey ? 5 : 1 / fps),
          m: () => setMute(!mute),
          i: () => mark(0),
          o: () => mark(1),
          f: full,
          c: () => {
            stop();
            setPanel("Comments");
            setPin(video.current.currentTime);
            setTimeout(() => note.current?.focus());
          },
          escape: () => {
            setTool("");
            setTheatre(false);
            setSide(false);
          },
        };
      if (actions[k]) {
        e.preventDefault();
        actions[k]();
      }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  });
  async function submit(e) {
    e.preventDefault();
    if (saving || !text.trim()) return;
    let body = {
      ...base,
      text,
      priority,
      category,
      seconds: general ? null : (range[0] ?? pin ?? at),
      end: general ? null : (range[1] ?? null),
    };
    if (shapes.length) {
      if (video.current.seeking || Math.abs(body.seconds - video.current.currentTime) > 1 / fps)
        return toast("Seek to the annotated frame before saving");
      if (general) return toast("Attach drawings to a timestamp");
      let c = document.createElement("canvas"),
        canvas = stage.current.querySelector("canvas");
      c.width = canvas.width;
      c.height = canvas.height;
      paint(c, shapes, video.current);
      body.drawing = shapes;
      body.image = c.toDataURL();
    }
    setSaving(true);
    if (await act("comment", body, "Comment saved")) reset();
    setSaving(false);
  }
  const position = (e) => {
    let r = rail.current.getBoundingClientRect();
    return Math.max(0, Math.min(1, (e.clientX - r.x) / r.width)) * dur;
  };
  const time = general ? null : (range[0] ?? pin ?? at);
  async function prepare(pending) {
    let result = await act("brief", { ...base, pending }, pending ? "Ready for revision" : "Brief saved");
    if (result) {
      setBrief(result);
      setPanel("Brief");
    }
  }
  return (
    <div className={"review " + (theatre ? "theatre" : "")}>
      <Row cls="bar">
        <B i="panel-left" t="Versions panel" run={() => setSide(!side)} />
        <Select
          options={options.map((x) => [x.id, label(x) + " · " + x.name])}
          value={f.id}
          set={(id) => watch(options.find((x) => x.id === id))}
          title="Version"
        />
        <B
          i="git-compare-arrows"
          run={() => {
            stop();
            show("compare", { f });
          }}
        >
          Compare
        </B>
        <FileActions f={f} />
        {f.registered &&
          (project.versions.find((x) => x.version === f.version)?.flags.user_approved ? (
            <span className="badge">Approved</span>
          ) : (
            <B
              i="badge-check"
              run={() => {
                let confirmText = "Approve " + version(f.version);
                if (confirm("Approve and lock the plan and timeline for " + version(f.version) + "?"))
                  act("approve", { ...base, confirm: confirmText }, "Version locked");
              }}
            >
              Approve
            </B>
          ))}
        <B cls="primary push" run={() => prepare(false)}>
          Prepare Revision Brief
        </B>
      </Row>
      <div className="reviewLayout">
        {side && (
          <div className="versionSide">
            <h5>Renders</h5>
            {renders.map((x) => (
              <B cls={x.id === f.id ? "active" : ""} key={x.id} run={() => watch(x)}>
                {x.project} · {label(x)}
              </B>
            ))}
          </div>
        )}
        <div className="player">
          <div className="stage" ref={stage}>
            <div
              className="frame"
              style={{
                aspectRatio: f.width + "/" + f.height,
                width: "min(100%, " + (100 * f.width) / f.height + "cqh)",
              }}
            >
              <video
                ref={video}
                playsInline
                src={url(f, quality === "Proxy" ? "proxy" : "file")}
                muted={mute}
                loop={loop && range[1] == null}
                onClick={toggle}
                onDoubleClick={full}
                onPlay={() => {
                  setPlaying(true);
                  if (!text) {
                    setShapes([]);
                    setPin(null);
                  }
                  setTool("");
                }}
                onPause={() => setPlaying(false)}
                onLoadedMetadata={(e) => {
                  e.target.playbackRate = Number(speed);
                  e.target.volume = volume;
                  let c = JSON.parse(sessionStorage.jump || "null");
                  if (c?.render === f.path) {
                    delete sessionStorage.jump;
                    jump(c);
                  } else seek(at);
                  setReady(true);
                }}
                onError={() =>
                  quality === "Original"
                    ? (setQuality("Proxy"), setReady(false))
                    : toast("Proxy failed. Check processing jobs.")
                }
                onTimeUpdate={(e) => {
                  let v = e.target;
                  if (loop && range[1] != null && !v.paused && v.currentTime >= range[1]) seek(range[0] || 0);
                  if (zoom > 1 && rail.current && !v.paused) {
                    const scroll = rail.current.parentElement,
                      x = (v.currentTime / dur) * rail.current.clientWidth;
                    if (x < scroll.scrollLeft || x > scroll.scrollLeft + scroll.clientWidth)
                      scroll.scrollLeft = Math.max(0, x - scroll.clientWidth * 0.2);
                  }
                  setAt(v.currentTime);
                }}
              />
              <Drawing
                {...{ video, f, tool, color, shapes }}
                draw={(s) => {
                  setShapes(s);
                  setRedo([]);
                  setGeneral(false);
                  setPin(at);
                }}
              />
            </div>
            {!ready && (
              <div className="loading">
                {quality === "Proxy" ? "Generating playback proxy…" : "Loading render…"}
              </div>
            )}
          </div>
          <Row cls="drawbar">
            {Object.entries(tools).map(([k, i]) => (
              <B
                key={k}
                i={i}
                t={k}
                cls={tool === k ? "active" : ""}
                run={() => {
                  stop();
                  setTool(k === tool ? "" : k);
                  setPanel("Comments");
                }}
              />
            ))}
            <input
              aria-label="Drawing colour"
              type="color"
              value={color}
              onChange={(e) => setColor(e.target.value)}
            />
            <B
              i="undo-2"
              t="Undo drawing"
              disabled={!shapes.length}
              run={() => {
                setRedo([...redo, shapes.at(-1)]);
                setShapes(shapes.slice(0, -1));
              }}
            />
            <B
              i="redo-2"
              t="Redo drawing"
              disabled={!redo.length}
              run={() => {
                setShapes([...shapes, redo.at(-1)]);
                setRedo(redo.slice(0, -1));
              }}
            />
            <B
              i="trash"
              t="Clear drawing"
              run={() => {
                setShapes([]);
                setRedo([]);
              }}
            />
            <small className="push">
              {Math.floor(at * fps)} fr · {fps.toFixed(2)} fps
            </small>
          </Row>
          <Row cls="controls">
            <B i="skip-back" t="Back 5 seconds" run={() => step(-5)} />
            <B i="step-back" t="Previous frame" run={() => step(-1 / fps)} />
            <B i={playing ? "pause" : "play"} cls="primary" t="Play or pause" run={toggle} />
            <B i="step-forward" t="Next frame" run={() => step(1 / fps)} />
            <B i="skip-forward" t="Forward 5 seconds" run={() => step(5)} />
            <time>
              {stamp(at)} / {stamp(dur)}
            </time>
            <B i={mute ? "volume-x" : "volume-2"} t="Mute" run={() => setMute(!mute)} />
            <input
              aria-label="Volume"
              type="range"
              min="0"
              max="1"
              step=".01"
              value={volume}
              onChange={(e) => {
                setVolume(+e.target.value);
                video.current.volume = +e.target.value;
                setMute(false);
              }}
            />
            <Select
              options={[0.25, 0.5, 0.75, 1, 1.25, 1.5, 2].map((v) => [v, v + "×"])}
              title="Speed"
              value={speed}
              set={(v) => {
                setSpeed(v);
                video.current.playbackRate = +v;
              }}
            />
            <Select
              options={["Original", "Proxy"]}
              title="Playback quality"
              value={quality}
              set={(v) => {
                setReady(false);
                setQuality(v);
              }}
            />
            <B
              i="repeat"
              t="Loop video or selected range"
              cls={loop ? "active" : ""}
              run={() => {
                if (!loop && range.length) seek(range[0] || 0);
                setLoop(!loop);
              }}
            />
            <B i="monitor-play" t="Theatre mode" run={() => setTheatre(!theatre)} />
            <B i="maximize" t="Fullscreen" run={full} />
          </Row>
          <div className="scroll">
            <div
              className="rail"
              ref={rail}
              style={{ width: zoom * 100 + "%" }}
              onPointerDown={(e) => {
                stop();
                e.currentTarget.setPointerCapture(e.pointerId);
                seek(position(e));
              }}
              onPointerMove={(e) => {
                setHover(position(e));
                if (e.buttons === 1) seek(position(e));
              }}
              onPointerLeave={() => setHover(null)}
            >
              <img alt="Frame strip" src={url(f, "strip")} />
              {f.channels && <img alt="Waveform" src={url(f, "wave")} />}
              {range[0] != null && (
                <div
                  className="region"
                  style={{
                    left: (range[0] / dur) * 100 + "%",
                    width: (((range[1] ?? dur) - range[0]) / dur) * 100 + "%",
                  }}
                />
              )}
              {f.cuts?.map((x, i) => (
                <i key={i} className="cut" style={{ left: (x / dur) * 100 + "%" }} />
              ))}
              {[...comments.filter((x) => x.status !== "deleted" && x.seconds != null), ...issues].map(
                (c, i) => (
                  <button
                    key={i}
                    className={"marker " + (c.name ? "issue" : "")}
                    style={{ left: (c.seconds / dur) * 100 + "%" }}
                    title={fmt(c) + " " + (c.text || c.name)}
                    onPointerDown={(e) => e.stopPropagation()}
                    onClick={() => jump(c)}
                  />
                ),
              )}
              {hover != null && <time style={{ left: (hover / dur) * 100 + "%" }}>{stamp(hover)}</time>}
              <i className="playhead" style={{ left: (at / dur) * 100 + "%" }} />
            </div>
          </div>
          <Row cls="bar">
            <B run={() => mark(0)}>In {range[0] != null ? stamp(range[0]) : "I"}</B>
            <B run={() => mark(1)}>Out {range[1] != null ? stamp(range[1]) : "O"}</B>
            {range.length > 0 && <B t="Clear range" i="x" run={() => setRange([])} />}
            <small className="push">Timeline zoom</small>
            <input
              aria-label="Timeline zoom"
              type="range"
              min="1"
              max="12"
              value={zoom}
              onChange={(e) => setZoom(+e.target.value)}
            />
          </Row>
        </div>
        <section className="notes">
          <Row className="between">
            {["Comments", "QC", "Brief"].map((k) => (
              <B key={k} cls={panel === k ? "active" : ""} run={() => setPanel(k)}>
                {k}
                {k === "Comments"
                  ? " " + comments.filter((x) => x.status === "open").length
                  : k === "Brief" && project.brief
                    ? " · " + project.brief
                    : ""}
              </B>
            ))}
          </Row>
          {panel === "Comments" ? (
            <>
              <form ref={form} onSubmit={submit}>
                <Row>
                  <B
                    cls={!general ? "active" : ""}
                    run={() => {
                      setGeneral(false);
                      setPin(at);
                    }}
                  >
                    {stamp(time ?? at)}
                  </B>
                  <B cls={general ? "active" : ""} run={() => setGeneral(true)}>
                    General note
                  </B>
                </Row>
                <textarea
                  ref={note}
                  value={text}
                  required
                  maxLength="4000"
                  rows="3"
                  onFocus={() => {
                    stop();
                    setPin(pin ?? video.current.currentTime);
                  }}
                  onBlur={() => {
                    if (!text && !shapes.length) setPin(null);
                  }}
                  onChange={(e) => setText(e.target.value)}
                  placeholder="Add a comment…"
                />
                <Row>
                  <Select options={categories} value={category} set={setCategory} />
                  <Select options={priorities} value={priority} set={setPriority} />
                  <B cls="primary" i="send" t="Save comment" disabled={saving} type="submit" />
                </Row>
              </form>
              <Comments list={comments} jump={jump} f={f} />
            </>
          ) : panel === "QC" ? (
            <QC
              qc={qc}
              issues={issues}
              jump={jump}
              add={(issue) => {
                jump(issue);
                setPanel("Comments");
                setCategory("Technical issue");
                setText(issue.name);
                setRange(issue.seconds != null ? [issue.seconds, issue.end] : []);
                setPin(issue.seconds ?? at);
                setGeneral(issue.seconds == null);
              }}
            />
          ) : (
            <div>
              <p>{project.brief || "Prepare a brief from open feedback for this render."}</p>
              {f.registered && (
                <B
                  i="sparkles"
                  run={() => {
                    stop();
                    show("editor", { p: project, f, mode: "feedback" });
                  }}
                >
                  Apply feedback with Claude
                </B>
              )}
              {project.brief && (
                <B run={async () => setBrief(await act("briefRead", { project: projectName }))}>
                  Open saved brief
                </B>
              )}
              {brief && (
                <>
                  <B run={() => copy(brief.markdown)}>Copy brief</B>
                  <pre>{brief.markdown}</pre>
                </>
              )}
              <B cls="primary" run={() => prepare(true)}>
                Mark ready for revision
              </B>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
function QC({ qc, issues, jump, add }) {
  if (!qc?.checks)
    return <Empty>{qc ? "Run Rawcut review on this render to measure QC." : "Reading checks…"}</Empty>;
  return (
    <>
      <Title>Technical {qc.technical_pass ? "pass" : "failure"}</Title>
      <p>Measured checks · creative judgment is separate.</p>
      <Info title="Audio measurements" data={qc.measured_audio} />
      {[...issues, ...qc.checks].map((x, i) => (
        <div className="line" key={i}>
          <Row>
            {x.seconds != null && <B run={() => jump(x)}>{stamp(x.seconds)}</B>}
            <span className={"badge " + x.status}>{x.status || "Detection"}</span>
            {x.id} {x.name}
            <B i="plus" t="Comment on issue" run={() => add(x)} />
          </Row>
          {x.id && <Info title={x.severity || "Evidence"} data={x} />}
        </div>
      ))}
    </>
  );
}
function Comments({ list, jump, f }) {
  let { act, watch, renders } = useStudio(),
    [q, setQ] = useState(""),
    [filter, setFilter] = useState("Open"),
    [sort, setSort] = useState("Time"),
    [edit, setEdit] = useState(),
    [reply, setReply] = useState(),
    [undo, setUndo] = useState();
  let items = list
    .filter(
      (c) =>
        (filter === "All" ? c.status !== "deleted" : filter.toLowerCase() === c.status) &&
        [c.project, c.text, c.category, c.priority].join(" ").toLowerCase().includes(q.toLowerCase()),
    )
    .sort(
      (a, b) =>
        +!!b.pinned - +!!a.pinned ||
        (sort === "Time" ? (a.seconds ?? -1) - (b.seconds ?? -1) : b.at.localeCompare(a.at)),
    );
  async function change(c, action, extra = {}) {
    let render = f || renders.find((x) => x.path === c.render);
    if (!render) return toast("Source render unavailable");
    if (
      await act(
        "comment",
        { file: render.id, project: c.project, id: c.id, revision: c.history.length, action, ...extra },
        "Feedback updated",
      )
    ) {
      setEdit(null);
      setReply(null);
      setUndo(action === "delete" ? c.id : null);
    }
  }
  let last = list.find((c) => c.id === undo && c.status === "deleted");
  return (
    <>
      {!f && <ResultCount value={items.length} />}
      <Row cls="bar">
        <input placeholder="Search feedback" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select options={["Open", "Resolved", "All", "Deleted"]} value={filter} set={setFilter} />
        <Select options={["Time", "Newest"]} value={sort} set={setSort} />
        <B i="copy" t="Copy Markdown" run={() => copy(items.map(md).join("\n\n"))} />
      </Row>
      {last && <B run={() => change(last, "restore")}>Undo delete</B>}
      {!items.length && <Empty>No matching comments. Press C during review to add one.</Empty>}
      {items.map((c) => (
        <section className="comment" key={c.id}>
          <Row>
            {!f && (
              <b>
                {c.project} · {version(c.version)}
              </b>
            )}
            <B
              cls="active"
              run={() => {
                if (jump) return jump(c);
                let r = renders.find((x) => x.path === c.render);
                if (r) {
                  sessionStorage.jump = JSON.stringify(c);
                  watch(r);
                } else toast("Source render unavailable");
              }}
            >
              {fmt(c)}
            </B>
            <small>
              {c.category} · {c.priority} · {c.status}
            </small>
          </Row>
          {edit?.id === c.id ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                change(c, "save", {
                  text: edit.text,
                  seconds: edit.seconds,
                  end: edit.end,
                  category: edit.category,
                  priority: edit.priority,
                });
              }}
            >
              <textarea value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} />
              {!edit.annotation && (
                <Row>
                  {["seconds", "end"].map((k) => (
                    <label key={k}>
                      {k === "seconds" ? "Start (s)" : "End (s)"}
                      <input
                        type="number"
                        min="0"
                        step="any"
                        value={edit[k] ?? ""}
                        onChange={(e) =>
                          setEdit({ ...edit, [k]: e.target.value === "" ? null : Number(e.target.value) })
                        }
                      />
                    </label>
                  ))}
                </Row>
              )}
              <Row>
                <Select
                  options={categories}
                  value={edit.category}
                  set={(category) => setEdit({ ...edit, category })}
                />
                <Select
                  options={priorities}
                  value={edit.priority}
                  set={(priority) => setEdit({ ...edit, priority })}
                />
                <B type="submit">Save</B>
                <B run={() => setEdit(null)}>Cancel</B>
              </Row>
            </form>
          ) : (
            <p>{c.text}</p>
          )}
          {c.annotation && <img className="annotation" alt="Annotated frame" src={"frame?id=" + c.id} />}
          {c.replies.map((x, i) => (
            <blockquote key={i}>{x.text}</blockquote>
          ))}
          {reply === c.id && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                change(c, "reply", { text: e.target.reply.value });
              }}
            >
              <textarea autoFocus name="reply" required />
              <B type="submit">Reply</B>
            </form>
          )}
          {c.status === "deleted" ? (
            <B run={() => change(c, "restore")}>Restore</B>
          ) : (
            <Row>
              <B
                i="check"
                t={c.status === "resolved" ? "Reopen" : "Resolve"}
                run={() => change(c, c.status === "resolved" ? "open" : "resolved")}
              />
              <B i="pencil" t="Edit" run={() => setEdit(c)} />
              <B i="reply" t="Reply" run={() => setReply(reply ? null : c.id)} />
              <B cls={c.pinned ? "active" : ""} i="pin" t="Pin" run={() => change(c, "pin")} />
              <B i="copy" t="Copy text" run={() => copy(c.text)} />
              <B i="trash" t="Delete" run={() => change(c, "delete")} />
            </Row>
          )}
          <Info
            title={date(c.at) + " · History"}
            data={{ proposal: c.proposal_id, edited: c.edited, history: c.history }}
          />
        </section>
      ))}
    </>
  );
}
export function Feedback({ p }) {
  let { data, renders, watch } = useStudio(),
    list = data.comments.filter((c) => !p || c.project === p.name);
  return (
    <>
      <div className="two">
        <div>
          <Comments list={list} />
        </div>
        <div>
          <Title>Available renders</Title>
          {renders
            .filter((f) => !p || p.name === f.project)
            .map((f) => (
              <B key={f.id} cls="fileRow" run={() => watch(f)}>
                <Thumb f={f} />
                <span>{f.name}</span>
              </B>
            ))}
        </div>
      </div>
    </>
  );
}
export function Compare({ f, second }) {
  let { data, close } = useStudio(),
    files = data.files.filter(
      (x) =>
        !x.missing &&
        x.kind === "video" &&
        (x.render || x.bucket === "References" || x === f || x === second),
    ),
    [a, setA] = useState(f),
    [b, setB] = useState(
      second ||
        files.find((x) => x.id !== f.id && x.project === f.project) ||
        files.find((x) => x.id !== f.id),
    ),
    [mode, setMode] = useState("Side by side"),
    [offset, setOffset] = useState(0),
    [link, setLink] = useState(true),
    [wipe, setWipe] = useState(50),
    [audio, setAudio] = useState(0),
    [diff, setDiff] = useState(),
    [proxy, setProxy] = useState(false),
    scrubber = useRef(),
    left = useRef(),
    right = useRef();
  useEffect(() => {
    setDiff(null);
    let current = true;
    if (a.registered && b?.registered && a.project === b.project)
      api("diff", { file: a.id, second: b.id, project: a.project })
        .then((result) => current && setDiff(result))
        .catch(fail);
    return () => {
      current = false;
    };
  }, [a, b]);
  function sync(force = false) {
    let x = left.current,
      y = right.current;
    if (scrubber.current && x) scrubber.current.value = x.currentTime;
    if (!link || !x || !y || !y.readyState) return;
    let t = x.currentTime + offset;
    if (force || Math.abs(y.currentTime - t) > 0.12) y.currentTime = Math.max(0, Math.min(t, y.duration));
    if (t < 0 || t >= y.duration || x.paused) y.pause();
    else if (y.paused) y.play().catch(fail);
  }
  useEffect(() => {
    sync(true);
  }, [link, offset, a, b]);
  let select = files.map((x) => [x.id, x.name]);
  return (
    <Modal title="Compare cuts" close={close} wide>
      {!b ? (
        <Empty>Import a reference or render a second version.</Empty>
      ) : (
        <>
          <Row>
            <Select value={a.id} options={select} set={(id) => setA(files.find((x) => x.id === id))} />
            <Select value={b.id} options={select} set={(id) => setB(files.find((x) => x.id === id))} />
          </Row>
          <Row cls="bar">
            <Select options={["Side by side", "Wipe", "A", "B"]} value={mode} set={setMode} />
            <B cls={link ? "active" : ""} run={() => setLink(!link)}>
              {link ? "Linked" : "Independent"}
            </B>
            <label>
              Offset (s)
              <input type="number" value={offset} step=".1" onChange={(e) => setOffset(+e.target.value)} />
            </label>
            <B run={() => setAudio(1 - audio)}>Audio {audio ? "B" : "A"}</B>
            <small>Δ {(b.duration - a.duration).toFixed(2)} s</small>
          </Row>
          <div className={"compare " + (mode === "Side by side" ? "" : "overlay")}>
            {[a, b].map((x, i) => (
              <video
                key={i + x.id}
                playsInline
                ref={i ? right : left}
                muted={i !== audio}
                controls={mode === "Side by side" && (!link || !i)}
                src={url(x, proxy ? "proxy" : "file")}
                onError={() => (proxy ? toast("Comparison preview unavailable") : setProxy(true))}
                onLoadedMetadata={() => sync(true)}
                onPlay={!i ? () => sync(true) : undefined}
                onPause={!i ? () => sync() : undefined}
                onSeeked={!i ? () => sync(true) : undefined}
                onTimeUpdate={!i ? () => sync() : undefined}
                style={
                  i
                    ? { clipPath: "inset(0 0 0 " + (mode === "Wipe" ? wipe : mode === "A" ? 100 : 0) + "%)" }
                    : {}
                }
              />
            ))}
          </div>
          {mode === "Wipe" && (
            <input
              aria-label="Wipe"
              className="full"
              type="range"
              value={wipe}
              onChange={(e) => setWipe(+e.target.value)}
            />
          )}
          <Row>
            <B
              i="play"
              run={() => {
                let v = left.current;
                if (v.paused) {
                  v.play().catch(fail);
                  if (link) sync(true);
                } else v.pause();
              }}
            >
              Play / pause
            </B>
            <input
              type="range"
              min="0"
              ref={scrubber}
              aria-label="Compare playhead"
              max={a.duration}
              step=".01"
              defaultValue="0"
              onChange={(e) => (left.current.currentTime = +e.target.value)}
            />
          </Row>
          {diff && <Info data={diff} title="Timeline differences" />}
        </>
      )}
    </Modal>
  );
}

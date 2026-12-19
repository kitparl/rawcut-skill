import React, { useState, useEffect, useRef } from "react";
import { api, B, Row, Modal, Select, useStudio, version, label, date } from "./ui";

export function Editor({ initial, file, mode }) {
  const { active, projects, close, show } = useStudio();
  const [name, setName] = useState(initial?.name || active[0]?.name);
  const p = projects.find((x) => x.name === name);
  return (
    <Modal title="AI Editor · Claude Code" close={close}>
      {!p ? (
        <B i="plus" run={() => show("new")}>
          Create project
        </B>
      ) : (
        <>
          <Select
            title="Editing project"
            value={name}
            set={setName}
            options={projects.map((x) => x.name)}
            className="full"
          />
          <Conversation key={name} p={p} file={file?.project === name ? file : null} initialMode={mode} />
        </>
      )}
    </Modal>
  );
}

function Conversation({ p, file, initialMode }) {
  const { renders, data, watch, refresh, openProject, jobs } = useStudio();
  const sources = renders.filter((f) => f.project === p.name && f.registered);
  const options = [
    ["", "New cut from project media"],
    ...sources.map((f) => [f.id, label(f) + " · " + f.name]),
    ...p.versions
      .filter((v) => !sources.some((f) => f.version === v.version))
      .map((v) => ["v" + v.version, version(v.version) + " · Plan only"]),
  ];
  const [source, setSource] = useState(file ? (file.registered ? file.id : "") : sources[0]?.id || ""),
    [mode, setMode] = useState(initialMode || "edit"),
    [message, setMessage] = useState(""),
    [state, setState] = useState(),
    [error, setError] = useState(""),
    [sending, setSending] = useState(false),
    log = useRef(null),
    ticket = useRef(0);
  const f = sources.find((x) => x.id === source);
  const v = p.versions.find((x) => (f ? f.version === x.version : "v" + x.version === source));
  const count = f ? data.comments.filter((c) => c.render === f.path && c.status === "open").length : 0;
  const running = state?.active === p.name;
  const busy = !!state?.active || sending || !state;
  const cloud = ["chat", "feedback", "edit"].includes(mode);
  const matches = options.some(([key]) => key === source);
  const allowed =
    mode === "analyze" ||
    (matches &&
      (cloud
        ? state?.installed && (mode === "feedback" ? count : message.trim())
        : v && (mode !== "export" || v.flags.user_approved)));
  const job = jobs.find((j) => j.project === p.name && j.status === "running" && j.log?.length);
  async function send(action) {
    const seq = ++ticket.current;
    if (action !== "status") setSending(true);
    try {
      const next = await api("editor", {
        action,
        project: p.name,
        ...(action === "start"
          ? {
              mode,
              ...(mode === "analyze" ? {} : { version: v?.version, file: f?.id }),
              message: cloud ? message : "",
            }
          : {}),
      });
      if (seq !== ticket.current) return;
      setState(next);
      setError("");
      if (action === "start" && cloud) setMessage("");
      if (running && !next.active) refresh();
    } catch (e) {
      if (seq === ticket.current) setError(e.message);
    } finally {
      if (action !== "status") setSending(false);
    }
  }
  useEffect(() => {
    if (sending) return;
    if (!state) send("status");
    const timer = setInterval(() => send("status"), state?.active ? 1000 : 4000);
    return () => clearInterval(timer);
  }, [state?.active, sending]);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [state?.history.length, running]);
  const last = state?.history.at(-1);
  return (
    <div className="editor">
      <Row>
        <Select
          title="Editor action"
          value={mode}
          set={setMode}
          disabled={busy}
          options={[
            ["edit", "Edit & preview"],
            ["chat", "Ask Claude"],
            ["feedback", "Apply feedback"],
            ["analyze", "Analyze & transcribe"],
            ["preview", "Render preview"],
            ["export", "Export final"],
          ]}
        />
        {mode !== "analyze" && (
          <Select
            title="Source version"
            value={source}
            set={setSource}
            disabled={busy}
            options={matches ? options : [["" + source, "Source unavailable"], ...options]}
          />
        )}
      </Row>
      <div ref={log} className="chatLog" role="log">
        {!state ? (
          "Connecting to Studio…"
        ) : !state.history.length && !running && cloud ? (
          <div className="chatIntro">
            <strong>What should we change?</strong>
            <p>Describe the cut in Hindi or English. Choose a version to revise it, or start a new cut.</p>
            <B
              i="film"
              run={() => {
                setMode("edit");
                setMessage(
                  "Make a 15-second vertical cut with a strong opening and keep the original dialogue.",
                );
              }}
            >
              Draft a 15-second reel
            </B>
          </div>
        ) : null}
        {state?.history.map((entry, i) => {
          const output = renders.find((x) => x.path === entry.output);
          return (
            <article key={entry.at + i}>
              <small>
                {date(entry.at)} · {entry.mode} {entry.source && " · " + version(entry.source)}
              </small>
              {entry.request && <div className="request">{entry.request}</div>}
              {entry.reply && <div className="response">{entry.reply}</div>}
              {entry.warnings?.map((w, i) => (
                <p key={i}>{String(w)}</p>
              ))}
              {entry.error && <p className="error">{entry.error}</p>}
              {entry.output && (
                <Row>
                  <b>
                    {entry.delivered ? "Final · " : ""}
                    {version(entry.version)}
                  </b>
                  {entry.qc != null && (
                    <small className={entry.qc ? "pass" : "fail"}>QC {entry.qc ? "passed" : "failed"}</small>
                  )}
                  {output ? (
                    <B i="play" run={() => watch(output)}>
                      Open render
                    </B>
                  ) : (
                    <small>{entry.output}</small>
                  )}
                </Row>
              )}
              {entry.usage && (
                <small>
                  {entry.usage.output_tokens} output tokens{" "}
                  {typeof entry.cost === "number" && " · Estimated $" + entry.cost.toFixed(4)}
                </small>
              )}
            </article>
          );
        })}
        {state?.active && (
          <div role="status">
            {running ? (
              <>
                <b>{state.stopping ? "Stopping after current step…" : state.stage}</b>
                {job && job.log.at(-1) !== state.stage && <small>{job.log.at(-1)}</small>}
                <progress />
              </>
            ) : (
              <>Editor busy in {state.active}</>
            )}
          </div>
        )}
      </div>
      {last?.version &&
        last.version !== v?.version &&
        !busy &&
        sources.some((x) => x.version === last.version) && (
          <B i="film" run={() => setSource(sources.find((x) => x.version === last.version).id)}>
            Use {version(last.version)} for next edit
          </B>
        )}
      {cloud && (
        <>
          {mode === "feedback" && (
            <small>
              {f
                ? count + " open comments on " + version(v.version)
                : "Choose a registered render with open comments."}
            </small>
          )}
          <textarea
            aria-label="Message Claude"
            value={message}
            maxLength={6000}
            rows={3}
            disabled={busy}
            placeholder={
              mode === "feedback"
                ? "Optional instructions for these comments…"
                : mode === "chat"
                  ? "Ask about the project…"
                  : "Describe your edit…"
            }
            onChange={(e) => setMessage(e.target.value)}
          />
          <small>
            {state && !state.installed
              ? "Install Claude Code and restart Studio."
              : "Sends text to Claude using your account, including recent chat, project notes, media paths, shot metadata, style, plan and open feedback. Video and audio stay local."}
          </small>
        </>
      )}
      {!cloud && (
        <small>
          {mode === "analyze"
            ? "Analyze shots and prepare local speech transcripts for captions. The first run may download a Whisper model."
            : mode === "export"
              ? v?.flags.user_approved
                ? "Render full quality, run QC and save to Final locally."
                : "Approve a version in Preview & Review before export."
              : "Render a local preview and run QC. Choose a built version."}
        </small>
      )}
      {error && (
        <div role="alert" className="error">
          {error}
        </div>
      )}
      <Row cls="between">
        <B cls="ghost" run={() => openProject(p, "Versions")}>
          Versions
        </B>
        {running ? (
          <B i="square" disabled={sending || state.stopping} run={() => send("stop")}>
            Stop
          </B>
        ) : (
          <B cls="primary" i={cloud ? "send" : "film"} disabled={busy || !allowed} run={() => send("start")}>
            {
              {
                edit: "Edit & preview",
                chat: "Send message",
                feedback: "Apply feedback",
                analyze: "Analyze & transcribe",
                preview: "Render preview",
                export: "Export final",
              }[mode]
            }
          </B>
        )}
      </Row>
    </div>
  );
}

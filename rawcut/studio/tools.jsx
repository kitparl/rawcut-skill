import React, { useState } from "react";
import {
  useStudio,
  ResultCount,
  useLoad,
  shortcuts,
  Info,
  Row,
  Title,
  B,
  I,
  Select,
  Empty,
  bytes,
  date,
  version,
  stamp,
} from "./ui";
export function Jobs({ short = false }) {
  let { jobs } = useStudio(),
    list = jobs.filter((x) => !["thumb", "wave", "strip"].includes(x.name) || x.status !== "complete");
  if (!list.length) return <Empty>Idle · no processing jobs</Empty>;
  return list.slice(0, short ? 5 : 60).map((x, i) => (
    <div key={i} className="line">
      <Row>
        <I n="activity" />
        <b>{x.name}</b> {x.project} <span className={"badge " + x.status}>{x.status}</span>
        <small>{stamp((x.end || Date.now() / 1000) - x.start, true)}</small>
      </Row>
      {x.error && <p>{x.error}</p>}
      {x.log && <Info data={x.log} title="Log" />}
    </div>
  ));
}
export function Settings() {
  let { data, act, theme, changeTheme } = useStudio(),
    [n, setN] = useState(0),
    health = useLoad("doctor", {}, n),
    s = data.settings;
  return (
    <>
      <Title>Appearance</Title>
      <Row>
        <Select title="Theme" options={["Light", "Charcoal", "Midnight"]} value={theme} set={changeTheme} />
        <small>Saved automatically for this browser profile.</small>
      </Row>
      <Title>Workspace</Title>
      <p>
        {data.workspace} · {bytes(data.free)} free
      </p>
      {!health ? (
        <Empty>Checking tools…</Empty>
      ) : (
        <div className="two">
          <div>
            <form
              className="panel"
              onSubmit={(e) => {
                e.preventDefault();
                let b = Object.fromEntries(new FormData(e.target));
                for (let k of ["port", "thumbnail", "proxy"]) b[k] = +b[k];
                act("settings", b, "Settings saved");
              }}
            >
              {[
                ["aspect", "New project aspect", Object.keys(health.profiles), "vertical"],
                ["proxy", "Proxy long edge (px)", [480, 720, 1080], 720],
                ["thumbnail", "Thumbnail size (px)", [320, 480, 720], 480],
              ].map(([k, name, options, d]) => (
                <label key={k}>
                  {name}
                  <select name={k} defaultValue={s[k] ?? d}>
                    {options.map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
              ))}
              <label>
                Port after restart · running on {health.port}
                <input type="number" name="port" min="1" max="65535" defaultValue={s.port || 8787} required />
              </label>
              <B type="submit" cls="primary">
                Save settings
              </B>
            </form>
            <Title>Preview cache · {bytes(health.cache)}</Title>
            <B
              run={async () => {
                if (confirm("Clear cached thumbnails, proxies and waveforms?")) {
                  await act("cleanup", {}, "Preview cache cleared");
                  setN(n + 1);
                }
              }}
            >
              Clear preview cache
            </B>
            <Title>Keyboard shortcuts</Title>
            {shortcuts.map((x) => (
              <p key={x}>{x}</p>
            ))}
          </div>
          <div>
            <Title>Rawcut doctor</Title>
            <p>
              Python {health.platform.python} · {health.platform.system} {health.platform.machine}
            </p>
            {Object.entries(health.capabilities).map(([k, c]) => (
              <div key={k} className="line">
                <Row>
                  <i className={"dot " + (!c.available ? "bad" : "")} />
                  <strong>{k}</strong>
                  <small>{c.available ? c.version || "Available" : "Unavailable"}</small>
                </Row>
                <small>
                  {c.use} {!c.available && c.limitations.join(" ")}
                </small>
              </div>
            ))}
          </div>
        </div>
      )}
    </>
  );
}
export function Learning() {
  let { act, data } = useStudio(),
    [filter, setFilter] = useState("All"),
    [edit, setEdit] = useState(),
    [nonce, setNonce] = useState(0),
    rules = useLoad("rules", {}, nonce);
  async function change(r, action, details = {}) {
    if (action === "approve" && !confirm("Approve this rule for its listed scope?")) return;
    if (await act("rule", { id: r.id, action, ...details }, "Rule updated")) {
      setNonce(nonce + 1);
      setEdit(null);
    }
  }
  let list = rules?.filter(
    (r) =>
      filter === "All" ||
      filter === (r.status === "retired" && r.retire_reason === "Rejected in Studio" ? "rejected" : r.status),
  );
  return (
    <>
      <ResultCount value={list?.length} />
      <Row>
        <Select
          options={["All", "candidate", "approved", "rejected", "needs_review", "retired"]}
          value={filter}
          set={setFilter}
        />
        <p>Confirm the scope and evidence before approving a preference.</p>
      </Row>
      {!list?.length && (
        <Empty>
          {rules ? "No rules in this view. Leave review feedback to propose a preference." : "Loading rules…"}
        </Empty>
      )}
      {list?.map((r) => {
        let m = r.metrics,
          n = m.accepted + m.revised_after_apply;
        return (
          <div className="panel" key={r.id}>
            <Row>
              <span className="badge">
                {r.retire_reason === "Rejected in Studio" && r.status === "retired" ? "rejected" : r.status}
              </span>
              {Object.entries(r.scope).map(([k, v]) => (
                <span key={k}>
                  {k} · {v}
                </span>
              ))}
              <small>{r.id}</small>
            </Row>
            <h3>{r.rule}</h3>
            <p>
              Confidence {Math.round(r.confidence * 100)}% · {m.applied} applications ·{" "}
              {n
                ? Math.round((m.accepted / n) * 100) +
                  "% approved · " +
                  Math.round((m.revised_after_apply / n) * 100) +
                  "% revised"
                : "No outcomes yet"}
            </p>
            <Info
              title="Evidence, counterexamples & advisory check"
              data={{
                check: r.check,
                evidence: r.evidence,
                counterexamples: r.counterexamples,
                applications: r.applications,
                source: data.comments
                  .filter((c) => c.proposal_id === r.id)
                  .map((c) => [c.text, c.project, c.status]),
              }}
            />
            {edit === r.id ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  let { rule, check, ...scope } = Object.fromEntries(new FormData(e.target));
                  change(r, "edit", { rule, check, scope });
                }}
              >
                <label>
                  Rule
                  <textarea name="rule" defaultValue={r.rule} />
                </label>
                <div className="two">
                  {["project", "user", "brand", "genre", "platform", "client"].map((k) => (
                    <label key={k}>
                      {k}
                      <input name={k} defaultValue={r.scope[k]} />
                    </label>
                  ))}
                </div>
                <label>
                  QC metric (metric=value)
                  <input name="check" defaultValue={r.check ? r.check.metric + "=" + r.check.value : ""} />
                </label>
                <B type="submit">Save rule</B>
                <B run={() => setEdit(null)}>Cancel</B>
              </form>
            ) : (
              <Row>
                {r.status !== "approved" && !r.retracted && (
                  <B cls="primary" run={() => change(r, "approve")}>
                    Approve
                  </B>
                )}
                <B run={() => setEdit(r.id)}>Edit rule & scope</B>
                {r.status !== "retired" && (
                  <B run={() => change(r, r.status === "candidate" ? "reject" : "retire")}>
                    {r.status === "candidate" ? "Reject" : "Retire"}
                  </B>
                )}
                {["promote", "edit", "retire"].includes(r.history?.at(-1)?.change) && (
                  <B run={() => change(r, "rollback")}>Roll back</B>
                )}
              </Row>
            )}
          </div>
        );
      })}
    </>
  );
}
export function Analytics() {
  let { active, act } = useStudio(),
    [p, setP] = useState(active.find((x) => x.versions.length)?.name || ""),
    [n, setN] = useState(0),
    history = useLoad("history", {}, n),
    report = useLoad(p ? "analytics" : "history", p ? { project: p } : {}, n),
    project = active.find((x) => x.name === p);
  async function record(b) {
    if (await act("record", b, "Performance recorded")) setN(n + 1);
  }
  return (
    <>
      <p>Latest counts per post. Age, audience and distribution vary. Comparisons show associations only.</p>
      {!project ? (
        <Empty>Build a version to link a published video.</Empty>
      ) : (
        <>
          <Row>
            <Select
              options={active.filter((x) => x.versions.length).map((x) => x.name)}
              value={p}
              set={setP}
            />
          </Row>
          <form
            className="panel"
            key={p}
            onSubmit={(e) => {
              e.preventDefault();
              let { version, platform, media_id, ...metrics } = Object.fromEntries(new FormData(e.target));
              for (let k in metrics) if (metrics[k] === "") delete metrics[k];
              record({ project: p, version, platform, media_id, metrics });
            }}
          >
            <Row>
              <label>
                Version
                <select name="version">
                  {project.versions.map((v) => (
                    <option key={v.version} value={v.version}>
                      {version(v.version)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Platform
                <select name="platform">
                  <option>youtube</option>
                  <option>instagram</option>
                </select>
              </label>
              <label>
                Post ID
                <input name="media_id" required />
              </label>
            </Row>
            <Row>
              {["views", "likes", "comments", "shares", "saved"].map((k) => (
                <label key={k}>
                  {k}
                  <input name={k} type="number" required={k === "views"} min="0" />
                </label>
              ))}
            </Row>
            <B type="submit" cls="primary">
              Record manually
            </B>{" "}
            <B
              run={(e) => {
                let { version, platform, media_id } = Object.fromEntries(new FormData(e.target.form));
                record({ project: p, version, platform, media_id, refresh: true });
              }}
            >
              Fetch via API
            </B>
          </form>
          <Title>Median views by theme and rule · matching profiles</Title>
          {report &&
            [...report.looks, ...report.comparisons].map((x, i) => (
              <p key={i}>
                {x.platform} · {x.rule || x.look} · {x.median_views} views ({x.posts} posts){" "}
                {x.rule && " · without rule " + (x.other_median ?? "—") + " (" + x.other_posts + " posts)"}
              </p>
            ))}
        </>
      )}
      <Title>Performance history · all projects</Title>
      {history?.length ? (
        [...history].reverse().map((x, i) => (
          <div key={i} className="panel">
            <Row>
              <b>
                {x.project} · {version(x.version)}
              </b>
              {x.platform} · {x.media_id} <small>{date(x.recorded_at)}</small>
            </Row>
            <Row>
              {Object.entries(x.metrics).map(([k, v]) => (
                <p key={k}>
                  {k} {v}
                </p>
              ))}
              <B i="refresh-cw" t="Refresh via API" run={() => record({ ...x, refresh: true })} />
            </Row>
          </div>
        ))
      ) : (
        <Empty>Record your first published post to start tracking results.</Empty>
      )}
    </>
  );
}

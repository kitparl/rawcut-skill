import React, { useState, useEffect, useLayoutEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { createRoot } from "react-dom/client";
import {
  Studio,
  useStudio,
  api,
  nav,
  readRoute,
  fail,
  toast,
  I,
  B,
  Row,
  ResultCount,
  Title,
  Thumb,
  Empty,
  Modal,
  Select,
  shortcuts,
  date,
  bytes,
  dims,
  version,
  label,
} from "./ui";
import { Library, Inspector, Upload, Search, SoundBank, dropped } from "./library";
import { Review, Compare, Feedback } from "./review";
import { Settings, Learning, Analytics, Jobs } from "./tools";
import { Editor } from "./editor";
const links = {
  Home: "house",
  Projects: "folders",
  "Media Library": "film",
  References: "bookmark",
  Assets: "shapes",
  "Review & Feedback": "messages-square",
  Exports: "package",
  Learning: "brain-circuit",
  Analytics: "chart-no-axes-column",
  Settings: "settings",
};
const tabs = [
  "Overview",
  "Footage",
  "References",
  "Assets",
  "Preview & Review",
  "Versions",
  "Feedback",
  "Exports",
  "Project Notes",
  "Activity",
];
const busy = (x) => ["queued", "running"].includes(x.status);
const byDate = (a, b) => b.updated - a.updated;
const themeKey = "rawcut.theme";
const darkKey = "rawcut.lastDarkTheme";
function App() {
  let [route, setRoute] = useState(readRoute),
    [countTarget, setCountTarget] = useState(null),
    [data, setData] = useState(),
    [preference, setPreference] = useState(() => localStorage.getItem(themeKey)),
    [error, setError] = useState(""),
    [modal, setModal] = useState(),
    [jobs, setJobs] = useState([]),
    [msg, setMsg] = useState(""),
    [small, setSmall] = useState(innerWidth > 800 && localStorage.small === "true"),
    [queue, setQueue] = useState([]),
    [recent, setRecent] = useState(JSON.parse(localStorage.recent || "[]")),
    rev = useRef(""),
    timer = useRef(),
    request = useRef(0);
  const [page = "Home", name, tab = "Overview", id] = route,
    section = page || "Home",
    project = data?.projects.find((p) => p.name === name),
    immersive = tab === "Preview & Review" || tab === "Compare";
  async function refresh() {
    try {
      let ticket = ++request.current;
      let r = await api("state?v=" + rev.current);
      if (ticket !== request.current) return;
      if (r?.data) {
        rev.current = r.v;
        setData(r.data);
      }
      setError("");
      if (r?.loading) setTimeout(refresh, 600);
    } catch (e) {
      setError(e.message);
    }
  }
  useEffect(() => {
    const hash = () => {
      setRoute(readRoute());
      setModal(null);
      document.activeElement?.blur();
      window.scrollTo(0, 0);
    };
    let key = (e) => {
      if ((e.metaKey && e.key === "k") || (e.ctrlKey && e.key === "k")) {
        e.preventDefault();
        setModal({ kind: "palette" });
      } else if (e.key === "?" && !e.target.matches("input,textarea,select")) setModal({ kind: "keys" });
      else if (e.key === "Escape" && !document.querySelector("dialog") && window.innerWidth <= 800)
        setSmall(false);
    };
    let notify = (e) => {
      setMsg(e.detail);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setMsg(""), 4200);
    };
    addEventListener("hashchange", hash);
    addEventListener("keydown", key);
    addEventListener("toast", notify);
    const tick = () => {
      if (!document.hidden) {
        refresh();
        api("jobs")
          .then(setJobs)
          .catch(() => {});
      }
    };
    tick();
    let interval = setInterval(tick, 2200);
    return () => {
      clearInterval(interval);
      removeEventListener("hashchange", hash);
      removeEventListener("keydown", key);
      removeEventListener("toast", notify);
    };
  }, []);
  useEffect(() => {
    if (project) {
      let next = [name, ...recent.filter((x) => x !== name)].slice(0, 6);
      setRecent(next);
      localStorage.recent = JSON.stringify(next);
    }
  }, [project?.name]);
  const theme = preference || data?.settings.theme || "Light";
  function changeTheme(next) {
    if (next === "Light" && theme !== "Light") localStorage.setItem(darkKey, theme);
    localStorage.setItem(themeKey, next);
    setPreference(next);
  }
  useEffect(() => {
    const sync = (event) => {
      if (event.key === themeKey || event.key === null) setPreference(event.newValue);
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.body.classList.toggle("collapsed", small);
    document.body.classList.toggle("immersive", immersive);
  }, [small, immersive, theme]);
  if (!data)
    return (
      <div className="init">
        <Brand />
        {error || "Indexing local media…"}
        {error && <B run={refresh}>Reconnect</B>}
      </div>
    );
  const projects = [...data.projects].sort(byDate),
    active = projects.filter((p) => !p.meta.archived),
    renders = data.files.filter((f) => f.render),
    latest = (p) => renders.find((f) => f.project === p.name),
    open = data.comments.filter((c) => c.status === "open");
  const show = (kind, props = {}) => setModal({ kind, ...props }),
    close = () => setModal(null),
    openProject = (p, tab = "Overview", id = "") => {
      close();
      nav("project", p.name || p, tab, id);
      if (innerWidth < 801) setSmall(false);
    },
    watch = (f) => openProject(f.project, "Preview & Review", f.id);
  const upload = (bucket = "Footage", files = []) => show("upload", { bucket, files });
  const act = async (path, b = {}, success) => {
    try {
      let result = await api(path, b);
      if (success) toast(success);
      await refresh();
      if (path !== "comment") setTimeout(refresh, 450);
      return result ?? true;
    } catch (e) {
      fail(e);
      return false;
    }
  };
  let running = jobs.filter(busy),
    p = project || active[0],
    f = project ? latest(p) : renders.find((x) => active.some((a) => a.name === x.project)),
    buttons = [
      ["Create project", "plus", () => show("new")],
      ["Upload footage", "upload", () => upload()],
      ["Upload reference", "bookmark", () => upload("References")],
      ["Add assets", "shapes", () => upload("Assets")],
      ...(f ? [["Open latest preview", "play", () => watch(f)]] : []),
      ["Workspace in Finder", "folder-open", () => act("workspace")],
    ];
  const value = {
    countTarget,
    theme,
    changeTheme,
    route,
    data,
    projects,
    active,
    project,
    renders,
    latest,
    open,
    show,
    close,
    modal,
    openProject,
    watch,
    upload,
    act,
    refresh,
    jobs,
    queue,
    setQueue,
    buttons,
    recent,
  };
  let body =
    project && section === "project" ? (
      <Project p={project} tab={tab} id={id} key={name + tab} setCountTarget={setCountTarget} />
    ) : section === "Projects" ? (
      <Projects />
    ) : section === "Home" ? (
      <Home />
    ) : section === "Learning" ? (
      <Learning />
    ) : section === "Settings" ? (
      <Settings />
    ) : section === "Analytics" ? (
      <Analytics />
    ) : section === "Review & Feedback" ? (
      <Feedback />
    ) : (
      <Library key={section} bucket={section} />
    );
  let context = links[section] ? section : "Projects";
  const edit = () => {
    if (innerWidth <= 800) setSmall(false);
    show("editor", { p: project, f: immersive ? renders.find((x) => x.id === id) || f : null });
  };
  return (
    <Studio.Provider value={value}>
      <div
        className="shell"
        onDragOver={(e) => e.preventDefault()}
        onDrop={async (e) => {
          e.preventDefault();
          if (document.querySelector("dialog")) return;
          let files = [...e.dataTransfer.files],
            folder = await dropped(e.dataTransfer.items);
          upload(
            ["References", "Assets", "Footage"].includes(project ? tab : section)
              ? project
                ? tab
                : section
              : "Footage",
            folder.length ? folder : files,
          );
        }}
      >
        <aside className="side">
          <Brand />
          <nav>
            {Object.entries(links).map(([k, v], i) => (
              <React.Fragment key={k}>
                {(i === 0 || i === 5 || i === 7) && (
                  <h5>{i === 0 ? "Workspace" : i === 5 ? "Production" : "Insights"}</h5>
                )}
                {i === 5 && (
                  <B i="sparkles" t="AI Editor" run={edit}>
                    <span>AI Editor</span>
                  </B>
                )}
                <B
                  i={v}
                  t={k}
                  cls={context === k ? "current" : ""}
                  run={() => {
                    nav(k);
                    close();
                    if (innerWidth <= 800) setSmall(false);
                  }}
                >
                  <span>{k}</span>
                  {i === 5 && open.length > 0 && <b>{open.length}</b>}
                </B>
              </React.Fragment>
            ))}
          </nav>
          <div className="recents">
            <h5>Recent projects</h5>
            {[...active]
              .sort((a, b) => (recent.indexOf(a.name) + 1 || 99) - (recent.indexOf(b.name) + 1 || 99))
              .slice(0, 4)
              .map((p) => (
                <B key={p.name} t={p.name} run={() => openProject(p)}>
                  <Thumb f={latest(p)} />
                  <span>{p.name}</span>
                </B>
              ))}
          </div>
          <div className="connection">
            <B i="hard-drive" t="Open workspace in Finder" run={() => act("workspace")}>
              <span>{bytes(data.size)} indexed</span>
            </B>
            <small>
              <i className={"dot " + (error ? "bad" : "")} />
              {error ? "Disconnected" : "Local workspace"}
            </small>
          </div>
        </aside>
        <main>
          <header className="top">
            <B
              i="panel-left"
              t="Toggle sidebar"
              run={() => {
                localStorage.small = !small;
                setSmall(!small);
              }}
            />
            <h1 className="crumb">
              {project ? (
                <>
                  <B run={() => nav(context)}>{context}</B>
                  <I n="chevron-right" />
                  <b title={project.name}>{project.intake.title || project.name}</b>
                </>
              ) : (
                <>
                  {context}
                  <small ref={setCountTarget} />
                </>
              )}
            </h1>
            <B cls="search" i="search" t="Global search" run={() => show("palette")}>
              <span>Search workspace</span>
              <kbd>⌘ K</kbd>
            </B>
            {project && (
              <B i="sparkles" t="AI Editor" cls="active" run={edit}>
                <span>AI Editor</span>
              </B>
            )}
            {section === "Home" && (
              <B cls="primary" i="plus" t="Create project" run={() => show("new")}>
                <span>Create project</span>
              </B>
            )}
            <B
              i={theme === "Light" ? "moon" : "sun"}
              t={theme === "Light" ? "Switch to dark mode" : "Switch to light mode"}
              run={() =>
                changeTheme(theme === "Light" ? localStorage.getItem(darkKey) || "Charcoal" : "Light")
              }
            />
            <B i="activity" cls={running.length ? "active" : ""} t="Processing jobs" run={() => show("jobs")}>
              {running.length || ""}
            </B>
            <B
              i="upload"
              t="Upload"
              run={() =>
                upload(
                  project && ["Assets", "References"].includes(tab)
                    ? tab
                    : ["Assets", "References"].includes(section)
                      ? section
                      : "Footage",
                )
              }
            >
              <span>Upload</span>
            </B>
          </header>
          {error && <div className="error">{error} · Reconnecting…</div>}
          {data.warnings.map((w) => (
            <small key={w}>{w}</small>
          ))}
          <div className="content">{body}</div>
        </main>
        {modal && <Overlays {...modal} key={modal.kind} />}
        <Upload {...(modal?.kind === "upload" ? modal : {})} visible={modal?.kind === "upload"} />
        {msg &&
          createPortal(
            <div className="toast" role="status">
              {msg}
            </div>,
            document.querySelector("dialog") || document.body,
          )}
      </div>
    </Studio.Provider>
  );
}
function Brand() {
  return (
    <div className="brand">
      <svg width="31" height="31" viewBox="0 0 32 32">
        <path fill="currentColor" d="M1 27 11 5h7L8 27zm10 0L21 5h9L20 27z" />
        <path fill="var(--side)" d="m19 12 6 4-9 4z" />
      </svg>
      <span>
        Rawcut <em>Studio</em>
      </span>
    </div>
  );
}
function Overlays({ kind, p, f, at, render, mode }) {
  let { close, buttons, projects, data, show, openProject, act } = useStudio(),
    [query, setQuery] = useState("");
  if (kind === "editor") return <Editor initial={p} file={f} mode={mode} />;
  if (kind === "file") return <Inspector f={data.files.find((x) => x.id === f.id) || f} at={at} />;
  if (kind === "compare") return <Compare f={f} second={render} />;
  if (kind === "search") return <Search />;
  if (kind === "sound") return <SoundBank />;
  if (kind === "upload") return null;
  let items = [
    ...buttons,
    ...Object.entries(links).map(([k, i]) => [
      k,
      i,
      () => {
        close();
        nav(k);
      },
    ]),
    ...projects.map((p) => [p.name, "folders", () => openProject(p)]),
    ...data.files.filter((f) => !f.missing).map((f) => [f.name, "file", () => show("file", { f })]),
  ]
    .filter(([k]) => k.toLowerCase().includes(query.toLowerCase()))
    .slice(0, 40);
  return (
    <Modal
      close={close}
      title={
        {
          palette: "Search & commands",
          keys: "Keyboard shortcuts",
          jobs: "Processing",
          new: "Create project",
          options: p?.name,
        }[kind]
      }
    >
      {kind === "palette" ? (
        <>
          <input
            autoFocus
            className="full"
            placeholder="Search projects, files or commands"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && items[0]?.[2]()}
          />
          <div className="stack">
            {items.map(([k, i, run], j) => (
              <B key={j} i={i} run={run}>
                {k}
              </B>
            ))}
          </div>
        </>
      ) : kind === "jobs" ? (
        <Jobs />
      ) : kind === "keys" ? (
        shortcuts.map((k) => <p key={k}>{k}</p>)
      ) : kind === "options" ? (
        <div className="stack">
          {[
            ["pin", p.meta.pinned ? "Unpin" : "Pin", "pinned"],
            ["archive", p.meta.archived ? "Restore" : "Archive", "archived"],
            ["folder-open", "Open in Finder"],
          ].map(([i, k, key]) => (
            <B
              key={i}
              i={i}
              run={() => {
                act(key ? "project" : "folder", { project: p.name, ...(key ? { [key]: !p.meta[key] } : {}) });
                close();
              }}
            >
              {k}
            </B>
          ))}
        </div>
      ) : (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            let x = await act("create", { project: query }, "Project created");
            if (x) openProject(x);
          }}
        >
          <label>
            Project folder name
            <input
              autoFocus
              required
              maxLength={100}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <B cls="primary" type="submit">
            Create project
          </B>
        </form>
      )}
    </Modal>
  );
}
function status(p, f) {
  return p.meta.archived
    ? "Archived"
    : p.meta.status ||
        (p.versions.find((v) => v.version === f?.version)?.flags.user_approved
          ? "Approved"
          : f
            ? "In review"
            : "In production");
}
function Card({ p }) {
  let { data, latest, openProject, show, open } = useStudio(),
    f = latest(p),
    opts = () => show("options", { p }),
    n = open.filter((c) => c.project === p.name).length;
  return (
    <article
      className="card"
      onContextMenu={(e) => {
        e.preventDefault();
        opts();
      }}
    >
      <button className="cardbtn" onClick={() => openProject(p)}>
        <Thumb f={f || data.files.find((x) => x.project === p.name && x.kind === "video")} />
        <div className="cardbody">
          <Row cls="between">
            <strong>
              {p.meta.pinned ? "★ " : ""}
              {p.intake.title || p.name}
            </strong>
          </Row>
          <small>
            {f ? (f.version ? version(f.version) : "Preview") + "  ·  " + dims(f) + "  ·  " : ""}
            {date(p.updated)}
          </small>
          <Row cls="between">
            <span className="badge">{status(p, f)}</span>
            <small>
              <I n="messages-square" size={14} /> {n}
            </small>
          </Row>
        </div>
      </button>
      <B cls="dots" i="ellipsis" t="Project options" run={opts} />
    </article>
  );
}
function Projects() {
  let { projects, show } = useStudio(),
    [sort, setSort] = useState("Last activity"),
    [q, setQ] = useState(""),
    [view, setView] = useState("Grid"),
    [archived, setArchived] = useState(false);
  let list = projects
    .filter(
      (p) =>
        !!p.meta.archived === archived &&
        (p.name + " " + (p.intake.title || "")).toLowerCase().includes(q.toLowerCase()),
    )
    .sort(
      (a, b) =>
        +!!b.meta.pinned - +!!a.meta.pinned ||
        (sort === "Name"
          ? a.name.localeCompare(b.name)
          : sort === "Created"
            ? String(b.created).localeCompare(String(a.created))
            : byDate(a, b)),
    );
  return (
    <>
      <ResultCount value={list.length} />
      <Row cls="bar">
        <input placeholder="Search projects" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select options={["Last activity", "Name", "Created"]} value={sort} set={setSort} />
        <B i="archive" cls={archived ? "active" : ""} run={() => setArchived(!archived)}>
          Archived
        </B>
        <B
          i={view === "Grid" ? "list" : "grid-2x2"}
          t="Switch view"
          run={() => setView(view === "Grid" ? "List" : "Grid")}
        />
        <B cls="primary push" i="plus" run={() => show("new")}>
          Create project
        </B>
      </Row>
      <div className={view === "Grid" ? "grid" : "list"}>
        {list.map((p) => (
          <Card key={p.name} p={p} />
        ))}
      </div>
      {!list.length && <Empty>Create a project or change filters to continue.</Empty>}
    </>
  );
}
function Home() {
  let { data, active, renders, open, buttons, latest, openProject, watch, recent } = useStudio();
  let ordered = [...active].sort(
      (a, b) => (recent.indexOf(a.name) + 1 || 99) - (recent.indexOf(b.name) + 1 || 99),
    ),
    p =
      ordered.find((x) => recent.includes(x.name) && latest(x)) ||
      ordered.filter(latest).sort((a, b) => latest(b).updated - latest(a).updated)[0] ||
      ordered[0],
    f = p && latest(p);
  return (
    <>
      <div className="stats">
        {[
          ["folders", data.projects.length, "Projects", "Projects"],
          ["film", renders.length, "Rendered videos", "Exports"],
          [
            "monitor-play",
            active.filter((p) => status(p, latest(p)) === "In review").length,
            "Awaiting review",
            "Review & Feedback",
          ],
          ["messages-square", open.length, "Open comments", "Review & Feedback"],
        ].map(([i, v, k, page]) => (
          <button key={k} onClick={() => nav(page)}>
            <I n={i} size={19} />
            <strong>{v}</strong>
            <span>{k}</span>
          </button>
        ))}
      </div>
      <div className="homeSplit">
        <div>
          <Title>Continue working</Title>
          {p ? (
            <div className="continue">
              <button className="cover" onClick={() => (f ? watch(f) : openProject(p))}>
                <Thumb f={f} />
                {f && (
                  <span>
                    <I n="play" size={23} />
                  </span>
                )}
              </button>
              <div className="continueText">
                <span className="badge">{status(p, f)}</span>
                <h2>{p.intake.title || p.name}</h2>
                <small>{f ? label(f) + "  ·  " + dims(f) : "No renders yet"}</small>
                <small>Updated {date(p.updated)}</small>
                <Row>
                  <B cls="primary" i={f ? "play" : "folders"} run={() => (f ? watch(f) : openProject(p))}>
                    {f ? "Open review" : "Open project"}
                  </B>
                  <B i="arrow-up-right" t="Project overview" run={() => openProject(p)} />
                </Row>
              </div>
            </div>
          ) : (
            <Empty>Create a project to start importing footage.</Empty>
          )}
        </div>
        <div>
          <Title>Quick actions</Title>
          <div className="quick">
            {buttons.slice(1).map(([k, i, run]) => (
              <B key={k} i={i} run={run}>
                {k}
                <I n="chevron-right" size={14} />
              </B>
            ))}
          </div>
        </div>
      </div>
      <Title
        actions={
          <B cls="ghost" run={() => nav("Projects")}>
            All projects <I n="arrow-right" />
          </B>
        }
      >
        Recent projects
      </Title>
      <div className="grid recent">
        {ordered.slice(0, 4).map((p) => (
          <Card key={p.name} p={p} />
        ))}
      </div>
      <div className="two">
        {["Footage", "Exports"].map((bucket) => (
          <div key={bucket}>
            <Title>Recent {bucket.toLowerCase()}</Title>
            {data.files
              .filter((x) => x.bucket === bucket && !x.missing)
              .slice(0, 4)
              .map((f) => (
                <B key={f.id} cls="fileRow" run={() => show("file", { f })}>
                  <Thumb f={f} />
                  <span>{f.name}</span>
                  <small>{bytes(f.size)}</small>
                </B>
              ))}
          </div>
        ))}
      </div>
      <div className="two">
        <div>
          <Title>Recent activity</Title>
          <Activity
            list={active
              .flatMap((p) => p.activity.map((x) => ({ ...x, project: p.name })))
              .sort((a, b) => a.at.localeCompare(b.at))
              .slice(-6)}
          />
        </div>
        <div>
          <Title>Processing</Title>
          <Jobs short />
        </div>
      </div>
    </>
  );
}
function Activity({ list }) {
  return [...list].reverse().map((x, i) => (
    <Row cls="line" key={i}>
      <I n="activity" />
      {x.project} {x.stage} · {x.status}
      <small>{date(x.at)}</small>
    </Row>
  ));
}
function Project({ p, tab, id, setCountTarget }) {
  let { latest, renders, openProject, show, open, data, act, watch } = useStudio(),
    f = latest(p),
    files = data.files.filter((x) => x.project === p.name),
    chosen = renders.find((x) => x.project === p.name && x.id === id) || f;
  const go = (t) => openProject(p, t, t === "Preview & Review" ? chosen?.id : "");
  let review = tab === "Preview & Review";
  useEffect(() => {
    document.querySelector(".tabs .selected")?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [tab]);
  return (
    <>
      <div className="projectNav">
        <div className="tabs">
          {tabs.map((t) => (
            <B key={t} cls={t === tab ? "selected" : ""} run={() => go(t)}>
              {t}
              {t === tab && <small ref={setCountTarget} />}
            </B>
          ))}
        </div>
        {!review && (
          <>
            <span className="badge">{status(p, f)}</span>
            <B i="ellipsis" t="Project options" run={() => show("options", { p })} />
          </>
        )}
      </div>
      {review ? (
        chosen ? (
          <Review key={chosen.id} f={chosen} />
        ) : (
          <Empty>Render a preview with Rawcut to start a review.</Empty>
        )
      ) : tab === "Overview" ? (
        <>
          <div className="two">
            <div>
              <Title>Latest preview</Title>
              <button className="cover preview" onClick={() => (f ? watch(f) : go("Footage"))}>
                <Thumb f={f} />
                <span>
                  <I n={f ? "play" : "upload"} />
                </span>
              </button>
              <Row cls="bar">
                {["Footage", "References", "Assets", "Exports"].map((k) => (
                  <B key={k} run={() => go(k)}>
                    {files.filter((x) => x.bucket === k).length} {k}
                  </B>
                ))}
              </Row>
            </div>
            <div>
              <Title>Production status</Title>
              <Row>
                <Select
                  options={["", "In production", "In review", "On hold", "Ready for revision"]}
                  value={p.meta.status || ""}
                  set={(status) => act("project", { project: p.name, status })}
                />
                <B run={() => go("Feedback")}>
                  {open.filter((x) => x.project === p.name).length} open comments
                </B>
              </Row>
              <Title>Recent changes</Title>
              <Activity list={p.activity.slice(-5)} />
            </div>
          </div>
          <Title>Project settings</Title>
          <ProjectForm p={p} />
        </>
      ) : tab === "Project Notes" ? (
        <ProjectForm p={p} notes />
      ) : tab === "Activity" ? (
        <Activity list={p.activity} />
      ) : tab === "Feedback" ? (
        <Feedback p={p} />
      ) : (
        <Library bucket={tab} p={p} />
      )}
    </>
  );
}
function ProjectForm({ p, notes = false }) {
  let { act } = useStudio();
  let fields = notes
    ? ["notes"]
    : [
        "title",
        "description",
        "platform",
        "aspect",
        "target_duration",
        "language",
        "brand",
        "audience",
        "captions",
        "tone",
        "objective",
      ];
  return (
    <form
      className="panel"
      onSubmit={(e) => {
        e.preventDefault();
        let obj = Object.fromEntries(new FormData(e.target));
        for (let k in obj) {
          if (!notes && (obj[k] === String(p.intake[k] ?? "") || obj[k] === JSON.stringify(p.intake[k])))
            delete obj[k];
          else if (obj[k].startsWith("{"))
            try {
              obj[k] = JSON.parse(obj[k]);
            } catch {
              return toast("Check JSON in " + k);
            }
        }
        act("project", { project: p.name, ...(notes ? obj : { intake: obj }) }, "Saved");
      }}
    >
      <div className={notes ? "" : "two"}>
        {fields.map((k) => {
          let v = notes ? p.meta.notes : p.intake[k];
          return (
            <label key={k}>
              {k === "tone" ? "Editing preferences" : k.replace("_", " ")}
              <textarea
                name={k}
                rows={notes ? 10 : typeof v === "object" && v ? 4 : 2}
                defaultValue={typeof v === "object" && v ? JSON.stringify(v) : (v ?? "")}
              />
            </label>
          );
        })}
      </div>
      <B type="submit" cls="primary">
        Save changes
      </B>
    </form>
  );
}
createRoot(document.getElementById("root")).render(<App />);

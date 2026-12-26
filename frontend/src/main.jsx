import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Bell,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Command,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  MoreHorizontal,
  Plus,
  Search,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Target,
  Trash2,
  Users,
  X,
  Clock3,
  PanelLeftClose,
} from "lucide-react";
import "./style.css";
const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api";
async function request(path, { token, ...opts } = {}) {
  const r = await fetch(API + path, {
    ...opts,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(opts.headers || {}),
    },
  });
  if (r.status === 204) return null;
  const data = await r
    .json()
    .catch(() => ({ detail: "Unexpected server response" }));
  if (!r.ok) throw new Error(data.detail || "Something went wrong");
  return data;
}
const fmt = (s) =>
  s
    ? new Date(s).toLocaleDateString("en-IN", {
        month: "short",
        day: "numeric",
      })
    : "No due date";
function App() {
  const [token, setToken] = useState(localStorage.getItem("dc_token"));
  const [user, setUser] = useState(null);
  const [page, setPage] = useState("overview");
  const [projects, setProjects] = useState([]);
  const [dashboard, setDashboard] = useState(null);
  const [selected, setSelected] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modal, setModal] = useState("");
  const [query, setQuery] = useState("");
  const [mobileNav, setMobileNav] = useState(false);
  async function load(t = token) {
    if (!t) return;
    setLoading(true);
    try {
      const [me, d, p] = await Promise.all([
        request("/auth/me", { token: t }),
        request("/dashboard", { token: t }),
        request("/projects", { token: t }),
      ]);
      setUser(me);
      setDashboard(d);
      setProjects(p);
      setError("");
    } catch (e) {
      setError(e.message);
      if (e.message.toLowerCase().includes("session")) logout();
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    if (token) load(token);
    else setLoading(false);
  }, [token]);
  function logout() {
    localStorage.removeItem("dc_token");
    setToken(null);
    setUser(null);
    setDashboard(null);
    setProjects([]);
    setPage("overview");
  }
  async function auth(path, form) {
    const d = await request(path, {
      method: "POST",
      body: JSON.stringify(form),
    });
    if (d.access_token) {
      localStorage.setItem("dc_token", d.access_token);
      setToken(d.access_token);
    }
    return d;
  }
  async function openProject(p) {
    try {
      const d = await request(`/projects/${p.id}`, { token });
      setSelected(d);
      setTasks(d.tasks);
      setPage("project");
    } catch (e) {
      setError(e.message);
    }
  }
  async function updateProjectDetails(project, form) {
    const updated = await request(`/projects/${project.id}`, {
      token,
      method: "PATCH",
      body: JSON.stringify(form),
    });
    const detail = await request(`/projects/${project.id}`, { token });
    setSelected(detail);
    setTasks(detail.tasks);
    setProjects((current) =>
      current.map((item) => (item.id === updated.id ? updated : item)),
    );
    await load();
  }
  async function addProject(form) {
    const p = await request("/projects", {
      token,
      method: "POST",
      body: JSON.stringify(form),
    });
    setProjects((v) => [p, ...v]);
    setModal("");
    await load();
  }
  async function addTask(form) {
    await request(`/projects/${selected.id}/tasks`, {
      token,
      method: "POST",
      body: JSON.stringify(form),
    });
    const d = await request(`/projects/${selected.id}`, { token });
    setSelected(d);
    setTasks(d.tasks);
    setModal("");
    await load();
  }
  async function updateTaskDetails(task, form) {
    await request(`/tasks/${task.id}`, {
      token,
      method: "PATCH",
      body: JSON.stringify(form),
    });
    const detail = await request(`/projects/${task.project_id}`, { token });
    setSelected(detail);
    setTasks(detail.tasks);
    await load();
  }
  async function updateTask(task, patch) {
    try {
      const d = await request(`/tasks/${task.id}`, {
        token,
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      setTasks((v) => v.map((t) => (t.id === d.id ? d : t)));
      await load();
      return d;
    } catch (e) {
      setError(e.message);
      return null;
    }
  }
  async function removeTask(task) {
    if (!confirm("Delete this task?")) return;
    await request(`/tasks/${task.id}`, { token, method: "DELETE" });
    setTasks((v) => v.filter((t) => t.id !== task.id));
    await load();
  }
  async function removeProject(p) {
    if (!confirm(`Delete “${p.name}” and all its tasks?`)) return;
    await request(`/projects/${p.id}`, { token, method: "DELETE" });
    setSelected(null);
    setPage("projects");
    await load();
  }
  const filtered = projects.filter((p) =>
    p.name.toLowerCase().includes(query.toLowerCase()),
  );
  if (!token) return <Auth onAuth={auth} error={error} setError={setError} />;
  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileNav ? "show" : ""}`}>
        <div className="brand">
          <div className="brand-icon">
            <Command size={19} />
          </div>
          <span>devconnect</span>
          <button
            className="icon-btn mobile-close"
            onClick={() => setMobileNav(false)}
          >
            <X />
          </button>
        </div>
        <div className="workspace">
          <div className="workspace-avatar">
            {user?.name?.slice(0, 1) || "A"}
          </div>
          <div>
            <b>{user?.name || "My workspace"}</b>
            <small>Personal workspace</small>
          </div>
          <ChevronDown size={15} />
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          <Nav
            active={page === "overview"}
            icon={<LayoutDashboard />}
            label="Overview"
            onClick={() => setPage("overview")}
          />
          <Nav
            active={page === "projects" || page === "project"}
            icon={<FolderKanban />}
            label="Projects"
            count={projects.length}
            onClick={() => setPage("projects")}
          />
          <Nav
            active={page === "tasks"}
            icon={<CheckCircle2 />}
            label="My tasks"
            onClick={() => setPage("tasks")}
          />
        </nav>
        <div className="nav-label space-top">PREFERENCES</div>
        <nav>
          <Nav
            icon={<Settings />}
            label="Settings"
            onClick={() => setError("Workspace settings are coming soon.")}
          />
          <Nav
            icon={<CircleHelp />}
            label="Help & support"
            onClick={() =>
              setError(
                "Help center: create projects, add tasks, and track progress from your workspace.",
              )
            }
          />
        </nav>
        <div className="sidebar-bottom">
          <div className="upgrade">
            <div className="upgrade-orb">
              <Sparkles size={16} />
            </div>
            <b>Make progress visible.</b>
            <p>Keep your team aligned and your projects moving.</p>
            <button onClick={() => setPage("projects")}>
              Explore projects <ArrowRight size={14} />
            </button>
          </div>
          <div className="profile-row">
            <div className="avatar">{user?.name?.slice(0, 1) || "A"}</div>
            <div className="profile-meta">
              <b>{user?.name}</b>
              <small>{user?.email}</small>
            </div>
            <button className="icon-btn" title="Sign out" onClick={logout}>
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <button
            className="icon-btn menu-btn"
            onClick={() => setMobileNav(true)}
          >
            <Menu />
          </button>
          <div className="crumb">
            Workspace <ChevronRight size={14} />{" "}
            <b>
              {page === "overview"
                ? "Overview"
                : page === "project"
                  ? selected?.name
                  : page === "tasks"
                    ? "My tasks"
                    : "Projects"}
            </b>
          </div>
          <div className="top-actions">
            <div className="searchbox">
              <Search size={16} />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search projects..."
              />
              <kbd>⌘ K</kbd>
            </div>
            <button className="icon-btn notification" title="Notifications">
              <Bell size={18} />
              <i />
            </button>
            <div className="avatar small-avatar">
              {user?.name?.slice(0, 1) || "A"}
            </div>
          </div>
        </header>
        <div className="content">
          {error && (
            <div className="alert">
              <span>{error}</span>
              <button onClick={() => setError("")}>
                <X size={16} />
              </button>
            </div>
          )}
          {loading ? (
            <div className="loading">
              <div className="spinner" />
              Loading your workspace...
            </div>
          ) : page === "overview" ? (
            <Overview
              user={user}
              data={dashboard}
              projects={filtered}
              onNew={() => setModal("project")}
              onOpen={openProject}
              onAll={() => setPage("projects")}
            />
          ) : page === "projects" ? (
            <Projects
              projects={filtered}
              onNew={() => setModal("project")}
              onOpen={openProject}
            />
          ) : page === "project" ? (
            <ProjectDetail
              project={selected}
              tasks={tasks}
              onBack={() => setPage("projects")}
              onNewTask={() => setModal("task")}
              onUpdate={updateTask}
              onSaveProject={updateProjectDetails}
              onSaveTask={updateTaskDetails}
              onDeleteTask={removeTask}
              onDeleteProject={() => removeProject(selected)}
            />
          ) : (
            <TasksPage
              projects={projects}
              onOpen={openProject}
              onUpdate={updateTask}
              onDelete={removeTask}
              onError={setError}
            />
          )}
        </div>
      </main>
      {modal === "project" && (
        <Modal title="Create a project" onClose={() => setModal("")}>
          <ProjectForm onSubmit={addProject} close={() => setModal("")} />
        </Modal>
      )}
      {modal === "task" && (
        <Modal title="Add a task" onClose={() => setModal("")}>
          <TaskForm onSubmit={addTask} close={() => setModal("")} />
        </Modal>
      )}
    </div>
  );
}
function Nav({ active, icon, label, count, onClick }) {
  return (
    <button className={`nav-item ${active ? "active" : ""}`} onClick={onClick}>
      {icon}
      <span>{label}</span>
      {count !== undefined && <small>{count}</small>}
    </button>
  );
}
function Auth({ onAuth, error, setError }) {
  const [mode, setMode] = useState("register"),
    [step, setStep] = useState("details"),
    [name, setName] = useState(""),
    [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [code, setCode] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(""),
    [devCodeAvailable, setDevCodeAvailable] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (step === "details" && mode === "register") {
        const d = await onAuth("/auth/register", { name, email, password });
        setNotice(d.message);
        setDevCodeAvailable(d.development_code_available);
        setStep("verify");
      } else if (step === "details") {
        const d = await onAuth("/auth/otp/request", { email });
        setNotice(d.message);
        setDevCodeAvailable(d.development_code_available);
        setStep("otp");
      } else if (step === "verify") {
        const d = await onAuth("/auth/verify-email", { email, code });
        setNotice(d.message);
        setMode("login");
        setStep("details");
        setPassword("");
        setCode("");
        setDevCodeAvailable(false);
      } else {
        const d = await onAuth("/auth/otp/verify", { email, code });
        if (!d.access_token) {
          setNotice(d.message);
          setStep("details");
          setCode("");
          setDevCodeAvailable(false);
        }
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  async function fillLocalCode() {
    try {
      const d = await request(
        `/auth/dev/otp?email=${encodeURIComponent(email)}&purpose=auto`,
      );
      setCode(d.code);
      setNotice("Local development code loaded; no email was sent.");
    } catch (err) {
      setError(err.message);
    }
  }
  const verifying = step === "verify" || step === "otp";
  return (
    <div className="auth-page">
      <div className="auth-left">
        <div className="brand light">
          <div className="brand-icon">
            <Command size={19} />
          </div>
          <span>devconnect</span>
        </div>
        <div className="auth-copy">
          <div className="eyebrow">
            <Sparkles size={14} /> YOUR WORK, IN SYNC
          </div>
          <h1>
            Make great work
            <br />
            <em>happen together.</em>
          </h1>
          <p>
            A calmer, clearer way to plan projects, organize tasks, and keep
            momentum.
          </p>
          <div className="auth-preview">
            <div className="preview-top">
              <span />
              <span />
              <span />
              <b>Workspace overview</b>
            </div>
            <div className="preview-metrics">
              <div>
                <small>Active projects</small>
                <strong>08</strong>
              </div>
              <div>
                <small>Tasks completed</small>
                <strong>76%</strong>
              </div>
              <div>
                <small>On track</small>
                <strong>94%</strong>
              </div>
            </div>
            <div className="preview-bars">
              <i />
              <i />
              <i />
              <i />
              <i />
              <i />
              <i />
            </div>
          </div>
        </div>
        <div className="auth-foot">
          Thoughtful work starts with a clear plan.
        </div>
      </div>
      <div className="auth-right">
        <form className="auth-card" onSubmit={submit}>
          <div className="auth-symbol">
            <Command />
          </div>
          <h2>
            {verifying
              ? step === "verify"
                ? "Verify your email"
                : "Check your inbox"
              : mode === "register"
                ? "Create your workspace"
                : "Welcome back"}
          </h2>
          <p>
            {verifying
              ? `Enter the six-digit code sent to ${email}.`
              : mode === "register"
                ? "Create an account to start organizing your work."
                : "Sign in securely with a one-time email code."}
          </p>
          {error && <div className="form-error">{error}</div>}
          {notice && <div className="secure-note">{notice}</div>}
          {!verifying && mode === "register" && (
            <label>
              Full name
              <input
                required
                minLength="2"
                maxLength="100"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
              />
            </label>
          )}
          {!verifying && (
            <label>
              Email address
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                autoComplete="email"
              />
            </label>
          )}
          {!verifying && mode === "register" && (
            <label>
              Password
              <input
                required
                minLength="10"
                maxLength="128"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 10 characters"
                autoComplete="new-password"
              />
            </label>
          )}
          {verifying && (
            <label>
              Six-digit code
              <input
                required
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength="6"
                value={code}
                onChange={(e) =>
                  setCode(e.target.value.replace(/[^0-9]/g, "").slice(0, 6))
                }
                placeholder="000000"
                autoComplete="one-time-code"
              />
            </label>
          )}
          {verifying && devCodeAvailable && (
            <button
              type="button"
              className="secondary-btn"
              onClick={fillLocalCode}
            >
              Use local development code
            </button>
          )}
          <button className="primary-btn full" disabled={busy}>
            {busy
              ? "Please wait..."
              : verifying
                ? "Verify code"
                : mode === "register"
                  ? "Create account"
                  : "Send sign-in code"}{" "}
            <ArrowRight size={17} />
          </button>
          {verifying ? (
            <div className="auth-switch">
              <button
                type="button"
                onClick={() => {
                  setStep("details");
                  setCode("");
                  setNotice("");
                  setError("");
                  setDevCodeAvailable(false);
                }}
              >
                Back
              </button>
            </div>
          ) : (
            <div className="auth-switch">
              {mode === "register"
                ? "Already have an account?"
                : "New to DevConnect?"}{" "}
              <button
                type="button"
                onClick={() => {
                  setMode(mode === "register" ? "login" : "register");
                  setStep("details");
                  setCode("");
                  setNotice("");
                  setError("");
                  setDevCodeAvailable(false);
                }}
              >
                {mode === "register" ? "Sign in" : "Create account"}
              </button>
            </div>
          )}
          <small className="secure-note">
            <CheckCircle2 size={13} /> Passwords use Argon2id; sign-in uses
            expiring email OTPs.
          </small>
        </form>
      </div>
    </div>
  );
}
function PageHead({ eyebrow, title, desc, action }) {
  return (
    <div className="page-head">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{desc}</p>
      </div>
      {action}
    </div>
  );
}
function Overview({ user, data, projects, onNew, onOpen, onAll }) {
  return (
    <>
      <PageHead
        eyebrow={new Date()
          .toLocaleDateString("en-IN", {
            weekday: "long",
            month: "long",
            day: "numeric",
            year: "numeric",
          })
          .toUpperCase()}
        title={`Good to see you, ${user?.name?.split(" ")[0] || "there"}.`}
        desc="Here's what's happening across your workspace."
        action={
          <button className="primary-btn" onClick={onNew}>
            <Plus size={17} /> New project
          </button>
        }
      />
      <div className="welcome-banner">
        <div className="welcome-copy">
          <div className="banner-tag">
            <Sparkles size={13} /> YOUR WORKSPACE, AT A GLANCE
          </div>
          <h2>
            Turn plans into
            <br />
            <span>real progress.</span>
          </h2>
          <p>Bring your projects, priorities, and next steps into focus.</p>
        </div>
        <div className="banner-art">
          <div className="art-card art-one">
            <span>PROJECT HEALTH</span>
            <b>
              On track <CheckCircle2 size={15} />
            </b>
            <div className="art-line">
              <i />
            </div>
          </div>
          <div className="art-card art-two">
            <div className="art-check">
              <Check size={17} />
            </div>
            <div>
              <b>Milestone reached</b>
              <small>Website redesign</small>
            </div>
          </div>
          <div className="art-ring">
            <div>
              76<small>%</small>
            </div>
          </div>
        </div>
      </div>
      <div className="stats-grid">
        <Stat
          icon={<FolderKanban />}
          label="Total projects"
          value={data?.projects ?? 0}
          note={`${data?.active_projects ?? 0} active`}
          tone="purple"
        />
        <Stat
          icon={<CheckCircle2 />}
          label="Tasks completed"
          value={data?.completed_tasks ?? 0}
          note={`of ${data?.tasks ?? 0} total tasks`}
          tone="green"
        />
        <Stat
          icon={<Activity />}
          label="In progress"
          value={data?.in_progress_tasks ?? 0}
          note="Moving forward"
          tone="blue"
        />
        <Stat
          icon={<Target />}
          label="To do"
          value={data?.todo_tasks ?? 0}
          note="Ready when you are"
          tone="orange"
        />
      </div>
      <section className="section">
        <div className="section-head">
          <div>
            <h2>Your projects</h2>
            <p>Keep an eye on the work that matters.</p>
          </div>
          <button className="text-btn" onClick={onAll}>
            View all <ArrowRight size={15} />
          </button>
        </div>
        {projects.length ? (
          <div className="project-grid">
            {projects.slice(0, 3).map((p) => (
              <ProjectCard key={p.id} p={p} onClick={() => onOpen(p)} />
            ))}
          </div>
        ) : (
          <Empty
            icon={<FolderKanban />}
            title="Your first project starts here"
            text="Create a project to organize tasks and track progress."
            action={
              <button className="primary-btn" onClick={onNew}>
                <Plus size={16} /> Create project
              </button>
            }
          />
        )}
      </section>
      <section className="section">
        <div className="section-head">
          <div>
            <h2>Recent activity</h2>
            <p>Your latest tasks across all projects.</p>
          </div>
        </div>
        {data?.recent_tasks?.length ? (
          <div className="activity-list">
            {data.recent_tasks.map((t) => (
              <div className="activity-row" key={t.id}>
                <div
                  className={`task-check ${t.status === "done" ? "checked" : ""}`}
                >
                  {t.status === "done" && <Check size={13} />}
                </div>
                <div className="activity-task">
                  <b>{t.title}</b>
                  <small>{t.project_name}</small>
                </div>
                <Priority p={t.priority} />
                <Status s={t.status} />
                <span className="activity-date">{fmt(t.due_date)}</span>
              </div>
            ))}
          </div>
        ) : (
          <Empty
            icon={<CheckCircle2 />}
            title="No activity yet"
            text="Tasks you create will show up here."
          />
        )}
      </section>
    </>
  );
}
function Stat({ icon, label, value, note, tone }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${tone}`}>{icon}</div>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      <div className="stat-note">{note}</div>
    </div>
  );
}
function Projects({ projects, onNew, onOpen }) {
  return (
    <>
      <PageHead
        eyebrow="WORKSPACE"
        title="Projects"
        desc="A home for every idea, initiative, and deliverable."
        action={
          <button className="primary-btn" onClick={onNew}>
            <Plus size={17} /> New project
          </button>
        }
      />
      {projects.length ? (
        <div className="project-grid all-projects">
          {projects.map((p) => (
            <ProjectCard key={p.id} p={p} onClick={() => onOpen(p)} />
          ))}
        </div>
      ) : (
        <Empty
          icon={<FolderKanban />}
          title="No projects found"
          text="Create a project or try a different search."
          action={
            <button className="primary-btn" onClick={onNew}>
              <Plus size={16} /> New project
            </button>
          }
        />
      )}
    </>
  );
}
function ProjectCard({ p, onClick }) {
  return (
    <button className="project-card" onClick={onClick}>
      <div className="project-card-top">
        <div
          className="project-mark"
          style={{ background: p.color + "18", color: p.color }}
        >
          <FolderKanban size={19} />
        </div>
        <MoreHorizontal size={19} color="#98a2b3" />
      </div>
      <div className="project-title">{p.name}</div>
      <p>{p.description || "No description added yet."}</p>
      <div className="project-progress-head">
        <span>Progress</span>
        <b>{p.progress}%</b>
      </div>
      <div className="progress-track">
        <i style={{ width: `${p.progress}%`, background: p.color }} />
      </div>
      <div className="project-card-foot">
        <span>
          <CheckCircle2 size={14} />
          {p.completed_count}/{p.task_count} tasks
        </span>
        <span className={`project-status ${p.status}`}>{p.status}</span>
      </div>
    </button>
  );
}
function ProjectDetail({
  project,
  tasks,
  onBack,
  onNewTask,
  onUpdate,
  onSaveProject,
  onSaveTask,
  onDeleteTask,
  onDeleteProject,
}) {
  const [filter, setFilter] = useState("all");
  const [editingProject, setEditingProject] = useState(false);
  const [editingTask, setEditingTask] = useState(null);
  const shown = tasks.filter((t) => filter === "all" || t.status === filter);
  return (
    <>
      <div className="backline">
        <button className="text-btn" onClick={onBack}>
          <ChevronLeft size={16} /> All projects
        </button>
        <button
          className="icon-btn"
          title="Edit project"
          onClick={() => setEditingProject(true)}
        >
          <Settings size={17} />
        </button>
        <button
          className="icon-btn"
          title="Delete project"
          onClick={onDeleteProject}
        >
          <Trash2 size={17} />
        </button>
      </div>
      <PageHead
        eyebrow="PROJECT DETAILS"
        title={project?.name || "Project"}
        desc={
          project?.description ||
          "Manage tasks and track this project’s progress."
        }
        action={
          <button className="primary-btn" onClick={onNewTask}>
            <Plus size={17} /> Add task
          </button>
        }
      />
      <div className="detail-summary">
        <div className="detail-progress">
          <div>
            <span>Overall progress</span>
            <b>{project?.progress || 0}%</b>
          </div>
          <div className="progress-track">
            <i
              style={{
                width: `${project?.progress || 0}%`,
                background: project?.color,
              }}
            />
          </div>
        </div>
        <div className="detail-stat">
          <small>Total tasks</small>
          <b>{tasks.length}</b>
        </div>
        <div className="detail-stat">
          <small>Completed</small>
          <b>{tasks.filter((t) => t.status === "done").length}</b>
        </div>
        <div className="detail-stat">
          <small>In progress</small>
          <b>{tasks.filter((t) => t.status === "in_progress").length}</b>
        </div>
      </div>
      <section className="section">
        <div className="section-head">
          <div>
            <h2>Tasks</h2>
            <p>Break the work into clear next steps.</p>
          </div>
          <div className="filter-pills">
            {[
              ["all", "All"],
              ["todo", "To do"],
              ["in_progress", "In progress"],
              ["done", "Done"],
            ].map(([v, l]) => (
              <button
                key={v}
                className={filter === v ? "selected" : ""}
                onClick={() => setFilter(v)}
              >
                {l}
              </button>
            ))}
          </div>
        </div>
        {shown.length ? (
          <div className="task-table">
            {shown.map((t) => (
              <div className="task-row" key={t.id}>
                <button
                  className={`task-check ${t.status === "done" ? "checked" : ""}`}
                  onClick={() =>
                    onUpdate(t, {
                      status: t.status === "done" ? "todo" : "done",
                    })
                  }
                >
                  {t.status === "done" && <Check size={13} />}
                </button>
                <div className="task-main">
                  <b className={t.status === "done" ? "done-text" : ""}>
                    {t.title}
                  </b>
                  <small>{t.description || "No description"}</small>
                </div>
                <Priority p={t.priority} />
                <select
                  aria-label="Task status"
                  value={t.status}
                  onChange={(e) => onUpdate(t, { status: e.target.value })}
                >
                  <option value="todo">To do</option>
                  <option value="in_progress">In progress</option>
                  <option value="done">Done</option>
                </select>
                <span className="task-due">
                  <CalendarDays size={14} />
                  {fmt(t.due_date)}
                </span>
                <button
                  className="icon-btn"
                  title="Edit task"
                  onClick={() => setEditingTask(t)}
                >
                  <Settings size={15} />
                </button>
                <button
                  className="icon-btn delete-task"
                  onClick={() => onDeleteTask(t)}
                  title="Delete task"
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <Empty
            icon={<CheckCircle2 />}
            title="Nothing in this view"
            text="Add a task or change the filter to see more."
            action={
              <button className="primary-btn" onClick={onNewTask}>
                <Plus size={16} /> Add task
              </button>
            }
          />
        )}
      </section>
      {editingProject && (
        <Modal
          title="Edit project"
          onClose={() => setEditingProject(false)}
        >
          <ProjectForm
            project={project}
            onSubmit={async (form) => {
              await onSaveProject(project, form);
              setEditingProject(false);
            }}
            close={() => setEditingProject(false)}
          />
        </Modal>
      )}
      {editingTask && (
        <Modal title="Edit task" onClose={() => setEditingTask(null)}>
          <TaskForm
            task={editingTask}
            onSubmit={async (form) => {
              await onSaveTask(editingTask, form);
              setEditingTask(null);
            }}
            close={() => setEditingTask(null)}
          />
        </Modal>
      )}
    </>
  );
}
function TasksPage({ projects, onOpen, onUpdate, onDelete, onError }) {
  const [all, setAll] = useState([]);
  const [loading, setLoading] = useState(true);
  const [token] = useState(localStorage.getItem("dc_token"));
  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all(projects.map((p) => request(`/projects/${p.id}`, { token })))
      .then((ds) => {
        if (active) setAll(ds.flatMap((d) => d.tasks || []));
      })
      .catch((error) => {
        if (active) onError(error.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projects, token, onError]);
  return (
    <>
      <PageHead
        eyebrow="WORKSPACE"
        title="My tasks"
        desc="A clear view of everything on your plate."
      />
      <div className="task-table">
        {loading ? (
          <div className="loading">
            <div className="spinner" />
            Loading tasks...
          </div>
        ) : all.length ? (
          all.map((t) => (
            <div className="task-row" key={t.id}>
              <button
                className={`task-check ${t.status === "done" ? "checked" : ""}`}
                onClick={async () => {
                  const updated = await onUpdate(t, {
                    status: t.status === "done" ? "todo" : "done",
                  });
                  if (updated) {
                    setAll((v) =>
                      v.map((x) => (x.id === t.id ? updated : x)),
                    );
                  }
                }}
              >
                {t.status === "done" && <Check size={13} />}
              </button>
              <div className="task-main">
                <b>{t.title}</b>
                <small>{t.project_name}</small>
              </div>
              <Priority p={t.priority} />
              <Status s={t.status} />
              <span className="task-due">{fmt(t.due_date)}</span>
            </div>
          ))
        ) : (
          <Empty
            icon={<CheckCircle2 />}
            title="No tasks yet"
            text="Open a project and add your first task."
            action={
              <button
                className="secondary-btn"
                onClick={() => projects[0] && onOpen(projects[0])}
              >
                Open a project
              </button>
            }
          />
        )}
      </div>
    </>
  );
}
function Priority({ p }) {
  return <span className={`priority ${p}`}>{p}</span>;
}
function Status({ s }) {
  return (
    <span className={`status ${s}`}>
      {s === "in_progress" ? "In progress" : s === "done" ? "Done" : "To do"}
    </span>
  );
}
function Empty({ icon, title, text, action }) {
  return (
    <div className="empty-state">
      <div className="empty-icon">{icon}</div>
      <b>{title}</b>
      <p>{text}</p>
      {action}
    </div>
  );
}
function Modal({ title, onClose, children }) {
  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="modal">
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose}>
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
function ProjectForm({ project, onSubmit, close }) {
  const [name, setName] = useState(project?.name || "");
  const [description, setDescription] = useState(project?.description || "");
  const [color, setColor] = useState(project?.color || "#6c63ff");
  const [status, setStatus] = useState(project?.status || "active");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({ name, description, color, status });
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="modal-form" onSubmit={submit}>
      {err && <div className="form-error">{err}</div>}
      <label>
        Project name
        <input
          required
          minLength="2"
          maxLength="120"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Website redesign"
        />
      </label>
      <label>
        Description
        <textarea
          maxLength="2000"
          rows="3"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="What are you building?"
        />
      </label>
      <label>
        Project color
        <div className="color-options">
          {[
            "#6c63ff",
            "#14b8a6",
            "#f59e0b",
            "#ec4899",
            "#3b82f6",
            "#8b5cf6",
          ].map((c) => (
            <button
              type="button"
              key={c}
              className={color === c ? "chosen" : ""}
              style={{ background: c }}
              onClick={() => setColor(c)}
            />
          ))}
        </div>
      </label>
      <label>
        Project status
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="active">Active</option>
          <option value="completed">Completed</option>
          <option value="archived">Archived</option>
        </select>
      </label>
      <div className="modal-actions">
        <button type="button" className="secondary-btn" onClick={close}>
          Cancel
        </button>
        <button className="primary-btn" disabled={busy}>
          {busy
            ? "Saving..."
            : project
              ? "Save changes"
              : "Create project"}{" "}
          <ArrowRight size={16} />
        </button>
      </div>
    </form>
  );
}
function TaskForm({ task, onSubmit, close }) {
  const [title, setTitle] = useState(task?.title || "");
  const [description, setDescription] = useState(task?.description || "");
  const [priority, setPriority] = useState(task?.priority || "medium");
  const [status, setStatus] = useState(task?.status || "todo");
  const [due, setDue] = useState(
    task?.due_date
      ? new Date(task.due_date).toLocaleDateString("en-CA")
      : "",
  );
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({
        title,
        description,
        priority,
        status,
        due_date: due ? new Date(due + "T12:00:00").toISOString() : null,
      });
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="modal-form" onSubmit={submit}>
      {err && <div className="form-error">{err}</div>}
      <label>
        Task title
        <input
          required
          minLength="2"
          maxLength="180"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="What needs to get done?"
        />
      </label>
      <label>
        Description
        <textarea
          maxLength="3000"
          rows="3"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Add a little context..."
        />
      </label>
      <div className="form-two">
        <label>
          Priority
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
        </label>
        <label>
          Status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="todo">To do</option>
            <option value="in_progress">In progress</option>
            <option value="done">Done</option>
          </select>
        </label>
      </div>
      <label>
        Due date
        <input
          type="date"
          value={due}
          onChange={(e) => setDue(e.target.value)}
        />
      </label>
      <div className="modal-actions">
        <button type="button" className="secondary-btn" onClick={close}>
          Cancel
        </button>
        <button className="primary-btn" disabled={busy}>
          {busy ? "Saving..." : task ? "Save changes" : "Add task"}{" "}
          <ArrowRight size={16} />
        </button>
      </div>
    </form>
  );
}

createRoot(document.getElementById("root")).render(<App />);

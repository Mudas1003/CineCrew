import RecoveryPanel from './RecoveryPanel';
import React, { useState, useEffect, useRef, lazy, Suspense } from "react";
import { motion } from "framer-motion";
import {
  Clapperboard,
  LayoutDashboard,
  Plus,
  PenTool,
  Camera,
  Images,
  Film,
  Wallet,
  CalendarDays,
  Settings,
  ArrowUpRight,
  ArrowRight,
  Menu,
  Bell,
  Sparkles,
  Users,
  FolderOpen,
  Activity,
  X,
} from "lucide-react";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import "./App.css";

const VisualStoryboard = lazy(() => import("./components/VisualStoryboard"));
const AISettings = lazy(() => import("./components/AISettings"));
const DocumentationCentre = lazy(() => import("./components/DocumentationCentre"));
const ProducerOffice = lazy(() => import("./components/ProducerOffice"));
const WritersRoom = lazy(() => import("./components/WritersRoom"));
const DirectorsDesk = lazy(() => import("./components/DirectorsDesk"));
const CinematographyDesk = lazy(() => import("./components/CinematographyDesk"));
const BudgetPlanner = lazy(() => import("./components/BudgetPlanner"));
const SchedulePlanner = lazy(() => import("./components/SchedulePlanner"));
const AgentChat = lazy(() => import("./components/AgentChat"));
const StoryboardStudio = lazy(() => import("./components/StoryboardStudio"));

function WorkspaceLoading() {
  return <div className="draft-note" role="status" aria-live="polite">Loading workspace…</div>;
}

const API = "";
const keys = ["screenwriter", "director", "cinematographer", "producer"];
const fields = ["screenplay", "direction", "cinematography", "production"];
const pages = ["Writers' Room", "Director's Desk", "Cinematography", "Budget"];

const navigation = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "New Production", icon: Plus },
  { name: "Writers' Room", icon: PenTool },
  { name: "Director's Desk", icon: Film },
  { name: "Cinematography", icon: Camera },
  { name: "Storyboard", icon: Images },
  { name: "Producer's Office", icon: Users },
  { name: "Budget", icon: Wallet },
  { name: "Schedule", icon: CalendarDays },
  { name: "Documentation", icon: FolderOpen },
];

const agents = [
  {
    name: "The Screenwriter",
    role: "STORY & SCREENPLAY",
    icon: PenTool,
    number: "01",
    description:
      "Transform raw ideas into compelling stories, meaningful characters and cinematic screenplays.",
  },
  {
    name: "The Director",
    role: "CREATIVE VISION",
    icon: Clapperboard,
    number: "02",
    description:
      "Shape the emotional language, visual identity and creative direction of your production.",
  },
  {
    name: "The Cinematographer",
    role: "VISUAL STORYTELLING",
    icon: Camera,
    number: "03",
    description:
      "Craft cinematic shot lists, camera movements, lighting setups and visual compositions.",
  },
  {
    name: "The Producer",
    role: "PRODUCTION & BUDGET",
    icon: Wallet,
    number: "04",
    description:
      "Optimise your resources, production budget and shooting schedule without compromising your vision.",
  },
];

export default function App({session, logout}) {
  const [active, setActive] = useState(() => {
    try {
      const saved = session.workspace.page;
      return [...navigation.map(item => item.name).filter(name => name !== "New Production"), "Settings", "Production Workspace"].includes(saved) ? saved : "Overview";
    } catch { return "Overview"; }
  });
  const [collapsed, setCollapsed] = useState(false);
  const [modal, setModal] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState(null);

  const [projects, setProjects] = useState(() => {
    try {
      return [];
    } catch {
      return [];
    }
  });

  const draftKey = `cinecrew:new-production:${session.uid}`;
  const [savedDraft] = useState(()=>{try{return JSON.parse(localStorage.getItem(draftKey)||"{}")||{}}catch{return {}}});
  const [title, setTitle] = useState(savedDraft.title || "");
  const [story, setStory] = useState(savedDraft.story ?? "");
  const [budget, setBudget] = useState(savedDraft.budget ?? "");
  const [genre, setGenre] = useState(savedDraft.genre ?? "Drama");
  const [runtime,setRuntime]=useState(savedDraft.runtime ?? 5);
  const [productionType,setProductionType]=useState(savedDraft.productionType ?? "Short Film");
  const [screenplayLanguage,setScreenplayLanguage]=useState(savedDraft.screenplayLanguage ?? "English");
  const [dialogueLanguage,setDialogueLanguage]=useState(savedDraft.dialogueLanguage ?? "Hindi and Hinglish");
  const [instructions,setInstructions]=useState(savedDraft.instructions ?? "");
  useEffect(()=>{fetch(`${API}/api/projects`).then(async r=>{if(!r.ok) throw Error("Could not load database projects");return r.json()}).then(d=>setProjects(d.data)).catch(e=>setError(e.message));},[]);

  useEffect(()=>{try{localStorage.setItem(draftKey,JSON.stringify({title,story,budget,genre,runtime,productionType,screenplayLanguage,dialogueLanguage,instructions}))}catch{}},[draftKey,title,story,budget,genre,runtime,productionType,screenplayLanguage,dialogueLanguage,instructions]);

  function navigate(name) {
    if (name === "New Production") {
      setModal(true);
    } else {
      setActive(name);
    }
  }

  const [projectId, setProjectId] = useState(() => {
    try { return session.workspace.project_id; }
    catch { return null; }
  });
  const [running, setRunning] = useState(false);
  const [health, setHealth] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const current = projects.find(p => p.id === projectId) || projects[projects.length - 1];
  const [saveState,setSaveState]=useState('Saved');
  useEffect(()=>{let live=true;setSaveState('Saving…');const timer=setTimeout(async()=>{try{const r=await fetch('/api/session/workspace',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_id:projectId||null,page:active})});if(!r.ok)throw Error();const d=await r.json();if(live)setSaveState(d.synced?'Saved / synced':'Saved locally / sync pending')}catch{if(live)setSaveState('Save failed')}} ,350);return()=>{live=false;clearTimeout(timer)}},[active,projectId]);
  useEffect(() => {
    const selected = document.querySelector(".sidebar nav .nav-item.active");
    selected?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [active, collapsed]);

  useEffect(() => {
    let alive = true;
    let timer;
    let controller;
    let lastCheck = 0;
    async function check() {
      if (!alive || document.hidden || controller) return;
      clearTimeout(timer);
      lastCheck = Date.now();
      const request = new AbortController();
      controller = request;
      const deadline = setTimeout(() => request.abort(), 10000);
      try {
        const r = await fetch(`${API}/api/health`, { signal: request.signal });
        const d = await r.json();
        if (alive) setHealth(r.ok && d.model_ready === true);
      } catch { if (alive && !document.hidden) setHealth(false); }
      finally {
        clearTimeout(deadline);
        controller = undefined;
        if (alive && !document.hidden) timer = setTimeout(check, 60000);
      }
    }
    function onVisibility() {
      clearTimeout(timer);
      if (!document.hidden && !controller) {
        const remaining = Math.max(0, 60000 - (Date.now() - lastCheck));
        timer = setTimeout(check, remaining);
      }
    }
    document.addEventListener("visibilitychange", onVisibility);
    check();
    return () => {
      alive = false;
      clearTimeout(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);
  function patch(id, update) {
    setProjects(old => old.map(p => p.id === id ? { ...p, ...update(p) } : p));
  }
  async function generate(project) {
    if (lock.current) return;
    lock.current = true;
    setRunning(true); setError(""); setProjectId(project.id); setActive("Production Workspace");
    patch(project.id, () => ({ results: {}, statuses: {}, status: "running", executionTime: null }));
    let completed = false;
    try {
      const response = await fetch(`${API}/api/production/stream`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: project.title, genre: project.genre, story: project.story, budget: Number(project.budget) || 0 })
      });
      if (!response.ok) throw new Error(`Backend returned HTTP ${response.status}: ${await response.text()}`);
      if (!response.body) throw new Error("Streaming is unavailable.");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      function handle(block) {
        const raw = block.split(/\r?\n/).filter(l => l.startsWith("data:")).map(l => l.slice(5).trim()).join("\n");
        if (!raw) return;
        const event = JSON.parse(raw);
        if (event.type === "error") throw new Error(event.message || "Generation failed");
        if (event.type === "agent_started" || event.type === "agent_completed") {
          patch(project.id, p => ({ statuses: { ...p.statuses, [event.agent]: event.type === "agent_started" ? "working" : "done" }, results: { ...p.results, ...(event.output || {}) } }));
        }
        if (event.type === "completed") {
          completed = true;
          patch(project.id, p => ({ status: "completed", results: { ...p.results, ...event.data }, executionTime: event.execution_time, reviewStatus: event.review_status }));
        }
      }
      try {
        while (true) {
          const { value, done } = await reader.read();
          buffer += decoder.decode(value, { stream: !done });
          const blocks = buffer.split(/\r?\n\r?\n/); buffer = blocks.pop();
          blocks.forEach(handle);
          if (done) { if (buffer.trim()) handle(buffer); break; }
        }
      } finally { await reader.cancel().catch(() => {}); reader.releaseLock(); }
      if (!completed) throw new Error("Stream ended before production completed.");
    } catch (err) {
      setError(err.message); patch(project.id, () => ({ status: "error" }));
    } finally { lock.current = false; setRunning(false); }
  }
  async function createProduction(e) {
    e.preventDefault();
    if(lock.current) return;
    lock.current=true;setRunning(true);setError("");
    try {
      const r=await fetch(`${API}/api/projects`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({title:title.trim(),story:story.trim(),genre,budget:Number(budget)||0,runtime:Number(runtime),production_type:productionType,screenplay_language:screenplayLanguage,dialogue_language:dialogueLanguage,creative_instructions:instructions})});
      const d=await r.json();if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:JSON.stringify(d.detail));
      setProjects(old=>[...old,d.data]);setProjectId(d.data.id);setModal(false);setActive("Writers' Room");setTitle("");setStory("");setBudget("");
    } catch(e){setError(e.message)} finally{lock.current=false;setRunning(false)}
  }
  function download(project) {
    const report = `# ${project.title}\n\nGenre: ${project.genre}\n\nBudget: INR ${project.budget || 0}\n\n${project.story}\n\nAI draft — verify costs and creative details.\n\n` + agents.map((a,i) => `## ${a.name}\n\n${project.results?.[fields[i]] || "Not generated"}`).join("\n\n");
    const url = URL.createObjectURL(new Blob([report], {type:"text/markdown;charset=utf-8"}));
    const link = document.createElement("a"); link.href = url; link.download = `${project.title.replace(/[^a-z0-9_-]/gi,"_")}.md`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div className={`app ${collapsed ? "collapsed" : ""}`}>

      {/* SIDEBAR */}

      <aside className="sidebar">
        <div className="brand">
          <Clapperboard size={28} strokeWidth={1.5} />

          <div className="brand-text">
            <h1>CineCrew<span>.</span></h1>
            <p>PRODUCTION STUDIO</p>
          </div>
        </div>

        <div className="nav-label">WORKSPACE</div>

        <nav>
          {navigation.map(({ name, icon: Icon }) => (
            <button
              key={name}
              title={name}
              onClick={() => navigate(name)}
              className={`nav-item ${
                active === name ? "active" : ""
              }`}
            >
              <Icon size={19} strokeWidth={1.6} />
              <span>{name}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <button
            className="nav-item"
            onClick={() => setActive("Settings")}
            title="Settings"
          >
            <Settings size={19} />
            <span>Settings</span>
          </button>

          <div className="system-status">
            <span className="status-dot" />
            <div>
              <p>Local workspace</p>
              <small>{health ? "AI configured / ready" : "AI unavailable"}</small>
            </div>
          </div>
        </div>
      </aside>

      {/* MAIN CONTENT */}

      <main className="main-content">

        <header className="navbar">
          <div className="navbar-left">
            <button
              className="icon-button"
              aria-label="Toggle sidebar"
              onClick={() => setCollapsed(!collapsed)}
            >
              <Menu size={21} />
            </button>

            <span>Studio / {active}</span>
          </div>

          <div className="navbar-right">
            <span className="edition">STUDIO EDITION</span>
            <Bell size={19} strokeWidth={1.5} />
            <span className="cc-save">{saveState}</span><button onClick={logout}>Sign out</button>
          </div>
        </header>

        <div className="dashboard">

          {active === "Settings" && <RecoveryPanel session={session} onRestore={async()=>{const r=await fetch(`${API}/api/projects`);if(r.ok)setProjects((await r.json()).data)}} />}
          {active === "Overview" ? (
            <>
              {/* HERO SECTION */}

              <motion.section
                className="hero"
                initial={{ opacity: 0, y: 15 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5 }}
              >
                <div className="hero-decoration" />

                <div className="hero-content">
                  <div className="eyebrow">
                    <Sparkles size={14} />
                    THE FUTURE OF INDEPENDENT FILMMAKING
                  </div>

                  <h2>
                    Every great film
                    <br />
                    begins with <em>a vision.</em>
                  </h2>

                  <p>
                    Your imagination. Your direction.
                    An entire intelligent production crew
                    working alongside you.
                  </p>

                  <button
                    className="gold-button"
                    onClick={() => setModal(true)}
                  >
                    <Plus size={18} />
                    New Production
                    <ArrowRight size={17} />
                  </button>
                </div>

                <div className="hero-caption">
                  IMAGINE. CREATE. DIRECT.
                </div>
              </motion.section>

              {/* STATISTICS */}

              <section className="stats-grid">
                {[
                  {
                    label: "Productions",
                    value: String(projects.length).padStart(2, "0"),
                    icon: FolderOpen,
                  },
                  {
                    label: "Crew Roles",
                    value: "04",
                    icon: Users,
                  },
                  {
                    label: "Active AI Tasks",
                    value: running ? "01" : "00",
                    icon: Activity,
                  },
                  {
                    label: "AI API Cost",
                    value: "₹0",
                    icon: Wallet,
                  },
                ].map(({ label, value, icon: Icon }) => (
                  <div className="stat-card" key={label}>
                    <div>
                      <p>{label}</p>
                      <h3>{value}</h3>
                    </div>
                    <Icon size={22} strokeWidth={1.4} />
                  </div>
                ))}
              </section>

              {/* AI CREW */}

              <section className="crew-section">
                <div className="section-heading">
                  <div>
                    <span className="eyebrow">MEET YOUR COLLABORATORS</span>
                    <h2>Your creative crew.</h2>
                    <p>
                      Four specialised roles. One creative vision.
                    </p>
                  </div>

                  <span className="crew-status">
                    <span className="status-dot" />
                    {health ? "AI configured / ready" : "AI unavailable"}
                  </span>
                </div>

                <div className="agents-grid">
                  {agents.map((agent, index) => {
                    const Icon = agent.icon;

                    return (
                      <motion.button
                        className="agent-card"
                        key={agent.name}
                        initial={{ opacity: 0, y: 15 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ delay: index * 0.08 }}
                        onClick={() => setSelectedAgent(agent)}
                      >
                        <div className="agent-top">
                          <div className="agent-icon">
                            <Icon size={25} strokeWidth={1.4} />
                          </div>

                          <span className="agent-number">
                            / {agent.number}
                          </span>
                        </div>

                        <span className="agent-role">
                          {agent.role}
                        </span>

                        <h3>{agent.name}</h3>
                        <p>{agent.description}</p>

                        <div className="agent-footer">
                          <span>Chat with agent</span>
                          <ArrowUpRight size={20} />
                        </div>
                      </motion.button>
                    );
                  })}
                </div>
              </section>

              {/* RECENT PRODUCTIONS */}

              <section className="projects-section">
                <div className="section-heading">
                  <div>
                    <span className="eyebrow">YOUR WORKSPACE</span>
                    <h2>Recent productions.</h2>
                  </div>
                </div>

                {projects.length === 0 ? (
                  <div className="empty-state">
                    <Clapperboard size={35} strokeWidth={1} />
                    <h3>Your next masterpiece awaits.</h3>
                    <p>Create your first production to get started.</p>

                    <button
                      className="outline-button"
                      onClick={() => setModal(true)}
                    >
                      <Plus size={16} /> Create Production
                    </button>
                  </div>
                ) : (
                  <div className="projects-grid">
                    {projects.map((project) => (
                      <article
                        className="project-card"
                        key={project.id}
                      >
                        <Film size={24} />
                        <small>{project.genre}</small>
                        <h3>{project.title}</h3>
                        <p>{project.story}</p>
                        <span>Budget: ₹{project.budget || "Not set"}</span>
                        <div className="project-actions"><button className="outline-button" onClick={() => {setProjectId(project.id); setActive("Production Workspace");}}>Open production <ArrowRight size={15}/></button></div>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </>
          ) : active === "Settings" && !session.admin ? <p>AI settings are managed by the administrator.</p> : active === "Settings" ? <Suspense fallback={<WorkspaceLoading />}> <AISettings /> </Suspense> : current && (active === "Production Workspace" || active === "Producer's Office" || pages.includes(active) || active === "Schedule" || active === "Storyboard" || active === "Documentation") ? (
            <section className="live-workspace">
              <div className="section-heading"><div><span className="eyebrow">PRODUCTION WORKSPACE</span><h2>{current.title}</h2><p>{current.genre} · ₹{current.budget || 0}</p></div><button className="outline-button" onClick={() => setActive("Overview")}>Back to overview</button></div>
              <label className="eyebrow">SELECT PRODUCTION</label>
              <select className="production-select" value={current.id} onChange={e => setProjectId(projects.find(p=>String(p.id)===e.target.value)?.id)}>{projects.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select>
              {active === "Producer's Office" && (typeof current.id === "string" ? <Suspense fallback={<WorkspaceLoading />}> <ProducerOffice key={current.id} production={current} onApproved={p=>patch(p.id,()=>p)} onDocumentation={()=>setActive("Documentation")} /> </Suspense> : <p>Create a database production first.</p>)}
              {active === "Documentation" && <Suspense fallback={<WorkspaceLoading />}> <DocumentationCentre key={current.id} production={current} /> </Suspense>}
               {active === "Budget" && current && (
  <div style={{ marginTop: 32, marginBottom: 32 }}>
    <Suspense fallback={<WorkspaceLoading />}> <BudgetPlanner
      key={current.id}
      production={current}
    /> </Suspense>
  </div>
)}

{active === "Schedule" && current && (
  <div style={{ marginTop: 32, marginBottom: 32 }}>
    <Suspense fallback={<WorkspaceLoading />}> <SchedulePlanner
      key={current.id}
      production={current}
    /> </Suspense>
  </div>
)}

{active === "Storyboard" && current && (
  <div style={{ marginTop: 32, marginBottom: 32 }}>
    {typeof current.id === "string" ? <Suspense fallback={<WorkspaceLoading />}> <VisualStoryboard key={current.id} production={current} /> </Suspense> : <Suspense fallback={<WorkspaceLoading />}> <StoryboardStudio key={current.id} production={current} /> </Suspense>}
  </div>
)}
              {typeof current.id === "string" && (active === "Writers' Room" || active === "Production Workspace") && <Suspense fallback={<WorkspaceLoading />}> <WritersRoom key={current.id} production={current} onApproved={()=>setActive("Director's Desk")} /> </Suspense>}
              {typeof current.id === "string" && active === "Director's Desk" && (
                <Suspense fallback={<WorkspaceLoading />}> <DirectorsDesk key={current.id} production={current} /> </Suspense>
              )}
              {typeof current.id === "string" && active === "Cinematography" && (
                <Suspense fallback={<WorkspaceLoading />}> <CinematographyDesk
                  key={current.id}
                  production={current}
                /> </Suspense>
              )}
              {typeof current.id !== "string" && active !== "Storyboard" && (
                <>
              <div className="live-progress"><div className="live-progress-label"><span>{current.status === "completed" ? "Generation complete" : running && current.status === "running" ? "Your crew is working" : "Production draft"}</span><span>{keys.filter(k => current.statuses?.[k] === "done").length}/4 agents</span></div><div className="progress-track"><div style={{width: `${keys.filter(k => current.statuses?.[k] === "done").length * 25}%`}} /></div>{current.executionTime != null && <small>{current.executionTime}s execution time</small>}</div>
              {error && <p role="alert" className="generation-error">{error}</p>}
              <div className="project-actions"><button className="gold-button" disabled={running} onClick={() => generate(current)}>{current.results && Object.keys(current.results).length ? "Regenerate production" : "Generate production"}</button><button className="outline-button" disabled={!current.results || !Object.keys(current.results).length} onClick={() => download(current)}>Download report</button></div>
              <p className="draft-note">AI-generated drafts may be incomplete. Verify budgets and production details before use.</p>
              {active === "Schedule" && <p className="draft-note">Schedule suggestions, when available, are included in the producer's draft.</p>}
              {agents.map((agent,i) => {
                if (pages.includes(active) && pages[i] !== active || active === "Schedule" && i !== 3) return null;
                const Icon = agent.icon;
                const status = current.statuses?.[keys[i]] || "waiting";
                const output = current.results?.[fields[i]];
                return <article className="live-agent" key={agent.name}><div className="live-agent-header"><div className="agent-icon"><Icon size={23}/></div><div><span className="eyebrow">{agent.role}</span><h3>{agent.name}</h3></div><span className={`live-status ${status}`}>{status === "done" ? "Completed" : status === "working" && running ? "Working…" : "Waiting"}</span></div>{output ? <div className="markdown-output"><ReactMarkdown remarkPlugins={[remarkGfm]}>{String(output)}</ReactMarkdown></div> : <p className="draft-note">{status === "working" && running ? "Generating your creative draft…" : "No output yet."}</p>}</article>;
              })}
                </>
              )}
            </section>
          ) : (
            <section className="placeholder">
              <span className="eyebrow">CINECREW STUDIO</span>
              <h2>{active}</h2>
              <p>{active === "Settings" ? "AI engine: " + (health ? "connected" : "unavailable") : "Create a production to access this workspace."}</p>

              <button
                className="outline-button"
                onClick={() => setActive("Overview")}
              >
                Back to overview
              </button>
            </section>
          )}

          <footer className="footer">
            <span>CineCrew © 2026</span>
            <span>Made for storytellers.</span>
          </footer>
        </div>
      </main>

      {/* NEW PRODUCTION MODAL */}

      {modal && (
        <div className="modal-overlay">
          <motion.div
            className="modal"
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
          >
            <button
              className="close-button"
              aria-label="Close modal"
              onClick={() => setModal(false)}
            >
              <X size={22} />
            </button>

            <span className="eyebrow">A NEW BEGINNING</span>
            <h2>Start your production.</h2>
            <p>Tell us about the story you want to bring to life.</p>

            <form onSubmit={createProduction}>
              <label>Production title</label>
              <input
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Enter your film title"
              />

              <label>Genre</label>
              <select
                value={genre}
                onChange={(e) => setGenre(e.target.value)}
              >
                {[
                  "Drama",
                  "Romance",
                  "Comedy",
                  "Romantic Comedy",
                  "Thriller",
                  "Horror",
                  "Action",
                  "Documentary",
                ].map((item) => (
                  <option key={item}>{item}</option>
                ))}
              </select>

              <label>Story / Concept</label>
              <textarea
                required
                rows={4}
                value={story}
                onChange={(e) => setStory(e.target.value)}
                placeholder="Every great film begins with an idea..."
              />

              <label>Estimated budget (INR)</label>
              <input
                type="number"
                min="0"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                placeholder="50000"
              />

              <label>Runtime (minutes)</label><input type="number" min="1" max="300" required value={runtime} onChange={e=>setRuntime(e.target.value)}/>
              <label>Production type</label><select value={productionType} onChange={e=>setProductionType(e.target.value)}>{["Short Film","Feature Film","Mini Series","Web Series","Documentary","Music Video","Advertisement"].map(t=><option key={t}>{t}</option>)}</select>
              <label>Screenplay language</label><input required value={screenplayLanguage} onChange={e=>setScreenplayLanguage(e.target.value)}/>
              <label>Dialogue language</label><input required value={dialogueLanguage} onChange={e=>setDialogueLanguage(e.target.value)}/>
              <label>Creative instructions</label><textarea value={instructions} onChange={e=>setInstructions(e.target.value)}/>
              {error && <p role="alert" className="generation-error">{error}</p>}
              <button className="gold-button" type="submit" disabled={running}>
                {running ? "Crew is busy" : "Create Production"} <ArrowRight size={18} />
              </button>
            </form>
          </motion.div>
        </div>
      )}

      {/* AGENT DETAILS MODAL */}

      {/* AGENT CHAT MODAL */}

{selectedAgent && (
  <div className="modal-overlay agent-chat-overlay">
    <motion.div
      className="agent-chat-modal"
      role="dialog"
      aria-modal="true"
      aria-label="AI creative consultation"
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.25 }}
    >
      <button
        className="close-button"
        aria-label="Close agent chat"
        onClick={() => setSelectedAgent(null)}
      >
        <X size={22} />
      </button>

      <Suspense fallback={<WorkspaceLoading />}> <AgentChat
        key={`${current?.id || "general"}-${selectedAgent.number}`}
        agent={selectedAgent}
        agentKey={keys[agents.indexOf(selectedAgent)]}
        production={current}
      /> </Suspense>
    </motion.div>
  </div>
)}
    </div>
  );
}

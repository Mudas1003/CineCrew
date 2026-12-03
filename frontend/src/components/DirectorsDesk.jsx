
import React, {
  useState,
  useEffect,
  useCallback
} from "react";

import {
  Film,
  Clapperboard,
  CheckCircle2,
  LoaderCircle,
  LockKeyhole,
  Play,
  Square,
  Palette,
  Clock
} from "lucide-react";

import "./DirectorsDesk.css";

const API = "http://localhost:8000";

function formatLabel(value) {
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, char => char.toUpperCase());
}

async function request(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options.headers
    }
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed."
    );
  }

  return data.data;
}

function ContentValue({ value }) {
  if (value === null || value === undefined) {
    return <span className="dd-muted">Not specified</span>;
  }

  if (Array.isArray(value)) {
    return (
      <div className="dd-value-list">
        {value.map((item, index) => (
          <div className="dd-list-item" key={index}>
            <ContentValue value={item} />
          </div>
        ))}
      </div>
    );
  }

  if (typeof value === "object") {
    return (
      <div className="dd-nested">
        {Object.entries(value).map(([key, item]) => (
          <div key={key}>
            <strong>{formatLabel(key)}</strong>
            <ContentValue value={item} />
          </div>
        ))}
      </div>
    );
  }

  return <p>{String(value)}</p>;
}

function ContentCards({ data, exclude = [] }) {
  if (!data) return null;

  return (
    <div className="dd-content-grid">
      {Object.entries(data)
        .filter(([key, value]) => !exclude.includes(key) && value != null && value !== "" && (!Array.isArray(value) || value.length))
        .map(([key, value]) => (
          <article className="dd-content-card" key={key}>
            <h3>{formatLabel(key)}</h3>
            <ContentValue value={value} />
          </article>
        ))}
    </div>
  );
}

export default function DirectorsDesk({
  production,
  project,
  onApproved
}) {
  const current = production || project;
  const projectId = current?.id;

  const [projectData, setProjectData] = useState(null);
  const [treatment, setTreatment] = useState(null);
  const [job, setJob] = useState(null);
  const [mode, setMode] = useState("professional");
  const [tab, setTab] = useState("vision");
  const [selectedScene, setSelectedScene] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editor,setEditor] = useState(null);
  const [feedback,setFeedback] = useState("");
  const [versions,setVersions] = useState([]);
  const [historical,setHistorical] = useState(null);
  const [elapsed, setElapsed] = useState(0);

  const base = `/api/projects/${projectId}`;

  const loadData = useCallback(async () => {
    if (!projectId) return;

    const details = await request(base);

    setProjectData(details);

    const writer = details.departments?.find(
      item => item.department === "screenwriter"
    );

    if (writer?.status !== "approved") {
      setTreatment(null);
      setJob(null);
      return;
    }

    const [directorData, jobData] = await Promise.all([
      request(`${base}/director`),
      request(`${base}/director/job`)
    ]);

    setTreatment(directorData);
    setJob(jobData);

    if (jobData?.mode) {
      setMode(jobData.mode);
    }
  }, [projectId, base]);

  useEffect(() => {
    setLoading(true);
    setError("");
    setSelectedScene(0); setEditor(null); setHistorical(null); setVersions([]);
    setTab("vision");
    setTreatment(null);
    setJob(null);
    setProjectData(null);

    loadData()
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  }, [loadData]);

  const running =
    job?.status === "running" ||
    job?.status === "stopping";

  useEffect(() => {
    if (!running) return;

    let cancelled = false;
    let timer;

    async function poll() {
      try {
        const latest = await request(
          `${base}/director/job`
        );

        if (cancelled) return;

        setJob(latest);

        if (latest?.status === "completed") {
          await loadData();
          return;
        }

        if (
          latest?.status === "running" ||
          latest?.status === "stopping"
        ) {
          timer = setTimeout(poll, 2000);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message);
          timer = setTimeout(poll, 5000);
        }
      }
    }

    timer = setTimeout(poll, 1500);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [running, base, loadData]);

  useEffect(() => {
    if (!running) {
      setElapsed(0);
      return;
    }

    const started = Date.now();

    const timer = setInterval(() => {
      setElapsed(
        Math.floor((Date.now() - started) / 1000)
      );
    }, 1000);

    return () => clearInterval(timer);
  }, [running]);

  async function startGeneration() {
    setBusy(true);
    setError("");

    try {
      const result = await request(
        `${base}/director/job/start`,
        {
          method: "POST",
          body: JSON.stringify({ mode })
        }
      );

      setJob(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function stopGeneration() {
    setBusy(true);
    setError("");

    try {
      const result = await request(
        `${base}/director/job/stop`,
        { method: "POST" }
      );

      setJob(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function approveTreatment() {
    if (!treatment?.version) return;

    const confirmed = window.confirm(
      "Approve this director treatment and unlock Cinematography?"
    );

    if (!confirmed) return;

    setBusy(true);
    setError("");

    try {
      const updatedProject = await request(
        `${base}/approve`,
        {
          method: "POST",
          body: JSON.stringify({
            department: "director",
            version: treatment.version
          })
        }
      );

      await loadData();

      if (onApproved) {
        onApproved(updatedProject);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const writerState = projectData?.departments?.find(
    item => item.department === "screenwriter"
  );

  const directorState = projectData?.departments?.find(
    item => item.department === "director"
  );

  const approved =
    directorState?.status === "approved";

  const locked =
    writerState?.status !== "approved";

  const vision = historical ? historical.vision : running
    ? job?.vision
    : treatment?.vision || job?.vision;

  const scenes = historical ? historical.scenes : running
    ? job?.scenes || []
    : treatment?.scenes?.length
      ? treatment.scenes
      : job?.scenes || [];

  const scene = scenes[selectedScene] || scenes[0];

  const progress = Math.max(
    0,
    Math.min(100, Number(job?.progress) || 0)
  );

  const resumable =
    job?.status === "failed" ||
    job?.status === "paused";

  const hasDraft = Boolean(treatment?.version);

  const groups = {
    "Creative direction": ["scene_objective","emotional_tone","opening_beat","closing_beat"],
    "Actor performance & blocking": ["blocking","performance_direction","dialogue_delivery","facial_expressions","body_language"],
    "Costumes & appearance": ["costumes","makeup_and_hair"],
    "Set design & props": ["set_design","props"],
    "Visual treatment & lighting": ["visual_approach","lighting_mood"],
    "Sound & editing": ["sound_and_music","editing_notes"],
    "Continuity & rehearsals": ["continuity_notes","rehearsal_notes","production_considerations"]
  };
  function openEditor(target, manual) {
    const keys = target ? Object.values(groups).flat() : Object.keys(vision || {});
    const source = target || vision;
    setFeedback(""); setEditor({number:target?.scene_number ?? null,manual,fields:Object.fromEntries(keys.map(k=>[k,source[k] || ""]))});
  }
  async function saveEdit(){
    if (!editor || (!editor.manual && !feedback.trim())) return;
    if (approved && !window.confirm("Saving a revision removes approval and invalidates downstream work. Continue?")) return;
    setBusy(true); setError("");
    try { await request(`${base}/director/edit`,{method:"POST",body:JSON.stringify({expected_version:treatment.version,scene_number:editor.number,feedback,fields:editor.manual?editor.fields:null})}); setEditor(null); await loadData(); }
    catch(e){setError(e.message);} finally{setBusy(false);}
  }
  async function downloadPdf(number){
    setError("");
    try {const q=new URLSearchParams({version:String(historical?.version || treatment.version)}); if(number!=null)q.set("scene_number",number); const r=await fetch(`${API}${base}/director/export/pdf?${q}`); if(!r.ok)throw new Error("PDF export failed: "+r.status); const url=URL.createObjectURL(await r.blob()); const a=document.createElement("a"); a.href=url;a.download=`Director_V${q.get("version")}${number!=null?"_Scene"+number:""}.pdf`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000); }catch(e){setError(e.message);}
  }
  async function showVersions(){try{setVersions(await request(`${base}/director/versions`));setTab("versions");}catch(e){setError(e.message);}}
  const editable=hasDraft && !running && !busy && !historical && !resumable;
  function tools(target){return <div className="dd-actions dd-edit-tools">{editable && <><button className="dd-button" onClick={()=>openEditor(target,false)}>Revise with AI</button><button className="dd-button" onClick={()=>openEditor(target,true)}>Edit manually</button></>}{hasDraft && !running && <button className="dd-button" onClick={()=>downloadPdf(target?.scene_number)}>Download PDF</button>}</div>}
  return (
    <section className="dd">

      <header className="dd-header">
        <span className="dd-eyebrow">
          DEPARTMENT 02 / CREATIVE DIRECTION
        </span>

        <h1>Director's Desk.</h1>

        <p>
          From screenplay to cinematic vision.
        </p>
      </header>

      {error && (
        <div className="dd-error">
          {error}
          <button onClick={() => {
            setError("");
            loadData().catch(
              err => setError(err.message)
            );
          }}>
            Refresh
          </button>
        </div>
      )}

      {editor && <div className="dd-panel dd-editor"><h2>{editor.manual?"Manual edit":"AI revision"} · {editor.number==null?"Creative vision":`Scene ${editor.number}`}</h2><p className="dd-muted">Saving creates a new version. Other scenes remain unchanged.</p>{editor.manual?Object.entries(editor.fields).map(([k,v])=><label key={k}>{formatLabel(k)}<textarea value={v} disabled={busy} onChange={e=>setEditor(old=>({...old,fields:{...old.fields,[k]:e.target.value}}))}/></label>):<textarea placeholder="Describe your creative changes" value={feedback} disabled={busy} onChange={e=>setFeedback(e.target.value)}/>}<div className="dd-actions"><button className="dd-button dd-primary" disabled={busy} onClick={saveEdit}>{busy?"Saving…":"Save new version"}</button><button className="dd-button" disabled={busy} onClick={()=>setEditor(null)}>Cancel</button></div></div>}
      {loading ? (
        <div className="dd-panel dd-loading">
          <LoaderCircle className="dd-spin" />
          Loading director workspace...
        </div>
      ) : !projectData ? (
        <div className="dd-panel">
          Unable to load production.
        </div>
      ) : locked ? (
        <div className="dd-locked">
          <LockKeyhole size={36} />

          <h2>Screenplay approval required</h2>

          <p>
            Complete and approve your screenplay
            in the Writers' Room to unlock
            creative direction.
          </p>
        </div>
      ) : (
        <>
          <div className="dd-stats">
            <div className="dd-stat">
              <span>Screenplay</span>
              <strong>
                V{writerState?.approved_version}
              </strong>
            </div>

            <div className="dd-stat">
              <span>Directed scenes</span>
              <strong>
                {scenes.length}
              </strong>
            </div>

            <div className="dd-stat">
              <span>Treatment</span>
              <strong>
                {hasDraft
                  ? `Draft ${treatment.version}`
                  : "—"}
              </strong>
            </div>

            <div className="dd-stat">
              <span>Status</span>
              <strong>
                {running
                  ? "Generating"
                  : formatLabel(
                      directorState?.status || "ready"
                    )}
              </strong>
            </div>
          </div>

          {hasDraft && !running && <div className="dd-actions"><button className="dd-button" onClick={()=>downloadPdf(null)}>Download treatment PDF</button><button className="dd-button" onClick={showVersions}>Versions</button>{historical && <button className="dd-button" onClick={()=>{setHistorical(null);setTab("vision");}}>Return to current draft</button>}</div>}
          {!approved && !historical && (
            <div className="dd-panel dd-generation">
              <div className="dd-generation-header">
                <div>
                  <h3>AI Creative Direction</h3>
                  <p>
                    Build a complete director's
                    treatment from the approved screenplay.
                  </p>
                </div>

                <Clapperboard size={28} />
              </div>

              <label className="dd-mode">
                Generation mode

                <select
                  value={mode}
                  disabled={running || busy || resumable}
                  onChange={e => setMode(e.target.value)}
                >
                  <option value="quick">
                    Quick Draft
                  </option>

                  <option value="professional">
                    Professional
                  </option>
                </select>
              </label>

              {(running || resumable) && (
                <div className="dd-progress-section">
                  <div className="dd-progress-label">
                    <span>
                      {running && (
                        <LoaderCircle
                          size={15}
                          className="dd-spin"
                        />
                      )}
                      {job.stage}
                    </span>

                    <strong>{progress}%</strong>
                  </div>

                  <div className="dd-progress-track">
                    <div
                      style={{ width: `${progress}%` }}
                    />
                  </div>

                  <div className="dd-progress-meta">
                    <span>
                      {job.completed_scenes || 0}/
                      {job.total_scenes} scenes saved
                    </span>

                    {running && (
                      <span>
                        <Clock size={13} />
                        {elapsed}s viewing session
                      </span>
                    )}
                  </div>
                </div>
              )}

              {job?.error && (
                <div className="dd-error">
                  {job.error}
                </div>
              )}

              <div className="dd-actions">
                {running ? (
                  <button
                    className="dd-button"
                    disabled={busy}
                    onClick={stopGeneration}
                  >
                    <Square size={15} />
                    Stop generation
                  </button>
                ) : (
                  <button
                    className="dd-button dd-primary"
                    disabled={busy}
                    onClick={startGeneration}
                  >
                    {busy
                      ? <LoaderCircle
                          size={16}
                          className="dd-spin"
                        />
                      : <Play size={16} />}

                    {resumable
                      ? "Resume generation"
                      : hasDraft
                        ? "Generate new treatment"
                        : "Generate director treatment"}
                  </button>
                )}
              </div>
            </div>
          )}

          {approved && (
            <div className="dd-approved">
              <CheckCircle2 size={20} />

              Director treatment approved.
              Cinematography is unlocked.
            </div>
          )}

          {(vision || scenes.length > 0) && (
            <>
              <nav className="dd-tabs">
                <button
                  className={
                    tab === "vision" ? "active" : ""
                  }
                  onClick={() => setTab("vision")}
                >
                  <Palette size={16} />
                  Creative Vision
                </button>

                <button
                  className={
                    tab === "scenes" ? "active" : ""
                  }
                  onClick={() => setTab("scenes")}
                >
                  <Film size={16} />
                  Scene Direction
                </button>
              </nav>

              {tab === "versions" && <div className="dd-panel"><h2>Version history</h2>{versions.map(v=><div className="dd-version-row" key={v.version}><span>V{v.version} · {v.created_at} · {v.feedback}</span><button className="dd-button" onClick={async()=>{try{setHistorical(await request(`${base}/director/versions/${v.version}`));setSelectedScene(0);setTab("vision");}catch(e){setError(e.message);}}}>View</button></div>)}</div>}
              {historical && <p className="dd-muted">Viewing historical V{historical.version} (read only)</p>}
              {tab === "vision" && (
                <div className="dd-section">
                  <h2>The Director's Vision</h2>

                  <p className="dd-muted">
                    The creative foundation of
                    your production.
                  </p>

                  {tools(null)}<ContentCards data={vision} />
                </div>
              )}

              {tab === "scenes" && (
                <div className="dd-scene-workspace">
                  <aside className="dd-navigator">
                    <span className="dd-eyebrow">
                      SCENE NAVIGATOR
                    </span>

                    {scenes.map((item, index) => (
                      <button
                        key={index}
                        className={
                          selectedScene === index
                            ? "active"
                            : ""
                        }
                        onClick={() =>
                          setSelectedScene(index)
                        }
                      >
                        <small>
                          SCENE {String(
                            item.scene_number || index + 1
                          ).padStart(2, "0")}
                        </small>

                        <strong>
                          {item.title ||
                            item.heading ||
                            `Scene ${index + 1}`}
                        </strong>
                      </button>
                    ))}
                  </aside>

                  <main className="dd-scene-main">
                    {scene ? (
                      <>
                        <div className="dd-scene-heading">
                          <span className="dd-eyebrow">
                            SCENE {scene.scene_number ||
                              selectedScene + 1}
                          </span>

                          <h2>
                            {scene.title ||
                              scene.heading ||
                              "Scene Direction"}
                          </h2>

                          <p>{scene.heading}</p>
                        </div>

                        <p className="dd-muted">{Math.floor((scene.estimated_duration || 0)/60)} min {(scene.estimated_duration || 0)%60} sec · Source scene V{scene.source_scene_version || "—"}</p>
                        {tools(scene)}
                        {Object.entries(groups).map(([name,keys],i)=><details className="dd-group" key={name} open={i===0}><summary>{name}</summary><ContentCards data={Object.fromEntries(keys.map(k=>[k,scene[k]]))}/></details>)}
                        {!!scene.quality_warnings?.length && <ContentCards data={{quality_warnings:scene.quality_warnings}}/>}

                      </>
                    ) : (
                      <div className="dd-panel">
                        No directed scenes available yet.
                      </div>
                    )}
                  </main>
                </div>
              )}

              {hasDraft &&
                !approved && !historical && !editor &&
                !running &&
                directorState?.status === "review" && (
                  <div className="dd-approval-panel">
                    <div>
                      <h3>Ready for creative approval?</h3>

                      <p>
                        Review the vision and every scene
                        before passing the treatment
                        to Cinematography.
                      </p>
                    </div>

                    <button
                      className="dd-button dd-primary"
                      disabled={busy}
                      onClick={approveTreatment}
                    >
                      <CheckCircle2 size={18} />
                      Approve & Continue
                    </button>
                  </div>
                )}
            </>
          )}
        </>
      )}
    </section>
  );
}


import React, {
  useState,
  useEffect,
  useCallback
} from "react";

import {
  Camera,
  Film,
  Sun,
  Briefcase,
  History,
  Play,
  Square,
  Download,
  Pencil,
  Sparkles,
  CheckCircle,
  LoaderCircle,
  X,
  Lock
} from "lucide-react";

import "./CinematographyDesk.css";
import LightingStudio from "./LightingStudio";

const API = "http://localhost:8000";

const FIELDS = [
  ["shot_size", "Shot Size"],
  ["camera", "Camera"],
  ["style", "Style"],
  ["characters", "Characters"],
  ["props", "Props"],
  ["action", "Action"],
  ["dialogue", "Dialogue"],
  ["blocking", "Blocking"]
];

const TABS = [
  { name: "Shot List", icon: Film },
  { name: "Camera Setup", icon: Camera },
  { name: "Lighting", icon: Sun },
  { name: "Equipment", icon: Briefcase },
  { name: "Versions", icon: History }
];

const TECHNICAL_GROUPS = {
  "Camera Setup": [
    "camera_setup",
    "lens_selection",
    "resolution",
    "frame_rate",
    "aspect_ratio",
    "color_profile",
    "camera_support",
    "exposure_strategy"
  ],
  Lighting: [
    "lighting_strategy",
    "natural_light",
    "practical_lights",
    "color_palette",
    "continuity_notes"
  ],
  Equipment: [
    "equipment_required",
    "equipment_rental",
    "budget_considerations",
    "safety_considerations"
  ]
};

function label(value) {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, c => c.toUpperCase());
}

function shotLabel(number) {
  let result = "";

  while (number > 0) {
    number--;
    result =
      String.fromCharCode(65 + number % 26) + result;
    number = Math.floor(number / 26);
  }

  return result;
}

async function request(path, method = "GET", body) {
  const response = await fetch(`${API}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json"
    },
    ...(body !== undefined
      ? { body: JSON.stringify(body) }
      : {})
  });

  const result = await response.json();

  if (!response.ok) {
    throw new Error(
      typeof result.detail === "string"
        ? result.detail
        : JSON.stringify(
            result.detail || "Request failed."
          )
    );
  }

  return result.data;
}

export default function CinematographyDesk({
  production,
  onApproved
}) {
  const projectPath = `/api/projects/${production.id}`;
  const base = `${projectPath}/cinematography`;

  const [project, setProject] = useState(null);
  const [plan, setPlan] = useState(null);
  const [job, setJob] = useState(null);

  const [mode, setMode] = useState("quick");
  const [tab, setTab] = useState("Shot List");

  const [selectedScene, setSelectedScene] =
    useState(null);

  const [selectedShot, setSelectedShot] =
    useState(null);

  const [versions, setVersions] = useState([]);
  const [historical, setHistorical] = useState(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [editor, setEditor] = useState(null);
  const [feedback, setFeedback] = useState("");
  const [techEdit,setTechEdit]=useState(null);
  const [sceneFeedback,setSceneFeedback]=useState("");
  function reviseScene(){
    if(!editable || !sceneFeedback.trim()) return;
    perform("Revising scene coverage",async()=>{
      setPlan(await request(`${base}/scenes/${scene.scene_number}/revise`,"POST",{expected_version:plan.version,feedback:sceneFeedback.trim()}));
      setSceneFeedback(""); setSelectedShot(null); await refresh(); setNotice("Scene revised. Review technical plan and saved lighting layout for consistency.");
    });
  }
  function saveTechnical(){
    if(!editable || !techEdit) return;
    perform("Saving technical recommendations",async()=>{
      setPlan(await request(`${base}/technical-plan`,"PUT",{expected_version:techEdit.version,fields:techEdit.fields}));
      setTechEdit(null); await refresh(); setNotice("Technical plan saved as a new version.");
    });
  }

  const running = ["running", "stopping"].includes(
    job?.status
  );

  const department = project?.departments?.find(
    d => d.department === "cinematographer"
  );

  const director = project?.departments?.find(
    d => d.department === "director"
  );

  const writer = project?.departments?.find(
    d => d.department === "screenwriter"
  );

  const locked =
    writer?.status !== "approved" ||
    director?.status !== "approved";

  const approved =
    department?.status === "approved";

  const displayPlan = historical || plan;

  const scenes = historical
    ? historical.scenes || []
    : running && job?.scenes?.length
      ? job.scenes
      : plan?.scenes || job?.scenes || [];

  const scene =
    scenes.find(s => s.scene_number === selectedScene)
    || scenes[0];

  const shot = scene?.shots?.find(
    s => s.id === selectedShot
  );

  const totalShots = scenes.reduce(
    (sum, item) => sum + (item.shots?.length || 0),
    0
  );

  const editable =
    !locked &&
    !approved &&
    !running &&
    !busy &&
    !historical &&
    department?.status === "review" &&
    !!plan?.version;

  const refresh = useCallback(async () => {
    const [p, c, j] = await Promise.all([
      request(projectPath),
      request(base),
      request(`${base}/job`)
    ]);

    setProject(p);
    setPlan(c);
    setJob(j);
  }, [projectPath, base]);

  useEffect(() => {
    refresh()
      .catch(e => setError(e.message))
      .finally(() => setLoading(false));
  }, [refresh]);

  useEffect(() => {
    if (!running) return;

    let active = true;
    let timer;

    async function poll() {
      try {
        const next = await request(`${base}/job`);

        if (!active) return;

        setJob(next);

        if (!["running", "stopping"].includes(
          next?.status
        )) {
          await refresh();
          return;
        }
      } catch (e) {
        if (active) setError(e.message);
      }

      if (active) {
        timer = setTimeout(poll, 2000);
      }
    }

    timer = setTimeout(poll, 2000);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [running, base, refresh]);

  async function perform(message, action) {
    setBusy(message);
    setError("");
    setNotice("");

    try {
      await action();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  function startGeneration() {
    perform("Starting generation", async () => {
      const data = await request(
        `${base}/job/start`,
        "POST",
        { mode: job?.mode || mode }
      );

      setHistorical(null);
      setJob(data);
    });
  }

  function stopGeneration() {
    perform("Stopping generation", async () => {
      const data = await request(
        `${base}/job/stop`,
        "POST"
      );

      setJob(data);
      await refresh();
    });
  }

  function generateTechnicalPlan() {
    perform("Generating technical plan", async () => {
      const data = await request(
        `${base}/technical-plan`,
        "POST"
      );

      setPlan(data);
      await refresh();

      setNotice("Technical plan saved.");
    });
  }

  function openEditor(type, target = shot) {
    if (!target || !editable) return;

    setFeedback("");

    setEditor({
      type,
      sceneNumber: scene.scene_number,
      shotId: target.id,
      expectedVersion: plan.version,
      values: { ...target }
    });
  }

  function operate(operation, item) {
    if (!editable) return;
    if (operation === "delete" && !window.confirm("Delete this shot?")) return;
    perform("Updating shot list", async () => {
      setPlan(await request(`${base}/scenes/${scene.scene_number}/operations`, "POST", {
        expected_version: plan.version, operation, shot_id: item?.id || null
      }));
      setSelectedShot(null);
      await refresh();
    });
  }

  function saveLighting(objects) {
    if (!editable) return;
    perform("Saving lighting layout", async () => {
      setPlan(await request(`${base}/scenes/${scene.scene_number}/lighting`, "PUT", {
        expected_version: plan.version, objects
      }));
      await refresh();
      setNotice("Lighting layout saved as a new version.");
    });
  }

  function saveShot(e) {
    e.preventDefault();

    if (!editor) return;

    const path =
      `${base}/scenes/${editor.sceneNumber}` +
      `/shots/${editor.shotId}`;

    perform(
      editor.type === "ai"
        ? "AI is revising the selected shot"
        : "Saving shot",
      async () => {
        let data;

        if (editor.type === "ai") {
          data = await request(
            `${path}/revise`,
            "POST",
            {
              expected_version: editor.expectedVersion,
              feedback: feedback.trim()
            }
          );
        } else {
          const body = {
            expected_version: editor.expectedVersion,
            dialogue_refs:
              editor.values.dialogue_refs || []
          };

          FIELDS.forEach(([field]) => {
            if (field !== "dialogue") {
              body[field] = editor.values[field] || "";
            }
          });

          data = await request(path, "PUT", body);
        }

        setPlan(data);
        setEditor(null);
        setFeedback("");

        await refresh();

        setNotice(
          "Shot updated. A new version has been saved."
        );
      }
    );
  }

  function changeTab(name) {
    setTab(name);
    setHistorical(null);

    if (name === "Versions") {
      perform("Loading versions", async () => {
        const data = await request(`${base}/versions`);
        setVersions(data || []);
      });
    }
  }

  function viewVersion(version) {
    perform("Loading version", async () => {
      const data = await request(
        `${base}/versions/${version}`
      );

      setHistorical(data);
      setSelectedScene(null);
      setSelectedShot(null);
      setTab("Shot List");
    });
  }

  function approvePlan() {
    if (!editable) return;

    if (!window.confirm(
      "Approve this cinematography version and unlock production planning?"
    )) return;

    perform("Approving cinematography", async () => {
      await request(
        `${projectPath}/approve`,
        "POST",
        {
          department: "cinematographer",
          version: plan.version
        }
      );

      await refresh();

      setNotice(
        "Cinematography approved. Producer's Office is unlocked."
      );

      onApproved?.();
    });
  }

  const totalScenes =
    job?.total ||
    job?.total_scenes ||
    job?.outline?.length ||
    plan?.total_scenes ||
    0;

  const completedScenes =
    job?.scenes?.length || 0;

  const progress = job?.status === "completed"
    ? 100
    : totalScenes
      ? Math.min(
          100,
          completedScenes / totalScenes * 100
        )
      : 0;

  const status = running
    ? "Generating"
    : approved
      ? "Approved"
      : locked
        ? "Locked"
        : label(department?.status || "ready");

  const hasTechnicalPlan = Object.keys(
    plan?.technical_plan || {}
  ).length > 0;

  return (
    <section className="cc-camera-desk">

      <header className="cc-camera-heading">
        <span>
          DEPARTMENT 03 / DIRECTOR OF PHOTOGRAPHY
        </span>

        <h1>Cinematography.</h1>

        <p>
          From creative vision to cinematic execution.
        </p>
      </header>

      {error && (
        <div className="cc-camera-error" role="alert">
          {error}
          <button onClick={() => setError("")}>
            <X size={16}/>
          </button>
        </div>
      )}

      {notice && (
        <div className="cc-camera-success">
          <CheckCircle size={18}/>
          {notice}
        </div>
      )}

      {loading ? (
        <div className="cc-camera-panel">
          <LoaderCircle
            className="cc-camera-spin"
            size={20}
          />
          Loading cinematography...
        </div>
      ) : !project ? (
        <button
          onClick={() =>
            perform("Refreshing", refresh)
          }
        >
          Retry loading
        </button>
      ) : (
        <>

          <div className="cc-camera-stats">
            {[
              [
                "Screenplay",
                writer?.approved_version
                  ? `V${writer.approved_version}`
                  : "—"
              ],
              [
                "Direction",
                director?.approved_version
                  ? `V${director.approved_version}`
                  : "—"
              ],
              ["Total shots", totalShots],
              ["Status", status]
            ].map(([name, value]) => (
              <article key={name}>
                <small>{name}</small>
                <strong>{value}</strong>
              </article>
            ))}
          </div>

          {locked ? (
            <div className="cc-camera-panel">
              <Lock size={22}/>
              <h3>Cinematography is locked</h3>
              <p>
                Approve the screenplay and director's
                treatment to unlock this department.
              </p>
            </div>
          ) : (
            <>

              {approved ? (
                <div className="cc-camera-success">
                  <CheckCircle size={20}/>
                  Cinematography approved.
                  Production planning is unlocked.
                </div>
              ) : (
                <div className="cc-camera-panel">
                  <div className="cc-camera-panel-head">
                    <div>
                      <h3>AI Cinematography</h3>
                      <p>
                        Create a complete shooting
                        breakdown from the approved
                        screenplay and direction.
                      </p>
                    </div>
                    <Camera size={26}/>
                  </div>

                  <div className="cc-camera-controls">
                    <label>Generation mode</label>

                    <select
                      value={job?.mode || mode}
                      disabled={running || !!busy || !!job}
                      onChange={e =>
                        setMode(e.target.value)
                      }
                    >
                      <option value="quick">
                        Quick Draft
                      </option>
                      <option value="professional">
                        Professional
                      </option>
                    </select>
                  </div>

                  {job && (
                    <div className="cc-camera-progress">
                      <div>
                        <span>
                          {job.stage || job.status}
                        </span>
                        <span>
                          {progress.toFixed(0)}%
                        </span>
                      </div>

                      <div className="cc-camera-track">
                        <div
                          style={{
                            width: `${progress}%`
                          }}
                        />
                      </div>

                      <small>
                        {completedScenes} scenes saved
                        {totalScenes
                          ? ` / ${totalScenes}`
                          : ""}
                      </small>
                    </div>
                  )}

                  {job?.error && (
                    <div className="cc-camera-error">
                      {job.error}
                    </div>
                  )}

                  {running ? (
                    <button
                      disabled={!!busy}
                      onClick={stopGeneration}
                    >
                      <Square size={15}/>
                      Stop generation
                    </button>
                  ) : (
                    <button
                      className="cc-camera-gold"
                      disabled={!!busy}
                      onClick={startGeneration}
                    >
                      <Play size={16}/>
                      {["failed", "paused"].includes(
                        job?.status
                      )
                        ? "Resume generation"
                        : plan?.version
                          ? "Generate new shot list"
                          : "Generate complete shot list"}
                    </button>
                  )}
                </div>
              )}

              {busy && (
                <div className="cc-camera-working">
                  <LoaderCircle
                    size={18}
                    className="cc-camera-spin"
                  />
                  <div>
                    <strong>{busy}...</strong>
                    <small>
                      AI operations may take several minutes.
                    </small>
                  </div>
                </div>
              )}

              {!!scenes.length && (
                <>
                  <nav className="cc-camera-tabs">
                    {TABS.map(({ name, icon: Icon }) => (
                      <button
                        key={name}
                        className={
                          tab === name ? "active" : ""
                        }
                        onClick={() => changeTab(name)}
                      >
                        <Icon size={16}/>
                        {name}
                      </button>
                    ))}
                  </nav>

                  {historical && (
                    <div className="cc-camera-working">
                      Viewing version {historical.version}
                      <button
                        onClick={() => setHistorical(null)}
                      >
                        Return to latest
                      </button>
                    </div>
                  )}

                  {tab === "Shot List" && scene && (
                    <>

                      <div className="cc-camera-scene-nav">
                        {scenes.map(item => (
                          <button
                            key={item.scene_number}
                            className={
                              item.scene_number ===
                              scene.scene_number
                                ? "active"
                                : ""
                            }
                            onClick={() => {
                              setSelectedScene(
                                item.scene_number
                              );
                              setSelectedShot(null);
                            }}
                          >
                            <small>
                              SCENE {
                                String(item.scene_number)
                                  .padStart(2, "0")
                              }
                            </small>
                            <strong>{item.title}</strong>
                            <small>
                              {item.shots?.length || 0} shots
                            </small>
                          </button>
                        ))}
                      </div>

                      <div className="cc-camera-scene-title">
                        <span>
                          SCENE {scene.scene_number}
                        </span>
                        <h2>{scene.title}</h2>
                        <p>{scene.heading}</p>
                      </div>

                      <div className="cc-am45-tools">
                        <button disabled={!editable} onClick={() => operate("add")}>+ Add shot</button>
                        <a href={`${API}${base}/export/treatment?version=${displayPlan.version}`} target="_blank" rel="noreferrer">Complete treatment PDF</a>
                        <details key={scene.scene_number}><summary>Revise entire scene with AI</summary><textarea value={sceneFeedback} onChange={e=>setSceneFeedback(e.target.value)} maxLength={5000} placeholder="Describe coverage changes"/><button disabled={!editable || !sceneFeedback.trim()} onClick={reviseScene}>Revise scene</button><p>Replaces shots in this scene only. Review lighting and technical settings afterward.</p></details>
                        <details><summary>Suggested camera setup groups</summary><p>Preliminary groups by matching framing, camera movement, style and characters; confirm physical positions on set.</p>{Object.entries((scene.shots||[]).reduce((groups,item)=>{const key=[item.shot_size,item.camera,item.style,item.characters].join(" · "); (groups[key] ||= []).push(`${scene.scene_number}${shotLabel(item.shot_number)}`);return groups;},{})).map(([key,ids])=><p key={key}><strong>{ids.join(", ")}</strong> — {key}</p>)}</details>
                      </div>
                      <div className="cc-camera-table-wrap">
                        <table className="cc-camera-table">
                          <thead>
                            <tr>
                              <th>Shot / Actions</th>
                              {FIELDS.map(([key, name]) => (
                                <th key={key}>{name}</th>
                              ))}
                            </tr>
                          </thead>

                          <tbody>
                            {scene.shots?.map(item => (
                              <tr
                                key={item.id}
                                className={
                                  selectedShot === item.id
                                    ? "selected"
                                    : ""
                                }
                                onClick={() =>
                                  setSelectedShot(item.id)
                                }
                              >
                                <td>
                                  <button
                                    className="cc-camera-shot-id"
                                    onClick={() =>
                                      setSelectedShot(item.id)
                                    }
                                  >
                                    {scene.scene_number}
                                    {shotLabel(
                                      item.shot_number
                                    )}
                                  </button>
                                  <div style={{display:"flex", flexWrap:"wrap", gap:4, minWidth:170}} onClick={e => e.stopPropagation()}>
                                    <button disabled={!editable} onClick={() => openEditor("manual", item)}><Pencil size={13}/> Edit</button>
                                    <button disabled={!editable} onClick={() => openEditor("ai", item)}><Sparkles size={13}/> AI</button>
                                    {[["duplicate","Copy"],["up","↑"],["down","↓"],["delete","Delete"]].map(([op,title]) => <button key={op} disabled={!editable} onClick={() => operate(op,item)}>{title}</button>)}
                                  </div>
                                </td>

                                {FIELDS.map(([key]) => (
                                  <td key={key}>
                                    {item[key] || "—"}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      <div className="cc-camera-actions">
                        <span>
                          {shot
                            ? `Selected shot: ${scene.scene_number}${shotLabel(shot.shot_number)}`
                            : "Select a shot to edit or revise"}
                        </span>

                        <button
                          disabled={!shot || !editable}
                          onClick={() => openEditor("manual")}
                        >
                          <Pencil size={15}/>
                          Edit shot
                        </button>

                        <button
                          disabled={!shot || !editable}
                          onClick={() => openEditor("ai")}
                        >
                          <Sparkles size={15}/>
                          Revise with AI
                        </button>

                        <button
                          disabled={
                            !plan?.version ||
                            !!historical ||
                            running
                          }
                          onClick={() =>
                            window.open(
                              `${API}${base}/export/pdf`,
                              "_blank",
                              "noopener,noreferrer"
                            )
                          }
                        >
                          <Download size={15}/>
                          Export PDF
                        </button>
                      </div>

                    </>
                  )}

                  {tab === "Lighting" && scene && (
                    <div className="cc-camera-panel">
                      <select value={scene.scene_number} onChange={e => setSelectedScene(Number(e.target.value))}>
                        {scenes.map(s => <option key={s.scene_number} value={s.scene_number}>Scene {s.scene_number}: {s.title}</option>)}
                      </select>
                      <LightingStudio key={`${production.id}-${displayPlan?.version}-${scene.scene_number}`} scene={scene} editable={editable} onSave={saveLighting}/>
                      {scene.lighting_layout?.length>0 && <a href={`${API}${base}/export/treatment?version=${displayPlan.version}&scene_number=${scene.scene_number}`} target="_blank" rel="noreferrer">Download saved lighting PDF</a>}
                    </div>
                  )}
                  {TECHNICAL_GROUPS[tab] && (
                    <>

                      {!Object.keys(
                        displayPlan?.technical_plan || {}
                      ).length ? (
                        <div className="cc-camera-panel">
                          <h3>Technical planning</h3>
                          <p>
                            Generate camera settings,
                            lighting and equipment
                            recommendations.
                          </p>

                          <button
                            className="cc-camera-gold"
                            disabled={!editable}
                            onClick={generateTechnicalPlan}
                          >
                            <Sparkles size={16}/>
                            Generate technical plan
                          </button>
                        </div>
                      ) : (
                        <div className="cc-camera-detail-grid">
                          {TECHNICAL_GROUPS[tab].map(key => (
                            <article key={key}>
                              <h3>{label(key)}</h3>
                              {techEdit?.key===key ? <div className="cc-am45-tools"><textarea value={techEdit.fields[key]} maxLength={5000} onChange={e=>setTechEdit({...techEdit,fields:{[key]:e.target.value}})}/><button disabled={!editable} onClick={saveTechnical}>Save</button><button onClick={()=>setTechEdit(null)}>Cancel</button></div> : <button disabled={!editable} onClick={()=>setTechEdit({key,version:plan.version,fields:{[key]:displayPlan.technical_plan[key]||""}})}>Edit recommendation</button>}
                              <p>
                                {displayPlan.technical_plan[key]
                                  || "Not specified."}
                              </p>
                            </article>
                          ))}
                        </div>
                      )}

                    </>
                  )}

                  {tab === "Versions" && (
                    <div className="cc-camera-versions">
                      {versions.length === 0 && (
                        <p>No versions loaded.</p>
                      )}

                      {versions.map(item => (
                        <article key={item.version}>
                          <div>
                            <h3>Version {item.version}</h3>
                            <p>
                              {item.feedback ||
                                "Initial cinematography draft"}
                            </p>
                            <small>{item.created_at}</small>
                          </div>

                          <button
                            disabled={!!busy}
                            onClick={() =>
                              viewVersion(item.version)
                            }
                          >
                            View version
                          </button>
                        </article>
                      ))}
                    </div>
                  )}

                  {department?.status === "review" &&
                    !historical && (
                      <div className="cc-camera-approval">
                        <div>
                          <h3>Ready for technical approval?</h3>
                          <p>
                            Review every shot and technical
                            recommendation before continuing.
                          </p>
                        </div>

                        <button
                          className="cc-camera-gold"
                          disabled={
                            !editable || !hasTechnicalPlan
                          }
                          onClick={approvePlan}
                        >
                          <CheckCircle size={17}/>
                          Approve & Continue
                        </button>

                        {!hasTechnicalPlan && (
                          <small>
                            Generate the technical plan
                            before approving.
                          </small>
                        )}
                      </div>
                    )}

                </>
              )}

            </>
          )}

        </>
      )}

      {editor && (
        <div className="cc-camera-modal-backdrop">
          <form
            className="cc-camera-modal"
            onSubmit={saveShot}
          >
            <div className="cc-camera-modal-head">
              <h2>
                {editor.type === "ai"
                  ? "Revise shot with AI"
                  : "Edit shot"}
              </h2>

              <button
                type="button"
                disabled={!!busy}
                onClick={() => setEditor(null)}
              >
                <X size={20}/>
              </button>
            </div>

            {error && (
              <div className="cc-camera-error">
                {error}
              </div>
            )}

            {editor.type === "ai" ? (
              <label>
                What should change in this shot?
                <textarea
                  required
                  rows={6}
                  maxLength={5000}
                  value={feedback}
                  disabled={!!busy}
                  placeholder="Change the framing to a close-up with a slow push-in..."
                  onChange={e =>
                    setFeedback(e.target.value)
                  }
                />
              </label>
            ) : (
              FIELDS.map(([key, name]) => (
                <label key={key}>
                  {name}
                  <textarea
                    rows={
                      ["action", "dialogue", "blocking"]
                        .includes(key)
                        ? 4
                        : 2
                    }
                    readOnly={key === "dialogue"}
                    disabled={!!busy}
                    required={
                      !["dialogue", "props", "characters"]
                        .includes(key)
                    }
                    value={editor.values[key] || ""}
                    onChange={e =>
                      setEditor(old => ({
                        ...old,
                        values: {
                          ...old.values,
                          [key]: e.target.value
                        }
                      }))
                    }
                  />

                  {key === "dialogue" && (
                    <small>
                      Dialogue is preserved from the
                      approved screenplay.
                    </small>
                  )}
                </label>
              ))
            )}

            <div className="cc-camera-actions">
              <button
                type="button"
                disabled={!!busy}
                onClick={() => setEditor(null)}
              >
                Cancel
              </button>

              <button
                type="submit"
                className="cc-camera-gold"
                disabled={
                  !!busy ||
                  (editor.type === "ai" &&
                    !feedback.trim())
                }
              >
                {busy ? (
                  <LoaderCircle
                    size={16}
                    className="cc-camera-spin"
                  />
                ) : (
                  <CheckCircle size={16}/>
                )}

                {busy
                  ? busy
                  : editor.type === "ai"
                    ? "Generate revision"
                    : "Save shot"}
              </button>
            </div>
          </form>
        </div>
      )}

    </section>
  );
}

import React, { useState, useEffect, useRef } from "react";
import {
  Camera,
  Clapperboard,
  Sparkles,
  Clock,
  ImagePlus,
  Download,
  Plus,
  Trash2,
  Pencil,
  Check,
  LoaderCircle,
  MapPin,
  Aperture,
  Sun,
  Move,
} from "lucide-react";

import "./StoryboardStudio.css";

const API = "http://localhost:8000";

export default function StoryboardStudio({ production }) {
  const storageKey = `cinecrew-storyboard-${production?.id || "general"}`;

  const [shots, setShots] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(storageKey)) || [];
    } catch {
      return [];
    }
  });

  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(null);

  const controllerRef = useRef(null);

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(shots));
    } catch {
      setError("Local storage is full. Export your storyboard.");
    }
  }, [shots, storageKey]);

  useEffect(() => {
    if (!loading) return;

    const start = Date.now();

    const timer = setInterval(() => {
      setElapsed(Math.floor((Date.now() - start) / 1000));
    }, 1000);

    return () => clearInterval(timer);
  }, [loading]);

  useEffect(() => {
    return () => controllerRef.current?.abort();
  }, []);

  const totalDuration = shots.reduce(
    (sum, shot) => sum + (Number(shot.duration) || 0),
    0
  );

  const totalScenes = new Set(
    shots.map((shot) => shot.scene)
  ).size;

  function formatTime(seconds) {
    return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(
      Math.floor(seconds % 60)
    ).padStart(2, "0")}`;
  }

  async function generateStoryboard() {
    if (loading || !production) return;

    if (
      shots.length &&
      !window.confirm("Replace your existing storyboard?")
    ) {
      return;
    }

    setLoading(true);
    setElapsed(0);
    setError("");

    const controller = new AbortController();
    controllerRef.current = controller;

    try {
      const response = await fetch(
        `${API}/api/storyboard/generate`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          signal: controller.signal,
          body: JSON.stringify({
            title: production.title,
            genre: production.genre || "",
            story: production.story || "",
            budget: Number(production.budget) || 0,
            screenplay:
              production.results?.screenplay ||
              production.screenplay ||
              "",
            direction:
              production.results?.direction ||
              production.direction ||
              "",
            cinematography:
              production.results?.cinematography ||
              production.cinematography ||
              "",
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Storyboard generation failed."
        );
      }

      if (!Array.isArray(data.data?.shots)) {
        throw new Error("Invalid storyboard response.");
      }

      setShots(
        data.data.shots.map((shot) => ({
          ...shot,
          id: crypto.randomUUID(),
          image: "",
        }))
      );

      setEditing(null);
    } catch (err) {
      if (err.name !== "AbortError") {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  }

  function updateShot(id, field, value) {
    setShots((previous) =>
      previous.map((shot) =>
        shot.id === id
          ? { ...shot, [field]: value }
          : shot
      )
    );
  }

  function deleteShot(id) {
    setShots((previous) =>
      previous
        .filter((shot) => shot.id !== id)
        .map((shot, index) => ({
          ...shot,
          shot: index + 1,
        }))
    );
  }

  function addShot() {
    const id = crypto.randomUUID();

    setShots((previous) => [
      ...previous,
      {
        id,
        scene: 1,
        shot: previous.length + 1,
        title: "Untitled Shot",
        description: "",
        shot_type: "Wide Shot",
        camera_angle: "Eye Level",
        lens: "35mm",
        movement: "Static",
        lighting: "Natural Light",
        duration: 5,
        location: "",
        image_prompt: "",
        image: "",
      },
    ]);

    setEditing(id);
  }

  function uploadImage(id, file) {
    if (!file) return;

    if (!file.type.startsWith("image/")) {
      setError("Please select an image file.");
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setError("Please select an image smaller than 10 MB.");
      return;
    }

    const reader = new FileReader();

    reader.onload = () => {
      const img = new Image();

      img.onload = () => {
        const canvas = document.createElement("canvas");
        const scale = Math.min(1, 960 / img.width);

        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);

        const ctx = canvas.getContext("2d");

        ctx.drawImage(
          img,
          0,
          0,
          canvas.width,
          canvas.height
        );

        updateShot(
          id,
          "image",
          canvas.toDataURL("image/jpeg", 0.65)
        );
      };

      img.onerror = () => setError("Unable to read image.");

      img.src = reader.result;
    };

    reader.onerror = () => setError("Image upload failed.");

    reader.readAsDataURL(file);
  }

  function exportCSV() {
    const fields = [
      "scene",
      "shot",
      "title",
      "description",
      "shot_type",
      "camera_angle",
      "lens",
      "movement",
      "lighting",
      "duration",
      "location",
      "image_prompt",
    ];

    const escape = (value) => {
      let text = String(value ?? "");

      if (/^[=+\-@\t\r]/.test(text)) {
        text = "'" + text;
      }

      return `"${text.replace(/"/g, '""')}"`;
    };

    const csv = [
      fields.join(","),
      ...shots.map((shot) =>
        fields.map((field) => escape(shot[field])).join(",")
      ),
    ].join("\r\n");

    const blob = new Blob(["\uFEFF", csv], {
      type: "text/csv;charset=utf-8;",
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = `${production?.title || "CineCrew"}-ShotList.csv`;

    link.click();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const editableFields = [
    ["scene", "Scene"],
    ["title", "Shot title"],
    ["description", "Description"],
    ["shot_type", "Shot type"],
    ["camera_angle", "Camera angle"],
    ["lens", "Lens"],
    ["movement", "Movement"],
    ["lighting", "Lighting"],
    ["duration", "Duration (seconds)"],
    ["location", "Location"],
    ["image_prompt", "Image prompt"],
  ];

  return (
    <section className="sb-studio">
      <div className="sb-header">
        <div>
          <span className="sb-eyebrow">
            CINECREW / VISUAL DEVELOPMENT
          </span>

          <h1>Storyboard Studio.</h1>

          <p>
            Transform your creative vision into cinematic frames.
          </p>
        </div>

        <button
          className="sb-gold-button"
          disabled={loading || !production}
          onClick={generateStoryboard}
        >
          {loading ? (
            <LoaderCircle className="sb-spinner" size={18} />
          ) : (
            <Sparkles size={18} />
          )}

          {loading ? "Generating..." : "Generate Storyboard"}
        </button>
      </div>

      <div className="sb-stats">
        <div className="sb-stat">
          <Camera size={20} />
          <span>Total Shots</span>
          <strong>{String(shots.length).padStart(2, "0")}</strong>
        </div>

        <div className="sb-stat">
          <Clock size={20} />
          <span>Screen Duration</span>
          <strong>{formatTime(totalDuration)}</strong>
        </div>

        <div className="sb-stat">
          <Clapperboard size={20} />
          <span>Total Scenes</span>
          <strong>{String(totalScenes).padStart(2, "0")}</strong>
        </div>
      </div>

      {error && (
        <div className="sb-error">{error}</div>
      )}

      {loading && (
        <div className="sb-loading">
          <div className="sb-loading-ring">
            <Clapperboard size={34} />
          </div>

          <h2>Visualising your story...</h2>

          <p>
            Your AI cinematographer is developing
            camera angles, lighting and shot compositions.
          </p>

          <strong>{formatTime(elapsed)}</strong>

          <div className="sb-progress">
            <div />
          </div>

          <small>
            Local AI processing. This may take a few minutes.
          </small>
        </div>
      )}

      {!loading && shots.length === 0 && (
        <div className="sb-empty">
          <Clapperboard size={54} strokeWidth={1} />

          <h2>Every great film begins with a frame.</h2>

          <p>
            Generate your first storyboard or create
            your own cinematic shot list.
          </p>

          <button
            className="sb-outline-button"
            onClick={addShot}
          >
            <Plus size={17} />
            Create First Shot
          </button>
        </div>
      )}

      {!loading && shots.length > 0 && (
        <>
          <div className="sb-toolbar">
            <h2>Shot Breakdown</h2>

            <div>
              <button
                className="sb-outline-button"
                onClick={addShot}
              >
                <Plus size={16} />
                Add Shot
              </button>

              <button
                className="sb-outline-button"
                onClick={exportCSV}
              >
                <Download size={16} />
                Export CSV
              </button>
            </div>
          </div>

          <div className="sb-grid">
            {shots.map((shot) => (
              <article className="sb-card" key={shot.id}>
                <label className="sb-frame">
                  {shot.image ? (
                    <img
                      src={shot.image}
                      alt={shot.title}
                    />
                  ) : (
                    <div className="sb-placeholder">
                      <ImagePlus size={32} strokeWidth={1.2} />
                      <span>Upload reference image</span>
                    </div>
                  )}

                  <input
                    type="file"
                    accept="image/*"
                    hidden
                    onChange={(e) =>
                      uploadImage(shot.id, e.target.files[0])
                    }
                  />

                  <span className="sb-frame-number">
                    {String(shot.shot).padStart(2, "0")}
                  </span>
                </label>

                <div className="sb-card-body">
                  <div className="sb-card-meta">
                    <span>
                      SCENE {shot.scene} / SHOT {shot.shot}
                    </span>

                    <span>
                      <Clock size={13} />
                      {shot.duration}s
                    </span>
                  </div>

                  {editing === shot.id ? (
                    <div className="sb-edit-fields">
                      {editableFields.map(([field, label]) => (
                        <label key={field}>
                          {label}

                          {["description", "image_prompt"].includes(field) ? (
                            <textarea
                              value={shot[field] || ""}
                              onChange={(e) =>
                                updateShot(
                                  shot.id,
                                  field,
                                  e.target.value
                                )
                              }
                            />
                          ) : (
                            <input
                              type={
                                ["duration", "scene"].includes(field)
                                  ? "number"
                                  : "text"
                              }
                              min="1"
                              value={shot[field] ?? ""}
                              onChange={(e) =>
                                updateShot(
                                  shot.id,
                                  field,
                                  ["duration", "scene"].includes(field)
                                    ? Math.max(1, Number(e.target.value) || 1)
                                    : e.target.value
                                )
                              }
                            />
                          )}
                        </label>
                      ))}
                    </div>
                  ) : (
                    <>
                      <h3>{shot.title}</h3>
                      <p>{shot.description}</p>

                      <div className="sb-technical">
                        <span>
                          <Camera size={15} />
                          {shot.shot_type}
                        </span>

                        <span>
                          <Aperture size={15} />
                          {shot.lens}
                        </span>

                        <span>
                          <Clapperboard size={15} />
                          {shot.camera_angle}
                        </span>

                        <span>
                          <Move size={15} />
                          {shot.movement}
                        </span>

                        <span>
                          <Sun size={15} />
                          {shot.lighting}
                        </span>

                        <span>
                          <MapPin size={15} />
                          {shot.location || "Not specified"}
                        </span>
                      </div>
                    </>
                  )}

                  <div className="sb-card-footer">
                    <button
                      onClick={() =>
                        setEditing(
                          editing === shot.id ? null : shot.id
                        )
                      }
                    >
                      {editing === shot.id ? (
                        <Check size={16} />
                      ) : (
                        <Pencil size={16} />
                      )}

                      {editing === shot.id ? "Done" : "Edit Shot"}
                    </button>

                    <button
                      className="sb-delete"
                      onClick={() => deleteShot(shot.id)}
                      aria-label="Delete shot"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
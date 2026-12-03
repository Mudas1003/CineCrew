import React, { useState, useEffect } from "react";
import {
  CalendarDays,
  Plus,
  Trash2,
  Pencil,
  MapPin,
  Clock,
  Users,
  Film,
  Download,
  CheckCircle2,
  X,
} from "lucide-react";

import "./SchedulePlanner.css";

const emptyForm = {
  title: "",
  date: "",
  time: "09:00",
  location: "",
  scenes: "",
  crew: "",
  notes: "",
  status: "Pending",
};

export default function SchedulePlanner({ production }) {
  const storageKey = `cinecrew_schedule_${production.id}`;

  const [schedule, setSchedule] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey));
      return Array.isArray(saved) ? saved : [];
    } catch {
      return [];
    }
  });

  const [form, setForm] = useState(emptyForm);
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState(null);

  useEffect(() => {
    localStorage.setItem(storageKey, JSON.stringify(schedule));
  }, [schedule, storageKey]);

  const completed = schedule.filter(
    (day) => day.status === "Completed"
  ).length;

  const pending = schedule.filter(
    (day) => day.status === "Pending"
  ).length;

  const inProgress = schedule.filter(
    (day) => day.status === "In Progress"
  ).length;

  const progress = schedule.length
    ? Math.round((completed / schedule.length) * 100)
    : 0;

  const sortedSchedule = [...schedule].sort((a, b) =>
    `${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`)
  );

  function updateForm(field, value) {
    setForm((previous) => ({
      ...previous,
      [field]: value,
    }));
  }

  function resetForm() {
    setForm({ ...emptyForm });
    setEditingId(null);
    setShowForm(false);
  }

  function saveDay(e) {
    e.preventDefault();

    if (!form.title.trim() || !form.date || !form.location.trim()) {
      return;
    }

    if (editingId !== null) {
      setSchedule((previous) =>
        previous.map((day) =>
          day.id === editingId
            ? { ...form, id: editingId }
            : day
        )
      );
    } else {
      setSchedule((previous) => [
        ...previous,
        {
          ...form,
          id: crypto.randomUUID(),
        },
      ]);
    }

    resetForm();
  }

  function editDay(day) {
    setForm({ ...day });
    setEditingId(day.id);
    setShowForm(true);
  }

  function deleteDay(id) {
    if (!window.confirm("Remove this shooting day?")) return;

    setSchedule((previous) =>
      previous.filter((day) => day.id !== id)
    );

    if (editingId === id) resetForm();
  }

  function changeStatus(id, status) {
    setSchedule((previous) =>
      previous.map((day) =>
        day.id === id ? { ...day, status } : day
      )
    );
  }

  function downloadSchedule() {
    const report = [
      "CINECREW — PRODUCTION STUDIO",
      "SHOOTING SCHEDULE",
      "================================",
      `Production: ${production.title}`,
      `Total shooting entries: ${schedule.length}`,
      `Progress: ${progress}%`,
      "",
      ...sortedSchedule.map(
        (day, index) => `
SHOOT ${String(index + 1).padStart(2, "0")}
--------------------------------
Title: ${day.title}
Date: ${day.date}
Call Time: ${day.time}
Location: ${day.location}
Scenes: ${day.scenes || "Not specified"}
Cast & Crew: ${day.crew || "Not specified"}
Status: ${day.status}
Notes: ${day.notes || "None"}
`
      ),
    ].join("\n");

    const blob = new Blob([report], {
      type: "text/plain;charset=utf-8",
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = `${production.title}-shooting-schedule.txt`;

    document.body.appendChild(link);
    link.click();
    link.remove();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function formatDate(date) {
    return new Date(`${date}T00:00:00`).toLocaleDateString(
      "en-IN",
      {
        day: "numeric",
        month: "long",
        year: "numeric",
      }
    );
  }

  return (
    <section className="sp-container">
      <div className="sp-header">
        <div>
          <span className="sp-eyebrow">
            PRODUCTION MANAGEMENT
          </span>

          <h2>Shooting Schedule</h2>

          <p>
            Organise every scene, location and shooting day.
          </p>
        </div>

        <div className="sp-actions">
          <button
            className="sp-secondary"
            onClick={downloadSchedule}
            disabled={!schedule.length}
          >
            <Download size={16} />
            Export Schedule
          </button>

          <button
            className="sp-primary"
            onClick={() => {
              setForm({ ...emptyForm });
              setEditingId(null);
              setShowForm(true);
            }}
          >
            <Plus size={18} />
            Add Shooting Day
          </button>
        </div>
      </div>

      <div className="sp-stats">
        {[
          ["Total Shoots", schedule.length, CalendarDays],
          ["Pending", pending, Clock],
          ["In Progress", inProgress, Film],
          ["Completed", completed, CheckCircle2],
        ].map(([label, value, Icon]) => (
          <div className="sp-stat" key={label}>
            <Icon size={21} />
            <span>{label}</span>
            <h3>{String(value).padStart(2, "0")}</h3>
          </div>
        ))}
      </div>

      <div className="sp-progress-card">
        <div className="sp-progress-heading">
          <div>
            <span className="sp-eyebrow">
              PRODUCTION PROGRESS
            </span>
            <h3>From vision to reality.</h3>
          </div>

          <strong>{progress}%</strong>
        </div>

        <div className="sp-progress-track">
          <div style={{ width: `${progress}%` }} />
        </div>

        <p>
          {completed} of {schedule.length} shooting entries completed
        </p>
      </div>

      {showForm && (
        <form className="sp-form" onSubmit={saveDay}>
          <div className="sp-form-heading">
            <h3>
              {editingId ? "Edit Shooting Day" : "Plan a Shooting Day"}
            </h3>

            <button
              type="button"
              className="sp-icon-button"
              onClick={resetForm}
              aria-label="Close form"
            >
              <X size={20} />
            </button>
          </div>

          <div className="sp-form-grid">
            {[
              ["title", "Shoot Title", "text", "Opening sequence"],
              ["date", "Shoot Date", "date", ""],
              ["time", "Call Time", "time", ""],
              ["location", "Location", "text", "Studio / Outdoor"],
              ["scenes", "Scene Numbers", "text", "1, 2, 3"],
              ["crew", "Cast & Crew", "text", "Lead actors, DOP"],
            ].map(([field, label, type, placeholder]) => (
              <label key={field}>
                {label}
                <input
                  type={type}
                  placeholder={placeholder}
                  value={form[field]}
                  required={["title", "date", "location", "time"].includes(field)}
                  onChange={(e) =>
                    updateForm(field, e.target.value)
                  }
                />
              </label>
            ))}

            <label>
              Status
              <select
                value={form.status}
                onChange={(e) =>
                  updateForm("status", e.target.value)
                }
              >
                <option>Pending</option>
                <option>In Progress</option>
                <option>Completed</option>
              </select>
            </label>

            <label className="sp-full-width">
              Production Notes
              <textarea
                rows={3}
                placeholder="Equipment, permissions, special instructions..."
                value={form.notes}
                onChange={(e) =>
                  updateForm("notes", e.target.value)
                }
              />
            </label>
          </div>

          <div className="sp-actions">
            <button
              type="button"
              className="sp-secondary"
              onClick={resetForm}
            >
              Cancel
            </button>

            <button type="submit" className="sp-primary">
              {editingId ? "Save Changes" : "Create Shooting Day"}
            </button>
          </div>
        </form>
      )}

      <div className="sp-timeline">
        <div className="sp-timeline-heading">
          <span className="sp-eyebrow">YOUR PRODUCTION</span>
          <h3>Shooting Timeline</h3>
        </div>

        {!schedule.length ? (
          <div className="sp-empty">
            <CalendarDays size={38} />

            <h3>Every scene begins with a plan.</h3>

            <p>
              Add your first shooting day to start building
              your production timeline.
            </p>

            <button
              className="sp-primary"
              onClick={() => setShowForm(true)}
            >
              <Plus size={17} />
              Plan First Shoot
            </button>
          </div>
        ) : (
          sortedSchedule.map((day, index) => (
            <article className="sp-day" key={day.id}>
              <div className="sp-day-number">
                <span>SHOOT</span>
                <strong>
                  {String(index + 1).padStart(2, "0")}
                </strong>
              </div>

              <div className="sp-day-content">
                <span className="sp-date">
                  {formatDate(day.date)}
                </span>

                <h3>{day.title}</h3>

                <div className="sp-details">
                  <span>
                    <MapPin size={15} />
                    {day.location}
                  </span>

                  <span>
                    <Clock size={15} />
                    {day.time}
                  </span>

                  <span>
                    <Film size={15} />
                    Scenes: {day.scenes || "TBD"}
                  </span>

                  <span>
                    <Users size={15} />
                    {day.crew || "Crew TBD"}
                  </span>
                </div>

                {day.notes && (
                  <p className="sp-notes">{day.notes}</p>
                )}
              </div>

              <div className="sp-day-controls">
                <select
                  aria-label={`Status for ${day.title}`}
                  className={`sp-status ${day.status
                    .toLowerCase()
                    .replaceAll(" ", "-")}`}
                  value={day.status}
                  onChange={(e) =>
                    changeStatus(day.id, e.target.value)
                  }
                >
                  <option>Pending</option>
                  <option>In Progress</option>
                  <option>Completed</option>
                </select>

                <div className="sp-edit-actions">
                  <button
                    className="sp-icon-button"
                    onClick={() => editDay(day)}
                    aria-label="Edit shooting day"
                  >
                    <Pencil size={16} />
                  </button>

                  <button
                    className="sp-icon-button sp-delete"
                    onClick={() => deleteDay(day.id)}
                    aria-label="Delete shooting day"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              </div>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
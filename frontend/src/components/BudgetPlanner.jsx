import { useEffect, useState } from "react";
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import {
  Wallet,
  RotateCcw,
  Save,
  AlertTriangle,
  CheckCircle2,
} from "lucide-react";

import "./BudgetPlanner.css";

const DEFAULT_CATEGORIES = [
  { name: "Cast & Crew", percent: 30, color: "#c6a56b" },
  { name: "Camera & Equipment", percent: 20, color: "#96764b" },
  { name: "Locations & Art Direction", percent: 10, color: "#e0c89e" },
  { name: "Food & Transportation", percent: 10, color: "#776c5e" },
  { name: "Post Production", percent: 15, color: "#a48d70" },
  { name: "Marketing & Distribution", percent: 5, color: "#57535e" },
  { name: "Contingency", percent: 10, color: "#b9b1a5" },
];

const currency = (value) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);

function loadBudget(key, initialBudget) {
  try {
    const saved = JSON.parse(localStorage.getItem(key));

    if (saved && Array.isArray(saved.categories)) {
      return saved;
    }
  } catch {
    // Use defaults if stored data is unavailable.
  }

  return {
    budget: Math.max(0, Math.floor(Number(initialBudget) || 0)),
    categories: DEFAULT_CATEGORIES.map((item) => ({ ...item })),
  };
}

export default function BudgetPlanner({ production }) {
  const storageKey = `cinecrew-budget-${production?.id ?? production?.title ?? "default"}`;

  const initial = loadBudget(
    storageKey,
    production?.budget ?? 50000
  );

  const [budget, setBudget] = useState(initial.budget);
  const [categories, setCategories] = useState(initial.categories);
  const [message, setMessage] = useState("");

  useEffect(() => {
    const saved = loadBudget(
      storageKey,
      production?.budget ?? 50000
    );

    setBudget(saved.budget);
    setCategories(saved.categories);
    setMessage("");
  }, [storageKey, production?.budget]);

  const totalPercent = categories.reduce(
    (sum, item) => sum + item.percent,
    0
  );

  const data = categories.map((item) => ({
    ...item,
    amount: Math.floor((budget * item.percent) / 100),
  }));

  // Assign rounding differences to contingency.
  if (totalPercent === 100) {
    const difference =
      budget - data.reduce((sum, item) => sum + item.amount, 0);

    data[data.length - 1].amount += difference;
  }

  const allocated = data.reduce(
    (sum, item) => sum + item.amount,
    0
  );

  const remaining = budget - allocated;
  const overBudget = totalPercent > 100;

  const updatePercentage = (index, value) => {
    setCategories((previous) =>
      previous.map((item, i) =>
        i === index
          ? { ...item, percent: Number(value) }
          : item
      )
    );

    setMessage("");
  };

  const resetBudget = () => {
    setCategories(
      DEFAULT_CATEGORIES.map((item) => ({ ...item }))
    );
    setMessage("");
  };

  const saveBudget = () => {
    if (overBudget) {
      setMessage("Reduce allocations before saving.");
      return;
    }

    try {
      localStorage.setItem(
        storageKey,
        JSON.stringify({ budget, categories })
      );

      setMessage("Budget saved successfully.");
    } catch {
      setMessage("Unable to save budget.");
    }
  };

  return (
    <section className="bp-container">
      <header className="bp-header">
        <div>
          <span className="bp-eyebrow">
            PRODUCTION FINANCE
          </span>

          <h1>Budget Planner</h1>

          <p>
            Plan every rupee. Bring your vision to life.
          </p>
        </div>

        <button className="bp-button" onClick={resetBudget}>
          <RotateCcw size={16} />
          Reset allocations
        </button>
      </header>

      <div className="bp-budget-input">
        <label htmlFor="production-budget">
          TOTAL PRODUCTION BUDGET (INR)
        </label>

        <div className="bp-input-wrapper">
          <Wallet size={22} />

          <input
            id="production-budget"
            type="number"
            min="0"
            step="1"
            value={budget}
            onChange={(event) => {
              setBudget(
                Math.max(
                  0,
                  Math.floor(Number(event.target.value) || 0)
                )
              );
              setMessage("");
            }}
          />
        </div>
      </div>

      <div className="bp-stats">
        <div className="bp-stat">
          <span>Total Budget</span>
          <h2>{currency(budget)}</h2>
        </div>

        <div className="bp-stat">
          <span>Allocated Budget</span>
          <h2>{currency(allocated)}</h2>
        </div>

        <div className="bp-stat">
          <span>
            {overBudget ? "Over Budget" : "Remaining Budget"}
          </span>

          <h2 className={overBudget ? "bp-danger" : "bp-success"}>
            {currency(Math.abs(remaining))}
          </h2>
        </div>
      </div>

      <div className="bp-grid">
        <div className="bp-panel">
          <span className="bp-eyebrow">FINANCIAL OVERVIEW</span>
          <h2>Budget Distribution</h2>

          <div className="bp-chart">
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie
                  data={data}
                  dataKey="amount"
                  nameKey="name"
                  innerRadius={80}
                  outerRadius={110}
                  paddingAngle={3}
                  stroke="none"
                  startAngle={90}
                  endAngle={-270}
                >
                  {data.map((item) => (
                    <Cell key={item.name} fill={item.color} />
                  ))}
                </Pie>

                <Tooltip
                  formatter={(value) => currency(value)}
                  contentStyle={{
                    background: "#181818",
                    border: "1px solid #383127",
                    borderRadius: "8px",
                    color: "#fff",
                  }}
                  itemStyle={{ color: "#e5c58f" }}
                />
              </PieChart>
            </ResponsiveContainer>

            <div className="bp-chart-center">
              <strong>{totalPercent}%</strong>
              <span>ALLOCATED</span>
            </div>
          </div>

          <div className="bp-legend">
            {data.map((item) => (
              <div className="bp-legend-row" key={item.name}>
                <span
                  className="bp-dot"
                  style={{ background: item.color }}
                />

                <span>{item.name}</span>

                <strong>{currency(item.amount)}</strong>
              </div>
            ))}
          </div>
        </div>

        <div className="bp-panel">
          <span className="bp-eyebrow">RESOURCE MANAGEMENT</span>
          <h2>Department Allocations</h2>

          <div className="bp-allocations">
            {data.map((item, index) => (
              <div className="bp-allocation" key={item.name}>
                <div className="bp-allocation-heading">
                  <span>{item.name}</span>
                  <strong>{currency(item.amount)}</strong>
                </div>

                <div className="bp-slider-row">
                  <input
                    type="range"
                    min="0"
                    max="100"
                    step="1"
                    aria-label={item.name}
                    value={item.percent}
                    onChange={(event) =>
                      updatePercentage(index, event.target.value)
                    }
                    style={{
                      background: `linear-gradient(
                        to right,
                        #c6a56b ${item.percent}%,
                        #292929 ${item.percent}%
                      )`,
                    }}
                  />

                  <span>{item.percent}%</span>
                </div>
              </div>
            ))}
          </div>

          <div
            className={`bp-status ${
              overBudget ? "bp-status-error" : ""
            }`}
          >
            {overBudget ? (
              <AlertTriangle size={18} />
            ) : (
              <CheckCircle2 size={18} />
            )}

            <span>
              {overBudget
                ? `Allocations exceed 100% by ${totalPercent - 100}%.`
                : totalPercent === 100
                ? "Your production budget is fully allocated."
                : `${100 - totalPercent}% of your budget is unallocated.`}
            </span>
          </div>

          <button
            className="bp-save"
            onClick={saveBudget}
            disabled={overBudget}
          >
            <Save size={17} />
            Save Production Budget
          </button>

          {message && (
            <p className="bp-message" role="status">
              {message}
            </p>
          )}
        </div>
      </div>

      <p className="bp-disclaimer">
        These are planning allocations, not verified market
        quotations. Confirm actual expenses before production.
      </p>
    </section>
  );
}
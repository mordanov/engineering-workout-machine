import { Fragment } from "react";

const MODE_LABELS = {
  equality: "equality search",
  range: "range scan",
  filter: "filter only",
  none: "not used",
};

function colMode(col, planText) {
  if (planText.includes(`${col}=?`)) return "equality";
  if ([`${col}>?`, `${col}>=?`, `${col}<?`, `${col}<=?`].some((p) => planText.includes(p))) return "range";
  if (!planText.includes("SEARCH")) return "none";
  return "filter";
}

export default function BTreeAccess({ columns, planText }) {
  if (!columns?.length) return null;
  const isCovering = planText.includes("COVERING");
  return (
    <div className="btree-access">
      <h3>B-tree access</h3>
      <div className="btree-path">
        {columns.map((col, i) => {
          const mode = colMode(col, planText);
          return (
            <Fragment key={col}>
              {i > 0 && <span className="btree-connector" aria-hidden="true">↓</span>}
              <div className={`btree-step btree-step--${mode}`}>
                <span className="btree-step-col">{col}</span>
                <span className="btree-step-mode">{MODE_LABELS[mode]}</span>
              </div>
            </Fragment>
          );
        })}
        <span className="btree-connector" aria-hidden="true">↓</span>
        <div className="btree-step btree-step--result">
          <span className="btree-step-col">{isCovering ? "result from index" : "table lookup"}</span>
          <span className="btree-step-mode">{isCovering ? "covering" : "row fetch"}</span>
        </div>
      </div>
    </div>
  );
}

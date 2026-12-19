import type { UserProfile } from "../types";

const CLEARANCE_COLOR: Record<string, string> = {
  public: "var(--synthesis)",
  internal: "var(--query)",
  confidential: "var(--permission)",
};

export default function PersonaSelector({
  users,
  selectedId,
  onSelect,
  disabled,
}: {
  users: UserProfile[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  disabled?: boolean;
}) {
  const selected = users.find((u) => u.user_id === selectedId);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <label style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-soft)", textTransform: "uppercase" }}>
        Ask as
      </label>
      <select
        value={selectedId ?? ""}
        onChange={(e) => onSelect(e.target.value)}
        disabled={disabled}
        style={{
          padding: "8px 12px",
          borderRadius: 8,
          border: "1px solid var(--border-strong)",
          fontSize: 13.5,
          background: "var(--bg)",
        }}
      >
        <option value="" disabled>
          Select an employee
        </option>
        {users.map((u) => (
          <option key={u.user_id} value={u.user_id}>
            {u.display_name}: {u.role} ({u.department})
          </option>
        ))}
      </select>
      {selected && (
        <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11.5 }}>
          <span
            style={{
              width: 7, height: 7, borderRadius: "50%",
              background: CLEARANCE_COLOR[selected.clearance] ?? "var(--ink-faint)",
            }}
          />
          <span style={{ color: "var(--ink-faint)" }}>
            {selected.clearance.toUpperCase()} clearance
          </span>
        </div>
      )}
    </div>
  );
}

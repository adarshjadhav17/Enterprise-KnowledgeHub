import { NavLink, Route, HashRouter, Routes } from "react-router-dom";
import Chat from "./pages/Chat";
import Flow from "./pages/Flow";

export default function App() {
  return (
    <HashRouter>
      <div style={{ display: "flex", flexDirection: "column", height: "100vh" }}>
        <header
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "14px 24px",
            borderBottom: "1px solid var(--border)",
            background: "var(--bg)",
            flexShrink: 0,
          }}
        >
          <NavLink
            to="/"
            style={{
              color: "inherit",
              fontFamily: "var(--font-display)",
              fontWeight: 700,
              fontSize: 17,
              textDecoration: "none",
            }}
          >
              Enterprise KnowledgeHub
          </NavLink>
          <nav style={{ display: "flex", gap: 4 }}>
            <NavTab to="/">Ask</NavTab>
            <NavTab to="/flow">Answer Journey</NavTab>
          </nav>
        </header>
        <main style={{ flex: 1, minHeight: 0 }}>
          <Routes>
            <Route path="/" element={<Chat />} />
            <Route path="/flow" element={<Flow />} />
          </Routes>
        </main>
      </div>
    </HashRouter>
  );
}

function NavTab({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      style={({ isActive }) => ({
        padding: "8px 14px",
        borderRadius: 999,
        fontSize: 14,
        fontWeight: 600,
        textDecoration: "none",
        color: isActive ? "var(--accent-ink)" : "var(--ink-soft)",
        background: isActive ? "var(--accent-soft)" : "transparent",
      })}
    >
      {children}
    </NavLink>
  );
}

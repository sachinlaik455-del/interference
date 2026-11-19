import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import Contact from "./pages/Contact";
import Dashboard from "./pages/Dashboard";
import Faq from "./pages/Faq";
import History from "./pages/History";
import Landing from "./pages/Landing";
import { Login, Register } from "./pages/Auth";
import Privacy from "./pages/Privacy";
import Settings from "./pages/Settings";
import Terms from "./pages/Terms";
import Workspace from "./pages/Workspace";

function TopBar() {
  const { user, logout } = useAuth();
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <Link to="/" className="wordmark">
          <span className="mark" aria-hidden="true"></span>
          Image Card
        </Link>
        <nav className="topnav" aria-label="Main">
          <NavLink to="/" end>
            Protect
          </NavLink>
          {user && (
            <>
              <NavLink to="/app/history">History</NavLink>
              <NavLink to="/app/settings">Settings</NavLink>
            </>
          )}
          <NavLink to="/faq">FAQ</NavLink>
        </nav>
        <div className="topbar-spacer" />
        {user && !user.is_guest ? (
          <>
            <span className="userchip">{user.email}</span>
            <button className="btn btn-ghost btn-sm" onClick={logout}>
              Sign out
            </button>
          </>
        ) : (
          <Link to="/login" className="btn btn-ghost btn-sm">
            Sign in
          </Link>
        )}
      </div>
      {user?.is_guest && (
        <div className="guest-banner">
          Guest mode — files are deleted automatically within 24 hours.{" "}
          <Link to="/register">Create a free account</Link> to keep them for 30 days.
        </div>
      )}
    </header>
  );
}

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="container skeleton">Loading…</div>;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <>
      <TopBar />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/faq" element={<Faq />} />
        <Route path="/contact" element={<Contact />} />
        <Route path="/terms" element={<Terms />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route
          path="/app"
          element={
            <RequireAuth>
              <Dashboard />
            </RequireAuth>
          }
        />
        <Route
          path="/app/images/:imageId"
          element={
            <RequireAuth>
              <Workspace />
            </RequireAuth>
          }
        />
        <Route
          path="/app/jobs/:jobId"
          element={
            <RequireAuth>
              <Workspace />
            </RequireAuth>
          }
        />
        <Route
          path="/app/history"
          element={
            <RequireAuth>
              <History />
            </RequireAuth>
          }
        />
        <Route
          path="/app/settings"
          element={
            <RequireAuth>
              <Settings />
            </RequireAuth>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}

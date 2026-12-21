import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { type ReactElement } from 'react';
import { useAuth, homeRouteFor } from './contexts/AuthContext';
import type { RoleName } from './lib/types';
import Layout from './components/Layout';
import Login from './pages/Login';
import OdishaSafety from './pages/OdishaSafety';
import FieldReview from './pages/authority/FieldReview';
import VehiclePilot from './pages/authority/VehiclePilot';
import Overview from './pages/authority/Overview';
import LiveMonitoring from './pages/authority/LiveMonitoring';
import RiskMap from './pages/authority/RiskMap';
import NearMiss from './pages/authority/NearMiss';
import Incidents from './pages/authority/Incidents';
import Analytics from './pages/authority/Analytics';
import EmergencyResponse from './pages/authority/EmergencyResponse';
import Ambulances from './pages/authority/Ambulances';
import Hospitals from './pages/authority/Hospitals';
import Alerts from './pages/authority/Alerts';
import Sensors from './pages/authority/Sensors';
import SystemHealth from './pages/authority/SystemHealth';
import Users from './pages/authority/Users';
import AuditLogs from './pages/authority/AuditLogs';
import Settings from './pages/authority/Settings';
import Simulation from './pages/authority/Simulation';
import DriverHome from './pages/driver/DriverHome';
import EmergencyConsole from './pages/emergency/EmergencyConsole';

function RequireRole({ children, roles }: { children: ReactElement; roles?: RoleName[] }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="flex h-screen items-center justify-center bg-shell text-inkdim">Loading session…</div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  if (roles && user.role && !roles.includes(user.role)) return <Navigate to={homeRouteFor(user.role)} replace />;
  return children;
}

export default function App() {
  const { user, loading } = useAuth();
  return (
    <Routes>
      <Route path="/odisha-safety" element={<OdishaSafety />} />
      <Route path="/login" element={loading ? <div className="flex h-screen items-center justify-center bg-shell text-inkdim">Loading…</div> : user ? <Navigate to={homeRouteFor(user.role)} replace /> : <Login />} />

      {/* Authority / admin control centre */}
      <Route element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER', 'ANALYST', 'PARAMEDIC']}><Layout /></RequireRole>}>
        <Route path="/authority/field-reports" element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY']}><FieldReview /></RequireRole>} />
        <Route path="/authority/vehicle-pilot" element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER']}><VehiclePilot /></RequireRole>} />
        <Route path="/authority/overview" element={<Overview />} />
        <Route path="/authority/monitor" element={<LiveMonitoring />} />
        <Route path="/authority/map" element={<RiskMap />} />
        <Route path="/authority/near-miss" element={<NearMiss />} />
        <Route path="/authority/incidents" element={<Incidents />} />
        <Route path="/authority/analytics" element={<Analytics />} />
        <Route path="/authority/emergency" element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER']}><EmergencyResponse /></RequireRole>} />
        <Route path="/authority/ambulances" element={<Ambulances />} />
        <Route path="/authority/hospitals" element={<Hospitals />} />
        <Route path="/authority/alerts" element={<Alerts />} />
        <Route path="/authority/sensors" element={<Sensors />} />
        <Route path="/authority/health" element={<SystemHealth />} />
        <Route path="/authority/users" element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY']}><Users /></RequireRole>} />
        <Route path="/authority/audit" element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY']}><AuditLogs /></RequireRole>} />
        <Route path="/authority/settings" element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY']}><Settings /></RequireRole>} />
        <Route path="/authority/simulation" element={<RequireRole roles={['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER']}><Simulation /></RequireRole>} />
      </Route>

      {/* Emergency response console (dispatchers / paramedics) */}
      <Route path="/emergency" element={<RequireRole roles={['DISPATCHER', 'PARAMEDIC', 'SYSTEM_ADMIN', 'AUTHORITY']}><EmergencyConsole /></RequireRole>} />

      {/* Driver PWA */}
      <Route path="/driver" element={<RequireRole roles={['DRIVER', 'SYSTEM_ADMIN']}><DriverHome /></RequireRole>} />

      <Route path="/" element={<Navigate to={user ? homeRouteFor(user.role) : '/login'} replace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

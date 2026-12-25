import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { LoadingState } from "./components/StatusStates";
import { AdminScreen } from "./screens/AdminScreen";
import { AskScreen } from "./screens/AskScreen";
import { BalancesScreen } from "./screens/BalancesScreen";
import { BillsScreen } from "./screens/BillsScreen";
import { DataEntryScreen } from "./screens/DataEntryScreen";
import { ForcePasswordChangeScreen } from "./screens/ForcePasswordChangeScreen";
import { IssuesScreen } from "./screens/IssuesScreen";
import { LoginScreen } from "./screens/LoginScreen";
import { OverviewScreen } from "./screens/OverviewScreen";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="mx-auto max-w-md px-4 py-12">
        <LoadingState label="Checking session..." />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (user.must_change_password) {
    return <Navigate to="/change-password" replace />;
  }
  return <>{children}</>;
}

function RequirePasswordChange({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="mx-auto max-w-md px-4 py-12">
        <LoadingState label="Checking session..." />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (!user.must_change_password) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (!user || user.role !== "admin") {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

function PublicOnlyLogin() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="mx-auto max-w-md px-4 py-12">
        <LoadingState label="Checking session..." />
      </div>
    );
  }
  if (user) {
    return <Navigate to={user.must_change_password ? "/change-password" : "/"} replace />;
  }
  return <LoginScreen />;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<PublicOnlyLogin />} />
          <Route
            path="/change-password"
            element={
              <RequirePasswordChange>
                <ForcePasswordChangeScreen />
              </RequirePasswordChange>
            }
          />
          <Route
            element={
              <RequireAuth>
                <Layout />
              </RequireAuth>
            }
          >
            <Route path="/" element={<OverviewScreen />} />
            <Route path="/bills" element={<BillsScreen />} />
            <Route path="/records" element={<DataEntryScreen />} />
            <Route path="/balances" element={<BalancesScreen />} />
            <Route path="/issues" element={<IssuesScreen />} />
            <Route path="/ask" element={<AskScreen />} />
            <Route
              path="/admin"
              element={
                <RequireAdmin>
                  <AdminScreen />
                </RequireAdmin>
              }
            />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

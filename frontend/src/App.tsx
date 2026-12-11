import { App as AntdApp } from "antd";
import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/AppLayout";
import { AdminPage } from "./pages/AdminPage";
import { BatchImportPage } from "./pages/BatchImportPage";
import { LoginPage } from "./pages/LoginPage";
import { OrderCenterPage } from "./pages/OrderCenterPage";
import { WorkbenchPage } from "./pages/WorkbenchPage";
import { useAuthStore } from "./stores/useAuthStore";
import { NotifyBridge } from "./utils/notify";

function RequireAuth({ children }: { children: ReactNode }) {
  const token = useAuthStore((s) => s.token);
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  if (user?.role !== "admin") {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <AntdApp>
      <NotifyBridge />
      <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <RequireAuth>
              <AppLayout />
            </RequireAuth>
          }
        >
          <Route index element={<OrderCenterPage />} />
          <Route path="workbench" element={<WorkbenchPage />} />
          <Route path="batch-import" element={<BatchImportPage />} />
          <Route
            path="admin"
            element={
              <RequireAdmin>
                <AdminPage />
              </RequireAdmin>
            }
          />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
    </AntdApp>
  );
}

export default App;

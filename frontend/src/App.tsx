import { QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AuthProvider, ProtectedRoute, PublicOnlyRoute } from "@/features/auth/AuthProvider";
import { AppShell } from "@/layouts/AppShell";
import { queryClient } from "@/shared/lib/query-client";
import { ThemeProvider } from "@/shared/theme/ThemeProvider";
import { Skeleton, ToastProvider } from "@/shared/ui";

const LoginPage = lazy(() => import("@/pages/LoginPage").then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() =>
  import("@/pages/RegisterPage").then((m) => ({ default: m.RegisterPage })),
);
const ForgotPasswordPage = lazy(() =>
  import("@/pages/ForgotPasswordPage").then((m) => ({ default: m.ForgotPasswordPage })),
);
const ResetPasswordPage = lazy(() =>
  import("@/pages/ResetPasswordPage").then((m) => ({ default: m.ResetPasswordPage })),
);
const AcceptInvitePage = lazy(() =>
  import("@/pages/AcceptInvitePage").then((m) => ({ default: m.AcceptInvitePage })),
);
const DashboardPage = lazy(() =>
  import("@/pages/DashboardPage").then((m) => ({ default: m.DashboardPage })),
);
const TasksPage = lazy(() => import("@/pages/TasksPage").then((m) => ({ default: m.TasksPage })));
const ProjectsPage = lazy(() =>
  import("@/pages/ProjectsPage").then((m) => ({ default: m.ProjectsPage })),
);
const ProjectDetailPage = lazy(() =>
  import("@/pages/ProjectDetailPage").then((m) => ({ default: m.ProjectDetailPage })),
);
const TeamsPage = lazy(() => import("@/pages/TeamsPage").then((m) => ({ default: m.TeamsPage })));
const CalendarPage = lazy(() =>
  import("@/pages/CalendarPage").then((m) => ({ default: m.CalendarPage })),
);
const NotificationsPage = lazy(() =>
  import("@/pages/NotificationsPage").then((m) => ({ default: m.NotificationsPage })),
);
const NotificationPreferencesPage = lazy(() =>
  import("@/pages/NotificationPreferencesPage").then((m) => ({
    default: m.NotificationPreferencesPage,
  })),
);
const ImportPage = lazy(() => import("@/pages/ImportPage").then((m) => ({ default: m.ImportPage })));
const SettingsPage = lazy(() =>
  import("@/pages/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const TvModePage = lazy(() =>
  import("@/pages/TvModePage").then((m) => ({ default: m.TvModePage })),
);
const PrintTasksPage = lazy(() =>
  import("@/pages/PrintTasksPage").then((m) => ({ default: m.PrintTasksPage })),
);
const AuditPage = lazy(() =>
  import("@/pages/AuditPage").then((m) => ({ default: m.AuditPage })),
);
const ManagerPage = lazy(() =>
  import("@/pages/ManagerPage").then((m) => ({ default: m.ManagerPage })),
);
const ProfilePage = lazy(() =>
  import("@/pages/ProfilePage").then((m) => ({ default: m.ProfilePage })),
);

function PageFallback() {
  return (
    <div className="space-y-4 p-6">
      <Skeleton className="h-10 w-64" />
      <Skeleton className="h-48 w-full" />
    </div>
  );
}

export function App() {
  return (
    <ThemeProvider>
      <MotionConfig reducedMotion="user">
        <QueryClientProvider client={queryClient}>
          <ToastProvider>
            <BrowserRouter>
              <AuthProvider>
                <Suspense fallback={<PageFallback />}>
                  <Routes>
                    <Route
                      path="/login"
                      element={
                        <PublicOnlyRoute>
                          <LoginPage />
                        </PublicOnlyRoute>
                      }
                    />
                    <Route
                      path="/register"
                      element={
                        <PublicOnlyRoute>
                          <RegisterPage />
                        </PublicOnlyRoute>
                      }
                    />
                    <Route
                      path="/forgot-password"
                      element={
                        <PublicOnlyRoute>
                          <ForgotPasswordPage />
                        </PublicOnlyRoute>
                      }
                    />
                    {/* Reachable while signed in too: the link arrives by e-mail. */}
                    <Route path="/reset-password" element={<ResetPasswordPage />} />
                    <Route path="/invite" element={<AcceptInvitePage />} />

                    <Route
                      path="/print/tasks"
                      element={
                        <ProtectedRoute>
                          <PrintTasksPage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="/tv"
                      element={
                        <ProtectedRoute>
                          <TvModePage />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      element={
                        <ProtectedRoute>
                          <AppShell />
                        </ProtectedRoute>
                      }
                    >
                      <Route path="/dashboard" element={<DashboardPage />} />
                      <Route path="/tasks" element={<TasksPage />} />
                      <Route path="/projects" element={<ProjectsPage />} />
                      <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
                      <Route path="/calendar" element={<CalendarPage />} />
                      <Route path="/import" element={<ImportPage />} />
                      <Route path="/import/:jobId" element={<ImportPage />} />
                      <Route path="/teams" element={<TeamsPage />} />
                      <Route path="/notifications" element={<NotificationsPage />} />
                      <Route
                        path="/notifications/preferences"
                        element={<NotificationPreferencesPage />}
                      />
                      <Route path="/settings" element={<SettingsPage />} />
                      <Route path="/profile" element={<ProfilePage />} />
                      <Route path="/manager" element={<ManagerPage />} />
                      <Route path="/audit" element={<AuditPage />} />
                    </Route>

                    <Route path="*" element={<Navigate to="/dashboard" replace />} />
                  </Routes>
                </Suspense>
              </AuthProvider>
            </BrowserRouter>
          </ToastProvider>
        </QueryClientProvider>
      </MotionConfig>
    </ThemeProvider>
  );
}

export default App;

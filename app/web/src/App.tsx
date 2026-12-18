import { lazy, Suspense } from "react";
import type * as React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppShell } from "@/components/AppShell";
import { TopBarProvider } from "@/components/topbar";
import { ApiError } from "@/lib/api";
import { SkeletonBlock } from "@/components/states";

// Each page is its own chunk, so heavy libraries (charts, highlighter) load only where used.
const OverviewPage = lazy(() => import("@/pages/OverviewPage"));
const AuditPage = lazy(() => import("@/pages/AuditPage"));
const DatasetPage = lazy(() => import("@/pages/DatasetPage"));
const ModelsPage = lazy(() => import("@/pages/ModelsPage"));
const VerificationPage = lazy(() => import("@/pages/VerificationPage"));
const RunsPage = lazy(() => import("@/pages/RunsPage"));
const RunDetailPage = lazy(() => import("@/pages/RunDetailPage"));
const HelpPage = lazy(() => import("@/pages/HelpPage"));
const NotFoundPage = lazy(() => import("@/pages/NotFoundPage"));

function PageFallback() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true" aria-label="Loading page">
      <SkeletonBlock height={40} className="max-w-md" />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <SkeletonBlock key={i} height={120} />
        ))}
      </div>
      <SkeletonBlock height={320} />
    </div>
  );
}

const page = (el: React.ReactNode) => <Suspense fallback={<PageFallback />}>{el}</Suspense>;

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Do not retry client errors (404 for an unknown run etc.).
      retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        <TooltipProvider delayDuration={200}>
          <TopBarProvider>
            <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
              <Routes>
                <Route element={<AppShell />}>
                  <Route index element={page(<OverviewPage />)} />
                  <Route path="audit" element={page(<AuditPage />)} />
                  <Route path="dataset" element={page(<DatasetPage />)} />
                  <Route path="models" element={page(<ModelsPage />)} />
                  <Route path="verification" element={page(<VerificationPage />)} />
                  <Route path="runs" element={page(<RunsPage />)} />
                  <Route path="runs/:runId" element={page(<RunDetailPage />)} />
                  <Route path="help" element={page(<HelpPage />)} />
                  <Route path="*" element={page(<NotFoundPage />)} />
                </Route>
              </Routes>
            </BrowserRouter>
          </TopBarProvider>
        </TooltipProvider>
      </MotionConfig>
    </QueryClientProvider>
  );
}

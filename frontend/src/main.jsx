import { lazy, StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import "./index.css";
import Layout from "./components/Layout";
import { SettingsProvider } from "./lib/settings";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const LiveCoach = lazy(() => import("./pages/LiveCoach"));
const VideoAnalysis = lazy(() => import("./pages/VideoAnalysis"));
const PhotoCheck = lazy(() => import("./pages/PhotoCheck"));
const Models = lazy(() => import("./pages/Models"));
const HistoryPage = lazy(() => import("./pages/History"));
const Settings = lazy(() => import("./pages/Settings"));

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <SettingsProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="live" element={<LiveCoach />} />
            <Route path="video" element={<VideoAnalysis />} />
            <Route path="photo" element={<PhotoCheck />} />
            <Route path="models" element={<Models />} />
            <Route path="history" element={<HistoryPage />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Dashboard />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </SettingsProvider>
  </StrictMode>
);

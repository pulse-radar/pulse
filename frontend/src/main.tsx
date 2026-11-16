import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { ErrorBoundary } from "./features/errors/ErrorBoundary";
import { installErrorReporter } from "./features/errors/reporter";
import "./features/pwa/InstallApp"; // listens for the install prompt from the first load
import "./styles/global.css";

installErrorReporter();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </StrictMode>,
);


// Installable app (PWA): register the service worker in production builds only.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => undefined);
  });
}

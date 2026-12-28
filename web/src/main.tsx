import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { EditorProvider } from "./app/store";
import { ErrorBoundary } from "./components/ErrorBoundary";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/manrope";
import "./styles.css";

const host = document.getElementById("root");
if (!host) throw new Error("editor root element is missing");

createRoot(host).render(
  <StrictMode>
    <ErrorBoundary>
      <EditorProvider>
        <App />
      </EditorProvider>
    </ErrorBoundary>
  </StrictMode>,
);

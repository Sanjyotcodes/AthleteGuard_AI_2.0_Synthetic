import React from "react";
import { createRoot } from "react-dom/client";
// Fonts are bundled locally by Vite (OFL-1.1); no runtime font CDN.
import "@fontsource/barlow-condensed/latin-600.css";
import "@fontsource/barlow-condensed/latin-700.css";
import "@fontsource-variable/inter/wght.css";
import "./style.css";
import { App } from "./App";

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

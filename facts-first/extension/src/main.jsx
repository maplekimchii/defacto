import "@astryxdesign/core/reset.css";
import "@astryxdesign/core/astryx.css";
import { Theme } from "@astryxdesign/core/theme";
import { createRoot } from "react-dom/client";
import { App } from "./App.jsx";
import { defaultThemeSlug, themeModes, themes } from "./astryx-themes.js";

createRoot(document.getElementById("root")).render(
  <Theme theme={themes[defaultThemeSlug]} mode={themeModes[defaultThemeSlug] ?? "system"}>
    <App />
  </Theme>,
);

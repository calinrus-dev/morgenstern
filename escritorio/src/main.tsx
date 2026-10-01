import { createRoot } from "react-dom/client";
import App from "./App";
import "@fontsource/dm-sans/latin-400.css";
import "@fontsource/dm-sans/latin-500.css";
import "@fontsource/dm-sans/latin-600.css";
import "@fontsource/literata/latin-400.css";
import "@fontsource/literata/latin-500.css";
import "./styles.css";

createRoot(document.getElementById("root")!).render(<App />);

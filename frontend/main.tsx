import { createRoot } from "react-dom/client";
import "@fontsource-variable/fraunces";
import "@fontsource-variable/inter";
import App from "./app/page";
import "./app/globals.css";

createRoot(document.getElementById("root")!).render(<App />);

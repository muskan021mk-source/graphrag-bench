import { Component } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "./style.css";

// Show the problem on screen instead of a blank page.
class ShowErrors extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    if (!this.state.error) return this.props.children;
    return <pre style={{ padding: 24, whiteSpace: "pre-wrap" }}>Something broke: {String(this.state.error)}</pre>;
  }
}

createRoot(document.getElementById("root")).render(<ShowErrors><App /></ShowErrors>);

import { useState } from "react";

const LOGO_URL: string = import.meta.env.VITE_LOGO_URL ?? "/icon2.png";

export function Header() {
  // Hidden until it actually loads, so a missing logo never shows a broken-image icon.
  const [logoLoaded, setLogoLoaded] = useState(false);
  return (
    <header className="header">
      <img
        className="logo"
        src={LOGO_URL}
        alt=""
        style={logoLoaded ? undefined : { display: "none" }}
        onLoad={() => setLogoLoaded(true)}
      />
      <div>
        <h1>Hike Planner</h1>
        <p className="subtitle">Trails that fit you, food stops on the route, and a recipe for when you get home.</p>
      </div>
    </header>
  );
}

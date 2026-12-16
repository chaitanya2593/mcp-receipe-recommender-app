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
        <h1>Weather-Based Dish Recommender</h1>
        <p className="subtitle">Tell me a dish and a city — I'll check the weather, then cook or find it.</p>
      </div>
    </header>
  );
}

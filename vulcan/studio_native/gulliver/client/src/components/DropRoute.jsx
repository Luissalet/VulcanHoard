import React, { useRef, useState } from "react";

// Wraps a page so a route file (GPX, KML, GeoJSON) can be dropped anywhere on it. The notice only shows while a file is over it.
const routeFile = (transfer) => Array.from(transfer?.files || []).find((f) => /\.(gpx|kml|geojson|json)$/i.test(f.name)) || null;
const carries = (e) => Array.from(e.dataTransfer?.types || []).includes("Files");

export default function DropRoute({ notice, onFile, children, ...rest }) {
  const [over, setOver] = useState(false);
  const depth = useRef(0);
  return (
    <div {...rest}
      onDragEnter={(e) => { if (carries(e)) { e.preventDefault(); depth.current += 1; setOver(true); } }}
      onDragOver={(e) => { if (carries(e)) e.preventDefault(); }}
      onDragLeave={(e) => { if (carries(e)) { depth.current = Math.max(0, depth.current - 1); if (!depth.current) setOver(false); } }}
      onDrop={(e) => {
        if (!carries(e)) return;
        e.preventDefault(); depth.current = 0; setOver(false);
        const file = routeFile(e.dataTransfer);
        if (file) onFile(file);
      }}>
      {children}
      {over && (
        <div className="banner banner-info" role="status" style={{ position: "fixed", left: "50%", bottom: 84, transform: "translateX(-50%)", zIndex: 2000, pointerEvents: "none", borderStyle: "dashed", borderColor: "var(--accent)", whiteSpace: "nowrap" }}>{notice}</div>
      )}
    </div>
  );
}

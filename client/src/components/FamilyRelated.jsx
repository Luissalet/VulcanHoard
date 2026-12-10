import React, { useEffect, useRef } from "react";
import { familyUrl, bindRelated } from "../family.js";
import { tr } from "./animationI18n.js";

export function FamilyText({ text }) {
  useEffect(() => {
    import(/* @vite-ignore */ familyUrl("uri-links.js").href).catch(() => {});
  }, []);
  return <hoard-links endpoint={familyUrl("open").pathname} describe="false" fallback="tab">
    <p className="help mt-2 whitespace-pre-wrap [overflow-wrap:anywhere]" data-hoard-links="on">{text}</p>
  </hoard-links>;
}

export default function FamilyRelated({ uri, title, privateItem, onCount }) {
  const ref = useRef(null);
  const initialTitle = useRef(title);
  useEffect(() => bindRelated(ref.current, onCount), [onCount]);
  return <div id="related-family" className="family-related mt-4" tabIndex={-1}>
    <hoard-related ref={ref} uri={uri} item-title={initialTitle.current} lang={tr("es", "en")} limit="6"
      endpoint={familyUrl("related").pathname} data-private={privateItem ? "" : undefined}
      private-label={tr("Elemento privado: no se consulta la memoria.", "Private item: the memory is not asked.")} />
  </div>;
}

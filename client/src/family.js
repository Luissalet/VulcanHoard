import { tr } from "./components/animationI18n.js";

export const familyUrl = (part) => new URL("api/family/" + part, document.baseURI);

export function focusArrival(node, mark = false) {
  node.focus({ preventScroll: true });
  node.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
  if (!mark) return;
  node.setAttribute("data-hoard-arrived", "");
  const timer = setTimeout(() => node.removeAttribute("data-hoard-arrived"), 4000);
  return () => { clearTimeout(timer); node.removeAttribute("data-hoard-arrived"); };
}

export function bindRelated(node, onCount) {
  let disposed = false;
  let opener;
  let timer;
  const stateChanged = () => {
    clearTimeout(timer);
    const data = node.data;
    onCount(data?.items?.length || 0);
    if (node.state === "loading") {
      timer = setTimeout(() => {
        const status = node.shadowRoot?.querySelector(".status");
        if (status) status.textContent = tr("Sigue buscando…", "Still looking…");
      }, 1000);
    }
    const note = node.shadowRoot?.querySelector(".note");
    if (node.state === "unavailable" && note) {
      note.textContent = data?.reason === "memory_unavailable"
        ? tr("La memoria central no está en marcha.", "The central memory is not running.")
        : tr("La memoria central no ha podido contestar.", "The central memory could not answer.");
    }
  };
  const open = (event) => {
    if (event.type === "auxclick" && event.button !== 1) return;
    const link = event.composedPath().find((element) => element.dataset?.uri);
    if (!link) return;
    event.stopPropagation();
    event.preventDefault();
    const item = node.data?.items?.find(({ uri }) => uri === link.dataset.uri);
    if (!item || !opener) return;
    link.dataset.hoardUri = item.uri;
    if (item.locator) link.dataset.hoardLocator = item.locator;
    void opener.open(link, { tab: event.ctrlKey || event.metaKey || event.button === 1 });
  };
  node.addEventListener("hoard-related-state", stateChanged);
  node.addEventListener("click", open, true);
  node.addEventListener("auxclick", open, true);
  Promise.all([import(/* @vite-ignore */ familyUrl("related.js").href), import(/* @vite-ignore */ familyUrl("uri-links.js").href)])
    .then(([, links]) => {
      if (!disposed) opener = links.enhance(node, { endpoint: familyUrl("open").pathname, fallback: "tab" });
    }).catch(() => {
      if (!disposed) node.textContent = tr("No se pudo cargar Relacionado.", "Related could not be loaded.");
    });
  return () => {
    disposed = true;
    clearTimeout(timer);
    node.removeEventListener("hoard-related-state", stateChanged);
    node.removeEventListener("click", open, true);
    node.removeEventListener("auxclick", open, true);
    opener?.disconnect();
  };
}

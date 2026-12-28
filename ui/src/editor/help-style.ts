// The Help panel's styles, which come with all others of editor-lazy.js, and a drawing that Record needs, too.
import { svgIcon } from "./icons";

export const TRASH = svgIcon("trash-2", '<path d="M10 11v6"/><path d="M14 11v6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>');

export const HELP_STYLE =
  '.sae-help[aria-expanded="true"]::before{transform:rotate(90deg)}' +
  ".sae-help-body{flex:1 0 100%;display:grid;gap:10px;padding-top:6px;border-top:1px solid var(--sae-border)}.sae-help-body :is(p,ul,h4){margin:0}" +
  ".sae-help-body section{display:grid;gap:5px}.sae-help-body h4{font-size:12px;font-weight:700}.sae-help-body ul{display:grid;gap:3px;padding-left:18px}" +
  ".sae-help-grid{display:grid;gap:7px 14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))}" +
  ".sae-help-item{display:grid;align-items:start;gap:5px;grid-template-columns:minmax(0,142px) minmax(0,1fr);line-height:1.35}" +
  ".sae-help-command{display:inline-flex;align-items:center;gap:5px;min-width:0;min-height:24px;padding:2px 6px;border:1px solid var(--sae-border);border-radius:7px;" +
  "color:inherit;line-height:1.2;text-decoration:none;overflow-wrap:anywhere}a.sae-help-command:hover{text-decoration:underline}" +
  ".sae-help-icon{display:inline-flex;flex:0 0 auto}.sae-help-links{display:flex;flex-wrap:wrap;gap:8px 12px}.sae-help-links>a{gap:6px}" +
  ".sae-help-video{margin-left:4px;color:inherit;text-decoration:underline;text-underline-offset:2px}.sae-help-video:hover{color:LinkText}";

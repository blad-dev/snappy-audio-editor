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

// Of the status line, as soon as something runs or there is something to press in it: editor-core.js has no room for it.
export const STATUS_STYLE =
  '.sae-status[data-kind="error"]{font-weight:700}' +
  // Folded to one line, the name makes room for the message, and an error is there in full (F-TB-25).
  ".sae-folded .sae-status{flex:1 1 auto}.sae-folded .sae-controls::after{flex:0 99 auto;min-width:3em}" +
  ".sae-folded .sae-status[data-kind=error]{white-space:normal;text-align:start}" +
  ".sae-status :is(a,button){margin:0 0 0 6px;padding:0;border:0;background:none;color:inherit;font:inherit;text-decoration:underline;text-underline-offset:2px;cursor:pointer}" +
  ".sae-spin::before{content:'';display:inline-block;width:9px;height:9px;margin-right:6px;vertical-align:-1px;" +
  "border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:sae-spin .8s linear infinite}" +
  "@keyframes sae-spin{to{transform:rotate(360deg)}}";

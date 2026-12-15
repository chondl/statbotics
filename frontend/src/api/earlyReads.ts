// Early reads (contract 4.5): the first data requests of a page, sent by a small script
// in the HTML's head while the page's scripts load. It reads only the data address.
// Import-free, erasable TypeScript.

// localStorage key prefix of a hint: until when the store's copy of a file needs no request.
export const HINT_PREFIX = "statbotics.current.v1:";
// The global holding each early read's promise by URL, until the reader takes it.
export const EARLY_GLOBAL = "__statboticsEarly";
export const EARLY_SCRIPT_MAX_BYTES = 1200;

// The route table of contract 4.5 as statements over (l: location, n: now, h: hint,
// b: bucket, c: current season) that leave the URLs in the array u. It is
// written once, in compact ES5, because it runs inside the head script before any of the
// page's scripts: earlyScript embeds it and earlyRequests runs the same text.
//   C(p): the hint of p is current (in the future); A(p, url): url unless C(p);
//   F(p): the URL of key p; L(p): the live copy of p; M: the index.
//   "/teams": the default view (no query parameter but year, no hash) reads the top-100
//   file, at its live copy for the current season; any other view the index.
//   "/team/{digits}[/{Y}]": the current season reads its season part's live copy and the
//   index; another season the index. Part start = min(10, floor((n % 65536) / 1000)) * 1000.
//   A hint follows its file's own windows (store.ts), so a trailing season's top-100 file
//   or team-year file with an open window asks again after a minute, and one whose windows
//   have all closed asks nothing until the next opens.
//   "/event/{key}", "/match/{key}_…": a live year probes (absent hint: live copy and index;
//   expired: live copy; current: none); another season the index. (The pattern also takes
//   "/match/{key}" and "/event/{key}_…", which no page links to: at worst one unused read.)
//   Every byte counts against EARLY_SCRIPT_MAX_BYTES, hence the one-letter names.
const ROUTES =
  'var u=[],M=F("manifest"),P=l.pathname.replace(/\\/+$/,"")||"/",T="team_years/",x,y,k,t,v;' +
  "function C(p){v=h(p);return v!=null&&v>n}" +
  'function F(p){return b+"/"+p+".bin"}' +
  'function L(p){return F("live/"+p)}' +
  "function A(p,w){C(p)||u.push(w)}" +
  'if(P=="/")A(t="home/listing",F(t)),A(t="home/live",F(t));' +
  'else if(P=="/teams"){y=c;k=!l.hash;l.search.slice(1).split("&").forEach(function(e){' +
  'e=e.split("=");e[0]=="year"?y=+e[1]:e[0]&&(k=0)});t=T+y;' +
  'k?A(t+=".limit=100.metric=epa",y==c?L(t):M):A(t,M)}' +
  "else if(x=/^\\/team\\/(\\d+)(\\/(\\d{4}))?$/.exec(P)){y=x[3]?+x[3]:c;" +
  'if(y==c){t=T+c+".part="+Math.min(10,x[1]%65536/1e3|0)*1e3;' +
  'A(t,L(t));A("team/"+x[1],M)}else A("team/"+x[1]+"/"+y,M)}' +
  "else if(x=/^\\/(event|match)\\/([a-z0-9]+)(_[^\\/]*)?$/i.exec(P)){" +
  'k=x[2];t="event/"+k;y=+k.slice(0,4);' +
  "if(y==c||y==c-1&&n<Date.UTC(y,11,28,8)){C(t);v==null?u.push(L(t),M):v>n||u.push(L(t))}" +
  "else A(t,M)}";

// The absolute URLs a page at loc requests early (with cache "no-cache").
export function earlyRequests(
  loc: { pathname: string; search: string; hash: string },
  now: number,
  hint: (path: string) => number | null,
  cfg: { bucket: string; currYear: number }
): string[] {
  const routes = new Function("l", "n", "h", "b", "c", `${ROUTES};return u`);
  return routes(loc, now, hint, cfg.bucket, cfg.currYear);
}

// The handover: a reader's request with cache "no-cache" whose URL the head script
// already requested takes that request's promise, once (the entry is deleted).
// Undefined: no early read for it, so the caller sends its own request.
export function takeEarly<R>(
  url: string,
  init: { cache?: "no-cache" } | undefined,
  early: { [url: string]: Promise<R> } | undefined | null
): Promise<R> | undefined {
  if (!early || init?.cache !== "no-cache" || !Object.prototype.hasOwnProperty.call(early, url)) {
    return undefined;
  }
  const p = early[url];
  delete early[url];
  return p;
}

// The handover for one visit. An early read answers what the data address held when the
// HTML loaded, so only the page's first reads may take it: `track` counts the page's
// reads in flight, and at the first idle moment with none in flight every early read not
// taken is dropped. A later request of the same URL then sends its own.
export function makeEarlyHandover<R>(
  early: () => { [url: string]: Promise<R> } | undefined | null,
  idle: (fn: () => void) => void
) {
  let inFlight = 0;
  let tracked = 0;
  let dropped = false;
  const afterReads: (() => void)[] = [];

  function dropWhenQuiet() {
    idle(() => {
      if (inFlight > 0 || dropped) return;
      dropped = true;
      const table = early();
      if (table) for (const url of Object.keys(table)) delete table[url];
      for (const fn of afterReads.splice(0)) idle(fn);
    });
  }

  return {
    // Runs `fn` at an idle moment after the page's first reads are done (the page collector
    // starts then, after the content they bring is drawn); on a page that has read nothing
    // by the next idle moment, at the one after.
    afterFirstReads(fn: () => void): void {
      idle(() => {
        if (dropped || tracked === 0) idle(fn);
        else afterReads.push(fn);
      });
    },
    take(url: string, init: { cache?: "no-cache" } | undefined): Promise<R> | undefined {
      return dropped ? undefined : takeEarly(url, init, early());
    },
    track<P>(read: Promise<P>): Promise<P> {
      if (dropped) return read;
      inFlight += 1;
      tracked += 1;
      return read.finally(() => {
        inFlight -= 1;
        if (inFlight === 0) dropWhenQuiet();
      });
    },
  };
}

// The head script's text: an IIFE of at most EARLY_SCRIPT_MAX_BYTES that starts each
// early read and keeps its promise in window[EARLY_GLOBAL].
export function earlyScript(cfg: { bucket: string; currYear: number }): string {
  // A hint's value in ms; null or undefined when absent or unreadable.
  const hint = `function(p){try{return+localStorage.getItem(${JSON.stringify(HINT_PREFIX)}+p)||null}catch(e){}}`;
  return (
    `(function(l,n,h,b,c){try{var g=window.${EARLY_GLOBAL}={};` +
    `${ROUTES};u.forEach(function(x){` +
    'try{var p=fetch(x,{cache:"no-cache"});p.catch(function(){});g[x]=p}catch(e){}})' +
    `}catch(e){}})(location,Date.now(),${hint},${JSON.stringify(cfg.bucket)},${Number(cfg.currYear)})`
  );
}

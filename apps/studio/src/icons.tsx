import type { SVGProps } from "react";
const paths: Record<string,string> = {
  grid:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  script:"M6 3h9l4 4v14H6z M14 3v5h5 M9 12h7 M9 16h7",
  board:"M3 5h18v14H3z M3 10h18 M7 5l3 5 M13 5l3 5 M8 15h8",
  cast:"M15 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2 M13 7a4 4 0 1 1-8 0a4 4 0 0 1 8 0 M22 21v-2a4 4 0 0 0-3-4 M16 3a4 4 0 0 1 0 8",
  media:"M3 4h18v16H3z M8 9h.01 M3 17l5-5 4 4 3-3 6 5",
  sound:"M3 10v4 M7 6v12 M12 3v18 M17 8v8 M21 10v4",
  editor:"M4 4h16v16H4z M4 13h16 M7 16h5 M15 16h2 M9 7l5 3-5 2z",
  caption:"M3 5h18v14H3z M10 9H8a2 2 0 0 0 0 4h2 M18 9h-2a2 2 0 0 0 0 4h2",
  render:"M12 3v11 M8 10l4 4 4-4 M4 15v5h16v-5",
  settings:"M4 7h16 M4 17h16 M8 4v6 M16 14v6",
  plus:"M12 5v14 M5 12h14",
  play:"M7 4l13 8-13 8z",
  chevron:"M9 18l6-6-6-6",
  search:"M15 15l5 5 M17 10a7 7 0 1 1-14 0a7 7 0 0 1 14 0",
  film:"M3 4h18v16H3z M7 4v16 M17 4v16 M3 8h4 M3 16h4 M17 8h4 M17 16h4",
  check:"M5 12l4 4L19 6",
  arrow:"M7 17L17 7 M7 7h10v10",
  close:"M6 6l12 12 M18 6L6 18",
};
export function Icon({name,...rest}:SVGProps<SVGSVGElement>&{name:string}) {return <svg aria-hidden="true" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.55" strokeLinecap="round" strokeLinejoin="round" {...rest}><path d={paths[name]??paths.film}/></svg>;}

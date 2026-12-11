// JS mirror of the CSS custom properties in style.css (charts and WebGL need literal colours).
export const color = {
  canvas: "#F4F6F2",
  card: "#FFFFFF",
  ink: "#17211C",
  ink2: "#4B5A51",
  border: "#D7DED6",
  grid: "#E3E8E1",
  nav: "#18251C",
  turf: "#154A32",
  turf2: "#1A5639",
  line: "#F3F8EB",
  lime: "#C8F05A",
  /** Chart series on light surfaces (AA ≥ 3:1 for graphics against white). */
  series: "#1F7A4D",
  seriesFill: "#2E9B63",
  load: "#2B5FB8",
  probability: "#8A4B08",
  baseline: "#8A4B08",
  reference: "#7A877F",
  positive: "#B42318", // pushes model output up
  negative: "#1D6E9E", // pushes model output down
};
export const tooltipStyle = {
  background: "#18251C",
  border: "1px solid #2F4436",
  borderRadius: 8,
  color: "#F3F8EB",
  fontSize: 14,
};
export const axisTick = { fill: "#4B5A51", fontSize: 13 };

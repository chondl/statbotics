"use client";

import Highcharts from "highcharts";
import HighchartsReact from "highcharts-react-official";
import HC_more from "highcharts/highcharts-more";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { APITeamEvent, APITeamYear } from "../../types/api";
import { formatTeamNumber } from "../../utils";
import CaHalfNote from "../CaHalfNote";
import { useShowTeamIcons, useTeamIcons } from "../TeamIcon";
import { ColumnBar, getColumnOptionsDict } from "../columns";
import { filterData } from "../filter";
import { FilterBar } from "../filterBar";
import { DARK_TILE, IconEntry, PLACEHOLDER_TILE } from "../teamIconLookup";
import {
  ICON_HOVER_SIZE,
  View,
  drawOrder,
  iconSizes,
  inView,
  isPhoneWidth,
  selectStandouts,
  standoutLimit,
  hoverTransform,
} from "./bubbleIcons";
import { Dot, LabelBox, placeLabels } from "./bubbleLabels";

if (typeof Highcharts === "object") {
  HC_more(Highcharts);
  // Team icons are cells cropped from the season's icon sheet into blob addresses made by
  // this page (api/icons.ts, iconImageUrls); the tooltip draws them in an <img>.
  if (!Highcharts.AST.allowedReferences.includes("blob:")) {
    Highcharts.AST.allowedReferences.push("blob:");
  }
}

// The chart draws every label above its dot; after each drawing, a label that meets an
// earlier one there moves to a free place beside its dot (bubbleLabels.ts), or is hidden.
function arrangeLabels(this: Highcharts.Chart) {
  const dots: Dot[] = [];
  const labels: LabelBox[] = [];
  const elements: any[] = [];
  ["dots", "icons"].forEach((id) => {
    const series = this.get(id) as any;
    (series?.points ?? []).forEach((point: any) => {
      if (!point.isInside) return;
      const { plotX: x, plotY: y } = point;
      const dot = { x, y, r: (point.options.size ?? 2 * (point.marker?.radius ?? 0)) / 2 };
      dots.push(dot);
      const element = point.dataLabel;
      if (!element?.alignAttr || element.visibility === "hidden") return;
      const { width, height, padding: pad } = element;
      labels.push({ dot, above: { ...element.alignAttr, width, height }, pad });
      elements.push(element);
    });
  });
  const plot = { x: 0, y: 0, width: this.plotWidth, height: this.plotHeight };
  placeLabels(labels, dots, plot).forEach((box, i) => {
    elements[i].attr(box ? { x: box.x, y: box.y, opacity: 1 } : { opacity: 0 });
  });
}

// Highcharts settles overlaps in a "render" handler of its own, which shows every label again.
// It runs the handlers given in the options before that one, and those added later after it.
const arrangeAfterEachDrawing = (chart: Highcharts.Chart) => {
  Highcharts.addEvent(chart, "render", arrangeLabels);
};

type ChartPoint = {
  x: number;
  y: number;
  z: number;
  num: string;
  team: number;
  name: string;
  labelInt: number;
};

type SeriesData = { dots: any[]; icons: any[]; tiles: any[] };

const escapeHtml = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const iconMarker = (entry: IconEntry | null, size: number) =>
  entry
    ? { symbol: `url(${entry.icon})`, width: size, height: size }
    : {
        symbol: "square",
        radius: size / 2,
        fillColor: PLACEHOLDER_TILE,
        lineColor: "rgba(0,0,0,0.15)",
        lineWidth: 1,
      };

// The three series that draw teams: dots for every team that is not a standout,
// icons for the standouts (weakest first, so the strongest are on top), and dark
// tiles under white icons.
function buildSeriesData(
  points: ChartPoint[],
  view: View | null,
  opts: {
    showIcons: boolean;
    limit: number;
    phone: boolean;
    constantZ: boolean;
    getIcon: (team: number) => IconEntry | null;
  }
): SeriesData {
  if (!opts.showIcons) {
    return { dots: points, icons: [], tiles: [] };
  }
  const chosen = new Set(selectStandouts(inView(points, view), opts.limit));
  const standouts = drawOrder(points.filter((p) => chosen.has(p.team)));
  const sizes = iconSizes(standouts, { phone: opts.phone, constantZ: opts.constantZ });
  const icons: any[] = [];
  const tiles: any[] = [];
  standouts.forEach((p) => {
    const entry = opts.getIcon(p.team);
    const size = sizes.get(p.team) ?? 20;
    icons.push({
      ...p,
      id: `icon-${p.team}`,
      size,
      icon: entry?.icon ?? null,
      white: entry?.white ?? false,
      marker: iconMarker(entry, size),
      dataLabels: { y: -(size / 2 + 6) },
    });
    if (entry?.white) {
      tiles.push({
        x: p.x,
        y: p.y,
        id: `tile-${p.team}`,
        marker: { symbol: "square", radius: size / 2, fillColor: DARK_TILE, lineWidth: 0 },
      });
    }
  });
  return { dots: points.filter((p) => !chosen.has(p.team)), icons, tiles };
}

// Point at or tap an icon: it grows to 40 pixels and comes to the front; leaving
// restores it. Done on the drawn elements, without a redraw, so the pointer events
// are not fired again.
function scaleIcon(point: any, grow: boolean) {
  const o = point.options;
  const k = grow ? ICON_HOVER_SIZE / (o.size || 20) : 1;
  const cx = point.plotX;
  const cy = point.plotY;
  const tile = point.series.chart.get(`tile-${o.team}`) as any;
  [tile?.graphic?.element, point.graphic?.element].forEach((el: SVGElement | undefined) => {
    if (!el || cx === undefined || cy === undefined) return;
    if (grow) {
      if (el.dataset.transform === undefined) el.dataset.transform = el.getAttribute("transform") ?? "";
      el.setAttribute("transform", hoverTransform(el.dataset.transform, cx, cy, k));
      el.parentNode?.appendChild(el);
    } else if (el.dataset.transform !== undefined) {
      if (el.dataset.transform) el.setAttribute("transform", el.dataset.transform);
      else el.removeAttribute("transform");
      delete el.dataset.transform;
    }
  });
}

const BubbleChart = ({
  year,
  data,
  columnOptions,
  defaultFilters,
  filters,
  setFilters,
}: {
  year: number;
  data: (APITeamYear | APITeamEvent)[];
  columnOptions: string[];
  defaultFilters: { [key: string]: any };
  filters: { [key: string]: any };
  setFilters: (filters: { [key: string]: any }) => void;
}) => {
  const [width, setWidth] = useState(0);
  // update width on resize
  useEffect(() => {
    const updateWidth = () => setWidth(window.innerWidth);
    window.addEventListener("resize", updateWidth);
    window.addEventListener("orientationchange", updateWidth);
    window.addEventListener("load", updateWidth);
    updateWidth();
    return () => {
      window.removeEventListener("resize", updateWidth);
      window.removeEventListener("orientationchange", updateWidth);
      window.removeEventListener("load", updateWidth);
    };
  }, []);
  const phone = isPhoneWidth(width);
  const limit = standoutLimit(width);

  const [columns, setColumns] = useState({
    x: year >= 2016 ? "Teleop" : "Total EPA",
    y: year >= 2016 ? "Auto + Endgame" : "Wins",
    z: "Constant",
  });

  const [showZero, setShowZero] = useState(false);
  const [showIcons, setShowIcons] = useShowTeamIcons();

  const actualFilters = Object.keys(defaultFilters).reduce(
    (acc, key) => ({ ...acc, [key]: filters[key] || defaultFilters[key] }),
    {}
  );

  const getCount = (datum: APITeamYear | APITeamEvent) => {
    if ("qual" in datum?.record) {
      return datum?.record?.qual?.count;
    } else {
      return datum?.record?.count;
    }
  };

  let filteredData: (APITeamYear | APITeamEvent)[] = filterData(data, actualFilters);
  const numRemoved = filteredData.filter((datum) => getCount(datum) === 0).length;

  if (!showZero) {
    filteredData = filteredData.filter((datum) => getCount(datum) > 0);
  }

  const columnOptionsDict = getColumnOptionsDict(year);
  const xAxis = columnOptionsDict[columns.x];
  const yAxis = columnOptionsDict[columns.y];
  const zAxis = columnOptionsDict[columns.z];
  const constantZ = zAxis?.label === "Constant";

  const scatterData = filteredData.map((datum) => ({
    x: xAxis.accessor(datum),
    y: yAxis.accessor(datum),
    z: zAxis.accessor(datum),
    num: formatTeamNumber(datum.team),
    team: datum.team,
    name: ("name" in datum ? datum.name : (datum as APITeamEvent).team_name) ?? "",
  }));

  const xs = scatterData.map((datum) => datum.x);
  const ys = scatterData.map((datum) => datum.y);
  const zs = scatterData.map((datum) => datum.z);
  const len = Math.min(50, xs.length - 1);
  const xCutoff = [...xs].sort((a, b) => b - a)[len];
  const yCutoff = [...ys].sort((a, b) => b - a)[len];
  const zCutoff = [...zs].sort((a, b) => b - a)[len];

  const xMin = Math.min(Math.min(...xs), 0);
  const yMin = Math.min(Math.min(...ys), 0);

  const xMax = Math.max(...xs);
  const yMax = Math.max(...ys);

  const minSum = Math.min(xMin + yMin, 0);
  const maxSum = Math.max(xMax + yMax, 0);

  const numLines = 20; // 10% each, with 50% buffer on each side
  const values = Array.from(Array(numLines + 1).keys()).map(
    (i) => minSum + (maxSum - minSum) * ((i - 5) / 10)
  );

  const lineSeries: any =
    xAxis?.label === "Teleop" && yAxis?.label === "Auto + Endgame"
      ? values.map((value) => ({
          type: "line",
          name: value.toString(),
          data: [
            [value - 2 * yMax, 2 * yMax],
            [2 * xMax, value - 2 * xMax],
          ],
          enableMouseTracking: false,
          color: "rgba(0, 0, 0, 0.15)",
        }))
      : [];

  const showGrid = lineSeries.length === 0;

  const points: ChartPoint[] = scatterData.map((datum) => ({
    ...datum,
    labelInt: datum.x > xCutoff || datum.y > yCutoff || datum.z > zCutoff ? 1 : 0,
  }));

  // Sheet indexes load for every team on the chart, after the chart is drawn; images are
  // cropped only for the teams drawn as icons.
  const teamsKey = points.map((p) => p.team).join(",");
  const teams = useMemo(() => (teamsKey ? teamsKey.split(",").map(Number) : []), [teamsKey]);
  const getIcon = useTeamIcons(teams, year, showIcons);

  const chartRef = useRef<HighchartsReact.RefObject>(null);
  const stateRef = useRef({ points, showIcons, limit, phone, constantZ, getIcon });
  stateRef.current = { points, showIcons, limit, phone, constantZ, getIcon };

  // Recount the standouts over the teams in view (after a zoom, a reset or the icon
  // images arriving) and redraw the team series in place, keeping the zoom.
  const lastView = useRef("");
  const applyStandouts = useCallback((chart: Highcharts.Chart | undefined, onlyIfMoved = false) => {
    if (!chart || !chart.xAxis?.[0] || !chart.yAxis?.[0]) return;
    const s = stateRef.current;
    const xa = chart.xAxis[0];
    const ya = chart.yAxis[0];
    const view: View = {
      xMin: xa.min ?? -Infinity,
      xMax: xa.max ?? Infinity,
      yMin: ya.min ?? -Infinity,
      yMax: ya.max ?? Infinity,
    };
    // Redrawing the series sets the extremes again: recount only when the view moved.
    const key = `${view.xMin},${view.xMax},${view.yMin},${view.yMax}`;
    if (onlyIfMoved && key === lastView.current) return;
    lastView.current = key;
    const built = buildSeriesData(s.points, view, s);
    (chart.get("dots") as Highcharts.Series | undefined)?.setData(built.dots, false, false, false);
    (chart.get("tiles") as Highcharts.Series | undefined)?.setData(built.tiles, false, false, false);
    (chart.get("icons") as Highcharts.Series | undefined)?.setData(built.icons, false, false, false);
    chart.redraw(false);
  }, []);

  const pointsKey = points.map((p) => `${p.team}:${p.x}:${p.y}:${p.z}`).join(",");

  const options: Highcharts.Options = useMemo(() => {
    const s = stateRef.current;
    const initial = buildSeriesData(s.points, null, s);
    const xLabel = xAxis.label;
    const yLabel = yAxis.label;
    const zLabel = zAxis.label;
    const valueRows = (p: any) =>
      (xLabel !== "Constant" ? `<tr><th>${xLabel}:</th><td>${p.x}</td></tr>` : "") +
      (yLabel !== "Constant" ? `<tr><th>${yLabel}:</th><td>${p.y}</td></tr>` : "") +
      (zLabel !== "Constant" ? `<tr><th>${zLabel}:</th><td>${p.z}</td></tr>` : "");

    return {
      title: {
        text: "",
      },
      legend: {
        enabled: false,
      },
      xAxis: {
        title: {
          text: xLabel,
        },
        min: xMin - 0.01 * (xMax - xMin),
        max: xMax + 0.05 * (xMax - xMin),
        events: {
          afterSetExtremes: function (this: Highcharts.Axis) {
            const chart = this.chart;
            setTimeout(() => applyStandouts(chart, true), 0);
          },
        },
      },
      yAxis: {
        title: {
          text: yLabel,
        },
        min: yMin - 0.01 * (yMax - yMin),
        max: yMax + 0.05 * (yMax - yMin),
        gridLineWidth: showGrid ? 1 : 0,
      },
      tooltip: {
        useHTML: true,
        followPointer: true,
        formatter: function (this: any) {
          const p = this.point.options;
          if (this.series.options.id === "icons") {
            const icon = p.icon
              ? `<img src="${p.icon}" width="20" height="20" style="display:inline-block;vertical-align:middle;margin-right:6px;border-radius:3px;${
                  p.white ? `background:${DARK_TILE};` : ""
                }"/>`
              : `<span style="display:inline-block;vertical-align:middle;width:20px;height:20px;margin-right:6px;border-radius:3px;background:${PLACEHOLDER_TILE}"></span>`;
            return (
              `<table><tr><th colspan="2"><h3>${icon}${p.num} ${escapeHtml(p.name ?? "")}</h3></th></tr>` +
              valueRows(p) +
              "</table>"
            );
          }
          return `<table><tr><th colspan="2"><h3>${p.num}</h3></th></tr>${valueRows(p)}</table>`;
        },
      },
      chart: {
        reflow: true,
        // responsive width
        width: 0.9 * width,
        // 16:9 on a computer; square on a phone, so icons can be told apart.
        height: phone ? "100%" : (9 / 16) * 100 + "%",
        backgroundColor: "transparent",
        plotBorderWidth: 1,
        zooming: {
          type: "xy",
          resetButton: {
            position: {
              align: "right",
              verticalAlign: "top",
              x: -10,
              y: 10,
            },
          },
        },
      },
      plotOptions: {
        series: {
          // Pointing at a team leaves the other teams as they are.
          states: { inactive: { opacity: 1 } },
          dataLabels: {
            enabled: true,
            allowOverlap: true, // arrangeLabels settles the overlaps
            format: "{point.num}",
            filter: {
              property: "labelInt",
              operator: ">",
              value: 0,
            },
            y: -15,
            borderWidth: 1,
            style: {
              fontSize: "10px",
              color: "black",
              textOutline: "none",
            },
          },
        },
        bubble: {
          minSize: constantZ ? 10 : 1,
          maxSize: constantZ ? 10 : 15,
        },
        line: {
          lineWidth: 1,
          color: "#f87171",
          dataLabels: {
            enabled: false,
          },
        },
      },
      series: [
        {
          type: "bubble",
          id: "dots",
          data: initial.dots,
          turboThreshold: 0,
        },
        {
          type: "scatter",
          id: "tiles",
          data: initial.tiles,
          enableMouseTracking: false,
          dataLabels: { enabled: false },
          marker: { states: { hover: { enabled: false } } },
        },
        {
          type: "scatter",
          id: "icons",
          data: initial.icons,
          turboThreshold: 0,
          stickyTracking: false,
          marker: { states: { hover: { enabled: false } } },
          states: { hover: { halo: { size: 0 } }, inactive: { opacity: 1 } },
          point: {
            events: {
              mouseOver: function (this: any) {
                scaleIcon(this, true);
              },
              mouseOut: function (this: any) {
                scaleIcon(this, false);
              },
            },
          },
        },
        ...lineSeries,
      ] as any,
      credits: {
        enabled: false,
      },
      accessibility: {
        enabled: false,
      },
    };
    // Rebuilt when the teams, axes, size or setting change; icon images arriving and
    // zooming redraw in place (applyStandouts) so the zoom is kept.
  }, [pointsKey, columns, width, phone, showIcons, showGrid, applyStandouts]); // eslint-disable-line react-hooks/exhaustive-deps

  // Icon images arrived (or the options were rebuilt): redraw the icons in place.
  useEffect(() => {
    applyStandouts(chartRef.current?.chart);
  }, [getIcon, options, applyStandouts]);

  return (
    <div className="w-full">
      <div className="w-full flex flex-wrap items-end justify-center">
        {Object.keys(defaultFilters).length > 0 && (
          <div className="flex items-center justify-center mr-4">
            <FilterBar
              defaultFilters={defaultFilters}
              filters={actualFilters}
              setFilters={setFilters}
            />
          </div>
        )}
        <div className="flex items-center justify-center">
          <ColumnBar
            year={year}
            currColumnOptions={columnOptions}
            columns={columns}
            setColumns={setColumns}
          />
        </div>
      </div>
      {numRemoved > 0 && (
        <div className="w-full text-center text-sm">
          <strong>Note</strong>: {numRemoved} teams have not played yet.
          <div className="ml-2 inline-block">
            <button
              className="text-blue-500 hover:text-blue-700"
              onClick={() => setShowZero(!showZero)}
            >
              {showZero ? "Hide" : "Show"} teams with no matches
            </button>
          </div>
        </div>
      )}
      <div className="w-full flex justify-center">
        <HighchartsReact highcharts={Highcharts} options={options} callback={arrangeAfterEachDrawing} ref={chartRef} />
      </div>
      <div className="w-full flex justify-center mt-2 mb-4">
        <label className="min-h-[44px] px-3 flex items-center gap-2 text-sm cursor-pointer select-none">
          <input
            type="checkbox"
            className="w-[18px] h-[18px] m-0 accent-blue-500"
            checked={showIcons}
            onChange={(e) => setShowIcons(e.target.checked)}
          />
          Show team icons
        </label>
      </div>
      <CaHalfNote district={actualFilters["district"]} year={year} />
    </div>
  );
};

export default BubbleChart;

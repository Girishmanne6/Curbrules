import maplibregl, { Map as MLMap } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef } from "react";
import type { CurbFeatureCollection } from "../types";

const HAYES_VALLEY_CENTER: [number, number] = [-122.4247, 37.7762];

const OSM_STYLE = {
  version: 8 as const,
  sources: {
    osm: {
      type: "raster" as const,
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors",
    },
  },
  layers: [
    { id: "osm", type: "raster" as const, source: "osm" },
    {
      id: "dim",
      type: "background" as const,
      paint: { "background-color": "#0b1220", "background-opacity": 0.35 },
    },
  ],
};

interface Props {
  curbs: CurbFeatureCollection | null;
  selectedId: string | null;
  dimmedIds: Set<string> | null; // find-parking mode: dim everything not in the legal set
  onSelect: (id: string) => void;
}

export default function MapView({ curbs, selectedId, dimmedIds, onSelect }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MLMap | null>(null);
  const loadedRef = useRef(false);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  useEffect(() => {
    if (!containerRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: OSM_STYLE,
      center: HAYES_VALLEY_CENTER,
      zoom: 16.2,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");

    map.on("load", () => {
      map.addSource("curbs", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
        promoteId: "id",
      });
      map.addLayer({
        id: "curbs-halo",
        type: "line",
        source: "curbs",
        paint: {
          "line-color": "#ffffff",
          "line-width": 10,
          "line-opacity": [
            "case",
            ["boolean", ["feature-state", "selected"], false],
            0.9,
            ["boolean", ["feature-state", "hover"], false],
            0.35,
            0,
          ],
        },
        layout: { "line-cap": "round" },
      });
      map.addLayer({
        id: "curbs-line",
        type: "line",
        source: "curbs",
        paint: {
          "line-color": [
            "match",
            ["get", "status"],
            "LEGAL", "#2ecc71",
            "ILLEGAL", "#e74c3c",
            "CAUTION", "#f5a623",
            "#8e9aab",
          ],
          "line-width": 5.5,
          "line-opacity": [
            "case",
            ["boolean", ["feature-state", "dim"], false],
            0.12,
            1,
          ],
        },
        layout: { "line-cap": "round" },
      });

      let hoveredId: string | null = null;
      map.on("mousemove", "curbs-line", (e) => {
        map.getCanvas().style.cursor = "pointer";
        const id = e.features?.[0]?.id as string | undefined;
        if (hoveredId && hoveredId !== id) {
          map.setFeatureState({ source: "curbs", id: hoveredId }, { hover: false });
        }
        if (id) {
          hoveredId = id;
          map.setFeatureState({ source: "curbs", id }, { hover: true });
        }
      });
      map.on("mouseleave", "curbs-line", () => {
        map.getCanvas().style.cursor = "";
        if (hoveredId) {
          map.setFeatureState({ source: "curbs", id: hoveredId }, { hover: false });
          hoveredId = null;
        }
      });
      map.on("click", "curbs-line", (e) => {
        const id = e.features?.[0]?.id as string | undefined;
        if (id) onSelectRef.current(id);
      });

      loadedRef.current = true;
      if (curbsRef.current) {
        (map.getSource("curbs") as maplibregl.GeoJSONSource).setData(curbsRef.current as never);
      }
    });

    mapRef.current = map;
    return () => {
      loadedRef.current = false;
      map.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const curbsRef = useRef<CurbFeatureCollection | null>(null);
  useEffect(() => {
    curbsRef.current = curbs;
    const map = mapRef.current;
    if (map && loadedRef.current && curbs) {
      (map.getSource("curbs") as maplibregl.GeoJSONSource).setData(curbs as never);
    }
  }, [curbs]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !curbs) return;
    for (const feature of curbs.features) {
      map.setFeatureState(
        { source: "curbs", id: feature.id },
        { dim: dimmedIds != null && dimmedIds.has(feature.id) },
      );
    }
  }, [dimmedIds, curbs]);

  const prevSelected = useRef<string | null>(null);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (prevSelected.current) {
      map.setFeatureState({ source: "curbs", id: prevSelected.current }, { selected: false });
    }
    if (selectedId) {
      map.setFeatureState({ source: "curbs", id: selectedId }, { selected: true });
      const feature = curbs?.features.find((f) => f.id === selectedId);
      if (feature) {
        const [a, b] = [feature.geometry.coordinates[0], feature.geometry.coordinates.at(-1)!];
        map.easeTo({
          center: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2],
          zoom: Math.max(map.getZoom(), 16.5),
          duration: 500,
        });
      }
    }
    prevSelected.current = selectedId;
  }, [selectedId, curbs]);

  return <div ref={containerRef} className="map-container" />;
}

import type { StyleSpecification } from 'maplibre-gl';

export const MAP_STYLE: StyleSpecification = {
  version: 8,
  projection: { type: 'globe' },
  sources: {
    basemap: {
      type: 'raster',
      tiles: [
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
      ],
      tileSize: 256,
      attribution:
        'Tiles &copy; <a href="https://www.esri.com" target="_blank" rel="noopener">Esri</a>, USGS, NOAA',
    },
  },
  layers: [
    {
      id: 'ocean-background',
      type: 'background',
      paint: {
        'background-color': '#07111f',
      },
    },
    {
      id: 'basemap',
      type: 'raster',
      source: 'basemap',
      paint: {
        'raster-saturation': -0.6,
        'raster-contrast': 0.25,
        'raster-brightness-min': 0,
        'raster-brightness-max': 0.32,
      },
    },
  ],
};

export const MAP_TRAIL = {
  coldRgb: [47, 111, 214],
  hotRgb: [229, 72, 77],
  width: 4,
  nodeRadius: 4,
  sampleCount: 15,
} as const;

export const MAP_WORLD_TILE_SIZE = 512;

export const MAP_INITIAL_VIEW = {
  center: [0, 20] as [number, number],
  zoom: 1.25,
};

export const MAP_FOCUS = {
  paddingPx: 48,
  durationMs: 1200,
  maxZoom: 8,
  singlePointZoom: 6,
} as const;

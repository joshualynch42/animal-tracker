import type { StyleSpecification } from 'maplibre-gl';

const graticuleFeatures = [
  ...[-120, -90, -60, -30, 0, 30, 60, 90, 120, 150].map((longitude) => ({
    type: 'Feature' as const,
    properties: {},
    geometry: {
      type: 'LineString' as const,
      coordinates: [
        [longitude, -75],
        [longitude, 75],
      ],
    },
  })),
  ...[-60, -30, 0, 30, 60].map((latitude) => ({
    type: 'Feature' as const,
    properties: {},
    geometry: {
      type: 'LineString' as const,
      coordinates: [
        [-180, latitude],
        [180, latitude],
      ],
    },
  })),
];

export const MAP_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    ocean: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>',
    },
    graticule: {
      type: 'geojson',
      data: {
        type: 'FeatureCollection',
        features: graticuleFeatures,
      },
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
      id: 'map-graticule',
      type: 'line',
      source: 'graticule',
      paint: {
        'line-color': '#23405a',
        'line-width': 0.6,
        'line-opacity': 0.55,
      },
    },
    {
      id: 'ocean',
      type: 'raster',
      source: 'ocean',
      paint: {
        'raster-saturation': -0.55,
        'raster-contrast': -0.15,
        'raster-brightness-min': 0.04,
        'raster-brightness-max': 0.22,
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

import * as maplibregl from 'maplibre-gl';
import { installMapLibreWorker } from './maplibre-worker';

// Built into a file of its own (see rollup.config.js), which the map imports the first time it is
// shown. It shares no code with the card, so a page that still runs the previous card after an
// update can load the new file.
installMapLibreWorker(maplibregl);

export * from 'maplibre-gl';

import L from 'leaflet';
import { renderToStaticMarkup } from 'react-dom/server';
import { PinMascot } from './Art';

const ASPECT = 280 / 264;

/**
 * Leaflet marker for a place: always the mascot standing on its spot.
 * The selected place is drawn larger so it stands out from the others.
 */
export function placePinIcon(active: boolean) {
  const w = active ? 62 : 44;
  const h = Math.round(w * ASPECT);
  const html = renderToStaticMarkup(<PinMascot waving={false} className="block h-full w-full" />);
  return L.divIcon({
    className: '',
    iconSize: [w, h],
    // The mascot's pin tip sits at (0.44, 0.857) of its box.
    iconAnchor: [Math.round(w * 0.44), Math.round(h * 0.857)],
    html: `<div style="width:${w}px;height:${h}px;filter:drop-shadow(0 3px 0 rgba(0,0,0,.22))">${html}</div>`,
  });
}

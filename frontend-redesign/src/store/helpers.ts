import { USE_API } from '../lib/http';
import type { MapData, Place, State, User } from './types';

export const fmtCoords = (lat: number, lng: number, digits = 4) =>
  `${Math.abs(lat).toFixed(digits)}° ${lat >= 0 ? 'N' : 'S'}, ${Math.abs(lng).toFixed(digits)}° ${lng >= 0 ? 'E' : 'W'}`;

export const sessionUser = (s: State): User | null => s.users.find((u) => u.id === s.sessionUserId) ?? null;

/** Moderators and admins may review reports and remove places. */
export const canModerate = (user: User | null | undefined): boolean => user?.role === 'moderator' || user?.role === 'admin';

/** Public maps are visible to everyone. Private maps only to the owner and people it is shared with. */
export function canView(map: MapData, user: User | null): boolean {
  if (map.visibility === 'public') return true;
  if (!user) return false;
  return map.ownerId === user.id || map.sharedWith.includes(user.email.toLowerCase());
}

export function findMap(s: State, id: string | undefined): MapData | undefined {
  const m = s.maps.find((x) => x.id === id);
  // In API mode the server already decided who may see a map, and it hides who a map is shared with.
  return m && (USE_API || canView(m, sessionUser(s))) ? m : undefined;
}

export const placeCountOf = (m: MapData) => m.placeCount ?? m.places.length;

export const ownerName = (s: State, m: MapData) => s.users.find((u) => u.id === m.ownerId)?.name ?? 'Unknown';

export function contributorCount(s: State, m: MapData) {
  if (m.contributorCount !== undefined && !m.loaded) return m.contributorCount;
  const owner = s.users.find((u) => u.id === m.ownerId)?.username;
  return new Set([...(owner ? [owner] : []), ...m.places.map((p) => p.addedBy)]).size;
}

export type MapCard = {
  id: string;
  title: string;
  blurb: string;
  category: string;
  places: number;
  contributors: number;
  updated: string;
  lat: number;
  lng: number;
  /** Places, used to draw the map tile. */
  pins: { lat: number; lng: number; name: string }[];
};

export function toCard(s: State, m: MapData): MapCard {
  // A map from the server list has only a few preview pins until its places are loaded.
  const pins = m.loaded || !m.pinsPreview ? m.places.map((p) => ({ lat: p.lat, lng: p.lng, name: p.name })) : m.pinsPreview;
  const n = Math.max(pins.length, 1);
  return {
    id: m.id,
    title: m.title,
    blurb: m.description,
    category: m.category,
    places: placeCountOf(m),
    contributors: contributorCount(s, m),
    updated: m.updated,
    lat: pins.reduce((a, p) => a + p.lat, 0) / n,
    lng: pins.reduce((a, p) => a + p.lng, 0) / n,
    pins,
  };
}

export const publicMaps = (s: State) => s.maps.filter((m) => m.visibility === 'public');

const distanceKm = (aLat: number, aLng: number, bLat: number, bLng: number) => {
  const r = (d: number) => (d * Math.PI) / 180;
  const h = Math.sin(r(bLat - aLat) / 2) ** 2 + Math.cos(r(aLat)) * Math.cos(r(bLat)) * Math.sin(r(bLng - aLng) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
};

/**
 * Nearby or similarly named places. Stands in for the PostGIS proximity + pgvector
 * similarity check in the real backend.
 */
export function findPossibleDuplicates(places: Place[], lat: number, lng: number, text: string) {
  const words = new Set(text.toLowerCase().split(/\W+/).filter((w) => w.length > 3));
  return places
    .map((place) => {
      const km = distanceKm(lat, lng, place.lat, place.lng);
      const shared = place.name.toLowerCase().split(/\W+/).filter((w) => words.has(w)).length;
      return { place, distanceKm: km, shared };
    })
    .filter((m) => m.distanceKm < 0.5 || (m.distanceKm < 5 && m.shared > 0))
    .sort((a, b) => a.distanceKm - b.distanceKm);
}

/** The tags public maps allow (a fixed list keeps them tidy). Private maps can add their own. */
export const PUBLIC_TAGS = [
  'Heritage', 'Place of worship', 'Park', 'Campus', 'Street food', 'Cafe', 'Market', 'Viewpoint',
  'Trail', 'Water body', 'Sports', 'Museum', 'Library', 'Study spot', 'Quiet spot', 'Photo spot',
  'Landmark', 'Community spot',
];

/** Keyword rules standing in for the Gemini tag suggestions: the tags that match what was typed. */
export function suggestTags(text: string): string[] {
  const t = text.toLowerCase();
  const rules: [RegExp, string][] = [
    [/fort|qila|quila|palace|mahal|haveli|ruin|heritage|monument|old /, 'Heritage'],
    [/gurdwara|gurudwara|mandir|temple|masjid|mosque|church/, 'Place of worship'],
    [/garden|park|sanctuary|bagh|forest|trees?|green|nature|natural/, 'Park'],
    [/campus|university|college|institute|school|hostel|lab|workshop|department/, 'Campus'],
    [/food|stall|chai|dhaba|snack|juice|restaurant|canteen|mess/, 'Street food'],
    [/cafe|coffee|bakery/, 'Cafe'],
    [/market|bazaar|shop|mall/, 'Market'],
    [/view|sunset|sunrise|rooftop|terrace/, 'Viewpoint'],
    [/trail|path|shortcut|walk|track/, 'Trail'],
    [/lake|pond|river|canal|water|fountain|nahar|sarovar/, 'Water body'],
    [/ground|stadium|court|gym|sports|field|swimming/, 'Sports'],
    [/museum|gallery|exhibit/, 'Museum'],
    [/library|reading/, 'Library'],
    [/study|quiet|calm|peace|silent|bench/, 'Study spot'],
    [/quiet|calm|peace|silent|serene|winter/, 'Quiet spot'],
    [/photo|selfie|picturesque|scenic|beautiful|beauty|nature/, 'Photo spot'],
  ];
  const found = rules.filter(([re]) => re.test(t)).map(([, tag]) => tag);
  return found.length ? found : ['Landmark', 'Community spot'];
}

const STOP_WORDS = new Set([
  'this', 'that', 'with', 'from', 'there', 'here', 'very', 'quite', 'near', 'behind', 'side', 'back', 'front', 'where', 'which',
  'have', 'been', 'what', 'when', 'good', 'nice', 'place', 'places', 'also', 'into', 'over', 'under', 'about', 'around', 'just',
  'their', 'they', 'them', 'your', 'some', 'many', 'much', 'more', 'most', 'like', 'sit', 'can', 'and', 'the', 'for', 'are', 'was',
]);

/** Meaningful words from the name and description, as tag options (so a tag can say what the person wrote). */
export function wordTags(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of text.toLowerCase().split(/[^a-z]+/)) {
    if (raw.length < 4 || raw.length > 20 || STOP_WORDS.has(raw) || seen.has(raw)) continue;
    seen.add(raw);
    out.push(raw.charAt(0).toUpperCase() + raw.slice(1));
    if (out.length === 6) break;
  }
  return out;
}

/** Public maps: tags that match the text first, then the words the person wrote, then the rest of the fixed list. */
export function publicTagChoices(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  const add = (tags: string[]) => tags.forEach((t) => { if (!seen.has(t.toLowerCase())) { seen.add(t.toLowerCase()); out.push(t); } });
  const matched = suggestTags(text);
  const generic = matched.length === 2 && matched[0] === 'Landmark' && matched[1] === 'Community spot';
  if (!generic) add(matched);
  add(wordTags(text));
  add(generic ? matched : []);
  add(PUBLIC_TAGS);
  return out;
}

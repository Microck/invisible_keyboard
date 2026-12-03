import { readFile } from 'node:fs/promises';

// These two extractors must match the v3 capture's conversion rate. The
// hardware sweep subsequently changed the default BMI270 rate to 200 Hz.
export async function frozenProfile(name) {
  const profile = JSON.parse(await readFile(new URL(`../twin/profiles/${name}.json`, import.meta.url)));
  if (name === 'bmi270') return { ...profile, odrHz: 400, bandwidthHz: 100 };
  return profile;
}

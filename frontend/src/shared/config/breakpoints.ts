export const BREAKPOINTS = {
  mobileSm: 360,
  mobileMd: 390,
  mobileLg: 430,
  tablet: 768,
  laptop: 1024,
  desktop: 1280,
  wide: 1440,
  ultrawide: 1920,
} as const;

export type BreakpointName = keyof typeof BREAKPOINTS;


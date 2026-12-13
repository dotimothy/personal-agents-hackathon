// A fractional stop index keeps the explorer on the same edge on both map layouts.
export function planWalk(from: number, stop: number, count: number, started: number) {
  const forward = ((stop - from) % count + count) % count;
  const distance = forward > count / 2 ? forward - count : forward;
  return { from, to: from + distance, started, duration: Math.abs(distance) * 520 };
}

export function routePosition(landmarks: number[][], progress: number, mobile: boolean) {
  const count = landmarks.length;
  const index = ((progress % count) + count) % count;
  const a = landmarks[Math.floor(index)];
  const b = landmarks[(Math.floor(index) + 1) % count];
  const t = index % 1;
  const x = mobile ? 2 : 0;
  return [a[x] + (b[x] - a[x]) * t, a[x + 1] + (b[x + 1] - a[x + 1]) * t] as const;
}

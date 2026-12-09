/** Keep in-flight media requests distinct from intentional pause/seek changes. */
export function createPreviewMediaController(onError: (message: string) => void) {
  type State = { element: HTMLMediaElement; wanted: boolean; pending: boolean; blocked: boolean };
  const tracks = new Map<string, State>();
  function stop() {
    for (const state of tracks.values()) { state.wanted = false; state.element.pause(); }
    tracks.clear();
  }
  function sync(track: string, element: HTMLMediaElement | null, wantedTime: number, active: boolean, volume: number, loop = false) {
    let state = tracks.get(track);
    if (state && state.element !== element) {
      state.wanted = false; state.element.pause(); tracks.delete(track); state = undefined;
    }
    if (!element) return;
    if (!state) { state = { element, wanted: false, pending: false, blocked: false }; tracks.set(track, state); }
    const current = state;
    element.volume = Math.max(0, Math.min(1, volume));
    if (loop && Number.isFinite(element.duration) && element.duration > 0) wantedTime %= element.duration;
    if (Number.isFinite(element.duration) && wantedTime >= element.duration) active = false;
    current.wanted = active;
    if (!active) { current.blocked = false; element.pause(); }
    // Repeated seeking while play() is pending can abort that very request.
    if (!current.pending && element.readyState > 0 && Math.abs(element.currentTime - Math.max(0, wantedTime)) > .2) element.currentTime = Math.max(0, wantedTime);
    if (!active || !element.paused || current.pending || current.blocked) return;
    current.pending = true;
    void element.play().then(() => {
      const latest = tracks.get(track);
      if (!current.wanted && (!latest || latest.element !== element || !latest.wanted)) element.pause();
    }).catch((error: unknown) => {
      const name = error && typeof error === "object" && "name" in error ? error.name : "";
      if (!current.wanted || tracks.get(track) !== current || name === "AbortError") return;
      current.blocked = true;
      onError(name === "NotAllowedError" ? "Your browser blocked preview audio. Press Play draft to retry." : "Preview media could not play. Check the source file and try again.");
    }).finally(() => { current.pending = false; });
  }
  return { sync, stop };
}

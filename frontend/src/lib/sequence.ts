/** Move one occurrence to a final zero-based position, retaining every node. */
export function moveClip<T extends { id: string }>(clips: T[], id: string, position: number): T[] {
  const from = clips.findIndex(clip => clip.id === id);
  if (from < 0 || !Number.isInteger(position) || position < 0 || position >= clips.length || from === position) {
    return clips;
  }
  // Copy references, not media or node data. React receives a new ordered array.
  const reordered = clips.slice();
  const [clip] = reordered.splice(from, 1);
  reordered.splice(position, 0, clip);
  return reordered;
}

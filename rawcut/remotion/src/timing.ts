import {Easing, interpolate} from 'remotion';

export type Progress = {visible: boolean; tIn: number; tOut: number};

const ease = Easing.bezier(0.2, 0.8, 0.2, 1);

/** Entrance/exit progress from the frame alone (deterministic). Entrance length = 10 frames at 30 fps. */
export const progress = (frame: number, inF: number, outF: number, enter: string, exit: string, fps: number): Progress => {
  // ramps shrink for short spans so an element is fully visible for at least a third of its time on screen
  const L = Math.max(1, Math.min(Math.round((10 * fps) / 30), Math.floor((outF - inF) / 3)));
  const visible = frame >= inF && frame < outF;
  const tIn = enter === 'none' ? (frame >= inF ? 1 : 0)
    : interpolate(frame, [inF, inF + L], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease});
  const tOut = exit === 'none' ? 0
    : interpolate(frame, [outF - L, outF], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease});
  return {visible, tIn, tOut};
};

/** Local 0..1 ramp over `len` frames starting at `start` (eased). */
export const ramp = (frame: number, start: number, len: number): number =>
  interpolate(frame, [start, start + Math.max(1, len)], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease});

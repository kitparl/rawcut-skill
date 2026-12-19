export type Box = {x: number; y: number; w: number; h: number};

export type ElementProps = {
  id: string;
  type: string;
  props: Record<string, unknown>;
  box: Box;
  inF: number;
  outF: number;
  enter: string;
  exit: string;
  state?: 'neutral' | 'problem' | 'solution';
  illustrative?: boolean;
  background?: boolean;
};

export type Scene = {
  id: string;
  from: number;
  to: number;
  title?: string;
  headingY?: number;
  heroUntil?: number;
  labelY?: number;
  transition?: 'cut' | 'push' | 'pull' | 'slide';
  state: 'neutral' | 'problem' | 'solution';
  elements: ElementProps[];
};

export type CaptionCue = {
  inF: number;
  outF: number;
  words: {text: string; inF: number; outF: number; em?: boolean}[];
};

export type ExplainerProps = {
  theme: string;
  typePack?: string;
  series?: {name?: string; handle?: string; episode?: number | null; progress?: boolean} | null;
  fps: number;
  width: number;
  height: number;
  durationInFrames: number;
  scenes: Scene[];
  captions: CaptionCue[];
  captionBand?: Box | null;
  illustrative_labels?: string[];
};

import {contrastInk} from '../themes';
import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {Box, CaptionCue} from '../types';
import {stack, type Theme} from '../themes';
import {ramp} from '../timing';

type Word = CaptionCue['words'][number];

/**
 * Word-synced captions, animated per the type pack:
 *   pop    (bold-viral)    groups of ≤3 words, each word pops in (0.6 → 1.08 → 1)
 *   pill   (clean-creator) full cue, the spoken word sits on an accent pill
 *   fadeup (editorial)     full cue, each word fades up as it is spoken
 *   slam   (hype)          one word at a time, slams in (1.4 → 1) with a 2-frame jitter
 * Keyword words (`em`) get the pack's highlight. Every in-ramp is ≤ 4 frames at 30 fps.
 */
export const Captions: React.FC<{theme: Theme; band?: Box | null; cues: CaptionCue[]}> = ({theme, band, cues}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  if (!band) return null;
  const cue = cues.find((c) => frame >= c.inF && frame < c.outF);
  if (!cue) return null;
  const pack = theme.pack;
  const unit = width / 1000;
  const r = Math.max(1, Math.round((4 * fps) / 30));
  const words = cue.words;
  const cur = words.reduce((a, w, i) => (frame >= w.inF ? i : a), -1);

  let shown: number[];
  let fit: number[];   // words the font size is fitted to (stable while a pop group builds)
  if (pack.caption === 'slam') shown = fit = cur >= 0 ? [cur] : [];
  else if (pack.caption === 'pop') {
    const g = Math.floor(Math.max(cur, 0) / 3) * 3;
    fit = words.slice(g, g + 3).map((_, i) => g + i);
    // only words already spoken: the group re-centres as it builds (unspoken words would hold space on the right)
    shown = fit.filter((i) => frame >= words[i].inF);
  } else shown = fit = words.map((_, i) => i);
  if (!shown.length) return null;

  const bandW = band.w * width;
  const big = pack.caption === 'pop' || pack.caption === 'slam';
  let size = Math.min(width * 0.058 * pack.sizeMul * (big ? 1.55 : 1),
    band.h * height / (big ? 1.2 : 2.55));
  if (big) {
    const chars = fit.map((i) => words[i].text).join(' ').length;
    size = Math.min(size, (bandW * 0.94) / (Math.max(1, chars) * pack.charW));
  }
  const onPill = contrastInk(theme.accent);

  const renderWord = (w: Word, i: number) => {
    const spoken = frame >= w.inF;
    const p = ramp(frame, w.inF, r);
    const isCur = i === cur;
    const s: React.CSSProperties = {display: 'inline-block', color: theme.fg, transformOrigin: '50% 60%'};
    let transform = '';
    if (pack.caption === 'pop') {
      const settle = ramp(frame, w.inF + r, Math.max(1, Math.round((3 * fps) / 30)));
      s.opacity = spoken ? 1 : 0;
      transform = `scale(${p < 1 ? 0.6 + 0.48 * p : 1.08 - 0.08 * settle})`;
    } else if (pack.caption === 'slam') {
      const j = frame - w.inF < Math.max(1, Math.round((2 * fps) / 30)) ? (i % 2 ? 1 : -1) * 3 * unit : 0;
      transform = `translateX(${j}px) scale(${1.4 - 0.4 * p})`;
    } else if (pack.caption === 'fadeup') {
      s.opacity = spoken ? p : 0;
      transform = `translateY(${12 * unit * (1 - p)}px)`;
    } else {   // pill
      s.opacity = spoken ? 1 : 0.45;
      s.color = spoken ? theme.fg : theme.muted;
      s.padding = '0.04em 0.28em';
      s.margin = '0 -0.12em';
      s.borderRadius = 999;
      if (isCur) {
        s.backgroundColor = theme.accent;
        s.color = onPill;
        s.textShadow = 'none';
        transform = `scale(${0.85 + 0.15 * p})`;
      }
    }
    if (w.em && spoken) {
      if (pack.keyword === 'box') {
        Object.assign(s, {backgroundColor: '#FFE14D', color: '#000', padding: '0.02em 0.22em', borderRadius: '0.12em',
          textShadow: 'none'});
        transform += ' rotate(-2deg)';
      } else if (pack.keyword === 'color' && !isCur) s.color = theme.accent;
      else if (pack.keyword === 'serif') {
        Object.assign(s, {fontFamily: `'${pack.fonts.serif}', '${pack.fonts.devanagari}', serif`, fontStyle: 'italic',
          fontWeight: 400, fontSize: '1.12em', color: theme.accent});
      } else if (pack.keyword === 'fill') {
        Object.assign(s, {color: theme.problem, WebkitTextStroke: `${2 * unit}px #000`, paintOrder: 'stroke fill'});
      }
    }
    s.transform = transform || undefined;
    return <span key={i} style={s}>{w.text}</span>;
  };

  return (
    <div style={{position: 'absolute', left: band.x * width, top: band.y * height, width: bandW,
      height: band.h * height, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center'}}>
      <div style={{fontFamily: stack(theme, 'caption'), fontWeight: pack.caption === 'slam' ? 400 : pack.caption === 'fadeup' ? 600 : 800,
        fontSize: size, lineHeight: 1.18, letterSpacing: `${pack.tracking}em`,
        textTransform: pack.uppercase ? 'uppercase' : 'none', whiteSpace: big ? 'nowrap' : 'normal',
        textShadow: '0 2px 12px rgba(0,0,0,0.85)'}}>
        {shown.flatMap((i, k) => (k ? [' ', renderWord(words[i], i)] : [renderWord(words[i], i)]))}
      </div>
    </div>
  );
};

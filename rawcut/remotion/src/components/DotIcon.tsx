import React, {useId} from 'react';
import ICONS from '../icons/icons.json';
import type {Theme} from '../themes';

const BODY = ICONS as Record<string, string>;

/** Icon glyph. mono-dot: the stroke is filled with a dot-matrix pattern; neon-hud: glowing line icon. */
export const IconGlyph: React.FC<{name: string; size: number; color: string; theme: Theme}> = ({name, size, color, theme}) => {
  const uid = useId().replace(/:/g, '');
  const body = BODY[name] ?? BODY.plug;
  if (theme.name === 'mono-dot') {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" style={{overflow: 'visible'}}>
        <defs>
          <pattern id={`p${uid}`} width="0.85" height="0.85" patternUnits="userSpaceOnUse">
            <circle cx="0.425" cy="0.425" r="0.3" fill={color} />
          </pattern>
          <mask id={`m${uid}`}>
            <g fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"
              dangerouslySetInnerHTML={{__html: body}} />
          </mask>
        </defs>
        <g fill="none" stroke={color} strokeOpacity="0.14" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
          dangerouslySetInnerHTML={{__html: body}} />
        <rect x="-2" y="-2" width="28" height="28" fill={`url(#p${uid})`} mask={`url(#m${uid})`} />
      </svg>
    );
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" style={{overflow: 'visible',
      filter: theme.glow > 0 ? `drop-shadow(0 0 ${size * 0.06 * theme.glow}px ${color})` : 'none'}}>
      <g fill="none" stroke={color} strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"
        dangerouslySetInnerHTML={{__html: body}} />
    </svg>
  );
};

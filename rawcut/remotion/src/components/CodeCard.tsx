import React from 'react';
import type {ElementComponent} from './contract';
import {stack} from '../themes';
import {Dots, Mono, Panel, stagger} from './ui';

const KW: Record<string, string[]> = {
  sql: ['select', 'update', 'set', 'where', 'and', 'or', 'from', 'insert', 'into', 'values', 'delete', 'begin',
    'commit', 'rollback', 'for', 'join', 'on', 'returning', 'limit', 'order', 'by', 'not', 'null', 'as'],
  js: ['const', 'let', 'var', 'function', 'return', 'if', 'else', 'await', 'async', 'new', 'for', 'while', 'import',
    'from', 'export', 'true', 'false', 'null', 'try', 'catch', 'throw'],
  py: ['def', 'return', 'if', 'elif', 'else', 'for', 'while', 'in', 'import', 'from', 'as', 'with', 'try', 'except',
    'raise', 'class', 'None', 'True', 'False', 'and', 'or', 'not', 'await', 'async'],
  text: [],
};

type Tok = {t: string; k: 'kw' | 'str' | 'num' | 'com' | 'pl'};

/** Tiny deterministic tokenizer: keywords, strings, numbers, comments. */
const tokenize = (line: string, lang: string): Tok[] => {
  const kws = new Set(KW[lang] ?? []);
  const out: Tok[] = [];
  const re = /(--.*$|#.*$|\/\/.*$)|('[^']*'|"[^"]*")|(\b\d+(?:\.\d+)?\b)|([A-Za-z_]\w*)|(\s+|.)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(line))) {
    if (m[1] && lang !== 'text') out.push({t: m[1], k: 'com'});
    else if (m[2]) out.push({t: m[2], k: 'str'});
    else if (m[3]) out.push({t: m[3], k: 'num'});
    else if (m[4]) out.push({t: m[4], k: kws.has(lang === 'sql' ? m[4].toLowerCase() : m[4]) ? 'kw' : 'pl'});
    else out.push({t: m[0], k: 'pl'});
  }
  return out;
};

export const CodeCard: ElementComponent = ({props, theme, box, el, frame, unit}) => {
  const lang = String(props.lang ?? 'text');
  const lines = String(props.code ?? '').replace(/\t/g, '  ').split('\n');
  const hl = new Set((props.highlight_lines as number[] | undefined) ?? []);
  const longest = Math.max(...lines.map((l) => l.length), 16);
  const size = Math.min(34 * unit, (box.w - 80 * unit) / (longest * 0.62), (box.h - 120 * unit) / (lines.length * 1.6));
  const col = {kw: theme.accent, str: theme.name === 'neon-hud' ? '#F5D76E' : '#F59E0B', num: '#C084FC', com: theme.muted, pl: theme.fg};
  const title = props.title ? String(props.title) : `query.${lang === 'text' ? 'txt' : lang}`;
  return (
    <div style={{width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
      <Panel theme={theme} unit={unit} style={{width: '100%'}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 18 * unit, padding: `${18 * unit}px ${24 * unit}px`,
          borderBottom: `${1.4 * unit}px solid ${theme.panelBorder}`}}>
          <Dots unit={unit} />
          <Mono theme={theme} size={22 * unit}>{title}</Mono>
        </div>
        <div style={{padding: `${22 * unit}px ${28 * unit}px`, fontFamily: stack(theme, 'mono'), fontSize: size, lineHeight: 1.55}}>
          {lines.map((ln, i) => {
            const t = stagger(frame, el.inF + 4, i, 4, 6);
            const on = hl.has(i + 1);
            return (
              <div key={i} style={{opacity: t, transform: `translateX(${(1 - t) * 14 * unit}px)`, whiteSpace: 'pre',
                backgroundColor: on ? `${theme.accent}1F` : 'transparent', margin: `0 ${-28 * unit}px`, padding: `0 ${28 * unit}px`,
                borderLeft: on ? `${4 * unit}px solid ${theme.accent}` : `${4 * unit}px solid transparent`}}>
                {tokenize(ln, lang).map((tk, j) => <span key={j} style={{color: col[tk.k], fontWeight: tk.k === 'kw' ? 700 : 400}}>{tk.t}</span>)}
                {ln.length === 0 ? ' ' : null}
              </div>
            );
          })}
        </div>
      </Panel>
    </div>
  );
};

import React, {useEffect, useMemo, useState} from 'react';
import {cancelRender, continueRender, delayRender, interpolate, staticFile} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import opentype, {type Font} from 'opentype.js';
import {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
import type {ElementComponent, ElementCtx} from './contract';
import {fontsReady} from '../fonts';
import {contrastInk, stateColor, type Theme} from '../themes';
import WORLD from '../data/worldDots.json';

/** Real 3D (WebGL) inside an element box. Everything moves from `frame` only, so renders stay repeatable. */
type Layer = {label: string; sub?: string; inF?: number};
type Place = {lat: number; lon: number};
type Arc = {from: Place; to: Place};
type Kind = 'text' | 'phone' | 'layers' | 'globe';

const FOV = 32;
const DIST = 9;
const VIEW_H = 2 * DIST * Math.tan((FOV * Math.PI) / 360);

const Stage: React.FC<{accent: string}> = ({accent}) => {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  const env = useMemo(() => {
    const pm = new THREE.PMREMGenerator(gl);
    const t = pm.fromScene(new RoomEnvironment(), 0.04).texture;
    pm.dispose();
    scene.environmentIntensity = 0.4;
    return t;
  }, [gl, scene]);
  return (
    <>
      <primitive attach="environment" object={env} />
      <directionalLight position={[3, 6, 7]} intensity={1.5} />
      <pointLight position={[-6, 2, 4]} intensity={40} color={accent} />
    </>
  );
};

/** Text painted on a canvas with the theme's own faces, so Hindi shapes correctly on 3D surfaces. */
const useLabel = (w: number, h: number, draw: (c: CanvasRenderingContext2D) => void, key: string) =>
  useMemo(() => {
    const cv = document.createElement('canvas');
    cv.width = w;
    cv.height = h;
    draw(cv.getContext('2d')!);
    const t = new THREE.CanvasTexture(cv);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, w, h]);

const fitText = (c: CanvasRenderingContext2D, text: string, family: string, weight: number, max: number, width: number) => {
  let size = max;
  do {
    c.font = `${weight} ${size}px ${family}`;
    size -= 2;
  } while (size > 12 && c.measureText(text).width > width);
};

const families = (t: Theme) => `'${t.fonts.display}', '${t.fonts.devanagari}', 'Mukta', sans-serif`;

/** Glyph outlines (with kerning) as three.js shapes. three's own TTFLoader pulls its parser from a CDN. */
const outline = (font: Font, line: string): THREE.Shape[] => {
  const path = new THREE.ShapePath();
  for (const c of font.getPath(line, 0, 0, 1).commands) {
    if (c.type === 'M') path.moveTo(c.x, -c.y);
    else if (c.type === 'L') path.lineTo(c.x, -c.y);
    else if (c.type === 'Q') path.quadraticCurveTo(c.x1, -c.y1, c.x, -c.y);
    else if (c.type === 'C') path.bezierCurveTo(c.x1, -c.y1, c.x2, -c.y2, c.x, -c.y);
  }
  return path.toShapes();
};

const Text3D: React.FC<{font: Font; lines: string[]; color: string; viewW: number; t: number}> = ({font, lines, color, viewW, t}) => {
  const {geos, scale} = useMemo(() => {
    const gap = 1.16;
    const list = lines.map((line, i) => {
      const g = new THREE.ExtrudeGeometry(outline(font, line), {depth: 0.34, curveSegments: 8, bevelEnabled: true,
        bevelThickness: 0.05, bevelSize: 0.025, bevelSegments: 4});
      g.computeBoundingBox();
      const b = g.boundingBox!;
      g.translate(-(b.max.x + b.min.x) / 2, ((lines.length - 1) / 2 - i) * gap - 0.36, -0.17);
      return {g, w: b.max.x - b.min.x};
    });
    const w = Math.max(...list.map((x) => x.w));
    return {geos: list.map((x) => x.g), scale: Math.min((viewW * 0.84) / w, (VIEW_H * 0.78) / (lines.length * gap))};
  }, [font, lines.join('\n'), viewW]);
  return (
    <group scale={scale} rotation={[Math.sin(t * 0.9) * 0.08, Math.sin(t * 0.7) * 0.34, 0]}>
      {geos.map((g, i) => (
        <mesh key={i} geometry={g}>
          <meshPhysicalMaterial color={color} metalness={0.35} roughness={0.28} clearcoat={0.7} clearcoatRoughness={0.2} />
        </mesh>
      ))}
    </group>
  );
};

const Phone3D: React.FC<{title: string; lines: string[]; color: string; theme: Theme; viewW: number; t: number}> =
  ({title, lines, color, theme, viewW, t}) => {
    const W = 2.1, H = 4.3;
    const ink = contrastInk(color);
    const tex = useLabel(630, 1290, (c) => {
      const fam = families(theme);
      c.beginPath();
      c.roundRect(0, 0, 630, 1290, 72);
      c.clip();
      c.fillStyle = theme.bg;
      c.fillRect(0, 0, 630, 1290);
      c.fillStyle = color;
      c.fillRect(0, 0, 630, 380);
      c.fillStyle = '#000';
      c.beginPath();
      c.roundRect(225, 28, 180, 46, 23);
      c.fill();
      c.textAlign = 'center';
      c.textBaseline = 'middle';
      c.fillStyle = ink;
      fitText(c, title, fam, 700, 92, 540);
      c.fillText(title, 315, 235);
      lines.slice(0, 4).forEach((line, i) => {
        c.fillStyle = `${color}26`;
        c.beginPath();
        c.roundRect(45, 440 + i * 195, 540, 160, 34);
        c.fill();
        c.fillStyle = theme.fg;
        fitText(c, line, fam, 600, 56, 480);
        c.fillText(line, 315, 522 + i * 195);
      });
    }, JSON.stringify([title, lines, color, theme.name, theme.fonts.display]));
    const body = useMemo(() => new RoundedBoxGeometry(W + 0.14, H + 0.14, 0.24, 8, 0.12), []);
    const s = Math.min((viewW * 0.74) / W, (VIEW_H * 0.88) / H);
    return (
      <group scale={s} rotation={[0.06 + Math.sin(t * 0.8) * 0.04, -0.42 + Math.sin(t * 0.6) * 0.3, 0.03]}
        position={[0, Math.sin(t * 1.1) * 0.05, 0]}>
        <mesh geometry={body}>
          <meshPhysicalMaterial color="#1b1d22" metalness={0.85} roughness={0.28} clearcoat={0.6} />
        </mesh>
        <mesh position={[0, 0, 0.125]}>
          <planeGeometry args={[W, H]} />
          <meshBasicMaterial map={tex} transparent toneMapped={false} />
        </mesh>
      </group>
    );
  };

const Slab: React.FC<{layer: Layer; y: number; show: number; accent: string; theme: Theme; hot: boolean}> =
  ({layer, y, show, accent, theme, hot}) => {
    const W = 4.6, H = 0.72, D = 2.2;
    const base = hot ? accent : '#' + new THREE.Color(theme.bg).lerp(new THREE.Color(accent), 0.34).getHexString();
    const ink = contrastInk(base);
    const tex = useLabel(1150, 180, (c) => {
      const fam = families(theme);
      c.textAlign = 'center';
      c.textBaseline = 'middle';
      c.fillStyle = ink;
      fitText(c, layer.label, fam, 700, layer.sub ? 84 : 104, 1050);
      c.fillText(layer.label, 575, layer.sub ? 66 : 94);
      if (layer.sub) {
        fitText(c, layer.sub, fam, 600, 46, 1050);
        c.fillText(layer.sub, 575, 142);
      }
    }, JSON.stringify([layer.label, layer.sub, ink, theme.fonts.display]));
    const geo = useMemo(() => new RoundedBoxGeometry(W, H, D, 6, 0.1), []);
    if (show <= 0) return null;
    return (
      <group position={[0, y - (1 - show) * 1.1, 0]}>
        <mesh geometry={geo}>
          <meshPhysicalMaterial color={base} metalness={0.2} roughness={0.35} clearcoat={0.5} transparent opacity={show} />
        </mesh>
        <mesh position={[0, 0, D / 2 + 0.012]}>
          <planeGeometry args={[W, H]} />
          <meshBasicMaterial map={tex} transparent opacity={show} toneMapped={false} />
        </mesh>
      </group>
    );
  };

const toVec = (p: Place, r: number) => {
  const phi = ((90 - p.lat) * Math.PI) / 180, th = ((p.lon + 180) * Math.PI) / 180;
  return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(th), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(th));
};

const Globe: React.FC<{arcs: Arc[]; focus?: Place; color: string; theme: Theme; viewW: number; t: number}> =
  ({arcs, focus, color, theme, viewW, t}) => {
    const R = 2;
    const dots = useMemo(() => {
      const geo = new THREE.CircleGeometry(0.026, 8);
      const mesh = new THREE.InstancedMesh(geo, new THREE.MeshBasicMaterial({color, toneMapped: false}),
        (WORLD.dots as number[][]).length);
      const o = new THREE.Object3D();
      (WORLD.dots as number[][]).forEach(([lon, lat], i) => {
        o.position.copy(toVec({lat, lon}, R * 1.004));
        o.lookAt(o.position.clone().multiplyScalar(2));
        o.updateMatrix();
        mesh.setMatrixAt(i, o.matrix);
      });
      return mesh;
    }, [color]);
    const curves = useMemo(() => arcs.map((a) => {
      const p = toVec(a.from, R), q = toVec(a.to, R);
      const mid = p.clone().add(q);
      if (mid.length() < 0.01) mid.set(0, 1, 0);           // exactly opposite points have no midpoint direction
      mid.normalize().multiplyScalar(R + 0.35 + p.distanceTo(q) * 0.35);
      const curve = new THREE.QuadraticBezierCurve3(p, mid, q);
      return {p, q, geo: new THREE.TubeGeometry(curve, 64, 0.022, 8)};
    }), [JSON.stringify(arcs)]);
    const center = focus ?? arcs[0]?.from ?? {lat: 20, lon: 78};
    const yaw = -((center.lon + 90) * Math.PI) / 180;
    const tilt = (center.lat * Math.PI) / 180 * 0.7;
    return (
      <group scale={(Math.min(viewW, VIEW_H) * 0.76) / (2 * R)} rotation={[tilt, 0, 0]}>
        <group rotation={[0, yaw + Math.sin(t * 0.35) * 0.3, 0]}>
          <mesh>
            <sphereGeometry args={[R, 64, 48]} />
            <meshPhysicalMaterial color={'#' + new THREE.Color(theme.bg).lerp(new THREE.Color(color), 0.16).getHexString()}
              roughness={0.5} metalness={0.1} clearcoat={0.4} />
          </mesh>
          <primitive object={dots} />
          {curves.map(({p, q, geo}, i) => {
            const u = interpolate(t, [0.3 + i * 0.25, 1.3 + i * 0.25], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
            geo.setDrawRange(0, Math.floor((geo.index!.count * u) / 6) * 6);
            return (
              <group key={i}>
                <mesh geometry={geo}><meshBasicMaterial color={theme.fg} toneMapped={false} /></mesh>
                {[p, ...(u >= 1 ? [q] : [])].map((v, k) => (
                  <mesh key={k} position={v}><sphereGeometry args={[0.07, 16, 12]} /><meshBasicMaterial color={theme.fg} toneMapped={false} /></mesh>
                ))}
              </group>
            );
          })}
        </group>
      </group>
    );
  };

const useFont = (needed: boolean): {font: Font | null; ready: boolean} => {
  const [font, setFont] = useState<Font | null>(null);
  const [ready, setReady] = useState(false);
  const [handle] = useState(() => delayRender('3D fonts'));
  useEffect(() => {
    const extruded = needed
      ? fetch(staticFile('fonts/Poppins/Poppins-Black.ttf')).then((r) => r.arrayBuffer()).then((b) => setFont(opentype.parse(b)))
      : Promise.resolve();
    Promise.all([fontsReady(), extruded]).then(() => {
      setReady(true);
      continueRender(handle);
    }).catch((e) => cancelRender(e));
  }, [handle, needed]);
  return {font, ready};
};

const Content: React.FC<ElementCtx & {font: Font | null}> = ({props, theme, box, el, frame, fps, font}) => {
  const kind = String(props.kind ?? 'text') as Kind;
  const t = Math.max(0, frame - el.inF) / fps;
  const viewW = (VIEW_H * box.w) / box.h;
  const color = stateColor(theme, el.state ?? 'neutral');
  if (kind === 'phone') {
    return <Phone3D title={String(props.title ?? '')} lines={((props.lines as string[]) ?? []).map(String)} color={color}
      theme={theme} viewW={viewW} t={t} />;
  }
  if (kind === 'globe') {
    return <Globe arcs={(props.arcs as Arc[]) ?? []} focus={props.focus as Place | undefined} color={color} theme={theme}
      viewW={viewW} t={t} />;
  }
  if (kind === 'layers') {
    const items = (props.items as Layer[]) ?? [];
    const step = 1.06;
    const s = Math.min((viewW * 0.8) / 5, (VIEW_H * 0.8) / (items.length * step + 0.8));
    return (
      <group scale={s} rotation={[0.3, -0.36 + Math.sin(t * 0.6) * 0.16, 0]}>
        {items.map((it, i) => {
          const at = it.inF ?? el.inF + i * Math.round(0.22 * fps);
          const show = interpolate(frame, [at, at + 0.4 * fps], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
            easing: (x) => 1 - (1 - x) ** 3});
          return <Slab key={i} layer={it} y={((items.length - 1) / 2 - i) * step} show={show} accent={color} theme={theme}
            hot={props.highlight === i + 1} />;
        })}
      </group>
    );
  }
  const lines = String(props.text ?? '').split('\n').map((x) => x.trim()).filter(Boolean);
  return font ? <Text3D font={font} lines={lines} color={color} viewW={viewW} t={t} /> : null;
};

export const Scene3D: ElementComponent = (ctx) => {
  const {box, props, theme, el} = ctx;
  const {font, ready} = useFont(String(props.kind ?? 'text') === 'text');
  if (!ready) return null;
  return (
    <ThreeCanvas width={Math.round(box.w)} height={Math.round(box.h)} camera={{fov: FOV, position: [0, 0, DIST]}}
      gl={{alpha: true, antialias: true, preserveDrawingBuffer: true, toneMapping: THREE.NoToneMapping}}>
      <Stage accent={stateColor(theme, el.state ?? 'neutral')} />
      <Content {...ctx} font={font} />
    </ThreeCanvas>
  );
};

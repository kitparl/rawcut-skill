import React from 'react';
import type {ElementCtx} from './contract';
import {componentFor} from './index';

/** Renders a child element ({type, props}) inside a parent component, sharing timing. */
export const Nested: React.FC<{ctx: ElementCtx; child: {type: string; props?: Record<string, unknown>}; w: number; h: number}> =
  ({ctx, child, w, h}) => {
    const C = componentFor(child.type);
    // children are designed for a ~520-unit-wide box or larger: shrink type and spacing inside small parents (phone screens)
    const unit = ctx.unit * Math.min(1, w / (520 * ctx.unit));
    return (
      <div style={{width: w, height: h, position: 'relative'}}>
        <C {...ctx} el={{...ctx.el, type: child.type, props: child.props ?? {}}} props={child.props ?? {}}
          box={{x: 0, y: 0, w, h}} unit={unit} />
      </div>
    );
  };

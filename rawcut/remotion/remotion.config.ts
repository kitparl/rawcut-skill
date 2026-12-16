import {Config} from '@remotion/cli/config';

// Deterministic, lossless-ish intermediates; rawcut does the final encode + audio.
Config.setVideoImageFormat('png');
Config.setOverwriteOutput(true);

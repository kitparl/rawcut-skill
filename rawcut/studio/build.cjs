// Reuse the repo's pinned React and Lucide packages. Ship the production output.
const fs = require("node:fs"),
  path = require("node:path");
process.chdir(__dirname);
const modules = path.resolve("../remotion/node_modules");
const all = require(modules + "/lucide-static/icon-nodes.json");
const names =
  "sparkles sun moon house folders film bookmark shapes messages-square package brain-circuit chart-no-axes-column settings search plus upload panel-left panels-top-left clapperboard watch hard-drive circle-check clock arrow-up-right arrow-right chevron-right chevron-down chevron-left play pause pin ellipsis grid-2x2 list star archive folder-open download x image file-music file audio-lines video monitor-play focus maximize minimize volume-2 volume-x repeat step-back step-forward skip-back skip-forward copy pencil trash undo-2 redo-2 check send reply git-compare-arrows square circle move-up-right type highlighter mouse-pointer-2 sliders-horizontal keyboard terminal cloud-off refresh-cw badge-check files folder-plus activity book-open arrow-left file-text rewind external-link eye columns-2 loader-circle funnel scissors scan-line".split(
    " ",
  );
const icons = Object.fromEntries(
  names.map((k) => {
    if (!all[k]) throw Error(k);
    return [k, all[k]];
  }),
);
require(modules + "/esbuild").buildSync({
  entryPoints: ["app.jsx"],
  bundle: true,
  minify: true,
  jsx: "automatic",
  nodePaths: [modules],
  define: { STUDIO_ICONS: JSON.stringify(icons), "process.env.NODE_ENV": '"production"' },
  outfile: "dist/app.js",
});
fs.writeFileSync(
  "NOTICE.txt",
  ["react", "react-dom", "scheduler", "lucide-static"]
    .map((k) => k + "\n" + fs.readFileSync(modules + "/" + k + "/LICENSE", "utf8"))
    .join("\n"),
);

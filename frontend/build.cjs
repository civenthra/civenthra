const { readFileSync, writeFileSync, mkdirSync } = require("node:fs");
const { join } = require("node:path");
const esbuild = require("esbuild");

const destination = join(__dirname, "../civenthra/web");
const licenses = ["react", "react-dom", "scheduler"].map(name => {
  const dir = join(__dirname, "node_modules", name);
  const { version } = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
  const license = readFileSync(join(dir, "LICENSE"), "utf8").replace(/\r\n/g, "\n").trim();
  return name + " " + version + "\n\n" + license + "\n";
});

const result = esbuild.buildSync({
  absWorkingDir: __dirname,
  entryPoints: ["app.tsx"],
  bundle: true,
  minify: true,
  target: "es2022",
  jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' },
  legalComments: "eof",
  banner: { js: "/*! React, React DOM and Scheduler: see LICENSE.txt */" },
  write: false,
  outfile: "app.js",
});
if (result.outputFiles.length !== 1) throw new Error("Expected one JavaScript bundle");
mkdirSync(destination, { recursive: true });
writeFileSync(join(destination, "app.js"), result.outputFiles[0].contents);
writeFileSync(join(destination, "LICENSE.txt"), licenses.join("\n"));

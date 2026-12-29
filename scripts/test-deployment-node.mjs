const major = Number(process.versions.node.split('.')[0]);
if (!Number.isInteger(major) || major < 22) {
  console.error('Deployment Node qualification requires Node.js 22 or newer.');
  process.exitCode = 2;
}

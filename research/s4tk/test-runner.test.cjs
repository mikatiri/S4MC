"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const zlib = require("node:zlib");

const {
  LIMITS,
  addDecompressedBudget,
  assertSupportedNode,
  prepareOutputDirectory,
  readInputSnapshot,
  validateWorkerOptions,
  validateDbpfBuffer,
} = require("./validate-package.cjs");

function makePackage({
  payload = Buffer.from("test"),
  compressionType,
  declaredSize = payload.length,
  resourcePosition = 96,
  count = 1,
  truncateIndex = false,
  magic = "DBPF",
  majorVersion = 2,
  indexPositionOverride,
} = {}) {
  const indexPosition = 96 + payload.length;
  const indexEntrySize = compressionType === undefined ? 30 : 32;
  const indexSize = 4 + indexEntrySize;
  const packageBuffer = Buffer.alloc(indexPosition + indexSize - (truncateIndex ? 1 : 0));
  packageBuffer.write(magic, 0, "ascii");
  packageBuffer.writeUInt32LE(majorVersion, 4);
  packageBuffer.writeUInt32LE(1, 8);
  packageBuffer.writeUInt32LE(count, 36);
  packageBuffer.writeUInt32LE(indexPositionOverride ?? indexPosition, 40);
  packageBuffer.writeUInt32LE(indexSize, 44);
  packageBuffer.writeBigUInt64LE(BigInt(indexPositionOverride ?? indexPosition), 64);
  payload.copy(packageBuffer, 96);

  let cursor = indexPosition;
  packageBuffer.writeUInt32LE(0, cursor);
  cursor += 4;
  packageBuffer.writeUInt32LE(0x12345678, cursor);
  packageBuffer.writeUInt32LE(0, cursor + 4);
  packageBuffer.writeUInt32LE(0, cursor + 8);
  packageBuffer.writeUInt32LE(1, cursor + 12);
  packageBuffer.writeUInt32LE(resourcePosition, cursor + 16);
  const compressedFlag = compressionType === undefined ? 0 : 0x80000000;
  packageBuffer.writeUInt32LE((payload.length | compressedFlag) >>> 0, cursor + 20);
  packageBuffer.writeUInt32LE(declaredSize, cursor + 24);
  cursor += 28;
  if (compressionType !== undefined) {
    packageBuffer.writeUInt16LE(compressionType, cursor);
    cursor += 2;
  }
  if (cursor + 2 <= packageBuffer.length) packageBuffer.writeUInt16LE(0, cursor);
  return packageBuffer;
}

test("accepts a bounded DBPF 2.1 package with an uncompressed resource", () => {
  assert.equal(validateDbpfBuffer(makePackage()).size, 0);
});

test("rejects a truncated DBPF header", () => {
  assert.throws(() => validateDbpfBuffer(Buffer.alloc(95)), /header is truncated/);
});

test("rejects an invalid DBPF signature and version", () => {
  assert.throws(() => validateDbpfBuffer(makePackage({ magic: "NOPE" })), /not a DBPF/);
  assert.throws(() => validateDbpfBuffer(makePackage({ majorVersion: 1 })), /version 2\.1/);
});

test("rejects an out-of-range index position", () => {
  assert.throws(
    () => validateDbpfBuffer(makePackage({ indexPositionOverride: 0xfffffff0 })),
    /index position is invalid/,
  );
});

test("rejects an excessive index count before reading entries", () => {
  const packageBuffer = makePackage({ count: LIMITS.indexEntries + 1 });
  assert.throws(() => validateDbpfBuffer(packageBuffer), /index has .* entries; limit is/);
});

test("rejects an incomplete index record", () => {
  assert.throws(() => validateDbpfBuffer(makePackage({ truncateIndex: true })), /index is truncated/);
});

test("rejects a resource payload outside the package bounds", () => {
  const packageBuffer = makePackage({ resourcePosition: 0xfffffff0 });
  assert.throws(() => validateDbpfBuffer(packageBuffer), /payload is out of bounds/);
});

test("rejects an uncompressed declared-size mismatch", () => {
  assert.throws(
    () => validateDbpfBuffer(makePackage({ declaredSize: 5 })),
    /Uncompressed resource size mismatch/,
  );
});

test("rejects a ZLIB payload whose decoded length differs from its declaration", () => {
  const compressed = zlib.deflateSync(Buffer.from("actual"));
  assert.throws(
    () => validateDbpfBuffer(makePackage({
      payload: compressed,
      compressionType: 0x5a42,
      declaredSize: 5,
    })),
    /Declared decompressed size mismatch/,
  );
});

test("rejects a resource above the declared decompression limit", () => {
  const compressed = zlib.deflateSync(Buffer.from("small"));
  assert.throws(
    () => validateDbpfBuffer(makePackage({
      payload: compressed,
      compressionType: 0x5a42,
      declaredSize: LIMITS.resourceBytes + 1,
    })),
    /Resource exceeds the .* limit/,
  );
});

test("rejects a compression ratio above the configured limit", () => {
  assert.throws(
    () => validateDbpfBuffer(makePackage({
      payload: Buffer.from([0]),
      compressionType: 0x5a42,
      declaredSize: LIMITS.compressionRatio * 2,
    })),
    /compression ratio exceeds/,
  );
});

test("enforces the aggregate decompression budget", () => {
  assert.equal(addDecompressedBudget(LIMITS.aggregateDecompressedBytes - 1, 1),
    LIMITS.aggregateDecompressedBytes);
  assert.throws(
    () => addDecompressedBudget(LIMITS.aggregateDecompressedBytes, 1),
    /aggregate decompression limit/,
  );
});

test("rejects a malformed internal-compression size header", () => {
  const internal = Buffer.alloc(5);
  internal.writeUIntBE(5, 2, 3);
  assert.throws(
    () => validateDbpfBuffer(makePackage({
      payload: internal,
      compressionType: 0xffff,
      declaredSize: 6,
    })),
    /Declared internal-compression size mismatch/,
  );
});

test("rejects unsupported compression before S4TK parses the package", () => {
  assert.throws(
    () => validateDbpfBuffer(makePackage({ compressionType: 0x1234 })),
    /Unsupported compression type/,
  );
});

test("enforces the documented Node runtime floor", () => {
  assert.throws(() => assertSupportedNode("18.16.0"), /Node.js 20.0.0/);
  assert.doesNotThrow(() => assertSupportedNode("20.0.0"));
});

test("rejects oversized input from file metadata before reading it", (context) => {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "s4mc-runner-input-"));
  context.after(() => fs.rmSync(temporary, { recursive: true, force: true }));
  const input = path.join(temporary, "oversized.package");
  const descriptor = fs.openSync(input, "w");
  try {
    fs.ftruncateSync(descriptor, LIMITS.inputBytes + 1);
  } finally {
    fs.closeSync(descriptor);
  }
  assert.throws(() => readInputSnapshot(input), /Input exceeds the .* limit/);
});

test("resolves output parents before enforcing source-root separation", (context) => {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "s4mc-runner-path-"));
  context.after(() => fs.rmSync(temporary, { recursive: true, force: true }));
  const sourceRoot = path.join(temporary, "Mods");
  const outside = path.join(temporary, "outside");
  fs.mkdirSync(sourceRoot);
  fs.mkdirSync(outside);
  const link = path.join(temporary, "linked-root");
  try {
    fs.symlinkSync(sourceRoot, link, "dir");
  } catch (error) {
    if (["EPERM", "EACCES", "ENOTSUP"].includes(error.code)) {
      context.skip(`Symlink creation is unavailable: ${error.code}`);
      return;
    }
    throw error;
  }
  assert.throws(
    () => prepareOutputDirectory(sourceRoot, path.join(link, "escaped-output")),
    /must be outside --source-root/,
  );
  assert.equal(fs.readdirSync(sourceRoot).length, 0);
  assert.equal(
    prepareOutputDirectory(sourceRoot, path.join(outside, "safe-output")),
    fs.realpathSync(path.join(outside, "safe-output")),
  );
});

test("worker revalidates input and output boundaries", (context) => {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), "s4mc-runner-worker-"));
  context.after(() => fs.rmSync(temporary, { recursive: true, force: true }));
  const sourceRoot = path.join(temporary, "source");
  fs.mkdirSync(sourceRoot);
  const input = path.join(sourceRoot, "input.package");
  fs.writeFileSync(input, Buffer.from("DBPF"));
  const outputDir = path.join(sourceRoot, "output");
  fs.mkdirSync(outputDir);
  assert.throws(
    () => validateWorkerOptions({
      source: "game",
      sourceroot: sourceRoot,
      input,
      outputdir: outputDir,
    }),
    /Output directory must be outside --source-root/,
  );
});

test("malformed ASF subheaders return without hanging", () => {
  const input = Buffer.alloc(55);
  Buffer.from([0x30, 0x26, 0xb2, 0x75, 0x8e, 0x66, 0xcf, 0x11, 0xa6, 0xd9]).copy(input);
  const script = [
    'import("file-type").then(async ({ fileTypeFromBuffer }) => {',
    `await fileTypeFromBuffer(Buffer.from("${input.toString("base64")}", "base64"));`,
    'console.log("finished");',
    "});",
  ].join("");
  const result = spawnSync(process.execPath, ["-e", script], {
    cwd: __dirname,
    encoding: "utf8",
    timeout: 5000,
  });
  assert.equal(result.error, undefined, result.error?.message);
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /finished/);
});

test("Jimp's patched image path can load file-type's ESM API", async () => {
  const { parseBitmap } = require("@jimp/core/dist/utils/image-bitmap.js");
  const image = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l3sAAAAASUVORK5CYII=",
    "base64",
  );
  const context = {
    constructor: { decoders: {} },
    getMIME() {
      return this._originalMime;
    },
  };
  await new Promise((resolve) => {
    parseBitmap.call(context, image, "probe.png", (error) => resolve(error));
  });
  assert.equal(context._originalMime, "image/png");
});

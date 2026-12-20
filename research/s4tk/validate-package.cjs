"use strict";

const crypto = require("node:crypto");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");

const { CompressionType, decompressBuffer } = require("@s4tk/compression");
const {
  CombinedTuningResource,
  DeletedResource,
  Package,
  RawResource,
} = require("@s4tk/models");

const EXPECTED_MODELS_VERSION = "0.6.14";
const COMBINED_TUNING_TYPE = 0x62e94d38;
const DEFAULT_COMBINED_TGI = "62E94D38:00000000:F1352E740C4710BA";
const LIMITS = Object.freeze({
  inputBytes: 512 * 1024 * 1024,
  indexEntries: 150_000,
  resourceBytes: 128 * 1024 * 1024,
  aggregateDecompressedBytes: 1024 * 1024 * 1024,
  compressionRatio: 1024,
  workerTimeoutMs: 15 * 60 * 1000,
  workerHeapMiB: 4096,
});

function parseArguments(argv) {
  const options = {};
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--require-combined") {
      options.requireCombined = true;
      continue;
    }
    if (!["--source", "--source-root", "--input", "--output-dir", "--combined-tgi"].includes(argument)) {
      throw new Error(`Unknown argument: ${argument}`);
    }
    const value = argv[index + 1];
    if (!value || value.startsWith("--")) {
      throw new Error(`Missing value for ${argument}`);
    }
    const key = argument.slice(2).replaceAll("-", "");
    options[key] = value;
    index += 1;
  }

  for (const required of ["source", "sourceroot", "input", "outputdir"]) {
    if (!options[required]) throw new Error(`Required argument is missing: --${required}`);
  }
  if (!["game", "user-mod"].includes(options.source)) {
    throw new Error("--source must be either game or user-mod.");
  }
  if (options.source === "user-mod" && path.basename(options.sourceroot).toLowerCase() !== "mods") {
    throw new Error("For --source user-mod, --source-root must be the Mods directory.");
  }
  return options;
}

function assertInsideRoot(root, file, label) {
  const relative = path.relative(root, file);
  if (!relative || relative.startsWith(`..${path.sep}`) || relative === ".." || path.isAbsolute(relative)) {
    throw new Error(`${label} must be inside --source-root.`);
  }
}

function assertOutsideRoot(root, directory, label) {
  const relative = path.relative(root, directory);
  if (!relative.startsWith(`..${path.sep}`) &&
      relative !== ".." && !path.isAbsolute(relative)) {
    throw new Error(`${label} must be outside --source-root.`);
  }
}

function assertSupportedNode(version) {
  const major = Number(version.split(".")[0]);
  if (!Number.isInteger(major) || major < 20) {
    throw new Error("Node.js 20.0.0 or newer is required.");
  }
}

function addDecompressedBudget(current, size) {
  const total = current + size;
  if (total > LIMITS.aggregateDecompressedBytes) {
    throw new Error(`DBPF exceeds the ${LIMITS.aggregateDecompressedBytes}-byte aggregate decompression limit.`);
  }
  return total;
}

function keyString(key) {
  return [
    key.type.toString(16).padStart(8, "0"),
    key.group.toString(16).padStart(8, "0"),
    key.instance.toString(16).padStart(16, "0"),
  ].join(":").toUpperCase();
}

function sha256(buffer) {
  return crypto.createHash("sha256").update(buffer).digest("hex");
}

function recordMemory(label, snapshots) {
  const { rss, heapUsed, external } = process.memoryUsage();
  snapshots.push({
    label,
    rssMiB: Number((rss / 1024 / 1024).toFixed(1)),
    heapUsedMiB: Number((heapUsed / 1024 / 1024).toFixed(1)),
    externalMiB: Number((external / 1024 / 1024).toFixed(1)),
  });
}

function collectPackageState(pkg) {
  const keys = [];
  const rawPayloads = new Map();
  const knownProbes = new Map();
  const resourceTypes = new Map();
  const combined = [];
  let unregisteredCount = 0;
  let failedParseCount = 0;
  let deletedCount = 0;

  const entries = [...pkg.entries].sort((left, right) =>
    keyString(left.key).localeCompare(keyString(right.key)),
  );
  for (const entry of entries) {
    const key = keyString(entry.key);
    const resource = entry.value;
    keys.push(key);

    if (resource instanceof RawResource) {
      const reason = resource.reason ?? "";
      if (reason.startsWith("Unregistered resource type:")) {
        unregisteredCount += 1;
      } else {
        failedParseCount += 1;
      }
      const compressed = resource.getCompressedBuffer().buffer;
      rawPayloads.set(key, Buffer.from(compressed));
      continue;
    }
    if (resource instanceof DeletedResource) {
      deletedCount += 1;
      continue;
    }

    const kind = resource.constructor.name;
    resourceTypes.set(kind, (resourceTypes.get(kind) ?? 0) + 1);
    if (!(resource instanceof CombinedTuningResource) && !knownProbes.has(kind)) {
      knownProbes.set(kind, {
        key,
        sha256: sha256(resource.getBuffer()),
      });
    }
    if (resource instanceof CombinedTuningResource) {
      const groupNodes = resource.dom.child.children.filter((node) => node.tag === "R");
      const tuningCounts = new Map();
      for (const group of groupNodes) {
        const name = group.attributes.n ?? "unknown";
        const count = group.children.filter((node) => node.tag === "I").length;
        tuningCounts.set(name, (tuningCounts.get(name) ?? 0) + count);
      }
      const tuningCount = [...tuningCounts.values()].reduce((total, count) => total + count, 0);
      combined.push({
        key,
        groups: groupNodes.length,
        tuningCount,
        traitCount: tuningCounts.get("trait") ?? 0,
        buffCount: tuningCounts.get("buff") ?? 0,
        normalizedXmlSha256: sha256(resource.getBuffer(false, true)),
      });
    }
  }

  return {
    count: pkg.size,
    keys,
    rawPayloads,
    knownProbes,
    resourceTypes,
    combined,
    unregisteredCount,
    failedParseCount,
    deletedCount,
  };
}

function compareMaps(expected, actual, label, compareValues = (left, right) => left === right) {
  if (expected.size !== actual.size) {
    throw new Error(`${label} count changed: ${expected.size} -> ${actual.size}`);
  }
  for (const [key, value] of expected) {
    if (!actual.has(key) || !compareValues(value, actual.get(key))) {
      throw new Error(`${label} changed or missing at ${key}`);
    }
  }
}

function comparePackageStates(expected, actual, label) {
  if (expected.count !== actual.count) {
    throw new Error(`${label}: resource count changed: ${expected.count} -> ${actual.count}`);
  }
  if (expected.keys.length !== actual.keys.length ||
      expected.keys.some((key, index) => key !== actual.keys[index])) {
    throw new Error(`${label}: TGI set changed.`);
  }
  compareMaps(
    expected.rawPayloads,
    actual.rawPayloads,
    `${label}: raw compressed payloads`,
    (left, right) => left.equals(right),
  );
  compareMaps(expected.knownProbes, actual.knownProbes, `${label}: known resource probes`,
    (left, right) => left.key === right.key && left.sha256 === right.sha256);
  compareMaps(expected.resourceTypes, actual.resourceTypes, `${label}: recognized resource types`);
  if (expected.combined.length !== actual.combined.length) {
    throw new Error(`${label}: Combined Tuning resource count changed.`);
  }
  for (let index = 0; index < expected.combined.length; index += 1) {
    const left = expected.combined[index];
    const right = actual.combined[index];
    if (left.key !== right.key || left.groups !== right.groups ||
        left.tuningCount !== right.tuningCount ||
        left.traitCount !== right.traitCount ||
        left.buffCount !== right.buffCount ||
        left.normalizedXmlSha256 !== right.normalizedXmlSha256) {
      throw new Error(`${label}: Combined Tuning semantics changed at ${left.key}`);
    }
  }
}

function readDbpfEntries(packageBuffer) {
  if (packageBuffer.length < 96) throw new Error("DBPF header is truncated.");
  if (packageBuffer.toString("ascii", 0, 4) !== "DBPF") {
    throw new Error("Input is not a DBPF package.");
  }
  if (packageBuffer.readUInt32LE(4) !== 2 || packageBuffer.readUInt32LE(8) !== 1) {
    throw new Error("The research index reader supports DBPF version 2.1 only.");
  }

  const count = packageBuffer.readUInt32LE(36);
  if (count > LIMITS.indexEntries) {
    throw new Error(`DBPF index has ${count} entries; limit is ${LIMITS.indexEntries}.`);
  }
  const indexPosition64 = packageBuffer.readBigUInt64LE(64);
  const indexPosition = Number(indexPosition64 || BigInt(packageBuffer.readUInt32LE(40)));
  if (!Number.isSafeInteger(indexPosition) || indexPosition < 96 ||
      indexPosition + 4 > packageBuffer.length) {
    throw new Error("DBPF index position is invalid.");
  }

  let cursor = indexPosition;
  const flags = packageBuffer.readUInt8(cursor);
  cursor += 4;
  const readU32 = () => {
    if (cursor + 4 > packageBuffer.length) throw new Error("DBPF index is truncated.");
    const value = packageBuffer.readUInt32LE(cursor);
    cursor += 4;
    return value;
  };
  const constantType = flags & 1 ? readU32() : undefined;
  const constantGroup = flags & 2 ? readU32() : undefined;
  const constantInstanceHigh = flags & 4 ? readU32() : undefined;
  const entries = [];

  for (let entryIndex = 0; entryIndex < count; entryIndex += 1) {
    const type = constantType ?? readU32();
    const group = constantGroup ?? readU32();
    const instanceHigh = constantInstanceHigh ?? readU32();
    const instanceLow = readU32();
    const position = readU32();
    const sizeAndCompression = readU32();
    const size = sizeAndCompression & 0x7fffffff;
    const isCompressed = (sizeAndCompression & 0x80000000) !== 0;
    const decompressedSize = readU32();
    let compressionType;
    if (isCompressed) {
      if (cursor + 2 > packageBuffer.length) throw new Error("DBPF index is truncated.");
      compressionType = packageBuffer.readUInt16LE(cursor);
      cursor += 2;
    }
    if (cursor + 2 > packageBuffer.length) throw new Error("DBPF index is truncated.");
    cursor += 2; // Committed field.
    const key = keyString({
      type,
      group,
      instance: (BigInt(instanceHigh) << 32n) | BigInt(instanceLow),
    });
    entries.push({ key, type, position, size, decompressedSize, isCompressed, compressionType });
  }
  for (const entry of entries) {
    if (entry.size > 0 && entry.position < 96) {
      throw new Error(`Resource payload overlaps the DBPF header at ${entry.key}.`);
    }
    if (entry.size > 0 && entry.position < cursor &&
        entry.position + entry.size > indexPosition) {
      throw new Error(`Resource payload overlaps the DBPF index at ${entry.key}.`);
    }
  }
  return entries;
}

function validateDbpfBuffer(packageBuffer) {
  const entries = readDbpfEntries(packageBuffer);
  let aggregateDecompressedBytes = 0;
  const kinds = new Map();

  for (const entry of entries) {
    const { key, type, position, size, decompressedSize, compressionType } = entry;
    if (!Number.isSafeInteger(position + size) || position + size > packageBuffer.length) {
      throw new Error(`Resource payload is out of bounds at ${key}.`);
    }
    if (size > LIMITS.resourceBytes || decompressedSize > LIMITS.resourceBytes) {
      throw new Error(`Resource exceeds the ${LIMITS.resourceBytes}-byte limit at ${key}.`);
    }
    if (compressionType === CompressionType.DeletedRecord) {
      if (size !== 0 || decompressedSize !== 0) {
        throw new Error(`Deleted resource has a nonzero payload at ${key}.`);
      }
      continue;
    }
    if (decompressedSize > 0 && decompressedSize / Math.max(size, 1) > LIMITS.compressionRatio) {
      throw new Error(`Resource compression ratio exceeds ${LIMITS.compressionRatio}:1 at ${key}.`);
    }
    aggregateDecompressedBytes = addDecompressedBudget(aggregateDecompressedBytes, decompressedSize);

    const stored = packageBuffer.subarray(position, position + size);
    let payload;
    if (!entry.isCompressed || compressionType === CompressionType.Uncompressed) {
      if (size !== decompressedSize) {
        throw new Error(`Uncompressed resource size mismatch at ${key}.`);
      }
      payload = stored;
    } else if (compressionType === CompressionType.ZLIB) {
      try {
        payload = zlib.unzipSync(stored, { maxOutputLength: LIMITS.resourceBytes });
      } catch (error) {
        throw new Error(`Invalid or oversized ZLIB payload at ${key}: ${error.message}`);
      }
      if (payload.length !== decompressedSize) {
        throw new Error(`Declared decompressed size mismatch at ${key}.`);
      }
    } else if (compressionType === CompressionType.InternalCompression) {
      if (size < 5) throw new Error(`Internal-compression header is truncated at ${key}.`);
      const internalSize = stored.readUIntBE(2, 3);
      if (internalSize !== decompressedSize) {
        throw new Error(`Declared internal-compression size mismatch at ${key}.`);
      }
      payload = undefined;
    } else {
      throw new Error(`Unsupported compression type ${compressionType} at ${key}.`);
    }

    if (type !== COMBINED_TUNING_TYPE || !payload) continue;
    const signature = payload.subarray(0, 4).toString("ascii");
    if (signature === "DATA" && payload.length < 6) {
      throw new Error(`Combined Tuning DATA header is truncated at ${key}.`);
    }
    const format = signature === "DATA"
      ? `DATA v0x${payload.readUInt16LE(4).toString(16).padStart(4, "0")}`
      : signature.startsWith("<") || signature.startsWith("\uFEFF")
        ? "XML"
        : `unknown (${signature})`;
    kinds.set(key, format);
  }
  return kinds;
}

function readCombinedPayloadKinds(packageBuffer) {
  return validateDbpfBuffer(packageBuffer);
}

function loadPackage(packageBuffer) {
  return Package.from(packageBuffer, {
    recoveryMode: true,
    saveBuffer: true,
  });
}

function writeNewPackage(directory, filename, pkg) {
  const buffer = pkg.getBuffer();
  const output = path.join(directory, filename);
  fs.writeFileSync(output, buffer, { flag: "wx" });
  return { output, bytes: buffer.length, sha256: sha256(buffer) };
}

function readInputSnapshot(input) {
  const noFollow = fs.constants.O_NOFOLLOW ?? 0;
  const descriptor = fs.openSync(input, fs.constants.O_RDONLY | noFollow);
  try {
    const initial = fs.fstatSync(descriptor);
    if (!initial.isFile()) throw new Error("Input must be a regular file.");
    if (initial.size > LIMITS.inputBytes) {
      throw new Error(`Input exceeds the ${LIMITS.inputBytes}-byte limit.`);
    }
    const pathStat = fs.lstatSync(input);
    if (pathStat.isSymbolicLink() || pathStat.dev !== initial.dev || pathStat.ino !== initial.ino) {
      throw new Error("Input changed while it was being opened.");
    }
    const buffer = fs.readFileSync(descriptor);
    const final = fs.fstatSync(descriptor);
    if (buffer.length !== initial.size || final.size !== initial.size ||
        final.mtimeMs !== initial.mtimeMs || final.ctimeMs !== initial.ctimeMs) {
      throw new Error("Input changed while it was being read.");
    }
    return buffer;
  } finally {
    fs.closeSync(descriptor);
  }
}

function prepareOutputDirectory(sourceRoot, outputPath) {
  const resolved = path.resolve(outputPath);
  const parent = fs.realpathSync(path.dirname(resolved));
  const output = path.join(parent, path.basename(resolved));
  assertOutsideRoot(fs.realpathSync(sourceRoot), output, "Output directory");
  fs.mkdirSync(output, { recursive: false });
  const canonicalOutput = fs.realpathSync(output);
  assertOutsideRoot(fs.realpathSync(sourceRoot), canonicalOutput, "Output directory");
  return canonicalOutput;
}

function validateWorkerOptions(options) {
  if (!["game", "user-mod"].includes(options.source)) {
    throw new Error("Worker source must be either game or user-mod.");
  }
  const sourceRoot = fs.realpathSync(options.sourceroot);
  const input = fs.realpathSync(options.input);
  const outputDir = fs.realpathSync(options.outputdir);
  assertInsideRoot(sourceRoot, input, "Input");
  assertOutsideRoot(sourceRoot, outputDir, "Output directory");
  if (path.extname(input).toLowerCase() !== ".package") {
    throw new Error("Input must be one .package file; TS4SCRIPT files are not accepted.");
  }
  if (options.source === "user-mod" && path.basename(sourceRoot).toLowerCase() !== "mods") {
    throw new Error("For --source user-mod, --source-root must be the Mods directory.");
  }
  if (!fs.statSync(outputDir).isDirectory()) {
    throw new Error("Output path must be a directory.");
  }
  return { ...options, sourceroot: sourceRoot, input, outputdir: outputDir };
}

function runWorker(options) {
  options = validateWorkerOptions(options);
  let inputBytes = fs.readFileSync(0);
  const outputDir = options.outputdir;
  if (inputBytes.length > LIMITS.inputBytes) {
    throw new Error(`Input exceeds the ${LIMITS.inputBytes}-byte limit.`);
  }
  const inputByteLength = inputBytes.length;
  const combinedInputFormats = validateDbpfBuffer(inputBytes);
  const modelVersion = require("@s4tk/models/package.json").version;
  if (modelVersion !== EXPECTED_MODELS_VERSION) {
    throw new Error(`Expected @s4tk/models ${EXPECTED_MODELS_VERSION}, found ${modelVersion}.`);
  }
  assertSupportedNode(process.versions.node);

  const memory = [];
  recordMemory("start", memory);
  const inputSha256 = sha256(inputBytes);
  if (global.gc) global.gc();

  let firstPackage = loadPackage(inputBytes);
  inputBytes = null;
  if (global.gc) global.gc();
  recordMemory("input parsed", memory);
  const baseline = collectPackageState(firstPackage);
  if (options.requireCombined && baseline.combined.length === 0) {
    throw new Error("No recognized Combined Tuning resource was found.");
  }
  if (options.combinedtgi && !baseline.combined.some((item) => item.key === options.combinedtgi.toUpperCase())) {
    throw new Error(`Requested Combined Tuning TGI was not found: ${options.combinedtgi}`);
  }
  const combinedReport = baseline.combined
    .filter((item) => !options.combinedtgi || item.key === options.combinedtgi.toUpperCase())
    .map((item) => ({
      ...item,
      inputFormat: combinedInputFormats.get(item.key) ?? "not found in DBPF index",
    }));

  const firstOutput = writeNewPackage(outputDir, "roundtrip-1.package", firstPackage);
  firstPackage = null;
  if (global.gc) global.gc();
  recordMemory("first output written; source model released", memory);

  let secondPackage = loadPackage(fs.readFileSync(firstOutput.output));
  recordMemory("first output reopened", memory);
  const afterFirst = collectPackageState(secondPackage);
  comparePackageStates(baseline, afterFirst, "First round-trip");
  const secondOutput = writeNewPackage(outputDir, "roundtrip-2.package", secondPackage);
  secondPackage = null;
  if (global.gc) global.gc();
  recordMemory("second output written; first model released", memory);

  let thirdPackage = loadPackage(fs.readFileSync(secondOutput.output));
  recordMemory("second output reopened", memory);
  const afterSecond = collectPackageState(thirdPackage);
  comparePackageStates(baseline, afterSecond, "Repeated round-trip");
  const outputFormats = readCombinedPayloadKinds(fs.readFileSync(secondOutput.output));

  const result = {
    status: "passed",
    s4tkModelsVersion: modelVersion,
    nodeVersion: process.versions.node,
    source: options.source,
    input: path.relative(options.sourceroot, options.input),
    inputBytes: inputByteLength,
    packageCount: baseline.count,
    rawResourceCount: baseline.rawPayloads.size,
    unregisteredTypeCount: baseline.unregisteredCount,
    failedParseRawCount: baseline.failedParseCount,
    deletedResourceCount: baseline.deletedCount,
    recognizedResourceTypes: Object.fromEntries([...baseline.resourceTypes].sort()),
    knownTypeProbes: [...baseline.knownProbes].map(([type, value]) => ({ type, ...value })),
    combinedTuning: combinedReport.map((item) => ({
      ...item,
      firstOutputFormat: outputFormats.get(item.key) ?? "not found in output index",
    })),
    unknownCompressedPayloadsByteIdentical: true,
    tgiSetPreserved: true,
    knownProbeSemanticsStableAcrossTwoWrites: true,
    inputBytesIdenticalToFirstOutput: firstOutput.sha256 === inputSha256,
    repeatedPackageBytesIdentical: firstOutput.sha256 === secondOutput.sha256,
    outputs: [
      { file: path.basename(firstOutput.output), bytes: firstOutput.bytes, sha256: firstOutput.sha256 },
      { file: path.basename(secondOutput.output), bytes: secondOutput.bytes, sha256: secondOutput.sha256 },
    ],
    memorySnapshots: memory,
    maxRssKiB: process.resourceUsage().maxRSS,
    outputDirectory: outputDir,
  };
  console.log(JSON.stringify(result, null, 2));
}

function main() {
  if (process.argv[2] === "--worker") {
    const encodedOptions = process.argv[3];
    if (!encodedOptions) throw new Error("Worker configuration is missing.");
    runWorker(JSON.parse(Buffer.from(encodedOptions, "base64url").toString("utf8")));
    return;
  }

  const options = parseArguments(process.argv.slice(2));
  assertSupportedNode(process.versions.node);

  const sourceRoot = fs.realpathSync(options.sourceroot);
  const input = fs.realpathSync(options.input);
  assertInsideRoot(sourceRoot, input, "Input");
  if (path.extname(input).toLowerCase() !== ".package") {
    throw new Error("Input must be one .package file; TS4SCRIPT files are not accepted.");
  }
  const inputBytes = readInputSnapshot(input);
  const outputDir = prepareOutputDirectory(sourceRoot, options.outputdir);
  const workerOptions = {
    source: options.source,
    sourceroot: sourceRoot,
    input,
    outputdir: outputDir,
    requireCombined: options.requireCombined ?? false,
    combinedtgi: options.combinedtgi,
  };
  const encodedOptions = Buffer.from(JSON.stringify(workerOptions)).toString("base64url");
  const result = spawnSync(process.execPath, [
    "--expose-gc",
    `--max-old-space-size=${LIMITS.workerHeapMiB}`,
    __filename,
    "--worker",
    encodedOptions,
  ], {
    input: inputBytes,
    maxBuffer: 10 * 1024 * 1024,
    timeout: LIMITS.workerTimeoutMs,
    windowsHide: true,
  });
  if (result.error) {
    if (result.error.code === "ETIMEDOUT") {
      throw new Error(`S4TK worker exceeded ${LIMITS.workerTimeoutMs} ms.`);
    }
    throw result.error;
  }
  if (result.stdout?.length) process.stdout.write(result.stdout);
  if (result.stderr?.length) process.stderr.write(result.stderr);
  if (result.status !== 0) process.exitCode = result.status ?? 1;
}

if (require.main === module) {
  try {
    main();
  } catch (error) {
    console.error(error.stack ?? `S4TK package validation failed: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = {
  LIMITS,
  addDecompressedBudget,
  assertSupportedNode,
  prepareOutputDirectory,
  readInputSnapshot,
  validateWorkerOptions,
  validateDbpfBuffer,
};

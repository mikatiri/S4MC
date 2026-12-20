"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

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

function readCombinedPayloadKinds(packageBuffer) {
  if (packageBuffer.toString("ascii", 0, 4) !== "DBPF") {
    throw new Error("Input is not a DBPF package.");
  }
  if (packageBuffer.readUInt32LE(4) !== 2 || packageBuffer.readUInt32LE(8) !== 1) {
    throw new Error("The research index reader supports DBPF version 2.1 only.");
  }
  if (packageBuffer.length < 72) throw new Error("DBPF header is truncated.");

  const count = packageBuffer.readUInt32LE(36);
  const indexPosition64 = packageBuffer.readBigUInt64LE(64);
  const indexPosition = Number(indexPosition64 || BigInt(packageBuffer.readUInt32LE(40)));
  if (!Number.isSafeInteger(indexPosition) || indexPosition < 0 ||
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
  const kinds = new Map();

  for (let entryIndex = 0; entryIndex < count; entryIndex += 1) {
    const type = constantType ?? readU32();
    const group = constantGroup ?? readU32();
    const instanceHigh = constantInstanceHigh ?? readU32();
    const instanceLow = readU32();
    const position = readU32();
    const sizeAndCompression = readU32();
    const size = sizeAndCompression & 0x7fffffff;
    const isCompressed = (sizeAndCompression & 0x80000000) !== 0;
    readU32(); // Decompressed size.
    let compressionType;
    if (isCompressed) {
      if (cursor + 2 > packageBuffer.length) throw new Error("DBPF index is truncated.");
      compressionType = packageBuffer.readUInt16LE(cursor);
      cursor += 2;
    }
    cursor += 2; // Committed field.

    if (type !== COMBINED_TUNING_TYPE) continue;
    if (position + size > packageBuffer.length) {
      throw new Error(`Combined Tuning payload is out of bounds at ${keyString({ type, group, instance: (BigInt(instanceHigh) << 32n) | BigInt(instanceLow) })}.`);
    }
    const stored = packageBuffer.subarray(position, position + size);
    const payload = isCompressed
      ? decompressBuffer(stored, compressionType)
      : stored;
    const key = keyString({
      type,
      group,
      instance: (BigInt(instanceHigh) << 32n) | BigInt(instanceLow),
    });
    const signature = payload.subarray(0, 4).toString("ascii");
    const format = signature === "DATA"
      ? `DATA v0x${payload.readUInt16LE(4).toString(16).padStart(4, "0")}`
      : signature.startsWith("<") || signature.startsWith("\uFEFF")
        ? "XML"
        : `unknown (${signature})`;
    kinds.set(key, format);
  }
  return kinds;
}

function loadPackage(filePath) {
  return Package.from(fs.readFileSync(filePath), {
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

function main() {
  const options = parseArguments(process.argv.slice(2));
  const modelVersion = require("@s4tk/models/package.json").version;
  if (modelVersion !== EXPECTED_MODELS_VERSION) {
    throw new Error(`Expected @s4tk/models ${EXPECTED_MODELS_VERSION}, found ${modelVersion}.`);
  }
  const nodeMajor = Number(process.versions.node.split(".")[0]);
  if (nodeMajor < 18) throw new Error("Node.js 18.16.0 or newer is required.");

  const sourceRoot = fs.realpathSync(options.sourceroot);
  const input = fs.realpathSync(options.input);
  assertInsideRoot(sourceRoot, input, "Input");
  if (path.extname(input).toLowerCase() !== ".package") {
    throw new Error("Input must be one .package file; TS4SCRIPT files are not accepted.");
  }
  const outputDir = path.resolve(options.outputdir);
  const outputRelative = path.relative(sourceRoot, outputDir);
  if (!outputRelative.startsWith(`..${path.sep}`) &&
      outputRelative !== ".." && !path.isAbsolute(outputRelative)) {
    throw new Error("Output directory must be outside --source-root.");
  }
  fs.mkdirSync(outputDir, { recursive: false });

  const memory = [];
  recordMemory("start", memory);
  let inputBytes = fs.readFileSync(input);
  const inputSha256 = sha256(inputBytes);
  const combinedInputFormats = readCombinedPayloadKinds(inputBytes);
  inputBytes = null;
  if (global.gc) global.gc();

  let firstPackage = loadPackage(input);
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

  let secondPackage = loadPackage(firstOutput.output);
  recordMemory("first output reopened", memory);
  const afterFirst = collectPackageState(secondPackage);
  comparePackageStates(baseline, afterFirst, "First round-trip");
  const secondOutput = writeNewPackage(outputDir, "roundtrip-2.package", secondPackage);
  secondPackage = null;
  if (global.gc) global.gc();
  recordMemory("second output written; first model released", memory);

  let thirdPackage = loadPackage(secondOutput.output);
  recordMemory("second output reopened", memory);
  const afterSecond = collectPackageState(thirdPackage);
  comparePackageStates(baseline, afterSecond, "Repeated round-trip");
  const outputFormats = readCombinedPayloadKinds(fs.readFileSync(secondOutput.output));

  const result = {
    status: "passed",
    s4tkModelsVersion: modelVersion,
    nodeVersion: process.versions.node,
    source: options.source,
    input: path.relative(sourceRoot, input),
    inputBytes: fs.statSync(input).size,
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

try {
  main();
} catch (error) {
  console.error(`S4TK package validation failed: ${error.message}`);
  process.exitCode = 1;
}

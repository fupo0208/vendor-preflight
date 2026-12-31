import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { readLocalFile } from "../src/local-files.mjs";

test("explicit-root reader confines real paths, blocks secret aliases, file symlinks and traversal", async (t) => {
  const temporary = await fs.mkdtemp(
    path.join(os.tmpdir(), "vpf-clean-reader-"),
  );
  t.after(() => fs.rm(temporary, { recursive: true, force: true }));
  const root = path.join(temporary, "allowed");
  const outside = path.join(temporary, "outside");
  await fs.mkdir(root);
  await fs.mkdir(outside);
  const selected = path.join(root, "selected.txt");
  await fs.writeFile(selected, "only synthetic text");
  await fs.writeFile(path.join(outside, "outside.txt"), "outside");
  const config = { allowedRoots: [root], extensions: [".txt"], maxBytes: 100 };
  assert.equal(
    new TextDecoder().decode(
      (await readLocalFile("selected.txt", config)).bytes,
    ),
    "only synthetic text",
  );
  await assert.rejects(
    () => readLocalFile("../outside/outside.txt", config),
    /OUTSIDE_ALLOWED_ROOT/,
  );
  await fs.symlink(
    path.join(outside, "outside.txt"),
    path.join(root, "alias.txt"),
  );
  await assert.rejects(() => readLocalFile("alias.txt", config), /SYMLINK/);
  await fs.symlink(outside, path.join(root, "outside-alias"));
  await assert.rejects(
    () => readLocalFile("outside-alias/outside.txt", config),
    /OUTSIDE_ALLOWED_ROOT/,
  );
  await fs.mkdir(path.join(root, ".aws"));
  await fs.writeFile(
    path.join(root, ".aws", "selected.txt"),
    "synthetic secret",
  );
  await fs.symlink(path.join(root, ".aws"), path.join(root, "public"));
  await assert.rejects(
    () => readLocalFile("public/selected.txt", config),
    /SECRET/,
  );
});

test("reader validates type, byte cap, extensions and requires an explicit absolute root", async (t) => {
  const root = await fs.mkdtemp(
    path.join(os.tmpdir(), "vpf-clean-reader-limits-"),
  );
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  await fs.writeFile(path.join(root, "oversized.txt"), "123456");
  await fs.writeFile(path.join(root, "unsupported.json"), "{}");
  await fs.writeFile(path.join(root, ".env.txt"), "synthetic");
  await fs.writeFile(path.join(root, "secrets.txt"), "synthetic");
  await fs.writeFile(path.join(root, "credentials.txt"), "synthetic");
  const config = { allowedRoots: [root], extensions: [".txt"], maxBytes: 5 };
  await assert.rejects(
    () => readLocalFile("oversized.txt", config),
    /TOO_LARGE/,
  );
  await assert.rejects(
    () => readLocalFile("unsupported.json", config),
    /EXTENSION/,
  );
  await assert.rejects(() => readLocalFile(".env.txt", config), /SECRET/);
  await assert.rejects(() => readLocalFile("secrets.txt", config), /SECRET/);
  await assert.rejects(
    () => readLocalFile("credentials.txt", config),
    /SECRET/,
  );
  await assert.rejects(
    () => readLocalFile(root, config),
    /OUTSIDE_ALLOWED_ROOT|EXTENSION|NOT_REGULAR/,
  );
  await assert.rejects(
    () => readLocalFile("oversized.txt", {}),
    /ALLOWED_ROOT_REQUIRED/,
  );
  await assert.rejects(
    () => readLocalFile("oversized.txt", { ...config, extensions: [".json"] }),
    /EXTENSION_POLICY/,
  );
});

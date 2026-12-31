#!/usr/bin/env node
import path from "node:path";
import { serveStdio } from "@modelcontextprotocol/server/stdio";
import { createVendorPreflightMcpServer } from "../src/server.mjs";

const args = process.argv.slice(2);
if (args.includes("--help") || args.includes("-h")) {
  console.log(
    "vendor-preflight-mcp 1.0.0 — local read-only stdio MCP server\n" +
      "Usage: vendor-preflight-mcp [--allowed-dir DIRECTORY]...\n" +
      "Defaults to the current directory. Reads only explicitly requested XLSX/TXT files.\n" +
      "No uploads, model calls, credential access, workbook writing or licensing gate.\n" +
      "MCP hosts may send results to their model provider; check the host configuration.",
  );
} else {
  const allowedRoots = [];
  for (let index = 0; index < args.length; index++) {
    if (args[index] === "--allowed-dir" && args[index + 1]) {
      allowedRoots.push(path.resolve(args[++index]));
    } else {
      console.error("Unknown or incomplete argument. Use --help.");
      process.exitCode = 1;
      break;
    }
  }
  if (!process.exitCode) {
    serveStdio(
      () =>
        createVendorPreflightMcpServer({
          allowedRoots: allowedRoots.length ? allowedRoots : [process.cwd()],
        }),
      {
        onerror: () => {
          process.stderr.write("MCP transport error.\n");
        },
      },
    );
  }
}

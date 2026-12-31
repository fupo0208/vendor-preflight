import test from "node:test";
import assert from "node:assert/strict";
import { parseXmlTree } from "../src/xml-reader.mjs";

test("XML rejects a literal CDATA terminator only in character data", () => {
  const parse = (value) => parseXmlTree(value, { nodes: 0 }, 100);
  assert.throws(() => parse("<r>]]></r>"), /malformed XML/);
  assert.throws(() => parse("<r><a/>before]]>after</r>"), /malformed XML/);
  for (const source of [
    "<r>]]&gt;</r>", "<r a=']]>'/>", "<r><!-- ]]> --></r>",
    "<r><?example ]]> ?></r>", "<r><![CDATA[]]]]><![CDATA[>]]></r>",
  ]) assert.doesNotThrow(() => parse(source), source);
});

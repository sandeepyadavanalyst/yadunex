import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { csvCell, toCsv } from "./csv.ts";

describe("CSV export", () => {
  it("neutralises spreadsheet formulas typed into records", () => {
    for (const evil of ["=HYPERLINK(\"http://x\")", "+1+1", "-2+3", "@SUM(A1)", "\tcmd"]) {
      assert.ok(csvCell(evil).startsWith(`"'`), evil);
    }
    assert.equal(csvCell("Aarav"), '"Aarav"');
  });
  it("escapes quotes, keeps commas and newlines inside one cell", () => {
    assert.equal(csvCell('say "hi", ok\nnext'), '"say ""hi"", ok\nnext"');
  });
  it("exports only columns with a csv accessor, header first, CRLF rows", () => {
    const out = toCsv(
      [{ n: "Isha", a: "A/1" }],
      [{ header: "Name", csv: (r: { n: string }) => r.n }, { header: "Actions" }, { header: "Adm", csv: (r: { a: string }) => r.a }],
    );
    assert.equal(out, '"Name","Adm"\r\n"Isha","A/1"');
  });
  it("renders null and undefined as empty cells", () => {
    assert.equal(csvCell(null), '""');
    assert.equal(csvCell(undefined), '""');
  });
});

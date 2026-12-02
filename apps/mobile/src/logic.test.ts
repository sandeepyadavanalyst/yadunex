import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { afterSignIn, normaliseIdentifier } from "./flow.ts";
import { compareVersions, needsUpdate } from "./version.ts";

const m = (id: string) => ({ institute_id: id, slug: id, name: id, logo_url: null, member_type: "staff", membership_id: `m-${id}` });

describe("afterSignIn", () => {
  it("goes home when the session is already bound", () => {
    assert.deepEqual(afterSignIn("i1", [m("i1"), m("i2")]), { kind: "home" });
  });
  it("auto-selects a single membership", () => {
    assert.deepEqual(afterSignIn(null, [m("i1")]), { kind: "switch", instituteId: "i1" });
  });
  it("asks to pick with several", () => {
    assert.equal(afterSignIn(null, [m("i1"), m("i2")]).kind, "pick");
  });
  it("reports no access without memberships", () => {
    assert.deepEqual(afterSignIn(null, []), { kind: "no_access" });
  });
});

describe("versions", () => {
  it("compares numerically", () => {
    assert.equal(compareVersions("1.10.0", "1.9.3"), 1);
    assert.equal(compareVersions("1.2", "1.2.0"), 0);
    assert.equal(compareVersions("0.9.9", "1.0.0"), -1);
  });
  it("forces an update only below a valid floor", () => {
    assert.equal(needsUpdate("1.0.0", "1.2.0"), true);
    assert.equal(needsUpdate("1.2.0", "1.2.0"), false);
    assert.equal(needsUpdate("1.0.0", null), false);
    assert.equal(needsUpdate("1.0.0", "garbage"), false);
  });
});

describe("normaliseIdentifier", () => {
  it("lower-cases emails and trims", () => {
    assert.equal(normaliseIdentifier("  Ravi@Parents.TEST "), "ravi@parents.test");
    assert.equal(normaliseIdentifier(" +91 98 "), "+91 98");
  });
});

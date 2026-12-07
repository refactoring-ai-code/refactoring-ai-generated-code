import { describe, expect, it } from "vitest";
import { parsePatchDiff } from "./patchDiff";
import { patchReviewFixture } from "./patchReviewFixture";

describe("canonical F10 diff display", () => {
  it("reads multiple hunks with their original addresses and normalizes hunk EOL only for presentation", async () => {
    const { payload } = await patchReviewFixture();
    const patch = payload.data.records.find((record) => record.kind === "PatchCandidate")!;
    const lines = [
      "--- a/src/Main.java\t", "+++ b/src/Main.java\t",
      "@@ -2,2 +2,3 @@", " context\r", "-old\r", "+new\r", "+extra\r",
      "@@ -20,1 +21,1 @@", "-last", "+later", "",
    ];
    const [file] = parsePatchDiff(lines.join("\n"), [patch.changed_files[0]])!;
    expect(file.hunks).toHaveLength(2);
    expect(file.hunks[0]).toMatchObject({ oldStart: 2, newStart: 2, original: ["context", "old"],
      modified: ["context", "new", "extra"] });
    expect(file.hunks[1]).toMatchObject({ oldStart: 20, newStart: 21 });
    expect(parsePatchDiff(lines.slice(0, -2).join("\n") + "\n", [patch.changed_files[0]])).toBeNull();
    expect(parsePatchDiff(lines.join("\n"), patch.changed_files)).toBeNull();
  });
});

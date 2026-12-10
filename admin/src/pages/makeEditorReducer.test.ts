import { describe, it, expect } from "vitest";
import { buildAndValidate, createInitialState, makeEditorReducer, makeSaveMessage } from "./makeEditorReducer";

const loaded = () =>
  makeEditorReducer(createInitialState(), { type: "LOAD", make: { name: "Asahi", aliases: [], body: "" } });

describe("makeEditorReducer", () => {
  it("edits the name, aliases and description", () => {
    let state = makeEditorReducer(loaded(), { type: "SET_NAME", name: "Pentax" });
    state = makeEditorReducer(state, { type: "ADD_ALIAS", alias: "Asahi" });
    state = makeEditorReducer(state, { type: "SET_BODY", body: "Japanese" });
    expect(buildAndValidate(state)).toEqual({ make: { name: "Pentax", aliases: ["Asahi"], body: "Japanese" } });
    expect(state.isDirty).toBe(true);
  });

  it("says whether a save renames the make", () => {
    expect(makeSaveMessage("Pentax", "Asahi")).toBe("Rename make: Asahi to Pentax");
    expect(makeSaveMessage("Pentax", "Pentax")).toBe("Update make: Pentax");
  });
});

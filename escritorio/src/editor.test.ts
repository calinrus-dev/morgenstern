import { describe, expect, it } from "vitest";
import { draftKey, insertText } from "./editor";

describe("Protección del trabajo del escritor", () => {
  it("aísla los borradores entre espacios, obras y archivos con separadores", () => {
    expect(draftKey("/home/a", "obra", "a/b.md")).not.toBe(
      draftKey("/home/b", "obra", "a/b.md"),
    );
    expect(draftKey("a:b", "c", "d")).not.toBe(draftKey("a", "b:c", "d"));
  });
  it("inserta una sugerencia en la selección y conserva el resto del manuscrito", () => {
    expect(insertText("El sol salió al amanecer.", 3, 6, "faro")).toBe(
      "El faro salió al amanecer.",
    );
    expect(insertText("Fin.", 4, 4, "\nEpílogo.")).toBe("Fin.\nEpílogo.");
  });
});

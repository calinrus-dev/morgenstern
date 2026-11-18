import { describe, expect, it } from "vitest";
import { accountStoragePrefix, draftKey, insertText } from "./editor";

describe("Protección del trabajo del escritor", () => {
  it("aísla los borradores entre espacios, obras y archivos con separadores", () => {
    expect(draftKey("/home/a", "obra", "a/b.md")).not.toBe(
      draftKey("/home/b", "obra", "a/b.md"),
    );
    expect(draftKey("a:b", "c", "d")).not.toBe(draftKey("a", "b:c", "d"));
  });
  it("separa las sesiones de cuenta del escritorio y de otras cuentas", () => {
    const local = draftKey("workspace", "novela", "capitulo.md");
    const account = draftKey("workspace", "novela", "capitulo.md", "a");
    const other = draftKey("workspace", "novela", "capitulo.md", "ab");
    expect(local).toBe(
      'morgenstern:draft:["workspace","novela","capitulo.md"]',
    );
    expect(account.startsWith(accountStoragePrefix("a"))).toBe(true);
    expect(other.startsWith(accountStoragePrefix("a"))).toBe(false);
    expect(local.startsWith(accountStoragePrefix("a"))).toBe(false);
  });
  it("inserta una sugerencia en la selección y conserva el resto del manuscrito", () => {
    expect(insertText("El sol salió al amanecer.", 3, 6, "faro")).toBe(
      "El faro salió al amanecer.",
    );
    expect(insertText("Fin.", 4, 4, "\nEpílogo.")).toBe("Fin.\nEpílogo.");
  });
});

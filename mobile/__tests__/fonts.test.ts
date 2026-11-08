import { fontFiles } from "@/constants/fonts";
import { font } from "@/constants/theme";

it("loads exactly the families the tokens name", () => {
  expect(Object.keys(fontFiles).sort()).toEqual(Object.values(font).sort());
});

it.each(Object.entries(fontFiles))("ships a file for %s", (_name, file) => {
  expect(file).toBeTruthy();
});

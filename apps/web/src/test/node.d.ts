/** The app's types know only the browser. This is the one thing that the tests take from Node. */
declare module "node:buffer" {
  export const File: typeof globalThis.File;
}

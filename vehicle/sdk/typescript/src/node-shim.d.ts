// Minimal ambient declaration for the few Node globals used by the emit/CLI entry
// points. Avoids a hard dependency on @types/node so the SDK typechecks offline.
declare const process: {
  argv: string[];
  stdout: { write(chunk: string): boolean };
  exit(code?: number): never;
};

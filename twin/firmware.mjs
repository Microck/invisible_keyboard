// A separate WebAssembly instance supplies the globals and virtual peripherals
// of each controller. The module is compiled once for both hands.
const inNode = typeof process !== 'undefined' && process.versions?.node;
export const firmwarePath = inNode
  ? process.env.TWIN_FIRMWARE ?? new URL('../bazel-bin/twin/firmware.wasm', import.meta.url)
  : '/firmware.wasm';
const bytes = inNode
  ? await (await import('node:fs/promises')).readFile(firmwarePath)
  : await (await fetch(firmwarePath)).arrayBuffer();
const module = await WebAssembly.compile(bytes);
export function board(env) {
  return new WebAssembly.Instance(module, { env }).exports;
}

// Boot executes the real reset, register writes, readbacks and INT1 arming.
// Untouched control registers keep their reset value in the peripheral image.
export function registerImage() {
  const idle = () => { throw Error('Unexpected acquisition during sensor initialization'); };
  const fw = board({conversion: idle, scheduling_delay: idle, missed_polls: idle, fail_transfer: idle});
  return new Uint8Array(fw.memory.buffer, fw.boot_registers(), 128).slice();
}

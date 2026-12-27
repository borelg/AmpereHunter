// Starts MicroPython in the RP2040 emulator and runs commands on its serial console.
import fs from 'node:fs';
import { ConsoleLogger, LogLevel, Simulator, USBCDC } from 'rp2040js';

const DOWNLOADS = new URL('../downloads/', import.meta.url);

const CYCLE = 8;                   // ns at 125 MHz

function loadUF2(mcu, bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  for (let at = 0; at < bytes.length; at += 512) {
    const address = view.getUint32(at + 12, true), size = view.getUint32(at + 16, true);
    mcu.flash.set(bytes.subarray(at + 32, at + 32 + size), address - 0x10000000);
  }
}

export class Repl {
  constructor() {
    this.simulator = new Simulator();
    this.mcu = this.simulator.rp2040;
    this.mcu.logger = new ConsoleLogger(LogLevel.Error);
    const words = fs.readFileSync(new URL('bootrom.ts', DOWNLOADS), 'utf8').match(/0x[0-9a-f]{8}\b/g).map(Number);
    this.mcu.loadBootrom(new Uint32Array(words));
    loadUF2(this.mcu, fs.readFileSync(new URL('micropython.uf2', DOWNLOADS)));
    this.text = '';
    this.cdc = new USBCDC(this.mcu.usbCtrl);
    this.cdc.onSerialData = (data) => { this.text += Buffer.from(data).toString('latin1'); };
    this.connected = false;
    this.cdc.onDeviceConnected = () => { this.connected = true; };
    this.mcu.core.PC = 0x10000000;
    // rp2040js runs the programmable I/O on a timer of its own, unrelated to the processor's clock.
    // Here step() advances both together, so that reaction times are correct.
    for (const pio of this.mcu.pio) pio.run = () => {};
  }

  // Advance by one instruction, or to the next event while the processor sleeps.
  step() {
    const { clock, core, pio } = this.mcu;
    const nanos = core.waiting ? Math.max(1, clock.nanosToNextAlarm) : core.executeInstruction() * CYCLE;
    const end = clock.nanos + nanos;
    while (clock.nanos < end) {
      let busy = false;            // a stalled state machine only needs a look after each event
      for (const block of pio) {
        if (block.stopped) continue;
        for (const machine of block.machines) busy ||= machine.enabled && !machine.waiting;
      }
      clock.tick(Math.min(end - clock.nanos, busy ? CYCLE : clock.nanosToNextAlarm || Infinity));
      for (const block of pio) if (!block.stopped) block.step();
    }
  }

  // Run until a condition holds. The limit is in emulated seconds.
  until(condition, seconds = 5) {
    const { clock } = this.mcu, end = clock.nanos + seconds * 1e9;
    while (!condition()) {
      if (clock.nanos > end) throw new Error(`no answer after ${seconds} s:\n${this.text}`);
      for (let i = 0; i < 500; i++) this.step();
    }
  }

  send(text) {
    for (let at = 0; at < text.length; at += 256) {
      for (const byte of Buffer.from(text.slice(at, at + 256))) this.cdc.sendSerialByte(byte);
      this.until(() => this.cdc.txFIFO.empty);
    }
  }

  boot() {
    this.until(() => this.connected, 10);
    this.send('\r\x03\x01');                          // interrupt, then raw mode: no echo
    this.until(() => this.text.endsWith('raw REPL; CTRL-B to exit\r\n>'));
  }

  // Run Python code and return what it prints. `during` is called often, with the emulator running.
  run(code, { seconds = 5, during } = {}) {
    this.text = '';
    this.send(code + '\x04');
    this.until(() => { during?.(); return this.text.endsWith('\x04>'); }, seconds);
    const [output, error] = this.text.replace(/^OK/, '').split('\x04');
    if (error) throw new Error(error);
    return output.replaceAll('\r', '');
  }
}

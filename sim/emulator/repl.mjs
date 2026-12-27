// Runs programs in the RP2040 emulator: any UF2 file, or commands on MicroPython's serial console.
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

// The processor's SysTick timer, as in the Armv6-M manual (B3.3). rp2040js raises an interrupt whenever a program
// restarts the timer, which real hardware does not do. Zephyr restarts it all the time.
function replaceSysTick(mcu) {
  const { clock, ppb } = mcu;
  const read = ppb.readUint32.bind(ppb), write = ppb.writeUint32.bind(ppb);
  let control = 0, reload = 0xffffff, load = 0, held = 0, counted = false;
  let startedAt = 0;                                // ns, when it was last (re)started
  const alarm = clock.createAlarm(() => {
    counted = true;
    if (control & 2) {
      mcu.core.pendingSystick = true;
      mcu.core.interruptsUpdated = true;
    }
    restart(0);
  });
  const restart = (value) => {                      // go on counting from this value
    held = value;
    alarm.cancel();
    if (!(control & 1)) return;
    load = value ? value - 1 : reload;              // it takes one cycle to load, then counts down
    startedAt = clock.nanos;
    if (load || value) alarm.schedule((load + 1) * CYCLE);
  };
  const counter = () => {
    if (!(control & 1)) return held;
    const cycles = Math.floor((clock.nanos - startedAt) / CYCLE);
    return cycles === 0 ? held : Math.max(0, load + 1 - cycles);
  };
  ppb.readUint32 = (offset) => {
    if (offset === 0x10) {
      const value = control | (counted ? 0x10000 : 0);
      counted = false;
      return value;
    }
    if (offset === 0x14) return reload;
    return offset === 0x18 ? counter() : read(offset);
  };
  ppb.writeUint32 = (offset, value) => {
    if (offset === 0x10) {
      const now = counter(), was = control & 1;
      control = value & 7;
      if ((control & 1) !== was) restart(now);
    } else if (offset === 0x14) {
      reload = value & 0xffffff;
    } else if (offset === 0x18) {
      counted = false;
      restart(0);
    } else write(offset, value);
  };
}

// Two I2C interrupts last as long as their cause: "send buffer empty" and "received data waiting".
// rp2040js raises them only once. With TX_EMPTY_CTRL (bit 8 of IC_CON), the last byte must also have been sent.
function fixI2C(i2c) {
  const TX_EMPTY = 1 << 4, RX_FULL = 1 << 2;
  const update = () => {
    const sending = i2c.control & 0x100 && i2c.busy;
    const empty = i2c.enable & 1 && i2c.txFIFO.itemCount <= i2c.txThreshold && !sending;
    const full = i2c.rxFIFO.itemCount > i2c.rxThreshold;
    i2c.intRaw = i2c.intRaw & ~(TX_EMPTY | RX_FULL) | (empty ? TX_EMPTY : 0) | (full ? RX_FULL : 0);
    i2c.checkInterrupts();
  };
  for (const name of ['readUint32', 'completeStart', 'completeConnect', 'completeWrite', 'completeRead', 'completeStop']) {
    const original = i2c[name].bind(i2c);
    i2c[name] = (...values) => { const result = original(...values); update(); return result; };
  }
  const write = i2c.writeUint32.bind(i2c);
  i2c.writeUint32 = (offset, value) => {
    write(offset, value);
    if (offset === 0x30) i2c.intEnable = value;
    update();
  };
}

// An RP2040 with a program in its flash memory and a PC on its USB port.
export class Machine {
  constructor(uf2, { slowdown = 1 } = {}) {
    this.cycle = CYCLE * slowdown;                  // slower than real, to allow for the flash memory's delays
    this.idle = 0;                                  // ns spent asleep
    this.simulator = new Simulator();
    this.mcu = this.simulator.rp2040;
    this.mcu.logger = new ConsoleLogger(LogLevel.Error);
    const words = fs.readFileSync(new URL('bootrom.ts', DOWNLOADS), 'utf8').match(/0x[0-9a-f]{8}\b/g).map(Number);
    this.mcu.loadBootrom(new Uint32Array(words));
    loadUF2(this.mcu, fs.readFileSync(uf2));
    this.text = '';
    this.cdc = new USBCDC(this.mcu.usbCtrl);
    this.cdc.onSerialData = (data) => { this.text += Buffer.from(data).toString('latin1'); };
    this.connected = false;
    this.cdc.onDeviceConnected = () => { this.connected = true; };
    this.mcu.core.PC = 0x10000000;
    // rp2040js runs the programmable I/O on a timer of its own, unrelated to the processor's clock.
    // Here step() advances both together, so that reaction times are correct.
    for (const pio of this.mcu.pio) pio.run = () => {};
    replaceSysTick(this.mcu);
    for (const i2c of this.mcu.i2c) fixI2C(i2c);
    // The cable stays connected, so its status bit must not raise an interrupt each time the status changes.
    const usb = this.mcu.usbCtrl, update = usb.sieStatusUpdated.bind(usb);
    usb.sieStatusUpdated = () => {
      const cable = usb.sieStatus & 1;
      usb.sieStatus &= ~1;
      update();
      usb.sieStatus |= cable;
    };
  }

  // Advance by one instruction, or to the next event while the processor sleeps.
  step() {
    const { clock, core, pio } = this.mcu;
    const nanos = core.waiting ? Math.max(1, clock.nanosToNextAlarm) : core.executeInstruction() * this.cycle;
    if (core.waiting) this.idle += nanos;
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

  send(text) {                     // to the program, over USB
    for (let at = 0; at < text.length; at += 256) {
      for (const byte of Buffer.from(text.slice(at, at + 256))) this.cdc.sendSerialByte(byte);
      this.until(() => this.cdc.txFIFO.empty);
    }
  }
}

// MicroPython's serial console.
export class Repl extends Machine {
  constructor() {
    super(new URL('micropython.uf2', DOWNLOADS));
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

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

// rp2040js cannot erase or write the flash memory, so the functions for this in the RP2040's ROM are replaced.
// Return a function that runs the replacement if the processor is about to enter one of them.
function flashFunctions(mcu) {
  const { core, flash } = mcu, half = (address) => mcu.readUint16(address), found = new Map();
  const actions = {
    IF: () => {}, EX: () => {}, FC: () => {}, CX: () => {},       // connect, leave and enter the reading mode
    RE: ([at, size]) => flash.fill(0xff, at, at + size),
    RP: ([at, data, size]) => { for (let i = 0; i < size; i++) flash[at + i] &= mcu.readUint8(data + i); },
  };
  for (let at = half(0x14); half(at); at += 4) {
    const action = actions[String.fromCharCode(half(at) & 0xff, half(at) >> 8)];
    if (action) found.set(half(at + 2) & ~1, action);
  }
  return () => {
    const action = core.PC < 0x4000 && found.get(core.PC);
    if (!action) return;
    action(core.registers);
    core.PC = core.LR & ~1;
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
    this.flash = flashFunctions(this.mcu);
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
    // rp2040js sends packets in no time. A real one of 64 bytes takes about 55 us, or longer if the PC is busy.
    const sent = usb.indicateBufferReady.bind(usb);
    this.held = null;                               // packets waiting for a paused PC
    usb.indicateBufferReady = (endpoint, out) => {
      if (out || !endpoint) return sent(endpoint, out);
      this.mcu.clock.createAlarm(() => {
        if (this.held) this.held.push(endpoint); else sent(endpoint, false);
      }).schedule(55e3);
    };
  }

  // A program on the PC opens or closes the serial port. rp2040js addresses this request to the device instead
  // of its serial interface, and Zephyr ignores it then.
  openPort(open) {
    this.mcu.usbCtrl.sendSetupPacket(Uint8Array.of(0x21, 0x22, open ? 3 : 0, 0, 0, 0, 0, 0));
  }

  // The PC stops fetching data. Return a function that ends the pause.
  pausePC() {
    this.held = [];
    return () => {
      const { held } = this;
      this.held = null;
      for (const endpoint of held) this.mcu.usbCtrl.buffStatus |= 1 << endpoint * 2;
      this.mcu.usbCtrl.buffStatusUpdated();
    };
  }

  // Advance by one instruction, or to the next event while the processor sleeps.
  step() {
    const { clock, core } = this.mcu;
    this.flash();
    if (core.waiting && core.checkForInterrupts()) core.waiting = false;    // rp2040js forgets this for SysTick
    const nanos = core.waiting ? Math.max(1, this.nextEvent()) : core.executeInstruction() * this.cycle;
    if (core.waiting) this.idle += nanos;
    const end = clock.nanos + nanos;
    while (clock.nanos < end) {
      clock.tick(Math.min(end - clock.nanos, this.nextEvent()));
      this.stepPIO();
    }
  }

  // ns until something happens without the processor. A stalled state machine only needs a look after each event.
  nextEvent() {
    const { clock, pio } = this.mcu;
    let wait = clock.nextAlarm ? clock.nanosToNextAlarm : Infinity;      // 0: an event that is due now
    for (const block of pio) {
      if (block.stopped) continue;
      for (const machine of block.machines) {
        if (machine.enabled && !machine.waiting) wait = Math.min(wait, (machine.due ?? 0) - clock.nanos);
      }
    }
    return Math.max(0, wait);
  }

  // rp2040js ignores the state machines' clock dividers. Here each instruction is due at its own time.
  stepPIO() {
    const { clock, pio } = this.mcu;
    for (const block of pio) {
      if (block.stopped) continue;
      for (const machine of block.machines) {
        if (!machine.enabled) { machine.due = undefined; continue; }
        const stalled = machine.waiting;
        if (!stalled && clock.nanos < (machine.due ?? 0)) continue;
        machine.step();
        const period = CYCLE * ((machine.clockDivInt || 65536) + machine.clockDivFrac / 256);
        machine.due = (stalled || machine.due === undefined ? clock.nanos : machine.due) + period;
      }
      block.checkChangedPins();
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
